"""Filters: RC/RL cutoff, first-order and second-order responses, Sallen-Key low/high-pass analysis and design,
multiple-feedback low-pass analysis, Butterworth/Chebyshev stage tables (f0 factors and Q per stage)."""
from __future__ import annotations

import cmath
import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator

from . import _refs as R
from ._helpers import db20

_TWO_PI = 2.0 * math.pi


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="rc_cutoff_frequency",
    title="RC filter cutoff frequency (-3 dB), or the R or C for a target cutoff",
    description="Corner (-3 dB) frequency f_c = 1/(2 pi R C) of a first-order RC low-pass or high-pass filter "
                "(also an RC snubber/debounce/anti-alias filter). Give any two of R, C and f_c.",
    inputs=[Input("r", "ohm", "resistance", optional=True, gt=0),
            Input("c", "F", "capacitance", optional=True, gt=0),
            Input("f_c", "Hz", "cutoff (-3 dB) frequency", optional=True, gt=0)],
    outputs=[Output("r", "ohm", "resistance"), Output("c", "F", "capacitance"), Output("f_c", "Hz", "cutoff frequency"),
             Output("omega_c", "rad/s", "cutoff angular frequency 1/(RC)"), Output("tau", "s", "time constant R*C")],
    formula=["f_c = 1 / (2 pi R C)", "C = 1/(2 pi R f_c)", "R = 1/(2 pi C f_c)"],
    assumptions=["source impedance included in R, load impedance >> R (unloaded filter)"],
    citations=[R.FREQ_SELECTIVE],
    confidence="high",
    tags=["rc filter", "cutoff frequency", "corner frequency", "low pass", "high pass", "-3 db", "anti alias",
          "debounce", "rc time constant"],
    constraints=[Constraint.exactly(2, ["r", "c", "f_c"])],
    golden=[
        Golden({"r": "1 kohm", "c": "1 uF"}, {"f_c": 159.15494309189535, "tau": 1e-3, "omega_c": 1000.0},
               source="hand: f_c = 1/(2*pi*1000*1e-6) = 159.155 Hz; tau = 1 ms", kind="hand"),
        Golden({"r": "10 kohm", "f_c": "1 kHz"}, {"c": 1.5915494309189534e-8},
               source="hand: C = 1/(2*pi*1e4*1e3) = 15.915 nF", kind="hand"),
        Golden({"r": "10 kohm", "c": "10 nF"}, {"f_c": 1591.5494309189535},
               source="hand: f_c = 1/(2*pi*1e4*1e-8) = 1591.55 Hz", kind="hand"),
    ],
)
def rc_cutoff_frequency(r, c, f_c):
    if f_c is None:
        f_c = 1.0 / (_TWO_PI * r * c)
    elif c is None:
        c = 1.0 / (_TWO_PI * r * f_c)
    else:
        r = 1.0 / (_TWO_PI * c * f_c)
    return {"r": r, "c": c, "f_c": f_c, "omega_c": 1.0 / (r * c), "tau": r * c}


@calculator(
    id="rl_cutoff_frequency",
    title="RL filter cutoff frequency (-3 dB), or the R or L for a target cutoff",
    description="Corner (-3 dB) frequency f_c = R/(2 pi L) of a first-order RL low-pass or high-pass filter. "
                "Give any two of R, L and f_c.",
    inputs=[Input("r", "ohm", "resistance", optional=True, gt=0),
            Input("l", "H", "inductance", optional=True, gt=0),
            Input("f_c", "Hz", "cutoff (-3 dB) frequency", optional=True, gt=0)],
    outputs=[Output("r", "ohm", "resistance"), Output("l", "H", "inductance"), Output("f_c", "Hz", "cutoff frequency"),
             Output("tau", "s", "time constant L/R")],
    formula=["f_c = R / (2 pi L)", "L = R/(2 pi f_c)", "R = 2 pi f_c L"],
    assumptions=["ideal inductor (winding resistance included in R)", "unloaded filter"],
    citations=[R.FREQ_SELECTIVE],
    confidence="high",
    tags=["rl filter", "cutoff frequency", "inductor filter", "low pass", "high pass", "corner frequency"],
    constraints=[Constraint.exactly(2, ["r", "l", "f_c"])],
    golden=[
        Golden({"r": "100 ohm", "l": "10 mH"}, {"f_c": 1591.5494309189532, "tau": 1e-4},
               source="hand: f_c = 100/(2*pi*0.01) = 1591.55 Hz; tau = 0.01/100 = 0.1 ms", kind="hand"),
        Golden({"l": "1 mH", "f_c": "1 kHz"}, {"r": 6.283185307179586},
               source="hand: R = 2*pi*1000*1e-3 = 6.2832 ohm", kind="hand"),
    ],
)
def rl_cutoff_frequency(r, l, f_c):
    if f_c is None:
        f_c = r / (_TWO_PI * l)
    elif l is None:
        l = r / (_TWO_PI * f_c)
    else:
        r = _TWO_PI * f_c * l
    return {"r": r, "l": l, "f_c": f_c, "tau": l / r}


