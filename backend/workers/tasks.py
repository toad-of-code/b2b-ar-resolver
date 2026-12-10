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

# OPT-006: Module-level Razorpay client singleton for HTTP connection reuse.
_razorpay_client = None

def _get_razorpay_client():
    global _razorpay_client
    if _razorpay_client is None:
        _razorpay_client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
    return _razorpay_client


def _fetch_razorpay_due_date(invoice_id: str) -> datetime:
    """
    Fetches the actual due_date of an invoice from the Razorpay Invoice API.
    Falls back to datetime.now(UTC) if mocked or if the API call fails.
    """
    if settings.should_mock_external:
        logger.info(f"[SIMULATED Razorpay] Skipping live due_date fetch for {invoice_id}.")
        return datetime.now(timezone.utc)
    try:
        client = _get_razorpay_client()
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
                    
                    # OPT-010: Use a single InvoiceRepository for both phone
                    # resolution and invoice processing to avoid duplicate sessions.
                    with InvoiceRepository() as repo:
                        if not invoice_id:
                            # Extract sender phone from the WhatsApp contacts field
                            contacts = value.get("contacts", [])
                            sender_phone = None
                            if contacts:
                                sender_phone = contacts[0].get("wa_id")
                            if not sender_phone:
                                sender_phone = msg.get("from", "")
                            
                            if sender_phone:
                                invoice_id = _resolve_invoice_from_phone(sender_phone, repo._session)
                    
                        if not invoice_id:
                            logger.warning("Could not resolve invoice_id from context or phone number in WhatsApp message.")
                            continue
                    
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
                                invoice_db.promise_date = intent_data.promise_date
                                _log_audit(repo._session, invoice_id, "receive_promise", old_state, b2b_invoice.state, {"intent": intent_data.model_dump(), "promise_date": intent_data.promise_date})
                                
                                # Schedule the follow-up ping if date is provided
                                if intent_data.promise_date:
                                    try:
                                        target_date = datetime.strptime(intent_data.promise_date, "%Y-%m-%d")
                                        # Schedule for 10:00 AM on the promise date
                                        target_time = datetime(target_date.year, target_date.month, target_date.day, 10, 0, tzinfo=timezone.utc)
                                        # Use RQ's native scheduling (enqueue_at)
                                        from backend.core.queue import task_queue
                                        task_queue.enqueue_at(
                                            target_time,
                                            'backend.workers.tasks.send_promise_ping',
                                            invoice_id
                                        )
                                        logger.info(f"Scheduled follow-up ping for {invoice_id} at {target_time}")
                                    except Exception as e:
                                        logger.error(f"Failed to parse promise_date '{intent_data.promise_date}' or schedule task: {e}")
                                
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
                                # OPT-011: Reuse module-level singleton instead of re-creating per message.
                                from backend.services.fallback_adapter import FallbackAdapter
                                if not hasattr(process_whatsapp_message, '_fallback'):
                                    process_whatsapp_message._fallback = FallbackAdapter()
                                fallback = process_whatsapp_message._fallback
                                fallback.send_email(
                                    invoice_id=invoice_id,
                                    to_email=new_email,
                                    subject=f"Forwarded Invoice: {invoice_id}",
                                    body=f"Invoice {invoice_id} has been forwarded for payment processing."
                                )
                                logger.info(f"Multi-Stakeholder Routing: Forwarded invoice {invoice_id} to {new_email}")

                            elif intent_data.intent_type == IntentType.PAYMENT_METHOD_CONSTRAINT:
                                from backend.services.smart_collect import SmartCollectService
                                smart_collect = SmartCollectService()
                                va = smart_collect.generate_virtual_account(invoice_db.customer_id, float(invoice_db.amount))
                                
                                from backend.services.whatsapp_adapter import WhatsAppService
                                whatsapp = WhatsAppService()
                                phone = invoice_db.customer_phone or "919876543210"
                                
                                reply_text = (
                                    f"We have generated a secure Virtual Account for your offline payment via NEFT/RTGS.\n"
                                    f"Account Number: {va['receivers'][0]['account_number']}\n"
                                    f"IFSC: {va['receivers'][0]['ifsc']}\n"
                                    f"This account is valid for 30 days."
                                )
                                whatsapp.send_dynamic_reply(invoice_id, phone, reply_text)
                                _log_audit(repo._session, invoice_id, "virtual_account_generated", old_state, old_state, {"va_id": va["id"]})
                                
                            elif intent_data.intent_type == IntentType.LEDGER_CONFLICT:
                                import asyncio
                                from backend.services.razorpay_mcp_client import RazorpayMCPClient
                                
                                logger.info(f"LEDGER_CONFLICT detected for {invoice_id}. Initiating real-time MCP ledger check.")
                                mcp = RazorpayMCPClient()
                                
                                try:
                                    recon_result = asyncio.run(mcp.fetch_settlement_recon_details(invoice_id=invoice_id))
                                    if recon_result.get("status") == "settled" or recon_result.get("paid") is True:
                                        b2b_invoice.state = 'paid'
                                        invoice_db.current_state = 'paid'
                                        _log_audit(repo._session, invoice_id, "ledger_reconciled_via_mcp", old_state, 'paid', {"recon_result": recon_result})
                                        logger.info(f"Invoice {invoice_id} reconciled successfully via MCP.")
                                    else:
                                        raise Exception("MCP check could not verify payment.")
                                except Exception as e:
                                    logger.warning(f"MCP Ledger check failed or payment unverified for {invoice_id}: {e}")
                                    b2b_invoice.dispute_raised()
                                    invoice_db.current_state = b2b_invoice.state
                                    _log_audit(repo._session, invoice_id, "dispute_raised", old_state, b2b_invoice.state, {"reason": "ledger_conflict_unverified"})
                                    
                                    from backend.services.whatsapp_adapter import WhatsAppService
                                    whatsapp = WhatsAppService()
                                    phone = invoice_db.customer_phone or "919876543210"
                                    whatsapp.send_dynamic_reply(invoice_id, phone, "We are currently verifying your payment against our settlement logs. Your account manager will be in touch shortly.")

                            elif intent_data.intent_type == IntentType.PARTIAL_PAYMENT:
                                # F-007: Dynamic Invoice Splitter
                                from backend.services.invoice_splitter import InvoiceSplitterService
                                splitter = InvoiceSplitterService()
                                partial_amount = intent_data.extracted_amount or (float(invoice_db.amount) * 0.5)
                                remaining = float(invoice_db.amount)
                                customer_details = {
                                    "name": invoice_db.customer_id,
                                    "contact": invoice_db.customer_phone or ""
                                }
                                payment_link = splitter.create_partial_payment_link(
                                    amount=partial_amount,
                                    original_invoice_id=invoice_id,
                                    customer_details=customer_details,
                                    remaining_balance=remaining
                                )
                                link_url = payment_link.get("short_url", payment_link.get("id", "N/A"))
                                
                                from backend.services.whatsapp_adapter import WhatsAppService
                                whatsapp = WhatsAppService()
                                phone = invoice_db.customer_phone or "919876543210"
                                reply_text = (
                                    f"We've generated a partial payment link for ₹{partial_amount:,.2f}.\n"
                                    f"Pay here: {link_url}\n"
                                    f"Remaining balance: ₹{remaining - partial_amount:,.2f}"
                                )
                                whatsapp.send_dynamic_reply(invoice_id, phone, reply_text)
                                _log_audit(repo._session, invoice_id, "partial_payment_link_generated", old_state, old_state,
                                           {"partial_amount": partial_amount, "link_id": payment_link.get("id")})
                                logger.info(f"Partial payment link generated for {invoice_id}: {link_url}")

                            elif intent_data.intent_type == IntentType.MISSING_PO:
                                # F-009: AR Disconnect Resolver — pause dunning, alert Account Manager
                                b2b_invoice.receive_promise()  # Pause dunning (reuse promise_to_pay_hold)
                                invoice_db.current_state = b2b_invoice.state
                                _log_audit(repo._session, invoice_id, "missing_po_hold", old_state, b2b_invoice.state,
                                           {"intent": intent_data.model_dump(), "reason": "administrative_friction"})
                                
                                # Send targeted Slack alert
                                from backend.state_machine.callbacks import _send_slack_alert
                                _send_slack_alert(
                                    f"📋 *MISSING PO ALERT* 📋\n"
                                    f"Invoice `{invoice_id}` has been paused due to a missing Purchase Order.\n"
                                    f"Customer: {invoice_db.customer_id}\n"
                                    f"Amount: ₹{invoice_db.amount}\n"
                                    f"Original message: \"{raw_text}\"\n"
                                    f"Action required: Provide the PO number to the client."
                                )
                                
                                from backend.services.whatsapp_adapter import WhatsAppService
                                whatsapp = WhatsAppService()
                                phone = invoice_db.customer_phone or "919876543210"
                                whatsapp.send_dynamic_reply(invoice_id, phone,
                                    "We understand you're missing the Purchase Order. We've paused all reminders and notified your Account Manager to resolve this immediately.")
                                logger.info(f"MISSING_PO: Invoice {invoice_id} paused. Slack alert sent.")

                            else:
                                # Zero Trust: UNKNOWN or unmapped intent → Hard Lock
                                b2b_invoice.dispute_raised()  # Transition to legal_dispute (safe state)
                                invoice_db.current_state = b2b_invoice.state
                                _log_audit(repo._session, invoice_id, "hard_lock_unknown_intent", old_state, b2b_invoice.state,
                                           {"intent": intent_data.model_dump(), "reason": "zero_trust_failsafe"})
                                logger.error(f"Hard Lock triggered for invoice {invoice_id}: unknown intent {intent_data.intent_type}")

                        except Exception as e:
                            logger.error(f"Transition failed on Intent {intent_data.intent_type} for {invoice_id}: {e}")
                            
                        repo.commit()

