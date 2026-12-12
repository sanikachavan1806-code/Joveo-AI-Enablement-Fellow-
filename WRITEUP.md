# Write-up: Talent Market Scout Agent

## Architecture
A LangGraph `StateGraph` over a typed `AgentState` (every field commented in `src/state.py`). Nodes do one job each: `intake`, `assess_request`, `clarify`, `resolve_answers`, `plan_search`, `approve_plan`, `fetch_postings`, `filter_postings`, `broaden`, `prepare_analysis`, `extract_skills` (parallel), `compute_stats`, `write_brief`, `verify`, `finalize`.

**Design principle: split the work by who is good at it.** The LLM reads text, decides which tool calls to make, extracts skills and writes prose. **Python computes everything numeric** (`src/stats.py`): dedupe, percentiles, salary normalisation, skill counts, confidence tags and the outlook score. This is why every figure in a brief traces to real postings, and why the same data always gives the same confidence tag.

State design choices:
- State holds *raw* data (`raw_postings`), *cleaned* data (`postings`), *judgements* and *stats* separately, so each step can be inspected and replayed.
- Fields written by parallel branches (`skill_batches`, `run_log`, `assumptions`) use list-concatenation reducers. This is what makes the `Send` fan-out safe.
- `api_total_matches` (what Adzuna says exists) is kept apart from the number of postings actually fetched.

Routing is done with **conditional edges**, not prompts: clear or clarify, enough postings or broaden (max 2), verify ok or rewrite. Deterministic limits (a cap on tool calls per run, at most 2 retries, only one clarifying round) are enforced in code.

**Safeguards.** `verify` extracts every number from the written brief and checks it against the computed facts, retrying once and then using a deterministic template. Confidence rules: High needs 30 or more supporting postings and a consistent result; Medium is 10 to 29 or mixed; Low is under 10; skills from snippets are capped at Medium. I chose 30 because it matches the "enough postings" bar, and a 40% limit on the salary middle-50% width because wider bands are not safe to quote to a client. These were set by judgement and should be tuned on real runs.

## Human-in-the-loop
Pause 1 is in `clarify`. `assess_request` (LLM, structured output) sets `is_clear`; a conditional edge sends unclear requests to `clarify`, which calls `interrupt({questions})` as its **first statement**, because LangGraph re-runs the node from the top on resume, so nothing expensive or side-effecting may precede it. The caller receives the questions via `__interrupt__`, collects answers, and calls `invoke(Command(resume=answers), same_thread_config)`. The `MemorySaver` checkpoint restores state, `interrupt()` returns the answers, and `resolve_answers` merges them. We ask only once: a vague answer gets a stated default, recorded in run notes. Pause 2 (`approve_plan`, optional) lets the user edit titles, location and date window before any API quota is spent. A test checks that no fetch happens before either pause.

## Failure modes (honest)
- **Snippets, not full descriptions.** Adzuna truncates text, so skill counts are lower bounds and could miss skills that only appear later in the posting. Confidence is capped, but the ranking can still be biased towards skills mentioned early.
- **One source, sparse pay.** In some markets few postings state a salary, so the agent often (correctly) declines to give a band. Predicted salaries are excluded, which is safer but reduces coverage.
- **Demand is not supply.** The outlook is built from volume, employer count and posting age. It cannot see candidates, so it is a rough estimate. Its thresholds are my judgement, not calibrated against real time-to-hire data.
- **Relevance filter errors.** The LLM judge can mis-label borderline titles (for example "Analyst II"). Both too-strict and too-loose errors change every downstream number. The reason is stored, but I have not measured precision.
- **Number checker is a plausibility check.** It confirms a number exists somewhere in the facts, not that it sits next to the right label, so a swapped figure could pass. It also cannot check words such as "most" or "few".
- **Dedupe can over-merge** genuine duplicate-looking openings, and reposts under a new company string slip through.
- **Heuristics:** hourly detection (an "annual" figure under about USD 150 equivalent) uses fixed approximate exchange rates and could misread unusual currencies. Currency is never converted.
- **In-memory persistence.** `MemorySaver` and `InMemoryStore` do not survive a restart.
- **Not run on real APIs in this repo's first commit.** The code was tested with a fake LLM and fake jobs API (44 tests); sample runs must be generated with real keys using `make_samples.py`.

- **Bob as the LLM is a CLI wrapper.** Bob API keys authenticate Bob Shell, not a chat-completions endpoint, so each LLM call spawns `bob run`. It is slower than a direct API, structured output and tool calling are emulated with JSON-in-prompt (validated by Pydantic, with one repair attempt), and parallel batches are throttled by `BOB_MAX_CONCURRENCY`. Native tool-calling providers are supported by switching `LLM_PROVIDER`.

## What's next
1. Fetch full posting pages (where terms allow) or add a second source to get complete descriptions and better pay coverage.
2. Evaluate the relevance filter and skill extractor against a hand-labelled set, then calibrate the confidence and outlook thresholds on real briefs.
3. Check numbers semantically (a number must match its label), not only by existence.
4. Add currency conversion with dated rates, and a "what-if" card showing how many postings pay at or above a client's budget.
5. Durable checkpointer and store (SQLite or Postgres), deployment with a public link, and tracing (LangSmith).
6. Comparison across locations or time (week-over-week demand).
