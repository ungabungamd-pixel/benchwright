"""Op-amp stages: inverting / non-inverting gain, gain-resistor design with E-series values, closed-loop
bandwidth, difference, summing and instrumentation amplifiers, integrator, slew-rate limit, output offset,
comparator with hysteresis (Schmitt trigger)."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator

from . import _refs as R
from ._helpers import ESERIES_CHOICES, db20, neighbours, record_series_value, series_mantissas

_TWO_PI = 2.0 * math.pi
_IDEAL = "ideal op-amp: infinite open-loop gain and input impedance, zero output impedance, no saturation"
_VIN_DEFAULT = "1 V reference input, so vout equals the gain in volts; pass the real input voltage"


@calculator(
    id="opamp_inverting_amplifier",
    title="Inverting op-amp amplifier: inverting gain, dB, noise gain, input resistance, output",
    description="Ideal inverting amplifier with input resistor rin and feedback resistor rf: closed-loop gain "
                "-rf/rin, its magnitude in dB, the noise gain 1 + rf/rin (sets the bandwidth) and the output "
                "voltage for vin.",
    inputs=[Input("rf", "ohm", "feedback resistor (output to inverting input)", gt=0),
            Input("rin", "ohm", "input resistor (signal to inverting input)", gt=0),
            Input("vin", "V", "input voltage", default="1 V", default_note=_VIN_DEFAULT)],
    outputs=[Output("gain", "1", "closed-loop voltage gain -rf/rin"), Output("gain_db", "dB", "20 log10 |gain|"),
             Output("noise_gain", "1", "noise gain 1 + rf/rin (use for bandwidth and offset)"),
             Output("input_resistance", "ohm", "input resistance seen by the source (= rin)"),
             Output("vout", "V", "output voltage gain * vin (ideal, not clipped at the rails)")],
    formula=["G = -R_f / R_in", "noise gain = 1 + R_f/R_in", "R_in(stage) = R_in", "V_out = G V_in"],
    assumptions=[_IDEAL, "output within the supply rails"],
    citations=[R.SS_INVERTING],
    confidence="high",
    tags=["op amp", "opamp", "inverting amplifier", "inverting gain", "op amp gain", "feedback resistor",
          "rf rin", "amplifier gain"],
    golden=[
        Golden({"rf": "100 kohm", "rin": "10 kohm", "vin": "0.25 V"},
               {"gain": -10.0, "gain_db": 20.0, "noise_gain": 11.0, "input_resistance": 10000.0, "vout": -2.5},
               source="hand: G = -100k/10k = -10 = 20 dB; noise gain = 11; vout = -10*0.25 = -2.5 V", kind="hand"),
        Golden({"rf": "10 kohm", "rin": "10 kohm"}, {"gain": -1.0, "gain_db": 0.0, "noise_gain": 2.0},
               abs_tol=1e-12, source="hand: unity inverter G = -1 = 0 dB, noise gain 2", kind="hand"),
    ],
)
def opamp_inverting_amplifier(rf, rin, vin):
    g = -rf / rin
    return {"gain": g, "gain_db": db20(-g), "noise_gain": 1 + rf / rin, "input_resistance": rin, "vout": g * vin}


@calculator(
    id="opamp_noninverting_amplifier",
    title="Non-inverting op-amp amplifier (and follower): gain, dB, output",
    description="Ideal non-inverting amplifier: rf from the output to the inverting input, rg from the inverting "
                "input to ground; gain 1 + rf/rg (rf = 0 gives a voltage follower).",
    inputs=[Input("rf", "ohm", "feedback resistor (0 for a follower)", min=0),
            Input("rg", "ohm", "resistor from the inverting input to ground", gt=0),
            Input("vin", "V", "input voltage", default="1 V", default_note=_VIN_DEFAULT)],
    outputs=[Output("gain", "1", "closed-loop gain 1 + rf/rg (also the noise gain)"),
             Output("gain_db", "dB", "20 log10 gain"), Output("vout", "V", "output voltage gain * vin")],
    formula=["G = 1 + R_f / R_g", "V_out = G V_in"],
    assumptions=[_IDEAL, "output within the supply rails"],
    citations=[R.SS_NONINV],
    confidence="high",
    tags=["op amp", "opamp", "non-inverting amplifier", "noninverting", "follower", "buffer", "op amp gain"],
    golden=[
        Golden({"rf": "90 kohm", "rg": "10 kohm"}, {"gain": 10.0, "gain_db": 20.0, "vout": 10.0},
               source="hand: G = 1 + 90/10 = 10 = 20 dB; vout = 10*1 V", kind="hand"),
        Golden({"rf": "47 kohm", "rg": "1 kohm", "vin": "0.1 V"},
               {"gain": 48.0, "gain_db": 33.624824747511745, "vout": 4.8},
               source="hand: G = 1 + 47 = 48; 20 log10(48) = 33.625 dB; vout = 4.8 V", kind="hand"),
    ],
)
def opamp_noninverting_amplifier(rf, rg, vin):
    g = 1 + rf / rg
    return {"gain": g, "gain_db": db20(g), "vout": g * vin}


@calculator(
    id="opamp_gain_resistor_design",
    title="Op-amp gain resistor design: feedback resistor for a target gain, E-series value",
    description="Feedback resistor for a target closed-loop gain of an inverting (|G| = rf/r_g) or non-inverting "
                "(G = 1 + rf/r_g) amplifier, the nearest standard E-series value and the gain it actually gives.",
    inputs=[Input("configuration", description="amplifier type",
                  choices={"inverting": "|G| = Rf/Rin", "noninverting": "G = 1 + Rf/Rg"}),
            Input("gain", "1", "target gain magnitude (noninverting: >= 1)", gt=0, max=1e6),
            Input("r_g", "ohm", "chosen input resistor (inverting) or ground resistor (noninverting)", gt=0),
            Input("series", description="E series for the standard value", choices=ESERIES_CHOICES, default="E96",
                  default_note="E96 = the 1 % resistor series of IEC 60063")],
    outputs=[Output("rf_exact", "ohm", "exact feedback resistor"),
             Output("rf_standard", "ohm", "nearest standard value in the chosen series"),
             Output("gain_actual", "1", "gain magnitude with the standard value"),
             Output("gain_error", "%", "(gain_actual - gain) / gain")],
    formula=["inverting: R_f = |G| R_in", "noninverting: R_f = (G - 1) R_g",
             "nearest standard value minimises |ln(R_std / R_f)|"],
    assumptions=[_IDEAL, "resistor tolerance not included"],
    citations=[R.SS_INVERTING, R.SS_NONINV, R.ESERIES],
    confidence="high",
    tags=["op amp gain", "feedback resistor", "resistor selection", "standard value", "e96", "gain design"],
    golden=[
        Golden({"configuration": "noninverting", "gain": 10, "r_g": "10 kohm"},
               {"rf_exact": 90000.0, "rf_standard": 90900.0, "gain_actual": 10.09, "gain_error": 0.9},
               rel_tol=1e-9,
               source="hand: Rf = 9*10k = 90k; E96 neighbours 88.7k and 90.9k: ln(90/88.7) = 0.0146 > ln(90.9/90) "
                      "= 0.0099 -> 90.9k; G = 1 + 9.09 = 10.09 (+0.9 %)", kind="hand"),
        Golden({"configuration": "inverting", "gain": 4.7, "r_g": "10 kohm", "series": "E24"},
               {"rf_exact": 47000.0, "rf_standard": 47000.0, "gain_actual": 4.7}, rel_tol=1e-9,
               source="hand: Rf = 4.7*10k = 47k, an E24 value (IEC 60063) -> exact", kind="hand"),
        Golden({"configuration": "noninverting", "gain": 0.5, "r_g": "10 kohm"}, raises="RangeError",
               source="a non-inverting stage cannot have gain < 1", kind="hand"),
    ],
)
def opamp_gain_resistor_design(configuration, gain, r_g, series):
    if configuration == "noninverting":
        if gain < 1:
            raise RangeError(f"a non-inverting amplifier has gain >= 1, got {gain:g}",
                             fix="use the inverting configuration, or an attenuator before a follower")
        rf = (gain - 1) * r_g
        if rf == 0:
            return {"rf_exact": 0.0, "rf_standard": 0.0, "gain_actual": 1.0, "gain_error": 0.0,
                    "_warnings": ["gain 1: voltage follower, rf = 0 (short) and r_g can be omitted"]}
    else:
        rf = gain * r_g
    _, _, std, mant = neighbours(rf, series_mantissas(series))
    record_series_value(series, mant)
    ga = std / r_g if configuration == "inverting" else 1 + std / r_g
    return {"rf_exact": rf, "rf_standard": std, "gain_actual": ga, "gain_error": 100.0 * (ga - gain) / gain}


@calculator(
    id="opamp_closed_loop_bandwidth",
    title="Op-amp closed-loop bandwidth from gain-bandwidth product and noise gain",
    description="-3 dB bandwidth of a voltage-feedback op-amp stage with a single dominant pole: GBW divided by "
                "the noise gain (inverting stage: 1 + rf/rin; non-inverting: its gain), and the 10-90 % small-"
                "signal rise time.",
    inputs=[Input("gbw", "Hz", "gain-bandwidth product (unity-gain frequency f_t) from the datasheet", gt=0),
            Input("noise_gain", "1", "noise gain of the stage (>= 1)", min=1)],
    outputs=[Output("bandwidth", "Hz", "closed-loop -3 dB bandwidth GBW / noise gain"),
             Output("rise_time", "s", "10-90 % small-signal rise time ln(9)/(2 pi BW) = 0.35/BW")],
    formula=["f_3dB = f_t / (1 + R_f/R_in) = GBW / noise gain", "t_r = ln(9) / (2 pi f_3dB)"],
    assumptions=["single-pole (dominant-pole compensated) voltage-feedback op-amp", "small signals (no slew "
                 "limiting; see opamp_slew_rate_limit)"],
    citations=[R.SS_BANDWIDTH],
    confidence="high",
    tags=["gain bandwidth", "gbw", "bandwidth", "op amp", "unity gain frequency", "rise time", "ft"],
    golden=[
        Golden({"gbw": "1 MHz", "noise_gain": 10}, {"bandwidth": 1e5, "rise_time": 3.4969915256605982e-6},
               source="hand: 1e6/10 = 100 kHz; t_r = ln(9)/(2 pi 1e5) = 2.197225/628318.5 = 3.497 us", kind="hand"),
        Golden({"gbw": "10 MHz", "noise_gain": 100}, {"bandwidth": 1e5},
               source="hand: 1e7/100 = 100 kHz", kind="hand"),
    ],
)
def opamp_closed_loop_bandwidth(gbw, noise_gain):
    bw = gbw / noise_gain
    return {"bandwidth": bw, "rise_time": math.log(9.0) / (_TWO_PI * bw)}


@calculator(
    id="opamp_difference_amplifier",
    title="Op-amp difference amplifier: output, differential and common-mode gain",
    description="Single op-amp difference amplifier: v1 -> r1 -> (-) input, r2 from (-) to the output; v2 -> r3 -> "
                "(+) input, r4 from (+) to ground. Output, differential gain and common-mode gain (non-zero when "
                "r4/r3 differs from r2/r1).",
    inputs=[Input("v1", "V", "voltage applied through r1 to the (-) input"),
            Input("v2", "V", "voltage applied through r3 to the (+) input"),
            Input("r1", "ohm", "resistor from v1 to the (-) input", gt=0), Input("r2", "ohm", "feedback resistor", gt=0),
            Input("r3", "ohm", "resistor from v2 to the (+) input", gt=0),
            Input("r4", "ohm", "resistor from (+) input to ground", gt=0)],
    outputs=[Output("vout", "V", "output voltage"),
             Output("differential_gain", "1", "gain for v2 - v1"),
             Output("common_mode_gain", "1", "gain for the common-mode voltage (v1 + v2)/2 (0 when matched)")],
    formula=["V_out = (R4/(R3 + R4))(1 + R2/R1) V2 - (R2/R1) V1",
             "A_d = (a1 + a2)/2, A_cm = a2 - a1 with a1 = R2/R1, a2 = (R4/(R3 + R4))(1 + R2/R1)"],
    assumptions=[_IDEAL, "source resistances included in r1 and r3"],
    citations=[R.SS_DIFF],
    confidence="high",
    tags=["difference amplifier", "differential amplifier", "subtractor", "cmrr", "common mode", "op amp",
          "current sense amplifier"],
    golden=[
        Golden({"v1": "1.0 V", "v2": "1.1 V", "r1": "10 kohm", "r2": "100 kohm", "r3": "10 kohm", "r4": "100 kohm"},
               {"vout": 1.0, "differential_gain": 10.0, "common_mode_gain": 0.0}, abs_tol=1e-12,
               source="hand: matched ratios, vout = 10*(1.1 - 1.0) = 1.0 V; A_cm = 10 - 10 = 0", kind="hand"),
        Golden({"v1": "1.0 V", "v2": "1.1 V", "r1": "10 kohm", "r2": "100 kohm", "r3": "10 kohm", "r4": "101 kohm"},
               {"vout": 1.0099099099099114, "differential_gain": 10.004504504504505,
                "common_mode_gain": 0.009009009009009361}, rel_tol=1e-9,
               source="hand: a2 = (101/111)*11 = 10.009009, a1 = 10; vout = 10.009009*1.1 - 10 = 1.00991 V; "
                      "A_d = 10.004505; A_cm = 0.009009", kind="hand"),
    ],
)
def opamp_difference_amplifier(v1, v2, r1, r2, r3, r4):
    a1 = r2 / r1
    a2 = r4 / (r3 + r4) * (1 + r2 / r1)
    return {"vout": a2 * v2 - a1 * v1, "differential_gain": (a1 + a2) / 2, "common_mode_gain": a2 - a1}


@calculator(
    id="opamp_summing_amplifier",
    title="Inverting summing amplifier (weighted summer / audio mixer)",
    description="Inverting summer: each input voltage v_k through its resistor r_k into the virtual ground, "
                "feedback resistor rf; output -rf * sum(v_k/r_k).",
    inputs=[Input("voltages", "V", "list of input voltages", many=True, min_items=1, max_items=50),
            Input("resistors", "ohm", "list of input resistors, same order", many=True, min_items=1, max_items=50,
                  gt=0),
            Input("rf", "ohm", "feedback resistor", gt=0)],
    outputs=[Output("vout", "V", "output voltage"),
             Output("input_gains", "1", "gain from each input, -rf/r_k", many=True)],
    formula=["V_out = -R_f * sum(V_k / R_k)"],
    assumptions=[_IDEAL],
    citations=[R.SS_INVERTING],
    confidence="high",
    tags=["summing amplifier", "summer", "mixer", "adder", "weighted sum", "op amp"],
    constraints=[Constraint("voltages and resistors have the same length",
                            lambda v: len(v["voltages"]) == len(v["resistors"]),
                            fix="give one resistor per input voltage")],
    golden=[
        Golden({"voltages": ["1 V", "2 V"], "resistors": ["10 kohm", "10 kohm"], "rf": "10 kohm"},
               {"vout": -3.0, "input_gains": [-1.0, -1.0]}, source="hand: -10k*(1/10k + 2/10k) = -3 V", kind="hand"),
        Golden({"voltages": ["0.5 V", "-0.2 V", "1 V"], "resistors": ["10 kohm", "20 kohm", "5 kohm"],
                "rf": "20 kohm"}, {"vout": -4.8, "input_gains": [-2.0, -1.0, -4.0]},
               source="hand: -20k*(0.5/10k - 0.2/20k + 1/5k) = -20k*2.4e-4 = -4.8 V", kind="hand"),
    ],
)
def opamp_summing_amplifier(voltages, resistors, rf):
    return {"vout": -rf * sum(v / r for v, r in zip(voltages, resistors)), "input_gains": [-rf / r for r in resistors]}


@calculator(
    id="instrumentation_amplifier",
    title="Three-op-amp instrumentation amplifier: gain, or gain resistor for a target gain",
    description="Classic 3-op-amp in-amp: two input buffers with feedback resistors r_f joined by r_gain, followed "
                "by a difference amplifier with input resistors r_in and feedback resistors r_out. Give r_gain "
                "to get the gain, or the gain to get r_gain.",
    inputs=[Input("r_f", "ohm", "each of the two input-stage feedback resistors", gt=0),
            Input("r_in", "ohm", "difference-stage input resistors (equal pair)", gt=0),
            Input("r_out", "ohm", "difference-stage feedback / ground resistors (equal pair)", gt=0),
            Input("r_gain", "ohm", "gain-setting resistor between the two input-stage inverting inputs",
                  optional=True, gt=0),
            Input("gain", "1", "target differential gain", optional=True, gt=0)],
    outputs=[Output("gain", "1", "differential gain (1 + 2 r_f/r_gain)(r_out/r_in)"),
             Output("r_gain", "ohm", "gain resistor"), Output("gain_db", "dB", "20 log10 gain")],
    formula=["G = (1 + 2 R_f / R_gain) * (R_out / R_in)", "R_gain = 2 R_f / (G R_in/R_out - 1)"],
    assumptions=[_IDEAL, "matched resistor pairs in the difference stage"],
    citations=[R.SS_DIFF],
    confidence="high",
    tags=["instrumentation amplifier", "in-amp", "ina", "gain resistor", "rg", "bridge amplifier", "sensor"],
    constraints=[Constraint.exactly(1, ["r_gain", "gain"])],
    golden=[
        Golden({"r_f": "25 kohm", "r_in": "10 kohm", "r_out": "10 kohm", "r_gain": "5 kohm"},
               {"gain": 11.0, "gain_db": 20.827853703164502},
               source="hand: (1 + 2*25/5)*1 = 11; 20 log10(11) = 20.828 dB", kind="hand"),
        Golden({"r_f": "24.7 kohm", "r_in": "10 kohm", "r_out": "10 kohm", "gain": 100},
               {"r_gain": 498.989898989899},
               source="hand: R_gain = 2*24700/(100 - 1) = 49400/99 = 498.99 ohm", kind="hand"),
        Golden({"r_f": "24.7 kohm", "r_in": "10 kohm", "r_out": "10 kohm", "gain": 0.5}, raises="RangeError",
               source="gain below the difference-stage gain is impossible", kind="hand"),
    ],
)
def instrumentation_amplifier(r_f, r_in, r_out, r_gain, gain):
    k = r_out / r_in
    if r_gain is None:
        if gain / k <= 1:
            raise RangeError(f"gain {gain:g} is not above the difference-stage gain {k:g}: no positive r_gain "
                             "exists", fix="raise the target gain, or change r_out/r_in")
        r_gain = 2 * r_f / (gain / k - 1)
    g = (1 + 2 * r_f / r_gain) * k
    return {"gain": g, "r_gain": r_gain, "gain_db": db20(g)}


@calculator(
    id="opamp_integrator",
    title="Op-amp inverting integrator: unity-gain frequency and output ramp rate",
    description="Ideal inverting integrator (R in, C in the feedback): unity-gain frequency 1/(2 pi R C) and the "
                "output ramp rate for a DC input.",
    inputs=[Input("r", "ohm", "input resistor", gt=0), Input("c", "F", "feedback capacitor", gt=0),
            Input("vin", "V", "DC input voltage", default="1 V", default_note=_VIN_DEFAULT)],
    outputs=[Output("unity_gain_frequency", "Hz", "frequency where |gain| = 1"),
             Output("ramp_rate", "V/s", "output slope for the DC input, -vin/(RC)"),
             Output("time_constant", "s", "R*C")],
    formula=["H(s) = -1/(s R C)", "f_u = 1/(2 pi R C)", "dv_out/dt = -V_in/(R C)"],
    assumptions=[_IDEAL, "no DC feedback path (the output drifts to a rail with any offset; add a large "
                 "resistor across C in practice)"],
    citations=[R.SS_INTEGRATOR],
    confidence="high",
    tags=["integrator", "op amp integrator", "ramp", "miller integrator", "unity gain frequency"],
    golden=[
        Golden({"r": "10 kohm", "c": "100 nF"},
               {"unity_gain_frequency": 159.15494309189535, "ramp_rate": -1000.0, "time_constant": 1e-3},
               source="hand: f_u = 1/(2 pi 1e4 1e-7) = 159.155 Hz; ramp = -1/(1e-3) = -1000 V/s", kind="hand"),
        Golden({"r": "100 kohm", "c": "1 uF", "vin": "-0.5 V"}, {"ramp_rate": 5.0},
               source="hand: RC = 0.1 s; ramp = 0.5/0.1 = +5 V/s", kind="hand"),
    ],
)
def opamp_integrator(r, c, vin):
    return {"unity_gain_frequency": 1.0 / (_TWO_PI * r * c), "ramp_rate": -vin / (r * c), "time_constant": r * c}


@calculator(
    id="opamp_slew_rate_limit",
    title="Op-amp slew-rate limit: full-power bandwidth or maximum undistorted amplitude",
    description="Largest sine-wave frequency at a given output amplitude (full-power bandwidth), or the largest "
                "amplitude at a given frequency, before the op-amp slew rate distorts the output.",
    inputs=[Input("slew_rate", "V/s", "slew rate from the datasheet, e.g. '13 V/us'", gt=0),
            Input("amplitude", "V", "output sine peak amplitude", optional=True, gt=0),
            Input("frequency", "Hz", "output sine frequency", optional=True, gt=0)],
    outputs=[Output("max_frequency", "Hz", "maximum frequency for the amplitude, SR/(2 pi Vp)"),
             Output("max_amplitude", "V", "maximum peak amplitude at the frequency, SR/(2 pi f)")],
    formula=["f_M = SR / (2 pi V_p)", "V_p,max = SR / (2 pi f)"],
    assumptions=["sinusoidal output; maximum slope of V_p sin(2 pi f t) is 2 pi f V_p"],
    citations=[R.SS_SLEW],
    confidence="high",
    tags=["slew rate", "full power bandwidth", "fpbw", "op amp", "distortion", "large signal"],
    constraints=[Constraint.exactly(1, ["amplitude", "frequency"])],
    golden=[
        Golden({"slew_rate": "0.5 V/us", "amplitude": "10 V"}, {"max_frequency": 7957.747154594767},
               source="hand: 5e5/(2 pi * 10) = 7957.7 Hz", kind="hand"),
        Golden({"slew_rate": "13 V/us", "frequency": "100 kHz"}, {"max_amplitude": 20.690142601946395},
               source="hand: 1.3e7/(2 pi 1e5) = 20.69 V peak", kind="hand"),
    ],
)
def opamp_slew_rate_limit(slew_rate, amplitude, frequency):
    if amplitude is not None:
        frequency = slew_rate / (_TWO_PI * amplitude)
    else:
        amplitude = slew_rate / (_TWO_PI * frequency)
    return {"max_frequency": frequency, "max_amplitude": amplitude}


@calculator(
    id="opamp_output_offset",
    title="Op-amp DC output offset from input offset voltage and bias current",
    description="Worst-case DC output error of an inverting or non-inverting stage (rin to ground/signal, rf "
                "feedback) from the input offset voltage and input bias current, with or without a bias-current "
                "compensation resistor rin||rf in series with the (+) input.",
    inputs=[Input("vos", "V", "input offset voltage magnitude (datasheet, e.g. '2 mV')", min=0),
            Input("ib", "A", "input bias current magnitude", min=0),
            Input("rf", "ohm", "feedback resistor", gt=0), Input("rin", "ohm", "input / ground resistor", gt=0),
            Input("compensated", "bool", "true if a resistor rin||rf is fitted in series with the (+) input",
                  default=False, default_note="no bias-current compensation resistor fitted"),
            Input("ios", "A", "input offset current magnitude (needed when compensated)", optional=True, min=0)],
    outputs=[Output("vout_vos", "V", "output offset due to vos: vos (1 + rf/rin)"),
             Output("vout_bias", "V", "output offset due to bias current: ib*rf, or ios*rf when compensated"),
             Output("vout_total", "V", "worst-case total (sum of magnitudes)"),
             Output("r_compensation", "ohm", "compensation resistor value rin||rf")],
    formula=["V_O(Vos) = V_OS (1 + R_f/R_in)", "V_O(Ib) = I_B R_f (no compensation)",
             "with R3 = R_in || R_f at the (+) input: V_O(Ib) = I_OS R_f"],
    assumptions=["DC, worst case: the two error terms add", "temperature drift not included"],
    citations=[R.SS_OFFSET],
    confidence="high",
    tags=["offset voltage", "bias current", "output offset", "dc error", "op amp", "vos", "ib"],
    constraints=[Constraint("ios is given when compensated", lambda v: (not v["compensated"]) or
                            v["ios"] is not None, fix="pass the datasheet input offset current ios")],
    golden=[
        Golden({"vos": "2 mV", "ib": "100 nA", "rf": "100 kohm", "rin": "10 kohm"},
               {"vout_vos": 0.022, "vout_bias": 0.01, "vout_total": 0.032, "r_compensation": 9090.90909090909},
               source="hand: 2e-3*(1 + 10) = 22 mV; 100e-9*1e5 = 10 mV; total 32 mV; Rcomp = 10k*100k/110k = "
                      "9090.9 ohm", kind="hand"),
        Golden({"vos": "2 mV", "ib": "100 nA", "rf": "100 kohm", "rin": "10 kohm", "compensated": True,
                "ios": "10 nA"}, {"vout_bias": 1e-3, "vout_total": 0.023},
               source="hand: compensated: 10e-9*1e5 = 1 mV; total = 22 + 1 = 23 mV", kind="hand"),
    ],
)
def opamp_output_offset(vos, ib, rf, rin, compensated, ios):
    v1 = vos * (1 + rf / rin)
    v2 = (ios if compensated else ib) * rf
    return {"vout_vos": v1, "vout_bias": v2, "vout_total": v1 + v2, "r_compensation": rin * rf / (rin + rf)}


@calculator(
    id="comparator_hysteresis",
    title="Comparator with hysteresis (Schmitt trigger): switching thresholds",
    description="Rising and falling input thresholds and the hysteresis of a comparator / op-amp Schmitt trigger. "
                "Inverting: input to (-); r1 from v_ref to (+), r2 from (+) to the output. Non-inverting: input "
                "through r1 to (+), r2 from (+) to the output, (-) at v_ref.",
    inputs=[Input("configuration", description="where the input signal goes",
                  choices={"inverting": "signal on the (-) input", "noninverting": "signal through r1 to (+)"}),
            Input("r1", "ohm", "resistor to (+) from v_ref (inverting) or from the input (non-inverting)", gt=0),
            Input("r2", "ohm", "feedback resistor from (+) to the output", gt=0),
            Input("v_ref", "V", "reference voltage"),
            Input("v_out_high", "V", "output high level (rail or pull-up level)"),
            Input("v_out_low", "V", "output low level")],
    outputs=[Output("threshold_rising", "V", "input level at which a rising input switches the output"),
             Output("threshold_falling", "V", "input level at which a falling input switches the output"),
             Output("hysteresis", "V", "threshold_rising - threshold_falling")],
    formula=["inverting: V_T = (V_ref R2 + V_out R1)/(R1 + R2); rising uses V_out = V_OH, falling V_OL",
             "non-inverting: V_T = (V_ref (R1 + R2) - V_out R1)/R2; rising uses V_out = V_OL, falling V_OH",
             "hysteresis: inverting (V_OH - V_OL) R1/(R1 + R2); non-inverting (V_OH - V_OL) R1/R2"],
    assumptions=["ideal comparator (infinite gain, no input current)", "output levels exact (for an open-drain "
                 "output the pull-up network changes the high level and the effective r2)"],
    citations=[R.SUPERPOSITION, R.DIVIDERS],
    confidence="high",
    tags=["schmitt trigger", "hysteresis", "comparator", "threshold", "noise immunity", "debounce"],
    constraints=[Constraint("v_out_high > v_out_low", lambda v: v["v_out_high"] > v["v_out_low"],
                            fix="v_out_high must be above v_out_low")],
    golden=[
        Golden({"configuration": "noninverting", "r1": "10 kohm", "r2": "100 kohm", "v_ref": "0 V",
                "v_out_high": "5 V", "v_out_low": "-5 V"},
               {"threshold_rising": 0.5, "threshold_falling": -0.5, "hysteresis": 1.0}, abs_tol=1e-12,
               source="hand: rising = (0 - (-5)*10k)/100k = 0.5 V; falling = (0 - 5*10k)/100k = -0.5 V", kind="hand"),
        Golden({"configuration": "inverting", "r1": "10 kohm", "r2": "100 kohm", "v_ref": "2.5 V",
                "v_out_high": "5 V", "v_out_low": "0 V"},
               {"threshold_rising": 2.727272727272727, "threshold_falling": 2.272727272727273,
                "hysteresis": 0.45454545454545453},
               source="hand: rising = (2.5*100k + 5*10k)/110k = 2.7273 V; falling = 2.5*100k/110k = 2.2727 V; "
                      "hysteresis = 5*10k/110k = 0.4545 V", kind="hand"),
    ],
)
def comparator_hysteresis(configuration, r1, r2, v_ref, v_out_high, v_out_low):
    if configuration == "inverting":
        up = (v_ref * r2 + v_out_high * r1) / (r1 + r2)
        dn = (v_ref * r2 + v_out_low * r1) / (r1 + r2)
    else:
        up = (v_ref * (r1 + r2) - v_out_low * r1) / r2
        dn = (v_ref * (r1 + r2) - v_out_high * r1) / r2
    return {"threshold_rising": up, "threshold_falling": dn, "hysteresis": up - dn}
