"""The build book: step-by-step assembly instructions in the style of a construction-toy manual (our own look:
numbered steps, the parts for each step in a callout with quantities, the new parts in colour over the build so
far, an exploded lift for each step, the wires drawn on their real routes with gauge and cut length).

Writes build_book.pdf (A4 landscape), one PNG per page and an index.html that shows the PNGs in order.
"""
from __future__ import annotations

import html
import math
from pathlib import Path

import numpy as np

from . import render as R
from .state import Design

INK = "#1d2330"
ACCENT = "#ff6b2c"
PAPER = "#fbfaf6"
CALLOUT = "#eef2f8"

# Rotating build-book colours: every new part in a step gets its own, and no colour repeats until all are used.
# No greys or blacks: a beginner must be able to point at "the teal one".
BOOK_PALETTE = ["#ff6b2c", "#1fa2ff", "#2ec27e", "#c061cb", "#f5c211", "#e01b5a", "#00b3a4", "#7a5cff", "#ff9f1c",
                "#3d8bfd", "#8bc34a", "#ff4f9a", "#16c0d9", "#b8860b", "#a05cff", "#e64a19", "#00a86b", "#5c6bc0",
                "#d81b60", "#43a047", "#fb8c00", "#039be5", "#8e24aa", "#c0ca33"]


class BookColors:
    """key -> colour, handed out in build order, so each step's new parts get colours no earlier step used. Wires keep
    their real insulation colour (fixed): red and black on the battery lead is how a builder gets polarity right."""

    def __init__(self, fixed: dict | None = None):
        self.map: dict[str, str] = {}
        self.fixed = fixed or {}

    def __call__(self, key: str, avoid: set | None = None) -> str:
        if key in self.fixed:
            return self.fixed[key]
        if key not in self.map:
            k = len(self.map)
            for j in range(len(BOOK_PALETTE)):      # never repeat a colour already used in the same step
                c = BOOK_PALETTE[(k + j) % len(BOOK_PALETTE)]
                if not avoid or c not in avoid:
                    break
            self.map[key] = c
        return self.map[key]


STEP_TITLES = {
    R.STEP_FRAME: "Bottom plate", R.STEP_ARMS: "Arms", R.STEP_BOARD: "Power board", R.STEP_ESC: "ESC and battery lead",
    R.STEP_FC: "Flight controller", R.STEP_MOTORS: "Motors", R.STEP_PHASE: "Motor wires",
    R.STEP_PERIPH: "Receiver and accessories", R.STEP_TOP: "Top plate and canopy",
    R.STEP_CLAW: "Claw: jaws and servo", R.STEP_CLAW_WIRE: "Claw wiring, camera and rangefinder", R.STEP_BATTERY: "Battery",
    R.STEP_PROPS: "Props (last, after the bench test)"}


def _step_parts(design: Design, step: int) -> list[tuple[int, str, str]]:
    """(qty, name, colour key) for the callout of one step: the step's parts plus its screws. The key matches
    render.item_key for parts that are drawn, so the callout chip and the drawing share a colour."""
    n = design.spec.rotors
    P, N = design.parts, design.numbers
    out: list[tuple[int, str, str]] = []
    ch = design.chassis
    tube = N.get("arm_kind") == "tube"
    if step == R.STEP_FRAME:
        out.append((1, "bottom plate (printed)", "bottom_plate"))
        if "payload_cradle" in ch:
            out.append((1, "payload cradle (printed)", "payload_cradle"))
    elif step == R.STEP_ARMS:
        if tube:
            out.append((n, f"carbon tube {N['arm_tube']} cut to {N['arm_tube_len_mm']:.0f} mm", "arm_tube"))
            out.append((n, "arm clamp (printed)", "arm_clamp"))
            out.append((n, "motor mount (printed)", "motor_mount"))
        else:
            out.append((n, "arm (printed)", "arm"))
        if "leg" in ch:
            out.append((n, "landing leg (printed TPU)", "leg"))
    elif step == R.STEP_BOARD:
        bd = design.board
        if bd.get("kind") == "bought":
            out.append((1, design.numbers["power"]["five_v"]["name"], "bec"))
            if any(b.ref == "tvs" for b in design.bom):
                out.append((1, f"TVS diode {design.numbers['power']['bus']['tvs_part']} across the ESC battery pads",
                            "tvs"))
        else:
            out.append((1, f"power board {bd['size_mm'][0]:g} x {bd['size_mm'][1]:g} mm ({bd['five_v_source']} 5 V)",
                        "pcb"))
    elif step == R.STEP_ESC:
        q = n if P["esc"].get("single") else 1
        out.append((q, P["esc"]["name"], "esc"))
    elif step == R.STEP_FC:
        out.append((1, P["fc"]["name"], "fc"))
    elif step == R.STEP_MOTORS:
        out.append((n, P["motor"]["name"], "motor"))
    elif step == R.STEP_PHASE:
        pass
    elif step == R.STEP_PERIPH:
        for b in design.bom:
            if b.ref in ("rx", "gps", "camera"):
                out.append((int(b.qty), b.name, b.ref))
    elif step == R.STEP_TOP:
        out.append((1, "top plate (printed)", "top_plate"))
        if "canopy" in ch:
            out.append((1, "canopy (printed)", "canopy"))
    elif step == R.STEP_CLAW:
        out.append((1, "claw bracket (printed)", "claw_frame"))
        out.append((2, "jaw (printed, one geared)", "jaw"))
        out.append((2, "grip pad (printed TPU)", "grip_pad"))
        nm = {b.ref: b.name for b in design.bom}
        if "servo" in nm:
            out.append((1, nm["servo"], "servo"))
    elif step == R.STEP_CLAW_WIRE:
        nm = {b.ref: b.name for b in design.bom}
        for ref in ("servo_ubec", "down_camera", "rangefinder"):
            if ref in nm:
                out.append((1, nm[ref], ref))
    elif step == R.STEP_BATTERY:
        out.append((1, P["battery"]["name"], "battery"))
        if design.spec.payload_g and not design.spec.gripper:
            out.append((1, f"your payload ({design.spec.payload_desc}, {design.spec.payload_g:g} g)",
                        "payload"))
    elif step == R.STEP_PROPS:
        out.append((n, P["prop"]["name"], "prop"))
    if step == R.STEP_BOARD:
        for b in design.bom:
            if b.kind == "board":
                out.append((int(b.qty), f"{b.name} (on the board)", b.ref))
    from . import fasteners as FS
    agg: dict = {}
    for f in FS.plan(design):
        if f["step"] == step:
            agg.setdefault((f["id"], f["label"]), 0)
            agg[(f["id"], f["label"])] += 1
    for (hid, label), q in agg.items():
        out.append((q, label, f"hw:{hid}"))
    grouped: dict = {}
    for w in design.harness.get("wires", []):
        if _wire_step(w) == step:
            name = "motor phase leads (3 wires)" if w["group"] == "phase" else (
                "ESC power leads (+ and -)" if w["group"] == "esc_power" else w["name"])
            key = (name, w["awg"], round(w["length_mm"] / 5) * 5)
            grouped.setdefault(key, [0, "wire:" + w["group"]])[0] += 1
    merged: dict = {}
    for (name, awg, ln), (q, col) in grouped.items():
        m = merged.setdefault((name, awg), [0, col, []])
        m[0] += q
        m[2].append(ln)
    for (name, awg), (q, col, lns) in merged.items():
        cut = f"{min(lns):.0f} mm" if min(lns) == max(lns) else f"{min(lns):.0f} to {max(lns):.0f} mm (cut list)"
        out.append((q, f"{name}: {awg} AWG, {cut}", col))
    return out


