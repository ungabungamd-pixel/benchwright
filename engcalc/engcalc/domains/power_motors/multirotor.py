"""Rotor and propeller calculators for drones and other multirotors: hover power from momentum theory, static
propeller thrust and power from C_T / C_P, and the thrust-to-weight margin of a multirotor.

Thrust in N (pass '800 gf' or '0.8 kgf' as you like), diameters in m (pass '10 in'), power in W.
"""
from __future__ import annotations

import math

from engcalc.core import Golden, Input, Output, calculator

from ._refs import HRW_FORCE, LEISHMAN, MCCORMICK_PROP, UIUC_PROPDB

G0 = 9.80665


def _rho() -> Input:
    return Input("air_density", "kg/m^3", "air density (sea level ISA 1.225 kg/m^3; fluids.standard_atmosphere gives "
                                          "it at altitude)", default=1.225, gt=0, max=2.0,
                 default_note="ISA sea level, 15 degC", range_note="air is below 2 kg/m^3 at any realistic condition")


# =============================================================================================================
@calculator(
    id="rotor_hover_power",
    title="Rotor / propeller hover power from momentum theory (with figure of merit)",
    description="Induced velocity, disk loading and power to hover for one rotor or propeller producing a thrust, "
                "and the total for a multirotor. Ideal power from actuator-disk momentum theory; shaft power = "
                "ideal / figure of merit.",
    inputs=[
        Input("thrust", "N", "thrust each rotor must produce (for hover: weight / number of rotors)", gt=0),
        Input("rotor_diameter", "m", "rotor or propeller diameter (e.g. '10 in')", gt=0, max=30,
              range_note="above 30 m is a full-size helicopter rotor; check the units"),
        Input("rotors", "1", "number of rotors sharing the load", integer=True, min=1, max=64, default=1,
              default_note="a single rotor"),
        Input("figure_of_merit", "1", "rotor figure of merit FM (small drone propellers ~0.5-0.7, helicopter rotors "
                                      "~0.7-0.8)", default=0.6, gt=0, max=0.9,
              default_note="typical small fixed-pitch propeller (UIUC static data: FM ~0.5-0.7)",
              range_note="FM above 0.9 has never been measured on a real rotor"),
        _rho(),
    ],
    outputs=[
        Output("disk_area", "m^2", "A = pi D^2 / 4 per rotor"),
        Output("disk_loading", "N/m^2", "T / A"),
        Output("induced_velocity", "m/s", "v_h = sqrt(T / (2 rho A))"),
        Output("ideal_power", "W", "P_ideal = T v_h per rotor"),
        Output("shaft_power", "W", "P_shaft = P_ideal / FM per rotor"),
        Output("total_shaft_power", "W", "rotors x P_shaft"),
        Output("power_loading", "N/W", "T / P_shaft (thrust per watt)"),
    ],
    formula=[("v_h = sqrt(T / (2 rho A))", LEISHMAN), ("P_ideal = T^(3/2) / sqrt(2 rho A)", LEISHMAN),
             ("P_shaft = P_ideal / FM", LEISHMAN)],
    assumptions=["hover in still air, out of ground effect", "uniform inflow over the disk (actuator disk)",
                 "figure of merit lumps profile and non-ideal induced losses; motor and ESC losses are not included "
                 "(divide by their efficiency for battery power)", "rotors do not interfere with each other"],
    citations=[LEISHMAN, UIUC_PROPDB],
    confidence="high",
    accuracy="momentum theory with a measured FM is within ~10 % for small propellers; the FM you pick dominates "
             "the error",
    tags=["hover power", "drone", "quadcopter", "multirotor", "propeller", "rotor", "momentum theory",
          "disk loading", "figure of merit", "induced velocity", "flight time", "thrust per watt"],
    golden=[
        Golden({"thrust": "10 N", "rotor_diameter": "0.254 m", "figure_of_merit": 0.6},
               {"disk_area": 0.05067074791, "disk_loading": 197.352524139, "induced_velocity": 8.975079424,
                "ideal_power": 89.75079424, "shaft_power": 149.5846571},
               rel_tol=1e-8, source="hand: A = pi*0.254^2/4 = 0.0506707 m^2; v_h = sqrt(10/(2*1.225*0.0506707)) = "
                                    "8.97508 m/s; P = 10*8.97508 = 89.7508 W; /0.6 = 149.585 W", kind="hand"),
        Golden({"thrust": "10 N", "rotor_diameter": "0.254 m", "figure_of_merit": 0.6, "rotors": 4},
               {"total_shaft_power": 598.3386283}, rel_tol=1e-8, source="hand: 4*149.5846571 = 598.3386 W", kind="hand"),
    ],
)
def rotor_hover_power(thrust, rotor_diameter, rotors, figure_of_merit, air_density):
    a = math.pi * rotor_diameter ** 2 / 4
    vh = math.sqrt(thrust / (2 * air_density * a))
    p_ideal = thrust * vh
    p_shaft = p_ideal / figure_of_merit
    w = []
    if thrust / a > 1500:
        w.append(f"disk loading {thrust / a:.0f} N/m^2 is very high for a propeller; hover power rises with the "
                 "square root of disk loading, so a larger propeller would hover on less power")
    return {"disk_area": a, "disk_loading": thrust / a, "induced_velocity": vh, "ideal_power": p_ideal,
            "shaft_power": p_shaft, "total_shaft_power": rotors * p_shaft, "power_loading": thrust / p_shaft,
            "_warnings": w}


