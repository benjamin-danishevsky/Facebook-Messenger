import json

import httpx
import pytest
import respx

from app import config
from app.messenger import send_message


@pytest.mark.asyncio
@respx.mock
async def test_send_message_posts_to_page_endpoint_with_its_token():
    route = respx.post(f"{config.GRAPH}/PAGE_42/messages").mock(
        return_value=httpx.Response(200, json={"message_id": "mid.123"})
    )

    await send_message("PAGE_42", "PSID_999", "hello there", "PAGE_42_TOKEN")

    assert route.called
    request = route.calls.last.request
    assert request.url.params["access_token"] == "PAGE_42_TOKEN"
    body = json.loads(request.content)
    assert body == {
        "recipient": {"id": "PSID_999"},
        "message": {"text": "hello there"},
    }


@pytest.mark.asyncio
@respx.mock
async def test_send_message_raises_on_graph_error():
    respx.post(f"{config.GRAPH}/PAGE_42/messages").mock(
        return_value=httpx.Response(400, json={"error": {"message": "bad"}})
    )

    with pytest.raises(httpx.HTTPStatusError):
        await send_message("PAGE_42", "PSID_999", "hi", "PAGE_42_TOKEN")
