"""Power delivery network (PDN) and decoupling: capacitor impedance with ESR/ESL, target impedance, bulk
capacitance, plane capacitance, via-pair loop inductance, plane cavity resonance, ground bounce."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, calculator, cite, convert

from ._common import C0, EPS0, HAYT8, MU0, NILSSON11, POZAR3, SMITH1999

SERIES_RLC = cite(NILSSON11, "Sec. 9.4-9.5 (impedance of R, L, C in series: Z = R + j(wL - 1/(wC))) and "
                             "Sec. 14.4 (series resonance w0 = 1/sqrt(LC))")
CAP_LAW = cite(NILSSON11, "Sec. 6.2 (capacitor i = C dv/dt; for a constant current dV = I dt / C)")
IND_LAW = cite(NILSSON11, "Sec. 6.1 (inductor v = L di/dt)")
TARGET_Z = cite(SMITH1999, "target impedance of the power distribution system: Z_target = V_dd * "
                           "(allowed ripple fraction) / I_transient")
PARALLEL_PLATE = cite(HAYT8, "Ch. 6 (capacitance of a parallel-plate capacitor C = eps S / d, fringing neglected)")
TWO_WIRE = cite(POZAR3, "Table 2.1 (transmission line parameters; two-wire line: L' = (mu/pi) cosh^-1(D/(2a)))")
CAVITY = cite(POZAR3, "Sec. 6.3 (rectangular cavity resonant frequencies f_mnl = (c/(2 pi sqrt(er))) "
                      "sqrt((m pi/a)^2 + (n pi/b)^2 + (l pi/d)^2)); plane pair = cavity with l = 0 and open "
                      "(magnetic-wall) edges")


# ================================================================================================
@calculator(
    id="capacitor_impedance",
    title="Decoupling capacitor impedance vs frequency with ESR and ESL; self-resonant frequency",
    description="Impedance magnitude of a real capacitor (C in series with ESR and ESL) at a frequency, its "
                "self-resonant frequency, and the impedance of N identical capacitors in parallel - the basic "
                "decoupling / bypass capacitor check.",
    inputs=[Input("capacitance", "F", "capacitance (e.g. '100 nF')", gt=0, max="10 F"),
            Input("esr", "ohm", "equivalent series resistance (datasheet)", min=0, max="100 ohm"),
            Input("esl", "H", "equivalent series inductance including mounting (e.g. '0.5 nH' to '2 nH')",
                  gt=0, max="1 uH", fix="every real capacitor has ESL; use the datasheet value or about 1 nH"),
            Input("frequency", "Hz", "frequency of interest", gt=0, max="100 GHz"),
            Input("count", "1", "number of identical capacitors in parallel", integer=True, default=1,
                  default_note="a single capacitor", min=1, max=100000)],
    outputs=[Output("z", "ohm", "impedance magnitude of one capacitor"),
             Output("z_total", "ohm", "impedance magnitude of the N capacitors in parallel"),
             Output("x_c", "ohm", "capacitive reactance 1/(2 pi f C)"),
             Output("x_l", "ohm", "inductive reactance 2 pi f ESL"),
             Output("srf", "MHz", "self-resonant frequency 1/(2 pi sqrt(ESL C))"),
             Output("region", "text", "capacitive (below SRF), inductive (above SRF) or at resonance")],
    formula=[("|Z| = sqrt(ESR^2 + (2 pi f ESL - 1/(2 pi f C))^2);  f_SRF = 1/(2 pi sqrt(ESL C))", SERIES_RLC),
             "|Z_N| = |Z| / N (identical capacitors in parallel)"],
    assumptions=["series R-L-C model with constant C, ESR and ESL (ceramic capacitors lose C with DC bias and "
                 "temperature)", "identical parallel capacitors share current equally; mounting inductance "
                 "included in ESL"],
    citations=[SERIES_RLC],
    confidence="high",
    tags=["pcb", "decoupling", "bypass capacitor", "esr", "esl", "self resonant frequency", "srf",
          "capacitor impedance", "pdn", "mlcc"],
    golden=[
        Golden({"capacitance": "100 nF", "esr": "20 mohm", "esl": "1 nH", "frequency": "10 MHz", "count": 4},
               {"z": 0.098377526, "z_total": 0.024594382, "srf": 15.915494, "region": "capacitive (below SRF)"},
               rel_tol=1e-7,
               source="hand: Xc = 1/(2 pi 1e7 1e-7) = 0.15915494; Xl = 2 pi 1e7 1e-9 = 0.062831853; |Z| = "
                      "sqrt(0.02^2 + 0.096323090^2) = 0.098377526 ohm; /4 = 0.024594382; SRF = 1/(2 pi 1e-8) = "
                      "15.915494 MHz", kind="hand"),
        Golden({"capacitance": "10 uF", "esr": "5 mohm", "esl": "2 nH", "frequency": "100 MHz"},
               {"z": 1.2564879, "srf": 1.1253954, "region": "inductive (above SRF)"}, rel_tol=1e-7,
               source="hand: Xl = 2 pi 1e8 2e-9 = 1.2566371; Xc = 1.5915494e-4; |Z| = sqrt(0.005^2 + 1.2564779^2) "
                      "= 1.2564879 ohm; SRF = 1/(2 pi sqrt(2e-14)) = 1.1253954 MHz", kind="hand"),
    ],
)
def capacitor_impedance(capacitance, esr, esl, frequency, count):
    w = 2.0 * math.pi * frequency
    xc, xl = 1.0 / (w * capacitance), w * esl
    z = math.hypot(esr, xl - xc)
    srf = 1.0 / (2.0 * math.pi * math.sqrt(esl * capacitance))
    if abs(frequency - srf) <= 1e-6 * srf:
        region = "at self-resonance"
    elif frequency > srf:
        region = "inductive (above SRF)"
    else:
        region = "capacitive (below SRF)"
    return {"z": z, "z_total": z / count, "x_c": xc, "x_l": xl, "srf": convert(srf, "Hz", "MHz"),
            "region": region}


# ================================================================================================
@calculator(
    id="pdn_target_impedance",
    title="Power distribution network (PDN) target impedance",
    description="Maximum impedance the power rail may present (from the regulator through the decoupling "
                "capacitors and planes) so that a load current step causes no more than the allowed ripple: "
                "Z_target = V * ripple / I_step.",
    inputs=[Input("supply_voltage", "V", "rail voltage", gt=0, max="1000 V"),
            Input("ripple", "1", "allowed ripple / droop as a fraction of the rail (e.g. '5 %' or 0.05)", gt=0,
                  max=0.5, range_note="a ripple above 50 % of the rail is not a tolerance"),
            Input("current_step", "A", "transient (step) load current", gt=0)],
    outputs=[Output("z_target", "ohm", "target impedance"),
             Output("allowed_droop", "V", "allowed voltage deviation V * ripple")],
    formula=[("Z_target = V_dd * ripple / I_transient", TARGET_Z)],
    assumptions=["the PDN impedance must stay below Z_target over the whole frequency range of the load current",
                 "the current step is the worst-case transient (not the average current)"],
    citations=[TARGET_Z],
    confidence="high",
    tags=["pcb", "pdn", "target impedance", "power integrity", "decoupling", "ripple", "droop", "core rail"],
    golden=[
        Golden({"supply_voltage": "1.0 V", "ripple": "5 %", "current_step": "10 A"},
               {"z_target": 0.005, "allowed_droop": 0.05}, rel_tol=1e-12,
               source="hand: Z = 1.0*0.05/10 = 0.005 ohm (5 mohm); droop = 50 mV", kind="hand"),
        Golden({"supply_voltage": "3.3 V", "ripple": "3 %", "current_step": "500 mA"}, {"z_target": 0.198},
               rel_tol=1e-12, source="hand: Z = 3.3*0.03/0.5 = 0.198 ohm", kind="hand"),
    ],
)
def pdn_target_impedance(supply_voltage, ripple, current_step):
    dv = supply_voltage * ripple
    return {"z_target": dv / current_step, "allowed_droop": dv}


# ================================================================================================
@calculator(
    id="bulk_capacitance_droop",
    title="Bulk / hold-up capacitance for a load current step and allowed droop (C = I dt / dV)",
    description="Charge-balance sizing of bulk decoupling or hold-up capacitance: give any three of "
                "capacitance, current, duration and allowed droop and the fourth is calculated (e.g. the "
                "capacitance that holds the rail within 50 mV for 10 us at 1 A before the regulator responds).",
    inputs=[Input("capacitance", "uF", "capacitance (omit to calculate)", optional=True, gt=0),
            Input("current", "A", "load current drawn from the capacitor (omit to calculate)", optional=True,
                  gt=0),
            Input("duration", "us", "time the capacitor must supply the current (omit to calculate)",
                  optional=True, gt=0),
            Input("droop", "V", "allowed voltage drop (omit to calculate)", optional=True, gt=0)],
    outputs=[Output("capacitance", "uF", "capacitance"), Output("current", "A", "current"),
             Output("duration", "us", "duration"), Output("droop", "V", "voltage drop")],
    formula=[("C = I * dt / dV", CAP_LAW)],
    assumptions=["constant current drawn entirely from the capacitor", "ESR and ESL drops neglected (add "
                 "I * ESR to the droop for a real capacitor)", "effective capacitance after DC-bias derating"],
    citations=[CAP_LAW],
    confidence="high",
    constraints=[Constraint.exactly(3, ["capacitance", "current", "duration", "droop"],
                                    fix="give exactly three of capacitance, current, duration, droop")],
    tags=["pcb", "bulk capacitance", "hold up", "holdup", "droop", "decoupling", "capacitor sizing", "c = i dt/dv"],
    golden=[
        Golden({"current": "1 A", "duration": "10 us", "droop": "50 mV"}, {"capacitance": 200.0}, rel_tol=1e-12,
               source="hand: C = 1*10e-6/0.05 = 200e-6 F = 200 uF", kind="hand"),
        Golden({"capacitance": "100 uF", "current": "2 A", "duration": "5 us"}, {"droop": 0.1}, rel_tol=1e-12,
               source="hand: dV = 2*5e-6/100e-6 = 0.1 V", kind="hand"),
    ],
)
def bulk_capacitance_droop(capacitance, current, duration, droop):
    c = None if capacitance is None else convert(capacitance, "uF", "F")
    t = None if duration is None else convert(duration, "us", "s")
    if c is None:
        c = current * t / droop
    elif current is None:
        current = c * droop / t
    elif t is None:
        t = c * droop / current
    else:
        droop = current * t / c
    return {"capacitance": convert(c, "F", "uF"), "current": current, "duration": convert(t, "s", "us"),
            "droop": droop}


# ================================================================================================
@calculator(
    id="plane_capacitance",
    title="Power-ground plane pair capacitance (parallel plate)",
    description="Capacitance between a power plane and a ground plane (or any two overlapping copper areas) "
                "separated by a dielectric: C = eps0 er A / d, and per square centimetre.",
    inputs=[Input("length", "mm", "plane overlap length", gt=0),
            Input("width", "mm", "plane overlap width", gt=0),
            Input("separation", "mm", "dielectric thickness between the planes", gt=0),
            Input("er", "1", "relative permittivity of the dielectric", min=1, max=10000)],
    outputs=[Output("capacitance", "nF", "plane-pair capacitance"),
             Output("capacitance_per_area", "pF/cm^2", "capacitance per square centimetre")],
    formula=[("C = eps0 * er * A / d,  A = length * width", PARALLEL_PLATE)],
    assumptions=["fringing fields neglected (plane size >> separation)", "uniform dielectric", "low frequency "
                 "(plane much smaller than a wavelength; see pcb_signal.plane_cavity_resonance)"],
    citations=[PARALLEL_PLATE],
    confidence="high",
    tags=["pcb", "plane capacitance", "interplane capacitance", "plane pair capacitance", "capacitance between "
          "planes", "power ground plane capacitance", "plane pair as a parallel plate capacitor",
          "embedded capacitor", "pdn", "stackup"],
    golden=[
        Golden({"length": "100 mm", "width": "100 mm", "separation": "0.1 mm", "er": 4.3},
               {"capacitance": 3.8073008, "capacitance_per_area": 38.073008}, rel_tol=1e-7,
               source="hand: C = 8.8541878e-12*4.3*0.01/1e-4 = 3.8073008e-9 F = 3.8073 nF; per cm^2 = "
                      "8.8541878e-12*4.3*1e-4/1e-4 = 38.073008 pF", kind="hand"),
        Golden({"length": "50 mm", "width": "30 mm", "separation": "0.076 mm", "er": 3.9},
               {"capacitance": 0.68153946}, rel_tol=1e-7,
               source="hand: C = 8.8541878e-12*3.9*1.5e-3/7.6e-5 = 6.8153946e-10 F = 0.68153946 nF", kind="hand"),
    ],
)
def plane_capacitance(length, width, separation, er):
    a = convert(length, "mm", "m") * convert(width, "mm", "m")
    c = EPS0 * er * a / convert(separation, "mm", "m")
    return {"capacitance": convert(c, "F", "nF"),
            "capacitance_per_area": convert(EPS0 * er / convert(separation, "mm", "m"), "F/m^2", "pF/cm^2")}


# ================================================================================================
@calculator(
    id="via_pair_loop_inductance",
    title="Loop inductance of a via pair (e.g. decoupling-capacitor power and ground vias)",
    description="Inductance of the current loop formed by two parallel vias carrying opposite currents (supply "
                "and return), modelled as a two-wire line: L = (mu0 h / pi) acosh(s/d). Shows why decoupling "
                "vias should be short and close together.",
    inputs=[Input("via_length", "mm", "length of the vias between the capacitor pads and the planes (h)", gt=0),
            Input("via_diameter", "mm", "via (barrel) outer diameter d", gt=0),
            Input("spacing", "mm", "centre-to-centre spacing s of the two vias", gt=0)],
    outputs=[Output("inductance", "nH", "loop inductance of the via pair"),
             Output("inductance_per_length", "nH/mm", "loop inductance per mm of via length")],
    formula=[("L = (mu0 / pi) * h * acosh(s / d)  (two-wire line, D/(2a) = s/d)", TWO_WIRE)],
    assumptions=["two parallel round conductors with equal and opposite currents (two-wire line); plane and "
                 "pad contributions and the capacitor body inductance are not included", "uniform current "
                 "along the vias (h much less than a wavelength)"],
    citations=[TWO_WIRE],
    confidence="medium",
    accuracy="two-wire-line approximation of the via loop; mounted capacitor inductance also includes pads, "
             "traces and the capacitor body",
    constraints=[Constraint("spacing > via_diameter", lambda v: v["spacing"] > v["via_diameter"],
                            fix="the via centres must be further apart than one via diameter")],
    tags=["pcb", "via inductance", "loop inductance", "mounting inductance", "decoupling", "esl", "pdn",
          "capacitor placement"],
    golden=[
        Golden({"via_length": "1.6 mm", "via_diameter": "0.3 mm", "spacing": "1.0 mm"},
               {"inductance": 1.1992450}, rel_tol=1e-6,
               source="hand: mu0/pi = 4.0000000e-7 H/m; acosh(1/0.3) = 1.8738202; L = 4e-7*1.6e-3*1.8738202 = "
                      "1.1992450e-9 H", kind="hand"),
        Golden({"via_length": "0.8 mm", "via_diameter": "0.25 mm", "spacing": "0.65 mm"},
               {"inductance": 0.51502013}, rel_tol=1e-6,
               source="hand: acosh(2.6) = 1.6094379; L = 4e-7*0.8e-3*1.6094379 = 0.51502013 nH", kind="hand"),
    ],
)
def via_pair_loop_inductance(via_length, via_diameter, spacing):
    l_ = MU0 / math.pi * convert(via_length, "mm", "m") * math.acosh(spacing / via_diameter)
    return {"inductance": convert(l_, "H", "nH"), "inductance_per_length": convert(l_, "H", "nH") / via_length}


# ================================================================================================
@calculator(
    id="plane_cavity_resonance",
    title="Power-ground plane pair cavity resonance frequency (mode m, n)",
    description="Resonant frequencies of a rectangular power/ground plane pair acting as a cavity with open "
                "edges: f_mn = (c / (2 sqrt(er))) sqrt((m/a)^2 + (n/b)^2). The PDN impedance peaks near these "
                "frequencies.",
    inputs=[Input("length", "mm", "plane length a", gt=0),
            Input("width", "mm", "plane width b", gt=0),
            Input("er", "1", "relative permittivity of the dielectric between the planes", min=1, max=100),
            Input("m", "1", "mode index along the length", integer=True, default=1,
                  default_note="lowest mode along the length", min=0, max=100),
            Input("n", "1", "mode index along the width", integer=True, default=0,
                  default_note="(1, 0) is the lowest mode when length >= width", min=0, max=100)],
    outputs=[Output("f_resonance", "MHz", "resonant frequency of mode (m, n)"),
             Output("half_wavelength", "mm", "half of the dielectric wavelength at that frequency")],
    formula=[("f_mn = (c / (2 sqrt(er))) * sqrt((m/a)^2 + (n/b)^2)", CAVITY)],
    assumptions=["open (magnetic-wall) plane edges, fringing neglected", "plane spacing much smaller than the "
                 "wavelength", "no decoupling capacitors or vias loading the cavity (they shift the modes)"],
    citations=[CAVITY],
    confidence="medium",
    accuracy="a few percent for a bare plane pair; capacitors and vias shift and damp the modes",
    constraints=[Constraint("m + n >= 1", lambda v: v["m"] + v["n"] >= 1, fix="mode (0, 0) does not resonate")],
    tags=["pcb", "plane resonance", "cavity resonance", "power plane", "emi", "pdn", "board resonance"],
    golden=[
        Golden({"length": "100 mm", "width": "80 mm", "er": 4.3}, {"f_resonance": 722.86381}, rel_tol=1e-7,
               source="hand: f10 = 299792458/(2*sqrt(4.3)*0.1) = 299792458/0.41472883 = 722.86381 MHz",
               kind="hand"),
        Golden({"length": "100 mm", "width": "80 mm", "er": 4.3, "m": 1, "n": 1}, {"f_resonance": 1157.1467},
               rel_tol=1e-7,
               source="hand: f11 = (299792458/(2*2.0736441))*sqrt(10^2 + 12.5^2) = 72286381*16.007811 = 1157.1467 "
                      "MHz", kind="hand"),
    ],
)
def plane_cavity_resonance(length, width, er, m, n):
    a, b = convert(length, "mm", "m"), convert(width, "mm", "m")
    f = C0 / (2.0 * math.sqrt(er)) * math.sqrt((m / a) ** 2 + (n / b) ** 2)
    return {"f_resonance": convert(f, "Hz", "MHz"),
            "half_wavelength": convert(C0 / (f * math.sqrt(er)) / 2.0, "m", "mm")}


# ================================================================================================
@calculator(
    id="ground_bounce",
    title="Ground bounce / simultaneous switching noise V = N L dI/dt",
    description="Voltage induced across a shared ground (or power) inductance when N outputs switch together: "
                "V = N * L * dI / dt, with dI the current step of each output and dt its rise time.",
    inputs=[Input("inductance", "nH", "shared ground/power path inductance (package pin, via, trace)", gt=0),
            Input("current_step", "mA", "current step of each switching output", gt=0),
            Input("rise_time", "ns", "rise (or fall) time of the current step", gt=0),
            Input("n_outputs", "1", "number of outputs switching simultaneously", integer=True, default=1,
                  default_note="one output", min=1, max=10000)],
    outputs=[Output("v_bounce", "V", "induced bounce voltage"),
             Output("di_dt", "A/s", "total dI/dt through the shared inductance")],
    formula=[("V = L * dI/dt = N * L * dI / dt_rise", IND_LAW)],
    assumptions=["linear current ramp over the rise time", "all outputs share the same inductance and switch at "
                 "the same instant (worst case)", "mutual inductance neglected"],
    citations=[IND_LAW],
    confidence="high",
    tags=["pcb", "ground bounce", "ssn", "simultaneous switching noise", "l di/dt", "power integrity",
          "signal integrity"],
    golden=[
        Golden({"inductance": "5 nH", "current_step": "20 mA", "rise_time": "1 ns", "n_outputs": 8},
               {"v_bounce": 0.8}, rel_tol=1e-12,
               source="hand: V = 8*5e-9*0.02/1e-9 = 0.8 V", kind="hand"),
        Golden({"inductance": "2 nH", "current_step": "100 mA", "rise_time": "0.5 ns"},
               {"v_bounce": 0.4, "di_dt": 2.0e8}, rel_tol=1e-12,
               source="hand: dI/dt = 0.1/0.5e-9 = 2e8 A/s; V = 2e-9*2e8 = 0.4 V", kind="hand"),
    ],
)
def ground_bounce(inductance, current_step, rise_time, n_outputs):
    di_dt = n_outputs * convert(current_step, "mA", "A") / convert(rise_time, "ns", "s")
    return {"v_bounce": convert(inductance, "nH", "H") * di_dt, "di_dt": di_dt}
