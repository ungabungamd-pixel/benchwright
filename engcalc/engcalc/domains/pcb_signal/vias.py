"""Vias: barrel resistance and thermal resistance, current capacity, parasitic C/L, stub resonance, land size."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite, convert

from ._common import (ALPHA_CU_20C, C0, CITE_CU_K, CITE_FOURIER, CITE_IEC60028, CITE_OHM, IPC2221B, JOHNSON1993,
                      K_CU, NILSSON11, POZAR3, RHO_CU_20C, copper_resistivity)
from .current import IPC2221_CURRENT

BARREL = ("A = pi * t * (d - t)  (plated barrel: annulus between the drilled diameter d and the finished "
          "hole d - 2t)")


def _barrel_area(drill_mm: float, plating_um: float) -> float:
    """Barrel copper cross-section in m^2."""
    d = convert(drill_mm, "mm", "m")
    t = convert(plating_um, "um", "m")
    if 2.0 * t >= d:
        raise RangeError(f"plating {plating_um:g} um closes a {drill_mm:g} mm hole (2*t >= d)",
                         fix="check the drill diameter and the plating thickness units")
    return math.pi * t * (d - t)


_DRILL = Input("drill_diameter", "mm", "drilled hole diameter before plating", gt=0, max="10 mm")
_PLATING = Input("plating_thickness", "um", "copper plating thickness on the hole wall (ask your fab; commonly "
                 "about 20-25 um)", gt=0, max="200 um")


# ================================================================================================
@calculator(
    id="via_resistance_thermal",
    title="Via barrel DC resistance and thermal resistance (single via or via array)",
    description="DC electrical resistance and conduction thermal resistance of plated through-hole vias "
                "(barrel only), for one via or N vias in parallel - e.g. power vias or a thermal-via array "
                "under a hot component.",
    inputs=[
        _DRILL, _PLATING,
        Input("length", "mm", "via length (board thickness for a through via)", gt=0, max="20 mm"),
        Input("count", "1", "number of identical vias in parallel", integer=True, default=1,
              default_note="a single via", min=1, max=100000),
        Input("temperature", "K", "copper temperature (absolute)", default="20 degC",
              default_note="IEC 60028 reference temperature", min="-100 degC", max="250 degC"),
        Input("k_copper", "W/(m*K)", "thermal conductivity of the plated copper", default=K_CU,
              default_note="pure copper at 300 K, Incropera 7e Table A.1; plated copper is often lower",
              gt=50, max=420),
    ],
    outputs=[
        Output("barrel_area", "mm^2", "copper cross-section of one barrel"),
        Output("finished_hole", "mm", "finished hole diameter d - 2t"),
        Output("r_each", "ohm", "DC resistance of one via"),
        Output("r_total", "ohm", "DC resistance of the vias in parallel"),
        Output("r_th_each", "K/W", "conduction thermal resistance of one via barrel"),
        Output("r_th_total", "K/W", "thermal resistance of the vias in parallel"),
    ],
    formula=[BARREL, ("R = rho(T) * L / A", CITE_OHM), ("rho(T) = rho20 * (1 + 0.00393/K * (T - 20 degC))",
                                                          CITE_IEC60028),
             ("R_th = L / (k * A)", CITE_FOURIER), "R_total = R / N;  R_th_total = R_th / N"],
    assumptions=["barrel only: pads, pad-to-plane connections and any via fill are ignored (unfilled, air in "
                 "the hole)", "uniform plating thickness", "steady state, one-dimensional conduction along the "
                 "barrel", "identical vias share current / heat equally"],
    citations=[CITE_OHM, CITE_IEC60028, CITE_FOURIER, CITE_CU_K],
    confidence="high",
    tags=["pcb", "via", "via resistance", "thermal via", "thermal resistance", "via array", "barrel",
          "plated through hole", "pth", "heat sinking"],
    golden=[
        Golden({"drill_diameter": "0.3 mm", "plating_thickness": "25 um", "length": "1.6 mm"},
               {"barrel_area": 0.021598449, "r_each": 1.2772309e-3, "r_th_each": 184.73664,
                "finished_hole": 0.25}, rel_tol=1e-6,
               source="hand: A = pi*0.025*(0.3-0.025) = 0.021598449 mm^2; R = 1.7241379e-8*1.6e-3/2.1598449e-8 "
                      "= 1.2772309e-3 ohm; R_th = 1.6e-3/(401*2.1598449e-8) = 184.73664 K/W", kind="hand"),
        Golden({"drill_diameter": "0.3 mm", "plating_thickness": "25 um", "length": "1.6 mm", "count": 4},
               {"r_total": 3.1930772e-4, "r_th_total": 46.184159}, rel_tol=1e-6,
               source="hand: R/4 = 1.2772309e-3/4 = 3.1930772e-4 ohm; R_th/4 = 184.73664/4 = 46.184159 K/W",
               kind="hand"),
        Golden({"drill_diameter": "0.2 mm", "plating_thickness": "20 um", "length": "0.8 mm",
                "temperature": "85 degC"}, {"r_each": 1.5311193e-3}, rel_tol=1e-6,
               source="hand: A = pi*0.02*0.18 = 0.011309734 mm^2; rho = 1.7241379e-8*(1 + 0.00393*65) = "
                      "2.1645517e-8; R = 2.1645517e-8*0.8e-3/1.1309734e-8 = 1.5311193e-3 ohm", kind="hand"),
        Golden({"drill_diameter": "0.04 mm", "plating_thickness": "25 um", "length": "1.6 mm"},
               raises="RangeError", source="25 um plating on a 40 um hole closes it (2t >= d)", kind="hand"),
    ],
)
def via_resistance_thermal(drill_diameter, plating_thickness, length, count, temperature, k_copper):
    a = _barrel_area(drill_diameter, plating_thickness)
    l_m = convert(length, "mm", "m")
    r = copper_resistivity(temperature, RHO_CU_20C, ALPHA_CU_20C) * l_m / a
    rth = l_m / (k_copper * a)
    return {"barrel_area": convert(a, "m^2", "mm^2"),
            "finished_hole": drill_diameter - 2.0 * convert(plating_thickness, "um", "mm"),
            "r_each": r, "r_total": r / count, "r_th_each": rth, "r_th_total": rth / count}


# ================================================================================================
@calculator(
    id="via_current_capacity",
    title="Via current capacity estimate (IPC-2221 external formula on the barrel area)",
    description="Rule-of-thumb current a plated via can carry for a given temperature rise, applying the "
                "IPC-2221 external-conductor formula to the via barrel cross-section; for N vias in parallel "
                "the currents add.",
    inputs=[
        _DRILL, _PLATING,
        Input("temp_rise", "delta_K", "allowed temperature rise (a DIFFERENCE, e.g. '10 K')", gt=0, max=100,
              soft_min=10, soft_note="lowest IPC-2221 chart curve is a 10 degC rise",
              range_note="IPC-2221 charts cover rises up to 100 degC"),
        Input("count", "1", "number of identical vias in parallel", integer=True, default=1,
              default_note="a single via", min=1, max=100000),
    ],
    outputs=[Output("current_each", "A", "estimated current per via"),
             Output("current_total", "A", "estimated current for all vias"),
             Output("barrel_area", "mil^2", "barrel cross-section A = pi t (d - t)")],
    formula=[BARREL, ("I = 0.048 * dT^0.44 * A^0.725  (A in mil^2, the IPC-2221 external-conductor fit)",
                      IPC2221_CURRENT), "I_total = N * I"],
    assumptions=["a via barrel behaves no worse than an external trace of the same copper cross-section "
                 "(common design practice, not a statement of IPC-2221)", "short via, steady DC current",
                 "pads and plane connections are not the bottleneck"],
    citations=[IPC2221_CURRENT],
    confidence="low",
    accuracy="rule of thumb; vias are usually cooler than this predicts because the planes and pads sink heat",
    tags=["pcb", "via current", "via ampacity", "power via", "how many vias", "via array", "current capacity"],
    golden=[
        Golden({"drill_diameter": "0.3 mm", "plating_thickness": "25 um", "temp_rise": "10 K"},
               {"current_each": 1.6853446, "barrel_area": 33.477664}, rel_tol=1e-6,
               source="hand: A = 2.1598449e-8 m^2 / 6.4516e-10 = 33.477664 mil^2; 33.477664^0.725 = 12.748159; "
                      "I = 0.048*2.7542287*12.748159 = 1.6853446 A", kind="hand"),
        Golden({"drill_diameter": "0.2 mm", "plating_thickness": "20 um", "temp_rise": "20 K", "count": 6},
               {"current_total": 8.5820248}, rel_tol=1e-6,
               source="hand: A = 1.1309734e-8/6.4516e-10 = 17.530122 mil^2; I = 0.048*3.7363986*17.530122^0.725 "
                      "= 1.4303375 A; 6 vias = 8.5820248 A", kind="hand"),
    ],
)
def via_current_capacity(drill_diameter, plating_thickness, temp_rise, count):
    a_mil2 = convert(_barrel_area(drill_diameter, plating_thickness), "m^2", "mil^2")
    i = 0.048 * temp_rise ** 0.44 * a_mil2 ** 0.725
    return {"current_each": i, "current_total": i * count, "barrel_area": a_mil2}


# ================================================================================================
JG_VIA_C = cite(JOHNSON1993, "Ch. 7 (Vias), Sec. 7.2: via pad capacitance C = 1.41 er T D1 / (D2 - D1) pF "
                             "(T, D1, D2 in inches); rise-time degradation T10-90 = 2.2 C (Z0/2)")
JG_VIA_L = cite(JOHNSON1993, "Ch. 7 (Vias), Sec. 7.3: via inductance L = 5.08 h [ln(4h/d) + 1] nH "
                             "(h, d in inches)")
RL_TAU = cite(NILSSON11, "Sec. 7.1-7.4 (first-order RL/RC step response; 10-90 % rise time = tau ln 9 = 2.2 tau)")


@calculator(
    id="via_parasitics",
    title="Via parasitic capacitance and inductance, and the edge-rate degradation they cause",
    description="Approximate capacitance of a via pad to the surrounding plane clearance (antipad) and the "
                "inductance of the via barrel (Johnson & Graham), and the 10-90 % rise-time degradation each "
                "causes on a line of impedance Z0.",
    inputs=[
        Input("length", "in", "via length / board thickness (h, also T in the capacitance formula)", gt=0,
              max="20 mm"),
        Input("pad_diameter", "in", "via pad diameter D1", gt=0),
        Input("antipad_diameter", "in", "diameter of the clearance hole in the plane, D2 (> D1)", gt=0),
        Input("hole_diameter", "in", "via hole (barrel) diameter d", gt=0),
        Input("er", "1", "relative permittivity of the board dielectric", min=1, max=20),
        Input("z0", "ohm", "characteristic impedance of the line the via sits in", default="50 ohm",
              default_note="the common 50 ohm single-ended target; give your line's Z0", gt=1, max=500),
    ],
    outputs=[Output("capacitance", "pF", "via pad capacitance"),
             Output("inductance", "nH", "via barrel inductance"),
             Output("rise_time_from_c", "ps", "10-90 % rise time added by the capacitance: 2.2 C Z0/2"),
             Output("rise_time_from_l", "ps", "10-90 % rise time added by the inductance: 2.2 L/(2 Z0)")],
    formula=[("C = 1.41 * er * T * D1 / (D2 - D1)  [pF, inches]", JG_VIA_C),
             ("L = 5.08 * h * (ln(4 h / d) + 1)  [nH, inches]", JG_VIA_L),
             ("T10-90(C) = 2.2 * C * Z0 / 2;  T10-90(L) = 2.2 * L / (2 * Z0)", RL_TAU)],
    assumptions=["rough closed-form approximations (pad-to-antipad coaxial capacitance; isolated barrel "
                 "inductance without return-via detail)", "via electrically short compared with the edge",
                 "line matched on both sides (the via sees Z0/2 for C and 2 Z0 for L)"],
    citations=[JG_VIA_C, JG_VIA_L, RL_TAU],
    confidence="low",
    accuracy="approximate (Johnson & Graham present these as rough estimates); use a field solver for >5 GHz",
    constraints=[Constraint("antipad_diameter > pad_diameter", lambda v: v["antipad_diameter"] > v["pad_diameter"],
                            fix="the plane clearance (antipad) must be larger than the pad"),
                 Constraint("length > hole_diameter / 4", lambda v: 4 * v["length"] > v["hole_diameter"],
                            fix="ln(4h/d) must be positive: the via must be longer than d/4")],
    tags=["pcb", "via", "via capacitance", "via inductance", "parasitics", "signal integrity", "high speed",
          "antipad", "rise time"],
    golden=[
        Golden({"length": "0.063 in", "pad_diameter": "0.028 in", "antipad_diameter": "0.050 in",
                "hole_diameter": "0.016 in", "er": 4.4},
               {"capacitance": 0.497448, "inductance": 1.2023392, "rise_time_from_c": 27.35964}, rel_tol=1e-6,
               source="hand: C = 1.41*4.4*0.063*0.028/0.022 = 0.497448 pF; ln(4*0.063/0.016) = 2.7568404; "
                      "L = 5.08*0.063*3.7568404 = 1.2023392 nH; T = 2.2*0.497448 pF*25 ohm = 27.35964 ps",
               kind="hand"),
        Golden({"length": "1.6 mm", "pad_diameter": "0.6 mm", "antipad_diameter": "1.0 mm",
                "hole_diameter": "0.3 mm", "er": 3.8},
               {"capacitance": 0.50626772, "inductance": 1.2992867}, rel_tol=1e-6,
               source="hand: T = 1.6/25.4 = 0.062992126 in; C = 1.41*3.8*0.062992126*(0.6/25.4)/(0.4/25.4) = "
                      "0.50626772 pF; ln(4*1.6/0.3) = 3.0602708; L = 5.08*0.062992126*4.0602708 = 1.2992867 nH",
               kind="hand"),
    ],
)
def via_parasitics(length, pad_diameter, antipad_diameter, hole_diameter, er, z0):
    c_pf = 1.41 * er * length * pad_diameter / (antipad_diameter - pad_diameter)
    l_nh = 5.08 * length * (math.log(4.0 * length / hole_diameter) + 1.0)
    c_f, l_h = convert(c_pf, "pF", "F"), convert(l_nh, "nH", "H")
    return {"capacitance": c_pf, "inductance": l_nh,
            "rise_time_from_c": convert(2.2 * c_f * z0 / 2.0, "s", "ps"),
            "rise_time_from_l": convert(2.2 * l_h / (2.0 * z0), "s", "ps")}


# ================================================================================================
STUB = cite(POZAR3, "Sec. 2.3 (open-circuited line: Z_in = -j Z0 cot(beta l); Z_in = 0 at beta l = pi/2, "
                    "the quarter-wave resonance)")


@calculator(
    id="via_stub_resonance",
    title="Via stub (or open stub) quarter-wave resonance frequency",
    description="First resonance of an unused via stub (the part of a through via below the layer the signal "
                "leaves on) treated as an open-circuited transmission line: f = c / (4 L sqrt(er_eff)). Signals "
                "near this frequency are notched; back-drill or use blind vias.",
    inputs=[
        Input("stub_length", "mm", "length of the unused via stub (or open stub)", gt=0, max="50 mm"),
        Input("er_eff", "1", "effective relative permittivity around the stub (about the board er for a via)",
              min=1, max=20),
    ],
    outputs=[Output("f_resonance", "GHz", "quarter-wave (first) resonance frequency"),
             Output("stub_delay", "ps", "one-way delay along the stub")],
    formula=[("f = c / (4 * L * sqrt(er_eff))", STUB), "t_stub = L * sqrt(er_eff) / c"],
    assumptions=["the stub is a uniform lossless open-circuited line", "er_eff of the via environment is "
                 "about the laminate er (vias are not a clean TEM line; expect +/-20 %)"],
    citations=[STUB],
    confidence="medium",
    accuracy="+/-20 % for real vias (pad and antipad capacitance lowers the resonance)",
    tags=["pcb", "via stub", "stub resonance", "back drill", "backdrill", "quarter wave", "high speed",
          "serdes", "notch"],
    golden=[
        Golden({"stub_length": "1.5 mm", "er_eff": 3.8}, {"f_resonance": 25.631714, "stub_delay": 9.7535419},
               rel_tol=1e-6,
               source="hand: f = 299792458/(4*1.5e-3*sqrt(3.8)) = 299792458/0.011696153 = 25.631714 GHz; "
                      "t = 1.5e-3*1.9493589/299792458 = 9.7535419 ps", kind="hand"),
        Golden({"stub_length": "0.5 mm", "er_eff": 4.2}, {"f_resonance": 73.14187}, rel_tol=1e-6,
               source="hand: f = 299792458/(4*0.5e-3*sqrt(4.2)) = 299792458/0.0040987803 = 73.14187 GHz",
               kind="hand"),
    ],
)
def via_stub_resonance(stub_length, er_eff):
    l_m = convert(stub_length, "mm", "m")
    f = C0 / (4.0 * l_m * math.sqrt(er_eff))
    return {"f_resonance": convert(f, "Hz", "GHz"), "stub_delay": convert(l_m * math.sqrt(er_eff) / C0, "s", "ps")}


# ================================================================================================
IPC_LAND = cite(IPC2221B, "Sec. 9.1.1 (minimum land size = a + 2b + c: a = maximum finished hole diameter, "
                          "b = minimum annular ring, c = standard fabrication allowance of Table 9-1)")


@calculator(
    id="via_land_annular_ring",
    title="Via/pad annular ring, minimum land diameter (IPC-2221) and drill aspect ratio",
    description="Annular ring of a given pad and hole, the IPC-2221 minimum land (pad) diameter for a hole, "
                "required ring and fabrication allowance, and the board-thickness-to-drill aspect ratio.",
    inputs=[
        Input("hole_diameter", "mm", "maximum finished hole (or drill) diameter", gt=0, max="10 mm"),
        Input("pad_diameter", "mm", "actual pad (land) diameter", gt=0, max="20 mm"),
        Input("min_annular_ring", "mm", "minimum annular ring required (from your fab / IPC-6012 class)",
              min=0, max="5 mm"),
        Input("fabrication_allowance", "mm", "standard fabrication allowance for your producibility level "
              "(IPC-2221 Table 9-1, or your fab's value)", min=0, max="2 mm"),
        Input("board_thickness", "mm", "board thickness (for the aspect ratio)", gt=0, max="20 mm"),
    ],
    outputs=[Output("annular_ring", "mm", "annular ring (pad - hole)/2"),
             Output("min_land_diameter", "mm", "minimum land diameter a + 2b + c"),
             Output("land_margin", "mm", "pad diameter minus minimum land diameter (negative = too small)"),
             Output("pad_ok", "bool", "true if the pad meets the minimum land diameter"),
             Output("aspect_ratio", "1", "board thickness / hole diameter")],
    formula=["annular ring = (pad - hole) / 2", ("land_min = a + 2 b + c", IPC_LAND), "aspect = T / d"],
    assumptions=["concentric hole and pad (registration error is what the fabrication allowance covers)"],
    citations=[IPC_LAND],
    confidence="high",
    constraints=[Constraint("pad_diameter > hole_diameter", lambda v: v["pad_diameter"] > v["hole_diameter"],
                            fix="the pad must be larger than the hole")],
    tags=["pcb", "annular ring", "pad size", "land size", "drill", "aspect ratio", "via pad", "dfm", "ipc-2221"],
    golden=[
        Golden({"hole_diameter": "0.3 mm", "pad_diameter": "0.6 mm", "min_annular_ring": "0.05 mm",
                "fabrication_allowance": "0.25 mm", "board_thickness": "1.6 mm"},
               {"annular_ring": 0.15, "min_land_diameter": 0.65, "land_margin": -0.05, "pad_ok": False,
                "aspect_ratio": 5.33333333333}, rel_tol=1e-9, abs_tol=1e-12,
               source="hand: ring = (0.6-0.3)/2 = 0.15 mm; land = 0.3 + 2*0.05 + 0.25 = 0.65 mm; margin = 0.6 - "
                      "0.65 = -0.05 mm (too small); aspect = 1.6/0.3 = 5.3333", kind="hand"),
        Golden({"hole_diameter": "0.2 mm", "pad_diameter": "0.45 mm", "min_annular_ring": "0.025 mm",
                "fabrication_allowance": "0.2 mm", "board_thickness": "1.0 mm"},
               {"annular_ring": 0.125, "min_land_diameter": 0.45, "pad_ok": True, "aspect_ratio": 5.0},
               rel_tol=1e-9,
               source="hand: ring = (0.45-0.2)/2 = 0.125 mm; land = 0.2 + 0.05 + 0.2 = 0.45 mm (meets it); "
                      "aspect = 1.0/0.2 = 5", kind="hand"),
    ],
)
def via_land_annular_ring(hole_diameter, pad_diameter, min_annular_ring, fabrication_allowance, board_thickness):
    land = hole_diameter + 2.0 * min_annular_ring + fabrication_allowance
    margin = pad_diameter - land
    return {"annular_ring": (pad_diameter - hole_diameter) / 2.0, "min_land_diameter": land,
            "land_margin": margin, "pad_ok": margin >= -1e-12, "aspect_ratio": board_thickness / hole_diameter}
