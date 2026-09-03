# Razorpay Agent Studio: Deep Dive & Gap Analysis

This document is a comprehensive technical analysis of Razorpay's Agent Studio platform, its underlying architecture, the open-source MCP Server, and its pre-built agents. The goal is to understand our **baseline** so we can clearly identify what Razorpay has already built and where our hackathon project offers differentiation.

---

## 1. Platform Overview

**Razorpay Agent Studio** was launched on **March 12, 2026** at FTX'26 (Razorpay's flagship fintech event in Bengaluru). It is described as the **"World's First AI-Native Agent Studio for Payments."**

- **Core Technology:** Built on **Anthropic's Claude Agent SDK**.
- **Architecture Type:** Single-agent architecture (not multi-agent orchestration) to minimize latency ceilings.
- **Design Philosophy:** AI is the "base layer" of the platform, not an add-on. Agents run **natively inside Razorpay's infrastructure**, meaning they have direct, secure access to transaction data, settlement logs, and customer activity signals without needing external API bridges.
- **Partnerships:** ElevenLabs (voice synthesis), Shopify, Tally, QuickBooks, WhatsApp, Slack, Shiprocket. Build partners include Nugget by Zomato and SuperU.

---

## 2. Architecture: How It Works

### 2.1 The Execution Model: "Observe, Reason, Act"

Unlike traditional rule-based automation (cron jobs, `if/else` webhook routing), Agent Studio agents are designed to:
1. **Observe:** Monitor real-time financial signals (webhooks, transaction records, settlement logs).
2. **Reason:** Use Claude's LLM capabilities to analyze unstructured data, understand context, and decide on the best action.
3. **Act:** Execute financial operations (send payment links, respond to disputes, trigger refunds) autonomously.

### 2.2 The Integration Layer

Agents have access to two data planes:
- **Internal Data:** Transaction records, settlement logs, customer activity signals, subscription lifecycle events. This data is accessed directly within Razorpay's infrastructure (no external API calls needed for core payment data).
- **External Tools:** Connectors for third-party platforms (Shopify, WhatsApp, Slack, Tally, QuickBooks, Shiprocket). These allow agents to pull data from across systems for richer context.

### 2.3 Webhooks as the Event Bus

Webhooks are the fundamental event bus for the Agent Studio:
- **Real-time Event Handling:** Razorpay webhooks (e.g., `payment.failed`, `payment.captured`, `subscription.halted`, `order.paid`) notify agents of payment-related events, allowing them to trigger automated responses instantly.
- **Workflow Triggering:** When a webhook fires (e.g., a subscription payment fails), the agent verifies the transaction state and autonomously initiates recovery workflows.

### 2.4 Security & Data Isolation

- All agentic processing occurs entirely within Razorpay's infrastructure.
- Merchant data is isolated — it is **never shared with other merchants, agents, or unauthorized third parties**.
- Agents only access data scoped specifically to the merchant's account.

---

## 3. The 8 Pre-Built Agents

At launch, Razorpay released **8 production-ready agents**. Here is what each one does and how it relates to our project:

| # | Agent Name | What It Does | Overlap with Our Project? |
|---|---|---|---|
| 1 | **Abandoned Cart Conversion** | Detects abandoned checkout sessions. Contacts users via voice (with Nugget/SuperU) or message to understand why they left. Can offer a discount and send a payment link. | **HIGH** — Directly overlaps with our Feature 11 (Checkout Drop-off Rescuer). |
| 2 | **Subscription Recovery** | Monitors subscription lifecycles for failed payments. Uses "smarter" retry logic and ElevenLabs voice to contact customers for recovery. | **HIGH** — Overlaps with our Features 6 (Dunning Cadence) and 9 (Retry Sequencer). |
| 3 | **Dispute Responder** | When a chargeback occurs, it automatically aggregates transaction data, merchant policies, and proof-of-service. Uses an LLM to draft an optimized evidence package to maximize win rate. | **MEDIUM** — Our Feature 3 (Semantic Intent Handler) handles disputes from the *customer-facing* side. This agent handles disputes from the *bank-facing* side. |
| 4 | **Cashflow Forecaster** | Predicts cashflow patterns and identifies potential liquidity gaps using historical transaction data. | **NONE** — We don't cover cashflow forecasting. |
| 5 | **Settlement Insights** | Provides automated financial reporting and settlement reconciliation. | **LOW** — Loosely related to our Feature 14 (Ledger Reconciliation), but theirs is for settlements, not user-claimed payments. |
| 6 | **RTO Shield** | Manages e-commerce logistics risks (Return to Origin). Flags high-risk orders before shipping. | **NONE** — Out of our scope. |
| 7 | **RTO Insights** | Provides analytics and reporting on RTO patterns. | **NONE** — Out of our scope. |
| 8 | **No-Code Agent Builder (Beta)** | Lets merchants create custom agents in plain English. E.g., *"Follow up with high-risk loan defaulters and remind them to keep funds ready."* | **INDIRECT** — This is the meta-tool. Our project could theoretically be built *within* this builder, but we are building something far more specialized. |

