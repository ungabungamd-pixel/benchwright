"""Printed mechanisms for the servo blocks: the parts that hold each servo and the parts it moves.

A servo bought for a block is only half a mechanism: something has to hold its body and something has to ride on
its horn. This module draws those printed parts in CadQuery around the servo's own size (its listing's, else the
standard size of its class), places the servos in the scene, and keeps every printed part clear of every servo
(the review's interference check holds them to it):

- positioner, pan and tilt: a base with the pan servo standing in a cradle, a yoke on the pan horn holding the tilt
  servo on its side with a pivot opposite, and a camera bracket on the tilt horn with a 1/4-20 hole on top;
- positioner, any other count: a bank of cradles, one per servo, each with a lever on its horn as long as the arm
  the block was sized for;
- arm: a base cradle, a yoke for the shoulder, and one link per lifting joint with the next joint's cradle at its
  end, as long as the link the block was sized for;
- grip: a mount plate with the servo on its side, a fixed jaw and a jaw on the horn;
- conveyor: two side rails, a bed for the belt, an idler and a drive roller on printed stub axles, and the gear
  motor on the outside of one rail with its shaft in the drive roller;
- blinds: a bracket that holds the gear motor beside the window and a coupler that fits the blind's roller tube.

Each function returns (printed parts, placed bought boxes) in the same form as housing.py.
"""
from __future__ import annotations

import re

import cadquery as cq

from . import housing as HS

CLEAR = 0.4          # pocket clearance per side: an FDM slip fit for a moulded servo case
WALL = 3.0           # cradle wall
FLOOR = 3.0


def servo_size(line: dict | None) -> dict:
    """The servo's case (L along its length, W across, H tall), its mounting-ear span and ear height, and the
    shaft's distance from the case's far end: the listing's dimensions when it states three, else the standard
    case of its class (micro 9 g: 22.8 x 12.2 x 28.5 mm; standard: 40.7 x 19.7 x 42.9 mm)."""
    name = ((line or {}).get("name") or "").lower()
    micro = bool(re.search(r"\b(?:sg90|mg90s?|9 ?g|micro)\b", name))
    L, W, H = (22.8, 12.2, 28.5) if micro else (40.7, 19.7, 42.9)
    dm = (line or {}).get("dims_mm") or []
    nums = sorted(float(x) for x in dm if isinstance(x, (int, float)) and x > 0)
    if len(nums) == 3 and 8 <= nums[0] <= 40 and nums[2] <= 80:
        W, L, H = nums
    ears = L * (1.42 if micro else 1.34)
    return {"L": L, "W": W, "H": H, "ears": ears, "ear_z": H * 0.72, "shaft": (5.9 if micro else 10.0) * L /
            (22.8 if micro else 40.7), "micro": micro}


def _servo_line(sub: dict, n: int = 0) -> dict | None:
    lines = [p for p in sub["parts"] if "servo" in p["role"]]
    return lines[min(n, len(lines) - 1)] if lines else None


def _box(x, y, z, cx=0.0, cy=0.0, z0=0.0):
    return cq.Workplane("XY").box(x, y, z, centered=(True, True, False)).translate((cx, cy, z0))


def standing_cradle(s: dict, cx: float, cy: float, z0: float):
    """A cradle the servo stands in, shaft up: walls to its ear height, the ears resting on the end walls with a
    pilot hole each. Returns (solid, servo box (dims, pos))."""
    L, W, ears = s["L"], s["W"], s["ears"]
    h = FLOOR + s["ear_z"]
    outer = _box(ears + 2 * WALL, W + 2 * (CLEAR + WALL), h, cx, cy, z0)
    pocket = _box(L + 2 * CLEAR, W + 2 * CLEAR, h, cx, cy, z0 + FLOOR)
    c = outer.cut(pocket)
    # a pilot hole under each ear, where the ear leaves wall enough round it (3 line widths); a micro servo's ears
    # are too close to its case, so its screws are drilled at assembly
    hole_x = L / 2 + (ears - L) / 4
    if hole_x - 1.1 - (L / 2 + CLEAR) >= 1.6:
        for sx in (-1, 1):
            c = c.cut(cq.Workplane("XY").circle(1.1).extrude(h).translate((cx + sx * hole_x, cy, z0)))
    return c, ((L, W, s["H"]), (cx, cy, z0 + FLOOR))


