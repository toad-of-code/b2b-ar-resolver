# AI Recovery Agent: Edge-Case Scenarios (v2 - B2B Focus)

This document outlines the complex, high-risk B2B edge cases that our software handles seamlessly, proving our "Zero-Hallucination" and "Separation of Powers" architecture.

---

### Edge Case 1: The "Legal Threat" (Freeze Automation)
*   **The Situation:** A corporate client receives a Net-60 invoice reminder. They are furious about a service outage and reply: *"Stop emailing us. We are not paying this until the SLAs are met. We are looping in our legal team."*
*   **The Trap (How competitors fail):** A standard cron job ignores the context and blindly sends a "Final Warning" on Day 65, escalating a solvable dispute into a lawsuit.
*   **Our Solution:** 
    *   **LLM Action:** Parses the text and outputs `{"intent": "LEGAL_THREAT", "sentiment": "SEVERE"}`.
    *   **State Machine Action:** Triggers the Air-Gap stopping rule. Immediately changes the invoice status to `FROZEN`. Halts all outbound automated communications and sends an emergency Slack alert with the chat log to the Account Manager and Legal team.

### Edge Case 2: The "Already Paid" Offline Ledger Conflict
*   **The Situation:** A client receives a Net-30 reminder and replies: *"What are you talking about? We wired this money via RTGS yesterday!"*
*   **The Trap (How competitors fail):** An offline notification bot doesn't know the difference and continues demanding payment, damaging trust with the Accounts Payable team.
*   **Our Solution:**
    *   **LLM Action:** Parses `{"intent": "ALREADY_PAID"}`.
    *   **State Machine Action:** Temporarily pauses the sequence. The backend executes a real-time `GET` request to Razorpay's Smart Collect / Settlement ledger to look for manual un-reconciled RTGS transfers matching the client's details.
    *   **Resolution:** If verified, the agent closes the invoice and replies apologizing for the overlap. If not verified, it politely asks: *"Could you share the UTR transaction number so our finance team can track it down for you?"*

### Edge Case 3: The "Wrong Entity" Tax Dispute
*   **The Situation:** The agent emails an invoice to a large conglomerate. The client replies: *"You billed this to Acme Global, but this software is used by Acme India. We cannot process this because the TDS (tax deduction) entity is wrong."*
*   **The Trap (How competitors fail):** The bot asks them to "retry payment", failing to understand the structural tax issue preventing the payment.
*   **Our Solution:**
    *   **LLM Action:** Parses `{"intent": "BILLING_ENTITY_DISPUTE", "entity_mentioned": "Acme India"}`.
    *   **State Machine Action:** Suspends the dunning cycle. Alerts the Account Manager that the invoice needs to be voided and reissued to the correct tax entity to comply with Indian TDS regulations.

### Edge Case 4: The Partial Payment Negotiation
*   **The Situation:** A mid-sized B2B client owes ₹50,000 for a SaaS tool but is facing a cash crunch. They reply: *"We don't have the full budget approved this month. Can we clear ₹25,000 now to keep the account active and pay the rest in 30 days?"*
*   **The Trap (How competitors fail):** Legacy tools cannot split invoices mid-flight. They demand the full ₹50,000 or suspend the account, causing involuntary churn.
*   **Our Solution:**
    *   **LLM Action:** Parses `{"intent": "PARTIAL_PAYMENT_REQUEST", "offered_amount": 25000}`.
    *   **State Machine Action:** Evaluates the merchant's predefined rule engine (*Is a 50% partial payment acceptable for this tier?*). If approved, the agent dynamically uses Razorpay MCP to void the original invoice and generate a brand new Payment Link for exactly ₹25,000 mid-chat, scheduling a reminder for the remaining balance.

### Edge Case 5: Email Ignored -> Channel Switch (Hinglish Voice)
*   **The Situation:** The agent sends automated Net-30, Net-45, and Net-60 emails to a small business owner, but they all go unread or ignored. 
*   **The Trap (How competitors fail):** The system marks it as "message sent" and assumes the client is churning, eventually handing it off to expensive third-party collection agencies.
*   **Our Solution:**
    *   **LLM Action:** N/A (No text to parse).
    *   **State Machine Action:** Detects that 3 consecutive emails have been ignored. Triggers the omnichannel protocol: it looks up the client's phone number and dispatches an AI-synthesized Hinglish Voice call (via Twilio/Exotel) to bypass the email inbox and reach them directly with a polite service reminder.
