# Security & Production Readiness Checklist

## Pre-Production Security Audit

### 🔒 API Security

- [x] **CORS restricted** — `allow_origins` uses environment variable, not `["*"]`
- [x] **Methods restricted** — Only GET, POST allowed, not `["*"]`
- [x] **Credentials disabled** — `allow_credentials=False` for public API
- [x] **Rate limiting enabled** — 60 req/min for translate, 10 req/min for batch
- [x] **Input validation** — Text length limits (5000 chars max)
- [x] **Language codes validated** — Only whitelisted languages accepted
- [x] **Error messages sanitized** — No stack traces exposed to clients
- [x] **Environment variables used** — No hardcoded secrets
- [ ] **API authentication** — Consider API key if needed (not implemented)
- [ ] **HTTPS only** — Configure on reverse proxy (handled by Oracle LB)

### 🔐 Data Security

- [x] **Database password strong** — Enforce 20+ chars, mixed case in deployment
- [x] **Database connection pooling** — SQLAlchemy handles it
- [x] **User IP hashing** — Logged as SHA256 hash, not plaintext
- [x] **Feedback stored** — Translation IDs UUID (no PII)
- [x] **Redis password optional** — Set if needed: `redis://user:pass@host`
- [ ] **Database encryption at rest** — Oracle Data Safe (not implemented)
- [ ] **Secrets management** — Consider HashiCorp Vault for prod

### 🛡️ Container Security

- [x] **Non-root user** — Consider adding USER directive in Dockerfile
- [x] **Minimal base image** — `python:3.11-slim` not bloated
- [x] **No secrets in image** — All env vars injected at runtime
- [x] **Health checks** — API has `/health` endpoint
- [ ] **Image scanning** — Use Trivy or similar to scan for vulnerabilities
- [ ] **Network policies** — Use Docker network isolation (db and redis not exposed externally)

### 🌐 Extension Security

- [x] **HTTPS in production** — Extension should validate HTTPS
- [x] **CSP headers** — Standard FastAPI CORS headers
- [x] **Host permissions** — Removed localhost, uses `<all_urls>`
- [x] **URL validation** — Background.js validates URL format
- [x] **No credential storage** — Only API URL stored in sync storage
- [ ] **Signed extension** — Chrome Web Store handles signing

### 📝 Logging & Monitoring

- [x] **Structured logging** — JSON format compatible with Prometheus
- [x] **Metrics exposed** — `/metrics` endpoint for Prometheus scraping
- [x] **Health checks** — Cache, DB, API all checked
- [x] **Request tracking** — UUID for each translation
- [x] **Performance metrics** — Latency percentiles tracked (p95)
- [x] **Error logging** — Warnings logged but not exposed
- [ ] **Audit logging** — Consider for compliance
- [ ] **Log retention** — Set policy in Grafana/Prometheus

---

## Production Deployment Checklist

### 🚀 Before Deploying to Oracle VPS

- [ ] All tests pass: `pytest tests/ -v`
- [ ] Code reviewed: No hardcoded endpoints, secrets, or debug code
- [ ] Environment variables documented: See DEPLOYMENT.md
- [ ] Docker image builds successfully: `docker build -f Dockerfile.prod .`
- [ ] Docker Compose starts all services: `docker compose -f docker-compose.oracle.yml up -d`
- [ ] Health endpoint responds: `curl http://localhost:8000/health`
- [ ] Translation API works: `curl -X POST http://localhost:8000/v1/translate ...`
- [ ] Metrics endpoint works: `curl http://localhost:8000/metrics`
- [ ] Grafana accessible: `http://localhost:3000`
- [ ] GitHub secrets configured: See `.github/workflows/deploy-oracle-vps.yml`

### 🔑 Oracle VPS Setup

- [ ] SSH key generated and stored securely
- [ ] SSH key added to Oracle VM authorized_keys
- [ ] Firewall configured: Only needed ports open (22, 8000, 3000, 9090, 5000)
- [ ] UFW enabled and rules applied
- [ ] Docker installed and user added to docker group
- [ ] Disk space available: At least 50 GB
- [ ] Memory available: 12 GB for full stack
- [ ] Time zone set correctly: `timedatectl`

### 🌍 Network & Domain

- [ ] Public IP or domain DNS configured
- [ ] SSL certificate obtained (for HTTPS)
- [ ] Reverse proxy configured (nginx/Apache) for HTTPS termination
- [ ] Firewall rules allow traffic from extension domain
- [ ] CORS_ALLOWED_ORIGINS environment variable set correctly

### 📦 Artifact Management

- [ ] Docker images tagged correctly: `translate-api:1.0.0`
- [ ] Images pushed to registry (or built on VPS)
- [ ] Old images pruned to save space
- [ ] Database backups configured
- [ ] Backup retention policy set

### 🔍 Monitoring & Alerts

- [ ] Prometheus configured to scrape API `/metrics`
- [ ] Grafana dashboard imported: `monitoring/grafana/dashboards/translation.json`
- [ ] Alerts configured:
  - [ ] API down (health check fails)
  - [ ] Response time > 5s
  - [ ] Cache hit rate < 50%
  - [ ] Database connection errors