---

## 4. The Open-Source MCP Server (Our Integration Point)

This is the most actionable piece of intelligence for our hackathon. Razorpay has released an **open-source MCP (Model Context Protocol) server** that allows any LLM (Claude, GPT, etc.) to interact with Razorpay's APIs programmatically.

- **Repository:** [`razorpay/razorpay-mcp-server`](https://github.com/razorpay/razorpay-mcp-server)
- **License:** MIT (fully open-source)
- **Language:** Go (Golang)
- **Stars:** ~230 | **Forks:** ~37 | **Commits:** 73

### 4.1 Available MCP Tools (35+ tools)

The MCP server exposes the following tool categories that an LLM agent can call:

**Payments:**
- `capture_payment`, `fetch_payment`, `fetch_payment_card_details`, `fetch_all_payments`, `update_payment`, `initiate_payment`, `resend_otp`, `submit_otp`

**Payment Links:**
- `create_payment_link`, `create_payment_link_upi`, `fetch_all_payment_links`, `fetch_payment_link`, `send_payment_link`, `update_payment_link`

**Orders:**
- `create_order`, `fetch_order`, `fetch_all_orders`, `update_order`, `fetch_order_payments`

**Refunds:**
- `create_refund`, `fetch_refund`, `fetch_all_refunds`, `update_refund`, `fetch_multiple_refunds_for_payment`, `fetch_specific_refund_for_payment`

**QR Codes:**
- `create_qr_code`, `fetch_qr_code`, `fetch_all_qr_codes`, `fetch_qr_codes_by_customer_id`, `fetch_qr_codes_by_payment_id`, `fetch_payments_for_qr_code`, `close_qr_code`

**Settlements:**
- `fetch_all_settlements`, `fetch_settlement_with_id`, `fetch_settlement_recon_details`, `create_instant_settlement`, `fetch_all_instant_settlements`, `fetch_instant_settlement_with_id`

**Payouts (RazorpayX):**
- `fetch_all_payouts`, `fetch_payout_by_id`

**Tokens (Recurring Payments / Mandates):**
- `fetch_tokens`, `revoke_token`, `create_registration_link`

**Developer Utilities:**
- `detect_stack`, `integrate_razorpay_checkout`

### 4.2 How to Connect the MCP Server

**Remote (Recommended — Hosted by Razorpay):**
```json
{
  "mcpServers": {
    "rzp-mcp-server": {
      "command": "npx",
      "args": [
        "mcp-remote",
        "https://mcp.razorpay.com/mcp",
        "--header",
        "Authorization:${AUTH_HEADER}"
      ],
      "env": {
        "AUTH_HEADER": "Basic <Base64(key:secret)>"
      }
    }
  }
}
```

**Authentication:**
```bash
echo <RAZORPAY_API_KEY>:<RAZORPAY_API_SECRET> | base64
```

**Local (Self-Hosted via Docker):**
Available for full control over infrastructure. Requires Docker + Go.

### 4.3 Why This Matters for Us

The MCP Server gives us a **legitimate integration story** for the hackathon. Instead of mocking Razorpay API calls, we can use the MCP server to let our deterministic state machine **actually call Razorpay APIs** (create payment links, fetch payment status, revoke tokens) through the official integration layer. This makes our demo significantly more credible.

---

## 5. Guardrails & Compliance (What Razorpay Built)

Razorpay has implemented platform-level guardrails for the Agent Studio:

| Guardrail | Description |
|---|---|
| **Amount Checks** | Agents have limits on the financial actions they can take autonomously. |
| **Dark Pattern Prevention** | Filters for false urgency, subscription traps, or manipulative messaging. |
| **Content Filtering** | Blocks unlawful or discriminatory content from being generated. |
| **Data Isolation** | Merchant data is siloed; no cross-customer data exposure. |
| **Human-in-the-Loop** | Consent-based guardrails; merchants can require manual approval for certain agent actions. |
| **Disclosure Mandate** | Merchants must disclose to end customers when automated systems are being used. |

---

## 6. Critical Gap Analysis: What Razorpay Has NOT Built

This is the most important section. After analyzing everything Razorpay has released, here are the **structural gaps** that our hackathon project explicitly fills:

### Gap 1: No Deterministic State Machine (The "Brain vs. Brawn" Gap)
- **What they have:** LLM-driven agents that "observe, reason, and act." The LLM makes the decisions AND executes them.
- **What they lack:** A strict separation between intent parsing and execution. Their agents rely on Claude's reasoning to decide when to stop contacting a user. If Claude hallucinates, the agent could violate stopping rules.
- **Our advantage:** Our "Separation of Powers" architecture physically air-gaps the LLM from execution. The LLM only outputs structured JSON intents. A **deterministic Python/Node state machine** enforces all stopping rules, timing, and legal cadences. Zero hallucination risk on execution.

### Gap 2: No India-Specific Legal Compliance Engine (The RegTech Gap)
- **What they have:** Generic guardrails (amount checks, dark pattern filters).
- **What they lack:** Explicit enforcement of:
  - **RBI E-Mandate Framework:** 24-hour pre-debit notifications, AFA limits (₹15,000 general / ₹1,00,000 insurance/MF), mandate withdrawal rights.
  - **TRAI UCC Regulations:** Transactional vs. Service vs. Promotional message routing, 1600-series number enforcement, 30-minute Transactional window, DLT platform registration.
  - **NPCI NACH:** Bounce risk guidelines, simplified mandate limits (₹50,000), settlement on realization.
  - **RBI NBFC Directions:** No penal interest capitalization, KFS disclosures, 9 AM - 6 PM contact restrictions, no harassment of microfinance borrowers.
- **Our advantage:** Every single feature in our platform is explicitly mapped to a specific Indian law. We are not relying on LLM guardrails to "filter" bad content. We are using **hardcoded, pre-vetted HSM templates** registered on the TRAI DLT platform for legally sensitive communications.

### Gap 3: No Bidirectional Negotiation Loop (The "Reply Parsing" Gap)
- **What they have:** Agents that can *send* messages (WhatsApp, voice, email).
- **What they lack (publicly):** Evidence that their agents can *receive and parse* unstructured user replies. Their Abandoned Cart agent makes an outbound call, but there is no public documentation showing that if a user replies *"I'll pay on Friday,"* the system can parse that intent and mutate the recovery state.
- **Our advantage:** Our Semantic Intent Handler (Feature 3) explicitly parses user replies into structured intents (`PROMISE_TO_PAY`, `DISPUTE`, `ALREADY_PAID`, `PARTIAL_PAYMENT_REQUEST`, `DOUBLE_DEBIT_FEAR`, `LEGAL_DISPUTE`, `OPT_OUT`) and routes them to the deterministic state machine.

### Gap 4: No Complex Edge Case Handling
- **What they have:** Standard recovery flows (retry payment, send link, voice call).
- **What they lack:** Handling for:
  - **Partial Payment Negotiation:** Splitting an invoice mid-chat and generating a new payment link for a negotiated amount.
  - **Ledger Conflict Resolution:** Checking for un-reconciled NEFT/RTGS transfers when a user claims "I already paid."
  - **Legal Threat Freezing:** Immediately halting all automated outreach and escalating to a human when a user threatens legal action.
  - **Double Debit Fear:** Reassuring a panicked user during a UPI timeout without triggering a duplicate charge.
- **Our advantage:** Each of these edge cases has a dedicated handler in our state machine (Features 14, 15, and Edge Cases 1-5).

### Gap 5: No B2B Invoice Aging & Escalation
- **What they have:** Subscription recovery (B2C-focused).
- **What they lack:** Net-30/60/90 invoice aging buckets with automatic human Account Manager escalation for high-value disputes.
- **Our advantage:** Feature 10 (B2B Escalation & Aging Buckets) with Slack/Email alerts and automated audit trail generation for legal handoff.

---

## 7. Strategic Recommendation for the Hackathon

Based on this analysis, our positioning should be:

> *"We are not competing with Razorpay's Agent Studio. We are building the **enterprise-grade compliance layer** that makes the Agent Studio safe for regulated industries (Lending, Insurance, NBFCs). Razorpay built the engine; we built the seatbelt."*

### What to Leverage from Razorpay:
1. **The MCP Server:** Use it as our official integration point. Our state machine calls Razorpay APIs through the MCP tools (`create_payment_link`, `create_payment_link_upi`, `fetch_payment`, `create_registration_link`, `revoke_token`).
2. **Webhooks:** Our Root Cause Analyzer (Feature 1) listens for the same Razorpay webhook events (`payment.failed`, `subscription.halted`, `order.abandoned`).
3. **The "Agent Studio" Narrative:** Frame our project as a specialized agent that could live inside the Agent Studio marketplace.

### What to Build Ourselves (Our Moat):
1. **The Deterministic State Machine** (Feature 4) — Zero hallucination execution.
2. **The Semantic Intent Handler** (Feature 3) — Bidirectional reply parsing.
3. **The Legal Compliance Engine** — RBI/TRAI/NPCI enforcement.
4. **The Edge Case Handlers** — Partial payments, ledger conflicts, legal threats.
5. **The Immutable Audit Trail** (Feature 13) — Structured logging for enterprise accountability.
