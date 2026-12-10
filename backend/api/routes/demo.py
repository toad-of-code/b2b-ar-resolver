"""
Demo Simulation API

Constructs realistic webhook payloads and feeds them through the pipeline.
In PUBLIC_DEMO_MODE / MOCK_EXTERNAL_SERVICES mode, all external services
(LLM, Razorpay, WhatsApp, SES, Twilio, Slack) are simulated locally with zero cost.
"""
import hmac
import logging
import time
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from rq.exceptions import NoSuchJobError
from rq.job import Job
from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.core.database import get_db
from backend.core.queue import redis_conn, task_queue
from backend.core.session import get_session_invoice_prefix, get_session_tag
from backend.models.audit import AuditLogDB
from backend.models.invoice import InvoiceDB
from backend.workers.tasks import (
    process_mandate_failure,
    process_payment_captured,
    process_razorpay_event,
    process_smart_collect_event,
    process_whatsapp_message,
    retry_policy,
)

logger = logging.getLogger(__name__)

router = APIRouter()

# In-memory fallback rate limiter when Redis is unavailable (e.g. unit tests)
_local_rate_buckets: dict[str, list[float]] = defaultdict(list)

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


class SimulateRequest(BaseModel):
    scenario: str = Field(..., min_length=1, max_length=64)
    message: Optional[str] = Field(None, max_length=1000)
    customer_id: Optional[str] = Field("cust_demo_001", max_length=64)
    customer_phone: Optional[str] = Field("919876543210", max_length=20)
    amount: Optional[float] = Field(150000.00, gt=0, le=100_000_000)


class SimulateResponse(BaseModel):
    invoice_id: str
    old_state: Optional[str]
    new_state: str
    scenario: str
    audit_trail: list
    message: str
    simulated: bool = False


class AsyncSimulateResponse(BaseModel):
    job_id: str
    invoice_id: str
    scenario: str
    status: str
    simulated: bool = False


def _resolve_session_tag(request: Optional[Request]) -> Optional[str]:
    tag = get_session_tag(request)
    if tag:
        return tag
    if settings.PUBLIC_DEMO_MODE:
        # Generate an ephemeral unguessable tag if caller omitted X-Demo-Session in public mode
        return uuid.uuid4().hex[:16]
    return None


def _enforce_rate_limit(request: Request) -> None:
    limit = settings.DEMO_RATE_LIMIT_PER_MIN
    if limit <= 0:
        return

    client_ip = request.client.host if request.client else "unknown"
    key = f"demo_rl:{client_ip}:{int(time.time() // 60)}"

    try:
        count = redis_conn.incr(key)
        if count == 1:
            redis_conn.expire(key, 65)
        if count > limit:
            raise HTTPException(status_code=429, detail="Demo rate limit exceeded. Please retry in a minute.")
        return
    except HTTPException:
        raise
    except Exception:
        # Fallback to in-memory window if Redis is unavailable (e.g., unit tests)
        now = time.time()
        window_start = now - 60.0
        bucket = [ts for ts in _local_rate_buckets[client_ip] if ts >= window_start]
        if len(bucket) >= limit:
            raise HTTPException(status_code=429, detail="Demo rate limit exceeded. Please retry in a minute.")
        bucket.append(now)
        _local_rate_buckets[client_ip] = bucket