@calculator(
    id="first_order_filter_response",
    title="First-order low-pass / high-pass response: gain (dB) and phase at a frequency",
    description="Magnitude, gain in dB and phase of a first-order low-pass or high-pass filter at frequency f. "
                "Give the cutoff f_c directly, or R and C (RC filter), or R and L (RL filter).",
    inputs=[Input("response", description="filter type", choices={"lowpass": "low-pass", "highpass": "high-pass"}),
            Input("f", "Hz", "frequency at which to evaluate the response", min=0),
            Input("f_c", "Hz", "cutoff frequency (or give r with c or l)", optional=True, gt=0),
            Input("r", "ohm", "resistance (with c or l)", optional=True, gt=0),
            Input("c", "F", "capacitance (RC filter)", optional=True, gt=0),
            Input("l", "H", "inductance (RL filter)", optional=True, gt=0)],
    outputs=[Output("gain", "1", "|H(f)| (output / input amplitude)"), Output("gain_db", "dB", "20 log10 |H|"),
             Output("phase", "deg", "phase of the output relative to the input"),
             Output("f_c", "Hz", "cutoff frequency used")],
    formula=["low-pass: H = 1/(1 + j f/f_c), |H| = 1/sqrt(1 + (f/f_c)^2), phase = -atan(f/f_c)",
             "high-pass: H = j(f/f_c)/(1 + j f/f_c), phase = 90 deg - atan(f/f_c)",
             "f_c = 1/(2 pi R C) or R/(2 pi L)"],
    assumptions=["unloaded passive first-order section (or an ideal active first-order stage)"],
    citations=[R.FREQ_SELECTIVE],
    confidence="high",
    tags=["frequency response", "bode", "attenuation", "low pass", "high pass", "gain db", "phase shift",
          "rc filter response"],
    constraints=[Constraint("give f_c, or r and c, or r and l",
                            lambda v: (v["f_c"] is not None and v["r"] is None and v["c"] is None and v["l"] is None)
                            or (v["f_c"] is None and v["r"] is not None and ((v["c"] is None) != (v["l"] is None))),
                            fix="pass the cutoff f_c alone, or the resistor r together with ONE of c or l")],
    golden=[
        Golden({"response": "lowpass", "f": "1 kHz", "f_c": "1 kHz"},
               {"gain": 0.7071067811865476, "gain_db": -3.010299956639812, "phase": -45.0},
               source="hand: |H| = 1/sqrt(2) = 0.70711 = -3.0103 dB; phase = -atan(1) = -45 deg", kind="hand"),
        Golden({"response": "lowpass", "f": "10 kHz", "f_c": "1 kHz"},
               {"gain": 0.09950371902099892, "gain_db": -20.043213737826427, "phase": -84.28940686250037},
               source="hand: |H| = 1/sqrt(101) = 0.099504 = -20.043 dB; phase = -atan(10) = -84.289 deg",
               kind="hand"),
        Golden({"response": "highpass", "f": "10 Hz", "r": "1 kohm", "c": "1.5915494309189534 uF"},
               {"gain": 0.09950371902099893, "phase": 84.28940686250036, "f_c": 100.0}, rel_tol=1e-9,
               source="hand: f_c = 1/(2*pi*1000*1.5915494e-6) = 100 Hz; f/f_c = 0.1; |H| = 0.1/sqrt(1.01) = "
                      "0.099504; phase = 90 - atan(0.1) = 84.289 deg", kind="hand"),
        Golden({"response": "lowpass", "f": "1 kHz", "f_c": "1 kHz", "r": "1 kohm"}, raises="InputError",
               source="f_c together with r is ambiguous -> refused", kind="hand"),
    ],
)
def first_order_filter_response(response, f, f_c, r, c, l):
    if f_c is None:
        f_c = 1.0 / (_TWO_PI * r * c) if c is not None else r / (_TWO_PI * l)
    x = f / f_c
    h = 1.0 / complex(1.0, x) if response == "lowpass" else complex(0.0, x) / complex(1.0, x)
    g = abs(h)
    if g == 0:
        raise RangeError("a high-pass filter has zero gain at f = 0 (-infinite dB)", fix="evaluate at f > 0")
    return {"gain": g, "gain_db": db20(g), "phase": math.degrees(cmath.phase(h)), "f_c": f_c}


