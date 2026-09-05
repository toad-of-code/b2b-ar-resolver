from pydantic import BaseModel, Field, ConfigDict
from typing import Optional
from enum import Enum

class IntentType(str, Enum):
    PROMISE_TO_PAY = "PROMISE_TO_PAY"
    MISSING_PO = "MISSING_PO"
    DISPUTE = "DISPUTE"
    PARTIAL_PAYMENT = "PARTIAL_PAYMENT"
    LEDGER_CONFLICT = "LEDGER_CONFLICT"
    PAYMENT_METHOD_CONSTRAINT = "PAYMENT_METHOD_CONSTRAINT"
    PAYMENT_CONTACT_UPDATE = "PAYMENT_CONTACT_UPDATE"
    UNKNOWN = "UNKNOWN"

class B2BUserIntent(BaseModel):
    intent_type: IntentType = Field(
        ..., 
        description="The classified intent of the user's message."
    )
    extracted_amount: Optional[float] = Field(
        None, 
        description="Any payment amount mentioned by the user."
    )
    promise_date: Optional[str] = Field(
        None, 
        description="The date the user promises to pay (if applicable), strictly formatted as YYYY-MM-DD."
    )
    contact_email: Optional[str] = Field(
        None,
        description="New contact email address extracted if intent is PAYMENT_CONTACT_UPDATE."
    )
    is_angry: bool = Field(
        False, 
        description="Whether the user exhibits a very angry, hostile, or frustrated sentiment."
    )

class RazorpayWebhookPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    event: str
    payload: dict

class WhatsAppWebhookPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    object: str
    entry: list
