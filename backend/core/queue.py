from redis import Redis
from rq import Queue
import os

redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
redis_conn = Redis.from_url(redis_url)

# The queue for background B2B tasks
task_queue = Queue('b2b_tasks', connection=redis_conn)
