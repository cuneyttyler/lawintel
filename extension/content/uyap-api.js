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
// NOT CONFIRMED (needs a real logged-in session to verify — this environment
// had no UYAP account to test against):
//   - The exact request-body/"kriter" field names getDosyaListByKriter expects.
//   - Whether the response for a lawyer's own dosya list is scoped by
//     the endpoint itself or needs an explicit personnel/avukat id in the body.
//
// This file is written to fail LOUDLY and INFORMATIVELY (console.error with
// the full response body) rather than silently — UYAP's backend framework
// (same "tr.gov.adalet.core" family seen on karararama.yargitay.gov.tr) tends
// to return descriptive Turkish validation errors, which is exactly the
// signal needed to fill in the one remaining unknown above.

(function () {
  const GATEWAY_BASE = 'https://arasta.adalet.gov.tr/kapi';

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
      throw new Error(`UYAP API hatası: ${res.status}`);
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
      taraflar: [],
      raw_payload: row,
    };
  }

  async function syncDosyalar() {
    if (!isAuthenticated()) {
      console.info('[Hukuk Asistanı] UYAP oturumu bulunamadı, senkronizasyon atlandı.');
      return;
    }
    try {
      const response = await callGateway('evrak-service', 'dosya/getDosyaListByKriter', {});
      const rows = response?.data ?? response?.sonuc ?? (Array.isArray(response) ? response : []);
      if (!Array.isArray(rows) || rows.length === 0) {
        console.warn('[Hukuk Asistanı] Dosya listesi boş döndü — istek gövdesi (kriter alanları) doğrulanmalı. Ham yanıt:', response);
        return;
      }
      const dosyalar = rows.map(mapDosyaRow);
      chrome.runtime.sendMessage({ type: 'SYNC_CASE_FILES', dosyalar }, (res) => {
        if (!res?.ok) console.warn('[Hukuk Asistanı] Senkronizasyon başarısız:', res?.error);
        else console.info(`[Hukuk Asistanı] ${res.data.synced} dosya senkronize edildi.`);
      });
    } catch (err) {
      console.error('[Hukuk Asistanı] Dosya sorgulama başarısız:', err);
    }
  }

  // Re-check periodically rather than only on load — the SPA navigates
  // client-side (no full page reload) once the lawyer is inside the portal,
  // so document_idle alone won't catch every point where syncing is useful.
  setTimeout(syncDosyalar, 2000);
  setInterval(syncDosyalar, 5 * 60 * 1000);
})();
