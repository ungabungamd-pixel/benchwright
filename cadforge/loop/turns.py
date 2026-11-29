"""One LLM turn for every forge/cadforge tool loop: the HARNESS_DESIGN §3.0 retry/failure table, tool-call parsing
(incl. invalid JSON, text-embedded calls, the builder's code-block coercion) and an append-only conversation.

Retry table (§3.0), as implemented here:
  HTTP 429                       back off 2, 4, 8, 16, 32 s (+ jitter), then StepFailed
  connection refused / reset     poll health every 5 s up to 300 s, retry once; then BackendDown (job -> paused_backend)
  finish_reason error + timeout  retry once; then StepFailed
  HTTP 500 template/parse error  one retry without the oldest reasoning blocks; then StepFailed
  other HTTP error               retry once; then StepFailed (harness choice: the table has no generic row)
  finish_reason length           retry once with max_tokens x 2 (cap 32768); a second 'length' is returned with the
                                 'reasoning_loop' flag (the caller raises effort per its ladder)
  invalid tool-call JSON         tool result {"error": "invalid JSON arguments: <msg>"} (counts as a turn)
  builder python block, no call  treated as build_part(code) (builder role only)
"""
from __future__ import annotations

import json
import random
import re
import time
import urllib.error
from dataclasses import dataclass, field
from typing import Any, Callable

from forge_interfaces.llm import LLMClient, LLMResult, assistant_msg

from cadforge.loop.llm import BackendDown, StepFailed

TOKEN_CAP = 32768
_THINK = re.compile(r"<think>.*?</think>", re.S)
_THINK_OPEN = re.compile(r"<think>.*\Z", re.S)


def strip_think(text: str) -> str:
    return _THINK_OPEN.sub("", _THINK.sub("", text or "")).strip()


@dataclass
class TurnPolicy:
    max_tokens: int = 4096
    timeout: int = 900
    cap: int = TOKEN_CAP
    sleep: Callable[[float], None] = time.sleep
    health: Callable[[], bool] | None = None
    poll_s: float = 5.0
    poll_max_s: float = 300.0
    backoff: tuple[float, ...] = (2, 4, 8, 16, 32)


@dataclass
class TurnOutcome:
    result: LLMResult
    flags: list[str] = field(default_factory=list)     # 'reasoning_loop', 'retried_<why>'
    calls: int = 1


def _is_conn_error(e: BaseException) -> bool:
    if isinstance(e, (ConnectionError, BackendDown)):
        return True
    if isinstance(e, urllib.error.URLError) and not isinstance(e, urllib.error.HTTPError):
        return True
    return False


def _drop_oldest_reasoning(messages: list[dict]) -> list[dict]:
    out = [dict(m) for m in messages]
    for m in out:
        if m.get("role") == "assistant" and m.get("reasoning_content"):
            m.pop("reasoning_content")
            break
    return out


def llm_turn(llm: LLMClient, messages: list[dict], *, model: str, temperature: float, tools: list | None = None,
             response_format: dict | None = None, policy: TurnPolicy | None = None) -> TurnOutcome:
    pol = policy or TurnPolicy()
    flags: list[str] = []
    calls = 0
    max_tokens = pol.max_tokens
    conn_retried = False
    other_retried = False
    length_retried = False
    backoff_i = 0
    msgs = messages
    while True:
        calls += 1
        try:
            r = llm.chat(msgs, model=model, max_tokens=max_tokens, temperature=temperature, tools=tools,
                         response_format=response_format, timeout=pol.timeout)
        except Exception as e:  # noqa: BLE001 - classified below
            if not _is_conn_error(e):
                raise
            if conn_retried:
                raise BackendDown(f"backend still failing after a retry: {type(e).__name__}: {e}") from e
            conn_retried = True
            waited = 0.0
            healthy = pol.health is None
            while not healthy and waited < pol.poll_max_s:
                pol.sleep(pol.poll_s)
                waited += pol.poll_s
                healthy = bool(pol.health())
            if not healthy:
                raise BackendDown(f"backend down for {waited:.0f} s: {type(e).__name__}: {e}") from e
            flags.append("retried_connection")
            continue
        fr = r.get("finish_reason")
        if fr == "error":
            err = str(r.get("error", ""))
            if re.search(r"\b429\b|too many requests", err, re.I):
                if backoff_i >= len(pol.backoff):
                    raise StepFailed(f"HTTP 429 after {backoff_i} back-offs: {err[:200]}")
                pol.sleep(pol.backoff[backoff_i] * (1 + 0.25 * random.random()))
                backoff_i += 1
                flags.append("retried_429")
                continue
            if other_retried:
                raise StepFailed(f"LLM error after one retry: {err[:300]}")
            other_retried = True
            if re.search(r"template|parse|jinja", err, re.I):
                msgs = _drop_oldest_reasoning(msgs)
                flags.append("retried_template")
            elif "timeout" in err.lower():
                flags.append("retried_timeout")
            else:
                flags.append("retried_error")
            continue
        if fr == "length":
            if not length_retried:
                length_retried = True
                max_tokens = min(max_tokens * 2, pol.cap)
                flags.append("retried_length")
                continue
            flags.append("reasoning_loop")
        return TurnOutcome(r, flags, calls)


# --------------------------------------------------------------------------------------------- tool-call parsing
@dataclass
class Call:
    name: str | None
    args: dict | None
    error: str | None              # if set: return {"error": error} as the tool result (still counts as a turn)
    tc: dict                       # the tool_call (id) the tool result answers
    source: str                    # tool_calls | text | code_block | none
    ignored: list[dict] = field(default_factory=list)   # extra tool calls in the same reply (not executed)

    @property
    def ok(self) -> bool:
        return self.name is not None and self.error is None


