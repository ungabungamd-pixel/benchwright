"""Material property lookups: one calculator per property table plus a universal text lookup.

Every value comes from tables/*.json; the row citations are attached to each result (tables_used).
"""
from __future__ import annotations

from engcalc.core import Golden, Input, InputError, Output, calculator, cite, convert, fmt_number, get_table

from ._helpers import CALLISTER9, CROSS_TABLES, MATERIALS, SHIGLEY10, WOOD_SPECIES, _norm, get_row

ASM_AL = cite("ASM Aerospace Specification Metals Inc., aluminum alloy material data sheets (Aluminum Association "
              "typical values), PDF set dated 2023", "data sheets 6061-T6, 6063-T6, 7075-T6, 2024-T3, 5052-H32",
              url="https://www.aerospacemetals.com/aluminum-distributor/")
ASM_SS = cite("ASM Aerospace Specification Metals Inc., stainless steel material data sheets, PDF set dated 2023",
              "data sheets AISI 304, 316 annealed sheet, 430 annealed sheet",
              url="https://www.aerospacemetals.com/stainless-steel-distributor/")
ASM_TI = cite("ASM Aerospace Specification Metals Inc., titanium alloy material data sheets, PDF set dated 2023",
              "data sheet Ti-6Al-4V (Grade 5), Annealed", url="https://www.aerospacemetals.com/titanium-distributor/")
SHIG_A20 = cite(SHIGLEY10, "Table A-20 (deterministic ASTM minimum tensile and yield strengths, HR and CD steels)")
CALL_B = cite(CALLISTER9, "Appendix B, Tables B.1-B.8 (density, E, Poisson, strength/ductility, CTE, k, cp)")
ASTM_A36 = cite("ASTM A36/A36M-19, Standard Specification for Carbon Structural Steel (2019)",
                "tensile requirements (Table 3)")
CALL_POLY = cite(CALLISTER9, "Table 15.1 (room-temperature mechanical characteristics of common polymers) and "
                             "Table 15.2 (melting and glass transition temperatures)")
BAMBU = cite("Bambu Lab, Bambu Filament Technical Data Sheets (PLA Basic V2.0, PETG Basic V2.0, PC V3.0, TPU 95A "
             "V3.0, PAHT-CF V2.0)", "Physical and Mechanical Properties tables",
             url="https://cdn.shopify.com/s/files/1/0380/5149/files/Bambu_PLA_Basic_Technical_Data_Sheet.pdf")
POLYMAKER = cite("Polymaker, Technical Data Sheets (PolyLite ABS V5.5, ASA V6.0, PolyMide CoPA V5.4)",
                 "Physical, Thermal and Mechanical Properties tables",
                 url="https://cdn.shopify.com/s/files/1/0548/7299/7945/files/PolyLite_ABS_TDS_EN_V5.4.pdf")
SCHOTT = cite("SCHOTT Technical Glass Solutions GmbH, BOROFLOAT 33 Technical Data (data sheet, 2014)",
              "Thermal properties (CTE 20-300 degC, Tg, thermal conductivity at 90 degC, cp 20-100 degC) and "
              "Mechanical properties (density, Young's modulus, Poisson's ratio)",
              url="https://www.edmundoptics.com/ViewDocument/schott-borofloat-technical-data-sheet-english.pdf")
EN572 = cite("EN 572-1:2012+A1:2016, Glass in building - Basic soda-lime silicate glass products - Part 1 (2016)",
             "general physical and mechanical characteristics")
ISOLA = cite("Isola Group, 370HR laminate and prepreg data sheet, Revision C (2021)",
             "Typical Values Table: Tg, X/Y and Z-axis CTE, thermal conductivity, Young's modulus, Poisson's ratio",
             url="https://www.isola-group.com/wp-content/uploads/data-sheets/370hr.pdf")
WOOD = cite("D. E. Kretschmann, Mechanical Properties of Wood, Ch. 5 in: Wood Handbook - Wood as an Engineering "
            "Material, General Technical Report FPL-GTR-190, USDA Forest Service, Forest Products Laboratory (2010)",
            "Table 5-3a (strength properties of commercially important US woods, metric)",
            url="https://research.fs.usda.gov/download/treesearch/37427.pdf")


