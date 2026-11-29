"""Every engcalc call a design makes, in order, so each number in a report points to the calculator, inputs,
formula and citation that produced it. Also the event log a recorded run replays."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .. import tools as _tools


class CalcFailed(RuntimeError):
    pass


@dataclass
class CalcRecord:
    calc_id: str
    inputs: dict
    outputs: dict          # name -> text ("12.3 W")
    values: dict           # name -> float in the calculator's unit
    citations: list
    stage: str
    warnings: list = field(default_factory=list)


class Ledger:
    """Runs calculators and records them; emits events to listeners (the live view, the run log)."""

    def __init__(self, sink: Callable[[dict], None] | None = None):
        self.calcs: list[CalcRecord] = []
        self.events: list[dict] = []
        self.stage = "setup"
        self.t0 = time.time()
        self._sinks: list[Callable[[dict], None]] = [sink] if sink else []

    def add_sink(self, fn: Callable[[dict], None]) -> None:
        self._sinks.append(fn)

    def emit(self, kind: str, **data: Any) -> dict:
        ev = {"t": round(time.time() - self.t0, 3), "stage": self.stage, "kind": kind, **data}
        self.events.append(ev)
        for s in self._sinks:
            s(ev)
        return ev

    def calc(self, calc_id: str, inputs: dict, output_units: dict | None = None) -> dict[str, float]:
        """Run one calculator; return {output: value}. Raises CalcFailed with engcalc's own fix-it message."""
        r = _tools.run(calc_id, inputs, output_units)
        if not r.get("ok"):
            err = r.get("error", {})
            self.emit("calc_error", calc=calc_id, inputs=inputs, error=err.get("message"), fix=err.get("fix"))
            raise CalcFailed(f"{calc_id}: {err.get('message')} ({err.get('fix')})")
        outs = r.get("outputs", {})
        values = {k: v.get("value") for k, v in outs.items()}
        rec = CalcRecord(calc_id, {k: str(v) for k, v in inputs.items()},
                         {k: v.get("text", str(v.get("value"))) for k, v in outs.items()}, values,
                         [c if isinstance(c, str) else c.get("source", "") for c in r.get("citations", [])],
                         self.stage, list(r.get("warnings", []) or []))
        self.calcs.append(rec)
        self.emit("calc", calc=calc_id, inputs=rec.inputs,
                  outputs={k: rec.outputs[k] for k in list(rec.outputs)[:6]}, warnings=rec.warnings)
        return values

    def save(self, path: Path) -> None:
        with path.open("w", encoding="utf-8") as f:
            for ev in self.events:
                f.write(json.dumps(ev, default=str) + "\n")

    def trace_markdown(self) -> str:
        lines = ["# Calculations", "",
                 f"This run made {len(self.calcs)} engcalc calculations with {len({c.calc_id for c in self.calcs})} "
                 "calculators. The first part says what each calculator does, its formula, its sources and its last "
                 "result in this run. The second part lists every run in order with its inputs and outputs.", "",
                 "## What each calculator does", ""]
        try:
            from engcalc.core.registry import default_registry
            reg = default_registry()
        except Exception:                       # engcalc always ships with Benchwright; keep the trace if it can't load
            reg = None
        seen: dict[str, list] = {}
        for c in self.calcs:
            seen.setdefault(c.calc_id, []).append(c)
        for cid, runs in seen.items():
            spec = None
            if reg is not None:
                try:
                    spec = reg.get(cid)
                except Exception:
                    spec = None
            last = runs[-1]
            lines.append(f"### `{cid}`" + (f": {spec.title}" if spec is not None else ""))
            lines.append("")
            if spec is not None and spec.formula:
                lines.append("Formula: " + "; ".join(f"`{f}`" for f in spec.formula))
                lines.append("")
            outs = ", ".join(f"{k} = {v}" for k, v in list(last.outputs.items())[:4])
            lines.append(f"Ran {len(runs)} time{'s' if len(runs) != 1 else ''} (stages: "
                         f"{', '.join(sorted({r.stage for r in runs}))}). Last result: {outs}.")
            lines.append("")
            srcs = [s for s in dict.fromkeys(last.citations) if s]
            if srcs:
                lines.append("Sources: " + "; ".join(srcs))
                lines.append("")
        lines += ["## Every run, in order", "",
                  "| # | stage | calculator | inputs | key outputs |", "|---|---|---|---|---|"]
        for i, c in enumerate(self.calcs, 1):
            ins = ", ".join(f"{k}={v}" for k, v in c.inputs.items())
            outs = ", ".join(f"{k}={v}" for k, v in list(c.outputs.items())[:4])
            lines.append(f"| {i} | {c.stage} | `{c.calc_id}` | {ins} | {outs} |")
        return "\n".join(lines)
