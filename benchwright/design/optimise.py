"""Stage 10: iterate. The base design is rebuilt as variants that lean a different way, each scored the same way:

   cheaper   parts chosen with cost weighted heavily, each filament tried, the cheapest whole design kept
   better    performance and mass weighted heavily (flight time and thrust-to-weight margins)
   sexier    ASA or nylon-carbon, whichever scores best on looks

Scores (all explicit, all in design.scores):
   cost_usd        sum of the bill of materials
   performance     0-10: flight time and thrust-to-weight against their targets (capped at 1.5x)
   mass_g          the bill of materials
   looks           0-10: the vision model's score of the render, or offline a fixed rule (compactness, symmetry,
                   covered electronics, wires routed along the arms); the rule is stated in the report
   errors          failed error-level checks (a variant with any is never chosen)
   overall         weighted sum of the normalised scores with the request's weights

With a budget in the request, the passing variant with the best overall score is chosen. Without one, the cheapest
variant that passes every check is chosen: a request that names no budget gets the cheapest way to do the job.
"""
from __future__ import annotations

import copy
import json
import math
from dataclasses import replace
from pathlib import Path

from . import render as R
from .catalog import LocalCatalog
from .ledger import Ledger
from .llm import DesignLLM
from .state import Design

VARIANTS = {
    "cheaper": {"weights": {"cost": 4.0, "mass": 0.3, "perf": 0.5}, "materials": ["petg", "asa", "pa-cf"],
                "keep": "cost"},
    "better": {"weights": {"cost": 0.3, "mass": 1.5, "perf": 3.0}, "materials": ["pa-cf"], "keep": "performance"},
    "sexier": {"weights": None, "materials": ["asa", "pa-cf"], "keep": "looks"},
}

LOOKS_SYSTEM = ("You judge how good a drone design looks in a render, like a product designer. Score 0 to 10 for "
                "proportion, tidiness (covered electronics, wires routed along arms) and how finished it looks. "
                "Answer only JSON.")
LOOKS_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["score", "why"],
                "properties": {"score": {"type": "number"}, "why": {"type": "string"}}}
WEIGHTS_SYSTEM = ("From the user's request, how much does each objective matter for this drone, 0 to 3? cost, "
                  "performance (flight time and thrust), mass, looks. Answer only JSON.")
WEIGHTS_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["cost", "performance", "mass", "looks"],
                  "properties": {k: {"type": "number"} for k in ("cost", "performance", "mass", "looks")}}


def objective_weights(design: Design, llm: DesignLLM | None) -> dict:
    t = design.spec.request.lower()
    w = {"cost": 1.0, "performance": 1.0, "mass": 0.5, "looks": 0.5}
    if any(k in t for k in ("cheap", "budget", "low cost", "inexpensive")):
        w["cost"] = 2.5
    if any(k in t for k in ("fast", "long", "endurance", "race", "freestyle", "powerful")):
        w["performance"] = 2.0
    if any(k in t for k in ("light", "small", "compact")):
        w["mass"] = 1.5
    if any(k in t for k in ("sexy", "beautiful", "pretty", "sleek", "looks", "cool")):
        w["looks"] = 2.0
    src = "rules"
    if llm is not None:
        m = llm.ask_json("helper", WEIGHTS_SYSTEM, design.spec.request, WEIGHTS_SCHEMA, name="objective_weights")
        if isinstance(m, dict) and all(isinstance(m.get(k), (int, float)) and 0 <= m[k] <= 3 for k in w) \
                and sum(m[k] for k in w) > 0:
            w, src = {k: float(m[k]) for k in w}, "model"
    w["source"] = src
    return w