def _wire_step(w: dict) -> int:
    return {"phase": R.STEP_PHASE, "battery": R.STEP_ESC, "esc_power": R.STEP_ESC, "feed": R.STEP_ESC,
            "fc": R.STEP_FC, "claw": R.STEP_CLAW_WIRE, "claw_power": R.STEP_CLAW_WIRE}.get(w["group"], R.STEP_PERIPH)


def _step_text(design: Design, step: int) -> list[str]:
    P, N, spec = design.parts, design.numbers, design.spec
    t: list[str] = []
    if step == R.STEP_FRAME:
        t.append("Print every part flat on its largest face, 3 walls, 40 % infill (canopy 15 %).")
        t.append("Screw the four 25 mm posts onto the bottom plate's corner holes with M3 x 8 screws from below.")
        if spec.gripper:
            t.append("Press the four M3 heat-set inserts into the bottom plate's claw holes with a soldering iron at "
                     "about 220 C: let each sink flush under its own weight, then hold a flat tool on it while it "
                     "cools.")
        elif spec.payload_g:
            t.append("Bolt the payload cradle under the bottom plate.")
    elif step == R.STEP_ARMS:
        if N.get("arm_kind") == "tube":
            t.append(f"Cut {spec.rotors} tubes to {N['arm_tube_len_mm']:.0f} mm. Push each into a clamp and a motor "
                     "mount, then bolt the clamps to the bottom plate.")
        else:
            t.append("Bolt each arm's root to the bottom plate with two screws and nylock nuts.")
        t.append("Arm 1 is front right; numbering goes round as drawn on the top view.")
    elif step == R.STEP_BOARD:
        t.append("Push the four stack bolts up through the bottom plate's centre holes from below and drop a 3 mm "
                 "spacer on each. Lower the power board over the bolts, arrow forward.")
        if design.board.get("five_v_source") == "bec":
            t.append("Solder the BEC module to its IN and OUT pads, 5 V output to OUT+.")
    elif step == R.STEP_ESC:
        if not P["esc"].get("single"):
            t.append("Slide a 3 mm spacer onto each bolt, then lower the ESC over them, arrow forward.")
        ws = [w for w in design.harness.get("wires", []) if _wire_step(w) == step and w.get("step")]
        t += [w["step"] for w in ws if w["group"] != "esc_power"]
        if any(w["group"] == "esc_power" for w in ws):
            t.append("Mount each ESC on its arm and solder its power leads to the board's matching ESCn+ and ESCn- "
                     "pads (lengths in the cut list).")
        t.append("Check there is no short between + and - with a meter before anything else is connected.")
    elif step == R.STEP_FC:
        t.append("Push a grommet onto each bolt, set the flight controller on them (arrow forward, USB port where "
                 "you can reach it) and run a nylock nut down each bolt until it just touches: do not squash the "
                 "grommets, they are what keeps vibration out of the gyro.")
        t += [w["step"] for w in design.harness.get("wires", []) if _wire_step(w) == step and w.get("step")]
    elif step == R.STEP_MOTORS:
        t.append("Screw each motor down with screws that stop 1 mm short of the windings.")
        t.append("Spin: " + ", ".join(f"motor {m['i']} {m['spin']}" for m in design.layout["motors"]) + ".")
    elif step == R.STEP_PHASE:
        w = next((w for w in design.harness.get("wires", []) if w["group"] == "phase"), None)
        if w:
            t.append(f"Cut each motor's three leads to {w['length_mm']:.0f} mm ({w['awg']} AWG). {w['step']}")
            t.append("Where a lead joins a motor wire, slide heat-shrink on first, solder, then shrink it over the "
                     "joint. Zip-tie the leads to the arm at the two marked points and cut the tails flush.")
    elif step == R.STEP_PERIPH:
        t += [w["step"] for w in design.harness.get("wires", []) if _wire_step(w) == step and w.get("step")]
        t.append("Zip-tie the receiver's antenna tube at the back so it cannot reach a prop.")
    elif step == R.STEP_TOP:
        t.append("Set the top plate on the posts and screw it down with four M3 x 8 screws; the canopy clips over "
                 "the electronics.")
        fw = design.files.get("firmware")
        if fw:
            t.append(f"Load {Path(fw).name} with the props off, then run the motor test to check order and spin.")
    elif step == R.STEP_CLAW:
        g = N.get("gripper", {})
        t.append(f"Centre the servo, press the {g.get('pinion_teeth', '')}-tooth pinion on and screw the servo into "
                 "the bracket's saddle (two M2 x 8).")
        t.append("Hang the jaws on the M3 x 16 pivots, geared jaw meshed with the pinion, jaws open. Nylock snug, "
                 "then a quarter turn back. Push a TPU pad onto each tip.")
        t.append("Screw the bracket up into the four inserts with M3 x 6 screws.")
        t.append("Test: close the jaws by hand on an empty bottle. They must meet it before the servo stops.")
    elif step == R.STEP_CLAW_WIRE:
        t.append("Zip-tie the UBEC to the bracket's back edge. Stick the camera on the front looking straight down "
                 "and the rangefinder on the back, window clear.")
        t.append("Solder, using the wiring table: " + " ".join(w["step"] for w in design.harness.get("wires", [])
                                                              if _wire_step(w) == step and w.get("step")))
    elif step == R.STEP_BATTERY:
        t.append("Strap the battery on the top plate with its weight centred over the middle of the frame.")
        cg = N.get("cg_mm")
        if cg:
            t.append(f"Balance point: {math.hypot(cg[0], cg[1]):.1f} mm from centre as designed; slide the battery "
                     "until the frame hangs level from its centre.")
    elif step == R.STEP_PROPS:
        t.append("Props go on last, after the bench test. Match each prop to its motor's spin (CW or CCW).")
        t.append(f"Flight time as designed: about {N.get('flight_min', 0):.0f} min at hover.")
    from .sourcing import relabel
    if step == R.STEP_FRAME and N.get("sourcing", {}).get("mechanical", {}).get("choice") == "service":
        t[0] = ("Order the printed parts from a print service with print_service_quote.csv and the STL files "
                "(3 walls, the infill listed per part).")
    return [relabel(design, x) for x in t]


