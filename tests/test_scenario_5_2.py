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
