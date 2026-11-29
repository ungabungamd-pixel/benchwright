"""The ground-vehicle path: one request for an RC car, truck or rover in, a buildable project out, in the same
folders as a drone.

   1 requirements   the request -> a GroundSpec (model, checked against the words; rules as the fallback)
   2 concept        bought ready-to-run vehicle plus printed parts, or nothing fits
   3 chassis        the printed parts (bumper cover, pin tethers) in CadQuery, sized for each vehicle's track
   4 verify         every catalog vehicle through the same engcalc checks (screen.py)
   5 optimise       pick: with no budget in the request, the cheapest design that meets every requirement
   6 manual         renders, the build book, the radio set-up sheet

Nothing is bought and no shop is signed in to: carts.md lists the pages that were read, with price and stock.
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict
from pathlib import Path
from typing import Callable

from ..ledger import Ledger
from ..state import Design
from . import screen as GS
from .spec import GroundSpec, build_spec, catalog

STAGES = ["requirements", "concept", "chassis", "verify", "optimise", "manual"]

CONCEPT_SYSTEM = ("You are the concept engineer for a small ground vehicle. In two short sentences, say what kind of "
                  "vehicle fits this spec and why. Do not invent numbers that are not in the spec.")


def stage(ledger: Ledger, name: str, title: str = "") -> None:
    ledger.stage = name
    ledger.emit("stage", name=name, index=STAGES.index(name) + 1, of=len(STAGES), title=title or name)


def _filament() -> dict:
    p = Path(__file__).resolve().parent.parent / "data" / "drone_parts.json"
    return json.loads(p.read_text(encoding="utf-8"))["filaments"]["tpu"]


def stated(spec: GroundSpec) -> list[dict]:
    out = []
    if spec.min_speed_kmh:
        out.append({"id": "REQ-SPEED", "label": "Faster than " + (spec.outrun + "s" if spec.outrun else "asked"),
                    "value": spec.min_speed_kmh, "source_text": "faster than a dog" if spec.outrun else
                    f"{spec.min_speed_kmh:g} km/h"})
    if spec.terrain != "pavement":
        out.append({"id": "REQ-FIELD", "label": "Runs in fields", "value": spec.grass_mm,
                    "source_text": "in fields"})
    out.append({"id": "REQ-CONTROL", "label": "Remote controlled", "value": spec.control,
                "source_text": "remote controlled or autonomous" if "autonomous" in spec.request.lower()
                else "remote"})
    if spec.budget_usd:
        out.append({"id": "REQ-BUDGET", "label": "Total cost", "value": spec.budget_usd,
                    "source_text": f"${spec.budget_usd:g}"})
    return out


def choose(designs: dict, spec: GroundSpec, ledger: Ledger) -> tuple[str, bool]:
    """The no-budget rule: with no budget in the request, the cheapest design that meets every requirement. With a
    budget, the fastest design on the terrain asked for that meets every requirement, the budget among them."""
    ok = {k: d for k, d in designs.items() if not d.failed}
    if ok:
        if not spec.budget_usd:
            pick = min(ok, key=lambda k: (ok[k].cost(), -(ok[k].numbers.get("v_field_kmh") or 0)))
            ledger.emit("note", msg=f"no budget in the request, so the cheapest design that meets every requirement "
                                    f"was chosen: {pick} at ${ok[pick].cost():.2f}")
        else:
            pick = max(ok, key=lambda k: (ok[k].numbers.get("v_field_kmh") or 0, -ok[k].cost()))
            ledger.emit("note", msg=f"budget ${spec.budget_usd:g}: the fastest design within it that meets every "
                                    f"requirement was chosen: {pick}")
        return pick, True
    pick = min(designs, key=lambda k: (len(designs[k].failed), designs[k].cost()))
    ledger.emit("note", msg=f"no vehicle meets every requirement; the closest is {pick}")
    return pick, False


def save(design: Design, designs: dict, ledger: Ledger, out: Path) -> None:
    data = {"spec": design.spec.to_dict(), "variant": design.variant, "parts": design.parts,
            "numbers": design.numbers, "chassis": {k: {kk: vv for kk, vv in v.items() if kk != "shape"}
                                                    for k, v in design.chassis.items()},
            "bom": [asdict(b) | {"total": b.total} for b in design.bom], "cost_usd": design.cost(),
            "mass_g": design.mass_g(), "checks": [asdict(c) for c in design.checks], "scores": design.scores,
            "files": design.files}
    (out / "design.json").write_text(json.dumps(data, indent=1, default=str), encoding="utf-8")
    (out / "variants.json").write_text(json.dumps(
        {k: {"cost_usd": d.cost(), "v_field_kmh": d.numbers.get("v_field_kmh"),
             "failed": [c.id for c in d.failed], "requirements": d.numbers.get("requirements")}
         for k, d in designs.items()}, indent=1, default=str), encoding="utf-8")
    (out / "calculations.md").write_text(ledger.trace_markdown(), encoding="utf-8")
    ledger.save(out / "calculations.jsonl")


def infeasible_text(design: Design, designs: dict) -> str:
    L = ["# No vehicle meets every requirement", "",
         "Benchwright stopped before writing the build book, because it will not ship a design that breaks something "
         "you asked for. For each vehicle in the catalog, what it misses:", ""]
    for k, d in sorted(designs.items(), key=lambda kv: kv[1].cost()):
        L.append(f"- **{d.parts['vehicle']['name']}** (${d.cost():.0f}): "
                 + "; ".join(c.message for c in d.failed))
    L += ["", "Add a vehicle to `benchwright/design/data/rc_vehicles.json` with its published numbers, or change "
          "the request.", ""]
    return "\n".join(L)


def run(text: str, out: Path, llm=None, sink: Callable[[dict], None] | None = None, spec: GroundSpec | None = None,
        **_ignored) -> tuple[Design, Ledger, dict]:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    ledger = Ledger(sink)
    if llm is not None:
        llm.on_call = lambda c: ledger.emit("model", name=c.get("name"), role=c.get("role"), model=c.get("model"),
                                            seconds=c.get("seconds"), error=c.get("error"),
                                            answer=(c.get("answer") or "")[:400], sent=(c.get("sent") or "")[:400],
                                            loaded=c.get("loaded"), load_seconds=c.get("load_seconds"),
                                            evicted=c.get("evicted"))
    t0 = time.time()
    ledger.emit("run", request=text, mode=getattr(llm, "mode", "offline"), path="ground",
                profile=getattr(getattr(llm, "profile", None), "name", None),
                roles={r: getattr(llm, "profile").model_for(r) for r in ("general",)}
                if getattr(llm, "profile", None) else None)
    stage(ledger, "requirements", "reading the request")
    if spec is None:
        spec, notes = build_spec(text, llm)
        for n in notes + spec.notes:
            ledger.emit("note", msg=n)
    ledger.emit("spec", spec={k: v for k, v in spec.to_dict().items() if k != "request"})
    ledger.emit("requirements", stated=stated(spec), allowed=[], out_of_scope=[])

    stage(ledger, "concept", "choosing the vehicle family")
    concept = {"vehicle": "a ready-to-run RC " + spec.kind + " bought whole, with printed dog-safety parts",
               "why_bought": "the request asks for commercially available parts, and a ready-to-run car is the "
                             "cheapest way to buy a matched motor, ESC, servo, radio and chassis"}
    note = llm.say("general", CONCEPT_SYSTEM, json.dumps(spec.to_dict()), name="concept") if llm else None
    concept["why"] = note or (f"A {spec.terrain}-capable RC {spec.kind} on {spec.control} control; the top speed "
                              f"target is {spec.min_speed_kmh:g} km/h on the terrain asked for ({spec.speed_basis})."
                              if spec.min_speed_kmh else f"A {spec.terrain}-capable RC {spec.kind}.")
    ledger.emit("concept", concept=concept)

    from . import cad as GC                     # CadQuery only when a run draws parts
    cat = catalog()
    stage(ledger, "chassis", "printed parts for each vehicle")
    fil = _filament()
    parts_by_track = {}
    for veh in cat["vehicles"]:
        tr = veh.get("track_mm") or veh["size_mm"][1]
        if tr not in parts_by_track:
            parts_by_track[tr] = GC.build(tr, out / "cad" / f"track_{int(tr)}", ledger, fil)
    stage(ledger, "verify", "every vehicle through the same checks")
    designs = {}
    for veh in cat["vehicles"]:
        tr = veh.get("track_mm") or veh["size_mm"][1]
        d = GS.evaluate(spec, veh, cat, ledger, parts_by_track[tr])
        d.chassis = parts_by_track[tr]
        d.numbers["concept"] = concept
        designs[veh["id"]] = d
        ledger.emit("candidate", id=veh["id"], name=veh["name"], cost_usd=d.cost(), priced=d.numbers.get("priced"),
                    v_field_kmh=d.numbers.get("v_field_kmh"), failed=[c.id for c in d.failed])
    stage(ledger, "optimise", "the cheapest that does the job")
    pick, feasible = choose(designs, spec, ledger)
    design = designs[pick]
    design.numbers["candidates"] = [
        {"id": k, "name": d.parts["vehicle"]["name"], "cost_usd": d.cost(), "priced": d.numbers.get("priced"),
         "price_gaps": d.numbers.get("price_gaps"), "currency": d.parts["vehicle"]["currency"],
         "list_price": d.parts["vehicle"]["price"],
         "v_field_kmh": d.numbers.get("v_field_kmh"), "v_pavement_kmh": d.numbers.get("v_pavement_kmh"),
         "failed": [{"id": c.id, "message": c.message} for c in d.failed], "chosen": k == pick}
        for k, d in sorted(designs.items(), key=lambda kv: kv[1].cost())]
    design.numbers["selection_rule"] = ("no budget in the request: the cheapest design that meets every requirement"
                                        if not spec.budget_usd else "budget given: the fastest design within it")
    ledger.emit("chosen", id=pick, feasible=feasible, cost_usd=design.cost())
    from .. import requirements as RQ
    if not feasible:
        (out / "requirements_not_met.md").write_text(infeasible_text(design, designs), encoding="utf-8")
        design.files["requirements_not_met"] = str(out / "requirements_not_met.md")
        ledger.emit("infeasible", unmet=[{k: r[k] for k in ("id", "label", "want", "measured", "unit", "margin")}
                                         for r in RQ.unmet(design)])
    save(design, designs, ledger, out)

    from . import outputs as GO
    stage(ledger, "manual", "renders, build book and set-up sheet")
    GO.render(design, out / "renders")
    if feasible:
        GO.build_book(design, out / "manual")
    GO.setup_sheets(design, out)
    ledger.emit("done", seconds=round(time.time() - t0, 1), variant=design.variant, cost_usd=design.cost(),
                mass_g=design.mass_g(), v_field_kmh=design.numbers.get("v_field_kmh"),
                failed=[c.id for c in design.failed], files=design.files)
    from .. import trace as TR
    TR.write(ledger.events, out)
    GO.report(design, designs, ledger, out)
    save(design, designs, ledger, out)
    (out / "events.jsonl").write_text("\n".join(json.dumps(e, default=str) for e in ledger.events) + "\n",
                                      encoding="utf-8")
    pk = GO.package(design, ledger.events, out)
    ledger.emit("package", dir=str(pk["dir"]), zip=str(pk["zip"]))
    save(design, designs, ledger, out)
    return design, ledger, {"chosen": design, "designs": designs}
