import pytest
import uuid
from sqlalchemy.exc import IntegrityError
from backend.models.invoice import InvoiceDB
from backend.models.audit import AuditLogDB

def test_schema_strictness_missing_fields(db_session):
    """Scenario 1.2: Test that missing required fields raise IntegrityError."""
    invalid_invoice = InvoiceDB(
        id=str(uuid.uuid4()),
        current_state="new"
        # Missing 'amount' and 'customer_id'
    ) 
    db_session.add(invalid_invoice)
    
    with pytest.raises(IntegrityError):
        db_session.commit()

def test_audit_log_immutability_update(db_session):
    """Scenario 1.4: Test that audit logs cannot be updated."""
    invoice_id = str(uuid.uuid4())
    invoice = InvoiceDB(id=invoice_id, amount=100.0, customer_id="CUST_1")
    db_session.add(invoice)
    db_session.flush()
    
    audit_log = AuditLogDB(
        invoice_id=invoice_id,
        action="TEST_ACTION"
    )
    db_session.add(audit_log)
    db_session.commit()
    
    # Try to modify
    audit_log.action = "HACKED_ACTION"
    with pytest.raises(IntegrityError, match="UPDATE operations are strictly prohibited"):
        db_session.commit()
        
def test_audit_log_immutability_delete(db_session):
    """Scenario 1.4: Test that audit logs cannot be deleted."""
    invoice_id = str(uuid.uuid4())
    invoice = InvoiceDB(id=invoice_id, amount=100.0, customer_id="CUST_1")
    db_session.add(invoice)
    db_session.flush()
    
    audit_log = AuditLogDB(
        invoice_id=invoice_id,
        action="TEST_ACTION"
    )
    db_session.add(audit_log)
    db_session.commit()
    
    # Try to delete
    db_session.delete(audit_log)
    with pytest.raises(IntegrityError, match="DELETE operations are strictly prohibited"):
        db_session.commit()
