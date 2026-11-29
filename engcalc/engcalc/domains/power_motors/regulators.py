"""Regulator calculators: linear (LDO) dissipation, efficiency and junction temperature; buck, boost and
buck-boost (inverting / SEPIC / Cuk) duty cycle, inductor and output-capacitor sizing; feedback divider;
converter power balance.

Buck and boost design equations follow TI SLVA477C / SLVA372D exactly as printed (continuous conduction mode).
RMS currents use the standard waveform results of Erickson & Maksimovic, Appendix A.
"""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator

from ._refs import (BOOST_COUT, BOOST_DIODE, BOOST_DUTY, BOOST_L, BUCK_COUT, BUCK_DIODE, BUCK_DUTY, BUCK_FB,
                    BUCK_L, EM_CCM, EM_DCM, EM_EFF, EM_RMS, EM_TOPOLOGIES, LDO_EFF, LDO_THERMAL)

_EFF = Input("efficiency", "1", "estimated converter efficiency (fraction, e.g. '90 %')", default=1.0,
             default_note="1 = ideal lossless converter; SLVA477C/SLVA372D use an estimated efficiency - pass one "
                          "for a realistic duty cycle", gt=0, max=1,
             range_note="a fraction between 0 and 1 (pass '90 %' or 0.9)")
_FSW = Input("f_sw", "Hz", "switching frequency (e.g. '500 kHz')", gt=0, max="100 MHz",
             range_note="above 100 MHz is outside switch-mode practice")


# =============================================================================================================
@calculator(
    id="linear_regulator",
    title="Linear regulator (LDO) power dissipation, efficiency and dropout check",
    description="Power dissipated in a linear regulator and its efficiency including quiescent (ground) "
                "current; optionally refuses an input voltage that is below Vout + dropout.",
    inputs=[
        Input("vin", "V", "input voltage", gt=0),
        Input("vout", "V", "regulated output voltage", gt=0),
        Input("i_load", "A", "load (output) current", gt=0),
        Input("i_quiescent", "A", "quiescent / ground current of the regulator (datasheet)", default=0.0,
              default_note="0 neglects the regulator's own ground current", min=0),
        Input("dropout_voltage", "V", "dropout voltage at this load current (datasheet), optional", optional=True,
              min=0),
    ],
    outputs=[
        Output("p_dissipation", "W", "power dissipated in the regulator (Vin - Vout) Iload + Vin Iq"),
        Output("efficiency", "1", "efficiency Vout Iload / (Vin (Iload + Iq))"),
        Output("headroom", "V", "input-output voltage difference Vin - Vout"),
        Output("input_current", "A", "input current Iload + Iq"),
        Output("output_power", "W", "power delivered to the load Vout Iload"),
    ],
    formula=[("eta = Io Vo / ((Io + Iq) Vi)", LDO_EFF), "P_D = (Vi - Vo) Io + Vi Iq",
             "regulation requires Vi - Vo >= V_dropout"],
    assumptions=["regulator in regulation (not in dropout)", "steady DC load"],
    citations=[LDO_EFF, LDO_THERMAL],
    confidence="high",
    tags=["ldo", "linear regulator", "power dissipation", "efficiency", "dropout", "7805", "ams1117", "heat"],
    constraints=[Constraint("vin > vout", lambda v: v["vin"] > v["vout"],
                            fix="a linear regulator can only step down: vin must exceed vout")],
    golden=[
        Golden({"vin": "4.5 V", "vout": "3.3 V", "i_load": "100 mA", "i_quiescent": "17 uA"},
               {"efficiency": 0.733}, rel_tol=1e-3,
               source="TI SLVA079 (1999) Sec. 4 Example 1 (TPS76933, Vi 4.5 V, Io 100 mA, Iq 17 uA): minimum "
                      "efficiency 73.3 %", kind="published"),
        Golden({"vin": "4 V", "vout": "3.3 V", "i_load": "100 mA", "i_quiescent": "17 uA"},
               {"efficiency": 0.825}, rel_tol=1e-3,
               source="TI SLVA079 (1999) Sec. 4 Example 2 (input 3.6 V to 4 V): minimum efficiency 82.5 %",
               kind="published"),
        Golden({"vin": "4.5 V", "vout": "3.3 V", "i_load": "100 mA", "i_quiescent": "17 uA"},
               {"p_dissipation": 0.1200765, "headroom": 1.2, "input_current": 0.100017, "output_power": 0.33},
               source="hand: P = 1.2*0.1 + 4.5*17e-6 = 0.12 + 7.65e-5 = 0.1200765 W; Iin = 0.100017 A; "
                      "Pout = 3.3*0.1 = 0.33 W", kind="hand"),
        Golden({"vin": "3.5 V", "vout": "3.3 V", "i_load": "1 A", "dropout_voltage": "350 mV"},
               raises="RangeError", source="TI SLVA079 Sec. 1: TPS76733 dropout 350 mV at 1 A, so it drops out "
                                           "below 3.65 V input; 3.5 V is refused", kind="published"),
    ],
)
def linear_regulator(vin, vout, i_load, i_quiescent, dropout_voltage):
    head = vin - vout
    if dropout_voltage is not None and head < dropout_voltage:
        raise RangeError(f"headroom Vin - Vout = {head:.4g} V is below the dropout voltage {dropout_voltage:.4g} V: "
                         "the regulator is in dropout and does not regulate",
                         fix=f"raise vin to at least {vout + dropout_voltage:.4g} V or use a lower-dropout part")
    iin = i_load + i_quiescent
    return {"p_dissipation": head * i_load + vin * i_quiescent, "efficiency": vout * i_load / (vin * iin),
            "headroom": head, "input_current": iin, "output_power": vout * i_load}


