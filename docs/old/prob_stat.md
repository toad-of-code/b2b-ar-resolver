# 📄 Track 3: AI Revenue Recovery Master Blueprint

## 1. Executive Summary & Core Concept

**Mission:** Build an autonomous agent that detects revenue at risk (e.g., payment failures or subscription halting), determines the correct root cause, and executes a bounded, compliant workflow to recover the funds.

## 2. Strategic Scorecard & Market Evaluation

*Total Score: 50 / 60*

* **Contrarian Appeal (7.0/10):** Moderate competition. Many teams will default to basic email blasts, leaving room to stand out with a truly agentic approach.
* **Competitive Vacuum (7.5/10):** While basic dunning software exists, unified multi-channel AI payment recovery is highly fragmented and leaves a massive commercial gap.
* **Market Demand (9.5/10):** Massive and immediate ROI. Proving "$X recovered" is an unambiguous, winning metric for businesses facing margin erosion.
* **Tool Accessibility (8.5/10):** Razorpay test APIs, webhooks, and open-source frameworks make this highly feasible to build within a sprint.
* **Domain Knowledge Ease (8.5/10):** The business logic is highly intuitive compared to heavy accounting or tax-line reconciliation tracks.
* **Demoability (9.0/10):** Extremely visual. It natively supports a dashboard showing a ticking "revenue recovered" metric alongside simulated live triggers (WhatsApp/email).

## 3. Domain Knowledge Requirements

To make the agent function correctly, the underlying logic must understand specific domain realities:

### 3.1 Payment Failure Taxonomy

The system must accurately differentiate failure types to choose the correct recovery strategy.

**By Source (Razorpay API `source` field):**

| Source | Meaning | Agent Action |
|---|---|---|
| `customer` | User error — wrong OTP, insufficient funds, cancelled payment | Prompt user to retry or update payment method |
| `business` | Invalid integration request — missing fields, method not enabled | Flag to merchant for integration fix (no user contact) |
| `gateway` | Bank/gateway transient error or downtime | Auto-retry with exponential backoff |
| `razorpay` | Internal Razorpay error | Retry after delay; escalate to support if persistent |

**By Decline Type:**

* *Soft Declines:* Temporary issues that warrant automated retries:
  * `insufficient_funds` — retry timed to paydays or after 24–48h
  * `gateway_technical_error` — retry with backoff (gateway downtime)
  * `payment_timed_out` — user may have lost connection; re-send payment link
  * `authentication_failed` — OTP issues; prompt user to retry with clear instructions

* *Hard Declines:* Permanent issues requiring user action (do NOT keep retrying):
  * `card_declined` — bank refused; ask user for a new payment method
  * `bank_account_invalid` / `bank_account_validation_failed` — account closed/inactive
  * `bank_not_enabled` — payment method not supported; suggest alternative (e.g., UPI)

### 3.2 India-Specific: UPI Mandate & NACH/e-Mandate Failures

UPI autopay and NACH mandates have their own failure taxonomy that Western tools don't handle:

**Common UPI/NACH Failure Reasons:**

| Code | Meaning | Recovery Strategy |
|---|---|---|
| 01 | Account Closed | Hard decline — request new payment method |
| 02 | No Such Account | Hard decline — request new account details |
| 04 | Insufficient Balance | Soft decline — retry timed to payday |
| 06 | Payment Stopped by Drawer | User-initiated stop — pause sequence, seek intent |
| 14 | Mandate Expired | Request mandate re-registration |
| 53 | Account Inoperative | Hard decline — request alternate account |
| 61 | Mandate Cancelled | User-initiated — pause, investigate intent before re-contact |
| 68 | Account Blocked/Frozen | Hard decline — escalate to human support |

**e-Mandate Registration Failures (AP codes):**
* `AP10` — Amount exceeds e-mandate limit → suggest lowering plan or splitting payments
* `AP11` — Authentication failure → guide user through re-registration with correct details

### 3.3 Dunning Cadences

Understanding standard escalation etiquette to balance recovery with customer satisfaction:

**Recommended Cadence (10–28 day window):**

| Day | Action | Channel | Tone |
|---|---|---|---|
| Day 0 | Immediate notification + auto-retry | Email / SMS | Friendly heads-up, "just letting you know" |
| Day 1–2 | Smart retry (timed to payday/fund availability) | Silent (no user contact) | — |
| Day 3–4 | First follow-up + second retry | WhatsApp / SMS | Helpful, include one-click payment link |
| Day 7 | Escalation notice + third retry | WhatsApp + Email | Direct, mention upcoming suspension date |
| Day 14 | Final warning | WhatsApp / Voice call | Urgent, clear deadline |
| Day 21–28 | Account suspension / human handoff | Human agent or AI voice bot | Firm but professional |

**Critical Rules:**
* **Soft declines:** Use silent retries first (Days 0–2) before contacting the user — don't alarm them over a temporary glitch
* **Hard declines:** Skip retries entirely, contact user immediately with alternate payment options
* **User opt-out:** Immediately halt all contact upon opt-out signal — no exceptions
* **Promise-to-pay:** Pause the sequence and schedule follow-up for the promised date

