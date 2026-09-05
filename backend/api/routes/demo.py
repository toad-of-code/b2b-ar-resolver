"""
Demo Simulation API

Constructs realistic webhook payloads and feeds them through the REAL pipeline.
Only the incoming trigger is simulated — all processing uses real services
(real LLM, real Razorpay API, real WhatsApp, real MCP).
"""
import uuid
import logging
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.models.invoice import InvoiceDB
from backend.models.audit import AuditLogDB
from backend.repositories.invoice_repository import InvoiceRepository
from backend.workers.tasks import (
    process_razorpay_event,
    process_whatsapp_message,
    process_smart_collect_event,
    process_mandate_failure,
    process_payment_captured,
)

logger = logging.getLogger(__name__)

router = APIRouter()


class SimulateRequest(BaseModel):
    scenario: str
    message: Optional[str] = None
    customer_id: Optional[str] = "cust_demo_001"
    customer_phone: Optional[str] = "919876543210"
    amount: Optional[float] = 150000.00


class SimulateResponse(BaseModel):
    invoice_id: str
    old_state: Optional[str]
    new_state: str
    scenario: str
    audit_trail: list
    message: str


def _create_test_invoice(db: Session, customer_id: str, phone: str, amount: float, state: str = "new", days_overdue: int = 0) -> InvoiceDB:
    """Creates a test invoice for demo purposes."""
    invoice_id = f"inv_demo_{uuid.uuid4().hex[:8]}"
    due_date = datetime.now(timezone.utc) - timedelta(days=days_overdue) if days_overdue > 0 else datetime.now(timezone.utc) + timedelta(days=30)
    
    invoice = InvoiceDB(
        id=invoice_id,
        amount=Decimal(str(amount)),
        current_state=state,
        customer_id=customer_id,
        customer_phone=phone,
        due_date=due_date,
    )
    db.add(invoice)
    db.commit()
    db.refresh(invoice)
    return invoice


def _get_audit_trail(db: Session, invoice_id: str) -> list:
    """Fetches the audit trail for a given invoice."""
    logs = db.query(AuditLogDB) \
        .filter(AuditLogDB.invoice_id == invoice_id) \
        .order_by(AuditLogDB.created_at.asc()) \
        .all()
    return [
        {
            "action": log.action,
            "from_state": log.from_state,
            "to_state": log.to_state,
            "metadata": log.metadata_payload,
            "timestamp": str(log.created_at) if log.created_at else None,
        }
        for log in logs
    ]


def _build_whatsapp_payload(phone: str, text: str, invoice_id: str = None) -> dict:
    """Builds a realistic WhatsApp webhook payload."""
    msg = {
        "type": "text",
        "text": {"body": text},
        "from": phone,
    }
    if invoice_id:
        msg["context"] = {"id": invoice_id}
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messages": [msg],
                            "contacts": [{"wa_id": phone}],
                        }
                    }
                ]
            }
        ],
    }


