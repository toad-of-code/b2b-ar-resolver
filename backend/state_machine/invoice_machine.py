from transitions import Machine, MachineError
from typing import List, Optional
from datetime import datetime, date

from backend.state_machine.callbacks import (
    on_enter_net_30_warning,
    on_enter_net_45_escalation,
    on_enter_promise_to_pay_hold,
    on_enter_legal_dispute
)

class B2BInvoice(object):
    """
    Python object representing a B2B Invoice, wrapped by transitions.Machine.
    It manages the state in-memory before it gets persisted.
    """
    def __init__(self, invoice_id: str, amount: float, due_date: date, current_state: str = 'new'):
        self.invoice_id = invoice_id
        self.amount = amount
        self.due_date = due_date
        self.state = current_state

    def is_30_days_overdue(self, event) -> bool:
        return (date.today() - self.due_date).days >= 30

    def is_45_days_overdue(self, event) -> bool:
        return (date.today() - self.due_date).days >= 45

def create_invoice_machine(invoice: B2BInvoice) -> Machine:
    """
    Creates and returns a strict state machine for B2BInvoice compliance.
    """
    states = [
        'new',
        'net_30_warning',
        'net_45_escalation',
        'promise_to_pay_hold',
        'legal_dispute',
        'paid'
    ]

    machine = Machine(
        model=invoice,
        states=states,
        initial=invoice.state,
        send_event=True  # Allows passing event data to callbacks
    )

    # Attach callbacks to states
    machine.on_enter_net_30_warning(on_enter_net_30_warning)
    machine.on_enter_net_45_escalation(on_enter_net_45_escalation)
    machine.on_enter_promise_to_pay_hold(on_enter_promise_to_pay_hold)
    machine.on_enter_legal_dispute(on_enter_legal_dispute)

    # Define strict trigger functions
    machine.add_transition(
        trigger='trigger_30_day_warning',
        source='new',
        dest='net_30_warning',
        conditions=['is_30_days_overdue']
    )
    
    machine.add_transition(
        trigger='escalate_45',
        source=['new', 'net_30_warning'],
        dest='net_45_escalation',
        conditions=['is_45_days_overdue']
    )

    machine.add_transition(
        trigger='receive_promise',
        source='*',
        dest='promise_to_pay_hold'
    )

    machine.add_transition(
        trigger='trigger_legal',
        source='net_45_escalation',
        dest='legal_dispute'
    )
    
    machine.add_transition(
        trigger='dispute_raised',
        source='*',
        dest='legal_dispute'
    )

    machine.add_transition(
        trigger='payment_received',
        source='*',
        dest='paid'
    )

    return machine

from backend.core.config import settings

def calculate_msmed_interest(principal_amount: float, due_date: date, current_date: date, rbi_repo_rate: float = None) -> float:
    """
    Calculates MSMED compound interest.
    Interest = Principal * (3 * RBI Bank Rate) compounded monthly.
    """
    if rbi_repo_rate is None:
        rbi_repo_rate = settings.RBI_REPO_RATE
        
    days_overdue = (current_date - due_date).days
    
    if days_overdue <= 45:
        return 0.0
    
    # MSMED Act Section 16: Once the 45-day grace period is breached,
    # compound interest accrues for the full overdue period.
    annual_rate = 3 * (rbi_repo_rate / 100.0)
    monthly_rate = annual_rate / 12.0
    
    months_overdue = days_overdue / 30.0
    
    # Compound interest formula: A = P(1 + r)^n
    amount_with_interest = principal_amount * ((1 + monthly_rate) ** months_overdue)
    interest_only = amount_with_interest - principal_amount
    
    return round(interest_only, 2)
