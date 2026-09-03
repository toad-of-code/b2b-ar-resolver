# Real-World Usage Scenarios

Here are three concrete scenarios that perfectly illustrate how our AI Agent outperforms traditional "dumb" dunning software. These make excellent examples for a hackathon pitch or demo.

## Scenario 1: The "Promise to Pay" (B2C SaaS)
**The Problem:** A user's ₹999/month subscription for a design tool fails because their salary is delayed. Traditional software (like Baremetrics) sends automated emails on Days 1, 3, and 7. If the user replies to the Day 1 email saying *"Hey, I get paid on Friday, can you wait?"*, the software ignores it and sends the Day 3 warning anyway, frustrating the user.

**How Our Agent Handles It:**
1. **Trigger:** Card fails (Hard Decline).
2. **Action:** Agent sends Day 0 friendly WhatsApp message.
3. **User Reply:** *"My salary is delayed, I'll pay this Friday."*
4. **AI Magic:** The LLM intent handler parses the reply, categorizes it as `Promise-to-Pay`, and extracts the date (Friday).
5. **Action:** The state machine **pauses** the dunning sequence. It replies: *"No problem! I've paused your account suspension. We will follow up on Friday. Have a great week!"*
6. **Result:** Revenue is saved, customer satisfaction is high, and the stopping rule prevented harassment.

---

## Scenario 2: The India-Specific UPI Switch (EdTech Platform)
**The Problem:** A student’s recurring credit card mandate fails due to new RBI card-on-file tokenization rules. They receive an email saying "Update your card," but they don't have another credit card. They churn because they don't know what to do.

**How Our Agent Handles It:**
1. **Trigger:** Razorpay webhook fires with `card_declined` + `bank_not_enabled`.
2. **Action:** Agent recognizes this is a systemic card issue, skips silent retries, and immediately messages the user on WhatsApp.
3. **Agent:** *"Hi Rahul, your card mandate for the Python Masterclass failed. Would you like to switch to UPI AutoPay instead?"*
4. **User Reply:** *"Yes, how do I do that?"*
5. **AI Magic:** The LLM recognizes the `Payment Issue / Need Assistance` intent.
6. **Action:** Agent generates a Razorpay UPI e-mandate registration link and sends it natively in WhatsApp.
7. **Result:** Frictionless payment method switch without the user ever having to log into a billing portal.

---

## Scenario 3: High-Value B2B Invoice Escalation (SaaS Provider)
**The Problem:** A ₹5,00,000 annual contract invoice for a corporate client is overdue. Traditional software treats this the same as a ₹500 Netflix subscription and sends generic "Your account will be suspended" emails to the CFO, damaging the business relationship.

**How Our Agent Handles It:**
1. **Trigger:** Invoice marked overdue in Razorpay.
2. **Action:** Agent sends a highly professional, customized email to the billing contact.
3. **User Reply:** *"We are disputing line item #4 regarding the API overage charges. Please review."*
4. **AI Magic:** The LLM intent handler detects `Dispute / Frustration` and recognizes this is a high-value account.
5. **Action:** The AI **halts** all automated outreach (Stopping Rule). It immediately alerts the human B2B Account Manager via Slack/Email with a summary of the dispute.
6. **Result:** Saves a massive contract from being mishandled by automated spam, ensuring human touch exactly when needed.

---

## Scenario 4: The "Ghost" Soft Decline
**The Problem:** A customer's account temporarily doesn't have enough funds on the 1st of the month. Traditional systems might immediately email them, causing unnecessary panic.

**How Our Agent Handles It:**
1. **Trigger:** Razorpay webhook fires with `insufficient_funds`.
2. **Action:** Agent identifies this as a `Soft Decline`.
3. **AI Magic:** Instead of messaging the user, the agent enters the `Silent Retry State Machine`. It waits 48 hours (often enough time for a salary to clear).
4. **Action:** Triggers a backend API retry on the 3rd of the month.
5. **Result:** Payment succeeds. The invoice is marked closed. The user was never bothered, and the company recovered the revenue with zero friction.
