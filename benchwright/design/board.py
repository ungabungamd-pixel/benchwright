"""Stage 6, the power board: carrier-forge's netlist IR, checks and TPS563201 buck block, laid out as the drone's
power and carrier board and written as a KiCad 8 board file.

What the board does depends on the ESC the propulsion stage picked:
- a 4-in-1 ESC takes the battery leads itself (that is how such stacks are built), so the board only taps VBAT
  with a short pigtail and makes the 5 V rail for the flight controller, receiver, GPS and camera;
- single ESCs (hex, octo, big quads) get a real power distribution board: battery pads in the middle of a VBAT
  copper band, one tap pair per ESC, GND on the back layer.

The 5 V rail comes from carrier-forge's TPS563201 block when the battery stays inside its verified 4.5-17 V input
range (up to 4S); above that the board carries pads for an off-the-shelf 5 V BEC module, because no buck in the
library has a verified datasheet for 6S.

Copper widths come from engcalc's IPC-2221 calculator. A small built-in rule check (clearance, edge, holes, zone
fill and connectivity) runs on the exact geometry that is written, and carrier-forge's electrical check runs on
the netlist. KiCad itself is not run here: open the file in KiCad, press B to refill zones and run its DRC.
"""
from __future__ import annotations

import json
import math
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from ..pcb import sexpr
from ..pcb.buck_tps563201 import BLOCK as BUCK
from ..pcb.buck_tps563201 import REFERENCE as BUCK_REF
from ..pcb.checks import check_electrical
from ..pcb.ir import Component, Netlist
from .ledger import CalcFailed, Ledger
from .state import BomLine, Design

Q = sexpr.Q

CLEARANCE = 0.2          # copper to copper, mm (2-layer fab minimum is usually 0.127-0.15 mm)
ZONE_CLEAR = 0.25        # zone fill to other-net copper
EDGE_CLEAR = 0.4         # copper to board edge
HOLE_CLEAR = 0.3         # copper to a non-plated hole
VIA_D, VIA_DRILL = 0.6, 0.3
TRACK_SIG = 0.3
TRACK_5V = 0.8
TRACK_VBAT_FEED = 0.6
COPPER_OZ = 2.0          # 2 oz outer copper: the usual choice for power boards
TEMP_RISE_K = 30.0       # allowed trace temperature rise
VIA_PLATING_UM = 20.0    # hole-wall copper: IPC-6012 Class 2 minimum average (stated input)
VOUT_TOL = 0.02          # the 5 V buck setpoint must land within 2 % of 5 V once R1 is snapped to E96
THICKNESS = 1.6
BUCK_VIN_MAX = 17.0      # TPS563201 input range, verified offline in carrier-forge from the KiCad symbol
STACK = 30.5
M3_HOLE = 3.2
BAND_Y = (0.5, 7.4)      # VBAT copper band along the top edge (board y grows downward, KiCad convention)
ROW_VBAT, ROW_GND = 3.6, 10.6
FR4_DENSITY = 1.85       # g/cm^3, typical
# 5 V loads, typical figures for the class (verify against the parts you buy); A at 5 V.
LOAD_5V_A = {"fc": 0.30, "rx": 0.10, "gps": 0.12, "camera_analog": 0.20}
MARGIN_5V = 1.3


# ----------------------------------------------------------------------------------------------- geometry types
@dataclass
class Pad:
    num: str
    x: float              # relative to the footprint origin
    y: float
    w: float
    h: float
    net: str
    kind: str = "smd"     # smd | thru | np
    drill: float = 0.0


@dataclass
class Fp:
    ref: str
    value: str
    name: str             # footprint name (Benchwright library)
    x: float
    y: float
    pads: list[Pad]
    kind: str             # R C L D U J MH
    body: tuple | None = None     # (w, h, height) mm for the 3D model and the renders
    desc: str = ""
    src: str = ""         # carrier-forge SrcRef for parts that come from a block
    pin_names: dict = field(default_factory=dict)

    def abs_pads(self):
        for p in self.pads:
            yield p, self.x + p.x, self.y + p.y


@dataclass
class Track:
    pts: list
    w: float
    net: str
    layer: str = "F.Cu"


@dataclass
class Via:
    x: float
    y: float
    net: str


@dataclass
class Board:
    w: float
    h: float
    fps: list = field(default_factory=list)
    tracks: list = field(default_factory=list)
    vias: list = field(default_factory=list)
    zones: list = field(default_factory=list)          # (net, layer, polygon points)
    texts: list = field(default_factory=list)          # (text, x, y, size)
    mask_open: list = field(default_factory=list)      # rectangles (x0, y0, x1, y1) with solder mask removed
    fills: dict = field(default_factory=dict)          # zone index -> list of shapely polygons

    def add_fp(self, fp: Fp, dx=0.0, dy=0.0) -> Fp:
        fp.x, fp.y = round(fp.x + dx, 4), round(fp.y + dy, 4)
        self.fps.append(fp)
        return fp

    def add_track(self, pts, w, net, layer="F.Cu", dx=0.0, dy=0.0):
        self.tracks.append(Track([(round(x + dx, 4), round(y + dy, 4)) for x, y in pts], w, net, layer))

    def add_via(self, x, y, net, dx=0.0, dy=0.0):
        self.vias.append(Via(round(x + dx, 4), round(y + dy, 4), net))

    def nets(self) -> list[str]:
        names = {p.net for f in self.fps for p in f.pads if p.net} | {t.net for t in self.tracks} | \
                {v.net for v in self.vias} | {z[0] for z in self.zones}
        return sorted(names)


def _rot(x: float, y: float, deg: int) -> tuple[float, float]:
    """Rotate by 0/90/180/270; 90 turns +x toward +y (down on the board)."""
    return {0: (x, y), 90: (-y, x), 180: (-x, -y), 270: (y, -x)}[deg % 360]


def two_pad(pitch, w, h, nets, deg=0, kind="smd", drill=0.0) -> list[Pad]:
    out = []
    for num, x0 in (("1", -pitch / 2), ("2", pitch / 2)):
        x, y = _rot(x0, 0.0, deg)
        pw, ph = (h, w) if deg % 180 else (w, h)
        out.append(Pad(num, round(x, 4), round(y, 4), pw, ph, nets[int(num) - 1], kind, drill))
    return out


R0402 = dict(pitch=0.96, w=0.56, h=0.62)
C0805 = dict(pitch=1.82, w=1.03, h=1.4)
SRN6045 = dict(pitch=4.8, w=1.6, h=5.0)      # Bourns SRN6045TA land: UNVERIFIED (typical for the 6x6 mm size)
SMB = dict(pitch=4.3, w=2.2, h=2.4)          # DO-214AA (SMB) land, typical


def sot23_6(nets: dict) -> list[Pad]:
    pos = {"1": (-1.14, -0.95), "2": (-1.14, 0.0), "3": (-1.14, 0.95),
           "4": (1.14, 0.95), "5": (1.14, 0.0), "6": (1.14, -0.95)}
    return [Pad(n, x, y, 1.3, 0.6, nets[n]) for n, (x, y) in pos.items()]


def solder_pad(net, w, h, vias=0) -> list[Pad]:
    return [Pad("1", 0.0, 0.0, w, h, net)]


