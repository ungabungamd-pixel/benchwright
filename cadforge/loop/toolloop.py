"""Generic one-tool-call-per-turn loop for the planner and the interface designer (propose until the validator
accepts, then finalize). Handlers return (payload, done). Budgets: proposals, turns, wall clock. Applies the §3.0
repeat-call rule (3rd identical call -> nudge, 4th -> stop) and the retry table via turns.llm_turn."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from forge_interfaces.llm import LLMClient

from cadforge.loop.stuck import RepeatCallDetector
from cadforge.loop.tools import tool_names
from cadforge.loop.turns import Conversation, TurnPolicy, llm_turn, parse_reply

Handler = Callable[[dict], tuple[dict, bool]]


@dataclass
class LoopResult:
    done: bool
    turns: int = 0
    calls: dict[str, int] = field(default_factory=dict)
    stop_reason: str | None = None


def run_tool_loop(llm: LLMClient, system: str, user: str, tools: list[dict], handlers: dict[str, Handler], *,
                  model: str, temperature: float, max_turns: int, wall_s: float, budget_tool: str | None = None,
                  budget_n: int | None = None, log_path: Path | None = None, policy: TurnPolicy | None = None,
                  clock: Callable[[], float] = time.monotonic, max_tokens: int = 8192) -> LoopResult:
    names = tool_names(tools)
    conv = Conversation(system, user)
    rep = RepeatCallDetector()
    res = LoopResult(done=False)
    pol = policy or TurnPolicy(max_tokens=max_tokens, health=getattr(llm, "healthy", None))
    t0 = clock()

    def log(**ev: Any) -> None:
        if log_path is None:
            return
        log_path.parent.mkdir(parents=True, exist_ok=True)
        ev["t"] = round(time.time(), 3)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(ev, default=str)[:20000] + "\n")

    while True:
        if res.turns >= max_turns:
            res.stop_reason = f"turn budget {max_turns} used"
            break
        if clock() - t0 >= wall_s:
            res.stop_reason = f"wall budget {wall_s:.0f} s used"
            break
        if budget_tool and budget_n is not None and res.calls.get(budget_tool, 0) >= budget_n:
            res.stop_reason = f"{budget_tool} budget {budget_n} used"
            break
        turn = llm_turn(llm, conv.messages, model=model, temperature=temperature, tools=tools, policy=pol)
        res.turns += 1
        call = parse_reply(turn.result, names)
        log(ev="turn", n=res.turns, flags=turn.flags, source=call.source, tool=call.name, error=call.error,
            usage=turn.result.get("usage"), args=json.dumps(call.args)[:6000] if call.args is not None else None,
            content=(turn.result.get("content") or "")[:1500])
        conv.add_assistant(turn.result, call if call.source != "none" else None)
        if call.source == "none":
            conv.add_user("Reply with exactly ONE tool call.")
            continue
        if call.error:
            conv.add_tool_result(call, {"error": call.error})
            continue
        r = rep.observe(call.name, call.args)
        if r == "stop":
            conv.add_tool_result(call, {"error": "stopped: the same call 4 times in a row"})
            res.stop_reason = "identical tool call 4 times in a row"
            break
        res.calls[call.name] = res.calls.get(call.name, 0) + 1
        try:
            payload, done = handlers[call.name](call.args)
        except Exception as e:   # noqa: BLE001 - a handler bug must not look like model success
            payload, done = {"error": f"harness error in {call.name}: {type(e).__name__}: {e}"}, False
        if r == "nudge":
            payload = {**payload, "harness": "You repeated the same call 3 times; change approach."}
        log(ev="result", tool=call.name, done=done, payload=payload)
        conv.add_tool_result(call, payload)
        if done:
            res.done = True
            break
    log(ev="end", done=res.done, turns=res.turns, reason=res.stop_reason, calls=res.calls)
    return res
