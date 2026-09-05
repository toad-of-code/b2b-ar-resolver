# Mock & Boilerplate Data Registry

This document tracks all the temporary mock data, boilerplate code, and simulated behaviors currently active in the project. These are placeholders that will eventually be replaced by live integrations (Phase 4) or production databases.

## 1. Side Effect Callbacks ✅ REPLACED
**Location:** `backend/state_machine/callbacks.py`
* **What it was:** The functions `on_enter_net_30_warning`, `on_enter_net_45_escalation`, etc. had Razorpay API, Slack Webhooks, and KFS generation mocked via `logger.info()`.
* **What was done:**
  * `on_enter_net_45_escalation` now calls `BillingEngineService.generate_kfs_payload()` to produce a real Key Facts Statement with MSMED-compliant penal interest calculations.
  * `on_enter_legal_dispute` now sends a real Slack webhook alert to Account Managers via `_send_slack_alert()`, using the `SLACK_WEBHOOK_URL` environment variable. Gracefully degrades to logging if the URL is not configured.
  * WhatsApp DLT templates and dynamic replies continue to be actively routed through `WhatsAppService` (Meta API) and `FallbackAdapter` (AWS SES), as implemented in Phase 6.

## 2. The "Time Travel" Invoices (Test Data) — PRESERVED
**Location:** `tests/test_phase2_state_machine.py`
* **What it is:** The `fresh_invoice` fixture and individual test instances.
* **Current Mock Behavior:** We pass dummy IDs (`inv_test`, `inv_crash`), arbitrary principal amounts (`₹50000.0`, `₹100000.0`), and we artificially manipulate the `due_date` using `date.today() - timedelta(days=90)` to trick the state machine into thinking an invoice is exactly 30, 44, or 90 days late.
* **Status:** Preserved as legitimate test fixtures. Real invoice data in production is hydrated directly from PostgreSQL, seeded by incoming Razorpay webhooks.

## 3. The LLM Failure Fallback (Zero Trust Mock) ✅ REPLACED
**Location:** `backend/services/intent_parser.py`
* **What it was:** The `except Exception as e:` block returned a safe `UNKNOWN` intent but used `print()` with no alerting pipeline.
* **What was done:**
  * Replaced `print()` with `logger.error()` for proper structured logging.
  * Added a Slack webhook alert (via `SLACK_WEBHOOK_URL`) that fires when the LLM fails, notifying the DevOps team of NLP engine degradation.
  * The `UNKNOWN` fallback **remains** — it is intentional Zero Trust design that forces the downstream state machine to safely default to a Hard Lock.

## 4. Hugging Face Free-Tier Token — PRESERVED
**Location:** `backend/services/intent_parser.py` -> `HF_TOKEN`
* **What it is:** The API key loaded via `os.getenv("HUGGINGFACE_API_KEY")`.
* **Current Behavior:** Utilizes a free-tier Hugging Face Serverless endpoint with dynamic provider selection (featherless-ai, together, etc.) to avoid `model_not_supported` errors.
* **Status:** Preserved. Upgrading to a Dedicated Inference Endpoint or Azure OpenAI requires infrastructure provisioning outside the scope of code changes.

## 5. Single Primary Intent Limitation — PRESERVED (Future Feature)
**Location:** `backend/models/schemas.py` -> `B2BUserIntent`
* **What it is:** The `intent_type` field is defined as a single `IntentType` enum value.
* **Current Behavior:** The LLM classifies only the primary intent of a message, ignoring secondary intents in complex multi-part emails.
* **Status:** Preserved. Upgrading to `intent_types: List[IntentType]` is tracked in `docs/future_changes.md` and requires redesigning the state machine, worker logic, and LLM prompts.

## 6. Razorpay Invoice Due Date ✅ REPLACED
**Location:** `backend/workers/tasks.py` -> `process_razorpay_event()`
* **What it was:** Hardcoded fallback `due_date=datetime.utcnow()` when creating a new invoice from a webhook.
* **What was done:**
  * Added `_fetch_razorpay_due_date(invoice_id)` helper that calls the Razorpay Invoice API (`client.invoice.fetch(invoice_id)`) using the official SDK.
  * Extracts the real `expire_by` or `due_date` Unix timestamp from the API response and converts it to a UTC datetime.
  * Gracefully falls back to `datetime.now(timezone.utc)` if the API call fails (preserving robustness during webhook processing).