@job('b2b_tasks', connection=redis_conn, timeout=60, retry=retry_policy)
def send_promise_ping(invoice_id: str):
    """
    Sends a follow-up ping on the promised payment date.
    """
    with InvoiceRepository() as repo:
        invoice_db = repo.get_invoice_with_lock(invoice_id)
        if not invoice_db:
            return
            
        if invoice_db.current_state != 'promise_to_pay_hold':
            logger.info(f"Invoice {invoice_id} is no longer in promise_to_pay_hold state (current: {invoice_db.current_state}). Skipping ping.")
            return
            
        # Send the WhatsApp reminder
        from backend.services.whatsapp_adapter import WhatsAppService
        whatsapp = WhatsAppService()
        phone = invoice_db.customer_phone or "919876543210" # Default for hackathon
        
        success = whatsapp.send_template(
            invoice_id=invoice_id,
            recipient_id=phone,
            template_name="payment_reminder_v1",
            components=[]
        )
        
        if success:
            _log_audit(repo._session, invoice_id, "promise_ping_sent", "promise_to_pay_hold", "promise_to_pay_hold", {"action": "reminder_sent"})
            logger.info(f"Sent promise-to-pay follow-up ping for {invoice_id}")
        else:
            logger.error(f"Failed to send promise-to-pay follow-up ping for {invoice_id}")
        
        repo.commit()

