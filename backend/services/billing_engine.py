import time
import logging
from typing import Dict
from backend.core.config import settings

logger = logging.getLogger(__name__)

class BillingEngineService:
    def __init__(self, repo_rate: float = settings.RBI_REPO_RATE):
        self.repo_rate = repo_rate
        # MSMED act implies 3x bank rate
        self.penal_interest_rate_annual = self.repo_rate * 3

    def calculate_penal_charges(self, principal: float, days_overdue: int) -> float:
        """
        Calculates penal charges based on the MSMED act (3x Bank Rate)
        Compound interest is calculated monthly, but for simplicity here we approximate daily compounding
        or simple interest depending on the specific implementation requirements.
        Here we use simple interest for daily granularity as a baseline.
        """
        if days_overdue <= 45:
            return 0.0
        
        # Calculate interest from day 1 if they exceed 45 days (common interpretation)
        # Interest = P * R * T / (365 * 100)
        interest = principal * self.penal_interest_rate_annual * days_overdue / (365 * 100)
        return round(interest, 2)

    def generate_kfs_payload(self, invoice_id: str, principal: float, days_overdue: int) -> Dict:
        """
        Generates a Key Facts Statement (KFS) payload for a delinquent B2B invoice.
        """
        penal_charges = self.calculate_penal_charges(principal, days_overdue)
        total_due = principal + penal_charges
        
        kfs = {
            "invoice_id": invoice_id,
            "principal_outstanding": principal,
            "days_overdue": days_overdue,
            "penal_interest_rate_annual": self.penal_interest_rate_annual,
            "accrued_penal_charges": penal_charges,
            "total_due_now": total_due,
            "generated_at": int(time.time()),
            "legal_notice": "Under the MSMED Act, 2006, interest is liable to be paid at three times the bank rate." if days_overdue > 45 else ""
        }
        
        logger.info(f"Generated KFS for invoice {invoice_id}. Total Due: {total_due}")
        return kfs