def _callout(fig, rect, parts: list[tuple[int, str, str]]):
    from matplotlib.patches import FancyBboxPatch
    ax = fig.add_axes(rect)
    ax.set_axis_off()
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.add_patch(FancyBboxPatch((0.01, 0.01), 0.98, 0.98, boxstyle="round,pad=0.0,rounding_size=0.06",
                                facecolor=CALLOUT, edgecolor=INK, linewidth=1.6))
    rows = parts[:11]
    dy = 0.9 / max(len(rows), 1)
    for i, (q, name, col) in enumerate(rows):
        y = 0.92 - (i + 0.5) * dy
        ax.add_patch(FancyBboxPatch((0.05, y - dy * 0.3), 0.09, dy * 0.6, boxstyle="round,pad=0,rounding_size=0.02",
                                    facecolor=col, edgecolor=INK, linewidth=0.8))
        ax.text(0.16, y, f"{q}x", fontsize=11, fontweight="bold", color=INK, va="center")
        ax.text(0.27, y, name if len(name) < 50 else name[:48] + "...", fontsize=8, color=INK, va="center")
    if len(parts) > 11:
        ax.text(0.5, -0.06, f"+ {len(parts) - 11} more on the parts list", fontsize=8, ha="center", color=INK)
    return ax


def _badge(fig, num: int, title: str):
    from matplotlib.patches import FancyBboxPatch
    ax = fig.add_axes([0.02, 0.86, 0.36, 0.12])
    ax.set_axis_off()
    ax.set_xlim(0, 3)
    ax.set_ylim(0, 1)
    ax.add_patch(FancyBboxPatch((0.02, 0.05), 0.9, 0.9, boxstyle="round,pad=0,rounding_size=0.18",
                                facecolor=ACCENT, edgecolor=INK, linewidth=2))
    ax.text(0.47, 0.5, str(num), fontsize=34, fontweight="bold", color="white", ha="center", va="center")
    ax.text(1.05, 0.5, title, fontsize=17, fontweight="bold", color=INK, va="center")


def _footer(fig, design: Design, page: int):
    fig.text(0.98, 0.015, f"{page}", fontsize=10, color=INK, ha="right")
    fig.text(0.02, 0.015, f"Benchwright build book - {design.numbers.get('concept', {}).get('airframe', 'drone')}"
             f" - {design.variant}", fontsize=8, color="#6b7280")


GOOD, BAD, WARN = "#2ec27e", "#e01b24", "#f5c211"


def _skill_ctx(design: Design, ws: dict) -> dict:
    from .workshop import awg_n
    gauges = sorted({w["awg"] for w in design.harness.get("wires", [])}, key=awg_n)
    power = {w["awg"] for w in design.harness.get("wires", []) if w["group"] in ("battery", "phase")}
    hexes = sorted({float(k[3:]) for k in ws["tools"] if k.startswith("hex")})
    pw = next((float(k[10:]) for k in ws["tools"] if k.startswith("propwrench")), None)
    return {"gauges": [str(g) for g in gauges], "strip": {str(a): v for a, v in sorted(ws["strip_mm"].items(),
                                                                                          key=lambda kv: awg_n(kv[0]))},
            "shrink": {str(a): v for a, v in sorted(ws["shrink"].items(), key=lambda kv: awg_n(kv[0])) if a in power},
            "motors": design.layout.get("motors", []), "hex": hexes, "prop_wrench": pw,
            "pinion_teeth": design.numbers.get("gripper", {}).get("pinion_teeth")}


def _tools_page(fig, ws: dict):
    fig.text(0.03, 0.93, "Tools and supplies", fontsize=22, fontweight="bold", color=INK)
    fig.text(0.03, 0.885, "\n".join(_wrap(
        "Worked out from this build: every screw in the parts list has its driver, every wire gauge its stripper notch "
        "and heat-shrink size, the heaviest joint sets the iron. Checked in the design checks (TOOLS)."
        + ("  No crimping needed: every connection is soldered or a pre-made plug." if not ws["crimp"] else ""), 150)),
             fontsize=8.5, color="#6b7280", va="top")
    groups = [("tool", "Hand tools"), ("equipment", "Equipment"), ("consumable", "Supplies"), ("safety", "Safety")]
    x0s = [0.03, 0.28, 0.53, 0.78]
    for (kind, label), x in zip(groups, x0s):
        ts = [t for t in ws["tools"].values() if t.kind == kind]
        fig.text(x, 0.80, label.upper(), fontsize=11, fontweight="bold",
                 color={"safety": BAD, "tool": ACCENT}.get(kind, INK))
        y = 0.755
        for t in ts:
            if y < 0.08:
                break
            fig.text(x, y, t.name, fontsize=9.2, fontweight="bold", color=INK)
            y -= 0.026
            for wl in _wrap(t.spec, 40)[:3]:
                fig.text(x, y, wl, fontsize=7.6, color="#4b5563")
                y -= 0.022
            y -= 0.016