def lying_cradle(s: dict, cx: float, cy: float, z0: float):
    """A cradle the servo lies in on its side, shaft pointing +y: the case's height runs along y. Returns (solid,
    servo box, shaft (x, z))."""
    L, W, H = s["L"], s["W"], s["H"]
    h = FLOOR + W * 0.8
    outer = _box(L + 2 * (CLEAR + WALL), H + 2 * (CLEAR + WALL), h, cx, cy, z0)
    pocket = _box(L + 2 * CLEAR, H + 2 * CLEAR, h, cx, cy, z0 + FLOOR)
    c = outer.cut(pocket)
    shaft_x = cx + L / 2 - s["shaft"]
    return c, ((L, H, W), (cx, cy, z0 + FLOOR)), (shaft_x, z0 + FLOOR + W / 2)


def _side_plate(x0, x1, y0, t, z0, z1, hole_xz=None, hole_d=0.0):
    p = cq.Workplane("XY").box(x1 - x0, t, z1 - z0, centered=False).translate((x0, y0, z0))
    if hole_xz is not None and hole_d:
        p = p.cut(cq.Workplane("XZ").circle(hole_d / 2).extrude(-(t + 2)).translate((hole_xz[0], y0 - 1, hole_xz[1])))
    return p


def _yoke(s: dict, axis_x: float, z0: float):
    """On a vertical horn at (axis_x, 0): a plate with the horn screw hole, a cradle holding the next servo on its
    side (its shaft over the axis), and an upright with a pivot hole on the far side. Returns (solid, servo box,
    shaft (x, z), (y of the horn face, y of the pivot upright's outer face))."""
    L, H = s["L"], s["H"]
    cx = axis_x - (L / 2 - s["shaft"])
    half = H / 2 + CLEAR + WALL
    up_y0 = -(half + 12.0)
    plate = _box(L + 2 * (CLEAR + WALL), half - (up_y0 - 5.0), 5.0, cx, (half + up_y0 - 5.0) / 2, z0)
    plate = plate.cut(cq.Workplane("XY").circle(4.2).extrude(5.0).translate((axis_x, 0, z0)))
    cr, box, (sx, sz) = lying_cradle(s, cx, 0.0, z0 + 5.0)
    up = _side_plate(sx - 12, sx + 12, up_y0 - 5.0, 5.0, z0 + 5.0, sz + 10.0, (sx, sz), 3.4)
    return plate.union(cr).union(up), box, (sx, sz), (half, up_y0 - 5.0)


def pan_tilt(ctx, sub: dict, mat_key: str, origin=(0.0, 0.0)):
    """Pan servo standing in the base, tilt servo lying in a yoke on the pan horn, camera bracket on the tilt horn."""
    ox, oy = origin
    pan, tilt = servo_size(_servo_line(sub, 0)), servo_size(_servo_line(sub, 1))
    base_t = 5.0
    pan_cx = ox - (pan["L"] / 2 - pan["shaft"])
    base = _box(pan["ears"] + 30, pan["W"] + 50, base_t, pan_cx, oy, 0.0)
    for sx in (-1, 1):
        for sy in (-1, 1):
            base = base.cut(cq.Workplane("XY").circle(2.2).extrude(base_t).translate(
                (pan_cx + sx * (pan["ears"] / 2 + 9), oy + sy * (pan["W"] / 2 + 18), 0)))
    cr, (pdims, ppos) = standing_cradle(pan, pan_cx, oy, base_t)
    base = base.union(cr)
    z_yoke = ppos[2] + pan["H"] + 3.0                     # above the pan servo's top and its horn
    yoke, (tdims, tpos), (sx, sz), (horn_y, pivot_y) = _yoke(tilt, ox, z_yoke)
    yoke = yoke.translate((0, oy, 0))
    tpos = (tpos[0], tpos[1] + oy, tpos[2])
    cradle_top = z_yoke + 5.0 + FLOOR + tilt["W"]
    z_top = max(cradle_top, sz + 10.0) + 6.0
    side_lo = z_yoke + 6.0
    a = _side_plate(sx - 12, sx + 12, oy + horn_y + 3.0, 4.0, side_lo, z_top, (sx, sz), 8.4)
    b = _side_plate(sx - 12, sx + 12, oy + pivot_y - 5.0, 4.0, side_lo, z_top, (sx, sz), 3.4)
    y_lo, y_hi = oy + pivot_y - 5.0, oy + horn_y + 7.0
    top = _box(60.0, y_hi - y_lo, 5.0, sx, (y_lo + y_hi) / 2, z_top)
    top = top.cut(cq.Workplane("XY").circle(3.3).extrude(5.0).translate((sx, (y_lo + y_hi) / 2, z_top)))  # 1/4-20
    cam = top.union(a).union(b)
    servos = [_servo_line(sub, 0), _servo_line(sub, 1)]
    parts = [HS._part(ctx, "pan_base", "printed pan base with the pan servo's cradle", base, sub["name"], mat_key,
                      step=1, color="#2d9cdb"),
             HS._part(ctx, "tilt_yoke", "printed tilt yoke on the pan horn", yoke, sub["name"], mat_key, step=2,
                      color="#ff8a1f"),
             HS._part(ctx, "camera_bracket", "printed camera bracket on the tilt horn (1/4-20 hole)", cam,
                      sub["name"], mat_key, step=3, color="#56b870")]
    placed = [HS._bought(((servos[0] or {}).get("name") or "pan servo"), pdims, ppos, sub["name"], "#3b4252", 1, 0,
                         servos[0]),
              HS._bought(((servos[1] or {}).get("name") or "tilt servo"), tdims, tpos, sub["name"], "#3b4252", 2, 0,
                         servos[1])]
    return parts, placed