def _fmt(v, unit: str) -> str:
    if v is None:
        return "n/a"
    if isinstance(v, str):
        return v
    return f"{fmt_number(v, 6)} {unit}".strip()


# ------------------------------------------------------------------------------------------------
@calculator(
    id="metal_properties",
    title="Metal alloy properties: density, E, yield, UTS, elongation, k, CTE, cp",
    description="Room-temperature properties of a tabulated metal alloy and condition (aluminium 6061-T6, "
                "6063-T6, 7075-T6, 2024-T3, 5052-H32; steels 1018, 1020, 1045 HR/CD, A36, 4140; stainless 304, "
                "316, 430; titanium Ti-6Al-4V; copper C11000; brass C26000, C36000) from table materials.metals.",
    inputs=[Input("material", description="alloy + condition (a row key of materials.metals, e.g. al_6061_t6)",
                  table="materials.metals", aliases=("alloy", "metal"))],
    outputs=[
        Output("name", "text", "alloy designation and condition"),
        Output("basis", "text", "strength basis: typical (mean, not for design) or minimum (specification)"),
        Output("density", "kg/m^3", "density"),
        Output("youngs_modulus", "GPa", "modulus of elasticity E"),
        Output("yield_strength", "MPa", "tensile yield strength (0.2 % offset)"),
        Output("tensile_strength", "MPa", "ultimate tensile strength"),
        Output("elongation", "%", "elongation at break"),
        Output("thermal_conductivity", "W/(m*K)", "thermal conductivity"),
        Output("cte", "um/(m*K)", "mean linear coefficient of thermal expansion"),
        Output("specific_heat", "J/(kg*K)", "specific heat capacity"),
        Output("other", "text", "Poisson's ratio, Brinell hardness, fatigue strength, solidus, resistivity, CTE "
                                "range and row notes (n/a = not given by the source)"),
    ],
    formula=["all values = row(materials.metals, material)", "density [kg/m^3] = density [g/cm^3] * 1000"],
    assumptions=["room temperature (about 20-25 degC)", "values belong to the stated alloy AND temper/condition",
                 "'typical' values are averages, not design minimums"],
    citations=[ASM_AL, ASM_SS, ASM_TI, SHIG_A20, CALL_B, ASTM_A36],
    confidence="medium",
    accuracy="typical values vary +/-10 % or more between lots; minimum values are specification limits",
    tags=["material", "properties", "aluminum", "aluminium", "steel", "stainless", "titanium", "copper", "brass",
          "density", "young", "modulus", "yield", "tensile", "strength", "uts", "elongation", "conductivity",
          "expansion", "cte", "6061", "7075", "metal", "alloy"],
    golden=[
        Golden({"material": "al_6061_t6"},
               {"density": 2700.0, "youngs_modulus": 68.9, "yield_strength": 276.0, "tensile_strength": 310.0,
                "elongation": 12.0, "thermal_conductivity": 167.0, "cte": 23.6, "specific_heat": 896.0,
                "basis": "typical"},
               source="ASM Aerospace Specification Metals data sheet 'Aluminum 6061-T6; 6061-T651' (AA typical): "
                      "2.7 g/cc, E 68.9 GPa, Sy 276 MPa, Su 310 MPa, 12 % (1.6 mm), k 167 W/m-K, CTE 23.6 "
                      "um/m-C, cp 0.896 J/g-C", kind="published"),
        Golden({"material": "Ti 6Al4V annealed"},
               {"density": 4430.0, "youngs_modulus": 113.8, "yield_strength": 880.0, "tensile_strength": 950.0,
                "elongation": 14.0, "thermal_conductivity": 6.7, "cte": 8.6},
               source="ASM data sheet 'Titanium Ti-6Al-4V (Grade 5), Annealed': 4.43 g/cc, E 113.8 GPa, Sy 880 "
                      "MPa, Su 950 MPa, 14 %, k 6.7 W/m-K, CTE 8.6 um/m-C (20-100 C)", kind="published"),
        Golden({"material": "steel_1018_cd"},
               {"yield_strength": 370.0, "tensile_strength": 440.0, "elongation": 15.0, "basis": "minimum"},
               source="Shigley 10e Table A-20: 1018 CD Sut = 440 MPa, Sy = 370 MPa, elongation 15 %",
               kind="published"),
        Golden({"material": "unobtainium_t6"}, raises="InputError", source="unknown alloy is refused with the "
               "list of rows", kind="hand"),
    ],
)
def metal_properties(material):
    r = get_row("materials.metals", {"material": material})
    other = "; ".join([
        f"Poisson's ratio {_fmt(r['poisson'], '')}",
        f"Brinell hardness {_fmt(r['hardness_brinell'], 'HB')}",
        f"fatigue strength {_fmt(r['fatigue_strength'], 'MPa')}",
        f"solidus {_fmt(r['solidus'], 'degC')}",
        f"resistivity {_fmt(r['resistivity'], 'ohm*cm')}",
        f"CTE range {r['cte_range']}",
        f"family {r['family']}",
    ])
    if r.get("note"):
        other += f"; note: {r['note']}"
    out = {
        "name": r["name"], "basis": r["basis"], "density": convert(r["density"], "g/cm^3", "kg/m^3"),
        "youngs_modulus": r["youngs_modulus"], "yield_strength": r["yield_strength"],
        "tensile_strength": r["tensile_strength"], "elongation": r["elongation"],
        "thermal_conductivity": r["thermal_conductivity"], "cte": r["cte"], "specific_heat": r["specific_heat"],
        "other": other,
    }
    if r["basis"] == "typical":
        out["_warnings"] = ["strengths are TYPICAL values, not design minimums; check the material specification "
                            "before using them as allowables"]
    return out


