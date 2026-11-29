"""References E2-E7 and their mutations (see refs.py for the framework and E1)."""
from __future__ import annotations

import math

import numpy as np

from forge_interfaces.cad import Port

from cadforge.checks import geom as G
from cadforge.checks.refs import tables_ref as T
from cadforge.checks.refs.refs import (E1_HOLES, Mutation, Ref, T_, box, contract, cut, cyl, e1, fuse, node, port,
                                       prism_xz, prism_yz)

GAP = T.FDM_DEFAULT_PROFILE["gap_per_side"]          # CAD_RULES §2 (hydra_fff / prusa_kb / uzh_fdm)
M3, M4 = T.FASTENERS["M3"], T.FASTENERS["M4"]


def _rot_cols(cx, cy, cz) -> np.ndarray:
    """4x4 whose rotation columns are the images of local x, y, z."""
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2] = cx, cy, cz
    return m


def _ports(d: dict) -> dict[str, Port]:
    return {k: Port.model_validate(v) for k, v in d.items()}


# =============================================================================================== E2 NEMA17 mount
E2_M3 = [(-15.5, -15.5), (15.5, -15.5), (15.5, 15.5), (-15.5, 15.5)]   # NEMA17 31 x 31 (CAD_RULES §12.6, S)
E2_FOOT = 6.0
E2_M4X = (-22.0, 22.0)
E2_M4Y = 8.0
E2_TAP_DEPTH = 13.0


def e2_hole_xz(i: int) -> tuple[float, float]:
    """Bracket position of motor hole i: motor local (x, y) lands at bracket (x, 35 - y) (motor y -> bracket -Z)."""
    x, y = E2_M3[i]
    return x, 35.0 - y


def e2_bracket(pilot_d=22.0 + 2 * GAP["running"], m4_d=M4["clr"][1], m3_shift=None, thin_pocket=False):
    s = fuse(box(-30, 30, -20, 20, 0, E2_FOOT), box(-30, 30, -20, -14, 0, 60))
    # 0.4 x 45 deg chamfer on the bed edge of the mating bottom face (FDM-BASE-01; bed = y -20 in print)
    s = s.cut(prism_yz([(-20.01, -0.01), (-19.6, -0.01), (-20.01, 0.4)], -31, 31))
    s = s.cut(cyl(pilot_d / 2, -21, -13, 0, 35, axis="y"))
    m3_shift = m3_shift or {}
    for i in range(4):
        x, z = e2_hole_xz(i)
        dx, dz = m3_shift.get(i, (0, 0))
        s = s.cut(cyl(M3["clr"][1] / 2, -21, -13, x + dx, z + dz, axis="y"))
    for x in E2_M4X:
        s = s.cut(cyl(m4_d / 2, -1, E2_FOOT + 1, x, E2_M4Y))
    if thin_pocket:                     # mutation: pocket from the front leaving a 0.6 mm wall
        s = s.cut(box(-27, -20, -19.4, -13, 8, 20))
    return s.clean()


def e2_motor():
    """NEMA17 stand-in in its own frame: front face at z = 0, shaft +Z. Body length 40 and M3 depth 4.5 are U."""
    s = fuse(box(-21.15, 21.15, -21.15, 21.15, -40, 0), cyl(11.0, 0, 2.0), cyl(2.5, 0, 24.0))
    for x, y in E2_M3:
        s = s.cut(cyl(M3["tap"] / 2, -4.5, 0.5, x, y))
    return s.clean()


def e2_base(tap_depth=E2_TAP_DEPTH):
    s = box(-40, 40, -30, 30, 0, 15)
    for x in E2_M4X:
        s = s.cut(cyl(M4["tap"] / 2, 15 - tap_depth, 16, x, E2_M4Y))
    return s.clean()


