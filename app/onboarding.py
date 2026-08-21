"""Facebook Login for Business onboarding helpers.

Pure functions the routes call: build the login URL, exchange the OAuth code
for a token, list the Pages a partner granted, and subscribe each Page to our
webhook. Kept separate from the HTTP routes so they can be tested in isolation.
"""
from typing import List, Tuple
from urllib.parse import urlencode

import httpx

from app import config, security

SUBSCRIBED_FIELDS = "messages,messaging_postbacks"


def build_login_url(state: str) -> str:
    """The Facebook OAuth dialog URL the partner's browser is sent to."""
    params = {
        "client_id": config.APP_ID,
        "config_id": config.CONFIG_ID,
        "redirect_uri": config.REDIRECT_URI,
        "response_type": "code",
        "state": state,
    }
    return (
        f"https://www.facebook.com/{config.GRAPH_VERSION}/dialog/oauth?"
        + urlencode(params)
    )


async def exchange_code(code: str) -> str:
    """Turn the short-lived callback `code` into a usable access token."""
    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"{config.GRAPH}/oauth/access_token",
            params={
                "client_id": config.APP_ID,
                "client_secret": config.APP_SECRET,
                "redirect_uri": config.REDIRECT_URI,
                "code": code,
            },
        )
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            security.raise_redacted(exc)
        return response.json()["access_token"]


async def list_pages(user_token: str) -> List[Tuple[str, str]]:
    """Return (page_id, page_token) for each Page the partner granted."""
    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"{config.GRAPH}/me/accounts", params={"access_token": user_token}
        )
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            security.raise_redacted(exc)
        return [
            (page["id"], page["access_token"])
            for page in response.json().get("data", [])
        ]


async def subscribe_page(page_id: str, page_token: str) -> dict:
    """Route this Page's future message events to our webhook."""
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{config.GRAPH}/{page_id}/subscribed_apps",
            params={
                "subscribed_fields": SUBSCRIBED_FIELDS,
                "access_token": page_token,
            },
        )
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            security.raise_redacted(exc)
        return response.json()
