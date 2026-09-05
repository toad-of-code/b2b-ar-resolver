import logging

logger = logging.getLogger(__name__)

class FallbackAdapter:
    """
    Adapter for fallback communication channels (Email via AWS SES, Voice via Twilio).
    Called when WhatsApp communication fails (e.g., number not registered).
    """
    def __init__(self):
        pass

    def send_email(self, invoice_id: str, to_email: str, subject: str, body: str) -> bool:
        """
        Sends an email via AWS SES. Mocked for Phase 6.
        """
        logger.info(f"FallbackAdapter (SES): Sending email for invoice {invoice_id} to {to_email}. Subject: {subject}")
        # Placeholder for actual boto3 SES call
        return True

    def send_voice_call(self, invoice_id: str, phone_number: str) -> bool:
        """
        Initiates a voice call via Twilio. Mocked for Phase 6.
        """
        logger.info(f"FallbackAdapter (Voice): Initiating call for invoice {invoice_id} to {phone_number}.")
        # Placeholder for actual Twilio call
        return True