# ------------------------------------------------------------------------------------------ the 5 V source macros
def _buck_macro(vin_max: float):
    """carrier-forge's TPS563201 block set to 5 V, placed and routed by hand around the chip (coordinates are
    relative to the chip centre). Returns fps, tracks, vias, the VBAT feed point, the 5 V out point, the extents
    and the block's own netlist (used to prove the layout carries exactly the block's nets)."""
    nl = BUCK.build("buck5v", {"vout_v": 5.0, "vin_v": vin_max, "iout_a": 2.0},
                    {"VIN": "VBAT", "GND": "GND", "VOUT": "+5V"})
    by_src = {c.fields["SrcRef"].split(":")[1]: (key, c) for key, c in nl.components.items()}
    netof = {}
    for n in nl.nets.values():
        for p in n.pins:
            netof[(p.ref, p.pad)] = n.name.replace("buck5v/", "BUCK_")

    def nets_for(key_name, pads=("1", "2")):
        key = by_src[key_name][0]
        return [netof[(key, p)] for p in pads]

    place = {   # name: (x, y, rotation, land)
        "C1": (-2.85, 2.2, 180, C0805), "C2": (0.0, -3.0, 180, R0402), "L1": (-5.5, -3.0, 180, SRN6045),
        "C3": (-5.5, 6.41, 90, C0805), "C4": (-3.0, 6.41, 90, C0805), "R1": (1.14, 3.1, 270, R0402),
        "R2": (3.0, 1.75, 0, R0402), "R3": (3.0, 0.0, 180, R0402),
    }
    bodies = {"C": (1.0, 1.0, 0.9), "L": (6.0, 6.0, 4.5), "R": (0.5, 0.5, 0.35)}
    fps = []
    u_key, u = by_src["U1"]
    fps.append(Fp("U?", u.value, "SOT-23-6", 0.0, 0.0,
                  sot23_6({p: netof[(u_key, p)] for p in u.pin_names}), "U", (1.6, 2.9, 1.1),
                  "5 V buck converter", "buck_3v3:U1", dict(u.pin_names)))
    for name, (x, y, deg, land) in place.items():
        key, c = by_src[name]
        pads = two_pad(land["pitch"], land["w"], land["h"], nets_for(name), deg)
        body = bodies[c.kind]
        if deg % 180:
            body = (body[1], body[0], body[2])
        if name in ("C1", "C3", "C4"):
            body = (2.0, 1.25, 1.0) if not deg % 180 else (1.25, 2.0, 1.0)
        fps.append(Fp(f"{c.kind}?", c.value, {"C": "C_0805", "R": "R_0402", "L": "L_SRN6045"}[c.kind] if name not in
                      ("C2",) else "C_0402", x, y, pads, c.kind, body, "", f"buck_3v3:{name}"))
    tr = [  # (points, width, net, layer)
        ([(-1.14, 0.0), (-2.6, 0.0), (-2.6, -3.0), (-0.48, -3.0)], 0.6, "BUCK_SW", "F.Cu"),
        ([(1.14, -0.95), (1.14, -3.0), (0.48, -3.0)], TRACK_SIG, "BUCK_VBST", "F.Cu"),
        ([(1.14, 0.0), (2.52, 0.0)], TRACK_SIG, "BUCK_EN", "F.Cu"),
        ([(1.14, 0.95), (1.14, 1.75), (2.52, 1.75)], TRACK_SIG, "BUCK_FB", "F.Cu"),
        ([(1.14, 1.75), (1.14, 2.62)], TRACK_SIG, "BUCK_FB", "F.Cu"),
        ([(-1.14, -0.95), (-1.14, -2.0)], 0.4, "GND", "F.Cu"),
        ([(-3.76, 2.2), (-5.0, 2.2)], 0.4, "GND", "F.Cu"),
        ([(3.48, 1.75), (4.3, 1.75)], 0.4, "GND", "F.Cu"),
        ([(-5.5, 7.32), (-5.5, 8.6)], 0.4, "GND", "F.Cu"),
        ([(-3.0, 7.32), (-3.0, 8.6)], 0.4, "GND", "F.Cu"),
        ([(-1.14, 0.95), (-1.14, 1.8), (-1.94, 1.8)], 0.4, "VBAT", "F.Cu"),
        ([(-1.94, 2.2), (-1.94, 3.7)], 0.4, "VBAT", "F.Cu"),
        ([(-1.94, 3.7), (5.1, 3.7)], 0.5, "VBAT", "B.Cu"),                 # short jumper under the divider
        ([(5.1, 3.7), (5.1, 0.0), (3.48, 0.0)], 0.4, "VBAT", "F.Cu"),
        ([(-7.9, -3.0), (-7.9, 5.5), (1.14, 5.5)], TRACK_5V, "+5V", "F.Cu"),
        ([(1.14, 3.58), (1.14, 5.5)], 0.4, "+5V", "F.Cu"),
    ]
    vias = [(-1.14, -2.0, "GND"), (-5.0, 2.2, "GND"), (4.3, 1.75, "GND"), (-5.5, 8.6, "GND"), (-3.0, 8.6, "GND"),
            (-1.94, 3.7, "VBAT"), (5.1, 3.7, "VBAT")]
    return {"fps": fps, "tracks": tr, "vias": vias, "feed": (5.1, 0.0), "out": (-7.9, 5.5),
            "extent": (-8.7, -5.5, 5.6, 8.9), "netlist": nl, "kind": "buck"}


def _bec_macro():
    """Wire pads for an off-the-shelf 5 V BEC module (6S and above)."""
    fps = [Fp("J?", "BEC 5V", "BEC_Pads_2x2", 0.0, 0.0,
              [Pad("1", 0.0, -2.0, 2.5, 2.0, "VBAT"), Pad("2", 3.5, -2.0, 2.5, 2.0, "GND"),
               Pad("3", 0.0, 2.0, 2.5, 2.0, "+5V"), Pad("4", 3.5, 2.0, 2.5, 2.0, "GND")], "J", None,
              "wire pads for the 5 V BEC module (IN+, IN-, OUT+, OUT-)",
              pin_names={"1": "IN+", "2": "GND", "3": "OUT+", "4": "GND"})]
    tr = [([(4.75, -2.0), (5.6, -2.0)], 0.5, "GND", "F.Cu"), ([(4.75, 2.0), (5.6, 2.0)], 0.5, "GND", "F.Cu")]
    vias = [(5.6, -2.0, "GND"), (5.6, 2.0, "GND")]
    return {"fps": fps, "tracks": tr, "vias": vias, "feed": (0.0, -2.0), "out": (0.0, 2.0),
            "extent": (-1.25, -3.0, 5.9, 3.0), "netlist": None, "kind": "bec"}


# ------------------------------------------------------------------------------------------------- the layout
def _five_v_load(design: Design) -> float:
    spec = design.spec
    a = LOAD_5V_A["fc"] + LOAD_5V_A["rx"]
    if spec.gps:
        a += LOAD_5V_A["gps"]
    if spec.fpv_camera == "analog":
        a += LOAD_5V_A["camera_analog"]
    # the claw's downward camera and rangefinder run off the 5 V bus; the servo has its own UBEC
    for k in ("down_camera", "rangefinder"):
        p = design.parts.get(k)
        if p:
            a += float(p.get("i_a", 0.0))
    return round(a * MARGIN_5V, 3)