def _skill_page(fig, sk, ctx: dict, tools: dict):
    from matplotlib.patches import Circle, FancyBboxPatch, RegularPolygon
    from . import skillart as A
    fig.text(0.03, 0.935, "HOW TO", fontsize=11, fontweight="bold", color="white",
             bbox=dict(boxstyle="round,pad=0.35", fc=ACCENT, ec=INK, lw=1.2))
    fig.text(0.115, 0.932, sk.title, fontsize=21, fontweight="bold", color=INK, va="center")
    y = 0.885
    for wl in _wrap(sk.intro, 130)[:2]:
        fig.text(0.03, y, wl, fontsize=9.5, color=INK)
        y -= 0.027
    need = [tools[k].name for k in sk.tools if k in tools]
    if need:
        fig.text(0.03, y - 0.005, "You need: " + ", ".join(need), fontsize=8.5, color="#4b5563", style="italic")
    n = len(sk.frames)
    cols = 3 if n <= 6 else 4
    rows = math.ceil(n / cols)
    gw, gh = 0.94 / cols, 0.76 / rows
    for i, fr in enumerate(sk.frames):
        c, r = i % cols, i // cols
        x, yb = 0.03 + c * gw, 0.03 + (rows - 1 - r) * gh
        mark = fr.get("mark")
        cell = fig.add_axes([x + 0.004, yb + 0.006, gw - 0.008, gh - 0.012])
        cell.set_axis_off()
        cell.set_xlim(0, 1)
        cell.set_ylim(0, 1)
        cell.add_patch(FancyBboxPatch((0.005, 0.005), 0.99, 0.99, boxstyle="round,pad=0,rounding_size=0.04",
                                      fc="white", ec={"good": GOOD, "bad": BAD}.get(mark, "#d5d9e0"),
                                      lw=2.4 if mark else 1.0))
        cell.add_patch(Circle((0.07, 0.92), 0.05, fc=INK, ec="none"))
        cell.text(0.07, 0.92, str(i + 1), color="white", fontsize=11, fontweight="bold", ha="center", va="center")
        if mark:
            cell.add_patch(Circle((0.92, 0.92), 0.055, fc=GOOD if mark == "good" else BAD, ec="none"))
            cell.text(0.92, 0.918, "\u2713" if mark == "good" else "\u2717", color="white", fontsize=13,
                      fontweight="bold", ha="center", va="center")
        safety = fr.get("safety")
        cap_lines = _wrap(fr["caption"], int(52 * gw / 0.31))[:4]
        safe_lines = _wrap(safety, int(62 * gw / 0.31))[:2] if safety else []
        cap_h = 0.06 + 0.055 * len(cap_lines) + (0.06 + 0.045 * len(safe_lines) if safety else 0)
        pic = fig.add_axes([x + 0.02, yb + gh * cap_h + 0.004, gw - 0.04, gh * (0.86 - cap_h)])
        if not A.frame(pic, fr["draw"], ctx):
            pic.set_axis_off()
        cy = cap_h - 0.05 - (0.0 if not safety else 0.0)
        for wl in cap_lines:
            cell.text(0.05, cy, wl, fontsize=8.2, color=INK, va="center")
            cy -= 0.055
        if safety:
            bh = 0.035 + 0.045 * len(safe_lines)
            cell.add_patch(FancyBboxPatch((0.03, 0.025), 0.94, bh, boxstyle="round,pad=0,rounding_size=0.02",
                                          fc="#fff4c2", ec=WARN, lw=1))
            cy0 = 0.025 + bh / 2
            cell.add_patch(RegularPolygon((0.07, cy0), 3, radius=0.035, fc=WARN, ec=INK, lw=0.8))
            cell.text(0.07, cy0 - 0.006, "!", fontsize=8, fontweight="bold", ha="center", va="center", color=INK)
            for j, sl in enumerate(safe_lines):
                cell.text(0.11, 0.025 + bh - 0.035 - j * 0.045, sl, fontsize=7.2, color=INK, va="center")


