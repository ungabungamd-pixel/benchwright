"""Propeller and motor-propeller calculators: static C_T / C_P of a two-blade propeller from measured data, the
operating point of a brushless motor turning a propeller (full throttle, or the throttle a thrust needs), the tip gap
between neighbouring rotors, and the vibration frequencies a spinning rotor puts into the structure.

Every motor value comes from the motor's own listing (kv, winding resistance, no-load current); every propeller
coefficient from the UIUC measurements in tables/uiuc_static_props.json.
"""
from __future__ import annotations

import math

from engcalc.core import Golden, Input, Output, RangeError, calculator, cite, get_table

from ._refs import LEISHMAN, MCCORMICK_PROP, UIUC_PROPDB

DRELA_MOTOR = cite("M. Drela, 'First-Order DC Electric Motor Model', MIT Dept. of Aeronautics and Astronautics (2007)",
                   "Sec. 2 (equivalent circuit: V = I R + Omega / Kv, Q = (I - I0) / Kv with Kv in rad/s/V); Sec. 3 "
                   "(shaft power and efficiency)",
                   url="https://web.mit.edu/drela/Public/web/qprop/motor1_theory.pdf")
DRELA_PROP = cite("M. Drela, 'QPROP Formulation', MIT Dept. of Aeronautics and Astronautics (2006)",
                  "Sec. 1 (motor and propeller torque equilibrium: the operating speed is where the motor torque "
                  "equals the propeller torque at the applied voltage)",
                  url="https://web.mit.edu/drela/Public/web/qprop/qprop_theory.pdf")
CRC_CHORD = cite("D. Zwillinger (ed.), CRC Standard Mathematical Tables and Formulas, 33rd ed., CRC Press (2018)",
                 "plane geometry, the circle: chord subtending a central angle theta has length 2 r sin(theta / 2)")
RAO_FORCED = cite("S. S. Rao, Mechanical Vibrations, 6th ed., Pearson (2017)",
                  "Ch. 3 'Harmonically Excited Vibration' (response of a system near resonance, frequency ratio "
                  "r = omega / omega_n; amplification is largest at r = 1)")
LEISHMAN_NREV = cite("J. G. Leishman, Principles of Helicopter Aerodynamics, 2nd ed., Cambridge University Press (2006)",
                     "Ch. 9 (rotor loads: a rotor with N blades transmits vibratory loads to the airframe mainly at "
                     "N/rev, with 1/rev from imbalance)")

_FIT_CACHE: dict = {}


def _fit() -> dict:
    """Quadratic least squares of C_T and C_P on pitch/diameter over every row of the UIUC table, and the 10th and
    90th percentiles of the residuals (numpy's 'linear' quantile). Pure standard library, computed once."""
    if _FIT_CACHE:
        return _FIT_CACHE
    rows = get_table("power_motors.uiuc_static_props").rows
    xs = [r["pitch"] / r["diameter"] for r in rows]
    out = {"n": len(rows), "pd_min": min(xs), "pd_max": max(xs)}
    for key in ("ct", "cp"):
        ys = [r[key] for r in rows]
        # normal equations for y = c2 x^2 + c1 x + c0
        s = [sum(x ** k for x in xs) for k in range(5)]
        t = [sum(y * x ** k for x, y in zip(xs, ys)) for k in range(3)]
        m = [[s[4], s[3], s[2], t[2]], [s[3], s[2], s[1], t[1]], [s[2], s[1], s[0], t[0]]]
        for i in range(3):                                   # Gauss-Jordan with partial pivoting
            p = max(range(i, 3), key=lambda r: abs(m[r][i]))
            m[i], m[p] = m[p], m[i]
            for r in range(3):
                if r != i:
                    f = m[r][i] / m[i][i]
                    m[r] = [a - f * b for a, b in zip(m[r], m[i])]
        c2, c1, c0 = (m[i][3] / m[i][i] for i in range(3))
        res = sorted(y - (c2 * x * x + c1 * x + c0) for x, y in zip(xs, ys))

        def q(p):
            h = p * (len(res) - 1)
            lo = math.floor(h)
            return res[lo] + (h - lo) * (res[min(lo + 1, len(res) - 1)] - res[lo])
        out[key] = (c2, c1, c0, q(0.10), q(0.90))
    _FIT_CACHE.update(out)
    return out


