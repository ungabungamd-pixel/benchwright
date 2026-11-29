"""Membranes (drum heads, speaker cones approximated as membranes, tensioned films) and seismic sensors
(accelerometer frequency response / usable bandwidth)."""
from __future__ import annotations

import math

from engcalc.core import Golden, Input, Output, RangeError, calculator, cite

from . import _refs as R
from ._num import bessel_j, bisect, bracket_roots

_TWO_PI = 2.0 * math.pi

C_MEMBRANE = cite(R.RAO5, "Sec. 8.7 (vibration of membranes: rectangular membrane f_mn = (c/2) sqrt((m/a)^2 + "
                          "(n/b)^2); circular membrane omega = j_ns c / a, c = sqrt(P / rho))")
C_ACCEL = cite(R.RAO5, "Sec. 10.3 (vibration pickups: accelerometer - the relative displacement z = (a / omega_n^2) "
                       "* 1/sqrt((1 - r^2)^2 + (2 zeta r)^2); usable for small r, best near zeta = 0.7)")


@calculator(
    id="membrane_frequency",
    title="Natural frequencies of a tensioned membrane (circular drum head or rectangular film)",
    description="Transverse natural frequencies of a uniformly tensioned membrane with a fixed edge: circular "
                "(radius a; Bessel zeros j_ns for n nodal diameters and s nodal circles counting the edge) or "
                "rectangular (a x b; m, n half-waves). Tension is per unit edge length (N/m), mass per unit area "
                "(kg/m^2).",
    inputs=[Input("shape", description="membrane shape",
                  choices={"circular": "circular membrane of radius a (b unused)",
                           "rectangular": "rectangular membrane a x b"}),
            Input("tension", "N/m", "membrane tension per unit length of edge", gt=0, aliases=("t",)),
            Input("areal_density", "kg/m^2", "mass per unit area (density x thickness)", gt=0, aliases=("sigma",)),
            Input("a", "m", "radius (circular) or side a (rectangular)", gt=0, aliases=("radius",)),
            Input("b", "m", "side b (rectangular only)", optional=True, gt=0),
            Input("mode_1", "1", "circular: nodal diameters n (0-3); rectangular: half-waves m along a",
                  integer=True, min=0, max=20, default=0, default_note="0 = axisymmetric (circular)"),
            Input("mode_2", "1", "circular: nodal circles s including the edge (1-3); rectangular: half-waves n "
                  "along b", integer=True, min=1, max=20, default=1, default_note="1 = fundamental")],
    outputs=[Output("natural_frequency", "Hz", "natural frequency"),
             Output("wave_speed", "m/s", "membrane wave speed sqrt(T / sigma)"),
             Output("frequency_parameter", "1", "j_ns (circular) or sqrt(m^2 + n^2 (a/b)^2) pi (rectangular)")],
    formula=["c = sqrt(T / sigma)", "circular: f = j_ns c / (2 pi a), J_n(j_ns) = 0",
             "rectangular: f_mn = (c / 2) sqrt((m/a)^2 + (n/b)^2)"],
    assumptions=["perfectly flexible membrane (no bending stiffness)", "uniform tension and density",
                 "fixed (clamped) edge", "small amplitude; air loading neglected (it lowers real drum modes)"],
    citations=[C_MEMBRANE, R.C_BESSEL_J],
    confidence="high",
    tags=["membrane", "drum", "drum head", "film", "diaphragm", "tensioned membrane", "bessel", "speaker",
          "acoustic", "natural frequency"],
    golden=[
        Golden({"shape": "circular", "tension": "100 N/m", "areal_density": "0.01 kg/m^2", "a": "0.1 m"},
               {"frequency_parameter": 2.404825558, "wave_speed": 100.0}, rel_tol=1e-9,
               source="Abramowitz & Stegun (1964) Table 9.5: first zero of J0, j_01 = 2.404825558", kind="published"),
        Golden({"shape": "circular", "tension": "100 N/m", "areal_density": "0.01 kg/m^2", "a": "0.1 m"},
               {"natural_frequency": 382.7398747810062}, rel_tol=1e-9,
               source="hand: c = sqrt(100/0.01) = 100 m/s; f = 2.4048256*100/(2 pi*0.1) = 382.740 Hz", kind="hand"),
        Golden({"shape": "circular", "tension": "100 N/m", "areal_density": "0.01 kg/m^2", "a": "0.1 m",
                "mode_1": 1}, {"frequency_parameter": 3.831705970}, rel_tol=1e-9,
               source="Abramowitz & Stegun (1964) Table 9.5: first zero of J1, j_11 = 3.831705970", kind="published"),
        Golden({"shape": "rectangular", "tension": "100 N/m", "areal_density": "0.01 kg/m^2", "a": "0.5 m",
                "b": "0.5 m", "mode_1": 1, "mode_2": 1}, {"natural_frequency": 141.4213562373095}, rel_tol=1e-12,
               source="hand: f11 = (100/2)*sqrt(4 + 4) = 50*2.828427 = 141.421 Hz", kind="hand"),
    ],
)
def membrane_frequency(shape, tension, areal_density, a, b, mode_1, mode_2):
    c = math.sqrt(tension / areal_density)
    if shape == "circular":
        if mode_1 > 3 or mode_2 > 3:
            raise RangeError("circular membrane: up to 3 nodal diameters and 3 nodal circles are supported",
                             fix="use mode_1 <= 3 and mode_2 <= 3", field="mode_1")
        roots = bracket_roots(lambda x: bessel_j(mode_1, x), 0.5, 20.0, mode_2, step=0.01)
        j = roots[mode_2 - 1]
        return {"natural_frequency": j * c / (_TWO_PI * a), "wave_speed": c, "frequency_parameter": j}
    if b is None:
        raise RangeError("rectangular membrane needs side b", fix="give b with a unit", field="b")
    if mode_1 < 1:
        raise RangeError("rectangular membrane: mode_1 (half-waves along a) must be >= 1", fix="use mode_1 = 1",
                         field="mode_1")
    f = 0.5 * c * math.sqrt((mode_1 / a) ** 2 + (mode_2 / b) ** 2)
    return {"natural_frequency": f, "wave_speed": c,
            "frequency_parameter": math.pi * math.sqrt(mode_1 ** 2 + mode_2 ** 2 * (a / b) ** 2)}


