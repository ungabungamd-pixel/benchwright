"""A stdlib stand-in for Lemonade Server, for tests, CI and `benchwright demo --mock`.

It speaks the parts of the Lemonade API Benchwright uses (/api/v1/models, /health, /load, /unload, /stats,
/system-stats, /pull with collection.router policies, /routing/validate, /chat/completions) and answers chat
requests from scripts instead of a model. Routing goes through the same rule evaluator Benchwright uses for swap
mode, so router tests here check the policy logic, not a real model. Real numbers come from `bench/` on hardware.

A script is a list of assistant turns for a conversation whose first user message contains `match`:

    {"match": "bracket", "turns": [
        {"tool_calls": [{"name": "calc_search", "arguments": {"query": "cantilever beam deflection"}}]},
        {"tool_calls": [{"name": "calc_run", "arguments": {"id": "...", "inputs": {...}}}]},
        {"content": "Tip deflection is {last:outputs.delta_tip.text}."}]}

`{last:a.b.c}` is filled from the last tool message's JSON, so scripted answers quote engcalc, never invent numbers.
"""
from __future__ import annotations

import json
import re
import threading
import time
import uuid
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .router import last_user_text, route_locally

DEFAULT_CATALOG = {
    "Qwen3.5-0.8B-GGUF": 0.764, "Qwen3.5-4B-GGUF": 3.58, "Qwen3.5-9B-GGUF": 6.88,
    "Qwen3-Coder-30B-A3B-Instruct-GGUF": 18.6, "Qwen3.6-35B-A3B-GGUF": 23.3, "gpt-oss-20b-mxfp4-GGUF": 12.1,
    "gpt-oss-120b-mxfp-GGUF": 63.4, "Gemma-4-12B-it-GGUF": 7.29,
    "Qwen3-4B-Instruct-2507-GGUF": 2.5, "Qwen3.8-27B-GGUF": 18.8, "Qwen3.5-122B-A10B-GGUF": 77.9,
}


class MockState:
    def __init__(self, catalog: dict[str, float] | None = None, max_loaded: int = 4, memory_gb: float = 128):
        self.catalog = dict(catalog or DEFAULT_CATALOG)
        self.max_loaded = max_loaded
        self.memory_gb = memory_gb
        self.loaded: "OrderedDict[str, bool]" = OrderedDict()   # model -> pinned, in LRU order
        self.routers: dict[str, dict] = {}
        self.scripts: list[dict] = []
        self.last_stats: dict = {}
        self.calls: list[dict] = []
        self.lock = threading.Lock()

    def touch(self, model: str, pinned: bool = False) -> None:
        if model in self.loaded:
            self.loaded.move_to_end(model)
            self.loaded[model] = self.loaded[model] or pinned
            return
        while len(self.loaded) >= self.max_loaded:
            victim = next((m for m, p in self.loaded.items() if not p), None)
            if victim is None:
                break
            self.loaded.pop(victim)
        self.loaded[model] = pinned

    def script_for(self, messages: list[dict]) -> dict | None:
        first = next((m for m in messages if m.get("role") == "user"), {})
        c = first.get("content")
        text = c if isinstance(c, str) else " ".join(p.get("text", "") for p in (c or []) if p.get("type") == "text")
        for s in self.scripts:
            if s["match"].lower() in text.lower():
                return s
        return None


def _fill(template: str, messages: list[dict]) -> str:
    last = next((m for m in reversed(messages) if m.get("role") == "tool"), None)
    data: Any = {}
    if last:
        try:
            data = json.loads(last.get("content") or "{}")
        except json.JSONDecodeError:
            data = {}

    def sub(m: re.Match) -> str:
        cur: Any = data
        for part in m.group(1).split("."):
            cur = cur.get(part) if isinstance(cur, dict) else None
        return str(cur) if cur is not None else "?"
    return re.sub(r"\{last:([a-zA-Z0-9_.]+)\}", sub, template)


