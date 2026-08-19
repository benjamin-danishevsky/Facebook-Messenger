"""The intake assistant: a hybrid conversation orchestrator.

Code owns the source-of-truth answers and logging; DeepSeek owns the natural
wording and side-question handling. Each turn the model returns a JSON object
`{"captured": {...}, "reply": "..."}`; we merge captured answers into state and
send the reply.
"""
import json
import logging
from typing import Dict, Tuple

from app import config, deepseek, leads
from app.convo_store import ConversationStore
from app.knowledge import load_knowledge

logger = logging.getLogger("messenger")

store = ConversationStore(config.CONVERSATIONS_FILE)

# EU AI Act / health context: disclose automation on first contact.
DISCLOSURE = "🤖 Just so you know, you're chatting with an automated assistant. "

QUESTIONS = [
    {"key": "health_concern", "text": "Is there any concern for your health?"},
    {
        "key": "family_history",
        "text": (
            "Have any in your family had a history of cancer or stroke or "
            "other major debilitating conditions?"
        ),
    },
    {
        "key": "consultant_call",
        "text": "Can our consultant call you to talk about this?",
    },
]
QUESTION_KEYS = [q["key"] for q in QUESTIONS]
MAX_HISTORY = 12  # keep the prompt bounded


def _new_state() -> dict:
    return {
        "answers": {key: None for key in QUESTION_KEYS},
        "history": [],
        "greeted": False,
        "done": False,
    }


def _build_system_prompt(answers: Dict[str, str], kb: str) -> str:
    lines = []
    for q in QUESTIONS:
        value = answers.get(q["key"])
        status = f'ANSWERED: "{value}"' if value else "STILL NEEDED"
        lines.append(f'- ({q["key"]}) {q["text"]} [{status}]')
    checklist = "\n".join(lines)
    return f"""You are a friendly intake assistant for a business, chatting with a customer on Messenger.

Collect answers to this checklist, one question at a time, in order:
{checklist}

Rules:
- Ask only the next STILL NEEDED question. Never re-ask an ANSWERED one.
- If the customer asks a side-question, answer briefly using ONLY the reference
  information below. If it is not covered there, say you don't know and offer to
  have a consultant follow up. Then continue with the next needed question.
- Keep replies short and warm, suitable for a chat message.
- When every item is answered, thank them and say a consultant will follow up.
  Do not ask anything further.

Reference information:
\"\"\"
{kb or "(none provided)"}
\"\"\"

Respond with ONLY a JSON object of this shape:
{{"captured": {{"<question_key>": "<the customer's answer>"}}, "reply": "<your message>"}}
Put in "captured" only keys the customer answered in their latest message (it may be empty)."""


def _parse(raw: str) -> Tuple[Dict[str, str], str]:
    """Return (captured, reply). Falls back to (empty, raw) on bad JSON."""
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return {}, raw
    captured = data.get("captured")
    reply = data.get("reply")
    if not isinstance(captured, dict):
        captured = {}
    if not reply:
        return {}, raw
    return captured, reply


async def handle_turn(page_id: str, psid: str, user_text: str) -> str:
    key = f"{page_id}:{psid}"
    state = store.get(key) or _new_state()
    answers = state["answers"]
    history = state.get("history", [])

    history.append({"role": "user", "content": user_text})

    messages = [
        {"role": "system", "content": _build_system_prompt(answers, load_knowledge())}
    ] + history[-MAX_HISTORY:]

    try:
        raw = await deepseek.chat(messages, json_mode=True)
    except Exception:
        logger.exception("DeepSeek call failed")
        raw = json.dumps(
            {
                "captured": {},
                "reply": "Sorry, I'm having trouble right now — please try again in a moment.",
            }
        )

    captured, reply = _parse(raw)

    # Merge: only fill still-empty, known keys with a non-empty value.
    for k, value in captured.items():
        if k in answers and not answers[k] and value:
            answers[k] = str(value)

    if not state.get("greeted"):
        reply = DISCLOSURE + reply
        state["greeted"] = True

    history.append({"role": "assistant", "content": reply})
    state["history"] = history[-MAX_HISTORY:]
    state["answers"] = answers

    if all(answers[k] for k in QUESTION_KEYS) and not state.get("done"):
        leads.append_lead({"page_id": page_id, "psid": psid, "answers": answers})
        state["done"] = True

    store.set(key, state)
    return reply
