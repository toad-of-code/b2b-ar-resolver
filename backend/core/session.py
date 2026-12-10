import hashlib
from typing import Optional
from fastapi import Request


def extract_demo_session_token(request: Optional[Request]) -> Optional[str]:
    """Extracts the caller's demo session token from header or cookie."""
    if request is None:
        return None
    raw = request.headers.get("X-Demo-Session") or request.cookies.get("demo_session")
    if not raw:
        return None
    cleaned = raw.strip()
    return cleaned if cleaned else None


def derive_session_tag(token: Optional[str]) -> Optional[str]:
    """
    Derives a fixed-length, SQL-wildcard-free 16-char hex tag from a session token.
    Prevents prefix-overlap and SQL LIKE wildcard ('_' / '%') injection across sessions.
    """
    if not token:
        return None
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:16]


def get_session_tag(request: Optional[Request]) -> Optional[str]:
    return derive_session_tag(extract_demo_session_token(request))


def get_session_invoice_prefix(request: Optional[Request]) -> Optional[str]:
    tag = get_session_tag(request)
    return f"inv_demo_{tag}_" if tag else None
