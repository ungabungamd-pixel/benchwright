"""Torsion: circular shafts and tubes, shaft sizing, solid rectangular bars, thin-walled closed (Bredt) and open
sections. (Power / torque / speed: dynamics_vibration.power_torque_speed.)"""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, calculator

from ._refs import C_BEER_TORSION, C_GERE_TORSION, C_ROARK_TORSION, C_SHIG_TORSION, inp_g, inp_len

_TQ = Input("torque", "N*m", "applied torque T, e.g. '50 N*m', '30 lbf*ft', '2 kgf*cm'", min=0, aliases=("t",))


@calculator(
    id="torsion_round_shaft",
    title="Torsion of a solid or hollow round shaft: shear stress, angle of twist, stiffness",
    description="Maximum (outer-surface) and inner-surface shear stress, angle of twist, polar moment and torsional "
                "stiffness of a circular shaft or tube under a torque.",
    inputs=[_TQ, Input("d_outer", "m", "outer diameter", gt=0, aliases=("diameter", "d")),
            Input("d_inner", "m", "inner (bore) diameter; omit for a solid shaft", min=0, optional=True),
            inp_len("length", "shaft length L between the torque application points"), inp_g()],
    outputs=[Output("tau_max", "Pa", "maximum shear stress at the outer surface T (do/2) / J"),
             Output("tau_inner", "Pa", "shear stress at the bore T (di/2) / J (0 for solid)"),
             Output("angle_of_twist", "rad", "angle of twist T L / (G J)"),
             Output("angle_of_twist_deg", "deg", "angle of twist in degrees"),
             Output("polar_moment", "m^4", "polar moment of area J = pi (do^4 - di^4) / 32"),
             Output("torsional_stiffness", "N*m/rad", "torsional stiffness G J / L")],
    formula=["J = pi (do^4 - di^4) / 32", "tau = T r / J (solid: 16 T / (pi d^3))", "phi = T L / (G J)",
             "k_t = G J / L"],
    assumptions=["linear elastic, circular cross-section (plane sections stay plane)", "uniform torque and section "
                 "along L", "no stress concentration at keyways or shoulders"],
    citations=[C_GERE_TORSION],
    confidence="high",
    tags=["torsion", "shaft", "shear stress", "angle of twist", "polar moment", "torsional stiffness", "tube",
          "drive shaft", "16T/pi d^3", "TL/GJ"],
    constraints=[Constraint("d_inner < d_outer", lambda v: v["d_inner"] is None or v["d_inner"] < v["d_outer"],
                            fix="the bore must be smaller than the outer diameter")],
    golden=[
        Golden({"torque": "1 kN*m", "d_outer": "50 mm", "length": "1 m", "shear_modulus": "80 GPa"},
               {"tau_max": "40.7436654 MPa", "angle_of_twist": 0.0203718327, "angle_of_twist_deg": 1.1672200356,
                "polar_moment": 6.135923152e-7, "torsional_stiffness": 49087.385212, "tau_inner": 0.0}, rel_tol=1e-8,
               abs_tol=1e-12,
               source="hand: J = pi*0.05^4/32 = 6.1359232e-7 m^4; tau = 16*1000/(pi*0.05^3) = 40.74367 MPa; phi = "
                      "1000*1/(80e9*6.1359232e-7) = 0.02037183 rad = 1.16722 deg; k = 80e9*6.1359e-7/1 = 49087.4",
               kind="hand"),
        Golden({"torque": "1 kN*m", "d_outer": "50 mm", "d_inner": "40 mm", "length": "1 m", "shear_modulus": "80 GPa"},
               {"tau_max": "69.0102734 MPa", "tau_inner": "55.2082187 MPa", "polar_moment": 3.622649029e-7},
               rel_tol=1e-8,
               source="hand: J = pi*(0.05^4 - 0.04^4)/32 = 3.622649e-7; tau_o = 1000*0.025/J = 69.01027 MPa; "
                      "tau_i = 1000*0.02/J = 55.20822 MPa", kind="hand"),
    ],
)
def torsion_round_shaft(torque, d_outer, d_inner, length, shear_modulus):
    do, di = d_outer, (d_inner or 0.0)
    j = math.pi * (do ** 4 - di ** 4) / 32.0
    phi = torque * length / (shear_modulus * j)
    return {"tau_max": torque * do / 2.0 / j, "tau_inner": torque * di / 2.0 / j, "angle_of_twist": phi,
            "angle_of_twist_deg": math.degrees(phi), "polar_moment": j, "torsional_stiffness": shear_modulus * j / length}


