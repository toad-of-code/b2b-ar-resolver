# Mock & Boilerplate Data Registry

This document tracks all the temporary mock data, boilerplate code, and simulated behaviors currently active in the project. These are placeholders that will eventually be replaced by live integrations (Phase 4) or production databases.

## 1. Side Effect Callbacks (Partially Replaced in Phase 6)
**Location:** `backend/state_machine/callbacks.py`
* **What it is:** The functions `on_enter_net_30_warning`, `on_enter_net_45_escalation`, etc.
* **Current Mock Behavior:** Razorpay API, Slack Webhooks, and KFS generation are still mocked via `logger.info()`.
* **Actual Data Integration (Phase 6):** WhatsApp DLT templates and dynamic replies are now actively routed through the `WhatsAppService` (Meta API) and `FallbackAdapter` (AWS SES), replacing the console print mocks for communication.

## 2. The "Time Travel" Invoices (Test Data)
**Location:** `tests/test_phase2_state_machine.py`
* **What it is:** The `fresh_invoice` fixture and individual test instances.
* **Current Mock Behavior:** We pass dummy IDs (`inv_test`, `inv_crash`), arbitrary principal amounts (`₹50000.0`, `₹100000.0`), and we artificially manipulate the `due_date` using `date.today() - timedelta(days=90)` to trick the state machine into thinking an invoice is exactly 30, 44, or 90 days late.
* **Future Replacement:** Real invoice data will be hydrated directly from PostgreSQL, seeded by incoming Razorpay webhooks.

## 3. The LLM Failure Fallback (Zero Trust Mock)
**Location:** `backend/services/intent_parser.py`
* **What it is:** The `except Exception as e:` block returning `B2BUserIntent(intent_type=IntentType.UNKNOWN, ...)`.
* **Current Mock Behavior:** If the HuggingFace API is down, rate-limits us, or the model refuses to output strict JSON, we swallow the error and return a safe mock `UNKNOWN` intent rather than crashing the worker. This forces the downstream state machine to safely default to a Hard Lock.
* **Future Replacement:** In a production environment, this fallback will remain, but the exception will also trigger a critical alerting pipeline (e.g., Sentry, PagerDuty, or Slack) to inform the DevOps team that the primary NLP engine is degrading.

## 4. Hugging Face Free-Tier Token
**Location:** `backend/services/intent_parser.py` -> `HF_TOKEN`
* **What it is:** The API key loaded via `os.getenv("HUGGINGFACE_API_KEY")`.
* **Current Mock Behavior:** During local development, this utilizes a free-tier Hugging Face Serverless endpoint which is prone to cold starts and strict rate limits. 
* **Future Replacement:** Production deployment will switch the InferenceClient to point towards a Dedicated Hugging Face Inference Endpoint or Azure OpenAI with guaranteed SLAs, zero cold starts, and securely managed secrets.

## 5. Single Primary Intent Limitation
**Location:** `backend/models/schemas.py` -> `B2BUserIntent`
* **What it is:** The `intent_type` field is defined as a single `IntentType` enum value.
* **Current Mock Behavior:** We artificially force the LLM to choose only the *primary* intent of a message, ignoring secondary intents if a client sends a complex multi-part email (e.g., both a dispute and a partial payment offer).
* **Future Replacement:** The schema will be upgraded to `intent_types: List[IntentType]` to support multi-intent classification, paired with a more complex state machine capable of resolving competing intent priorities.

## 6. Razorpay Invoice Due Date (Phase 5)
**Location:** `backend/workers/tasks.py` -> `process_razorpay_event()`
* **What it is:** The hardcoded fallback `due_date=datetime.utcnow()`.
* **Current Mock Behavior:** When processing a `payment.failed` webhook for an unknown invoice, we mock its original `due_date` to be exactly today to easily test time-based transitions like the 30-day or 45-day escalations.
* **Future Replacement:** In a live production deployment, the background worker would query the Razorpay Invoices API (`GET /invoices/{invoice_id}`) using the SDK to fetch the actual historical due date before creating the DB record.

## 7. WhatsApp Invoice Context Resolution (Phase 5)
**Location:** `backend/workers/tasks.py` -> `process_whatsapp_message()`
* **What it is:** Fetching the ID via `msg.get("context", {}).get("id")`.
* **Current Mock Behavior:** Because raw WhatsApp text replies do not inherently contain the Razorpay `invoice_id`, we artificially pass it in a dummy `context` payload structure during unit testing to route the message to the correct state machine.
* **Future Replacement:** The production implementation will map incoming phone numbers to active customer IDs, and perform a database lookup (`SELECT * FROM invoices WHERE customer_id = X AND state != 'paid'`) to automatically resolve which invoice the client is talking about.

## 8. Meta API and Fallback Isolation (Phase 6)
**Location:** `tests/test_phase6_scenarios.py`, `tests/test_phase6_whitebox.py`, `backend/services/whatsapp_adapter.py`
* **What it is:** The `unittest.mock.patch` of `heyoo.WhatsApp` methods, hardcoded DLT template expectations, and `FallbackAdapter` mocked logging.
* **Current Mock Behavior:** Instead of sending actual API requests to Meta or AWS SES, the tests intercept `whatsapp-python` calls to return successful `{"messages": [{"id": "wamid.FAKE_ID"}]}` responses. Furthermore, `template_expected_params` in `whatsapp_adapter.py` currently hardcodes variable expectations for 4 templates (e.g. `payment_reminder_v1: 1`) to validate Scenario 6.2 locally, and `FallbackAdapter` uses `logger.info()` instead of hitting AWS SES.
* **Future Replacement:** The hardcoded template dictionary should be replaced by a dynamic sync with the Meta Business API (fetching approved templates automatically). The `FallbackAdapter` will integrate the `boto3` SDK to send real AWS SES emails.

