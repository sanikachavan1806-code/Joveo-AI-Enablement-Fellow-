"""write_brief -> verify (number/evidence checker) -> finalize."""
import json
import re
from datetime import datetime, timezone

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.store.base import BaseStore

from src import config
from src.llm import StructuredOutputError, call_structured
from src.models import (BriefText, Insight, MarketBrief, Outlook, Recommendations, RunNotes, SalaryBand)
from src.prompts import BRIEF_SYSTEM
from src.render import to_markdown
from src.state import AgentState, log

INSIGHT_KEYS = ["demand", "compensation", "skills", "outlook"]


# ------------------------------------------------------------ deterministic text
def _money(cur: str, v: float) -> str:
    return f"{cur} {v:,.0f}"


def template_text(facts: dict) -> BriefText:
    """Deterministic fallback text built only from computed facts. Always passes the number checker."""
    d, s, k, o, p = facts["demand"], facts["salary"], facts["skills"], facts["outlook"], facts["postings"]
    where = f"{facts['role']} in {facts['location']}"
    top = [x["skill"] for x in k["top"][:5]]
    emp = ", ".join(f"{e['name']} ({e['postings']})" for e in d["top_employers"][:3]) or "no single dominant employer"
    if s["band"]:
        b = s["band"]
        pay = (f"Among {s['postings_used']} postings with employer-stated pay, annual salaries have a median of "
               f"{_money(s['currency'], b['median'])} (middle 50%: {_money(s['currency'], b['p25'])} to "
               f"{_money(s['currency'], b['p75'])}). Pay is disclosed in {s['disclosure_rate_pct']}% of postings.")
    else:
        pay = (f"No salary band is given: {s['no_band_reason']}. Pay is disclosed in {s['disclosure_rate_pct']}% of postings.")
    age = f" The median posting age is {d['median_age_days']} days." if d["median_age_days"] is not None else ""
    return BriefText(
        summary=(f"We analysed {p['relevant']} relevant postings for {where}. {d['distinct_employers']} distinct employers "
                 f"are hiring, and the demand-based outlook is {o['label']}."),
        insights=[
            {"key": "demand", "text": f"{d['relevant']} relevant postings from {d['distinct_employers']} employers; top hirers: {emp}.{age}"},
            {"key": "compensation", "text": pay},
            {"key": "skills", "text": (f"Most requested skills (counted once per posting, from the posting text): "
                                        + (", ".join(f"{x['skill']} ({x['postings']} postings)" for x in k["top"][:5]) or "none found") + ".")},
            {"key": "outlook", "text": f"Demand-based estimate: {o['label']}. " + "; ".join(o["drivers"]) + "."},
        ],
        recommended_title=facts["title_variants"][0],
        outlook_reason="Demand-based estimate from posting volume, employer count and posting age: " + "; ".join(o["drivers"]),
        job_ad_opening=(f"We are hiring a {facts['title_variants'][0]} in {facts['location']}. "
                        + (f"You will work with {', '.join(top)}." if top else "")).strip())


# ------------------------------------------------------------ number checker
_NUM = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")


def numbers_in(text: str) -> set[float]:
    out: set[float] = set()
    for m in _NUM.findall(text or ""):
        try:
            out.add(float(m.replace(",", "").rstrip(".")))
        except ValueError:
            pass
    return out


def allowed_numbers(facts) -> set[float]:
    """Every number that exists anywhere in the computed facts (numeric leaves and numbers inside strings)."""
    out: set[float] = set()
    if isinstance(facts, bool):
        return out
    if isinstance(facts, (int, float)):
        out.add(float(facts))
    elif isinstance(facts, str):
        out |= numbers_in(facts)
    elif isinstance(facts, dict):
        for v in facts.values():
            out |= allowed_numbers(v)
    elif isinstance(facts, (list, tuple)):
        for v in facts:
            out |= allowed_numbers(v)
    return out


