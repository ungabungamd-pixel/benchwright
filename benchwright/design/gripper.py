"""The claw: a two-jaw geared gripper under the frame for picking up litter, sized from the heaviest item it must hold.

How it works (one servo, three gears):

    servo pinion (Zp teeth) -> jaw A gear (Zj teeth) <-> jaw B gear (Zj teeth)

The servo turns jaw A through a reduction Zj / Zp; jaw A's gear meshes jaw B's gear 1:1, so the jaws close together
and centre the item between them. TPU pads on the jaw tips hold by friction.

Sizing, each step an engcalc calculator where one exists:

    grip force per jaw   F = m g n SF / (2 mu)      two pads squeeze the item; friction carries its weight
                         n = load factor (2 g: a hard climb or a gust), SF = 1.5, mu = 0.6 (TPU on plastic,
                         dry; wet or dusty litter is lower, which SF covers)
    jaw torque           T_j = F L_c                 L_c = pivot to pad centre                beam_cantilever_point_load
    torque at the pinion T_s = (T_j + T_j / eta) / (Zj/Zp) / eta                            gear_train_ratio (x2)
    servo                stall torque x 0.8 (a 5 V rail sags under stall) >= 1.15 x T_s, travel <= 90 degrees
    jaw bending          sigma = M c / I at the root of the jaw arm                         bending_stress
    pivot pin            M3 screw in single shear, bearing on the printed jaw               pin_shear_bearing
    downward camera      what one pixel covers on the ground at the approach height          ground_sample_distance
    balance              CG with and without the item, item caught off-centre by half a pad   center_of_mass

Every choice is a search over the catalog (servos x reductions): the lightest servo that holds the heaviest item
with margin wins; ties go to the cheaper one.
"""
from __future__ import annotations

import math

import cadquery as cq

from .catalog import LocalCatalog
from .ledger import Ledger
from .state import BomLine, Design

G = 9.80665
LOAD_FACTOR = 2.0          # n: vertical acceleration the grip must survive, in g (assumption, stated)
SF = 1.5                   # safety factor on the grip (assumption)
MU = 0.6                   # TPU pad on plastic / aluminium, dry (assumption; typical 0.5-0.8)
ETA_MESH = 0.9             # printed spur gear mesh efficiency (assumption)
SERVO_DERATE = 0.8         # the rated stall torque is at 4.8-5 V on a bench; on the drone's rail use 80 %
MARGIN = 1.15              # required torque margin after the derate
MODULE = 1.0               # gear module, mm
JAW_TEETH = 20             # pitch radius 10 mm
PINIONS = (20, 10, 8)      # pinion teeth to try: 1:1, 2:1, 2.5:1
APPROACH_M = 1.5           # height the pilot lines up the claw from, looking through the downward camera
TARGET_MM = 30.0           # smallest item to recognise: a bottle cap
MIN_PX = 8                 # pixels across the smallest item to see what it is
PAD_W = 20.0               # pad width along y (the item can sit half a pad off centre)
JAW_T = 6.0                # jaw thickness (y), printed
ARM_W = 9.0                # jaw arm section width in its plane
ITEM_W = 56.0              # the item drawn in the claw: a crushed can, 56 mm across
JAW_ALLOW_FRAC = 0.25      # allowed jaw stress: a quarter of the frame filament's XY tensile strength (assumption;
                           # across layers is weaker, and the jaw is printed in the frame material)


def litter_items(max_g: float) -> list[dict]:
    """The range the claw is sized for, lightest to heaviest (typical masses; the heaviest is the request's)."""
    items = [("bottle cap", 2, 30), ("cigarette pack", 6, 55), ("coffee cup", 12, 90), ("crushed can", 15, 65),
             ("empty 500 ml bottle", 25, 65), ("snack bag", 8, 120), ("half-full can", 150, 66)]
    out = [{"item": n, "mass_g": m, "width_mm": w} for n, m, w in items if m <= max_g]
    if not out or out[-1]["mass_g"] < max_g:
        out.append({"item": "heaviest item asked for", "mass_g": max_g, "width_mm": 66})
    return sorted(out, key=lambda x: x["mass_g"])


