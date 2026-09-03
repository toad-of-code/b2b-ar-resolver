# Open-Source Integration & Citation Guide

This document provides a detailed breakdown of every open-source repository utilized in the Razorpay B2B Accounts Receivable Agent. It serves as an integration guide and a citation reference for the hackathon submission.

---

## 1. transitions (The State Machine)
1. **Codebase Name:** `transitions` (A lightweight, object-oriented finite state machine implementation in Python)
   - **Primary Language:** Python
2. **Owner:** `pytransitions` (Coretained by tal Yarkoni and other contributors)
3. **How to Setup:** 
   ```bash
   pip install transitions
   ```
4. **How to Integrate in Our Project (Explicitly):** 
   We define a Python class for our `B2BInvoice` and wrap it with `Machine`. We explicitly lock down the allowed paths so the agent cannot hallucinate illegal actions.
   ```python
   from transitions import Machine

   class B2BInvoice(object): pass
   
   invoice = B2BInvoice()
   states = ['new', 'net_30_warning', 'net_45_escalation', 'legal_dispute', 'paid']
   
   machine = Machine(model=invoice, states=states, initial='new')
   
   # Rule: You can only go to legal_dispute AFTER net_45_escalation
   machine.add_transition(trigger='trigger_legal', source='net_45_escalation', dest='legal_dispute')
   machine.add_transition(trigger='mark_paid', source='*', dest='paid')
   ```
