"""Battery calculators: runtime, C-rate, Peukert, pack layout and design, Thevenin model, internal resistance,
charge time, duty-cycle battery life, pack voltage window and supercapacitor hold-up.

Capacities are in Ah (users may pass mAh), energies in Wh, runtimes in h. Fractions (depth of discharge,
efficiency, state of charge) are pure numbers 0..1: pass '80 %' or 0.8.
"""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, TableError, calculator, convert, get_table

from ._refs import (EM_EFF, IEC61434, IEC61960, LINDEN_CH1, LINDEN_CH3, LINDEN_CH5, LINDEN_CH26, NR_CAP, NR_OHM,
                    NR_THEVENIN, PEUKERT)

_EPS = 1e-9


def _ceil(x: float) -> int:
    """ceil() that ignores floating-point noise just above an integer (6.0000000001 -> 6)."""
    return int(math.ceil(x - _EPS))


def _frac(name: str, desc: str, default: float | None = None, note: str = "", **kw) -> Input:
    """A fraction 0..1 input (unit '1'); '80 %' or 0.8 are both accepted, 80 is refused with a hint."""
    extra = {"default": default, "default_note": note} if default is not None else {}
    return Input(name, "1", desc, gt=kw.pop("gt", 0), max=kw.pop("max", 1),
                 range_note=kw.pop("range_note", "a fraction between 0 and 1 (pass '80 %' or 0.8)"), **extra, **kw)


# =============================================================================================================
@calculator(
    id="battery_runtime",
    title="Battery runtime, capacity or current (Ah / A / h, solve for the missing one)",
    description="Runtime of a battery at a constant average current, or the capacity needed for a runtime, or "
                "the current allowed for a runtime. Give exactly two of capacity, current and runtime. Also "
                "returns the C-rate (current as a multiple of the 1-hour rate It = Cn / 1 h).",
    inputs=[
        Input("capacity", "Ah", "rated capacity of the battery or pack (e.g. '2000 mAh')", optional=True, gt=0),
        Input("current", "A", "average current drawn from the battery", optional=True, gt=0),
        Input("runtime", "h", "runtime (discharge time) at that current", optional=True, gt=0),
        _frac("usable_fraction", "fraction of the rated capacity that may be used (depth of discharge), e.g. '80 %'",
              1.0, "1 = the full rated capacity with no reserve; pass e.g. '80 %' to keep a reserve"),
    ],
    outputs=[
        Output("capacity", "Ah", "rated capacity"),
        Output("current", "A", "average discharge current"),
        Output("runtime", "h", "runtime"),
        Output("c_rate", "1", "discharge rate as a multiple of It = Cn/1 h (1 = '1C')"),
    ],
    formula=["runtime = capacity * usable_fraction / current", "C-rate = current / (capacity / 1 h)"],
    assumptions=["constant (or time-averaged) discharge current",
                 "the rated capacity is delivered at this rate (rated capacity is usually specified at a low "
                 "rate such as C/5 to C/20; at higher rates less is delivered, see battery_peukert_runtime)",
                 "room temperature; no self-discharge"],
    citations=[LINDEN_CH1, IEC61434, LINDEN_CH3],
    confidence="high",
    tags=["battery", "runtime", "battery life", "capacity", "mAh", "Ah", "discharge time", "how long",
          "last", "lasts", "last long", "c rate", "depth of discharge", "lipo", "li-ion"],
    constraints=[Constraint.exactly(2, ["capacity", "current", "runtime"])],
    golden=[
        Golden({"capacity": "2000 mAh", "current": "200 mA"}, {"runtime": 10.0, "c_rate": 0.1},
               source="hand: runtime = 2.0 Ah * 1 / 0.2 A = 10 h; C-rate = 0.2 A / (2.0 Ah / 1 h) = 0.1",
               kind="hand"),
        Golden({"capacity": "10 Ah", "runtime": "5 h", "usable_fraction": "80 %"}, {"current": 1.6, "c_rate": 0.16},
               source="hand: current = 10 Ah * 0.8 / 5 h = 1.6 A; C-rate = 1.6/10 = 0.16", kind="hand"),
        Golden({"current": "0.5 A", "runtime": "90 min"}, {"capacity": 0.75, "c_rate": 0.5 / 0.75},
               source="hand: capacity = 0.5 A * 1.5 h / 1 = 0.75 Ah; C-rate = 0.5/0.75 = 0.6667", kind="hand"),
        Golden({"capacity": "2 Ah", "current": "1 A", "runtime": "2 h"}, raises="InputError",
               source="all three given: exactly two are required", kind="hand"),
        Golden({"capacity": 2, "current": "1 A"}, raises="InputError",
               source="a bare number for capacity is refused (no unit)", kind="hand"),
    ],
)
def battery_runtime(capacity, current, runtime, usable_fraction):
    if runtime is None:
        runtime = capacity * usable_fraction / current
    elif current is None:
        current = capacity * usable_fraction / runtime
    else:
        capacity = current * runtime / usable_fraction
    c_rate = current / capacity
    w = []
    if c_rate > 1.0:
        w.append(f"discharge at {c_rate:.3g}C: most batteries deliver less than their rated capacity above 1C "
                 "(Linden 4e Ch. 3); use battery_peukert_runtime or the datasheet discharge curve")
    return {"capacity": capacity, "current": current, "runtime": runtime, "c_rate": c_rate, "_warnings": w}


