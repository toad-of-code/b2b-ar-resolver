from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.core.database import get_db
from backend.core.session import get_session_invoice_prefix
from backend.models.audit import AuditLogDB
from backend.models.invoice import InvoiceDB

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


@router.get("", response_model=List[InvoiceResponse], include_in_schema=False)
@router.get("/", response_model=List[InvoiceResponse])
def get_invoices(
    request: Request,
    db: Session = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=200, description="Max invoices to return (1-200)"),
    offset: int = Query(default=0, ge=0, description="Number of invoices to skip"),
):
    """
    Fetch invoices for the Enterprise Dashboard with pagination.
    In PUBLIC_DEMO_MODE, scopes results to the caller's synthetic demo session.
    """
    query = db.query(InvoiceDB)
    if settings.PUBLIC_DEMO_MODE:
        prefix = get_session_invoice_prefix(request)
        if not prefix:
            return []
        escaped_prefix = prefix.replace("\\", "\\\\").replace("_", "\\_").replace("%", "\\%")
        query = query.filter(InvoiceDB.id.like(f"{escaped_prefix}%", escape="\\"))

    invoices = (
        query.order_by(InvoiceDB.created_at.desc())
        .limit(limit)
        .offset(offset)
        .all()
    )
    return invoices


@router.get("/{invoice_id}/audit", response_model=List[AuditLogResponse])
def get_invoice_audit(
    invoice_id: str,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Fetch the immutable audit trail for a specific invoice.
    In PUBLIC_DEMO_MODE, enforces session ownership of the synthetic invoice.
    """
    if settings.PUBLIC_DEMO_MODE:
        prefix = get_session_invoice_prefix(request)
        if not prefix or not invoice_id.startswith(prefix):
            raise HTTPException(status_code=403, detail="Access denied for this demo session.")

    logs = (
        db.query(AuditLogDB)
        .filter(AuditLogDB.invoice_id == invoice_id)
        .order_by(AuditLogDB.created_at.asc())
        .all()
    )
    return logs
