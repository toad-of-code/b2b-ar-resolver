# Architectural Decisions

This document tracks the rationale behind the architectural and implementation choices made during the development of the Razorpay B2B Accounts Receivable Agent. It is organized by Phase, breaking down standard (obvious) practices and custom (non-obvious) decisions made to satisfy strict compliance and stability requirements.

---

## Phase 1: The Persistence Layer

### The Obvious Choices
1. **Pydantic `BaseSettings` for Config:** Standard FastAPI practice. It forces strict type-checking on environment variables so the app crashes immediately on startup if an API key or DB URL is missing, rather than failing silently later.
2. **SQLAlchemy ORM + Repository Pattern:** Mandated by the project conventions. It strictly separates the database logic from the business logic (which is handled by the state machine).
3. **UUIDs as Primary Keys:** Instead of auto-incrementing integers, `UUID4` was used. This prevents ID-guessing attacks (where a malicious user loops through `invoice_id=1, 2, 3...`) and makes database merging easier for horizontal scaling.
4. **Timezone-Aware Datetimes:** `DateTime(timezone=True)` was used for all timestamps. Financial/RegTech applications span multiple timezones, and storing naive datetimes is a massive liability for auditing.

### The Non-Obvious Choices

1. **The Repository Context Manager (`__enter__` / `__exit__`)**
   * *The Choice:* Instead of letting FastAPI endpoints or RQ Workers manually call `session.close()`, `InvoiceRepository` was implemented as a strict Python context manager (`with InvoiceRepository() as repo:`).
   * *Why:* LLM calls and background workers are notoriously unstable. If they crash midway, they leave "zombie" connections open. By overriding `__exit__`, the repository mathematically guarantees that the connection is closed and returned to the pool, preventing PostgreSQL exhaustion (verified in Scenario 1.3).

2. **Pessimistic Locking at the `SELECT` level (`with_for_update`)**
   * *The Choice:* Locking was implemented at the exact moment the row is pulled from the DB (`session.query(InvoiceDB).with_for_update().get(id)`). 
   * *Why:* In a webhook-heavy architecture, services might fire multiple events (e.g., `payment.failed` and `subscription.halted`) at the exact same millisecond. If the row was locked at the *write* phase, both threads would have already read the old state (Dirty Read anomaly). Locking at the *read* phase forces parallel threads to wait in line at the database level (verified in Scenario 1.1).

3. **Low-Level ORM Events for Audit Immutability**
   * *The Choice:* Instead of relying on application-level constraints (e.g., just not writing an `update_audit_log` function), `@event.listens_for(AuditLogDB, "before_update")` was bound directly to the SQLAlchemy mapper.
   * *Why:* Application-level rules can be accidentally bypassed by future developers. By binding it to the ORM core, even a raw `session.commit()` on an altered audit log will raise a hard `IntegrityError`. It is physically impossible to tamper with history (verified in Scenario 1.4).

4. **Decoupled Models (No bi-directional `relationship()`)**
   * *The Choice:* `AuditLogDB` uses a raw `ForeignKey` to link to `InvoiceDB`, but a bi-directional `relationship(back_populates="audits")` was intentionally omitted from the `InvoiceDB` model.
   * *Why:* If a single invoice has 500 historical audit logs, an improperly lazy-loaded `relationship` might fetch all 500 logs into memory instantly, destroying performance. Keeping them decoupled forces developers to query the logs only when explicitly needed. (Note: This required enforcing manual `session.flush()` ordering during inserts).

5. **Using Generic `JSON` instead of PostgreSQL's `JSONB`**
   * *The Choice:* For the `metadata_payload` column, SQLAlchemy's generic `JSON` type was used instead of the Postgres-specific `JSONB`.
   * *Why:* While `JSONB` is faster for deep querying, this system relies on an *append-only* audit log where querying *inside* the JSON payload is rare. Using the generic `JSON` type maintained codebase compatibility with in-memory SQLite, enabling blazing-fast `pytest` white-box testing without sacrificing production stability.

---

