// Load saved settings
chrome.storage.sync.get(['sourceLang', 'targetLang'], (data) => {
  if (data.sourceLang) {
    document.getElementById('sourceLang').value = data.sourceLang;
  }
  if (data.targetLang) {
    document.getElementById('targetLang').value = data.targetLang;
  }
});

// Save settings
document.getElementById('saveBtn').addEventListener('click', () => {
  const sourceLang = document.getElementById('sourceLang').value;
  const targetLang = document.getElementById('targetLang').value;

  chrome.storage.sync.set({ sourceLang, targetLang }, () => {
    const status = document.getElementById('status');
    status.className = 'status success';
    status.textContent = 'Settings saved successfully!';

    setTimeout(() => {
      status.textContent = '';
      status.className = 'status';
    }, 3000);
  });
});
