"""Drive sizing: gearmotor output and motor requirement, gear ratio / inertia matching, wheeled robot or
vehicle drive (rolling resistance, slope, acceleration, traction), wheel speed, robot-arm joint torque (servo
sizing), hobby-servo speed rating and lead-screw / belt linear axes.
"""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, calculator, constants, convert

from ._refs import GILLESPIE, HD_SELECT, HRW_FORCE, HRW_ROT, MX_EXAMPLE, MX_SELECT, SH_GEARS, SH_SCREW

_RATIO = Input("ratio", "1", "gear reduction ratio i = motor speed / output speed (e.g. 84 for 84:1)", gt=0,
               max=1e6, soft_min=1, soft_note="a ratio below 1 is a speed-up (overdrive)")
_GEFF = Input("efficiency", "1", "transmission efficiency (gearbox datasheet; fraction, e.g. '59 %')", default=1.0,
              default_note="1 = lossless transmission; give the gearbox datasheet efficiency", gt=0, max=1,
              range_note="a fraction between 0 and 1 (pass '80 %' or 0.8)")


def _w(n_rpm: float) -> float:
    return convert(n_rpm, "rpm", "rad/s")


@calculator(
    id="gearmotor_output",
    title="Gearmotor output torque, speed and power from motor torque/speed, ratio and efficiency",
    description="Output-shaft torque, speed and power of a motor driving through a gearbox (or belt/chain "
                "reduction) of given ratio and efficiency.",
    inputs=[Input("motor_torque", "N*m", "motor shaft torque", min=0),
            Input("motor_speed", "rpm", "motor shaft speed", min=0), _RATIO, _GEFF],
    outputs=[Output("output_torque", "N*m", "output torque T_m i eta"),
             Output("output_speed", "rpm", "output speed n_m / i"),
             Output("output_power", "W", "output power"), Output("input_power", "W", "motor (input) power"),
             Output("power_loss", "W", "power lost in the transmission")],
    formula=[("n_out = n_m / i", SH_GEARS), ("T_out = T_m * i * eta", MX_EXAMPLE), "P = T * omega"],
    assumptions=["constant efficiency at this load (gear efficiency varies with load and speed)",
                 "steady speed (no acceleration)"],
    citations=[SH_GEARS, MX_EXAMPLE, HD_SELECT],
    confidence="high",
    tags=["gearmotor", "gearbox", "gear ratio", "output torque", "reduction", "planetary", "speed reducer"],
    golden=[
        Golden({"motor_torque": "9.342 mN*m", "motor_speed": "5040 rpm", "ratio": 84, "efficiency": "59 %"},
               {"output_torque": 0.46298952, "output_speed": 60.0},
               source="hand (maxon Key information p. 43 example: 84:1 gear, 59 %): T = 0.009342*84*0.59 = "
                      "0.46299 N*m; n = 5040/84 = 60 rpm", kind="hand"),
        Golden({"motor_torque": "0.1 N*m", "motor_speed": "3000 rpm", "ratio": 10, "efficiency": "90 %"},
               {"output_torque": 0.9, "output_speed": 300.0, "output_power": 28.27433388,
                "input_power": 31.41592654, "power_loss": 3.141592654},
               source="hand: T = 0.1*10*0.9 = 0.9 N*m; n = 300 rpm; Pout = 0.9*31.4159 = 28.2743 W; Pin = "
                      "0.1*314.159 = 31.4159 W; loss = 3.14159 W", kind="hand"),
    ],
)
def gearmotor_output(motor_torque, motor_speed, ratio, efficiency):
    to = motor_torque * ratio * efficiency
    no = motor_speed / ratio
    po = to * _w(no)
    pi_ = motor_torque * _w(motor_speed)
    return {"output_torque": to, "output_speed": no, "output_power": po, "input_power": pi_,
            "power_loss": pi_ - po}


