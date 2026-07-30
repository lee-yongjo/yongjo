import time

from app import auth


def test_token_roundtrip():
    token = auth.issue_token()
    assert auth.valid(token)


def test_rejects_tampered_and_expired():
    assert not auth.valid(None)
    assert not auth.valid("garbage")
    assert not auth.valid("9999999999.deadbeef")
    assert not auth.valid(auth._sign(int(time.time()) - 10))


def test_check_password(monkeypatch):
    monkeypatch.setattr(auth, "PASSWORD", "secret")
    assert auth.check_password("secret")
    assert not auth.check_password("wrong")