@calculator(
    id="linear_regulator_thermal",
    title="Linear regulator junction temperature and maximum allowed dissipation (theta_JA)",
    description="Junction temperature of a linear regulator from its dissipation and junction-to-ambient "
                "thermal resistance, and the maximum dissipation allowed for a maximum junction temperature.",
    inputs=[
        Input("vin", "V", "input voltage", gt=0),
        Input("vout", "V", "output voltage", gt=0),
        Input("i_load", "A", "load current", gt=0),
        Input("theta_ja", "K/W", "junction-to-ambient thermal resistance of the package on your board "
                                 "(datasheet, e.g. '50 K/W')", gt=0, max=2000),
        Input("t_ambient", "degC", "ambient temperature", min=-60, max=150),
        Input("tj_max", "degC", "maximum allowed junction temperature (datasheet, e.g. '125 degC')", min=0, max=250),
    ],
    outputs=[
        Output("p_dissipation", "W", "dissipation (Vin - Vout) Iload"),
        Output("t_junction", "degC", "junction temperature TA + P theta_JA"),
        Output("p_max", "W", "maximum allowed dissipation (TJmax - TA) / theta_JA"),
        Output("thermal_margin", "delta_K", "TJmax - TJ (negative = overheating)"),
        Output("within_limit", "bool", "true if TJ <= TJmax"),
    ],
    formula=[("PD(max) = (TJmax - TA) / R_thetaJA", LDO_THERMAL), ("PD = (Vi - Vo) Io", LDO_THERMAL),
             "TJ = TA + PD * R_thetaJA"],
    assumptions=["steady state", "quiescent-current dissipation neglected (SLVA079 Eq. 11)",
                 "theta_JA valid for the actual board layout and airflow (datasheet values are for a standard "
                 "JEDEC test board)"],
    citations=[LDO_THERMAL],
    confidence="high",
    tags=["ldo", "junction temperature", "thermal", "theta ja", "overheating", "power dissipation", "heatsink"],
    constraints=[Constraint("vin > vout", lambda v: v["vin"] > v["vout"], fix="vin must exceed vout"),
                 Constraint("tj_max > t_ambient", lambda v: v["tj_max"] > v["t_ambient"],
                            fix="the maximum junction temperature must exceed the ambient temperature")],
    golden=[
        Golden({"vin": "5 V", "vout": "3.3 V", "i_load": "100 mA", "theta_ja": "285 K/W", "t_ambient": "25 degC",
                "tj_max": "125 degC"},
               {"p_dissipation": 0.17, "t_junction": 73.45, "p_max": 0.3508771930, "thermal_margin": 51.55,
                "within_limit": True},
               source="hand (theta_JA 285 K/W is the SOT-23-5 value quoted in TI SLVA079 Sec. 12): P = 1.7*0.1 = "
                      "0.17 W; TJ = 25 + 0.17*285 = 73.45 degC; Pmax = 100/285 = 0.35088 W; margin = 51.55 K",
               kind="hand"),
        Golden({"vin": "12 V", "vout": "5 V", "i_load": "0.5 A", "theta_ja": "50 K/W", "t_ambient": "40 degC",
                "tj_max": "125 degC"},
               {"p_dissipation": 3.5, "t_junction": 215.0, "p_max": 1.7, "thermal_margin": -90.0,
                "within_limit": False},
               source="hand: P = 7*0.5 = 3.5 W; TJ = 40 + 3.5*50 = 215 degC; Pmax = 85/50 = 1.7 W; margin = "
                      "125 - 215 = -90 K", kind="hand"),
    ],
)
def linear_regulator_thermal(vin, vout, i_load, theta_ja, t_ambient, tj_max):
    p = (vin - vout) * i_load
    tj = t_ambient + p * theta_ja
    ok = tj <= tj_max
    w = [] if ok else [f"junction temperature {tj:.4g} degC exceeds TJmax {tj_max:.4g} degC: reduce Vin - Vout, "
                       "the load current, or theta_JA (copper area, heatsink), or use a switching regulator"]
    return {"p_dissipation": p, "t_junction": tj, "p_max": (tj_max - t_ambient) / theta_ja,
            "thermal_margin": tj_max - tj, "within_limit": ok, "_warnings": w}


