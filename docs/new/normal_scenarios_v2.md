# Real-World Usage Scenarios (v2 - B2B Focus)

Here are four concrete scenarios that illustrate how our B2B Collections Agent outperforms traditional automation by handling complex corporate interactions safely.

## Scenario 1: The Corporate Promise to Pay
**The Problem:** An enterprise client's Net-30 invoice is due. Traditional software sends automated emails on Days 1, 3, and 7. If the client's finance team replies to the Day 1 email saying *"Our vendor payout cycle is the 15th of every month, this will be cleared then"*, the software ignores it and sends the Day 3 warning anyway, damaging the relationship.

**How Our Agent Handles It:**
1. **Trigger:** Invoice passes Net-30 due date.
2. **Action:** Agent sends Day 1 friendly reminder email.
3. **User Reply:** *"Our payout cycle is the 15th, this will be cleared then."*
4. **AI Magic:** The LLM intent handler parses the reply, categorizes it as `PROMISE_TO_PAY`, and extracts the target date.
5. **Action:** The state machine **pauses** the automated dunning sequence. It replies: *"Noted! We have paused the reminders and will follow up on the 15th. Thank you!"*
6. **Result:** Revenue is secured, B2B relationship is preserved, and the stopping rule prevented automated harassment.

---

## Scenario 2: The Payment Method Switch (Virtual Accounts)
**The Problem:** A B2B SaaS client receives a payment link for a ₹2,50,000 annual renewal. They reply: *"We don't use credit cards for invoices over ₹1 Lakh. Send your bank details."* A standard bot fails here.

**How Our Agent Handles It:**
1. **Trigger:** User replies requesting bank details.
2. **AI Magic:** The LLM recognizes the `PAYMENT_METHOD_CHANGE_REQUEST` intent.
3. **Action:** The State Machine triggers the Razorpay MCP Server/SDK to instantly generate a **Smart Collect Virtual Account** specific to this invoice.
4. **Agent:** *"Certainly. You can process an NEFT/RTGS transfer to the following virtual account: Account: 29384729... IFSC: RATN0VAAPIS. This invoice will automatically mark as paid once the funds clear."*
5. **Result:** Frictionless B2B payment method switch handled entirely without human intervention.

---

## Scenario 3: High-Value B2B Invoice Escalation
**The Problem:** A corporate client is disputing a ₹5,00,000 invoice. Traditional software treats this like a ₹500 Netflix subscription and continues sending automated "Your account will be suspended" emails, angering the CFO.

**How Our Agent Handles It:**
1. **Trigger:** Client replies to a Net-45 reminder: *"We are disputing line item #4 regarding the API overage charges. We will not pay this until it is reviewed."*
2. **AI Magic:** The LLM detects `DISPUTE` and `FRUSTRATION`.
3. **Action:** The State Machine initiates a **Hard Lock** (stopping rule). It halts all automated outreach instantly.
4. **Escalation:** It compiles the conversation history, LLM intent summary, and invoice details, and posts an urgent alert to the human Account Manager's Slack channel.
5. **Result:** Saves a massive contract from being mishandled by a bot, ensuring the human sales rep takes over precisely when needed.

---

## Scenario 4: The Missing Purchase Order (Information Gathering)
**The Problem:** An invoice is stalled because the client's Accounts Payable department requires an internal tracking number before they can release funds.

**How Our Agent Handles It:**
1. **Trigger:** Client replies: *"This invoice is missing our internal PO number (PO-4492). Our finance team rejected it."*
2. **AI Magic:** LLM extracts the `MISSING_INFORMATION` intent and pulls out the entity `PO-4492`.
3. **Action:** The state machine routes the PO number to the Account Manager (or accounting software via API) to reissue the invoice, and automatically pauses the dunning cycle until the new invoice is dispatched.
4. **Result:** Resolves a common B2B administrative roadblock instantly without manual triaging.
