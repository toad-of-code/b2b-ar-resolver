from sqlalchemy import Column, String, Numeric, DateTime
from sqlalchemy.sql import func
from backend.models.base import Base

class InvoiceDB(Base):
    __tablename__ = 'invoices'

    id = Column(String, primary_key=True, index=True)
    amount = Column(Numeric(precision=12, scale=2), nullable=False)
    current_state = Column(String, nullable=False, default="new")
    customer_id = Column(String, nullable=False)
    customer_phone = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    due_date = Column(DateTime(timezone=True), nullable=True)
    promise_date = Column(String, nullable=True)