def looks_rule(design: Design) -> tuple[float, str]:
    """Offline looks score: a stated rule, not taste. 10 = compact, covered, tidy."""
    L, N = design.layout, design.numbers
    s = 3.0
    why = []
    if "canopy" in design.chassis:
        s += 1.5
        why.append("electronics under a canopy")
    rp = design.parts["prop"]["diameter_in"] * 25.4 / 2
    stretch = (L["radius_mm"] - rp) / rp            # how far motors sit beyond their own prop radius
    if stretch < 0.9:
        s += 1.5
        why.append("tight motor circle")
    elif stretch > 1.4:
        s -= 1.0
        why.append("long arms for the prop size")
    if N.get("arm_kind") == "tube":
        s += 0.5
        why.append("carbon tube arms")
    if design.spec.frame_material == "asa":
        s += 1.0
        why.append("ASA prints with a matte finish")
    elif design.spec.frame_material == "pa-cf":
        s += 0.8
        why.append("nylon-carbon prints with a matte carbon finish")
    off = math.hypot(*N.get("cg_mm", [0, 0])[:2])
    if off < 1:
        s += 0.5
        why.append("balanced")
    return max(0.0, min(10.0, s)), ", ".join(why)


def score(design: Design, llm: DesignLLM | None, render_png: Path | None) -> dict:
    N, spec = design.numbers, design.spec
    perf = 5 * min(N["flight_min"] / spec.flight_time_min, 1.5) / 1.5 * 2 * 0.5 + \
        5 * min(N["tw"] / spec.tw_target, 1.5) / 1.5 * 2 * 0.5
    looks, why, src = None, "", "rule"
    if llm is not None and render_png is not None:
        m = llm.ask_json("vision", LOOKS_SYSTEM, f"Score this {N.get('concept', {}).get('airframe', 'drone')}.",
                         LOOKS_SCHEMA, name=f"looks_{design.variant}", images=[str(render_png)])
        ok = isinstance(m, dict) and isinstance(m.get("score"), (int, float)) and 0 <= m["score"] <= 10
        if ok:
            looks, why, src = float(m["score"]), str(m.get("why", ""))[:300], "vision model"
        from . import specialists as SP
        SP._gate(f"looks_{design.variant}", "vision", [("score 0 to 10 with a reason", ok,
                 f"{m.get('score')}: {str(m.get('why', ''))[:120]}" if isinstance(m, dict) else "no score came back")],
                 "model" if ok else "rules", f"render {Path(render_png).name}",
                 "the score ranks the variants' looks" if ok else "looks rule used")
    if looks is None:
        looks, why = looks_rule(design)
    sc = {"cost_usd": design.cost(), "performance": round(perf, 2), "mass_g": design.mass_g(),
          "looks": round(looks, 1), "looks_why": why, "looks_source": src, "errors": len(design.failed),
          "flight_min": round(N["flight_min"], 1), "tw": round(N["tw"], 2)}
    design.scores.update(sc)
    return sc


def _overall(scores: dict[str, dict], w: dict) -> None:
    costs = [s["cost_usd"] for s in scores.values()]
    masses = [s["mass_g"] for s in scores.values()]
    for s in scores.values():
        c = 10 * min(costs) / s["cost_usd"]
        m = 10 * min(masses) / s["mass_g"]
        tot = w["cost"] + w["performance"] + w["mass"] + w["looks"] or 1.0
        s["overall"] = round((w["cost"] * c + w["performance"] * s["performance"] + w["mass"] * m
                              + w["looks"] * s["looks"]) / tot - 5 * s["errors"], 2)


