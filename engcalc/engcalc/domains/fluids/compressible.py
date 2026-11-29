"""Compressible (gas) flow: speed of sound and Mach number, isentropic flow relations (forward and inverse
area ratio), normal shock relations, and choked / subsonic mass flow of a gas through a nozzle or orifice."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite, constants

from ._num import bisect
from ._refs import NACA1135, USSA1976, WHITE8

SOUND = cite(WHITE8, "Ch. 9, speed of sound in a perfect gas a = sqrt(k R T), Mach number Ma = V/a")
ISEN = cite(NACA1135, "isentropic flow of a perfect gas: T0/T = 1 + (k-1)/2 M^2, p0/p = "
                      "(T0/T)^(k/(k-1)), rho0/rho = (T0/T)^(1/(k-1)), A/A* = (1/M)[(2/(k+1))(1 + (k-1)/2 M^2)]"
                      "^((k+1)/(2(k-1))); Table I (subsonic and supersonic flow, k = 1.4)")
SHOCK = cite(NACA1135, "normal shock wave relations; Table II (normal shock, k = 1.4)")
CHOKED = cite(WHITE8, "Ch. 9, isentropic flow with area change: critical pressure ratio p*/p0 = (2/(k+1))^(k/(k-1)), "
                      "choked mass flow m = A* p0 sqrt(k/(R T0)) (2/(k+1))^((k+1)/(2(k-1))) and the subsonic nozzle "
                      "flow formula")
AIR_M = ("dry-air molar mass 28.9644 g/mol (US Standard Atmosphere 1976, Table 3/Sec. 1.2.4) with gamma = 1.4 "
         "(diatomic ideal gas)")

GAMMA_IN = dict(default=1.4, default_note="1.4 = air and other diatomic gases near room temperature (US Standard "
                                          "Atmosphere 1976 uses 1.4 for air)", gt=1, max=1.7,
                range_note="ideal gases: 1 < k <= 5/3 (monatomic)")
_ = USSA1976


@calculator(
    id="speed_of_sound_gas",
    title="Speed of sound in an ideal gas and Mach number",
    description="Speed of sound a = sqrt(k R T / M) in an ideal gas from temperature, ratio of specific heats and "
                "molar mass (defaults: dry air), and the Mach number for a given velocity.",
    inputs=[Input("temperature", "K", "gas static temperature (absolute)", gt=0, max=3000),
            Input("gamma", "1", "ratio of specific heats k = cp/cv", **GAMMA_IN),
            Input("molar_mass", "g/mol", "molar mass of the gas (air 28.9644, He 4.0026, CO2 44.01)", gt=0, max=500,
                  default="28.9644 g/mol", default_note=AIR_M),
            Input("velocity", "m/s", "flow or object velocity (for the Mach number)", min=0, default="0 m/s",
                  default_note="0 = no Mach number requested (Mach output is then 0)")],
    outputs=[Output("sound_speed", "m/s", "speed of sound"), Output("mach", "1", "Mach number V / a")],
    formula=["a = sqrt(k R T / M), R = 8.314462618 J/(mol K)", "Ma = V / a"],
    assumptions=["ideal (perfect) gas", "small-amplitude sound waves", "k evaluated at the gas temperature"],
    citations=[SOUND],
    confidence="high",
    tags=["speed of sound", "mach", "mach number", "sonic", "acoustic velocity", "gas"],
    golden=[
        Golden({"temperature": "288.15 K"}, {"sound_speed": 340.294}, rel_tol=2e-5, kind="published",
               source="US Standard Atmosphere 1976 sea-level speed of sound 340.294 m/s (R* = 8.31432; with CODATA R "
                      "the value is 340.297 m/s, within 1e-5)"),
        Golden({"temperature": "300 K", "gamma": 1.6666666667, "molar_mass": "4.002602 g/mol", "velocity": "500 m/s"},
               {"sound_speed": 1019.13306, "mach": 0.49061}, rel_tol=1e-5, kind="hand",
               source="hand: helium a = sqrt((5/3)*8.314462618*300/0.004002602) = 1019.133 m/s; Ma = 500/1019.133 = "
                      "0.49061"),
    ],
)
def speed_of_sound_gas(temperature, gamma, molar_mass, velocity):
    a = math.sqrt(gamma * constants.R * temperature / (molar_mass / 1000.0))
    return {"sound_speed": a, "mach": velocity / a}


MACH_MAX = 50.0     # upper Mach limit of isentropic_flow (forward input cap and supersonic inverse bracket)


def _isen(m, k):
    t = 1.0 + 0.5 * (k - 1.0) * m * m
    ar = (1.0 / m) * ((2.0 / (k + 1.0)) * t) ** ((k + 1.0) / (2.0 * (k - 1.0)))
    return 1.0 / t, t ** (-k / (k - 1.0)), t ** (-1.0 / (k - 1.0)), ar


@calculator(
    id="isentropic_flow",
    title="Isentropic flow relations: T/T0, p/p0, rho/rho0, A/A* vs Mach (and inverse)",
    description="Isentropic perfect-gas ratios for a given Mach number, or the Mach number for a given area ratio "
                "A/A* on the subsonic or supersonic branch (nozzle design, compressible pitot, rocket nozzles).",
    inputs=[Input("mach", "1", "Mach number (give mach OR area_ratio)", optional=True, gt=0, max=MACH_MAX),
            Input("area_ratio", "1", "area ratio A/A* (>= 1) to invert", optional=True, min=1, max=1e6,
                  range_note="supersonic branch: limited to Mach 50, i.e. A/A* up to ~1.46e6 for gamma = 1.4 but "
                             "only ~7.8e3 for gamma = 5/3 (refused above that with the exact limit)"),
            Input("branch", description="which solution of A/A* to return", default="subsonic",
                  default_note="subsonic is the common branch (converging section / subsonic diffuser)",
                  choices={"subsonic": "M < 1", "supersonic": "M > 1"}),
            Input("gamma", "1", "ratio of specific heats k", **GAMMA_IN)],
    outputs=[Output("mach", "1", "Mach number"), Output("temperature_ratio", "1", "T / T0"),
             Output("pressure_ratio", "1", "p / p0"), Output("density_ratio", "1", "rho / rho0"),
             Output("area_ratio", "1", "A / A*")],
    formula=["T/T0 = 1/(1 + (k-1)/2 M^2)", "p/p0 = (T/T0)^(k/(k-1))", "rho/rho0 = (T/T0)^(1/(k-1))",
             "A/A* = (1/M) [ (2/(k+1)) (1 + (k-1)/2 M^2) ]^((k+1)/(2(k-1)))",
             "inverse: bisection on M in (0, 1) or (1, 50); supersonic A/A* above A/A*(M = 50) is refused"],
    assumptions=["steady, adiabatic, frictionless (isentropic) flow", "calorically perfect gas (constant k)"],
    citations=[ISEN],
    confidence="high",
    constraints=[Constraint.exactly(1, ["mach", "area_ratio"])],
    tags=["isentropic", "compressible flow", "mach", "nozzle", "stagnation", "area ratio", "rocket nozzle",
          "de laval", "total pressure"],
    golden=[
        Golden({"mach": 2}, {"temperature_ratio": 0.55556, "pressure_ratio": 0.12780, "density_ratio": 0.23005,
                             "area_ratio": 1.6875}, rel_tol=5e-5, kind="published",
               source="NACA Report 1135 Table I (k = 1.4), M = 2.00: T/T0 = 0.55556, p/p0 = 0.12780, rho/rho0 = "
                      "0.23005, A/A* = 1.6875"),
        Golden({"mach": 0.5}, {"temperature_ratio": 0.95238, "pressure_ratio": 0.84302, "density_ratio": 0.88517,
                               "area_ratio": 1.3398}, rel_tol=5e-5, kind="published",
               source="NACA Report 1135 Table I (k = 1.4), M = 0.50: T/T0 = 0.95238, p/p0 = 0.84302, rho/rho0 = "
                      "0.88517, A/A* = 1.3398"),
        Golden({"area_ratio": 1.6875, "branch": "supersonic"}, {"mach": 2.0}, rel_tol=1e-6, kind="published",
               source="NACA Report 1135 Table I: A/A* = 1.6875 at M = 2.00 (supersonic branch)"),
        Golden({"area_ratio": 1.59014}, {"mach": 0.4}, rel_tol=1e-5, kind="published",
               source="NACA Report 1135 Table I: A/A* = 1.5901 at M = 0.40 (subsonic branch)"),
        Golden({"mach": 2, "area_ratio": 1.5}, raises="InputError", kind="hand",
               source="both mach and area_ratio given -> refused"),
        Golden({"area_ratio": 1e4, "branch": "supersonic", "gamma": 1.6667}, raises="RangeError", kind="hand",
               source="hand: k = 1.6667, M = 50: 1 + (k-1)/2*2500 = 834.375; A/A* = (1/50)*((2/2.6667)*834.375)^"
                      "(2.6667/(2*0.6667)) = (1/50)*625.773^1.99993 = 7828 < 1e4, so the supersonic root is above "
                      "Mach 50 -> refused with that limit"),
    ],
)
def isentropic_flow(mach, area_ratio, branch, gamma):
    if mach is None:
        if area_ratio == 1.0:
            mach = 1.0
        elif branch == "subsonic":
            mach = bisect(lambda m: _isen(m, gamma)[3] - area_ratio, 1e-9, 1.0, log=True)
        else:
            ar_max = _isen(MACH_MAX, gamma)[3]
            if area_ratio > ar_max:
                raise RangeError(f"the supersonic solution for A/A* = {area_ratio:g} is above Mach {MACH_MAX:g} "
                                 f"(the calculator limit) for gamma = {gamma:g}: A/A* at Mach {MACH_MAX:g} is only "
                                 f"{ar_max:.5g}", field="area_ratio",
                                 fix=f"use area_ratio <= {ar_max:.5g} for this gamma (the perfect-gas relations "
                                     "are not realistic beyond Mach 50 anyway)")
            mach = bisect(lambda m: _isen(m, gamma)[3] - area_ratio, 1.0, MACH_MAX, log=True)
    tr, pr, rr, ar = _isen(mach, gamma)
    return {"mach": mach, "temperature_ratio": tr, "pressure_ratio": pr, "density_ratio": rr, "area_ratio": ar}


@calculator(
    id="normal_shock",
    title="Normal shock relations: downstream Mach, p2/p1, T2/T1, rho2/rho1, total-pressure loss",
    description="Property ratios across a stationary normal shock in a perfect gas for an upstream Mach number "
                "M1 > 1 (supersonic inlets, nozzles operating off-design, pitot tubes in supersonic flow).",
    inputs=[Input("mach_1", "1", "upstream Mach number M1", gt=1, max=50,
                  range_note="a normal shock requires supersonic upstream flow"),
            Input("gamma", "1", "ratio of specific heats k", **GAMMA_IN)],
    outputs=[Output("mach_2", "1", "downstream Mach number"), Output("pressure_ratio", "1", "p2 / p1"),
             Output("temperature_ratio", "1", "T2 / T1"), Output("density_ratio", "1", "rho2 / rho1 = V1 / V2"),
             Output("stagnation_pressure_ratio", "1", "p02 / p01 (total-pressure recovery)")],
    formula=["M2^2 = (1 + (k-1)/2 M1^2) / (k M1^2 - (k-1)/2)", "p2/p1 = 1 + 2k/(k+1) (M1^2 - 1)",
             "rho2/rho1 = (k+1) M1^2 / ((k-1) M1^2 + 2)", "T2/T1 = (p2/p1)/(rho2/rho1)",
             "p02/p01 = (rho2/rho1)^(k/(k-1)) (p1/p2)^(1/(k-1))"],
    assumptions=["steady, adiabatic, one-dimensional flow", "calorically perfect gas", "thin shock normal to "
                 "the flow"],
    citations=[SHOCK],
    confidence="high",
    tags=["normal shock", "shock wave", "supersonic", "compressible flow", "mach", "total pressure loss"],
    golden=[
        Golden({"mach_1": 2}, {"mach_2": 0.57735, "pressure_ratio": 4.5000, "temperature_ratio": 1.6875,
                               "density_ratio": 2.6667, "stagnation_pressure_ratio": 0.72087}, rel_tol=5e-5,
               kind="published",
               source="NACA Report 1135 Table II (k = 1.4), M1 = 2.00: M2 = 0.57735, p2/p1 = 4.5000, T2/T1 = 1.6875, "
                      "rho2/rho1 = 2.6667, p02/p01 = 0.72087"),
        Golden({"mach_1": 1.5}, {"mach_2": 0.70109, "pressure_ratio": 2.4583, "temperature_ratio": 1.3202,
                                 "density_ratio": 1.8621, "stagnation_pressure_ratio": 0.92979}, rel_tol=5e-5,
               kind="published",
               source="NACA Report 1135 Table II (k = 1.4), M1 = 1.50: M2 = 0.70109, p2/p1 = 2.4583, T2/T1 = 1.3202, "
                      "rho2/rho1 = 1.8621, p02/p01 = 0.92979"),
        Golden({"mach_1": 0.8}, raises="RangeError", kind="hand", source="M1 < 1: no normal shock -> refused"),
    ],
)
def normal_shock(mach_1, gamma):
    k, m = gamma, mach_1
    m2 = math.sqrt((1.0 + 0.5 * (k - 1.0) * m * m) / (k * m * m - 0.5 * (k - 1.0)))
    pr = 1.0 + 2.0 * k / (k + 1.0) * (m * m - 1.0)
    rr = (k + 1.0) * m * m / ((k - 1.0) * m * m + 2.0)
    p0r = rr ** (k / (k - 1.0)) * (1.0 / pr) ** (1.0 / (k - 1.0))
    return {"mach_2": m2, "pressure_ratio": pr, "temperature_ratio": pr / rr, "density_ratio": rr,
            "stagnation_pressure_ratio": p0r}


@calculator(
    id="gas_nozzle_flow",
    title="Gas mass flow through a nozzle/orifice: choked (critical) or subsonic",
    description="Mass flow of an ideal gas from a reservoir (stagnation pressure and temperature) through a nozzle, "
                "orifice or leak of area A into a back pressure: choked (sonic) flow when the pressure ratio is "
                "below critical (~0.528 for air), otherwise isentropic subsonic flow. Pneumatics, leaks, gas "
                "regulators, compressed-air nozzles.",
    inputs=[Input("stagnation_pressure", "Pa", "ABSOLUTE upstream (reservoir) pressure p0", gt=0),
            Input("stagnation_temperature", "K", "upstream (reservoir) temperature T0", gt=0, max=3000),
            Input("throat_diameter", "m", "nozzle/orifice throat diameter", gt=0),
            Input("back_pressure", "Pa", "ABSOLUTE downstream pressure", min=0, default="101325 Pa",
                  default_note="discharge to standard atmosphere (101325 Pa)"),
            Input("discharge_coefficient", "1", "discharge coefficient Cd (1 = ideal nozzle; use a measured value "
                  "for orifices/leaks)", gt=0, max=1),
            Input("gamma", "1", "ratio of specific heats k", **GAMMA_IN),
            Input("molar_mass", "g/mol", "gas molar mass", gt=0, max=500, default="28.9644 g/mol",
                  default_note=AIR_M)],
    outputs=[Output("mass_flow", "kg/s", "mass flow rate"), Output("choked", "bool", "true if sonic at the throat"),
             Output("critical_pressure_ratio", "1", "p*/p0 = (2/(k+1))^(k/(k-1))"),
             Output("throat_mach", "1", "Mach number in the throat (1 if choked)"),
             Output("standard_flow_rate", "m^3/s", "volume flow at 0 degC, 101.325 kPa (normal conditions)")],
    formula=["r* = (2/(k+1))^(k/(k-1)); choked if p_b/p0 <= r*",
             "choked: m = Cd A p0 sqrt(k/(R_s T0)) (2/(k+1))^((k+1)/(2(k-1)))",
             "subsonic: m = Cd A p0 sqrt( 2k/((k-1) R_s T0) (r^(2/k) - r^((k+1)/k)) ), r = p_b/p0",
             "M_throat = sqrt( 2/(k-1) (r^(-(k-1)/k) - 1) ); R_s = R/M",
             "Q_std = m / rho_std, rho_std = 101325 M/(R 273.15)"],
    assumptions=["ideal gas, isentropic flow up to the throat (losses lumped in Cd)", "reservoir velocity "
                 "negligible", "no condensation"],
    citations=[CHOKED, ISEN],
    confidence="high",
    accuracy="exact for an ideal nozzle; orifices/leaks depend on Cd (~0.6-0.85)",
    constraints=[Constraint("back_pressure < stagnation_pressure",
                            lambda v: v["back_pressure"] < v["stagnation_pressure"],
                            fix="flow needs the upstream pressure above the back pressure (both ABSOLUTE)")],
    tags=["choked flow", "critical flow", "gas flow", "nozzle", "orifice", "leak", "compressed air", "pneumatic",
          "sonic", "mass flow"],
    golden=[
        Golden({"stagnation_pressure": "500 kPa", "stagnation_temperature": "293.15 K", "throat_diameter": "2 mm",
                "discharge_coefficient": 1}, {"choked": True, "critical_pressure_ratio": 0.528281788,
                                              "mass_flow": 0.00370774948, "throat_mach": 1.0}, rel_tol=1e-8,
               kind="hand",
               source="hand: r* = (2/2.4)^3.5 = 0.5282818 (NACA 1135: p*/p0 = 0.52828); 101.325/500 = 0.2027 < r* -> "
                      "choked; m = (pi/4)(0.002^2)*5e5*sqrt(1.4/(287.0580*293.15))*(1/1.2)^3 = 3.707749e-3 kg/s"),
        Golden({"stagnation_pressure": "150 kPa", "stagnation_temperature": "293.15 K", "throat_diameter": "2 mm",
                "discharge_coefficient": 1}, {"choked": False, "mass_flow": 0.00105751016, "throat_mach": 0.770095498},
               rel_tol=1e-8, kind="hand",
               source="hand: r = 101325/150000 = 0.6755 > 0.5283 -> subsonic; m = A*150000*sqrt(2.8/(0.4*287.0580*"
                      "293.15)*(0.6755^(1/0.7) - 0.6755^(2.4/1.4))) = 1.057510e-3 kg/s; M = 0.770095"),
        Golden({"stagnation_pressure": "100 kPa", "stagnation_temperature": "293.15 K", "throat_diameter": "2 mm",
                "discharge_coefficient": 1}, raises="InputError", kind="hand",
               source="upstream pressure below the default back pressure (101325 Pa) -> refused"),
    ],
)
def gas_nozzle_flow(stagnation_pressure, stagnation_temperature, throat_diameter, back_pressure,
                    discharge_coefficient, gamma, molar_mass):
    k = gamma
    m_kg = molar_mass / 1000.0
    rs = constants.R / m_kg
    a = math.pi / 4.0 * throat_diameter ** 2
    rc = (2.0 / (k + 1.0)) ** (k / (k - 1.0))
    r = back_pressure / stagnation_pressure
    if r <= rc:
        choked, mach = True, 1.0
        mdot = discharge_coefficient * a * stagnation_pressure * math.sqrt(k / (rs * stagnation_temperature)) * \
            (2.0 / (k + 1.0)) ** ((k + 1.0) / (2.0 * (k - 1.0)))
    else:
        choked = False
        mdot = discharge_coefficient * a * stagnation_pressure * math.sqrt(
            2.0 * k / ((k - 1.0) * rs * stagnation_temperature) * (r ** (2.0 / k) - r ** ((k + 1.0) / k)))
        mach = math.sqrt(2.0 / (k - 1.0) * (r ** (-(k - 1.0) / k) - 1.0))
    rho_std = 101325.0 * m_kg / (constants.R * 273.15)
    return {"mass_flow": mdot, "choked": choked, "critical_pressure_ratio": rc, "throat_mach": mach,
            "standard_flow_rate": mdot / rho_std}


_ = RangeError
