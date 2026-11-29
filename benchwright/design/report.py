"""Project report: one PDF that lets someone who runs local AI models, but is not an engineer, check the design for
themselves. It says in plain words what was asked, how Benchwright worked it out, how the parts fit together, how
we know each goal is met, and what every important number means (meaning first, then the formula, then the result
and the margin). It does not repeat the build steps: it links to the build book and the other files in the same
folder.
"""
from __future__ import annotations

import os
from pathlib import Path

INK, MUTED, PAPER, ACCENT = "#1d2433", "#6b7280", "#fbfaf6", "#ff6b2c"
GOOD, BAD, WARN = "#1a7f37", "#b42318", "#9a6700"
PANEL = "#eef2f8"
W, H = 8.27, 11.69


def _wrap(text: str, n: int) -> list[str]:
    out, line = [], ""
    for w in str(text).split():
        if len(line) + len(w) + 1 > n and line:
            out.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    return out + ([line] if line else [])


def _chk(design, cid):
    return next((c for c in design.checks if c.id == cid), None)


def _mark(c) -> tuple[str, str]:
    if c is None:
        return "n/a", MUTED
    if c.ok:
        return "PASS", GOOD
    return ("CHECK", WARN) if c.severity in ("warn", "warning") else ("FAIL", BAD)


# ------------------------------------------------------------------------------------------------ content

def goals(design) -> list[dict]:
    """One row per thing the request asked for (and the things any request implies: it must fly safely, be
    buildable, and the boards must be orderable), each tied to the checks that prove it."""
    sp, N = design.spec, design.numbers
    rows = []
    if sp.gripper:
        g = N.get("gripper", {})
        rows.append({"goal": f"Pick up litter up to {sp.payload_g:.0f} g with a claw",
                     "how": f"A servo closes two geared jaws through a {g.get('jaw_teeth', '?')}:"
                            f"{g.get('pinion_teeth', '?')} reduction and holds the full {sp.payload_g:.0f} g at "
                            f"2 g of jolt with {g.get('servo_margin', 0):.1f} times the torque it needs. A camera "
                            "and a rangefinder look down so you can line it up, and picking the item up moves the "
                            "centre of gravity less than the limit.",
                     "checks": ["REQ-CLAW", "REQ-PAYLOAD", "GRIP-TORQUE", "GRIP-TRAVEL", "GRIP-JAW-STRESS",
                                "GRIP-PIN", "GRIP-RANGE", "GRIP-CG-SHIFT", "UBEC-CURRENT", "CAM-DOWN-RESOLVE",
                                "TOF-RANGE", "PROP-TW"]})
    elif sp.payload_g:
        rows.append({"goal": f"Carry a {sp.payload_g:.0f} g {sp.payload_desc or 'payload'}",
                     "how": f"The payload's weight is in every sum. Even carrying it, the motors can push "
                            f"{N.get('tw', 0):.1f} times the drone's weight (target {sp.tw_target:g}), and it "
                            "hangs centred under the thrust.",
                     "checks": ["REQ-PAYLOAD", "PROP-TW", "CG-OFFSET", "CLEAR-BATTERY"]})
    if sp.flight_time_min:
        rows.append({"goal": f"Fly for {sp.flight_time_min:g} minutes",
                     "how": f"Hover power and usable battery energy give {N.get('flight_min', 0):.1f} minutes "
                            "of hover, with 20 % of the battery left in reserve.",
                     "checks": ["REQ-FLIGHT-TIME", "PROP-ENDURANCE"]})
    if sp.gps:
        rows.append({"goal": "Have GPS",
                     "how": "A GPS and compass module is on the parts list, wired to its own serial port and the "
                            "compass bus, with ArduPilot settings that use it.",
                     "checks": ["REQ-GPS", "FC-UARTS"]})
    if sp.budget_usd:
        rows.append({"goal": f"Cost under ${sp.budget_usd:g}",
                     "how": f"Every part, screw and gram of filament is priced: ${design.cost():.0f} in total.",
                     "checks": ["REQ-BUDGET", "BUDGET"]})
    if getattr(sp, "style", "") == "sleek":
        rows.append({"goal": "Look sleek",
                     "how": "A raked, rounded fairing hides the electronics stack, the frame and legs are dark, "
                            "and the wires run inside the arms' line, so the outline stays clean.",
                     "checks": ["REQ-LOOK", "STYLE-SLEEK"]})
    rows.append({"goal": "Fly safely (always checked)",
                 "how": "No part runs over its rating at full throttle, the arms are stiff and strong enough, "
                        "and props clear each other and the frame.",
                 "checks": ["MOTOR-CURRENT", "ESC-CURRENT", "BAT-CRATE", "ARM-SF", "ARM-FREQ", "CLEAR-PROPS",
                            "HARNESS-DROP"]})
    rows.append({"goal": "Be buildable by a beginner (always checked)",
                 "how": "Every part prints on a normal printer, every tool is listed, and the build book shows "
                        "every part, wire and screw at least once.",
                 "checks": ["DFM-BED", "DFM-WALL", "TOOLS", "BOOK-COVERAGE"]})
    if getattr(design, "_board_obj", None) is not None:
        rows.append({"goal": "Circuit boards a factory will make (always checked)",
                     "how": "Both boards pass their rule checks and JLCPCB's limits, and their factory files "
                            "were read back and match. Part stock is checked live.",
                     "checks": [c for c in ("BOARD-DRC", "ESC-DRC", "BOARD-JLC", "ESC-JLC", "BOARD-GERBER",
                                            "ESC-GERBER", "ESC-THERMAL", "ESC-DECOUPLING", "BOARD-LCSC",
                                            "ESC-LCSC") if _chk(design, c)]})
    for r in rows:
        cs = [_chk(design, c) for c in r["checks"] if _chk(design, c)]
        r["status"] = ("PASS" if all(c.ok for c in cs) else
                       "FAIL" if any((not c.ok) and c.severity == "error" for c in cs) else "CHECK") if cs else "n/a"
    return rows