def write_manual(design: Design, out_dir: Path) -> dict:
    import matplotlib
    import matplotlib.lines
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    out_dir.mkdir(parents=True, exist_ok=True)
    items = R.scene(design)
    steps = sorted({it.step for it in items})
    colors = BookColors({R.item_key(it): it.color for it in items if it.group == "wire"})
    for s_ in steps:                                    # assign in build order so each step's parts are new colours
        keys = [key for _q, _n, key in _step_parts(design, s_)]
        keys += [R.item_key(it) for it in items if it.step == s_ and it.group != "wire"]
        used = {colors.map[k] for k in keys if k in colors.map}
        for key in keys:
            used.add(colors(key, used))

    def book_color(it):
        return colors.map.get(R.item_key(it)) if it.group != "wire" else None
    pdf_path = out_dir / "build_book.pdf"
    pngs: list[Path] = []
    W, H = 11.69, 8.27
    page = 0

    def finish(fig):
        nonlocal page
        page += 1
        _footer(fig, design, page)
        png = out_dir / f"page_{page:02d}.png"
        fig.savefig(png, dpi=110, facecolor=PAPER)
        pdf.savefig(fig, facecolor=PAPER)
        plt.close(fig)
        pngs.append(png)

    N = design.numbers
    from . import workshop as WS
    ws = WS.derive(design)
    sks = WS.skills(design, ws)
    ctx = _skill_ctx(design, ws)
    first_use = {}
    for sk in sks:
        used = sorted(x for x in sk.steps if x in steps)
        if used:
            first_use.setdefault(used[0], []).append(sk)
    skill_page: dict[str, int] = {}
    with PdfPages(pdf_path) as pdf:
        # cover
        fig = plt.figure(figsize=(W, H), facecolor=PAPER)
        ax = fig.add_axes([0.02, 0.05, 0.6, 0.9], projection="3d", facecolor=PAPER)
        R.draw(items, ax=ax, elev=24, azim=-52, zoom=1.15)
        fig.text(0.66, 0.84, "BUILD BOOK", fontsize=30, fontweight="bold", color=ACCENT)
        fig.text(0.66, 0.78, N.get("concept", {}).get("airframe", "drone").capitalize(), fontsize=20,
                 fontweight="bold", color=INK)
        req = design.spec.request
        fig.text(0.66, 0.70, "\n".join(_wrap(f'"{req}"', 38)), fontsize=11, color=INK, va="top", style="italic")
        facts = [("all-up weight", f"{design.mass_g():.0f} g"), ("hover flight", f"{N.get('flight_min', 0):.0f} min"),
                 ("thrust / weight", f"{N.get('tw', 0):.1f}"), ("parts cost", f"${design.cost():.0f}"),
                 ("steps", str(len(steps)))]
        for i, (k, v) in enumerate(facts):
            fig.text(0.66, 0.50 - i * 0.065, v, fontsize=20, fontweight="bold", color=INK)
            fig.text(0.82, 0.50 - i * 0.065 + 0.005, k, fontsize=11, color="#6b7280")
        fig.text(0.66, 0.13, "\n".join(_wrap("Designed by Benchwright on Lemonade, with each calculated value from an engcalc "
                 "calculator (see calculations.md). Confirm each part against its own datasheet before you buy or build.", 60)),
                 fontsize=8, color="#6b7280")
        finish(fig)
        # carts: the first thing after the cover, so you can order and move on
        carts = N.get("carts")
        if carts and carts.get("shops"):
            fig = plt.figure(figsize=(W, H), facecolor=PAPER)
            fig.text(0.03, 0.93, "Buy it", fontsize=22, fontweight="bold", color=INK)
            fig.text(0.03, 0.895, "\n".join(_wrap(
                f"{carts['orders']} order{'s' if carts['orders'] != 1 else ''}, about ${carts['total']:.0f}. Each part "
                "goes to the shop that sells it for least, counting shipping and how many orders you place. Open a "
                "link, check the cart, pay. Benchwright never signs in or buys for you."
                + ("" if carts.get("online") else " These were planned without the web: no shop was searched and no "
                   "link tested. Run benchwright carts fetch where the web is reachable."), 120)), fontsize=9.5,
                color=INK, va="top")
            y = 0.80
            for sh in carts["shops"]:
                if y < 0.1:
                    break
                fig.text(0.03, y, sh["shop"], fontsize=14, fontweight="bold", color=INK)
                fig.text(0.97, y, f"${sh['total']:.2f}", fontsize=14, fontweight="bold", color=ACCENT, ha="right")
                y -= 0.025
                if sh.get("url"):
                    fig.text(0.05, y, "Open the cart", fontsize=10, color="#1f5fbf", url=sh["url"],
                             fontweight="bold")
                    fig.text(0.2, y, sh["url"][:96] + ("..." if len(sh["url"]) > 96 else ""), fontsize=6.5,
                             color="#1f5fbf", family="monospace", url=sh["url"])
                    y -= 0.02
                if sh.get("file"):
                    fig.text(0.05, y, f"Upload {sh['file']}: {sh.get('how', '')}"[:120], fontsize=8.5, color=INK)
                    y -= 0.02
                names = ", ".join(f"{it['buy_qty']:g}x {it['name'].split(',')[0]}" for it in sh["items"])
                for wl in _wrap(names, 130)[:3]:
                    fig.text(0.05, y, wl, fontsize=7.5, color="#6b7280")
                    y -= 0.016
                if sh.get("checked"):
                    fig.text(0.05, y, sh["checked"][:140], fontsize=7.5,
                             color="#1a7f37" if sh.get("ok") else "#9a6700")
                    y -= 0.016
                y -= 0.02
            finish(fig)
        # parts inventory
        fig = plt.figure(figsize=(W, H), facecolor=PAPER)
        fig.text(0.03, 0.93, "What you need", fontsize=22, fontweight="bold", color=INK)
        lines = sorted(design.bom, key=lambda b: ("buy", "board", "fab", "print", "wire", "hardware").index(b.kind)
                       if b.kind in ("buy", "board", "fab", "print", "wire", "hardware") else 9)
        col_x = [0.03, 0.36, 0.69]
        per_col = math.ceil(len(lines) / 3)
        for i, b in enumerate(lines):
            c, r = divmod(i, per_col)
            y = 0.86 - r * (0.8 / max(per_col, 1))
            q = f"{b.qty:g}" + (" m" if b.kind == "wire" else "x")
            fig.text(col_x[c], y, q, fontsize=11, fontweight="bold", color=ACCENT)
            fig.text(col_x[c] + 0.045, y, b.name if len(b.name) < 44 else b.name[:42] + "...", fontsize=8,
                     color=INK)
            fig.text(col_x[c] + 0.045, y - 0.022, f"${b.total:.2f}  {b.kind}", fontsize=7, color="#6b7280")
        fig.text(0.03, 0.05, f"Total about ${design.cost():.0f} at typical prices; printed parts priced by filament "
                 "used. The full list with sources is in design.json.", fontsize=9, color=INK)
        finish(fig)
        fig = plt.figure(figsize=(W, H), facecolor=PAPER)
        _tools_page(fig, ws)
        finish(fig)
        # cut list
        ws_ = ws
        ws = design.harness.get("wires", [])
        if ws:
            fig = plt.figure(figsize=(W, H), facecolor=PAPER)
            fig.text(0.03, 0.93, "Wire cut list", fontsize=22, fontweight="bold", color=INK)
            fig.text(0.03, 0.885, "\n".join(_wrap(
                "Power wires are sized for under 1 % voltage drop at full throttle and NEC 90 C ampacity above 1.25 x "
                "the hover current; bends no tighter than 4 x the wire's diameter. Lengths include 15 mm for "
                "stripping and a service loop.", 150)), fontsize=8.5, color="#6b7280", va="top")
            ax = fig.add_axes([0.03, 0.06, 0.94, 0.78])
            ax.set_axis_off()
            rows = [[w["name"], f"{w['awg']} AWG", str(w["conductors"]), f"{w['length_mm']:.0f} mm",
                     f"{w['bend_radius_mm']:g} mm", (f"{w['drop_percent']:.2f} %" if w.get("drop_percent") is not None
                                                     else "")] for w in ws[:26]]
            tb = ax.table(cellText=rows, colLabels=["wire", "gauge", "wires", "cut each to", "min bend", "drop"],
                          loc="upper left", cellLoc="left", colLoc="left",
                          colWidths=[0.5, 0.1, 0.07, 0.12, 0.1, 0.1])
            tb.auto_set_font_size(False)
            tb.set_fontsize(8.5)
            tb.scale(1, 1.3)
            for (r, c), cell in tb.get_celld().items():
                cell.set_edgecolor("#d5d9e0")
                cell.set_facecolor(CALLOUT if r == 0 else PAPER)
                if r == 0:
                    cell.set_text_props(fontweight="bold", color=INK)
            finish(fig)
        ws = ws_
        # wiring: diagram and the pin-to-pin table, from one connection list
        from . import wiring as WR
        conns = WR.connections(design)
        fig = plt.figure(figsize=(W, H), facecolor=PAPER)
        fig.text(0.03, 0.93, "Wiring diagram", fontsize=22, fontweight="bold", color=INK)
        WR.draw_diagram(fig, design, conns)
        finish(fig)
        per = 26
        for k0 in range(0, len(conns), per):
            fig = plt.figure(figsize=(W, H), facecolor=PAPER)
            fig.text(0.03, 0.93, "Every connection, pad to pad" + (" (continued)" if k0 else ""), fontsize=22,
                     fontweight="bold", color=INK)
            fig.text(0.03, 0.885, "One row per wire. Gauge and cut length come from the cut list; data lines cross "
                     "(TX to RX). Tick each row as you solder it.", fontsize=9, color="#6b7280")
            ax = fig.add_axes([0.03, 0.06, 0.94, 0.8])
            ax.set_axis_off()
            chunk = conns[k0:k0 + per]
            cells = [["[ ]", r["from"], r["to"], r["net"], f"{r['awg']} AWG" if r["awg"] else "", r["colour_name"],
                      f"{r['length_mm']} mm" if r["length_mm"] else "", r["note"]] for r in chunk]
            tb = ax.table(cellText=cells, colLabels=["", "from", "to", "signal", "gauge", "colour", "cut", "note"],
                          loc="upper left", cellLoc="left", colLoc="left",
                          colWidths=[0.03, 0.2, 0.17, 0.14, 0.07, 0.11, 0.06, 0.22])
            tb.auto_set_font_size(False)
            tb.set_fontsize(7.6)
            tb.scale(1, 1.28)
            for (r_, c_), cell in tb.get_celld().items():
                cell.set_edgecolor("#d5d9e0")
                cell.set_facecolor(CALLOUT if r_ == 0 else PAPER)
                if r_ == 0:
                    cell.set_text_props(fontweight="bold", color=INK)
                elif c_ == 5:
                    cell.set_text_props(color=chunk[r_ - 1]["colour"] if chunk[r_ - 1]["colour"] not in
                                        (WR.WHT, WR.YEL) else INK, fontweight="bold")
            finish(fig)
        # steps, each technique page just before the first step that needs it
        for k, s in enumerate(steps, 1):
            for sk in first_use.get(s, []):
                fig = plt.figure(figsize=(W, H), facecolor=PAPER)
                _skill_page(fig, sk, ctx, ws["tools"])
                finish(fig)
                skill_page[sk.id] = page
            if s == R.STEP_BATTERY:
                fig = plt.figure(figsize=(W, H), facecolor=PAPER)
                _meter_page(fig, WR.meter_checks(design), skill_page.get("meter"))
                finish(fig)
            fig = plt.figure(figsize=(W, H), facecolor=PAPER)
            title = STEP_TITLES.get(s, f"Step {s}")
            if s == R.STEP_BOARD and (design.board or {}).get("kind") == "bought":
                title = "5 V BEC"
            _badge(fig, k, title)
            before = {x for x in steps if x < s}
            has3d = any(it.step == s and it.tris is not None for it in items)
            foc = _focus(items, s, 22.0 if has3d else 0.0)
            # lift scales with the view, so the placement view reads as "these go here" at any drone size
            lift = min(max(0.32 * foc[1], 22.0), 110.0) if (has3d and foc) else 0.0
            under = s in (R.STEP_CLAW, R.STEP_CLAW_WIRE)                  # the claw hangs below: parts drop in from underneath
            if under:
                lift = -lift
            foc = _focus(items, s, lift) if foc else None
            zooms = _zoom_groups(design, s)
            y0, hh = (0.36, 0.47) if zooms else (0.07, 0.76)
            for j, (x0, lab) in enumerate(((0.315, "Place"), (0.655, "Done"))):
                ax = fig.add_axes([x0, y0, 0.335, hh], projection="3d", facecolor=PAPER)
                place = j == 0 and lift
                R.draw(items, ax=ax, highlight={s}, ghost=before, explode={s: lift} if place else None, elev=-22 if under else 30,
                       azim=-58, zoom=1.2, wire_scale=1.8, recolor=book_color, focus=foc)
                if place:
                    _arrows(ax, items, s, lift)
                fig.text(x0 + 0.01, 0.84, f"{j + 1}", fontsize=15, fontweight="bold", color="white",
                         bbox=dict(boxstyle="circle,pad=0.25", facecolor=INK, edgecolor="none"))
                fig.text(x0 + 0.045, 0.842, lab if (j or lift) else "Place (wires go on their routes)", fontsize=12,
                         fontweight="bold", color=INK)
            if zooms:
                fig.add_artist(matplotlib.lines.Line2D([0.315, 0.985], [0.345, 0.345], color="#d5d9e0", linewidth=1))
                fig.text(0.32, 0.315, "Close up: every screw, nut and spacer in this step", fontsize=9.5,
                         fontweight="bold", color=INK)
                wz = 0.67 / len(zooms)
                for zi, g in enumerate(zooms):
                    _zoom_inset(fig, [0.315 + zi * wz, 0.03, wz, 0.27], items, s, before, book_color, g, colors)
            fig.add_artist(matplotlib.lines.Line2D([0.652, 0.652], [y0 + 0.03, 0.83], color="#d5d9e0", linewidth=1))
            parts = _step_parts(design, s)
            top_y = 0.84
            if parts:
                parts = [(q, name, colors(key)) for q, name, key in parts]
                hgt = min(0.50, 0.05 + 0.042 * min(len(parts), 11))
                _callout(fig, [0.02, top_y - hgt, 0.285, hgt], parts)
                top_y -= hgt + (0.065 if len(parts) > 11 else 0.03)     # room for the "+ n more" line
            text = _step_text(design, s)
            how = [sk for sk in sks if s in sk.steps and sk.id in skill_page]
            if how:
                text = text + ["How to: " + "; ".join(f"{sk.title.lower()} (page {skill_page[sk.id]})"
                                                     for sk in how) + "."]
            y = top_y
            for line in text:
                for wl in _wrap(line, 52):
                    if y < 0.06:
                        break
                    fig.text(0.025, y, wl, fontsize=8.8, color=INK)
                    y -= 0.027
                y -= 0.01
            finish(fig)
        # final check page
        fig = plt.figure(figsize=(W, H), facecolor=PAPER)
        ax = fig.add_axes([0.42, 0.05, 0.56, 0.9], projection="3d", facecolor=PAPER)
        R.draw(items, ax=ax, elev=88, azim=-90, zoom=1.1)
        fig.text(0.03, 0.92, "Before the first flight", fontsize=22, fontweight="bold", color=INK)
        checklist = ["Props off. Plug in through a smoke stopper or a current-limited supply.",
                     "Motor test: each motor spins in the order and direction shown here.",
                     "Receiver, failsafe and arming switch work with the props still off.",
                     "Battery strapped, nothing loose near a prop disc.",
                     "First hover low and over grass; land and feel the motors for heat."]
        for i, c in enumerate(checklist):
            fig.text(0.03, 0.82 - i * 0.07, f"[ ]  {c}", fontsize=10, color=INK)
        bad = [c for c in design.checks if not c.ok]
        fig.text(0.03, 0.40, "Design checks: " + (f"{len(design.checks) - len(bad)} of {len(design.checks)} passed"),
                 fontsize=12, fontweight="bold", color=INK)
        for i, c in enumerate(bad[:6]):
            for j, wl in enumerate(_wrap(f"{c.id}: {c.message}", 60)[:2]):
                fig.text(0.03, 0.35 - i * 0.06 - j * 0.025, wl, fontsize=8, color="#b42318" if c.severity == "error"
                         else "#8a5a00")
        for m in design.layout["motors"]:
            ax.text(m["x"], m["y"], 90, f"{m['i']} {m['spin']}", fontsize=10, fontweight="bold", color=ACCENT,
                    ha="center")
        finish(fig)
    miss = coverage(design)
    design.check("BOOK-COVERAGE", not miss, f"every part, wire and fastener appears in a step ({len(design.bom)} BOM "
                 f"lines, {len(design.harness.get('wires', []))} wires, every screw, nut, spacer, tie and sleeve "
                 "drawn)" if not miss else "missing from the book: " + "; ".join(miss[:5]), "manual")
    idx = out_dir / "index.html"
    idx.write_text("<!doctype html><meta charset=utf-8><title>Build book</title><style>body{background:#e9e7e1;"
                   "margin:0;font-family:sans-serif}img{display:block;width:min(1100px,100%);margin:16px auto;"
                   "box-shadow:0 2px 12px #0003}</style>"
                   + "".join(f'<img src="{html.escape(p.name)}" alt="page {i}">' for i, p in enumerate(pngs, 1)),
                   encoding="utf-8")
    files = {"pdf": str(pdf_path), "html": str(idx), "pages": [str(p) for p in pngs]}
    design.files.update({"manual_pdf": str(pdf_path), "manual_html": str(idx)})
    return files


