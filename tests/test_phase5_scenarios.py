"""
Phase 5 Scenario Tests

Consolidated tests for Phase 5.
"""


# ============================================================
# From test_scenario_5_1.py
# ============================================================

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


# ============================================================
# From test_scenario_5_2.py
# ============================================================

import pytest
from rq import Queue, SimpleWorker
from backend.core.queue import redis_conn


def dummy_task(x: int) -> int:
    """A lightweight generic task simulating worker load."""
    return x * 2


def test_scenario_5_2_memory_garbage_collection():
    """
    Scenario 5.2: Memory Garbage Collection
    Objective: Prove that long-running workers actively prevent memory leaks
    by recycling themselves using the `--max-jobs` parameter.
    """
    # 1. Queue Setup: Initialize a dummy rq.Queue connected to local Redis
    test_queue = Queue('b2b_tasks_test_mem', connection=redis_conn)
    test_queue.empty()

    try:
        # 2. Enqueue Jobs: Enqueue 1,000 dummy generic tasks into the queue
        for i in range(1000):
            test_queue.enqueue(dummy_task, i)

        assert len(test_queue) == 1000

        # 3. Simulate Memory Limit Flag: Instantiate an rq.SimpleWorker
        worker = SimpleWorker([test_queue], connection=redis_conn)

        # 4. Execute Worker (Limited Burst): Call worker.work with max_jobs=100
        # Mimics the --max-jobs 100 flag used in production to recycle worker processes
        worker.work(burst=True, max_jobs=100)

        # 5 & 6. Verify Garbage Collection & Assert Pass Criteria:
        # Assert that the worker processed exactly 100 jobs and exited,
        # leaving exactly 900 unprocessed jobs in the queue.
        assert len(test_queue) == 900

    finally:
        # Cleanup queue after test run
        test_queue.empty()


# ============================================================
# From test_scenario_5_3.py
# ============================================================

from unittest.mock import patch
import pytest
from rq import Queue, SimpleWorker
from rq.registry import ScheduledJobRegistry, FailedJobRegistry
from backend.core.queue import redis_conn
from backend.workers.tasks import process_whatsapp_message, retry_policy


def test_scenario_5_3_exponential_backoff_on_api_failure():
    """
    Scenario 5.3: Exponential Backoff on API Failure
    Objective: Prove that when a third-party API (like HuggingFace) goes down,
    the worker does not silently fail or permanently discard the job, but instead
    schedules a retry with exponential backoff in the ScheduledJobRegistry.
    """
    # 1. Queue Setup: Initialize isolated test queue connected to local Redis
    test_queue = Queue('b2b_tasks_test_retry', connection=redis_conn)
    test_queue.empty()

    scheduled_registry = ScheduledJobRegistry(queue=test_queue)
    failed_registry = FailedJobRegistry(queue=test_queue)

    # Clean any stale registry entries
    for jid in scheduled_registry.get_job_ids():
        scheduled_registry.remove(jid, delete_job=True)
    for jid in failed_registry.get_job_ids():
        failed_registry.remove(jid, delete_job=True)

    try:
        # 2. Mock Failure: Intercept parse_client_intent to simulate HuggingFace 503
        with patch('backend.workers.tasks.parse_client_intent') as mock_parse:
            mock_parse.side_effect = Exception("503 Service Unavailable: HuggingFace API is down")

            # 3. Trigger Job: Enqueue a mock WhatsApp reply event
            mock_whatsapp_payload = {
                "entry": [
                    {
                        "changes": [
                            {
                                "value": {
                                    "messages": [
                                        {
                                            "type": "text",
                                            "text": {
                                                "body": "Bhai kal pakka payment kar dunga"
                                            },
                                            "context": {
                                                "id": "inv_test_retry_101"
                                            }
                                        }
                                    ]
                                }
                            }
                        ]
                    }
                ]
            }

            job = test_queue.enqueue(
                process_whatsapp_message,
                mock_whatsapp_payload,
                retry=retry_policy
            )
            assert len(test_queue) == 1

            # 4. Execute Worker: Run SimpleWorker in burst mode to process the job
            worker = SimpleWorker([test_queue], connection=redis_conn)
            worker.work(burst=True)

        # 5. Access Registries and Assert Pass Criteria
        scheduled_job_ids = scheduled_registry.get_job_ids()
        failed_job_ids = failed_registry.get_job_ids()

        # PASS CRITERIA:
        # The failed job must be in ScheduledJobRegistry (scheduled for retry backoff)
        assert job.id in scheduled_job_ids, (
            f"Expected job {job.id} to be scheduled for retry in ScheduledJobRegistry, "
            f"but found: {scheduled_job_ids}"
        )

        # The job must NOT be dumped into FailedJobRegistry
        assert job.id not in failed_job_ids, (
            f"Job {job.id} was prematurely placed into FailedJobRegistry"
        )

        # Refresh job instance from Redis and verify retry countdown
        job.refresh()
        assert job.retries_left == 2, f"Expected 2 retries remaining, got {job.retries_left}"

    finally:
        # Cleanup registries and queue
        for jid in scheduled_registry.get_job_ids():
            scheduled_registry.remove(jid, delete_job=True)
        for jid in failed_registry.get_job_ids():
            failed_registry.remove(jid, delete_job=True)
        test_queue.empty()

