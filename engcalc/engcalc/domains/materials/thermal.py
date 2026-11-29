"""Material thermal calculations: expansion, restrained thermal stress, CTE mismatch, bimetal strip curvature,
thermal diffusivity. Each accepts a tabulated material key OR explicit property values."""
from __future__ import annotations

from engcalc.core import (Constraint, Golden, Input, InputError, Output, RangeError, calculator, cite, convert,
                          get_table)

from ._helpers import (CALLISTER9, GERE8, INCROPERA7, MATERIAL_CHOICES, SERWAY9, _norm, material_props,
                       table_of)

EXPANSION = cite(SERWAY9, "Sec. 19.4 (thermal expansion of solids and liquids), Eq. 19.4: dL = alpha * Li * dT")
CALL_THERMAL = cite(CALLISTER9, "Sec. 19.3 (thermal expansion, Eq. 19.3) and Sec. 19.5 (thermal stresses, Eq. 19.8: "
                                "sigma = E * alpha_l * (T0 - Tf))")
GERE_THERMAL = cite(GERE8, "Sec. 2.5 (thermal effects: thermal strain alpha*dT; stress in a fully restrained bar "
                           "sigma = E*alpha*dT) and Sec. 7.5 (Hooke's law for plane stress)")
TIMOSHENKO = cite("S. Timoshenko, Analysis of Bi-Metal Thermostats, J. Optical Society of America 11(3), 233-255 "
                  "(1925)", "curvature 1/rho of a bimetal strip under uniform heating (general formula with "
                  "m = t1/t2, n = E1/E2)")
DIFFUSIVITY = cite(INCROPERA7, "Sec. 2.2 (thermal diffusivity alpha = k/(rho c_p)); Appendix A, Table A.1 "
                               "(alpha of metallic solids at 300 K)")

_MAT = dict(choices=MATERIAL_CHOICES, optional=True)


def _props_or_explicit(material, needed: dict) -> tuple[dict, list[str]]:
    """needed: {prop: explicit_value_or_None}. Explicit values win; missing ones come from the material."""
    missing = [p for p, v in needed.items() if v is None]
    vals, warns = ({}, [])
    if missing:
        if material is None:
            raise InputError(f"give a material or explicit values for: {', '.join(missing)}",
                             fix="pass material (e.g. al_6061_t6) or every listed property")
        vals, warns = material_props(material, missing)
    out = {p: (v if v is not None else vals[p]) for p, v in needed.items()}
    if material is not None and len(missing) < len(needed):
        warns.append("explicit values override the tabulated ones for: "
                     + ", ".join(p for p, v in needed.items() if v is not None))
    return out, warns