def e2(*, bracket_kw=None, base_kw=None, length=16.0, motor_shift=None) -> Ref:
    br_ports = {"bottom": port("face", (0, 0, 0), (0, 0, -1)),
                "motor_face": port("face", (0, -20, 35), (0, -1, 0)),
                "pilot": port("bore", (0, -20, 35), (0, -1, 0), d=22.0, fit="running")}
    for i in range(4):
        x, z = e2_hole_xz(i)
        br_ports[f"mh{i}"] = port("hole_clear", (x, -14, z), (0, 1, 0), thread="M3", series="medium")
    for i, x in enumerate(E2_M4X):
        br_ports[f"f{i}"] = port("hole_clear", (x, E2_M4Y, E2_FOOT), (0, 0, 1), thread="M4", series="medium")
    base_ports = {"top": port("face", (0, 0, 15), (0, 0, 1))}
    for i, x in enumerate(E2_M4X):
        base_ports[f"t{i}"] = port("hole_tap", (x, E2_M4Y, 15), (0, 0, 1), thread="M4", depth=E2_TAP_DEPTH)
    contracts = {
        "bracket": contract("bracket", (-30, -20, 0), (30, 20, 60), br_ports, up="+Y",
                            features=[{"kind": "hole", "count": 7}]),
        "base": contract("base", (-40, -30, 0), (40, 30, 15), base_ports, process="cnc", material="aluminium 6061",
                         dfma=(False, True, False), features=[{"kind": "hole", "count": 2}]),
    }
    motor_ports = {"face": port("face", (0, 0, 0), (0, 0, 1)), "pilot": port("boss", (0, 0, 0), (0, 0, 1), d=22.0),
                   "shaft": port("shaft", (0, 0, 2), (0, 0, 1), d=5.0)}
    for i, (x, y) in enumerate(E2_M3):
        motor_ports[f"m3_{i}"] = port("hole_tap", (x, y, 0), (0, 0, 1), thread="M3")
    # motor frame in the bracket frame: local z -> -Y?  no: the shaft points +Y through the pilot (motor behind)
    m_motor = _rot_cols((1, 0, 0), (0, 0, -1), (0, 1, 0))
    m_motor[:3, 3] = (0, -20, 35)
    pl = {"base": np.eye(4), "bracket": T_(z=15)}
    pl["motor"] = pl["bracket"] @ m_motor
    if motor_shift is not None:
        pl["motor"] = np.asarray(motor_shift) @ pl["motor"]
    shapes = {"base": e2_base(**(base_kw or {})), "bracket": e2_bracket(**(bracket_kw or {})), "motor": e2_motor()}
    mates = [{"id": "m_base", "type": "face_to_face", "a": "base.top", "b": "bracket.bottom"},
             {"id": "m_face", "type": "face_to_face", "a": "bracket.motor_face", "b": "motor.face"},
             {"id": "m_pilot", "type": "fit", "a": "bracket.pilot", "b": "motor.pilot", "fit": "running"}]
    for i in range(4):
        mates.append({"id": f"c_m{i}", "type": "coaxial", "a": f"bracket.mh{i}", "b": f"motor.m3_{i}"})
    fasteners = [{"id": f"f{i}", "spec": "ISO4762-M4", "head_on": f"bracket.f{i}", "thread_in": f"base.t{i}",
                  "length": length} for i in range(2)]
    nd = node("e2_nema17_mount", ["base", "bracket"], mates, ground="base", fasteners=fasteners,
              fixed_refs={"motor": {"ref": "nema17"}}, order=["base", "bracket", "motor", "f0", "f1"],
              insertion={"bracket": [0, 0, -1], "motor": [0, 1, 0]})
    return Ref("E2", nd, shapes, contracts, pl, ref_ports={"motor": _ports(motor_ports)}, note="NEMA17 mount")


def e2_mutations() -> list[Mutation]:
    return [
        Mutation("E2-M01", "E2", {"FIT-FDM-01": "ERROR"}, lambda: e2(bracket_kw={"pilot_d": 22.2}),
                 "pilot clearance 0.1 instead of running 0.3"),
        Mutation("E2-M02", "E2", {"FAST-CLR-01": "ERROR"}, lambda: e2(bracket_kw={"m4_d": M4["clr"][1] - 0.3}),
                 "M4 clearance hole shrunk by 0.3"),
        Mutation("E2-M03", "E2", {"FDM-WALL-01": "ERROR"}, lambda: e2(bracket_kw={"thin_pocket": True}),
                 "bracket upright thinned to 0.6"),
        Mutation("E2-M04", "E2", {"FAST-LEN-01": "ERROR", "FAST-BLIND-01": "ERROR"}, lambda: e2(length=20.0),
                 "screw too long: bottoms out in the 13 mm tapped hole"),
        Mutation("E2-M05", "E2", {"FAST-ENG-01": "ERROR", "FAST-LEN-01": "ERROR"}, lambda: e2(length=10.0),
                 "screw too short: 4 mm engagement in aluminium (< 2 d)"),
        Mutation("E2-M06", "E2", {"ASM-COAX-01": "ERROR"}, lambda: e2(bracket_kw={"m3_shift": {0: (0.2, 0.0)}}),
                 "motor hole pattern 0.2 off"),
        Mutation("E2-M07", "E2", {"ASM-INT-01": "ERROR"}, lambda: e2(motor_shift=T_(y=0.5)),
                 "motor pushed 0.5 into the bracket"),
        Mutation("E2-M08", "E2", {"FAST-BLIND-01": "ERROR"}, lambda: e2(base_kw={"tap_depth": 5.0}, length=10.0),
                 "CNC tapped length 5 < 1.5 d"),
    ]


# =============================================================================================== E3 hinged box
E3_AX = (-25.0, 34.0)          # hinge axis (y, z), along X
E3_PIN_D = 4.0
S45 = math.sin(math.radians(45))


def e3_box(gusset=True, stop_post=False):
    s = cut(box(-30, 30, -20, 20, 0, 30), box(-28, 28, -18, 18, 2, 31))
    ay, az = E3_AX
    tp = (ay - 4 * S45, az - 4 * S45)                         # tangent point of the 45 deg gusset line
    zw = tp[1] - (-20 - tp[0])                                 # where the 45 deg line meets the wall y = -20
    for x0, x1 in ((-30, -18), (18, 30)):
        k = cyl(4.0, x0, x1, ay, az, axis="x")
        if gusset:
            k = fuse(k, prism_yz([tp, (-20, zw), (-20, az), (ay, az)], x0, x1))
        else:
            k = fuse(k, prism_yz([(ay, az - 1.0), (-20, az - 1.0), (-20, az), (ay, az)], x0, x1))
        s = s.fuse(k)
        s = s.cut(cyl((E3_PIN_D + 2 * GAP["tight"]) / 2, x0 - 1, x1 + 1, ay, az, axis="x"))
    if stop_post:                                              # mutation: a post the lid hits near 100 deg
        s = s.fuse(fuse(box(-5, 5, -33, -30, 0, 70), box(-5, 5, -30, -20, 0, 5)))
    return s.clean()


