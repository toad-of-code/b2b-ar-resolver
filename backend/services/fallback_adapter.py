import logging
import os
from datetime import datetime, timezone, timedelta

logger = logging.getLogger(__name__)

# TRAI Compliance: Indian Standard Time offset (UTC+5:30)
IST = timezone(timedelta(hours=5, minutes=30))
TRAI_CONTACT_START_HOUR = 9   # 9 AM IST
TRAI_CONTACT_END_HOUR = 18    # 6 PM IST


def is_within_trai_contact_window() -> bool:
    """
    TRAI Compliance Check: Returns True if current IST time is within
    the permitted 9 AM - 6 PM contact window for outbound calls/messages.
    """
    now_ist = datetime.now(IST)
    return TRAI_CONTACT_START_HOUR <= now_ist.hour < TRAI_CONTACT_END_HOUR


def next_trai_window_open() -> datetime:
    """
    Returns the next datetime (in UTC) when the TRAI contact window opens (9 AM IST).
    """
    now_ist = datetime.now(IST)
    if now_ist.hour < TRAI_CONTACT_START_HOUR:
        # Today at 9 AM IST
        next_open = now_ist.replace(hour=TRAI_CONTACT_START_HOUR, minute=0, second=0, microsecond=0)
    else:
        # Tomorrow at 9 AM IST
        next_open = (now_ist + timedelta(days=1)).replace(hour=TRAI_CONTACT_START_HOUR, minute=0, second=0, microsecond=0)
    return next_open.astimezone(timezone.utc)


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
            if settings.should_mock_external:
                logger.info("[SIMULATED SES] External services mocked; email will be logged only.")
                return None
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
            if settings.should_mock_external:
                logger.info("[SIMULATED Twilio] External services mocked; voice call will be logged only.")
                return None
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

    def _generate_hinglish_script(self, invoice_id: str, amount: float = None) -> str:
        """
        Uses the LLM to generate an AI-synthesized Hinglish voice script
        for a payment reminder call. Falls back to a template if LLM fails.
        """
        fallback_script = (
            f"Namaste, yeh ek automated payment reminder hai invoice {invoice_id} ke liye. "
            f"Aapka payment abhi tak pending hai. "
            f"Kripya apni accounts payable team se baat karke payment process karein. "
            f"Agar aapne already payment kar diya hai, toh please humein inform karein. Dhanyavaad."
        )

        from backend.core.config import settings
        if settings.should_mock_external or not settings.ENABLE_LIVE_LLM:
            logger.info(f"[SIMULATED Voice Script] Using deterministic Hinglish template for invoice {invoice_id}")
            return fallback_script
        
        try:
            from backend.services.intent_parser import get_hf_client
            import instructor
            from pydantic import BaseModel, Field
            
            class HinglishScript(BaseModel):
                script: str = Field(
                    ...,
                    description="A polite Hinglish (mix of Hindi and English) voice script for a payment reminder call. Keep it under 60 words. Use simple, professional language."
                )
            
            model_name = "meta-llama/Llama-3.2-3B-Instruct"
            hf_client = get_hf_client(model_name)
            client = instructor.from_openai(hf_client, mode=instructor.Mode.JSON)
            
            amount_str = f" of ₹{amount:,.2f}" if amount else ""
            
            result = client.chat.completions.create(
                model=model_name,
                response_model=HinglishScript,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are a professional B2B accounts receivable agent making a polite payment reminder call in India. "
                            "Generate a short voice script in Hinglish (natural mix of Hindi and English commonly used in Indian business). "
                            "Be polite, professional, and concise. The script will be read aloud by a Hindi text-to-speech engine."
                        )
                    },
                    {
                        "role": "user",
                        "content": f"Generate a Hinglish payment reminder voice script for invoice {invoice_id}{amount_str}."
                    }
                ],
                max_retries=1
            )
            logger.info(f"AI-generated Hinglish script for invoice {invoice_id}")
            return result.script
        except Exception as e:
            logger.warning(f"LLM Hinglish generation failed for {invoice_id}: {e}. Using template.")
            return fallback_script

    def send_voice_call(self, invoice_id: str, phone_number: str, amount: float = None) -> bool:
        """
        F-004: Initiates an AI-synthesized Hinglish voice call via Twilio.
        Uses LLM to generate the script and Twilio's Polly.Aditi (Hindi) for voice synthesis.
        Enforces TRAI 9 AM - 6 PM IST contact window.
        Gracefully falls back to logging if Twilio is not configured.
        """
        # TRAI Compliance: Block outbound calls outside 9 AM - 6 PM IST
        if not is_within_trai_contact_window():
            now_ist = datetime.now(IST)
            next_open = next_trai_window_open()
            logger.warning(
                f"TRAI COMPLIANCE: Voice call for invoice {invoice_id} blocked — "
                f"current IST time {now_ist.strftime('%H:%M')} is outside 9 AM - 6 PM window. "
                f"Deferring to {next_open.astimezone(IST).strftime('%Y-%m-%d %H:%M IST')}."
            )
            # Schedule the call for the next permitted window via RQ
            try:
                from backend.core.queue import task_queue
                task_queue.enqueue_at(
                    next_open,
                    'backend.services.fallback_adapter.deferred_voice_call',
                    invoice_id, phone_number, amount
                )
                logger.info(f"Voice call for {invoice_id} deferred and scheduled for {next_open}.")
            except Exception as e:
                logger.error(f"Failed to schedule deferred voice call for {invoice_id}: {e}")
            return False
        
        # TRAI Compliance: Warn if FROM number is not a 160-series number
        from backend.core.config import settings
        if settings.TWILIO_FROM_NUMBER and not settings.TWILIO_FROM_NUMBER.startswith('+91160'):
            logger.warning(
                f"TRAI COMPLIANCE WARNING: Outbound number {settings.TWILIO_FROM_NUMBER} is not a "
                f"TRAI-registered 160-series number. In production, use a 160-series number "
                f"from an Indian telecom aggregator (Exotel, Kaleyra, etc.)."
            )
        
        # Generate the Hinglish script via LLM
        hinglish_script = self._generate_hinglish_script(invoice_id, amount)
        
        twilio_client = self._get_twilio_client()
        if twilio_client is None:
            logger.info(
                f"FallbackAdapter (Voice - not configured): Would initiate Hinglish AI voice call "
                f"for invoice {invoice_id} to {phone_number}. Script: \"{hinglish_script}\""
            )
            return True

        try:
            from backend.core.config import settings
            # Use Twilio's built-in Amazon Polly voice (Aditi = Hindi)
            # This provides AI voice synthesis without needing a separate TTS service
            twiml = (
                f'<Response>'
                f'<Say voice="Polly.Aditi" language="hi-IN">{hinglish_script}</Say>'
                f'<Pause length="2"/>'
                f'<Say voice="Polly.Aditi" language="hi-IN">'
                f'Agar aapko koi sawal hai, toh kripya is number par call back karein. Dhanyavaad.'
                f'</Say>'
                f'</Response>'
            )
            call = twilio_client.calls.create(
                to=phone_number,
                from_=settings.TWILIO_FROM_NUMBER,
                twiml=twiml
            )
            logger.info(
                f"FallbackAdapter (Voice): Hinglish AI voice call initiated for invoice {invoice_id} "
                f"to {phone_number}. Call SID: {call.sid}"
            )
            return True
        except Exception as e:
            logger.error(
                f"FallbackAdapter (Voice): Failed to initiate call for invoice {invoice_id} "
                f"to {phone_number}: {e}"
            )
            return False


def deferred_voice_call(invoice_id: str, phone_number: str, amount: float = None):
    """
    Module-level function called by RQ scheduler when the TRAI contact window opens.
    Re-invokes send_voice_call, which will now pass the time check.
    """
    adapter = FallbackAdapter()
    adapter.send_voice_call(invoice_id, phone_number, amount)
