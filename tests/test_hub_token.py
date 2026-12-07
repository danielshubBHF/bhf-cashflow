"""The NetSuite hub reaches the normal pages with the HUB_PAGES_TOKEN bearer (not the CEO token); without it, the login still applies."""
from bhf import auth


class Req:
    def __init__(self, authz=None):
        self.session = {}
        self.headers = {"authorization": authz} if authz else {}
        self.url = type("U", (), {"path": "/"})()


def test_token_passes_login(monkeypatch):
    monkeypatch.setenv("HUB_PAGES_TOKEN", "t0k")
    monkeypatch.setenv("DASHBOARD_PASSWORD", "pw")
    assert auth.require(Req("Bearer t0k")) is None


def test_wrong_or_missing_token_still_needs_login(monkeypatch):
    monkeypatch.setenv("HUB_PAGES_TOKEN", "t0k")
    monkeypatch.setenv("DASHBOARD_PASSWORD", "pw")
    assert auth.require(Req("Bearer nope")) is not None
    assert auth.require(Req()) is not None


def test_no_token_configured_never_accepts(monkeypatch):
    monkeypatch.delenv("HUB_PAGES_TOKEN", raising=False)
    monkeypatch.setenv("DASHBOARD_PASSWORD", "pw")
    assert auth.require(Req("Bearer ")) is not None
    assert auth.require(Req("Bearer anything")) is not None


def test_ceo_token_does_not_count(monkeypatch):
    monkeypatch.setenv("CEO_API_TOKEN", "ceo")
    monkeypatch.setenv("HUB_PAGES_TOKEN", "hub")
    monkeypatch.setenv("DASHBOARD_PASSWORD", "pw")
    assert auth.require(Req("Bearer ceo")) is not None
    assert auth.require(Req("Bearer hub")) is None
