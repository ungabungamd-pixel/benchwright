"""Motor calculators: Kv/Kt/Ke constants, brushed-DC (and BLDC as DC-equivalent) linear model from datasheet
values and at an operating point, acceleration torque, RMS torque of a duty cycle, winding
temperature (resistance method and steady-state heating), BLDC electrical frequency, induction-motor slip and
DC-motor time constants.

DC motor model (Hughes & Drury 4e Ch. 3): V = I R + k omega, T_out = k (I - I0), with the same k in SI units
(N*m/A = V*s/rad). Friction and iron losses are lumped into the no-load current I0 as maxon does (p. 37).
Speeds are declared in rad/s where the formula uses omega; rpm values are produced with the core unit engine.
Shaft power P = T omega is dynamics_vibration.power_torque_speed (not duplicated here); the time to spin up an
inertia with a given torque is dynamics_vibration.spin_up_time (motor_acceleration_torque is its inverse).
"""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, convert, get_table

from ._refs import (CH_FREQ, CH_SLIP, HD_DC, HD_PM, HD_SELECT, HRW_ROT, IEC60028, IEC60034, IEC60085,
                    INCROPERA7, MX_ACCEL, MX_CONST, MX_EXAMPLE, MX_LINE, MX_RE25, MX_SELECT, MX_THERMAL, NR_CAP)


def _rpm(omega: float) -> float:
    return convert(omega, "rad/s", "rpm")


def _kv_rpm_per_v(ke: float) -> float:
    """Speed constant in rpm/V from the back-EMF constant in V/(rad/s)."""
    return convert(1.0 / ke, "rad/(s*V)", "rpm/V")


# =============================================================================================================
@calculator(
    id="motor_constants",
    title="Motor constants: speed constant Kv (rpm/V) <-> torque constant Kt (N*m/A) <-> back-EMF Ke",
    description="Convert between a DC or BLDC motor's speed constant Kv (rpm per volt), torque constant Kt "
                "(N*m per amp) and back-EMF constant Ke (V per rad/s). In SI units Kt = Ke, and "
                "Kv [rpm/V] x Kt [mN*m/A] = 30000/pi. Give exactly one of kv, kt and ke.",
    inputs=[
        Input("kv", "rpm/V", "speed constant (e.g. '1000 rpm/V' or KV1000)", optional=True, gt=0),
        Input("kt", "N*m/A", "torque constant (e.g. '13.9 mN*m/A')", optional=True, gt=0),
        Input("ke", "V/(rad/s)", "back-EMF (voltage) constant (e.g. '0.01 V*s/rad')", optional=True, gt=0),
    ],
    outputs=[
        Output("kv", "rpm/V", "speed constant"),
        Output("kt", "N*m/A", "torque constant"),
        Output("ke", "V/(rad/s)", "back-EMF constant in V per rad/s"),
        Output("ke_per_rpm", "V/rpm", "back-EMF constant in V per rpm"),
    ],
    formula=[("Kt [N*m/A] = Ke [V*s/rad] (SI)", HD_DC), "Kv [rad/s per V] = 1 / Ke",
             ("Kv [rpm/V] * Kt [mN*m/A] = 30000 / pi", MX_CONST)],
    assumptions=["ideal energy conversion (electrical power E I = mechanical power T omega)",
                 "for BLDC motors Kv is the hobby (line-to-line, DC-equivalent) rating; with sinusoidal (FOC) "
                 "drive and phase-RMS currents the torque constant differs by a waveform factor (Hughes & Drury "
                 "4e Ch. 9)", "constants at 25 degC (magnets weaken when hot)"],
    citations=[HD_DC, MX_CONST, MX_EXAMPLE, HD_PM],
    confidence="high",
    tags=["kv", "kt", "ke", "torque constant", "speed constant", "back emf", "motor constant", "bldc", "rpm per volt"],
    constraints=[Constraint.exactly(1, ["kv", "kt", "ke"])],
    golden=[
        Golden({"kv": "689 rpm/V"}, {"kt": "13.9 mN*m/A"}, rel_tol=4e-3,
               source="maxon Key information (May 2009) p. 43 example: winding with kn = 689 rpm/V has torque "
                      "constant 13.9 mNm/A", kind="published"),
        Golden({"kv": "1000 rpm/V"}, {"kt": 0.009549296586, "ke": 0.009549296586, "ke_per_rpm": 0.001},
               source="hand: Kt = (30000/pi)/1000 mNm/A = 9.5493 mNm/A; Ke = 60/(2*pi*1000) = 9.5493e-3 V*s/rad; "
                      "1/1000 V/rpm = 0.001", kind="hand"),
        Golden({"kt": "0.1 N*m/A"}, {"kv": 95.49296586, "ke": 0.1},
               source="hand: Ke = 0.1 V*s/rad; Kv = 60/(2*pi*0.1) = 95.493 rpm/V", kind="hand"),
    ],
)
def motor_constants(kv, kt, ke):
    if kv is not None:
        ke = 1.0 / convert(kv, "rpm/V", "rad/(s*V)")
    elif kt is not None:
        ke = kt
    return {"kv": _kv_rpm_per_v(ke), "kt": ke, "ke": ke, "ke_per_rpm": convert(ke, "V/(rad/s)", "V/rpm")}


