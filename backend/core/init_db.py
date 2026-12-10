"""
Idempotent database schema initialization entry point.

Imports all SQLAlchemy models before creating metadata so that tables
are created cleanly on a fresh PostgreSQL or SQLite instance without
modifying existing data.
"""
import logging
import sys
import time
from sqlalchemy import text

from backend.core.database import engine
from backend.models.base import Base
from backend.models.invoice import InvoiceDB  # noqa: F401
from backend.models.audit import AuditLogDB  # noqa: F401

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def wait_for_db(max_attempts: int = 15, delay_seconds: float = 2.0) -> None:
    """Bounded readiness check waiting for the database to accept connections."""
    last_error = None
    for attempt in range(1, max_attempts + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            logger.info("Database connection verified (attempt %d/%d).", attempt, max_attempts)
            return
        except Exception as exc:
            last_error = exc
            logger.warning(
                "Database not ready (attempt %d/%d): %s. Retrying in %.1fs...",
                attempt,
                max_attempts,
                exc,
                delay_seconds,
            )
            time.sleep(delay_seconds)
    raise RuntimeError(f"Database readiness check failed after {max_attempts} attempts: {last_error}")


def init_db() -> None:
    """Initializes database tables idempotently."""
    wait_for_db()
    Base.metadata.create_all(bind=engine)
    logger.info("Database schema initialized successfully.")


if __name__ == "__main__":
    try:
        init_db()
    except Exception as exc:
        logger.error("Database initialization failed: %s", exc)
        sys.exit(1)
