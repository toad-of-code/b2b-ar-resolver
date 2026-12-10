# Deployment Status & Progress Log

**Target Specification:** [B2B_AR_Deployment_Handoff.md](../B2B_AR_Deployment_Handoff.md)  
**Branch:** `deploy/portfolio-demo` (branched from `main`)  
**Budget:** ₹0 (strictly zero-cost portfolio demo)

---

## Baseline Snapshot (Before Changes)

- **Git Branch:** `main` (pre-existing local changes in `LICENSE` and untracked docs/transcripts preserved)
- **Python:** `3.12.9`
- **Node.js / npm:** `v24.12.0` / `10.8.3`
- **Docker / Compose:** `29.7.2` / `v5.5.0`
- **Backend Tests (`python -m pytest -q`):** `75 passed, 5 failed, 1 skipped` (29.75s)
  - Pre-existing failures:
    - `tests/test_phase3_whitebox.py::test_live_messy_intent_parsing` (live HF API returned `Not Found`)
    - `tests/test_phase3_whitebox.py::test_live_hinglish_intent_parsing` (live HF API returned `Not Found`)
    - `tests/test_phase5_scenarios.py::test_scenario_5_1_queue_flooding` (Redis not running on `localhost:6379`)
    - `tests/test_phase5_scenarios.py::test_scenario_5_2_memory_garbage_collection` (Redis not running on `localhost:6379`)
    - `tests/test_phase5_scenarios.py::test_scenario_5_3_exponential_backoff_on_api_failure` (Redis not running on `localhost:6379`)
  - Skipped: `tests/test_phase3_whitebox.py::test_live_massive_text_context_resilience`
- **Frontend Lint (`npm run lint`):** Failed with 1 error in `frontend/src/app/page.tsx:38` (`react-hooks/set-state-in-effect`)
- **Frontend Build (`npm run build`):** Passed (`next build`, Next.js 16.3.4 Turbopack)

---

## Completed Phases & Verification Evidence

### Phase A — Baseline and Deployment Configuration (DONE — Gate A Passed)
- **Files Changed / Added:**
  - [backend/core/config.py](../backend/core/config.py): Added `REDIS_URL`, `FRONTEND_ORIGINS`, `DEMO_MODE`, `MOCK_EXTERNAL_SERVICES`, `PUBLIC_DEMO_MODE`, `ENABLE_LIVE_LLM`, `ENABLE_REAL_WEBHOOKS`, `ENABLE_DEMO_RESET`, `DEMO_ADMIN_TOKEN`, `DEMO_RATE_LIMIT_PER_MIN`, `HUGGINGFACE_API_KEY`, and Meta WhatsApp variables with fail-closed validation when enabled integrations lack credentials.
  - [backend/core/queue.py](../backend/core/queue.py): Switched Redis connection to `settings.REDIS_URL`.
  - [backend/main.py](../backend/main.py): Restricted `CORSMiddleware` to `settings.allowed_origins_list`; extended `/health` to verify both Redis and database connectivity (`503` if degraded).
  - [backend/core/init_db.py](../backend/core/init_db.py): Added idempotent schema initialization (`Base`, `InvoiceDB`, `AuditLogDB`) with bounded DB readiness retry.
  - [.env.example](../.env.example) & [frontend/.env.example](../frontend/.env.example): Documented all required and optional settings.
  - [frontend/src/lib/api.ts](../frontend/src/lib/api.ts), [frontend/src/app/page.tsx](../frontend/src/app/page.tsx), [frontend/src/components/invoice_table.tsx](../frontend/src/components/invoice_table.tsx): Replaced hardcoded `http://localhost:8000` with shared configurable API client (rejects missing `NEXT_PUBLIC_API_BASE_URL` in production) and fixed `react-hooks/set-state-in-effect` ESLint error.
- **Gate A Checks:**
  - `cd frontend; npm run lint` → Passed (`0` errors, `0` warnings)
  - `NEXT_PUBLIC_API_BASE_URL=https://api.example.test npm run build` → Passed
  - `python -m backend.core.init_db` → Passed (DB connection verified, schema initialized idempotently)
  - `python -m pytest -q -k "not test_live_ and not test_scenario_5_"` → `74 passed, 7 deselected in 8.97s`

