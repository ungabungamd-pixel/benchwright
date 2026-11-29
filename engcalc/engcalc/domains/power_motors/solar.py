"""Solar photovoltaic basics: module output at real irradiance and temperature (NOCT cell-temperature model),
array sizing from daily energy and peak sun hours, off-grid battery bank sizing for days of autonomy, and the
cold-weather open-circuit string voltage check.

The STC and NOCT reference conditions are read from table power_motors.pv_rating_conditions.
"""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, calculator, get_table

from ._refs import IEC60904, IEC61215, NEC690, PVPMC_NOCT, PVWATTS, SANDIA_SAPV

_REL_EPS = 1e-9   # relative tolerance for "at the limit" comparisons (floating-point round-off only)


def _cond(name: str, col: str) -> float:
    return get_table("power_motors.pv_rating_conditions").value(col, {"condition": name})


@calculator(
    id="pv_module_output",
    title="Solar panel (PV module) power at real irradiance and temperature (NOCT model)",
    description="Cell temperature from the module NOCT and the DC output power of a PV module at a given "
                "plane-of-array irradiance and ambient temperature, from its STC power rating and maximum-power "
                "temperature coefficient.",
    inputs=[
        Input("p_stc", "W", "nameplate maximum power at STC (1000 W/m^2, 25 degC cell)", gt=0),
        Input("irradiance", "W/m^2", "irradiance in the plane of the module", min=0, max=1500,
              range_note="terrestrial plane-of-array irradiance does not exceed ~1500 W/m^2"),
        Input("t_ambient", "degC", "ambient air temperature", min=-60, max=60),
        Input("noct", "degC", "module NOCT from the datasheet", min=25, max=80,
              range_note="NOCT of flat-plate modules lies well inside 25-80 degC"),
        Input("gamma_pmax", "1/K", "temperature coefficient of maximum power (datasheet, e.g. '-0.37 %/K')",
              min="-2 %/K", max=0, range_note="crystalline/thin-film Pmax coefficients are negative, "
                                              "a few tenths of a percent per K"),
    ],
    outputs=[Output("cell_temperature", "degC", "estimated cell temperature"),
             Output("power", "W", "estimated DC output power at the maximum power point"),
             Output("temperature_factor", "1", "1 + gamma (T_cell - 25 degC)"),
             Output("irradiance_ratio", "1", "irradiance / 1000 W/m^2")],
    formula=[("T_cell = T_amb + (NOCT - 20 degC) * G / (800 W/m^2)", PVPMC_NOCT),
             ("P = P_stc * (G / 1000 W/m^2) * (1 + gamma (T_cell - 25 degC))", PVWATTS)],
    assumptions=["open-rack mounting near the NOCT wind speed (roof-mounted modules run hotter)",
                 "power proportional to irradiance (low-light efficiency changes neglected)",
                 "the (1 - eta/tau_alpha) factor of the full NOCT model is dropped: cell temperature slightly "
                 "overestimated, i.e. conservative", "DC power before wiring, soiling, mismatch and inverter losses"],
    citations=[PVPMC_NOCT, PVWATTS, IEC61215, IEC60904],
    confidence="medium",
    accuracy="cell temperature within a few K for open-rack modules; a simple engineering model, not a bankable "
             "yield simulation",
    tags=["solar panel", "pv module", "solar power", "noct", "stc", "cell temperature", "temperature coefficient",
          "photovoltaic", "irradiance"],
    golden=[
        Golden({"p_stc": "100 W", "irradiance": "1000 W/m^2", "t_ambient": "25 degC", "noct": "45 degC",
                "gamma_pmax": "-0.4 %/K"},
               {"cell_temperature": 56.25, "temperature_factor": 0.875, "power": 87.5},
               source="hand: Tc = 25 + (45 - 20)*1000/800 = 56.25 degC; f = 1 - 0.004*31.25 = 0.875; P = 100*1*0.875 "
                      "= 87.5 W", kind="hand"),
        Golden({"p_stc": "300 W", "irradiance": "800 W/m^2", "t_ambient": "20 degC", "noct": "45 degC",
                "gamma_pmax": "-0.37 %/degC"},
               {"cell_temperature": 45.0, "temperature_factor": 0.926, "power": 222.24},
               source="hand: at the NOCT conditions Tc = NOCT = 20 + 25*800/800 = 45 degC; f = 1 - 0.0037*20 = 0.926; "
                      "P = 300*0.8*0.926 = 222.24 W", kind="hand"),
    ],
)
def pv_module_output(p_stc, irradiance, t_ambient, noct, gamma_pmax):
    g_noct = _cond("noct", "irradiance")
    t_noct_amb = _cond("noct", "temperature")
    g_stc = _cond("stc", "irradiance")
    t_stc = _cond("stc", "temperature")
    tc = t_ambient + (noct - t_noct_amb) * irradiance / g_noct
    ft = 1.0 + gamma_pmax * (tc - t_stc)
    gr = irradiance / g_stc
    return {"cell_temperature": tc, "power": p_stc * gr * max(ft, 0.0), "temperature_factor": ft,
            "irradiance_ratio": gr}