**B2B Invoice Aging Buckets (Long-Term Dunning):**
For larger B2B transactions, the cadence operates on longer "aging buckets" rather than a 28-day cycle:
* **0–30 Days Overdue:** Soft reminders, usually handled via automated email/WhatsApp to the billing contact.
* **31–60 Days Overdue:** Escalation to Account Managers. The AI pauses automated generic outreach and drafts a customized context-aware summary for the human sales rep.
* **61–90 Days Overdue:** Service restriction warnings and legal/collections handoff. AI generates the audit trail of all previous communication to prove the debt is valid before human legal escalation.

### 3.4 Pre-Dunning (Invisible Recovery)

Prevent failures before they happen:

* **Card Expiry Alerts:** Notify users 14–30 days before their card expires with a frictionless update link
* **Account Updater:** Automatically update expired/reissued card details in the background (via payment processor)
* **Mandate Renewal Reminders:** For UPI/NACH mandates nearing expiry, proactively prompt re-registration
* **Pre-Debit Notifications:** Required by RBI for UPI mandates — send 24h before scheduled debit to ensure user awareness and fund availability

## 4. Engineering & Judging Criteria Alignment

This track directly addresses the strict bar set by hackathon judges:

* **Problem Taste:** Tackles a concrete, revenue-critical problem with explicit stopping rules, scoring highly over trivial "toy" agents.
* **Build Quality (Trust):** Demonstrates a complete, trustworthy loop: Detect Degradation → Diagnose Root Cause → Execute Bounded Intervention → Generate Audit Trail.
* **AI Judgment:** Shows architectural restraint by using deterministic state machines for retries and timing, reserving AI solely for intent handling.
* **Failure Recovery:** Provides native opportunities to build self-correcting loops (e.g., if a user replies "I already paid," the agent checks the database to verify rather than blindly continuing the sequence).

## 5. Traps & Failure Points

* **The "Harassment" Loop (Stopping Rule Failure):**
  * **The Trap:** Letting a goal-oriented AI agent freely determine how and when to contact users. It ends up spamming users across WhatsApp, Email, and SMS multiple times a day because its only goal is "get the payment."
  * **Why it fails the bar:** Violates **Build quality ("would you trust it")**. An agent that spams users without hardcoded stopping rules is fundamentally untrustworthy for enterprise brand safety.
  * **The Fix:** Implement hardcoded state-machine boundaries that the LLM cannot override. If the LLM intent parser detects an "opt-out", "dispute", or "promise-to-pay", the deterministic state machine must immediately halt the automated cadence and enforce a strict cooldown.

* **Tone-Deaf Interventions (Diagnosis Failure):**
  * **The Trap:** Using a one-size-fits-all recovery message. The agent detects a failure and blindly texts a customer asking them to "retry your payment" when the root cause was actually a permanently blocked card.
  * **Why it fails the bar:** Violates **Failure recovery ("what broke, and what you did about it")**. Asking a user to retry a fundamentally blocked card proves the agent didn't understand what actually broke or how to properly resolve it.
  * **The Fix:** Map the recovery action directly to the Razorpay error taxonomy. For a `card_declined` (hard decline), the agent must actively request a *new* payment method or suggest switching to UPI AutoPay, rather than blindly asking for a retry.

* **The "Ghost" Audit Trail (Explainability Failure):**
  * **The Trap:** Relying entirely on raw LLM conversation history (like a ChatGPT chat log) as your system of record for why a recovery action was taken.
  * **Why it fails the bar:** Violates **AI judgment ("where you chose not to use one")** and **Build quality ("is it structured")**. Relying on raw LLM chat logs instead of a structured, deterministic audit trail means you used AI where a traditional structured database log was required.
  * **The Fix:** Build a deterministic logging layer. Every time the LLM parses an intent or the state machine triggers a retry, it must emit a structured log (e.g., `[TIMESTAMP] Action: PAUSE_SEQUENCE | Reason: PROMISE_TO_PAY_DETECTED`). Display this log feed in your React dashboard.

* **Stopping at "Notification" instead of "Recovery" (Loop-Closure Failure):**
  * **The Trap:** Building a glorified notification bot. Your agent detects a failed payment and sends a WhatsApp message with a payment link, and the demo ends there.
  * **Why it fails the bar:** Violates **Problem taste ("did you pick something that actually matters")**. Sending a notification doesn't matter; *closing the loop and recovering the money* matters.
  * **The Fix:** You must build a Mock User/Environment. You need a secondary script or synthetic environment that reacts to the agent. For example, if the agent sends a WhatsApp link, the mock environment simulates the user clicking it and paying, triggering a webhook that tells your agent the money was recovered, allowing the agent to mark the invoice as "Closed."

## 6. Competitive Landscape

* **Builder Rivals:** Intermediate-to-expert hackathon teams frequently under-engineer this problem, defaulting to basic, deterministic email drip campaigns ("glorified cron jobs").
* **Your Edge:** You can outmaneuver rivals by deploying automated routing that dynamically selects recovery channels based on root-cause analysis, and by utilizing a state machine to actively listen for user intent.
* **Specific Sub-Directions:** To focus the MVP, choose one specific application:
* B2B invoice aging escalation
* Failed-subscription recovery
* B2B receivables chaser
* Mandate retry sequencer
* Hinglish voice recovery
* Promise-to-pay tracker

Note: Is it possible to have them all together?
Ans: We are going to implement all.
