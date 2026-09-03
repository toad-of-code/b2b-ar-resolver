import uuid
import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy.exc import IntegrityError, DataError, ProgrammingError
from backend.core.database import engine
from backend.models.base import Base
from backend.models.invoice import InvoiceDB
from backend.repositories.invoice_repository import InvoiceRepository

def run_test():
    # Ensure tables exist
    Base.metadata.create_all(bind=engine)
    
    print("Testing Scenario 1.2: Schema Validation & Type Strictness")
    
    # --- Test A: Missing required fields ---
    print("\n[Test A] Attempting to save an invoice missing 'amount' and 'customer_id'...")
    try:
        with InvoiceRepository() as repo:
            invalid_invoice = InvoiceDB(
                id=str(uuid.uuid4()),
                current_state="new"
                # 'amount' (Float, nullable=False) is missing!
                # 'customer_id' (String, nullable=False) is missing!
            )
            repo.save(invalid_invoice)
        print("[FAIL] The database allowed an insert with missing required fields!")
    except IntegrityError as e:
        print("[PASS] Caught IntegrityError as expected! Missing fields were blocked.")
        print(f"       -> Details: {e.__cause__}")
    except Exception as e:
        print(f"[FAIL] Unexpected error type: {type(e).__name__} - {e}")
        
    # --- Test B: Invalid data types ---
    print("\n[Test B] Attempting to save an invoice with a string in a float column...")
    try:
        with InvoiceRepository() as repo:
            invalid_type_invoice = InvoiceDB(
                id=str(uuid.uuid4()),
                amount="this_is_not_a_number", # Invalid type (string instead of float)
                customer_id="CUST_999",
                current_state="new"
            )
            repo.save(invalid_type_invoice)
        print("[FAIL] The database allowed invalid data types!")
    except (IntegrityError, DataError, ProgrammingError, ValueError) as e:
        print("[PASS] Caught Database Exception as expected! Invalid type was blocked.")
        print(f"       -> Details: {e.__cause__ if hasattr(e, '__cause__') else e}")
    except Exception as e:
        print(f"[FAIL] Unexpected error type: {type(e).__name__} - {e}")

if __name__ == "__main__":
    run_test()
