from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.core.config import settings

# For SQLite, we need to allow multithreading access if used in web server/workers
connect_args = {}
pool_kwargs = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}
else:
    # OPT-007: Explicit pool configuration for production databases.
    # pool_pre_ping: Detect stale connections on checkout (prevents "server closed" errors).
    # pool_recycle: Recycle connections every 30 min (prevents DB-side idle timeouts).
    # pool_size/max_overflow: Bounded pool to prevent connection exhaustion under load.
    pool_kwargs = {
        "pool_pre_ping": True,
        "pool_recycle": 1800,
        "pool_size": 10,
        "max_overflow": 20,
    }

engine = create_engine(
    settings.DATABASE_URL, connect_args=connect_args, **pool_kwargs
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    """Dependency to get DB session for FastAPI"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