# ------------------------------------------------------------------------------------------------------------
_SO_TYPES = {"lowpass": "H = K w0^2/(s^2 + s w0/Q + w0^2)", "highpass": "H = K s^2/(s^2 + s w0/Q + w0^2)",
             "bandpass": "H = K (w0/Q) s/(s^2 + s w0/Q + w0^2) (peak gain K at f0)",
             "notch": "H = K (s^2 + w0^2)/(s^2 + s w0/Q + w0^2)"}


@calculator(
    id="second_order_filter_response",
    title="Second-order (biquad) filter response: gain, phase, peaking and -3 dB edges",
    description="Gain, dB and phase at frequency f of a standard second-order low-pass, high-pass, band-pass or "
                "notch section with natural frequency f0, quality factor Q and passband gain K; also the peak "
                "gain and the -3 dB edge frequencies. Works for any active or passive biquad (Sallen-Key, MFB, "
                "RLC).",
    inputs=[Input("response", description="section type", choices=_SO_TYPES),
            Input("f0", "Hz", "natural (pole) frequency", gt=0),
            Input("q", "1", "pole quality factor (0.7071 = Butterworth)", gt=0, max=1000),
            Input("f", "Hz", "frequency at which to evaluate", min=0),
            Input("k", "1", "passband gain magnitude", default=1.0, gt=0, default_note="unity passband gain")],
    outputs=[Output("gain", "1", "|H(f)|"), Output("gain_db", "dB", "20 log10 |H(f)|"),
             Output("phase", "deg", "phase of H(f)"),
             Output("peak_gain_db", "dB", "maximum of |H| over frequency, in dB (K*Q/sqrt(1 - 1/(4Q^2)) for "
                                          "LP/HP with Q > 0.7071)"),
             Output("edge_frequencies", "Hz", "-3 dB frequencies relative to K: [f_3dB] for LP/HP, "
                                              "[f_low, f_high] for BP/notch", many=True)],
    formula=["x = f/f0; D = (1 - x^2) + j x/Q", "LP: H = K/D; HP: H = -K x^2/D; BP: H = K (j x/Q)/D; notch: "
             "H = K (1 - x^2)/D",
             "LP: f_3dB = f0 sqrt(a + sqrt(a^2 + 1)), a = 1 - 1/(2Q^2); HP: f0^2/f_3dB(LP)",
             "BP/notch edges: f0 (sqrt(1 + 1/(4Q^2)) -/+ 1/(2Q))"],
    assumptions=["ideal second-order section (no parasitic poles/zeros)"],
    citations=[R.OAFE_FUND, R.BANDPASS_RLC],
    confidence="high",
    tags=["second order", "biquad", "filter response", "q factor", "peaking", "butterworth", "band pass",
          "notch", "-3 db", "bode"],
    golden=[
        Golden({"response": "lowpass", "f0": "1 kHz", "q": 0.7071067811865476, "f": "1 kHz"},
               {"gain": 0.7071067811865476, "phase": -90.0, "edge_frequencies": [1000.0], "peak_gain_db": 0.0},
               abs_tol=1e-9,
               source="hand: Butterworth Q = 1/sqrt(2); at f = f0 |H| = Q = 0.70711, phase -90 deg; a = 0 -> "
                      "f_3dB = f0", kind="hand"),
        Golden({"response": "lowpass", "f0": "1 kHz", "q": 0.5, "f": "1 kHz"},
               {"gain": 0.5, "gain_db": -6.020599913279624, "edge_frequencies": [643.5942529055827]},
               source="hand: |H(f0)| = Q = 0.5 = -6.0206 dB; a = 1 - 2 = -1; f_3dB = 1000*sqrt(sqrt(2) - 1) = "
                      "643.594 Hz", kind="hand"),
        Golden({"response": "bandpass", "f0": "1 kHz", "q": 10, "f": "1 kHz"},
               {"gain": 1.0, "phase": 0.0, "edge_frequencies": [951.2492197250393, 1051.2492197250394]},
               abs_tol=1e-9,
               source="hand: |H(f0)| = K = 1; edges = 1000*(sqrt(1.0025) -/+ 0.05) = 951.249 / 1051.249 Hz "
                      "(bandwidth 100 Hz = f0/Q)", kind="hand"),
        Golden({"response": "highpass", "f0": "1 kHz", "q": 0.7071067811865476, "f": "2 kHz"},
               {"gain": 0.9701425001453319, "gain_db": -0.2632893872234916, "phase": 43.31385665828306},
               rel_tol=1e-9,
               source="hand: Butterworth HP |H| = x^2/sqrt(1 + x^4) = 4/sqrt(17) = 0.970143; phase = "
                      "atan(2.8284/3) = 43.314 deg", kind="hand"),
    ],
)
def second_order_filter_response(response, f0, q, f, k):
    x = f / f0
    d = complex(1.0 - x * x, x / q)
    num = {"lowpass": 1.0, "highpass": -x * x, "bandpass": complex(0.0, x / q), "notch": 1.0 - x * x}[response]
    h = k * num / d
    g = abs(h)
    if g <= 1e-15 * k:
        raise RangeError(f"the {response} section has zero gain at f = {f:g} Hz (-infinite dB)",
                         fix="evaluate slightly away from this frequency")
    if response in ("lowpass", "highpass"):
        pk = k * q / math.sqrt(1.0 - 1.0 / (4 * q * q)) if q > 1 / math.sqrt(2) else k
        a = 1.0 - 1.0 / (2 * q * q)
        xl = math.sqrt(a + math.sqrt(a * a + 1.0))
        edges = [f0 * xl] if response == "lowpass" else [f0 / xl]
    else:
        pk = k
        s = math.sqrt(1.0 + 1.0 / (4 * q * q))
        edges = [f0 * (s - 1.0 / (2 * q)), f0 * (s + 1.0 / (2 * q))]
    return {"gain": g, "gain_db": db20(g), "phase": math.degrees(cmath.phase(h)), "peak_gain_db": db20(pk),
            "edge_frequencies": edges}


