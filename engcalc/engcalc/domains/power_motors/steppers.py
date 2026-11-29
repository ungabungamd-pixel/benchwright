"""Stepper motor calculators: steps per revolution / per mm (lead screw or belt) and step rate <-> speed."""
from __future__ import annotations

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, convert

from ._refs import ACARNLEY4, HD_STEP

_STEP_ANGLE = Input("step_angle", "deg", "full-step angle (1.8 deg for 200-step motors, 0.9 deg for 400-step)",
                    gt=0, max=90, range_note="stepper full-step angles are at most 90 deg")
_MICRO = Input("microsteps", "1", "microstepping divisor set on the driver (1 = full step, 16, 32, ...)",
               integer=True, min=1, max=1024, default=1, default_note="1 = full-step drive")


def _full_steps(step_angle: float) -> int:
    n = 360.0 / step_angle
    if abs(n - round(n)) > 1e-6 * n:
        raise RangeError(f"360 deg / {step_angle:g} deg = {n:.6g} is not a whole number of steps",
                         fix="give the motor's nominal full-step angle (e.g. 1.8 deg, 0.9 deg, 7.5 deg, 15 deg)")
    return int(round(n))


@calculator(
    id="stepper_resolution",
    title="Stepper steps per mm and linear resolution (lead screw or belt + pulley, microstepping)",
    description="Full steps and microsteps per revolution, linear travel per revolution, steps per mm and the "
                "distance per microstep of a stepper-driven axis. Give lead (lead screw) OR pulley_teeth and "
                "belt_pitch (timing belt, e.g. GT2: 2 mm pitch).",
    inputs=[
        _STEP_ANGLE, _MICRO,
        Input("lead", "mm", "lead screw lead = travel per screw revolution (pitch x number of starts)",
              optional=True, gt=0),
        Input("pulley_teeth", "1", "number of teeth on the motor pulley", optional=True, integer=True, min=1,
              max=1000),
        Input("belt_pitch", "mm", "timing belt pitch (GT2 = 2 mm, GT3 = 3 mm, T5 = 5 mm)", optional=True, gt=0),
    ],
    outputs=[
        Output("full_steps_per_rev", "1", "full steps per revolution 360 / step_angle", integer=True),
        Output("microsteps_per_rev", "1", "microsteps per revolution", integer=True),
        Output("travel_per_rev", "mm", "linear travel per motor revolution"),
        Output("steps_per_mm", "1/mm", "(micro)steps per mm (firmware steps/mm setting)"),
        Output("resolution", "um", "linear travel per microstep"),
    ],
    formula=[("full steps/rev = 360 deg / step_angle", HD_STEP), "microsteps/rev = full steps/rev * microsteps",
             "travel/rev = lead (screw) or pulley_teeth * belt_pitch (belt)", "steps/mm = microsteps/rev / travel/rev"],
    assumptions=["direct drive (no gearbox between motor and screw/pulley)", "microstep positions are nominal; "
                 "real microstep accuracy is worse than the step size"],
    citations=[HD_STEP, ACARNLEY4],
    confidence="high",
    tags=["stepper", "steps per mm", "microstepping", "lead screw", "gt2 belt", "3d printer", "cnc", "resolution",
          "firmware", "nema 17"],
    constraints=[Constraint("lead XOR (pulley_teeth and belt_pitch)",
                            lambda v: (v["lead"] is not None) != (v["pulley_teeth"] is not None and
                                                                  v["belt_pitch"] is not None)
                            and (v["pulley_teeth"] is None) == (v["belt_pitch"] is None),
                            fix="give either lead (screw) or both pulley_teeth and belt_pitch (belt)")],
    golden=[
        Golden({"step_angle": "1.8 deg", "microsteps": 16, "lead": "8 mm"},
               {"full_steps_per_rev": 200, "microsteps_per_rev": 3200, "travel_per_rev": 8.0, "steps_per_mm": 400.0,
                "resolution": 2.5},
               source="hand: 360/1.8 = 200; 200*16 = 3200; 3200/8 = 400 steps/mm; 8/3200 mm = 2.5 um", kind="hand"),
        Golden({"step_angle": "1.8 deg", "microsteps": 16, "pulley_teeth": 20, "belt_pitch": "2 mm"},
               {"travel_per_rev": 40.0, "steps_per_mm": 80.0, "resolution": 12.5},
               source="hand: 20*2 = 40 mm/rev; 3200/40 = 80 steps/mm; 40/3200 mm = 12.5 um", kind="hand"),
        Golden({"step_angle": "0.9 deg", "microsteps": 32, "lead": "2 mm"},
               {"full_steps_per_rev": 400, "steps_per_mm": 6400.0, "resolution": 0.15625},
               source="hand: 360/0.9 = 400; 400*32 = 12800; 12800/2 = 6400 /mm; 2/12800 mm = 0.15625 um",
               kind="hand"),
        Golden({"step_angle": "1.8 deg", "lead": "8 mm", "pulley_teeth": 20, "belt_pitch": "2 mm"},
               raises="InputError", source="both drive types given -> refused", kind="hand"),
    ],
)
def stepper_resolution(step_angle, microsteps, lead, pulley_teeth, belt_pitch):
    n = _full_steps(step_angle)
    travel = lead if lead is not None else pulley_teeth * belt_pitch
    m = n * microsteps
    return {"full_steps_per_rev": n, "microsteps_per_rev": m, "travel_per_rev": travel, "steps_per_mm": m / travel,
            "resolution": convert(travel / m, "mm", "um")}


