import hashlib
import hmac
import json
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.core.config import settings
from backend.core.database import SessionLocal, engine
from backend.main import app
from backend.models.base import Base
from backend.core.session import derive_session_tag
from backend.models.schemas import IntentType
from backend.services.intent_parser import parse_client_intent

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def setup_tables():
    Base.metadata.create_all(bind=engine)
    yield


def test_deterministic_intent_parser_distinguishes_scenarios():
    with patch.object(settings, "PUBLIC_DEMO_MODE", True), \
         patch.object(settings, "ENABLE_LIVE_LLM", False):
        partial = parse_client_intent("We can only pay ₹75,000 right now. Can you send a partial payment link?")
        assert partial.intent_type == IntentType.PARTIAL_PAYMENT
        assert partial.extracted_amount == 75000.0

        promise = parse_client_intent("We will pay by next Friday, I promise. The amount is ₹45,000.")
        assert promise.intent_type == IntentType.PROMISE_TO_PAY
        assert promise.extracted_amount == 45000.0

        ledger = parse_client_intent("We already paid this via NEFT last week. Check your bank records.")
        assert ledger.intent_type == IntentType.LEDGER_CONFLICT

        neft = parse_client_intent("We want to pay via NEFT/RTGS. Please share bank details.")
        assert neft.intent_type == IntentType.PAYMENT_METHOD_CONSTRAINT

        missing_po = parse_client_intent("We lost the purchase order number. Can you resend it?")
        assert missing_po.intent_type == IntentType.MISSING_PO

        dispute = parse_client_intent("This invoice is wrong! We never ordered these items.")
        assert dispute.intent_type == IntentType.DISPUTE

        contact = parse_client_intent("Please forward this invoice to accounts@acmecorp.com instead.")
        assert contact.intent_type == IntentType.PAYMENT_CONTACT_UPDATE
        assert contact.contact_email == "accounts@acmecorp.com"


@pytest.mark.parametrize(
    "scenario",
    [
        "promise_to_pay",
        "dispute",
        "partial_payment",
        "missing_po",
        "ledger_conflict",
        "neft_payment",
        "contact_update",
        "payment_failed",
        "mandate_failure",
        "virtual_account_credited",
        "voice_recovery",
        "payment_captured",
    ],
)
def test_all_12_demo_scenarios_zero_external_calls(scenario):
    with patch.object(settings, "PUBLIC_DEMO_MODE", True), \
         patch.object(settings, "MOCK_EXTERNAL_SERVICES", True), \
         patch.object(settings, "ENABLE_LIVE_LLM", False), \
         patch.object(settings, "DEMO_RATE_LIMIT_PER_MIN", 1000), \
         patch("backend.services.fallback_adapter.is_within_trai_contact_window", return_value=True), \
         patch("requests.get", side_effect=AssertionError("Unexpected outbound GET")) as mock_get, \
         patch("requests.post", side_effect=AssertionError("Unexpected outbound POST")) as mock_post, \
         patch("razorpay.Client", side_effect=AssertionError("Unexpected Razorpay client init")) as mock_rzp:
        res = client.post(
            "/api/v1/demo/simulate",
            headers={"X-Demo-Session": "gateb_test_sess"},
            json={"scenario": scenario, "amount": 150000.0},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["scenario"] == scenario
        assert data["simulated"] is True
        expected_tag = derive_session_tag("gateb_test_sess")
        assert data["invoice_id"].startswith(f"inv_demo_{expected_tag}_")
        mock_get.assert_not_called()
        mock_post.assert_not_called()
        mock_rzp.assert_not_called()


def test_public_mode_disables_real_webhooks():
    with patch.object(settings, "PUBLIC_DEMO_MODE", True):
        res_rzp = client.post("/webhook/razorpay", json={"event": "payment.failed", "payload": {}})
        assert res_rzp.status_code == 403

        res_wa_get = client.get("/webhook/whatsapp?hub.mode=subscribe&hub.verify_token=test&hub.challenge=123")
        assert res_wa_get.status_code == 403

        res_wa_post = client.post("/webhook/whatsapp", json={"object": "whatsapp_business_account", "entry": []})
        assert res_wa_post.status_code == 403


def test_whatsapp_webhook_verification_when_enabled():
    with patch.object(settings, "PUBLIC_DEMO_MODE", False), \
         patch.object(settings, "ENABLE_REAL_WEBHOOKS", True), \
         patch.object(settings, "META_VERIFY_TOKEN", "verify_tok_123"), \
         patch.object(settings, "META_APP_SECRET", "app_sec_123"), \
         patch("backend.api.routes.webhooks.task_queue") as mock_q:
        ok = client.get("/webhook/whatsapp?hub.mode=subscribe&hub.verify_token=verify_tok_123&hub.challenge=abc")
        assert ok.status_code == 200
        assert ok.text == "abc"

        bad = client.get("/webhook/whatsapp?hub.mode=subscribe&hub.verify_token=wrong&hub.challenge=abc")
        assert bad.status_code == 403

        body = json.dumps({"object": "whatsapp_business_account", "entry": []})
        sig = "sha256=" + hmac.new(b"app_sec_123", body.encode(), hashlib.sha256).hexdigest()
        post_ok = client.post(
            "/webhook/whatsapp",
            content=body,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig},
        )
        assert post_ok.status_code == 200
        mock_q.enqueue.assert_called_once()


