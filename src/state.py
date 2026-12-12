"""Graph state. Every field is commented; fields with reducers are written by parallel nodes."""
import operator
from typing import Annotated, Optional, TypedDict


def merge_dicts(a: Optional[dict], b: Optional[dict]) -> dict:
    """Reducer: merge dicts written by parallel branches."""
    return {**(a or {}), **(b or {})}


class AgentState(TypedDict, total=False):
    # ---- 1. intake -------------------------------------------------------
    raw_request: str                    # the user's free-text request, e.g. "Data Analyst, Bangalore"
    user_id: str                        # key for long-term preference memory (LangGraph Store)
    role: Optional[str]                 # job role once understood
    location: Optional[str]             # location as the user gave it
    country: Optional[str]              # ISO alpha-2, lowercase (Adzuna country code)
    seniority: Optional[str]            # optional detail
    remote: Optional[str]               # optional detail (recorded; Adzuna cannot filter on it)
    currency: Optional[str]             # currency the user asked for (optional)
    require_plan_approval: bool         # if True, pause a 2nd time so the user can edit the plan

    # ---- 2. clarify (human-in-the-loop pause #1) ------------------------
    is_clear: bool                      # routing flag: request specific enough to search?
    questions: list[str]                # 1-3 questions shown to the user
    answers: list[str]                  # user's answers, aligned with `questions`
    clarify_rounds: int                 # how many times we asked; we ask at most once
    assumptions: Annotated[list[str], operator.add]  # defaults we applied (shown in run notes)

    # ---- 3. plan + fetch -------------------------------------------------
    plan: dict                          # titles, broader titles, location, country, max_days_old
    raw_postings: list[dict]            # everything fetched so far (across retries), before dedupe
    postings: list[dict]                # after dedupe
    dedupe_removed: dict                # {"by_id": n, "by_key": n}
    api_total_matches: int              # total matches the API claims (NOT the number fetched)
    tool_calls_used: int                # search_jobs calls so far (hard cap per run)
    cache_hits: int                     # calls answered from the disk cache
    fetch_errors: Annotated[list[str], operator.add]  # API/tool failures, shown in run notes

    # ---- 4. relevance + broaden loop ------------------------------------
    judgements: dict                    # posting id -> {relevant, reason}
    relevant_ids: list[str]             # ids judged relevant
    retries: int                        # broaden retries used (max 2)
    retry_log: Annotated[list[str], operator.add]  # one line per broaden step

    # ---- 5. analysis -----------------------------------------------------
    stats: dict                         # all computed numbers (demand, salary, skills, outlook)
    skill_batches: Annotated[list, operator.add]  # per-batch {posting id: [skills]} from parallel workers
    facts: dict                         # the ONLY numbers/facts the LLM may use in the brief
    insight_specs: list[dict]           # code-defined insights: key, confidence, posting_count, evidence ids

    # ---- 6. brief --------------------------------------------------------
    brief_attempts: int                 # LLM brief attempts (verify allows one retry, then template)
    brief_text: dict                    # latest BriefText (LLM or template) as dict
    used_template: bool                 # True if the deterministic template text was used
    verify_issues: list[str]            # problems found by the number/evidence checker
    brief: dict                         # final MarketBrief as dict
    brief_md: str                       # final Markdown rendering

    stop_reason: str                    # set when the run cannot continue (unsupported country, API down, 0 postings)

    run_log: Annotated[list[str], operator.add]  # human-readable trace of what happened


def log(node: str, msg: str) -> dict:
    """Helper: a state update that appends one run-log line."""
    return {"run_log": [f"[{node}] {msg}"]}
