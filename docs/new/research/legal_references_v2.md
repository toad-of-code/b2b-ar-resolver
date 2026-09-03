# B2B Legal & Compliance Reference Vault (v2)

To ensure our AI B2B Collections Agent operates with zero legal or compliance hallucinations, the state machine and prompt engineering are strictly constrained by the following Indian regulatory frameworks. 

In B2B scenarios, compliance is not just about avoiding harassment; it is about **corporate auditability, tax (TDS) compliance, and high-value mandate limits**. Use these official references if judges ask for the legal backing of our architecture.

---

### 1. NPCI NACH Procedural Guidelines & Circulars
**The Law:** Governs the National Automated Clearing House. Dictates rules for recurring B2B SaaS subscriptions and e-Mandates, specifically focusing on mandate limits and bounce regulations.
*   **Local PDF Copies:**
    *   [NACH-003-FY-26-27 (Simplified Mandates Extension)](file:///c:/Users/RAHUL%20ROY/OneDrive/Desktop/RAZORPAY_HACKATHON/docs/legal_docs/NACH-003-FY-26-27-Circular_Simplified-Mandates-Extension-of-Limits.pdf)
    *   [NACH-OC001-FY26-27 (Revision of Form)](file:///c:/Users/RAHUL%20ROY/OneDrive/Desktop/RAZORPAY_HACKATHON/docs/legal_docs/NACH-_-OC001-_-FY26-27-_-Revision-of-NACH-Mandate-Form.pdf)
    *   [NACH-OC002-FY26-27 (ACH Debit Settlement)](file:///c:/Users/RAHUL%20ROY/OneDrive/Desktop/RAZORPAY_HACKATHON/docs/legal_docs/NACH-_-OC002-_-FY26-27-_-Introduction-of-ACH-Debit-settlement-on-realization-under-NACH.pdf)
*   **Key Rules for our B2B Agent:**
    *   **The ₹50,000 Limit:** Under circular NACH/003/2026-27, the limit for registering mandates via the simplified authentication mechanism (highly relevant for B2B) is **₹50,000/-**. Above this, strict AFA (Additional Factor of Authentication) applies.
    *   **Settlement on Realization:** Financial settlement is now effected exclusively after receiving a positive confirmation from the destination bank. Our agent relies on this to verify offline ledger conflicts ("Already Paid" disputes).

### 2. RBI Digital Payments – E-Mandate Framework, 2026
**The Law:** The consolidated master direction governing all recurring transactions on Cards, UPI AutoPay, and e-Mandates. 
*   **Local PDF Copy:** [Digital Payments – E-mandate Framework, 2026.pdf](file:///c:/Users/RAHUL%20ROY/OneDrive/Desktop/RAZORPAY_HACKATHON/docs/legal_docs/Digital%20Payments%20%E2%80%93%20E-mandate%20Framework%2C%202026.pdf)
*   **Key Rules for our B2B Agent:**
    *   **Pre-Debit Notification:** Must be sent to the corporate client **at least 24 hours** before an auto-debit on a recurring SaaS mandate.
    *   **Corporate Limits:** General recurring transactions up to **₹15,000** can proceed without AFA. Transactions above this require AFA validation per instance. Our Mandate Retry Sequencer enforces this explicitly.

### 3. RBI Responsible Business Conduct Directions, 2025 (Fair Practices Code)
**The Law:** The framework preventing aggressive recovery tactics and mandating clear financial disclosures, which applies heavily to NBFCs financing B2B loans or factoring.
*   **Local PDF Copy:** [Reserve Bank of India (Non-Banking Financial Companies – Responsible Business Conduct) Directions, 2025.pdf](file:///c:/Users/RAHUL%20ROY/OneDrive/Desktop/RAZORPAY_HACKATHON/docs/legal_docs/Reserve%20Bank%20of%20India%20%28Non-Banking%20Financial%20Companies%20%E2%80%93%20Responsible%20Business%20Conduct%29%20Directions%2C%202025.pdf)
*   **Key Rules for our B2B Agent:**
    *   **Penal Charges vs. Interest:** Any penalty for late B2B invoice payments must be treated explicitly as 'penal charges' and NOT capitalized as 'penal interest'. 
    *   **Key Facts Statement (KFS):** Our agent dynamically generates a mini-KFS detailing the exact principal and penal charge breakdown when demanding payment for overdue invoices.
    *   **Auditability:** A robust grievance redressal mechanism must exist with auditable records. Our State Machine generates an immutable log of all LLM negotiations for corporate audits.

### 4. TRAI Telecom Commercial Communications Customer Preference Regulations (TCCCPR)
**The Law:** Governs the use of automated SMS, WhatsApp, and Voice bots, distinguishing between Promotional and Transactional messages.
*   **Local PDF Copies:**
    *   [Regulation_12022025.pdf](file:///c:/Users/RAHUL%20ROY/OneDrive/Desktop/RAZORPAY_HACKATHON/docs/legal_docs/Regulation_12022025.pdf)
    *   [Draft_CP_13032026_0.pdf](file:///c:/Users/RAHUL%20ROY/OneDrive/Desktop/RAZORPAY_HACKATHON/docs/legal_docs/Draft_CP_13032026_0.pdf)
*   **Key Rules for our B2B Agent:**
    *   **Transactional Exemption:** Payment recovery messages are classified as "Transactional" and bypass DND, but must strictly use static templates registered on the DLT platform.
    *   **No LLM Hallucination in Messaging:** The LLM must NEVER generate free-form outbound text for DLT-registered templates. It only parses incoming text. The state machine sends the hardcoded, pre-vetted template.
    *   **1600 Series Routing:** Service and Transactional robo-calls (our Hinglish Voice feature) must be routed through the authorized 1600 telecom series.

### 5. MSME Development Act (2006) & Income Tax Act Section 43B(h)
**The Law:** The absolute gold standard for B2B collections in India. It legally mandates strict payment timelines and severe interest penalties to protect Micro, Small, and Medium Enterprises (MSMEs) from delayed corporate payments.
*   **Official PDF Download:** [MSMED Act, 2006 (Full Text)](https://www.dcmsme.gov.in/MSMED2006.pdf) *(Refer to Chapter V: Delayed Payments, Sections 15 & 16)*
*   **Key Rules for our B2B Agent:**
    *   **The 45-Day Hard Limit:** By law, a buyer cannot delay payment to an MSME beyond 45 days (if there is a written agreement) or 15 days (if there isn't).
    *   **The "3x Bank Rate" Penalty:** If an invoice crosses the 45-day threshold, the buyer is legally liable to pay compound interest at **three times the RBI Bank Rate**. 
    *   **The Tax Penalty (43B(h)):** Buyers cannot claim delayed MSME payments as a tax deduction.
    *   **How our Agent Uses This:** Our "Dynamic Penal Charge Generator" doesn't just make up late fees. At the Net-45 threshold, the State Machine automatically calculates the 3x RBI Bank Rate compound interest and generates a legally binding Key Facts Statement (KFS) warning the corporate client of their tax liability under Section 43B(h).

---

### 🛡️ The Hackathon Pitch Angle
If a judge challenges the viability of an autonomous AI handling B2B corporate money, point to this document:
> *"B2B collections require extreme auditability. We designed our agent’s stopping rules explicitly around the NPCI NACH Guidelines and RBI's Responsible Business Conduct directives regarding Penal Charges. By air-gapping the LLM from the execution layer, we guarantee mathematically sound compliance with these exact frameworks. An LLM cannot accidentally violate the ₹50,000 mandate limit because it is physically impossible within our State Machine."*