def servo_bank(ctx, sub: dict, mat_key: str, n: int, arm_mm: float, origin=(0.0, 0.0)):
    """n servos standing side by side in one printed bank, each with a printed lever on its horn as long as the arm
    the block was sized for (a flap, a latch, a finger)."""
    ox, oy = origin
    s = servo_size(_servo_line(sub, 0))
    pitch = s["W"] + 2 * (CLEAR + WALL) + 2.0
    cx = ox - (s["L"] / 2 - s["shaft"])
    span = pitch * n
    base = _box(s["ears"] + 16, span + 10, 4.0, cx, oy, 0.0)
    placed, levers = [], []
    line = _servo_line(sub, 0)
    for i in range(n):
        y = oy - span / 2 + pitch * (i + 0.5)
        cr, (dims, pos) = standing_cradle(s, cx, y, 4.0)
        base = base.union(cr)
        placed.append(HS._bought(((line or {}).get("name") or "servo"), dims, pos, sub["name"], "#3b4252", 1, 0,
                                 line))
        z = pos[2] + s["H"] + 4.0
        lever = cq.Workplane("XY").circle(6.0).extrude(3.0).union(
            _box(arm_mm, 8.0, 3.0, arm_mm / 2, 0, 0)).cut(cq.Workplane("XY").circle(1.6).extrude(3.0))
        levers.append(lever.translate((ox, y, z)))
    parts = [HS._part(ctx, "servo_bank", f"printed servo bank for {n} servo{'s' if n > 1 else ''}", base,
                      sub["name"], mat_key, step=1, color="#2d9cdb")]
    parts += [HS._part(ctx, f"lever_{i + 1}" if n > 1 else "lever", f"printed lever, {arm_mm:.0f} mm, on servo "
                       f"{i + 1}'s horn" if n > 1 else f"printed lever, {arm_mm:.0f} mm, on the servo's horn", lv,
                       sub["name"], mat_key, step=2, color="#ff8a1f", arm_mm=arm_mm) for i, lv in enumerate(levers)]
    return parts, placed


