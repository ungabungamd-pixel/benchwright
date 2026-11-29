"""Axial members, elastic constants, generalized Hooke's law, thermal stress with a gap, pin shear/bearing, strain
rosettes and tabulated elastic properties (impact on an elastic member: dynamics_vibration.impact_on_spring).
Sign convention: tension and elongation positive."""
from __future__ import annotations

import math

from engcalc.core import (Constraint, Golden, Input, Output, RangeError, calculator, cite, constants,
                          convert, get_table)

from ._refs import (C_GERE_AXIAL, C_GERE_G, C_GERE_HOOKE, C_GERE_SHEAR, C_GERE_STRAIN,
                    C_GERE_THERMAL, C_SHIG_MATERIALS, C_SHIG_STRAIN, C_TG_ELASTIC, SHIGLEY10,
                    inp_e, inp_len, inp_nu)

_ALPHA = Input("alpha", "1/K", "coefficient of linear thermal expansion, e.g. '12e-6 1/K' (steel), "
                                "'23e-6 1/K' (aluminium); may be negative", min=-1e-4, max=1e-3, optional=True,
               range_note="|alpha| of solids is below ~1e-3 1/K")


# ------------------------------------------------------------------------------------------------ axial bar
@calculator(
    id="axial_bar",
    title="Axially loaded bar: stress, strain, elongation (incl. thermal), stiffness, strain energy",
    description="Prismatic bar under a centric axial force (tension +): normal stress P/A, strain, elongation "
                "PL/(EA) plus optional free thermal elongation alpha dT L, axial stiffness EA/L and elastic strain "
                "energy P^2 L/(2EA).",
    inputs=[Input("force", "N", "axial force P (tension positive, compression negative)", aliases=("p", "load")),
            inp_len("length", "bar length L"),
            Input("area", "m^2", "cross-sectional area A", gt=0, aliases=("a",)),
            inp_e(),
            Input("delta_t", "delta_K", "uniform temperature change (rise positive) for free thermal elongation; "
                                        "omit for none", optional=True),
            _ALPHA],
    outputs=[Output("stress", "Pa", "normal stress sigma = P / A"),
             Output("strain", "1", "mechanical strain sigma / E"),
             Output("elongation", "m", "total change of length PL/(EA) + alpha dT L (lengthening positive)"),
             Output("stiffness", "N/m", "axial stiffness k = E A / L"),
             Output("strain_energy", "J", "elastic strain energy U = P^2 L / (2 E A)")],
    formula=["sigma = P / A", "epsilon = sigma / E", "delta = P L / (E A) + alpha dT L", "k = E A / L",
             "U = P^2 L / (2 E A)"],
    assumptions=["prismatic, homogeneous, linear-elastic bar", "centric load, uniform stress (away from load "
                 "application points: Saint-Venant)", "thermal part: bar free to expand (no restraint)",
                 "compression: no buckling check (see euler_buckling)"],
    citations=[C_GERE_AXIAL, C_GERE_THERMAL],
    confidence="high",
    tags=["axial stress", "normal stress", "P/A", "tension", "compression", "elongation", "deformation", "PL/AE",
          "strain", "axial stiffness", "strain energy", "thermal expansion", "rod", "bar", "cable", "wire"],
    constraints=[Constraint("delta_t and alpha are given together", lambda v: (v["delta_t"] is None) == (v["alpha"] is None),
                            fix="give both delta_t and alpha for thermal elongation, or neither")],
    golden=[
        Golden({"force": "50 kN", "length": "2 m", "area": "500 mm^2", "youngs_modulus": "200 GPa"},
               {"stress": "100 MPa", "strain": 5e-4, "elongation": "1.0 mm", "stiffness": 5e7, "strain_energy": 25.0},
               source="hand: sigma = 50e3/500e-6 = 100 MPa; eps = 100e6/200e9 = 5e-4; delta = 50e3*2/(200e9*5e-4) = "
                      "1e-3 m; k = 200e9*5e-4/2 = 5e7 N/m; U = 50e3^2*2/(2*200e9*5e-4) = 25 J", kind="hand"),
        Golden({"force": "10 kip", "length": "100 in", "area": "1 in^2", "youngs_modulus": "30000 ksi"},
               {"stress": "10 ksi", "elongation": "0.0333333333 in"}, rel_tol=1e-8,
               source="hand: sigma = 10 kip/1 in^2 = 10 ksi; delta = 10*100/(30000*1) = 0.0333333 in", kind="hand"),
        Golden({"force": "0 N", "length": "2 m", "area": "100 mm^2", "youngs_modulus": "200 GPa", "delta_t": "50 K",
                "alpha": "12e-6 1/K"}, {"elongation": "1.2 mm", "stress": 0.0}, abs_tol=1e-12,
               source="hand: free thermal elongation = 12e-6*50*2 = 1.2e-3 m, no stress", kind="hand"),
        Golden({"force": "1 kN", "length": "0 m", "area": "1 mm^2", "youngs_modulus": "200 GPa"},
               raises="RangeError", source="zero length is refused", kind="hand"),
    ],
)
def axial_bar(force, length, area, youngs_modulus, delta_t, alpha):
    s = force / area
    thermal = (alpha * delta_t * length) if alpha is not None else 0.0
    ea = youngs_modulus * area
    return {"stress": s, "strain": s / youngs_modulus, "elongation": force * length / ea + thermal,
            "stiffness": ea / length, "strain_energy": force * force * length / (2.0 * ea)}