# =============================================================================================================
@calculator(
    id="buck_converter",
    title="Buck (step-down) converter design: duty cycle, inductor, ripple, peak/RMS current (CCM)",
    description="Buck converter power stage in continuous conduction: duty cycle, inductor value for a ripple "
                "ratio (or ripple for a given inductor), peak/valley inductor current, diode current, switch and "
                "input-capacitor RMS currents. Give exactly one of inductance and ripple_ratio.",
    inputs=[
        Input("vin", "V", "input voltage (use the MAXIMUM input voltage for worst-case ripple)", gt=0),
        Input("vout", "V", "output voltage", gt=0),
        Input("i_out", "A", "output (load) current", gt=0),
        _FSW,
        _EFF,
        Input("inductance", "H", "inductor value (e.g. '10 uH'); give this OR ripple_ratio", optional=True, gt=0),
        Input("ripple_ratio", "1", "peak-to-peak inductor ripple as a fraction of i_out; give this OR inductance",
              optional=True, gt=0, lt=2, soft_min=0.2, soft_max=0.4,
              soft_note="SLVA477C Sec. 3 estimates the ripple as 0.2 to 0.4 x IOUT",
              range_note="CCM requires ripple < 2 x i_out"),
    ],
    outputs=[
        Output("duty", "1", "duty cycle D = Vout / (Vin eta)"),
        Output("inductance", "H", "inductor value (given or calculated)"),
        Output("ripple_current", "A", "peak-to-peak inductor ripple current"),
        Output("peak_current", "A", "peak inductor/switch current Iout + dIL/2 (inductor saturation rating)"),
        Output("valley_current", "A", "minimum inductor current Iout - dIL/2"),
        Output("ccm_boundary_current", "A", "load current below which the converter enters DCM = dIL/2"),
        Output("diode_current", "A", "average freewheeling-diode (low-side) current Iout (1 - D)"),
        Output("switch_rms_current", "A", "high-side switch RMS current sqrt(D (Iout^2 + dIL^2/12))"),
        Output("input_cap_rms_current", "A", "input capacitor RMS ripple current Iout sqrt(D (1 - D))"),
        Output("input_current", "A", "average input current D x Iout"),
    ],
    formula=[("D = Vout / (Vin * eta)", BUCK_DUTY),
             ("dIL = (Vin - Vout) * D / (f_sw * L)   (inductance given)", BUCK_DUTY),
             ("L = Vout * (Vin - Vout) / (dIL * f_sw * Vin), dIL = ripple_ratio * Iout   (ripple_ratio given)",
              BUCK_L),
             ("I_peak = Iout + dIL/2", BUCK_DUTY), ("I_F = Iout * (1 - D)", BUCK_DIODE),
             ("I_sw,rms = sqrt(D * (Iout^2 + dIL^2/12)); I_Cin,rms = Iout * sqrt(D * (1 - D))", EM_RMS),
             ("CCM boundary: Iout = dIL / 2", EM_DCM)],
    assumptions=["continuous conduction mode (refused otherwise)", "steady state; ideal inductor and capacitors",
                 "the two TI equations are used as printed: ripple from L uses D including eta, L from the ripple "
                 "target uses the ideal ratio (identical for eta = 1)",
                 "input-capacitor RMS neglects the inductor ripple"],
    citations=[BUCK_DUTY, BUCK_L, BUCK_DIODE, EM_CCM, EM_DCM, EM_RMS],
    confidence="high",
    tags=["buck", "buck converter", "buck duty cycle", "step down", "step-down converter", "dc-dc", "smps",
          "inductor", "ripple current", "duty cycle", "switching regulator", "peak current", "saturation current"],
    constraints=[Constraint("vout < vin", lambda v: v["vout"] < v["vin"], fix="a buck converter steps down: "
                            "vout must be below vin (use boost_converter or buck_boost_duty otherwise)"),
                 Constraint.exactly(1, ["inductance", "ripple_ratio"])],
    golden=[
        Golden({"vin": "12 V", "vout": "5 V", "i_out": "2 A", "f_sw": "500 kHz", "inductance": "10 uH"},
               {"duty": 5 / 12, "ripple_current": 0.5833333333, "peak_current": 2.291666667,
                "valley_current": 1.708333333, "ccm_boundary_current": 0.2916666667, "diode_current": 1.166666667,
                "switch_rms_current": 1.295562375, "input_cap_rms_current": 0.9860132972,
                "input_current": 0.8333333333},
               source="hand: D = 5/12 = 0.41667; dIL = 7*0.41667/(5e5*10e-6) = 0.58333 A; Ipk = 2 + 0.29167 = "
                      "2.29167 A; IF = 2*(1 - 0.41667) = 1.16667 A; Isw = sqrt(0.41667*(4 + 0.58333^2/12)) = "
                      "1.29556 A; ICin = 2*sqrt(0.41667*0.58333) = 0.98601 A", kind="hand"),
        Golden({"vin": "24 V", "vout": "12 V", "i_out": "5 A", "f_sw": "250 kHz", "ripple_ratio": 0.2},
               {"duty": 0.5, "inductance": 24e-6, "ripple_current": 1.0, "peak_current": 5.5, "valley_current": 4.5,
                "diode_current": 2.5, "switch_rms_current": 3.541421560, "input_cap_rms_current": 2.5},
               source="hand: D = 0.5; dIL = 0.2*5 = 1 A; L = 12*12/(1*250e3*24) = 24 uH; Isw = sqrt(0.5*(25 + "
                      "1/12)) = 3.54142 A; ICin = 5*sqrt(0.25) = 2.5 A", kind="hand"),
        Golden({"vin": "12 V", "vout": "3.3 V", "i_out": "1 A", "f_sw": "1 MHz", "inductance": "4.7 uH",
                "efficiency": "90 %"},
               {"duty": 0.3055555556, "ripple_current": 0.5656028369},
               source="hand: D = 3.3/(12*0.9) = 0.305556; dIL = (12 - 3.3)*0.305556/(1e6*4.7e-6) = 0.565603 A",
               kind="hand"),
        Golden({"vin": "12 V", "vout": "5 V", "i_out": "0.2 A", "f_sw": "500 kHz", "inductance": "10 uH"},
               raises="RangeError", source="hand: boundary dIL/2 = 0.2917 A > 0.2 A load -> DCM, refused",
               kind="hand"),
        Golden({"vin": "5 V", "vout": "12 V", "i_out": "1 A", "f_sw": "500 kHz", "inductance": "10 uH"},
               raises="InputError", source="vout > vin is not a buck -> constraint refuses", kind="hand"),
    ],
)
def buck_converter(vin, vout, i_out, f_sw, efficiency, inductance, ripple_ratio):
    d = vout / (vin * efficiency)
    if d >= 1.0:
        raise RangeError(f"required duty cycle {d:.4f} >= 1: Vout = {vout:g} V cannot be reached from Vin = {vin:g} V "
                         f"at efficiency {efficiency:g}", fix="raise vin or the efficiency estimate")
    if inductance is not None:
        di = (vin - vout) * d / (f_sw * inductance)
    else:
        di = ripple_ratio * i_out
        inductance = vout * (vin - vout) / (di * f_sw * vin)
    if i_out <= di / 2.0:
        raise RangeError(f"the inductor current falls to zero: load {i_out:g} A is at or below the CCM boundary "
                         f"{di / 2:.4g} A (ripple {di:.4g} A), so the converter runs in DCM and these CCM equations "
                         "do not apply", fix="increase the inductance or the load current")
    return {"duty": d, "inductance": inductance, "ripple_current": di, "peak_current": i_out + di / 2,
            "valley_current": i_out - di / 2, "ccm_boundary_current": di / 2, "diode_current": i_out * (1 - d),
            "switch_rms_current": math.sqrt(d * (i_out ** 2 + di ** 2 / 12.0)),
            "input_cap_rms_current": i_out * math.sqrt(d * (1 - d)), "input_current": d * i_out}


