"""Every fastener and small part in the build, placed: screws, nuts, standoffs, spacers, grommets, straps, zip ties,
heat-shrink, the bulk capacitor and the XT60. One plan feeds three things so they cannot disagree:

  * the bill of materials (quantities come from counting the plan),
  * the 3D scene (each piece is drawn where it goes, and lifts along its own axis in the build book's placement view),
  * the build book's parts callouts ("4x M3 x 8") and its completeness check.
"""
from __future__ import annotations

import math

from .chassis import PLATE_T, STACK_GAP, motor_hole_points

# id -> (callout label, colour of the real part, kind)
KINDS = {
    "hw-m3x8-bhcs": ("M3 x 8 button screw", "#9aa3ad", "screw"),
    "hw-m3x10-shcs": ("M3 x 10 socket screw", "#2b2f36", "screw"),
    "hw-m3-stack-bolt": ("M3 stack bolt", "#2b2f36", "screw"),
    "hw-m3-root-bolt": ("M3 arm-root screw", "#2b2f36", "screw"),
    "hw-m3-nylock": ("M3 nylock nut", "#c9ced6", "nut"),
    "hw-m3-standoff-25": ("M3 x 25 standoff", "#d94a4a", "standoff"),
    "hw-m3-spacer-4": ("M3 x 4 nylon spacer", "#f1f1f1", "spacer"),
    "hw-m3-spacer-3": ("M3 x 3 nylon spacer", "#f1f1f1", "spacer"),
    "hw-m3-grommet": ("M3 soft-mount grommet", "#5a7bd8", "grommet"),
    "hw-strap-20x250": ("battery strap 20 x 250", "#222222", "strap"),
    "hw-zip-tie-100": ("zip tie 2.5 x 100", "#f4f4f4", "tie"),
    "hw-shrink": ("heat-shrink sleeve", "#222222", "shrink"),
    "hw-xt60-pigtail": ("XT60 pigtail", "#f2c200", "xt60"),
    "hw-cap-bus": ("low-ESR bus capacitor", "#2a4d9b", "cap"),
    "hw-m3-insert": ("M3 heat-set insert", "#c8a24a", "insert"),
    "hw-m3x6-shcs": ("M3 x 6 socket screw", "#2b2f36", "screw"),
    "hw-m3x16-shcs": ("M3 x 16 socket screw", "#2b2f36", "screw"),
    "hw-m2x8-servo": ("M2 x 8 servo screw", "#9aa3ad", "screw"),
}
STEPS = None        # filled lazily to avoid an import cycle with render


def _steps():
    from . import render as R
    return R


def stack_bolt_mm(design) -> int:
    """Shortest standard bolt from under the bottom plate through the stack, with a full nut on top."""
    L, P = design.layout, design.parts
    from .harness import stack_heights
    st = stack_heights(design)
    fc_top = st.get("fc", 20.6) + 1.6            # through the FC's board, not its components
    need = fc_top - L["z_bottom_plate"] + 2.4 + 0.5
    return std_len(need)


def std_len(need: float) -> int:
    """Shortest stock M3 screw length at or above need."""
    return next(n for n in (6, 8, 10, 12, 16, 20, 25, 30, 35, 40, 45, 50) if n >= need)


