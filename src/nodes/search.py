"""plan_search -> (approve_plan) -> fetch_postings -> filter_postings -> route -> broaden."""
import json
import re

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langgraph.types import interrupt

from src import config, stats
from src.llm import StructuredOutputError, call_structured, get_llm
from src.models import RelevanceBatch, SearchPlanDraft
from src.prompts import FETCH_SYSTEM, PLAN_SYSTEM, RELEVANCE_SYSTEM
from src.state import AgentState, log
from src.tools.jobs import search_jobs


# --------------------------------------------------------------------- plan
def plan_search(state: AgentState) -> dict:
    """Draft the search plan (titles, location, dates, target). Validates the country."""
    country = (state.get("country") or "").lower()
    assumptions: list[str] = []
    if not country:
        country = config.default_country()
        assumptions.append(f"Country not stated; assumed '{country}'")
    if not config.country_supported(country):
        reason = (f"Country '{country}' is not supported by the {config.source_info()['name']} jobs API."
                  + (f" Supported: {', '.join(sorted(config.ADZUNA_COUNTRIES))}." if config.jobs_source() == "adzuna" else ""))
        return {"country": country, "stop_reason": reason, **log("plan_search", reason)}

    role, location = state.get("role") or "", state.get("location") or ""
    try:
        d = call_structured(SearchPlanDraft, [
            SystemMessage(content=PLAN_SYSTEM),
            HumanMessage(content=f"Role: {role}\nSeniority: {state.get('seniority') or 'not given'}\n"
                                 f"Location: {location}\nCountry: {country}")])
        titles = [t.strip() for t in d.title_variants if t.strip()][:4] or [role]
        plan = {"titles": titles, "broader_titles": [t.strip() for t in d.broader_title_variants if t.strip()][:3],
                "location": d.location, "wider_location": d.wider_location,
                "max_days_old": min(max(int(d.max_days_old), 7), 90)}
    except StructuredOutputError:
        plan = {"titles": [role], "broader_titles": [], "location": location, "wider_location": "",
                "max_days_old": config.DEFAULT_MAX_DAYS_OLD}
        assumptions.append("Language model unavailable for planning; searched the role exactly as given")
    plan.update({"country": country, "target": config.TARGET_POSTINGS, "base_days": plan["max_days_old"]})
    if config.jobs_source() == "himalayas" and plan["location"]:
        assumptions.append(
            f"Data source Himalayas lists remote jobs by the country a candidate may work from and has no city filter, "
            f"so '{plan['location']}' was searched as remote jobs open to candidates in {country.upper()}.")
    upd = {"plan": plan, "country": country, **log("plan_search", f"titles={plan['titles']} location={plan['location']!r} "
                                                                  f"days={plan['max_days_old']} country={country}")}
    if assumptions:
        upd["assumptions"] = assumptions
    return upd


def route_after_plan(state: AgentState) -> str:
    if state.get("stop_reason"):
        return "finalize"
    return "approve_plan" if state.get("require_plan_approval") else "fetch_postings"


def approve_plan(state: AgentState) -> dict:
    """Pause #2 (optional): user approves or edits the plan BEFORE any API calls are spent.
    Resume value: anything falsy / 'ok' / True = approve; or a dict with titles, location, max_days_old."""
    decision = interrupt({"type": "approve_plan", "plan": state["plan"]})
    plan = dict(state["plan"])
    if isinstance(decision, dict):
        if decision.get("titles"):
            plan["titles"] = [str(t).strip() for t in decision["titles"] if str(t).strip()] or plan["titles"]
        if "location" in decision and decision["location"] is not None:
            plan["location"] = str(decision["location"]).strip()
        if decision.get("max_days_old"):
            plan["max_days_old"] = plan["base_days"] = min(max(int(decision["max_days_old"]), 1), 365)
        msg = f"plan edited by user: {decision}"
    else:
        msg = "plan approved as drafted"
    return {"plan": plan, **log("approve_plan", msg)}


