"""Flat plates (small-deflection Kirchhoff theory): circular plates under uniform pressure or a central load, and
rectangular plates under uniform pressure (Roark coefficient tables)."""
from __future__ import annotations

import math

from engcalc.core import Golden, Input, Output, RangeError, calculator, cite, get_table

from ._refs import C_ROARK7_PLATES, C_ROARK_PLATES, C_TWK_CIRC, C_TWK_STRIP, ROARK8, TIMO_PLATES2, inp_e, inp_nu

C_TWK_CENTER = cite(TIMO_PLATES2, "Ch. 3, Secs. 18-19 (circular plate loaded at the centre; load distributed over a "
                                  "small circle, equivalent radius r0' = sqrt(1.6 r0^2 + h^2) - 0.675 h for r0 < "
                                  "0.5 h)")
C_ROARK_CIRC = cite(ROARK8, "Ch. 11, Table 11.2 (formulas for flat circular plates of constant thickness)")


def _plate_warn(w: float, t: float, span: float) -> list[str]:
    out = []
    if w > 0.5 * t:
        out.append(f"deflection {w:.4g} m exceeds half the thickness: membrane (large-deflection) action makes the "
                   "plate stiffer and the small-deflection result conservative but inaccurate")
    if span / t < 10:
        out.append("span/thickness < 10: thick plate, transverse shear deformation increases the deflection")
    return out


@calculator(
    id="circular_plate_uniform_load",
    title="Circular flat plate under uniform pressure: deflection and stress (clamped or SS edge)",
    description="Maximum deflection and bending stresses of a solid circular plate of constant thickness under "
                "uniform pressure with a clamped (built-in) or simply supported edge: diaphragms, covers, "
                "tank bottoms, sensor membranes, speaker / microphone plates.",
    inputs=[Input("pressure", "Pa", "uniform pressure q, e.g. '100 kPa', '15 psi'", gt=0, aliases=("q",)),
            Input("radius", "m", "plate radius a (half the diameter)", gt=0, aliases=("a",)),
            Input("thickness", "m", "plate thickness t", gt=0, aliases=("t",)), inp_e(), inp_nu(),
            Input("edge", "text", "edge support", choices={
                "clamped": "edge built-in (no rotation): bolted flange, welded cover",
                "simply_supported": "edge free to rotate: plate resting on a ring"})],
    outputs=[Output("flexural_rigidity", "N*m", "plate rigidity D = E t^3 / (12 (1 - nu^2))"),
             Output("deflection_max", "m", "deflection at the centre"),
             Output("stress_max", "Pa", "maximum bending stress (clamped: radial at the edge; SS: at the centre)"),
             Output("stress_center", "Pa", "bending stress at the centre (radial = tangential)"),
             Output("stress_edge", "Pa", "radial bending stress at the edge (0 for simply supported)")],
    formula=["D = E t^3 / (12 (1 - nu^2))",
             "clamped: w = q a^4 / (64 D), sigma_edge = 3 q a^2 / (4 t^2), sigma_c = 3 (1 + nu) q a^2 / (8 t^2)",
             "simply supported: w = (5 + nu) q a^4 / (64 (1 + nu) D), sigma_c = 3 (3 + nu) q a^2 / (8 t^2)"],
    assumptions=["thin plate (t < a/10), small deflection (w < t/2)", "linear elastic, isotropic, constant thickness",
                 "ideal edge condition (real clamps are partly flexible)"],
    citations=[C_TWK_CIRC, C_ROARK_CIRC],
    confidence="high",
    tags=["circular plate", "diaphragm", "membrane", "flat plate", "cover plate", "disc", "pressure plate",
          "clamped plate", "plate deflection", "plate stress"],
    golden=[
        Golden({"pressure": "100 kPa", "radius": "100 mm", "thickness": "5 mm", "youngs_modulus": "200 GPa",
                "poisson_ratio": 0.3, "edge": "clamped"},
               {"flexural_rigidity": 2289.3772894, "deflection_max": 6.825e-5, "stress_max": "30 MPa",
                "stress_center": "19.5 MPa", "stress_edge": "30 MPa"}, rel_tol=1e-8,
               source="hand: D = 200e9*0.005^3/(12*0.91) = 2289.377 N*m; w = 1e5*0.1^4/(64*2289.377) = 6.825e-5 m; "
                      "sigma_edge = 3*1e5*0.01/(4*2.5e-5) = 30 MPa; sigma_c = 3*1.3*1e5*0.01/(8*2.5e-5) = 19.5 MPa",
               kind="hand"),
        Golden({"pressure": "100 kPa", "radius": "100 mm", "thickness": "5 mm", "youngs_modulus": "200 GPa",
                "poisson_ratio": 0.3, "edge": "simply_supported"},
               {"deflection_max": 2.7825e-4, "stress_max": "49.5 MPa", "stress_edge": 0.0}, rel_tol=1e-8,
               source="hand: w = 5.3*1e5*1e-4/(64*1.3*2289.377) = 2.7825e-4 m (= 4.077x clamped); sigma_c = "
                      "3*3.3*1e5*0.01/(8*2.5e-5) = 49.5 MPa", kind="hand"),
    ],
)
def circular_plate_uniform_load(pressure, radius, thickness, youngs_modulus, poisson_ratio, edge):
    q, a, t, nu = pressure, radius, thickness, poisson_ratio
    d = youngs_modulus * t ** 3 / (12.0 * (1.0 - nu * nu))
    if edge == "clamped":
        w = q * a ** 4 / (64.0 * d)
        se, sc = 3.0 * q * a * a / (4.0 * t * t), 3.0 * (1.0 + nu) * q * a * a / (8.0 * t * t)
        smax = se
    else:
        w = (5.0 + nu) * q * a ** 4 / (64.0 * (1.0 + nu) * d)
        se, sc = 0.0, 3.0 * (3.0 + nu) * q * a * a / (8.0 * t * t)
        smax = sc
    out = {"flexural_rigidity": d, "deflection_max": w, "stress_max": smax, "stress_center": sc, "stress_edge": se}
    warn = _plate_warn(w, t, 2 * a)
    if warn:
        out["_warnings"] = warn
    return out