# ------------------------------------------------------------------------------------------------
@calculator(
    id="thermal_expansion",
    title="Thermal expansion of a part: length change for a temperature change",
    description="Free linear thermal expansion dL = alpha * L * dT of a part made of a tabulated material "
                "(aluminium, steel, stainless, titanium, copper, brass, glass, FR-4) or with an explicit CTE.",
    inputs=[
        Input("material", description="tabulated material key (or give cte)", **_MAT),
        Input("cte", "1/K", "linear coefficient of thermal expansion alpha (e.g. '23.6 ppm/K', '12e-6 1/K')",
              gt=0, max="1000 ppm/K", optional=True, aliases=("alpha",),
              range_note="engineering solids lie between ~0.5 and ~300 ppm/K"),
        Input("length", "m", "initial length L of the part", gt=0, aliases=("l",)),
        Input("delta_t", "delta_K", "temperature change dT (negative for cooling)", min=-1000, max=1500,
              aliases=("dt", "temperature_change")),
    ],
    outputs=[Output("delta_length", "m", "length change dL (positive = growth)"),
             Output("final_length", "m", "length after the temperature change"),
             Output("strain", "1", "thermal strain alpha*dT"),
             Output("cte_used", "1/K", "CTE used")],
    formula=[("dL = alpha * L * dT", EXPANSION), "L_final = L + dL", "strain = alpha * dT"],
    assumptions=["free (unrestrained) expansion", "constant mean CTE over the temperature range",
                 "isotropic material (3D-printed and fibre parts are anisotropic)",
                 "PCB laminates (fr4_isola_370hr) are anisotropic: the tabulated CTE is IN-PLANE; for board "
                 "thickness / via-barrel growth pass the z-axis cte explicitly (370HR: 45 ppm/K below Tg, 230 ppm/K "
                 "above Tg, see the warning and glass_and_pcb_laminate_properties)"],
    citations=[EXPANSION, CALL_THERMAL],
    confidence="high",
    tags=["thermal expansion", "cte", "expansion", "growth", "shrink", "temperature", "length change", "alpha",
          "clearance", "fit", "pcb thickness", "z-axis cte", "via"],
    constraints=[Constraint("material or cte", lambda v: v["material"] is not None or v["cte"] is not None,
                            fix="give a tabulated material or an explicit cte")],
    golden=[
        Golden({"cte": "11e-6 1/K", "length": "30.000 m", "delta_t": "40 K"}, {"delta_length": 0.013},
               rel_tol=0.02, source="Serway & Jewett 9e Ch. 19 worked example 'Expansion of a Railroad Track' "
                                    "(steel, 30.000 m, alpha 11e-6 /degC, 0 -> 40 degC): dL = 0.013 m",
               kind="published"),
        Golden({"material": "al_6061_t6", "length": "100 mm", "delta_t": "50 K"},
               {"delta_length": 1.18e-4, "strain": 1.18e-3, "final_length": 0.100118},
               source="hand: alpha = 23.6e-6 /K (6061-T6 table); dL = 23.6e-6*0.1*50 = 1.18e-4 m", kind="hand"),
        Golden({"cte": "11.7 ppm/K", "length": "1 m", "delta_t": "-30 K"}, {"delta_length": -3.51e-4},
               source="hand: dL = 11.7e-6*1*(-30) = -3.51e-4 m (cooling shrinks)", kind="hand"),
        Golden({"length": "1 m", "delta_t": "10 K"}, raises="InputError",
               source="neither material nor cte given -> refused", kind="hand"),
    ],
)
def thermal_expansion(material, cte, length, delta_t):
    p, warns = _props_or_explicit(material, {"cte": cte})
    a = p["cte"]
    dl = a * length * delta_t
    return {"delta_length": dl, "final_length": length + dl, "strain": a * delta_t, "cte_used": a,
            "_warnings": warns}


# ------------------------------------------------------------------------------------------------
_RESTRAINT = {"uniaxial": "bar/rod fully restrained along its axis: sigma = E*alpha*dT",
              "biaxial": "thin plate/film fully restrained in its plane (equal biaxial): "
                         "sigma = E*alpha*dT/(1 - nu)"}