# =============================================================================================================
@calculator(
    id="propeller_static_coefficients",
    title="Static C_T and C_P of a two-blade propeller from measured data (UIUC)",
    description="Static thrust and power coefficients of a two-blade propeller from its diameter and pitch: a "
                "quadratic fit in pitch/diameter over 185 measured commercial propellers (UIUC Propeller Database), "
                "with a conservative pair (low C_T, high C_P) taken from the scatter of the measurements, and the "
                "measured propeller closest in size.",
    inputs=[
        Input("diameter", "in", "propeller diameter", min=4, max=14,
              range_note="the measured set covers 4-14 in two-blade propellers; outside it there is no data"),
        Input("pitch", "in", "propeller pitch", gt=0),
        Input("blades", "1", "number of blades", integer=True, min=2, max=2.5,
              range_note="the fit is for two-blade propellers only; three- and four-blade propellers have higher "
                         "coefficients and are not in the measured set",
              fix="choose a two-blade propeller, or use a coefficient measured for the exact propeller"),
    ],
    outputs=[
        Output("ct", "1", "fitted static thrust coefficient"),
        Output("cp", "1", "fitted static power coefficient"),
        Output("ct_low", "1", "conservative C_T: the fit plus the 10th-percentile residual (9 of 10 measured "
                              "propellers do better)"),
        Output("cp_high", "1", "conservative C_P: the fit plus the 90th-percentile residual (9 of 10 measured "
                               "propellers need less power)"),
        Output("pitch_ratio", "1", "pitch / diameter"),
        Output("nearest_measured", "text", "the measured propeller closest in diameter and pitch, with its C_T and "
                                           "C_P"),
        Output("measured_count", "1", "number of measured propellers in the fit", integer=True),
    ],
    formula=[("C_T = T / (rho n^2 D^4), C_P = P / (rho n^3 D^5)", MCCORMICK_PROP),
             ("C = c2 (P/D)^2 + c1 (P/D) + c0, least squares over the UIUC static data", UIUC_PROPDB),
             "C_T,low = fit + 10th-percentile residual; C_P,high = fit + 90th-percentile residual"],
    assumptions=["static (hover) condition, advance ratio 0", "the highest-rpm row of each measured propeller "
                 "(Reynolds number closest to a multirotor at speed)", "a propeller of the same diameter and "
                 "pitch from another maker behaves like the measured spread; the conservative pair covers 9 in 10"],
    citations=[UIUC_PROPDB, MCCORMICK_PROP],
    confidence="medium",
    accuracy="the fit's residuals have an rms of about 0.016 (C_T) and 0.011 (C_P), roughly 15 % of the value; the "
             "conservative pair is meant for checks that must pass on any propeller of that size",
    tags=["propeller", "prop", "ct", "cp", "thrust coefficient", "power coefficient", "static thrust", "uiuc",
          "drone", "multirotor", "propeller data"],
    golden=[
        Golden({"diameter": "10 in", "pitch": "4.5 in", "blades": 2},
               {"ct": 0.09457325932, "cp": 0.03457661884, "ct_low": 0.07812151932, "cp_high": 0.04703656884,
                "pitch_ratio": 0.45},
               rel_tol=1e-6, source="hand: independent check with numpy.polyfit(x, y, 2) and numpy.quantile(res, "
                                    "[0.1, 0.9]) on the same 185 rows: C_T = -0.140110 x^2 + 0.263513 x + 0.004364 "
                                    "-> 0.094573 at x = 0.45; q10 = -0.016452 -> 0.078122; C_P = 0.066194 x^2 + "
                                    "0.012206 x + 0.015679 -> 0.034577; q90 = 0.012460 -> 0.047037", kind="hand"),
        Golden({"diameter": "10 in", "pitch": "4.7 in", "blades": 2},
               {"ct": 0.1104, "cp": 0.0444}, rel_tol=0.20,
               source="UIUC Vol. 1, apcsf_10x4.7_static_kt0835.txt: C_T 0.1104, C_P 0.0444 near 3234 rpm; the fit "
                      "(0.0973, 0.0360) is within the stated ~15-20 % scatter", kind="published"),
        Golden({"diameter": "5 in", "pitch": "4.5 in", "blades": 3}, raises="RangeError",
               source="three blades are outside the measured two-blade set -> refused", kind="hand"),
    ],
)
def propeller_static_coefficients(diameter, pitch, blades):
    f = _fit()
    x = pitch / diameter
    if not f["pd_min"] <= x <= f["pd_max"]:
        raise RangeError(f"pitch/diameter {x:.3f} is outside the measured range {f['pd_min']:.2f}-{f['pd_max']:.2f}",
                         fix="use a propeller whose pitch is between 0.3 and 1.25 times its diameter")
    c2, c1, c0, q10, _ = f["ct"]
    ct = c2 * x * x + c1 * x + c0
    d2, d1, d0, _, q90 = f["cp"]
    cp = d2 * x * x + d1 * x + d0
    rows = get_table("power_motors.uiuc_static_props").rows
    near = min(rows, key=lambda r: (abs(r["diameter"] - diameter) + abs(r["pitch"] - pitch), r["file"]))
    return {"ct": ct, "cp": cp, "ct_low": ct + q10, "cp_high": cp + q90, "pitch_ratio": x,
            "nearest_measured": f"{near['maker']} {near['diameter']:g}x{near['pitch']:g}: C_T {near['ct']:g}, C_P "
                                f"{near['cp']:g} at {near['rpm']:g} rpm ({near['file']})",
            "measured_count": f["n"]}


