"""
Phase 7 Whitebox Tests

Consolidated unit and whitebox tests for all Phase 7 components:
- SmartCollectService (backend/services/smart_collect.py)
- InvoiceSplitterService (backend/services/invoice_splitter.py)
- BillingEngineService (backend/services/billing_engine.py)
- RazorpayMCPClient (backend/services/razorpay_mcp_client.py)
- MCP Server Tools (backend/services/mcp_server.py)
"""

import pytest
import base64
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.models.base import Base
from backend.models.invoice import InvoiceDB
from backend.models.audit import AuditLogDB
from backend.repositories.invoice_repository import InvoiceRepository
from backend.state_machine.invoice_machine import B2BInvoice, create_invoice_machine
from backend.services.smart_collect import SmartCollectService
from backend.services.invoice_splitter import InvoiceSplitterService
from backend.services.billing_engine import BillingEngineService
from backend.services.razorpay_mcp_client import RazorpayMCPClient


# ============================================================
# Section 1: SmartCollectService Whitebox Tests
# ============================================================

def test_smart_collect_default_client_init():
    """Verify SmartCollectService initializes with default credentials when none passed."""
    mock_settings = MagicMock()
    mock_settings.RAZORPAY_KEY_ID = "rzp_test_key"
    mock_settings.RAZORPAY_KEY_SECRET = "rzp_test_secret"
    with patch("backend.services.smart_collect.settings", mock_settings), \
         patch("backend.services.smart_collect.razorpay.Client") as mock_rzp_cls:
        service = SmartCollectService()
        mock_rzp_cls.assert_called_once_with(auth=("rzp_test_key", "rzp_test_secret"))
        assert service.client is not None


def test_generate_virtual_account_success():
    """Verify virtual account generation correctly formats the payload and converts paise."""
    mock_client = MagicMock()
    mock_client.virtual_account.create.return_value = {"id": "va_12345", "status": "active"}
    
    service = SmartCollectService(razorpay_client=mock_client)
    result = service.generate_virtual_account(customer_id="cust_abc", amount_expected=5000.0)
    
    assert result["id"] == "va_12345"
    mock_client.virtual_account.create.assert_called_once()
    
    # Verify payload amount is converted to paise
    args, kwargs = mock_client.virtual_account.create.call_args
    payload = args[0]
    assert payload["amount_expected"] == 500000
    assert payload["customer_id"] == "cust_abc"
    assert "bank_account" in payload["receivers"]["types"]
    assert "close_by" in payload


def test_generate_virtual_account_without_amount():
    """Verify virtual account generation without amount_expected omits that field."""
    mock_client = MagicMock()
    mock_client.virtual_account.create.return_value = {"id": "va_no_amt", "status": "active"}

    service = SmartCollectService(razorpay_client=mock_client)
    result = service.generate_virtual_account(customer_id="cust_no_amt")

    assert result["id"] == "va_no_amt"
    args, _ = mock_client.virtual_account.create.call_args
    assert "amount_expected" not in args[0]


def test_generate_virtual_account_retries(mocker):
    """Verify exponential backoff retries on transient errors and succeeds on attempt 3."""
    mocker.patch("time.sleep", return_value=None)
    mock_client = MagicMock()
    # Fail twice, succeed on third attempt
    mock_client.virtual_account.create.side_effect = [Exception("Rate limit"), Exception("Timeout"), {"id": "va_12345"}]
    
    service = SmartCollectService(razorpay_client=mock_client)
    result = service.generate_virtual_account(customer_id="cust_abc")
    
    assert result["id"] == "va_12345"
    assert mock_client.virtual_account.create.call_count == 3


