import pytest
from unittest.mock import patch, MagicMock
from datetime import datetime, timezone

from backend.workers.tasks import (
    _log_audit,
    process_razorpay_event,
    process_whatsapp_message,
    process_payment_captured,
)
from backend.models.audit import AuditLogDB
from backend.models.schemas import IntentType


def test_log_audit_helper(db_session):
    """Whitebox: Test the internal _log_audit helper function explicitly."""
    _log_audit(db_session, "inv_123", "test_action", "old", "new", {"key": "value"})
    
    audit = db_session.query(AuditLogDB).filter_by(invoice_id="inv_123").first()
    assert audit is not None
    assert audit.action == "test_action"
    assert audit.from_state == "old"
    assert audit.to_state == "new"
    assert audit.metadata_payload == {"key": "value"}


@patch('backend.workers.tasks.logger')
def test_process_razorpay_event_missing_invoice_id(mock_logger):
    """Whitebox: Branch where invoice_id is missing from webhook."""
    webhook_payload = {"payload": {"payment": {"entity": {"amount": 100}}}}
    process_razorpay_event(webhook_payload)
    mock_logger.error.assert_called_once_with("No invoice_id found in Razorpay webhook payload.")


@patch('backend.workers.tasks.InvoiceRepository')
@patch('backend.workers.tasks._log_audit')
def test_process_razorpay_event_new_invoice(mock_log_audit, mock_repo_cls):
    """Whitebox: Branch where invoice is not found and must be created."""
    mock_repo = MagicMock()
    mock_repo_cls.return_value.__enter__.return_value = mock_repo
    mock_repo.get_invoice_with_lock.return_value = None  # Simulates DB miss
    
    webhook_payload = {
        "payload": {
            "payment": {
                "entity": {
                    "invoice_id": "inv_new",
                    "amount": 10000,
                    "customer_id": "cust_1"
                }
            }
        }
    }
    
    process_razorpay_event(webhook_payload)
    
    # Verify invoice was added to session
    mock_repo._session.add.assert_called()
    mock_repo._session.flush.assert_called()
    # Verify audit log was called for creation
    mock_log_audit.assert_any_call(
        mock_repo._session, "inv_new", "invoice_created", None, "new", {"event": "payment.failed"}
    )


@patch('backend.workers.tasks.InvoiceRepository')
@patch('backend.workers.tasks.logger')
def test_process_razorpay_event_exception_handling(mock_logger, mock_repo_cls):
    """Whitebox: Branch testing exception catch during state transitions."""
    mock_repo = MagicMock()
    mock_repo_cls.return_value.__enter__.return_value = mock_repo
    
    mock_invoice = MagicMock()
    mock_invoice.id = "inv_exc"
    mock_invoice.amount = 100.0
    mock_invoice.current_state = "new"
    mock_invoice.due_date = datetime.now(timezone.utc)
    mock_repo.get_invoice_with_lock.return_value = mock_invoice
    
    webhook_payload = {
        "payload": {"payment": {"entity": {"invoice_id": "inv_exc", "amount": 10000}}}
    }
    
    with patch('backend.workers.tasks.create_invoice_machine') as mock_create_machine:
        # Force the machine creation or transition to raise an exception
        mock_create_machine.side_effect = Exception("Simulated Machine Error")
        
        process_razorpay_event(webhook_payload)
        
        # Verify the exception was caught and logged gracefully
        mock_logger.error.assert_called_once()
        assert "MachineError or transition failed" in mock_logger.error.call_args[0][0]


@patch('backend.workers.tasks.logger')
def test_process_whatsapp_missing_entries(mock_logger):
    """Whitebox: Branch where entry is missing from webhook."""
    process_whatsapp_message({"object": "whatsapp_business_account"})
    # Should just return without error
    mock_logger.error.assert_not_called()
    mock_logger.warning.assert_not_called()


@patch('backend.workers.tasks.parse_client_intent')
@patch('backend.workers.tasks.logger')
def test_process_whatsapp_missing_context(mock_logger, mock_parse):
    """Whitebox: Branch where invoice context is missing."""
    mock_parse.return_value.intent_type = IntentType.PROMISE_TO_PAY
    payload = {
        "entry": [{"changes": [{"value": {"messages": [{"type": "text", "text": {"body": "hello"}}]}}]}]
    }
    process_whatsapp_message(payload)
    mock_logger.warning.assert_called_once_with("Could not resolve invoice_id from context or phone number in WhatsApp message.")


@patch('backend.workers.tasks.InvoiceRepository')
@patch('backend.workers.tasks.parse_client_intent')
@patch('backend.workers.tasks.logger')
def test_process_whatsapp_invoice_not_found(mock_logger, mock_parse, mock_repo_cls):
    """Whitebox: Branch where invoice_id is present but invoice doesn't exist in DB."""
    mock_repo = MagicMock()
    mock_repo_cls.return_value.__enter__.return_value = mock_repo
    mock_repo.get_invoice_with_lock.return_value = None  # Not found
    
    payload = {
        "entry": [{"changes": [{"value": {"messages": [{"type": "text", "text": {"body": "hello"}, "context": {"id": "inv_not_exist"}}]}}]}]
    }
    
    process_whatsapp_message(payload)
    mock_logger.error.assert_called_once_with("Invoice inv_not_exist not found for WhatsApp reply.")