@calculator(
    id="gearmotor_motor_requirement",
    title="Motor torque, speed and power needed to drive a load through a gearbox",
    description="Torque, speed and power the motor must deliver to drive a load torque at a load speed through a "
                "reduction of given ratio and efficiency (load data referred to the motor shaft).",
    inputs=[Input("load_torque", "N*m", "torque required at the output (load) shaft", min=0),
            Input("load_speed", "rpm", "speed required at the output shaft", min=0), _RATIO, _GEFF],
    outputs=[Output("motor_torque", "N*m", "required motor torque T_L / (i eta)"),
             Output("motor_speed", "rpm", "required motor speed n_L i"),
             Output("motor_power", "W", "required motor output power"),
             Output("load_power", "W", "mechanical power at the load")],
    formula=[("T_m = T_L / (i * eta)", MX_EXAMPLE), ("n_m = n_L * i", SH_GEARS), "P = T * omega"],
    assumptions=["constant efficiency", "steady speed; for acceleration add the inertia torque "
                                       "(motor_acceleration_torque)"],
    citations=[MX_SELECT, MX_EXAMPLE, SH_GEARS],
    confidence="high",
    tags=["gearmotor", "motor sizing", "gear ratio", "required torque", "load torque", "robot", "winch"],
    golden=[
        Golden({"load_torque": "463 mN*m", "load_speed": "60 rpm", "ratio": 84, "efficiency": "59 %"},
               {"motor_torque": 0.009342211461, "motor_speed": 5040.0, "motor_power": 4.930703046},
               source="hand (load point and gear of the maxon Key information pp. 42-43 example): T_m = "
                      "0.463/(84*0.59) = 9.3422 mN*m; n_m = 60*84 = 5040 rpm; P = 0.0093422*527.788 = 4.9307 W",
               kind="hand"),
        Golden({"load_torque": "2 N*m", "load_speed": "30 rpm", "ratio": 50, "efficiency": "80 %"},
               {"motor_torque": 0.05, "motor_speed": 1500.0, "motor_power": 7.853981634, "load_power": 6.283185307},
               source="hand: T_m = 2/(50*0.8) = 0.05 N*m; n_m = 1500 rpm; P_m = 0.05*157.08 = 7.854 W; P_L = "
                      "2*3.14159 = 6.2832 W", kind="hand"),
    ],
)
def gearmotor_motor_requirement(load_torque, load_speed, ratio, efficiency):
    tm = load_torque / (ratio * efficiency)
    nm = load_speed * ratio
    return {"motor_torque": tm, "motor_speed": nm, "motor_power": tm * _w(nm), "load_power": load_torque *
            _w(load_speed)}


