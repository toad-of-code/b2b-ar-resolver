"""
Phase 1 Scenario Tests

Consolidated tests for Phase 1.
"""


# ============================================================
# From test_scenario_1_1.py
# ============================================================

import threading
import time
import uuid

# Setup paths so we can import from backend
import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from backend.core.database import engine, SessionLocal
from backend.models.base import Base
from backend.models.invoice import InvoiceDB
from backend.repositories.invoice_repository import InvoiceRepository

def setup():
    # Initialize database tables
    Base.metadata.create_all(bind=engine)

def seed_database():
    session = SessionLocal()
    invoice_id = str(uuid.uuid4())
    invoice = InvoiceDB(
        id=invoice_id,
        amount=50000.0,
        customer_id="CUST_123",
        current_state="new"
    )
    session.add(invoice)
    session.commit()
    session.close()
    return invoice_id

def worker_thread(thread_id, invoice_id, results):
    try:
        with InvoiceRepository() as repo:
            print(f"[Thread {thread_id}] Attempting to lock invoice {invoice_id}...")
            # This will block until the lock is available
            invoice = repo.get_invoice_with_lock(invoice_id)
            if not invoice:
                print(f"[Thread {thread_id}] Invoice not found.")
                return

            print(f"[Thread {thread_id}] Acquired lock! Current state: {invoice.current_state}")
            # Simulate some processing time to hold the lock
            time.sleep(0.5)
            
            new_state = f"processed_by_{thread_id}"
            invoice.current_state = new_state
            repo.commit()
            print(f"[Thread {thread_id}] Updated state to {new_state} and released lock.")
            results[thread_id] = "SUCCESS"
    except Exception as e:
        print(f"[Thread {thread_id}] Failed with error: {type(e).__name__} - {e}")
        results[thread_id] = f"ERROR: {e}"

if __name__ == "__main__":
    print("Setting up database...")
    setup()
    invoice_id = seed_database()
    print(f"Created test invoice with ID: {invoice_id}")
    
    threads = []
    results = {}
    
    print("Spawning 10 concurrent threads...")
    for i in range(10):
        t = threading.Thread(target=worker_thread, args=(i, invoice_id, results))
        threads.append(t)
        t.start()
        
    for t in threads:
        t.join()
        
    print("\nTest completed. Checking final state:")
    with InvoiceRepository() as repo:
        final_invoice = repo.get_invoice(invoice_id)
        print(f"Final Invoice State: {final_invoice.current_state}")
        
    print("\nThread Results:")
    for t_id, res in results.items():
        print(f"Thread {t_id}: {res}")


# ============================================================
# From test_scenario_1_2.py
# ============================================================

import uuid
import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy.exc import IntegrityError, DataError, ProgrammingError
from backend.core.database import engine
from backend.models.base import Base
from backend.models.invoice import InvoiceDB
from backend.repositories.invoice_repository import InvoiceRepository

def run_test():
    # Ensure tables exist
    Base.metadata.create_all(bind=engine)
    
    print("Testing Scenario 1.2: Schema Validation & Type Strictness")
    
    # --- Test A: Missing required fields ---
    print("\n[Test A] Attempting to save an invoice missing 'amount' and 'customer_id'...")
    try:
        with InvoiceRepository() as repo:
            invalid_invoice = InvoiceDB(
                id=str(uuid.uuid4()),
                current_state="new"
                # 'amount' (Float, nullable=False) is missing!
                # 'customer_id' (String, nullable=False) is missing!
            )
            repo.save(invalid_invoice)
        print("[FAIL] The database allowed an insert with missing required fields!")
    except IntegrityError as e:
        print("[PASS] Caught IntegrityError as expected! Missing fields were blocked.")
        print(f"       -> Details: {e.__cause__}")
    except Exception as e:
        print(f"[FAIL] Unexpected error type: {type(e).__name__} - {e}")
        
    # --- Test B: Invalid data types ---
    print("\n[Test B] Attempting to save an invoice with a string in a float column...")
    try:
        with InvoiceRepository() as repo:
            invalid_type_invoice = InvoiceDB(
                id=str(uuid.uuid4()),
                amount="this_is_not_a_number", # Invalid type (string instead of float)
                customer_id="CUST_999",
                current_state="new"
            )
            repo.save(invalid_type_invoice)
        print("[FAIL] The database allowed invalid data types!")
    except (IntegrityError, DataError, ProgrammingError, ValueError) as e:
        print("[PASS] Caught Database Exception as expected! Invalid type was blocked.")
        print(f"       -> Details: {e.__cause__ if hasattr(e, '__cause__') else e}")
    except Exception as e:
        print(f"[FAIL] Unexpected error type: {type(e).__name__} - {e}")

if __name__ == "__main__":
    run_test()


# ============================================================
# From test_scenario_1_4.py
# ============================================================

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