# =============================================================================================================
@calculator(
    id="motor_propeller_operating_point",
    title="Brushless motor turning a propeller: full-throttle point, or the throttle a thrust needs",
    description="Speed, thrust, current, power and efficiency of a motor (kv, winding resistance, no-load current) "
                "driving a propeller (diameter, C_T, C_P). Without a thrust: the full-throttle equilibrium at the "
                "applied voltage. With a thrust: the speed, current and motor voltage that thrust needs, and the "
                "throttle that is as a share of the applied voltage (refused if the motor cannot reach it).",
    inputs=[
        Input("kv", "rpm/V", "motor velocity constant (from the motor's listing)", gt=0, max=100000),
        Input("resistance", "ohm", "winding resistance (from the motor's listing)", gt=0, max=20),
        Input("no_load_current", "A", "no-load (idle) current (from the motor's listing)", min=0, max=30),
        Input("voltage", "V", "voltage applied to the motor at full throttle (pack voltage under load)", gt=0, max=100),
        Input("diameter", "m", "propeller diameter (e.g. '10 in')", gt=0, max=2),
        Input("ct", "1", "propeller static thrust coefficient", gt=0, max=0.5),
        Input("cp", "1", "propeller static power coefficient", gt=0, max=0.5),
        Input("thrust", "N", "thrust wanted from this rotor (e.g. hover thrust); leave out for full throttle",
              optional=True, gt=0),
        Input("air_density", "kg/m^3", "air density", default=1.225, gt=0, max=2.0,
              default_note="ISA sea level, 15 degC"),
    ],
    outputs=[
        Output("rpm", "rpm", "propeller speed"),
        Output("thrust", "N", "thrust of this rotor"),
        Output("thrust_gf", "1", "thrust in grams-force"),
        Output("torque", "N*m", "propeller torque = motor shaft torque"),
        Output("shaft_power", "W", "mechanical power into the propeller"),
        Output("current", "A", "motor current"),
        Output("motor_voltage", "V", "average voltage across the motor"),
        Output("input_power", "W", "electrical power into the motor (motor voltage x current)"),
        Output("efficiency", "1", "shaft power / input power"),
        Output("throttle", "1", "motor voltage / applied voltage (1 at full throttle)"),
    ],
    formula=[("Kt = 1 / Kv (SI: Kv in rad/s per V)", DRELA_MOTOR), ("Q = C_P rho n^2 D^5 / (2 pi)", MCCORMICK_PROP),
             ("I = Q Kv + I0 (SI), V_m = I R + 2 pi n / Kv (SI)", DRELA_MOTOR),
             ("full throttle: V_m = V solved for n: (R C_P rho D^5 Kv / (2 pi)) n^2 + (2 pi / Kv) n + (R I0 - V) = "
              "0 (SI Kv)", DRELA_PROP),
             ("at a thrust: n = sqrt(T / (C_T rho D^4))", MCCORMICK_PROP), "throttle = V_m / V"],
    assumptions=["static thrust (hover or bench), no forward speed", "winding resistance at the listed value "
                 "(it rises about 0.4 %/K as the motor warms)", "the speed controller passes the applied voltage "
                 "with negligible loss; the average voltage stands for PWM", "no-load current constant with speed"],
    citations=[DRELA_MOTOR, DRELA_PROP, MCCORMICK_PROP, LEISHMAN],
    confidence="high",
    accuracy="first-order motor model: within ~10 % of bench data when kv, R and I0 are the motor's own; the "
             "propeller coefficients usually dominate the error",
    tags=["motor", "propeller", "prop", "kv", "brushless", "bldc", "thrust", "current", "throttle", "hover",
          "drone", "multirotor", "operating point", "motor matching", "full throttle"],
    golden=[
        Golden({"kv": "700 rpm/V", "resistance": "0.1 ohm", "no_load_current": "0.5 A", "voltage": "14.8 V",
                "diameter": "0.254 m", "ct": 0.1, "cp": 0.04},
               {"rpm": 9307.041077, "thrust": 12.26850702, "current": 15.04227032, "shaft_power": 193.3507247,
                "torque": 0.1983835034, "input_power": 222.6256008, "efficiency": 0.8685017535, "throttle": 1.0},
               rel_tol=1e-6,
               source="hand: Kv = 700*2pi/60 = 73.3038 rad/s/V, Kt = 1/Kv = 0.0136418; Q = qc n^2 with qc = 0.04*"
                      "1.225*0.254^5/(2pi) = 8.24489e-6; a = R qc/Kt = 6.04382e-5; b = 2pi Kt = 0.0857143; c = 0.1*"
                      "0.5 - 14.8 = -14.75; n = (-b + sqrt(b^2 - 4ac))/(2a) = 155.1174 rev/s = 9307.04 rpm; T = 0.1*"
                      "1.225*155.1174^2*0.254^4 = 12.2685 N; Q = 0.198384 N m; I = Q/Kt + I0 = 15.0423 A; P = Q*2pi*n "
                      "= 193.351 W; P_in = 14.8*15.0423 = 222.626 W; eta = 0.868502", kind="hand"),
        Golden({"kv": "700 rpm/V", "resistance": "0.1 ohm", "no_load_current": "0.5 A", "voltage": "14.8 V",
                "diameter": "0.254 m", "ct": 0.1, "cp": 0.04, "thrust": "5 N"},
               {"rpm": 5941.563938, "current": 6.426666667, "motor_voltage": 9.130615149,
                "throttle": 0.616933456, "shaft_power": 50.30524134},
               rel_tol=1e-6,
               source="hand: n = sqrt(5/(0.1*1.225*0.254^4)) = 99.02607 rev/s = 5941.56 rpm; Q = 8.24489e-6*"
                      "99.02607^2 = 0.0808507 N m; I = 0.0808507/0.0136418 + 0.5 = 6.42667 A; V_m = 6.42667*0.1 + "
                      "2pi*99.02607*0.0136418 = 9.13062 V; throttle = 9.13062/14.8 = 0.616933; P = Q*2pi*n = "
                      "50.3052 W", kind="hand"),
        Golden({"kv": "700 rpm/V", "resistance": "0.1 ohm", "no_load_current": "0.5 A", "voltage": "14.8 V",
                "diameter": "0.254 m", "ct": 0.1, "cp": 0.04, "thrust": "20 N"}, raises="RangeError",
               source="hand: full throttle gives 11.7 N < 20 N -> refused", kind="hand"),
    ],
)
def motor_propeller_operating_point(kv, resistance, no_load_current, voltage, diameter, ct, cp, thrust, air_density):
    kv_si = kv * 2 * math.pi / 60.0                          # rad/s per V
    k = 1.0 / kv_si                                          # N*m/A = V*s/rad
    rho, d = air_density, diameter
    qcoef = cp * rho * d ** 5 / (2 * math.pi)                # Q = qcoef n^2
    a = resistance * qcoef / k
    b = 2 * math.pi * k
    c = resistance * no_load_current - voltage
    if c >= 0:
        raise RangeError(f"the no-load current x resistance ({resistance * no_load_current:.3g} V) is at or above the "
                         f"applied voltage {voltage:g} V", fix="check the motor's resistance, no-load current and "
                                                               "the voltage")
    n_full = (-b + math.sqrt(b * b - 4 * a * c)) / (2 * a)
    w = []
    if thrust is None:
        n = n_full
    else:
        n = math.sqrt(thrust / (ct * rho * d ** 4))
        if n > n_full:
            t_full = ct * rho * n_full ** 2 * d ** 4
            raise RangeError(f"this motor and propeller give {t_full:.3g} N at full throttle on {voltage:g} V, below "
                             f"the {thrust:.3g} N asked", fix="use a higher-kv motor, a higher voltage, or a larger "
                                                              "propeller")
    q = qcoef * n * n
    i = q / k + no_load_current
    vm = i * resistance + 2 * math.pi * n * k
    p_shaft = q * 2 * math.pi * n
    t = ct * rho * n * n * d ** 4
    tip = math.pi * d * n
    if tip > 0.6 * 343:
        w.append(f"tip speed {tip:.0f} m/s is above Mach 0.6; propeller efficiency and noise get worse")
    return {"rpm": n * 60.0, "thrust": t, "thrust_gf": t / 9.80665 * 1000.0, "torque": q, "shaft_power": p_shaft,
            "current": i, "motor_voltage": vm, "input_power": vm * i, "efficiency": p_shaft / (vm * i),
            "throttle": vm / voltage, "_warnings": w}


