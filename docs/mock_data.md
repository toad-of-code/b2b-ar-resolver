# Mock & Boilerplate Data Registry

This document tracks all the temporary mock data, boilerplate code, and simulated behaviors currently active in the project. These are placeholders that will eventually be replaced by live integrations (Phase 4) or production databases.

## 1. Side Effect Callbacks (The Boilerplate)
**Location:** `backend/state_machine/callbacks.py`
* **What it is:** The functions `on_enter_net_30_warning`, `on_enter_net_45_escalation`, etc.
* **Current Mock Behavior:** Instead of sending real WhatsApp DLT templates via the Meta API, generating KFS PDFs, hitting the Razorpay API, or pinging Slack, they simply print a `logger.info()` statement to the console.
* **Future Replacement:** To be replaced in Phase 4 with actual Razorpay SDK calls, SMTP/SendGrid email triggers, and Slack Webhooks.

## 2. RBI Bank Rate (The Mock Value)
**Location:** `backend/state_machine/invoice_machine.py` -> `calculate_msmed_interest()`
* **What it is:** The `rbi_repo_rate=6.5` default parameter.
* **Current Mock Behavior:** A hardcoded `6.5` representing a realistic recent Reserve Bank of India repo rate, used to test the 3x compound interest formula.
* **Future Replacement:** To be replaced by a live macro-economic API fetch or a database-driven config table that the finance team updates periodically.

## 3. The "Time Travel" Invoices (Test Data)
**Location:** `tests/test_phase2_state_machine.py`
* **What it is:** The `fresh_invoice` fixture and individual test instances.
* **Current Mock Behavior:** We pass dummy IDs (`inv_test`, `inv_crash`), arbitrary principal amounts (`₹50000.0`, `₹100000.0`), and we artificially manipulate the `due_date` using `date.today() - timedelta(days=90)` to trick the state machine into thinking an invoice is exactly 30, 44, or 90 days late.
* **Future Replacement:** Real invoice data will be hydrated directly from PostgreSQL, seeded by incoming Razorpay webhooks.

## 4. Simulated Database Rollbacks
**Location:** `tests/test_phase2_state_machine.py` -> `test_scenario_2_2_callback_crash_aborts_transition`
* **What it is:** The `invoice.state = original_state` assignment inside the `except ValueError:` block.
* **Current Mock Behavior:** Because Phase 2 tests the state machine entirely in-memory without a database, we artificially simulate a PostgreSQL `session.rollback()` by catching the crashed callback and manually reverting the Python object's state attribute.
* **Future Replacement:** Phase 5 will test the actual SQLAlchemy transaction rolling back the row in a real PostgreSQL database.

## 5. In-Memory SQLite (Phase 1 Testing)
**Location:** `tests/test_database.py` (and test fixtures)
* **What it is:** `create_engine('sqlite:///:memory:')`
* **Current Mock Behavior:** We use a volatile in-memory SQLite database to run lightning-fast unit tests.
* **Future Replacement:** Production (and concurrency testing like Scenario 1.1) strictly mandates PostgreSQL via Docker, because SQLite ignores `SELECT ... FOR UPDATE` row locks.

## 6. The `B2BInvoice` Plain Python Object (POPO)
**Location:** `backend/state_machine/invoice_machine.py`
* **What it is:** `class B2BInvoice(object):`
* **Current Mock Behavior:** In Phase 2, we used a standalone, plain Python class to represent the invoice to test the state machine in memory isolation. 
* **Replacement Status:** **REPLACED (Phase 5).** The state machine now wraps the live `InvoiceDB` data fetched from PostgreSQL via `tasks.py`, bridging the gap between DB and memory.