def e3_lid(bore_d=E3_PIN_D + 2 * GAP["running"]):
    """Lid in its own frame (origin = world (0, 0, 30)): plate z 0..3, middle knuckle on the hinge axis."""
    ay, az = E3_AX[0], E3_AX[1] - 30
    s = box(-30, 30, -20, 20, 0, 3)
    knuckle = cyl(4.0, -17.5, 17.5, ay, az, axis="x")
    foot = prism_yz([(ay - 4 * S45, az - 4 * S45), (ay - 4 * S45 + (az - 4 * S45), 0),
                     (ay + 4 * S45 - (az - 4 * S45), 0), (ay + 4 * S45, az - 4 * S45), (ay, az)], -17.5, 17.5)
    web = box(-17.5, 17.5, ay, -20, 0, 3)
    s = fuse(s, knuckle, foot, web)
    return s.cut(cyl(bore_d / 2, -18.5, 18.5, ay, az, axis="x")).clean()


def e3_pin():
    return cyl(E3_PIN_D / 2, 0, 59)


def e3(*, box_kw=None, lid_kw=None, rng=(0.0, 110.0)) -> Ref:
    ay, az = E3_AX
    box_ports = {"rim": port("face", (0, 0, 30), (0, 0, 1)),
                 "kb_l": port("bore", (-30, ay, az), (-1, 0, 0), x=(0, 1, 0), d=E3_PIN_D, fit="tight"),
                 "kb_r": port("bore", (30, ay, az), (1, 0, 0), x=(0, 1, 0), d=E3_PIN_D, fit="tight"),
                 "hinge": port("bore", (-18, ay, az), (1, 0, 0), x=(0, 1, 0), d=E3_PIN_D, fit="tight")}
    lid_ports = {"seat": port("face", (0, 0, 0), (0, 0, -1)),
                 "kb": port("bore", (-17.5, ay, az - 30), (-1, 0, 0), x=(0, 1, 0), d=E3_PIN_D, fit="running")}
    pin_ports = {"shaft": port("shaft", (0, 0, 0), (0, 0, -1), d=E3_PIN_D)}
    contracts = {"box": contract("box", (-30, -29, 0), (30, 20, 38), box_ports, min_fill=(0.9, 0.9, 0.9)),
                 "lid": contract("lid", (-30, -29, 0), (30, 20, 8), lid_ports, dfma=(True, False, False)),
                 "pin": contract("pin", (-2, -2, 0), (2, 2, 59), pin_ports)}
    m_pin = _rot_cols((0, 1, 0), (0, 0, 1), (1, 0, 0))
    m_pin[:3, 3] = (-29.5, ay, az)
    pl = {"box": np.eye(4), "lid": T_(z=30), "pin": m_pin}
    shapes = {"box": e3_box(**(box_kw or {})), "lid": e3_lid(**(lid_kw or {})), "pin": e3_pin()}
    mates = [{"id": "m_pin", "type": "fit", "a": "box.kb_l", "b": "pin.shaft", "fit": "tight"},
             {"id": "m_hinge", "type": "revolute", "a": "box.hinge", "b": "lid.kb", "range": list(rng)},
             {"id": "m_seat", "type": "face_to_face", "a": "box.rim", "b": "lid.seat"},
             {"id": "m_lid_pin", "type": "fit", "a": "lid.kb", "b": "pin.shaft", "fit": "running"},
             {"id": "m_pin_r", "type": "fit", "a": "box.kb_r", "b": "pin.shaft", "fit": "tight"}]
    nd = node("e3_hinged_box", ["box", "lid", "pin"], mates, ground="box", order=["box", "lid", "pin"],
              insertion={"lid": [0, 0, -1], "pin": [1, 0, 0]})
    return Ref("E3", nd, shapes, contracts, pl, note="hinged box")


def e3_mutations() -> list[Mutation]:
    return [
        Mutation("E3-M01", "E3", {"ASM-MOTION-01": "ERROR"}, lambda: e3(box_kw={"stop_post": True}),
                 "lid motion clash near 100 deg"),
        Mutation("E3-M02", "E3", {"FIT-FDM-01": "ERROR"}, lambda: e3(lid_kw={"bore_d": E3_PIN_D + 2 * GAP["tight"]}),
                 "lid knuckle at tight 0.1 instead of running 0.3"),
        Mutation("E3-M03", "E3", {"FDM-OVH-01": "ERROR"}, lambda: e3(box_kw={"gusset": False}),
                 "knuckle gusset removed: knuckle underside overhangs"),
    ]


