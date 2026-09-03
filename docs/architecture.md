# System Architecture

This document defines the high-level system architecture for the **AI Revenue Recovery Agent**, ensuring strict adherence to the "Separation of Powers" principle, enterprise RegTech compliance, and massive scalability.

---

## 1. High-Level Architecture Diagram

```mermaid
graph TD
    %% External Triggers
    RzpWebhooks["Razorpay Webhooks<br/>payment.failed / subscription.halted"] --> API_GW
    WhatsApp["WhatsApp Business API<br/>User Replies"] --> API_GW
    
    %% Frontend Dashboard
    subgraph "Frontend Interface"
        ReactApp["React.js Dashboard<br/>Immutable Audit Trail"]
    end
    ReactApp <--> API_GW

    %% AWS Edge
    subgraph "AWS Infrastructure (Edge & Routing)"
        API_GW["AWS API Gateway"]
    end
    
    %% Core Backend (Python)
    subgraph "Core Backend (Python FastAPI & RQ)"
        API_Node["FastAPI Webhook Receiver<br/>Pydantic Validation"]
        Worker["RQ Background Workers<br/>(Redis Queue)"]
        Scheduler["RQ Scheduler<br/>(Cron Jobs for Pre-Dunning)"]
        Brain["Instructor + Hugging Face Hub<br/>Semantic Intent Handler"]
        Brawn["Transitions Framework<br/>Zero-Hallucination State Machine"]
    end
    API_GW --> API_Node
    API_Node -- "Enqueue Job" --> Worker
    Worker --> Brain
    Worker --> Brawn
    Scheduler --> Worker
    Brain -- "Strict JSON Intents" --> Brawn
    
    %% Storage
    subgraph "Data Persistence"
        PG[("PostgreSQL<br/>Invoices, Audit Trails, State")]
        Redis[("Redis<br/>Task Queue, Locks, Deduplication")]
    end
    API_Node <--> Redis
    Worker <--> Redis
    Brawn <--> PG
    
    %% External Services
    subgraph "Execution & Third-Party"
        RzpSDK["Razorpay Python SDK<br/>Smart Collect / Virtual Accounts"]
        HuggingFace["Hugging Face Serverless API<br/>(Plug & Play)"]
        CPaaS["whatsapp-python<br/>Meta API Wrapper"]
        SES["AWS SES<br/>Email Dunning"]
        Voice["Twilio / Exotel<br/>Hinglish Voice Fallback"]
        Slack["Slack API<br/>Account Manager Alerts"]
    end
    
    Brawn --> RzpSDK
    Brawn --> CPaaS
    Brawn --> SES
    Brawn --> Voice
    Brawn --> Slack
    Brain <--> HuggingFace
    
    %% Enterprise Integration
    subgraph "Enterprise Workspace"
        MCPServer["Razorpay MCP Server<br/>mcp.razorpay.com/mcp"]
    end
    Brawn -.-> |"Optional Enterprise Tool Export"| MCPServer
```

---

## 2. Component Stack & Open-Source Foundations

We leverage highly-vetted, MIT-licensed open-source frameworks to accelerate development while ensuring enterprise-grade stability.

### 2.1 The "Brawn" (Execution & Logic)
* **Framework:** **`transitions`**
* **Purpose:** The core deterministic state machine. It strictly defines allowed state transitions (e.g., `invoice_failed` $\rightarrow$ `day_1_dunning`). It blocks illegal transitions (e.g., jumping straight to `legal_dispute`), ensuring perfect RBI/TRAI compliance.

### 2.2 The "Brain" (LLM Parsing)
* **Framework:** **`Instructor` + Pydantic**
* **Purpose:** Patches the Hugging Face API to natively return strict Pydantic models (JSON) instead of raw text. This acts as our "Semantic Intent Handler," parsing unstructured WhatsApp replies into exact Python objects without messy regex parsing.

### 2.3 The Webhook Ingestion Layer
* **Framework:** **`FastAPI`**
* **Purpose:** Natively asynchronous and incredibly fast. It validates incoming webhook payloads instantly using Pydantic schemas and immediately returns a `200 OK` to Razorpay/Meta to prevent timeout retries.

### 2.4 The Asynchronous Task Queue & Scheduler
* **Framework:** **`RQ` (Redis Queue) & `RQ Scheduler`**
* **Purpose:** 
  * *Workers:* Heavy lifting (calling the LLM, querying Razorpay APIs) is pushed to background RQ workers. This decouples the fast HTTP reception layer from execution.
  * *Scheduler:* A daily cron job (`RQ Scheduler`) scans the PostgreSQL database for upcoming expirations to trigger the **Pre-Dunning Engine (Feature 2)**.

### 2.5 External Communication & Internal Alerts
* **Framework:** **`whatsapp-python`, `boto3` (AWS SES), `twilio`, & `slack_sdk`**
* **Purpose:** A clean Python wrapper for the Meta Graph API to send interactive WhatsApp templates, combined with AWS SES for B2B dunning escalations. We also integrate Twilio/Exotel for Hinglish AI Voice call fallbacks (Feature 8), and Slack webhooks to instantly alert human Account Managers of high-value B2B disputes (Feature 10).

### 2.6 The Execution Layer
* **Framework:** **`Razorpay Python SDK`**
* **Purpose:** This is the strictly deterministic "Brawn". Once the State Machine validates legality, it calls the SDK to void invoices, generate UPI payment links, or create **Smart Collect Virtual Accounts** (Feature 9) for B2B Wire Transfers.