@job('b2b_tasks', connection=redis_conn, timeout=600, retry=retry_policy)
def process_smart_collect_event(webhook_payload: dict):
    """
    Processes razorpay `virtual_account.credited` webhooks.
    """
    payload_data = webhook_payload.get("payload", {})
    va_data = payload_data.get("virtual_account", {}).get("entity", {})
    payment_data = payload_data.get("payment", {}).get("entity", {})
    
    va_id = va_data.get("id")
    customer_id = va_data.get("customer_id")
    amount_paid = Decimal(payment_data.get("amount", 0)) / Decimal("100")
    
    if not customer_id:
        logger.error("No customer_id found in Smart Collect webhook payload.")
        return
        
    with InvoiceRepository() as repo:
        invoice_id = None
        invoice = repo._session.query(InvoiceDB).filter(
            InvoiceDB.customer_id == customer_id,
            InvoiceDB.current_state != 'paid'
        ).order_by(InvoiceDB.due_date.asc()).first()
        
        if invoice:
            invoice_id = invoice.id
            
        if not invoice_id:
            logger.error(f"Could not resolve invoice for customer {customer_id} in Smart Collect event.")
            return
            
        from backend.services.smart_collect import SmartCollectService
        smart_collect = SmartCollectService()
        result = smart_collect.reconcile_offline_payment(invoice_id, float(amount_paid), va_id, repo=repo)
        logger.info(f"Smart Collect reconciliation result: {result}")