def _meter_page(fig, checks: list[dict], meter_page: int | None):
    from matplotlib.patches import FancyBboxPatch
    fig.text(0.03, 0.93, "Check the wiring with a meter", fontsize=22, fontweight="bold", color=INK)
    fig.text(0.03, 0.885, "Battery stays unplugged. Set the meter to continuity (the sound-wave symbol) and touch "
             "the probes to the two points in each row." + (f" How to use the meter: page {meter_page}."
                                                           if meter_page else ""), fontsize=10, color=INK)
    look = {"beep": ("BEEP", GOOD), "silent": ("NO BEEP", BAD), "look": ("LOOK", WARN)}
    dy = 0.78 / max(len(checks), 1)
    for i, c in enumerate(checks):
        y = 0.83 - (i + 0.5) * dy
        t, col = look[c["expect"]]
        ax = fig.add_axes([0.03, y - dy * 0.38, 0.1, dy * 0.76])
        ax.set_axis_off()
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.add_patch(FancyBboxPatch((0.02, 0.05), 0.96, 0.9, boxstyle="round,pad=0,rounding_size=0.25",
                                    facecolor=col, edgecolor=INK, linewidth=1))
        ax.text(0.5, 0.5, t, ha="center", va="center", fontsize=9, fontweight="bold",
                color="white" if c["expect"] != "look" else INK)
        fig.text(0.15, y + 0.008, f"{i + 1}.  {c['probe']}", fontsize=11, fontweight="bold", color=INK, va="center")
        fig.text(0.15, y - 0.022, c["why"], fontsize=8.5, color="#4b5563", va="center")
    fig.text(0.03, 0.03, "Every row must match before the first power-up. Then power up through a smoke stopper "
             "(see the power-up page).", fontsize=9.5, fontweight="bold", color=INK)