## Phase 2: The Brawn (Compliance State Machine)

### The Obvious Choices
1. **Strict 5-State Taxonomy:** Defined exactly the 5 states mandated by the requirements (`new`, `net_30_warning`, `net_45_escalation`, `promise_to_pay_hold`, `legal_dispute`) without any ambiguous intermediate states, strictly enforcing the RBI/TRAI compliance flow.
2. **Explicit Type Hinting:** Used strict Python typing (`float`, `date`, `Machine`, `EventData`) throughout the state machine logic. This ensures compatibility with Pydantic schemas and FastAPI, and provides strict validation ahead of runtime.
3. **Standard Python Logging:** Configured callbacks in `callbacks.py` to use the standard `logging` module instead of `print()` statements. This guarantees that background worker execution logs are properly formatted and easily captured by enterprise observability platforms (e.g., Datadog, ELK).

### The Non-Obvious Choices

1. **`send_event=True` (Decoupling State from Side-Effects)**
   * *The Choice:* Instead of defining callback functions as native instance methods on the `B2BInvoice` class, the `transitions.Machine` was initialized with `send_event=True`.
   * *Why:* This single parameter passes the entire event context (including the invoice model) to independent functions in a separate file (`callbacks.py`). This strictly enforced the Separation of Concerns: `invoice_machine.py` only handles mathematical logic and transitions, while `callbacks.py` acts as the pure side-effect layer (API hooks, Slack alerts).

2. **Abstracting the MSMED Calculator as a Pure Function**
   * *The Choice:* The 3x Bank Rate penalty calculation (`calculate_msmed_interest`) was deliberately excluded from the `B2BInvoice` model.
   * *Why:* Keeping this calculation as a standalone, deterministic "pure function" allows for exhaustive unit testing of complex financial math (leap years, floating point rounding) completely independently of the state machine. It also enables the frontend to project future penalties without mutating the core object.

3. **Dynamic Time Evaluation vs. Static State (Anti-Stale Data)**
   * *The Choice:* `days_overdue` was not stored as a static integer attribute on the model. Instead, conditions like `is_30_days_overdue` calculate the delta directly against `date.today()` dynamically.
   * *Why:* Background `RQ` workers can experience extreme delays during End-of-Month (EOM) webhook spikes. If an invoice's state was statically hydrated hours ago, checking a static `days_overdue` integer could lead to illegal decisions. Evaluating `date.today()` at the *exact millisecond* of execution guarantees the truth.

4. **Idempotent Wildcard Sources (`*`)**
   * *The Choice:* Transition intents initiated externally by users (like `receive_promise` and `dispute_raised`) were mapped with `source='*'` (any state).
   * *Why:* Human B2B interaction is non-linear. A CFO might email a dispute while the invoice is still `new` or right before the `net_45_escalation`. Forcing wildcard sources ensures the system can immediately interrupt the compliance cadence and safely enter a holding pattern, avoiding a `MachineError`.

5. **Resolving the Floating-Point Precision Conflict**
   * *The Choice:* The `calculate_msmed_interest` function explicitly wraps its output in `round(interest_only, 2)`.
   * *Why:* While the mathematical formula yields precise numbers (e.g., `4954.65234...`), passing a raw, unrounded 10-decimal float directly to the Razorpay SDK (which strictly expects standardized currency formats) would cause an immediate Pydantic serialization crash at the API boundary.

6. **The "Hydration" Fix for Initialization**
   * *The Choice:* The state machine was initialized dynamically (`initial=invoice.state`) rather than hardcoding `initial='new'`.
   * *Why:* When a background worker spins up, it pulls an existing invoice from PostgreSQL. If the machine reset to `new` on instantiation, all prior compliance progress would be silently wiped out in memory.

---

## Phase 4: Webhook Ingestion (The Gateway)

### The Obvious Choices