@calculator(
    id="pv_array_sizing",
    title="Solar array size for a daily energy, or daily energy of an array (peak sun hours)",
    description="Required PV array rating (W at STC) to supply a daily energy, or the daily energy an array "
                "delivers, from the site's peak sun hours and an overall system derate. Give exactly one of "
                "daily_energy and array_power.",
    inputs=[
        Input("daily_energy", "Wh", "energy needed (or delivered) per day, e.g. '1200 Wh' for 1.2 kWh/day",
              optional=True, gt=0),
        Input("array_power", "W", "PV array rating at STC", optional=True, gt=0),
        Input("peak_sun_hours", "h", "peak sun hours per day = daily insolation in kWh/m^2 / 1 kW/m^2 (for the "
                                     "design month, tilted plane)", gt=0, max=12,
              range_note="daily insolation never exceeds ~12 kWh/m^2"),
        Input("system_derate", "1", "overall system efficiency factor from your loss budget (temperature, wiring, "
                                    "soiling, controller, battery), as a fraction", gt=0, max=1,
              range_note="a fraction between 0 and 1 (pass '75 %' or 0.75)"),
    ],
    outputs=[Output("array_power", "W", "array rating at STC"),
             Output("daily_energy", "Wh", "energy per day")],
    formula=[("E_day = P_array * PSH * derate", SANDIA_SAPV), "P_array = E_day / (PSH * derate)"],
    assumptions=["PSH for the worst (design) month in the array plane", "derate lumps all system losses"],
    citations=[SANDIA_SAPV, IEC60904],
    confidence="medium",
    accuracy="first-order sizing method; monthly weather variation dominates the uncertainty",
    tags=["solar", "pv array sizing", "peak sun hours", "off grid", "solar panel size", "daily energy",
          "how many panels"],
    constraints=[Constraint.exactly(1, ["daily_energy", "array_power"])],
    golden=[
        Golden({"daily_energy": "1200 Wh", "peak_sun_hours": "4 h", "system_derate": "75 %"}, {"array_power": 400.0},
               source="hand: P = 1200/(4*0.75) = 400 W", kind="hand"),
        Golden({"array_power": "300 W", "peak_sun_hours": "5.5 h", "system_derate": 0.8}, {"daily_energy": 1320.0},
               source="hand: E = 300*5.5*0.8 = 1320 Wh", kind="hand"),
    ],
)
def pv_array_sizing(daily_energy, array_power, peak_sun_hours, system_derate):
    if array_power is None:
        array_power = daily_energy / (peak_sun_hours * system_derate)
    else:
        daily_energy = array_power * peak_sun_hours * system_derate
    return {"array_power": array_power, "daily_energy": daily_energy}


