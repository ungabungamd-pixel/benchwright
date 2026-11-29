"""Private helpers for the materials domain: cross-table material lookup and shared citations.

The material CHOICE lists are built at import time by reading this domain's own JSON files (verified rows only),
so the schema can show an enum; the VALUES are always read through get_table() inside the calculator, which
attaches the row citations to the result.
"""
from __future__ import annotations

import json
import os
import re

from engcalc.core import InputError, TableError, convert, get_table

_TABLE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tables")

# tables that share the single key column "material" (wood has its own calculators)
CROSS_TABLES = ("metals", "fdm_filaments", "polymers_bulk", "nonmetals")


def _read(name: str) -> dict:
    with open(os.path.join(_TABLE_DIR, name + ".json"), encoding="utf-8") as f:
        return json.load(f)


def _verified_rows(name: str) -> list[dict]:
    d = _read(name)
    default = d.get("confidence", "high")
    return [r for r in d["rows"] if r.get("confidence", default) != "unverified"]


def material_index() -> dict[str, tuple[str, str]]:
    """{row key: (table name, display name)} over CROSS_TABLES (verified rows only)."""
    out: dict[str, tuple[str, str]] = {}
    for t in CROSS_TABLES:
        for r in _verified_rows(t):
            out[r["material"]] = (t, r.get("name", r["material"]))
    return out


MATERIALS = material_index()
MATERIAL_CHOICES = {k: f"{v[1]} [materials.{v[0]}]" for k, v in MATERIALS.items()}


def wood_species() -> dict[str, str]:
    """{species key: display name} of materials.wood_clear (verified rows only), in file order."""
    out: dict[str, str] = {}
    for r in _verified_rows("wood_clear"):
        out.setdefault(r["species"], f"{r['name']} ({r['group']})")
    return out


WOOD_SPECIES = wood_species()

# generic property -> {table: (column, column unit)}; values are returned in the CANONICAL unit below
_PROPS = {
    "density": ("kg/m^3", {"metals": "density", "fdm_filaments": "density", "nonmetals": "density",
                           "polymers_bulk": "sg_min"}),
    "youngs_modulus": ("GPa", {"metals": "youngs_modulus", "fdm_filaments": "tensile_modulus_xy",
                               "nonmetals": "youngs_modulus", "polymers_bulk": "modulus_min"}),
    "strength": ("MPa", {"metals": "yield_strength", "fdm_filaments": "tensile_strength_xy",
                         "polymers_bulk": "ts_min"}),
    "cte": ("1/K", {"metals": "cte", "nonmetals": "cte"}),
    "poisson": ("1", {"metals": "poisson", "nonmetals": "poisson"}),
    "thermal_conductivity": ("W/(m*K)", {"metals": "thermal_conductivity", "nonmetals": "thermal_conductivity"}),
    "specific_heat": ("J/(kg*K)", {"metals": "specific_heat", "nonmetals": "specific_heat"}),
}
_NOTES = {
    ("polymers_bulk", "density"): "density taken as specific gravity x 1000 kg/m^3 (low end of the tabulated "
                                  "SG range)",
    ("polymers_bulk", "youngs_modulus"): "modulus is the LOW end of the tabulated range",
    ("polymers_bulk", "strength"): "strength is the LOW end of the tabulated tensile-strength range",
    ("fdm_filaments", "youngs_modulus"): "modulus of X-Y printed specimens (Z direction is lower)",
    ("fdm_filaments", "strength"): "strength is the X-Y printed tensile strength; across layers (Z) it is lower "
                                   "- see filament_properties",
    ("metals", "strength"): "strength is the tensile YIELD strength",
}


def _norm(s: str) -> str:
    return re.sub(r"[\s\-]+", "_", str(s).strip().lower())


def _has_prop(table: str, row: dict, prop: str) -> bool:
    col = _PROPS[prop][1].get(table)
    return col is not None and row.get(col) is not None


def materials_with(required: list[str], any_of: tuple[str, ...] = ()) -> dict[str, str]:
    """Choice dict (like MATERIAL_CHOICES) of the verified materials whose table row has a non-null value for
    every property in `required` and, if `any_of` is given, for at least one of those."""
    out: dict[str, str] = {}
    for t in CROSS_TABLES:
        for r in _verified_rows(t):
            if all(_has_prop(t, r, p) for p in required) and (not any_of or any(_has_prop(t, r, p)
                                                                              for p in any_of)):
                out[r["material"]] = MATERIAL_CHOICES[r["material"]]
    return out


