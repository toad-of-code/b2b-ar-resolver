# 📄 Track 3: AI Revenue Recovery Master Blueprint (v2 - B2B Focus)

## 1. Executive Summary & Core Concept

**Mission:** Build an autonomous **B2B Collections and Accounts Receivable Agent**. This agent operates natively on Razorpay to detect revenue at risk—specifically overdue B2B invoices and failed B2B SaaS mandates. It determines the root cause of the delay, negotiates with corporate finance teams, and executes a bounded, compliant workflow to recover funds or seamlessly escalate to human Account Managers.

## 2. Strategic Scorecard & Market Evaluation

*Total Score: 50 / 60*

* **Contrarian Appeal (7.0/10):** High. While most competitors build B2C notification bots (cart abandonment), enterprise B2B collections is a massive, underserved problem requiring strict compliance and human escalation paths.
* **Competitive Vacuum (7.5/10):** Razorpay Agent Studio currently lacks a native B2B Accounts Receivable agent. We fill this exact commercial gap.
* **Market Demand (9.5/10):** Massive ROI. Automating AR reduces Days Sales Outstanding (DSO) and directly accelerates corporate cash flow.
* **Tool Accessibility (8.5/10):** Razorpay MCP, webhooks, and the `transitions` state machine make this highly feasible to build securely.
* **Domain Knowledge Ease (8.5/10):** The B2B dunning cadence (Net-30/60/90) and mandate retry logic are structured and well-documented.
* **Demoability (9.0/10):** Extremely visual dashboard showing "$X AR Recovered" alongside a simulated live Slack escalation and WhatsApp negotiation.

## 3. Domain Knowledge Requirements (The Dual Engine)

To function correctly in a B2B environment, the agent operates via a **Dual Engine** approach:

### Engine A: The High-Value Invoice Escalator
For traditional Net-30/60/90 invoices.

**Invoice Delinquency Taxonomy:**
| Reason | Agent Action |
|---|---|
| Cashflow Delay / Promise to Pay | Extract date, pause sequence, schedule reminder. |
| Missing Purchase Order (PO) | Request PO number, pause sequence, route to Account Manager to reissue invoice. |
| Entity / Tax (TDS) Dispute | Hard lock sequence. Escalate immediately to human sales rep. |
| Ledger Conflict ("Already Paid") | Perform real-time check against Razorpay offline NEFT/RTGS settlements. |
| Payment Method Constraint | Generate a Razorpay Smart Collect Virtual Account for immediate RTGS wire transfer. |

**B2B Dunning Cadence (Net-Terms):**
* **Day -3 (Pre-Dunning):** Friendly email reminder with payment links and upcoming due date.
* **Day +1 to +15 (Soft Collections):** Automated email/WhatsApp reminders. Goal is frictionless payment.
* **Day +16 to +45 (Firm Collections):** Automated generation of Key Facts Statements (KFS) including late penal charges. Introduction of Hinglish Voice fallback if emails are ignored.
* **Day +60 (Escalation):** Automated Slack/Email to the human Account Manager with a full LLM-generated audit summary of the communication history.

### Engine B: The SaaS Mandate Sequencer
For automated recurring retainers and B2B SaaS subscriptions (e-Mandates, Corporate Cards).

**Mandate Failure Strategy:**
* **AFA Limit Breach (Over ₹50,000 for Simplified B2B Mandates):** Immediately ping the billing admin via WhatsApp with a 1-click Razorpay payment link to clear the outstanding amount and re-authorize the mandate.
* **Insufficient Funds (Soft Decline):** Silent retry timed to corporate banking hours.
* **Mandate Cancelled / Expired:** Generate a new Razorpay e-Mandate registration link via MCP and send to the client.

## 4. Engineering & Judging Criteria Alignment

* **Problem Taste:** Tackles a concrete, revenue-critical problem (B2B DSO and SaaS churn) with explicit stopping rules, scoring highly over trivial consumer bots.
* **Build Quality (Trust):** Demonstrates a trustworthy loop: Detect Delinquency → Parse Corporate Intent → Execute Bounded Intervention → Generate Audit Trail.
* **AI Judgment:** Shows restraint by using deterministic state machines for RegTech compliance, reserving AI solely for unstructured intent parsing (e.g., reading a CFO's email reply).

## 5. Traps & Failure Points

* **The "Hallucination on Execution" Trap:** Letting an LLM decide when to threaten a corporate client. 
  * *The Fix:* "Separation of Powers". The LLM only parses intent (`PROMISE_TO_PAY`, `DISPUTE`). A Python state machine executes the actual webhook/API calls.
* **The "Spamming the CFO" Trap:** Blindly continuing an automated sequence when a client has already raised a valid dispute.
  * *The Fix:* Hard stopping rules. If the LLM detects a dispute, the agent freezes the profile and escalates to Slack.
* **The "Wrong Channel" Trap:** Assuming B2B clients will pay a ₹5,00,000 invoice via a credit card link on WhatsApp.
  * *The Fix:* The agent must be able to generate Smart Collect Virtual Accounts dynamically so the client's finance team can run an offline RTGS transfer.