def coverage(design: Design) -> list[str]:
    """What the book never shows: BOM lines, wires and fasteners that appear in no step's callout or drawing."""
    from . import fasteners as FS
    items = R.scene(design)
    steps = sorted({it.step for it in items})
    keys, qty = set(), {}
    for s_ in steps:
        for q, _n, key in _step_parts(design, s_):
            keys.add(key)
            qty[key] = qty.get(key, 0) + q
    keys |= {R.item_key(it) for it in items}
    missing = []
    wires = design.harness.get("wires", [])
    for b in design.bom:
        if b.kind == "hardware":
            if qty.get(f"hw:{b.ref}", 0) != b.qty:
                missing.append(f"{b.name}: {qty.get(f'hw:{b.ref}', 0)} shown in steps, {b.qty:g} on the BOM")
        elif b.kind == "wire":
            awg = b.ref.split("_")[1]
            if not any(w["awg"] == awg and _wire_step(w) in steps for w in wires):
                missing.append(f"{b.name}: no step uses it")
        elif b.ref == "payload" and design.spec.gripper:
            pass                                 # the litter the claw picks up: carried, never assembled
        elif b.ref not in keys:
            missing.append(f"{b.name}: in no step")
    for w in wires:
        if _wire_step(w) not in steps:
            missing.append(f"wire {w['name']}: in no step")
    drawn = {it.tags.get("part") for it in items if it.group == "hw"}
    for f in FS.plan(design):
        if "hw:" + f["id"] not in drawn:
            missing.append(f"{f['label']}: not drawn")
    return sorted(set(missing))


def _focus(items, step, lift):
    """Centre and half-size of the 3D view: the step's new parts (lifted and in place) with some of the build
    around them, so screws and spacers are big enough to see."""
    pts = []
    for it in items:
        if it.step != step:
            continue
        if it.tris is not None:
            p = it.tris.reshape(-1, 3)
            off = np.array(it.tags["lift"]) * (abs(lift) / 22.0) if lift and "lift" in it.tags else np.array([0, 0, lift])
            pts += [p, p + off]
        elif it.line:
            pts.append(np.array(it.line))
    if not pts:
        return None
    a = np.concatenate(pts)
    mid = (a.max(0) + a.min(0)) / 2
    r = max((a.max(0) - a.min(0)).max() / 2 * 1.08, 55.0)
    return (mid, r)


