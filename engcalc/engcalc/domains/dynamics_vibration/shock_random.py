"""Impact, shock and random vibration: mass striking a spring (impact factor), stopping force/deceleration,
drop-test shock pulses, SDOF shock response to rectangular and half-sine pulses, overall grms of an
acceleration PSD profile, and Miles' equation."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, constants

from . import _refs as R

_TWO_PI = 2.0 * math.pi


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="impact_on_spring",
    title="Mass dropped (or striking) onto a spring: max deflection, peak force, impact factor",
    description="Energy method for a mass hitting an elastic member (spring, bumper, beam, rubber stop): a mass "
                "dropped from height h onto it (vertical), or moving horizontally into it at speed v. Returns the "
                "maximum deflection and force, the static deflection and the impact factor (dynamic / static). "
                "h = 0 is a suddenly applied load (factor 2).",
    inputs=[Input("mass", "kg", "striking mass", gt=0, aliases=("m",)),
            Input("stiffness", "N/m", "stiffness of the struck member at the impact point", gt=0, aliases=("k",)),
            Input("drop_height", "m", "free-fall height above the spring before contact (vertical impact)",
                  optional=True, min=0, aliases=("h",)),
            Input("impact_speed", "m/s", "speed at contact", optional=True, min=0, aliases=("v",)),
            Input("direction", description="impact direction", default="vertical",
                  default_note="vertical = gravity keeps acting during the compression",
                  choices={"vertical": "falling mass (weight adds to the deflection)",
                           "horizontal": "horizontal impact (no gravity work)"}),
            ],
    outputs=[Output("max_deflection", "m", "maximum deflection of the spring"),
             Output("max_force", "N", "peak spring force k * delta_max"),
             Output("static_deflection", "m", "static deflection m g / k (vertical; 0 for horizontal)"),
             Output("impact_factor", "1", "delta_max / delta_st (vertical); 0 for horizontal"),
             Output("max_deceleration_g", "gn", "peak deceleration of the mass (k delta_max - m g)/m in g")],
    formula=["vertical: delta_max = delta_st + sqrt(delta_st^2 + 2 h_eq delta_st), delta_st = m g / k, "
             "h_eq = h or v^2 / (2 g)", "horizontal: delta_max = v sqrt(m / k)", "F_max = k delta_max",
             "impact factor = delta_max / delta_st"],
    assumptions=["struck member massless compared with the striking mass (upper bound on force)",
                 "no energy lost in the impact (conservative)", "linear elastic member"],
    citations=[R.C_IMPACT],
    confidence="high",
    constraints=[Constraint.exactly(1, ["drop_height", "impact_speed"]),
                 Constraint("drop_height only with direction = vertical",
                            lambda v: v["drop_height"] is None or v["direction"] == "vertical",
                            fix="for a horizontal impact give impact_speed")],
    tags=["impact", "drop", "impact factor", "dynamic load", "bumper", "spring", "shock", "falling mass",
          "suddenly applied load", "end stop"],
    golden=[
        Golden({"mass": "10 kg", "stiffness": "100 kN/m", "drop_height": "0.1 m"},
               {"static_deflection": 0.000980665, "max_deflection": 0.015019707126948155,
                "max_force": 1501.9707126948156, "impact_factor": 15.315838871529174}, rel_tol=1e-9,
               source="hand: d_st = 98.0665/1e5 = 9.80665e-4 m; d_max = 9.80665e-4 + sqrt(9.617e-7 + 2*0.1*9.80665e-4) "
                      "= 9.80665e-4 + 0.0140390 = 0.0150197 m; F = 1501.97 N; factor = 15.316", kind="hand"),
        Golden({"mass": "10 kg", "stiffness": "100 kN/m", "drop_height": "0 m"}, {"impact_factor": 2.0},
               rel_tol=1e-12, source="hand: h = 0: d_max = 2 d_st (suddenly applied load, Gere Sec. 2.8)",
               kind="hand"),
        Golden({"mass": "1 kg", "stiffness": "10 kN/m", "impact_speed": "2 m/s", "direction": "horizontal"},
               {"max_deflection": 0.02, "max_force": 200.0}, rel_tol=1e-12,
               source="hand: d = 2*sqrt(1/1e4) = 0.02 m; F = 1e4*0.02 = 200 N", kind="hand"),
    ],
)
def impact_on_spring(mass, stiffness, drop_height, impact_speed, direction):
    g = constants.G0
    if direction == "horizontal":
        d = impact_speed * math.sqrt(mass / stiffness)
        f = stiffness * d
        return {"max_deflection": d, "max_force": f, "static_deflection": 0.0, "impact_factor": 0.0,
                "max_deceleration_g": f / mass / g}
    h = drop_height if drop_height is not None else impact_speed ** 2 / (2.0 * g)
    dst = mass * g / stiffness
    d = dst + math.sqrt(dst * dst + 2.0 * h * dst)
    f = stiffness * d
    return {"max_deflection": d, "max_force": f, "static_deflection": dst, "impact_factor": d / dst,
            "max_deceleration_g": (f - mass * g) / mass / g}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="impact_stopping_force",
    title="Average deceleration and force to stop a moving mass in a distance or time",
    description="Average (constant) deceleration, force and g-load to stop a mass moving at speed v within a "
                "stopping distance (crush, cushion, brake travel) or a stopping time. Peak forces of real impacts "
                "are higher than the average (x pi/2 for a half-sine pulse).",
    inputs=[Input("mass", "kg", "moving mass", gt=0, aliases=("m",)),
            Input("speed", "m/s", "initial speed", gt=0, aliases=("v",)),
            Input("stopping_distance", "m", "distance travelled while stopping", optional=True, gt=0,
                  aliases=("distance", "crush")),
            Input("stopping_time", "s", "time taken to stop", optional=True, gt=0, aliases=("time",))],
    outputs=[Output("deceleration", "m/s^2", "average deceleration"),
             Output("deceleration_g", "gn", "average deceleration in g"),
             Output("average_force", "N", "average stopping force m a"),
             Output("stopping_distance", "m", "stopping distance"), Output("stopping_time", "s", "stopping time"),
             Output("kinetic_energy", "J", "energy absorbed m v^2 / 2")],
    formula=["a = v^2 / (2 d) = v / t", "d = v t / 2", "F = m a"],
    assumptions=["constant deceleration to rest", "rigid body"],
    citations=[R.C_SUVAT, R.C_NEWTON, R.C_IMPULSE],
    confidence="high",
    constraints=[Constraint.exactly(1, ["stopping_distance", "stopping_time"])],
    tags=["deceleration", "stopping force", "crash", "impact force", "g load", "cushion", "crumple", "stop",
          "drop test", "packaging"],
    golden=[
        Golden({"mass": "2 kg", "speed": "5 m/s", "stopping_distance": "10 mm"},
               {"deceleration": 1250.0, "average_force": 2500.0, "stopping_time": 0.004,
                "deceleration_g": 127.46452662224104, "kinetic_energy": 25.0}, rel_tol=1e-12,
               source="hand: a = 25/(2*0.01) = 1250 m/s^2 = 127.46 g; F = 2500 N; t = 2*0.01/5 = 0.004 s", kind="hand"),
        Golden({"mass": "1000 kg", "speed": "20 m/s", "stopping_time": "0.1 s"},
               {"deceleration": 200.0, "stopping_distance": 1.0, "average_force": 200000.0}, rel_tol=1e-12,
               source="hand: a = 20/0.1 = 200 m/s^2; d = 20*0.1/2 = 1 m; F = 2e5 N", kind="hand"),
    ],
)
def impact_stopping_force(mass, speed, stopping_distance, stopping_time):
    if stopping_distance is not None:
        a = speed * speed / (2.0 * stopping_distance)
        stopping_time = speed / a
    else:
        a = speed / stopping_time
        stopping_distance = 0.5 * speed * stopping_time
    return {"deceleration": a, "deceleration_g": a / constants.G0, "average_force": mass * a,
            "stopping_distance": stopping_distance, "stopping_time": stopping_time,
            "kinetic_energy": 0.5 * mass * speed * speed}


# ------------------------------------------------------------------------------------------------------------
_PULSE_PEAK = {"half_sine": math.pi / 2.0, "rectangular": 1.0, "terminal_peak_sawtooth": 2.0}


@calculator(
    id="drop_impact_shock",
    title="Drop test shock: impact velocity, velocity change and peak g for an assumed pulse",
    description="Shock pulse of a drop onto a hard surface: impact velocity from the drop height, velocity "
                "change including rebound (coefficient of restitution e), and the peak and average acceleration "
                "for a pulse of the given duration and shape (half-sine is the usual drop-test model).",
    inputs=[Input("drop_height", "m", "drop height", gt=0, aliases=("h",)),
            Input("pulse_duration", "s", "shock pulse duration (e.g. '2 ms' hard surface, '11 ms' cushioned)", gt=0,
                  aliases=("duration",)),
            Input("restitution", "1", "coefficient of restitution of the impact (0 = no rebound, 1 = elastic)",
                  min=0, max=1, aliases=("e",)),
            Input("pulse_shape", description="assumed pulse shape", default="half_sine",
                  default_note="half-sine is the standard drop/shock-test pulse model",
                  choices={"half_sine": "half-sine pulse: peak = (pi/2) * average",
                           "rectangular": "rectangular (constant) pulse: peak = average",
                           "terminal_peak_sawtooth": "terminal-peak sawtooth: peak = 2 * average"})],
    outputs=[Output("impact_speed", "m/s", "speed at impact sqrt(2 g h)"),
             Output("velocity_change", "m/s", "velocity change (1 + e) v"),
             Output("peak_acceleration", "m/s^2", "peak acceleration of the pulse"),
             Output("peak_acceleration_g", "gn", "peak acceleration in g"),
             Output("average_acceleration_g", "gn", "average acceleration over the pulse, dv / tau, in g")],
    formula=["v = sqrt(2 g h)", "dv = (1 + e) v", "half-sine: A_peak = pi dv / (2 tau)  (integral of "
             "A sin(pi t / tau) over tau = 2 A tau / pi)", "rectangular: A = dv / tau", "sawtooth: A = 2 dv / tau"],
    assumptions=["free fall without drag", "rigid body", "pulse shape and duration are assumptions/measurements "
                 "(the drop height alone does not fix the peak g)"],
    citations=[R.C_FREEFALL, R.C_RESTITUTION, R.C_SHOCK_HARRIS],
    confidence="high",
    tags=["drop test", "shock", "half sine", "peak g", "velocity change", "packaging", "impact", "drop shock",
          "electronics shock", "pulse"],
    golden=[
        Golden({"drop_height": "1 m", "pulse_duration": "2 ms", "restitution": 0},
               {"impact_speed": 4.428690551393267, "peak_acceleration": 3478.2854253199043,
                "peak_acceleration_g": 354.68640415635355, "average_acceleration_g": 225.80037787589373},
               rel_tol=1e-9,
               source="hand: v = sqrt(2*9.80665) = 4.42869 m/s; A = pi*4.42869/(2*0.002) = 3478.29 m/s^2 = 354.69 g; "
                      "average = 4.42869/0.002 = 2214.35 m/s^2 = 225.80 g", kind="hand"),
        Golden({"drop_height": "1 m", "pulse_duration": "2 ms", "restitution": 0.5},
               {"velocity_change": 6.6430358270899, "peak_acceleration_g": 532.0296062345302}, rel_tol=1e-9,
               source="hand: dv = 1.5*4.42869 = 6.64304 m/s; A = pi*6.64304/0.004 = 5217.43 m/s^2 = 532.03 g",
               kind="hand"),
    ],
)
def drop_impact_shock(drop_height, pulse_duration, restitution, pulse_shape):
    g = constants.G0
    v = math.sqrt(2.0 * g * drop_height)
    dv = (1.0 + restitution) * v
    avg = dv / pulse_duration
    peak = avg * _PULSE_PEAK[pulse_shape]
    return {"impact_speed": v, "velocity_change": dv, "peak_acceleration": peak, "peak_acceleration_g": peak / g,
            "average_acceleration_g": avg / g}


# ------------------------------------------------------------------------------------------------------------
def _half_sine_dlf(td_over_t: float) -> float:
    """Maximax response of an undamped SDOF to a half-sine pulse (in units of the static response)."""
    beta = 1.0 / (2.0 * td_over_t)   # pulse angular frequency / natural angular frequency
    if abs(beta - 1.0) < 1e-9:
        return math.pi / 2.0
    # residual (after-pulse) amplitude
    resid = 2.0 * beta * abs(math.cos(math.pi / (2.0 * beta))) / abs(1.0 - beta * beta)
    # maximum during the pulse: x(u) = (sin(u) - beta sin(u / beta)) / (1 - beta^2), u = omega_p t in [0, pi]
    def x(u):
        return (math.sin(u) - beta * math.sin(u / beta)) / (1.0 - beta * beta)
    n = 2000 + int(100 / beta) if beta < 1 else 2000   # >= 200 samples per natural period
    best_u, best = 0.0, 0.0
    for i in range(n + 1):
        u = math.pi * i / n
        val = abs(x(u))
        if val > best:
            best, best_u = val, u
    lo, hi = max(0.0, best_u - math.pi / n), min(math.pi, best_u + math.pi / n)
    phi = (math.sqrt(5.0) - 1.0) / 2.0
    for _ in range(80):
        a = hi - phi * (hi - lo)
        b = lo + phi * (hi - lo)
        if abs(x(a)) > abs(x(b)):
            hi = b
        else:
            lo = a
    best = max(best, abs(x(0.5 * (lo + hi))))
    return max(best, resid)


@calculator(
    id="shock_pulse_response",
    title="Shock response of a mounted item to a rectangular or half-sine pulse (amplification)",
    description="Peak response of an undamped single-DOF item (PCB, component, sensor on its mount) with natural "
                "frequency f_n to a base (or force) shock pulse of peak A and duration t_d: the shock amplification "
                "(maximax shock response spectrum value), peak response acceleration and maximum relative "
                "deflection. Example: '50 gn, 11 ms half-sine' on a 100 Hz bracket.",
    inputs=[Input("pulse_shape", description="input pulse shape",
                  choices={"half_sine": "half-sine acceleration pulse", "rectangular": "rectangular (step-on/off) pulse"}),
            Input("peak_acceleration", "m/s^2", "peak input acceleration (e.g. '50 gn')", gt=0, aliases=("a",)),
            Input("duration", "s", "pulse duration t_d (e.g. '11 ms')", gt=0, aliases=("td",)),
            Input("natural_frequency", "Hz", "natural frequency of the item on its mount", gt=0, aliases=("fn",))],
    outputs=[Output("amplification", "1", "shock amplification (maximax response / input peak)"),
             Output("duration_ratio", "1", "t_d / T_n = t_d f_n"),
             Output("peak_response_acceleration", "m/s^2", "peak absolute acceleration of the item"),
             Output("peak_response_g", "gn", "peak response acceleration in g"),
             Output("max_relative_deflection", "m", "maximum deflection of the mount, amplification A / omega_n^2")],
    formula=["rectangular: amplification = 2 sin(pi t_d / T) for t_d/T < 1/2, else 2",
             "half-sine (beta = T / (2 t_d)): during the pulse x/x_st = (sin(w t) - beta sin(w_n t)) / (1 - beta^2); "
             "residual amplitude 2 beta |cos(pi / (2 beta))| / |1 - beta^2|; amplification = maximum of both "
             "(pi/2 at t_d/T = 1/2)", "z_max = amplification * A / omega_n^2"],
    assumptions=["undamped linear SDOF (damping lowers the peak slightly: conservative)",
                 "ideal pulse shape", "item mass does not affect the input (rigid shaker / heavy base)"],
    citations=[R.C_SHOCK, R.C_SHOCK_HARRIS],
    confidence="high",
    tags=["shock response", "shock spectrum", "srs", "half sine", "drop shock", "dynamic load factor", "dlf",
          "pcb shock", "mil-std-810", "11 ms", "amplification"],
    golden=[
        Golden({"pulse_shape": "half_sine", "peak_acceleration": "50 gn", "duration": "5 ms",
                "natural_frequency": "100 Hz"},
               {"amplification": 1.5707963267948966, "duration_ratio": 0.5,
                "peak_response_g": 78.53981633974483}, rel_tol=1e-9,
               source="hand: t_d/T = 0.005*100 = 0.5 (beta = 1): x/x_st = (sin u - u cos u)/2 rises monotonically "
                      "to pi/2 at the end of the pulse with zero velocity -> amplification pi/2 = 1.5708; peak = 78.54 g",
               kind="hand"),
        Golden({"pulse_shape": "half_sine", "peak_acceleration": "10 gn", "duration": "2.5 ms",
                "natural_frequency": "100 Hz"}, {"amplification": 0.9428090415820635}, rel_tol=1e-8,
               source="hand: t_d/T = 0.25 -> beta = 2; residual = 2*2*cos(45 deg)/3 = 0.942809; maximum during the "
                      "pulse (2 sin(u/2) - sin u)/3 <= 2/3 -> amplification 0.942809", kind="hand"),
        Golden({"pulse_shape": "rectangular", "peak_acceleration": "10 gn", "duration": "10 ms",
                "natural_frequency": "100 Hz"}, {"amplification": 2.0}, rel_tol=1e-12,
               source="hand: t_d/T = 1 >= 0.5 -> amplification 2 (suddenly applied step)", kind="hand"),
        Golden({"pulse_shape": "rectangular", "peak_acceleration": "10 gn", "duration": "1 ms",
                "natural_frequency": "166.66666666666666 Hz"}, {"amplification": 1.0}, rel_tol=1e-9,
               source="hand: t_d/T = 1/6 -> 2 sin(pi/6) = 1.0", kind="hand"),
    ],
)
def shock_pulse_response(pulse_shape, peak_acceleration, duration, natural_frequency):
    r = duration * natural_frequency
    if r > 200.0:
        raise RangeError(f"pulse duration is {r:.4g} natural periods: the load is quasi-static",
                         fix="for t_d/T > 200 the amplification is ~1 (half-sine) or 2 (rectangular step); use the "
                             "static load, or check the units of duration and natural_frequency", field="duration")
    if pulse_shape == "rectangular":
        amp = 2.0 * math.sin(math.pi * r) if r < 0.5 else 2.0
    else:
        amp = _half_sine_dlf(r)
    wn = _TWO_PI * natural_frequency
    a = amp * peak_acceleration
    return {"amplification": amp, "duration_ratio": r, "peak_response_acceleration": a,
            "peak_response_g": a / constants.G0, "max_relative_deflection": a / (wn * wn)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="random_vibration_grms",
    title="Overall grms of a random-vibration acceleration PSD profile (log-log segments)",
    description="Overall r.m.s. acceleration (grms) of a random vibration test or environment profile given as "
                "breakpoints (frequency, PSD in g^2/Hz), integrating each segment as a straight line on log-log "
                "axes (constant dB/octave slope). Write g^2/Hz as 'gn^2/Hz' ('g' alone means gram).",
    inputs=[Input("frequencies", "Hz", "breakpoint frequencies in ascending order", many=True, min_items=2,
                  max_items=200, gt=0, aliases=("f",)),
            Input("psd", "gn^2/Hz", "acceleration PSD at each breakpoint (e.g. '0.04 gn^2/Hz')", many=True,
                  min_items=2, max_items=200, gt=0, aliases=("asd",))],
    outputs=[Output("grms", "gn", "overall r.m.s. acceleration"),
             Output("grms_si", "m/s^2", "overall r.m.s. acceleration in m/s^2"),
             Output("mean_square", "gn^2", "area under the PSD (g^2)"),
             Output("slopes_db_per_octave", "1", "slope of each segment in dB/octave", many=True)],
    formula=["slope exponent m = ln(P2/P1) / ln(f2/f1); dB/oct = 10 log10(P2/P1) / log2(f2/f1)",
             "segment area = P1 f1 / (m + 1) ((f2/f1)^(m+1) - 1)  (m != -1); = P1 f1 ln(f2/f1)  (m = -1)",
             "grms = sqrt(sum of areas)"],
    assumptions=["stationary Gaussian random vibration", "PSD varies linearly on log-log axes between breakpoints"],
    citations=[R.C_RANDOM, R.C_NAVMAT],
    confidence="high",
    constraints=[Constraint("frequencies and psd lists have equal length and ascending frequencies",
                            lambda v: len(v["frequencies"]) == len(v["psd"])
                            and all(b > a for a, b in zip(v["frequencies"], v["frequencies"][1:])),
                            fix="give one PSD value per frequency, frequencies strictly increasing")],
    tags=["random vibration", "grms", "psd", "asd", "g^2/hz", "vibration test", "navmat", "mil-std-810",
          "power spectral density", "overall level"],
    golden=[
        Golden({"frequencies": ["20 Hz", "80 Hz", "350 Hz", "2000 Hz"],
                "psd": ["0.010047545726 gn^2/Hz", "0.04 gn^2/Hz", "0.04 gn^2/Hz", "0.0070418706 gn^2/Hz"]},
               {"grms": 6.06, "slopes_db_per_octave": [3.0, 0.0, -3.0]}, rel_tol=1.5e-3, abs_tol=1e-6,
               source="NAVMAT P-9492 (1979) screening profile (+3 dB/oct 20-80 Hz, 0.04 g^2/Hz 80-350 Hz, -3 dB/oct "
                      "to 2000 Hz) is quoted as 6.06 grms", kind="published"),
        Golden({"frequencies": ["20 Hz", "2000 Hz"], "psd": ["0.04 gn^2/Hz", "0.04 gn^2/Hz"]},
               {"grms": 8.899438184514796, "mean_square": 79.2}, rel_tol=1e-9,
               source="hand: flat 0.04 g^2/Hz over 1980 Hz: grms = sqrt(79.2) = 8.89944 g", kind="hand"),
        Golden({"frequencies": ["100 Hz", "50 Hz"], "psd": ["0.01 gn^2/Hz", "0.01 gn^2/Hz"]}, raises="InputError",
               source="descending frequencies -> refused", kind="hand"),
    ],
)
def random_vibration_grms(frequencies, psd):
    g = constants.G0
    # psd arrives in gn^2/Hz; work in those units (area in gn^2)
    area = 0.0
    slopes = []
    for f1, p1, f2, p2 in zip(frequencies, psd, frequencies[1:], psd[1:]):
        m = math.log(p2 / p1) / math.log(f2 / f1)
        slopes.append(10.0 * math.log10(p2 / p1) / math.log2(f2 / f1))
        if abs(m + 1.0) < 1e-9:
            area += p1 * f1 * math.log(f2 / f1)
        else:
            area += p1 * f1 / (m + 1.0) * ((f2 / f1) ** (m + 1.0) - 1.0)
    grms = math.sqrt(area)
    return {"grms": grms, "grms_si": grms * g, "mean_square": area, "slopes_db_per_octave": slopes}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="miles_equation",
    title="Miles' equation: rms response of a resonance to random vibration (grms, 3-sigma)",
    description="Response of a lightly damped single-DOF item (PCB, bracket, component) with natural frequency "
                "f_n and amplification Q to broadband random base excitation of PSD W at f_n: grms response "
                "sqrt(pi/2 f_n Q W), the 3-sigma peak, and the rms / 3-sigma relative deflection used for fatigue "
                "checks.",
    inputs=[Input("natural_frequency", "Hz", "natural frequency of the item", gt=0, aliases=("fn",)),
            Input("q_factor", "1", "resonant amplification Q = 1/(2 zeta) (e.g. 10-30 for PCBs)", gt=0.5, max=1000,
                  aliases=("q",)),
            Input("psd_at_fn", "gn^2/Hz", "input acceleration PSD at f_n (e.g. '0.04 gn^2/Hz')", gt=0,
                  aliases=("psd", "w"))],
    outputs=[Output("grms_response", "gn", "rms acceleration response"),
             Output("three_sigma_g", "gn", "3-sigma peak acceleration"),
             Output("rms_relative_deflection", "m", "rms relative deflection grms g0 / (2 pi f_n)^2"),
             Output("three_sigma_deflection", "m", "3-sigma relative deflection")],
    formula=["grms = sqrt((pi / 2) f_n Q W(f_n))", "3 sigma = 3 grms", "z_rms = grms g0 / (2 pi f_n)^2"],
    assumptions=["single dominant mode with light damping (Q > ~5)", "input PSD roughly flat around f_n",
                 "Gaussian response (3-sigma exceeded 0.27 % of the time)"],
    citations=[R.C_MILES, R.C_MILES_STEIN],
    confidence="high",
    accuracy="good when the PSD is flat within the half-power bandwidth of the resonance",
    tags=["miles equation", "random vibration", "grms", "pcb", "resonance", "3 sigma", "fatigue", "q factor",
          "psd", "response"],
    golden=[
        Golden({"natural_frequency": "100 Hz", "q_factor": 10, "psd_at_fn": "0.04 gn^2/Hz"},
               {"grms_response": 7.926654595212022, "three_sigma_g": 23.779963785636067,
                "rms_relative_deflection": 0.00019690233804496782}, rel_tol=1e-9,
               source="hand: grms = sqrt(1.570796*100*10*0.04) = sqrt(62.8319) = 7.92665 g; 3 sigma = 23.780 g; "
                      "z = 7.92665*9.80665/(628.319)^2 = 1.96902e-4 m", kind="hand"),
        Golden({"natural_frequency": "200 Hz", "q_factor": 20, "psd_at_fn": "0.1 gn^2/Hz"},
               {"grms_response": 25.066282746310005}, rel_tol=1e-9,
               source="hand: grms = sqrt(pi/2*200*20*0.1) = sqrt(628.319) = 25.0663 g", kind="hand"),
    ],
)
def miles_equation(natural_frequency, q_factor, psd_at_fn):
    grms = math.sqrt(math.pi / 2.0 * natural_frequency * q_factor * psd_at_fn)
    z = grms * constants.G0 / (_TWO_PI * natural_frequency) ** 2
    return {"grms_response": grms, "three_sigma_g": 3.0 * grms, "rms_relative_deflection": z,
            "three_sigma_deflection": 3.0 * z}