# ------------------------------------------------------------------------------------------------ stepped bar
@calculator(
    id="axial_bars_in_series",
    title="Stepped bar / bars in series under one axial force: total elongation and stresses",
    description="Elongation, segment stresses and overall stiffness of several prismatic segments joined end to "
                "end (stepped shaft, rod with different materials) carrying the same axial force.",
    inputs=[Input("force", "N", "axial force P carried by every segment (tension positive)", aliases=("p",)),
            Input("lengths", "m", "length of each segment", gt=0, many=True, max_items=100),
            Input("areas", "m^2", "cross-sectional area of each segment", gt=0, many=True, max_items=100),
            Input("moduli", "Pa", "Young's modulus of each segment, e.g. ['200 GPa', '70 GPa']", gt=0,
                  max="1200 GPa", many=True, max_items=100)],
    outputs=[Output("elongation", "m", "total elongation sum(P L_i / (E_i A_i))"),
             Output("stresses", "Pa", "normal stress P / A_i in each segment", many=True),
             Output("stiffness", "N/m", "overall stiffness 1 / sum(L_i / (E_i A_i))")],
    formula=["delta = sum_i P L_i / (E_i A_i)", "sigma_i = P / A_i", "k = 1 / sum_i (L_i / (E_i A_i))"],
    assumptions=["same force in every segment (no intermediate loads)", "linear elastic", "uniform stress in each "
                 "segment (stress concentrations at steps ignored)"],
    citations=[C_GERE_AXIAL],
    confidence="high",
    tags=["stepped bar", "bars in series", "segments", "nonuniform bar", "elongation", "axial deformation",
          "composite rod", "springs in series"],
    constraints=[Constraint("lengths, areas and moduli have the same length",
                            lambda v: len(v["lengths"]) == len(v["areas"]) == len(v["moduli"]),
                            fix="give one length, area and modulus per segment")],
    golden=[
        Golden({"force": "10 kN", "lengths": ["1 m", "2 m"], "areas": ["100 mm^2", "200 mm^2"],
                "moduli": ["200 GPa", "100 GPa"]},
               {"elongation": "1.5 mm", "stresses": [100e6, 50e6], "stiffness": 6666666.6667}, rel_tol=1e-9,
               source="hand: d1 = 1e4*1/(200e9*1e-4) = 5e-4 m; d2 = 1e4*2/(100e9*2e-4) = 1e-3 m; total 1.5e-3 m; "
                      "sigma = 1e4/1e-4 = 100 MPa, 1e4/2e-4 = 50 MPa; k = 1e4/1.5e-3 = 6.6667e6 N/m", kind="hand"),
        Golden({"force": "50 kN", "lengths": ["2 m"], "areas": ["500 mm^2"], "moduli": ["200 GPa"]},
               {"elongation": "1 mm", "stresses": [100e6]}, rel_tol=1e-9,
               source="hand: one segment = axial_bar case: 50e3*2/(200e9*5e-4) = 1e-3 m", kind="hand"),
    ],
)
def axial_bars_in_series(force, lengths, areas, moduli):
    flex = sum(l_ / (e * a) for l_, a, e in zip(lengths, areas, moduli))
    return {"elongation": force * flex, "stresses": [force / a for a in areas], "stiffness": 1.0 / flex}