_TEXT_CALL = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.S)
_FENCE = re.compile(r"^[ \t]*(`{3,})[ \t]*([^\n`]*)\n(.*?)^[ \t]*\1[ \t]*$", re.M | re.S)
_LOOSE = re.compile(r"`{3,}[ \t]*(?:python3?|py3?)?[^\n`]*\n(.*?)`{3,}", re.S | re.I)


def extract_python(text: str) -> str | None:
    """The longest python (or unlabelled) fenced block, else None. Same rules as harness.core.extract_code but
    returns None when there is no fence (prose must not become code)."""
    t = strip_think((text or "").replace("\r\n", "\n"))
    blocks = [b for _, info, b in _FENCE.findall(t) if not info.strip() or info.strip().lower().startswith("py")]
    if not blocks:
        blocks = _LOOSE.findall(t)
    blocks = [b for b in blocks if b.strip()]
    return max(blocks, key=len).strip() if blocks else None


_synthetic = iter(range(1, 10**9))


def _synthetic_tc(name: str, args: dict) -> dict:
    return {"id": f"harness_{next(_synthetic)}", "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)}}


def _parse_args(raw: Any) -> tuple[dict | None, str | None]:
    if raw is None or raw == "":
        return {}, None
    if isinstance(raw, dict):
        return raw, None
    if isinstance(raw, str):
        try:
            v = json.loads(raw)
        except json.JSONDecodeError as e:
            return None, f"invalid JSON arguments: {e.msg} (line {e.lineno} col {e.colno})"
        if not isinstance(v, dict):
            return None, "invalid JSON arguments: expected an object"
        return v, None
    return None, f"invalid JSON arguments: unexpected type {type(raw).__name__}"


def parse_reply(r: LLMResult, allowed: list[str], coerce_code_to: str | None = None) -> Call:
    """Turn one model reply into ONE call. Order: real tool_calls > <tool_call>{json}</tool_call> in the text > a
    bare JSON object {"name","arguments"} > (builder only) a python code block -> coerce_code_to(code) > none."""
    tcs = r.get("tool_calls") or []
    if tcs:
        tc = tcs[0]
        fn = tc.get("function") or {}
        name = fn.get("name")
        if not tc.get("id"):
            tc = {**tc, "id": f"harness_{next(_synthetic)}"}
        args, err = _parse_args(fn.get("arguments"))
        if err is None and name not in allowed:
            err = f"unknown tool {name!r}; available: {', '.join(allowed)}"
        return Call(name, args, err, tc, "tool_calls", ignored=list(tcs[1:]))
    text = strip_think(r.get("content") or "")
    cand = None
    m = _TEXT_CALL.search(text)
    if m:
        cand = m.group(1)
    elif text.startswith("{") and text.endswith("}") and '"name"' in text:
        cand = text
    if cand is not None:
        try:
            obj = json.loads(cand)
        except json.JSONDecodeError as e:
            obj = None
            tc = _synthetic_tc("unknown", {})
            return Call(None, None, f"invalid JSON in tool call text: {e.msg}", tc, "text")
        if isinstance(obj, dict) and isinstance(obj.get("name"), str):
            name = obj["name"]
            args, err = _parse_args(obj.get("arguments", obj.get("parameters", {})))
            if err is None and name not in allowed:
                err = f"unknown tool {name!r}; available: {', '.join(allowed)}"
            tc = _synthetic_tc(name, args or {})
            return Call(name, args, err, tc, "text")
    if coerce_code_to:
        code = extract_python(text)
        if code:
            tc = _synthetic_tc(coerce_code_to, {"code": code})
            return Call(coerce_code_to, {"code": code}, None, tc, "code_block")
    return Call(None, None, None, {}, "none")


# --------------------------------------------------------------------------------------------- conversation
class Conversation:
    """Append-only message list. Replays reasoning (gpt-oss, llama.cpp #19704) and pairs every tool call with a
    tool result, including synthetic calls made from text or code blocks, so the history stays well-formed."""

    def __init__(self, system: str, user: str | None = None):
        self.messages: list[dict] = [{"role": "system", "content": system}]
        if user:
            self.add_user(user)

    def add_user(self, text: str) -> None:
        self.messages.append({"role": "user", "content": text})

    def add_assistant(self, r: LLMResult, call: Call | None) -> None:
        a = assistant_msg(r)
        a["content"] = strip_think(a.get("content") or "")
        if call is not None and call.source in ("text", "code_block") and call.tc:
            a["tool_calls"] = [call.tc]
            if call.source == "code_block":
                a["content"] = ""          # the code now lives in the synthetic call's arguments
        self.messages.append(a)

    def add_tool_result(self, call: Call, payload: Any, limit: int = 12000) -> None:
        self.messages.append({"role": "tool", "tool_call_id": call.tc["id"],
                              "content": json.dumps(payload, default=str)[:limit]})
        for extra in call.ignored:
            self.messages.append({"role": "tool", "tool_call_id": extra.get("id") or "unknown",
                                  "content": json.dumps({"error": "one tool call per turn; this call was not "
                                                                  "executed"})})

    def approx_tokens(self) -> int:
        n = 0
        for m in self.messages:
            n += len(m.get("content") or "")
            if m.get("tool_calls"):
                n += len(json.dumps(m["tool_calls"]))
            n += len(m.get("reasoning_content") or "")
        return n // 4
