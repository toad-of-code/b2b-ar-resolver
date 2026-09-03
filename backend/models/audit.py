from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, JSON
from sqlalchemy.sql import func
from backend.models.base import Base

class AuditLogDB(Base):
    __tablename__ = 'audit_logs'

    id = Column(Integer, primary_key=True, autoincrement=True)
    invoice_id = Column(String, ForeignKey('invoices.id'), index=True, nullable=False)
    action = Column(String, nullable=False)
    from_state = Column(String, nullable=True)
    to_state = Column(String, nullable=True)
    metadata_payload = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

from sqlalchemy import event
from sqlalchemy.exc import IntegrityError

@event.listens_for(AuditLogDB, "before_update")
def receive_before_update(mapper, connection, target):
    raise IntegrityError("Audit logs are append-only. UPDATE operations are strictly prohibited.", orig=None, params=None)

@event.listens_for(AuditLogDB, "before_delete")
def receive_before_delete(mapper, connection, target):
    raise IntegrityError("Audit logs are append-only. DELETE operations are strictly prohibited.", orig=None, params=None)

