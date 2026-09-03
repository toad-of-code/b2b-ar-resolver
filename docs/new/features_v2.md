# Core Feature Specifications (v2 - B2B Focus)

This document outlines the explicit features of our AI B2B Collections & Accounts Receivable Agent. It focuses on the 5 core pillars of the product, engineered to plug the enterprise gaps in Razorpay's Agent Studio.

---

### 1. The Separation of Powers RegTech State Machine (The Glue)
*   **Detailed Implementation:** A strict "Brain vs. Brawn" architecture. The LLM (Brain) parses natural language into JSON. A deterministic Python/Node state machine (Brawn) handles all execution using Razorpay REST SDKs and the MCP Server. 
*   **Reason to add:** Neutralizes LLM hallucinations on execution. Guarantees 100% compliance with RBI (e.g., 9 AM-6 PM contact windows) and TRAI rules, providing enterprise finance officers with a mathematically sound, fully auditable recovery sequence.

### 2. High-Value B2B Collections Agent (Invoice Aging & Escalation)
*   **Detailed Implementation:** A timed escalation engine that governs outreach over a Net-30/60/90 day cycle. If automated collections fail, or if a high-value dispute is detected, it triggers an automated Slack/Email alert to the human Account Manager, attaching a complete LLM-summarized audit trail of the negotiation.
*   **Reason to add:** Proves the system can handle complex corporate billing relationships, rather than treating every failure like a consumer Netflix subscription.

### 3. B2B SaaS Mandate Retry Sequencer
*   **Detailed Implementation:** An intelligent retry engine for recurring B2B subscriptions (e-NACH, e-Mandates, Corporate Cards). It enforces RBI AFA (Additional Factor of Authentication) limits (e.g., ₹15k/₹100k). If a mandate fails due to limits or expiry, it automatically uses the Razorpay MCP Server to generate and send a fresh e-Mandate registration link to the billing admin.
*   **Reason to add:** Addresses the automated, recurring revenue side of B2B SaaS, preventing involuntary churn caused by compliance or gateway errors.

### 4. Omnichannel Hinglish Voice Recovery
*   **Detailed Implementation:** In B2B, email is primary. If the corporate billing contact ignores 3 automated emails, the state machine triggers a channel switch. It uses the Twilio/Exotel API to dispatch an AI-synthesized Hinglish voice call to the listed phone number to politely request payment status or offer assistance.
*   **Reason to add:** Bypasses "ignored email" fatigue and WhatsApp DND blocks. Proves the agent is truly omnichannel and deeply localized for the Indian B2B market.

### 5. Semantic Promise-to-Pay Tracker (Intent Handler)
*   **Detailed Implementation:** Processes unstructured replies from corporate finance teams (e.g., *"Our payout cycle is on the 15th"*). The LLM extracts the exact intent and date, outputting structured JSON. The State Machine immediately pauses all dunning and schedules a precise follow-up ping on the promised date.
*   **Reason to add:** Handles the most common human exception in B2B collections, showcasing high-level "AI Judgment" by knowing exactly when to stop and wait.

### 6. Smart Collect & Ledger Reconciliation Engine
*   **Detailed Implementation:** When a client demands to pay via wire transfer, the agent generates a Razorpay Smart Collect Virtual Account on the fly. If a client replies *"Already Paid via NEFT"*, the agent executes a real-time check against Razorpay's offline settlement logs to verify before continuing dunning.
*   **Reason to add:** Handles the reality of B2B payments, which often happen offline via RTGS/NEFT rather than through standard credit card payment links.

### 7. Dynamic Invoice Splitter (Partial Payments)
*   **Detailed Implementation:** When a client offers a partial payment (*"Can we clear 50% now and the rest next month?"*), the state machine evaluates merchant thresholds. If approved, it dynamically voids the original invoice and generates a brand new Razorpay Payment Link for the negotiated amount mid-chat.
*   **Reason to add:** Captures partial revenue that traditional "dumb" dunning software misses because legacy tools cannot split invoices mid-flight.

### 8. Dynamic Penal Charge & KFS Generator
*   **Detailed Implementation:** When generating a payment link for a severely overdue invoice (e.g., Net-60), the backend calculates a flat, transparent "Penal Charge". It drops a mini Key Facts Statement (KFS) in the chat/email detailing the principal and penalty breakdown.
*   **Reason to add:** Directly complies with RBI NBFC Responsible Business Conduct directions, which prohibit capitalizing penal interest and mandate clear disclosures.

### 9. The "AR Disconnect" Resolver (Dispute Handling)
*   **Detailed Implementation:** Explicitly trains the LLM Intent Parser to look for administrative friction (e.g., `MISSING_PO_NUMBER` or `TDS_DISPUTE`). When detected, the agent immediately pauses dunning and routes the exact missing information required to the human Account Manager.
*   **Reason to add:** In B2B, invoices often stall due to administrative discrepancies rather than a lack of funds. This proves our AI has the judgment to clear roadblocks instead of blindly sending payment links.

### 10. Multi-Stakeholder Routing (Invoice Forwarding)
*   **Detailed Implementation:** B2B billing is rarely a 1-to-1 conversation. If the recipient replies *"Please send this to accounts@acmecorp.com for processing"*, the LLM extracts the new email entity (`PAYMENT_CONTACT_UPDATE`), updates the target in the State Machine, and automatically forwards the payment links to the correct department.
*   **Reason to add:** Shows a deep, native understanding of enterprise workflows, distinguishing our agent from basic B2C subscription chasers.
