"""AC circuits: reactance, impedance of R/L/C combinations, LC resonance, single/three-phase power, power-factor
correction, RMS/average of standard waveforms, ideal transformer and impedance reflection."""
from __future__ import annotations

import cmath
import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator

from . import _refs as R

_TWO_PI = 2.0 * math.pi
_SQRT3 = math.sqrt(3.0)


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="reactance",
    title="Reactance of a capacitor or an inductor at a frequency",
    description="Capacitive reactance X_C = 1/(2 pi f C) or inductive reactance X_L = 2 pi f L. Give the "
                "frequency and exactly one of capacitance or inductance.",
    inputs=[Input("f", "Hz", "frequency", gt=0, aliases=("frequency",)),
            Input("c", "F", "capacitance (give c OR l)", optional=True, gt=0),
            Input("l", "H", "inductance (give c OR l)", optional=True, gt=0)],
    outputs=[Output("reactance", "ohm", "magnitude of the reactance |X|"),
             Output("signed_reactance", "ohm", "reactance with sign: +X_L for an inductor, -X_C for a capacitor "
                                               "(Z = jX)"),
             Output("component", "text", "capacitor or inductor")],
    formula=["X_C = 1 / (2 pi f C)", "X_L = 2 pi f L"],
    assumptions=["ideal component (no ESR, ESL, winding resistance or self-resonance)"],
    citations=[R.PHASOR_Z],
    confidence="high",
    tags=["reactance", "capacitive reactance", "inductive reactance", "impedance", "xc", "xl", "ohms at frequency"],
    constraints=[Constraint.exactly(1, ["c", "l"])],
    golden=[
        Golden({"f": "1 kHz", "c": "1 uF"}, {"reactance": 159.15494309189535, "signed_reactance": -159.15494309189535,
                                            "component": "capacitor"},
               source="hand: X_C = 1/(2*pi*1000*1e-6) = 1/6.2831853e-3 = 159.1549 ohm", kind="hand"),
        Golden({"f": "1 kHz", "l": "10 mH"}, {"reactance": 62.83185307179586, "component": "inductor"},
               source="hand: X_L = 2*pi*1000*0.01 = 62.8319 ohm", kind="hand"),
        Golden({"f": "50 Hz", "c": "100 nF"}, {"reactance": 31830.988618379073},
               source="hand: X_C = 1/(2*pi*50*1e-7) = 31830.99 ohm", kind="hand"),
    ],
)
def reactance(f, c, l):
    if c is not None:
        x = 1.0 / (_TWO_PI * f * c)
        return {"reactance": x, "signed_reactance": -x, "component": "capacitor"}
    x = _TWO_PI * f * l
    return {"reactance": x, "signed_reactance": x, "component": "inductor"}