### Phase B — Safe Zero-Cost Demo (DONE — Gate B Passed)
- **Files Changed / Added:**
  - [backend/services/intent_parser.py](../backend/services/intent_parser.py): Added deterministic `_classify_demo_intent` distinguishing all demo scenarios (`partial_payment` vs `promise_to_pay`, `ledger_conflict`, `neft_payment`, `missing_po`, `dispute`, `contact_update`) without keyword-order collisions; gated live HF/Instructor behind `ENABLE_LIVE_LLM`.
  - [backend/services/razorpay_mcp_client.py](../backend/services/razorpay_mcp_client.py), [backend/services/invoice_splitter.py](../backend/services/invoice_splitter.py), [backend/services/smart_collect.py](../backend/services/smart_collect.py), [backend/services/whatsapp_adapter.py](../backend/services/whatsapp_adapter.py), [backend/services/fallback_adapter.py](../backend/services/fallback_adapter.py), [backend/workers/tasks.py](../backend/workers/tasks.py), [backend/state_machine/callbacks.py](../backend/state_machine/callbacks.py): Guarded all outbound payment, messaging, alert, and LLM calls when `settings.should_mock_external` is enabled, returning inert simulated identifiers (`plink_mock_*`, `va_mock_*`, `https://mock.razorpay.local/*`).
  - [backend/api/dependencies.py](../backend/api/dependencies.py) & [backend/api/routes/webhooks.py](../backend/api/routes/webhooks.py): Disabled real webhooks in `PUBLIC_DEMO_MODE`; added fail-closed secret checks, WhatsApp `GET /webhook/whatsapp` verification, `X-Hub-Signature-256` verification, and unsupported Razorpay event rejection.
  - [backend/api/routes/demo.py](../backend/api/routes/demo.py) & [backend/api/routes/invoices.py](../backend/api/routes/invoices.py): Added `POST /api/v1/demo/simulate-async` + `GET /api/v1/demo/jobs/{job_id}` (real RQ worker path), payload/amount bounds, per-IP rate limiting, session-scoped synthetic isolation (`X-Demo-Session` / `demo_session`), and protected `/api/v1/demo/reset` (`ENABLE_DEMO_RESET` + `X-Demo-Admin-Token`).
  - [tests/test_phase_b_demo_safety.py](../tests/test_phase_b_demo_safety.py): Added tests for all 12 scenarios with zero outbound calls, deterministic intent classification, webhook hardening, reset protection, session isolation, payload bounds, and async job enqueue/poll.
- **Gate B Checks:**
  - `python -m pytest -q -k "not test_live_ and not test_scenario_5_"` → `92 passed, 7 deselected in 81.87s`

### Phase C — Containerization and Local Verification (DONE — Gate C Passed)
- **Files Added / Updated:**
  - [backend/Dockerfile](../backend/Dockerfile) (Python 3.12-slim, non-root `appuser`, root build context)
  - [.dockerignore](../.dockerignore)
  - [Caddyfile](../Caddyfile)
  - [docker-compose.yml](../docker-compose.yml) (`db`, `redis`, `init`, `api`, `worker`, `proxy` with healthchecks, persistent volumes, bounded logs, and private internal network)
  - [docker-compose.local.yml](../docker-compose.local.yml) (local override binding `127.0.0.1:8000`, `127.0.0.1:6379`, and `127.0.0.1:8080`)
- **Gate C Checks:**
  - `docker compose -f docker-compose.yml -f docker-compose.local.yml config --quiet` → Passed (`Compose config valid`)
  - `docker compose -f docker-compose.yml -f docker-compose.local.yml ps` → All 5 runtime services (`db`, `redis`, `api`, `worker`, `proxy`) `Up` and healthy; `init` exited `0`
  - `http://127.0.0.1:8000/health` & `http://127.0.0.1:8080/health` (via Caddy reverse proxy) → `{"status":"ok","checks":{"redis":"ok","database":"ok"}}`
  - `python -m pytest -q -k "not test_live_"` → **`95 passed, 4 deselected`** in 98.37s (includes all Redis-backed `tests/test_phase5_scenarios.py` queue flooding, memory GC, and exponential backoff retry tests)
  - **All 12 Demo Scenarios via Async RQ Worker (`POST /api/v1/demo/simulate-async` + `GET /api/v1/demo/jobs/{job_id}` via `:8080` proxy):** All 12 scenarios (`promise_to_pay`, `dispute`, `partial_payment`, `missing_po`, `ledger_conflict`, `neft_payment`, `contact_update`, `payment_failed`, `mandate_failure`, `virtual_account_credited`, `voice_recovery`, `payment_captured`) reached `status=finished` with `simulated=true` and session isolation (`Anon invoices count: 0`, `Session gatec_verify invoices count: 12`)
  - **Scheduled Jobs (`enqueue_in` via `rq worker --with-scheduler`):** `JobStatus.SCHEDULED` → `JobStatus.FINISHED`
  - **Persistence Across Restart (`docker compose restart db redis api worker`):** `/health` returned `ok`, all `12` PostgreSQL invoices retained, and Redis AOF sentinel key `gatec:persist_test` retained (`b'ok'`).