@calculator(
    id="thermal_stress",
    title="Thermal stress in a restrained part (bar or plate); or allowable temperature change",
    description="Stress from preventing thermal expansion: fully restrained bar sigma = E*alpha*dT, or thin plate "
                "restrained in-plane sigma = E*alpha*dT/(1 - nu). Give dT to get the stress, or an allowable "
                "stress to get the maximum dT. Material from the tables or explicit E, alpha, nu.",
    inputs=[
        Input("material", description="tabulated material key (or give youngs_modulus and cte)", **_MAT),
        Input("youngs_modulus", "GPa", "Young's modulus E", gt=0, max="1200 GPa", optional=True,
              aliases=("e", "modulus")),
        Input("cte", "1/K", "linear CTE alpha", gt=0, max="1000 ppm/K", optional=True, aliases=("alpha",)),
        Input("poisson", "1", "Poisson's ratio (biaxial case only)", min=0, lt=0.5, optional=True,
              aliases=("nu",)),
        Input("restraint", description="restraint case", choices=_RESTRAINT, default="uniaxial",
              default_note="the fully restrained bar is the textbook case (Callister Eq. 19.8, Gere Sec. 2.5)"),
        Input("delta_t", "delta_K", "temperature change from the stress-free state (omit to solve for it)",
              min=-1000, max=1500, optional=True, aliases=("dt",)),
        Input("stress", "MPa", "allowable stress magnitude (omit to solve for it)", gt=0, optional=True,
              aliases=("allowable_stress", "sigma")),
    ],
    outputs=[Output("stress", "MPa", "thermal stress magnitude |sigma|"),
             Output("delta_t", "delta_K", "temperature change (magnitude when solved from the stress)"),
             Output("state", "text", "compressive (heated) or tensile (cooled)"),
             Output("restrained_strain", "1", "suppressed thermal strain alpha*dT")],
    formula=[("sigma = E * alpha * dT   (uniaxial, fully restrained)", GERE_THERMAL),
             ("sigma = E * alpha * dT / (1 - nu)   (equal-biaxial plate: from eps = (sigma - nu*sigma)/E + "
              "alpha*dT = 0)", GERE_THERMAL),
             "dT = sigma / (E * alpha)  [uniaxial],  dT = sigma * (1 - nu) / (E * alpha)  [biaxial]"],
    assumptions=["linear elastic, stress below yield", "perfectly rigid restraint (real restraints yield or "
                 "deflect, giving lower stress)", "uniform temperature change", "constant E and alpha"],
    citations=[GERE_THERMAL, CALL_THERMAL],
    confidence="high",
    tags=["thermal stress", "restrained", "constrained", "expansion stress", "temperature", "cte", "clamped",
          "allowable temperature", "buckling risk", "rail"],
    constraints=[Constraint.exactly(1, ["delta_t", "stress"],
                                    fix="give delta_t (to get the stress) OR stress (to get the allowable dT)"),
                 Constraint("material or (youngs_modulus and cte)",
                            lambda v: v["material"] is not None or (v["youngs_modulus"] is not None
                                                                    and v["cte"] is not None),
                            fix="give a tabulated material, or both youngs_modulus and cte")],
    golden=[
        Golden({"youngs_modulus": "100 GPa", "cte": "20.0e-6 1/K", "stress": "172 MPa"}, {"delta_t": 86.0},
               rel_tol=1e-3, source="Callister 9e Example Problem 19.1 (brass rod held rigid, E = 100 GPa, "
                                    "alpha = 20.0e-6 /degC, compressive stress limit 172 MPa): dT = 86 degC "
                                    "(Tf = 20 + 86 = 106 degC)", kind="published"),
        Golden({"youngs_modulus": "20e10 Pa", "cte": "11e-6 1/K", "delta_t": "40 K"}, {"stress": 88.0},
               rel_tol=1e-9, source="hand, inputs of Serway & Jewett 9e Ch. 19 example 'Expansion of a Railroad "
                                    "Track' part B (rail clamped at 0 degC, heated to 40 degC, Y = 20e10 Pa): "
                                    "sigma = E*alpha*dT = 20e10*11e-6*40 = 8.8e7 Pa = 88.0 MPa (exact product). "
                                    "An independent check reports that the book substitutes the rounded dL = "
                                    "0.013 m of part A (Y*dL/L = 20e10*0.013/30 = 8.67e7) and prints about 8.7e7 "
                                    "N/m^2; that rounded printed value is not used as the expected value",
               kind="hand"),
        Golden({"material": "al_6061_t6", "delta_t": "50 K"}, {"stress": 81.302, "state": "compressive"},
               source="hand: sigma = 68.9e3 MPa * 23.6e-6 * 50 = 81.302 MPa", kind="hand"),
        Golden({"youngs_modulus": "70 GPa", "cte": "9e-6 1/K", "poisson": 0.2, "restraint": "biaxial",
                "delta_t": "-50 K"}, {"stress": 39.375, "state": "tensile"},
               source="hand: sigma = 70e3*9e-6*50/(1 - 0.2) = 31.5/0.8 = 39.375 MPa (cooling -> tensile)",
               kind="hand"),
        Golden({"youngs_modulus": "70 GPa", "cte": "9e-6 1/K", "restraint": "biaxial", "delta_t": "50 K"},
               raises="InputError", source="biaxial case without Poisson's ratio or a material is refused",
               kind="hand"),
    ],
)
def thermal_stress(material, youngs_modulus, cte, poisson, restraint, delta_t, stress):
    need = {"youngs_modulus": youngs_modulus, "cte": cte}
    if restraint == "biaxial":
        need["poisson"] = poisson
    p, warns = _props_or_explicit(material, need)
    e_mpa = convert(p["youngs_modulus"], "GPa", "MPa")
    a = p["cte"]
    factor = 1.0 / (1.0 - p["poisson"]) if restraint == "biaxial" else 1.0
    if delta_t is not None:
        sigma = e_mpa * a * abs(delta_t) * factor
        dt = delta_t
    else:
        sigma = stress
        dt = stress / (e_mpa * a * factor)
    state = "compressive" if (delta_t is None or delta_t >= 0) else "tensile"
    if delta_t is None:
        state = "compressive if heated by dT, tensile if cooled by dT"
    if material is not None and table_of(material) == "metals":
        sy = get_table("materials.metals").value("yield_strength", {"material": _norm(material)})
        warns.append(f"stress is {100.0 * sigma / sy:.0f} % of the tabulated yield strength {sy:g} MPa"
                     + (" - ABOVE YIELD: the elastic result is not valid" if sigma > sy else ""))
    return {"stress": sigma, "delta_t": dt, "state": state, "restrained_strain": a * abs(dt), "_warnings": warns}


