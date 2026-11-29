"""Pressure vessels and axisymmetric parts: thin-walled cylinders and spheres, thick-walled (Lame) cylinders and
spheres, rotating disks (press / shrink fits: see machine_elements.press_fit_lame). Pressures are GAUGE
pressures; stresses tension positive."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator

from ._refs import (C_GERE_VESSEL, C_ROARK_THICK, C_SHIG_CYL, C_SHIG_DISK, C_TG_DISK, C_TG_THICK_SPHERE,
                    von_mises_principal)


def _p(name: str, what: str, default: bool = False) -> Input:
    if default:
        return Input(name, "Pa", what, min=0, default=0.0, default_note="0 = atmosphere outside (gauge pressure)")
    return Input(name, "Pa", what, min=0)


# ------------------------------------------------------------------------------------------------ thin wall
@calculator(
    id="thin_wall_pressure_vessel",
    title="Thin-walled pressure vessel (cylinder or sphere): hoop, longitudinal, von Mises",
    description="Membrane stresses in a thin-walled cylindrical (closed or open ends) or spherical vessel under "
                "internal gauge pressure: hoop and longitudinal stress, radial stress at the inner surface, von Mises "
                "and absolute maximum shear stress. Refuses walls too thick for thin-wall theory (r/t < 10).",
    inputs=[Input("shape", "text", "vessel shape", choices={"cylinder": "cylindrical shell", "sphere": "spherical shell"}),
            Input("pressure", "Pa", "internal gauge pressure p, e.g. '2 MPa', '150 psi'", gt=0, aliases=("p",)),
            Input("r_inner", "m", "inner radius r", gt=0, aliases=("radius",)),
            Input("thickness", "m", "wall thickness t", gt=0, aliases=("t",)),
            Input("ends", "text", "cylinder only: 'closed' (capped tank, pipe with end load) or 'open' (pipe "
                                  "with sliding joints, no axial stress)", choices=["closed", "open"],
                  default="closed", default_note="capped tank / closed pipe")],
    outputs=[Output("hoop_stress", "Pa", "hoop (circumferential) stress p r / t (cylinder) or p r / (2 t) (sphere), "
                                         "inner radius"),
             Output("hoop_stress_mean_radius", "Pa", "hoop stress on the mean radius p (r + t/2) / t (cylinder), "
                                                     "slightly higher, Shigley form"),
             Output("longitudinal_stress", "Pa", "longitudinal (axial) stress p r / (2 t), 0 for open ends"),
             Output("radial_stress_inner", "Pa", "radial stress at the inner surface = -p"),
             Output("von_mises_inner", "Pa", "von Mises stress at the inner surface (hoop, longitudinal, -p)"),
             Output("tau_max_absolute", "Pa", "absolute maximum shear stress at the inner surface"),
             Output("r_over_t", "1", "radius-to-thickness ratio")],
    formula=[("cylinder: sigma_h = p r / t, sigma_l = p r / (2 t) (closed)", C_GERE_VESSEL),
             ("sphere: sigma = p r / (2 t)", C_GERE_VESSEL),
             ("mean-radius hoop: p (d_i + t) / (2 t)", C_SHIG_CYL), "sigma_r = -p at the inner surface",
             "von Mises and tau_max from the principal stresses (sigma_h, sigma_l, -p)"],
    assumptions=["thin wall r / t >= 10 (refused below; warning below 20)", "membrane stresses uniform through "
                 "the wall", "away from heads, nozzles and supports (discontinuity stresses not included)",
                 "not a pressure-vessel code calculation (ASME VIII adds joint efficiency, corrosion allowance)"],
    citations=[C_GERE_VESSEL, C_SHIG_CYL],
    confidence="high",
    tags=["pressure vessel", "hoop stress", "thin wall", "cylinder", "sphere", "tank", "pipe", "boiler",
          "longitudinal stress", "air tank", "pr/t", "pneumatic"],
    golden=[
        Golden({"shape": "cylinder", "pressure": "2 MPa", "r_inner": "0.5 m", "thickness": "10 mm"},
               {"hoop_stress": "100 MPa", "longitudinal_stress": "50 MPa", "hoop_stress_mean_radius": "101 MPa",
                "von_mises_inner": "88.3402513 MPa", "tau_max_absolute": "51 MPa", "r_over_t": 50.0}, rel_tol=1e-8,
               source="hand: hoop = 2e6*0.5/0.01 = 100 MPa; long = 50 MPa; mean = 2*0.505/0.01 = 101 MPa; vM(100, 50, "
                      "-2) = sqrt((50^2 + 52^2 + 102^2)/2) = sqrt(7804) = 88.34025 MPa; tau = (100 + 2)/2 = 51 MPa",
               kind="hand"),
        Golden({"shape": "sphere", "pressure": "2 MPa", "r_inner": "0.5 m", "thickness": "10 mm"},
               {"hoop_stress": "50 MPa", "longitudinal_stress": "50 MPa", "von_mises_inner": "52 MPa",
                "tau_max_absolute": "26 MPa"}, rel_tol=1e-9,
               source="hand: sigma = 2e6*0.5/(2*0.01) = 50 MPa; vM(50, 50, -2) = 52 MPa; tau = 52/2 = 26 MPa",
               kind="hand"),
        Golden({"shape": "cylinder", "pressure": "100 psi", "r_inner": "10 in", "thickness": "0.25 in"},
               {"hoop_stress": "4000 psi", "longitudinal_stress": "2000 psi"}, rel_tol=1e-9,
               source="hand: 100*10/0.25 = 4000 psi; 2000 psi", kind="hand"),
        Golden({"shape": "cylinder", "pressure": "2 MPa", "r_inner": "50 mm", "thickness": "10 mm"},
               raises="RangeError", source="r/t = 5 < 10: thin-wall theory refused (use thick_wall_cylinder)",
               kind="hand"),
    ],
)
def thin_wall_pressure_vessel(shape, pressure, r_inner, thickness, ends):
    p, r, t = pressure, r_inner, thickness
    rt = r / t
    if rt < 10:
        raise RangeError(f"r/t = {rt:.3g} is below 10: the wall is too thick for thin-wall theory",
                         fix="use thick_wall_cylinder or thick_wall_sphere (Lame) for this geometry")
    if shape == "sphere":
        h = l_ = p * r / (2 * t)
        hm = p * (r + t / 2) / (2 * t)
    else:
        h = p * r / t
        hm = p * (r + t / 2) / t
        l_ = p * r / (2 * t) if ends == "closed" else 0.0
    s = sorted((h, l_, -p), reverse=True)
    out = {"hoop_stress": h, "hoop_stress_mean_radius": hm, "longitudinal_stress": l_, "radial_stress_inner": -p,
           "von_mises_inner": von_mises_principal(*s), "tau_max_absolute": (s[0] - s[2]) / 2.0, "r_over_t": rt}
    if rt < 20:
        out["_warnings"] = [f"r/t = {rt:.3g} < 20: thin-wall stresses are ~{100 / rt / 2:.2g}% approximate; "
                            "thick_wall_cylinder gives the exact Lame values"]
    return out


# ------------------------------------------------------------------------------------------------ Lame cylinder
@calculator(
    id="thick_wall_cylinder",
    title="Thick-walled cylinder (Lame): hoop, radial, axial stress under inner/outer pressure",
    description="Exact elastic stresses in a thick-walled cylinder (hydraulic cylinder, gun barrel, high-pressure "
                "tube) under internal and/or external pressure, at any radius, with closed or open ends; plus "
                "the hoop stress at both surfaces and the von Mises stress.",
    inputs=[Input("p_inner", "Pa", "internal gauge pressure p_i", min=0, default=0.0,
                  default_note="0 = no internal pressure (gauge)"),
            _p("p_outer", "external pressure p_o", default=True),
            Input("r_inner", "m", "inner radius r_i", gt=0), Input("r_outer", "m", "outer radius r_o", gt=0),
            Input("radius", "m", "radius at which stresses are reported (omit = inner surface, the critical point "
                                 "for internal pressure)", gt=0, optional=True),
            Input("ends", "text", "'closed' (capped: axial stress present) or 'open' (no axial stress)",
                  choices=["closed", "open"], default="closed", default_note="capped cylinder")],
    outputs=[Output("hoop_stress", "Pa", "tangential stress at the radius"),
             Output("radial_stress", "Pa", "radial stress at the radius"),
             Output("longitudinal_stress", "Pa", "axial stress (closed ends; 0 for open ends)"),
             Output("von_mises", "Pa", "von Mises stress at the radius"),
             Output("tau_max", "Pa", "absolute maximum shear stress at the radius"),
             Output("hoop_inner", "Pa", "hoop stress at the inner surface"),
             Output("hoop_outer", "Pa", "hoop stress at the outer surface")],
    formula=["A = (p_i r_i^2 - p_o r_o^2) / (r_o^2 - r_i^2), B = r_i^2 r_o^2 (p_i - p_o) / (r_o^2 - r_i^2)",
             "sigma_t = A + B / r^2, sigma_r = A - B / r^2", "closed ends: sigma_l = A"],
    assumptions=["linear elastic, homogeneous", "long cylinder away from the ends", "uniform pressures",
                 "no residual stresses (autofrettage, shrink fits) included"],
    citations=[C_SHIG_CYL, C_ROARK_THICK],
    confidence="high",
    tags=["thick wall", "lame", "pressure vessel", "hydraulic cylinder", "high pressure tube", "hoop stress",
          "radial stress", "external pressure", "barrel"],
    constraints=[Constraint("r_inner < r_outer", lambda v: v["r_inner"] < v["r_outer"],
                            fix="r_outer must be larger than r_inner"),
                 Constraint("r_inner <= radius <= r_outer",
                            lambda v: v["radius"] is None or v["r_inner"] * (1 - 1e-12) <= v["radius"] <= v["r_outer"] * (1 + 1e-12),
                            fix="the evaluation radius must lie in the wall")],
    golden=[
        Golden({"p_inner": "10 MPa", "r_inner": "100 mm", "r_outer": "200 mm"},
               {"hoop_stress": "16.6666667 MPa", "radial_stress": "-10 MPa", "longitudinal_stress": "3.3333333 MPa",
                "von_mises": "23.0940108 MPa", "hoop_inner": "16.6666667 MPa", "hoop_outer": "6.6666667 MPa"},
               rel_tol=1e-7,
               source="hand: A = 10*0.01/0.03 = 3.33333 MPa; B/ri^2 = 0.04*10/0.03 = 13.33333 MPa -> sigma_t(ri) = "
                      "16.66667, sigma_r = -10 MPa; B/ro^2 = 3.33333 -> sigma_t(ro) = 6.66667 MPa; vM(16.667, -10, "
                      "3.333) = sqrt(533.333) = 23.09401 MPa", kind="hand"),
        Golden({"p_outer": "10 MPa", "r_inner": "100 mm", "r_outer": "200 mm"},
               {"hoop_stress": "-26.6666667 MPa", "hoop_outer": "-16.6666667 MPa", "longitudinal_stress": "-13.3333333 MPa"},
               rel_tol=1e-7, abs_tol=1e-3,
               source="hand: external pressure: A = -10*0.04/0.03 = -13.3333 MPa; B = -1e7*4e-4/0.03; sigma_t(ri) = "
                      "-13.3333 - 13.3333 = -26.6667 MPa; sigma_t(ro) = -13.3333 - 3.3333 = -16.6667 MPa", kind="hand"),
        Golden({"p_inner": "10 MPa", "r_inner": "100 mm", "r_outer": "200 mm", "radius": "200 mm", "ends": "open"},
               {"hoop_stress": "6.6666667 MPa", "radial_stress": 0.0, "longitudinal_stress": 0.0}, rel_tol=1e-7,
               abs_tol=1e-3, source="hand: outer surface: sigma_t = 3.3333 + 3.3333 = 6.6667 MPa, sigma_r = 0, open "
                                    "ends -> no axial stress", kind="hand"),
    ],
)
def thick_wall_cylinder(p_inner, p_outer, r_inner, r_outer, radius, ends):
    ri, ro = r_inner, r_outer
    r = ri if radius is None else min(max(radius, ri), ro)
    den = (ro - ri) * (ro + ri)
    a = (p_inner * ri * ri - p_outer * ro * ro) / den
    b = ri * ri * ro * ro * (p_inner - p_outer) / den
    st, sr = a + b / r ** 2, a - b / r ** 2
    if r == ri:
        sr = -p_inner
    elif r == ro:
        sr = -p_outer
    sl = a if ends == "closed" else 0.0
    s = sorted((st, sr, sl), reverse=True)
    return {"hoop_stress": st, "radial_stress": sr, "longitudinal_stress": sl, "von_mises": von_mises_principal(*s),
            "tau_max": (s[0] - s[2]) / 2.0, "hoop_inner": a + b / ri ** 2, "hoop_outer": a + b / ro ** 2}


# ------------------------------------------------------------------------------------------------ Lame sphere
@calculator(
    id="thick_wall_sphere",
    title="Thick-walled sphere: tangential and radial stress under inner/outer pressure",
    description="Exact elastic stresses in a thick-walled hollow sphere (spherical pressure vessel, float, dome) "
                "under internal and/or external pressure, at any radius.",
    inputs=[Input("p_inner", "Pa", "internal gauge pressure p_i", min=0, default=0.0,
                  default_note="0 = no internal pressure (gauge)"),
            _p("p_outer", "external pressure p_o", default=True),
            Input("r_inner", "m", "inner radius r_i", gt=0), Input("r_outer", "m", "outer radius r_o", gt=0),
            Input("radius", "m", "radius at which stresses are reported (omit = inner surface)", gt=0, optional=True)],
    outputs=[Output("tangential_stress", "Pa", "tangential (hoop) stress at the radius (equal in all tangent "
                                               "directions)"),
             Output("radial_stress", "Pa", "radial stress at the radius"),
             Output("von_mises", "Pa", "von Mises stress |sigma_t - sigma_r| at the radius"),
             Output("tangential_inner", "Pa", "tangential stress at the inner surface"),
             Output("tangential_outer", "Pa", "tangential stress at the outer surface")],
    formula=["A = (p_i r_i^3 - p_o r_o^3) / (r_o^3 - r_i^3), B = (p_i - p_o) r_i^3 r_o^3 / (r_o^3 - r_i^3)",
             "sigma_r = A - B / r^3, sigma_t = A + B / (2 r^3)"],
    assumptions=["linear elastic, homogeneous, complete sphere", "uniform pressures"],
    citations=[C_TG_THICK_SPHERE, C_ROARK_THICK],
    confidence="high",
    tags=["thick sphere", "spherical vessel", "lame", "pressure vessel", "dome", "float", "hollow sphere"],
    constraints=[Constraint("r_inner < r_outer", lambda v: v["r_inner"] < v["r_outer"],
                            fix="r_outer must be larger than r_inner"),
                 Constraint("r_inner <= radius <= r_outer",
                            lambda v: v["radius"] is None or v["r_inner"] * (1 - 1e-12) <= v["radius"] <= v["r_outer"] * (1 + 1e-12),
                            fix="the evaluation radius must lie in the wall")],
    golden=[
        Golden({"p_inner": "10 MPa", "r_inner": "100 mm", "r_outer": "200 mm"},
               {"tangential_stress": "7.1428571 MPa", "radial_stress": "-10 MPa", "von_mises": "17.1428571 MPa",
                "tangential_outer": "2.1428571 MPa"}, rel_tol=1e-7,
               source="hand: ri^3 = 1e-3, ro^3 = 8e-3: A = 10*1e-3/7e-3 = 1.428571 MPa; B/(2ri^3) = 10*8e-3/(2*7e-3) = "
                      "5.714286 -> sigma_t(ri) = 7.142857 MPa, sigma_r = -10; at ro: B/(2ro^3) = 0.714286 -> 2.142857 "
                      "MPa, sigma_r = 0", kind="hand"),
        Golden({"p_inner": "1 MPa", "r_inner": "1 m", "r_outer": "1.01 m", "radius": "1.005 m"},
               {"tangential_stress": "50 MPa"}, rel_tol=0.01,
               source="hand: thin-wall limit p r/(2t) = 1*1/(2*0.01) = 50 MPa at mid-wall (Lame value 49.75 MPa, "
                      "within 1%)", kind="hand"),
    ],
)
def thick_wall_sphere(p_inner, p_outer, r_inner, r_outer, radius):
    ri, ro = r_inner, r_outer
    r = ri if radius is None else min(max(radius, ri), ro)
    den = ro ** 3 - ri ** 3
    a = (p_inner * ri ** 3 - p_outer * ro ** 3) / den
    b = (p_inner - p_outer) * ri ** 3 * ro ** 3 / den
    st, sr = a + b / (2 * r ** 3), a - b / r ** 3
    if r == ri:
        sr = -p_inner
    elif r == ro:
        sr = -p_outer
    return {"tangential_stress": st, "radial_stress": sr, "von_mises": abs(st - sr),
            "tangential_inner": a + b / (2 * ri ** 3), "tangential_outer": a + b / (2 * ro ** 3)}


# ------------------------------------------------------------------------------------------------ rotating disk
@calculator(
    id="rotating_disk_stress",
    title="Rotating disk or ring of constant thickness: hoop and radial stress from speed",
    description="Centrifugal hoop (tangential) and radial stresses in a solid or annular disk of uniform thickness "
                "spinning at constant speed (flywheel, saw blade, rotor, pulley web), at a chosen radius and at the "
                "critical points.",
    inputs=[Input("density", "kg/m^3", "material density rho, e.g. '7850 kg/m^3'", gt=0, aliases=("rho",)),
            Input("speed", "rad/s", "rotational speed, e.g. '3000 rpm' or '314 rad/s'", gt=0, aliases=("omega", "rpm")),
            Input("poisson_ratio", "1", "Poisson's ratio nu", gt=-1, lt=0.5, aliases=("nu",)),
            Input("r_outer", "m", "outer radius r_o", gt=0),
            Input("r_inner", "m", "inner (bore) radius r_i; omit for a solid disk", min=0, optional=True),
            Input("radius", "m", "radius at which stresses are reported (omit = location of the maximum hoop stress)",
                  min=0, optional=True)],
    outputs=[Output("hoop_stress", "Pa", "tangential stress at the reporting radius"),
             Output("radial_stress", "Pa", "radial stress at the reporting radius"),
             Output("hoop_stress_max", "Pa", "maximum tangential stress (centre of a solid disk / bore of an annulus)"),
             Output("radial_stress_max", "Pa", "maximum radial stress"),
             Output("r_radial_max", "m", "radius of the maximum radial stress (0 solid, sqrt(r_i r_o) annular)"),
             Output("tip_speed", "m/s", "rim speed omega r_o")],
    formula=["sigma_t = rho omega^2 (3 + nu)/8 [r_i^2 + r_o^2 + r_i^2 r_o^2 / r^2 - (1 + 3 nu) r^2 / (3 + nu)]",
             "sigma_r = rho omega^2 (3 + nu)/8 [r_i^2 + r_o^2 - r_i^2 r_o^2 / r^2 - r^2]",
             "solid (r_i = 0): sigma_t,max = sigma_r,max = (3 + nu) rho omega^2 r_o^2 / 8 at the centre",
             "annular: sigma_t,max = rho omega^2 (3 + nu)/4 [r_o^2 + (1 - nu) r_i^2 / (3 + nu)] at r_i, "
             "sigma_r,max = rho omega^2 (3 + nu)/8 (r_o - r_i)^2 at sqrt(r_i r_o)"],
    assumptions=["thin disk of constant thickness (plane stress)", "linear elastic, isotropic", "no hub/shaft "
                 "pressure or rim load (add with thick_wall_cylinder / machine_elements.press_fit_lame)", "uniform speed"],
    citations=[C_SHIG_DISK, C_TG_DISK],
    confidence="high",
    tags=["rotating disk", "flywheel", "centrifugal stress", "spinning", "rotor", "burst speed", "hoop stress",
          "saw blade", "fan", "rpm stress"],
    constraints=[Constraint("r_inner < r_outer", lambda v: v["r_inner"] is None or v["r_inner"] < v["r_outer"],
                            fix="the bore radius must be smaller than the outer radius"),
                 Constraint("radius inside the disk",
                            lambda v: v["radius"] is None or ((v["r_inner"] or 0.0) <= v["radius"] <= v["r_outer"]),
                            fix="the reporting radius must lie between r_inner (or 0) and r_outer")],
    golden=[
        Golden({"density": "7850 kg/m^3", "speed": "1000 rad/s", "poisson_ratio": 0.3, "r_outer": "0.2 m"},
               {"hoop_stress_max": "129.525 MPa", "radial_stress_max": "129.525 MPa", "hoop_stress": "129.525 MPa",
                "r_radial_max": 0.0, "tip_speed": 200.0}, rel_tol=1e-9, abs_tol=1e-12,
               source="hand: solid steel disk: (3.3/8)*7850*1000^2*0.2^2 = 3.3*7850*5000 = 129.525 MPa at the centre",
               kind="hand"),
        Golden({"density": "7850 kg/m^3", "speed": "1000 rad/s", "poisson_ratio": 0.3, "r_outer": "0.2 m",
                "r_inner": "0.05 m"},
               {"hoop_stress_max": "262.484375 MPa", "radial_stress_max": "72.8578125 MPa", "r_radial_max": 0.1,
                "radial_stress": 0.0}, rel_tol=1e-9, abs_tol=1e-3,
               source="hand: annulus: sigma_t(ri) = 7.85e9*(3.3/4)*(0.04 + 0.7*0.0025/3.3) = 262.484 MPa; sigma_r,max "
                      "= 7.85e9*(3.3/8)*(0.15)^2 = 72.8578 MPa at sqrt(0.05*0.2) = 0.1 m; sigma_r(ri) = 0", kind="hand"),
        Golden({"density": "7850 kg/m^3", "speed": "1000 rad/s", "poisson_ratio": 0.3, "r_outer": "0.2 m",
                "radius": "0.1 m"},
               {"hoop_stress": "110.88125 MPa", "radial_stress": "97.14375 MPa"}, rel_tol=1e-9,
               source="hand: solid disk at r = 0.1: c = 7850*1e6*3.3/8 = 3.238125e9; sigma_t = c*(0.04 - 1.9/3.3*0.01) "
                      "= 110.881 MPa; sigma_r = c*(0.04 - 0.01) = 97.144 MPa", kind="hand"),
    ],
)
def rotating_disk_stress(density, speed, poisson_ratio, r_outer, r_inner, radius):
    nu, ro, ri = poisson_ratio, r_outer, (r_inner or 0.0)
    c = density * speed * speed * (3.0 + nu) / 8.0

    def st(r):
        return c * (ri * ri + ro * ro + (ri * ri * ro * ro / (r * r) if ri > 0 else 0.0) - (1 + 3 * nu) * r * r / (3 + nu))

    def sr(r):
        return c * (ri * ri + ro * ro - (ri * ri * ro * ro / (r * r) if ri > 0 else 0.0) - r * r)

    r_eval = (ri if ri > 0 else 0.0) if radius is None else radius
    if ri > 0 and r_eval < ri:
        r_eval = ri
    rr = math.sqrt(ri * ro) if ri > 0 else 0.0
    srad = sr(r_eval)
    if (ri > 0 and r_eval == ri) or r_eval == ro:
        srad = 0.0  # free surfaces: remove round-off
    return {"hoop_stress": st(r_eval), "radial_stress": srad, "hoop_stress_max": st(ri if ri > 0 else 0.0),
            "radial_stress_max": sr(rr), "r_radial_max": rr, "tip_speed": speed * ro}
