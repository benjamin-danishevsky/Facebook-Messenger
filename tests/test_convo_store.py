from app.convo_store import ConversationStore


def test_set_and_get(tmp_path):
    store = ConversationStore(tmp_path / "c.json")
    state = {"answers": {"q1": "a"}, "done": False}
    store.set("PAGE:PSID", state)
    assert store.get("PAGE:PSID") == state


def test_unknown_returns_none(tmp_path):
    assert ConversationStore(tmp_path / "c.json").get("missing") is None


def test_persists_across_reload(tmp_path):
    path = tmp_path / "c.json"
    ConversationStore(path).set("k", {"answers": {}, "done": True})
    assert ConversationStore(path).get("k") == {"answers": {}, "done": True}
