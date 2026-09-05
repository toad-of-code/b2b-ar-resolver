import logging
import requests
from datetime import date
from transitions import EventData
from backend.services.whatsapp_adapter import WhatsAppService
from backend.services.billing_engine import BillingEngineService

logger = logging.getLogger(__name__)

whatsapp_service = WhatsAppService()


def _send_slack_alert(message: str):
    """
    Sends an alert to the configured Slack webhook.
    Gracefully degrades to logging if SLACK_WEBHOOK_URL is not configured.
    """
    try:
        from backend.core.config import settings
        if not settings.SLACK_WEBHOOK_URL:
            logger.warning(f"Slack not configured. Alert logged only: {message}")
            return
        
        response = requests.post(
            settings.SLACK_WEBHOOK_URL,
            json={"text": message},
            timeout=10
        )
        if response.status_code == 200:
            logger.info("Slack alert sent successfully.")
        else:
            logger.error(f"Slack alert failed with status {response.status_code}: {response.text}")
    except Exception as e:
        logger.error(f"Failed to send Slack alert: {e}")


def on_enter_net_30_warning(event: EventData):
    """
    Callback fired after entering net_30_warning state.
    Sends friendly DLT template.
    """
    invoice = event.model
    logger.info(f"Invoice {invoice.invoice_id} entered net_30_warning. Triggering WhatsApp/Email reminder.")
    
    # Extract phone or use default dummy
    phone = getattr(invoice, 'customer_phone', '919876543210')
    
    whatsapp_service.send_template(
        invoice_id=invoice.invoice_id,
        recipient_id=phone,
        template_name="payment_reminder_v1",
        components=[
            {
                "type": "button",
                "sub_type": "url",
                "index": "0",
                "parameters": [{"type": "text", "text": invoice.invoice_id}]
            }
        ]
    )

def on_enter_net_45_escalation(event: EventData):
    """
    Callback fired after entering net_45_escalation state.
    Calculates MSMED interest and generates Key Facts Statement (KFS).
    """
    invoice = event.model
    logger.info(f"Invoice {invoice.invoice_id} entered net_45_escalation. MSMED rules apply.")
    
    # Generate real KFS payload using BillingEngineService
    days_overdue = (date.today() - invoice.due_date).days
    billing_engine = BillingEngineService()
    kfs = billing_engine.generate_kfs_payload(
        invoice_id=invoice.invoice_id,
        principal=float(invoice.amount),
        days_overdue=days_overdue
    )
    logger.info(f"KFS generated for invoice {invoice.invoice_id}: Total Due ₹{kfs['total_due_now']}, "
                f"Penal Charges ₹{kfs['accrued_penal_charges']}")
    
    phone = getattr(invoice, 'customer_phone', '919876543210')
    whatsapp_service.send_template(
        invoice_id=invoice.invoice_id,
        recipient_id=phone,
        template_name="escalation_msmed_v1",
        components=[]
    )

def on_enter_promise_to_pay_hold(event: EventData):
    """
    Callback fired after entering promise_to_pay_hold state.
    """
    invoice = event.model
    logger.info(f"Invoice {invoice.invoice_id} put on hold due to Promise to Pay.")

def on_enter_legal_dispute(event: EventData):
    """
    Callback fired after entering legal_dispute state.
    Alerts human Account Manager via Slack.
    """
    invoice = event.model
    logger.error(f"Invoice {invoice.invoice_id} escalated to legal_dispute! Alerting Account Manager.")
    
    # Send real Slack alert to Account Manager
    _send_slack_alert(
        f"🚨 *LEGAL DISPUTE ALERT* 🚨\n"
        f"Invoice `{invoice.invoice_id}` has been escalated to legal dispute.\n"
        f"Amount: ₹{invoice.amount}\n"
        f"Action required: Assign an Account Manager immediately."
    )