def check_text(text: BriefText, facts: dict) -> list[str]:
    """Return a list of problems; empty = every number is traceable to the computed facts."""
    issues: list[str] = []
    ok = allowed_numbers(facts) | {1.0, 2.0, 3.0}      # 'a 2-3 sentence' style words: tiny ordinals are harmless
    chunks = [("summary", text.summary), ("outlook_reason", text.outlook_reason), ("job_ad_opening", text.job_ad_opening)]
    chunks += [(f"insight:{i.key}", i.text) for i in text.insights]
    for where, t in chunks:
        bad = sorted(n for n in numbers_in(t) if not any(abs(n - a) < 1e-9 for a in ok))
        if bad:
            issues.append(f"{where}: number(s) {bad} not found in the computed statistics")
    keys = [i.key for i in text.insights]
    if sorted(keys) != sorted(INSIGHT_KEYS):
        issues.append(f"insight keys must be exactly {INSIGHT_KEYS}, got {keys}")
    if text.recommended_title not in facts["title_variants"]:
        issues.append("recommended_title is not one of the searched title variants")
    return issues


# ------------------------------------------------------------------- nodes
def write_brief(state: AgentState) -> dict:
    """LLM writes the text from facts only. Code (not the LLM) owns every number, tag and evidence id."""
    attempt = state.get("brief_attempts", 0) + 1
    facts, specs = state["facts"], state["insight_specs"]
    prior = ("\nA previous attempt failed the number check: " + "; ".join(state.get("verify_issues", []))
             + "\nFix this: use only numbers present in FACTS.") if state.get("verify_issues") else ""
    try:
        text = call_structured(BriefText, [
            SystemMessage(content=BRIEF_SYSTEM),
            HumanMessage(content=f"FACTS (json):\n{json.dumps(facts, default=str)}\n\n"
                                 f"INSIGHT SPECS (keys to write, confidence is fixed by code):\n"
                                 f"{json.dumps([{k: s[k] for k in ('key', 'confidence', 'posting_count')} for s in specs])}{prior}")])
        used_template = False
    except StructuredOutputError:
        text, used_template = template_text(facts), True
    return {"brief_text": text.model_dump(), "used_template": used_template, "brief_attempts": attempt,
            **log("write_brief", f"attempt {attempt}: {'template text (model unavailable)' if used_template else 'model text'}")}


def verify(state: AgentState) -> dict:
    """Checker node: every number in the text must exist in `facts`. Retry once, then use the template."""
    text, facts = BriefText.model_validate(state["brief_text"]), state["facts"]
    issues = check_text(text, facts)
    if not issues:
        return {"verify_issues": [], **log("verify", "passed: all numbers and keys trace to computed statistics")}
    if state.get("brief_attempts", 0) < 2 and not state.get("used_template"):
        where = ", ".join(i.split(":")[0] for i in issues)
        return {"verify_issues": issues, **log("verify", f"failed ({len(issues)} issue(s) in {where}); retrying the writer once")}
    return {"brief_text": template_text(facts).model_dump(), "used_template": True, "verify_issues": [],
            **log("verify", f"failed again after one retry ({len(issues)} issue(s) in {', '.join(i.split(':')[0] for i in issues)}); "
                              f"replaced with deterministic template text")}


def route_after_verify(state: AgentState) -> str:
    return "write_brief" if state.get("verify_issues") else "finalize"


def limitations() -> list[str]:
    info = config.source_info()
    skills = ("Skills are counted from the posting text returned by the jobs API (long ads may be shortened), "
              "so counts can be lower bounds." if info["full_text"] else
              "Skills are counted from truncated description snippets returned by the jobs API, so counts are lower bounds.")
    return [
        skills,
        "Salary statistics use only employer-stated pay (predicted salaries are excluded); many postings do not disclose pay. "
        "Hourly and monthly amounts are converted to annual; amounts quoted in another currency are excluded, never converted.",
        "Postings measure employer demand, not candidate supply; the hiring outlook is a demand-based estimate.",
        f"Single data source ({info['name']}): {info['scope']}. Assessment prototype; check the source's terms before production use.",
    ]