ZOOM_KINDS = ("screw", "nut", "standoff", "spacer", "grommet", "tie", "shrink", "cap", "xt60")


def _zoom_groups(design: Design, step: int, link_mm: float = 22.0, most: int = 3) -> list[dict]:
    """The step's small parts, clustered by where they sit (single linkage within link_mm), then grouped by what
    the cluster holds: one close-up per kind of joint, with how many times it repeats ("x4")."""
    from . import fasteners as FS
    fs = [f for f in FS.plan(design) if f["step"] == step and f["kind"] in ZOOM_KINDS]
    if not fs:
        return []
    P = np.array([f["pos"] for f in fs], float)
    lab = list(range(len(fs)))

    def root(i):
        while lab[i] != i:
            lab[i] = lab[lab[i]]
            i = lab[i]
        return i
    for i in range(len(fs)):
        for j in range(i + 1, len(fs)):
            if np.hypot(*(P[i, :2] - P[j, :2])) <= link_mm and abs(P[i, 2] - P[j, 2]) <= 45:
                lab[root(i)] = root(j)
    clusters: dict[int, list[int]] = {}
    for i in range(len(fs)):
        clusters.setdefault(root(i), []).append(i)
    sigs: dict[tuple, dict] = {}
    for idx in sorted(clusters.values(), key=min):
        cnt: dict[str, int] = {}
        for i in idx:
            cnt[fs[i]["id"]] = cnt.get(fs[i]["id"], 0) + 1
        sig = tuple(sorted(cnt.items()))
        g = sigs.setdefault(sig, {"members": [fs[i] for i in idx], "repeat": 0,
                                  "rows": [(q, next(f["label"] for f in fs if f["id"] == k), "hw:" + k)
                                           for k, q in cnt.items()]})
        g["repeat"] += 1
    out = list(sigs.values())
    out.sort(key=lambda g: -sum(q for q, _l, _k in g["rows"]) * g["repeat"])
    return out[:most]


def _zoom_inset(fig, rect, items, step, before, book_color, g, colors):
    """A round close-up of one joint, exploded a little along each part's own axis, with "x4" and its parts."""
    from matplotlib.patches import Circle
    mem = g["members"]
    P = np.array([m["pos"] for m in mem], float)
    ext = max(float((P.max(0) - P.min(0)).max()), max(max(m["size"]) for m in mem))
    mid = (P.max(0) + P.min(0)) / 2
    r = max(14.0, ext * 0.85)
    down = sum(1 for m in mem if m["axis"][2] < 0) > len(mem) / 2
    x0, y0, w, h = rect
    side = min(w * 11.69, h * 8.27 * 0.78) / 11.69          # square bubble, in figure-width units
    ax = fig.add_axes([x0 + 0.005, y0 + h - side * 11.69 / 8.27 - 0.005, side, side * 11.69 / 8.27],
                      projection="3d", facecolor=PAPER)
    dz = min(max(0.45 * r, 6.0), 16.0)
    R.draw(items, ax=ax, highlight={step}, ghost=before, explode={step: dz}, elev=-28 if down else 32, azim=-58,
           zoom=1.25, wire_scale=1.4, recolor=book_color, focus=(mid + np.array([0, 0, 0.3 * dz]), r),
           explode_only=lambda it: it.group == "hw", xray=lambda it: None if it.group == "hw" else 0.16)
    circ = Circle((0.5, 0.5), 0.47, transform=ax.transAxes)
    for c in list(ax.collections):
        c.set_clip_path(circ)
    ring = fig.add_axes(ax.get_position().bounds)
    ring.set_axis_off()
    ring.patch.set_alpha(0)
    ring.add_patch(Circle((0.5, 0.5), 0.47, transform=ring.transAxes, fill=False, edgecolor=INK, linewidth=2))
    tx = x0 + side + 0.012
    fig.text(tx, y0 + h - 0.045, f"x{g['repeat']}", fontsize=20, fontweight="bold", color=ACCENT)
    y = y0 + h - 0.085
    room = max(12, int((x0 + w - tx - 0.02) * 11.69 * 72 / (7.4 * 0.52)))   # characters that fit beside it
    for q, label, key in g["rows"]:
        fig.text(tx, y, "\u25A0", fontsize=11, color=colors(key), va="center")
        for li, wl in enumerate(_wrap(f"{q}x {label}", room)):
            fig.text(tx + 0.014, y, wl, fontsize=7.4, color=INK, va="center")
            y -= 0.022
        y -= 0.008
    if down:
        fig.text(tx, y - 0.005, "(seen from below)", fontsize=7, color="#6b7280", va="center")


def _arrows(ax, items, step, lift):
    """One arrow per new piece, from where it floats to where it goes."""
    seen = set()
    for it in items:
        if it.step != step or it.tris is None:
            continue
        p = it.tris.reshape(-1, 3)
        c = (p.max(0) + p.min(0)) / 2
        v = np.array(it.tags["lift"]) * (abs(lift) / 22.0) if "lift" in it.tags else np.array([0, 0, lift])
        key = (it.tags.get("part"), tuple(np.round(c / 4)))
        if key in seen:
            continue
        seen.add(key)
        small = it.group == "hw"
        start = c + v * (0.8 if small else 1.0) + (v / max(np.linalg.norm(v), 1e-6)) * (2 if small else 14)
        ax.quiver(*start, *(-v * (0.55 if small else 0.6)), color=ACCENT, linewidth=1.0 if small else 2.6,
                  arrow_length_ratio=0.35)


def _arrow(ax, items, step):
    """A downward arrow over the lifted parts: they drop into place."""
    pts = [it.tris.reshape(-1, 3) for it in items if it.step == step and it.tris is not None]
    pts += [np.array(it.line) for it in items if it.step == step and it.line]
    if not pts:
        return
    a = np.concatenate(pts)
    c = a.mean(0)
    top = a[:, 2].max() + 22 + 18
    ax.quiver(c[0], c[1], top + 18, 0, 0, -16, color=ACCENT, linewidth=3, arrow_length_ratio=0.45)


def _wrap(text: str, width: int) -> list[str]:
    out, line = [], ""
    for w in text.split():
        if len(line) + len(w) + 1 > width and line:
            out.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    if line:
        out.append(line)
    return out
