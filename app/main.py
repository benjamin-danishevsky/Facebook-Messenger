"""FastAPI webhook + partner onboarding for the Messenger bot (multi-tenant).

Routes:
  GET  /webhook   - one-time verification handshake.
  POST /webhook   - incoming customer messages, routed per Page via the store.
"""
import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Query, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse

from app import config, conversation, onboarding
from app.messenger import send_message
from app.security import make_state, verify_signature, verify_state
from app.store import TokenStore

logger = logging.getLogger("messenger")

# httpx logs "HTTP Request: <method> <url>" at INFO, and this app passes tokens
# as URL query params. Pin the level so raising the app's own log level can't
# leak them through httpx's logger, which our exception handling never touches.
logging.getLogger("httpx").setLevel(logging.WARNING)

store = TokenStore(config.PAGES_FILE)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Seed the pass-one test Page so it keeps working without re-onboarding.
    if (
        config.PAGE_ID
        and config.PAGE_ACCESS_TOKEN
        and not store.get_token(config.PAGE_ID)
    ):
        store.set_token(config.PAGE_ID, config.PAGE_ACCESS_TOKEN)
    yield


app = FastAPI(lifespan=lifespan)


@app.get("/health")
def health():
    """Plain, unauthenticated liveness check for the deploy pipeline."""
    return {"status": "ok"}


@app.get("/webhook")
def verify(
    mode: str = Query(alias="hub.mode"),
    token: str = Query(alias="hub.verify_token"),
    challenge: str = Query(alias="hub.challenge"),
):
    """Echo the challenge back as plain text if the verify token matches."""
    if mode == "subscribe" and token == config.VERIFY_TOKEN:
        return Response(content=challenge, media_type="text/plain")
    return Response(content="verification failed", status_code=403)


@app.get("/fb/login")
def fb_login():
    """Send the partner to Facebook's OAuth dialog with a fresh signed state."""
    state = make_state(config.APP_SECRET)
    return RedirectResponse(onboarding.build_login_url(state))


@app.get("/fb/callback")
async def fb_callback(request: Request):
    """Receive Facebook's redirect, connect and subscribe the granted Pages."""
    state = request.query_params.get("state")
    if not verify_state(state, config.APP_SECRET):
        return Response(content="invalid state", status_code=403)

    code = request.query_params.get("code")
    if not code:
        return Response(content="missing code", status_code=400)

    try:
        user_token = await onboarding.exchange_code(code)
        pages = await onboarding.list_pages(user_token)
    except httpx.HTTPStatusError:
        logger.exception("OAuth code exchange failed")
        return Response(content="oauth exchange failed", status_code=400)

    connected = []
    for page_id, page_token in pages:
        store.set_token(page_id, page_token)
        try:
            await onboarding.subscribe_page(page_id, page_token)
        except Exception:
            logger.exception("Failed to subscribe page %s", page_id)
        connected.append(page_id)

    if not connected:
        return HTMLResponse(
            "<h3>No Pages connected.</h3><p>Make sure a Page <b>admin</b> "
            "(able to perform the MESSAGING and MODERATE tasks) completes the "
            "connection, and that a Page was selected.</p>"
        )

    return {"connected_pages": connected}


@app.post("/webhook")
async def incoming(request: Request):
    raw = await request.body()
    signature = request.headers.get("X-Hub-Signature-256")
    if not verify_signature(raw, signature, config.APP_SECRET):
        return Response(content="invalid signature", status_code=403)

    data = await request.json()
    for entry in data.get("entry", []):
        page_id = entry.get("id")
        token = store.get_token(page_id)
        if not token:
            continue  # a Page we don't know about; skip
        for event in entry.get("messaging", []):
            message = event.get("message", {})
            text = message.get("text")
            if not text:
                continue  # skip stickers, attachments, postbacks, etc.
            sender_psid = event["sender"]["id"]
            reply_text = await conversation.handle_turn(page_id, sender_psid, text)
            try:
                await send_message(page_id, sender_psid, reply_text, token)
            except Exception:
                logger.exception(
                    "Failed to send reply from page %s to %s",
                    page_id,
                    sender_psid,
                )

    return Response(content="ok", status_code=200)
