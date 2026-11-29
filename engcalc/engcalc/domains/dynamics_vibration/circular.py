"""Circular motion kinematics: speed / rpm / period / centripetal acceleration, and point acceleration on a
rotating body."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, calculator, constants

from . import _refs as R


@calculator(
    id="circular_motion",
    title="Uniform circular motion: speed, rpm, period and centripetal acceleration",
    description="A point moving on a circle of radius r at constant speed. Give exactly one of tangential "
                "speed, angular speed (rad/s or rpm) or period; returns all of them plus the centripetal "
                "acceleration (also in g). For the force on a mass use dynamics_vibration.centripetal_force.",
    inputs=[Input("radius", "m", "radius of the circle", gt=0, aliases=("r",)),
            Input("speed", "m/s", "tangential speed", optional=True, gt=0, aliases=("v",)),
            Input("omega", "rad/s", "angular speed (e.g. '3000 rpm')", optional=True, gt=0,
                  aliases=("rpm", "angular_speed")),
            Input("period", "s", "time for one revolution", optional=True, gt=0)],
    outputs=[Output("speed", "m/s", "tangential speed"), Output("omega", "rad/s", "angular speed"),
             Output("rpm", "rpm", "angular speed in revolutions per minute"),
             Output("frequency", "Hz", "revolutions per second"), Output("period", "s", "period"),
             Output("centripetal_acceleration", "m/s^2", "centripetal acceleration"),
             Output("centripetal_acceleration_g", "gn", "centripetal acceleration in units of standard g")],
    formula=["v = omega r", "a_c = v^2 / r = omega^2 r", "T = 2 pi r / v = 2 pi / omega", "f = 1 / T"],
    assumptions=["constant speed on a circle of fixed radius"],
    citations=[R.C_CIRC, R.C_ROTLIN],
    confidence="high",
    constraints=[Constraint.exactly(1, ["speed", "omega", "period"])],
    tags=["circular motion", "centripetal acceleration", "rpm", "tangential speed", "rim speed", "surface speed",
          "period", "g force", "angular velocity", "rotation"],
    golden=[
        Golden({"radius": "0.1 m", "omega": "3000 rpm"},
               {"speed": 31.41592653589793, "centripetal_acceleration": 9869.604401089358,
                "centripetal_acceleration_g": 1006.4195623469135, "frequency": 50.0}, rel_tol=1e-9,
               source="hand: omega = 3000*2 pi/60 = 314.159 rad/s; v = 31.4159 m/s; a = 314.159^2*0.1 = 9869.60 "
                      "m/s^2 = 9869.604/9.80665 = 1006.4196 g; f = 50 Hz", kind="hand"),
        Golden({"radius": "2 m", "speed": "4 m/s"},
               {"centripetal_acceleration": 8.0, "omega": 2.0, "period": 3.141592653589793}, rel_tol=1e-12,
               source="hand: a = 16/2 = 8 m/s^2; omega = 4/2 = 2 rad/s; T = 2 pi/2 = pi s", kind="hand"),
        Golden({"radius": "1 m", "period": "0 s"}, raises="RangeError", source="zero period refused",
               kind="hand"),
    ],
)
def circular_motion(radius, speed, omega, period):
    if speed is not None:
        omega = speed / radius
    elif period is not None:
        omega = 2.0 * math.pi / period
    a = omega * omega * radius
    return {"speed": omega * radius, "omega": omega, "rpm": omega * 60.0 / (2.0 * math.pi),
            "frequency": omega / (2.0 * math.pi), "period": 2.0 * math.pi / omega,
            "centripetal_acceleration": a, "centripetal_acceleration_g": a / constants.G0}


@calculator(
    id="rotating_point_acceleration",
    title="Acceleration of a point on a rotating body: tangential, centripetal and total",
    description="A point at radius r on a body rotating with angular speed omega and angular acceleration alpha "
                "(e.g. a robot arm tip during a speed ramp): tangential, centripetal and total acceleration.",
    inputs=[Input("radius", "m", "distance of the point from the rotation axis", min=0, aliases=("r",)),
            Input("omega", "rad/s", "angular speed at the instant (e.g. '60 rpm')"),
            Input("alpha", "rad/s^2", "angular acceleration at the instant", default=0.0,
                  default_note="0 = constant angular speed")],
    outputs=[Output("tangential_acceleration", "m/s^2", "tangential acceleration alpha r"),
             Output("centripetal_acceleration", "m/s^2", "centripetal (radial) acceleration omega^2 r"),
             Output("total_acceleration", "m/s^2", "magnitude of the total acceleration"),
             Output("total_acceleration_g", "gn", "total acceleration in g"),
             Output("angle_from_radius", "deg", "angle of the total acceleration from the inward radius"),
             Output("speed", "m/s", "tangential speed omega r")],
    formula=["a_t = alpha r", "a_r = omega^2 r", "a = sqrt(a_t^2 + a_r^2)", "angle = atan(|a_t| / a_r)"],
    assumptions=["rigid body rotating about a fixed axis"],
    citations=[R.C_ROTLIN],
    confidence="high",
    tags=["tangential acceleration", "centripetal", "angular acceleration", "robot arm", "rotating", "point"],
    golden=[
        Golden({"radius": "0.5 m", "omega": "4 rad/s", "alpha": "6 rad/s^2"},
               {"tangential_acceleration": 3.0, "centripetal_acceleration": 8.0,
                "total_acceleration": 8.54400374531753, "angle_from_radius": 20.556045219583467}, rel_tol=1e-9,
               source="hand: a_t = 6*0.5 = 3; a_r = 16*0.5 = 8; a = sqrt(9 + 64) = 8.544004 m/s^2; "
                      "angle = atan(3/8) = 20.5560 deg", kind="hand"),
        Golden({"radius": "1 m", "omega": "0 rad/s", "alpha": "9.80665 rad/s^2"},
               {"total_acceleration_g": 1.0, "angle_from_radius": 90.0}, rel_tol=1e-12,
               source="hand: a_t = 9.80665*1 = 9.80665 m/s^2 = 1 g; a_r = 0 -> angle 90 deg", kind="hand"),
    ],
)
def rotating_point_acceleration(radius, omega, alpha):
    at = alpha * radius
    ar = omega * omega * radius
    a = math.hypot(at, ar)
    if a == 0.0:
        ang = 0.0
    else:
        ang = math.degrees(math.atan2(abs(at), ar))
    return {"tangential_acceleration": at, "centripetal_acceleration": ar, "total_acceleration": a,
            "total_acceleration_g": a / constants.G0, "angle_from_radius": ang, "speed": omega * radius}