@calculator(
    id="impedance_rlc",
    title="Impedance of series or parallel R, L, C at a frequency (magnitude, phase)",
    description="Complex impedance of any combination of a resistor, an inductor and a capacitor, all in series "
                "or all in parallel, at one frequency. Omit the components that are absent.",
    inputs=[Input("topology", description="how the given components are connected",
                  choices={"series": "all in series", "parallel": "all in parallel"}),
            Input("f", "Hz", "frequency", gt=0, aliases=("frequency",)),
            Input("r", "ohm", "resistance (omit if absent)", optional=True, gt=0),
            Input("l", "H", "inductance (omit if absent)", optional=True, gt=0),
            Input("c", "F", "capacitance (omit if absent)", optional=True, gt=0)],
    outputs=[Output("magnitude", "ohm", "impedance magnitude |Z|"),
             Output("phase", "deg", "impedance angle (positive = inductive, negative = capacitive)"),
             Output("resistance", "ohm", "real part of Z"),
             Output("reactance", "ohm", "imaginary part of Z"),
             Output("power_factor", "1", "cos(phase) of a load with this impedance")],
    formula=["Z_R = R, Z_L = j 2 pi f L, Z_C = 1/(j 2 pi f C)", "series: Z = sum(Z_k)",
             "parallel: 1/Z = sum(1/Z_k)"],
    assumptions=["ideal components", "sinusoidal steady state"],
    citations=[R.PHASOR_Z],
    confidence="high",
    tags=["impedance", "rlc", "phase angle", "complex impedance", "series rlc", "parallel rlc", "z"],
    constraints=[Constraint("at least one of r, l, c", lambda v: any(v[k] is not None for k in ("r", "l", "c")),
                            fix="give at least one component")],
    golden=[
        Golden({"topology": "series", "f": "1 kHz", "r": "10 ohm", "l": "10 mH", "c": "1 uF"},
               {"magnitude": 96.84078516317487, "phase": -84.07294186830961, "resistance": 10.0,
                "reactance": -96.32309002009949},
               source="hand: X = 62.83185 - 159.15494 = -96.32309 ohm; |Z| = sqrt(10^2 + 96.32309^2) = 96.8408 "
                      "ohm; phase = atan(-96.32309/10) = -84.073 deg", kind="hand"),
        Golden({"topology": "parallel", "f": "1591.5494309 Hz", "r": "100 ohm", "c": "1 uF"},
               {"magnitude": 70.71067811865476, "phase": -45.0, "resistance": 50.0, "reactance": -50.0},
               rel_tol=1e-8,
               source="hand: w = 1e4 rad/s; Y = 1/100 + j*1e4*1e-6 = 0.01 + j0.01; Z = 50 - j50 ohm; |Z| = 70.711; "
                      "phase -45 deg", kind="hand"),
        Golden({"topology": "parallel", "f": "1591.5494309189535 Hz", "l": "10 mH", "c": "1 uF"},
               raises="RangeError", source="ideal parallel LC exactly at resonance has infinite impedance",
               kind="hand"),
    ],
)
def impedance_rlc(topology, f, r, l, c):
    w = _TWO_PI * f
    zs = [complex(r, 0) if r is not None else None, complex(0, w * l) if l is not None else None,
          complex(0, -1.0 / (w * c)) if c is not None else None]
    zs = [z for z in zs if z is not None]
    warn = []
    if topology == "series":
        z = sum(zs)
    else:
        y = sum(1.0 / zk for zk in zs)
        if abs(y) <= 1e-12 * max(abs(1.0 / zk) for zk in zs):
            raise RangeError("parallel L and C are exactly at resonance with no resistance: the impedance is "
                             "infinite", fix="add the parallel resistance (losses), or move off resonance")
        z = 1.0 / y
    scale = max(abs(zk) for zk in zs)
    if abs(z) <= 1e-12 * scale:
        warn.append("the impedance is (numerically) zero: series L and C at resonance with no resistance")
        ph = 0.0
    else:
        ph = math.degrees(cmath.phase(z))
    return {"magnitude": abs(z), "phase": ph, "resistance": z.real, "reactance": z.imag,
            "power_factor": math.cos(math.radians(ph)), "_warnings": warn}


