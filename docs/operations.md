# Operations, Backup, Rollback & Azure Cost Guide

This runbook covers day-2 operations for the **B2B AR Resolver** portfolio demo (`https://b2b-ar-resolver.vercel.app` + `https://b2b-ar-demo.duckdns.org`).

> **Golden Rule:** Never run `docker compose down -v` on the production VM — it deletes `pgdata` (PostgreSQL), `redisdata` (Redis AOF), and `caddy_data` (TLS certificates).

---

## 1. Environment Variables Summary

See [.env.example](../.env.example) and [frontend/.env.example](../frontend/.env.example). Never commit `.env` or paste secrets in logs.

| Variable | Scope | Production Demo Value / Notes |
|---|---|---|
| `DATABASE_URL` | Backend | `postgresql://ar_user:<PG_PASS>@db:5432/b2b_ar` |
| `REDIS_URL` | Backend / Worker | `redis://redis:6379/0` |
| `BACKEND_SITE_ADDRESS` | Caddy Proxy | `b2b-ar-demo.duckdns.org` (enables Let's Encrypt HTTPS) |
| `FRONTEND_ORIGINS` | Backend CORS | `https://b2b-ar-resolver.vercel.app` |
| `PUBLIC_DEMO_MODE` | Backend / Worker | `True` (enables session isolation, disables real webhooks) |
| `MOCK_EXTERNAL_SERVICES` | Backend / Worker | `True` (simulates Razorpay, MCP, WhatsApp, SES, Twilio, Slack) |
| `DEMO_MODE` | Backend / Worker | `True` (deterministic intent classifier) |
| `ENABLE_LIVE_LLM` | Backend / Worker | `False` (no live Hugging Face calls) |
| `ENABLE_REAL_WEBHOOKS` | Backend | `False` |
| `ENABLE_DEMO_RESET` | Backend | `False` (requires `DEMO_ADMIN_TOKEN` if enabled) |
| `DEMO_RATE_LIMIT_PER_MIN` | Backend | `30` (per client IP via trusted Caddy `X-Forwarded-For`) |
| `DEMO_MAX_INVOICES` / `DEMO_RETENTION_HOURS` | Backend | `500` / `24` (bounded synthetic cleanup) |
| `NEXT_PUBLIC_API_BASE_URL` | Vercel Frontend | `https://b2b-ar-demo.duckdns.org` |

Keep `.env` on the VM locked to `chmod 600 .env`.

---

## 2. Server Startup, Shutdown & Monitoring

Connect via SSH:
```bash
ssh -i "$HOME/.ssh/b2b_ar_azure" azureuser@172.198.141.70
cd ~/b2b-ar-resolver
```

- **Start / Verify Stack (Production Compose only — do NOT include `docker-compose.local.yml`):**
  ```bash
  docker compose up -d
  docker compose ps
  ```
- **Graceful Shutdown (Preserves Data Volumes):**
  ```bash
  docker compose stop
  # Or remove containers while keeping pgdata/redisdata/caddy_data volumes:
  docker compose down
  ```
- **Health & Endpoint Checks:**
  ```bash
  curl -fsS https://b2b-ar-demo.duckdns.org/health
  ```
- **Logs & Resource Monitoring:**
  ```bash
  docker compose logs -f --tail=100 api worker proxy
  docker stats --no-stream
  free -h
  df -h /
  ```
- **Listening Port Verification (only 22, 80, 443 may listen publicly):**
  ```bash
  ss -tulpn | grep LISTEN
  ```

---

## 3. PostgreSQL Backup & Restoration

Always take a backup **before** any schema change, upgrade, or risky maintenance.

### Backup (`pg_dump`)
```bash
cd ~/b2b-ar-resolver
mkdir -p ~/backups
BACKUP_FILE="$HOME/backups/b2b_ar_$(date -u +%Y%m%dT%H%M%SZ).sql.gz"
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' | gzip > "$BACKUP_FILE"
chmod 600 "$BACKUP_FILE"
ls -lh "$BACKUP_FILE"
```

### Restore (`psql`)
> Stop `api` and `worker` first so no writes occur during restore.
```bash
cd ~/b2b-ar-resolver
docker compose stop api worker
gunzip -c ~/backups/<BACKUP_FILENAME>.sql.gz | docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1'
docker compose start api worker
curl -fsS https://b2b-ar-demo.duckdns.org/health
```

---

## 4. Manual Redeployment & Rollback

### Manual Backend Redeployment
1. Verify GitHub Actions CI passed on `deploy/portfolio-demo`.
2. Record current commit before updating (for rollback):
   ```bash
   cd ~/b2b-ar-resolver
   git rev-parse --short HEAD
   ```
3. Take a PostgreSQL backup (Section 3), then pull and rebuild:
   ```bash
   git pull --ff-only origin deploy/portfolio-demo
   docker compose up -d --build
   docker compose ps
   curl -fsS https://b2b-ar-demo.duckdns.org/health
   ```

### Backend Rollback
If a deployment fails health checks or behaves unexpectedly:
```bash
cd ~/b2b-ar-resolver
git checkout <PREVIOUS_GOOD_COMMIT_SHA>
docker compose up -d --build
docker compose ps
curl -fsS https://b2b-ar-demo.duckdns.org/health
```
*(If a schema change was incompatible, restore the pre-deploy `pg_dump` backup first.)*

### Frontend Rollback (Vercel)
Open **Vercel Dashboard → `b2b-ar-resolver` → Deployments**, select the previous known-good deployment, and click **Promote to Production** (or **Instant Rollback**).

---

## 5. Azure for Students Credit Monitoring & Budget Alerts

To maintain strict **₹0 out-of-pocket** spend:

1. **Verify Spending Limit Remains Enabled:**
   - Open **Azure Portal → Cost Management + Billing → Subscriptions → `Azure for Students`**.
   - Confirm **Spending limit** is **On** and you have **not** upgraded to Pay-As-You-Go. When the $100 student credit reaches $0 or 12 months expire, Azure disables resources automatically rather than charging any payment method.
2. **Check Remaining Student Credit:**
   - Visit **Microsoft Azure Sponsorships / Azure Education Hub** (`https://www.microsoftazuresponsorships.com/Balance` or **Azure Portal → Education → Overview**) to view real-time credit balance and daily burn (`~$21.61/mo` estimated in India South Central for `Standard_B2als_v2` + Standard Static IPv4).
3. **Create Budget Alerts (Recommended):**
   - In **Azure Portal → Cost Management + Billing → Cost Management → Budgets → + Add**:
     - **Scope:** `Azure for Students`
     - **Reset period:** `Monthly` (and/or `Annually` at `$100`)
     - **Amount:** `$25` monthly (or `$80` total lifetime threshold)
     - **Alert conditions:** Forecasted/Actual at **50%**, **80%**, and **100%** → enter your email address.
4. **Extend Credit Lifetime When Not Demoing:**
   - Deallocating the VM (`az vm deallocate` or **Azure Portal → `b2b-ar-vm` → Stop**) pauses VM compute charges (`~$17.96/mo`), leaving only the Static Public IPv4 (`~$3.65/mo`), extending the $100 credit up to the full 12 months.
   - Start the VM again before interviews/demos; Docker `restart: unless-stopped` automatically brings `db`, `redis`, `api`, `worker`, and `proxy` back online.