def maths(design) -> list[dict]:
    """The numbers that matter, each as: what it means, the formula, the result, and the margin."""
    N, P = design.numbers, design.parts
    bat, mot, prop = P.get("battery", {}), P.get("motor", {}), P.get("prop", {})
    rot = design.spec.rotors
    m = []
    w_n = N.get("weight_n", 0)
    m.append({"title": "How hard each motor must push just to hover",
              "means": "A hovering drone pushes down exactly its own weight. Split that between the motors.",
              "formula": "thrust per motor = mass x 9.81 / number of motors",
              "result": f"{N.get('auw_g', 0):.0f} g x 9.81 / {rot} = {N.get('hover_thrust_n', 0):.2f} N per motor "
                        f"(about {N.get('hover_thrust_n', 0) / 9.81 * 1000:.0f} g of push each)",
              "margin": f"each motor and prop can make {N.get('t_max_n', 0):.1f} N, so hover needs only "
                        f"{N.get('hover_throttle_fraction', 0) * 100:.0f} % of full throttle"})
    m.append({"title": "Spare power: thrust-to-weight",
              "means": "How many times its own weight the drone can lift at full throttle. Below about 2 it feels "
                       "sluggish and cannot fight wind; camera drones aim for 2 to 3.",
              "formula": "thrust-to-weight = (max thrust per motor x motors) / weight",
              "result": f"({N.get('t_max_n', 0):.1f} N x {rot}) / {w_n:.1f} N = {N.get('tw', 0):.2f}",
              "margin": f"target {design.spec.tw_target:g}: {N.get('tw', 0) / design.spec.tw_target:.1f} times the target"})
    if bat:
        e = bat.get("capacity_mah", 0) / 1000 * N.get("v_nom", 0)
        from .propulsion import USABLE
        use = USABLE.get(bat.get("chem", "lipo"), 0.8)
        chem_name = {"lipo": "LiPo", "liion": "Li-ion"}.get(bat.get("chem", "lipo"), "lithium")
        m.append({"title": "Flight time",
                  "means": "The battery holds a fixed amount of energy. Hovering uses it at a steady rate. We only "
                           f"count {use * 100:.0f} % of it, because draining a {chem_name} pack flat ruins it.",
                  "formula": f"minutes = (volts x amp-hours x {use:g}) / hover watts x 60",
                  "result": f"({N.get('v_nom', 0):.1f} V x {bat.get('capacity_mah', 0) / 1000:g} Ah x {use:g}) / "
                            f"{N.get('hover_w', 0):.0f} W x 60 = {N.get('flight_min', 0):.1f} min "
                            f"({e:.0f} Wh battery)",
                  "margin": f"asked for {design.spec.flight_time_min:g} min: "
                            f"{N.get('flight_min', 0) - design.spec.flight_time_min:+.1f} min to spare"})
        m.append({"title": "Can the battery supply full throttle?",
                  "means": "A LiPo's C rating says how fast it can safely give up its charge. Pull harder and it "
                           "swells and heats.",
                  "formula": "C needed = full-throttle amps / battery amp-hours",
                  "result": f"{N.get('i_total_a', 0):.0f} A / {bat.get('capacity_mah', 0) / 1000:g} Ah = "
                            f"{N.get('c_needed', 0):.1f} C",
                  "margin": f"the pack is rated {bat.get('c_rating', 0)} C: it runs at "
                            f"{N.get('c_needed', 0) / max(bat.get('c_rating', 1), 1) * 100:.0f} % of its limit"})
    if mot:
        m.append({"title": "Motor and ESC current",
                  "means": "Each motor draws current from its speed controller (ESC). Both must be rated for the "
                           "worst case, full throttle. The firmware caps the motors' output so they never exceed "
                           "their own rating.",
                  "formula": "amps per motor at full throttle (from the motor's power at the capped output)",
                  "result": f"{N.get('i_motor_a', 0):.1f} A per motor; output cap "
                            f"{N.get('motor_output_limit', 1) * 100:.0f} %",
                  "margin": f"motor rated {mot.get('max_current_a', 0)} A, ESC rated "
                            f"{P.get('esc', {}).get('per_motor_a', 0)} A per motor"})
    if N.get("arm_sf"):
        m.append({"title": "Arm strength",
                  "means": "Each arm is a beam with the motor pulling up on its tip. We work out how hard the "
                           "material is being bent and compare it with what it can take.",
                  "formula": "stress = (thrust x arm length) / section modulus; safety factor = material "
                             "strength / stress",
                  "result": f"safety factor {N.get('arm_sf', 0):.1f} at full thrust",
                  "margin": "target 2.5 (the arm can take that many times the worst load)"})
    if N.get("arm_f1_hz"):
        m.append({"title": "No shaking: arm stiffness against motor speed",
                  "means": "Every arm has a frequency it likes to wobble at, like a guitar string. If the spinning "
                           "props hit that frequency, the arm shakes and the flight controller sees noise. So the "
                           "arm's own frequency must sit clear of the props' speed at hover.",
                  "formula": "natural frequency = (1 / 2 pi) x square root(stiffness / mass at the tip)",
                  "result": f"arm {N.get('arm_f1_hz', 0):.0f} Hz, props at hover {N.get('hover_rot_hz', 0):.0f} Hz",
                  "margin": f"{N.get('arm_f1_hz', 0) / max(N.get('hover_rot_hz', 1), 1):.2f} times apart"})
    c = _chk(design, "CG-OFFSET")
    if c:
        m.append({"title": "Balance (centre of gravity)",
                  "means": "If the weight sits off-centre, some motors work harder all the time, which costs "
                           "flight time and control. We add up where every part sits, by weight.",
                  "formula": "centre = sum(part mass x part position) / total mass",
                  "result": f"{c.value:.1f} mm from the centre of thrust",
                  "margin": f"limit {c.limit:.1f} mm"})
    c = _chk(design, "HARNESS-DROP")
    if c:
        m.append({"title": "Wires thick enough",
                  "means": "Thin wire wastes power as heat and lets the voltage sag under load. Each power wire "
                           "is sized so it loses under 1 % at full throttle and stays within its heat rating.",
                  "formula": "voltage lost = current x wire resistance per metre x length",
                  "result": f"worst wire loses {c.value:.2f} %",
                  "margin": f"limit {c.limit:g} %"})
    pw = N.get("power", {})
    bus = pw.get("bus", {})
    if bus:
        m.append({"title": "Parts rated for the full battery voltage",
                  "means": "A full pack sits above its label voltage, and a surge can push the bus higher still "
                           "until the surge diode (TVS) clamps it. Every capacitor and transistor on the bus must be "
                           "rated above both, with room to spare, or it fails early.",
                  "formula": "TVS stand-off >= 1.05 x full voltage; electrolytic >= full / 0.70; ceramic >= full / "
                             "0.60; transistor >= full / 0.75; every part >= TVS clamp",
                  "result": f"{pw.get('cells', 0)}S full = {pw.get('v_full', 0):.1f} V: {bus.get('tvs_part')} "
                            f"clamps at {bus.get('tvs_v_c', 0):g} V; capacitors "
                            f"{bus.get('electrolytic_rated', 0):g} V, transistors at least "
                            f"{bus.get('mosfet_vds_min', 0):.1f} V",
                  "margin": "derating from NSWC Crane SD-18 (capacitors) and NASA PD-ED-1201 (transistors)"})
    cc, cap = pw.get("bus_cap_calc", {}), pw.get("bus_cap") or {}
    if cc and cap:
        m.append({"title": "Bus capacitor size",
                  "means": "The ESC switches the motors on and off thousands of times a second. Between pulses a "
                           "capacitor next to the ESC holds the voltage up, so the battery leads' inductance can't "
                           "make it dip or spike.",
                  "formula": "capacitance = full-throttle amps x duty x (1 - duty) / (PWM frequency x allowed dip)",
                  "result": f"{pw.get('i_peak_a', 0):.0f} A x 0.25 / (24 kHz x {cc.get('droop_v', 0):.2f} V) = "
                            f"{cc.get('c_min', 0):.0f} uF, so {cap.get('c_uf', 0):g} uF "
                            f"{cap.get('v_rated', 0):g} V",
                  "margin": f"{cap.get('c_uf', 0) / max(cc.get('c_min', 1), 1):.2f} times the minimum"})
    cn = pw.get("connector")
    if cn:
        m.append({"title": "Battery connector current",
                  "means": "Connectors heat up at the contacts. The battery plug must carry the hover current all "
                           "flight long within its rating, derated to 80 %.",
                  "formula": "use = current / (rated current x 0.80)",
                  "result": f"{cn.get('name')}: {pw.get('i_hover_a', 0):.1f} A at hover = "
                            f"{cn.get('continuous_use', 0):.0f} % of its derated rating",
                  "margin": f"full throttle {pw.get('i_peak_a', 0):.0f} A is "
                            f"{cn.get('peak_use', 0):.0f} % of its burst rating"})
    e = N.get("esc_board", {})
    if e:
        m.append({"title": "Motor driver board: heat",
                  "means": "The switching transistors on the ESC board lose a little power each time they switch "
                           "and while they conduct. That becomes heat, which must stay under the chip's limit.",
                  "formula": "chip temperature = air temperature + watts lost x thermal resistance",
                  "result": f"{e.get('t_amb_c', 40):g} C + {e.get('loss_w', 0):.2f} W x {e.get('rth_ja', 0):g} C/W"
                            f" = {e.get('tj_c', 0):.0f} C",
                  "margin": f"limit {e.get('tj_max_c', 125):g} C: {e.get('tj_max_c', 125) - e.get('tj_c', 0):.0f} C "
                            "to spare"})
        m.append({"title": "Motor driver board: voltage spike",
                  "means": "Copper loops store a little energy. When a transistor switches off fast, that energy "
                           "kicks the voltage up for a moment, and the part must survive the peak.",
                  "formula": "spike = loop inductance x current / switching time",
                  "result": f"{e.get('loop_nh', 0):.1f} nH x {e.get('i_full_a', 0):.0f} A / "
                            f"{e.get('t_switch_ns', 0):.0f} ns = {e.get('spike_v', 0):.1f} V, so "
                            f"{e.get('peak_v', 0):.1f} V peak",
                  "margin": f"kept under 90 % of the part's rating"})
    return m


