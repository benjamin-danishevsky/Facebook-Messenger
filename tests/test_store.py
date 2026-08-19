from app.store import TokenStore


def test_set_and_get_token(tmp_path):
    store = TokenStore(tmp_path / "pages.json")
    store.set_token("PAGE_1", "token-abc")
    assert store.get_token("PAGE_1") == "token-abc"


def test_unknown_page_returns_none(tmp_path):
    store = TokenStore(tmp_path / "pages.json")
    assert store.get_token("NOPE") is None


def test_persists_across_reload(tmp_path):
    path = tmp_path / "pages.json"
    TokenStore(path).set_token("PAGE_1", "token-abc")
    # A brand new instance reading the same file sees the token.
    assert TokenStore(path).get_token("PAGE_1") == "token-abc"


def test_set_token_overwrites(tmp_path):
    store = TokenStore(tmp_path / "pages.json")
    store.set_token("PAGE_1", "old")
    store.set_token("PAGE_1", "new")
    assert store.get_token("PAGE_1") == "new"


def test_all_page_ids(tmp_path):
    store = TokenStore(tmp_path / "pages.json")
    store.set_token("PAGE_1", "a")
    store.set_token("PAGE_2", "b")
    assert sorted(store.all_page_ids()) == ["PAGE_1", "PAGE_2"]
