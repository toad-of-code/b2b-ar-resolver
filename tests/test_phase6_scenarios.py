import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch, MagicMock

from backend.core.config import settings
from backend.services.whatsapp_adapter import WhatsAppService
from backend.services.fallback_adapter import FallbackAdapter


@pytest.fixture(autouse=True)
def _isolate_whatsapp_unit_mocks(monkeypatch):
    """Disable external mock-mode short-circuiting so unittest.mock WhatsApp patches execute."""
    monkeypatch.setattr(settings, "MOCK_EXTERNAL_SERVICES", False)
    monkeypatch.setattr(settings, "PUBLIC_DEMO_MODE", False)

def test_scenario_6_1_24_hour_rule_enforcement():
    """
    Scenario 6.1: The 24-Hour Rule Enforcement (Meta Compliance)
    Test: Attempt to send a free-form LLM message to a client whose last reply is 25 hours ago.
    Expected: The system blocks the free-form message and falls back to a pre-approved DLT Template.
    """
    with patch('backend.services.whatsapp_adapter.WhatsApp.send_template') as mock_template, \
         patch('backend.services.whatsapp_adapter.WhatsApp.send_message') as mock_message:
         
        mock_template.return_value = {"messages": [{"id": "wamid.TMPL"}]}
        old_reply_time = datetime.now(timezone.utc) - timedelta(hours=25)
        
        service = WhatsAppService()
        result = service.send_dynamic_reply(
            invoice_id="inv_888",
            recipient_id="919999999999",
            text="Are you still there?",
            last_reply_timestamp=old_reply_time
        )
        
        # The dynamic message should NEVER be called
        mock_message.assert_not_called()
        
        # The template should have been called instead
        assert result is True
        mock_template.assert_called_once_with(
            template="session_timeout_reengagement",
            recipient_id="919999999999",
            components=[]
        )

def test_scenario_6_2_dlt_template_variable_mismatch():
    """
    Scenario 6.2: DLT Template Variable Mismatch Prevention
    Test: Pass 3 variables to a WhatsApp template function that only expects 2 (or simulate strict validation).
    Expected: Our internal adapter catches the mismatch before pinging Meta.
    """
    service = WhatsAppService()
    
    # We pass 3 variables to a template that expects 2 ("strict_template_2_vars")
    invalid_components = [
        {
            "type": "body",
            "parameters": [
                {"type": "text", "text": "var1"},
                {"type": "text", "text": "var2"},
                {"type": "text", "text": "var3"}  # 3rd variable, should cause mismatch
            ]
        }
    ]
    
    # We expect our adapter to throw a ValueError before pinging Meta
    with pytest.raises(ValueError) as excinfo:
        service.send_template(
            invoice_id="inv_999",
            recipient_id="910000000000",
            template_name="strict_template_2_vars",
            components=invalid_components
        )
        
    assert "expects 2 parameters, got 3" in str(excinfo.value)

def test_scenario_6_3_multi_channel_fallback_cascade():
    """
    Scenario 6.3: Multi-Channel Fallback Cascade
    Test: Mock WhatsApp to return User Not Registered.
    Expected: The system catches the error and instantly cascades to AWS SES (Email).
    """
    with patch('backend.services.whatsapp_adapter.WhatsApp.send_template') as mock_send, \
         patch.object(FallbackAdapter, 'send_email') as mock_fallback:
         
        # Simulate Meta returning User Not Found
        mock_send.side_effect = Exception("User Not Registered")
        
        service = WhatsAppService()
        result = service.send_template(
            invoice_id="inv_404",
            recipient_id="910000000000",
            template_name="payment_reminder_v1",
            components=[
                {
                    "type": "button",
                    "sub_type": "url",
                    "index": "0",
                    "parameters": [{"type": "text", "text": "dummy_var"}]
                }
            ]
        )
        
        assert result is False
        mock_fallback.assert_called_once()
        args, kwargs = mock_fallback.call_args
        assert kwargs["invoice_id"] == "inv_404"
