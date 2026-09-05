import hmac
import hashlib
import os
from fastapi import Request, HTTPException, Header
from backend.core.config import settings
import logging

logger = logging.getLogger(__name__)

async def verify_razorpay_signature(request: Request, x_razorpay_signature: str = Header(None)):
    secret = settings.RAZORPAY_WEBHOOK_SECRET
    
    if not x_razorpay_signature:
        logger.warning("Missing Razorpay signature in headers.")
        raise HTTPException(status_code=401, detail="Missing signature")
    
    payload = await request.body()

    # OPT-005: Compute body hash once and store in request.state for reuse
    # by the webhook handler as the idempotency key.
    request.state.body_hash = hashlib.sha256(payload).hexdigest()

    expected_signature = hmac.new(
        key=secret.encode(),
        msg=payload,
        digestmod=hashlib.sha256
    ).hexdigest()
    
    if not hmac.compare_digest(expected_signature, x_razorpay_signature):
        logger.warning("Invalid Razorpay signature.")
        raise HTTPException(status_code=401, detail="Invalid signature")
    
    return True
