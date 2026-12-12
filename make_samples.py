"""Generate the two required sample runs against the REAL APIs (needs .env keys).

  python make_samples.py

Writes samples/clear_data_analyst_bangalore/ and samples/ambiguous_engineer_texas/ with
brief.json, brief.md, questions.json and run_log.txt. Answers for the ambiguous run are scripted
below so the run is reproducible; edit them if you want to show different answers.
"""
from src.graph import build_graph
from src.runner import drive, save_outputs

RUNS = [
    ("samples/clear_data_analyst_bangalore", "Data Analyst, Bangalore", None),
    ("samples/ambiguous_engineer_texas", "Engineer, Texas",
     ["Software engineer", "The whole state of Texas"]),
]

for folder, request, scripted in RUNS:
    print(f"== {request}")
    def ask(payload, scripted=scripted):
        if payload["type"] == "clarify":
            print("   agent asked:", payload["questions"])
            ans = (scripted or [])[:len(payload["questions"])]
            ans += ["anything is fine"] * (len(payload["questions"]) - len(ans))
            print("   answered   :", ans)
            return ans
        return True
    result, pauses = drive(build_graph(), request, ask)
    save_outputs(result, folder, pauses)
    print("   status:", result["brief"]["status"], "->", folder)
