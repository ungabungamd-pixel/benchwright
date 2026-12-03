"""The live view: one line per event, as the run happens (or as a recorded run is replayed for a screen capture).

    benchwright design "..."              prints this as it works
    benchwright replay RUN_DIR --speed 4  plays a recorded run's events back at 4x, no model or GPU needed
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

STAGE_N = 11


class Style:
    def __init__(self, color: bool | None = None):
        if color is None:
            color = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None
        self.on = color

    def __call__(self, code: str, text: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.on else text

    def dim(self, t): return self("2", t)
    def bold(self, t): return self("1", t)
    def ok(self, t): return self("32", t)
    def bad(self, t): return self("31", t)
    def warn(self, t): return self("33", t)
    def acc(self, t): return self("38;5;208", t)
    def blue(self, t): return self("36", t)


class Live:
    """Callable sink for Ledger events."""

    def __init__(self, out=None, verbose: bool = True, color: bool | None = None, calcs: bool = True):
        self.out = out or sys.stdout
        self.s = Style(color)
        self.verbose = verbose
        self.calcs = calcs
        self.n_calc = 0
        self.last_stage = None
        self.in_variant = False
        self.loops = 0

    def p(self, line: str = "") -> None:
        print(line, file=self.out, flush=True)

    def __call__(self, ev: dict) -> None:
        s, k = self.s, ev.get("kind")
        t = f"{ev.get('t', 0):6.1f}s"
        if self.in_variant:                  # a variant's rebuild collapses to one line
            if k == "loop":
                self.loops += 1
                return
            if k == "calc":
                self.n_calc += 1
                return
            if k in ("stage", "checks", "board", "harness", "screen", "spec", "concept", "multirotor"):
                return
        if k == "variant_done":
            fails = ev.get("failed") or []
            self.p(f"         variant {s.bold(ev.get('name'))} in {ev.get('material')}: ${ev.get('cost_usd'):.0f}, "
                   f"{ev.get('mass_g'):.0f} g, {ev.get('flight_min'):.1f} min, T/W {ev.get('tw'):.1f}"
                   + s.dim(f", {self.loops} mass loop{'s' if self.loops != 1 else ''}")
                   + (s.bad(f", failing {', '.join(fails)}") if fails else
                      s.ok(", no check fails") + s.dim(f", warnings: {', '.join(ev['warned'])}")
                      if ev.get("warned") else s.ok(", all checks pass")))
            self.in_variant = False
            return
        if k == "run":
            self.p(s.bold(s.acc("BENCHWRIGHT")) + s.dim(f"  mode: {ev.get('mode')}"))
            self.p(s.bold(f'> {ev.get("request")}'))
        elif k == "stage":
            key = (ev.get("name"), ev.get("title"))
            if key == self.last_stage:
                return
            self.last_stage = key
            idx = ev.get("index") or 0
            self.p("")
            self.p(s.dim(t) + "  " + s.acc(f"[{idx:>2}/{ev.get('of') or STAGE_N}]") + " " + s.bold(ev.get("title", ev.get("name"))))
        elif k == "spec" and "needs" in (ev.get("spec") or {}):              # the general path
            sp = ev["spec"]
            self.p(f"         {s.bold(sp.get('title'))}: " + (", ".join(
                f"{n['label'].lower()} {n['op']} {n['value']:g} {n['unit']}" if isinstance(n['value'], (int, float))
                else n["label"] for n in sp.get("needs", [])) or "no numbers stated")
                + (f"; features: {', '.join(sp['flags'])}" if sp.get("flags") else ""))
        elif k == "breakdown":
            for it in ev.get("items", []):
                self.p(f"         {it['name']} ({it['block']})" + s.dim(f"  {it['origin']}; source: {it['source']}"))
        elif k == "parts_functions":
            self.p(s.dim(f"         {len(ev.get('rows', []))} parts with their functions"))
        elif k == "screen" and ev.get("subassembly"):
            ok = ev.get("passed") or []
            self.p(f"         {ev['subassembly']}: {ev.get('what')}: {len(ok)} of {len(ok) + len(ev.get('failed') or [])} pass")
        elif k == "layout":
            lay = ev.get("layout", {})
            self.p(f"         layout: {lay.get('material', '').upper()}, {lay.get('lid')} lid, ports {lay.get('ports_face')}, "
                   f"{lay.get('mount')}" + (", vents" if lay.get("vents") else ""))
        elif k == "learned":
            self.p(s.acc(f"         learned formula {ev.get('id')}") + s.dim(f": {ev.get('value'):.4g} {ev.get('unit')}"))
        elif k == "not_grounded":
            self.p(s.warn(f"         could not ground: {ev.get('topic')} ({ev.get('why')})"))
        elif k == "requirements_trace":
            for r in ev.get("rows", []):
                mark = s.ok("PASS") if r["ok"] else (s.warn("GAP ") if r.get("gap") is not None else s.bad("FAIL"))
                self.p(f"         {mark} {r['id']}: {r['label']} = {r['measured']}")
        elif k == "spec" and (ev.get("spec") or {}).get("terrain"):        # a ground vehicle
            sp = ev["spec"]
            self.p(f"         spec: {sp.get('kind')}, {sp.get('control')} control, {sp.get('terrain')}"
                   + (f", at least {sp['min_speed_kmh']:g} km/h" if sp.get("min_speed_kmh") else "")
                   + (f", budget ${sp['budget_usd']:g}" if sp.get("budget_usd") else ", no budget"))
        elif k == "spec":
            sp = ev.get("spec", {})
            bits = [f"{sp.get('rotors')} rotors", f"use {sp.get('use')}"]
            if sp.get("payload_g"):
                bits.append(f"payload {sp['payload_g']:g} g")
            bits += [f"{sp.get('flight_time_min'):g} min", f"T/W {sp.get('tw_target'):g}"]
            if sp.get("gps"):
                bits.append("GPS")
            if sp.get("fpv_camera") not in (None, "none"):
                bits.append(f"{sp['fpv_camera']} FPV")
            self.p("         spec: " + ", ".join(bits))
            src = sp.get("source") or {}
            if src:
                self.p(s.dim("         read by: " + ", ".join(f"{f}={v}" for f, v in src.items())))
        elif k == "concept":
            c = ev.get("concept", {})
            self.p(f"         {c['vehicle']}" if c.get("vehicle") else f"         {c.get('airframe')}: {c.get('structure')}")
            if c.get("why"):
                self.p(s.dim(f"         {c['why'][:160]}"))
        elif k == "model":
            if ev.get("error"):
                self.p(s.warn(f"         model {ev.get('model')} ({ev.get('name')}): {ev['error'][:120]}"))
            else:
                ans = " ".join((ev.get("answer") or "").split())
                self.p(s.blue(f"         model {ev.get('model')} -> {ev.get('name')}") +
                       s.dim(f" ({ev.get('seconds') or 0:.1f}s) {ans[:110]}"))
        elif k == "calc":
            self.n_calc += 1
            if self.calcs:
                outs = ", ".join(f"{a} {b}" for a, b in list((ev.get("outputs") or {}).items())[:2])
                self.p(s.dim(f"         engcalc {ev.get('calc')}: {outs[:110]}"))
        elif k == "calc_error":
            self.p(s.warn(f"         engcalc {ev.get('calc')} refused: {ev.get('error')}"))
        elif k == "screen":
            self.p(f"         screened {ev.get('combos')} part combinations, {ev.get('feasible')} meet every target")
        elif k == "multirotor":
            pass
        elif k == "board":
            name = f"power board {ev['board_kind']}" if ev.get("board_kind") else "motor power stage board"
            five = f"5 V from {ev['five_v']}, " if ev.get("five_v") else ""
            self.p(f"         {name} {ev['size'][0]:g} x {ev['size'][1]:g} mm, "
                   f"{five}DRC findings {ev.get('drc')}, ERC errors {ev.get('erc_errors')}")
        elif k == "harness":
            self.p(f"         harness: {ev.get('wires')} wires, {ev.get('mass_g')} g, gauges "
                   + ", ".join(f"{g} AWG" for g in ev.get("gauges", [])))
        elif k == "checks":
            for c in ev.get("items", []):
                mark = s.ok("PASS") if c["ok"] else (s.bad("FAIL") if c["severity"] == "error" else s.warn("WARN"))
                self.p(f"         {mark} {c['id']}: {c['message'][:120]}")
        elif k == "loop":
            self.p(s.acc("         <- back to ") + s.bold(ev.get("to", "")) + s.dim(f": {ev.get('reason', '')[:140]}"))
        elif k == "objectives":
            w = ev.get("weights", {})
            self.p("         weights: " + ", ".join(f"{a} {b}" for a, b in w.items()))
        elif k == "variant":
            self.in_variant, self.loops = True, 0
        elif k == "scores":
            self.in_variant = False
            self.p("")
            self.p(f"         {'variant':<9}{'cost':>9}{'mass':>9}{'flight':>9}{'T/W':>6}{'perf':>6}{'looks':>7}"
                   f"{'overall':>9}")
            for r in ev.get("table", []):
                line = (f"         {r['variant']:<9}{'$' + format(r['cost_usd'], '.0f'):>9}{r['mass_g']:>8.0f}g"
                        f"{r['flight_min']:>7.1f}mn{r['tw']:>6.1f}{r['performance']:>6.1f}{r['looks']:>7.1f}"
                        f"{r['overall']:>9.2f}")
                self.p(s.bold(s.acc(line)) if r["variant"] == ev.get("chosen") else line)
            self.p(f"         chose {s.bold(ev.get('chosen'))}")
        elif k == "candidate":
            fails = ev.get("failed") or []
            v = ev.get("v_field_kmh")
            self.p(f"         {ev.get('name', '')[:60]}: "
                   + (f"${ev.get('cost_usd', 0):.0f}" if ev.get("priced", True) else "not fully priced")
                   + (f", {v:g} km/h on the ground asked for" if v is not None else "")
                   + (s.bad(f", fails {', '.join(fails)}") if fails else s.ok(", passes")))
        elif k == "note":
            self.p(s.dim(f"         note: {ev.get('msg')}"))
        elif k == "verification":
            self.verified = ev.get("verified")
        elif k == "done":
            self.p("")
            fails = ev.get("failed") or []
            if ev.get("unmet") is not None:                                # the general path
                self.p(s.bold(s.ok("DONE")) + f": {self.n_calc} engcalc calculations, ${ev.get('cost_usd'):.2f}"
                       + (s.bad(f", requirements not met: {', '.join(ev['unmet'])}") if ev.get("unmet") else
                          s.ok(", every stated requirement met")) + (s.bad(f", failing {fails}") if fails else "")
                       + (s.bad(", not verified (see verification.md)") if getattr(self, "verified", None) is False
                          else s.ok(", verified") if getattr(self, "verified", None) else ""))
                return
            self.p(s.bold(s.ok("DONE")) + f": {self.n_calc} engcalc calculations: "
                   f"{ev.get('variant')} variant, ${ev.get('cost_usd'):.0f}, {ev.get('mass_g'):.0f} g, "
                   + (f"{ev['v_field_kmh']:g} km/h" if ev.get("v_field_kmh") is not None else
                      f"{(ev.get('flight_min') or 0):.1f} min") + (s.bad(f", failing {fails}") if fails else ""))
            f = ev.get("files", {})
            for key in ("manual_pdf", "manual_html", "design_json", "board_kicad_pcb", "firmware", "render_iso"):
                if f.get(key):
                    self.p(s.dim(f"         {key}: {f[key]}"))


def replay(run_dir: Path, speed: float = 4.0, calcs: bool = True, max_gap: float = 1.5) -> int:
    path = Path(run_dir) / "events.jsonl" if Path(run_dir).is_dir() else Path(run_dir)
    events = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    live = Live(calcs=calcs)
    prev = 0.0
    for ev in events:
        dt = (ev.get("t", prev) - prev) / max(speed, 0.01)
        if dt > 0:
            time.sleep(min(dt, max_gap))
        prev = ev.get("t", prev)
        live(ev)
    return 0
