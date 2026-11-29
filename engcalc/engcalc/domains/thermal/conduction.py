"""Steady conduction: plane walls, cylinders, spheres, composite layers, critical insulation radius, conduction
shape factors, contact / interface resistance and internal heat generation."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, InputError, Output, RangeError, calculator, cite, get_table

from ._helpers import CENGEL5, C_FOURIER, INC7, solid_k

_K_IN = Input("k", "W/(m*K)", "thermal conductivity of the material (omit if 'material' is given)", optional=True,
              gt=0, max=5000, range_note="no engineering solid exceeds ~5000 W/(m*K) (diamond ~2300)")
_MAT_IN = Input("material", description="material from table thermal.solids (omit if 'k' is given)",
                table="thermal.solids", optional=True)
_K_OR_MAT = Constraint.exactly(1, ["k", "material"],
                               fix="give either k (e.g. '0.04 W/(m*K)') or material (e.g. 'aluminum_pure')")
C_CYL = cite(INC7, "Sec. 3.3.1, Eqs. 3.27-3.28 (radial conduction, R = ln(r2/r1)/(2 pi L k)); Table 3.3")
C_SPH = cite(INC7, "Sec. 3.4, Eqs. 3.35-3.36 (spherical shell, R = (1/r1 - 1/r2)/(4 pi k)); Table 3.3")
C_COMPOSITE = cite(INC7, "Sec. 3.1.2-3.1.3, Eqs. 3.12-3.19 (series thermal circuit, overall U)")
C_COMPOSITE_CYL = cite(INC7, "Sec. 3.3.1, Eqs. 3.30-3.32 (composite cylindrical wall)")


# =================================================================================================
@calculator(
    id="plane_wall_conduction",
    title="Steady conduction through a plane wall (Fourier's law)",
    description="Heat rate, heat flux and conduction resistance of a flat wall or slab with known surface "
                "temperatures. Give k, or a material from table thermal.solids.",
    inputs=[_K_IN, _MAT_IN,
            Input("area", "m^2", "wall area normal to the heat flow", gt=0),
            Input("thickness", "m", "wall thickness in the direction of heat flow", gt=0,
                  fix="thickness must be positive; check the unit (e.g. '150 mm')"),
            Input("delta_t", "delta_K", "temperature difference between the two surfaces (hot minus cold)", min=0,
                  fix="give the magnitude of the difference, hot surface minus cold surface")],
    outputs=[Output("q", "W", "heat rate through the wall"),
             Output("heat_flux", "W/m^2", "heat flux q'' = q / A"),
             Output("r_th", "K/W", "conduction thermal resistance L/(k A)"),
             Output("k_used", "W/(m*K)", "thermal conductivity used")],
    formula=["q'' = k * dT / L", "q = q'' * A", "R_th = L / (k * A)"],
    assumptions=["steady state", "one-dimensional conduction through the thickness", "constant conductivity k",
                 "no internal heat generation", "surface temperatures are known"],
    citations=[C_FOURIER],
    constraints=[_K_OR_MAT],
    confidence="high",
    tags=["conduction", "fourier", "wall", "slab", "insulation", "heat loss", "thermal resistance", "plate"],
    golden=[
        Golden({"k": "1.7 W/(m*K)", "area": "0.6 m^2", "thickness": "0.15 m", "delta_t": "250 K"},
               {"q": "1700 W", "heat_flux": "2833 W/m^2"}, rel_tol=2e-4,
               source="Incropera 7e Example 1.1 (fireclay brick furnace wall, 0.5 m x 1.2 m): q'' = 2833 W/m^2, "
                      "q = 1700 W", kind="published"),
        Golden({"k": "0.9 W/(m*K)", "area": "15 m^2", "thickness": "0.3 m", "delta_t": "14 K"},
               {"q": 630.0, "r_th": 0.02222}, rel_tol=2e-4,
               source="Cengel & Ghajar 5e Ch. 3 example 'Heat Loss through a Wall' (3 m x 5 m, 0.3 m, k = 0.9, "
                      "16 degC / 2 degC): Q = 630 W, R_wall = 0.02222 degC/W", kind="published"),
        Golden({"material": "copper_pure", "area": "1 m^2", "thickness": "5 mm", "delta_t": "0.01 K"},
               {"q": 802.0, "k_used": 401.0},
               source="hand: k(copper, 300 K) = 401 W/(m*K) (Incropera 7e Table A.1); q = 401*1*0.01/0.005 = 802 W",
               kind="hand"),
        Golden({"k": "1.7 W/(m*K)", "material": "copper_pure", "area": "1 m^2", "thickness": "1 m",
                "delta_t": "1 K"}, raises="InputError", source="k and material both given -> refused", kind="hand"),
        Golden({"k": "1.7 W/(m*K)", "area": "0.6 m^2", "thickness": "0 mm", "delta_t": "250 K"},
               raises="RangeError", source="zero thickness is refused", kind="hand"),
    ],
)
def plane_wall_conduction(k, material, area, thickness, delta_t):
    kk, w = solid_k(k, material)
    flux = kk * delta_t / thickness
    return {"q": flux * area, "heat_flux": flux, "r_th": thickness / (kk * area), "k_used": kk, "_warnings": w}


# =================================================================================================
@calculator(
    id="cylinder_conduction",
    title="Radial conduction through a cylindrical shell (pipe wall, insulation layer)",
    description="Heat rate and thermal resistance of a hollow cylinder (tube wall, pipe insulation, cable "
                "jacket) with known inner and outer surface temperatures.",
    inputs=[_K_IN, _MAT_IN,
            Input("length", "m", "cylinder length", gt=0),
            Input("r_inner", "m", "inner radius r1", gt=0),
            Input("r_outer", "m", "outer radius r2 (> r1)", gt=0),
            Input("delta_t", "delta_K", "inner-surface minus outer-surface temperature (magnitude)", min=0)],
    outputs=[Output("q", "W", "radial heat rate"),
             Output("q_per_length", "W/m", "heat rate per unit length q' = q / L"),
             Output("r_th", "K/W", "conduction resistance ln(r2/r1)/(2 pi L k)"),
             Output("k_used", "W/(m*K)", "thermal conductivity used")],
    formula=["R_th = ln(r2/r1) / (2*pi*L*k)", "q = dT / R_th"],
    assumptions=["steady state", "one-dimensional radial conduction (long cylinder, no end effects)",
                 "constant k", "no heat generation"],
    citations=[C_CYL],
    constraints=[_K_OR_MAT, Constraint("r_outer > r_inner", lambda v: v["r_outer"] > v["r_inner"],
                                       fix="r_outer is the larger radius; use radii, not diameters, for both")],
    confidence="high",
    tags=["conduction", "cylinder", "pipe", "tube", "insulation", "radial", "cable", "thermal resistance"],
    golden=[
        Golden({"k": "0.05 W/(m*K)", "length": "1 m", "r_inner": "2.75 cm", "r_outer": "5.75 cm", "delta_t": "1 K"},
               {"r_th": 2.35}, rel_tol=2e-3,
               source="Cengel & Ghajar 5e Ch. 3 example 'Heat Loss through an Insulated Steam Pipe' (glass wool "
                      "k = 0.05, r 2.75 -> 5.75 cm, L = 1 m): R_insulation = 2.35 degC/W", kind="published"),
        Golden({"k": "0.5 W/(m*K)", "length": "2 m", "r_inner": "25 mm", "r_outer": "50 mm", "delta_t": "50 K"},
               {"r_th": 0.1103178, "q": 453.236, "q_per_length": 226.618}, rel_tol=1e-5,
               source="hand: R = ln(2)/(2*pi*0.5*2) = 0.693147/6.283185 = 0.1103178 K/W; q = 50/R = 453.236 W; "
                      "q' = 453.236/2 = 226.618 W/m", kind="hand"),
        Golden({"k": "0.5 W/(m*K)", "length": "2 m", "r_inner": "50 mm", "r_outer": "25 mm", "delta_t": "50 K"},
               raises="InputError", source="r_outer < r_inner is refused", kind="hand"),
    ],
)
def cylinder_conduction(k, material, length, r_inner, r_outer, delta_t):
    kk, w = solid_k(k, material)
    r = math.log(r_outer / r_inner) / (2.0 * math.pi * length * kk)
    q = delta_t / r
    return {"q": q, "q_per_length": q / length, "r_th": r, "k_used": kk, "_warnings": w}


# =================================================================================================
@calculator(
    id="sphere_conduction",
    title="Radial conduction through a spherical shell",
    description="Heat rate and thermal resistance of a hollow sphere (spherical tank wall or insulation).",
    inputs=[_K_IN, _MAT_IN,
            Input("r_inner", "m", "inner radius r1", gt=0),
            Input("r_outer", "m", "outer radius r2 (> r1)", gt=0),
            Input("delta_t", "delta_K", "inner minus outer surface temperature (magnitude)", min=0)],
    outputs=[Output("q", "W", "radial heat rate"),
             Output("r_th", "K/W", "conduction resistance (1/r1 - 1/r2)/(4 pi k)"),
             Output("k_used", "W/(m*K)", "thermal conductivity used")],
    formula=["R_th = (1/r1 - 1/r2) / (4*pi*k)", "q = dT / R_th"],
    assumptions=["steady state", "one-dimensional radial conduction", "constant k", "no heat generation"],
    citations=[C_SPH],
    constraints=[_K_OR_MAT, Constraint("r_outer > r_inner", lambda v: v["r_outer"] > v["r_inner"],
                                       fix="r_outer is the larger radius")],
    confidence="high",
    tags=["conduction", "sphere", "spherical shell", "tank", "insulation", "radial"],
    golden=[
        Golden({"k": "1.5 W/(m*K)", "r_inner": "0.1 m", "r_outer": "0.2 m", "delta_t": "100 K"},
               {"r_th": 0.26525824, "q": 376.99112}, rel_tol=1e-6,
               source="hand: R = (1/0.1 - 1/0.2)/(4*pi*1.5) = 5/18.849556 = 0.26525824 K/W; q = 100/R = 120*pi = "
                      "376.99112 W", kind="hand"),
        Golden({"k": "0.04 W/(m*K)", "r_inner": "5 cm", "r_outer": "25 cm", "delta_t": "80 K"},
               {"r_th": 31.830989, "q": 2.5132741}, rel_tol=1e-6,
               source="hand: R = (20 - 4)/(4*pi*0.04) = 16/0.50265482 = 31.830989 K/W; q = 80/31.830989 = 2.5132741 W",
               kind="hand"),
    ],
)
def sphere_conduction(k, material, r_inner, r_outer, delta_t):
    kk, w = solid_k(k, material)
    r = (1.0 / r_inner - 1.0 / r_outer) / (4.0 * math.pi * kk)
    return {"q": delta_t / r, "r_th": r, "k_used": kk, "_warnings": w}


# =================================================================================================
@calculator(
    id="composite_wall",
    title="Composite (multilayer) plane wall with convection on both sides: U, q, temperatures",
    description="Series thermal circuit of plane layers (thickness list + conductivity list) with optional "
                "inside/outside convection coefficients. Gives total resistance, overall U, heat rate and the "
                "temperature at every surface/interface. Windows, enclosure walls, insulation build-ups.",
    inputs=[Input("thicknesses", "m", "layer thicknesses, inside to outside", many=True, min_items=1, max_items=50,
                  gt=0),
            Input("conductivities", "W/(m*K)", "layer conductivities, same order as thicknesses", many=True,
                  min_items=1, max_items=50, gt=0, max=5000),
            Input("area", "m^2", "wall area", gt=0),
            Input("t_inside", "K", "inside fluid temperature (or inside surface temperature if h_inside omitted)"),
            Input("t_outside", "K", "outside fluid temperature (or outside surface temperature if h_outside "
                                    "omitted)"),
            Input("h_inside", "W/(m^2*K)", "inside convection coefficient (omit for a known surface temperature)",
                  optional=True, gt=0),
            Input("h_outside", "W/(m^2*K)", "outside convection coefficient (omit for a known surface temperature)",
                  optional=True, gt=0)],
    outputs=[Output("r_total", "K/W", "total thermal resistance"),
             Output("u_overall", "W/(m^2*K)", "overall heat transfer coefficient U = 1/(R_total A)"),
             Output("q", "W", "heat rate from inside to outside (negative if heat flows inward)"),
             Output("temperatures", "K", "temperatures from the inside surface through each interface to the "
                                         "outside surface", many=True)],
    formula=["R_total = 1/(h_i A) + sum(L_j/(k_j A)) + 1/(h_o A)", "U = 1/(R_total A)",
             "q = (T_inside - T_outside)/R_total", "T_surface_1 = T_inside - q/(h_i A); T_(j+1) = T_j - q L_j/(k_j A)"],
    assumptions=["steady state", "one-dimensional conduction normal to the layers", "constant k per layer",
                 "perfect thermal contact between layers (add contact resistance as a thin layer if needed)",
                 "radiation folded into h if relevant"],
    citations=[C_COMPOSITE, C_FOURIER],
    constraints=[Constraint("len(thicknesses) == len(conductivities)",
                            lambda v: len(v["thicknesses"]) == len(v["conductivities"]),
                            fix="give one conductivity per layer thickness")],
    confidence="high",
    tags=["composite wall", "multilayer", "window", "double pane", "insulation", "U value", "overall heat transfer",
          "thermal circuit", "series resistance", "interface temperature"],
    golden=[
        Golden({"thicknesses": ["8 mm"], "conductivities": ["0.78 W/(m*K)"], "area": "1.2 m^2", "t_inside": "20 degC",
                "t_outside": "-10 degC", "h_inside": "10 W/(m^2*K)", "h_outside": "40 W/(m^2*K)"},
               {"r_total": 0.1127, "q": 266.0, "temperatures": ["-2.2 degC", "-4.5 degC"]}, rel_tol=2e-3,
               tol={"temperatures": 5e-4},
               source="Cengel & Ghajar 5e Ch. 3 example 'Heat Loss through a Single-Pane Window' (0.8 m x 1.5 m, "
                      "8 mm glass k = 0.78, h_i = 10, h_o = 40, 20 / -10 degC): R_total = 0.1127 degC/W, Q = 266 W, "
                      "T1 = -2.2 degC; T2 = T1 - 266*0.00855 = -4.5 degC (hand)", kind="published"),
        Golden({"thicknesses": ["4 mm", "10 mm", "4 mm"],
                "conductivities": ["0.78 W/(m*K)", "0.026 W/(m*K)", "0.78 W/(m*K)"], "area": "1.2 m^2",
                "t_inside": "20 degC", "t_outside": "-10 degC", "h_inside": "10 W/(m^2*K)",
                "h_outside": "40 W/(m^2*K)"},
               {"r_total": 0.4332, "q": 69.2}, rel_tol=2e-3,
               source="Cengel & Ghajar 5e Ch. 3 example 'Heat Loss through Double-Pane Windows' (two 4 mm glass, "
                      "10 mm air gap k = 0.026): R_total = 0.4332 degC/W, Q = 69.2 W, T1 = 14.2 degC",
               kind="published"),
        Golden({"thicknesses": ["0.1 m", "0.05 m"], "conductivities": ["1 W/(m*K)", "0.05 W/(m*K)"],
                "area": "2 m^2", "t_inside": "350 K", "t_outside": "300 K"},
               {"r_total": 0.55, "u_overall": 0.9090909, "q": 90.909091,
                "temperatures": [350.0, 345.454545, 300.0]}, rel_tol=1e-6,
               source="hand: R = 0.1/(1*2) + 0.05/(0.05*2) = 0.05 + 0.5 = 0.55 K/W; U = 1/(0.55*2) = 0.909091 "
                      "W/(m^2*K); q = 50/0.55 = 90.909091 W; T1 = 350 - 90.909091*0.05 = 345.454545 K; "
                      "T2 = 345.454545 - 90.909091*0.5 = 300 K", kind="hand"),
    ],
)
def composite_wall(thicknesses, conductivities, area, t_inside, t_outside, h_inside, h_outside):
    rs = []
    if h_inside is not None:
        rs.append(1.0 / (h_inside * area))
    layer_r = [t / (k * area) for t, k in zip(thicknesses, conductivities)]
    rs.extend(layer_r)
    if h_outside is not None:
        rs.append(1.0 / (h_outside * area))
    r_total = sum(rs)
    q = (t_inside - t_outside) / r_total
    t = t_inside - (q / (h_inside * area) if h_inside is not None else 0.0)
    temps = [t]
    for r in layer_r:
        t -= q * r
        temps.append(t)
    return {"r_total": r_total, "u_overall": 1.0 / (r_total * area), "q": q, "temperatures": temps}