### 2.7 Enterprise Workspace Integration
* **Framework:** **`Razorpay MCP Server` (Model Context Protocol)**
* **Purpose:** Instead of forcing Enterprise clients to log into our bespoke React dashboard, we wrap our Agent's capabilities as an MCP Server. This allows enterprise merchants to trigger our State Machine directly from within their own enterprise workspaces (like Claude Enterprise). It turns our agent into a plug-and-play B2B capability.

### 2.8 Frontend Interface (Immutable Audit Trail)
* **Framework:** **`React.js`**
* **Purpose:** Powers the Recovery Dashboard (Feature 12). It visualizes the PostgreSQL data, proving exactly how much revenue was recovered and providing human operators with an immutable audit trail of every state transition.

---

## 3. Design Principles & Patterns Used

To ensure the architecture satisfies Enterprise SaaS constraints, we enforce specific Design Principles and GoF Software Design Patterns.

### 3.1 Architecture Principles
* **Separation of Concerns (SoC) / Separation of Powers:** The "Brain" (Hugging Face LLM) handles non-deterministic language parsing. The "Brawn" (State Machine) handles deterministic financial execution. This completely neutralizes prompt-injection attacks.
* **Event-Driven & Asynchronous (EDA):** Webhook ingestion is fully decoupled from processing, preventing API timeouts.
* **Idempotency:** Preventing duplicate processing of network-retried webhooks to avoid double-charging or spamming users.
* **Fail-Safe Defaults (Zero Trust):** If an unknown intent is detected, the system immediately defaults to a "Hard Lock" and alerts a human operator to prevent legal liability.
* **Stateless API Nodes:** The web servers hold no memory, meaning they can be horizontally autoscaled.

### 3.2 Software Design Patterns
* **State Pattern:** Centralizes all legal transition logic via the `transitions` framework.
* **Strategy Pattern:** Defines interchangeable algorithms for recovery (e.g., `CreditCardRetryStrategy` vs `UPIMandateStrategy`) without cluttering the core engine.
* **Observer Pattern (Pub/Sub):** The FastAPI gateway publishes events to Redis, and RQ workers observe and pull those events asynchronously.
* **Adapter / Wrapper Pattern:** We wrap Mistral AI, Razorpay, and WhatsApp API calls in adapter classes so third-party API changes do not break our core engine logic.

---

## 4. Handling Performance, Security, and Scalability

### 4.1 Performance (Zero-Timeout Webhook Handling)
* **Observer Pattern in Action:** Razorpay mandates that webhook endpoints respond with a `200 OK` within 5 seconds, or they will retry. Our **FastAPI** node does *zero* processing on the main thread. It receives the payload, drops it into **Redis** via `queue.enqueue()`, and returns `200 OK` in < 50 milliseconds.
* **Idempotency & Deduplication:** Network glitches often cause Razorpay or Meta to send the exact same webhook twice. Before queueing a job, FastAPI hashes the webhook ID and checks Redis. If the hash exists (cache hit), it drops the duplicate payload instantly, saving massive performance overhead.

### 4.2 Security & Data Integrity
* **Webhook Signature Verification:** Every incoming Razorpay webhook contains a `X-Razorpay-Signature` header. Our FastAPI middleware recalculates the HMAC-SHA256 signature using our webhook secret. If it doesn't match, the request is dropped immediately as unauthorized (preventing bad actors from spoofing payments).
* **Strict Schema Validation:** By using **Pydantic**, any incoming payload that does not match the exact expected types (e.g., missing an `amount` or `invoice_id`) is automatically rejected with a `422 Unprocessable Entity`. No malformed data ever touches the database.
* **Air-gapped LLM Security:** By employing **Separation of Powers**, the Hugging Face LLM is explicitly blocked from making any outbound network calls or database writes. It only returns a Pydantic object. The deterministic Python backend (`transitions`) is the only entity with access to the Razorpay API Keys and PostgreSQL database credentials.

### 4.3 Scalability (Handling EOM Traffic Spikes)
* **Stateless API Nodes:** The FastAPI servers are completely stateless. Session data is stored in Redis, and persistent data is in PostgreSQL. This allows us to auto-scale the API nodes horizontally behind an AWS Application Load Balancer (ALB) when traffic spikes.
* **Elastic Background Workers:** End-of-month (EOM) subscription renewals cause massive spikes in `payment.failed` webhooks. While the API nodes catch the spike instantly, the **RQ Worker** pool can be scaled up dynamically (e.g., from 2 workers to 50 workers) on AWS ECS to drain the Redis queue and process the Hugging Face API calls in parallel without crashing the system.
* **Database Connection Pooling:** Background workers use connection pooling (via SQLAlchemy/PgBouncer) to prevent exhausting PostgreSQL connections when 50 workers attempt to read/write state transitions simultaneously.

---

## 5. Key Data Flows

### Flow A: System-Initiated Webhook (The Start)
1. Razorpay fires `payment.failed` webhook.
2. FastAPI validates the `X-Razorpay-Signature` and Pydantic schema, enqueues the payload to RQ, and returns `200 OK`.
3. Background Worker pulls the job and triggers the **Transitions** state machine.
4. State Machine checks PostgreSQL for RBI NACH limits, then uses `whatsapp-python` to dispatch a DLT-approved payment link.

### Flow B: User-Initiated Negotiation (Bidirectional Chat)
1. User replies to WhatsApp: *"I get my salary on Friday, I'll pay half now."*
2. FastAPI validates the Meta signature, enqueues to RQ, and returns `200 OK`.
3. Background worker passes the raw text to **Instructor** (Hugging Face API).
4. Instructor guarantees the return of a strict JSON object: `{"intent": "PARTIAL_PAYMENT_REQUEST", "amount": 0.5}`.
5. The JSON is passed to the **Transitions** State Machine, which calculates limits, uses the Razorpay SDK to void the old invoice, and generates a new partial payment link.