def test_generate_virtual_account_failure(mocker):
    """Verify RuntimeError is raised when all retries are exhausted."""
    mocker.patch("time.sleep", return_value=None)
    mock_client = MagicMock()
    mock_client.virtual_account.create.side_effect = Exception("Fatal gateway crash")
    
    service = SmartCollectService(razorpay_client=mock_client)
    
    with pytest.raises(RuntimeError, match="Failed to generate virtual account"):
        service.generate_virtual_account(customer_id="cust_abc")
    
    assert mock_client.virtual_account.create.call_count == 3


def test_reconcile_offline_payment_success(db_session):
    """Verify reconcile_offline_payment transitions an invoice to paid and records audit trail."""
    inv = InvoiceDB(
        id="inv_reconcile_001",
        amount=25000.00,
        current_state="net_30_warning",
        customer_id="cust_rec_1",
        due_date=datetime.now(timezone.utc)
    )
    db_session.add(inv)
    db_session.commit()

    service = SmartCollectService(razorpay_client=MagicMock())
    repo = InvoiceRepository(session=db_session)
    res = service.reconcile_offline_payment(
        invoice_id="inv_reconcile_001",
        amount_paid=25000.00,
        virtual_account_id="va_rec_001",
        repo=repo
    )

    assert res["status"] == "success"
    assert res["new_state"] == "paid"
    
    # Check DB
    db_inv = db_session.query(InvoiceDB).filter_by(id="inv_reconcile_001").first()
    assert db_inv.current_state == "paid"


def test_reconcile_offline_payment_not_found(db_session):
    """Verify reconcile_offline_payment returns error if invoice does not exist."""
    service = SmartCollectService(razorpay_client=MagicMock())
    repo = InvoiceRepository(session=db_session)
    res = service.reconcile_offline_payment(
        invoice_id="inv_nonexistent",
        amount_paid=1000.00,
        virtual_account_id="va_none",
        repo=repo
    )
    assert res["status"] == "error"
    assert "not found" in res["message"]


# ============================================================
# Section 2: InvoiceSplitterService Whitebox Tests
# ============================================================

def test_invoice_splitter_default_client_init():
    """Verify InvoiceSplitterService initializes with default credentials."""
    mock_settings = MagicMock()
    mock_settings.RAZORPAY_KEY_ID = "rzp_test_key"
    mock_settings.RAZORPAY_KEY_SECRET = "rzp_test_secret"
    with patch("backend.services.invoice_splitter.settings", mock_settings), \
         patch("backend.services.invoice_splitter.razorpay.Client") as mock_rzp_cls:
        service = InvoiceSplitterService()
        mock_rzp_cls.assert_called_once_with(auth=("rzp_test_key", "rzp_test_secret"))
        assert service.client is not None


def test_create_partial_payment_link_success():
    """Verify create_partial_payment_link builds valid payload and delegates to SDK."""
    mock_client = MagicMock()
    mock_client.payment_link.create.return_value = {"id": "plink_123", "short_url": "https://rzp.io/i/123"}
    
    service = InvoiceSplitterService(razorpay_client=mock_client)
    customer_details = {"name": "Test Company", "email": "finance@test.com"}
    
    result = service.create_partial_payment_link(
        amount=1000.0,
        original_invoice_id="inv_abc",
        customer_details=customer_details,
        remaining_balance=5000.0
    )
    
    assert result["id"] == "plink_123"
    mock_client.payment_link.create.assert_called_once()
    
    args, kwargs = mock_client.payment_link.create.call_args
    payload = args[0]
    assert payload["amount"] == 100000
    assert payload["currency"] == "INR"
    assert payload["accept_partial"] is False
    assert payload["customer"]["name"] == "Test Company"
    assert "inv_abc" in payload["description"]


def test_create_partial_payment_link_invalid_amount():
    """Verify ValueError is thrown when amount is 0, negative, or exceeds balance."""
    mock_client = MagicMock()
    service = InvoiceSplitterService(razorpay_client=mock_client)
    
    with pytest.raises(ValueError, match="amount must be greater than 0"):
        service.create_partial_payment_link(amount=0.0, original_invoice_id="inv_abc", customer_details={}, remaining_balance=5000.0)
        
    with pytest.raises(ValueError, match="cannot exceed remaining balance"):
        service.create_partial_payment_link(amount=6000.0, original_invoice_id="inv_abc", customer_details={}, remaining_balance=5000.0)
        
    assert mock_client.payment_link.create.call_count == 0