# =============================================================================================================
@calculator(
    id="rotor_tip_clearance",
    title="Tip gap between neighbouring rotors on a circle (multirotor layout)",
    description="Distance between neighbouring motor axes and the gap between their propeller tips, for equal "
                "rotors spaced evenly on a circle (the motor-to-motor diagonal); with a wanted gap, the smallest "
                "circle that gives it.",
    inputs=[
        Input("rotors", "1", "number of rotors on the circle", integer=True, min=3, max=16),
        Input("propeller_diameter", "m", "propeller diameter (e.g. '10 in')", gt=0, max=5),
        Input("circle_diameter", "m", "diameter of the circle through the motor axes (the motor-to-motor diagonal "
                                      "of a quad); leave out to get only the smallest circle", optional=True, gt=0),
        Input("gap", "m", "tip gap wanted between neighbouring propellers", default=0.0, min=0,
              default_note="0 = tips just touching; give the clearance your rule asks for"),
    ],
    outputs=[
        Output("axis_spacing", "m", "distance between neighbouring motor axes (chord of the circle)"),
        Output("tip_gap", "m", "gap between neighbouring propeller tips"),
        Output("min_circle_diameter", "m", "smallest circle diameter that gives the wanted gap"),
    ],
    formula=[("s = D_c sin(pi / N)", CRC_CHORD), "gap = s - D_p", "D_c,min = (D_p + gap) / sin(pi / N)"],
    assumptions=["rotors evenly spaced on one circle in one plane", "equal propellers"],
    citations=[CRC_CHORD],
    confidence="high",
    tags=["propeller clearance", "prop clearance", "tip gap", "multirotor", "drone frame", "motor spacing",
          "wheelbase", "frame size", "diagonal"],
    golden=[
        Golden({"rotors": 4, "propeller_diameter": "0.254 m", "circle_diameter": "0.45 m", "gap": "0.02 m"},
               {"axis_spacing": 0.3181980515, "tip_gap": 0.0641980515, "min_circle_diameter": 0.3874945161},
               rel_tol=1e-8, source="hand: s = 0.45*sin(45 deg) = 0.318198 m; gap = 0.318198 - 0.254 = 0.064198 m; "
                                    "D_min = 0.274/sin(45 deg) = 0.387495 m", kind="hand"),
        Golden({"rotors": 6, "propeller_diameter": "0.254 m", "circle_diameter": "0.5 m"},
               {"axis_spacing": 0.25, "tip_gap": -0.004, "min_circle_diameter": 0.508},
               rel_tol=1e-8, source="hand: sin(30 deg) = 0.5; s = 0.25 m; gap = -0.004 m (overlap); D_min = "
                                    "0.254/0.5 = 0.508 m", kind="hand"),
    ],
)
def rotor_tip_clearance(rotors, propeller_diameter, circle_diameter, gap):
    sn = math.sin(math.pi / rotors)
    dmin = (propeller_diameter + gap) / sn
    dc = circle_diameter if circle_diameter is not None else dmin
    s = dc * sn
    w = []
    if s - propeller_diameter < 0:
        w.append("the propellers overlap: the tip gap is negative")
    return {"axis_spacing": s, "tip_gap": s - propeller_diameter, "min_circle_diameter": dmin, "_warnings": w}