@calculator(
    id="lc_resonance",
    title="LC resonant frequency (or the L or C for a target frequency)",
    description="Resonant frequency f0 = 1/(2 pi sqrt(L C)) of an LC tank or series LC circuit; give any two of "
                "L, C and f0 to get the third, plus the characteristic impedance sqrt(L/C).",
    inputs=[Input("l", "H", "inductance", optional=True, gt=0),
            Input("c", "F", "capacitance", optional=True, gt=0),
            Input("f0", "Hz", "resonant frequency", optional=True, gt=0)],
    outputs=[Output("l", "H", "inductance"), Output("c", "F", "capacitance"), Output("f0", "Hz", "resonant frequency"),
             Output("omega0", "rad/s", "resonant angular frequency"),
             Output("z0", "ohm", "characteristic impedance sqrt(L/C) (= reactance of L and C at f0)")],
    formula=["f0 = 1 / (2 pi sqrt(L C))", "C = 1/((2 pi f0)^2 L)", "L = 1/((2 pi f0)^2 C)", "Z0 = sqrt(L/C)"],
    assumptions=["ideal L and C (losses only damp the resonance; they do not move f0 to first order)"],
    citations=[R.BANDPASS_RLC],
    confidence="high",
    tags=["resonance", "lc tank", "resonant frequency", "tank circuit", "lc filter", "oscillator", "tuning"],
    constraints=[Constraint.exactly(2, ["l", "c", "f0"])],
    golden=[
        Golden({"l": "10 mH", "c": "1 uF"}, {"f0": 1591.5494309189535, "omega0": 10000.0, "z0": 100.0},
               source="hand: w0 = 1/sqrt(1e-8) = 1e4 rad/s; f0 = 1e4/(2 pi) = 1591.55 Hz; Z0 = sqrt(0.01/1e-6) = "
                      "100 ohm", kind="hand"),
        Golden({"l": "10 uH", "f0": "1 MHz"}, {"c": 2.5330295910584445e-9},
               source="hand: C = 1/((2 pi 1e6)^2 * 1e-5) = 1/(3.9478418e13*1e-5) = 2.5330 nF", kind="hand"),
    ],
)
def lc_resonance(l, c, f0):
    if f0 is None:
        f0 = 1.0 / (_TWO_PI * math.sqrt(l * c))
    elif c is None:
        c = 1.0 / ((_TWO_PI * f0) ** 2 * l)
    else:
        l = 1.0 / ((_TWO_PI * f0) ** 2 * c)
    return {"l": l, "c": c, "f0": f0, "omega0": _TWO_PI * f0, "z0": math.sqrt(l / c)}


# ------------------------------------------------------------------------------------------------------------
_PHASES = {"single": "single-phase (voltage across the load)",
           "three": "balanced three-phase (line-to-line voltage, line current)"}