@patch('backend.workers.tasks.InvoiceRepository')
@patch('backend.workers.tasks.parse_client_intent')
def test_process_whatsapp_dispute_intent(mock_parse, mock_repo_cls):
    """Whitebox: Branch testing proper transition call on DISPUTE intent."""
    mock_repo = MagicMock()
    mock_repo_cls.return_value.__enter__.return_value = mock_repo
    
    mock_invoice = MagicMock()
    mock_invoice.id = "inv_dispute"
    mock_invoice.amount = 100.0
    mock_invoice.current_state = "new"
    mock_invoice.due_date = datetime.now(timezone.utc)
    mock_repo.get_invoice_with_lock.return_value = mock_invoice
    
    # Mock intent parser to return DISPUTE
    mock_intent = MagicMock()
    mock_intent.intent_type = IntentType.DISPUTE
    mock_intent.is_angry = False
    mock_intent.model_dump.return_value = {"intent_type": "DISPUTE"}
    mock_parse.return_value = mock_intent
    
    payload = {
        "entry": [{"changes": [{"value": {"messages": [{"type": "text", "text": {"body": "wrong amount"}, "context": {"id": "inv_dispute"}}]}}]}]
    }
    
    with patch('backend.workers.tasks._log_audit') as mock_log_audit:
        process_whatsapp_message(payload)
        
        # Verify invoice state changed
        assert mock_invoice.current_state == "legal_dispute"
        # Verify audit log was written
        mock_log_audit.assert_called_once()
        args = mock_log_audit.call_args[0]
        assert args[1] == "inv_dispute"
        assert args[2] == "dispute_raised"
        # Verify DB commit was called
        mock_repo.commit.assert_called_once()


@patch('backend.workers.tasks.InvoiceRepository')
@patch('backend.workers.tasks.parse_client_intent')
def test_process_whatsapp_unknown_intent_hard_lock(mock_parse, mock_repo_cls):
    """Whitebox (LBUG-001): Zero Trust Hard Lock when intent is UNKNOWN or unmapped."""
    mock_repo = MagicMock()
    mock_repo_cls.return_value.__enter__.return_value = mock_repo

    mock_invoice = MagicMock()
    mock_invoice.id = "inv_unknown"
    mock_invoice.amount = 500.0
    mock_invoice.current_state = "net_30_warning"
    mock_invoice.due_date = datetime.now(timezone.utc)
    mock_repo.get_invoice_with_lock.return_value = mock_invoice

    # Mock intent parser to return UNKNOWN
    mock_intent = MagicMock()
    mock_intent.intent_type = IntentType.UNKNOWN
    mock_intent.is_angry = False
    mock_intent.model_dump.return_value = {"intent_type": "UNKNOWN"}
    mock_parse.return_value = mock_intent

    payload = {
        "entry": [{"changes": [{"value": {"messages": [{"type": "text", "text": {"body": "gibberish text"}, "context": {"id": "inv_unknown"}}]}}]}]
    }

    with patch('backend.workers.tasks._log_audit') as mock_log_audit:
        process_whatsapp_message(payload)

        # Verify invoice state transitioned to safe state (legal_dispute)
        assert mock_invoice.current_state == "legal_dispute"
        # Verify audit log was written with hard_lock_unknown_intent
        mock_log_audit.assert_called_once()
        args = mock_log_audit.call_args[0]
        assert args[1] == "inv_unknown"
        assert args[2] == "hard_lock_unknown_intent"
        assert args[3] == "net_30_warning"
        assert args[4] == "legal_dispute"
        assert args[5]["reason"] == "zero_trust_failsafe"
        # Verify DB commit was called
        mock_repo.commit.assert_called_once()


@patch('backend.workers.tasks.InvoiceRepository')
def test_process_payment_captured_success(mock_repo_cls):
    """Whitebox: Test process_payment_captured transitions invoice to paid and logs audit."""
    mock_repo = MagicMock()
    mock_repo_cls.return_value.__enter__.return_value = mock_repo
    
    mock_invoice = MagicMock()
    mock_invoice.id = "inv_capture_1"
    mock_invoice.amount = 75000.0
    mock_invoice.current_state = "net_30_warning"
    mock_invoice.due_date = datetime.now(timezone.utc)
    mock_repo.get_invoice_with_lock.return_value = mock_invoice
    
    webhook_payload = {
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": "pay_xyz_999",
                    "invoice_id": "inv_capture_1",
                    "amount": 7500000,
                    "method": "upi",
                    "status": "captured"
                }
            }
        }
    }
    
    with patch('backend.workers.tasks._log_audit') as mock_log_audit:
        process_payment_captured(webhook_payload)
        
        assert mock_invoice.current_state == "paid"
        mock_log_audit.assert_called_once()
        args = mock_log_audit.call_args[0]
        assert args[1] == "inv_capture_1"
        assert args[2] == "payment_captured"
        assert args[3] == "net_30_warning"
        assert args[4] == "paid"
        assert args[5]["payment_id"] == "pay_xyz_999"
        mock_repo.commit.assert_called_once()


@patch('backend.workers.tasks.InvoiceRepository')
def test_process_payment_captured_already_paid(mock_repo_cls):
    """Whitebox: Test process_payment_captured is idempotent if invoice is already paid."""
    mock_repo = MagicMock()
    mock_repo_cls.return_value.__enter__.return_value = mock_repo
    
    mock_invoice = MagicMock()
    mock_invoice.id = "inv_already_paid"
    mock_invoice.current_state = "paid"
    mock_repo.get_invoice_with_lock.return_value = mock_invoice
    
    webhook_payload = {
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": "pay_dup_123",
                    "invoice_id": "inv_already_paid",
                    "amount": 10000,
                    "method": "card"
                }
            }
        }
    }
    
    with patch('backend.workers.tasks._log_audit') as mock_log_audit:
        process_payment_captured(webhook_payload)
        
        mock_log_audit.assert_not_called()
        mock_repo.commit.assert_not_called()


