# Competitive Landscape (v2 - B2B Accounts Receivable)

To win this hackathon, we must pitch our project in the correct category. We are **not** building a B2C subscription chaser (like Baremetrics or ChurnBuster). We are building an enterprise-grade **B2B Accounts Receivable (AR) AI Agent**.

This document maps out the heavily-funded incumbents in the B2B Collections space to validate our market, highlight their architectural flaws, and extract key insights we can build natively into Razorpay.

---

## 1. The Global B2B AR Incumbents

### **Billtrust**
*   **What they do:** An enterprise AR giant that recently launched "Accounts Receivable AI Agents" acting as digital team members to manage B2B workflows, from email outreach to reconciliation.
*   **Their Structural Flaw:** It is an external CRM. It requires massive, clunky API integration bridges to connect to ERPs (NetSuite, SAP) and separate payment gateways. They do not live natively on the payment rails.

### **ezyCollect (powered by Sidetrade)**
*   **What they do:** Uses a massive data lake of trillions of dollars in B2B transactions to power their collections strategy and predict default risk.
*   **Their Structural Flaw:** Relies entirely on historical big data rather than real-time semantic negotiation. If a client replies with a complex dispute, it still requires manual human intervention.

### **Kapittx & Versapay**
*   **What they do:** Specialized B2B AR platforms that use AI to parse unstructured data (like emails and PDFs) to resolve discrepancies and match payments to open invoices.
*   **Their Structural Flaw:** Focused heavily on the back-office reconciliation side, lacking native, localized omnichannel outreach (like WhatsApp/Hinglish Voice) critical for the Indian market.

### **Stuut.ai**
*   **What they do:** Automates B2B outreach and parses unstructured customer replies using LLMs.
*   **Their Structural Flaw:** Hardcoded for Western payment rails (ACH, SEPA). It lacks protocol support for Indian rails (UPI AutoPay, Razorpay Smart Collect) and ignores NPCI e-mandate limits.

---

## 2. Our "Blue Ocean" Advantage

We will pitch our architecture by highlighting the exact gaps these billion-dollar companies cannot fix without rebuilding their platforms.

### Pillar 1: Razorpay-Native Execution (The MCP Advantage)
Unlike Billtrust or ezyCollect, which are just CRM layers, our agent lives natively on **Razorpay via the MCP Server**. We don't just "send an email reminder"; our State Machine can instantly void an invoice, generate a fresh UPI deep-link, or create a Razorpay Smart Collect Virtual Account on the fly. 

### Pillar 2: The RegTech State Machine
Most Western AR startups use "black box" AI. We pitch our **Deterministic State Machine** as a RegTech layer that ensures absolute compliance with Indian laws (RBI/TRAI), making it safe for highly regulated Indian NBFCs and SaaS companies.

---

## 3. What Can We Learn From Them? (Features to Adopt)

We can heavily borrow inspiration from these incumbents to make our hackathon project feel incredibly premium and enterprise-ready.

### A. Intelligent Prioritization (Inspired by ezyCollect)
*   **The Idea:** Don't just chase invoices chronologically. Chase them by risk.
*   **How we use it:** On our dashboard, instead of just listing "Overdue Invoices", we can categorize them into `Low Risk (Likely to pay)` and `High Risk (Action Required)`. We can trigger our agent aggressively on High Risk accounts while giving Low Risk accounts a softer Net-30 nudge.

### B. The "AR Disconnect" Resolver (Inspired by Versapay)
*   **The Idea:** Invoices often go unpaid because of a minor administrative discrepancy (e.g., missing PO number, wrong tax entity) rather than a lack of funds.
*   **How we use it:** We explicitly train our LLM Intent Parser to look for `MISSING_PO_NUMBER` or `TDS_DISPUTE`. When detected, the agent immediately pauses dunning and routes the exact missing information to the human Account Manager, clearing the administrative roadblock automatically.

### C. Automated Ledger Reconciliation (Inspired by Kapittx/Billtrust)
*   **The Idea:** B2B clients frequently pay offline via NEFT/RTGS wire transfers, which aren't automatically linked to the invoice system, leading to false "Overdue" alerts.
*   **How we use it:** We implement our **Smart Collect / Ledger Reconciliation Engine**. When a user claims *"I already paid this via RTGS"*, our State Machine automatically queries the Razorpay Smart Collect logs to match the transaction before continuing to bother the client.

### D. Multi-Stakeholder Routing (Inspired by Billtrust)
*   **The Idea:** In B2B, the person you email the invoice to (The Buyer) is rarely the person who pays it (The CFO / Accounts Payable team).
*   **How we use it:** If our agent gets a reply saying *"Please send this to accounts@acmecorp.com for processing"*, the LLM extracts the new email entity (`PAYMENT_CONTACT_UPDATE`), updates the state, and forwards the payment links to the correct department automatically.