@calculator(
    id="buck_output_capacitor",
    title="Buck converter minimum output capacitance and maximum ESR for a ripple voltage",
    description="Minimum output capacitance for a peak-to-peak output ripple from the inductor ripple current, "
                "and the ESR that would by itself produce that ripple.",
    inputs=[
        Input("ripple_current", "A", "peak-to-peak inductor ripple current (from buck_converter)", gt=0),
        _FSW,
        Input("v_ripple", "V", "allowed peak-to-peak output ripple voltage (e.g. '10 mV')", gt=0),
    ],
    outputs=[Output("c_min", "F", "minimum output capacitance dIL / (8 f_sw dV)"),
             Output("esr_max", "ohm", "ESR that alone uses the whole ripple budget dV / dIL")],
    formula=[("C_out,min = dIL / (8 * f_sw * dVout)", BUCK_COUT), ("dVout(ESR) = ESR * dIL", BUCK_COUT)],
    assumptions=["capacitive and ESR ripple are budgeted separately (they add); ESL neglected",
                 "load transients are not covered (see SLVA477C Sec. 7 for the overshoot criterion)"],
    citations=[BUCK_COUT],
    confidence="high",
    tags=["buck", "output capacitor", "ripple voltage", "esr", "capacitance", "smps"],
    golden=[
        Golden({"ripple_current": "0.6 A", "f_sw": "500 kHz", "v_ripple": "10 mV"},
               {"c_min": 15e-6, "esr_max": 0.01 / 0.6},
               source="hand: C = 0.6/(8*5e5*0.01) = 15 uF; ESR = 0.01/0.6 = 16.667 mohm", kind="hand"),
        Golden({"ripple_current": "1 A", "f_sw": "250 kHz", "v_ripple": "50 mV"},
               {"c_min": 10e-6, "esr_max": 0.05},
               source="hand: C = 1/(8*250e3*0.05) = 10 uF; ESR = 0.05/1 = 50 mohm", kind="hand"),
    ],
)
def buck_output_capacitor(ripple_current, f_sw, v_ripple):
    return {"c_min": ripple_current / (8.0 * f_sw * v_ripple), "esr_max": v_ripple / ripple_current}