# =============================================================================================================
@calculator(
    id="dc_motor_from_datasheet",
    title="DC motor model from datasheet: R, Kt, Kv, max power, max efficiency point",
    description="Terminal resistance, torque and speed constants, friction torque, maximum mechanical power and "
                "the maximum-efficiency operating point of a brushed DC (or BLDC, DC-equivalent) motor from its "
                "datasheet voltage, no-load speed/current and stall torque/current. Datasheets define the stall "
                "torque in two ways: set stall_torque_convention = 'maxon' for maxon-style catalogues "
                "(M_H = k_M x I_A, friction not subtracted); the default 'shaft' means the torque measured at the "
                "output shaft at stall.",
    inputs=[
        Input("voltage", "V", "rated (test) voltage of the datasheet values", gt=0),
        Input("no_load_speed", "rad/s", "no-load speed at that voltage (e.g. '6000 rpm')", gt=0),
        Input("no_load_current", "A", "no-load current at that voltage", min=0),
        Input("stall_torque", "N*m", "stall torque at that voltage (e.g. '0.2 N*m', '2 kg-cm'); its meaning is set "
                                     "by stall_torque_convention", gt=0),
        Input("stall_current", "A", "stall (starting) current at that voltage", gt=0),
        Input("stall_torque_convention", "text", "how the datasheet defines the stall torque", choices={
            "shaft": "output torque at the shaft at stall, T_stall = Kt (I_stall - I0) (friction already subtracted)",
            "maxon": "torque generated at stall, M_H = k_M x I_A (maxon catalogues; friction torque k_M I0 not "
                     "subtracted)"},
            default="shaft", default_note="shaft output torque, the torque T = Kt (I - I0) of this calculator's "
                                          "linear model; choose 'maxon' for maxon catalogue data"),
    ],
    outputs=[
        Output("resistance", "ohm", "terminal resistance V / I_stall"),
        Output("kt", "N*m/A", "torque constant from the stall data (T_stall / (I_stall - I0) for 'shaft', "
                              "M_H / I_A for 'maxon')"),
        Output("ke", "V/(rad/s)", "back-EMF constant (V - I0 R) / omega0 from the no-load data (= Kt in SI)"),
        Output("kv", "rpm/V", "speed constant 1/Ke in rpm/V"),
        Output("stall_torque_shaft", "N*m", "output (shaft) torque at stall Kt (I_stall - I0)"),
        Output("friction_torque", "N*m", "friction (no-load) torque Kt I0"),
        Output("max_power", "W", "maximum mechanical output power T_stall,shaft omega0 / 4"),
        Output("torque_at_max_power", "N*m", "output torque at maximum power T_stall,shaft / 2"),
        Output("speed_at_max_power", "rpm", "speed at maximum power n0 / 2"),
        Output("max_efficiency", "1", "maximum efficiency (1 - sqrt(I0 / I_stall))^2"),
        Output("current_at_max_efficiency", "A", "current at maximum efficiency sqrt(I0 I_stall)"),
        Output("torque_at_max_efficiency", "N*m", "output torque at maximum efficiency Kt (I - I0)"),
        Output("speed_at_max_efficiency", "rpm", "speed at maximum efficiency"),
    ],
    formula=[("R = V / I_stall; Ke = (V - I0 R) / omega0 (V = I R + Ke omega, Ke = Kt in SI)", HD_DC),
             ("friction torque T_f = Kt I0 (I0 is equivalent to the friction torque); maxon: M_H = Kt I_stall",
              MX_LINE),
             "output torque T = Kt I - T_f = Kt (I - I0)  =>  'shaft': Kt = T_stall / (I_stall - I0); 'maxon': "
             "Kt = M_H / I_stall, T_stall,shaft = M_H - Kt I0",
             "omega = omega0 (1 - T / T_stall,shaft); P_max = T_stall,shaft omega0 / 4 at T_stall,shaft / 2",
             ("eta = (1 - I0/I)(1 - I/I_stall), maximal at I = sqrt(I0 I_stall): eta_max = (1 - sqrt(I0/I_stall))^2",
              MX_LINE),
             "speed at a current I: omega = omega0 (I_stall - I) / (I_stall - I0)"],
    assumptions=["linear DC motor model with constant R and k; friction/iron losses lumped into I0 "
                 "(T = Kt (I - I0))", "datasheet values at one voltage and 25 degC",
                 "Kt (from the stall data) and Ke (from the no-load data) should agree in SI units; a warning is "
                 "given when they differ by more than 3 %, with a hint when the other stall-torque convention fits "
                 "the data better (gearmotor data include gearbox losses and do not agree)"],
    citations=[HD_DC, MX_LINE, MX_CONST, MX_RE25],
    confidence="high",
    tags=["dc motor", "motor datasheet", "stall torque", "no load speed", "torque constant", "max efficiency",
          "max power", "brushed motor", "gearmotor", "maxon"],
    constraints=[Constraint("stall_current > no_load_current", lambda v: v["stall_current"] > v["no_load_current"],
                            fix="the stall current must exceed the no-load current")],
    golden=[
        Golden({"voltage": "12 V", "no_load_speed": "588 rad/s", "no_load_current": "0.2 A",
                "stall_torque": "0.196 N*m", "stall_current": "10 A"},
               {"resistance": 1.2, "kt": 0.02, "ke": 0.02, "kv": 477.4648293, "friction_torque": 0.004,
                "stall_torque_shaft": 0.196, "max_power": 28.812, "speed_at_max_power": 2807.493196,
                "max_efficiency": 0.7371572875, "current_at_max_efficiency": 1.414213562,
                "torque_at_max_efficiency": 0.02428427125, "speed_at_max_efficiency": 4919.293267},
               source="hand (motor with k = 0.02, R = 1.2 ohm): R = 12/10 = 1.2; Kt = 0.196/9.8 = 0.02; Ke = (12 - "
                      "0.24)/588 = 0.02; Kv = 60/(2 pi 0.02) = 477.46 rpm/V; Pmax = 0.196*588/4 = 28.812 W; "
                      "eta_max = (1 - sqrt(0.02))^2 = 0.737157; I = sqrt(2) = 1.41421 A; T = 0.02*1.21421 = "
                      "0.0242843; n = 5614.99*(1 - 0.0242843/0.196) = 4919.29 rpm", kind="hand"),
        Golden({"voltage": "24 V", "no_load_speed": "476 rad/s", "no_load_current": "0.1 A",
                "stall_torque": "0.595 N*m", "stall_current": "12 A"},
               {"resistance": 2.0, "kt": 0.05, "kv": 190.9859317, "max_power": 70.805, "max_efficiency": 0.8257591475,
                "current_at_max_efficiency": 1.095445115, "speed_at_max_efficiency": 4165.233149},
               source="hand: R = 24/12 = 2; Kt = 0.595/11.9 = 0.05; Kv = 60/(2 pi 0.05) = 190.986 rpm/V; Pmax = "
                      "0.595*476/4 = 70.805 W; eta_max = (1 - sqrt(0.1/12))^2 = 0.825759; I = sqrt(1.2) = 1.09545 A",
               kind="hand"),
        Golden({"voltage": "12 V", "no_load_speed": "4860 rpm", "no_load_current": "26 mA",
                "stall_torque": "129 mN*m", "stall_current": "5500 mA", "stall_torque_convention": "maxon"},
               {"resistance": 2.18, "kt": 0.0234, "kv": 407.0, "max_efficiency": 0.87, "max_power": 16.4},
               rel_tol=0.01,
               source="maxon catalogue April 2005 p. 77, RE 25 10 W, order no. 118743: from lines 2, 3, 4, 6, 7 "
                      "(12 V, 4860 rpm, 129 mNm, 26 mA, 5500 mA) the data sheet lists R = 2.18 ohm (line 8), "
                      "kM = 23.4 mNm/A (14), kn = 407 rpm/V (15), max. efficiency 87 % (13), max. power 16400 mW "
                      "(12); calculated 2.1818, 23.45, 406.92, 0.8672, 16.34 (data rounded to 3 digits)",
               kind="published"),
        Golden({"voltage": "48 V", "no_load_speed": "5090 rpm", "no_load_current": "7 mA",
                "stall_torque": "132 mN*m", "stall_current": "1470 mA", "stall_torque_convention": "maxon"},
               {"resistance": 32.6, "kt": 0.0897, "kv": 106.0, "max_efficiency": 0.87, "max_power": 17.5},
               rel_tol=0.01,
               source="maxon catalogue April 2005 p. 77, RE 25 10 W, order no. 118748: from 48 V, 5090 rpm, "
                      "132 mNm, 7 mA, 1470 mA the data sheet lists R = 32.6 ohm, kM = 89.7 mNm/A, kn = 106 rpm/V, "
                      "87 %, 17500 mW; calculated 32.65, 89.80, 106.55, 0.8667, 17.51", kind="published"),
        Golden({"voltage": "12 V", "no_load_speed": "8020 rpm", "no_load_current": "36 mA",
                "stall_torque": "16.68 mN*m", "stall_current": "1.2 A", "stall_torque_convention": "maxon"},
               {"kt": 0.0139, "stall_torque_shaft": 0.0161796, "friction_torque": 5.004e-4,
                "max_efficiency": 0.6835898385, "speed_at_max_efficiency": 6835.974487},
               source="hand (maxon-convention data built from the p. 43 winding kn = 689 rpm/V, kM = 13.9 mNm/A with "
                      "R = 10 ohm, I0 = 36 mA, IA = 1.2 A: MH = 13.9*1.2 = 16.68 mNm, n0 = 689*(12 - 0.36) = 8020 "
                      "rpm): Kt = 16.68/1.2 = 13.9 mNm/A; T_shaft = 13.9*1.164 = 16.1796 mNm; T_f = 13.9*0.036 = "
                      "0.5004 mNm; eta = (1 - sqrt(0.03))^2 = 0.683590; n = 8020*(1.2 - 0.207846)/1.164 = 6835.97 "
                      "rpm", kind="hand"),
    ],
)
def dc_motor_from_datasheet(voltage, no_load_speed, no_load_current, stall_torque, stall_current,
                            stall_torque_convention):
    r = voltage / stall_current
    ke = (voltage - no_load_current * r) / no_load_speed
    kt_shaft = stall_torque / (stall_current - no_load_current)
    kt_maxon = stall_torque / stall_current
    maxon = stall_torque_convention == "maxon"
    kt, kt_other = (kt_maxon, kt_shaft) if maxon else (kt_shaft, kt_maxon)
    t_shaft = kt * (stall_current - no_load_current)
    w = []
    dev, dev_other = abs(kt - ke) / ke, abs(kt_other - ke) / ke
    if dev > 0.03:
        msg = (f"datasheet values are not self-consistent: Kt from the stall data = {kt:.4g} N*m/A but Ke from the "
               f"no-load data = {ke:.4g} V*s/rad ({100 * dev:.2g} % apart; they should be equal in SI)")
        if dev_other <= 0.03:
            other = "shaft" if maxon else "maxon"
            msg += (f"; with stall_torque_convention = '{other}' they agree within {100 * dev_other:.2g} %: rerun "
                    "with that setting")
        else:
            msg += ("; results are approximate (gearmotor data include gearbox losses; rounded, extrapolated or "
                    "hot datasheet values also cause this)")
        w.append(msg)
    ie = math.sqrt(no_load_current * stall_current)
    te = kt * (ie - no_load_current)
    we = no_load_speed * (stall_current - ie) / (stall_current - no_load_current)
    return {"resistance": r, "kt": kt, "ke": ke, "kv": _kv_rpm_per_v(ke), "stall_torque_shaft": t_shaft,
            "friction_torque": kt * no_load_current, "max_power": t_shaft * no_load_speed / 4.0,
            "torque_at_max_power": t_shaft / 2.0, "speed_at_max_power": _rpm(no_load_speed / 2.0),
            "max_efficiency": (1.0 - math.sqrt(no_load_current / stall_current)) ** 2,
            "current_at_max_efficiency": ie, "torque_at_max_efficiency": te, "speed_at_max_efficiency": _rpm(we),
            "_warnings": w}


