"""Bob Shell wrapper tests: the `bob` CLI is mocked, so no key or network is needed."""
import json
import subprocess

import pytest
from langchain_core.messages import HumanMessage, SystemMessage

import src.bob_llm as bob
from src.models import Judgement, RelevanceBatch
from src.tools.adzuna import search_jobs


def fake_run(reply, status="success", code=0, record=None):
    def run(cmd, **kw):
        if record is not None:
            record.append((cmd, kw))
        out = json.dumps({"type": "result", "status": status, "last_message": reply, "stats": {}})
        return subprocess.CompletedProcess(cmd, code, stdout=out, stderr="")
    return run


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("BOB_API_KEY", "k")
    monkeypatch.setattr(bob.shutil, "which", lambda c: "/usr/bin/bob")


def test_plain_call_uses_json_format_and_blank_workspace(monkeypatch):
    rec = []
    monkeypatch.setattr(bob.subprocess, "run", fake_run("hello", record=rec))
    out = bob.BobShellChat().invoke([HumanMessage(content="hi")])
    cmd, kw = rec[0]
    assert out.content == "hello" and cmd[:4] == ["bob", "run", "--format", "json"]
    assert "--disable-mcp" in cmd and "hi" in kw["input"] and "BOB_API_KEY" in kw["env"]


def test_structured_output_parses_fenced_json_and_validates(monkeypatch):
    reply = 'Sure!\n```json\n{"judgements":[{"id":"1","relevant":true,"reason":"ok"}]}\n```'
    monkeypatch.setattr(bob.subprocess, "run", fake_run(reply))
    out = bob.BobShellChat().with_structured_output(RelevanceBatch).invoke([HumanMessage(content="x")])
    assert out.judgements == [Judgement(id="1", relevant=True, reason="ok")]


def test_structured_output_self_repairs_once_then_fails(monkeypatch):
    replies = iter(["not json", '{"judgements": []}'])
    monkeypatch.setattr(bob.subprocess, "run", lambda cmd, **kw: fake_run(next(replies))(cmd, **kw))
    out = bob.BobShellChat().with_structured_output(RelevanceBatch).invoke([HumanMessage(content="x")])
    assert out.judgements == []
    monkeypatch.setattr(bob.subprocess, "run", fake_run("garbage"))
    with pytest.raises(ValueError):
        bob.BobShellChat().with_structured_output(RelevanceBatch).invoke([HumanMessage(content="x")])


def test_bind_tools_returns_tool_calls_and_ignores_unknown_tools(monkeypatch):
    reply = json.dumps({"tool_calls": [{"name": "search_jobs", "args": {"title": "x", "page": 2}},
                                       {"name": "rm_rf", "args": {}}]})
    monkeypatch.setattr(bob.subprocess, "run", fake_run(reply))
    ai = bob.BobShellChat().bind_tools([search_jobs]).invoke([SystemMessage(content="s"), HumanMessage(content="go")])
    assert [c["name"] for c in ai.tool_calls] == ["search_jobs"] and ai.tool_calls[0]["args"]["page"] == 2
    monkeypatch.setattr(bob.subprocess, "run", fake_run('{"tool_calls": []}'))
    assert bob.BobShellChat().bind_tools([search_jobs]).invoke([HumanMessage(content="go")]).tool_calls == []


def test_errors_are_clear(monkeypatch):
    monkeypatch.delenv("BOB_API_KEY")
    with pytest.raises(bob.BobError, match="BOB_API_KEY"):
        bob.BobShellChat().invoke([HumanMessage(content="x")])
    monkeypatch.setenv("BOB_API_KEY", "k")
    monkeypatch.setattr(bob.subprocess, "run", fake_run("quota", status="error"))
    with pytest.raises(bob.BobError, match="failed"):
        bob.BobShellChat().invoke([HumanMessage(content="x")])
    monkeypatch.setattr(bob.shutil, "which", lambda c: None)
    with pytest.raises(bob.BobError, match="not found"):
        bob.BobShellChat().invoke([HumanMessage(content="x")])


def test_factory_selects_bob_by_default(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    from src.llm import get_llm
    assert isinstance(get_llm(), bob.BobShellChat)