def layout_board(design: Design) -> tuple[Board, dict]:
    P = design.parts
    cells = int(P["battery"]["cells"])
    vmax = round(cells * 4.2, 2)
    singles = bool(P["esc"].get("single"))
    taps = design.spec.rotors if singles else 0
    macro = _buck_macro(vmax) if vmax <= BUCK_VIN_MAX else _bec_macro()
    info = {"cells": cells, "vbat_max": vmax, "taps": taps, "five_v_source": macro["kind"]}

    # --- width from the band row
    if taps:
        pitch, tap_w = 5.5, 3.5
        offs = [2.5 + 1.6 + 1.75 + pitch * k for k in range(math.ceil(taps / 2))]
        half = offs[-1] + tap_w / 2
        W = math.ceil(2 * half + 16)
        H = None
    else:
        W = 36.0
    cx = W / 2
    b = Board(W, 0)
    band_items_x: list[tuple[float, float]] = []        # occupied x-ranges in the GND row (feed must avoid them)

    # --- battery input and taps
    if taps:
        b.add_fp(Fp("J?", "BAT+", "SolderPad_5x4", cx, ROW_VBAT, solder_pad("VBAT", 5.0, 4.0), "J", None,
                    "battery lead +"))
        bm = b.add_fp(Fp("J?", "BAT-", "SolderPad_5x4", cx, ROW_GND, solder_pad("GND", 5.0, 4.0), "J", None,
                         "battery lead -"))
        for dx in (-1.6, 0.0, 1.6):
            b.add_via(bm.x + dx, bm.y, "GND")
        band_items_x.append((cx - 2.5, cx + 2.5))
        k = 0
        for side in (-1, 1):
            for off in offs:
                if k >= taps:
                    break
                x = cx + side * off
                k += 1
                b.add_fp(Fp("J?", f"ESC{k}+", "SolderPad_3.5x4", x, ROW_VBAT, solder_pad("VBAT", tap_w, 4.0), "J",
                            None, f"ESC {k} power +"))
                g = b.add_fp(Fp("J?", f"ESC{k}-", "SolderPad_3.5x4", x, ROW_GND, solder_pad("GND", tap_w, 4.0),
                                "J", None, f"ESC {k} power -"))
                b.add_via(g.x, g.y - 0.9, "GND")
                b.add_via(g.x, g.y + 0.9, "GND")
                band_items_x.append((x - tap_w / 2, x + tap_w / 2))
        b.mask_open.append((1.5, BAND_Y[0] + 0.5, W - 1.5, BAND_Y[1] - 0.5))
        cap_x, tvs_x = W - 6.0, W - 2.6
    else:
        vx = cx - 5.5
        b.add_fp(Fp("J?", "VIN+", "SolderPad_3x3", vx, ROW_VBAT, solder_pad("VBAT", 3.0, 3.0), "J", None,
                    "VBAT pigtail from the ESC battery pads"))
        g = b.add_fp(Fp("J?", "VIN-", "SolderPad_3x3", vx, ROW_GND, solder_pad("GND", 3.0, 3.0), "J", None,
                        "GND pigtail from the ESC battery pads"))
        b.add_via(g.x, g.y, "GND")
        band_items_x.append((vx - 1.5, vx + 1.5))
        cap_x, tvs_x = W - 6.0, 8.0
    # TVS across VBAT-GND, and on a PDB the motor bus capacitor (both chosen by power_ratings from calculators)
    pw = design.numbers["power"]
    b.add_fp(Fp("D?", pw["bus"]["tvs_part"], "D_SMB", tvs_x, 7.45, two_pad(SMB["pitch"], SMB["w"], SMB["h"], ["VBAT", "GND"], 90),
                "D", (3.6, 4.6, 2.3), "transient voltage suppressor"))
    b.add_via(tvs_x, 7.45 + SMB["pitch"] / 2 + 2.0, "GND")
    b.add_track([(tvs_x, 7.45 + SMB["pitch"] / 2), (tvs_x, 7.45 + SMB["pitch"] / 2 + 2.0)], 0.6, "GND")
    band_items_x.append((tvs_x - 1.3, tvs_x + 1.3))
    if pw["bus_cap_on_board"] and pw["bus_cap"]:
        from .power_ratings import cap_value
        b.add_fp(Fp("C?", cap_value(pw["bus_cap"]), "CP_Leads_P5", cap_x, 4.0,
                    [Pad("1", 0.0, 0.0, 2.2, 2.2, "VBAT", "thru", 1.1),
                     Pad("2", 0.0, 5.0, 2.2, 2.2, "GND", "thru", 1.1)],
                    "C", None, "low-ESR motor bus capacitor, mounted on its leads (hand-soldered)"))
        band_items_x.append((cap_x - 1.1, cap_x + 1.1))

    # --- 5 V source
    ex0, ey0, ex1, ey1 = macro["extent"]
    gnd_row_bottom = ROW_GND + 2.0 + 0.6 + 1.0
    ay = round(gnd_row_bottom - ey0 + 0.6, 3)
    fx = macro["feed"][0]
    ax = cx + 2.0 if macro["kind"] == "buck" else cx - 2.3
    y_bus = round(ay + ey1 + 1.2, 3)
    # outline and mounting holes (30.5 mm stack pattern, M3)
    if taps:
        hcy = max(gnd_row_bottom + 2.2 + STACK / 2, (y_bus + 4) / 2)
        H = math.ceil(max(hcy + STACK / 2 + 2.75, y_bus + 4))
    else:
        H = max(36.0, math.ceil(y_bus + 4))
        hcy = H / 2
    b.h = float(H)
    holes = [(round(cx + sx * STACK / 2, 3), round(hcy + sy * STACK / 2, 3)) for sx in (-1, 1) for sy in (-1, 1)]
    keep = M3_HOLE / 2 + HOLE_CLEAR + 0.8

    def blocked(x):
        """x is the macro origin: its feed must pass the GND row between pads, and its body must miss the holes."""
        f = x + fx
        if any(lo - 0.55 < f < hi + 0.55 for lo, hi in band_items_x) or f < 7 or f > W - 7:
            return True
        body = box(x + ex0, ay + ey0, x + ex1, ay + ey1)
        return x + ex0 < 7.5 or x + ex1 > W - 7.5 or any(body.distance(Point(hx, hy)) < keep for hx, hy in holes)
    for step in [0.0] + [s * 0.5 * d for s in range(1, 60) for d in (1, -1)]:
        if not blocked(ax + step):
            ax += step
            break
    else:
        raise ValueError("power board: no free place for the 5 V source")
    for fp in macro["fps"]:
        b.add_fp(fp, ax, ay)
    for pts, w, net, layer in macro["tracks"]:
        b.add_track(pts, w, net, layer, ax, ay)
    for x, y, net in macro["vias"]:
        b.add_via(x, y, net, ax, ay)
    b.add_track([(ax + fx, BAND_Y[1] - 0.6), (ax + fx, ay + macro["feed"][1])], TRACK_VBAT_FEED, "VBAT")

    # --- 5 V bus, flight-controller pads (left edge) and accessory pads (right edge)
    ya = ROW_GND + 4.4
    b.add_fp(Fp("J?", "FC", "FC_Pads_1x3", 3.0, ya,
                [Pad("1", 0, 0, 2.0, 1.6, "VBAT"), Pad("2", 0, 2.54, 2.0, 1.6, "GND"),
                 Pad("3", 0, 5.08, 2.0, 1.6, "+5V")], "J", None, "to the flight controller: VBAT sense, GND, 5 V",
                pin_names={"1": "VBAT", "2": "GND", "3": "5V"}))
    b.add_track([(3.0, ya), (3.0, BAND_Y[1] - 0.6)], 0.4, "VBAT")
    b.add_track([(3.0, ya + 2.54), (5.0, ya + 2.54)], 0.4, "GND")
    b.add_via(5.0, ya + 2.54, "GND")
    b.add_fp(Fp("J?", "5V AUX", "Aux_Pads_1x2", W - 3.0, ya,
                [Pad("1", 0, 0, 2.0, 1.6, "+5V"), Pad("2", 0, 2.54, 2.0, 1.6, "GND")], "J", None,
                "5 V for the receiver, GPS and camera", pin_names={"1": "5V", "2": "GND"}))
    b.add_track([(W - 3.0, ya + 2.54), (W - 5.0, ya + 2.54)], 0.4, "GND")
    b.add_via(W - 5.0, ya + 2.54, "GND")
    ox, oy = macro["out"]
    b.add_track([(ax + ox, ay + oy), (ax + ox, y_bus)], TRACK_5V, "+5V")
    b.add_track([(3.0, ya + 5.08), (6.0, ya + 5.08), (6.0, y_bus), (W - 6.0, y_bus), (W - 6.0, ya), (W - 3.0, ya)],
                TRACK_5V, "+5V")

    title_y = H - 1.6
    if design.spec.gripper:
        # --- servo channel: a 2 x 3 block in a strip added along the bottom edge. Row 1 takes the servo's plug
        # (S, +, -), row 2 the flight controller's signal wire and the servo UBEC's output. The servo never draws
        # from the 5 V bus above: a stalled servo would pull the flight controller's supply down.
        y0 = b.h + 1.9
        b.h = float(b.h + 7.0)
        H = b.h
        for row, (yy, who) in enumerate(((y0, "servo plug"), (y0 + 2.54, "FC signal + servo UBEC"))):
            b.add_fp(Fp("J?", "SERVO" if row == 0 else "SERVO IN", "Servo_Pads_1x3", cx - 2.54, yy,
                        [Pad("1", 0, 0, 1.7, 1.7, "SERVO_PWM"), Pad("2", 2.54, 0, 1.7, 1.7, "+5V_SERVO"),
                         Pad("3", 5.08, 0, 1.7, 1.7, "GND")], "J", None, who,
                        pin_names={"1": "S", "2": "5V", "3": "GND"}))
        b.add_track([(cx - 2.54, y0), (cx - 2.54, y0 + 2.54)], 0.4, "SERVO_PWM")
        b.add_track([(cx, y0), (cx, y0 + 2.54)], 1.0, "+5V_SERVO")
        b.add_track([(cx + 2.54, y0), (cx + 4.4, y0)], 0.6, "GND")
        b.add_via(cx + 4.4, y0, "GND")
        b.add_track([(cx + 2.54, y0 + 2.54), (cx + 4.4, y0 + 2.54)], 0.6, "GND")
        b.add_via(cx + 4.4, y0 + 2.54, "GND")
        b.texts.append(("SERVO", cx - 8.0, y0 + 1.27, 0.8))
        info["servo_header"] = True
    for i, (x, y) in enumerate(holes):
        b.fps.append(Fp(f"H{i + 1}", "M3", "MountingHole_3.2mm_M3", x, y,
                        [Pad("", 0, 0, M3_HOLE, M3_HOLE, "", "np", M3_HOLE)], "MH", None, "stack mounting hole"))
    b.zones.append(("VBAT", "F.Cu", [(1.0, BAND_Y[0]), (W - 1.0, BAND_Y[0]), (W - 1.0, BAND_Y[1]), (1.0, BAND_Y[1])]))
    b.zones.append(("GND", "B.Cu", [(0.5, 0.5), (W - 0.5, 0.5), (W - 0.5, H - 0.5), (0.5, H - 0.5)]))
    b.texts += [("BENCHWRIGHT POWER", cx, title_y, 1.0), ("5V", W - 5.6, ya - 1.6, 0.8), ("FC", 5.2, ya - 1.6, 0.8)]
    info.update(macro_kind=macro["kind"], macro_at=(ax, ay), netlist_block=macro["netlist"], holes=holes,
                five_v_bus_y=y_bus)
    _annotate(b)
    return b, info


