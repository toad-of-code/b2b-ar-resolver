# Agent Studio Open-Source Integration Layer: Deep Dive into Razorpay MCP

This document provides a granular technical analysis of **Razorpay's open-source integration layer**—specifically the [`razorpay/razorpay-mcp-server`](https://github.com/razorpay/razorpay-mcp-server)—and details how our **AI Revenue Recovery Agent** plugs into this stack.

---

## 1. Executive Summary & Architecture Overview

Razorpay's Agent Studio relies on the **Model Context Protocol (MCP)** as its standard interface for allowing LLM agents (Claude, GPT, custom state machines) to interact with Razorpay APIs.

Rather than exposing raw REST endpoints directly to AI models, Razorpay created a dedicated, open-source MCP Server written in **Go (Golang)**. This server converts natural language intents into validated, type-safe API operations.

Our strategy is to use **Standard Razorpay REST SDKs** for our backend automated state machine execution (for speed and determinism), while exposing our agent as an **MCP Tool** so enterprise merchants can plug our compliance-validated recovery agent directly into their Claude Enterprise workspaces.

---

## 2. Deep Dive into the `razorpay-mcp-server` Codebase

### 2.1 Repository Structure & Design Patterns

The repository (`razorpay/razorpay-mcp-server`) follows standard Golang enterprise layout:

* **`cmd/razorpay-mcp-server/`**: The executable entry point for starting the MCP server over Stdio or HTTP transport.
* **`pkg/mcpgo/`**: A proprietary abstraction layer built over `github.com/mark3labs/mcp-go`. It enforces **dependency isolation**, wrapping the underlying MCP protocol types (`Server`, `Tool`, `ToolResult`, `ToolParameter`) to isolate core logic from third-party SDK breaking changes.
* **`.agents/skills/razorpay-mcp-tool-gen`**: An internal skill framework used to dynamically define and generate tool schemas using helper builders (`WithString`, `WithNumber`, `WithObject`).

### 2.2 Transport & Infrastructure Modes

The Razorpay MCP Server supports two operational modes:

| Mode | Transport | Host URL / Command | Security / Setup |
|---|---|---|---|
| **Remote MCP (Hosted)** | HTTP / SSE | `https://mcp.razorpay.com/mcp` | Hosted by Razorpay. Zero setup required. Uses Base64 `Authorization: Basic <Token>` header injection via `npx mcp-remote`. |
| **Local MCP (Self-Hosted)** | Stdio / Docker | `go run ./cmd/razorpay-mcp-server` | Full local infrastructure control. Directly uses Razorpay API Key ID and Key Secret. |

### 2.3 Authentication & Header Pipeline

Authentication flows through a merchant token pipeline:
1. Credentials (`RAZORPAY_API_KEY` + `RAZORPAY_API_SECRET`) are formatted as `KEY:SECRET`.
2. Encoded to Base64 (`echo KEY:SECRET | base64`).
3. Injected as a standard `Authorization: Basic <Base64>` header into every MCP JSON-RPC call.

---

## 3. Catalog of MCP Tools Relevant to Revenue Recovery

The MCP Server exposes **35+ production tools**. Below are the primary tools relevant to our ecosystem:

### 3.1 Payment Link Tools (Outreach & Recovery)
* `create_payment_link`: Generates standard Razorpay checkout links.
* `create_payment_link_upi`: Generates instant **UPI Deep-Links** (`upi://pay?pa=...`).
* `send_payment_link`: Triggers Razorpay's native notification dispatch.

### 3.2 Recurring & Mandate Tools (Pre-Dunning & E-Mandates)
* `create_registration_link`: Generates new UPI AutoPay or Card E-Mandate registration links.
* `fetch_tokens`: Inspects active mandates to feed our **Pre-Dunning Engine**.
* `revoke_token`: Cancels e-mandates upon explicit customer request.

### 3.3 Payments & Refund Tools (Reconciliation & Disputes)
* `fetch_payment`: Retrieves detailed transaction failure reasons.
* `create_refund`: Triggers instant or standard refunds.