# ------------------------------------------------------------------------------------------------ elastic constants
@calculator(
    id="elastic_constants_isotropic",
    title="Isotropic elastic constants: any two of E, G, nu, K give all (plus Lame lambda)",
    description="Converts between Young's modulus E, shear modulus G, Poisson's ratio nu and bulk modulus K of an "
                "isotropic linear-elastic material. Give exactly two of them.",
    inputs=[Input("youngs_modulus", "Pa", "Young's modulus E", gt=0, max="1200 GPa", optional=True, aliases=("e",)),
            Input("shear_modulus", "Pa", "shear modulus G", gt=0, max="600 GPa", optional=True, aliases=("g",)),
            Input("poisson_ratio", "1", "Poisson's ratio nu", gt=-1, lt=0.5, optional=True, aliases=("nu",),
                  range_note="isotropic stability requires -1 < nu < 0.5"),
            Input("bulk_modulus", "Pa", "bulk modulus K", gt=0, max="1000 GPa", optional=True, aliases=("k",))],
    outputs=[Output("youngs_modulus", "Pa", "Young's modulus E"),
             Output("shear_modulus", "Pa", "shear modulus G = E / (2 (1 + nu))"),
             Output("poisson_ratio", "1", "Poisson's ratio nu"),
             Output("bulk_modulus", "Pa", "bulk modulus K = E / (3 (1 - 2 nu))"),
             Output("lame_lambda", "Pa", "Lame's first parameter lambda = E nu / ((1 + nu)(1 - 2 nu))")],
    formula=[("G = E / (2 (1 + nu))", C_GERE_G), ("K = E / (3 (1 - 2 nu))", C_GERE_HOOKE),
             "lambda = E nu / ((1 + nu)(1 - 2 nu))", "(E,G): nu = E/(2G) - 1; (E,K): nu = (3K - E)/(6K); "
             "(G,K): E = 9 K G / (3K + G)"],
    assumptions=["isotropic, linear-elastic material"],
    citations=[C_TG_ELASTIC],
    confidence="high",
    tags=["elastic constants", "young's modulus", "shear modulus", "modulus of rigidity", "poisson's ratio",
          "bulk modulus", "lame", "material constants", "convert E G nu"],
    constraints=[Constraint.exactly(2, ["youngs_modulus", "shear_modulus", "poisson_ratio", "bulk_modulus"])],
    golden=[
        Golden({"youngs_modulus": "200 GPa", "poisson_ratio": 0.3},
               {"shear_modulus": "76.9230769 GPa", "bulk_modulus": "166.666667 GPa", "lame_lambda": "115.384615 GPa"},
               rel_tol=1e-8,
               source="hand: G = 200/(2*1.3) = 76.9230769 GPa; K = 200/(3*0.4) = 166.666667 GPa; lambda = "
                      "200*0.3/(1.3*0.4) = 115.384615 GPa", kind="hand"),
        Golden({"youngs_modulus": "200 GPa", "shear_modulus": "80 GPa"},
               {"poisson_ratio": 0.25, "bulk_modulus": "133.333333 GPa", "lame_lambda": "80 GPa"}, rel_tol=1e-8,
               source="hand: nu = 200/(2*80) - 1 = 0.25; K = 200/(3*0.5) = 133.333 GPa; lambda = 200*0.25/(1.25*0.5) "
                      "= 80 GPa", kind="hand"),
        Golden({"shear_modulus": "96 GPa", "bulk_modulus": "160 GPa"},
               {"youngs_modulus": "240 GPa", "poisson_ratio": 0.25}, rel_tol=1e-9,
               source="hand: E = 9*160*96/(3*160 + 96) = 138240/576 = 240 GPa; nu = (480 - 192)/(2*576) = 0.25",
               kind="hand"),
        Golden({"youngs_modulus": "200 GPa", "shear_modulus": "50 GPa"}, raises="RangeError",
               source="E/(2G) - 1 = 1.0 is not a valid Poisson's ratio -> refused", kind="hand"),
    ],
)
def elastic_constants_isotropic(youngs_modulus, shear_modulus, poisson_ratio, bulk_modulus):
    e, g, nu, k = youngs_modulus, shear_modulus, poisson_ratio, bulk_modulus
    if e is not None and nu is not None:
        pass
    elif e is not None and g is not None:
        nu = e / (2.0 * g) - 1.0
    elif e is not None and k is not None:
        nu = (3.0 * k - e) / (6.0 * k)
    elif g is not None and nu is not None:
        e = 2.0 * g * (1.0 + nu)
    elif k is not None and nu is not None:
        e = 3.0 * k * (1.0 - 2.0 * nu)
    else:  # g and k
        e = 9.0 * k * g / (3.0 * k + g)
        nu = (3.0 * k - 2.0 * g) / (2.0 * (3.0 * k + g))
    if not -1.0 < nu < 0.5:
        raise RangeError(f"the given pair implies Poisson's ratio nu = {nu:.4g}, outside -1 < nu < 0.5 "
                         "(not a stable isotropic material)",
                         fix="check the values and units; for metals G is about 0.38 E and nu about 0.3")
    return {"youngs_modulus": e, "shear_modulus": e / (2.0 * (1.0 + nu)), "poisson_ratio": nu,
            "bulk_modulus": e / (3.0 * (1.0 - 2.0 * nu)), "lame_lambda": e * nu / ((1.0 + nu) * (1.0 - 2.0 * nu))}


# ------------------------------------------------------------------------------------------------ Hooke 3-D
_S = "Pa"


def _comp(name: str, what: str) -> Input:
    return Input(name, _S, what, default=0.0, default_note="0 = this stress component is absent (e.g. plane stress)")