def plan(design) -> list[dict]:
    """[{id, step, pos, axis (unit vector the part lifts along), size, label, kind, color, note}]"""
    R = _steps()
    L, P, N, spec = design.layout, design.parts, design.numbers, design.spec
    zb, zt = L["z_bottom_plate"], L["z_top_plate"]
    out: list[dict] = []

    def put(hid, step, pos, axis=(0, 0, 1), size=(3.0, 8.0), note="", label=None):
        lab, col, kind = KINDS[hid]
        out.append({"id": hid, "step": step, "pos": [round(c, 2) for c in pos], "axis": axis, "size": size,
                    "label": label or lab, "kind": kind, "color": col, "note": note})

    a = L["core_half_mm"]
    so = a - 5
    s = L["stack_mount_mm"] / 2
    # frame: plate posts at the corners, screwed in from under the bottom plate
    for x, y in ((so, so), (-so, so), (-so, -so), (so, -so)):
        put("hw-m3-standoff-25", R.STEP_FRAME, [x, y, zb + PLATE_T], (0, 0, 1), (5.5, STACK_GAP), "plate post")
        put("hw-m3x8-bhcs", R.STEP_FRAME, [x, y, zb], (0, 0, -1), (5.7, 8.0), "into the post from below")
    if L.get("payload") and not design.spec.gripper:
        p = L["payload"]
        for sx in (-1, 1):
            put("hw-m3x10-shcs", R.STEP_FRAME, [sx * (p["size"][0] / 2 + 6), 0, zb + PLATE_T], (0, 0, 1),
                (5.5, 10.0), "cradle to bottom plate")
    # arms: two screws down through each root, nylock under the plate
    r0 = L["core_radius_mm"] - 6
    root = std_len(N.get("arm_h_mm", 10.0) + PLATE_T + 2.4 + 0.5)
    z_arm_top = zb + PLATE_T + N.get("arm_h_mm", 10.0)
    for m in L["motors"]:
        c, sn = math.cos(math.radians(m["angle"])), math.sin(math.radians(m["angle"]))
        for d in (6, 16):
            put("hw-m3-root-bolt", R.STEP_ARMS, [(r0 + d) * c, (r0 + d) * sn, z_arm_top], (0, 0, 1),
                (5.5, float(root)), f"arm {m['i']} root", label=f"M3 x {root} socket screw (arm root)")
            put("hw-m3-nylock", R.STEP_ARMS, [(r0 + d) * c, (r0 + d) * sn, zb], (0, 0, -1), (6.0, 2.4),
                f"arm {m['i']} root")
    # stack: bolts up through the bottom plate, spacers, power board, spacers, ESC, grommets, FC, nylock on top
    from .harness import stack_heights
    st = stack_heights(design)
    bolt = stack_bolt_mm(design)
    esc = P["esc"]
    single = bool(esc.get("single"))
    for x, y in ((s, s), (-s, s), (-s, -s), (s, -s)):
        put("hw-m3-stack-bolt", R.STEP_BOARD, [x, y, zb], (0, 0, -1), (5.5, float(bolt)), "stack bolt, head under "
            "the bottom plate", label=f"M3 x {bolt} socket screw (stack bolt)")
        put("hw-m3-spacer-3", R.STEP_BOARD, [x, y, zb + PLATE_T], (0, 0, 1), (5.0, 3.0), "under the power board")
        if not single:
            put("hw-m3-spacer-3", R.STEP_ESC, [x, y, st.get("board", 7) + 1.6], (0, 0, 1), (5.0, 3.0),
                "between board and ESC")
        put("hw-m3-grommet", R.STEP_FC, [x, y, st.get("fc", 20.6) - 4.0], (0, 0, 1), (6.0, 4.0), "under the FC")
        put("hw-m3-nylock", R.STEP_FC, [x, y, st.get("fc", 20.6) + 1.6], (0, 0, 1), (6.0, 2.4),
            "on top of the FC, snug only (it is soft-mounted)")
    # motors: four screws up through the arm's motor pad
    z_arm_bot = zb + PLATE_T
    for m in L["motors"]:
        for dx, dy in motor_hole_points(P["motor"]):      # the arm's own holes, in the arm's frame
            ang = math.radians(m["angle"])
            x = m["x"] + dx * math.cos(ang) - dy * math.sin(ang)
            y = m["y"] + dx * math.sin(ang) + dy * math.cos(ang)
            put("hw-m3x8-bhcs", R.STEP_MOTORS, [x, y, z_arm_bot], (0, 0, -1), (5.7, 8.0),
                f"motor {m['i']}, from under the arm")
    # top plate onto the posts
    for x, y in ((so, so), (-so, so), (-so, -so), (so, -so)):
        put("hw-m3x8-bhcs", R.STEP_TOP, [x, y, zt + PLATE_T], (0, 0, 1), (5.7, 8.0), "top plate to post")
    # wires: zip ties on each arm's phase leads, heat-shrink on the phase joints, the receiver antenna ties
    for m in L["motors"]:
        c, sn = math.cos(math.radians(m["angle"])), math.sin(math.radians(m["angle"]))
        r_m = math.hypot(m["x"], m["y"])
        for f in (0.45, 0.75):
            r = a + f * (r_m - a)
            put("hw-zip-tie-100", R.STEP_PHASE, [r * c, r * sn, z_arm_top - N.get("arm_h_mm", 10) / 2],
                (c, sn, 0), (N.get("arm_w_mm", 14) + 3, N.get("arm_h_mm", 10) + 4), f"arm {m['i']} phase leads")
        for k in (-1, 0, 1):
            r = r_m - 18
            put("hw-shrink", R.STEP_PHASE, [r * c - k * 2.2 * sn, r * sn + k * 2.2 * c, z_arm_top + 1.5],
                (c, sn, 0), (2.6, 12.0), f"motor {m['i']} joint")
    put("hw-zip-tie-100", R.STEP_PERIPH, [-a + 4, 0, zt - 6], (1, 0, 0), (8.0, 10.0), "receiver antenna tube")
    # battery lead parts and the strap(s)
    bat = L["battery"]
    plug = [-bat["size"][0] / 2 - 25, 0.0, bat["z"] + bat["size"][2] / 2]
    put("hw-xt60-pigtail", R.STEP_ESC, plug, (-1, 0, 0), (16.0, 8.0), "battery plug at the back")
    pads = [-(L["stack_mount_mm"] / 2 + 3), 4.0, st.get("esc", 11.6) + 6]
    pw = N.get("power", {})
    cap = pw.get("bus_cap")
    if cap and not pw.get("bus_cap_on_board"):     # 4-in-1 ESC: the motor bus capacitor goes on its battery pads
        put("hw-cap-bus", R.STEP_ESC, pads, (0, 1, 0), tuple(float(x) for x in cap["size_mm"]),
            "across the ESC battery pads, leads short", label=f"low-ESR capacitor {cap['v_rated']:g} V "
            f"{cap['c_uf']:g} uF")
        put("hw-shrink", R.STEP_ESC, [pads[0], pads[1] - 2, pads[2]], (0, 1, 0), (2.6, 10.0), "capacitor + lead")
        put("hw-shrink", R.STEP_ESC, [pads[0], pads[1] + 2, pads[2]], (0, 1, 0), (2.6, 10.0), "capacitor - lead")
    put("hw-strap-20x250", R.STEP_BATTERY, [bat["x"], bat["y"], bat["z"]], (0, 0, 1),
        (bat["size"][1] + 4, bat["size"][2] + 4), "around the battery and the top plate")
    C = L.get("claw")
    if design.spec.gripper and C:
        h = L["stack_mount_mm"] / 2 + 7
        for x, y in ((h, h), (-h, h), (-h, -h), (h, -h)):
            put("hw-m3-insert", R.STEP_FRAME, [x, y, zb], (0, 0, -1), (4.0, 4.0), "heat-set into the bottom plate's "
                "claw holes")
            put("hw-m3x6-shcs", R.STEP_CLAW, [x, y, C["z_bracket"]], (0, 0, -1), (5.5, 6.0), "claw bracket up into "
                "the insert")
        r = P and design.numbers["gripper"]["geometry"]["r_mm"]
        for sx in (-1, 1):
            put("hw-m3x16-shcs", R.STEP_CLAW, [sx * r, -9.0, C["z_pivot"]], (0, -1, 0), (5.5, 16.0),
                "jaw pivot, through both cheeks")
            put("hw-m3-nylock", R.STEP_CLAW, [sx * r, 9.0, C["z_pivot"]], (0, 1, 0), (6.0, 2.4),
                "on the pivot, snug then a quarter turn back so the jaw swings freely")
        sv = C["servo"]
        sz = P["servo"]["size_mm"]
        for dx in (-1, 1):
            put("hw-m2x8-servo", R.STEP_CLAW, [sv["x"] + dx * (sz[0] / 2 + 3.5), sv["y"] + sz[2] / 2, sv["z"]],
                (0, 1, 0), (4.0, 8.0), "servo ear into the saddle")
        put("hw-zip-tie-100", R.STEP_CLAW_WIRE, [0, C["ubec"]["y"], C["ubec"]["z"]], (1, 0, 0), (16.0, 8.0),
            "servo UBEC to the bracket")
    if L.get("payload") and not design.spec.gripper:
        p = L["payload"]
        put("hw-strap-20x250", R.STEP_BATTERY, [p["x"], p["y"], p["z"]], (0, 0, 1),
            (p["size"][1] + 4, p["size"][2] + 4), "payload to its cradle")
    return out


def counts(fs: list[dict]) -> dict:
    """id -> (qty, label as the callout and the parts list print it)"""
    c: dict = {}
    for f in fs:
        q, _ = c.get(f["id"], (0, f["label"]))
        c[f["id"]] = (q + 1, f["label"])
    return c