# ------------------------------------------------------------------------------------------------
@calculator(
    id="cte_mismatch",
    title="CTE mismatch between two joined materials: differential expansion and strain",
    description="Differential thermal expansion (alpha_a - alpha_b) * L * dT between two parts of the same length "
                "made of different materials, e.g. aluminium housing on a steel shaft, PCB on an aluminium "
                "plate, glass in a metal frame. Materials from the tables or explicit CTEs.",
    inputs=[
        Input("material_a", description="material A (or give cte_a)", **_MAT),
        Input("cte_a", "1/K", "CTE of material A", gt=0, max="1000 ppm/K", optional=True),
        Input("material_b", description="material B (or give cte_b)", **_MAT),
        Input("cte_b", "1/K", "CTE of material B", gt=0, max="1000 ppm/K", optional=True),
        Input("length", "m", "common length / span between the fixing points", gt=0),
        Input("delta_t", "delta_K", "temperature change from assembly temperature", min=-1000, max=1500,
              aliases=("dt",)),
    ],
    outputs=[Output("differential_expansion", "m", "(alpha_a - alpha_b) * L * dT; positive = A grows more"),
             Output("mismatch_strain", "1", "(alpha_a - alpha_b) * dT"),
             Output("expansion_a", "m", "free expansion of A"),
             Output("expansion_b", "m", "free expansion of B")],
    formula=[("dL_i = alpha_i * L * dT", EXPANSION), "delta = dL_a - dL_b = (alpha_a - alpha_b) * L * dT"],
    assumptions=["free expansion of each part (no slip limit, no stress)", "uniform temperature",
                 "constant mean CTEs"],
    citations=[EXPANSION],
    confidence="high",
    tags=["cte mismatch", "differential expansion", "thermal mismatch", "bimaterial", "dissimilar materials",
          "aluminum steel", "pcb", "glass", "clearance", "fit", "thermal expansion"],
    constraints=[Constraint("material_a or cte_a", lambda v: v["material_a"] is not None or v["cte_a"] is not None,
                            fix="give material_a or cte_a"),
                 Constraint("material_b or cte_b", lambda v: v["material_b"] is not None or v["cte_b"] is not None,
                            fix="give material_b or cte_b")],
    golden=[
        Golden({"material_a": "al_6061_t6", "material_b": "steel_1020_hr", "length": "300 mm", "delta_t": "60 K"},
               {"differential_expansion": 2.142e-4, "mismatch_strain": 7.14e-4},
               source="hand: (23.6e-6 - 11.7e-6)*0.3*60 = 11.9e-6*18 = 2.142e-4 m", kind="hand"),
        Golden({"cte_a": "13 ppm/K", "cte_b": "23.6 ppm/K", "length": "100 mm", "delta_t": "70 K"},
               {"differential_expansion": -7.42e-5, "expansion_a": 9.1e-5, "expansion_b": 1.652e-4},
               source="hand: (13 - 23.6)e-6*0.1*70 = -7.42e-5 m; A: 13e-6*0.1*70 = 9.1e-5 m; "
                      "B: 23.6e-6*0.1*70 = 1.652e-4 m", kind="hand"),
    ],
)
def cte_mismatch(material_a, cte_a, material_b, cte_b, length, delta_t):
    pa, wa = _props_or_explicit(material_a, {"cte": cte_a})
    pb, wb = _props_or_explicit(material_b, {"cte": cte_b})
    ea = pa["cte"] * length * delta_t
    eb = pb["cte"] * length * delta_t
    return {"differential_expansion": ea - eb, "mismatch_strain": (pa["cte"] - pb["cte"]) * delta_t,
            "expansion_a": ea, "expansion_b": eb, "_warnings": wa + wb}


