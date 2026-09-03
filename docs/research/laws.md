# Laws Affecting Our B2B Collections Agent

This document contains **only** the laws, rules, and regulations that directly impact how our AI B2B Collections Agent operates. Each rule is tagged with the specific agent feature it constrains.

Irrelevant retail/consumer laws (e.g., gold lending, microfinance, FASTag, floating interest rates, property documents) have been removed. The original, unfiltered extraction is preserved in `docs/old/` for reference.

---

## 1. MSMED Act, 2006 — Delayed Payments (The Core B2B Law)
*Source: `MSMED2006.pdf` (Act No. 27 of 2006)*
*Feature Tags: `B2B Collections Agent`, `Dynamic Penal Charge Generator`, `Promise-to-Pay Tracker`*

This is the single most important law for our agent. It creates the statutory backbone for B2B invoice collections in India.

**Key Rules:**
- **The 45-Day Hard Cap (Section 15):** A buyer CANNOT delay payment to an MSME supplier beyond **45 days** from the date of acceptance (if there is a written agreement). Without a written agreement, the limit is **15 days**. Any contract clause exceeding 45 days is legally void. *(Source: MSMED2006.pdf, Section 15)*
  - **Agent Implementation:** Our State Machine uses this as the legal trigger for escalation. At Day +45, the agent auto-generates the penal charge calculation and begins firm collections.

- **Compound Interest at 3x Bank Rate (Section 16):** If a buyer fails to pay within the above limits, they are liable for **compound interest with monthly rests** at **three times the RBI Bank Rate**. This liability exists regardless of any agreement — the statutory right cannot be contracted away. *(Source: MSMED2006.pdf, Section 16)*
  - **Agent Implementation:** Our "Dynamic Penal Charge Generator" calculates this exact compound interest and drops a Key Facts Statement (KFS) into the chat/email at the Net-45 threshold.

- **Recovery via Facilitation Council (Section 18):** Disputes can be referred to the **Micro and Small Enterprises Facilitation Council (MSEFC)** for conciliation and arbitration. Must be resolved within **90 days**. *(Source: MSMED2006.pdf, Section 18)*
  - **Agent Implementation:** When the State Machine escalates to a human Account Manager at Net-60+, the audit trail it generates serves as the evidence package for an MSEFC filing.

- **75% Deposit to Appeal (Section 19):** A buyer cannot appeal an MSEFC award in court **unless they deposit 75% of the awarded amount** first. *(Source: MSMED2006.pdf, Section 19)*

- **Income Tax Disallowance — Section 43B(h):** Payments made to MSMEs beyond the statutory limit are **NOT tax-deductible** for the buyer until actually paid. Buyers must also disclose outstanding MSME dues in their **annual audited accounts**. *(Source: Income Tax Act, Section 43B(h))*
  - **Agent Implementation:** Our penal charge notification explicitly warns the corporate client of their tax liability under 43B(h), adding financial urgency beyond just the interest penalty.

---

## 2. RBI E-Mandate Framework, 2026
*Source: `Digital Payments – E-mandate Framework, 2026.pdf` (Ref: RBI/DPSS/2026-27/396)*
*Feature Tags: `Mandate Retry Sequencer`, `B2B SaaS Subscriptions`*

Governs recurring B2B SaaS subscription payments via e-Mandates and UPI AutoPay.

**Key Rules:**
- **24-Hour Pre-Debit Notification (Section 6):** The issuer must send a notification to the corporate client **at least 24 hours before** the auto-debit. It must state: merchant name, amount, date/time, mandate reference, and reason. The client must be given an option to **opt-out** of the specific transaction or the entire mandate. *(Source: Digital Payments – E-mandate Framework, 2026.pdf)*
  - **Agent Implementation:** Our Mandate Retry Sequencer sends the pre-debit notification exactly 24 hours before the scheduled retry, complying with this rule.

- **AFA Limits (Section 8):**
  - General recurring transactions: **up to ₹15,000** without AFA.
  - Insurance/MF/Credit Card payments: **up to ₹1,00,000** without AFA.
  - Above these limits, each transaction requires explicit AFA (OTP). *(Source: Digital Payments – E-mandate Framework, 2026.pdf)*
  - **Agent Implementation:** When a B2B SaaS mandate fails due to an AFA limit breach, our agent recognizes it cannot silently retry and instead sends the billing admin a 1-click Razorpay payment link.

