# Core Feature Specifications

This document outlines the explicit features we will build into the AI Revenue Recovery Agent. Because we are opting to build a "Unified Router" that handles all use-cases (from Subscription Failures to B2B Invoices), the platform requires a robust set of modular features.

Each feature is explicitly mapped to a strategic flaw in our competitors or a specific judging criteria requirement.

---

### 1. Intelligent Root Cause Analyzer & Central Router
*   **Detailed Implementation:** A webhook ingestion layer that listens for Razorpay events (`payment.failed`, `subscription.halted`). It parses the specific failure code (e.g., Soft Decline, Hard Decline, NACH `AP10`, or **AFA Limit Exceeded**) and dynamically routes the event to the correct recovery engine. It dynamically evaluates the Merchant Category Code (MCC) from the webhook to enforce the correct RBI limit (e.g., capping legally-timed retries at ₹15,000 for SaaS/Ecommerce, but allowing up to ₹1,00,000 for Mutual Funds/Insurance before routing to a manual OTP payment link).
*   **Reason to add:** Foundational layer to prevent "tone-deaf interventions." It enforces the golden rule of *Degradation → Root Cause → Action*, ensuring the agent never blindly asks a user to retry a permanently blocked card. *(Referenced in: `docs/prob_stat.md`, `docs/laws.md`)*

### 2. Pre-Dunning (Invisible Recovery) Engine
*   **Detailed Implementation:** Proactive background processes that execute *before* a failure occurs. Includes tracking card/mandate expiry dates to send 14-30 day frictionless update links, and sending RBI-mandated 24h pre-debit notifications for UPI AutoPay.
*   **Reason to add:** Expanding the scope from reactive recovery to proactive retention. Prevents involuntary churn before the gateway even registers a decline. *(Referenced in: `docs/prob_stat.md`)*

### 3. Semantic Intent Handler (The LLM Engine)
*   **Detailed Implementation:** Replaces standard "No-Reply" emails. Processes unstructured user replies across Email and WhatsApp. The LLM parses the natural language text and outputs a strict JSON object categorizing the intent (e.g., `{"intent": "PROMISE_TO_PAY", "extracted_date": "2026-09-15"}` or `{"intent": "DISPUTE"}`). Crucially, the in-chat `DISPUTE` handler acts as the automated **Grievance Redressal** mechanism mandated by the RBI E-Mandate framework for post-transaction notifications.
*   **Reason to add:** Solves the **Semantic Parsing Gap**. This transforms the platform from a legacy "Broadcast/Notification" tool (like Baremetrics or Outcraft AI) into a true bidirectional "Negotiation" agent while strictly satisfying RBI consumer protection rules. *(Referenced in: `docs/competitors_landscape.md`, `docs/laws.md`)*

### 4. Zero-Hallucination Legal State Machine (Separation of Powers)
*   **Detailed Implementation:** Implements a strict "Brain vs. Brawn" architecture. The LLM only parses text to JSON; it is physically air-gapped from execution. A deterministic Python/Node state machine executes the actual logic. If a user threatens legal action or opts out, the LLM outputs `{"intent": "OPT_OUT"}`, and the deterministic code triggers a hardcoded lock on the user's profile. Legally sensitive communications (like RBI 24h pre-debit notices) use static, pre-vetted HSM templates registered on the TRAI DLT platform, completely bypassing LLM generation.
*   **Reason to add:** Solves the **"Harassment Loop" trap** and completely eliminates the risk of legal hallucinations. Guarantees enterprise brand safety and proves to the judges that we have strict, compliant escalation rules that the AI cannot hallucinate past. *(Referenced in: `docs/prob_stat.md`, `docs/laws.md`)*

### 5. Automated Promise-to-Pay Tracker
*   **Detailed Implementation:** A dedicated sub-module of the state machine that handles `PROMISE_TO_PAY` intents. When the LLM extracts a date ("I'll pay on Friday"), this tracker automatically pauses all dunning, logs the date, and schedules a precise follow-up ping exactly on the promised date.
*   **Reason to add:** Handles the most common human exception in B2C and B2B collections, showcasing high-level "AI Judgment" by knowing exactly when to wait. *(Referenced in: `docs/scenarios.md`, `docs/prob_stat.md`)*

### 6. Compliant Dunning Cadence Engine (The Escalation Logic)
*   **Detailed Implementation:** A timed escalation engine that strictly governs the tone and channel of outreach over a 10-28 day window. Day 0 (Friendly Email) -> Day 3 (WhatsApp Link) -> Day 7 (Urgent WhatsApp) -> Day 14 (Voice Call/Suspension Warning). It enforces the RBI mandate of restricting all communications strictly between **9:00 AM and 6:00 PM**. Furthermore, all multi-day outreach is strictly routed as TRAI **Service Messages** by ensuring no promotional/upsell language is present, completely bypassing DND restrictions and 7-day consent limits.
*   **Reason to add:** Proves we understand standard escalation etiquette and compliant debt collection cadences, separating our tool from basic spam bots while ensuring strict TRAI UCC compliance. *(Referenced in: `docs/prob_stat.md`, `docs/laws.md`)*

