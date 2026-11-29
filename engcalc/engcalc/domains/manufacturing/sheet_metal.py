"""Sheet metal: bend allowance / deduction, K-factor, flat-pattern length, press-brake bending force, springback,
minimum bend radius, blanking/punching force and clearance, deep drawing."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite, get_table

from ._refs import groover, kalpakjian

BA_CITE = groover("Sec. 20.2 (bending, engineering analysis: bend allowance BA = 2*pi*(A/360)*(R + Kba*t); "
                  "Kba = 0.33 for R < 2t, "
                  "0.50 for R >= 2t)")
SETBACK = cite("S. Benson, The basics of applying bend functions, The Fabricator (web article), accessed 2026",
               "outside setback OSSB = tan(bend angle/2) * (inside radius + thickness)",
               url="https://www.thefabricator.com/thefabricator/article/bending/the-basics-of-applying-bend-functions")
BD_CITE = cite("Dassault Systemes, SOLIDWORKS Help 2021: Bend Allowance and Bend Deduction (web page), "
               "accessed 2026",
               "bend deduction = difference between twice the outside setback and the bend allowance",
               url="https://help.solidworks.com/2021/english/solidworks/sldworks/"
                   "c_Bend_Allowance_and_Bend_Deduction.htm")
NIST811 = ("A. Thompson and B. N. Taylor, Guide for the Use of the International System of Units (SI), NIST "
           "Special Publication 811, 2008 ed.")
_KGF_N = 9.80665


def _k_rule(radius, thickness):
    return 0.33 if radius < 2.0 * thickness else 0.5


def _bend(thickness, radius, angle_deg, k):
    a = math.radians(angle_deg)
    ba = a * (radius + k * thickness)
    ossb = math.tan(a / 2.0) * (radius + thickness)
    return ba, ossb, 2.0 * ossb - ba


def _sheet_inputs():
    return [Input("thickness", "mm", "sheet thickness T", gt=0, max=50, aliases=("t",)),
            Input("inside_radius", "mm", "inside bend radius R", min=0, aliases=("radius", "r", "ir")),
            Input("k_factor", "1", "K-factor = neutral-axis position / T (or omit to use the Groover rule)",
                  optional=True, gt=0, max=0.5,
                  range_note="the neutral axis lies in the inner half of the sheet (0 < K <= 0.5)",
                  aliases=("k",))]


_K_ASSUMPTION = ("if K is omitted: K = 0.33 for R < 2T and 0.50 for R >= 2T (Groover rule of thumb); measured "
                 "K from a test bend (k_factor_from_test_bend) is better")


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="bend_allowance",
    title="Sheet metal bend allowance, outside setback and bend deduction (K-factor)",
    description="Bend allowance BA = A*(R + K*T) (arc length of the neutral axis), outside setback "
                "OSSB = tan(A/2)*(R + T) and bend deduction BD = 2*OSSB - BA for one bend of angle A (the angle "
                "the sheet is bent through: 90 deg for an L). Flat length = sum of outside flange lengths - BD.",
    inputs=[*_sheet_inputs(),
            Input("bend_angle", "deg", "bend angle A (angle bent through; 90 deg for a right-angle bend)", gt=0,
                  lt=180, range_note="tan(A/2) is unbounded at 180 deg (use BA only for hems)",
                  aliases=("angle", "a"))],
    outputs=[Output("bend_allowance", "mm", "bend allowance BA (neutral-axis arc length)"),
             Output("outside_setback", "mm", "outside setback OSSB (tangent line to virtual sharp)"),
             Output("bend_deduction", "mm", "bend deduction BD = 2*OSSB - BA"),
             Output("k_factor_used", "1", "K-factor used"),
             Output("neutral_radius", "mm", "neutral-axis radius R + K*T")],
    formula=[("BA = (pi/180) * A * (R + K*T)", BA_CITE), ("OSSB = tan(A/2) * (R + T)", SETBACK),
             ("BD = 2*OSSB - BA", BD_CITE)],
    assumptions=["constant thickness through the bend", "flanges measured on the outside to the virtual sharp "
                 "(intersection of the outer mold lines)", _K_ASSUMPTION],
    citations=[BA_CITE, SETBACK, BD_CITE],
    confidence="high",
    tags=["bend allowance", "bend deduction", "k factor", "k-factor", "outside setback", "sheet metal",
          "flat pattern", "press brake", "unfold"],
    golden=[
        Golden({"thickness": "2 mm", "inside_radius": "2 mm", "k_factor": 0.4, "bend_angle": "90 deg"},
               {"bend_allowance": 4.398229715, "outside_setback": 4.0, "bend_deduction": 3.601770285},
               rel_tol=1e-9,
               source="hand: BA = (pi/2)*(2 + 0.4*2) = 1.5707963*2.8 = 4.3982297 mm; OSSB = tan45*(2 + 2) = 4 mm; "
                      "BD = 8 - 4.3982297 = 3.6017703 mm", kind="hand"),
        Golden({"thickness": "3.2 mm", "inside_radius": "4.75 mm", "bend_angle": "120 deg"},
               {"k_factor_used": 0.33, "bend_allowance": 12.16005796, "outside_setback": 13.76980392},
               rel_tol=1e-8,
               source="hand: R/T = 1.48 < 2 -> K = 0.33 (Groover rule); BA = 2*pi*(120/360)*(4.75 + 0.33*3.2) = "
                      "2.0943951*5.806 = 12.160058 mm; OSSB = tan(60 deg)*(4.75 + 3.2) = 1.7320508*7.95 = "
                      "13.769804 mm", kind="hand"),
    ],
)
def bend_allowance(thickness, inside_radius, k_factor, bend_angle):
    warnings = []
    if k_factor is None:
        k_factor = _k_rule(inside_radius, thickness)
        warnings.append(f"K-factor not given: rule of thumb K = {k_factor:g} used (measure K with a test bend for "
                        "accurate flat patterns)")
    ba, ossb, bd = _bend(thickness, inside_radius, bend_angle, k_factor)
    if bend_angle > 90:
        warnings.append("bend angle > 90 deg: flanges are measured to the virtual sharp; some CAD systems use "
                        "a different flange convention above 90 deg")
    return {"bend_allowance": ba, "outside_setback": ossb, "bend_deduction": bd, "k_factor_used": k_factor,
            "neutral_radius": inside_radius + k_factor * thickness, "_warnings": warnings}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="sheet_flat_length",
    title="Sheet metal flat-pattern (blank) length for a part with several bends",
    description="Developed blank length of a bent sheet-metal part from its outside flange dimensions (each "
                "measured to the virtual sharps) and the bend angles between them: L = sum(flanges) - sum(BD_i), "
                "all bends with the same inside radius, thickness and K-factor.",
    inputs=[Input("flanges", "mm", "outside flange lengths in order, each to the virtual sharp(s)", many=True,
                  min_items=2, max_items=100, gt=0, aliases=("lengths", "segments")),
            Input("bend_angles", "deg", "bend angles between consecutive flanges (one fewer than flanges)",
                  many=True, min_items=1, max_items=99, gt=0, lt=180, aliases=("angles",)),
            *_sheet_inputs()],
    outputs=[Output("flat_length", "mm", "developed (flat) length"),
             Output("total_bend_deduction", "mm", "sum of the bend deductions"),
             Output("bend_deductions", "mm", "bend deduction of each bend", many=True),
             Output("k_factor_used", "1", "K-factor used")],
    formula=[("BD_i = 2*tan(A_i/2)*(R + T) - (pi/180)*A_i*(R + K*T)", BD_CITE),
             "L_flat = sum(flanges) - sum(BD_i)"],
    assumptions=["all bends share R, T and K", "outside dimensions to virtual sharps", _K_ASSUMPTION],
    citations=[BA_CITE, SETBACK, BD_CITE],
    confidence="high",
    tags=["flat pattern", "blank length", "developed length", "sheet metal", "bend deduction", "u channel",
          "bracket", "unfold"],
    constraints=[Constraint("one bend angle between each pair of flanges",
                            lambda v: len(v["bend_angles"]) == len(v["flanges"]) - 1,
                            fix="give n flanges and n - 1 bend angles")],
    golden=[
        Golden({"flanges": ["50 mm", "30 mm"], "bend_angles": ["90 deg"], "thickness": "2 mm",
                "inside_radius": "2 mm", "k_factor": 0.4},
               {"flat_length": 76.398229715, "bend_deductions": [3.601770285]}, rel_tol=1e-9,
               source="hand: BD = 2*1*4 - (pi/2)*(2 + 0.8) = 8 - 4.3982297 = 3.6017703; L = 80 - 3.6017703 = "
                      "76.3982297 mm", kind="hand"),
        Golden({"flanges": ["20 mm", "40 mm", "20 mm"], "bend_angles": ["90 deg", "90 deg"], "thickness": "1.5 mm",
                "inside_radius": "1.5 mm", "k_factor": 0.33},
               {"flat_length": 74.267477344, "total_bend_deduction": 5.732522656}, rel_tol=1e-9,
               source="hand: BA = (pi/2)*(1.5 + 0.495) = 3.1337387; OSSB = 3.0; BD = 6 - 3.1337387 = 2.8662613; "
                      "L = 80 - 2*2.8662613 = 74.2674773 mm", kind="hand"),
    ],
)
def sheet_flat_length(flanges, bend_angles, thickness, inside_radius, k_factor):
    warnings = []
    if k_factor is None:
        k_factor = _k_rule(inside_radius, thickness)
        warnings.append(f"K-factor not given: rule of thumb K = {k_factor:g} used")
    bds = [_bend(thickness, inside_radius, a, k_factor)[2] for a in bend_angles]
    setbacks = [math.tan(math.radians(a) / 2.0) * (inside_radius + thickness) for a in bend_angles]
    for i, fl in enumerate(flanges):
        need = (setbacks[i - 1] if i > 0 else 0.0) + (setbacks[i] if i < len(setbacks) else 0.0)
        if fl < need:
            warnings.append(f"flange {i + 1} ({fl:g} mm) is shorter than its outside setback(s) {need:.3g} mm: "
                            "no straight length is left")
    total = sum(bds)
    return {"flat_length": sum(flanges) - total, "total_bend_deduction": total, "bend_deductions": bds,
            "k_factor_used": k_factor, "_warnings": warnings}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="k_factor_from_test_bend",
    title="K-factor from a test bend (measured flanges and blank length)",
    description="Back-calculates the K-factor of your material, tooling and press brake from a test piece: cut a "
                "blank of known length, bend it, measure both outside flanges to the virtual sharp. "
                "BD = A + B - L, BA = 2*OSSB - BD, K = (BA/angle - R)/T.",
    inputs=[Input("flange_a", "mm", "measured outside flange A (to the virtual sharp)", gt=0),
            Input("flange_b", "mm", "measured outside flange B (to the virtual sharp)", gt=0),
            Input("flat_length", "mm", "blank length before bending", gt=0, aliases=("blank_length",)),
            Input("bend_angle", "deg", "measured bend angle (angle bent through)", gt=0, lt=180, aliases=("angle",)),
            Input("thickness", "mm", "sheet thickness T", gt=0, max=50, aliases=("t",)),
            Input("inside_radius", "mm", "inside bend radius R (measured or from the tooling)", min=0,
                  aliases=("radius", "r"))],
    outputs=[Output("k_factor", "1", "K-factor"), Output("bend_deduction", "mm", "measured bend deduction"),
             Output("bend_allowance", "mm", "bend allowance")],
    formula=[("BD = A + B - L_flat", BD_CITE), ("BA = 2*tan(angle/2)*(R + T) - BD", SETBACK),
             ("K = (BA / angle_rad - R) / T", BA_CITE)],
    assumptions=["single bend, both flanges measured on the outside to the virtual sharp",
                 "the bend radius is uniform and known"],
    citations=[BA_CITE, SETBACK, BD_CITE],
    confidence="high",
    tags=["k factor", "k-factor", "test bend", "calibration", "bend deduction", "press brake", "sheet metal"],
    golden=[
        Golden({"flange_a": "50 mm", "flange_b": "30 mm", "flat_length": "76.398229715 mm", "bend_angle": "90 deg",
                "thickness": "2 mm", "inside_radius": "2 mm"},
               {"k_factor": 0.4, "bend_deduction": 3.601770285}, rel_tol=1e-8,
               source="hand: BD = 80 - 76.3982297 = 3.6017703; BA = 8 - 3.6017703 = 4.3982297; "
                      "K = (4.3982297/1.5707963 - 2)/2 = (2.8 - 2)/2 = 0.4", kind="hand"),
        Golden({"flange_a": "25 mm", "flange_b": "25 mm", "flat_length": "48.26194671 mm", "bend_angle": "90 deg",
                "thickness": "1 mm", "inside_radius": "1 mm"},
               {"k_factor": 0.44, "bend_deduction": 1.73805329, "bend_allowance": 2.26194671}, rel_tol=1e-8,
               source="hand: BD = 50 - 48.2619467 = 1.7380533; BA = 2*tan45*(1 + 1) - 1.7380533 = 2.2619467; "
                      "K = (2.2619467/1.5707963 - 1)/1 = 0.44", kind="hand"),
        Golden({"flange_a": "25 mm", "flange_b": "25 mm", "flat_length": "46 mm", "bend_angle": "90 deg",
                "thickness": "1 mm", "inside_radius": "1 mm"},
               raises="RangeError", source="BD = 4 -> BA = 0 -> K = -1: impossible measurement -> refused",
               kind="hand"),
    ],
)
def k_factor_from_test_bend(flange_a, flange_b, flat_length, bend_angle, thickness, inside_radius):
    a = math.radians(bend_angle)
    bd = flange_a + flange_b - flat_length
    ba = 2.0 * math.tan(a / 2.0) * (inside_radius + thickness) - bd
    k = (ba / a - inside_radius) / thickness
    if not 0.0 < k <= 0.6:
        raise RangeError(f"K-factor = {k:.3g} from these measurements is outside the accepted range 0 < K <= 0.6 "
                         "(the neutral axis lies inside the sheet: physically 0 < K <= 0.5; values up to 0.6 are "
                         "accepted as measurement scatter, with a warning)",
                         fix="re-measure the flanges to the virtual sharp (outside), the blank length and the "
                             "radius; check the angle is the angle bent through")
    warnings = []
    if k > 0.5:
        warnings.append("K slightly above 0.5: within measurement error, but check the measurements")
    return {"k_factor": k, "bend_deduction": bd, "bend_allowance": ba, "_warnings": warnings}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="sheet_bending_force",
    title="Press brake / die bending force for sheet metal (V-die or edge/wiping die)",
    description="Maximum bending force F = Kbf * TS * w * t^2 / D, with Kbf = 1.33 for V-bending and 0.33 for "
                "edge (wiping-die) bending, TS the tensile strength, w the bend length, t the thickness and D the "
                "die opening.",
    inputs=[Input("tensile_strength", "MPa", "ultimate tensile strength of the sheet", gt=0, max=3000,
                  aliases=("uts", "ts")),
            Input("bend_length", "mm", "length of the bend line w", gt=0, aliases=("length", "w")),
            Input("thickness", "mm", "sheet thickness t", gt=0, max=50, aliases=("t",)),
            Input("die_opening", "mm", "die opening dimension D (V-die width)", gt=0, aliases=("v", "d")),
            Input("die", description="bending method", choices={"v_die": "V-bending, Kbf = 1.33",
                                                                  "edge": "edge / wiping-die bending, Kbf = 0.33"},
                  default="v_die", default_note="press-brake V-die bending")],
    outputs=[Output("force", "kN", "maximum bending force"),
             Output("force_tonnes_metric", "1", "same force in metric tonnes-force (1 tf = 9.80665 kN)"),
             Output("force_per_metre", "kN/m", "force per metre of bend length")],
    formula=[("F = Kbf * TS * w * t^2 / D;  Kbf = 1.33 (V-die), 0.33 (edge bending)",
              groover("Sec. 20.2 (bending, engineering analysis: bending force)")),
             ("1 kgf = 9.80665 N", cite(NIST811, "App. B.8 (kilogram-force)"))],
    assumptions=["air or V-die bending at the bottom of the stroke; coining/bottoming needs several times more",
                 "Kbf constants are empirical"],
    citations=[groover("Sec. 20.2 (bending force, Kbf constants)")],
    confidence="medium",
    accuracy="empirical constants; compare with the press-brake maker's tonnage chart",
    tags=["bending force", "press brake", "tonnage", "v die", "sheet metal", "bending", "brake force"],
    golden=[
        Golden({"tensile_strength": "450 MPa", "bend_length": "1000 mm", "thickness": "2 mm",
                "die_opening": "16 mm"},
               {"force": 149.625, "force_per_metre": 149.625, "force_tonnes_metric": 15.25750}, rel_tol=1e-6,
               source="hand: F = 1.33*450*1000*2^2/16 = 149625 N = 149.625 kN; /9.80665 = 15.2575 tf", kind="hand"),
        Golden({"tensile_strength": "300 MPa", "bend_length": "200 mm", "thickness": "3 mm", "die_opening": "10 mm",
                "die": "edge"},
               {"force": 17.82}, rel_tol=1e-9, source="hand: F = 0.33*300*200*9/10 = 17820 N = 17.82 kN",
               kind="hand"),
    ],
)
def sheet_bending_force(tensile_strength, bend_length, thickness, die_opening, die):
    kbf = 1.33 if die == "v_die" else 0.33
    f = kbf * tensile_strength * bend_length * thickness ** 2 / die_opening
    return {"force": f / 1000.0, "force_tonnes_metric": f / (1000.0 * _KGF_N),
            "force_per_metre": f / bend_length}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="sheet_springback",
    title="Sheet metal springback: final radius and angle, overbend for a target angle",
    description="Elastic springback of a bend: Ri/Rf = 4*(Ri*Y/(E*T))^3 - 3*(Ri*Y/(E*T)) + 1, springback factor "
                "Ks = (2Ri/T + 1)/(2Rf/T + 1) = final angle / tool angle, and the tool (overbend) angle needed "
                "to end at a wanted angle.",
    inputs=[Input("inside_radius", "mm", "inside bend radius under load Ri (tool radius)", gt=0,
                  aliases=("ri", "radius")),
            Input("thickness", "mm", "sheet thickness T", gt=0, max=50, aliases=("t",)),
            Input("yield_strength", "MPa", "yield strength Y", gt=0, max=3000, aliases=("y", "sy")),
            Input("modulus", "GPa", "Young's modulus E", gt=0, max=500, aliases=("e",)),
            Input("bend_angle", "deg", "bend angle at the tool (or the wanted final angle)", gt=0, max=180,
                  aliases=("angle",))],
    outputs=[Output("final_radius", "mm", "inside radius after springback Rf"),
             Output("springback_factor", "1", "Ks = final angle / tool angle"),
             Output("final_angle", "deg", "angle after springback for this tool angle"),
             Output("overbend_angle", "deg", "tool angle needed so that the part ends at bend_angle", max=180.0,
                    warn_only=True,
                    bound_note="NOT achievable: a press brake cannot bend past 180 deg, so this final angle cannot "
                               "be reached by overbending alone; bottom or coin the bend (less springback), use a "
                               "smaller tool radius, or accept a smaller final angle")],
    formula=[("Ri/Rf = 4*(Ri*Y/(E*T))^3 - 3*(Ri*Y/(E*T)) + 1", kalpakjian("Sec. 16.5 (bending: springback)")),
             ("Ks = alpha_f/alpha_i = (2*Ri/T + 1) / (2*Rf/T + 1)", kalpakjian("Sec. 16.5 (springback factor)"))],
    assumptions=["pure bending of an elastic-perfectly-plastic sheet, constant thickness",
                 "no bottoming/coining (which reduces springback)", "bend length at the neutral axis is constant"],
    citations=[kalpakjian("Sec. 16.5 (bending of sheets: springback)")],
    confidence="medium",
    accuracy="theoretical; real springback depends on hardening, anisotropy and tooling - verify with a test bend",
    tags=["springback", "spring back", "overbend", "sheet metal", "bending", "final angle", "press brake"],
    golden=[
        Golden({"inside_radius": "10 mm", "thickness": "1 mm", "yield_strength": "300 MPa", "modulus": "200 GPa",
                "bend_angle": "90 deg"},
               {"final_radius": 10.47105617, "springback_factor": 0.957063736, "final_angle": 86.13573620,
                "overbend_angle": 94.03762430}, rel_tol=1e-8,
               source="hand: x = 10*300/(200000*1) = 0.015; Ri/Rf = 4*0.015^3 - 3*0.015 + 1 = 0.9550135; "
                      "Rf = 10.471056 mm; Ks = 21/(2*10.471056 + 1) = 0.9570637; 90*Ks = 86.1357 deg; "
                      "90/Ks = 94.0376 deg", kind="hand"),
        Golden({"inside_radius": "5 mm", "thickness": "2 mm", "yield_strength": "250 MPa", "modulus": "70 GPa",
                "bend_angle": "45 deg"},
               {"final_radius": 5.137599649}, rel_tol=1e-8,
               source="hand: x = 5*250/(70000*2) = 0.00892857; Ri/Rf = 4*7.1178e-7 - 0.0267857 + 1 = 0.97321713; "
                      "Rf = 5/0.97321713 = 5.1375996 mm", kind="hand"),
        Golden({"inside_radius": "100 mm", "thickness": "0.5 mm", "yield_strength": "500 MPa", "modulus": "70 GPa",
                "bend_angle": "90 deg"},
               raises="RangeError", source="Ri*Y/(E*T) = 1.43 > 0.5: the bend stays elastic (no permanent set)",
               kind="hand"),
    ],
)
def sheet_springback(inside_radius, thickness, yield_strength, modulus, bend_angle):
    x = inside_radius * yield_strength / (modulus * 1000.0 * thickness)
    if x >= 0.5:
        raise RangeError(f"Ri*Y/(E*T) = {x:.3g} >= 0.5: the sheet does not yield, it springs back fully",
                         fix="use a smaller tool radius (tighter bend) or check Y and E units (MPa, GPa)")
    ratio = 4.0 * x ** 3 - 3.0 * x + 1.0
    rf = inside_radius / ratio
    ks = (2.0 * inside_radius / thickness + 1.0) / (2.0 * rf / thickness + 1.0)
    return {"final_radius": rf, "springback_factor": ks, "final_angle": bend_angle * ks,
            "overbend_angle": bend_angle / ks}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="min_bend_radius",
    title="Minimum sheet-metal bend radius (from material table or tensile reduction of area)",
    description="Smallest inside bend radius before the outer surface cracks: from the tabulated R_min/T of "
                "common sheet metals (soft or hard condition), or from the tensile reduction of area r with "
                "R_min/T = 50/r - 1 (r in percent).",
    inputs=[Input("thickness", "mm", "sheet thickness T", gt=0, max=50, aliases=("t",)),
            Input("material", description="sheet material (row of manufacturing.min_bend_radius)",
                  table="manufacturing.min_bend_radius", optional=True),
            Input("condition", description="temper", choices={"soft": "annealed", "hard": "cold-worked / hard"},
                  default="soft", default_note="annealed (soft) condition"),
            Input("reduction_of_area", "1", "tensile reduction of area r as a fraction (e.g. '40 %')",
                  optional=True, gt=0, max=1, aliases=("ra", "reduction"))],
    outputs=[Output("r_over_t", "1", "minimum R/T"), Output("min_radius", "mm", "minimum inside bend radius")],
    formula=[("R_min/T from table (soft / hard)", kalpakjian("Table 16.3 (minimum bend radius)")),
             ("R_min/T = 50/r - 1  (r = tensile reduction of area in %)", kalpakjian("Sec. 16.5 (minimum bend "
                                                                                       "radius)"))],
    assumptions=["bend line perpendicular to the rolling direction (bending parallel to it cracks earlier)",
                 "smooth, burr-free edges (burrs on the tension side cause cracks)"],
    citations=[kalpakjian("Sec. 16.5 and Table 16.3 (minimum bend radius)")],
    confidence="medium",
    tags=["minimum bend radius", "bend radius", "cracking", "sheet metal", "aluminum", "stainless", "r/t"],
    constraints=[Constraint.exactly(1, ["material", "reduction_of_area"])],
    golden=[
        Golden({"thickness": "1.5 mm", "material": "aluminum_alloys", "condition": "hard"},
               {"r_over_t": 6.0, "min_radius": 9.0}, rel_tol=1e-9,
               source="hand: Kalpakjian Table 16.3 aluminum alloys hard = 6T; 6*1.5 = 9 mm", kind="hand"),
        Golden({"thickness": "2 mm", "reduction_of_area": "20 %"}, {"r_over_t": 1.5, "min_radius": 3.0},
               rel_tol=1e-9, source="hand: R/T = 50/20 - 1 = 1.5; R = 1.5*2 = 3 mm", kind="hand"),
    ],
)
def min_bend_radius(thickness, material, condition, reduction_of_area):
    warnings = []
    if material is not None:
        rt = get_table("manufacturing.min_bend_radius").value(f"r_over_t_{condition}", {"material": material})
    else:
        rt = 50.0 / (reduction_of_area * 100.0) - 1.0
        if rt < 0:
            warnings.append("r >= 50 %: the formula gives R/T < 0, i.e. the sheet can be folded flat (R = 0)")
            rt = 0.0
    return {"r_over_t": rt, "min_radius": rt * thickness, "_warnings": warnings}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="blanking_punching",
    title="Blanking / punching force and punch-die clearance (punch and die sizes)",
    description="Shearing force F = S*t*L (S = shear strength) or F = 0.7*UTS*t*L, clearance per side c = Ac*t "
                "(Ac given or from the material group table) and the punch and die sizes: blanking -> die = "
                "blank size, punch = blank - 2c; punching (piercing) -> punch = hole size, die = hole + 2c. "
                "L defaults to pi*size for round features.",
    inputs=[Input("thickness", "mm", "sheet thickness t", gt=0, max=50, aliases=("t",)),
            Input("feature_size", "mm", "blank or hole size (diameter for round features)", gt=0,
                  aliases=("diameter", "size")),
            Input("cut_length", "mm", "total sheared length L (omit for a round feature: L = pi*size)",
                  optional=True, gt=0, aliases=("perimeter",)),
            Input("operation", description="what is kept", choices={"blanking": "the cut-out piece is the part",
                                                                     "punching": "the hole is the feature"}),
            Input("shear_strength", "MPa", "shear strength S of the sheet (or give tensile_strength)",
                  optional=True, gt=0, max=3000),
            Input("tensile_strength", "MPa", "UTS (F = 0.7*UTS*t*L) if the shear strength is not known",
                  optional=True, gt=0, max=3000, aliases=("uts",)),
            Input("clearance_allowance", "1", "clearance allowance Ac = c/t (or give group)", optional=True, gt=0,
                  max=0.2, aliases=("ac",)),
            Input("group", description="sheet group (row of manufacturing.punch_die_clearance)",
                  table="manufacturing.punch_die_clearance", optional=True)],
    outputs=[Output("force", "kN", "maximum shearing force"),
             Output("force_tonnes_metric", "1", "same force in metric tonnes-force"),
             Output("clearance", "mm", "clearance per side c"), Output("punch_size", "mm", "punch size"),
             Output("die_size", "mm", "die opening size"), Output("cut_length_used", "mm", "sheared length L")],
    formula=[("F = S * t * L", groover("Sec. 20.1 (sheet-metal cutting, engineering analysis: cutting forces)")),
             ("F = 0.7 * UTS * t * L", kalpakjian("Sec. 16.2 (shearing: punch force)")),
             ("c = Ac * t; blanking: D_die = D_blank, D_punch = D_blank - 2c; punching: D_punch = D_hole, "
              "D_die = D_hole + 2c", groover("Sec. 20.1 (clearance in sheet-metal cutting, Table 20.1)"))],
    assumptions=["flat punch (no shear angle on the punch face)", "sharp, correctly cleared tooling",
                 "force is the peak force; stripping force is extra"],
    citations=[groover("Sec. 20.1 (sheet-metal cutting)"), kalpakjian("Sec. 16.2")],
    confidence="medium",
    tags=["blanking", "punching", "piercing", "punch force", "tonnage", "die clearance", "punch size", "die size",
          "sheet metal", "stamping"],
    constraints=[Constraint.exactly(1, ["shear_strength", "tensile_strength"]),
                 Constraint.exactly(1, ["clearance_allowance", "group"])],
    golden=[
        Golden({"thickness": "3.2 mm", "feature_size": "150 mm", "operation": "blanking", "shear_strength": "310 MPa",
                "group": "group_3_hard_steel"},
               {"force": 467.4689869, "clearance": 0.24, "die_size": 150.0, "punch_size": 149.52}, rel_tol=1e-8,
               source="hand (data of Groover 4e Example 20.1, half-hard cold-rolled steel): c = 0.075*3.2 = 0.24 mm; "
                      "die = 150 mm, punch = 150 - 0.48 = 149.52 mm; F = 310*3.2*pi*150 = 467469 N", kind="hand"),
        Golden({"thickness": "2 mm", "feature_size": "10 mm", "operation": "punching", "tensile_strength": "400 MPa",
                "clearance_allowance": 0.06},
               {"force": 17.59291886, "clearance": 0.12, "punch_size": 10.0, "die_size": 10.24}, rel_tol=1e-8,
               source="hand: L = pi*10 = 31.41593 mm; F = 0.7*400*2*31.41593 = 17592.9 N; c = 0.06*2 = 0.12 mm; "
                      "die = 10 + 0.24 = 10.24 mm", kind="hand"),
    ],
)
def blanking_punching(thickness, feature_size, cut_length, operation, shear_strength, tensile_strength,
                      clearance_allowance, group):
    if cut_length is None:
        cut_length = math.pi * feature_size
    if clearance_allowance is None:
        clearance_allowance = get_table("manufacturing.punch_die_clearance").value("ac", {"group": group})
    if shear_strength is not None:
        f = shear_strength * thickness * cut_length
    else:
        f = 0.7 * tensile_strength * thickness * cut_length
    c = clearance_allowance * thickness
    if operation == "blanking":
        die, punch = feature_size, feature_size - 2.0 * c
    else:
        punch, die = feature_size, feature_size + 2.0 * c
    if punch <= 0:
        raise RangeError("the punch would have zero or negative size", fix="check feature_size and thickness")
    warnings = []
    if operation == "punching" and feature_size < thickness:
        warnings.append("hole smaller than the sheet thickness: punch buckling/breakage risk")
    return {"force": f / 1000.0, "force_tonnes_metric": f / (1000.0 * _KGF_N), "clearance": c,
            "punch_size": punch, "die_size": die, "cut_length_used": cut_length, "_warnings": warnings}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="deep_draw_cup",
    title="Deep drawing a cylindrical cup: blank size, draw ratio, drawing and holding force",
    description="Flat-bottom cylindrical cup: blank diameter D = sqrt(Dp^2 + 4*Dp*h) (equal surface area), draw "
                "ratio DR = D/Dp (limit ~2.0), reduction r = (D - Dp)/D (limit ~0.5), t/D (> 1 %), maximum "
                "drawing force F = pi*Dp*t*TS*(D/Dp - 0.7) and blank holder force "
                "Fh = 0.015*Y*pi*(D^2 - (Dp + 2.2t + 2Rd)^2).",
    inputs=[Input("cup_diameter", "mm", "cup (punch) diameter Dp", gt=0, aliases=("dp", "punch_diameter")),
            Input("cup_height", "mm", "cup height h", gt=0, aliases=("height", "h")),
            Input("thickness", "mm", "sheet thickness t", gt=0, max=20, aliases=("t",)),
            Input("tensile_strength", "MPa", "tensile strength TS", gt=0, max=3000, aliases=("uts", "ts")),
            Input("yield_strength", "MPa", "yield strength Y", gt=0, max=3000, aliases=("y",)),
            Input("die_radius", "mm", "die corner radius Rd", min=0, aliases=("rd",))],
    outputs=[Output("blank_diameter", "mm", "starting blank diameter D"),
             Output("draw_ratio", "1", "draw ratio DR = D/Dp"), Output("reduction", "1", "reduction r = (D - Dp)/D"),
             Output("thickness_ratio_percent", "%", "t/D x 100"),
             Output("drawing_force", "kN", "maximum drawing force"),
             Output("holding_force", "kN", "blank holder force"),
             Output("feasibility", "text", "check against DR <= 2.0, r <= 0.5, t/D >= 1 %")],
    formula=[("D = sqrt(Dp^2 + 4*Dp*h)  (bottom area + wall area = blank area, thin wall)",
              groover("Sec. 20.3 (drawing, engineering analysis: blank size determination)")),
             ("DR = D/Dp <= 2.0;  r = (D - Dp)/D <= 0.50;  t/D >= 1 %",
              groover("Sec. 20.3 (drawing, engineering analysis: measures of drawing)")),
             ("F = pi*Dp*t*TS*(D/Dp - 0.7);  Fh = 0.015*Y*pi*(D^2 - (Dp + 2.2*t + 2*Rd)^2)",
              groover("Sec. 20.3 (drawing, engineering analysis: drawing and holding forces)"))],
    assumptions=["single draw without ironing; sharp punch corner (no corner radius in the blank size)",
                 "thickness unchanged (area constancy)", "empirical force estimates"],
    citations=[groover("Sec. 20.3 (drawing)")],
    confidence="medium",
    accuracy="empirical force estimates; trim allowance not included in the blank size",
    tags=["deep drawing", "cup", "blank diameter", "draw ratio", "drawing force", "blank holder", "sheet metal",
          "stamping"],
    golden=[
        Golden({"cup_diameter": "50 mm", "cup_height": "30 mm", "thickness": "1 mm", "tensile_strength": "350 MPa",
                "yield_strength": "200 MPa", "die_radius": "5 mm"},
               {"blank_diameter": 92.19544457, "draw_ratio": 1.843908891, "reduction": 0.457673855,
                "drawing_force": 62.88967597, "holding_force": 43.64765470}, rel_tol=1e-8,
               source="hand: D = sqrt(2500 + 6000) = 92.195445 mm; DR = 1.8439089; r = 42.195445/92.195445 = "
                      "0.4576739; F = pi*50*1*350*(1.8439089 - 0.7) = 62889.7 N; Fh = 0.015*200*pi*(8500 - 62.2^2) "
                      "= 9.424778*4631.16 = 43647.7 N", kind="hand"),
        Golden({"cup_diameter": "40 mm", "cup_height": "60 mm", "thickness": "0.8 mm", "tensile_strength": "300 MPa",
                "yield_strength": "180 MPa", "die_radius": "4 mm"},
               {"blank_diameter": 105.8300524, "draw_ratio": 2.645751311}, rel_tol=1e-8,
               source="hand: D = sqrt(1600 + 9600) = sqrt(11200) = 105.830052 mm; DR = 2.6457513 (> 2: needs "
                      "redrawing)", kind="hand"),
    ],
)
def deep_draw_cup(cup_diameter, cup_height, thickness, tensile_strength, yield_strength, die_radius):
    d = math.sqrt(cup_diameter ** 2 + 4.0 * cup_diameter * cup_height)
    dr = d / cup_diameter
    red = (d - cup_diameter) / d
    tr = thickness / d * 100.0
    f = math.pi * cup_diameter * thickness * tensile_strength * (dr - 0.7)
    inner = cup_diameter + 2.2 * thickness + 2.0 * die_radius
    fh = 0.015 * yield_strength * math.pi * max(0.0, d ** 2 - inner ** 2)
    issues = []
    if dr > 2.0:
        issues.append(f"DR = {dr:.3g} > 2.0 (needs redrawing in several steps)")
    if red > 0.5:
        issues.append(f"r = {red:.3g} > 0.5")
    if tr < 1.0:
        issues.append(f"t/D = {tr:.3g} % < 1 % (wrinkling risk)")
    text = "OK for a single draw (DR <= 2.0, r <= 0.5, t/D >= 1 %)" if not issues else "NOT OK: " + "; ".join(issues)
    return {"blank_diameter": d, "draw_ratio": dr, "reduction": red, "thickness_ratio_percent": tr,
            "drawing_force": f / 1000.0, "holding_force": fh / 1000.0, "feasibility": text}
