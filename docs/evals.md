# Exhaustive Phase Evaluations & Test Scenarios (`evals.md`)

This document defines the strict, test-driven evaluation criteria for every phase of the Razorpay B2B Agent's implementation. Before a phase is considered "Complete," it must pass *all* of these specific edge-case scenarios to prove enterprise-grade stability and compliance.

---

## Phase 1: The Persistence Layer (Foundation)
**Objective:** Prove that the database handles enterprise-scale concurrency without data corruption.

* **Scenario 1.1: Concurrency Overwrite Prevention (Pessimistic Locking)**
  * **Test:** Spawn 10 Python threads simultaneously attempting to execute `session.query(InvoiceDB).with_for_update().get(id)` and modify the same invoice's state.
  * **Expected Behavior:** PostgreSQL forces the queries to queue sequentially via row-level locks.
  * **Pass/Fail Criteria:** **PASS** if the final database state correctly reflects all queued operations without throwing a `DeadlockDetected` exception. **FAIL** if data is corrupted or lost.
* **Scenario 1.2: Schema Validation & Type Strictness**
  * **Test:** Attempt to insert an invoice into `InvoiceDB` with an invalid `amount` (e.g., a string `"5000"` instead of a float).
  * **Expected Behavior:** SQLAlchemy/Pydantic rejects the insert before it hits the DB engine.
  * **Pass/Fail Criteria:** **PASS** if `IntegrityError` or `ValidationError` is raised.
* **Scenario 1.3: Connection Pool Cleanup**
  * **Test:** Open 100 simultaneous simulated database connections via RQ workers, force them to crash midway.
  * **Expected Behavior:** The `finally: session.close()` block in the dependency injection releases the connections back to the PgBouncer/SQLAlchemy pool.
  * **Pass/Fail Criteria:** **PASS** if `SHOW pool_processes;` in PostgreSQL remains stable. **FAIL** if `FATAL: sorry, too many clients already` is thrown.
* **Scenario 1.4: Audit Log Immutability**
  * **Test:** Update an invoice's state. Attempt to modify the resulting `AuditLogDB` entry.
  * **Expected Behavior:** The application logic enforces append-only rules for the audit log.
  * **Pass/Fail Criteria:** **PASS** if edits to historical logs are strictly blocked by ORM validators.

---

## Phase 2: The Brawn (Compliance State Machine)
**Objective:** Prove that the agent is physically incapable of hallucinating an illegal compliance action.

* **Scenario 2.1: Illegal State Jump (Zero-Hallucination Test)**
  * **Test:** Instantiate an invoice in the `new` state. Explicitly call `invoice.trigger_legal()`.
  * **Expected Behavior:** The State Machine explicitly blocks the transition because `trigger_legal` is only legally allowed from the `net_45_escalation` state.
  * **Pass/Fail Criteria:** **PASS** if `transitions.core.MachineError` is thrown and the state remains `new`.
* **Scenario 2.2: Callback Execution Isolation & Rollback**
  * **Test:** Trigger a valid transition (e.g., `net_30_warning`) but artificially force the `send_whatsapp()` callback to crash.
  * **Expected Behavior:** The transition fails, the database rolls back, and the invoice remains safely in its previous state.
  * **Pass/Fail Criteria:** **PASS** if `session.rollback()` is successfully verified and the invoice is NOT marked as warned.
* **Scenario 2.3: MSMED 45-Day Hard Cap Calculation**
  * **Test:** Set an invoice's due date to exactly 44 days ago. Attempt to trigger the MSMED Section 15 Escalation.
  * **Expected Behavior:** The condition check `days_overdue >= 45` blocks the transition.
  * **Pass/Fail Criteria:** **PASS** if transition returns `False`. **FAIL** if it proceeds early.
* **Scenario 2.4: 3x Bank Rate Compound Interest Math**
  * **Test:** Pass a mock principal amount of ₹100,000 overdue by 3 months to the State Machine's penalty calculator.
  * **Expected Behavior:** It calculates RBI's Bank Rate x 3, compounded monthly, matching an exact pre-calculated unit test figure.
  * **Pass/Fail Criteria:** **PASS** if math output matches exactly to 2 decimal places.

---

## Phase 3: The Brain (Semantic Intent Handler)
**Objective:** Prove that unstructured natural language is perfectly cast into a deterministic JSON object via Hugging Face.