@calculator(
    id="shaft_diameter_for_torque",
    title="Required shaft diameter for a torque (allowable shear stress and optional twist limit)",
    description="Minimum diameter of a solid (or hollow, with a given bore ratio) round shaft so that the torsional "
                "shear stress stays below an allowable value and, optionally, the twist per unit length stays below "
                "a limit.",
    inputs=[Input("torque", "N*m", "design torque T", gt=0, aliases=("t",)),
            Input("allowable_shear", "Pa", "allowable shear stress tau_allow (e.g. 0.3 S_y / safety factor)", gt=0),
            Input("bore_ratio", "1", "inner/outer diameter ratio di/do for a hollow shaft", min=0, lt=1,
                  default=0.0, default_note="0 = solid shaft"),
            Input("twist_limit", "rad/m", "allowable twist per unit length, e.g. '0.25 deg/m' (omit for none)",
                  gt=0, optional=True),
            Input("shear_modulus", "Pa", "shear modulus G (needed with twist_limit)", gt=0, optional=True,
                  aliases=("g",))],
    outputs=[Output("d_required", "m", "required outer diameter (largest of the criteria)"),
             Output("d_strength", "m", "diameter from the stress criterion"),
             Output("governing", "text", "which criterion governs: 'strength' or 'twist'")],
    formula=["strength: d = [16 T / (pi tau_allow (1 - k^4))]^(1/3)",
             "twist: d = [32 T / (pi G theta_allow (1 - k^4))]^(1/4)", "k = di / do"],
    assumptions=["pure torsion (combine with bending using shaft_combined_stress)", "linear elastic",
                 "no stress concentration (keyways reduce strength)"],
    citations=[C_GERE_TORSION],
    confidence="high",
    tags=["shaft size", "shaft diameter", "design", "torsion", "sizing", "allowable shear", "twist limit",
          "motor shaft"],
    constraints=[Constraint("shear_modulus given with twist_limit",
                            lambda v: v["twist_limit"] is None or v["shear_modulus"] is not None,
                            fix="give shear_modulus G with twist_limit")],
    golden=[
        Golden({"torque": "1 kN*m", "allowable_shear": "40 MPa"},
               {"d_required": 0.0503079599, "d_strength": 0.0503079599, "governing": "strength"}, rel_tol=1e-8,
               source="hand: d = (16*1000/(pi*40e6))^(1/3) = (1.2732395e-4)^(1/3) = 0.05030796 m", kind="hand"),
        Golden({"torque": "1 kN*m", "allowable_shear": "40 MPa", "twist_limit": "0.25 deg/m",
                "shear_modulus": "80 GPa"},
               {"d_required": 0.0734976047, "governing": "twist"}, rel_tol=1e-8,
               source="hand: theta = 0.25 deg/m = 4.3633e-3 rad/m; d = (32*1000/(pi*80e9*4.3633e-3))^(1/4) = "
                      "0.0734976 m > 0.0503 m -> twist governs", kind="hand"),
        Golden({"torque": "1 kN*m", "allowable_shear": "40 MPa", "bore_ratio": 0.8},
               {"d_strength": 0.0599682336}, rel_tol=1e-8,
               source="hand: d = (16*1000/(pi*40e6*(1 - 0.8^4)))^(1/3) = (1.2732e-4/0.5904)^(1/3) = 0.0599682 m",
               kind="hand"),
    ],
)
def shaft_diameter_for_torque(torque, allowable_shear, bore_ratio, twist_limit, shear_modulus):
    f = 1.0 - bore_ratio ** 4
    ds = (16.0 * torque / (math.pi * allowable_shear * f)) ** (1.0 / 3.0)
    if twist_limit is None:
        return {"d_required": ds, "d_strength": ds, "governing": "strength"}
    dt = (32.0 * torque / (math.pi * shear_modulus * twist_limit * f)) ** 0.25
    return {"d_required": max(ds, dt), "d_strength": ds, "governing": "strength" if ds >= dt else "twist"}