---

## Pre-Deployment Security & Integration Verification (Completed Before Phase D)

1. **Port Exposure Audit (`docker-compose.yml`):**
   - Verified via `docker compose -f docker-compose.yml config`: `db` (`5432`), `redis` (`6379`), and `api` (`8000`) publish **zero** host ports in production `docker-compose.yml`; only `proxy` (`caddy:2.8-alpine`) binds `80:80` and `443:443`. (`docker-compose.local.yml` is strictly for local dev and binds only to `127.0.0.1`.)
2. **Production Frontend Build & Backend Integration:**
   - Updated [frontend/src/lib/api.ts](../frontend/src/lib/api.ts) to generate and send a per-browser `X-Demo-Session` UUID from `sessionStorage` so the dashboard works seamlessly with session-isolated `PUBLIC_DEMO_MODE=True`.
   - `cd frontend; npm ci` → Passed.
   - `npm run lint` → Passed (`0` errors, `0` warnings).
   - `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8080 npm run build` → Passed (`next build`).
   - `npm run start -- -p 3099` → Served `/` with HTTP `200`; `0` occurrences of hardcoded `localhost:8000` in `frontend/.next/static/**/*.js`.
   - CORS verification against live Caddy proxy (`http://127.0.0.1:8080`): `OPTIONS` preflight with `Origin: http://localhost:3000` returned `200` (`Access-Control-Allow-Origin: http://localhost:3000`); `Origin: https://evil.example.com` returned `400` with no `Access-Control-Allow-Origin` header.