def test_create_partial_payment_link_retries(mocker):
    """Verify partial payment link generation retries on transient errors."""
    mocker.patch("time.sleep", return_value=None)
    mock_client = MagicMock()
    mock_client.payment_link.create.side_effect = [Exception("Error"), {"id": "plink_123"}]
    
    service = InvoiceSplitterService(razorpay_client=mock_client)
    result = service.create_partial_payment_link(amount=1000.0, original_invoice_id="inv_abc", customer_details={}, remaining_balance=5000.0)
    
    assert result["id"] == "plink_123"
    assert mock_client.payment_link.create.call_count == 2


def test_create_partial_payment_link_failure(mocker):
    """Verify RuntimeError is raised when all retries are exhausted for payment link."""
    mocker.patch("time.sleep", return_value=None)
    mock_client = MagicMock()
    mock_client.payment_link.create.side_effect = Exception("Permanent failure")

    service = InvoiceSplitterService(razorpay_client=mock_client)
    with pytest.raises(RuntimeError, match="Failed to generate partial payment link"):
        service.create_partial_payment_link(amount=1000.0, original_invoice_id="inv_abc", customer_details={}, remaining_balance=5000.0)
    assert mock_client.payment_link.create.call_count == 3


# ============================================================
# Section 3: BillingEngineService Whitebox Tests
# ============================================================

def test_calculate_penal_charges_no_penalty():
    """Under 45 days, zero penal interest is charged."""
    service = BillingEngineService(repo_rate=6.5) # Annual rate = 19.5%
    charges = service.calculate_penal_charges(principal=100000.0, days_overdue=30)
    assert charges == 0.0

    charges_exact_45 = service.calculate_penal_charges(principal=100000.0, days_overdue=45)
    assert charges_exact_45 == 0.0


def test_calculate_penal_charges_with_penalty():
    """Over 45 days, MSMED 3x bank rate penalty applies."""
    service = BillingEngineService(repo_rate=6.5) # 19.5%
    # 100000 * 0.195 * 50 / 365 = 2671.23
    charges = service.calculate_penal_charges(principal=100000.0, days_overdue=50)
    assert charges == 2671.23


def test_generate_kfs_payload():
    """Verify Key Facts Statement (KFS) payload contents and legal notice."""
    service = BillingEngineService(repo_rate=6.5)
    kfs = service.generate_kfs_payload(invoice_id="inv_xyz", principal=100000.0, days_overdue=60)
    
    assert kfs["invoice_id"] == "inv_xyz"
    assert kfs["principal_outstanding"] == 100000.0
    assert kfs["days_overdue"] == 60
    assert kfs["penal_interest_rate_annual"] == 19.5
    # 100000 * 0.195 * 60 / 365 = 3205.48
    assert kfs["accrued_penal_charges"] == 3205.48
    assert kfs["total_due_now"] == 103205.48
    assert "MSMED Act" in kfs["legal_notice"]


def test_generate_kfs_payload_not_overdue():
    """Verify KFS payload for invoice under 45 days overdue has empty legal notice."""
    service = BillingEngineService(repo_rate=6.5)
    kfs = service.generate_kfs_payload(invoice_id="inv_clean", principal=50000.0, days_overdue=10)
    assert kfs["accrued_penal_charges"] == 0.0
    assert kfs["total_due_now"] == 50000.0
    assert kfs["legal_notice"] == ""


# ============================================================
# Section 4: RazorpayMCPClient Adapter Whitebox Tests
# ============================================================

