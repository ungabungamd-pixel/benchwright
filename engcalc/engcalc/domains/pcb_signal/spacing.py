"""Electrical spacing: IPC-2221B conductor spacing; IEC 60664-1 clearance and creepage."""
from __future__ import annotations

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite, convert, get_table

from ._common import IEC60664, IPC2221B, TI_SLUP419, TI_SLUP419_URL

IPC_SPACING = cite(IPC2221B, "Table 6-1 (Electrical Conductor Spacing): minimum spacing by voltage between "
                             "conductors (DC or AC peak) and category B1-A7; above 500 V add the per-volt value to "
                             "the 301-500 V value")
IEC_F1 = cite(IEC60664, "Table F.1 (rated impulse voltage for equipment energised directly from the low-voltage "
                        "mains)")
IEC_F2 = cite(IEC60664, "Table F.2 (clearances to withstand transient overvoltages, case A inhomogeneous field, up "
                        "to 2000 m); Sec. 5.1.6 (reinforced insulation: one step higher in the preferred series of "
                        "impulse voltages)")
IEC_F4 = cite(IEC60664, "Table F.4 (creepage distances to avoid failure due to tracking); reinforced insulation "
                        "creepage = twice the basic value")
TI_CITE = cite(TI_SLUP419, "Tables 1, 3, 4 and 5 (material groups; subsets of IEC 60664-1 Tables F.4, F.1, F.2) and "
                           "flowchart (reinforced: one step higher impulse voltage for clearance, double creepage)",
               TI_SLUP419_URL)

_IPC_CATS = {
    "B1": "internal conductors",
    "B2": "external conductors, uncoated, sea level to 3050 m",
    "B3": "external conductors, uncoated, above 3050 m",
    "B4": "external conductors with permanent polymer coating (any elevation)",
    "A5": "external conductors with conformal coating over the assembly (any elevation)",
    "A6": "external component lead/termination, uncoated, sea level to 3050 m",
    "A7": "external component lead/termination with conformal coating (any elevation)",
}
_LOW_ROW = ("a table row used is LOW confidence (transcribed, not cross-checked against the printed standard): "
            "verify the value in the standard before relying on it for safety")
PREFERRED_IMPULSE = [330.0, 500.0, 800.0, 1500.0, 2500.0, 4000.0, 6000.0, 8000.0, 12000.0]   # IEC 60664-1 Table F.1


def _rows(table_id: str, **where) -> list[dict]:
    rows = get_table(table_id).describe(max_rows=100000)["rows"]
    return [r for r in rows if all(str(r[k]) == str(v) for k, v in where.items())]


def _next_row(table_id: str, key: dict, axis: str, x: float, what: str) -> float:
    """Smallest tabulated axis value >= x for the given key (conservative 'next higher row')."""
    xs = sorted(r[axis] for r in _rows(table_id, **key))
    for v in xs:
        if v >= x * (1 - 1e-12):
            return v
    raise RangeError(f"{what} = {x:g} V is above the largest row ({xs[-1]:g} V) of {table_id}",
                     fix="this value is outside the tabulated range of the standard; consult the full standard")


