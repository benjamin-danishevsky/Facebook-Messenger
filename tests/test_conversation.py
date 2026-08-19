import json

import pytest

from app import conversation, deepseek
from app.conversation import DISCLOSURE, QUESTION_KEYS


def _fake_chat(return_value):
    async def _fake(messages, json_mode=True, temperature=0.3):
        return return_value

    return _fake


def _seed(page_id, psid, answers, greeted=True, done=False):
    state = {
        "answers": {k: answers.get(k) for k in QUESTION_KEYS},
        "history": [],
        "greeted": greeted,
        "done": done,
    }
    conversation.store.set(f"{page_id}:{psid}", state)


async def test_first_turn_prepends_disclosure_and_asks_first_question(monkeypatch):
    monkeypatch.setattr(
        deepseek,
        "chat",
        _fake_chat(json.dumps(
            {"captured": {}, "reply": "Is there any concern for your health?"}
        )),
    )

    reply = await conversation.handle_turn("P", "U", "hi")

    assert reply.startswith(DISCLOSURE)
    assert "health" in reply.lower()
    state = conversation.store.get("P:U")
    assert state["greeted"] is True


async def test_captures_answer_and_persists(monkeypatch):
    _seed("P", "U", {})  # greeted, nothing answered yet
    monkeypatch.setattr(
        deepseek,
        "chat",
        _fake_chat(json.dumps(
            {
                "captured": {"health_concern": "migraines"},
                "reply": "Sorry to hear that. Any family history?",
            }
        )),
    )

    await conversation.handle_turn("P", "U", "I get migraines")

    state = conversation.store.get("P:U")
    assert state["answers"]["health_concern"] == "migraines"
    assert state["done"] is False


async def test_all_answers_logs_lead_and_marks_done(monkeypatch, tmp_path):
    _seed("P", "U", {"health_concern": "migraines", "family_history": "father stroke"})
    monkeypatch.setattr(
        deepseek,
        "chat",
        _fake_chat(json.dumps(
            {
                "captured": {"consultant_call": "yes please"},
                "reply": "Great, a consultant will follow up. Thank you!",
            }
        )),
    )

    await conversation.handle_turn("P", "U", "yes you can call me")

    state = conversation.store.get("P:U")
    assert state["done"] is True

    from app import config

    lines = open(config.LEADS_FILE).read().strip().splitlines()
    assert len(lines) == 1
    record = json.loads(lines[0])
    assert record["page_id"] == "P"
    assert record["psid"] == "U"
    assert record["answers"] == {
        "health_concern": "migraines",
        "family_history": "father stroke",
        "consultant_call": "yes please",
    }


async def test_bad_json_falls_back_to_raw_text_without_capturing(monkeypatch):
    monkeypatch.setattr(deepseek, "chat", _fake_chat("totally not json"))

    reply = await conversation.handle_turn("P", "U2", "hi")

    assert "totally not json" in reply
    state = conversation.store.get("P:U2")
    assert all(state["answers"][k] is None for k in QUESTION_KEYS)


async def test_side_question_does_not_capture_an_answer(monkeypatch):
    _seed("P", "U", {})
    monkeypatch.setattr(
        deepseek,
        "chat",
        _fake_chat(json.dumps(
            {
                "captured": {},
                "reply": "We're open 9-5. Anyway, is there any concern for your health?",
            }
        )),
    )

    await conversation.handle_turn("P", "U", "what are your hours?")

    state = conversation.store.get("P:U")
    assert all(state["answers"][k] is None for k in QUESTION_KEYS)


async def test_deepseek_failure_returns_graceful_message(monkeypatch):
    async def _boom(messages, json_mode=True, temperature=0.3):
        raise RuntimeError("network down")

    monkeypatch.setattr(deepseek, "chat", _boom)

    reply = await conversation.handle_turn("P", "U3", "hi")
    assert reply  # non-empty, no exception bubbled up
