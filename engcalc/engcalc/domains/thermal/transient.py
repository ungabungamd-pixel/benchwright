"""Transient conduction: lumped capacitance (with optional heat input), Biot number, semi-infinite solid (surface
temperature / flux / convection) and the one-term series solution for plane walls, long cylinders and spheres."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, InputError, Output, RangeError, calculator, cite

from ._helpers import INC7, DLMF, bessel_j, bisect, solid_props

C_LUMPED = cite(INC7, "Sec. 5.1-5.2, Eqs. 5.5-5.7 (lumped capacitance, tau = rho V c/(h As)), Eq. 5.10 (Bi = h Lc/k "
                      "< 0.1, Lc = V/As); Sec. 5.3 (general lumped analysis with heat input); Example 5.1")
C_SEMI = cite(INC7, "Sec. 5.7, Eqs. 5.57-5.60 (semi-infinite solid: constant surface temperature, constant surface "
                    "heat flux, surface convection)")
C_ONE_TERM = cite(INC7, "Sec. 5.5-5.6: Eqs. 5.43-5.44 and 5.46 (plane wall), Eqs. 5.52 and 5.54 (cylinder), Eqs. "
                        "5.53 and 5.55 (sphere); eigenvalue equations 5.39c / Table 5.1; valid Fo > 0.2")
C_ERF = cite(DLMF, "Sec. 7.2 (error function erf, erfc) and Eq. 7.12.1 (asymptotic expansion of erfc)",
             url="https://dlmf.nist.gov/7.2")

_SHAPES = {"custom": "give volume and area directly",
           "sphere": "sphere: give diameter",
           "cylinder": "solid cylinder, all surfaces exposed: give diameter and length",
           "long_cylinder": "long cylinder, ends neglected: give diameter (and length for V and A)",
           "plate": "plate cooled on both faces, edges neglected: give thickness and face area (area of ONE face)",
           "cube": "cube: give side (as length)"}


def _geometry(shape, volume, area, diameter, length, thickness):
    def need(**kw):
        miss = [k for k, v in kw.items() if v is None]
        if miss:
            raise InputError(f"shape {shape!r} needs {', '.join(miss)}", fix=_SHAPES[shape], field=miss[0])
    if shape == "custom":
        need(volume=volume, area=area)
        return volume, area
    if shape == "sphere":
        need(diameter=diameter)
        return math.pi * diameter ** 3 / 6.0, math.pi * diameter ** 2
    if shape in ("cylinder", "long_cylinder"):
        need(diameter=diameter, length=length)
        v = math.pi * diameter ** 2 / 4.0 * length
        a = math.pi * diameter * length + (2.0 * math.pi * diameter ** 2 / 4.0 if shape == "cylinder" else 0.0)
        return v, a
    if shape == "plate":
        need(thickness=thickness, area=area)
        return area * thickness, 2.0 * area
    need(length=length)
    return length ** 3, 6.0 * length ** 2


# =================================================================================================
@calculator(
    id="lumped_capacitance",
    title="Lumped-capacitance heating/cooling: temperature vs time or time to reach a temperature",
    description="Transient temperature of a body with negligible internal gradients (Bi < 0.1) exposed to a fluid "
                "at T_inf with coefficient h, optionally with constant internal heat input (electronics warm-up, "
                "quenching, sensor response time). Give time to get the temperature, or t_target to get the time. "
                "Geometry by shape (sphere, cylinder, plate, cube) or explicit volume/area; properties by "
                "material or explicit density/cp.",
    inputs=[Input("h", "W/(m^2*K)", "convection (+ radiation) coefficient", gt=0),
            Input("t_initial", "K", "initial uniform temperature"),
            Input("t_fluid", "K", "fluid / ambient temperature T_inf"),
            Input("time", "s", "elapsed time (omit to solve for the time to reach t_target)", optional=True, min=0),
            Input("t_target", "K", "target temperature (omit to compute T at 'time')", optional=True),
            Input("shape", description="body shape", choices=_SHAPES, default="custom",
                  default_note="volume and area given directly"),
            Input("volume", "m^3", "body volume (shape = custom)", optional=True, gt=0),
            Input("area", "m^2", "exposed surface area (custom) or ONE face area (plate)", optional=True, gt=0),
            Input("diameter", "m", "diameter (sphere, cylinder)", optional=True, gt=0),
            Input("length", "m", "cylinder length or cube side", optional=True, gt=0),
            Input("thickness", "m", "plate thickness", optional=True, gt=0),
            Input("material", description="material from table thermal.solids (gives density, cp, k)",
                  table="thermal.solids", optional=True),
            Input("density", "kg/m^3", "density (omit if material is given)", optional=True, gt=0),
            Input("cp", "J/(kg*K)", "specific heat (omit if material is given)", optional=True, gt=0),
            Input("k", "W/(m*K)", "solid conductivity for the Biot check (optional; from material if given)",
                  optional=True, gt=0),
            Input("heat_input", "W", "constant internal heat input (default 0)", default=0.0, min=0,
                  default_note="no internal heat generation")],
    outputs=[Output("temperature", "K", "body temperature at 'time' (or t_target when solving for time)"),
             Output("time_out", "s", "time (given, or solved for t_target)"),
             Output("time_constant", "s", "thermal time constant tau = rho V cp/(h A)"),
             Output("t_steady", "K", "steady-state temperature T_inf + P/(h A)"),
             Output("mass", "kg", "body mass rho V"),
             Output("biot_check", "text", "Biot number h (V/A)/k and whether the lumped model is valid")],
    formula=["tau = rho V cp / (h A)", "T_ss = T_inf + P / (h A)",
             "T(t) = T_ss + (T_i - T_ss) exp(-t / tau)", "t = tau ln((T_i - T_ss)/(T_target - T_ss))",
             "Bi = h (V/A) / k < 0.1"],
    assumptions=["uniform body temperature (Bi < 0.1)", "constant h, rho, cp", "constant ambient temperature",
                 "radiation linearized into h if relevant"],
    citations=[C_LUMPED],
    constraints=[Constraint.exactly(1, ["time", "t_target"], fix="give time (to get T) or t_target (to get t)"),
                 Constraint("give material, or density and cp",
                            lambda v: (v["material"] is not None) != (v["density"] is not None
                                                                      and v["cp"] is not None),
                            fix="give material, or both density and cp (not both)")],
    confidence="high",
    tags=["lumped capacitance", "transient", "time constant", "cooling time", "heating time", "quench",
          "thermocouple response", "warm up", "newtonian cooling", "biot"],
    golden=[
        Golden({"h": "400 W/(m^2*K)", "t_initial": "25 degC", "t_fluid": "200 degC", "t_target": "199 degC",
                "shape": "sphere", "diameter": "0.706 mm", "density": "8500 kg/m^3", "cp": "400 J/(kg*K)",
                "k": "20 W/(m*K)"},
               {"time_constant": 1.0, "time_out": 5.2}, rel_tol=1e-2,
               source="Incropera 7e Example 5.1 (thermocouple junction, D = 0.706 mm, rho = 8500, c = 400, k = 20, "
                      "h = 400, 25 -> 199 degC in a 200 degC gas): tau = 1 s, t = 5.2 s, Bi = 2.35e-3 << 0.1",
               kind="published"),
        Golden({"h": "10 W/(m^2*K)", "t_initial": "300 K", "t_fluid": "300 K", "time": "900 s", "shape": "custom",
                "volume": "1e-4 m^3", "area": "0.01 m^2", "density": "1000 kg/m^3", "cp": "900 J/(kg*K)",
                "heat_input": "10 W"},
               {"time_constant": 900.0, "t_steady": 400.0, "temperature": 363.21206, "mass": 0.1}, rel_tol=1e-7,
               source="hand: m = 1000*1e-4 = 0.1 kg; tau = 0.1*900/(10*0.01) = 900 s; T_ss = 300 + 10/(10*0.01) = "
                      "400 K; T(900 s) = 400 + (300 - 400) e^-1 = 363.21206 K", kind="hand"),
        Golden({"h": "50 W/(m^2*K)", "t_initial": "500 K", "t_fluid": "300 K", "time": "60 s", "shape": "plate",
                "thickness": "2 mm", "area": "0.1 m^2", "material": "aluminum_pure"},
               {"time_constant": 48.79812, "temperature": 358.48450}, rel_tol=1e-6,
               source="hand: Al (Incropera Table A.1) rho = 2702, cp = 903; plate V/A = 0.002/2 = 0.001 m; tau = "
                      "2702*903*0.001/50 = 48.79812 s; T = 300 + 200*exp(-60/48.79812) = 300 + 200*0.2924225 = "
                      "358.48450 K", kind="hand"),
    ],
)
def lumped_capacitance(h, t_initial, t_fluid, time, t_target, shape, volume, area, diameter, length, thickness,
                       material, density, cp, k, heat_input):
    v, a = _geometry(shape, volume, area, diameter, length, thickness)
    w = []
    if material is not None:
        props = solid_props(material)
        density, cp = props["rho"], props["cp"]
        if k is None:
            k = props["k"]
        w.append(f"{material}: rho = {density:g}, cp = {cp:g}, k = {props['k']:g} (table thermal.solids)")
    mass = density * v
    tau = mass * cp / (h * a)
    t_ss = t_fluid + heat_input / (h * a)
    if time is not None:
        temp = t_ss + (t_initial - t_ss) * math.exp(-time / tau)
        tt = time
    else:
        num, den = t_initial - t_ss, t_target - t_ss
        if den == 0 or num / den <= 0 or abs(den) > abs(num):
            raise RangeError(f"t_target = {t_target:.4g} K is not reached: the body moves from {t_initial:.4g} K "
                             f"towards {t_ss:.4g} K", fix="choose a target between the initial and the steady-state "
                                                         "temperature")
        tt = tau * math.log(num / den)
        temp = t_target
    if k is not None:
        bi = h * (v / a) / k
        txt = f"Bi = {bi:.3g} ({'< 0.1: lumped model valid' if bi < 0.1 else '>= 0.1: lumped model NOT valid'})"
        if bi >= 0.1:
            w.append(f"Bi = {bi:.3g} >= 0.1: internal gradients matter; use transient_one_term instead")
    else:
        txt = "not checked: give k or material"
        w.append("Biot number not checked (no k): the lumped model needs Bi = h (V/A)/k < 0.1")
    return {"temperature": temp, "time_out": tt, "time_constant": tau, "t_steady": t_ss, "mass": mass,
            "biot_check": txt, "_warnings": w}


# =================================================================================================
@calculator(
    id="biot_number",
    title="Biot number Bi = h Lc / k (lumped-capacitance validity check)",
    description="Ratio of internal conduction to surface convection resistance. Lumped analysis is valid for "
                "Bi < 0.1 with Lc = V/As (Incropera Eq. 5.10).",
    inputs=[Input("h", "W/(m^2*K)", "surface convection coefficient", gt=0),
            Input("length_c", "m", "characteristic length Lc = V/As (sphere D/6, long cylinder D/4, plate L/2)", gt=0),
            Input("k", "W/(m*K)", "thermal conductivity of the SOLID", gt=0)],
    outputs=[Output("biot", "1", "Biot number"),
             Output("lumped_valid", "bool", "true if Bi < 0.1")],
    formula=["Bi = h Lc / k_solid", "lumped valid if Bi < 0.1"],
    assumptions=["k of the solid body, h of the surrounding fluid"],
    citations=[C_LUMPED],
    confidence="high",
    tags=["biot", "lumped", "transient", "dimensionless"],
    golden=[
        Golden({"h": "400 W/(m^2*K)", "length_c": "0.11767 mm", "k": "20 W/(m*K)"}, {"biot": 2.35e-3,
                                                                                    "lumped_valid": True},
               rel_tol=2e-3,
               source="Incropera 7e Example 5.1: Bi = h (D/6)/k = 400*(0.706e-3/6)/20 = 2.35e-3", kind="published"),
        Golden({"h": "50 W/(m^2*K)", "length_c": "10 mm", "k": "0.5 W/(m*K)"}, {"biot": 1.0, "lumped_valid": False},
               rel_tol=1e-12, source="hand: Bi = 50*0.01/0.5 = 1.0 (>= 0.1, not lumped)", kind="hand"),
    ],
)
def biot_number(h, length_c, k):
    bi = h * length_c / k
    return {"biot": bi, "lumped_valid": bi < 0.1}


# =================================================================================================
def erfcx(x: float) -> float:
    """exp(x^2) erfc(x) for x >= 0 without overflow: direct for x < 5, asymptotic series (DLMF 7.12.1) above."""
    if x < 5.0:
        return math.exp(x * x) * math.erfc(x)
    s, term = 1.0, 1.0
    for m in range(1, 12):
        term *= -(2 * m - 1) / (2.0 * x * x)
        s += term
    return s / (x * math.sqrt(math.pi))


_SEMI_CASES = {"surface_temperature": "surface suddenly held at t_surface (Incropera Eq. 5.57-5.58)",
               "surface_heat_flux": "constant heat flux into the surface (Incropera Eq. 5.59)",
               "surface_convection": "surface exposed to fluid at t_fluid with coefficient h (Incropera Eq. 5.60)"}


@calculator(
    id="semi_infinite_solid",
    title="Semi-infinite solid transient: temperature at depth, surface flux, depth of a temperature",
    description="Transient conduction into a thick body (soil, thick plate at short times, skin, brake disc "
                "surface) after a sudden change at the surface: fixed surface temperature, constant surface heat "
                "flux, or convection. Give x to get T(x, t), or t_target to get the depth at which that temperature "
                "is reached (e.g. frost depth for burying pipes).",
    inputs=[Input("case", description="surface condition", choices=_SEMI_CASES),
            Input("alpha", "m^2/s", "thermal diffusivity of the solid (k/(rho cp))", gt=0),
            Input("t_initial", "K", "initial uniform temperature of the solid"),
            Input("time", "s", "time since the surface change", gt=0),
            Input("x", "m", "depth below the surface (omit to solve for the depth of t_target)", optional=True, min=0),
            Input("t_target", "K", "temperature whose depth is wanted (omit if x is given)", optional=True),
            Input("k", "W/(m*K)", "thermal conductivity (needed for heat flux / convection cases and surface flux)",
                  optional=True, gt=0),
            Input("t_surface", "K", "imposed surface temperature (surface_temperature case)", optional=True),
            Input("heat_flux", "W/m^2", "imposed surface heat flux (surface_heat_flux case)", optional=True),
            Input("h", "W/(m^2*K)", "surface convection coefficient (surface_convection case)", optional=True, gt=0),
            Input("t_fluid", "K", "fluid temperature (surface_convection case)", optional=True)],
    outputs=[Output("temperature", "K", "temperature at depth x (or t_target)"),
             Output("depth", "m", "depth x (given or solved)"),
             Output("surface_temperature", "K", "surface temperature at 'time'"),
             Output("surface_heat_flux", "W/m^2", "heat flux into the surface at 'time' (0 if k not given in case 1)"),
             Output("penetration_depth", "m", "thermal penetration scale 2 sqrt(alpha t)")],
    formula=["eta = x / (2 sqrt(alpha t))",
             "1: (T - Ts)/(Ti - Ts) = erf(eta); q''s = k (Ts - Ti)/sqrt(pi alpha t)",
             "2: T - Ti = (2 q'' sqrt(alpha t/pi)/k) exp(-eta^2) - (q'' x/k) erfc(eta)",
             "3: (T - Ti)/(Tinf - Ti) = erfc(eta) - exp(h x/k + h^2 alpha t/k^2) erfc(eta + h sqrt(alpha t)/k)"],
    assumptions=["semi-infinite medium (depth >> 2 sqrt(alpha t))", "uniform initial temperature",
                 "constant properties", "one-dimensional conduction normal to the surface"],
    citations=[C_SEMI, C_ERF],
    constraints=[Constraint.exactly(1, ["x", "t_target"], fix="give x (to get T) or t_target (to get the depth)")],
    confidence="high",
    tags=["semi-infinite", "transient conduction", "frost depth", "buried pipe", "soil", "error function",
          "contact temperature", "heat penetration"],
    golden=[
        Golden({"case": "surface_temperature", "alpha": "0.138e-6 m^2/s", "t_initial": "20 degC",
                "time": "60 d", "t_target": "0 degC", "t_surface": "-15 degC"},
               {"depth": 0.68}, rel_tol=1e-2,
               source="Incropera 7e Sec. 5.7 worked example (water main burial depth: soil alpha = 0.138e-6, "
                      "20 degC initially, surface -15 degC for 60 days, 0 degC limit): x_m = 0.68 m", kind="published"),
        Golden({"case": "surface_heat_flux", "alpha": "1e-6 m^2/s", "t_initial": "300 K", "time": "1000 s", "x": "0 m",
                "k": "1 W/(m*K)", "heat_flux": "1000 W/m^2"},
               {"temperature": 335.68248, "surface_temperature": 335.68248}, rel_tol=1e-7,
               source="hand (Eq. 5.59 at x = 0): dT = 2*1000*sqrt(1e-6*1000/pi)/1 = 2000*0.01784124 = 35.68248 K",
               kind="hand"),
        Golden({"case": "surface_convection", "alpha": "1e-6 m^2/s", "t_initial": "300 K", "time": "100 s", "x": "0 m",
                "k": "1 W/(m*K)", "h": "100 W/(m^2*K)", "t_fluid": "400 K"},
               {"temperature": 357.24164}, rel_tol=1e-7,
               source="hand (Eq. 5.60 at x = 0): h sqrt(alpha t)/k = 100*0.01/1 = 1; ratio = 1 - e^1 erfc(1) = "
                      "1 - 2.7182818*0.1572992 = 0.5724164; T = 300 + 100*0.5724164 = 357.24164 K", kind="hand"),
        Golden({"case": "surface_temperature", "alpha": "1e-6 m^2/s", "t_initial": "300 K", "time": "100 s",
                "x": "5 mm", "k": "1 W/(m*K)", "t_surface": "400 K"},
               {"temperature": 372.36736, "surface_heat_flux": 5641.8958}, rel_tol=1e-7,
               source="hand (Eq. 5.57-5.58): eta = 0.005/(2*0.01) = 0.25; T = 400 + (300 - 400) erf(0.25) = "
                      "400 - 27.63264 = 372.36736 K; q'' = 1*(400 - 300)/sqrt(pi*1e-4) = 5641.896 W/m^2",
               kind="hand"),
    ],
)
def semi_infinite_solid(case, alpha, t_initial, time, x, t_target, k, t_surface, heat_flux, h, t_fluid):
    def need(**kw):
        miss = [n for n, v in kw.items() if v is None]
        if miss:
            raise InputError(f"case {case!r} needs {', '.join(miss)}", fix=_SEMI_CASES[case], field=miss[0])
    sat = math.sqrt(alpha * time)
    if case == "surface_temperature":
        need(t_surface=t_surface)

        def temp(xx):
            return t_surface + (t_initial - t_surface) * math.erf(xx / (2 * sat))
        ts = t_surface
        qs = k * (t_surface - t_initial) / math.sqrt(math.pi * alpha * time) if k is not None else 0.0
    elif case == "surface_heat_flux":
        need(k=k, heat_flux=heat_flux)

        def temp(xx):
            eta = xx / (2 * sat)
            return t_initial + 2 * heat_flux * sat / math.sqrt(math.pi) / k * math.exp(-eta * eta) \
                - heat_flux * xx / k * math.erfc(eta)
        ts, qs = temp(0.0), heat_flux
    else:
        need(k=k, h=h, t_fluid=t_fluid)
        beta = h * sat / k

        def temp(xx):
            eta = xx / (2 * sat)
            # exp(h x/k + beta^2) erfc(eta + beta) = exp(-eta^2) erfcx(eta + beta), since (eta + beta)^2 =
            # eta^2 + h x/k + beta^2
            ratio = math.erfc(eta) - math.exp(-eta * eta) * erfcx(eta + beta)
            return t_initial + (t_fluid - t_initial) * ratio
        ts = temp(0.0)
        qs = h * (t_fluid - ts)
    w = []
    if x is None:
        if not (min(ts, t_initial) < t_target < max(ts, t_initial)):
            raise RangeError(f"t_target = {t_target:.4g} K is not between the surface temperature ({ts:.4g} K) and "
                             f"the initial temperature ({t_initial:.4g} K)", fix="choose a temperature in between")
        x = bisect(lambda xx: temp(xx) - t_target, 0.0, 40.0 * sat)
        tt = t_target
    else:
        tt = temp(x)
    if case == "surface_temperature" and k is None:
        w.append("k not given: surface heat flux reported as 0")
    return {"temperature": tt, "depth": x, "surface_temperature": ts, "surface_heat_flux": qs,
            "penetration_depth": 2 * sat, "_warnings": w}


# =================================================================================================
_GEOMS = {"plane_wall": "plane wall of thickness 2L, both faces exposed (dimension = half-thickness L)",
          "long_cylinder": "long cylinder (dimension = radius r0)",
          "sphere": "sphere (dimension = radius r0)"}


def _eigen(geometry, bi):
    if geometry == "plane_wall":
        z = bisect(lambda z: z * math.tan(z) - bi, 1e-12, math.pi / 2 - 1e-12)
        c = 4 * math.sin(z) / (2 * z + math.sin(2 * z))
    elif geometry == "long_cylinder":
        z = bisect(lambda z: z * bessel_j(1, z) - bi * bessel_j(0, z), 1e-12, 2.404825557695773 - 1e-12)
        j0, j1 = bessel_j(0, z), bessel_j(1, z)
        c = 2.0 / z * j1 / (j0 * j0 + j1 * j1)
    else:
        z = bisect(lambda z: (1 - bi) * math.sin(z) - z * math.cos(z), 1e-12, math.pi - 1e-12)
        c = 4 * (math.sin(z) - z * math.cos(z)) / (2 * z - math.sin(2 * z))
    return z, c


@calculator(
    id="transient_one_term",
    title="Transient conduction in a plane wall, long cylinder or sphere (one-term series, Fo > 0.2)",
    description="Centre / interior temperature and energy fraction of a wall, rod or ball suddenly exposed to a "
                "fluid when internal gradients matter (Bi >= 0.1): one-term approximation of the exact series, "
                "with the first eigenvalue and coefficient computed (Incropera Table 5.1 values).",
    inputs=[Input("geometry", description="body shape", choices=_GEOMS),
            Input("dimension", "m", "half-thickness L (plane wall) or outer radius r0", gt=0),
            Input("h", "W/(m^2*K)", "surface convection coefficient", gt=0),
            Input("k", "W/(m*K)", "solid thermal conductivity", gt=0),
            Input("alpha", "m^2/s", "solid thermal diffusivity", gt=0),
            Input("time", "s", "time after the change", gt=0),
            Input("t_initial", "K", "initial uniform temperature"),
            Input("t_fluid", "K", "fluid temperature"),
            Input("position", "1", "dimensionless position x/L or r/r0 (0 = centre, 1 = surface)", default=0.0,
                  min=0, max=1, default_note="centre (maximum temperature excess)")],
    outputs=[Output("biot", "1", "Biot number h L / k (L = half-thickness or radius)"),
             Output("fourier", "1", "Fourier number alpha t / L^2"),
             Output("zeta1", "1", "first eigenvalue"),
             Output("c1", "1", "first-term coefficient"),
             Output("theta_center", "1", "dimensionless centre temperature (T0 - Tinf)/(Ti - Tinf)"),
             Output("temperature", "K", "temperature at the requested position"),
             Output("energy_fraction", "1", "energy transferred so far / maximum possible, Q/Q0")],
    formula=["plane wall: zeta tan zeta = Bi; C1 = 4 sin zeta/(2 zeta + sin 2 zeta); theta = theta0 cos(zeta x*); "
             "Q/Q0 = 1 - (sin zeta / zeta) theta0",
             "cylinder: zeta J1(zeta)/J0(zeta) = Bi; C1 = (2/zeta) J1/(J0^2 + J1^2); theta = theta0 J0(zeta r*); "
             "Q/Q0 = 1 - (2 theta0/zeta) J1(zeta)",
             "sphere: 1 - zeta cot zeta = Bi; C1 = 4 (sin zeta - zeta cos zeta)/(2 zeta - sin 2 zeta); "
             "theta = theta0 sin(zeta r*)/(zeta r*); Q/Q0 = 1 - (3 theta0/zeta^3)(sin zeta - zeta cos zeta)",
             "theta0 = C1 exp(-zeta^2 Fo)"],
    assumptions=["one-dimensional conduction", "constant properties", "uniform initial temperature",
                 "uniform h and fluid temperature", "Fo > 0.2 (one-term truncation error < 2 %)"],
    citations=[C_ONE_TERM, cite(DLMF, "Sec. 10.2 (Bessel functions J0, J1)", url="https://dlmf.nist.gov/10.2")],
    confidence="high",
    tags=["transient conduction", "heisler", "one term", "quench", "cooling of a plate", "cylinder cooling",
          "sphere cooling", "centre temperature", "fourier number"],
    golden=[
        Golden({"geometry": "plane_wall", "dimension": "10 mm", "h": "1000 W/(m^2*K)", "k": "10 W/(m*K)",
                "alpha": "1e-5 m^2/s", "time": "10 s", "t_initial": "300 K", "t_fluid": "400 K"},
               {"biot": 1.0, "fourier": 1.0, "zeta1": 0.8603, "c1": 1.1191}, rel_tol=1e-4,
               source="Incropera 7e Table 5.1, plane wall, Bi = 1.0: zeta1 = 0.8603 rad, C1 = 1.1191", kind="published"),
        Golden({"geometry": "long_cylinder", "dimension": "10 mm", "h": "1000 W/(m^2*K)", "k": "10 W/(m*K)",
                "alpha": "1e-5 m^2/s", "time": "10 s", "t_initial": "300 K", "t_fluid": "400 K"},
               {"zeta1": 1.2558, "c1": 1.2071}, rel_tol=1e-4,
               source="Incropera 7e Table 5.1, infinite cylinder, Bi = 1.0: zeta1 = 1.2558, C1 = 1.2071",
               kind="published"),
        Golden({"geometry": "sphere", "dimension": "10 mm", "h": "1000 W/(m^2*K)", "k": "10 W/(m*K)",
                "alpha": "1e-5 m^2/s", "time": "10 s", "t_initial": "300 K", "t_fluid": "400 K"},
               {"zeta1": 1.5708, "c1": 1.2732}, rel_tol=1e-4,
               source="Incropera 7e Table 5.1, sphere, Bi = 1.0: zeta1 = 1.5708, C1 = 1.2732", kind="published"),
        Golden({"geometry": "plane_wall", "dimension": "10 mm", "h": "100 W/(m^2*K)", "k": "10 W/(m*K)",
                "alpha": "1e-5 m^2/s", "time": "10 s", "t_initial": "300 K", "t_fluid": "400 K"},
               {"biot": 0.1, "zeta1": 0.3111, "c1": 1.0161}, rel_tol=2e-4,
               source="Incropera 7e Table 5.1, plane wall, Bi = 0.1: zeta1 = 0.3111, C1 = 1.0161", kind="published"),
        Golden({"geometry": "sphere", "dimension": "10 mm", "h": "10000 W/(m^2*K)", "k": "10 W/(m*K)",
                "alpha": "1e-5 m^2/s", "time": "10 s", "t_initial": "300 K", "t_fluid": "400 K"},
               {"biot": 10.0, "zeta1": 2.8363, "c1": 1.9249}, rel_tol=1e-4,
               source="Incropera 7e Table 5.1, sphere, Bi = 10: zeta1 = 2.8363, C1 = 1.9249", kind="published"),
        Golden({"geometry": "plane_wall", "dimension": "10 mm", "h": "1000 W/(m^2*K)", "k": "10 W/(m*K)",
                "alpha": "1e-5 m^2/s", "time": "10 s", "t_initial": "300 K", "t_fluid": "400 K"},
               {"theta_center": 0.53386062, "temperature": 346.61394, "energy_fraction": 0.52960285}, rel_tol=1e-6,
               source="hand: Bi = 1, Fo = 1e-5*10/1e-4 = 1; theta0 = 1.1191*exp(-0.8603^2) = 0.53386; T0 = 400 + "
                      "0.53386*(300 - 400) = 346.614 K; Q/Q0 = 1 - sin(0.8603)/0.8603*0.53386 = 0.52960",
               kind="hand"),
        Golden({"geometry": "plane_wall", "dimension": "10 mm", "h": "1000 W/(m^2*K)", "k": "10 W/(m*K)",
                "alpha": "1e-5 m^2/s", "time": "1 s", "t_initial": "300 K", "t_fluid": "400 K"},
               raises="RangeError", source="Fo = 0.1 < 0.2: one-term approximation refused", kind="hand"),
    ],
)
def transient_one_term(geometry, dimension, h, k, alpha, time, t_initial, t_fluid, position):
    bi = h * dimension / k
    fo = alpha * time / dimension ** 2
    if bi < 1e-6:
        raise RangeError(f"Bi = {bi:.3g} is negligible: the body is isothermal",
                         fix="use lumped_capacitance (exact in this limit)")
    if fo < 0.2:
        raise RangeError(f"Fo = {fo:.3g} < 0.2: the one-term approximation is not accurate",
                         fix="for short times use semi_infinite_solid (thick body) or a multi-term solution")
    z, c = _eigen(geometry, bi)
    th0 = c * math.exp(-z * z * fo)
    xs = position
    if geometry == "plane_wall":
        th = th0 * math.cos(z * xs)
        q = 1 - math.sin(z) / z * th0
    elif geometry == "long_cylinder":
        th = th0 * bessel_j(0, z * xs)
        q = 1 - 2 * th0 / z * bessel_j(1, z)
    else:
        th = th0 * (math.sin(z * xs) / (z * xs) if xs > 0 else 1.0)
        q = 1 - 3 * th0 / z ** 3 * (math.sin(z) - z * math.cos(z))
    w = [] if bi >= 0.1 else [f"Bi = {bi:.3g} < 0.1: lumped_capacitance is adequate and simpler"]
    return {"biot": bi, "fourier": fo, "zeta1": z, "c1": c, "theta_center": th0,
            "temperature": t_fluid + th * (t_initial - t_fluid), "energy_fraction": q, "_warnings": w}