# ================================================================================================
@calculator(
    id="conductor_spacing_ipc2221",
    title="Minimum PCB conductor spacing for a voltage (IPC-2221B Table 6-1)",
    description="Minimum electrical spacing between two conductors on a PCB for the voltage between them (DC or "
                "AC peak), by category: B1 inner layer, B2 outer layer uncoated, B3 outer uncoated above 3050 m, "
                "B4 permanent polymer coating, A5 conformal-coated assembly, A6/A7 component leads.",
    inputs=[Input("voltage", "V", "voltage between the two conductors (DC or AC PEAK; for AC rms multiply by 1.414)",
                  min=0, max="50 kV"),
            Input("category", description="IPC-2221B spacing category", choices=_IPC_CATS)],
    outputs=[Output("spacing", "mm", "minimum conductor spacing"),
             Output("spacing_mil", "mil", "minimum conductor spacing in mil"),
             Output("band", "text", "voltage band of Table 6-1 used"),
             Output("rule", "text", "how the value was obtained")],
    formula=[("spacing = table value for the band containing V (V <= 500 V)", IPC_SPACING),
             "spacing = s(301-500 V) + (V - 500 V) * per_volt_above_500 (V > 500 V)"],
    assumptions=["voltage is the peak voltage between the conductors (DC or AC peak)",
                 "bands are inclusive of their upper limit; a voltage between bands uses the higher band",
                 "IPC-2221B values (electrical clearance for reliability); safety standards may require more"],
    citations=[IPC_SPACING, TI_CITE],
    confidence="medium",
    tags=["pcb", "clearance", "conductor spacing", "trace spacing", "high voltage", "ipc-2221", "creepage",
          "isolation", "mains", "table 6-1"],
    golden=[
        Golden({"voltage": "400 V", "category": "B2"}, {"spacing": 2.5}, rel_tol=1e-12,
               source="IPC-2221B Table 6-1 as quoted by TI SLUP419 (2024): 400 V peak, external uncoated -> 2.5 mm",
               kind="standard"),
        Golden({"voltage": "400 V", "category": "B1"}, {"spacing": 0.25, "band": "301-500"}, rel_tol=1e-12,
               source="IPC-2221B Table 6-1 as quoted by TI SLUP419 (2024): 400 V peak, inner layer -> 0.25 mm",
               kind="standard"),
        Golden({"voltage": "600 V", "category": "B1"}, {"spacing": 0.5}, rel_tol=1e-12,
               source="Altair Pollex IPC-material help page / Siemens blog (2025) worked example: B1 at 600 V: "
                      "0.25 mm + 100 V x 0.0025 mm/V = 0.50 mm", kind="published"),
        Golden({"voltage": "230 V", "category": "B2"}, {"spacing": 1.25, "band": "171-250"}, rel_tol=1e-12,
               source="hand: 230 V lies in the 171-250 V band; Table 6-1 B2 = 1.25 mm", kind="hand"),
        Golden({"voltage": "1 kV", "category": "A6"}, {"spacing": 3.025}, rel_tol=1e-12,
               source="hand: A6: 1.5 mm (301-500 V) + 500 V x 0.00305 mm/V = 1.5 + 1.525 = 3.025 mm", kind="hand"),
        Golden({"voltage": "-5 V", "category": "B2"}, raises="RangeError", source="negative voltage refused",
               kind="hand"),
    ],
)
def conductor_spacing_ipc2221(voltage, category):
    tid = "pcb_signal.ipc2221_spacing"
    tbl = get_table(tid)
    bands = sorted(_rows(tid, category=category), key=lambda r: r["v_max"])
    band_row = next((r for r in bands if voltage <= r["v_max"] * (1 + 1e-12)), None)
    if band_row is not None:
        res = tbl.lookup({"category": category, "band": band_row["band"]}, None, ["spacing"])
        s = res["values"]["spacing"]["value"]
        band, rule = band_row["band"], f"Table 6-1 {category}, {band_row['band']} V band"
    else:
        res = tbl.lookup({"category": category, "band": "301-500"}, None, ["spacing", "per_volt_above_500"])
        s500 = res["values"]["spacing"]["value"]
        pv = res["values"]["per_volt_above_500"]["value"]
        s = s500 + (voltage - 500.0) * pv
        band = "over_500"
        rule = f"Table 6-1 {category}: {s500:g} mm at 500 V + ({voltage:g} - 500) V x {pv:g} mm/V"
    warnings = [_LOW_ROW] if res["confidence"] == "low" else []
    return {"spacing": s, "spacing_mil": convert(s, "mm", "mil"), "band": band, "rule": rule, "_warnings": warnings}


# ================================================================================================
_PD = {"1": "no pollution or only dry non-conductive pollution (sealed / coated)",
       "2": "only non-conductive pollution, occasional temporary condensation (homes, offices, labs)",
       "3": "conductive pollution, or dry pollution that becomes conductive by condensation (industrial)"}
_INSULATION = {"basic": "basic insulation (single level of protection)",
               "reinforced": "reinforced insulation (equivalent to double insulation, e.g. mains to touchable SELV)"}


