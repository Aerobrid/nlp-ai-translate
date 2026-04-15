# ML Translation System

Production-ready machine translation system: FastAPI backend serving Helsinki-NLP transformer models, PostgreSQL for request logging, Redis for caching, Prometheus for metrics, and a Chrome extension (Manifest V3) for in-browser highlight-to-translate.

---

## Table of Contents

1. [Architecture](#architecture)
2. [How Everything Communicates](#how-everything-communicates)
3. [Quick Start (CPU)](#quick-start-cpu)
4. [GPU Support](#gpu-support)
5. [Chrome Extension Setup](#chrome-extension-setup)
6. [Live Reload — How It Works Without Rebuilding](#live-reload--how-it-works-without-rebuilding)
7. [Is This MLOps?](#is-this-mlops)
8. [Manual Retraining / Fine-Tuning](#manual-retraining--fine-tuning)
9. [API Reference](#api-reference)
10. [Monitoring](#monitoring)
11. [What Could Be Improved](#what-could-be-improved)
12. [Project Structure](#project-structure)

---

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                   Chrome Browser                     │
│                                                      │
│  ┌──────────────────────────────────────────────┐   │
│  │         Chrome Extension (MV3)               │   │
│  │                                              │   │
│  │  popup.html/js  ←→  background.js (SW)       │   │
│  │                          │                   │   │
│  │  content.js              │  fetch()          │   │
│  │  (popup UI injected      │  to localhost     │   │
│  │   into any tab)          │                   │   │
│  └──────────────────────────┼───────────────────┘   │
└─────────────────────────────┼───────────────────────┘
                              │ HTTP/JSON
                              ▼
┌─────────────────────────────────────────────────────┐
│             Docker Network (bridge)                  │
│                                                      │
│  ┌──────────────────────────────────────────────┐   │
│  │  FastAPI  (api:8000)                         │   │
│  │                                              │   │
│  │  POST /v1/translate                          │   │
│  │    → check Redis cache                       │   │
│  │    → if miss: run Helsinki-NLP pipeline      │   │
│  │    → write to Redis (1h TTL)                 │   │
│  │    → log to PostgreSQL                       │   │
│  │    → emit Prometheus counter/histogram       │   │
│  │    → return JSON                             │   │
│  └────────┬──────────────┬───────────────┬──────┘   │
│           │              │               │           │
│     ┌─────▼─────┐  ┌─────▼─────┐  ┌─────▼──────┐   │
│     │  Redis    │  │PostgreSQL │  │Prometheus  │   │
│     │  :6379    │  │  :5432    │  │  :9090     │   │
│     │ (cache)   │  │  (logs)   │  │ (metrics)  │   │
│     └───────────┘  └───────────┘  └────────────┘   │
└─────────────────────────────────────────────────────┘
```

All four backend containers are on the same Docker bridge network, so they reach each other by service name (`redis`, `db`, `prometheus`) rather than IP.

---

## How Everything Communicates

### Extension → Backend

The Chrome extension's background service worker (`background.js`) calls `fetch('http://localhost:8000/v1/translate', ...)` directly. It runs in the background page (not in a web page), so it is **not** subject to mixed-content blocking.

Content scripts (`content.js`) are injected into the actual tab's web page. They **do not** call the API directly — they only handle the popup UI. When you right-click and select "Translate", the flow is:

```
Right-click → context menu → background.js onClicked
  → background.js calls fetch() to localhost:8000
  → receives translation JSON
  → chrome.tabs.sendMessage(tabId, { type: 'SHOW_TRANSLATION', ... })
  → content.js receives message → renders popup
```

### Extension Popup (toolbar icon)

`popup.html` is a separate settings page (source/target language). It calls `chrome.runtime.sendMessage({ type: 'TRANSLATE_TEXT', ... })` to ask the background to perform a translation, and the background responds via `sendResponse()`.

### Backend request lifecycle

```
POST /v1/translate
  ├─ Pydantic validates request body (422 on bad input)
  ├─ CacheService.get(hash(text+src+tgt)) → Redis GET
  │     hit  → return cached result (latency ~5ms)
  │     miss ↓
  ├─ TranslationService.translate()
  │     → lazy-load Helsinki-NLP pipeline (first call only)
  │     → pipeline(text) → translation string
  ├─ CacheService.set(key, result, ttl=3600)  → Redis SET
  ├─ db.add(Translation(...))                  → PostgreSQL INSERT
  ├─ translation_requests_total.inc()          → Prometheus counter
  └─ return UTF-8 JSON response
```

### Why UTF-8 JSON response?

Python's default `json.dumps` uses `ensure_ascii=True`, which turns non-ASCII characters like `é` into `\u00e9`. When that string is decoded on Windows with a Latin-1 terminal or some proxies, you get garbled output (`HÃ©ctor` instead of `Héctor`). The custom `UTF8JSONResponse` in `main.py` passes `ensure_ascii=False` and encodes directly to UTF-8 bytes, solving this globally.

---

## Quick Start (CPU)

```bash
cd translation-system
docker compose up --build
```

The first build downloads model weights (~300 MB for the pre-baked models). Subsequent starts are fast because Docker caches the image layer.

```bash
# Health check
curl http://localhost:8000/health

# Translate
curl -X POST http://localhost:8000/v1/translate \
  -H "Content-Type: application/json" \
  -d '{"text": "Hello world", "source_lang": "en", "target_lang": "es"}'
```

Interactive docs: http://localhost:8000/docs

---

## GPU Support

If you have an NVIDIA GPU, translation is roughly **2× faster** and uses **half the VRAM** (models run in FP16).

### Prerequisites

1. NVIDIA driver installed on the host.
2. [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html) installed.
3. Verify it works:
   ```bash
   docker run --rm --gpus all nvidia/cuda:11.8.0-base-ubuntu22.04 nvidia-smi
   ```

### Build and run with GPU

```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build
```

The GPU override file (`docker-compose.gpu.yml`) only changes two things on the `api` service:
- Uses `Dockerfile.gpu` instead of `Dockerfile` (PyTorch 2.1 with CUDA 11.8 pre-installed)
- Adds `deploy.resources.reservations.devices` to expose the GPU to the container

The backend auto-detects CUDA at startup:
```python
self.device = "cuda" if torch.cuda.is_available() else "cpu"
```

And loads each model in FP16 when on GPU:
```python
pipeline(..., torch_dtype=torch.float16 if self.device == "cuda" else torch.float32)
```

You will see `Translation service initialized on device: cuda` in the logs when it's working.

---

## Chrome Extension Setup

1. Open Chrome → `chrome://extensions/`
2. Enable **Developer mode** (toggle, top-right)
3. Click **Load unpacked** → select the `extension/` folder
4. The extension appears in the toolbar.

**Usage:** Highlight any text on any page → right-click → *Translate "[text]"* → popup appears with the translation.

**Settings:** Click the extension icon to set source and target languages. These are stored in `chrome.storage.sync` (synced across devices if you're signed into Chrome).

### Reloading the extension after code changes

When you edit `background.js`, `content.js`, or `styles.css`:

1. Go to `chrome://extensions/`
2. Click the **reload icon** (circular arrow) on the extension card.

That's it — no rebuild, no container restart. The files are read directly from the `extension/` folder on disk. This is because Chrome loads the extension from the unpacked directory path you gave it.

> **Why doesn't reloading the extension affect the API?**  
> Because the extension and the backend are entirely separate programs. The extension is JavaScript running in Chrome; the backend is Python running in Docker. Reloading one has no effect on the other.

---

## Live Reload — How It Works Without Rebuilding

This is the most important thing to understand about the dev setup.

### Backend code changes (Python files)

`docker-compose.yml` has two key lines on the `api` service:

```yaml
volumes:
  - ./backend:/app/backend   # ← your local files mounted INTO the container
  - ./ml:/app/ml

command: uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

**Volume mount:** Docker does not copy your code into the container at runtime — it makes the container's `/app/backend` directory a live window into your local `./backend` folder. When you save a file in your editor, the container immediately sees the change.

**`--reload` flag:** Uvicorn watches the `/app/backend` directory with a filesystem watcher. When it detects any `.py` file change, it automatically restarts the ASGI application (not the whole container — just the Python process inside it). This takes about 1-2 seconds.

**What this means in practice:**

| Action | What happens |
|--------|-------------|
| Edit a `.py` file | Uvicorn restarts in ~1s, no Docker involvement |
| Add a new dependency to `requirements.txt` | Must `docker compose up --build` (pip install runs at image build time) |
| Change `Dockerfile` | Must `docker compose up --build` |
| Edit `extension/` files | Just reload the extension in Chrome |

### Why PostgreSQL, Redis, and Prometheus don't need to restart

They run on separate containers with their own images. They are independent services — they don't contain your code. As long as you don't change their configuration files (e.g., `monitoring/prometheus.yml`), they keep running untouched.

---

## Is This MLOps?

Yes — partially. Here's what's implemented and what's missing compared to a full MLOps pipeline:

### What this system has

| MLOps capability | Implementation |
|-----------------|---------------|
| **Model versioning** | `model_versions` dict in `translation_service.py` tracks name + version per language pair |
| **Request logging** | Every translation is written to PostgreSQL with input, output, latency, model version |
| **Latency monitoring** | `translation_latency_seconds` Prometheus histogram; visible at `/metrics` |
| **Cache layer** | Redis prevents redundant inference on repeated inputs |
| **Health checks** | `/health` endpoint checks DB + Redis connectivity |
| **Containerized serving** | Docker Compose with isolated services |
| **Evaluation pipeline** | `ml/evaluation/evaluate.py` computes BLEU scores |

### What's missing for "full" MLOps

| MLOps capability | Status |
|----------------|--------|
| Automated retraining triggers | Not implemented |
| Model registry (MLflow, W&B) | Not implemented |
| A/B testing between model versions | Not implemented |
| CI/CD pipeline | Not implemented |
| Data drift detection | Not implemented |
| Canary deployments | Not implemented |

This system is closer to **ML-in-production** (serving a fixed model reliably) than **full MLOps** (continuous training + evaluation + deployment pipeline). That's appropriate for a system using pre-trained Helsinki-NLP models that don't change unless you explicitly swap them.

---

## Manual Retraining / Fine-Tuning

The Helsinki-NLP models are not retrained by this system — they are used as-is from HuggingFace. However, you can fine-tune them on domain-specific data (e.g., medical, legal, technical vocabulary).

### Option 1: Fine-tune with HuggingFace Seq2SeqTrainer

```bash
# Install training dependencies
pip install datasets accelerate

# Example fine-tuning script (run outside Docker on a GPU machine)
python ml/training/finetune.py \
  --model Helsinki-NLP/opus-mt-en-es \
  --data_path ./data/domain_pairs.json \
  --output_dir ./ml/models/en-es-v2 \
  --epochs 3
```

Your fine-tuned model is saved locally. To use it:

1. Copy it to the container (or mount it as a volume).
2. Update `model_versions` in `translation_service.py`:
   ```python
   "en-es": {"name": "/app/ml/models/en-es-v2", "version": "v2.0"}
   ```
3. Uvicorn reloads automatically (live-reload picks it up).

### Option 2: Use a different HuggingFace model entirely

Swap the model name in `model_versions`. Models are lazy-loaded, so no restart is needed — the new model downloads and loads on the first translation request that uses that language pair.

### What data would you train on?

The PostgreSQL `translations` table logs every request — input text, output, latency, model version. The `feedback` table accepts quality ratings. Over time, you can export these rows as training pairs:

```sql
SELECT input_text, translated_text, source_lang, target_lang
FROM translations t
JOIN feedback f ON t.request_id = f.request_id
WHERE f.rating >= 4;  -- only high-quality translations
```

That data can be used to fine-tune the model on your specific domain or to filter out bad outputs.

---

## API Reference

All endpoints are documented interactively at `http://localhost:8000/docs`.

### POST /v1/translate

```json
Request:  { "text": "...", "source_lang": "en", "target_lang": "es" }
Response: { "translation": "...", "model_version": "v1.0",
            "latency_ms": 48, "cached": false,
            "source_lang": "en", "target_lang": "es",
            "char_count": 11, "request_id": "uuid" }
```

Returns **422** if `source_lang == target_lang` or if the language pair is not supported.

### POST /v1/batch_translate

```json
Request:  { "texts": ["Hello", "World"], "source_lang": "en", "target_lang": "fr" }
Response: { "translations": [{"original": "Hello", "translation": "Bonjour", ...}, ...],
            "total_latency_ms": 95, "count": 2 }
```

### GET /v1/languages

Returns the list of supported language codes.

### GET /v1/language-pairs

Returns each supported pair with the underlying model name and version.

### POST /v1/feedback

```json
{ "request_id": "uuid", "rating": 4, "comment": "Good but formal tone" }
```

### GET /health

Returns `{"status": "healthy"}` plus DB and Redis connectivity status.

### GET /metrics

Prometheus text-format metrics for scraping.

### Supported language pairs

| Pair | Model |
|------|-------|
| en → es | Helsinki-NLP/opus-mt-en-es |
| es → en | Helsinki-NLP/opus-mt-es-en |
| en → fr | Helsinki-NLP/opus-mt-en-fr |
| fr → en | Helsinki-NLP/opus-mt-fr-en |
| en → de | Helsinki-NLP/opus-mt-en-de |
| de → en | Helsinki-NLP/opus-mt-de-en |
| en → zh | Helsinki-NLP/opus-mt-en-zh |
| zh → en | Helsinki-NLP/opus-mt-zh-en |
| en → ja | Helsinki-NLP/opus-mt-en-jap |
| ja → en | Helsinki-NLP/opus-mt-jap-en |

---

## Monitoring

Prometheus scrapes `/metrics` every 15 seconds (configured in `monitoring/prometheus.yml`).

Access Prometheus UI at `http://localhost:9090`.

Useful queries:
- `rate(translation_requests_total[5m])` — requests per second
- `histogram_quantile(0.95, translation_latency_seconds_bucket)` — p95 latency
- `cache_hits_total / (cache_hits_total + cache_misses_total)` — cache hit rate

---

## What Could Be Improved

These are all feasible additions, roughly ordered by effort:

### Low effort
- **Language auto-detection** — Use `langdetect` or `lingua-py` to fill in `source_lang` automatically. The extension popup could then hide the source language selector.
- **More language pairs** — HuggingFace has Helsinki-NLP models for ~1,000 language pairs. Just add them to `model_versions`.
- **Persistent popup position** — Store last drag position in `chrome.storage.local` so the popup reappears where the user left it.

### Medium effort
- **Streaming translation** — Return translation tokens as a Server-Sent Events stream. Useful for long texts where users currently see no feedback until inference is done.
- **MLflow / Weights & Biases integration** — Log model versions, BLEU scores, and latency distributions per model. Gives you a proper model registry and experiment tracker.
- **Language auto-detection in the extension** — Show the detected source language in the popup so users know what was detected.
- **Translation history in the popup** — Show the last 5 translations from `chrome.storage.local`.
- **Keyboard shortcut** — Trigger translation on selected text without the right-click menu (e.g., Alt+T).

### Higher effort
- **Fine-tuning pipeline** — Collect feedback data from the `feedback` table, run periodic fine-tuning jobs with `Seq2SeqTrainer`, and auto-version the resulting model.
- **A/B testing framework** — Route a percentage of requests to a v2 model, compare BLEU/latency/feedback, and promote the winner.
- **GPU model quantization (INT8)** — Further reduces memory and improves speed beyond FP16. HuggingFace `optimum` + `bitsandbytes` can quantize to 8-bit with minimal quality loss.
- **Cloud deployment** — Move to AWS ECS (or GCP Cloud Run) with an RDS database and ElastiCache Redis. The Docker Compose structure maps directly to ECS task definitions.
- **CI/CD** — GitHub Actions: run `pytest` on every push, build and push the Docker image to ECR, auto-deploy on merge to main.

---

## Project Structure

```
translation-system/
├── backend/
│   ├── main.py              # FastAPI app, UTF8JSONResponse, lifespan
│   ├── api/routes/
│   │   ├── translate.py     # /v1/translate, /v1/batch_translate, /v1/feedback
│   │   ├── health.py        # /health
│   │   └── languages.py     # /v1/languages, /v1/language-pairs
│   ├── services/
│   │   ├── translation_service.py  # Helsinki-NLP pipelines, lazy load, FP16
│   │   └── cache_service.py        # Redis get/set with JSON serialization
│   ├── db/
│   │   ├── models.py        # SQLAlchemy ORM: Translation, Feedback, ModelRegistry
│   │   └── session.py       # Engine + SessionLocal factory
│   └── monitoring/
│       └── metrics.py       # Prometheus counters and histograms
├── ml/
│   └── evaluation/
│       └── evaluate.py      # BLEU score evaluation script
├── extension/
│   ├── manifest.json        # MV3 manifest
│   ├── background.js        # Service worker: context menu, fetch, sendToTab
│   ├── content.js           # Popup UI: positioning, drag, close
│   ├── styles.css           # Popup styles
│   └── popup.html/js/css    # Settings UI (language selectors)
├── tests/
│   ├── test_api.py
│   └── test_translation_service.py
├── monitoring/
│   └── prometheus.yml
├── Dockerfile               # CPU build (python:3.11-slim)
├── Dockerfile.gpu           # GPU build (pytorch:2.1.0-cuda11.8)
├── docker-compose.yml       # Standard CPU compose
└── docker-compose.gpu.yml   # GPU override (add with -f flag)
```
