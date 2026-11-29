"""The three jobs a specialist model does in a run, and the gate each answer has to pass before it is used.

    mechanical  writes the CadQuery for the claw finger      gate: sandboxed run, one solid joined to the gear hub,
                                                                   reaches the tip, stays in its envelope, an arm not a block, volume
    pcb         reviews the power board's copper widths       gate: every width and verdict against engcalc's
                                                                   IPC-2221 calculator
    coding      writes the claw's ArduPilot parameters        gate: every name and value against the wiring and
                                                                   ArduPilot's parameter ranges

Each job has a rule result the harness computes anyway, so a rejected answer never stops a run: the rule result is
used and the reason goes in the log. Every answer, accepted or not, is a "gate" event, which is what the model trace
(model_trace.md) and the benchmark read.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

CTX: dict = {}             # set by pipeline.run: llm, ledger, out
_CACHE: dict = {}          # (job, key) -> result, so the optimiser's variants reuse one answer


def bind(llm, ledger, out: Path) -> None:
    CTX.clear()
    _CACHE.clear()
    CTX.update(llm=llm, ledger=ledger, out=Path(out))


def _model_of(llm, role: str) -> str:
    calls = getattr(llm, "calls", None) or []
    return (calls[-1].get("model") if calls else None) or role


def _gate(name: str, role: str, checks: list[tuple[str, bool, str]], used: str, sent: str, note: str = "") -> dict:
    llm, ledger = CTX.get("llm"), CTX.get("ledger")
    ok = all(c[1] for c in checks) if checks else False
    ev = {"name": name, "role": role, "model": _model_of(llm, role), "verdict": "accepted" if used == "model"
          else "rejected", "used": used, "sent": sent[:300], "note": note,
          "checks": [{"check": c, "ok": o, "detail": d} for c, o, d in checks]}
    if ledger is not None:
        ledger.emit("gate", **ev)
    return ev


# ------------------------------------------------------------------------------------------------- mechanical
CAD_SYSTEM = """You write CadQuery (Python) for 3D-printed parts. Reply with JSON {"code": "..."}.
The code must define:

    def finger(r, tip_x, tip_z, t, w):

and return a cq.Workplane with ONE solid: a claw finger drawn on cq.Workplane("XZ") (sketch x is world X, sketch y
is world Z) and extruded symmetrically to total thickness t with .extrude(t / 2, both=True).
The finger is a straight arm of width w from the pivot at (r, 0) down to the tip at (tip_x, tip_z), ending in an
inward hook at the tip about 10 mm wide and 16 mm tall that holds a rubber pad. The pivot end must cover the point
(r, 0) so it joins the gear the harness adds there. Units are mm. cq and math are already imported; import nothing
else, read or write no files, print nothing."""

CAD_SCHEMA = {"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"],
              "additionalProperties": False}


def model_jaw(design, gear_hub, parametric):
    """The model's claw jaw (cq.Workplane) or None to use the parametric one."""
    llm = CTX.get("llm")
    if llm is None:
        return None
    import cadquery as cq
    from . import cadsandbox as SB
    from . import gripper as GR
    geo = design.numbers["gripper"]["geometry"]
    r, L, a = geo["r_mm"], geo["L_mm"], math.radians(geo["hold_deg"])
    tip_x, tip_z = r + L * math.sin(a), -L * math.cos(a)
    args = {"r": round(r, 3), "tip_x": round(tip_x, 3), "tip_z": round(tip_z, 3), "t": GR.JAW_T, "w": GR.ARM_W}
    key = ("jaw", tuple(args.values()))
    if key in _CACHE:
        return _CACHE[key]
    sent = json.dumps(args)
    ans = llm.ask_json("mechanical", CAD_SYSTEM, f"Write finger() for these values: {sent}", CAD_SCHEMA,
                       name="cad_jaw")
    code = (ans or {}).get("code") if isinstance(ans, dict) else None
    checks: list[tuple[str, bool, str]] = []
    result = None
    if not code:
        checks.append(("answer", False, "no code came back"))
    else:
        bad = SB.problems(code, "finger")
        checks.append(("safe to run", not bad, "; ".join(bad) or "only cadquery and math, no files"))
        if not bad:
            work = CTX["out"] / "cad" / "model_jaw"
            step, err = SB.run(code, "finger", args, work)
            checks.append(("runs", step is not None, err or "STEP back in the time limit"))
            if step is not None:
                result = _check_jaw(cq, step, gear_hub, parametric, args, checks)
                (work / "finger.py").write_text(code, encoding="utf-8")
                design.files["cad_model_jaw_code"] = str(work / "finger.py")
    used = "model" if result is not None and all(c[1] for c in checks) else "rules"
    _gate("cad_jaw", "mechanical", checks, used, sent,
          "the model's finger is unioned to the harness's gear hub and pivot bore" if used == "model" else
          "parametric jaw used")
    _CACHE[key] = result if used == "model" else None
    if used == "model":
        design.numbers["gripper"]["jaw_source"] = "model"
    return _CACHE[key]


