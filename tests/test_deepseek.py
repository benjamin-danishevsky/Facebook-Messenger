import json

import httpx
import pytest
import respx

from app import config
from app.deepseek import chat


@respx.mock
async def test_chat_posts_payload_and_returns_content():
    route = respx.post(config.DEEPSEEK_API_URL).mock(
        return_value=httpx.Response(
            200, json={"choices": [{"message": {"content": "hello world"}}]}
        )
    )
    out = await chat([{"role": "user", "content": "hi"}])
    assert out == "hello world"

    req = route.calls.last.request
    body = json.loads(req.content)
    assert body["model"] == config.DEEPSEEK_MODEL
    assert body["messages"] == [{"role": "user", "content": "hi"}]
    assert body["response_format"] == {"type": "json_object"}
    assert req.headers["authorization"] == f"Bearer {config.DEEPSEEK_API_KEY}"


@respx.mock
async def test_chat_without_json_mode_omits_response_format():
    route = respx.post(config.DEEPSEEK_API_URL).mock(
        return_value=httpx.Response(
            200, json={"choices": [{"message": {"content": "x"}}]}
        )
    )
    await chat([{"role": "user", "content": "hi"}], json_mode=False)
    body = json.loads(route.calls.last.request.content)
    assert "response_format" not in body


@respx.mock
async def test_chat_raises_on_api_error():
    respx.post(config.DEEPSEEK_API_URL).mock(
        return_value=httpx.Response(500, json={"error": "boom"})
    )
    with pytest.raises(httpx.HTTPStatusError):
        await chat([{"role": "user", "content": "hi"}])
