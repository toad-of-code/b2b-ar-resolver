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
* **Current Mock Behavior:** In Phase 2, we are using a standalone, plain Python class to represent the invoice so we can test the `transitions` state machine in pure memory isolation. 
* **Future Replacement:** In Phase 5 (The End-to-End Worker Engine), we will merge this logic with Phase 1, meaning the state machine will directly wrap the actual SQLAlchemy `InvoiceDB` database model rather than this isolated mock object.