# ------------------------------------------------------------------------------------------------------------
_SK_LP_DESC = ("Sallen-Key low-pass: input -> r1 -> node A -> r2 -> op-amp (+) input; c_feedback from node A to "
               "the op-amp output; c_ground from the (+) input to ground; op-amp non-inverting gain K "
               "(K = 1: output tied to the (-) input).")


@calculator(
    id="sallen_key_lowpass",
    title="Sallen-Key low-pass filter analysis: f0, Q and gain from R and C values",
    description="Natural frequency, Q and DC gain of a second-order Sallen-Key low-pass stage. " + _SK_LP_DESC,
    inputs=[Input("r1", "ohm", "input resistor (input to node A)", gt=0),
            Input("r2", "ohm", "second resistor (node A to the op-amp (+) input)", gt=0),
            Input("c_feedback", "F", "capacitor from node A to the op-amp output", gt=0),
            Input("c_ground", "F", "capacitor from the op-amp (+) input to ground", gt=0),
            Input("gain_k", "1", "non-inverting amplifier gain K = 1 + Rf/Rg", default=1.0, min=1,
                  default_note="unity-gain (voltage-follower) Sallen-Key")],
    outputs=[Output("f0", "Hz", "natural frequency 1/(2 pi sqrt(R1 R2 C1 C2))"), Output("q", "1", "quality factor"),
             Output("dc_gain", "1", "passband (DC) gain = K")],
    formula=["H(s) = K / (1 + s[(R1 + R2) C_g + R1 C_f (1 - K)] + s^2 R1 R2 C_f C_g)",
             "f0 = 1 / (2 pi sqrt(R1 R2 C_f C_g))", "Q = sqrt(R1 R2 C_f C_g) / ((R1 + R2) C_g + R1 C_f (1 - K))"],
    assumptions=["ideal op-amp (gain-bandwidth >> K*f0*Q)", "source impedance included in r1"],
    citations=[R.OAFE_SK_LP],
    confidence="high",
    tags=["sallen key", "active filter", "low pass", "second order", "op amp filter", "q", "butterworth",
          "anti aliasing"],
    golden=[
        Golden({"r1": "10 kohm", "r2": "10 kohm", "c_feedback": "10 nF", "c_ground": "10 nF"},
               {"f0": 1591.5494309189535, "q": 0.5, "dc_gain": 1.0},
               source="hand: f0 = 1/(2 pi 1e4 1e-8) = 1591.55 Hz; Q = 1e-4/(2e4*1e-8) = 0.5 (equal R, equal C, "
                      "unity gain)", kind="hand"),
        Golden({"r1": "10 kohm", "r2": "10 kohm", "c_feedback": "20 nF", "c_ground": "10 nF"},
               {"f0": 1125.3953951963827, "q": 0.7071067811865476},
               source="hand: f0 = 1/(2 pi 1e4 sqrt(2e-16)) = 1125.40 Hz; Q = sqrt(1e8*2e-16)/(2e4*1e-8) = "
                      "1.41421e-4/2e-4 = 0.70711 (Butterworth, C_f = 2 C_g)", kind="hand"),
        Golden({"r1": "10 kohm", "r2": "10 kohm", "c_feedback": "10 nF", "c_ground": "10 nF", "gain_k": 2},
               {"q": 1.0, "dc_gain": 2.0},
               source="hand: equal components, Q = 1/(3 - K) = 1/(3 - 2) = 1", kind="hand"),
        Golden({"r1": "10 kohm", "r2": "10 kohm", "c_feedback": "10 nF", "c_ground": "10 nF", "gain_k": 3},
               raises="RangeError", source="equal components with K = 3 -> Q infinite (oscillator) -> refused",
               kind="hand"),
    ],
)
def sallen_key_lowpass(r1, r2, c_feedback, c_ground, gain_k):
    b = r1 * r2 * c_feedback * c_ground
    a = (r1 + r2) * c_ground + r1 * c_feedback * (1.0 - gain_k)
    if a <= 1e-12 * math.sqrt(b):
        raise RangeError(f"gain K = {gain_k:g} makes the s-term <= 0: the stage is unstable (oscillates)",
                         fix="lower the gain K, or change the capacitor ratio")
    return {"f0": 1.0 / (_TWO_PI * math.sqrt(b)), "q": math.sqrt(b) / a, "dc_gain": gain_k}


