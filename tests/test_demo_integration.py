import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from datetime import datetime, timezone
from decimal import Decimal

from backend.main import app
from backend.core.database import engine, SessionLocal
from backend.models.base import Base
from backend.models.invoice import InvoiceDB
from backend.models.audit import AuditLogDB
from backend.services.fallback_adapter import FallbackAdapter

client = TestClient(app)

@pytest.fixture(scope="module", autouse=True)
def setup_tables():
    """Ensure database tables are created on the application engine."""
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def session():
    """Yield a database session bound to the application engine."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def test_demo_voice_recovery_within_window():
    """
    Test F-004: Voice recovery scenario within TRAI window (9 AM - 6 PM IST).
    Ensures that send_voice_call initiates a Twilio call with Polly.Aditi Hinglish voice synthesis.
    """
    with patch('backend.services.fallback_adapter.is_within_trai_contact_window', return_value=True), \
         patch.object(FallbackAdapter, '_get_twilio_client') as mock_get_twilio, \
         patch.object(FallbackAdapter, '_generate_hinglish_script', return_value="Namaste, payment baki hai."):

        mock_twilio = MagicMock()
        mock_call = MagicMock()
        mock_call.sid = "CA_test_call_123"
        mock_twilio.calls.create.return_value = mock_call
        mock_get_twilio.return_value = mock_twilio

        res = client.post(
            "/api/v1/demo/simulate",
            json={
                "scenario": "voice_recovery",
                "customer_phone": "919724446913",
                "amount": 45000.0,
                "customer_id": "cust_voice_1"
            }
        )

        assert res.status_code == 200
        data = res.json()
        assert data["scenario"] == "voice_recovery"
        assert data["invoice_id"] != ""

        # Verify Twilio call was created with expected params
        mock_twilio.calls.create.assert_called_once()
        call_kwargs = mock_twilio.calls.create.call_args[1]
        assert call_kwargs["to"] == "+919724446913"
        assert "Polly.Aditi" in call_kwargs["twiml"]
        assert "Namaste, payment baki hai." in call_kwargs["twiml"]


def test_demo_voice_recovery_outside_window():
    """
    Test TRAI compliance: Outside 9 AM - 6 PM IST window, outbound voice call
    is blocked and deferred via RQ task queue.
    """
    with patch('backend.services.fallback_adapter.is_within_trai_contact_window', return_value=False), \
         patch('backend.core.queue.task_queue.enqueue_at') as mock_enqueue_at:

        res = client.post(
            "/api/v1/demo/simulate",
            json={
                "scenario": "voice_recovery",
                "customer_phone": "919724446913",
                "amount": 25000.0,
                "customer_id": "cust_voice_night"
            }
        )

        assert res.status_code == 200
        # Deferred call must be scheduled via enqueue_at
        mock_enqueue_at.assert_called_once()
        args = mock_enqueue_at.call_args[0]
        assert args[1] == 'backend.services.fallback_adapter.deferred_voice_call'


def test_demo_payment_captured_online_settlement():
    """
    Test F-001/F-002: payment_captured demo scenario auto-transitions invoice
    from net_30_warning to paid and creates audit log.
    """
    res = client.post(
        "/api/v1/demo/simulate",
        json={
            "scenario": "payment_captured",
            "customer_phone": "919876543210",
            "amount": 50000.0,
            "customer_id": "cust_online_pay"
        }
    )

    assert res.status_code == 200
    data = res.json()
    assert data["scenario"] == "payment_captured"
    assert data["new_state"] == "paid"

    # Verify audit trail contains payment_captured
    actions = [a["action"] for a in data["audit_trail"]]
    assert "payment_captured" in actions


def test_demo_virtual_account_credited():
    """
    Test F-006: virtual_account_credited demo scenario reconciles offline payment
    and transitions invoice to paid.
    """
    res = client.post(
        "/api/v1/demo/simulate",
        json={
            "scenario": "virtual_account_credited",
            "customer_phone": "919876543210",
            "amount": 100000.0,
            "customer_id": "cust_va_demo"
        }
    )

    assert res.status_code == 200
    data = res.json()
    assert data["scenario"] == "virtual_account_credited"
    assert data["new_state"] == "paid"


def test_invoices_api_pydantic_v2_config_dict(session):
    """
    Test Pydantic ConfigDict serialization for GET /api/v1/invoices and GET /api/v1/invoices/{id}/audit.
    Ensures from_attributes=True correctly converts SQLAlchemy models to JSON without deprecation warnings.
    """
    # Clean up prior test data with same ID if any
    session.query(AuditLogDB).filter_by(invoice_id="inv_pydantic_test").delete()
    session.query(InvoiceDB).filter_by(id="inv_pydantic_test").delete()
    session.commit()

    inv = InvoiceDB(
        id="inv_pydantic_test",
        amount=Decimal("15000.00"),
        current_state="new",
        customer_id="cust_pydantic",
        customer_phone="919876543210",
        due_date=datetime.now(timezone.utc)
    )
    session.add(inv)
    session.flush()

    audit = AuditLogDB(
        invoice_id="inv_pydantic_test",
        action="invoice_created",
        from_state=None,
        to_state="new",
        metadata_payload={"test": True}
    )
    session.add(audit)
    session.commit()

    # Test GET /api/v1/invoices
    res = client.get("/api/v1/invoices/")
    assert res.status_code == 200
    invoices = res.json()
    assert any(i["id"] == "inv_pydantic_test" for i in invoices)

    # Test GET /api/v1/invoices/{id}/audit
    res_audit = client.get("/api/v1/invoices/inv_pydantic_test/audit")
    assert res_audit.status_code == 200
    audit_logs = res_audit.json()
    assert len(audit_logs) >= 1
    assert audit_logs[0]["action"] == "invoice_created"
    assert audit_logs[0]["metadata_payload"] == {"test": True}