# =============================================================================================================
@calculator(
    id="boost_converter",
    title="Boost (step-up) converter design: duty cycle, inductor, ripple, peak/input current (CCM)",
    description="Boost converter power stage in continuous conduction: duty cycle, inductor for a ripple ratio "
                "(or ripple for a given inductor), average inductor (input) current, peak switch current, valley "
                "current, diode current and switch RMS current. Give exactly one of inductance and ripple_ratio.",
    inputs=[
        Input("vin", "V", "input voltage (use the MINIMUM input voltage for worst-case currents)", gt=0),
        Input("vout", "V", "output voltage", gt=0),
        Input("i_out", "A", "output (load) current", gt=0),
        _FSW,
        _EFF,
        Input("inductance", "H", "inductor value; give this OR ripple_ratio", optional=True, gt=0),
        Input("ripple_ratio", "1", "peak-to-peak ripple as a fraction of Iout x Vout/Vin (the inductor current); "
                                   "give this OR inductance", optional=True, gt=0, lt=2, soft_min=0.2,
              soft_max=0.4, soft_note="SLVA372D Sec. 3 estimates dIL = (0.2 to 0.4) x IOUT x VOUT/VIN",
              range_note="CCM requires ripple < 2 x the average inductor current"),
    ],
    outputs=[
        Output("duty", "1", "duty cycle D = 1 - Vin eta / Vout"),
        Output("inductance", "H", "inductor value (given or calculated)"),
        Output("ripple_current", "A", "peak-to-peak inductor ripple current"),
        Output("inductor_current", "A", "average inductor current = average input current Iout / (1 - D)"),
        Output("peak_current", "A", "peak inductor/switch current dIL/2 + Iout/(1 - D)"),
        Output("valley_current", "A", "minimum inductor current Iout/(1 - D) - dIL/2"),
        Output("diode_current", "A", "average diode current = Iout"),
        Output("switch_rms_current", "A", "switch RMS current sqrt(D (IL^2 + dIL^2/12))"),
    ],
    formula=[("D = 1 - Vin * eta / Vout", BOOST_DUTY), ("dIL = Vin * D / (f_sw * L)   (inductance given)", BOOST_DUTY),
             ("L = Vin * (Vout - Vin) / (dIL * f_sw * Vout), dIL = ripple_ratio * Iout * Vout / Vin", BOOST_L),
             ("I_sw,max = dIL/2 + Iout / (1 - D)", BOOST_DUTY), ("I_F = Iout", BOOST_DIODE),
             ("I_sw,rms = sqrt(D * (IL^2 + dIL^2/12))", EM_RMS)],
    assumptions=["continuous conduction mode (refused otherwise)", "steady state; ideal components",
                 "TI equations as printed (ripple from L uses D including eta)"],
    citations=[BOOST_DUTY, BOOST_L, BOOST_DIODE, EM_CCM, EM_DCM, EM_RMS],
    confidence="high",
    tags=["boost", "boost converter", "step up", "dc-dc", "smps", "inductor", "ripple current", "duty cycle",
          "boost duty cycle", "peak switch current", "switching regulator"],
    constraints=[Constraint("vout > vin", lambda v: v["vout"] > v["vin"], fix="a boost converter steps up: vout "
                            "must exceed vin"),
                 Constraint.exactly(1, ["inductance", "ripple_ratio"])],
    golden=[
        Golden({"vin": "5 V", "vout": "12 V", "i_out": "1 A", "f_sw": "500 kHz", "inductance": "10 uH"},
               {"duty": 7 / 12, "ripple_current": 0.5833333333, "inductor_current": 2.4, "peak_current": 2.691666667,
                "valley_current": 2.108333333, "diode_current": 1.0, "switch_rms_current": 1.837536743},
               source="hand: D = 1 - 5/12 = 0.58333; dIL = 5*0.58333/(5e5*1e-5) = 0.58333 A; IL = 1/(5/12) = 2.4 A; "
                      "Ipk = 2.4 + 0.29167 = 2.69167 A; Isw = sqrt(0.58333*(5.76 + 0.58333^2/12)) = 1.83754 A",
               kind="hand"),
        Golden({"vin": "12 V", "vout": "24 V", "i_out": "2 A", "f_sw": "200 kHz", "ripple_ratio": 0.25},
               {"duty": 0.5, "inductance": 30e-6, "ripple_current": 1.0, "inductor_current": 4.0, "peak_current": 4.5,
                "valley_current": 3.5, "switch_rms_current": 2.835783255},
               source="hand: D = 0.5; dIL = 0.25*2*24/12 = 1 A; L = 12*12/(1*2e5*24) = 30 uH; IL = 4 A; Ipk = 4.5 A; "
                      "Isw = sqrt(0.5*(16 + 1/12)) = 2.83578 A", kind="hand"),
        Golden({"vin": "3.3 V", "vout": "5 V", "i_out": "0.5 A", "f_sw": "1 MHz", "inductance": "4.7 uH",
                "efficiency": "85 %"},
               {"duty": 0.439}, source="hand: D = 1 - 3.3*0.85/5 = 1 - 0.561 = 0.439", kind="hand"),
    ],
)
def boost_converter(vin, vout, i_out, f_sw, efficiency, inductance, ripple_ratio):
    d = 1.0 - vin * efficiency / vout
    if d <= 0:
        raise RangeError(f"duty cycle {d:.4f} <= 0: with efficiency {efficiency:g} no boosting is needed",
                         fix="check vin, vout and the efficiency estimate")
    if inductance is not None:
        di = vin * d / (f_sw * inductance)
    else:
        di = ripple_ratio * i_out * vout / vin
        inductance = vin * (vout - vin) / (di * f_sw * vout)
    il = i_out / (1.0 - d)
    if il <= di / 2.0:
        raise RangeError(f"the inductor current falls to zero (average {il:.4g} A, ripple {di:.4g} A): DCM, these "
                         "CCM equations do not apply", fix="increase the inductance or the load current")
    return {"duty": d, "inductance": inductance, "ripple_current": di, "inductor_current": il,
            "peak_current": il + di / 2, "valley_current": il - di / 2, "diode_current": i_out,
            "switch_rms_current": math.sqrt(d * (il ** 2 + di ** 2 / 12.0))}


