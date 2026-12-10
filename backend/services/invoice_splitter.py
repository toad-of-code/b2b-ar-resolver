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

class InvoiceSplitterService:
    def __init__(self, razorpay_client=None):
        if razorpay_client:
            self.client = razorpay_client
        elif settings.should_mock_external is True:
            self.client = None
        else:
            self.client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))

    def create_partial_payment_link(self, amount: float, original_invoice_id: str, customer_details: dict, remaining_balance: float) -> dict:
        """
        Creates a partial payment link for a user who has requested to pay a portion of their balance.
        """
        if amount <= 0:
            raise ValueError("Partial payment amount must be greater than 0.")
        if amount > remaining_balance:
            raise ValueError(f"Partial payment amount ({amount}) cannot exceed remaining balance ({remaining_balance}).")

        # In a real scenario, we would also cancel the original invoice via API:
        # self.client.invoice.cancel(original_invoice_id)
        
        payload = {
            "amount": int(amount * 100), # Paise
            "currency": "INR",
            "accept_partial": False,
            "description": f"Partial Payment for Invoice {original_invoice_id}",
            "customer": {
                "name": customer_details.get("name", "B2B Client"),
                "email": customer_details.get("email", ""),
                "contact": customer_details.get("contact", "")
            },
            "notify": {
                "sms": True,
                "email": True
            },
            "reminder_enable": True,
            "expire_by": int(time.time()) + (7 * 24 * 60 * 60) # 7 days validity
        }

        if self.client is None and settings.should_mock_external is True:
            mock_id = f"plink_mock_{uuid.uuid4().hex[:8]}"
            logger.info(f"[SIMULATED Razorpay] Generated mock Partial Payment Link {mock_id} for {original_invoice_id}")
            return {
                "id": mock_id,
                "short_url": f"https://mock.razorpay.local/plink/{mock_id}",
                "amount": payload["amount"],
                "currency": "INR",
                "status": "created",
                "simulated": True,
            }

        max_retries = 3
        for attempt in range(1, max_retries + 1):
            try:
                payment_link = self.client.payment_link.create(payload)
                logger.info(f"Generated Partial Payment Link for invoice {original_invoice_id}: {payment_link['id']}")
                return payment_link
            except Exception as e:
                if attempt == max_retries:
                    raise RuntimeError(f"Failed to generate partial payment link after {max_retries} attempts: {e}") from e
                wait = 0.5 * (2 ** (attempt - 1))
                logger.warning(f"Payment link creation attempt {attempt} failed: {e}. Retrying in {wait}s...")
                time.sleep(wait)
