// Popup: pairing (paste the device token generated in the app), a manual
// "sync now", and what the last sync did. The token is stored in
// chrome.storage.local and leaves the extension only in background.js's
// Authorization header.

const apiBaseInput = document.getElementById('apiBase');
const tokenInput = document.getElementById('token');
const statusEl = document.getElementById('status');
const lastSyncEl = document.getElementById('lastSync');
const saveButton = document.getElementById('save');
const syncButton = document.getElementById('syncNow');

const GREEN = '#0d7a5f';
const RED = '#b3261e';

function show(message, color) {
  statusEl.textContent = message;
  statusEl.style.color = color;
}

function showLastSync(lastSync) {
  if (!lastSync) {
    lastSyncEl.textContent = 'Henüz senkronizasyon yapılmadı.';
    return;
  }
  const when = new Date(lastSync.at).toLocaleString('tr-TR');
  lastSyncEl.textContent = `Son deneme (${when}): ${lastSync.message}`;
  lastSyncEl.style.color = lastSync.ok ? GREEN : RED;
}

async function load() {
  const { deviceToken, apiBase, lastSync } = await chrome.storage.local.get(['deviceToken', 'apiBase', 'lastSync']);
  if (apiBase) apiBaseInput.value = apiBase;
  if (deviceToken) {
    tokenInput.value = deviceToken;
    show('✅ Bağlı', GREEN);
  }
  syncButton.disabled = !deviceToken;
  showLastSync(lastSync);
}

async function save() {
  const apiBase = apiBaseInput.value.trim();
  const deviceToken = tokenInput.value.trim();
  if (!deviceToken) {
    show('Lütfen bir cihaz token’ı girin.', RED);
    return;
  }
  // An empty address means "use the built-in one" (background.js).
  if (apiBase) await chrome.storage.local.set({ apiBase });
  else await chrome.storage.local.remove('apiBase');
  await chrome.storage.local.set({ deviceToken });
  syncButton.disabled = false;
  show('✅ Kaydedildi. UYAP Avukat Portal açıkken "Şimdi senkronize et"e basabilirsiniz.', GREEN);
}

async function syncNow() {
  const tabs = await chrome.tabs.query({ url: 'https://avukat.uyap.gov.tr/*' });
  if (tabs.length === 0) {
    show('Önce UYAP Avukat Portal\'ı bir sekmede açıp giriş yapın.', RED);
    return;
  }
  syncButton.disabled = true;
  show('Senkronize ediliyor…', '#6b6b74');
  try {
    const result = await chrome.tabs.sendMessage(tabs[0].id, { type: 'SYNC_NOW' });
    show(result?.message || 'Yanıt alınamadı.', result?.ok ? GREEN : RED);
  } catch {
    // The content script is not in the tab yet (opened before the extension was installed).
    show('UYAP sekmesini yenileyip yeniden deneyin.', RED);
  } finally {
    syncButton.disabled = false;
    const { lastSync } = await chrome.storage.local.get('lastSync');
    showLastSync(lastSync);
  }
}

saveButton.addEventListener('click', save);
syncButton.addEventListener('click', syncNow);
load();