@calculator(
    id="battery_bank_autonomy",
    title="Off-grid battery bank capacity for days of autonomy (solar storage sizing)",
    description="Battery capacity (Ah at the bank voltage) needed to supply a daily energy for a number of days "
                "without sun, within an allowed depth of discharge and with a discharge-path efficiency.",
    inputs=[
        Input("daily_energy", "Wh", "energy drawn from the battery per day", gt=0),
        Input("days_autonomy", "1", "days of autonomy (days without charging), plain number", gt=0, max=60),
        Input("battery_voltage", "V", "nominal battery bank voltage (12, 24, 48 V ...)", gt=0),
        Input("depth_of_discharge", "1", "maximum allowed depth of discharge (fraction, e.g. '50 %')", gt=0, max=1,
              range_note="a fraction between 0 and 1"),
        Input("efficiency", "1", "efficiency of the path battery -> loads (inverter, wiring), fraction", default=1.0,
              gt=0, max=1, default_note="1 = DC loads directly on the battery"),
    ],
    outputs=[Output("capacity", "Ah", "required bank capacity at the bank voltage"),
             Output("nameplate_energy", "Wh", "bank nameplate energy V x C"),
             Output("energy_delivered", "Wh", "energy delivered to the loads over the autonomy period")],
    formula=[("C = E_day * days / (V * DoD * eta)", SANDIA_SAPV)],
    assumptions=["capacity at the rate and temperature of use (derate cold or high-rate operation separately)",
                 "no charging during the autonomy days"],
    citations=[SANDIA_SAPV],
    confidence="medium",
    tags=["battery bank", "off grid", "solar battery", "days of autonomy", "depth of discharge", "storage sizing"],
    golden=[
        Golden({"daily_energy": "1200 Wh", "days_autonomy": 3, "battery_voltage": "24 V",
                "depth_of_discharge": "50 %"},
               {"capacity": 300.0, "nameplate_energy": 7200.0, "energy_delivered": 3600.0},
               source="hand: C = 1200*3/(24*0.5*1) = 300 Ah; 24*300 = 7200 Wh", kind="hand"),
        Golden({"daily_energy": "500 Wh", "days_autonomy": 2, "battery_voltage": "12 V",
                "depth_of_discharge": "80 %", "efficiency": "90 %"},
               {"capacity": 115.7407407},
               source="hand: C = 500*2/(12*0.8*0.9) = 1000/8.64 = 115.741 Ah", kind="hand"),
    ],
)
def battery_bank_autonomy(daily_energy, days_autonomy, battery_voltage, depth_of_discharge, efficiency):
    e = daily_energy * days_autonomy
    c = e / (battery_voltage * depth_of_discharge * efficiency)
    return {"capacity": c, "nameplate_energy": c * battery_voltage, "energy_delivered": e}