@calculator(
    id="boost_output_capacitor",
    title="Boost converter minimum output capacitance and maximum ESR for a ripple voltage",
    description="Minimum output capacitance of a boost converter for a peak-to-peak ripple (the capacitor "
                "alone supplies the load while the switch is on), and the ESR that alone gives that ripple.",
    inputs=[
        Input("i_out", "A", "output (load) current", gt=0),
        Input("duty", "1", "duty cycle (from boost_converter)", gt=0, lt=1),
        _FSW,
        Input("v_ripple", "V", "allowed peak-to-peak output ripple voltage", gt=0),
        Input("ripple_current", "A", "peak-to-peak inductor ripple current (from boost_converter)", min=0),
    ],
    outputs=[Output("c_min", "F", "minimum output capacitance Iout D / (f_sw dV)"),
             Output("esr_max", "ohm", "ESR that alone uses the ripple budget dV / (Iout/(1 - D) + dIL/2)")],
    formula=[("C_out,min = Iout * D / (f_sw * dVout)", BOOST_COUT),
             ("dVout(ESR) = ESR * (Iout / (1 - D) + dIL / 2)", BOOST_COUT)],
    assumptions=["capacitive and ESR ripple budgeted separately (they add); ESL neglected"],
    citations=[BOOST_COUT],
    confidence="high",
    tags=["boost", "output capacitor", "ripple voltage", "esr", "capacitance"],
    golden=[
        Golden({"i_out": "1 A", "duty": 0.5, "f_sw": "500 kHz", "v_ripple": "50 mV", "ripple_current": "0.4 A"},
               {"c_min": 20e-6, "esr_max": 0.02272727273},
               source="hand: C = 1*0.5/(5e5*0.05) = 20 uF; ESR = 0.05/(1/0.5 + 0.2) = 0.05/2.2 = 22.73 mohm",
               kind="hand"),
        Golden({"i_out": "2 A", "duty": 0.6, "f_sw": "200 kHz", "v_ripple": "100 mV", "ripple_current": "1 A"},
               {"c_min": 60e-6, "esr_max": 0.01818181818},
               source="hand: C = 2*0.6/(2e5*0.1) = 60 uF; ESR = 0.1/(2/0.4 + 0.5) = 0.1/5.5 = 18.18 mohm",
               kind="hand"),
    ],
)
def boost_output_capacitor(i_out, duty, f_sw, v_ripple, ripple_current):
    return {"c_min": i_out * duty / (f_sw * v_ripple),
            "esr_max": v_ripple / (i_out / (1.0 - duty) + ripple_current / 2.0)}