@calculator(
    id="dc_motor_operating_point",
    title="DC motor operating point: current, speed, torque, power, efficiency at a voltage",
    description="Steady operating point of a brushed DC motor (or BLDC with its DC-equivalent constants) at a "
                "supply voltage. Give exactly one of torque (load torque), speed or current; the others follow "
                "from V = I R + Kt omega and T = Kt (I - I0).",
    inputs=[
        Input("voltage", "V", "voltage across the motor terminals", gt=0),
        Input("resistance", "ohm", "terminal (winding) resistance", gt=0),
        Input("kt", "N*m/A", "torque constant (= Ke in SI)", gt=0),
        Input("no_load_current", "A", "no-load current (friction)", default=0.0, min=0,
              default_note="0 = frictionless motor; give the datasheet no-load current to include friction"),
        Input("torque", "N*m", "load torque at the shaft; give this OR speed OR current", optional=True, min=0),
        Input("speed", "rad/s", "shaft speed (e.g. '3000 rpm'); give this OR torque OR current", optional=True, min=0),
        Input("current", "A", "motor current; give this OR torque OR speed", optional=True, gt=0),
    ],
    outputs=[
        Output("current", "A", "motor current"), Output("torque", "N*m", "shaft output torque"),
        Output("speed", "rpm", "shaft speed"), Output("back_emf", "V", "back-EMF Kt omega"),
        Output("input_power", "W", "electrical input power V I"), Output("output_power", "W", "mechanical output T omega"),
        Output("copper_loss", "W", "winding loss I^2 R"), Output("efficiency", "1", "output / input power"),
    ],
    formula=[("V = I R + Ke omega, Ke = Kt (SI)", HD_DC), ("T = Kt (I - I0)", MX_LINE), "P_in = V I",
             "P_out = T omega", "P_cu = I^2 R", "eta = P_out / P_in"],
    assumptions=["steady state; linear model with constant R and Kt (R rises ~0.4 %/K with winding temperature)",
                 "friction/iron losses lumped into a constant no-load current I0", "inductance irrelevant at "
                 "steady state; PWM drive represented by its average voltage"],
    citations=[HD_DC, MX_LINE],
    confidence="high",
    tags=["dc motor", "operating point", "torque speed curve", "motor current", "motor efficiency", "back emf",
          "robot motor", "load torque"],
    constraints=[Constraint.exactly(1, ["torque", "speed", "current"])],
    golden=[
        Golden({"voltage": "12 V", "resistance": "1.2 ohm", "kt": "0.02 N*m/A", "no_load_current": "0.2 A",
                "torque": "0.05 N*m"},
               {"current": 2.7, "speed": 4182.591904, "back_emf": 8.76, "input_power": 32.4, "output_power": 21.9,
                "copper_loss": 8.748, "efficiency": 0.6759259259},
               source="hand: I = 0.2 + 0.05/0.02 = 2.7 A; omega = (12 - 3.24)/0.02 = 438 rad/s = 4182.59 rpm; Pin = "
                      "32.4 W; Pout = 0.05*438 = 21.9 W; Pcu = 2.7^2*1.2 = 8.748 W; eta = 21.9/32.4 = 0.675926",
               kind="hand"),
        Golden({"voltage": "12 V", "resistance": "1.2 ohm", "kt": "0.02 N*m/A", "no_load_current": "0.2 A",
                "speed": "3000 rpm"},
               {"current": 4.764012244, "torque": 0.09128024488, "output_power": 28.67653467,
                "efficiency": 0.5016173554},
               source="hand: omega = 314.159 rad/s; I = (12 - 0.02*314.159)/1.2 = 4.76401 A; T = 0.02*(4.76401 - "
                      "0.2) = 0.0912802 N*m; Pout = 28.6765 W; eta = 28.6765/57.1681 = 0.501617", kind="hand"),
        Golden({"voltage": "12 V", "resistance": "1.2 ohm", "kt": "0.02 N*m/A", "no_load_current": "0.2 A",
                "current": "3 A"},
               {"speed": 4010.704566, "torque": 0.056, "efficiency": 0.6533333333},
               source="hand: omega = (12 - 3.6)/0.02 = 420 rad/s = 4010.70 rpm; T = 0.02*2.8 = 0.056 N*m; eta = "
                      "0.056*420/36 = 0.653333", kind="hand"),
        Golden({"voltage": "12 V", "resistance": "1.2 ohm", "kt": "0.02 N*m/A", "no_load_current": "0.2 A",
                "torque": "0.3 N*m"}, raises="RangeError",
               source="hand: stall torque = 0.02*(12/1.2 - 0.2) = 0.196 N*m < 0.3 N*m -> refused", kind="hand"),
    ],
)
def dc_motor_operating_point(voltage, resistance, kt, no_load_current, torque, speed, current):
    stall_t = kt * (voltage / resistance - no_load_current)
    if torque is not None:
        current = no_load_current + torque / kt
        speed = (voltage - current * resistance) / kt
        if speed < 0:
            raise RangeError(f"load torque {torque:.4g} N*m exceeds the stall torque {stall_t:.4g} N*m at "
                             f"{voltage:g} V: the motor stalls", fix="raise the voltage, use a gearbox or a larger "
                                                                     "motor")
    elif speed is not None:
        current = (voltage - kt * speed) / resistance
        torque = kt * (current - no_load_current)
        if torque < 0:
            raise RangeError(f"speed {_rpm(speed):.5g} rpm is above the no-load speed at {voltage:g} V; the motor "
                             "would have to be driven (generator)", fix="lower the speed or raise the voltage")
    else:
        speed = (voltage - current * resistance) / kt
        torque = kt * (current - no_load_current)
        if speed < 0 or torque < 0:
            raise RangeError(f"current {current:g} A is outside the motoring range (no-load {no_load_current:g} A to "
                             f"stall {voltage / resistance:.4g} A)", fix="give a current between those values")
    pin = voltage * current
    pout = torque * speed
    return {"current": current, "torque": torque, "speed": _rpm(speed), "back_emf": kt * speed,
            "input_power": pin, "output_power": pout, "copper_loss": current ** 2 * resistance,
            "efficiency": pout / pin}


