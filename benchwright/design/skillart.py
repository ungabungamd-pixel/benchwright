"""Line drawings for the build book's technique pages: one small picture per frame, drawn with matplotlib patches in a
10 x 6 box. Each function takes (ax, ctx) where ctx carries the build's own numbers (wire gauges and strip lengths,
heat-shrink sizes, motor layout) so the pictures show this build, not a generic one."""
from __future__ import annotations

import math

import numpy as np
from matplotlib.patches import Circle, Ellipse, FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle, Wedge

INK = "#1d2330"
COPPER = "#c87533"
TIN = "#c4c8ce"
PCB = "#1f6f43"
GOLD = "#d4a017"
HOT = "#ff6b2c"
RED = "#e01b24"
BLACK = "#2b2f36"
BLUE = "#1fa2ff"
GREEN = "#2ec27e"
STEEL = "#8d96a3"
YELLOW = "#f5c211"


def _ar(ax, x0, y0, x1, y1, col=INK, w=1.6, rad=0.0):
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-|>", mutation_scale=14, color=col, lw=w,
                                 connectionstyle=f"arc3,rad={rad}"))


def _t(ax, x, y, s, size=9, col=INK, **kw):
    ax.text(x, y, s, fontsize=size, color=col, ha=kw.pop("ha", "center"), va=kw.pop("va", "center"), **kw)


def wire(ax, x0, x1, y, col, bare=1.4, state="good", h=0.5):
    ax.add_patch(FancyBboxPatch((x0, y - h / 2), x1 - bare - x0, h, boxstyle="round,pad=0,rounding_size=0.12",
                                fc=col, ec=INK, lw=1))
    bx = x1 - bare
    if state == "tinned":
        ax.add_patch(FancyBboxPatch((bx, y - h * 0.32), bare, h * 0.64, boxstyle="round,pad=0,rounding_size=0.1",
                                    fc=TIN, ec=INK, lw=0.8))
        return
    ax.add_patch(Rectangle((bx, y - h * 0.32), bare, h * 0.64, fc=COPPER, ec=INK, lw=0.8))
    for k in range(4):
        yy = y - h * 0.24 + k * h * 0.16
        if state == "bad" and k in (0, 3):
            ax.plot([bx + bare * 0.4, x1 + 0.4], [yy, yy + (0.35 if k else -0.35)], color=COPPER, lw=1.2)
        else:
            ax.plot([bx, x1], [yy, yy], color="#8a4b1d", lw=0.6)
    if state == "bad":
        ax.plot([bx + bare * 0.55] * 2, [y - h * 0.35, y + h * 0.35], color=INK, lw=1.2, ls=":")


