"""
B2B Revenue Recovery Agent - MCP Server

Exposes our Zero-Hallucination State Machine as MCP Tools so enterprise
merchants can plug our compliance-validated recovery agent directly into
their AI workspaces (Claude Enterprise, Cursor, etc.).

Architecture Reference: mcp_integration_deep_dive.md Section 4.2
- "We package our Zero-Hallucination State Machine as a custom MCP Tool."
- "Claude routes this intent through the MCP server to our RegTech State Machine,
   ensuring the compliance wrapper is respected even when triggered by a human
   operator in an AI workspace."

Architecture Reference: architecture.md Section 2.7
- "Instead of forcing Enterprise clients to log into our bespoke React dashboard,
   we wrap our Agent's capabilities as an MCP Server."
"""
import logging
from datetime import date, datetime, timedelta
from typing import Optional

from mcp.server.mcpserver import MCPServer

logger = logging.getLogger(__name__)

# Initialize the MCP Server
mcp_server = MCPServer(
    name="B2B Revenue Recovery Agent",
    instructions=(
        "This MCP server exposes a compliance-validated B2B Accounts Receivable "
        "recovery agent. All financial actions are governed by a deterministic "
        "state machine enforcing RBI/TRAI/MSMED regulations. The LLM cannot "
        "directly execute financial operations — it can only trigger validated "
        "state transitions through these tools."
    )
)

# Lazy imports to avoid triggering settings validation at module import time.
# This allows tests to patch SessionLocal before any DB connection is established.
def _get_dependencies():
    from backend.core.database import SessionLocal
    from backend.models.invoice import InvoiceDB
    from backend.models.audit import AuditLogDB
    from backend.state_machine.invoice_machine import B2BInvoice, create_invoice_machine
    from backend.services.billing_engine import BillingEngineService
    return SessionLocal, InvoiceDB, AuditLogDB, B2BInvoice, create_invoice_machine, BillingEngineService


@mcp_server.tool()
def fetch_invoice_status(invoice_id: str) -> dict:
    """
    Fetches the current status and details of a B2B invoice from the database.
    Returns the invoice state, amount, customer, and overdue information.
    """
    SessionLocal, InvoiceDB, _, _, _, _ = _get_dependencies()
    session = SessionLocal()
    try:
        invoice = session.query(InvoiceDB).filter(InvoiceDB.id == invoice_id).first()
        if not invoice:
            return {"error": f"Invoice {invoice_id} not found."}

        days_overdue = 0
        if invoice.due_date:
            due = invoice.due_date.date() if isinstance(invoice.due_date, datetime) else invoice.due_date
            days_overdue = max(0, (date.today() - due).days)

        return {
            "invoice_id": invoice.id,
            "amount": float(invoice.amount),
            "current_state": invoice.current_state,
            "customer_id": invoice.customer_id,
            "due_date": str(invoice.due_date) if invoice.due_date else None,
            "days_overdue": days_overdue,
            "created_at": str(invoice.created_at) if invoice.created_at else None,
        }
    finally:
        session.close()


@mcp_server.tool()
def fetch_invoice_audit_trail(invoice_id: str) -> dict:
    """
    Fetches the complete, immutable audit trail for a B2B invoice.
    Returns a chronological list of every state transition and action taken.
    """
    SessionLocal, InvoiceDB, AuditLogDB, _, _, _ = _get_dependencies()
    session = SessionLocal()
    try:
        invoice = session.query(InvoiceDB).filter(InvoiceDB.id == invoice_id).first()
        if not invoice:
            return {"error": f"Invoice {invoice_id} not found."}

        logs = session.query(AuditLogDB).filter(
            AuditLogDB.invoice_id == invoice_id
        ).order_by(AuditLogDB.created_at.asc()).all()

        trail = []
        for log in logs:
            trail.append({
                "action": log.action,
                "from_state": log.from_state,
                "to_state": log.to_state,
                "metadata": log.metadata_payload,
                "timestamp": str(log.created_at) if log.created_at else None,
            })

        return {
            "invoice_id": invoice_id,
            "current_state": invoice.current_state,
            "audit_trail": trail,
            "total_events": len(trail),
        }
    finally:
        session.close()