# =============================================================================================================
@calculator(
    id="motor_acceleration_torque",
    title="Torque to accelerate an inertia (plus friction): accelerating and braking torque",
    description="Angular acceleration and the torque needed to change the speed of a rotating load in a given "
                "time, plus the motor torque while accelerating (friction + inertia) and while decelerating at "
                "the same rate (friction - inertia).",
    inputs=[
        Input("load_inertia", "kg*m^2", "load inertia referred to the motor shaft (e.g. '130000 g*cm^2')", gt=0),
        Input("motor_inertia", "kg*m^2", "rotor (and gearhead) inertia", default=0.0, min=0,
              default_note="0 = not included; add the rotor inertia from the motor datasheet"),
        Input("speed_change", "rad/s", "speed change during acceleration (e.g. '60 rpm')", gt=0),
        Input("accel_time", "s", "time for that speed change", gt=0),
        Input("friction_torque", "N*m", "constant friction / load torque", default=0.0, min=0,
              default_note="0 = no friction or load torque"),
    ],
    outputs=[
        Output("angular_acceleration", "rad/s^2", "angular acceleration d_omega / t"),
        Output("total_inertia", "kg*m^2", "load + motor inertia"),
        Output("acceleration_torque", "N*m", "torque to accelerate the inertia J alpha"),
        Output("torque_accelerating", "N*m", "motor torque while accelerating = friction + J alpha"),
        Output("torque_decelerating", "N*m", "motor torque while decelerating at the same rate = friction - J "
                                             "alpha (negative = the motor must brake)"),
    ],
    formula=[("alpha = d_omega / t", HRW_ROT), ("T_acc = J alpha", HRW_ROT), "T_up = T_f + J alpha",
             "T_down = T_f - J alpha"],
    assumptions=["constant acceleration", "rigid coupling; inertia already referred to the motor shaft (see "
                 "gear_inertia_matching)"],
    citations=[HRW_ROT, MX_ACCEL, MX_EXAMPLE],
    confidence="high",
    tags=["acceleration torque", "inertia", "motor sizing", "servo sizing", "ramp", "braking torque", "j alpha"],
    golden=[
        Golden({"load_inertia": "130000 g*cm^2", "speed_change": "60 rpm", "accel_time": "0.5 s",
                "friction_torque": "300 mN*m"},
               {"torque_accelerating": "463 mN*m", "torque_decelerating": "137 mN*m"}, rel_tol=4e-3,
               source="maxon Key information (May 2009) p. 42 example: acceleration phase 463 mNm, braking 137 mNm "
                      "(JL = 130000 gcm^2, 0 -> 60 rpm in 0.5 s, friction 300 mNm)", kind="published"),
        Golden({"load_inertia": "0.01 kg*m^2", "motor_inertia": "0.002 kg*m^2", "speed_change": "100 rad/s",
                "accel_time": "2 s", "friction_torque": "0.1 N*m"},
               {"angular_acceleration": 50.0, "total_inertia": 0.012, "acceleration_torque": 0.6,
                "torque_accelerating": 0.7, "torque_decelerating": -0.5},
               source="hand: alpha = 100/2 = 50 rad/s^2; J = 0.012; T = 0.012*50 = 0.6 N*m; 0.1 + 0.6 = 0.7; 0.1 - "
                      "0.6 = -0.5 N*m", kind="hand"),
    ],
)
def motor_acceleration_torque(load_inertia, motor_inertia, speed_change, accel_time, friction_torque):
    a = speed_change / accel_time
    j = load_inertia + motor_inertia
    t = j * a
    return {"angular_acceleration": a, "total_inertia": j, "acceleration_torque": t,
            "torque_accelerating": friction_torque + t, "torque_decelerating": friction_torque - t}


@calculator(
    id="motor_rms_torque",
    title="RMS (effective) torque and peak torque of a motor duty cycle",
    description="Root-mean-square torque of a repeating motion cycle given the torque and duration of each "
                "phase; compare it with the motor's (or gear's) rated continuous torque and the peak with its "
                "intermittent rating.",
    inputs=[
        Input("torques", "N*m", "torque of each phase (signed; e.g. ['463 mN*m', '300 mN*m', ...])", many=True,
              min_items=1, max_items=100),
        Input("durations", "s", "duration of each phase in the same order", many=True, min_items=1, max_items=100,
              min=0),
        Input("rated_continuous_torque", "N*m", "motor/gear rated continuous torque, optional check",
              optional=True, gt=0),
    ],
    outputs=[Output("rms_torque", "N*m", "RMS torque sqrt(sum(T_i^2 t_i) / sum(t_i))"),
             Output("peak_torque", "N*m", "largest |torque| of the cycle"),
             Output("mean_torque", "N*m", "time-averaged (signed) torque"),
             Output("cycle_time", "s", "cycle duration")],
    formula=[("T_rms = sqrt(sum(T_i^2 * t_i) / sum(t_i))", MX_SELECT)],
    assumptions=["motor heating proportional to I^2 and current proportional to torque (Kt constant)",
                 "cycle short compared with the motor's thermal time constant"],
    citations=[MX_SELECT, MX_EXAMPLE, HD_SELECT],
    confidence="high",
    tags=["rms torque", "duty cycle", "motor sizing", "servo sizing", "continuous torque", "effective torque"],
    constraints=[Constraint("torques and durations have the same length",
                            lambda v: len(v["torques"]) == len(v["durations"]),
                            fix="give one duration per torque, in the same order"),
                 Constraint("cycle time > 0", lambda v: sum(v["durations"]) > 0, fix="durations must sum to > 0")],
    golden=[
        Golden({"torques": ["463 mN*m", "300 mN*m", "137 mN*m", "0 mN*m"], "durations": ["0.5 s", "2 s", "0.5 s",
                                                                                           "0.7 s"]},
               {"rms_torque": 0.28, "peak_torque": 0.463}, tol={"rms_torque": 0.02, "peak_torque": 1e-9},
               source="maxon Key information (May 2009) pp. 42-43 example: gear needs >= 0.28 Nm continuous (RMS) "
                      "and 0.46 Nm intermittent (peak 463 mNm)", kind="published"),
        Golden({"torques": ["463 mN*m", "300 mN*m", "137 mN*m", "0 mN*m"], "durations": ["0.5 s", "2 s", "0.5 s",
                                                                                           "0.7 s"]},
               {"rms_torque": 0.2831144358, "cycle_time": 3.7},
               source="hand: sqrt((0.463^2*0.5 + 0.3^2*2 + 0.137^2*0.5 + 0)/3.7) = sqrt(0.296569/3.7) = 0.283114 "
                      "N*m", kind="hand"),
        Golden({"torques": ["2 N*m", "-1 N*m"], "durations": ["1 s", "3 s"]},
               {"rms_torque": 1.322875656, "peak_torque": 2.0, "mean_torque": -0.25, "cycle_time": 4.0},
               source="hand: rms = sqrt((4*1 + 1*3)/4) = sqrt(1.75) = 1.32288; mean = (2 - 3)/4 = -0.25", kind="hand"),
    ],
)
def motor_rms_torque(torques, durations, rated_continuous_torque):
    tt = sum(durations)
    rms = math.sqrt(sum(t * t * d for t, d in zip(torques, durations)) / tt)
    w = []
    if rated_continuous_torque is not None and rms > rated_continuous_torque:
        w.append(f"RMS torque {rms:.4g} N*m exceeds the rated continuous torque {rated_continuous_torque:.4g} N*m: "
                 "the motor will overheat over repeated cycles")
    return {"rms_torque": rms, "peak_torque": max(abs(t) for t in torques),
            "mean_torque": sum(t * d for t, d in zip(torques, durations)) / tt, "cycle_time": tt, "_warnings": w}


# =============================================================================================================
# Physical bounds for an average winding temperature: the same as the t_ref/t_hot input ranges. 300 degC is well
# above the hottest IEC 60085 insulation class (R, 220 degC, table power_motors.insulation_classes).
_T_WINDING_MIN = -70.0
_T_WINDING_MAX = 300.0

