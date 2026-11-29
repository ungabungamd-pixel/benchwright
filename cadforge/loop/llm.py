"""LLM clients for the CAD loops, implementing forge_interfaces.llm.LLMClient.

OllamaClient: Phase 1 on the PC - harness.core.chat(base=OLLAMA_BASE, messages, m={"id": model}, ...) imported
read-only via forge_interfaces.env.import_harness_core() (core.chat targets /v1/chat/completions; Ollama serves it).
ScriptedLLM: deterministic replies for tests (tool calls, code blocks, malformed JSON, repeats).
PolicyLLM: deterministic "mock-LLM mode" - a python function answers each turn (used by `cadforge build --llm mock`
and the end-to-end pipeline tests).
On the box forge passes its own forge.llm.LlamaSwapClient instead.

Helpers `reply()` / `tool_reply()` build LLMResult dicts the way harness.core.chat returns them (OpenAI shape:
tool_calls[i].function.arguments is a JSON *string*)."""
from __future__ import annotations

import itertools
import json
from pathlib import Path
from typing import Any, Callable

from forge_interfaces import env
from forge_interfaces.llm import LLMResult

_ids = itertools.count(1)


class BackendDown(ConnectionError):
    """The model server refused/reset the connection and did not come back (job -> paused_backend, §3.0)."""


class StepFailed(RuntimeError):
    """An LLM step failed after the §3.0 retry table (HTTP error, timeout, template error)."""


def reply(content: str = "", *, tool_calls: list[dict] | None = None, finish_reason: str | None = "stop",
          reasoning: str = "", usage: dict | None = None, error: str | None = None) -> LLMResult:
    r: LLMResult = {"content": content, "tool_calls": tool_calls or [], "reasoning": reasoning, "timings": {},
                    "usage": usage or {}, "seconds": 0.0,
                    "finish_reason": ("tool_calls" if tool_calls and finish_reason == "stop" else finish_reason)}
    if error is not None:
        r["error"] = error
    return r


def tool_call(name: str, args: dict | str, call_id: str | None = None) -> dict:
    """One OpenAI-shaped tool call; `args` may be a raw string (to test malformed JSON)."""
    return {"id": call_id or f"call_{next(_ids)}", "type": "function",
            "function": {"name": name, "arguments": args if isinstance(args, str) else json.dumps(args)}}


def tool_reply(name: str, args: dict | str, content: str = "", **kw) -> LLMResult:
    return reply(content, tool_calls=[tool_call(name, args)], **kw)


