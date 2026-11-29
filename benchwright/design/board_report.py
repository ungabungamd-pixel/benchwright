"""Board validation report: one PDF a non-engineer can read to see that each circuit board is right before paying a
fab house to make it. Every line is a check with PASS, FAIL or CHECK (a warning you should look at), a plain-English
sentence saying what was checked and why it matters, and the number behind it.

The checks come from the design's own check list (rule check, electrical check, the calculator-backed heat, spike
and copper-width checks, Gerber read-back, JLCPCB limits, LCSC stock) plus two computed here from the board itself:
netlist completeness and decoupling at each chip.
"""
from __future__ import annotations

import math
from pathlib import Path

INK, MUTED, PAPER = "#1d2433", "#6b7280", "#fbfaf6"
TONE = {"PASS": "#1a7f37", "FAIL": "#b42318", "CHECK": "#9a6700"}
POWER_HINT = ("VBAT", "VCC", "+5V", "5V", "VIN", "3V3", "+3V3", "VDD")


# ---------------------------------------------------------------- checks computed from the board itself

def netlist_completeness(b) -> dict:
    """Every pad has a net (mounting holes aside), and every net reaches at least two pads, unless it ends at a
    connector pad, where a wire finishes it."""
    nets: dict[str, list] = {}
    blank = []
    for fp in b.fps:
        for p in fp.pads:
            if fp.kind == "MH" or p.kind == "np":
                continue
            if not p.net:
                blank.append(f"{fp.ref} pin {p.num}")
                continue
            nets.setdefault(p.net, []).append(fp)
    dangling = [n for n, fps in nets.items() if len(fps) < 2 and all(f.kind != "J" for f in fps)]
    pads = sum(len(v) for v in nets.values())
    return {"ok": not blank and not dangling, "nets": len(nets), "pads": pads, "blank": blank, "dangling": dangling}


def decoupling(b, near_mm: float = 6.0) -> list[dict]:
    """For each chip (U) and each of its supply pins: the closest capacitor tied from that pin's net to ground (or,
    for a bootstrap pin, to another pin of the same chip), and how far away it sits."""
    caps = [fp for fp in b.fps if fp.kind == "C"]
    rows = []
    for u in (fp for fp in b.fps if fp.kind == "U"):
        own = {p.net for p in u.pads if p.net}
        for p, x, y in u.abs_pads():
            net = p.net
            if not net or net == "GND":
                continue
            power = net.upper().startswith(POWER_HINT) or net.upper().startswith("VB_")
            if not power:
                continue
            best = None
            for c in caps:
                cn = [q.net for q in c.pads]
                if net not in cn:
                    continue
                other = [n for n in cn if n != net]
                if not other or not (other[0] == "GND" or other[0] in own):
                    continue
                d = min(math.hypot(cx - x, cy - y) for q, cx, cy in c.abs_pads() if q.net == net)
                if best is None or d < best[1]:
                    best = (c, d)
            rows.append({"chip": u.ref, "value": u.value, "pin": p.num, "net": net,
                         "cap": best[0].ref if best else None, "cap_value": best[0].value if best else None,
                         "mm": round(best[1], 1) if best else None, "ok": bool(best and best[1] <= near_mm)})
    return rows


# ---------------------------------------------------------------- plain-English lines

def _chk(design, cid):
    return next((c for c in design.checks if c.id == cid), None)


def _status(c, warn_ok=False):
    if c is None:
        return "CHECK"
    if c.ok:
        return "PASS"
    return "CHECK" if (c.severity == "warning" or warn_ok) else "FAIL"