def arm(ctx, sub: dict, mat_key: str, origin=(0.0, 0.0)):
    """A base servo standing in the base, the shoulder servo lying in a yoke on its horn, then one link per lifting
    joint: a printed bar from the joint's horn to the next joint's cradle, as long as the link the block sized."""
    ox, oy = origin
    nums = sub.get("numbers") or {}
    link = float(nums.get("link_mm") or 100.0)
    lifting = int(nums.get("lifting_joints") or 1)
    lines = [p for p in sub["parts"] if "servo" in p["role"]]
    by_role = {p["role"]: p for p in lines}
    base_line = by_role.get("base servo") or (lines[-1] if lines else None)
    order = [by_role.get(f"{n} servo") for n in ("shoulder", "elbow", "wrist")][:lifting]
    bs = servo_size(base_line)
    base_t = 6.0
    bcx = ox - (bs["L"] / 2 - bs["shaft"])
    base = _box(bs["ears"] + 60, bs["W"] + 80, base_t, bcx, oy, 0.0)
    cr, (bdims, bpos) = standing_cradle(bs, bcx, oy, base_t)
    base = base.union(cr)
    parts = [HS._part(ctx, "arm_base", "printed arm base with the base servo's cradle", base, sub["name"], mat_key,
                      step=1, color="#2d9cdb")]
    placed = [HS._bought(((base_line or {}).get("name") or "base servo"), bdims, bpos, sub["name"], "#3b4252", 1, 0,
                         base_line)]
    sh = servo_size(order[0] if order else base_line)
    z_yoke = bpos[2] + bs["H"] + 3.0
    yoke, (sdims, spos), (ax, az), (horn_y, _) = _yoke(sh, ox, z_yoke)
    yoke = yoke.translate((0, oy, 0))
    parts.append(HS._part(ctx, "shoulder_yoke", "printed shoulder yoke on the base horn", yoke, sub["name"], mat_key,
                          step=2, color="#ff8a1f"))
    placed.append(HS._bought(((order[0] if order else {}) or {}).get("name") or "shoulder servo", sdims,
                             (spos[0], spos[1] + oy, spos[2]), sub["name"], "#3b4252", 2, 0, order[0] if order else None))
    # each link stands straight up from its joint's horn, on the horn side, one layer further out than the last
    y = oy + horn_y + 3.0
    for i in range(lifting):
        nxt = order[i + 1] if i + 1 < len(order) else None
        t = 5.0
        bar = _side_plate(ax - 9, ax + 9, y, t, az - 9, az + link + 9, (ax, az), 8.4)
        if nxt is not None:
            ns = servo_size(nxt)
            # the next joint's servo lies against the link's outer face, its shaft at the link's far end, pointing +y
            ncx = ax - (ns["L"] / 2 - ns["shaft"])
            nz = az + link - (FLOOR + ns["W"] / 2)
            pocket_y = y + t + ns["H"] / 2 + CLEAR + WALL
            cr2, (ndims, npos), (nax, naz) = lying_cradle(ns, ncx, pocket_y, nz)
            bar = bar.union(cr2)
            placed.append(HS._bought(nxt.get("name") or "joint servo", ndims, npos, sub["name"], "#3b4252", 3 + i,
                                     0, nxt))
            y_next = pocket_y + ns["H"] / 2 + CLEAR + WALL + 3.0
            az = naz
            y = y_next
        else:
            bar = bar.union(_box(30.0, t, 6.0, ax, y + t / 2, az + link + 9))      # the tool plate at the tip
            y = y + t
        parts.append(HS._part(ctx, f"link_{i + 1}", f"printed link {i + 1}, {link:.0f} mm between joints", bar,
                              sub["name"], mat_key, step=3 + i, color="#56b870", link_mm=link))
    return parts, placed


def gripper(ctx, sub: dict, mat_key: str, origin=(0.0, 0.0), z0: float = 0.0):
    """A mount plate with the gripper servo on its side, a fixed jaw from the plate and a jaw on the horn."""
    ox, oy = origin
    line = _servo_line(sub, 0)
    s = servo_size(line)
    cx = ox - (s["L"] / 2 - s["shaft"])
    cr, (dims, pos), (sx, sz) = lying_cradle(s, cx, oy, z0 + 4.0)
    # as wide as the cradle, so the jaws on the horn side hang clear of it
    plate = _box(s["L"] + 2 * (CLEAR + WALL) + 20, s["H"] + 2 * (CLEAR + WALL), 4.0, cx, oy, z0).union(cr)
    for hx in (-1, 1):
        plate = plate.cut(cq.Workplane("XY").circle(1.7).extrude(4.0).translate(
            (cx + hx * (s["L"] / 2 + CLEAR + WALL + 5), oy, z0)))
    horn_y = oy + s["H"] / 2 + CLEAR + WALL + 3.0
    jaw_len = 45.0
    moving = _side_plate(sx - 6, sx + 6, horn_y, 4.0, sz - jaw_len, sz + 6, (sx, sz), 8.4)
    moving = moving.union(_box(12.0, 16.0, 4.0, sx, horn_y + 8.0, sz - jaw_len))        # its finger pad
    fixed_x = sx + 24.0
    # the fixed jaw hangs from a bar along the mount, beside the moving jaw: a finger the same length
    back = oy - (s["H"] / 2 + CLEAR + WALL)
    fixed = _box(8.0, 16.0, jaw_len, fixed_x, horn_y + 8.0, sz - jaw_len)
    fixed = fixed.union(_box(8.0, horn_y + 16.0 - back, 4.0, fixed_x, (horn_y + 16.0 + back) / 2, sz))
    parts = [HS._part(ctx, "gripper_mount", "printed gripper mount with the servo's cradle", plate, sub["name"],
                      mat_key, step=1, color="#2d9cdb"),
             HS._part(ctx, "jaw_moving", "printed jaw on the servo horn", moving, sub["name"], mat_key, step=2,
                      color="#ff8a1f", jaw_mm=jaw_len),
             HS._part(ctx, "jaw_fixed", "printed fixed jaw, screwed to the mount", fixed, sub["name"], mat_key, step=2,
                      color="#56b870", jaw_mm=jaw_len)]
    placed = [HS._bought(((line or {}).get("name") or "gripper servo"), dims, pos, sub["name"], "#3b4252", 1, 0,
                         line)]
    return parts, placed