# -------------------------------------------------------------------- fetch
def _summary(res: dict) -> str:
    """What the model sees after a tool call. Postings stay out of the context window on purpose."""
    if res.get("error"):
        return json.dumps({"error": res["error"]})
    return json.dumps({"api_total_matches": res["count"], "postings_returned": len(res["postings"]),
                       "has_more": bool(res.get("has_more"))})


def fetch_postings(state: AgentState) -> dict:
    """The model chooses which search_jobs calls to make (titles, pages); Python enforces the plan's
    country/location/date window and the per-run call budget."""
    plan = state["plan"]
    used, hits = state.get("tool_calls_used", 0), state.get("cache_hits", 0)
    collected = list(state.get("raw_postings", []))
    errors: list[str] = []
    totals: dict[str, int] = {}
    seen_calls: set[tuple] = set()
    calls = 0

    def run(args: dict) -> dict:
        nonlocal used, hits, calls
        args = {"country": plan["country"], "title": str(args.get("title") or plan["titles"][0]),
                "location": plan["location"], "max_days_old": plan["max_days_old"],
                "page": min(max(int(args.get("page") or 1), 1), 10)}
        sig = tuple(sorted(args.items()))
        if sig in seen_calls:
            return {"error": "duplicate call skipped", "count": 0, "postings": []}
        if used >= config.MAX_TOOL_CALLS or calls >= config.MAX_CALLS_PER_FETCH or len(collected) >= plan["target"] + 100:
            return {"error": "tool-call budget exhausted for this run", "count": 0, "postings": []}
        seen_calls.add(sig)
        used += 1
        calls += 1
        res = search_jobs.invoke(args)
        if res.get("error"):
            errors.append(f"{args['title']!r} p{args['page']}: {res['error']}")
        else:
            hits += 1 if res.get("from_cache") else 0
            collected.extend(res["postings"])
            totals[args["title"]] = max(totals.get(args["title"], 0), res["count"])
        return res

    messages = [SystemMessage(content=FETCH_SYSTEM), HumanMessage(content=(
        f"country={plan['country']}, location={plan['location']!r}, max_days_old={plan['max_days_old']}\n"
        f"title variants (primary first): {plan['titles']}\n"
        f"target postings: {plan['target']}; already fetched: {len(collected)}"))]
    try:
        llm = get_llm().bind_tools([search_jobs])
        for _ in range(10):
            ai = llm.invoke(messages)
            messages.append(ai)
            if not ai.tool_calls or len(collected) >= plan["target"]:
                break
            for tc in ai.tool_calls:
                try:
                    res = run(tc["args"])
                except (TypeError, ValueError) as exc:
                    res = {"error": f"bad tool arguments: {exc}", "count": 0, "postings": []}
                messages.append(ToolMessage(content=_summary(res), tool_call_id=tc["id"]))
    except Exception as exc:  # model/tool-binding failure: fall back to a deterministic fetch below
        errors.append(f"model-driven fetch failed ({type(exc).__name__}); using deterministic fetch")

    if calls == 0:                                         # model made no usable call -> deterministic fallback
        for page in range(1, 15):
            res = run({"title": plan["titles"][0], "page": page})
            if res.get("error") or not res.get("has_more") or len(collected) >= plan["target"]:
                break

    primary = plan["titles"][0]
    total = totals.get(primary) if totals.get(primary) is not None else max(totals.values(), default=state.get("api_total_matches", 0))
    upd = {"raw_postings": collected, "tool_calls_used": used, "cache_hits": hits,
           "api_total_matches": total, "fetch_errors": errors,
           **log("fetch_postings", f"{calls} search_jobs call(s), {len(collected)} postings fetched so far, "
                                   f"API reports ~{total} total matches, {len(errors)} error(s)")}
    if not collected and errors:
        upd["stop_reason"] = f"The jobs API could not be reached or returned errors: {errors[0]}"
    return upd