def _check_jaw(cq, step, gear_hub, parametric, a, checks):
    try:
        finger = cq.importers.importStep(str(step))
        jaw = gear_hub.union(finger).cut(cq.Workplane("XZ").center(a["r"], 0).circle(1.6)
                                        .extrude(a["t"], both=True))
        solids = jaw.solids().vals()
    except Exception as e:                       # noqa: BLE001 - any CAD kernel failure is a failed check
        checks.append(("joins the gear hub", False, f"union failed: {e}"[:200]))
        return None
    checks.append(("one solid", len(solids) == 1, f"{len(solids)} solids after joining the gear hub"))
    if len(solids) != 1:
        return None
    s = solids[0]
    checks.append(("valid solid", s.isValid(), "closed, valid B-rep" if s.isValid() else "invalid B-rep"))
    bb, pb = s.BoundingBox(), parametric.val().BoundingBox()
    checks.append(("thickness", abs(bb.ylen - a["t"]) <= 0.4, f"{bb.ylen:.1f} mm against {a['t']:g} mm"))
    pad = 8.0
    inside_env = (bb.xmin >= pb.xmin - pad and bb.xmax <= pb.xmax + pad and bb.zmin >= pb.zmin - pad and
                  bb.zmax <= pb.zmax + pad)
    checks.append(("stays in its envelope", inside_env, f"x {bb.xmin:.0f}..{bb.xmax:.0f}, z {bb.zmin:.0f}.."
                   f"{bb.zmax:.0f} mm; allowed x {pb.xmin - pad:.0f}..{pb.xmax + pad:.0f}, z {pb.zmin - pad:.0f}.."
                   f"{pb.zmax + pad:.0f}"))
    near_tip = any(s.isInside(cq.Vector(a["tip_x"] + dx, 0, a["tip_z"] + dz), 0.05)
                   for dx in (-2, 0, 2) for dz in (-2, 0, 2, 4))
    checks.append(("reaches the tip", near_tip, f"solid at the tip ({a['tip_x']:.0f}, {a['tip_z']:.0f})"
                   if near_tip else "nothing within 2 mm of the tip"))
    arm = all(any(s.isInside(cq.Vector(a["r"] + f * (a["tip_x"] - a["r"]) + d, 0, f * a["tip_z"]), 0.05)
                  for d in (-2, 0, 2)) for f in (0.25, 0.5, 0.75))
    checks.append(("continuous arm", arm, "solid at 25, 50 and 75 % along the arm" if arm else "a gap along the arm"))
    ax, az = a["tip_x"] - a["r"], a["tip_z"]
    n = (ax * ax + az * az) ** 0.5 or 1.0
    off = a["w"] / 2 + 6.0                       # 6 mm clear of the arm's edge, on both sides, away from the hook
    stray = [(round(a["r"] + f * ax + sd * off * -az / n), round(f * az + sd * off * ax / n))
             for f in (0.25, 0.5) for sd in (-1, 1)
             if s.isInside(cq.Vector(a["r"] + f * ax + sd * off * -az / n, 0, f * az + sd * off * ax / n), 0.05)]
    checks.append(("an arm, not a block", not stray, f"clear {off:.0f} mm either side of the arm" if not stray else
                   f"solid {off:.0f} mm off the arm at {stray[0]}: a block, not a finger"))
    v, pv = s.Volume(), parametric.val().Volume()
    checks.append(("volume", 0.6 * pv <= v <= 1.6 * pv, f"{v / 1000:.1f} cm3 against {pv / 1000:.1f} cm3 parametric "
                   "(0.6 to 1.6 x)"))
    return cq.Workplane("XY").add(s)


