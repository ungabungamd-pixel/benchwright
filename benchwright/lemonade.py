"""A small, dependency-free client for the Lemonade Server API (https://lemonade-server.ai/docs/api/).

Endpoints used (all under /api/v1, which Lemonade serves alongside /v1):
    GET  /models  /health  /stats  /system-stats
    POST /load  /unload  /pull (also registers a collection.router policy)  /routing/validate
    POST /chat/completions (OpenAI-compatible, with tools; a collection.router name routes the request)

Every call returns parsed JSON. HTTP errors raise LemonadeError with Lemonade's own error body attached.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

API_PREFIX = "/api/v1"


class LemonadeError(RuntimeError):
    def __init__(self, status: int, message: str, body: Any = None):
        super().__init__(f"Lemonade HTTP {status}: {message}")
        self.status = status
        self.body = body


@dataclass
class ChatResult:
    """One chat/completions response plus what Lemonade told us about it."""
    message: dict
    finish_reason: str | None
    model: str | None                 # model that answered (the routed candidate for a router)
    route: str | None                 # x-lemonade-route header: matched rule id or "default"
    route_decision: dict | None       # x_lemonade_route body field (with route_trace=True)
    usage: dict = field(default_factory=dict)
    seconds: float = 0.0
    raw: dict = field(default_factory=dict)


class Lemonade:
    def __init__(self, base: str = "http://localhost:13305", api_key: str | None = None, timeout: float = 600):
        self.base = base.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout

    # ---- transport -------------------------------------------------------------------------------------
    def _request(self, method: str, path: str, body: Any = None, timeout: float | None = None):
        url = self.base + API_PREFIX + path
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Accept", "application/json")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        if self.api_key:
            req.add_header("Authorization", f"Bearer {self.api_key}")
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as resp:
                raw = resp.read()
                payload = json.loads(raw) if raw else {}
                return payload, dict(resp.headers)
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                err = json.loads(raw)
            except Exception:
                err = raw.decode(errors="replace")
            msg = err.get("error", err) if isinstance(err, dict) else err
            if isinstance(msg, dict):
                msg = msg.get("message", json.dumps(msg))
            raise LemonadeError(e.code, str(msg), err) from None
        except urllib.error.URLError as e:
            raise LemonadeError(0, f"cannot reach Lemonade at {self.base} ({e.reason}). Is Lemonade running? "
                                   "Check with `lemonade status`.") from None

    def get(self, path: str, timeout: float | None = None) -> dict:
        return self._request("GET", path, timeout=timeout)[0]

    def post(self, path: str, body: dict, timeout: float | None = None) -> dict:
        return self._request("POST", path, body, timeout=timeout)[0]

    # ---- model management --------------------------------------------------------------------------------
    def models(self) -> list[dict]:
        return self.get("/models").get("data", [])

    def model_names(self) -> set[str]:
        return {m.get("id") for m in self.models()}

    def health(self) -> dict:
        return self.get("/health", timeout=10)

    def loaded(self) -> list[str]:
        return [m["model_name"] for m in self.health().get("all_models_loaded", []) if m.get("model_name")]

    def loaded_ctx(self, model: str) -> int | None:
        """The context window Lemonade loaded `model` with (None: not loaded, or not reported)."""
        for m in self.health().get("all_models_loaded", []):
            if m.get("model_name") == model:
                v = (m.get("recipe_options") or {}).get("ctx_size")
                return int(v) if v is not None else None
        return None

    def ensure_loaded(self, model: str, ctx_size: int | None = None, llamacpp_backend: str | None = None,
                      pinned: bool | None = None) -> tuple[str, float]:
        """Load `model` unless it is already loaded with this context window. A model Lemonade loaded on its own
        (from its chat, with ctx_size -1) has the model's full window, which on a small card spills out of VRAM,
        so it is unloaded and loaded again at `ctx_size`. Returns ("warm" | "cold" | "reloaded", seconds)."""
        state = "cold"
        if model in self.loaded():
            have = self.loaded_ctx(model)
            if ctx_size is None or have in (None, ctx_size):
                return "warm", 0.0
            self.unload(model)
            state = "reloaded"
        _, secs = self.load(model, pinned=pinned, ctx_size=ctx_size, llamacpp_backend=llamacpp_backend)
        return state, secs

    def load(self, model: str, pinned: bool | None = None, ctx_size: int | None = None,
             llamacpp_backend: str | None = None) -> tuple[dict, float]:
        """Load a model (downloads it first if needed). Returns (response, seconds taken).
        llamacpp_backend picks llama.cpp's GPU backend for this load: rocm / vulkan (AMD), metal, cpu, ..."""
        body: dict[str, Any] = {"model_name": model}
        if llamacpp_backend:
            body["llamacpp_backend"] = llamacpp_backend
        if pinned is not None:
            body["pinned"] = pinned
        if ctx_size is not None:
            body["ctx_size"] = ctx_size
        t0 = time.perf_counter()
        out = self.post("/load", body)
        return out, time.perf_counter() - t0

    def pull_model(self, name: str, checkpoint: str, recipe: str = "llamacpp", mmproj: str | None = None,
                   timeout: float = 7200) -> dict:
        """Register and download a model Lemonade doesn't list (names start with user.)."""
        body = {"model_name": name, "checkpoint": checkpoint, "recipe": recipe}
        if mmproj:
            body["mmproj"] = mmproj
        return self.post("/pull", body, timeout=timeout)

    def unload(self, model: str | None = None) -> dict:
        return self.post("/unload", {"model_name": model} if model else {})

    def stats(self) -> dict:
        return self.get("/stats", timeout=10)

    def system_stats(self) -> dict:
        return self.get("/system-stats", timeout=10)

    # ---- router ----------------------------------------------------------------------------------------
    def register_router(self, policy: dict) -> dict:
        """Register (or replace) a collection.router policy with POST /pull."""
        return self.post("/pull", policy)

    def validate_route(self, policy: dict, prompt: str = "", has_images: bool = False, has_tools: bool = False,
                       metadata: dict | None = None) -> dict:
        body: dict[str, Any] = {"policy": policy, "prompt": prompt, "has_images": has_images,
                                "has_tools": has_tools}
        if metadata:
            body["metadata"] = metadata
        return self.post("/routing/validate", body)

    # ---- chat ------------------------------------------------------------------------------------------
    def chat(self, model: str, messages: list[dict], tools: list[dict] | None = None, *,
             temperature: float = 0.2, max_tokens: int | None = 2048, route_trace: bool = False,
             extra: dict | None = None) -> ChatResult:
        body: dict[str, Any] = {"model": model, "messages": messages, "temperature": temperature,
                                "stream": False}
        if max_tokens:
            body["max_tokens"] = max_tokens
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        if route_trace:
            body["route_trace"] = True
        if extra:
            body.update(extra)
        t0 = time.perf_counter()
        payload, headers = self._request("POST", "/chat/completions", body)
        dt = time.perf_counter() - t0
        lower = {k.lower(): v for k, v in headers.items()}
        choice = (payload.get("choices") or [{}])[0]
        decision = payload.get("x_lemonade_route")
        return ChatResult(
            message=choice.get("message") or {},
            finish_reason=choice.get("finish_reason"),
            model=(decision or {}).get("route_to") or payload.get("model"),
            route=lower.get("x-lemonade-route"),
            route_decision=decision,
            usage=payload.get("usage") or {},
            seconds=dt,
            raw=payload,
        )