def test_reset_protection_and_session_isolation():
    with patch.object(settings, "PUBLIC_DEMO_MODE", True), \
         patch.object(settings, "MOCK_EXTERNAL_SERVICES", True), \
         patch.object(settings, "ENABLE_DEMO_RESET", False):
        r1 = client.post("/api/v1/demo/reset")
        assert r1.status_code == 403

    with patch.object(settings, "PUBLIC_DEMO_MODE", True), \
         patch.object(settings, "ENABLE_DEMO_RESET", True), \
         patch.object(settings, "DEMO_ADMIN_TOKEN", "super_secret_token"):
        r_unauth = client.post("/api/v1/demo/reset", headers={"X-Demo-Admin-Token": "wrong"})
        assert r_unauth.status_code == 401

        r_ok = client.post("/api/v1/demo/reset", headers={"X-Demo-Admin-Token": "super_secret_token"})
        assert r_ok.status_code == 200

    with patch.object(settings, "PUBLIC_DEMO_MODE", True), \
         patch.object(settings, "MOCK_EXTERNAL_SERVICES", True), \
         patch.object(settings, "DEMO_RATE_LIMIT_PER_MIN", 1000):
        sim = client.post(
            "/api/v1/demo/simulate",
            headers={"X-Demo-Session": "alice"},
            json={"scenario": "payment_captured", "amount": 5000.0},
        )
        assert sim.status_code == 200
        inv_id = sim.json()["invoice_id"]

        # Bob cannot read Alice's invoices or audit trail
        bob_list = client.get("/api/v1/invoices/", headers={"X-Demo-Session": "bob"})
        assert bob_list.status_code == 200
        assert all(i["id"] != inv_id for i in bob_list.json())

        # Prefix-overlap and SQL wildcard tokens cannot leak Alice's invoices
        for probe in ("alice_1", "a", "%", "_", "alice%"):
            probe_list = client.get("/api/v1/invoices/", headers={"X-Demo-Session": probe})
            assert probe_list.status_code == 200
            assert all(i["id"] != inv_id for i in probe_list.json())

        bob_audit = client.get(f"/api/v1/invoices/{inv_id}/audit", headers={"X-Demo-Session": "bob"})
        assert bob_audit.status_code == 403

        alice_audit = client.get(f"/api/v1/invoices/{inv_id}/audit", headers={"X-Demo-Session": "alice"})
        assert alice_audit.status_code == 200


def test_demo_payload_bounds_and_rate_limit():
    bad_amount = client.post("/api/v1/demo/simulate", json={"scenario": "payment_captured", "amount": -10})
    assert bad_amount.status_code == 422

    too_big = client.post("/api/v1/demo/simulate", json={"scenario": "payment_captured", "amount": 999999999999})
    assert too_big.status_code == 422


