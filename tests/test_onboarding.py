from urllib.parse import parse_qs, urlparse

import httpx
import respx

from app import config
from app import onboarding


def test_build_login_url_has_required_params():
    url = onboarding.build_login_url("STATE123")
    parsed = urlparse(url)
    assert parsed.netloc == "www.facebook.com"
    assert f"/{config.GRAPH_VERSION}/dialog/oauth" in parsed.path
    q = parse_qs(parsed.query)
    assert q["client_id"] == [config.APP_ID]
    assert q["config_id"] == [config.CONFIG_ID]
    assert q["redirect_uri"] == [config.REDIRECT_URI]
    assert q["response_type"] == ["code"]
    assert q["state"] == ["STATE123"]


@respx.mock
async def test_exchange_code_returns_access_token():
    route = respx.get(f"{config.GRAPH}/oauth/access_token").mock(
        return_value=httpx.Response(200, json={"access_token": "USER_TOKEN"})
    )
    token = await onboarding.exchange_code("THE_CODE")
    assert token == "USER_TOKEN"
    sent = route.calls.last.request.url.params
    assert sent["client_id"] == config.APP_ID
    assert sent["client_secret"] == config.APP_SECRET
    assert sent["redirect_uri"] == config.REDIRECT_URI
    assert sent["code"] == "THE_CODE"


@respx.mock
async def test_list_pages_parses_id_and_token_pairs():
    respx.get(f"{config.GRAPH}/me/accounts").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {"id": "P1", "access_token": "T1", "name": "One"},
                    {"id": "P2", "access_token": "T2", "name": "Two"},
                ]
            },
        )
    )
    pages = await onboarding.list_pages("USER_TOKEN")
    assert pages == [("P1", "T1"), ("P2", "T2")]


@respx.mock
async def test_list_pages_empty_when_no_data():
    respx.get(f"{config.GRAPH}/me/accounts").mock(
        return_value=httpx.Response(200, json={"data": []})
    )
    assert await onboarding.list_pages("USER_TOKEN") == []


@respx.mock
async def test_subscribe_page_posts_message_fields():
    route = respx.post(f"{config.GRAPH}/P1/subscribed_apps").mock(
        return_value=httpx.Response(200, json={"success": True})
    )
    await onboarding.subscribe_page("P1", "T1")
    params = route.calls.last.request.url.params
    assert params["subscribed_fields"] == "messages,messaging_postbacks"
    assert params["access_token"] == "T1"