def gearmotor_size(ctx, line: dict | None) -> dict:
    """A gear motor's body (length along its shaft, and the square it fits in) and its shaft diameter: the listing's
    dimensions when it states three, else a common size, named as an assumption: a TT motor (70 x 22 x 19 mm, 5.4
    mm D shaft) for a 3-6 V motor, a 25 mm gear motor (Ø25 x 60 mm, 4 mm D shaft) otherwise."""
    name = ((line or {}).get("name") or "").lower()
    tt = bool(re.search(r"\btt\b|3-6 ?v|yellow", name))
    dm = sorted(float(x) for x in ((line or {}).get("dims_mm") or []) if isinstance(x, (int, float)) and x > 0)
    if len(dm) == 3 and dm[2] <= 120:
        return {"len": dm[2], "w": dm[1], "h": dm[0], "shaft": 5.4 if tt else 4.0}
    if tt:
        ctx.assume("gearmotor_body_mm", 70.0, "mm", "its listing states no size: a TT gear motor, 70 x 22 x 19 mm")
        return {"len": 70.0, "w": 22.0, "h": 19.0, "shaft": 5.4}
    ctx.assume("gearmotor_body_mm", 60.0, "mm", "its listing states no size: a 25 mm gear motor, 60 mm long with its "
                                                "gearbox")
    return {"len": 60.0, "w": 25.0, "h": 25.0, "shaft": 4.0}


def _motor_line(sub: dict) -> dict | None:
    return next((p for p in sub["parts"] if "motor" in p["role"] and "driver" not in p["role"]), None)