@calculator(
    id="sallen_key_lowpass_design",
    title="Sallen-Key low-pass design (unity gain, equal resistors): capacitor values",
    description="Capacitors of a unity-gain Sallen-Key low-pass stage with two equal resistors R for a target "
                "f0 and Q (use Q from filter_prototype_stages for Butterworth/Chebyshev). " + _SK_LP_DESC,
    inputs=[Input("f0", "Hz", "target natural frequency", gt=0),
            Input("q", "1", "target quality factor (0.7071 for a 2nd-order Butterworth)", gt=0, max=50),
            Input("r", "ohm", "value of each of the two equal resistors", gt=0)],
    outputs=[Output("c_feedback", "F", "capacitor from node A to the output, 2Q/(w0 R)"),
             Output("c_ground", "F", "capacitor from the (+) input to ground, 1/(2 Q w0 R)"),
             Output("capacitor_ratio", "1", "c_feedback / c_ground = 4 Q^2")],
    formula=["w0 = 2 pi f0", "C_f = 2Q / (w0 R)", "C_g = 1 / (2 Q w0 R)"],
    assumptions=["unity gain, R1 = R2 = R", "ideal op-amp"],
    citations=[R.OAFE_SK_LP],
    confidence="high",
    tags=["sallen key design", "filter design", "low pass", "capacitor values", "butterworth", "active filter"],
    golden=[
        Golden({"f0": "1 kHz", "q": 0.7071067811865476, "r": "10 kohm"},
               {"c_feedback": 2.2507907903927653e-8, "c_ground": 1.1253953951963828e-8, "capacitor_ratio": 2.0},
               source="hand: w0 = 6283.19; C_f = 1.41421/(6283.19*1e4) = 22.508 nF; C_g = 1/(1.41421*6283.19*1e4) = "
                      "11.254 nF; ratio 4Q^2 = 2", kind="hand"),
        Golden({"f0": "1591.5494309189535 Hz", "q": 0.5, "r": "10 kohm"},
               {"c_feedback": 1e-8, "c_ground": 1e-8}, rel_tol=1e-9,
               source="hand: w0 = 1e4; C_f = 1/(1e4*1e4) = 10 nF; C_g = 1/(1*1e4*1e4) = 10 nF", kind="hand"),
    ],
)
def sallen_key_lowpass_design(f0, q, r):
    w0 = _TWO_PI * f0
    return {"c_feedback": 2 * q / (w0 * r), "c_ground": 1.0 / (2 * q * w0 * r), "capacitor_ratio": 4 * q * q}


_SK_HP_DESC = ("Sallen-Key high-pass: input -> c1 -> node A -> c2 -> op-amp (+) input; r_feedback from node A "
               "to the op-amp output; r_ground from the (+) input to ground; op-amp non-inverting gain K.")


