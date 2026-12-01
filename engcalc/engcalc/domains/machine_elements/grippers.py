"""Gripper calculators: the jaw force a friction (impactive) gripper needs to hold an object, and the actuator torque
that force needs at a lever arm."""
from __future__ import annotations

from engcalc.core import Golden, Input, Output, calculator, cite

MONKMAN = cite("G. J. Monkman, S. Hesse, R. Steinmann, H. Schunk, Robot Grippers, Wiley-VCH (2007)",
               "Ch. 2 'Impactive grippers' (force-closure grasp: the friction of the jaw forces must carry the object's "
               "weight and inertia force, F_G = m (g + a) S / (mu n))")
G0 = 9.80665


@calculator(
    id="friction_grip_force",
    title="Jaw force for a friction gripper to hold an object (weight + acceleration, safety factor)",
    description="Normal force each jaw must press with so that friction holds an object against its weight and the "
                "acceleration of the move, with a safety factor; and the actuator torque that force needs at a "
                "given lever arm (jaw length from the pivot).",
    inputs=[
        Input("mass", "kg", "mass of the heaviest object to hold", gt=0),
        Input("friction_coefficient", "1", "friction coefficient between jaw and object (rubber pad on dry plastic "
                                           "or metal ~0.5-0.8; hard plastic on plastic ~0.3)", gt=0, max=2),
        Input("contacts", "1", "number of jaw surfaces that carry the object by friction (2 for a two-finger "
                               "gripper)", integer=True, min=1, max=10, default=2,
              default_note="two-finger gripper"),
        Input("acceleration", "m/s^2", "largest acceleration of the gripper while carrying (added to g)",
              default=0.0, min=0, default_note="0 = holding still; give the move's acceleration"),
        Input("safety_factor", "1", "factor on the force for unknown friction and shocks", default=2.0, min=1, max=10,
              default_note="Monkman et al. recommend a safety factor of about 2 for impactive grippers"),
        Input("lever_arm", "m", "distance from the jaw pivot to the contact (for the actuator torque)",
              optional=True, gt=0),
    ],
    outputs=[
        Output("grip_force", "N", "normal force each jaw must press with"),
        Output("holding_force", "N", "force friction must carry: m (g + a)"),
        Output("actuator_torque", "N*m", "torque at the pivot = grip force x lever arm (0 without a lever arm)"),
        Output("actuator_torque_kgcm", "1", "the same in kgf*cm, as servo listings state it"),
    ],
    formula=[("F_hold = m (g + a)", MONKMAN), ("F_grip = F_hold S / (mu n)", MONKMAN), "T = F_grip L"],
    assumptions=["the object is held by friction only (no form closure)", "jaw forces equal", "static friction "
                 "coefficient at the pad"],
    citations=[MONKMAN],
    confidence="high",
    tags=["gripper", "claw", "grip force", "jaw force", "friction", "pick up", "servo torque", "end effector"],
    golden=[
        Golden({"mass": "0.2 kg", "friction_coefficient": 0.6, "contacts": 2, "acceleration": "3 m/s^2",
                "safety_factor": 2, "lever_arm": "0.07 m"},
               {"holding_force": 2.56133, "grip_force": 4.268883333, "actuator_torque": 0.2988218333,
                "actuator_torque_kgcm": 3.047134703},
               rel_tol=1e-6, source="hand: F_hold = 0.2*(9.80665 + 3) = 2.56133 N; F = 2.56133*2/(0.6*2) = 4.26888 N; "
                                    "T = 4.26888*0.07 = 0.298822 N m = 0.298822/0.0980665 = 3.047135 kgf cm",
               kind="hand"),
        Golden({"mass": "1 kg", "friction_coefficient": 0.5},
               {"holding_force": 9.80665, "grip_force": 19.6133, "actuator_torque": 0.0},
               rel_tol=1e-6, source="hand: F_hold = 9.80665 N; F = 9.80665*2/(0.5*2) = 19.6133 N", kind="hand"),
    ],
)
def friction_grip_force(mass, friction_coefficient, contacts, acceleration, safety_factor, lever_arm):
    hold = mass * (G0 + acceleration)
    f = hold * safety_factor / (friction_coefficient * contacts)
    t = f * lever_arm if lever_arm is not None else 0.0
    return {"grip_force": f, "holding_force": hold, "actuator_torque": t, "actuator_torque_kgcm": t / (G0 / 100.0)}
