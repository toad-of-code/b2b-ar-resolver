import hashlib
import hmac
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from rq.exceptions import DuplicateJobError

from backend.api.dependencies import verify_razorpay_signature, verify_whatsapp_signature
from backend.core.config import settings
from backend.core.queue import task_queue
from backend.models.schemas import RazorpayWebhookPayload, WhatsAppWebhookPayload
from backend.workers.tasks import retry_policy

router = APIRouter()

SUPPORTED_RAZORPAY_EVENTS = {
    "payment.failed": "backend.workers.tasks.process_razorpay_event",
    "payment.captured": "backend.workers.tasks.process_payment_captured",
    "virtual_account.credited": "backend.workers.tasks.process_smart_collect_event",
    "subscription.halted": "backend.workers.tasks.process_mandate_failure",
}


@router.post("/razorpay", dependencies=[Depends(verify_razorpay_signature)])
async def razorpay_webhook(payload: RazorpayWebhookPayload, request: Request):
    webhook_id = request.state.body_hash
    event_type = payload.event

    task_name = SUPPORTED_RAZORPAY_EVENTS.get(event_type)
    if not task_name:
        raise HTTPException(status_code=400, detail=f"Unsupported Razorpay event: {event_type}")

    try:
        task_queue.enqueue(
            task_name,
            payload.model_dump(),
            job_id=webhook_id,
            unique=True,
            job_timeout=600,
            retry=retry_policy,
        )
    except DuplicateJobError:
        pass  # Duplicate webhook detected, ignore idempotently

    return {"status": "ok"}


@router.get("/whatsapp")
async def whatsapp_webhook_verify(
    hub_mode: str = Query(default="", alias="hub.mode"),
    hub_verify_token: str = Query(default="", alias="hub.verify_token"),
    hub_challenge: str = Query(default="", alias="hub.challenge"),
):
    if not settings.webhooks_enabled:
        raise HTTPException(status_code=403, detail="Webhooks are disabled in public demo mode.")

    if not settings.META_VERIFY_TOKEN:
        raise HTTPException(status_code=503, detail="META_VERIFY_TOKEN is not configured")

    if hub_mode == "subscribe" and hmac.compare_digest(hub_verify_token, settings.META_VERIFY_TOKEN):
        return PlainTextResponse(content=hub_challenge, status_code=200)

    raise HTTPException(status_code=403, detail="Invalid verification token")


@router.post("/whatsapp", dependencies=[Depends(verify_whatsapp_signature)])
async def whatsapp_webhook(payload: WhatsAppWebhookPayload, request: Request):
    webhook_id = getattr(request.state, "body_hash", None)
    if not webhook_id:
        raw_body = await request.body()
        webhook_id = hashlib.sha256(raw_body).hexdigest()

    try:
        task_queue.enqueue(
            "backend.workers.tasks.process_whatsapp_message",
            payload.model_dump(),
            job_id=webhook_id,
            unique=True,
            job_timeout=600,
            retry=retry_policy,
        )
    except DuplicateJobError:
        pass  # Duplicate webhook detected, ignore idempotently

    return {"status": "ok"}