# ------------------------------------------------------------------------------------------------
@calculator(
    id="filament_properties",
    title="3D-printing filament properties (PLA, PETG, ABS, ASA, PC, TPU, nylon): X-Y and Z strength",
    description="Printed-specimen density, tensile modulus, tensile strength along the layers (X-Y) and across "
                "the layers (Z, interlayer), elongation and heat resistance of FDM/FFF filaments from manufacturer "
                "data sheets (table materials.fdm_filaments).",
    inputs=[Input("material", description="filament (a row key of materials.fdm_filaments, e.g. pla_bambu_basic)",
                  table="materials.fdm_filaments", aliases=("filament",))],
    outputs=[
        Output("name", "text", "product and data-sheet version"),
        Output("density", "kg/m^3", "filament material density"),
        Output("tensile_modulus_xy", "MPa", "Young's modulus of X-Y printed specimens"),
        Output("tensile_strength_xy", "MPa", "tensile strength along the layers (X-Y printed)"),
        Output("tensile_strength_z", "MPa", "tensile strength across the layers (Z printed, interlayer)"),
        Output("z_to_xy_strength_ratio", "1", "tensile_strength_z / tensile_strength_xy"),
        Output("elongation_xy", "%", "elongation at break, X-Y printed"),
        Output("heat_resistance", "text", "HDT at 0.45 / 1.8 MPa, Tg and Vicat as given by the data sheet"),
    ],
    formula=["values = row(materials.fdm_filaments, material)", "density [kg/m^3] = density [g/cm^3] * 1000",
             "z_to_xy_strength_ratio = tensile_strength_z / tensile_strength_xy"],
    assumptions=["printed ISO 527 test bars with the manufacturer's settings; real parts differ",
                 "room temperature, dry material unless the row says wet"],
    citations=[BAMBU, POLYMAKER],
    confidence="low",
    accuracy="manufacturer typical values; printed parts commonly vary by +/-30 % or more with settings",
    tags=["3d printing", "fdm", "fff", "filament", "pla", "petg", "abs", "asa", "polycarbonate", "pc", "tpu",
          "nylon", "pa", "carbon fiber", "layer", "interlayer", "z strength", "printed part strength", "hdt"],
    golden=[
        Golden({"material": "pla_bambu_basic"},
               {"density": 1240.0, "tensile_modulus_xy": 2680.0, "tensile_strength_xy": 39.0,
                "tensile_strength_z": 35.0, "elongation_xy": 12.2},
               source="Bambu Lab PLA Basic TDS V2.0: density 1.24 g/cm3, E(X-Y) 2680 MPa, tensile strength "
                      "X-Y 39 MPa, Z 35 MPa, elongation X-Y 12.2 %", kind="published"),
        Golden({"material": "pla_bambu_basic"}, {"z_to_xy_strength_ratio": 0.897436}, rel_tol=1e-5,
               source="hand: 35/39 = 0.897436", kind="hand"),
        Golden({"material": "asa polymaker"},
               {"tensile_strength_xy": 43.8, "tensile_strength_z": 32.0, "z_to_xy_strength_ratio": 0.730594},
               rel_tol=1e-5, source="Polymaker ASA TDS V6.0: tensile strength X-Y 43.8 MPa, Z 32 MPa; "
                                    "hand: 32/43.8 = 0.730594", kind="published"),
        Golden({"material": "pla"}, raises="InputError", source="ambiguous/unknown key is refused with "
               "'did you mean' suggestions", kind="hand"),
    ],
)
def filament_properties(material):
    r = get_row("materials.fdm_filaments", {"material": material})
    heat = ", ".join([f"HDT(0.45 MPa) {_fmt(r['hdt_045'], 'degC')}", f"HDT(1.8 MPa) {_fmt(r['hdt_18'], 'degC')}",
                      f"Tg {_fmt(r['tg'], 'degC')}", f"Vicat {_fmt(r['vicat'], 'degC')}"])
    warns = ["printed-part values from a manufacturer data sheet: design loads across layers to the Z strength "
             "and keep a generous safety factor"]
    if r.get("note"):
        warns.append(f"{r['material']}: {r['note']}")
    return {"name": r["name"], "density": convert(r["density"], "g/cm^3", "kg/m^3"),
            "tensile_modulus_xy": r["tensile_modulus_xy"], "tensile_strength_xy": r["tensile_strength_xy"],
            "tensile_strength_z": r["tensile_strength_z"],
            "z_to_xy_strength_ratio": r["tensile_strength_z"] / r["tensile_strength_xy"],
            "elongation_xy": r["elongation_xy"], "heat_resistance": heat, "_warnings": warns}