@calculator(
    id="gear_inertia_matching",
    title="Reflected load inertia through a gear ratio and the optimal (inertia-matched) ratio",
    description="Load inertia reflected to the motor shaft through a reduction, the total inertia the motor "
                "accelerates, the load-to-motor inertia ratio, and the gear ratio sqrt(J_L / J_M) that gives the "
                "highest load acceleration for a given motor torque.",
    inputs=[Input("load_inertia", "kg*m^2", "load inertia at the output shaft", gt=0),
            Input("motor_inertia", "kg*m^2", "motor rotor (plus gearhead input) inertia", gt=0), _RATIO],
    outputs=[Output("reflected_inertia", "kg*m^2", "load inertia seen at the motor J_L / i^2"),
             Output("total_inertia", "kg*m^2", "J_M + J_L / i^2"),
             Output("inertia_ratio", "1", "reflected load inertia / motor inertia"),
             Output("optimal_ratio", "1", "ratio for maximum load acceleration sqrt(J_L / J_M)")],
    formula=["J_ref = J_L / i^2  (equal kinetic energy: J_L w_L^2 = J_ref (i w_L)^2)",
             "alpha_L = i T_m / (J_M i^2 + J_L)  is maximal at  i_opt = sqrt(J_L / J_M)"],
    assumptions=["rigid, lossless transmission (efficiency and backlash neglected)", "gearbox inertia lumped "
                                                                                     "into motor_inertia"],
    citations=[HRW_ROT, SH_GEARS, HD_SELECT],
    confidence="high",
    tags=["inertia matching", "reflected inertia", "gear ratio", "optimal ratio", "servo sizing", "inertia ratio"],
    golden=[
        Golden({"load_inertia": "130000 g*cm^2", "motor_inertia": "1e-6 kg*m^2", "ratio": 84},
               {"reflected_inertia": 1.842403628e-6, "total_inertia": 2.842403628e-6, "inertia_ratio": 1.842403628,
                "optimal_ratio": 114.0175425},
               source="hand: 0.013/84^2 = 0.013/7056 = 1.8424e-6 kg*m^2; total = 2.8424e-6; ratio = 1.8424; "
                      "i_opt = sqrt(0.013/1e-6) = 114.018", kind="hand"),
        Golden({"load_inertia": "0.04 kg*m^2", "motor_inertia": "0.001 kg*m^2", "ratio": 4},
               {"reflected_inertia": 0.0025, "total_inertia": 0.0035, "inertia_ratio": 2.5,
                "optimal_ratio": 6.32455532},
               source="hand: 0.04/16 = 0.0025; 0.001 + 0.0025 = 0.0035; 2.5; sqrt(40) = 6.32456", kind="hand"),
    ],
)
def gear_inertia_matching(load_inertia, motor_inertia, ratio):
    jr = load_inertia / ratio ** 2
    return {"reflected_inertia": jr, "total_inertia": motor_inertia + jr, "inertia_ratio": jr / motor_inertia,
            "optimal_ratio": math.sqrt(load_inertia / motor_inertia)}


