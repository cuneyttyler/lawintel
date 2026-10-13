// Owns the sync API calls and the device token (technical.md §12.1/§12.2).
// Content scripts never talk to our backend directly — they only read the
// UYAP page DOM and pass extracted data here via chrome.runtime.sendMessage,
// so this file is the only place that needs to know the API base URL or
// hold the token.

const DEFAULT_API_BASE = 'http://127.0.0.1:5001/api/v1'; // TODO: swap for the production URL before publishing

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
  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new Error(`Senkronizasyon hatası (${res.status}): ${text}`);
  }
  return res.json();
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  const handlers = {
    SYNC_CASE_FILES: () => apiPost('/uyap/sync/case-files/', { dosyalar: message.dosyalar }),
    SYNC_HEARINGS: () => apiPost(`/uyap/sync/case-files/${message.caseFileId}/hearings/`, { hearings: message.hearings }),
    SYNC_DOCUMENTS: () => apiPost(`/uyap/sync/case-files/${message.caseFileId}/documents/`, { documents: message.documents }),
  };

  const handler = handlers[message.type];
  if (!handler) return false;

  handler()
    .then((data) => sendResponse({ ok: true, data }))
    .catch((error) => sendResponse({ ok: false, error: error.message }));
  return true; // keep the message channel open for the async response
});