@calculator(
    id="ac_power",
    title="AC power, single or three phase: P, Q, S, current and power factor",
    description="Real power P (W), reactive power Q (var) and apparent power S (VA) of a single-phase or balanced "
                "three-phase load from the RMS voltage, the power factor and one of: current, real power or "
                "apparent power. Answers 'how many amps does a 2 kW load draw at 230 V'.",
    inputs=[Input("phases", description="single or three phase", choices=_PHASES),
            Input("voltage", "V", "RMS voltage (three-phase: line-to-line)", gt=0),
            Input("pf", "1", "power factor cos(phi), 0..1", min=0, max=1),
            Input("pf_type", description="lagging (inductive: motors, transformers) or leading (capacitive)",
                  choices={"lagging": "current lags voltage (inductive)", "leading": "current leads (capacitive)"},
                  default="lagging", default_note="most loads (motors, transformers, magnetics) are inductive"),
            Input("current", "A", "RMS current (three-phase: line current)", optional=True, min=0),
            Input("p", "W", "real power", optional=True, min=0),
            Input("s", "VA", "apparent power", optional=True, min=0)],
    outputs=[Output("p", "W", "real power"), Output("q", "var", "reactive power (positive = lagging/inductive)"),
             Output("s", "VA", "apparent power"), Output("current", "A", "RMS (line) current"),
             Output("phase_angle", "deg", "angle by which the current lags the voltage (negative = leading)")],
    formula=["single: S = V I; three: S = sqrt(3) V_LL I_L", "P = S pf", "Q = S sin(acos(pf)) (sign: + lagging)"],
    assumptions=["sinusoidal voltage and current (pf = displacement power factor)",
                 "three-phase load balanced"],
    citations=[R.AC_POWER, R.THREE_PHASE],
    confidence="high",
    tags=["ac power", "real power", "reactive power", "apparent power", "power factor", "three phase", "kva",
          "kw", "var", "current draw", "amps"],
    constraints=[Constraint.exactly(1, ["current", "p", "s"])],
    golden=[
        Golden({"phases": "single", "voltage": "230 V", "current": "10 A", "pf": 0.8},
               {"s": 2300.0, "p": 1840.0, "q": 1380.0, "phase_angle": 36.86989764584401},
               source="hand: S = 230*10 = 2300 VA; P = 0.8*2300 = 1840 W; Q = 0.6*2300 = 1380 var; acos(0.8) = "
                      "36.87 deg", kind="hand"),
        Golden({"phases": "three", "voltage": "480 V", "current": "100 A", "pf": 0.8},
               {"s": 83138.4387633061, "p": 66510.75101064488, "q": 49883.06325798366},
               source="hand: S = sqrt(3)*480*100 = 83138.4 VA; P = 0.8*S = 66510.8 W; Q = 0.6*S = 49883.1 var",
               kind="hand"),
        Golden({"phases": "single", "voltage": "230 V", "p": "2 kW", "pf": 0.9},
               {"current": 9.66183574879227, "s": 2222.222222222222, "q": 968.644209675705},
               source="hand: S = 2000/0.9 = 2222.22 VA; I = 2222.22/230 = 9.6618 A; Q = 2222.22*sin(acos 0.9) = "
                      "2222.22*0.43589 = 968.64 var", kind="hand"),
        Golden({"phases": "single", "voltage": "230 V", "p": "2 kW", "pf": 0}, raises="RangeError",
               source="pf = 0 cannot deliver real power", kind="hand"),
    ],
)
def ac_power(phases, voltage, pf, pf_type, current, p, s):
    k = _SQRT3 if phases == "three" else 1.0
    if current is not None:
        s = k * voltage * current
    elif p is not None:
        if pf == 0:
            if p > 0:
                raise RangeError("a power factor of 0 cannot deliver real power", fix="give the current or the "
                                 "apparent power instead, or a power factor > 0")
            s = 0.0
        else:
            s = p / pf
    sin_phi = math.sqrt(max(0.0, 1.0 - pf * pf))
    sign = 1.0 if pf_type == "lagging" else -1.0
    return {"p": s * pf, "q": sign * s * sin_phi, "s": s, "current": s / (k * voltage),
            "phase_angle": sign * math.degrees(math.acos(pf))}


