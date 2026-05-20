// Guard against duplicate registration when the extension re-injects this
// script into tabs that were open before the extension was loaded/reloaded.
if (!window.__mlTranslationLoaded) {
  window.__mlTranslationLoaded = true;

  chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
    if (message.type === 'SHOW_TRANSLATION') {
      showTranslationPopup(
        message.original,
        message.translation,
        message.latency,
        message.cached
      );
    } else if (message.type === 'SHOW_ERROR') {
      showErrorPopup(message.message);
    } else if (message.type === 'GET_SELECTED_TEXT') {
      sendResponse({ selectedText: window.getSelection().toString() });
      return true;
    } else if (message.type === 'START_SNIP') {
      startSnipMode();
      sendResponse({ success: true });
      return true;
    }
  });

  // ── Translation popup ──────────────────────────────────────────────────────

  function showTranslationPopup(original, translation, latency, cached) {
    const existing = document.getElementById('ml-translation-popup');
    if (existing) existing.remove();

    const popup = document.createElement('div');
    popup.id = 'ml-translation-popup';
    popup.className = 'ml-translation-popup';

    popup.innerHTML = `
      <div class="translation-header">
        <span class="translation-drag-handle" title="Drag to move">&#9776;</span>
        <span class="translation-title">Translation</span>
        <span class="translation-close" title="Close">&times;</span>
      </div>
      <div class="translation-content">
        <div class="translation-section">
          <div class="translation-label">Original:</div>
          <div class="translation-text translation-original">${escapeHtml(original)}</div>
        </div>
        <div class="translation-arrow">&#x2193;</div>
        <div class="translation-section">
          <div class="translation-label">Translation:</div>
          <div class="translation-text translation-result">${escapeHtml(translation)}</div>
        </div>
      </div>
      <div class="translation-meta">
        ${latency}ms ${cached ? '&bull; cached' : ''}
      </div>
    `;

    // Append off-screen first to measure actual rendered height
    popup.style.visibility = 'hidden';
    popup.style.position = 'fixed';
    popup.style.top = '0';
    popup.style.left = '0';
    document.body.appendChild(popup);

    const popupW = popup.offsetWidth;
    const popupH = popup.offsetHeight;
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const margin = 10;

    const selection = window.getSelection();
    if (selection && selection.rangeCount > 0) {
      const rect = selection.getRangeAt(0).getBoundingClientRect();
      const left = Math.max(margin, Math.min(rect.left, vw - popupW - margin));
      let top = rect.bottom + margin;
      if (top + popupH > vh - margin) top = rect.top - popupH - margin;
      top = Math.max(margin, top);
      popup.style.left = left + 'px';
      popup.style.top = top + 'px';
    } else {
      popup.style.left = '50%';
      popup.style.top = '50%';
      popup.style.transform = 'translate(-50%, -50%)';
    }

    popup.style.visibility = '';

    // Make the popup draggable by its header
    makeDraggable(popup);

    // Close on X button
    popup.querySelector('.translation-close').addEventListener('click', () => popup.remove());

    // Close on click outside (suppressed for one tick after a drag ends)
    document.addEventListener('click', function closeOnClickOutside(e) {
      if (!popup.contains(e.target)) {
        popup.remove();
        document.removeEventListener('click', closeOnClickOutside);
      }
    });
  }

  // ── Error popup ────────────────────────────────────────────────────────────

  function showErrorPopup(message) {
    const existing = document.getElementById('ml-translation-popup');
    if (existing) existing.remove();

    const popup = document.createElement('div');
    popup.id = 'ml-translation-popup';
    popup.className = 'ml-translation-popup ml-translation-error';

    popup.innerHTML = `
      <div class="translation-header">
        <span class="translation-drag-handle" title="Drag to move">&#9776;</span>
        <span class="translation-title">Error</span>
        <span class="translation-close" title="Close">&times;</span>
      </div>
      <div class="translation-content">
        <div class="translation-text">${escapeHtml(message)}</div>
      </div>
    `;

    popup.style.position = 'fixed';
    popup.style.left = '50%';
    popup.style.top = '20%';
    popup.style.transform = 'translateX(-50%)';
    popup.style.visibility = 'hidden';
    document.body.appendChild(popup);
    popup.style.visibility = '';

    makeDraggable(popup);
    popup.querySelector('.translation-close').addEventListener('click', () => popup.remove());
    setTimeout(() => { if (document.body.contains(popup)) popup.remove(); }, 6000);
  }

  // ── Drag-to-move ───────────────────────────────────────────────────────────

  function makeDraggable(popup) {
    const header = popup.querySelector('.translation-header');
    let isDragging = false;
    let hasMoved = false;
    let ox = 0, oy = 0;

    const onMove = (e) => {
      if (!isDragging) return;
      hasMoved = true;
      const x = Math.max(0, Math.min(e.clientX - ox, window.innerWidth - popup.offsetWidth));
      const y = Math.max(0, Math.min(e.clientY - oy, window.innerHeight - popup.offsetHeight));
      popup.style.left = x + 'px';
      popup.style.top = y + 'px';
    };

    const onUp = () => {
      if (!isDragging) return;
      isDragging = false;
      header.style.cursor = 'grab';
      document.removeEventListener('mousemove', onMove);
      document.removeEventListener('mouseup', onUp);

      if (hasMoved) {
        // Intercept the post-drag click in the capture phase so the
        // "click outside → close" handler doesn't immediately close the popup.
        document.addEventListener('click', (e) => e.stopPropagation(),
          { capture: true, once: true });
      }
    };

    header.addEventListener('mousedown', (e) => {
      if (e.target.closest('.translation-close')) return;

      // Resolve any transform-based centering into explicit coordinates
      const rect = popup.getBoundingClientRect();
      popup.style.left = rect.left + 'px';
      popup.style.top = rect.top + 'px';
      popup.style.transform = 'none';

      isDragging = true;
      hasMoved = false;
      ox = e.clientX - rect.left;
      oy = e.clientY - rect.top;
      header.style.cursor = 'grabbing';

      document.addEventListener('mousemove', onMove);
      document.addEventListener('mouseup', onUp);
      e.preventDefault(); // prevent text selection while dragging
    });
  }

  // ── Helpers ────────────────────────────────────────────────────────────────

  function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
  }

  // ── Snip OCR Mode ──────────────────────────────────────────────────────────

  let loadingIndicator = null;

  function showLoadingIndicator() {
    if (loadingIndicator) loadingIndicator.remove();
    
    loadingIndicator = document.createElement('div');
    loadingIndicator.id = 'ml-translation-loading';
    loadingIndicator.style.cssText = `
      position: fixed;
      top: 50%;
      left: 50%;
      transform: translate(-50%, -50%);
      background: rgba(0, 0, 0, 0.85);
      color: white;
      padding: 16px 24px;
      border-radius: 12px;
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
      font-size: 15px;
      display: flex;
      align-items: center;
      gap: 12px;
      z-index: 2147483647;
      box-shadow: 0 4px 20px rgba(0, 0, 0, 0.3);
    `;
    
    loadingIndicator.innerHTML = `
      <svg width="20" height="20" viewBox="0 0 50 50" style="animation: ml-spin 1s linear infinite;">
        <circle cx="25" cy="25" r="20" fill="none" stroke="#4CAF50" stroke-width="5" stroke-dasharray="80 200" stroke-linecap="round"></circle>
      </svg>
      <span>Performing OCR & Translating...</span>
    `;

    if (!document.getElementById('ml-spin-style')) {
      const style = document.createElement('style');
      style.id = 'ml-spin-style';
      style.textContent = `
        @keyframes ml-spin {
          0% { transform: rotate(0deg); }
          100% { transform: rotate(360deg); }
        }
      `;
      document.head.appendChild(style);
    }
    
    document.body.appendChild(loadingIndicator);
  }

  function hideLoadingIndicator() {
    if (loadingIndicator) {
      loadingIndicator.remove();
      loadingIndicator = null;
    }
  }

  function cropImage(dataUrl, x, y, w, h) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => {
        const cropCanvas = document.createElement('canvas');
        cropCanvas.width = w;
        cropCanvas.height = h;
        const cropCtx = cropCanvas.getContext('2d');

        const dpr = window.devicePixelRatio || 1;
        cropCtx.drawImage(
          img,
          x * dpr,
          y * dpr,
          w * dpr,
          h * dpr,
          0,
          0,
          w,
          h
        );
        resolve(cropCanvas.toDataURL('image/png'));
      };
      img.onerror = (e) => reject(new Error('Failed to load captured image for cropping'));
      img.src = dataUrl;
    });
  }

  function startSnipMode() {
    if (document.getElementById('ml-snip-canvas-overlay')) return;

    // Create canvas overlay
    const canvas = document.createElement('canvas');
    canvas.id = 'ml-snip-canvas-overlay';
    canvas.className = 'ml-snip-canvas-overlay';
    
    // Create instructions tooltip
    const instructions = document.createElement('div');
    instructions.className = 'ml-snip-instructions';
    instructions.textContent = 'Drag a box over text to translate • Esc to cancel';
    
    document.body.appendChild(canvas);
    document.body.appendChild(instructions);

    const ctx = canvas.getContext('2d');
    
    function resizeCanvas() {
      canvas.width = window.innerWidth;
      canvas.height = window.innerHeight;
      drawOverlay();
    }
    
    let isDrawing = false;
    let startX = 0, startY = 0;
    let currentX = 0, currentY = 0;

    function drawOverlay() {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      
      ctx.fillStyle = 'rgba(0, 0, 0, 0.4)';
      ctx.fillRect(0, 0, canvas.width, canvas.height);

      if (isDrawing) {
        const x = Math.min(startX, currentX);
        const y = Math.min(startY, currentY);
        const w = Math.abs(startX - currentX);
        const h = Math.abs(startY - currentY);

        ctx.clearRect(x, y, w, h);

        ctx.strokeStyle = '#4CAF50';
        ctx.lineWidth = 2;
        ctx.setLineDash([6, 4]);
        ctx.strokeRect(x, y, w, h);
      }
    }

    resizeCanvas();
    window.addEventListener('resize', resizeCanvas);

    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        cleanup();
      }
    };
    window.addEventListener('keydown', onKeyDown);

    function cleanup() {
      window.removeEventListener('resize', resizeCanvas);
      window.removeEventListener('keydown', onKeyDown);
      canvas.remove();
      instructions.remove();
    }

    canvas.addEventListener('mousedown', (e) => {
      if (e.button !== 0) return;
      isDrawing = true;
      startX = e.clientX;
      startY = e.clientY;
      currentX = startX;
      currentY = startY;
      drawOverlay();
    });

    canvas.addEventListener('mousemove', (e) => {
      if (!isDrawing) return;
      currentX = e.clientX;
      currentY = e.clientY;
      drawOverlay();
    });

    canvas.addEventListener('mouseup', async (e) => {
      if (!isDrawing) return;
      isDrawing = false;
      
      const x = Math.min(startX, e.clientX);
      const y = Math.min(startY, e.clientY);
      const w = Math.abs(startX - e.clientX);
      const h = Math.abs(startY - e.clientY);

      cleanup();

      if (w < 10 || h < 10) return;

      showLoadingIndicator();
      
      try {
        const response = await chrome.runtime.sendMessage({ type: 'CAPTURE_VISIBLE_TAB' });
        if (!response || !response.dataUrl) {
          throw new Error(response?.error || 'Could not capture browser tab.');
        }

        const croppedBase64 = await cropImage(response.dataUrl, x, y, w, h);
        
        const settings = await new Promise(resolve => {
          chrome.storage.sync.get(['sourceLang', 'targetLang'], resolve);
        });
        const sourceLang = settings.sourceLang || 'auto';
        const targetLang = settings.targetLang || 'es';

        const ocrResult = await chrome.runtime.sendMessage({
          type: 'OCR_TRANSLATE',
          image: croppedBase64,
          sourceLang,
          targetLang
        });

        hideLoadingIndicator();

        if (ocrResult.success) {
          if (ocrResult.data.extracted_text) {
            showTranslationPopup(
              ocrResult.data.extracted_text,
              ocrResult.data.translation,
              ocrResult.data.latency_ms,
              ocrResult.data.cached
            );
          } else {
            showErrorPopup('No text detected in the selected area.');
          }
        } else {
          showErrorPopup(ocrResult.error || 'OCR Translation failed.');
        }
      } catch (err) {
        hideLoadingIndicator();
        console.error(err);
        showErrorPopup(err.message || 'Failed to capture or translate selected region.');
      }
    });
  }

} // end __mlTranslationLoaded guard
