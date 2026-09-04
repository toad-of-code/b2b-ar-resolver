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
