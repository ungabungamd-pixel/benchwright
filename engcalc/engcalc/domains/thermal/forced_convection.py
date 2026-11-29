"""Forced convection correlations: flat plate in parallel flow, cylinder in cross flow (Churchill-Bernstein,
Hilpert), sphere (Whitaker) and internal pipe / duct flow (laminar fully developed, Dittus-Boelter, Gnielinski)."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, InputError, Output, RangeError, calculator, cite, get_table

from ._helpers import (C_FILM, C_TABLE_A4, C_TABLE_A6, CHURCHILL_BERNSTEIN, FLUID_CHOICES, GNIELINSKI, INC7,
                       WHITAKER, check_range, fluid_props)
from .convection import _prop_inputs

_FLUID = Input("fluid", description="fluid for the property lookup", choices=FLUID_CHOICES, default="air",
               default_note="air at 1 atm is the most common case (fans, wind, electronics cooling)")


# =================================================================================================
@calculator(
    id="flat_plate_convection",
    title="Forced convection over a flat plate in parallel flow (laminar / mixed / turbulent)",
    description="Average heat transfer coefficient on an isothermal flat plate in parallel flow: laminar "
                "(Re_L <= Re_c), mixed laminar-turbulent boundary layer (Re_L > Re_c), or turbulent from the leading "
                "edge (tripped). Properties at the film temperature from the air / water tables or custom.",
    inputs=[Input("velocity", "m/s", "free-stream velocity", gt=0),
            Input("length", "m", "plate length in the flow direction", gt=0),
            Input("t_surface", "K", "plate surface temperature"),
            Input("t_fluid", "K", "free-stream fluid temperature"),
            _FLUID] + _prop_inputs(["k", "nu", "pr"]) + [
            Input("width", "m", "plate width across the flow (for the total heat rate)", optional=True, gt=0),
            Input("boundary_layer", description="boundary layer development", choices={
                "natural": "laminar from the leading edge, transition at Re_c (Incropera Eqs. 7.30 / 7.38)",
                "tripped": "turbulent from the leading edge (Incropera Eq. 7.41)"},
                default="natural", default_note="smooth plate, undisturbed leading edge"),
            Input("re_transition", "1", "critical Reynolds number Re_x,c for transition", default=5e5,
                  default_note="Re_x,c = 5e5, the representative value used by Incropera 7e Sec. 7.2", min=1e5,
                  max=3e6)],
    outputs=[Output("reynolds", "1", "Reynolds number Re_L = V L / nu"),
             Output("nusselt", "1", "average Nusselt number Nu_L"),
             Output("h", "W/(m^2*K)", "average convection coefficient"),
             Output("heat_flux", "W/m^2", "average heat flux h (Ts - Tinf)"),
             Output("q", "W", "heat rate h L w (Ts - Tinf) (0 if width not given)"),
             Output("regime", "text", "laminar | mixed | turbulent")],
    formula=["Re_L = V L / nu", "laminar: Nu_L = 0.664 Re_L^(1/2) Pr^(1/3)  (Pr >= 0.6)",
             "mixed: Nu_L = (0.037 Re_L^(4/5) - A) Pr^(1/3), A = 0.037 Re_c^(4/5) - 0.664 Re_c^(1/2) (= 871 for "
             "Re_c = 5e5); 0.6 <= Pr <= 60, Re_L <= 1e8",
             "tripped: Nu_L = 0.037 Re_L^(4/5) Pr^(1/3)", "h = Nu_L k / L"],
    assumptions=["isothermal plate", "steady incompressible flow, zero pressure gradient", "properties at the "
                 "film temperature", "smooth surface"],
    citations=[cite(INC7, "Sec. 7.2.3-7.2.5, Eqs. 7.30 (laminar), 7.38-7.39 (mixed, A from Re_x,c), 7.41 (fully "
                          "turbulent)"), C_FILM, C_TABLE_A4, C_TABLE_A6],
    confidence="medium",
    accuracy="laminar exact for the model; turbulent/mixed +/-15 % typical",
    tags=["flat plate", "forced convection", "boundary layer", "external flow", "fan", "wind", "laminar",
          "turbulent", "plate cooling"],
    golden=[
        Golden({"velocity": "2 m/s", "length": "5 m", "t_surface": "20 degC", "t_fluid": "60 degC", "fluid": "custom",
                "k": "0.1444 W/(m*K)", "nu": "2.485e-4 m^2/s", "pr": 2962, "width": "1 m"},
               {"reynolds": 4.024e4, "nusselt": 1913.0, "h": 55.3, "q": -11060.0}, rel_tol=2e-3,
               source="Cengel & Ghajar 5e Example 7-1 (engine oil at 60 degC over a 20 degC 5 m plate, V = 2 m/s; "
                      "Tf = 40 degC: k = 0.1444, nu = 2.485e-4, Pr = 2962): Re_L = 4.024e4, Nu = 1913, h = 55.3, "
                      "Q = 11,060 W per m width (to the plate)", kind="published"),
        Golden({"velocity": "8 m/s", "length": "6 m", "t_surface": "140 degC", "t_fluid": "20 degC",
                "fluid": "custom", "k": "0.02953 W/(m*K)", "nu": "2.548e-5 m^2/s", "pr": 0.7154},
               {"reynolds": 1.884e6, "nusselt": 2687.0, "h": 13.2, "regime": "mixed"}, rel_tol=3e-3,
               source="Cengel & Ghajar 5e Example 7-2 (air at 83.4 kPa, 8 m/s along a 6 m, 140 degC plate; Tf = 80 "
                      "degC: k = 0.02953, nu = 2.548e-5, Pr = 0.7154): Re_L = 1.884e6, Nu = 2687, h = 13.2",
               kind="published"),
        Golden({"velocity": "5 m/s", "length": "0.5 m", "t_surface": "320 K", "t_fluid": "280 K"},
               {"reynolds": 157331.66, "nusselt": 234.6295, "h": 12.341511, "heat_flux": 493.66046,
                "regime": "laminar"}, rel_tol=1e-6,
               source="hand: air at Tf = 300 K (Table A.4): nu = 15.89e-6, k = 0.0263, Pr = 0.707; Re = 5*0.5/15.89e-6 "
                      "= 157331.7; Nu = 0.664*Re^0.5*0.707^(1/3) = 234.6295; h = 234.6295*0.0263/0.5 = 12.3415; "
                      "q'' = 12.3415*40 = 493.66 W/m^2", kind="hand"),
        Golden({"velocity": "5 m/s", "length": "0.5 m", "t_surface": "320 K", "t_fluid": "280 K",
                "boundary_layer": "tripped"}, {"nusselt": 473.65386, "h": 24.914193, "regime": "turbulent"},
               rel_tol=1e-6,
               source="hand: Nu = 0.037*157331.66^0.8*0.707^(1/3) = 473.6539; h = 473.6539*0.0263/0.5 = 24.9142",
               kind="hand"),
    ],
)
def flat_plate_convection(velocity, length, t_surface, t_fluid, fluid, k, nu, pr, width, boundary_layer,
                          re_transition):
    tf = 0.5 * (t_surface + t_fluid)
    p, w = fluid_props(fluid, tf, {"k": k, "nu": nu, "pr": pr}, ("k", "nu", "pr"))
    re = velocity * length / p["nu"]
    prr = p["pr"]
    check_range("Re_L", re, None, 1e8, "flat-plate correlations validated to Re_L = 1e8", "use a shorter length or "
                "a rough-plate / high-Re method")
    if prr < 0.6:
        raise RangeError(f"Pr = {prr:.3g} < 0.6: liquid-metal range not covered (Incropera Eq. 7.30 needs Pr >= 0.6)",
                         fix="use a liquid-metal flat-plate correlation")
    if boundary_layer == "tripped":
        if prr > 60:
            raise RangeError(f"Pr = {prr:.4g} > 60 (Eq. 7.41 range 0.6-60)",
                             fix="check the Prandtl number (Pr = cp mu / k); for a high-Pr fluid such as oil no "
                                 "turbulent flat-plate correlation is implemented here - use boundary_layer = "
                                 "'natural' if the boundary layer stays laminar (Re_L <= re_transition), or test "
                                 "data")
        nu_l, regime = 0.037 * re ** 0.8 * prr ** (1.0 / 3.0), "turbulent"
    elif re <= re_transition:
        nu_l, regime = 0.664 * re ** 0.5 * prr ** (1.0 / 3.0), "laminar"
    else:
        if prr > 60:
            raise RangeError(f"Pr = {prr:.4g} > 60 (mixed correlation range 0.6-60, Incropera Eq. 7.38)",
                             fix="check the Prandtl number (Pr = cp mu / k); for a high-Pr fluid such as oil with a "
                                 "turbulent part no flat-plate correlation is implemented here - shorten the plate "
                                 "so that Re_L <= re_transition (laminar Eq. 7.30 holds for Pr >= 0.6), or use "
                                 "test data")
        a = 0.037 * re_transition ** 0.8 - 0.664 * re_transition ** 0.5
        nu_l, regime = (0.037 * re ** 0.8 - a) * prr ** (1.0 / 3.0), "mixed"
    h = nu_l * p["k"] / length
    dt = t_surface - t_fluid
    if width is None:
        w.append("width not given: q reported as 0")
    return {"reynolds": re, "nusselt": nu_l, "h": h, "heat_flux": h * dt, "q": h * length * (width or 0.0) * dt,
            "regime": regime, "_warnings": w}


# =================================================================================================
_HILPERT = [(0.4, 4.0, 0.989, 0.330), (4.0, 40.0, 0.911, 0.385), (40.0, 4000.0, 0.683, 0.466),
            (4000.0, 40000.0, 0.193, 0.618), (40000.0, 400000.0, 0.027, 0.805)]


@calculator(
    id="cylinder_crossflow_convection",
    title="Cylinder in cross flow (wire, pipe, pin): Churchill-Bernstein / Hilpert convection",
    description="Average h for a circular cylinder (wire, pipe, pin fin, sensor) in a cross flow. "
                "Churchill-Bernstein covers all Re*Pr >= 0.2; Hilpert uses the tabulated C, m constants. "
                "Properties at the film temperature.",
    inputs=[Input("diameter", "m", "cylinder outer diameter", gt=0),
            Input("velocity", "m/s", "approach velocity", gt=0),
            Input("t_surface", "K", "cylinder surface temperature"),
            Input("t_fluid", "K", "free-stream fluid temperature"),
            _FLUID] + _prop_inputs(["k", "nu", "pr"]) + [
            Input("length", "m", "cylinder length (for the total heat rate)", optional=True, gt=0),
            Input("correlation", description="correlation", choices={
                "churchill_bernstein": "Churchill-Bernstein (Incropera Eq. 7.54), Re Pr >= 0.2",
                "hilpert": "Hilpert, Nu = C Re^m Pr^(1/3) (Incropera Eq. 7.52, Table 7.2), 0.4 <= Re <= 4e5, "
                           "Pr >= 0.7"},
                default="churchill_bernstein", default_note="widest range, recommended by Incropera Sec. 7.4")],
    outputs=[Output("reynolds", "1", "Reynolds number V D / nu"),
             Output("nusselt", "1", "average Nusselt number"),
             Output("h", "W/(m^2*K)", "average convection coefficient"),
             Output("q_per_length", "W/m", "heat rate per unit length h pi D (Ts - Tinf)"),
             Output("q", "W", "heat rate (0 if length not given)")],
    formula=[("Churchill-Bernstein: Nu = 0.3 + 0.62 Re^(1/2) Pr^(1/3)/[1+(0.4/Pr)^(2/3)]^(1/4) "
              "[1 + (Re/282000)^(5/8)]^(4/5)", cite(CHURCHILL_BERNSTEIN, "correlating equation for all Re Pr > 0.2")),
             "Hilpert: Nu = C Re^m Pr^(1/3), (C, m) from Table 7.2 by Re range", "h = Nu k / D"],
    assumptions=["isothermal cylinder", "uniform approach flow normal to the axis", "properties at the film "
                 "temperature", "low free-stream turbulence"],
    citations=[cite(INC7, "Sec. 7.4, Eq. 7.52 and Table 7.2 (Hilpert), Eq. 7.54 (Churchill-Bernstein); "
                          "Example 7.4"), C_FILM, C_TABLE_A4, C_TABLE_A6],
    confidence="medium",
    accuracy="+/-20 % (Incropera Sec. 7.4)",
    tags=["cylinder", "cross flow", "crossflow", "wire", "pipe", "pin", "churchill bernstein", "hilpert", "fan",
          "forced convection", "hot wire"],
    golden=[
        Golden({"diameter": "12.7 mm", "velocity": "10 m/s", "t_surface": "128.4 degC", "t_fluid": "26.2 degC",
                "fluid": "custom", "k": "0.030 W/(m*K)", "nu": "20.92e-6 m^2/s", "pr": 0.700},
               {"reynolds": 6071.0, "nusselt": 40.6, "h": 96.0}, rel_tol=2e-3,
               source="Incropera 7e Example 7.4 (12.7 mm cylinder, air at 10 m/s, 26.2 degC, Ts = 128.4 degC; "
                      "Tf ~ 350 K: nu = 20.92e-6, k = 0.030, Pr = 0.700): Re_D = 6071, Churchill-Bernstein "
                      "Nu_D = 40.6, h = 96.0 W/(m^2*K)", kind="published"),
        Golden({"diameter": "12.7 mm", "velocity": "10 m/s", "t_surface": "128.4 degC", "t_fluid": "26.2 degC",
                "fluid": "custom", "k": "0.030 W/(m*K)", "nu": "20.92e-6 m^2/s", "pr": 0.700,
                "correlation": "hilpert"},
               {"nusselt": 37.322171, "h": 88.16261}, rel_tol=1e-6,
               source="hand (Hilpert, 4000 < Re = 6070.75 < 40000: C = 0.193, m = 0.618): Nu = "
                      "0.193*6070.75^0.618*0.700^(1/3) = 37.32217; h = 37.32217*0.030/0.0127 = 88.1626", kind="hand"),
        Golden({"diameter": "1 mm", "velocity": "1 m/s", "t_surface": "320 K", "t_fluid": "280 K",
                "correlation": "hilpert"},
               {"reynolds": 62.932662, "nusselt": 4.1927932, "h": 110.27046}, rel_tol=1e-6,
               source="hand: air at Tf = 300 K (Table A.4): nu = 15.89e-6, k = 0.0263, Pr = 0.707; Re = 1*0.001/15.89e-6 "
                      "= 62.93266 (40-4000: C = 0.683, m = 0.466); Nu = 0.683*62.93266^0.466*0.707^(1/3) = 4.19279; "
                      "h = 4.19279*0.0263/0.001 = 110.270", kind="hand"),
    ],
)
def cylinder_crossflow_convection(diameter, velocity, t_surface, t_fluid, fluid, k, nu, pr, length, correlation):
    tf = 0.5 * (t_surface + t_fluid)
    p, w = fluid_props(fluid, tf, {"k": k, "nu": nu, "pr": pr}, ("k", "nu", "pr"))
    re, prr = velocity * diameter / p["nu"], p["pr"]
    if correlation == "churchill_bernstein":
        check_range("Re*Pr", re * prr, 0.2, None, "Churchill-Bernstein requires Re Pr >= 0.2",
                    "below this the flow is creeping: use a natural-convection or conduction estimate")
        nu_d = 0.3 + 0.62 * re ** 0.5 * prr ** (1.0 / 3.0) / (1.0 + (0.4 / prr) ** (2.0 / 3.0)) ** 0.25 * \
            (1.0 + (re / 282000.0) ** 0.625) ** 0.8
    else:
        check_range("Re_D", re, 0.4, 4e5, "Hilpert Table 7.2 range", "use correlation = churchill_bernstein")
        if prr < 0.6:
            raise RangeError(f"Pr = {prr:.3g} is far below the Hilpert range Pr >~ 0.7 (gases included)",
                             fix="use correlation = churchill_bernstein")
        c, m = next((c, m) for lo, hi, c, m in _HILPERT if lo <= re <= hi)
        nu_d = c * re ** m * prr ** (1.0 / 3.0)
    h = nu_d * p["k"] / diameter
    qp = h * math.pi * diameter * (t_surface - t_fluid)
    if length is None:
        w.append("length not given: q reported as 0")
    return {"reynolds": re, "nusselt": nu_d, "h": h, "q_per_length": qp, "q": qp * (length or 0.0),
            "_warnings": w}


# =================================================================================================
@calculator(
    id="sphere_forced_convection",
    title="Forced convection from a sphere (Whitaker correlation)",
    description="Average h for a sphere in a uniform flow (ball bearings, droplets, pellets, spherical sensors). "
                "Fluid properties at the free-stream temperature, viscosity ratio mu/mu_s with mu_s at the "
                "surface temperature.",
    inputs=[Input("diameter", "m", "sphere diameter", gt=0),
            Input("velocity", "m/s", "free-stream velocity", gt=0),
            Input("t_surface", "K", "sphere surface temperature"),
            Input("t_fluid", "K", "free-stream fluid temperature"),
            _FLUID] + _prop_inputs(["k", "nu", "pr"]) + [
            Input("mu_ratio", "1", "viscosity ratio mu(T_inf)/mu(T_s) (fluid = custom only; default 1)",
                  optional=True, gt=0)],
    outputs=[Output("reynolds", "1", "Reynolds number V D / nu"),
             Output("nusselt", "1", "average Nusselt number"),
             Output("h", "W/(m^2*K)", "average convection coefficient"),
             Output("q", "W", "heat rate h pi D^2 (Ts - Tinf)")],
    formula=[("Nu = 2 + (0.4 Re^(1/2) + 0.06 Re^(2/3)) Pr^0.4 (mu/mu_s)^(1/4)",
              cite(WHITAKER, "single-sphere correlation")),
             "h = Nu k / D, q = h pi D^2 (Ts - Tinf)"],
    assumptions=["isothermal sphere", "properties at T_inf, mu_s at T_s",
                 "0.71 <= Pr <= 380, 3.5 <= Re <= 7.6e4, 1 <= mu/mu_s <= 3.2 (Incropera Eq. 7.56)"],
    citations=[cite(INC7, "Sec. 7.5, Eq. 7.56 (Whitaker)"), C_TABLE_A4, C_TABLE_A6],
    confidence="medium",
    accuracy="+/-30 % (Incropera Sec. 7.5)",
    tags=["sphere", "ball", "droplet", "pellet", "forced convection", "whitaker", "particle"],
    golden=[
        Golden({"diameter": "10 mm", "velocity": "10 m/s", "t_surface": "75 degC", "t_fluid": "25 degC",
                "fluid": "custom", "k": "0.0261 W/(m*K)", "nu": "15.71e-6 m^2/s", "pr": 0.71},
               {"reynolds": 6365.3724, "nusselt": 47.797114, "h": 124.75047}, rel_tol=1e-6,
               source="hand: Re = 10*0.01/15.71e-6 = 6365.372; Nu = 2 + (0.4*6365.372^0.5 + 0.06*6365.372^(2/3))*"
                      "0.71^0.4*1^0.25 = 47.79711; h = 47.79711*0.0261/0.01 = 124.750", kind="hand"),
        Golden({"diameter": "10 mm", "velocity": "10 m/s", "t_surface": "75 degC", "t_fluid": "25 degC",
                "fluid": "custom", "k": "0.0261 W/(m*K)", "nu": "15.71e-6 m^2/s", "pr": 0.71,
                "mu_ratio": 0.92821},
               {"nusselt": 46.952066, "h": 122.54490}, rel_tol=1e-5,
               source="hand: with mu/mu_s = 183.6/197.8 = 0.92821 (air 298 K / 328 K): Nu = 2 + 52.52122*0.871974*"
                      "0.92821^0.25 = 46.95207; h = 46.95207*0.0261/0.01 = 122.545", kind="hand"),
    ],
)
def sphere_forced_convection(diameter, velocity, t_surface, t_fluid, fluid, k, nu, pr, mu_ratio):
    if fluid == "custom":
        p, w = fluid_props(fluid, t_fluid, {"k": k, "nu": nu, "pr": pr}, ("k", "nu", "pr"))
        if mu_ratio is None:
            mu_ratio = 1.0
            w.append("mu_ratio not given: (mu/mu_s)^(1/4) taken as 1")
    else:
        if mu_ratio is not None:
            raise InputError("mu_ratio is computed from the property table when fluid is air or water",
                             fix="omit mu_ratio, or use fluid = custom", field="mu_ratio")
        p, w = fluid_props(fluid, t_fluid, {}, ("k", "nu", "pr", "mu"))
        ps, _ = fluid_props(fluid, t_surface, {}, ("mu",))
        mu_ratio = p["mu"] / ps["mu"]
        w.append(f"mu/mu_s = {mu_ratio:.4f} from the property table at T_inf and T_s")
    re, prr = velocity * diameter / p["nu"], p["pr"]
    check_range("Re_D", re, 3.5, 7.6e4, "Whitaker range, Incropera Eq. 7.56",
                "check diameter (m), velocity and the fluid; Re_D = V D / nu must be 3.5 .. 7.6e4 for this "
                "correlation (no other sphere correlation is implemented; use test data outside it)")
    check_range("Pr", prr, 0.6, 380.0, "Whitaker range 0.71-380 (gases down to 0.6 accepted with a warning)",
                "check the Prandtl number (Pr = cp mu / k); liquid metals (Pr << 1) and very viscous oils (Pr > "
                "380) are outside the Whitaker correlation (no alternative is implemented)")
    if prr < 0.71:
        w.append(f"Pr = {prr:.3f} is slightly below Whitaker's stated 0.71 (typical for air): small extrapolation")
    check_range("mu/mu_s", mu_ratio, 0.5, 3.2, "Whitaker range 1.0-3.2 (values to 0.5 accepted with a warning)",
                "check mu_ratio = mu(T_fluid)/mu(T_surface); a ratio outside 0.5 .. 3.2 means a very large "
                "surface-to-fluid temperature difference - reduce it or use test data")
    if mu_ratio < 1.0:
        w.append(f"mu/mu_s = {mu_ratio:.3f} < 1 (heated sphere in a gas) is below the stated 1.0-3.2 range")
    nu_d = 2.0 + (0.4 * re ** 0.5 + 0.06 * re ** (2.0 / 3.0)) * prr ** 0.4 * mu_ratio ** 0.25
    h = nu_d * p["k"] / diameter
    return {"reynolds": re, "nusselt": nu_d, "h": h, "q": h * math.pi * diameter ** 2 * (t_surface - t_fluid),
            "_warnings": w}


# =================================================================================================
_METHODS = {
    "auto": "laminar fully developed below Re = 2300, Gnielinski for 3000 <= Re <= 5e6 (2300-3000 refused)",
    "laminar_uniform_temperature": "fully developed laminar, uniform wall temperature (Table 8.1)",
    "laminar_uniform_flux": "fully developed laminar, uniform wall heat flux (Table 8.1)",
    "dittus_boelter": "Dittus-Boelter, Re >= 1e4, 0.6 <= Pr <= 160 (Eq. 8.60)",
    "gnielinski": "Gnielinski with the Petukhov friction factor, 3000 <= Re <= 5e6, 0.5 <= Pr <= 2000 (Eq. 8.62)",
}


@calculator(
    id="internal_flow_convection",
    title="Pipe / duct flow convection: laminar, Dittus-Boelter, Gnielinski (h, Nu, f)",
    description="Heat transfer coefficient for fully developed flow inside a tube or duct (water cooling loops, "
                "cold plates, air ducts). Laminar Nu from table thermal.duct_laminar_nusselt (circular and "
                "noncircular sections via the hydraulic diameter), turbulent from Dittus-Boelter or Gnielinski.",
    inputs=[Input("diameter", "m", "tube inner diameter or hydraulic diameter D_h = 4 A_c / P", gt=0),
            Input("velocity", "m/s", "mean velocity (omit if volumetric_flow is given)", optional=True, gt=0),
            Input("volumetric_flow", "m^3/s", "volumetric flow rate in a CIRCULAR tube (omit if velocity is given)",
                  optional=True, gt=0),
            Input("t_bulk", "K", "mean (bulk) fluid temperature for the properties"),
            _FLUID] + _prop_inputs(["k", "nu", "pr"]) + [
            Input("method", description="correlation", choices=_METHODS, default="auto",
                  default_note="regime chosen from Re"),
            Input("heating", "bool", "true if the fluid is being heated (Dittus-Boelter exponent n = 0.4), false "
                                     "if cooled (n = 0.3)", default=True,
                  default_note="fluid heated by the wall (typical cooling-loop case)"),
            Input("cross_section", description="duct cross section for laminar flow (row of "
                                               "thermal.duct_laminar_nusselt)", table="thermal.duct_laminar_nusselt",
                  default="circle", default_note="circular tube")],
    outputs=[Output("reynolds", "1", "Reynolds number V D / nu"),
             Output("nusselt", "1", "Nusselt number"),
             Output("h", "W/(m^2*K)", "convection coefficient"),
             Output("friction_factor", "1", "Darcy friction factor (64/Re-type laminar value or Petukhov)"),
             Output("velocity_used", "m/s", "mean velocity"),
             Output("method_used", "text", "correlation applied")],
    formula=["Re = V D / nu; laminar: Nu from Table 8.1, f = (f Re)/Re",
             "Dittus-Boelter: Nu = 0.023 Re^(4/5) Pr^n, n = 0.4 heating / 0.3 cooling",
             "Petukhov: f = (0.790 ln Re - 1.64)^-2",
             ("Gnielinski: Nu = (f/8)(Re - 1000) Pr / (1 + 12.7 (f/8)^(1/2) (Pr^(2/3) - 1))",
              cite(GNIELINSKI, "turbulent/transitional tube-flow correlation with the Petukhov friction factor")),
             "h = Nu k / D"],
    assumptions=["fully developed flow (L/D > ~10 turbulent, much longer for laminar: entry-region enhancement "
                 "ignored)", "smooth tube", "properties at the bulk mean temperature",
                 "moderate wall-to-fluid temperature difference"],
    citations=[cite(INC7, "Sec. 8.4 (Eqs. 8.53, 8.55 laminar), Sec. 8.5 (Eq. 8.60 Dittus-Boelter, Eq. 8.62 "
                          "Gnielinski, Eq. 8.21 Petukhov friction factor), Sec. 8.6 Table 8.1"),
               C_TABLE_A4, C_TABLE_A6],
    constraints=[Constraint.exactly(1, ["velocity", "volumetric_flow"],
                                    fix="give the mean velocity or the volumetric flow rate")],
    confidence="medium",
    accuracy="Dittus-Boelter +/-25 %, Gnielinski +/-10 % (Incropera Sec. 8.5)",
    tags=["pipe flow", "tube", "duct", "internal flow", "dittus boelter", "gnielinski", "water cooling",
          "cold plate", "laminar", "turbulent", "heat transfer coefficient", "coolant"],
    golden=[
        Golden({"diameter": "3 cm", "velocity": "0.236 m/s", "t_bulk": "40 degC", "fluid": "custom",
                "k": "0.631 W/(m*K)", "nu": "0.658e-6 m^2/s", "pr": 4.32, "method": "dittus_boelter"},
               {"reynolds": 10760.0, "nusselt": 69.4, "h": 1460.0}, rel_tol=2e-3,
               source="Cengel & Ghajar 5e Ch. 8 example 'Heating of Water by Resistance Heaters in a Tube' (water "
                      "15 -> 65 degC, D = 3 cm, V = 0.236 m/s; Tb = 40 degC: k = 0.631, nu = 0.658e-6, Pr = 4.32): "
                      "Re = 10,760, Nu = 69.4, h = 1460 W/(m^2*K)", kind="published"),
        Golden({"diameter": "20 mm", "velocity": "2.5 m/s", "t_bulk": "300 K", "fluid": "custom",
                "k": "0.6 W/(m*K)", "nu": "1e-6 m^2/s", "pr": 5.0},
               {"reynolds": 50000.0, "friction_factor": 0.020957647, "nusselt": 285.17328, "h": 8555.1984,
                "method_used": "gnielinski"}, rel_tol=1e-6,
               source="hand: Re = 2.5*0.02/1e-6 = 5e4; f = (0.790 ln 5e4 - 1.64)^-2 = 0.0209576; Nu = (f/8)(5e4 - "
                      "1000)*5/(1 + 12.7 (f/8)^0.5 (5^(2/3) - 1)) = 285.1733; h = 285.1733*0.6/0.02 = 8555.20",
               kind="hand"),
        Golden({"diameter": "20 mm", "velocity": "0.05 m/s", "t_bulk": "300 K", "fluid": "custom",
                "k": "0.6 W/(m*K)", "nu": "1e-6 m^2/s", "pr": 5.0},
               {"reynolds": 1000.0, "nusselt": 3.66, "h": 109.8, "friction_factor": 0.064}, rel_tol=1e-9,
               source="hand: Re = 0.05*0.02/1e-6 = 1000 (laminar, uniform Ts default): Nu = 3.66 (Incropera Table 8.1),"
                      " h = 3.66*0.6/0.02 = 109.8; f = 64/1000 = 0.064", kind="hand"),
        Golden({"diameter": "20 mm", "velocity": "0.05 m/s", "t_bulk": "300 K", "fluid": "custom",
                "k": "0.6 W/(m*K)", "nu": "1e-6 m^2/s", "pr": 5.0, "method": "laminar_uniform_flux"},
               {"nusselt": 4.36, "h": 130.8}, rel_tol=1e-9,
               source="hand: Nu = 4.36 (Table 8.1, uniform q''), h = 4.36*0.6/0.02 = 130.8", kind="hand"),
        Golden({"diameter": "20 mm", "velocity": "0.13 m/s", "t_bulk": "300 K", "fluid": "custom",
                "k": "0.6 W/(m*K)", "nu": "1e-6 m^2/s", "pr": 5.0}, raises="RangeError",
               source="Re = 2600 is transitional (2300-3000) -> refused in auto mode", kind="hand"),
    ],
)
def internal_flow_convection(diameter, velocity, volumetric_flow, t_bulk, fluid, k, nu, pr, method, heating,
                             cross_section):
    p, w = fluid_props(fluid, t_bulk, {"k": k, "nu": nu, "pr": pr}, ("k", "nu", "pr"))
    if velocity is None:
        if cross_section != "circle":
            raise InputError("volumetric_flow can only be converted to velocity for a circular tube",
                             fix="give the mean velocity for a noncircular duct", field="volumetric_flow")
        velocity = volumetric_flow / (math.pi * diameter ** 2 / 4.0)
    re, prr = velocity * diameter / p["nu"], p["pr"]
    m = method
    if m == "auto":
        if re < 2300:
            m = "laminar_uniform_temperature"
            w.append("auto: laminar (Re < 2300), uniform wall temperature assumed; use method = "
                     "laminar_uniform_flux for an electrically heated / constant-flux wall")
        elif re < 3000:
            raise RangeError(f"Re = {re:.0f} is in the transition range 2300-3000 where no correlation is reliable",
                             fix="change the flow rate, or pick a method explicitly knowing it is uncertain")
        else:
            m = "gnielinski"
    if m.startswith("laminar"):
        if re >= 2300:
            raise RangeError(f"Re = {re:.0f} >= 2300: not laminar", fix="use method = auto or a turbulent method")
        row = get_table("thermal.duct_laminar_nusselt").lookup(
            {"cross_section": cross_section}, None, ["nu_uniform_temp", "nu_uniform_flux", "f_re"])["values"]
        nu_d = row["nu_uniform_temp" if m == "laminar_uniform_temperature" else "nu_uniform_flux"]["value"]
        f = row["f_re"]["value"] / re
    elif m == "dittus_boelter":
        check_range("Re_D", re, 1e4, None, "Dittus-Boelter needs Re >= 1e4", "use method = gnielinski")
        check_range("Pr", prr, 0.6, 160.0, "Dittus-Boelter range", "use method = gnielinski")
        nu_d = 0.023 * re ** 0.8 * prr ** (0.4 if heating else 0.3)
        f = (0.790 * math.log(re) - 1.64) ** -2
    else:
        check_range("Re_D", re, 3000.0, 5e6, "Gnielinski range",
                    "for Re_D < 2300 use method = laminar_uniform_temperature or laminar_uniform_flux (2300-3000 is "
                    "transitional and not covered); Re_D > 5e6 is beyond the correlation (check diameter and "
                    "velocity units)")
        check_range("Pr", prr, 0.5, 2000.0, "Gnielinski range",
                    "check the Prandtl number (Pr = cp mu / k); liquid metals (Pr < 0.5) and Pr > 2000 are not "
                    "covered by any turbulent tube correlation implemented here")
        f = (0.790 * math.log(re) - 1.64) ** -2
        nu_d = (f / 8.0) * (re - 1000.0) * prr / (1.0 + 12.7 * (f / 8.0) ** 0.5 * (prr ** (2.0 / 3.0) - 1.0))
    return {"reynolds": re, "nusselt": nu_d, "h": nu_d * p["k"] / diameter, "friction_factor": f,
            "velocity_used": velocity, "method_used": m, "_warnings": w}
