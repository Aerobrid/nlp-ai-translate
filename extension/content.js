// Guard against duplicate registration when the extension re-injects this
// script into tabs that were open before the extension was loaded/reloaded.
if (!window.__mlTranslationLoaded) {
  window.__mlTranslationLoaded = true;

  chrome.runtime.onMessage.addListener((message) => {
    if (message.type === 'SHOW_TRANSLATION') {
      showTranslationPopup(
        message.original,
        message.translation,
        message.latency,
        message.cached
      );
    } else if (message.type === 'SHOW_ERROR') {
      showErrorPopup(message.message);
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

} // end __mlTranslationLoaded guard
