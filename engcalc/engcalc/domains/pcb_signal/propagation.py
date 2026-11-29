"""Signal propagation on PCB lines: delay, electrical length, skew, L/C per length, capacitive loading, edge
rates and terminations."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, calculator, cite, convert

from ._common import AN905, AN905_URL, C0, JOHNSON1993, NILSSON11, POZAR3

TPD = cite(POZAR3, "Sec. 2.1 (TEM wave on a line: phase velocity v_p = c/sqrt(e_eff), wavelength "
                   "lambda = v_p/f, beta = 2 pi/lambda); quasi-TEM PCB lines use the effective permittivity")
TEM = cite(POZAR3, "Sec. 2.1 (TEM line: Z0 = sqrt(L/C), v_p = 1/sqrt(L C)); hence C' = t_pd/Z0, L' = Z0 t_pd")
AN905_DELAY = cite(AN905, "Side Two intrinsic delay: stripline t_pd = sqrt(er)/c (example er = 2.8 -> 56 ps/cm, "
                          "142 ps/in)", AN905_URL)
AN905_C0L0 = cite(AN905, "Side Three intrinsic C0 and L0: C0 = t_pd/Z0, L0 = Z0 t_pd (examples 75 ohm microstrip "
                         "on er 3.8: 0.70 pF/cm, 3.95 nH/cm; 35 ohm stripline on er 2.4: 1.47 pF/cm, 1.8 nH/cm)",
                  AN905_URL)
_EEFF = Input("e_eff", "1", "effective relative permittivity of the line (er for stripline; from "
              "pcb_signal.microstrip_impedance for microstrip)", min=1, max=128)


# ================================================================================================
@calculator(
    id="propagation_delay",
    title="Propagation delay and velocity on a PCB trace",
    description="Signal velocity, delay per length (ps/mm and ps/in) and total flight time of a trace from its "
                "effective permittivity: t_pd = sqrt(e_eff)/c. For stripline e_eff = er.",
    inputs=[_EEFF, Input("length", "mm", "trace length", gt=0)],
    outputs=[Output("delay", "ps", "total propagation delay (flight time)"),
             Output("delay_per_length", "ps/mm", "delay per millimetre"),
             Output("delay_per_inch", "ps/in", "delay per inch"),
             Output("velocity", "m/s", "propagation velocity c/sqrt(e_eff)"),
             Output("velocity_factor", "1", "velocity as a fraction of c")],
    formula=[("v = c / sqrt(e_eff);  t_pd = sqrt(e_eff) / c;  delay = t_pd * length", TPD)],
    assumptions=["TEM or quasi-TEM propagation, no dispersion", "unloaded line (see pcb_signal.loaded_line for "
                 "capacitive loads)"],
    citations=[TPD, AN905_DELAY],
    confidence="high",
    tags=["pcb", "propagation delay", "flight time", "ps per inch", "ps/mm", "signal speed", "velocity factor",
          "timing", "trace delay"],
    golden=[
        Golden({"e_eff": 2.8, "length": "1 cm"}, {"delay": 56.0, "delay_per_inch": 142.0},
               tol={"delay": 5e-3, "delay_per_inch": 5e-3},
               source="AN-905 (Mears 1996) Side Two: stripline on er = 2.8 -> 56 ps/cm and 142 ps/in",
               kind="published"),
        Golden({"e_eff": 4, "length": "1 m"}, {"delay": 6671.2819, "velocity": 149896229.0,
                                               "velocity_factor": 0.5}, rel_tol=1e-7,
               source="hand: v = 299792458/2 = 149896229 m/s; delay = 1/149896229 = 6.6712819 ns", kind="hand"),
    ],
)
def propagation_delay(e_eff, length):
    tpd = math.sqrt(e_eff) / C0
    return {"delay": convert(tpd * convert(length, "mm", "m"), "s", "ps"),
            "delay_per_length": convert(tpd, "s/m", "ps/mm"), "delay_per_inch": convert(tpd, "s/m", "ps/in"),
            "velocity": C0 / math.sqrt(e_eff), "velocity_factor": 1.0 / math.sqrt(e_eff)}


# ================================================================================================
@calculator(
    id="electrical_length",
    title="Electrical length: phase (degrees) of a trace at a frequency, or length for a phase",
    description="Guided wavelength and electrical length of a line: give the length to get the phase in "
                "degrees (and the fraction of a wavelength), or give the phase (e.g. 90 deg for a quarter-wave "
                "line) to get the physical length.",
    inputs=[_EEFF,
            Input("frequency", "Hz", "signal frequency", gt=0),
            Input("length", "mm", "physical length (give this OR phase)", optional=True, gt=0),
            Input("phase", "deg", "electrical length (give this OR length), e.g. '90 deg'", optional=True, gt=0)],
    outputs=[Output("length", "mm", "physical length"),
             Output("phase", "deg", "electrical length in degrees"),
             Output("wavelength", "mm", "guided wavelength c/(f sqrt(e_eff))"),
             Output("fraction_of_wavelength", "1", "length / guided wavelength")],
    formula=[("lambda_g = c / (f * sqrt(e_eff));  phase = 360 deg * length / lambda_g", TPD)],
    assumptions=["quasi-TEM line with constant e_eff over frequency (no dispersion)"],
    citations=[TPD],
    confidence="high",
    constraints=[Constraint.exactly(1, ["length", "phase"], fix="give length OR phase")],
    tags=["pcb", "electrical length", "quarter wave", "wavelength", "phase", "degrees", "lambda", "rf"],
    golden=[
        Golden({"e_eff": 1.87, "frequency": "2.5 GHz", "phase": "90 deg"}, {"length": 21.9}, rel_tol=2e-3,
               source="Pozar 3e Sec. 3.8 Example 3.7: 90 deg at 2.5 GHz on e_eff = 1.87 -> l = 2.19 cm",
               kind="published"),
        Golden({"e_eff": 4, "frequency": "1 GHz", "length": "10 mm"},
               {"phase": 24.016615, "wavelength": 149.896229}, rel_tol=1e-7,
               source="hand: lambda_g = 299792458/(1e9*2) = 149.896229 mm; phase = 360*10/149.896229 = 24.016615 "
                      "deg", kind="hand"),
    ],
)
def electrical_length(e_eff, frequency, length, phase):
    lam = convert(C0 / (frequency * math.sqrt(e_eff)), "m", "mm")
    if length is None:
        length = lam * phase / 360.0
    return {"length": length, "phase": 360.0 * length / lam, "wavelength": lam, "fraction_of_wavelength": length / lam}


# ================================================================================================
@calculator(
    id="length_matching_skew",
    title="Length mismatch to timing skew (and allowed mismatch for a skew budget)",
    description="Converts a trace length mismatch (e.g. within a differential pair or a DDR byte lane) into "
                "timing skew, or a skew budget into the allowed length mismatch, from the line's effective "
                "permittivity.",
    inputs=[_EEFF,
            Input("length_mismatch", "mm", "length difference (give this OR skew)", optional=True, min=0),
            Input("skew", "ps", "timing skew (give this OR length_mismatch)", optional=True, min=0)],
    outputs=[Output("skew", "ps", "timing skew"),
             Output("length_mismatch", "mm", "length difference"),
             Output("delay_per_length", "ps/mm", "delay per mm used")],
    formula=[("skew = dL * sqrt(e_eff) / c;  dL = skew * c / sqrt(e_eff)", TPD)],
    assumptions=["both traces have the same e_eff (same layer and geometry)", "no dispersion"],
    citations=[TPD],
    confidence="high",
    constraints=[Constraint.exactly(1, ["length_mismatch", "skew"], fix="give length_mismatch OR skew")],
    tags=["pcb", "skew", "length matching", "length tuning", "differential pair", "ddr", "timing budget",
          "serpentine", "mismatch"],
    golden=[
        Golden({"e_eff": 3.4, "length_mismatch": "5 mm"}, {"skew": 30.75309}, rel_tol=1e-6,
               source="hand: t_pd = sqrt(3.4)/299792458 = 6.150618 ps/mm; skew = 5*6.150618 = 30.75309 ps",
               kind="hand"),
        Golden({"e_eff": 3.4, "skew": "10 ps"}, {"length_mismatch": 1.6258529}, rel_tol=1e-6,
               source="hand: dL = 10/6.150618 = 1.6258529 mm", kind="hand"),
    ],
)
def length_matching_skew(e_eff, length_mismatch, skew):
    tpd = convert(math.sqrt(e_eff) / C0, "s/m", "ps/mm")
    if skew is None:
        skew = length_mismatch * tpd
    else:
        length_mismatch = skew / tpd
    return {"skew": skew, "length_mismatch": length_mismatch, "delay_per_length": tpd}


# ================================================================================================
@calculator(
    id="line_capacitance_inductance",
    title="Transmission line capacitance and inductance per length from Z0 and e_eff",
    description="Intrinsic capacitance and inductance per unit length of a line (pF/m, nH/m, also per cm and per "
                "inch) from its characteristic impedance and effective permittivity.",
    inputs=[Input("z0", "ohm", "characteristic impedance", gt=1, max=1000), _EEFF],
    outputs=[Output("c_per_length", "pF/m", "capacitance per metre"),
             Output("l_per_length", "nH/m", "inductance per metre"),
             Output("c_per_inch", "pF/in", "capacitance per inch"),
             Output("l_per_inch", "nH/in", "inductance per inch"),
             Output("delay_per_length", "ps/mm", "delay per mm")],
    formula=[("t_pd = sqrt(e_eff)/c;  C' = t_pd / Z0;  L' = Z0 * t_pd", TEM)],
    assumptions=["TEM / quasi-TEM lossless line"],
    citations=[TEM, AN905_C0L0],
    confidence="high",
    tags=["pcb", "capacitance per length", "inductance per length", "pf per inch", "nh per inch",
          "transmission line", "c0", "l0"],
    golden=[
        Golden({"z0": "75 ohm", "e_eff": 2.475}, {"c_per_length": 70.0, "l_per_length": 395.0},
               tol={"c_per_length": 1e-2, "l_per_length": 1e-2},
               source="AN-905 (Mears 1996) Side Three example 1: 75 ohm microstrip, er = 3.8 (e_eff = 0.475*3.8 + "
                      "0.67 = 2.475) -> C0 = 0.70 pF/cm, L0 = 3.95 nH/cm", kind="published"),
        Golden({"z0": "35 ohm", "e_eff": 2.4}, {"c_per_length": 147.0, "l_per_length": 180.0}, rel_tol=1e-2,
               source="AN-905 Side Three example 2: 35 ohm stripline, er = 2.4 -> 1.47 pF/cm, 1.8 nH/cm",
               kind="published"),
        Golden({"z0": "50 ohm", "e_eff": 4}, {"c_per_length": 133.42564, "l_per_length": 333.56410}, rel_tol=1e-7,
               source="hand: t_pd = 2/299792458 = 6.6712819 ns/m; C = 6.6712819e-9/50 = 133.42564 pF/m; "
                      "L = 50*6.6712819e-9 = 333.56410 nH/m", kind="hand"),
    ],
)
def line_capacitance_inductance(z0, e_eff):
    tpd = math.sqrt(e_eff) / C0
    c, l_ = tpd / z0, tpd * z0
    return {"c_per_length": convert(c, "F/m", "pF/m"), "l_per_length": convert(l_, "H/m", "nH/m"),
            "c_per_inch": convert(c, "F/m", "pF/in"), "l_per_inch": convert(l_, "H/m", "nH/in"),
            "delay_per_length": convert(tpd, "s/m", "ps/mm")}


# ================================================================================================
AN905_LOADED = cite(AN905, "Side Four / Appendix A (loaded propagation delay t_pd' = t_pd sqrt(1 + CD/C0), CD = "
                           "total load capacitance / line length; worked examples 4 pF/cm -> 120 ps/cm and 4 pF/in "
                           "-> 190 ps/in). Cited for the DELAY only: its slide-rule Z0' readings in the same examples "
                           "(factors 2.13 and 1.53 -> 24 ohm and 33 ohm) do not follow Z0/sqrt(1 + CD/C0) (factors "
                           "2.154 and 1.660 -> 23.2 and 30.1 ohm)", AN905_URL)
LOADED_DERIV = cite(POZAR3, "Sec. 2.1 (lossless line: Z0 = sqrt(L/C), v_p = 1/sqrt(L C)); spreading the load "
                            "capacitance along the line adds CD to the line capacitance per length, C -> C0 + CD "
                            "with L unchanged, so Z0' = sqrt(L/(C0 + CD)) = Z0/sqrt(1 + CD/C0) and t_pd' = "
                            "sqrt(L (C0 + CD)) = t_pd sqrt(1 + CD/C0) (derivation from the cited relations)")


@calculator(
    id="loaded_line",
    title="Capacitively loaded line: reduced impedance and extra delay (bus with many loads)",
    description="Effect of lumped loads (device inputs, vias, stubs) spread along a line: the loaded impedance "
                "drops and the delay grows by sqrt(1 + CD/C0), where CD is the added capacitance per length.",
    inputs=[Input("z0", "ohm", "unloaded characteristic impedance", gt=1, max=1000), _EEFF,
            Input("load_capacitance", "pF", "TOTAL capacitance of all loads along the line", min=0),
            Input("length", "mm", "length of line over which the loads are spread", gt=0)],
    outputs=[Output("z0_loaded", "ohm", "apparent (loaded) impedance"),
             Output("delay_per_length_loaded", "ps/mm", "loaded delay per mm"),
             Output("delay_total_loaded", "ps", "loaded delay over the length"),
             Output("c_intrinsic", "pF/mm", "intrinsic line capacitance per mm C0"),
             Output("loading_factor", "1", "sqrt(1 + CD/C0)")],
    formula=[("C0 = t_pd / Z0;  CD = C_load / length", TEM),
             ("Z0' = sqrt(L0/(C0 + CD)) = Z0 / sqrt(1 + CD/C0)", LOADED_DERIV),
             ("t_pd' = sqrt(L0 (C0 + CD)) = t_pd * sqrt(1 + CD/C0)", AN905_LOADED)],
    assumptions=["load spacing small compared with the distance the edge travels during its rise time, so the "
                 "loads act as distributed capacitance", "lossless line"],
    citations=[LOADED_DERIV, AN905_LOADED, TEM],
    confidence="medium",
    accuracy="approximation of lumped loads as distributed capacitance; AN-905's published delays are reproduced "
             "within 1.5 %, its slide-rule Z0' readings are 3-9 % higher than this formula",
    tags=["pcb", "loaded line", "bus loading", "capacitive load", "loaded impedance", "multidrop", "ddr address",
          "fanout", "propagation delay"],
    golden=[
        Golden({"z0": "50 ohm", "e_eff": 2.7125, "load_capacitance": "4 pF", "length": "1 cm"},
               {"delay_per_length_loaded": 12.0}, rel_tol=2e-2,
               source="AN-905 (Mears 1996) Side Four metric example 1: 4 pF/cm on a 50 ohm microstrip, er = 4.3 "
                      "(e_eff = 0.475*4.3 + 0.67 = 2.7125) -> 120 ps/cm (slide rule; formula gives 118.3 ps/cm). "
                      "AN-905's Z0' reading of 24 ohm here is NOT checked: it does not follow Z0/sqrt(1 + CD/C0) "
                      "(23.2 ohm); the Z0' check is the hand golden below", kind="published"),
        Golden({"z0": "50 ohm", "e_eff": 1.81, "load_capacitance": "4 pF", "length": "1 in"},
               {"delay_total_loaded": 190.0}, rel_tol=1e-2,
               source="AN-905 English-units example: 4 pF/in on a 50 ohm microstrip, er = 2.4 (e_eff = 1.81) -> "
                      "190 ps/in (formula 189.2 ps). AN-905's Z0' reading of 33 ohm is NOT checked: the formula gives "
                      "30.1 ohm. AN-905 is internally inconsistent there: it reads a Z0' factor of 1.53 (step B) while "
                      "its delay reading, 190 ps/in against the unloaded 114 ps/in, implies 1.67; sqrt(L/C) theory "
                      "makes both factors equal (formula: 1.660)", kind="published"),
        Golden({"z0": "50 ohm", "e_eff": 2.7125, "load_capacitance": "4 pF", "length": "1 cm"},
               {"z0_loaded": 23.210566, "loading_factor": 2.1541913, "c_intrinsic": 0.10987381}, rel_tol=1e-6,
               source="hand (Pozar 3e Sec. 2.1 Z0 = sqrt(L/C) with C -> C0 + CD): t_pd = sqrt(2.7125)/299792458 = "
                      "5.4936903 ps/mm; C0 = t_pd/Z0 = 0.10987381 pF/mm; CD = 4 pF/10 mm = 0.4 pF/mm; "
                      "sqrt(1 + 0.4/0.10987381) = 2.1541913; Z0' = 50/2.1541913 = 23.210566 ohm", kind="hand"),
        Golden({"z0": "50 ohm", "e_eff": 1.81, "load_capacitance": "4 pF", "length": "1 in"},
               {"z0_loaded": 30.125958, "delay_total_loaded": 189.18271}, rel_tol=1e-6,
               source="hand: t_pd = sqrt(1.81)/299792458 = 4.4876459 ps/mm; C0 = 0.089752919 pF/mm; CD = 4/25.4 = "
                      "0.15748031 pF/mm; factor sqrt(1 + 1.7545983) = 1.6596982; Z0' = 50/1.6596982 = 30.125958 ohm; "
                      "delay = 4.4876459*1.6596982*25.4 = 189.18271 ps", kind="hand"),
        Golden({"z0": "50 ohm", "e_eff": 4, "load_capacitance": "0 pF", "length": "100 mm"},
               {"z0_loaded": 50.0, "loading_factor": 1.0}, rel_tol=1e-12,
               source="hand: CD = 0 gives sqrt(1 + 0) = 1, so Z0' = Z0 = 50 ohm", kind="hand"),
    ],
)
def loaded_line(z0, e_eff, load_capacitance, length):
    tpd = math.sqrt(e_eff) / C0                                   # s/m
    c0 = tpd / z0                                                 # F/m
    cd = convert(load_capacitance, "pF", "F") / convert(length, "mm", "m")
    f = math.sqrt(1.0 + cd / c0)
    tpd_l = tpd * f
    return {"z0_loaded": z0 / f, "delay_per_length_loaded": convert(tpd_l, "s/m", "ps/mm"),
            "delay_total_loaded": convert(tpd_l * convert(length, "mm", "m"), "s", "ps"),
            "c_intrinsic": convert(c0, "F/m", "pF/mm"), "loading_factor": f}


# ================================================================================================
JG_KNEE = cite(JOHNSON1993, "Sec. 1.1 (knee frequency F_knee = 0.5/T_r)")
JG_LUMPED = cite(JOHNSON1993, "Ch. 1 (lumped versus distributed systems: a circuit behaves as lumped when its "
                              "dimensions are below about 1/6 of the effective length of the rising edge, "
                              "l = T_r / D)")
RC_RISE = cite(NILSSON11, "Sec. 7.2-7.4 (first-order step response v = 1 - exp(-t/tau): 10-90 % rise time "
                          "tau ln 9; with f_3dB = 1/(2 pi tau): f_3dB = ln 9 / (2 pi T_r) = 0.35/T_r)")


@calculator(
    id="edge_rate_rules",
    title="Rise time: knee frequency, bandwidth, edge length, when a trace needs termination",
    description="From a signal's 10-90 % rise time: the knee frequency 0.5/Tr (highest frequency that matters "
                "for digital edges), the single-pole bandwidth 0.35/Tr, the spatial length of the edge on the "
                "line, and the longest trace that still behaves as a lumped (unterminated-OK) connection.",
    inputs=[Input("rise_time", "ps", "10-90 % rise time of the signal edge", gt=0, max="1 ms"), _EEFF],
    outputs=[Output("f_knee", "MHz", "knee frequency 0.5/Tr (Johnson & Graham)"),
             Output("f_3db_single_pole", "MHz", "-3 dB bandwidth of a single-pole response with this rise time"),
             Output("edge_length", "mm", "length of line the edge occupies, Tr / t_pd"),
             Output("max_lumped_length", "mm", "longest trace that behaves as lumped, edge_length/6")],
    formula=[("F_knee = 0.5 / Tr", JG_KNEE), ("f_3dB = ln(9) / (2 pi Tr) = 0.35 / Tr", RC_RISE),
             ("edge length l = Tr / t_pd,  t_pd = sqrt(e_eff)/c;  lumped if length < l/6", JG_LUMPED)],
    assumptions=["rules of thumb for digital edges (Johnson & Graham)", "single-pole (RC) response for the "
                 "0.35/Tr bandwidth"],
    citations=[JG_KNEE, JG_LUMPED, RC_RISE],
    confidence="low",
    accuracy="rules of thumb; termination is commonly considered when the trace exceeds edge_length/6",
    tags=["pcb", "rise time", "knee frequency", "bandwidth", "critical length", "when to terminate", "lumped",
          "signal integrity", "edge rate", "0.35/tr"],
    golden=[
        Golden({"rise_time": "1 ns", "e_eff": 4},
               {"f_knee": 500.0, "f_3db_single_pole": 349.69915, "edge_length": 149.896229,
                "max_lumped_length": 24.982705}, rel_tol=1e-7,
               source="hand: 0.5/1e-9 = 500 MHz; ln9/(2 pi 1e-9) = 349.69915 MHz; t_pd = 6.6712819 ps/mm, "
                      "l = 1000/6.6712819 = 149.896229 mm; /6 = 24.982705 mm", kind="hand"),
        Golden({"rise_time": "200 ps", "e_eff": 3}, {"f_knee": 2500.0, "edge_length": 34.617051}, rel_tol=1e-7,
               source="hand: 0.5/200e-12 = 2.5 GHz; t_pd = sqrt(3)/c = 5.7774 ps/mm; l = 200/5.7774 = 34.617051 mm",
               kind="hand"),
    ],
)
def edge_rate_rules(rise_time, e_eff):
    tr = convert(rise_time, "ps", "s")
    tpd = math.sqrt(e_eff) / C0
    edge = tr / tpd
    return {"f_knee": convert(0.5 / tr, "Hz", "MHz"),
            "f_3db_single_pole": convert(math.log(9.0) / (2.0 * math.pi * tr), "Hz", "MHz"),
            "edge_length": convert(edge, "m", "mm"), "max_lumped_length": convert(edge / 6.0, "m", "mm")}


# ================================================================================================
GAMMA = cite(POZAR3, "Sec. 2.3 (terminated lossless line: reflection coefficient Gamma = (ZL - Z0)/(ZL + Z0))")
JG_TERM = cite(JOHNSON1993, "Ch. 6 (Terminations: series (source) termination R = Z0 - R_driver; end "
                            "termination)")
AN905_GAMMA = cite(AN905, "Side Four reflection coefficient: rho_L = (RL - Z0)/(RL + Z0), rho_S = (RS - Z0)/(RS + Z0); "
                          "example 50 ohm line terminated in 75 ohm -> rho_L = +0.2", AN905_URL)
DIVIDER = cite(NILSSON11, "Sec. 3.3 (voltage divider: the launched wave is V * Z0/(Z0 + R_source))")


@calculator(
    id="line_termination",
    title="Reflections and series termination: Gamma at load and source, launched and arrival voltage",
    description="Reflection coefficients at the load and the source of a line, the series (source) "
                "termination resistor that matches the driver to the line, the fraction of the driver voltage "
                "launched onto the line and the first voltage step arriving at the load (open/high-impedance "
                "load if r_load is omitted, e.g. a CMOS input).",
    inputs=[Input("z0", "ohm", "characteristic impedance of the line", gt=1, max=1000),
            Input("r_source", "ohm", "driver output resistance", min=0, max="1 Mohm"),
            Input("r_load", "ohm", "load resistance (omit for an open / high-impedance load)", optional=True,
                  min=0, max="1 Gohm")],
    outputs=[Output("gamma_load", "1", "reflection coefficient at the load"),
             Output("gamma_source", "1", "reflection coefficient at the source"),
             Output("r_series", "ohm", "series termination resistor Z0 - R_source (0 if the driver is already "
                    ">= Z0)"),
             Output("launched_fraction", "1", "launched step / open-circuit driver voltage: Z0/(Z0 + Rs)"),
             Output("arrival_fraction", "1", "first step at the load / driver voltage: launched (1 + Gamma_L)")],
    formula=[("Gamma_L = (RL - Z0)/(RL + Z0) (Gamma_L = 1 for an open load);  Gamma_S = (RS - Z0)/(RS + Z0)",
              GAMMA),
             ("launched = Z0 / (Z0 + RS);  first arrival = launched * (1 + Gamma_L)", DIVIDER),
             ("series termination R = Z0 - RS", JG_TERM)],
    assumptions=["lossless line, resistive driver and load", "step response before any re-reflection"],
    citations=[GAMMA, DIVIDER, JG_TERM, AN905_GAMMA],
    confidence="high",
    tags=["pcb", "termination", "series termination", "source termination", "reflection coefficient", "gamma",
          "ringing", "overshoot", "signal integrity", "matching"],
    golden=[
        Golden({"z0": "50 ohm", "r_source": "50 ohm", "r_load": "75 ohm"}, {"gamma_load": 0.2}, rel_tol=1e-12,
               source="AN-905 (Mears 1996) Side Four example 1: 50 ohm line terminated in 75 ohm -> rho_L = +0.2",
               kind="published"),
        Golden({"z0": "50 ohm", "r_source": "10 ohm"},
               {"gamma_load": 1.0, "gamma_source": -0.66666667, "r_series": 40.0, "launched_fraction": 0.83333333,
                "arrival_fraction": 1.6666667}, rel_tol=1e-7,
               source="hand: open load Gamma_L = 1; Gamma_S = (10-50)/60 = -0.6666667; R = 50 - 10 = 40 ohm; "
                      "launched = 50/60 = 0.8333333; arrival = 0.8333333*2 = 1.6666667 (66.7 % overshoot)",
               kind="hand"),
        Golden({"z0": "50 ohm", "r_source": "20 ohm", "r_load": "75 ohm"},
               {"gamma_source": -0.42857143, "launched_fraction": 0.71428571, "arrival_fraction": 0.85714286},
               rel_tol=1e-7,
               source="hand: Gamma_S = -30/70 = -0.4285714; launched = 50/70 = 0.7142857; arrival = 0.7142857*1.2 "
                      "= 0.8571429", kind="hand"),
    ],
)
def line_termination(z0, r_source, r_load):
    gl = 1.0 if r_load is None else (r_load - z0) / (r_load + z0)
    gs = (r_source - z0) / (r_source + z0)
    launched = z0 / (z0 + r_source)
    warnings = []
    if r_source > z0:
        warnings.append("driver resistance exceeds Z0: no series resistor can match it (r_series = 0)")
    return {"gamma_load": gl, "gamma_source": gs, "r_series": max(0.0, z0 - r_source),
            "launched_fraction": launched, "arrival_fraction": launched * (1.0 + gl), "_warnings": warnings}


# ================================================================================================
THEVENIN = cite(NILSSON11, "Sec. 4.10 (Thevenin equivalent of the R1/R2 divider: R_th = R1 R2/(R1 + R2), "
                           "V_th = V R2/(R1 + R2))")


@calculator(
    id="thevenin_termination",
    title="Thevenin (split) end termination resistors for a line impedance and termination voltage",
    description="Pull-up R1 (to Vcc) and pull-down R2 (to ground) whose Thevenin equivalent equals the line "
                "impedance Z0 at the termination voltage Vtt, plus the standing current and power.",
    inputs=[Input("z0", "ohm", "line impedance to match", gt=1, max=1000),
            Input("vcc", "V", "supply voltage the pull-up connects to", gt=0, max=1000),
            Input("v_term", "V", "desired termination (Thevenin) voltage Vtt, 0 < Vtt < Vcc", gt=0)],
    outputs=[Output("r_pullup", "ohm", "R1 from the line to Vcc: Z0 Vcc / Vtt"),
             Output("r_pulldown", "ohm", "R2 from the line to ground: Z0 Vcc / (Vcc - Vtt)"),
             Output("i_standing", "A", "standing current Vcc/(R1 + R2) with the line idle"),
             Output("p_standing", "W", "standing power Vcc^2/(R1 + R2)")],
    formula=[("R1 R2/(R1 + R2) = Z0 and Vcc R2/(R1 + R2) = Vtt  =>  R1 = Z0 Vcc/Vtt, R2 = Z0 Vcc/(Vcc - Vtt)",
              THEVENIN), ("end termination equal to Z0 removes the load reflection", JG_TERM)],
    assumptions=["ideal resistors and supply", "standing power computed with no signal current"],
    citations=[THEVENIN, JG_TERM],
    confidence="high",
    constraints=[Constraint("v_term < vcc", lambda v: v["v_term"] < v["vcc"],
                            fix="the termination voltage must lie between 0 and Vcc")],
    tags=["pcb", "thevenin termination", "split termination", "parallel termination", "pull up pull down",
          "vtt", "end termination"],
    golden=[
        Golden({"z0": "50 ohm", "vcc": "3.3 V", "v_term": "1.65 V"},
               {"r_pullup": 100.0, "r_pulldown": 100.0, "i_standing": 0.0165, "p_standing": 0.05445},
               rel_tol=1e-9,
               source="hand: R1 = 50*3.3/1.65 = 100 ohm; R2 = 50*3.3/1.65 = 100 ohm; I = 3.3/200 = 16.5 mA; "
                      "P = 3.3^2/200 = 54.45 mW", kind="hand"),
        Golden({"z0": "50 ohm", "vcc": "5 V", "v_term": "3 V"},
               {"r_pullup": 83.333333, "r_pulldown": 125.0, "i_standing": 0.024}, rel_tol=1e-7,
               source="hand: R1 = 50*5/3 = 83.33333 ohm; R2 = 50*5/2 = 125 ohm; I = 5/208.3333 = 24 mA "
                      "(check: 83.333*125/208.333 = 50 ohm)", kind="hand"),
    ],
)
def thevenin_termination(z0, vcc, v_term):
    r1, r2 = z0 * vcc / v_term, z0 * vcc / (vcc - v_term)
    return {"r_pullup": r1, "r_pulldown": r2, "i_standing": vcc / (r1 + r2), "p_standing": vcc * vcc / (r1 + r2)}


