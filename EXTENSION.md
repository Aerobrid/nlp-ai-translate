# Chrome Extension Setup & Deployment

## Development Setup

### 1. Load Extension in Chrome (Local Testing)

1. Open `chrome://extensions/`
2. Enable "Developer mode" (top right toggle)
3. Click "Load unpacked"
4. Select the `extension/` folder from this repository
5. The extension should appear in your extensions list

### 2. Configure API URL

1. Click the extension icon in the Chrome toolbar
2. Configure:
   - **Source Language:** English
   - **Target Language:** Spanish
   - **API URL:** `http://localhost:8000`
3. Click "Save"

### 3. Test Translation

1. Go to any website (e.g., Google, Wikipedia)
2. Select any text
3. Right-click → "Translate [selected text]"
4. A translation popup should appear with results from the local API

---

## Production Deployment

### 1. Build & Package Extension

```bash
cd extension/

# Create a ZIP file for Chrome Web Store submission
zip -r translation-extension.zip . \
  -x "*.git*" \
  -x "*.md" \
  -x ".DS_Store"
```

### 2. Submit to Chrome Web Store

1. Go to [Chrome Web Store Developer Dashboard](https://chrome.google.com/webstore/devconsole/)
2. Click "New Item"
3. Upload `translation-extension.zip`
4. Fill in:
   - **Name:** ML Translation Extension
   - **Short description:** Translate selected text using AI-powered translation
   - **Detailed description:**
     ```
     Instantly translate selected text on any website using advanced 
     machine learning models. Supports English, Spanish, French, German, 
     Chinese, and Japanese.
     
     Features:
     - Fast in-page translation (highlight text, right-click to translate)
     - Configurable source and target languages
     - 7-day caching for repeated translations
     - API performance metrics included
     
     All translations are processed by our secure backend API.
     ```
   - **Category:** Productivity
   - **Language:** English
   - **Website:** (your website)
5. Upload screenshots:
   - Screenshot 1: Translation popup in action
   - Screenshot 2: Settings/options page
6. Click "Submit for review"

### 3. Configure Production API Endpoint

Before submitting to Chrome Web Store, configure the API URL that users will use.

Update `extension/popup.js`:

```javascript
const DEFAULT_API_URL = 'https://translate-api.example.com'; // Your Oracle VPS domain
```

Or better: Let users configure the API URL in the popup settings.

---

## Environment Variables for Extension

The extension stores these in `chrome.storage.sync` (synced across user's devices):

| Variable | Default | Purpose |
|----------|---------|---------|
| `apiUrl` | `http://localhost:8000` | Base URL of translation API |
| `sourceLang` | `en` | Source language code |
| `targetLang` | `es` | Target language code |

---

## API Endpoint Reference

The extension calls these endpoints on the API:

### Translate Single Text

```javascript
POST /v1/translate
Content-Type: application/json

{
  "text": "Hello world",
  "source_lang": "en",
  "target_lang": "es"
}

Response:
{
  "translation": "Hola mundo",
  "latency_ms": 145,
  "cached": false,
  "source_lang": "en",
  "target_lang": "es",
  "model_version": "v1.0",
  "char_count": 11
}
```

### Detect Language

```javascript
POST /v1/detect
Content-Type: application/json

{
  "text": "This is a longer text to detect language..."
}

Response:
{
  "detected_language": "en",
  "language_name": "English",
  "supported": true,
  "raw_code": "en"
}
```

### Get API Config

```javascript
GET /config

Response:
{
  "api_version": "1.0.0",
  "supported_languages": {
    "en": "English",
    "es": "Spanish",
    ...
  },
  "max_text_length": 5000,
  "rate_limits": {
    "translate": "60 requests per minute"
  }
}
```

---

## Testing the Extension

### Manual Testing Checklist

- [ ] Extension loads without errors
- [ ] Right-click context menu appears
- [ ] Translation popup shows for selected text
- [ ] Translation text is selectable (not image)
- [ ] Popup can be dragged by header
- [ ] Popup closes on "X" button
- [ ] Popup closes on click outside
- [ ] Settings save correctly
- [ ] API URL persists across browser restart
- [ ] Works with different languages
- [ ] Error handling works (shows error if API down)
- [ ] Latency shown correctly
- [ ] Cached indicator shows correctly

### Automated Testing

Create `tests/test_extension.html`:

```html
<!DOCTYPE html>
<html>
<head>
  <title>Extension Test Page</title>
</head>
<body>
  <h1>Translation Extension Test</h1>
  <p>Select this text: "Hello world from test page"</p>
  <p>Right-click and select "Translate"</p>
</body>
</html>
```

---

## Production Considerations

### API URL Configuration

In production, users need a way to configure the API URL. Options:

**Option 1: Default to your production API (Recommended)**
```javascript
const DEFAULT_API_URL = 'https://api.translation-system.com';
```

**Option 2: Allow user configuration**
- Already supported in `popup.js`
- Users can set API URL in extension settings

**Option 3: Auto-discover from `/.well-known/translation-api-config`**
```javascript
async function discoverApiUrl() {
  const response = await fetch('https://*/.well-known/translation-api-config');
  return response.json();
}
```

### CORS Configuration

Your Oracle VPS must allow requests from the extension domain:

```bash
# In docker-compose.oracle.yml environment:
CORS_ALLOWED_ORIGINS=https://your-extension-domain.com,http://localhost:3000
```

### Privacy & Security

1. **Data Usage:** Inform users that translations are sent to your API
2. **HTTPS Only:** Extension should only work with HTTPS in production
3. **Rate Limiting:** Be prepared for 60 requests/minute per user
4. **Logging:** Store translation logs for drift monitoring, but anonymize user data

---

## Publishing Checklist

Before publishing to Chrome Web Store:

- [ ] Extension tested locally with all language pairs
- [ ] API URL configured correctly
- [ ] Manifest version bumped (e.g., 1.0.0 → 1.0.1)
- [ ] Error messages user-friendly
- [ ] Privacy policy link included in store listing
- [ ] Screenshots uploaded and clear
- [ ] API health check passes
- [ ] Rate limiting tested
- [ ] HTTPS enforced in production

---

## Troubleshooting

### Extension not showing in Chrome

- Check `chrome://extensions/` and enable Developer mode
- Reload extension (click refresh icon)
- Check console: Ctrl+Shift+J → Extensions → Your extension

### "Cannot establish connection" error

- Check if API is running: `curl http://localhost:8000/health`
- Verify API URL in extension settings
- Check CORS settings in `docker-compose.oracle.yml`

### Translation not working

- Check API logs: `docker compose logs api`
- Test API directly: `curl -X POST http://localhost:8000/v1/translate ...`
- Verify language pair is supported

### Settings not saving

- Check `chrome.storage.sync` quota (usually 10MB per extension)
- Try `chrome://system/` → "Chrome Extensions" for debugging

---

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.0.0 | 2026-05-19 | Initial release |

---

## Support & Issues

For bugs or feature requests, open an issue on GitHub:
https://github.com/your-org/translation-system/issues
