import hashlib
import hmac
import json

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app import config, conversation
from app.main import app, store

client = TestClient(app)


@pytest.fixture(autouse=True)
def stub_conversation(monkeypatch):
    """Replace the LLM turn with a fixed reply so webhook tests cover routing."""
    async def _fixed_reply(page_id, psid, user_text):
        return "You said: " + user_text

    monkeypatch.setattr(conversation, "handle_turn", _fixed_reply)

PAGE_ID = "1175610815642516"
PAGE_TOKEN = "PAGE_TOKEN_XYZ"


def _sign(raw: bytes) -> str:
    digest = hmac.new(config.APP_SECRET.encode(), raw, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def _post(body: dict, signed: bool = True):
    raw = json.dumps(body).encode()
    headers = {"Content-Type": "application/json"}
    if signed:
        headers["X-Hub-Signature-256"] = _sign(raw)
    return client.post("/webhook", content=raw, headers=headers)


def _event(page_id: str, text=None, attachment=False) -> dict:
    if attachment:
        message = {"attachments": [{"type": "image"}]}
    else:
        message = {"text": text}
    return {
        "object": "page",
        "entry": [
            {
                "id": page_id,
                "messaging": [{"sender": {"id": "PSID_ABC"}, "message": message}],
            }
        ],
    }


# ---- GET verification handshake ----

def test_get_verify_returns_challenge_on_correct_token():
    resp = client.get(
        "/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": config.VERIFY_TOKEN,
            "hub.challenge": "1158201444",
        },
    )
    assert resp.status_code == 200
    assert resp.text == "1158201444"
    assert resp.headers["content-type"].startswith("text/plain")


def test_get_verify_rejects_wrong_token():
    resp = client.get(
        "/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "wrong-token",
            "hub.challenge": "1158201444",
        },
    )
    assert resp.status_code == 403


# ---- POST incoming messages (multi-tenant) ----

@respx.mock
def test_known_page_gets_echo_reply_with_its_own_token():
    store.set_token(PAGE_ID, PAGE_TOKEN)
    route = respx.post(f"{config.GRAPH}/{PAGE_ID}/messages").mock(
        return_value=httpx.Response(200, json={"message_id": "mid.1"})
    )

    resp = _post(_event(PAGE_ID, text="hi bot"))

    assert resp.status_code == 200
    assert route.called
    request = route.calls.last.request
    assert request.url.params["access_token"] == PAGE_TOKEN
    sent = json.loads(request.content)
    assert sent == {
        "recipient": {"id": "PSID_ABC"},
        "message": {"text": "You said: hi bot"},
    }


@respx.mock
def test_unknown_page_is_skipped():
    # store is empty (autouse clean_store) -> page not connected
    route = respx.post(f"{config.GRAPH}/UNKNOWN_PAGE/messages")

    resp = _post(_event("UNKNOWN_PAGE", text="hello"))

    assert resp.status_code == 200
    assert not route.called


@respx.mock
def test_invalid_signature_is_rejected_and_sends_nothing():
    store.set_token(PAGE_ID, PAGE_TOKEN)
    route = respx.post(f"{config.GRAPH}/{PAGE_ID}/messages")

    raw = json.dumps(_event(PAGE_ID, text="hi")).encode()
    resp = client.post(
        "/webhook",
        content=raw,
        headers={
            "Content-Type": "application/json",
            "X-Hub-Signature-256": "sha256=deadbeef",
        },
    )

    assert resp.status_code == 403
    assert not route.called


@respx.mock
def test_non_text_event_is_ignored():
    store.set_token(PAGE_ID, PAGE_TOKEN)
    route = respx.post(f"{config.GRAPH}/{PAGE_ID}/messages")

    resp = _post(_event(PAGE_ID, attachment=True))

    assert resp.status_code == 200
    assert not route.called