@calculator(
    id="clearance_iec60664",
    title="Minimum clearance in air for mains / high-voltage insulation (IEC 60664-1)",
    description="Minimum clearance (shortest distance through air) for basic or reinforced insulation: from the "
                "required impulse withstand voltage, or from the mains line-to-neutral voltage and overvoltage "
                "category (IEC 60664-1 Table F.1 then Table F.2, inhomogeneous field, up to 2000 m).",
    inputs=[Input("impulse_voltage", "V", "required impulse withstand voltage (peak); give this OR mains_voltage",
                  optional=True, gt=0, max="12 kV", range_note="tabulated up to 12 kV here"),
            Input("mains_voltage", "V", "mains line-to-neutral voltage (rms), e.g. '230 V' or '120 V'; give this OR "
                  "impulse_voltage", optional=True, gt=0, max="1000 V"),
            Input("overvoltage_category", description="overvoltage category (used with mains_voltage)",
                  choices={"I": "protected special equipment", "II": "equipment fed from the fixed installation "
                           "(appliances, plug-in power supplies)", "III": "fixed installation equipment",
                           "IV": "origin of the installation (meters, service entrance)"}, default="II",
                  default_note="OVC II is the usual category for plug-in mains equipment (TI SLUP419 example)"),
            Input("pollution_degree", description="pollution degree of the micro-environment", choices=_PD,
                  default="2", default_note="pollution degree 2 is the usual assumption for home/office equipment"),
            Input("insulation", description="insulation grade", choices=_INSULATION),
            Input("altitude", "m", "installation altitude", default="0 m", default_note="sea level", min="-500 m",
                  max="2000 m", range_note="Table F.2 applies up to 2000 m",
                  fix="above 2000 m multiply the clearance by the IEC 60664-1 Table A.2 altitude factor")],
    outputs=[Output("clearance", "mm", "minimum clearance in air"),
             Output("impulse_rated", "V", "rated impulse voltage (from Table F.1 or as given)"),
             Output("impulse_used", "V", "impulse voltage used for the clearance (one step higher if reinforced)"),
             Output("rule", "text", "how the value was obtained")],
    formula=[("rated impulse = Table F.1(next row >= mains voltage, overvoltage category)", IEC_F1),
             ("reinforced: next higher value of 330, 500, 800, 1500, 2500, 4000, 6000, 8000, 12000 V", IEC_F2),
             "clearance = Table F.2(pollution degree, next tabulated impulse voltage >= impulse used)"],
    assumptions=["inhomogeneous field (case A), the conservative case for PCB conductors", "altitude <= 2000 m",
                 "a value between table rows uses the next higher row (conservative)",
                 "clearance for basic insulation; creepage is a separate requirement (pcb_signal.creepage_iec60664)"],
    citations=[IEC_F1, IEC_F2, TI_CITE],
    confidence="medium",
    accuracy="table values; rows not cross-checked are flagged LOW in the warnings",
    constraints=[Constraint.exactly(1, ["impulse_voltage", "mains_voltage"],
                                    fix="give impulse_voltage OR mains_voltage (with overvoltage_category)")],
    tags=["pcb", "clearance", "iec 60664", "iec60664", "mains", "isolation", "high voltage", "reinforced insulation",
          "basic insulation", "impulse voltage", "safety spacing", "230 v", "120 v"],
    golden=[
        Golden({"mains_voltage": "230 V", "overvoltage_category": "II", "pollution_degree": "2",
                "insulation": "basic"}, {"impulse_rated": 2500.0, "clearance": 1.5}, rel_tol=1e-12,
               source="TI SLUP419 (2024) Tables 4 and 5 (subsets of IEC 60664-1 F.1, F.2): 230 V line-to-neutral, "
                      "OVC II -> 2500 V impulse -> 1.5 mm clearance", kind="published"),
        Golden({"mains_voltage": "230 V", "overvoltage_category": "II", "pollution_degree": "2",
                "insulation": "reinforced"}, {"impulse_used": 4000.0, "clearance": 3.0}, rel_tol=1e-12,
               source="TI SLUP419 (2024): 230 V, OVC II reinforced uses 4000 V (one step higher); Table 5: 4.0 kV -> "
                      "3.0 mm", kind="published"),
        Golden({"impulse_voltage": "6 kV", "pollution_degree": "2", "insulation": "basic"}, {"clearance": 5.5},
               rel_tol=1e-12, source="TI SLUP419 (2024) Table 5: 6.0 kV -> 5.5 mm", kind="published"),
        Golden({"impulse_voltage": "500 V", "pollution_degree": "3", "insulation": "basic"}, {"clearance": 0.8},
               rel_tol=1e-12, source="TI SLUP419 (2024) Table 5: 0.5 kV, pollution degree 3 -> 0.8 mm",
               kind="published"),
        Golden({"mains_voltage": "230 V", "insulation": "basic", "altitude": "3000 m"}, raises="RangeError",
               source="3000 m is above the 2000 m limit of Table F.2", kind="hand"),
    ],
)
def clearance_iec60664(impulse_voltage, mains_voltage, overvoltage_category, pollution_degree, insulation, altitude):
    warnings, rule = [], []
    confs = []
    if mains_voltage is not None:
        tid = "pcb_signal.iec60664_impulse"
        v_row = _next_row(tid, {"category": overvoltage_category}, "voltage_ln", mains_voltage, "mains_voltage")
        res = get_table(tid).lookup({"category": overvoltage_category}, v_row, ["impulse"])
        rated = res["values"]["impulse"]["value"]
        confs.append(res["confidence"])
        rule.append(f"Table F.1: {mains_voltage:g} V (row {v_row:g} V), OVC {overvoltage_category} -> {rated:g} V")
    else:
        rated = impulse_voltage
    used = rated
    if insulation == "reinforced":
        base = next((p for p in PREFERRED_IMPULSE if p >= rated * (1 - 1e-12)), None)
        nxt = None if base is None else next((p for p in PREFERRED_IMPULSE if p > base), None)
        if nxt is None:
            raise RangeError(f"no preferred impulse voltage one step above {rated:g} V in the tabulated series",
                             fix="reinforced insulation above 8 kV basic is outside this table")
        used = nxt
        rule.append(f"reinforced: one step higher in the preferred series -> {used:g} V")
    tid2 = "pcb_signal.iec60664_clearance"
    u_row = _next_row(tid2, {"pollution_degree": pollution_degree}, "impulse_voltage", used, "impulse voltage")
    res2 = get_table(tid2).lookup({"pollution_degree": pollution_degree}, u_row, ["clearance"])
    clearance = res2["values"]["clearance"]["value"]
    confs.append(res2["confidence"])
    rule.append(f"Table F.2: {u_row:g} V, pollution degree {pollution_degree} -> {clearance:g} mm")
    if "low" in confs:
        warnings.append(_LOW_ROW)
    return {"clearance": clearance, "impulse_rated": rated, "impulse_used": used, "rule": "; ".join(rule),
            "_warnings": warnings}