def _prune_demo_invoices(db: Session) -> int:
    """
    Bounded retention cleanup for synthetic demo records (`inv_demo_%`).
    Prunes expired or excess synthetic invoices to prevent unbounded DB growth,
    while never touching non-demo invoices or their audit records.
    """
    prune_ids: set[str] = set()

    demo_like = "inv\\_demo\\_%"
    if settings.DEMO_RETENTION_HOURS > 0:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=settings.DEMO_RETENTION_HOURS)
        expired_rows = (
            db.query(InvoiceDB.id)
            .filter(InvoiceDB.id.like(demo_like, escape="\\"), InvoiceDB.created_at < cutoff)
            .all()
        )
        prune_ids.update(row[0] for row in expired_rows)

    if settings.DEMO_MAX_INVOICES > 0:
        total_demo = db.query(InvoiceDB.id).filter(InvoiceDB.id.like(demo_like, escape="\\")).count()
        excess = total_demo - len(prune_ids) - settings.DEMO_MAX_INVOICES
        if excess > 0:
            query = db.query(InvoiceDB.id).filter(InvoiceDB.id.like(demo_like, escape="\\"))
            if prune_ids:
                query = query.filter(~InvoiceDB.id.in_(prune_ids))
            oldest_rows = query.order_by(InvoiceDB.created_at.asc()).limit(excess).all()
            prune_ids.update(row[0] for row in oldest_rows)

    if not prune_ids:
        return 0

    id_list = list(prune_ids)
    db.query(AuditLogDB).filter(AuditLogDB.invoice_id.in_(id_list)).delete(synchronize_session=False)
    deleted = db.query(InvoiceDB).filter(InvoiceDB.id.in_(id_list)).delete(synchronize_session=False)
    db.commit()
    logger.info("Pruned %d expired/excess synthetic demo invoices.", deleted)
    return deleted


def _create_test_invoice(
    db: Session,
    customer_id: str,
    phone: str,
    amount: float,
    state: str = "new",
    days_overdue: int = 0,
    session_tag: Optional[str] = None,
) -> InvoiceDB:
    """Creates a synthetic test invoice for demo purposes."""
    if settings.PUBLIC_DEMO_MODE:
        try:
            _prune_demo_invoices(db)
        except Exception as exc:
            logger.warning("Bounded demo cleanup skipped due to error: %s", exc)
            db.rollback()

    if session_tag:
        invoice_id = f"inv_demo_{session_tag}_{uuid.uuid4().hex[:6]}"
    else:
        invoice_id = f"inv_demo_{uuid.uuid4().hex[:8]}"
    due_date = (
        datetime.now(timezone.utc) - timedelta(days=days_overdue)
        if days_overdue > 0
        else datetime.now(timezone.utc) + timedelta(days=30)
    )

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
    logs = (
        db.query(AuditLogDB)
        .filter(AuditLogDB.invoice_id == invoice_id)
        .order_by(AuditLogDB.created_at.asc())
        .all()
    )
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