# =============================================================================================================
@calculator(
    id="buck_boost_duty",
    title="Inverting, SEPIC or Cuk step-up/down converter: duty cycle and switch voltage (ideal CCM)",
    description="Ideal duty cycle and conversion ratio of converters that can step up or down: inverting "
                "buck-boost (M = -D/(1-D)), SEPIC (M = D/(1-D)) and Cuk (M = -D/(1-D)); also the off-state "
                "switch voltage Vin + |Vout|.",
    inputs=[
        Input("topology", "text", "converter topology", choices={
            "inverting_buck_boost": "single-inductor inverting buck-boost, output negative",
            "sepic": "SEPIC, output positive", "cuk": "Cuk, output negative"}),
        Input("vin", "V", "input voltage", gt=0),
        Input("vout", "V", "MAGNITUDE of the output voltage (positive number, also for inverting outputs)", gt=0,
              fix="give the magnitude, e.g. '12 V' for a -12 V output"),
    ],
    outputs=[
        Output("duty", "1", "duty cycle D = |Vout| / (Vin + |Vout|)"),
        Output("conversion_ratio", "1", "signed conversion ratio M = Vout / Vin"),
        Output("switch_voltage", "V", "off-state switch (and diode) voltage Vin + |Vout|"),
    ],
    formula=[("M(D) = -D / (1 - D) (buck-boost, Cuk); M(D) = D / (1 - D) (SEPIC)", EM_CCM),
             "D = |Vout| / (Vin + |Vout|)", "V_switch = Vin + |Vout|"],
    assumptions=["ideal lossless converter in continuous conduction", "small ripple"],
    citations=[EM_CCM, EM_TOPOLOGIES],
    confidence="high",
    tags=["buck boost", "sepic", "cuk", "inverting", "negative voltage", "duty cycle", "step up down"],
    golden=[
        Golden({"topology": "inverting_buck_boost", "vin": "12 V", "vout": "12 V"},
               {"duty": 0.5, "conversion_ratio": -1.0, "switch_voltage": 24.0},
               source="hand: D = 12/(12 + 12) = 0.5; M = -0.5/0.5 = -1; Vsw = 24 V", kind="hand"),
        Golden({"topology": "inverting_buck_boost", "vin": "5 V", "vout": "15 V"},
               {"duty": 0.75, "conversion_ratio": -3.0},
               source="hand: D = 15/20 = 0.75; M = -0.75/0.25 = -3", kind="hand"),
        Golden({"topology": "SEPIC", "vin": "9 V", "vout": "12 V"},
               {"duty": 12 / 21, "conversion_ratio": 12 / 9, "switch_voltage": 21.0},
               source="hand: D = 12/21 = 0.571429; M = 0.571429/0.428571 = 1.33333; Vsw = 21 V", kind="hand"),
    ],
)
def buck_boost_duty(topology, vin, vout):
    d = vout / (vin + vout)
    m = d / (1.0 - d)
    if topology != "sepic":
        m = -m
    return {"duty": d, "conversion_ratio": m, "switch_voltage": vin + vout}