# =============================================================================================================
@calculator(
    id="propeller_static_thrust",
    title="Propeller thrust, power and torque from C_T and C_P at a given rpm",
    description="Thrust, shaft power and torque of a propeller at a rotational speed from its thrust and power "
                "coefficients (static or at one advance ratio), using the standard definitions T = C_T rho n^2 D^4 "
                "and P = C_P rho n^3 D^5.",
    inputs=[
        Input("rpm", "rpm", "propeller speed", gt=0, max=60000, range_note="above 60 000 rpm small props fail"),
        Input("diameter", "m", "propeller diameter (e.g. '5 in')", gt=0, max=10),
        Input("ct", "1", "thrust coefficient C_T (UIUC static data for small props ~0.08-0.15)", gt=0, max=0.5),
        Input("cp", "1", "power coefficient C_P (UIUC static data for small props ~0.03-0.08)", gt=0, max=0.5),
        _rho(),
    ],
    outputs=[
        Output("thrust", "N", "T = C_T rho n^2 D^4"),
        Output("power", "W", "P = C_P rho n^3 D^5 (shaft power)"),
        Output("torque", "N*m", "Q = P / (2 pi n)"),
        Output("figure_of_merit", "1", "static FM = T^(3/2) / (sqrt(2 rho A) P)"),
        Output("thrust_gf", "1", "thrust in grams-force (motor tables quote this)"),
    ],
    formula=[("n = rpm / 60", MCCORMICK_PROP), ("T = C_T rho n^2 D^4", MCCORMICK_PROP),
             ("P = C_P rho n^3 D^5", MCCORMICK_PROP), "Q = P / (2 pi n)",
             ("FM = T^(3/2) / (sqrt(2 rho A) P)", LEISHMAN)],
    assumptions=["C_T and C_P measured at the same advance ratio (0 for static thrust) and a similar Reynolds number",
                 "rigid propeller (no blade flex at high rpm)"],
    citations=[MCCORMICK_PROP, UIUC_PROPDB, LEISHMAN],
    confidence="high",
    accuracy="exact given the coefficients; coefficients from a different Reynolds number can be off ~10 %",
    tags=["propeller thrust", "static thrust", "ct", "cp", "thrust coefficient", "power coefficient", "drone motor",
          "prop", "rpm", "kv", "grams of thrust"],
    golden=[
        Golden({"rpm": "10000 rpm", "diameter": "0.254 m", "ct": 0.1, "cp": 0.045},
               {"thrust": 14.16343044, "power": 269.8133502, "torque": 0.2576527703},
               rel_tol=1e-8, source="hand: n = 166.667 rev/s; T = 0.1*1.225*166.667^2*0.254^4 = 14.1634 N; "
                                    "P = 0.045*1.225*166.667^3*0.254^5 = 269.813 W; Q = 269.813/(2 pi 166.667) = "
                                    "0.257653 N m", kind="hand"),
        Golden({"rpm": "20000 rpm", "diameter": "0.127 m", "ct": 0.12, "cp": 0.05},
               {"thrust": 4.249029136, "power": 74.94815282, "torque": 0.03578510699},
               rel_tol=1e-8, source="hand: n = 333.333 rev/s; T = 0.12*1.225*333.333^2*0.127^4 = 4.249 N; "
                                    "P = 0.05*1.225*333.333^3*0.127^5 = 74.948 W; Q = P/(2 pi n) = 0.035785 N m", kind="hand"),
    ],
)
def propeller_static_thrust(rpm, diameter, ct, cp, air_density):
    n = rpm / 60.0
    t = ct * air_density * n ** 2 * diameter ** 4
    p = cp * air_density * n ** 3 * diameter ** 5
    a = math.pi * diameter ** 2 / 4
    fm = t ** 1.5 / (math.sqrt(2 * air_density * a) * p)
    w = []
    if fm > 0.85:
        w.append(f"these C_T / C_P give a figure of merit of {fm:.2f}, above anything measured; check the "
                 "coefficients")
    return {"thrust": t, "power": p, "torque": p / (2 * math.pi * n), "figure_of_merit": fm,
            "thrust_gf": t / G0 * 1000.0, "_warnings": w}


