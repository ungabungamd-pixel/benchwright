"""Stage 4: the housing. The model picks the layout and features from a short list; code draws the geometry in
CadQuery from the chosen parts' real dimensions (small models do not write reliable CAD, bench/roles/roles.md).

Every printed part is sized by a rule or an engcalc check (wall thickness from the nozzle, a frame section from
beam bending at the load it carries) and exported as STEP and STL. Bought parts are placed as boxes of their
published size, so the review can check clearances and interference against them.

Shapes: enclosure (any electronics), y_fork (slingshot frame), turntable (platter on the enclosure lid),
camera_tower, rail_ends (belt slider ends and carriage), radiation_shield, scale_platform, wall_bracket, hopper,
chassis_plate, generic.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import cadquery as cq
import yaml

from . import stock as K

FASTENERS = yaml.safe_load((Path(__file__).resolve().parents[3] / "cadforge" / "tables" / "fasteners.yaml")
                           .read_text(encoding="utf-8"))
WALL = 2.4                  # 5 perimeters at 0.45 mm line width, rounded up
FLOOR = 2.4
CLEAR = 2.0                 # board to wall
WIRE_HEADROOM = 14.0        # Dupont jumpers stand about 14 mm above a header
STANDOFF_H = 5.0
BED = (220.0, 220.0, 250.0)
G = 9.80665

LAYOUT_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["material", "lid", "ports_face", "mount", "vents"],
    "properties": {"material": {"type": "string", "enum": ["pla", "petg", "asa"]},
                   "lid": {"type": "string", "enum": ["screws", "snap"]},
                   "ports_face": {"type": "string", "enum": ["back", "front", "left", "right"]},
                   "mount": {"type": "string", "enum": ["feet", "wall", "none"]},
                   "vents": {"type": "boolean"}}}
LAYOUT_SYSTEM = ("You pick the layout of a 3D-printed enclosure for a DIY build. Answer only JSON. material: pla for "
                 "indoor use, petg or asa outdoors or in sun. lid: screws or snap. ports_face: which side the USB and "
                 "cable openings face. mount: feet on a table, wall, or none. vents: true if the parts need air "
                 "(sensors that read room air, a motor driver that warms).")


def _ins(size="M3"):
    return FASTENERS[size]["insert"]


def _clr(size="M3"):
    return FASTENERS[size]["clr"]["medium"]


def _part(ctx, name, title, wp, sub, material, qty=1, step=1, color="#ff8a1f", pos=(0, 0, 0), rot=0.0, **dims):
    return {"name": name, "title": title, "shape": wp, "sub": sub, "material": material, "qty": qty, "step": step,
            "color": color, "pos": pos, "rot": rot, "kind": "print", **dims}


def _bought(name, dims, pos, sub, color="#3b4252", step=1, rot=0.0, line=None):
    return {"name": name, "dims": dims, "pos": pos, "sub": sub, "color": color, "step": step, "rot": rot,
            "kind": "bought", "line": line}


def lift_layout(sub: dict) -> list[dict]:
    """The flying build's bought parts where they sit, from what is known: the propellers' swept discs at the bought
    diameter, on the frame's stated wheelbase (else the minimum the tip-clearance calculator gave), each motor from the
    stator size in its name, the flight stack from its stated hole spacing, and the battery from its stated size.
    A part with nothing stated to draw it from is left out. These are placed for the drawing and the vision review;
    the propeller clearance itself is checked by power_motors.rotor_tip_clearance."""
    import re
    from ...picker import Listing
    from ...picker import extract as X
    n = sub["numbers"]
    d = float(n["propeller_in"]) * 25.4

    def spec(role, key):
        line = next((p for p in sub["parts"] if p["role"] == role), None)
        lst = ((line or {}).get("record") or {}).get("pick", {}).get("listing") if line else None
        if not lst:
            return None, line, ""
        return (X.number(X.read(Listing.from_dict(lst)).get(key)) or [None])[0], line, lst.get("title", "")

    wb, frame, _ = spec("frame", "wheelbase_mm")
    wb = wb or n.get("min_wheelbase_mm")
    if not wb:
        return []
    out = []
    r = wb / 2 / math.sqrt(2)
    mount, esc, _ = spec("speed controller", "mount_mm")
    stack = (mount + 6.0) if mount else 36.0
    _, motor, mtitle = spec("motor", "kv")
    # the stator size in the motor's name: "2207" in "X2207S" or "2207-1750KV" (diameter 22 mm, height 7 mm)
    m = re.search(r"(?<![\d.])([1-4]\d)(0[4-9]|[1-3]\d)(?:\.\d)?(?![\d.]|\s*(?:mah|kv|mm|g)\b)", mtitle or "", re.I)
    for i, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        x, y = sx * r, sy * r
        out.append(_bought(f"arm {i + 1}", (wb / 2 - stack / 2, 8.0, 4.0), ((x / 2), (y / 2), 0.0), sub["name"],
                           "#2e3440", 1, math.degrees(math.atan2(y, x)), frame) | {"layout": True})
        mh = 0.0
        if m:
            md, mh = float(m.group(1)) + 6.0, float(m.group(2))
            out.append(_bought(f"motor {i + 1}", (md, md, mh), (x, y, 4.0), sub["name"], "#9aa3ad", 2, 0, motor)
                       | {"layout": True, "round": True})
        out.append(_bought(f"propeller {i + 1}", (d, d, 1.5), (x, y, 4.0 + mh + 2.0), sub["name"], "#88c0d0", 3, 0,
                           None) | {"layout": True, "round": True, "alpha": 0.35})
    out.append(_bought("flight stack", (stack, stack, 12.0), (0.0, 0.0, 0.0), sub["name"], "#3b4252", 1, 0, esc)
               | {"layout": True})
    bd, bat, _ = spec("flight battery", "dims_mm")
    line = bat
    dims = None
    if bd and line:
        lst = line["record"]["pick"]["listing"]
        v = X.read(Listing.from_dict(lst)).get("dims_mm")
        dims = v.v if isinstance(v.v, list) and len(v.v) >= 3 else None
    if not dims and line and isinstance(line.get("mass_g"), (int, float)) and line["mass_g"] > 0:
        # no size stated: drawn from its weight at a LiPo pack's typical 1.8 g/cm^3, in the common 2 : 1 : 1 shape
        vol = line["mass_g"] / 1.8 * 1000.0
        w = (vol / 2.0) ** (1 / 3)
        dims = [2 * w, w, w]
    if dims and line:
        L_, W_, H_ = sorted(dims, reverse=True)[:3]
        out.append(_bought("flight battery", (L_, W_, H_), (0.0, 0.0, 12.0), sub["name"], "#bf616a", 2, 0, line)
                   | {"layout": True})
    return out


# ------------------------------------------------------------------------------------------------ material checks
def material_props(ctx, mat: str) -> dict:
    fil = K.filaments()
    key = mat if mat in fil else "petg"
    eng = fil.get(key, fil["petg"])["engcalc"]
    r = ctx.calc("materials.filament_properties", {"material": eng}) or {}
    return {"key": key, "engcalc": eng, "price_per_kg": fil.get(key, fil["petg"])["price_per_kg"],
            "density": r.get("density"), "E": r.get("tensile_modulus_xy"), "sxy": r.get("tensile_strength_xy"),
            "sz": r.get("tensile_strength_z"), "heat": r.get("heat_resistance")}


def size_section(ctx, name: str, moment_nm: float, width_mm: float, mat: dict, sf: float, t_min=4.0, t_max=40.0,
                 strength="sxy") -> tuple[float, dict]:
    """Smallest thickness (0.5 mm steps) of a width_mm-wide rectangular section whose bending stress at moment_nm
    stays under strength / sf; checked through engcalc's section and bending calculators."""
    allow = (mat[strength] or 30) / sf
    t = t_min
    last = None
    while t <= t_max:
        sec = ctx.calc("mechanics_solids.section_rectangle", {"width": f"{width_mm} mm", "height": f"{t} mm"})
        if sec:
            bs = ctx.calc("mechanics_solids.bending_stress", {"moment": f"{moment_nm} N*m",
                                                              "section_modulus": f"{sec['s_x']} m^3"})
            sigma = (bs or {}).get("stress", 1e12) / 1e6 if (bs or {}).get("stress", 0) > 1e4 else (bs or {}).get("stress", 1e12)
            last = {"thickness_mm": t, "stress_mpa": round(sigma, 3), "allow_mpa": round(allow, 3),
                    "strength_mpa": mat[strength], "sf": sf, "width_mm": width_mm, "moment_nm": round(moment_nm, 4)}
            if sigma <= allow:
                ctx.design.check(f"STRUCT-{name.upper()[:16]}", True,
                                 f"{name}: {width_mm:g} x {t:g} mm section, {sigma:.1f} MPa at {moment_nm:.2f} N*m "
                                 f"against {allow:.1f} MPa ({mat[strength]:g} MPa / {sf:g})", "housing")
                return t, last
        t += 0.5
    ctx.design.check(f"STRUCT-{name.upper()[:16]}", False,
                     f"{name}: no thickness up to {t_max:g} mm keeps {moment_nm:.2f} N*m under {allow:.1f} MPa",
                     "housing")
    return t_max, last or {}