@mcp_server.tool()
def escalate_invoice(invoice_id: str, trigger: str) -> dict:
    """
    Triggers a compliance-validated state transition on a B2B invoice.
    
    The trigger must be one of the following legal transition names:
    - trigger_30_day_warning: Moves a 'new' invoice to 'net_30_warning' (requires 30+ days overdue)
    - escalate_45: Moves to 'net_45_escalation' (requires 45+ days overdue)
    - receive_promise: Records a promise-to-pay, pausing the dunning sequence
    - trigger_legal: Escalates to legal dispute (only from 'net_45_escalation')
    - dispute_raised: Immediately freezes the invoice due to a raised dispute
    
    The state machine will REJECT any illegal transitions (e.g., jumping from
    'new' directly to 'legal_dispute' via trigger_legal) and return an error.
    This is the Zero-Hallucination compliance guarantee.
    """
    from transitions import MachineError
    SessionLocal, InvoiceDB, AuditLogDB, B2BInvoice, create_invoice_machine, _ = _get_dependencies()

    session = SessionLocal()
    try:
        # OPT-007: Use with_for_update() to acquire row lock and prevent lost updates
        invoice_db = session.query(InvoiceDB).filter(InvoiceDB.id == invoice_id).with_for_update().first()
        if not invoice_db:
            return {"error": f"Invoice {invoice_id} not found."}

        due = invoice_db.due_date.date() if isinstance(invoice_db.due_date, datetime) else invoice_db.due_date
        b2b_invoice = B2BInvoice(
            invoice_id=invoice_db.id,
            amount=float(invoice_db.amount),
            due_date=due,
            current_state=invoice_db.current_state
        )

        machine = create_invoice_machine(b2b_invoice)
        previous_state = b2b_invoice.state

        # Attempt the transition
        try:
            trigger_func = getattr(b2b_invoice, trigger, None)
            if trigger_func is None:
                return {"error": f"Unknown trigger: '{trigger}'. Legal triggers are: trigger_30_day_warning, escalate_45, receive_promise, trigger_legal, dispute_raised."}
            
            trigger_func()
        except MachineError as e:
            return {
                "error": "TRANSITION_BLOCKED",
                "message": str(e),
                "detail": f"The compliance state machine rejected the transition '{trigger}' from state '{previous_state}'. This is an intentional safety mechanism.",
                "current_state": previous_state,
            }

        new_state = b2b_invoice.state

        # Persist state change
        invoice_db.current_state = new_state

        audit_log = AuditLogDB(
            invoice_id=invoice_id,
            action=f"mcp_escalate:{trigger}",
            from_state=previous_state,
            to_state=new_state,
            metadata_payload={"source": "mcp_server", "trigger": trigger}
        )
        session.add(audit_log)
        session.commit()

        return {
            "invoice_id": invoice_id,
            "previous_state": previous_state,
            "new_state": new_state,
            "trigger": trigger,
            "success": True,
        }
    except Exception as e:
        session.rollback()
        logger.error(f"MCP escalate_invoice failed: {e}")
        return {"error": str(e)}
    finally:
        session.close()


@mcp_server.tool()
def calculate_penal_interest(invoice_id: str) -> dict:
    """
    Calculates the MSMED Act penal interest and generates a Key Facts Statement
    (KFS) for a delinquent B2B invoice. Returns the principal, days overdue,
    accrued interest, and total amount due.
    """
    SessionLocal, InvoiceDB, _, _, _, BillingEngineService = _get_dependencies()
    session = SessionLocal()
    try:
        invoice_db = session.query(InvoiceDB).filter(InvoiceDB.id == invoice_id).first()
        if not invoice_db:
            return {"error": f"Invoice {invoice_id} not found."}

        if not invoice_db.due_date:
            return {"error": f"Invoice {invoice_id} has no due_date set."}

        due = invoice_db.due_date.date() if isinstance(invoice_db.due_date, datetime) else invoice_db.due_date
        days_overdue = max(0, (date.today() - due).days)

        billing = BillingEngineService()
        kfs = billing.generate_kfs_payload(
            invoice_id=invoice_id,
            principal=float(invoice_db.amount),
            days_overdue=days_overdue
        )
        return kfs
    finally:
        session.close()


@mcp_server.tool()
def list_overdue_invoices(min_days_overdue: int = 1, limit: int = 100, offset: int = 0) -> dict:
    """
    Lists invoices that are currently overdue by at least min_days_overdue days.
    Useful for Account Managers to get a quick overview of the AR aging bucket.
    Supports pagination via limit (default 100) and offset (default 0).
    """
    SessionLocal, InvoiceDB, _, _, _, _ = _get_dependencies()
    session = SessionLocal()
    try:
        today = date.today()
        cutoff_date = today - timedelta(days=min_days_overdue)

        # OPT-009: Paginated query to bound memory usage per MCP tool call.
        query = session.query(InvoiceDB).filter(
            InvoiceDB.due_date.isnot(None),
            InvoiceDB.due_date <= cutoff_date
        ).order_by(InvoiceDB.due_date.asc())

        total_count = query.count()
        invoices = query.limit(limit).offset(offset).all()

        overdue = []
        for inv in invoices:
            due = inv.due_date.date() if isinstance(inv.due_date, datetime) else inv.due_date
            days = (today - due).days
            overdue.append({
                "invoice_id": inv.id,
                "amount": float(inv.amount),
                "current_state": inv.current_state,
                "customer_id": inv.customer_id,
                "days_overdue": days,
            })

        return {
            "total_overdue": total_count,
            "returned": len(overdue),
            "limit": limit,
            "offset": offset,
            "min_days_filter": min_days_overdue,
            "invoices": overdue,
        }
    finally:
        session.close()



# Entry point for running the MCP server standalone
if __name__ == "__main__":
    mcp_server.run()
