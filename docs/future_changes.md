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
