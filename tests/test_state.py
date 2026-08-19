from app.security import make_state, verify_state

SECRET = "test-app-secret"


def test_valid_state_roundtrips():
    state = make_state(SECRET)
    assert verify_state(state, SECRET) is True


def test_two_states_are_distinct():
    # Each call carries a fresh random nonce.
    assert make_state(SECRET) != make_state(SECRET)


def test_rejects_tampered_nonce():
    state = make_state(SECRET)
    nonce, sig = state.rsplit(".", 1)
    assert verify_state(f"{nonce}x.{sig}", SECRET) is False


def test_rejects_wrong_secret():
    state = make_state(SECRET)
    assert verify_state(state, "attacker-secret") is False


def test_rejects_missing_or_malformed():
    assert verify_state(None, SECRET) is False
    assert verify_state("", SECRET) is False
    assert verify_state("no-dot-here", SECRET) is False