# =============================================================================================================
@calculator(
    id="wheel_drive_sizing",
    title="Wheeled robot / vehicle drive sizing: force, wheel torque, rpm and power (slope, accel)",
    description="Tractive force to overcome rolling resistance, a slope and an acceleration, and the resulting "
                "torque per driven wheel, wheel rpm, power at the wheels and motor output power per wheel. "
                "Optionally checks traction (wheel slip) with a tyre friction coefficient.",
    inputs=[
        Input("mass", "kg", "total vehicle mass including payload", gt=0),
        Input("wheel_diameter", "m", "driven wheel diameter (e.g. '100 mm')", gt=0),
        Input("driven_wheels", "1", "number of driven (motorised) wheels sharing the force", integer=True, min=1,
              max=100),
        Input("speed", "m/s", "travel speed (e.g. '0.5 m/s', '5 km/h')", min=0),
        Input("rolling_coefficient", "1", "rolling resistance coefficient f_r of the wheel on the surface", min=0,
              max=0.5, range_note="rolling resistance coefficients above 0.5 are not rolling"),
        Input("acceleration", "m/s^2", "required acceleration", default=0.0, min=0,
              default_note="0 = constant speed"),
        Input("slope", "deg", "slope (grade) angle to climb", default=0.0, min=0, max=60,
              default_note="0 = level ground", range_note="above 60 deg wheels cannot climb by friction"),
        _GEFF,
        Input("friction_coefficient", "1", "tyre-ground friction coefficient for a traction check, optional",
              optional=True, gt=0, max=3),
        Input("drive_weight_fraction", "1", "fraction of the weight carried by the driven wheels (traction check)",
              default=1.0, gt=0, max=1, default_note="1 = all weight on driven wheels (all-wheel drive); use the "
                                                     "actual weight distribution otherwise"),
    ],
    outputs=[
        Output("rolling_force", "N", "rolling resistance f_r m g cos(slope)"),
        Output("grade_force", "N", "slope force m g sin(slope)"),
        Output("acceleration_force", "N", "inertial force m a"),
        Output("total_force", "N", "total tractive force"),
        Output("wheel_torque", "N*m", "torque at EACH driven wheel F r / n"),
        Output("wheel_speed", "rpm", "wheel speed v / (pi d)"),
        Output("wheel_power", "W", "total power at the wheels F v"),
        Output("motor_power", "W", "output power of EACH motor F v / (n eta)"),
    ],
    formula=[("F_roll = f_r m g cos(theta)", GILLESPIE), ("F_grade = m g sin(theta)", GILLESPIE),
             ("F_acc = m a", HRW_FORCE), "F = F_roll + F_grade + F_acc", "T_wheel = F (d/2) / n",
             "n_wheel = v / (pi d)", "P = F v; P_motor = F v / (n eta)",
             ("traction limit: F <= mu * m g cos(theta) * drive_weight_fraction", HRW_FORCE)],
    assumptions=["aerodynamic drag neglected (fine for slow robots; add it for cars)", "rotating-wheel inertia "
                 "neglected in the acceleration force", "force shared equally by the driven wheels",
                 "g = 9.80665 m/s^2"],
    citations=[GILLESPIE, HRW_FORCE, HRW_ROT],
    confidence="high",
    tags=["robot drive", "wheel torque", "rolling resistance", "slope", "incline", "hill climbing", "rover",
          "motor sizing", "tractive force", "wheel rpm", "traction"],
    golden=[
        Golden({"mass": "10 kg", "wheel_diameter": "100 mm", "driven_wheels": 2, "speed": "0.5 m/s",
                "rolling_coefficient": 0.02, "acceleration": "0.5 m/s^2", "slope": "10 deg", "efficiency": "80 %"},
               {"rolling_force": 1.93153299, "grade_force": 17.02906902, "acceleration_force": 5.0,
                "total_force": 23.96060201, "wheel_torque": 0.5990150501, "wheel_speed": 95.49296586,
                "wheel_power": 11.980301, "motor_power": 7.487688127},
               source="hand: Froll = 0.02*10*9.80665*cos10 = 1.93153 N; Fg = 98.0665*sin10 = 17.0291 N; Fa = 5 N; F = "
                      "23.9606 N; T = 23.9606*0.05/2 = 0.599015 N*m; n = 0.5/(pi*0.1)*60 = 95.493 rpm; P = 11.9803 W; "
                      "Pm = 11.9803/(2*0.8) = 7.48769 W", kind="hand"),
        Golden({"mass": "20 kg", "wheel_diameter": "0.15 m", "driven_wheels": 4, "speed": "1 m/s",
                "rolling_coefficient": 0.015},
               {"total_force": 2.941995, "wheel_torque": 0.05516240625, "wheel_speed": 127.3239545,
                "wheel_power": 2.941995, "motor_power": 0.73549875},
               source="hand: F = 0.015*20*9.80665 = 2.941995 N; T = 2.941995*0.075/4 = 0.0551624 N*m; n = "
                      "1/(pi*0.15)*60 = 127.324 rpm; P = 2.942 W; Pm = 2.942/4 = 0.7355 W", kind="hand"),
    ],
)
def wheel_drive_sizing(mass, wheel_diameter, driven_wheels, speed, rolling_coefficient, acceleration, slope,
                       efficiency, friction_coefficient, drive_weight_fraction):
    th = math.radians(slope)
    w = mass * constants.G0
    fr = rolling_coefficient * w * math.cos(th)
    fg = w * math.sin(th)
    fa = mass * acceleration
    f = fr + fg + fa
    warn = []
    if friction_coefficient is not None:
        avail = friction_coefficient * w * math.cos(th) * drive_weight_fraction
        if f > avail:
            warn.append(f"WHEEL SLIP: required tractive force {f:.4g} N exceeds the traction limit {avail:.4g} N "
                        f"(mu = {friction_coefficient:g}); reduce acceleration/slope or put more weight on the "
                        "driven wheels")
    p = f * speed
    return {"rolling_force": fr, "grade_force": fg, "acceleration_force": fa, "total_force": f,
            "wheel_torque": f * wheel_diameter / 2.0 / driven_wheels,
            "wheel_speed": speed / (math.pi * wheel_diameter) * 60.0, "wheel_power": p,
            "motor_power": p / (driven_wheels * efficiency), "_warnings": warn}