@calculator(
    id="circular_plate_center_load",
    title="Circular flat plate with a central load on a small circle: deflection, stress",
    description="Centre deflection and maximum bending stress of a solid circular plate (clamped or simply supported "
                "edge) loaded by a force P spread over a small central circle of radius r0 (a pin, a sensor tip, a "
                "push-rod on a cover).",
    inputs=[Input("load", "N", "total central load P", gt=0, aliases=("p", "force")),
            Input("radius", "m", "plate radius a", gt=0, aliases=("a",)),
            Input("load_radius", "m", "radius r0 of the loaded circle (small compared with a)", gt=0, aliases=("r0",)),
            Input("thickness", "m", "plate thickness t", gt=0, aliases=("t",)), inp_e(), inp_nu(),
            Input("edge", "text", "edge support", choices=["clamped", "simply_supported"])],
    outputs=[Output("deflection_max", "m", "centre deflection (point-load formula)"),
             Output("stress_center", "Pa", "radial bending stress under the load"),
             Output("stress_edge", "Pa", "radial bending stress at the edge (0 for simply supported)"),
             Output("stress_max", "Pa", "maximum bending stress"),
             Output("equivalent_load_radius", "m", "r0' used for the stress (thick-plate correction)")],
    formula=["D = E t^3 / (12 (1 - nu^2))", "clamped: w = P a^2 / (16 pi D); simply supported: "
             "w = (3 + nu) P a^2 / (16 pi (1 + nu) D)",
             "r0' = sqrt(1.6 r0^2 + t^2) - 0.675 t if r0 < 0.5 t, else r0",
             "clamped: sigma_c = 3 P (1 + nu) ln(a / r0') / (2 pi t^2), sigma_edge = 3 P / (2 pi t^2)",
             "simply supported: sigma_c = 3 P [(1 + nu) ln(a / r0') + 1] / (2 pi t^2)"],
    assumptions=["r0 small compared with a", "thin plate, small deflection", "linear elastic, isotropic"],
    citations=[C_TWK_CENTER, C_ROARK_CIRC],
    confidence="medium",
    accuracy="deflection exact for a point load; stress under the load depends on the load-spread model "
             "(Timoshenko equivalent radius)",
    tags=["circular plate", "central load", "point load", "concentrated load", "diaphragm", "push rod", "plate stress"],
    golden=[
        Golden({"load": "1000 N", "radius": "100 mm", "load_radius": "5 mm", "thickness": "5 mm",
                "youngs_modulus": "200 GPa", "poisson_ratio": 0.3, "edge": "clamped"},
               {"deflection_max": 8.689859893e-5, "stress_edge": "19.0985932 MPa", "stress_center": "74.3785535 MPa",
                "equivalent_load_radius": 0.005}, rel_tol=1e-8,
               source="hand: D = 2289.377; w = 1000*0.01/(16*pi*2289.377) = 8.68986e-5 m; r0 = 5 mm = t -> r0' = r0; "
                      "sigma_edge = 3*1000/(2*pi*2.5e-5) = 19.09859 MPa; sigma_c = 19.09859*1.3*ln(20) = 74.37855 MPa",
               kind="hand"),
        Golden({"load": "1000 N", "radius": "100 mm", "load_radius": "1 mm", "thickness": "5 mm",
                "youngs_modulus": "200 GPa", "poisson_ratio": 0.3, "edge": "simply_supported"},
               {"deflection_max": 2.205887511e-4, "equivalent_load_radius": 1.782518783e-3,
                "stress_center": "119.0851831 MPa", "stress_edge": 0.0}, rel_tol=1e-8,
               source="hand: w = 3.3*1000*0.01/(16*pi*1.3*2289.377) = 2.205888e-4 m; r0 = 1 mm < 0.5t -> r0' = "
                      "sqrt(1.6e-6 + 2.5e-5) - 0.675*0.005 = 1.782519e-3 m; sigma = 19.09859*(1.3*ln(0.1/1.782519e-3) "
                      "+ 1) = 119.0852 MPa", kind="hand"),
    ],
)
def circular_plate_center_load(load, radius, load_radius, thickness, youngs_modulus, poisson_ratio, edge):
    p, a, t, nu = load, radius, thickness, poisson_ratio
    if load_radius >= a:
        raise RangeError("load_radius must be smaller than the plate radius", fix="use circular_plate_uniform_load "
                                                                                "for a load over the whole plate")
    d = youngs_modulus * t ** 3 / (12.0 * (1.0 - nu * nu))
    r0e = math.sqrt(1.6 * load_radius ** 2 + t * t) - 0.675 * t if load_radius < 0.5 * t else load_radius
    k = 3.0 * p / (2.0 * math.pi * t * t)
    if edge == "clamped":
        w = p * a * a / (16.0 * math.pi * d)
        sc, se = k * (1.0 + nu) * math.log(a / r0e), k
    else:
        w = (3.0 + nu) * p * a * a / (16.0 * math.pi * (1.0 + nu) * d)
        sc, se = k * ((1.0 + nu) * math.log(a / r0e) + 1.0), 0.0
    out = {"deflection_max": w, "stress_center": sc, "stress_edge": se, "stress_max": max(sc, se),
           "equivalent_load_radius": r0e}
    warn = _plate_warn(w, t, 2 * a)
    if load_radius > 0.2 * a:
        warn.append("load_radius > 0.2 a: the small-load-circle formulas lose accuracy")
    if warn:
        out["_warnings"] = warn
    return out