# =============================================================================================== E4 Pawbot enclosure
INS = T.FASTENERS["M3"]["insert"]                  # CNCK M3x5.7: hole 4.0, min_wall 1.6, L 5.7 (cnck, V)
INS_DEPTH = INS[2] + 1.0                           # L + 1.0 (FDM-INS-01 / features.py)
INS_OD = T.INSERT_OD["M3"]                         # 4.6: real insert OD (CAD_RULES §12.3 'M3x5.7 ≈ 4.6', cnck, U)
INS_BOSS_R = INS_OD / 2 + INS[1]                   # 3.9: min_wall around the real insert OD (§12.3 / §13)
W = 5.0                                            # shell wall
SCREWS = [(-50.0, -30.0), (50.0, -30.0), (50.0, 30.0), (-50.0, 30.0)]
PCB_C = (-23.5, 0.0)                               # PCB centre: 1.5 mm from the -X inner wall
PCB_Z = 10.0                                       # PCB bottom
PCB_HOLES = [(-26.0, -16.0), (26.0, -16.0), (26.0, 16.0), (-26.0, 16.0)]
USB_Z = PCB_Z + 3.2
USB = (9.5, 3.5)
USB_CLR = 0.2
VENTS_X = (-25, -15, -5, 5, 15, 25)
LIP_H, LIP_T, LIP_GAP_TOP = 3.0, 2.2, 0.5
REBATE_IN, REBATE_OUT = 60 - W - GAP["slip"], 60 - W + LIP_T + GAP["slip"]     # 54.8 .. 57.4


def _ring(xo, yo, xi, yi, z0, z1):
    return cut(box(-xo, xo, -yo, yo, z0, z1), box(-xi, xi, -yi, yi, z0 - 1, z1 + 1))


def e4_bottom(insert_d=INS[0], vents=6, usb=True, usb_dy=0.0, thin_pocket=False, lip_shelf=False):
    s = cut(box(-60, 60, -40, 40, 0, 25), box(-60 + W, 60 - W, -40 + W, 40 - W, 2, 26))
    s = s.fuse(_ring(60 - W + LIP_T, 40 - W + LIP_T, 60 - W, 40 - W, 25, 25 + LIP_H))
    for i, (x, y) in enumerate(SCREWS):
        s = s.fuse(cyl(5.5, 2, 25, x, y))
    for (hx, hy) in PCB_HOLES:
        s = s.fuse(cyl(INS_BOSS_R, 2, PCB_Z, PCB_C[0] + hx, PCB_C[1] + hy))
    for i, (x, y) in enumerate(SCREWS):
        s = s.cut(cyl((insert_d if i == 1 else INS[0]) / 2, 25 - INS_DEPTH, 26, x, y))
    for (hx, hy) in PCB_HOLES:
        s = s.cut(cyl(INS[0] / 2, PCB_Z - INS_DEPTH, PCB_Z + 1, PCB_C[0] + hx, PCB_C[1] + hy))
    for x in VENTS_X[:vents]:
        s = s.cut(box(x - 1, x + 1, 40 - W - 1, 41, 8, 18))
    if usb:
        # keepout rectangle + a 45 deg pitched roof: a 9.9 mm flat roof would be a WARN-band bridge (FDM-BRG-01)
        w2, h2 = USB[0] / 2 + USB_CLR, USB[1] / 2 + USB_CLR
        y0 = usb_dy
        prof = [(y0 - w2, USB_Z - h2), (y0 + w2, USB_Z - h2), (y0 + w2, USB_Z + h2), (y0, USB_Z + h2 + w2),
                (y0 - w2, USB_Z + h2)]
        s = s.cut(prism_yz(prof, -61, -60 + W + 1))
    if thin_pocket:                                   # mutation: outside recess leaving a 0.6 wall
        s = s.cut(box(60 - W + 0.6, 61, -10, 10, 6, 16))
    if lip_shelf:                                     # mutation: an 8 mm shelf sticking out of the +X wall
        s = s.fuse(box(60, 68, -15, 15, 18, 20))
    return s.clean()


def e4_top(rebate_out=REBATE_OUT):
    s = cut(box(-60, 60, -40, 40, 25, 50), box(-60 + W, 60 - W, -40 + W, 40 - W, 24, 47))
    for x, y in SCREWS:
        s = s.fuse(cyl(5.5, 25, 47, x, y))
    s = s.cut(_ring(rebate_out, rebate_out - 20, REBATE_IN, REBATE_IN - 20, 24, 25 + LIP_H + LIP_GAP_TOP))
    cb_d, cb_depth = M3["cbore"][1], 50 - (25 + 2.8)          # DIN974/MH 6.5; seat 2.8 above the split
    for x, y in SCREWS:
        s = s.cut(cyl(cb_d / 2, 50 - cb_depth, 51, x, y))
        s = s.cut(cyl(M3["clr"][1] / 2, 24, 50 - cb_depth + 0.01, x, y))
    return s.clean()


def e4_pcb():
    s = box(-30, 30, -20, 20, 0, 1.6)
    for x, y in PCB_HOLES:
        s = s.cut(cyl(M3["clr"][0] / 2, -1, 3, x, y))
    return s.clean()