def geometry(open_mm: float) -> dict:
    """Jaw length and opening angle for the widest item. Pivots at x = +-r (gear pitch radius)."""
    r = MODULE * JAW_TEETH / 2
    L = 72.0                                   # pivot to tip
    a0 = -math.degrees(math.asin(r / L))       # closed: tips meet on the centre line
    s = (open_mm / 2 - r) / L
    phi = math.degrees(math.asin(min(0.99, s))) - a0
    hold = math.degrees(math.asin((ITEM_W / 2 + 2.4 - r) / L))      # jaws on a crushed can, pads touching
    return {"r_mm": r, "L_mm": L, "Lc_mm": 0.75 * L, "closed_deg": round(a0, 2), "open_deg": round(phi, 2),
            "hold_deg": round(hold, 2),
            "depth_mm": round(L * math.cos(math.radians(a0)) + r + 6, 1)}


def size(design: Design, cat: LocalCatalog, ledger: Ledger) -> dict:
    spec = design.spec
    m = spec.payload_g / 1000
    geo = geometry(spec.grip_open_mm or 80)
    F = m * G * LOAD_FACTOR * SF / (2 * MU)
    ledger.emit("calc_inline", name="grip force per jaw", formula="F = m g n SF / (2 mu)",
                inputs={"m": f"{spec.payload_g:g} g", "n": LOAD_FACTOR, "SF": SF, "mu": MU}, outputs={"F": f"{F:.2f} N"})
    Lc = geo["Lc_mm"] / 1000
    fil = cat.filament(spec.frame_material)          # the jaws are printed in the frame material
    jm = ledger.calc("materials.filament_properties", {"material": fil["engcalc"]})
    E_gpa, allow_mpa = jm["tensile_modulus_xy"] / 1000, jm["tensile_strength_xy"] * JAW_ALLOW_FRAC
    cant = ledger.calc("mechanics_solids.beam_cantilever_point_load",
                       {"load": f"{F:.6f} N", "length": f"{geo['L_mm']} mm", "a": f"{geo['Lc_mm']:.3f} mm",
                        "youngs_modulus": f"{E_gpa:.4f} GPa", "i": f"{JAW_T * ARM_W ** 3 / 12:.4f} mm^4"})
    Tj = cant["m_max"]                              # moment at the pivot = F L_c
    bend = ledger.calc("mechanics_solids.bending_stress", {"moment": f"{Tj:.8f} N*m",
                       "i": f"{JAW_T * ARM_W ** 3 / 12:.4f} mm^4", "c": f"{ARM_W / 2} mm"})
    pin = ledger.calc("mechanics_solids.pin_shear_bearing", {"force": f"{F:.6f} N", "diameter": "3 mm",
                      "shear_planes": "single", "plate_thickness": f"{JAW_T} mm"})
    # jaw B's torque has to pass through the A-B mesh: what jaw A's gear must put in to deliver T_j to jaw B
    mesh = ledger.calc("machine_elements.gear_train_ratio", {"driver_teeth": [JAW_TEETH], "driven_teeth": [JAW_TEETH],
                       "input_speed": "1 rpm", "input_torque": f"{Tj / ETA_MESH:.8f} N*m",
                       "stage_efficiency": ETA_MESH})
    assert abs(mesh["output_torque"] - Tj) < 1e-6 * max(Tj, 1e-9)
    T_gear_a = Tj + Tj / ETA_MESH                   # jaw A holds its own item side and drives jaw B
    options = []
    for zp in PINIONS:
        red = ledger.calc("machine_elements.gear_train_ratio", {"driver_teeth": [zp], "driven_teeth": [JAW_TEETH],
                          "input_speed": "1 rpm", "input_torque": "1 N*m", "stage_efficiency": ETA_MESH})
        ratio = red["reduction_ratio"]
        Ts = T_gear_a / red["output_torque"]          # pinion torque for T_gear_a at jaw A (output per 1 N*m in)
        travel = geo["open_deg"] * ratio
        for sv in cat.parts("servos"):
            have = sv["torque_kgcm"] * G / 100 * SERVO_DERATE
            options.append({"servo": sv, "pinion": zp, "ratio": ratio, "need_nm": Ts, "have_nm": have,
                            "margin": have / Ts, "travel_deg": travel,
                            "ok": have >= MARGIN * Ts and travel <= 90.0})
    good = sorted([o for o in options if o["ok"]], key=lambda o: (o["servo"]["mass_g"], o["servo"]["price"],
                                                                  -o["margin"]))
    pick = good[0] if good else max(options, key=lambda o: o["margin"])
    sv = pick["servo"]
    design.parts["servo"] = sv
    lose = []
    best_per = {}
    for o in options:                              # each other servo at its best reduction, nearest misses first
        k = o["servo"]["id"]
        if k == sv["id"]:
            continue
        if k not in best_per or (o["ok"], o["margin"]) > (best_per[k]["ok"], best_per[k]["margin"]):
            best_per[k] = o
    for o in sorted(best_per.values(), key=lambda o: (not o["ok"], -o["margin"])):
        why = (f"needs {MARGIN * o['need_nm'] * 100 / G:.2f} kg-cm with margin, has {o['have_nm'] * 100 / G:.2f} "
               "after the derate" if o["have_nm"] < MARGIN * o["need_nm"] else
               f"jaws need {o['travel_deg']:.0f} degrees of servo travel (limit 90)" if o["travel_deg"] > 90 else
               f"works, but {o['servo']['mass_g']:g} g vs {sv['mass_g']:g} g" if o["servo"]["mass_g"] > sv["mass_g"]
               else f"works, but costs ${o['servo']['price']:g}")
        lose.append({"name": f"{o['servo']['name']} ({JAW_TEETH}:{o['pinion']} gears)", "why": why,
                     "margin": round(o["margin"], 2)})
    # downward camera and rangefinder
    cam = gsd = None
    cam_alts = []
    if spec.down_camera:
        for c in cat.parts("down_cameras"):           # widest view that still resolves a bottle cap wins
            r = ledger.calc("optics_cameras.ground_sample_distance",
                            {"focal_length": f"{c['focal_mm']} mm", "distance": f"{APPROACH_M} m",
                             "image_width_px": c["px"][0], "image_height_px": c["px"][1],
                             "sensor_width": f"{c['sensor_w_mm']} mm"})
            px = TARGET_MM / r["gsd"]
            if cam is None and px >= MIN_PX:
                cam, gsd = c, r
            else:
                cam_alts.append({"name": c["name"], "why": f"a bottle cap spans {px:.1f} px at {APPROACH_M:g} m "
                                 f"(need {MIN_PX})" if px < MIN_PX else f"narrower view "
                                 f"({r['footprint_width']:.1f} m wide) than the lens chosen"})
        if cam is None:
            c = cat.parts("down_cameras")[-1]
            cam = c
            gsd = ledger.calc("optics_cameras.ground_sample_distance",
                              {"focal_length": f"{c['focal_mm']} mm", "distance": f"{APPROACH_M} m",
                               "image_width_px": c["px"][0], "image_height_px": c["px"][1],
                               "sensor_width": f"{c['sensor_w_mm']} mm"})
        design.parts["down_camera"] = cam
    tof = cat.parts("rangefinders")[0] if spec.gripper else None
    if tof:
        design.parts["rangefinder"] = tof
    g = {"geometry": geo, "grip_force_n": round(F, 3), "jaw_torque_nm": round(Tj, 5), "servo_torque_nm": round(
        pick["need_nm"], 5), "servo_have_nm": round(pick["have_nm"], 5), "servo_margin": round(pick["margin"], 3),
        "pinion_teeth": pick["pinion"], "jaw_teeth": JAW_TEETH, "ratio": round(pick["ratio"], 3),
        "servo_travel_deg": round(pick["travel_deg"], 1), "jaw_stress_mpa": round(bend["stress"] / 1e6, 2),
        "jaw_allow_mpa": round(allow_mpa, 2), "jaw_material": spec.frame_material, "pin_shear_mpa": round(pin["shear_stress"] / 1e6, 2),
        "pin_bearing_mpa": round(pin["bearing_stress"] / 1e6, 2), "items": litter_items(spec.payload_g),
        "alternatives": lose[:5], "camera_alternatives": cam_alts, "assumptions": {"load_factor_g": LOAD_FACTOR, "safety_factor": SF, "mu": MU,
                                                   "mesh_eff": ETA_MESH, "servo_derate": SERVO_DERATE}}
    if gsd:
        px = TARGET_MM / gsd["gsd"]
        g.update(gsd_mm=round(gsd["gsd"], 2), footprint_m=[round(gsd["footprint_width"], 2),
                 round(gsd["footprint_height"], 2)], px_on_cap=round(px, 1), approach_m=APPROACH_M)
    design.numbers["gripper"] = g
    _checks(design, g, cam, tof)
    ledger.emit("gripper", servo=sv["name"], ratio=g["ratio"], margin=g["servo_margin"], grip_n=g["grip_force_n"])
    return g