@calculator(
    id="wheel_speed",
    title="Wheel rpm and ground speed from motor rpm, gear ratio and wheel diameter",
    description="Wheel speed and linear (ground or belt) speed of a wheel driven by a motor through a reduction.",
    inputs=[Input("motor_speed", "rpm", "motor speed", min=0),
            Input("ratio", "1", "reduction ratio motor/wheel (1 = direct drive)", default=1.0, gt=0,
                  default_note="1 = wheel mounted directly on the motor shaft"),
            Input("wheel_diameter", "m", "wheel diameter", gt=0)],
    outputs=[Output("wheel_speed", "rpm", "wheel speed n_m / i"),
             Output("linear_speed", "m/s", "linear speed pi d n_wheel / 60")],
    formula=[("n_w = n_m / i", SH_GEARS), ("v = omega r = pi d n_w / 60", HRW_ROT)],
    assumptions=["no wheel slip"],
    citations=[HRW_ROT, SH_GEARS],
    confidence="high",
    tags=["wheel speed", "ground speed", "rpm to m/s", "robot speed", "top speed", "gear ratio"],
    golden=[
        Golden({"motor_speed": "3000 rpm", "ratio": 30, "wheel_diameter": "65 mm"},
               {"wheel_speed": 100.0, "linear_speed": 0.3403392041},
               source="hand: 3000/30 = 100 rpm; v = pi*0.065*100/60 = 0.340339 m/s", kind="hand"),
        Golden({"motor_speed": "5000 rpm", "wheel_diameter": "0.1 m"}, {"linear_speed": 26.17993878},
               source="hand: v = pi*0.1*5000/60 = 26.1799 m/s", kind="hand"),
    ],
)
def wheel_speed(motor_speed, ratio, wheel_diameter):
    nw = motor_speed / ratio
    return {"wheel_speed": nw, "linear_speed": math.pi * wheel_diameter * nw / 60.0}


