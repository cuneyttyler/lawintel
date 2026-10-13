// Popup logic for pairing (technical.md §12.1): load any saved settings,
// let the user paste a device token generated in-app, save to
// chrome.storage.local. The token never touches anywhere else in the
// extension except background.js's outgoing Authorization header.

const apiBaseInput = document.getElementById('apiBase');
const tokenInput = document.getElementById('token');
const statusEl = document.getElementById('status');
const saveButton = document.getElementById('save');

async function load() {
  const { deviceToken, apiBase } = await chrome.storage.local.get(['deviceToken', 'apiBase']);
  if (apiBase) apiBaseInput.value = apiBase;
  if (deviceToken) {
    tokenInput.value = deviceToken;
    statusEl.textContent = '✅ Bağlı';
    statusEl.style.color = '#0d7a5f';
  }
}

async function save() {
  const apiBase = apiBaseInput.value.trim() || 'http://127.0.0.1:5001/api/v1';
  const deviceToken = tokenInput.value.trim();
  if (!deviceToken) {
    statusEl.textContent = 'Lütfen bir cihaz token’ı girin.';
    statusEl.style.color = '#b3261e';
    return;
  }
  await chrome.storage.local.set({ apiBase, deviceToken });
  statusEl.textContent = '✅ Kaydedildi. UYAP Avukat Portal sayfasını yenileyin.';
  statusEl.style.color = '#0d7a5f';
}

saveButton.addEventListener('click', save);
load();
