"""Particle dynamics: Newton's second law, friction, inclines, Atwood machine, work, energy, power, impulse,
1-D collisions, restitution, rocket equation, curves, tipping, centre of mass."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, constants, get_table

from . import _refs as R
from ._num import g_input


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="newton_second_law",
    title="Newton's second law F = m a (give any two of force, mass, acceleration)",
    description="Net force, mass and acceleration of a body: give any two, the third is calculated. "
                "Acceleration is also given in g.",
    inputs=[Input("force", "N", "net force (e.g. '20 N', '5 lbf', '2 kgf')", optional=True, aliases=("f",)),
            Input("mass", "kg", "mass", optional=True, gt=0, aliases=("m",)),
            Input("acceleration", "m/s^2", "acceleration (e.g. '3 m/s^2', '0.5 gn')", optional=True,
                  aliases=("a",))],
    outputs=[Output("force", "N", "net force"), Output("mass", "kg", "mass"),
             Output("acceleration", "m/s^2", "acceleration"),
             Output("acceleration_g", "gn", "acceleration in units of standard g")],
    formula=["F = m a", "m = F / a", "a = F / m"],
    assumptions=["inertial reference frame", "constant mass", "F is the NET force"],
    citations=[R.C_NEWTON],
    confidence="high",
    constraints=[Constraint.exactly(2, ["force", "mass", "acceleration"])],
    tags=["newton", "force", "mass", "acceleration", "f = ma", "second law", "thrust"],
    golden=[
        Golden({"force": "20 N", "mass": "4 kg"}, {"acceleration": 5.0}, rel_tol=1e-12,
               source="hand: a = 20/4 = 5 m/s^2", kind="hand"),
        Golden({"force": "1 kgf", "acceleration": "1 gn"}, {"mass": 1.0}, rel_tol=1e-12,
               source="hand: 1 kgf = 9.80665 N; m = 9.80665/9.80665 = 1 kg", kind="hand"),
        Golden({"mass": "1500 kg", "acceleration": "0.3 gn"}, {"force": 4412.9925, "acceleration_g": 0.3},
               rel_tol=1e-9, source="hand: F = 1500*0.3*9.80665 = 4412.9925 N", kind="hand"),
        Golden({"force": "10 N", "acceleration": "0 m/s^2"}, raises="CalculationError",
               source="mass from zero acceleration is undefined -> refused", kind="hand"),
    ],
)
def newton_second_law(force, mass, acceleration):
    if force is None:
        force = mass * acceleration
    elif mass is None:
        if acceleration == 0.0:
            raise ZeroDivisionError
        mass = force / acceleration
        if mass <= 0.0:
            raise RangeError(f"force and acceleration have opposite signs (mass would be {mass:g} kg)",
                             fix="force and acceleration must point the same way", field="force")
    else:
        acceleration = force / mass
    return {"force": force, "mass": mass, "acceleration": acceleration,
            "acceleration_g": acceleration / constants.G0}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="friction_force",
    title="Coulomb friction force F = mu N (static limit or kinetic)",
    description="Dry (Coulomb) friction: the maximum static friction force or the kinetic friction force for a "
                "given friction coefficient and normal force. For coefficients of common material pairs use "
                "dynamics_vibration.friction_material_pair.",
    inputs=[Input("mu", "1", "coefficient of friction (static for the slip limit, kinetic for sliding)", min=0,
                  max=5, soft_max=1.5, soft_note="dry engineering pairs are usually 0.05-1.2",
                  range_note="coefficients above ~5 are not physical for dry contact"),
            Input("normal_force", "N", "normal (clamping) force between the surfaces", min=0,
                  aliases=("normal", "n"))],
    outputs=[Output("friction_force", "N", "friction force mu N")],
    formula=["F_f = mu N"],
    assumptions=["Coulomb friction: force independent of contact area and sliding speed"],
    citations=[R.C_FRICTION],
    confidence="high",
    tags=["friction", "coefficient of friction", "normal force", "static friction", "kinetic friction", "slip",
          "grip", "clamping"],
    golden=[
        Golden({"mu": 0.6, "normal_force": "50 N"}, {"friction_force": 30.0}, rel_tol=1e-12,
               source="hand: F = 0.6*50 = 30 N", kind="hand"),
        Golden({"mu": 0.5, "normal_force": "1 kgf"}, {"friction_force": 4.903325}, rel_tol=1e-12,
               source="hand: N = 1 kgf = 9.80665 N; F = 0.5*9.80665 = 4.903325 N", kind="hand"),
    ],
)
def friction_force(mu, normal_force):
    return {"friction_force": mu * normal_force}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="friction_material_pair",
    title="Friction coefficients of common material pairs and the resulting friction forces",
    description="Looks up approximate static and kinetic friction coefficients of a material pair (steel on "
                "steel, rubber on concrete, Teflon on Teflon, ...) in table dynamics_vibration."
                "friction_coefficients and returns the static-limit and kinetic friction forces for a normal "
                "force. Values are approximate (LOW confidence): use them for first estimates only.",
    inputs=[Input("pair", description="material pair (a row of dynamics_vibration.friction_coefficients)",
                  table="dynamics_vibration.friction_coefficients"),
            Input("normal_force", "N", "normal force between the surfaces", min=0, aliases=("normal",))],
    outputs=[Output("mu_s_min", "1", "static coefficient (low end of the range; 0 if not tabulated)"),
             Output("mu_s_max", "1", "static coefficient (high end of the range; 0 if not tabulated)"),
             Output("mu_k", "1", "kinetic coefficient"),
             Output("static_friction_max_low", "N", "static friction limit using mu_s_min"),
             Output("static_friction_max_high", "N", "static friction limit using mu_s_max"),
             Output("kinetic_friction", "N", "kinetic friction force")],
    formula=["F_s,max = mu_s N", "F_k = mu_k N"],
    assumptions=["Coulomb friction", "clean dry surfaces unless the pair says lubricated",
                 "tabulated coefficients are approximate (source states so)"],
    citations=[R.C_FRICTION, R.C_FRICTION_TABLE],
    confidence="low",
    accuracy="coefficients are approximate; real values vary by +/-50% or more with surface condition",
    tags=["friction", "coefficient of friction", "material pair", "steel", "rubber", "teflon", "ptfe", "wood",
          "ice", "aluminum", "copper", "glass", "lookup"],
    golden=[
        Golden({"pair": "steel_on_steel", "normal_force": "100 N"},
               {"mu_s_min": 0.74, "mu_k": 0.57, "static_friction_max_low": 74.0, "kinetic_friction": 57.0},
               rel_tol=1e-12,
               source="Serway & Jewett 9e Table 5.1: steel on steel mu_s = 0.74, mu_k = 0.57; F = 0.74*100 = 74 N, "
                      "0.57*100 = 57 N", kind="published"),
        Golden({"pair": "wood on wood", "normal_force": "10 N"},
               {"static_friction_max_low": 2.5, "static_friction_max_high": 5.0, "kinetic_friction": 2.0},
               rel_tol=1e-12,
               source="Serway & Jewett 9e Table 5.1: wood on wood mu_s = 0.25-0.5, mu_k = 0.2; F = 2.5-5 N, 2 N",
               kind="published"),
        Golden({"pair": "unobtainium_on_steel", "normal_force": "10 N"}, raises="InputError",
               source="pair not in the table -> refused with the list of rows", kind="hand"),
    ],
)
def friction_material_pair(pair, normal_force):
    t = get_table("dynamics_vibration.friction_coefficients")
    mu_k = t.value("mu_k", {"pair": pair})
    row = t.row({"pair": pair})
    w = []
    lo, hi = row.get("mu_s_min"), row.get("mu_s_max")
    if lo is None or hi is None:
        w.append("no static coefficient is tabulated for this pair: static outputs are reported as 0")
        lo = hi = 0.0
    return {"mu_s_min": lo, "mu_s_max": hi, "mu_k": mu_k, "static_friction_max_low": lo * normal_force,
            "static_friction_max_high": hi * normal_force, "kinetic_friction": mu_k * normal_force,
            "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="incline_block",
    title="Block on an inclined plane with friction: does it slip, and its acceleration",
    description="Block of mass m resting on (or released on) a plane inclined at angle theta with static and "
                "kinetic friction coefficients. Returns the normal force, the gravity component along the slope, "
                "whether it slips, the friction force and the acceleration down the slope. Use mu = 0 for a "
                "frictionless slope.",
    inputs=[Input("mass", "kg", "block mass", gt=0, aliases=("m",)),
            Input("angle", "deg", "incline angle from the horizontal", min=0, max=90),
            Input("mu_s", "1", "coefficient of static friction", min=0, max=5),
            Input("mu_k", "1", "coefficient of kinetic friction", min=0, max=5),
            g_input()],
    outputs=[Output("normal_force", "N", "normal force m g cos(theta)"),
             Output("gravity_along_slope", "N", "component of weight down the slope m g sin(theta)"),
             Output("static_friction_max", "N", "maximum static friction mu_s N"),
             Output("slips", "bool", "true if the block slides (released from rest)"),
             Output("friction_force", "N", "actual friction force (static if holding, kinetic if sliding)"),
             Output("acceleration", "m/s^2", "acceleration down the slope (0 if it holds)"),
             Output("critical_angle", "deg", "angle at which slipping starts, atan(mu_s)")],
    formula=["N = m g cos(theta)", "F_down = m g sin(theta)", "slips if tan(theta) > mu_s",
             "a = g (sin(theta) - mu_k cos(theta))  when sliding"],
    assumptions=["rigid block, no tipping", "Coulomb friction", "released from rest (no initial velocity)"],
    citations=[R.C_INCLINE, R.C_FRICTION],
    confidence="high",
    tags=["incline", "inclined plane", "slope", "ramp", "friction", "slip", "sliding", "angle of repose"],
    golden=[
        Golden({"mass": "10 kg", "angle": "30 deg", "mu_s": 0.6, "mu_k": 0.5},
               {"normal_force": 84.92808026022665, "gravity_along_slope": 49.03325, "slips": False,
                "friction_force": 49.03325, "acceleration": 0.0}, rel_tol=1e-9,
               source="hand: N = 98.0665 cos30 = 84.92808 N; F = 98.0665*0.5 = 49.03325 N; tan30 = 0.577 < 0.6 -> "
                      "holds, static friction = 49.03325 N", kind="hand"),
        Golden({"mass": "10 kg", "angle": "30 deg", "mu_s": 0.2, "mu_k": 0.1},
               {"slips": True, "friction_force": 8.492808026022665, "acceleration": 4.054044197397733},
               rel_tol=1e-9,
               source="hand: tan30 = 0.577 > 0.2 -> slips; F_k = 0.1*84.92808 = 8.49281 N; a = 9.80665*(0.5 - "
                      "0.1*0.8660254) = 4.054044 m/s^2", kind="hand"),
        Golden({"mass": "2 kg", "angle": "30 deg", "mu_s": 0, "mu_k": 0, "g": "9.8 m/s^2"},
               {"acceleration": 4.9}, rel_tol=1e-12,
               source="hand: frictionless incline a = g sin(theta) = 9.8*0.5 = 4.9 m/s^2", kind="hand"),
    ],
)
def incline_block(mass, angle, mu_s, mu_k, g):
    th = math.radians(angle)
    n = mass * g * math.cos(th)
    if angle == 90.0:
        n = 0.0
    fd = mass * g * math.sin(th)
    fsmax = mu_s * n
    w = []
    if mu_k > mu_s:
        w.append("mu_k > mu_s is unusual; check the coefficients")
    slips = fd > fsmax
    if slips:
        fr = mu_k * n
        a = (fd - fr) / mass
        if a < 0:
            a = 0.0
            w.append("kinetic friction exceeds the gravity component: a sliding block would decelerate and stop")
    else:
        fr = fd
        a = 0.0
    return {"normal_force": n, "gravity_along_slope": fd, "static_friction_max": fsmax, "slips": slips,
            "friction_force": fr, "acceleration": a, "critical_angle": math.degrees(math.atan(mu_s)),
            "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="atwood_machine",
    title="Atwood machine: two masses over a pulley (optional pulley inertia)",
    description="Two masses hanging on either side of a pulley (or a hoist / counterweight). Returns the "
                "acceleration and both rope tensions; a pulley with rotational inertia I and radius r adds I/r^2 "
                "to the effective mass. Positive acceleration means m2 descends.",
    inputs=[Input("m1", "kg", "mass on side 1", gt=0), Input("m2", "kg", "mass on side 2", gt=0),
            Input("pulley_inertia", "kg*m^2", "rotational inertia of the pulley about its axle", default=0.0,
                  min=0, default_note="0 = massless pulley"),
            Input("pulley_radius", "m", "pulley radius (needed when pulley_inertia > 0)", optional=True, gt=0),
            g_input()],
    outputs=[Output("acceleration", "m/s^2", "acceleration (positive = m2 moves down)"),
             Output("tension1", "N", "rope tension on the m1 side"),
             Output("tension2", "N", "rope tension on the m2 side")],
    formula=["a = (m2 - m1) g / (m1 + m2 + I / r^2)", "T1 = m1 (g + a)", "T2 = m2 (g - a)"],
    assumptions=["inextensible massless rope that does not slip on the pulley", "frictionless axle"],
    citations=[R.C_ATWOOD],
    confidence="high",
    constraints=[Constraint("pulley_radius given when pulley_inertia > 0",
                            lambda v: v["pulley_inertia"] == 0 or v["pulley_radius"] is not None,
                            fix="give pulley_radius together with pulley_inertia")],
    tags=["atwood", "pulley", "hoist", "counterweight", "tension", "rope", "elevator"],
    golden=[
        Golden({"m1": "2 kg", "m2": "3 kg"}, {"acceleration": 1.96133, "tension1": 23.53596, "tension2": 23.53596},
               rel_tol=1e-9, source="hand: a = (3 - 2) g/5 = 1.96133 m/s^2; T = 2 m1 m2 g/(m1 + m2) = 2.4 g = "
                                    "23.53596 N", kind="hand"),
        Golden({"m1": "2 kg", "m2": "3 kg", "pulley_inertia": "0.01 kg*m^2", "pulley_radius": "0.1 m"},
               {"acceleration": 1.6344416666666666, "tension1": 22.882183333333334, "tension2": 24.516625},
               rel_tol=1e-9, source="hand: I/r^2 = 1 kg; a = g/6 = 1.634442 m/s^2; T1 = 2*(7/6) g = 22.88218 N; "
                                    "T2 = 3*(5/6) g = 24.51663 N", kind="hand"),
    ],
)
def atwood_machine(m1, m2, pulley_inertia, pulley_radius, g):
    extra = pulley_inertia / pulley_radius ** 2 if pulley_inertia > 0 else 0.0
    a = (m2 - m1) * g / (m1 + m2 + extra)
    return {"acceleration": a, "tension1": m1 * (g + a), "tension2": m2 * (g - a)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="work_by_force",
    title="Work done by a constant force W = F d cos(angle)",
    description="Work done by a constant force F acting over a straight displacement d at an angle to the "
                "displacement (0 deg = force along the motion).",
    inputs=[Input("force", "N", "force magnitude", min=0, aliases=("f",)),
            Input("distance", "m", "displacement magnitude", min=0, aliases=("d",)),
            Input("angle", "deg", "angle between force and displacement", default=0.0, min=0, max=180,
                  default_note="0 = force parallel to the displacement")],
    outputs=[Output("work", "J", "work done by the force")],
    formula=["W = F d cos(phi)"],
    assumptions=["constant force", "straight-line displacement"],
    citations=[R.C_WORK],
    confidence="high",
    tags=["work", "energy", "force", "displacement", "joule"],
    golden=[
        Golden({"force": "50 N", "distance": "3 m", "angle": "60 deg"}, {"work": 75.0}, rel_tol=1e-12,
               source="hand: W = 50*3*cos60 = 75 J", kind="hand"),
        Golden({"force": "12 N", "distance": "2.5 m"}, {"work": 30.0}, rel_tol=1e-12,
               source="hand: W = 12*2.5*1 = 30 J", kind="hand"),
    ],
)
def work_by_force(force, distance, angle):
    c = 0.0 if angle == 90.0 else math.cos(math.radians(angle))
    return {"work": force * distance * c}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="kinetic_energy",
    title="Translational kinetic energy KE = m v^2 / 2 (give any two of energy, mass, speed)",
    description="Kinetic energy of a moving mass; give any two of energy, mass and speed, the third is "
                "calculated. For a spinning body use dynamics_vibration.rotational_kinetic_energy.",
    inputs=[Input("energy", "J", "kinetic energy", optional=True, min=0, aliases=("ke",)),
            Input("mass", "kg", "mass", optional=True, gt=0, aliases=("m",)),
            Input("speed", "m/s", "speed", optional=True, min=0, aliases=("v", "velocity"))],
    outputs=[Output("energy", "J", "kinetic energy"), Output("mass", "kg", "mass"), Output("speed", "m/s", "speed")],
    formula=["KE = m v^2 / 2", "v = sqrt(2 KE / m)", "m = 2 KE / v^2"],
    assumptions=["non-relativistic speed", "rigid translation (no rotation)"],
    citations=[R.C_KE],
    confidence="high",
    constraints=[Constraint.exactly(2, ["energy", "mass", "speed"])],
    tags=["kinetic energy", "energy", "speed", "mass", "joule", "impact energy", "car", "vehicle", "moving mass"],
    golden=[
        Golden({"mass": "1000 kg", "speed": "20 m/s"}, {"energy": 200000.0}, rel_tol=1e-12,
               source="hand: KE = 0.5*1000*400 = 2.0e5 J", kind="hand"),
        Golden({"energy": "50 J", "mass": "4 kg"}, {"speed": 5.0}, rel_tol=1e-12,
               source="hand: v = sqrt(2*50/4) = 5 m/s", kind="hand"),
        Golden({"energy": "10 J", "speed": "0 m/s"}, raises="CalculationError",
               source="mass from zero speed is undefined -> refused", kind="hand"),
    ],
)
def kinetic_energy(energy, mass, speed):
    if energy is None:
        energy = 0.5 * mass * speed * speed
    elif speed is None:
        speed = math.sqrt(2.0 * energy / mass)
    else:
        if speed == 0.0:
            raise ZeroDivisionError
        mass = 2.0 * energy / (speed * speed)
        if mass <= 0.0:
            raise RangeError("zero kinetic energy at non-zero speed implies zero mass", fix="check the inputs",
                             field="energy")
    return {"energy": energy, "mass": mass, "speed": speed}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="gravitational_potential_energy",
    title="Gravitational potential energy U = m g h (give any two of energy, mass, height)",
    description="Potential energy gained by raising a mass by a height h near the Earth's surface; give any two "
                "of energy, mass and height.",
    inputs=[Input("energy", "J", "potential energy change", optional=True, aliases=("pe", "u")),
            Input("mass", "kg", "mass", optional=True, gt=0, aliases=("m",)),
            Input("height", "m", "height change (signed)", optional=True, aliases=("h",)),
            g_input()],
    outputs=[Output("energy", "J", "potential energy change"), Output("mass", "kg", "mass"),
             Output("height", "m", "height change")],
    formula=["U = m g h"],
    assumptions=["uniform gravity (height change small compared with the Earth radius)"],
    citations=[R.C_PE],
    confidence="high",
    constraints=[Constraint.exactly(2, ["energy", "mass", "height"])],
    tags=["potential energy", "gravity", "height", "lift", "energy", "joule"],
    golden=[
        Golden({"mass": "2 kg", "height": "5 m"}, {"energy": 98.0665}, rel_tol=1e-12,
               source="hand: U = 2*9.80665*5 = 98.0665 J", kind="hand"),
        Golden({"energy": "1 kWh", "mass": "1000 kg"}, {"height": 367.09783}, rel_tol=1e-7,
               source="hand: h = 3.6e6/(1000*9.80665) = 367.0978 m", kind="hand"),
    ],
)
def gravitational_potential_energy(energy, mass, height, g):
    if energy is None:
        energy = mass * g * height
    elif height is None:
        height = energy / (mass * g)
    else:
        if height == 0.0:
            raise ZeroDivisionError
        mass = energy / (g * height)
        if mass <= 0.0:
            raise RangeError("energy and height have opposite signs", fix="check the signs", field="energy")
    return {"energy": energy, "mass": mass, "height": height}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="power_force_velocity",
    title="Mechanical power P = F v (give any two of power, force, speed)",
    description="Power delivered by a force moving its point of application at speed v along the force "
                "direction (pushing, pulling, lifting at constant speed). Give any two of power, force, speed.",
    inputs=[Input("power", "W", "power", optional=True, aliases=("p",)),
            Input("force", "N", "force along the motion", optional=True, aliases=("f",)),
            Input("speed", "m/s", "speed along the force", optional=True, aliases=("v", "velocity"))],
    outputs=[Output("power", "W", "power"), Output("force", "N", "force"), Output("speed", "m/s", "speed")],
    formula=["P = F v"],
    assumptions=["force parallel to the velocity", "instantaneous (or constant) values"],
    citations=[R.C_POWER],
    confidence="high",
    constraints=[Constraint.exactly(2, ["power", "force", "speed"])],
    tags=["power", "force", "speed", "watt", "pull", "lift", "conveyor", "winch"],
    golden=[
        Golden({"force": "500 N", "speed": "3 m/s"}, {"power": 1500.0}, rel_tol=1e-12,
               source="hand: P = 500*3 = 1500 W", kind="hand"),
        Golden({"power": "1 hp", "speed": "1 ft/s"}, {"force": 2446.521888393275}, rel_tol=1e-9,
               source="hand: 1 hp = 745.69987 W, 1 ft/s = 0.3048 m/s; F = 745.69987/0.3048 = 2446.522 N "
                      "(= 550 lbf)", kind="hand"),
    ],
)
def power_force_velocity(power, force, speed):
    if power is None:
        power = force * speed
    elif force is None:
        if speed == 0.0:
            raise ZeroDivisionError
        force = power / speed
    else:
        if force == 0.0:
            raise ZeroDivisionError
        speed = power / force
    return {"power": power, "force": force, "speed": speed}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="impulse_momentum",
    title="Impulse and momentum: average force, contact time and velocity change",
    description="Impulse-momentum theorem for a body of mass m: J = F_avg dt = m dv. Give the mass and any two "
                "of velocity change, average force and contact duration; the third is calculated.",
    inputs=[Input("mass", "kg", "mass of the body", gt=0, aliases=("m",)),
            Input("delta_v", "m/s", "change of velocity (signed)", optional=True, aliases=("dv",)),
            Input("force", "N", "average force during the contact (signed)", optional=True, aliases=("f",)),
            Input("duration", "s", "contact duration", optional=True, gt=0, aliases=("dt", "time"))],
    outputs=[Output("impulse", "N*s", "impulse J = change of momentum"),
             Output("delta_v", "m/s", "velocity change"), Output("force", "N", "average force"),
             Output("duration", "s", "contact duration")],
    formula=["J = F_avg dt", "J = m dv"],
    assumptions=["constant mass", "F is the time-averaged net force over the contact"],
    citations=[R.C_IMPULSE],
    confidence="high",
    constraints=[Constraint.exactly(2, ["delta_v", "force", "duration"])],
    tags=["impulse", "momentum", "impact force", "collision", "contact time", "average force", "kick", "hit"],
    golden=[
        Golden({"mass": "0.145 kg", "force": "1200 N", "duration": "0.01 s"},
               {"impulse": 12.0, "delta_v": 82.75862068965517}, rel_tol=1e-9,
               source="hand: J = 1200*0.01 = 12 N*s; dv = 12/0.145 = 82.7586 m/s", kind="hand"),
        Golden({"mass": "1000 kg", "delta_v": "-20 m/s", "duration": "0.1 s"},
               {"impulse": -20000.0, "force": -200000.0}, rel_tol=1e-12,
               source="hand: J = 1000*(-20) = -2e4 N*s; F = -2e4/0.1 = -2e5 N", kind="hand"),
        Golden({"mass": "1 kg", "delta_v": "5 m/s", "force": "-5 N"}, raises="RangeError",
               source="force opposite to the velocity change implies negative duration -> refused", kind="hand"),
    ],
)
def impulse_momentum(mass, delta_v, force, duration):
    if delta_v is None:
        imp = force * duration
        delta_v = imp / mass
    elif force is None:
        imp = mass * delta_v
        force = imp / duration
    else:
        imp = mass * delta_v
        if force == 0.0:
            raise ZeroDivisionError
        duration = imp / force
        if duration <= 0.0:
            raise RangeError("the force and the velocity change have opposite signs (negative duration)",
                             fix="give force and delta_v with the same sign", field="force")
    return {"impulse": imp, "delta_v": delta_v, "force": force, "duration": duration}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="collision_1d",
    title="1-D collision of two bodies with restitution e (elastic to perfectly inelastic)",
    description="Central (head-on) collision of two bodies moving along one line. The coefficient of "
                "restitution e sets the type: e = 1 elastic, e = 0 perfectly inelastic (they stick), 0 < e < 1 "
                "partly inelastic. Returns both final velocities, the kinetic energy lost and the impulse.",
    inputs=[Input("m1", "kg", "mass of body 1", gt=0), Input("v1", "m/s", "velocity of body 1 before (signed)"),
            Input("m2", "kg", "mass of body 2", gt=0), Input("v2", "m/s", "velocity of body 2 before (signed)"),
            Input("e", "1", "coefficient of restitution (1 elastic, 0 perfectly inelastic)", min=0, max=1,
                  aliases=("restitution",))],
    outputs=[Output("v1_final", "m/s", "velocity of body 1 after"),
             Output("v2_final", "m/s", "velocity of body 2 after"),
             Output("kinetic_energy_lost", "J", "kinetic energy dissipated"),
             Output("impulse_on_2", "N*s", "impulse delivered to body 2 (= -impulse on body 1)")],
    formula=["v1' = (m1 v1 + m2 v2 - m2 e (v1 - v2)) / (m1 + m2)",
             "v2' = (m1 v1 + m2 v2 + m1 e (v1 - v2)) / (m1 + m2)",
             "dKE = m1 m2 (1 - e^2) (v1 - v2)^2 / (2 (m1 + m2))"],
    assumptions=["central impact along one line", "momentum conserved (no external impulse)",
                 "e = (v2' - v1') / (v1 - v2) (Newton's restitution law)"],
    citations=[R.C_RESTITUTION, R.C_COLLISION],
    confidence="high",
    tags=["collision", "impact", "elastic", "inelastic", "restitution", "momentum", "bounce", "crash"],
    golden=[
        Golden({"m1": "1 kg", "v1": "5 m/s", "m2": "1 kg", "v2": "0 m/s", "e": 1},
               {"v1_final": 0.0, "v2_final": 5.0, "kinetic_energy_lost": 0.0}, rel_tol=1e-12, abs_tol=1e-12,
               source="hand: e = 1, m1 = m2: v1' = (5 - 1*1*5)/2 = 0, v2' = (5 + 5)/2 = 5 m/s (equal masses "
                      "exchange velocities, HRW 10e Sec. 9-9); KE lost = 0", kind="hand"),
        Golden({"m1": "1 kg", "v1": "6 m/s", "m2": "2 kg", "v2": "0 m/s", "e": 0},
               {"v1_final": 2.0, "v2_final": 2.0, "kinetic_energy_lost": 12.0, "impulse_on_2": 4.0},
               rel_tol=1e-12, source="hand: V = 1*6/3 = 2 m/s; KE lost = 18 - 0.5*3*4 = 12 J; J = 2*2 = 4 N*s",
               kind="hand"),
        Golden({"m1": "3 kg", "v1": "4 m/s", "m2": "1 kg", "v2": "-2 m/s", "e": 0.5},
               {"v1_final": 1.75, "v2_final": 4.75}, rel_tol=1e-12,
               source="hand: p = 12 - 2 = 10; v1' = (10 - 1*0.5*6)/4 = 1.75 m/s; v2' = (10 + 3*0.5*6)/4 = 4.75 m/s",
               kind="hand"),
    ],
)
def collision_1d(m1, v1, m2, v2, e):
    p = m1 * v1 + m2 * v2
    m = m1 + m2
    dv = v1 - v2
    v1f = (p - m2 * e * dv) / m
    v2f = (p + m1 * e * dv) / m
    lost = m1 * m2 * (1.0 - e * e) * dv * dv / (2.0 * m)
    w = []
    if dv <= 0:
        w.append("v1 <= v2: the bodies are not approaching each other, so no collision happens in reality")
    return {"v1_final": v1f, "v2_final": v2f, "kinetic_energy_lost": lost, "impulse_on_2": m2 * (v2f - v2),
            "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="restitution_from_bounce",
    title="Coefficient of restitution from drop and rebound heights",
    description="Coefficient of restitution of a body dropped onto a massive rigid surface, from the drop and "
                "rebound heights (a standard bench test). Also returns impact and rebound speeds and the "
                "fraction of energy lost per bounce.",
    inputs=[Input("drop_height", "m", "release height above the surface", gt=0),
            Input("rebound_height", "m", "height reached after the bounce", min=0), g_input()],
    outputs=[Output("e", "1", "coefficient of restitution sqrt(h2/h1)"),
             Output("impact_speed", "m/s", "speed at impact sqrt(2 g h1)"),
             Output("rebound_speed", "m/s", "speed after the bounce sqrt(2 g h2)"),
             Output("energy_loss_fraction", "1", "fraction of kinetic energy lost in the impact, 1 - e^2")],
    formula=["e = v_rebound / v_impact = sqrt(h2 / h1)", "v = sqrt(2 g h)", "loss = 1 - e^2"],
    assumptions=["no air drag", "surface is rigid and much heavier than the body", "no spin"],
    citations=[R.C_RESTITUTION, R.C_FREEFALL],
    confidence="high",
    constraints=[Constraint("rebound_height <= drop_height", lambda v: v["rebound_height"] <= v["drop_height"],
                            fix="a passive bounce cannot rise higher than the drop height")],
    tags=["restitution", "bounce", "rebound", "drop test", "impact", "energy loss", "coefficient of restitution"],
    golden=[
        Golden({"drop_height": "1 m", "rebound_height": "0.36 m"},
               {"e": 0.6, "impact_speed": 4.428690551393267, "rebound_speed": 2.65721433083596,
                "energy_loss_fraction": 0.64}, rel_tol=1e-9,
               source="hand: e = sqrt(0.36) = 0.6; v = sqrt(2*9.80665*1) = 4.428691 m/s; v' = sqrt(2*9.80665*0.36) = "
                      "2.657214 m/s; loss = 1 - 0.36 = 0.64", kind="hand"),
        Golden({"drop_height": "2 m", "rebound_height": "2 m"}, {"e": 1.0, "energy_loss_fraction": 0.0},
               rel_tol=1e-12, abs_tol=1e-12, source="hand: e = sqrt(2/2) = 1 (perfectly elastic)", kind="hand"),
    ],
)
def restitution_from_bounce(drop_height, rebound_height, g):
    e = math.sqrt(rebound_height / drop_height)
    return {"e": e, "impact_speed": math.sqrt(2 * g * drop_height),
            "rebound_speed": math.sqrt(2 * g * rebound_height), "energy_loss_fraction": 1.0 - e * e}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="rocket_delta_v",
    title="Rocket equation (Tsiolkovsky): delta-v from exhaust velocity or Isp and mass ratio",
    description="Ideal velocity change of a rocket (or any reaction-mass thruster) from the effective exhaust "
                "velocity (or specific impulse Isp) and the initial and final masses.",
    inputs=[Input("exhaust_velocity", "m/s", "effective exhaust velocity relative to the rocket", optional=True,
                  gt=0, aliases=("ve",)),
            Input("isp", "s", "specific impulse (exhaust velocity = Isp * g0)", optional=True, gt=0),
            Input("initial_mass", "kg", "mass at ignition (with propellant)", gt=0, aliases=("m0",)),
            Input("final_mass", "kg", "mass at burnout", gt=0, aliases=("mf",))],
    outputs=[Output("delta_v", "m/s", "ideal velocity change"),
             Output("mass_ratio", "1", "initial / final mass"),
             Output("propellant_mass", "kg", "propellant burned"),
             Output("exhaust_velocity", "m/s", "effective exhaust velocity used")],
    formula=["dv = v_e ln(m0 / mf)", "v_e = Isp g0"],
    assumptions=["no gravity or drag losses (ideal delta-v)", "constant exhaust velocity"],
    citations=[R.C_ROCKET],
    confidence="high",
    constraints=[Constraint.exactly(1, ["exhaust_velocity", "isp"]),
                 Constraint("initial_mass > final_mass", lambda v: v["initial_mass"] > v["final_mass"],
                            fix="the initial mass includes the propellant and must exceed the final mass")],
    tags=["rocket", "tsiolkovsky", "delta v", "specific impulse", "isp", "thruster", "propellant", "mass ratio"],
    golden=[
        Golden({"exhaust_velocity": "3000 m/s", "initial_mass": "2.718281828459045 kg", "final_mass": "1 kg"},
               {"delta_v": 3000.0}, rel_tol=1e-12,
               source="hand: mass ratio e -> ln(e) = 1 -> dv = v_e = 3000 m/s (HRW 10e Eq. 9-88)", kind="hand"),
        Golden({"isp": "300 s", "initial_mass": "1000 kg", "final_mass": "400 kg"},
               {"delta_v": 2695.722751720105, "exhaust_velocity": 2941.995, "propellant_mass": 600.0},
               rel_tol=1e-9, source="hand: v_e = 300*9.80665 = 2941.995 m/s; dv = 2941.995*ln(2.5) = "
                                    "2941.995*0.9162907 = 2695.723 m/s", kind="hand"),
    ],
)
def rocket_delta_v(exhaust_velocity, isp, initial_mass, final_mass):
    ve = exhaust_velocity if exhaust_velocity is not None else isp * constants.G0
    mr = initial_mass / final_mass
    return {"delta_v": ve * math.log(mr), "mass_ratio": mr, "propellant_mass": initial_mass - final_mass,
            "exhaust_velocity": ve}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="curve_speed",
    title="Speed limits on a flat or banked curve with friction (no-slip cornering)",
    description="Vehicle or body cornering on a curve of radius r banked at angle theta (0 = flat) with "
                "static friction mu_s: the friction-free design speed, the maximum speed before sliding outward "
                "and the minimum speed before sliding inward.",
    inputs=[Input("radius", "m", "curve radius", gt=0, aliases=("r",)),
            Input("bank_angle", "deg", "bank angle (0 = flat road)", default=0.0, min=0, lt=90,
                  default_note="0 = flat (unbanked) curve"),
            Input("mu_s", "1", "coefficient of static friction (tire/road or contact)", min=0, max=5),
            g_input()],
    outputs=[Output("design_speed", "m/s", "speed needing no friction, sqrt(r g tan(theta))"),
             Output("max_speed", "m/s", "maximum speed before sliding outward"),
             Output("min_speed", "m/s", "minimum speed before sliding inward (0 if it can stand still)")],
    formula=["v_design = sqrt(r g tan(theta))",
             "v_max = sqrt(r g (sin(theta) + mu cos(theta)) / (cos(theta) - mu sin(theta)))",
             "v_min = sqrt(r g (sin(theta) - mu cos(theta)) / (cos(theta) + mu sin(theta)))  (0 if negative)"],
    assumptions=["point mass on a circular path at constant speed", "Coulomb friction", "no tipping/rollover",
                 "no aerodynamic downforce"],
    citations=[R.C_CURVE],
    confidence="high",
    constraints=[Constraint("mu_s * tan(bank_angle) < 1",
                            lambda v: v["mu_s"] * math.tan(math.radians(v["bank_angle"])) < 1.0,
                            fix="with mu_s*tan(theta) >= 1 friction alone prevents outward sliding at any speed "
                                "(no finite maximum); reduce the bank angle or mu_s")],
    tags=["curve", "banked curve", "cornering", "max speed", "friction", "centripetal", "skid", "turn", "track"],
    golden=[
        Golden({"radius": "50 m", "mu_s": 0.8}, {"max_speed": 19.80570624845274, "min_speed": 0.0,
                                                "design_speed": 0.0}, rel_tol=1e-9, abs_tol=1e-12,
               source="hand: flat curve v_max = sqrt(mu r g) = sqrt(0.8*50*9.80665) = 19.80571 m/s", kind="hand"),
        Golden({"radius": "100 m", "bank_angle": "14.036243467926479 deg", "mu_s": 0},
               {"design_speed": 15.657785603334847, "max_speed": 15.657785603334847,
                "min_speed": 15.657785603334847}, rel_tol=1e-9,
               source="hand: tan(theta) = 0.25 -> v = sqrt(100*9.80665*0.25) = 15.65779 m/s (no friction: all "
                      "three equal)", kind="hand"),
        Golden({"radius": "100 m", "bank_angle": "14.036243467926479 deg", "mu_s": 0.2},
               {"max_speed": 21.552854249861884, "min_speed": 6.833617880254451}, rel_tol=1e-9,
               source="hand: v_max^2 = r g (tan + mu)/(1 - mu tan) = 980.665*0.45/0.95 -> 21.55285 m/s; "
                      "v_min^2 = 980.665*0.05/1.05 -> 6.83362 m/s", kind="hand"),
    ],
)
def curve_speed(radius, bank_angle, mu_s, g):
    th = math.radians(bank_angle)
    s, c = math.sin(th), math.cos(th)
    vmax = math.sqrt(radius * g * (s + mu_s * c) / (c - mu_s * s))
    num = s - mu_s * c
    vmin = math.sqrt(radius * g * num / (c + mu_s * s)) if num > 0 else 0.0
    return {"design_speed": math.sqrt(radius * g * math.tan(th)), "max_speed": vmax, "min_speed": vmin}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="tip_over_stability",
    title="Tip-over stability: tipping angle and lateral acceleration to tip; tip or slide first",
    description="Static stability of a rigid body (robot, cart, cabinet, vehicle) standing on a flat surface: "
                "the tilt angle at which it tips over an edge and the lateral acceleration (in g) that tips it, "
                "from the CG height and the horizontal distance from the CG to the tipping edge. With a friction "
                "coefficient it also says whether it slides or tips first.",
    inputs=[Input("cg_height", "m", "height of the centre of gravity above the ground", gt=0, aliases=("h",)),
            Input("edge_distance", "m", "horizontal distance from the CG to the tipping edge (half track / half "
                  "wheelbase for a symmetric base)", gt=0, aliases=("half_track", "b")),
            Input("mu_s", "1", "static friction coefficient at the contact (optional)", optional=True, min=0,
                  max=5)],
    outputs=[Output("tip_angle", "deg", "tilt of the surface at which the body tips, atan(b/h)"),
             Output("tip_lateral_acceleration", "m/s^2", "lateral acceleration that tips it, g b / h"),
             Output("tip_lateral_acceleration_g", "gn", "lateral acceleration to tip, in g"),
             Output("stability_factor", "1", "static stability factor b / h"),
             Output("first_failure", "text", "'tips' or 'slides' first (needs mu_s), else 'not evaluated'")],
    formula=["tan(theta_tip) = b / h", "a_tip = g b / h", "slides first if mu_s < b / h, else tips"],
    assumptions=["rigid body on a rigid flat surface", "quasi-static (no dynamic overshoot or bouncing)",
                 "suspension/tire compliance neglected"],
    citations=[R.C_TIP],
    confidence="high",
    tags=["tipping", "tip over", "rollover", "stability", "center of gravity", "cg height", "robot", "cart",
          "static stability factor", "topple"],
    golden=[
        Golden({"cg_height": "0.5 m", "edge_distance": "0.25 m", "mu_s": 0.3},
               {"tip_angle": 26.56505117707799, "tip_lateral_acceleration": 4.903325,
                "tip_lateral_acceleration_g": 0.5, "stability_factor": 0.5, "first_failure": "slides"},
               rel_tol=1e-9,
               source="hand: atan(0.25/0.5) = 26.5651 deg; a = 9.80665*0.5 = 4.903325 m/s^2 = 0.5 g; "
                      "mu = 0.3 < 0.5 -> slides first", kind="hand"),
        Golden({"cg_height": "1 m", "edge_distance": "0.3 m", "mu_s": 0.8},
               {"stability_factor": 0.3, "first_failure": "tips"}, rel_tol=1e-12,
               source="hand: b/h = 0.3/1 = 0.3; mu = 0.8 > 0.3 -> tips first", kind="hand"),
    ],
)
def tip_over_stability(cg_height, edge_distance, mu_s):
    ssf = edge_distance / cg_height
    if mu_s is None:
        first = "not evaluated (give mu_s)"
    else:
        first = "slides" if mu_s < ssf else "tips"
    return {"tip_angle": math.degrees(math.atan(ssf)), "tip_lateral_acceleration": constants.G0 * ssf,
            "tip_lateral_acceleration_g": ssf, "stability_factor": ssf, "first_failure": first}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="center_of_mass",
    title="Centre of mass (CG) of a set of point masses / parts in 3-D",
    description="Centre of mass of an assembly from the masses of its parts and the coordinates of each part's "
                "own centre of mass (lists of equal length). Omit y or z for 1-D / 2-D problems.",
    inputs=[Input("masses", "kg", "list of part masses", many=True, min_items=1, max_items=1000, gt=0),
            Input("x", "m", "list of part CG x coordinates", many=True, min_items=1, max_items=1000),
            Input("y", "m", "list of part CG y coordinates (optional)", many=True, optional=True, max_items=1000),
            Input("z", "m", "list of part CG z coordinates (optional)", many=True, optional=True, max_items=1000)],
    outputs=[Output("total_mass", "kg", "total mass"), Output("x_cm", "m", "centre of mass x"),
             Output("y_cm", "m", "centre of mass y (0 if y omitted)"),
             Output("z_cm", "m", "centre of mass z (0 if z omitted)")],
    formula=["M = sum m_i", "x_cm = sum(m_i x_i) / M (same for y, z)"],
    assumptions=["each part is represented by its own centre of mass"],
    citations=[R.C_CM],
    confidence="high",
    constraints=[Constraint("all lists have the same length",
                            lambda v: all(v[k] is None or len(v[k]) == len(v["masses"]) for k in ("x", "y", "z")),
                            fix="give one coordinate per mass in each list")],
    tags=["center of mass", "centre of gravity", "cg", "balance point", "assembly", "composite", "robot"],
    golden=[
        Golden({"masses": ["1 kg", "2 kg", "3 kg"], "x": ["0 m", "1 m", "2 m"], "y": ["0 m", "0 m", "3 m"]},
               {"total_mass": 6.0, "x_cm": 1.3333333333333333, "y_cm": 1.5, "z_cm": 0.0}, rel_tol=1e-12,
               abs_tol=1e-15,
               source="hand: x = (0 + 2 + 6)/6 = 1.33333 m; y = (0 + 0 + 9)/6 = 1.5 m", kind="hand"),
        Golden({"masses": ["500 g", "1.5 kg"], "x": ["0 mm", "200 mm"]}, {"x_cm": 0.15}, rel_tol=1e-12,
               source="hand: x = (0.5*0 + 1.5*0.2)/2 = 0.15 m", kind="hand"),
        Golden({"masses": ["1 kg", "2 kg"], "x": ["0 m"]}, raises="InputError",
               source="lists of different lengths -> refused", kind="hand"),
    ],
)
def center_of_mass(masses, x, y, z):
    m = sum(masses)

    def avg(c):
        return 0.0 if c is None else sum(mi * ci for mi, ci in zip(masses, c)) / m
    return {"total_mass": m, "x_cm": avg(x), "y_cm": avg(y), "z_cm": avg(z)}
