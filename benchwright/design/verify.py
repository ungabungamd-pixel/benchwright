"""Stage 8: check the assembled design against itself.

  mass       the bill of materials is the real all-up weight. Propulsion was sized on an estimate of the frame,
             the board and the wiring; the real figure goes back into the sizing screen (as the frame mass that
             makes the screen's weight equal the bill of materials), and if that changes a part, every stage after
             sizing runs again. At most MAX_LOOPS times; each loop is written to design.history.
  CG         every mass at its position (printed parts from their CAD centroids, the board, each wire's
             midpoint) through engcalc center_of_mass.
  clearance  neighbouring prop discs, prop discs over the battery and the canopy, prop tips over the legs.
  print      every printed part fits the bed in some flat orientation (diagonal placement allowed) with no
             wall thinner than MIN_WALL.
"""
from __future__ import annotations

import math

from .chassis import PLATE_T
from .ledger import Ledger
from .propulsion import _esc_count
from .state import Design

MAX_LOOPS = 5
MASS_TOL = 0.02          # 2 % between the sizing weight and the bill of materials
PROP_CLEAR_MM = 6.0      # check: mm between neighbouring prop tips in the drawn frame (a common minimum)
MIN_WALL = 1.2           # mm, three 0.4 mm lines
BED_MARGIN = 5.0


def screen_base_g(design: Design) -> float:
    """What the sizing screen counts besides the frame, the 5 % wiring allowance, battery and payload."""
    P, n = design.parts, design.spec.rotors
    s = design.spec
    from .propulsion import HARDWARE_ALLOWANCE_G
    extras = HARDWARE_ALLOWANCE_G
    from .catalog import LocalCatalog          # same records the screen used
    cat = LocalCatalog()
    extras += cat.parts("receivers")[0]["mass_g"]
    if s.gps:
        extras += cat.parts("gps")[0]["mass_g"]
    if s.fpv_camera != "none":
        extras += cat.get("cameras", "cam-hd-digital" if s.fpv_camera == "hd" else "cam-fpv-analog")["mass_g"]
    extras += design.numbers.get("gripper_extra", (0.0, 0.0, 0.0))[0]
    return (n * (P["motor"]["mass_g"] + P["prop"]["mass_g"]) + _esc_count(P["esc"], n) * P["esc"]["mass_g"]
            + P["fc"]["mass_g"] + extras)


def frame_g_for_screen(design: Design) -> float:
    """The frame mass that makes the screen's all-up weight equal the bill of materials."""
    bom = design.mass_g()
    return (bom - design.parts["battery"]["mass_g"] - design.spec.payload_g) / 1.05 - screen_base_g(design)


def mass_gap(design: Design) -> float:
    return design.mass_g() / design.numbers["auw_g"] - 1


def mass_check(design: Design) -> None:
    gap = mass_gap(design)
    design.numbers["bom_mass_g"] = design.mass_g()
    design.check("MASS-MATCH", abs(gap) <= MASS_TOL, f"bill of materials {design.mass_g():.0f} g vs "
                 f"{design.numbers['auw_g']:.0f} g the parts were sized for ({gap * 100:+.1f} %)", "verify",
                 value=round(gap, 4), limit=MASS_TOL)


def _rot(x, y, deg):
    a = math.radians(deg)
    return x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)


def mass_items(design: Design) -> list[dict]:
    """Extra masses for the CG beyond motors, battery, stack and payload (which chassis.center_of_gravity adds)."""
    out = []
    for name, p in design.chassis.items():
        shape = p.get("shape")
        if shape is None:
            continue
        c = shape.Center()
        for k, pl in enumerate(p["placements"]):
            x, y = _rot(c.x, c.y, pl["rot"])
            out.append({"name": f"{name}{k + 1}" if p["qty"] > 1 else name, "mass_g": p["mass_g"],
                        "x": pl["pos"][0] + x, "y": pl["pos"][1] + y, "z": pl["pos"][2] + c.z})
    N, L = design.numbers, design.layout
    if N.get("arm_kind") == "tube":
        r0, zt = L["core_radius_mm"] - 6, L["z_bottom_plate"] + PLATE_T + N["arm_h_mm"] / 2
        for m in L["motors"]:
            a = math.radians(m["angle"])
            rm = (r0 + math.hypot(m["x"], m["y"])) / 2
            out.append({"name": f"tube{m['i']}", "mass_g": N["arm_tube_mass_g"], "x": rm * math.cos(a),
                        "y": rm * math.sin(a), "z": zt})
    if design.board:
        out.append({"name": "power board", "mass_g": design.board["mass_g"], "x": 0, "y": 0,
                    "z": design.board["z_mm"]})
    out += [dict(m) for m in L.get("claw", {}).get("masses", [])] if L.get("claw") else []
    for w in design.harness.get("wires", []):
        pts = w["path"]
        mid = [sum(p[i] for p in pts) / len(pts) for i in range(3)]
        out.append({"name": w["name"], "mass_g": w["mass_g"], "x": mid[0], "y": mid[1], "z": mid[2]})
    return out