# =============================================================================================================
@calculator(
    id="battery_runtime_power",
    title="Battery runtime for a constant-power load (Wh, through a converter)",
    description="Runtime of a battery feeding a constant-power load, optionally through a regulator, inverter or "
                "DC-DC converter of given efficiency. Also returns stored energy (Wh) and battery current.",
    inputs=[
        Input("voltage", "V", "nominal battery (pack) voltage", gt=0),
        Input("capacity", "Ah", "rated capacity of the battery or pack", gt=0),
        Input("load_power", "W", "power drawn by the load (at the converter output)", gt=0),
        _frac("efficiency", "efficiency of the converter between battery and load, e.g. '90 %'", 1.0,
              "1 = load connected directly to the battery; pass the converter efficiency otherwise"),
        _frac("usable_fraction", "fraction of the rated capacity that may be used (depth of discharge)", 1.0,
              "1 = the full rated capacity with no reserve"),
    ],
    outputs=[
        Output("energy", "Wh", "stored energy = nominal voltage x rated capacity"),
        Output("usable_energy", "Wh", "energy that may be used = energy x usable_fraction"),
        Output("runtime", "h", "runtime at the load power"),
        Output("battery_current", "A", "average battery current = P_load / (efficiency x V)"),
    ],
    formula=["E = V * C", "E_usable = E * usable_fraction", "runtime = E_usable * efficiency / P_load",
             "I_batt = P_load / (efficiency * V)"],
    assumptions=["constant load power and constant converter efficiency",
                 "battery voltage taken as its nominal value for the whole discharge",
                 "rated capacity delivered at this rate"],
    citations=[LINDEN_CH1, EM_EFF],
    confidence="high",
    tags=["battery", "runtime", "watt hours", "Wh", "power", "inverter", "converter", "battery life", "load"],
    golden=[
        Golden({"voltage": "12 V", "capacity": "7 Ah", "load_power": "20 W"},
               {"energy": 84.0, "runtime": 4.2, "battery_current": 20 / 12},
               source="hand: E = 12*7 = 84 Wh; t = 84*1*1/20 = 4.2 h; I = 20/(1*12) = 1.6667 A", kind="hand"),
        Golden({"voltage": "3.7 V", "capacity": "3000 mAh", "load_power": "1.5 W", "efficiency": "85 %",
                "usable_fraction": "90 %"},
               {"energy": 11.1, "usable_energy": 9.99, "runtime": 5.661, "battery_current": 0.4769475},
               rel_tol=1e-6, source="hand: E = 3.7*3.0 = 11.1 Wh; usable = 11.1*0.9 = 9.99 Wh; t = 9.99*0.85/1.5 "
                                    "= 5.661 h; I = 1.5/(0.85*3.7) = 0.4769475 A", kind="hand"),
        Golden({"voltage": "12 V", "capacity": "7 Ah", "load_power": "20 W", "efficiency": 90},
               raises="RangeError", source="efficiency 90 without '%' is out of range 0..1", kind="hand"),
    ],
)
def battery_runtime_power(voltage, capacity, load_power, efficiency, usable_fraction):
    e = voltage * capacity
    eu = e * usable_fraction
    return {"energy": e, "usable_energy": eu, "runtime": eu * efficiency / load_power,
            "battery_current": load_power / (efficiency * voltage)}


# =============================================================================================================
@calculator(
    id="battery_c_rate",
    title="Battery C-rate <-> current (It = Cn / 1 h)",
    description="Convert a C-rate (e.g. 2C, 0.5C) to a current for a given capacity, or a current to a C-rate. "
                "Give exactly one of c_rate and current. The C-rate is the multiple of the reference test "
                "current It = Cn / 1 h (IEC 61434).",
    inputs=[
        Input("capacity", "Ah", "rated capacity Cn of the cell or pack", gt=0),
        Input("c_rate", "1", "C-rate as a plain number (2 for '2C', 0.5 for 'C/2')", optional=True, gt=0,
              max=1000, range_note="no practical cell exceeds 1000C"),
        Input("current", "A", "charge or discharge current", optional=True, gt=0),
    ],
    outputs=[
        Output("current", "A", "current = c_rate x It"),
        Output("c_rate", "1", "C-rate = current / It"),
        Output("time_at_rate", "h", "ideal time to discharge the rated capacity at this rate = 1 h / c_rate"),
    ],
    formula=["It = Cn / 1 h", "I = c_rate * It", "t = 1 h / c_rate"],
    assumptions=["C-rate is referred to the rated capacity Cn", "time_at_rate ignores the rate dependence of "
                                                                  "capacity (ideal)"],
    citations=[IEC61434, LINDEN_CH1],
    confidence="high",
    tags=["c rate", "C-rate", "battery", "charge current", "discharge current", "1C", "2C", "lipo", "mAh",
          "c rating", "what current"],
    constraints=[Constraint.exactly(1, ["c_rate", "current"])],
    golden=[
        Golden({"capacity": "2.5 Ah", "c_rate": 2}, {"current": 5.0, "time_at_rate": 0.5},
               source="hand: It = 2.5 Ah/1 h = 2.5 A; I = 2*2.5 = 5 A; t = 1/2 = 0.5 h", kind="hand"),
        Golden({"capacity": "3000 mAh", "current": "1.5 A"}, {"c_rate": 0.5, "time_at_rate": 2.0},
               source="hand: It = 3 A; C-rate = 1.5/3 = 0.5; t = 1/0.5 = 2 h", kind="hand"),
    ],
)
def battery_c_rate(capacity, c_rate, current):
    it = capacity  # It in A has the same number as Cn in Ah (IEC 61434: It = Cn / 1 h)
    if current is None:
        current = c_rate * it
    else:
        c_rate = current / it
    return {"current": current, "c_rate": c_rate, "time_at_rate": 1.0 / c_rate}