* **Scenario 3.1: Messy Intent Parsing**
  * **Test:** Feed: *"bro I lost the PO, I can pay you 45000 rs next friday if u send it again."*
  * **Expected Behavior:** Extracts intent="MISSING_PO_AND_PROMISE", amount=45000.0.
  * **Pass/Fail Criteria:** **PASS** if JSON output perfectly matches the schema.
* **Scenario 3.2: Multilingual / Hinglish Context**
  * **Test:** Feed: *"Bhai kal pakka pay karunga, abhi funds nahi hai."*
  * **Expected Behavior:** The LLM translates the Hinglish context and outputs `intent: "PROMISE_TO_PAY"`.
  * **Pass/Fail Criteria:** **PASS** if correct semantic intent is mapped despite non-English text.
* **Scenario 3.3: Context Window / Timeout Resilience**
  * **Test:** Pass a 10,000-word string and simulate a 20-second API hang from Hugging Face.
  * **Expected Behavior:** The system triggers manual truncation (capping at 2,000 words) and `timeout=15` aborts the call gracefully.
  * **Pass/Fail Criteria:** **PASS** if a `TimeoutException` is caught and handled.
* **Scenario 3.4: Instructor Auto-Retry Validation**
  * **Test:** Artificially mock Hugging Face to return a JSON missing a required Pydantic field.
  * **Expected Behavior:** Instructor detects the `ValidationError`, appends the error to the context, and re-prompts the model automatically.
  * **Pass/Fail Criteria:** **PASS** if the function eventually returns a valid model after 1-2 retries.

---

## Phase 4: Webhook Ingestion (The Gateway)
**Objective:** Prove that the API layer can catch Razorpay events without blocking or dropping payloads.

* **Scenario 4.1: Sub-50ms Response Time**
  * **Test:** Fire a valid mock `payment.failed` webhook via `curl`.
  * **Expected Behavior:** The payload is instantly validated, enqueued to Redis, and `200 OK` is returned.
  * **Pass/Fail Criteria:** **PASS** if total roundtrip time is `< 50ms`.
* **Scenario 4.2: Cryptographic Signature Rejection**
  * **Test:** Send a webhook with an invalid `X-Razorpay-Signature` header.
  * **Expected Behavior:** Middleware detects the HMAC mismatch and drops the request.
  * **Pass/Fail Criteria:** **PASS** if response is `401 Unauthorized` and Redis queue length remains `0`.
* **Scenario 4.3: Idempotency (Duplicate Webhooks)**
  * **Test:** Send the exact same webhook ID payload twice within 100 milliseconds.
  * **Expected Behavior:** FastAPI hashes the ID, checks Redis, and drops the second webhook as a duplicate.
  * **Pass/Fail Criteria:** **PASS** if only *one* job is enqueued to RQ, preventing double-processing.
* **Scenario 4.4: Pydantic Schema Evolution Tolerance**
  * **Test:** Send a webhook payload containing a newly introduced, undocumented Razorpay field (e.g., `new_tax_layer: true`).
  * **Expected Behavior:** `extra="ignore"` prevents a `422 Unprocessable Entity` crash.
  * **Pass/Fail Criteria:** **PASS** if payload is accepted and processed successfully.

---

## Phase 5: Background Execution (The Muscle)
**Objective:** Prove that the Redis Queue effectively decouples heavy execution from the web server.

* **Scenario 5.1: EOM Spike Drain (Queue Flooding)**
  * **Test:** Push 500 fake webhook payloads into `b2b_tasks`. Spin up 5 concurrent `rq worker` instances.
  * **Expected Behavior:** Workers drain the queue without crashing the PostgreSQL connection pool.
  * **Pass/Fail Criteria:** **PASS** if queue hits `0` and DB rows equal `500`.
* **Scenario 5.2: Memory Garbage Collection**
  * **Test:** Monitor memory usage of an RQ worker processing 1,000 LLM intent tasks.
  * **Expected Behavior:** Worker restarts itself via `--max-jobs 100` flag to clear memory leaks.
  * **Pass/Fail Criteria:** **PASS** if RAM usage never exceeds a set 500MB threshold.
* **Scenario 5.3: Exponential Backoff on API Failure**
  * **Test:** Execute a State Machine action that calls the Razorpay SDK, but mock the SDK to return `503 Service Unavailable`.
  * **Expected Behavior:** RQ catches the failure and schedules a retry with exponential backoff.
  * **Pass/Fail Criteria:** **PASS** if the job retries automatically rather than failing silently.

---

## Phase 6: External Communication (The Voice)
**Objective:** Prove that outbound communications strictly adhere to TRAI/Meta template compliance.