1. **Using FastAPI as the Framework:** FastAPI is the standard for high-performance, asynchronous Python APIs. It perfectly suits the requirement for sub-50ms responses to webhooks.
2. **Pydantic for Payload Validation:** Validating Razorpay and Meta webhooks using strictly typed `BaseModel` classes guarantees that malformed data is rejected immediately at the gateway (with a `422 Unprocessable Entity`), never reaching the background workers or database.
3. **HMAC-SHA256 Signature Verification:** Using standard cryptographic hashing to verify `X-Razorpay-Signature` against our webhook secret, ensuring all incoming payloads are authentically from Razorpay.

### The Non-Obvious Choices

1. **"Zero Heavy Lifting" Architecture (100% Deferred Execution)**
   * *The Choice:* Absolutely no database reads/writes, LLM API calls, or complex logical parsing are performed in `webhooks.py`. The endpoint simply validates the signature, dumps the JSON payload into a Redis `task_queue`, and instantly returns `{"status": "ok"}`.
   * *Why:* Webhook providers (Razorpay/Meta) mandate extremely short timeouts (e.g., 5 seconds) before they assume failure and aggressively retry. If the endpoint waited for a database lock or an LLM response, it would time out under heavy load, causing an avalanche of retries and potential double-charging.

2. **Dynamic Request Hashing for Idempotency (`job_id=webhook_id`)**
   * *The Choice:* Instead of letting `rq` auto-generate random background job IDs, the incoming raw HTTP body is hashed using `hashlib.sha256(raw_body).hexdigest()`, and this hash is used as the `job_id` when enqueuing the background task with the explicit `unique=True` argument.
   * *Why:* If a network glitch causes Razorpay to send the exact same webhook payload twice, Redis (`rq`) executes an atomic Lua script that automatically rejects the second payload (`DuplicateJobError`) because a job with that exact ID already exists in the queue. This is a highly efficient, database-free way to enforce idempotency and prevent duplicate data processing before the background worker even boots up.

3. **Pydantic Schema Tolerance (`extra="ignore"`)**
   * *The Choice:* The `RazorpayWebhookPayload` and `WhatsAppWebhookPayload` Pydantic models explicitly include `model_config = ConfigDict(extra="ignore")`.
   * *Why:* Third-party APIs frequently and silently add new fields to their webhook payloads over time. If Pydantic were configured strictly (which is usually best practice for internal APIs), it would crash with a `422` error every time Razorpay added a harmless new data field. Forcing "ignore" ensures we parse the fields we need and silently drop the rest, guaranteeing forward-compatibility without breaking our ingestion pipeline.

---

## Phase 5: Background Execution (The Muscle)

### The Obvious Choices

1. **Redis Queue (RQ) for Asynchronous Task Offloading:** Using Redis Queue (`@job('b2b_tasks')`) to completely decouple webhook ingestion from heavy downstream operations (LLM queries, state transitions, and database updates), ensuring FastAPI never blocks.
2. **Dedicated Task Handlers per Webhook Source:** Structuring separate worker entry points for distinct event streams (`process_razorpay_event` for payment failures and `process_whatsapp_message` for client replies), preventing cross-stream schema bleeding.
3. **Exponential Backoff on 3rd-Party Failures:** Configuring an explicit retry policy (`Retry(max=3, interval=[10, 60, 300])`) on background jobs to handle transient 503s or network blips from external APIs (Razorpay, Hugging Face).
4. **Extended Job Timeouts (`timeout=600`):** Overriding RQ's standard 180s timeout with a 10-minute timeout on worker tasks to accommodate cold-starts and inference latency on serverless LLM endpoints.
5. **Asynchronous Audit Logging:** Writing immutable audit entries (`_log_audit` -> `AuditLogDB`) inside worker execution blocks to guarantee regulatory traceability without slowing down the synchronous webhook gateway.

### The Non-Obvious Choices

1. **Pessimistic Row Locking (`SELECT ... FOR UPDATE`) Over Trusting Payload State**
   * *The Choice:* The worker completely ignores any invoice state provided inside the webhook payload, instead fetching the fresh record using `repo.get_invoice_with_lock(invoice_id)` at the exact moment of execution.
   * *Why:* During an End-of-Month (EOM) spike, hundreds of jobs may queue in Redis. By the time a worker dequeues a task minutes later, other concurrent workers or user actions may have transitioned the invoice. Acquiring a row-level pessimistic lock (`FOR UPDATE`) guarantees the worker operates strictly against the latest database truth and eliminates race conditions.