# =============================================================================================================
@calculator(
    id="battery_peukert_runtime",
    title="Battery runtime at high current with Peukert's law",
    description="Runtime and effective capacity at a discharge current different from the rating current, using "
                "Peukert's empirical law t = H (C / (I H))^k, where C is the capacity rated at the H-hour rate.",
    inputs=[
        Input("rated_capacity", "Ah", "capacity C rated at the H-hour rate (e.g. 100 Ah at 20 h)", gt=0),
        Input("rated_hours", "h", "hour rate H of the capacity rating (e.g. '20 h' for a C/20 rating)", gt=0),
        Input("current", "A", "actual constant discharge current", gt=0),
        Input("peukert_exponent", "1", "Peukert exponent k (1 = ideal battery; from the datasheet, or fit it with "
                                       "battery_peukert_exponent)", min=1.0, max=2.0,
              range_note="Peukert exponents of real batteries lie between 1 and 2"),
    ],
    outputs=[
        Output("runtime", "h", "runtime at the actual current"),
        Output("effective_capacity", "Ah", "capacity delivered at the actual current = I x t"),
        Output("capacity_fraction", "1", "effective / rated capacity"),
    ],
    formula=[("t = H * (C / (I * H))^k", PEUKERT), "C_eff = I * t"],
    assumptions=["constant discharge current and temperature", "k constant over the current range (an empirical "
                 "fit; least accurate far from the rating current and for Li-ion at moderate rates)",
                 "same end-of-discharge voltage as the rating"],
    citations=[PEUKERT, LINDEN_CH3],
    confidence="medium",
    accuracy="empirical law; typically a few percent near the fitted range, worse when extrapolated "
             "(Linden 4e Ch. 3)",
    tags=["peukert", "battery", "runtime", "high current", "lead acid", "capacity derating", "discharge rate"],
    golden=[
        Golden({"rated_capacity": "100 Ah", "rated_hours": "20 h", "current": "10 A", "peukert_exponent": 1.2},
               {"runtime": 8.705505633, "effective_capacity": 87.05505633, "capacity_fraction": 0.8705505633},
               rel_tol=1e-8, source="hand: t = 20*(100/(10*20))^1.2 = 20*0.5^1.2 = 20*0.43527528 = 8.7055056 h; "
                                    "C_eff = 10*8.7055 = 87.055 Ah", kind="hand"),
        Golden({"rated_capacity": "100 Ah", "rated_hours": "20 h", "current": "10 A", "peukert_exponent": 1.0},
               {"runtime": 10.0, "effective_capacity": 100.0},
               source="hand: k = 1: t = 20*(100/200)^1 = 10 h = C/I", kind="hand"),
        Golden({"rated_capacity": "100 Ah", "rated_hours": "20 h", "current": "5 A", "peukert_exponent": 1.3},
               {"runtime": 20.0, "capacity_fraction": 1.0},
               source="hand: at the rating current I = C/H = 5 A: t = 20*(100/100)^1.3 = 20 h for any k",
               kind="hand"),
    ],
)
def battery_peukert_runtime(rated_capacity, rated_hours, current, peukert_exponent):
    t = rated_hours * (rated_capacity / (current * rated_hours)) ** peukert_exponent
    ce = current * t
    w = []
    ratio = current * rated_hours / rated_capacity
    if ratio > 20 or ratio < 0.05:
        w.append(f"current is {ratio:.3g} x the rating current; Peukert's law is an empirical fit and is "
                 "unreliable this far from the rating")
    return {"runtime": t, "effective_capacity": ce, "capacity_fraction": ce / rated_capacity, "_warnings": w}


@calculator(
    id="battery_peukert_exponent",
    title="Fit the Peukert exponent k from two constant-current discharge tests",
    description="Peukert exponent k from two discharge tests (current, runtime) at different constant currents: "
                "k = ln(t2/t1) / ln(I1/I2).",
    inputs=[
        Input("current_1", "A", "discharge current of test 1", gt=0),
        Input("runtime_1", "h", "runtime of test 1", gt=0),
        Input("current_2", "A", "discharge current of test 2 (different from test 1)", gt=0),
        Input("runtime_2", "h", "runtime of test 2", gt=0),
    ],
    outputs=[Output("peukert_exponent", "1", "Peukert exponent k"),
             Output("peukert_constant", "1", "Peukert constant I^k t evaluated with I in A and t in h")],
    formula=[("I1^k t1 = I2^k t2  =>  k = ln(t2/t1) / ln(I1/I2)", PEUKERT)],
    assumptions=["both tests to the same end voltage at the same temperature"],
    citations=[PEUKERT, LINDEN_CH3],
    confidence="medium",
    accuracy="empirical fit through two points",
    tags=["peukert", "exponent", "battery", "discharge test", "fit"],
    constraints=[Constraint("current_1 != current_2", lambda v: abs(v["current_1"] - v["current_2"]) >
                            1e-9 * max(v["current_1"], v["current_2"]), fix="the two tests need different currents"),
                 Constraint("higher current gives shorter runtime",
                            lambda v: (v["current_1"] - v["current_2"]) * (v["runtime_1"] - v["runtime_2"]) < 0,
                            fix="check the test data: the test with the higher current must have the shorter "
                                "runtime")],
    golden=[
        Golden({"current_1": "1 A", "runtime_1": "100 h", "current_2": "10 A", "runtime_2": "5 h"},
               {"peukert_exponent": 1.30103, "peukert_constant": 100.0}, rel_tol=1e-5,
               source="hand: k = ln(5/100)/ln(1/10) = -2.995732/-2.302585 = 1.30103; const = 1^1.30103*100 = 100",
               kind="hand"),
        Golden({"current_1": "5 A", "runtime_1": "20 h", "current_2": "10 A", "runtime_2": "10 h"},
               {"peukert_exponent": 1.0, "peukert_constant": 100.0},
               source="hand: k = ln(10/20)/ln(5/10) = 1; const = 5*20 = 100 (ideal battery)", kind="hand"),
    ],
)
def battery_peukert_exponent(current_1, runtime_1, current_2, runtime_2):
    k = math.log(runtime_2 / runtime_1) / math.log(current_1 / current_2)
    w = []
    if k < 1.0 or k > 2.0:
        w.append(f"fitted k = {k:.4g} is outside the physical range 1..2; check the test data")
    return {"peukert_exponent": k, "peukert_constant": current_1 ** k * runtime_1, "_warnings": w}


# =============================================================================================================
_S = Input("cells_series", "1", "number of cells in series (S)", integer=True, min=1, max=1000)
_P = Input("cells_parallel", "1", "number of cells in parallel per series group (P)", integer=True, min=1, max=1000)
_VCELL = Input("cell_voltage", "V", "nominal voltage of ONE cell (not the pack)", gt=0, max=5,
               range_note="single electrochemical cells are below 5 V; pass the per-cell voltage")