- **Mandate Withdrawal Rights (Section 4b & 4e):** Customers can modify or withdraw an e-mandate at any point. Modification/withdrawal requires AFA validation. No charges can be levied for e-mandate creation, modification, or withdrawal. *(Source: Digital Payments – E-mandate Framework, 2026.pdf)*
  - **Agent Implementation:** If a mandate is cancelled/expired, our agent generates a new Razorpay e-Mandate registration link via MCP instead of attempting to retry the dead mandate.

- **Post-Transaction Notification (Section 7):** A post-debit notification is mandatory and must include grievance redressal details. *(Source: Digital Payments – E-mandate Framework, 2026.pdf)*

---

## 3. NPCI / NACH Directives
*Sources: `NACH-003-FY-26-27`, `NACH-OC001-FY26-27`, `NACH-OC002-FY26-27`*
*Feature Tags: `Mandate Retry Sequencer`, `Ledger Reconciliation`*

Governs NACH mandates used for recurring B2B debits and settlement confirmation.

**Key Rules:**
- **₹50,000 Simplified Mandate Limit (NACH/003/2026-27):** The limit for registering mandates via simplified authentication (Aadhaar/PAN/Customer ID) has been revised from ₹15,000 to **₹50,000**. Effective July 01, 2026. *(Source: NACH-003-FY-26-27)*
  - **Agent Implementation:** Our State Machine uses ₹50,000 as the threshold for B2B simplified mandates. Above this, full AFA-based registration is required.

- **Settlement on Realization, Not Presentation (NACH/002/2026-27):** Financial settlement is now effected **only after positive confirmation** from the destination bank, not at the presentation stage. Transactions with negative confirmation are excluded from settlement. *(Source: NACH-OC002-FY26-27)*
  - **Agent Implementation:** Our Ledger Reconciliation Engine relies on this "settlement on realization" model to verify if an offline RTGS/NEFT payment has actually cleared before marking an invoice as paid.

- **Mandate Form Update Deadline (NACH/001/2026-27):** All NACH members must adopt the revised mandate form and XML format. Legacy formats deprecated after **September 30, 2026**. *(Source: NACH-OC001-FY26-27)*

---

## 4. TRAI Telecom Commercial Communications Regulations
*Sources: `Regulation_12022025.pdf`, `Draft_CP_13032026_0.pdf`*
*Feature Tags: `Hinglish Voice Recovery`, `WhatsApp Outreach`, `State Machine Stopping Rules`*

Governs all automated outbound communications (WhatsApp, SMS, Voice calls) sent by our agent.

**Key Rules:**
- **Message Classification:**
  - *Transactional:* Only within **30 minutes** of a customer-initiated transaction (e.g., OTPs).
  - *Service:* Beyond 30 minutes (e.g., payment reminders). Cannot contain promotional content.
  - Any commercial communication mixed with promotional content defaults to **Promotional** (subject to DND blocking). *(Source: Regulation_12022025.pdf)*
  - **Agent Implementation:** All our outbound payment reminders are classified as "Service" messages. Our templates are strictly non-promotional and registered on the DLT platform.

- **Consent Validity:**
  - *Inferred Consent* (from an active contract/invoice relationship) is valid for the duration of the contract.
  - *Explicit Consent* for a transaction is valid for a maximum of **7 days**. *(Source: Regulation_12022025.pdf)*
  - **Agent Implementation:** Our dunning cadence operates under "Inferred Consent" since there is an active B2B commercial relationship (outstanding invoice). The consent is valid until the invoice is settled.

- **1600-Series for Robo-Calls:** Service and Transactional robo-calls must be routed through the **1600 series**. Promotional robo-calls use the 140-series. *(Source: Regulation_12022025.pdf & Draft_CP_13032026_0.pdf)*
  - **Agent Implementation:** Our Hinglish Voice Recovery calls are routed exclusively through the authorized 1600 series as they are transactional service calls.

- **DLT Template Registration:** All outbound automated messages (SMS/WhatsApp) must use static templates registered on the **DLT (Distributed Ledger Technology)** platform. The LLM must NEVER generate free-form outbound text. *(Source: Regulation_12022025.pdf)*
  - **Agent Implementation:** The LLM only parses *incoming* text. All outbound messages use hardcoded, pre-vetted HSM templates. This is the core "Separation of Powers" enforcement.

