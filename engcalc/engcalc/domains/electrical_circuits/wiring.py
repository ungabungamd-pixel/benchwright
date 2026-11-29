"""Wires and cables: AWG geometry, conductor resistance at temperature, voltage drop (DC, single-phase,
three-phase), wire size for an allowed drop (AWG and IEC 60228 metric), NEC ampacity with ambient and
bundling corrections."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, get_table

from . import _refs as R
from ._helpers import (AWG_CHOICES, AWG_ORDER, CMIL_M2, INCH, awg_area_m2, awg_diameter_m, awg_label, awg_number,
                       material_props, resistivity_at)

_MAT_TABLE = "electrical_circuits.conductor_materials"
_SYSTEMS = {"dc": "DC two-wire run (out and back)", "single_phase": "single-phase AC two-wire run",
            "three_phase": "balanced three-phase run (line-to-line drop)"}
_T_NOTE = ("IEC 60028 reference temperature 20 degC; use the conductor operating temperature (e.g. 75 degC for "
           "loaded building wire) for a realistic drop")


def _size_area(awg, area, diameter) -> tuple[float, str]:
    """Conductor area (m^2) and a label from exactly one of awg / area (mm^2) / diameter (mm)."""
    if awg is not None:
        n = awg_number(awg)
        return awg_area_m2(n), f"AWG {awg_label(n)} (solid, ASTM B258)"
    if area is not None:
        return area * 1e-6, f"{area:g} mm^2"
    return math.pi * (diameter * 1e-3) ** 2 / 4.0, f"diameter {diameter:g} mm"


_SIZE_INPUTS = [
    Input("awg", description="conductor size in AWG (give awg OR area OR diameter)", choices=AWG_CHOICES,
          optional=True),
    Input("area", "mm^2", "conductor cross-sectional area (give awg OR area OR diameter)", optional=True, gt=0,
          max=2000),
    Input("diameter", "mm", "round solid conductor diameter (give awg OR area OR diameter)", optional=True, gt=0,
          max=60),
]
_SIZE_RULE = Constraint.exactly(1, ["awg", "area", "diameter"])
_TEMP_INPUT = Input("temperature", "degC", "conductor temperature", default="20 degC", min=-100, max=250,
                    soft_min=-40, soft_max=200, soft_note="linear resistivity model; check outside -40..200 degC",
                    default_note=_T_NOTE)


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="awg_wire_size",
    title="AWG wire gauge: diameter, cross-section (mm^2, circular mils), copper resistance",
    description="American Wire Gauge geometry from ASTM B258 (diameter, area in mm^2 and circular mils) and the "
                "DC resistance of a solid annealed-copper conductor of that gauge at 20 degC. Gauges 4/0 (0000) "
                "to 40.",
    inputs=[Input("awg", description="AWG size: 4/0, 3/0, 2/0, 1/0 (or 0000 ... 0) or 1 ... 40",
                  choices=AWG_CHOICES)],
    outputs=[Output("diameter", "mm", "nominal conductor diameter"),
             Output("diameter_in", "in", "nominal conductor diameter in inches"),
             Output("area", "mm^2", "cross-sectional area"),
             Output("area_cmil", "1", "area in circular mils (cmil; 1 cmil = pi/4 mil^2 = 5.067e-4 mm^2)"),
             Output("r_per_km", "ohm/km", "DC resistance of solid annealed copper at 20 degC"),
             Output("r_per_1000ft", "ohm/1000ft", "DC resistance per 1000 ft, solid copper at 20 degC")],
    formula=["d_n = 0.005 in * 92^((36 - n)/39)  (n = 0, -1, -2, -3 for 1/0 ... 4/0)", "A = pi d^2 / 4",
             "A_cmil = (d / 1 mil)^2", "R' = rho_20 / A, rho_20 = 1.7241e-8 ohm*m (annealed copper)"],
    assumptions=["solid round conductor (stranded conductors of the same gauge have slightly more area and "
                 "about 2 % higher resistance)", "100 % IACS annealed copper"],
    citations=[R.AWG, R.COPPER_STD],
    confidence="high",
    tags=["awg", "wire gauge", "wire size", "wire diameter", "circular mils", "mm2", "gauge to mm", "cross section",
          "ohms per foot"],
    golden=[
        Golden({"awg": "10"}, {"diameter_in": 0.1019, "area_cmil": 10380.0, "area": 5.261}, rel_tol=5e-4,
               source="ASTM B258 Table 1: AWG 10 = 0.1019 in; NEC 2023 Chapter 9 Table 8: 10 AWG = 10380 cmil, "
                      "5.261 mm^2", kind="standard"),
        Golden({"awg": "4/0"}, {"diameter_in": 0.46, "area_cmil": 211600.0, "diameter": 11.684}, rel_tol=1e-9,
               source="ASTM B258 definition: AWG 0000 = 0.4600 in exactly = 11.684 mm; (460 mil)^2 = 211600 cmil",
               kind="standard"),
        Golden({"awg": "24"}, {"diameter_in": 0.0201, "r_per_1000ft": 25.668191717972903}, tol={"diameter_in": 5e-4},
               source="ASTM B258 Table 1: AWG 24 = 0.0201 in; hand: A = pi/4*(0.0201008*0.0254)^2 = 2.0473e-7 m^2, "
                      "R = 1.7241e-8/2.0473e-7*304.8 = 25.668 ohm/1000ft", kind="standard"),
        Golden({"awg": "14"}, {"area_cmil": 4110.0, "area": 2.08, "r_per_km": 8.28532657086826},
               tol={"area_cmil": 1e-3, "area": 1e-3},
               source="NEC 2023 Chapter 9 Table 8: 14 AWG = 4110 cmil, 2.08 mm^2; hand: R = 1.7241e-8/2.0809e-6 = "
                      "8.2853e-3 ohm/m", kind="standard"),
        Golden({"awg": "50"}, raises="InputError", source="AWG 50 is outside the supported 4/0 ... 40", kind="hand"),
    ],
)
def awg_wire_size(awg):
    n = awg_number(awg)
    d = awg_diameter_m(n)
    a = awg_area_m2(n)
    rho20, _ = material_props("copper")          # IEC 60028 row (its citation is attached to the result)
    rpm = rho20 / a
    return {"diameter": d * 1e3, "diameter_in": d / INCH, "area": a * 1e6, "area_cmil": a / CMIL_M2,
            "r_per_km": rpm * 1e3, "r_per_1000ft": rpm * 304.8}


@calculator(
    id="conductor_resistance",
    title="Wire / conductor DC resistance at temperature (copper or aluminium, AWG or mm^2)",
    description="DC resistance of a copper or aluminium conductor of given length and size (AWG, area in mm^2 or "
                "round diameter in mm) at a conductor temperature, from the standard resistivity at 20 degC and "
                "its temperature coefficient. Also busbars and flat conductors via their area.",
    inputs=[Input("material", description="conductor material (row of electrical_circuits.conductor_materials)",
                  table=_MAT_TABLE),
            Input("length", "m", "conductor length (one conductor, not the round trip)", gt=0)] + _SIZE_INPUTS
           + [_TEMP_INPUT],
    outputs=[Output("r", "ohm", "resistance of the conductor"),
             Output("r_per_m", "ohm/m", "resistance per metre at the temperature"),
             Output("r_per_1000ft", "ohm/1000ft", "resistance per 1000 ft at the temperature"),
             Output("resistivity", "ohm*m", "resistivity at the temperature"),
             Output("area_used", "mm^2", "conductor area used")],
    formula=["rho(T) = rho_20 (1 + alpha_20 (T - 20 degC))", "R = rho(T) L / A"],
    assumptions=["DC (no skin effect; at high frequency the AC resistance is higher)", "AWG sizes are solid "
                 "conductors; stranded ones are about 2 % more resistive", "uniform temperature"],
    citations=[R.COPPER_STD, R.AWG, R.OHM],
    confidence="high",
    tags=["wire resistance", "cable resistance", "copper resistance", "ohms per meter", "aluminium", "aluminum",
          "busbar", "temperature coefficient", "resistance at temperature"],
    constraints=[_SIZE_RULE],
    golden=[
        Golden({"material": "copper", "length": "1000 ft", "awg": "12", "temperature": "75 degC"}, {"r": 1.93},
               rel_tol=5e-3,
               source="NEC 2023 Chapter 9 Table 8: 12 AWG solid uncoated copper at 75 degC = 1.93 ohm/kft",
               kind="standard"),
        Golden({"material": "copper", "length": "1000 ft", "awg": "14", "temperature": "75 degC"}, {"r": 3.07},
               rel_tol=5e-3, source="NEC 2023 Chapter 9 Table 8: 14 AWG solid uncoated copper at 75 degC = "
                                    "3.07 ohm/kft", kind="standard"),
        Golden({"material": "copper", "length": "1000 ft", "awg": "10", "temperature": "75 degC"}, {"r": 1.21},
               rel_tol=5e-3, source="NEC 2023 Chapter 9 Table 8: 10 AWG solid uncoated copper at 75 degC = "
                                    "1.21 ohm/kft", kind="standard"),
        Golden({"material": "copper", "length": "10 m", "area": "2.5 mm^2"},
               {"r": 0.068964, "resistivity": 1.7241e-8},
               source="hand: R = 1.7241e-8*10/2.5e-6 = 0.068964 ohm at 20 degC", kind="hand"),
        Golden({"material": "copper", "length": "10 m", "area": "2.5 mm^2", "awg": "12"}, raises="InputError",
               source="two sizes given -> refused", kind="hand"),
    ],
)
def conductor_resistance(material, length, awg, area, diameter, temperature):
    a, _ = _size_area(awg, area, diameter)
    rho20, alpha = material_props(material)
    rho = resistivity_at(rho20, alpha, temperature)
    return {"r": rho * length / a, "r_per_m": rho / a, "r_per_1000ft": rho / a * 304.8, "resistivity": rho,
            "area_used": a * 1e6}


@calculator(
    id="wire_voltage_drop",
    title="Cable voltage drop and power loss (DC, single-phase, three-phase)",
    description="Voltage drop, percent drop, load voltage and power loss of a cable run of given one-way length, "
                "conductor size and material: DC or single-phase two-wire (drop in both conductors) or balanced "
                "three-phase (line-to-line drop).",
    inputs=[Input("system", description="circuit type", choices=_SYSTEMS),
            Input("v_source", "V", "source voltage (three-phase: line-to-line)", gt=0),
            Input("current", "A", "load current (three-phase: line current)", min=0),
            Input("length", "m", "ONE-WAY cable length (source to load)", gt=0),
            Input("material", description="conductor material", table=_MAT_TABLE)] + _SIZE_INPUTS + [_TEMP_INPUT],
    outputs=[Output("v_drop", "V", "voltage drop"), Output("drop_percent", "%", "v_drop / v_source"),
             Output("v_load", "V", "voltage at the load"), Output("p_loss", "W", "power lost in the cable"),
             Output("r_conductor", "ohm", "resistance of ONE conductor of the run")],
    formula=["R_1 = rho(T) L / A (one conductor)", "DC / single-phase: V_d = 2 I R_1, P = 2 I^2 R_1",
             "three-phase: V_d = sqrt(3) I R_1, P = 3 I^2 R_1"],
    assumptions=["resistive drop only (cable reactance and power factor neglected: accurate for DC and for "
                 "small conductors at unity power factor)", "uniform conductor temperature"],
    citations=[R.OHM, R.COPPER_STD, R.THREE_PHASE, R.NEC_VDROP],
    notes=["NEC 210.19 informational note recommends at most 3 % drop on a branch circuit and 5 % total."],
    confidence="high",
    tags=["voltage drop", "cable", "wire run", "power loss", "long wire", "battery cable", "dc cable", "12v",
          "three phase cable"],
    constraints=[_SIZE_RULE],
    golden=[
        Golden({"system": "single_phase", "v_source": "120 V", "current": "16 A", "length": "100 ft",
                "material": "copper", "awg": "12", "temperature": "75 degC"},
               {"v_drop": 6.176, "drop_percent": 5.1467}, rel_tol=5e-3,
               source="standard: NEC 2023 Ch. 9 Table 8 12 AWG solid copper 1.93 ohm/kft at 75 degC: V_d = 2*16*0.1 "
                      "kft*1.93 = 6.176 V = 5.15 % of 120 V", kind="standard"),
        Golden({"system": "dc", "v_source": "12 V", "current": "10 A", "length": "5 m", "material": "copper",
                "awg": "10"},
               {"v_drop": 0.32770371047937563, "drop_percent": 2.730864253994797, "p_loss": 3.2770371047937563,
                "v_load": 11.672296289520624},
               source="hand: R = 1.7241e-8/5.26115e-6 = 3.27704e-3 ohm/m; R_loop = 10 m*3.27704e-3 = 0.032770 ohm; "
                      "V_d = 0.3277 V (2.731 %); P = 100*0.03277 = 3.277 W", kind="hand"),
        Golden({"system": "three_phase", "v_source": "400 V", "current": "32 A", "length": "50 m",
                "material": "copper", "area": "6 mm^2", "temperature": "70 degC"},
               {"v_drop": 9.528060682679326, "drop_percent": 2.3820151706698316, "p_loss": 528.0987263999999},
               source="hand: rho = 1.7241e-8*(1 + 0.00393*50) = 2.06289e-8; R_1 = 2.06289e-8*50/6e-6 = 0.171907 ohm; "
                      "V_d = sqrt(3)*32*0.171907 = 9.528 V (2.382 %); P = 3*32^2*0.171907 = 528.1 W", kind="hand"),
    ],
)
def wire_voltage_drop(system, v_source, current, length, material, awg, area, diameter, temperature):
    a, _ = _size_area(awg, area, diameter)
    rho20, alpha = material_props(material)
    r1 = resistivity_at(rho20, alpha, temperature) * length / a
    k, m = (math.sqrt(3.0), 3.0) if system == "three_phase" else (2.0, 2.0)
    vd = k * current * r1
    if vd >= v_source:
        raise RangeError(f"the cable drop {vd:.4g} V reaches the source voltage: the load cannot get this current",
                         fix="use a larger conductor, a shorter run, a lower current or a higher voltage")
    warn = []
    if 100 * vd / v_source > 5:
        warn.append(f"drop {100 * vd / v_source:.1f} % exceeds the 5 % total recommended by the NEC informational "
                    "note")
    return {"v_drop": vd, "drop_percent": 100 * vd / v_source, "v_load": v_source - vd, "p_loss": m * current ** 2 * r1,
            "r_conductor": r1, "_warnings": warn}


@calculator(
    id="wire_size_for_voltage_drop",
    title="Minimum copper wire size / gauge for a current, run length and allowed voltage drop",
    description="Smallest copper conductor that keeps the voltage drop of a run within a limit: required area, "
                "the smallest AWG (even gauges or all) and the smallest IEC 60228 metric size (class 2 stranded or "
                "class 5 flexible, using its maximum resistance), with the resulting drops. Check ampacity "
                "separately (wire_ampacity_nec).",
    inputs=[Input("system", description="circuit type", choices=_SYSTEMS),
            Input("v_source", "V", "source voltage (three-phase: line-to-line)", gt=0),
            Input("current", "A", "load current", gt=0),
            Input("length", "m", "ONE-WAY cable length", gt=0),
            Input("max_drop", "%", "allowed voltage drop in percent of v_source", gt=0, max=50, default="3 %",
                  default_note="NEC 210.19 informational note: 3 % for a branch circuit"),
            Input("metric_class", description="IEC 60228 conductor class for the metric size",
                  choices={"class_2": "stranded (fixed installation)", "class_5": "flexible (cords, flex cable)"}),
            Input("awg_set", description="AWG sizes to consider",
                  choices={"even": "even gauges and 1/0 ... 4/0 (common stock)", "all": "every gauge"},
                  default="even", default_note="building and hook-up wire is normally stocked in even AWG sizes"),
            _TEMP_INPUT],
    outputs=[Output("area_required", "mm^2", "minimum copper cross-section for the drop"),
             Output("awg", "text", "smallest AWG meeting the limit"),
             Output("awg_drop_percent", "%", "drop with that AWG"),
             Output("metric_size", "mm^2", "smallest IEC 60228 nominal size meeting the limit"),
             Output("metric_drop_percent", "%", "drop with that metric size (maximum resistance of the class)")],
    formula=["k = 2 (DC / single-phase) or sqrt(3) (three-phase)", "A_min = k I L rho(T) / V_d,max",
             "metric: R_max,20(class) (1 + 0.00393 (T - 20)) * k I L <= V_d,max"],
    assumptions=["copper conductors (IEC 60028 resistivity for AWG; IEC 60228 maximum resistance for metric)",
                 "resistive drop only", "ampacity is NOT checked here"],
    citations=[R.COPPER_STD, R.AWG, R.IEC60228_CIT, R.NEC_VDROP],
    confidence="medium",
    accuracy="AWG result exact for solid conductors; metric result uses the IEC 60228 table (transcribed, "
             "confidence medium)",
    tags=["wire size", "cable size", "voltage drop", "what gauge", "wire gauge for current", "cable sizing",
          "mm2", "awg", "gauge", "length", "minimum wire size", "battery cable size", "run"],
    golden=[
        Golden({"system": "dc", "v_source": "12 V", "current": "10 A", "length": "3 m", "max_drop": "3 %",
                "metric_class": "class_5"},
               {"area_required": 2.8735, "awg": "12", "awg_drop_percent": 2.6053465507523597, "metric_size": 4.0,
                "metric_drop_percent": 2.475}, rel_tol=1e-9,
               source="hand: A = 2*10*3*1.7241e-8/0.36 = 2.8735 mm^2; AWG 14 = 2.081 < 2.8735 <= AWG 12 = 3.309 mm^2 "
                      "-> drop 2*10*3*1.7241e-8/3.3088e-6 = 0.3126 V = 2.605 %; class 5 needs R <= 0.36/(10*0.006 km) "
                      "= 6.0 ohm/km: 2.5 mm^2 (7.98) fails, 4 mm^2 (4.95) -> 0.297 V = 2.475 %", kind="hand"),
        Golden({"system": "single_phase", "v_source": "120 V", "current": "20 A", "length": "50 ft",
                "max_drop": "3 %", "metric_class": "class_2", "temperature": "75 degC"},
               {"area_required": 3.5505207374000003, "awg": "10", "awg_drop_percent": 2.024567286897423},
               rel_tol=1e-9,
               source="hand: rho75 = 2.09677e-8; A = 2*20*15.24*2.09677e-8/3.6 = 3.5505 mm^2 > AWG 12 (3.309) -> "
                      "AWG 10 (5.2612 mm^2): drop = 2.4295 V = 2.025 %", kind="hand"),
    ],
)
def wire_size_for_voltage_drop(system, v_source, current, length, max_drop, metric_class, awg_set, temperature):
    k = math.sqrt(3.0) if system == "three_phase" else 2.0
    vmax = v_source * max_drop / 100.0
    rho20, alpha = material_props("copper")
    rho = resistivity_at(rho20, alpha, temperature)
    a_req = k * current * length * rho / vmax
    gauges = [n for n in AWG_ORDER if awg_set == "all" or n <= 0 or n % 2 == 0]
    pick = next((n for n in gauges if awg_area_m2(n) >= a_req * (1 - 1e-12)), None)
    if pick is None:
        raise RangeError(f"even AWG 4/0 ({awg_area_m2(-3) * 1e6:.1f} mm^2) is too small: {a_req * 1e6:.1f} mm^2 "
                         "needed", fix="use parallel conductors, a shorter run, a higher voltage or a lower current")
    awg_drop = 100.0 * k * current * length * rho / awg_area_m2(pick) / v_source
    tbl = get_table("electrical_circuits.iec60228_conductors")
    rows = sorted((r for r in tbl.rows if r["conductor_class"] == metric_class), key=lambda r: r["area"])
    corr = 1.0 + alpha * (temperature - 20.0)
    msize = None
    for r in rows:
        vd = k * current * (length / 1000.0) * r["r_max_20"] * corr
        if vd <= vmax * (1 + 1e-12):
            msize = r
            break
    if msize is None:
        raise RangeError("even the largest tabulated metric size (300 mm^2) is too small", fix="use parallel "
                         "conductors, a shorter run or a higher voltage")
    tbl.lookup({"conductor_class": metric_class}, msize["area"], ["r_max_20"])
    mdrop = 100.0 * k * current * (length / 1000.0) * msize["r_max_20"] * corr / v_source
    return {"area_required": a_req * 1e6, "awg": awg_label(pick), "awg_drop_percent": awg_drop,
            "metric_size": float(msize["area"]), "metric_drop_percent": mdrop}


@calculator(
    id="wire_ampacity_nec",
    title="Copper conductor ampacity (NEC Table 310.16) with ambient and bundling correction",
    description="Allowable current of an insulated copper building-wire conductor from NEC Table 310.16 for its "
                "insulation temperature rating, corrected for ambient temperature (Equation 310.15(B)) and for "
                "more than three current-carrying conductors (Table 310.15(C)(1)); also the Sec. 240.4(D) "
                "small-conductor protection limit.",
    inputs=[Input("size", description="conductor size (AWG number, 1/0 ... 4/0, or 'NNN kcmil')",
                  table="electrical_circuits.nec_ampacity_copper"),
            Input("insulation", description="insulation temperature rating", choices={
                "60C": "60 degC (TW, UF)", "75C": "75 degC (THW, THWN, XHHW, RHW)",
                "90C": "90 degC (THHN, THWN-2, XHHW-2)"}),
            Input("ambient", "degC", "ambient temperature around the conductor", default="30 degC", min=-40,
                  max=85, default_note="Table 310.16 is based on a 30 degC ambient"),
            Input("conductors", "1", "number of current-carrying conductors in the raceway or cable", integer=True,
                  min=1, max=200, default=3, default_note="Table 310.16 applies as-is up to three current-carrying "
                                                          "conductors")],
    outputs=[Output("base_ampacity", "A", "Table 310.16 value (30 degC, <= 3 conductors)"),
             Output("ambient_factor", "1", "ambient correction sqrt((Tc - Ta)/(Tc - 30))"),
             Output("bundling_factor", "1", "adjustment for more than three current-carrying conductors"),
             Output("ampacity", "A", "corrected allowable ampacity"),
             Output("ocpd_limit", "text", "Sec. 240.4(D) maximum overcurrent protection for 18-10 AWG")],
    formula=["I = I_table * sqrt((T_c - T_a)/(T_c - 30 degC)) * F_bundle",
             "F_bundle: 1-3: 1.00; 4-6: 0.80; 7-9: 0.70; 10-20: 0.50; 21-30: 0.45; 31-40: 0.40; 41+: 0.35"],
    assumptions=["copper conductors in raceway, cable or directly buried (not free air)",
                 "termination temperature ratings (Sec. 110.14(C)) may limit the usable ampacity further",
                 "building-wiring rules: conservative for short chassis or harness wiring"],
    citations=[R.NEC_AMPACITY, R.NEC_AMBIENT, R.NEC_BUNDLE, R.NEC_SMALL],
    confidence="medium",
    accuracy="code values transcribed from memory of NEC 2023 (confidence medium); the ambient equation "
             "reproduces the rounded Table 310.15(B)(1)(1) factors",
    tags=["ampacity", "wire ampacity", "current rating", "how many amps", "nec", "310.16", "derating",
          "thhn", "wire size for current", "carry", "current capacity", "amps a wire can carry", "awg",
          "wire gauge", "gauge"],
    golden=[
        Golden({"size": "12", "insulation": "90C"}, {"base_ampacity": 30.0, "ampacity": 30.0},
               source="NEC 2023 Table 310.16: 12 AWG copper 90 degC = 30 A", kind="standard"),
        Golden({"size": "10", "insulation": "75C"}, {"ampacity": 35.0, "ocpd_limit": "30 A (NEC 240.4(D))"},
               source="NEC 2023 Table 310.16: 10 AWG copper 75 degC = 35 A; Sec. 240.4(D): 10 AWG copper "
                      "protected at 30 A max", kind="standard"),
        Golden({"size": "12", "insulation": "90C", "ambient": "40 degC", "conductors": 6},
               {"ambient_factor": 0.9128709291752769, "bundling_factor": 0.8, "ampacity": 21.90890230020665},
               source="hand: sqrt((90 - 40)/(90 - 30)) = 0.91287 (Table 310.15(B)(1)(1): 0.91); 4-6 conductors = "
                      "80 %; 30*0.91287*0.8 = 21.91 A", kind="hand"),
        Golden({"size": "18", "insulation": "75C"}, raises="TableError",
               source="18 AWG has no 75 degC ampacity in Table 310.16 -> refused", kind="hand"),
        Golden({"size": "12", "insulation": "60C", "ambient": "65 degC"}, raises="RangeError",
               source="ambient at or above the 60 degC insulation rating -> refused", kind="hand"),
    ],
)
def wire_ampacity_nec(size, insulation, ambient, conductors):
    tc = {"60C": 60.0, "75C": 75.0, "90C": 90.0}[insulation]
    tbl = get_table("electrical_circuits.nec_ampacity_copper")
    base = tbl.value("a" + insulation[:2], {"size": size})
    if ambient >= tc:
        raise RangeError(f"ambient {ambient:g} degC is not below the {tc:g} degC insulation rating: no ampacity",
                         fix="use a higher-temperature insulation or reduce the ambient temperature")
    fa = math.sqrt((tc - ambient) / (tc - 30.0))
    n = conductors
    fb = 1.0 if n <= 3 else 0.8 if n <= 6 else 0.7 if n <= 9 else 0.5 if n <= 20 else 0.45 if n <= 30 else \
        0.4 if n <= 40 else 0.35
    lim = tbl.lookup({"size": size}, None, ["ocpd_max"]) if _has_ocpd(tbl, size) else None
    ocpd = (f"{lim['values']['ocpd_max']['value']:g} A (NEC 240.4(D))" if lim else
            "not limited by NEC 240.4(D) (larger than 10 AWG)")
    return {"base_ampacity": base, "ambient_factor": fa, "bundling_factor": fb, "ampacity": base * fa * fb,
            "ocpd_limit": ocpd}


def _has_ocpd(tbl, size) -> bool:
    for r in tbl.rows:
        if str(r["size"]).strip().lower() == str(size).strip().lower():
            return r.get("ocpd_max") is not None
    return False


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="wire_burst_temperature",
    title="Copper wire temperature after a current burst (adiabatic, IEC 60949)",
    description="How hot a copper conductor gets when it carries a current burst too short for the heat to leave "
                "the wire (a full-throttle punch, a stall, a fault): the adiabatic heating equation of IEC 60949, "
                "with copper's resistance rising with temperature. Compares the final temperature with the "
                "insulation's limit.",
    inputs=_SIZE_INPUTS + [
        Input("current", "A", "burst current", gt=0, max=100000),
        Input("duration", "s", "how long the burst lasts", gt=0, max=60, soft_max=5,
              soft_note="adiabatic: past a few seconds some heat leaves the wire, so the result is pessimistic"),
        Input("initial_temperature", "degC", "conductor temperature before the burst", default="40 degC",
              min=-40, max=200, default_note="a warm airframe after hover"),
        Input("limit_temperature", "degC", "highest conductor temperature allowed", default="150 degC",
              gt=0, max=400, default_note="well under the 200 degC rating of silicone hook-up wire")],
    outputs=[Output("final_temperature", "degC", "conductor temperature at the end of the burst"),
             Output("temperature_rise", "K", "rise during the burst"),
             Output("current_density", "A/mm^2", "burst current over the conductor area"),
             Output("max_duration", "s", "longest burst at this current that stays at the limit temperature"),
             Output("ok", "1", "1 when the final temperature is at or below the limit")],
    constraints=[_SIZE_RULE],
    formula=["I^2 t = K^2 S^2 ln((theta_f + beta)/(theta_i + beta))  =>  theta_f = (theta_i + beta) exp(I^2 t / "
             "(K^2 S^2)) - beta", "copper: K = 226 A s^0.5/mm^2, beta = 234.5 degC",
             "t_max = K^2 S^2 ln((theta_lim + beta)/(theta_i + beta)) / I^2"],
    assumptions=["adiabatic: no heat leaves the conductor during the burst (pessimistic for bursts over a few "
                 "seconds)", "solid-conductor area for an AWG size (stranded wire of that gauge has slightly more)",
                 "annealed copper"],
    citations=[R.IEC60949, R.AWG],
    confidence="high",
    tags=["wire burst", "short-time current", "adiabatic", "wire heating", "fusing", "wire temperature",
          "peak current wire", "full throttle wire", "i2t wire"],
    golden=[
        Golden({"area": "2.5 mm^2", "current": "300 A", "duration": "1 s", "initial_temperature": "70 degC"},
               {"final_temperature": 169.17, "temperature_rise": 99.17, "current_density": 120.0,
                "max_duration": 0.8274, "ok": 0.0}, rel_tol=2e-3,
               source="hand: K^2 S^2 = 226^2 x 2.5^2 = 319225 A^2 s; I^2 t = 90000; 90000/319225 = 0.281933; "
                      "e^0.281933 = 1.325686; (70 + 234.5) x 1.325686 - 234.5 = 169.17 degC; t_max = 319225 x "
                      "ln(384.5/304.5)/90000 = 0.8274 s", kind="hand"),
        Golden({"awg": "12", "current": "142 A", "duration": "5 s"},
               {"final_temperature": 94.23, "ok": 1.0}, rel_tol=3e-3,
               source="hand: 12 AWG = 3.3088 mm^2 (ASTM B258 0.0808 in); K^2 S^2 = (226 x 3.3088)^2 = 559189; "
                      "142^2 x 5 / 559189 = 0.18030; 274.5 x e^0.18030 - 234.5 = 94.23 degC", kind="hand"),
    ],
)
def wire_burst_temperature(awg, area, diameter, current, duration, initial_temperature, limit_temperature):
    a_m2, _ = _size_area(awg, area, diameter)
    s = a_m2 * 1e6
    k, beta = 226.0, 234.5
    k2s2 = (k * s) ** 2
    tf = (initial_temperature + beta) * math.exp(current * current * duration / k2s2) - beta
    tmax = k2s2 * math.log((limit_temperature + beta) / (initial_temperature + beta)) / (current * current) \
        if limit_temperature > initial_temperature else 0.0
    warn = ["burst longer than 5 s: some heat leaves the wire, so this is pessimistic"] if duration > 5 else []
    return {"final_temperature": tf, "temperature_rise": tf - initial_temperature, "current_density": current / s,
            "max_duration": tmax, "ok": 1.0 if tf <= limit_temperature + 1e-9 else 0.0, "_warnings": warn}
