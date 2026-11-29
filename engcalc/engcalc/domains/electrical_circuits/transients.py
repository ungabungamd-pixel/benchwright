"""Transients: RC and RL first-order step/natural responses, RLC second-order parameters and the series-RLC
step response, 555 timer astable/monostable timing."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator

from . import _refs as R

_LN2 = math.log(2.0)
_LN3 = math.log(3.0)


def _first_order_time(x0: float, xf: float, xt: float, tau: float, what: str) -> float:
    """Time for x(t) = xf + (x0 - xf) e^(-t/tau) to reach xt."""
    if math.isclose(xt, x0, rel_tol=1e-12, abs_tol=1e-15):
        return 0.0
    lo, hi = min(x0, xf), max(x0, xf)
    if not lo < xt < hi:
        raise RangeError(f"the target {what} {xt:g} is not between the initial value {x0:g} and the final value "
                         f"{xf:g}; it is never reached (an exponential approaches the final value without "
                         "reaching it)", fix=f"choose a target strictly between the initial and final {what}")
    return tau * math.log((x0 - xf) / (xt - xf))


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="rc_transient",
    title="RC charge / discharge: capacitor voltage at time t, or time to reach a voltage",
    description="First-order RC step or natural response: the capacitor voltage moves exponentially from "
                "v_initial toward v_final (the source voltage behind R; 0 V for a discharge) with tau = R*C. "
                "Give t to get the voltage, or v_target to get the time.",
    inputs=[Input("r", "ohm", "series resistance (Thevenin resistance seen by the capacitor)", gt=0),
            Input("c", "F", "capacitance", gt=0),
            Input("v_final", "V", "voltage the capacitor heads to: source voltage when charging, 0 V when "
                                  "discharging"),
            Input("v_initial", "V", "capacitor voltage at t = 0", default="0 V",
                  default_note="capacitor initially discharged"),
            Input("t", "s", "time after the switching instant", optional=True, min=0),
            Input("v_target", "V", "capacitor voltage whose time of arrival is wanted", optional=True)],
    outputs=[Output("v_c", "V", "capacitor voltage at time t"),
             Output("t", "s", "time (given, or the time to reach v_target)"),
             Output("i", "A", "current into the capacitor at time t"),
             Output("tau", "s", "time constant R*C"),
             Output("t_99pct", "s", "time to complete 99 % of the change, tau*ln(100)")],
    formula=["tau = R C", "v(t) = V_f + (V_0 - V_f) e^(-t/tau)", "t = tau ln((V_0 - V_f)/(v - V_f))",
             "i(t) = (V_f - v(t)) / R"],
    assumptions=["ideal capacitor and resistor", "step change at t = 0 (constant source afterwards)"],
    citations=[R.FIRST_ORDER],
    confidence="high",
    tags=["rc", "time constant", "charging", "discharging", "capacitor voltage", "tau", "exponential",
          "delay", "bleeder", "how long to charge"],
    constraints=[Constraint.exactly(1, ["t", "v_target"])],
    golden=[
        Golden({"r": "1 kohm", "c": "1 uF", "v_final": "10 V", "t": "1 ms"},
               {"v_c": 6.321205588285577, "i": 3.678794411714423e-3, "tau": 1e-3},
               source="hand: tau = 1000*1e-6 = 1 ms; v = 10*(1 - e^-1) = 6.3212 V; i = 10/1000*e^-1 = 3.6788 mA",
               kind="hand"),
        Golden({"r": "1 kohm", "c": "1 uF", "v_final": "10 V", "v_target": "5 V"},
               {"t": 6.931471805599453e-4},
               source="hand: t = 1e-3*ln(10/5) = 1e-3*0.693147 = 0.693147 ms", kind="hand"),
        Golden({"r": "10 kohm", "c": "100 nF", "v_final": "0 V", "v_initial": "5 V", "t": "2 ms"},
               {"v_c": 0.6766764161830634, "i": -6.766764161830634e-5},
               source="hand: tau = 1 ms; v = 5*e^-2 = 5*0.135335 = 0.67668 V; i = -0.67668/1e4 A", kind="hand"),
        Golden({"r": "1 kohm", "c": "1 uF", "v_final": "10 V", "v_target": "12 V"}, raises="RangeError",
               source="12 V is beyond the final value -> never reached", kind="hand"),
    ],
)
def rc_transient(r, c, v_final, v_initial, t, v_target):
    tau = r * c
    if t is None:
        t = _first_order_time(v_initial, v_final, v_target, tau, "voltage")
    v = v_final + (v_initial - v_final) * math.exp(-t / tau)
    return {"v_c": v, "t": t, "i": (v_final - v) / r, "tau": tau, "t_99pct": tau * math.log(100.0)}


@calculator(
    id="rl_transient",
    title="RL current rise / decay: inductor current at time t, or time to reach a current",
    description="First-order RL step or natural response: a voltage v_source is applied through resistance R at "
                "t = 0 (0 V for a decay); the inductor current moves exponentially from i_initial toward "
                "v_source/R with tau = L/R. Give t to get the current, or i_target to get the time.",
    inputs=[Input("r", "ohm", "total series resistance (source + winding + external)", gt=0),
            Input("l", "H", "inductance", gt=0),
            Input("v_source", "V", "voltage applied after t = 0 (0 V for a free decay)"),
            Input("i_initial", "A", "inductor current at t = 0", default="0 A",
                  default_note="inductor initially de-energised"),
            Input("t", "s", "time after the switching instant", optional=True, min=0),
            Input("i_target", "A", "current whose time of arrival is wanted", optional=True)],
    outputs=[Output("i", "A", "inductor current at time t"),
             Output("t", "s", "time (given, or the time to reach i_target)"),
             Output("v_l", "V", "inductor voltage at time t, v_source - i*R"),
             Output("tau", "s", "time constant L/R"),
             Output("i_final", "A", "final current v_source / R")],
    formula=["tau = L / R", "I_f = V / R", "i(t) = I_f + (I_0 - I_f) e^(-t/tau)", "v_L = V - i R"],
    assumptions=["linear inductor (no saturation)", "step change at t = 0"],
    citations=[R.FIRST_ORDER],
    confidence="high",
    tags=["rl", "inductor current", "time constant", "coil", "relay", "solenoid", "current rise", "decay"],
    constraints=[Constraint.exactly(1, ["t", "i_target"])],
    golden=[
        Golden({"r": "10 ohm", "l": "0.1 H", "v_source": "10 V", "t": "10 ms"},
               {"i": 0.6321205588285577, "v_l": 3.678794411714423, "tau": 0.01, "i_final": 1.0},
               source="hand: tau = 0.1/10 = 10 ms; i = 1*(1 - e^-1) = 0.63212 A; v_L = 10 - 6.3212 = 3.6788 V",
               kind="hand"),
        Golden({"r": "12 ohm", "l": "0.6 H", "v_source": "24 V", "t": "150 ms"}, {"i": 1.900425863264272},
               source="hand: tau = 0.05 s, t = 3 tau; i = 2*(1 - e^-3) = 2*0.950213 = 1.900426 A", kind="hand"),
        Golden({"r": "12 ohm", "l": "0.6 H", "v_source": "24 V", "i_target": "1 A"}, {"t": 0.034657359027997264},
               source="hand: t = 0.05*ln(2/(2 - 1)) = 0.05*0.693147 = 34.657 ms", kind="hand"),
    ],
)
def rl_transient(r, l, v_source, i_initial, t, i_target):
    tau = l / r
    i_f = v_source / r
    if t is None:
        t = _first_order_time(i_initial, i_f, i_target, tau, "current")
    i = i_f + (i_initial - i_f) * math.exp(-t / tau)
    return {"i": i, "t": t, "v_l": v_source - i * r, "tau": tau, "i_final": i_f}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="rlc_second_order",
    title="RLC circuit damping: natural frequency, damping ratio, Q, roots, critical R",
    description="Characteristic-equation parameters of a series or parallel RLC circuit: neper frequency alpha, "
                "resonant frequency w0, damping ratio, Q, damped frequency, the two roots, the response type "
                "(overdamped / critically damped / underdamped) and the resistance for critical damping.",
    inputs=[Input("topology", description="series (R, L, C in one loop) or parallel (R, L, C across one node "
                                          "pair)", choices={"series": "series RLC", "parallel": "parallel RLC"}),
            Input("r", "ohm", "resistance", gt=0),
            Input("l", "H", "inductance", gt=0),
            Input("c", "F", "capacitance", gt=0)],
    outputs=[Output("alpha", "1/s", "neper frequency: R/(2L) series, 1/(2RC) parallel"),
             Output("omega0", "rad/s", "undamped resonant angular frequency 1/sqrt(LC)"),
             Output("f0", "Hz", "resonant frequency w0/(2 pi)"),
             Output("zeta", "1", "damping ratio alpha/w0"),
             Output("q", "1", "quality factor w0/(2 alpha)"),
             Output("regime", "text", "overdamped, critically damped or underdamped"),
             Output("omega_d", "rad/s", "damped angular frequency sqrt(w0^2 - alpha^2) (0 unless underdamped)"),
             Output("s1", "1/s", "real part of root 1: -alpha + sqrt(alpha^2 - w0^2) (overdamped), else -alpha"),
             Output("s2", "1/s", "real part of root 2: -alpha - sqrt(alpha^2 - w0^2) (overdamped), else -alpha"),
             Output("bandwidth", "Hz", "half-power bandwidth f0/Q (= 2 alpha / (2 pi))"),
             Output("r_critical", "ohm", "resistance for critical damping: 2 sqrt(L/C) series, "
                                         "sqrt(L/C)/2 parallel")],
    formula=["w0 = 1/sqrt(L C)", "alpha = R/(2L) (series), 1/(2 R C) (parallel)", "zeta = alpha/w0, Q = 1/(2 zeta)",
             "s1,2 = -alpha +/- sqrt(alpha^2 - w0^2)", "w_d = sqrt(w0^2 - alpha^2)"],
    assumptions=["ideal lumped R, L, C", "critically damped is reported when alpha = w0 within 1e-9 relative"],
    citations=[R.SECOND_ORDER, R.SECOND_ORDER_EX, R.BANDPASS_RLC],
    confidence="high",
    tags=["rlc", "damping ratio", "resonance", "q factor", "overdamped", "underdamped", "critically damped",
          "natural frequency", "neper", "ringing"],
    golden=[
        Golden({"topology": "parallel", "r": "200 ohm", "l": "50 mH", "c": "0.2 uF"},
               {"alpha": 12500.0, "omega0": 10000.0, "s1": -5000.0, "s2": -20000.0, "regime": "overdamped",
                "r_critical": 250.0},
               source="hand (circuit of Nilsson & Riedel 11e Example 8.1): alpha = 1/(2*200*0.2e-6) = 12500 1/s; "
                      "w0 = 1/sqrt(0.05*0.2e-6) = 1e4 rad/s; s = -12500 +/- 7500 -> -5000, -20000; "
                      "R_crit = 0.5*sqrt(0.05/0.2e-6) = 0.5*500 = 250 ohm", kind="hand"),
        Golden({"topology": "parallel", "r": "312.5 ohm", "l": "50 mH", "c": "0.2 uF"},
               {"alpha": 8000.0, "omega_d": 6000.0, "regime": "underdamped", "s1": -8000.0},
               source="hand (Nilsson & Riedel 11e Example 8.1 part c): alpha = 1/(2*312.5*0.2e-6) = 8000; "
                      "w_d = sqrt(1e8 - 6.4e7) = 6000 rad/s; roots -8000 +/- j6000", kind="hand"),
        Golden({"topology": "series", "r": "10 ohm", "l": "10 mH", "c": "1 uF"},
               {"alpha": 500.0, "omega0": 10000.0, "zeta": 0.05, "q": 10.0, "f0": 1591.5494309189535,
                "bandwidth": 159.15494309189535, "omega_d": 9987.492177719089},
               source="hand: alpha = 10/(2*0.01) = 500; w0 = 1/sqrt(1e-8) = 1e4; zeta = 0.05; Q = 10; f0 = "
                      "1e4/(2 pi) = 1591.55 Hz; BW = 1591.55/10 = 159.155 Hz; w_d = sqrt(1e8 - 2.5e5) = 9987.49",
               kind="hand"),
    ],
)
def rlc_second_order(topology, r, l, c):
    w0 = 1.0 / math.sqrt(l * c)
    alpha = r / (2.0 * l) if topology == "series" else 1.0 / (2.0 * r * c)
    zeta = alpha / w0
    if math.isclose(alpha, w0, rel_tol=1e-9):
        regime, wd, s1, s2 = "critically damped", 0.0, -alpha, -alpha
    elif alpha > w0:
        d = math.sqrt(alpha * alpha - w0 * w0)
        regime, wd, s1, s2 = "overdamped", 0.0, -alpha + d, -alpha - d
    else:
        regime, wd, s1, s2 = "underdamped", math.sqrt(w0 * w0 - alpha * alpha), -alpha, -alpha
    rc = 2.0 * math.sqrt(l / c) if topology == "series" else 0.5 * math.sqrt(l / c)
    return {"alpha": alpha, "omega0": w0, "f0": w0 / (2 * math.pi), "zeta": zeta, "q": 1.0 / (2.0 * zeta),
            "regime": regime, "omega_d": wd, "s1": s1, "s2": s2, "bandwidth": 2 * alpha / (2 * math.pi),
            "r_critical": rc}


@calculator(
    id="rlc_series_step_response",
    title="Series RLC step response: capacitor voltage and current at time t",
    description="Series R-L-C loop switched onto a DC voltage at t = 0 with zero initial current and an "
                "uncharged capacitor: capacitor voltage, loop current and the damping regime at time t "
                "(overshoot and ringing of LC input filters, snubbers, power-on surges).",
    inputs=[Input("v_step", "V", "DC voltage applied at t = 0"),
            Input("r", "ohm", "total series resistance (0 for an ideal lossless loop)", min=0),
            Input("l", "H", "series inductance", gt=0),
            Input("c", "F", "capacitance", gt=0),
            Input("t", "s", "time after the step", min=0)],
    outputs=[Output("v_c", "V", "capacitor voltage at time t"),
             Output("i", "A", "loop current at time t"),
             Output("regime", "text", "overdamped, critically damped or underdamped"),
             Output("peak_overshoot", "%", "first-peak overshoot of v_c above v_step (0 unless underdamped)")],
    formula=["alpha = R/(2L), w0 = 1/sqrt(LC)",
             "underdamped: v = V[1 - e^(-alpha t)(cos(wd t) + (alpha/wd) sin(wd t))], i = V/(L wd) e^(-alpha t) "
             "sin(wd t)",
             "critical: v = V[1 - e^(-alpha t)(1 + alpha t)], i = (V/L) t e^(-alpha t)",
             "overdamped: v = V[1 + (s2 e^(s1 t) - s1 e^(s2 t))/(s1 - s2)], i = V (e^(s1 t) - e^(s2 t)) / "
             "(L (s1 - s2))", "overshoot = 100 exp(-pi zeta / sqrt(1 - zeta^2))"],
    assumptions=["ideal lumped elements", "zero initial inductor current and capacitor voltage",
                 "constant source voltage after t = 0"],
    citations=[R.SECOND_ORDER],
    confidence="high",
    tags=["rlc", "step response", "overshoot", "ringing", "lc filter", "inrush", "capacitor voltage",
          "damping", "transient"],
    golden=[
        Golden({"v_step": "5 V", "r": "0 ohm", "l": "1 mH", "c": "1 uF", "t": "99.34588266 us"},
               {"v_c": 10.0, "i": 0.0, "regime": "underdamped", "peak_overshoot": 100.0}, rel_tol=1e-8,
               abs_tol=1e-7,
               source="hand: lossless loop, v = V(1 - cos(w0 t)); w0 = 1/sqrt(1e-9) = 31622.78 rad/s; at t = "
                      "pi/w0 = 99.3459 us, v = 2V = 10 V, i = 0; overshoot 100 %", kind="hand"),
        Golden({"v_step": "1 V", "r": "2 ohm", "l": "1 H", "c": "1 F", "t": "1 s"},
               {"v_c": 0.26424111765711533, "i": 0.36787944117144233, "regime": "critically damped",
                "peak_overshoot": 0.0},
               source="hand: alpha = 1, w0 = 1 -> critical; v = 1 - e^-1*(1 + 1) = 1 - 0.735759 = 0.264241 V; "
                      "i = 1*1*e^-1 = 0.367879 A", kind="hand"),
        Golden({"v_step": "1 V", "r": "3 ohm", "l": "1 H", "c": "0.5 F", "t": "1 s"},
               {"v_c": 0.39957640089, "i": 0.23254415793, "regime": "overdamped"}, rel_tol=1e-9,
               source="hand: alpha = 1.5, w0^2 = 2 -> s1 = -1, s2 = -2; v = 1 - 2e^-1 + e^-2 = 1 - 0.7357589 + "
                      "0.1353353 = 0.3995764 V; i = (e^-1 - e^-2)/1 = 0.3678794 - 0.1353353 = 0.2325442 A",
               kind="hand"),
    ],
)
def rlc_series_step_response(v_step, r, l, c, t):
    w0 = 1.0 / math.sqrt(l * c)
    alpha = r / (2.0 * l)
    ov = 0.0
    if math.isclose(alpha, w0, rel_tol=1e-9):
        regime = "critically damped"
        e = math.exp(-alpha * t)
        v = v_step * (1 - e * (1 + alpha * t))
        i = v_step / l * t * e
    elif alpha > w0:
        regime = "overdamped"
        d = math.sqrt(alpha * alpha - w0 * w0)
        s1, s2 = -alpha + d, -alpha - d
        e1, e2 = math.exp(s1 * t), math.exp(s2 * t)
        v = v_step * (1 + (s2 * e1 - s1 * e2) / (s1 - s2))
        i = v_step * (e1 - e2) / (l * (s1 - s2))
    else:
        regime = "underdamped"
        wd = math.sqrt(w0 * w0 - alpha * alpha)
        e = math.exp(-alpha * t)
        v = v_step * (1 - e * (math.cos(wd * t) + alpha / wd * math.sin(wd * t)))
        i = v_step / (l * wd) * e * math.sin(wd * t)
        z = alpha / w0
        ov = 100.0 * math.exp(-math.pi * z / math.sqrt(1 - z * z))
    return {"v_c": v, "i": i, "regime": regime, "peak_overshoot": ov}


# ------------------------------------------------------------------------------------------------------------
_555_NOTE = ("The 1/3 and 2/3 Vcc trigger and threshold levels are those of the bipolar NA555/NE555/SA555/SE555 "
             "(TI SLFS022K Sec. 5.5: THRES 10 V and TRIG 5 V typical at Vcc = 15 V; NE555 THRES spread 8.8-11.2 V, "
             "so real timing can differ by several %). For CMOS variants (TLC555, LMC555, ...) check that part's "
             "datasheet levels.")


@calculator(
    id="timer_555_astable",
    title="555 timer astable oscillator: frequency, high/low times, duty cycle",
    description="Standard 555 astable circuit (RA from Vcc to DISCHARGE, RB from DISCHARGE to THRESHOLD/TRIGGER, "
                "C to ground): the capacitor charges through RA + RB and discharges through RB between 1/3 and 2/3 "
                "of Vcc.",
    inputs=[Input("ra", "ohm", "resistor RA (Vcc to the DISCHARGE pin)", gt=0),
            Input("rb", "ohm", "resistor RB (DISCHARGE to THRESHOLD/TRIGGER)", gt=0),
            Input("c", "F", "timing capacitor", gt=0)],
    outputs=[Output("frequency", "Hz", "oscillation frequency"), Output("period", "s", "period t_high + t_low"),
             Output("t_high", "s", "output-high time ln(2) (RA + RB) C"),
             Output("t_low", "s", "output-low time ln(2) RB C"),
             Output("duty_cycle", "%", "t_high / period (always above 50 % in this circuit)")],
    formula=["t_high = ln(2) (RA + RB) C  (datasheet: 0.693 (RA + RB) C)", "t_low = ln(2) RB C",
             "f = 1 / (ln(2) (RA + 2 RB) C)  (datasheet: 1.44 / ((RA + 2 RB) C))"],
    assumptions=["thresholds exactly 1/3 and 2/3 of Vcc", "ideal comparators and discharge switch, no "
                 "THRESHOLD/TRIGGER input current", "timing capacitor leakage negligible"],
    citations=[R.TIMER555_EQ, R.TIMER555_LEVELS, R.FIRST_ORDER],
    notes=[_555_NOTE, "Derivation: charging from Vcc/3 to 2Vcc/3 toward Vcc takes tau*ln((Vcc - Vcc/3)/(Vcc - "
                      "2Vcc/3)) = tau*ln(2)."],
    confidence="high",
    accuracy="ideal-timer formula; real parts deviate by the threshold tolerance and capacitor tolerance",
    tags=["555", "ne555", "timer", "astable", "oscillator", "blink", "frequency", "duty cycle", "square wave"],
    golden=[
        Golden({"ra": "1 kohm", "rb": "10 kohm", "c": "10 nF"},
               {"t_high": 7.624618986159398e-5, "t_low": 6.931471805599453e-5, "frequency": 6869.976385185541,
                "duty_cycle": 52.38095238095238},
               source="hand: t_high = 0.693147*11000*1e-8 = 76.246 us; t_low = 0.693147*1e4*1e-8 = 69.315 us; "
                      "f = 1/(0.693147*21000*1e-8) = 1/(145.5609 us) = 6869.98 Hz; duty = 11/21 = 52.381 %", kind="hand"),
        Golden({"ra": "10 kohm", "rb": "10 kohm", "c": "100 nF"},
               {"frequency": 480.8983469629878, "duty_cycle": 66.66666666666667},
               source="hand: f = 1/(ln2*30000*1e-7) = 1/2.0794415e-3 = 480.898 Hz (datasheet 1.44/(3e4*1e-7) = "
                      "480 Hz); duty = 2/3", kind="hand"),
        Golden({"ra": "5 kohm", "rb": "3 kohm", "c": "0.15 uF"},
               {"t_high": 8.316e-4, "t_low": 3.1185e-4, "frequency": 1.44 / (11e3 * 0.15e-6)}, rel_tol=2e-3,
               source="TI SLFS022K Sec. 6.3.2 Eq. 1, 2, 4 with the parts of Figure 6-6 Typical Astable Waveforms "
                      "(RA = 5 kohm, RB = 3 kohm, C = 0.15 uF): t_H = 0.693*8e3*0.15e-6 = 831.6 us, t_L = 0.693*3e3*0.15e-6 = 311.85 us, "
                      "f = 1.44/(11e3*0.15e-6) = 872.73 Hz (the datasheet's rounded 0.693 and 1.44 agree with ln 2 "
                      "to 0.2 %)", kind="hand"),
    ],
)
def timer_555_astable(ra, rb, c):
    th, tl = _LN2 * (ra + rb) * c, _LN2 * rb * c
    return {"frequency": 1.0 / (th + tl), "period": th + tl, "t_high": th, "t_low": tl,
            "duty_cycle": 100.0 * th / (th + tl)}


@calculator(
    id="timer_555_monostable",
    title="555 timer monostable (one-shot): output pulse width",
    description="Standard 555 monostable circuit (R from Vcc to DISCHARGE/THRESHOLD, C to ground): after a trigger "
                "the capacitor charges from 0 to 2/3 Vcc, giving a pulse of ln(3) R C (datasheet: 1.1 R C).",
    inputs=[Input("r", "ohm", "timing resistor", gt=0), Input("c", "F", "timing capacitor", gt=0)],
    outputs=[Output("pulse_width", "s", "output pulse width ln(3) R C")],
    formula=["t = ln(3) R C = 1.0986 R C  (datasheet: 1.1 R C)"],
    assumptions=["threshold exactly 2/3 Vcc", "capacitor fully discharged at the trigger", "trigger pulse "
                 "shorter than the output pulse"],
    citations=[R.TIMER555_EQ, R.TIMER555_LEVELS, R.FIRST_ORDER],
    notes=[_555_NOTE, "Derivation: charging from 0 to 2Vcc/3 toward Vcc takes tau*ln(Vcc/(Vcc/3)) = tau*ln(3)."],
    confidence="high",
    tags=["555", "ne555", "monostable", "one shot", "pulse width", "timer", "delay"],
    golden=[
        Golden({"r": "100 kohm", "c": "10 uF"}, {"pulse_width": 1.0986122886681098},
               source="hand: t = ln(3)*1e5*1e-5 = 1.0986 s", kind="hand"),
        Golden({"r": "10 kohm", "c": "100 nF"}, {"pulse_width": 1.0986122886681098e-3},
               source="hand: t = 1.0986123*1e4*1e-7 = 1.0986 ms", kind="hand"),
        Golden({"r": "9.1 kohm", "c": "0.01 uF"}, {"pulse_width": 1.1 * 9.1e3 * 0.01e-6}, rel_tol=2e-3,
               source="TI SLFS022K Sec. 6.3.1 datasheet formula t_w = 1.1 R_A C: 1.1*9.1e3*1e-8 = 100.1 us "
                      "(ln 3 = 1.0986 vs the datasheet's rounded 1.1: 0.13 %)",
               kind="hand"),
    ],
)
def timer_555_monostable(r, c):
    return {"pulse_width": _LN3 * r * c}
