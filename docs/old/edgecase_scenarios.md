# AI Recovery Agent: Edge-Case Scenarios

While our `normal_scenarios.md` covers the standard "happy paths" of payment recovery, a production-grade AI agent proves its worth in how it handles messy human edge cases. 

This document outlines the complex, high-risk scenarios that our software handles seamlessly, proving our "Zero-Hallucination" and "Separation of Powers" architecture.

---

### Edge Case 1: The "Legal Threat" Dispute (B2B/High-Value)
*   **The Situation:** A corporate client receives a Net-30 invoice reminder for ₹5,00,000. They are furious about a missed deliverable and reply on WhatsApp: *"Stop messaging us. We are not paying this until the bugs are fixed. We are looping in our lawyers."*
*   **The Trap (How competitors fail):** A standard cron job will ignore the message and blindly send a "Final Warning: Pay in 3 days" email on Day 3, escalating a solvable dispute into a lawsuit.
*   **Our Solution:** 
    *   **LLM Action:** Parses the text and outputs `{"intent": "LEGAL_DISPUTE", "sentiment": "ANGRY"}`.
    *   **State Machine Action:** Triggers the Air-Gap stopping rule. Immediately changes the invoice status to `FROZEN`. Halts all outbound automated communications and sends an emergency Slack alert with the chat log to the human Account Manager.

### Edge Case 2: The "Already Paid" Ledger Conflict
*   **The Situation:** A user receives a Day 3 Dunning SMS and replies: *"What are you talking about? I paid this yesterday via NEFT!"*
*   **The Trap (How competitors fail):** An offline notification tool won't know the difference and continues demanding payment, severely damaging customer trust.
*   **Our Solution:**
    *   **LLM Action:** Parses `{"intent": "ALREADY_PAID"}`.
    *   **State Machine Action:** Temporarily pauses the sequence. The backend executes a real-time `GET` request to the Razorpay/ERP ledger to look for manual un-reconciled NEFT transfers. 
    *   **Resolution:** If verified, the agent replies: *"You are correct, we received the NEFT. We have closed this invoice. Apologies for the confusion!"* If not verified, it politely asks: *"Could you share the 12-digit UTR transaction number so I can track it down for you?"*

### Edge Case 3: The "Double Debit Fear" (UPI Timeout)
*   **The Situation:** A user attempts to pay via a dynamically generated UPI link. The NPCI switch times out. The money leaves their bank, but the payment shows as "Failed." The panicked user texts back: *"My money was deducted but it says failed! Don't charge me again!"*
*   **The Trap (How competitors fail):** A basic bot continues to ask them to "retry payment," causing the user to panic and initiate a chargeback with their bank.
*   **Our Solution:**
    *   **LLM Action:** Parses `{"intent": "DOUBLE_DEBIT_FEAR"}`.
    *   **State Machine Action:** Pauses the dunning sequence. Immediately replies with reassuring, compliant context: *"Please don't worry. This is a standard bank timeout. Your money is safe. If the payment doesn't settle with us, your bank will automatically refund it within 5-7 working days. We will pause all reminders while we wait for the bank's final status."*

### Edge Case 4: The Partial Payment Negotiation
*   **The Situation:** A freelancer owes ₹15,000 for a SaaS tool. They reply on WhatsApp: *"I don't have ₹15,000 today. Can I pay ₹5,000 now to keep my account active and pay the rest next week?"*
*   **The Trap (How competitors fail):** Baremetrics and ChurnBuster cannot split invoices mid-flight. They demand the full ₹15,000 or suspend the account.
*   **Our Solution:**
    *   **LLM Action:** Parses `{"intent": "PARTIAL_PAYMENT_REQUEST", "offered_amount": 5000}`.
    *   **State Machine Action:** The backend evaluates the merchant's predefined rule engine (e.g., *Is a 33% partial payment acceptable for this tier?*). If yes, the agent dynamically generates a brand new Razorpay Payment Link for exactly ₹5,000 and drops it in the chat, scheduling a reminder for the remaining ₹10,000 next week.

### Edge Case 5: The "WhatsApp Blocked" (DND Trap)
*   **The Situation:** The agent attempts to send a Day 3 WhatsApp message, but the user has strict privacy settings or has blocked the Business Account. The webhook returns a `message_undelivered` error.
*   **The Trap (How competitors fail):** The system marks it as "message sent" and blindly assumes the user is ignoring them.
*   **Our Solution:**
    *   **LLM Action:** N/A (No text to parse).
    *   **State Machine Action:** Detects the delivery failure webhook. Instantly triggers a channel switch protocol, initiating an automated AI-synthesized Hinglish Voice call to bypass the text block and reach the user audibly.