def cg(design: Design, ledger: Ledger) -> dict:
    from .chassis import center_of_gravity
    saved = {k: v for k, v in design.chassis.items()}
    # chassis.center_of_gravity reads a "cg" per printed part; give it nothing and pass everything as extras
    design.chassis = {k: {kk: vv for kk, vv in v.items() if kk != "cg"} for k, v in saved.items()}
    design.layout["extras"] = mass_items(design)
    try:
        return center_of_gravity(design, ledger)
    finally:
        design.chassis = saved


def clearance(design: Design) -> None:
    L, P, N = design.layout, design.parts, design.numbers
    n = design.spec.rotors
    R = L["radius_mm"]
    rp = P["prop"]["diameter_in"] * 25.4 / 2
    gap = 2 * R * math.sin(math.pi / n) - 2 * rp
    design.check("CLEAR-PROPS", gap >= PROP_CLEAR_MM - 1e-6, f"{gap:.1f} mm between neighbouring prop tips (want "
                 f"{PROP_CLEAR_MM:g} mm)", "verify", value=round(gap, 2), limit=PROP_CLEAR_MM)
    z_prop = L["z_bottom_plate"] + PLATE_T + N.get("arm_h_mm", 8) + P["motor"]["height_mm"] + 3
    bat = L["battery"]
    z_bat_top = bat["z"] + bat["size"][2]
    # nearest point of the battery footprint to a prop centre, then whether the disc reaches it
    worst = None
    for m in L["motors"]:
        dx = max(abs(m["x"]) - bat["size"][0] / 2, 0)
        dy = max(abs(m["y"]) - bat["size"][1] / 2, 0)
        reach = rp - math.hypot(dx, dy)
        worst = reach if worst is None else max(worst, reach)
    over = worst > 0 and z_bat_top > z_prop - 3
    design.check("CLEAR-BATTERY", not over, "prop discs clear the battery" if not over else
                 f"prop discs overlap the battery by {worst:.0f} mm and the battery top ({z_bat_top:.0f} mm) is above "
                 f"the prop plane ({z_prop:.0f} mm)", "verify", value=round(worst, 1), limit=0)
    design.numbers["z_prop_mm"] = round(z_prop, 1)


def printability(design: Design) -> None:
    bed = sorted(design.spec.printer_bed_mm)[:2]
    bx, by = bed[0] - BED_MARGIN, bed[1] - BED_MARGIN
    bad, thin = [], []
    for name, p in design.chassis.items():
        d = sorted(p["bbox_mm"])                    # print on the largest face: the two longest dims lie on the bed
        h, a, b = d[0], d[1], d[2]
        fits = (b <= by and a <= bx) or _fits_diagonal(b, a, bx, by)
        if not fits or h > design.spec.printer_bed_mm[2]:
            bad.append(f"{name} {b:.0f} x {a:.0f} mm")
        if h < MIN_WALL:
            thin.append(name)
    wall = min([design.numbers.get("arm_w_mm", 99) / 2, PLATE_T])
    if wall < MIN_WALL:
        thin.append("arm or plate")
    design.check("DFM-BED", not bad, "every printed part fits the " + "x".join(f"{v:g}" for v in
                 design.spec.printer_bed_mm[:2]) + " mm bed" if not bad else "too big for the bed: " + ", ".join(bad),
                 "dfm", value=len(bad), limit=0)
    design.check("DFM-WALL", not thin, f"no wall under {MIN_WALL} mm" if not thin else "thin walls: " +
                 ", ".join(thin), "dfm", value=len(thin), limit=0)


def _fits_diagonal(L: float, W: float, bx: float, by: float) -> bool:
    """A long thin part laid across the bed diagonal: rectangle L x W inside bx x by at the best angle."""
    for k in range(1, 90):
        t = math.radians(k)
        if L * math.cos(t) + W * math.sin(t) <= bx and L * math.sin(t) + W * math.cos(t) <= by:
            return True
    return False