def test_build_auth_header():
    """Verify the Base64 Basic Auth header is correctly constructed."""
    mock_settings = MagicMock()
    mock_settings.RAZORPAY_KEY_ID = "rzp_test_abc"
    mock_settings.RAZORPAY_KEY_SECRET = "secret_123"
    
    with patch("backend.core.config.settings", mock_settings):
        from backend.services.razorpay_mcp_client import _build_auth_header
        header = _build_auth_header()
        assert header.startswith("Basic ")
        decoded = base64.b64decode(header.split(" ")[1]).decode()
        assert decoded == "rzp_test_abc:secret_123"


@pytest.mark.asyncio
async def test_create_payment_link_calls_correct_tool():
    """Verify create_payment_link delegates to MCP tool 'create_payment_link'."""
    client = RazorpayMCPClient(auth_header="Basic dGVzdDp0ZXN0")
    
    mock_session = AsyncMock()
    mock_session.call_tool.return_value = {"id": "plink_123", "short_url": "https://rzp.io/i/abc"}
    client._session = mock_session

    result = await client.create_payment_link(
        amount=50000,
        description="Invoice INV-001",
        customer={"name": "Test Corp", "email": "cfo@test.com"}
    )

    mock_session.call_tool.assert_called_once_with(
        "create_payment_link",
        arguments={
            "amount": 50000,
            "currency": "INR",
            "description": "Invoice INV-001",
            "notify": {"sms": True, "email": True},
            "customer": {"name": "Test Corp", "email": "cfo@test.com"}
        }
    )
    assert result["id"] == "plink_123"


@pytest.mark.asyncio
async def test_fetch_payment_calls_correct_tool():
    """Verify fetch_payment delegates to MCP tool 'fetch_payment'."""
    client = RazorpayMCPClient(auth_header="Basic dGVzdDp0ZXN0")
    
    mock_session = AsyncMock()
    mock_session.call_tool.return_value = {"id": "pay_abc", "status": "failed", "error_code": "BAD_REQUEST_ERROR"}
    client._session = mock_session

    result = await client.fetch_payment("pay_abc")

    mock_session.call_tool.assert_called_once_with("fetch_payment", arguments={"payment_id": "pay_abc"})
    assert result["status"] == "failed"


@pytest.mark.asyncio
async def test_create_registration_link_calls_correct_tool():
    """Verify create_registration_link delegates to MCP tool."""
    client = RazorpayMCPClient(auth_header="Basic dGVzdDp0ZXN0")
    
    mock_session = AsyncMock()
    mock_session.call_tool.return_value = {"id": "inv_mandate_123"}
    client._session = mock_session

    result = await client.create_registration_link(type="link", amount=100000)

    mock_session.call_tool.assert_called_once_with(
        "create_registration_link",
        arguments={"type": "link", "amount": 100000}
    )
    assert result["id"] == "inv_mandate_123"


@pytest.mark.asyncio
async def test_revoke_token_calls_correct_tool():
    """Verify revoke_token correctly passes customer_id and token_id."""
    client = RazorpayMCPClient(auth_header="Basic dGVzdDp0ZXN0")
    
    mock_session = AsyncMock()
    mock_session.call_tool.return_value = {"deleted": True}
    client._session = mock_session

    result = await client.revoke_token(customer_id="cust_abc", token_id="token_xyz")

    mock_session.call_tool.assert_called_once_with(
        "revoke_token",
        arguments={"customer_id": "cust_abc", "token_id": "token_xyz"}
    )
    assert result["deleted"] is True


@pytest.mark.asyncio
async def test_call_tool_error_propagation():
    """Verify that MCP tool errors are properly propagated."""
    client = RazorpayMCPClient(auth_header="Basic dGVzdDp0ZXN0")
    
    mock_session = AsyncMock()
    mock_session.call_tool.side_effect = Exception("MCP Server Unavailable")
    client._session = mock_session

    with pytest.raises(Exception, match="MCP Server Unavailable"):
        await client.fetch_payment("pay_abc")


