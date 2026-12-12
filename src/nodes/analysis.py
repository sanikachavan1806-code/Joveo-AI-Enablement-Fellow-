"""Analysis: parallel skill extraction (Send API) then all statistics in Python."""
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import Send

from src import config, stats
from src.llm import StructuredOutputError, call_structured
from src.models import SkillBatch
from src.prompts import SKILLS_SYSTEM
from src.state import AgentState, log


def _relevant(state: AgentState) -> list[dict]:
    ids = set(state.get("relevant_ids", []))
    return [p for p in state.get("postings", []) if p["id"] in ids]


def prepare_analysis(state: AgentState) -> dict:
    n = len(_relevant(state))
    batches = -(-n // config.SKILL_BATCH_SIZE)
    return log("prepare_analysis", f"{n} relevant postings -> {batches} parallel skill batch(es) of up to {config.SKILL_BATCH_SIZE}")


def fan_out_skills(state: AgentState) -> list[Send]:
    """Map step: one Send per batch. LangGraph runs the workers in parallel and merges their
    outputs into `skill_batches` with the list-concatenation reducer."""
    rel = _relevant(state)
    size = config.SKILL_BATCH_SIZE
    return [Send("extract_skills", {"batch": rel[i:i + size]}) for i in range(0, len(rel), size)]


def extract_skills(payload: dict) -> dict:
    """Worker: LLM extracts skills for one batch. On failure falls back to the keyword vocabulary."""
    batch = payload["batch"]
    listing = "\n\n".join(f"id={p['id']}\ntitle={p['title']}\ntext={p['description'][:config.SKILL_TEXT_CHARS]}" for p in batch)
    try:
        out = call_structured(SkillBatch, [SystemMessage(content=SKILLS_SYSTEM), HumanMessage(content=listing)])
        skills = {it.id: it.skills for it in out.items if it.id in {p["id"] for p in batch}}
        method = "llm"
        for p in batch:                                    # postings the model skipped still get analysed
            skills.setdefault(p["id"], stats.keyword_skills(f"{p['title']} {p['description']}"))
    except StructuredOutputError:
        skills = {p["id"]: stats.keyword_skills(f"{p['title']} {p['description']}") for p in batch}
        method = "keyword"
    return {"skill_batches": [{"method": method, "skills": skills}]}


def _pct(x: float | None) -> int | None:
    return None if x is None else round(x * 100)


def compute_stats(state: AgentState) -> dict:
    """Reduce step + all maths. Produces `facts` (the only numbers the LLM may use) and `insight_specs`
    (confidence, counts and evidence ids set by code)."""
    rel = _relevant(state)
    by_id = {p["id"]: p for p in rel}
    plan, n = state["plan"], len(rel)
    currency = config.currency_for(state["country"]) or "USD"   # one reporting currency per brief

    demand = stats.demand_stats(rel)
    sal = stats.salary_stats(rel, currency)
    sk = stats.merge_skills(state.get("skill_batches", []), by_id)
    analysed = sk["analysed"]
    outlook = stats.hiring_outlook(n, demand["distinct_employers"], demand["fresh_share"])
    methods = {b.get("method") for b in state.get("skill_batches", [])}

    top = sk["ranked"][:10]
    skills_facts = [{"skill": s, "postings": c, "share_pct": round(100 * c / analysed) if analysed else 0} for s, c in top]
    all_ids = list(by_id)
    cap = config.EVIDENCE_CAP

    # ---- insight specs: confidence + counts + evidence are decided here, never by the LLM
    specs = []
    c, why = stats.confidence_for(n, consistent=True)
    specs.append({"key": "demand", "confidence": c, "confidence_reason": why, "posting_count": n,
                  "evidence_ids": all_ids[:cap]})
    if sal["band"]:
        consistent = (sal["band"]["spread_ratio"] or 0) <= config.HIGH_MAX_SPREAD
        c, why = stats.confidence_for(sal["used"], consistent=consistent)
        if not consistent:
            why += f"; middle 50% is wider than {round(config.HIGH_MAX_SPREAD * 100)}% of the median"
    else:
        c, why = "Low", sal["reason"]
    specs.append({"key": "compensation", "confidence": c, "confidence_reason": why, "posting_count": sal["used"],
                  "evidence_ids": sal["used_ids"][:cap]})
    sk_ids: list[str] = []
    for s, _ in top[:5]:
        sk_ids += [i for i in sk["evidence"][s] if i not in sk_ids]
    with_skills = sum(1 for _ in {i for ids in sk["evidence"].values() for i in ids})
    c, why = stats.confidence_for(with_skills, consistent=True, snippet_based=not config.source_info()["full_text"])
    if "keyword" in methods:
        why += "; some batches used keyword matching because the model output was unusable"
    specs.append({"key": "skills", "confidence": c, "confidence_reason": why, "posting_count": with_skills,
                  "evidence_ids": sk_ids[:cap]})
    specs.append({"key": "outlook", "confidence": outlook["confidence"],
                  "confidence_reason": "demand-based estimate; candidate supply is not observed",
                  "posting_count": n, "evidence_ids": all_ids[:cap]})

    facts = {
        "role": state.get("role"), "location": state.get("location"), "country": state["country"],
        "title_variants": plan["titles"], "days_window": plan["max_days_old"],
        "postings": {"fetched": len(state.get("raw_postings", [])), "after_dedupe": len(state.get("postings", [])),
                     "relevant": n, "api_total_matches": state.get("api_total_matches", 0)},
        "demand": {"relevant": n, "distinct_employers": demand["distinct_employers"],
                   "top_employers": demand["top_employers"], "median_age_days": demand["median_age_days"],
                   "posted_last_14_days": demand["fresh_14d"], "posted_last_14_days_pct": _pct(demand["fresh_share"])},
        "salary": {"currency": currency, "period": "annual", "band": sal["band"], "postings_used": sal["used"],
                   "disclosed": sal["disclosed"], "disclosure_rate_pct": _pct(sal["disclosure_rate"]),
                   "predicted_ignored": sal["predicted_ignored"], "hourly_converted": sal["hourly_converted"],
                   "other_currency_excluded": sal["other_currency_excluded"],
                   "no_band_reason": sal["reason"]},
        "skills": {"postings_analysed": analysed, "top": skills_facts, "text_source": ("full posting text (long ads may be shortened)" if config.source_info()["full_text"]
                                                             else "truncated posting snippets")},
        "outlook": {"label": outlook["label"], "drivers": outlook["drivers"]},
        "definitions": {"recent_window_days": config.RECENCY_DAYS, "band_low_percentile": 25, "band_median_percentile": 50,
                        "band_high_percentile": 75, "min_postings_for_salary_band": config.MIN_SALARIES},
        "data_scope": (f"{config.source_info()['name']}: {config.source_info()['scope']}. The location was matched at "
                       f"country level." if config.jobs_source() == "himalayas" else ""),
    }
    all_stats = {"demand": demand, "salary": {k: v for k, v in sal.items() if k != "used_ids"},
                 "skills": {"ranked": top, "analysed": analysed}, "outlook": outlook}
    return {"stats": all_stats, "facts": facts, "insight_specs": specs,
            **log("compute_stats", f"{n} postings; salaries used={sal['used']}/{sal['disclosed']} disclosed; "
                                   f"top skills={[s for s, _ in top[:5]]}; outlook={outlook['label']}")}
