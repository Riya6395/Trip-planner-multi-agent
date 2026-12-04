"""Behind-the-scenes trace of one plan run, for the UI: which agent ran when, what it read from and wrote
to the shared state, and every tool (MCP), remote agent (A2A) and LLM call it made.

Active only while a Recorder is set (the streaming API sets one per request); otherwise nothing is recorded.
"""

import json
import time
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

from langchain_core.callbacks import AsyncCallbackHandler
from pydantic import BaseModel

PREVIEW = 1500  # characters of prompts / outputs kept per call


@dataclass
class Recorder:
    started: float = field(default_factory=time.perf_counter)
    steps: list[dict] = field(default_factory=list)  # finished steps not yet sent
    calls: dict[str, list[dict]] = field(default_factory=dict)  # node -> calls made while it runs

    def ms(self) -> int:
        return round((time.perf_counter() - self.started) * 1000)

    def add_call(self, node: str | None, call: dict) -> None:
        self.calls.setdefault(node or "?", []).append(call)

    def drain(self) -> list[dict]:
        out, self.steps = self.steps, []
        return out


recorder: ContextVar[Recorder | None] = ContextVar("trace_recorder", default=None)
current_node: ContextVar[str | None] = ContextVar("trace_node", default=None)


def clip(text: str, n: int = PREVIEW) -> str:
    return text if len(text) <= n else text[:n] + f"… (+{len(text) - n} chars)"


def short(value: Any) -> str:
    """One-line summary of a state value or tool result for the inspector."""
    if isinstance(value, BaseModel):
        data = value.model_dump(mode="json", exclude_none=True)
        name = data.get("name") or data.get("flight_no") or data.get("city") or ""
        return f"{type(value).__name__}{f' ({name})' if name else ''}"
    if isinstance(value, list):
        return f"list of {len(value)}" + (f" {type(value[0]).__name__}" if value else "")
    if isinstance(value, dict):
        return "{" + ", ".join(f"{k}: {short(v)}" for k, v in list(value.items())[:6]) + "}"
    return clip(str(value), 120)


class ReadTracker(dict):
    """The state as the agent sees it; remembers which keys the agent actually read."""

    def __init__(self, data):
        super().__init__(data)
        self.read: list[str] = []

    def _note(self, key):
        if key not in self.read:
            self.read.append(key)

    def __getitem__(self, key):
        self._note(key)
        return super().__getitem__(key)

    def get(self, key, default=None):
        self._note(key)
        return super().get(key, default)


def step_record(
    node: str, status: str, start_ms: int, rec: Recorder, reads: list[str], update: dict | None
) -> dict:
    u = update or {}
    return {
        "node": node,
        "agent": node.removeprefix("revise_"),
        "status": status,
        "start_ms": start_ms,
        "duration_ms": rec.ms() - start_ms,
        "reads": reads,
        "writes": {k: short(v) for k, v in u.items() if k != "warnings"},
        "warnings": list(u.get("warnings", [])),
        "calls": rec.calls.pop(node, []),
    }


async def traced(kind: str, name: str, args: dict, call):
    """Run an awaitable tool / remote-agent call and record it against the current agent."""
    rec = recorder.get()
    if rec is None:
        return await call
    start = rec.ms()
    entry = {"kind": kind, "name": name, "args": args, "start_ms": start}
    try:
        result = await call
        rec.add_call(
            current_node.get(), entry | {"ms": rec.ms() - start, "ok": True, "result": short(result)}
        )
        return result
    except Exception as e:
        rec.add_call(
            current_node.get(),
            entry | {"ms": rec.ms() - start, "ok": False, "result": f"{type(e).__name__}: {e}"},
        )
        raise


class RecordingTools:
    """Wraps the MCP tool client so each call shows up in the trace."""

    def __init__(self, inner):
        self.inner = inner

    async def call(self, name: str, **args) -> dict:
        return await traced("mcp", name, args, self.inner.call(name, **args))

    async def specs(self) -> list[dict]:
        return await self.inner.specs()


class LLMTrace(AsyncCallbackHandler):
    """Records every LLM call (prompt, output, tokens, time) under the graph node that made it."""

    def __init__(self, rec: Recorder):
        self.rec = rec
        self.pending: dict = {}

    async def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, **kwargs):
        prompt = "\n\n".join(f"[{m.type}] {m.content}" for m in messages[0])
        node = (metadata or {}).get("langgraph_node")
        self.pending[run_id] = {
            "kind": "llm",
            "name": (metadata or {}).get("ls_model_name") or "model",
            "node": node,
            "start_ms": self.rec.ms(),
            "prompt": clip(prompt),
        }

    async def on_llm_end(self, response, *, run_id, **kwargs):
        entry = self.pending.pop(run_id, None)
        if entry is None:
            return
        gen = response.generations[0][0]
        message = getattr(gen, "message", None)
        output = gen.text or json.dumps(getattr(message, "tool_calls", []) or "")
        usage = getattr(message, "usage_metadata", None) or {}
        node = entry.pop("node")
        self.rec.add_call(
            node,
            entry
            | {
                "ms": self.rec.ms() - entry["start_ms"],
                "ok": True,
                "output": clip(output),
                "tokens": usage.get("total_tokens"),
            },
        )

    async def on_llm_error(self, error, *, run_id, **kwargs):
        entry = self.pending.pop(run_id, None)
        if entry:
            node = entry.pop("node")
            self.rec.add_call(
                node,
                entry
                | {
                    "ms": self.rec.ms() - entry["start_ms"],
                    "ok": False,
                    "output": f"{type(error).__name__}: {error}",
                },
            )