# --------------------------------------------------------- dedupe + relevance
def _tokens(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9+#]+", s.lower()))


def heuristic_relevant(posting_title: str, titles: list[str]) -> bool:
    """Fallback relevance rule: every word of at least one title variant appears in the posting title."""
    pt = _tokens(posting_title)
    return any(t and _tokens(t) <= pt for t in titles)


def filter_postings(state: AgentState) -> dict:
    """Dedupe (by id, then company+title+location), then LLM relevance filter in batches of 50."""
    if state.get("stop_reason"):
        return {}
    postings, removed = stats.dedupe(state.get("raw_postings", []))
    judgements = dict(state.get("judgements", {}))
    todo = [p for p in postings if p["id"] not in judgements]
    titles = state["plan"]["titles"] + state["plan"].get("broader_titles", [])[:0]
    role = state.get("role") or titles[0]
    for i in range(0, len(todo), config.BATCH_SIZE):
        batch = todo[i:i + config.BATCH_SIZE]
        listing = "\n".join(f"id={p['id']} | {p['title']} | {p['company']} | {p['description'][:150]}" for p in batch)
        try:
            out = call_structured(RelevanceBatch, [
                SystemMessage(content=RELEVANCE_SYSTEM),
                HumanMessage(content=f"Requested role: {role} (also acceptable titles: {titles})\n\nPostings:\n{listing}")])
            got = {j.id: {"relevant": j.relevant, "reason": j.reason} for j in out.judgements}
        except StructuredOutputError:
            got = {}
        for p in batch:
            if p["id"] in got:
                judgements[p["id"]] = got[p["id"]]
            else:                                           # missing from the LLM output or LLM failed
                judgements[p["id"]] = {"relevant": heuristic_relevant(p["title"], titles),
                                       "reason": "title-match fallback (model judgement unavailable)"}
    relevant_ids = [p["id"] for p in postings if judgements.get(p["id"], {}).get("relevant")]
    return {"postings": postings, "dedupe_removed": removed, "judgements": judgements, "relevant_ids": relevant_ids,
            **log("filter_postings", f"{len(state.get('raw_postings', []))} fetched -> {len(postings)} after dedupe "
                                     f"(removed {removed['by_id']} by id, {removed['by_key']} by company+title+location) "
                                     f"-> {len(relevant_ids)} relevant")}


def route_after_filter(state: AgentState) -> str:
    """Routing decision 2: Enough postings? yes / retries used up -> analyse; else broaden and fetch again."""
    n = len(state.get("relevant_ids", []))
    if state.get("stop_reason"):
        return "finalize"
    if n >= config.MIN_RELEVANT or state.get("retries", 0) >= config.MAX_RETRIES \
            or state.get("tool_calls_used", 0) >= config.MAX_TOOL_CALLS:
        return "analyse" if n >= config.MIN_BRIEF_POSTINGS else "finalize"
    return "broaden"


def broaden(state: AgentState) -> dict:
    """Retry 1: add title variants + widen the date range. Retry 2: widen the location. Each step is logged."""
    plan = dict(state["plan"])
    retries = state.get("retries", 0) + 1
    n = len(state.get("relevant_ids", []))
    if retries == 1:
        added = [t for t in plan.get("broader_titles", []) if t not in plan["titles"]]
        plan["titles"] = plan["titles"] + added
        plan["max_days_old"] = max(plan["max_days_old"], 60)
        msg = (f"Retry 1: only {n} relevant postings (< {config.MIN_RELEVANT}). Added title variants {added or 'none'} "
               f"and widened the date range to {plan['max_days_old']} days.")
    else:
        old = plan["location"]
        if config.jobs_source() == "himalayas":      # no city filter: widening = also include jobs open worldwide
            plan["location"] = ""
            how = "also including remote jobs open to candidates worldwide"
        else:
            plan["location"] = plan.get("wider_location", "")
            how = f"to {plan['location'] or 'the whole country'!r}"
        plan["max_days_old"] = max(plan["max_days_old"], 90)
        msg = (f"Retry 2: still only {n} relevant postings. Widened the location from {old!r}, {how}, "
               f"and the date range to {plan['max_days_old']} days.")
    return {"plan": plan, "retries": retries, "retry_log": [msg], **log("broaden", msg)}