@calculator(
    id="rectangular_plate_uniform_load",
    title="Rectangular flat plate under uniform pressure (all edges simply supported or fixed)",
    description="Maximum bending stress, centre stress and maximum deflection of a rectangular plate of constant "
                "thickness under uniform pressure with all four edges simply supported or all fixed, from Roark's "
                "coefficient tables (interpolated in a/b; nu = 0.3). Enclosure panels, tank walls, lids, PCB "
                "stiffening plates, windows.",
    inputs=[Input("pressure", "Pa", "uniform pressure q", gt=0, aliases=("q",)),
            Input("side_a", "m", "one side length", gt=0, aliases=("a", "length")),
            Input("side_b", "m", "the other side length (the calculator uses b = shorter side)", gt=0,
                  aliases=("b", "width")),
            Input("thickness", "m", "plate thickness t", gt=0, aliases=("t",)), inp_e(),
            Input("edge", "text", "edge support (same on all four edges)", choices={
                "simply_supported": "edges free to rotate (resting / thin gasket)",
                "fixed": "edges clamped (welded, thick bolted flange)"})],
    outputs=[Output("aspect_ratio", "1", "a / b (longer over shorter side)"),
             Output("stress_max", "Pa", "maximum bending stress (SS: centre; fixed: middle of the long edge)"),
             Output("stress_center", "Pa", "bending stress at the plate centre"),
             Output("deflection_max", "m", "deflection at the centre"),
             Output("beta", "1", "stress coefficient used"), Output("alpha", "1", "deflection coefficient used")],
    formula=["sigma_max = beta q b^2 / t^2", "y_max = alpha q b^4 / (E t^3)",
             "beta, alpha from Roark Table 11.4 (case 1a SS, case 8a fixed), linear in a/b; beyond the table the "
             "infinite-strip values are used"],
    assumptions=["nu = 0.3 (table basis)", "thin plate, small deflection (y < t/2)", "uniform pressure over the whole "
                 "plate", "ideal edge conditions"],
    citations=[C_ROARK_PLATES, C_ROARK7_PLATES, C_TWK_STRIP],
    confidence="high",
    accuracy="table coefficients to 3-4 figures; linear interpolation in a/b adds < 1%",
    tags=["rectangular plate", "flat plate", "panel", "enclosure wall", "lid", "tank wall", "window",
          "plate deflection", "roark", "plate stress"],
    golden=[
        Golden({"pressure": "10 kPa", "side_a": "0.5 m", "side_b": "0.5 m", "thickness": "5 mm",
                "youngs_modulus": "200 GPa", "edge": "simply_supported"},
               {"aspect_ratio": 1.0, "stress_max": "28.74 MPa", "deflection_max": 1.11e-3, "beta": 0.2874,
                "alpha": 0.0444}, rel_tol=1e-9,
               source="Roark 8e Table 11.4 case 1a, a/b = 1: beta = 0.2874, alpha = 0.0444; hand: sigma = "
                      "0.2874*1e4*0.25/2.5e-5 = 28.74 MPa; y = 0.0444*1e4*0.0625/(200e9*1.25e-7) = 1.11e-3 m",
               kind="published"),
        Golden({"pressure": "10 kPa", "side_a": "1 m", "side_b": "0.5 m", "thickness": "5 mm",
                "youngs_modulus": "200 GPa", "edge": "fixed"},
               {"stress_max": "49.74 MPa", "stress_center": "24.72 MPa", "deflection_max": 6.925e-4}, rel_tol=1e-9,
               source="Roark 8e Table 11.4 case 8a, a/b = 2: beta1 = 0.4974, beta2 = 0.2472, alpha = 0.0277; hand: "
                      "sigma = 0.4974*1e8 = 49.74 MPa; centre 24.72 MPa; y = 0.0277*625/25000 = 6.925e-4 m",
               kind="published"),
        Golden({"pressure": "10 kPa", "side_a": "0.5 m", "side_b": "0.55 m", "thickness": "5 mm",
                "youngs_modulus": "200 GPa", "edge": "simply_supported"},
               {"aspect_ratio": 1.1, "beta": 0.3318, "stress_max": "33.18 MPa", "deflection_max": 1.325e-3},
               rel_tol=1e-9,
               source="hand: sides sorted -> a/b = 0.55/0.5 = 1.1; beta = (0.2874 + 0.3762)/2 = 0.3318, alpha = "
                      "0.0530; sigma = 0.3318*1e8 = 33.18 MPa; y = 0.0530*625/25000 = 1.325e-3 m", kind="hand"),
        Golden({"pressure": "10 kPa", "side_a": "3 m", "side_b": "0.5 m", "thickness": "5 mm",
                "youngs_modulus": "200 GPa", "edge": "fixed"},
               {"beta": 0.5, "stress_max": "50 MPa", "alpha": 0.0284}, rel_tol=1e-9,
               source="hand: a/b = 6 > 2 (table end) -> infinite-strip values beta1 = 0.5, alpha = 0.0284 (Roark "
                      "Table 11.4 case 8a, a/b = infinity); sigma = 0.5*1e8 = 50 MPa", kind="hand"),
    ],
)
def rectangular_plate_uniform_load(pressure, side_a, side_b, thickness, youngs_modulus, edge):
    a, b = max(side_a, side_b), min(side_a, side_b)
    r = a / b
    warn = []
    tid = "mechanics_solids.plate_rect_ss_uniform" if edge == "simply_supported" else "mechanics_solids.plate_rect_fixed_uniform"
    tbl = get_table(tid)
    rmax = 5.0 if edge == "simply_supported" else 2.0
    if r <= rmax:
        if edge == "simply_supported":
            v = tbl.lookup({}, r, ["beta", "alpha"])["values"]
            beta = bc = v["beta"]["value"]
        else:
            v = tbl.lookup({}, r, ["beta1", "beta2", "alpha"])["values"]
            beta, bc = v["beta1"]["value"], v["beta2"]["value"]
        alpha = v["alpha"]["value"]
    else:
        inf = get_table("mechanics_solids.plate_rect_infinite_strip").lookup(
            {"edge": "simply_supported" if edge == "simply_supported" else "fixed"}, None,
            ["beta_max", "beta_center", "alpha"])["values"]
        beta, bc, alpha = inf["beta_max"]["value"], inf["beta_center"]["value"], inf["alpha"]["value"]
        warn.append(f"a/b = {r:.4g} is beyond the tabulated {rmax:g}: infinite-strip coefficients used "
                    "(slightly conservative)")
    q, t = pressure, thickness
    w = alpha * q * b ** 4 / (youngs_modulus * t ** 3)
    warn += _plate_warn(w, t, b)
    out = {"aspect_ratio": r, "stress_max": beta * q * b * b / (t * t), "stress_center": bc * q * b * b / (t * t),
           "deflection_max": w, "beta": beta, "alpha": alpha}
    if warn:
        out["_warnings"] = warn
    return out
