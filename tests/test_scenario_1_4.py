import uuid
import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy.exc import IntegrityError
from backend.core.database import engine, SessionLocal
from backend.models.base import Base
from backend.models.invoice import InvoiceDB
from backend.models.audit import AuditLogDB

def run_test():
    # Ensure tables exist
    Base.metadata.create_all(bind=engine)
    print("Testing Scenario 1.4: Audit Log Immutability")

    # 1. Create a dummy invoice and its audit log
    invoice_id = str(uuid.uuid4())
    session = SessionLocal()
    
    # We must ensure the invoice exists to satisfy the ForeignKey constraint
    invoice = InvoiceDB(id=invoice_id, amount=100.0, customer_id="CUST_X")
    session.add(invoice)
    session.flush() # Force insert of invoice before audit_log
    
    audit_log = AuditLogDB(
        invoice_id=invoice_id,
        action="STATE_TRANSITION",
        from_state="new",
        to_state="net_30_warning",
        metadata_payload={"reason": "Test generated"}
    )
    session.add(audit_log)
    session.commit()
    
    log_id = audit_log.id
    print(f"\n[Stage 1] Successfully inserted AuditLogDB entry (ID: {log_id})")
    session.close()

    # 2. Try to update the audit log
    print("\n[Stage 2] Attempting to maliciously UPDATE the historical audit log...")
    session = SessionLocal()
    try:
        log_to_edit = session.query(AuditLogDB).filter_by(id=log_id).first()
        log_to_edit.metadata_payload = {"reason": "HACKED"}
        log_to_edit.action = "FORGED_ACTION"
        session.commit()
        print("[FAIL] The ORM allowed the audit log to be modified!")
    except IntegrityError as e:
        print("[PASS] Caught IntegrityError as expected! Updates are blocked.")
        print(f"       -> Reason: {e.args[0]}")
    finally:
        session.rollback()
        session.close()
        
    # 3. Try to delete the audit log
    print("\n[Stage 3] Attempting to maliciously DELETE the historical audit log...")
    session = SessionLocal()
    try:
        log_to_delete = session.query(AuditLogDB).filter_by(id=log_id).first()
        session.delete(log_to_delete)
        session.commit()
        print("[FAIL] The ORM allowed the audit log to be deleted!")
    except IntegrityError as e:
        print("[PASS] Caught IntegrityError as expected! Deletes are blocked.")
        print(f"       -> Reason: {e.args[0]}")
    finally:
        session.rollback()
        session.close()

if __name__ == "__main__":
    run_test()
