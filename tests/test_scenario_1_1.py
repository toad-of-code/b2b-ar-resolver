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