def optimise(base: Design, cat: LocalCatalog, ledger: Ledger, out: Path, llm: DesignLLM | None = None) -> dict:
    from .pipeline import build
    w = objective_weights(base, llm)
    ledger.emit("objectives", weights=w)
    designs = {"base": base}
    for name, v in VARIANTS.items():
        tried = []
        for mat in v["materials"]:
            spec = replace(copy.deepcopy(base.spec), frame_material=mat)
            d = Design(spec, variant=name)
            c0 = dict(base.numbers.get("concept") or {})
            if c0.get("structure"):          # the base concept names the base material; this variant prints in mat
                c0["structure"] = c0["structure"].replace(base.spec.frame_material.upper(), mat.upper(), 1)
            d.numbers["concept"] = c0
            ledger.stage = "optimise"
            ledger.emit("variant", name=name, material=mat, weights=v["weights"])
            try:
                build(d, cat, ledger, out / name / mat, v["weights"])
            except Exception as e:             # one variant failing never stops the run
                ledger.emit("note", msg=f"variant {name} ({mat}) failed: {e}")
                continue
            ledger.stage = "optimise"
            sc = score(d, None, None)
            ledger.emit("variant_done", name=name, material=mat, cost_usd=sc["cost_usd"], mass_g=sc["mass_g"],
                        flight_min=sc["flight_min"], tw=sc["tw"], failed=[c.id for c in d.failed],
                        warned=[c.id for c in d.checks if not c.ok and c.severity != "error"])
            tried.append((len(d.failed), {"cost": sc["cost_usd"], "performance": -sc["performance"],
                                          "looks": -sc["looks"]}[v["keep"]], mat, d))
        if not tried:
            continue
        tried.sort(key=lambda x: (x[0], x[1]))
        best = tried[0][3]
        if len(tried) > 1:
            best.history.append({"stage": "optimise", "note": f"{name}: tried " + ", ".join(
                f"{t[2]} ({'$' if v['keep'] == 'cost' else ''}{abs(t[1]):.1f})" for t in tried) +
                f"; kept {tried[0][2]}"})
        if name == "cheaper" and best.cost() >= base.cost():
            best.history.append({"stage": "optimise", "note": "no design cheaper than the base was found; the "
                                 "base's parts are already the cheapest that meet the targets"})
        designs[name] = best
    scores = {}
    for name, d in designs.items():
        png = R.draw(R.scene(d), out / name / "look.png", elev=24, azim=-52) if d.chassis else None
        d.files["render_look"] = str(png) if png else ""
        scores[name] = score(d, llm, png)
    _overall(scores, w)
    # only designs that pass every check, every stated requirement included, can be chosen
    ok = {k: s for k, s in scores.items() if s["errors"] == 0}
    over = [k for k in ok if designs[k].numbers.get("over_budget")]
    if ok and over:
        # The budget can't be met: the cheapest design that meets every other requirement, whatever the weights say.
        chosen = min(ok, key=lambda k: (ok[k]["cost_usd"], -ok[k]["overall"]))
        ledger.emit("note", msg=f"no design meets the ${base.spec.budget_usd:.0f} budget, so the cheapest that meets "
                                f"every other requirement was chosen: {chosen} at ${ok[chosen]['cost_usd']:.2f}")
    elif ok and not base.spec.budget_usd:
        # No budget in the request: the cheapest design that meets every requirement, whatever the weights say.
        chosen = min(ok, key=lambda k: (ok[k]["cost_usd"], -ok[k]["overall"]))
        ledger.emit("note", msg=f"no budget in the request, so the cheapest design that meets every requirement "
                                f"was chosen: {chosen} at ${ok[chosen]['cost_usd']:.2f}")
    elif ok:
        chosen = max(ok, key=lambda k: ok[k]["overall"])
    else:                                     # none passes: keep the closest, and the run stops after this
        from . import requirements as RQ
        chosen = min(scores, key=lambda k: (len(RQ.unmet(designs[k])), scores[k]["errors"], -scores[k]["overall"]))
        ledger.emit("note", msg="no variant meets every requirement; " + chosen + " came closest")
    for k, d in designs.items():
        bad = [c.id for c in d.failed if c.id.startswith("REQ-")]
        if bad:
            d.history.append({"stage": "optimise", "note": f"{k} rejected: breaks {', '.join(bad)}"})
    for k, d in designs.items():
        d.scores["overall"] = scores[k]["overall"]
    table = [{"variant": k, **{kk: vv for kk, vv in s.items() if kk != "looks_why"}} for k, s in scores.items()]
    ledger.emit("scores", table=table, chosen=chosen, weights=w)
    (out / "variants.json").write_text(json.dumps({"weights": w, "scores": scores, "chosen": chosen}, indent=1),
                                       encoding="utf-8")
    designs[chosen].history.append({"stage": "optimise", "note": f"chose {chosen} of {', '.join(designs)} "
                                    f"(overall {scores[chosen]['overall']})"})
    return {"designs": designs, "scores": scores, "chosen": designs[chosen], "chosen_name": chosen, "weights": w}
