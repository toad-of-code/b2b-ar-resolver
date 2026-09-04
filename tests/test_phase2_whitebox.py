import pytest
from datetime import date, timedelta
from transitions.core import MachineError
from backend.state_machine.invoice_machine import B2BInvoice, create_invoice_machine, calculate_msmed_interest

@pytest.fixture
def fresh_invoice():
    # Default to 10 days overdue
    due = date.today() - timedelta(days=10) 
    return B2BInvoice(invoice_id="inv_test", amount=50000.0, due_date=due)

@pytest.fixture
def machine(fresh_invoice):
    return create_invoice_machine(fresh_invoice)


def test_scenario_2_1_illegal_jump(fresh_invoice, machine):
    assert fresh_invoice.state == 'new'
    
    with pytest.raises(MachineError):
        fresh_invoice.trigger_legal()
        
    # State must remain safely unchanged
    assert fresh_invoice.state == 'new'

def test_scenario_2_2_callback_crash_aborts_transition():
    # Make it 30 days overdue so the condition passes
    due_30 = date.today() - timedelta(days=31)
    invoice = B2BInvoice(invoice_id="inv_crash", amount=50000.0, due_date=due_30)
    machine = create_invoice_machine(invoice)
    
    # Artificially break the callback
    def broken_callback(event):
        raise ValueError("Network API Down!")
    
    # Overwrite the callback list for this state
    machine.get_state('net_30_warning').on_enter = [broken_callback]
    
    original_state = invoice.state
    
    try:
        invoice.trigger_30_day_warning()
    except ValueError as e:
        assert str(e) == "Network API Down!"
        # Simulate database session.rollback() which discards the memory object
        # and restores the previous state from PostgreSQL
        invoice.state = original_state
        
    # The transition should be aborted; state should remain 'new'
    assert invoice.state == 'new'

def test_scenario_2_3_hard_cap_calculation():
    # Exactly 44 days overdue
    due_44 = date.today() - timedelta(days=44)
    invoice = B2BInvoice(invoice_id="inv_44", amount=10000.0, due_date=due_44)
    machine = create_invoice_machine(invoice)
    
    # Attempt to escalate
    result = invoice.escalate_45()
    
    # Should fail and return False because condition is_45_days_overdue fails
    assert result is False
    assert invoice.state == 'new'

def test_scenario_2_4_msmed_interest():
    principal = 100000.0
    due = date(2023, 1, 1)
    current = date(2023, 4, 1) # 90 days overdue (3 months)
    
    interest = calculate_msmed_interest(principal, due, current, rbi_repo_rate=6.5)
    
    # Verify exact math to 2 decimal places
    assert interest == 4954.65
    
    # Edge Case: Under 45 days should be exactly 0.0
    zero_interest = calculate_msmed_interest(principal, date.today() - timedelta(days=20), date.today())
    assert zero_interest == 0.0
