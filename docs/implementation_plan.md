# Exhaustive Phase-by-Phase Technical Implementation Plan

This document outlines the strict execution roadmap for the Razorpay B2B Accounts Receivable Agent. It is engineered to adhere to the Single Responsibility Principle (SRP), ensuring each phase can be tested in complete isolation.

Every phase actively mitigates the known failure modes identified in our Open-Source Stack review (`info_abt_open_sourced_code.md`) and maps exactly to the strict folder structure defined in `conventions.md`.

---

## Phase 1: The Persistence Layer (Foundation)
**Responsibility:** Guarantee atomic, isolated, and durable storage of the State Machine so that no invoice state is ever lost during a server crash.
**Tech Stack:** `SQLAlchemy` (Python), PostgreSQL (or SQLite for local dev), `alembic`.
**Cross-Ref:** `architecture.md` (Storage Layer), `design_principles.md` (Fail-Safe Defaults).

* **Target Files to Create/Modify:**
  * `backend/core/database.py`: Contains engine, session factory, and connection pool config.
  * `backend/models/base.py`: SQLAlchemy Declarative Base.
  * `backend/models/invoice.py`: Defines the `InvoiceDB` schema and constraints.
  * `backend/models/audit.py`: Defines the `AuditLogDB` append-only schema.
* **Elaborated Tasks:**
  1. Initialize the PostgreSQL connection string dynamically via `python-dotenv` (No hardcoded secrets).
  2. Implement the Repository Pattern. Create an `InvoiceRepository` class to encapsulate all DB queries, completely abstracting SQLAlchemy from the API layer.
  3. Implement `get_invoice_with_lock(invoice_id)` using `SELECT ... FOR UPDATE` to secure the row for the state machine.
* **Failure Mitigations:**
  * *Deadlocks / Concurrency Overwrites:* Pessimistic row-level locking ensures that if two webhooks fire simultaneously for the same invoice, they are processed sequentially.
  * *Connection Pool Exhaustion:* Enforce strict `finally: session.close()` blocks inside the Repository class.

---

## Phase 2: The Brawn (Compliance State Machine)
**Responsibility:** Mathematically enforce RBI/TRAI compliance rules. This module must not know about databases or webhooks; it purely calculates legal transitions in memory.
**Tech Stack:** `transitions` (Python).
**Cross-Ref:** `design_patterns.md` (State Pattern), `laws.md` (MSMED 45-day limits).

* **Target Files to Create/Modify:**
  * `backend/state_machine/invoice_machine.py`: The core transition logic.
  * `backend/state_machine/callbacks.py`: Functions to execute AFTER a successful state change.
* **Elaborated Tasks:**
  1. Define the `B2BInvoice` python object that will be wrapped by `transitions.Machine`.
  2. Map out exactly 5 states: `new`, `net_30_warning`, `net_45_escalation`, `promise_to_pay_hold`, `legal_dispute`.
  3. Define strict trigger functions. Example: `machine.add_transition(trigger='escalate_45', source='net_30_warning', dest='net_45_escalation', conditions=['is_45_days_overdue'])`.
  4. Implement the MSMED 3x Bank Rate compound interest calculator as a standalone helper function.
* **Failure Mitigations:**
  * *MachineError (Zero-Hallucination):* Wrap triggers in `try/except MachineError`. If the LLM requests an illegal state jump, trap the error and alert human management without crashing the process.
  * *Database Sync Isolation:* Do NOT write to the database inside the state machine callbacks. Let the state machine return `True`, and let the calling worker execute the SQL commit.

---

## Phase 3: The Brain (Semantic Intent Handler)
**Responsibility:** Translate unstructured, messy human B2B emails/WhatsApp replies into perfectly structured JSON without making any actual financial decisions.
**Tech Stack:** `instructor`, `pydantic`, `huggingface_hub` (OpenAI compatible).
**Cross-Ref:** `features_v2.md` (Feature 9: AR Disconnect Resolver).

* **Target Files to Create/Modify:**
  * `backend/models/schemas.py`: Pydantic definitions for intents.
  * `backend/services/intent_parser.py`: The Instructor + HuggingFace wrapper.
* **Elaborated Tasks:**
  1. Define `B2BUserIntent` via Pydantic: `intent_type` (Enum), `extracted_amount` (float), `promise_date` (string).
  2. Instantiate the `HuggingFaceEndpoint` and wrap it via `instructor.from_openai()`.
  3. Write a pre-processing text truncator to slice text to the first 1000 words.
  4. Implement `parse_client_intent(raw_text, invoice_context)` which returns the Pydantic model.
* **Failure Mitigations:**
  * *Validation Error Re-Prompting:* If the model hallucinates a field, Instructor automatically intercepts the `ValidationError` and reprompts the model internally.
  * *Latency Timeout:* Inject an explicit `timeout=15` seconds parameter into the HF API client to prevent endless hanging.

---

## Phase 4: Webhook Ingestion (The Gateway)
**Responsibility:** Catch external events (Razorpay payments, Meta messages), validate their cryptographic signatures, and dump them into a background queue in `< 50ms`.
**Tech Stack:** `fastapi`, `uvicorn`.
**Cross-Ref:** `architecture.md` (Zero-Timeout Webhook Handling).

* **Target Files to Create/Modify:**
  * `backend/main.py`: FastAPI app initialization.
  * `backend/api/dependencies.py`: Cryptographic signature verifier.
  * `backend/api/routes/webhooks.py`: The actual POST endpoints.
