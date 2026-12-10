<a id="readme-top"></a>

<!-- PROJECT SHIELDS -->
[![Contributors][contributors-shield]][contributors-url]
[![Forks][forks-shield]][forks-url]
[![Stargazers][stars-shield]][stars-url]
[![Issues][issues-shield]][issues-url]
[![MIT License][license-shield]][license-url]

<!-- PROJECT LOGO -->
<br />
<div align="center">
  <h3 align="center">Razorpay Buildathon Project: B2B AR-Resolver</h3>

  <p align="center">
    A comprehensive B2B collections and AR reconciliation agent designed to handle payment negotiations dynamically.
    <br />
    <br />
    <a href="https://b2b-ar-resolver.vercel.app"><strong>Live Public Demo »</strong></a>
    ·
    <a href="https://b2b-ar-demo.duckdns.org/health">API Health</a>
    ·
    <a href="https://github.com/toad-of-code/b2b-ar-resolver/issues/new?labels=bug&template=bug_report.md">Report Bug</a>
    ·
    <a href="https://github.com/toad-of-code/b2b-ar-resolver/issues/new?labels=enhancement&template=feature_request.md">Request Feature</a>
  </p>
</div>

> **Public Demo Disclosure (₹0 Sandbox):** The live deployment at [b2b-ar-resolver.vercel.app](https://b2b-ar-resolver.vercel.app) runs with `PUBLIC_DEMO_MODE=True`, `MOCK_EXTERNAL_SERVICES=True`, and `ENABLE_LIVE_LLM=False`. **All external integrations are simulated**: no real Razorpay charges, payment links, virtual accounts, MCP calls, WhatsApp/Twilio/SES messages, Slack alerts, or live Hugging Face LLM inference are executed. All generated links and IDs (e.g., `plink_mock_*`, `va_mock_*`, `https://mock.razorpay.local/*`) are inert. The deterministic state machine, PostgreSQL persistence, immutable audit trail, and Redis/RQ asynchronous worker execution run live.

<!-- TABLE OF CONTENTS -->
<details>
  <summary>Table of Contents</summary>
  <ol>
    <li>
      <a href="#about-the-project">About The Project</a>
      <ul>
        <li><a href="#motivation--our-efforts">Motivation & Our Efforts</a></li>
        <li><a href="#razorpay-agent-studio-ecosystem">Razorpay Agent Studio Ecosystem</a></li>
        <li><a href="#what-does-it-solve-problem-taste">What Does It Solve? (Problem Taste)</a></li>
        <li><a href="#built-with">Built With</a></li>
      </ul>
    </li>
    <li>
      <a href="#hackathon-insights">Hackathon Insights</a>
      <ul>
        <li><a href="#build-quality">Build Quality</a></li>
        <li><a href="#ai-judgment-zero-trust-architecture">AI Judgment (Zero Trust Architecture)</a></li>
        <li><a href="#failure-recovery">Failure Recovery</a></li>
        <li><a href="#build-challenges--technical-obstacles">Build Challenges & Technical Obstacles</a></li>
      </ul>
    </li>
    <li>
      <a href="#getting-started">Getting Started</a>
      <ul>
        <li><a href="#prerequisites">Prerequisites</a></li>
        <li><a href="#installation">Installation</a></li>
      </ul>
    </li>
    <li><a href="#usage">Usage</a></li>
    <li><a href="#roadmap">Roadmap</a></li>
    <li><a href="#contributing">Contributing</a></li>
    <li><a href="#license">License</a></li>
    <li><a href="#acknowledgments--open-source">Acknowledgments / Open Source</a></li>
    <li><a href="#contact">Contact</a></li>
  </ol>
</details>

<!-- ABOUT THE PROJECT -->
## About The Project

Welcome to our Razorpay Buildathon project! We've built a High-Value B2B Collections Agent—a smart assistant for Accounts Receivable. Instead of generic reminders, it enforces regulatory cadences (like Net-30), negotiates partial payments via WhatsApp, tracks promised payment dates, and reconciles messy ledgers automatically.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

### Motivation & Our Efforts

**The Gap in Agent Studio:** Razorpay’s Agent Studio is a phenomenal game-changer. With tools like the Dispute Responder and native infrastructure access, it flawlessly automates standard payment workflows right out of the box. However, we noticed a critical gap for enterprise B2B merchants: it lacks deep, stateful orchestration. B2B payments involve messy negotiations, partial payments, missing Purchase Orders, and strict legal timelines. The platform needed a safe way to translate chaotic WhatsApp chats into strict financial actions (like voiding an invoice for a partial amount).

**Our Efforts:** We built a "Separation of Powers" engine between the user and Razorpay. A smart AI parser reads unstructured WhatsApp messages to extract exact customer intents (like dates or partial amounts). We then feed that intent into a hardcoded Python state machine. The AI reads; the state machine executes.

### Razorpay Agent Studio Ecosystem

Razorpay recently launched Agent Studio with pre-built agents for daily tasks. We built our project to join that marketplace as a specialized, heavy-duty extension for B2B enterprises:

1. **Abandoned Cart Conversion:** Rescues drop-offs with discounts and payment links.
2. **Subscription Recovery:** Uses AI voice to revive failed mandates.
3. **Dispute Responder:** Aggregates chargeback evidence automatically.
4. **Cashflow Forecaster:** Predicts liquidity gaps based on historical data.
5. **Settlement Insights:** Automates financial reporting and reconciliation.
6. **RTO Shield & Insights:** Manages and analyzes e-commerce logistics risks.
7. **⭐️ B2B Collections Agent (Our Project):** The missing B2B puzzle piece! A regulatory-compliant agent that handles aging invoices, negotiates partial payments mid-chat, and flags missing POs safely.

### What Does It Solve? (Problem Taste)

**Did we pick something that actually matters?** 
Absolutely. Chasing B2B payments is a massive bottleneck. Late payments strangle cash flow, and manual follow-ups are expensive. By automating follow-ups, capturing promise-to-pay dates, handling missing POs, and instantly splitting invoices, we directly improve working capital and save finance teams countless hours.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

### Dashboard Screenshot

![AR Collections Agent Dashboard](docs/screenshots/dashboard.png)

### Architecture Overview

```
Browser (Vercel Hobby: Next.js 16)
   │  HTTPS + X-Demo-Session
   ▼
Caddy 2.8 Reverse Proxy (:80 / :443, Let's Encrypt TLS)
   │  overwrites X-Forwarded-For / X-Real-IP
   ▼
FastAPI API (:8000 internal) ──▶ PostgreSQL 16 (:5432 internal)
   │                              ▲
   ▼                              │
Redis 7 AOF (:6379 internal) ◀── RQ Worker (--with-scheduler, b2b_tasks)
```

- **Frontend:** Next.js 16, React 19, TypeScript, Tailwind CSS v4, `@base-ui/react`, Lucide icons
- **Backend & Worker:** Python 3.12, FastAPI, SQLAlchemy 2, `transitions` finite state machine, Pydantic v2, Redis, RQ (`unique=True` idempotency + scheduler)
- **Data & Proxy:** PostgreSQL 16, Redis 7 (AOF persistence), Caddy 2.8 (automatic HTTPS)
- **Public Demo Guardrails:** Per-browser SHA-256 session isolation, trusted-proxy IP rate limiting (`30 req/min`), bounded synthetic DB cleanup (`DEMO_MAX_INVOICES=500`, `DEMO_RETENTION_HOURS=24`), disabled public webhooks, and protected admin reset.

### Built With

* [![Next][Next.js]][Next-url]
* [![React][React.js]][React-url]
* [![TailwindCSS][TailwindCSS]][Tailwind-url]
* [![FastAPI][FastAPI]][FastAPI-url]
* [![Python][Python]][Python-url]
* [![PostgreSQL][PostgreSQL]][PostgreSQL-url]

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- HACKATHON INSIGHTS -->
## Hackathon Insights

### Build Quality

**Does it run, is it structured, would you trust it?**
You bet. We built a heavily structured, production-ready architecture, separating our Next.js frontend from our FastAPI backend. Since AI models take time to think (causing webhooks to timeout), we added an asynchronous Redis/RQ queue. The system catches webhooks instantly, returns `200 OK`, and processes AI tasks in the background. Most importantly, financial changes are locked behind a hardcoded state machine—making it fully trustworthy.

### Legal Compliance (The RegTech Edge)

**How do we ensure the agent doesn't break Indian law?**
We hardcoded the state machine to strictly adhere to Indian financial regulations, ensuring the AI never goes rogue:
* **MSMED Act, 2006:** The system automatically flags invoices passing the 45-day legal hard cap and auto-generates the statutory 3x Bank Rate compound interest penal charge (complete with IT 43B(h) tax disallowance warnings).
* **RBI E-Mandate & NPCI NACH:** The system enforces strict 24-hour pre-debit notifications for recurring SaaS billing and respects the ₹50,000 limit for simplified mandates.
* **TRAI Regulations:** The LLM is **never** allowed to generate free-form outbound text. All outbound messages use pre-approved DLT (Distributed Ledger Technology) templates, ensuring zero spam violations.
* **RBI NBFC Guidelines:** The state machine enforces a strict 9:00 AM to 6:00 PM contact window. Regardless of what the LLM decides, no WhatsApp message or Hinglish Voice call will ever fire outside of legal hours.

### AI Judgment (Zero Trust Architecture)

**The right tool in the right place, and where we chose NOT to use one:**
We took a strict "Zero Trust" approach. We know LLMs are amazing, but they can hallucinate—which is unacceptable when dealing with real money.
* **Where we used AI:** OpenAI simply reads human language. As our *Semantic Intent Parser*, it turns chaotic WhatsApp messages into structured data (like identifying a `PARTIAL_PAYMENT` of ₹5,000).
* **Where we did NOT use AI:** The AI cannot touch the database or generate payment links. It hands notes to our deterministic Python state machine, which validates data and makes Razorpay API calls, eliminating the risk of rogue AI.

### Failure Recovery

**What broke, and what we did about it:**
We designed the system to fail gracefully and never make risky assumptions. Key edge cases we solved include:
* **LLM Confusion:** Early on, ambiguous customer messages confused the AI. Instead of letting the bot guess (dangerous in finance!), we built a hard fallback. If unsure, the AI throws an "AR Disconnect" flag, halts automation, and pings an Account Manager on Slack.
* **Concurrency Overwrites (Dirty Reads):** When multiple webhooks fire simultaneously for the same invoice, they could overwrite each other. We fixed this using pessimistic row-level locking (`with_for_update()`) in PostgreSQL.
* **Duplicate Webhooks (Double Charging):** If Razorpay sends the same event twice, our strict Redis idempotency layer instantly drops duplicate webhook IDs.
* **WhatsApp 24-Hour Rule:** If a client hasn't replied in 24 hours, sending dynamic text fails. Our system detects this and automatically swaps to a pre-approved DLT template.

### Build Challenges & Technical Obstacles

**What issues did we face while building, and how did we solve them?**

1. **Webhook Timeouts:** Running messages through an LLM took too long, causing API timeouts and duplicate responses.
   * *How we fixed it:* Using Redis and RQ workers, we immediately return a success response and process the AI task in the background.
2. **LLM Trust Issues:** We couldn't trust an AI with final invoice decisions.
   * *How we fixed it:* We separated the "brain" from the "hands." The AI only parses intent; a hardcoded state machine executes changes.
3. **Mid-Chat Invoice Splitting:** Letting users negotiate partial payments and instantly get valid links was difficult.
   * *How we fixed it:* Our `InvoiceSplitter` programmatically voids the original Razorpay link and instantly texts back a brand new partial-payment link.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- GETTING STARTED -->
## Getting Started

To get a local copy up and running, follow these simple steps.

### Prerequisites

* Docker & Docker Compose (recommended for full stack), **or**
* Node.js (v20+ LTS), Python (3.12+), PostgreSQL 16, Redis 7

### Installation (Docker Compose — Recommended)

1. Copy the root environment template and configure local values:
   ```bash
   cp .env.example .env
   ```
2. Build and start PostgreSQL, Redis, schema initializer, FastAPI API, RQ worker, and Caddy locally:
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --build
   ```
3. Verify backend health:
   ```bash
   curl http://127.0.0.1:8000/health
   ```
4. Start the frontend in a separate terminal:
   ```bash
   cd frontend
   cp .env.example .env.local
   npm ci
   npm run dev
   ```
   Open `http://localhost:3000`.

### Production Deployment & Operations

- **Frontend:** Deployed on Vercel Hobby (root directory `frontend`, branch `deploy/portfolio-demo`, `NEXT_PUBLIC_API_BASE_URL` pointing to the HTTPS backend).
- **Backend:** Deployed on an Ubuntu 24.04 VM via `docker compose up -d --build` (without `docker-compose.local.yml`, so PostgreSQL `5432`, Redis `6379`, and FastAPI `8000` are never publicly exposed; only Caddy `80`/`443` is exposed).
- **Runbook & Status:** See [docs/operations.md](docs/operations.md) for backups, restores, rollbacks, and Azure credit alerts, and [docs/deployment_status.md](docs/deployment_status.md) for verified deployment gates.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- USAGE EXAMPLES -->
## Usage

Once the backend and frontend are running, you can test the AR-Resolver agent's capabilities. Here is how to interact:

### 1. The Dashboard (Frontend)
Open `http://localhost:3000` to act as the Merchant. You can view all outstanding invoices, their aging buckets, and the real-time status of the AI's collection efforts.

### 2. Simulating a WhatsApp Negotiation
The magic happens via webhooks when customers reply. Simulate a WhatsApp response by hitting our webhook endpoint (or using the Demo UI):
* **Scenario A (Partial Payment):** Send *"Can I pay ₹10,000 today?"* The AI parses this, voids the original invoice, generates a new ₹10,000 Razorpay link, and replies instantly.
* **Scenario B (Promise to Pay):** Send *"I will clear this by next Friday."* The agent extracts the date, pauses the automated dunning cycle, and schedules a follow-up.
* **Scenario C (Missing PO):** Send *"We never received the Purchase Order."* The agent recognizes the friction, halts collections, and alerts the Account Manager on Slack to step in.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- ROADMAP -->
## Roadmap

- [x] Initial FastAPI Backend Setup
- [x] Next.js Frontend Development
- [x] RegTech State Machine Integration
- [/] Omnichannel Hinglish Voice Recovery
- [ ] B2B SaaS Mandate Retry Sequencer

See the [open issues](https://github.com/toad-of-code/b2b-ar-resolver/issues) for a full list of proposed features (and known issues).

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- CONTRIBUTING -->
## Contributing

Contributions are what make the open source community such an amazing place to learn, inspire, and create. Any contributions you make are **greatly appreciated**.

If you have a suggestion that would make this better, please fork the repo and create a pull request. You can also simply open an issue with the tag "enhancement".
Don't forget to give the project a star! Thanks again!

1. Fork the Project
2. Create your Feature Branch (`git checkout -b feature/AmazingFeature`)
3. Commit your Changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the Branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- LICENSE -->
## License

Distributed under the MIT License. See `LICENSE` for more information.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- ACKNOWLEDGMENTS -->
## Acknowledgments / Open Source

This project is made possible thanks to several incredible open source projects:
* [FastAPI](https://fastapi.tiangolo.com/) - High performance web framework for APIs.
* [Next.js](https://nextjs.org/) & [React](https://reactjs.org/) - Frontend framework and UI library.
* [TailwindCSS](https://tailwindcss.com/) - Utility-first CSS framework.
* [Transitions](https://github.com/pytransitions/transitions) - A lightweight, object-oriented finite state machine implementation in Python.
* [Instructor](https://github.com/jxnl/instructor) - Structured extraction for LLMs using Pydantic.
* [RQ (Redis Queue)](https://python-rq.org/) - Simple job queues for Python.
* [SQLAlchemy](https://www.sqlalchemy.org/) - Python SQL toolkit and Object Relational Mapper.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- CONTACT -->
## Contact
Rahul Roy - rroy23133@gmail.com

Project Link: [https://github.com/toad-of-code/b2b-ar-resolver](https://github.com/toad-of-code/b2b-ar-resolver)

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- MARKDOWN LINKS & IMAGES -->
<!-- https://www.markdownguide.org/basic-syntax/#reference-style-links -->
[contributors-shield]: https://img.shields.io/github/contributors/toad-of-code/b2b-ar-resolver.svg?style=for-the-badge
[contributors-url]: https://github.com/toad-of-code/b2b-ar-resolver/graphs/contributors
[forks-shield]: https://img.shields.io/github/forks/toad-of-code/b2b-ar-resolver.svg?style=for-the-badge
[forks-url]: https://github.com/toad-of-code/b2b-ar-resolver/network/members
[stars-shield]: https://img.shields.io/github/stars/toad-of-code/b2b-ar-resolver.svg?style=for-the-badge
[stars-url]: https://github.com/toad-of-code/b2b-ar-resolver/stargazers
[issues-shield]: https://img.shields.io/github/issues/toad-of-code/b2b-ar-resolver.svg?style=for-the-badge
[issues-url]: https://github.com/toad-of-code/b2b-ar-resolver/issues
[license-shield]: https://img.shields.io/github/license/toad-of-code/b2b-ar-resolver.svg?style=for-the-badge
[license-url]: https://github.com/toad-of-code/b2b-ar-resolver/blob/master/LICENSE

[Next.js]: https://img.shields.io/badge/next.js-000000?style=for-the-badge&logo=nextdotjs&logoColor=white
[Next-url]: https://nextjs.org/
[React.js]: https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB
[React-url]: https://reactjs.org/
[TailwindCSS]: https://img.shields.io/badge/tailwindcss-%2338B2AC.svg?style=for-the-badge&logo=tailwind-css&logoColor=white
[Tailwind-url]: https://tailwindcss.com/
[FastAPI]: https://img.shields.io/badge/FastAPI-005571?style=for-the-badge&logo=fastapi
[FastAPI-url]: https://fastapi.tiangolo.com/
[Python]: https://img.shields.io/badge/python-3670A0?style=for-the-badge&logo=python&logoColor=ffdd54
[Python-url]: https://www.python.org/
[PostgreSQL]: https://img.shields.io/badge/postgresql-4169e1?style=for-the-badge&logo=postgresql&logoColor=white
[PostgreSQL-url]: https://www.postgresql.org/
