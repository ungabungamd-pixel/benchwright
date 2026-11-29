"""The wiring as a builder sees it: every conductor from pad to pad, with gauge, colour and cut length, drawn as a
diagram, listed as a table, and checked with a meter before the battery ever goes on. Built from the harness plan and
the control architecture, so the book, the diagram and the BOM agree."""
from __future__ import annotations

from .state import Design

RED, BLACK, ORANGE, YEL, GRN, BLU, WHT, GRY = "#d7263d", "#1d1d1d", "#ff8a1f", "#f0c419", "#2ec27e", "#1f6feb", \
    "#e8e8e8", "#8a8f98"
LEAD = "module's own lead"


def _w(design, group):
    return [w for w in design.harness.get("wires", []) if w["group"] == group]


def connections(design: Design) -> list[dict]:
    """[{from, to, net, awg, colour, colour_name, length_mm, group, step, note}] one row per conductor."""
    P, A = design.parts, design.numbers.get("arch", {})
    single = bool(P["esc"].get("single"))
    rows: list[dict] = []

    def row(fr, to, net, awg, col, cname, ln, group, note=""):
        rows.append({"from": fr, "to": to, "net": net, "awg": awg, "colour": col, "colour_name": cname,
                     "length_mm": round(ln) if ln else None, "group": group, "note": note})

    esc = "ESC" if not single else "power board"
    for w in _w(design, "battery"):
        row("XT60 plug +", f"{esc} BAT+ pad", "VBAT", w["awg"], RED, "red", w["length_mm"], "battery",
            "red to the pad marked +")
        row("XT60 plug -", f"{esc} BAT- pad", "GND", w["awg"], BLACK, "black", w["length_mm"], "battery")
    row("capacitor + leg", f"{esc} BAT+ pad", "VBAT", "", GRY, "its own leg", 10, "battery",
        "the long leg; legs under 10 mm, sleeved")
    row("capacitor - leg (striped side)", f"{esc} BAT- pad", "GND", "", GRY, "its own leg", 10, "battery",
        "the stripe marks minus")
    for w in _w(design, "feed"):
        row("ESC BAT+ pad", "power board VIN+", "VBAT", w["awg"], RED, "red", w["length_mm"], "feed")
        row("ESC BAT- pad", "power board VIN-", "GND", w["awg"], BLACK, "black", w["length_mm"], "feed")
    for k, w in enumerate(_w(design, "esc_power"), 1):
        row(f"power board ESC{k}+", f"ESC {k} +", "VBAT", w["awg"], RED, "red", w["length_mm"], "esc_power")
        row(f"power board ESC{k}-", f"ESC {k} -", "GND", w["awg"], BLACK, "black", w["length_mm"], "esc_power")
    if not single:
        row("ESC signal socket", "FC ESC socket", "M1-M4, current, telemetry, VBAT, GND", "", GRY,
            "cable in the ESC box", None, "esc_signal", "8-pin plug, one way round only")
    for w in _w(design, "fc"):
        row("power board FC:VBAT", "FC VBAT pad", "VBAT (battery sense)", w["awg"], RED, "red", w["length_mm"], "fc")
        row("power board FC:GND", "FC GND pad", "GND", w["awg"], BLACK, "black", w["length_mm"], "fc")
        row("power board FC:5V", "FC 5V pad", "5V", w["awg"], ORANGE, "red, tagged 5V", w["length_mm"], "fc",
            "tag it: 5 V and VBAT both use red")
    for w in _w(design, "phase"):
        i = w["name"].split()[1]
        for ph in "ABC":
            row(f"ESC motor {i} pad {ph}", f"motor {i} wire {'ABC'.index(ph) + 1}", f"phase {ph}", w["awg"], YEL,
                "any colour", w["length_mm"], "phase", "any order; swap two if it spins the wrong way" if ph == "A"
                else "")
    uart = {l["to"]: l.get("uart", "UART") for l in A.get("links", []) if l.get("uart")}
    for w in _w(design, "rx"):
        u = uart.get("rx", "UART1")
        row("power board 5V AUX:5V", "receiver 5V", "5V", w["awg"], RED, LEAD, w["length_mm"], "rx")
        row("power board 5V AUX:GND", "receiver GND", "GND", w["awg"], BLACK, LEAD, w["length_mm"], "rx")
        row(f"FC {u} TX", "receiver RX", "data", w["awg"], YEL, LEAD, w["length_mm"], "rx", "TX goes to RX: crossed")
        row(f"FC {u} RX", "receiver TX", "data", w["awg"], GRN, LEAD, w["length_mm"], "rx", "RX goes to TX: crossed")
    for w in _w(design, "gps"):
        u = uart.get("gps", "UART2")
        row("power board 5V AUX:5V", "GPS 5V", "5V", w["awg"], RED, LEAD, w["length_mm"], "gps",
            "shares the 5V AUX pad with the receiver")
        row("power board 5V AUX:GND", "GPS GND", "GND", w["awg"], BLACK, LEAD, w["length_mm"], "gps")
        row(f"FC {u} TX", "GPS RX", "data", w["awg"], YEL, LEAD, w["length_mm"], "gps", "crossed")
        row(f"FC {u} RX", "GPS TX", "data", w["awg"], GRN, LEAD, w["length_mm"], "gps", "crossed")
        row("FC SDA", "GPS SDA", "compass I2C", w["awg"], BLU, LEAD, w["length_mm"], "gps", "straight through")
        row("FC SCL", "GPS SCL", "compass I2C", w["awg"], WHT, LEAD, w["length_mm"], "gps", "straight through")
    for w in _w(design, "claw_power"):
        if "input" in w["name"]:
            row(f"{esc} BAT+ pad", "servo UBEC IN+", "VBAT", w["awg"], RED, "red", w["length_mm"], "claw_power",
                "on the same pad as the battery lead")
            row(f"{esc} BAT- pad", "servo UBEC IN-", "GND", w["awg"], BLACK, "black", w["length_mm"], "claw_power")
        else:
            row("servo UBEC OUT+", "power board SERVO IN:5V", "+5V_SERVO", w["awg"], RED, "red, tagged SERVO",
                w["length_mm"], "claw_power", "the servo's own 5 V; never join it to the 5V AUX pads")
            row("servo UBEC OUT-", "power board SERVO IN:GND", "GND", w["awg"], BLACK, "black", w["length_mm"],
                "claw_power")
    for w in _w(design, "claw"):
        n_ = w["name"]
        if n_.startswith("claw servo signal"):
            row("FC SERVO9 output", "power board SERVO IN:S", "SERVO_PWM", w["awg"], WHT, "white", w["length_mm"],
                "claw", "the gripper output in the firmware settings")
        elif n_.startswith("claw servo lead"):
            row("power board SERVO:S", "servo signal (orange/white)", "SERVO_PWM", w["awg"], ORANGE, LEAD,
                w["length_mm"], "claw")
            row("power board SERVO:5V", "servo + (red)", "+5V_SERVO", w["awg"], RED, LEAD, w["length_mm"], "claw")
            row("power board SERVO:GND", "servo - (brown/black)", "GND", w["awg"], BLACK, LEAD, w["length_mm"], "claw")
        elif n_.startswith("downward camera"):
            row("power board 5V AUX:5V", "down camera 5V", "5V", w["awg"], RED, LEAD, w["length_mm"], "claw")
            row("power board 5V AUX:GND", "down camera GND", "GND", w["awg"], BLACK, LEAD, w["length_mm"], "claw")
            row("FC CAM2 in", "down camera video", "video", w["awg"], YEL, LEAD, w["length_mm"], "claw")
        elif n_.startswith("rangefinder"):
            row("power board 5V AUX:5V", "rangefinder VIN", "5V", w["awg"], RED, LEAD, w["length_mm"], "claw")
            row("power board 5V AUX:GND", "rangefinder GND", "GND", w["awg"], BLACK, LEAD, w["length_mm"], "claw")
            row("FC SDA", "rangefinder SDA", "I2C", w["awg"], BLU, LEAD, w["length_mm"], "claw",
                "shares the bus with the compass")
            row("FC SCL", "rangefinder SCL", "I2C", w["awg"], WHT, LEAD, w["length_mm"], "claw")
    for w in _w(design, "camera"):
        row("power board / FC", "camera", "power and video", w["awg"], ORANGE, LEAD, w["length_mm"], "camera",
            w.get("step", ""))
    from .sourcing import relabel_rows
    return relabel_rows(design, rows)