# ============================================================
# Section 5: MCP Server Tools Whitebox Tests
# ============================================================

@pytest.fixture
def mcp_db_engine():
    """Creates an isolated SQLite in-memory engine for MCP Server tests."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)


@pytest.fixture
def mcp_db_session(mcp_db_engine):
    """Creates an isolated session for each MCP test."""
    Session = sessionmaker(bind=mcp_db_engine)
    session = Session()
    yield session
    session.close()


@pytest.fixture
def mock_mcp_dependencies(mcp_db_engine):
    """Returns a patched _get_dependencies that uses the in-memory engine."""
    Session = sessionmaker(bind=mcp_db_engine)
    
    def _mock_get_deps():
        return Session, InvoiceDB, AuditLogDB, B2BInvoice, create_invoice_machine, BillingEngineService
    
    return _mock_get_deps


@pytest.fixture
def seed_mcp_invoice(mcp_db_session):
    """Seeds a test invoice into the database."""
    invoice = InvoiceDB(
        id="inv_test_001",
        amount=100000.00,
        current_state="new",
        customer_id="cust_abc",
        due_date=datetime.now() - timedelta(days=50)
    )
    mcp_db_session.add(invoice)
    mcp_db_session.commit()
    return invoice


@pytest.fixture
def seed_mcp_invoice_with_audit(mcp_db_session, seed_mcp_invoice):
    """Seeds an invoice with audit log entries."""
    audit = AuditLogDB(
        invoice_id="inv_test_001",
        action="webhook_ingestion",
        from_state=None,
        to_state="new",
        metadata_payload={"source": "razorpay_webhook"}
    )
    mcp_db_session.add(audit)
    mcp_db_session.commit()
    return seed_mcp_invoice


class TestFetchInvoiceStatus:
    def test_returns_invoice_details(self, mock_mcp_dependencies, seed_mcp_invoice):
        with patch("backend.services.mcp_server._get_dependencies", mock_mcp_dependencies):
            from backend.services.mcp_server import fetch_invoice_status
            result = fetch_invoice_status("inv_test_001")

            assert result["invoice_id"] == "inv_test_001"
            assert result["amount"] == 100000.00
            assert result["current_state"] == "new"
            assert result["customer_id"] == "cust_abc"
            assert result["days_overdue"] >= 50

    def test_returns_error_for_missing_invoice(self, mock_mcp_dependencies):
        with patch("backend.services.mcp_server._get_dependencies", mock_mcp_dependencies):
            from backend.services.mcp_server import fetch_invoice_status
            result = fetch_invoice_status("inv_nonexistent")
            assert "error" in result


class TestFetchInvoiceAuditTrail:
    def test_returns_audit_trail(self, mock_mcp_dependencies, seed_mcp_invoice_with_audit):
        with patch("backend.services.mcp_server._get_dependencies", mock_mcp_dependencies):
            from backend.services.mcp_server import fetch_invoice_audit_trail
            result = fetch_invoice_audit_trail("inv_test_001")

            assert result["invoice_id"] == "inv_test_001"
            assert result["total_events"] == 1
            assert result["audit_trail"][0]["action"] == "webhook_ingestion"

    def test_returns_error_for_missing_invoice(self, mock_mcp_dependencies):
        with patch("backend.services.mcp_server._get_dependencies", mock_mcp_dependencies):
            from backend.services.mcp_server import fetch_invoice_audit_trail
            result = fetch_invoice_audit_trail("inv_nonexistent")
            assert "error" in result


class TestEscalateInvoice:
    def test_legal_transition_from_net_45(self, mcp_db_session, mock_mcp_dependencies):
        """An invoice at net_45_escalation should successfully transition to legal_dispute."""
        invoice = InvoiceDB(
            id="inv_esc_001",
            amount=50000.00,
            current_state="net_45_escalation",
            customer_id="cust_xyz",
            due_date=datetime.now() - timedelta(days=60)
        )
        mcp_db_session.add(invoice)
        mcp_db_session.commit()

        with patch("backend.services.mcp_server._get_dependencies", mock_mcp_dependencies):
            from backend.services.mcp_server import escalate_invoice
            result = escalate_invoice("inv_esc_001", "trigger_legal")

            assert result["success"] is True
            assert result["previous_state"] == "net_45_escalation"
            assert result["new_state"] == "legal_dispute"

    def test_illegal_transition_blocked(self, mock_mcp_dependencies, seed_mcp_invoice):
        """A 'new' invoice must NOT be allowed to jump directly to legal_dispute via trigger_legal."""
        with patch("backend.services.mcp_server._get_dependencies", mock_mcp_dependencies):
            from backend.services.mcp_server import escalate_invoice
            result = escalate_invoice("inv_test_001", "trigger_legal")

            assert result["error"] == "TRANSITION_BLOCKED"
            assert "compliance state machine rejected" in result["detail"]

    def test_unknown_trigger_returns_error(self, mock_mcp_dependencies, seed_mcp_invoice):
        with patch("backend.services.mcp_server._get_dependencies", mock_mcp_dependencies):
            from backend.services.mcp_server import escalate_invoice
            result = escalate_invoice("inv_test_001", "fake_trigger")
            assert "Unknown trigger" in result["error"]

    def test_dispute_raised_from_any_state(self, mock_mcp_dependencies, seed_mcp_invoice):
        """dispute_raised should work from any state (wildcard source)."""
        with patch("backend.services.mcp_server._get_dependencies", mock_mcp_dependencies):
            from backend.services.mcp_server import escalate_invoice
            result = escalate_invoice("inv_test_001", "dispute_raised")
            assert result["success"] is True
            assert result["new_state"] == "legal_dispute"


class TestCalculatePenalInterest:
    def test_returns_kfs_for_overdue_invoice(self, mock_mcp_dependencies, seed_mcp_invoice):
        with patch("backend.services.mcp_server._get_dependencies", mock_mcp_dependencies):
            from backend.services.mcp_server import calculate_penal_interest
            result = calculate_penal_interest("inv_test_001")

            assert result["invoice_id"] == "inv_test_001"
            assert result["principal_outstanding"] == 100000.00
            assert result["days_overdue"] >= 50
            assert result["accrued_penal_charges"] > 0
            assert result["total_due_now"] > 100000.00

    def test_returns_error_for_missing_invoice(self, mock_mcp_dependencies):
        with patch("backend.services.mcp_server._get_dependencies", mock_mcp_dependencies):
            from backend.services.mcp_server import calculate_penal_interest
            result = calculate_penal_interest("inv_nonexistent")
            assert "error" in result


class TestListOverdueInvoices:
    def test_lists_overdue(self, mock_mcp_dependencies, seed_mcp_invoice):
        with patch("backend.services.mcp_server._get_dependencies", mock_mcp_dependencies):
            from backend.services.mcp_server import list_overdue_invoices
            result = list_overdue_invoices(min_days_overdue=30)

            assert result["total_overdue"] >= 1
            assert result["invoices"][0]["invoice_id"] == "inv_test_001"

    def test_filters_by_min_days(self, mcp_db_session, mock_mcp_dependencies):
        """An invoice overdue by 5 days should not appear when min_days is 30."""
        invoice = InvoiceDB(
            id="inv_recent_001",
            amount=20000.00,
            current_state="new",
            customer_id="cust_recent",
            due_date=datetime.now() - timedelta(days=5)
        )
        mcp_db_session.add(invoice)
        mcp_db_session.commit()

        with patch("backend.services.mcp_server._get_dependencies", mock_mcp_dependencies):
            from backend.services.mcp_server import list_overdue_invoices
            result = list_overdue_invoices(min_days_overdue=30)
            assert result["total_overdue"] == 0
