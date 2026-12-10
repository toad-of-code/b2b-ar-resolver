import razorpay
import time
import uuid
import logging
from backend.core.config import settings

logger = logging.getLogger(__name__)

# OPT-006: Module-level Razorpay client singleton for HTTP connection reuse.
_razorpay_client = None

def _get_razorpay_client():
    global _razorpay_client
    if _razorpay_client is None:
        _razorpay_client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
    return _razorpay_client

class SmartCollectService:
    def __init__(self, razorpay_client=None):
        if razorpay_client:
            self.client = razorpay_client
        elif settings.should_mock_external is True:
            self.client = None
        else:
            self.client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))

    def generate_virtual_account(self, customer_id: str, amount_expected: float = None) -> dict:
        """
        Creates a Smart Collect Virtual Account for offline B2B RTGS/NEFT transfers.
        """
        payload = {
            "receivers": {
                "types": [
                    "bank_account"
                ]
            },
            "description": "B2B Accounts Receivable Escrow",
            "customer_id": customer_id,
            "close_by": int(time.time()) + (30 * 24 * 60 * 60) # 30 days validity
        }
        
        if amount_expected:
            payload["amount_expected"] = int(amount_expected * 100) # Paise

        if self.client is None and settings.should_mock_external is True:
            mock_id = f"va_mock_{uuid.uuid4().hex[:8]}"
            logger.info(f"[SIMULATED Smart Collect] Generated mock Virtual Account {mock_id} for {customer_id}")
            return {
                "id": mock_id,
                "entity": "virtual_account",
                "customer_id": customer_id,
                "status": "active",
                "simulated": True,
                "receivers": [
                    {
                        "entity": "bank_account",
                        "account_number": "MOCK0000123456",
                        "ifsc": "RAZR0000000",
                    }
                ],
            }

        max_retries = 3
        for attempt in range(1, max_retries + 1):
            try:
                virtual_account = self.client.virtual_account.create(payload)
                logger.info(f"Generated Virtual Account for customer {customer_id}: {virtual_account['id']}")
                return virtual_account
            except Exception as e:
                if attempt == max_retries:
                    raise RuntimeError(f"Failed to generate virtual account after {max_retries} attempts: {e}") from e
                wait = 0.5 * (2 ** (attempt - 1))
                logger.warning(f"Virtual account creation attempt {attempt} failed: {e}. Retrying in {wait}s...")
                time.sleep(wait)

    def reconcile_offline_payment(self, invoice_id: str, amount_paid: float, virtual_account_id: str, repo=None) -> dict:
        """
        Reconciles an offline NEFT/RTGS payment with pessimistic row locking.
        Prevents double-crediting if duplicate credit webhooks arrive simultaneously.
        """
        from backend.repositories.invoice_repository import InvoiceRepository
        from backend.models.audit import AuditLogDB
        
        close_repo = False
        if repo is None:
            repo = InvoiceRepository()
            close_repo = True
            
        try:
            invoice = repo.get_invoice_with_lock(invoice_id)
            if not invoice:
                return {"status": "error", "message": f"Invoice {invoice_id} not found."}
                
            if invoice.current_state == "paid":
                # Double payment prevention / overpayment handling
                audit = AuditLogDB(
                    invoice_id=invoice_id,
                    action="duplicate_offline_payment_prevented",
                    from_state="paid",
                    to_state="paid",
                    metadata_payload={
                        "virtual_account_id": virtual_account_id,
                        "amount": amount_paid,
                        "reason": "already_paid"
                    }
                )
                repo._session.add(audit)
                repo.commit()
                return {"status": "rejected_already_paid", "message": "Invoice is already paid. Recorded as overpayment/duplicate."}
                
            old_state = invoice.current_state
            invoice.current_state = "paid"
            audit = AuditLogDB(
                invoice_id=invoice_id,
                action="smart_collect_settled",
                from_state=old_state,
                to_state="paid",
                metadata_payload={
                    "virtual_account_id": virtual_account_id,
                    "amount_paid": amount_paid,
                    "channel": "NEFT/RTGS"
                }
            )
            repo._session.add(audit)
            repo.commit()
            return {"status": "success", "invoice_id": invoice_id, "new_state": "paid"}
        finally:
            if close_repo:
                repo.close()
