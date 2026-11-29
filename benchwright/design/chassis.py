"""Stages 5 and 7: layout and the printed chassis.

Layout: motors on a circle sized so neighbouring props clear (X layout, arm i at 180/n + i 360/n degrees), the
FC/ESC stack at the centre between two plates, the battery strapped on the top plate, payload hung under the
bottom plate, landing legs under the arms when there is a payload.

Arms are sized from the thrust they carry (engcalc, every step):
    section         section_rectangle(width, height)                      I, S
    stress, sag     beam_cantilever_point_load(max thrust at the tip)      M, tip deflection
                    bending_stress(M, S) against the filament's X-Y tensile strength (filament_properties)
    vibration       beam_point_mass_frequency(cantilever, motor+prop at the tip) vs the hover rotation frequency
The smallest arm that keeps safety factor >= 2.5, tip deflection <= 1 % of the arm and the first bending mode
away from the hover rotation frequency wins. Geometry is CadQuery; every printed part is exported as STEP + STL.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import cadquery as cq

from .catalog import LocalCatalog
from .ledger import Ledger
from .state import BomLine, Design

SF_MIN = 2.5            # printed structural parts (assumption: layer adhesion, creep, impact; stated in the report)
SAG_MAX = 0.01          # tip deflection / arm length at full thrust
FREQ_BAND = 0.10        # and must sit 10 % clear of the band the rotors spend their flight in:
BAND_THRUST = (0.70, 1.50)   # from a descent at 70 % of hover thrust to a climb at 150 %; rpm goes as sqrt(thrust)


def flight_band_hz(hover_hz: float) -> tuple[float, float]:
    """Rotation frequencies the arms must keep their first bending mode out of, with FREQ_BAND margin each side."""
    lo, hi = (hover_hz * t ** 0.5 for t in BAND_THRUST)
    return lo * (1 - FREQ_BAND), hi * (1 + FREQ_BAND)


def mode_clear(f1: float, hover_hz: float) -> bool:
    lo, hi = flight_band_hz(hover_hz)
    return f1 <= lo or f1 >= hi


def _freq_msg(f1: float, hover_hz: float, what: str = "arm") -> str:
    lo, hi = flight_band_hz(hover_hz)
    return (f"{what} first bending mode {f1:.0f} Hz; the rotors turn at {hover_hz:.0f} Hz in hover and "
            f"{lo / (1 - FREQ_BAND):.0f} to {hi / (1 + FREQ_BAND):.0f} Hz from descent to climb, so the mode must "
            f"sit below {lo:.0f} Hz or above {hi:.0f} Hz")
PLATE_T = 3.0
CLEAR = 3.4             # M3 clearance hole (ISO 273 medium)


def motor_hole_points(motor: dict) -> list[tuple[float, float]]:
    """The motor's screw holes in the arm's frame (x along the arm, motor centre at 0, 0).

    A single number is the FPV convention, an a x a square (16 x 16 on a 2306). A pair with layout "cross" is the
    T-Motor MN convention, "16*19": one pair of holes 16 mm apart across the arm and one pair 19 mm apart along it."""
    m = motor["mount"]
    pm = m["pattern_mm"]
    if m.get("layout") == "cross":
        a, b = pm
        return [(0.0, a / 2), (0.0, -a / 2), (b / 2, 0.0), (-b / 2, 0.0)]
    h = pm / 2
    return [(h, h), (h, -h), (-h, h), (-h, -h)]
STACK_GAP = 25.0        # plate spacing: power board, ESC, FC on spacers and grommets, nuts, wires (M3 x 25 posts)
CF_E, CF_STRENGTH, CF_RHO = 70e9, 500e6, 1550.0   # carbon tube, typical conservative values (catalog note)


@dataclass
class ArmSize:
    width: float
    height: float
    length: float
    sf: float
    sag_ratio: float
    f1_hz: float
    hover_hz: float
    mass_g: float
    kind: str = "printed"     # printed | tube
    od: float = 0.0
    bore: float = 0.0
    tube_id: str = ""


def _quick_arm(L, w, h, F, E, strength, m_tip, rho_mat):
    I = w * h ** 3 / 12 * 1e-12
    S = w * h ** 2 / 6 * 1e-9
    M = F * L / 1000
    stress = M / S
    sag = F * (L / 1000) ** 3 / (3 * E * I)
    m_beam = rho_mat * w * h * L * 1e-9
    # Rayleigh: cantilever with tip mass, k = 3EI/L^3, m_eff = M_tip + 33/140 m_beam (Rayleigh)
    k = 3 * E * I / (L / 1000) ** 3
    f1 = math.sqrt(k / (m_tip + 33 / 140 * m_beam)) / (2 * math.pi)
    return strength / stress, sag / (L / 1000), f1, m_beam * 1000


def size_arm(design: Design, cat: LocalCatalog, ledger: Ledger) -> ArmSize:
    P, N = design.parts, design.numbers
    fil = cat.filament(design.spec.frame_material)
    mat = ledger.calc("materials.filament_properties", {"material": fil["engcalc"]})
    E = mat["tensile_modulus_xy"] * 1e6
    strength = mat["tensile_strength_xy"] * 1e6
    rho_mat = mat["density"]
    diag = N["diag_mm"]
    core_r = design.layout["core_radius_mm"]
    L = diag / 2 - core_r + 6           # root clamp sits 6 mm inside the plate edge
    F = N["t_max_n"]
    m_tip = (P["motor"]["mass_g"] + P["prop"]["mass_g"]) / 1000
    D = P["prop"]["diameter_in"] * 0.0254
    hover_hz = math.sqrt(N["hover_thrust_n"] / (P["prop"]["ct"] * N["rho"] * D ** 4))  # rev/s at hover
    best = None
    for h in [x / 2 for x in range(8, 33)]:          # 4 .. 16 mm
        for w in range(10, 27):
            if h > w:                                  # flatter than tall: yaw / torsion stiffness, prints flat
                continue
            sf, sag, f1, mass = _quick_arm(L, w, h, F, E, strength, m_tip, rho_mat)
            if sf < SF_MIN or sag > SAG_MAX or not mode_clear(f1, hover_hz):
                continue
            if best is None or mass < best[0]:
                best = (mass, w, h)
    from .verify import BED_MARGIN, _fits_diagonal
    bed = sorted(design.spec.printer_bed_mm)[:2]
    pad_d = P["motor"]["bell_d_mm"] + 4
    printable = _fits_diagonal(L + pad_d / 2 + 2, 30, bed[0] - BED_MARGIN, bed[1] - BED_MARGIN)
    if best is None or not printable:
        tube = _tube_arm(design, cat, ledger, L, F, m_tip, hover_hz)
        if tube is not None:
            why = "no printed arm section meets every limit" if best is None else "a printed arm would not fit the bed"
            design.history.append({"stage": "chassis", "note": f"{why}; using {tube.od:g} x {tube.bore:g} mm "
                                   "carbon tube arms with printed clamps and motor mounts"})
            return tube
    if best is None:
        w, h = 26, 16.0
        design.history.append({"stage": "chassis", "note": "no printed arm section meets every limit; "
                                                           "using the largest (26 x 16 mm)"})
    else:
        _, w, h = best
    sec = ledger.calc("mechanics_solids.section_rectangle", {"width": f"{w} mm", "height": f"{h} mm"})
    beam = ledger.calc("mechanics_solids.beam_cantilever_point_load",
                       {"load": f"{F:.6f} N", "length": f"{L:.4f} mm", "youngs_modulus": f"{E / 1e6} MPa",
                        "i": f"{sec['i_x']:.6e} m^4"})
    st = ledger.calc("mechanics_solids.bending_stress", {"moment": f"{beam['m_max']:.8f} N*m",
                                                          "section_modulus": f"{sec['s_x']:.6e} m^3"})
    stress = st.get("stress", st.get("sigma"))
    m_beam = rho_mat * w * h * L * 1e-9
    fr = ledger.calc("dynamics_vibration.beam_point_mass_frequency",
                     {"support": "cantilever_tip_mass", "youngs_modulus": f"{E / 1e6} MPa",
                      "second_moment": f"{sec['i_x']:.6e} m^4", "length": f"{L:.4f} mm",
                      "point_mass": f"{m_tip * 1000:.4f} g", "beam_mass": f"{m_beam * 1000:.4f} g"})
    f1 = fr["natural_frequency"]
    sf = strength / stress
    sag = beam["delta_tip"] / (L / 1000)
    arm = ArmSize(w, h, L, sf, sag, f1, hover_hz, m_beam * 1000)
    design.check("ARM-SF", sf >= SF_MIN, f"arm bending safety factor {sf:.2f} at full thrust "
                                         f"({stress / 1e6:.1f} MPa vs {strength / 1e6:.0f} MPa X-Y)", "chassis",
                 value=sf, limit=SF_MIN)
    design.check("ARM-SAG", sag <= SAG_MAX * 1.001, f"arm tip deflection {beam['delta_tip'] * 1000:.2f} mm at full "
                                                    f"thrust ({sag * 100:.2f} % of {L:.0f} mm)", "chassis",
                 value=sag, limit=SAG_MAX)
    design.check("ARM-FREQ", mode_clear(f1, hover_hz), _freq_msg(f1, hover_hz), "chassis",
                 value=f1, limit=hover_hz)
    design.numbers.update(arm_w_mm=w, arm_h_mm=h, arm_len_mm=round(L, 1), arm_sf=round(sf, 2),
                          arm_f1_hz=round(f1, 1), hover_rot_hz=round(hover_hz, 1))
    return arm


def _tube_arm(design: Design, cat: LocalCatalog, ledger: Ledger, L: float, F: float, m_tip: float,
              hover_hz: float) -> ArmSize | None:
    """Carbon tube arms for long arms: the lightest stock tube that keeps the same three limits (engcalc)."""
    for t in sorted(cat.parts("tubes"), key=lambda t: t["od_mm"]):
        od, di = t["od_mm"], t["id_mm"]
        if od + 4 > STACK_GAP:
            continue
        sec = ledger.calc("mechanics_solids.section_circle", {"d_outer": f"{od} mm", "d_inner": f"{di} mm"})
        beam = ledger.calc("mechanics_solids.beam_cantilever_point_load",
                           {"load": f"{F:.6f} N", "length": f"{L:.4f} mm", "youngs_modulus": f"{CF_E / 1e6} MPa",
                            "i": f"{sec['i']:.6e} m^4"})
        st = ledger.calc("mechanics_solids.bending_stress", {"moment": f"{beam['m_max']:.8f} N*m",
                                                              "section_modulus": f"{sec['s']:.6e} m^3"})
        stress = st.get("stress", st.get("sigma"))
        m_beam = CF_RHO * sec["area"] * L / 1000
        fr = ledger.calc("dynamics_vibration.beam_point_mass_frequency",
                         {"support": "cantilever_tip_mass", "youngs_modulus": f"{CF_E / 1e6} MPa",
                          "second_moment": f"{sec['i']:.6e} m^4", "length": f"{L:.4f} mm",
                          "point_mass": f"{m_tip * 1000 + 15:.4f} g", "beam_mass": f"{m_beam * 1000:.4f} g"})
        sf, sag, f1 = CF_STRENGTH / stress, beam["delta_tip"] / (L / 1000), fr["natural_frequency"]
        if sf < SF_MIN or sag > SAG_MAX or not mode_clear(f1, hover_hz):
            continue
        arm = ArmSize(od + 8, od + 4, L, sf, sag, f1, hover_hz, m_beam * 1000, "tube", od, di, t["id"])
        design.check("ARM-SF", True, f"carbon tube arm bending safety factor {sf:.2f} at full thrust "
                     f"({stress / 1e6:.0f} MPa vs {CF_STRENGTH / 1e6:.0f} MPa, typical)", "chassis", value=sf,
                     limit=SF_MIN)
        design.check("ARM-SAG", True, f"arm tip deflection {beam['delta_tip'] * 1000:.2f} mm at full thrust "
                     f"({sag * 100:.2f} % of {L:.0f} mm)", "chassis", value=sag, limit=SAG_MAX)
        design.check("ARM-FREQ", True, _freq_msg(f1, hover_hz, "carbon tube arm"), "chassis", value=f1,
                     limit=hover_hz)
        design.numbers.update(arm_w_mm=od + 8, arm_h_mm=od + 4, arm_len_mm=round(L, 1), arm_sf=round(sf, 2),
                              arm_f1_hz=round(f1, 1), hover_rot_hz=round(hover_hz, 1), arm_kind="tube",
                              arm_tube=f"{od} x {di} mm", arm_tube_mass_g=round(m_beam * 1000, 1))
        return arm
    return None


PLATE_G = 4.0          # hard landing / crash load factor on what each plate carries
PLATE_NU = 0.35        # Poisson ratio of printed thermoplastics (PLA, PETG, ASA: 0.33 .. 0.38)


def check_plates(design: Design, cat: LocalCatalog, ledger: Ledger) -> None:
    """Bending of the two centre plates: the battery sits on the top plate, the payload hangs under the bottom.

    Each plate is taken as a simply supported disc of radius core_half (the standoffs and arm clamps hold its
    edge) carrying its load at PLATE_G g over a circle of 0.2 x the plate radius. A narrow load circle is the
    conservative end: a battery strapped flat spreads its weight wider and bends the plate less."""
    fil = cat.filament(design.spec.frame_material)
    mat = ledger.calc("materials.filament_properties", {"material": fil["engcalc"]})
    E, strength = mat["tensile_modulus_xy"], mat["tensile_strength_xy"]       # MPa
    a = design.layout["core_half_mm"]
    loads = {"PLATE-TOP": ("top plate (battery)", design.parts["battery"]["mass_g"])}
    if design.spec.payload_g:
        loads["PLATE-BOTTOM"] = ("bottom plate (payload)", design.spec.payload_g)
    for cid, (what, m_g) in loads.items():
        F = m_g / 1000 * 9.80665 * PLATE_G
        r = ledger.calc("mechanics_solids.circular_plate_center_load",
                        {"load": f"{F:.6f} N", "radius": f"{a:.4f} mm", "load_radius": f"{0.2 * a:.4f} mm",
                         "thickness": f"{PLATE_T} mm", "youngs_modulus": f"{E} MPa", "poisson_ratio": PLATE_NU,
                         "edge": "simply_supported"})
        sigma = r["stress_max"] / 1e6
        sf = strength / sigma if sigma > 0 else float("inf")
        sag = r["deflection_max"] * 1000
        design.check(cid, sf >= SF_MIN, f"{what}: {sigma:.1f} MPa at {PLATE_G:g} g with {m_g:g} g on a "
                     f"{2 * a:.0f} mm, {PLATE_T:g} mm plate, safety factor {sf:.2f} (needs {SF_MIN:g}), "
                     f"sag {sag:.2f} mm", "chassis", value=round(sf, 2), limit=SF_MIN)


def tube_clamp_part(design: Design, arm: ArmSize) -> cq.Workplane:
    """Root clamp: sits on the bottom plate, under the top plate; the tube slides in and two bolts pinch it."""
    od = arm.od
    w, h, ln = od + 8, od + 4, 28.0
    body = cq.Workplane("XY").center(ln / 2, 0).rect(ln, w).extrude(h)
    bore = cq.Workplane("YZ").workplane(offset=4).center(0, h / 2).circle(od / 2 + 0.15).extrude(ln)
    bolts = cq.Workplane("XY").pushPoints([(6, 0), (20, 0)]).circle(CLEAR / 2).extrude(h + 1)
    slot = cq.Workplane("XY").center(ln / 2 + 2, 0).rect(ln - 4, 1.2).extrude(h / 2)
    return body.cut(bore).cut(bolts).cut(slot)


def tube_motor_mount_part(design: Design, arm: ArmSize) -> cq.Workplane:
    """Motor mount at the tube's end: a pad with the motor's bolt pattern over a socket for the tube."""
    P = design.parts
    od = arm.od
    pad_d = P["motor"]["bell_d_mm"] + 4
    h = od + 4
    sock_len = 24.0
    socket = cq.Workplane("XY").center(-sock_len / 2, 0).rect(sock_len, od + 6).extrude(h)
    pad = cq.Workplane("XY").circle(pad_d / 2).extrude(h)
    body = socket.union(pad)
    bore = (cq.Workplane("YZ").workplane(offset=-sock_len - 1).center(0, h / 2).circle(od / 2 + 0.15)
            .extrude(sock_len - pad_d / 4))
    holes = (cq.Workplane("XY").pushPoints(motor_hole_points(P["motor"])).circle(CLEAR / 2).extrude(h + 1)
             .union(cq.Workplane("XY").circle(4.0).extrude(h + 1)))
    pinch = cq.Workplane("XY").center(-sock_len + 8, 0).circle(CLEAR / 2).extrude(h + 1)
    return body.cut(bore).cut(holes).cut(pinch)


# ------------------------------------------------------------------------------------------------ layout
BAT_PROP_CLEAR = 5.0     # mm in plan between a prop tip and the battery on the top plate


def plan_layout(design: Design, min_core_half: float = 0.0) -> dict:
    spec, P, N = design.spec, design.parts, design.numbers
    n = spec.rotors
    R = N["diag_mm"] / 2
    stack = P["esc"].get("mount_mm") or P["fc"]["mount_mm"]
    bat = P["battery"]["size_mm"]
    core_half = max(stack / 2 + 9, bat[1] / 2 + 4, 26.0, min_core_half)
    core_r = core_half * 1.08
    angles = [180 / n + i * 360 / n for i in range(n)]
    # The battery sits above the prop plane, so in plan its footprint must stay outside every prop disc:
    # stretch the motor circle until the nearest corner clears (a longer arm, the same props).
    rp = P["prop"]["diameter_in"] * 25.4 / 2
    def bat_gap(r):
        return min(math.hypot(max(abs(r * math.cos(math.radians(a))) - bat[0] / 2, 0),
                              max(abs(r * math.sin(math.radians(a))) - bat[1] / 2, 0)) for a in angles) - rp
    R0 = R
    while bat_gap(R) < BAT_PROP_CLEAR:
        R += 1.0
    if R > R0:
        N["diag_mm"] = round(2 * R, 1)
        design.history.append({"stage": "placement", "note": f"motor circle stretched from {2 * R0:.0f} to "
                               f"{2 * R:.0f} mm so the prop discs clear the battery on the top plate"})
    motors = [{"i": i + 1, "angle": a, "x": round(R * math.cos(math.radians(a)), 3),
               "y": round(R * math.sin(math.radians(a)), 3),
               "spin": "CW" if (i % 2 == (0 if n == 4 else 1)) else "CCW"} for i, a in enumerate(angles)]
    # X quad motor order and spin follow the Betaflight / ArduPilot "Quad X" convention by angle position.
    z_bot = 0.0
    z_top = z_bot + PLATE_T + STACK_GAP
    layout = {"core_half_mm": round(core_half, 2), "core_radius_mm": round(core_r, 2), "radius_mm": R,
              "motors": motors, "stack_mount_mm": stack, "z_bottom_plate": z_bot, "z_top_plate": z_top,
              "battery": {"x": 0.0, "y": 0.0, "z": z_top + PLATE_T, "size": bat},
              "payload": None, "legs": bool(spec.payload_g) or spec.use in ("camera", "delivery", "mapping")}
    if spec.payload_g:
        ps = spec.payload_size_mm
        layout["payload"] = {"x": 0.0, "y": 0.0, "z": z_bot - 4 - ps[2], "size": ps}
    design.layout = layout
    return layout


def center_of_gravity(design: Design, ledger: Ledger) -> dict:
    """Every mass at its position -> engcalc center_of_mass; the CG must sit inside 3 % of the motor radius of
    the thrust centre (the frame's centre) so hover needs no constant motor bias."""
    L, P = design.layout, design.parts
    items: list[tuple[str, float, float, float, float]] = []
    zm = L["z_bottom_plate"] + PLATE_T + design.numbers.get("arm_h_mm", 8)
    for m in L["motors"]:
        items.append((f"motor{m['i']}", P["motor"]["mass_g"] + P["prop"]["mass_g"], m["x"], m["y"],
                      zm + P["motor"]["height_mm"] / 2))
    b = L["battery"]
    items.append(("battery", P["battery"]["mass_g"], b["x"], b["y"], b["z"] + b["size"][2] / 2))
    zs = L["z_bottom_plate"] + PLATE_T + 8
    items.append(("stack", P["esc"]["mass_g"] * design.numbers.get("esc_count", 1) + P["fc"]["mass_g"], 0, 0, zs))
    for name, part in design.chassis.items():
        if "cg" in part:
            items.append((name, part["mass_g"], *part["cg"]))
    if L.get("payload"):
        p = L["payload"]
        items.append(("payload", design.spec.payload_g, p["x"], p["y"], p["z"] + p["size"][2] / 2))
    for extra in design.layout.get("extras", []):
        items.append((extra["name"], extra["mass_g"], extra["x"], extra["y"], extra["z"]))
    # Whatever the bill of materials has that isn't placed above (wiring, board, receiver, GPS, screws) goes in at
    # the stack, on the centreline, so the CG mass adds up to the drone's weight.
    rest = design.mass_g() - sum(i[1] for i in items) if design.bom else 0.0
    if rest > 1.0:
        items.append(("rest of the bill of materials (wiring, board, radios, screws), at the stack", rest, 0, 0, zs))
    r = ledger.calc("dynamics_vibration.center_of_mass",
                    {"masses": [f"{it[1]:.4f} g" for it in items], "x": [f"{it[2]:.4f} mm" for it in items],
                     "y": [f"{it[3]:.4f} mm" for it in items], "z": [f"{it[4]:.4f} mm" for it in items]})
    cg = [r["x_cm"] * 1000, r["y_cm"] * 1000, r["z_cm"] * 1000]          # engcalc returns SI (m)
    off = math.hypot(cg[0], cg[1])
    lim = 0.03 * L["radius_mm"]
    design.check("CG-OFFSET", off <= lim, f"centre of gravity {off:.1f} mm from the thrust centre (limit "
                                          f"{lim:.1f} mm)", "verify", value=off, limit=lim)
    design.numbers.update(cg_mm=[round(v, 2) for v in cg], cg_total_g=round(sum(i[1] for i in items), 1))
    return {"cg_mm": cg, "items": [{"name": i[0], "mass_g": i[1], "pos": i[2:]} for i in items]}


# ------------------------------------------------------------------------------------------------ geometry
def arm_part(design: Design, arm: ArmSize) -> cq.Workplane:
    """One arm, printed flat: root (clamped under the bottom plate), tapered beam, motor pad. Local frame: root at
    x = 0, motor axis at x = L, top face z = h."""
    P = design.parts
    w, h, L = arm.width, arm.height, arm.length
    pad_d = P["motor"]["bell_d_mm"] + 4
    root_len = 22.0
    beam = (cq.Workplane("XY").moveTo(0, -w / 2 - 2).lineTo(root_len, -w / 2 - 2).lineTo(L, -w / 2)
            .lineTo(L, w / 2).lineTo(root_len, w / 2 + 2).lineTo(0, w / 2 + 2).close().extrude(h))
    pad = cq.Workplane("XY").center(L, 0).circle(pad_d / 2).extrude(min(h, 6.0))
    body = beam.union(pad)
    try:
        body = body.edges("|Z").fillet(1.5)
    except Exception:
        pass
    # motor mount: pattern holes, shaft / clip clearance, counterbore not needed (screws from below)
    holes = (cq.Workplane("XY").pushPoints([(L + x, y) for x, y in motor_hole_points(P["motor"])])
             .circle(CLEAR / 2).extrude(h + 1).union(
                 cq.Workplane("XY").center(L, 0).circle(4.0).extrude(h + 1)))
    root_holes = cq.Workplane("XY").pushPoints([(6, 0), (16, 0)]).circle(CLEAR / 2).extrude(h + 1)
    # wire channel along the top of the beam for the motor's phase wires
    chan_w = min(6.0, w - 6)
    chan = (cq.Workplane("XY").workplane(offset=h - 2.0).center((root_len + L - pad_d / 2) / 2, 0)
            .rect(L - pad_d / 2 - root_len, chan_w).extrude(2.1))
    return body.cut(holes).cut(root_holes).cut(chan)


def plate_part(design: Design, top: bool) -> cq.Workplane:
    """Centre plate: rounded square core with an ear under each arm root; stack holes; strap slots on the top."""
    L = design.layout
    a = L["core_half_mm"]
    n = design.spec.rotors
    w = design.numbers["arm_w_mm"]
    core = cq.Workplane("XY").rect(2 * a, 2 * a).extrude(PLATE_T).edges("|Z").fillet(min(8.0, a * 0.3))
    for m in L["motors"]:
        ang = math.radians(m["angle"])
        r0 = L["core_radius_mm"] - 6
        ear = (cq.Workplane("XY").transformed(rotate=(0, 0, m["angle"]))
               .center(r0 + 11, 0).rect(26, w + 10).extrude(PLATE_T).edges("|Z").fillet(3.0))
        core = core.union(ear)
        if not top:
            pts = [((r0 + 6) * math.cos(ang), (r0 + 6) * math.sin(ang)),
                   ((r0 + 16) * math.cos(ang), (r0 + 16) * math.sin(ang))]
            core = core.cut(cq.Workplane("XY").pushPoints(pts).circle(CLEAR / 2).extrude(PLATE_T + 1))
    s = L["stack_mount_mm"] / 2
    so = a - 5
    if not top:
        core = core.cut(cq.Workplane("XY").pushPoints([(s, s), (-s, s), (-s, -s), (s, -s)]).circle(CLEAR / 2)
                        .extrude(PLATE_T + 1))
    core = core.cut(cq.Workplane("XY").pushPoints([(so, so), (-so, so), (-so, -so), (so, -so)]).circle(CLEAR / 2)
                    .extrude(PLATE_T + 1))
    if top:
        bat = design.parts["battery"]["size_mm"]
        for sx in (-1, 1):
            x = sx * min(bat[0] / 2 - 8, a - 9)
            core = core.cut(cq.Workplane("XY").center(x, 0).slot2D(24, 4, 90).extrude(PLATE_T + 1))
        # lightening pockets between the strap slots
        core = core.cut(cq.Workplane("XY").rect(max(8.0, a * 0.5), max(6.0, a * 0.35)).extrude(PLATE_T + 1)
                        .edges("|Z").fillet(2.0))
    else:
        core = core.cut(cq.Workplane("XY").center(0, 0).circle(6).extrude(PLATE_T + 1))   # XT60 lead pass
        if design.spec.gripper:                   # four heat-set inserts for the claw bracket, pressed from below
            b = s + 7
            core = core.cut(cq.Workplane("XY").pushPoints([(b, b), (-b, b), (-b, -b), (b, -b)]).circle(2.0)
                            .extrude(PLATE_T + 1))
    del n
    return core


def payload_cradle(design: Design) -> cq.Workplane | None:
    p = design.layout.get("payload")
    if not p or design.spec.gripper:
        return None
    x, y, z = p["size"]
    wall = 2.4
    tray = (cq.Workplane("XY").rect(x + 2 * wall, y + 2 * wall).extrude(z + wall)
            .faces(">Z").workplane().rect(x, y).cutBlind(-z))
    # open the floor and the long walls to a frame: the payload is held by a strap, the cradle only locates it
    tray = tray.cut(cq.Workplane("XY").rect(x - 12, y - 12).extrude(wall))
    tray = tray.cut(cq.Workplane("XZ").workplane(offset=-(y / 2 + wall + 1)).center(0, (z + wall) / 2 + 2)
                    .rect(x - 14, z - 8).extrude(y + 2 * wall + 2))
    tab = cq.Workplane("XY").workplane(offset=z + wall).rect(x + 2 * wall + 16, 14).extrude(3)
    tab = tab.cut(cq.Workplane("XY").pushPoints([(x / 2 + wall + 4, 0), (-(x / 2 + wall + 4), 0)])
                  .circle(CLEAR / 2).extrude(z + 10))
    return tray.union(tab)


def leg_part(design: Design) -> cq.Workplane:
    """TPU landing leg under each arm, tall enough to keep the payload 15 mm off the ground."""
    p = design.layout.get("payload")
    need = (p["size"][2] + 4 + 15) if p else 30.0
    claw = design.layout.get("claw")
    if claw:                                      # feet 4 mm below the closed jaw tips: land over the item, close
        need = claw["depth_mm"] + PLATE_T + 4
    h = max(30.0, need)
    leg = (cq.Workplane("XZ").moveTo(-8, 0).lineTo(8, 0).lineTo(4, -h).lineTo(-4, -h).close().extrude(6, both=True))
    foot = cq.Workplane("XY").workplane(offset=-h).ellipse(10, 6).extrude(3)
    return leg.union(foot)


def _tube_arms(design) -> bool:
    return design.numbers.get("arm_kind") == "tube"


def sleek_fairing(a: float) -> list[tuple]:
    """Sections of the sleek fairing, bottom to top: (half-length x, half-width y, corner radius, rake dx, height
    fraction). Rounded rectangles, so the base still covers a square flight controller's corners."""
    return [(a - 2.5, a - 3.5, 0.3 * (a - 3.5), 0.0, 0.0), (a - 5.0, a - 7.0, 0.5 * (a - 7.0), -2.0, 0.55),
            (a - 11.0, a - 15.0, 0.85 * (a - 15.0), -5.0, 1.0)]


def _inside_rounded(px, py, hx, hy, r) -> bool:
    if abs(px) > hx or abs(py) > hy:
        return False
    cx, cy = hx - r, hy - r
    return not (abs(px) > cx and abs(py) > cy) or math.hypot(abs(px) - cx, abs(py) - cy) <= r


def canopy_part(design: Design) -> cq.Workplane:
    """A printed shell over the stack, between the plates: looks, and keeps grass out of the ESC. Asked for a sleek
    drone, it becomes a raked, rounded fairing (lofted ellipses) instead of a box."""
    a = design.layout["core_half_mm"]
    h = STACK_GAP - 0.6
    if getattr(design.spec, "style", "") == "sleek":
        try:
            fair = sleek_fairing(a)
            secs = [cq.Sketch().rect(2 * hx, 2 * hy).vertices().fillet(r).moved(cq.Location(cq.Vector(dx, 0, z)))
                    for hx, hy, r, dx, z in [(f[0], f[1], f[2], f[3], f[4] * h) for f in fair]]
            shell = cq.Workplane("XY").placeSketch(*secs).loft().faces(">Z or <Z").shell(-1.4)
            shell = shell.cut(cq.Workplane("XY").center(a - 3, 0).rect(12, 22).extrude(h))
            if shell.val().isValid():
                return shell
        except Exception:                                   # noqa: BLE001 - fall back to the plain box shell
            pass
    shell = (cq.Workplane("XY").rect(2 * a - 6, 2 * a - 6).workplane(offset=h).rect(2 * a - 14, 2 * a - 18)
             .loft().faces(">Z or <Z").shell(-1.6))
    shell = shell.cut(cq.Workplane("XY").center(a - 3, 0).rect(10, 22).extrude(h))        # front: camera / wires
    return shell


def build_parts(design: Design, arm: ArmSize, out_dir: Path) -> dict:
    """CadQuery models of every printed part, exported to STEP and STL; returns name -> record."""
    out_dir.mkdir(parents=True, exist_ok=True)
    mat = design.spec.frame_material
    parts: dict[str, dict] = {}

    def keep(name: str, wp: cq.Workplane, qty: int, material: str, place: list):
        shape = wp.val()
        step = out_dir / f"{name}.step"
        stl = out_dir / f"{name}.stl"
        cq.exporters.export(wp, str(step))
        cq.exporters.export(wp, str(stl), tolerance=0.05, angularTolerance=0.2)
        import trimesh                       # the size a builder measures: the exported mesh, not OCC's loose box
        ext = trimesh.load(str(stl), force="mesh").extents
        bb = type("BB", (), {"xlen": float(ext[0]), "ylen": float(ext[1]), "zlen": float(ext[2])})
        parts[name] = {"qty": qty, "material": material, "step": str(step), "stl": str(stl),
                       "volume_cm3": shape.Volume() / 1000, "area_cm2": shape.Area() / 100,
                       "bbox_mm": [round(bb.xlen, 2), round(bb.ylen, 2), round(bb.zlen, 2)], "placements": place,
                       "shape": shape}

    L = design.layout
    zb = L["z_bottom_plate"]
    keep("bottom_plate", plate_part(design, top=False), 1, mat, [{"pos": [0, 0, zb], "rot": 0}])
    keep("top_plate", plate_part(design, top=True), 1, mat, [{"pos": [0, 0, L["z_top_plate"]], "rot": 0}])
    r0 = L["core_radius_mm"] - 6
    if arm.kind == "tube":
        keep("arm_clamp", tube_clamp_part(design, arm), design.spec.rotors, mat,
             [{"pos": [r0 * math.cos(math.radians(m["angle"])), r0 * math.sin(math.radians(m["angle"])),
                       zb + PLATE_T], "rot": m["angle"]} for m in L["motors"]])
        keep("motor_mount", tube_motor_mount_part(design, arm), design.spec.rotors, mat,
             [{"pos": [m["x"], m["y"], zb + PLATE_T], "rot": m["angle"]} for m in L["motors"]])
        design.numbers["arm_tube_len_mm"] = round(arm.length - 4, 1)
    else:
        keep("arm", arm_part(design, arm), design.spec.rotors, mat,
             [{"pos": [r0 * math.cos(math.radians(m["angle"])), r0 * math.sin(math.radians(m["angle"])),
                       zb + PLATE_T], "rot": m["angle"]} for m in L["motors"]])
    keep("canopy", canopy_part(design), 1, "petg" if mat == "petg" else "asa",
         [{"pos": [0, 0, zb + PLATE_T + 0.3], "rot": 0}])
    if getattr(design.spec, "style", "") == "sleek":
        a = L["core_half_mm"]
        fc = design.parts.get("fc", {}).get("size_mm", [36, 36, 7])
        hx, hy, r = sleek_fairing(a)[0][:3]
        cover = 0.0 if _inside_rounded(fc[0] / 2 + 1.0, fc[1] / 2 + 1.0, hx - 1.4, hy - 1.4, r) else 2.0
        design.check("STYLE-SLEEK", cover <= 1.0,
                     f"raked, rounded fairing over the stack ({'covers' if cover <= 1 else 'does not cover'} the "
                     f"{fc[0]:g} mm flight controller's corners), carbon tube arms, dark frame and legs"
                     if _tube_arms(design) else
                     f"raked, rounded fairing over the stack ({'covers' if cover <= 1 else 'does not cover'} the "
                     f"flight controller), dark frame and legs", "chassis", value=None, limit=None)
    if design.spec.gripper and L.get("claw"):
        from . import gripper as GR
        for nm, wp, q, m_, pl in GR.cad_parts(design):
            keep(nm, wp, q, m_, pl)
    cr = payload_cradle(design)
    if cr is not None:
        p = L["payload"]
        keep("payload_cradle", cr, 1, mat, [{"pos": [0, 0, zb - (p["size"][2] + 2.4) - 3], "rot": 0}])
    if L["legs"]:
        keep("leg", leg_part(design), design.spec.rotors, "tpu",
             [{"pos": [(r0 + arm.length * 0.55) * math.cos(math.radians(m["angle"])),
                       (r0 + arm.length * 0.55) * math.sin(math.radians(m["angle"])), zb + PLATE_T],
               "rot": m["angle"]} for m in L["motors"]])
    for f in list(out_dir.glob("*.stl")) + list(out_dir.glob("*.step")):    # a part an earlier pass made and this
        if f.stem not in parts:                                              # one dropped (a printed arm after a
            f.unlink()                                                       # switch to tube arms) is not shipped

    return parts


def mass_from_cad(design: Design, parts: dict, cat: LocalCatalog, ledger: Ledger) -> float:
    """Printed mass of each part: engcalc fdm_part_mass_estimate from the CAD volume and area (3 walls, 40 %
    infill for structure, 15 % for the canopy, 100 % TPU legs are thin anyway)."""
    total = 0.0
    for name, p in parts.items():
        fil = cat.filament(p["material"]) if p["material"] in cat.data["filaments"] else cat.filament("petg")
        mat = ledger.calc("materials.filament_properties", {"material": fil["engcalc"]})
        infill = {"canopy": 0.15, "leg": 0.3, "jaw": 0.6, "grip_pad": 1.0, "claw_frame": 0.5}.get(name, 0.4)
        p["infill"] = infill
        r = ledger.calc("manufacturing.fdm_part_mass_estimate",
                        {"part_volume": f"{p['volume_cm3']:.6f} cm^3", "surface_area": f"{p['area_cm2']:.6f} cm^2",
                         "shell_thickness": "1.2 mm", "infill": infill,
                         "density": f"{mat['density'] / 1000:.4f} g/cm^3"})
        p["mass_g"] = r["mass"]                       # engcalc reports this in grams (a thin shell can be < 5 g)
        p["filament_m"] = r.get("filament_length")
        p["price_each"] = round(p["mass_g"] / 1000 * fil["price_per_kg"], 2)
        total += p["mass_g"] * p["qty"]
    design.numbers["printed_mass_g"] = round(total, 1)
    return total


def add_bom(design: Design, cat: LocalCatalog, parts: dict) -> None:
    design.bom = [b for b in design.bom if b.kind not in ("print", "hardware")]
    for name, p in parts.items():
        design.bom.append(BomLine(name, f"{name.replace('_', ' ')} ({p['material'].upper()}, printed)", p["qty"],
                                  p["price_each"], round(p["mass_g"], 2), "printed", kind="print",
                                  note=f"{p['bbox_mm'][0]:.0f} x {p['bbox_mm'][1]:.0f} x {p['bbox_mm'][2]:.0f} mm"))
    n = design.spec.rotors
    design.bom = [b for b in design.bom if b.ref != "arm_tube"]
    if design.numbers.get("arm_kind") == "tube":
        t = next(t for t in cat.parts("tubes") if f"{t['od_mm']} x {t['id_mm']} mm" == design.numbers["arm_tube"])
        ln = design.numbers["arm_tube_len_mm"]
        design.bom.append(BomLine("arm_tube", f"carbon fibre tube {design.numbers['arm_tube']}, cut to {ln:.0f} mm",
                                  n, round(t["price_per_m"] * ln / 1000, 2),
                                  round(design.numbers["arm_tube_mass_g"] * ln / design.numbers["arm_len_mm"], 1),
                                  "catalog (typical)", kind="buy", note="cut with a fine saw, wear a mask"))
    from . import fasteners as FS
    for hid, (q, label) in FS.counts(FS.plan(design)).items():     # every piece placed in the build, counted
        h = cat.hardware(hid)
        name = label[0].upper() + label[1:] if hid in ("hw-m3-stack-bolt", "hw-m3-root-bolt") else h["name"]
        if hid == "hw-cap-bus":                 # the capacitor the ratings calculators chose, not a fixed part
            c = design.numbers["power"]["bus_cap"]
            design.bom.append(BomLine(hid, f"{c['name']}, across the ESC battery pads", q, c["price"], c["mass_g"],
                                      c["source"], kind="hardware"))
            continue
        design.bom.append(BomLine(hid, name, q, h["price"], h["mass_g"], h["source"], kind="hardware"))
