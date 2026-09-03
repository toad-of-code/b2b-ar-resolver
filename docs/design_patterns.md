# Software Design Patterns

While "Design Principles" (like Separation of Concerns) dictate the overall architecture, **Software Design Patterns** dictate how the actual code is written and organized. 

To build an enterprise-grade AI Revenue Recovery Agent, we will strictly employ the following four GoF (Gang of Four) software design patterns.

---

## 1. The State Pattern (Behavioral)

**What it is:** A behavioral design pattern that allows an object to alter its behavior when its internal state changes. It appears as if the object changed its class.
* **Why it is needed:** This is the literal foundation of our "Zero-Hallucination State Machine" (using the `transitions` library). An invoice that is in the `DAY_1_FRIENDLY_REMINDER` state handles user replies fundamentally differently than an invoice in the `LEGAL_DISPUTE_HOLD` state.
* **Improves: 🛡️ Security & Compliance**
  * It centralizes all transition logic. If a user in the `DAY_1` state replies with an angry threat, the State pattern ensures they transition immediately to `LEGAL_DISPUTE_HOLD`. Once in that state, the behavior changes—the system will explicitly *reject* any automated attempts to generate a payment link until a human overrides it.
* **Pros:** Eliminates massive, unreadable `if/elif/else` blocks; guarantees that illegal state transitions (which violate RBI laws) cannot happen.
* **Cons:** Requires rigorous upfront mapping of every possible state and transition.

---

## 2. The Strategy Pattern (Behavioral)

**What it is:** A pattern that lets you define a family of algorithms, put each of them into a separate class, and make their objects interchangeable.
* **Why it is needed:** We have to recover funds across drastically different payment rails. The strategy to recover a failed **Credit Card** (silently retry the gateway) is entirely different from recovering a failed **UPI AutoPay Mandate** (generate a deep link for the user to approve) or a **B2B Invoice** (send an email with an escrow account number).
* **Improves: 📈 Scalability (of the Codebase)**
  * The core engine just says `execute_recovery()`. The Strategy pattern dynamically injects the `UPIStrategy`, `CardStrategy`, or `B2BStrategy` based on the Root Cause Analyzer's findings. If you need to add support for a new payment method (like e-Rupi) in the future, you just write a new Strategy class without touching the core State Machine.
* **Pros:** Highly extensible; adheres to the Open/Closed Principle (open for extension, closed for modification).
* **Cons:** Increases the number of classes and files in the project.

---

## 3. The Observer Pattern / Pub-Sub (Behavioral)

**What it is:** A subscription mechanism to notify multiple objects about any events that happen to the object they're observing.
* **Why it is needed:** This is the backbone of our Event-Driven Architecture. When Razorpay sends a `payment.failed` webhook, the FastAPI server acts as the Publisher. It drops the event into Redis/SQS. Our Background Workers (RQ) are the Observers. 
* **Improves: 🚀 Performance & Scalability**
  * The Publisher (FastAPI) doesn't care how long the Observers (Workers) take to process the event. It just publishes the event and returns a `200 OK` to Razorpay instantly. If we get 10,000 webhooks at once, the queue holds them, and we can just spin up more Observers (Workers) to handle the load.
* **Pros:** Extreme decoupling; massive performance gains under heavy load.
* **Cons:** Asynchronous logic can lead to race conditions if two observers try to modify the same database row simultaneously (which is why we use Redis locking).

---

## 4. The Adapter / Wrapper Pattern (Structural)

**What it is:** A structural design pattern that allows objects with incompatible interfaces to collaborate.
* **Why it is needed:** Our system talks to three massive external APIs: Razorpay, Anthropic (Claude), and Meta (WhatsApp). If Anthropic changes their API syntax tomorrow, or if we want to switch from WhatsApp to Twilio SMS, it would break our entire core engine if we hardcoded those API calls directly into the State Machine.
* **Improves: 🛡️ Security & 📈 Scalability (Maintainability)**
  * We build an internal `NotificationAdapter` and `PaymentGatewayAdapter`. The State Machine just calls `adapter.send_message()`. The Adapter translates that into the specific, messy JSON required by Meta's Graph API. 
  * It also acts as a security boundary: the Adapter sanitizes and validates inputs/outputs before they cross the boundary into our core engine.
* **Pros:** Isolates our core business logic from third-party API breaking changes.
* **Cons:** Adds an extra layer of abstraction and boilerplate code.