@calculator(
    id="torsion_rectangular_bar",
    title="Torsion of a solid rectangular or square bar: max shear stress, twist, J",
    description="St-Venant torsion of a solid rectangular bar (flat bar, key, square bar): torsion constant, maximum "
                "shear stress (at the middle of the longer sides) and angle of twist, by Roark's closed-form fits.",
    inputs=[_TQ, Input("side_a", "m", "one side of the rectangle", gt=0, aliases=("width",)),
            Input("side_b", "m", "the other side (the calculator sorts long/short)", gt=0, aliases=("thickness",)),
            inp_len("length", "bar length"), inp_g()],
    outputs=[Output("torsion_constant", "m^4", "St-Venant torsion constant J (K in Roark)"),
             Output("tau_max", "Pa", "maximum shear stress at the middle of the long sides"),
             Output("angle_of_twist", "rad", "angle of twist T L / (G J)"),
             Output("torsional_stiffness", "N*m/rad", "G J / L")],
    formula=["a = long side / 2, b = short side / 2, r = b / a",
             "K = a b^3 [16/3 - 3.36 r (1 - r^4 / 12)]",
             "tau_max = 3 T / (8 a b^2) [1 + 0.6095 r + 0.8865 r^2 - 1.8023 r^3 + 0.9100 r^4]", "phi = T L / (K G)"],
    assumptions=["solid homogeneous rectangle, free warping (no end restraint)", "linear elastic", "sharp corners"],
    citations=[C_ROARK_TORSION, C_SHIG_TORSION, C_BEER_TORSION],
    confidence="high",
    accuracy="within 0.5% of the exact St-Venant series (Beer 7e Table 3.1 coefficients)",
    tags=["torsion", "rectangular bar", "square bar", "flat bar", "key", "noncircular torsion", "torsion constant",
          "st venant"],
    golden=[
        Golden({"torque": "1 kN*m", "side_a": "100 mm", "side_b": "50 mm", "length": "1 m", "shear_modulus": "80 GPa"},
               {"tau_max": "16.2601626 MPa", "torsion_constant": 2.8625e-6}, rel_tol=5e-3,
               source="Beer, Johnston, DeWolf, Mazurek 7e Table 3.1, a/b = 2: c1 = 0.246 -> tau = 1000/(0.246*0.1*"
                      "0.05^2) = 16.260 MPa; c2 = 0.229 -> J = 0.229*0.1*0.05^3 = 2.8625e-6 m^4 (Roark fit: 16.296 MPa, "
                      "2.8610e-6)", kind="published"),
        Golden({"torque": "1 kN*m", "side_a": "50 mm", "side_b": "50 mm", "length": "1 m", "shear_modulus": "80 GPa"},
               {"tau_max": "38.4615385 MPa", "torsion_constant": 8.7875e-7}, rel_tol=3e-3,
               source="Beer 7e Table 3.1, square a/b = 1: c1 = 0.208 -> tau = 1000/(0.208*0.05^3) = 38.4615 MPa; "
                      "c2 = 0.1406 -> J = 0.1406*0.05^4 = 8.7875e-7 m^4", kind="published"),
        Golden({"torque": "1 kN*m", "side_a": "10 mm", "side_b": "100 mm", "length": "1 m", "shear_modulus": "80 GPa"},
               {"tau_max": "320.43111 MPa", "torsion_constant": 3.123335083e-8, "angle_of_twist": 0.4002132229},
               rel_tol=1e-7,
               source="hand (Roark fit, sides given in either order): a = 50, b = 5 mm, r = 0.1: K = 0.05*0.005^3*"
                      "(5.333333 - 0.336*(1 - 1e-4/12)) = 3.1233351e-8; tau = 3*1000/(8*0.05*0.005^2)*1.0681037 = "
                      "320.4311 MPa (Beer a/b = 10: 0.312 -> 320.51); phi = 1000/(80e9*3.12334e-8) = 0.400213 rad",
               kind="hand"),
    ],
)
def torsion_rectangular_bar(torque, side_a, side_b, length, shear_modulus):
    a, b = max(side_a, side_b) / 2.0, min(side_a, side_b) / 2.0
    r = b / a
    k = a * b ** 3 * (16.0 / 3.0 - 3.36 * r * (1.0 - r ** 4 / 12.0))
    tau = 3.0 * torque / (8.0 * a * b * b) * (1.0 + 0.6095 * r + 0.8865 * r * r - 1.8023 * r ** 3 + 0.9100 * r ** 4)
    return {"torsion_constant": k, "tau_max": tau, "angle_of_twist": torque * length / (k * shear_modulus),
            "torsional_stiffness": k * shear_modulus / length}


