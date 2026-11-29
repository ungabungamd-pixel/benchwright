"""The motor bus of a multirotor or robot: the bulk capacitor across the ESC's battery pads."""
from __future__ import annotations

import math

from engcalc.core import Golden, Input, Output, calculator

from ._helpers import neighbours, record_series_value, series_mantissas
from . import _refs as R

_ERICKSON2 = "R. W. Erickson, D. Maksimovic, Fundamentals of Power Electronics, 2nd ed., Kluwer Academic (2001)"
_CHARGE = R.cite(_ERICKSON2, "Ch. 2 'Principles of Steady-State Converter Analysis' (capacitor charge balance: "
                              "the input capacitor supplies the switch current above the average input current "
                              "during the on time, so dQ = I D (1 - D) / f_sw and dV = dQ / C; its RMS current "
                              "is I sqrt(D (1 - D)), largest at D = 0.5)")


@calculator(
    id="motor_bus_capacitor",
    title="Bulk capacitor for a motor bus: capacitance from the allowed droop, RMS ripple current",
    description="How much bulk capacitance a PWM motor drive needs across its battery input so the bus droops by "
                "no more than a chosen fraction of its voltage within one PWM period, at the drive's peak "
                "current and the worst-case 50 % duty. Rounds up to the next E6 value. Also gives the RMS ripple "
                "current at that point, which on a small drone mostly flows in the ESC's own ceramic capacitors.",
    inputs=[Input("v_bus", "V", "bus voltage (full charge is the worst case for the voltage rating; any value "
                                "works for the droop)", gt=0, max=600),
            Input("i_peak", "A", "peak current the drive pulls from the bus (all motors at full throttle)", gt=0,
                  max=2000),
            Input("f_pwm", "Hz", "PWM frequency of the motor drive", default="24 kHz", gt=1000, max="1 MHz",
                  default_note="AM32 and BLHeli_32 ship at 24 kHz PWM by default"),
            Input("droop", "%", "allowed bus droop within one PWM period, as a percentage of v_bus",
                  default="5 %", gt=0, max=50,
                  default_note="Benchwright assumption: keeps the flight controller's 5 V source and the ESC's "
                               "gate drive well inside their input range"),
            Input("duty", "%", "PWM duty at the worst point", default="50 %", gt=0, lt=100,
                  default_note="charge and RMS ripple both peak at 50 % duty")],
    outputs=[Output("charge", "uC", "charge the capacitor supplies per PWM period"),
             Output("droop_v", "V", "allowed droop in volts"),
             Output("c_min", "uF", "smallest capacitance that keeps the droop inside the limit"),
             Output("c_e6", "uF", "next E6 value at or above c_min"),
             Output("ripple_rms", "A", "RMS ripple current through the input capacitance at that duty")],
    formula=["dQ = I_peak D (1 - D) / f_pwm",
             "dV = droop x v_bus",
             "C_min = dQ / dV, rounded up to E6",
             "I_ripple,rms = I_peak sqrt(D (1 - D))"],
    assumptions=["the drive behaves like a buck converter seen from its input: one switching cell, current "
                 "steady through the PWM period; a three-phase drive with overlapping phases needs less",
                 "battery lead inductance supplies none of the pulse current within one PWM period",
                 "the capacitor's ESR drop is not included; low-ESR parts keep it small"],
    citations=[_CHARGE],
    confidence="medium",
    tags=["bulk capacitor", "esc capacitor", "motor bus capacitor", "low esr capacitor", "input capacitor",
          "pwm ripple", "drone capacitor", "pdb capacitor", "ripple current"],
    golden=[
        Golden({"v_bus": "25.2 V", "i_peak": "128.35 A"},
               {"charge": 1336.979, "droop_v": 1.26, "c_min": 1061.094, "c_e6": 1500.0, "ripple_rms": 64.175},
               rel_tol=1e-4,
               source="hand: dQ = 128.35 x 0.25 / 24000 = 1336.98 uC; dV = 0.05 x 25.2 = 1.26 V; C = 1061.1 uF -> "
                      "E6 1500 uF; I_rms = 128.35 x 0.5 = 64.18 A", kind="hand"),
        Golden({"v_bus": "16.8 V", "i_peak": "60 A", "f_pwm": "48 kHz", "droop": "10 %"},
               {"charge": 312.5, "droop_v": 1.68, "c_min": 186.012, "c_e6": 220.0, "ripple_rms": 30.0},
               rel_tol=1e-4,
               source="hand: dQ = 60 x 0.25 / 48000 = 312.5 uC; dV = 1.68 V; C = 186.0 uF -> E6 220 uF; "
                      "I_rms = 30 A", kind="hand"),
    ],
)
def motor_bus_capacitor(v_bus, i_peak, f_pwm, droop, duty):
    d = duty / 100.0
    q = i_peak * d * (1 - d) / f_pwm * 1e6            # uC
    dv = droop / 100.0 * v_bus
    c = q / dv                                        # uF
    _, hi, _, _ = neighbours(c * 1e-6, series_mantissas("E6"))
    record_series_value("E6", round(hi / 10.0 ** math.floor(math.log10(hi) + 1e-9), 3))
    return {"charge": q, "droop_v": dv, "c_min": c, "c_e6": hi * 1e6, "ripple_rms": i_peak * math.sqrt(d * (1 - d))}