@calculator(
    id="hookes_law_triaxial",
    title="Generalized Hooke's law: strains from a 3-D (or plane) stress state",
    description="Normal strains, engineering shear strains and volumetric strain of an isotropic linear-elastic "
                "material for given normal and shear stresses (omitted components are zero).",
    inputs=[_comp("sigma_x", "normal stress in x (tension +)"), _comp("sigma_y", "normal stress in y"),
            _comp("sigma_z", "normal stress in z"), _comp("tau_xy", "shear stress xy"),
            _comp("tau_yz", "shear stress yz"), _comp("tau_zx", "shear stress zx"), inp_e(), inp_nu()],
    outputs=[Output("eps_x", "1", "normal strain x"), Output("eps_y", "1", "normal strain y"),
             Output("eps_z", "1", "normal strain z"), Output("gamma_xy", "1", "engineering shear strain xy"),
             Output("gamma_yz", "1", "engineering shear strain yz"), Output("gamma_zx", "1", "engineering shear strain zx"),
             Output("volumetric_strain", "1", "dilatation e = eps_x + eps_y + eps_z = (1 - 2 nu) I1 / E")],
    formula=["eps_x = [sigma_x - nu (sigma_y + sigma_z)] / E (and cyclic)", "gamma = tau / G, G = E / (2 (1 + nu))",
             "e = (1 - 2 nu)(sigma_x + sigma_y + sigma_z) / E"],
    assumptions=["isotropic, homogeneous, linear-elastic", "small strains", "no thermal strain"],
    citations=[C_SHIG_STRAIN, C_GERE_HOOKE],
    confidence="high",
    tags=["hooke's law", "generalized hooke", "strain", "triaxial stress", "plane stress", "poisson effect",
          "volumetric strain", "dilatation", "shear strain", "stress to strain"],
    golden=[
        Golden({"sigma_x": "100 MPa", "youngs_modulus": "200 GPa", "poisson_ratio": 0.3},
               {"eps_x": 5e-4, "eps_y": -1.5e-4, "eps_z": -1.5e-4, "volumetric_strain": 2e-4, "gamma_xy": 0.0},
               rel_tol=1e-9, abs_tol=1e-15,
               source="hand: uniaxial 100 MPa: eps_x = 100/200000 = 5e-4; eps_y = eps_z = -0.3*5e-4 = -1.5e-4; "
                      "e = 0.4*100/200000 = 2e-4", kind="hand"),
        Golden({"sigma_x": "60 MPa", "sigma_y": "-40 MPa", "tau_xy": "30 MPa", "youngs_modulus": "70 GPa",
                "poisson_ratio": 0.33},
               {"eps_x": 1.0457142857e-3, "eps_y": -8.542857143e-4, "eps_z": -9.428571429e-5, "gamma_xy": 1.14e-3,
                "volumetric_strain": 9.714285714e-5}, rel_tol=1e-8,
               source="hand: eps_x = (60 + 0.33*40)/70000 = 1.0457143e-3; eps_y = (-40 - 0.33*60)/70000 = "
                      "-8.542857e-4; eps_z = -0.33*20/70000 = -9.428571e-5; gamma = 2*1.33*30/70000 = 1.14e-3; "
                      "e = 0.34*20/70000 = 9.714286e-5", kind="hand"),
    ],
)
def hookes_law_triaxial(sigma_x, sigma_y, sigma_z, tau_xy, tau_yz, tau_zx, youngs_modulus, poisson_ratio):
    e, nu = youngs_modulus, poisson_ratio
    g = e / (2.0 * (1.0 + nu))
    ex = (sigma_x - nu * (sigma_y + sigma_z)) / e
    ey = (sigma_y - nu * (sigma_z + sigma_x)) / e
    ez = (sigma_z - nu * (sigma_x + sigma_y)) / e
    return {"eps_x": ex, "eps_y": ey, "eps_z": ez, "gamma_xy": tau_xy / g, "gamma_yz": tau_yz / g,
            "gamma_zx": tau_zx / g, "volumetric_strain": ex + ey + ez}


