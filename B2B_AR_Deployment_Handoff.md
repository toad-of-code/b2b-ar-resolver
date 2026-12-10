# B2B AR Resolver — Deployment implementation handoff

**Repository:** https://github.com/toad-of-code/b2b-ar-resolver.git  
**Executor:** Google Antigravity coding agent  
**Objective:** Deliver a secure, reproducible public portfolio demo at zero out-of-pocket cost.

## 1. Agent mandate and constraints
- Work in the existing repository. Inspect `git status`, README, `frontend/AGENTS.md`, configuration, tests and current branch before editing. Preserve unrelated changes. Create a deployment branch if appropriate; do not push or merge without owner approval.
- Implement the phases in order, recording changes and test evidence in `docs/deployment_status.md`. Do not merely generate another plan. Run all feasible local checks and fix deployment-related failures.
- Budget is strictly INR 0. No paid subscriptions, metered resources with unbounded charges, paid API calls, real payments, real messages or paid domains. Verify current free-tier eligibility and terms before provisioning. Stop if zero-cost operation cannot be assured.
- Keep the existing FastAPI, Next.js, SQLAlchemy, PostgreSQL, Redis, RQ, deterministic state machine and audit architecture. Do not replace the worker with synchronous execution or redesign the application.
- Public mode must use synthetic data and simulated external services. Real AI inference is optional and disabled by default. Never claim a mock integration is live.
- Never read aloud, print, commit or embed credentials in artifacts. Do not request secrets in chat; guide the owner to enter them locally or in provider settings. Do not delete volumes or reset shared data without approval.
- Ask the owner only for genuine blockers: account creation, billing/identity verification, credentials, DNS, external resource creation, public exposure, or destructive actions. Continue independent local work meanwhile. Do not bypass permission controls.

## 2. Target architecture and source baseline
Frontend: Vercel Hobby (personal, non-commercial demo). Backend: an **Azure for Students** Ubuntu VM (`Standard_B2als_v2` 4 GiB RAM primary, or `Standard_B2ats_v2` 1 GiB RAM free-hours fallback), with Docker Compose running FastAPI, RQ worker with scheduler, Redis, PostgreSQL and Caddy. Use a free DNS name (e.g., DuckDNS) and HTTPS. Azure for Students is selected as primary because Oracle Cloud verification failed due to debit-card inability; keep the Azure spending limit enabled ($100/12-month credit, zero card requirement, zero out-of-pocket exposure). Do not provision paid upgrades. Prefer at least 4 GB RAM (`Standard_B2als_v2`) while staying within the finite $100 credit budget; verify CPU architecture compatibility (`x86_64`) before selecting images.

Verified from uploaded repository snapshot: `backend/main.py` exposes `/health`, `/webhook`, `/api/v1/invoices` and `/api/v1/demo`; `backend/core/queue.py` uses `b2b_tasks`; `backend/workers/tasks.py` schedules delayed jobs and uses retries; `backend/core/config.py` requires database and Razorpay credentials; `backend/services/intent_parser.py` reads Hugging Face token and `DEMO_MODE` from process environment. The demo route invokes real task functions synchronously. Frontend uses Next.js 16 and hardcodes localhost in two files. Verify all details against the live checkout before coding.

## 3. Phase A — Baseline and deployment configuration
- Record baseline branch, test results, Python and Node versions; inspect dependency compatibility and `frontend/AGENTS.md` before changing frontend code. Run existing pytest suite and frontend lint/build if dependencies are available. Distinguish pre-existing failures from regressions.
- Replace hardcoded `http://localhost:8000` in `frontend/src/app/page.tsx` and `frontend/src/components/invoice_table.tsx` with a shared configurable API client/base URL. Keep a local development default; reject missing production configuration. Prefer same-origin Next.js server proxy if needed for authenticated requests; do not expose a shared secret in NEXT_PUBLIC variables.
- Extend `backend/core/config.py` with validated REDIS_URL, allowed frontend origins, DEMO_MODE, MOCK_EXTERNAL_SERVICES, public-demo flag and webhook controls. Update `backend/core/queue.py`, intent parser and other consumers to use consistent settings. Make external credentials optional only when their integration is disabled; fail closed when enabled credentials are missing. Restrict CORS in `backend/main.py` to explicitly configured origins.
- Add root `.env.example` and `frontend/.env.example`; document every required/optional setting. Keep actual `.env`, `.env.local`, secrets and local databases out of Git and Docker contexts. Include DATABASE_URL, REDIS_URL, FRONTEND_URL or allowed-origin list, demo flags, RBI_REPO_RATE, HUGGINGFACE_API_KEY and existing Razorpay, Meta, AWS, Slack and Twilio keys. Verify exact names against code.
- Add `backend/core/init_db.py` or a migration entry point. Import `Base`, `InvoiceDB` and `AuditLogDB` before metadata creation; run idempotently on fresh PostgreSQL. Preserve existing data; use migrations for schema changes. Add a bounded database readiness check and extend `/health` to verify Redis and DB; expose no secrets. Check worker readiness separately.