@calculator(
    id="pv_string_voltage",
    title="PV string open-circuit voltage at the coldest temperature vs inverter/MPPT max voltage",
    description="Module and string open-circuit voltage corrected to the lowest expected temperature with the "
                "Voc temperature coefficient, the maximum number of modules in series for a controller or "
                "inverter input voltage limit, and whether the given string is within it.",
    inputs=[
        Input("voc_stc", "V", "module open-circuit voltage at STC (datasheet)", gt=0),
        Input("beta_voc", "1/K", "temperature coefficient of Voc (datasheet, e.g. '-0.30 %/K')", min="-1 %/K",
              max=0, range_note="Voc coefficients are negative, a few tenths of a percent per K"),
        Input("t_min", "degC", "lowest expected ambient temperature at the site (cells equal ambient at dawn)",
              min=-60, max=40),
        Input("modules_series", "1", "number of modules in series in the string", integer=True, min=1, max=200),
        Input("max_input_voltage", "V", "maximum input voltage of the charge controller / inverter", gt=0),
    ],
    outputs=[Output("voc_module_cold", "V", "module Voc at t_min"),
             Output("voc_string_cold", "V", "string Voc at t_min"),
             Output("max_modules_series", "1", "largest number of modules in series within the limit", integer=True),
             Output("within_limit", "bool", "true if the string Voc at t_min is within max_input_voltage")],
    formula=[("Voc(T) = Voc_stc * (1 + beta (T - 25 degC))", NEC690), "Voc_string = N * Voc(T_min)",
             "N_max = floor(V_max / Voc(T_min)); within_limit = Voc_string <= V_max (both with a 1e-9 relative "
             "tolerance, so a string exactly at the limit passes)"],
    assumptions=["cell temperature equals the minimum ambient (dawn, no irradiance heating)", "linear temperature "
                 "coefficient"],
    citations=[NEC690, IEC60904],
    confidence="medium",
    tags=["solar", "string voltage", "voc", "cold temperature", "mppt", "inverter", "modules in series", "nec 690.7"],
    golden=[
        Golden({"voc_stc": "40 V", "beta_voc": "-0.30 %/K", "t_min": "-10 degC", "modules_series": 3,
                "max_input_voltage": "150 V"},
               {"voc_module_cold": 44.2, "voc_string_cold": 132.6, "max_modules_series": 3, "within_limit": True},
               source="hand: 40*(1 + (-0.003)*(-35)) = 40*1.105 = 44.2 V; 3*44.2 = 132.6 V; floor(150/44.2 = 3.39) = 3",
               kind="hand"),
        Golden({"voc_stc": "22 V", "beta_voc": "-0.35 %/K", "t_min": "-20 degC", "modules_series": 5,
                "max_input_voltage": "100 V"},
               {"voc_module_cold": 25.465, "voc_string_cold": 127.325, "max_modules_series": 3, "within_limit": False},
               source="hand: 22*(1 + 0.0035*45) = 22*1.1575 = 25.465 V; 5*25.465 = 127.325 V > 100 V; floor(100/25.465 "
                      "= 3.93) = 3", kind="hand"),
        Golden({"voc_stc": "40 V", "beta_voc": "-0.30 %/K", "t_min": "-10 degC", "modules_series": 3,
                "max_input_voltage": "132.6 V"},
               {"voc_string_cold": 132.6, "max_modules_series": 3, "within_limit": True},
               source="hand: 3*40*1.105 = 132.6 V, exactly AT the 132.6 V limit (allowed, <=); floor(132.6/44.2) = "
                      "floor(3) = 3", kind="hand"),
        Golden({"voc_stc": "36 V", "beta_voc": "-0.30 %/K", "t_min": "-15 degC", "modules_series": 4,
                "max_input_voltage": "161.28 V"},
               {"voc_module_cold": 40.32, "max_modules_series": 4, "within_limit": True},
               source="hand: 36*(1 + 0.003*40) = 36*1.12 = 40.32 V; 4*40.32 = 161.28 V = limit; floor(4) = 4",
               kind="hand"),
    ],
)
def pv_string_voltage(voc_stc, beta_voc, t_min, modules_series, max_input_voltage):
    t_stc = _cond("stc", "temperature")
    vm = voc_stc * (1.0 + beta_voc * (t_min - t_stc))
    vs = modules_series * vm
    # relative tolerance: a string exactly AT the limit (132.6 V vs 132.6 V) must not fail on float round-off
    ok = vs <= max_input_voltage * (1.0 + _REL_EPS)
    n_max = int(math.floor(max_input_voltage / vm * (1.0 + _REL_EPS)))
    w = [] if ok else [f"string Voc {vs:.4g} V at {t_min:g} degC exceeds the {max_input_voltage:g} V input limit: "
                       f"the controller/inverter can be damaged; use at most {n_max} modules in series"]
    if n_max < 1:
        w.append(f"even one module ({vm:.4g} V at {t_min:g} degC) exceeds the {max_input_voltage:g} V input limit")
    return {"voc_module_cold": vm, "voc_string_cold": vs, "max_modules_series": n_max, "within_limit": ok,
            "_warnings": w}