def _annotate(b: Board) -> None:
    """'R?' -> R1, R2 ... in placement order (carrier-forge's annotate does the same on the netlist)."""
    count: dict[str, int] = {}
    for f in b.fps:
        if f.ref.endswith("?"):
            p = f.ref[:-1]
            count[p] = count.get(p, 0) + 1
            f.ref = f"{p}{count[p]}"


# -------------------------------------------------------------------------------------------- rule check (DRC)
def _items(b: Board):
    """Every copper item as (id, net, layers, shapely geometry, kind)."""
    out = []
    for f in b.fps:
        for p, x, y in f.abs_pads():
            if p.kind == "np":
                continue
            if p.kind == "thru":
                g = Point(x, y).buffer(p.w / 2, 32)
                layers = ("F.Cu", "B.Cu")
            else:
                g = box(x - p.w / 2, y - p.h / 2, x + p.w / 2, y + p.h / 2)
                layers = ("F.Cu",)
            out.append((f"{f.ref}.{p.num}", p.net, layers, g, "pad"))
    for i, t in enumerate(b.tracks):
        out.append((f"track{i}", t.net, (t.layer,), LineString(t.pts).buffer(t.w / 2, 16), "track"))
    for i, v in enumerate(b.vias):
        out.append((f"via{i}", v.net, ("F.Cu", "B.Cu"), Point(v.x, v.y).buffer(VIA_D / 2, 32), "via"))
    return out


def _holes(b: Board):
    return [Point(f.x, f.y).buffer(p.drill / 2, 32) for f in b.fps for p in f.pads if p.kind == "np"]


def fill_zones(b: Board) -> None:
    items = _items(b)
    outline = box(0, 0, b.w, b.h).buffer(-EDGE_CLEAR, join_style=2)
    holes = unary_union([h.buffer(HOLE_CLEAR) for h in _holes(b)])
    b.fills = {}
    for zi, (net, layer, pts) in enumerate(b.zones):
        area = Polygon(pts).intersection(outline)
        others = [g.buffer(ZONE_CLEAR) for _, n, layers, g, _ in items if layer in layers and n != net]
        if others:
            area = area.difference(unary_union(others))
        if not holes.is_empty:
            area = area.difference(holes)
        area = area.buffer(-0.125, join_style=2).buffer(0.125, join_style=2)     # minimum zone thickness 0.25
        same = unary_union([g for _, n, layers, g, _ in items if layer in layers and n == net] or [Point(-99, -99)])
        geoms = list(getattr(area, "geoms", [area]))
        b.fills[zi] = [g for g in geoms if g.area > 0.3 and g.intersects(same)]


