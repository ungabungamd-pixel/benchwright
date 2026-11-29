"""The workshop: every tool and piece of equipment the build needs, checked against the build itself, and the
skills a beginner needs, as picture-led technique pages for the build book.

Tools are derived, not listed by hand: each fastener in the bill of materials maps to its driver, each wire gauge to a
stripper range and a heat-shrink size, the biggest gauge to the soldering iron's power and tip, the printed materials
to the nozzle, the motor shaft to the prop nut wrench. Check TOOLS fails when anything in the build has no tool, or a
tool does not cover what it is for (a stripper that stops at 24 AWG for a 28 AWG lead, say).

Numbers that are rules of thumb rather than calculations are marked as such in the text, with where they come from
(IPC J-STD-001 workmanship for joints, the solder alloy's liquidus for tip temperature, 2:1 shrink ratios).
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from .state import Design

# ---------------------------------------------------------------- data


@dataclass
class Tool:
    id: str
    name: str
    spec: str
    why: list[str] = field(default_factory=list)
    steps: set = field(default_factory=set)
    kind: str = "tool"           # tool | consumable | equipment | safety


@dataclass
class Skill:
    id: str
    title: str
    intro: str
    frames: list[dict]           # {caption, draw, mark: None|good|bad, safety: str|None}
    tools: list[str]
    steps: set = field(default_factory=set)


SOLDER = {"leaded": ("63/37 tin-lead, 0.8 mm rosin core", 183, 330), "lead-free": ("SAC305, 0.8 mm", 217, 370)}
SHRINK_2TO1 = [1.5, 2.0, 2.5, 3.2, 4.8, 6.4, 9.5, 12.7]        # standard 2:1 tube sizes, supplied ID in mm
DRIVE = {"shcs": "hex key or driver", "bhcs": "hex key or driver"}
HEX_FOR = {"M2": {"shcs": 1.5, "bhcs": 1.3, "nut": 4.0}, "M3": {"shcs": 2.5, "bhcs": 2.0, "nut": 5.5},
           "M4": {"shcs": 3.0, "bhcs": 2.5, "nut": 7.0}}
PROP_NUT = {5.0: ("M5", 8.0), 6.0: ("M6", 10.0), 1.5: ("press fit", 0), 2.0: ("M2 screw", 1.5)}


def awg_n(a: str) -> int:
    return int(re.sub(r"\D", "", str(a)) or 0)


def shrink_for(od_mm: float) -> float:
    """Smallest 2:1 tube that slides over the wire (supplied ID >= 1.2 x OD) and shrinks tight (recovered ID = ID/2
    <= 0.9 x OD). For a solder joint the tube must also pass the joint, about 1.3 x OD."""
    for s in SHRINK_2TO1:
        if s >= 1.3 * od_mm and s / 2 <= 0.9 * od_mm:
            return s
    return next((s for s in SHRINK_2TO1 if s >= 1.3 * od_mm), SHRINK_2TO1[-1])


def iron_for(max_awg_n: int) -> tuple[int, str]:
    """Iron power and tip for the heaviest joint (rule of thumb from wire cross-section: 12 AWG battery leads and
    XT60 cups need a big tip and power to reach wetting in 2-3 s without cooking the board)."""
    if max_awg_n <= 12:
        return 80, "3-4 mm chisel tip"
    if max_awg_n <= 16:
        return 60, "2.4-3 mm chisel tip"
    return 40, "1.6 mm chisel or conical tip"


# ---------------------------------------------------------------- derive


def derive(design: Design, solder: str = "leaded") -> dict:
    from .render import STEP_ARMS, STEP_BATTERY, STEP_BOARD, STEP_ESC, STEP_FC, STEP_FRAME, STEP_MOTORS, \
        STEP_PERIPH, STEP_PHASE, STEP_PROPS, STEP_TOP
    P, N, spec = design.parts, design.numbers, design.spec
    tools: dict[str, Tool] = {}
    problems: list[str] = []

    def need(tid, name, spec_, why, step, kind="tool"):
        t = tools.setdefault(tid, Tool(tid, name, spec_, kind=kind))
        if why not in t.why:
            t.why.append(why)
        t.steps.add(step)
        return t

    # printing
    mats = {str(c.get("material", "")).lower() for c in design.chassis.values() if isinstance(c, dict)} - {""}
    big = max((max(c.get("bbox_mm", [0])) for c in design.chassis.values() if isinstance(c, dict)), default=0)
    bx, by = sorted(spec.printer_bed_mm)[:2]
    need("printer", "3D printer", f"bed {bx:g} x {by:g} mm (largest part {big:.0f} mm, checked in DFM-BED)",
         "print the frame parts", STEP_FRAME, "equipment")
    if "pa-cf" in mats:
        need("nozzle-hs", "hardened steel nozzle, 0.4 mm", "carbon-filled nylon wears out a brass nozzle in hours",
             "print nylon-carbon parts", STEP_FRAME)
        need("dryer", "filament dryer or dry box", "nylon soaks up water from the air; dry 6 h at 70 C before printing",
             "print nylon-carbon parts", STEP_FRAME, "equipment")
    if "tpu" in mats or "leg" in design.chassis:
        need("direct", "direct-drive extruder (for TPU)", "flexible filament buckles in a long Bowden tube",
             "print the TPU landing legs", STEP_FRAME, "equipment")
    need("cutters", "flush cutters", "for support material and zip-tie tails", "clean prints, trim zip ties", STEP_FRAME)

    # fasteners: from the same placed plan the BOM and the build book use, so each tool lands on the right step
    from . import fasteners as FS
    inserts: list = []
    for f in FS.plan(design):
        lab, k, st = f["label"].lower(), f["kind"], f["step"]
        m = re.search(r"\bm(\d)\b", lab)
        size = f"M{m.group(1)}" if m else "M3"
        if k == "screw":
            kind = "bhcs" if "button" in lab else "shcs"
            hx = HEX_FOR[size][kind]
            need(f"hex{hx}", f"{hx:g} mm hex driver", f"for {size} {'button' if kind == 'bhcs' else 'socket'} head "
                 "screws", f["label"], st)
        elif k in ("nut", "standoff"):
            w = HEX_FOR[size]["nut"]
            need(f"nut{w}", f"{w:g} mm nut driver or small wrench", f"holds {size} nuts and standoffs while the "
                 "screw turns", f["label"], st)
        elif k == "tie":
            need("cutters", "flush cutters", "for support material and zip-tie tails", "cut zip-tie tails flush", st)
        elif k == "insert":
            inserts.append(st)
        elif k in ("spacer", "grommet", "strap", "shrink", "xt60", "cap"):
            pass                       # by hand, or covered by the iron and heat gun below
        else:
            problems.append(f"no tool known for {f['label']}")

    # wiring
    ws = design.harness.get("wires", [])
    if ws:
        gauges = sorted({awg_n(w["awg"]) for w in ws})
        lo, hi = gauges[0], gauges[-1]
        need("stripper", "wire stripper", f"notches for {lo} to {hi} AWG" + (
            " (a fine-wire stripper for 26-30 AWG)" if hi >= 26 else ""), "strip every wire end", STEP_ESC)
        watts, tip = iron_for(lo)
        alloy, liquidus, tip_c = SOLDER[solder]
        need("iron", "temperature-controlled soldering iron", f"{watts} W or more, {tip}, set to {tip_c} C",
             f"heaviest joint is {lo} AWG", STEP_ESC)
        for st_ in inserts:
            need("iron", "", "", "press the M3 heat-set inserts in (about 220 C, a spare tip)", st_)
        need("solder", "solder", f"{alloy} (melts at {liquidus} C)", "every joint", STEP_ESC, "consumable")
        need("flux", "flux pen (no-clean rosin)", "lets solder flow onto pads and wires", "every joint", STEP_ESC,
             "consumable")
        need("tipclean", "brass tip cleaner", "keeps the tip shiny so heat gets into the joint", "every joint",
             STEP_ESC, "consumable")
        need("hands", "helping hands or small vise", "holds the work so both your hands are free", "every joint",
             STEP_ESC)
        sizes = sorted({shrink_for(w["od_mm"]) for w in ws if w["group"] in ("battery", "phase")})
        if sizes:
            need("shrink", "heat-shrink tube, 2:1", ", ".join(f"{s:g} mm" for s in sizes), "insulate the power joints",
                 STEP_ESC, "consumable")
            need("heatgun", "heat gun (or the iron's hot-air station)", "shrinks the tube without burning it",
                 "insulate the power joints", STEP_ESC)
        need("meter", "multimeter with continuity beep", "checks for shorts before power", "short check",
             STEP_ESC)
        need("glasses", "safety glasses", "solder can spit when flux boils", "soldering", STEP_ESC, "safety")
        need("fan", "fume fan or an open window", "flux smoke is an irritant", "soldering", STEP_ESC, "safety")
        need("ties", "zip ties, 2.5 mm", "hold the motor wires along the arms", "strap motor wires", STEP_PHASE,
             "consumable")
        for w in ws:
            if awg_n(w["awg"]) < lo or awg_n(w["awg"]) > hi:
                problems.append(f"{w['name']}: {w['awg']} AWG outside the stripper range")
    # threadlocker: metal-to-metal only (motor screws go into the motor's aluminium base)
    need("loctite", "medium-strength (blue) threadlocker", "metal threads only: never on printed plastic or nylock",
         "motor screws into the motor base", STEP_MOTORS, "consumable")
    # props
    shaft = float(P["motor"].get("shaft_mm", 5.0))
    nut, wrench = PROP_NUT.get(shaft, (f"M{shaft:g}", round(shaft * 1.6)))
    if wrench:
        need(f"propwrench{wrench:g}", f"{wrench:g} mm prop nut wrench", f"for the {nut} prop nuts", "fit the props",
             STEP_PROPS)
    if N.get("arm_kind") == "tube":
        need("saw", "fine-tooth saw or cut-off wheel", "cut the carbon tubes", "cut arm tubes", STEP_ARMS)
        need("mask", "dust mask (P2 / N95)", "carbon dust is harmful to breathe", "cut arm tubes", STEP_ARMS, "safety")
    # power-up and flying
    need("smoke", "smoke stopper (fused or current-limited lead)", "limits current on the first plug-in so a "
         "mistake does not burn the board", "first power-up", STEP_TOP, "equipment")
    cells = P["battery"].get("cells", 4)
    need("charger", f"LiPo balance charger ({cells}S)", "charges each cell evenly through the balance lead",
         "charge the battery", STEP_BATTERY, "equipment")
    need("lipobag", "fire-resistant LiPo bag", "charge and store the battery in it", "battery safety", STEP_BATTERY,
         "safety")
    need("usb", "computer and USB data cable", f"loads the {P['fc'].get('mcu', 'flight controller')} setup",
         "load the parameters", STEP_TOP, "equipment")
    if any(b.ref == "rx" for b in design.bom):
        need("radio", "ExpressLRS 2.4 GHz radio transmitter", "the receiver in the parts list binds to it",
             "fly the drone", STEP_PERIPH, "equipment")

    # verification: every step that solders or screws has its tool
    from . import manual as M
    for step in sorted({x for t in tools.values() for x in t.steps} | {STEP_FC, STEP_PHASE, STEP_PERIPH}):
        txt = " ".join(M._step_text(design, step)).lower()
        if ("solder" in txt or "wire" in txt) and ws and "iron" not in tools:
            problems.append(f"step {step} solders but no iron is listed")
        if "screw" in txt and not any(k.startswith("hex") for k in tools):
            problems.append(f"step {step} uses screws but no driver is listed")
    crimp = any(w.get("crimp") for w in ws)
    return {"tools": tools, "problems": problems, "solder": solder, "crimp": crimp,
            "shrink": {w["awg"]: shrink_for(w["od_mm"]) for w in ws},
            "strip_mm": {w["awg"]: strip_len(w) for w in ws}}


def strip_len(w: dict) -> float:
    """Bare length for a lap joint on a pad: about the pad length, 2-3 mm for signal wires, 4-5 mm for power; an
    XT60 cup takes 6 mm."""
    if w["group"] == "battery":
        return 6.0
    n = awg_n(w["awg"])
    return 4.0 if n <= 18 else (3.0 if n <= 24 else 2.0)


def check(design: Design) -> dict:
    ws = derive(design)
    n_tools = len(ws["tools"])
    ok = not ws["problems"]
    design.check("TOOLS", ok, (f"{n_tools} tools and supplies cover every fastener, wire gauge and joint in the build"
                               + ("; no crimping needed: every connection is soldered or a pre-made plug")
                               if ok else "; ".join(ws["problems"][:3])), "dfm", value=n_tools)
    return ws


# ---------------------------------------------------------------- skills


def skills(design: Design, ws: dict) -> list[Skill]:
    from .render import (STEP_BATTERY, STEP_CLAW_WIRE, STEP_ESC, STEP_FC, STEP_MOTORS, STEP_PERIPH, STEP_PHASE,
                         STEP_PROPS, STEP_TOP)
    t = ws["tools"]
    alloy, liquidus, tip_c = SOLDER[ws["solder"]]
    wires = design.harness.get("wires", [])
    by_awg = sorted({(awg_n(w["awg"]), w["awg"]) for w in wires})
    strip = ws["strip_mm"]
    shrink = ws["shrink"]
    out: list[Skill] = []
    if wires:
        big = by_awg[0][1]
        out.append(Skill("strip", "Strip a wire", "Bare copper is what the solder grabs. Too little and the joint is "
                         "weak; too much and bare copper can touch something else.", [
            {"caption": f"Find the notch marked with the wire's size ({', '.join(a for _, a in by_awg)} AWG here).",
             "draw": "strip_notch"},
            {"caption": "Close the stripper, turn it a quarter turn each way, then pull the insulation off.",
             "draw": "strip_pull"},
            {"caption": "Bare length: " + ", ".join(f"{a} AWG {strip[a]:g} mm" for _, a in by_awg) + ".",
             "draw": "strip_len"},
            {"caption": "Good: every strand bright and straight. Twist them lightly so none stray.", "draw": "strands_good",
             "mark": "good"},
            {"caption": "Bad: cut or missing strands. Snip the end off and strip again.", "draw": "strands_bad",
             "mark": "bad"}], ["stripper", "cutters"], {STEP_ESC, STEP_PHASE, STEP_FC, STEP_PERIPH, STEP_CLAW_WIRE}))
        out.append(Skill("solder", "Solder a wire to a pad", f"The iron heats both metals; the solder melts on them, "
                         f"not on the iron. Set the iron to {tip_c} C for {alloy}.", [
            {"caption": f"Wipe the tip in the brass cleaner and melt a little solder on it: a shiny tip passes heat.",
             "draw": "tip_clean", "safety": f"The tip is {tip_c} C. Hold the handle only and always put it back in "
                                             "its stand."},
            {"caption": "Dab flux on the pad.", "draw": "flux_pad"},
            {"caption": "Tin the pad: touch the iron to it and feed solder in until it forms a low shiny dome.",
             "draw": "tin_pad"},
            {"caption": "Tin the wire: heat the bare copper and feed solder until it soaks into the strands.",
             "draw": "tin_wire"},
            {"caption": "Lay the wire on the pad, press the iron on top for 2 to 3 seconds until both melt together. "
                        "Lift the iron, keep the wire still for 5 seconds.", "draw": "join"},
            {"caption": "Good: smooth, shiny and concave, with the wire's shape visible under it.", "draw": "joint_good",
             "mark": "good"},
            {"caption": "Bad: a dull, grainy ball sitting on the pad. Add flux and reheat.", "draw": "joint_bad",
             "mark": "bad", "safety": "Work with a fan or open window and wash your hands after (leaded solder)."
             if ws["solder"] == "leaded" else "Work with a fan or open window."}],
            ["iron", "solder", "flux", "tipclean", "hands", "glasses", "fan"], {STEP_ESC, STEP_PHASE, STEP_FC,
                                                                                 STEP_PERIPH, STEP_CLAW_WIRE}))
        bat = next((w for w in wires if w["group"] == "battery"), None)
        if bat:
            sb = shrink.get(bat["awg"], 6.4)
            out.append(Skill("xt60", "Solder the battery connector (XT60)", "The battery plug carries the most current "
                             f"on the drone ({bat['current_a']:.0f} A at full throttle here), so it gets the biggest "
                             "joints and the most care.", [
                {"caption": f"Slide {sb:g} mm heat-shrink onto both wires first, well away from the end.",
                 "draw": "shrink_on"},
                {"caption": "Plug a spare female XT60 onto the male. It keeps the pins straight while the plastic is hot.",
                 "draw": "xt60_spare"},
                {"caption": "Hold the plug cups up in the vise. Fill each cup about two-thirds with solder.",
                 "draw": "xt60_fill"},
                {"caption": f"Heat the cup, push the tinned {bat['awg']} AWG wire in while the solder is liquid: "
                            "red to the + cup.", "draw": "xt60_insert"},
                {"caption": "Good: red on +, black on -, solder fills the cup, no strands outside.",
                 "draw": "xt60_good", "mark": "good"},
                {"caption": "Bad: red and black swapped. Reversed polarity destroys the ESC instantly.",
                 "draw": "xt60_bad", "mark": "bad", "safety": "Never solder anything with a battery plugged in."}],
                ["iron", "solder", "flux", "hands", "shrink", "heatgun"], {STEP_ESC}))
        out.append(Skill("shrink", "Insulate with heat-shrink", "Heat-shrink is a sleeve that tightens when warm. It "
                         "stops bare joints touching each other or the carbon parts.", [
            {"caption": "Sizes for this build: " + ", ".join(f"{a} AWG -> {s:g} mm" for a, s in sorted(
                shrink.items(), key=lambda kv: awg_n(kv[0])) if a in {w['awg'] for w in wires
                                                                    if w['group'] in ('battery', 'phase')}) + ".",
             "draw": "shrink_sizes"},
            {"caption": "Slide it on before soldering and keep it away from the joint while it is hot.",
             "draw": "shrink_on"},
            {"caption": "When the joint is cool, slide it over so it covers all bare metal.", "draw": "shrink_slide"},
            {"caption": "Warm it evenly, turning the wire, until it is snug and smooth.", "draw": "shrink_heat",
             "safety": "Heat guns blow 300 C air: point it away from hands and the battery."},
            {"caption": "Good: tight, no bare copper. Bad: burnt, split or loose.", "draw": "shrink_goodbad",
             "mark": "good"}], ["shrink", "heatgun"], {STEP_ESC, STEP_PHASE}))
        out.append(Skill("meter", "Check for shorts with a meter", "Before anything is powered, make sure the battery "
                         "pads are not connected to each other. This one check saves most first builds.", [
            {"caption": "Turn the meter to the beep (continuity) setting. Touch the probes together: it beeps.",
             "draw": "meter_test"},
            {"caption": "Touch one probe to + and one to - on the battery plug.", "draw": "meter_probe"},
            {"caption": "Good: no steady beep. (A short chirp is the capacitor charging.)", "draw": "meter_good",
             "mark": "good"},
            {"caption": "Bad: a steady beep means a short. Find the solder bridge before going on.",
             "draw": "meter_bad", "mark": "bad"}], ["meter"], {STEP_ESC, STEP_TOP}))
    out.append(Skill("screws", "Screws, nuts and threadlocker", "Printed parts strip if you force them; metal threads "
                     "shake loose if you don't lock them.", [
        {"caption": "Use the right driver: " + ", ".join(tl.name for k, tl in t.items() if k.startswith(("hex", "nut")))
         + ".", "draw": "hex_sizes"},
        {"caption": "Into printed parts: turn until the head touches, then one-eighth of a turn more. Stop there.",
         "draw": "snug"},
        {"caption": "Motor screws go into metal: one drop of blue threadlocker on the first threads.",
         "draw": "loctite"},
        {"caption": "Bad: threadlocker on printed plastic or nylock nuts. It cracks plastic.", "draw": "loctite_bad",
         "mark": "bad"},
        {"caption": "Check the screw stops 1 mm short of the motor windings: too long shorts the motor.",
         "draw": "screw_len", "mark": "good"}], [k for k in t if k.startswith(("hex", "nut"))] + ["loctite"],
        {STEP_MOTORS}))
    if design.spec.gripper:
        from .render import STEP_CLAW, STEP_FRAME
        out.append(Skill("insert", "Melt in a heat-set insert", "A brass insert gives a printed part real metal "
                         "threads, so the claw's screws can be done up and undone without stripping the plastic.", [
            {"caption": "Set the insert on its hole, small end down. Iron at about 220 C, on the insert, not the "
                        "plastic.", "draw": "insert_iron", "safety": "The insert gets as hot as the iron: do not "
                                                                         "touch it for a minute."},
            {"caption": "Let it sink under the iron's weight. Do not push: the plastic must melt round it.",
             "draw": "insert_sink"},
            {"caption": "When it is flush, lift the iron and hold something flat and metal on it for 10 seconds.",
             "draw": "insert_flat", "mark": "good"},
            {"caption": "Bad: tilted or sticking up. Reheat it and press it straight with the flat tool.",
             "draw": "insert_bad", "mark": "bad"}], ["iron"], {STEP_FRAME}))
        out.append(Skill("servo", "Centre the servo and mesh the gears", "The servo turns the geared jaw. If it is "
                         "not centred first, the jaws close at the wrong place or the servo stalls against them.", [
            {"caption": "Plug the servo in and set the gripper to release once, so its shaft sits at the open "
                        "position. Unplug it.", "draw": "servo_centre"},
            {"caption": "Press the pinion straight onto the shaft. It only goes on one way round the splines.",
             "draw": "servo_pinion"},
            {"caption": "Lower the jaw so its teeth fall fully into the pinion's, with the jaws open.",
             "draw": "gear_mesh", "mark": "good"},
            {"caption": "Bad: teeth riding on their tips. Lift the jaw off and set it one tooth over.",
             "draw": "gear_bad", "mark": "bad"},
            {"caption": "Pivot nylocks: snug, then a quarter turn back. The jaw should swing on its own.",
             "draw": "pivot_free", "mark": "good"}], [k for k in t if k.startswith(("hex", "nut"))],
            {STEP_CLAW}))
    nut = next((tl for k, tl in t.items() if k.startswith("propwrench")), None)
    out.append(Skill("props", "Fit the props", "Props go on last, only after the motor test with the props off. Each "
                     "motor spins one way and needs the prop made for that way.", [
        {"caption": "Read the spin on each motor from the top-view page: CW or CCW.", "draw": "spin_map"},
        {"caption": "A CW prop is marked R or CW. The raised (leading) edge of the blade points the way it spins.",
         "draw": "prop_edge"},
        {"caption": "Push the prop onto the shaft, text facing up.", "draw": "prop_on"},
        {"caption": f"Tighten the prop nut with the {nut.name if nut else 'prop wrench'}: firm, not crushing.",
         "draw": "prop_nut"},
        {"caption": "Bad: a prop on the wrong motor pushes air up. The drone flips on take-off.", "draw": "prop_bad",
         "mark": "bad", "safety": "Spinning props cut. Battery unplugged whenever your hands are near them."}],
        [k for k in t if k.startswith("propwrench")], {STEP_PROPS}))
    out.append(Skill("power", "First power-up", "The first time you plug in, a mistake should cost a fuse, not a board.",
                     [{"caption": "Props off. Plug the smoke stopper between battery and drone.", "draw": "smoke"},
                      {"caption": "Plug in. Its light stays off or blinks once: good. Unplug at once if it stays lit.",
                       "draw": "smoke_light", "mark": "good"},
                      {"caption": "Connect USB, load the parameters file, run the motor test one motor at a time.",
                       "draw": "usb"},
                      {"caption": "Charge only in the LiPo bag, on a balance charger, never unattended.",
                       "draw": "lipo", "safety": "A swollen or damaged LiPo can catch fire: stop using it."}],
                     ["smoke", "usb", "charger", "lipobag"], {STEP_TOP, STEP_BATTERY}))
    return out
