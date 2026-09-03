# Open-Source Codebases & Frameworks for Implementation

Building an enterprise-grade AI agent from scratch in a weekend hackathon is impossible. To move fast and ensure enterprise stability, we will leverage the following highly-vetted, open-source (MIT/Apache) frameworks. 

This document explicitly breaks down *why* we chose these specific repositories and exactly *how* they will function within our architecture.

---

## 1. The "Brawn" (Zero-Hallucination State Machine)

To enforce strict RBI/TRAI compliance, we cannot rely on complex, deeply nested `if/else` statements. We need a mathematically sound state machine that strictly governs what action can happen next.

### `transitions` (The Industry Standard)
* **GitHub:** [pytransitions/transitions](https://github.com/pytransitions/transitions)
* **License:** MIT
* **Explicit Role in Our Project:** This library acts as the absolute legal authority in our system. It ensures that an invoice cannot jump from `Day_1_Friendly_Reminder` directly to `Legal_Escalation` without passing through the required intermediate states.
* **How it works for us:** We define our states and allowed transitions as a configuration object. If the LLM (Brain) hallucinated and requested a transition that isn't explicitly defined here, `transitions` will throw a `MachineError` and block the execution, ensuring 100% compliance.
* **Code Example for our Use-Case:**
  ```python
  from transitions import Machine

  states = ['new_failure', 'day_3_dunning', 'promise_to_pay_hold', 'b2b_escalation']
  
  # The Brawn Engine
  class RecoveryAgent(object):
      pass

  agent = RecoveryAgent()
  machine = Machine(model=agent, states=states, initial='new_failure')

  # Enforcing strict transitions
  machine.add_transition(trigger='receive_promise', source='*', dest='promise_to_pay_hold')
  ```

---

## 2. The "Brain" (Semantic Intent Handler)

We need the LLM to parse raw, messy WhatsApp messages (e.g., "I get paid on Friday, can I pay half?") into strict JSON. Relying on basic prompt engineering ("Please format as JSON") will eventually fail and break the application.

### `Instructor` + `Hugging Face Inference` (Plug & Play LLM)
* **GitHub:** [jxnl/instructor](https://github.com/jxnl/instructor) | [huggingface/huggingface_hub](https://github.com/huggingface/huggingface_hub)
* **License:** MIT / Apache 2.0
* **Explicit Role in Our Project:** Instructor combined with the Hugging Face Inference API parses any user replies into a strict Pydantic object. 
* **Why Hugging Face? (Plug & Play):** By using the Hugging Face `InferenceClient` (which is OpenAI API compatible), we avoid vendor lock-in with a specific SDK (like Mistral's or Anthropic's). We achieve a true **plug-and-play system**. If we want to switch our agent's brain from Mistral to Meta's Llama-3 or Alibaba's Qwen, we simply change the `model` string in the API call. Zero code rewrite required.
* **Code Example for our Use-Case:**
  ```python
  import instructor
  from huggingface_hub import InferenceClient
  from pydantic import BaseModel

  # Hugging Face provides an OpenAI-compatible Serverless endpoint
  hf_client = InferenceClient(api_key="your_hf_token")
  client = instructor.from_openai(hf_client)

  # Define the exact JSON structure we need
  class UserIntent(BaseModel):
      intent_type: str # e.g., 'PARTIAL_PAYMENT' or 'DISPUTE'
      extracted_amount: float
      promise_date: str

  # Plug & Play: Hot-swap from Mistral to Llama-3 just by changing this string
  # model="meta-llama/Meta-Llama-3-70B-Instruct" 
  intent_data = client.chat.completions.create(
      model="mistralai/Mistral-7B-Instruct-v0.3",
      response_model=UserIntent,
      messages=[{"role": "user", "content": "I'll pay 5000 rs on Friday"}]
  )
  print(intent_data.intent_type) # Output: PARTIAL_PAYMENT
  ```

---

## 3. Webhook Ingestion & API Layer

Razorpay and WhatsApp both communicate with our system by firing Webhooks (HTTP POST requests). We need an API layer that can catch these instantly without bottlenecking.

### `FastAPI`
* **GitHub:** [tiangolo/fastapi](https://github.com/tiangolo/fastapi)
* **License:** MIT
* **Explicit Role in Our Project:** Acts as the high-speed gateway. When Razorpay sends a `payment.failed` webhook, FastAPI validates the payload using Pydantic. 
* **Why it beats the alternatives:** Unlike Flask or Django, FastAPI is natively asynchronous. It allows us to receive 100 simultaneous Razorpay webhooks, validate them in milliseconds, and immediately return a `200 OK` to Razorpay so they don't mark our endpoint as failed.

---

## 4. Background Workers (The Muscle)

Because FastAPI needs to return a `200 OK` instantly, we cannot pause the API to wait 3 seconds for the LLM to think, or wait for the Razorpay MCP Server to generate a payment link. 

### `RQ` (Redis Queue)
* **GitHub:** [rq/rq](https://github.com/rq/rq)
* **License:** MIT
* **Explicit Role in Our Project:** It manages the actual execution queue. 
* **How it works for us:** FastAPI receives the webhook, dumps the payload into a Redis queue using `queue.enqueue(process_failure, webhook_data)`, and closes the HTTP connection. A separate background Python script (the worker) listens to the queue, pulls the data, calls the LLM, and triggers the State Machine at its own pace. This guarantees our API never crashes under high load.

---

## 5. WhatsApp Integration Wrapper

We need to send TRAI-compliant "Service Messages" (HSM templates) to users via the WhatsApp Business API.

### `whatsapp-python`
* **GitHub:** [filippo-falsitta/whatsapp-python](https://github.com/filippo-falsitta/whatsapp-python)
* **License:** MIT
* **Explicit Role in Our Project:** Abstracts away the painful Meta Graph API authentication headers and JSON formatting.
* **How it works for us:** Instead of manually formatting massive nested JSON dictionaries to send an interactive WhatsApp message with a "Pay Now" button, this library reduces it to a clean, single Python function call. This saves hours of debugging Meta's notoriously complex API documentation.

---

## 6. The Persistence Layer (Database ORM)

We must save the exact state of every invoice and corporate client to a PostgreSQL database. If the server crashes, the State Machine must remember that an invoice was already in the `Net_45_Escalation` state upon reboot.

### `SQLAlchemy`
* **GitHub:** [sqlalchemy/sqlalchemy](https://github.com/sqlalchemy/sqlalchemy)
* **License:** MIT
* **Explicit Role in Our Project:** The industry-standard Object-Relational Mapper (ORM) for Python.
* **How it works for us:** It allows us to interact with our PostgreSQL database using pure Python classes instead of writing messy, raw SQL queries. It natively integrates with FastAPI and handles connection pooling, preventing database crashes when our background `RQ` workers try to read/write states simultaneously.

---

## 7. The Frontend Dashboard (UI Layer)

To win an enterprise B2B hackathon, the product must look like a billion-dollar SaaS platform. We cannot waste time writing raw CSS for data tables and charts.

### `shadcn/ui` (with TailwindCSS)
* **GitHub:** [shadcn-ui/ui](https://github.com/shadcn-ui/ui)
* **License:** MIT
* **Explicit Role in Our Project:** Provides beautiful, accessible, enterprise-grade React components.
* **How it works for us:** We simply copy and paste pre-built components (like Data Grids for the Immutable Audit Trail, and KPI Cards for the "Total Revenue Recovered" metrics). This allows us to build a visually stunning frontend dashboard in hours rather than days.

---

## 8. The Local Webhook Tunnel

During development, Razorpay and WhatsApp need to send live webhook events to our system, but our FastAPI server will be running on a private local port (`localhost`). 

### `cloudflared` (Cloudflare Tunnels)
* **GitHub:** [cloudflare/cloudflared](https://github.com/cloudflare/cloudflared)
* **License:** Apache 2.0
* **Explicit Role in Our Project:** A daemon that exposes our local development server to the public internet without opening router ports.
* **Why it beats ngrok:** Tools like `ngrok` and `localtunnel` inject "friendly reminder" HTML warning screens on their free tiers to prevent phishing. When Razorpay sends an automated webhook, it hits that HTML warning screen and fails. `cloudflared` provides a free, secure HTTPS URL (`.trycloudflare.com`) with **zero interstitial warning screens**, piping the raw JSON payload straight into our laptop instantly.
