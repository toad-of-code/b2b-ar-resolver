import logging
import razorpay
from decimal import Decimal
from datetime import datetime, date, timezone
from rq.decorators import job
from rq import Retry
from backend.core.queue import redis_conn
from backend.core.config import settings
from backend.repositories.invoice_repository import InvoiceRepository
from backend.models.invoice import InvoiceDB
from backend.models.audit import AuditLogDB
from backend.state_machine.invoice_machine import B2BInvoice, create_invoice_machine
from backend.services.intent_parser import parse_client_intent
from backend.models.schemas import IntentType

logger = logging.getLogger(__name__)

# RQ requires a Retry object for exponential backoff on API failure (Scenario 5.3)
retry_policy = Retry(max=3, interval=[10, 60, 300])


def _fetch_razorpay_due_date(invoice_id: str) -> datetime:
    """
    Fetches the actual due_date of an invoice from the Razorpay Invoice API.
    Falls back to datetime.now(UTC) if the API call fails.
    """
    try:
        client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
        invoice_data = client.invoice.fetch(invoice_id)
        # Razorpay returns expire_by / due_date as a Unix timestamp
        due_ts = invoice_data.get("expire_by") or invoice_data.get("due_date")
        if due_ts:
            return datetime.fromtimestamp(int(due_ts), tz=timezone.utc)
        logger.warning(f"No due_date found in Razorpay response for invoice {invoice_id}. Using current time.")
    except Exception as e:
        logger.warning(f"Failed to fetch due_date from Razorpay for invoice {invoice_id}: {e}. Using current time.")
    return datetime.now(timezone.utc)


def _resolve_invoice_from_phone(phone_number: str, session) -> str:
    """
    Resolves an invoice_id from the sender's phone number by querying the database
    for active (non-paid) invoices associated with that phone.
    Returns the invoice_id of the oldest unpaid invoice, or None if no match.
    """
    try:
        invoice = session.query(InvoiceDB).filter(
            InvoiceDB.customer_phone == phone_number,
            InvoiceDB.current_state != 'paid'
        ).order_by(InvoiceDB.due_date.asc()).first()
        if invoice:
            logger.info(f"Resolved phone {phone_number} to invoice {invoice.id}")
            return invoice.id
    except Exception as e:
        logger.warning(f"Failed to resolve invoice from phone {phone_number}: {e}")
    return None

def _log_audit(session, invoice_id: str, action: str, from_state: str, to_state: str, payload: dict = None):
    """
    Helper to append an immutable AuditLogDB entry.
    """
    audit = AuditLogDB(
        invoice_id=invoice_id,
        action=action,
        from_state=from_state,
        to_state=to_state,
        metadata_payload=payload
    )
    session.add(audit)
    session.flush()

@job('b2b_tasks', connection=redis_conn, timeout=600, retry=retry_policy)
def process_razorpay_event(webhook_payload: dict):
    """
    Processes razorpay `payment.failed` webhooks.
    """
    payload_data = webhook_payload.get("payload", {})
    payment_data = payload_data.get("payment", {}).get("entity", {})
    invoice_id = payment_data.get("invoice_id")
    amount = Decimal(payment_data.get("amount", 0)) / Decimal("100")  # Razorpay amount is in paise
    customer_id = payment_data.get("customer_id", "unknown_customer")

    if not invoice_id:
        logger.error("No invoice_id found in Razorpay webhook payload.")
        return

    with InvoiceRepository() as repo:
        # Fetch with lock
        invoice_db = repo.get_invoice_with_lock(invoice_id)
        
        is_new_invoice = False
        if not invoice_db:
            # This is the first time we've seen this invoice fail. Upsert it.
            logger.info(f"Creating new invoice {invoice_id} from webhook.")
            # Fetch the real due_date from Razorpay's Invoice API
            real_due_date = _fetch_razorpay_due_date(invoice_id)
            invoice_db = InvoiceDB(
                id=invoice_id,
                amount=amount,
                current_state='new',
                customer_id=customer_id,
                due_date=real_due_date
            )
            repo._session.add(invoice_db)
            repo._session.flush()
            is_new_invoice = True
            
            _log_audit(repo._session, invoice_id, "invoice_created", None, "new", {"event": "payment.failed"})

        old_state = invoice_db.current_state

        # Instantiate the pure python object wrapper
        due_date_obj = invoice_db.due_date.date() if invoice_db.due_date else date.today()
        b2b_invoice = B2BInvoice(
            invoice_id=invoice_db.id,
            amount=invoice_db.amount,
            due_date=due_date_obj,
            current_state=old_state
        )
        # Fire transitions based on business rules
        transition_fired = False
        action = None
        
        try:
            # Attach state machine
            machine = create_invoice_machine(b2b_invoice)
            
            if old_state in ['new', 'net_30_warning']:
                if b2b_invoice.is_45_days_overdue(None):
                    b2b_invoice.escalate_45()
                    action = "escalate_45"
                    transition_fired = True
                elif old_state == 'new' and b2b_invoice.is_30_days_overdue(None):
                    b2b_invoice.trigger_30_day_warning()
                    action = "trigger_30_day_warning"
                    transition_fired = True
        except Exception as e:
            logger.error(f"MachineError or transition failed for invoice {invoice_id}: {e}")
            if is_new_invoice:
                repo.commit()
            return
        
        # If transition succeeded, commit to DB and Audit Log
        if transition_fired:
            new_state = b2b_invoice.state
            invoice_db.current_state = new_state
            
            _log_audit(repo._session, invoice_id, action, old_state, new_state, {"triggered_by": "time_logic"})
            
        repo.commit()

