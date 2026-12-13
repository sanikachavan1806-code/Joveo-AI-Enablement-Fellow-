# Talent Market Scout Agent

An evidence-backed, human-in-the-loop AI agent built with **LangGraph + LangChain**, paired with a full **Market Scout Streamlit UI** and **JD-Tailored Resume Builder**. Give it a hiring request (*"Data Analyst, Bangalore"* or *"Engineer, Texas"*) and it returns a structured market brief—how many jobs are open, what they pay, which skills employers want, and a demand-based hiring outlook—where every number traces back to real job postings.

> **Core design principle:** the LLM understands messy text, asks clarifying questions, chooses tool calls, extracts skills, and writes prose. **Python computes every count, percentile, and salary calculation**, and a `verify` node blocks any number in the brief that is not in the computed statistics.

---

## Problem Statement

Every hiring campaign starts with the same questions from clients and hiring managers:
- *How competitive is this role in this location?*
- *What salary band should we offer?*
- *Which skills should the job description lead with?*

Today, customer success managers (CSMs), recruiters, and talent teams answer these manually by browsing multiple job boards—taking hours per role, relying on intuition rather than traceable evidence, and leaving candidates with generic resumes that don't match live market JDs.

## Solution

**Talent Market Scout Agent** automates market intelligence end-to-end with **human-in-the-loop control**:
1. **Clarifies ambiguity** before wasting API calls (`interrupt()` + `Command(resume=...)`).
2. **Scouts real job postings** via tool calling (`@tool search_jobs`), deduplicates them, and filters for relevance (broadening up to 2x if needed).
3. **Analyzes at scale** using LangGraph's `Send` API for parallel skill extraction and deterministic Python statistics (`src/stats.py`).
4. **Delivers a verified Market Brief** (`JSON` + `Markdown`) alongside a **full interactive UI** (`app.py`) for exploring evidence jobs, running recruiter Labs tools, and tailoring resumes to specific job postings.

---

## Key Features

### 1. LangGraph Human-in-the-Loop Agent
- **Pause 1 (`clarify`)**: Detects vague requests (e.g., *"Engineer, Texas"*) and pauses with 1–3 targeted questions, resuming on the same `thread_id`.
- **Pause 2 (`approve_plan`)**: Optional pre-fetch review to edit job titles, location, and date range before spending API quota.
- **Broaden Retry Loop**: Automatically widens title variants/date windows/location (up to 2 retries) when fewer than 30 relevant postings are found.
- **Parallel Batch Analysis**: Fans out skill extraction across batches via LangGraph's `Send` API and merges via reducers.
- **Hallucination Guard (`verify`)**: Extracts every number from the written brief and checks it against computed stats, retrying or falling back to a deterministic template if any figure is untraceable.
- **Long-Term Memory (`InMemoryStore`)**: Remembers user preferences (currency, seniority) across runs.

### 2. Market Scout Web UI (`app.py`)
- **🏠 Home & Quick Scout**: Search bar with `Work mode` (`Any`, `Remote`, `Hybrid`, `On-site`) and `Currency` (`INR`, `USD`, `GBP`) selectors, `Try:` chips, category shortcuts, and recent brief quick-open.
- **🤖 Assistant**: Live LangGraph pause/resume UI with quick-reply chips (`💻 Software`, `🏗️ Civil`, `🔧 Mechanical`) and **Ask Scout** Q&A grounded in the active brief.
- **📊 Brief**: Outlook banner (`Favourable` / `Competitive` / `Hard to fill`), Demand / Salary Band (`P25`–`Median`–`P75` range bar) / Top Skills cards with confidence tags, copy-ready job ad opening, and `JSON`/`Markdown` exports.
- **💼 Jobs Ledger**: Filterable (`All`, `Remote`, `Hybrid`, `On-site`, `Salary stated`, `Shortlisted`), sortable list of real postings with direct links and one-click **✨ Tailor Resume & Apply**.
- **📄 Resume Builder & JD Scanner (Rexume Mode)**: Upload a resume (`PDF`, `DOCX`, `TXT`, `MD`) or paste text, scan it against any job posting or active brief for **ATS Match Score** & missing skills, auto-inject missing skills, preview the score boost, download `.md`/`.txt`, and click **🚀 Apply Now on Posting**.
- **📈 Insights & ✨ Labs**: Monthly posting trends, pay disclosure charts, hiring funnel, **Job Ad Health Check**, **Salary What-If** slider, **City Battle**, **Boolean Search Builder**, **Proof Trail**, and **Honesty Meter**.
- **🌓 Light & Dark Themes**: Accessible color system with instant theme switching.

