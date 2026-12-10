from redis import Redis
from rq import Queue
from backend.core.config import settings

redis_url = settings.REDIS_URL
redis_conn = Redis.from_url(redis_url)

# The queue for background B2B tasks
task_queue = Queue('b2b_tasks', connection=redis_conn)