def e4(*, bottom_kw=None, top_kw=None, length=8.0, pcb_dx=0.0, budget=((-62, -42, 0), (62, 42, 52)),
       usb_port_dy=0.0) -> Ref:
    w2 = USB_CLR
    b_ports = {"split": port("face", (0, 0, 25), (0, 0, 1)),
               "pcb_seat": port("face", (PCB_C[0], PCB_C[1], PCB_Z), (0, 0, 1)),
               "lip": port("lip", (0, 0, 25), (0, 0, 1)),
               "usb_c": port("keepout", (-60, usb_port_dy, USB_Z), (-1, 0, 0), x=(0, 1, 0), size=list(USB),
                             clearance=w2, depth=W)}
    for i, (x, y) in enumerate(SCREWS):
        b_ports[f"ins_s{i}"] = port("hole_insert", (x, y, 25), (0, 0, 1), insert="CNCK-M3x5.7", boss="auto")
    for i, (hx, hy) in enumerate(PCB_HOLES):
        b_ports[f"ins_p{i}"] = port("hole_insert", (PCB_C[0] + hx, PCB_C[1] + hy, PCB_Z), (0, 0, 1),
                                    insert="CNCK-M3x5.7", boss="auto")
    t_ports = {"split": port("face", (0, 0, 25), (0, 0, -1)), "groove": port("groove", (0, 0, 25), (0, 0, -1))}
    for i, (x, y) in enumerate(SCREWS):
        t_ports[f"cb{i}"] = port("cbore", (x, y, 50), (0, 0, 1), thread="M3", series="medium")
    contracts = {
        "bottom_shell": contract("bottom_shell", (-60, -40, 0), (60, 40, 25 + LIP_H), b_ports,
                                 features=[{"kind": "lip", "count": 1}, {"kind": "vent_slot", "count": 6}],
                                 min_fill=(0.95, 0.95, 0.9)),
        "top_shell": contract("top_shell", (-60, -40, 25), (60, 40, 50), t_ports, up="-Z", min_fill=(0.95, 0.95, 0.9)),
    }
    pcb_ports = {"bottom": port("face", (0, 0, 0), (0, 0, -1)),
                 "usb": port("keepout", (-30, 0, 3.2), (-1, 0, 0), x=(0, 1, 0), size=list(USB),
                             meta={"depth_in": 0.5, "depth_out": 15.0})}
    for i, (x, y) in enumerate(PCB_HOLES):
        pcb_ports[f"h{i}"] = port("hole_clear", (x, y, 1.6), (0, 0, 1), thread="M3", series="fine")
    pl = {"bottom_shell": np.eye(4), "top_shell": np.eye(4), "pcb": T_(PCB_C[0] + pcb_dx, PCB_C[1], PCB_Z)}
    shapes = {"bottom_shell": e4_bottom(**(bottom_kw or {})), "top_shell": e4_top(**(top_kw or {})),
              "pcb": e4_pcb()}
    mates = [{"id": "m_split", "type": "face_to_face", "a": "bottom_shell.split", "b": "top_shell.split"},
             {"id": "m_pcb", "type": "seat", "a": "bottom_shell.pcb_seat", "b": "pcb.bottom"},
             {"id": "m_lip", "type": "fit", "a": "bottom_shell.lip", "b": "top_shell.groove", "fit": "slip"}]
    for i in range(4):
        mates.append({"id": f"c_p{i}", "type": "coaxial", "a": f"pcb.h{i}", "b": f"bottom_shell.ins_p{i}"})
    fasteners = [{"id": f"f{i}", "spec": "ISO4762-M3", "head_on": f"top_shell.cb{i}",
                  "thread_in": f"bottom_shell.ins_s{i}", "via": "CNCK-M3x5.7", "length": length} for i in range(4)]
    gaps = [{"id": "g_pcb_wall", "between": ["pcb.usb", "bottom_shell.usb_c"], "nominal": 1.5}]
    nd = node("e4_pawbot_shell", ["bottom_shell", "top_shell"], mates, ground="bottom_shell", fasteners=fasteners,
              fixed_refs={"pcb": {"ref": "pcb:pawbot_main"}}, gaps=gaps, budget=budget,
              order=["bottom_shell", "pcb", "top_shell", "f0", "f1", "f2", "f3"],
              insertion={"pcb": [0, 0, -1], "top_shell": [0, 0, -1]}, nested=[{"part": "pcb", "in": "bottom_shell"}])
    return Ref("E4", nd, shapes, contracts, pl, ref_ports={"pcb": _ports(pcb_ports)}, note="Pawbot enclosure")


def e4_mutations() -> list[Mutation]:
    return [
        Mutation("E4-M01", "E4", {"FDM-WALL-01": "ERROR"}, lambda: e4(bottom_kw={"thin_pocket": True}),
                 "shell wall thinned to 0.6"),
        Mutation("E4-M02", "E4", {"FDM-INS-01": "ERROR"}, lambda: e4(bottom_kw={"insert_d": 3.6}),
                 "insert hole 3.6 instead of 4.0"),
        Mutation("E4-M03", "E4", {"PART-SPEC-02": "ERROR"}, lambda: e4(bottom_kw={"vents": 5}),
                 "vent slot deleted (5 of 6)"),
        Mutation("E4-M04", "E4", {"ASM-KEEPOUT-01": "ERROR", "PART-PORT-01": "ERROR"},
                 lambda: e4(bottom_kw={"usb": False}), "USB-C opening missing: PCB keepout blocked"),
        Mutation("E4-M05", "E4", {"FDM-OVH-01": "ERROR"}, lambda: e4(bottom_kw={"lip_shelf": True}),
                 "8 mm shelf overhang on the outer wall"),
        Mutation("E4-M06", "E4", {"FAST-LEN-01": "ERROR", "ASM-FAST-01": "ERROR"}, lambda: e4(length=10.0),
                 "wrong screw length: M3x10 bottoms out in the insert hole"),
        Mutation("E4-M07", "E4", {"ASM-ENV-01": "ERROR"}, lambda: e4(budget=((-62, -42, 0), (62, 42, 48))),
                 "sub-assembly envelope budget exceeded"),
        Mutation("E4-M08", "E4", {"FIT-FDM-01": "ERROR"}, lambda: e4(top_kw={"rebate_out": REBATE_OUT - 0.1}),
                 "lip gap 0.1 instead of slip 0.2"),
        Mutation("E4-M09", "E4", {"ASM-PCB-01": "ERROR"}, lambda: e4(pcb_dx=-1.0),
                 "PCB 0.5 mm from the wall (< 1.0)"),
        Mutation("E4-M10", "E4", {"ASM-PCB-01": "ERROR"}, lambda: e4(bottom_kw={"usb_dy": 0.5}, usb_port_dy=0.5),
                 "USB-C opening 0.5 off the connector"),
        Mutation("E4-M11", "E4", {"FAST-ENG-01": "ERROR"}, lambda: e4(length=6.0),
                 "M3x6: 3.2 mm in a 5.7 mm insert (< L - 0.5)"),
    ]