2. **Worker Process Recycling (`--max-jobs 100`) Over Manual Garbage Collection**
   * *The Choice:* Rather than attempting manual Python garbage collection (`gc.collect()`), worker processes are configured to self-terminate and recycle after processing 100 jobs (`max_jobs=100`).
   * *Why:* Python's internal memory management suffers from severe memory fragmentation and unreleased C-extension buffers (e.g., SQLAlchemy connection pools and HTTP/LLM client caches). Forcing the process to exit after 100 jobs allows the OS kernel to completely reclaim all RAM before the process manager (Docker/systemd) respawns a fresh worker daemon (verified in Scenario 5.2).

3. **Asserting Against `ScheduledJobRegistry` Instead of `FailedJobRegistry`**
   * *The Choice:* When testing exponential backoff failures, assertions inspect RQ's `ScheduledJobRegistry` rather than `FailedJobRegistry`.
   * *Why:* In RQ's execution lifecycle, a job configured with a `Retry` policy that raises an unhandled exception is not treated as a hard failure. RQ intercepts the exception and moves the job into `ScheduledJobRegistry` with a future execution timestamp (`interval=[10, 60, 300]`). It only transitions to `FailedJobRegistry` once all retry attempts are exhausted (verified in Scenario 5.3).

4. **Expanding Exception Boundaries to Include State Machine Instantiation**
   * *The Choice:* The `machine = create_invoice_machine(b2b_invoice)` initialization was placed strictly inside the worker's `try...except` block, alongside the state transitions.
   * *Why:* Wrapping only the transition calls (`b2b_invoice.escalate_45()`) left the constructor unprotected. Corrupted DB states or schema mismatches would cause `transitions.Machine` initialization to throw an uncaught exception, crashing the entire worker thread. Wrapping the factory call guarantees all state engine exceptions are caught, logged, and safely isolated.

5. **Decoupled Pure-Python Domain Model (`B2BInvoice`) vs. ORM (`InvoiceDB`)**
   * *The Choice:* Transitions were attached to a lightweight, pure-Python wrapper (`B2BInvoice`) rather than binding `transitions.Machine` directly to the SQLAlchemy `InvoiceDB` model.
   * *Why:* Attaching dynamic state machine mechanics directly to an active ORM entity causes session lifecycle detachment, dirty-checking collisions, and serialization hurdles in background queues. Decoupling the domain logic ensures the state machine remains pure, with state changes explicitly mapped back to the ORM model before commit.

6. **Just-In-Time (JIT) Invoice Provisioning on Webhook Miss**
   * *The Choice:* In `process_razorpay_event`, if `get_invoice_with_lock` returns `None`, the worker dynamically provisions the invoice in the `new` state, records an `invoice_created` audit log, and proceeds with overdue evaluation.
   * *Why:* External webhooks (e.g., `payment.failed`) can arrive before an invoice is synchronized into PostgreSQL via internal APIs. Discarding the webhook would lead to dropped accounts receivable items. JIT creation ensures zero data loss while preserving the audit trail.

7. **In-Process Worker Testing (`rq.SimpleWorker`) & Repository Session Monkeypatching**
   * *The Choice:* Evaluated Phase 5 test scenarios using `rq.SimpleWorker` with `pytest.MonkeyPatch` on `InvoiceRepository` to inject the isolated SQLite in-memory `db_session` fixture (`_owns_session=False`).
   * *Why:* Standard RQ workers rely on `os.fork()`, which is unsupported on Windows and breaks in-memory SQLite fixtures (which cannot be shared across OS process boundaries). In-process execution with session patching allowed 500-job flood tests and retry backoffs to run in milliseconds without requiring external PostgreSQL instances or separate OS daemons.

---

## Phase 6: External Communication (The Voice)