def _ubec(design: Design) -> dict:
    """The servo's own UBEC, picked from the catalog for a full pack and a stalled servo."""
    from .power_ratings import servo_ubec
    return servo_ubec(design)


def screen_extra(design: Design) -> tuple[float, float, float]:
    """(grams, dollars, watts) of the claw's bought parts for the propulsion screen. The printed claw's mass
    joins through the mass loop like the rest of the frame."""
    P = design.parts
    u = _ubec(design)
    parts = [P["servo"], u] + [P[k] for k in ("down_camera", "rangefinder") if P.get(k)]
    w = P["servo"]["hold_a"] * 5.0 / u["eff"] + sum(P[k]["i_a"] * 5.0 for k in ("down_camera", "rangefinder") if P.get(k))
    return (round(sum(p["mass_g"] for p in parts), 2), round(sum(p["price"] for p in parts), 2), round(w, 3))


def _checks(design: Design, g: dict, cam, tof) -> None:
    sp = design.spec
    design.check("GRIP-TORQUE", g["servo_margin"] >= MARGIN,
                 f"servo gives {g['servo_have_nm'] * 100 / G:.2f} kg-cm through a {g['jaw_teeth']}:"
                 f"{g['pinion_teeth']} reduction against {g['servo_torque_nm'] * 100 / G:.2f} kg-cm needed to hold "
                 f"{sp.payload_g:g} g at {LOAD_FACTOR:g} g (margin {g['servo_margin']:.2f}, needs {MARGIN})",
                 "chassis", value=g["servo_margin"], limit=MARGIN)
    design.check("GRIP-TRAVEL", g["servo_travel_deg"] <= 90, f"jaws open {g['geometry']['open_deg']:.0f} degrees "
                 f"each to pass a {sp.grip_open_mm:g} mm item; servo turns {g['servo_travel_deg']:.0f} degrees "
                 "(limit 90)", "chassis", value=g["servo_travel_deg"], limit=90)
    allow = g["jaw_allow_mpa"]
    design.check("GRIP-JAW-STRESS", g["jaw_stress_mpa"] <= allow, f"jaw arm bending {g['jaw_stress_mpa']:.1f} MPa "
                 f"at full grip, allowed {allow:.0f} MPa (a quarter of {g.get('jaw_material', 'the frame').upper()}'s "
                 "XY strength)", "chassis", value=g["jaw_stress_mpa"], limit=allow)
    design.check("GRIP-PIN", g["pin_bearing_mpa"] <= 20, f"M3 pivot: shear {g['pin_shear_mpa']:.1f} MPa (steel "
                 f"allows hundreds), bearing on the printed jaw {g['pin_bearing_mpa']:.1f} MPa (limit 20)", "chassis",
                 value=g["pin_bearing_mpa"], limit=20)
    lightest = min(i["mass_g"] for i in g["items"])
    design.check("GRIP-RANGE", True, f"sized for {lightest:g} g to {sp.payload_g:g} g: a lighter item needs less "
                 "grip, and the servo holds position, so the range below the maximum is covered", "chassis")
    if cam:
        design.check("CAM-DOWN-RESOLVE", g["px_on_cap"] >= MIN_PX, f"downward camera at {APPROACH_M:g} m: one pixel "
                     f"covers {g['gsd_mm']:.1f} mm, a {TARGET_MM:g} mm bottle cap spans {g['px_on_cap']:.0f} px "
                     f"(need {MIN_PX}); view {g['footprint_m'][0]:.1f} x {g['footprint_m'][1]:.1f} m",
                     "chassis", value=g["px_on_cap"], limit=MIN_PX)
    if tof:
        design.check("TOF-RANGE", tof["range_m"] >= APPROACH_M, f"rangefinder reads to {tof['range_m']:g} m, "
                     f"approach from {APPROACH_M:g} m", "chassis", value=tof["range_m"], limit=APPROACH_M)


