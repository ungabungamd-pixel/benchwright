"""One request in, a buildable design out. Each stage reads the design the earlier stages left and adds to it:

   1 requirements   the request -> a spec (model, checked against the text; rules as the fallback)
   2 concept        airframe and layout family from the spec
   3 propulsion     props, motors, battery, ESC, FC: closed-form screen of every catalog combination, best one
                    rechecked through engcalc
   4 power/control  signal and power graph, UART plan, firmware family
   5 placement      motor circle, stack, battery and payload positions
   6 board          power board from carrier-forge blocks, KiCad file, DRC and ERC
   7 chassis        arm sized from thrust, printed parts in CadQuery; harness gauges, lengths and bends
   8 verify         real mass back into sizing (loops to 3 when a part changes), CG, clearances
   9 dfm/bom        printability, bill of materials, firmware starting point
  10 optimise       variants scored on cost, performance, mass and looks (optimise.py)
  11 manual         renders and the step-by-step assembly instructions (render.py, manual.py)
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict
from pathlib import Path
from typing import Callable

from . import board as B, chassis as C, firmware as F, harness as H, propulsion as P, verify as V
from .catalog import LocalCatalog
from .ledger import Ledger
from .llm import DesignLLM
from .spec import DesignSpec, build_spec
from .state import Design

STAGES = ["requirements", "concept", "propulsion", "power", "placement", "board", "chassis", "verify", "dfm",
          "optimise", "manual"]

CONCEPT_SYSTEM = ("You are the concept engineer in a drone design pipeline. In two short sentences, say what kind of "
                  "airframe fits this spec and why. Do not invent numbers that are not in the spec.")


def _ids(design: Design) -> tuple:
    return tuple(design.parts[k]["id"] for k in ("prop", "motor", "battery", "esc", "fc"))


def stage(ledger: Ledger, name: str, title: str = "") -> None:
    ledger.stage = name
    ledger.emit("stage", name=name, index=STAGES.index(name) + 1 if name in STAGES else 0, title=title or name)


def concept(design: Design, llm: DesignLLM | None, ledger: Ledger) -> dict:
    s = design.spec
    names = {3: "Y3 tricopter", 4: "X quadcopter", 6: "flat hexacopter", 8: "flat octocopter"}
    c = {"airframe": names.get(s.rotors, f"{s.rotors}-rotor"), "layout": "X, motors on one circle",
         "structure": f"two {s.frame_material.upper()} plates with {s.rotors} bolted arms, stack in the middle",
         "payload": "hung under the bottom plate on a cradle" if s.payload_g else "none",
         "legs": bool(s.payload_g) or s.use in ("camera", "delivery", "mapping")}
    note = llm.say("general", CONCEPT_SYSTEM, json.dumps(s.to_dict()), name="concept") if llm else None
    c["why"] = note or (f"{c['airframe']}: {s.rotors} rotors carry {s.payload_g:g} g for {s.flight_time_min:g} min "
                        f"with thrust-to-weight {s.tw_target:g}; X layout keeps the battery and payload on the centre "
                        "line.")
    design.numbers["concept"] = c
    ledger.emit("concept", concept=c)
    return c


def _place_claw(design: Design) -> None:
    if design.spec.gripper:
        from . import gripper as GR
        GR.place(design)


def _flush_checks(design: Design, ledger: Ledger, seen: dict, skip: tuple = ()) -> None:
    new = [c for c in design.checks if seen.get(c.id) != (c.ok, c.message) and c.id not in skip]
    for c in new:
        seen[c.id] = (c.ok, c.message)
    if new:
        ledger.emit("checks", variant=design.variant, items=[{"id": c.id, "ok": c.ok, "severity": c.severity,
                                                              "message": c.message} for c in new])


def build(design: Design, cat: LocalCatalog, ledger: Ledger, out: Path, weights: dict | None = None,
          on_stage: Callable[[str], None] | None = None) -> Design:
    """Stages 3 to 9 with the mass loop. Writes CAD, board and firmware files under out."""
    seen: dict = {}
    frame_g = None
    rest_usd = None
    prev_ids = None
    arm = parts = arch = None
    if design.spec.gripper:
        from . import gripper as GR
        stage(ledger, "concept", "sizing the claw")
        GR.size(design, cat, ledger)
        design.numbers["gripper_extra"] = GR.screen_extra(design)
    for loop in range(V.MAX_LOOPS + 1):
        stage(ledger, "propulsion", "sizing the propulsion" + (f" (pass {loop + 1})" if loop else ""))
        screened = P.size(design, cat, ledger, weights, frame_g, rest_usd)
        design.numbers["screen_top"] = screened
        same = _ids(design) == prev_ids
        if not same:
            stage(ledger, "power", "power and control")
            arch = P.control_architecture(design, cat)
            design.numbers["arch"] = arch
            stage(ledger, "placement", "placing everything")
            C.plan_layout(design)
            _place_claw(design)
            from . import sourcing as SO
            ele = SO.decide_electronics(design, cat)
            SO.decide_mechanical(design)
            _msg = (f"electronics: {ele['choice']} ({ele['why']}); mechanical: "
                    f"{design.numbers['sourcing']['mechanical']['choice']}")
            if getattr(ledger, "_sourcing_note", None) != _msg:
                ledger._sourcing_note = _msg
                ledger.emit("note", msg=_msg)
            stage(ledger, "board", "power board" if ele["choice"] == "custom" else "bought 5 V supply")
            if ele["choice"] == "custom":
                B.design_board(design, ledger, out / "board")
                # The custom path makes the power board only; the motors run on the catalog ESCs. The reference ESC
                # power stage in esc.py is not generated: its high-side footprint puts the gate on the wrong pin.
                design._esc_obj = None
            else:
                from . import power_ratings as PR
                PR.rate(design, ledger, cat, force_bec=True)
                design._board_obj = design._esc_obj = None
                design.board = SO.bought_board(design, ele)
                design.layout["board"] = {"x": 0.0, "y": 0.0, "z": design.board["z_mm"],
                                          "size": design.board["size_mm"]}
            need = max(design.board["size_mm"][:2]) / 2 + 3
            if design.board.get("kind") != "bought" and need > design.layout["core_half_mm"]:
                design.history.append({"stage": "board", "note": f"centre plates widened to {2 * need:.0f} mm to "
                                       "carry the power board"})
                C.plan_layout(design, min_core_half=need)
                _place_claw(design)
                design.layout["board"] = {"x": 0.0, "y": 0.0, "z": design.board["z_mm"],
                                          "size": design.board["size_mm"]}
                design.check("BOARD-FIT", True, f"board {design.board['size_mm'][0]:g} x "
                             f"{design.board['size_mm'][1]:g} mm inside the {2 * need:.0f} mm centre plate", "board")
        _flush_checks(design, ledger, seen, skip=("MASS-MATCH",))     # last pass's mass check is stale here
        stage(ledger, "chassis", "arms, plates and wiring")
        new_arm = C.size_arm(design, cat, ledger)
        C.check_plates(design, cat, ledger)
        con = design.numbers.get("concept")
        if con and con.get("structure") and design.numbers.get("arm_kind") == "tube":
            con["structure"] = con["structure"].replace("bolted arms", "carbon tube arms in printed clamps")
        if not same or arm is None or (new_arm.width, new_arm.height) != (arm.width, arm.height):
            parts = C.build_parts(design, new_arm, out / "cad")
            C.mass_from_cad(design, parts, cat, ledger)
            design.chassis = parts
        arm = new_arm
        H.plan_harness(design, cat, ledger)
        design.bom = []
        P.add_bom(design, cat)
        C.add_bom(design, cat, parts)
        B.add_bom(design)
        H.add_bom(design, cat)
        if design.spec.gripper:
            from . import gripper as GR
            GR.add_bom(design)
        _flush_checks(design, ledger, seen, skip=("MASS-MATCH",))   # the loop reports its own mass gap
        stage(ledger, "verify", "mass, balance and clearances")
        V.mass_check(design)
        gap = V.mass_gap(design)
        if gap < -V.MASS_TOL and loop >= 1 and P.rerate(design, cat, ledger, V.frame_g_for_screen(design), rest_usd):
            ledger.emit("note", msg=f"bill of materials {design.mass_g():.0f} g, lighter than the parts were sized "
                                    "for: same parts kept, numbers refreshed at the real weight")
            V.mass_check(design)
            gap = V.mass_gap(design)
        # The screen prices propulsion and an allowance; the bill of materials knows the board, frame and wiring
        # too. If the whole build is over budget and the screen hasn't seen the real rest, size again with it.
        rest = design.cost() - design.numbers["price"]
        b = design.spec.budget_usd
        over_budget = bool(b) and design.cost() > b and (rest_usd is None or abs(rest - rest_usd) > 0.5)
        heavy = False
        if abs(gap) <= V.MASS_TOL and not over_budget:
            # Inside the tolerance: refresh the numbers at the real bill-of-materials weight, so the flight time,
            # thrust-to-weight and currents the report gives are for the drone as built, not as sized.
            if abs(gap) <= 0.001 or P.rerate(design, cat, ledger, V.frame_g_for_screen(design), rest_usd):
                V.mass_check(design)
                break
            heavy = True
        if loop == V.MAX_LOOPS:
            design.history.append({"stage": "verify", "note": f"mass still {gap * 100:+.1f} % off after "
                                                              f"{V.MAX_LOOPS} passes; reported as is"})
            break
        prev_ids = _ids(design)
        frame_g = V.frame_g_for_screen(design)
        why = []
        if abs(gap) > V.MASS_TOL:
            why.append(f"bill of materials {design.mass_g():.0f} g vs {design.numbers['auw_g']:.0f} g sized for "
                       f"({gap * 100:+.1f} %)")
        if heavy:
            why.append(f"the parts miss a target at the real {design.mass_g():.0f} g")
        if over_budget:
            why.append(f"bill of materials ${design.cost():.0f} over the ${b:.0f} budget")
            rest_usd = rest
        design.history.append({"stage": "verify", "loop": loop + 1, "note": "; ".join(why) + ": sizing again with "
                               f"the real frame, board and wiring ({frame_g:.0f} g"
                               + (f", ${rest_usd:.0f}" if rest_usd is not None else "") + ")"})
        ledger.emit("loop", to="propulsion", reason=design.history[-1]["note"])
    V.cg(design, ledger)
    if design.spec.gripper:
        from . import gripper as GR
        GR.balance(design, ledger)
    V.clearance(design)
    stage(ledger, "dfm", "printability, bill of materials, firmware")
    V.printability(design)
    from . import workshop as WS
    design.numbers["workshop"] = {k: {"name": t.name, "spec": t.spec, "kind": t.kind, "for": t.why,
                                      "steps": sorted(t.steps)} for k, t in WS.check(design)["tools"].items()}
    from . import fab as FAB
    FAB.package_all(design, ledger, out)
    from . import sourcing as SO
    SO.write_service_list(design, out / "fab")
    from . import power_ratings as PR
    PR.check(design, ledger)
    PR.check_bom_schematic(design)
    from . import board_report as BRP
    for k, a in (("board", "_board_obj"), ("esc", "_esc_obj")):
        if getattr(design, a, None) is not None:
            for st, title, _plain, num in BRP.lines_for(design, k):
                if title.startswith("Every chip has"):
                    design.check(("BOARD" if k == "board" else "ESC") + "-DECOUPLING", st == "PASS",
                                 f"supply-pin capacitors within 6 mm: {num}", "dfm")
    from . import specialists as SP
    SP.board_review(design)                  # the pcb model's second opinion, every width checked against engcalc
    BRP.write(design, out / "fab")
    F.write(design, arch, out / "firmware")
    from . import rationale as RA, requirements as RQ
    RA.scope_check(design)                   # every bought part traces to a requirement or a physical need
    if design.spec.budget_usd:               # after the scope check, which can take lines off the bill
        b = design.spec.budget_usd
        ob = design.numbers.get("over_budget") and design.cost() > b
        design.check("BUDGET", design.cost() <= b, f"bill of materials ${design.cost():.0f} against the ${b:.0f} "
                     "budget in the request" + (f": the cheapest design that meets every other requirement, "
                     f"${design.cost() - b:.0f} above the ask" if ob else ""), "dfm",
                     severity="warn" if ob else "error", value=round(design.cost(), 2), limit=b)
    RQ.evaluate(design)                      # every stated requirement, measured, as a must-pass check
    _flush_checks(design, ledger, seen)
    design.numbers["auw_g_final"] = design.mass_g()
    design.scores.setdefault("cost_usd", design.cost())
    return design


def save(design: Design, ledger: Ledger, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    data = {"spec": design.spec.to_dict(), "variant": design.variant, "parts": design.parts,
            "numbers": design.numbers, "layout": design.layout,
            "board": {k: v for k, v in design.board.items() if k not in ("drc",)},
            "chassis": {k: {kk: vv for kk, vv in v.items() if kk != "shape"} for k, v in design.chassis.items()},
            "harness": design.harness, "bom": [asdict(b) | {"total": b.total} for b in design.bom],
            "cost_usd": design.cost(), "mass_g": design.mass_g(), "checks": [asdict(c) for c in design.checks],
            "scores": design.scores, "history": design.history, "files": design.files}
    (out / "design.json").write_text(json.dumps(data, indent=1, default=str), encoding="utf-8")
    (out / "calculations.md").write_text(ledger.trace_markdown(), encoding="utf-8")
    ledger.save(out / "calculations.jsonl")
    design.files["design_json"] = str(out / "design.json")
    return data


def run(text: str, out: Path, llm: DesignLLM | None = None, sink: Callable[[dict], None] | None = None,
        weights: dict | None = None, optimise: bool = True, manual: bool = True,
        spec: DesignSpec | None = None, allow: list[str] | None = None,
        carts: bool | str | Path = False, electronics: str | None = None,
        mechanical: str | None = None, lookup: bool = False) -> tuple[Design, Ledger, dict]:
    if spec is None:                          # an RC car, truck or rover takes the ground path (design/ground/)
        from .ground import is_ground
        if is_ground(text):
            from .ground.pipeline import run as ground_run
            return ground_run(text, out, llm=llm, sink=sink)
        from .general.spec import is_drone          # anything that is not a drone takes the general path
        if not is_drone(text):
            from .general.pipeline import run as general_run
            return general_run(text, out, llm=llm, sink=sink, lookup=lookup)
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
    from . import specialists as SP
    SP.bind(llm, ledger, out)
    lem = {}
    if getattr(llm, "mode", None) == "live":          # what served the answers: the Lemonade build and its backend
        try:
            h = llm.client.health()
            lem = {"lemonade_version": h.get("version"), "lemonade_base": llm.profile.base}
            from ..config import resolve_backend
            lem["llamacpp_backend"] = resolve_backend(llm.profile)
        except Exception as e:                          # never stop a run for the record
            lem = {"lemonade_version": f"unknown ({type(e).__name__})"}
    ledger.emit("run", request=text, mode=getattr(llm, "mode", "offline"), **lem,
                profile=getattr(getattr(llm, "profile", None), "name", None),
                roles={r: getattr(llm, "profile").model_for(r) for r in
                       ("general", "helper", "coding", "mechanical", "pcb", "vision")}
                if getattr(llm, "profile", None) else None)
    stage(ledger, "requirements", "reading the request")
    if spec is None:
        spec, notes = build_spec(text, llm)
        for n in notes:
            ledger.emit("note", msg=n)
    from . import requirements as RQ
    RQ.scope_guard(spec, ledger)              # features the model added with no words for them are dropped
    if allow:
        spec.allow = sorted(set(spec.allow) | set(allow))
    for key, val in (("electronics", electronics), ("mechanical", mechanical)):
        if val:
            setattr(spec, key, val)
            spec.source[key] = "flag"
    ledger.emit("spec", spec={k: v for k, v in spec.to_dict().items() if k != "request"})
    ledger.emit("requirements", stated=[{k: r[k] for k in ("id", "label", "value", "source_text")}
                                        for r in RQ.stated(spec)], allowed=spec.allow,
                out_of_scope=spec.rejected)
    design = Design(spec)
    stage(ledger, "concept", "choosing the airframe")
    concept(design, llm, ledger)
    cat = LocalCatalog()
    build(design, cat, ledger, out / "base", weights)
    result = {"base": design}
    if optimise:
        from . import optimise as O
        stage(ledger, "optimise", "cheaper, better, sexier")
        result = O.optimise(design, cat, ledger, out, llm)
        design = result["chosen"]
    blocked = RQ.unmet(design)
    if blocked:                               # nothing meets every requirement: stop before the build book
        options = RQ.closest(result.get("designs", {"base": design}))
        design.numbers["infeasible"] = {"unmet": blocked, "closest": options}
        (out / "requirements_not_met.md").write_text(RQ.infeasible_text(design, options), encoding="utf-8")
        design.files["requirements_not_met"] = str(out / "requirements_not_met.md")
        ledger.emit("infeasible", unmet=[{k: r[k] for k in ("id", "label", "want", "measured", "unit", "margin")}
                                         for r in blocked], closest=options)
        manual = False
    data = save(design, ledger, out)
    if carts and not blocked:                 # one cart per shop, every link opened and checked; never buys
        from . import carts as CT
        stage(ledger, "carts", "one cart per shop")
        if isinstance(carts, (str, Path)):    # carts already fetched and tested elsewhere (where the web is)
            import shutil
            for f_ in Path(carts).iterdir():
                if f_.is_file():
                    shutil.copy(f_, out / f_.name)
            res = json.loads((out / "carts.json").read_text(encoding="utf-8"))
            online = res.get("online", True)
        else:
            online = CT.probe()
            res = CT.fetch(data, out, online=online)
        CT.attach(design, res)
        design.files["carts_md"] = str(out / "carts.md")
        ledger.emit("carts", online=online, total=res["total"], orders=res["orders"],
                    shops=[{k: s.get(k) for k in ("shop", "kind", "lines", "total", "url", "file", "ok", "checked")}
                           for s in res["shops"]])
        save(design, ledger, out)
    from . import render as Rn
    Rn.render_all(design, out / "renders")
    if manual:
        from . import manual as M
        stage(ledger, "manual", "assembly instructions")
        M.write_manual(design, out / "manual")
        save(design, ledger, out)
    failed = [c.id for c in design.failed]
    ledger.emit("done", seconds=round(time.time() - t0, 1), variant=design.variant, cost_usd=design.cost(),
                mass_g=design.mass_g(), flight_min=design.numbers.get("flight_min"), failed=failed,
                files=design.files)
    from . import report as RP, trace as TR
    TR.write(ledger.events, out)
    design.files["model_trace"] = str(out / "model_trace.md")
    RP.write(design, ledger, out)
    save(design, ledger, out)
    (out / "events.jsonl").write_text("\n".join(json.dumps(e, default=str) for e in ledger.events) + "\n",
                                      encoding="utf-8")
    from . import package as PK                # the organized folder and zip: writeup, BOM, assembly, 3D, boards
    pk = PK.organize(design, ledger.events, out)
    ledger.emit("package", dir=str(pk["dir"]), zip=str(pk["zip"]))
    save(design, ledger, out)
    return design, ledger, result