@job('b2b_tasks', connection=redis_conn, timeout=600, retry=retry_policy)
def process_mandate_failure(webhook_payload: dict):
    """
    F-003: Processes mandate/subscription failure webhooks.
    Uses the real RazorpayMCPClient to generate a new e-mandate registration link.
    """
    import asyncio
    from backend.services.razorpay_mcp_client import RazorpayMCPClient
    
    payload_data = webhook_payload.get("payload", {})
    subscription_data = payload_data.get("subscription", {}).get("entity", {})
    
    subscription_id = subscription_data.get("id", "unknown_sub")
    customer_id = subscription_data.get("customer_id", "")
    plan_id = subscription_data.get("plan_id", "")
    
    logger.info(f"Processing mandate failure for subscription {subscription_id}, customer {customer_id}")
    
    # Resolve the customer's phone from any active invoice
    phone = "919876543210"  # Default
    with InvoiceRepository() as repo:
        invoice = repo._session.query(InvoiceDB).filter(
            InvoiceDB.customer_id == customer_id
        ).first()
        if invoice:
            phone = invoice.customer_phone or phone
            invoice_id = invoice.id
        else:
            invoice_id = subscription_id  # Use subscription_id as fallback reference
    
    # Generate a new e-mandate registration link via real MCP
    mcp = RazorpayMCPClient()
    try:
        result = asyncio.run(mcp.create_registration_link(
            type="link",
            amount=0,
            currency="INR",
            description=f"Re-authorize mandate for subscription {subscription_id}",
            subscription_registration={
                "method": "emandate",
                "auth_type": "netbanking",
                "bank_account": {
                    "beneficiary_name": customer_id,
                    "account_type": "savings"
                }
            }
        ))
        link_url = result.get("short_url", str(result))
        
        from backend.services.whatsapp_adapter import WhatsAppService
        whatsapp = WhatsAppService()
        whatsapp.send_dynamic_reply(
            invoice_id, phone,
            f"Your recurring payment mandate has expired. Please re-authorize here: {link_url}"
        )
        
        # Log the retry attempt
        with InvoiceRepository() as repo:
            _log_audit(repo._session, invoice_id, "mandate_retry_link_sent", None, None,
                       {"subscription_id": subscription_id, "link": link_url})
            repo.commit()
        
        logger.info(f"Mandate retry link sent for subscription {subscription_id}: {link_url}")
    except Exception as e:
        logger.error(f"Failed to generate mandate registration link for {subscription_id}: {e}")
        # Escalate to Account Manager
        from backend.state_machine.callbacks import _send_slack_alert
        _send_slack_alert(
            f"⚠️ *MANDATE FAILURE ALERT* ⚠️\n"
            f"Subscription `{subscription_id}` mandate failed.\n"
            f"Customer: {customer_id}\n"
            f"MCP link generation failed: `{e}`\n"
            f"Action required: Manually send re-authorization link."
        )
    finally:
        asyncio.run(mcp.close())


@job('b2b_tasks', connection=redis_conn, timeout=600, retry=retry_policy)
def process_payment_captured(webhook_payload: dict):
    """
    F-001/F-002: Processes razorpay `payment.captured` webhooks.
    Auto-transitions invoices to `paid` state and creates an immutable audit record.
    """
    payload_data = webhook_payload.get("payload", {})
    payment_data = payload_data.get("payment", {}).get("entity", {})
    invoice_id = payment_data.get("invoice_id") or (payment_data.get("notes") or {}).get("invoice_id")
    amount = Decimal(payment_data.get("amount", 0)) / Decimal("100")
    payment_id = payment_data.get("id")
    customer_id = payment_data.get("customer_id")
    method = payment_data.get("method")

    with InvoiceRepository() as repo:
        invoice_db = None
        if invoice_id:
            invoice_db = repo.get_invoice_with_lock(invoice_id)
        elif customer_id:
            # Fallback: match earliest unpaid invoice for this customer
            invoice_db = repo._session.query(InvoiceDB).filter(
                InvoiceDB.customer_id == customer_id,
                InvoiceDB.current_state != 'paid'
            ).order_by(InvoiceDB.due_date.asc()).first()
            if invoice_db:
                invoice_id = invoice_db.id

        if not invoice_db:
            logger.warning(f"No matching invoice found for payment.captured (invoice_id={invoice_id}, customer_id={customer_id}).")
            return

        if invoice_db.current_state == 'paid':
            logger.info(f"Invoice {invoice_id} is already marked paid. Skipping idempotent payment.captured.")
            return

        old_state = invoice_db.current_state
        due_date_obj = invoice_db.due_date.date() if invoice_db.due_date else date.today()
        b2b_invoice = B2BInvoice(
            invoice_id=invoice_db.id,
            amount=invoice_db.amount,
            due_date=due_date_obj,
            current_state=old_state
        )

        try:
            create_invoice_machine(b2b_invoice)
            b2b_invoice.payment_received()
            invoice_db.current_state = 'paid'
            _log_audit(
                repo._session,
                invoice_id,
                "payment_captured",
                old_state,
                "paid",
                {
                    "payment_id": payment_id,
                    "amount": float(amount),
                    "method": method,
                    "event": "payment.captured"
                }
            )
            repo.commit()
            logger.info(f"Invoice {invoice_id} transitioned from {old_state} to paid via payment.captured.")
        except Exception as e:
            logger.error(f"Failed to transition invoice {invoice_id} to paid via payment.captured: {e}")