### 3.4 Settlements & Payouts (Ledger Reconciliation)
* `fetch_settlement_recon_details`: Queries bank settlement reconciliation logs.

---

## 4. How Our Software Plugs Into Agent Studio

To maintain enterprise-grade determinism while integrating cleanly with Agent Studio, our architecture relies on **Two Distinct Entry Points** and uses standard SDKs for execution, while reserving MCP for enterprise workspace integrations.

### 4.1 The Dual-Trigger Execution Flow

**Trigger A: System-Initiated (The Razorpay Webhook)**
1. **Ingestion:** A Razorpay Webhook (`payment.failed`) fires.
2. **Root Cause Analyzer:** Parses MCC and failure reason (e.g., AFA Limit Exceeded).
3. **State Machine Execution:** The deterministic engine calculates the optimal escalation step and uses the **Razorpay REST SDK** (Python/Node) to execute standard API calls (e.g., generating a payment link) and dispatches the initial WhatsApp outreach.

**Trigger B: User-Initiated (The WhatsApp Webhook)**
1. **Ingestion:** A customer replies on WhatsApp ("I get paid on Friday, can I pay half now?"). A webhook from our CPaaS provider hits our backend.
2. **Intent Parsing:** The **Semantic Intent Handler (LLM Brain)** parses this natural language into a strict JSON payload:
   ```json
   {
     "intent": "PARTIAL_PAYMENT_REQUEST",
     "confidence": 0.96,
     "extracted_amount": 2500,
     "promise_date": "2026-09-05"
   }
   ```
3. **State Machine Validation:** The **Zero-Hallucination State Machine** checks business logic:
   * Is ₹2,500 within merchant partial payment thresholds? (Yes)
   * Is it between 9:00 AM and 6:00 PM IST? (RBI Mandate check)
4. **Execution:** The state machine directly uses the Razorpay REST SDK to void the old invoice and create a new UPI payment link for ₹2,500, sending it back to the user via WhatsApp.

### 4.2 The MCP Workspace Integration

While our backend uses REST for determinism, we package our **Zero-Hallucination State Machine** as a custom MCP Tool. This allows enterprise merchants using Claude Enterprise/Desktop to natively interact with our agent:
* **Prompt:** *"Claude, escalate the failed payment for Invoice INV-8842 using the strict NBFC compliance protocols."*
* **Execution:** Claude routes this intent through the MCP server to our RegTech State Machine, ensuring the compliance wrapper is respected even when triggered by a human operator in an AI workspace.

---

## 5. Key Competitive Differentiators (Our Moat vs Agent Studio Defaults)

| Dimension | Default Agent Studio Behavior | Our Extension (Separation of Powers) |
|---|---|---|
| **Enterprise Auditability** | Relies on LLM conversation histories and dynamic guardrails. | **100% Deterministic Compliance Proofs:** Hardcoded state transitions provide perfect audit trails for RegTech liability (proving TRAI 1600-series and RBI 9 AM-6 PM compliance). |
| **Execution Saftey** | LLM orchestrates and triggers tools dynamically. | **Air-gapped Separation of Powers:** LLM only parses intent; deterministic Python/Node state machine executes the final API calls. |
| **Partial Payments** | Standard retries for full invoice amount. | **Dynamic Invoice Splitter:** Mid-chat invoice voiding & UPI deep-link generation for negotiated partial amounts. |
| **Offline Reconciliation** | Relies on manual merchant queries via dashboard. | **Real-Time Ledger Reconciliation:** Automatically checks NEFT/RTGS settlement logs when a customer claims `ALREADY_PAID`. |

---

## 6. Conclusion for Hackathon Pitch

By deconstructing the Agent Studio architecture, we position our project as the ultimate **Enterprise RegTech Extension**. 

We are not competing with Agent Studio; we are augmenting it. We use the speed and reliability of the Razorpay REST SDKs for backend execution while providing a deterministically safe, auditable state machine that highly regulated industries (Lending, NBFCs) demand before deploying AI into production.