@calculator(
    id="battery_pack",
    title="Battery pack from S series x P parallel cells: voltage, capacity, energy",
    description="Nominal voltage, capacity, energy and cell count of a pack of identical cells connected "
                "S in series and P in parallel (e.g. 4S2P).",
    inputs=[_S, _P, _VCELL, Input("cell_capacity", "Ah", "rated capacity of ONE cell", gt=0)],
    outputs=[
        Output("n_cells", "1", "total number of cells S x P", integer=True),
        Output("pack_voltage", "V", "nominal pack voltage S x V_cell"),
        Output("pack_capacity", "Ah", "pack capacity P x C_cell"),
        Output("pack_energy", "Wh", "pack energy S x P x V_cell x C_cell"),
    ],
    formula=["n = S * P", "V_pack = S * V_cell", "C_pack = P * C_cell", "E_pack = V_pack * C_pack"],
    assumptions=["identical, balanced cells", "interconnect losses neglected"],
    citations=[LINDEN_CH5, LINDEN_CH1],
    confidence="high",
    tags=["battery pack", "series", "parallel", "4S2P", "li-ion", "18650", "pack voltage", "pack energy"],
    golden=[
        Golden({"cells_series": 4, "cells_parallel": 2, "cell_voltage": "3.6 V", "cell_capacity": "3.0 Ah"},
               {"n_cells": 8, "pack_voltage": 14.4, "pack_capacity": 6.0, "pack_energy": 86.4},
               source="hand: 4*2 = 8 cells; 4*3.6 = 14.4 V; 2*3.0 = 6 Ah; 14.4*6 = 86.4 Wh", kind="hand"),
        Golden({"cells_series": 13, "cells_parallel": 4, "cell_voltage": "3.7 V", "cell_capacity": "2500 mAh"},
               {"n_cells": 52, "pack_voltage": 48.1, "pack_capacity": 10.0, "pack_energy": 481.0},
               source="hand: 13*4 = 52; 13*3.7 = 48.1 V; 4*2.5 = 10 Ah; 48.1*10 = 481 Wh", kind="hand"),
        Golden({"cells_series": 4, "cells_parallel": 2, "cell_voltage": "14.8 V", "cell_capacity": "3 Ah"},
               raises="RangeError", source="14.8 V is a pack voltage, not a cell voltage -> refused", kind="hand"),
    ],
)
def battery_pack(cells_series, cells_parallel, cell_voltage, cell_capacity):
    v = cells_series * cell_voltage
    c = cells_parallel * cell_capacity
    return {"n_cells": cells_series * cells_parallel, "pack_voltage": v, "pack_capacity": c, "pack_energy": v * c}


@calculator(
    id="battery_pack_limits",
    title="Battery pack resistance, max current, voltage sag and heat at max current",
    description="Internal resistance and maximum continuous current of an S x P pack of identical cells, and "
                "the pack terminal voltage, output power and internal heat when it delivers that current.",
    inputs=[_S, _P, _VCELL,
            Input("cell_resistance", "ohm", "DC internal resistance of ONE cell (datasheet or measured, e.g. "
                                            "'25 mohm')", gt=0, max=10),
            Input("cell_max_current", "A", "maximum continuous discharge current of ONE cell", gt=0)],
    outputs=[
        Output("pack_resistance", "ohm", "pack internal resistance S x R_cell / P"),
        Output("pack_max_current", "A", "pack maximum continuous current P x I_cell,max"),
        Output("voltage_at_max_current", "V", "pack terminal voltage at max current = S V_cell - I R_pack"),
        Output("power_at_max_current", "W", "power delivered at max current"),
        Output("heat_at_max_current", "W", "heat generated inside the pack at max current = I^2 R_pack"),
    ],
    formula=["R_pack = S * R_cell / P", "I_max = P * I_cell,max", "V = S * V_cell - I_max * R_pack",
             "P_out = V * I_max", "P_heat = I_max^2 * R_pack"],
    assumptions=["identical cells sharing current equally", "cell modelled as its nominal voltage behind a constant "
                 "resistance (Thevenin)", "interconnect, fuse and BMS resistances neglected (add them to R_pack)"],
    citations=[NR_OHM, NR_THEVENIN, LINDEN_CH5],
    confidence="high",
    tags=["battery pack", "internal resistance", "max current", "voltage sag", "heat", "discharge"],
    golden=[
        Golden({"cells_series": 4, "cells_parallel": 2, "cell_voltage": "3.6 V", "cell_resistance": "30 mohm",
                "cell_max_current": "20 A"},
               {"pack_resistance": 0.06, "pack_max_current": 40.0, "voltage_at_max_current": 12.0,
                "power_at_max_current": 480.0, "heat_at_max_current": 96.0},
               source="hand: R = 4*0.03/2 = 0.06 ohm; I = 2*20 = 40 A; V = 14.4 - 40*0.06 = 12.0 V; P = 12*40 = "
                      "480 W; heat = 40^2*0.06 = 96 W", kind="hand"),
        Golden({"cells_series": 1, "cells_parallel": 1, "cell_voltage": "3.7 V", "cell_resistance": "50 mohm",
                "cell_max_current": "2 A"},
               {"pack_resistance": 0.05, "voltage_at_max_current": 3.6, "power_at_max_current": 7.2,
                "heat_at_max_current": 0.2},
               source="hand: V = 3.7 - 2*0.05 = 3.6 V; P = 3.6*2 = 7.2 W; heat = 4*0.05 = 0.2 W", kind="hand"),
    ],
)
def battery_pack_limits(cells_series, cells_parallel, cell_voltage, cell_resistance, cell_max_current):
    r = cells_series * cell_resistance / cells_parallel
    i = cells_parallel * cell_max_current
    v = cells_series * cell_voltage - i * r
    if v <= 0:
        raise RangeError(f"the voltage drop I*R = {i * r:.4g} V exceeds the pack voltage",
                         fix="check cell_resistance and cell_max_current (units: mohm, A)")
    return {"pack_resistance": r, "pack_max_current": i, "voltage_at_max_current": v,
            "power_at_max_current": v * i, "heat_at_max_current": i * i * r}


