"""Thin async client for the DeepSeek chat API (OpenAI-compatible)."""
from typing import List

import httpx

from app import config


async def chat(messages: List[dict], json_mode: bool = True, temperature: float = 0.3) -> str:
    """Send a chat completion request and return the assistant's text content.

    When json_mode is True we ask the model to return a JSON object, which the
    conversation layer parses into {captured, reply}.
    """
    payload = {
        "model": config.DEEPSEEK_MODEL,
        "messages": messages,
        "temperature": temperature,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    headers = {
        "Authorization": f"Bearer {config.DEEPSEEK_API_KEY}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            config.DEEPSEEK_API_URL, headers=headers, json=payload
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]
