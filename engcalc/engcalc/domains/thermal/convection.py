"""Convection basics and natural (free) convection: Newton's law, Prandtl / Grashof / Rayleigh numbers, Nu <-> h,
typical h ranges, external natural convection (vertical plate, horizontal plates, horizontal cylinder, sphere) and
natural convection in enclosures (vertical and horizontal cavities)."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite, constants, get_table

from ._helpers import (C_FILM, C_IDEAL_GAS_BETA, C_NEWTON, C_TABLE_A4, C_TABLE_A6, CHURCHILL_CHU_CYL,
                       CHURCHILL_CHU_PLATE, FLUID_CHOICES, INC7, check_range, fluid_props)

_FLUID = Input("fluid", description="fluid for the property lookup", choices=FLUID_CHOICES, default="air",
               default_note="air at 1 atm is the most common case (electronics, enclosures, buildings)")


def _prop_inputs(names):
    desc = {"k": ("W/(m*K)", "fluid thermal conductivity (fluid = custom only)"),
            "nu": ("m^2/s", "fluid kinematic viscosity (fluid = custom only)"),
            "alpha": ("m^2/s", "fluid thermal diffusivity (fluid = custom only)"),
            "pr": ("1", "fluid Prandtl number (fluid = custom only)"),
            "beta": ("1/K", "fluid volumetric expansion coefficient (fluid = custom only; 1/T_film for a gas)")}
    return [Input(n, desc[n][0], desc[n][1], optional=True, gt=0) for n in names]


# =================================================================================================
@calculator(
    id="convection_heat_rate",
    title="Newton's law of cooling q = h A dT (solve for q, h, A or dT)",
    description="Convective heat rate between a surface and a fluid. Give any three of q, h, area, delta_t and the "
                "fourth is calculated; also returns the convection resistance 1/(h A).",
    inputs=[Input("q", "W", "convective heat rate", optional=True),
            Input("h", "W/(m^2*K)", "convection heat transfer coefficient", optional=True, gt=0),
            Input("area", "m^2", "wetted surface area", optional=True, gt=0),
            Input("delta_t", "delta_K", "surface temperature minus fluid temperature (may be negative)",
                  optional=True)],
    outputs=[Output("q", "W", "convective heat rate (surface to fluid)"),
             Output("h", "W/(m^2*K)", "convection coefficient"),
             Output("area", "m^2", "surface area"),
             Output("delta_t", "delta_K", "surface minus fluid temperature"),
             Output("r_th", "K/W", "convection thermal resistance 1/(h A)")],
    formula=["q = h * A * (T_s - T_inf)", "R_conv = 1 / (h A)"],
    assumptions=["h is an average over the area", "uniform surface temperature"],
    citations=[C_NEWTON],
    constraints=[Constraint.exactly(3, ["q", "h", "area", "delta_t"])],
    confidence="high",
    tags=["newton cooling", "convection", "heat transfer coefficient", "film coefficient", "heat loss",
          "convection resistance"],
    golden=[
        Golden({"h": "15 W/(m^2*K)", "area": "0.2199115 m^2", "delta_t": "175 K"}, {"q": 577.0}, rel_tol=1e-3,
               source="Incropera 7e Example 1.2 (70 mm pipe, h = 15, 200 / 25 degC, per metre: A = pi*0.07*1): "
                      "q' = 577 W/m", kind="published"),
        Golden({"q": "2000 W", "area": "2 m^2", "delta_t": "40 K"}, {"h": 25.0, "r_th": 0.02}, rel_tol=1e-12,
               source="hand: h = q/(A dT) = 2000/(2*40) = 25 W/(m^2*K); R = 1/(25*2) = 0.02 K/W", kind="hand"),
        Golden({"q": "100 W", "h": "10 W/(m^2*K)", "delta_t": "20 K"}, {"area": 0.5}, rel_tol=1e-12,
               source="hand: A = 100/(10*20) = 0.5 m^2", kind="hand"),
        Golden({"q": "100 W", "h": "10 W/(m^2*K)"}, raises="InputError",
               source="only two of four given -> refused", kind="hand"),
    ],
)
def convection_heat_rate(q, h, area, delta_t):
    if (h is None or area is None) and delta_t == 0:
        raise RangeError("delta_t = 0: h or the area cannot be found from a zero temperature difference",
                         fix="give a non-zero temperature difference")
    if q is None:
        q = h * area * delta_t
    elif h is None:
        h = q / (area * delta_t)
    elif area is None:
        area = q / (h * delta_t)
    else:
        delta_t = q / (h * area)
    for name, v in (("h", h), ("area", area)):
        if v <= 0:
            raise RangeError(f"the inputs give {name} = {v:g} <= 0", fix="q and delta_t must have the same sign")
    return {"q": q, "h": h, "area": area, "delta_t": delta_t, "r_th": 1.0 / (h * area)}


# =================================================================================================
@calculator(
    id="prandtl_number",
    title="Prandtl number Pr = cp mu / k",
    description="Ratio of momentum to thermal diffusivity of a fluid from its specific heat, viscosity and "
                "conductivity. For tabulated air/water use air_properties / water_properties.",
    inputs=[Input("cp", "J/(kg*K)", "specific heat at constant pressure", gt=0),
            Input("mu", "Pa*s", "dynamic viscosity", gt=0),
            Input("k", "W/(m*K)", "thermal conductivity", gt=0)],
    outputs=[Output("pr", "1", "Prandtl number")],
    formula=["Pr = cp * mu / k"],
    assumptions=["properties at the same temperature"],
    citations=[cite(INC7, "Sec. 6.5, Eq. 6.55 and Table 6.2 (Prandtl number)")],
    confidence="high",
    tags=["prandtl", "dimensionless number", "fluid properties"],
    golden=[
        Golden({"cp": "1007 J/(kg*K)", "mu": "184.6e-7 Pa*s", "k": "26.3e-3 W/(m*K)"}, {"pr": 0.707}, rel_tol=1e-3,
               source="Incropera 7e Table A.4 (air, 300 K): cp = 1007, mu = 184.6e-7, k = 26.3e-3, tabulated "
                      "Pr = 0.707", kind="published"),
        Golden({"cp": "4179 J/(kg*K)", "mu": "855e-6 Pa*s", "k": "0.613 W/(m*K)"}, {"pr": 5.83}, rel_tol=1e-3,
               source="Incropera 7e Table A.6 (saturated water, 300 K): cp = 4179, mu = 855e-6, k = 0.613, "
                      "tabulated Pr = 5.83", kind="published"),
    ],
)
def prandtl_number(cp, mu, k):
    return {"pr": cp * mu / k}


# =================================================================================================
@calculator(
    id="rayleigh_number",
    title="Grashof and Rayleigh numbers for natural convection",
    description="Gr = g beta |Ts - Tinf| L^3 / nu^2 and Ra = Gr Pr = g beta |dT| L^3 / (nu alpha). Fluid "
                "properties come from the air / water tables at the film temperature, or are given (custom).",
    inputs=[Input("length", "m", "characteristic length (plate height, diameter, A/P, gap width)", gt=0),
            Input("t_surface", "K", "surface temperature"),
            Input("t_fluid", "K", "quiescent fluid temperature far from the surface"),
            _FLUID] + _prop_inputs(["nu", "alpha", "beta"]) + [
            Input("g", "m/s^2", "gravitational acceleration", default=constants.G0, gt=0,
                  default_note="standard gravity g_n = 9.80665 m/s^2 (CGPM 1901, exact)")],
    outputs=[Output("grashof", "1", "Grashof number"),
             Output("rayleigh", "1", "Rayleigh number"),
             Output("prandtl", "1", "Prandtl number nu/alpha"),
             Output("t_film", "K", "film temperature (Ts + Tinf)/2")],
    formula=["T_f = (T_s + T_inf)/2", "Gr = g beta |T_s - T_inf| L^3 / nu^2", "Ra = g beta |T_s - T_inf| L^3/(nu alpha)"],
    assumptions=["Boussinesq approximation", "properties at the film temperature", "beta = 1/T_f for air"],
    citations=[cite(INC7, "Sec. 9.3, Eq. 9.12 (Grashof number); Sec. 9.6, Eq. 9.25 (Rayleigh number)"), C_FILM,
               C_IDEAL_GAS_BETA, C_TABLE_A4, C_TABLE_A6],
    constraints=[Constraint("t_surface != t_fluid", lambda v: v["t_surface"] != v["t_fluid"],
                            fix="natural convection needs a temperature difference")],
    confidence="high",
    tags=["rayleigh", "grashof", "natural convection", "free convection", "buoyancy", "dimensionless"],
    golden=[
        Golden({"length": "0.71 m", "t_surface": "232 degC", "t_fluid": "23 degC", "fluid": "custom",
                "nu": "26.41e-6 m^2/s", "alpha": "38.3e-6 m^2/s", "beta": "0.0025 1/K"},
               {"rayleigh": 1.813e9, "grashof": 2.63e9}, rel_tol=2e-3,
               source="Incropera 7e Example 9.2 (fireplace glass door, air at T_f = 400 K: nu = 26.41e-6, "
                      "alpha = 38.3e-6, beta = 1/400): Ra_L = 1.813e9 (book uses g = 9.8; Gr = Ra/Pr = 2.63e9)",
               kind="published"),
        Golden({"length": "0.3 m", "t_surface": "350 K", "t_fluid": "300 K"},
               {"rayleigh": 84476122.0, "grashof": 120253975.0, "t_film": 325.0}, rel_tol=1e-6,
               source="hand: air at T_f = 325 K by linear interpolation in Incropera Table A.4: nu = (15.89 + 20.92)/2 "
                      "= 18.405e-6, alpha = (22.5 + 29.9)/2 = 26.2e-6; beta = 1/325; Ra = 9.80665*(1/325)*50*0.027/"
                      "(18.405e-6*26.2e-6) = 8.4476e7; Gr = 9.80665*(1/325)*50*0.027/(18.405e-6)^2 = 1.20254e8",
               kind="hand"),
    ],
)
def rayleigh_number(length, t_surface, t_fluid, fluid, nu, alpha, beta, g):
    tf = 0.5 * (t_surface + t_fluid)
    p, w = fluid_props(fluid, tf, {"nu": nu, "alpha": alpha, "beta": beta}, ("nu", "alpha", "beta"),
                       t_span=(t_surface, t_fluid))
    gr = g * p["beta"] * abs(t_surface - t_fluid) * length ** 3 / p["nu"] ** 2
    return {"grashof": gr, "rayleigh": gr * p["nu"] / p["alpha"], "prandtl": p["nu"] / p["alpha"], "t_film": tf,
            "_warnings": w}


# =================================================================================================
@calculator(
    id="nusselt_to_h",
    title="Convert Nusselt number to heat transfer coefficient (h = Nu k / L) or back",
    description="h = Nu k / L. Give the Nusselt number to get h, or h to get Nu.",
    inputs=[Input("nusselt", "1", "Nusselt number", optional=True, gt=0),
            Input("h", "W/(m^2*K)", "convection coefficient", optional=True, gt=0),
            Input("k", "W/(m*K)", "fluid thermal conductivity", gt=0),
            Input("length", "m", "characteristic length used in Nu (plate length, diameter, D_h)", gt=0)],
    outputs=[Output("nusselt", "1", "Nusselt number"), Output("h", "W/(m^2*K)", "convection coefficient")],
    formula=["Nu = h L / k", "h = Nu k / L"],
    assumptions=["k of the FLUID (not the solid), at the temperature used by the correlation"],
    citations=[cite(INC7, "Sec. 6.4.2, Eq. 6.47 (Nusselt number)")],
    constraints=[Constraint.exactly(1, ["nusselt", "h"])],
    confidence="high",
    tags=["nusselt", "heat transfer coefficient", "dimensionless"],
    golden=[
        Golden({"nusselt": 147, "k": "0.0338 W/(m*K)", "length": "0.71 m"}, {"h": 7.0}, rel_tol=2e-3,
               source="Incropera 7e Example 9.2: Nu_L = 147, k = 0.0338, L = 0.71 m -> h = 7.0 W/(m^2*K)",
               kind="published"),
        Golden({"h": "100 W/(m^2*K)", "k": "0.025 W/(m*K)", "length": "10 mm"}, {"nusselt": 40.0}, rel_tol=1e-12,
               source="hand: Nu = 100*0.01/0.025 = 40", kind="hand"),
    ],
)
def nusselt_to_h(nusselt, h, k, length):
    if h is None:
        h = nusselt * k / length
    else:
        nusselt = h * length / k
    return {"nusselt": nusselt, "h": h}


# =================================================================================================
@calculator(
    id="typical_convection_coefficient",
    title="Typical range of the convection coefficient h (free / forced, gas / liquid, boiling)",
    description="Order-of-magnitude range of h for a convection process (Incropera Table 1.1). For quick "
                "estimates only; use a correlation calculator for design.",
    inputs=[Input("process", description="convection process (row of thermal.typical_h)", table="thermal.typical_h")],
    outputs=[Output("h_min", "W/(m^2*K)", "low end of the typical range"),
             Output("h_max", "W/(m^2*K)", "high end of the typical range")],
    formula=["h range = table(thermal.typical_h, process)"],
    assumptions=["rule-of-thumb ranges; a specific problem can fall outside"],
    citations=[cite(INC7, "Sec. 1.2.2, Table 1.1 (typical values of the convection heat transfer coefficient)")],
    confidence="low",
    tags=["typical h", "convection coefficient", "estimate", "rule of thumb", "free convection", "forced air"],
    golden=[
        Golden({"process": "free_convection_gas"}, {"h_min": 2.0, "h_max": 25.0}, rel_tol=1e-12,
               source="Incropera 7e Table 1.1: free convection of gases, h = 2-25 W/(m^2*K)", kind="published"),
        Golden({"process": "forced_convection_liquid"}, {"h_min": 100.0, "h_max": 20000.0}, rel_tol=1e-12,
               source="Incropera 7e Table 1.1: forced convection of liquids, h = 100-20,000 W/(m^2*K)",
               kind="published"),
    ],
)
def typical_convection_coefficient(process):
    v = get_table("thermal.typical_h").lookup({"process": process}, None, ["h_min", "h_max"])["values"]
    return {"h_min": v["h_min"]["value"], "h_max": v["h_max"]["value"]}


# =================================================================================================
_NC_GEOM = {
    "vertical_plate": "vertical plate or vertical cylinder of large diameter; length = height L",
    "horizontal_plate_facing_up": "horizontal plate, the convecting face points up; length = A/P (area/perimeter)",
    "horizontal_plate_facing_down": "horizontal plate, the convecting face points down; length = A/P",
    "horizontal_cylinder": "long horizontal cylinder (pipe, wire); length = diameter D",
    "sphere": "sphere; length = diameter D",
}


def _pr_check(pr, where):
    """The source states 'Pr >~ 0.7', which is meant to include gases (air: Pr = 0.68-0.73 over 250-1200 K); only
    liquid metals (Pr << 0.1) are excluded. Refuse below 0.6."""
    if pr < 0.6:
        raise RangeError(f"Pr = {pr:.3g} is in the liquid-metal range, outside {where} (Pr >~ 0.7)",
                         fix="use a liquid-metal correlation")


def _nc_correlation(geometry, ra, pr, hot):
    """(Nu, correlation label) for external natural convection; refuses out-of-range Ra / Pr."""
    if geometry == "vertical_plate":
        check_range("Ra_L", ra, 0.1, 1e13, "Churchill-Chu vertical-plate range, Incropera Eq. 9.26",
                    "check that length is the plate HEIGHT in metres and the temperatures are right; Ra_L < 0.1 "
                    "means buoyancy is negligible (estimate the loss as conduction / radiation); Ra_L > 1e13 is "
                    "beyond the correlation data (no implemented correlation; use test data)")
        psi = 1.0 + (0.492 / pr) ** (9.0 / 16.0)
        if ra <= 1e9:
            return 0.68 + 0.670 * ra ** 0.25 / psi ** (4.0 / 9.0), "Churchill-Chu laminar, Incropera Eq. 9.27"
        return (0.825 + 0.387 * ra ** (1.0 / 6.0) / psi ** (8.0 / 27.0)) ** 2, "Churchill-Chu, Incropera Eq. 9.26"
    if geometry in ("horizontal_plate_facing_up", "horizontal_plate_facing_down"):
        enhanced = (geometry == "horizontal_plate_facing_up") == hot
        if enhanced:
            check_range("Ra_L", ra, 1e4, 1e11, "upper hot / lower cold plate correlations, Incropera Eqs. 9.30-9.31",
                        "check that length = A/P (plate area / perimeter, not the side length) and the units; for "
                        "Ra_L < 1e4 free convection from this face is weak (bound it with a conduction / radiation "
                        "estimate); for Ra_L > 1e11 no correlation is implemented here")
            if ra <= 1e7:
                _pr_check(pr, "Incropera Eq. 9.30")
                return 0.54 * ra ** 0.25, "hot face up / cold face down, laminar, Incropera Eq. 9.30"
            return 0.15 * ra ** (1.0 / 3.0), "hot face up / cold face down, turbulent, Incropera Eq. 9.31"
        check_range("Ra_L", ra, 1e4, 1e9, "lower hot / upper cold plate correlation, Incropera Eq. 9.32",
                    "check that length = A/P (plate area / perimeter, not the side length) and the units; for "
                    "Ra_L < 1e4 free convection from this face is weak (bound it with a conduction / radiation "
                    "estimate); for Ra_L > 1e9 no correlation is implemented here")
        _pr_check(pr, "Incropera Eq. 9.32")
        return 0.52 * ra ** 0.2, "hot face down / cold face up, Incropera Eq. 9.32"
    if geometry == "horizontal_cylinder":
        check_range("Ra_D", ra, 1e-5, 1e12, "Churchill-Chu horizontal cylinder, Incropera Eq. 9.34",
                    "check that length is the cylinder DIAMETER in metres and the temperatures; Ra_D > 1e12 is "
                    "beyond the correlation data (no implemented correlation; use test data)")
        psi = (1.0 + (0.559 / pr) ** (9.0 / 16.0)) ** (8.0 / 27.0)
        return (0.60 + 0.387 * ra ** (1.0 / 6.0) / psi) ** 2, "Churchill-Chu horizontal cylinder, Incropera Eq. 9.34"
    check_range("Ra_D", ra, 0.0, 1e11, "Churchill sphere correlation, Incropera Eq. 9.35",
                "check that length is the sphere DIAMETER in metres and the temperatures; Ra_D > 1e11 is beyond "
                "the sphere correlation (no implemented correlation; use test data)")
    _pr_check(pr, "Incropera Eq. 9.35")
    return 2.0 + 0.589 * ra ** 0.25 / (1.0 + (0.469 / pr) ** (9.0 / 16.0)) ** (4.0 / 9.0), \
        "Churchill sphere, Incropera Eq. 9.35"


@calculator(
    id="natural_convection",
    title="Natural (free) convection h from plates, horizontal cylinders and spheres",
    description="Average free-convection coefficient, Nusselt and Rayleigh numbers for an isothermal vertical "
                "plate, horizontal plate (face up or down), horizontal cylinder or sphere in a quiescent fluid "
                "(air/water from tables at the film temperature, or custom properties). Heated or cooled surfaces "
                "(the correct horizontal-plate branch is chosen from the sign of Ts - Tinf).",
    inputs=[Input("geometry", description="body and orientation", choices=_NC_GEOM),
            Input("length", "m", "characteristic length: height (vertical plate), A/P (horizontal plate), "
                                 "diameter (cylinder, sphere)", gt=0),
            Input("t_surface", "K", "surface temperature"),
            Input("t_fluid", "K", "quiescent fluid temperature"),
            _FLUID] + _prop_inputs(["k", "nu", "alpha", "pr", "beta"]) + [
            Input("area", "m^2", "surface area for the total heat rate (optional)", optional=True, gt=0),
            Input("g", "m/s^2", "gravitational acceleration", default=constants.G0, gt=0,
                  default_note="standard gravity g_n = 9.80665 m/s^2 (CGPM 1901, exact)")],
    outputs=[Output("h", "W/(m^2*K)", "average natural-convection coefficient"),
             Output("nusselt", "1", "average Nusselt number"),
             Output("rayleigh", "1", "Rayleigh number"),
             Output("heat_flux", "W/m^2", "heat flux h (Ts - Tinf), surface to fluid"),
             Output("q", "W", "heat rate h A (Ts - Tinf) (0 if area not given)"),
             Output("t_film", "K", "film temperature used for the properties"),
             Output("correlation", "text", "correlation used")],
    formula=["Ra = g beta |Ts - Tinf| L^3/(nu alpha), properties at T_f = (Ts + Tinf)/2",
             ("vertical plate: Nu = 0.68 + 0.670 Ra^(1/4)/[1+(0.492/Pr)^(9/16)]^(4/9) (Ra <= 1e9); "
              "Nu = {0.825 + 0.387 Ra^(1/6)/[1+(0.492/Pr)^(9/16)]^(8/27)}^2",
              cite(CHURCHILL_CHU_PLATE, "correlating equations for the isothermal vertical plate (laminar and all-Ra "
                                        "forms)")),
             "horizontal plate, hot up / cold down: Nu = 0.54 Ra^(1/4) (1e4-1e7), 0.15 Ra^(1/3) (1e7-1e11); "
             "hot down / cold up: Nu = 0.52 Ra^(1/5) (1e4-1e9)",
             ("horizontal cylinder: Nu = {0.60 + 0.387 Ra^(1/6)/[1+(0.559/Pr)^(9/16)]^(8/27)}^2",
              cite(CHURCHILL_CHU_CYL, "correlating equation for the isothermal horizontal cylinder, all Ra")),
             "sphere: Nu = 2 + 0.589 Ra^(1/4)/[1+(0.469/Pr)^(9/16)]^(4/9)", "h = Nu k / L"],
    assumptions=["isothermal surface", "quiescent, infinite fluid", "properties at the film temperature",
                 "beta = 1/T_f for air", "radiation not included (add it separately)"],
    citations=[cite(INC7, "Sec. 9.6 (Eqs. 9.26-9.27 vertical plate; Eqs. 9.29-9.32 horizontal plates, L = As/P), "
                          "Sec. 9.6.3 (Eq. 9.34 horizontal cylinder), Sec. 9.6.4 (Eq. 9.35 sphere)"),
               C_FILM, C_IDEAL_GAS_BETA, C_TABLE_A4, C_TABLE_A6],
    constraints=[Constraint("t_surface != t_fluid", lambda v: v["t_surface"] != v["t_fluid"],
                            fix="natural convection needs a temperature difference")],
    confidence="medium",
    accuracy="+/-10-20 % typical for these empirical correlations (Incropera Ch. 9)",
    tags=["natural convection", "free convection", "vertical plate", "horizontal plate", "horizontal cylinder",
          "pipe", "sphere", "enclosure wall", "heat sink", "passive cooling", "churchill chu", "still air"],
    golden=[
        Golden({"geometry": "vertical_plate", "length": "0.71 m", "t_surface": "232 degC", "t_fluid": "23 degC",
                "fluid": "custom", "k": "0.0338 W/(m*K)", "nu": "26.41e-6 m^2/s", "alpha": "38.3e-6 m^2/s",
                "pr": 0.690, "beta": "0.0025 1/K"},
               {"rayleigh": 1.813e9, "nusselt": 147.0, "h": 7.0}, rel_tol=3e-3,
               source="Incropera 7e Example 9.2 (glass fireplace door 0.71 m high, 232 degC in 23 degC air, "
                      "properties at 400 K): Ra = 1.813e9, Nu = 147, h = 7.0 W/(m^2*K) (book g = 9.8)",
               kind="published"),
        Golden({"geometry": "vertical_plate", "length": "0.3 m", "t_surface": "350 K", "t_fluid": "300 K"},
               {"rayleigh": 84476122.0, "nusselt": 49.929864, "h": 4.6850855, "heat_flux": 234.25428}, rel_tol=1e-6,
               source="hand: air at 325 K (Table A.4 interpolation): nu = 18.405e-6, alpha = 26.2e-6, k = 0.02815, "
                      "Pr = 0.7035; Ra = 8.4476e7 (<= 1e9 -> Eq. 9.27); Nu = 0.68 + 0.670*Ra^0.25/[1 + "
                      "(0.492/0.7035)^(9/16)]^(4/9) = 49.92986; h = 49.92986*0.02815/0.3 = 4.685086; q'' = "
                      "4.685086*50 = 234.254 W/m^2", kind="hand"),
        Golden({"geometry": "horizontal_cylinder", "length": "0.1 m", "t_surface": "438.15 K", "t_fluid": "296.15 K",
                "fluid": "custom", "k": "0.0313 W/(m*K)", "nu": "22.8e-6 m^2/s", "alpha": "32.8e-6 m^2/s",
                "pr": 0.697, "beta": "0.0027248 1/K"},
               {"rayleigh": 5073810.8, "nusselt": 23.092128, "h": 7.227836}, rel_tol=1e-4,
               source="hand (Eq. 9.34): Ra = 9.80665*(1/367)*142*0.001/(22.8e-6*32.8e-6) = 5.07381e6; Nu = {0.60 + "
                      "0.387*Ra^(1/6)/[1+(0.559/0.697)^(9/16)]^(8/27)}^2 = 23.0921; h = 23.0921*0.0313/0.1 = 7.2278",
               kind="hand"),
        Golden({"geometry": "sphere", "length": "0.05 m", "t_surface": "350 K", "t_fluid": "300 K",
                "fluid": "custom", "k": "0.028 W/(m*K)", "nu": "1.8e-5 m^2/s", "alpha": "2.6e-5 m^2/s",
                "pr": 0.70, "beta": "0.0030769231 1/K"},
               {"rayleigh": 402968.85, "nusselt": 13.433019, "h": 7.5224905}, rel_tol=1e-6,
               source="hand (Eq. 9.35): Ra = 9.80665*(1/325)*50*1.25e-4/(1.8e-5*2.6e-5) = 402968.9; Nu = 2 + "
                      "0.589*Ra^0.25/[1+(0.469/0.70)^(9/16)]^(4/9) = 13.43302; h = 13.43302*0.028/0.05 = 7.52249",
               kind="hand"),
        Golden({"geometry": "horizontal_plate_facing_up", "length": "0.1 m", "t_surface": "350 K",
                "t_fluid": "300 K", "fluid": "custom", "k": "0.028 W/(m*K)", "nu": "1.8e-5 m^2/s",
                "alpha": "2.6e-5 m^2/s", "pr": 0.70, "beta": "0.0030769231 1/K"},
               {"nusselt": 22.881481, "h": 6.4068146}, rel_tol=1e-6,
               source="hand (Eq. 9.30, hot face up): Ra = 3.22375e6; Nu = 0.54*Ra^0.25 = 22.88148; h = "
                      "22.88148*0.028/0.1 = 6.40681", kind="hand"),
        Golden({"geometry": "horizontal_plate_facing_down", "length": "0.1 m", "t_surface": "350 K",
                "t_fluid": "300 K", "fluid": "custom", "k": "0.028 W/(m*K)", "nu": "1.8e-5 m^2/s",
                "alpha": "2.6e-5 m^2/s", "pr": 0.70, "beta": "0.0030769231 1/K"},
               {"nusselt": 10.415392, "h": 2.9163099}, rel_tol=1e-6,
               source="hand (Eq. 9.32, hot face down): Nu = 0.52*(3.22375e6)^0.2 = 10.41539; h = 10.41539*0.028/0.1 "
                      "= 2.91631", kind="hand"),
        Golden({"geometry": "vertical_plate", "length": "0.3 m", "t_surface": "350 K", "t_fluid": "300 K",
                "fluid": "air", "k": "0.03 W/(m*K)"}, raises="InputError",
               source="explicit property with fluid = air is ambiguous -> refused", kind="hand"),
    ],
)
def natural_convection(geometry, length, t_surface, t_fluid, fluid, k, nu, alpha, pr, beta, area, g):
    tf = 0.5 * (t_surface + t_fluid)
    p, w = fluid_props(fluid, tf, {"k": k, "nu": nu, "alpha": alpha, "pr": pr, "beta": beta},
                       ("k", "nu", "alpha", "pr", "beta"), t_span=(t_surface, t_fluid))
    dt = t_surface - t_fluid
    ra = g * p["beta"] * abs(dt) * length ** 3 / (p["nu"] * p["alpha"])
    nu_l, label = _nc_correlation(geometry, ra, p["pr"], dt > 0)
    h = nu_l * p["k"] / length
    if area is None:
        w.append("area not given: q reported as 0")
    return {"h": h, "nusselt": nu_l, "rayleigh": ra, "heat_flux": h * dt, "q": h * (area or 0.0) * dt,
            "t_film": tf, "correlation": label, "_warnings": w}


# =================================================================================================
_ENC = {
    "vertical": "vertical rectangular cavity heated on one side wall, cooled on the other (double window, "
                "enclosure wall); needs height",
    "horizontal_heated_below": "horizontal cavity, hot plate below, cold plate above (unstable)",
    "horizontal_heated_above": "horizontal cavity, hot plate above (stable: pure conduction, Nu = 1)",
}


@calculator(
    id="enclosure_natural_convection",
    title="Natural convection across a gap / enclosed cavity (double glazing, enclosure air gap)",
    description="Heat flux across a fluid layer between two isothermal plates: vertical cavity (Catton and "
                "MacGregor-Emery correlations) or horizontal cavity heated from below (Globe-Dropkin) or above "
                "(conduction). Returns Nu, the effective conductivity Nu*k and the heat flux.",
    inputs=[Input("orientation", description="cavity orientation", choices=_ENC),
            Input("gap", "m", "gap width L between the hot and cold plates", gt=0),
            Input("height", "m", "cavity height H (vertical cavity only)", optional=True, gt=0),
            Input("t_hot", "K", "hot plate temperature"),
            Input("t_cold", "K", "cold plate temperature"),
            _FLUID] + _prop_inputs(["k", "nu", "alpha", "pr", "beta"]) + [
            Input("area", "m^2", "plate area for the total heat rate (optional)", optional=True, gt=0),
            Input("g", "m/s^2", "gravitational acceleration", default=constants.G0, gt=0,
                  default_note="standard gravity g_n = 9.80665 m/s^2 (CGPM 1901, exact)")],
    outputs=[Output("rayleigh", "1", "Rayleigh number based on the gap L"),
             Output("nusselt", "1", "Nusselt number h L / k"),
             Output("k_effective", "W/(m*K)", "effective conductivity Nu * k of the layer"),
             Output("heat_flux", "W/m^2", "heat flux Nu k (T_hot - T_cold)/L"),
             Output("q", "W", "heat rate (0 if area not given)"),
             Output("correlation", "text", "correlation used")],
    formula=["Ra_L = g beta (T1 - T2) L^3/(nu alpha), properties at (T1 + T2)/2",
             "vertical, 2 < H/L < 10: Nu = 0.22 (Pr/(0.2+Pr) Ra)^0.28 (H/L)^(-1/4)",
             "vertical, 1 < H/L < 2: Nu = 0.18 (Pr/(0.2+Pr) Ra)^0.29",
             "vertical, 10 < H/L < 40, 1e4 < Ra < 1e7: Nu = 0.42 Ra^(1/4) Pr^0.012 (H/L)^(-0.3)",
             "vertical, 1 < H/L < 40, 1e6 < Ra < 1e9: Nu = 0.046 Ra^(1/3)",
             "horizontal heated below: Nu = 1 (Ra < 1708); Nu = 0.069 Ra^(1/3) Pr^0.074 (3e5 < Ra < 7e9)",
             "q'' = Nu k (T1 - T2)/L"],
    assumptions=["isothermal plates, adiabatic end walls", "steady laminar/turbulent natural convection",
                 "properties at the mean temperature", "radiation across the gap NOT included"],
    citations=[cite(INC7, "Sec. 9.8, Eqs. 9.46-9.55 (rectangular cavities: Globe-Dropkin Eq. 9.49, Catton "
                          "Eqs. 9.52-9.53, MacGregor-Emery Eqs. 9.54-9.55)"), C_IDEAL_GAS_BETA, C_TABLE_A4],
    constraints=[Constraint("t_hot > t_cold", lambda v: v["t_hot"] > v["t_cold"],
                            fix="t_hot must be the warmer plate")],
    confidence="medium",
    accuracy="+/-20 % typical (empirical cavity correlations)",
    tags=["enclosure", "cavity", "air gap", "double glazing", "window", "natural convection", "rayleigh benard",
          "insulating gap"],
    golden=[
        Golden({"orientation": "horizontal_heated_above", "gap": "10 mm", "t_hot": "310 K", "t_cold": "300 K",
                "fluid": "custom", "k": "0.026 W/(m*K)", "nu": "1.6e-5 m^2/s", "alpha": "2.25e-5 m^2/s",
                "pr": 0.71, "beta": "0.0032787 1/K"},
               {"nusselt": 1.0, "heat_flux": 26.0}, rel_tol=1e-9,
               source="hand: heated from above is stable, Nu = 1; q'' = 0.026*10/0.01 = 26 W/m^2", kind="hand"),
        Golden({"orientation": "horizontal_heated_below", "gap": "0.1 m", "t_hot": "320 K", "t_cold": "300 K",
                "fluid": "custom", "k": "0.027 W/(m*K)", "nu": "1.7e-5 m^2/s", "alpha": "2.4e-5 m^2/s",
                "pr": 0.71, "beta": "0.003225806 1/K"},
               {"rayleigh": 1550703.5, "nusselt": 7.7866704, "heat_flux": 42.04802}, rel_tol=1e-6,
               source="hand (Globe-Dropkin, Eq. 9.49): Ra = 9.80665*0.003225806*20*0.001/(1.7e-5*2.4e-5) = "
                      "1.5507035e6; Nu = 0.069*Ra^(1/3)*0.71^0.074 = 7.78667; q'' = 7.78667*0.027*20/0.1 = 42.048 W/m^2",
               kind="hand"),
        Golden({"orientation": "vertical", "gap": "20 mm", "height": "0.1 m", "t_hot": "320 K", "t_cold": "300 K",
                "fluid": "custom", "k": "0.027 W/(m*K)", "nu": "1.7e-5 m^2/s", "alpha": "2.4e-5 m^2/s",
                "pr": 0.71, "beta": "0.003225806 1/K"},
               {"rayleigh": 12405.628, "nusselt": 1.9218265, "k_effective": 0.051889315}, rel_tol=1e-6,
               source="hand (Catton, Eq. 9.52, H/L = 5): Ra = 12405.63; Pr/(0.2+Pr)*Ra = 0.71/0.91*12405.63 = 9679.12; "
                      "Nu = 0.22*9679.12^0.28*5^-0.25 = 1.92183; k_eff = 1.92183*0.027 = 0.0518893 W/(m*K)",
               kind="hand"),
        Golden({"orientation": "horizontal_heated_below", "gap": "30 mm", "t_hot": "320 K", "t_cold": "300 K",
                "fluid": "custom", "k": "0.027 W/(m*K)", "nu": "1.7e-5 m^2/s", "alpha": "2.4e-5 m^2/s",
                "pr": 0.71, "beta": "0.003225806 1/K"}, raises="RangeError",
               source="hand: Ra = 41869 lies between 1708 and 3e5 where no correlation is implemented -> refused",
               kind="hand"),
    ],
)
def enclosure_natural_convection(orientation, gap, height, t_hot, t_cold, fluid, k, nu, alpha, pr, beta, area, g):
    tm = 0.5 * (t_hot + t_cold)
    p, w = fluid_props(fluid, tm, {"k": k, "nu": nu, "alpha": alpha, "pr": pr, "beta": beta},
                       ("k", "nu", "alpha", "pr", "beta"), t_span=(t_hot, t_cold))
    dt = t_hot - t_cold
    ra = g * p["beta"] * dt * gap ** 3 / (p["nu"] * p["alpha"])
    pr_ = p["pr"]
    if orientation == "horizontal_heated_above":
        nu_l, label = 1.0, "stable layer, pure conduction (Nu = 1)"
    elif orientation == "horizontal_heated_below":
        if ra < 1708.0:
            nu_l, label = 1.0, "Ra < 1708: no convection (Nu = 1), Incropera Sec. 9.8"
        elif 3e5 <= ra <= 7e9:
            nu_l, label = 0.069 * ra ** (1.0 / 3.0) * pr_ ** 0.074, "Globe-Dropkin, Incropera Eq. 9.49"
        else:
            raise RangeError(f"Ra_L = {ra:.4g} is outside the covered ranges (< 1708 or 3e5 .. 7e9)",
                             fix="no correlation is implemented for 1708 < Ra < 3e5 or Ra > 7e9; change the gap or "
                                 "consult a cavity-convection reference")
    else:
        if height is None:
            raise RangeError("a vertical cavity needs its height H", fix="give height")
        ar = height / gap
        if ra < 1e3:
            nu_l, label = 1.0, "Ra < 1e3: conduction regime (Nu = 1)"
        elif 1.0 <= ar < 2.0:
            x = pr_ / (0.2 + pr_) * ra
            if x < 1e3:
                nu_l, label = 1.0, "Ra Pr/(0.2+Pr) < 1e3: conduction regime (Nu = 1)"
            else:
                nu_l, label = 0.18 * x ** 0.29, "Catton, Incropera Eq. 9.53"
        elif 2.0 <= ar <= 10.0:
            check_range("Ra_L", ra, 1e3, 1e10, "Catton correlation, Incropera Eq. 9.52",
                        "check that gap is the plate SPACING L in metres and the temperatures; Ra_L > 1e10 is "
                        "beyond the Catton correlation (reduce the gap or use a reference with turbulent-cavity "
                        "data)")
            nu_l, label = 0.22 * (pr_ / (0.2 + pr_) * ra) ** 0.28 * ar ** -0.25, "Catton, Incropera Eq. 9.52"
        elif 10.0 < ar <= 40.0:
            if 1e4 <= ra <= 1e7:
                nu_l, label = 0.42 * ra ** 0.25 * pr_ ** 0.012 * ar ** -0.3, "MacGregor-Emery, Incropera Eq. 9.54"
            elif 1e6 <= ra <= 1e9:
                nu_l, label = 0.046 * ra ** (1.0 / 3.0), "MacGregor-Emery, Incropera Eq. 9.55"
            else:
                raise RangeError(f"Ra_L = {ra:.4g} outside 1e4 .. 1e9 for a tall cavity (H/L = {ar:.3g})",
                                 fix="not covered by the cited correlations; for 1e3 < Ra < 1e4 the true Nu lies "
                                     "between 1 (pure conduction) and the Eq. 9.54 value at Ra = 1e4 - bound the "
                                     "answer with those two (thermal.composite_wall with k_air gives Nu = 1)")
            if pr_ < 1.0:
                w.append(f"Pr = {pr_:.3g} is slightly below the stated Pr >= 1 range of the MacGregor-Emery "
                         "correlation (commonly applied to air); treat the result as approximate")
        else:
            raise RangeError(f"aspect ratio H/L = {ar:.3g} outside 1 .. 40", fix="cavity correlations cover "
                             "1 <= H/L <= 40")
    flux = nu_l * p["k"] * dt / gap
    if area is None:
        w.append("area not given: q reported as 0")
    return {"rayleigh": ra, "nusselt": nu_l, "k_effective": nu_l * p["k"], "heat_flux": flux,
            "q": flux * (area or 0.0), "correlation": label, "_warnings": w}