# ------------------------------------------------------------------------------------------------ thermal stress + gap
@calculator(
    id="thermal_stress_bar_with_gap",
    title="Thermal stress in a bar with an initial gap to rigid supports (closes on heating)",
    description="A bar heated (or cooled) between rigid supports with an initial clearance: whether the gap "
                "closes, the temperature rise at which it closes, the axial stress and force once it has closed, "
                "and the remaining free expansion. (Fully restrained bar or plate without a gap: "
                "materials.thermal_stress.)",
    inputs=[inp_e(),
            Input("alpha", "1/K", "coefficient of linear thermal expansion, e.g. '12e-6 1/K', '23e-6 1/K'", gt=0,
                  max=1e-3, range_note="alpha of solids is below ~1e-3 1/K"),
            Input("delta_t", "delta_K", "temperature rise of the bar, e.g. '50 K' or '90 delta_degF'", gt=0),
            inp_len("length", "bar length L at the reference temperature"),
            Input("gap", "m", "initial clearance between the bar end(s) and the support(s), total", min=0),
            Input("area", "m^2", "cross-sectional area A (for the force)", gt=0, aliases=("a",))],
    outputs=[Output("contact", "bool", "true if the expansion closes the gap"),
             Output("delta_t_to_close", "delta_K", "temperature rise that just closes the gap g / (alpha L)"),
             Output("stress", "Pa", "axial stress after closure, -E (alpha dT L - g) / L (compression -; 0 if open)"),
             Output("force", "N", "compressive force on the supports |stress| A"),
             Output("free_expansion", "m", "unrestrained thermal elongation alpha dT L")],
    formula=["delta_free = alpha dT L", "dT_close = g / (alpha L)",
             "if delta_free > g: sigma = -E (delta_free - g) / L, else sigma = 0", "F = |sigma| A"],
    assumptions=["uniform temperature rise", "perfectly rigid supports", "linear elastic, temperature-independent "
                 "E and alpha", "compressed bar does not buckle (check euler_buckling with the force)"],
    citations=[C_GERE_THERMAL],
    confidence="high",
    tags=["thermal stress", "gap", "clearance", "expansion joint", "rail gap", "heated bar", "thermal expansion",
          "restrained", "pipe between walls"],
    golden=[
        Golden({"youngs_modulus": "200 GPa", "alpha": "12e-6 1/K", "delta_t": "50 K", "length": "1 m",
                "gap": "0.3 mm", "area": "100 mm^2"},
               {"contact": True, "delta_t_to_close": 25.0, "stress": "-60 MPa", "force": "6 kN",
                "free_expansion": "0.6 mm"}, rel_tol=1e-9,
               source="hand: free expansion 12e-6*50*1000 mm = 0.6 mm > 0.3 mm gap; closes at dT = 0.3e-3/(12e-6*1) "
                      "= 25 K; sigma = -200e9*(0.6e-3 - 0.3e-3)/1 = -60 MPa; F = 60e6*100e-6 = 6 kN", kind="hand"),
        Golden({"youngs_modulus": "200 GPa", "alpha": "12e-6 1/K", "delta_t": "20 K", "length": "1 m",
                "gap": "0.3 mm", "area": "100 mm^2"},
               {"contact": False, "stress": 0.0, "force": 0.0, "free_expansion": "0.24 mm"}, rel_tol=1e-9,
               abs_tol=1e-12,
               source="hand: free expansion 12e-6*20*1000 = 0.24 mm < 0.3 mm gap -> no contact, no stress",
               kind="hand"),
        Golden({"youngs_modulus": "30000 ksi", "alpha": "6.5e-6 1/degF", "delta_t": "100 delta_degF",
                "length": "100 in", "gap": "0 in", "area": "1 in^2"},
               {"stress": "-19500 psi", "force": "19500 lbf"}, rel_tol=1e-9,
               source="hand: no gap = fully restrained: sigma = -30e6*6.5e-6*100 = -19500 psi; F = 19500 lbf",
               kind="hand"),
    ],
)
def thermal_stress_bar_with_gap(youngs_modulus, alpha, delta_t, length, gap, area):
    free = alpha * delta_t * length
    excess = free - gap
    s = -youngs_modulus * excess / length if excess > 0 else 0.0
    return {"contact": bool(excess > 0), "delta_t_to_close": gap / (alpha * length), "stress": s,
            "force": abs(s) * area, "free_expansion": free}