@calculator(
    id="torsion_thin_walled_closed",
    title="Torsion of a thin-walled closed tube of any shape (Bredt-Batho)",
    description="Shear flow, shear stress, torsion constant and angle of twist of a thin-walled closed section "
                "(box, oval, airfoil skin, rectangular tube) with constant wall thickness, from the area enclosed by "
                "the wall's median line and the median perimeter.",
    inputs=[_TQ, Input("enclosed_area", "m^2", "area A_m enclosed by the median line of the wall", gt=0,
                       aliases=("am",)),
            Input("wall_thickness", "m", "wall thickness t (constant)", gt=0, aliases=("t_wall",)),
            Input("median_perimeter", "m", "length of the wall's median line p", gt=0, aliases=("perimeter",)),
            inp_len("length", "member length L"), inp_g()],
    outputs=[Output("shear_flow", "N/m", "shear flow q = T / (2 A_m)"),
             Output("tau", "Pa", "shear stress T / (2 A_m t)"),
             Output("torsion_constant", "m^4", "J = 4 A_m^2 t / p"),
             Output("angle_of_twist", "rad", "phi = T L / (G J)")],
    formula=["q = T / (2 A_m)", "tau = q / t", "J = 4 A_m^2 t / p (constant t)", "phi = T L / (G J)"],
    assumptions=["thin wall (t << section dimensions)", "single closed cell, constant thickness", "no warping "
                 "restraint, no buckling of the wall"],
    citations=[C_GERE_TORSION, C_SHIG_TORSION],
    confidence="high",
    tags=["thin-walled tube", "bredt", "closed section", "box section torsion", "shear flow", "torsion constant",
          "frame tube", "chassis"],
    constraints=[Constraint("median perimeter large enough to enclose the area",
                            lambda v: v["median_perimeter"] ** 2 >= 4 * math.pi * v["enclosed_area"] * (1 - 1e-6),
                            fix="p^2 must be >= 4 pi A_m (a circle encloses the most area for a given perimeter)")],
    golden=[
        Golden({"torque": "1 kN*m", "enclosed_area": "0.01 m^2", "wall_thickness": "5 mm", "median_perimeter": "0.4 m",
                "length": "2 m", "shear_modulus": "26 GPa"},
               {"shear_flow": 50000.0, "tau": "10 MPa", "torsion_constant": 5e-6, "angle_of_twist": 0.0153846154},
               rel_tol=1e-8,
               source="hand: 100 mm square median line: q = 1000/(2*0.01) = 50 kN/m; tau = 50000/0.005 = 10 MPa; "
                      "J = 4*1e-4*0.005/0.4 = 5e-6 m^4; phi = 1000*2/(26e9*5e-6) = 0.0153846 rad", kind="hand"),
        Golden({"torque": "1 kN*m", "enclosed_area": "7853.98163 mm^2", "wall_thickness": "2 mm",
                "median_perimeter": "314.159265 mm", "length": "1 m", "shear_modulus": "80 GPa"},
               {"tau": "31.8309886 MPa", "torsion_constant": 1.570796327e-6}, rel_tol=1e-7,
               source="hand: round tube r = 50 mm, t = 2 mm: tau = 1000/(2*pi*0.05^2*0.002) = 31.83099 MPa; J = "
                      "4 A^2 t/p = 2 pi r^3 t = 1.5707963e-6 m^4 (thin-tube polar moment)", kind="hand"),
    ],
)
def torsion_thin_walled_closed(torque, enclosed_area, wall_thickness, median_perimeter, length, shear_modulus):
    q = torque / (2.0 * enclosed_area)
    j = 4.0 * enclosed_area ** 2 * wall_thickness / median_perimeter
    return {"shear_flow": q, "tau": q / wall_thickness, "torsion_constant": j,
            "angle_of_twist": torque * length / (shear_modulus * j)}


