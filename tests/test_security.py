import hashlib
import hmac

from app.security import verify_signature

APP_SECRET = "test-app-secret"


def _sign(raw: bytes, secret: str = APP_SECRET) -> str:
    digest = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def test_accepts_valid_signature():
    raw = b'{"object":"page","entry":[]}'
    assert verify_signature(raw, _sign(raw), APP_SECRET) is True


def test_rejects_tampered_body():
    raw = b'{"object":"page","entry":[]}'
    header = _sign(raw)
    tampered = b'{"object":"page","entry":[{"evil":true}]}'
    assert verify_signature(tampered, header, APP_SECRET) is False


def test_rejects_signature_from_wrong_secret():
    raw = b'{"object":"page"}'
    header = _sign(raw, secret="attacker-secret")
    assert verify_signature(raw, header, APP_SECRET) is False


def test_rejects_missing_header():
    assert verify_signature(b"{}", None, APP_SECRET) is False


def test_rejects_malformed_header():
    assert verify_signature(b"{}", "not-a-real-signature", APP_SECRET) is False