- **Complaint Threshold:** An investigation is triggered if a sender exceeds **5 complaints within the last 10 days**. *(Source: Regulation_12022025.pdf)*
  - **Agent Implementation:** Our State Machine enforces hard stopping rules (opt-out, dispute detection) to ensure we never approach this threshold.

- **Penalties for UTM (Unregistered Telemarketer):**
  - First Violation: Outgoing services barred for **15 days**.
  - Second Violation: All telecom resources disconnected for **1 year** and blacklisted. *(Source: Regulation_12022025.pdf)*

---

## 5. RBI NBFC Responsible Business Conduct Directions, 2025 (B2B-Relevant Extracts)
*Source: `Reserve Bank of India (Non-Banking Financial Companies – Responsible Business Conduct) Directions, 2025.pdf`*
*Feature Tags: `Dynamic Penal Charge Generator`, `Hinglish Voice Recovery`, `State Machine Stopping Rules`*

Only the rules directly affecting B2B collections behavior are included here.

**Key Rules:**
- **Penal Charges, Not Penal Interest (Chapter III, C):** Any penalty for default must be treated as **'penal charges'**, NOT 'penal interest'. Capitalization of penal charges (charging interest on penalties) is **strictly prohibited**. *(Source: RBI NBFC Directions, 2025)*
  - **Agent Implementation:** Our Dynamic Penal Charge Generator applies a flat penal charge calculated per the MSMED Act formula. It never compounds interest on top of accrued penalties.

- **Key Facts Statement (KFS) (Chapter III, B):** NBFCs must provide a KFS for all retail and **MSME term loans** containing: APR computation, amortization schedule, and all associated charges. *(Source: RBI NBFC Directions, 2025)*
  - **Agent Implementation:** When the agent generates a penal charge notification, it includes a mini-KFS breakdown showing the principal, the penal charge amount, and the legal basis.

- **Vernacular Language Support (Chapter III, A):** All communications must be in a language understood by the borrower/client. *(Source: RBI NBFC Directions, 2025)*
  - **Agent Implementation:** This is the legal justification for our Hinglish Voice Recovery feature. Indian B2B clients often prefer communication in Hindi or Hinglish.

- **Anti-Harassment Rules (Chapter III, H & I):**
  - No calls before **9:00 AM** or after **6:00 PM**.
  - No persistent calling, harassing relatives/friends, or publishing names of defaulters.
  - Recovery agents must have police-verified antecedents and hold valid TRAI/DoT registration. *(Source: RBI NBFC Directions, 2025)*
  - **Agent Implementation:** Our State Machine enforces the 9 AM - 6 PM contact window as a hardcoded rule. All calls and messages are suppressed outside this window regardless of LLM output.

- **Pre-payment for MSMEs (Chapter III, E):** NBFC-Upper Layer cannot levy pre-payment charges on floating rate loans to MSEs. NBFC-Middle Layer cannot levy pre-payment charges on loans up to **₹50 lakh**. *(Source: RBI NBFC Directions, 2025)*

---

## Summary: How Each Law Maps to Our Agent

| Law | Agent Feature | Key Constraint |
|---|---|---|
| MSMED Act, Section 15 | B2B Collections Agent | 45-day hard cap on payment terms |
| MSMED Act, Section 16 | Dynamic Penal Charge Generator | 3x Bank Rate compound interest |
| MSMED Act / IT 43B(h) | Penal Charge Notification | Tax disallowance warning |
| RBI E-Mandate, Section 6 | Mandate Retry Sequencer | 24-hour pre-debit notification |
| RBI E-Mandate, Section 8 | Mandate Retry Sequencer | ₹15,000 / ₹1,00,000 AFA limits |
| NPCI NACH/003 | Mandate Retry Sequencer | ₹50,000 simplified mandate limit |
| NPCI NACH/002 | Ledger Reconciliation | Settlement on realization only |
| TRAI TCCCPR | WhatsApp / Voice Outreach | DLT templates, 1600-series routing |
| TRAI TCCCPR | State Machine Stopping Rules | 5-complaint threshold |
| RBI NBFC Directions | Penal Charge Generator | No capitalization of penalties |
| RBI NBFC Directions | Hinglish Voice Recovery | Vernacular language support |
| RBI NBFC Directions | State Machine Stopping Rules | 9 AM - 6 PM contact window |
