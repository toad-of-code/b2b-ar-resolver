import hmac
import hashlib
import os
from fastapi import Request, HTTPException, Header
import logging

logger = logging.getLogger(__name__)

async def verify_razorpay_signature(request: Request, x_razorpay_signature: str = Header(None)):
    secret = os.getenv("RAZORPAY_WEBHOOK_SECRET", "dummy_webhook_secret")
    
    if not x_razorpay_signature:
        logger.warning("Missing Razorpay signature in headers.")
        raise HTTPException(status_code=401, detail="Missing signature")
    
    payload = await request.body()
    expected_signature = hmac.new(
        key=secret.encode(),
        msg=payload,
        digestmod=hashlib.sha256
    ).hexdigest()
    
    if not hmac.compare_digest(expected_signature, x_razorpay_signature):
        logger.warning("Invalid Razorpay signature.")
        raise HTTPException(status_code=401, detail="Invalid signature")
    
    return True