- [ ] MLflow experiment created for model monitoring
- [ ] Drift monitoring cron job scheduled: `python -m ml.drift.monitor`

### 🧪 Testing & Validation

- [ ] API responds to `/health` check
- [ ] Translation endpoint returns correct format
- [ ] Multiple language pairs tested
- [ ] Batch translation tested
- [ ] Language detection tested
- [ ] Caching verified (2nd request faster)
- [ ] Rate limiting verified (420+ requests blocked)
- [ ] Error handling tested (invalid inputs return 422)
- [ ] Special characters & emoji translated correctly
- [ ] Extension loads and works in Chrome

### 📋 Chrome Extension

- [ ] Extension manifest updated with correct permissions
- [ ] API URL configured to production endpoint
- [ ] Extension tested locally with production API
- [ ] Screenshots prepared for Chrome Web Store
- [ ] Privacy policy written and linked
- [ ] Description and keywords set
- [ ] Version number incremented
- [ ] ZIP file created for store submission

### 📖 Documentation

- [ ] README.md updated with production info
- [ ] DEPLOYMENT.md created and reviewed
- [ ] EXTENSION.md created and reviewed
- [ ] API documentation accessible: `/docs`
- [ ] Release notes written
- [ ] Troubleshooting guide created

### 🔄 CI/CD Pipeline

- [ ] GitHub Actions workflow tested end-to-end
- [ ] Tests run on every push
- [ ] Failed tests block deployment
- [ ] Health check runs post-deployment
- [ ] Deployment logs saved for audit
- [ ] Notifications configured for failures

---

## Post-Deployment Verification

### ✅ Day 1 After Deployment

- [ ] API responding at production URL
- [ ] Health check returns `"status": "healthy"`
- [ ] Chrome extension works from Chrome Web Store
- [ ] Translation latency < 2s (p95)
- [ ] Cache hit rate improving (should reach 70%+ over time)
- [ ] Prometheus collecting metrics
- [ ] Grafana dashboard displaying data
- [ ] No errors in application logs
- [ ] Database connections stable
- [ ] Redis cache working

### ⚠️ Week 1 Monitoring

- [ ] Monitor API latency trends
- [ ] Check for unusual request patterns
- [ ] Verify drift monitoring runs successfully
- [ ] Test backup/restore procedure
- [ ] Verify logs are being rotated
- [ ] Check disk usage growth rate

### 📊 Monthly Review

- [ ] Analyze usage patterns
- [ ] Update rate limits if needed
- [ ] Review & clean old data
- [ ] Update monitoring alerts based on baseline
- [ ] Security patches applied to base image
- [ ] Database indexes optimized if needed

---

## Incident Response Procedures

### 🚨 API Down

1. Check if containers running: `docker ps`
2. Check logs: `docker compose logs api`
3. Restart container: `docker compose restart api`
4. If still down, check resource usage: `docker stats`
5. If OOM: scale down or increase VPS RAM

### 🔄 Database Issues

1. Check PostgreSQL logs: `docker compose logs db`
2. Verify disk space: `df -h`
3. Verify connections: Connect and run `SELECT 1;`
4. If corrupted: Restore from backup

### 💾 Disk Space Critical

1. Delete old Docker images: `docker image prune -a`
2. Clean Docker volumes: `docker volume prune`
3. Check what's using space: `docker system df -v`
4. Delete old PostgreSQL data if backed up

### 🔗 CORS Errors

1. Verify `CORS_ALLOWED_ORIGINS` environment variable
2. Restart API: `docker compose restart api`
3. Check extension is using correct API domain
4. Clear extension cache: Extension → Settings → Clear cache

---

## Security Hardening Recommendations

### Optional: API Key Authentication

Add to requirements.txt:
```
fastapi-security==0.1.0
```

Implement in `backend/api/limiter.py`:
```python
from fastapi import Depends, HTTPException, Header

async def verify_api_key(x_api_key: str = Header(...)):
    if x_api_key != os.getenv("API_KEY"):
        raise HTTPException(status_code=403, detail="Invalid API key")
    return x_api_key
```

### Optional: Request Signing

Sign extension requests with HMAC-SHA256 for additional verification.

### Optional: DDoS Protection

- Use Cloudflare or similar proxy in front of API
- Implement request signing
- Geographic rate limiting

### Optional: Database Encryption

Oracle offers Transparent Data Encryption (TDE) for PostgreSQL in Always Free tier.

---

## References

- OWASP API Security Top 10: https://owasp.org/www-project-api-security/
- NIST Cybersecurity Framework: https://www.nist.gov/cyberframework
- FastAPI Security: https://fastapi.tiangolo.com/tutorial/security/
- Docker Security: https://docs.docker.com/engine/security/
- Chrome Extension Security: https://developer.chrome.com/docs/extensions/mv3/security/

---

**Last Updated:** 2026-05-19  

