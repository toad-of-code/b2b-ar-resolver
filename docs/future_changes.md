# Future Changes

This document tracks planned architectural shifts and feature upgrades for the B2B Accounts Receivable Agent.

## 1. Multiple Simultaneous Intents
**Current State:** The system strictly forces the LLM to classify a client's message into a single, primary `IntentType`.

**Proposed Change:** Update the Pydantic schema in `backend/models/schemas.py` to support a list of intents:
```python
from typing import List
from backend.models.schemas import IntentType
from pydantic import BaseModel, Field

class B2BUserIntent(BaseModel):
    intent_types: List[IntentType] = Field(
        ...,
        description="A list of classified intents extracted from the user's message."
    )
```

**Impact & Requirements:**
- **Enhanced NLP Extraction:** The LLM will be able to detect and return complex, multi-part messages (e.g., "I am missing the PO, but once you send it I promise to pay 50k on Friday" -> `["MISSING_PO", "PROMISE_TO_PAY"]`).
- **State Machine Upgrade:** The core deterministic state machine (built in Phase 2) must be significantly updated. It will need logic to handle compound state transitions, prioritize concurrent intents (e.g., does a `DISPUTE` freeze the invoice even if a `PARTIAL_PAYMENT` is offered?), or transition into hybrid states when multiple triggers fire simultaneously.

## 2. Centralized Enterprise Logging
**Current State:** The system utilizes the standard Python `logging` module, which outputs plain text logs. While sufficient for local debugging, it lacks the structure necessary for high-volume, concurrent background worker execution.

**Proposed Change:** Integrate a structured JSON logging library like `structlog`.
```python
import structlog
logger = structlog.get_logger()

# Example usage inside a worker
logger.info("processing_webhook", webhook_id=webhook_id, invoice_id=invoice_id)
```

**Impact & Requirements:**
- **Observability:** Structured JSON logs allow enterprise observability platforms (like Datadog, ELK, or Splunk) to parse and index log fields automatically.
- **Traceability:** Injecting `webhook_id` and `invoice_id` into the log context makes it mathematically trivial to trace the entire lifecycle of a specific payload across API gateways, Redis queues, and background workers during an incident.