3. **Demo Session Isolation Hardening:**
   - Added [backend/core/session.py](../backend/core/session.py) deriving fixed-length 16-char SHA-256 hex tags (`inv_demo_<16-hex>_<6-hex>`), escaping SQL `LIKE` wildcards (`\`, `_`, `%`), scoping `effective_customer_id` per session in [backend/api/routes/demo.py](../backend/api/routes/demo.py) so `virtual_account_credited` / `mandate_failure` cannot resolve another visitor's invoice, and checking `GET /api/v1/demo/jobs/{job_id}` via `hmac.compare_digest`.
   - `python -m pytest -q -k "not test_live_"` → **`95 passed, 4 deselected`** in 93.86s (including prefix-overlap and wildcard probe tests).
   - Live container check (`http://127.0.0.1:8080`): Alice's session (`1` invoice) is completely hidden from Bob's session (`0` invoices).
4. **Documentation of the 4 Deselected Live Integration Tests:**
   All 4 deselected tests live in [tests/test_phase3_whitebox.py](../tests/test_phase3_whitebox.py) and target live Hugging Face Router inference (`meta-llama/Llama-3.2-3B-Instruct`), which is disabled by default (`ENABLE_LIVE_LLM=False`) to preserve ₹0 cost and deterministic demo behavior:
   - `test_live_messy_intent_parsing` — Baseline failed (`Not Found` from HF Router API).
   - `test_live_hinglish_intent_parsing` — Baseline failed (`Not Found` from HF Router API).
   - `test_live_massive_text_context_resilience` — Pre-marked `@pytest.mark.skip` ("Consumes too many tokens and may exhaust free quotas").
   - `test_live_instructor_auto_retry_validation` — Live HF Router adversarial schema-retry test.

---

## Phase D — Cloud Provisioning & Backend Deployment (DONE — Gate D Passed)

- **Decision & Blocker Log:**
  - **Oracle Cloud Always Free:** Blocked — owner cannot link a debit card for Oracle account identity verification. Switched Phase D primary target to **Azure for Students** (`₹0` out-of-pocket, no payment card required, spending limit enabled).
  - **Target Infrastructure:** Azure for Students — `rg-b2b-ar-demo` / `b2b-ar-vm` (India South Central, `x86_64`, Ubuntu `24.04.5 LTS`, `2` vCPUs, `3.8 GiB` RAM, `61 GiB` root disk).
  - **Public HTTPS Domain:** `https://b2b-ar-demo.duckdns.org` (Caddy `2.8-alpine` automatic TLS via Let's Encrypt ACME HTTP-01).
  - **Deployment Branch & Security:** `deploy/portfolio-demo` cloned to `~/b2b-ar-resolver`, `.env` created with mode `600` (`PUBLIC_DEMO_MODE=True`, `MOCK_EXTERNAL_SERVICES=True`, `DEMO_MODE=True`, `ENABLE_LIVE_LLM=False`, `ENABLE_REAL_WEBHOOKS=False`, `ENABLE_DEMO_RESET=False`).
  - **Compose Fix Applied:** Passed `BACKEND_SITE_ADDRESS=${BACKEND_SITE_ADDRESS:-:80}` to `proxy` service in [docker-compose.yml](../docker-compose.yml) so Caddy enables automatic HTTPS for `b2b-ar-demo.duckdns.org`.

- **Gate D Verification Results:**
  - **Container Status (`docker compose ps`):** `db` (healthy), `redis` (healthy), `api` (healthy), `worker` (healthy), `proxy` (up on `80`/`443`), `init` (`Exited (0)`).
  - **VM Resources:** `871 MiB` RAM used / `3.8 GiB` total (`3.0 GiB` available); `4.0 GiB` disk used / `61 GiB` total (`7%`).
  - **Port & Firewall Audit:** `ss -tulpn` on VM shows only ports `22`, `80`, `443` listening publicly; external TCP probes to `172.198.141.70` ports `5432`, `6379`, and `8000` all timed out / blocked.
  - **HTTPS & Protected Routes:**
    - `GET https://b2b-ar-demo.duckdns.org/health` → `200` `{"status":"ok","checks":{"redis":"ok","database":"ok"}}`
    - `POST https://b2b-ar-demo.duckdns.org/api/v1/demo/reset` → `403`
    - `POST https://b2b-ar-demo.duckdns.org/webhook/razorpay` → `403`
    - `GET https://b2b-ar-demo.duckdns.org/webhook/whatsapp?...` → `403`
  - **All 12 Demo Scenarios & RQ Worker over HTTPS (`POST /api/v1/demo/simulate-async` + `GET /api/v1/demo/jobs/{job_id}`):**
    - All 12 scenarios (`promise_to_pay`, `dispute`, `partial_payment`, `missing_po`, `ledger_conflict`, `neft_payment`, `contact_update`, `payment_failed`, `mandate_failure`, `virtual_account_credited`, `voice_recovery`, `payment_captured`) reached `status=finished` with `simulated=true`.
    - Session isolation over HTTPS: anonymous `0` invoices, `gated_other_session` `0` invoices, `gated_verify_session` `12` invoices.
  - **Persistence Across Restart (`docker compose restart db redis api worker`):**
    - After restart, all containers returned healthy, `https://b2b-ar-demo.duckdns.org/health` returned `ok`, all `12` PostgreSQL invoices persisted, and Redis AOF sentinel key `gated:persist_check` returned `ok`.

- **Next Step:** Proceeded to **Phase E** per owner approval.

---

## Phase E — Frontend & End-to-End Validation (DONE — Gate E Passed)

- **Deployed URLs (`₹0` out-of-pocket):**
  - **Frontend (Vercel Hobby):** `https://b2b-ar-resolver.vercel.app` (root directory `frontend`, production branch `deploy/portfolio-demo`, `NEXT_PUBLIC_API_BASE_URL=https://b2b-ar-demo.duckdns.org`).
  - **Backend (Azure for Students):** `https://b2b-ar-demo.duckdns.org` (`FRONTEND_ORIGINS=https://b2b-ar-resolver.vercel.app` configured in mode-600 `.env`, `api` container recreated).
- **Pre-Deploy & Integration Fixes Applied:**
  - Added [frontend/src/components/demo_simulator.tsx](../frontend/src/components/demo_simulator.tsx) and updated [frontend/src/app/page.tsx](../frontend/src/app/page.tsx) and [frontend/src/components/invoice_table.tsx](../frontend/src/components/invoice_table.tsx) with interactive triggers for all 12 demo scenarios (`POST /api/v1/demo/simulate-async` + job polling), loading/error states, and visible simulated sandbox indicators.
  - Eliminated a browser Mixed-Content `307` redirect on `GET /api/v1/invoices?limit=200` by adding `@router.get("")` alongside `@router.get("/")` in [backend/api/routes/invoices.py](../backend/api/routes/invoices.py), calling `/api/v1/invoices/?limit=200` in [frontend/src/app/page.tsx](../frontend/src/app/page.tsx), and adding `--proxy-headers --forwarded-allow-ips=*` to Uvicorn in [docker-compose.yml](../docker-compose.yml) and [backend/Dockerfile](../backend/Dockerfile).

- **Gate E Verification Results:**
  - **Deployment Branch & Bundle Check (`https://b2b-ar-resolver.vercel.app/`):** HTTP `200`, contains `Interactive Demo Simulator` and `Public Demo` badge, references `b2b-ar-demo.duckdns.org` (`0` occurrences of `localhost:8000`, `0` leaked secrets across all 7 JS chunks).
  - **HTTPS & CORS Check:** `OPTIONS` preflight with `Origin: https://b2b-ar-resolver.vercel.app` returned `200` (`Access-Control-Allow-Origin: https://b2b-ar-resolver.vercel.app`); `Origin: https://evil.example.com` returned `400` with no `Access-Control-Allow-Origin`.
  - **Headless Chrome E2E Test Against `https://b2b-ar-resolver.vercel.app/`:**
    - Initial table rows: `0` (clean isolated session).
    - Clicked and completed all **12 demo scenarios** via async RQ worker (`promise_to_pay`, `dispute`, `partial_payment`, `missing_po`, `ledger_conflict`, `neft_payment`, `contact_update`, `payment_failed`, `mandate_failure`, `virtual_account_credited`, `voice_recovery`, `payment_captured`).
    - Browser table rendered all `12` invoices; clicking invoice row expanded `Audit Trail` in the DOM.
    - Console errors: `[]` (`0`), Page errors: `[]` (`0`), Network failures: `[]` (`0`), HTTP `>=400` responses: `[]` (`0`).
  - **Multi-Session Isolation & Rate Limiting:**
    - Second isolated browser profile at `https://b2b-ar-resolver.vercel.app/` saw `0` invoices.
    - Burst probe against `/api/v1/demo/simulate-async` triggered `HTTP 429` (`DEMO_RATE_LIMIT_PER_MIN=30`) on request `31`.

- **Next Step:** Proceeded to **Phase F** per owner approval.

---

## Phase F — CI/CD, Operations & Final Handover (DONE — Gate F Passed)

- **Changes Implemented:**
  - [.github/workflows/ci.yml](../.github/workflows/ci.yml): Added automated GitHub Actions CI (`backend-tests` with PostgreSQL 16 + Redis 7 services running `init_db` and `pytest -q -k "not test_live_"`, plus `frontend-checks` running `npm ci`, `npm run lint`, and `npm run build`). Manual backend deployment preserved (`deploy.yml` intentionally omitted).
  - **Trusted Proxy & Spoofing Protection:** Updated [Caddyfile](../Caddyfile) (`header_up X-Forwarded-For {remote_host}`, `header_up X-Real-IP {remote_host}`) and restricted Uvicorn `--forwarded-allow-ips` in [docker-compose.yml](../docker-compose.yml) and [backend/Dockerfile](../backend/Dockerfile) to private/loopback CIDRs (`127.0.0.1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16`).
  - **Bounded Demo-Session Cleanup:** Added `DEMO_MAX_INVOICES=500` and `DEMO_RETENTION_HOURS=24` in [backend/core/config.py](../backend/core/config.py) and `_prune_demo_invoices` in [backend/api/routes/demo.py](../backend/api/routes/demo.py) (escaped `inv\_demo\_%`, deletes expired/excess synthetic invoices and their synthetic audit logs without ever touching non-demo records).
  - [docs/operations.md](../docs/operations.md): Documented environment variables, startup/shutdown, monitoring, PostgreSQL `pg_dump`/restore, manual redeployment/rollback, and Azure for Students credit monitoring & budget alerts.
  - [README.md](../README.md) & [docs/screenshots/dashboard.png](../docs/screenshots/dashboard.png): Updated with live URLs, architecture diagram, technology stack, live dashboard screenshot, Docker/Vercel deployment instructions, and explicit disclosure that all AI/payment/messaging integrations are simulated in the `₹0` public demo.

- **Gate F Verification Results:**
  - **Full Non-Live Test Suite (`python -m pytest -q -k "not test_live_"`):** **`96 passed, 4 deselected`** in 24.49s under CI environment (`MOCK_EXTERNAL_SERVICES=True`, `PUBLIC_DEMO_MODE=False`, `DEMO_MODE=True`, `ENABLE_LIVE_LLM=False`).
  - **CI Mock Isolation Fix (`39acea2`):** Resolved `9` CI test failures caused by `MOCK_EXTERNAL_SERVICES=True` short-circuiting `unittest.mock` patches in Phase 6 (`WhatsAppService`) and Phase 7 (`RazorpayMCPClient`):
    - Updated [backend/services/razorpay_mcp_client.py](../backend/services/razorpay_mcp_client.py) so `call_tool` respects explicitly injected `_session` mocks (`if settings.should_mock_external and self._session is None:`).
    - Added `autouse` isolation fixtures in [tests/test_phase6_scenarios.py](../tests/test_phase6_scenarios.py) and [tests/test_phase6_whitebox.py](../tests/test_phase6_whitebox.py) disabling `MOCK_EXTERNAL_SERVICES` and `PUBLIC_DEMO_MODE` for those unit-mocked WhatsApp tests (zero real API requests).
    - Azure production `.env` retains `MOCK_EXTERNAL_SERVICES=True` undisturbed.
  - **Remote GitHub Actions CI (`39acea2`):** Run `48616819954` (`https://github.com/toad-of-code/b2b-ar-resolver/actions/runs/48616819954`) **completed with `success`** (`Backend Tests (PostgreSQL + Redis)` = `success`, `Frontend Lint & Production Build` = `success`).
  - **Frontend Checks:** `cd frontend; npm run lint` (`0` errors, `0` warnings) and `NEXT_PUBLIC_API_BASE_URL=https://b2b-ar-demo.duckdns.org npm run build` passed.
  - **Repository & Git History Secret Scan:** Scanned all `113` tracked files (`0` non-example `.env` files) and full `git log --all -p` history; zero real credentials or private keys committed.
  - **Live Public Deployment & Spoofing Check:**
    - `GET https://b2b-ar-demo.duckdns.org/health` → `200` `{"status":"ok","checks":{"redis":"ok","database":"ok"}}`
    - `GET https://b2b-ar-resolver.vercel.app/` → `200`
    - Spoofed `X-Forwarded-For` (`203.0.113.1..31`) & `X-Real-IP` (`198.51.100.1..31`) burst against `https://b2b-ar-demo.duckdns.org/api/v1/demo/simulate-async` still triggered `HTTP 429` on request `31`, and Redis `demo_rl:*` keys recorded only the true client IP.

---

## Final Acceptance Checklist

- [x] Existing business logic and state machine preserved; `96` non-live tests pass (`4` live HF Router tests documented in Phase D pre-deployment section).
- [x] All 12 demo scenarios verified both locally and end-to-end from the deployed Vercel UI (`https://b2b-ar-resolver.vercel.app`).
- [x] Real RQ worker processes queued jobs; scheduled jobs (`--with-scheduler`) and exponential backoff retries verified.
- [x] PostgreSQL and Redis AOF persist data across container restarts.
- [x] Public demo uses synthetic session-isolated data only, bounded retention/rate-limiting, trusted-proxy anti-spoofing, protected mutations, and zero external network calls.
- [x] Fresh clone documented; zero secrets committed; internal ports (`5432`, `6379`, `8000`) closed publicly.
- [x] Backend (`https://b2b-ar-demo.duckdns.org`) and frontend (`https://b2b-ar-resolver.vercel.app`) verified over HTTPS with strict CORS.
- [x] Strict ₹0 out-of-pocket configuration verified (Vercel Hobby + Azure for Students spending limit enabled; optional live LLM and auto-deploy remain off).
