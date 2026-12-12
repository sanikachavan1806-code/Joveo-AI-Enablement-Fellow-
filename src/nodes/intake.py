"""Intake -> assess -> clarify (pause #1) -> resolve."""
import re

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.store.base import BaseStore
from langgraph.types import interrupt

from src import config
from src.llm import StructuredOutputError, call_structured
from src.models import RequestAssessment, ResolvedRequest
from src.prompts import ASSESS_SYSTEM, RESOLVE_SYSTEM
from src.state import AgentState, log

BROAD_ROLES = {"engineer", "developer", "manager", "analyst", "specialist", "consultant", "associate",
               "executive", "officer", "assistant", "technician", "designer", "scientist"}


def intake(state: AgentState, *, store: BaseStore) -> dict:
    """Normalise input, initialise counters, and load remembered preferences (long-term memory)."""
    upd: dict = {
        "raw_request": (state.get("raw_request") or "").strip(),
        "clarify_rounds": 0, "retries": 0, "tool_calls_used": 0, "cache_hits": 0, "brief_attempts": 0,
        "raw_postings": [], "postings": [], "judgements": {}, "relevant_ids": [], "stop_reason": "",
        "run_log": [f"[intake] request: {state.get('raw_request', '')!r}"],
    }
    item = store.get(("prefs", state.get("user_id") or "default"), "profile")
    if item and item.value:
        prefs = item.value
        notes = []
        if not state.get("currency") and prefs.get("currency"):
            upd["currency"] = prefs["currency"]
            notes.append(f"Used remembered currency preference {prefs['currency']}")
        if not state.get("seniority") and prefs.get("seniority"):
            upd["seniority"] = prefs["seniority"]
            notes.append(f"Used remembered seniority preference '{prefs['seniority']}'")
        if notes:
            upd["assumptions"] = notes
            upd["run_log"].append("[intake] loaded saved preferences from the store")
    return upd


def _heuristic_assess(raw: str) -> RequestAssessment:
    """Used only if the LLM cannot produce structured output."""
    parts = [p.strip() for p in re.split(r",| in | - ", raw, maxsplit=1) if p.strip()]
    role = parts[0] if parts else None
    location = parts[1] if len(parts) > 1 else None
    broad = bool(role) and role.lower() in BROAD_ROLES
    clear = bool(role and location) and not broad
    qs = []
    if not role or broad:
        qs.append("Which specific role or discipline do you mean (for example 'Software Engineer')?")
    if not location:
        qs.append("Which city, state or country should we search in?")
    return RequestAssessment(role=role, location=location, is_clear=clear, questions=qs[:3],
                             missing=["role" if not role or broad else "", "location" if not location else ""])


def assess_request(state: AgentState) -> dict:
    """LLM node: extract fields and decide is_clear. The routing itself is a conditional edge."""
    raw = state["raw_request"]
    if not raw:
        a = RequestAssessment(is_clear=False, questions=[
            "What role do you want to hire for?", "Where (city, state or country) is the role based?"])
    else:
        hints = {k: state.get(k) for k in ("role", "location", "seniority", "remote", "currency") if state.get(k)}
        try:
            a = call_structured(RequestAssessment, [
                SystemMessage(content=ASSESS_SYSTEM),
                HumanMessage(content=f"Request: {raw}\nExtra details given: {hints or 'none'}")])
        except StructuredOutputError:
            a = _heuristic_assess(raw)
    questions = [q.strip() for q in a.questions if q.strip()][:3]
    clear = a.is_clear
    if not clear and not questions:
        questions = ["Which specific role do you mean?", "Which city, state or country should we search in?"]
    country = (a.country or "").lower() or state.get("country")
    return {
        "role": a.role or state.get("role"), "location": a.location or state.get("location"),
        "country": country, "seniority": a.seniority or state.get("seniority"),
        "remote": a.remote or state.get("remote"), "currency": a.currency or state.get("currency"),
        "is_clear": clear, "questions": [] if clear else questions,
        **log("assess_request", "clear: skipping the pause" if clear else f"unclear ({', '.join(m for m in a.missing if m) or 'ambiguous'}): asking {len(questions)} question(s)"),
    }


def route_after_assess(state: AgentState) -> str:
    """Routing decision 1: Request clear?"""
    return "plan_search" if state.get("is_clear") else "clarify"


def clarify(state: AgentState) -> dict:
    """Pause #1. interrupt() is the FIRST statement: this node re-runs from the top on resume,
    so nothing expensive or side-effecting may happen before it."""
    answers = interrupt({"type": "clarify", "questions": state["questions"]})
    if isinstance(answers, str):
        answers = [answers]
    answers = [str(a).strip() for a in (answers or [])]
    return {"answers": answers, "clarify_rounds": state.get("clarify_rounds", 0) + 1,
            **log("clarify", f"resumed with {len(answers)} answer(s)")}


def resolve_answers(state: AgentState) -> dict:
    """Merge the answers into the request. We ask only once: vague answers get a stated default."""
    qs, ans = state.get("questions", []), state.get("answers", [])
    qa = "\n".join(f"Q: {q}\nA: {ans[i] if i < len(ans) else '(no answer)'}" for i, q in enumerate(qs))
    try:
        r = call_structured(ResolvedRequest, [
            SystemMessage(content=RESOLVE_SYSTEM),
            HumanMessage(content=f"Original request: {state['raw_request']}\n"
                                 f"Known so far: role={state.get('role')}, location={state.get('location')}, "
                                 f"country={state.get('country')}\n{qa}")])
        role, location, country = r.role, r.location, (r.country or "").lower() or state.get("country")
        upd = {"role": role, "location": location, "country": country,
               "seniority": r.seniority or state.get("seniority"), "remote": r.remote or state.get("remote"),
               "currency": r.currency or state.get("currency"), "assumptions": list(r.assumptions)}
    except StructuredOutputError:
        role = state.get("role") or (ans[0] if ans else state["raw_request"])
        location = state.get("location") or (ans[-1] if ans else "")
        upd = {"role": role, "location": location,
               "assumptions": ["Language model unavailable while merging answers; used the raw answers as given"]}
    return {**upd, **log("resolve_answers", f"role={upd['role']!r}, location={upd['location']!r}, "
                                            f"{len(upd['assumptions'])} assumption(s)")}