def conveyor(ctx, sub: dict, mat_key: str, origin=(0.0, 0.0)):
    """Two side rails, a bed the belt slides on, an idler roller and a drive roller with printed stub axles turning in
    the rails, and the gear motor bolted to the outside of one rail, its shaft in the drive roller's bore."""
    ox, oy = origin
    nums = sub.get("numbers") or {}
    # the side rails are printed in one piece, so the conveyor is as long as the printer bed allows
    length = ctx.assume("conveyor_length_mm", HS.BED[0] - 10.0, "mm", "a desktop conveyor whose side rails print in "
                                                                      "one piece on the bed")
    belt_w = ctx.assume("conveyor_belt_w_mm", 50.0, "mm", "the 50 mm belt the drive was sized for")
    r = float(nums.get("roller_r_mm") or 15.0)
    mline = _motor_line(sub)
    m = gearmotor_size(ctx, mline)
    axis_z, rail_t, gap = 40.0, 5.0, 2.0
    rail_top = axis_z + 11.0
    inner = belt_w / 2 + gap                           # each rail's inner face from the centre line
    ends = (ox - length / 2 + 20.0, ox + length / 2 - 20.0)
    rails = []
    for side in (-1, 1):
        y0 = oy + side * inner if side > 0 else oy - inner - rail_t
        rail = cq.Workplane("XY").box(length, rail_t, rail_top, centered=False).translate((ox - length / 2, y0, 0))
        for i, x in enumerate(ends):
            drive_side = i == 1 and side > 0
            d = m["shaft"] + 3.0 if drive_side else 5.8   # the motor's shaft passes; an idler stub turns in it
            rail = rail.cut(cq.Workplane("XZ").circle(d / 2).extrude(-(rail_t + 2)).translate((x, y0 - 1, axis_z)))
        if side > 0:                                   # two M3 holes for the motor's face
            for dz in (-8.0, 8.0):
                rail = rail.cut(cq.Workplane("XZ").circle(1.7).extrude(-(rail_t + 2)).translate(
                    (ends[1], y0 - 1, axis_z + dz)))
        rails.append(rail)
    bed = _box(ends[1] - ends[0] - 2 * (r + 4), 2 * (inner + rail_t), 3.0, ox, oy, rail_top)
    rollers = []
    for i, x in enumerate(ends):
        body = cq.Workplane("XZ").circle(r).extrude(belt_w).translate((x, oy + belt_w / 2, axis_z))
        if i == 1:                                     # the drive roller: a bore for the motor shaft on the motor side
            body = body.cut(cq.Workplane("XZ").circle(m["shaft"] / 2 + 0.15).extrude(20.0).translate(
                (x, oy + belt_w / 2, axis_z)))
            stubs = [-1]
        else:
            stubs = [-1, 1]
        for sd in stubs:                               # stub axles through the rails, 0.4 mm clear of each hole
            y_face = oy + sd * belt_w / 2
            stub = cq.Workplane("XZ").circle(2.5).extrude(gap + rail_t + 1.0).translate(
                (x, y_face + (0 if sd < 0 else gap + rail_t + 1.0), axis_z))
            body = body.union(stub)
        rollers.append(body)
    parts = [HS._part(ctx, "rail_left", "printed side rail", rails[0], sub["name"], mat_key, step=1, color="#2d9cdb",
                      length_mm=length),
             HS._part(ctx, "rail_right", "printed side rail with the motor mount", rails[1], sub["name"], mat_key,
                      step=1, color="#2d9cdb", length_mm=length),
             HS._part(ctx, "belt_bed", "printed bed the belt slides on", bed, sub["name"], mat_key, step=2,
                      color="#56b870"),
             HS._part(ctx, "roller_idler", f"printed idler roller, {2 * r:g} mm, with stub axles", rollers[0],
                      sub["name"], mat_key, step=2, color="#ff8a1f"),
             HS._part(ctx, "roller_drive", f"printed drive roller, {2 * r:g} mm, bored for the motor shaft",
                      rollers[1], sub["name"], mat_key, step=2, color="#ff8a1f")]
    motor_y = oy + inner + rail_t + 0.5 + m["len"] / 2
    placed = [HS._bought(((mline or {}).get("name") or "gear motor"), (m["w"], m["len"], m["h"]),
                         (ends[1], motor_y, axis_z - m["h"] / 2), sub["name"], "#3b4252", 3, 0, mline)]
    return parts, placed


def blind_drive(ctx, sub: dict, mat_key: str, origin=(0.0, 0.0)):
    """A bracket that screws beside the window and holds the gear motor in line with the blind's roller, and a
    coupler that fits inside the roller tube with a bore for the motor's shaft."""
    ox, oy = origin
    nums = sub.get("numbers") or {}
    tube = ctx.assume("blind_tube_id_mm", 25.0, "mm", "the inside of a 28 mm roller-blind tube")
    mline = _motor_line(sub)
    m = gearmotor_size(ctx, mline)
    axis_z = max(m["h"], m["w"]) / 2 + 12.0
    t = 5.0
    # the wall plate stands in the XZ plane at y = oy; the motor lies along +y in a cradle off it
    plate = cq.Workplane("XY").box(60.0, t, axis_z + max(m["h"], m["w"]) / 2 + 15, centered=(True, False, False))
    plate = plate.translate((ox, oy, 0))
    for sx in (-1, 1):
        plate = plate.cut(cq.Workplane("XZ").circle(2.2).extrude(-(t + 2)).translate((ox + sx * 22, oy - 1, 12.0)))
    plate = plate.cut(cq.Workplane("XZ").circle(m["shaft"] / 2 + 1.5).extrude(-(t + 2)).translate(
        (ox, oy - 1, axis_z)))
    cw, ch = m["w"] + 2 * (CLEAR + WALL), FLOOR + m["h"] * 0.6
    cradle = _box(cw, m["len"], ch, ox, oy - m["len"] / 2, axis_z - m["h"] / 2 - FLOOR)     # joined to the plate
    cradle = cradle.cut(_box(m["w"] + 2 * CLEAR, m["len"] + 2, ch, ox, oy - m["len"] / 2,
                             axis_z - m["h"] / 2))
    bracket = plate.union(cradle)
    coupler = cq.Workplane("XZ").circle(tube / 2 - 0.3).extrude(-25.0).translate((ox, oy + t + 3.0, axis_z))
    for k in range(3):                                 # three ribs that key into the tube's groove
        coupler = coupler.union(cq.Workplane("XZ").rect(2.0, 3.0).extrude(-25.0).translate(
            (ox, oy + t + 3.0, axis_z + tube / 2 - 0.5)).rotate((ox, 0, axis_z), (ox, 1, axis_z), 120 * k))
    coupler = coupler.cut(cq.Workplane("XZ").circle(m["shaft"] / 2 + 0.15).extrude(-15.0).translate(
        (ox, oy + t + 3.0, axis_z)))
    parts = [HS._part(ctx, "blind_bracket", "printed bracket: screws beside the window and holds the motor", bracket,
                      sub["name"], mat_key, step=1, color="#2d9cdb"),
             HS._part(ctx, "roller_coupler", f"printed coupler: fits a {tube:g} mm roller tube, bored for the shaft",
                      coupler, sub["name"], mat_key, step=2, color="#ff8a1f", tube_id_mm=tube)]
    placed = [HS._bought(((mline or {}).get("name") or "gear motor"), (m["w"], m["len"], m["h"]),
                         (ox, oy - m["len"] / 2 - 0.5, axis_z - m["h"] / 2), sub["name"], "#3b4252", 1, 0, mline)]
    return parts, placed