## 7. The LLM Failure Fallback (Zero Trust Mock)
**Location:** `backend/services/intent_parser.py`
* **What it is:** The `except Exception as e:` block returning `B2BUserIntent(intent_type=IntentType.UNKNOWN, ...)`.
* **Current Mock Behavior:** If the HuggingFace API is down, rate-limits us, or the model refuses to output strict JSON, we swallow the error and return a safe mock `UNKNOWN` intent rather than crashing the worker. This forces the downstream state machine to safely default to a Hard Lock.
* **Future Replacement:** In a production environment, this fallback will remain, but the exception will also trigger a critical alerting pipeline (e.g., Sentry, PagerDuty, or Slack) to inform the DevOps team that the primary NLP engine is degrading.

## 8. Hugging Face Free-Tier Token
**Location:** `backend/services/intent_parser.py` -> `HF_TOKEN`
* **What it is:** The API key loaded via `os.getenv("HUGGINGFACE_API_KEY")`.
* **Current Mock Behavior:** During local development, this utilizes a free-tier Hugging Face Serverless endpoint which is prone to cold starts and strict rate limits. 
* **Future Replacement:** Production deployment will switch the InferenceClient to point towards a Dedicated Hugging Face Inference Endpoint or Azure OpenAI with guaranteed SLAs, zero cold starts, and securely managed secrets.

## 9. Single Primary Intent Limitation
**Location:** `backend/models/schemas.py` -> `B2BUserIntent`
* **What it is:** The `intent_type` field is defined as a single `IntentType` enum value.
* **Current Mock Behavior:** We artificially force the LLM to choose only the *primary* intent of a message, ignoring secondary intents if a client sends a complex multi-part email (e.g., both a dispute and a partial payment offer).
* **Future Replacement:** The schema will be upgraded to `intent_types: List[IntentType]` to support multi-intent classification, paired with a more complex state machine capable of resolving competing intent priorities.

## 10. The Webhook HMAC Secret (Phase 4)
**Location:** `backend/api/dependencies.py`
* **What it is:** The fallback string `"dummy_webhook_secret"`.
* **Current Mock Behavior:** It allows developers to test the webhook signature validation by manually hashing payloads against this dummy string instead of managing real cryptographic keys locally.
* **Future Replacement:** Production environments will strictly enforce the presence of a real `RAZORPAY_WEBHOOK_SECRET` environment variable injected from a secure vault (e.g., AWS Secrets Manager or HashiCorp).

## 11. Dummy Background Task References (Phase 4)
**Location:** `backend/api/routes/webhooks.py`
* **What it is:** The hardcoded string references to `'backend.workers.tasks.process_razorpay_event'` and `'backend.workers.tasks.process_whatsapp_message'`.
* **Current Mock Behavior:** The FastAPI gateway previously enqueued jobs targeting these missing functions.
* **Replacement Status:** **REPLACED (Phase 5).** The `tasks.py` module is now fully implemented and actively consumes and executes these enqueued events.

## 12. Razorpay Invoice Due Date (Phase 5)
**Location:** `backend/workers/tasks.py` -> `process_razorpay_event()`
* **What it is:** The hardcoded fallback `due_date=datetime.utcnow()`.
* **Current Mock Behavior:** When processing a `payment.failed` webhook for an unknown invoice, we mock its original `due_date` to be exactly today to easily test time-based transitions like the 30-day or 45-day escalations.
* **Future Replacement:** In a live production deployment, the background worker would query the Razorpay Invoices API (`GET /invoices/{invoice_id}`) using the SDK to fetch the actual historical due date before creating the DB record.

## 13. WhatsApp Invoice Context Resolution (Phase 5)
**Location:** `backend/workers/tasks.py` -> `process_whatsapp_message()`
* **What it is:** Fetching the ID via `msg.get("context", {}).get("id")`.
* **Current Mock Behavior:** Because raw WhatsApp text replies do not inherently contain the Razorpay `invoice_id`, we artificially pass it in a dummy `context` payload structure during unit testing to route the message to the correct state machine.
* **Future Replacement:** The production implementation will map incoming phone numbers to active customer IDs, and perform a database lookup (`SELECT * FROM invoices WHERE customer_id = X AND state != 'paid'`) to automatically resolve which invoice the client is talking about.
