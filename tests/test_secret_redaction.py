"""A failed Graph API call must never put a secret into a log line.

A real 400 from the Send API once wrote the production PAGE_ACCESS_TOKEN to the
systemd journal: this app passes secrets as URL query params, and
`httpx.HTTPStatusError`'s message embeds the request URL, so the outer
`logger.exception(...)` handlers in `app.main` rendered the token in cleartext.
"""
import logging
import traceback

import httpx
import pytest
import respx

from app import config, main, onboarding, security  # noqa: F401  (main pins httpx's log level on import)
from app.messenger import send_message

PAGE_TOKEN = "EAA-page-token-must-never-be-logged"
USER_TOKEN = "EAA-user-token-must-never-be-logged"
APP_SECRET = "app-secret-must-never-be-logged"


def _rendered_traceback(exc: BaseException) -> str:
    """What `logger.exception()` renders: the message plus the full chain.

    Chained exceptions matter here: without `raise ... from None`, the original
    unredacted exception is still printed under "During handling of the above
    exception", so asserting on `str(exc)` alone would miss the leak.
    """
    return "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))


# ---- redact_url ----

def test_redact_url_strips_access_token():
    redacted = security.redact_url(
        "https://graph.facebook.com/v25.0/P1/messages?access_token=SECRET"
    )
    assert "SECRET" not in redacted
    assert "access_token=REDACTED" in redacted


def test_redact_url_strips_client_secret():
    redacted = security.redact_url(
        "https://graph.facebook.com/v25.0/oauth/access_token?client_secret=SECRET"
    )
    assert "SECRET" not in redacted
    assert "client_secret=REDACTED" in redacted


def test_redact_url_keeps_non_sensitive_params_and_location():
    redacted = security.redact_url(
        "https://graph.facebook.com/v25.0/P1/subscribed_apps"
        "?subscribed_fields=messages&access_token=SECRET"
    )
    assert redacted.startswith("https://graph.facebook.com/v25.0/P1/subscribed_apps?")
    assert "subscribed_fields=messages" in redacted
    assert "SECRET" not in redacted


# ---- raise_redacted ----

def _failed_call(url: str) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", url)
    response = httpx.Response(400, request=request)
    return httpx.HTTPStatusError(
        f"Client error '400 Bad Request' for url '{url}'",
        request=request,
        response=response,
    )


def test_raise_redacted_reraises_without_the_secret():
    """Called from inside `except`, so `from None` is genuinely exercised."""
    original = _failed_call(
        f"{config.GRAPH}/PAGE_42/messages?access_token={PAGE_TOKEN}"
    )

    try:
        raise original
    except httpx.HTTPStatusError as exc:
        with pytest.raises(httpx.HTTPStatusError) as caught:
            security.raise_redacted(exc)

    assert PAGE_TOKEN not in _rendered_traceback(caught.value)
    assert "400 error calling" in str(caught.value)
    assert "access_token=REDACTED" in str(caught.value)


def test_raise_redacted_keeps_the_request_and_response_attached():
    original = _failed_call(f"{config.GRAPH}/PAGE_42/messages?access_token=X")

    with pytest.raises(httpx.HTTPStatusError) as caught:
        security.raise_redacted(original)

    assert caught.value.request is original.request
    assert caught.value.response is original.response


# ---- the four Graph API call sites ----

@respx.mock
async def test_send_message_failure_does_not_leak_page_token():
    respx.post(f"{config.GRAPH}/PAGE_42/messages").mock(
        return_value=httpx.Response(400, json={"error": {"message": "bad"}})
    )

    with pytest.raises(httpx.HTTPStatusError) as caught:
        await send_message("PAGE_42", "PSID_999", "hi", PAGE_TOKEN)

    assert PAGE_TOKEN not in _rendered_traceback(caught.value)


