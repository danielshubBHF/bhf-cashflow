"""Dec 26 changes: close an enquiry Won/Lost/Dead, BHF labour entry, FY predicted total, one-page layout."""
import os, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import pytest
from fastapi.testclient import TestClient
from bhf import model, pipeline as pp, web
from bhf.store import Store
from tests.fixture_26001 import BUDGET, PROJECTS, FORECASTS, TXNS, SCHEDULE

TODAY = "2026-10-07"


@pytest.fixture(autouse=True)
def demo_mode(monkeypatch):
    monkeypatch.setenv("DEMO", "1")                  # other tests change the environment: set it for each of these
    monkeypatch.delenv("DASHBOARD_PASSWORD", raising=False)


def enq(i, **kw):
    return {"_id": i, "Customer - Opportunity": f"ENQ {i}", "BHF Division": "Systems", "EstImated Value $AUD": "$1,000,000", **kw}


def demo_store():
    s = Store()
    s._enq = [enq(1), enq(2)]
    s._pipe = []
    return s


# ---- close an enquiry
def test_close_won_removes_it_from_the_pipeline_and_writes_both_outcome_columns():
    s = demo_store()
    assert s.close_enquiry(1, "Won") is None
    row = s._enq[0]
    assert row["Won/Lost/Dead"] == "Won" and row["Proposal Outcome (Won/Lost/Dead)"] == "Won"
    enquiries, pipe = s.pipeline()
    v = pp.view(enquiries, pipe, TODAY, "FY27")
    assert [r["id"] for r in v["rows"]] == [2]


def test_close_lost_dead_and_bad_input():
    s = demo_store()
    assert s.close_enquiry(2, "Dead") is None and s._enq[1]["Won/Lost/Dead"] == "Dead"
    assert "Won, Lost or Dead" in s.close_enquiry(1, "Maybe")
    assert "changed in Smartsheet" in s.close_enquiry(99, "Won")
    assert "Won/Lost/Dead" not in s._enq[0]


def test_close_writes_to_the_enquiries_sheet_only(monkeypatch):
    s = demo_store()
    monkeypatch.setenv("DEMO", "0")
    sent = []

    class T:
        def update(self, changes):
            sent.extend(changes)
    s._enq_table = T()
    monkeypatch.setattr(Store, "pipeline", lambda self: (self._enq, self._pipe))
    assert s.close_enquiry(1, "Lost") is None
    assert sent == [(1, {"Won/Lost/Dead": "Lost", "Proposal Outcome (Won/Lost/Dead)": "Lost"})]


def test_close_route_redirects_back_to_the_pipeline():
    web.store._enq, web.store._pipe = [enq(7)], []
    c = TestClient(web.app)
    r = c.post("/pipeline/7/close", data={"outcome": "Won"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith("tab=pipeline#pipeline") and "err=" not in r.headers["location"]
    assert web.store._enq[0]["Won/Lost/Dead"] == "Won"
    r = c.post("/pipeline/7/close", data={"outcome": "Nope"}, follow_redirects=False)
    assert "err=" in r.headers["location"]


# ---- BHF labour
def project(code="BHF26001"):
    return next(p for p in web.store.load()[0] if p["Project"] == code)


def test_labour_starts_as_the_costing_figure_then_can_be_changed_and_reset():
    s = Store()
    p = next(x for x in s.load()[0])
    code, start = p["Project"], p.get("Internal Labour")
    assert s.save_labour(code, 123456.0) is None
    assert p["Internal Labour"] == 123456.0 and p["Internal Labour (costing)"] == start
    assert s.save_labour(code, 99000.0) is None
    assert p["Internal Labour (costing)"] == start                       # the costing figure is kept, not overwritten
    assert s.save_labour(code, None) is None
    assert p["Internal Labour"] == start
    assert s.save_labour("NOPE", 1.0) == "Unknown project."


def test_labour_flows_into_net_margin_and_is_marked_edited():
    s = Store()
    projects, forecasts, txns, sched = s.load()
    p = projects[0]
    base = model.project_view(p, forecasts, txns, sched)
    s.save_labour(p["Project"], 50000.0)
    v = model.project_view(p, forecasts, txns, sched)
    assert v["labour"] == 50000 and v["labour_manual"] is (abs(50000 - base["labour"]) >= 0.5)
    assert round(v["nm"], 2) == round(v["gm"] - 50000, 2)


def test_labour_route_and_page():
    c = TestClient(web.app)
    code = web.store.load()[0][0]["Project"]
    r = c.post(f"/p/{code}/labour", data={"labour": "$160,000"}, follow_redirects=False)
    assert r.status_code == 303 and "err=" not in r.headers["location"]
    assert web.store.load()[0][0]["Internal Labour"] == 160000
    page = c.get(f"/p/{code}").text
    assert 'action="/p/%s/labour"' % code in page and "BHF labour" in page
    assert "err=" in c.post(f"/p/{code}/labour", data={"labour": "lots"}, follow_redirects=False).headers["location"]
    assert "err=" in c.post("/p/NOPE/labour", data={"labour": "1"}, follow_redirects=False).headers["location"]
    c.post(f"/p/{code}/labour", data={"reset": "1"})                      # back to the costing figure


# ---- FY predicted total
def test_predicted_total_is_booked_plus_formula_rest():
    views = [model.project_view(p, FORECASTS, TXNS, SCHEDULE) for p in PROJECTS if p.get("Status") == "Live"]
    bv = model.budget_view(BUDGET, views, "2026-10-07", {v["code"]: 100000.0 for v in views})
    assert bv["predicted"] == round(bv["actual_closed"] + bv["scheduled_rest"], 2)
    assert bv["predicted"] + bv["gap"] == bv["budget_year"]
    assert bv["predicted_rest"] == bv["scheduled_rest"]


def test_overview_shows_the_predicted_total_card():
    page = TestClient(web.app).get("/").text
    assert "current predicted total (P&amp;L)" in page