# =============================================================================================================
@calculator(
    id="multirotor_thrust_to_weight",
    title="Multirotor thrust-to-weight ratio and hover throttle margin",
    description="Weight, total maximum thrust, thrust-to-weight ratio and the share of maximum thrust needed to "
                "hover for a multirotor, plus the per-motor thrust needed to reach a target ratio.",
    inputs=[
        Input("mass", "kg", "all-up mass (frame, motors, battery, electronics, payload)", gt=0),
        Input("rotors", "1", "number of rotors", integer=True, min=1, max=64),
        Input("max_thrust_per_rotor", "N", "maximum static thrust of one motor + propeller at the pack voltage "
                                           "(motor table, e.g. '1200 gf')", gt=0),
        Input("target_ratio", "1", "thrust-to-weight ratio wanted (2 is a common minimum for stable control, "
                                   "3-5 for agile flight)", gt=1, max=20, default=2.0,
              default_note="common design guideline for camera / utility multirotors (not a standard)"),
        Input("gravity", "m/s^2", "gravitational acceleration", default=G0, gt=0, default_note="standard gravity"),
    ],
    outputs=[
        Output("weight", "N", "W = m g"),
        Output("hover_thrust_per_rotor", "N", "W / rotors"),
        Output("required_thrust_per_rotor", "N", "target_ratio x W / rotors"),
        Output("total_max_thrust", "N", "rotors x max thrust"),
        Output("thrust_to_weight", "1", "total max thrust / W"),
        Output("hover_thrust_fraction", "1", "W / total max thrust: share of full thrust used to hover"),
    ],
    formula=[("W = m g", HRW_FORCE), "T/W = n T_max / W", "hover fraction = W / (n T_max)"],
    assumptions=["thrust axes vertical (no cant)", "the motor table thrust is at the same pack voltage and "
                 "propeller as the build", "the target ratio is a design choice; 2 leaves headroom to control "
                 "attitude in gusts"],
    citations=[HRW_FORCE],
    confidence="high",
    tags=["thrust to weight", "t/w", "drone", "quadcopter", "hover throttle", "multirotor", "motor sizing",
          "thrust per motor", "all up weight", "auw"],
    golden=[
        Golden({"mass": "1.2 kg", "rotors": 4, "max_thrust_per_rotor": "8 N"},
               {"weight": 11.76798, "hover_thrust_per_rotor": 2.941995, "required_thrust_per_rotor": 5.88399,
                "thrust_to_weight": 2.719243235, "hover_thrust_fraction": 0.367749375},
               rel_tol=1e-8, source="hand: W = 1.2*9.80665 = 11.768 N; 4*8 = 32 N; 32/11.768 = 2.7192; "
                                    "11.768/32 = 0.36775; required = 2*11.768/4 = 5.884 N", kind="hand"),
        Golden({"mass": "2 kg", "rotors": 6, "max_thrust_per_rotor": "10 N", "target_ratio": 3},
               {"weight": 19.6133, "hover_thrust_per_rotor": 3.268883333, "required_thrust_per_rotor": 9.80665,
                "total_max_thrust": 60.0, "thrust_to_weight": 3.059148639, "hover_thrust_fraction": 0.3268883333},
               rel_tol=1e-8, source="hand: W = 2*9.80665 = 19.6133 N; /6 = 3.26888 N; 3*19.6133/6 = 9.80665 N; "
                                    "6*10 = 60 N; 60/19.6133 = 3.05915; 19.6133/60 = 0.326888",
               kind="hand"),
    ],
)
def multirotor_thrust_to_weight(mass, rotors, max_thrust_per_rotor, target_ratio, gravity):
    w = mass * gravity
    out = {"weight": w, "hover_thrust_per_rotor": w / rotors, "required_thrust_per_rotor": target_ratio * w / rotors}
    warns = []
    tot = rotors * max_thrust_per_rotor
    out.update(total_max_thrust=tot, thrust_to_weight=tot / w, hover_thrust_fraction=w / tot)
    if tot / w < 1:
        warns.append("total thrust is less than the weight: it cannot take off")
    elif tot / w < target_ratio:
        warns.append(f"thrust-to-weight {tot / w:.2f} is below the target {target_ratio:g}")
    out["_warnings"] = warns
    return out