@calculator(
    id="sallen_key_highpass",
    title="Sallen-Key high-pass filter analysis: f0, Q and gain from R and C values",
    description="Natural frequency, Q and high-frequency gain of a second-order Sallen-Key high-pass stage. "
                + _SK_HP_DESC,
    inputs=[Input("c1", "F", "input capacitor (input to node A)", gt=0),
            Input("c2", "F", "second capacitor (node A to the op-amp (+) input)", gt=0),
            Input("r_feedback", "ohm", "resistor from node A to the op-amp output", gt=0),
            Input("r_ground", "ohm", "resistor from the op-amp (+) input to ground", gt=0),
            Input("gain_k", "1", "non-inverting amplifier gain K", default=1.0, min=1,
                  default_note="unity-gain (voltage-follower) Sallen-Key")],
    outputs=[Output("f0", "Hz", "natural frequency 1/(2 pi sqrt(Rf Rg C1 C2))"), Output("q", "1", "quality factor"),
             Output("hf_gain", "1", "high-frequency (passband) gain = K")],
    formula=["H(s) = K s^2 Rf Rg C1 C2 / (1 + s[Rf (C1 + C2) + Rg C2 (1 - K)] + s^2 Rf Rg C1 C2)",
             "f0 = 1/(2 pi sqrt(Rf Rg C1 C2))", "Q = sqrt(Rf Rg C1 C2) / (Rf (C1 + C2) + Rg C2 (1 - K))"],
    assumptions=["ideal op-amp", "source impedance negligible against the capacitor reactances"],
    citations=[R.OAFE_SK_HP],
    confidence="high",
    tags=["sallen key", "high pass", "active filter", "second order", "op amp filter", "q"],
    golden=[
        Golden({"c1": "10 nF", "c2": "10 nF", "r_feedback": "10 kohm", "r_ground": "10 kohm"},
               {"f0": 1591.5494309189535, "q": 0.5, "hf_gain": 1.0},
               source="hand: f0 = 1/(2 pi 1e4 1e-8) = 1591.55 Hz; Q = 1e-4/(1e4*2e-8) = 0.5", kind="hand"),
        Golden({"c1": "10 nF", "c2": "10 nF", "r_feedback": "10 kohm", "r_ground": "20 kohm"},
               {"f0": 1125.3953951963827, "q": 0.7071067811865476},
               source="hand: f0 = 1/(2 pi sqrt(2e8)*1e-8) = 1125.40 Hz; Q = sqrt(2e8*1e-16)/(1e4*2e-8) = "
                      "1.41421e-4/2e-4 = 0.70711", kind="hand"),
    ],
)
def sallen_key_highpass(c1, c2, r_feedback, r_ground, gain_k):
    b = r_feedback * r_ground * c1 * c2
    a = r_feedback * (c1 + c2) + r_ground * c2 * (1.0 - gain_k)
    if a <= 1e-12 * math.sqrt(b):
        raise RangeError(f"gain K = {gain_k:g} makes the s-term <= 0: the stage is unstable (oscillates)",
                         fix="lower the gain K, or change the resistor ratio")
    return {"f0": 1.0 / (_TWO_PI * math.sqrt(b)), "q": math.sqrt(b) / a, "hf_gain": gain_k}


@calculator(
    id="sallen_key_highpass_design",
    title="Sallen-Key high-pass design (unity gain, equal capacitors): resistor values",
    description="Resistors of a unity-gain Sallen-Key high-pass stage with two equal capacitors C for a target "
                "f0 and Q. " + _SK_HP_DESC,
    inputs=[Input("f0", "Hz", "target natural frequency", gt=0),
            Input("q", "1", "target quality factor (0.7071 for a 2nd-order Butterworth)", gt=0, max=50),
            Input("c", "F", "value of each of the two equal capacitors", gt=0)],
    outputs=[Output("r_feedback", "ohm", "resistor from node A to the output, 1/(2 Q w0 C)"),
             Output("r_ground", "ohm", "resistor from the (+) input to ground, 2Q/(w0 C)"),
             Output("resistor_ratio", "1", "r_ground / r_feedback = 4 Q^2")],
    formula=["w0 = 2 pi f0", "R_f = 1/(2 Q w0 C)", "R_g = 2Q/(w0 C)"],
    assumptions=["unity gain, C1 = C2 = C", "ideal op-amp"],
    citations=[R.OAFE_SK_HP],
    confidence="high",
    tags=["sallen key design", "high pass", "filter design", "resistor values", "active filter"],
    golden=[
        Golden({"f0": "1 kHz", "q": 0.7071067811865476, "c": "10 nF"},
               {"r_feedback": 11253.953951963827, "r_ground": 22507.90790392765, "resistor_ratio": 2.0},
               source="hand: R_f = 1/(1.41421*6283.19*1e-8) = 11253.95 ohm; R_g = 1.41421/(6283.19*1e-8) = "
                      "22507.91 ohm", kind="hand"),
        Golden({"f0": "1591.5494309189535 Hz", "q": 0.5, "c": "10 nF"},
               {"r_feedback": 1e4, "r_ground": 1e4}, rel_tol=1e-9,
               source="hand: w0 = 1e4; R_f = 1/(1e4*1e-8) = 10 kohm; R_g = 1/(1e4*1e-8) = 10 kohm", kind="hand"),
    ],
)
def sallen_key_highpass_design(f0, q, c):
    w0 = _TWO_PI * f0
    return {"r_feedback": 1.0 / (2 * q * w0 * c), "r_ground": 2 * q / (w0 * c), "resistor_ratio": 4 * q * q}