_MATERIAL = Input("material", description="winding conductor (row of power_motors.winding_materials)",
                  table="power_motors.winding_materials", default="copper",
                  default_note="copper windings (IEC 60034-1 k = 235)")


@calculator(
    id="winding_resistance_temperature",
    title="Winding temperature from resistance rise (IEC 60034-1), or resistance at a temperature",
    description="Average winding temperature from the cold and hot winding resistance (resistance method), or "
                "the winding resistance at another temperature. Give exactly one of r_hot and t_hot.",
    inputs=[
        _MATERIAL,
        Input("r_ref", "ohm", "winding resistance at the reference (cold) temperature", gt=0),
        Input("t_ref", "degC", "reference (cold) winding temperature", min=-70, max=300),
        Input("r_hot", "ohm", "measured hot winding resistance; give this OR t_hot", optional=True, gt=0),
        Input("t_hot", "degC", "winding temperature for which the resistance is wanted; give this OR r_hot",
              optional=True, min=-70, max=300, range_note="beyond the thermal class of any winding insulation"),
    ],
    outputs=[Output("r_hot", "ohm", "hot winding resistance"), Output("t_hot", "degC", "hot winding temperature"),
             Output("temperature_rise", "delta_K", "t_hot - t_ref"),
             Output("resistance_ratio", "1", "r_hot / r_ref")],
    formula=[("(t_hot + k) / (t_ref + k) = R_hot / R_ref, k = 235 (Cu), 225 (Al)", IEC60034)],
    assumptions=["linear resistance-temperature law of the conductor", "average (not hot-spot) winding temperature"],
    citations=[IEC60034, IEC60028, MX_THERMAL],
    confidence="high",
    tags=["winding temperature", "resistance method", "copper", "temperature rise", "motor overheating",
          "hot resistance"],
    constraints=[Constraint.exactly(1, ["r_hot", "t_hot"])],
    golden=[
        Golden({"r_ref": "1.0 ohm", "t_ref": "20 degC", "r_hot": "1.2 ohm"},
               {"t_hot": 71.0, "temperature_rise": 51.0, "resistance_ratio": 1.2},
               source="hand: t_hot = 1.2*(235 + 20) - 235 = 306 - 235 = 71 degC; rise = 51 K", kind="hand"),
        Golden({"r_ref": "2 ohm", "t_ref": "25 degC", "t_hot": "75 degC"},
               {"r_hot": 2.384615385, "resistance_ratio": 1.192307692},
               source="hand: R = 2*(235 + 75)/(235 + 25) = 2*310/260 = 2.38462 ohm (+19.2 %, cf. maxon p. 40: 75 degC "
                      "raises the winding resistance by nearly 20 %)", kind="hand"),
        Golden({"material": "aluminium", "r_ref": "1.0 ohm", "t_ref": "20 degC", "r_hot": "1.2 ohm"},
               {"t_hot": 69.0}, source="hand: t_hot = 1.2*(225 + 20) - 225 = 294 - 225 = 69 degC", kind="hand"),
        Golden({"r_ref": "1.0 ohm", "t_ref": "20 degC", "r_hot": "0.05 ohm"}, raises="RangeError",
               source="hand: t_hot = 0.05*255 - 235 = -222.25 degC < -70 degC (swapped or mistyped resistances)",
               kind="hand"),
        Golden({"r_ref": "1.0 ohm", "t_ref": "20 degC", "r_hot": "3 ohm"}, raises="RangeError",
               source="hand: t_hot = 3*255 - 235 = 530 degC > 300 degC", kind="hand"),
    ],
)
def winding_resistance_temperature(material, r_ref, t_ref, r_hot, t_hot):
    k = get_table("power_motors.winding_materials").value("k_resistance_method", {"material": material})
    if t_hot is None:
        t_hot = r_hot / r_ref * (k + t_ref) - k
        if not _T_WINDING_MIN <= t_hot <= _T_WINDING_MAX:
            raise RangeError(f"implied winding temperature {t_hot:.4g} degC (r_hot/r_ref = {r_hot / r_ref:.4g}) is "
                             f"outside {_T_WINDING_MIN:g} .. {_T_WINDING_MAX:g} degC and not physical for a winding",
                             fix="check that r_hot and r_ref are in the same units, measured at the same terminals "
                                 "and not swapped (r_hot is the larger one when the winding is warmer)")
    else:
        r_hot = r_ref * (k + t_hot) / (k + t_ref)
    return {"r_hot": r_hot, "t_hot": t_hot, "temperature_rise": t_hot - t_ref, "resistance_ratio": r_hot / r_ref}