# ------------------------------------------------------------------------------------------------
@calculator(
    id="bimetal_strip_curvature",
    title="Bimetal / bilayer strip bending from a temperature change (Timoshenko)",
    description="Curvature of two bonded layers with different CTEs under a uniform temperature change "
                "(thermostat bimetal, PCB on metal, coated strip): Timoshenko 1925. Gives curvature, radius, "
                "cantilever tip deflection and mid-span sag for a strip length L.",
    inputs=[
        Input("material_1", description="layer 1 material (or give cte_1 and youngs_modulus_1)", **_MAT),
        Input("cte_1", "1/K", "CTE of layer 1", gt=0, max="1000 ppm/K", optional=True),
        Input("youngs_modulus_1", "GPa", "Young's modulus of layer 1", gt=0, optional=True),
        Input("thickness_1", "m", "thickness of layer 1", gt=0),
        Input("material_2", description="layer 2 material (or give cte_2 and youngs_modulus_2)", **_MAT),
        Input("cte_2", "1/K", "CTE of layer 2", gt=0, max="1000 ppm/K", optional=True),
        Input("youngs_modulus_2", "GPa", "Young's modulus of layer 2", gt=0, optional=True),
        Input("thickness_2", "m", "thickness of layer 2", gt=0),
        Input("delta_t", "delta_K", "uniform temperature change from the flat (bonding) state", min=-1000,
              max=1500, aliases=("dt",)),
        Input("length", "m", "strip length L (for the deflections)", gt=0),
    ],
    outputs=[Output("curvature", "1/m", "curvature 1/rho; positive = layer 2 on the convex side (alpha2 > alpha1 "
                                         "when heated)"),
             Output("radius", "m", "radius of curvature |rho|"),
             Output("tip_deflection_cantilever", "m", "tip deflection of a strip clamped at one end: kappa*L^2/2"),
             Output("midspan_deflection", "m", "mid-span sag of a free / simply supported strip: kappa*L^2/8")],
    formula=[("1/rho = 6*(alpha2 - alpha1)*dT*(1 + m)^2 / (h*(3*(1 + m)^2 + (1 + m*n)*(m^2 + 1/(m*n))))",
              TIMOSHENKO),
             "m = t1/t2, n = E1/E2, h = t1 + t2",
             "tip deflection (cantilever) = kappa*L^2/2, mid-span sag = kappa*L^2/8 (small deflection)"],
    assumptions=["perfect bond, no slip", "linear elastic layers of equal width", "uniform temperature",
                 "strip long compared with thickness (end effects ignored)", "small deflections"],
    citations=[TIMOSHENKO],
    confidence="medium",
    accuracy="classical beam theory; formula transcribed from the paper's general result, locator approximate",
    tags=["bimetal", "bimetallic strip", "bilayer", "warp", "warpage", "curvature", "thermostat", "pcb warp",
          "thermal bending", "cte mismatch", "timoshenko"],
    constraints=[
        Constraint("layer 1: material_1 or (cte_1 and youngs_modulus_1)",
                   lambda v: v["material_1"] is not None or (v["cte_1"] is not None
                                                             and v["youngs_modulus_1"] is not None),
                   fix="give material_1, or both cte_1 and youngs_modulus_1"),
        Constraint("layer 2: material_2 or (cte_2 and youngs_modulus_2)",
                   lambda v: v["material_2"] is not None or (v["cte_2"] is not None
                                                             and v["youngs_modulus_2"] is not None),
                   fix="give material_2, or both cte_2 and youngs_modulus_2")],
    golden=[
        Golden({"cte_1": "10 ppm/K", "youngs_modulus_1": "200 GPa", "thickness_1": "0.5 mm",
                "cte_2": "20 ppm/K", "youngs_modulus_2": "200 GPa", "thickness_2": "0.5 mm",
                "delta_t": "100 K", "length": "50 mm"},
               {"curvature": 1.5, "radius": 0.666667, "tip_deflection_cantilever": 1.875e-3,
                "midspan_deflection": 4.6875e-4}, rel_tol=1e-5,
               source="hand: m = n = 1 reduces Timoshenko's formula to 1/rho = 3*dalpha*dT/(2h) = "
                      "3*10e-6*100/(2*1e-3) = 1.5 1/m; tip = 1.5*0.05^2/2 = 1.875e-3 m; sag = 1.5*0.05^2/8 = "
                      "4.6875e-4 m", kind="hand"),
        Golden({"material_1": "steel_1020_hr", "thickness_1": "0.5 mm", "material_2": "brass_c26000_h04",
                "thickness_2": "0.5 mm", "delta_t": "50 K", "length": "50 mm"},
               {"curvature": 0.599517}, rel_tol=1e-5,
               source="hand: m = 1, n = 207/110 = 1.881818; (1+mn)(m^2+1/(mn)) = 2.881818*1.531401 = 4.413216; "
                      "1/rho = 6*(19.9-11.7)e-6*50*4/(1e-3*(12 + 4.413216)) = 9.84e-3/16.413216e-3 = 0.599517 1/m",
               kind="hand"),
        Golden({"cte_1": "23.6 ppm/K", "youngs_modulus_1": "70 GPa", "thickness_1": "0.5 mm",
                "cte_2": "11.7 ppm/K", "youngs_modulus_2": "200 GPa", "thickness_2": "1 mm",
                "delta_t": "80 K", "length": "100 mm"}, {"curvature": -0.622763}, rel_tol=1e-5,
               source="hand: m = 0.5, n = 0.35, h = 1.5e-3; (1+mn)(m^2+1/(mn)) = 1.175*5.964286 = 7.008036; "
                      "1/rho = 6*(-11.9e-6)*80*2.25/(1.5e-3*(6.75 + 7.008036)) = -0.012852/0.020637 = "
                      "-0.622763 1/m", kind="hand"),
    ],
)
def bimetal_strip_curvature(material_1, cte_1, youngs_modulus_1, thickness_1, material_2, cte_2,
                            youngs_modulus_2, thickness_2, delta_t, length):
    p1, w1 = _props_or_explicit(material_1, {"cte": cte_1, "youngs_modulus": youngs_modulus_1})
    p2, w2 = _props_or_explicit(material_2, {"cte": cte_2, "youngs_modulus": youngs_modulus_2})
    if p1["cte"] == p2["cte"] or delta_t == 0:
        raise RangeError("no thermal bending: the CTEs are equal or dT = 0",
                         fix="use layers with different CTEs and a non-zero temperature change")
    m = thickness_1 / thickness_2
    n = p1["youngs_modulus"] / p2["youngs_modulus"]
    h = thickness_1 + thickness_2
    k = 6.0 * (p2["cte"] - p1["cte"]) * delta_t * (1 + m) ** 2 / (
        h * (3.0 * (1 + m) ** 2 + (1 + m * n) * (m * m + 1.0 / (m * n))))
    warns = w1 + w2
    tip = k * length ** 2 / 2.0
    if abs(tip) > 0.1 * length:
        warns.append("deflection exceeds 10 % of the length: the small-deflection formulas lose accuracy")
    return {"curvature": k, "radius": 1.0 / abs(k), "tip_deflection_cantilever": tip,
            "midspan_deflection": k * length ** 2 / 8.0, "_warnings": warns}


