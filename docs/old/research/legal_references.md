# Legal & Compliance Reference Vault

To ensure our AI Revenue Recovery Agent operates with zero legal hallucinations, the state machine and prompt engineering are strictly constrained by the following Indian regulatory frameworks. 

Use these official references if judges ask for the legal backing of your architecture.

---

### 1. RBI Digital Payments – E-Mandate Framework, 2026
**The Law:** The consolidated master direction governing all recurring transactions on Cards, UPI AutoPay, and e-Mandates. Enforces the 24-hour pre-debit notification and AFA (Additional Factor of Authentication) rules.
*   **Local Copy (Downloaded):** [Digital Payments – E-mandate Framework, 2026.pdf](file:///c:/Users/RAHUL%20ROY/OneDrive/Desktop/RAZORPAY_HACKATHON/docs/legal_docs/Digital%20Payments%20%E2%80%93%20E-mandate%20Framework%2C%202026.pdf)
*   **Official Reference:** RBI/DPSS/2026-27/396; RBI/CO.DPSS.POLC.No.S56/02.14.003/2026-27 (Issued April 21, 2026)
*   **Key Rules for our Agent:**
    *   Pre-debit notification must be sent **at least 24 hours** before auto-debit.
    *   Recurring transactions up to **₹15,000** can proceed without AFA; above ₹15,000 requires OTP/AFA each time.
    *   Customers can modify or withdraw mandates at any time; no charges can be levied for e-mandate creation/modification.

### 2. NPCI NACH Procedural Guidelines & Circulars
**The Law:** Governs the National Automated Clearing House. Dictates the specific error codes (AP10, AP11, AP14) and the rules regarding bounce penalties and retry limits for bank-to-bank mandates.
*   **NPCI Official Circulars Library:** [https://www.npci.org.in/what-we-do/nach/circulars](https://www.npci.org.in/what-we-do/nach/circulars)
*   **Key FY 2026-27 Circulars:**
    *   NACH OC001 FY26-27: Revision of NACH Mandate Form
    *   NACH 003 FY26-27: Simplified Mandates – Extension of Limits
    *   NACH OC002 FY26-27: Introduction of ACH Debit settlement on realization
*   **Key Rules for our Agent:**
    *   Parse NACH return codes (01=Account Closed, 04=Insufficient Balance, 14=Mandate Expired, 61=Mandate Cancelled, 68=Account Blocked) to determine retry vs. escalate.
    *   Do NOT blindly retry bounced mandates — each failed attempt can trigger a bounce penalty charged to the customer.

### 3. RBI Responsible Business Conduct Directions, 2025 (Fair Practices Code)
**The Law:** The overarching framework preventing the "Harassment Loop." Replaced the older standalone Fair Practices Code Master Circular. It strictly forbids threats, calling at odd hours, or aggressive persistence, requiring an auditable trail of all communications.
*   **Official Framework:** Reserve Bank of India (Non-Banking Financial Companies – Responsible Business Conduct) Directions, 2025 — available on [RBI Master Directions page](https://www.rbi.org.in/Scripts/BS_ViewMasterDirections.aspx)
*   **Key Rules for our Agent:**
    *   Recovery practices must be non-coercive. No threatening language, no odd-hour calls.
    *   All loan terms and charges must be communicated in a language understood by the borrower (vernacular/Hinglish support).
    *   A robust grievance redressal mechanism must exist with auditable records.

### 4. TRAI Telecom Commercial Communications Customer Preference Regulations (TCCCPR), 2018 (as amended 2025)
**The Law:** Governs the use of automated SMS, WhatsApp, and Voice bots. Distinguishes between "Promotional" (blocked by DND) and "Transactional" (allowed for collections, provided they use static, vetted templates registered on the DLT platform).
*   **Base Regulation:** TCCCPR, 2018 — available on [TRAI Regulations page](https://www.trai.gov.in/release-publication/regulations)
*   **Second Amendment (Feb 12, 2025):** Simplified complaint mechanisms, 5-day resolution window for service providers, stricter enforcement (5 complaints in 10 days triggers action).
*   **Draft Third Amendment (March 2026):** Proposes AI-based detection of UCC (Unsolicited Commercial Communication).
*   **Key Rules for our Agent:**
    *   All outbound messages must use templates registered on the DLT (Distributed Ledger Technology) platform.
    *   Payment recovery messages are classified as "Transactional" (DND-exempt), but must NOT contain any promotional content.
    *   The LLM must NEVER generate free-form text for DLT-registered template slots — only static, pre-vetted content is allowed.

---

### 🛡️ How to use these in your pitch:
If a judge challenges the viability of an autonomous AI handling money, point to this document and say: 
> *"We designed our stopping rules explicitly around the RBI Responsible Business Conduct Directions 2025 and the TRAI TCCCPR. By air-gapping the LLM from the execution layer, we guarantee compliance with these exact frameworks. Here is the actual PDF."*