def _rel(path, root: Path) -> str | None:
    if not path or not Path(path).exists():
        return None
    return os.path.relpath(Path(path).resolve(), root.resolve())


# ------------------------------------------------------------------------------------------------ writer

def write(design, ledger, out: Path) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.patches import FancyBboxPatch
    out = Path(out)
    path = out / "project_report.pdf"
    matplotlib.rcParams["text.parse_math"] = False      # dollar signs are money here, not maths markup
    N, sp = design.numbers, design.spec
    ev = list(getattr(ledger, "events", []))
    page = [0]

    def new(title=None):
        page[0] += 1
        f = plt.figure(figsize=(W, H), facecolor=PAPER)
        f.text(0.94, 0.02, str(page[0]), fontsize=8, color=MUTED, ha="right")
        f.text(0.06, 0.02, "Benchwright project report", fontsize=8, color=MUTED)
        if title:
            f.text(0.06, 0.94, title, fontsize=19, fontweight="bold", color=INK)
        return f

    def para(f, y, text, n=98, size=9.6, color=INK, dy=0.0185, x=0.06, **kw):
        for wl in _wrap(text, n):
            f.text(x, y, wl, fontsize=size, color=color, **kw)
            y -= dy
        return y

    links = [("Build book (step-by-step assembly, PDF)", design.files.get("manual_pdf")),
             ("Build book (web pages)", design.files.get("manual_html")),
             ("Board validation report", design.files.get("board_report_pdf")),
             ("Power board Gerbers for JLCPCB", design.files.get("board_gerbers_zip")),
             ("Motor ESC board Gerbers for JLCPCB", design.files.get("esc_gerbers_zip")),
             ("Every calculation, with inputs and outputs", str(out / "calculations.md")),
             ("Full design data (parts, positions, checks)", str(out / "design.json")),
             ("Flight controller settings (ArduPilot)", design.files.get("firmware"))]
    cad = sorted((out / design.variant / "cad").glob("*.stl")) if (out / design.variant / "cad").exists() else []
    if cad:
        links.append(("3D-printable parts (STL folder)", str(cad[0].parent)))
    links = [(t, _rel(p, out)) for t, p in links]
    links = [(t, p) for t, p in links if p]

    with PdfPages(path) as pdf:
        # ---- cover
        f = new()
        f.text(0.06, 0.93, "Project report", fontsize=13, color=ACCENT, fontweight="bold")
        f.text(0.06, 0.895, N.get("concept", {}).get("airframe", "drone").capitalize(), fontsize=26,
               fontweight="bold", color=INK)
        y = para(f, 0.86, f'"{sp.request}"', n=80, size=11.5, style="italic", dy=0.022)
        iso = design.files.get("render_iso")
        if iso and Path(iso).exists():
            ax = f.add_axes([0.06, 0.43, 0.88, y - 0.45])
            ax.imshow(plt.imread(iso))
            ax.set_axis_off()
        bad = [c for c in design.checks if not c.ok and c.severity == "error"]
        warn = [c for c in design.checks if not c.ok and c.severity != "error"]
        from . import requirements as RQ
        unmet = RQ.unmet(design)
        verdict = ("Every goal is met" if not bad else f"{len(bad)} check{'s' if len(bad) > 1 else ''} failed")
        if unmet:
            verdict = "Stopped: " + ", ".join(r["label"].lower() for r in unmet) + " not met"
            f.text(0.06, 0.425, "No build book was written. See requirements_not_met.md for what to change.",
                   fontsize=9.5, color=BAD)
        f.text(0.06, 0.40, verdict, fontsize=16, fontweight="bold", color=GOOD if not bad else BAD)
        f.text(0.06, 0.372, f"{len(design.checks) - len(bad) - len(warn)} of {len(design.checks)} checks passed, "
               f"{len(warn)} to look at, {len(bad)} failed", fontsize=10, color=INK)
        facts = [(f"{design.mass_g():.0f} g", "all-up weight"), (f"{N.get('flight_min', 0):.0f} min", "hover time"),
                 (f"{N.get('tw', 0):.1f}x", "thrust / weight"), (f"${design.cost():.0f}", "all parts")]
        for i, (v, k) in enumerate(facts):
            x = 0.06 + i * 0.225
            f.text(x, 0.31, v, fontsize=20, fontweight="bold", color=INK)
            f.text(x, 0.29, k, fontsize=9, color=MUTED)
        f.text(0.06, 0.245, "In this folder", fontsize=12, fontweight="bold", color=INK)
        y = 0.22
        for t, p in links:
            f.text(0.06, y, t, fontsize=9.5, color=INK)
            f.text(0.47, y, p, fontsize=8.5, color="#1f5fbf", family="monospace", url=p)
            y -= 0.019
        pdf.savefig(f, facecolor=PAPER)
        plt.close(f)

        # ---- how it works
        f = new("How Benchwright worked this out")
        calcs = [e for e in ev if e.get("kind") == "calc"]
        loops = [e for e in ev if e.get("kind") == "loop"]
        calls = [e for e in ev if e.get("kind") == "model"]
        models = sorted({e.get("model") for e in calls if e.get("model")})
        y = para(f, 0.90, "Benchwright splits the job between two kinds of worker. A language model running "
                 "locally on Lemonade reads the request and makes the judgement calls (what kind of airframe, which "
                 "trade-offs matter). Everything that is a number comes from engcalc, a library of engineering "
                 "calculators: the model never guesses a thrust, a temperature or a wire size.")
        y -= 0.01
        stats = [(str(len(calls)) if calls else "offline", "model calls" + (f" ({', '.join(models)})" if models
                                                                          else "")),
                 (str(len(calcs)), "calculator runs, each logged with inputs and outputs"),
                 (str(len(loops)), "times a check sent the design back to an earlier stage")]
        for v, k in stats:
            f.text(0.06, y, v, fontsize=14, fontweight="bold", color=ACCENT)
            f.text(0.2, y + 0.002, k, fontsize=9.5, color=INK)
            y -= 0.03
        y -= 0.01
        f.text(0.06, y, "The stages, in order", fontsize=12, fontweight="bold", color=INK)
        y -= 0.027
        stages = [("Requirements", "turn the sentence into numbers: payload, minutes, budget, GPS, style"),
                  ("Concept", "pick the airframe and layout"),
                  ("Propulsion", "screen motor, prop and battery combinations; size for hover and full throttle"),
                  ("Power and control", "flight controller, ESC, receiver, GPS and their ports"),
                  ("Placement", "where every part sits, so the weight is centred"),
                  ("Boards", "design the power board and a per-motor driver board, check them, write factory "
                   "files"),
                  ("Chassis and wiring", "arms, plates, clamps; every wire routed, sized and cut to length"),
                  ("Verify", "re-weigh with the real parts; if the weight moved, size the propulsion again"),
                  ("Make", "printability, bill of materials, firmware settings, renders and the build book")]
        for i, (a, b) in enumerate(stages, 1):
            f.text(0.06, y, f"{i}", fontsize=10, fontweight="bold", color="white",
                   bbox=dict(boxstyle="circle,pad=0.3", facecolor=INK, edgecolor="none"))
            f.text(0.1, y, a, fontsize=10, fontweight="bold", color=INK)
            y = para(f, y, b, n=70, size=9.2, x=0.3)
            y -= 0.008
        if loops:
            y -= 0.01
            f.text(0.06, y, "Where it went back and changed its mind", fontsize=12, fontweight="bold", color=INK)
            y -= 0.025
            seen = set()
            for e in loops:
                r = e.get("reason", "")
                if r in seen:
                    continue
                seen.add(r)
                y = para(f, y, "- " + r, n=100, size=8.8)
                if y < 0.08:
                    break
        pdf.savefig(f, facecolor=PAPER)
        plt.close(f)

        # ---- how the parts fit
        f = new("How the parts fit together")
        ex = design.files.get("render_exploded")
        if ex and Path(ex).exists():
            ax = f.add_axes([0.06, 0.52, 0.88, 0.39])
            ax.imshow(plt.imread(ex))
            ax.set_axis_off()
        P = design.parts
        parts = [("Frame", f"A printed bottom and top plate joined by four 25 mm posts. "
                 f"{'Carbon tube arms (' + N.get('arm_tube', '') + ') clamp' if N.get('arm_kind') == 'tube' else 'Printed arms bolt'} "
                 "into the bottom plate; landing legs hang off the arms."),
                 ("Propulsion", f"{sp.rotors} x {P.get('motor', {}).get('name', '')} with "
                  f"{P.get('prop', {}).get('name', '')}, spinning in opposite pairs so the drone does not twist."),
                 ("Power", f"{P.get('battery', {}).get('name', '')} on top, strapped over the centre. Its lead "
                  "goes to the ESC; a small power board makes 5 V for the electronics."),
                 ("Control", f"{P.get('esc', {}).get('name', '')} under the {P.get('fc', {}).get('name', '')}, "
                  "stacked on the four centre bolts with soft grommets so motor vibration does not reach the "
                  "sensors."),
                 ("Radio and GPS", "Receiver at the back with its antenna clear of the props; GPS on top, away "
                  "from the power wires that would confuse its compass."),
                 ("Claw", "A printed claw frame under the centre carries the servo, two geared jaws with soft "
                  "pads, a downward camera and a rangefinder. The servo has its own 5 V supply so a stalled grip "
                  "cannot reset the flight controller.") if sp.gripper else
                 ("Payload", f"The {sp.payload_desc or 'payload'} rides in a printed cradle under the centre, "
                  "right under the thrust, so it does not tip the drone.")]
        y = 0.49
        for a, b in parts:
            f.text(0.06, y, a, fontsize=10.5, fontweight="bold", color=INK)
            y = para(f, y, b, n=78, size=9.3, x=0.24)
            y -= 0.012
        pdf.savefig(f, facecolor=PAPER)
        plt.close(f)

        # ---- goals table
        f = new("How we know it does what was asked")
        y = para(f, 0.905, "Each goal from the request, and the checks behind it. A check is a calculation with a "
                 "limit: it passes only if the number lands on the right side. The checks' own words follow each "
                 "goal.", size=9.4)
        y -= 0.01
        for g in goals(design):
            col = {"PASS": GOOD, "FAIL": BAD, "CHECK": WARN}.get(g["status"], MUTED)
            cs = [_chk(design, c) for c in g["checks"] if _chk(design, c)]
            need = 0.03 + 0.018 * len(_wrap(g["how"], 82)) + 0.016 * len(cs)
            if y - need < 0.05:
                pdf.savefig(f, facecolor=PAPER)
                plt.close(f)
                f = new("How we know it does what was asked (continued)")
                y = 0.9
            f.add_artist(FancyBboxPatch((0.05, y - need + 0.012), 0.9, need, transform=f.transFigure,
                                        boxstyle="round,pad=0,rounding_size=0.008", facecolor=PANEL,
                                        edgecolor="#d5d9e0"))
            f.text(0.07, y - 0.008, g["status"], fontsize=8.5, fontweight="bold", color="white",
                   bbox=dict(boxstyle="round,pad=0.25", facecolor=col, edgecolor="none"))
            f.text(0.16, y - 0.008, g["goal"], fontsize=11, fontweight="bold", color=INK)
            yy = para(f, y - 0.03, g["how"], n=82, size=9.2, x=0.16)
            for c in cs:
                m, mc = _mark(c)
                f.text(0.16, yy, m, fontsize=7, fontweight="bold", color=mc)
                f.text(0.215, yy, (c.message[:118] + "...") if len(c.message) > 120 else c.message, fontsize=7,
                       color=MUTED)
                yy -= 0.016
            y -= need + 0.012
        pdf.savefig(f, facecolor=PAPER)
        plt.close(f)

        # ---- requirements, word for word
        from . import requirements as RQ
        reqs = N.get("requirements", [])
        if reqs:
            f = new("What you asked for, word for word")
            y = para(f, 0.905, "Every requirement in the request is a hard rule. Benchwright keeps your own words "
                     "next to each one, measures the finished design against it, and refuses to write a build book "
                     "if any fails, unless you let that one go yourself.", size=9.4)
            y -= 0.012
            cols = [(0.06, "Requirement"), (0.25, "Your words"), (0.48, "Needs"), (0.66, "This design"),
                    (0.86, "Result")]
            for x, t in cols:
                f.text(x, y, t, fontsize=8.8, fontweight="bold", color=MUTED)
            y -= 0.008
            f.add_artist(plt.Line2D([0.06, 0.94], [y, y], color="#d5d9e0", lw=0.8, transform=f.transFigure))
            y -= 0.02
            for r in reqs:
                st, col = (("LET GO", WARN) if r.get("allowed") and not r["ok"] else
                           ("PASS", GOOD) if r["ok"] else ("FAIL", BAD))
                meas = RQ.fmt(r["measured"], r["unit"])
                if r["id"] == "REQ-PAYLOAD":
                    meas = "lifts up to " + meas
                cells = [(0.06, _wrap(r["label"], 20), dict(fontweight="bold")),
                         (0.25, _wrap(f'"{r["source_text"]}"', 26), dict(style="italic")),
                         (0.48, _wrap(str(r.get("want", "")), 20), {}),
                         (0.66, _wrap(meas, 20), {})]
                rows_n = max(len(c[1]) for c in cells)
                for x, ws, kw in cells:
                    for i, wl in enumerate(ws):
                        f.text(x, y - i * 0.015, wl, fontsize=8.6, color=INK, **kw)
                f.text(0.86, y, st, fontsize=8, fontweight="bold", color="white",
                       bbox=dict(boxstyle="round,pad=0.25", facecolor=col, edgecolor="none"))
                y -= 0.015 * rows_n + 0.013
            der = N.get("derived_needs", [])
            if der:
                y -= 0.015
                f.text(0.06, y, "Added because physics needs it", fontsize=12, fontweight="bold", color=INK)
                y -= 0.024
                for d in der:
                    y = para(f, y, f"- {d['need']}: {d['why']}.", n=100, size=9)
            oos = N.get("out_of_scope", [])
            y -= 0.015
            f.text(0.06, y, "Left out because you did not ask for it", fontsize=12, fontweight="bold", color=INK)
            y -= 0.024
            if oos:
                for d in oos:
                    y = para(f, y, f"- {d['requirement']} ({d['was']}): {d['why']}.", n=100, size=9)
            else:
                y = para(f, y, "Nothing. Every feature and every bought part traces to your words or to a "
                         "physical need above.", size=9)
            y = para(f, y - 0.01, "Small language models sometimes add things nobody asked for. Benchwright only "
                     "keeps a feature if the request has words for it, and only keeps a part if a requirement or a "
                     "physical need calls for it; anything else lands in this list instead of on your bill.",
                     size=8.6, color=MUTED)
            pdf.savefig(f, facecolor=PAPER)
            plt.close(f)

        # ---- why each part
        rat = N.get("rationale", [])
        if rat:
            labels = {r["id"]: r["label"] for r in RQ.stated(sp)}
            f = new("Why each part was chosen")
            y = 0.905
            for r in rat:
                alts = r.get("alternatives") or []
                lines = len(_wrap(r["why"], 84)) + len(alts) + (1 if r.get("margin") else 0) + 1
                need = 0.022 + 0.016 * lines
                if y - need < 0.05:
                    pdf.savefig(f, facecolor=PAPER)
                    plt.close(f)
                    f = new("Why each part was chosen (continued)")
                    y = 0.905
                f.text(0.06, y, r["part"][:80], fontsize=10.5, fontweight="bold", color=INK)
                y -= 0.018
                serves = ", ".join(labels.get(i, i) for i in r["serves"])
                tag = ("Serves: " + serves) if serves else ("Needed: " + (r.get("derived") or ""))
                f.text(0.08, y, tag[:110], fontsize=8.6, color=ACCENT, fontweight="bold")
                y -= 0.017
                y = para(f, y, r["why"], n=84, size=8.9, x=0.08, dy=0.016)
                if r.get("margin"):
                    f.text(0.08, y, "Margin: " + r["margin"], fontsize=8.6, color=GOOD)
                    y -= 0.016
                for a in alts:
                    f.text(0.08, y, f"Not {a['name'][:46]}: {a['why']}"[:118], fontsize=8.2, color=MUTED)
                    y -= 0.016
                y -= 0.012
            pdf.savefig(f, facecolor=PAPER)
            plt.close(f)

        # ---- carts
        carts = N.get("carts")
        if carts:
            f = new("Buy it: one cart per shop")
            y = para(f, 0.905, "Each part goes to the shop that has it in stock for the least, counting shipping "
                     "and how many separate orders you would place. Every link below was opened and checked when "
                     "this report was made. Benchwright never signs in or buys: you check the cart and pay.",
                     size=9.4)
            y -= 0.012
            for c in carts.get("shops", []):
                f.text(0.06, y, c["shop"], fontsize=11, fontweight="bold", color=INK)
                f.text(0.6, y, f"${c['total']:.2f} for {c['lines']} item{'s' if c['lines'] != 1 else ''}",
                       fontsize=10, color=INK)
                y -= 0.019
                if c.get("url"):
                    f.text(0.08, y, ("Open cart: " + c["url"])[:110], fontsize=7.8, color="#1f5fbf",
                           family="monospace", url=c["url"])
                    y -= 0.016
                if c.get("file"):
                    f.text(0.08, y, f"Upload file: {c['file']}  ({c.get('how', '')})"[:118], fontsize=8,
                           color=INK)
                    y -= 0.016
                f.text(0.08, y, (c.get("checked") or "")[:120], fontsize=7.8,
                       color=GOOD if c.get("ok") else WARN)
                y -= 0.024
                if y < 0.12:
                    break
            y = para(f, y - 0.01, f"All shops: ${carts.get('total', 0):.2f}. Prints, screws and wire you may "
                     "already have are listed separately in carts.md.", size=9.2)
            pdf.savefig(f, facecolor=PAPER)
            plt.close(f)

        # ---- the maths
        items = maths(design)
        f = new("The maths, in plain words")
        y = para(f, 0.905, "Each number is explained the same way: what it means, the formula, what this design "
                 "gives, and how much room is left. All of them were computed by engcalc calculators; the inputs and "
                 "outputs of every run are in calculations.md.", size=9.4)
        y -= 0.012
        for it in items:
            need = 0.035 + 0.017 * (len(_wrap(it["means"], 92)) + 3)
            if y - need < 0.05:
                pdf.savefig(f, facecolor=PAPER)
                plt.close(f)
                f = new("The maths, in plain words (continued)")
                y = 0.9
            f.text(0.06, y, it["title"], fontsize=11, fontweight="bold", color=INK)
            y = para(f, y - 0.021, it["means"], n=92, size=9.0, dy=0.017)
            for lab, key, fam in (("Formula", "formula", "monospace"), ("Result", "result", None),
                                  ("Margin", "margin", None)):
                f.text(0.06, y, lab, fontsize=8.6, fontweight="bold", color=ACCENT)
                f.text(0.15, y, it[key], fontsize=8.4 if fam else 8.8, color=INK, family=fam or "sans-serif")
                y -= 0.017
            y -= 0.014
        pdf.savefig(f, facecolor=PAPER)
        plt.close(f)

        # ---- weight and money
        f = new("Where the weight and the money go")
        groups: dict[str, list] = {}
        for b in design.bom:
            groups.setdefault(b.kind, []).append(b)
        names = {"buy": "bought parts", "print": "printed parts", "board": "board parts", "fab": "circuit boards",
                 "wire": "wire", "hardware": "screws and hardware"}
        ks = sorted(groups, key=lambda k: -sum(x.total for x in groups[k]))
        ax = f.add_axes([0.27, 0.62, 0.63, 0.26])
        vals = [sum(x.total for x in groups[k]) for k in ks]
        ax.barh([names.get(k, k) for k in ks][::-1], vals[::-1], color=ACCENT)
        for i, v in enumerate(vals[::-1]):
            ax.text(v, i, f"  ${v:.0f}", va="center", fontsize=9, color=INK)
        ax.set_xlabel("US dollars, typical prices", fontsize=9)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.set_facecolor(PAPER)
        ax.tick_params(labelsize=9)
        f.text(0.06, 0.9, f"Total ${design.cost():.0f}" + (f" against a ${sp.budget_usd:g} budget" if sp.budget_usd
                                                          else ""), fontsize=12, fontweight="bold", color=INK)
        top = sorted(design.bom, key=lambda b: -b.total)[:10]
        y = 0.55
        f.text(0.06, y, "The ten biggest items", fontsize=12, fontweight="bold", color=INK)
        y -= 0.026
        for b in top:
            f.text(0.06, y, f"${b.total:.0f}", fontsize=9.5, fontweight="bold", color=INK)
            f.text(0.14, y, f"{b.qty:g} x {b.name}"[:90], fontsize=9.2, color=INK)
            y -= 0.02
        y -= 0.015
        y = para(f, y, f"All-up weight {design.mass_g():.0f} g, of which the battery is "
                 f"{design.parts.get('battery', {}).get('mass_g', 0)} g and the payload {sp.payload_g or 0:.0f} g. "
                 "Prices are typical catalog prices: your shop will differ a little. The full list, with a line "
                 "for every screw, is the build book's parts page and design.json.", size=9.3)
        pdf.savefig(f, facecolor=PAPER)
        plt.close(f)

        # ---- limits and honesty
        f = new("What this report cannot promise")
        y = 0.9
        lim = ["Part numbers come from a catalog of typical parts. Check your actual motor, battery and ESC "
               "datasheets against the numbers here before you buy.",
               "Live stock for the circuit-board parts is checked at order time; until then those lines show "
               "CHECK in the board report.",
               "The design has not flown. The first power-up and first hover steps in the build book are there "
               "to catch mistakes cheaply: use a smoke stopper, props off, and a low first hover over grass.",
               "Flight time is a hover figure. Fast flying, wind and cold batteries all cut it."]
        for c in design.checks:
            if not c.ok:
                lim.append(f"{c.id}: {c.message}")
        for t in lim:
            y = para(f, y, "- " + t, n=95, size=9.4)
            y -= 0.01
        pdf.savefig(f, facecolor=PAPER)
        plt.close(f)
    design.files["project_report_pdf"] = str(path)
    return path