# =============================================================================================== E5 shaft + 2x 608
B608 = (8.0, 22.0, 7.0)                    # bearing_608 d x D x B (CAD_RULES §12.6, S)
SEAT_D = 21.96                             # 0.02 radial interference, modelled (press_fit, CAD_RULES §13)
BLOCK_X = (-30.0, 30.0)
E5_AXIS_Z = 15 + 30.0
E5_M4Y = (-22.0, 22.0)
E5_TAP = 13.0


def press_volume(D: float, seat_d: float, width: float) -> float:
    """Engine-style analytic press-fit overlap: annulus between the seat and the bearing OD over the width."""
    return math.pi * ((D / 2) ** 2 - (seat_d / 2) ** 2) * width


def e5_block(seat_d=SEAT_D, seat_dz=0.0):
    s = fuse(box(-8, 8, -30, 30, 0, 6), box(-8, 8, -15, 15, 0, 44))
    s = s.cut(cyl(seat_d / 2, -9, 9, 0, 30 + seat_dz, axis="x"))
    for y in E5_M4Y:
        s = s.cut(cyl(M4["clr"][1] / 2, -1, 7, 0, y))
    return s.clean()


def e5_base():
    s = box(-60, 60, -30, 30, 0, 15)
    for x in BLOCK_X:
        for y in E5_M4Y:
            s = s.cut(cyl(M4["tap"] / 2, 15 - E5_TAP, 16, x, y))
    return s.clean()


def e5_bearing():
    d, D, B = B608
    return cut(cyl(D / 2, -B / 2, B / 2), cyl(d / 2, -B / 2 - 1, B / 2 + 1))


def e5_shaft():
    return cyl(4.0, -50, 50)


def e5(*, block_r_kw=None, shaft_shift=(0, 0, 0), length=16.0, fit_l=("fit", "H7/k6")) -> Ref:
    blk_ports = {"bottom": port("face", (0, 0, 0), (0, 0, -1)),
                 "seat": port("bore", (0, 0, 30), (1, 0, 0), x=(0, 1, 0), d=22.0)}
    for i, y in enumerate(E5_M4Y):
        blk_ports[f"h{i}"] = port("hole_clear", (0, y, 6), (0, 0, 1), thread="M4", series="medium")
    base_ports = {}
    for j, x in enumerate(BLOCK_X):
        base_ports[f"top{j}"] = port("face", (x, 0, 15), (0, 0, 1))
        for i, y in enumerate(E5_M4Y):
            base_ports[f"t{j}{i}"] = port("hole_tap", (x, y, 15), (0, 0, 1), thread="M4", depth=E5_TAP)
    alu = "aluminium 6061"
    contracts = {
        "base": contract("base", (-60, -30, 0), (60, 30, 15), base_ports, process="cnc", material=alu),
        "block_l": contract("block_l", (-8, -30, 0), (8, 30, 44), blk_ports, process="cnc", material=alu),
        "block_r": contract("block_r", (-8, -30, 0), (8, 30, 44), blk_ports, process="cnc", material=alu),
        "shaft": contract("shaft", (-4, -4, -50), (4, 4, 50),
                          {"journal_l": port("shaft", (0, 0, -30), (0, 0, -1), d=8.0),
                           "journal_r": port("shaft", (0, 0, 30), (0, 0, 1), d=8.0)},
                          process="cnc", material="steel", dfma=(True, True, False)),
    }
    brg_ports = _ports({"od": port("shaft", (0, 0, 0), (0, 0, -1), d=B608[1]),
                        "bore": port("bore", (0, 0, 0), (0, 0, -1), d=B608[0])})
    rot = _rot_cols((0, 1, 0), (0, 0, 1), (1, 0, 0))            # local z -> world +X
    pl = {"base": np.eye(4), "block_l": T_(BLOCK_X[0], 0, 15), "block_r": T_(BLOCK_X[1], 0, 15)}
    for side, x in (("l", BLOCK_X[0]), ("r", BLOCK_X[1])):
        m = rot.copy()
        m[:3, 3] = (x, 0, E5_AXIS_Z)
        pl[f"bearing_{side}"] = m
    m = rot.copy()
    m[:3, 3] = (shaft_shift[0], shaft_shift[1], E5_AXIS_Z + shaft_shift[2])
    pl["shaft"] = m
    shapes = {"base": e5_base(), "block_l": e5_block(), "block_r": e5_block(**(block_r_kw or {})),
              "bearing_l": e5_bearing(), "bearing_r": e5_bearing(), "shaft": e5_shaft()}
    mates = [{"id": "m_bl", "type": "face_to_face", "a": "base.top0", "b": "block_l.bottom"},
             {"id": "m_br", "type": "face_to_face", "a": "base.top1", "b": "block_r.bottom"},
             {"id": "p_l", "type": "press_fit", "a": "block_l.seat", "b": "bearing_l.od"},
             {"id": "p_r", "type": "press_fit", "a": "block_r.seat", "b": "bearing_r.od"},
             {"id": "f_l", "type": fit_l[0], "a": "bearing_l.bore", "b": "shaft.journal_l", "fit": fit_l[1]},
             {"id": "f_r", "type": "fit", "a": "bearing_r.bore", "b": "shaft.journal_r", "fit": "H7/k6"}]
    fasteners = []
    for j, blk in enumerate(("block_l", "block_r")):
        for i in range(2):
            fasteners.append({"id": f"f{j}{i}", "spec": "ISO4762-M4", "head_on": f"{blk}.h{i}",
                              "thread_in": f"base.t{j}{i}", "length": length})
    vol = press_volume(B608[1], SEAT_D, B608[2])
    nd = node("e5_shaft_bearings", ["base", "block_l", "block_r", "shaft"], mates, ground="base",
              fasteners=fasteners, fixed_refs={"bearing_l": {"ref": "bearing_608"}, "bearing_r": {"ref": "bearing_608"}},
              overlaps=[{"mate": "p_l", "volume_mm3": vol}, {"mate": "p_r", "volume_mm3": vol}],
              order=["base", "block_l", "bearing_l", "block_r", "bearing_r", "shaft"],
              insertion={"block_l": [0, 0, -1], "block_r": [0, 0, -1], "bearing_l": [-1, 0, 0],
                         "bearing_r": [-1, 0, 0], "shaft": [-1, 0, 0]})
    r = Ref("E5", nd, shapes, contracts, pl, ref_ports={"bearing_l": brg_ports, "bearing_r": brg_ports},
            note="shaft + 2x 608")
    r.expected_check_fail["FIT-PRESS-01"] = ("machined press fit: CAD_RULES has no E / nu / S_y table, so the "
                                            "Lame hoop-stress check cannot be evaluated (UNVERIFIED)")
    return r