def _laminate_warnings(key: str, row: dict, prop: str, value: float) -> list[str]:
    """Direction / basis warnings for materials.nonmetals rows (glass is isotropic, FR-4 is not)."""
    out: list[str] = []
    aniso = row.get("cte_z") is not None
    if prop == "cte":
        if aniso:
            above = row.get("cte_z_above_tg")
            tg = f" ({row['tg']:g} degC)" if row.get("tg") is not None else ""
            out.append(f"{key}: ANISOTROPIC laminate - cte {value * 1e6:g} ppm/K is the IN-PLANE (x) value below Tg"
                       f"{tg}; through the thickness (z: board thickness growth, via-barrel "
                       f"strain) the CTE is {row['cte_z']:g} ppm/K below Tg"
                       + (f" and {above:g} ppm/K above Tg" if above is not None else "")
                       + f" - pass cte explicitly (e.g. '{row['cte_z']:g} ppm/K') for the thickness direction")
        elif row.get("cte_note"):
            out.append(f"{key}: tabulated CTE is the {row['cte_note']}")
    elif prop in ("youngs_modulus", "poisson") and aniso:
        out.append(f"{key}: {prop.replace('_', ' ')} is the in-plane length (warp) direction value of an "
                   "anisotropic laminate (cross direction is lower; see glass_and_pcb_laminate_properties)")
    return out


def table_of(material: str) -> str:
    key = _norm(material)
    if key not in MATERIALS:
        raise InputError(f"unknown material {material!r}",
                         fix="use a row key of materials.metals, materials.fdm_filaments, materials.polymers_bulk "
                             "or materials.nonmetals (e.g. al_6061_t6, steel_1018_cd, pla_bambu_basic)")
    return MATERIALS[key][0]


def material_props(material: str, needed: list[str], *, fix: str | None = None,
                   field: str = "material") -> tuple[dict[str, float], list[str]]:
    """Generic properties of a tabulated material in canonical units (see _PROPS) and warnings.

    Raises InputError with a fix-it message when the material's table has no such property (e.g. CTE of a
    3D-printing filament) or the value is null for that row. `fix` replaces the default fix text (use it in
    calculators that have no explicit-value input for the property)."""
    key = _norm(material)
    tname = table_of(key)
    tbl = get_table(f"materials.{tname}")
    vals: dict[str, float] = {}
    warns: list[str] = []
    for p in needed:
        unit, cols = _PROPS[p]
        col = cols.get(tname)
        pname = p.replace("_", " ")
        if col is None:
            raise InputError(f"materials.{tname} has no {pname} data for {key!r}",
                             fix=fix or f"pass the {pname} explicitly instead of material", field=field)
        try:
            v = tbl.value(col, {"material": key})
        except TableError as e:
            raise InputError(f"{pname} of {key!r} is not available in materials.{tname} ({e.message})",
                             fix=fix or f"pass the {pname} explicitly instead of material",
                             field=field) from None
        col_unit = tbl.columns[col].unit
        if tname == "polymers_bulk" and p == "density":
            v = v * 1000.0          # specific gravity -> kg/m^3 (water ~ 1000 kg/m^3)
        else:
            v = convert(v, col_unit, unit)
        vals[p] = v
        n = _NOTES.get((tname, p))
        if n:
            warns.append(f"{key}: {n}")
        if tname == "nonmetals":
            row = next(r for r in tbl.rows if _norm(r["material"]) == key)
            warns.extend(_laminate_warnings(key, row, p, v))
    return vals, warns


CALLISTER9 = ("W. D. Callister Jr., D. G. Rethwisch, Materials Science and Engineering: An Introduction, 9th ed., "
              "John Wiley & Sons (2014)")
SHIGLEY10 = ("R. G. Budynas, J. K. Nisbett, Shigley's Mechanical Engineering Design, 10th ed., McGraw-Hill (2015)")
GERE8 = "J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013)"
SERWAY9 = "R. A. Serway, J. W. Jewett, Physics for Scientists and Engineers, 9th ed., Cengage Learning (2014)"
INCROPERA7 = ("F. P. Incropera, D. P. DeWitt, T. L. Bergman, A. S. Lavine, Fundamentals of Heat and Mass Transfer, "
              "7th ed., John Wiley & Sons (2011)")
ASHBY4 = "M. F. Ashby, Materials Selection in Mechanical Design, 4th ed., Butterworth-Heinemann (2011)"
WOODHB = ("D. E. Kretschmann, Mechanical Properties of Wood, Ch. 5 in: Wood Handbook - Wood as an Engineering "
          "Material, General Technical Report FPL-GTR-190, USDA Forest Service, Forest Products Laboratory (2010)")
WOODHB_URL = "https://research.fs.usda.gov/download/treesearch/37427.pdf"


def get_row(table_id: str, where: dict) -> dict:
    """The raw row (column units, None = not available) matching `where`, recording its citations.

    Table.row() refuses rows with null cells, so this looks the row up through Table.lookup() on the row's
    non-null columns (which validates the key, hides unverified rows and attaches the citations) and then
    returns the raw dict."""
    tbl = get_table(table_id)
    want = {k: _norm(v) for k, v in where.items()}
    row = None
    for r in tbl.rows:
        if r.get("confidence", tbl.confidence) == "unverified":
            continue
        if all(k in r and _norm(r[k]) == v for k, v in want.items()):
            row = r
            break
    if row is None:
        tbl.lookup(where, None, None)          # raises the table's own not-found error with the row list
        raise InputError(f"{table_id}: no row matches {where}")
    cols = [c for c in tbl.columns if c not in tbl.key and row.get(c) is not None]
    tbl.lookup({k: row[k] for k in tbl.key}, None, cols)
    return row
