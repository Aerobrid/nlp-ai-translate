# ML Translation System

FastAPI + Helsinki-NLP translation backend with PostgreSQL logging, Redis cache, and a Chrome extension.

Production is now Oracle VPS (Always Free) first.

## Table of Contents

1. Quick Start (Local Dev)
2. Production Deployment (Oracle Free Tier VPS)
3. GitHub Secrets for Oracle Deployment
4. Deployment Checklist
5. Chrome Extension Setup and Publishing
6. Image Size
7. Project Structure

---

## Quick Start (Local Dev)

Run the full local dev stack (API + local DB + local cache + dev tooling):

```bash
cd translation-system
docker compose up --build
```

Check health:

```bash
curl http://localhost:8000/health
```

Translate sample text:

```bash
curl -X POST http://localhost:8000/v1/translate \
  -H "Content-Type: application/json" \
  -d '{"text":"Hello world","source_lang":"en","target_lang":"es"}'
```

---

## Production Deployment (Oracle Free Tier VPS)

### Why Oracle for this project

- Always Free compute is generous (A1 shapes up to 4 OCPUs/24 GB total allocation in tenancy).
- You can run API + PostgreSQL + Redis on one VM for lowest cost and simple ops.
- No large registry/pull chain required; build directly on the VPS via GitHub Actions.

### Oracle Free Tier resources this deployment uses

If you use the setup in this repository, the deployment consumes:

- **1 Always Free compute instance** on an A1 Flex shape
- **1 boot volume** for the VM OS and Docker data
- **Docker container storage** on that VM for PostgreSQL data, Redis data, and model cache

What it does **not** consume in Oracle Always Free if you keep the current compose file:

- No Autonomous Database instance
- No separate Oracle Redis service
- No object storage or load balancer required for the basic setup

Practical sizing:

- Start with **1 OCPU / 6 GB RAM** if you want the lowest footprint
- Use **2 OCPU / 12 GB RAM** if you want more comfortable headroom for model warmup
- Disk usage is usually the main pressure point because model downloads and Postgres data live on the VM

If you later switch PostgreSQL to Oracle Autonomous Database Free, that would consume **1 of the 2 free Autonomous DB instances** instead of local container storage.

### Production architecture

- Oracle VPS hosts Docker Compose services:
  - `api` from `Dockerfile.prod`
  - `db` (PostgreSQL)
  - `redis`
- CI/CD:
  - GitHub Actions workflow `deploy-oracle-vps.yml`
  - copies repo to VPS over SSH
  - runs `docker compose -f docker-compose.oracle.yml up -d --build`

### One-time Oracle VPS setup

Provision in your Oracle home region, then SSH to the VM and run:

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl git

# Docker
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER

# Docker Compose plugin (if not already available)
sudo apt-get install -y docker-compose-plugin

# Open app port (if UFW is enabled)
sudo ufw allow 22
sudo ufw allow 8000
sudo ufw --force enable