# ------------------------------------------------------------------------------------------------------- pcb
PCB_SYSTEM = """You review power-board copper. For each net, give the IPC-2221 minimum trace width for its current on
an external layer, at the stated copper weight and temperature rise, and say whether the routed width is enough.
Reply with JSON only."""

PCB_SCHEMA = {"type": "object", "properties": {"nets": {"type": "array", "items": {
    "type": "object", "properties": {"net": {"type": "string"}, "min_width_mm": {"type": "number"},
                                     "verdict": {"type": "string", "enum": ["ok", "too_narrow"]}},
    "required": ["net", "min_width_mm", "verdict"], "additionalProperties": False}}},
    "required": ["nets"], "additionalProperties": False}


def board_review(design) -> dict | None:
    """The pcb model's review of the power board, each claim checked against engcalc. Returns the gate event."""
    llm, ledger = CTX.get("llm"), CTX.get("ledger")
    if llm is None or not design.board or design.board.get("kind") == "bought":
        return None
    from . import board as B
    cu = design.board.get("copper", {})
    key = ("pcb", json.dumps(cu, sort_keys=True, default=str))
    if key in _CACHE:
        design.numbers["board_review"] = _CACHE[key][1]
        return _CACHE[key][0]
    nets = [("+5V", cu.get("i_5v_a"), B.TRACK_5V, cu.get("w_5v_needed_mm")),
            ("VBAT feed", cu.get("i_feed_a"), B.TRACK_VBAT_FEED, cu.get("w_feed_needed_mm"))]
    if cu.get("i_tap_a"):
        band = B.BAND_Y[1] - B.BAND_Y[0]
        need = ledger.calc("trace_current_ipc2221", {"current": f"{min(cu['i_tap_a'], 35.0):.3f} A",
                                                     "temp_rise": f"{B.TEMP_RISE_K} K",
                                                     "copper_weight": f"{B.COPPER_OZ} oz/ft^2",
                                                     "layer": "external"})["width"]
        nets.append(("ESC tap", cu["i_tap_a"], round(band, 2), need))
    nets = [n for n in nets if n[1]]
    table = [{"net": n, "current_a": round(i, 3), "routed_width_mm": w} for n, i, w, _ in nets]
    sent = json.dumps({"copper_oz": B.COPPER_OZ, "temp_rise_k": B.TEMP_RISE_K, "nets": table})
    ans = llm.ask_json("pcb", PCB_SYSTEM, sent, PCB_SCHEMA, name="board_review")
    got = {str(x.get("net", "")).strip().lower(): x for x in (ans or {}).get("nets", [])} if isinstance(ans, dict) \
        else {}
    checks = []
    for n, i, w, need in nets:
        m = got.get(n.lower())
        if not m:
            checks.append((n, False, "no answer for this net"))
            continue
        truth = "ok" if w >= need else "too_narrow"
        mw = float(m.get("min_width_mm") or 0)
        close = need > 0 and abs(mw - need) / need <= 0.25
        agree = m.get("verdict") == truth and close
        why = [] if agree else (["verdict differs"] if m.get("verdict") != truth else []) + \
            ([] if close else [f"width {mw / need:.1f}x engcalc's" if need > 0 else "no engcalc width"])
        checks.append((n, agree, f"model {mw:.2f} mm ({m.get('verdict')}) vs engcalc {need:.2f} mm ({truth}): "
                       + ("agrees (widths within 25 % count as the same chart reading)" if agree else
                          "disagrees, " + ", ".join(why) + "; engcalc's width is used")))
    if not got:
        checks.insert(0, ("answer", False, "no review came back"))
    used = "model" if checks and all(c[1] for c in checks) else "rules"
    ev = _gate("board_review", "pcb", checks, used, sent, "review agrees with every engcalc width" if used == "model"
               else "engcalc widths used; disagreeing claims dropped")
    design.numbers["board_review"] = {"agreed": [c[0] for c in checks if c[1]],
                                      "rejected": [{"net": c[0], "why": c[2]} for c in checks if not c[1]],
                                      "model": ev["model"]}
    _CACHE[key] = (ev, design.numbers["board_review"])
    return ev