# ------------------------------------------------------------------------------------------------
@calculator(
    id="polymer_properties",
    title="Bulk polymer property ranges (PE, PP, PVC, PTFE, PS, acrylic, nylon 66, PET, PC)",
    description="Room-temperature specific gravity, tensile modulus, tensile strength and elongation RANGES plus "
                "glass transition and melting temperatures of common moulded/extruded polymers "
                "(table materials.polymers_bulk).",
    inputs=[Input("material", description="polymer (a row key of materials.polymers_bulk, e.g. nylon_66)",
                  table="materials.polymers_bulk", aliases=("polymer", "plastic"))],
    outputs=[
        Output("name", "text", "polymer name"),
        Output("sg_min", "1", "specific gravity, low end"), Output("sg_max", "1", "specific gravity, high end"),
        Output("modulus_min", "GPa", "tensile modulus, low end"),
        Output("modulus_max", "GPa", "tensile modulus, high end"),
        Output("tensile_strength_min", "MPa", "tensile strength, low end"),
        Output("tensile_strength_max", "MPa", "tensile strength, high end"),
        Output("elongation_min", "%", "elongation at break, low end"),
        Output("elongation_max", "%", "elongation at break, high end"),
        Output("other", "text", "yield strength range, Tg and Tm (n/a = not given)"),
    ],
    formula=["values = row(materials.polymers_bulk, material)"],
    assumptions=["room temperature", "ranges span grades and processing of the generic polymer"],
    citations=[CALL_POLY],
    confidence="medium",
    tags=["plastic", "polymer", "polyethylene", "hdpe", "ldpe", "pvc", "ptfe", "teflon", "polypropylene",
          "polystyrene", "acrylic", "pmma", "nylon", "pet", "polycarbonate", "glass transition", "melting"],
    golden=[
        Golden({"material": "nylon_66"},
               {"modulus_min": 1.58, "modulus_max": 3.80, "tensile_strength_min": 75.9,
                "tensile_strength_max": 94.5, "elongation_min": 15.0, "elongation_max": 300.0},
               source="Callister 9e Table 15.1, nylon 6,6: E 1.58-3.80 GPa, TS 75.9-94.5 MPa, EL 15-300 %",
               kind="published"),
        Golden({"material": "polycarbonate"},
               {"sg_min": 1.20, "modulus_min": 2.38, "tensile_strength_min": 62.8, "tensile_strength_max": 72.4},
               source="Callister 9e Table 15.1, polycarbonate: SG 1.20, E 2.38 GPa, TS 62.8-72.4 MPa",
               kind="published"),
    ],
)
def polymer_properties(material):
    r = get_row("materials.polymers_bulk", {"material": material})
    ys = "n/a" if r["ys_min"] is None else f"{fmt_number(r['ys_min'])}-{fmt_number(r['ys_max'])} MPa"
    other = f"yield strength {ys}; Tg {_fmt(r['tg'], 'degC')}; Tm {_fmt(r['tm'], 'degC')}"
    return {"name": r["name"], "sg_min": r["sg_min"], "sg_max": r["sg_max"], "modulus_min": r["modulus_min"],
            "modulus_max": r["modulus_max"], "tensile_strength_min": r["ts_min"], "tensile_strength_max": r["ts_max"],
            "elongation_min": r["elong_min"], "elongation_max": r["elong_max"], "other": other}


