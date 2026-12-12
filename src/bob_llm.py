"""LangChain chat model backed by IBM Bob Shell (`bob run`), authenticated with BOB_API_KEY.

Bob exposes API keys through Bob Shell, not through a chat-completions endpoint, so this wrapper:
  * runs `bob run --format json` headless in an empty temp workspace (no files to touch),
  * tells Bob to answer with plain text / JSON only and not to use tools,
  * emulates `with_structured_output` (JSON schema in the prompt + Pydantic validation),
  * emulates `bind_tools` (the model replies with a JSON tool-call object that we turn into AIMessage.tool_calls).
The agent code is unchanged: it still calls with_structured_output() and bind_tools() like any other provider.
"""
import json
import os
import shutil
import subprocess
import tempfile
import threading
import uuid
from typing import Any, Optional

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable, RunnableLambda
from langchain_core.utils.function_calling import convert_to_openai_tool
from pydantic import BaseModel

_NO_TOOLS = ("You are used as a plain text-generation API. Do NOT use any tools, do NOT read or write files, "
             "do NOT run commands. Reply with the answer only, no preamble.")
_SLOTS = threading.BoundedSemaphore(int(os.getenv("BOB_MAX_CONCURRENCY", "3")))   # parallel Send workers share this


class BobError(RuntimeError):
    """Bob Shell could not be run or returned an error."""


def _render(messages: list[BaseMessage]) -> str:
    parts = []
    for m in messages:
        if isinstance(m, SystemMessage):
            parts.append(f"[SYSTEM]\n{m.content}")
        elif isinstance(m, HumanMessage):
            parts.append(f"[USER]\n{m.content}")
        elif isinstance(m, ToolMessage):
            parts.append(f"[TOOL RESULT {m.tool_call_id}]\n{m.content}")
        elif isinstance(m, AIMessage):
            calls = json.dumps([{"name": c["name"], "args": c["args"]} for c in m.tool_calls]) if m.tool_calls else ""
            parts.append(f"[ASSISTANT]\n{m.content or ''}{calls}")
        else:
            parts.append(str(m.content))
    return "\n\n".join(parts)


def _parse_cli_output(out: str) -> str:
    """`bob run --format json` prints one JSON object; tolerate log lines around it."""
    candidates = [out.strip()] + [l for l in reversed(out.splitlines()) if l.strip().startswith("{")]
    for c in candidates:
        try:
            obj = json.loads(c)
        except ValueError:
            continue
        if isinstance(obj, dict) and "last_message" in obj:
            if obj.get("status") == "error":
                raise BobError(f"Bob run failed: {str(obj.get('last_message'))[:300]}")
            return str(obj["last_message"])
    raise BobError("Could not read Bob Shell output (is BOB_API_KEY valid?)")


def extract_json(text: str) -> Any:
    """First JSON object/array in a model reply (handles ```json fences and surrounding prose)."""
    text = (text or "").replace("```json", "```").strip()
    dec = json.JSONDecoder()
    for i, ch in enumerate(text):
        if ch in "{[":
            try:
                return dec.raw_decode(text[i:])[0]
            except ValueError:
                continue
    raise ValueError("no JSON found in model reply")


class BobShellChat(BaseChatModel):
    """Chat model that delegates to `bob run`. Needs the Bob CLI installed and BOB_API_KEY set."""
    cli: str = os.getenv("BOB_CLI", "bob")
    timeout: int = int(os.getenv("BOB_TIMEOUT", "180"))
    max_cost: Optional[float] = None       # optional --max-cost per call
    team_id: Optional[str] = os.getenv("BOB_TEAM_ID")   # only for 'general' (non-Inference) keys

    @property
    def _llm_type(self) -> str:
        return "bob-shell"

    def _call_bob(self, prompt: str) -> str:
        if not os.getenv("BOB_API_KEY"):
            raise BobError("BOB_API_KEY is not set (create an Inference key at https://bob.ibm.com)")
        if shutil.which(self.cli) is None:
            raise BobError(f"Bob CLI '{self.cli}' not found; install Bob Shell first")
        with tempfile.TemporaryDirectory(prefix="bob_ws_") as ws:
            cmd = [self.cli, "run", "--format", "json", "--workspace", ws, "--trust", "--accept-license",
                   "--disable-mcp", "--disable-subagents", "--max-turns", "3"]
            if self.max_cost:
                cmd += ["--max-cost", str(self.max_cost)]
            if self.team_id:
                cmd += ["--team-id", self.team_id]
            with _SLOTS:
                try:
                    proc = subprocess.run(cmd, input=f"{_NO_TOOLS}\n\n{prompt}", capture_output=True, text=True,
                                          timeout=self.timeout, cwd=ws, env=os.environ.copy())
                except subprocess.TimeoutExpired as exc:
                    raise BobError(f"Bob run timed out after {self.timeout}s") from exc
        if proc.returncode != 0 and not proc.stdout.strip():
            raise BobError(f"Bob run exited {proc.returncode}: {proc.stderr.strip()[:300]}")
        return _parse_cli_output(proc.stdout)

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        text = self._call_bob(_render(messages))
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])

    # ------------------------------------------------------------ structured output
    def with_structured_output(self, schema: type[BaseModel], **kwargs) -> Runnable:
        spec = json.dumps(schema.model_json_schema())

        def run(messages) -> BaseModel:
            msgs = list(messages) + [HumanMessage(content=(
                "Reply with ONE JSON object only (no markdown, no commentary) that validates against this JSON "
                f"Schema:\n{spec}"))]
            last_err = ""
            for _ in range(2):                         # one self-repair attempt with the validation error
                reply = self.invoke(msgs).content
                try:
                    return schema.model_validate(extract_json(reply))
                except Exception as exc:
                    last_err = str(exc)[:400]
                    msgs = msgs + [AIMessage(content=reply), HumanMessage(
                        content=f"That was invalid ({last_err}). Reply again with ONLY the corrected JSON object.")]
            raise ValueError(f"Bob reply did not match {schema.__name__}: {last_err}")

        return RunnableLambda(run)

    # ------------------------------------------------------------------ tool calling
    def bind_tools(self, tools, **kwargs) -> Runnable:
        specs = [convert_to_openai_tool(t)["function"] for t in tools]
        names = {s["name"] for s in specs}
        instructions = (
            "You can call these tools:\n" + json.dumps(specs) + "\n\n"
            'To call tools reply with ONLY this JSON: {"tool_calls":[{"name":"<tool>","args":{...}}]} '
            "(you may list several calls). When you are finished and need no more tool calls, reply with ONLY "
            '{"tool_calls":[]}. Never invent tool results.')

        def run(messages) -> AIMessage:
            reply = self.invoke([SystemMessage(content=instructions)] + list(messages)).content
            try:
                obj = extract_json(reply)
                calls = obj.get("tool_calls", []) if isinstance(obj, dict) else []
            except ValueError:
                calls = []
            good = [{"name": c["name"], "args": c.get("args") or {}, "id": f"call_{uuid.uuid4().hex[:8]}",
                     "type": "tool_call"} for c in calls if isinstance(c, dict) and c.get("name") in names]
            return AIMessage(content="" if good else reply, tool_calls=good)

        return RunnableLambda(run)
