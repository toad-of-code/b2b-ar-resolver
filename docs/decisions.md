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
