"""Command-line interface.

  python cli.py "Data Analyst, Bangalore"
  python cli.py "Engineer, Texas" --approve-plan --save samples/ambiguous_engineer_texas
"""
import argparse
import json
import sys

from src.graph import build_graph
from src.runner import drive, save_outputs


def ask(payload: dict):
    if payload["type"] == "clarify":
        print("\nThe agent needs a little more information:")
        answers = []
        for i, q in enumerate(payload["questions"], 1):
            answers.append(input(f"  {i}. {q}\n     > ").strip())
        return answers
    print("\nProposed search plan:\n" + json.dumps(payload["plan"], indent=2))
    raw = input("Press Enter to approve, or type edits as JSON (titles, location, max_days_old): ").strip()
    if not raw:
        return True
    try:
        return json.loads(raw)
    except ValueError:
        print("Not valid JSON; approving the plan as drafted.")
        return True


def main() -> int:
    ap = argparse.ArgumentParser(description="Talent Market Scout Agent")
    ap.add_argument("request", help='e.g. "Data Analyst, Bangalore"')
    ap.add_argument("--approve-plan", action="store_true", help="pause to approve/edit the search plan")
    ap.add_argument("--currency"); ap.add_argument("--seniority"); ap.add_argument("--remote")
    ap.add_argument("--user-id", default="default")
    ap.add_argument("--save", help="folder to write brief.json, brief.md, questions.json, run_log.txt")
    ap.add_argument("--json", action="store_true", help="print the JSON brief instead of Markdown")
    a = ap.parse_args()

    result, pauses = drive(build_graph(), a.request, ask, plan_approval=a.approve_plan, user_id=a.user_id,
                           currency=a.currency, seniority=a.seniority, remote=a.remote)
    print("\n" + (json.dumps(result["brief"], indent=2) if a.json else result["brief_md"]))
    if a.save:
        save_outputs(result, a.save, pauses)
        print(f"\nSaved to {a.save}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
