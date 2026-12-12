# Sample runs

Generate the two required runs with real keys (`.env` filled in):

```bash
python make_samples.py
```

This creates:

| Folder | Request | Behaviour |
|---|---|---|
| `clear_data_analyst_bangalore/` | `Data Analyst, Bangalore` | goes straight through, no pause |
| `ambiguous_engineer_texas/` | `Engineer, Texas` | pauses, asks 1 to 3 questions, resumes with scripted answers |

Each folder contains `brief.json`, `brief.md`, `questions.json` (what the agent asked and the answers given) and `run_log.txt` (node-by-node trace). Commit them after generating.