# ------------------------------------------------------------------------------------------------ pin / bolt
@calculator(
    id="pin_shear_bearing",
    title="Pin / bolt / rivet in single or double shear: shear and bearing stress",
    description="Average shear stress in a pin, bolt shank or rivet loaded in single or double shear, and the "
                "average bearing stress between the pin and the plate (projected area d x t).",
    inputs=[Input("force", "N", "total force transmitted by the pin", gt=0, aliases=("load", "p")),
            Input("diameter", "m", "pin (shank) diameter d", gt=0, aliases=("d",)),
            Input("shear_planes", "text", "number of shear planes", choices={
                "single": "one shear plane (lap joint)", "double": "two shear planes (clevis / double strap)"},
                  default="single", default_note="lap-joint case"),
            Input("plate_thickness", "m", "thickness t of the plate bearing on the pin (for double shear the "
                                          "middle plate, or the sum of the outer plates if smaller)", gt=0,
                  aliases=("t", "thickness"))],
    outputs=[Output("shear_area", "m^2", "total sheared area n pi d^2 / 4"),
             Output("shear_stress", "Pa", "average shear stress tau = F / (n pi d^2 / 4)"),
             Output("bearing_stress", "Pa", "average bearing stress sigma_b = F / (d t)")],
    formula=["A_s = n pi d^2 / 4 (n = 1 single, 2 double)", "tau = F / A_s", "sigma_b = F / (d t)"],
    assumptions=["average (uniform) stresses; actual peak shear is higher", "force shared equally by the shear "
                 "planes", "threads not in the shear plane (else use the root area)"],
    citations=[C_GERE_SHEAR],
    confidence="high",
    tags=["shear stress", "double shear", "single shear", "pin", "bolt shear", "rivet", "clevis", "bearing stress",
          "lug", "direct shear", "joint"],
    golden=[
        Golden({"force": "10 kN", "diameter": "10 mm", "plate_thickness": "5 mm"},
               {"shear_area": "78.539816 mm^2", "shear_stress": "127.323954 MPa", "bearing_stress": "200 MPa"},
               rel_tol=1e-8,
               source="hand: A = pi*10^2/4 = 78.539816 mm^2; tau = 10000/78.539816 = 127.323954 MPa; "
                      "sigma_b = 10000/(10*5) = 200 MPa", kind="hand"),
        Golden({"force": "10 kN", "diameter": "10 mm", "shear_planes": "double", "plate_thickness": "10 mm"},
               {"shear_stress": "63.661977 MPa", "bearing_stress": "100 MPa"}, rel_tol=1e-8,
               source="hand: tau = 10000/(2*78.539816) = 63.661977 MPa; sigma_b = 10000/(10*10) = 100 MPa",
               kind="hand"),
    ],
)
def pin_shear_bearing(force, diameter, shear_planes, plate_thickness):
    n = 2.0 if shear_planes == "double" else 1.0
    a = n * math.pi * diameter * diameter / 4.0
    return {"shear_area": a, "shear_stress": force / a, "bearing_stress": force / (diameter * plate_thickness)}


