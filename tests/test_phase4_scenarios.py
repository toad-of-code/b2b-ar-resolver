import pytest
import hmac
import hashlib
import json
import os
import asyncio
from fastapi import Request, HTTPException
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock

from backend.api.dependencies import verify_razorpay_signature
from backend.main import app
from backend.models.schemas import RazorpayWebhookPayload
from backend.workers.tasks import retry_policy

# --- Test 1: Testing verify_razorpay_signature Directly ---

def test_verify_razorpay_signature_valid():
    # Setup
    secret = os.getenv("RAZORPAY_WEBHOOK_SECRET", "dummy_webhook_secret")
    payload = b'{"event": "payment.failed", "payload": {}}'
    
    # Calculate valid signature
    valid_signature = hmac.new(
        key=secret.encode(),
        msg=payload,
        digestmod=hashlib.sha256
    ).hexdigest()
    
    # Mock FastAPI Request
    mock_request = MagicMock(spec=Request)
    
    # In asyncio, we mock the awaitable body() method
    async def mock_body():
        return payload
    mock_request.body = mock_body
    
    # Execution
    result = asyncio.run(verify_razorpay_signature(request=mock_request, x_razorpay_signature=valid_signature))
    
    # Assertion
    assert result is True


def test_verify_razorpay_signature_invalid():
    mock_request = MagicMock(spec=Request)
    
    async def mock_body():
        return b'{"event": "payment.failed"}'
    mock_request.body = mock_body
    
    with pytest.raises(HTTPException) as excinfo:
        asyncio.run(verify_razorpay_signature(request=mock_request, x_razorpay_signature="invalid_signature"))
        
    assert excinfo.value.status_code == 401
    assert excinfo.value.detail == "Invalid signature"


def test_verify_razorpay_signature_missing():
    mock_request = MagicMock(spec=Request)
    
    with pytest.raises(HTTPException) as excinfo:
        asyncio.run(verify_razorpay_signature(request=mock_request, x_razorpay_signature=None))
        
    assert excinfo.value.status_code == 401
    assert excinfo.value.detail == "Missing signature"


# --- Test 2: Mocking the Redis Queue (task_queue.enqueue) ---

client = TestClient(app)

@patch("backend.api.routes.webhooks.task_queue")
def test_razorpay_webhook_endpoint(mock_task_queue):
    # Mock fetch_job to simulate job does not exist in Redis (no duplicate)
    mock_task_queue.fetch_job.return_value = None
    
    payload_dict = {"event": "payment.failed", "payload": {"payment": {"entity": {"id": "pay_test"}}}}
    raw_body = json.dumps(payload_dict)
    
    # Generate valid signature
    secret = os.getenv("RAZORPAY_WEBHOOK_SECRET", "dummy_webhook_secret")
    signature = hmac.new(key=secret.encode(), msg=raw_body.encode(), digestmod=hashlib.sha256).hexdigest()
    
    # Make POST request
    response = client.post(
        "/webhook/razorpay", 
        content=raw_body, 
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Signature": signature
        }
    )
    
    # Assertions
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    
    # Verify the Redis queue enqueue was called identically to our idempotency design
    expected_hash = hashlib.sha256(raw_body.encode()).hexdigest()
    mock_task_queue.enqueue.assert_called_once_with(
        'backend.workers.tasks.process_razorpay_event',
        payload_dict,
        job_id=expected_hash,
        unique=True,
        job_timeout=600,
        retry=retry_policy
    )


@patch("backend.api.routes.webhooks.task_queue")
def test_razorpay_webhook_payment_captured(mock_task_queue):
    mock_task_queue.fetch_job.return_value = None
    
    payload_dict = {
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": "pay_captured_123",
                    "invoice_id": "inv_captured_456",
                    "amount": 500000,
                    "method": "card",
                    "status": "captured"
                }
            }
        }
    }
    raw_body = json.dumps(payload_dict)
    secret = os.getenv("RAZORPAY_WEBHOOK_SECRET", "dummy_webhook_secret")
    signature = hmac.new(key=secret.encode(), msg=raw_body.encode(), digestmod=hashlib.sha256).hexdigest()
    
    response = client.post(
        "/webhook/razorpay",
        content=raw_body,
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Signature": signature
        }
    )
    
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    
    expected_hash = hashlib.sha256(raw_body.encode()).hexdigest()
    mock_task_queue.enqueue.assert_called_once_with(
        'backend.workers.tasks.process_payment_captured',
        payload_dict,
        job_id=expected_hash,
        unique=True,
        job_timeout=600,
        retry=retry_policy
    )



# --- Test 3: Pydantic Model Instantiation (Evolution Tolerance) ---

def test_pydantic_schema_evolution_tolerance():
    # Instantiate payload with extra undocumented fields
    payload = RazorpayWebhookPayload(
        event="payment.failed",
        payload={"dummy": "data"},
        random_unknown_field="hello" # Undocumented/future Razorpay field
    )
    
    # The instantiation above succeeds without raising a Pydantic ValidationError.
    
    # Verify that the schema safely dropped the unknown field when dumped
    dumped = payload.model_dump()
    assert "event" in dumped
    assert "random_unknown_field" not in dumped