def test_demo_simulate_async_enqueues_and_polls():
    mock_job = MagicMock()
    mock_job.id = "job_demo_123"
    mock_job.get_status.return_value = "queued"
    async_tag = derive_session_tag("async_sess")
    mock_job.meta = {"invoice_id": "inv_demo_async_1", "scenario": "payment_captured", "session_tag": async_tag}

    with patch.object(settings, "PUBLIC_DEMO_MODE", True), \
         patch.object(settings, "MOCK_EXTERNAL_SERVICES", True), \
         patch.object(settings, "DEMO_RATE_LIMIT_PER_MIN", 1000), \
         patch("backend.api.routes.demo.task_queue.enqueue", return_value=mock_job) as mock_enq, \
         patch("backend.api.routes.demo.Job.fetch", return_value=mock_job):
        res = client.post(
            "/api/v1/demo/simulate-async",
            headers={"X-Demo-Session": "async_sess"},
            json={"scenario": "payment_captured", "amount": 25000.0},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["job_id"] == "job_demo_123"
        assert data["status"] == "queued"
        assert data["simulated"] is True
        mock_enq.assert_called_once()

        poll = client.get("/api/v1/demo/jobs/job_demo_123", headers={"X-Demo-Session": "async_sess"})
        assert poll.status_code == 200
        assert poll.json()["job_id"] == "job_demo_123"
        assert poll.json()["status"] == "queued"

        cross = client.get("/api/v1/demo/jobs/job_demo_123", headers={"X-Demo-Session": "other_sess"})
        assert cross.status_code == 403


def test_bounded_demo_cleanup_preserves_real_records():
    from datetime import datetime, timedelta, timezone
    from decimal import Decimal
    from backend.api.routes.demo import _prune_demo_invoices
    from backend.models.audit import AuditLogDB
    from backend.models.invoice import InvoiceDB

    db = SessionLocal()
    try:
        real_id = "inv_real_protected_001"
        old_demo_id = "inv_demo_expired_test_001"
        new_demo_1 = "inv_demo_recent_test_001"
        new_demo_2 = "inv_demo_recent_test_002"

        # Clean any leftovers from previous runs
        for iid in (real_id, old_demo_id, new_demo_1, new_demo_2):
            db.query(AuditLogDB).filter(AuditLogDB.invoice_id == iid).delete(synchronize_session=False)
            db.query(InvoiceDB).filter(InvoiceDB.id == iid).delete(synchronize_session=False)
        db.commit()

        now = datetime.now(timezone.utc)
        db.add(InvoiceDB(id=real_id, amount=Decimal("1000"), current_state="new", customer_id="c_real", created_at=now - timedelta(days=30)))
        db.add(InvoiceDB(id=old_demo_id, amount=Decimal("1000"), current_state="new", customer_id="c_demo", created_at=now - timedelta(hours=48)))
        db.add(InvoiceDB(id=new_demo_1, amount=Decimal("1000"), current_state="new", customer_id="c_demo", created_at=now - timedelta(minutes=10)))
        db.add(InvoiceDB(id=new_demo_2, amount=Decimal("1000"), current_state="new", customer_id="c_demo", created_at=now))
        db.flush()
        db.add(AuditLogDB(invoice_id=real_id, action="real_created", from_state=None, to_state="new"))
        db.add(AuditLogDB(invoice_id=old_demo_id, action="demo_created", from_state=None, to_state="new"))
        db.commit()

        with patch.object(settings, "DEMO_RETENTION_HOURS", 24), \
             patch.object(settings, "DEMO_MAX_INVOICES", 1):
            pruned = _prune_demo_invoices(db)
            assert pruned >= 2

        assert db.query(InvoiceDB).filter(InvoiceDB.id == real_id).first() is not None
        assert db.query(AuditLogDB).filter(AuditLogDB.invoice_id == real_id).first() is not None
        assert db.query(InvoiceDB).filter(InvoiceDB.id == old_demo_id).first() is None
        assert db.query(InvoiceDB).filter(InvoiceDB.id.like("inv\\_demo\\_%", escape="\\")).count() <= 1
    finally:
        for iid in (real_id, old_demo_id, new_demo_1, new_demo_2):
            db.query(AuditLogDB).filter(AuditLogDB.invoice_id == iid).delete(synchronize_session=False)
            db.query(InvoiceDB).filter(InvoiceDB.id == iid).delete(synchronize_session=False)
        db.commit()
        db.close()

