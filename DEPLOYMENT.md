# Production Deployment Guide — Oracle Always Free VPS

## Quick Reference: Environment Variables

### Required for All Deployments

```bash
# Database
DATABASE_URL=postgresql://postgres:YOUR_STRONG_PASSWORD@db:5432/translation_db
POSTGRES_DB=translation_db
POSTGRES_USER=postgres
POSTGRES_PASSWORD=YOUR_STRONG_PASSWORD

# Redis
REDIS_URL=redis://redis:6379

# API Security (CORS)
CORS_ALLOWED_ORIGINS=https://your-extension-domain.com,http://localhost:3000
```

### Optional Configuration

```bash
# MLflow monitoring (defaults to http://localhost:5000)
MLFLOW_TRACKING_URI=http://localhost:5000

# Rate limiting (examples)
# TRANSLATE_RATE_LIMIT=60/minute     # Default: 60 requests per minute per IP
# BATCH_RATE_LIMIT=10/minute         # Default: 10 batch operations per minute
```

---

## Oracle Always Free VPS Setup (1st Time)

### 1. Provision Ubuntu VM

- **Compute:** Oracle Always Free A1 Flex shape
- **RAM:** 12 GB (2 OCPU / 12 GB is comfortable for this stack)
- **Storage:** 50 GB boot volume minimum
- **OS:** Ubuntu 22.04 LTS (or 24.04)

### 2. SSH Access & Initial Setup

```bash
# SSH into your VM
ssh -i your-key.pem ubuntu@<your-oracle-ip>

# Update system
sudo apt-get update && sudo apt-get upgrade -y

# Install Docker & Docker Compose
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
sudo apt-get install -y docker-compose-plugin

# Verify
docker --version
docker compose version

# Create app directory
mkdir -p /home/ubuntu/apps/translation-system
cd /home/ubuntu/apps/translation-system
```

### 3. Configure Environment File

```bash
# Create .env.prod on your VPS
cat > ~/.env.prod <<'EOF'
POSTGRES_DB=translation_db
POSTGRES_USER=postgres
POSTGRES_PASSWORD=SuperSecurePassword123!
CORS_ALLOWED_ORIGINS=https://your-chrome-extension-domain.com
EOF

# Secure it
chmod 600 ~/.env.prod
```

### 4. Firewall Setup (if UFW enabled)

```bash
sudo ufw allow 22/tcp      # SSH
sudo ufw allow 8000/tcp    # API
sudo ufw allow 3000/tcp    # Grafana
sudo ufw allow 9090/tcp    # Prometheus
sudo ufw allow 5000/tcp    # MLflow
sudo ufw enable
```

---

## Deployment via GitHub Actions

### 1. Add Repository Secrets

In GitHub → Settings → Secrets and variables → Actions:

```
ORACLE_HOST              = <your-public-ip>
ORACLE_USER              = ubuntu
ORACLE_SSH_KEY           = <private-key-contents>
ORACLE_SSH_PORT          = 22
ORACLE_APP_DIR           = /home/ubuntu/apps
POSTGRES_DB              = translation_db
POSTGRES_USER            = postgres
POSTGRES_PASSWORD        = <strong-password>
CORS_ALLOWED_ORIGINS     = https://your-extension-domain.com
```

### 2. Trigger Deployment

```bash
git push origin main
# → GitHub Actions runs tests → Deploys to Oracle VPS
```

### 3. Verify Deployment

```bash
# SSH into VPS
ssh -i key.pem ubuntu@<ip>

# Check running containers
docker ps

# Check API health
curl http://localhost:8000/health

# View logs
docker compose -f docker-compose.oracle.yml logs -f api
```

---

## Accessing Services on Oracle VPS

| Service | URL | Default Login |
|---------|-----|-------|
| **API** | `http://<ip>:8000` | — |
| **API Docs** | `http://<ip>:8000/docs` | — |
| **Grafana** | `http://<ip>:3000` | admin / admin |
| **Prometheus** | `http://<ip>:9090` | — |
| **MLflow** | `http://<ip>:5000` | — |

