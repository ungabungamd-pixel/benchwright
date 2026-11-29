"""Columns: Euler buckling, Euler-Johnson (intermediate columns), secant formula for eccentric loads, and the
AISC 360-16 flexural-buckling strength of steel columns. Effective length L_e = K L, K from table
mechanics_solids.column_effective_length or given directly."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, get_table

from ._refs import (C_AISC_E3, C_AISC_K, C_GERE_COLUMNS, C_SHIG_COLUMNS, C_SHIG_EULER_C, bisect_root, inp_e,
                    inp_i, inp_len)


def _k_inputs() -> list[Input]:
    return [Input("end_condition", description="idealized end conditions (row of table "
                                                "mechanics_solids.column_effective_length); or give k_factor",
                  table="mechanics_solids.column_effective_length", optional=True),
            Input("k_basis", "text", "which K from the table", choices={
                "recommended": "recommended design value (allows for imperfect fixity)",
                "theoretical": "theoretical value for ideal ends"}, default="recommended",
                  default_note="AISC recommends the design values for real connections"),
            Input("k_factor", "1", "effective-length factor K given directly (instead of end_condition)", gt=0,
                  max=10, optional=True, aliases=("k",))]


def _k_constraint() -> Constraint:
    return Constraint.exactly(1, ["end_condition", "k_factor"],
                              fix="give either end_condition (e.g. 'pinned_pinned', 'fixed_free') or k_factor")


def _k(end_condition, k_basis, k_factor) -> float:
    if k_factor is not None:
        return k_factor
    col = "k_recommended" if k_basis == "recommended" else "k_theoretical"
    return get_table("mechanics_solids.column_effective_length").value(col, {"end_condition": end_condition})


@calculator(
    id="euler_buckling",
    title="Euler critical buckling load of a slender column (with end-condition K factor)",
    description="Elastic (Euler) critical load, critical stress, effective length, radius of gyration and "
                "slenderness ratio of an ideal straight column with centric load. Use column_euler_johnson to "
                "check whether the column is slender enough for Euler to apply.",
    inputs=[inp_e(), inp_i("i", "LEAST second moment of area of the cross-section (buckling axis)"),
            Input("area", "m^2", "cross-sectional area A", gt=0), inp_len("length", "unbraced column length L"),
            *_k_inputs()],
    outputs=[Output("k_used", "1", "effective-length factor K used"),
             Output("effective_length", "m", "L_e = K L"),
             Output("radius_of_gyration", "m", "r = sqrt(I / A)"),
             Output("slenderness", "1", "slenderness ratio L_e / r"),
             Output("p_critical", "N", "Euler critical load pi^2 E I / L_e^2"),
             Output("sigma_critical", "Pa", "critical stress P_cr / A")],
    formula=["L_e = K L", "P_cr = pi^2 E I / L_e^2", "sigma_cr = pi^2 E / (L_e / r)^2, r = sqrt(I / A)"],
    assumptions=["ideal straight, prismatic, linear-elastic column with centric load",
                 "valid only if sigma_cr is below the proportional limit (slender column)",
                 "no lateral-torsional or local buckling"],
    citations=[C_GERE_COLUMNS, C_SHIG_COLUMNS, C_AISC_K],
    confidence="high",
    tags=["buckling", "euler", "column", "critical load", "strut", "slenderness", "effective length", "K factor",
          "compression member", "pushrod"],
    constraints=[_k_constraint()],
    golden=[
        Golden({"youngs_modulus": "200 GPa", "i": "8e-7 m^4", "area": "1e-3 m^2", "length": "3 m", "k_factor": 1},
               {"p_critical": 175459.6338, "effective_length": 3.0, "radius_of_gyration": 0.0282842712,
                "slenderness": 106.0660172, "sigma_critical": "175.4596338 MPa"}, rel_tol=1e-8,
               source="hand: Pcr = pi^2*200e9*8e-7/3^2 = 9.8696044*160000/9 = 175459.63 N; r = sqrt(8e-4) = "
                      "0.0282843 m; L/r = 106.066; sigma = 175.46 MPa", kind="hand"),
        Golden({"youngs_modulus": "200 GPa", "i": "8e-7 m^4", "area": "1e-3 m^2", "length": "3 m",
                "end_condition": "fixed_free"},
               {"k_used": 2.1, "p_critical": 39786.765033}, rel_tol=1e-8,
               source="AISC 360-16 Table C-A-7.1 case (e) recommended K = 2.1; hand: Pcr = pi^2*1.6e5/(2.1*3)^2 = "
                      "39786.77 N", kind="hand"),
        Golden({"youngs_modulus": "200 GPa", "i": "8e-7 m^4", "area": "1e-3 m^2", "length": "3 m",
                "end_condition": "fixed_fixed", "k_basis": "theoretical"},
               {"k_used": 0.5, "p_critical": 701838.53519}, rel_tol=1e-8,
               source="theoretical K = 0.5 (AISC Table C-A-7.1 case (a)); hand: Pcr = 4*175459.63 = 701838.54 N",
               kind="hand"),
    ],
)
def euler_buckling(youngs_modulus, i, area, length, end_condition, k_basis, k_factor):
    k = _k(end_condition, k_basis, k_factor)
    le = k * length
    r = math.sqrt(i / area)
    p = math.pi ** 2 * youngs_modulus * i / le ** 2
    return {"k_used": k, "effective_length": le, "radius_of_gyration": r, "slenderness": le / r, "p_critical": p,
            "sigma_critical": p / area}


@calculator(
    id="column_euler_johnson",
    title="Column critical load: Euler (slender) or J. B. Johnson parabola (intermediate)",
    description="Critical buckling load of a centrically loaded column, choosing the Euler formula above the "
                "transition slenderness and the Johnson parabolic formula below it (intermediate columns where "
                "yielding interacts with buckling).",
    inputs=[inp_e(), inp_i("i", "LEAST second moment of area"), Input("area", "m^2", "cross-sectional area A", gt=0),
            inp_len("length", "unbraced column length L"),
            Input("yield_strength", "Pa", "compressive yield strength S_y, e.g. '250 MPa'", gt=0, max="5000 MPa",
                  aliases=("sy",)), *_k_inputs()],
    outputs=[Output("slenderness", "1", "slenderness ratio L_e / r"),
             Output("transition_slenderness", "1", "(L_e / r)_1 = sqrt(2 pi^2 E / S_y)"),
             Output("regime", "text", "'euler' (slender) or 'johnson' (intermediate)"),
             Output("p_critical", "N", "governing critical load"),
             Output("sigma_critical", "Pa", "critical stress P_cr / A"),
             Output("p_euler", "N", "Euler load for reference (unconservative below the transition)")],
    formula=["(L_e/r)_1 = sqrt(2 pi^2 E / S_y)", "L_e/r >= (L_e/r)_1: sigma_cr = pi^2 E / (L_e/r)^2",
             "L_e/r < (L_e/r)_1: sigma_cr = S_y - (S_y L_e / (2 pi r))^2 / E", "P_cr = sigma_cr A"],
    assumptions=["straight, centrically loaded column", "the Johnson parabola is tangent to the Euler curve at "
                 "sigma = S_y / 2", "no local buckling; apply a design factor to P_cr",
                 "Shigley's end constant C equals 1 / K^2 (table mechanics_solids.euler_end_constants)"],
    citations=[C_SHIG_COLUMNS, C_AISC_K, C_SHIG_EULER_C],
    confidence="high",
    tags=["column", "buckling", "johnson", "euler", "intermediate column", "critical load", "strut", "slenderness",
          "transition slenderness", "short column"],
    constraints=[_k_constraint()],
    golden=[
        Golden({"youngs_modulus": "200 GPa", "i": "8e-7 m^4", "area": "1e-3 m^2", "length": "2 m",
                "yield_strength": "250 MPa", "k_factor": 1},
               {"slenderness": 70.71067812, "transition_slenderness": 125.6637061, "regime": "johnson",
                "p_critical": 210421.41264, "p_euler": 394784.17604}, rel_tol=1e-8,
               source="hand: L/r = 2/0.0282843 = 70.711 < sqrt(2*pi^2*200e9/250e6) = 125.664 -> Johnson: sigma = "
                      "250e6 - (250e6*70.711/(2 pi))^2/200e9 = 250 - 39.5786 = 210.4214 MPa; P = 210421.4 N; Euler "
                      "would give pi^2*1.6e5/4 = 394784 N", kind="hand"),
        Golden({"youngs_modulus": "200 GPa", "i": "8e-7 m^4", "area": "1e-3 m^2", "length": "6 m",
                "yield_strength": "250 MPa", "end_condition": "pinned_pinned"},
               {"regime": "euler", "p_critical": 43864.908449, "sigma_critical": "43.864908449 MPa"}, rel_tol=1e-8,
               source="hand: L/r = 212.13 > 125.66 -> Euler: pi^2*200e9*8e-7/36 = 43864.91 N", kind="hand"),
    ],
)
def column_euler_johnson(youngs_modulus, i, area, length, yield_strength, end_condition, k_basis, k_factor):
    k = _k(end_condition, k_basis, k_factor)
    r = math.sqrt(i / area)
    s = k * length / r
    s1 = math.sqrt(2.0 * math.pi ** 2 * youngs_modulus / yield_strength)
    pe = math.pi ** 2 * youngs_modulus * area / s ** 2
    if s >= s1:
        sc, regime = pe / area, "euler"
    else:
        sc, regime = yield_strength - (yield_strength * s / (2.0 * math.pi)) ** 2 / youngs_modulus, "johnson"
    return {"slenderness": s, "transition_slenderness": s1, "regime": regime, "p_critical": sc * area,
            "sigma_critical": sc, "p_euler": pe}


@calculator(
    id="column_secant_formula",
    title="Eccentrically loaded column: secant formula max stress, deflection and first-yield load",
    description="Maximum compressive stress and lateral deflection of a column with a load applied at eccentricity e "
                "(secant formula), the load at which the extreme fibre first yields (solved numerically) and the "
                "corresponding load factor.",
    inputs=[Input("load", "N", "compressive load P (magnitude)", gt=0, aliases=("p",)),
            Input("eccentricity", "m", "load eccentricity e from the centroid (same at both ends)", min=0,
                  aliases=("e",)),
            Input("c", "m", "distance from the centroid to the extreme fibre on the compression side", gt=0),
            Input("area", "m^2", "cross-sectional area A", gt=0),
            inp_i("i", "second moment of area about the bending axis (plane of the eccentricity)"),
            inp_len("length", "column length L"), inp_e(),
            Input("yield_strength", "Pa", "compressive yield strength S_y", gt=0, max="5000 MPa", aliases=("sy",)),
            *_k_inputs()],
    outputs=[Output("sigma_max", "Pa", "maximum compressive stress (magnitude)"),
             Output("deflection_max", "m", "maximum lateral deflection e [sec(k L_e / 2) - 1]"),
             Output("p_euler", "N", "Euler load pi^2 E I / L_e^2"),
             Output("load_ratio", "1", "P / P_euler"),
             Output("p_first_yield", "N", "load at which sigma_max reaches S_y"),
             Output("load_factor", "1", "p_first_yield / P (safety factor on load against first yield)")],
    formula=["sigma_max = (P / A) [1 + (e c / r^2) sec((L_e / (2 r)) sqrt(P / (E A)))]",
             "v_max = e [sec((L_e / 2) sqrt(P / (E I))) - 1]",
             "P_y: root of sigma_max(P) = S_y on 0 < P < P_euler (bisection)"],
    assumptions=["initially straight, linear-elastic column", "equal eccentricity at both ends, bending in one "
                 "plane", "derived for pinned ends; other end conditions approximated with L_e = K L",
                 "the secant relation is non-linear in P: apply the safety factor to the LOAD (see load_factor)"],
    citations=[C_GERE_COLUMNS, C_SHIG_COLUMNS],
    confidence="high",
    tags=["secant formula", "eccentric load", "column", "buckling", "beam-column", "eccentricity",
          "maximum stress", "first yield"],
    constraints=[_k_constraint()],
    golden=[
        Golden({"load": "100 kN", "eccentricity": "10 mm", "c": "50 mm", "area": "4e-3 m^2", "i": "4e-6 m^4",
                "length": "2 m", "youngs_modulus": "200 GPa", "yield_strength": "250 MPa", "k_factor": 1},
               {"sigma_max": "38.3241189 MPa", "deflection_max": 6.592951525e-4, "p_euler": 1973920.88,
                "load_ratio": 0.0506605918, "p_first_yield": 570495.49, "load_factor": 5.7049549}, rel_tol=1e-6,
               source="hand: r^2 = 1e-3, ec/r^2 = 0.5; (L/2r) sqrt(P/EA) = 31.6228*0.0111803 = 0.3535534; sec = "
                      "1.0659295; sigma = 25*(1 + 0.5*1.0659295) = 38.32412 MPa; v = 0.01*0.0659295 = 6.59295e-4 m; "
                      "Pe = pi^2*200e9*4e-6/4 = 1973921 N; P_y from an independent bisection of the same secant "
                      "equation = 570495 N (check: sigma_max(570495 N) = 250.0 MPa)", kind="hand"),
        Golden({"load": "100 kN", "eccentricity": "0 mm", "c": "50 mm", "area": "4e-3 m^2", "i": "4e-6 m^4",
                "length": "2 m", "youngs_modulus": "200 GPa", "yield_strength": "250 MPa", "k_factor": 1},
               {"sigma_max": "25 MPa", "deflection_max": 0.0, "p_first_yield": 1e6, "load_factor": 10.0},
               rel_tol=1e-7, abs_tol=1e-12,
               source="hand: e = 0 -> sigma = P/A = 1e5/4e-3 = 25 MPa, no deflection; first yield at A*Sy = "
                      "4e-3*250e6 = 1e6 N < Pe = 1.97e6 N", kind="hand"),
        Golden({"load": "2000 kN", "eccentricity": "10 mm", "c": "50 mm", "area": "4e-3 m^2", "i": "4e-6 m^4",
                "length": "2 m", "youngs_modulus": "200 GPa", "yield_strength": "250 MPa", "k_factor": 1},
               raises="RangeError", source="P above the Euler load (1974 kN) -> column buckles, refused", kind="hand"),
    ],
)
def column_secant_formula(load, eccentricity, c, area, i, length, youngs_modulus, yield_strength, end_condition,
                          k_basis, k_factor):
    k = _k(end_condition, k_basis, k_factor)
    le = k * length
    r2 = i / area
    r = math.sqrt(r2)
    pe = math.pi ** 2 * youngs_modulus * i / le ** 2
    if load >= pe:
        raise RangeError(f"P = {load:.6g} N is at or above the Euler load {pe:.6g} N: the column buckles",
                         fix="reduce the load or the length, or use a stiffer section")

    def smax(p):
        return p / area * (1.0 + eccentricity * c / r2 / math.cos(le / (2.0 * r) * math.sqrt(p / (youngs_modulus * area))))

    s = smax(load)
    v = eccentricity * (1.0 / math.cos(le / 2.0 * math.sqrt(load / (youngs_modulus * i))) - 1.0)
    hi = pe * (1.0 - 1e-12)
    warnings = []
    if smax(hi) < yield_strength:
        py = pe
        warnings.append("the column reaches its Euler load before the extreme fibre yields: p_first_yield = P_euler")
    else:
        py = bisect_root(lambda p: smax(p) - yield_strength, 0.0, hi)
    out = {"sigma_max": s, "deflection_max": v, "p_euler": pe, "load_ratio": load / pe, "p_first_yield": py,
           "load_factor": py / load}
    if s > yield_strength:
        warnings.append(f"sigma_max = {s / 1e6:.4g} MPa exceeds S_y: the column yields at this load")
    if warnings:
        out["_warnings"] = warnings
    return out


@calculator(
    id="column_aisc_e3",
    title="Steel column compressive strength per AISC 360-16 Sec. E3 (flexural buckling)",
    description="Nominal and available (LRFD phi_c Pn, ASD Pn / Omega_c) compressive strength of a steel column "
                "without slender elements, from AISC 360-16 Chapter E, Sec. E3: elastic buckling stress, inelastic "
                "or elastic critical stress.",
    inputs=[Input("yield_strength", "Pa", "specified minimum yield stress F_y, e.g. '50 ksi', '345 MPa'", gt=0,
                  max="700 MPa", aliases=("fy",), range_note="AISC 360-16 covers structural steels up to ~100 ksi"),
            Input("area", "m^2", "gross area A_g", gt=0, aliases=("ag",)),
            Input("radius_of_gyration", "m", "radius of gyration r about the buckling axis (use the least r)", gt=0,
                  aliases=("r",)),
            inp_len("length", "laterally unbraced length L"),
            Input("youngs_modulus", "Pa", "modulus of elasticity E", gt=0, default="29000 ksi",
                  default_note="AISC 360-16: E = 29,000 ksi (200,000 MPa) for steel"), *_k_inputs()],
    outputs=[Output("slenderness", "1", "L_c / r = K L / r"),
             Output("fe", "Pa", "elastic buckling stress F_e = pi^2 E / (L_c / r)^2"),
             Output("fcr", "Pa", "critical stress F_cr"),
             Output("regime", "text", "'inelastic (Eq. E3-2)' or 'elastic (Eq. E3-3)'"),
             Output("pn", "N", "nominal compressive strength P_n = F_cr A_g"),
             Output("phi_pn", "N", "LRFD design strength 0.90 P_n"),
             Output("pn_over_omega", "N", "ASD allowable strength P_n / 1.67")],
    formula=["L_c = K L", "F_e = pi^2 E / (L_c / r)^2 (E3-4)",
             "L_c/r <= 4.71 sqrt(E / F_y) (F_y/F_e <= 2.25): F_cr = 0.658^(F_y / F_e) F_y (E3-2)",
             "otherwise F_cr = 0.877 F_e (E3-3)", "P_n = F_cr A_g (E3-1), phi_c = 0.90, Omega_c = 1.67"],
    assumptions=["doubly symmetric or compact member WITHOUT slender elements (check AISC Table B4.1a width-"
                 "thickness limits; slender elements need Sec. E7)", "flexural buckling governs (no torsional or "
                 "flexural-torsional buckling check, Sec. E4)", "L_c / r preferably <= 200 (AISC E2 user note)"],
    citations=[C_AISC_E3, C_AISC_K],
    confidence="high",
    tags=["AISC", "steel column", "compression member", "buckling", "Fcr", "LRFD", "ASD", "column strength",
          "structural steel", "W shape column"],
    constraints=[_k_constraint()],
    golden=[
        Golden({"yield_strength": "50 ksi", "area": "10 in^2", "radius_of_gyration": "1 in", "length": "100 in",
                "k_factor": 1},
               {"slenderness": 100.0, "fe": "28.6218528 ksi", "fcr": "24.0672093 ksi", "regime": "inelastic (Eq. E3-2)",
                "pn": "240.672093 kip", "phi_pn": "216.604884 kip", "pn_over_omega": "144.115026 kip"}, rel_tol=1e-7,
               source="hand: Fe = pi^2*29000/100^2 = 28.62185 ksi; 100 <= 4.71*sqrt(29000/50) = 113.43 -> Fcr = "
                      "0.658^(50/28.62185)*50 = 24.06721 ksi; Pn = 240.672 kip; phi Pn = 216.605 kip (phi Fcr = 21.66 "
                      "ksi); Pn/1.67 = 144.115 kip", kind="hand"),
        Golden({"yield_strength": "50 ksi", "area": "10 in^2", "radius_of_gyration": "1 in", "length": "150 in",
                "end_condition": "pinned_pinned"},
               {"fe": "12.7208235 ksi", "fcr": "11.1561622 ksi", "regime": "elastic (Eq. E3-3)"}, rel_tol=1e-7,
               source="hand: Lc/r = 150 > 113.43 -> Fe = pi^2*29000/22500 = 12.72082 ksi; Fcr = 0.877*12.72082 = "
                      "11.15616 ksi", kind="hand"),
    ],
)
def column_aisc_e3(yield_strength, area, radius_of_gyration, length, youngs_modulus, end_condition, k_basis,
                   k_factor):
    k = _k(end_condition, k_basis, k_factor)
    s = k * length / radius_of_gyration
    fy, e = yield_strength, youngs_modulus
    fe = math.pi ** 2 * e / s ** 2
    if s <= 4.71 * math.sqrt(e / fy):
        fcr, regime = 0.658 ** (fy / fe) * fy, "inelastic (Eq. E3-2)"
    else:
        fcr, regime = 0.877 * fe, "elastic (Eq. E3-3)"
    pn = fcr * area
    out = {"slenderness": s, "fe": fe, "fcr": fcr, "regime": regime, "pn": pn, "phi_pn": 0.90 * pn,
           "pn_over_omega": pn / 1.67}
    if s > 200:
        out["_warnings"] = [f"L_c/r = {s:.4g} exceeds 200, the AISC E2 recommended limit for compression members"]
    return out