def meter_checks(design: Design) -> list[dict]:
    """The continuity and polarity checks before the battery goes on. expect: beep | silent | look"""
    P = design.parts
    esc = "ESC" if not P["esc"].get("single") else "power board"
    n = design.spec.rotors
    c = [{"probe": "probe tips together", "expect": "beep", "why": "proves the meter is on continuity and working"},
         {"probe": "XT60 + to XT60 -", "expect": "silent", "why": "a steady beep here is a short: stop and find it "
          "(a chirp that fades is just the capacitor charging)"},
         {"probe": f"XT60 + to {esc} BAT+ pad", "expect": "beep", "why": "the red lead reaches the + pad"},
         {"probe": f"XT60 - to {esc} BAT- pad", "expect": "beep", "why": "the black lead reaches the - pad"},
         {"probe": "red lead and the + mark", "expect": "look", "why": "red wire on the pad printed + (polarity: a "
          "swap destroys the ESC the moment the battery goes on)"},
         {"probe": "capacitor stripe", "expect": "look", "why": "the striped leg sits on the - pad"},
         {"probe": "FC 5V to FC GND", "expect": "silent", "why": "no short on the 5 V rail"},
         {"probe": "FC VBAT to FC GND", "expect": "silent", "why": "no short on the battery sense line"},
         {"probe": f"each motor: any two of its wires ({n} motors)", "expect": "beep", "why": "the joints reach the "
          "windings (a motor's coils read as a near short; that is normal)"},
         {"probe": "XT60 + to any metal screw or the carbon parts", "expect": "silent", "why": "nothing touches the "
          "frame: carbon conducts"}]
    if design.spec.gripper:
        c += [{"probe": "power board SERVO:5V to SERVO:GND", "expect": "silent", "why": "no short on the servo's "
               "own 5 V"},
              {"probe": "power board SERVO:5V to 5V AUX:5V", "expect": "silent", "why": "the servo supply is kept "
               "apart from the flight controller's 5 V, so a stalled claw cannot brown it out"},
              {"probe": "servo UBEC IN+ to the battery + pad", "expect": "beep", "why": "the UBEC is fed from the "
               "battery"}]
    if design.spec.gps:
        c.append({"probe": "GPS 5V to GPS GND", "expect": "silent", "why": "the GPS lead is not crossed"})
    return c