# ------------------------------------------------------------------------------------------------
@calculator(
    id="thermal_diffusivity",
    title="Thermal diffusivity alpha = k/(rho*cp) of a material",
    description="Thermal diffusivity (how fast temperature changes spread through a solid) from thermal "
                "conductivity, density and specific heat, for a tabulated material or explicit values.",
    inputs=[
        Input("material", description="tabulated material key (or give k, density, cp)", **_MAT),
        Input("thermal_conductivity", "W/(m*K)", "thermal conductivity k", gt=0, max=5000, optional=True,
              aliases=("k",)),
        Input("density", "kg/m^3", "density rho", gt=0, max=25000, optional=True, aliases=("rho",)),
        Input("specific_heat", "J/(kg*K)", "specific heat c_p", gt=0, max=20000, optional=True, aliases=("cp",)),
    ],
    outputs=[Output("diffusivity", "m^2/s", "thermal diffusivity alpha = k/(rho*cp)"),
             Output("heat_capacity_per_volume", "J/(m^3*K)", "volumetric heat capacity rho*cp")],
    formula=[("alpha = k / (rho * c_p)", DIFFUSIVITY)],
    assumptions=["properties near room temperature", "homogeneous isotropic solid"],
    citations=[DIFFUSIVITY],
    confidence="high",
    tags=["thermal diffusivity", "diffusivity", "heat spreading", "transient", "conductivity", "heat capacity",
          "heat soak"],
    golden=[
        Golden({"thermal_conductivity": "401 W/(m*K)", "density": "8933 kg/m^3", "specific_heat": "385 J/(kg*K)"},
               {"diffusivity": 117e-6}, rel_tol=5e-3,
               source="Incropera 7e Table A.1, pure copper at 300 K: k = 401, rho = 8933, cp = 385, "
                      "alpha*1e6 = 117 m^2/s", kind="published"),
        Golden({"thermal_conductivity": "237 W/(m*K)", "density": "2702 kg/m^3", "specific_heat": "903 J/(kg*K)"},
               {"diffusivity": 97.1e-6}, rel_tol=1e-3,
               source="Incropera 7e Table A.1, pure aluminum at 300 K: k = 237, rho = 2702, cp = 903, "
                      "alpha*1e6 = 97.1 m^2/s", kind="published"),
        Golden({"material": "al_6061_t6"}, {"diffusivity": 6.903108e-5, "heat_capacity_per_volume": 2419200.0},
               rel_tol=1e-6, source="hand: 167/(2700*896) = 167/2419200 = 6.903108e-5 m^2/s", kind="hand"),
        Golden({"material": "glass_borosilicate_borofloat33"},
               {"diffusivity": 6.483332e-7, "heat_capacity_per_volume": 1850900.0}, rel_tol=1e-6,
               source="hand (SCHOTT BOROFLOAT 33 data sheet: k 1.2 W/(m K) at 90 degC, rho 2.23 g/cm3, cp 0.83 "
                      "kJ/(kg K) 20-100 degC): rho*cp = 2230*830 = 1850900; alpha = 1.2/1850900 = 6.483332e-7 "
                      "m^2/s", kind="hand"),
    ],
    constraints=[Constraint("material or (k, density, cp)",
                            lambda v: v["material"] is not None or None not in (v["thermal_conductivity"],
                                                                                v["density"], v["specific_heat"]),
                            fix="give a tabulated material, or all of thermal_conductivity, density, specific_heat")],
)
def thermal_diffusivity(material, thermal_conductivity, density, specific_heat):
    p, warns = _props_or_explicit(material, {"thermal_conductivity": thermal_conductivity, "density": density,
                                             "specific_heat": specific_heat})
    rc = p["density"] * p["specific_heat"]
    return {"diffusivity": p["thermal_conductivity"] / rc, "heat_capacity_per_volume": rc, "_warnings": warns}
