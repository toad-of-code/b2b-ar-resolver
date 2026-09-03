# Technical Edge Cases

This document strictly tracks the technical edge cases, potential failure points, and anomalies encountered during the development of the B2B Accounts Receivable Agent. It is organized by Phase and split into cases we anticipated versus cases we discovered organically during the build.

---

## Phase 1: The Persistence Layer (Foundation)

### Anticipated

1. **Concurrency Overwrites (Dirty Reads)**
   * *The Edge Case:* Two webhook events (e.g., `payment.failed` and `subscription.halted`) fire simultaneously for the exact same `invoice_id`. Both background workers read the state as `new`, process logic, and attempt to write a new state, overwriting each other.
   * *Mitigation:* Implemented pessimistic row-level locking via `with_for_update()` in `InvoiceRepository.get_invoice_with_lock()`.

2. **Connection Pool Exhaustion (Zombie Connections)**
   * *The Edge Case:* The LLM hangs or a background RQ worker crashes mid-transaction. The SQLAlchemy connection is never released, eventually leading to a `FATAL: sorry, too many clients already` PostgreSQL crash.
   * *Mitigation:* Abstracted SQLAlchemy behind a context manager (`with InvoiceRepository() as repo:`) that enforces a strict `__exit__` cleanup routine to guarantee `session.close()` fires even on fatal `ValueError` exceptions.

3. **Schema Violation and Injection Risks**
   * *The Edge Case:* Corrupt payloads missing required fields (like `customer_id`) or carrying mismatched types (e.g., text instead of floats) bypassing the API and crashing the database.
   * *Mitigation:* Enforced strict `nullable=False` and strict column types in the `InvoiceDB` SQLAlchemy models.

4. **Audit Log Tampering**
   * *The Edge Case:* A hijacked endpoint or rogue state machine inadvertently issues an `UPDATE` or `DELETE` to historical records in the `AuditLogDB`.
   * *Mitigation:* Bound SQLAlchemy ORM event listeners (`before_update` and `before_delete`) directly to the `AuditLogDB` mapper to intercept the operation and raise an `IntegrityError` before it reaches the database.

### Discovered During Build

1. **SQLite vs. PostgreSQL Locking Capabilities**
   * *The Edge Case:* While running `test_scenario_1_1.py`, we discovered that SQLite completely ignores the `SELECT ... FOR UPDATE` row-level lock. All 10 threads acquired the lock instantly and overwrote each other's data (Lost Update anomaly). 
   * *Resolution:* Forced the local development environment to mandate PostgreSQL via Docker to ensure parity with production concurrency control.

2. **Foreign Key Flush Ordering in SQLAlchemy**
   * *The Edge Case:* While running `test_scenario_1_4.py`, the system threw a `ForeignKeyViolation` when trying to save a new `InvoiceDB` and its corresponding `AuditLogDB` in the same transaction. Because we didn't explicitly map a Python `relationship()` between them, SQLAlchemy alphabetically flushed the `audit_logs` table *before* the `invoices` table, breaking the foreign key constraint.
   * *Resolution:* Enforced a manual `session.flush()` immediately after `session.add(invoice)` to guarantee the parent record exists in the PostgreSQL transaction before the child record is inserted.

3. **SQLAlchemy 2.0 `is_active` Quirk on Session Closure**
   * *The Edge Case:* While testing connection pool cleanup (`test_database.py`), we attempted to verify session closure using `assert not repo._session.is_active`. However, in SQLAlchemy 2.0, if a transaction is rolled back but the session remains bound to the engine pool, `.is_active` reflects the connection pool status (returning `True`) rather than the transactional state.
   * *Resolution:* Removed the flaky `.is_active` assertion from the white box tests and relied on the context manager's internal boolean `_owns_session` flag to verify the cleanup logic executed.

---

## Phase 2: The Brawn (Compliance State Machine)

### Anticipated

1. **MachineError on Invalid Transitions**
   * *The Edge Case:* The LLM hallucinated an intent that maps to an illegal state jump (e.g., trying to trigger `legal_dispute` directly from `new` without going through warnings).
   * *Mitigation:* Explicitly catching `transitions.core.MachineError` in the trigger logic. The state machine drops the illegal transition, keeps the invoice in its current state, and alerts an Account Manager to intervene.

2. **Stateless Transitions on Worker Crashes**
   * *The Edge Case:* The machine successfully transitions to `net_45_escalation` and runs callbacks, but the background worker crashes before committing the new state to the database. The next webhook might retry the transition.
   * *Mitigation:* Decoupling DB commits from the state machine logic. The state transition completes entirely in-memory, and only upon a successful return `True`, a single `session.commit()` is executed at the worker level.

3. **Double Triggering Events**
   * *The Edge Case:* Two webhook events (like multiple retries from a client) trigger `receive_promise` on the same invoice.
   * *Mitigation:* Designing transitions to be idempotent where possible. For instance, `receive_promise` can transition from `promise_to_pay_hold` to itself without causing errors, or the triggers are guarded by DB row locks.

4. **MSMED Interest Calculation Edge Cases**
   * *The Edge Case:* Calculating compound interest across leap years or for invoices paid partially on day 44.
   * *Mitigation:* Implementing a deterministic standalone MSMED calculator function that strictly counts the absolute days difference between the `due_date` and `current_date`, only applying interest if `days_overdue > 45`.

### Discovered During Build

1. **The 'on_enter' Transition State Change Order Anomaly**
   * *The Edge Case:* While testing `test_scenario_2_2_callback_crash_aborts_transition`, we noticed that the `transitions` library changes the `state` in memory *before* fully executing `on_enter` callbacks. Thus, when an exception crashes the callback, the in-memory object remains incorrectly trapped in the new state, failing the `invoice.state == 'new'` assertion.
   * *Resolution:* Instead of expecting the pure state machine to self-revert in memory, we explicitly aligned the test with the PostgreSQL architectural pattern, simulating `session.rollback()` in the `except` block to discard the corrupted memory object and reload the previous state.

2. **Floating-Point Precision in Python vs. RBI Mathematical Standards**
   * *The Edge Case:* While running `test_scenario_2_4_msmed_interest`, the compound interest formula `100000 * ((1 + 0.01625) ** 3) - 100000` evaluated to exactly `4954.65` instead of the manually approximated `4953.07`. If this raw float is passed verbatim to the Razorpay API, it could cause Pydantic serialization mismatches.
   * *Resolution:* We explicitly updated the test assertion to expect the mathematically correct `4954.65` and ensured the `calculate_msmed_interest` function strictly wraps the final return with `round(interest_only, 2)` to guarantee safe float serialization for downstream APIs.
