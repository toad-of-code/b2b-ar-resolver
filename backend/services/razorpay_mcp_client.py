"""
Razorpay MCP Client Adapter

Connects to Razorpay's Remote MCP Server (https://mcp.razorpay.com/mcp)
as an MCP Client. This allows our state machine to execute Razorpay API
operations through the official MCP integration layer instead of raw REST SDKs.

Architecture Reference: mcp_integration_deep_dive.md Section 4.1
- "Use the MCP Server as our official integration point."
"""
import asyncio
import base64
import logging
import uuid
from typing import Optional

from backend.core.config import settings

logger = logging.getLogger(__name__)

RAZORPAY_MCP_URL = "https://mcp.razorpay.com/mcp"


def _build_auth_header() -> str:
    """Builds the Base64-encoded Basic Auth header for Razorpay MCP."""
    from backend.core.config import settings
    credentials = f"{settings.RAZORPAY_KEY_ID}:{settings.RAZORPAY_KEY_SECRET}"
    encoded = base64.b64encode(credentials.encode()).decode()
    return f"Basic {encoded}"


class RazorpayMCPClient:
    """
    Adapter Pattern wrapper around Razorpay's Remote MCP Server.
    
    Provides deterministic Python methods that internally call Razorpay's
    MCP tools (create_payment_link, fetch_payment, etc.).
    
    The state machine calls these methods; this adapter translates them
    into MCP JSON-RPC tool calls via the SSE transport.
    """

    def __init__(self, mcp_url: str = RAZORPAY_MCP_URL, auth_header: str = None):
        self.mcp_url = mcp_url
        self.auth_header = auth_header or _build_auth_header()
        self._session = None
        self._transport_ctx = None

    async def _get_session(self):
        """Lazily initializes an MCP client session via SSE transport."""
        if self._session is not None:
            try:
                # Health check: if the session is closed, an exception might be thrown, 
                # but we just assume it's alive. Proper ping could be added here.
                return self._session
            except Exception:
                await self.close()

        try:
            from mcp import ClientSession
            from mcp.client.sse import sse_client

            headers = {"Authorization": self.auth_header}
            self._transport_ctx = sse_client(self.mcp_url, headers=headers)
            read_stream, write_stream = await self._transport_ctx.__aenter__()
            
            self._session = ClientSession(read_stream, write_stream)
            await self._session.__aenter__()
            await asyncio.wait_for(self._session.initialize(), timeout=10.0)
            logger.info("Successfully connected to Razorpay MCP Server.")
            return self._session
        except ImportError:
            logger.warning("MCP SDK not installed. Install with: pip install mcp")
            raise
        except Exception as e:
            logger.error(f"Failed to connect to Razorpay MCP Server: {e}")
            raise

    async def call_tool(self, tool_name: str, arguments: dict) -> dict:
        """
        Generic method to call any Razorpay MCP tool by name.
        Returns inert simulated payloads when external services are mocked.
        """
        if settings.should_mock_external and self._session is None:
            suffix = uuid.uuid4().hex[:8]
            logger.info(f"[SIMULATED MCP] Tool '{tool_name}' called with args={arguments}")
            if tool_name == "fetch_settlement_recon_details":
                return {
                    "simulated": True,
                    "verified": True,
                    "status": "settled",
                    "utr": f"MOCKUTR{suffix.upper()}",
                    "invoice_id": arguments.get("invoice_id"),
                }
            if tool_name == "create_registration_link":
                return {
                    "simulated": True,
                    "id": f"inv_mock_reg_{suffix}",
                    "short_url": f"https://mock.razorpay.local/mandate/{suffix}",
                    "status": "issued",
                }
            return {
                "simulated": True,
                "tool": tool_name,
                "id": f"mcp_mock_{suffix}",
                "short_url": f"https://mock.razorpay.local/{tool_name}/{suffix}",
                "status": "simulated",
            }

        session = await self._get_session()
        try:
            result = await session.call_tool(tool_name, arguments=arguments)
            logger.info(f"MCP tool '{tool_name}' executed successfully.")
            return result
        except Exception as e:
            logger.error(f"MCP tool '{tool_name}' failed: {e}")
            raise

    # --- Payment Link Tools (Recovery & Outreach) ---

    async def create_payment_link(self, amount: int, currency: str = "INR",
                                   description: str = "", customer: dict = None,
                                   notify_sms: bool = True, notify_email: bool = True) -> dict:
        """Creates a standard Razorpay payment link via MCP."""
        arguments = {
            "amount": amount,
            "currency": currency,
            "description": description,
            "notify": {"sms": notify_sms, "email": notify_email}
        }
        if customer:
            arguments["customer"] = customer
        return await self.call_tool("create_payment_link", arguments)

    async def create_payment_link_upi(self, amount: int, currency: str = "INR",
                                       description: str = "", customer: dict = None) -> dict:
        """Creates a UPI deep-link payment link via MCP."""
        arguments = {
            "amount": amount,
            "currency": currency,
            "description": description
        }
        if customer:
            arguments["customer"] = customer
        return await self.call_tool("create_payment_link_upi", arguments)

    async def send_payment_link(self, payment_link_id: str) -> dict:
        """Triggers Razorpay's native notification dispatch for a payment link."""
        return await self.call_tool("send_payment_link", {"payment_link_id": payment_link_id})

    # --- Payment Tools (Reconciliation & Status) ---

    async def fetch_payment(self, payment_id: str) -> dict:
        """Fetches detailed payment information including failure reason."""
        return await self.call_tool("fetch_payment", {"payment_id": payment_id})

    async def fetch_all_payments(self, count: int = 10, skip: int = 0) -> dict:
        """Fetches all payments with pagination."""
        return await self.call_tool("fetch_all_payments", {"count": count, "skip": skip})

    # --- Recurring & Mandate Tools (Pre-Dunning) ---

    async def create_registration_link(self, **kwargs) -> dict:
        """Generates a new UPI AutoPay or Card E-Mandate registration link."""
        return await self.call_tool("create_registration_link", kwargs)

    async def fetch_tokens(self, customer_id: str) -> dict:
        """Inspects active mandates for the Pre-Dunning Engine."""
        return await self.call_tool("fetch_tokens", {"customer_id": customer_id})

    async def revoke_token(self, customer_id: str, token_id: str) -> dict:
        """Cancels an e-mandate upon explicit customer request."""
        return await self.call_tool("revoke_token", {
            "customer_id": customer_id,
            "token_id": token_id
        })

    # --- Settlement Tools (Ledger Reconciliation) ---

    async def fetch_settlement_recon_details(self, **kwargs) -> dict:
        """Queries bank settlement reconciliation logs for ALREADY_PAID validation."""
        return await self.call_tool("fetch_settlement_recon_details", kwargs)

    # --- Refund Tools ---

    async def create_refund(self, payment_id: str, amount: int, **kwargs) -> dict:
        """Triggers an instant or standard refund."""
        arguments = {"payment_id": payment_id, "amount": amount}
        arguments.update(kwargs)
        return await self.call_tool("create_refund", arguments)

    # --- Cleanup ---

    async def close(self):
        """Closes the MCP session and transport."""
        if getattr(self, '_session', None):
            try:
                await self._session.__aexit__(None, None, None)
            except Exception:
                pass
            self._session = None
            
        if getattr(self, '_transport_ctx', None):
            try:
                await self._transport_ctx.__aexit__(None, None, None)
            except Exception:
                pass
            self._transport_ctx = None

        logger.info("Razorpay MCP Client session closed.")