def drc(b: Board) -> list[dict]:
    """Clearance, edge, hole, short and connectivity checks on the geometry that is written to the file."""
    items = _items(b)
    findings = []
    outline_in = box(0, 0, b.w, b.h).buffer(-EDGE_CLEAR + 1e-6, join_style=2)
    holes = _holes(b)
    for i in range(len(items)):
        ia, na, la, ga, _ = items[i]
        if not outline_in.contains(ga):
            findings.append({"rule": "edge", "items": [ia], "msg": f"{ia} is closer than {EDGE_CLEAR} mm to the edge"})
        for h in holes:
            if ga.distance(h) < HOLE_CLEAR - 1e-6:
                findings.append({"rule": "hole", "items": [ia], "msg": f"{ia} is within {HOLE_CLEAR} mm of a hole"})
        for j in range(i + 1, len(items)):
            ib, nb, lb, gb, _ = items[j]
            if na == nb or not set(la) & set(lb):
                continue
            d = ga.distance(gb)
            if d < CLEARANCE - 1e-6:
                findings.append({"rule": "short" if d < 1e-9 else "clearance", "items": [ia, ib],
                                 "msg": f"{ia} ({na}) and {ib} ({nb}) are {d:.3f} mm apart (min {CLEARANCE})"})
    # connectivity: union-find over items and zone fill pieces, per net
    nodes = [(iid, n, set(ls), g) for iid, n, ls, g, _ in items]
    for zi, pieces in b.fills.items():
        net, layer, _ = b.zones[zi]
        nodes += [(f"zone{zi}.{k}", net, {layer}, g) for k, g in enumerate(pieces)]
    parent = list(range(len(nodes)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for i in range(len(nodes)):
        for j in range(i + 1, len(nodes)):
            if nodes[i][1] == nodes[j][1] and nodes[i][2] & nodes[j][2] and nodes[i][3].distance(nodes[j][3]) < 1e-6:
                parent[find(i)] = find(j)
    by_net: dict[str, set] = {}
    for k, (iid, net, _, _) in enumerate(nodes):
        if iid.startswith(("track", "via", "zone")):
            continue
        by_net.setdefault(net, set()).add(find(k))
    for net, roots in sorted(by_net.items()):
        if len(roots) > 1:
            groups = {}
            for k, (iid, n, _, _) in enumerate(nodes):
                if n == net and not iid.startswith(("track", "via", "zone")):
                    groups.setdefault(find(k), []).append(iid)
            findings.append({"rule": "unconnected", "items": [g[0] for g in groups.values()],
                             "msg": f"net {net} is in {len(roots)} pieces: " +
                                    " | ".join(",".join(g) for g in groups.values())})
    return findings


# ------------------------------------------------------------------------------------------------ the netlist
def netlist_of(b: Board) -> Netlist:
    nl = Netlist()
    for f in b.fps:
        if f.kind == "MH":
            continue
        pins = f.pin_names or {p.num: "" for p in f.pads}
        nl.add(Component(f.ref, f"Benchwright:{f.name}", f.value, f.kind,
                         fields={"SrcRef": f.src} if f.src else {}, pin_names=pins))
        for p in f.pads:
            if p.net:
                nl.connect(p.net, f.ref, p.num, "Power" if p.net in ("VBAT", "GND", "+5V") else None)
    return nl


def block_matches(b: Board, block_nl: Netlist | None) -> list[str]:
    """The laid-out board must carry the carrier-forge block's nets exactly (minus its test header J1)."""
    if block_nl is None:
        return []
    src_ref = {f.src: f.ref for f in b.fps if f.src}
    want, have = {}, {}
    for n in block_nl.nets.values():
        name = n.name.replace("buck5v/", "BUCK_")
        for p in n.pins:
            src = block_nl.components[p.ref].fields["SrcRef"]
            if src.endswith(":J1"):
                continue
            want.setdefault(name, set()).add((src, p.pad))
    for f in b.fps:
        if f.src:
            for p in f.pads:
                have.setdefault(p.net, set()).add((f.src, p.num))
    probs = []
    for net, pins in want.items():
        if have.get(net, set()) & {x for x in pins} != pins:
            probs.append(f"block net {net}: layout has {sorted(have.get(net, set()))}, block {sorted(pins)}")
    del src_ref
    return probs


# ---------------------------------------------------------------------------------------------- copper sizing
def size_copper(design: Design, b: Board, info: dict, ledger: Ledger) -> dict:
    """IPC-2221 widths for the 5 V bus, the VBAT feed to the 5 V source and, on a PDB, the ESC taps."""
    out = {}
    i5 = _five_v_load(design)
    common = {"temp_rise": f"{TEMP_RISE_K} K", "copper_weight": f"{COPPER_OZ} oz/ft^2", "layer": "external"}

    def need(current):
        return ledger.calc("trace_current_ipc2221", {"current": f"{current:.3f} A", **common})["width"]
    w5 = need(i5)
    design.check("BOARD-5V-TRACE", TRACK_5V >= w5, f"5 V bus {TRACK_5V} mm wide carries {i5:.2f} A; IPC-2221 needs "
                 f"{w5:.2f} mm at {TEMP_RISE_K:.0f} K rise, {COPPER_OZ:g} oz", "board", value=TRACK_5V, limit=w5)
    i_in = design.numbers["power"]["feed"]["i_in"]          # converter_power_balance at the loaded pack voltage
    wf = need(i_in)
    design.check("BOARD-FEED-TRACE", TRACK_VBAT_FEED >= wf, f"VBAT feed {TRACK_VBAT_FEED} mm carries {i_in:.2f} A; "
                 f"needs {wf:.2f} mm", "board", value=TRACK_VBAT_FEED, limit=wf)
    out.update(i_5v_a=i5, w_5v_needed_mm=round(w5, 3), i_feed_a=round(i_in, 3), w_feed_needed_mm=round(wf, 3))
    via = ledger.calc("via_current_capacity", {"drill_diameter": f"{VIA_DRILL} mm", "plating_thickness":
                                               f"{VIA_PLATING_UM} um", "temp_rise": f"{TEMP_RISE_K} K"})
    i_via = via["current_each"]
    design.check("BOARD-VIA", i_via >= i5, f"one {VIA_DRILL} mm GND via carries {i_via:.2f} A at "
                 f"{TEMP_RISE_K:.0f} K rise; the 5 V return is {i5:.2f} A, so even a single via is enough", "board",
                 value=round(i_via, 3), limit=round(i5, 3))
    out.update(i_via_a=round(i_via, 3))
    if info["taps"]:
        band = BAND_Y[1] - BAND_Y[0]
        i_tap = design.numbers.get("i_motor_a", 20.0)
        wt = need(min(i_tap, 35.0))
        design.check("BOARD-TAP", band >= wt and i_tap <= 35, f"each ESC tap carries up to {i_tap:.1f} A; the VBAT "
                     f"band is {band:.1f} mm, IPC-2221 needs {wt:.1f} mm", "board", value=band, limit=wt)
        i_bus = design.numbers.get("i_total_a", i_tap * info["taps"]) / 2
        ok = i_bus <= 35 and band >= need(i_bus)
        design.check("BOARD-BUS", ok, f"the band carries up to {i_bus:.0f} A each side of the battery pads at full "
                     "throttle, past the 35 A end of the IPC-2221 charts; its solder mask is open so it can be "
                     "tinned thick, and full throttle is short bursts" if not ok else
                     f"bus {i_bus:.0f} A each side, within IPC-2221", "board", severity="warn", value=i_bus,
                     limit=35)
        out.update(i_tap_a=i_tap, i_bus_a=round(i_bus, 1))
    else:
        design.check("BOARD-BUS", True, "a 4-in-1 ESC takes the battery leads directly; the board only taps "
                     f"{i_in:.2f} A of VBAT", "board")
    if info["five_v_source"] == "buck":
        design.check("BOARD-VIN", info["vbat_max"] <= BUCK_VIN_MAX, f"{info['cells']}S full charge "
                     f"{info['vbat_max']} V, TPS563201 input limit {BUCK_VIN_MAX} V", "board",
                     value=info["vbat_max"], limit=BUCK_VIN_MAX)
        from ..pcb.buck_tps563201 import VREF_V, divider
        r1, r2 = divider(5.0)
        vset = ledger.calc("regulator_feedback_divider", {"topology": "fb_to_ground", "vref": f"{VREF_V} V",
                                                          "r_top": f"{r1:g} ohm", "r_bottom": f"{r2:g} ohm"})["vout"]
        design.check("BOARD-5V-SET", abs(vset - 5.0) <= 5.0 * VOUT_TOL, f"feedback divider {r1:g} / {r2:g} ohm sets "
                     f"{vset:.3f} V", "board", value=round(vset, 3), limit=5.0)
        out.update(v_5v_set=round(vset, 3))
        design.check("BOARD-5V-CURRENT", i5 <= 2.0, f"5 V load {i5:.2f} A (with {MARGIN_5V:g}x margin) against the "
                     "2 A the block is set for", "board", value=i5, limit=2.0)
    return out


# --------------------------------------------------------------------------------------------- KiCad writer
_NS = uuid.UUID("0c6f5c0e-5d0f-4c1b-9e0b-2b3c8d1e7a55")
OX, OY = 100.0, 80.0        # where the board sits on the KiCad page


def _u(*parts) -> Q:
    return Q(str(uuid.uuid5(_NS, "|".join(str(p) for p in parts))))


def _r(v: float) -> float:
    return round(float(v), 4)


LAYERS = [(0, "F.Cu", "signal"), (31, "B.Cu", "signal"), (32, "B.Adhes", "user", "B.Adhesive"),
          (33, "F.Adhes", "user", "F.Adhesive"), (34, "B.Paste", "user"), (35, "F.Paste", "user"),
          (36, "B.SilkS", "user", "B.Silkscreen"), (37, "F.SilkS", "user", "F.Silkscreen"), (38, "B.Mask", "user"),
          (39, "F.Mask", "user"), (40, "Dwgs.User", "user", "User.Drawings"), (41, "Cmts.User", "user", "User.Comments"),
          (42, "Eco1.User", "user", "User.Eco1"), (43, "Eco2.User", "user", "User.Eco2"), (44, "Edge.Cuts", "user"),
          (45, "Margin", "user"), (46, "B.CrtYd", "user", "B.Courtyard"), (47, "F.CrtYd", "user", "F.Courtyard"),
          (48, "B.Fab", "user"), (49, "F.Fab", "user")]


def _font(size=1.0):
    return ["effects", ["font", ["size", size, size], ["thickness", round(size * 0.15, 3)]]]


def to_kicad(b: Board, title: str) -> str:
    nets = [""] + b.nets()
    nid = {n: i for i, n in enumerate(nets)}
    tree: list = ["kicad_pcb", ["version", 20240108], ["generator", Q("benchwright")], ["generator_version", Q("0.1")],
                  ["general", ["thickness", THICKNESS], ["legacy_teardrops", "no"]], ["paper", Q("A4")],
                  ["title_block", ["title", Q(title)], ["company", Q("Benchwright (generated)")]],
                  ["layers", *[[l[0], Q(l[1]), *[Q(x) if i else x for i, x in enumerate(l[2:])]] for l in LAYERS]],
                  ["setup", ["pad_to_mask_clearance", 0], ["allow_soldermask_bridges_in_footprints", "no"]]]
    tree += [["net", i, Q(n)] for i, n in enumerate(nets)]
    for f in b.fps:
        xs = [p.x - p.w / 2 for p in f.pads] + [p.x + p.w / 2 for p in f.pads]
        ys = [p.y - p.h / 2 for p in f.pads] + [p.y + p.h / 2 for p in f.pads]
        if f.body:
            xs += [-f.body[0] / 2, f.body[0] / 2]
            ys += [-f.body[1] / 2, f.body[1] / 2]
        x0, x1, y0, y1 = min(xs) - 0.25, max(xs) + 0.25, min(ys) - 0.25, max(ys) + 0.25
        smd = all(p.kind == "smd" for p in f.pads)
        fp = ["footprint", Q(f"Benchwright:{f.name}"), ["layer", Q("F.Cu")], ["uuid", _u("fp", f.ref)],
              ["at", _r(f.x + OX), _r(f.y + OY)],
              ["descr", Q(f.desc or f.name)],
              ["property", Q("Reference"), Q(f.ref), ["at", 0, _r(y0 - 0.8), 0], ["layer", Q("F.SilkS")],
               ["uuid", _u("ref", f.ref)], _font(0.8)],
              ["property", Q("Value"), Q(f.value), ["at", 0, _r(y1 + 0.8), 0], ["layer", Q("F.Fab")],
               ["uuid", _u("val", f.ref)], _font(0.8)],
              ["attr", "smd" if smd else ("exclude_from_pos_files" if f.kind == "MH" else "through_hole")]]
        fp.append(["fp_rect", ["start", _r(x0), _r(y0)], ["end", _r(x1), _r(y1)],
                   ["stroke", ["width", 0.05], ["type", "default"]], ["fill", "none"], ["layer", Q("F.CrtYd")],
                   ["uuid", _u("crt", f.ref)]])
        for k, p in enumerate(f.pads):
            net = [["net", nid[p.net], Q(p.net)]] if p.net else []
            if p.kind == "np":
                fp.append(["pad", Q(""), "np_thru_hole", "circle", ["at", 0, 0], ["size", p.w, p.w], ["drill", p.drill],
                           ["layers", Q("*.Cu"), Q("*.Mask")], ["uuid", _u("pad", f.ref, k)]])
            elif p.kind == "thru":
                fp.append(["pad", Q(p.num), "thru_hole", "circle", ["at", _r(p.x), _r(p.y)], ["size", p.w, p.w],
                           ["drill", p.drill], ["layers", Q("*.Cu"), Q("*.Mask")], *net, ["uuid", _u("pad", f.ref, k)]])
            else:
                fp.append(["pad", Q(p.num), "smd", "roundrect", ["at", _r(p.x), _r(p.y)], ["size", _r(p.w), _r(p.h)],
                           ["layers", Q("F.Cu"), Q("F.Paste"), Q("F.Mask")], ["roundrect_rratio", 0.15], *net,
                           ["uuid", _u("pad", f.ref, k)]])
        tree.append(fp)
    tree.append(["gr_rect", ["start", OX, OY], ["end", _r(OX + b.w), _r(OY + b.h)],
                 ["stroke", ["width", 0.1], ["type", "default"]], ["fill", "none"], ["layer", Q("Edge.Cuts")],
                 ["uuid", _u("edge")]])
    for k, (x0, y0, x1, y1) in enumerate(b.mask_open):
        tree.append(["gr_rect", ["start", _r(OX + x0), _r(OY + y0)], ["end", _r(OX + x1), _r(OY + y1)],
                     ["stroke", ["width", 0.05], ["type", "default"]], ["fill", "solid"], ["layer", Q("F.Mask")],
                     ["uuid", _u("mask", k)]])
    for k, (txt, x, y, s) in enumerate(b.texts):
        tree.append(["gr_text", Q(txt), ["at", _r(OX + x), _r(OY + y), 0], ["layer", Q("F.SilkS")],
                     ["uuid", _u("txt", k)], _font(s)])
    for k, t in enumerate(b.tracks):
        for s, (p0, p1) in enumerate(zip(t.pts, t.pts[1:])):
            tree.append(["segment", ["start", _r(OX + p0[0]), _r(OY + p0[1])], ["end", _r(OX + p1[0]), _r(OY + p1[1])],
                         ["width", t.w], ["layer", Q(t.layer)], ["net", nid[t.net]], ["uuid", _u("seg", k, s)]])
    for k, v in enumerate(b.vias):
        tree.append(["via", ["at", _r(OX + v.x), _r(OY + v.y)], ["size", VIA_D], ["drill", VIA_DRILL],
                     ["layers", Q("F.Cu"), Q("B.Cu")], ["net", nid[v.net]], ["uuid", _u("via", k)]])
    for zi, (net, layer, pts) in enumerate(b.zones):
        z = ["zone", ["net", nid[net]], ["net_name", Q(net)], ["layer", Q(layer)], ["uuid", _u("zone", zi)],
             ["hatch", "edge", 0.5], ["connect_pads", "yes", ["clearance", ZONE_CLEAR]], ["min_thickness", 0.25],
             ["filled_areas_thickness", "no"], ["fill", "yes", ["thermal_gap", 0.5], ["thermal_bridge_width", 0.5]],
             ["polygon", ["pts", *[["xy", _r(OX + x), _r(OY + y)] for x, y in pts]]]]
        for g in b.fills.get(zi, []):
            if g.interiors:      # KiCad filled polygons are simple outlines; holed pieces are left for KiCad
                continue
            z.append(["filled_polygon", ["layer", Q(layer)],
                      ["pts", *[["xy", _r(OX + x), _r(OY + y)] for x, y in list(g.exterior.coords)[:-1]]]])
        tree.append(z)
    return sexpr.dumps(tree) + "\n"


# ---------------------------------------------------------------------------------------------- 3D and pictures
def board_solid(b: Board):
    """The board as a CadQuery solid, centred on its own middle, components as boxes. Frame: x right, y up."""
    import cadquery as cq
    solid = cq.Workplane("XY").box(b.w, b.h, THICKNESS, centered=(True, True, False))
    holes = [(f.x - b.w / 2, b.h / 2 - f.y) for f in b.fps if f.kind == "MH"]
    solid = solid.faces(">Z").workplane().pushPoints(holes).hole(M3_HOLE)
    for f in b.fps:
        if f.body:
            w, h, z = f.body
            solid = solid.union(cq.Workplane("XY").box(w, h, z, centered=(True, True, False))
                                .translate((f.x - b.w / 2, b.h / 2 - f.y, THICKNESS)))
    return solid


def draw_board(b: Board, path: Path, title: str = "") -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, Rectangle
    from matplotlib.patches import Polygon as MplPoly
    fig, ax = plt.subplots(figsize=(6.4, 6.4 * b.h / b.w + 0.6), dpi=200)
    fig.patch.set_facecolor("#14161a")
    ax.set_facecolor("#14161a")
    ax.add_patch(Rectangle((0, 0), b.w, b.h, color="#163a2c", zorder=0))
    for zi, pieces in b.fills.items():
        col = "#c46a2b" if b.zones[zi][1] == "F.Cu" else "#2b5d8a"
        alpha = 0.55 if b.zones[zi][1] == "F.Cu" else 0.35
        for g in pieces:
            ax.add_patch(MplPoly(list(g.exterior.coords), closed=True, color=col, alpha=alpha, lw=0,
                                 zorder=1 if b.zones[zi][1] == "B.Cu" else 2))
    for t in b.tracks:
        xs, ys = zip(*t.pts)
        col = "#e0893f" if t.layer == "F.Cu" else "#4f8fd0"
        ax.plot(xs, ys, color=col, lw=t.w * 72 / 25.4 * fig.dpi / 100 * 0.55, solid_capstyle="round", zorder=3)
    for f in b.fps:
        for p, x, y in f.abs_pads():
            if p.kind == "np":
                ax.add_patch(Circle((x, y), p.drill / 2, color="#0b0c0e", zorder=6))
            elif p.kind == "thru":
                ax.add_patch(Circle((x, y), p.w / 2, color="#e7c66b", zorder=5))
                ax.add_patch(Circle((x, y), p.drill / 2, color="#0b0c0e", zorder=6))
            else:
                ax.add_patch(Rectangle((x - p.w / 2, y - p.h / 2), p.w, p.h, color="#e7c66b", zorder=5))
        if f.body and f.kind in ("U", "L", "D"):
            w, h, _ = f.body
            ax.add_patch(Rectangle((f.x - w / 2, f.y - h / 2), w, h, fill=False, ec="#f2f2f2", lw=0.6, zorder=7))
        if f.kind == "J":
            ax.text(f.x, f.y, f.value, color="#101010", ha="center", va="center", fontsize=4.2, zorder=8,
                    fontweight="bold")
    for v in b.vias:
        ax.add_patch(Circle((v.x, v.y), VIA_D / 2, color="#d9d9d9", zorder=6))
        ax.add_patch(Circle((v.x, v.y), VIA_DRILL / 2, color="#0b0c0e", zorder=7))
    for txt, x, y, s in b.texts:
        ax.text(x, y, txt, color="#f0f0f0", ha="center", va="center", fontsize=4.5 * s, zorder=8)
    ax.set_xlim(-1, b.w + 1)
    ax.set_ylim(b.h + 1, -1)
    ax.set_aspect("equal")
    ax.axis("off")
    if title:
        ax.set_title(title, color="#f0f0f0", fontsize=8)
    fig.tight_layout()
    fig.savefig(path, facecolor=fig.get_facecolor())
    plt.close(fig)
    return path


# ------------------------------------------------------------------------------------------------- the stage
def design_board(design: Design, ledger: Ledger, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    from . import power_ratings as PR
    PR.rate(design, ledger)
    b, info = layout_board(design)
    copper = size_copper(design, b, info, ledger)
    fill_zones(b)
    findings = drc(b)
    nl = netlist_of(b)
    erc = check_electrical(nl, rails=("GND", "VBAT", "+5V") + (("+5V_SERVO",) if design.spec.gripper else ()))
    block_probs = block_matches(b, info["netlist_block"])
    errs = [f for f in findings]
    design.check("BOARD-DRC", not errs, "board rule check clean (clearance, edge, holes, zone fill, connectivity)"
                 if not errs else f"{len(errs)} board rule violations: " + "; ".join(f["msg"] for f in errs[:4]),
                 "board", value=len(errs), limit=0)
    design.check("BOARD-ERC", erc.ok(), "carrier-forge electrical check clean" if erc.ok() else
                 "; ".join(f.message for f in erc.errors()[:4]), "board")
    if info["netlist_block"] is not None:
        design.check("BOARD-BLOCK", not block_probs, "layout carries carrier-forge's TPS563201 block nets exactly"
                     if not block_probs else "; ".join(block_probs[:3]), "board")
    stem = "power_board"
    title = f"Benchwright power board, {info['cells']}S, " + \
            ("PDB with %d ESC taps" % info["taps"] if info["taps"] else "5 V carrier for a 4-in-1 stack")
    pcb = out_dir / f"{stem}.kicad_pcb"
    pcb.write_text(to_kicad(b, title), encoding="utf-8")
    sexpr.parse(pcb.read_text(encoding="utf-8"))          # the file must read back
    net_json = {"nets": {n.name: sorted(f"{p.ref}.{p.pad}" for p in n.pins) for n in nl.sorted_nets()},
                "components": {k: {"value": c.value, "footprint": c.footprint, "src": c.fields.get("SrcRef", "")}
                               for k, c in sorted(nl.components.items())}}
    (out_dir / f"{stem}.net.json").write_text(json.dumps(net_json, indent=1), encoding="utf-8")
    png = draw_board(b, out_dir / f"{stem}.png")
    files = {"kicad_pcb": str(pcb), "netlist": str(out_dir / f"{stem}.net.json"), "png": str(png)}
    try:
        import cadquery as cq
        solid = board_solid(b)
        cq.exporters.export(solid, str(out_dir / f"{stem}.step"))
        files["step"] = str(out_dir / f"{stem}.step")
    except Exception as e:       # CAD extra not installed: the board is still complete without its 3D model
        ledger.emit("note", msg=f"board STEP skipped: {e}")
    # pads in the drone frame for the harness (board centred on the stack, board +x = drone +x, board +y = drone -y)
    z = design.layout.get("z_bottom_plate", 0.0) + 3.0 + 3.0           # bottom plate, 3 mm nylon spacer
    pads = {}
    hcy_ = sum(h[1] for h in info["holes"]) / len(info["holes"])        # the stack's centre on the board
    for f in b.fps:
        if f.kind == "J":
            for p, x, y in f.abs_pads():
                label = f.value if len(f.pads) == 1 else f"{f.value}:{f.pin_names.get(p.num, p.num)}"
                pads[label] = [round(x - b.w / 2, 2), round(hcy_ - y, 2), z + THICKNESS]
    mass = b.w * b.h * THICKNESS / 1000 * FR4_DENSITY + 8.96 * b.w * b.h * 0.07 * 2 * 0.6 / 1000 + 1.5
    board_center_dy = round(b.h / 2 - hcy_, 2)           # board centre's offset from the stack centre (drone -y)
    board = {"kind": "pdb" if info["taps"] else "carrier", "center_dy_mm": board_center_dy, "size_mm": [b.w, b.h, THICKNESS], "cells": info["cells"],
             "five_v_source": info["five_v_source"], "taps": info["taps"], "copper": copper,
             "drc": findings, "erc": erc.to_json(), "nets": len(nl.nets), "parts": len(nl.components),
             "pads_drone_mm": pads, "z_mm": z, "mass_g": round(mass, 1), "files": files, "title": title,
             "buck_reference": BUCK_REF if info["five_v_source"] == "buck" else None}
    design.board = board
    design.layout["board"] = {"x": 0.0, "y": 0.0, "z": z, "size": [b.w, b.h, THICKNESS]}
    design.files.update({f"board_{k}": v for k, v in files.items()})
    fit = max(b.w, b.h) / 2 <= design.layout.get("core_half_mm", 99)
    design.check("BOARD-FIT", fit, f"board {b.w:g} x {b.h:g} mm inside the {2 * design.layout.get('core_half_mm', 0):.0f}"
                 " mm centre plate" if fit else f"board {b.w:g} x {b.h:g} mm is larger than the centre plate", "board")
    ledger.emit("board", size=[b.w, b.h], board_kind=board["kind"], five_v=info["five_v_source"], drc=len(findings),
                erc_errors=len(erc.errors()), png=str(png))
    design._board_obj = b      # kept for renders in this process; not serialised
    return board


def add_bom(design: Design) -> None:
    bd = design.board
    if not bd:
        return
    cells = bd["cells"]
    add = design.bom.append
    if bd.get("kind") == "bought":
        u = design.numbers["power"]["five_v"]
        add(BomLine("bec", f"{u['name']} (feeds the 5 V rail; input soldered to the ESC battery pads)", 1, u["price"],
                    u["mass_g"], u["source"], "buy"))
        pw = design.numbers["power"]
        bus = pw["bus"]
        from . import sourcing as SO
        add(BomLine("tvs", f"TVS diode {bus['tvs_part']} (SMB), soldered across the ESC battery pads, band to +: "
                    f"stand-off {bus['tvs_v_r']:g} V above the {pw['v_full']:g} V full-charge pack, clamps at "
                    f"{bus['tvs_v_c']:g} V", 1, SO.TVS_PRICE, 0.1, "catalog (typical)", "buy"))
        return
    from . import sourcing as SO
    add(BomLine("pcb", f"power board PCB {bd['size_mm'][0]:g}x{bd['size_mm'][1]:g} mm, 2 layers, 2 oz, 1.6 mm",
                1, SO.PCB_PRICE, bd["mass_g"], "fab estimate (typical): minimum order of 5 at 2 oz copper, "
                "before shipping", "fab"))
    pw = design.numbers["power"]
    bus = pw["bus"]
    add(BomLine("tvs", f"TVS diode {bus['tvs_part']} (SMB): stand-off {bus['tvs_v_r']:g} V above the "
                f"{pw['v_full']:g} V full-charge pack, clamps at {bus['tvs_v_c']:g} V", 1, 0.3, 0.1,
                "catalog (typical)", "board"))
    cap = pw["bus_cap"]
    if pw["bus_cap_on_board"] and cap:
        add(BomLine("cap_bulk", f"{cap['name']}, on its leads", 1, cap["price"], cap["mass_g"], cap["source"],
                    "board"))
    if bd["five_v_source"] == "buck":
        for ref, name, price in (("U_buck", "TI TPS563201DDCR buck (SOT-23-6)", 0.6),
                                 ("L_buck", "2.2 uH inductor, Bourns SRN6045TA", 0.4),
                                 ("C_buck", "capacitors 10 uF, 2x 22 uF 0805 (25 V), 100 nF 0402", 0.2),
                                 ("R_buck", "resistors 0402 1%: divider and EN pull-up", 0.05)):
            add(BomLine(ref, name, 1, price, 0.1, "carrier-forge block (datasheet values UNVERIFIED offline)", "board"))
    else:
        u = pw["five_v"]
        add(BomLine("bec", f"{u['name']} (feeds the 5 V rail)", 1, u["price"], u["mass_g"], u["source"], "board"))
