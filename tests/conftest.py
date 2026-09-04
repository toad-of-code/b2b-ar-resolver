import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from backend.models.base import Base
from backend.models.invoice import InvoiceDB
from backend.models.audit import AuditLogDB

@pytest.fixture(scope="function")
def db_session():
    # Use an in-memory SQLite database for fast, isolated tests
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    
    Session = sessionmaker(bind=engine)
    session = Session()
    
    yield session
    
    session.close()
