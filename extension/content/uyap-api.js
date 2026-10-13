// Reads the lawyer's already-authenticated UYAP session tokens directly from
// this page's own localStorage and calls UYAP's real backend API — this is
// NOT DOM scraping. Confirmed by reading avukat.uyap.gov.tr's own production
// JS bundle (2026-07): the portal itself is a React SPA that stores its
// session as three localStorage keys and calls a JSON gateway with them as
// headers. A content script running on this origin has the same localStorage
// access the page's own code does, so it can make the identical authenticated
// call — no page interaction, no credential handling, no e-imza involvement.
//
// CONFIRMED from production code (high confidence):
//   - Auth: localStorage.getItem('AdaletAuth' | 'AdaletAuthAccess' | 'AdaletApplicationName')
//     sent as same-named request headers.
//   - Gateway base: https://arasta.adalet.gov.tr/kapi/{service-name}/{path}
//   - Body shape: POST, JSON, {"data": {...params}}
//   - Real endpoint paths seen in the bundle: evrak-service/dosya/getDosyaListByKriter,
//     evrak-service/dosya/getDosyaById, tarafvekil-service/getDosyaTarafListesiBase,
//     safahat-service/getPersonelSafahatListForMainMenu.
//
// NOT CONFIRMED (needs a real logged-in session to verify — nobody working
// on this has had a UYAP account to test against):
//   - The exact request-body/"kriter" field names getDosyaListByKriter expects.
//   - Whether the response for a lawyer's own dosya list is scoped by
//     the endpoint itself or needs an explicit personnel/avukat id in the body.
//   - Everything about the per-dosya calls (parties, hearings, safahat,
//     documents). They are deliberately NOT implemented here: the backend
//     endpoints for them exist and are tested, but writing the UYAP side
//     from guesses would only look finished. docs/uyap.md describes the
//     capture needed to write them.
//
// This file is written to fail LOUDLY and INFORMATIVELY: any failure is
// logged to the console with the full response body, shown in the
// extension popup, and reported to Hukuk Asistanı so the lawyer sees
// "sync is not working" in the app instead of silently stale data.

(function () {
  const GATEWAY_BASE = 'https://arasta.adalet.gov.tr/kapi';
  const SYNC_INTERVAL_MS = 5 * 60 * 1000;

  function authHeaders() {
    return {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      AdaletAuth: localStorage.getItem('AdaletAuth') || '',
      AdaletAuthAccess: localStorage.getItem('AdaletAuthAccess') || '',
      AdaletApplicationName: localStorage.getItem('AdaletApplicationName') || '',
    };
  }

  function isAuthenticated() {
    return Boolean(localStorage.getItem('AdaletAuthAccess'));
  }

  async function callGateway(service, path, data) {
    const res = await fetch(`${GATEWAY_BASE}/${service}/${path}`, {
      method: 'POST',
      credentials: 'include',
      headers: authHeaders(),
      body: JSON.stringify({ data: data || {} }),
    });
    const text = await res.text();
    let parsed;
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = text;
    }
    if (!res.ok) {
      console.error(`[Hukuk Asistanı] UYAP API hatası (${service}/${path}, HTTP ${res.status}):`, parsed);
      throw new Error(`UYAP ${service}/${path} isteği başarısız oldu (HTTP ${res.status}).`);
    }
    return parsed;
  }

  function mapDosyaRow(row) {
    // Field names are a best guess at common UYAP dosya DTO conventions
    // (dosyaNo/esasNo, birimAdi/mahkemeAdi, dosyaTurAciklama) — verify
    // against a real response and adjust here; this mapping is the one
    // place that needs updating if the actual field names differ.
    return {
      uyap_dosya_no: row.dosyaNo || row.esasNo || row.dosyaEsasNo || String(row.dosyaId ?? ''),
      mahkeme: row.birimAdi || row.mahkemeAdi || '',
      dosya_turu: row.dosyaTurAciklama || row.dosyaTuru || '',
      raw_payload: row,
    };
  }

  function send(message) {
    return new Promise((resolve) => chrome.runtime.sendMessage(message, (res) => resolve(res)));
  }

  async function fail(message) {
    console.warn(`[Hukuk Asistanı] ${message}`);
    await send({ type: 'RECORD_OUTCOME', outcome: { ok: false, message } });
    await send({ type: 'REPORT_ERROR', error: message });
    return { ok: false, message };
  }

  let running = false;

  async function syncDosyalar() {
    if (running) return { ok: false, message: 'Senkronizasyon zaten sürüyor.' };
    if (!isAuthenticated()) {
      // Not an error worth reporting: the lawyer simply is not logged in yet.
      const message = 'UYAP oturumu açık değil. UYAP Avukat Portal\'a giriş yapın.';
      await send({ type: 'RECORD_OUTCOME', outcome: { ok: false, message } });
      return { ok: false, message };
    }
    running = true;
    try {
      const response = await callGateway('evrak-service', 'dosya/getDosyaListByKriter', {});
      const rows = response?.data ?? response?.sonuc ?? (Array.isArray(response) ? response : []);
      if (!Array.isArray(rows) || rows.length === 0) {
        console.warn('[Hukuk Asistanı] Dosya listesi boş döndü. Ham yanıt:', response);
        return await fail('UYAP dosya listesi boş döndü; istek biçimi UYAP ile uyuşmuyor olabilir.');
      }
      const dosyalar = rows.map(mapDosyaRow).filter((d) => d.uyap_dosya_no);
      const res = await send({ type: 'SYNC_CASE_FILES', dosyalar });
      if (!res?.ok) {
        // Our own backend refused or is unreachable: nothing to report to it.
        const message = res?.error || 'Hukuk Asistanı sunucusuna ulaşılamadı.';
        await send({ type: 'RECORD_OUTCOME', outcome: { ok: false, message } });
        return { ok: false, message };
      }
      const message = `${res.data.synced} dosya senkronize edildi.`;
      console.info(`[Hukuk Asistanı] ${message}`);
      await send({ type: 'RECORD_OUTCOME', outcome: { ok: true, message } });
      return { ok: true, message };
    } catch (err) {
      return await fail(err.message || 'UYAP verileri okunamadı.');
    } finally {
      running = false;
    }
  }

  // The popup's "Şimdi senkronize et" button.
  chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (message.type !== 'SYNC_NOW') return false;
    syncDosyalar().then(sendResponse);
    return true;
  });

  // Re-check periodically rather than only on load — the SPA navigates
  // client-side (no full page reload) once the lawyer is inside the portal,
  // so document_idle alone won't catch every point where syncing is useful.
  setTimeout(syncDosyalar, 2000);
  setInterval(syncDosyalar, SYNC_INTERVAL_MS);
})();