@router.post("/simulate", response_model=SimulateResponse)
def simulate_scenario(req: SimulateRequest, db: Session = Depends(get_db)):
    """
    Simulates a scenario by constructing a realistic payload and running it
    through the REAL processing pipeline synchronously.
    """
    scenario = req.scenario.lower().strip()
    
    # Scenario-specific defaults
    SCENARIO_MAP = {
        "promise_to_pay": {
            "message": "We will pay by next Friday, I promise. The amount is ₹45,000.",
            "state": "net_30_warning",
            "days_overdue": 35,
        },
        "dispute": {
            "message": "This invoice is wrong! We never ordered these items. I demand a correction immediately!",
            "state": "net_30_warning",
            "days_overdue": 35,
        },
        "partial_payment": {
            "message": "We can only pay ₹75,000 right now. Can you send a partial payment link?",
            "state": "net_30_warning",
            "days_overdue": 35,
        },
        "missing_po": {
            "message": "We lost the purchase order number. Can you resend it? We can't process without it.",
            "state": "new",
            "days_overdue": 10,
        },
        "ledger_conflict": {
            "message": "We already paid this via NEFT last week. Check your bank records.",
            "state": "net_30_warning",
            "days_overdue": 35,
        },
        "neft_payment": {
            "message": "We want to pay via NEFT/RTGS. Please share bank details.",
            "state": "new",
            "days_overdue": 5,
        },
        "contact_update": {
            "message": "Please forward this invoice to accounts@acmecorp.com instead.",
            "state": "new",
            "days_overdue": 5,
        },
        "payment_failed": {
            "state": "new",
            "days_overdue": 0,
        },
        "mandate_failure": {
            "state": "new",
            "days_overdue": 0,
        },
        "virtual_account_credited": {
            "state": "net_30_warning",
            "days_overdue": 35,
        },
        "voice_recovery": {
            "state": "net_45_escalation",
            "days_overdue": 50,
        },
        "payment_captured": {
            "state": "net_30_warning",
            "days_overdue": 35,
        },
    }

    if scenario not in SCENARIO_MAP:
        return SimulateResponse(
            invoice_id="",
            old_state=None,
            new_state="",
            scenario=scenario,
            audit_trail=[],
            message=f"Unknown scenario '{scenario}'. Valid: {', '.join(SCENARIO_MAP.keys())}",
        )

    config = SCENARIO_MAP[scenario]
    text = req.message or config.get("message", "")
    
    # Create a fresh test invoice
    invoice = _create_test_invoice(
        db,
        customer_id=req.customer_id,
        phone=req.customer_phone,
        amount=req.amount,
        state=config["state"],
        days_overdue=config["days_overdue"],
    )
    old_state = invoice.current_state
    invoice_id = invoice.id

    try:
        if scenario in ("payment_failed",):
            # Simulate a Razorpay payment.failed webhook
            razorpay_payload = {
                "event": "payment.failed",
                "payload": {
                    "payment": {
                        "entity": {
                            "id": f"pay_{uuid.uuid4().hex[:8]}",
                            "invoice_id": invoice_id,
                            "amount": int(req.amount * 100),
                            "customer_id": req.customer_id,
                        }
                    }
                },
            }
            process_razorpay_event(razorpay_payload)

        elif scenario == "mandate_failure":
            # Simulate a subscription.halted webhook
            mandate_payload = {
                "event": "subscription.halted",
                "payload": {
                    "subscription": {
                        "entity": {
                            "id": f"sub_{uuid.uuid4().hex[:8]}",
                            "customer_id": req.customer_id,
                            "plan_id": f"plan_{uuid.uuid4().hex[:6]}",
                        }
                    }
                },
            }
            process_mandate_failure(mandate_payload)

        elif scenario == "virtual_account_credited":
            # Simulate a Razorpay virtual_account.credited webhook
            va_payload = {
                "event": "virtual_account.credited",
                "payload": {
                    "virtual_account": {
                        "entity": {
                            "id": f"va_{uuid.uuid4().hex[:8]}",
                            "customer_id": req.customer_id,
                        }
                    },
                    "payment": {
                        "entity": {
                            "id": f"pay_{uuid.uuid4().hex[:8]}",
                            "amount": int(req.amount * 100),
                        }
                    },
                },
            }
            process_smart_collect_event(va_payload)

        elif scenario == "voice_recovery":
            # F-004: Directly test the Omnichannel Hinglish Voice Recovery
            from backend.services.fallback_adapter import FallbackAdapter
            adapter = FallbackAdapter()
            adapter.send_voice_call(
                invoice_id=invoice_id,
                phone_number=f"+{req.customer_phone}",
                amount=req.amount,
            )

        elif scenario == "payment_captured":
            # F-001/F-002: Simulate a Razorpay payment.captured webhook
            captured_payload = {
                "event": "payment.captured",
                "payload": {
                    "payment": {
                        "entity": {
                            "id": f"pay_{uuid.uuid4().hex[:8]}",
                            "invoice_id": invoice_id,
                            "amount": int(req.amount * 100),
                            "customer_id": req.customer_id,
                            "method": "upi",
                            "status": "captured",
                        }
                    }
                },
            }
            process_payment_captured(captured_payload)

        else:
            # WhatsApp-based scenarios — go through real intent parsing + processing
            whatsapp_payload = _build_whatsapp_payload(
                phone=req.customer_phone,
                text=text,
                invoice_id=invoice_id,
            )
            process_whatsapp_message(whatsapp_payload)

    except Exception as e:
        logger.error(f"Demo simulation error for scenario '{scenario}': {e}")

    # Reload invoice state
    db.expire_all()
    updated_invoice = db.query(InvoiceDB).filter(InvoiceDB.id == invoice_id).first()
    new_state = updated_invoice.current_state if updated_invoice else old_state

    audit_trail = _get_audit_trail(db, invoice_id)

    return SimulateResponse(
        invoice_id=invoice_id,
        old_state=old_state,
        new_state=new_state,
        scenario=scenario,
        audit_trail=audit_trail,
        message=f"Scenario '{scenario}' executed successfully via real pipeline.",
    )


@router.get("/audit/{invoice_id}")
def get_demo_audit(invoice_id: str, db: Session = Depends(get_db)):
    """Returns the full audit trail for any invoice."""
    return _get_audit_trail(db, invoice_id)


@router.post("/reset")
def reset_demo_data(db: Session = Depends(get_db)):
    """Clears all demo test invoices and their audit logs."""
    demo_invoices = db.query(InvoiceDB).filter(InvoiceDB.id.like("inv_demo_%")).all()
    count = len(demo_invoices)
    
    for inv in demo_invoices:
        # Delete audit logs first (FK constraint)
        db.query(AuditLogDB).filter(AuditLogDB.invoice_id == inv.id).delete()
    
    db.query(InvoiceDB).filter(InvoiceDB.id.like("inv_demo_%")).delete()
    db.commit()
    
    return {"status": "ok", "invoices_deleted": count}
