"""/api/pmo-summary: bearer-token JSON, one row per live project, for the Projects Overview tab in the NetSuite hub."""
import os, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from bhf import web

TOKEN = "test-ceo-token"
ROW = {"code", "name", "pm", "status", "contract", "invoiced_pct", "gross_margin_pct", "net_margin_pct",
       "cash_position", "needs_attention", "unfiled", "url"}


def _env(**kw):
    for k in ("CEO_API_TOKEN", "DASHBOARD_PASSWORD", "DEMO"):
        os.environ.pop(k, None)
    os.environ.update(kw)


def _get(headers=None):
    return TestClient(web.app).get("/api/pmo-summary", headers=headers or {})


def test_needs_token():
    _env(DEMO="1", CEO_API_TOKEN=TOKEN)
    try:
        assert _get().status_code == 401
        assert _get({"Authorization": "Bearer nope"}).status_code == 401
    finally:
        _env()
    _env(DEMO="1")
    try:
        assert _get({"Authorization": f"Bearer {TOKEN}"}).status_code == 401    # no token set = always refused
    finally:
        _env()


def test_rows_match_live_projects():
    _env(DEMO="1", CEO_API_TOKEN=TOKEN)
    try:
        r = _get({"Authorization": f"Bearer {TOKEN}"})
        assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
        j = r.json()
        req = type("R", (), {"session": {}})()
        views = web.ctx(req, active="overview")["pf"]["views"]
        assert [p["code"] for p in j["projects"]] == [v["code"] for v in views] and views
        for p, v in zip(j["projects"], views):
            assert set(p) == ROW
            assert p["needs_attention"] == len(v["flags"])
            assert p["cash_position"] == round(v["cash_position"], 2)
            assert p["url"].endswith(f"/p/{v['code']}")
    finally:
        _env()