@calculator(
    id="battery_pack_design",
    title="Design a battery pack: choose S and P cells for voltage, energy and peak current",
    description="Pick the number of series cells S for a target nominal voltage and the number of parallel "
                "cells P so the pack stores the required energy AND supplies the peak current, then report the "
                "resulting pack.",
    inputs=[
        Input("target_voltage", "V", "required nominal pack voltage", gt=0, max=2000),
        Input("required_energy", "Wh", "required stored energy (nominal)", gt=0),
        Input("peak_current", "A", "maximum continuous current the pack must deliver", gt=0),
        _VCELL,
        Input("cell_capacity", "Ah", "rated capacity of ONE cell", gt=0),
        Input("cell_max_current", "A", "maximum continuous discharge current of ONE cell", gt=0),
        Input("series_rule", "text", "how S is rounded", choices={
            "at_least": "smallest S whose nominal voltage is >= target (round up)",
            "nearest": "S whose nominal voltage is closest to the target"},
            default="at_least", default_note="design convention: never below the target nominal voltage"),
    ],
    outputs=[
        Output("cells_series", "1", "cells in series S", integer=True),
        Output("cells_parallel", "1", "cells in parallel P", integer=True),
        Output("n_cells", "1", "total cells S x P", integer=True),
        Output("pack_voltage", "V", "nominal pack voltage"),
        Output("pack_capacity", "Ah", "pack capacity"),
        Output("pack_energy", "Wh", "pack energy"),
        Output("pack_max_current", "A", "pack maximum continuous current P x I_cell,max"),
        Output("parallel_limited_by", "text", "what sets P: 'energy', 'current' or 'both'"),
    ],
    formula=["S = ceil(V_target / V_cell)  (or round, for series_rule = nearest)",
             "P_energy = ceil(E / (S * V_cell * C_cell))", "P_current = ceil(I_peak / I_cell,max)",
             "P = max(P_energy, P_current)"],
    assumptions=["identical cells", "energy at nominal voltage and rated capacity (no derating for rate, "
                 "temperature, ageing or reserve: add margin to required_energy)",
                 "peak current shared equally by the P parallel cells"],
    citations=[LINDEN_CH5, LINDEN_CH1],
    confidence="high",
    tags=["battery pack design", "li-ion pack", "how many cells", "series parallel", "18650", "21700", "pack sizing"],
    golden=[
        Golden({"target_voltage": "24 V", "required_energy": "500 Wh", "peak_current": "30 A",
                "cell_voltage": "3.6 V", "cell_capacity": "3.0 Ah", "cell_max_current": "10 A"},
               {"cells_series": 7, "cells_parallel": 7, "n_cells": 49, "pack_voltage": 25.2, "pack_capacity": 21.0,
                "pack_energy": 529.2, "pack_max_current": 70.0, "parallel_limited_by": "energy"},
               source="hand: S = ceil(24/3.6 = 6.667) = 7 -> 25.2 V; P_e = ceil(500/(7*3.6*3) = 6.614) = 7; "
                      "P_i = ceil(30/10) = 3; P = 7; 49 cells; 21 Ah; 25.2*21 = 529.2 Wh; 7*10 = 70 A", kind="hand"),
        Golden({"target_voltage": "12 V", "required_energy": "100 Wh", "peak_current": "60 A",
                "cell_voltage": "3.2 V", "cell_capacity": "6 Ah", "cell_max_current": "15 A",
                "series_rule": "nearest"},
               {"cells_series": 4, "cells_parallel": 4, "n_cells": 16, "pack_voltage": 12.8, "pack_capacity": 24.0,
                "pack_energy": 307.2, "pack_max_current": 60.0, "parallel_limited_by": "current"},
               source="hand: S = round(12/3.2 = 3.75) = 4 -> 12.8 V; P_e = ceil(100/76.8 = 1.302) = 2; "
                      "P_i = ceil(60/15 = 4) = 4; P = 4; 16 cells; 24 Ah; 12.8*24 = 307.2 Wh", kind="hand"),
    ],
)
def battery_pack_design(target_voltage, required_energy, peak_current, cell_voltage, cell_capacity,
                        cell_max_current, series_rule):
    x = target_voltage / cell_voltage
    s = _ceil(x) if series_rule == "at_least" else int(math.floor(x + 0.5))
    s = max(1, s)
    p_e = max(1, _ceil(required_energy / (s * cell_voltage * cell_capacity)))
    p_i = max(1, _ceil(peak_current / cell_max_current))
    p = max(p_e, p_i)
    lim = "both" if p_e == p_i else ("energy" if p_e > p_i else "current")
    v = s * cell_voltage
    c = p * cell_capacity
    return {"cells_series": s, "cells_parallel": p, "n_cells": s * p, "pack_voltage": v, "pack_capacity": c,
            "pack_energy": v * c, "pack_max_current": p * cell_max_current, "parallel_limited_by": lim}


@calculator(
    id="battery_pack_voltage_window",
    title="Pack voltage window (nominal / full / empty) for a cell chemistry (typical values)",
    description="Nominal, fully charged and cut-off voltage of S cells in series for a chemistry from table "
                "power_motors.battery_chemistries (TYPICAL per-cell values; the cell datasheet overrides them).",
    inputs=[Input("chemistry", description="cell chemistry (row of power_motors.battery_chemistries)",
                  table="power_motors.battery_chemistries"),
            _S],
    outputs=[
        Output("nominal_voltage", "V", "nominal pack voltage"),
        Output("max_voltage", "V", "fully charged pack voltage (charge voltage limit x S)"),
        Output("min_voltage", "V", "cut-off pack voltage (end-of-discharge x S)"),
        Output("cell_nominal_voltage", "V", "typical nominal cell voltage used"),
    ],
    formula=["V_pack = S * V_cell (nominal, maximum charge, minimum discharge)"],
    assumptions=["identical, balanced cells", "typical per-cell voltages from the chemistry table (LOW confidence)"],
    citations=[LINDEN_CH26, LINDEN_CH5],
    confidence="low",
    tags=["pack voltage", "battery", "li-ion", "lifepo4", "lead acid", "cutoff voltage", "charge voltage", "3s", "4s"],
    golden=[
        Golden({"chemistry": "li_ion_nmc_nca", "cells_series": 4},
               {"nominal_voltage": 14.4, "max_voltage": 16.8, "min_voltage": 10.0},
               source="hand: table li_ion_nmc_nca 3.6/4.2/2.5 V per cell: 4*3.6 = 14.4, 4*4.2 = 16.8, 4*2.5 = 10 V",
               kind="hand"),
        Golden({"chemistry": "lead acid", "cells_series": 6},
               {"nominal_voltage": 12.0, "max_voltage": 14.4, "min_voltage": 10.5},
               source="hand: table lead_acid 2.0/2.4/1.75 V per cell: 6*2.0 = 12, 6*2.4 = 14.4, 6*1.75 = 10.5 V",
               kind="hand"),
        Golden({"chemistry": "nimh", "cells_series": 4}, raises="RangeError",
               source="NiMH has no constant-voltage charge limit -> refused with an explanation", kind="hand"),
    ],
)
def battery_pack_voltage_window(chemistry, cells_series):
    t = get_table("power_motors.battery_chemistries")
    where = {"chemistry": chemistry}
    vn = t.value("nominal_voltage", where)
    vmin = t.value("min_discharge_voltage", where)
    try:
        vmax = t.value("max_charge_voltage", where)
    except TableError:
        raise RangeError(f"{chemistry} cells are not charged to a fixed voltage limit (constant-current charge "
                         "with -dV/dt or temperature termination, or a primary cell)",
                         fix="use the nominal voltage from battery_pack, and the charger datasheet for the "
                             "end-of-charge voltage") from None
    return {"nominal_voltage": cells_series * vn, "max_voltage": cells_series * vmax,
            "min_voltage": cells_series * vmin, "cell_nominal_voltage": vn}