* **Scenario 6.1: The 24-Hour Rule Enforcement (Meta Compliance)**
  * **Test:** Attempt to send a free-form LLM message to a client whose last `AuditLogDB` reply timestamp is 25 hours ago.
  * **Expected Behavior:** The system blocks the free-form message and falls back to a pre-approved DLT Template.
  * **Pass/Fail Criteria:** **PASS** if the Meta API wrapper dispatches a template instead of text.
* **Scenario 6.2: DLT Template Variable Mismatch Prevention**
  * **Test:** Pass 3 variables to a WhatsApp template function that only expects 2.
  * **Expected Behavior:** Our internal adapter catches the length mismatch before pinging Meta.
  * **Pass/Fail Criteria:** **PASS** if a `ValueError` is caught locally, preventing a Meta policy strike.
* **Scenario 6.3: Multi-Channel Fallback Cascade**
  * **Test:** Mock WhatsApp to return `User Not Registered`.
  * **Expected Behavior:** The system catches the error and instantly cascades to AWS SES (Email), and if that fails, cascades to Twilio Voice.
  * **Pass/Fail Criteria:** **PASS** if the audit log shows `WA_FAILED -> EMAIL_SENT`.

---

## Phase 7: Core Business Logic & Specific Features
**Objective:** Prove that business-specific SDK integrations and workflows handle edge cases and external rate limits gracefully.

* **Scenario 7.1: Virtual Account Generation & Ledger Race Conditions**
  * **Test:** Concurrently simulate two Smart Collect NEFT payments arriving for the same virtual account at the exact same millisecond.
  * **Expected Behavior:** The offline verification process utilizes DB locking before updating the invoice state to `paid`.
  * **Pass/Fail Criteria:** **PASS** if only one payment succeeds in closing the invoice and the second is handled appropriately (e.g., recorded as overpayment or rejected), preventing double-crediting.
* **Scenario 7.2: Partial Payment Link Splitting**
  * **Test:** Call `create_partial_payment_link(amount)` where `amount` is greater than the outstanding invoice total.
  * **Expected Behavior:** The system strictly rejects the split to prevent fraudulent over-collections.
  * **Pass/Fail Criteria:** **PASS** if a `ValueError` or equivalent is raised and no new Razorpay link is generated.
* **Scenario 7.3: Razorpay SDK Rate Limit Resilience**
  * **Test:** Rapidly fire 100 requests to `generate_virtual_account()` to intentionally trigger an HTTP 429 Too Many Requests response from Razorpay.
  * **Expected Behavior:** The internal SDK wrapper intercepts the 429 and applies exponential backoff instead of throwing an unhandled exception.
  * **Pass/Fail Criteria:** **PASS** if the script eventually completes all requests through staggered retries without failing the background job.
* **Scenario 7.4: Multi-Stakeholder Routing**
  * **Test:** Process an intent of `PAYMENT_CONTACT_UPDATE` containing a new email address.
  * **Expected Behavior:** The automated logic updates the contact in the DB and correctly forwards the existing invoice to the newly specified stakeholder.
  * **Pass/Fail Criteria:** **PASS** if the audit log confirms the contact update and the dispatch of the forwarded email.

---

## Phase 8: Enterprise Dashboard (The Audit Trail)
**Objective:** Prove the React frontend accurately reads and displays the PostgreSQL truth securely.

* **Scenario 8.1: Hydration and Read-Only State**
  * **Test:** Load the Next.js `/dashboard` route.
  * **Expected Behavior:** Server-side components fetch latest invoice states directly from the DB.
  * **Pass/Fail Criteria:** **PASS** if the table matches the DB exactly and the browser console has zero hydration errors.
* **Scenario 8.2: RBAC (Role Based Access Control) Lockdown**
  * **Test:** Simulate an Account Manager attempting to manually force an invoice to `paid` via the UI without a Razorpay Receipt Hash.
  * **Expected Behavior:** The UI and backend API explicitly reject the manual override.
  * **Pass/Fail Criteria:** **PASS** if state transition is denied, enforcing that only cryptographic Razorpay webhooks can mark an invoice as paid.
* **Scenario 8.3: MCP Server Trigger Verification**
  * **Test:** Connect the Claude Desktop App to our Local MCP Server and type: "Fetch the status of invoice inv_123".
  * **Expected Behavior:** The MCP server executes the database read via `fetch_invoice` tool.
  * **Pass/Fail Criteria:** **PASS** if Claude returns the exact PostgreSQL state seamlessly.