@calculator(
    id="motor_winding_temperature",
    title="Steady-state motor winding temperature from current and thermal resistances",
    description="Steady-state winding temperature of a motor carrying a (RMS) current, from its terminal "
                "resistance and the winding-housing and housing-ambient thermal resistances, including the rise "
                "of copper resistance with temperature.",
    inputs=[
        Input("current", "A", "winding current (RMS current for a duty cycle)", gt=0),
        Input("r_ref", "ohm", "terminal resistance at the reference temperature t_ref", gt=0),
        Input("t_ref", "degC", "temperature at which r_ref is specified", default=25.0, min=-70, max=200,
              default_note="maxon and many motor datasheets give the terminal resistance at 25 degC"),
        Input("rth_winding_housing", "K/W", "thermal resistance winding to housing (Rth1, datasheet)", gt=0),
        Input("rth_housing_ambient", "K/W", "thermal resistance housing to ambient (Rth2, datasheet; lower if "
                                            "mounted on metal)", min=0),
        Input("t_ambient", "degC", "ambient temperature", min=-70, max=200),
        Input("max_winding_temperature", "degC", "maximum permissible winding temperature (datasheet), optional "
                                                 "check", optional=True, min=0, max=300),
        Input("insulation_class", description="insulation thermal class letter (A, B, F, H ...), optional check "
                                              "against power_motors.insulation_classes",
              table="power_motors.insulation_classes", optional=True),
    ],
    outputs=[Output("winding_temperature", "degC", "steady-state winding temperature"),
             Output("temperature_rise", "delta_K", "winding temperature rise above ambient"),
             Output("resistance_hot", "ohm", "winding resistance at the winding temperature"),
             Output("copper_loss", "W", "Joule loss I^2 R_hot")],
    formula=[("dT = (Rth1 + Rth2) * I^2 * R(T_w)", MX_THERMAL),
             ("R(T) = R_ref (1 + a (T - T_ref)), a = alpha20 / (1 + alpha20 (T_ref - 20 degC))", IEC60028),
             "T_w = (T_a + K (1 - a T_ref)) / (1 - a K), K = I^2 R_ref (Rth1 + Rth2); no steady state if a K >= 1",
             ("refused if T_w > 300 degC; warning if T_w exceeds the hottest insulation class (R, 220 degC) or the "
              "given class / maximum", IEC60085)],
    assumptions=["steady state (time >> stator thermal time constant)", "copper winding (alpha20 = 0.00393 1/K)",
                 "Rth values valid for the actual mounting and airflow", "iron and friction losses neglected",
                 "results above 300 degC are refused: far beyond every insulation class and the linear R(T) model "
                 "(same bound as winding_resistance_temperature)"],
    citations=[MX_THERMAL, IEC60028, INCROPERA7, IEC60085],
    confidence="medium",
    accuracy="limited by the thermal resistances, which depend strongly on mounting (maxon p. 40)",
    tags=["motor temperature", "winding temperature", "overheating", "thermal resistance", "continuous current",
          "i2r"],
    golden=[
        Golden({"current": "2 A", "r_ref": "1 ohm", "rth_winding_housing": "6 K/W", "rth_housing_ambient": "4 K/W",
                "t_ambient": "25 degC"},
               {"winding_temperature": 72.29085744, "temperature_rise": 47.29085744, "resistance_hot": 1.182271436,
                "copper_loss": 4.729085744},
               source="hand: a = 0.00393/(1 + 0.00393*5) = 0.00385426; K = 4*1*10 = 40 K; Tw = (25 + 40*(1 - "
                      "0.0963566))/(1 - 0.154171) = 61.1457/0.845829 = 72.2909 degC; R = 1 + a*47.291 = 1.18227; "
                      "P = 4*1.18227 = 4.72909 W", kind="hand"),
        Golden({"current": "1 A", "r_ref": "5 ohm", "rth_winding_housing": "3 K/W", "rth_housing_ambient": "7 K/W",
                "t_ambient": "40 degC"},
               {"winding_temperature": 105.516613, "temperature_rise": 65.516613, "copper_loss": 6.551661301},
               source="hand: K = 1*5*10 = 50 K; Tw = (40 + 50*0.903643)/(1 - 0.00385426*50) = 85.1822/0.807287 = "
                      "105.517 degC; P = 5*(1 + a*80.517) = 6.55166 W", kind="hand"),
        Golden({"current": "3.5 A", "r_ref": "1 ohm", "rth_winding_housing": "6 K/W", "rth_housing_ambient": "4 K/W",
                "t_ambient": "25 degC"},
               {"winding_temperature": 257.0723211, "resistance_hot": 1.894467927, "copper_loss": 23.20723211},
               source="hand: K = 12.25*10 = 122.5 K; Tw = (25 + 122.5*0.903643)/(1 - 0.00385426*122.5) = "
                      "135.696/0.527853 = 257.072 degC (above class R 220 degC: returned with a warning); R = 1 + "
                      "a*232.072 = 1.89447 ohm; P = 12.25*1.89447 = 23.2072 W", kind="hand"),
        Golden({"current": "4.9 A", "r_ref": "1 ohm", "rth_winding_housing": "6 K/W", "rth_housing_ambient": "4 K/W",
                "t_ambient": "25 degC"}, raises="RangeError",
               source="hand: K = 240.1 K, a*K = 0.925 < 1 but Tw = (25 + 216.97)/0.0746 = 3244 degC > 300 degC: "
                      "refused", kind="hand"),
        Golden({"current": "10 A", "r_ref": "1 ohm", "rth_winding_housing": "6 K/W", "rth_housing_ambient": "4 K/W",
                "t_ambient": "25 degC"}, raises="RangeError",
               source="hand: a*K = 0.00385*1000 = 3.85 >= 1: thermal runaway, no steady state", kind="hand"),
    ],
)
def motor_winding_temperature(current, r_ref, t_ref, rth_winding_housing, rth_housing_ambient, t_ambient,
                              max_winding_temperature, insulation_class):
    alpha20 = get_table("power_motors.winding_materials").value("alpha_20c", {"material": "copper"})
    a = alpha20 / (1.0 + alpha20 * (t_ref - 20.0))
    rth = rth_winding_housing + rth_housing_ambient
    kk = current ** 2 * r_ref * rth
    if a * kk >= 1.0:
        raise RangeError(f"no steady state: I^2 R Rth = {kk:.4g} K is so large that the resistance rise feeds back "
                         "into ever higher temperature (thermal runaway)", fix="reduce the current or the thermal "
                                                                              "resistance (heatsink, airflow)")
    tw = (t_ambient + kk * (1.0 - a * t_ref)) / (1.0 - a * kk)
    ins = get_table("power_motors.insulation_classes")
    hottest = max(ins.rows, key=lambda row: row["max_temperature"])["insulation_class"]
    t_hottest = ins.value("max_temperature", {"insulation_class": hottest})
    if tw > _T_WINDING_MAX:
        raise RangeError(f"the steady-state winding temperature would be {tw:.4g} degC: far above the hottest "
                         f"insulation class ({hottest}, {t_hottest:g} degC) and outside the linear copper resistance "
                         f"model (limit {_T_WINDING_MAX:g} degC); the winding burns out first (close to thermal "
                         f"runaway: a*K = {a * kk:.3g}, runaway at 1)",
                         fix="reduce the (RMS) current or the thermal resistance (heatsink, airflow, metal mounting), "
                             "and check the inputs (current in A, r_ref in ohm, Rth in K/W)")
    rh = r_ref * (1.0 + a * (tw - t_ref))
    w = []
    if tw > t_hottest:
        w.append(f"average winding temperature {tw:.4g} degC exceeds even the hottest insulation class ({hottest}, "
                 f"{t_hottest:g} degC): no standard winding survives this; reduce the current or the thermal "
                 "resistance")
    if max_winding_temperature is not None and tw > max_winding_temperature:
        w.append(f"winding temperature {tw:.4g} degC exceeds the permissible {max_winding_temperature:.4g} degC")
    if insulation_class is not None:
        tc = ins.value("max_temperature", {"insulation_class": insulation_class})
        if tw > tc:
            w.append(f"average winding temperature {tw:.4g} degC exceeds the class {insulation_class} limit {tc:g} degC "
                     "(and the hot spot is hotter still)")
        elif tw > tc - 10.0:
            w.append(f"average winding temperature {tw:.4g} degC is within 10 K of the class {insulation_class} limit "
                     f"{tc:g} degC; the hot spot may exceed it")
    return {"winding_temperature": tw, "temperature_rise": tw - t_ambient, "resistance_hot": rh,
            "copper_loss": current ** 2 * rh, "_warnings": w}


# =============================================================================================================
@calculator(
    id="bldc_electrical_frequency",
    title="BLDC / PMSM electrical frequency, eRPM and commutation rate from rpm and poles",
    description="Electrical frequency, electrical rpm (eRPM, used for ESC limits), six-step commutation steps per "
                "revolution and commutation rate of a brushless motor. Give exactly one of pole_pairs and poles "
                "(magnet poles, e.g. 14 for a '12N14P' motor).",
    inputs=[
        Input("speed", "rpm", "mechanical shaft speed", gt=0),
        Input("pole_pairs", "1", "number of rotor pole pairs; give this OR poles", optional=True, integer=True,
              min=1, max=200),
        Input("poles", "1", "number of rotor magnet poles (even); give this OR pole_pairs", optional=True,
              integer=True, min=2, max=400),
    ],
    outputs=[
        Output("pole_pairs", "1", "pole pairs p", integer=True),
        Output("electrical_frequency", "Hz", "electrical frequency f = p n / 60"),
        Output("electrical_rpm", "rpm", "electrical rpm (eRPM) = p n"),
        Output("commutation_steps_per_rev", "1", "six-step commutation steps per mechanical revolution = 6 p",
               integer=True),
        Output("commutation_rate", "Hz", "commutation steps per second = 6 p n / 60"),
        Output("electrical_period", "s", "period of one electrical cycle"),
    ],
    formula=[("f_e = p * n / 60 = P * n / 120  (n in rpm, P poles)", CH_FREQ),
             ("commutation steps per revolution = 6 * p (six-step drive)", MX_ACCEL)],
    assumptions=["synchronous machine: electrical frequency locked to rotor speed", "six-step (trapezoidal) "
                                                                                   "commutation for the step count"],
    citations=[CH_FREQ, MX_ACCEL, HD_PM],
    confidence="high",
    tags=["bldc", "erpm", "electrical frequency", "pole pairs", "esc", "brushless", "commutation", "pmsm"],
    constraints=[Constraint.exactly(1, ["pole_pairs", "poles"]),
                 Constraint("poles is even", lambda v: v["poles"] is None or v["poles"] % 2 == 0,
                            fix="magnet poles come in N-S pairs: give an even number")],
    golden=[
        Golden({"speed": "10000 rpm", "poles": 14},
               {"pole_pairs": 7, "electrical_frequency": 1166.666667, "electrical_rpm": 70000.0,
                "commutation_steps_per_rev": 42, "commutation_rate": 7000.0, "electrical_period": 8.571428571e-4},
               source="hand: p = 14/2 = 7; f = 7*10000/60 = 1166.67 Hz; eRPM = 70000; steps = 6*7 = 42; rate = "
                      "42*10000/60 = 7000 Hz; T = 1/1166.67 = 0.857 ms", kind="hand"),
        Golden({"speed": "6000 rpm", "pole_pairs": 1},
               {"electrical_frequency": 100.0, "commutation_steps_per_rev": 6, "commutation_rate": 600.0},
               source="hand: f = 1*6000/60 = 100 Hz; 6*1 = 6 steps/rev (maxon p. 39: 6 x pole pairs); 600 Hz",
               kind="hand"),
        Golden({"speed": "1000 rpm", "poles": 7}, raises="InputError", source="odd pole count refused", kind="hand"),
    ],
)
def bldc_electrical_frequency(speed, pole_pairs, poles):
    p = pole_pairs if pole_pairs is not None else poles // 2
    f = p * speed / 60.0
    return {"pole_pairs": p, "electrical_frequency": f, "electrical_rpm": p * speed,
            "commutation_steps_per_rev": 6 * p, "commutation_rate": 6.0 * f, "electrical_period": 1.0 / f}