def e5_mutations() -> list[Mutation]:
    return [
        Mutation("E5-M01", "E5", {"ASM-INT-01": "ERROR"}, lambda: e5(block_r_kw={"seat_d": 21.90}),
                 "press fit outside the 0.8-1.2 band (seat 21.90)"),
        Mutation("E5-M02", "E5", {"ASM-CONTACT-01": "ERROR"}, lambda: e5(block_r_kw={"seat_d": 22.0}),
                 "press fit lost (seat 22.00: no interference)"),
        Mutation("E5-M03", "E5", {"ASM-INT-01": "ERROR", "ASM-COAX-01": "ERROR"},
                 lambda: e5(shaft_shift=(0, 0.2, 0)), "shaft 0.2 off the bearing axis"),
        Mutation("E5-M04", "E5", {"ASM-COAX-01": "ERROR"}, lambda: e5(block_r_kw={"seat_dz": 0.3}),
                 "right bearing seat 0.3 off axis"),
        Mutation("E5-M05", "E5", {"FAST-LEN-01": "ERROR"}, lambda: e5(length=20.0), "M4x20 bottoms out"),
        Mutation("E5-M06", "E5", {"FIT-ISO286-01": "ERROR"}, lambda: e5(fit_l=("press_fit", "H7/g6")),
                 "clearance class H7/g6 declared on a press_fit mate"),
    ]


# =============================================================================================== E6 hierarchical
def e6_cover(peg=False, skirt_gap=0.5):
    xi, yi = 30 + skirt_gap, 20 + skirt_gap                    # skirt 2.5 thick (>= 2.0, FDM-FEAT-01)
    s = fuse(box(-33, 33, -23, 23, 0, 3), cut(box(-33, 33, -23, 23, -6, 0.5), box(-xi, xi, -yi, yi, -7, 1)))
    if peg:
        s = s.fuse(cyl(2.0, -4, 0.5, 0, 0))
    return s.clean()


def e6(*, cover_kw=None, cover_dz=0.0) -> Ref:
    child = e1()
    pre = "stack__"
    shapes = {pre + k: v for k, v in child.shapes.items()}
    pl = {pre + k: v for k, v in child.placements.items()}
    contracts = {}
    for k, c in child.contracts.items():
        contracts[pre + k] = c.model_copy(update={"part": pre + k})
    top = contracts[pre + "top"]
    tp = dict(top.ports)
    tp["up"] = Port.model_validate(port("face", (0, 0, 5), (0, 0, 1)))
    contracts[pre + "top"] = top.model_copy(update={"ports": tp})
    contracts["cover"] = contract("cover", (-33, -23, -6), (33, 23, 3),
                                  {"seat": port("face", (0, 0, 0), (0, 0, -1))}, up="-Z")
    shapes["cover"] = e6_cover(**(cover_kw or {}))
    pl["cover"] = T_(z=20 + cover_dz)
    mates = [{"id": "m_cover", "type": "seat", "a": f"{pre}top.up", "b": "cover.seat"}]
    nd = node("e6_root", ["cover"], mates, ground=pre + "base", children=["stack"], order=["cover"],
              insertion={"cover": [0, 0, -1]})
    r = Ref("E6", nd, shapes, contracts, pl, frozen={"stack": [pre + k for k in child.shapes]},
            note="E1 frozen as child + cover")
    r.part_only = ["cover"]                         # leaves of the frozen child were checked in E1
    return r


