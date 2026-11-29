"""DC basics: Ohm's law and power, series/parallel R, L, C, dividers, bridge, delta-wye, source/load power,
stored energy, i = C dv/dt and v = L di/dt."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator

from . import _refs as R
from ._helpers import par


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="ohms_law",
    title="Ohm's law and resistor power: give any two of V, I, R, P",
    description="Solves Ohm's law V = I*R together with P = V*I = I^2*R = V^2/R. Give exactly two of voltage, "
                "current, resistance and power; the other two are calculated.",
    inputs=[
        Input("v", "V", "voltage across the resistor", optional=True, aliases=("voltage",)),
        Input("i", "A", "current through the resistor", optional=True, aliases=("current",)),
        Input("r", "ohm", "resistance", optional=True, gt=0, aliases=("resistance",),
              fix="resistance must be positive; check the unit (e.g. '4.7 kohm')"),
        Input("p", "W", "power dissipated in the resistor", optional=True, min=0, aliases=("power",)),
    ],
    outputs=[Output("v", "V", "voltage"), Output("i", "A", "current"), Output("r", "ohm", "resistance"),
             Output("p", "W", "power dissipated")],
    formula=["V = I * R", "P = V * I = I^2 * R = V^2 / R"],
    assumptions=["linear (ohmic) resistor", "DC or instantaneous values (use RMS values for AC power)",
                 "when only R and P are given, V and I are returned as positive magnitudes"],
    citations=[R.OHM],
    confidence="high",
    tags=["ohm", "ohms law", "voltage", "current", "resistance", "power", "watts", "resistor", "dissipation",
          "how many watts", "how much current", "law", "v = i r"],
    constraints=[Constraint.exactly(2, ["v", "i", "r", "p"])],
    golden=[
        Golden({"v": "12 V", "r": "4 ohm"}, {"i": 3.0, "p": 36.0},
               source="hand: I = 12/4 = 3 A; P = 12*3 = 36 W", kind="hand"),
        Golden({"i": "0.5 mA", "r": "4.7 kohm"}, {"v": 2.35, "p": 1.175e-3},
               source="hand: V = 0.5e-3*4700 = 2.35 V; P = (0.5e-3)^2*4700 = 1.175e-3 W", kind="hand"),
        Golden({"p": "0.25 W", "r": "1 kohm"}, {"v": 15.811388300841896, "i": 0.015811388300841896},
               source="hand: V = sqrt(0.25*1000) = sqrt(250) = 15.8113883 V; I = sqrt(0.25/1000) = 15.8113883 mA",
               kind="hand"),
        Golden({"v": "230 V", "p": "2 kW"}, {"i": 8.695652173913043, "r": 26.45},
               source="hand: I = 2000/230 = 8.69565 A; R = 230^2/2000 = 52900/2000 = 26.45 ohm", kind="hand"),
        Golden({"v": "12 V"}, raises="InputError", source="only one quantity given -> refused", kind="hand"),
        Golden({"v": "5 V", "i": "-1 A"}, raises="RangeError", source="V and I of opposite sign give a negative "
               "resistance -> refused", kind="hand"),
    ],
)
def ohms_law(v, i, r, p):
    if v is not None and i is not None:
        if i == 0 or v == 0:
            raise RangeError("V and I must both be non-zero to define a resistance",
                             fix="give the resistance or the power instead")
        r = v / i
        if r <= 0:
            raise RangeError(f"V = {v:g} V and I = {i:g} A have opposite signs (negative resistance)",
                             fix="use the same sign convention for V and I (passive sign convention)")
        return {"v": v, "i": i, "r": r, "p": v * i}
    if v is not None and r is not None:
        return {"v": v, "i": v / r, "r": r, "p": v * v / r}
    if v is not None and p is not None:
        if v == 0 or p == 0:
            raise RangeError("with V and P given, both must be non-zero", fix="give V and I, or V and R instead")
        return {"v": v, "i": p / v, "r": v * v / p, "p": p}
    if i is not None and r is not None:
        return {"v": i * r, "i": i, "r": r, "p": i * i * r}
    if i is not None and p is not None:
        if i == 0 or p == 0:
            raise RangeError("with I and P given, both must be non-zero", fix="give I and R, or V and I instead")
        return {"v": p / i, "i": i, "r": p / (i * i), "p": p}
    return {"v": math.sqrt(p * r), "i": math.sqrt(p / r), "r": r, "p": p}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="resistors_series_parallel",
    title="Resistors in series and in parallel (any number)",
    description="Equivalent resistance of a list of resistors connected all in series and all in parallel.",
    inputs=[Input("resistances", "ohm", "list of resistances, e.g. [\"1 kohm\", \"2.2 kohm\"]", many=True,
                  min_items=2, max_items=200, gt=0)],
    outputs=[Output("r_series", "ohm", "series equivalent R1 + R2 + ..."),
             Output("r_parallel", "ohm", "parallel equivalent 1/(1/R1 + 1/R2 + ...)"),
             Output("g_parallel", "S", "total conductance of the parallel combination")],
    formula=["R_series = sum(R_k)", "1/R_parallel = sum(1/R_k)"],
    assumptions=["ideal resistors", "all resistors either in one series string or all in parallel"],
    citations=[R.SERIES_PARALLEL_R],
    confidence="high",
    tags=["resistor", "series", "parallel", "equivalent resistance", "combine", "total resistance"],
    golden=[
        Golden({"resistances": ["100 ohm", "220 ohm"]}, {"r_series": 320.0, "r_parallel": 68.75},
               source="hand: 100 + 220 = 320 ohm; 100*220/320 = 22000/320 = 68.75 ohm", kind="hand"),
        Golden({"resistances": ["1 kohm", "2.2 kohm", "4.7 kohm"]},
               {"r_series": 7900.0, "r_parallel": 599.7679814385151},
               source="hand: 1000 + 2200 + 4700 = 7900 ohm; 1/(1/1000 + 1/2200 + 1/4700) = "
                      "1/(1.0e-3 + 4.5454545e-4 + 2.1276596e-4) = 1/1.66731141e-3 = 599.768 ohm", kind="hand"),
        Golden({"resistances": ["10 ohm", "0 ohm"]}, raises="RangeError", source="zero resistance refused",
               kind="hand"),
    ],
)
def resistors_series_parallel(resistances):
    g = sum(1.0 / x for x in resistances)
    return {"r_series": sum(resistances), "r_parallel": 1.0 / g, "g_parallel": g}


@calculator(
    id="capacitors_series_parallel",
    title="Capacitors in series and in parallel (any number)",
    description="Equivalent capacitance of a list of capacitors connected all in parallel (they add) and all in "
                "series (reciprocals add).",
    inputs=[Input("capacitances", "F", "list of capacitances, e.g. [\"10 uF\", \"100 nF\"]", many=True,
                  min_items=2, max_items=200, gt=0)],
    outputs=[Output("c_parallel", "F", "parallel equivalent C1 + C2 + ..."),
             Output("c_series", "F", "series equivalent 1/(1/C1 + 1/C2 + ...)")],
    formula=["C_parallel = sum(C_k)", "1/C_series = sum(1/C_k)"],
    assumptions=["ideal capacitors (no leakage); series capacitors start uncharged"],
    citations=[R.LC_COMBINE],
    confidence="high",
    tags=["capacitor", "capacitance", "series", "parallel", "equivalent", "combine"],
    golden=[
        Golden({"capacitances": ["2 uF", "2 uF"]}, {"c_series": 1e-6, "c_parallel": 4e-6},
               source="hand: series 2*2/(2+2) = 1 uF; parallel 2 + 2 = 4 uF", kind="hand"),
        Golden({"capacitances": ["10 uF", "40 uF"]}, {"c_series": 8e-6, "c_parallel": 50e-6},
               source="hand: series 10*40/50 = 8 uF; parallel 10 + 40 = 50 uF", kind="hand"),
    ],
)
def capacitors_series_parallel(capacitances):
    return {"c_parallel": sum(capacitances), "c_series": 1.0 / sum(1.0 / x for x in capacitances)}


@calculator(
    id="inductors_series_parallel",
    title="Inductors in series and in parallel (any number, no coupling)",
    description="Equivalent inductance of a list of magnetically uncoupled inductors all in series (they add) and "
                "all in parallel (reciprocals add).",
    inputs=[Input("inductances", "H", "list of inductances, e.g. [\"10 uH\", \"22 uH\"]", many=True,
                  min_items=2, max_items=200, gt=0)],
    outputs=[Output("l_series", "H", "series equivalent L1 + L2 + ..."),
             Output("l_parallel", "H", "parallel equivalent 1/(1/L1 + 1/L2 + ...)")],
    formula=["L_series = sum(L_k)", "1/L_parallel = sum(1/L_k)"],
    assumptions=["no mutual inductance between the inductors", "ideal inductors"],
    citations=[R.LC_COMBINE],
    confidence="high",
    tags=["inductor", "inductance", "series", "parallel", "equivalent", "combine"],
    golden=[
        Golden({"inductances": ["4 mH", "4 mH"]}, {"l_series": 8e-3, "l_parallel": 2e-3},
               source="hand: 4 + 4 = 8 mH; 4*4/8 = 2 mH", kind="hand"),
        Golden({"inductances": ["60 mH", "30 mH"]}, {"l_series": 90e-3, "l_parallel": 20e-3},
               source="hand: 60 + 30 = 90 mH; 60*30/90 = 1800/90 = 20 mH", kind="hand"),
    ],
)
def inductors_series_parallel(inductances):
    return {"l_series": sum(inductances), "l_parallel": 1.0 / sum(1.0 / x for x in inductances)}


@calculator(
    id="parallel_resistor_for_target",
    title="Resistor to put in parallel to reach a target resistance",
    description="Value of the resistor that, placed in parallel with an existing resistor, gives a lower target "
                "resistance (trimming a resistance down).",
    inputs=[Input("r_existing", "ohm", "resistance already in the circuit", gt=0),
            Input("r_target", "ohm", "wanted parallel combination (must be below r_existing)", gt=0)],
    outputs=[Output("r_parallel", "ohm", "resistor to add in parallel")],
    formula=["R_p = R_existing * R_target / (R_existing - R_target)"],
    assumptions=["ideal resistors"],
    citations=[R.SERIES_PARALLEL_R],
    confidence="high",
    tags=["parallel resistor", "trim", "target resistance", "shunt resistor", "lower resistance"],
    constraints=[Constraint("r_target < r_existing", lambda v: v["r_target"] < v["r_existing"],
                            fix="a parallel resistor can only lower the resistance: r_target must be below "
                                "r_existing (use a series resistor to raise it)")],
    golden=[
        Golden({"r_existing": "10 kohm", "r_target": "8 kohm"}, {"r_parallel": 40000.0},
               source="hand: 10000*8000/(10000 - 8000) = 8e7/2000 = 40000 ohm", kind="hand"),
        Golden({"r_existing": "1 kohm", "r_target": "750 ohm"}, {"r_parallel": 3000.0},
               source="hand: 1000*750/250 = 3000 ohm", kind="hand"),
        Golden({"r_existing": "1 kohm", "r_target": "2 kohm"}, raises="InputError",
               source="target above existing -> refused", kind="hand"),
    ],
)
def parallel_resistor_for_target(r_existing, r_target):
    return {"r_parallel": r_existing * r_target / (r_existing - r_target)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="voltage_divider",
    title="Resistive voltage divider (loaded or unloaded, with tolerance worst case)",
    description="Output voltage of a two-resistor divider, optionally with a load resistor on the output and "
                "a resistor tolerance for worst-case min/max output. Also the Thevenin (source) resistance seen "
                "by the load and the resistor powers.",
    inputs=[
        Input("vin", "V", "voltage across the whole divider (input)"),
        Input("r_top", "ohm", "resistor from the input to the output node", gt=0),
        Input("r_bottom", "ohm", "resistor from the output node to ground", gt=0),
        Input("r_load", "ohm", "load resistance from the output node to ground (omit for no load)",
              optional=True, gt=0),
        Input("tolerance", "%", "resistor tolerance, +/- percent, for the worst-case min/max (omit for nominal)",
              optional=True, min=0, lt=100),
    ],
    outputs=[
        Output("vout", "V", "output voltage (with the load if given), nominal resistor values"),
        Output("vout_unloaded", "V", "output voltage without load"),
        Output("ratio", "1", "vout / vin"),
        Output("r_thevenin", "ohm", "Thevenin resistance of the divider output, r_top || r_bottom"),
        Output("i_top", "A", "current through r_top"),
        Output("p_top", "W", "power in r_top"),
        Output("p_bottom", "W", "power in r_bottom"),
        Output("vout_min", "V", "worst-case minimum output (r_top at +tol, r_bottom at -tol); = vout if no "
                                "tolerance is given"),
        Output("vout_max", "V", "worst-case maximum output (r_top at -tol, r_bottom at +tol)"),
    ],
    formula=["R_b' = R_bottom || R_load (= R_bottom when unloaded)", "Vout = Vin * R_b' / (R_top + R_b')",
             "R_th = R_top * R_bottom / (R_top + R_bottom)",
             "Vout_max = Vin*R_b'(R_b(1+t))/(R_t(1-t) + R_b'(R_b(1+t))), Vout_min with the signs swapped"],
    assumptions=["ideal resistors", "load resistance exact (only the two divider resistors carry tolerance)",
                 "DC or in-phase (resistive) AC"],
    citations=[R.DIVIDERS, R.THEVENIN],
    confidence="high",
    tags=["voltage divider", "resistor divider", "potential divider", "vout", "loaded divider", "tolerance",
          "worst case", "thevenin"],
    golden=[
        Golden({"vin": "100 V", "r_top": "25 kohm", "r_bottom": "100 kohm", "tolerance": "10 %"},
               {"vout": 80.0, "vout_max": 83.01886792452831, "vout_min": 76.59574468085107,
                "r_thevenin": 20000.0},
               source="hand (values of the Nilsson & Riedel 11e Sec. 3.3 tolerance example): vo = 100*100/125 = "
                      "80 V; vo_max = 100*110/(110 + 22.5) = 83.019 V; vo_min = 100*90/(90 + 27.5) = 76.596 V; "
                      "R_th = 25*100/125 = 20 kohm", kind="hand"),
        Golden({"vin": "12 V", "r_top": "10 kohm", "r_bottom": "10 kohm", "r_load": "10 kohm"},
               {"vout": 4.0, "vout_unloaded": 6.0, "i_top": 0.8e-3, "p_top": 6.4e-3, "p_bottom": 1.6e-3},
               source="hand: R_b' = 10k||10k = 5k; vout = 12*5/15 = 4 V; unloaded 12*10/20 = 6 V; i_top = 8/10k "
                      "= 0.8 mA; p_top = 0.8e-3^2*1e4 = 6.4 mW; p_bottom = 4^2/1e4 = 1.6 mW", kind="hand"),
        Golden({"vin": "12 V", "r_top": "0 ohm", "r_bottom": "10 kohm"}, raises="RangeError",
               source="r_top must be > 0", kind="hand"),
    ],
)
def voltage_divider(vin, r_top, r_bottom, r_load, tolerance):
    def ratio(rt, rb):
        rbe = rb if r_load is None else par(rb, r_load)
        return rbe / (rt + rbe)
    k = ratio(r_top, r_bottom)
    vout = vin * k
    i_top = (vin - vout) / r_top
    t = (tolerance or 0.0) / 100.0
    a, b = vin * ratio(r_top * (1 - t), r_bottom * (1 + t)), vin * ratio(r_top * (1 + t), r_bottom * (1 - t))
    return {"vout": vout, "vout_unloaded": vin * r_bottom / (r_top + r_bottom), "ratio": k,
            "r_thevenin": par(r_top, r_bottom), "i_top": i_top, "p_top": i_top * i_top * r_top,
            "p_bottom": vout * vout / r_bottom, "vout_min": min(a, b), "vout_max": max(a, b)}


@calculator(
    id="current_divider",
    title="Current divider: split of a current among parallel resistors",
    description="Branch currents when a total current flows into resistors connected in parallel, and the common "
                "voltage across them.",
    inputs=[Input("i_total", "A", "total current entering the parallel group"),
            Input("resistances", "ohm", "list of the parallel branch resistances", many=True, min_items=2,
                  max_items=200, gt=0)],
    outputs=[Output("branch_currents", "A", "current in each branch, same order as the resistances", many=True),
             Output("voltage", "V", "voltage across the parallel group"),
             Output("r_parallel", "ohm", "parallel equivalent resistance")],
    formula=["R_p = 1 / sum(1/R_k)", "V = I_total * R_p", "I_k = V / R_k = I_total * R_p / R_k"],
    assumptions=["ideal resistors", "all branches in parallel between the same two nodes"],
    citations=[R.DIVIDERS],
    confidence="high",
    tags=["current divider", "parallel", "branch current", "share", "split current"],
    golden=[
        Golden({"i_total": "3 A", "resistances": ["10 ohm", "20 ohm"]},
               {"branch_currents": [2.0, 1.0], "voltage": 20.0},
               source="hand: R_p = 10*20/30 = 6.667 ohm; V = 3*6.667 = 20 V; I1 = 20/10 = 2 A; I2 = 20/20 = 1 A",
               kind="hand"),
        Golden({"i_total": "10 mA", "resistances": ["1 kohm", "4 kohm"]},
               {"branch_currents": [8e-3, 2e-3], "voltage": 8.0, "r_parallel": 800.0},
               source="hand: R_p = 1k*4k/5k = 800 ohm; V = 10e-3*800 = 8 V; I1 = 8 mA; I2 = 2 mA", kind="hand"),
    ],
)
def current_divider(i_total, resistances):
    rp = 1.0 / sum(1.0 / x for x in resistances)
    v = i_total * rp
    return {"branch_currents": [v / x for x in resistances], "voltage": v, "r_parallel": rp}


# ------------------------------------------------------------------------------------------------------------
_DY = ["r_ab", "r_bc", "r_ca"]
_YD = ["r_a", "r_b", "r_c"]


@calculator(
    id="delta_wye_transform",
    title="Delta (pi) to wye / star (tee) resistor network conversion, both directions",
    description="Converts three resistors in delta (r_ab between terminals a-b, r_bc between b-c, r_ca between "
                "c-a) to the equivalent wye (r_a, r_b, r_c from each terminal to the star point), or the reverse. "
                "Give either all three delta resistors or all three wye resistors.",
    inputs=[Input(n, "ohm", f"delta resistor between terminals {n[2]} and {n[3]}", optional=True, gt=0)
            for n in _DY] +
           [Input(n, "ohm", f"wye resistor from terminal {n[2]} to the star point", optional=True, gt=0)
            for n in _YD],
    outputs=[Output("r_a", "ohm", "wye resistor at terminal a"), Output("r_b", "ohm", "wye resistor at terminal b"),
             Output("r_c", "ohm", "wye resistor at terminal c"),
             Output("r_ab", "ohm", "delta resistor a-b"), Output("r_bc", "ohm", "delta resistor b-c"),
             Output("r_ca", "ohm", "delta resistor c-a")],
    formula=["S = r_ab + r_bc + r_ca; r_a = r_ab*r_ca/S, r_b = r_ab*r_bc/S, r_c = r_bc*r_ca/S",
             "N = r_a*r_b + r_b*r_c + r_c*r_a; r_ab = N/r_c, r_bc = N/r_a, r_ca = N/r_b"],
    assumptions=["linear resistors (the same formulas hold for impedances at one frequency)"],
    citations=[R.DELTA_WYE],
    confidence="high",
    tags=["delta wye", "delta star", "star delta", "pi tee", "y delta", "transform", "conversion", "convert",
          "bridge network"],
    constraints=[Constraint("give all of r_ab, r_bc, r_ca (delta) OR all of r_a, r_b, r_c (wye)",
                            lambda v: (all(v[k] is not None for k in _DY) and all(v[k] is None for k in _YD))
                            or (all(v[k] is not None for k in _YD) and all(v[k] is None for k in _DY)),
                            fix="pass exactly the three delta resistors, or exactly the three wye resistors")],
    golden=[
        Golden({"r_ab": "100 ohm", "r_bc": "25 ohm", "r_ca": "125 ohm"},
               {"r_a": 50.0, "r_b": 10.0, "r_c": 12.5},
               source="hand (delta values of Nilsson & Riedel 11e Example 3.7, 100/125/25 ohm -> 50/12.5/10 ohm): "
                      "S = 250; r_a = 100*125/250 = 50; r_b = 100*25/250 = 10; r_c = 25*125/250 = 12.5 ohm",
               kind="hand"),
        Golden({"r_a": "50 ohm", "r_b": "10 ohm", "r_c": "12.5 ohm"},
               {"r_ab": 100.0, "r_bc": 25.0, "r_ca": 125.0},
               source="hand: N = 50*10 + 10*12.5 + 12.5*50 = 1250; r_ab = 1250/12.5 = 100; r_bc = 1250/50 = 25; "
                      "r_ca = 1250/10 = 125 ohm", kind="hand"),
        Golden({"r_ab": "30 ohm", "r_bc": "30 ohm", "r_ca": "30 ohm"}, {"r_a": 10.0, "r_b": 10.0, "r_c": 10.0},
               source="hand: balanced delta, r_Y = 30*30/90 = 10 ohm", kind="hand"),
        Golden({"r_ab": "30 ohm", "r_bc": "30 ohm"}, raises="InputError", source="incomplete delta refused",
               kind="hand"),
    ],
)
def delta_wye_transform(r_ab, r_bc, r_ca, r_a, r_b, r_c):
    if r_ab is not None:
        s = r_ab + r_bc + r_ca
        r_a, r_b, r_c = r_ab * r_ca / s, r_ab * r_bc / s, r_bc * r_ca / s
    else:
        n = r_a * r_b + r_b * r_c + r_c * r_a
        r_ab, r_bc, r_ca = n / r_c, n / r_a, n / r_b
    return {"r_a": r_a, "r_b": r_b, "r_c": r_c, "r_ab": r_ab, "r_bc": r_bc, "r_ca": r_ca}


@calculator(
    id="wheatstone_bridge",
    title="Wheatstone bridge output voltage, balance and output resistance",
    description="Bridge excited by vin: left arm r1 (top) and r2 (bottom), right arm r3 (top) and r4 (bottom). "
                "Output = V(left midpoint) - V(right midpoint). Also the r4 that balances the bridge and the "
                "Thevenin resistance seen by a meter across the output.",
    inputs=[Input("vin", "V", "bridge excitation voltage"),
            Input("r1", "ohm", "left arm, top resistor (from +vin to the left output node)", gt=0),
            Input("r2", "ohm", "left arm, bottom resistor (left output node to ground)", gt=0),
            Input("r3", "ohm", "right arm, top resistor (from +vin to the right output node)", gt=0),
            Input("r4", "ohm", "right arm, bottom resistor (right output node to ground)", gt=0)],
    outputs=[Output("vout", "V", "open-circuit output V_left - V_right"),
             Output("balanced", "bool", "true when r1*r4 = r2*r3 (zero output)"),
             Output("r4_for_balance", "ohm", "value of r4 that would balance the bridge, r3*r2/r1"),
             Output("r_out", "ohm", "Thevenin resistance across the output, r1||r2 + r3||r4")],
    formula=["Vout = Vin * (R2/(R1 + R2) - R4/(R3 + R4))", "balance: R1*R4 = R2*R3", "R_out = R1||R2 + R3||R4"],
    assumptions=["ideal resistors", "open-circuit (high-impedance) output measurement"],
    citations=[R.WHEATSTONE, R.THEVENIN],
    confidence="high",
    tags=["wheatstone", "bridge", "strain gauge", "balance", "null", "sensor bridge"],
    golden=[
        Golden({"vin": "10 V", "r1": "1 kohm", "r2": "1 kohm", "r3": "1 kohm", "r4": "1 kohm"},
               {"vout": 0.0, "balanced": True, "r4_for_balance": 1000.0, "r_out": 1000.0}, abs_tol=1e-12,
               source="hand: all equal -> balanced, vout = 10*(0.5 - 0.5) = 0 V; r_out = 500 + 500 = 1000 ohm",
               kind="hand"),
        Golden({"vin": "10 V", "r1": "1000 ohm", "r2": "1010 ohm", "r3": "1000 ohm", "r4": "1000 ohm"},
               {"vout": 0.024875621890547, "balanced": False, "r4_for_balance": 1010.0,
                "r_out": 1002.4875621890547},
               source="hand: 10*(1010/2010 - 1000/2000) = 10*(0.50248756 - 0.5) = 0.0248756 V; r4_bal = "
                      "1000*1010/1000 = 1010 ohm; r_out = 1000*1010/2010 + 500 = 502.4876 + 500 = 1002.4876 ohm",
               kind="hand"),
    ],
)
def wheatstone_bridge(vin, r1, r2, r3, r4):
    vout = vin * (r2 / (r1 + r2) - r4 / (r3 + r4))
    return {"vout": vout, "balanced": math.isclose(r1 * r4, r2 * r3, rel_tol=1e-9),
            "r4_for_balance": r3 * r2 / r1, "r_out": par(r1, r2) + par(r3, r4)}


@calculator(
    id="source_load_power",
    title="Source with internal resistance driving a load: power, efficiency, maximum power",
    description="A Thevenin source (open-circuit voltage + internal/series resistance, e.g. a battery, a sensor, a "
                "divider output) driving a resistive load: load current, voltage and power, efficiency, and the "
                "maximum power available (load = source resistance).",
    inputs=[Input("v_source", "V", "open-circuit (Thevenin) source voltage"),
            Input("r_source", "ohm", "source internal / Thevenin resistance", gt=0,
                  fix="for an ideal (zero-resistance) source use ohms_law instead"),
            Input("r_load", "ohm", "load resistance", gt=0)],
    outputs=[Output("i", "A", "load current"), Output("v_load", "V", "voltage at the load"),
             Output("p_load", "W", "power delivered to the load"),
             Output("p_source_loss", "W", "power lost in the source resistance"),
             Output("efficiency", "%", "p_load / total power"),
             Output("p_max_available", "W", "maximum load power V^2/(4 R_source), at r_load = r_source"),
             Output("r_load_for_max_power", "ohm", "load resistance for maximum power transfer (= r_source)")],
    formula=["I = V / (R_s + R_L)", "V_L = I * R_L", "P_L = I^2 R_L", "eta = R_L / (R_s + R_L)",
             "P_max = V^2 / (4 R_s) at R_L = R_s"],
    assumptions=["linear source (constant V and R_s)", "resistive load"],
    citations=[R.THEVENIN],
    confidence="high",
    tags=["thevenin", "maximum power transfer", "internal resistance", "battery", "load", "efficiency",
          "source resistance"],
    golden=[
        Golden({"v_source": "12 V", "r_source": "2 ohm", "r_load": "2 ohm"},
               {"i": 3.0, "v_load": 6.0, "p_load": 18.0, "efficiency": 50.0, "p_max_available": 18.0},
               source="hand: I = 12/4 = 3 A; V_L = 6 V; P_L = 9*2 = 18 W; eta = 50 %; Pmax = 144/8 = 18 W",
               kind="hand"),
        Golden({"v_source": "12 V", "r_source": "0.5 ohm", "r_load": "5.5 ohm"},
               {"i": 2.0, "v_load": 11.0, "p_load": 22.0, "p_source_loss": 2.0, "efficiency": 91.66666666666667,
                "p_max_available": 72.0},
               source="hand: I = 12/6 = 2 A; V_L = 11 V; P_L = 4*5.5 = 22 W; loss = 4*0.5 = 2 W; eta = 22/24 = "
                      "91.667 %; Pmax = 144/2 = 72 W", kind="hand"),
    ],
)
def source_load_power(v_source, r_source, r_load):
    i = v_source / (r_source + r_load)
    return {"i": i, "v_load": i * r_load, "p_load": i * i * r_load, "p_source_loss": i * i * r_source,
            "efficiency": 100.0 * r_load / (r_source + r_load), "p_max_available": v_source ** 2 / (4 * r_source),
            "r_load_for_max_power": r_source}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="capacitor_energy",
    title="Energy and charge stored in a capacitor (and usable energy between two voltages)",
    description="Stored energy W = C V^2 / 2 and charge Q = C V; with v_final, the energy released when the "
                "capacitor discharges from v to v_final (e.g. supercapacitor down to a converter's minimum input).",
    inputs=[Input("c", "F", "capacitance", gt=0),
            Input("v", "V", "capacitor voltage (initial)"),
            Input("v_final", "V", "voltage after discharge, for the usable-energy output", default="0 V",
                  default_note="full discharge to 0 V")],
    outputs=[Output("energy", "J", "energy stored at voltage v"),
             Output("usable_energy", "J", "energy released going from v to v_final"),
             Output("charge", "C", "charge stored at voltage v"),
             Output("charge_released", "C", "charge released going from v to v_final")],
    formula=["W = C V^2 / 2", "W_usable = C (V^2 - V_final^2) / 2", "Q = C V"],
    assumptions=["ideal capacitor (constant C, no leakage, no ESR loss)",
                 "v_final is reached by DISCHARGE from v: same polarity and |v_final| <= |v|"],
    citations=[R.CAPACITOR],
    confidence="high",
    tags=["capacitor", "energy", "joules", "charge", "supercapacitor", "stored energy", "hold-up"],
    constraints=[Constraint("v_final lies between 0 V and v (a discharge: same sign, |v_final| <= |v|)",
                            lambda x: (x["v_final"] == 0 or x["v"] * x["v_final"] > 0)
                            and abs(x["v_final"]) <= abs(x["v"]),
                            fix="v_final is the voltage AFTER discharging from v, so it must lie between 0 V and v. "
                                "For charging from a lower to a higher voltage, swap them (v = the higher voltage, "
                                "v_final = the lower one): usable_energy is then the energy the charge adds")],
    golden=[
        Golden({"c": "1 uF", "v": "10 V"}, {"energy": 50e-6, "charge": 10e-6, "usable_energy": 50e-6},
               source="hand: W = 1e-6*100/2 = 50 uJ; Q = 1e-6*10 = 10 uC", kind="hand"),
        Golden({"c": "1 F", "v": "2.7 V", "v_final": "1.35 V"},
               {"energy": 3.645, "usable_energy": 2.73375, "charge_released": 1.35},
               source="hand: W = 1*2.7^2/2 = 7.29/2 = 3.645 J; usable = (7.29 - 1.8225)/2 = 2.73375 J; dQ = 1*1.35 C",
               kind="hand"),
        Golden({"c": "1 F", "v": "1 V", "v_final": "2 V"}, raises="InputError",
               source="v_final above v is a charge, not a discharge -> refused (would give negative usable "
                      "energy)", kind="hand"),
        Golden({"c": "1 F", "v": "5 V", "v_final": "-1 V"}, raises="InputError",
               source="v_final of opposite polarity is not a discharge to v_final -> refused", kind="hand"),
        Golden({"c": "100 uF", "v": "-12 V", "v_final": "-6 V"},
               {"energy": 7.2e-3, "usable_energy": 5.4e-3, "charge": -1.2e-3, "charge_released": -6e-4},
               source="hand: W = 1e-4*144/2 = 7.2 mJ; usable = 1e-4*(144 - 36)/2 = 5.4 mJ; Q = 1e-4*(-12) = "
                      "-1.2 mC; dQ = 1e-4*(-12 + 6) = -0.6 mC (negative-rail capacitor)", kind="hand"),
    ],
)
def capacitor_energy(c, v, v_final):
    return {"energy": 0.5 * c * v * v, "usable_energy": 0.5 * c * (v * v - v_final * v_final), "charge": c * v,
            "charge_released": c * (v - v_final)}


@calculator(
    id="inductor_energy",
    title="Energy stored in an inductor and its flux linkage",
    description="Magnetic energy W = L I^2 / 2 and flux linkage lambda = L I of an inductor carrying current I.",
    inputs=[Input("l", "H", "inductance", gt=0), Input("i", "A", "inductor current")],
    outputs=[Output("energy", "J", "stored magnetic energy"), Output("flux_linkage", "Wb", "flux linkage L*I")],
    formula=["W = L I^2 / 2", "lambda = L I"],
    assumptions=["linear inductor (no core saturation)"],
    citations=[R.INDUCTOR],
    confidence="high",
    tags=["inductor", "energy", "flux linkage", "coil", "stored energy", "relay coil"],
    golden=[
        Golden({"l": "10 mH", "i": "2 A"}, {"energy": 0.02, "flux_linkage": 0.02},
               source="hand: W = 0.01*4/2 = 0.02 J; lambda = 0.01*2 = 0.02 Wb", kind="hand"),
        Golden({"l": "100 uH", "i": "5 A"}, {"energy": 1.25e-3, "flux_linkage": 5e-4},
               source="hand: W = 1e-4*25/2 = 1.25 mJ; lambda = 1e-4*5 = 0.5 mWb", kind="hand"),
    ],
)
def inductor_energy(l, i):
    return {"energy": 0.5 * l * i * i, "flux_linkage": l * i}


@calculator(
    id="capacitor_current_dvdt",
    title="Capacitor current from slew rate, i = C dv/dt (give any two)",
    description="Relates capacitor current, capacitance and rate of change of voltage: inrush/charging current, "
                "how fast a current charges a capacitor, or the C needed for a given slew. Give exactly two.",
    inputs=[Input("i", "A", "capacitor current", optional=True),
            Input("c", "F", "capacitance", optional=True, gt=0),
            Input("dv_dt", "V/s", "rate of change of the capacitor voltage, e.g. '1 V/us'", optional=True)],
    outputs=[Output("i", "A", "capacitor current"), Output("c", "F", "capacitance"),
             Output("dv_dt", "V/s", "voltage slew rate")],
    formula=["i = C dv/dt"],
    assumptions=["ideal capacitor", "constant current / constant slew over the interval considered"],
    citations=[R.CAPACITOR],
    confidence="high",
    tags=["capacitor", "dv/dt", "slew rate", "inrush current", "charging current", "i = c dv/dt"],
    constraints=[Constraint.exactly(2, ["i", "c", "dv_dt"])],
    golden=[
        Golden({"c": "100 nF", "dv_dt": "1 V/us"}, {"i": 0.1},
               source="hand: i = 100e-9*1e6 = 0.1 A", kind="hand"),
        Golden({"i": "1 mA", "c": "10 uF"}, {"dv_dt": 100.0},
               source="hand: dv/dt = 1e-3/10e-6 = 100 V/s", kind="hand"),
        Golden({"i": "2 A", "dv_dt": "10 V/ms"}, {"c": 2e-4},
               source="hand: C = 2/1e4 = 200 uF", kind="hand"),
    ],
)
def capacitor_current_dvdt(i, c, dv_dt):
    if i is None:
        i = c * dv_dt
    elif c is None:
        if dv_dt == 0:
            raise RangeError("dv/dt = 0 gives no capacitance", fix="give a non-zero dv_dt")
        c = i / dv_dt
        if c <= 0:
            raise RangeError("i and dv/dt have opposite signs", fix="use the same sign for i and dv_dt")
    else:
        dv_dt = i / c
    return {"i": i, "c": c, "dv_dt": dv_dt}


@calculator(
    id="inductor_voltage_didt",
    title="Inductor voltage from current slew, v = L di/dt (give any two)",
    description="Relates inductor voltage, inductance and rate of change of current: inductive kick, current "
                "ramp rate in a switching inductor, or the L needed for a given ripple slope. Give exactly two.",
    inputs=[Input("v", "V", "inductor voltage", optional=True),
            Input("l", "H", "inductance", optional=True, gt=0),
            Input("di_dt", "A/s", "rate of change of the inductor current, e.g. '1 A/us'", optional=True)],
    outputs=[Output("v", "V", "inductor voltage"), Output("l", "H", "inductance"),
             Output("di_dt", "A/s", "current slew rate")],
    formula=["v = L di/dt"],
    assumptions=["ideal linear inductor (no saturation, no winding resistance)"],
    citations=[R.INDUCTOR],
    confidence="high",
    tags=["inductor", "di/dt", "inductive kick", "flyback", "back emf", "ramp", "v = l di/dt"],
    constraints=[Constraint.exactly(2, ["v", "l", "di_dt"])],
    golden=[
        Golden({"v": "12 V", "l": "10 uH"}, {"di_dt": 1.2e6},
               source="hand: di/dt = 12/10e-6 = 1.2e6 A/s (1.2 A/us)", kind="hand"),
        Golden({"l": "1 mH", "di_dt": "1 A/us"}, {"v": 1000.0},
               source="hand: v = 1e-3*1e6 = 1000 V", kind="hand"),
    ],
)
def inductor_voltage_didt(v, l, di_dt):
    if v is None:
        v = l * di_dt
    elif l is None:
        if di_dt == 0:
            raise RangeError("di/dt = 0 gives no inductance", fix="give a non-zero di_dt")
        l = v / di_dt
        if l <= 0:
            raise RangeError("v and di/dt have opposite signs", fix="use the same sign for v and di_dt")
    else:
        di_dt = v / l
    return {"v": v, "l": l, "di_dt": di_dt}
