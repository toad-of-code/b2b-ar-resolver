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
