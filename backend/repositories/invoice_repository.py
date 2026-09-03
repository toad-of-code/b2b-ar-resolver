from typing import Optional
from sqlalchemy.orm import Session
from backend.core.database import SessionLocal
from backend.models.invoice import InvoiceDB

class InvoiceRepository:
    def __init__(self, session: Optional[Session] = None):
        """
        Initializes the repository with an optional session.
        If no session is provided, a new one is created.
        """
        self._session = session or SessionLocal()
        self._owns_session = session is None

    def get_invoice_with_lock(self, invoice_id: str) -> Optional[InvoiceDB]:
        """
        Fetches an invoice by ID and locks the row for update.
        This prevents concurrency overwrites if two webhooks fire simultaneously.
        """
        return self._session.query(InvoiceDB).filter(InvoiceDB.id == invoice_id).with_for_update().first()

    def get_invoice(self, invoice_id: str) -> Optional[InvoiceDB]:
        """
        Fetches an invoice by ID without locking.
        """
        return self._session.query(InvoiceDB).filter(InvoiceDB.id == invoice_id).first()

    def save(self, invoice: InvoiceDB):
        """
        Saves changes to an invoice.
        """
        self._session.add(invoice)
        self._session.commit()
        self._session.refresh(invoice)

    def commit(self):
        """
        Commits the current transaction.
        """
        self._session.commit()

    def rollback(self):
        """
        Rolls back the current transaction.
        """
        self._session.rollback()

    def close(self):
        """
        Closes the session if this repository instance created it.
        """
        if self._owns_session:
            self._session.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """
        Ensures strict finally: session.close() behavior for connection pool health.
        """
        if exc_type is not None:
            self.rollback()
        self.close()
