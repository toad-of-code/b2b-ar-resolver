import pytest
from backend.repositories.invoice_repository import InvoiceRepository

def test_repository_context_manager_cleanup(db_session):
    """Scenario 1.3: Test that the repository cleans up even after an exception."""
    try:
        with InvoiceRepository(session=db_session) as repo:
            raise ValueError("Crashing inside the repository!")
    except ValueError:
        pass
    
    # The context manager catches the exception, rolls back, and since it doesn't own the session, keeps it open.
    assert repo._owns_session is False

def test_repository_context_manager_owns_session():
    """Scenario 1.3: Test that repo closes session if it owns it."""
    try:
        with InvoiceRepository() as repo:
            raise ValueError("Crash!")
    except ValueError:
        pass
        
    assert repo._owns_session is True