# =============================================================================================================
@calculator(
    id="rotor_excitation_frequencies",
    title="Vibration frequencies a spinning rotor puts into its mount (1/rev and blade pass)",
    description="The once-per-revolution frequency (imbalance) and the blade-passing frequency (N/rev) of a "
                "rotor, propeller, fan, wheel or pump impeller at a speed, and, given a structure's natural "
                "frequency, the frequency ratio to each.",
    inputs=[
        Input("speed", "rpm", "rotational speed", gt=0, max=200000),
        Input("blades", "1", "number of blades (1 for a wheel or a shaft with no blades)", integer=True, min=1,
              max=64),
        Input("natural_frequency", "Hz", "first natural frequency of the structure that carries it (optional)",
              optional=True, gt=0),
    ],
    outputs=[
        Output("once_per_rev", "Hz", "1/rev frequency = speed / 60"),
        Output("blade_pass", "Hz", "N/rev frequency = blades x speed / 60"),
        Output("ratio_once_per_rev", "1", "natural frequency / 1/rev frequency (0 when no natural frequency)"),
        Output("ratio_blade_pass", "1", "natural frequency / blade-pass frequency (0 when no natural frequency)"),
    ],
    formula=[("f_1 = rpm / 60", LEISHMAN_NREV), ("f_N = N rpm / 60", LEISHMAN_NREV),
             ("r = f_n / f (resonance at r = 1)", RAO_FORCED)],
    assumptions=["steady speed", "the strongest excitation is at 1/rev (imbalance) and N/rev (blade passing)"],
    citations=[LEISHMAN_NREV, RAO_FORCED],
    confidence="high",
    tags=["vibration", "resonance", "rotor", "propeller", "blade pass", "imbalance", "1/rev", "fan", "pump",
          "wheel", "natural frequency", "excitation"],
    golden=[
        Golden({"speed": "6000 rpm", "blades": 2, "natural_frequency": "150 Hz"},
               {"once_per_rev": 100.0, "blade_pass": 200.0, "ratio_once_per_rev": 1.5, "ratio_blade_pass": 0.75},
               rel_tol=1e-9, source="hand: 6000/60 = 100 Hz; 2*100 = 200 Hz; 150/100 = 1.5; 150/200 = 0.75",
               kind="hand"),
        Golden({"speed": "1800 rpm", "blades": 3},
               {"once_per_rev": 30.0, "blade_pass": 90.0, "ratio_once_per_rev": 0.0},
               rel_tol=1e-9, source="hand: 1800/60 = 30 Hz; 3*30 = 90 Hz", kind="hand"),
    ],
)
def rotor_excitation_frequencies(speed, blades, natural_frequency):
    f1 = speed / 60.0
    fn = blades * f1
    w = []
    if natural_frequency is not None:
        for name, f in (("1/rev", f1), ("blade-pass", fn)):
            if 0.8 <= natural_frequency / f <= 1.2:
                w.append(f"the natural frequency is within 20 % of the {name} frequency ({f:.1f} Hz): near resonance")
    return {"once_per_rev": f1, "blade_pass": fn,
            "ratio_once_per_rev": natural_frequency / f1 if natural_frequency else 0.0,
            "ratio_blade_pass": natural_frequency / fn if natural_frequency else 0.0, "_warnings": w}