---

## Why It's a Strong Market Fit (Plus Points)

- **Zero Invented Numbers**: Predicted salaries are never mixed into bands; every statistic links to real posting IDs and URLs in `evidence`.
- **Keyless Out-of-the-Box Default**: Runs immediately with [Himalayas](https://himalayas.app/api) (free public API, no key required) and supports city-level [Adzuna](https://www.adzuna.com) (`JOBS_SOURCE=adzuna`).
- **Dual Value (Recruiters + Candidates)**: Serves CSMs/recruiters with market briefs, boolean builders, and ad health checks—and serves candidates with Naukri-style JD-tailored resume optimization before applying.
- **Provider-Agnostic LLM Layer**: Supports OpenAI, Anthropic, Gemini, Groq, and IBM Bob CLI with structured output validation, repair retries, and fallback models.
- **Production-Minded Engineering**: Replay/cache mode (`JOBS_MODE=replay`), exponential backoff on `429`/`5xx`, typed Pydantic schemas, and **58 passing unit & integration tests**.

---

## Tech Stack

| Layer | Technology | Purpose |
|---|---|---|
| **Agent Orchestration** | `LangGraph` (`StateGraph`, `MemorySaver`, `InMemoryStore`, `Send`, `interrupt`/`Command`) | Stateful workflow, conditional routing, HITL pauses, parallel fan-out |
| **LLM Integration** | `LangChain` (`@tool`, `with_structured_output`), OpenAI / Anthropic / Gemini / Groq / IBM Bob | Intent assessment, tool calling, relevance & skill extraction, brief prose |
| **Data & Validation** | `Pydantic v2`, `Python` (`src/stats.py`) | Strict schemas, deterministic math, IQR outlier removal, confidence scoring |
| **Web UI** | `Streamlit`, custom Light/Dark CSS Grid (`src/ui_theme.py`), `Pandas` | 12-screen interactive Market Scout & Resume Builder UI |
| **Resume Parsing** | `pypdf`, `python-docx` | PDF, DOCX, TXT, and MD resume ingestion & ATS JD scanning |
| **Jobs Data** | `Himalayas API` (default, keyless), `Adzuna API` (optional, city-level) | Real-time job postings with disk cache & replay mode |
| **Testing** | `pytest` (58 unit & integration tests) | Deterministic verification with fake LLM & fake jobs API |

---

## Architecture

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
    finalize --> UI["Market Scout UI<br/>Brief · Jobs · Insights · Labs · Resume Builder"]
```

Routing decisions are **conditional edges** in [`src/graph.py`](src/graph.py), not hidden inside prompts:
`route_after_assess`, `route_after_plan`, `route_after_filter`, and `route_after_verify`.

---

## Requirement Coverage

| Requirement | Where |
|---|---|
| Typed `StateGraph`, every field commented | [`src/state.py`](src/state.py) |
| Pause 1 with `interrupt()` and `Command(resume=...)`, `MemorySaver`, same `thread_id` | `clarify` in [`src/nodes/intake.py`](src/nodes/intake.py), [`src/runner.py`](src/runner.py) |
| Pause 2: approve or edit the search plan before API calls are spent | `approve_plan` in [`src/nodes/search.py`](src/nodes/search.py) |
| Tool calling: `@tool search_jobs` bound to the model | [`src/tools/jobs.py`](src/tools/jobs.py), [`himalayas.py`](src/tools/himalayas.py), [`adzuna.py`](src/tools/adzuna.py) |
| Broaden loop, max 2 retries, each logged | `broaden` + `route_after_filter` |
| Parallel batches with the `Send` API | `fan_out_skills` / `extract_skills` in [`src/nodes/analysis.py`](src/nodes/analysis.py) |
| Pydantic structured output, retry and optional fallback model | [`src/models.py`](src/models.py), [`src/llm.py`](src/llm.py) |
| Evidence ledger (posting IDs and links per insight) | `evidence_ids` on every insight, ledger table in Markdown |
| Number checker (`verify`) | `verify` + `check_text` in [`src/nodes/brief.py`](src/nodes/brief.py) |
| Honest salary engine & rule-based confidence | `salary_stats` & `confidence_for` in [`src/stats.py`](src/stats.py) |
| Cache and replay mode | `JOBS_MODE=replay` ([`src/tools/http.py`](src/tools/http.py)) |
| Long-term memory (LangGraph Store) | currency and seniority remembered per `user_id` |
| Interactive Web UI + JD Resume Builder | [`app.py`](app.py), [`src/resume_builder.py`](src/resume_builder.py) |

---

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then fill in your LLM key
```

You need:
- An **LLM**. Supports `openai`, `groq`, `anthropic`, `google`, or **IBM Bob** (`LLM_PROVIDER=bob`): set `LLM_PROVIDER`, the API key, and `LLM_MODEL` in `.env`.
- **Jobs data: no key needed.** The default source is Himalayas. To use Adzuna instead, set `JOBS_SOURCE=adzuna` plus `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` (<https://developer.adzuna.com/>).

### Data Sources

| | Himalayas (default) | Adzuna (optional) |
|---|---|---|
| Key | none (optional free key for higher limits) | free app id + key |
| Jobs | **remote** jobs, filtered by country eligibility | local and remote, 19 countries, city filter |
| Posting text | full description | truncated snippet |
| Salary | stated by employer, with **currency and period** | min/max plus a "predicted" flag |
| Location | country level only | city level |

---

## Run

```bash
streamlit run app.py                                    # full web UI (Market Scout + Resume Builder)
python cli.py "Data Analyst, Bangalore"                 # clear: goes straight through
python cli.py "Engineer, Texas"                         # ambiguous: pauses and asks 1-3 questions
python cli.py "Data Analyst, Bangalore" --approve-plan  # second pause: edit the plan first
python make_samples.py                                  # regenerate the two sample runs
```

Replay mode (no network, uses disk cache): `JOBS_MODE=replay python cli.py "Data Analyst, Bangalore"`.

---

## Tests

```bash
pytest          # 58 tests, no network and no API keys needed
```

Covers dedupe, salary math, skill merging, confidence rules, number verification, API backoff/caching, UI helpers, Resume Builder JD scanning/enhancement, and full graph integration runs (pause/resume, plan approval, broaden loop, >200 postings, missing salary, invented numbers, API/LLM outages).

---

## How the Numbers Are Produced

| Item | Rule |
|---|---|
| Enough postings | at least **30** relevant postings after dedupe, else broaden (max 2 retries) |
| Dedupe | by posting ID, then by company + title + location |
| Salary | only employer-stated pay (predicted pay ignored); hourly x2080, monthly x12; **different currencies excluded, never converted**; IQR outliers removed (>=8 values); **no band if <5 usable salaries** |
| Skills | counted **once per posting**; variants merged (`Postgres` = `PostgreSQL`); hallucinated skills not in text are dropped |
| Confidence | High: >=30 postings and consistent. Medium: 10–29 or mixed. Low: <10. **Snippet skills (Adzuna) capped at Medium.** |
| Hiring outlook | points from relevant volume, distinct employers, and 14-day freshness (`Hard to fill`, `Competitive`, `Favourable`). Demand-based estimate only. |

All thresholds are in [`src/config.py`](src/config.py).

---

## Known Limitations

- **Remote-only, country-level data (Himalayas):** no city filter; city requests are answered at country level unless `JOBS_SOURCE=adzuna` is used.
- **Sparse pay:** only ~14–22% of postings state a salary; cross-currency conversion is avoided.
- **Demand, not supply:** postings do not measure candidate availability.
- **In-memory persistence:** `MemorySaver` and `InMemoryStore` are in-process only; use SQLite/Postgres for production persistence.

---

## Layout

```text
src/
  state.py graph.py models.py stats.py prompts.py config.py llm.py bob_llm.py render.py runner.py
  ui_theme.py ui_data.py resume_builder.py
  nodes/ intake.py search.py analysis.py brief.py
  tools/ jobs.py himalayas.py adzuna.py http.py
tests/  cli.py  app.py  make_samples.py  samples/  WRITEUP.md
```

See [`WRITEUP.md`](WRITEUP.md) for the detailed 1-page architecture and failure-mode write-up.
