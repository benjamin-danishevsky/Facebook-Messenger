"""Send messages back to a customer through the Meta Send API."""
import httpx

from app import config, security


async def send_message(page_id: str, psid: str, text: str, token: str) -> None:
    """Send a text message from a specific Page to a customer (PSID).

    Multi-tenant: each Page is answered on its own /{page_id}/messages endpoint
    with that Page's own access token.
    """
    url = f"{config.GRAPH}/{page_id}/messages"
    params = {"access_token": token}
    payload = {"recipient": {"id": psid}, "message": {"text": text}}
    async with httpx.AsyncClient() as client:
        response = await client.post(url, params=params, json=payload)
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            security.raise_redacted(exc)