# ------------------------------------------------------------------------------------------------
@calculator(
    id="glass_and_pcb_laminate_properties",
    title="Glass (soda-lime, borosilicate) and FR-4 PCB laminate: CTE, Tg and properties",
    description="Coefficient of thermal expansion plus density, Young's modulus, Poisson's ratio, thermal "
                "conductivity, specific heat and glass-transition temperature (where given) of soda-lime glass, "
                "borosilicate glass (BOROFLOAT 33) and an FR-4 class laminate (table materials.nonmetals).",
    inputs=[Input("material", description="a row key of materials.nonmetals (glass_soda_lime, "
                                          "glass_borosilicate_borofloat33, fr4_isola_370hr)",
                  table="materials.nonmetals")],
    outputs=[Output("name", "text", "material name"),
             Output("cte", "um/(m*K)", "mean linear CTE (laminate: IN-PLANE x below Tg)"),
             Output("cte_through_thickness", "text", "z-axis (thickness) CTE below / above Tg of a laminate, or "
                                                     "'isotropic' for glass"),
             Output("other", "text", "density, E, Poisson's ratio, k, cp, Tg and CTE notes (n/a = not given)")],
    formula=["values = row(materials.nonmetals, material)"],
    assumptions=["room temperature", "CTE is the mean over the range in the notes",
                 "laminate: cte, E and Poisson are in-plane (length direction); the z-axis CTE is separate"],
    citations=[EN572, SCHOTT, ISOLA],
    confidence="medium",
    tags=["glass", "borosilicate", "pyrex", "borofloat", "soda lime", "window glass", "fr4", "fr-4", "pcb",
          "laminate", "cte", "thermal expansion", "tg", "glass transition"],
    golden=[
        Golden({"material": "glass_borosilicate_borofloat33"}, {"cte": 3.25},
               source="SCHOTT BOROFLOAT 33 technical data: CTE (20-300 C) 3.25e-6 /K", kind="published"),
        Golden({"material": "glass_soda_lime"}, {"cte": 9.0, "cte_through_thickness": "isotropic (same as cte)"},
               source="EN 572-1 general properties of soda-lime silicate glass: CTE 9e-6 /K", kind="standard"),
        Golden({"material": "fr4_isola_370hr"},
               {"cte": 13.0, "cte_through_thickness": "45 um/(m*K) below Tg, 230 um/(m*K) above Tg"},
               source="Isola 370HR data sheet Rev. C Typical Values Table: X/Y-axis CTE pre-Tg 13/14 ppm/degC; "
                      "Z-axis CTE pre-Tg 45, post-Tg 230 ppm/degC", kind="published"),
    ],
)
def glass_and_pcb_laminate_properties(material):
    r = get_row("materials.nonmetals", {"material": material})
    other = "; ".join([f"density {_fmt(r['density'], 'g/cm^3')}", f"E {_fmt(r['youngs_modulus'], 'GPa')}",
                       f"Poisson {_fmt(r['poisson'], '')}", f"k {_fmt(r['thermal_conductivity'], 'W/(m*K)')}",
                       f"cp {_fmt(r['specific_heat'], 'J/(kg*K)')}", f"Tg {_fmt(r['tg'], 'degC')}",
                       f"CTE {r['cte_note']}"])
    note = r.get("note")
    warns = [f"{r['material']}: {note}"] if note else []
    if r["cte_z"] is None:
        z = "isotropic (same as cte)"
    else:
        z = f"{_fmt(r['cte_z'], 'um/(m*K)')} below Tg" + (
            "" if r["cte_z_above_tg"] is None else f", {_fmt(r['cte_z_above_tg'], 'um/(m*K)')} above Tg")
        warns.append(f"{r['material']}: ANISOTROPIC - use cte ({_fmt(r['cte'], 'um/(m*K)')}) for in-plane "
                     f"expansion and the z-axis value ({z}) for board thickness / via-barrel growth")
    return {"name": r["name"], "cte": r["cte"], "cte_through_thickness": z, "other": other, "_warnings": warns}