def board(ax, x, y, w, h, pads=((0.5, 0.5),), padw=1.4, padh=0.8, tinned=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.15", fc=PCB, ec=INK, lw=1))
    out = []
    for fx, fy in pads:
        px, py = x + fx * w - padw / 2, y + fy * h - padh / 2
        ax.add_patch(Rectangle((px, py), padw, padh, fc=GOLD, ec=INK, lw=0.8))
        if tinned:
            ax.add_patch(Ellipse((px + padw / 2, py + padh / 2), padw * 0.9, padh * 0.75, fc=TIN, ec=INK, lw=0.8))
        out.append((px + padw / 2, py + padh / 2))
    return out


def iron(ax, tx, ty, ang=40, glow=True):
    """Soldering iron with its tip at (tx, ty), handle going up-right at `ang` degrees."""
    d = np.array([math.cos(math.radians(ang)), math.sin(math.radians(ang))])
    n = np.array([-d[1], d[0]])
    p = np.array([tx, ty])

    def seg(a, b, wa, wb, fc):
        ax.add_patch(Polygon([p + d * a + n * wa, p + d * b + n * wb, p + d * b - n * wb, p + d * a - n * wa],
                             fc=fc, ec=INK, lw=1, closed=True))
    seg(0, 0.9, 0.03, 0.14, STEEL)
    seg(0.9, 2.2, 0.16, 0.16, "#b6bcc6")
    seg(2.2, 2.6, 0.26, 0.26, "#3a3f47")
    seg(2.6, 5.0, 0.3, 0.32, "#3d5a80")
    if glow:
        ax.add_patch(Circle((tx, ty), 0.22, fc=HOT, alpha=0.35, ec="none"))


def solder(ax, x0, y0, x1, y1):
    ax.plot([x0, x1], [y0, y1], color=TIN, lw=3.2, solid_capstyle="round")
    ax.plot([x0, x1], [y0, y1], color=INK, lw=0.5, alpha=0.4)


def shrink(ax, x0, x1, y, col="#2b2f36", h=0.8, alpha=0.75, shrunk=False):
    hh = h * (0.68 if shrunk else 1.0)
    ax.add_patch(FancyBboxPatch((x0, y - hh / 2), x1 - x0, hh, boxstyle="round,pad=0,rounding_size=0.1", fc=col,
                                ec=INK, lw=1, alpha=alpha))


def xt60(ax, x, y, s=1.0, male=True, label=True):
    ax.add_patch(Polygon([(x, y), (x + 1.6 * s, y), (x + 1.6 * s, y + 1.2 * s), (x + 0.25 * s, y + 1.2 * s),
                          (x, y + 0.9 * s)], fc=YELLOW, ec=INK, lw=1.2))
    cups = [(x + 0.45 * s, y + 0.6 * s), (x + 1.15 * s, y + 0.6 * s)]
    for i, (cx, cy) in enumerate(cups):
        ax.add_patch(Circle((cx, cy), 0.22 * s, fc=GOLD, ec=INK, lw=0.8))
    if label:
        _t(ax, cups[0][0], y - 0.3 * s, "-", 13, BLACK, fontweight="bold")
        _t(ax, cups[1][0], y - 0.3 * s, "+", 13, RED, fontweight="bold")
    return cups


def meter(ax, x, y, beep=None):
    ax.add_patch(FancyBboxPatch((x, y), 2.2, 3.4, boxstyle="round,pad=0,rounding_size=0.25", fc=YELLOW, ec=INK, lw=1.2))
    ax.add_patch(Rectangle((x + 0.3, y + 2.2), 1.6, 0.9, fc="#d7e3d0", ec=INK, lw=0.8))
    _t(ax, x + 1.1, y + 2.65, {None: "", True: "BEEP", False: "OL"}[beep], 9, INK, fontweight="bold", family="monospace")
    ax.add_patch(Circle((x + 1.1, y + 1.3), 0.55, fc="#3a3f47", ec=INK))
    ax.plot([x + 1.1, x + 1.1 + 0.45 * math.cos(2.2)], [y + 1.3, y + 1.3 + 0.45 * math.sin(2.2)], color="white", lw=2)
    _t(ax, x + 0.45, y + 1.95, "))", 8, INK)
    return (x + 0.6, y + 0.3), (x + 1.6, y + 0.3)


def probes(ax, a, b, ta, tb):
    for (x0, y0), (x1, y1), c in ((a, ta, BLACK), (b, tb, RED)):
        xs = np.linspace(x0, x1, 20)
        ys = np.linspace(y0, y1, 20) - np.sin(np.linspace(0, math.pi, 20)) * 0.6
        ax.plot(xs, ys, color=c, lw=2)
        ax.add_patch(Polygon([(x1 - 0.08, y1 + 0.3), (x1 + 0.08, y1 + 0.3), (x1, y1)], fc=STEEL, ec=INK, lw=0.6))


def screw(ax, x, y, L=1.6, head="button", col=STEEL):
    if head == "button":
        ax.add_patch(Wedge((x, y), 0.45, 0, 180, fc=col, ec=INK, lw=1))
    else:
        ax.add_patch(Rectangle((x - 0.4, y), 0.8, 0.5, fc=col, ec=INK, lw=1))
    ax.add_patch(Rectangle((x - 0.17, y - L), 0.34, L, fc=col, ec=INK, lw=0.8))
    for k in range(int(L / 0.18)):
        yy = y - 0.1 - k * 0.18
        ax.plot([x - 0.17, x + 0.17], [yy, yy - 0.08], color=INK, lw=0.5)


def hexkey(ax, x, y, size, col=INK):
    ax.plot([x, x, x + 1.0], [y + 1.8, y, y], color=col, lw=4.5 + size, solid_capstyle="butt")
    _t(ax, x + 0.5, y - 0.45, f"{size:g} mm", 9, INK, fontweight="bold")


def prop_top(ax, cx, cy, r, spin="CW", col=BLUE):
    for a in (0, 180):
        t = math.radians(a)
        ax.add_patch(Ellipse((cx + math.cos(t) * r / 2, cy + math.sin(t) * r / 2), r, r * 0.22, angle=a, fc=col,
                             ec=INK, lw=0.8, alpha=0.9))
    ax.add_patch(Circle((cx, cy), r * 0.14, fc=BLACK, ec=INK))
    rad = -0.5 if spin == "CW" else 0.5
    _ar(ax, cx + r * 0.75, cy + r * 0.45, cx - r * 0.75, cy + r * 0.45, HOT, 1.4, rad if spin == "CW" else rad)
    _t(ax, cx, cy - r * 0.75, spin, 9, INK, fontweight="bold")


# ------------------------------------------------------------------ frames

def strip_notch(ax, c):
    g = c.get("gauges") or ["12", "16", "22", "26"]
    ax.add_patch(Polygon([(1, 2.2), (8.6, 2.6), (8.6, 3.4), (1, 3.8)], fc="#d8433a", ec=INK, lw=1.2))
    ax.add_patch(Rectangle((1, 2.85), 7.6, 0.3, fc="#3a3f47", ec=INK, lw=0.8))
    for i, a in enumerate(g[:5]):
        x = 2 + i * 1.35
        r = 0.08 + 0.18 * (30 - int(a)) / 20
        ax.add_patch(Circle((x, 3.0), r, fc="white", ec=INK, lw=0.8))
        _t(ax, x, 1.75, a, 10, INK, fontweight="bold")
    _t(ax, 5, 1.2, "AWG", 8, INK)
    wire(ax, 0.2, 2.2 + (len(g) - 1) * 1.35 * 0 + 0.0, 4.8, RED, 0.01)
    _ar(ax, 2.0, 4.5, 2.0, 3.3, HOT)


def strip_pull(ax, c):
    wire(ax, 0.5, 7.5, 3.0, RED, 2.0)
    ax.add_patch(Rectangle((5.2, 2.5), 0.6, 1.0, fc="#d8433a", ec=INK, lw=1))
    ax.add_patch(Rectangle((5.6, 2.62), 2.4, 0.76, fc=RED, ec=INK, lw=1, alpha=0.8))
    _ar(ax, 6.2, 4.3, 9.0, 4.3, HOT)
    _t(ax, 7.6, 4.75, "pull", 9)
    _ar(ax, 5.5, 1.6, 5.5, 2.3, INK, 1.2, 0.6)
    _t(ax, 5.5, 1.15, "1/4 turn each way", 8)


def strip_len(ax, c):
    rows = c.get("strip") or {"12": 6, "16": 4, "26": 2}
    for i, (a, L) in enumerate(list(rows.items())[:4]):
        y = 5.0 - i * 1.3
        bare = L / 3.0
        wire(ax, 0.8, 5 + bare, y, [RED, BLUE, GREEN, YELLOW][i % 4], bare, h=0.18 + 0.32 * (30 - int(a)) / 20)
        ax.annotate("", (5, y - 0.45), (5 + bare, y - 0.45), arrowprops=dict(arrowstyle="<->", color=INK, lw=0.8))
        _t(ax, 7.6, y, f"{a} AWG: {L:g} mm", 10, INK, ha="left")


def strands_good(ax, c):
    wire(ax, 1, 8, 3, RED, 3.0, h=0.9)


def strands_bad(ax, c):
    wire(ax, 1, 8, 3, RED, 3.0, "bad", h=0.9)


def tip_clean(ax, c):
    ax.add_patch(Ellipse((3, 1.6), 3.2, 1.1, fc="#3a3f47", ec=INK))
    for k in range(40):
        a = k / 40 * 2 * math.pi
        ax.plot([3, 3 + 1.3 * math.cos(a)], [2.1, 2.1 + 0.6 * abs(math.sin(a))], color=GOLD, lw=0.8)
    iron(ax, 3.2, 2.4, 50)
    iron(ax, 7.2, 2.0, 50)
    ax.add_patch(Ellipse((7.2, 2.0), 0.55, 0.35, fc=TIN, ec=INK))
    _t(ax, 7.2, 1.2, "shiny = ready", 9)


def flux_pad(ax, c):
    (px, py), = board(ax, 1, 1, 6, 2.5)
    ax.add_patch(Polygon([(px + 0.2, py + 0.5), (px + 1.2, py + 3.8), (px + 1.7, py + 3.6), (px + 0.5, py + 0.4)],
                         fc="#ffb000", ec=INK))
    ax.add_patch(Ellipse((px, py), 1.2, 0.6, fc="#f7e27e", ec="none", alpha=0.7))
    _t(ax, 8.4, 4.5, "flux pen", 9)


def tin_pad(ax, c):
    (px, py), = board(ax, 1, 1, 6, 2.5, tinned=True)
    iron(ax, px - 0.5, py + 0.3, 140)
    solder(ax, px + 0.5, py + 0.3, px + 3, py + 3)


def tin_wire(ax, c):
    wire(ax, 0.5, 5.5, 2.2, RED, 1.6, "tinned")
    iron(ax, 4.7, 2.0, -40)
    solder(ax, 4.9, 2.55, 6.5, 5.0)


def join(ax, c):
    (px, py), = board(ax, 2.5, 0.8, 5, 2.2, tinned=True)
    wire(ax, 0.2, px + 0.6, py + 0.35, RED, 1.2, "tinned", h=0.45)
    iron(ax, px + 0.2, py + 0.6, 55)
    _t(ax, 8.6, 1.4, "2-3 s", 12, HOT, fontweight="bold")


def joint_good(ax, c):
    (px, py), = board(ax, 2.5, 0.8, 5, 2.2, padw=2.4)
    wire(ax, 0.2, px + 0.9, py + 0.45, RED, 1.4, "tinned", h=0.45)
    t = np.linspace(0, 1, 20)
    left = [(px - 1.2 + 0.9 * u, py - 0.4 + 0.75 * u ** 2.2) for u in t]          # concave fillet up to the wire
    right = [(px + 0.9 + 0.3 * u, py + 0.35 - 0.75 * u ** 0.5) for u in t]
    ax.add_patch(Polygon(left + [(px + 0.9, py + 0.38)] + right, fc=TIN, ec=INK, lw=1, alpha=0.95))
    ax.plot([px - 0.2, px + 0.6], [py + 0.5, py + 0.5], color="white", lw=1.5, alpha=0.8)


def joint_bad(ax, c):
    (px, py), = board(ax, 2.5, 0.8, 5, 2.2, padw=2.4)
    wire(ax, 0.2, px + 0.9, py + 1.0, RED, 1.4, h=0.45)
    ax.add_patch(Circle((px + 0.2, py + 0.55), 0.6, fc="#9aa0a6", ec=INK, lw=1, hatch="...."))


def shrink_on(ax, c):
    wire(ax, 0.5, 9, 3, RED, 1.4)
    shrink(ax, 1.2, 3.2, 3, "#2b2f36")
    _ar(ax, 4.5, 4.2, 2.4, 4.2, INK)
    _t(ax, 3.4, 4.7, "slide on first", 9)


def shrink_sizes(ax, c):
    sz = c.get("shrink") or {"12": 6.4, "18": 3.2}
    for i, (a, s) in enumerate(list(sz.items())[:5]):
        x = 1.3 + i * 1.9
        ax.add_patch(Circle((x, 3.5), s / 7, fc="#2b2f36", ec=INK, alpha=0.8))
        ax.add_patch(Circle((x, 3.5), s / 7 * 0.45, fc=PCB if False else "white", ec=INK))
        _t(ax, x, 1.9, f"{s:g} mm", 10, INK, fontweight="bold")
        _t(ax, x, 1.35, f"{a} AWG", 8)


def shrink_slide(ax, c):
    (px, py), = board(ax, 5, 1.8, 4.5, 2.4, padw=1.6)
    wire(ax, 0.2, px + 0.6, py, RED, 1.2, "tinned")
    shrink(ax, 1.0, 3.2, py, alpha=0.6)
    _ar(ax, 2.2, py + 1.2, 4.4, py + 1.2)


def xt60_spare(ax, c):
    xt60(ax, 2.5, 2.2, 1.6)
    ax.add_patch(Rectangle((5.06, 2.25), 2.2, 1.8, fc="#ffe680", ec=INK, lw=1.2, hatch="//"))
    _t(ax, 6.2, 1.6, "spare plug", 9)


def xt60_fill(ax, c):
    cups = xt60(ax, 3.2, 1.5, 2.2)
    for cx, cy in cups:
        ax.add_patch(Wedge((cx, cy), 0.42, 180, 360, fc=TIN, ec=INK))
    iron(ax, cups[1][0] + 0.25, cups[1][1] + 0.1, 35)
    solder(ax, cups[1][0] - 0.2, cups[1][1] + 0.2, cups[1][0] - 1.4, cups[1][1] + 2.8)


def xt60_insert(ax, c):
    cups = xt60(ax, 5.6, 0.8, 2.2)
    wire(ax, 0.2, cups[1][0], cups[1][1] + 1.4, RED, 1.0, "tinned", h=0.55)
    _ar(ax, cups[1][0] - 0.5, cups[1][1] + 2.1, cups[1][0], cups[1][1] + 0.6, HOT)
    iron(ax, cups[1][0] + 0.35, cups[1][1], 30)


def _vwire(ax, x, y0, y1, col, w=0.55, sleeve=None):
    ax.add_patch(FancyBboxPatch((x - w / 2, y0), w, y1 - y0, boxstyle="round,pad=0,rounding_size=0.12", fc=col,
                                ec=INK, lw=1))
    if sleeve:
        ax.add_patch(FancyBboxPatch((x - w * 0.75, y0 - 0.15), w * 1.5, 1.1, boxstyle="round,pad=0,rounding_size=0.1",
                                    fc=sleeve, ec=INK, lw=1, alpha=0.85))


def xt60_good(ax, c):
    cups = xt60(ax, 3.2, 0.6, 2.2)
    _vwire(ax, cups[0][0], cups[0][1] + 0.1, 6.0, BLACK, sleeve="#3a3f47")
    _vwire(ax, cups[1][0], cups[1][1] + 0.1, 6.0, RED, sleeve="#7a1f1f")
    _t(ax, cups[0][0] - 1.0, 4.6, "black", 9, BLACK, fontweight="bold")
    _t(ax, cups[1][0] + 1.0, 4.6, "red", 9, RED, fontweight="bold")


def xt60_bad(ax, c):
    cups = xt60(ax, 3.2, 0.6, 2.2)
    _vwire(ax, cups[0][0], cups[0][1] + 0.1, 6.0, RED)
    _vwire(ax, cups[1][0], cups[1][1] + 0.1, BLACK and 6.0, BLACK)
    _t(ax, cups[0][0] - 1.3, 4.6, "red on -", 10, RED, fontweight="bold")


def shrink_heat(ax, c):
    wire(ax, 0.5, 6.5, 2.0, RED, 0.01)
    shrink(ax, 2.5, 4.5, 2.0, shrunk=True)
    ax.add_patch(Polygon([(5.5, 3.2), (9.5, 4.6), (9.5, 5.6), (5.5, 4.0)], fc="#3d5a80", ec=INK))
    ax.add_patch(Rectangle((8.2, 2.4), 0.8, 2.4, fc="#3d5a80", ec=INK))
    for k in range(3):
        xs = np.linspace(5.3, 4.0, 12)
        ax.plot(xs, 3.0 + k * 0.35 + 0.12 * np.sin(xs * 8), color=HOT, lw=1.2)


def shrink_goodbad(ax, c):
    wire(ax, 0.4, 4.6, 4.2, RED, 0.01)
    shrink(ax, 1.6, 3.4, 4.2, shrunk=True)
    _t(ax, 2.5, 5.2, "good", 9, GREEN, fontweight="bold")
    wire(ax, 5.4, 9.6, 1.8, RED, 0.01)
    shrink(ax, 6.6, 8.4, 1.8, "#4a2b18", alpha=0.9)
    ax.plot([7.2, 7.5, 7.8], [1.4, 2.2, 1.5], color="#e0a060", lw=1.5)
    _t(ax, 7.5, 2.9, "burnt / split", 9, RED, fontweight="bold")


def meter_test(ax, c):
    a, b = meter(ax, 1, 1.2, True)
    probes(ax, a, b, (6.2, 3.2), (6.6, 3.2))


def meter_probe(ax, c):
    a, b = meter(ax, 0.6, 1.2, None)
    cups = xt60(ax, 6.2, 2.2, 1.8)
    probes(ax, a, b, (cups[0][0], cups[0][1] + 0.05), (cups[1][0], cups[1][1] + 0.05))


def meter_good(ax, c):
    a, b = meter(ax, 3.8, 1.2, False)


def meter_bad(ax, c):
    meter(ax, 1, 1.2, True)
    (p1, p2) = board(ax, 5, 1.6, 4, 2.4, pads=((0.3, 0.5), (0.7, 0.5)), padw=1.0)
    ax.add_patch(Ellipse(((p1[0] + p2[0]) / 2, p1[1]), 2.2, 0.5, fc=TIN, ec=INK))
    _t(ax, 7, 4.6, "solder bridge", 9, RED, fontweight="bold")


def hex_sizes(ax, c):
    sizes = c.get("hex") or [2.0, 2.5]
    for i, s in enumerate(sizes[:4]):
        hexkey(ax, 1 + i * 2.3, 2.0, s)


def snug(ax, c):
    ax.add_patch(Rectangle((1, 1), 8, 1.4, fc="#c061cb", ec=INK, alpha=0.6))
    screw(ax, 5, 2.4, 1.6)
    _ar(ax, 6.3, 3.4, 4.0, 3.4, HOT, 1.6, -0.5)
    _t(ax, 5.1, 4.6, "+1/8 turn, then stop", 10, INK, fontweight="bold")


def loctite(ax, c):
    screw(ax, 3, 4.5, 2.4)
    ax.add_patch(Polygon([(6.5, 1.5), (8.5, 1.5), (8.3, 4.0), (7.9, 4.4), (7.1, 4.4), (6.7, 4.0)], fc=BLUE, ec=INK))
    ax.add_patch(Polygon([(7.3, 4.4), (7.7, 4.4), (7.5, 5.2)], fc="white", ec=INK))
    ax.add_patch(Circle((3, 2.9), 0.18, fc=BLUE, ec=INK))
    _t(ax, 7.5, 2.6, "blue", 9, "white", fontweight="bold")


def loctite_bad(ax, c):
    ax.add_patch(Rectangle((1, 1.2), 5, 1.6, fc="#c061cb", ec=INK, alpha=0.6))
    screw(ax, 3.5, 2.8, 1.4)
    ax.add_patch(Circle((3.5, 2.6), 0.2, fc=BLUE, ec=INK))
    ax.plot([3.0, 2.6, 2.9, 2.4], [1.2, 1.7, 2.1, 2.8], color=INK, lw=1.4)
    _t(ax, 7.8, 2.0, "plastic", 10)


def screw_len(ax, c):
    ax.add_patch(Rectangle((1, 2.0), 8, 0.9, fc="#c061cb", ec=INK, alpha=0.6))
    ax.add_patch(Rectangle((1, 2.9), 8, 0.9, fc="#9aa3ad", ec=INK))
    ax.add_patch(Rectangle((2, 3.8), 6, 1.6, fc="#b87333", ec=INK, hatch="////", alpha=0.7))
    _t(ax, 5, 4.6, "windings", 9, "white", fontweight="bold")
    ax.add_patch(Rectangle((4.83, 2.0), 0.34, 1.45, fc=STEEL, ec=INK))
    ax.add_patch(Wedge((5, 2.0), 0.45, 180, 360, fc=STEEL, ec=INK))
    ax.annotate("", (6.0, 3.45), (6.0, 3.8), arrowprops=dict(arrowstyle="<->", color=RED, lw=1))
    _t(ax, 7.0, 3.62, ">= 1 mm", 9, RED, fontweight="bold")


def spin_map(ax, c):
    ms = c.get("motors") or []
    if not ms:
        ms = [{"x": 1, "y": 1, "spin": "CCW", "i": 1}, {"x": -1, "y": -1, "spin": "CCW", "i": 2},
              {"x": 1, "y": -1, "spin": "CW", "i": 3}, {"x": -1, "y": 1, "spin": "CW", "i": 4}]
    r = max(max(abs(m["x"]), abs(m["y"])) for m in ms) or 1
    for m in ms:
        x, y = 5 + m["x"] / r * 3.2, 3 + m["y"] / r * 2.2
        ax.plot([5, x], [3, y], color="#3a3f47", lw=5)
        prop_top(ax, x, y, 1.3, m["spin"], BLUE if m["spin"] == "CW" else "#c061cb")
        _t(ax, x + 1.0, y + 0.9, str(m.get("i", "")), 10, HOT, fontweight="bold")
    ax.add_patch(FancyBboxPatch((4.4, 2.5), 1.2, 1.0, boxstyle="round,pad=0,rounding_size=0.1", fc="#3a3f47", ec=INK))
    _ar(ax, 5, 3.6, 5, 4.6, HOT)
    _t(ax, 5.6, 4.6, "front", 8, ha="left")


def prop_edge(ax, c):
    t = np.linspace(0, 1, 40)
    xs = 2 + 6 * t
    top = 3 + 0.9 * np.sin(np.pi * t ** 0.6) + 0.6 * (1 - t)
    bot = 3 + 0.1 * np.sin(np.pi * t)
    ax.add_patch(Polygon(list(zip(xs, top)) + list(zip(xs[::-1], bot[::-1])), fc=BLUE, ec=INK, lw=1.2))
    _ar(ax, 4.5, 1.6, 1.2, 1.6, HOT, 2)
    _t(ax, 3.0, 1.1, "spin direction", 9)
    _t(ax, 2.0, 4.6, "leading edge (thick, raised)", 9, INK, ha="left")


def prop_on(ax, c):
    ax.add_patch(Rectangle((3.6, 0.6), 2.8, 1.8, fc=BLACK, ec=INK))
    ax.add_patch(Rectangle((4.85, 2.4), 0.3, 1.3, fc=STEEL, ec=INK))
    ax.add_patch(Ellipse((5, 4.7), 8, 0.6, fc=BLUE, ec=INK))
    ax.add_patch(Circle((5, 4.7), 0.35, fc="white", ec=INK))
    _ar(ax, 7.6, 5.6, 7.6, 3.6, HOT)
    _t(ax, 5, 5.45, "text side up", 9)


def prop_nut(ax, c):
    ax.add_patch(Ellipse((5, 2.0), 8, 0.6, fc=BLUE, ec=INK))
    ax.add_patch(Polygon([(4.5, 2.3), (5.5, 2.3), (5.7, 2.9), (5.5, 3.4), (4.5, 3.4), (4.3, 2.9)], fc=STEEL, ec=INK))
    ax.add_patch(Polygon([(5.6, 2.5), (9.4, 4.2), (9.1, 4.7), (5.4, 3.2)], fc="#3a3f47", ec=INK))
    w = c.get("prop_wrench")
    _t(ax, 7.6, 5.3, f"{w:g} mm" if w else "prop wrench", 10, INK, fontweight="bold")


def prop_bad(ax, c):
    ax.add_patch(FancyBboxPatch((3, 2.2), 4, 0.6, boxstyle="round,pad=0,rounding_size=0.1", fc="#3a3f47", ec=INK))
    ax.add_patch(Ellipse((3, 3.2), 2.6, 0.3, fc="#c061cb", ec=INK))
    ax.add_patch(Ellipse((7, 3.2), 2.6, 0.3, fc=BLUE, ec=INK))
    for x in (6.2, 7.0, 7.8):
        _ar(ax, x, 2.6, x, 5.2, RED, 1.6)
    for x in (2.2, 3.0, 3.8):
        _ar(ax, x, 3.0, x, 0.6, GREEN, 1.6)


def smoke(ax, c):
    ax.add_patch(FancyBboxPatch((0.4, 1.6), 2.2, 2.6, boxstyle="round,pad=0,rounding_size=0.2", fc="#3a3f47", ec=INK))
    _t(ax, 1.5, 2.9, "LiPo", 10, "white", fontweight="bold")
    ax.add_patch(FancyBboxPatch((3.8, 2.2), 2.2, 1.5, boxstyle="round,pad=0,rounding_size=0.2", fc=YELLOW, ec=INK))
    _t(ax, 4.9, 2.95, "smoke\nstopper", 8, INK, fontweight="bold")
    board(ax, 7.2, 1.8, 2.4, 2.4, pads=())
    for x0, x1 in ((2.6, 3.8), (6.0, 7.2)):
        ax.plot([x0, x1], [3.1, 3.1], color=RED, lw=2.5)
        ax.plot([x0, x1], [2.8, 2.8], color=BLACK, lw=2.5)


def smoke_light(ax, c):
    for i, (lit, lab) in enumerate(((False, "off: good"), (True, "stays lit: unplug"))):
        x = 2.8 + i * 4.4
        if lit:
            ax.add_patch(Circle((x, 3.4), 1.3, fc=HOT, alpha=0.3, ec="none"))
        ax.add_patch(Circle((x, 3.4), 0.8, fc=HOT if lit else "#e9edf2", ec=INK, lw=1.2))
        ax.add_patch(Rectangle((x - 0.35, 2.0), 0.7, 0.6, fc=STEEL, ec=INK))
        _t(ax, x, 1.2, lab, 9, RED if lit else GREEN, fontweight="bold")


def usb(ax, c):
    ax.add_patch(Polygon([(0.6, 1.2), (5.4, 1.2), (5.8, 0.7), (0.2, 0.7)], fc="#9aa3ad", ec=INK))
    ax.add_patch(FancyBboxPatch((0.8, 1.3), 4.4, 3.2, boxstyle="round,pad=0,rounding_size=0.1", fc="#2b2f36", ec=INK))
    ax.add_patch(Rectangle((1.1, 1.6), 3.8, 2.6, fc="#102a43", ec=INK))
    for k in range(4):
        ax.add_patch(Rectangle((1.4, 3.6 - k * 0.5), 0.5 + k * 0.6, 0.25, fc=[GREEN, BLUE, HOT, YELLOW][k], ec="none"))
    board(ax, 7.2, 2.2, 2.2, 2.2, pads=())
    xs = np.linspace(5.8, 7.2, 20)
    ax.plot(xs, 1.0 + (xs - 5.8) * 1.4 + 0.4 * np.sin((xs - 5.8) * 3), color=INK, lw=2)


def lipo(ax, c):
    ax.add_patch(FancyBboxPatch((0.6, 0.8), 4.6, 3.6, boxstyle="round,pad=0,rounding_size=0.3", fc="#c8102e", ec=INK))
    for k in range(4):
        ax.plot([0.8, 5.0], [1.4 + k * 0.8] * 2, color="#ffcc00", lw=1.5, alpha=0.7)
    _t(ax, 2.9, 4.8, "LiPo bag", 9, INK, fontweight="bold")
    ax.add_patch(FancyBboxPatch((6.2, 1.2), 3.2, 2.4, boxstyle="round,pad=0,rounding_size=0.2", fc="#2b2f36", ec=INK))
    ax.add_patch(Rectangle((6.6, 2.4), 1.6, 0.8, fc="#5ad1a1", ec=INK))
    _t(ax, 7.8, 4.1, "balance charger", 9)
    ax.plot([5.2, 6.2], [2.0, 2.0], color=RED, lw=2)
    ax.plot([5.2, 6.2], [1.7, 1.7], color=BLACK, lw=2)


# ----------------------------------------------------------------------------- the claw: inserts, servo, gears
def _plate(ax, y=1.2, h=1.4, hole=True):
    ax.add_patch(Rectangle((1.0, y), 8.0, h, fc="#3a4150", ec=INK, lw=1.2))
    if hole:
        ax.add_patch(Rectangle((4.55, y + h - 1.0), 0.9, 1.0, fc="white", ec=INK, lw=1))


def _insert(ax, x, y, hot=False):
    ax.add_patch(Rectangle((x - 0.45, y), 0.9, 1.0, fc=GOLD, ec=INK, lw=1))
    for k in range(3):
        ax.plot([x - 0.45, x + 0.45], [y + 0.25 + k * 0.28] * 2, color=INK, lw=0.6)
    if hot:
        ax.add_patch(Ellipse((x, y + 0.5), 1.7, 1.7, fc=HOT, alpha=0.18, ec="none"))


def insert_iron(ax, c):
    _plate(ax)
    _insert(ax, 5.0, 2.65, hot=True)
    iron(ax, 5.0, 3.7, ang=80)
    _t(ax, 7.6, 4.9, "220 C", 10, HOT, fontweight="bold")


def insert_sink(ax, c):
    _plate(ax)
    _insert(ax, 5.0, 1.65, hot=True)
    iron(ax, 5.0, 2.7, ang=80)
    _ar(ax, 7.4, 4.0, 7.4, 2.4, INK)
    _t(ax, 8.4, 3.2, "its own\nweight", 8)


def insert_flat(ax, c):
    _plate(ax)
    _insert(ax, 5.0, 1.6)
    ax.add_patch(Rectangle((3.2, 2.62), 3.6, 0.35, fc=STEEL, ec=INK, lw=1))
    _t(ax, 5.0, 4.0, "hold flat 10 s while it cools", 8.5)


def insert_bad(ax, c):
    _plate(ax)
    ax.add_patch(Polygon([[4.4, 2.0], [5.4, 2.0], [5.8, 3.1], [4.8, 3.1]], fc=GOLD, ec=INK, lw=1))
    _t(ax, 5.0, 4.4, "tilted or proud: heat and press again", 8.5, RED)


def _servo(ax, x=2.0, y=1.0, w=4.6, h=2.6, horn_deg=None):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.2", fc=BLACK, ec=INK, lw=1.2))
    ax.add_patch(Rectangle((x - 0.6, y + h - 0.7), w + 1.2, 0.35, fc=BLACK, ec=INK, lw=1))
    ax.add_patch(Circle((x + 1.2, y + h + 0.05), 0.45, fc="#d9dde3", ec=INK, lw=1))
    if horn_deg is not None:
        a = math.radians(horn_deg)
        cx, cy = x + 1.2, y + h + 0.05
        ax.plot([cx, cx + 1.3 * math.cos(a)], [cy, cy + 1.3 * math.sin(a)], color="white", lw=5,
                solid_capstyle="round")
        ax.plot([cx, cx + 1.3 * math.cos(a)], [cy, cy + 1.3 * math.sin(a)], color=INK, lw=0.8)


def servo_centre(ax, c):
    _servo(ax, horn_deg=90)
    for i, col in enumerate(("#ff8a1f", RED, "#6b4f2a")):
        ax.plot([6.6, 8.6], [1.6 + i * 0.35] * 2, color=col, lw=2.2)
    _t(ax, 8.0, 4.6, "release = open", 8.5)
    _t(ax, 8.4, 0.9, "S  +  -", 7.5)


def servo_pinion(ax, c):
    _servo(ax)
    gx, gy = 3.2, 3.7
    n = int(c.get("pinion_teeth", 8) or 8)
    for k in range(n):
        a = 2 * math.pi * k / n
        ax.add_patch(Rectangle((gx + 0.62 * math.cos(a) - 0.12, gy + 0.62 * math.sin(a) - 0.12), 0.24, 0.24,
                               fc="#ff8a1f", ec=INK, lw=0.5))
    ax.add_patch(Circle((gx, gy), 0.6, fc="#ff8a1f", ec=INK, lw=1))
    _ar(ax, gx, 5.6, gx, 4.5, INK)
    _t(ax, 6.8, 5.2, f"{n}-tooth pinion", 8.5)


def gear_mesh(ax, c):
    for (gx, gy, r, n, col) in ((3.4, 3.0, 1.9, 20, "#ff8a1f"), (5.95, 3.0, 0.75, 8, "#ffb35c")):
        for k in range(n):
            a = 2 * math.pi * k / n
            ax.add_patch(Rectangle((gx + r * math.cos(a) - 0.13, gy + r * math.sin(a) - 0.13), 0.26, 0.26,
                                   fc=col, ec=INK, lw=0.4))
        ax.add_patch(Circle((gx, gy), r, fc=col, ec=INK, lw=1))
        ax.add_patch(Circle((gx, gy), 0.15, fc="white", ec=INK, lw=0.8))
    _t(ax, 5.0, 5.4, "teeth fully meshed, no gap, no bind", 8.5)


def gear_bad(ax, c):
    gear_mesh(ax, c)
    _t(ax, 5.0, 0.6, "skips a tooth under load if it rides on the tips", 8.5, RED)


def pivot_free(ax, c):
    ax.add_patch(Rectangle((2.0, 2.4), 6.0, 1.2, fc="#ff8a1f", ec=INK, lw=1.2))
    screw(ax, 3.0, 3.0)
    ax.add_patch(Wedge((3.0, 3.0), 2.4, -40, 40, fc="none", ec=INK, lw=1, ls="--"))
    _t(ax, 6.0, 4.9, "nylock snug, back 1/4 turn", 8.5)
    _t(ax, 6.0, 1.4, "jaw swings by its own weight", 8.5, GREEN)


DRAW = {k: v for k, v in globals().items() if callable(v) and not k.startswith("_") and k not in
        ("wire", "board", "iron", "solder", "shrink", "xt60", "meter", "probes", "screw", "hexkey", "prop_top",
         "Circle", "Ellipse", "FancyArrowPatch", "FancyBboxPatch", "Polygon", "Rectangle", "Wedge")}


def frame(ax, key: str, ctx: dict) -> bool:
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 6)
    ax.set_aspect("equal")
    ax.set_axis_off()
    f = DRAW.get(key)
    if f is None:
        return False
    f(ax, ctx)
    return True