class LemonadeClient:
    """Lemonade Server's OpenAI-compatible /api/v1/chat/completions (stdlib only). `model` may be a plain Lemonade
    model or a collection.router name (then Lemonade picks the model and says so in x-lemonade-route).
    Returns the LLMResult shape above; an HTTP error or a timeout comes back as finish_reason "error" (the loops'
    retry table handles it), a refused connection raises BackendDown (the job pauses as paused_backend)."""

    def __init__(self, base: str | None = None, api_key: str | None = None):
        import os
        self.base = (base or os.environ.get("LEMONADE_BASE", "http://localhost:13305")).rstrip("/")
        self.api_key = api_key if api_key is not None else os.environ.get("LEMONADE_API_KEY")
        self.calls = 0
        self.routes: list[dict] = []          # one entry per call: model asked, model that answered, rule

    def chat(self, messages: list[dict], *, model: str, max_tokens: int = 2048, temperature: float = 0.0,
             tools: list | None = None, response_format: dict | None = None, timeout: int = 900) -> LLMResult:
        import time
        import urllib.error
        import urllib.request
        self.calls += 1
        body: dict[str, Any] = {"model": model, "messages": messages, "max_tokens": max_tokens,
                                "temperature": temperature, "stream": False, "route_trace": True}
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        if response_format:
            body["response_format"] = response_format
        req = urllib.request.Request(self.base + "/api/v1/chat/completions", data=json.dumps(body).encode(),
                                     method="POST", headers={"Content-Type": "application/json"})
        if self.api_key:
            req.add_header("Authorization", f"Bearer {self.api_key}")
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                payload = json.loads(r.read() or b"{}")
                route = r.headers.get("x-lemonade-route")
        except urllib.error.HTTPError as e:
            return reply(finish_reason="error", error=f"HTTP {e.code}: {e.read()[:400].decode(errors='replace')}")
        except urllib.error.URLError as e:
            if isinstance(e.reason, (ConnectionRefusedError, ConnectionResetError)):
                raise BackendDown(f"Lemonade at {self.base} refused the connection ({e.reason})") from None
            return reply(finish_reason="error", error=f"Lemonade unreachable: {e.reason}")
        except TimeoutError:
            return reply(finish_reason="error", error=f"timed out after {timeout} s")
        dt = time.perf_counter() - t0
        choice = (payload.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        decision = payload.get("x_lemonade_route") or {}
        self.routes.append({"asked": model, "answered": decision.get("route_to") or payload.get("model"),
                            "rule": route or decision.get("matched_rule")})
        out = reply(msg.get("content") or "", tool_calls=msg.get("tool_calls") or [],
                    finish_reason=choice.get("finish_reason") or "stop",
                    reasoning=msg.get("reasoning_content") or "", usage=payload.get("usage") or {})
        out["seconds"] = round(dt, 3)
        out["timings"] = payload.get("timings") or {}
        return out

    def healthy(self) -> bool:
        import urllib.request
        try:
            with urllib.request.urlopen(self.base + "/api/v1/health", timeout=3) as r:
                json.loads(r.read())
            return True
        except Exception:   # noqa: BLE001 - any failure = not healthy
            return False


class OllamaClient:
    """harness.core.chat against Ollama's OpenAI-compatible endpoint. Model id selects effort/thinking (the request
    body never does). Plumbing only in Phase 1: 8-9B models are not expected to build parts well."""

    def __init__(self, base: str | None = None):
        self.base = (base or env.ollama_base()).rstrip("/")
        self.core = env.import_harness_core()
        core_file = Path(getattr(self.core, "__file__", "") or "").resolve()
        want = (env.local_harness() / "harness" / "core.py").resolve()
        if core_file != want:   # e.g. a stray harness.py earlier on sys.path shadowed the package
            raise ImportError(f"harness.core resolved to {core_file}, expected {want} (run python with -I)")
        self.calls = 0

    def chat(self, messages: list[dict], *, model: str, max_tokens: int = 2048, temperature: float = 0.0,
             tools: list | None = None, response_format: dict | None = None, timeout: int = 900) -> LLMResult:
        self.calls += 1
        return self.core.chat(self.base, messages, {"id": model}, max_tokens=max_tokens, temperature=temperature,
                              tools=tools, response_format=response_format, timeout=timeout)

    def healthy(self) -> bool:
        import urllib.request
        try:
            with urllib.request.urlopen(self.base + "/api/tags", timeout=3) as r:
                json.loads(r.read())
            return True
        except Exception:   # noqa: BLE001 - any failure = not healthy
            return False


class ScriptExhausted(AssertionError):
    """A ScriptedLLM was asked for more turns than scripted (the loop did not stop when it should have)."""


Reply = LLMResult | Callable[[list[dict], dict], LLMResult] | BaseException


class ScriptedLLM:
    """Replays a fixed list of replies; records every request for assertions. An entry may be an LLMResult, a
    callable (messages, kwargs) -> LLMResult, or an exception instance to raise (crash / connection tests)."""

    def __init__(self, replies: list[Reply]):
        self.replies = list(replies)
        self.requests: list[dict[str, Any]] = []

    @property
    def remaining(self) -> int:
        return len(self.replies)

    def chat(self, messages: list[dict], *, model: str, max_tokens: int = 2048, temperature: float = 0.0,
             tools: list | None = None, response_format: dict | None = None, timeout: int = 900) -> LLMResult:
        kw = {"model": model, "max_tokens": max_tokens, "temperature": temperature, "tools": tools,
              "response_format": response_format, "timeout": timeout}
        self.requests.append({"messages": json.loads(json.dumps(messages, default=str)), **kw})
        if not self.replies:
            raise ScriptExhausted(f"no scripted reply left (request #{len(self.requests)})")
        r = self.replies.pop(0)
        if isinstance(r, BaseException):
            raise r
        if callable(r):
            r = r(messages, kw)
        return json.loads(json.dumps(r))     # a copy, so loops can never mutate the script


class PolicyLLM:
    """Mock-LLM mode: `policy(role, messages, kwargs) -> LLMResult` answers every turn deterministically.
    The role is detected from the system prompt (first line), so one policy can drive the whole pipeline."""

    ROLE_MARKERS = (("builder", "You build the BODY of ONE part"), ("integrator", "You integrate independently"),
                    ("planner", "Decompose the DesignBrief"), ("interface_designer", "You design the interfaces"),
                    ("intake", "Turn the owner's request"), ("report", "At most 10 lines"),
                    ("vision", "These are renders"))

    def __init__(self, policy: Callable[[str, list[dict], dict], LLMResult], max_calls: int = 10_000):
        self.policy = policy
        self.max_calls = max_calls
        self.calls = 0
        self.roles: list[str] = []

    @classmethod
    def role_of(cls, messages: list[dict]) -> str:
        sys_txt = next((m.get("content") or "" for m in messages if m.get("role") == "system"), "")
        for role, marker in cls.ROLE_MARKERS:
            if marker in sys_txt:
                return role
        return "unknown"

    def chat(self, messages: list[dict], *, model: str, max_tokens: int = 2048, temperature: float = 0.0,
             tools: list | None = None, response_format: dict | None = None, timeout: int = 900) -> LLMResult:
        self.calls += 1
        if self.calls > self.max_calls:
            raise ScriptExhausted(f"PolicyLLM exceeded {self.max_calls} calls")
        role = self.role_of(messages)
        self.roles.append(role)
        kw = {"model": model, "max_tokens": max_tokens, "temperature": temperature, "tools": tools,
              "response_format": response_format}
        return json.loads(json.dumps(self.policy(role, messages, kw)))