# ---------------------------------------------------------------------------------------------------- layout, CAD
def place(design: Design) -> dict:
    """Where the claw hangs: centred under the bottom plate so the item's weight sits on the thrust axis."""
    L = design.layout
    zb = L["z_bottom_plate"]
    geo = design.numbers["gripper"]["geometry"]
    z_br = zb - 3.0                         # bracket underside
    z_piv = z_br - 18.0                     # jaw pivots
    tip = z_piv - geo["L_mm"] * math.cos(math.radians(geo["closed_deg"]))
    item_w = ITEM_W
    item_h = 66.0
    hold_tip = z_piv - geo["L_mm"] * math.cos(math.radians(geo["hold_deg"]))
    c = {"z_bracket": z_br, "z_pivot": z_piv, "z_tip": round(tip, 2), "depth_mm": round(zb - tip, 1),
         "z_hold_tip": round(hold_tip, 2),
         "item": {"x": 0.0, "y": 0.0, "z": round(hold_tip + 2, 2), "size": [item_w, item_w, item_h]}}
    sv = design.parts["servo"]["size_mm"]
    pd = MODULE * (JAW_TEETH + design.numbers["gripper"]["pinion_teeth"]) / 2     # pinion to jaw A centre distance
    th = math.radians(70)
    shaft = (geo["r_mm"] + pd * math.sin(th), z_piv + pd * math.cos(th))
    c["pinion"] = {"x": round(shaft[0], 2), "z": round(shaft[1], 2)}
    c["servo"] = {"x": round(shaft[0] + sv[0] / 2 - 10, 2), "y": round(JAW_T / 2 + 4.0 + sv[2] / 2, 2),
                  "z": round(shaft[1], 2), "top": round(shaft[1] + sv[1] / 2, 2)}
    c["ubec"] = {"x": 0.0, "y": -32.0, "z": z_br - 4.0}
    c["camera"] = {"x": 30.0, "y": 0.0, "z": z_br - 8.0}
    c["rangefinder"] = {"x": -30.0, "y": 0.0, "z": z_br - 3.0}
    L["claw"] = c
    # the item replaces the payload box: same CG bookkeeping, drawn as the litter between the jaws
    L["payload"] = {"x": 0.0, "y": 0.0, "z": c["item"]["z"], "size": c["item"]["size"]}
    L["legs"] = True
    masses = [{"name": "servo", "mass_g": design.parts["servo"]["mass_g"],
               **{k: c["servo"][k] for k in ("x", "y", "z")}}]
    u = _ubec(design)
    masses.append({"name": "servo UBEC", "mass_g": u["mass_g"], **c["ubec"]})
    if design.parts.get("down_camera"):
        masses.append({"name": "down camera", "mass_g": design.parts["down_camera"]["mass_g"], **c["camera"]})
    if design.parts.get("rangefinder"):
        masses.append({"name": "rangefinder", "mass_g": design.parts["rangefinder"]["mass_g"], **c["rangefinder"]})
    c["masses"] = masses                          # verify.mass_items adds these to the CG
    return c


