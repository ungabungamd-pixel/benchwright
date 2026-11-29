"""LLM client contract shared by forge (llama-swap on the box), cadforge loops (Ollama on the PC in Phase 1) and
tests (scripted mock). HARNESS_DESIGN §3.0 "LLM client".

The result shape is exactly local-harness `harness.core.chat()`'s return value, so a client can wrap it UNCHANGED:
    {content, tool_calls, reasoning, timings, usage, seconds, finish_reason[, error]}
`finish_reason == "error"` means an HTTP error or timeout (core.chat returns, it does not raise); a refused
connection raises (backend down -> forge pauses the job as paused_backend).

Effort/thinking are chosen ONLY by model id (gpt-oss-120b | :medium | :high; qwen36 | qwen36:think), never by the
request body (HARNESS_DESIGN §3.2, §4).
"""
from __future__ import annotations

import json
from typing import Any, NotRequired, Protocol, TypedDict, runtime_checkable


class LLMResult(TypedDict):
    content: str
    tool_calls: list[dict]
    reasoning: str
    timings: dict
    usage: dict
    seconds: float
    finish_reason: str | None
    error: NotRequired[str]


@runtime_checkable
class LLMClient(Protocol):
    """Anything that can answer one chat turn. Implementations: forge.llm.LlamaSwapClient,
    cadforge.loop.llm.OllamaClient, cadforge.loop.llm.ScriptedLLM (tests)."""

    def chat(self, messages: list[dict], *, model: str, max_tokens: int = 2048, temperature: float = 0.0,
             tools: list | None = None, response_format: dict | None = None, timeout: int = 900) -> LLMResult:
        ...


def assistant_msg(r: LLMResult) -> dict:
    """Replay an assistant turn. gpt-oss tool loops MUST replay reasoning (llama.cpp fix #19704)."""
    a: dict[str, Any] = {"role": "assistant", "content": r["content"] or ""}
    if r["tool_calls"]:
        a["tool_calls"] = r["tool_calls"]
    if r["reasoning"]:
        a["reasoning_content"] = r["reasoning"]
    return a


def tool_msg(tc: dict, payload: Any, limit: int = 12000) -> dict:
    """Tool result message for tool call `tc`; payload JSON-encoded and capped at `limit` characters."""
    return {"role": "tool", "tool_call_id": tc["id"], "content": json.dumps(payload)[:limit]}