### The Obvious Choices

1. **Using a Meta API Wrapper (`whatsapp-python`):** Utilizing `heyoo.WhatsApp` to abstract away the heavily nested JSON payloads and authentication headers required by Meta's Graph API, speeding up delivery and reducing API syntax errors.
2. **Cascading Failures to Email/Voice:** If Meta returns a `User Not Found` or number blocked error, the system cannot silently drop the accounts receivable follow-up. Instantly cascading to a `FallbackAdapter` (AWS SES / Twilio) ensures the notification is always delivered via omnichannel routing.

### The Non-Obvious Choices

1. **Pre-flight Variable Count Validation:**
   * *The Choice:* Instead of just forwarding the payload to Meta and waiting for a `400 Bad Request` because of a mismatched template variable count, we hardcoded `template_expected_params` locally to validate variable counts *before* making the HTTP call.
   * *Why:* This prevents unnecessary network latency, saves API quota limits, and instantly surfaces developer logic errors locally (as seen in Scenario 6.2) rather than burying them in asynchronous Meta webhook failure logs.
2. **Local Interception of the 24-Hour Rule:**
   * *The Choice:* The 24-hour Meta session window rule is strictly enforced *inside* our `WhatsAppService` using timestamp validation. If the agent attempts to send a free-form message (`send_dynamic_reply`) outside the 24-hour window, the adapter intercepts the request and automatically swaps the payload to a generic DLT template.
   * *Why:* Relying on Meta to reject out-of-window messages risks accumulating policy strikes against the WhatsApp Business Account, which can lead to permanent bans. Local enforcement guarantees 100% compliance with Meta's strict engagement rules.

---

## Phase 7: Core Business Logic & Specific Features

### The Obvious Choices

1. **Razorpay SDK for Virtual Accounts & Payment Links:** Using the official `razorpay` Python SDK (v2.0.1) to create Smart Collect Virtual Accounts and Partial Payment Links, ensuring compatibility with Razorpay's API versioning and authentication scheme.
2. **Exponential Backoff on All SDK Calls:** Wrapping every Razorpay SDK call (`virtual_account.create`, `payment_link.create`) in a `max_retries=3` loop with doubling `time.sleep(backoff)` to gracefully handle transient HTTP 429 rate limits without crashing background jobs.
3. **Paise Conversion at the Service Boundary:** Converting INR amounts to paise (`int(amount * 100)`) at the earliest possible point inside `SmartCollectService` and `InvoiceSplitterService`, before constructing the SDK payload. This prevents floating-point drift from propagating into Razorpay's API.
4. **Simple Interest for Daily Granularity in `BillingEngineService`:** Using the formula `P × R × T / (365 × 100)` for penal charge calculation. While the MSMED Act references monthly compounding, simple interest at daily granularity provides a conservative, auditable baseline that is transparent in the KFS disclosure.
5. **Lazy Imports in MCP Server (`_get_dependencies()`):** Deferring all database and state machine imports into a factory function to prevent `settings` validation from triggering at module import time, which would break test collection when `DATABASE_URL` is not set.

### The Non-Obvious Choices

1. **`reconcile_offline_payment()` with Pessimistic Locking Over Event-Sourced Ledger**
   * *The Choice:* Instead of building an event-sourced ledger that replays NEFT credit events to derive invoice state, `SmartCollectService.reconcile_offline_payment()` directly acquires a pessimistic row lock (`get_invoice_with_lock`) and performs a single-shot state mutation (`current_state = "paid"`).
   * *Why:* Event-sourced architectures introduce significant complexity (snapshot management, projection rebuilding) that is not justified for a hackathon scope. The pessimistic lock guarantees linearizability — if two `virtual_account.credited` webhooks arrive simultaneously, the second thread blocks at the database level until the first commits, then sees `current_state == "paid"` and records a `duplicate_offline_payment_prevented` audit entry instead of double-crediting (verified in Scenario 7.1).