@respx.mock
async def test_exchange_code_failure_does_not_leak_app_secret(monkeypatch):
    monkeypatch.setattr(config, "APP_SECRET", APP_SECRET)
    respx.get(f"{config.GRAPH}/oauth/access_token").mock(
        return_value=httpx.Response(400, json={"error": {"message": "bad code"}})
    )

    with pytest.raises(httpx.HTTPStatusError) as caught:
        await onboarding.exchange_code("THE_CODE")

    assert APP_SECRET not in _rendered_traceback(caught.value)


@respx.mock
async def test_list_pages_failure_does_not_leak_user_token():
    respx.get(f"{config.GRAPH}/me/accounts").mock(
        return_value=httpx.Response(401, json={"error": {"message": "expired"}})
    )

    with pytest.raises(httpx.HTTPStatusError) as caught:
        await onboarding.list_pages(USER_TOKEN)

    assert USER_TOKEN not in _rendered_traceback(caught.value)


@respx.mock
async def test_subscribe_page_failure_does_not_leak_page_token():
    respx.post(f"{config.GRAPH}/P1/subscribed_apps").mock(
        return_value=httpx.Response(403, json={"error": {"message": "no perms"}})
    )

    with pytest.raises(httpx.HTTPStatusError) as caught:
        await onboarding.subscribe_page("P1", PAGE_TOKEN)

    assert PAGE_TOKEN not in _rendered_traceback(caught.value)


# ---- the production incident, reproduced end to end ----

@respx.mock
async def test_logger_exception_on_send_failure_writes_no_token(caplog):
    """Reproduces the exact handler in `app.main.incoming` that leaked."""
    respx.post(f"{config.GRAPH}/PAGE_42/messages").mock(
        return_value=httpx.Response(400, json={"error": {"message": "bad"}})
    )
    logger = logging.getLogger("messenger")

    with caplog.at_level(logging.ERROR, logger="messenger"):
        try:
            await send_message("PAGE_42", "PSID_999", "hi", PAGE_TOKEN)
        except Exception:
            logger.exception(
                "Failed to send reply from page %s to %s", "PAGE_42", "PSID_999"
            )

    assert "Failed to send reply" in caplog.text, "handler did not run"
    assert PAGE_TOKEN not in caplog.text


# ---- httpx's own request logging ----
#
# httpx logs "HTTP Request: <method> <url>" at INFO with the URL unredacted, so
# raising the app's log level would reopen this leak through a second path that
# never touches our exception handling. Both tests raise the root level, because
# that is the only condition under which the guard does anything: an unconfigured
# root already defaults to WARNING.

def test_httpx_logger_stays_at_warning_when_app_log_level_is_raised(caplog):
    caplog.set_level(logging.DEBUG)

    assert logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING


def test_httpx_request_logging_cannot_leak_a_token(caplog):
    caplog.set_level(logging.DEBUG)

    logging.getLogger("httpx").info(
        'HTTP Request: POST %s "HTTP/1.1 400 Bad Request"',
        f"{config.GRAPH}/PAGE_42/messages?access_token={PAGE_TOKEN}",
    )

    assert PAGE_TOKEN not in caplog.text


# ---- the exception type main.py's handlers depend on ----

@respx.mock
async def test_exchange_code_still_raises_httpstatuserror():
    """`app.main.fb_callback` catches `httpx.HTTPStatusError` specifically."""
    respx.get(f"{config.GRAPH}/oauth/access_token").mock(
        return_value=httpx.Response(400, json={"error": {"message": "bad code"}})
    )

    with pytest.raises(httpx.HTTPStatusError):
        await onboarding.exchange_code("THE_CODE")


@respx.mock
async def test_list_pages_still_raises_httpstatuserror():
    respx.get(f"{config.GRAPH}/me/accounts").mock(
        return_value=httpx.Response(401, json={"error": {"message": "expired"}})
    )

    with pytest.raises(httpx.HTTPStatusError):
        await onboarding.list_pages(USER_TOKEN)
