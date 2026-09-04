import pytest
from rq import Queue, SimpleWorker
from backend.core.queue import redis_conn
from backend.models.invoice import InvoiceDB
from backend.repositories.invoice_repository import InvoiceRepository

def test_scenario_5_1_queue_flooding(db_session):
    """
    Scenario 5.1: EOM Spike Drain (Queue Flooding)
    Objective: Push 500 fake webhook payloads into `b2b_tasks_test` and verify
    that a worker drains it without crashing the PostgreSQL connection pool.
    """
    # Use a separate test queue to avoid messing with live data
    test_queue = Queue('b2b_tasks_test', connection=redis_conn)
    test_queue.empty()
    
    # 1. Flood the queue with 500 events
    for i in range(500):
        webhook_payload = {
            "payload": {
                "payment": {
                    "entity": {
                        "invoice_id": f"inv_spike_{i}",
                        "amount": 100000, # 1000 INR
                        "customer_id": "cust_spike"
                    }
                }
            }
        }
        test_queue.enqueue('backend.workers.tasks.process_razorpay_event', webhook_payload)
        
    # Assert queue length
    assert len(test_queue) == 500
    
    # 2. Spin up a SimpleWorker in burst mode to process the flooded queue
    worker = SimpleWorker([test_queue], connection=redis_conn)
    
    # We must patch InvoiceRepository in tasks.py to use our in-memory db_session
    # Wait, process_razorpay_event is imported inside the worker and runs in-process since it's a SimpleWorker
    with pytest.MonkeyPatch.context() as m:
        # Define a mock repository class that uses the test DB session
        class MockRepo(InvoiceRepository):
            def __init__(self, session=None):
                super().__init__(session=db_session)
                self._owns_session = False # Don't close the test session
                
        m.setattr('backend.workers.tasks.InvoiceRepository', MockRepo)
        
        # Execute the worker in burst mode (processes everything and exits)
        worker.work(burst=True)
        
    # Assert queue was completely drained
    assert len(test_queue) == 0
    
    # 3. Verify exactly 500 InvoiceDB rows were created
    created_invoices = db_session.query(InvoiceDB).filter(InvoiceDB.id.like("inv_spike_%")).count()
    assert created_invoices == 500