# =============================================================================================================
@calculator(
    id="battery_under_load",
    title="Battery terminal voltage, power and heat under load (Thevenin model, max power)",
    description="Terminal voltage, delivered power, internal heat and efficiency of a battery modelled as an "
                "open-circuit voltage behind an internal resistance, plus short-circuit current and maximum "
                "available power.",
    inputs=[
        Input("open_circuit_voltage", "V", "open-circuit (resting) voltage of the cell or pack", gt=0),
        Input("internal_resistance", "ohm", "DC internal resistance of the cell or pack", gt=0),
        Input("current", "A", "load current", min=0),
    ],
    outputs=[
        Output("terminal_voltage", "V", "terminal voltage V = Voc - I R"),
        Output("load_power", "W", "power delivered to the load V I"),
        Output("heat", "W", "heat generated in the battery I^2 R"),
        Output("efficiency", "1", "fraction of the chemical power delivered = V / Voc"),
        Output("short_circuit_current", "A", "current with the terminals shorted Voc / R"),
        Output("max_power_current", "A", "current for maximum power transfer Voc / (2 R)"),
        Output("max_power", "W", "maximum power the battery can deliver Voc^2 / (4 R)"),
    ],
    formula=["V = Voc - I * R", "P_load = V * I", "P_heat = I^2 * R", "eta = V / Voc", "I_sc = Voc / R",
             "I_mp = Voc / (2 R)", "P_max = Voc^2 / (4 R)"],
    assumptions=["linear Thevenin model: constant Voc and R (in reality R depends on state of charge, "
                 "temperature and pulse length)", "steady DC current"],
    citations=[NR_THEVENIN, LINDEN_CH3],
    confidence="high",
    tags=["battery", "voltage sag", "internal resistance", "terminal voltage", "max power", "short circuit",
          "thevenin", "heat"],
    golden=[
        Golden({"open_circuit_voltage": "12.6 V", "internal_resistance": "50 mohm", "current": "20 A"},
               {"terminal_voltage": 11.6, "load_power": 232.0, "heat": 20.0, "efficiency": 11.6 / 12.6,
                "short_circuit_current": 252.0, "max_power_current": 126.0, "max_power": 793.8},
               source="hand: V = 12.6 - 20*0.05 = 11.6 V; P = 232 W; heat = 400*0.05 = 20 W; eta = 11.6/12.6 = "
                      "0.92063; Isc = 252 A; Imp = 126 A; Pmax = 12.6^2/0.2 = 793.8 W", kind="hand"),
        Golden({"open_circuit_voltage": "3.7 V", "internal_resistance": "0.1 ohm", "current": "2 A"},
               {"terminal_voltage": 3.5, "load_power": 7.0, "heat": 0.4, "max_power": 34.225},
               source="hand: V = 3.7 - 0.2 = 3.5 V; P = 7 W; heat = 4*0.1 = 0.4 W; Pmax = 3.7^2/0.4 = 34.225 W",
               kind="hand"),
        Golden({"open_circuit_voltage": "3.7 V", "internal_resistance": "0.1 ohm", "current": "40 A"},
               raises="RangeError", source="I = 40 A > Isc = 37 A: terminal voltage would be negative", kind="hand"),
    ],
)
def battery_under_load(open_circuit_voltage, internal_resistance, current):
    v = open_circuit_voltage - current * internal_resistance
    if v <= 0:
        raise RangeError(f"current {current:g} A is at or above the short-circuit current "
                         f"{open_circuit_voltage / internal_resistance:.4g} A", fix="reduce the current")
    w = []
    imp = open_circuit_voltage / (2 * internal_resistance)
    if current > imp:
        w.append("current is above the maximum-power current: more than half the power is lost as heat in "
                 "the battery")
    return {"terminal_voltage": v, "load_power": v * current, "heat": current ** 2 * internal_resistance,
            "efficiency": v / open_circuit_voltage, "short_circuit_current": open_circuit_voltage /
            internal_resistance, "max_power_current": imp,
            "max_power": open_circuit_voltage ** 2 / (4 * internal_resistance), "_warnings": w}