class _Handler(BaseHTTPRequestHandler):
    state: MockState

    def log_message(self, *a):  # quiet
        pass

    def _send(self, code: int, body: dict, headers: dict | None = None) -> None:
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def _path(self) -> str:
        p = self.path.split("?")[0]
        for pre in ("/api/v1", "/v1"):
            if p.startswith(pre):
                return p[len(pre):]
        return p

    def do_GET(self):
        st, p = self.state, self._path()
        with st.lock:
            if p == "/models":
                ids = list(st.catalog) + list(st.routers)
                return self._send(200, {"object": "list", "data": [{"id": i, "object": "model"} for i in ids]})
            if p == "/health":
                return self._send(200, {"status": "ok", "max_models": {"llm": st.max_loaded},
                                        "all_models_loaded": [{"model_name": m, "pinned": pin}
                                                              for m, pin in st.loaded.items()]})
            if p == "/stats":
                return self._send(200, st.last_stats or {"time_to_first_token": None, "tokens_per_second": None})
            if p == "/system-stats":
                used = sum(st.catalog.get(m, 0) for m in st.loaded)
                return self._send(200, {"memory_gb": round(used, 2), "vram_gb": round(used, 2),
                                        "total_memory_gb": st.memory_gb})
        self._send(404, {"error": {"message": f"no route {p}"}})

    def do_POST(self):
        st, p = self.state, self._path()
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return self._send(400, {"error": {"message": "invalid JSON"}})
        with st.lock:
            st.calls.append({"path": p, "body": body})
            if p == "/load":
                m = body.get("model_name")
                if m not in st.catalog:
                    return self._send(404, {"error": {"message": f"model {m} not found"}})
                st.touch(m, bool(body.get("pinned")))
                return self._send(200, {"status": "success", "message": f"Loaded model: {m}"})
            if p == "/unload":
                m = body.get("model_name")
                if m:
                    st.loaded.pop(m, None)
                else:
                    st.loaded.clear()
                return self._send(200, {"status": "success"})
            if p == "/pull":
                if body.get("recipe") == "collection.router":
                    st.routers[body["model_name"]] = body
                    return self._send(200, {"status": "success", "message": f"Registered {body['model_name']}"})
                return self._send(200, {"status": "success"})
            if p == "/routing/validate":
                d = route_locally(body["policy"], body.get("prompt", ""), body.get("has_images", False),
                                  body.get("has_tools", False))
                return self._send(200, {"valid": True, "decision": d, **d})
            if p == "/chat/completions":
                return self._chat(body)
        self._send(404, {"error": {"message": f"no route {p}"}})

    def _chat(self, body: dict):
        st = self.state
        model, messages = body.get("model"), body.get("messages") or []
        headers, decision = {}, None
        if model in st.routers:
            text, imgs = last_user_text(messages)
            decision = route_locally(st.routers[model], text, imgs, bool(body.get("tools")))
            headers["x-lemonade-route"] = decision["matched_rule"]
            target = decision["route_to"]
        elif model in st.catalog:
            target = model
        else:
            return self._send(404, {"error": {"message": f"model {model} not found"}})
        st.touch(target)
        script = st.script_for(messages)
        n_assistant = sum(1 for m in messages if m.get("role") == "assistant")
        turn = (script or {}).get("turns", [])
        turn = turn[n_assistant] if n_assistant < len(turn) else {"content": "(mock) no scripted turn left."}
        msg: dict[str, Any] = {"role": "assistant", "content": None}
        finish = "stop"
        if "tool_calls" in turn:
            msg["tool_calls"] = [{"id": f"call_{uuid.uuid4().hex[:8]}", "type": "function",
                                  "function": {"name": c["name"], "arguments": json.dumps(c["arguments"])}}
                                 for c in turn["tool_calls"]]
            finish = "tool_calls"
        else:
            msg["content"] = _fill(turn.get("content", ""), messages)
        out_tokens = 40 + len(json.dumps(msg)) // 4
        in_tokens = len(json.dumps(messages)) // 4
        st.last_stats = {"time_to_first_token": 0.05, "tokens_per_second": 50.0, "input_tokens": in_tokens,
                         "output_tokens": out_tokens}
        payload = {"id": "chatcmpl-mock", "object": "chat.completion", "created": int(time.time()), "model": target,
                   "choices": [{"index": 0, "message": msg, "finish_reason": finish}],
                   "usage": {"prompt_tokens": in_tokens, "completion_tokens": out_tokens}}
        if decision is not None and body.get("route_trace"):
            payload["x_lemonade_route"] = {**decision, "trace": [{"rule": decision["matched_rule"]}]}
        self._send(200, payload, headers)


class MockLemonade:
    """Context manager: `with MockLemonade() as mock: Lemonade(mock.base)...`"""

    def __init__(self, state: MockState | None = None, port: int = 0):
        self.state = state or MockState()
        handler = type("H", (_Handler,), {"state": self.state})
        self.httpd = ThreadingHTTPServer(("127.0.0.1", port), handler)
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self) -> "MockLemonade":
        self.thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()

    def add_script(self, match: str, turns: list[dict]) -> None:
        self.state.scripts.append({"match": match, "turns": turns})
