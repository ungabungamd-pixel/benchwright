"""Why each part is in the build: what it is for, which requirement it serves (or which physical need), what else
was considered and why that lost, and how much margin the chosen part leaves.

Also the bill-of-materials half of the scope guard: every bought line must trace to a stated requirement or a
derived need. A line that traces to neither is taken off the bill and listed as out of scope, unless the person let
it through with --allow SCOPE.
"""
from __future__ import annotations

from .state import Design


def _req(design: Design, rid: str) -> bool:
    from .requirements import stated
    return any(r["id"] == rid for r in stated(design.spec))


def _serves(design: Design, *ids: str) -> list[str]:
    return [i for i in ids if _req(design, i)]


def _screen_alts(design: Design, key: str) -> list[dict]:
    """Other propulsion sets from the screen that used a different `key` part, and why each lost."""
    top = design.numbers.get("screen_top") or []
    if not top:
        return []
    chosen = design.parts.get(key, {}).get("name")
    best = next((t for t in top if t.get(key) == chosen), top[0])
    out, seen = [], {chosen}
    for t in top:
        nm = t.get(key)
        if nm in seen:
            continue
        seen.add(nm)
        bits = []
        dp = t["price"] - best["price"]
        if abs(dp) >= 1:
            bits.append(f"${abs(dp):.0f} {'more' if dp > 0 else 'less'}")
        df = t["flight_min"] - best["flight_min"]
        if abs(df) >= 0.1:
            bits.append(f"{abs(df):.1f} min {'more' if df > 0 else 'less'} flight")
        dm = t["auw_g"] - best["auw_g"]
        if abs(dm) >= 5:
            bits.append(f"{abs(dm):.0f} g {'heavier' if dm > 0 else 'lighter'}")
        out.append({"name": nm, "why": ("its best set: " + ", ".join(bits) + "; scored lower overall") if bits
                    else "scored lower overall"})
    return out[:3]


