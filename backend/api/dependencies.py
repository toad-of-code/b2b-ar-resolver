import hashlib
import hmac
import logging
from fastapi import Header, HTTPException, Request
from backend.core.config import settings

logger = logging.getLogger(__name__)


async def verify_razorpay_signature(request: Request, x_razorpay_signature: str = Header(None)):
    if not settings.webhooks_enabled:
        raise HTTPException(status_code=403, detail="Webhooks are disabled in public demo mode.")

    secret = settings.RAZORPAY_WEBHOOK_SECRET
    if not secret:
        logger.error("RAZORPAY_WEBHOOK_SECRET is not configured; rejecting webhook.")
        raise HTTPException(status_code=503, detail="Webhook verification secret is not configured")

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
        digestmod=hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(expected_signature, x_razorpay_signature):
        logger.warning("Invalid Razorpay signature.")
        raise HTTPException(status_code=401, detail="Invalid signature")

    return True


async def verify_whatsapp_signature(request: Request, x_hub_signature_256: str = Header(None)):
    if not settings.webhooks_enabled:
        raise HTTPException(status_code=403, detail="Webhooks are disabled in public demo mode.")

    secret = settings.META_APP_SECRET
    if not secret:
        logger.error("META_APP_SECRET is not configured; rejecting WhatsApp webhook.")
        raise HTTPException(status_code=503, detail="WhatsApp webhook secret is not configured")

    if not x_hub_signature_256 or not x_hub_signature_256.startswith("sha256="):
        logger.warning("Missing or malformed WhatsApp X-Hub-Signature-256 header.")
        raise HTTPException(status_code=401, detail="Missing signature")

    payload = await request.body()
    request.state.body_hash = hashlib.sha256(payload).hexdigest()

    expected_sig = "sha256=" + hmac.new(
        key=secret.encode(),
        msg=payload,
        digestmod=hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(expected_sig, x_hub_signature_256):
        logger.warning("Invalid WhatsApp webhook signature.")
        raise HTTPException(status_code=401, detail="Invalid signature")

    return True