@calculator(
    id="battery_internal_resistance",
    title="Battery DC internal resistance from a two-current (load step) measurement",
    description="DC internal resistance from the terminal voltages measured at two discharge currents "
                "(R = dV / dI, the d.c. method of IEC 61960-3); current_1 may be 0 (open circuit).",
    inputs=[
        Input("voltage_1", "V", "terminal voltage at the lower current", gt=0),
        Input("current_1", "A", "lower current (0 = open circuit)", min=0),
        Input("voltage_2", "V", "terminal voltage at the higher current", gt=0),
        Input("current_2", "A", "higher current", gt=0),
    ],
    outputs=[Output("internal_resistance", "ohm", "DC internal resistance (V1 - V2) / (I2 - I1)"),
             Output("open_circuit_voltage", "V", "extrapolated open-circuit voltage V1 + I1 R")],
    formula=["R = (V1 - V2) / (I2 - I1)", "Voc = V1 + I1 * R"],
    assumptions=["linear Thevenin model between the two currents", "both readings at the same state of charge "
                 "and temperature; the result depends on the pulse duration"],
    citations=[IEC61960, NR_OHM],
    confidence="high",
    tags=["internal resistance", "battery", "esr", "dcir", "measure", "load test"],
    constraints=[Constraint("current_2 > current_1", lambda v: v["current_2"] > v["current_1"],
                            fix="current_2 is the higher of the two currents"),
                 Constraint("voltage_1 > voltage_2", lambda v: v["voltage_1"] > v["voltage_2"],
                            fix="under discharge the voltage at the higher current must be lower")],
    golden=[
        Golden({"voltage_1": "4.10 V", "current_1": "0.5 A", "voltage_2": "3.95 V", "current_2": "3.5 A"},
               {"internal_resistance": 0.05, "open_circuit_voltage": 4.125},
               source="hand: R = (4.10 - 3.95)/(3.5 - 0.5) = 0.15/3 = 0.05 ohm; Voc = 4.10 + 0.5*0.05 = 4.125 V",
               kind="hand"),
        Golden({"voltage_1": "12.7 V", "current_1": "0 A", "voltage_2": "12.1 V", "current_2": "30 A"},
               {"internal_resistance": 0.02, "open_circuit_voltage": 12.7},
               source="hand: R = 0.6/30 = 0.02 ohm; Voc = 12.7 V", kind="hand"),
    ],
)
def battery_internal_resistance(voltage_1, current_1, voltage_2, current_2):
    r = (voltage_1 - voltage_2) / (current_2 - current_1)
    return {"internal_resistance": r, "open_circuit_voltage": voltage_1 + current_1 * r}


# =============================================================================================================
@calculator(
    id="battery_charge_time",
    title="Battery charge time at constant current (CC phase estimate)",
    description="Time to charge a battery from one state of charge to another at a constant current, with a "
                "coulombic (charge) efficiency. The constant-voltage taper of a CC-CV charger is NOT included.",
    inputs=[
        Input("capacity", "Ah", "rated capacity", gt=0),
        Input("charge_current", "A", "constant charge current", gt=0),
        _frac("start_soc", "state of charge at the start (0 = empty)", 0.0, "0 = fully discharged", gt=None, min=0),
        _frac("end_soc", "state of charge at the end (1 = full)", 1.0, "1 = fully charged"),
        _frac("charge_efficiency", "coulombic efficiency: charge stored / charge supplied", 1.0,
              "1 = ideal (no charge lost); use the datasheet value for the chemistry"),
    ],
    outputs=[
        Output("charge_time", "h", "charging time"),
        Output("charge_supplied", "Ah", "charge the charger must supply"),
        Output("c_rate", "1", "charge rate as a multiple of It = Cn / 1 h"),
    ],
    formula=["Q = C * (SOC_end - SOC_start) / eta", "t = Q / I"],
    assumptions=["constant charge current over the whole interval",
                 "a CC-CV (Li-ion) charger tapers the current near full charge, so charging to 100 % takes longer "
                 "than this estimate (Linden 4e Ch. 26)"],
    citations=[LINDEN_CH1, LINDEN_CH26, IEC61434],
    confidence="medium",
    accuracy="exact for the constant-current phase; underestimates total CC-CV charge time",
    tags=["charge time", "charging", "battery", "charger", "how long to charge"],
    constraints=[Constraint("end_soc > start_soc", lambda v: v["end_soc"] > v["start_soc"],
                            fix="end_soc must be above start_soc")],
    golden=[
        Golden({"capacity": "2 Ah", "charge_current": "1 A"}, {"charge_time": 2.0, "charge_supplied": 2.0,
                                                               "c_rate": 0.5},
               source="hand: t = 2*(1 - 0)/1/1 A = 2 h; C-rate = 1/2 = 0.5", kind="hand"),
        Golden({"capacity": "3 Ah", "charge_current": "1 A", "charge_efficiency": "80 %"},
               {"charge_time": 3.75, "charge_supplied": 3.75},
               source="hand: Q = 3/0.8 = 3.75 Ah; t = 3.75/1 = 3.75 h", kind="hand"),
        Golden({"capacity": "5 Ah", "charge_current": "2 A", "start_soc": "20 %", "end_soc": "80 %"},
               {"charge_time": 1.5}, source="hand: t = 5*(0.8 - 0.2)/2 = 1.5 h", kind="hand"),
    ],
)
def battery_charge_time(capacity, charge_current, start_soc, end_soc, charge_efficiency):
    q = capacity * (end_soc - start_soc) / charge_efficiency
    w = []
    if charge_current / capacity > 1.0:
        w.append("charge rate above 1C: check the cell's maximum charge current")
    return {"charge_time": q / charge_current, "charge_supplied": q, "c_rate": charge_current / capacity,
            "_warnings": w}


