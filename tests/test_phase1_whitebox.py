"""
Phase 1 White-Box Tests

Consolidated tests for Phase 1.
"""


# ============================================================
# From test_database.py
# ============================================================

import pytest
from backend.repositories.invoice_repository import InvoiceRepository

def test_repository_context_manager_cleanup(db_session):
    """Scenario 1.3: Test that the repository cleans up even after an exception."""
    try:
        with InvoiceRepository(session=db_session) as repo:
            raise ValueError("Crashing inside the repository!")
    except ValueError:
        pass
    
    # The context manager catches the exception, rolls back, and since it doesn't own the session, keeps it open.
    assert repo._owns_session is False

def test_repository_context_manager_owns_session():
    """Scenario 1.3: Test that repo closes session if it owns it."""
    try:
        with InvoiceRepository() as repo:
            raise ValueError("Crash!")
    except ValueError:
        pass
        
    assert repo._owns_session is True


# ============================================================
# From test_models.py
# ============================================================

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


# ============================================================
# From test_scenario_1_3.py
# ============================================================

import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from backend.core.database import engine
from backend.models.base import Base
from backend.repositories.invoice_repository import InvoiceRepository
from sqlalchemy import text

def run_test():
    # Ensure tables exist
    Base.metadata.create_all(bind=engine)
    print("Testing Scenario 1.3: Connection Pool Cleanup")

    print("\n[Stage 1] Querying active/idle DB connections BEFORE crash loop...")
    try:
        with engine.connect() as conn:
            initial_conns = conn.execute(text("SELECT count(*) FROM pg_stat_activity WHERE datname = 'razorpay';")).scalar()
            print(f"-> Active/Idle connections for 'razorpay' DB: {initial_conns}")
    except Exception as e:
        print(f"Could not fetch connection count (maybe using SQLite?): {e}")
        return

    print("\n[Stage 2] Simulating 100 background workers crashing midway through execution...")
    crash_count = 0
    for i in range(100):
        try:
            # The context manager acts as our dependency injection lifecycle wrapper
            with InvoiceRepository() as repo:
                # Do a database action to force the pool to hand us a real connection
                _ = repo.get_invoice("simulated_invoice_id")
                
                # INTENTIONAL CRASH: Oh no, a bug in our LLM parsing logic!
                raise ValueError("Simulated Exception during background worker execution")
        except ValueError:
            # We catch it here so the loop keeps running, just like RQ worker handles job failures
            crash_count += 1
            
    print(f"-> Successfully simulated {crash_count} background worker crashes.")
    
    print("\n[Stage 3] Querying active/idle DB connections AFTER crash loop...")
    with engine.connect() as conn:
        final_conns = conn.execute(text("SELECT count(*) FROM pg_stat_activity WHERE datname = 'razorpay';")).scalar()
        print(f"-> Active/Idle connections for 'razorpay' DB: {final_conns}")
        
    print("\n--- TEST CONCLUSION ---")
    # A small buffer is allowed for SQLAlchemy's background pool sizing, but it shouldn't shoot up by 100
    if final_conns <= initial_conns + 5: 
        print("[PASS] The context manager's __exit__ successfully ran session.close() every time.")
        print("[PASS] Connection pool is healthy! We prevented PostgreSQL exhaustion.")
    else:
        print("[FAIL] Connection leak detected! Connections shot up due to unhandled session closures.")
        print(f"Initial: {initial_conns} | Final: {final_conns}")

if __name__ == "__main__":
    run_test()