def _gear(z: int, r_hub: float = 2.0) -> cq.Workplane:
    """A spur gear outline (module MODULE), extruded JAW_T along +z of its own sketch."""
    rp = MODULE * z / 2
    ra, rf = rp + MODULE, rp - 1.25 * MODULE
    pts = []
    for k in range(z):
        a = 2 * math.pi * k / z
        for da, r in ((-0.30, rf), (-0.16, ra), (0.16, ra), (0.30, rf)):
            pts.append((r * math.cos(a + da * 2 * math.pi / z), r * math.sin(a + da * 2 * math.pi / z)))
    return cq.Workplane("XY").polyline(pts).close().extrude(JAW_T).cut(
        cq.Workplane("XY").circle(r_hub).extrude(JAW_T))


def jaw_part(design: Design) -> cq.Workplane:
    """The jaw that goes in the build: the mechanical model's finger on the harness's gear hub when it passes every
    check (specialists.model_jaw), else the parametric jaw."""
    from . import specialists as SP
    param = parametric_jaw(design)
    if SP.CTX.get("llm") is None:
        return param
    geo = design.numbers["gripper"]["geometry"]
    hub = _gear(JAW_TEETH, 1.6).rotate((0, 0, 0), (1, 0, 0), 90).translate((geo["r_mm"], JAW_T / 2, 0))
    return SP.model_jaw(design, hub, param) or param