@calculator(
    id="power_factor_correction",
    title="Power-factor correction capacitor (kvar and capacitance)",
    description="Reactive power and capacitance needed to raise the power factor of a lagging load from pf_initial "
                "to pf_target, for single-phase or balanced three-phase supplies (per-phase capacitance for delta "
                "and for wye connected banks), with the line current before and after.",
    inputs=[Input("phases", description="single or three phase", choices=_PHASES),
            Input("p", "W", "real power of the load", gt=0),
            Input("pf_initial", "1", "present (lagging) power factor", gt=0, max=1),
            Input("pf_target", "1", "wanted power factor (lagging or unity)", gt=0, max=1),
            Input("voltage", "V", "RMS voltage (three-phase: line-to-line)", gt=0),
            Input("frequency", "Hz", "supply frequency", gt=0)],
    outputs=[Output("q_capacitor", "var", "reactive power the capacitors must supply"),
             Output("capacitance", "F", "single-phase: total C; three-phase: C per phase of a DELTA bank"),
             Output("capacitance_wye", "F", "three-phase: C per phase of a WYE bank (single-phase: same as "
                                            "capacitance)"),
             Output("current_initial", "A", "line current before correction"),
             Output("current_final", "A", "line current after correction"),
             Output("s_final", "VA", "apparent power after correction")],
    formula=["Q_c = P (tan(acos(pf_1)) - tan(acos(pf_2)))", "single: C = Q_c / (2 pi f V^2)",
             "three-phase delta: C = Q_c / (3 * 2 pi f V_LL^2); wye: C = Q_c / (2 pi f V_LL^2)",
             "I = P / (k V pf), k = 1 or sqrt(3)"],
    assumptions=["sinusoidal supply, lagging load with constant real power", "ideal capacitors",
                 "three-phase load and bank balanced"],
    citations=[R.AC_POWER, R.THREE_PHASE],
    confidence="high",
    tags=["power factor correction", "pfc capacitor", "kvar", "capacitor bank", "reactive power", "motor"],
    constraints=[Constraint("pf_target > pf_initial", lambda v: v["pf_target"] > v["pf_initial"],
                            fix="the target power factor must be higher than the present one")],
    golden=[
        Golden({"phases": "single", "p": "10 kW", "pf_initial": 0.7, "pf_target": 0.95, "voltage": "230 V",
                "frequency": "50 Hz"},
               {"q_capacitor": 6915.199560415442, "capacitance": 4.1610139603289956e-4,
                "current_initial": 62.11180124223603, "current_final": 45.766590389016024},
               source="hand: tan(acos 0.7) = 1.020204, tan(acos 0.95) = 0.328684; Qc = 1e4*0.691520 = 6915.2 var; "
                      "C = 6915.2/(2 pi 50 * 230^2) = 6915.2/1.6619e7 = 416.10 uF; I = 1e4/(230*0.7) = 62.112 A -> "
                      "1e4/(230*0.95) = 45.767 A", kind="hand"),
        Golden({"phases": "three", "p": "100 kW", "pf_initial": 0.8, "pf_target": 0.95, "voltage": "400 V",
                "frequency": "50 Hz"},
               {"q_capacitor": 42131.58948211368, "capacitance": 2.793937802665375e-4,
                "capacitance_wye": 8.381813407996123e-4, "current_initial": 180.42195912175805},
               source="hand: Qc = 1e5*(0.75 - 0.328684) = 42131.6 var; delta C = 42131.6/(3*314.159*400^2) = "
                      "279.39 uF; wye C = 42131.6/(314.159*160000) = 838.18 uF; I = 1e5/(sqrt(3)*400*0.8) = 180.42 A",
               kind="hand"),
    ],
)
def power_factor_correction(phases, p, pf_initial, pf_target, voltage, frequency):
    def tanphi(pf):
        return math.sqrt(max(0.0, 1.0 - pf * pf)) / pf
    qc = p * (tanphi(pf_initial) - tanphi(pf_target))
    w = _TWO_PI * frequency
    k = _SQRT3 if phases == "three" else 1.0
    if phases == "three":
        c, cw = qc / (3 * w * voltage ** 2), qc / (w * voltage ** 2)
    else:
        c = cw = qc / (w * voltage ** 2)
    return {"q_capacitor": qc, "capacitance": c, "capacitance_wye": cw,
            "current_initial": p / (k * voltage * pf_initial), "current_final": p / (k * voltage * pf_target),
            "s_final": p / pf_target}


# ------------------------------------------------------------------------------------------------------------
_WAVES = {
    "sine": "sinusoid of amplitude +/-peak",
    "square": "symmetric square wave +/-peak (50 % duty)",
    "triangle": "symmetric triangle wave +/-peak",
    "sawtooth": "sawtooth (ramp) +/-peak",
    "half_wave_rectified_sine": "half-wave rectified sine, 0 .. peak",
    "full_wave_rectified_sine": "full-wave rectified sine, 0 .. peak",
    "pwm": "unipolar rectangular pulse train 0 .. peak with duty cycle D",
}