def e6_mutations() -> list[Mutation]:
    return [
        Mutation("E6-M01", "E6", {"ASM-INT-01": "ERROR"}, lambda: e6(cover_kw={"peg": True}),
                 "cover peg clashes with a leaf of the frozen child (cross-boundary)"),
        Mutation("E6-M02", "E6", {"ASM-INT-01": "ERROR", "ASM-CONTACT-01": "ERROR"}, lambda: e6(cover_dz=-0.5),
                 "cover 0.5 into the child's top plate"),
    ]


# =============================================================================================== E7 coupon
def _wedge(x0, y0, theta_deg, h=6.0, w=4.0, depth=8.0, z0=3.0):
    """Overhang test face tilted theta from vertical; a 2 mm vertical end face keeps the tip blunt (no
    knife edge that FDM-WALL-01 would rightly call thin)."""
    dx = h * math.tan(math.radians(theta_deg))
    return prism_xz([(x0, z0), (x0 + w, z0), (x0 + w + dx, z0 + h), (x0 + w + dx, z0 + h + 2), (x0, z0 + h + 2)],
                    y0, y0 + depth)


def _bridge(x0, y0, span, depth=8.0, z0=3.0):
    """Two 3 mm pillars, a 3 mm roof over `span` (a 2.0 roof sits on the FDM-FEAT-01 voxel aliasing limit)."""
    return fuse(box(x0, x0 + 3, y0, y0 + depth, z0, z0 + 8),
                box(x0 + 3 + span, x0 + 6 + span, y0, y0 + depth, z0, z0 + 8),
                box(x0, x0 + 6 + span, y0, y0 + depth, z0 + 5, z0 + 8))


def e7_coupon(overhangs=(40, 45), bridges=(5, 10)):
    s = box(-60, 60, -25, 25, 0, 3)
    gaps = (0.0, 0.05, 0.10, 0.15, 0.20, 0.30, 0.40, 0.50)       # CAD_RULES §2 coupon gaps
    for i, g in enumerate(gaps):
        s = s.cut(cyl((5.0 + 2 * g) / 2, -1, 4, -52 + 8 * i, -18))
    for i, x in enumerate((-52, -44)):
        s = s.fuse(cyl(2.5, 3, 11, x, -6))                       # 5 mm test pegs
    for i, sz in enumerate(("M2", "M2.5", "M3", "M4", "M5")):
        s = s.cut(cyl(T.FASTENERS[sz]["clr"][1] / 2, -1, 4, -32 + 8 * i, -6))
    for i, sz in enumerate(("M2.5", "M3")):                    # tap holes >= 2.0 (M2's 1.6 would be FDM-HOLE-01)
        s = s.cut(cyl(T.FASTENERS[sz]["tap"] / 2, -1, 4, 12 + 8 * i, -6))
    s = s.fuse(cyl(INS_BOSS_R, 3, 9, 34, -6))                  # M3 insert test boss (wall 1.6 around the OD)
    s = s.cut(cyl(INS[0] / 2, 9 - INS_DEPTH, 10, 34, -6))
    x = -55
    for th in overhangs:
        s = s.fuse(_wedge(x, 6, th))
        x += 14
    x = 10
    for sp in bridges:
        s = s.fuse(_bridge(x, 6, sp))
        x += 12 + sp
    return s.clean()


def e7(*, coupon_kw=None) -> Ref:
    ports = {"bottom": port("face", (0, 0, 0), (0, 0, -1)),
             "ins": port("hole_insert", (34, -6, 9), (0, 0, 1), insert="CNCK-M3x5.7", boss="auto")}
    c = {"coupon": contract("coupon", (-60, -25, 0), (60, 25, 13), ports, min_fill=(0.9, 0.9, 0.5))}
    nd = node("e7_coupon", ["coupon"], [], ground="coupon", order=["coupon"])
    r = Ref("E7", nd, {"coupon": e7_coupon(**(coupon_kw or {}))}, c, {"coupon": np.eye(4)},
            note="calibration-coupon geometry, default profile")
    if 10 in (coupon_kw or {}).get("bridges", (5, 10)):
        r.expected_warn["FDM-BRG-01"] = "the coupon's 10 mm bridge is in the 5-10 WARN band by design (CAD_RULES §2)"
    return r


def e7_mutations() -> list[Mutation]:
    out = []
    for th in (50, 55, 60):
        out.append(Mutation(f"E7-OVH{th}", "E7", {"FDM-OVH-01": "ERROR"},
                            (lambda th=th: e7(coupon_kw={"overhangs": (40, th)})), f"coupon overhang {th} deg"))
    for sp in (15, 20):
        out.append(Mutation(f"E7-BRG{sp}", "E7", {"FDM-BRG-01": "ERROR"},
                            (lambda sp=sp: e7(coupon_kw={"bridges": (5, sp)})), f"coupon bridge {sp} mm"))
    out.append(Mutation("E7-BRG7", "E7", {"FDM-BRG-01": "WARN"}, lambda: e7(coupon_kw={"bridges": (7,)}),
                        "coupon bridge 7 mm (WARN band 5-10)"))
    return out


def mutations() -> list[Mutation]:
    return e2_mutations() + e3_mutations() + e4_mutations() + e5_mutations() + e6_mutations() + e7_mutations()
