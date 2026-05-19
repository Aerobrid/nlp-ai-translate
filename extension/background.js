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

async function getApiUrl() {
  const { apiUrl } = await chrome.storage.sync.get(['apiUrl']);
  if (typeof apiUrl === 'string' && apiUrl.trim()) {
    return normalizeApiUrl(apiUrl);
  }
  return DEFAULT_API_URL;
}

// Create context menu — selection translate only
// (Page translation removed: Helsinki-NLP CPU inference on 200 text nodes
//  takes 30-60s which is impractical. Highlight-to-translate is fast ~3-4s
//  first hit, ~5ms cached.)
chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: 'translateSelection',
    title: 'Translate "%s"',
    contexts: ['selection']
  });
});

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  if (info.menuItemId === 'translateSelection') {
    await handleSelectionTranslation(info, tab);
  }
});

async function handleSelectionTranslation(info, tab) {
  const selectedText = info.selectionText;
  if (!selectedText?.trim()) return;

  const { sourceLang = 'auto', targetLang = 'es' } = await chrome.storage.sync.get(['sourceLang', 'targetLang']);

  try {
    const result = await translateText(selectedText, sourceLang, targetLang);
    await sendToTab(tab.id, {
      type: 'SHOW_TRANSLATION',
      original: selectedText,
      translation: result.translation,
      latency: result.latency_ms,
      cached: result.cached
    });
  } catch (error) {
    console.error('Translation error:', error);
    await sendToTab(tab.id, {
      type: 'SHOW_ERROR',
      message: error.message || 'Translation failed. Check that the API is running.'
    });
  }
}

async function translateText(text, sourceLang, targetLang) {
  const apiUrl = await getApiUrl();
  const translateUrl = `${apiUrl}/v1/translate`;
  
  const response = await fetch(translateUrl, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text, source_lang: sourceLang, target_lang: targetLang })
  });

  if (!response.ok) {
    let detail = response.statusText;
    try { const e = await response.json(); detail = e.detail || detail; } catch (_) {}
    throw new Error(detail);
  }

  return response.json();
}

// Send a message to a tab's content script.
// If the content script isn't loaded (tab existed before the extension was
// reloaded/reinstalled), inject it first then retry.
async function sendToTab(tabId, message) {
  try {
    await chrome.tabs.sendMessage(tabId, message);
  } catch (err) {
    if (!err.message?.includes('Could not establish connection')) return;
    try {
      await chrome.scripting.executeScript({ target: { tabId }, files: ['content.js'] });
      await chrome.scripting.insertCSS({ target: { tabId }, files: ['styles.css'] });
      await chrome.tabs.sendMessage(tabId, message);
    } catch (_) {
      // Protected page (chrome://, about:, etc.) — ignore
    }
  }
}

// Single-text translation for popup/options page use
chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
  if (request.type === 'SET_API_URL') {
    const value = normalizeApiUrl(request.apiUrl);
    // Validate URL format
    try {
      new URL(value || DEFAULT_API_URL);
      chrome.storage.sync.set({ apiUrl: value || DEFAULT_API_URL }, () => {
        sendResponse({ success: true });
      });
    } catch (e) {
      sendResponse({ success: false, error: 'Invalid URL format' });
    }
    return true;
  }

  if (request.type === 'TRANSLATE_TEXT') {
    translateText(request.text, request.sourceLang, request.targetLang)
      .then(result => sendResponse({ success: true, data: result }))
      .catch(error => sendResponse({ success: false, error: error.message }));
    return true;
  }
});
