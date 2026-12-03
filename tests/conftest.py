"""Tests never touch the real Smartsheet or NetSuite: .env holds live credentials, so any test that forgets DEMO
mode (or a fake table) would otherwise read and WRITE the live sheets."""
import pytest


@pytest.fixture(autouse=True)
def no_live_network(monkeypatch):
    import requests

    def refuse(self, method, url, *a, **k):
        if "testserver" in str(url):
            raise AssertionError("TestClient does not use requests")
        raise AssertionError(f"test tried a real network call: {method} {url}")
    monkeypatch.setattr(requests.sessions.Session, "request", refuse)