# =============================================================================================================
@calculator(
    id="robot_arm_joint_torque",
    title="Robot arm / servo joint torque: gravity holding torque plus inertial torque",
    description="Torque at a rotary joint lifting a uniform link with a payload at its tip: gravity torque at the "
                "given arm angle plus the torque to give the arm an angular acceleration. Use it to size servos "
                "(result in N*m; ask for kgf*cm with output_units for hobby-servo ratings).",
    inputs=[
        Input("link_length", "m", "joint axis to payload (link length)", gt=0),
        Input("link_mass", "kg", "mass of the link itself (uniform, centre of mass at L/2)", min=0),
        Input("payload_mass", "kg", "payload (plus gripper/next servo) mass at the tip", min=0),
        Input("angle", "deg", "arm angle from horizontal", default=0.0, min=-90, max=90,
              default_note="0 = arm horizontal, the worst case for gravity torque"),
        Input("angular_acceleration", "rad/s^2", "required angular acceleration of the joint", default=0.0, min=0,
              default_note="0 = static holding torque only"),
    ],
    outputs=[Output("gravity_torque", "N*m", "gravity torque g cos(angle) (m_link L/2 + m_payload L)"),
             Output("inertia", "kg*m^2", "arm inertia about the joint m_link L^2/3 + m_payload L^2"),
             Output("inertial_torque", "N*m", "torque for the angular acceleration J alpha"),
             Output("total_torque", "N*m", "gravity + inertial torque")],
    formula=[("tau_g = g cos(angle) (m_link L/2 + m_payload L)", HRW_ROT),
             ("J = m_link L^2 / 3 + m_payload L^2  (rod about its end + point mass)", HRW_ROT),
             ("tau_a = J alpha", HRW_ROT), "tau = tau_g + tau_a"],
    assumptions=["uniform link, payload as a point mass at the tip", "joint friction and the inertia of further "
                 "links beyond the payload neglected", "g = 9.80665 m/s^2"],
    citations=[HRW_ROT],
    confidence="high",
    tags=["robot arm", "joint torque", "servo torque", "servo sizing", "kg cm", "holding torque", "manipulator"],
    golden=[
        Golden({"link_length": "200 mm", "link_mass": "100 g", "payload_mass": "500 g"},
               {"gravity_torque": "11 kgf*cm", "inertia": 0.02133333333, "total_torque": 1.0787315},
               source="hand: tau = 9.80665*(0.1*0.1 + 0.5*0.2) = 9.80665*0.11 = 1.07873 N*m = 0.11 kgf*m = 11 kgf*cm; "
                      "J = 0.1*0.04/3 + 0.5*0.04 = 0.021333", kind="hand"),
        Golden({"link_length": "0.3 m", "link_mass": "0.2 kg", "payload_mass": "1 kg", "angle": "30 deg",
                "angular_acceleration": "2 rad/s^2"},
               {"gravity_torque": 2.802626649, "inertia": 0.096, "inertial_torque": 0.192, "total_torque": 2.994626649},
               source="hand: tau_g = 9.80665*cos30*(0.2*0.15 + 1*0.3) = 9.80665*0.866025*0.33 = 2.80263 N*m; J = "
                      "0.2*0.09/3 + 0.09 = 0.096; tau_a = 0.192; total 2.99463 N*m", kind="hand"),
    ],
)
def robot_arm_joint_torque(link_length, link_mass, payload_mass, angle, angular_acceleration):
    tg = constants.G0 * math.cos(math.radians(angle)) * (link_mass * link_length / 2.0 + payload_mass * link_length)
    j = link_mass * link_length ** 2 / 3.0 + payload_mass * link_length ** 2
    ta = j * angular_acceleration
    return {"gravity_torque": tg, "inertia": j, "inertial_torque": ta, "total_torque": tg + ta}


@calculator(
    id="servo_speed",
    title="Hobby servo speed rating (s per 60 deg) to deg/s, rad/s and rpm",
    description="Angular speed from a servo transit-time rating such as '0.12 s/60 deg' (or any angle and time).",
    inputs=[Input("transit_time", "s", "time to rotate through the rated angle (e.g. '0.12 s')", gt=0),
            Input("angle", "deg", "angle of the rating", default=60.0, gt=0, max=3600,
                  default_note="hobby servo datasheets quote the no-load transit time for 60 deg")],
    outputs=[Output("angular_speed", "rad/s", "average angular speed"),
             Output("degrees_per_second", "deg/s", "average angular speed in deg/s"),
             Output("speed", "rpm", "average angular speed in rpm")],
    formula=[("omega = angle / transit_time", HRW_ROT)],
    assumptions=["no-load rating; speed drops under load", "average speed including acceleration"],
    citations=[HRW_ROT],
    confidence="high",
    tags=["servo", "servo speed", "s/60", "hobby servo", "angular speed", "rpm"],
    golden=[
        Golden({"transit_time": "0.12 s"}, {"degrees_per_second": 500.0, "angular_speed": 8.726646260,
                                            "speed": 83.33333333},
               source="hand: 60/0.12 = 500 deg/s = 8.72665 rad/s = 500/360*60 = 83.333 rpm", kind="hand"),
        Golden({"transit_time": "0.2 s", "angle": "90 deg"}, {"degrees_per_second": 450.0, "speed": 75.0},
               source="hand: 90/0.2 = 450 deg/s = 450/360*60 = 75 rpm", kind="hand"),
    ],
)
def servo_speed(transit_time, angle):
    w = convert(angle, "deg", "rad") / transit_time
    return {"angular_speed": w, "degrees_per_second": angle / transit_time, "speed": convert(w, "rad/s", "rpm")}