**Gate A:** Configuration is reproducible, frontend no longer targets localhost in production, fresh PostgreSQL initializes correctly, existing behavior is retained.

## 4. Phase B — Safe zero-cost demo
- Extend `backend/services/intent_parser.py` demo classification to correctly distinguish scenario defaults (e.g. partial payment versus promise to pay). Use deterministic fixtures for all supported demo scenarios; avoid relying on keyword order alone. Keep the real HF/Instructor implementation behind an explicit opt-in flag with timeout, quota and safe fallback.
- Introduce injectable mock adapters or explicit guarded branches for `razorpay_mcp_client.py`, `invoice_splitter.py`, `smart_collect.py`, `whatsapp_adapter.py`, `fallback_adapter.py`, direct Razorpay calls in `workers/tasks.py`, and Slack in `state_machine/callbacks.py`. Inspect other outbound call sites, including MCP tooling. Public mode must never call external payment, messaging or inference endpoints; simulated identifiers and payment links must be inert and visibly labeled. Test that outbound network calls are not attempted.
- Keep financial rules, state transitions, SQLAlchemy persistence, audit events and asynchronous execution real. Inspect `backend/api/routes/demo.py`: the synchronous simulator is not proof of RQ execution. Prefer a queued public simulation with job status polling (maintain UI compatibility); at minimum provide a separate protected queue-based demo/test exercising the actual worker. Handle failure, timeout and duplicate submissions.
- Disable public real webhooks by default. If enabled privately, require valid signatures and nonempty secrets (including WhatsApp verification). Reject unsupported or malformed events. Test duplicate deliveries; verify RQ unique-job behavior and durable idempotency where necessary.
- Protect mutations, including `/api/v1/demo/reset`, using server-side authorization; disable reset in public mode unless owner explicitly enables a protected synthetic-only reset. Never delete real audit records. Rate-limit demo submissions, bound payload sizes, amounts, job counts, timeouts and storage growth. Prevent visitors reading each other's data via session-scoped synthetic records or restrict the entire demo to an authenticated audience. Use secure cookies/CSRF protection if applicable. CORS is not authentication. Keep credentials server-side.

**Gate B:** All public scenarios run without live external calls, unauthorized mutations fail, synthetic data is isolated, and the real RQ path is demonstrably exercised.

## 5. Phase C — Containerization and local verification
Create `backend/Dockerfile` (root build context), `.dockerignore`, `docker-compose.yml`, `Caddyfile` and a local override/profile where needed. Use a tested Python 3.12-compatible image or another verified version. Pin resolved dependencies, including RQ support for `unique=True`; do not blindly upgrade. Preserve frontend lockfile and use `npm ci` with a compatible Node LTS version.

Compose services: `db` (PostgreSQL with persistent volume), `redis` (persistent volume, AOF, private network), `init` (one-shot schema initialization), `api`, `worker` and production `proxy`. API and worker share the same image and injected environment. Add health checks, readiness dependencies, restart policies, resource/log limits and graceful shutdown. Expose only the reverse proxy in production; local-only API port may bind to 127.0.0.1. Use non-root processes where practical. Do not bake credentials into images.

Commands to validate against installed versions:
- API: `uvicorn backend.main:app --host 0.0.0.0 --port 8000`
- Worker: `rq worker --url redis://redis:6379/0 --with-scheduler b2b_tasks` (derive URL from configuration if credentials are used).
- Start: `docker compose up -d --build`; inspect `docker compose ps` and `docker compose logs api worker`.
- Frontend: from `frontend`, `npm ci`, `npm run lint`, `npm run build`, and `npm run dev` for local smoke testing.
- Tests: run `python -m pytest` in the verified test environment; ensure tests use isolated fixtures and never the production database. Verify API and worker on PostgreSQL/Redis, not just SQLite or mocks.

**Gate C:** All feasible tests pass; fresh startup succeeds; job processing, scheduled retry, duplicate event handling and persistence survive restart. Record exact commands, results and any remaining failures. Never report skipped tests as passed.