# ------------------------------------------------------------------------------------------------
def _summary(tbl, row: dict, skip: set) -> str:
    parts = []
    for c, col in tbl.columns.items():
        if c in skip:
            continue
        v = row.get(c)
        if col.type in ("number", "int"):
            parts.append(f"{c} = {_fmt(v, col.unit if col.unit != '1' else '')}")
        else:
            parts.append(f"{c} = {v}")
    if row.get("note"):
        parts.append(f"note: {row['note']}")
    conf = row.get("confidence", tbl.confidence)
    parts.append(f"confidence: {conf}")
    return "; ".join(parts)


@calculator(
    id="material_lookup",
    title="Look up all tabulated properties of any material (metal, filament, plastic, glass, wood)",
    description="Universal text lookup over every materials table: returns every column of the matching row(s) "
                "with units (null = n/a). Accepts row keys such as al_6061_t6, petg_bambu_basic, nylon_66, "
                "glass_soda_lime or a wood species key such as douglas_fir_coast (both moisture rows returned).",
    inputs=[Input("material", "text", "row key of any materials table (e.g. al_7075_t6, pla_bambu_basic, "
                                      "oak_white)", aliases=("name", "key"))],
    outputs=[Output("table", "text", "id of the table the material was found in"),
             Output("summary", "text", "all columns of the row(s) with units, row note and row confidence")],
    formula=["summary = all columns of row(<table>, material)"],
    assumptions=["values as tabulated; see each table's notes for basis and conditions"],
    citations=[ASM_AL, ASM_SS, ASM_TI, SHIG_A20, CALL_B, CALL_POLY, BAMBU, POLYMAKER, SCHOTT, EN572, ISOLA, WOOD],
    confidence="medium",
    tags=["material", "properties", "lookup", "datasheet", "all properties", "table", "wood", "plastic", "metal"],
    golden=[
        Golden({"material": "al_6061_t6"}, {"table": "materials.metals"},
               source="hand: row key al_6061_t6 => table = materials.metals", kind="hand"),
        Golden({"material": "Douglas fir coast"}, {"table": "materials.wood_clear"},
               source="hand: species key douglas_fir_coast => table = materials.wood_clear", kind="hand"),
        Golden({"material": "pc_bambu"}, {"table": "materials.fdm_filaments"},
               source="hand: row key pc_bambu => table = materials.fdm_filaments", kind="hand"),
        Golden({"material": "kryptonite"}, raises="InputError", source="unknown material refused", kind="hand"),
    ],
)
def material_lookup(material):
    key = _norm(material)
    if key in MATERIALS:
        tname = MATERIALS[key][0]
        tbl = get_table(f"materials.{tname}")
        row = get_row(tbl.id, {"material": key})
        conf = row.get("confidence", tbl.confidence)
        warns = [f"row confidence is {conf.upper()}: treat the values as estimates"] if conf == "low" else []
        return {"table": tbl.id, "summary": _summary(tbl, row, {"material"}), "_warnings": warns}
    if key in WOOD_SPECIES:
        tbl = get_table("materials.wood_clear")
        parts = []
        for m in ("green", "12%"):
            row = get_row(tbl.id, {"species": key, "moisture": m})
            parts.append(f"[{m}] " + _summary(tbl, row, {"species", "moisture"}))
        return {"table": tbl.id, "summary": " | ".join(parts)}
    import difflib
    keys = list(MATERIALS) + list(WOOD_SPECIES)
    close = difflib.get_close_matches(key, keys, n=4, cutoff=0.4)
    raise InputError(f"no materials table has a row {material!r}",
                     fix=(f"did you mean {', '.join(close)}? " if close else "")
                     + "tables: " + ", ".join(f"materials.{t}" for t in CROSS_TABLES) + ", materials.wood_clear; "
                     "use action 'table' to list rows", field="material")
