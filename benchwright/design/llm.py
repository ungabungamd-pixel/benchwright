"""The design pipeline's view of Lemonade: one call per decision, routed to a role's model, JSON-schema locked.

Every decision the pipeline asks a model for has a deterministic fallback (rules or a search), so:
    live      every role goes to Lemonade (through the Router policy, or the profile's model for that role)
    offline   no model: the fallbacks decide (CI, and anyone without a GPU)
    replay    answers come from a recorded run's cassette, in order (the demo replays a real run exactly)
Every model answer is checked before use: numbers must appear in the user's request or come from engcalc, ids
must exist in the catalog, and a schema-invalid answer falls back to the rule result with a note in the log.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any

from ..config import Profile, load_profile
from ..lemonade import Lemonade, LemonadeError


class DesignLLM:
    mode = "offline"
    on_call = None          # callback(dict) after every model call: the live view shows them

    def _notify(self, call: dict) -> None:
        if self.on_call:
            try:
                self.on_call(call)
            except Exception:
                pass

    def ask_json(self, role: str, system: str, user: str, schema: dict, *, name: str,
                 images: list[str] | None = None) -> dict | None:
        return None

    def say(self, role: str, system: str, user: str, *, name: str) -> str | None:
        return None

    @property
    def calls(self) -> list[dict]:
        return []


class LemonadeDesignLLM(DesignLLM):
    mode = "live"

    def __init__(self, profile: Profile | str | None = None, client: Lemonade | None = None,
                 use_router: bool = False, max_tokens: int = 4096, cassette: Path | None = None,
                 think: bool | None = None):
        self.profile = profile if isinstance(profile, Profile) else load_profile(profile)
        self.client = client or Lemonade(self.profile.base, self.profile.api_key())
        self.use_router = use_router
        self.max_tokens = max_tokens
        self._calls: list[dict] = []
        self.cassette = cassette
        # Reasoning models (Qwen3.x) think before answering. Thinking off keeps structured answers fast and inside
        # the token budget; BENCHWRIGHT_THINK=1 turns it on for every call.
        self.think = think if think is not None else os.environ.get("BENCHWRIGHT_THINK", "") in ("1", "true")

    @property
    def calls(self) -> list[dict]:
        return self._calls

    def _model(self, role: str) -> str:
        return self.profile.router_name if self.use_router else self.profile.model_for(role)

    def _ensure_loaded(self, model: str) -> dict:
        """Load the role's model if Lemonade does not have it in memory; time it. This is the swap the small
        profiles pay for using a specialist, and what the model trace and the benchmark report."""
        if self.use_router or os.environ.get("BENCHWRIGHT_NO_PRELOAD"):
            return {}
        try:
            before = self.client.loaded()
            from ..config import resolve_backend
            state, secs = self.client.ensure_loaded(model, ctx_size=self.profile.ctx_size,
                                                    llamacpp_backend=resolve_backend(self.profile))
            if state == "warm":
                return {"loaded": "warm"}
            after = self.client.loaded()
            return {"loaded": state, "load_seconds": round(secs, 2),
                    "evicted": [m for m in before if m not in after and m != model]}
        except LemonadeError as e:
            return {"loaded": f"load failed: {e}"[:200]}

    def _chat(self, role: str, messages: list[dict], extra: dict | None, name: str) -> str | None:
        model = self._model(role)
        load = self._ensure_loaded(model)
        sent = messages[-1]["content"]
        sent = sent if isinstance(sent, str) else " ".join(c.get("text", "[image]") for c in sent)
        t0 = time.perf_counter()
        extra = dict(extra or {})
        extra.setdefault("chat_template_kwargs", {"enable_thinking": self.think})
        try:
            r = self.client.chat(model, messages, temperature=0.2, max_tokens=self.max_tokens,
                                 route_trace=self.use_router, extra=extra)
        except LemonadeError as e:
            self._calls.append({"name": name, "role": role, "model": model, "error": str(e), "sent": sent[:600],
                                "seconds": round(time.perf_counter() - t0, 2), **load})
            self._notify(self._calls[-1])
            if self.cassette:
                with self.cassette.open("a", encoding="utf-8") as f:
                    f.write(json.dumps({"name": name, "answer": None, "error": str(e)}) + "\n")
            return None
        text = re.sub(r"<think>.*?</think>", "", (r.message or {}).get("content") or "", flags=re.S).strip()
        self._calls.append({"name": name, "role": role, "model": r.model or model, "route": r.route,
                            "seconds": round(r.seconds, 2), "usage": r.usage, "answer": text, "sent": sent[:600],
                            **load})
        self._notify(self._calls[-1])
        if self.cassette:
            with self.cassette.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"name": name, "role": role, "model": r.model or model, "answer": text}) + "\n")
        return text

    def ask_json(self, role, system, user, schema, *, name, images=None):
        content: Any = user
        if images:
            import base64
            content = [{"type": "text", "text": user}] + [
                {"type": "image_url", "image_url": {"url": _data_url(Path(p))}} for p in images]
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": content}]
        extra = {"response_format": {"type": "json_schema",
                                     "json_schema": {"name": name, "schema": schema, "strict": True}}}
        text = self._chat(role, msgs, extra, name)
        return _parse_json(text)

    def say(self, role, system, user, *, name):
        return self._chat(role, [{"role": "system", "content": system}, {"role": "user", "content": user}], None,
                          name)


class ReplayLLM(DesignLLM):
    """Answers from a cassette recorded by a live run (one JSON line per call, in call order, keyed by name)."""
    mode = "replay"

    def __init__(self, cassette: Path):
        self.cassette = Path(cassette)
        self.answers: dict[str, list[str]] = {}
        self.errors: dict[str, list[str | None]] = {}
        self.models: dict[str, str] = {}
        for line in cassette.read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = json.loads(line)
                self.answers.setdefault(d["name"], []).append(d["answer"])
                self.errors.setdefault(d["name"], []).append(d.get("error"))
                if d.get("model"):
                    self.models[d["name"]] = "replay of " + d["model"]
        ev = cassette.with_name("events.jsonl")          # older cassettes keep the model names in the run's events
        if ev.exists():
            for line in ev.read_text(encoding="utf-8").splitlines():
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if e.get("kind") == "model" and e.get("model") and e.get("name") not in self.models:
                    self.models[e["name"]] = "replay of " + e["model"]
        self._calls: list[dict] = []

    @property
    def calls(self):
        return self._calls

    def _next(self, name: str, role: str = "", sent: str = "") -> str | None:
        q = self.answers.get(name) or []
        text = q.pop(0) if q else None
        eq = self.errors.get(name) or []
        err = eq.pop(0) if eq else None
        # a call the recorded run never got an answer to (an error, or an image that was not sent) is not a model
        # answer: say so, so the trace never credits a model with it
        model = "not answered in the recorded run" if text is None and err else self.models.get(name, "replay")
        self._calls.append({"name": name, "role": role, "model": model, "answer": text, "sent": sent[:600],
                            **({"error": err} if err else {})})
        self._notify(self._calls[-1])
        return text

    def ask_json(self, role, system, user, schema, *, name, images=None):
        return _parse_json(self._next(name, role, user))

    def say(self, role, system, user, *, name):
        return self._next(name, role, user)


def _data_url(p: Path, max_px: int | None = None) -> str:
    """A render as a small JPEG: vision encoders work at ~512-768 px anyway, and it keeps requests small."""
    import base64
    import io
    try:
        from PIL import Image
        im = Image.open(p).convert("RGB")
        px = max_px or int(os.environ.get("BENCHWRIGHT_VISION_PX", "640"))
        im.thumbnail((px, px))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=75)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    except ImportError:
        return "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode()


def _parse_json(text: str | None) -> dict | None:
    if not text:
        return None
    t = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    if t.startswith("```"):
        t = t.strip("`")
        t = t[t.find("{"):]
    try:
        start, end = t.find("{"), t.rfind("}")
        return json.loads(t[start:end + 1]) if start >= 0 else None
    except json.JSONDecodeError:
        return None