def _wave(waveform: str, pk: float, duty: float | None) -> dict:
    warn = []
    if waveform == "pwm":
        if duty is None:
            raise RangeError("waveform 'pwm' needs the duty cycle", fix="pass duty, e.g. '25 %'")
        d = duty / 100.0
        rms, mean, mabs = pk * math.sqrt(d), pk * d, pk * d
    else:
        if duty is not None:
            warn.append("duty is only used for the 'pwm' waveform; it was ignored")
        rms, mean, mabs = {
            "sine": (pk / math.sqrt(2), 0.0, 2 * pk / math.pi),
            "square": (pk, 0.0, pk),
            "triangle": (pk / math.sqrt(3), 0.0, pk / 2),
            "sawtooth": (pk / math.sqrt(3), 0.0, pk / 2),
            "half_wave_rectified_sine": (pk / 2, pk / math.pi, pk / math.pi),
            "full_wave_rectified_sine": (pk / math.sqrt(2), 2 * pk / math.pi, 2 * pk / math.pi),
        }[waveform]
    if rms == 0:
        raise RangeError("a 0 % duty cycle has no RMS value", fix="use a duty cycle above 0 %")
    return {"rms": rms, "mean": mean, "mean_rectified": mabs, "crest_factor": pk / rms,
            "form_factor": rms / mabs, "_warnings": warn}


_WAVE_FORMULA = ["sine: rms = Vp/sqrt(2), mean|v| = 2Vp/pi", "square: rms = Vp", "triangle, sawtooth: rms = Vp/sqrt(3), "
                 "mean|v| = Vp/2", "half-wave rectified: rms = Vp/2, mean = Vp/pi", "full-wave rectified: rms = "
                 "Vp/sqrt(2), mean = 2Vp/pi", "pwm 0..Vp: rms = Vp sqrt(D), mean = Vp D",
                 "crest factor = Vp/rms, form factor = rms/mean|v|"]
_WAVE_ASSUME = ["ideal waveform shapes (instant edges, no ringing)", "values are over a whole number of periods"]


@calculator(
    id="waveform_rms_voltage",
    title="RMS, average, crest and form factor of standard voltage waveforms",
    description="RMS value, DC average, rectified average, crest factor and form factor of a sine, square, "
                "triangle, sawtooth, half/full-wave rectified sine or unipolar PWM voltage from its peak value.",
    inputs=[Input("waveform", description="waveform shape", choices=_WAVES),
            Input("peak", "V", "peak voltage (amplitude)", gt=0),
            Input("duty", "%", "duty cycle (pwm only)", optional=True, gt=0, max=100)],
    outputs=[Output("rms", "V", "RMS voltage"), Output("mean", "V", "DC (average) value"),
             Output("mean_rectified", "V", "average of |v| (what an average-responding meter rectifies)"),
             Output("crest_factor", "1", "peak / RMS"), Output("form_factor", "1", "RMS / mean|v|")],
    formula=_WAVE_FORMULA,
    assumptions=_WAVE_ASSUME,
    citations=[R.RMS],
    confidence="high",
    tags=["rms", "average", "peak", "crest factor", "form factor", "waveform", "pwm", "square wave", "sine",
          "vrms", "true rms"],
    golden=[
        Golden({"waveform": "sine", "peak": "170 V"},
               {"rms": 120.20815280171307, "mean": 0.0, "mean_rectified": 108.22536130248884,
                "crest_factor": 1.4142135623730951, "form_factor": 1.1107207345395913}, abs_tol=1e-12,
               source="hand: 170/sqrt(2) = 120.208 V; 2*170/pi = 108.225 V; crest sqrt(2) = 1.41421; form "
                      "pi/(2 sqrt 2) = 1.11072", kind="hand"),
        Golden({"waveform": "pwm", "peak": "12 V", "duty": "25 %"},
               {"rms": 6.0, "mean": 3.0, "crest_factor": 2.0, "form_factor": 2.0},
               source="hand: rms = 12*sqrt(0.25) = 6 V; mean = 12*0.25 = 3 V; crest = 12/6 = 2; form = 6/3 = 2",
               kind="hand"),
        Golden({"waveform": "triangle", "peak": "1 V"},
               {"rms": 0.5773502691896258, "mean_rectified": 0.5, "form_factor": 1.1547005383792517},
               source="hand: 1/sqrt(3) = 0.57735 V; mean|v| = 0.5 V; form = 0.57735/0.5 = 1.1547", kind="hand"),
        Golden({"waveform": "half_wave_rectified_sine", "peak": "10 V"},
               {"rms": 5.0, "mean": 3.183098861837907}, source="hand: rms = 10/2 = 5 V; mean = 10/pi = 3.1831 V",
               kind="hand"),
    ],
)
def waveform_rms_voltage(waveform, peak, duty):
    return _wave(waveform, peak, duty)


