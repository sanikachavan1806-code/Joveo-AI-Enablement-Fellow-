"""Shared run helpers used by the CLI, the Streamlit UI and the sample generator."""
import json
import os
import uuid
from typing import Callable, Optional

from langgraph.types import Command

from src.graph import build_graph


def new_thread() -> dict:
    return {"configurable": {"thread_id": str(uuid.uuid4())}}


def start(app, request: str, thread: dict, *, plan_approval: bool = False, user_id: str = "default",
          **details) -> dict:
    """Run until the graph finishes or pauses. Returns the invoke() result (may contain '__interrupt__')."""
    return app.invoke({"raw_request": request, "require_plan_approval": plan_approval,
                       "user_id": user_id, **{k: v for k, v in details.items() if v}}, thread)


def resume(app, thread: dict, value) -> dict:
    """Resume a paused thread: Command(resume=...) feeds `value` to the interrupt() that paused it."""
    return app.invoke(Command(resume=value), thread)


def pending(result: dict) -> Optional[dict]:
    """Payload of the pending interrupt, or None if the run finished."""
    intr = result.get("__interrupt__")
    return intr[0].value if intr else None


def drive(app, request: str, ask: Callable[[dict], object], *, plan_approval: bool = False,
          thread: Optional[dict] = None, **details) -> tuple[dict, list[dict]]:
    """Run to completion, answering each pause with ask(payload). Returns (final state, pauses seen)."""
    thread = thread or new_thread()
    result, pauses = start(app, request, thread, plan_approval=plan_approval, **details), []
    while (p := pending(result)) is not None:
        pauses.append(p)
        result = resume(app, thread, ask(p))
    return result, pauses


def save_outputs(result: dict, folder: str, pauses: list[dict]) -> None:
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "brief.json"), "w", encoding="utf-8") as f:
        json.dump(result["brief"], f, indent=2, ensure_ascii=False)
    with open(os.path.join(folder, "brief.md"), "w", encoding="utf-8") as f:
        f.write(result["brief_md"])
    with open(os.path.join(folder, "questions.json"), "w", encoding="utf-8") as f:
        json.dump([{"pause": p.get("type"), "questions": p.get("questions"),
                    "answers": result.get("answers")} for p in pauses if p.get("type") == "clarify"],
                  f, indent=2, ensure_ascii=False)
    with open(os.path.join(folder, "run_log.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(result.get("run_log", [])))
