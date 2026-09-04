from fastapi import FastAPI
from backend.api.routes import webhooks

app = FastAPI(title="Razorpay B2B Accounts Receivable Agent API")

app.include_router(webhooks.router, prefix="/webhook", tags=["webhooks"])

@app.get("/health")
async def health_check():
    return {"status": "ok"}