@calculator(
    id="waveform_rms_current",
    title="RMS, average, crest and form factor of standard current waveforms",
    description="RMS value, DC average, rectified average, crest factor and form factor of a sine, square, "
                "triangle, sawtooth, half/full-wave rectified sine or unipolar PWM current from its peak value "
                "(for resistor/fuse heating use the RMS value).",
    inputs=[Input("waveform", description="waveform shape", choices=_WAVES),
            Input("peak", "A", "peak current (amplitude)", gt=0),
            Input("duty", "%", "duty cycle (pwm only)", optional=True, gt=0, max=100)],
    outputs=[Output("rms", "A", "RMS current"), Output("mean", "A", "DC (average) value"),
             Output("mean_rectified", "A", "average of |i|"),
             Output("crest_factor", "1", "peak / RMS"), Output("form_factor", "1", "RMS / mean|i|")],
    formula=_WAVE_FORMULA,
    assumptions=_WAVE_ASSUME,
    citations=[R.RMS],
    confidence="high",
    tags=["rms current", "average current", "peak current", "crest factor", "pwm current", "heating"],
    golden=[
        Golden({"waveform": "pwm", "peak": "2 A", "duty": "50 %"},
               {"rms": 1.4142135623730951, "mean": 1.0, "crest_factor": 1.4142135623730951},
               source="hand: rms = 2*sqrt(0.5) = 1.41421 A; mean = 2*0.5 = 1 A; crest = 2/1.41421 = 1.41421",
               kind="hand"),
        Golden({"waveform": "full_wave_rectified_sine", "peak": "10 A"},
               {"rms": 7.0710678118654755, "mean": 6.366197723675814},
               source="hand: rms = 10/sqrt(2) = 7.0711 A; mean = 20/pi = 6.3662 A", kind="hand"),
        Golden({"waveform": "pwm", "peak": "2 A"}, raises="RangeError", source="pwm without duty refused",
               kind="hand"),
    ],
)
def waveform_rms_current(waveform, peak, duty):
    return _wave(waveform, peak, duty)


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="transformer_ideal",
    title="Ideal transformer: secondary voltage, currents and turns ratio",
    description="Ideal (lossless, perfectly coupled) transformer: V_s = V_p N_s/N_p and I_p = I_s N_s/N_p. "
                "Optionally give the secondary load current or the load resistance.",
    inputs=[Input("v_primary", "V", "primary RMS voltage", min=0),
            Input("n_primary", "1", "primary turns (or the primary side of the ratio, e.g. 10 for 10:1)", gt=0),
            Input("n_secondary", "1", "secondary turns (or the secondary side of the ratio)", gt=0),
            Input("i_secondary", "A", "secondary load current (omit, or give r_load)", optional=True, min=0),
            Input("r_load", "ohm", "resistive load on the secondary (omit, or give i_secondary)", optional=True,
                  gt=0)],
    outputs=[Output("v_secondary", "V", "secondary RMS voltage"),
             Output("turns_ratio", "1", "N_p / N_s"),
             Output("i_secondary", "A", "secondary current (0 if no load given)"),
             Output("i_primary", "A", "primary current (0 if no load given)"),
             Output("apparent_power", "VA", "V_s * I_s")],
    formula=["V_s = V_p N_s / N_p", "I_s = V_s / R_load (if r_load given)", "I_p = I_s N_s / N_p",
             "S = V_s I_s"],
    assumptions=["ideal transformer: no losses, no magnetising current, no leakage inductance",
                 "sinusoidal RMS quantities"],
    citations=[R.TRANSFORMER],
    confidence="high",
    tags=["transformer", "turns ratio", "step down", "step up", "secondary voltage", "primary current"],
    constraints=[Constraint("at most one of i_secondary, r_load",
                            lambda v: v["i_secondary"] is None or v["r_load"] is None,
                            fix="give the load current OR the load resistance, not both")],
    golden=[
        Golden({"v_primary": "240 V", "n_primary": 10, "n_secondary": 1, "i_secondary": "5 A"},
               {"v_secondary": 24.0, "i_primary": 0.5, "turns_ratio": 10.0, "apparent_power": 120.0},
               source="hand: 240*1/10 = 24 V; I_p = 5*1/10 = 0.5 A; S = 24*5 = 120 VA", kind="hand"),
        Golden({"v_primary": "120 V", "n_primary": 1, "n_secondary": 4, "r_load": "960 ohm"},
               {"v_secondary": 480.0, "i_secondary": 0.5, "i_primary": 2.0, "apparent_power": 240.0},
               source="hand: V_s = 120*4 = 480 V; I_s = 480/960 = 0.5 A; I_p = 0.5*4 = 2 A; S = 240 VA",
               kind="hand"),
    ],
)
def transformer_ideal(v_primary, n_primary, n_secondary, i_secondary, r_load):
    vs = v_primary * n_secondary / n_primary
    i_s = i_secondary if i_secondary is not None else (vs / r_load if r_load is not None else 0.0)
    return {"v_secondary": vs, "turns_ratio": n_primary / n_secondary, "i_secondary": i_s,
            "i_primary": i_s * n_secondary / n_primary, "apparent_power": vs * i_s}