def draw_diagram(fig, design: Design, rows: list[dict]):
    """Block diagram: devices as boxes, conductors as coloured lines labelled with gauge and length."""
    from matplotlib.patches import FancyBboxPatch
    ax = fig.add_axes([0.02, 0.05, 0.96, 0.82])
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 60)
    ax.set_axis_off()
    single = bool(design.parts["esc"].get("single"))
    n = design.spec.rotors
    boxes = {"battery": (2, 24, 13, 12, "Battery\n" + design.parts["battery"]["name"].split(" LiPo")[0] + "\nXT60"),
             "esc": (26, 18, 16, 24, ("4-in-1 ESC\n" if not single else "ESCs\n") + f"{design.parts['esc'].get('per_motor_a', '')} A"),
             "board": (26, 2, 16, 12, ("5 V BEC\n(bought)" if design.board.get("kind") == "bought" else "Power board\n"
                       + ("5 V BEC" if design.board.get("five_v_source") == "bec" else "5 V buck"))),
             "fc": (52, 18, 16, 24, "Flight controller\n" + design.parts["fc"].get("mcu", "")),
             "rx": (80, 4, 16, 9, "Receiver\nExpressLRS"), "gps": (80, 15, 16, 9, "GPS + compass")}
    for i in range(n):
        boxes[f"m{i + 1}"] = (80, 27 + i * (31 / n), 16, 31 / n - 1.5, f"Motor {i + 1}")
    if not design.spec.gps:
        boxes.pop("gps")
    if design.spec.gripper:
        boxes["ubec"] = (2, 4, 13, 9, "Servo UBEC\n5 V 3 A")
        boxes["claw"] = (52, 2, 16, 11, "Claw servo\n+ down camera, ToF")
    for k, (x, y, w, h, t) in boxes.items():
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.2,rounding_size=1.2",
                                    facecolor="#eef2f8", edgecolor="#1d2330", linewidth=1.4))
        ax.text(x + w / 2, y + h / 2, t, ha="center", va="center", fontsize=8, color="#1d2330", fontweight="bold")

    def edge(a, b, col, label, off=0.0, lw=2.2):
        xa, ya, wa, ha_, _ = boxes[a]
        xb, yb, wb, hb, _ = boxes[b]
        p0 = (xa + wa, ya + ha_ / 2 + off) if xb > xa else (xa + wa / 2 + off, ya + ha_ if yb > ya else ya)
        p1 = (xb, yb + hb / 2 + off) if xb > xa else (xb + wb / 2 + off, yb if yb > ya else yb + hb)
        xm = (p0[0] + p1[0]) / 2
        ax.plot([p0[0], xm, xm, p1[0]], [p0[1], p0[1], p1[1], p1[1]], color=col, linewidth=lw, solid_capstyle="round")
        if label:
            ax.text(xm + 0.6, (p0[1] + p1[1]) / 2 + 0.4, label, fontsize=6.5, color="#1d2330",
                    bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="none", alpha=0.85))

    def lab(group):
        r = next((r for r in rows if r["group"] == group and r["awg"]), None)
        return f"{r['awg']} AWG, {r['length_mm']} mm" if r and r["length_mm"] else ""
    edge("battery", "esc", RED, lab("battery"), 1.2, 3.2)
    edge("battery", "esc", BLACK, "", -1.2, 3.2)
    if any(r["group"] == "feed" for r in rows):
        edge("esc", "board", RED, lab("feed"), 1.0)
        edge("esc", "board", BLACK, "", -1.0)
    edge("board", "fc", ORANGE, lab("fc") + " (VBAT, GND, 5V)", 0)
    if any(r["group"] == "esc_signal" for r in rows):
        edge("esc", "fc", GRY, "8-pin ESC cable (in the box)", 0, 1.6)
    for i in range(n):
        edge("esc", f"m{i + 1}", YEL, lab("phase") + " x3" if i == 0 else "", 0, 2.6)
    edge("fc", "rx", GRN, "UART: TX to RX, RX to TX", 0, 1.6)
    if "gps" in boxes:
        edge("fc", "gps", BLU, "UART + I2C", 0, 1.6)
    if "ubec" in boxes:
        edge("battery", "ubec", RED, lab("claw_power"), 0, 1.8)
        edge("ubec", "board", RED, "+5V_SERVO", 0, 1.8)
        edge("board", "claw", ORANGE, "SERVO S, 5V, GND", 0, 1.8)
        edge("fc", "claw", WHT, "SERVO9, I2C, video", 0, 1.4)
    ax.text(0, 58, "Red is battery +, black is ground, orange is 5 V. Lengths are cut lengths from the cut list.",
            fontsize=8.5, color="#6b7280")