# ------------------------------------------------------------------------------------------------------------
def _accel_ratio(r: float, z: float) -> float:
    return 1.0 / math.sqrt((1.0 - r * r) ** 2 + (2.0 * z * r) ** 2)


@calculator(
    id="accelerometer_frequency_response",
    title="Accelerometer (seismic sensor) amplitude error, phase and usable bandwidth",
    description="Response of a seismic accelerometer (sensor natural frequency f_n, damping zeta) to vibration "
                "at frequency f: amplitude ratio (reading / true acceleration), amplitude error, phase lag, and "
                "the highest frequency at which the error stays within a tolerance (e.g. 5 %). Piezo sensors "
                "are nearly undamped; damped MEMS/fluid sensors are often near zeta = 0.7.",
    inputs=[Input("sensor_natural_frequency", "Hz", "mounted resonance of the accelerometer", gt=0,
                  aliases=("fn",)),
            Input("damping_ratio", "1", "sensor damping ratio", min=0, max=2, aliases=("zeta",)),
            Input("frequency", "Hz", "vibration frequency being measured", min=0, aliases=("f",)),
            Input("tolerance", "%", "allowed amplitude error for the usable-bandwidth output", default=5.0, gt=0,
                  max=50, default_note="5 % is a common accelerometer bandwidth definition")],
    outputs=[Output("amplitude_ratio", "1", "reading / true acceleration"),
             Output("amplitude_error", "%", "amplitude error (ratio - 1) * 100"),
             Output("phase_lag", "deg", "phase lag of the reading"),
             Output("usable_frequency", "Hz", "highest frequency with |error| <= tolerance")],
    formula=["r = f / f_n", "ratio = 1 / sqrt((1 - r^2)^2 + (2 zeta r)^2)", "phase = atan2(2 zeta r, 1 - r^2)"],
    assumptions=["sensor behaves as a linear SDOF seismic system", "rigid mounting (mount resonance included in "
                 "f_n)", "frequency below the next sensor mode"],
    citations=[C_ACCEL, R.C_HARMONIC],
    confidence="high",
    tags=["accelerometer", "sensor bandwidth", "seismic sensor", "frequency response", "mems", "piezo",
          "measurement error", "vibration pickup", "imu"],
    golden=[
        Golden({"sensor_natural_frequency": "1000 Hz", "damping_ratio": 0.7, "frequency": "200 Hz"},
               {"amplitude_ratio": 1.0, "phase_lag": 16.260204708311957}, rel_tol=1e-9, abs_tol=1e-12,
               source="hand: r = 0.2, zeta = 0.7: (1 - 0.04)^2 + (0.28)^2 = 0.9216 + 0.0784 = 1 -> ratio 1.0; "
                      "phase = atan(0.28/0.96) = 16.2602 deg", kind="hand"),
        Golden({"sensor_natural_frequency": "1000 Hz", "damping_ratio": 0, "frequency": "200 Hz"},
               {"amplitude_ratio": 1.0416666666666667, "amplitude_error": 4.166666666666674,
                "usable_frequency": 218.21789023599236}, rel_tol=1e-8,
               source="hand: undamped r = 0.2: 1/(1 - 0.04) = 1.041667 (+4.17 %); 5 % limit: 1/(1 - r^2) = 1.05 -> "
                      "r = sqrt(1 - 1/1.05) = 0.2182179 -> 218.218 Hz", kind="hand"),
    ],
)
def accelerometer_frequency_response(sensor_natural_frequency, damping_ratio, frequency, tolerance):
    z = damping_ratio
    r = frequency / sensor_natural_frequency
    if z == 0.0 and abs(r - 1.0) < 1e-9:
        raise RangeError("undamped sensor exactly at resonance: unbounded reading", fix="measure below resonance",
                         field="frequency")
    ratio = _accel_ratio(r, z)
    tol = tolerance / 100.0
    err = lambda x: abs(_accel_ratio(x, z) - 1.0) - tol
    # scan upward from r = 0 for the first tolerance crossing (the ratio falls below 0.5 before r = 3 for any
    # zeta, so a crossing always exists for tol <= 50 %)
    lim = None
    step = 1e-3
    x = step
    prev = err(0.0)
    while x <= 3.0 + 1e-12:
        cur = err(x)
        if cur > 0.0 >= prev:
            lim = bisect(err, x - step, x)
            break
        prev = cur
        x += step
    if lim is None:  # pragma: no cover - cannot happen for tol <= 50 %
        raise RangeError("no tolerance crossing found", fix="use a smaller tolerance", field="tolerance")
    return {"amplitude_ratio": ratio, "amplitude_error": 100.0 * (ratio - 1.0),
            "phase_lag": math.degrees(math.atan2(2.0 * z * r, 1.0 - r * r)),
            "usable_frequency": lim * sensor_natural_frequency}
