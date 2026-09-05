from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from backend.api.routes import webhooks, invoices, demo
from backend.core.queue import redis_conn

app = FastAPI(title="Razorpay B2B Accounts Receivable Agent API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # In production, restrict to frontend domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(webhooks.router, prefix="/webhook", tags=["webhooks"])
app.include_router(invoices.router, prefix="/api/v1/invoices", tags=["invoices"])
app.include_router(demo.router, prefix="/api/v1/demo", tags=["demo"])

@app.get("/health")
async def health_check():
    try:
        redis_conn.ping()
        return {"status": "ok"}
    except Exception:
        return JSONResponse(status_code=503, content={"status": "redis_unavailable"})