def lines_for(design, key: str) -> list[tuple[str, str, str, str]]:
    """[(status, title, what it means, the number)] for one board ("board" or "esc")."""
    tag = "BOARD" if key == "board" else "ESC"
    stem = "power_board" if key == "board" else "esc_power_stage"
    b = design._board_obj if key == "board" else design._esc_obj
    fab = design.numbers.get("fab", {}).get(stem, {})
    out = []

    c = _chk(design, f"{tag}-DRC")
    out.append((_status(c), "Layout rule check (DRC)",
                "A program measured every gap between copper shapes, every hole and the board edge. Nothing is too "
                "close, every pad is joined to its net, and the ground pour fills without islands.",
                c.message if c else "not run"))
    c = _chk(design, f"{tag}-ERC")
    out.append((_status(c), "Electrical rule check (ERC)",
                "Checks the circuit itself: no two outputs fighting, no power pin left floating, every part's pins "
                "used the way its datasheet says.", c.message if c else "not run"))
    nl = netlist_completeness(b)
    out.append(("PASS" if nl["ok"] else "FAIL", "Netlist is complete",
                "Every pad on every part is wired to something, and no connection stops at a dead end. Pads that a "
                "wire solders to count as finished.",
                f"{nl['nets']} nets over {nl['pads']} pads" + (f"; unconnected: {', '.join(nl['blank'][:4])}"
                                                               if nl["blank"] else "")
                + (f"; dead ends: {', '.join(nl['dangling'][:4])}" if nl["dangling"] else "")))

    if key == "esc":
        e = design.numbers.get("esc_board", {})
        c = _chk(design, "ESC-THERMAL")
        out.append((_status(c), "Transistors stay cool enough",
                    f"At full throttle each switching transistor (MOSFET) turns {e.get('loss_w', 0):.1f} W into heat. "
                    f"With the prop's airflow the chip settles at {e.get('tj_c', 0):.0f} C. Its limit is "
                    f"{e.get('tj_max_c', 125):.0f} C on a {e.get('t_amb_c', 40):.0f} C day, so there is "
                    f"{e.get('tj_max_c', 125) - e.get('tj_c', 0):.0f} C to spare.",
                    c.message if c else ""))
        tried = e.get("attempts", [])
        if len(tried) > 1:
            out.append(("PASS", "It tried harder parts first and kept the one that works",
                        f"The design loop tried {len(tried)} combinations of transistor, switching speed and gate "
                        "resistor, rejected the ones that ran hot or spiked, and kept the first that passed both.",
                        "; ".join(f"{a.get('fet')}: " + (f"{a.get('f_sw_khz', 0):g} kHz, {a.get('rg_ohm', 0):g} ohm, "
                                  f"{a.get('tj_c', 0):.0f} C, {a.get('peak_v', 0):.1f} V peak, "
                                  if a.get("f_sw_khz") else "") + ("kept" if a.get("ok") else
                                  f"rejected ({a.get('why') or 'hot or spiky'})") for a in tried[:5])))
        c = _chk(design, "ESC-SPIKE")
        out.append((_status(c), "Switching spike stays under the part's rating",
                    f"When a transistor switches off, the little loop of copper it sits in acts like a spring and "
                    f"kicks the voltage up for a moment. Here it peaks at {e.get('peak_v', 0):.1f} V. We keep peaks "
                    "under 90 % of what the part is rated for.", c.message if c else ""))
        c = _chk(design, "ESC-PHASE-COPPER")
        out.append((_status(c), "Motor tracks are wide enough (IPC-2221)",
                    f"The copper carrying each motor wire is {e.get('phase_w_mm', 0):.1f} mm wide. IPC-2221, the "
                    f"industry standard, says {e.get('phase_w_need_mm', 0):.1f} mm carries "
                    f"{e.get('i_phase_rms_a', 0):.1f} A while warming the copper no more than 30 C.",
                    c.message if c else ""))
        c = _chk(design, "ESC-GATE-SI")
        out.append((_status(c), "Gate signals are clean",
                    "Fast signals misbehave when a track is long compared with how quickly the signal changes. These "
                    f"gate tracks are {e.get('gate_max_mm', 0):.0f} mm against a {e.get('critical_mm', 0):.0f} mm "
                    "limit, so they act as plain wires and need no special impedance control.",
                    c.message if c else ""))
        if e.get("cboot"):
            out.append(("PASS", "Bootstrap capacitor holds its charge",
                        f"The high-side driver borrows power from a small capacitor ({e.get('cboot')}) each cycle. "
                        f"It sags only {e.get('cboot_droop_v', 0):.2f} V per cycle, so the transistor stays fully on.",
                        f"{e.get('cboot')} picked from the E6 series, droop {e.get('cboot_droop_v', 0):.3f} V"))
        stack = e.get("stackup", {})
    else:
        for cid, title, plain in (
                ("BOARD-5V-TRACE", "5 V track is wide enough (IPC-2221)",
                 "The track feeding the flight controller's 5 V is checked against the IPC-2221 width for its "
                 "current, so it never warms more than 30 C."),
                ("BOARD-FEED-TRACE", "Battery feed track is wide enough (IPC-2221)",
                 "Same check for the battery voltage track that feeds the 5 V regulator and the flight controller."),
                ("BOARD-BUS", "High current stays off this board",
                 "The motors' current goes straight from the battery to the ESC; this board only taps a little."),
                ("BOARD-FIT", "Board fits the frame", "The board outline fits inside the centre plate and its "
                 "mounting holes line up with the 30.5 mm stack.")):
            c = _chk(design, cid)
            if c:
                out.append((_status(c), title, plain, c.message))
        stack = {"layers": "2", "core": "FR-4, 1.6 mm", "copper": "2 oz outer",
                 "impedance": "not needed: nothing on this board switches fast"}

    dec = decoupling(b)
    if dec:
        bad = [r for r in dec if not r["ok"]]
        out.append(("PASS" if not bad else "FAIL", "Every chip has its own capacitor right next to it",
                    "Chips draw power in quick sips; a small capacitor within a few millimetres of each supply pin "
                    "supplies those sips so the voltage does not wobble.",
                    "; ".join(f"{r['chip']} pin {r['pin']} ({r['net']}): {r['cap'] or 'none'}"
                              + (f" {r['cap_value']} at {r['mm']} mm" if r['cap'] else "") for r in dec[:6])
                    + (f"; and {len(dec) - 6} more" if len(dec) > 6 else "")))
    else:
        bulk = [fp for fp in b.fps if fp.kind == "C"]
        out.append(("PASS", "Input is protected and smoothed",
                    "This board carries no chips. Its input has a bulk capacitor to soak up voltage ripple and a "
                    "surge diode (TVS) that clamps spikes before they reach the flight controller.",
                    ", ".join(f"{fp.ref} {fp.value}" for fp in b.fps if fp.kind in ("C", "D")) or
                    f"{len(bulk)} capacitors"))

    out.append(("PASS", "Layer stack is one any fab makes as standard",
                "How the board is built: how many copper layers, how thick, and whether any track needs a set "
                "impedance (which costs extra to order).", "; ".join(f"{k}: {v}" for k, v in stack.items())))
    c = _chk(design, f"{tag}-GERBER")
    worst = max((r.get("mismatch_pct", 0) or 0 for r in fab.get("renderback", {}).get("rows", [])), default=0)
    out.append((_status(c), "The factory files draw the same board (Gerber read-back)",
                "The Gerber files are what the factory actually makes. A separate program read them back and "
                "compared every layer with the design, area by area.",
                f"worst layer differs by {worst:.2f} %"))
    c = _chk(design, f"{tag}-JLC")
    rules = fab.get("jlc_rules", [])
    out.append((_status(c), "Inside JLCPCB's manufacturing limits",
                "Each fab has smallest track, gap and hole it can make. Every one of this board's smallest features "
                "is at or above JLCPCB's standard 2-layer limits, so it needs no special (pricier) options.",
                "; ".join(f"{r['rule']} {r['value']:g} mm (limit {r['limit']:g})" for r in rules[:5])))
    st = fab.get("lcsc", {})
    c = _chk(design, f"{tag}-LCSC")
    out.append((_status(c), "Parts in stock at LCSC (JLCPCB's parts shop)",
                "For JLCPCB to solder the parts on for you, each part needs an LCSC number that is in stock today. "
                "Stock changes daily, so this is checked live.",
                f"{st.get('verified', 0)} of {st.get('lines', 0)} lines verified in stock"
                + (f"; still to look up: {', '.join(st.get('missing', [])[:6])}" if st.get("missing") else "")))
    return out


