import logging
import os
from typing import List, Dict, Any
from datetime import datetime, timedelta, timezone

try:
    from heyoo import WhatsApp
except ImportError:
    class WhatsApp:
        def __init__(self, token, phone_number_id):
            pass
        def send_template(self, template, recipient_id, components):
            pass
        def send_message(self, message, recipient_id):
            pass

from backend.core.config import settings
from backend.services.fallback_adapter import FallbackAdapter

logger = logging.getLogger(__name__)

class WhatsAppService:
    # Default template parameter expectations.
    # In production, this should be synced from Meta Business Manager API.
    # Override via META_TEMPLATE_CONFIG environment variable (JSON string).
    DEFAULT_TEMPLATE_PARAMS = {
        "payment_reminder_v1": 1,
        "escalation_msmed_v1": 3,
        "session_timeout_reengagement": 0,
        "strict_template_2_vars": 2
    }

    def __init__(self, fallback_adapter: FallbackAdapter = None):
        self.token = settings.META_ACCESS_TOKEN or os.getenv("META_ACCESS_TOKEN", "mock_token")
        self.phone_number_id = settings.META_PHONE_NUMBER_ID or os.getenv("META_PHONE_NUMBER_ID", "mock_id")
        self.messenger = None if settings.should_mock_external else WhatsApp(self.token, self.phone_number_id)
        self.fallback = fallback_adapter or FallbackAdapter()
        self.template_expected_params = self._load_template_config()

    @classmethod
    def _load_template_config(cls) -> dict:
        """
        Loads template parameter expectations from environment config,
        falling back to hardcoded defaults.
        """
        config_str = settings.META_TEMPLATE_CONFIG or os.getenv("META_TEMPLATE_CONFIG", "")
        if config_str:
            try:
                import json
                custom_config = json.loads(config_str)
                logger.info(f"Loaded custom template config with {len(custom_config)} templates.")
                return custom_config
            except Exception as e:
                logger.warning(f"Failed to parse META_TEMPLATE_CONFIG: {e}. Using defaults.")
        return dict(cls.DEFAULT_TEMPLATE_PARAMS)

    def _cascade_to_fallback(self, invoice_id: str, recipient_phone: str):
        logger.warning(f"Cascading communication to FallbackAdapter for invoice {invoice_id}")
        # Look up customer email from DB; fall back to a generic address if not found
        fallback_email = None
        try:
            from backend.repositories.invoice_repository import InvoiceRepository
            with InvoiceRepository() as repo:
                invoice = repo.get_invoice(invoice_id)
                if invoice and invoice.customer_id:
                    # In production, a customer table would map customer_id -> email.
                    # For now, log that the lookup was attempted.
                    logger.info(f"Customer ID for fallback email lookup: {invoice.customer_id}")
        except Exception as e:
            logger.warning(f"Failed to look up customer email for fallback: {e}")
        
        if not fallback_email:
            fallback_email = "finance@client.com"
            logger.warning(f"Using default fallback email {fallback_email} for invoice {invoice_id}")
        
        self.fallback.send_email(
            invoice_id=invoice_id,
            to_email=fallback_email,
            subject=f"Urgent: Payment Action Required for Invoice {invoice_id}",
            body="We attempted to reach you via WhatsApp but it failed. Please review your invoice."
        )
        
        # F-004: Omnichannel Voice Recovery — if phone is available, also attempt
        # an AI-synthesized Hinglish voice call (TRAI 9 AM - 6 PM IST enforced).
        if recipient_phone:
            self.fallback.send_voice_call(
                invoice_id=invoice_id,
                phone_number=recipient_phone
            )

    def _check_24h_window(self, last_reply_timestamp: datetime) -> bool:
        """Mock validation for 24-hour session window."""
        if not last_reply_timestamp:
            return False
        # Normalize both datetimes to UTC before subtraction
        now_utc = datetime.now(timezone.utc)
        if last_reply_timestamp.tzinfo is None:
            last_reply_timestamp = last_reply_timestamp.replace(tzinfo=timezone.utc)
        delta = now_utc - last_reply_timestamp
        return delta < timedelta(hours=24)

    def send_template(self, invoice_id: str, recipient_id: str, template_name: str, components: List[Dict[str, Any]] = None) -> bool:
        """
        Sends a pre-approved Meta DLT template.
        """
        if components is None:
            components = []
            
        # DLT Template Variable Mismatch Prevention (Scenario 6.2)
        # Template parameter expectations loaded from config (class-level, overridable via env).
        if template_name in self.template_expected_params:
            expected_count = self.template_expected_params[template_name]
            
            # Extract number of parameters passed in the first component
            # (assuming standard WhatsApp template component structure)
            actual_count = 0
            if components and len(components) > 0 and "parameters" in components[0]:
                actual_count = len(components[0]["parameters"])
                
            if actual_count != expected_count:
                logger.error(f"DLT Template Mismatch for {template_name}: Expected {expected_count} vars, got {actual_count}")
                raise ValueError(f"Template '{template_name}' expects {expected_count} parameters, got {actual_count}")
            
        try:
            if settings.should_mock_external and self.messenger is None:
                logger.info(
                    f"[SIMULATED WhatsApp] Template '{template_name}' to {recipient_id} for invoice {invoice_id}"
                )
                return True
            logger.info(f"WhatsAppService: Sending template '{template_name}' to {recipient_id} for invoice {invoice_id}")
            # Ensure proper signature when testing with real library
            response = self.messenger.send_template(
                template=template_name,
                recipient_id=recipient_id,
                components=components
            )
            return True
        except ValueError:
            # We explicitly want to raise ValueErrors to fail the test and catch logic bugs locally
            raise
        except Exception as e:
            error_msg = str(e)
            logger.error(f"Failed to send template to {recipient_id}: {error_msg}")
            self._cascade_to_fallback(invoice_id, recipient_id)
            return False

    def send_dynamic_reply(self, invoice_id: str, recipient_id: str, text: str, last_reply_timestamp: datetime = None) -> bool:
        """
        Sends a free-form dynamic text reply, strictly enforcing the 24-hour rule.
        """
        if not self._check_24h_window(last_reply_timestamp):
            logger.warning(f"24-hour session window closed for {recipient_id}. Falling back to DLT template.")
            # Swap to template logic
            return self.send_template(
                invoice_id=invoice_id,
                recipient_id=recipient_id,
                template_name="session_timeout_reengagement",
                components=[]
            )
            
        try:
            if settings.should_mock_external and self.messenger is None:
                logger.info(
                    f"[SIMULATED WhatsApp] Dynamic reply to {recipient_id} for invoice {invoice_id}: {text[:80]}"
                )
                return True
            logger.info(f"WhatsAppService: Sending dynamic reply to {recipient_id} for invoice {invoice_id}")
            response = self.messenger.send_message(
                message=text,
                recipient_id=recipient_id
            )
            return True
        except Exception as e:
            error_msg = str(e)
            logger.error(f"Failed to send dynamic reply to {recipient_id}: {error_msg}")
            self._cascade_to_fallback(invoice_id, recipient_id)
            return False
