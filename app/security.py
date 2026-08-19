"""Verify that an incoming webhook request genuinely came from Meta.

Meta signs each POST body with your App Secret and sends the result in the
`X-Hub-Signature-256` header as `sha256=<hex digest>`. We recompute the HMAC
over the raw request body and compare in constant time.
"""
import hashlib
import hmac
import secrets
from typing import Optional


def verify_signature(raw_body: bytes, header: Optional[str], app_secret: str) -> bool:
    if not header or not header.startswith("sha256="):
        return False
    sent_digest = header.split("=", 1)[1]
    expected_digest = hmac.new(
        app_secret.encode(), raw_body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(sent_digest, expected_digest)


def _sign_nonce(nonce: str, app_secret: str) -> str:
    return hmac.new(app_secret.encode(), nonce.encode(), hashlib.sha256).hexdigest()


def make_state(app_secret: str) -> str:
    """Create a stateless anti-CSRF token: `<random nonce>.<HMAC signature>`.

    Because it is signed with the App Secret, we can verify it on the OAuth
    callback without storing anything server-side.
    """
    nonce = secrets.token_urlsafe(16)
    return f"{nonce}.{_sign_nonce(nonce, app_secret)}"


def verify_state(state: Optional[str], app_secret: str) -> bool:
    if not state or "." not in state:
        return False
    nonce, sig = state.rsplit(".", 1)
    return hmac.compare_digest(sig, _sign_nonce(nonce, app_secret))
