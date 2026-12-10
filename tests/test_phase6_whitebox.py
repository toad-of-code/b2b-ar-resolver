import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch, MagicMock

from backend.core.config import settings
from backend.services.whatsapp_adapter import WhatsAppService


@pytest.fixture(autouse=True)
def _isolate_whatsapp_unit_mocks(monkeypatch):
    """Disable external mock-mode short-circuiting so unittest.mock WhatsApp patches execute."""
    monkeypatch.setattr(settings, "MOCK_EXTERNAL_SERVICES", False)
    monkeypatch.setattr(settings, "PUBLIC_DEMO_MODE", False)

def test_send_template_success_whitebox():
    """Test that send_template successfully forwards correct data to the Meta API."""
    with patch('backend.services.whatsapp_adapter.WhatsApp.send_template') as mock_send:
        # Mock successful response
        mock_send.return_value = {"messages": [{"id": "wamid.FAKE_ID"}]}
        
        service = WhatsAppService()
        result = service.send_template(
            invoice_id="inv_123",
            recipient_id="919876543210",
            template_name="test_template",
            components=[{"type": "text", "text": "hello"}]
        )
        
        assert result is True
        mock_send.assert_called_once_with(
            template="test_template",
            recipient_id="919876543210",
            components=[{"type": "text", "text": "hello"}]
        )

def test_dynamic_reply_success_whitebox():
    """Test sending dynamic text when the last reply was exactly 10 hours ago."""
    with patch('backend.services.whatsapp_adapter.WhatsApp.send_message') as mock_send:
        mock_send.return_value = {"messages": [{"id": "wamid.XYZ"}]}
        
        # Last reply was 10 hours ago
        recent_reply_time = datetime.now(timezone.utc) - timedelta(hours=10)
        
        service = WhatsAppService()
        result = service.send_dynamic_reply(
            invoice_id="inv_777",
            recipient_id="919999999999",
            text="Yes, we can accept a partial payment of 50%.",
            last_reply_timestamp=recent_reply_time
        )
        
        assert result is True
        mock_send.assert_called_once_with(
            message="Yes, we can accept a partial payment of 50%.",
            recipient_id="919999999999"
        )