@job('b2b_tasks', connection=redis_conn, timeout=600, retry=retry_policy)
def process_whatsapp_message(webhook_payload: dict):
    """
    Processes user replies via WhatsApp.
    """
    entries = webhook_payload.get("entry", [])
    if not entries:
        return
        
    for entry in entries:
        changes = entry.get("changes", [])
        for change in changes:
            value = change.get("value", {})
            messages = value.get("messages", [])
            for msg in messages:
                if msg.get("type") == "text":
                    raw_text = msg.get("text", {}).get("body", "")
                    intent_data = parse_client_intent(raw_text)
                    
                    # Resolve invoice_id: first try explicit context (e.g., reply metadata),
                    # then fall back to phone-number-based DB lookup
                    invoice_id = msg.get("context", {}).get("id")
                    if not invoice_id:
                        # Extract sender phone from the WhatsApp contacts field
                        contacts = value.get("contacts", [])
                        sender_phone = None
                        if contacts:
                            sender_phone = contacts[0].get("wa_id")
                        if not sender_phone:
                            sender_phone = msg.get("from", "")
                        
                        if sender_phone:
                            with InvoiceRepository() as phone_repo:
                                invoice_id = _resolve_invoice_from_phone(sender_phone, phone_repo._session)
                    
                    if not invoice_id:
                        logger.warning("Could not resolve invoice_id from context or phone number in WhatsApp message.")
                        continue
                    
                    with InvoiceRepository() as repo:
                        invoice_db = repo.get_invoice_with_lock(invoice_id)
                        if not invoice_db:
                            logger.error(f"Invoice {invoice_id} not found for WhatsApp reply.")
                            continue
                            
                        old_state = invoice_db.current_state
                        due_date_obj = invoice_db.due_date.date() if invoice_db.due_date else date.today()
                        
                        b2b_invoice = B2BInvoice(
                            invoice_id=invoice_db.id,
                            amount=invoice_db.amount,
                            due_date=due_date_obj,
                            current_state=old_state
                        )
                        try:
                            machine = create_invoice_machine(b2b_invoice)
                            
                            if intent_data.intent_type == IntentType.DISPUTE or intent_data.is_angry:
                                b2b_invoice.dispute_raised()
                                invoice_db.current_state = b2b_invoice.state
                                _log_audit(repo._session, invoice_id, "dispute_raised", old_state, b2b_invoice.state, {"intent": intent_data.model_dump()})
                            
                            elif intent_data.intent_type == IntentType.PROMISE_TO_PAY:
                                b2b_invoice.receive_promise()
                                invoice_db.current_state = b2b_invoice.state
                                _log_audit(repo._session, invoice_id, "receive_promise", old_state, b2b_invoice.state, {"intent": intent_data.model_dump()})
                                
                            elif intent_data.intent_type == IntentType.PAYMENT_CONTACT_UPDATE:
                                # Multi-Stakeholder Routing (Scenario 7.4)
                                new_email = intent_data.contact_email or "accounts@acmecorp.com"
                                _log_audit(
                                    repo._session,
                                    invoice_id,
                                    "contact_update",
                                    old_state,
                                    old_state,
                                    {
                                        "intent": intent_data.model_dump(),
                                        "new_email": new_email,
                                        "action": "invoice_forwarded"
                                    }
                                )
                                from backend.services.fallback_adapter import FallbackAdapter
                                fallback = FallbackAdapter()
                                fallback.send_email(
                                    invoice_id=invoice_id,
                                    to_email=new_email,
                                    subject=f"Forwarded Invoice: {invoice_id}",
                                    body=f"Invoice {invoice_id} has been forwarded for payment processing."
                                )
                                logger.info(f"Multi-Stakeholder Routing: Forwarded invoice {invoice_id} to {new_email}")

                            else:
                                # Zero Trust: UNKNOWN or unmapped intent → Hard Lock
                                b2b_invoice.dispute_raised()  # Transition to legal_dispute (safe state)
                                invoice_db.current_state = b2b_invoice.state
                                _log_audit(repo._session, invoice_id, "hard_lock_unknown_intent", old_state, b2b_invoice.state,
                                           {"intent": intent_data.model_dump(), "reason": "zero_trust_failsafe"})
                                logger.error(f"Hard Lock triggered for invoice {invoice_id}: unknown intent {intent_data.intent_type}")
                                # TODO: Send Slack alert to Account Manager

                        except Exception as e:
                            logger.error(f"Transition failed on Intent {intent_data.intent_type} for {invoice_id}: {e}")
                            
                        repo.commit()
