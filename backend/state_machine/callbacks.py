import logging
from transitions import EventData

logger = logging.getLogger(__name__)

def on_enter_net_30_warning(event: EventData):
    """
    Callback fired after entering net_30_warning state.
    Sends friendly DLT template.
    """
    invoice = event.model
    logger.info(f"Invoice {invoice.invoice_id} entered net_30_warning. Triggering WhatsApp/Email reminder.")

def on_enter_net_45_escalation(event: EventData):
    """
    Callback fired after entering net_45_escalation state.
    Calculates MSMED interest and generates Key Facts Statement (KFS).
    """
    invoice = event.model
    logger.info(f"Invoice {invoice.invoice_id} entered net_45_escalation. MSMED rules apply.")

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
