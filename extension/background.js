// Owns every call to OUR backend and the device token (technical.md §12).
// Content scripts never talk to the backend directly: they read UYAP and
// pass what they found here via chrome.runtime.sendMessage, so this file is
// the only place that knows the API address or holds the token.

// Replaced with the production address by build.mjs; this value is for
// local development.
const DEFAULT_API_BASE = 'http://127.0.0.1:5001/api/v1';

async function getSettings() {
  const { deviceToken, apiBase } = await chrome.storage.local.get(['deviceToken', 'apiBase']);
  return { deviceToken, apiBase: apiBase || DEFAULT_API_BASE };
}

async function apiPost(path, body) {
  const { deviceToken, apiBase } = await getSettings();
  if (!deviceToken) {
    throw new Error("Cihaz token'ı ayarlanmamış. Eklenti simgesine tıklayıp token girin.");
  }
  const res = await fetch(`${apiBase}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${deviceToken}` },
    body: JSON.stringify(body),
  });
  if (res.status === 401 || res.status === 403) {
    throw new Error("Cihaz token'ı geçersiz veya iptal edilmiş. Hukuk Asistanı'nda yeni bir token oluşturun.");
  }
  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new Error(`Hukuk Asistanı sunucusu hata verdi (${res.status}): ${text.slice(0, 200)}`);
  }
  return res.status === 204 ? null : res.json();
}

// What the popup shows: when the last attempt was and how it went.
async function recordOutcome(outcome) {
  await chrome.storage.local.set({ lastSync: { at: new Date().toISOString(), ...outcome } });
}

const handlers = {
  SYNC_CASE_FILES: (m) => apiPost('/uyap/sync/case-files/', { dosyalar: m.dosyalar }),
  SYNC_PARTIES: (m) => apiPost(`/uyap/sync/case-files/${m.caseFileId}/parties/`, { parties: m.parties }),
  SYNC_HEARINGS: (m) => apiPost(`/uyap/sync/case-files/${m.caseFileId}/hearings/`, { hearings: m.hearings }),
  SYNC_EVENTS: (m) => apiPost(`/uyap/sync/case-files/${m.caseFileId}/events/`, { events: m.events }),
  SYNC_DOCUMENTS: (m) => apiPost(`/uyap/sync/case-files/${m.caseFileId}/documents/`, { documents: m.documents }),
  // The content script could not read UYAP: tell the backend, which shows it
  // under Ayarlar → UYAP Bağlantısı and notifies the lawyer.
  REPORT_ERROR: (m) => apiPost('/uyap/sync/status/', { error: m.error }),
  RECORD_OUTCOME: (m) => recordOutcome(m.outcome),
};

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  const handler = handlers[message.type];
  if (!handler) return false;

  Promise.resolve(handler(message))
    .then((data) => sendResponse({ ok: true, data }))
    .catch((error) => sendResponse({ ok: false, error: error.message }));
  return true; // keep the message channel open for the async response
});