@calculator(
    id="battery_life_duty_cycle",
    title="Battery life of a duty-cycled device (sleep/active currents, average current)",
    description="Average current of a device that cycles through several current levels (e.g. active, radio, "
                "sleep) and the resulting battery life. Give matching lists of currents and their durations "
                "per cycle.",
    inputs=[
        Input("currents", "A", "current of each phase of the cycle (e.g. ['15 mA', '5 uA'])", many=True,
              min_items=1, max_items=50, min=0),
        Input("durations", "s", "duration of each phase, same order (e.g. ['50 ms', '950 ms'])", many=True,
              min_items=1, max_items=50, min=0),
        Input("capacity", "Ah", "battery capacity (e.g. '225 mAh')", gt=0),
        _frac("usable_fraction", "fraction of the capacity that may be used", 1.0, "1 = the full rated capacity"),
    ],
    outputs=[
        Output("average_current", "A", "time-weighted average current"),
        Output("cycle_time", "s", "duration of one cycle"),
        Output("runtime", "h", "battery life at the average current"),
        Output("runtime_days", "d", "battery life in days"),
    ],
    formula=["I_avg = sum(I_i * t_i) / sum(t_i)", "runtime = C * usable_fraction / I_avg"],
    assumptions=["the cycle repeats unchanged", "capacity is independent of the pulse pattern (high pulse "
                 "currents in small cells such as coin cells reduce the delivered capacity; see Linden 4e Ch. 3)",
                 "self-discharge neglected (important for runtimes of years)"],
    citations=[LINDEN_CH3, LINDEN_CH1],
    confidence="medium",
    accuracy="exact average; real life shorter if pulse currents or self-discharge are significant",
    tags=["battery life", "sleep current", "duty cycle", "average current", "iot", "coin cell", "embedded",
          "low power"],
    constraints=[Constraint("currents and durations have the same length",
                            lambda v: len(v["currents"]) == len(v["durations"]),
                            fix="give one duration per current, in the same order"),
                 Constraint("total cycle time > 0", lambda v: sum(v["durations"]) > 0,
                            fix="at least one duration must be positive")],
    golden=[
        Golden({"currents": ["15 mA", "5 uA"], "durations": ["50 ms", "950 ms"], "capacity": "225 mAh"},
               {"average_current": 0.00075475, "cycle_time": 1.0, "runtime": 298.1119576,
                "runtime_days": 12.42133157},
               source="hand: I = (0.015*0.05 + 5e-6*0.95)/1 = 0.00075475 A; t = 0.225/0.00075475 = 298.112 h = "
                      "12.4213 d", kind="hand"),
        Golden({"currents": ["100 mA", "1 mA"], "durations": ["1 min", "59 min"], "capacity": "2 Ah",
                "usable_fraction": "80 %"},
               {"average_current": 0.00265, "runtime": 603.7735849, "runtime_days": 25.1572327},
               source="hand: I = (0.1*60 + 0.001*3540)/3600 = 9.54/3600 = 0.00265 A; t = 1.6/0.00265 = 603.774 h "
                      "= 25.157 d", kind="hand"),
        Golden({"currents": ["15 mA"], "durations": ["50 ms", "950 ms"], "capacity": "225 mAh"},
               raises="InputError", source="list lengths differ -> refused", kind="hand"),
    ],
)
def battery_life_duty_cycle(currents, durations, capacity, usable_fraction):
    period = sum(durations)
    iavg = sum(i * t for i, t in zip(currents, durations)) / period
    if iavg <= 0:
        raise RangeError("the average current is zero", fix="give the non-zero currents of the cycle")
    t = capacity * usable_fraction / iavg
    return {"average_current": iavg, "cycle_time": period, "runtime": t, "runtime_days": convert(t, "h", "d")}


# =============================================================================================================
@calculator(
    id="supercap_holdup",
    title="Capacitor / supercapacitor hold-up time or required capacitance (constant power)",
    description="Time a capacitor can keep a constant-power load running while discharging from v_start to "
                "v_min, or the capacitance needed for a hold-up time. Give exactly one of capacitance and "
                "holdup_time. (For a constant-current load and a small droop use pcb_signal.bulk_capacitance_droop.)",
    inputs=[
        Input("capacitance", "F", "capacitance (e.g. '10 F', '470 uF')", optional=True, gt=0),
        Input("holdup_time", "s", "required hold-up time", optional=True, gt=0),
        Input("v_start", "V", "capacitor voltage at the start of the hold-up", gt=0),
        Input("v_min", "V", "minimum voltage at which the load (or its converter) still works", min=0),
        Input("load_power", "W", "constant power drawn by the load", gt=0),
        _frac("efficiency", "efficiency of the converter between capacitor and load", 1.0,
              "1 = load connected directly to the capacitor"),
    ],
    outputs=[
        Output("capacitance", "F", "capacitance"),
        Output("holdup_time", "s", "hold-up time"),
        Output("usable_energy", "J", "energy released between v_start and v_min = C (V1^2 - V2^2) / 2"),
        Output("usable_fraction", "1", "fraction of the stored energy that is usable = 1 - (V2/V1)^2"),
    ],
    formula=[("E = C * (V1^2 - V2^2) / 2", NR_CAP), "t = E * eta / P", "C = 2 P t / (eta (V1^2 - V2^2))"],
    assumptions=["ideal capacitor (ESR and leakage neglected)", "constant load power and converter efficiency"],
    citations=[NR_CAP, EM_EFF],
    confidence="high",
    tags=["supercapacitor", "hold up", "holdup time", "ride through", "capacitor energy", "backup", "brownout"],
    constraints=[Constraint.exactly(1, ["capacitance", "holdup_time"]),
                 Constraint("v_start > v_min", lambda v: v["v_start"] > v["v_min"], fix="v_start must exceed v_min")],
    golden=[
        Golden({"capacitance": "100 uF", "v_start": "12 V", "v_min": "9 V", "load_power": "1 W"},
               {"holdup_time": 3.15e-3, "usable_energy": 3.15e-3, "usable_fraction": 0.4375},
               source="hand: E = 100e-6*(144 - 81)/2 = 3.15e-3 J; t = 3.15e-3*1/1 = 3.15 ms; 1 - 81/144 = 0.4375",
               kind="hand"),
        Golden({"holdup_time": "20 ms", "v_start": "5 V", "v_min": "3 V", "load_power": "2 W",
                "efficiency": "90 %"},
               {"capacitance": 5.555555556e-3, "usable_energy": 0.04444444444, "usable_fraction": 0.64},
               source="hand: C = 2*2*0.02/(0.9*(25 - 9)) = 0.08/14.4 = 5.5556e-3 F; E = 2*0.02/0.9 = 0.044444 J; "
                      "1 - 9/25 = 0.64", kind="hand"),
    ],
)
def supercap_holdup(capacitance, holdup_time, v_start, v_min, load_power, efficiency):
    dv2 = v_start ** 2 - v_min ** 2
    if capacitance is None:
        capacitance = 2.0 * load_power * holdup_time / (efficiency * dv2)
    e = 0.5 * capacitance * dv2
    if holdup_time is None:
        holdup_time = e * efficiency / load_power
    return {"capacitance": capacitance, "holdup_time": holdup_time, "usable_energy": e,
            "usable_fraction": 1.0 - (v_min / v_start) ** 2}