# ------------------------------------------------------------------------------------------------ rosette
@calculator(
    id="strain_rosette",
    title="Strain-gauge rosette (0/45/90 or 0/60/120): principal strains and stresses",
    description="Reduces three strain-gauge readings of a rectangular (0-45-90 deg) or delta (0-60-120 deg) "
                "rosette to eps_x, eps_y, gamma_xy, principal strains and their direction, and the principal "
                "stresses (plane stress at a free surface). Strains may be given as plain numbers or as 'ppm' "
                "(1 ppm = 1 microstrain).",
    inputs=[Input("rosette", "text", "rosette geometry", choices={
                "rectangular": "gauges at 0, 45, 90 deg from the x axis (gauge a along x)",
                "delta": "gauges at 0, 60, 120 deg from the x axis (gauge a along x)"}),
            Input("eps_a", "1", "strain of gauge a (0 deg); '450 ppm' = 450 microstrain", min=-0.1, max=0.1,
                  range_note="strain gauges read below 10%"),
            Input("eps_b", "1", "strain of gauge b (45 deg or 60 deg)", min=-0.1, max=0.1),
            Input("eps_c", "1", "strain of gauge c (90 deg or 120 deg)", min=-0.1, max=0.1),
            inp_e(), inp_nu()],
    outputs=[Output("eps_x", "1", "normal strain along gauge a"), Output("eps_y", "1", "normal strain at 90 deg"),
             Output("gamma_xy", "1", "engineering shear strain"),
             Output("eps_1", "1", "maximum principal strain"), Output("eps_2", "1", "minimum principal strain"),
             Output("gamma_max", "1", "maximum in-plane shear strain eps_1 - eps_2"),
             Output("theta_p", "deg", "angle from gauge a (x) to the eps_1 direction, counterclockwise +"),
             Output("sigma_1", "Pa", "maximum principal stress (plane stress)"),
             Output("sigma_2", "Pa", "minimum principal stress (plane stress)")],
    formula=["rectangular: eps_x = eps_a, eps_y = eps_c, gamma_xy = 2 eps_b - eps_a - eps_c",
             "delta: eps_x = eps_a, eps_y = (2 eps_b + 2 eps_c - eps_a) / 3, gamma_xy = 2 (eps_b - eps_c) / sqrt(3)",
             "eps_1,2 = (eps_x + eps_y)/2 +/- sqrt(((eps_x - eps_y)/2)^2 + (gamma_xy/2)^2)",
             "theta_p = atan2(gamma_xy, eps_x - eps_y) / 2",
             "sigma_1 = E (eps_1 + nu eps_2) / (1 - nu^2), sigma_2 = E (eps_2 + nu eps_1) / (1 - nu^2)"],
    assumptions=["gauges at a free surface (plane stress, sigma_z = 0)", "isotropic linear-elastic material",
                 "transverse sensitivity and temperature effects already corrected"],
    citations=[C_GERE_STRAIN, C_GERE_HOOKE],
    confidence="high",
    tags=["strain gauge", "strain gage", "rosette", "principal strain", "experimental stress analysis",
          "microstrain", "delta rosette", "rectangular rosette", "measured strain to stress"],
    golden=[
        Golden({"rosette": "rectangular", "eps_a": "500 ppm", "eps_b": "300 ppm", "eps_c": "-100 ppm",
                "youngs_modulus": "200 GPa", "poisson_ratio": 0.3},
               {"eps_x": 5e-4, "eps_y": -1e-4, "gamma_xy": 2e-4, "eps_1": 5.16227766e-4, "eps_2": -1.16227766e-4,
                "gamma_max": 6.32455532e-4, "theta_p": 9.21747441, "sigma_1": "105.793283 MPa",
                "sigma_2": "8.4924316 MPa"}, rel_tol=1e-8,
               source="hand: gamma = 600 - 500 + 100 = 200 ue; centre 200, R = sqrt(300^2 + 100^2) = 316.227766 ue; "
                      "eps1,2 = 516.227766 / -116.227766 ue; theta = atan(200/600)/2 = 9.2174744 deg; sigma1 = "
                      "200e9/0.91*(516.2278 - 34.8683)e-6 = 105.79328 MPa; sigma2 = 219.78e9*(38.6406e-6) = "
                      "8.49243 MPa", kind="hand"),
        Golden({"rosette": "delta", "eps_a": 1e-3, "eps_b": 0, "eps_c": 0, "youngs_modulus": "200 GPa",
                "poisson_ratio": 0.3},
               {"eps_x": 1e-3, "eps_y": -3.333333333e-4, "gamma_xy": 0.0, "eps_1": 1e-3, "eps_2": -3.333333333e-4,
                "sigma_1": "197.802198 MPa", "sigma_2": "-7.3260073 MPa"}, rel_tol=1e-8, abs_tol=1e-15,
               source="hand: eps_y = (0 + 0 - 1000)/3 = -333.333 ue; gamma = 0; sigma1 = 200e9/0.91*(1e-3 - 1e-4) = "
                      "197.8022 MPa; sigma2 = 219.78e9*(-3.3333e-4 + 3e-4) = -7.32601 MPa", kind="hand"),
        Golden({"rosette": "delta", "eps_a": "400 ppm", "eps_b": "400 ppm", "eps_c": "400 ppm",
                "youngs_modulus": "200 GPa", "poisson_ratio": 0.3},
               {"sigma_1": "114.285714 MPa", "sigma_2": "114.285714 MPa"}, rel_tol=1e-8,
               source="hand: equal biaxial strain 400 ue: sigma = E eps/(1 - nu) = 200e9*4e-4/0.7 = 114.285714 MPa",
               kind="hand"),
    ],
)
def strain_rosette(rosette, eps_a, eps_b, eps_c, youngs_modulus, poisson_ratio):
    if rosette == "rectangular":
        ex, ey, g = eps_a, eps_c, 2.0 * eps_b - eps_a - eps_c
    else:
        ex, ey, g = eps_a, (2.0 * eps_b + 2.0 * eps_c - eps_a) / 3.0, 2.0 * (eps_b - eps_c) / math.sqrt(3.0)
    c = (ex + ey) / 2.0
    r = math.hypot((ex - ey) / 2.0, g / 2.0)
    e1, e2 = c + r, c - r
    k = youngs_modulus / (1.0 - poisson_ratio ** 2)
    theta = 0.0 if r == 0.0 else math.degrees(0.5 * math.atan2(g, ex - ey))
    return {"eps_x": ex, "eps_y": ey, "gamma_xy": g, "eps_1": e1, "eps_2": e2, "gamma_max": 2.0 * r,
            "theta_p": theta, "sigma_1": k * (e1 + poisson_ratio * e2), "sigma_2": k * (e2 + poisson_ratio * e1)}


