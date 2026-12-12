"""Integration tests: the real graph with a fake LLM and a fake jobs API (no network, no keys)."""
import json
from datetime import datetime, timedelta, timezone

import pytest
from langchain_core.messages import AIMessage

import src.nodes.analysis as analysis
import src.nodes.brief as brief_mod
import src.nodes.intake as intake_mod
import src.nodes.search as search_mod
import src.tools.jobs as jobs
from src.tools.http import JobsAPIError
from src import config
from src.graph import build_graph
from src.llm import StructuredOutputError
from src.models import (BriefText, Judgement, PostingSkills, RelevanceBatch, RequestAssessment, ResolvedRequest,
                        SearchPlanDraft, SkillBatch)
from src.runner import drive, new_thread, pending, resume, start

NOW = datetime.now(timezone.utc)


def make_postings(n, prefix="t", with_salary=True, bad_every=0):
    out = []
    for i in range(n):
        bad = bad_every and i % bad_every == 0
        out.append({"id": f"{prefix}{i}", "title": "Data Entry Analyst" if bad else f"Data Analyst {prefix}{i}",
                    "company": f"Company {i % 17}", "location": "Bangalore",
                    "created": (NOW - timedelta(days=i % 20)).isoformat(), "url": f"https://jobs.example/{prefix}{i}",
                    "description": "Looking for SQL, Python and Power BI skills. Postgres a plus.",
                    "salary_min": 800000 + i * 1000 if with_salary else None,
                    "salary_max": 1000000 + i * 1000 if with_salary else None,
                    "salary_currency": "INR" if with_salary else None, "salary_period": "annual" if with_salary else None,
                    "salary_is_predicted": False})
    return out


class FakeTools:
    """Fake bound model: first call requests search_jobs pages; second call stops."""
    def __init__(self): self.n = 0
    def invoke(self, messages):
        self.n += 1
        if self.n == 1:
            return AIMessage(content="", tool_calls=[{"name": "search_jobs", "id": f"c{p}", "args": {"title": "Data Analyst", "page": p}} for p in (1, 2)])
        return AIMessage(content="done")


class FakeLLM:
    def bind_tools(self, tools): return FakeTools()


@pytest.fixture
def fake(monkeypatch):
    state = {"pages": {}, "calls": [], "bad_brief": 0, "assess": None}

    def structured(schema, messages):
        text = "\n".join(str(m.content) for m in messages)
        if schema is RequestAssessment:
            req = text.split("Request:")[1].split("\n")[0].strip().lower()
            if "engineer" in req:
                return RequestAssessment(role="Engineer", location="Texas", country="us", is_clear=False,
                                         missing=["discipline"], questions=["Which kind of engineer?", "Whole state or one city?"])
            return RequestAssessment(role="Data Analyst", location="Bangalore", country="in", is_clear=True)
        if schema is ResolvedRequest:
            return ResolvedRequest(role="Software Engineer", location="Austin, Texas", country="us")
        if schema is SearchPlanDraft:
            return SearchPlanDraft(title_variants=["Data Analyst"], broader_title_variants=["BI Analyst"],
                                   location="Bangalore", wider_location="", max_days_old=30)
        if schema is RelevanceBatch:
            ids = [l.split("id=")[1].split(" |")[0] for l in text.splitlines() if l.startswith("id=")]
            titles = {l.split("id=")[1].split(" |")[0]: l for l in text.splitlines() if l.startswith("id=")}
            return RelevanceBatch(judgements=[Judgement(id=i, relevant="Data Entry" not in titles[i], reason="t") for i in ids])
        if schema is SkillBatch:
            ids = [l[3:] for l in text.splitlines() if l.startswith("id=")]
            return SkillBatch(items=[PostingSkills(id=i, skills=["SQL", "Python", "Postgres", "Kubernetes"]) for i in ids])
        if schema is BriefText:
            facts = json.loads(text.split("FACTS (json):\n")[1].split("\n\nINSIGHT SPECS")[0])
            if state["bad_brief"] > 0:
                state["bad_brief"] -= 1
                summary = "There are 987654 postings."
            else:
                summary = f"We analysed {facts['postings']['relevant']} relevant postings."
            return BriefText(summary=summary, insights=[{"key": k, "text": f"{k} ok"} for k in ("demand", "compensation", "skills", "outlook")],
                             recommended_title="Data Analyst", outlook_reason="Demand-based estimate.", job_ad_opening="Join our team.")
        raise AssertionError(schema)

    def fetch_page(country, title, location="", max_days_old=30, page=1):
        state["calls"].append((country, title, location, max_days_old, page))
        if state.get("error"):
            raise JobsAPIError(state["error"])
        data = state["pages"].get(page, [])
        return {"count": sum(len(v) for v in state["pages"].values()), "postings": data, "has_more": page in state["pages"] and (page + 1) in state["pages"], "from_cache": False}

    monkeypatch.setenv("JOBS_SOURCE", "himalayas")
    for mod in (intake_mod, search_mod, analysis, brief_mod):
        monkeypatch.setattr(mod, "call_structured", structured)
    monkeypatch.setattr(search_mod, "get_llm", lambda: FakeLLM())
    monkeypatch.setattr(jobs, "fetch_page", fetch_page)
    return state