WIND = r"\bwind ?speed\b|\banemometer\b|\bhow (?:windy|hard the wind)\b"


def anemometer(ctx, sub: dict, mat_key: str, origin=(0.0, 0.0)):
    """A cup anemometer for a hall-sensor wind gauge: a printed rotor (three hemispherical cups on 60 mm arms, the
    377 mm cup circle the firmware's WHEEL_MM assumes) turning on a 608 bearing over a printed stub axle, with a
    magnet in its hub passing a hall sensor once a turn; and a base that clamps on a 20 mm mast."""
    ox, oy = origin
    arm_r, cup_r, cup_t = 60.0, 22.0, 2.0
    hub_d, hub_h = 44.0, 14.0
    b_od, b_w, b_bore = 22.0, 7.0, 8.0                   # a 608ZZ: 8 x 22 x 7 mm
    mag, mag_r = 6.0, 16.5                               # a 6 x 3 mm disc magnet, on its circle round the axis
    plate_d, plate_t, shoulder = 56.0, 6.0, 1.0
    slip = 0.15
    # base: a plate on a socket for the mast, a stub axle the bearing's inner race slides on, and a pocket for the
    # hall sensor's head under the magnet's circle (with a hole for its wires)
    plate = cq.Workplane("XY").circle(plate_d / 2).extrude(plate_t)
    socket = (cq.Workplane("XY").circle(20.0 / 2 + 0.3 + 3.0).circle(20.0 / 2 + 0.3).extrude(25.0)
              .translate((0, 0, -25.0)))
    pin = (cq.Workplane("XY").circle(b_bore / 2 - slip).extrude(shoulder + b_w)
           .union(cq.Workplane("XY").circle(b_bore / 2 + 2.0).extrude(shoulder))      # lifts the outer race clear
           .translate((0, 0, plate_t)))
    hall_pocket = _box(4.6, 3.6, 3.0, mag_r, 0, plate_t - 3.0)                         # a TO-92 head, face up
    wire = cq.Workplane("XY").circle(1.6).extrude(plate_t + 2).translate((mag_r, 0, -1))
    base = plate.union(socket).union(pin).cut(hall_pocket).cut(wire)
    # rotor: the hub sits on the bearing (its pocket open below), the arms and cups round it
    z_rot = plate_t + shoulder
    hub = cq.Workplane("XY").circle(hub_d / 2).extrude(hub_h)
    hub = hub.cut(cq.Workplane("XY").circle(b_od / 2 + 0.1).extrude(b_w))            # the bearing's press fit
    hub = hub.cut(cq.Workplane("XY").circle(b_bore / 2 + 1.5).extrude(hub_h))        # clears the axle's tip
    hub = hub.cut(_box(mag + 0.4, mag + 0.4, 3.2, mag_r, 0, 0))                      # the magnet, glued in
    rotor = hub
    zc = hub_h / 2
    for k in range(3):
        a = k * 120.0
        arm_ = _box(arm_r - hub_d / 2 + 2, 8.0, 6.0, (hub_d / 2 + arm_r) / 2 - 1, 0, zc - 3.0)
        cup = (cq.Workplane("XY").sphere(cup_r).cut(cq.Workplane("XY").sphere(cup_r - cup_t))
               .cut(_box(2 * cup_r + 2, cup_r + 1, 2 * cup_r + 2, 0, (cup_r + 1) / 2, -cup_r - 1))  # open to +y
               .translate((arm_r, 0, zc)))
        rotor = rotor.union(arm_.union(cup).rotate((0, 0, 0), (0, 0, 1), a))
    parts = [HS._part(ctx, "anemometer_base", "printed anemometer base: mast socket, stub axle, hall pocket", base,
                      sub["name"], mat_key, step=1, color="#2d9cdb", pos=(ox, oy, 0.0)),
             HS._part(ctx, "anemometer_rotor", f"printed cup rotor, {2 * (arm_r + cup_r):g} mm across", rotor,
                      sub["name"], mat_key, step=2, color="#ff8a1f", pos=(ox, oy, z_rot))]
    brg = HS._bought("608ZZ bearing", (b_od, b_od, b_w), (ox, oy, z_rot), sub["name"], "#c0c0c0", 2)
    brg["ring"] = (b_od, b_bore, False)
    magnet = HS._bought("6 x 3 mm disc magnet", (mag, mag, 3.0), (ox + mag_r, oy, z_rot), sub["name"], "#8c8c8c", 2)
    sub.setdefault("numbers", {})["cup_circle_mm"] = round(2 * 3.14159 * arm_r)
    return parts, [brg, magnet]


