import logging
import os

logger = logging.getLogger(__name__)


class FallbackAdapter:
    """
    Adapter for fallback communication channels (Email via AWS SES, Voice via Twilio).
    Called when WhatsApp communication fails (e.g., number not registered).

    Integrations:
    - AWS SES for email (requires AWS_REGION and AWS_SES_SENDER_EMAIL in config)
    - Twilio for voice (requires TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER in config)

    If credentials are not configured, both methods gracefully degrade to logging.
    """
    def __init__(self):
        self._ses_client = None
        self._twilio_client = None
        self._ses_sender = None
        self._initialized_ses = False
        self._initialized_twilio = False

    def _get_ses_client(self):
        """Lazily initializes the AWS SES client. Returns None if not configured."""
        if self._initialized_ses:
            return self._ses_client

        self._initialized_ses = True
        try:
            from backend.core.config import settings
            if not settings.AWS_REGION or not settings.AWS_SES_SENDER_EMAIL:
                logger.warning(
                    "AWS SES not configured (AWS_REGION or AWS_SES_SENDER_EMAIL missing). "
                    "Email sending will be logged only."
                )
                return None

            import boto3
            self._ses_client = boto3.client('ses', region_name=settings.AWS_REGION)
            self._ses_sender = settings.AWS_SES_SENDER_EMAIL
            logger.info(f"AWS SES client initialized for region {settings.AWS_REGION}")
            return self._ses_client
        except Exception as e:
            logger.warning(f"Failed to initialize AWS SES client: {e}. Email sending will be logged only.")
            return None

    def _get_twilio_client(self):
        """Lazily initializes the Twilio client. Returns None if not configured."""
        if self._initialized_twilio:
            return self._twilio_client

        self._initialized_twilio = True
        try:
            from backend.core.config import settings
            if not settings.TWILIO_ACCOUNT_SID or not settings.TWILIO_AUTH_TOKEN or not settings.TWILIO_FROM_NUMBER:
                logger.warning(
                    "Twilio not configured (TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, or TWILIO_FROM_NUMBER missing). "
                    "Voice calls will be logged only."
                )
                return None

            from twilio.rest import Client as TwilioClient
            self._twilio_client = TwilioClient(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
            logger.info("Twilio client initialized successfully.")
            return self._twilio_client
        except Exception as e:
            logger.warning(f"Failed to initialize Twilio client: {e}. Voice calls will be logged only.")
            return None

    def send_email(self, invoice_id: str, to_email: str, subject: str, body: str) -> bool:
        """
        Sends an email via AWS SES. Gracefully falls back to logging if SES is not configured.
        """
        ses_client = self._get_ses_client()
        if ses_client is None:
            logger.info(
                f"FallbackAdapter (SES - not configured): Would send email for invoice {invoice_id} "
                f"to {to_email}. Subject: {subject}"
            )
            return True

        try:
            response = ses_client.send_email(
                Source=self._ses_sender,
                Destination={
                    'ToAddresses': [to_email]
                },
                Message={
                    'Subject': {'Data': subject, 'Charset': 'UTF-8'},
                    'Body': {
                        'Text': {'Data': body, 'Charset': 'UTF-8'}
                    }
                }
            )
            message_id = response.get('MessageId', 'unknown')
            logger.info(
                f"FallbackAdapter (SES): Email sent for invoice {invoice_id} to {to_email}. "
                f"MessageId: {message_id}"
            )
            return True
        except Exception as e:
            logger.error(f"FallbackAdapter (SES): Failed to send email for invoice {invoice_id} to {to_email}: {e}")
            return False

    def send_voice_call(self, invoice_id: str, phone_number: str) -> bool:
        """
        Initiates a voice call via Twilio. Gracefully falls back to logging if Twilio is not configured.
        """
        twilio_client = self._get_twilio_client()
        if twilio_client is None:
            logger.info(
                f"FallbackAdapter (Voice - not configured): Would initiate call for invoice {invoice_id} "
                f"to {phone_number}."
            )
            return True

        try:
            from backend.core.config import settings
            call = twilio_client.calls.create(
                to=phone_number,
                from_=settings.TWILIO_FROM_NUMBER,
                twiml=f'<Response><Say>This is a payment reminder for invoice {invoice_id}. '
                      f'Please contact your accounts payable team.</Say></Response>'
            )
            logger.info(
                f"FallbackAdapter (Voice): Call initiated for invoice {invoice_id} to {phone_number}. "
                f"Call SID: {call.sid}"
            )
            return True
        except Exception as e:
            logger.error(
                f"FallbackAdapter (Voice): Failed to initiate call for invoice {invoice_id} "
                f"to {phone_number}: {e}"
            )
            return False
