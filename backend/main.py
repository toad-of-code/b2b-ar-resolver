from fastapi import FastAPI
from fastapi.responses import JSONResponse
from backend.api.routes import webhooks
from backend.core.queue import redis_conn

app = FastAPI(title="Razorpay B2B Accounts Receivable Agent API")

app.include_router(webhooks.router, prefix="/webhook", tags=["webhooks"])

@app.get("/health")
async def health_check():
    try:
        redis_conn.ping()
        return {"status": "ok"}
    except Exception:
        return JSONResponse(status_code=503, content={"status": "redis_unavailable"})