def build(ctx, subs: list[dict], mat_key: str, x0: float, below: bool = False) -> tuple[list, list]:
    """The printed mechanism for every servo or gear-motor block, each drawn at the origin and then laid out side by
    side from x0 along +x by its own extent; with `below` (a build that flies), a gripper hangs under the frame.
    Step 3 is the build book's step for the boards inside the box, so a mechanism's steps skip it."""
    parts, placed = [], []
    x = x0
    for s in subs:
        ctx.cur = s
        req = ctx.spec.request.lower()
        hangs = False
        if s["block"] == "conveyor":
            p2, pl2 = conveyor(ctx, s, mat_key)
        elif s["block"] == "blinds":
            p2, pl2 = blind_drive(ctx, s, mat_key)
        elif s["block"] == "sensing" and re.search(WIND, req):
            p2, pl2 = anemometer(ctx, s, mat_key)
        elif not [p for p in s["parts"] if "servo" in p["role"]]:
            continue
        elif s["block"] == "positioner":
            n = int((s.get("numbers") or {}).get("servos") or 1)
            if n == 2 and re.search(r"\bpan\b|\btilt|\blaser (?:toy|pointer)\b|\bcat laser\b", req):
                p2, pl2 = pan_tilt(ctx, s, mat_key)
            else:
                arm_mm = float(s.get("params", {}).get("arm_m") or 0.05) * 1000
                p2, pl2 = servo_bank(ctx, s, mat_key, n, arm_mm)
        elif s["block"] == "arm":
            p2, pl2 = arm(ctx, s, mat_key)
        elif s["block"] == "grip":
            hangs = below
            p2, pl2 = gripper(ctx, s, mat_key, z0=-40.0 if below else 0.0)
        else:
            continue
        for it in p2 + pl2:
            if it["step"] >= 3:
                it["step"] += 1
        if not hangs:                      # shift it so its own left edge starts at x
            xmin = min([p["shape"].val().BoundingBox().xmin for p in p2] +
                       [b["pos"][0] - b["dims"][0] / 2 for b in pl2])
            dx = x - xmin
            for p in p2:
                p["pos"] = (p["pos"][0] + dx, p["pos"][1], p["pos"][2])
            for b in pl2:
                b["pos"] = (b["pos"][0] + dx, b["pos"][1], b["pos"][2])
            xmax = max([p["shape"].val().BoundingBox().xmax + p["pos"][0] for p in p2] +
                       [b["pos"][0] + b["dims"][0] / 2 for b in pl2])
            x = xmax + 40.0
        parts += p2
        placed += pl2
    return parts, placed