def _build_scenario_dispatch(scenario: str, req: SimulateRequest, invoice_id: str, text: str, effective_customer_id: str):
    """Returns (task_func, task_path, args_tuple) for a validated scenario."""
    if scenario == "payment_failed":
        payload = {
            "event": "payment.failed",
            "payload": {
                "payment": {
                    "entity": {
                        "id": f"pay_{uuid.uuid4().hex[:8]}",
                        "invoice_id": invoice_id,
                        "amount": int(req.amount * 100),
                        "customer_id": effective_customer_id,
                    }
                }
            },
        }
        return process_razorpay_event, "backend.workers.tasks.process_razorpay_event", (payload,)

    if scenario == "mandate_failure":
        payload = {
            "event": "subscription.halted",
            "payload": {
                "subscription": {
                    "entity": {
                        "id": f"sub_{uuid.uuid4().hex[:8]}",
                        "customer_id": effective_customer_id,
                        "plan_id": f"plan_{uuid.uuid4().hex[:6]}",
                    }
                }
            },
        }
        return process_mandate_failure, "backend.workers.tasks.process_mandate_failure", (payload,)

    if scenario == "virtual_account_credited":
        payload = {
            "event": "virtual_account.credited",
            "payload": {
                "virtual_account": {
                    "entity": {
                        "id": f"va_{uuid.uuid4().hex[:8]}",
                        "customer_id": effective_customer_id,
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
        return process_smart_collect_event, "backend.workers.tasks.process_smart_collect_event", (payload,)

    if scenario == "voice_recovery":
        from backend.services.fallback_adapter import deferred_voice_call
        return (
            deferred_voice_call,
            "backend.services.fallback_adapter.deferred_voice_call",
            (invoice_id, f"+{req.customer_phone}", req.amount),
        )

    if scenario == "payment_captured":
        payload = {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": f"pay_{uuid.uuid4().hex[:8]}",
                        "invoice_id": invoice_id,
                        "amount": int(req.amount * 100),
                        "customer_id": effective_customer_id,
                        "method": "upi",
                        "status": "captured",
                    }
                }
            },
        }
        return process_payment_captured, "backend.workers.tasks.process_payment_captured", (payload,)

    whatsapp_payload = _build_whatsapp_payload(
        phone=req.customer_phone,
        text=text,
        invoice_id=invoice_id,
    )
    return process_whatsapp_message, "backend.workers.tasks.process_whatsapp_message", (whatsapp_payload,)


@router.post("/simulate", response_model=SimulateResponse)
def simulate_scenario(req: SimulateRequest, request: Request, db: Session = Depends(get_db)):
    """
    Simulates a scenario synchronously for UI compatibility.
    External services are simulated when MOCK_EXTERNAL_SERVICES or PUBLIC_DEMO_MODE is enabled.
    """
    _enforce_rate_limit(request)
    scenario = req.scenario.lower().strip()

    if scenario not in SCENARIO_MAP:
        return SimulateResponse(
            invoice_id="",
            old_state=None,
            new_state="",
            scenario=scenario,
            audit_trail=[],
            message=f"Unknown scenario '{scenario}'. Valid: {', '.join(SCENARIO_MAP.keys())}",
            simulated=settings.should_mock_external,
        )

    config = SCENARIO_MAP[scenario]
    text = req.message or config.get("message", "")
    session_tag = _resolve_session_tag(request)
    effective_customer_id = f"{req.customer_id}_{session_tag}" if session_tag else req.customer_id

    invoice = _create_test_invoice(
        db,
        customer_id=effective_customer_id,
        phone=req.customer_phone,
        amount=req.amount,
        state=config["state"],
        days_overdue=config["days_overdue"],
        session_tag=session_tag,
    )
    old_state = invoice.current_state
    invoice_id = invoice.id

    try:
        if scenario == "voice_recovery":
            from backend.services.fallback_adapter import FallbackAdapter
            adapter = FallbackAdapter()
            adapter.send_voice_call(
                invoice_id=invoice_id,
                phone_number=f"+{req.customer_phone}",
                amount=req.amount,
            )
        else:
            task_func, _, args = _build_scenario_dispatch(scenario, req, invoice_id, text, effective_customer_id)
            task_func(*args)
    except Exception as e:
        logger.error(f"Demo simulation error for scenario '{scenario}': {e}")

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
        message=f"Scenario '{scenario}' executed ({'simulated external services' if settings.should_mock_external else 'live pipeline'}).",
        simulated=settings.should_mock_external,
    )


@router.post("/simulate-async", response_model=AsyncSimulateResponse)
def simulate_scenario_async(req: SimulateRequest, request: Request, db: Session = Depends(get_db)):
    """
    Queues a demo scenario onto the real RQ worker (`b2b_tasks`) and returns a job_id
    for status polling via GET /api/v1/demo/jobs/{job_id}.
    """
    _enforce_rate_limit(request)
    scenario = req.scenario.lower().strip()

    if scenario not in SCENARIO_MAP:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown scenario '{scenario}'. Valid: {', '.join(SCENARIO_MAP.keys())}",
        )

    config = SCENARIO_MAP[scenario]
    text = req.message or config.get("message", "")
    session_tag = _resolve_session_tag(request)
    effective_customer_id = f"{req.customer_id}_{session_tag}" if session_tag else req.customer_id

    invoice = _create_test_invoice(
        db,
        customer_id=effective_customer_id,
        phone=req.customer_phone,
        amount=req.amount,
        state=config["state"],
        days_overdue=config["days_overdue"],
        session_tag=session_tag,
    )
    invoice_id = invoice.id
    _, task_path, args = _build_scenario_dispatch(scenario, req, invoice_id, text, effective_customer_id)

    job = task_queue.enqueue(
        task_path,
        *args,
        job_timeout=120,
        retry=retry_policy,
        meta={"invoice_id": invoice_id, "scenario": scenario, "session_tag": session_tag},
    )

    return AsyncSimulateResponse(
        job_id=job.id,
        invoice_id=invoice_id,
        scenario=scenario,
        status=job.get_status(refresh=False) or "queued",
        simulated=settings.should_mock_external,
    )


