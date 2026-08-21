from urllib.parse import parse_qs, urlparse

import httpx
import respx
from fastapi.testclient import TestClient

from app import config
from app.main import app, store
from app.security import make_state

client = TestClient(app)


# ---- GET /fb/login ----

def test_login_redirects_to_facebook_with_signed_state():
    resp = client.get("/fb/login", follow_redirects=False)
    assert resp.status_code in (302, 307)
    location = resp.headers["location"]
    parsed = urlparse(location)
    assert parsed.netloc == "www.facebook.com"
    q = parse_qs(parsed.query)
    assert q["client_id"] == [config.APP_ID]
    assert q["config_id"] == [config.CONFIG_ID]
    # a signed state token (nonce.signature) is present
    assert "." in q["state"][0]


# ---- GET /fb/callback ----

def test_callback_rejects_forged_state():
    resp = client.get(
        "/fb/callback", params={"code": "X", "state": "forged.bad"}
    )
    assert resp.status_code == 403


@respx.mock
def test_callback_stores_and_subscribes_granted_pages():
    respx.get(f"{config.GRAPH}/oauth/access_token").mock(
        return_value=httpx.Response(200, json={"access_token": "USER_TOKEN"})
    )
    respx.get(f"{config.GRAPH}/me/accounts").mock(
        return_value=httpx.Response(
            200,
            json={"data": [{"id": "NEWPAGE", "access_token": "NEWTOKEN"}]},
        )
    )
    sub = respx.post(f"{config.GRAPH}/NEWPAGE/subscribed_apps").mock(
        return_value=httpx.Response(200, json={"success": True})
    )

    state = make_state(config.APP_SECRET)
    resp = client.get("/fb/callback", params={"code": "THE_CODE", "state": state})

    assert resp.status_code == 200
    assert "NEWPAGE" in resp.json()["connected_pages"]
    assert store.get_token("NEWPAGE") == "NEWTOKEN"
    assert sub.called


@respx.mock
def test_callback_reports_bad_request_when_token_exchange_fails():
    respx.get(f"{config.GRAPH}/oauth/access_token").mock(
        return_value=httpx.Response(400, json={"error": {"message": "bad code"}})
    )

    state = make_state(config.APP_SECRET)
    resp = client.get("/fb/callback", params={"code": "BAD_CODE", "state": state})

    assert resp.status_code == 400
    assert resp.text == "oauth exchange failed"


def test_callback_missing_code_is_bad_request():
    state = make_state(config.APP_SECRET)
    resp = client.get("/fb/callback", params={"state": state})
    assert resp.status_code == 400


@respx.mock
def test_callback_with_no_granted_pages_explains_admin_requirement():
    respx.get(f"{config.GRAPH}/oauth/access_token").mock(
        return_value=httpx.Response(200, json={"access_token": "USER_TOKEN"})
    )
    respx.get(f"{config.GRAPH}/me/accounts").mock(
        return_value=httpx.Response(200, json={"data": []})
    )

    state = make_state(config.APP_SECRET)
    resp = client.get("/fb/callback", params={"code": "THE_CODE", "state": state})

    assert resp.status_code == 200
    assert "admin" in resp.text.lower()
