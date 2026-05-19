const DEFAULT_API_URL = 'http://localhost:8000';

function normalizeApiUrl(apiUrl) {
  const value = (apiUrl || '').trim();
  if (!value) {
    return DEFAULT_API_URL;
  }

  return value
    .replace(/\/$/, '')
    .replace(/\/v1\/translate$/i, '')
    .replace(/\/v1\/translate\/$/i, '');
}

// Load saved settings
chrome.storage.sync.get(['sourceLang', 'targetLang', 'apiUrl'], (data) => {
  if (data.sourceLang) {
    document.getElementById('sourceLang').value = data.sourceLang;
  }
  if (data.targetLang) {
    document.getElementById('targetLang').value = data.targetLang;
  }
  document.getElementById('apiUrl').value = normalizeApiUrl(data.apiUrl);
});

// Save settings
document.getElementById('saveBtn').addEventListener('click', () => {
  const sourceLang = document.getElementById('sourceLang').value;
  const targetLang = document.getElementById('targetLang').value;
  const apiUrl = normalizeApiUrl(document.getElementById('apiUrl').value);

  chrome.storage.sync.set({ sourceLang, targetLang, apiUrl }, () => {
    chrome.runtime.sendMessage({ type: 'SET_API_URL', apiUrl });

    const status = document.getElementById('status');
    status.className = 'status success';
    status.textContent = 'Settings saved successfully!';

    setTimeout(() => {
      status.textContent = '';
      status.className = 'status';
    }, 3000);
  });
});