@router.get("/jobs/{job_id}")
def get_demo_job_status(job_id: str, request: Request, db: Session = Depends(get_db)):
    """Polls an RQ-queued demo job and returns its status and invoice audit trail."""
    try:
        job = Job.fetch(job_id, connection=redis_conn)
    except NoSuchJobError:
        raise HTTPException(status_code=404, detail="Job not found")

    meta = job.meta or {}
    invoice_id = meta.get("invoice_id")
    if settings.PUBLIC_DEMO_MODE:
        session_tag = get_session_tag(request)
        expected_tag = meta.get("session_tag") or ""
        if not session_tag or not expected_tag or not hmac.compare_digest(expected_tag, session_tag):
            raise HTTPException(status_code=403, detail="Access denied for this demo session.")

    status = job.get_status(refresh=True)
    invoice = db.query(InvoiceDB).filter(InvoiceDB.id == invoice_id).first() if invoice_id else None
    audit_trail = _get_audit_trail(db, invoice_id) if invoice_id else []

    return {
        "job_id": job_id,
        "status": status,
        "scenario": meta.get("scenario"),
        "invoice_id": invoice_id,
        "new_state": invoice.current_state if invoice else None,
        "audit_trail": audit_trail,
        "simulated": settings.should_mock_external,
    }


@router.get("/audit/{invoice_id}")
def get_demo_audit(invoice_id: str, request: Request, db: Session = Depends(get_db)):
    """Returns the full audit trail for a synthetic invoice."""
    if settings.PUBLIC_DEMO_MODE:
        expected_prefix = get_session_invoice_prefix(request)
        if not expected_prefix or not invoice_id.startswith(expected_prefix):
            raise HTTPException(status_code=403, detail="Access denied for this demo session.")
    return _get_audit_trail(db, invoice_id)


@router.post("/reset")
def reset_demo_data(
    db: Session = Depends(get_db),
    x_demo_admin_token: Optional[str] = Header(default=None),
):
    """
    Clears synthetic demo test invoices (`inv_demo_%`).
    Disabled in PUBLIC_DEMO_MODE unless ENABLE_DEMO_RESET=True and a valid X-Demo-Admin-Token is provided.
    Never deletes real (non-demo) invoices or audit records.
    """
    if settings.PUBLIC_DEMO_MODE:
        if not settings.ENABLE_DEMO_RESET:
            raise HTTPException(status_code=403, detail="Demo reset is disabled in public mode.")
        if not settings.DEMO_ADMIN_TOKEN or not x_demo_admin_token or not hmac.compare_digest(
            x_demo_admin_token, settings.DEMO_ADMIN_TOKEN
        ):
            raise HTTPException(status_code=401, detail="Invalid or missing demo admin token.")

    demo_like = "inv\\_demo\\_%"
    demo_invoices = db.query(InvoiceDB).filter(InvoiceDB.id.like(demo_like, escape="\\")).all()
    count = len(demo_invoices)

    for inv in demo_invoices:
        db.query(AuditLogDB).filter(AuditLogDB.invoice_id == inv.id).delete()

    db.query(InvoiceDB).filter(InvoiceDB.id.like(demo_like, escape="\\")).delete(synchronize_session=False)
    db.commit()

    return {"status": "ok", "invoices_deleted": count}