def parametric_jaw(design: Design) -> cq.Workplane:
    """One jaw, modelled closed, in the XZ plane, pivot at (r, 0, 0) in part coordinates; the other jaw is the same
    print turned 180 degrees about z. Gear sector at the pivot, arm down to an inward hook with a pad recess."""
    geo = design.numbers["gripper"]["geometry"]
    r, L = geo["r_mm"], geo["L_mm"]
    a = math.radians(geo["hold_deg"])          # modelled holding a crushed can (the render shows it carried)
    gear = _gear(JAW_TEETH, 1.6).rotate((0, 0, 0), (1, 0, 0), 90).translate((r, JAW_T / 2, 0))
    tip = (r + L * math.sin(a), -L * math.cos(a))
    dx, dz = tip[0] - r, tip[1]
    ln = math.hypot(dx, dz)
    nx, nz = -dz / ln * ARM_W / 2, dx / ln * ARM_W / 2
    arm = (cq.Workplane("XZ").polyline([(r + nx, nz), (tip[0] + nx, tip[1] + nz), (tip[0] - nx, tip[1] - nz),
                                         (r - nx, -nz)]).close().extrude(JAW_T / 2, both=True))
    hook = cq.Workplane("XZ").center(tip[0] + 2, tip[1] + 6).rect(10, 16).extrude(JAW_T / 2, both=True)
    hook = hook.cut(cq.Workplane("XZ").center(tip[0] - 2.6, tip[1] + 8).rect(1.6, 12).extrude(JAW_T, both=True))
    out = gear.union(arm).union(hook)
    return out.cut(cq.Workplane("XZ").center(r, 0).circle(1.6).extrude(JAW_T, both=True))


