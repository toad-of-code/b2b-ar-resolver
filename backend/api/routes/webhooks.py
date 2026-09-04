from fastapi import APIRouter, Request, Depends
from backend.api.dependencies import verify_razorpay_signature
from backend.core.queue import task_queue
from backend.models.schemas import RazorpayWebhookPayload, WhatsAppWebhookPayload
import hashlib
from rq.exceptions import DuplicateJobError

router = APIRouter()

@router.post("/razorpay", dependencies=[Depends(verify_razorpay_signature)])
async def razorpay_webhook(payload: RazorpayWebhookPayload, request: Request):
    raw_body = await request.body()
    webhook_id = hashlib.sha256(raw_body).hexdigest()
    
    # Push to background worker with unique=True to enforce idempotency
    try:
        task_queue.enqueue(
            'backend.workers.tasks.process_razorpay_event', 
            payload.model_dump(), 
            job_id=webhook_id,
            unique=True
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
            unique=True
        )
    except DuplicateJobError:
        pass # Duplicate webhook detected, ignore idempotently
    
    # Return 200 OK instantly
    return {"status": "ok"}
