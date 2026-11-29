"""Semiconductor basics: LED series resistor (with E-series value), Shockley diode equation, Zener shunt
regulator, BJT saturated switch, MOSFET switching/conduction/gate losses, capacitor-input rectifier ripple."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, constants

from . import _refs as R
from ._helpers import ESERIES_CHOICES, neighbours, record_series_value, series_mantissas


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="led_series_resistor",
    title="LED current-limiting resistor (single LED or series string), with E-series value",
    description="Series resistor for one LED or a string of n identical LEDs from a DC supply: exact value, the "
                "next HIGHER standard E-series value (so the current stays at or below the target), the actual "
                "current and the resistor and LED powers.",
    inputs=[Input("v_supply", "V", "supply voltage", gt=0),
            Input("v_forward", "V", "forward voltage of ONE LED at the design current (datasheet)", gt=0,
                  soft_min=1.5, soft_max=4.0, soft_note="typical LED forward voltages are 1.6 V (IR/red) to 3.6 V "
                                                         "(blue/white)"),
            Input("i_led", "A", "wanted LED current", gt=0, soft_max="1 A",
                  soft_note="above 1 A use a constant-current driver, not a resistor"),
            Input("n_series", "1", "number of LEDs in series in the string", integer=True, min=1, max=100,
                  default=1, default_note="single LED"),
            Input("series", description="E series for the standard resistor", choices=ESERIES_CHOICES,
                  default="E24", default_note="E24 = the common 5 % resistor series of IEC 60063")],
    outputs=[Output("r_exact", "ohm", "exact resistor (V_supply - n V_f)/I"),
             Output("r_standard", "ohm", "next higher standard value"),
             Output("i_actual", "A", "LED current with the standard resistor"),
             Output("p_resistor", "W", "resistor dissipation with the standard value (choose a rating >= 2x)"),
             Output("p_leds", "W", "total LED power n V_f I"),
             Output("efficiency", "%", "share of the supply power that goes into the LEDs, n V_f / V_supply")],
    formula=["R = (V_supply - n V_f) / I_LED", "I_actual = (V_supply - n V_f) / R_standard",
             "P_R = I_actual^2 R_standard"],
    assumptions=["constant LED forward voltage (it varies with current, temperature and part)",
                 "ideal supply; resistor tolerance not included"],
    citations=[R.HH_LED, R.OHM, R.ESERIES],
    confidence="high",
    tags=["led resistor", "led", "current limiting resistor", "indicator", "led string", "series resistor"],
    golden=[
        Golden({"v_supply": "5 V", "v_forward": "2 V", "i_led": "20 mA"},
               {"r_exact": 150.0, "r_standard": 150.0, "i_actual": 0.02, "p_resistor": 0.06, "p_leds": 0.04,
                "efficiency": 40.0}, rel_tol=1e-9,
               source="hand: R = (5 - 2)/0.02 = 150 ohm (an E24 value); P_R = 3*0.02 = 60 mW; P_LED = 40 mW; "
                      "eff = 2/5 = 40 %", kind="hand"),
        Golden({"v_supply": "12 V", "v_forward": "3.2 V", "i_led": "10 mA"},
               {"r_exact": 880.0, "r_standard": 910.0, "i_actual": 0.00967032967032967,
                "p_resistor": 0.08509890109890111},
               source="hand: R = 8.8/0.01 = 880 ohm; next higher E24 = 910 ohm; I = 8.8/910 = 9.670 mA; P = "
                      "8.8^2/910 = 85.10 mW", kind="hand"),
        Golden({"v_supply": "12 V", "v_forward": "2.1 V", "i_led": "20 mA", "n_series": 3},
               {"r_exact": 285.0, "r_standard": 300.0, "i_actual": 0.019},
               source="hand: R = (12 - 6.3)/0.02 = 285 ohm; next higher E24 = 300 ohm; I = 5.7/300 = 19 mA",
               kind="hand"),
        Golden({"v_supply": "5 V", "v_forward": "3.2 V", "i_led": "20 mA", "n_series": 2}, raises="RangeError",
               source="2 x 3.2 V exceeds 5 V -> refused", kind="hand"),
    ],
)
def led_series_resistor(v_supply, v_forward, i_led, n_series, series):
    vr = v_supply - n_series * v_forward
    if vr <= 0:
        raise RangeError(f"the supply {v_supply:g} V does not exceed the string forward voltage "
                         f"{n_series * v_forward:g} V", fix="use fewer LEDs in series or a higher supply voltage")
    r = vr / i_led
    _, up, _, _ = neighbours(r, series_mantissas(series))
    mant = up / 10.0 ** math.floor(math.log10(up))
    record_series_value(series, float(f"{mant:.12g}"))
    i = vr / up
    warn = []
    if vr < 0.5:
        warn.append(f"only {vr:.3g} V across the resistor: the current will vary strongly with V_f and supply "
                    "tolerance; leave at least ~1 V or use a current regulator")
    return {"r_exact": r, "r_standard": up, "i_actual": i, "p_resistor": i * i * up,
            "p_leds": n_series * v_forward * i, "efficiency": 100.0 * n_series * v_forward / v_supply,
            "_warnings": warn}


@calculator(
    id="diode_shockley",
    title="Diode current-voltage (Shockley equation): current from voltage or voltage from current",
    description="Ideal-diode (Shockley) equation i = I_S (exp(v/(n V_T)) - 1) with V_T = kT/q: give the forward "
                "voltage to get the current, or the current to get the voltage; also V_T and the small-signal "
                "resistance r_d.",
    inputs=[Input("i_s", "A", "saturation current I_S", gt=0, max="1 mA"),
            Input("n", "1", "ideality (emission) factor", default=1.0, min=1, max=2.5,
                  default_note="n = 1, the ideal diode equation as used in Sedra & Smith 7e Sec. 4.2"),
            Input("temperature", "K", "junction temperature", default="300 K", min="200 K", max="450 K",
                  default_note="room temperature 300 K (27 degC)"),
            Input("v", "V", "diode voltage (anode to cathode)", optional=True),
            Input("i", "A", "diode current (anode to cathode)", optional=True)],
    outputs=[Output("i", "A", "diode current"), Output("v", "V", "diode voltage"),
             Output("vt", "V", "thermal voltage kT/q"),
             Output("r_d", "ohm", "small-signal resistance n V_T / (i + I_S)")],
    formula=["V_T = k T / q", "i = I_S (exp(v/(n V_T)) - 1)", "v = n V_T ln(i/I_S + 1)", "r_d = n V_T / (i + I_S)"],
    assumptions=["ideal junction: no series resistance, no high-injection or breakdown effects",
                 "I_S given at the same temperature (I_S roughly doubles every ~5 K)"],
    citations=[R.SS_DIODE],
    confidence="high",
    tags=["diode", "shockley", "forward voltage", "diode equation", "thermal voltage", "pn junction",
          "saturation current"],
    constraints=[Constraint.exactly(1, ["v", "i"])],
    golden=[
        Golden({"i_s": "1e-14 A", "v": "0.6 V"},
               {"vt": 0.025851999786435535, "i": 1.2010369553128491e-4, "r_d": 215.24732998368953},
               rel_tol=1e-9,
               source="hand: V_T = 1.380649e-23*300/1.602176634e-19 = 25.852 mV; i = 1e-14*(exp(0.6/0.025852) - 1) "
                      "= 1e-14*1.20104e10 = 0.12010 mA; r_d = 0.025852/0.12010e-3 = 215.25 ohm", kind="hand"),
        Golden({"i_s": "1e-14 A", "i": "1 mA"}, {"v": 0.6547907226559073, "r_d": 25.851999786177014},
               rel_tol=1e-9,
               source="hand: v = 0.025852*ln(1e11 + 1) = 0.025852*25.3284 = 0.65479 V; r_d = 25.852 mV/1 mA = "
                      "25.852 ohm", kind="hand"),
        Golden({"i_s": "1e-14 A", "v": "5 V"}, raises="RangeError",
               source="5 V across an ideal junction is outside the model -> refused", kind="hand"),
    ],
)
def diode_shockley(i_s, n, temperature, v, i):
    vt = constants.K_B * temperature / constants.E_CHARGE
    if v is not None:
        x = v / (n * vt)
        if x > 60:
            raise RangeError(f"v = {v:g} V is {x:.0f} thermal voltages: the ideal equation predicts an absurd "
                             "current (series resistance dominates real diodes)",
                             fix="give the current instead and get the voltage, or reduce v")
        i = i_s * math.expm1(x)
    else:
        if i <= -i_s:
            raise RangeError(f"reverse current {i:g} A exceeds I_S: the ideal diode cannot carry it",
                             fix="for reverse breakdown use a Zener model")
        v = n * vt * math.log1p(i / i_s)
    return {"i": i, "v": v, "vt": vt, "r_d": n * vt / (i + i_s)}


@calculator(
    id="zener_shunt_regulator",
    title="Zener shunt regulator: series resistor, Zener and resistor power",
    description="Largest series resistor that keeps a Zener diode in regulation at the lowest input voltage and "
                "highest load current, and the worst-case Zener current and powers at the highest input and "
                "lowest load.",
    inputs=[Input("vin_min", "V", "minimum input voltage", gt=0), Input("vin_max", "V", "maximum input voltage", gt=0),
            Input("v_z", "V", "Zener voltage", gt=0),
            Input("i_load_max", "A", "maximum load current", min=0),
            Input("i_load_min", "A", "minimum load current", default="0 A", min=0,
                  default_note="worst case: load disconnected"),
            Input("i_z_min", "A", "minimum Zener current for regulation (datasheet I_ZK or knee current)", gt=0)],
    outputs=[Output("r_series", "ohm", "maximum series resistor (Vin_min - Vz)/(I_load_max + I_z_min)"),
             Output("i_z_max", "A", "maximum Zener current (Vin_max, I_load_min)"),
             Output("p_zener_max", "W", "maximum Zener dissipation V_z * i_z_max"),
             Output("p_resistor_max", "W", "maximum resistor dissipation (Vin_max - Vz)^2 / R")],
    formula=["R = (V_in,min - V_Z) / (I_L,max + I_Z,min)", "I_Z,max = (V_in,max - V_Z)/R - I_L,min",
             "P_Z = V_Z I_Z,max", "P_R = (V_in,max - V_Z)^2 / R"],
    assumptions=["Zener voltage constant (zero dynamic resistance)", "use the computed R or the next LOWER "
                 "standard value"],
    citations=[R.SS_ZENER],
    confidence="high",
    tags=["zener", "shunt regulator", "zener resistor", "voltage reference", "clamp", "zener power"],
    constraints=[Constraint("vin_max >= vin_min > v_z", lambda v: v["vin_max"] >= v["vin_min"] > v["v_z"],
                            fix="the minimum input must exceed the Zener voltage and vin_max >= vin_min"),
                 Constraint("i_load_max >= i_load_min", lambda v: v["i_load_max"] >= v["i_load_min"],
                            fix="i_load_max must be at least i_load_min")],
    golden=[
        Golden({"vin_min": "10 V", "vin_max": "15 V", "v_z": "5.1 V", "i_load_max": "20 mA", "i_z_min": "5 mA"},
               {"r_series": 196.0, "i_z_max": 0.050510204081632655, "p_zener_max": 0.2576020408163265,
                "p_resistor_max": 0.5000510204081633},
               source="hand: R = (10 - 5.1)/0.025 = 196 ohm; I_Z,max = 9.9/196 = 50.51 mA; P_Z = 5.1*0.05051 = "
                      "0.2576 W; P_R = 9.9^2/196 = 0.5001 W", kind="hand"),
        Golden({"vin_min": "12 V", "vin_max": "12 V", "v_z": "9.1 V", "i_load_max": "10 mA", "i_load_min": "10 mA",
                "i_z_min": "1 mA"},
               {"r_series": 263.6363636363636, "i_z_max": 1e-3, "p_zener_max": 9.1e-3, "p_resistor_max": 0.0319},
               rel_tol=1e-9,
               source="hand: R = 2.9/0.011 = 263.64 ohm; I_Z = 0.011 - 0.010 = 1 mA; P_Z = 9.1 mW; P_R = "
                      "2.9*0.011 = 31.9 mW", kind="hand"),
    ],
)
def zener_shunt_regulator(vin_min, vin_max, v_z, i_load_max, i_load_min, i_z_min):
    r = (vin_min - v_z) / (i_load_max + i_z_min)
    izm = (vin_max - v_z) / r - i_load_min
    return {"r_series": r, "i_z_max": izm, "p_zener_max": v_z * izm, "p_resistor_max": (vin_max - v_z) ** 2 / r}


@calculator(
    id="bjt_saturated_switch",
    title="BJT saturated switch (low-side): base resistor, base current, transistor power",
    description="NPN low-side switch driving a load (relay coil, LED string, lamp) into saturation: collector "
                "current, base current for a forced beta, the base resistor from the drive voltage, overdrive "
                "versus the minimum hFE, and the transistor dissipation when on.",
    inputs=[Input("v_supply", "V", "load supply voltage", gt=0),
            Input("r_load", "ohm", "load resistance (give r_load OR i_load)", optional=True, gt=0),
            Input("i_load", "A", "load current (give i_load OR r_load)", optional=True, gt=0),
            Input("v_ce_sat", "V", "collector-emitter saturation voltage (datasheet, at Ic/Ib = forced beta)",
                  min=0, max=2),
            Input("v_drive", "V", "base drive high level (e.g. MCU GPIO voltage)", gt=0),
            Input("v_be_sat", "V", "base-emitter voltage in saturation (datasheet)", gt=0, max=2),
            Input("beta_min", "1", "minimum DC current gain hFE at this Ic (datasheet)", gt=0),
            Input("forced_beta", "1", "chosen Ic/Ib ratio in saturation", default=10.0, gt=0,
                  default_note="Ic/Ib = 10, the condition at which small-signal BJT datasheets specify VCE(sat)")],
    outputs=[Output("i_c", "A", "collector (load) current"), Output("i_b", "A", "base current Ic/forced_beta"),
             Output("r_base", "ohm", "base resistor (v_drive - v_be_sat)/i_b"),
             Output("overdrive", "1", "beta_min / forced_beta (>= 2 recommended)"),
             Output("p_transistor", "W", "on-state dissipation V_CE(sat) I_C + V_BE I_B"),
             Output("p_base_resistor", "W", "base resistor dissipation")],
    formula=["I_C = (V_supply - V_CE(sat)) / R_load (or the given load current)", "I_B = I_C / beta_forced",
             "R_B = (V_drive - V_BE(sat)) / I_B", "P = V_CE(sat) I_C + V_BE(sat) I_B"],
    assumptions=["hard saturation: forced beta well below hFE(min)", "static on-state (switching losses not "
                 "included)", "inductive loads need a flyback diode"],
    citations=[R.HH_SWITCH, R.OHM],
    confidence="medium",
    accuracy="design estimate: V_CE(sat), V_BE(sat) and hFE vary widely between parts and with temperature",
    tags=["transistor switch", "bjt", "npn", "base resistor", "saturation", "relay driver", "low side switch",
          "gpio"],
    constraints=[Constraint.exactly(1, ["r_load", "i_load"]),
                 Constraint("v_drive > v_be_sat", lambda v: v["v_drive"] > v["v_be_sat"],
                            fix="the drive voltage must exceed the base-emitter voltage")],
    golden=[
        Golden({"v_supply": "12 V", "r_load": "120 ohm", "v_ce_sat": "0.2 V", "v_drive": "5 V", "v_be_sat": "0.8 V",
                "beta_min": 100},
               {"i_c": 0.09833333333333334, "i_b": 0.009833333333333335, "r_base": 427.1186440677966,
                "overdrive": 10.0, "p_transistor": 0.027533333333333337},
               source="hand: Ic = 11.8/120 = 98.33 mA; Ib = 9.833 mA; Rb = 4.2/9.833e-3 = 427.1 ohm; P = 0.2*0.09833 "
                      "+ 0.8*0.009833 = 27.53 mW; overdrive 100/10 = 10", kind="hand"),
        Golden({"v_supply": "24 V", "i_load": "500 mA", "v_ce_sat": "0.3 V", "v_drive": "3.3 V", "v_be_sat": "0.9 V",
                "beta_min": 50, "forced_beta": 20},
               {"i_b": 0.025, "r_base": 96.0, "overdrive": 2.5, "p_transistor": 0.1725},
               source="hand: Ib = 0.5/20 = 25 mA; Rb = 2.4/0.025 = 96 ohm; P = 0.3*0.5 + 0.9*0.025 = 0.1725 W",
               kind="hand"),
        Golden({"v_supply": "12 V", "r_load": "120 ohm", "v_ce_sat": "0.2 V", "v_drive": "5 V", "v_be_sat": "0.8 V",
                "beta_min": 8}, raises="RangeError", source="forced beta 10 above hFE(min) 8 -> not saturated",
               kind="hand"),
    ],
)
def bjt_saturated_switch(v_supply, r_load, i_load, v_ce_sat, v_drive, v_be_sat, beta_min, forced_beta):
    if r_load is not None:
        if v_supply <= v_ce_sat:
            raise RangeError("the supply does not exceed V_CE(sat)", fix="check v_supply and v_ce_sat")
        ic = (v_supply - v_ce_sat) / r_load
    else:
        ic = i_load
    if forced_beta >= beta_min:
        raise RangeError(f"forced beta {forced_beta:g} is not below hFE(min) {beta_min:g}: the transistor will "
                         "not saturate reliably", fix="use a smaller forced_beta (more base current), e.g. 10, or "
                                                      "a transistor with higher gain / a MOSFET")
    ib = ic / forced_beta
    rb = (v_drive - v_be_sat) / ib
    warn = []
    if beta_min / forced_beta < 2:
        warn.append("overdrive below 2: saturation is marginal at low temperature or with a low-gain part")
    return {"i_c": ic, "i_b": ib, "r_base": rb, "overdrive": beta_min / forced_beta,
            "p_transistor": v_ce_sat * ic + v_be_sat * ib, "p_base_resistor": ib * ib * rb, "_warnings": warn}


@calculator(
    id="mosfet_switch_losses",
    title="MOSFET switch power loss: conduction, switching and gate-drive losses",
    description="Power dissipated by a hard-switched MOSFET (PWM load switch, motor/LED driver, converter "
                "switch): conduction loss I^2 R_DS(on) D, linearised switching loss 1/2 V I (t_r + t_f) f, and "
                "the gate-charge drive power Q_g V_gs f.",
    inputs=[Input("i_on", "A", "drain current while on (assumed constant during the on-time)", min=0),
            Input("duty", "%", "on-time fraction", gt=0, max=100),
            Input("r_ds_on", "ohm", "on-resistance at the operating junction temperature", gt=0),
            Input("v_off", "V", "drain-source voltage while off (the switched voltage)", min=0),
            Input("t_rise", "s", "current/voltage transition time at turn-on", min=0),
            Input("t_fall", "s", "transition time at turn-off", min=0),
            Input("f_sw", "Hz", "switching frequency (0 for a static switch)", min=0),
            Input("q_g", "C", "total gate charge at v_gs (datasheet)", min=0),
            Input("v_gs", "V", "gate drive voltage swing", min=0)],
    outputs=[Output("p_conduction", "W", "conduction loss I^2 R_DS(on) D"),
             Output("p_switching", "W", "switching loss V I (t_r + t_f) f / 2"),
             Output("p_mosfet", "W", "total MOSFET loss (conduction + switching)"),
             Output("p_gate_drive", "W", "gate-drive power Q_g V_gs f (dissipated mostly in the driver and gate "
                                         "resistors)"),
             Output("i_gate_avg", "A", "average gate-drive current Q_g f"),
             Output("i_rms", "A", "RMS drain current I sqrt(D)")],
    formula=["I_rms = I sqrt(D)", "P_cond = I_rms^2 R_DS(on)", "P_sw = V I (t_r + t_f) f_sw / 2",
             "P_gate = Q_g V_gs f_sw", "I_gate = Q_g f_sw"],
    assumptions=["linear (triangular) voltage/current overlap during transitions; clamped inductive switching "
                 "loses about twice this", "output-capacitance (Coss) and body-diode reverse-recovery losses "
                 "not included", "rectangular drain current (no ripple)"],
    citations=[R.MOSFET_LOSSES],
    confidence="medium",
    accuracy="first-order estimate; switching loss within about a factor of 2 depending on the drive and the "
             "load (resistive vs clamped inductive)",
    tags=["mosfet", "switching loss", "conduction loss", "rds on", "gate charge", "power dissipation", "pwm",
          "transistor heating"],
    golden=[
        Golden({"i_on": "10 A", "duty": "50 %", "r_ds_on": "10 mohm", "v_off": "24 V", "t_rise": "20 ns",
                "t_fall": "20 ns", "f_sw": "100 kHz", "q_g": "30 nC", "v_gs": "10 V"},
               {"p_conduction": 0.5, "p_switching": 0.48, "p_mosfet": 0.98, "p_gate_drive": 0.03,
                "i_gate_avg": 3e-3, "i_rms": 7.0710678118654755}, rel_tol=1e-9,
               source="hand: 10^2*0.01*0.5 = 0.5 W; 0.5*24*10*40e-9*1e5 = 0.48 W; total 0.98 W; 30e-9*10*1e5 = "
                      "30 mW; Ig = 3 mA; Irms = 10*sqrt(0.5) = 7.071 A", kind="hand"),
        Golden({"i_on": "5 A", "duty": "100 %", "r_ds_on": "20 mohm", "v_off": "12 V", "t_rise": "0 s",
                "t_fall": "0 s", "f_sw": "0 Hz", "q_g": "0 C", "v_gs": "0 V"},
               {"p_conduction": 0.5, "p_switching": 0.0, "p_mosfet": 0.5}, abs_tol=1e-12,
               source="hand: static switch: 5^2*0.02 = 0.5 W, no switching", kind="hand"),
    ],
)
def mosfet_switch_losses(i_on, duty, r_ds_on, v_off, t_rise, t_fall, f_sw, q_g, v_gs):
    d = duty / 100.0
    pc = i_on * i_on * r_ds_on * d
    ps = 0.5 * v_off * i_on * (t_rise + t_fall) * f_sw
    warn = []
    if f_sw > 0 and (t_rise + t_fall) * f_sw > 0.2:
        warn.append("the transitions take more than 20 % of the period: the linear switching estimate is poor")
    return {"p_conduction": pc, "p_switching": ps, "p_mosfet": pc + ps, "p_gate_drive": q_g * v_gs * f_sw,
            "i_gate_avg": q_g * f_sw, "i_rms": i_on * math.sqrt(d), "_warnings": warn}


@calculator(
    id="rectifier_filter_capacitor",
    title="Rectifier with filter capacitor: ripple voltage or capacitor size, diode currents",
    description="Half-wave or full-wave (bridge / centre-tap) rectifier feeding a reservoir capacitor and a "
                "constant load current: peak-to-peak ripple for a given C, or the C for a given ripple; average "
                "DC output, conduction angle and the average/peak diode current during conduction.",
    inputs=[Input("rectifier", description="rectifier type",
                  choices={"half_wave": "one pulse per line cycle", "full_wave": "two pulses per line cycle "
                                                                                  "(bridge or centre tap)"}),
            Input("v_peak", "V", "peak voltage at the capacitor (transformer peak minus diode drops)", gt=0),
            Input("i_load", "A", "DC load current", gt=0),
            Input("f_line", "Hz", "AC line (mains) frequency", gt=0),
            Input("c", "F", "reservoir capacitance (give c OR v_ripple)", optional=True, gt=0),
            Input("v_ripple", "V", "allowed peak-to-peak ripple (give v_ripple OR c)", optional=True, gt=0)],
    outputs=[Output("v_ripple", "V", "peak-to-peak ripple voltage"), Output("c", "F", "reservoir capacitance"),
             Output("v_dc", "V", "average output V_p - V_r/2"), Output("v_min", "V", "ripple trough V_p - V_r"),
             Output("conduction_angle", "rad", "diode conduction angle per pulse, sqrt(2 V_r / V_p)"),
             Output("i_diode_avg", "A", "average diode current during conduction"),
             Output("i_diode_peak", "A", "peak diode current (approximation)")],
    formula=["half-wave: V_r = I_L/(f C); full-wave: V_r = I_L/(2 f C)", "w dt = sqrt(2 V_r / V_p)",
             "half-wave: i_D,av = I_L (1 + pi sqrt(2 V_p/V_r)), i_D,max = I_L (1 + 2 pi sqrt(2 V_p/V_r))",
             "full-wave: i_D,av = I_L (1 + pi sqrt(V_p/(2 V_r))), i_D,max = I_L (1 + 2 pi sqrt(V_p/(2 V_r)))"],
    assumptions=["V_r << V_p (the capacitor discharges linearly at constant load current)",
                 "ideal transformer and diodes (no source resistance: real peak currents are lower)"],
    citations=[R.SS_RECTIFIER],
    confidence="high",
    accuracy="approximation valid for small ripple (V_r below about 10-20 % of V_p)",
    tags=["rectifier", "ripple", "filter capacitor", "reservoir capacitor", "bridge rectifier", "smoothing",
          "power supply", "dc supply"],
    constraints=[Constraint.exactly(1, ["c", "v_ripple"])],
    golden=[
        Golden({"rectifier": "half_wave", "v_peak": "100 V", "i_load": "10 mA", "f_line": "60 Hz", "v_ripple": "2 V"},
               {"c": 8.333333333333333e-05, "v_dc": 99.0, "conduction_angle": 0.2,
                "i_diode_avg": 0.3241592653589793, "i_diode_peak": 0.6383185307179586}, rel_tol=1e-9,
               source="hand (values of the Sedra & Smith 7e Sec. 4.5.4 peak-rectifier example: Vp = 100 V, R = "
                      "10 kohm, 60 Hz, 2 V ripple): C = 0.01/(60*2) = 83.33 uF; w dt = sqrt(0.04) = 0.2 rad; "
                      "i_Dav = 0.01*(1 + pi*10) = 0.324 A; i_Dmax = 0.01*(1 + 2 pi 10) = 0.638 A", kind="hand"),
        Golden({"rectifier": "full_wave", "v_peak": "12 V", "i_load": "1 A", "f_line": "50 Hz", "c": "4700 uF"},
               {"v_ripple": 2.127659574468085, "v_dc": 10.936170212765957, "v_min": 9.872340425531915},
               source="hand: Vr = 1/(2*50*4.7e-3) = 2.1277 V; Vdc = 12 - 1.0638 = 10.936 V; Vmin = 9.872 V",
               kind="hand"),
    ],
)
def rectifier_filter_capacitor(rectifier, v_peak, i_load, f_line, c, v_ripple):
    pulses = 1.0 if rectifier == "half_wave" else 2.0
    if c is None:
        c = i_load / (pulses * f_line * v_ripple)
    else:
        v_ripple = i_load / (pulses * f_line * c)
    if v_ripple >= v_peak:
        raise RangeError(f"ripple {v_ripple:g} V is not below the peak {v_peak:g} V: the capacitor is far too small",
                         fix="increase c (or allow less ripple)")
    warn = []
    if v_ripple > 0.2 * v_peak:
        warn.append("ripple above 20 % of the peak: the small-ripple approximation is poor")
    k = math.sqrt(2 * v_peak / v_ripple) if rectifier == "half_wave" else math.sqrt(v_peak / (2 * v_ripple))
    return {"v_ripple": v_ripple, "c": c, "v_dc": v_peak - v_ripple / 2, "v_min": v_peak - v_ripple,
            "conduction_angle": math.sqrt(2 * v_ripple / v_peak), "i_diode_avg": i_load * (1 + math.pi * k),
            "i_diode_peak": i_load * (1 + 2 * math.pi * k), "_warnings": warn}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="mosfet_gate_drive",
    title="MOSFET gate drive: gate current and Miller-plateau switching times",
    description="Estimates the turn-on and turn-off transition (Miller plateau) times of a MOSFET from the gate "
                "driver voltage, the plateau voltage, the total gate resistance and the gate-drain charge Q_GD; "
                "the results feed t_rise/t_fall of mosfet_switch_losses.",
    inputs=[Input("v_drive", "V", "gate driver high level", gt=0),
            Input("v_plateau", "V", "Miller plateau voltage from the gate-charge curve", gt=0),
            Input("r_gate", "ohm", "total gate-loop resistance (driver + external + internal gate)", gt=0),
            Input("q_gd", "C", "gate-drain (Miller) charge from the datasheet", gt=0)],
    outputs=[Output("i_gate_peak", "A", "peak gate current at turn-on, V_drive / R_G"),
             Output("i_gate_on", "A", "gate current during the turn-on plateau"),
             Output("i_gate_off", "A", "gate current during the turn-off plateau (driver pulls to 0 V)"),
             Output("t_switch_on", "s", "turn-on voltage transition time Q_GD / I_G,on"),
             Output("t_switch_off", "s", "turn-off voltage transition time Q_GD / I_G,off")],
    formula=["I_G,on = (V_drive - V_plateau) / R_G", "I_G,off = V_plateau / R_G",
             "t_on = Q_GD / I_G,on, t_off = Q_GD / I_G,off"],
    assumptions=["driver switches between V_drive and 0 V", "constant plateau voltage", "driver output "
                 "current limit not reached (else use the driver's peak current)"],
    citations=[R.MOSFET_GATE],
    confidence="medium",
    accuracy="first-order estimate (plateau voltage depends on drain current; Q_GD on V_DS)",
    tags=["gate drive", "gate resistor", "gate current", "miller plateau", "mosfet switching time", "qgd",
          "gate driver"],
    constraints=[Constraint("v_drive > v_plateau", lambda v: v["v_drive"] > v["v_plateau"],
                            fix="the drive voltage must exceed the plateau voltage to turn the MOSFET on")],
    golden=[
        Golden({"v_drive": "12 V", "v_plateau": "4.5 V", "r_gate": "10 ohm", "q_gd": "10 nC"},
               {"i_gate_peak": 1.2, "i_gate_on": 0.75, "i_gate_off": 0.45, "t_switch_on": 1.3333333333333334e-08,
                "t_switch_off": 2.222222222222222e-08}, rel_tol=1e-9,
               source="hand: Ion = (12 - 4.5)/10 = 0.75 A, t_on = 10e-9/0.75 = 13.33 ns; Ioff = 4.5/10 = 0.45 A, "
                      "t_off = 22.22 ns; Ipk = 1.2 A", kind="hand"),
        Golden({"v_drive": "5 V", "v_plateau": "3 V", "r_gate": "4.7 ohm", "q_gd": "5 nC"},
               {"t_switch_on": 1.175e-08, "t_switch_off": 7.833333333333334e-09}, rel_tol=1e-9,
               source="hand: Ion = 2/4.7 = 0.4255 A -> 5e-9/0.4255 = 11.75 ns; Ioff = 3/4.7 = 0.6383 A -> 7.83 ns",
               kind="hand"),
    ],
)
def mosfet_gate_drive(v_drive, v_plateau, r_gate, q_gd):
    ion, ioff = (v_drive - v_plateau) / r_gate, v_plateau / r_gate
    return {"i_gate_peak": v_drive / r_gate, "i_gate_on": ion, "i_gate_off": ioff, "t_switch_on": q_gd / ion,
            "t_switch_off": q_gd / ioff}
