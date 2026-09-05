from fastapi import APIRouter, Request, Depends
from backend.api.dependencies import verify_razorpay_signature
from backend.core.queue import task_queue
from backend.models.schemas import RazorpayWebhookPayload, WhatsAppWebhookPayload
from backend.workers.tasks import retry_policy
import hashlib
from rq.exceptions import DuplicateJobError

router = APIRouter()

@router.post("/razorpay", dependencies=[Depends(verify_razorpay_signature)])
async def razorpay_webhook(payload: RazorpayWebhookPayload, request: Request):
    # OPT-005: Reuse body hash from signature verification instead of re-reading + re-hashing.
    webhook_id = request.state.body_hash
    
    event_type = payload.event
    # Push to background worker with unique=True to enforce idempotency
    try:
        if event_type == "payment.failed":
            task_queue.enqueue(
                'backend.workers.tasks.process_razorpay_event', 
                payload.model_dump(), 
                job_id=webhook_id,
                unique=True,
                job_timeout=600,
                retry=retry_policy
            )
        elif event_type == "payment.captured":
            task_queue.enqueue(
                'backend.workers.tasks.process_payment_captured', 
                payload.model_dump(), 
                job_id=webhook_id,
                unique=True,
                job_timeout=600,
                retry=retry_policy
            )
        elif event_type == "virtual_account.credited":
            task_queue.enqueue(
                'backend.workers.tasks.process_smart_collect_event', 
                payload.model_dump(), 
                job_id=webhook_id,
                unique=True,
                job_timeout=600,
                retry=retry_policy
            )
        elif event_type == "subscription.halted":
            task_queue.enqueue(
                'backend.workers.tasks.process_mandate_failure', 
                payload.model_dump(), 
                job_id=webhook_id,
                unique=True,
                job_timeout=600,
                retry=retry_policy
            )
    except DuplicateJobError:
        pass # Duplicate webhook detected, ignore idempotently
    
    # Return 200 OK instantly in <50ms
    return {"status": "ok"}

@router.post("/whatsapp")
async def whatsapp_webhook(payload: WhatsAppWebhookPayload, request: Request):
    raw_body = await request.body()
    webhook_id = hashlib.sha256(raw_body).hexdigest()
    
    # Push to background worker with unique=True
    try:
        task_queue.enqueue(
            'backend.workers.tasks.process_whatsapp_message', 
            payload.model_dump(), 
            job_id=webhook_id,
            unique=True,
            job_timeout=600,
            retry=retry_policy
        )
    except DuplicateJobError:
        pass # Duplicate webhook detected, ignore idempotently
    
    # Return 200 OK instantly
    return {"status": "ok"}
