import razorpay
import time
import logging
from backend.core.config import settings

logger = logging.getLogger(__name__)

class InvoiceSplitterService:
    def __init__(self, razorpay_client=None):
        if razorpay_client:
            self.client = razorpay_client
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

        max_retries = 3
        backoff = 1

        for attempt in range(max_retries):
            try:
                payment_link = self.client.payment_link.create(payload)
                logger.info(f"Generated Partial Payment Link for invoice {original_invoice_id}: {payment_link['id']}")
                return payment_link
            except Exception as e:
                logger.warning(f"Razorpay API rate limit or error on attempt {attempt+1}: {e}")
                time.sleep(backoff)
                backoff *= 2
                
        raise RuntimeError(f"Failed to generate partial payment link after {max_retries} attempts.")
