"""The Benchwright agent: one Lemonade server, a Router policy that picks the model, engcalc for every number.

Two ways to pick the model per request:

    router mode (default)  send to the collection.router model (e.g. user.Benchwright). Lemonade evaluates the
                           policy, loads the chosen candidate and reports its decision (x-lemonade-route).
    swap mode              for Lemonade builds without the Router: Benchwright evaluates the same rules itself,
                           then explicitly /load s the model and /unload s least-recently-used ones to stay inside
                           the profile's memory budget (the pinned general model is never unloaded).

Each step is logged: route, model, tool calls (inputs, units, formula, citation, outputs) and /stats.
"""
from __future__ import annotations

import json
from collections import OrderedDict
from dataclasses import dataclass, field

from . import tools
from .config import Profile
from .lemonade import ChatResult, Lemonade
from .router import build_policy, last_user_text, route_locally

SYSTEM_PROMPT = """You are Benchwright, an engineering assistant running locally on AMD hardware.
Rules:
- Never do arithmetic or unit conversion yourself. Every number you report must come from a calc_run result.
- Always call calc_search first, then calc_run with the id it returned. Give every input as a string with the unit
  the user gave (e.g. "12 mm", "3.5 kN"). Never invent an input: if one is missing, ask for it.
- If calc_run returns ok=false, read error.code and error.fix and call again.
- In the answer, state each result with its unit, name the calculator, quote one citation and repeat every warning.
- If calc_search says the match is weak or none, say the calculator library may not cover the question.
Keep answers short."""

MAX_STEPS = 8


@dataclass
class StepLog:
    route: str | None
    model: str | None
    seconds: float
    tool_steps: list[tools.TraceStep] = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    load_seconds: float | None = None


@dataclass
class AgentResult:
    answer: str
    steps: list[StepLog]
    messages: list[dict]

    @property
    def tool_trace(self) -> list[tools.TraceStep]:
        return [t for s in self.steps for t in s.tool_steps]

    def render_trace(self) -> str:
        lines = []
        for i, s in enumerate(self.steps, 1):
            load = f", loaded in {s.load_seconds:.1f}s" if s.load_seconds else ""
            tps = s.stats.get("tokens_per_second")
            speed = f", {tps:.1f} tok/s" if isinstance(tps, (int, float)) else ""
            lines.append(f"step {i}: route={s.route or '-'} model={s.model}{load}{speed}")
            lines.extend(f"    {t.render()}" for t in s.tool_steps)
        return "\n".join(lines)


class SwapManager:
    """Explicit model residency for swap mode: LRU unload within a memory budget, pinned models stay."""

    def __init__(self, client: Lemonade, profile: Profile):
        self.client = client
        self.profile = profile
        self.sizes = profile.distinct_models()
        self.pinned = {r.model for r in profile.roles.values() if r.pinned}
        self.resident: "OrderedDict[str, None]" = OrderedDict((m, None) for m in client.loaded())

    def used_gb(self) -> float:
        return sum(self.sizes.get(m, 0.0) for m in self.resident)

    def ensure(self, model: str) -> float | None:
        if model in self.resident:
            self.resident.move_to_end(model)
            return None
        budget = self.profile.memory_budget_gb or float("inf")
        need = self.sizes.get(model, 0.0)
        while self.resident and (self.used_gb() + need > budget or len(self.resident) >= self.profile.max_loaded_models):
            victim = next((m for m in self.resident if m not in self.pinned), None)
            if victim is None:
                break
            self.client.unload(victim)
            self.resident.pop(victim)
        _, secs = self.client.load(model, pinned=model in self.pinned or None,
                                   llamacpp_backend=self.profile.llamacpp_backend,
                                   ctx_size=self.profile.ctx_size)
        self.resident[model] = None
        return secs


class Agent:
    def __init__(self, profile: Profile, client: Lemonade | None = None, mode: str = "router",
                 system_prompt: str = SYSTEM_PROMPT, temperature: float = 0.2):
        if mode not in ("router", "swap"):
            raise ValueError("mode must be 'router' or 'swap'")
        self.profile = profile
        self.client = client or Lemonade(profile.base, profile.api_key())
        self.mode = mode
        self.system_prompt = system_prompt
        self.temperature = temperature
        self.policy = build_policy(profile, "rules")
        self.swap = SwapManager(self.client, profile) if mode == "swap" else None

    def _call(self, messages: list[dict]) -> tuple[ChatResult, str | None, float | None]:
        if self.mode == "router":
            res = self.client.chat(self.profile.router_name, messages, tools.schemas(), route_trace=True,
                                   temperature=self.temperature)
            return res, res.route, None
        text, imgs = last_user_text(messages)
        decision = route_locally(self.policy, text, imgs, True)
        load_s = self.swap.ensure(decision["route_to"])
        res = self.client.chat(decision["route_to"], messages, tools.schemas(), temperature=self.temperature)
        return res, decision["matched_rule"], load_s

    def run(self, prompt: str | list, history: list[dict] | None = None) -> AgentResult:
        """prompt: a string, or an OpenAI content list (text + image_url parts) for vision requests."""
        messages = [{"role": "system", "content": self.system_prompt}] + list(history or [])
        messages.append({"role": "user", "content": prompt})
        steps: list[StepLog] = []
        for _ in range(MAX_STEPS):
            res, route, load_s = self._call(messages)
            try:
                stats = self.client.stats()
            except Exception:
                stats = {}
            log = StepLog(route=route, model=res.model, seconds=res.seconds, stats=stats, load_seconds=load_s)
            steps.append(log)
            msg = dict(res.message)
            msg.setdefault("role", "assistant")
            messages.append(msg)
            calls = msg.get("tool_calls") or []
            if not calls:
                return AgentResult(answer=(msg.get("content") or "").strip(), steps=steps, messages=messages)
            for call in calls:
                fn = call.get("function", {})
                result = tools.dispatch(fn.get("name"), fn.get("arguments"))
                log.tool_steps.append(tools.TraceStep.from_call(fn.get("name"), fn.get("arguments"), result))
                messages.append({"role": "tool", "tool_call_id": call.get("id"), "name": fn.get("name"),
                                 "content": tools.compact_result(result)})
        return AgentResult(answer="Stopped after the step limit without a final answer.", steps=steps,
                           messages=messages)


def result_to_json(res: AgentResult) -> str:
    return json.dumps({
        "answer": res.answer,
        "steps": [{"route": s.route, "model": s.model, "seconds": round(s.seconds, 3), "load_seconds": s.load_seconds,
                   "stats": s.stats, "tools": [t.__dict__ for t in s.tool_steps]} for s in res.steps],
    }, indent=2, default=str)