@calculator(
    id="transformer_impedance_reflection",
    title="Transformer impedance reflection / matching turns ratio",
    description="Resistance seen at the primary of an ideal transformer loaded on its secondary, "
                "R_p = R_load (N_p/N_s)^2, or the turns ratio that makes the load look like a wanted primary "
                "resistance (audio output transformers, RF matching, flyback reflected load).",
    inputs=[Input("r_load", "ohm", "resistance connected to the secondary", gt=0),
            Input("turns_ratio", "1", "N_p / N_s (give this OR r_primary)", optional=True, gt=0),
            Input("r_primary", "ohm", "wanted resistance seen at the primary (give this OR turns_ratio)",
                  optional=True, gt=0)],
    outputs=[Output("r_primary", "ohm", "resistance seen at the primary"),
             Output("turns_ratio", "1", "N_p / N_s")],
    formula=["R_p = R_load (N_p / N_s)^2", "N_p / N_s = sqrt(R_p / R_load)"],
    assumptions=["ideal transformer", "resistive load (the same holds for an impedance)"],
    citations=[R.TRANSFORMER],
    confidence="high",
    tags=["impedance matching", "reflected impedance", "transformer", "turns ratio", "audio transformer",
          "speaker matching"],
    constraints=[Constraint.exactly(1, ["turns_ratio", "r_primary"])],
    golden=[
        Golden({"r_load": "8 ohm", "turns_ratio": 10}, {"r_primary": 800.0},
               source="hand: 8*10^2 = 800 ohm", kind="hand"),
        Golden({"r_load": "8 ohm", "r_primary": "5 kohm"}, {"turns_ratio": 25.0},
               source="hand: sqrt(5000/8) = sqrt(625) = 25", kind="hand"),
    ],
)
def transformer_impedance_reflection(r_load, turns_ratio, r_primary):
    if turns_ratio is None:
        turns_ratio = math.sqrt(r_primary / r_load)
    return {"r_primary": r_load * turns_ratio ** 2, "turns_ratio": turns_ratio}