## 6. Phase D — Cloud provisioning and backend deployment
- Owner checkpoint (Azure for Students): present currently verified free-tier limits, $100/12-month credit budget, zero payment-card requirement, spending-limit enforcement, region pricing, disk/IPv4/egress costs, and estimated monthly burn/lifetime before resource creation. Links: https://azure.microsoft.com/en-in/free/students/ ; https://education.github.com/pack . Do not disable the spending limit or upgrade to Pay-As-You-Go. If student verification is unavailable, finish local deployment and document the blocker instead of spending money.
- Owner provisions an Azure Ubuntu VM (`Standard_B2als_v2` 2 vCPU / 4 GiB RAM in Central India with a 64 GiB P6 Premium SSD OS disk, or `Standard_B2ats_v2` 750-hr free fallback), SSH key, and Standard Static Public IPv4; configure Network Security Group (NSG) inbound rules for ports 22 (restricted to owner IP where feasible), 80, and 443 only. Assist with Docker Engine/Compose installation using https://docs.docker.com/engine/install/ubuntu/ . Never expose Redis 6379, PostgreSQL 5432 or FastAPI 8000 publicly.
- Clone the approved deployment branch on the VM, create `.env` with mode 600, set strong database password and public-demo/mock flags, and start Compose (`docker compose up -d --build`, without `docker-compose.local.yml`). Verify container health, worker, persistence, disk/memory and bounded logs.
- Owner chooses a free DNS hostname (e.g. DuckDNS) and points it at the VM's public IPv4. Configure Caddy `reverse_proxy api:8000` with the approved hostname (`BACKEND_SITE_ADDRESS`); verify HTTPS and certificate renewal. If DNS or inbound ports are blocked, document alternatives for approval; do not use insecure HTTP for public financial-demo endpoints.
- Validate public exposure only after Gate B security checks and owner approval. Keep management endpoints private. Test `curl https://<backend-host>/health` and authenticated/authorized routes. Capture results without secrets.

**Gate D:** Backend reachable over valid HTTPS, worker running, private internal services, no paid resources and owner-approved exposure.

## 7. Phase E — Frontend and end-to-end validation
- Owner imports repository into Vercel (https://vercel.com/), root directory `frontend`, approved production branch, Next.js preset, `npm ci` and `npm run build`. Verify Hobby eligibility. Set public backend URL or server-only proxy settings as implemented. Set the exact assigned Vercel origin in backend configuration and recreate affected containers. Never expose secret keys through browser environment variables.
- Validate from the deployed browser: invoice list, audit details, all supported simulation scenarios, loading/error states, session isolation and worker job completion. Check HTTPS, CORS and network responses. Demonstrate persistence after controlled restart. Ensure all links and simulated operations are clearly labeled.
- Optional only after owner approval: enable Hugging Face inference privately if model/provider and free quota are verified; impose a hard usage ceiling and fallback. Public mode remains mock by default. Do not enable real payment or messaging services.

**Gate E:** Shareable frontend URL, secure backend URL, reproducible demo and no paid or live external calls.

## 8. Phase F — CI/CD, operations and handover
- Add `.github/workflows/ci.yml` with backend tests and frontend lint/build; use isolated services, fake credentials and free GitHub Actions allowance. Add optional `.github/workflows/deploy.yml` only after manual deployment works. Use protected deployment environments, least privilege, pinned SSH host key, repository secrets, approved branch and health checks. Do not auto-deploy unreviewed changes.
- Document manual deployment, environment variables, logs, database backup/restore, restart and rollback. Preserve volumes; take a backup before schema changes. Use previous tested Git revision/image for rollback; never run `docker compose down -v` on shared/production data.
- Provide final handoff: changed files, architectural decisions, test evidence, remaining blockers, owner actions, URLs (if actually deployed), cost verification, known limitations and rollback steps. Update README with local and production demo instructions. Do not claim deployment succeeded without verifying it.

## 9. Acceptance checklist
- [ ] Existing business logic and state machine preserved; tests pass or failures explicitly documented.
- [ ] All twelve demo scenarios in `backend/api/routes/demo.py` tested: promise_to_pay, dispute, partial_payment, missing_po, ledger_conflict, neft_payment, contact_update, payment_failed, mandate_failure, virtual_account_credited, voice_recovery, payment_captured.
- [ ] Real RQ worker processes a queued job; scheduled retry and duplicate delivery tested.
- [ ] PostgreSQL and Redis retain required data across container restart; audit trail remains consistent.
- [ ] Public demo uses synthetic data only, has bounded usage, protected mutations and no external network calls for payment, messaging or AI.
- [ ] Fresh clone can be started from documented steps; no secrets committed; internal ports not public.
- [ ] Backend and frontend verified over HTTPS; no hardcoded local URLs in production.
- [ ] Zero-cost provider configuration verified by owner; optional real inference and automatic deploy remain off unless approved.

## 10. Initial instruction to Antigravity
Read this document and repository instructions, inspect the live checkout, then implement Phases A–C locally first. Produce a brief implementation plan mapping changes to files, then execute and validate it. Continue with Phases D–F only after the relevant owner checkpoints. If a cloud dependency is unavailable, deliver the working local containerized solution and exact remaining steps. Keep a concise progress log with completed, failed, skipped and blocked tasks. Do not silently substitute paid services or change project architecture.