@calculator(
    id="linear_axis_drive",
    title="Lead screw or belt linear axis: motor torque, rpm and power for a force and speed",
    description="Motor torque and speed needed to push a linear axis with a force at a speed, through a lead "
                "screw (give lead and screw efficiency) or a belt/pulley/rack (give pulley pitch diameter).",
    inputs=[
        Input("force", "N", "axial force on the carriage (load + friction + m a)", min=0),
        Input("linear_speed", "m/s", "carriage speed (e.g. '50 mm/s')", min=0),
        Input("lead", "m", "screw lead = travel per revolution (e.g. '8 mm'); give this OR pulley_diameter",
              optional=True, gt=0),
        Input("pulley_diameter", "m", "pitch diameter of the belt pulley or pinion (e.g. '12.73 mm'); give this OR "
                                      "lead", optional=True, gt=0),
        Input("efficiency", "1", "screw or belt drive efficiency (datasheet; fraction)", default=1.0, gt=0, max=1,
              default_note="1 = lossless; screw efficiency varies widely with screw type and friction - give it"),
    ],
    outputs=[Output("motor_torque", "N*m", "required motor torque"), Output("motor_speed", "rpm", "motor speed"),
             Output("output_power", "W", "mechanical power at the carriage F v"),
             Output("input_power", "W", "motor output power")],
    formula=[("lead screw: T = F l / (2 pi eta)  (from e = F l / (2 pi T))", SH_SCREW),
             ("belt / rack: T = F (D/2) / eta", HRW_ROT), "n = v / l (screw) or v / (pi D) (belt)", "P = F v"],
    assumptions=["steady speed (add m a to force for acceleration)", "screw/belt inertia neglected",
                 "efficiency includes thread and bearing friction"],
    citations=[SH_SCREW, HRW_ROT],
    confidence="high",
    tags=["lead screw", "ball screw", "belt drive", "linear actuator", "cnc", "3d printer", "stepper torque",
          "axis", "rack and pinion"],
    constraints=[Constraint.exactly(1, ["lead", "pulley_diameter"])],
    golden=[
        Golden({"force": "100 N", "linear_speed": "50 mm/s", "lead": "8 mm", "efficiency": "30 %"},
               {"motor_torque": 0.4244131816, "motor_speed": 375.0, "output_power": 5.0,
                "input_power": 16.66666667},
               source="hand: T = 100*0.008/(2*pi*0.3) = 0.424413 N*m; n = 0.05/0.008 = 6.25 rev/s = 375 rpm; "
                      "P = 100*0.05 = 5 W; Pin = 5/0.3 = 16.667 W", kind="hand"),
        Golden({"force": "20 N", "linear_speed": "0.2 m/s", "pulley_diameter": "20 mm", "efficiency": "90 %"},
               {"motor_torque": 0.2222222222, "motor_speed": 190.9859317, "output_power": 4.0,
                "input_power": 4.444444444},
               source="hand: T = 20*0.01/0.9 = 0.22222 N*m; n = 0.2/(pi*0.02) = 3.1831 rev/s = 190.986 rpm; "
                      "P = 4 W; Pin = 4/0.9 = 4.4444 W", kind="hand"),
    ],
)
def linear_axis_drive(force, linear_speed, lead, pulley_diameter, efficiency):
    if lead is not None:
        t = force * lead / (2.0 * math.pi * efficiency)
        rev_s = linear_speed / lead
    else:
        t = force * pulley_diameter / 2.0 / efficiency
        rev_s = linear_speed / (math.pi * pulley_diameter)
    p = force * linear_speed
    return {"motor_torque": t, "motor_speed": rev_s * 60.0, "output_power": p, "input_power": p / efficiency}
