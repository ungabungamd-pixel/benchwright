"""Single-degree-of-freedom (SDOF) free vibration: natural frequency, static deflection, viscous damping,
damping measures (log decrement, half-power bandwidth, Q, loss factor), free response, Coulomb damping,
linear springs and spring combinations."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, constants

from . import _refs as R

_TWO_PI = 2.0 * math.pi


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="sdof_natural_frequency",
    title="Spring-mass natural frequency f_n = (1/2 pi) sqrt(k/m) (give any two of m, k, f_n)",
    description="Undamped natural frequency of a mass on a spring (single degree of freedom). Give any two of "
                "mass, stiffness and natural frequency; the third is calculated. Also returns the period and the "
                "static deflection under gravity m g / k.",
    inputs=[Input("mass", "kg", "vibrating mass", optional=True, gt=0, aliases=("m",)),
            Input("stiffness", "N/m", "spring stiffness (e.g. '20 kN/m', '100 lbf/in')", optional=True, gt=0,
                  aliases=("k",)),
            Input("natural_frequency", "Hz", "undamped natural frequency", optional=True, gt=0,
                  aliases=("fn", "f_n"))],
    outputs=[Output("mass", "kg", "mass"), Output("stiffness", "N/m", "stiffness"),
             Output("natural_frequency", "Hz", "undamped natural frequency f_n"),
             Output("omega_n", "rad/s", "natural angular frequency sqrt(k/m)"),
             Output("period", "s", "natural period 1/f_n"),
             Output("static_deflection", "m", "static deflection under 1 g, m g / k")],
    formula=["omega_n = sqrt(k / m)", "f_n = omega_n / (2 pi)", "T = 1 / f_n", "delta_st = m g / k"],
    assumptions=["linear spring, massless (or spring mass << m; else add ~1/3 of the spring mass to m)",
                 "single degree of freedom", "no damping (damping lowers the frequency only slightly)"],
    citations=[R.C_SDOF, R.C_SDOF_HRW],
    confidence="high",
    constraints=[Constraint.exactly(2, ["mass", "stiffness", "natural_frequency"])],
    tags=["natural frequency", "resonance", "spring mass", "sdof", "vibration", "stiffness", "mass", "period",
          "resonant frequency", "eigenfrequency"],
    golden=[
        Golden({"mass": "1 kg", "stiffness": "4 N/m"},
               {"omega_n": 2.0, "natural_frequency": 0.3183098861837907, "period": 3.141592653589793,
                "static_deflection": 2.4516625}, rel_tol=1e-12,
               source="hand: omega = sqrt(4/1) = 2 rad/s; f = 2/(2 pi) = 0.318310 Hz; T = pi s; "
                      "delta = 9.80665/4 = 2.45166 m", kind="hand"),
        Golden({"stiffness": "100 kN/m", "natural_frequency": "10 Hz"}, {"mass": 25.330295910584443}, rel_tol=1e-12,
               source="hand: m = k/(2 pi f)^2 = 1e5/3947.842 = 25.3303 kg", kind="hand"),
    ],
)
def sdof_natural_frequency(mass, stiffness, natural_frequency):
    if natural_frequency is None:
        wn = math.sqrt(stiffness / mass)
    else:
        wn = _TWO_PI * natural_frequency
        if mass is None:
            mass = stiffness / (wn * wn)
        else:
            stiffness = mass * wn * wn
    fn = wn / _TWO_PI
    return {"mass": mass, "stiffness": stiffness, "natural_frequency": fn, "omega_n": wn, "period": 1.0 / fn,
            "static_deflection": mass * constants.G0 / stiffness}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="natural_frequency_from_static_deflection",
    title="Natural frequency from static deflection f_n = (1/2 pi) sqrt(g / delta_st), or inverse",
    description="For a mass resting on a linear spring/isolator, the natural frequency follows from the static "
                "sag alone: f_n = (1/2 pi) sqrt(g/delta_st) (1 inch of sag ~ 3.13 Hz, 1 mm ~ 15.8 Hz). Give the "
                "static deflection or the natural frequency.",
    inputs=[Input("static_deflection", "m", "static deflection (sag) of the spring under the supported weight",
                  optional=True, gt=0, aliases=("delta_st", "sag")),
            Input("natural_frequency", "Hz", "natural frequency", optional=True, gt=0, aliases=("fn",))],
    outputs=[Output("static_deflection", "m", "static deflection"),
             Output("natural_frequency", "Hz", "natural frequency"),
             Output("omega_n", "rad/s", "natural angular frequency")],
    formula=["omega_n = sqrt(g / delta_st)", "f_n = omega_n / (2 pi)", "delta_st = g / (2 pi f_n)^2"],
    assumptions=["linear spring", "vertical vibration under standard gravity g_n = 9.80665 m/s^2",
                 "the static and dynamic stiffness are equal (rubber mounts are often stiffer dynamically)"],
    citations=[R.C_SDOF],
    confidence="high",
    constraints=[Constraint.exactly(1, ["static_deflection", "natural_frequency"])],
    tags=["static deflection", "natural frequency", "isolator", "mount", "sag", "spring", "vibration isolation"],
    golden=[
        Golden({"static_deflection": "1 in"}, {"natural_frequency": 3.1272572722612297}, rel_tol=1e-12,
               source="hand: f = (1/2 pi) sqrt(9.80665/0.0254) = 0.159155*19.6491 = 3.12726 Hz", kind="hand"),
        Golden({"static_deflection": "1 mm"}, {"natural_frequency": 15.760880254336461}, rel_tol=1e-12,
               source="hand: f = (1/2 pi) sqrt(9806.65) = 99.0285/6.28319 = 15.7609 Hz", kind="hand"),
        Golden({"natural_frequency": "15.760880254336461 Hz"}, {"static_deflection": 0.001}, rel_tol=1e-12,
               source="hand: inverse of the previous case, delta = g/(2 pi f)^2 = 1 mm", kind="hand"),
    ],
)
def natural_frequency_from_static_deflection(static_deflection, natural_frequency):
    g = constants.G0
    if natural_frequency is None:
        wn = math.sqrt(g / static_deflection)
    else:
        wn = _TWO_PI * natural_frequency
        static_deflection = g / (wn * wn)
    return {"static_deflection": static_deflection, "natural_frequency": wn / _TWO_PI, "omega_n": wn}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="damped_sdof_parameters",
    title="Damped spring-mass system: damping ratio, critical damping, damped frequency, Q",
    description="Viscously damped single-DOF system m x'' + c x' + k x = 0. Give the damping coefficient c OR "
                "the damping ratio zeta; returns zeta, c, critical damping c_c, undamped and damped natural "
                "frequencies, Q factor, logarithmic decrement and the regime (under/critically/over-damped).",
    inputs=[Input("mass", "kg", "mass", gt=0, aliases=("m",)),
            Input("stiffness", "N/m", "spring stiffness", gt=0, aliases=("k",)),
            Input("damping_coefficient", "N*s/m", "viscous damping coefficient c", optional=True, min=0,
                  aliases=("c",)),
            Input("damping_ratio", "1", "damping ratio zeta = c / c_c", optional=True, min=0, max=100,
                  aliases=("zeta",))],
    outputs=[Output("damping_ratio", "1", "damping ratio zeta"),
             Output("damping_coefficient", "N*s/m", "damping coefficient c"),
             Output("critical_damping", "N*s/m", "critical damping coefficient 2 sqrt(k m)"),
             Output("omega_n", "rad/s", "undamped natural angular frequency"),
             Output("natural_frequency", "Hz", "undamped natural frequency"),
             Output("omega_d", "rad/s", "damped natural angular frequency (0 if zeta >= 1)"),
             Output("damped_frequency", "Hz", "damped natural frequency (0 if zeta >= 1)"),
             Output("q_factor", "1", "quality factor 1 / (2 zeta) (0 if zeta = 0 is replaced by a warning)"),
             Output("log_decrement", "1", "logarithmic decrement 2 pi zeta / sqrt(1 - zeta^2) (0 if zeta >= 1)"),
             Output("regime", "text", "undamped / underdamped / critically damped / overdamped")],
    formula=["omega_n = sqrt(k/m)", "c_c = 2 sqrt(k m) = 2 m omega_n", "zeta = c / c_c",
             "omega_d = omega_n sqrt(1 - zeta^2)", "Q = 1 / (2 zeta)", "delta = 2 pi zeta / sqrt(1 - zeta^2)"],
    assumptions=["linear viscous damping", "single degree of freedom"],
    citations=[R.C_DAMPED, R.C_LOGDEC, R.C_HALFPOWER],
    confidence="high",
    constraints=[Constraint.exactly(1, ["damping_coefficient", "damping_ratio"])],
    tags=["damping ratio", "critical damping", "damped natural frequency", "q factor", "damping", "sdof",
          "underdamped", "overdamped", "shock absorber", "damper"],
    golden=[
        Golden({"mass": "1 kg", "stiffness": "100 N/m", "damping_coefficient": "2 N*s/m"},
               {"damping_ratio": 0.1, "critical_damping": 20.0, "omega_n": 10.0, "omega_d": 9.9498743710662,
                "q_factor": 5.0, "log_decrement": 0.6314838833996552, "regime": "underdamped"}, rel_tol=1e-12,
               source="hand: c_c = 2 sqrt(100) = 20; zeta = 2/20 = 0.1; omega_d = 10 sqrt(0.99) = 9.949874 rad/s; "
                      "Q = 5; delta = 2 pi 0.1/sqrt(0.99) = 0.631484", kind="hand"),
        Golden({"mass": "2 kg", "stiffness": "200 N/m", "damping_ratio": 1},
               {"damping_coefficient": 40.0, "omega_d": 0.0, "regime": "critically damped"}, rel_tol=1e-12,
               source="hand: c = 2 sqrt(200*2) = 40 N*s/m at zeta = 1", kind="hand"),
    ],
)
def damped_sdof_parameters(mass, stiffness, damping_coefficient, damping_ratio):
    wn = math.sqrt(stiffness / mass)
    cc = 2.0 * math.sqrt(stiffness * mass)
    if damping_ratio is None:
        damping_ratio = damping_coefficient / cc
    else:
        damping_coefficient = damping_ratio * cc
    z = damping_ratio
    w = []
    if z == 0.0:
        regime = "undamped"
    elif z < 1.0:
        regime = "underdamped"
    elif z == 1.0:
        regime = "critically damped"
    else:
        regime = "overdamped"
    if z < 1.0:
        wd = wn * math.sqrt(1.0 - z * z)
        logdec = _TWO_PI * z / math.sqrt(1.0 - z * z)
    else:
        wd = 0.0
        logdec = 0.0
        w.append("zeta >= 1: no oscillation; omega_d and log_decrement are reported as 0")
    if z > 0:
        q = 1.0 / (2.0 * z)
    else:
        q = 0.0
        w.append("zeta = 0: Q is infinite (reported as 0)")
    return {"damping_ratio": z, "damping_coefficient": damping_coefficient, "critical_damping": cc, "omega_n": wn,
            "natural_frequency": wn / _TWO_PI, "omega_d": wd, "damped_frequency": wd / _TWO_PI, "q_factor": q,
            "log_decrement": logdec, "regime": regime, "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="logarithmic_decrement",
    title="Damping ratio from a free-decay record (logarithmic decrement)",
    description="Damping ratio of a lightly damped structure from a ring-down (tap test) measurement: the "
                "amplitude of one peak, the amplitude a number of cycles later, and that number of cycles. "
                "Use peak-to-peak or zero-to-peak consistently.",
    inputs=[Input("amplitude_first", "1", "amplitude of the first peak (any unit, bare number)", gt=0,
                  aliases=("x1",)),
            Input("amplitude_later", "1", "amplitude of the peak 'cycles' periods later (same unit)", gt=0,
                  aliases=("xn",)),
            Input("cycles", "1", "number of full cycles between the two peaks", integer=True, min=1, max=100000)],
    outputs=[Output("log_decrement", "1", "logarithmic decrement per cycle"),
             Output("damping_ratio", "1", "damping ratio zeta"),
             Output("q_factor", "1", "quality factor 1/(2 zeta)")],
    formula=["delta = ln(x_1 / x_(1+n)) / n", "zeta = delta / sqrt(4 pi^2 + delta^2)"],
    assumptions=["linear viscous damping", "free decay of a single dominant mode",
                 "amplitudes measured at the same phase of successive cycles"],
    citations=[R.C_LOGDEC],
    confidence="high",
    constraints=[Constraint("amplitude_later < amplitude_first",
                            lambda v: v["amplitude_later"] < v["amplitude_first"],
                            fix="the later amplitude must be smaller for a decaying response")],
    tags=["logarithmic decrement", "damping ratio", "ring down", "tap test", "free decay", "measure damping",
          "q factor"],
    golden=[
        Golden({"amplitude_first": 2, "amplitude_later": 1, "cycles": 1},
               {"log_decrement": 0.6931471805599453, "damping_ratio": 0.10965258099938507}, rel_tol=1e-12,
               source="hand: delta = ln 2 = 0.693147; zeta = 0.693147/sqrt(39.47842 + 0.480453) = 0.1096526",
               kind="hand"),
        Golden({"amplitude_first": 10, "amplitude_later": 5, "cycles": 5},
               {"log_decrement": 0.13862943611198905, "damping_ratio": 0.022058191697145988}, rel_tol=1e-12,
               source="hand: delta = ln(2)/5 = 0.1386294; zeta = 0.1386294/sqrt(39.47842 + 0.019218) = 0.0220582",
               kind="hand"),
    ],
)
def logarithmic_decrement(amplitude_first, amplitude_later, cycles):
    d = math.log(amplitude_first / amplitude_later) / cycles
    z = d / math.sqrt(4.0 * math.pi ** 2 + d * d)
    return {"log_decrement": d, "damping_ratio": z, "q_factor": 1.0 / (2.0 * z)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="half_power_bandwidth_damping",
    title="Damping ratio and Q from the half-power (-3 dB) bandwidth of a resonance peak",
    description="Damping of a resonance from a measured frequency response: the two frequencies where the "
                "response amplitude is 1/sqrt(2) of the peak (-3 dB) and the peak frequency. If the peak "
                "frequency is omitted the geometric mean sqrt(f1 f2) is used.",
    inputs=[Input("f_lower", "Hz", "lower half-power frequency", gt=0, aliases=("f1",)),
            Input("f_upper", "Hz", "upper half-power frequency", gt=0, aliases=("f2",)),
            Input("f_peak", "Hz", "resonance (peak) frequency", optional=True, gt=0, aliases=("fn",))],
    outputs=[Output("damping_ratio", "1", "damping ratio (f2 - f1) / (2 f_n)"),
             Output("q_factor", "1", "quality factor f_n / (f2 - f1)"),
             Output("bandwidth", "Hz", "half-power bandwidth f2 - f1"),
             Output("f_peak_used", "Hz", "resonance frequency used")],
    formula=["zeta ~= (f2 - f1) / (2 f_n)", "Q = f_n / (f2 - f1) = 1 / (2 zeta)"],
    assumptions=["light damping (zeta < ~0.1) so the peak is symmetric", "well-separated single mode",
                 "amplitude (not power) response; half-power points at peak / sqrt(2)"],
    citations=[R.C_HALFPOWER],
    confidence="high",
    accuracy="small-damping approximation; error grows above zeta ~ 0.1",
    constraints=[Constraint("f_upper > f_lower", lambda v: v["f_upper"] > v["f_lower"],
                            fix="f_upper must be the higher half-power frequency")],
    tags=["half power", "bandwidth", "-3 db", "q factor", "damping ratio", "resonance", "frequency response",
          "modal test"],
    golden=[
        Golden({"f_lower": "95 Hz", "f_upper": "105 Hz", "f_peak": "100 Hz"},
               {"damping_ratio": 0.05, "q_factor": 10.0, "bandwidth": 10.0}, rel_tol=1e-12,
               source="hand: zeta = 10/(2*100) = 0.05; Q = 100/10 = 10", kind="hand"),
        Golden({"f_lower": "95 Hz", "f_upper": "105 Hz"}, {"damping_ratio": 0.05006261743217589}, rel_tol=1e-12,
               source="hand: f_n = sqrt(95*105) = 99.87492 Hz; zeta = 10/(2*99.87492) = 0.0500626", kind="hand"),
    ],
)
def half_power_bandwidth_damping(f_lower, f_upper, f_peak):
    fn = f_peak if f_peak is not None else math.sqrt(f_lower * f_upper)
    bw = f_upper - f_lower
    z = bw / (2.0 * fn)
    w = []
    if not f_lower < fn < f_upper:
        w.append("the peak frequency is not between the half-power frequencies; check the data")
    if z > 0.1:
        w.append(f"zeta = {z:.3f} > 0.1: the half-power method is inaccurate for this much damping")
    return {"damping_ratio": z, "q_factor": fn / bw, "bandwidth": bw, "f_peak_used": fn, "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="damping_conversion",
    title="Convert damping measures: damping ratio, Q factor, loss factor, log decrement",
    description="Converts between the common damping measures of a lightly damped mode: damping ratio zeta "
                "(fraction of critical), quality factor Q, structural loss factor eta and logarithmic decrement "
                "delta. Give exactly one.",
    inputs=[Input("damping_ratio", "1", "damping ratio zeta (fraction of critical; '2 %' accepted)",
                  optional=True, gt=0, lt=1, aliases=("zeta",)),
            Input("q_factor", "1", "quality factor Q (amplification at resonance)", optional=True, gt=0.5,
                  aliases=("q",)),
            Input("loss_factor", "1", "loss factor eta", optional=True, gt=0, lt=2, aliases=("eta",)),
            Input("log_decrement", "1", "logarithmic decrement delta", optional=True, gt=0,
                  aliases=("delta",))],
    outputs=[Output("damping_ratio", "1", "damping ratio zeta"),
             Output("percent_critical", "%", "damping as percent of critical"),
             Output("q_factor", "1", "quality factor 1/(2 zeta)"), Output("loss_factor", "1", "loss factor 2 zeta"),
             Output("log_decrement", "1", "logarithmic decrement 2 pi zeta / sqrt(1 - zeta^2)")],
    formula=["Q = 1 / (2 zeta)", "eta = 2 zeta (at resonance)", "delta = 2 pi zeta / sqrt(1 - zeta^2)",
             "zeta = delta / sqrt(4 pi^2 + delta^2)"],
    assumptions=["single lightly damped mode; eta = 2 zeta holds at resonance (hysteretic vs viscous "
                 "equivalence)"],
    citations=[R.C_LOSSFACTOR, R.C_LOGDEC, R.C_HALFPOWER],
    confidence="high",
    constraints=[Constraint.exactly(1, ["damping_ratio", "q_factor", "loss_factor", "log_decrement"])],
    tags=["damping ratio", "q factor", "loss factor", "logarithmic decrement", "convert damping",
          "percent critical", "structural damping"],
    golden=[
        Golden({"damping_ratio": 0.05},
               {"q_factor": 10.0, "loss_factor": 0.1, "log_decrement": 0.31455270228880017,
                "percent_critical": 5.0}, rel_tol=1e-12,
               source="hand: Q = 1/0.1 = 10; eta = 0.1; delta = 2 pi 0.05/sqrt(0.9975) = 0.314553", kind="hand"),
        Golden({"q_factor": 50}, {"damping_ratio": 0.01, "loss_factor": 0.02, "log_decrement": 0.06283499490008854},
               rel_tol=1e-12, source="hand: zeta = 1/(2*50) = 0.01; eta = 0.02; delta = 2 pi 0.01/sqrt(0.9999) = "
                                     "0.0628350", kind="hand"),
        Golden({"log_decrement": 0.6931471805599453}, {"damping_ratio": 0.10965258099938507}, rel_tol=1e-12,
               source="hand: zeta = ln2/sqrt(4 pi^2 + ln2^2) = 0.1096526", kind="hand"),
    ],
)
def damping_conversion(damping_ratio, q_factor, loss_factor, log_decrement):
    if damping_ratio is not None:
        z = damping_ratio
    elif q_factor is not None:
        z = 1.0 / (2.0 * q_factor)
    elif loss_factor is not None:
        z = loss_factor / 2.0
    else:
        z = log_decrement / math.sqrt(4.0 * math.pi ** 2 + log_decrement ** 2)
    return {"damping_ratio": z, "percent_critical": 100.0 * z, "q_factor": 1.0 / (2.0 * z), "loss_factor": 2.0 * z,
            "log_decrement": _TWO_PI * z / math.sqrt(1.0 - z * z)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="free_vibration_response",
    title="Free vibration response x(t), v(t) of a damped spring-mass from initial conditions",
    description="Displacement and velocity at time t of a viscously damped single-DOF system released with "
                "initial displacement x0 and velocity v0 (any damping: undamped, under-, critically or over-"
                "damped).",
    inputs=[Input("mass", "kg", "mass", gt=0, aliases=("m",)),
            Input("stiffness", "N/m", "stiffness", gt=0, aliases=("k",)),
            Input("damping_ratio", "1", "damping ratio zeta", min=0, max=100, aliases=("zeta",)),
            Input("x0", "m", "initial displacement"), Input("v0", "m/s", "initial velocity"),
            Input("t", "s", "time after release", min=0, aliases=("time",))],
    outputs=[Output("x", "m", "displacement at t"), Output("v", "m/s", "velocity at t"),
             Output("envelope", "m", "amplitude envelope X exp(-zeta omega_n t) (underdamped; else |x|)"),
             Output("omega_n", "rad/s", "undamped natural angular frequency")],
    formula=["zeta < 1: x = e^(-zeta wn t) (x0 cos(wd t) + (v0 + zeta wn x0)/wd sin(wd t))",
             "zeta = 1: x = (x0 + (v0 + wn x0) t) e^(-wn t)",
             "zeta > 1: x = C1 e^(s1 t) + C2 e^(s2 t), s1,2 = wn (-zeta +/- sqrt(zeta^2 - 1))"],
    assumptions=["linear viscous damping", "no external force after release"],
    citations=[R.C_DAMPED],
    confidence="high",
    tags=["free vibration", "transient response", "initial conditions", "decay", "ring down", "x(t)",
          "damped oscillation"],
    golden=[
        Golden({"mass": "1 kg", "stiffness": "100 N/m", "damping_ratio": 0, "x0": "0.01 m", "v0": "0 m/s",
                "t": "0.15707963267948966 s"}, {"x": 0.0, "v": -0.1}, rel_tol=1e-9, abs_tol=1e-12,
               source="hand: undamped, wn = 10 rad/s, t = quarter period pi/20: x = 0.01 cos(pi/2) = 0; "
                      "v = -0.01*10*sin(pi/2) = -0.1 m/s", kind="hand"),
        Golden({"mass": "1 kg", "stiffness": "100 N/m", "damping_ratio": 0.1, "x0": "1 m", "v0": "0 m/s",
                "t": "0.3157419416998276 s"}, {"x": -0.7292476142876709}, rel_tol=1e-9,
               source="hand: wd = 9.949874; t = pi/wd = 0.3157419 s -> cos = -1, sin = 0: x = -exp(-0.1*10*"
                      "0.3157419) = -0.729248 m", kind="hand"),
        Golden({"mass": "1 kg", "stiffness": "100 N/m", "damping_ratio": 1, "x0": "1 m", "v0": "0 m/s",
                "t": "0.1 s"}, {"x": 0.7357588823428847, "v": -3.6787944117144233}, rel_tol=1e-12,
               source="hand: critical: x = (1 + 10*0.1) e^-1 = 0.735759 m; v = e^-1 (10 - 10*2) = -3.678794 m/s",
               kind="hand"),
        Golden({"mass": "1 kg", "stiffness": "100 N/m", "damping_ratio": 2, "x0": "1 m", "v0": "0 m/s",
                "t": "0.1 s"}, {"x": 0.8222634239018094, "v": -2.139091302602794}, rel_tol=1e-9,
               source="hand: s1,2 = 10(-2 +/- 1.732051) = -2.679492, -37.320508; C1 = 37.3205/34.641 = 1.0773503, "
                      "C2 = -0.0773503; x = 1.0773503 e^-0.2679492 - 0.0773503 e^-3.7320508 = 0.822263 m",
               kind="hand"),
    ],
)
def free_vibration_response(mass, stiffness, damping_ratio, x0, v0, t):
    wn = math.sqrt(stiffness / mass)
    z = damping_ratio
    if z < 1.0:
        wd = wn * math.sqrt(1.0 - z * z)
        a = x0
        b = (v0 + z * wn * x0) / wd
        e = math.exp(-z * wn * t)
        c, s = math.cos(wd * t), math.sin(wd * t)
        x = e * (a * c + b * s)
        v = e * (-z * wn * (a * c + b * s) + wd * (-a * s + b * c))
        env = math.hypot(a, b) * e
    elif z == 1.0:
        e = math.exp(-wn * t)
        b = v0 + wn * x0
        x = (x0 + b * t) * e
        v = b * e - wn * (x0 + b * t) * e
        env = abs(x)
    else:
        r = math.sqrt(z * z - 1.0)
        s1, s2 = wn * (-z + r), wn * (-z - r)
        c1 = (v0 - s2 * x0) / (s1 - s2)
        c2 = (s1 * x0 - v0) / (s1 - s2)
        x = c1 * math.exp(s1 * t) + c2 * math.exp(s2 * t)
        v = c1 * s1 * math.exp(s1 * t) + c2 * s2 * math.exp(s2 * t)
        env = abs(x)
    return {"x": x, "v": v, "envelope": env, "omega_n": wn}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="coulomb_damping_decay",
    title="Free vibration with dry (Coulomb) friction: amplitude loss per cycle and stop position",
    description="Spring-mass sliding on a dry surface (friction force F = mu N), released from rest at x0. The "
                "amplitude falls linearly by 4F/k per cycle; motion stops at the end of the half-cycle where the "
                "amplitude is within F/k of the spring's free position. Returns the number of half-cycles, the "
                "time to stop and the final rest position.",
    inputs=[Input("mass", "kg", "sliding mass", gt=0, aliases=("m",)),
            Input("stiffness", "N/m", "spring stiffness", gt=0, aliases=("k",)),
            Input("friction_force", "N", "kinetic friction force mu N", gt=0, aliases=("f",)),
            Input("x0", "m", "initial displacement from the free position (released from rest)", gt=0)],
    outputs=[Output("amplitude_loss_per_cycle", "m", "amplitude decrease per full cycle, 4 F / k"),
             Output("half_cycles", "1", "number of half-cycles before the mass stops", integer=True),
             Output("time_to_stop", "s", "time until the mass stops"),
             Output("final_position", "m", "rest position (signed, relative to the spring's free position)"),
             Output("dead_band", "m", "+/- F/k band in which the mass can rest")],
    formula=["each half-cycle: |x| decreases by 2 F / k; per cycle 4 F / k",
             "n = ceil((x0 - F/k) / (2 F/k)) half-cycles (0 if x0 <= F/k)",
             "x_final = (-1)^n (x0 - 2 n F/k)", "t_stop = n pi / omega_n, omega_n = sqrt(k/m)"],
    assumptions=["static and kinetic friction coefficients equal", "linear spring", "released from rest"],
    citations=[R.C_COULOMB],
    confidence="high",
    tags=["coulomb damping", "dry friction", "friction damping", "stick slip", "amplitude decay", "vibration"],
    golden=[
        Golden({"mass": "10 kg", "stiffness": "1000 N/m", "friction_force": "10 N", "x0": "0.105 m"},
               {"amplitude_loss_per_cycle": 0.04, "half_cycles": 5, "time_to_stop": 1.5707963267948966,
                "final_position": -0.005}, rel_tol=1e-9,
               source="hand: F/k = 0.01 m; 4F/k = 0.04 m; n = ceil((0.105 - 0.01)/0.02) = ceil(4.75) = 5; "
                      "x_final = -(0.105 - 0.1) = -0.005 m; wn = 10 rad/s, t = 5 pi/10 = 1.5708 s", kind="hand"),
        Golden({"mass": "1 kg", "stiffness": "100 N/m", "friction_force": "2 N", "x0": "0.01 m"},
               {"half_cycles": 0, "final_position": 0.01, "time_to_stop": 0.0}, rel_tol=1e-12,
               source="hand: F/k = 0.02 m > x0 = 0.01 m: friction holds the mass, n = 0", kind="hand"),
    ],
)
def coulomb_damping_decay(mass, stiffness, friction_force, x0):
    d = friction_force / stiffness
    if x0 <= d:
        n = 0
    else:
        n = int(math.ceil((x0 - d) / (2.0 * d) - 1e-12))
    xf = ((-1) ** n) * (x0 - 2.0 * n * d)
    wn = math.sqrt(stiffness / mass)
    return {"amplitude_loss_per_cycle": 4.0 * d, "half_cycles": n, "time_to_stop": n * math.pi / wn,
            "final_position": xf, "dead_band": d}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="linear_spring",
    title="Linear spring F = k x and stored energy (give any two of force, stiffness, deflection)",
    description="Hooke's law for a linear spring: give any two of force, stiffness and deflection; also returns "
                "the stored elastic energy k x^2 / 2. For a coil spring's stiffness from its geometry use the "
                "machine-elements domain.",
    inputs=[Input("force", "N", "spring force magnitude", optional=True, min=0, aliases=("f",)),
            Input("stiffness", "N/m", "spring rate (e.g. '5 N/mm', '20 lbf/in')", optional=True, gt=0,
                  aliases=("k", "rate")),
            Input("deflection", "m", "deflection from the free length (magnitude)", optional=True, min=0,
                  aliases=("x",))],
    outputs=[Output("force", "N", "spring force"), Output("stiffness", "N/m", "spring rate"),
             Output("deflection", "m", "deflection"), Output("energy", "J", "stored elastic energy k x^2 / 2")],
    formula=["F = k x", "U = k x^2 / 2 = F x / 2"],
    assumptions=["linear elastic spring within its rated deflection"],
    citations=[R.C_SPRING_PE],
    confidence="high",
    constraints=[Constraint.exactly(2, ["force", "stiffness", "deflection"])],
    tags=["spring", "hooke", "spring rate", "stiffness", "deflection", "spring energy", "elastic energy"],
    golden=[
        Golden({"stiffness": "200 N/m", "deflection": "0.05 m"}, {"force": 10.0, "energy": 0.25}, rel_tol=1e-12,
               source="hand: F = 200*0.05 = 10 N; U = 0.5*200*0.0025 = 0.25 J", kind="hand"),
        Golden({"force": "50 N", "deflection": "10 mm"}, {"stiffness": 5000.0, "energy": 0.25}, rel_tol=1e-12,
               source="hand: k = 50/0.01 = 5000 N/m; U = 0.5*50*0.01 = 0.25 J", kind="hand"),
    ],
)
def linear_spring(force, stiffness, deflection):
    if force is None:
        force = stiffness * deflection
    elif deflection is None:
        deflection = force / stiffness
    else:
        if deflection == 0.0:
            raise ZeroDivisionError
        stiffness = force / deflection
        if stiffness <= 0.0:
            raise RangeError("zero force at non-zero deflection implies zero stiffness", fix="check the inputs",
                             field="force")
    return {"force": force, "stiffness": stiffness, "deflection": deflection,
            "energy": 0.5 * force * deflection}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="spring_combination",
    title="Equivalent stiffness of springs in series or in parallel",
    description="Equivalent spring constant of several springs (or any elastic elements: mounts, beams, "
                "bolted joints) combined in parallel (same deflection, k = sum k_i) or in series (same force, "
                "1/k = sum 1/k_i).",
    inputs=[Input("stiffnesses", "N/m", "list of spring rates", many=True, min_items=1, max_items=1000, gt=0,
                  aliases=("k",)),
            Input("arrangement", description="how the springs are combined",
                  choices={"parallel": "side by side, same deflection", "series": "end to end, same force"})],
    outputs=[Output("equivalent_stiffness", "N/m", "equivalent spring rate")],
    formula=["parallel: k_eq = sum k_i", "series: 1/k_eq = sum 1/k_i"],
    assumptions=["linear springs", "parallel springs deflect equally (rigid connecting bar, load at the "
                 "stiffness centre)"],
    citations=[R.C_SPRINGS],
    confidence="high",
    tags=["springs in series", "springs in parallel", "equivalent stiffness", "spring rate", "combination",
          "isolator mounts"],
    golden=[
        Golden({"stiffnesses": ["100 N/m", "100 N/m"], "arrangement": "series"}, {"equivalent_stiffness": 50.0},
               rel_tol=1e-12, source="hand: 1/(1/100 + 1/100) = 50 N/m", kind="hand"),
        Golden({"stiffnesses": ["100 N/m", "200 N/m", "300 N/m"], "arrangement": "parallel"},
               {"equivalent_stiffness": 600.0}, rel_tol=1e-12, source="hand: 100 + 200 + 300 = 600 N/m",
               kind="hand"),
        Golden({"stiffnesses": ["100 N/m", "200 N/m", "300 N/m"], "arrangement": "series"},
               {"equivalent_stiffness": 54.54545454545455}, rel_tol=1e-12,
               source="hand: 1/(0.01 + 0.005 + 0.0033333) = 54.5455 N/m", kind="hand"),
    ],
)
def spring_combination(stiffnesses, arrangement):
    if arrangement == "parallel":
        k = sum(stiffnesses)
    else:
        k = 1.0 / sum(1.0 / x for x in stiffnesses)
    return {"equivalent_stiffness": k}
