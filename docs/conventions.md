# Coding Conventions & Guidelines

This document outlines the strict coding standards, directory structures, and error-handling patterns for the Razorpay B2B Accounts Receivable Agent. Adherence to these conventions ensures that the codebase remains maintainable, scalable, and compliant with our enterprise RegTech architecture.

---

## 1. Folder Structure

We strictly enforce Separation of Concerns by physically separating the API layer, the worker layer, and the business logic.

```text
/RAZORPAY_HACKATHON
├── /backend
│   ├── /api              # FastAPI routers (Ingestion Layer)
│   ├── /core             # Configurations, Redis setup, DB connection pools
│   ├── /models           # SQLAlchemy ORM models & Pydantic schemas
│   ├── /services         # The "Brain" (LLM) and adapters (WhatsApp, Razorpay)
│   ├── /state_machine    # The "Brawn" (transitions logic and legal rules)
│   ├── /workers          # RQ task definitions (The Muscle)
│   └── main.py           # FastAPI application entry point
├── /frontend
│   ├── /app              # Next.js App Router (Dashboard)
│   ├── /components/ui    # shadcn/ui React components
│   └── /lib              # Utility functions and API clients
├── /docs                 # Architecture, Planning, and Laws
└── .env                  # Environment variables (NEVER COMMIT THIS)
```

---

## 2. Naming Conventions

### Python (Backend)
* **Variables & Functions:** `snake_case` (e.g., `process_invoice`, `is_overdue`).
* **Classes:** `PascalCase` (e.g., `B2BInvoice`, `IntentParser`).
* **Constants:** `UPPER_SNAKE_CASE` (e.g., `MAX_RETRY_ATTEMPTS`, `TRAI_TEMPLATE_ID`).
* **Database Tables (SQLAlchemy):** Plural `snake_case` (e.g., `__tablename__ = 'invoices'`).
* **Pydantic Models:** Suffix with `Schema` or `Intent` to differentiate from DB models (e.g., `InvoiceSchema`, `B2BUserIntent`).

### TypeScript / React (Frontend)
* **Components:** `PascalCase` (e.g., `InvoiceDataTable.tsx`).
* **Hooks/Functions:** `camelCase` (e.g., `useInvoices`, `formatCurrency`).
* **Interfaces/Types:** `PascalCase` (e.g., `InvoiceRecord`).

---

## 3. Libraries to Use

You must use the pre-approved libraries defined in `docs/open_source_stack.md`. Do not introduce overlapping tools without updating the stack documentation.

* **API & Ingestion:** `fastapi`, `uvicorn`, `pydantic`.
* **State Machine (Compliance):** `transitions`.
* **LLM Parsing:** `instructor`, `huggingface_hub`.
* **Database:** `sqlalchemy`, `alembic`, `psycopg2-binary`.
* **Background Tasks:** `rq`, `redis`.
* **External APIs:** `whatsapp-python`, Razorpay Python SDK, `boto3` (SES).
* **Frontend:** `next`, `react`, `tailwindcss`, `shadcn-ui`.

---

## 4. Error Handling Patterns

We operate on a **Zero Trust / Fail-Fast** principle. The system must crash gracefully and alert a human rather than attempting an illegal compliance action.

1. **API Layer (FastAPI):**
   * Never leak raw tracebacks to the client (Razorpay Webhooks).
   * Catch known errors and raise `fastapi.HTTPException` for client-side faults.
   * *Rule:* For Webhooks, always return `200 OK` instantly to acknowledge receipt, even if the payload fails processing later in the queue.
2. **State Machine (transitions):**
   * Explicitly catch `transitions.core.MachineError`.
   * *Pattern:* If a legal transition fails, rollback the database (`session.rollback()`), change the invoice state to `HARD_LOCK`, and dispatch a Slack/Email alert to the Account Manager.
3. **Database (SQLAlchemy):**
   * Always wrap DB operations in `try/except/finally` blocks to guarantee `session.close()` is called. This prevents Connection Pool Exhaustion.
4. **LLM (Instructor):**
   * Catch `pydantic.ValidationError`. Do not attempt to "guess" or manually parse a failed JSON response. Rely on Instructor's native retry loops.

---

## 5. Anti-Patterns (Patterns to Avoid)

Violating these rules will break the architectural principles outlined in `docs/architecture.md`.

* **NO Inline LLM Calls in API Routes:** 
  * *Why:* Calling a third-party API like `client.chat()` inside an `async def @app.post` route blocks the FastAPI event loop. Since Razorpay webhooks require a response within 5 seconds, blocking the thread causes Razorpay to assume failure, leading to duplicate webhook retries and potential double-charging.
  * *Fix:* Always use `redis_queue.enqueue('task_name', payload)` and return `200 OK` instantly. Let the background worker handle the latency of the LLM.

* **NO Blind State Overwrites:** 
  * *Why:* Writing `invoice.status = 'legal_dispute'` directly via SQLAlchemy bypasses the `transitions` compliance engine. This completely destroys the "Brawn" safety net, allowing the system to hallucinate illegal financial actions (e.g., escalating to legal before a 45-day warning).
  * *Fix:* ALWAYS use the dynamically generated trigger functions, such as `invoice.trigger_legal()`, which mathematically enforce the rules before updating the database.

* **NO "God Object" Routers:** 
  * *Why:* Cramming database queries, Pydantic validation, LLM calls, and WhatsApp API calls directly into `main.py` creates a monolithic God Object. This violates the Single Responsibility Principle, makes unit testing impossible, and turns the gateway into a bottleneck.
  * *Fix:* Push specific logic into dedicated modules inside the `/services` and `/state_machine` directories. Keep FastAPI routers strictly for HTTP parsing and queuing.

* **NO Hardcoded Secrets:** 
  * *Why:* Hardcoding Razorpay API keys or Meta tokens into source code is a fatal security flaw that leads to immediate repository compromise when published to GitHub.
  * *Fix:* Use `python-dotenv`. Define all secrets in a `.env` file (which is in `.gitignore`) and inject them via a Pydantic `BaseSettings` class in `/core/config.py`.

* **NO Database Writes During Machine Callbacks:**
  * *Why:* Running a `session.commit()` inside an `after_state_change` callback (within the `transitions` machine) can cause dangerous race conditions if the main worker thread also attempts to commit the final state. It leads to dirty reads and PostgreSQL deadlocks.
  * *Fix:* Let the state transition finish entirely in-memory. Once the machine returns `True`, execute a single `session.commit()` at the very end of the worker function.