# ================================================================================================
_MG = {"I": "CTI >= 600", "II": "400 <= CTI < 600", "IIIa": "175 <= CTI < 400 (most FR-4)",
       "IIIb": "100 <= CTI < 175 (or CTI not specified)"}


@calculator(
    id="creepage_iec60664",
    title="Minimum creepage distance along a PCB surface (IEC 60664-1 Table F.4)",
    description="Minimum creepage (distance along the insulating surface) for the rms working voltage, pollution "
                "degree and insulating-material group (FR-4 is usually group IIIa), for basic or reinforced "
                "(twice basic) insulation.",
    inputs=[Input("working_voltage", "V", "rms working voltage across the insulation", gt=0, max="1000 V",
                  range_note="tabulated here up to 1000 V rms"),
            Input("pollution_degree", description="pollution degree", choices=_PD, default="2",
                  default_note="pollution degree 2 is the usual assumption for home/office equipment"),
            Input("material_group", description="insulating material group by CTI", choices=_MG, default="IIIb",
                  default_note="IIIb (CTI not specified) is the conservative choice; FR-4 with a datasheet CTI "
                               ">= 175 is IIIa"),
            Input("insulation", description="insulation grade", choices=_INSULATION)],
    outputs=[Output("creepage", "mm", "minimum creepage distance"),
             Output("row_voltage", "V", "table row used (next higher voltage)"),
             Output("rule", "text", "how the value was obtained")],
    formula=[("creepage_basic = Table F.4(next row >= working voltage, pollution degree, material group)", IEC_F4),
             "creepage_reinforced = 2 * creepage_basic"],
    assumptions=["rms working voltage; a value between rows uses the next higher row (conservative)",
                 "general insulation columns (not the separate printed-wiring-material columns)",
                 "creepage must also be at least the required clearance (pcb_signal.clearance_iec60664)"],
    citations=[IEC_F4, TI_CITE],
    confidence="low",
    accuracy="only rows 63/400/800/1000 V of PD1/PD2 are cross-checked (TI SLUP419); others flagged LOW",
    tags=["pcb", "creepage", "iec 60664", "iec60664", "mains", "isolation", "high voltage", "tracking", "cti",
          "material group", "pollution degree", "reinforced insulation", "slot"],
    golden=[
        Golden({"working_voltage": "400 V", "pollution_degree": "2", "material_group": "I", "insulation": "basic"},
               {"creepage": 2.0}, rel_tol=1e-12,
               source="TI SLUP419 (2024) Table 3 / text: 400 V, PD2, material group I -> 2 mm basic",
               kind="published"),
        Golden({"working_voltage": "400 V", "pollution_degree": "2", "material_group": "I",
                "insulation": "reinforced"}, {"creepage": 4.0}, rel_tol=1e-12,
               source="TI SLUP419 (2024) text: 400 V, PD2, material group I -> (doubled) 4 mm reinforced",
               kind="published"),
        Golden({"working_voltage": "400 V", "pollution_degree": "2", "material_group": "IIIa",
                "insulation": "basic"}, {"creepage": 4.0}, rel_tol=1e-12,
               source="TI SLUP419 (2024) Table 3: 400 V, PD2, material group III -> 4.0 mm", kind="published"),
        Golden({"working_voltage": "1000 V", "pollution_degree": "2", "material_group": "II",
                "insulation": "basic"}, {"creepage": 7.1}, rel_tol=1e-12,
               source="TI SLUP419 (2024) Table 3: 1000 V, PD2, material group II -> 7.1 mm", kind="published"),
        Golden({"working_voltage": "63 V", "pollution_degree": "1", "insulation": "basic"}, {"creepage": 0.2},
               rel_tol=1e-12, source="TI SLUP419 (2024) Table 3: 63 V, pollution degree 1 -> 0.2 mm",
               kind="published"),
        Golden({"working_voltage": "230 V", "pollution_degree": "2", "material_group": "IIIa", "insulation": "basic"},
               {"creepage": 2.5, "row_voltage": 250.0}, rel_tol=1e-12,
               source="hand: 230 V -> next higher row 250 V; Table F.4 PD2 group III = 2.5 mm", kind="hand"),
        Golden({"working_voltage": "1500 V", "insulation": "basic"}, raises="RangeError",
               source="1500 V is above the tabulated 1000 V", kind="hand"),
    ],
)
def creepage_iec60664(working_voltage, pollution_degree, material_group, insulation):
    if pollution_degree == "1":
        col = "pd1"
    else:
        col = f"pd{pollution_degree}_mg" + {"I": "1", "II": "2", "IIIa": "3", "IIIb": "3"}[material_group]
    tid = "pcb_signal.iec60664_creepage"
    v_row = _next_row(tid, {"column": col}, "voltage", working_voltage, "working_voltage")
    res = get_table(tid).lookup({"column": col}, v_row, ["creepage"])
    basic = res["values"]["creepage"]["value"]
    factor = 2.0 if insulation == "reinforced" else 1.0
    warnings = []
    if res["confidence"] == "low":
        warnings.append(_LOW_ROW)
    if pollution_degree == "3" and material_group == "IIIb":
        warnings.append("material group IIIb at pollution degree 3: check the notes of IEC 60664-1 Table F.4 "
                        "(restrictions apply at higher voltages)")
    rule = f"Table F.4 column {col}, row {v_row:g} V -> {basic:g} mm" + (" x 2 (reinforced)" if factor == 2 else "")
    return {"creepage": basic * factor, "row_voltage": v_row, "rule": rule, "_warnings": warnings}