# =============================================================================================================
@calculator(
    id="feedback_divider",
    title="Regulator feedback divider: Vout = Vref (1 + R_top / R_bottom), solve for any one",
    description="Output voltage of an adjustable regulator set by a resistor divider from VOUT to the feedback "
                "(FB) pin, or the top or bottom resistor for a target voltage. Give exactly two of vout, r_top and "
                "r_bottom. Optional FB pin current checks the divider current >= 100 x I_FB.",
    inputs=[
        Input("vref", "V", "feedback reference voltage V_FB (datasheet, e.g. '0.8 V')", gt=0),
        Input("vout", "V", "output voltage", optional=True, gt=0),
        Input("r_top", "ohm", "resistor from VOUT to FB (R1)", optional=True, gt=0),
        Input("r_bottom", "ohm", "resistor from FB to GND (R2)", optional=True, gt=0),
        Input("i_fb", "A", "feedback pin bias current (datasheet), optional check", optional=True, min=0),
    ],
    outputs=[
        Output("vout", "V", "output voltage"),
        Output("r_top", "ohm", "top resistor R1"),
        Output("r_bottom", "ohm", "bottom resistor R2"),
        Output("divider_current", "A", "current through the divider Vout / (R1 + R2)"),
        Output("divider_power", "W", "power dissipated in the divider Vout^2 / (R1 + R2)"),
    ],
    formula=[("R1 = R2 * (Vout / V_FB - 1)", BUCK_FB), "Vout = V_FB * (1 + R1 / R2)",
             ("I_divider >= 100 * I_FB", BUCK_FB)],
    assumptions=["FB pin current negligible against the divider current", "nominal resistor values (tolerance "
                 "and reference accuracy set the output accuracy)", "standard FB-to-ground reference topology "
                 "(NOT the LM317-style adjust pin, where the reference sits across the top resistor)"],
    citations=[BUCK_FB],
    confidence="high",
    tags=["feedback divider", "adjustable regulator", "output voltage", "resistor divider", "fb pin", "vref"],
    constraints=[Constraint.exactly(2, ["vout", "r_top", "r_bottom"]),
                 Constraint("vout > vref", lambda v: v["vout"] is None or v["vout"] > v["vref"],
                            fix="the output voltage must exceed the feedback reference voltage")],
    golden=[
        Golden({"vref": "0.8 V", "vout": "3.3 V", "r_bottom": "10 kohm"},
               {"r_top": 31250.0, "divider_current": 8e-5, "divider_power": 2.64e-4},
               source="hand: R1 = 10k*(3.3/0.8 - 1) = 31.25 kohm; I = 3.3/41.25k = 80 uA; P = 3.3^2/41.25k = "
                      "264 uW", kind="hand"),
        Golden({"vref": "0.6 V", "r_top": "100 kohm", "r_bottom": "20 kohm"},
               {"vout": 3.6, "divider_current": 3e-5},
               source="hand: Vout = 0.6*(1 + 100/20) = 3.6 V; I = 3.6/120k = 30 uA", kind="hand"),
        Golden({"vref": "1.2 V", "vout": "5 V", "r_top": "100 kohm"},
               {"r_bottom": 31578.94737, "divider_current": 3.8e-5},
               source="hand: R2 = 100k/(5/1.2 - 1) = 100k/3.16667 = 31.579 kohm; I = 5/131.579k = 38 uA",
               kind="hand"),
    ],
)
def feedback_divider(vref, vout, r_top, r_bottom, i_fb):
    if vout is None:
        vout = vref * (1.0 + r_top / r_bottom)
    elif r_top is None:
        r_top = r_bottom * (vout / vref - 1.0)
    else:
        r_bottom = r_top / (vout / vref - 1.0)
    i = vout / (r_top + r_bottom)
    w = []
    if i_fb is not None and i < 100.0 * i_fb:
        w.append(f"divider current {i:.3g} A is below 100 x I_FB = {100 * i_fb:.3g} A (SLVA477C Sec. 5): the FB "
                 "pin current will shift the output voltage; use smaller resistors")
    return {"vout": vout, "r_top": r_top, "r_bottom": r_bottom, "divider_current": i, "divider_power": vout * i,
            "_warnings": w}


@calculator(
    id="converter_power_balance",
    title="DC-DC converter input power, input current and loss from efficiency",
    description="Input power, input current and dissipated power of any converter or regulator from its "
                "output voltage, output current and efficiency (P_in = P_out / eta).",
    inputs=[
        Input("vin", "V", "input voltage", gt=0),
        Input("vout", "V", "output voltage", gt=0),
        Input("i_out", "A", "output current", gt=0),
        Input("efficiency", "1", "converter efficiency at this operating point (e.g. '90 %')", gt=0, max=1,
              range_note="a fraction between 0 and 1 (pass '90 %' or 0.9)"),
    ],
    outputs=[Output("p_out", "W", "output power Vout Iout"), Output("p_in", "W", "input power P_out / eta"),
             Output("p_loss", "W", "power dissipated in the converter P_in - P_out"),
             Output("i_in", "A", "average input current P_in / Vin")],
    formula=[("eta = P_out / P_in", EM_EFF), "P_loss = P_in - P_out", "I_in = P_in / Vin"],
    assumptions=["steady state; efficiency known at this operating point"],
    citations=[EM_EFF],
    confidence="high",
    tags=["efficiency", "input current", "power loss", "dc-dc", "converter", "regulator", "battery current"],
    golden=[
        Golden({"vin": "12 V", "vout": "5 V", "i_out": "2 A", "efficiency": "90 %"},
               {"p_out": 10.0, "p_in": 11.11111111, "p_loss": 1.111111111, "i_in": 0.9259259259},
               source="hand: Pout = 10 W; Pin = 10/0.9 = 11.1111 W; loss = 1.1111 W; Iin = 11.1111/12 = 0.92593 A",
               kind="hand"),
        Golden({"vin": "3.7 V", "vout": "5 V", "i_out": "1 A", "efficiency": 0.85},
               {"p_in": 5.882352941, "p_loss": 0.8823529412, "i_in": 1.589825119},
               source="hand: Pin = 5/0.85 = 5.88235 W; loss = 0.88235 W; Iin = 5.88235/3.7 = 1.58983 A",
               kind="hand"),
    ],
)
def converter_power_balance(vin, vout, i_out, efficiency):
    po = vout * i_out
    pi_ = po / efficiency
    return {"p_out": po, "p_in": pi_, "p_loss": pi_ - po, "i_in": pi_ / vin}