# ------------------------------------------------------------------------------------------------ enclosure
def _pack(items: list[dict], max_w: float) -> list[tuple[dict, float, float]]:
    """Shelf packing of board footprints (long side along x), row by row. Returns (item, x, y) of each lower-left."""
    rows, x, y, row_h, out = [], 0.0, 0.0, 0.0, []
    for it in sorted(items, key=lambda i: -(i["dims_mm"][0] * i["dims_mm"][1])):
        L, W = max(it["dims_mm"][:2]), min(it["dims_mm"][:2])
        if x > 0 and x + L > max_w:
            x, y, row_h = 0.0, y + row_h + 4.0, 0.0
        out.append((it, x, y, L, W))
        x += L + 4.0
        row_h = max(row_h, W)
    return out


def enclosure(ctx, subs, layout: dict, lid_items: list[dict], wall_items: list[dict], extra_h: float = 0.0,
              min_inner=(0.0, 0.0), name="enclosure", color="#2d9cdb", lid_holes=None, top_load=None):
    inside = [p for s in subs for p in s["inside"] if p.get("dims_mm") and all(
        isinstance(x, (int, float)) for x in p["dims_mm"][:2])]
    unsized = sorted({p["name"] for s in subs for p in s["inside"] if p not in inside})
    for n in unsized:
        ctx.design.check(f"REV-SIZE-{n.upper()[:18]}", False, f"{n}: no page gave its size, so the box was drawn "
                         "without it; measure the board and place it by hand", "housing", severity="warn")
    for p in inside:                                  # a listing that gives length and width but not height
        if len(p["dims_mm"]) < 3 or p["dims_mm"][2] is None:
            ctx.design.check(f"REV-HEIGHT-{p['name'].upper()[:16]}", False, f"{p['name']}: its listing gives "
                             f"{p['dims_mm'][0]:g} x {p['dims_mm'][1]:g} mm but no height; the box allows 10 mm for it: "
                             "check it fits under the lid", "housing", severity="warn")
    seen, uniq = set(), []
    for p in inside:                                  # one box per bought part, even if two sub-assemblies list it
        key = (p["id"], p["role"])
        if key not in seen:
            seen.add(key)
            uniq += [p] * int(max(1, p["qty"] if p["qty"] <= 4 and float(p["qty"]).is_integer() else 1))
    inside = uniq
    area = sum(p["dims_mm"][0] * p["dims_mm"][1] for p in inside) or 1000
    max_w = max(70.0, math.sqrt(area) * 1.5, min_inner[0] - 2 * CLEAR, max((max(p["dims_mm"][:2]) for p in inside),
                                                                           default=0))
    packed = _pack(inside, max_w)
    ins0 = _ins()
    corner = 2 * (ins0["hole"] / 2 + ins0["min_wall"] + 0.4) + 1.0      # the lid-screw bosses sit in the corners
    inner_l = max([x + L for _, x, _, L, _ in packed] + [min_inner[0] - 2 * CLEAR - 2 * corner]) + 2 * CLEAR + 2 * corner
    inner_w = max([y + W for _, _, y, _, W in packed] + [min_inner[1] - 2 * CLEAR]) + 2 * CLEAR
    # a box with nothing measured to hold still gets room for its lid-screw bosses and a board
    inner_l, inner_w = max(inner_l, 2 * corner + 40.0), max(inner_w, 2 * corner + 20.0)
    tallest = max([(p["dims_mm"][2] or 10) + (STANDOFF_H if p.get("mount_holes") else 0) for p, *_ in packed] + [10])
    inner_h = tallest + WIRE_HEADROOM + extra_h
    L, W, H = inner_l + 2 * WALL, inner_w + 2 * WALL, inner_h + FLOOR
    box = cq.Workplane("XY").box(L, W, H, centered=(True, True, False)).edges("|Z").fillet(3.0)
    cav = cq.Workplane("XY").box(inner_l, inner_w, inner_h + 1, centered=(True, True, False)).translate((0, 0, FLOOR))
    box = box.cut(cav)
    ins = _ins()
    boss_r = ins["hole"] / 2 + ins["min_wall"] + 0.4
    corners = [(sx * (inner_l / 2 - boss_r), sy * (inner_w / 2 - boss_r)) for sx in (-1, 1) for sy in (-1, 1)]
    for cx, cy in corners:                                         # lid screw bosses with heat-set insert holes
        boss = cq.Workplane("XY").circle(boss_r).extrude(inner_h).translate((cx, cy, FLOOR))
        boss = boss.cut(cq.Workplane("XY").circle(ins["hole"] / 2).extrude(ins["L_std"] + 1)
                        .translate((cx, cy, FLOOR + inner_h - ins["L_std"] - 1)))
        box = box.union(boss)
    placed, standoffs = [], []
    x0, y0 = -inner_l / 2 + CLEAR + corner, -inner_w / 2 + CLEAR
    for p, x, y, l, w in packed:
        z = FLOOR + (STANDOFF_H if p.get("mount_holes") else 0)
        cx, cy = x0 + x + l / 2, y0 + y + w / 2
        rot = 0 if p["dims_mm"][0] >= p["dims_mm"][1] else 90
        placed.append(_bought(p["name"], (l, w, p["dims_mm"][2] or 10), (cx, cy, z), p.get("sub", ""),
                              "#1f8f4e" if p["family"] in ("controller", "sbc") else "#3b4252", 3, 0, p))
        mh = p.get("mount_holes") or {}
        pts = mh.get("at_mm") or []
        if pts:
            dims = p["dims_mm"]
            d_h = mh.get("d_mm") or 3.2
            # the largest metric screw in cadforge's fastener table that passes through the board's hole
            fit = [k for k in FASTENERS if k.startswith("M") and isinstance(FASTENERS[k], dict)
                   and FASTENERS[k].get("d") and FASTENERS[k]["d"] <= d_h - 0.15]
            if not fit:
                standoffs.append({"part": p["name"], "at": None, "board_hole_mm": d_h, "pilot_mm": None, "screw": None,
                                  "note": "holes smaller than any screw in the table: sits on foam tape"})
                pts = []
            sz = max(fit, key=lambda k: FASTENERS[k]["d"]) if fit else None
            for hx, hy in pts:
                if rot == 90:
                    hx, hy = hy, dims[0] - hx
                px, py = x0 + x + hx, y0 + y + hy
                hole = FASTENERS[sz].get("tap", 2.5)
                so = (cq.Workplane("XY").circle(max(2.8, d_h / 2 + 1.6)).extrude(STANDOFF_H)
                      .cut(cq.Workplane("XY").circle(hole / 2).extrude(STANDOFF_H)).translate((px, py, FLOOR)))
                box = box.union(so)
                standoffs.append({"part": p["name"], "at": (px, py), "board_hole_mm": d_h, "pilot_mm": hole,
                                  "screw": sz})
    # openings in the walls: USB on the ports face, a cable hole per outside device
    face = layout.get("ports_face", "back")
    fx = {"left": (-L / 2, 0, 90), "right": (L / 2, 0, 90), "front": (0, -W / 2, 0), "back": (0, W / 2, 0)}[face]
    openings = []
    ctrl = next(((p, cx, cy, z) for p, cx, cy, z in [(pl["line"], pl["pos"][0], pl["pos"][1], pl["pos"][2])
                                                    for pl in placed] if p and p["family"] in ("controller", "sbc")),
                None)
    if ctrl:
        _, cx, cy, z = ctrl
        ux = cx if face in ("front", "back") else fx[0]
        uy = cy if face in ("left", "right") else fx[1]
        cut = cq.Workplane("XY").box(14 if face in ("front", "back") else WALL * 4,
                                     WALL * 4 if face in ("front", "back") else 14, 9).translate((ux, uy, z + 4))
        box = box.cut(cut)
        openings.append({"what": "USB", "face": face, "size_mm": (14, 9)})
    span = (inner_l if face in ("front", "back") else inner_w) / 2 - corner - 6.0   # keep clear of the bosses
    for i, w in enumerate(wall_items):
        off = (-1) ** i * min(12 + 10 * (i // 2), max(span, 0.0))
        hx = off if face in ("front", "back") else fx[0]
        hy = off if face in ("left", "right") else fx[1]
        hole = (cq.Workplane("XZ" if face in ("front", "back") else "YZ").circle(w.get("d", 7) / 2)
                .extrude(WALL * 4, both=True).translate((hx, hy, FLOOR + inner_h * 0.6)))
        box = box.cut(hole)
        openings.append({"what": w["what"], "face": face, "d_mm": w.get("d", 7)})
    if layout.get("vents"):
        # slots 3 mm wide with at least 2 walls' width of plastic between them, across the middle of the wall
        slot_w, pitch = 3.0, 3.0 + 2 * WALL
        n = max(1, min(5, int((inner_w - 2 * corner) // pitch)))
        for i in range(n):
            y = (i - (n - 1) / 2) * pitch
            slot = cq.Workplane("XY").box(WALL * 4, slot_w, inner_h * 0.35).translate((-L / 2, y, FLOOR + inner_h * 0.35))
            box = box.cut(slot)
            box = box.cut(slot.translate((L, 0, 0)))
        openings.append({"what": "vent slots", "face": "left and right"})
    if layout.get("mount") == "wall":
        for sx in (-1, 1):
            tab = (cq.Workplane("XY").box(16, 14, 4).translate((sx * (L / 2 + 6), 0, 2))
                   .cut(cq.Workplane("XY").circle(_clr("M4") / 2).extrude(4).translate((sx * (L / 2 + 8), 0, 0))))
            box = box.union(tab)
    # lid
    lid_t = 2.4 if not top_load else 3.2
    lid = cq.Workplane("XY").box(L, W, lid_t, centered=(True, True, False)).edges("|Z").fillet(3.0)
    lip = (cq.Workplane("XY").rect(inner_l - 0.6, inner_w - 0.6).rect(inner_l - 0.6 - 2 * 2.0, inner_w - 0.6 - 2 * 2.0)
           .extrude(3.0).translate((0, 0, -3.0)))
    lip = lip.cut(cq.Workplane("XY").box(2 * boss_r + 1, 2 * boss_r + 1, 3.0, centered=(True, True, False))
                  .translate((0, 0, -3.0)))
    for cx, cy in corners:
        lid = lid.cut(cq.Workplane("XY").circle(_clr() / 2).extrude(lid_t).translate((cx, cy, 0)))
        lip = lip.cut(cq.Workplane("XY").box(2 * boss_r + 1.2, 2 * boss_r + 1.2, 3.0, centered=(True, True, False))
                      .translate((cx, cy, -3.0)))
    lid = lid.union(lip)
    for li in lid_items:
        x, y = li.get("at", (0, 0))
        if li["type"] == "window":
            lid = lid.cut(cq.Workplane("XY").box(li["w"], li["h"], 20).translate((x, y, 0)))
        elif li["type"] == "hole":
            lid = lid.cut(cq.Workplane("XY").circle(li["d"] / 2).extrude(20, both=True).translate((x, y, 0)))
        elif li["type"] == "bolt_circle":
            for k in range(li["n"]):
                a = 2 * math.pi * k / li["n"] + li.get("phase", 0)
                lid = lid.cut(cq.Workplane("XY").circle(li["d"] / 2).extrude(20, both=True)
                              .translate((x + li["r"] * math.cos(a), y + li["r"] * math.sin(a), 0)))
        elif li["type"] == "pocket":
            lid = lid.cut(cq.Workplane("XY").circle(li["d"] / 2).extrude(li["depth"]).translate((x, y, lid_t - li["depth"])))
        elif li["type"] == "bearing_boss":            # a ring on the lid that holds the bearing's outer race
            ring = (cq.Workplane("XY").circle(li["d"] / 2 + WALL).circle(li["d"] / 2).extrude(li["h"])
                    .translate((x, y, lid_t)))
            lid = lid.union(ring)
    if lid_holes:
        for (x, y, d) in lid_holes:
            lid = lid.cut(cq.Workplane("XY").circle(d / 2).extrude(20, both=True).translate((x, y, 0)))
    mat = layout["material"]
    parts = [_part(ctx, name + "_box", "printed enclosure box", box, "enclosure", mat, step=2, color=color,
                   inner_mm=(round(inner_l, 1), round(inner_w, 1), round(inner_h, 1)), outer_mm=(round(L, 1), round(W, 1),
                                                                                                round(H, 1)),
                   wall_mm=WALL, floor_mm=FLOOR, openings=openings, standoffs=standoffs,
                   insert=f"M3 heat-set insert, {ins['hole']} mm hole, {ins['L_std']} mm deep"),
             _part(ctx, name + "_lid", "printed enclosure lid", lid, "enclosure", mat, step=6, color="#56ccf2",
                   pos=(0, 0, H), lid_t_mm=lid_t, screw_clearance_mm=_clr())]
    return parts, placed, {"L": L, "W": W, "H": H, "inner": (inner_l, inner_w, inner_h), "corners": corners,
                           "lid_t": lid_t}


# ------------------------------------------------------------------------------------------------ y fork (slingshot)
def y_fork(ctx, sub_l, sub_s, mat):
    n = sub_l["numbers"]
    F = n.get("force_per_band_n", 60.0)
    band_w = next((K.spec(p["record"], "width_mm") for p in sub_l["parts"] if p["role"] == "elastic bands"), 20) or 20
    sf = ctx.assume("fork_sf", 3.0, "1", "safety factor on the frame: a fork that breaks at full draw throws the "
                                         "bands at the face")
    arm_h = ctx.assume("fork_arm_mm", 55.0, "mm", "fork arm length from the crotch to the band slot")
    gap = ctx.assume("fork_gap_mm", 80.0, "mm", "inside width between the fork tips: clears the pouch and the shot "
                                                "with room for an off-centre release")
    handle_l = ctx.assume("handle_len_mm", 100.0, "mm", "grip length for a full hand (adult hand breadth is "
                                                       "about 80 to 95 mm)")
    arm_w = max(14.0, band_w * 0.75)
    # the bands pull back, out of the frame's plane: each arm bends about its in-plane width
    t_arm, a_rec = size_section(ctx, "fork arm", F * arm_h / 1000, arm_w, mat, sf, t_min=8, t_max=30)
    grip_m = 2 * F * (arm_h + 25 + handle_l * 0.3) / 1000
    handle_w = ctx.assume("handle_width_mm", 28.0, "mm", "grip width (front to back of the handle)")
    t_h, h_rec = size_section(ctx, "handle", grip_m, handle_w, mat, sf, t_min=12, t_max=34)
    t = max(t_arm, t_h)
    half = gap / 2 + arm_w / 2
    pts = [(-handle_w / 2, 0), (handle_w / 2, 0), (handle_w / 2, handle_l), (half + arm_w / 2, handle_l + 25 + arm_h),
           (half - arm_w / 2, handle_l + 25 + arm_h + 6), (0, handle_l + 30), (-(half - arm_w / 2), handle_l + 25 + arm_h + 6),
           (-(half + arm_w / 2), handle_l + 25 + arm_h), (-handle_w / 2, handle_l)]
    body = cq.Workplane("XY").polyline(pts).close().extrude(t)
    body = body.edges("|Z").fillet(4.0)
    for sx in (-1, 1):                                # band slots through each tip, a wrap groove round the tip
        tip = (sx * half, handle_l + 25 + arm_h - 2)
        slot = cq.Workplane("XY").box(band_w + 1.0, 3.0, t + 2).translate((tip[0], tip[1] - 10, t / 2))
        body = body.cut(slot)
        groove = cq.Workplane("XY").box(arm_w + 6, 2.0, t + 2).translate((tip[0], tip[1] + 1, t / 2))
        body = body.cut(groove.translate((0, 0, 0)).intersect(
            cq.Workplane("XY").box(arm_w + 6, 2.0, 1.2).translate((tip[0], tip[1] + 1, t - 0.6)))) if False else body
    body = body.cut(cq.Workplane("XY").circle(3.0).extrude(t).translate((0, 12, 0)))      # lanyard hole
    try:
        body = body.edges("not |Z").fillet(min(2.0, t / 5))
    except Exception:
        pass
    dims = {"thickness_mm": t, "arm_w_mm": arm_w, "gap_mm": gap, "handle_w_mm": handle_w, "handle_len_mm": handle_l,
            "arm_len_mm": arm_h, "slot_w_mm": band_w + 1.0, "band_w_mm": band_w, "sections": [a_rec, h_rec]}
    return [_part(ctx, "frame", "printed slingshot frame (print flat, 100 % infill)", body, sub_s["name"], mat["key"],
                  step=1, color="#ff6b2c", **dims)]


# ------------------------------------------------------------------------------------------------ turntable parts
SLIP = 0.15                                            # FDM slip fit per side (cadforge profile 0.10-0.20)


def _hub_in_bore(bearing, shaft_d: float) -> bool:
    """The platter's hub drops into a small bearing's bore only when it keeps 3 printed lines (1.35 mm) round the
    motor shaft. A bearing whose bore is too tight for that is one the selection fails; the platter is then drawn on
    a hub round the shaft alone, through a clearance hole in the lid."""
    if bearing is None or K.spec(bearing["record"], "od_mm", 22) > 30:
        return False
    bore = K.spec(bearing["record"], "bore_mm", 8)
    return (bore - 2 * SLIP - (shaft_d + 2 * SLIP)) / 2 >= 1.35


def turntable(ctx, rot_sub, mat_key, lid_z):
    """The platter. On a small bearing the platter's hub drops into the bearing's bore and its shoulder rests on the
    inner race, so the bearing carries the weight and the motor shaft (inside the hub) only turns it."""
    n = rot_sub["numbers"]
    D = n.get("platter_mm", 150)
    motor = next((p for p in rot_sub["parts"] if p["role"] == "motor"), None)
    bearing = next((p for p in rot_sub["parts"] if p["role"] == "bearing"), None)
    shaft_d = K.spec(motor["record"], "shaft_d_mm", 5) if motor else 5
    flat = K.spec(motor["record"], "shaft_flat_mm") if motor else None
    bore_b = K.spec(bearing["record"], "bore_mm", 8) if bearing else None
    bw = K.spec(bearing["record"], "width_mm", 7) if bearing else 0
    slip = SLIP
    small = _hub_in_bore(bearing, shaft_d)
    plat = cq.Workplane("XY").circle(D / 2).extrude(4.0)
    plat = plat.faces(">Z").workplane().circle(D / 2 - 6).cutBlind(-1.0)                  # rim keeps the object on
    hub_d = (bore_b - 2 * slip) if small else shaft_d + 2 * 3.2
    hub_l = bw if small else 10.0
    hub = cq.Workplane("XY").circle(hub_d / 2).extrude(hub_l).translate((0, 0, -hub_l))
    bore = cq.Workplane("XY").circle(shaft_d / 2 + slip).extrude(hub_l).translate((0, 0, -hub_l))  # stops at the
    if flat:                                                                                      # platter's underside
        bore = bore.intersect(cq.Workplane("XY").box(shaft_d + 0.4, flat + 2 * slip, hub_l)
                              .translate((0, 0, -hub_l / 2)))
    plat = plat.union(hub).cut(bore)
    z = lid_z + (bw + 0.6 if small else 8.0)
    return [_part(ctx, "platter", f"printed turntable platter, {D:g} mm", plat, rot_sub["name"], mat_key, step=7,
                  color="#f2b134", pos=(0, 0, z), diameter_mm=D, bore_mm=shaft_d + 2 * slip, hub_d_mm=round(hub_d, 2),
                  bearing_bore_mm=bore_b)]


def camera_tower(ctx, img_sub, base: dict, mat_key, platter_top_z):
    n = img_sub["numbers"]
    dist = n.get("distance_mm", 200)
    obj = n.get("object_mm", 100)
    cam = next((p for p in img_sub["parts"] if p["role"] == "camera module"), None)
    cam_z = platter_top_z + obj / 2
    col_h = cam_z + 20
    t = 6.0
    reach = max(dist - base["W"] / 2, 45.0)
    foot = cq.Workplane("XY").box(50, 40, t, centered=(True, False, False))
    arm = cq.Workplane("XY").box(30, reach, t, centered=(True, False, False))
    col = cq.Workplane("XY").box(30, t, col_h, centered=(True, True, False)).translate((0, reach, 0))
    plate = cq.Workplane("XY").box(40, t, 40, centered=(True, True, True)).translate((0, reach - t, cam_z))
    holes = (cam or {}).get("mount_holes") or {}
    tower = foot.union(arm).union(col).union(plate)
    for hx, hy in (holes.get("at_mm") or [])[:4]:
        dims = cam["dims_mm"] or (25, 24, 9)
        tower = tower.cut(cq.Workplane("XZ").circle((holes.get("d_mm") or 2.2) / 2).extrude(t * 3, both=True)
                          .translate((hx - dims[0] / 2, reach - t, cam_z + hy - dims[1] / 2)))
    for sx in (-1, 1):
        tower = tower.cut(cq.Workplane("XY").circle(_clr() / 2).extrude(t).translate((sx * 15, 10, 0)))
    y_off = -(base["W"] / 2) - reach - 4         # the tower sits in front of the base, column at the camera distance
    tower_m = tower.rotate((0, 0, 0), (0, 0, 1), 180)
    parts = [_part(ctx, "camera_tower", "printed camera arm and column", tower_m, img_sub["name"], mat_key, step=8,
                   color="#9b51e0", pos=(0, -base["W"] / 2 - 1.0, 0), distance_mm=round(base["W"] / 2 + 1 + reach - t, 1),
                   camera_height_mm=round(cam_z, 1), reach_mm=round(reach, 1))]
    placed = []
    if cam:
        d = cam["dims_mm"] or (25, 24, 9)
        placed.append(_bought(cam["name"], (d[0], d[2] or 9, d[1]),
                              (0, -base["W"] / 2 - 1.0 - reach + 1.5 * t + (d[2] or 9) / 2 + 0.5, cam_z - d[1] / 2),
                              img_sub["name"], "#ff8a1f", 8, 0, cam))
    return parts, placed


# ------------------------------------------------------------------------------------------------ slider ends
def rail_ends(ctx, lin_sub, mat_key, sub_name=None):
    n = lin_sub["numbers"]
    rl = n.get("rail_len_mm", 600)
    motor = next((p for p in lin_sub["parts"] if p["role"] == "motor"), None)
    spacing = K.spec(motor["record"], "mount_hole_spacing_mm", 31.0) if motor else 31.0
    t = 8.0
    plate_h = 60.0
    def end(with_motor: bool):
        p = cq.Workplane("XY").box(60, t, plate_h, centered=(True, True, False))
        p = p.cut(cq.Workplane("XZ").circle(_clr("M5") / 2).extrude(t, both=True).translate((0, 0, 30)))   # rail bolt
        if with_motor:
            p = p.union(cq.Workplane("XY").box(48, t, 48, centered=(True, True, False)).translate((0, 0, plate_h)))
            for sx in (-1, 1):
                for sz in (-1, 1):
                    p = p.cut(cq.Workplane("XZ").circle(_clr() / 2).extrude(t, both=True)
                              .translate((sx * spacing / 2, 0, plate_h + 24 + sz * spacing / 2)))
            p = p.cut(cq.Workplane("XZ").circle(11.5).extrude(t, both=True).translate((0, 0, plate_h + 24)))
        else:
            p = p.cut(cq.Workplane("XZ").circle(_clr("M5") / 2).extrude(t, both=True).translate((0, 0, plate_h - 12)))
        for sx in (-1, 1):                                  # feet holes for a tripod plate or table screws
            p = p.union(cq.Workplane("XY").box(20, 30, 5, centered=(True, True, False)).translate((sx * 30, 0, 0)))
        p = p.cut(cq.Workplane("XY").circle(_ins("M3")["hole"] / 2).extrude(5).translate((0, 0, 0)))
        return p
    carriage = cq.Workplane("XY").box(80, 70, 6, centered=(True, True, False))
    for sx in (-1, 1):
        for sy in (-1, 1):
            carriage = carriage.cut(cq.Workplane("XY").circle(_clr("M5") / 2).extrude(6).translate((sx * 30, sy * 19.95, 0)))
    carriage = carriage.cut(cq.Workplane("XY").circle(6.6 / 2).extrude(6))                        # 1/4-20 through
    for sx in (-1, 1):
        carriage = carriage.cut(cq.Workplane("XY").box(10, 7, 6).translate((sx * 25, 0, 3)))       # belt clamps
    # the motor sits on the plate's top, a cantilever from its feet: span to the motor's centre, the 48 mm motor pad
    carries = {"sub": lin_sub["name"], "role": "motor", "case": "cantilever_tip_mass", "length_mm": plate_h + 24,
               "width_mm": 48.0, "thickness_mm": t}
    return [_part(ctx, "motor_end", "printed motor end plate", end(True), sub_name or lin_sub["name"], mat_key, step=2,
                  color="#2d9cdb", pos=(-rl / 2 - t / 2, 0, 0), rot=90.0, motor_hole_spacing_mm=spacing,
                  carries=carries),
            _part(ctx, "idler_end", "printed idler end plate", end(False), sub_name or lin_sub["name"], mat_key, step=2,
                  color="#2d9cdb", pos=(rl / 2 + t / 2, 0, 0), rot=90.0),
            _part(ctx, "carriage", "printed carriage plate with 1/4-20 camera hole", carriage, sub_name or lin_sub["name"],
                  mat_key, step=4, color="#ff8a1f", pos=(0, 0, 30 + 10 + 12), wheel_spacing_mm=39.9)], \
        [_bought("2020 V-slot rail", (rl, 20, 20), (0, 0, 20), lin_sub["name"], "#9aa3ad", 1)]


# ------------------------------------------------------------------------------------------------ radiation shield
def radiation_shield(ctx, sub, mat_key):
    D, n_pl, gap, t = 100.0, 6, 12.0, 2.4
    ctx.assume("shield_plates", n_pl, "1", "a stack of six white plates 12 mm apart shades the sensor and lets "
                                           "air through (the pattern of commercial multi-plate shields)")
    r_in, drop = 20.0, 6.0
    shape = None
    for i in range(n_pl):
        r0 = r_in if i else 0.0                       # the top plate is closed, the others open in the middle
        prof = (cq.Workplane("XZ").polyline([(r0, 0), (D / 2 - 14, 0), (D / 2, -drop), (D / 2, -drop - t),
                                             (D / 2 - 14 - 0.8, -t), (r0, -t)]).close())
        plate = prof.revolve(360, (0, 0, 0), (0, 1, 0)).translate((0, 0, i * gap + t + drop))
        shape = plate if shape is None else shape.union(plate)
    for a_ in (0, 120, 240):
        x, y = (D / 2 - 22) * math.cos(math.radians(a_)), (D / 2 - 22) * math.sin(math.radians(a_))
        post = cq.Workplane("XY").circle(4.0).extrude(n_pl * gap).translate((x, y, 0))
        shape = shape.union(post.cut(cq.Workplane("XY").circle(1.6).extrude(n_pl * gap).translate((x, y, 0))))
    shape = shape.union(cq.Workplane("XY").box(20, 50, 5, centered=(True, False, False))
                        .translate((0, D / 2 - 14, (n_pl - 1) * gap + drop)))
    return [_part(ctx, "radiation_shield", "printed multi-plate radiation shield (print in white)", shape, sub["name"],
                  mat_key, step=5, color="#f2f2f2", pos=(0, 0, 0), plates=n_pl, plate_gap_mm=gap, diameter_mm=D)]


# ------------------------------------------------------------------------------------------------ scale platform
def scale_platform(ctx, w_sub, sub, mat):
    cell = next((p for p in w_sub["parts"] if p["role"] == "load cell"), None)
    dims = (cell or {}).get("dims_mm") or [80, 12.7, 12.7]
    holes = ((cell or {}).get("mount_holes") or {})
    hd = holes.get("d_mm") or 4.2
    size = ctx.assume("platform_mm", 180.0, "mm", "a 180 mm square pan fits a mixing bowl")
    cap = w_sub["numbers"].get("capacity_kg", 5)
    # the pan is a plate on a short arm off the cell's free end: worst case the load at the pan's corner
    plate_t, rec = size_section(ctx, "pan", cap * G * 1.5 * (size / 2) / 1000 / 2, size, mat, 3.0, t_min=4, t_max=12)
    pan = cq.Workplane("XY").box(size, size, plate_t, centered=(True, True, False)).edges("|Z").fillet(6)
    spacer = cq.Workplane("XY").box(dims[1] + 6, 30, 6, centered=(True, True, False))
    sx = dims[0] / 2 - 10
    pan = pan.union(spacer.translate((0, 0, -6)).translate((0, 0, 0)).translate((sx - dims[0] / 2 + 10, 0, 0))
                    if False else spacer.translate((sx / 2, 0, -6)))
    base = cq.Workplane("XY").box(size, size, 4, centered=(True, True, False)).edges("|Z").fillet(6)
    base = base.union(cq.Workplane("XY").box(dims[1] + 6, 30, 6, centered=(True, True, False)).translate((-sx / 2, 0, 4)))
    pts = holes.get("at_mm") or []
    ctx.design.check("REV-CELL-HOLES", bool(pts), f"{(cell or {}).get('name', 'load cell')}: "
                     + (f"{len(pts)} published holes drawn into the base and pan" if pts else
                        "no page gives its hole positions, so the base and pan are drawn without holes: mark them from "
                        "the cell and drill"), "housing", severity="warn")
    for hx, _ in pts[:2]:
        base = base.cut(cq.Workplane("XY").circle(hd / 2 + 0.2).extrude(10).translate((-dims[0] / 2 + hx, 0, 0)))
    for hx, _ in pts[2:4]:
        pan = pan.cut(cq.Workplane("XY").circle(hd / 2 + 0.2).extrude(20, both=True).translate((-dims[0] / 2 + hx, 0, 0)))
    for x in (-1, 1):
        for y in (-1, 1):
            base = base.cut(cq.Workplane("XY").circle(5).extrude(1.0).translate((x * (size / 2 - 15), y * (size / 2 - 15), 0)))
    z_cell = 4 + 6
    return ([_part(ctx, "scale_base", "printed scale base", base, sub["name"], mat["key"], step=1, color="#2d9cdb",
                   size_mm=size), _part(ctx, "scale_pan", "printed weighing pan", pan, sub["name"], mat["key"], step=5,
                                        color="#f2b134", pos=(0, 0, z_cell + (dims[2] or 12.7) + 6), size_mm=size,
                                        thickness_mm=plate_t)],
            [_bought((cell or {}).get("name", "load cell"), (dims[0], dims[1], dims[2] or 12.7), (0, 0, z_cell),
                     w_sub["name"], "#c0c0c0", 2, 0, cell)])


# ------------------------------------------------------------------------------------------------ wall bracket
def wall_bracket(ctx, sub, mat):
    load = ctx.spec.value("load_kg") or ctx.assume("bracket_load_kg", 5, "kg", "no load in the request")
    dyn = ctx.assume("bracket_dynamic_factor", 2.0, "1", "hanging a bike or bag drops it onto the hook: twice the "
                                                         "static load")
    reach = ctx.assume("hook_reach_mm", 60.0 if load < 8 else 70.0, "mm", "the hook holds the load this far from the "
                                                                          "wall (a bike wheel's rim and tyre fit)")
    creep = ctx.assume("sustained_load_factor", 0.5, "1", "a load left hanging for months creeps a printed plastic; "
                                                          "the hook is sized to half the short-term strength")
    F = load * G * dyn
    w = ctx.assume("bracket_width_mm", 40.0, "mm", "bracket width")
    sf = ctx.assume("bracket_sf", 2.5, "1", "safety factor on the printed hook")
    t, rec = size_section(ctx, "hook arm", F * reach / 1000, w, mat, sf / creep, t_min=6, t_max=40)
    plate_h = max(120.0, 2.2 * reach + 2 * t)
    plate = cq.Workplane("XY").box(w, 8, plate_h, centered=(True, False, False))
    arm_z = plate_h - t - 10
    arm = cq.Workplane("XY").box(w, reach + t, t, centered=(True, False, False)).translate((0, 8, arm_z))
    lip = cq.Workplane("XY").box(w, t, 25, centered=(True, False, False)).translate((0, 8 + reach, arm_z))
    g = min(reach * 0.7, arm_z - 30)
    gus = (cq.Workplane("YZ").polyline([(8, arm_z), (8 + g, arm_z), (8, arm_z - g)]).close()
           .extrude(min(w, 10)).translate((-min(w, 10) / 2, 0, 0)))
    body = plate.union(arm).union(lip).union(gus)
    hd = 4.5
    z_top, z_bot = arm_z - g - 12, 15.0
    for z in (z_bot, z_top):
        body = body.cut(cq.Workplane("XZ").circle(hd / 2).extrude(-20).translate((0, 0, z)))
        body = body.cut(cq.Workplane("XZ").circle(4.5).extrude(-3).translate((0, 5.01, z)))
    # the bracket tips about its bottom edge: the top screw takes the moment, the bottom one the shear
    pull = F * (reach + 8) / (z_top)
    return [_part(ctx, "bracket", "printed wall hook (print on its side)", body, sub["name"], mat["key"], step=1,
                  color="#ff6b2c", reach_mm=reach, thickness_mm=t, width_mm=w, plate_h_mm=plate_h, load_n=F,
                  screw_hole_mm=hd, top_screw_lever_mm=round(z_top, 1),
                  screw_grip_mm=8 - 3)], pull          # the screw passes 5 mm of plate under its 3 mm counterbore


def hopper(ctx, rot_sub, sub, mat_key):
    D = 110.0
    h = cq.Workplane("XY").circle(D / 2).workplane(offset=120).circle(D / 2 + 20).loft()
    h = h.cut(cq.Workplane("XY").circle(D / 2 - 2.4).workplane(offset=120).circle(D / 2 + 20 - 2.4).loft())
    h = h.union(cq.Workplane("XY").circle(D / 2).circle(25).extrude(2.4))
    return [_part(ctx, "hopper", "printed food hopper", h, sub["name"], mat_key, step=5, color="#f2b134",
                  pos=(0, 0, 60), diameter_mm=D)]


def stand(ctx, sub, mat, subs):
    """A base and a column carrying the top part (a lamp's LEDs, a sensor, a phone): the base is sized so the
    stand does not tip over when the top is pushed sideways (engcalc tip_over_stability)."""
    top = next((p for s in subs for p in s["parts"] if p.get("family") in ("led", "camera", "sensor", "display")
                and p not in s["inside"]), None)
    h = ctx.assume("stand_height_mm", 200.0, "mm", "column height (fits a 250 mm-tall print bed)")
    col_d = 24.0
    base_d = 90.0
    head_kg = ((top or {}).get("mass_g") or 30) / 1000
    while base_d <= 200:
        base_kg = math.pi * (base_d / 2000) ** 2 * 0.008 * (mat["density"] or 1240) * 0.5
        cg = (head_kg * h + base_kg * 4) / (head_kg + base_kg)
        r = ctx.calc("dynamics_vibration.tip_over_stability", {"cg_height": f"{cg / 1000} m",
                                                               "edge_distance": f"{base_d / 2000} m"})
        if r and r.get("tip_angle", 0) >= 20:
            break
        base_d += 10
    ctx.design.check("STRUCT-STAND-TIP", base_d <= 200, f"stand: a {base_d:g} mm base tips at "
                     f"{(r or {}).get('tip_angle', 0):.0f} deg (needs 20 deg, a knock on the desk)", "housing")
    body = cq.Workplane("XY").circle(base_d / 2).extrude(8.0)
    body = body.union(cq.Workplane("XY").circle(col_d / 2).circle(col_d / 2 - 3).extrude(h).translate((0, 0, 8)))
    body = body.union(cq.Workplane("XY").box(60, 60, 4, centered=(True, True, False)).translate((0, 0, 8 + h)))
    body = body.cut(cq.Workplane("XY").circle(4).extrude(20, both=True).translate((0, 0, 8 + h)))     # cable hole
    body = body.cut(cq.Workplane("XZ").circle(4).extrude(20, both=True).translate((0, 0, 14)))
    return [_part(ctx, "stand", "printed stand: base, column and top plate", body, sub["name"], mat["key"], step=1,
                  color="#2d9cdb", base_mm=base_d, height_mm=h)]


def chassis_plate(ctx, sub, mat_key, subs):
    plate = cq.Workplane("XY").box(160, 120, 3, centered=(True, True, False)).edges("|Z").fillet(6)
    drive = next((s for s in subs if s["block"] == "wheel_drive"), None)
    carries = ({"sub": drive["name"], "role": "gearmotors", "count": 2, "case": "simply_supported_center_mass",
                "length_mm": 160.0, "width_mm": 120.0, "thickness_mm": 3.0} if drive else None)
    return [_part(ctx, "chassis", "printed chassis plate", plate, sub["name"], mat_key, step=1, color="#2d9cdb",
                  **({"carries": carries} if carries else {}))]


def generic(ctx, sub, mat_key):
    plate = cq.Workplane("XY").box(120, 80, 4, centered=(True, True, False)).edges("|Z").fillet(4)
    return [_part(ctx, "frame", "printed base plate", plate, sub["name"], mat_key, step=1, color="#2d9cdb")]


# ------------------------------------------------------------------------------------------------ the stage
def choose_layout(ctx, llm, subs) -> dict:
    s = ctx.spec
    rule = {"material": "petg" if s.has("outdoor") else "pla", "lid": "screws", "ports_face": "back",
            "mount": "wall" if s.has("wall") else "feet",
            "vents": any(x["block"] == "sensing" for x in subs) and not s.has("outdoor")}
    src = {k: "rules" for k in rule}
    if llm is not None:
        ctx_txt = ("Project: " + s.request + "\nParts inside: " + ", ".join(p["name"] for x in subs for p in x["inside"])
                   + "\nOutdoor: " + ("yes" if s.has("outdoor") else "no"))
        m = llm.ask_json("mechanical", LAYOUT_SYSTEM, ctx_txt, LAYOUT_SCHEMA, name="housing_layout")
        if isinstance(m, dict):
            for k, v in m.items():
                if k not in rule or v == rule[k]:
                    if k in rule:
                        src[k] = "model (agrees with the rules)"
                    continue
                if k == "material" and s.has("outdoor") and v == "pla":
                    ctx.ledger.emit("note", msg="the model picked PLA for an outdoor build; PLA softens near 55 degC in "
                                                "sun, so the rules' PETG is kept")
                    continue
                if k == "mount" and v == "wall" and not s.has("wall"):
                    ctx.ledger.emit("note", msg="the model asked for wall mounting the request has no words for; kept "
                                                + rule[k])
                    continue
                rule[k], src[k] = v, "model"
    ctx.ledger.emit("layout", layout=rule, source=src)
    return {**rule, "_source": src}


def build(ctx, subs: list[dict], llm, out: Path) -> dict:
    """Draw every printed part and place the bought ones. Returns {"parts": [...], "placed": [...], "layout": ...}."""
    layout = choose_layout(ctx, llm, subs)
    mat = material_props(ctx, layout["material"])
    by = {s["block"]: s for s in subs}
    parts, placed = [], []
    info = {"layout": layout, "material": mat}
    has_enc = "enclosure" in by
    rot = by.get("rotary_axis")
    lid_items, wall_items = [], []
    for s in subs:                                   # anything outside the box gets a cable hole
        for p in s["parts"]:
            if p.get("family") in ("sensor", "load_cell", "motor_stepper", "camera", "led", "pump", "fan", "servo",
                                   "motor_dc_gear") and p not in s["inside"] and s["block"] != "rotary_axis":
                wall_items.append({"what": f"cable: {p['name']}", "d": 7})
    disp = by.get("display")
    btn = by.get("user_input")
    min_inner = (0.0, 0.0)
    extra_h = 0.0
    if disp:
        dp = next((p for p in disp["parts"] if p.get("dims_mm")), None)
        if dp:
            aa = K.spec(dp["record"], "active_area_mm") or [dp["dims_mm"][0] * 0.8, dp["dims_mm"][1] * 0.5]
            lid_items.append({"type": "window", "w": aa[0] + 1, "h": aa[1] + 1, "at": (-15, 0)})
            min_inner = (max(min_inner[0], dp["dims_mm"][0] + 60), max(min_inner[1], dp["dims_mm"][1] + 20))
    if btn:
        for i in range(int(btn["params"].get("qty", 1))):
            lid_items.append({"type": "hole", "d": 7.0, "at": (25 + 14 * i, 0)})
    if rot and has_enc:
        mrec = next((p for p in rot["parts"] if p["role"] == "motor"), None)
        brec = next((p for p in rot["parts"] if p["role"] == "bearing"), None)
        shaft_d = K.spec(mrec["record"], "shaft_d_mm", 5) if mrec else 5
        in_bore = _hub_in_bore(brec, shaft_d)
        # the platter's hub goes into a small bearing's bore, or (no bearing it fits) passes the lid round the shaft
        lid_items.append({"type": "hole", "d": (K.spec(brec["record"], "bore_mm", 8) + 3) if in_bore else
                          shaft_d + 2 * 3.2 + 1.0, "at": (0, 0)})
        if mrec:
            mh = mrec.get("mount_holes") or {}
            sp = K.spec(mrec["record"], "mount_hole_spacing_mm") or 35.0
            lid_items.append({"type": "hole", "d": (mh.get("d_mm") or 4.2), "at": (-sp / 2, -8)})
            lid_items.append({"type": "hole", "d": (mh.get("d_mm") or 4.2), "at": (sp / 2, -8)})
        if in_bore:
            lid_items.append({"type": "bearing_boss", "d": K.spec(brec["record"], "od_mm", 22) + 0.1,
                              "h": K.spec(brec["record"], "width_mm", 7), "at": (0, 0)})
        elif brec and K.spec(brec["record"], "od_mm", 22) > 30:
            lid_items.append({"type": "bolt_circle", "n": 4, "r": K.spec(brec["record"], "od_mm", 100) / 2 - 6,
                              "d": _clr(), "at": (0, 0)})
        D = rot["numbers"].get("platter_mm", 150)
        ring = K.spec(brec["record"], "od_mm", 22) if brec else 0
        min_inner = (max(min_inner[0], D * 0.7, ring + 4), max(min_inner[1], D * 0.7, ring + 4))
        extra_h = 10.0
        if mrec and mrec.get("dims_mm"):
            md = mrec["dims_mm"]
            placed.append(_bought(mrec["name"], (md[0], md[1], md[2] or 19), (0, 8, 0), rot["name"], "#9aa3ad", 4, 0, mrec))
    if has_enc:
        ep, eplaced, base = enclosure(ctx, subs, layout, lid_items, wall_items, extra_h, min_inner,
                                      top_load=bool(rot))
        if rot:
            for pl in placed:
                if pl["name"] == next((p["name"] for p in rot["parts"] if p["role"] == "motor"), None):
                    pl["pos"] = (0, 8, base["H"] - (pl["dims"][2]) - 1.0)
        parts += ep
        placed += eplaced
        info["base"] = base
        lid = next((p for p in ep if p["name"].endswith("_lid")), None)
        box = next((p for p in ep if p["name"].endswith("_box")), None)
        if rot and lid and box and any(p["role"] == "motor" for p in rot["parts"]):
            # the turntable motor hangs from the middle of the lid, which is screwed down at its corners
            lid["carries"] = {"sub": rot["name"], "role": "motor", "case": "simply_supported_center_mass",
                              "length_mm": box["inner_mm"][0], "width_mm": box["outer_mm"][1],
                              "thickness_mm": lid.get("lid_t_mm", 2.4)}
        if rot:
            parts += turntable(ctx, rot, mat["key"], base["H"] + base["lid_t"])
            brec = next((p for p in rot["parts"] if p["role"] == "bearing"), None)
            mrec = next((p for p in rot["parts"] if p["role"] == "motor"), None)
            if brec and (K.spec(brec["record"], "od_mm", 22) > 30 or
                         _hub_in_bore(brec, K.spec(mrec["record"], "shaft_d_mm", 5) if mrec else 5)):
                od = K.spec(brec["record"], "od_mm", 22)
                bd = (od, od, K.spec(brec["record"], "width_mm", 7))
                b = _bought(brec["name"], bd, (0, 0, base["H"] + base["lid_t"]), rot["name"], "#c0c0c0", 7, 0, brec)
                b["ring"] = (od, K.spec(brec["record"], "bore_mm", 8), od > 30)
                placed.append(b)
    enc_n = len(parts)
    enc_placed_n = len(placed)
    # printed mechanisms (mechanisms.py): what holds each servo or gear motor and what it moves
    mech = [s for s in subs if (s["block"] in ("positioner", "arm", "grip")
                                and any("servo" in p["role"] for p in s["parts"]))
            or (s["block"] in ("conveyor", "blinds") and any("motor" in p["role"] and "driver" not in p["role"]
                                                              for p in s["parts"]))
            or (s["block"] == "sensing" and re.search(r"\bwind ?speed\b|\banemometer\b|\bhow (?:windy|hard the "
                                                      r"wind)\b", ctx.spec.request.lower())
                and any(re.search(r"hall|a3144|reed", str(p.get("name", "")), re.I) for p in s["parts"]))]
    generic_for = None
    for s in subs:
        if s["block"] != "structure":
            continue
        ctx.cur = s
        shape = s.get("shape") or "generic"
        if shape == "y_fork":
            lau = by.get("elastic_launcher")
            if lau:
                parts += y_fork(ctx, lau, s, mat)
        elif shape == "camera_tower" and by.get("imaging") and has_enc:
            top = info["base"]["H"] + info["base"]["lid_t"] + 4 + 6
            p2, pl2 = camera_tower(ctx, by["imaging"], info["base"], mat["key"], top)
            for q in p2:
                q["sub"] = s["name"]
            parts += p2
            placed += pl2
        elif shape == "rail_ends" and by.get("linear_axis"):
            p2, pl2 = rail_ends(ctx, by["linear_axis"], mat["key"], s["name"])
            parts += p2
            placed += pl2
        elif shape == "radiation_shield":
            parts += radiation_shield(ctx, s, "petg" if layout["material"] == "pla" and ctx.spec.has("outdoor")
                                      else layout["material"])
        elif shape == "scale_platform" and by.get("weighing"):
            p2, pl2 = scale_platform(ctx, by["weighing"], s, mat)
            parts += p2
            placed += pl2
        elif shape == "wall_bracket":
            p2, pull = wall_bracket(ctx, s, mat)
            parts += p2
            info["pullout_n"] = pull
            info["screw_grip_mm"] = p2[0].get("screw_grip_mm", 8.0)
        elif shape == "hopper":
            parts += hopper(ctx, by.get("rotary_axis"), s, mat["key"])
        elif shape in ("stand", "camera_tower") and not by.get("imaging"):
            parts += stand(ctx, s, mat, subs)
        elif shape == "chassis_plate":
            parts += chassis_plate(ctx, s, mat["key"], subs)
        elif not mech:
            parts += generic(ctx, s, mat["key"])
        else:
            generic_for = s                      # the mechanism's own base stands in for a plain plate
    if mech:
        from . import mechanisms as MC
        # beside everything already drawn, so the mechanism never sits on a rail, a stand or a frame
        xs = [p["shape"].val().BoundingBox().xmax + p["pos"][0] for p in parts[enc_n:]] + \
             [b["pos"][0] + b["dims"][0] / 2 for b in placed[enc_placed_n:] if not b.get("layout")]
        p2, pl2 = MC.build(ctx, mech, mat["key"], (max(xs) + 60.0) if xs else 0.0, below=bool(by.get("lift")))
        if generic_for is not None and p2:
            p2[0]["sub"] = generic_for["name"]   # the base the rest of the build stands on is the structure
        parts += p2
        placed += pl2
    if by.get("lift") and (by["lift"].get("numbers") or {}).get("propeller_in"):
        placed += lift_layout(by["lift"])
    others = [p for p in parts[enc_n:]] + [b for b in placed[enc_placed_n:] if not b.get("layout")]
    if has_enc and not rot and others:
        ymin = 1e9
        for o in others:
            if o["kind"] == "print":
                bb = o["shape"].val().BoundingBox()
                ymin = min(ymin, o["pos"][1] + (bb.ymin if not o.get("rot") else -max(bb.xlen, bb.ylen) / 2))
            else:
                ymin = min(ymin, o["pos"][1] - o["dims"][1] / 2)
        dy = ymin - 25.0 - info["base"]["W"] / 2
        for o in parts[:enc_n] + placed[:enc_placed_n]:
            if o["sub"] == "enclosure" or o in placed[:enc_placed_n]:
                o["pos"] = (o["pos"][0], o["pos"][1] + dy, o["pos"][2])
        info["base"]["offset_y"] = dy
    # export, mass and cost of every printed part
    out.mkdir(parents=True, exist_ok=True)
    for p in parts:
        wp = p["shape"]
        step, stl = out / f"{p['name']}.step", out / f"{p['name']}.stl"
        cq.exporters.export(wp, str(step))
        cq.exporters.export(wp, str(stl), tolerance=0.05, angularTolerance=0.2)
        v = wp.val()
        vol, area = v.Volume() / 1000, v.Area() / 100
        infill = 1.0 if p["name"] in ("frame", "bracket") else 0.25
        pm = material_props(ctx, p["material"]) if p["material"] != mat["key"] else mat
        r = ctx.calc("manufacturing.fdm_part_mass_estimate",
                     {"part_volume": f"{vol:.6f} cm^3", "surface_area": f"{area:.6f} cm^2",
                      "shell_thickness": "1.2 mm", "infill": infill,
                      "density": f"{(pm['density'] or 1240) / 1000:.4f} g/cm^3"})
        mass = (r or {}).get("mass", vol * 1.24)
        bb = v.BoundingBox()
        p.update({"step_file": str(step), "stl_file": str(stl), "volume_cm3": round(vol, 2), "mass_g": round(mass, 1),
                  "price_each": round(mass / 1000 * pm["price_per_kg"], 2), "infill": infill,
                  "bbox_mm": (round(bb.xlen, 1), round(bb.ylen, 1), round(bb.zlen, 1))})
    info.update({"parts": parts, "placed": placed})
    return info