@calculator(
    id="stepper_speed",
    title="Stepper step rate (pulse frequency) <-> shaft speed (rpm), with microstepping",
    description="Shaft speed from the step pulse rate, or the pulse rate needed for a speed. Give exactly one of "
                "step_rate and speed.",
    inputs=[
        _STEP_ANGLE, _MICRO,
        Input("step_rate", "Hz", "step pulse frequency at the driver STEP input", optional=True, gt=0),
        Input("speed", "rpm", "shaft speed", optional=True, gt=0),
    ],
    outputs=[Output("step_rate", "Hz", "step pulse frequency"), Output("speed", "rpm", "shaft speed"),
             Output("full_step_rate", "Hz", "equivalent full-step rate (what the motor's pull-out curve uses)")],
    formula=[("n [rpm] = 60 * f_step * step_angle / (360 deg * microsteps)", HD_STEP)],
    assumptions=["the motor follows every pulse (below its pull-out torque at this speed)"],
    citations=[HD_STEP, ACARNLEY4],
    confidence="high",
    tags=["stepper", "step rate", "pulse frequency", "rpm", "speed", "microstepping", "steps per second"],
    constraints=[Constraint.exactly(1, ["step_rate", "speed"])],
    golden=[
        Golden({"step_angle": "1.8 deg", "microsteps": 16, "step_rate": "3200 Hz"},
               {"speed": 60.0, "full_step_rate": 200.0},
               source="hand: 3200/16 = 200 full steps/s = 1 rev/s (200 steps/rev) = 60 rpm", kind="hand"),
        Golden({"step_angle": "1.8 deg", "speed": "600 rpm"}, {"step_rate": 2000.0, "full_step_rate": 2000.0},
               source="hand: 600 rpm = 10 rev/s * 200 steps/rev = 2000 Hz (full step)", kind="hand"),
    ],
)
def stepper_speed(step_angle, microsteps, step_rate, speed):
    n = _full_steps(step_angle)
    if step_rate is None:
        step_rate = speed / 60.0 * n * microsteps
    else:
        speed = step_rate / (n * microsteps) * 60.0
    return {"step_rate": step_rate, "speed": speed, "full_step_rate": step_rate / microsteps}