def claw_frame_part(design: Design) -> cq.Workplane:
    """Bracket under the bottom plate (four M3 into heat-set inserts) with two cheeks that carry the jaw pivots
    and the servo. Printed flat, bracket face down."""
    c = design.layout["claw"]
    geo = design.numbers["gripper"]["geometry"]
    r = geo["r_mm"]
    s = design.layout["stack_mount_mm"] / 2 + 7
    plate = cq.Workplane("XY").rect(2 * s + 10, 2 * s + 10).extrude(-3.0).edges("|Z").fillet(4)
    plate = plate.cut(cq.Workplane("XY").rect(2 * s - 12, 2 * s - 26).extrude(-3.0))
    plate = plate.cut(cq.Workplane("XY").pushPoints([(sx * s, sy * s) for sx in (-1, 1) for sy in (-1, 1)])
                      .circle(1.7).extrude(-3.0))
    drop = c["z_bracket"] - c["z_pivot"]
    cheek_y = JAW_T / 2 + 0.6 + 1.5
    cheeks = None
    for sy in (-1, 1):
        ch = (cq.Workplane("XZ", origin=(0, sy * cheek_y, 0)).center(0, -3.0 - (drop + 6) / 2)
              .rect(2 * r + 16, drop + 6).extrude(1.5, both=True))
        cheeks = ch if cheeks is None else cheeks.union(ch)
    out = plate.union(cheeks)
    for x in (-r, r):
        out = out.cut(cq.Workplane("XZ").center(x, -3.0 - drop).circle(1.7).extrude(20, both=True))
    # servo saddle on the +y side
    sv = design.parts["servo"]["size_mm"]
    gap = max(3.0, -(c["servo"]["top"] - c["z_bracket"]) + 3.0)
    sad = (cq.Workplane("XY").center(c["servo"]["x"], c["servo"]["y"]).rect(sv[0] + 6, sv[2] + 4).extrude(-gap)
           .cut(cq.Workplane("XY").workplane(offset=-gap).center(c["servo"]["x"], c["servo"]["y"])
                .rect(sv[0] - 8, sv[2] - 6).extrude(gap - 3.0)))
    out = out.union(sad)
    # the four bracket screws go in from below: keep each hole and a pocket for the screw head and the hex key clear
    # of the servo saddle, which otherwise fills the corner it overlaps
    corners = [(sx * s, sy * s) for sx in (-1, 1) for sy in (-1, 1)]
    out = out.cut(cq.Workplane("XY").pushPoints(corners).circle(1.7).extrude(-3.0 - gap - 1))
    out = out.cut(cq.Workplane("XY").workplane(offset=-3.0).pushPoints(corners).circle(3.5).extrude(-gap - 1))
    return out


def pad_part(design: Design) -> cq.Workplane:
    return cq.Workplane("XY").rect(1.6, PAD_W).extrude(12).edges("|Z").fillet(0.6)


def cad_parts(design: Design) -> list[tuple]:
    """(name, workplane, qty, material, placements) for chassis.build_parts' keep()."""
    c = design.layout["claw"]
    zb = design.layout["z_bottom_plate"]
    mat = design.spec.frame_material
    jaw = jaw_part(design)
    return [("claw_frame", claw_frame_part(design), 1, mat, [{"pos": [0, 0, zb], "rot": 0}]),
            ("jaw", jaw, 2, mat, [{"pos": [0, 0, c["z_pivot"]], "rot": 0}, {"pos": [0, 0, c["z_pivot"]], "rot": 180}]),
            ("grip_pad", pad_part(design), 2, "tpu",
             [{"pos": [sx * (c["item"]["size"][0] / 2 + 0.8), 0, c["z_hold_tip"] + 4], "rot": 0} for sx in (1, -1)])]


def add_bom(design: Design) -> None:
    P = design.parts
    add = design.bom.append
    sv = P["servo"]
    add(BomLine("servo", sv["name"], 1, sv["price"], sv["mass_g"], sv["source"],
                note=f"drives the jaws through a {JAW_TEETH}:{design.numbers['gripper']['pinion_teeth']} gear"))
    u = _ubec(design)
    add(BomLine("servo_ubec", u["name"], 1, u["price"], u["mass_g"], u["source"],
                note="its own 5 V supply: a stalled servo would brown out the flight controller's rail"))
    if P.get("down_camera"):
        c = P["down_camera"]
        add(BomLine("down_camera", c["name"], 1, c["price"], c["mass_g"], c["source"]))
    if P.get("rangefinder"):
        t = P["rangefinder"]
        add(BomLine("rangefinder", t["name"], 1, t["price"], t["mass_g"], t["source"]))