@calculator(
    id="induction_motor_slip",
    title="AC induction motor synchronous speed, slip and rotor frequency",
    description="Synchronous speed 120 f / P of an induction (or synchronous) motor, and the slip and rotor "
                "frequency at a given shaft speed.",
    inputs=[
        Input("frequency", "Hz", "supply frequency (50 or 60 Hz mains, or VFD output)", gt=0, max=2000),
        Input("poles", "1", "number of poles P (2, 4, 6, ...; a 4-pole motor runs near 1500/1800 rpm)",
              integer=True, min=2, max=200),
        Input("speed", "rpm", "actual shaft speed (nameplate rated speed)", min=0),
    ],
    outputs=[Output("synchronous_speed", "rpm", "synchronous speed 120 f / P"),
             Output("slip", "1", "slip s = (n_sync - n) / n_sync"),
             Output("slip_speed", "rpm", "n_sync - n"), Output("rotor_frequency", "Hz", "rotor frequency s f")],
    formula=[("n_sync = 120 f / P", CH_SLIP), ("s = (n_sync - n) / n_sync", CH_SLIP), ("f_r = s f", CH_SLIP)],
    assumptions=["balanced polyphase supply"],
    citations=[CH_SLIP, HD_SELECT],
    confidence="high",
    tags=["induction motor", "slip", "synchronous speed", "ac motor", "poles", "vfd", "rpm"],
    constraints=[Constraint("poles is even", lambda v: v["poles"] % 2 == 0, fix="P is the number of poles (even)")],
    golden=[
        Golden({"frequency": "60 Hz", "poles": 4, "speed": "1710 rpm"},
               {"synchronous_speed": 1800.0, "slip": 0.05, "slip_speed": 90.0, "rotor_frequency": 3.0},
               source="hand: n_sync = 120*60/4 = 1800 rpm; s = 90/1800 = 0.05; f_r = 0.05*60 = 3 Hz", kind="hand"),
        Golden({"frequency": "50 Hz", "poles": 6, "speed": "960 rpm"},
               {"synchronous_speed": 1000.0, "slip": 0.04, "rotor_frequency": 2.0},
               source="hand: n_sync = 120*50/6 = 1000 rpm; s = 40/1000 = 0.04; f_r = 2 Hz", kind="hand"),
    ],
)
def induction_motor_slip(frequency, poles, speed):
    ns = 120.0 * frequency / poles
    s = (ns - speed) / ns
    w = []
    if s < 0:
        w.append("speed above synchronous speed: negative slip (the machine is generating)")
    return {"synchronous_speed": ns, "slip": s, "slip_speed": ns - speed, "rotor_frequency": s * frequency,
            "_warnings": w}


@calculator(
    id="dc_motor_time_constants",
    title="DC motor electrical (L/R) and mechanical (R J / Kt^2) time constants",
    description="Electrical time constant of the winding and electromechanical time constant of a DC motor "
                "driving an inertia; the mechanical one is the time to reach 63 % of the final speed after a "
                "voltage step.",
    inputs=[
        Input("resistance", "ohm", "terminal resistance", gt=0),
        Input("inductance", "H", "terminal inductance", gt=0),
        Input("kt", "N*m/A", "torque constant (= Ke in SI)", gt=0),
        Input("inertia", "kg*m^2", "rotor inertia plus load inertia referred to the shaft", gt=0),
    ],
    outputs=[Output("electrical_time_constant", "s", "L / R"),
             Output("mechanical_time_constant", "s", "R J / (Kt Ke) = R J / Kt^2"),
             Output("time_constant_ratio", "1", "mechanical / electrical")],
    formula=[("tau_e = L / R", HD_DC), ("tau_m = R J / Kt^2", MX_ACCEL)],
    assumptions=["linear model; viscous friction neglected", "tau_m >> tau_e for the first-order speed "
                                                             "response to hold"],
    citations=[HD_DC, MX_ACCEL],
    confidence="high",
    tags=["time constant", "mechanical time constant", "electrical time constant", "dc motor", "dynamics",
          "servo bandwidth"],
    golden=[
        Golden({"resistance": "1.2 ohm", "inductance": "0.5 mH", "kt": "0.02 N*m/A", "inertia": "1e-5 kg*m^2"},
               {"electrical_time_constant": 4.166666667e-4, "mechanical_time_constant": 0.03,
                "time_constant_ratio": 72.0},
               source="hand: tau_e = 0.5e-3/1.2 = 0.41667 ms; tau_m = 1.2*1e-5/0.02^2 = 0.03 s; ratio = 72",
               kind="hand"),
        Golden({"resistance": "2 ohm", "inductance": "1 mH", "kt": "0.05 N*m/A", "inertia": "5e-5 kg*m^2"},
               {"electrical_time_constant": 5e-4, "mechanical_time_constant": 0.04},
               source="hand: tau_e = 1e-3/2 = 0.5 ms; tau_m = 2*5e-5/0.0025 = 0.04 s", kind="hand"),
    ],
)
def dc_motor_time_constants(resistance, inductance, kt, inertia):
    te = inductance / resistance
    tm = resistance * inertia / kt ** 2
    return {"electrical_time_constant": te, "mechanical_time_constant": tm, "time_constant_ratio": tm / te}


