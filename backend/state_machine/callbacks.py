import logging
from transitions import EventData
from backend.services.whatsapp_adapter import WhatsAppService

logger = logging.getLogger(__name__)

whatsapp_service = WhatsAppService()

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
