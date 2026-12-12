# Talent Market Scout Agent

A human-in-the-loop agent built with **LangGraph + LangChain**. Give it a hiring request ("Data Analyst, Bangalore") and it returns an evidence-backed market brief: how many jobs are open, what they pay, which skills employers want, and a demand-based hiring outlook.

**Core idea:** the LLM understands text, asks questions, chooses tool calls and writes prose. **Python does every count and every salary calculation**, and a checker node blocks any number in the brief that is not in the computed statistics. Every insight lists the posting IDs and links behind it.

> Assessment prototype. Job data comes from [Himalayas](https://himalayas.app/api) by default (free public API, **no key needed**) and optionally from [Adzuna](https://www.adzuna.com) (`JOBS_SOURCE=adzuna`, free key). Each brief carries the source's attribution and links back to the original postings. Check the source's API terms before any production use.

## Graph

```mermaid
flowchart TD
    S([start]) --> intake --> assess_request
    assess_request -->|request clear?<br/>no| clarify["clarify<br/>PAUSE 1: interrupt()"]
    assess_request -->|yes| plan_search
    clarify --> resolve_answers --> plan_search
    plan_search -->|optional| approve_plan["approve_plan<br/>PAUSE 2: interrupt()"]
    plan_search --> fetch_postings
    plan_search -->|unsupported country| finalize
    approve_plan --> fetch_postings
    fetch_postings["fetch_postings<br/>LLM + search_jobs tool"] --> filter_postings["filter_postings<br/>dedupe + relevance"]
    filter_postings -->|enough postings?<br/>no, retries left| broaden --> fetch_postings
    filter_postings -->|yes, or 2 retries used| prepare_analysis
    filter_postings -->|fewer than 3 / API down| finalize
    prepare_analysis -->|Send x N batches| extract_skills --> compute_stats
    compute_stats --> write_brief --> verify
    verify -->|numbers not traceable<br/>retry once| write_brief
    verify -->|ok, or template used| finalize --> E([end])
```

Routing decisions are **conditional edges** in [`src/graph.py`](src/graph.py), not hidden inside prompts:
`route_after_assess` (clear or clarify), `route_after_filter` (enough postings or broaden), `route_after_plan`, `route_after_verify`.

## Features

| Requirement | Where |
|---|---|
| Typed `StateGraph`, every field commented | [`src/state.py`](src/state.py) |
| Pause 1 with `interrupt()` and `Command(resume=...)`, `MemorySaver`, same `thread_id` | `clarify` in [`src/nodes/intake.py`](src/nodes/intake.py), [`src/runner.py`](src/runner.py) |
| Pause 2: approve or edit the search plan before API calls are spent | `approve_plan` in [`src/nodes/search.py`](src/nodes/search.py) |
| Tool calling: `@tool search_jobs` bound to the model (dispatches to the chosen source) | [`src/tools/jobs.py`](src/tools/jobs.py), [`himalayas.py`](src/tools/himalayas.py), [`adzuna.py`](src/tools/adzuna.py), `fetch_postings` |
| Broaden loop, max 2 retries, each logged | `broaden` + `route_after_filter` |
| Parallel batches with the `Send` API | `fan_out_skills` / `extract_skills` in [`src/nodes/analysis.py`](src/nodes/analysis.py) |
| Pydantic structured output, retry and optional fallback model | [`src/models.py`](src/models.py), [`src/llm.py`](src/llm.py) |
| Evidence ledger (posting IDs and links per insight) | `evidence_ids` on every insight, ledger table in the Markdown |
| Number checker | `verify` + `check_text` in [`src/nodes/brief.py`](src/nodes/brief.py) |
| Honest salary engine | `salary_stats` in [`src/stats.py`](src/stats.py) |
| Rule-based confidence | `confidence_for` in [`src/stats.py`](src/stats.py) |
| Cache and replay mode | `JOBS_MODE=replay` ([`src/tools/http.py`](src/tools/http.py)) |
| Long-term memory (LangGraph Store) | currency and seniority remembered per `user_id` |
| Job ad starter | in the brief's recommendations |

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then fill in the keys
```

You need:
- An **LLM**. The default is **IBM Bob** (`LLM_PROVIDER=bob`):
  1. Install Bob Shell and check `bob --version`.
  2. Go to <https://bob.ibm.com>, log in, open your subscription instance, **API key management**, and create a key with **Scope = Inference**. Copy it immediately; it is shown only once.
  3. Put it in `.env` as `BOB_API_KEY=...` (a *general* key also needs `BOB_TEAM_ID`).

  Bob's API keys work through Bob Shell (`bob run`), not a chat-completions endpoint, so [`src/bob_llm.py`](src/bob_llm.py) wraps `bob run --format json` as a LangChain chat model and emulates `with_structured_output` (JSON schema + Pydantic validation + one self-repair) and `bind_tools`. Each call runs in an empty temp workspace with tools disabled. Other providers (`openai`, `groq`, `anthropic`, `google`) also work: set `LLM_PROVIDER`, the key and `LLM_MODEL`.
- **Jobs data: no key needed.** The default source is Himalayas. To use Adzuna instead, set `JOBS_SOURCE=adzuna` plus `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` (<https://developer.adzuna.com/>).

### Data sources

| | Himalayas (default) | Adzuna (optional) |
|---|---|---|
| Key | none (optional free key for higher limits) | free app id + key |
| Jobs | **remote** jobs, filtered by the countries a candidate may work from | local and remote, 19 countries, city filter |
| Posting text | full description | truncated snippet |
| Salary | stated by employer, with **currency and period** | min/max plus a "predicted" flag |
| Location | country level only: "Bangalore" means remote jobs open to candidates in India | city level |

The brief states which of these applies (in the assumptions and the limitations), so a reader is never led to think a remote-jobs feed is a local labour market.

## Run

```bash
python cli.py "Data Analyst, Bangalore"                 # clear: goes straight through
python cli.py "Engineer, Texas"                         # ambiguous: pauses and asks 1-3 questions
python cli.py "Data Analyst, Bangalore" --approve-plan  # second pause: edit the plan first
streamlit run app.py                                    # minimal web UI (handles both pauses)
python make_samples.py                                  # regenerate the two sample runs (live, ~5 min)
```

Replay mode (no network, uses the disk cache from earlier runs): `JOBS_MODE=replay python cli.py "Data Analyst, Bangalore"`.

## Tests

```bash
pytest          # 52 tests, no network and no API keys needed
```

Unit tests cover dedupe, salary maths, skill merging, confidence rules, the number checker and API backoff and caching. Integration tests run the real graph with a fake LLM and a fake jobs API. They cover the pause and resume, the second pause, the broaden loop, more than 200 postings, no salary, an invented number, API down, an unsupported country and an LLM outage.

## How the numbers are produced

| Item | Rule |
|---|---|
| Enough postings | at least **30** relevant postings after dedupe, else broaden (max 2 retries) |
| Retry 1 / 2 | add title variants and widen dates to 60 days / widen the location (Adzuna: to the state or country; Himalayas: also include jobs open worldwide) and dates to 90 days. Every step is stated in the brief |
| Dedupe | by posting ID, then by company + title + location |
| Salary | only employer-stated pay (predicted pay is ignored); midpoint of min and max; the stated period is used (hourly x2080, monthly x12), or inferred from size when a source gives none; **salaries in a different currency are excluded, never converted**; implausible values removed; IQR outliers removed when at least 8 values; **no band if fewer than 5 usable salaries**; disclosure rate always shown |
| Currency | one reporting currency per brief (the country's); salaries quoted in other currencies are counted and excluded; a different requested currency is noted as a limitation |
| Skills | counted **once per posting**; variants merged with an alias map (`Postgres` = `PostgreSQL`); a skill the model names but that is not in the posting text is dropped |
| Confidence | High: 30 or more supporting postings and consistent (for salary, the middle 50% is at most 40% of the median). Medium: 10 to 29, or mixed. Low: fewer than 10. **Skills from truncated snippets (Adzuna) never exceed Medium.** |
| Hiring outlook | points: relevant postings (150 or more: +2, 50 or more: +1), 20 or more distinct employers: +1, at least half the ads in the last 14 days: +1. 3 or more is Hard to fill, 1 to 2 is Competitive, 0 is Favourable. Called a **demand-based estimate** and never High confidence |

All thresholds are in [`src/config.py`](src/config.py).

## Edge cases

| Case | Behaviour |
|---|---|
| Vague request, for example "Engineer" | pause, 1 to 3 questions, resume on the same thread |
| Vague answer ("anything is fine") | asked only once; a default is chosen and recorded under assumptions |
| Few postings (niche role or small city) | broaden twice, then continue and say so in the brief; fewer than 3 gives an "insufficient data" brief |
| More than 200 postings | skill extraction split into parallel `Send` batches and merged |
| No or mixed salary data | predicted pay ignored; hourly and annual normalised; no band if under 5 usable values |
| Timeout, 429 or 5xx | timeouts, exponential backoff (and `Retry-After`), partial results kept; cache and replay mode |
| Unsupported country | stops cleanly with an explanatory brief |
| Malformed LLM output | retry, then the optional `FALLBACK_LLM_MODEL`, then a deterministic fallback (heuristic, keyword, template) |
| Model invents a number | `verify` blocks it, retries once, then uses a template |

## Known limitations

- **Remote-only, country-level data (Himalayas):** it has no city filter and lists remote roles, so a city request is answered at country level and the brief says so. Use Adzuna for city-level local jobs.
- **Sparse pay:** only about a fifth of postings state a salary, so bands often rest on a handful of ads; confidence tags and the disclosure rate show this.
- **Truncated text (Adzuna only):** skill counts are lower bounds and confidence is capped at Medium.
- **Demand, not supply:** postings do not measure candidate availability, so the outlook is a demand-based estimate.
- No currency conversion: other-currency salaries are excluded. Adzuna supports 19 countries; Himalayas accepts any ISO country code.
- The dedupe heuristics can merge two genuinely separate openings at the same company, title and location.
- The relevance filter is LLM-based and can be wrong on borderline titles. The reason it gave is stored in state.
- Remote or on-site is recorded but cannot be filtered through Adzuna.
- `MemorySaver` and `InMemoryStore` are in-process only. Use a SQLite or Postgres checkpointer and store for real deployments.

## Layout

```
src/  state.py graph.py models.py stats.py prompts.py config.py llm.py bob_llm.py render.py runner.py
      nodes/ intake.py search.py analysis.py brief.py     tools/ jobs.py himalayas.py adzuna.py http.py
tests/  cli.py  app.py  make_samples.py  samples/  WRITEUP.md
```

See [`WRITEUP.md`](WRITEUP.md) for the one-page design write-up.