* **Elaborated Tasks:**
  1. Create `/webhook/razorpay` and `/webhook/whatsapp`.
  2. Implement HMAC-SHA256 signature verification in `dependencies.py` to reject spoofed payloads.
  3. Validate incoming payloads using Base Pydantic models (configured with `extra="ignore"` to tolerate new Razorpay fields).
  4. Instantiate the Redis connection, call `queue.enqueue()`, and immediately `return {"status": "ok"}`.
* **Failure Mitigations:**
  * *Blocking the Event Loop:* Enforce a strict rule: No `await db.execute()` or API calls allowed in this file. It is a pure ingestion pipeline.
  * *Idempotency Caching:* Check Redis for the `webhook_id` before enqueuing to drop duplicate network retries instantly.

---

## Phase 5: Background Execution (The Muscle)
**Responsibility:** Act as the orchestrator. Pull webhooks from the queue, fetch DB state, invoke the Brain to parse text, trigger the Brawn, and save the result.
**Tech Stack:** `rq` (Redis Queue), `redis`.
**Cross-Ref:** `open_source_stack.md`.

* **Target Files to Create/Modify:**
  * `backend/core/queue.py`: RQ setup.
  * `backend/workers/tasks.py`: Background job definitions.
* **Elaborated Tasks:**
  1. Write `process_razorpay_event(webhook_payload)`.
  2. Write `process_whatsapp_message(webhook_payload)`.
  3. Wire the logic: Fetch `InvoiceDB` with lock $\rightarrow$ Pass text to `intent_parser.py` $\rightarrow$ Pass Intent to `invoice_machine.py` $\rightarrow$ Commit new state to DB.
* **Failure Mitigations:**
  * *Job Timeout Defaults:* Explicitly set `@job(timeout=600)` to allow the LLM time to process.
  * *Memory Leaks:* Configure the external `rq worker` process to use the `--max-jobs 100` flag to automatically recycle memory footprint.

---

## Phase 6: External Communication (The Voice)
**Responsibility:** Handle all outbound communication to clients via WhatsApp (and Twilio/SES fallback).
**Tech Stack:** `whatsapp-python`.
**Cross-Ref:** `features_v2.md` (Feature 4: Omnichannel Voice Recovery).

* **Target Files to Create/Modify:**
  * `backend/services/whatsapp_adapter.py`: Meta API wrapper.
  * `backend/services/fallback_adapter.py`: AWS SES email wrapper.
* **Elaborated Tasks:**
  1. Write the `WhatsAppService.send_template()` method, pre-mapping internal states to Meta-approved DLT templates.
  2. Write `WhatsAppService.send_dynamic_reply()` for use ONLY when the 24-hour session window is open.
* **Failure Mitigations:**
  * *24-Hour Session Violation:* Intercept every dynamic send request; query `AuditLogDB` for the last client reply timestamp. Block text and swap to Template if `delta > 24h`.
  * *Unregistered Numbers:* Wrap Meta API calls in `try/except`. Catch Meta's `User Not Found` exception and cascade immediately to the `FallbackAdapter` (Email/Voice).

---

## Phase 7: Core Business Logic & Specific Features
**Responsibility:** Assemble the specific business features defined in `features_v2.md` that sit on top of the generic architecture, such as the Smart Collect Engine and Dynamic Invoice Splitter.
**Tech Stack:** Razorpay SDK, Python.
**Cross-Ref:** `features_v2.md`.

* **Target Files to Create/Modify:**
  * `backend/services/smart_collect.py`: Handles B2B wire transfer reconciliation (Feature 6).
  * `backend/services/invoice_splitter.py`: Voids old invoices and creates partial payment links (Feature 7).
  * `backend/services/billing_engine.py`: Calculates Penal Charges and generates the KFS (Feature 8).
  * `backend/services/mcp_server.py`: Wraps the state machine for enterprise workspaces (Feature 3 & 10).
* **Elaborated Tasks:**
  1. Write `generate_virtual_account()` using Razorpay SDK.
  2. Map the "Multi-Stakeholder Routing" intent (`PAYMENT_CONTACT_UPDATE`) to an automated email forward logic.
  3. Implement the `create_partial_payment_link(amount)` function.
* **Failure Mitigations:**
  * *SDK Rate Limits:* Wrap Razorpay SDK calls in exponential backoff retry logic. 
  * *Ledger Race Conditions:* Ensure Smart Collect offline verification locks the invoice row before marking it as paid.

---

## Phase 8: Enterprise Dashboard (The Audit Trail)
**Responsibility:** Visualize the PostgreSQL database for human Account Managers so they can manually intervene when the State Machine enters a `Hard_Lock`.
**Tech Stack:** Next.js, `shadcn/ui`, `TailwindCSS`.
**Cross-Ref:** `prob_stat_v2.md` (Enterprise Trust).

* **Target Files to Create/Modify:**
  * `frontend/app/page.tsx`: The main React Server Component.
  * `frontend/components/invoice_table.tsx`: The shadcn data table.
* **Elaborated Tasks:**
  1. Initialize Next.js. Install `shadcn/ui` table and badge components.
  2. Create a read-only FastAPI route `/api/v1/invoices` that serves standard JSON.
  3. Fetch the data Server-Side in Next.js and render the immutable audit logs.
* **Failure Mitigations:**
  * *Hydration Errors:* Force `'use client'` strictly at the component level, avoiding mixed server/client fetching logic.
  * *RBAC Vulnerability:* Ensure the frontend API endpoints are read-only. Do not create an endpoint that allows a frontend button to arbitrarily change an invoice to `paid` without a Razorpay webhook hash.