# Create deploy directory
mkdir -p ~/apps/translation-system
```

Log out and log back in once after adding your user to the docker group.

### Oracle idle instance warning

Oracle may reclaim idle Always Free instances. Keep periodic traffic/health checks and backups for DB data.

### How to stop it later

If you want to stop spending resources temporarily:

1. SSH into the VM and stop the stack:
  ```bash
  cd ~/apps/translation-system
  docker compose -f docker-compose.oracle.yml down
  ```
2. To stop the VM itself, use the OCI Console and click **Compute > Instances > Stop**.
3. To fully delete everything later, use **Terminate** on the instance and delete any attached block volumes you no longer need.

Stopping the VM keeps the disk until you terminate it. That is usually the safest way to pause usage.

---

## GitHub Secrets for Oracle Deployment

Set these in repository settings under Actions secrets:

| Secret | Example | Purpose |
|---|---|---|
| `ORACLE_HOST` | `203.0.113.10` | Oracle VM public IP or DNS |
| `ORACLE_USER` | `ubuntu` or `opc` | SSH username |
| `ORACLE_SSH_KEY` | private key text | SSH auth for workflow |
| `ORACLE_SSH_PORT` | `22` | SSH port |
| `ORACLE_APP_DIR` | `/home/ubuntu/apps` | Remote deployment root |
| `POSTGRES_DB` | `translation_db` | Database name |
| `POSTGRES_USER` | `postgres` | Database user |
| `POSTGRES_PASSWORD` | strong password | Database password |

Workflow file: `.github/workflows/deploy-oracle-vps.yml`

---

## Deployment Checklist

1. Create Oracle Always Free VM (prefer A1 shape if available).
2. Complete one-time VPS setup commands above.
3. Add all GitHub secrets listed in this README.
4. Push code to branch monitored by workflow (`main` or `single-container-grafana-dash`).
5. Open GitHub Actions, select **Deploy to Oracle VPS**, and confirm the run starts.
6. Wait for workflow to finish and check the job logs for SSH + Docker Compose output.
7. Verify service:

```bash
curl http://<ORACLE_HOST>:8000/health
```

8. In Chrome extension popup, set API endpoint to:

```text
http://<ORACLE_HOST>:8000/v1/translate
```

9. Reload extension in `chrome://extensions`.

### Where to get the secrets

Use the OCI Console and your SSH setup:

- `ORACLE_HOST`: OCI Console > Compute > Instances > your instance > Public IP
- `ORACLE_USER`: the Linux user you created on the VM (`ubuntu`, `opc`, or your custom user)
- `ORACLE_SSH_KEY`: the private key file you use to SSH into the VM
- `ORACLE_SSH_PORT`: usually `22`
- `ORACLE_APP_DIR`: the path where you want the repo copied, for example `/home/ubuntu/apps`
- `POSTGRES_DB`: pick a database name, for example `translation_db`
- `POSTGRES_USER`: pick a username, for example `postgres`
- `POSTGRES_PASSWORD`: create a strong password and store it only in GitHub Secrets

### Creating the GitHub secrets

1. Open your GitHub repository.
2. Go to **Settings**.
3. Open **Secrets and variables** > **Actions**.
4. Click **New repository secret** for each secret above.
5. Paste the value and save.

---

## Chrome Extension Setup and Publishing

### Local load

1. Open `chrome://extensions/`.
2. Enable Developer mode.
3. Click Load unpacked.
4. Select `extension/` folder.

### Configure endpoint

Open extension popup and set:

- Source/target languages
- API endpoint (new field), for example:
  - Local: `http://localhost:8000/v1/translate`
  - Oracle VPS: `http://<ORACLE_HOST>:8000/v1/translate`

  If you want the extension to always use the same endpoint, set it once in the popup and it will be saved in Chrome sync storage.

### Publish to Chrome Web Store

1. Create a developer account (one-time $5 fee).
2. Zip contents of `extension/` directory.
3. Upload zip in Chrome Web Store Developer Dashboard.
4. Fill listing metadata (name, description, screenshots, privacy details).
5. Submit for review (Public or Unlisted).

---

## Image Size

| Build | Size | Use |
|---|---|---|
| `Dockerfile.prod` | ~2.5 GB | Production on Oracle VPS |
| `Dockerfile` | ~12 GB | Local full dev stack only |

Production image avoids pre-downloaded model weights. Models are lazy-loaded on first inference.

---

## Project Structure

```text
translation-system/
  .github/workflows/
    deploy-oracle-vps.yml
  backend/
  extension/
  ml/
  tests/
  Dockerfile
  Dockerfile.prod
  docker-compose.yml
  docker-compose.oracle.yml
```

---

## Notes

- Keep `docker-compose.yml` for rich local development.
- Use `docker-compose.oracle.yml` only for VPS production.
- If you later move DB to Oracle Autonomous Database, set `DATABASE_URL` in API service to that external endpoint and remove `db` from compose.