def run(request, answers=None, **kw):
    app = build_graph()
    return drive(app, request, lambda p: answers if p["type"] == "clarify" else True, **kw)


def test_clear_request_goes_straight_through(fake):
    fake["pages"] = {1: make_postings(50, "a"), 2: make_postings(40, "b")}
    result, pauses = run("Data Analyst, Bangalore")
    assert pauses == []
    b = result["brief"]
    assert b["status"] == "ok" and b["outlook"]["label"] in ("Favourable", "Competitive", "Hard to fill")
    assert b["run_notes"]["postings_fetched"] == 90 and b["run_notes"]["postings_relevant"] == 90
    assert {i["key"] for i in b["insights"]} == {"demand", "compensation", "skills", "outlook"}
    assert all(i["confidence"] in ("High", "Medium", "Low") for i in b["insights"])
    sk = next(i for i in b["insights"] if i["key"] == "skills")
    assert sk["confidence"] == "High"                      # Himalayas gives full text: not capped
    assert "Kubernetes" not in result["brief_md"]          # hallucinated skill dropped
    assert b["recommendations"]["salary_band"]["currency"] == "INR"
    assert "Himalayas" in result["brief_md"] and b["evidence"]


def test_ambiguous_request_pauses_then_resumes_on_same_thread(fake):
    fake["pages"] = {1: make_postings(50, "a")}
    app, thread = build_graph(), new_thread()
    r = start(app, "Engineer, Texas", thread)
    p = pending(r)
    assert p["type"] == "clarify" and 1 <= len(p["questions"]) <= 3
    assert fake["calls"] == []                               # nothing was fetched before the pause
    r = resume(app, thread, ["Software", "Austin"])
    assert pending(r) is None and r["brief"]["run_notes"]["answers_given"] == ["Software", "Austin"]
    assert r["brief"]["run_notes"]["questions_asked"] == p["questions"]


def test_second_pause_plan_approval_with_edits(fake):
    fake["pages"] = {1: make_postings(50, "a")}
    app, thread = build_graph(), new_thread()
    r = start(app, "Data Analyst, Bangalore", thread, plan_approval=True)
    p = pending(r)
    assert p["type"] == "approve_plan" and fake["calls"] == []
    r = resume(app, thread, {"location": "Mumbai", "max_days_old": 14})
    assert pending(r) is None and fake["calls"][0][2] == "Mumbai" and fake["calls"][0][3] == 14


def test_broaden_loop_runs_at_most_twice_and_continues_with_what_it_has(fake):
    fake["pages"] = {1: make_postings(8, "a")}
    result, _ = run("Data Analyst, Bangalore")
    assert result["retries"] == 2 and len(result["retry_log"]) == 2
    b = result["brief"]
    assert b["status"] == "ok" and any("Fewer than 30" in l for l in b["limitations"])
    assert "Retry 1" in b["run_notes"]["retries"][0] and "Retry 2" in b["run_notes"]["retries"][1]
    assert next(i for i in b["insights"] if i["key"] == "demand")["confidence"] == "Low"


