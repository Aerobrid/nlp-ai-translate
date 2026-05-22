// Page translation module
(function() {
  'use strict';

  // constants
  const MAX_TEXT_NODES = 200;
  const BATCH_SIZE = 25;
  const BATCH_TIMEOUT_MS = 60000;  // 60s hard timeout per batch
  const KEEPALIVE_INTERVAL_MS = 20000; // ping every 20s to prevent SW termination
  const MAX_RETRIES = 2;

  class PageTranslator {
    constructor() {
      this.isTranslating = false;
      this.originalTexts = new Map();
    }

    async translatePage(sourceLang, targetLang) {
      if (this.isTranslating) return;

      this.isTranslating = true;
      this.showLoadingIndicator('Scanning page...');

      try {
        const textNodes = this.getTextNodes(document.body).slice(0, MAX_TEXT_NODES);
        const texts = textNodes.map(n => n.textContent.trim()).filter(t => t.length > 0);

        if (texts.length === 0) {
          this.showNotification('No translatable text found on this page.', 'error');
          return;
        }

        const batches = [];
        for (let i = 0; i < texts.length; i += BATCH_SIZE) {
          batches.push(texts.slice(i, i + BATCH_SIZE));
        }

        let allTranslations = [];
        for (let i = 0; i < batches.length; i++) {
          this.updateLoadingText(`Translating batch ${i + 1} of ${batches.length}...`);
          const data = await this.batchTranslate(batches[i], sourceLang, targetLang);
          allTranslations = allTranslations.concat(data.translations);
        }

        let applied = 0;
        for (const node of textNodes) {
          if (node.textContent.trim().length > 0) {
            const t = allTranslations[applied];
            if (t) {
              this.originalTexts.set(node, node.textContent);
              node.textContent = t.translation;
            }
            applied++;
          }
        }

        this.showNotification(`Translated ${applied} text segments`, 'success');

      } catch (error) {
        console.error('Page translation failed:', error);
        this.showNotification('Page translation failed: ' + error.message, 'error');
      } finally {
        this.hideLoadingIndicator();
        this.isTranslating = false;
      }
    }

    // Route through the background service worker via a long-lived port.
    // Ports bypass mixed-content blocking (HTTPS page → HTTP localhost) and
    // keep the MV3 service worker alive while the connection is open.
    //
    // Keepalive pings are sent every 20s so Chrome doesn't kill the SW while
    // it waits for the ML API response. If the SW is still terminated, the
    // onDisconnect handler retries up to MAX_RETRIES times.
    batchTranslate(texts, sourceLang, targetLang) {
      return new Promise((resolve, reject) => {
        const attempt = (retriesLeft) => {
          let settled = false;
          const settle = (fn, val) => {
            if (!settled) { settled = true; fn(val); }
          };

          const port = chrome.runtime.connect({ name: 'batch-translate' });

          // Keepalive: send a ping before the SW's ~30s idle timeout fires
          const keepalive = setInterval(() => {
            try { port.postMessage({ type: 'keepalive' }); } catch (_) {}
          }, KEEPALIVE_INTERVAL_MS);

          const timer = setTimeout(() => {
            clearInterval(keepalive);
            port.disconnect();
            settle(reject, new Error('Batch timed out — try on a smaller page'));
          }, BATCH_TIMEOUT_MS);

          port.onMessage.addListener((msg) => {
            if (msg.type === 'keepalive-ack') return; // ignore pings
            clearTimeout(timer);
            clearInterval(keepalive);
            port.disconnect();
            msg.success
              ? settle(resolve, msg.data)
              : settle(reject, new Error(msg.error || 'Translation failed'));
          });

          port.onDisconnect.addListener(() => {
            clearTimeout(timer);
            clearInterval(keepalive);
            if (settled) return; // normal disconnect triggered by us after success

            // Service worker was terminated unexpectedly mid-request
            if (retriesLeft > 0) {
              console.warn(`SW terminated mid-batch — retrying (${retriesLeft} left)`);
              attempt(retriesLeft - 1);
              settled = true; // prevent double-settlement when next attempt resolves
            } else {
              settle(reject, new Error('Service worker was terminated. Please try again.'));
            }
          });

          // Prefix the actual payload so background can distinguish it from pings
          port.postMessage({ type: 'batch', texts, sourceLang, targetLang });
        };

        attempt(MAX_RETRIES);
      });
    }

    getTextNodes(element) {
      const skip = new Set(['script', 'style', 'noscript', 'iframe', 'object', 'svg', 'canvas']);
      const nodes = [];
      const walk = document.createTreeWalker(element, NodeFilter.SHOW_TEXT, {
        acceptNode(node) {
          const p = node.parentElement;
          if (!p || skip.has(p.tagName.toLowerCase())) return NodeFilter.FILTER_REJECT;
          const t = node.textContent.trim();
          if (t.length < 3 || /^[\d\s\W]+$/.test(t)) return NodeFilter.FILTER_REJECT;
          return NodeFilter.FILTER_ACCEPT;
        }
      });
      let n;
      while ((n = walk.nextNode())) nodes.push(n);
      return nodes;
    }

    showLoadingIndicator(message) {
      this.hideLoadingIndicator();
      const el = document.createElement('div');
      el.id = 'ml-page-translation-loading';
      el.innerHTML = `<div class="loading-content">
        <div class="loading-spinner"></div>
        <div class="loading-text" id="ml-loading-text">${message}</div>
      </div>`;
      document.body.appendChild(el);
    }

    updateLoadingText(message) {
      const el = document.getElementById('ml-loading-text');
      if (el) el.textContent = message;
    }

    hideLoadingIndicator() {
      document.getElementById('ml-page-translation-loading')?.remove();
    }

    showNotification(message, type) {
      const el = document.createElement('div');
      el.className = `ml-page-notification ml-page-notification-${type}`;
      el.textContent = message;
      document.body.appendChild(el);
      setTimeout(() => el.remove(), 5000);
    }
  }

  window.pageTranslator = new PageTranslator();
})();