# ---------------------------------------------------------------------------------------------------- coding
FW_SYSTEM = """You write ArduPilot parameters. Reply with JSON {"params": {"NAME": value, ...}} for exactly what the
wiring needs: enable the Gripper library for a servo gripper on the given servo output, set the grab, release and
neutral pulse widths in microseconds, and set up the given rangefinder (type, I2C address in decimal, maximum range
in cm, facing down). Use real ArduPilot parameter names and values only."""

FW_SCHEMA = {"type": "object", "properties": {"params": {"type": "object", "additionalProperties": {"type": "number"}}},
             "required": ["params"], "additionalProperties": False}

# what each parameter may be: (exact value) or (low, high)
FW_RULES = {"GRIP_ENABLE": 1, "GRIP_TYPE": 1, "SERVO9_FUNCTION": 28, "GRIP_RELEASE": (900, 1200),
            "GRIP_NEUTRAL": (900, 1500), "GRIP_GRAB": None, "GRIP_REGRAB": (0, 255), "RNGFND1_TYPE": 16,
            "RNGFND1_ADDR": 41, "RNGFND1_MAX_CM": (200, 400), "RNGFND1_ORIENT": 25, "RNGFND1_MIN_CM": (0, 10),
            "GRIP_AUTOCLOSE": (0, 255), "GRIP_CAN_ID": (0, 0)}


def firmware_params(design, rules: dict) -> dict:
    """The coding model's gripper and rangefinder parameters if every one passes, else the rule set."""
    llm = CTX.get("llm")
    if llm is None:
        return rules
    key = ("fw", tuple(sorted(rules.items())))
    if key in _CACHE:
        return _CACHE[key]
    g = design.numbers.get("gripper", {})
    facts = {"gripper": "servo gripper", "servo_output": 9, "servo_travel_deg": g.get("servo_travel_deg", 60),
             "grab_pulse_us_for_that_travel": rules["GRIP_GRAB"],
             "rangefinder": design.parts.get("rangefinder", {}).get("name", "VL53L1X time-of-flight, I2C"),
             "rangefinder_max_m": 4, "facing": "down"}
    sent = json.dumps(facts)
    ans = llm.ask_json("coding", FW_SYSTEM, sent, FW_SCHEMA, name="firmware_claw")
    params = (ans or {}).get("params") if isinstance(ans, dict) else None
    checks = []
    if not isinstance(params, dict) or not params:
        checks.append(("answer", False, "no parameters came back"))
        params = {}
    for k, v in params.items():
        k = re.sub(r"[^A-Z0-9_]", "", str(k).upper())
        rule = FW_RULES.get(k, "unknown")
        try:
            v = float(v)
        except (TypeError, ValueError):
            checks.append((k, False, f"{v!r} is not a number"))
            continue
        if rule == "unknown":
            checks.append((k, False, "not a parameter this wiring uses"))
        elif rule is None:                                          # GRIP_GRAB: the computed pulse, +/- 25 us
            checks.append((k, abs(float(v) - rules[k]) <= 25, f"{v:g} us; the servo travel needs {rules[k]} us"))
        elif isinstance(rule, tuple):
            checks.append((k, rule[0] <= float(v) <= rule[1], f"{v:g}, allowed {rule[0]}..{rule[1]}"))
        else:
            checks.append((k, float(v) == rule, f"{v:g}, must be {rule}"))
    missing = [k for k in ("GRIP_ENABLE", "GRIP_TYPE", "SERVO9_FUNCTION", "GRIP_GRAB", "RNGFND1_TYPE",
                           "RNGFND1_ADDR", "RNGFND1_ORIENT") if k not in {re.sub(r"[^A-Z0-9_]", "", str(x).upper())
                                                                          for x in params}]
    if params:
        checks.append(("complete", not missing, "every needed parameter set" if not missing else
                       "missing " + ", ".join(missing)))
    used = "model" if checks and all(c[1] for c in checks) else "rules"
    _gate("firmware_claw", "coding", checks, used, sent, "the model's parameters go in ardupilot.param"
          if used == "model" else "rule parameters used")
    out = {re.sub(r"[^A-Z0-9_]", "", str(k).upper()): (int(v) if float(v).is_integer() else v)
           for k, v in params.items()} if used == "model" else rules
    _CACHE[key] = out
    return out