def test_relevance_filter_removes_look_alikes_and_dedupe_runs(fake):
    posts = make_postings(60, "a", bad_every=3) + make_postings(5, "a")           # repeated ids
    fake["pages"] = {1: posts}
    result, _ = run("Data Analyst, Bangalore")
    n = result["brief"]["run_notes"]
    assert n["postings_fetched"] > n["postings_after_dedupe"] > n["postings_relevant"]


def test_more_than_200_postings_are_batched(fake):
    fake["pages"] = {1: make_postings(120, "a"), 2: make_postings(120, "b")}
    result, _ = run("Data Analyst, Bangalore")
    assert len(result["skill_batches"]) >= 8 and result["brief"]["run_notes"]["postings_relevant"] == 240


def test_no_salary_anywhere_gives_no_band(fake):
    fake["pages"] = {1: make_postings(50, "a", with_salary=False)}
    result, _ = run("Data Analyst, Bangalore")
    r = result["brief"]["recommendations"]
    assert r["salary_band"] is None and "only 0 usable" in r["salary_band_note"]


def test_invented_numbers_are_caught_retry_then_template(fake):
    fake["pages"] = {1: make_postings(50, "a")}
    fake["bad_brief"] = 1                                   # first attempt invents a number, retry is fine
    r1, _ = run("Data Analyst, Bangalore")
    assert r1["brief_attempts"] == 2 and not r1["used_template"] and "987654" not in r1["brief_md"]
    fake["bad_brief"] = 5                                   # always invents -> template after one retry
    r2, _ = run("Data Analyst, Bangalore")
    assert r2["used_template"] and "987654" not in r2["brief_md"]


def test_api_down_returns_insufficient_data_not_a_crash(fake):
    fake["error"] = "Himalayas unavailable after 4 attempts (HTTP 429)"
    result, _ = run("Data Analyst, Bangalore")
    b = result["brief"]
    assert b["status"] == "insufficient_data" and "could not be reached" in b["summary"]
    assert b["outlook"] is None and "Insufficient data" in result["brief_md"]


def test_unsupported_country_stops_cleanly(fake):
    fake["pages"] = {1: make_postings(50)}
    import src.nodes.intake as m
    orig = m.call_structured
    result = None
    def zz(schema, messages):
        out = orig(schema, messages)
        if schema is RequestAssessment:
            out.country = "zzz"
        return out
    m.call_structured = zz
    try:
        result, _ = run("Data Analyst, Nowhere")
    finally:
        m.call_structured = orig
    assert result["brief"]["status"] == "insufficient_data" and "not supported" in result["brief"]["summary"]
    assert fake["calls"] == []


def test_llm_failure_everywhere_still_produces_a_brief(fake, monkeypatch):
    fake["pages"] = {1: make_postings(50, "a")}
    def boom(schema, messages): raise StructuredOutputError("down")
    for mod in (intake_mod, search_mod, analysis, brief_mod):
        monkeypatch.setattr(mod, "call_structured", boom)
    result, _ = run("Data Analyst, Bangalore")
    assert result["brief"]["status"] == "ok" and result["used_template"]


def test_preferences_are_remembered_across_runs(fake):
    fake["pages"] = {1: make_postings(50, "a")}
    app = build_graph()
    drive(app, "Data Analyst, Bangalore", lambda p: True, currency="USD", user_id="u1")
    result, _ = drive(app, "Data Analyst, Bangalore", lambda p: True, user_id="u1")
    assert result["currency"] == "USD" and any("remembered currency" in a for a in result["assumptions"])


def test_definitions_are_available_to_the_writer_and_checker(fake):
    fake["pages"] = {1: make_postings(50, "a")}
    result, _ = run("Data Analyst, Bangalore")
    d = result["facts"]["definitions"]
    assert d["recent_window_days"] == 14 and d["band_low_percentile"] == 25 and d["band_high_percentile"] == 75
    from src.nodes.brief import check_text
    from src.models import BriefText
    t = BriefText(summary="Posted in the last 14 days; 25th to 75th percentile.", insights=[{"key": k, "text": "ok"} for k in ("demand", "compensation", "skills", "outlook")],
                  recommended_title="Data Analyst", outlook_reason="x", job_ad_opening="y")
    assert check_text(t, result["facts"]) == []