@calculator(
    id="torsion_thin_open_section",
    title="Torsion of thin-walled open sections (strip, angle, channel, I) from wall segments",
    description="Torsion constant J = sum(b t^3 / 3), maximum shear stress and twist of an open thin-walled section "
                "(flat strip, angle, channel, tee, I-beam, slit tube) made of rectangular wall segments.",
    inputs=[_TQ, Input("segment_lengths", "m", "length b of each wall segment (along the median line)", gt=0, many=True,
                       max_items=50),
            Input("segment_thicknesses", "m", "thickness t of each segment", gt=0, many=True, max_items=50),
            inp_len("length", "member length L"), inp_g()],
    outputs=[Output("torsion_constant", "m^4", "J = sum(b t^3 / 3)"),
             Output("tau_max", "Pa", "maximum shear stress T t_max / J (in the thickest segment)"),
             Output("angle_of_twist", "rad", "phi = T L / (G J)")],
    formula=["J = sum(b_i t_i^3) / 3", "tau_max = T t_max / J", "phi = T L / (G J)"],
    assumptions=["thin segments (b >> t)", "free warping (no restraint at the ends)", "corner/fillet effects "
                 "neglected (re-entrant corners raise local stress)"],
    citations=[C_SHIG_TORSION],
    confidence="high",
    tags=["open section", "thin-walled", "torsion constant", "angle", "channel", "I-beam torsion", "strip",
          "slit tube", "sheet metal"],
    constraints=[Constraint("one thickness per segment",
                            lambda v: len(v["segment_lengths"]) == len(v["segment_thicknesses"]),
                            fix="give the same number of segment lengths and thicknesses")],
    golden=[
        Golden({"torque": "1 N*m", "segment_lengths": ["100 mm"], "segment_thicknesses": ["2 mm"], "length": "1 m",
                "shear_modulus": "80 GPa"},
               {"torsion_constant": 2.666666667e-10, "tau_max": "7.5 MPa", "angle_of_twist": 0.046875}, rel_tol=1e-8,
               source="hand: J = 0.1*0.002^3/3 = 2.66667e-10 m^4; tau = 1*0.002/J = 7.5 MPa (= 3T/(b t^2)); "
                      "phi = 1/(80e9*2.66667e-10) = 0.046875 rad", kind="hand"),
        Golden({"torque": "2 N*m", "segment_lengths": ["50 mm", "45 mm"], "segment_thicknesses": ["5 mm", "5 mm"],
                "length": "1 m", "shear_modulus": "80 GPa"},
               {"torsion_constant": 3.958333333e-9, "tau_max": "2.5263158 MPa"}, rel_tol=1e-7,
               source="hand: 50x50x5 angle as 50 + 45 mm legs: J = 95*125/3 = 3958.33 mm^4; tau = 2*0.005/3.95833e-9 = "
                      "2.52632 MPa", kind="hand"),
    ],
)
def torsion_thin_open_section(torque, segment_lengths, segment_thicknesses, length, shear_modulus):
    j = sum(b * t ** 3 for b, t in zip(segment_lengths, segment_thicknesses)) / 3.0
    return {"torsion_constant": j, "tau_max": torque * max(segment_thicknesses) / j,
            "angle_of_twist": torque * length / (shear_modulus * j)}