# =============================================================================================================
@calculator(
    id="motor_winding_selection",
    title="Motor winding selection: minimum Kv (speed constant) for an operating point and voltage",
    description="Target no-load speed and the minimum speed constant (Kv) a winding needs so that the "
                "speed-torque line at the available voltage passes above the most demanding operating point "
                "(highest speed at its torque), using the motor type's speed-torque gradient (maxon method).",
    inputs=[
        Input("operating_speed", "rpm", "motor-shaft speed of the most demanding operating point", min=0),
        Input("operating_torque", "N*m", "motor-shaft torque at that point", min=0),
        Input("speed_torque_gradient", "rpm/(N*m)", "speed-torque gradient of the motor type (datasheet, e.g. "
                                                    "'450 rpm/(mN*m)')", gt=0),
        Input("supply_voltage", "V", "voltage available at the motor terminals (supply minus driver drop)", gt=0),
        Input("speed_margin", "1", "extra margin on the no-load speed (fraction)", default=0.0, min=0, max=1,
              default_note="0 = no margin; maxon p. 42 recommends a regulating reserve of some 20 % for "
                           "servo-controlled drives"),
    ],
    outputs=[Output("target_no_load_speed", "rpm", "required no-load speed n0 = nB + gradient MB, times (1 + "
                                                   "margin)"),
             Output("min_speed_constant", "rpm/V", "minimum speed constant Kv = n0 / U"),
             Output("max_torque_constant", "N*m/A", "torque constant of that winding (30000/pi / Kv)")],
    formula=[("n0 = nB + (dn/dM) * MB  (speed-torque line through the operating point)", MX_SELECT),
             "n0_req = n0 * (1 + margin)", ("Kv_min = n0_req / U", MX_LINE),
             ("Kt = 1 / Kv (SI), Kv [rpm/V] * Kt [mN*m/A] = 30000/pi", MX_CONST)],
    assumptions=["all windings of one motor type have practically the same speed-torque gradient (maxon p. 41)",
                 "unregulated or regulated operation at the given terminal voltage", "speed-torque gradient at "
                 "25 degC (it grows with winding temperature)"],
    citations=[MX_SELECT, MX_LINE, MX_CONST],
    confidence="high",
    tags=["winding selection", "kv", "speed constant", "motor selection", "which kv", "no load speed",
          "maxon", "motor voltage"],
    golden=[
        Golden({"operating_speed": "5040 rpm", "operating_torque": "9.34 mN*m",
                "speed_torque_gradient": "450000 rpm/(N*m)", "supply_voltage": "19 V"},
               {"target_no_load_speed": 9243.0, "min_speed_constant": 486.4736842,
                "max_torque_constant": 0.01962962622},
               source="hand (motor-side point and gradient of the maxon p. 43 example): n0 = 5040 + 450000*0.00934 = "
                      "9243 rpm; Kv = 9243/19 = 486.47 rpm/V; Kt = 9549.30/486.47 = 19.63 mN*m/A", kind="hand"),
        Golden({"operating_speed": "3000 rpm", "operating_torque": "0.1 N*m", "speed_torque_gradient":
                "2000 rpm/(N*m)", "supply_voltage": "24 V", "speed_margin": "20 %"},
               {"target_no_load_speed": 3840.0, "min_speed_constant": 160.0, "max_torque_constant": 0.05968310366},
               source="hand: n0 = 3000 + 2000*0.1 = 3200 rpm; x1.2 = 3840 rpm; Kv = 3840/24 = 160 rpm/V; Kt = "
                      "60/(2*pi*160) = 0.0596831 N*m/A", kind="hand"),
    ],
)
def motor_winding_selection(operating_speed, operating_torque, speed_torque_gradient, supply_voltage,
                            speed_margin):
    n0 = (operating_speed + speed_torque_gradient * operating_torque) * (1.0 + speed_margin)
    kv = n0 / supply_voltage
    ke = 1.0 / convert(kv, "rpm/V", "rad/(s*V)")
    return {"target_no_load_speed": n0, "min_speed_constant": kv, "max_torque_constant": ke}


@calculator(
    id="regen_bus_voltage_rise",
    title="Regenerative braking: DC bus voltage rise from braking an inertia (brake resistor check)",
    description="Kinetic energy returned to the DC bus when a motor brakes an inertia, the resulting bus "
                "capacitor voltage if nothing else absorbs it, the energy the capacitors can absorb up to the "
                "bus limit, and the excess a brake (chopper) resistor or battery must take.",
    inputs=[
        Input("inertia", "kg*m^2", "total inertia (motor + load referred to the motor shaft)", gt=0),
        Input("speed_from", "rad/s", "speed before braking (e.g. '3000 rpm')", gt=0),
        Input("speed_to", "rad/s", "speed after braking", default=0.0, min=0, default_note="0 = brake to standstill"),
        Input("efficiency", "1", "fraction of the kinetic energy that reaches the bus (motor + driver)",
              default=1.0, gt=0, max=1, default_note="1 = all kinetic energy returned (worst case for the bus "
                                                     "voltage)"),
        Input("bus_capacitance", "F", "DC bus capacitance of the driver/supply", gt=0),
        Input("bus_voltage", "V", "bus voltage before braking", gt=0),
        Input("max_bus_voltage", "V", "maximum allowed bus voltage (driver/capacitor/supply limit)", gt=0),
    ],
    outputs=[Output("energy_to_bus", "J", "energy returned to the bus eta J (w1^2 - w2^2) / 2"),
             Output("final_bus_voltage", "V", "bus voltage if the capacitors absorb all of it"),
             Output("absorbable_energy", "J", "energy the capacitors absorb up to max_bus_voltage"),
             Output("excess_energy", "J", "energy a brake resistor (or battery) must absorb"),
             Output("within_limit", "bool", "true if the capacitors alone keep the bus below the limit")],
    formula=[("E = eta J (w1^2 - w2^2) / 2", HRW_ROT),
             ("E = C (V2^2 - V1^2) / 2  =>  V2 = sqrt(V1^2 + 2 E / C)", NR_CAP),
             "E_abs = C (Vmax^2 - V1^2) / 2", "E_excess = max(0, E - E_abs)"],
    assumptions=["no load torque or friction during braking (worst case)", "supply cannot sink current (diode or "
                 "unidirectional supply); a battery bus absorbs the energy instead", "capacitor losses neglected"],
    citations=[HRW_ROT, NR_CAP],
    confidence="high",
    tags=["regenerative braking", "regen", "bus voltage", "brake resistor", "overvoltage", "deceleration",
          "dc bus", "servo drive", "braking energy"],
    constraints=[Constraint("speed_to < speed_from", lambda v: v["speed_to"] < v["speed_from"],
                            fix="braking means speed_to is below speed_from"),
                 Constraint("max_bus_voltage > bus_voltage", lambda v: v["max_bus_voltage"] > v["bus_voltage"],
                            fix="the bus limit must exceed the starting bus voltage")],
    golden=[
        Golden({"inertia": "0.01 kg*m^2", "speed_from": "300 rad/s", "bus_capacitance": "1000 uF",
                "bus_voltage": "24 V", "max_bus_voltage": "50 V"},
               {"energy_to_bus": 450.0, "final_bus_voltage": 948.9868281, "absorbable_energy": 0.962,
                "excess_energy": 449.038, "within_limit": False},
               source="hand: E = 0.5*0.01*300^2 = 450 J; V = sqrt(576 + 900000) = 948.99 V; Eabs = 0.5*1e-3*(2500 - "
                      "576) = 0.962 J; excess = 449.038 J", kind="hand"),
        Golden({"inertia": "1e-4 kg*m^2", "speed_from": "3000 rpm", "efficiency": "80 %",
                "bus_capacitance": "4700 uF", "bus_voltage": "24 V", "max_bus_voltage": "50 V"},
               {"energy_to_bus": 3.947841760, "final_bus_voltage": 47.49665950, "absorbable_energy": 4.5214,
                "excess_energy": 0.0, "within_limit": True},
               source="hand: w = 314.159 rad/s; E = 0.8*0.5*1e-4*98696.0 = 3.94784 J; V = sqrt(576 + "
                      "2*3.94784/0.0047) = sqrt(2255.93) = 47.497 V; Eabs = 0.5*0.0047*1924 = 4.5214 J", kind="hand"),
    ],
)
def regen_bus_voltage_rise(inertia, speed_from, speed_to, efficiency, bus_capacitance, bus_voltage,
                           max_bus_voltage):
    e = efficiency * 0.5 * inertia * (speed_from ** 2 - speed_to ** 2)
    vf = math.sqrt(bus_voltage ** 2 + 2.0 * e / bus_capacitance)
    eabs = 0.5 * bus_capacitance * (max_bus_voltage ** 2 - bus_voltage ** 2)
    ok = vf <= max_bus_voltage
    w = [] if ok else [f"bus would rise to {vf:.4g} V > {max_bus_voltage:g} V: add a brake resistor/chopper for "
                       f"{e - eabs:.4g} J per stop, more bus capacitance, or brake more slowly"]
    return {"energy_to_bus": e, "final_bus_voltage": vf, "absorbable_energy": eabs,
            "excess_energy": max(0.0, e - eabs), "within_limit": ok, "_warnings": w}