@calculator(
    id="mfb_lowpass",
    title="Multiple-feedback (MFB) low-pass filter analysis: f0, Q and gain",
    description="Second-order inverting multiple-feedback low-pass: input -> r1 -> node A; r2 from node A to the "
                "output; r3 from node A to the op-amp (-) input; c1 from node A to ground; c2 from the (-) input "
                "to the output; (+) input grounded.",
    inputs=[Input("r1", "ohm", "input resistor (input to node A)", gt=0),
            Input("r2", "ohm", "feedback resistor (node A to output)", gt=0),
            Input("r3", "ohm", "resistor from node A to the (-) input", gt=0),
            Input("c1", "F", "capacitor from node A to ground", gt=0),
            Input("c2", "F", "capacitor from the (-) input to the output", gt=0)],
    outputs=[Output("f0", "Hz", "natural frequency 1/(2 pi sqrt(R2 R3 C1 C2))"), Output("q", "1", "quality factor"),
             Output("dc_gain", "1", "DC gain -R2/R1 (inverting)")],
    formula=["H(s) = -(R2/R1) / (1 + s C2 (R2 + R3 + R2 R3/R1) + s^2 R2 R3 C1 C2)",
             "f0 = 1/(2 pi sqrt(R2 R3 C1 C2))", "Q = sqrt(R2 R3 C1 C2) / (C2 (R2 + R3 + R2 R3 / R1))"],
    assumptions=["ideal op-amp"],
    citations=[R.OAFE_MFB_LP],
    confidence="high",
    tags=["multiple feedback", "mfb", "rauch", "active filter", "low pass", "inverting filter", "second order"],
    golden=[
        Golden({"r1": "10 kohm", "r2": "10 kohm", "r3": "10 kohm", "c1": "90 nF", "c2": "10 nF"},
               {"f0": 530.5164769729845, "q": 1.0, "dc_gain": -1.0},
               source="hand: f0 = 1/(2 pi sqrt(1e8*9e-16)) = 1/(2 pi 3e-4) = 530.52 Hz; Q = 3e-4/(1e-8*(1e4 + 1e4 "
                      "+ 1e4)) = 3e-4/3e-4 = 1; gain = -1", kind="hand"),
        Golden({"r1": "10 kohm", "r2": "20 kohm", "r3": "10 kohm", "c1": "20 nF", "c2": "10 nF"},
               {"f0": 795.7747154594767, "q": 0.4, "dc_gain": -2.0},
               source="hand: f0 = 1/(2 pi sqrt(2e8*2e-16)) = 1/(2 pi 2e-4) = 795.77 Hz; Q = 2e-4/(1e-8*(2e4 + 1e4 "
                      "+ 2e4)) = 0.4; gain = -20k/10k = -2", kind="hand"),
    ],
)
def mfb_lowpass(r1, r2, r3, c1, c2):
    b = r2 * r3 * c1 * c2
    return {"f0": 1.0 / (_TWO_PI * math.sqrt(b)), "q": math.sqrt(b) / (c2 * (r2 + r3 + r2 * r3 / r1)),
            "dc_gain": -r2 / r1}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="filter_prototype_stages",
    title="Butterworth / Chebyshev filter stages: f0 factor and Q of each section",
    description="Splits an order-n Butterworth or Chebyshev (type I) low-pass into second-order sections (plus one "
                "first-order section for odd n) and gives each section's natural-frequency factor (multiply by "
                "the design cutoff) and Q. Use with sallen_key_lowpass_design / sallen_key_highpass_design "
                "(for a high-pass divide the cutoff by the factor).",
    inputs=[Input("family", description="approximation", choices={
                "butterworth": "maximally flat; cutoff = -3 dB frequency",
                "chebyshev": "equiripple passband; cutoff = edge of the ripple band"}),
            Input("order", "1", "filter order n", integer=True, min=1, max=10),
            Input("ripple_db", "dB", "passband ripple (Chebyshev only)", optional=True, gt=0, max=3,
                  range_note="this calculator covers 0 < ripple <= 3 dB")],
    outputs=[Output("second_order_q", "1", "Q of each second-order section, lowest first", many=True),
             Output("second_order_f0_factors", "1", "f0 of each second-order section / cutoff, same order",
                    many=True),
             Output("first_order_f0_factor", "1", "f / cutoff of the first-order section (empty list for even n)",
                    many=True),
             Output("f_3db_factor", "1", "frequency / cutoff where the gain is 3.01 dB below the passband PEAK "
                                         "(1 for Butterworth)"),
             Output("passband_peak_db", "dB", "passband peak gain relative to the DC gain when every section has "
                                              "unity DC gain: +ripple for even-order Chebyshev, 0 otherwise")],
    formula=["theta_k = (2k - 1) pi / (2n), k = 1 .. n", "Butterworth: poles -sin(theta_k) + j cos(theta_k)",
             "Chebyshev: eps = sqrt(10^(r/10) - 1), v = asinh(1/eps)/n, poles -sinh(v) sin(theta_k) + "
             "j cosh(v) cos(theta_k)", "section: f0 factor = |p|, Q = |p| / (2 |Re p|)",
             "Chebyshev f_3dB / f_ripple = cosh(acosh(1/eps)/n)",
             "even-order Chebyshev with unity-gain sections: |H(0)| = 1 (0 dB), peak = sqrt(1 + eps^2) (+ripple dB)"],
    assumptions=["all-pole low-pass prototype normalised to a cutoff of 1",
                 "each section built with unity DC gain: the cascade DC gain is 0 dB; odd orders peak at 0 dB, "
                 "even-order Chebyshev peaks at +ripple dB (DC sits at the ripple bottom)",
                 "f_3db_factor is where the gain is 3.01 dB below the ripple peak - for even-order Chebyshev that "
                 "is only (3.01 - ripple) dB below the DC gain; for a 0 dB peak divide the overall cascade gain by "
                 "10^(ripple/20)"],
    citations=[R.OAFE_FUND],
    confidence="high",
    tags=["butterworth", "chebyshev", "tschebyscheff", "filter order", "filter design", "pole q", "stages",
          "cascade", "active filter table"],
    constraints=[Constraint("ripple_db is given for chebyshev only",
                            lambda v: (v["family"] == "chebyshev") == (v["ripple_db"] is not None),
                            fix="give ripple_db (e.g. '1 dB') with family chebyshev, and omit it for butterworth")],
    golden=[
        Golden({"family": "butterworth", "order": 2},
               {"second_order_q": [0.7071067811865475], "second_order_f0_factors": [1.0],
                "first_order_f0_factor": [], "f_3db_factor": 1.0, "passband_peak_db": 0.0},
               source="hand: theta = 45 deg; Q = 1/(2 sin 45) = 0.70711", kind="hand"),
        Golden({"family": "butterworth", "order": 5},
               {"second_order_q": [0.6180339887498948, 1.618033988749895], "first_order_f0_factor": [1.0]},
               source="hand: theta = 18, 54, 90 deg; Q = 1/(2 sin 54) = 0.61803, 1/(2 sin 18) = 1.61803; real "
                      "pole at 1", kind="hand"),
        Golden({"family": "chebyshev", "order": 2, "ripple_db": "1 dB"},
               {"second_order_q": [0.956520071193359], "second_order_f0_factors": [1.0500049181093623],
                "f_3db_factor": 1.2176261183877979, "passband_peak_db": 1.0},
               source="hand: eps = sqrt(10^0.1 - 1) = 0.508847; v = asinh(1.965227)/2 = 0.713987; sigma = "
                      "sinh(v)*0.70711 = 0.548867, w = cosh(v)*0.70711 = 0.895129; |p| = 1.050005; Q = "
                      "1.050005/(2*0.548867) = 0.9565 (classic 1 dB table value 0.96); even order -> peak = "
                      "20 log10(sqrt(1 + eps^2)) = 10 log10(10^0.1) = +1 dB above DC", kind="hand"),
        Golden({"family": "chebyshev", "order": 3, "ripple_db": "1 dB"},
               {"second_order_q": [2.0177203436638997], "first_order_f0_factor": [0.4941706049423804],
                "passband_peak_db": 0.0},
               source="hand: v = asinh(1.965227)/3 = 0.475992; real pole sinh(v) = 0.49417; pair: sigma = "
                      "sinh(v)/2 = 0.247085, w = cosh(v)*0.866025 = 0.966; Q = 2.0177; odd order -> DC = peak, "
                      "passband_peak_db = 0", kind="hand"),
        Golden({"family": "chebyshev", "order": 2}, raises="InputError",
               source="chebyshev without ripple_db refused", kind="hand"),
    ],
)
def filter_prototype_stages(family, order, ripple_db):
    if family == "butterworth":
        sh = ch = 1.0
        f3 = 1.0
    else:
        eps = math.sqrt(10.0 ** (ripple_db / 10.0) - 1.0)
        v = math.asinh(1.0 / eps) / order
        sh, ch = math.sinh(v), math.cosh(v)
        f3 = math.cosh(math.acosh(1.0 / eps) / order)
    secs = []
    for k in range(1, order // 2 + 1):
        th = (2 * k - 1) * math.pi / (2 * order)
        s, w = sh * math.sin(th), ch * math.cos(th)
        m = math.hypot(s, w)
        secs.append((m / (2 * s), m))
    secs.sort()
    peak = ripple_db if family == "chebyshev" and order % 2 == 0 else 0.0
    return {"second_order_q": [q for q, _ in secs], "second_order_f0_factors": [m for _, m in secs],
            "first_order_f0_factor": [sh] if order % 2 else [], "f_3db_factor": f3, "passband_peak_db": peak}