def _notes(state: AgentState) -> RunNotes:
    return RunNotes(
        questions_asked=state.get("questions", []), answers_given=state.get("answers", []),
        assumptions=list(dict.fromkeys(state.get("assumptions", []))),
        postings_fetched=len(state.get("raw_postings", [])), postings_after_dedupe=len(state.get("postings", [])),
        postings_relevant=len(state.get("relevant_ids", [])), api_total_matches=state.get("api_total_matches", 0),
        retries=state.get("retry_log", []), tool_calls=state.get("tool_calls_used", 0),
        cache_hits=state.get("cache_hits", 0), errors=state.get("fetch_errors", []),
        verification="; ".join(l for l in state.get("run_log", []) if l.startswith("[verify]")) or "not run",
        used_template_text=bool(state.get("used_template")))


def finalize(state: AgentState, *, store: BaseStore) -> dict:
    """Build the final MarketBrief (full, or an honest 'insufficient data' brief) and render Markdown."""
    notes = _notes(state)
    base = dict(generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
                role=state.get("role") or state.get("raw_request", ""), location=state.get("location") or "",
                country=state.get("country") or "", run_notes=notes, attribution=config.source_info()["attribution"])
    if state.get("stop_reason") or not state.get("brief_text"):
        n = len(state.get("relevant_ids", []))
        why = state.get("stop_reason") or (
            f"Only {n} relevant posting(s) were found after {state.get('retries', 0)} broadening retries "
            f"(minimum {config.MIN_BRIEF_POSTINGS} needed for any statistics).")
        brief = MarketBrief(status="insufficient_data", summary=f"Insufficient data to produce a market brief. {why}",
                            limitations=limitations(), **base)
    else:
        text, facts, specs = BriefText.model_validate(state["brief_text"]), state["facts"], state["insight_specs"]
        texts = {i.key: i.text for i in text.insights}
        insights = [Insight(key=s["key"], text=texts[s["key"]], confidence=s["confidence"],
                            confidence_reason=s["confidence_reason"], posting_count=s["posting_count"],
                            evidence_ids=s["evidence_ids"]) for s in specs]
        sal = facts["salary"]
        band = SalaryBand(currency=sal["currency"], postings_used=sal["postings_used"], **{
            k: sal["band"][k] for k in ("p25", "median", "p75")}) if sal["band"] else None
        out = state["stats"]["outlook"]
        by_id = {p["id"]: p for p in state.get("postings", [])}
        ev_ids = list(dict.fromkeys(i for s in specs for i in s["evidence_ids"]))
        limits = limitations()
        if state.get("currency") and state["currency"].upper() != sal["currency"]:
            limits.append(f"Requested currency {state['currency'].upper()} was not applied: figures are in {sal['currency']} "
                          f"(the currency of {state.get('country', '').upper()}).")
        if state.get("retries"):
            limits.append("The search was broadened to reach enough postings: " + " ".join(state.get("retry_log", [])))
        if notes.postings_relevant < config.MIN_RELEVANT:
            limits.append(f"Fewer than {config.MIN_RELEVANT} relevant postings were found ({notes.postings_relevant}); "
                          f"continued with what was available.")
        brief = MarketBrief(
            summary=text.summary, insights=insights,
            recommendations=Recommendations(
                suggested_title=text.recommended_title, salary_band=band,
                salary_band_note="" if band else sal["no_band_reason"],
                top_skills=[x["skill"] for x in facts["skills"]["top"][:5]], job_ad_opening=text.job_ad_opening),
            outlook=Outlook(label=out["label"], reason=text.outlook_reason, confidence=out["confidence"]),
            evidence={i: {k: by_id[i][k] for k in ("title", "company", "url")} for i in ev_ids if i in by_id},
            limitations=limits, **base)

    # long-term memory: remember preferences for the next run
    prefs = {k: state[k] for k in ("currency", "seniority") if state.get(k)}
    if prefs:
        store.put(("prefs", state.get("user_id") or "default"), "profile", prefs)
    data = brief.model_dump()
    return {"brief": data, "brief_md": to_markdown(brief), **log("finalize", f"brief status={brief.status}")}