def build(design: Design) -> list[dict]:
    sp, P, N = design.spec, design.parts, design.numbers
    bom = {b.ref: b for b in design.bom}
    flight = _serves(design, "REQ-FLIGHT-TIME", "REQ-PAYLOAD", "REQ-BUDGET")
    rows = []

    def add(ref, part, why, serves, derived_need=None, alts=None, margin=""):
        rows.append({"ref": ref, "part": part, "why": why, "serves": serves, "derived": derived_need,
                     "alternatives": alts or [], "margin": margin})

    tgt = sp.flight_time_min
    if P.get("motor"):
        add("motor", P["motor"]["name"], f"With the {P.get('prop', {}).get('name', 'prop')} and the "
            f"{P.get('battery', {}).get('name', 'battery')}, the best-scoring set in the propulsion screen: it lifts "
            f"the whole drone {N.get('tw', 0):.1f} times over and hovers {N.get('flight_min', 0):.1f} min.", flight,
            None if flight else "the minimum that flies", _screen_alts(design, "motor"),
            f"{N.get('flight_min', 0) - tgt:+.1f} min over the {tgt:g} min asked" if _req(design, "REQ-FLIGHT-TIME")
            else f"thrust-to-weight {N.get('tw', 0):.1f}")
    if P.get("prop"):
        add("prop", P["prop"]["name"], "Matched to the motor in the same screen: the biggest prop the frame and the "
            "motor's current limit allow, because a bigger prop moving air slowly hovers on less power.", flight,
            None if flight else "the minimum that flies", _screen_alts(design, "prop"))
    if P.get("battery"):
        b = P["battery"]
        add("battery", b["name"], f"{b['cells']}S keeps the current, and so the wire and ESC size, down; "
            f"{b.get('capacity_mah', '')} mAh is where adding more capacity adds more weight than flight time.",
            flight, None if flight else "the minimum that flies", _screen_alts(design, "battery"),
            f"C rating {b.get('c_rating', '?')} vs {N.get('c_needed', 0):.0f} needed" if N.get("c_needed") else "")
    if P.get("esc"):
        e = P["esc"]
        add("esc", e["name"], f"Each motor pulls up to {N.get('i_motor_a', 0):.0f} A at full throttle; this ESC "
            f"is rated {e.get('per_motor_a', '?')} A per motor.", [], "drives the motors",
            margin=f"{e.get('per_motor_a', 0) - N.get('i_motor_a', 0):.0f} A headroom per motor"
            if e.get("per_motor_a") else "")
    if P.get("fc"):
        add("fc", P["fc"]["name"], "Runs ArduPilot, which has the " + ", ".join(
            x for x in (("GPS navigation" if sp.gps else ""), ("gripper and rangefinder support" if sp.gripper
                                                                else "")) if x)
            + " this build needs, and has enough serial ports for every module." if (sp.gps or sp.gripper) else
            "Enough serial ports for every module; matches the ESC's 30.5 mm stack.",
            _serves(design, "REQ-GPS", "REQ-CLAW"), "flies the drone")
    if "bec" in bom:
        bl = bom["bec"]
        add("bec", bl.name, "You chose not to have a custom power board, so a bought 5 V regulator takes battery "
            "power from the ESC's pads and feeds the flight controller and the peripherals.", [],
            "the flight controller and peripherals need 5 V")
    if "tvs" in bom and bom["tvs"].kind == "buy":
        add("tvs", bom["tvs"].name, "Clamps the voltage spikes the ESC's switching puts on the battery pads, so the "
            "5 V regulator, the capacitor and the ESC never see more than the clamp voltage they are rated for.", [],
            "the 5 V regulator's input is rated against the surge clamp")
    if "rx" in bom:
        add("rx", bom["rx"].name, "The radio link that lets you fly it, and stop it.", [], "you have to be able to "
            "control and stop it")
    if "gps" in bom:
        add("gps", bom["gps"].name, "Position and compass for holding a spot and coming home.", _serves(design,
            "REQ-GPS"))
    if "camera" in bom:
        add("camera", bom["camera"].name, "The camera you asked for.", _serves(design, "REQ-CAMERA"))
    g = N.get("gripper")
    if g and P.get("servo"):
        add("servo", P["servo"]["name"], f"Lightest servo that holds {sp.payload_g:g} g through the "
            f"{g['jaw_teeth']}:{g['pinion_teeth']} gears at 2 g of jolt, with the torque cut to 80 % for a sagging "
            "5 V rail.", _serves(design, "REQ-CLAW", "REQ-PAYLOAD"), alts=g.get("alternatives", [])[:3],
            margin=f"{g['servo_margin']:.2f} x the torque needed (needs 1.15)")
        u = bom.get("servo_ubec")
        if u:
            add("servo_ubec", u.name, f"The servo stalls at {P['servo'].get('stall_a', '?')} A when the jaws close "
                "on something. On the flight controller's 5 V rail that would brown it out mid-air, so the servo "
                "gets its own supply.", [], "keeps a stalled claw from resetting the flight controller",
                margin=f"3 A vs {P['servo'].get('stall_a', 0) * 1.2:.1f} A needed")
    if P.get("down_camera"):
        dc = P["down_camera"]
        add("down_camera", dc["name"], f"Looks straight down so you can line the claw up. At 1.5 m one pixel covers "
            f"{g.get('gsd_mm', 0):.1f} mm, enough to see a bottle cap.",
            _serves(design, "REQ-DOWN-CAMERA"), None if _req(design, "REQ-DOWN-CAMERA") else
            "you have to see what the claw is over", g.get("camera_alternatives", []),
            f"{g.get('px_on_cap', 0):.0f} px on a 30 mm cap (needs 8)")
    if P.get("rangefinder"):
        rf = P["rangefinder"]
        add("rangefinder", rf["name"], "Measures the height over the item so the drone can hold still while the "
            "claw closes. GPS height drifts by metres.", [], "holds a steady height for the pickup",
            margin=f"reads {rf['range_m']:g} m, approach from 1.5 m")
    if "arm_tube" in bom:
        add("arm_tube", bom["arm_tube"].name, f"The arms: at this prop size a printed arm would flex or ring near the "
            f"motor's speed, so each arm is a {N.get('arm_tube', 'carbon')} carbon tube held in printed clamps.", [],
            "the motors need stiff arms",
            margin=f"first bending mode {N.get('arm_f1_hz', 0):.0f} Hz against {N.get('hover_rot_hz', 0):.0f} Hz at hover")
    if design.chassis:
        mat = sp.frame_material
        add("print", f"printed frame in {mat.upper()}", {"pa-cf": "Nylon with carbon fibre: stiff and light, "
            "takes a crash.", "petg": "PETG: cheap and easy to print.", "asa": "ASA: weather and sun proof."}.get(
            mat, mat), [], "holds everything together")
    return rows


def scope_check(design: Design) -> list[dict]:
    """Every bought line traces to a requirement or a derived need; anything else is dropped (unless allowed)."""
    rows = build(design)
    known = {r["ref"] for r in rows} | {"payload"}
    allow = {a.upper() for a in getattr(design.spec, "allow", [])}
    stray = [b for b in design.bom if b.kind == "buy" and b.ref not in known]
    dropped = []
    for b in stray:
        dropped.append({"field": b.ref, "requirement": b.name, "was": f"${b.total:.0f}",
                        "why": "on the bill of materials, but no requirement or physical need calls for it"})
    if stray and "SCOPE" not in allow and "REQ-SCOPE" not in allow:
        design.bom = [b for b in design.bom if b not in stray]
    design.check("SCOPE", not stray, "every bought part traces to a requirement you stated or a physical need"
                 if not stray else "not asked for and not needed: " + ", ".join(b.name for b in stray)
                 + (" (kept: --allow SCOPE)" if "SCOPE" in allow else " (taken off the bill)"),
                 "requirements", severity="warn")
    design.numbers["rationale"] = rows
    design.numbers["out_of_scope_bom"] = dropped
    return rows