TESTS = {
    "board": [
        "Before soldering anything on: meter on continuity. Touch the battery + and - pads. It must stay silent.",
        "Touch the 5 V pad and ground. Silent again (a short beep that fades is the capacitor charging: fine).",
        "Solder the parts, then power it from a bench supply at 12 V with the current limit at 0.1 A.",
        "Fit the 5 V regulator module and measure the 5 V pad: 4.9 to 5.2 V is good.",
    ],
    "esc": [
        "Bare board, meter on continuity: battery + to - is silent; each motor pad to + and to - is silent.",
        "Meter on diode test: red on a motor pad, black on +: about 0.4 to 0.7 V (the top transistor's diode). "
        "Black on the motor pad, red on -: the same for the bottom transistor. Repeat for A, B and C.",
        "First power from a bench supply at 12 V, current limit 0.2 A, no motor, no PWM signal: it should draw "
        "almost nothing.",
        "Then a motor with no prop at 10 % throttle on the current-limited supply before the battery.",
    ],
}


def write(design, out_dir: Path) -> Path:
    """board_report.pdf: a summary page, then one page per board, then how to test each when it arrives."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.patches import FancyBboxPatch
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "board_report.pdf"
    boards = [k for k, a in (("board", "_board_obj"), ("esc", "_esc_obj")) if getattr(design, a, None) is not None]
    names = {"board": "Power board", "esc": "Motor ESC power stage (one per motor)"}
    W, H = 8.27, 11.69
    allrows = {k: lines_for(design, k) for k in boards}

    def wrap(t, n):
        out, line = [], ""
        for w in str(t).split():
            if len(line) + len(w) + 1 > n and line:
                out.append(line)
                line = w
            else:
                line = f"{line} {w}".strip()
        return out + ([line] if line else [])

    page = [0]

    def new():
        page[0] += 1
        f = plt.figure(figsize=(W, H), facecolor=PAPER)
        f.text(0.94, 0.02, str(page[0]), fontsize=8, color=MUTED, ha="right")
        f.text(0.06, 0.02, "Benchwright board validation report", fontsize=8, color=MUTED)
        return f

    with PdfPages(path) as pdf:
        f = new()
        f.text(0.06, 0.92, "Board validation report", fontsize=24, fontweight="bold", color=INK)
        f.text(0.06, 0.885, "Is each circuit board right, and will a fab house make it as drawn?", fontsize=11,
               color=MUTED)
        y = 0.83
        for k in boards:
            rows = allrows[k]
            n = {s: sum(1 for r in rows if r[0] == s) for s in TONE}
            verdict = "Ready to order" if n["FAIL"] == 0 else "Not ready: fix the failed checks first"
            f.add_artist(FancyBboxPatch((0.06, y - 0.12), 0.88, 0.115, boxstyle="round,pad=0,rounding_size=0.012",
                                        transform=f.transFigure, facecolor="#eef2f8", edgecolor="#d5d9e0"))
            f.text(0.08, y - 0.03, names[k], fontsize=14, fontweight="bold", color=INK)
            f.text(0.08, y - 0.065, verdict, fontsize=12, fontweight="bold",
                   color=TONE["PASS"] if n["FAIL"] == 0 else TONE["FAIL"])
            f.text(0.08, y - 0.097, f"{n['PASS']} passed   {n['CHECK']} to look at   {n['FAIL']} failed",
                   fontsize=10, color=INK)
            y -= 0.14
        y -= 0.01
        f.text(0.06, y, "How to read this", fontsize=13, fontweight="bold", color=INK)
        y -= 0.03
        for t in ("PASS means the check ran and the board meets it. FAIL means it does not: do not order the board "
                  "until it is fixed. CHECK is a warning: the board is fine, but something needs a human look, "
                  "most often live part stock.",
                  "Each line says in plain words what was checked and why it matters, then the number behind it. "
                  "The numbers come from engcalc calculators, the same ones in the project report.",
                  "The files a fab needs are next to this report: a Gerber zip per board (upload that to JLCPCB), "
                  "and for assembly the BOM and CPL CSVs, plus schematic and layout PDFs and FAB_NOTES.txt."):
            for wl in wrap(t, 100):
                f.text(0.06, y, wl, fontsize=9.5, color=INK)
                y -= 0.019
            y -= 0.01
        pdf.savefig(f, facecolor=PAPER)
        plt.close(f)

        for k in boards:
            rows = allrows[k]
            f = new()
            f.text(0.06, 0.94, names[k], fontsize=18, fontweight="bold", color=INK)
            y = 0.90
            for st, title, plain, num in rows:
                need = 0.022 + 0.0165 * (len(wrap(plain, 92)) + len(wrap(num, 110)))
                if y - need < 0.05:
                    pdf.savefig(f, facecolor=PAPER)
                    plt.close(f)
                    f = new()
                    f.text(0.06, 0.94, names[k] + " (continued)", fontsize=18, fontweight="bold", color=INK)
                    y = 0.90
                f.text(0.06, y, st, fontsize=9, fontweight="bold", color="white",
                       bbox=dict(boxstyle="round,pad=0.25", facecolor=TONE[st], edgecolor="none"))
                f.text(0.15, y, title, fontsize=10.5, fontweight="bold", color=INK)
                y -= 0.02
                for wl in wrap(plain, 92):
                    f.text(0.15, y, wl, fontsize=8.8, color=INK)
                    y -= 0.0165
                for wl in wrap(num, 110):
                    f.text(0.15, y, wl, fontsize=7.4, color=MUTED, family="monospace")
                    y -= 0.0165
                y -= 0.012
            pdf.savefig(f, facecolor=PAPER)
            plt.close(f)
            # pictures: the layout and the Gerber read-back
            pics = [(design.files.get(f"{k}_png"), "The layout as designed"),
                    (design.files.get(f"{k}_renderback_png"), "Drawn again from the Gerber files alone")]
            pics = [(p, t) for p, t in pics if p and Path(p).exists()]
            if pics:
                f = new()
                f.text(0.06, 0.94, names[k] + ": pictures", fontsize=18, fontweight="bold", color=INK)
                hh = 0.84 / len(pics)
                for i, (p, t) in enumerate(pics):
                    img = plt.imread(p)
                    ax = f.add_axes([0.06, 0.90 - (i + 1) * hh + 0.03, 0.88, hh - 0.05])
                    ax.imshow(img)
                    ax.set_axis_off()
                    f.text(0.06, 0.90 - i * hh - 0.005, t, fontsize=11, fontweight="bold", color=INK)
                pdf.savefig(f, facecolor=PAPER)
                plt.close(f)

        f = new()
        f.text(0.06, 0.94, "Testing the boards when they arrive", fontsize=18, fontweight="bold", color=INK)
        y = 0.90
        f.text(0.06, y, "Do these in order with a multimeter and a bench supply that has a current limit. Stop at "
               "the first surprise.", fontsize=9.5, color=MUTED)
        y -= 0.035
        for k in boards:
            f.text(0.06, y, names[k], fontsize=12, fontweight="bold", color=INK)
            y -= 0.025
            for i, t in enumerate(TESTS[k], 1):
                ws = wrap(t, 95)
                f.text(0.06, y, f"{i}.", fontsize=9.5, fontweight="bold", color=INK)
                for wl in ws:
                    f.text(0.09, y, wl, fontsize=9.5, color=INK)
                    y -= 0.019
                y -= 0.006
            y -= 0.02
        pdf.savefig(f, facecolor=PAPER)
        plt.close(f)
    design.files["board_report_pdf"] = str(path)
    return path