## 7. WhatsApp Invoice Context Resolution ✅ REPLACED
**Location:** `backend/workers/tasks.py` -> `process_whatsapp_message()`
* **What it was:** Artificially passing `invoice_id` in a dummy `context` payload structure, with no real phone-based lookup.
* **What was done:**
  * Added `_resolve_invoice_from_phone(phone_number, session)` helper that queries `InvoiceDB` for active (non-paid) invoices matching the sender's phone via the new `customer_phone` column.
  * Resolution cascade: first tries explicit `context.id` (reply metadata), then extracts sender phone from `contacts[0].wa_id` or `msg.from`, then performs the DB lookup.
  * Added `customer_phone` column (`nullable=True`) to `InvoiceDB` model to support phone→invoice mapping.

## 8. Meta API and Fallback Isolation ✅ PARTIALLY REPLACED
**Location:** `tests/test_phase6_scenarios.py`, `tests/test_phase6_whitebox.py`, `backend/services/whatsapp_adapter.py`, `backend/services/fallback_adapter.py`
* **What was done (production code):**
  * `FallbackAdapter.send_email()` now uses `boto3.client('ses').send_email()` with lazy initialization. Gracefully falls back to logging if `AWS_REGION` or `AWS_SES_SENDER_EMAIL` are not configured.
  * `FallbackAdapter.send_voice_call()` now uses `twilio.rest.Client.calls.create()` with lazy initialization. Gracefully falls back to logging if Twilio credentials are not configured.
  * `template_expected_params` in `whatsapp_adapter.py` moved from a hardcoded dict inside `send_template()` to a class-level `DEFAULT_TEMPLATE_PARAMS` attribute, overridable via `META_TEMPLATE_CONFIG` environment variable (JSON string).
  * `_cascade_to_fallback()` now attempts a DB lookup for customer email before falling back to a default address.
* **What was preserved (test code):** The `unittest.mock.patch` of `heyoo.WhatsApp` methods in Phase 6 tests remains — these are legitimate test isolation mocks that prevent real API calls during testing.

## 9. Razorpay SDK Client Mock (Phase 7) — PRESERVED (Test Isolation)
**Location:** `tests/test_phase7_scenarios.py`, `tests/test_phase7_whitebox.py`
* **What it is:** A `MagicMock()` injected as `razorpay_client` into `SmartCollectService` and `InvoiceSplitterService` to avoid calling the live Razorpay API during tests.
* **Status:** Preserved. These are legitimate unit test mocks. In production, the services use the real `razorpay.Client` authenticated via `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET` from the `.env` file. No mocks are needed at runtime.

## 10. Billing Engine Hardcoded RBI Rate (Phase 7) — PRESERVED (Config-Driven)
**Location:** `backend/services/billing_engine.py`, `tests/test_phase7_whitebox.py`
* **What it is:** The `repo_rate` parameter defaulting to `settings.RBI_REPO_RATE` (currently `6.5`).
* **Status:** The rate is already environment-driven via the `RBI_REPO_RATE` config field in `Settings`. It can be overridden by setting the environment variable without code changes. Dynamic fetching from the RBI's official rate announcements or a financial data API remains a future enhancement — no standard API exists for this today.

## 11. MCP Client Session Mock (Phase 7) — PRESERVED (Test Isolation)
**Location:** `tests/test_phase7_whitebox.py`
* **What it is:** An `AsyncMock()` injected directly as `client._session` on `RazorpayMCPClient` to avoid establishing a real SSE connection to `https://mcp.razorpay.com/mcp`.
* **Status:** Preserved. In production, `RazorpayMCPClient` establishes a real SSE connection to Razorpay's MCP endpoint using `mcp.client.sse.sse_client`. The mock session is only needed for offline testing.

## 12. MCP Server In-Memory Database Fixtures (Phase 7) — PRESERVED (Test Isolation)
**Location:** `tests/test_phase7_whitebox.py`
* **What it is:** A `sqlite:///:memory:` SQLAlchemy engine with `_get_dependencies` patched to return a `sessionmaker` bound to the in-memory database, completely bypassing PostgreSQL and the `.env`-driven `SessionLocal`.
* **Status:** Preserved. In production, the MCP server tools read from the live PostgreSQL database via the real `SessionLocal`. The in-memory SQLite is only used for test isolation. The `escalate_invoice` tests verify real compliance enforcement using the actual `transitions` library — these are not mocks but real state machine validation.