---

## Container Composition

### Running Services

```
┌─ translation-api (1 container)
│  ├─ FastAPI (8000)
│  ├─ Prometheus (9090)
│  ├─ Grafana (3000)
│  ├─ MLflow (5000)
│  └─ Supervisor (manages all 4)
│
├─ PostgreSQL (db container)
│  └─ Port 5432 (internal only)
│
└─ Redis (redis container)
   └─ Port 6379 (internal only)
```

**Total footprint:** ~2.5 GB image + 12 GB RAM

---

## Production Best Practices

### 🔒 Security

1. **Change Grafana password immediately:**
   ```bash
   docker compose -f docker-compose.oracle.yml exec -u admin api \
     grafana-cli admin reset-admin-password <new-password>
   ```

2. **Restrict CORS strictly** — only your extension domain

3. **Use strong database passwords** — min 20 characters, mixed case + numbers

4. **Keep SSH key secure** — GitHub Actions only, 0600 permissions

5. **Enable UFW** — whitelist only needed ports

### 📊 Monitoring

- **Grafana:** Set up alerts for API response time > 5s
- **Prometheus:** Check `translation_requests_total` for anomalies
- **Logs:** `docker compose logs -f api` for real-time troubleshooting

### 🔄 Continuous Deployment

- **Auto-deploy on push to main** via GitHub Actions
- **Tests run before deployment** — failures block deployment
- **Health check waits 30s** for API readiness
- **Old images auto-pruned** to save disk space

### ⚖️ Resource Management

**Monitor disk usage:**
```bash
df -h
docker system df    # Shows image/container/volume sizes
```

**If running low on space:**
```bash
docker system prune -a --volumes
```

---

## Troubleshooting

### API not responding

```bash
# Check container is running
docker ps | grep translation-api

# View logs
docker compose -f docker-compose.oracle.yml logs api | tail -50

# Restart container
docker compose -f docker-compose.oracle.yml restart api
```

### Database connection errors

```bash
# Check PostgreSQL is up
docker compose -f docker-compose.oracle.yml logs db

# Recreate database
docker compose -f docker-compose.oracle.yml down -v
docker compose -f docker-compose.oracle.yml up -d db
```

### Redis cache not working

```bash
# Test Redis connection
docker compose -f docker-compose.oracle.yml exec redis \
  redis-cli ping

# Check health endpoint includes cache stats
curl http://localhost:8000/health | jq .cache
```

### Out of memory (OOM)

On 12 GB RAM Oracle instance, monitor:
```bash
docker stats   # Real-time memory usage
```

If OOM occurs:
- Reduce model cache (edit `Dockerfile.prod`)
- Use 2 OCPU instance instead of 1 OCPU
- Increase swap (temporary: `dd if=/dev/zero of=/swapfile bs=1G count=2`)

---

## Manual Deployment (if not using CI/CD)

```bash
# On your development machine
git clone https://github.com/your-org/translation-system.git
cd translation-system

# Copy to VPS
scp -r . ubuntu@<oracle-ip>:/home/ubuntu/apps/translation-system/

# SSH and deploy
ssh ubuntu@<oracle-ip>
cd /home/ubuntu/apps/translation-system
source ~/.env.prod
docker compose -f docker-compose.oracle.yml up -d --build
```

---

## Maintenance

### Weekly
- Check API logs for errors
- Verify Grafana dashboards show healthy metrics
- Test translation endpoint manually

### Monthly
- Review resource usage (CPU, memory, disk)
- Prune old Docker images: `docker image prune -a`
- Back up PostgreSQL data

### Quarterly
- Update base Docker image: `docker compose pull`
- Run full test suite before deploying
- Review and update CORS origins if needed

---

## See Also

- [README.md](./README.md) — Project overview
- [Dockerfile.prod](./Dockerfile.prod) — Container definition
- [docker-compose.oracle.yml](./docker-compose.oracle.yml) — Orchestration
- [.github/workflows/deploy-oracle-vps.yml](./.github/workflows/deploy-oracle-vps.yml) — CI/CD pipeline
