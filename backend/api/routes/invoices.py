from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from typing import List, Optional
from pydantic import BaseModel, ConfigDict
from decimal import Decimal
from datetime import datetime

from backend.core.database import get_db
from backend.models.invoice import InvoiceDB
from backend.models.audit import AuditLogDB

router = APIRouter()

class InvoiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    amount: Decimal
    current_state: str
    customer_id: str
    customer_phone: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    due_date: Optional[datetime] = None
    promise_date: Optional[str] = None

class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    invoice_id: str
    action: str
    from_state: Optional[str] = None
    to_state: Optional[str] = None
    metadata_payload: Optional[dict] = None
    created_at: Optional[datetime] = None

@router.get("/", response_model=List[InvoiceResponse])
def get_invoices(
    db: Session = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=200, description="Max invoices to return (1-200)"),
    offset: int = Query(default=0, ge=0, description="Number of invoices to skip")
):
    """
    Fetch invoices for the Enterprise Dashboard with pagination.
    Strictly read-only endpoint.
    """
    # OPT-016: Paginated query to avoid unbounded memory/payload growth.
    invoices = db.query(InvoiceDB) \
        .order_by(InvoiceDB.created_at.desc()) \
        .limit(limit) \
        .offset(offset) \
        .all()
    return invoices

@router.get("/{invoice_id}/audit", response_model=List[AuditLogResponse])
def get_invoice_audit(
    invoice_id: str,
    db: Session = Depends(get_db)
):
    """
    Fetch the immutable audit trail for a specific invoice.
    """
    logs = db.query(AuditLogDB) \
        .filter(AuditLogDB.invoice_id == invoice_id) \
        .order_by(AuditLogDB.created_at.asc()) \
        .all()
    return logs
