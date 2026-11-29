"""Machine motion: acceleration-limited (trapezoidal) point-to-point move time for 3D printers, CNC and
pick-and-place axes."""
from __future__ import annotations

import math

from engcalc.core import Golden, Input, Output, calculator, cite

HRW10 = cite("D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014)",
             "Sec. 2-4 (constant acceleration: v = v0 + a t, x - x0 = v0 t + a t^2/2, v^2 = v0^2 + 2 a (x - x0))")


@calculator(
    id="trapezoidal_move_time",
    title="Move time with acceleration limit (trapezoidal / triangular velocity profile)",
    description="Time for a machine axis (3D printer, CNC, gantry) to move a distance from rest to rest with a "
                "maximum speed and a constant acceleration/deceleration: trapezoidal profile if the speed limit "
                "is reached, triangular otherwise. Shows why short moves never reach the programmed speed.",
    inputs=[Input("distance", "mm", "move length", gt=0, aliases=("length", "l")),
            Input("max_speed", "mm/s", "programmed (maximum) speed", gt=0, aliases=("speed", "feed", "v")),
            Input("acceleration", "mm/s^2", "acceleration = deceleration", gt=0, aliases=("accel", "a"))],
    outputs=[Output("time", "s", "move time"), Output("peak_speed", "mm/s", "highest speed reached"),
             Output("accel_distance", "mm", "distance used to accelerate (same to decelerate)"),
             Output("reaches_max_speed", "bool", "true if the programmed speed is reached"),
             Output("average_speed", "mm/s", "distance / time")],
    formula=[("d_acc = v^2 / (2 a)", HRW10),
             "trapezoid (L >= 2 d_acc): t = L/v + v/a;  triangle: v_peak = sqrt(a*L), t = 2*sqrt(L/a)"],
    assumptions=["starts and ends at rest", "constant acceleration (no jerk limit, no junction speed)",
                 "single axis or a straight line with the given path acceleration"],
    citations=[HRW10],
    confidence="high",
    tags=["move time", "acceleration", "trapezoidal", "motion profile", "3d printer speed", "cnc", "print time",
          "jerk", "gantry", "velocity profile"],
    golden=[
        Golden({"distance": "100 mm", "max_speed": "100 mm/s", "acceleration": "1000 mm/s^2"},
               {"time": 1.1, "peak_speed": 100.0, "accel_distance": 5.0, "reaches_max_speed": True}, rel_tol=1e-9,
               source="hand: d_acc = 100^2/2000 = 5 mm <= 50; t = 100/100 + 100/1000 = 1.1 s", kind="hand"),
        Golden({"distance": "10 mm", "max_speed": "200 mm/s", "acceleration": "1000 mm/s^2"},
               {"time": 0.2, "peak_speed": 100.0, "accel_distance": 5.0, "reaches_max_speed": False},
               rel_tol=1e-9,
               source="hand: 2*d_acc = 40 mm > 10 -> triangle; v_peak = sqrt(1000*10) = 100 mm/s; "
                      "t = 2*sqrt(10/1000) = 0.2 s; d_acc = 10/2 = 5 mm", kind="hand"),
    ],
)
def trapezoidal_move_time(distance, max_speed, acceleration):
    d_acc = max_speed ** 2 / (2.0 * acceleration)
    if distance >= 2.0 * d_acc:
        t = distance / max_speed + max_speed / acceleration
        return {"time": t, "peak_speed": max_speed, "accel_distance": d_acc, "reaches_max_speed": True,
                "average_speed": distance / t}
    vp = math.sqrt(acceleration * distance)
    t = 2.0 * math.sqrt(distance / acceleration)
    return {"time": t, "peak_speed": vp, "accel_distance": distance / 2.0, "reaches_max_speed": False,
            "average_speed": distance / t}