### 7. India-Native Protocol Engine (Method Switching)
*   **Detailed Implementation:** Native understanding of NPCI and Razorpay mandate architecture. If a bank mandate fails, the agent doesn't just send a generic "update card" link. It can dynamically generate alternative payment rails *mid-conversation*, creating a Razorpay UPI AutoPay deep-link (`upi://pay?pa=...`) or a fresh e-mandate registration URL (using the revised 2026 NACH XML format) directly inside the chat.
*   **Reason to add:** Solves the **India-Native Protocol Gap**. This is our primary weapon against Western AI startups (Stuut/Redux) who only understand standard credit cards and Stripe logic. *(Referenced in: `docs/competitors_landscape.md`)*

### 8. Omnichannel Interface (WhatsApp + Hinglish Voice)
*   **Detailed Implementation:** Integrates with WhatsApp Business API as the primary negotiation channel (not just for HSM template blasts, but for two-way chat). Includes a fallback mechanism triggering an AI-synthesized Hinglish Voice call via Twilio/Exotel if the user ignores texts for 7 days. All AI voice calls are legally routed through the TRAI-mandated **1600 number series** specifically reserved for **Service and Transactional Communications** (never the 140 series for promotional calls). *(Note: Procurement of these 1600-series numbers is achieved by registering the business as a Principal Entity on a Telecom DLT platform, and mapping the assigned Entity ID to a CPaaS provider like Exotel/Twilio).*
*   **Reason to add:** Overcomes the "Language Barrier" and "Omnichannel Coverage" flaws of legacy tools. WhatsApp is the operating system of the Indian internet; forcing users to a web browser degrades conversion. *(Referenced in: `docs/competitors_landscape.md`, `docs/scenarios.md`, `docs/laws.md`)*

### 10. B2B Escalation & Aging Buckets
*   **Detailed Implementation:** Handles high-value, long-term invoicing (Net-30/60/90 terms). Integrates with Slack/Email to automatically alert human Account Managers when the LLM detects dispute intents or when an invoice crosses the 60-day aging bucket.
*   **Reason to add:** Solves the **B2B Escalation Gap**. Proves the system is robust enough to handle a ₹5,00,000 corporate dispute, rather than treating every failure like a ₹199 Netflix subscription glitch. *(Referenced in: `docs/prob_stat.md`, `docs/competitors_landscape.md`)*

### 11. Dynamic Penal Charge & KFS Generator
*   **Detailed Implementation:** When generating a payment link for a severely overdue invoice (e.g., B2B or lending), the backend calculates a flat, transparent "Penal Charge" (never compound "penal interest"). It automatically drops a mini Key Facts Statement (KFS) in the WhatsApp chat detailing the exact breakdown of the principal and the penalty before asking the user to pay.
*   **Reason to add:** Directly complies with the RBI NBFC Responsible Business Conduct directions, which strictly prohibit capitalizing penal interest and mandate clear KFS disclosures for late payments. *(Referenced in: `docs/laws.md`)*

### 12. Immutable Audit Trail & Recovery Dashboard
*   **Detailed Implementation:** A deterministic logging layer that records every LLM intent parsed, every state machine transition, and every outreach attempt. This is displayed on a React frontend dashboard proving exactly how much "measured money" was recovered per batch.
*   **Reason to add:** Directly satisfies the **Build Quality** and **Problem Taste** judging criteria. Solves the "Ghost Audit Trail" trap, proving to enterprise finance officers that the agent is fully explainable and trustworthy. *(Referenced in: `docs/prob_stat.md`)*

### 13. Real-Time Ledger Reconciliation Engine
*   **Detailed Implementation:** When the LLM parses an `ALREADY_PAID` intent, this module executes a real-time `GET` request to the merchant's ERP or Razorpay ledger to search for recent un-reconciled NEFT/RTGS transfers matching the user's details before aggressively continuing dunning.
*   **Reason to add:** Handles the "Already Paid" ledger conflict edge case, preventing the agent from blindly harassing users who have already settled their debt outside the automated system. *(Referenced in: `docs/edgecase_scenarios.md`)*

### 14. Dynamic Invoice Splitter (Partial Payments)
*   **Detailed Implementation:** When the LLM detects a `PARTIAL_PAYMENT_REQUEST`, this engine evaluates the merchant's predefined rule thresholds. If approved, it dynamically voids the original invoice and generates a brand new Razorpay Payment Link for the exact negotiated amount mid-chat.
*   **Reason to add:** Captures partial revenue that traditional dunning software misses because legacy tools cannot split invoices mid-flight. *(Referenced in: `docs/edgecase_scenarios.md`)*

### 15. Mock End-to-End Environment (The Demo Closer)
*   **Detailed Implementation:** A synthetic testing environment (built as a secondary script) that simulates a user clicking a WhatsApp link, completing the payment, and triggering a mock webhook back to our system to officially mark the invoice as "Closed".
*   **Reason to add:** Solves the **"Stopping at Notification" trap**. Proves to the judges that the loop actually closes and the money actually hits the bank account. *(Referenced in: `docs/prob_stat.md`)*