5. **Possible Sources of Failure:** 
   - **MachineError (Expected Failure):** Triggering an unregistered transition (e.g., calling `invoice.trigger_legal()` when it's still in the `new` state). This is a *feature*, not a bug, ensuring strict compliance.
   - **Concurrency Overwrites:** State machines are not natively thread-safe. If two webhooks fire for the exact same invoice at the exact same millisecond, they might overwrite each other's state in memory.
   - **Callback Exceptions:** If a transition triggers an `after_state_change` callback (like sending an email) and the AWS SES email API fails, it might leave the state machine in a corrupted, half-finished state.
6. **How to Cite Them:** "State machine compliance enforcement powered by `transitions` (pytransitions/transitions), licensed under the MIT License."

---

## 2. Instructor (Structured LLM Parsing)
1. **Codebase Name:** `instructor` (Structured extraction library for LLMs)
   - **Primary Language:** Python
2. **Owner:** `jxnl` (Jason Liu)
3. **How to Setup:** 
   ```bash
   pip install instructor pydantic
   ```
4. **How to Integrate in Our Project (Explicitly):** 
   We use Instructor to force the LLM to output a strict JSON Pydantic model instead of random text.
   ```python
   import instructor
   from pydantic import BaseModel

   # 1. Define the exact JSON schema
   class B2BIntent(BaseModel):
       intent_type: str        # e.g., 'MISSING_PO', 'PARTIAL_PAYMENT'
       extracted_amount: float # e.g., 50000.00
       is_angry: bool          # Sentiment analysis

   # 2. Patch the client and extract
   client = instructor.from_openai(hf_client)
   intent_data = client.chat.completions.create(
       model="mistralai/Mistral-7B-Instruct-v0.3", 
       response_model=B2BIntent,
       messages=[{"role": "user", "content": "I'll pay 50k once you send the PO."}]
   )
   print(intent_data.intent_type) # Output: MISSING_PO
   ```
5. **Possible Sources of Failure:** 
   - **Validation Error:** If the open-source LLM hallucinates a field that isn't in our Pydantic schema, Instructor will auto-retry. If the model is too weak, it will permanently fail with a `ValidationError`.
   - **Context Window Overflow:** If a client replies with a massive 5,000-word email complaining about their contract, passing the raw string to Instructor might exceed the LLM's max token limit.
   - **Latency Timeout:** Structured parsing requires multiple validation loops. A slow model could cause the `rq worker` background job to exceed its execution timeout.
6. **How to Cite Them:** "Semantic intent parsing and structured data extraction powered by `instructor` (jxnl/instructor), licensed under the MIT License."

---

## 3. Hugging Face Hub (Plug-and-Play LLM)
1. **Codebase Name:** `huggingface_hub` 
   - **Primary Language:** Python
2. **Owner:** `huggingface`
3. **How to Setup:** 
   ```bash
   pip install huggingface_hub
   ```
4. **How to Integrate in Our Project (Explicitly):** 
   We use the Serverless Inference API to ping open-source models for free without downloading them. We plug this client directly into Instructor.
   ```python
   from huggingface_hub import InferenceClient
   
   # Initialize with free token
   hf_client = InferenceClient(api_key="hf_xxxxxxxxxxxxxxxxxxx")
   
   # To swap models instantly, we just change the model string in Instructor
   # model="meta-llama/Meta-Llama-3-8B-Instruct"
   ```
5. **Possible Sources of Failure:** 
   - **Rate Limiting:** Free serverless endpoints on Hugging Face are heavily rate-limited. We may encounter `429 Too Many Requests` during a live demo if we hit it too fast.
   - **Gated Model Rejection (403):** Many top-tier models (like Llama-3) require you to manually accept a EULA agreement on the Hugging Face website. Using an API key that hasn't accepted it will instantly return a `403 Forbidden` error.
   - **Cold Starts:** If a specific open-source model hasn't been requested by anyone on HF recently, the first API call will take 15-20 seconds to load the model into VRAM, causing a massive latency spike.
6. **How to Cite Them:** "Open-source LLM inference hosted and served via `huggingface_hub` (huggingface/huggingface_hub), licensed under the Apache 2.0 License."

---

## 4. FastAPI (Webhook Ingestion)
1. **Codebase Name:** `fastapi`
   - **Primary Language:** Python
2. **Owner:** `tiangolo` (Sebastián Ramírez)
3. **How to Setup:** 
   ```bash
   pip install fastapi uvicorn
   ```
4. **How to Integrate in Our Project (Explicitly):** 
   We build an asynchronous route that catches Razorpay `payment.failed` webhooks, dumps them to Redis, and returns `200 OK` in <50ms.
   ```python
   from fastapi import FastAPI, Request
   from config import redis_queue

   app = FastAPI()

   @app.post("/webhook/razorpay")
   async def razorpay_webhook(request: Request):
       payload = await request.json()
       
       # Instantly offload heavy lifting to background worker
       redis_queue.enqueue('worker.process_failure', payload)
       
       # Instantly tell Razorpay we received it so they don't retry
       return {"status": "ok"}
   ```
5. **Possible Sources of Failure:** 
   - **Blocking the Event Loop:** If we accidentally put an LLM call or heavy database query *inside* this `async def` function instead of `redis_queue.enqueue`, the server will stall and drop concurrent webhooks.
   - **Pydantic Validation Rejections:** If Razorpay updates their webhook payload structure and adds a new required field, FastAPI will automatically reject the webhook with a `422 Unprocessable Entity`, dropping the event silently.
   - **ASGI Overload:** If Uvicorn runs out of worker connections during an end-of-month billing spike, it will drop connections before they even reach FastAPI.
6. **How to Cite Them:** "High-performance asynchronous webhook ingestion powered by `fastapi` (tiangolo/fastapi), licensed under the MIT License."

---

## 5. RQ (Redis Queue)
1. **Codebase Name:** `rq` (Redis Queue)
   - **Primary Language:** Python
2. **Owner:** `rq` (Vincent Driessen and contributors)
3. **How to Setup:** 
   ```bash
   pip install rq redis
   ```
4. **How to Integrate in Our Project (Explicitly):** 
   We connect to a local Redis instance. FastAPI pushes tasks into this queue. A separate Python script (`worker.py`) constantly pulls these tasks and executes the LLM and State Machine logic in the background.
   ```python
   # In config.py (Setup)
   from redis import Redis
   from rq import Queue
   redis_conn = Redis(host='localhost', port=6379)
   redis_queue = Queue('b2b_tasks', connection=redis_conn)

   # In worker.py (Execution)
   # Run via terminal: rq worker b2b_tasks
   def process_failure(payload):
       # Call Mistral, update PostgreSQL, trigger state machine
       print(f"Processing invoice: {payload['invoice_id']}")
   ```
5. **Possible Sources of Failure:** 
   - **Redis Offline:** If the Redis Docker container crashes, FastAPI will throw a `ConnectionError` when calling `.enqueue()` and the webhook will be lost forever.
   - **Job Timeout Defaults:** By default, `rq` kills background jobs that take longer than 180 seconds. If an LLM call is slow, the job dies silently halfway through processing.
   - **Memory Leaks:** Long-running Python workers can accumulate memory if large API responses aren't garbage collected, eventually causing the server to run Out Of Memory (OOM).
6. **How to Cite Them:** "Asynchronous background task processing managed by `rq` (rq/rq), licensed under the MIT License."

---

## 6. SQLAlchemy (Database ORM)
1. **Codebase Name:** `sqlalchemy`
   - **Primary Language:** Python
2. **Owner:** `sqlalchemy` (Mike Bayer and contributors)
3. **How to Setup:** 
   ```bash
   pip install sqlalchemy psycopg2-binary
   ```
4. **How to Integrate in Our Project (Explicitly):** 
   We define our `Invoice` table as a Python class. When the `transitions` state machine changes a state, we use SQLAlchemy to permanently save that state to PostgreSQL.
   ```python
   from sqlalchemy import Column, String, Float, create_engine
   from sqlalchemy.orm import declarative_base, sessionmaker

   Base = declarative_base()

   class InvoiceDB(Base):
       __tablename__ = 'invoices'
       id = Column(String, primary_key=True)
       amount = Column(Float)
       current_state = Column(String) # e.g., 'net_45_escalation'

   engine = create_engine('postgresql://user:pass@localhost/razorpay')
   Session = sessionmaker(bind=engine)
   
   # Saving the state
   session = Session()
   inv = session.query(InvoiceDB).get('inv_123')
   inv.current_state = 'legal_dispute'
   session.commit()
   ```
5. **Possible Sources of Failure:** 
   - **Connection Pool Exhaustion:** If 50 RQ workers open database connections without closing them (`session.close()`), PostgreSQL will crash.
   - **Deadlocks:** If two background workers try to update the exact same invoice row simultaneously without proper row-level locking (`SELECT ... FOR UPDATE`), PostgreSQL will throw a deadlock exception.
   - **Schema Drift:** Changing the `InvoiceDB` Python model without running Alembic database migrations will cause fatal `psycopg2.errors.UndefinedColumn` crashes on boot.
6. **How to Cite Them:** "Database persistence and ORM capabilities provided by `sqlalchemy` (sqlalchemy/sqlalchemy), licensed under the MIT License."

---

## 7. whatsapp-python (Meta API Wrapper)
1. **Codebase Name:** `whatsapp-python`
   - **Primary Language:** Python
2. **Owner:** `filippo-falsitta`
3. **How to Setup:** 
   ```bash
   pip install whatsapp-python
   ```
4. **How to Integrate in Our Project (Explicitly):** 
   When the State Machine enters the `net_30_warning` state, it uses this library to cleanly send a pre-approved DLT template message to the client's CFO.
   ```python
   from heyoo import WhatsApp

   messenger = WhatsApp(token="YOUR_META_TOKEN", phone_number_id="12345")

   # Sending a pre-approved WhatsApp template with a Razorpay Link button
   messenger.send_template(
       template="payment_reminder_v1",
       recipient_id="919876543210",
       components=[
           {
               "type": "button",
               "sub_type": "url",
               "index": "0",
               "parameters": [{"type": "text", "text": "pay_xyz"}]
           }
       ]
   )
   ```
5. **Possible Sources of Failure:** 
   - **Template Mismatch:** Meta strictly rejects messages if the variables passed in code don't perfectly match the pre-approved WhatsApp Business template in the Meta dashboard.
   - **24-Hour Session Window Violation:** Meta strictly enforces that you can only send free-form messages within 24 hours of a user's last reply. If we send a non-template message on day 3, Meta returns a policy error.
   - **Unregistered Numbers:** Trying to send a message to a B2B contact who doesn't use WhatsApp or hasn't accepted the business terms returns an immediate API failure.
6. **How to Cite Them:** "WhatsApp Business API interactions abstracted via `whatsapp-python` (filippo-falsitta/whatsapp-python), licensed under the MIT License."

---

## 8. shadcn/ui (Frontend Dashboard)
1. **Codebase Name:** `ui` (shadcn/ui)
   - **Primary Language:** TypeScript / React
2. **Owner:** `shadcn-ui` (shadcn)
3. **How to Setup:** 
   ```bash
   npx shadcn-ui@latest init
   npx shadcn-ui@latest add data-table card button
   ```
4. **How to Integrate in Our Project (Explicitly):** 
   Instead of writing raw CSS, we inject these pre-built components directly into our Next.js dashboard to visualize the PostgreSQL data for the Account Manager.
   ```tsx
   import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card"

   export default function Dashboard() {
     return (
       <Card>
         <CardHeader><CardTitle>Total Revenue Recovered</CardTitle></CardHeader>
         <CardContent>₹ 45,00,000</CardContent>
       </Card>
     )
   }
   ```
5. **Possible Sources of Failure:** 
   - **Tailwind Conflicts:** Because shadcn/ui relies heavily on TailwindCSS, conflicting global CSS rules or incorrect `tailwind.config.js` setups can break the styling completely.
   - **Hydration Errors:** Improperly mixing client-side components (`"use client"`) with server-side React components can cause UI flashing or crashes on load.
   - **Accessibility Regressions:** Removing required `aria-labels` from these pre-built components can cause automated testing frameworks to fail builds.
6. **How to Cite Them:** "Enterprise dashboard UI components sourced from `shadcn/ui` (shadcn-ui/ui), licensed under the MIT License."

---

## 9. cloudflared (Local Webhook Tunnel)
1. **Codebase Name:** `cloudflared` (Cloudflare Tunnel Client)
   - **Primary Language:** Go
2. **Owner:** `cloudflare`
3. **How to Setup:** 
   ```bash
   brew install cloudflare/cloudflare/cloudflared
   ```
4. **How to Integrate in Our Project (Explicitly):** 
   We run this daemon in our terminal while developing. It generates a public URL that routes directly to our FastAPI server on `localhost:8000`. We copy this URL and paste it directly into the **Razorpay Webhooks Dashboard**.
   ```bash
   # Run this in terminal 2
   cloudflared tunnel --url http://localhost:8000
   
   # Output:
   # "Your quick Tunnel has been created! Visit it at: https://random-words.trycloudflare.com"
   ```
   *We paste `https://random-words.trycloudflare.com/webhook/razorpay` into Razorpay.*
5. **Possible Sources of Failure:** 
   - **Ephemeral Tunnel Drops:** The free Quick Tunnels (`.trycloudflare.com`) rotate if idle for too long. If it rotates during a demo, the old URL in the Razorpay dashboard will start pointing to a dead endpoint.
   - **Port Binding Collisions:** If another process (like a forgotten Node server) is secretly running on port 8000 in the background, `cloudflared` will tunnel webhook traffic to the wrong application.
   - **Firewall Blocks:** Corporate networks or aggressive VPNs might block outbound UDP traffic, preventing `cloudflared` from establishing the tunnel to Cloudflare's edge.
6. **How to Cite Them:** "Localhost webhook tunneling provided by `cloudflared` (cloudflare/cloudflared), licensed under the Apache 2.0 License."
