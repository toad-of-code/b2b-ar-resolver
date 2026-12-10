import logging
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from backend.api.routes import webhooks, invoices, demo
from backend.core.config import settings
from backend.core.database import engine
from backend.core.queue import redis_conn

logger = logging.getLogger(__name__)

app = FastAPI(title="Razorpay B2B Accounts Receivable Agent API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(webhooks.router, prefix="/webhook", tags=["webhooks"])
app.include_router(invoices.router, prefix="/api/v1/invoices", tags=["invoices"])
app.include_router(demo.router, prefix="/api/v1/demo", tags=["demo"])


@app.get("/health")
async def health_check():
    checks = {"redis": "ok", "database": "ok"}
    healthy = True

    try:
        redis_conn.ping()
    except Exception:
        checks["redis"] = "unavailable"
        healthy = False

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        checks["database"] = "unavailable"
        healthy = False

    if not healthy:
        return JSONResponse(status_code=503, content={"status": "degraded", "checks": checks})

    return {"status": "ok", "checks": checks}