def power_checks(design: Design) -> None:
    """The servo's own supply: it must carry a stall and survive a full battery."""
    sv, P = design.parts.get("servo"), design.parts
    if not sv:
        return
    u = _ubec(design)
    from .power_ratings import SERVO_STALL_MARGIN
    need = float(sv.get("stall_a", 1.0)) * SERVO_STALL_MARGIN
    design.check("UBEC-CURRENT", u["i_max_a"] >= need, f"servo UBEC gives {u['i_max_a']:g} A; the servo stalls at "
                 f"{sv.get('stall_a', 1.0):g} A, so it needs {need:.1f} A with a 20 % margin", "power",
                 value=u["i_max_a"], limit=need)
    cells = int(P["battery"]["cells"])
    from .power_ratings import bus_surge_v
    vmax = bus_surge_v(cells)
    design.check("UBEC-VIN", u["vin_max"] >= vmax, f"servo UBEC takes up to {u['vin_max']:g} V; the {cells}S bus can "
                 f"reach {vmax:.1f} V in a surge (TVS clamp; a full pack is {4.2 * cells:.1f} V)", "power",
                 value=u["vin_max"], limit=vmax)


def balance(design: Design, ledger: Ledger) -> dict:
    """CG empty and loaded (item caught half a pad off centre). The shift is what the flight controller has to
    trim out the moment the claw closes."""
    from .verify import cg as center_of_gravity       # every printed part, wire and claw mass, counted once
    power_checks(design)
    L = design.layout
    saved = L.get("payload")
    pm = design.spec.payload_g
    L["payload"] = None
    center_of_gravity(design, ledger)
    empty = list(design.numbers["cg_mm"])
    m_empty = design.numbers["cg_total_g"]
    L["payload"] = dict(saved, y=PAD_W / 2)
    center_of_gravity(design, ledger)
    loaded = list(design.numbers["cg_mm"])
    L["payload"] = saved
    center_of_gravity(design, ledger)                 # leaves cg_mm as the centred, loaded case
    shift = math.hypot(loaded[0] - empty[0], loaded[1] - empty[1])
    lim = 0.03 * L["radius_mm"]
    tw_loaded = design.numbers["tw"]
    w_empty = (design.mass_g() - pm) / 1000 * G
    thr = design.numbers.get("t_max_n", 0) * design.spec.rotors
    b = {"cg_empty_mm": empty, "cg_loaded_mm": loaded, "shift_mm": round(shift, 2), "drop_mm":
         round(empty[2] - loaded[2], 1), "mass_empty_g": round(m_empty, 1), "limit_mm": round(lim, 2),
         "tw_empty": round(thr / w_empty, 2) if w_empty else None, "tw_loaded": tw_loaded}
    design.numbers["gripper"]["balance"] = b
    design.check("GRIP-CG-SHIFT", shift <= lim, f"closing on a {pm:g} g item caught {PAD_W / 2:g} mm off centre "
                 f"moves the CG {shift:.1f} mm sideways (limit {lim:.1f} mm, what the motors trim without running "
                 f"out of headroom) and {b['drop_mm']:.0f} mm down", "verify", value=shift, limit=lim)
    return b


def firmware_params(design: Design) -> dict:
    """ArduPilot gripper set-up (Gripper library, servo type): the jaws on a spare servo output."""
    g = design.numbers.get("gripper", {})
    travel = g.get("servo_travel_deg", 60)
    us = round(1500 + travel / 90 * 500)
    from . import specialists as SP
    return SP.firmware_params(design, {"GRIP_ENABLE": 1, "GRIP_TYPE": 1, "SERVO9_FUNCTION": 28, "GRIP_GRAB": us, "GRIP_RELEASE": 1000,
            "GRIP_NEUTRAL": 1000, "GRIP_REGRAB": 0, "RNGFND1_TYPE": 16, "RNGFND1_ADDR": 41, "RNGFND1_MAX_CM": 400,
            "RNGFND1_ORIENT": 25})