2. **Dual Audit Entries for Duplicate Payment Prevention**
   * *The Choice:* When `reconcile_offline_payment()` detects an already-paid invoice, it doesn't silently return. It writes a separate `duplicate_offline_payment_prevented` audit entry with the full virtual account ID, amount, and reason metadata before returning a `rejected_already_paid` status.
   * *Why:* In B2B finance, "silent drops" are unacceptable. The CFO needs a paper trail proving why a second NEFT transfer was not credited. The dual-audit approach (one `smart_collect_settled`, one `duplicate_offline_payment_prevented`) provides complete forensic visibility for reconciliation disputes.

3. **Strict Domain Validation Before SDK Call in `InvoiceSplitterService`**
   * *The Choice:* `create_partial_payment_link()` raises a `ValueError` for `amount <= 0` or `amount > remaining_balance` *before* constructing the Razorpay payload, rather than relying on the Razorpay API to reject invalid amounts.
   * *Why:* Razorpay's API would accept a payment link for an amount exceeding the invoice balance — it has no concept of our internal ledger. If we delegated this validation to the SDK, a malicious or buggy LLM-extracted amount could generate a legitimate payment link for ₹10L on a ₹50K invoice, creating a fraudulent over-collection vector. Local validation eliminates this entirely (verified in Scenario 7.2).

4. **Adding `PAYMENT_CONTACT_UPDATE` as a First-Class Intent**
   * *The Choice:* Instead of treating "Please forward this to accounts@acme.com" as an `UNKNOWN` intent (which triggers the Zero Trust Hard Lock), a dedicated `PAYMENT_CONTACT_UPDATE` variant was added to the `IntentType` enum with an explicit handler in `process_whatsapp_message`.
   * *Why:* The Hard Lock is designed for genuinely unclassifiable intents where the safe action is to freeze and escalate. Contact-update requests are a common, well-defined B2B workflow (Feature 10: Multi-Stakeholder Routing). Treating them as `UNKNOWN` would freeze legitimate invoices and generate false-positive escalations to Account Managers, degrading trust in the system's autonomy.

5. **`contact_email` on `B2BUserIntent` Over Separate DB Column**
   * *The Choice:* The new stakeholder email extracted from a `PAYMENT_CONTACT_UPDATE` intent is stored as an optional `contact_email` field on the transient `B2BUserIntent` Pydantic model and persisted only in the `AuditLogDB.metadata_payload` JSON, rather than adding a new column to `InvoiceDB`.
   * *Why:* Adding a `forwarded_to_email` column to the invoice table would require an Alembic migration and would conflate the invoice's payment state with its routing metadata. The audit log is the correct home for this data — it preserves the full history of *who* the invoice was forwarded to and *when*, without polluting the core invoice schema.

6. **MCP Server Tool Functions as Stateless Database Accessors**
   * *The Choice:* Each MCP tool (`fetch_invoice_status`, `escalate_invoice`, `calculate_penal_interest`, `list_overdue_invoices`) opens its own `SessionLocal()`, performs its operation, and closes the session in a `finally` block. No session state is shared between tool calls.
   * *Why:* MCP tool invocations from Claude/Cursor are inherently stateless RPC calls. Sharing a session across tool calls would create transaction isolation violations (one tool reading uncommitted writes from another) and connection leaks if the AI workspace disconnects mid-conversation. The per-call session pattern mirrors the FastAPI dependency injection model and ensures each tool call is an atomic, isolated database transaction.

7. **Regex Email Extraction in DEMO_MODE Intent Parser**
   * *The Choice:* When `DEMO_MODE=True`, the `PAYMENT_CONTACT_UPDATE` branch uses `re.search(r'[\w\.-]+@[\w\.-]+', raw_text)` to extract the email address from the raw text, falling back to `accounts@acmecorp.com` if no match is found.
   * *Why:* In DEMO_MODE, the LLM is bypassed entirely. Without regex extraction, the demo would always route to a hardcoded email, making the Scenario 7.4 test meaningless. The regex provides a lightweight, deterministic extraction path that mirrors what the LLM would do in production (populating `contact_email` on the Pydantic model) without requiring API calls.
