# Write-up: Talent Market Scout Agent

## 1. Problem Statement
Hiring campaigns start with the same questions from clients and hiring managers: *How competitive is this role in this location? What should we pay? Which skills should the job description lead with?* Today, customer success managers and recruiters answer these manually across multiple job boards—a slow process that takes hours per role and rarely produces traceable, auditable evidence.

## 2. Solution & Key Features
**Talent Market Scout Agent** is an evidence-backed, human-in-the-loop AI agent built with **LangGraph** and **LangChain**, paired with a full **Market Scout Streamlit UI** ([`app.py`](app.py)). Given a hiring request (e.g., *"Data Analyst, Bangalore"* or *"Engineer, Texas"*), it clarifies ambiguity when needed, scouts real job postings, removes duplicates, computes statistics deterministically in Python, and produces a structured **Market Brief** (`JSON` + `Markdown`) where every number traces back to real job ads.

### Core Features
- **Human-in-the-Loop Clarification & Plan Approval**: Pauses automatically when a request is ambiguous (`clarify`) or before spending API quota (`approve_plan`), resuming cleanly on the same `thread_id`.
- **Evidence-Backed Market Brief (`📊 Brief`)**: Hiring outlook (`Favourable` / `Competitive` / `Hard to fill`), demand volume, employer-stated salary band (`P25` / `Median` / `P75` with disclosure rate), top skills with confidence tags (`High` / `Medium` / `Low`), copy-ready job ad opening, and exportable `brief.json` / `brief.md`.
- **Job Postings Ledger (`💼 Jobs`)**: Filterable (`All`, `Remote`, `Hybrid`, `On-site`, `Salary stated`, `Shortlisted`), sortable list of real postings with direct links and one-click **✨ Tailor Resume & Apply**.
- **Resume Builder & JD Scanner (`📄 Resume` / Rexume Mode)**: Upload a resume (`PDF`, `DOCX`, `TXT`, `MD`) or paste text, scan it against a specific job posting or active brief for ATS match score & missing skills, auto-inject missing skills, preview the score boost, download `.md`/`.txt`, and click **🚀 Apply Now on Posting**.
- **Market Insights & Recruiter Labs (`📈 Insights`, `✨ Labs`)**: Monthly posting trends, pay disclosure charts, hiring funnel, **Job Ad Health Check**, **Salary What-If** slider, **City Battle**, **Boolean Search Builder**, **Proof Trail**, **Honesty Meter**, and **Ask Scout** Q&A.
- **Light & Dark Themes + Long-Term Memory**: Full Light/Dark mode toggle (`🌓`) and `InMemoryStore` user preferences (currency, broadening thresholds).

## 3. Architecture
A LangGraph `StateGraph` ([`src/graph.py`](src/graph.py)) over a typed `AgentState` ([`src/state.py`](src/state.py)). Each node has a single responsibility:
`intake` → `assess_request` → (`clarify` → `resolve_answers`) → `plan_search` → (`approve_plan`) → `fetch_postings` → `filter_postings` → (`broaden`, max 2 retries) → `prepare_analysis` → `extract_skills` (parallel via `Send`) → `compute_stats` → `write_brief` → `verify` → `finalize`.

**Design principle: split the work by who is good at it.**
- **LLM (`src/llm.py`)**: Understands messy requests, chooses tool calls (`@tool` `search_jobs`), filters relevance, extracts skills, and writes prose via Pydantic structured outputs.
- **Python (`src/stats.py`)**: Computes *every* numeric metric—deduplication, percentiles, hourly/monthly-to-annual salary normalization, skill counts (merging variants like `Postgres`/`PostgreSQL`), confidence tags, and outlook score.

**Routing & Safeguards:**
- **Conditional edges**: `route_after_assess` (clear vs. clarify), `route_after_plan` (approve vs. fetch vs. unsupported), `route_after_filter` (broaden max 2x vs. analyse vs. finalize), and `route_after_verify` (rewrite once vs. template fallback).
- **`verify` hallucination guard**: Extracts every number from the generated brief and verifies it exists in computed statistics before finalizing.
- **Reducers**: Parallel `Send` branches (`extract_skills`) write to list-concatenation reducers (`skill_batches`, `run_log`, `assumptions`) for safe fan-in.

## 4. Human-in-the-Loop
- **Pause 1 (`clarify` in [`src/nodes/intake.py`](src/nodes/intake.py))**: `assess_request` sets `is_clear`. Ambiguous requests route to `clarify`, which calls `interrupt({questions})` as its **first statement** (because LangGraph re-runs the node from the top on resume). The caller receives `__interrupt__`, collects answers (with quick-reply chips in the UI), and resumes via `Command(resume=answers)` on the same `thread_id` backed by `MemorySaver`. We ask at most once; vague answers fall back to a documented default.
- **Pause 2 (`approve_plan` in [`src/nodes/search.py`](src/nodes/search.py))**: Optional pre-fetch review letting the user edit job titles, location, and date window before any API calls run.

## 5. Plus Points & Differentiators
- **Zero Invented Numbers**: Predicted salaries are never mixed into bands; every figure traces to real posting IDs and URLs in `evidence`.
- **Keyless Default + Optional Local Feed**: Works out of the box with Himalayas' public API (no jobs key required) and supports city-level Adzuna (`JOBS_SOURCE=adzuna`).
- **Multi-Provider LLM Layer**: Supports OpenAI, Anthropic, Gemini, Groq, and IBM Bob CLI with JSON-in-prompt repair/retry fallback.
- **End-to-End Candidate & Recruiter Utility**: Combines market intelligence (`Brief`, `Insights`, `Labs`) with Naukri-style JD-tailored resume building (`📄 Resume`) in one unified UI, backed by **58 passing unit and integration tests** (`pytest`).

## 6. Failure Modes (Honest Assessment)
- **Skill text truncation**: Long job descriptions are truncated to keep prompts bounded, and snippet feeds (Adzuna) cap skill confidence at `Medium`—skill counts are lower bounds.
- **Remote vs. city-level feed**: Himalayas lists remote jobs by country eligibility, so city queries (e.g., *"Bangalore"*) reflect remote roles open in that country unless `JOBS_SOURCE=adzuna` is enabled.
- **Sparse pay disclosure**: Only ~14–22% of postings state pay; cross-currency conversion is avoided rather than inventing exchange rates.
- **Demand ≠ supply**: Hiring outlook reflects posting volume, employer spread, and ad freshness—not candidate supply.
- **Plausibility vs. semantic number check**: `verify` confirms numbers exist in computed stats, not that a number sits beside the right label.
- **In-memory persistence**: `MemorySaver` and `InMemoryStore` do not persist across server restarts.

## 7. What's Next
1. Combine Himalayas (remote) and Adzuna (city-level) side-by-side in a single run for local vs. remote benchmarking.
2. Benchmark relevance filtering and skill extraction against a hand-labelled dataset to calibrate confidence thresholds.
3. Upgrade `verify` from number-existence checking to semantic label-value verification.
4. Persist checkpoints and user preferences in SQLite/Postgres and add LangSmith tracing for production observability.
