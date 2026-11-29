"""Fluid properties: water/steam at saturation (NIST table), gases at 1 atm (NIST table), dry air and the
US Standard Atmosphere 1976 (closed-form definitions), and dynamic/kinematic viscosity conversion."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite, get_table
from engcalc.core import constants

from ._refs import NIST_URL, NIST_WEBBOOK, USSA1976, WHITE8, WHITE_VFF3

NIST_WATER = cite(NIST_WEBBOOK, "Fluid data: Water, saturation properties (IAPWS-95; IAPWS 2008 viscosity; "
                                "IAPWS 2011 thermal conductivity); table fluids.water_saturated", NIST_URL)
NIST_GASES = cite(NIST_WEBBOOK, "Fluid data: isobaric properties at 0.101325 MPa (reference equations of state and "
                                "transport correlations); table fluids.gases_1atm", NIST_URL)
USSA_GAS = cite(USSA1976, "Part 1, Sec. 1.2 / 1.3: Eq. 42 (density rho = P M0/(R* T)), Eq. 50 (speed of sound), "
                          "Eq. 51 (Sutherland viscosity, beta = 1.458e-6, S = 110.4 K), Eq. 53 (thermal "
                          "conductivity); constants R* = 8.31432 J/(mol K), M0 = 28.9644 g/mol, gamma = 1.4")
USSA_LAYERS = cite(USSA1976, "Part 1, Table 4 (layer base geopotential heights and molecular-scale temperature "
                             "gradients), Eqs. 18 (geopotential H = r0 Z/(r0 + Z)), 23 (T = T_b + L_b (H - H_b)), "
                             "33a/33b (pressure), 17 (gravity g = g0 (r0/(r0+Z))^2), r0 = 6356.766 km")
SUTHERLAND_RANGE = cite(WHITE_VFF3, "Ch. 1, Table 1-2 (Sutherland law for air: about 2% error over 170-1900 K)")
VISC_DEF = cite(WHITE8, "Ch. 1, kinematic viscosity nu = mu / rho")

# US Standard Atmosphere 1976 constants (Part 1, Table 2 / Sec. 1.2)
R_STAR = 8.31432        # J/(mol*K), USSA-1976 value (differs from CODATA R by ~2e-5; kept for consistency)
M0 = 28.9644e-3         # kg/mol, sea-level mean molar mass of air
GAMMA_AIR = 1.4
R0_EARTH = 6356766.0    # m, effective earth radius for geopotential conversion
_LAYERS = [(0.0, -6.5), (11.0, 0.0), (20.0, 1.0), (32.0, 2.8), (47.0, 0.0), (51.0, -2.8), (71.0, -2.0),
           (84.852, None)]   # (base geopotential height km', lapse rate K/km')


def _air_mu(t: float) -> float:
    return 1.458e-6 * t ** 1.5 / (t + 110.4)


def _air_k(t: float) -> float:
    return 2.64638e-3 * t ** 1.5 / (t + 245.4 * 10.0 ** (-12.0 / t))


# =====================================================================================================================
@calculator(
    id="water_properties",
    title="Water properties vs temperature (density, viscosity, vapour pressure, ...)",
    description="Liquid water at saturation from 0.01 to 350 degC (NIST / IAPWS): density, dynamic and kinematic "
                "viscosity, specific heat, thermal conductivity, Prandtl number, vapour (saturation) pressure, "
                "surface tension, speed of sound and latent heat of vaporisation. Below 100 degC these are also "
                "the properties of liquid water at 1 atm (pressure effect < 0.01% on density).",
    inputs=[Input("t", "degC", "water temperature", min=0.01, max=350,
                  range_note="NIST saturation table fluids.water_saturated covers the triple point (0.01 degC) to "
                             "350 degC", fix="for 0 degC use 0.01 degC; above 350 degC near-critical properties "
                                             "are not tabulated here")],
    outputs=[Output("density", "kg/m^3", "density of liquid water"),
             Output("dynamic_viscosity", "Pa*s", "dynamic viscosity mu"),
             Output("kinematic_viscosity", "m^2/s", "kinematic viscosity nu = mu/rho"),
             Output("cp", "kJ/(kg*K)", "isobaric specific heat"),
             Output("thermal_conductivity", "W/(m*K)", "thermal conductivity"),
             Output("prandtl", "1", "Prandtl number cp mu / k"),
             Output("vapor_pressure", "kPa", "saturation (vapour) pressure: boiling/cavitation pressure at t"),
             Output("surface_tension", "N/m", "surface tension against its vapour/air"),
             Output("sound_speed", "m/s", "speed of sound in the liquid"),
             Output("latent_heat", "kJ/kg", "latent heat of vaporisation h_fg = h_v - h_l")],
    formula=["row lookup in fluids.water_saturated at t; linear interpolation between rows (ln-linear for "
             "vapour pressure and viscosity)", "nu = mu / rho", "Pr = cp mu / k", "h_fg = h_v - h_l"],
    assumptions=["pure water (no dissolved salts or air)", "liquid at saturation; at 1 atm and t < 100 degC the "
                 "difference from saturated liquid is negligible", "interpolation error < 0.6% (see table notes; "
                 "typically < 0.1%)"],
    citations=[NIST_WATER, VISC_DEF],
    confidence="high",
    accuracy="NIST/IAPWS values (uncertainty ~0.0001-1% depending on property) plus interpolation error < 0.6%",
    tags=["water", "properties", "density", "viscosity", "vapor pressure", "vapour pressure", "boiling",
          "surface tension", "specific heat", "prandtl", "steam", "saturation", "kinematic viscosity",
          "cavitation", "latent heat"],
    golden=[
        Golden({"t": "20 degC"},
               {"density": 998.16, "dynamic_viscosity": 1.0016e-3, "vapor_pressure": 2.3393, "cp": 4.1844,
                "thermal_conductivity": 0.59795, "surface_tension": 0.072736, "sound_speed": 1482.2},
               rel_tol=1e-9, kind="published",
               source="NIST Chemistry WebBook, saturated water at 20 degC: rho_l = 998.16 kg/m^3, mu = 0.0010016 "
                      "Pa*s, p = 2.3393 kPa, cp = 4.1844 J/(g K), k = 0.59795 W/(m K), sigma = 0.072736 N/m, "
                      "sound speed 1482.2 m/s"),
        Golden({"t": "20 degC"}, {"kinematic_viscosity": 1.0034463e-6, "prandtl": 7.009106, "latent_heat": 2453.486},
               rel_tol=1e-6, kind="hand",
               source="hand from the NIST 20 degC row: nu = 1.0016e-3/998.16 = 1.0034463e-6 m^2/s; "
                      "Pr = 4184.4*1.0016e-3/0.59795 = 7.009106; h_fg = 2537.4 - 83.914 = 2453.486 kJ/kg"),
        Golden({"t": "77 degF"}, {"density": 997.0, "dynamic_viscosity": 0.00089004, "vapor_pressure": 3.1699},
               rel_tol=1e-9, kind="published",
               source="NIST WebBook saturated water at 25 degC (= 77 degF): rho = 997.00 kg/m^3, mu = 0.00089004 "
                      "Pa*s, p = 3.1699 kPa"),
        Golden({"t": "37.5 degC"}, {"density": 993.11, "dynamic_viscosity": 6.8461e-4, "vapor_pressure": 6.4555},
               tol={"density": 1e-4, "dynamic_viscosity": 2e-3, "vapor_pressure": 2e-3}, kind="published",
               source="NIST WebBook saturated water at 37.5 degC (between table rows): rho = 993.11, mu = "
                      "0.00068461 Pa*s, p = 6.4555 kPa; tolerance = interpolation error"),
        Golden({"t": "400 degC"}, raises="RangeError", kind="hand",
               source="above the 350 degC end of the table -> refused (no extrapolation)"),
        Golden({"t": 20}, raises="InputError", kind="hand", source="a bare number is not a temperature"),
    ],
)
def water_properties(t):
    tbl = get_table("fluids.water_saturated")
    cols = ["rho_l", "mu_l", "cp_l", "k_l", "p_sat", "sigma", "c_l", "h_l", "h_v"]
    v = {c: x["value"] for c, x in tbl.lookup({}, t, cols)["values"].items()}
    rho, mu, cp, k = v["rho_l"], v["mu_l"], v["cp_l"], v["k_l"]
    return {"density": rho, "dynamic_viscosity": mu, "kinematic_viscosity": mu / rho, "cp": cp,
            "thermal_conductivity": k, "prandtl": cp * 1000.0 * mu / k, "vapor_pressure": v["p_sat"],
            "surface_tension": v["sigma"], "sound_speed": v["c_l"], "latent_heat": v["h_v"] - v["h_l"]}


# =====================================================================================================================
_GAS_GRID = {"carbon_dioxide": 225.0, "steam": 400.0}   # first tabulated T (others start at 200 K); step 25 K

NIST_CO2_SAT = cite(NIST_WEBBOOK, "Fluid data: carbon dioxide, saturation properties (temperature increments; "
                                  "Span-Wagner equation of state); table fluids.co2_saturation", NIST_URL)
NIST_ISO_CHECK = cite(NIST_WEBBOOK, "Fluid data: isothermal properties, 100-1000 kPa in 50 kPa steps (N2, O2, Ar, "
                                    "He, H2 at 200 K; CH4 at 200 and 225 K; CO2 at 225-350 K including 226, 228, "
                                    "230, 232, 233, 235, 237.5, 240 K near its saturation line), compared with this "
                                    "calculator's ideal pressure scaling", NIST_URL,
                      note="the per-gas error bounds in _SCALING_DEV were measured this way on 2026-11-27")
CO2_SAT_T_MAX = 250.0    # K, last row of fluids.co2_saturation; above it p_sat > 1785 kPa (> the 1000 kPa input cap)

# Largest |deviation| in % of (scaled density, 1-atm cp, 1-atm k) from NIST over the table's temperature range,
# for 1 atm < p <= 500 kPa and for 500 < p <= 1000 kPa (gas states only), rounded UP to 0.1%. Measured against
# NIST isotherms (NIST_ISO_CHECK); worst case is at the coldest tabulated temperature. CO2 10-bar values are its
# saturated-vapour limit (233 K, 998.96 kPa: NIST rho_v = 25.979 kg/m^3, cp = 1.0319 kJ/(kg K); calculator 22.962
# and 0.79109, i.e. 11.6% and 23.3% low).
# Viscosity deviates by at most 1.8% (methane, 200 K, 1000 kPa). The calculator's density is LOW for all gases
# except helium and hydrogen (slightly high).
_SCALING_DEV = {
    "nitrogen": ((0.9, 1.7, 1.2), (2.0, 3.9, 2.8)),
    "oxygen": ((1.3, 2.0, 1.5), (2.8, 4.5, 3.4)),
    "argon": ((1.2, 2.6, 1.6), (2.7, 5.8, 3.6)),
    "carbon_dioxide": ((5.5, 11.5, 2.9), (11.7, 23.4, 6.9)),
    "helium": ((0.3, 0.1, 0.3), (0.7, 0.1, 0.7)),
    "hydrogen": ((0.3, 0.3, 0.6), (0.7, 0.5, 1.2)),
    "methane": ((2.6, 3.4, 2.1), (6.0, 8.1, 4.8)),
}


@calculator(
    id="gas_properties",
    title="Gas properties vs temperature: N2, O2, Ar, CO2, He, H2, CH4, steam (NIST)",
    description="Density, dynamic and kinematic viscosity, specific heat, thermal conductivity and Prandtl number "
                "of common gases from the NIST WebBook at 1 atm, 200-1000 K (CO2 from 225 K, methane to 600 K, "
                "steam 400-1000 K). Density at other pressures is scaled with the ideal-gas law. CO2 at or above "
                "its saturation pressure (liquid, below 233 K within the 10 bar cap) is refused.",
    inputs=[Input("gas", description="gas (a row key of fluids.gases_1atm)",
                  choices={"nitrogen": "N2", "oxygen": "O2", "argon": "Ar", "carbon_dioxide": "CO2",
                           "helium": "He", "hydrogen": "normal H2", "methane": "CH4",
                           "steam": "superheated water vapour (1 atm only)"}),
            Input("t", "K", "gas temperature (absolute)", min=200, max=1000,
                  range_note="table range 200-1000 K (CO2 225-1000 K, methane 200-600 K, steam 400-1000 K)"),
            Input("pressure", "kPa", "absolute gas pressure", gt=1, max=1000, default="101.325 kPa",
                  default_note="table pressure 1 standard atmosphere (101.325 kPa, exact)",
                  soft_max=500, soft_note="ideal-gas density scaling and the 1-atm cp lose accuracy at higher "
                                          "pressure; worst case vs NIST is CO2 near 225-240 K: density up to "
                                          "~6% low at 5 bar and ~12% low at 10 bar, cp up to ~12% / ~23% low",
                  range_note="density is scaled ideally from 1 atm; use a real-gas source above 10 bar")],
    outputs=[Output("density", "kg/m^3", "density at the given pressure"),
             Output("dynamic_viscosity", "Pa*s", "dynamic viscosity (taken as pressure-independent)"),
             Output("kinematic_viscosity", "m^2/s", "kinematic viscosity mu/rho at the given pressure"),
             Output("cp", "kJ/(kg*K)", "isobaric specific heat at 1 atm"),
             Output("thermal_conductivity", "W/(m*K)", "thermal conductivity at 1 atm"),
             Output("prandtl", "1", "Prandtl number cp mu / k")],
    formula=["rho_1atm(T) = [ (rho T)_a + (T - T_a)/(T_b - T_a) ((rho T)_b - (rho T)_a) ] / T  (interpolating "
             "rho*T, which is nearly constant for a gas, between the bracketing 25 K rows)",
             "rho = rho_1atm * p / 101.325 kPa (ideal-gas pressure scaling)",
             "mu, cp, k: linear interpolation in T between rows", "nu = mu/rho; Pr = cp mu / k",
             ("CO2 below 250 K: refused if p >= p_sat(T) from fluids.co2_saturation (ln p_sat interpolated in T)",
              NIST_CO2_SAT)],
    assumptions=["pure gas", "viscosity, conductivity and cp evaluated at 1 atm (weak pressure dependence for gases "
                 "far from saturation; CO2 below ~300 K is NOT far from saturation: at 10 bar its cp is 7% low at "
                 "300 K and up to 23% low near 233 K)", "density scales with absolute pressure (ideal gas)",
                 "gas phase only: CO2 at or above its saturation pressure is liquid and is refused"],
    citations=[NIST_GASES, NIST_CO2_SAT, NIST_ISO_CHECK, VISC_DEF],
    confidence="high",
    accuracy="NIST values (<1%); interpolation < 0.4%; exact NIST values at 1 atm. Away from 1 atm (measured vs "
             "NIST): density / cp / k off by up to 0.9-2.6% / 1.7-3.4% / 1.2-2.1% at 5 bar and 2.0-6.0% / "
             "3.9-8.1% / 2.8-4.8% at 10 bar for N2, O2, Ar, CH4 (He, H2 <= 1.2%); CO2 up to 5.5% / 11.5% / 2.9% "
             "at 5 bar and 11.7% / 23.4% / 6.9% at 10 bar (near its saturation line); mu within 1.8%",
    tags=["gas", "properties", "nitrogen", "oxygen", "argon", "carbon dioxide", "co2", "helium", "hydrogen",
          "methane", "natural gas", "steam", "water vapor", "density", "viscosity", "conductivity"],
    golden=[
        Golden({"gas": "nitrogen", "t": "300 K"},
               {"density": 1.1382, "dynamic_viscosity": 1.789e-5, "thermal_conductivity": 0.025969, "cp": 1.0414},
               rel_tol=1e-9, kind="published",
               source="NIST WebBook nitrogen at 300 K, 0.101325 MPa: rho = 1.1382 kg/m^3, mu = 1.7890e-05 Pa*s, "
                      "k = 0.025969 W/(m K), cp = 1.0414 J/(g K)"),
        Golden({"gas": "nitrogen", "t": "212.5 K"}, {"density": 1.6093, "dynamic_viscosity": 1.3579e-5},
               tol={"density": 1e-3, "dynamic_viscosity": 1e-3}, kind="published",
               source="NIST WebBook nitrogen at 212.50 K, 0.101325 MPa (between rows): rho = 1.6093 kg/m^3, "
                      "mu = 1.3579e-05 Pa*s"),
        Golden({"gas": "helium", "t": "300 K", "pressure": "2 atm"}, {"density": 0.32504},
               rel_tol=1e-9, kind="hand",
               source="hand: NIST helium 300 K, 1 atm rho = 0.16252 kg/m^3; ideal scaling to 2 atm: "
                      "0.16252*2 = 0.32504 kg/m^3"),
        Golden({"gas": "steam", "t": "350 K"}, raises="TableError", kind="hand",
               source="steam is tabulated only from 400 K (superheated at 1 atm) -> refused"),
        Golden({"gas": "carbon_dioxide", "t": "225 K", "pressure": "800 kPa"}, raises="RangeError",
               kind="published",
               source="NIST WebBook carbon dioxide at 225.00 K: p_sat = 735.09 kPa; at 800 kPa the phase is liquid "
                      "(rho = 1147.8 kg/m^3), so the gas calculator must refuse"),
        Golden({"gas": "carbon_dioxide", "t": "225 K", "pressure": "500 kPa"}, {"density": 11.916110},
               rel_tol=1e-6, kind="hand",
               source="hand: NIST CO2 225 K, 1 atm rho = 2.4148 kg/m^3; ideal scaling 2.4148*500/101.325 = "
                      "11.916110 kg/m^3 (gas: below p_sat = 735.09 kPa)"),
        Golden({"gas": "carbon_dioxide", "t": "225 K", "pressure": "500 kPa"}, {"density": 12.607},
               tol={"density": 0.056}, kind="published",
               source="NIST WebBook carbon dioxide isotherm 225.00 K, 500 kPa (vapor): rho = 12.607 kg/m^3; "
                      "tolerance = the stated worst-case ideal-scaling error at 5 bar (calculator 11.916, -5.5%)"),
    ],
)
def gas_properties(gas, t, pressure):
    tbl = get_table("fluids.gases_1atm")
    warns = []
    if gas == "steam" and abs(pressure - 101.325) > 1e-9:
        raise RangeError("steam is tabulated at 1 atm only (pressure scaling could cross the saturation line)",
                         fix="omit pressure (1 atm) or use fluids.water_properties for saturated states",
                         field="pressure")
    start = _GAS_GRID.get(gas, 200.0)
    ta = start + 25.0 * math.floor((t - start) / 25.0 + 1e-12)
    tb = ta + 25.0
    ra = tbl.lookup({"gas": gas}, ta, ["rho"])["values"]["rho"]["value"]
    if abs(t - ta) < 1e-9:
        rho1 = ra
    else:
        rb = tbl.lookup({"gas": gas}, tb, ["rho"])["values"]["rho"]["value"]
        rho1 = (ra * ta + (t - ta) / (tb - ta) * (rb * tb - ra * ta)) / t
    v = {c: x["value"] for c, x in tbl.lookup({"gas": gas}, t, ["mu", "cp", "k"])["values"].items()}
    if gas == "carbon_dioxide" and t <= CO2_SAT_T_MAX:
        # below its critical temperature (304.13 K) CO2 condenses at p_sat(T); within the 1000 kPa input cap that
        # happens only below ~233 K, which the 220-250 K saturation table covers
        p_sat = get_table("fluids.co2_saturation").lookup({}, t, ["p_sat"])["values"]["p_sat"]["value"]
        if pressure >= p_sat:
            raise RangeError(f"carbon dioxide at {t:g} K and {pressure:g} kPa is LIQUID: its saturation pressure at "
                             f"this temperature is {p_sat:.4g} kPa (NIST), so the gas properties do not apply",
                             fix=f"use a pressure below {p_sat:.4g} kPa or a temperature where p_sat exceeds the "
                                 "pressure (above ~233 K for 10 bar); for liquid CO2 use a real-fluid source "
                                 "such as the NIST WebBook", field="pressure")
        if pressure > 0.8 * p_sat:
            warns.append(f"CO2 is within 20% of its saturation pressure ({p_sat:.4g} kPa at {t:g} K): slight "
                         "cooling or compression condenses it; near saturation the density given here is up to ~12% "
                         "low and cp up to ~23% low (vs NIST)")
    rho = rho1 * pressure / 101.325
    if pressure > 101.325 + 1e-9:
        (r5, c5, k5), (r10, c10, k10) = _SCALING_DEV[gas]
        warns.append(f"density scaled ideally from 1 atm to {pressure:g} kPa; mu, k, cp are the 1 atm values. "
                     f"Measured against NIST over this table's range, {gas} is off by up to {r5}% (density), "
                     f"{c5}% (cp), {k5}% (k) at <= 5 bar and {r10}%, {c10}%, {k10}% at <= 10 bar (worst at the "
                     "lowest temperature)")
    elif pressure < 101.325 - 1e-9:
        warns.append(f"density scaled ideally from 1 atm to {pressure:g} kPa (below 1 atm the gas is closer to "
                     "ideal; the scaled density is at most ~1.3% high, CO2 at 225 K); mu, k, cp are the 1 atm values")
    return {"density": rho, "dynamic_viscosity": v["mu"], "kinematic_viscosity": v["mu"] / rho, "cp": v["cp"],
            "thermal_conductivity": v["k"], "prandtl": v["cp"] * 1000.0 * v["mu"] / v["k"], "_warnings": warns}


# =====================================================================================================================
@calculator(
    id="air_properties",
    title="Dry air properties: density, viscosity, conductivity, speed of sound (T, p)",
    description="Dry air as an ideal gas with the US Standard Atmosphere 1976 formulas: density from p and T, "
                "Sutherland viscosity, thermal conductivity, kinematic viscosity and speed of sound.",
    inputs=[Input("t", "K", "air temperature (absolute)", min=170, max=1000,
                  range_note="Sutherland's law for air is good to about 2% over 170-1900 K (White, Viscous Fluid "
                             "Flow 3e Table 1-2); upper limit kept at 1000 K for the conductivity formula"),
            Input("pressure", "kPa", "absolute air pressure", gt=0, max=2000, default="101.325 kPa",
                  default_note="standard atmosphere 101.325 kPa (exact)",
                  range_note="ideal-gas density; above ~20 bar real-gas effects exceed 1%")],
    outputs=[Output("density", "kg/m^3", "density rho = p M0/(R* T)"),
             Output("dynamic_viscosity", "Pa*s", "dynamic viscosity (Sutherland)"),
             Output("kinematic_viscosity", "m^2/s", "kinematic viscosity mu/rho"),
             Output("thermal_conductivity", "W/(m*K)", "thermal conductivity"),
             Output("sound_speed", "m/s", "speed of sound sqrt(gamma R* T / M0)")],
    formula=[("rho = p M0 / (R* T),  M0 = 28.9644e-3 kg/mol, R* = 8.31432 J/(mol K)", USSA_GAS),
             ("mu = 1.458e-6 T^1.5 / (T + 110.4)   [Pa s, T in K]", USSA_GAS),
             ("k = 2.64638e-3 T^1.5 / (T + 245.4 * 10^(-12/T))   [W/(m K)]", USSA_GAS),
             ("a = sqrt(1.4 R* T / M0)", USSA_GAS), ("nu = mu / rho", VISC_DEF)],
    assumptions=["dry air (humidity ignored; moist air is slightly less dense)", "ideal gas",
                 "viscosity and conductivity independent of pressure"],
    citations=[USSA_GAS, SUTHERLAND_RANGE],
    confidence="high",
    accuracy="viscosity ~2% over 170-1900 K (Sutherland); density exact for an ideal gas",
    tags=["air", "properties", "density", "viscosity", "kinematic viscosity", "speed of sound", "sutherland",
          "conductivity", "dry air"],
    golden=[
        Golden({"t": "288.15 K"}, {"density": 1.2250, "dynamic_viscosity": 1.7894e-5, "kinematic_viscosity": 1.4607e-5,
                                   "thermal_conductivity": 2.5326e-2, "sound_speed": 340.294},
               tol={"density": 5e-5, "dynamic_viscosity": 5e-5, "kinematic_viscosity": 5e-5,
                    "thermal_conductivity": 5e-5, "sound_speed": 2e-6}, kind="published",
               source="US Standard Atmosphere 1976, sea-level values: rho = 1.2250 kg/m^3, mu = 1.7894e-5 Pa s, "
                      "nu = 1.4607e-5 m^2/s, k = 2.5326e-2 W/(m K), a = 340.294 m/s"),
        Golden({"t": "20 degC", "pressure": "1 atm"},
               {"density": 1.2041054, "dynamic_viscosity": 1.8134059e-5, "sound_speed": 343.23381},
               rel_tol=1e-6, kind="hand",
               source="hand: T = 293.15 K; rho = 101325*0.0289644/(8.31432*293.15) = 1.2041054 kg/m^3; "
                      "mu = 1.458e-6*293.15^1.5/(293.15+110.4) = 1.8134059e-5 Pa s; "
                      "a = sqrt(1.4*8.31432*293.15/0.0289644) = 343.23381 m/s"),
        Golden({"t": "100 K"}, raises="RangeError", kind="hand", source="below 170 K (Sutherland range) -> refused"),
    ],
)
def air_properties(t, pressure):
    p = pressure * 1000.0
    rho = p * M0 / (R_STAR * t)
    mu = _air_mu(t)
    return {"density": rho, "dynamic_viscosity": mu, "kinematic_viscosity": mu / rho,
            "thermal_conductivity": _air_k(t), "sound_speed": math.sqrt(GAMMA_AIR * R_STAR * t / M0)}


# =====================================================================================================================
def _ussa_bases():
    gmr = constants.G0 * M0 / R_STAR * 1000.0          # K per km' (hydrostatic constant)
    t_b, p_b = [288.15], [101325.0]
    for i in range(len(_LAYERS) - 1):
        hb, lapse = _LAYERS[i]
        ht = _LAYERS[i + 1][0]
        tt = t_b[-1] + lapse * (ht - hb)
        if lapse == 0:
            pt = p_b[-1] * math.exp(-gmr * (ht - hb) / t_b[-1])
        else:
            pt = p_b[-1] * (t_b[-1] / tt) ** (gmr / lapse)
        t_b.append(tt)
        p_b.append(pt)
    return gmr, t_b, p_b


@calculator(
    id="standard_atmosphere",
    title="US Standard Atmosphere 1976: T, p, density, speed of sound vs altitude (to 80 km)",
    description="Temperature, pressure, density, speed of sound, viscosity and gravity of the US Standard "
                "Atmosphere 1976 (= ISO 2533 / ICAO below 32 km) at a geometric or geopotential altitude from "
                "-5 km to 80 km. Use for altitude derating of fans, engines, drones and pressure sensors.",
    inputs=[Input("altitude", "m", "altitude above mean sea level", min=-5000, max=80000,
                  range_note="USSA-1976 tables start at -5 km; above 80 km the molecular-weight correction (not "
                             "implemented) applies"),
            Input("altitude_type", description="how the altitude is measured", default="geometric",
                  default_note="ordinary (geometric) height above sea level",
                  choices={"geometric": "ordinary height Z", "geopotential": "geopotential height H"})],
    outputs=[Output("temperature", "K", "air temperature"),
             Output("pressure", "Pa", "absolute pressure"),
             Output("density", "kg/m^3", "air density"),
             Output("sound_speed", "m/s", "speed of sound"),
             Output("dynamic_viscosity", "Pa*s", "dynamic viscosity (Sutherland)"),
             Output("kinematic_viscosity", "m^2/s", "kinematic viscosity"),
             Output("gravity", "m/s^2", "acceleration of gravity at that height"),
             Output("pressure_ratio", "1", "p / p0 (p0 = 101325 Pa)"),
             Output("density_ratio", "1", "rho / rho0 (rho0 = 1.225 kg/m^3)")],
    formula=[("H = r0 Z / (r0 + Z), r0 = 6356766 m", USSA_LAYERS),
             ("T = T_b + L_b (H - H_b) with layer bases H_b = 0, 11, 20, 32, 47, 51, 71 km' and L_b = -6.5, 0, "
              "+1.0, +2.8, 0, -2.8, -2.0 K/km'", USSA_LAYERS),
             ("p = p_b (T_b/T)^(g0 M0/(R* L_b)) if L_b != 0; p = p_b exp(-g0 M0 (H - H_b)/(R* T_b)) if L_b = 0",
              USSA_LAYERS),
             ("rho = p M0/(R* T); a = sqrt(1.4 R* T/M0); mu = 1.458e-6 T^1.5/(T + 110.4)", USSA_GAS),
             ("g = g0 (r0/(r0 + Z))^2", USSA_LAYERS)],
    assumptions=["standard day (no weather, humidity or seasonal variation)", "dry air with constant composition "
                 "below 80 km (M = M0)"],
    citations=[USSA_LAYERS, USSA_GAS],
    confidence="high",
    tags=["atmosphere", "altitude", "standard atmosphere", "isa", "icao", "air density", "pressure altitude",
          "elevation", "derating", "drone", "aircraft", "barometric"],
    golden=[
        Golden({"altitude": "1000 m"}, {"temperature": 281.651, "pressure": 8.9876e4, "density": 1.1117},
               tol={"temperature": 2e-6, "pressure": 5e-5, "density": 5e-5}, kind="published",
               source="US Standard Atmosphere 1976, Table I (geometric altitude 1000 m): T = 281.651 K, "
                      "P = 8.9876E+04 Pa, rho = 1.1117E+00 kg/m^3"),
        Golden({"altitude": "10 km"}, {"temperature": 223.252, "pressure": 2.6500e4, "density": 0.41351},
               tol={"temperature": 2e-6, "pressure": 5e-5, "density": 5e-5}, kind="published",
               source="US Standard Atmosphere 1976, Table I (10000 m): T = 223.252 K, P = 2.6500E+04 Pa, "
                      "rho = 4.1351E-01 kg/m^3"),
        Golden({"altitude": "20000 m"}, {"temperature": 216.650, "pressure": 5.5293e3, "density": 8.8910e-2},
               tol={"temperature": 2e-6, "pressure": 5e-5, "density": 5e-5}, kind="published",
               source="US Standard Atmosphere 1976, Table I (20000 m): T = 216.650 K, P = 5.5293E+03 Pa, "
                      "rho = 8.8910E-02 kg/m^3"),
        Golden({"altitude": "11 km", "altitude_type": "geopotential"}, {"temperature": 216.65, "pressure": 22632.06},
               rel_tol=1e-6, kind="standard",
               source="US Standard Atmosphere 1976, Table 4: base of layer 1 at H = 11 km': T = 216.65 K, "
                      "P = 22632.06 Pa"),
        Golden({"altitude": "0 m"}, {"pressure": 101325.0, "density": 1.2250, "sound_speed": 340.294,
                                     "gravity": 9.80665},
               tol={"density": 5e-5, "sound_speed": 2e-6}, kind="published",
               source="US Standard Atmosphere 1976 sea level: P0 = 101325 Pa, rho0 = 1.2250 kg/m^3, "
                      "a0 = 340.294 m/s, g0 = 9.80665 m/s^2"),
        Golden({"altitude": "90 km"}, raises="RangeError", kind="hand", source="above 80 km -> refused"),
    ],
)
def standard_atmosphere(altitude, altitude_type):
    gmr, t_b, p_b = _ussa_bases()
    if altitude_type == "geometric":
        z = altitude
        h = R0_EARTH * z / (R0_EARTH + z)
    else:
        h = altitude
        z = R0_EARTH * h / (R0_EARTH - h)
        if z > 80000.0:
            raise RangeError(f"geopotential altitude {h:.0f} m is above 80 km geometric",
                             fix="use an altitude up to ~79 km geopotential", field="altitude")
    hk = h / 1000.0
    i = 0
    while i < len(_LAYERS) - 2 and hk > _LAYERS[i + 1][0]:
        i += 1
    hb, lapse = _LAYERS[i]
    t = t_b[i] + lapse * (hk - hb)
    if lapse == 0:
        p = p_b[i] * math.exp(-gmr * (hk - hb) / t_b[i])
    else:
        p = p_b[i] * (t_b[i] / t) ** (gmr / lapse)
    rho = p * M0 / (R_STAR * t)
    mu = _air_mu(t)
    rho0 = 101325.0 * M0 / (R_STAR * 288.15)
    return {"temperature": t, "pressure": p, "density": rho, "sound_speed": math.sqrt(GAMMA_AIR * R_STAR * t / M0),
            "dynamic_viscosity": mu, "kinematic_viscosity": mu / rho,
            "gravity": constants.G0 * (R0_EARTH / (R0_EARTH + z)) ** 2, "pressure_ratio": p / 101325.0,
            "density_ratio": rho / rho0}


# =====================================================================================================================
@calculator(
    id="viscosity_conversion",
    title="Dynamic <-> kinematic viscosity (nu = mu / rho), solve for the missing one",
    description="Converts between dynamic viscosity mu (Pa s, cP) and kinematic viscosity nu (m^2/s, cSt) using "
                "the density. Give exactly two of: dynamic_viscosity, kinematic_viscosity, density.",
    inputs=[Input("dynamic_viscosity", "Pa*s", "dynamic (absolute) viscosity mu, e.g. '1 cP'", optional=True, gt=0),
            Input("kinematic_viscosity", "m^2/s", "kinematic viscosity nu, e.g. '1 cSt'", optional=True, gt=0),
            Input("density", "kg/m^3", "fluid density", optional=True, gt=0, max=25000,
                  range_note="no fluid is denser than ~25000 kg/m^3")],
    outputs=[Output("dynamic_viscosity", "Pa*s", "dynamic viscosity mu"),
             Output("kinematic_viscosity", "m^2/s", "kinematic viscosity nu"),
             Output("density", "kg/m^3", "density")],
    formula=["nu = mu / rho"],
    assumptions=["Newtonian fluid (a single viscosity value)"],
    citations=[VISC_DEF],
    confidence="high",
    constraints=[Constraint.exactly(2, ["dynamic_viscosity", "kinematic_viscosity", "density"])],
    tags=["viscosity", "kinematic viscosity", "dynamic viscosity", "centipoise", "centistokes", "cp", "cst",
          "convert", "oil"],
    golden=[
        Golden({"dynamic_viscosity": "1.0016 cP", "density": "998.16 kg/m^3"}, {"kinematic_viscosity": 1.0034463e-6},
               rel_tol=1e-7, kind="hand",
               source="hand: NIST water at 20 degC, nu = 1.0016e-3/998.16 = 1.0034463e-6 m^2/s"),
        Golden({"kinematic_viscosity": "0.00001 m^2/s", "density": "900 kg/m^3"}, {"dynamic_viscosity": 0.009},
               rel_tol=1e-12, kind="hand",
               source="hand: White 8e Example 6.6 oil (rho = 900 kg/m^3, nu = 1e-5 m^2/s): mu = 900*1e-5 = 0.009 Pa s"),
        Golden({"dynamic_viscosity": "0.009 Pa*s", "kinematic_viscosity": "10 cSt"}, {"density": 900.0},
               rel_tol=1e-12, kind="hand", source="hand: rho = mu/nu = 0.009/1e-5 = 900 kg/m^3 (10 cSt = 1e-5 m^2/s)"),
        Golden({"dynamic_viscosity": "1 cP"}, raises="InputError", kind="hand",
               source="only one of the three values given -> refused (need exactly two)"),
    ],
)
def viscosity_conversion(dynamic_viscosity, kinematic_viscosity, density):
    if dynamic_viscosity is None:
        dynamic_viscosity = kinematic_viscosity * density
    elif kinematic_viscosity is None:
        kinematic_viscosity = dynamic_viscosity / density
    else:
        density = dynamic_viscosity / kinematic_viscosity
        if density > 25000:
            raise RangeError(f"implied density {density:.4g} kg/m^3 is not physical", fix="check the viscosity units")
    return {"dynamic_viscosity": dynamic_viscosity, "kinematic_viscosity": kinematic_viscosity, "density": density}
