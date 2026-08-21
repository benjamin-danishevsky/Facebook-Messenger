"""Verify that an incoming webhook request genuinely came from Meta.

Meta signs each POST body with your App Secret and sends the result in the
`X-Hub-Signature-256` header as `sha256=<hex digest>`. We recompute the HMAC
over the raw request body and compare in constant time.
"""
import hashlib
import hmac
import secrets
from typing import NoReturn, Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

_SENSITIVE_PARAMS = {"access_token", "client_secret"}


def redact_url(url: str) -> str:
    """Strip access tokens / client secrets from a URL before it's logged."""
    parts = urlsplit(url)
    query = [
        (k, v if k not in _SENSITIVE_PARAMS else "REDACTED")
        for k, v in parse_qsl(parts.query)
    ]
    return urlunsplit(parts._replace(query=urlencode(query)))


def raise_redacted(exc: httpx.HTTPStatusError) -> NoReturn:
    """Re-raise a Graph API failure with the secrets stripped out of its message.

    `httpx.HTTPStatusError` renders the request URL in its message, and this app
    passes tokens as URL query params, so letting the original reach
    `logger.exception` writes the secret to the log in cleartext.

    Two details are load-bearing. The replacement must stay an
    `httpx.HTTPStatusError`, because `main.fb_callback` catches that type
    specifically. And `from None` must suppress the context, or the original —
    token and all — is still rendered under "During handling of the above
    exception" in every traceback.
    """
    raise httpx.HTTPStatusError(
        f"{exc.response.status_code} error calling "
        f"{redact_url(str(exc.request.url))}",
        request=exc.request,
        response=exc.response,
    ) from None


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
