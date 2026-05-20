# ML Translation System

An enterprise-grade, high-performance translation service using FastAPI, Helsinki-NLP offline models, PostgreSQL logging, and Redis caching, coupled with a lightweight Chrome Extension.

This system is optimized for **Oracle Cloud Always Free Tier VPS** (A1 Compute instance: 2 OCPUs / 12 GB RAM) and contains a complete local development and production-ready monitoring stack (Prometheus + Grafana + MLflow).

---

## Table of Contents
1. [System Architecture](#system-architecture)
2. [Quick Start (Local Development)](#quick-start-local-development)
3. [Configuration & Environment Variables](#configuration--environment-variables)
4. [Production Deployment (Oracle VPS)](#production-deployment-oracle-vps)
5. [Monitoring & Dashboards](#monitoring--dashboards)
6. [Chrome Extension Setup](#chrome-extension-setup)
7. [Security Design & Hardening](#security-design--hardening)
8. [Performance Optimizations](#performance-optimizations)

---

## System Architecture

```text
                     ┌──────────────────────────────────────────────┐
                     │            Chrome Browser Extension          │
                     └──────────────────────┬───────────────────────┘
                                            │ HTTP (8000)
                                            ▼
┌─────────────────────────────────── translation-api ───────────────────────────────────┐
│                                                                                       │
│   ┌──────────────────┐       ┌──────────────────────────┐       ┌─────────────────┐   │
│   │ FastAPI Backend  ├──────►│  Helsinki-NLP Offline    ├──────►│   MLflow (5000) │   │
│   │ (Port 8000)      │       │  Inference Engine (CPU)  │       │   Model Drift   │   │
│   └────────┬───────┬─┘       └──────────────────────────┘       └─────────────────┘   │
│            │       │                                                                  │
│            │       └───────────────────────────────┐                                  │
│            ▼                                       ▼                                  │
│   ┌──────────────────┐                    ┌──────────────────┐                        │
│   │ Prometheus (9090)│◄───────────────────┤  Grafana (3000)  │                        │
│   │ Scraper          │                    │  Dashboards      │                        │
│   └──────────────────┘                    └──────────────────┘                        │
└────────────┬───────────────────────────────────────┬──────────────────────────────────┘
             │                                       │
             ▼                                       ▼
┌──────────────────────────┐           ┌──────────────────────────┐
│   translation-redis      │           │      translation-db      │
│   (Port 6379 / Internal) │           │  (Port 5432 / Internal)  │
└──────────────────────────┘           └──────────────────────────┘
```

---

## Quick Start (Local Development)

### 1. Launch the Stack
Run the full local development stack (API + local DB + local cache + dev tooling):
```bash
docker compose up --build
```
Once initialized, the common language pairs (`en-es`, `es-en`, `en-fr`, `fr-en`) are automatically pre-loaded and warmed up in memory.

### 2. Verify Health
```bash
curl http://localhost:8000/health
```

### 3. Translate Text
```bash
curl -X POST http://localhost:8000/v1/translate \
  -H "Content-Type: application/json" \
  -d '{"text":"Hello world","source_lang":"en","target_lang":"es"}'
```

---

## Configuration & Environment Variables

Create a `.env` file (local) or configure GitHub Secrets (for CI/CD production deployment).

| Environment Variable | Default Value | Purpose / Description |
| :--- | :--- | :--- |
| `POSTGRES_DB` | `translation_db` | Name of the PostgreSQL database |
| `POSTGRES_USER` | `postgres` | PostgreSQL administrative username |
| `POSTGRES_PASSWORD` | — *(Required)* | Strong password for PostgreSQL |
| `DATABASE_URL` | — *(Auto)* | SQLAlchemy connection DSN |
| `REDIS_URL` | `redis://redis:6379` | Connection string for Redis cache |
| `CORS_ALLOWED_ORIGINS`| `http://localhost:3000` | Allowed origins (e.g. frontend, extension) |
| `CORS_ALLOW_EXTENSION`| `true` | Enables matching `chrome-extension://*` |
| `MLFLOW_TRACKING_URI` | `http://localhost:5000` | Connection URL for MLflow logging |
| `CACHE_TTL` | `259200` (3 days) | Time-to-Live (in seconds) for translation cache in Redis |
| `DB_RETENTION_DAYS` | `30` | Number of days to keep translation logs and user feedback |


---

## Production Deployment (Oracle VPS)

Production deployment is fully automated via GitHub Actions utilizing `docker-compose.oracle.yml`.

### 1. One-Time VPS Server Setup
SSH into your Oracle VM instance and install Docker and its compose plugin:
```bash
sudo apt-get update && sudo apt-get install -y ca-certificates curl git
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
sudo apt-get install -y docker-compose-plugin

# Open essential ports via Firewall / UFW
sudo ufw allow 22/tcp    # SSH
sudo ufw allow 8000/tcp  # FastAPI API
sudo ufw allow 3000/tcp  # Grafana Dashboard
sudo ufw enable
```

### 2. Configure GitHub Secrets
Add the following credentials to your repository under **Settings > Secrets and variables > Actions**:
* `ORACLE_HOST`: Public IP of the Oracle instance.
* `ORACLE_USER`: Typically `ubuntu` or `opc`.
* `ORACLE_SSH_KEY`: Private SSH Key used to log into the VM.
* `ORACLE_SSH_PORT`: `22` (default).
* `ORACLE_APP_DIR`: Remote path on VPS, e.g., `/home/ubuntu/apps`.
* `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`: Production DB credentials.
* `CORS_ALLOWED_ORIGINS`: Allowed client domains.

### 3. Deploy
Push updates to `main`. The CI/CD pipeline (`deploy-oracle-vps.yml`) will test the code and deploy it to the VPS:
```bash
git push origin main
```

---

## Monitoring & Dashboards

The system exposes unified performance metrics via the API container.

| Service | Port | Endpoint / Action | Credentials |
| :--- | :--- | :--- | :--- |
| **Translation API** | `8000` | `http://<IP>:8000/docs` | — |
| **Grafana** | `3000` | `http://<IP>:3000` | Default: `admin` / `admin` (change on first login) |
| **Prometheus** | `9090` | `http://<IP>:9090` | Internal Scraper |
| **MLflow** | `5000` | `http://<IP>:5000` | Internal Drift Tracking |

---

## Chrome Extension Setup

### 1. Load the Extension
1. Open Google Chrome and navigate to `chrome://extensions/`.
2. Toggle **Developer mode** in the upper-right corner.
3. Click **Load unpacked** (top-left) and select the `extension/` directory.

### 2. Configuration & Testing
1. Click the extension toolbar icon.
2. Select your desired Source and Target languages.
3. Set the **API URL** (e.g. `http://localhost:8000` locally, or `http://<ORACLE_HOST>:8000` for production).
4. Select any text on a website, right-click, and click **Translate "[selected text]"** to translate.

### 3. Publishing & Custom VPS Redirection
If you want to publish the extension to the Chrome Web Store and point all users to your Oracle VPS deployment by default:

#### A. Redirect the Default API Endpoint
By default, the extension points to `http://localhost:8000`. To change the default for the published extension:
1. Open [extension/background.js](file:///c:/Users/Raj%20Patel/Downloads/ai_nlp_translate/translation-system/extension/background.js) and update the `DEFAULT_API_URL` constant on line 1:
   ```javascript
   const DEFAULT_API_URL = 'https://your-production-domain.com'; // or http://<ORACLE_HOST>:8000
   ```
2. Open [extension/popup.js](file:///c:/Users/Raj%20Patel/Downloads/ai_nlp_translate/translation-system/extension/popup.js) and update the `DEFAULT_API_URL` constant on line 1:
   ```javascript
   const DEFAULT_API_URL = 'https://your-production-domain.com'; // or http://<ORACLE_HOST>:8000
   ```

> [!WARNING]
> **HTTPS Enforcement & Mixed Content:** If users are browsing websites that use HTTPS (which is true for almost all modern websites), Google Chrome will block fetch calls to an insecure HTTP API endpoint (like `http://<ORACLE_HOST>:8000`) due to mixed content security policies.
> It is **highly recommended** to set up a domain name with SSL/TLS (e.g., using Nginx/Caddy and Let's Encrypt) on your Oracle VPS, exposing the API over `https://your-production-domain.com`.

#### B. Configure CORS on the Backend
To protect your production API and prevent unauthorized access, configure CORS:
1. Retrieve your published Chrome Extension ID from the Chrome Web Store Developer Console or `chrome://extensions/`.
2. Update the environment variables in your Oracle VPS production deployment (e.g., in `.env` or GitHub Secrets):
   - Set `CORS_ALLOW_EXTENSION` to `true` to enable matching extension protocols.
   - Set `CORS_ALLOWED_ORIGINS` to include your specific extension origin (e.g., `chrome-extension://your-extension-id-here`).

#### C. Package the Extension
1. Navigate to the `extension/` directory.
2. Select all files inside the `extension/` folder ([manifest.json](file:///c:/Users/Raj%20Patel/Downloads/ai_nlp_translate/translation-system/extension/manifest.json), [background.js](file:///c:/Users/Raj%20Patel/Downloads/ai_nlp_translate/translation-system/extension/background.js), `content.js`, `popup.html`, [popup.js](file:///c:/Users/Raj%20Patel/Downloads/ai_nlp_translate/translation-system/extension/popup.js), `styles.css`, and the `icons/` directory).
3. Compress these files into a single `.zip` file (e.g., `translation-extension.zip`).
   > [!IMPORTANT]
   > Make sure [manifest.json](file:///c:/Users/Raj%20Patel/Downloads/ai_nlp_translate/translation-system/extension/manifest.json) is at the **root** of the ZIP archive, and not nested inside an outer folder.

#### D. Submit to the Chrome Web Store
1. Open the [Chrome Web Store Developer Console](https://developer.chrome.com/docs/webstore/publish/).
2. Log in and sign up for a Developer Account (requires a one-time $5 USD registration fee).
3. Click **Add new item** in the dashboard and upload your `.zip` archive.
4. Fill out the Store Listing details:
   - Provide a description, screenshots, and the `icons/icon128.png` icon.
   - Select appropriate category and languages.
5. Provide **Privacy & Permissions justifications** for the requested permissions:
   - `storage`: Required to save user language preferences and the API URL configuration.
   - `activeTab` & `scripting`: Required to inject the translation modal overlay directly on the page when a user requests a translation.
   - `contextMenus`: Required to register the "Translate..." option in the right-click menu.
   - `<all_urls>` (host permission): Required to communicate with your custom backend API server and to inject scripts on target web pages.
6. Submit the item for review. The approval process typically takes 1 to 3 business days.

---

## Security Design & Hardening

* **CORS Whitelisting**: Limits access exclusively to predefined extension IDs and web app origins.
* **Non-Blocking Write Lifecycles**: Translation logging occurs asynchronously via background tasks so that DB lock latency does not impact users.
* **PII Protection**: User IP addresses are hashed using SHA-256 before database insertion. No client text is written to permanent logs.
* **Container Security**: PostgreSQL and Redis instances run on isolated internal networks and are not exposed to the public internet.

---

## Performance Optimizations

* **Persistent Weights Volume**: Docker volumes cache Hugging Face model files (`hf_cache`). Rebuilding or restarting containers does not trigger redownloading of model files.
* **High-Resolution Metrics**: Custom Prometheus histogram buckets minimize linear interpolation errors in Grafana (accurate to 0.5s intervals).
* **Automatic Pre-warming**: Common translations (`en-es`, `es-en`, `en-fr`, `fr-en`) are cached in memory during app start.
* **Cache Key Normalization**: Strips extra whitespace, normalizes casing, and bypasses language detection entirely on cache hits.

---

## Production Storage & Resource Management

To ensure zero-crash operations when the extension scales to thousands of concurrent active users, the backend uses aggressive, self-managing resource caps and automated data eviction policies:

### 1. Redis Cache Volume
* **Capacity Cap**: Bound to **250 MB** of host RAM/disk storage via `--maxmemory 250mb`.
* **Zero-Crash Eviction**: Configured with `--maxmemory-policy allkeys-lru`. If the memory cap is hit, Redis will evict the Least Recently Used (LRU) translation keys to make room for new translations instead of throwing out-of-memory errors or crashing the API.
* **Cache Time-to-Live (TTL)**: Configured via the `CACHE_TTL` environment variable (default: `259200` seconds / 3 days). Entries older than this automatically expire.

### 2. PostgreSQL Log Database
* **Automated Row Pruning**: A lightweight background task runs daily inside the FastAPI container, deleting all database records (translations and feedback) older than `DB_RETENTION_DAYS` (default: `30` days).
* **Volume Stability**: This guarantees database storage size will flatline and stabilize after 30 days of activity. Even under massive traffic, text logging overhead is kept within a predictable, small budget (usually < 2 GB).

### 3. Prometheus Metrics Volume
* **Cap Limits**: Enforces a rolling retention window of **7 days** and a max storage limit of **500 MB** via `--storage.tsdb.retention.time=7d --storage.tsdb.retention.size=500MB`.
* **Volume Stability**: Prometheus automatically deletes older blocks when thresholds are exceeded, ensuring the metrics volume never exceeds ~500 MB.

### 4. Hugging Face Weights Cache (`hf_cache`)
* **Bounded Growth**: Hugging Face models (approx. 300MB per language pair) are only downloaded on-demand when a user requests translation between that specific pair. Once the supported language pairs are cached locally, **growth stops entirely**. It will never grow indefinitely.

### 5. API Container Image Size
* **Lightweight Footprint**: The API Docker image is compiled using PyTorch CPU-only wheels (`torch==2.1.0+cpu` from `--extra-index-url https://download.pytorch.org/whl/cpu`). This avoids downloading ~2.5 GB of unused CUDA GPU binaries, reducing the final container image size from **10.53 GB** down to **3.94 GB**.

