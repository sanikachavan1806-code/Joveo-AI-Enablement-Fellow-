# Write-up: Talent Market Scout Agent

## 1. Problem Statement & Solution
Every hiring campaign begins with the same questions from clients and hiring leads: *How competitive is this role in this location? What salary band should we offer? Which skills should the job description lead with?* Answering these manually across job boards takes hours per role and rarely yields traceable evidence.

**Talent Market Scout Agent** is a human-in-the-loop **LangGraph + LangChain** agent paired with a **Market Scout Streamlit UI** ([`app.py`](app.py)). Given a hiring request (e.g., *"Data Analyst, Bangalore"* or *"Engineer, Texas"*), it clarifies ambiguity when needed, fetches real job postings, removes duplicates, computes all statistics deterministically in Python, and outputs an evidence-backed **Market Brief** (`JSON` + `Markdown`) where every number links back to real posting IDs and URLs.

---

## 2. Architecture

```mermaid
flowchart LR
    A([Start]) --> B[intake & assess_request]
    B -->|ambiguous| C["clarify: interrupt()"] --> D[resolve_answers] --> E[plan_search]
    B -->|clear| E
    E -->|optional| F["approve_plan: interrupt()"] --> G[fetch_postings]
    E -->|auto| G
    G --> H[filter_postings]
    H -->|< 30 & retries left| I[broaden] --> G
    H -->|>= 30 or retries used| J[prepare_analysis]
    J -->|Send x N| K[extract_skills] --> L[compute_stats] --> M[write_brief] --> N[verify]
    N -->|untraceable #| M
    N -->|verified| O([finalize])
```

### Design Principle: Split Work by Who Is Good at It
- **LLM ([`src/llm.py`](src/llm.py))**: Understands messy natural language, asks clarifying questions, decides `@tool search_jobs` calls, judges posting relevance, extracts skills, and writes narrative prose via Pydantic structured outputs.
- **Python ([`src/stats.py`](src/stats.py))**: Computes **every numeric metric**—two-stage deduplication (ID, then company+title+location), annual salary normalization (hourly ×2080, monthly ×12), IQR outlier filtering, percentiles (`P25`, `Median`, `P75`), skill counts (merging variants like `Postgres` = `PostgreSQL`), confidence tags, and the hiring outlook score.

### State Design (`AgentState` in [`src/state.py`](src/state.py))
- **Separation of raw vs. cleaned data**: `raw_postings`, `postings` (deduped & relevant), `skill_batches`, `stats`, and `brief` are stored separately so any stage can be replayed or inspected.
- **Safe parallel fan-out**: `prepare_analysis` fans out batches of postings via LangGraph's `Send` API to `extract_skills`. Fields written concurrently (`skill_batches`, `run_log`, `assumptions`) use `operator.add` list-concatenation reducers.
- **Honest volume tracking**: `api_total_matches` (what the API claims exists) is kept separate from `postings_fetched` and `postings_relevant`.

### Routing & Safeguards
- **Conditional edges, not prompt routing**: `route_after_assess`, `route_after_plan`, `route_after_filter` (max 2 `broaden` retries), and `route_after_verify` are explicit Python functions in [`src/graph.py`](src/graph.py).
- **Hallucination guard (`verify` in [`src/nodes/brief.py`](src/nodes/brief.py))**: Extracts every number from the generated brief and verifies it exists in computed statistics; if not, retries once and then falls back to a deterministic template.
- **Confidence & outlook thresholds ([`src/config.py`](src/config.py))**: `High` requires ≥30 supporting postings and consistent data (salary IQR ≤40% of median); `Medium` is 10–29 or mixed; `Low` is <10. Skills from truncated snippet feeds (Adzuna) are capped at `Medium`.

---

## 3. Human-in-the-Loop
- **Pause 1 — `clarify` ([`src/nodes/intake.py`](src/nodes/intake.py))**: `assess_request` uses structured output to set `is_clear`. Ambiguous requests route to `clarify`, which calls `interrupt({"type": "clarify", "questions": ...})` as its **very first statement**—critical because LangGraph re-executes the node from the top on resume, so no side-effecting or paid work may precede `interrupt()`. The caller receives `__interrupt__`, collects answers (with quick-reply chips like `💻 Software`, `🏗️ Civil`, `🔧 Mechanical` in the UI), and resumes via `Command(resume=answers)` on the same `thread_id` backed by `MemorySaver`. We ask at most once; vague answers fall back to a documented default in `run_notes.assumptions`.
- **Pause 2 — `approve_plan` ([`src/nodes/search.py`](src/nodes/search.py))**: Optional pre-fetch checkpoint allowing the user to edit search titles, location, and date window before any jobs API calls are spent.
- **Long-Term Memory (`InMemoryStore`)**: Remembers user preferences (`currency`, `seniority`) across threads by `user_id`.

---

## 4. Plus Points & Product Extensions
- **Zero Invented Numbers**: Predicted salaries are excluded; every insight carries `evidence_ids` linking to real posting URLs.
- **Keyless Default + Local Option**: Works out of the box with Himalayas' public API (no jobs key required) and supports city-level Adzuna (`JOBS_SOURCE=adzuna`).
- **Multi-Provider LLM Layer**: Supports OpenAI, Anthropic, Gemini, Groq, and IBM Bob CLI ([`src/bob_llm.py`](src/bob_llm.py)) with JSON-schema validation, repair retry, and optional `FALLBACK_LLM_MODEL`.
- **End-to-End Market Scout UI & Resume Builder (`app.py`, `src/resume_builder.py`)**: 12-screen Light/Dark UI featuring **Jobs** ledger, **Brief**, **Insights**, **Recruiter Labs** (Ad Health Check, Salary What-If, City Battle, Boolean Builder, Proof Trail), **Ask Scout** Q&A, and a **Naukri-style JD Resume Builder** (upload PDF/DOCX/TXT/MD, scan ATS match against any job posting, inject missing skills, download, and apply).
- **58 Passing Tests (`pytest`)**: Unit tests for stats/UI/resume logic and full graph integration tests with fake LLM/API covering pauses, broaden retries, >200 postings, missing salary, invented numbers, and outages.

---

## 5. Failure Modes (Honest Assessment)
1. **Skill text truncation**: Long descriptions are truncated to keep prompts bounded, and Adzuna returns snippets only (capped at `Medium`), so skill counts are lower bounds.
2. **Remote vs. city-level feed**: Himalayas filters remote jobs by country eligibility, so *"Bangalore"* reflects remote jobs open to India unless `JOBS_SOURCE=adzuna` is set.
3. **Sparse pay disclosure**: Only ~14–22% of postings state pay; cross-currency conversion is avoided rather than inventing exchange rates.
4. **Demand ≠ supply**: Outlook reflects posting volume, employer spread, and 14-day freshness—it cannot measure candidate supply.
5. **Plausibility vs. semantic verification**: `verify` confirms numbers exist in computed stats, not that each number sits beside its exact label.
6. **In-memory persistence**: `MemorySaver` and `InMemoryStore` do not survive server restarts.

---

## 6. What's Next
1. **Dual-source blending**: Query Himalayas (remote) and Adzuna (local) together to benchmark remote vs. on-site pay and demand.
2. **Offline evaluation set**: Benchmark relevance filtering and skill extraction against a hand-labelled dataset to calibrate thresholds.
3. **Semantic number verification**: Ensure `verify` binds each number to its metric label, not just existence.
4. **Production persistence & observability**: Swap `MemorySaver`/`InMemoryStore` for SQLite/Postgres and enable LangSmith tracing.