# ------------------------------------------------------------------------------------------------ true stress
@calculator(
    id="true_stress_strain",
    title="Engineering to true stress and strain (tensile test, before necking)",
    description="Converts engineering (nominal) stress and strain from a tensile test into true stress and true "
                "(logarithmic) strain, assuming constant volume and uniform deformation (valid up to the onset of "
                "necking at the ultimate strength).",
    inputs=[Input("engineering_stress", "Pa", "engineering stress F / A0", aliases=("stress", "sigma")),
            Input("engineering_strain", "1", "engineering strain dL / L0 (e.g. 0.1 or '10 %')", gt=-0.9, max=5,
                  aliases=("strain", "epsilon"), range_note="below -0.9 or above 5 the uniform-deformation model "
                                                            "is meaningless")],
    outputs=[Output("true_stress", "Pa", "true stress sigma (1 + epsilon)"),
             Output("true_strain", "1", "true strain ln(1 + epsilon)"),
             Output("area_ratio", "1", "A / A0 = 1 / (1 + epsilon) (constant volume)")],
    formula=["sigma_true = sigma_eng (1 + eps_eng)", "eps_true = ln(1 + eps_eng)", "A / A0 = 1 / (1 + eps_eng)"],
    assumptions=["plastic deformation at constant volume", "uniform deformation (before necking); after necking use "
                 "the measured neck area"],
    citations=[cite(SHIGLEY10, "Sec. 2-1 (material strength and stiffness: true stress sigma = F / A, true strain "
                               "epsilon = ln(l / l0))")],
    confidence="high",
    tags=["true stress", "true strain", "logarithmic strain", "engineering stress", "tensile test", "necking",
          "stress strain curve", "plasticity"],
    golden=[
        Golden({"engineering_stress": "400 MPa", "engineering_strain": "10 %"},
               {"true_stress": "440 MPa", "true_strain": 0.0953101798, "area_ratio": 0.9090909091}, rel_tol=1e-9,
               source="hand: 400*(1 + 0.1) = 440 MPa; ln(1.1) = 0.0953102; A/A0 = 1/1.1 = 0.909091", kind="hand"),
        Golden({"engineering_stress": "50 ksi", "engineering_strain": 0.002},
               {"true_stress": "50.1 ksi", "true_strain": 0.00199800266}, rel_tol=1e-8,
               source="hand: elastic range: 50*1.002 = 50.1 ksi; ln(1.002) = 0.00199800266", kind="hand"),
    ],
)
def true_stress_strain(engineering_stress, engineering_strain):
    return {"true_stress": engineering_stress * (1.0 + engineering_strain),
            "true_strain": math.log1p(engineering_strain), "area_ratio": 1.0 / (1.0 + engineering_strain)}


# ------------------------------------------------------------------------------------------------ material table
@calculator(
    id="material_elastic_properties",
    title="Elastic properties of a common material (E, G, nu, density) from Shigley Table A-5",
    description="Looks up Young's modulus, shear modulus, Poisson's ratio, specific weight and density of a common "
                "engineering material family (table mechanics_solids.elastic_constants).",
    inputs=[Input("material", description="material family (a row of table mechanics_solids.elastic_constants)",
                  table="mechanics_solids.elastic_constants")],
    outputs=[Output("youngs_modulus", "GPa", "Young's modulus E"), Output("shear_modulus", "GPa", "shear modulus G"),
             Output("poisson_ratio", "1", "Poisson's ratio"),
             Output("specific_weight", "kN/m^3", "unit weight w"),
             Output("density", "kg/m^3", "density rho = w / g0")],
    formula=["E, G, nu, w = table(mechanics_solids.elastic_constants, material)", "rho = w / g0"],
    assumptions=["room temperature", "representative values of a material family (not a specification minimum)"],
    citations=[C_SHIG_MATERIALS],
    confidence="medium",
    accuracy="family-typical values; individual alloys differ by a few % (E) to ~10% (G)",
    tags=["material properties", "young's modulus", "elastic modulus", "shear modulus", "poisson", "density",
          "steel", "aluminum", "aluminium", "brass", "copper", "cast iron", "stainless", "titanium", "magnesium"],
    golden=[
        Golden({"material": "carbon_steel"},
               {"youngs_modulus": "207 GPa", "shear_modulus": "79.3 GPa", "poisson_ratio": 0.292,
                "density": 7800.829029}, rel_tol=1e-8,
               source="Shigley 10e Table A-5, carbon steel: E = 207 GPa, G = 79.3 GPa, nu = 0.292, w = 76.5 kN/m^3; "
                      "rho = 76500/9.80665 = 7800.829 kg/m^3", kind="published"),
        Golden({"material": "Aluminum Alloys"},
               {"youngs_modulus": "71.7 GPa", "shear_modulus": "26.9 GPa", "poisson_ratio": 0.333,
                "density": 2712.445127}, rel_tol=1e-8,
               source="Shigley 10e Table A-5, aluminum (all alloys): E = 71.7 GPa, G = 26.9 GPa, nu = 0.333, "
                      "w = 26.6 kN/m^3; rho = 26600/9.80665 = 2712.445 kg/m^3", kind="published"),
        Golden({"material": "titanium_alloys"}, raises="InputError",
               source="the titanium row is UNVERIFIED and excluded by default", kind="hand"),
    ],
)
def material_elastic_properties(material):
    t = get_table("mechanics_solids.elastic_constants")
    r = t.lookup({"material": material}, None, ["e", "g", "nu", "w"])["values"]
    w = r["w"]["value"]
    return {"youngs_modulus": r["e"]["value"], "shear_modulus": r["g"]["value"], "poisson_ratio": r["nu"]["value"],
            "specific_weight": w, "density": convert(w, "kN/m^3", "N/m^3") / constants.G0}
