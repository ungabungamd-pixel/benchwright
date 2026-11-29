"""Harness-facing tool for weak local LLMs: TWO functions with tight JSON schemas.

    calc_search(query, domain=None) -> top matching calculators (id, one-line description, inputs with units,
                                       ranges and examples, outputs with units, input rules) and lookup tables
    calc_run(id, inputs)            -> outputs with units, formula, assumptions, citations, confidence, warnings

Register tool_schemas() with the LLM runtime (OpenAI / Ollama / llama.cpp 'tools' format) and route every tool
call through dispatch(name, arguments) - or dispatch_json() for a JSON-in / JSON-out subprocess. Nothing here
raises. A failure comes back as

    {"ok": false, "error": {"code": "<one of ERROR_CODES>", "message": "...", "fix": "...", ...}, "next": "..."}

and the extra error fields say exactly how to repair the call: accepted_units (wrong / missing / unknown unit),
valid_range (out of range), allowed + did_you_mean (bad choice, unknown input, unknown id), missing +
expected_inputs (missing input), rule (cross-input constraint).

Lookup tables are reachable through the same two functions: calc_search lists matching tables with ids
'table:<domain>.<name>', and calc_run('table:<domain>.<name>', {<key column>: ..., <axis>: '350 K'}) returns the
cited row (interpolated along the axis where the table allows it; never extrapolated).

The model never does arithmetic: every number it reports must come from a calc_run result.
"""
from __future__ import annotations

import ast
import difflib
import json
import re
import traceback
from typing import Any

from .core import units as _U
from .core.calculator import Calculator, Input, _norm_choice
from .core.citations import CONFIDENCE_MEANING, weakest
from .core.context import run_context
from .core.dims import TEMPERATURE
from .core.errors import (CalculationError, DimensionError, EngCalcError, NotFoundError, RangeError,
                          TableError, UnitError)
from .core.search import BM25, query_groups, tokenize
from .core.tables import Table, _norm_key
from .core.units import Unit, convert_to, fmt_number, fmt_quantity, parse_unit

__all__ = ["calc_search", "calc_run", "dispatch", "dispatch_json", "tool_schemas", "TOOL_NAMES", "ERROR_CODES",
           "accepted_units"]

TOOL_NAMES = ("calc_search", "calc_run")
TABLE_PREFIX = "table:"
DEFAULT_LIMIT = 5
MAX_LIMIT = 10
_MAX_CHOICES_SHOWN = 15
_MAX_DESC = 110
_TABLE_COVERAGE = 0.99
_ID_PATTERN = r"^(table:)?[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$"

# Every error code a weak model can receive, with the action that repairs it. Keep in sync with README.md.
ERROR_CODES: dict[str, str] = {
    "BAD_REQUEST": "the call is malformed (arguments not a JSON object, 'query' or 'id' missing, wrong types); "
                   "read 'fix' and call again with the shape shown in 'example_call'",
    "UNKNOWN_TOOL": "the tool name is not calc_search or calc_run",
    "UNKNOWN_DOMAIN": "the domain filter is not a known domain; use one of 'allowed' or leave domain out",
    "UNKNOWN_ID": "no calculator or table has this id; use one of 'did_you_mean' or call calc_search first",
    "MISSING_INPUT": "required inputs were not given; ask the user for the inputs in 'missing' (never invent them)",
    "UNKNOWN_INPUT": "an input name is not valid for this calculator; rename it as shown in 'did_you_mean'",
    "DUPLICATE_INPUT": "the same input was given twice (by name and by alias); keep one",
    "MISSING_UNIT": "a dimensional input was given as a bare number; add the unit the USER gave "
                    "(see 'accepted_units'); never guess a unit",
    "WRONG_UNIT": "the unit measures the wrong quantity (e.g. kg where a force is needed); use one of "
                  "'accepted_units'",
    "UNKNOWN_UNIT": "the unit spelling is not recognised; use one of 'did_you_mean' or 'accepted_units'",
    "BAD_VALUE": "the value cannot be read (thousands commas, words, wrong type); write it like 'example'",
    "BAD_CHOICE": "the value is not one of the allowed options; use one of 'did_you_mean' or 'allowed'",
    "UNVERIFIED_EXCLUDED": "the chosen table row is UNVERIFIED and excluded from results; choose another option",
    "OUT_OF_RANGE": "an input is outside the range where the method is valid ('valid_range'); check the value "
                    "and unit with the user; do not move it into range yourself",
    "OUTSIDE_VALIDITY": "the calculator refused this combination of inputs (outside the method's validity); "
                        "read 'fix'; tell the user if no valid input exists",
    "RESULT_OUT_OF_RANGE": "the result falls outside the calculator's validity range; the method does not apply",
    "CONSTRAINT_VIOLATED": "a rule across inputs is broken (see 'rule', e.g. 'exactly 2 of v, i, r, p')",
    "TABLE_LOOKUP_FAILED": "the table has no row for these key values / axis value; see 'fix'",
    "CALCULATION_FAILED": "the formula failed numerically for these inputs (division by zero, overflow)",
    "INTERNAL_ERROR": "a bug in engcalc; tell the user; do NOT compute the answer yourself",
}
_DEFAULT_FIX = {
    "MISSING_UNIT": "write the value as a string with the unit the user gave, e.g. '12 mm'",
    "WRONG_UNIT": "use a unit from accepted_units",
    "UNKNOWN_UNIT": "use a unit from accepted_units (units are case-sensitive)",
    "BAD_VALUE": "write one number followed by its unit, e.g. '12 mm'",
    "OUT_OF_RANGE": "check the value and its unit with the user",
    "OUTSIDE_VALIDITY": "check the inputs; if they are right, this method does not apply - tell the user",
    "RESULT_OUT_OF_RANGE": "the inputs lead outside the validity of this calculator; tell the user",
    "CALCULATION_FAILED": "check the inputs and their units",
    "TABLE_LOOKUP_FAILED": "use key values and an axis value the table contains",
    "UNVERIFIED_EXCLUDED": "choose a verified option from 'allowed'",
    "INTERNAL_ERROR": "tell the user the calculator failed; do not compute the answer yourself",
}
_NEXT_FIX = ("Repair ONLY what error.fix says and call calc_run again with the same id. Use the user's own numbers "
             "and units; never invent an input. If you cannot repair it, tell the user what is missing.")
_NEXT_RUN = ("Report every output with its unit, name the citation, and repeat every warning. Do not round, "
             "convert or recompute the numbers yourself.")
_NEXT_SEARCH = ("Pick the result that answers the question, then call calc_run with its id and inputs written as "
                "'value unit' strings, e.g. {\"thickness\": \"12 mm\"}. Use only numbers the user gave; ask for "
                "missing ones.")


# ================================================================================================
# Registry, small helpers
# ================================================================================================
def _reg(registry: Any) -> Any:
    if registry is not None:
        return registry
    from .core.registry import default_registry
    return default_registry()


def _short(text: str, n: int = _MAX_DESC) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n - 3].rstrip() + "..."


def _err(code: str, message: str, *, fix: str | None = None, **extra: Any) -> dict[str, Any]:
    e: dict[str, Any] = {"code": code, "message": message, "fix": fix or _DEFAULT_FIX.get(code) or ERROR_CODES[code]}
    for k, v in extra.items():
        if v is not None and v != [] and v != {}:
            e[k] = v
    return e


def _fail(error: dict[str, Any], *, tool: str, next_hint: str | None = None, **extra: Any) -> dict[str, Any]:
    out: dict[str, Any] = {"ok": False, "tool": tool, "error": error}
    for k, v in extra.items():
        if v is not None:
            out[k] = v
    out["next"] = next_hint or (_NEXT_FIX if tool == "calc_run" else
                                "Fix the call as error.fix says and call again.")
    return out


def _parse_jsonish(text: str) -> Any:
    """JSON, or a Python-literal dict (single quotes, True/None) as small models often emit. Never evaluates code:
    ast.literal_eval only accepts literals."""
    s = text.strip()
    if len(s) > 200_000:
        raise ValueError("the text is too long (over 200000 characters)")
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", s)
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        pass
    try:
        return ast.literal_eval(s)
    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
        raise ValueError(f"cannot read {_short(s, 80)!r} as a JSON object") from None


def _domains(reg: Any) -> list[str]:
    return sorted(reg.domains)


# ================================================================================================
# Units accepted for an input (machine-readable hint for WRONG_UNIT / MISSING_UNIT / UNKNOWN_UNIT)
# ================================================================================================
_COMMON_PREFIXES = {"m": ("m", "c", "k", "u"), "Pa": ("k", "M", "G"), "N": ("k", "m"), "J": ("k", "M", "m"),
                    "W": ("m", "k", "M"), "A": ("m", "u", "k"), "V": ("m", "k", "u"), "Hz": ("k", "M", "G"),
                    "ohm": ("m", "k", "M"), "F": ("p", "n", "u", "m"), "H": ("n", "u", "m"), "s": ("m", "u", "n"),
                    "C": ("m", "u"), "T": ("m", "u"), "Wb": ("m", "u"), "S": ("m", "u"), "L": ("m",),
                    "bit": ("k", "M", "G"), "B": ("k", "M", "G", "Ki", "Mi", "Gi")}


def _same_dim_units(dim: Any, *, temp_ok: tuple = (None,)) -> list[str]:
    out: list[str] = []
    for ud in _U._UNITS.values():
        if ud.dim == dim and ud.canonical not in out and ud.temp in temp_ok:
            out.append(ud.canonical)
    return out


def accepted_units(unit: str | Unit, limit: int = 20) -> dict[str, Any]:
    """Units an input declared in `unit` accepts: {'units': [...], 'note': '...'} (declared unit first)."""
    tu = parse_unit(unit)
    if tu.level is not None:
        lv = tu.level
        if lv.is_ratio:
            return {"units": ["dB"], "note": "a ratio / gain in dB, e.g. '3 dB'"}
        levels = [n for n, x in _U._LEVELS.items() if n == x.name and not x.is_ratio and x.ref_dim == lv.ref_dim]
        lin = _same_dim_units(lv.ref_dim)
        units = list(dict.fromkeys([lv.name] + levels + lin))[:limit]
        return {"units": units, "note": f"a level such as '20 {lv.name}', or a linear value in {lv.ref_unit} "
                                        "(converted to the level)"}
    if tu.dim.dimensionless:
        units = list(dict.fromkeys(["1"] + _same_dim_units(tu.dim)))[:limit]
        return {"units": units, "note": "a plain number is accepted (e.g. 0.25); '%' and 'ppm' are converted "
                                        "('25 %' = 0.25)"}
    if tu.dim == TEMPERATURE and tu.temp in ("abs", "neutral") and len(tu.components) <= 1:
        return {"units": ["degC", "degF", "K", "degR"],
                "note": "an ABSOLUTE temperature, e.g. '25 degC', '77 degF', '298.15 K'"}
    if tu.dim == TEMPERATURE:
        return {"units": ["K", "delta_degC", "delta_degF", "delta_K", "delta_degR"],
                "note": "a temperature DIFFERENCE, e.g. '10 K' or '18 delta_degF' (a rise of 10 degC = '10 K')"}
    same = _same_dim_units(tu.dim)
    units = [tu.text]
    si = _U.si_unit_text(tu.dim)
    if si in _U._UNITS or si == "rad/s":
        units.append(si)
    pref = next((u for u in same if _U._UNITS[u].prefixable and _U._UNITS[u].factor == 1.0), None)
    if pref:   # the common SI multiples first: mm, km, kN, MPa ...
        for p in _COMMON_PREFIXES.get(pref, ("m", "k")):
            try:
                if parse_unit(p + pref).dim == tu.dim:
                    units.append(p + pref)
            except EngCalcError:
                continue
    units += same
    for alias, full in _U._defs.COMPOUND_ALIASES.items():
        try:
            if parse_unit(full).dim == tu.dim:
                units.append(alias)
        except EngCalcError:
            continue
    units = list(dict.fromkeys(units))[:limit]
    compound = any(ch in tu.text for ch in "/*^()")
    return {"units": units, "note": f"any {tu.quantity} unit is converted; SI prefixes (n, u, m, c, k, M, G) work "
                                    "on SI units" + (f"; compound units like '{tu.text}' are fine" if compound
                                                     else "")}


# ================================================================================================
# Input / output specs shown to the model
# ================================================================================================
def _range_text(inp: Input) -> str | None:
    b = inp._bounds
    unit = inp.unit if inp.kind == "quantity" else ""
    parts = []
    for key, sym in (("min", ">="), ("gt", ">"), ("max", "<="), ("lt", "<")):
        if key in b:
            parts.append(f"{sym} {fmt_quantity(b[key], unit) if unit else fmt_number(b[key])}")
    return " and ".join(parts) or None


def _valid_range(inp: Input) -> dict[str, Any]:
    d: dict[str, Any] = {k: v for k, v in inp._bounds.items() if k in ("min", "max", "gt", "lt")}
    if inp.kind == "quantity":
        d["unit"] = inp.unit
    txt = _range_text(inp)
    if txt:
        d["text"] = txt
    if inp.range_note:
        d["note"] = inp.range_note
    return d


def _choices_of(inp: Input, reg: Any) -> list[str]:
    if inp.table:
        try:
            return reg.table(inp.table).choices()
        except EngCalcError:
            return []
    return list(inp._choices)


def _fmt_default(inp: Input, d: Any) -> Any:
    if isinstance(d, (list, tuple)):
        return [_fmt_default(inp, x) for x in d]
    if inp.kind == "quantity" and isinstance(d, (int, float)) and not isinstance(d, bool):
        return fmt_quantity(float(d), inp.unit) if inp.unit != "1" else d
    return d


def _input_spec(calc: Calculator, inp: Input, reg: Any, *, full_choices: bool = False) -> dict[str, Any]:
    d: dict[str, Any] = {"name": inp.name}
    if inp.kind == "quantity":
        d["unit"] = inp.unit
        d["quantity"] = inp._unit.quantity
    elif inp.kind == "int":
        d["type"] = "integer"
    elif inp.kind == "choice":
        d["type"] = "choice"
        ch = _choices_of(inp, reg)
        if full_choices or len(ch) <= _MAX_CHOICES_SHOWN:
            d["choices"] = ch
        else:
            d["choices"] = ch[:_MAX_CHOICES_SHOWN]
            d["more_choices"] = len(ch) - _MAX_CHOICES_SHOWN
    elif inp.kind == "bool":
        d["type"] = "true/false"
    else:
        d["type"] = "text"
    if inp.many:
        d["list"] = True
    if inp.required:
        d["required"] = True
    elif inp.optional:
        d["optional"] = True
    else:
        d["default"] = _fmt_default(inp, inp.default)
    rng = _range_text(inp)
    if rng:
        d["range"] = rng
    ex = calc._example_for(inp)
    if ex:
        d["example"] = ex
    if inp.description:
        d["description"] = _short(inp.description, 80)
    return d


def _calc_entry(calc: Calculator, reg: Any) -> dict[str, Any]:
    d: dict[str, Any] = {
        "id": calc.id,
        "description": calc.title,
        "domain": calc.domain,
        "confidence": calc.confidence,
        "inputs": [_input_spec(calc, i, reg) for i in calc.inputs],
        "outputs": [o.name + (f" [{o.unit}]" if o._unit is not None else "") for o in calc.outputs],
    }
    if calc.constraints:
        d["rules"] = [c.text for c in calc.constraints]
    return d


# ================================================================================================
# Tables as tool targets
# ================================================================================================
def _table_rows(tbl: Table) -> list[dict]:
    return tbl._visible(False)


def _table_inputs(tbl: Table, *, full_choices: bool = False) -> list[dict[str, Any]]:
    rows = _table_rows(tbl)
    specs: list[dict[str, Any]] = []
    for k in tbl.key:
        vals = list(dict.fromkeys(str(r[k]) for r in rows))
        d: dict[str, Any] = {"name": k, "type": "choice", "required": True}
        if full_choices or len(vals) <= _MAX_CHOICES_SHOWN:
            d["choices"] = vals
        else:
            d["choices"] = vals[:_MAX_CHOICES_SHOWN]
            d["more_choices"] = len(vals) - _MAX_CHOICES_SHOWN
        d["description"] = _short(tbl.columns[k].description, 90)
        specs.append(d)
    if tbl.axis:
        col = tbl.columns[tbl.axis]
        xs = [r[tbl.axis] for r in rows if r.get(tbl.axis) is not None]
        groups: dict[tuple, int] = {}
        for r in rows:
            kk = tuple(_norm_key(r[k]) for k in tbl.key)
            groups[kk] = groups.get(kk, 0) + 1
        d = {"name": tbl.axis, "unit": col.unit, "quantity": col._unit.quantity if col._unit else "number"}
        if any(n > 1 for n in groups.values()):
            d["required"] = True
        else:
            d["optional"] = True
        if xs:
            d["range"] = (f"{fmt_number(min(xs))} .. {fmt_quantity(max(xs), col.unit)} (table range; "
                          + ("interpolated" if tbl.interpolation != "none" else "tabulated values only")
                          + ", never extrapolated)")
            d["example"] = fmt_quantity(xs[0], col.unit)
        d["description"] = _short(col.description, 90)
        specs.append(d)
    return specs


def _table_entry(tbl: Table) -> dict[str, Any]:
    outs = [c.name + (f" [{c.unit}]" if c.type in ("number", "int") else "")
            for c in tbl.columns.values() if c.name not in tbl.key and c.name != tbl.axis]
    return {"id": TABLE_PREFIX + tbl.id, "kind": "table", "description": tbl.title, "domain": tbl.domain,
            "confidence": tbl.confidence, "inputs": _table_inputs(tbl), "outputs": outs}


def _table_index(reg: Any) -> BM25:
    cached = getattr(reg, "_tool_table_index", None)
    if cached is not None and cached[0] == len(reg.tables):
        return cached[1]
    docs = {}
    for tid, t in reg.tables.items():
        toks = tokenize(tid.replace(".", " ")) * 3 + tokenize(t.title) * 3 + tokenize(t.description)
        toks += tokenize(" ".join(f"{c.name} {c.description}" for c in t.columns.values()))
        if len(t.key) == 1:
            toks += tokenize(" ".join(t.choices()))
        docs[tid] = toks or ["_"]
    ix = BM25(docs)
    try:
        reg._tool_table_index = (len(reg.tables), ix)
    except AttributeError:
        pass
    return ix


def _search_tables(reg: Any, query: str, domain: str | None, limit: int = 3) -> list[dict[str, Any]]:
    if not reg.tables:
        return []
    from .core.registry import _unit_words, strip_quantities
    ix = _table_index(reg)
    units = _unit_words()
    groups = []
    for g in query_groups(strip_quantities(query)):
        if not any(ix.df.get(t, 0) for t in g):
            if g[0].isdigit() or g[0] in units:
                continue
            if len(g[0]) >= 4:
                g = g + sorted(w for w in ix.df if w.startswith(g[0]))[:5]
        groups.append(g)
    keys = [tid for tid, t in reg.tables.items() if domain is None or t.domain == domain]
    # tables are an add-on to the calculator results: show them only when EVERY topic word of the query matches
    hits = [h for h in ix.search(groups, keys) if h.coverage >= _TABLE_COVERAGE]
    return [_table_entry(reg.tables[h.key]) for h in hits[:limit]]


# ================================================================================================
# calc_search
# ================================================================================================
def calc_search(query: Any = None, domain: Any = None, *, limit: Any = DEFAULT_LIMIT,
                registry: Any = None) -> dict[str, Any]:
    """Top calculators (and lookup tables) for a plain-words task description. Never raises."""
    try:
        reg = _reg(registry)
        if isinstance(query, (list, tuple)) and all(isinstance(q, str) for q in query):
            query = " ".join(query)
        if not isinstance(query, str) or not query.strip():
            return _fail(_err("BAD_REQUEST", "calc_search needs 'query': a short description of the task in plain "
                                             "words",
                              fix="call calc_search with e.g. {\"query\": \"pcb trace width for 2 A\"}",
                              example_call={"query": "pcb trace width for 2 A"}),
                         tool="calc_search")
        query = query.strip()[:500]
        dom = _norm_domain(domain, reg)
        if isinstance(dom, dict):
            return dom
        try:
            n = int(limit) if not isinstance(limit, bool) else DEFAULT_LIMIT
        except (TypeError, ValueError):
            n = DEFAULT_LIMIT
        n = max(1, min(n, MAX_LIMIT))
        r = reg.search(query, domain=dom, limit=n)
        results = []
        for h in r["results"]:
            try:
                results.append(_calc_entry(reg.get(h["id"]), reg))
            except Exception:     # one unrenderable entry must not hide the others
                results.append({"id": h["id"], "description": h.get("title", ""), "domain": h.get("domain"),
                                "inputs": h.get("inputs"), "outputs": h.get("outputs")})
        tables = _search_tables(reg, query, dom)
        match = "strong" if tables else r["match"]
        out: dict[str, Any] = {"ok": True, "tool": "calc_search", "query": query, "match": match,
                               "results": results}
        if dom:
            out["domain"] = dom
        if tables:
            out["tables"] = tables
        if tables and r["match"] != "strong":
            out["note"] = ("calculators match only weakly, but the lookup table(s) in 'tables' match well: call "
                           "calc_run with the table id and its key values")
        elif r.get("note"):
            out["note"] = r["note"]
        out["next"] = _NEXT_SEARCH if (results or tables) else (
            "Nothing in the library covers this. Tell the user it is not covered; do NOT compute it yourself.")
        return out
    except Exception as e:  # the tool must never crash the harness
        return _internal("calc_search", e)


def _norm_domain(domain: Any, reg: Any) -> str | None | dict:
    if domain is None or (isinstance(domain, str) and domain.strip().lower() in ("", "all", "any", "none", "*")):
        return None
    allowed = _domains(reg)
    if isinstance(domain, str):
        d = re.sub(r"[\s\-/]+", "_", domain.strip().lower())
        if d in reg.domains:
            return d
        close = difflib.get_close_matches(d, allowed, n=3, cutoff=0.4)
        starts = [a for a in allowed if a.startswith(d) or d.startswith(a.split("_")[0])]
        sugg = list(dict.fromkeys(starts + close))[:3]
    else:
        sugg = []
    return _fail(_err("UNKNOWN_DOMAIN", f"unknown domain {domain!r}",
                      fix="leave 'domain' out to search everything, or use one of 'allowed'",
                      allowed=allowed, did_you_mean=sugg), tool="calc_search")


# ================================================================================================
# calc_run
# ================================================================================================
_INPUT_KEYS = ("inputs", "input", "args", "arguments", "params", "parameters", "values", "variables", "data")
_ID_KEYS = ("id", "calculator", "calculator_id", "calc_id", "calc", "tool_id", "name", "table", "table_id")


def _normalize_inputs(raw: Any) -> tuple[dict[str, Any] | None, list[str], str | None]:
    """Turn what a small model sends into {name: value}. Returns (inputs, notes, error message)."""
    notes: list[str] = []
    if raw is None:
        return {}, notes, None
    if isinstance(raw, str):
        if not raw.strip():
            return {}, notes, None
        try:
            raw = _parse_jsonish(raw)
            notes.append("'inputs' was a string; it was read as a JSON object")
        except ValueError:
            return None, notes, "'inputs' must be a JSON object such as {\"thickness\": \"12 mm\"}"
    if isinstance(raw, (list, tuple)):
        conv: dict[str, Any] = {}
        for item in raw:
            if isinstance(item, dict) and "name" in item and ("value" in item or "val" in item):
                v = item.get("value", item.get("val"))
                u = item.get("unit")
                conv[str(item["name"])] = f"{v} {u}" if u not in (None, "") and not isinstance(v, (list, dict)) else v
            elif isinstance(item, dict) and len(item) == 1:
                conv.update(item)
            elif isinstance(item, str) and ("=" in item or ":" in item):
                k, _, v = item.partition("=") if "=" in item else item.partition(":")
                conv[k.strip()] = v.strip()
            else:
                return None, notes, ("'inputs' must be an object mapping input names to values, e.g. "
                                     "{\"thickness\": \"12 mm\"}")
        notes.append("'inputs' was a list; it was read as {name: value}")
        raw = conv
    if not isinstance(raw, dict):
        return None, notes, ("'inputs' must be an object mapping input names to values, e.g. "
                             "{\"thickness\": \"12 mm\"}")
    out: dict[str, Any] = {}
    for k, v in raw.items():
        key = str(k).strip()
        if isinstance(v, dict) and "value" in v and set(v) <= {"value", "unit", "units"}:
            u = v.get("unit", v.get("units"))
            val = v["value"]
            v = f"{val} {u}".strip() if u not in (None, "") and isinstance(val, (int, float, str)) \
                and not isinstance(val, bool) else val
        elif isinstance(v, str):
            v = v.strip()
        out[key] = v
    return out, notes, None


def _resolve_id(raw_id: Any, reg: Any) -> tuple[str, Any] | dict:
    """('calc', Calculator) | ('table', Table) | error result."""
    if not isinstance(raw_id, str) or not raw_id.strip():
        return _fail(_err("BAD_REQUEST", "calc_run needs 'id': the calculator id returned by calc_search",
                          fix="call calc_search first, then calc_run with {\"id\": \"<id from the results>\", "
                              "\"inputs\": {...}}",
                          example_call={"id": "thermal.plane_wall_conduction",
                                        "inputs": {"k": "1.7 W/(m*K)", "area": "0.6 m^2", "thickness": "150 mm",
                                                   "delta_t": "250 K"}}), tool="calc_run")
    s = raw_id.strip().strip("`'\" ")
    if s.lower().startswith("engcalc."):
        s = s[len("engcalc."):]
    is_table = s.lower().startswith(TABLE_PREFIX)
    if is_table:
        s = s[len(TABLE_PREFIX):].strip()
    cands = list(dict.fromkeys([s, s.lower(), re.sub(r"[\s\-]+", "_", s.lower())]))
    if not is_table:
        for c in cands:
            if c in reg.calculators:
                return "calc", reg.calculators[c]
        for c in cands:   # a bare calculator name without its domain prefix
            short = [x for x in reg.calculators.values() if x.name == c]
            if len(short) == 1:
                return "calc", short[0]
    for c in cands:
        if c in reg.tables:
            return "table", reg.tables[c]
    pool = list(reg.calculators) + [TABLE_PREFIX + t for t in reg.tables]
    close = difflib.get_close_matches(cands[-1], pool, n=3, cutoff=0.6)
    hits = [h["id"] for h in reg.search(s.replace(".", " ").replace("_", " "), limit=3)["results"]]
    sugg = list(dict.fromkeys(close + hits))[:5]
    return _fail(_err("UNKNOWN_ID", f"no calculator or table has id {raw_id!r}",
                      fix=("use one of did_you_mean if it fits the task, otherwise " if sugg else "")
                      + "call calc_search with a description of the task to get a valid id",
                      did_you_mean=sugg), tool="calc_run")


def calc_run(id: Any = None, inputs: Any = None, *, output_units: Any = None,
             registry: Any = None) -> dict[str, Any]:
    """Run one calculator (or a 'table:<id>' lookup) with inputs as 'value unit' strings. Never raises."""
    try:
        reg = _reg(registry)
        rid = _resolve_id(id, reg)
        if isinstance(rid, dict):
            return rid
        kind, target = rid
        given, notes, problem = _normalize_inputs(inputs)
        if problem is not None:
            spec = (_table_inputs(target, full_choices=False) if kind == "table"
                    else [_input_spec(target, i, reg) for i in target.inputs])
            return _fail(_err("BAD_REQUEST", problem, fix="send inputs as an object: {\"<input name>\": \"<value> "
                                                          "<unit>\", ...}"),
                         tool="calc_run", id=_target_id(kind, target), expected_inputs=spec)
        if kind == "table":
            return _run_table(target, given, notes, reg)
        return _run_calc(target, given, notes, output_units, reg)
    except Exception as e:
        return _internal("calc_run", e)


def _target_id(kind: str, target: Any) -> str:
    return (TABLE_PREFIX + target.id) if kind == "table" else target.id


# ------------------------------------------------------------------------------------------------ calculators
def _resolve_name(calc: Calculator, key: str) -> str | None:
    imap = calc.input_map
    if key in imap:
        return key
    alias = {a: i.name for i in calc.inputs for a in i.aliases}
    lower = {i.name.lower(): i.name for i in calc.inputs}
    return alias.get(key) or lower.get(key.lower()) or alias.get(key.lower())


def _run_calc(calc: Calculator, given: dict[str, Any], notes: list[str], output_units: Any,
              reg: Any) -> dict[str, Any]:
    if output_units is not None and not isinstance(output_units, dict):
        output_units = None
        notes.append("'output_units' was ignored: it must be an object such as {\"width\": \"mm\"}")
    try:
        res = calc.run(given, policy="strict", output_units=output_units or None, registry=reg)
    except EngCalcError as e:
        return _calc_error(calc, given, e, reg)
    warnings = list(res.get("warnings", [])) + notes
    outputs = {k: {kk: vv for kk, vv in o.items() if kk in ("value", "unit", "text", "description")}
               for k, o in res["outputs"].items()}
    used: dict[str, Any] = {}
    for k, echo in res["inputs"].items():
        if echo.get("omitted"):
            continue
        d = {kk: vv for kk, vv in echo.items() if kk in ("given", "value", "unit")}
        if echo.get("default_used"):
            d["default"] = True
        used[k] = d
    out: dict[str, Any] = {
        "ok": True, "tool": "calc_run", "id": calc.id, "title": calc.title,
        "outputs": outputs,
        "inputs_used": used,
        "formula": res["formula"],
        "assumptions": res["assumptions"],
        "citations": res["citations"],
        "confidence": res["confidence"],
        "confidence_meaning": CONFIDENCE_MEANING[res["confidence"]],
    }
    if res.get("accuracy"):
        out["accuracy"] = res["accuracy"]
    if res.get("tables_used"):
        out["tables_used"] = [{"table": t["table"], "where": t.get("where", {}), "method": t["method"],
                               "confidence": t.get("confidence"), "citations": t["citations"]}
                              for t in res["tables_used"]]
    out["warnings"] = list(dict.fromkeys(warnings))
    out["summary"] = _summary(calc.id, calc.title, outputs, out["citations"], out["warnings"])
    out["next"] = _NEXT_RUN
    return out


def _summary(rid: str, title: str, outputs: dict, citations: list[str], warnings: list[str]) -> str:
    parts = [f"{rid} ({title}): " + "; ".join(f"{k} = {o['text']}" for k, o in outputs.items()) + "."]
    if citations:
        parts.append("Source: " + " | ".join(citations[:3]) + ("" if len(citations) <= 3 else " | ..."))
    for w in warnings:
        parts.append("WARNING: " + w)
    return " ".join(parts)


def _expected(calc: Calculator, reg: Any) -> list[dict[str, Any]]:
    return [_input_spec(calc, i, reg) for i in calc.inputs]


def _given_text(v: Any) -> Any:
    return v if isinstance(v, (str, int, float, bool)) or v is None else json.dumps(v, default=str)[:200]


def _violates(calc: Calculator, inp: Input, raw: Any) -> tuple[bool, Any]:
    """Does the given raw value break the input's DECLARED bounds? (value in the declared unit, or None)"""
    items = raw if inp.many and isinstance(raw, (list, tuple)) else [raw]
    for x in items:
        try:
            if inp.kind == "quantity":
                v = convert_to(x, inp._unit, policy="strict", name=inp.name).value
            elif inp.kind == "int":
                v = float(x)
            else:
                return False, None
        except (EngCalcError, TypeError, ValueError):
            continue
        if calc._range_problem(inp, v):
            return True, v
    return False, None


def _did_you_mean_from(text: str | None) -> list[str]:
    if not text:
        return []
    m = re.search(r"did you mean (.*?)\?", text)
    return re.findall(r"'([^']+)'", m.group(1)) if m else []


def _calc_error(calc: Calculator, given: dict[str, Any], e: EngCalcError, reg: Any) -> dict[str, Any]:
    msg, fix = e.message, e.fix
    field = e.field
    index = None
    if field:
        m = re.fullmatch(r"(.+)\[(\d+)\]", field)      # an item of a list input: 'levels[2]'
        if m and m.group(1) in calc.input_map:
            field, index = m.group(1), int(m.group(2))
    inp = calc.input_map.get(field) if field else None
    raw = None
    if inp is not None:
        for k, v in given.items():
            if _resolve_name(calc, k) == inp.name:
                raw = v
                break
        if index is not None and isinstance(raw, (list, tuple)) and index < len(raw):
            raw = raw[index]
    common = {"tool": "calc_run", "id": calc.id}
    rules = [c.text for c in calc.constraints] or None
    if field in calc.output_map and msg.startswith(f"output {field}: cannot express"):
        a = accepted_units(calc.output_map[field]._unit) if calc.output_map[field]._unit is not None else {}
        return _fail(_err("WRONG_UNIT", msg, fix=fix or "use one of accepted_units for this output", output=field,
                          accepted_units=a.get("units")), **common)

    def unit_help(i: Input | None) -> dict[str, Any]:
        if i is None or i.kind != "quantity":
            return {}
        a = accepted_units(i._unit)
        return {"input": i.name + (f"[{index}]" if index is not None else ""), "given": _given_text(raw),
                "expected_quantity": i._unit.quantity,
                "declared_unit": i.unit, "accepted_units": a["units"], "units_note": a["note"],
                "example": calc._example_for(i)}

    if isinstance(e, NotFoundError):
        return _fail(_err("UNKNOWN_ID", msg, fix=fix), **common)
    if isinstance(e, TableError):
        return _fail(_err("TABLE_LOOKUP_FAILED", msg, fix=fix, input=field), **common)
    if isinstance(e, CalculationError):
        return _fail(_err("CALCULATION_FAILED", msg, fix=fix), **common)
    if isinstance(e, DimensionError):
        return _fail(_err("WRONG_UNIT", msg, fix=fix, **unit_help(inp)), **common)
    if isinstance(e, UnitError):
        if re.search(r"unknown unit|is not accepted|unsupported character|cannot parse unit|logarithmic level", msg):
            return _fail(_err("UNKNOWN_UNIT", msg, fix=fix, did_you_mean=_did_you_mean_from(fix),
                              **unit_help(inp)), **common)
        uh = unit_help(inp)
        return _fail(_err("BAD_VALUE", msg, fix=fix, **uh) if uh else _err("BAD_VALUE", msg, fix=fix, input=field),
                     **common)
    if isinstance(e, RangeError):
        if field and field in calc.output_map and (inp is None or "result " in msg):
            return _fail(_err("RESULT_OUT_OF_RANGE", msg, fix=fix, output=field), **common)
        if inp is not None:
            bad, v = _violates(calc, inp, raw)
            if bad or "below absolute zero" in msg:
                vr = _valid_range(inp)
                if "below absolute zero" in msg and not vr.get("text"):
                    vr = {"text": "at or above absolute zero (0 K, -273.15 degC, -459.67 degF)"}
                return _fail(_err("OUT_OF_RANGE", msg, fix=fix, input=inp.name, given=_given_text(raw),
                                  given_in_declared_unit=v, valid_range=vr), **common)
            return _fail(_err("OUTSIDE_VALIDITY", msg, fix=fix, input=inp.name, given=_given_text(raw)), **common)
        return _fail(_err("OUTSIDE_VALIDITY", msg, fix=fix), **common)
    # InputError (not RangeError)
    if "has no unit" in msg:
        return _fail(_err("MISSING_UNIT", msg, fix=("add the unit the user gave to the number; never guess it. "
                                                    + (f"Example format: '{calc._example_for(inp)}'"
                                                       if inp is not None else "")).strip(),
                          **unit_help(inp)), **common)
    if "missing required input" in msg:
        provided = {_resolve_name(calc, k) for k, v in given.items() if v is not None}
        missing = [i.name for i in calc.inputs if i.required and i.name not in provided]
        return _fail(_err("MISSING_INPUT", msg, fix=fix, missing=missing), **common,
                     expected_inputs=_expected(calc, reg), rules=rules,
                     next_hint="Ask the user for the missing values (never invent them), then call calc_run again "
                               "with ALL inputs.")
    if "unknown input" in msg:
        names = [i.name for i in calc.inputs]
        unknown = [k for k in given if _resolve_name(calc, k) is None]
        dym = {}
        for k in unknown:
            c = difflib.get_close_matches(k.lower(), names, n=1, cutoff=0.5)
            if not c:
                c = [n for n in names if n in k.lower() or k.lower() in n][:1]
            if c:
                dym[k] = c[0]
        return _fail(_err("UNKNOWN_INPUT", msg, fix="rename the inputs as shown in did_you_mean; valid inputs: "
                                                     + ", ".join(names),
                          unknown=unknown, did_you_mean=dym, valid_inputs=names), **common,
                     expected_inputs=_expected(calc, reg), rules=rules)
    if "given twice" in msg:
        return _fail(_err("DUPLICATE_INPUT", msg, fix="give each input once, under its name", input=field), **common)
    if "UNVERIFIED" in msg:
        allowed = _choices_of(inp, reg) if inp is not None else []
        return _fail(_err("UNVERIFIED_EXCLUDED", msg, fix="choose a verified option from 'allowed', or tell the user "
                                                           "this item has no verified data",
                          input=field, given=_given_text(raw), allowed=allowed), **common)
    if "is not an allowed value" in msg and inp is not None:
        allowed = _choices_of(inp, reg)
        norm = {_norm_choice(a): a for a in allowed}
        dym = [norm[c] for c in difflib.get_close_matches(_norm_choice(str(raw)), list(norm), n=3, cutoff=0.5)] \
            if raw is not None else []
        if not dym and raw is not None:
            r0 = _norm_choice(str(raw))
            dym = [a for a in allowed if r0 and (r0 in _norm_choice(a))][:3]
        return _fail(_err("BAD_CHOICE", msg, fix=("use exactly one of 'allowed'" + (" (did you mean "
                                                  + " or ".join(repr(x) for x in dym) + "?)" if dym else "")),
                          input=inp.name, given=_given_text(raw), allowed=allowed, did_you_mean=dym), **common)
    if "constraint violated" in msg:
        m = re.search(r"constraint violated: (.*?)(?: \(got .*)?$", msg)
        return _fail(_err("CONSTRAINT_VIOLATED", msg, fix=fix, rule=m.group(1) if m else None), **common,
                     rules=rules, expected_inputs=_expected(calc, reg))
    if inp is not None and inp.kind == "quantity" and re.search(r"temperature DIFFERENCE|absolute level|dB ratio|"
                                                                r"linear value|cannot be expressed", msg):
        return _fail(_err("WRONG_UNIT", msg, fix=fix, **unit_help(inp)), **common)
    if inp is not None:
        spec = _input_spec(calc, inp, reg)
        return _fail(_err("BAD_VALUE", msg, fix=fix, input=inp.name, given=_given_text(raw),
                          example=spec.get("example"), expected=spec), **common)
    return _fail(_err("BAD_VALUE", msg, fix=fix), **common, expected_inputs=_expected(calc, reg), rules=rules)


# ------------------------------------------------------------------------------------------------ tables
def _run_table(tbl: Table, given: dict[str, Any], notes: list[str], reg: Any) -> dict[str, Any]:
    tid = TABLE_PREFIX + tbl.id
    common = {"tool": "calc_run", "id": tid}
    names = list(tbl.key) + ([tbl.axis] if tbl.axis else [])
    lower = {n.lower(): n for n in names}
    where: dict[str, Any] = {}
    at_raw: Any = None
    unknown = []
    for k, v in given.items():
        n = k if k in names else lower.get(k.lower())
        if n is None:
            unknown.append(k)
        elif n == tbl.axis:
            at_raw = v
        else:
            where[n] = v
    spec = _table_inputs(tbl)
    if unknown:
        dym = {k: c[0] for k in unknown for c in [difflib.get_close_matches(k.lower(), names, n=1, cutoff=0.5)] if c}
        return _fail(_err("UNKNOWN_INPUT", f"{tid}: unknown input(s) {', '.join(repr(k) for k in unknown)}",
                          fix="valid inputs: " + ", ".join(names), unknown=unknown, did_you_mean=dym,
                          valid_inputs=names), **common, expected_inputs=spec)
    missing = [k for k in tbl.key if where.get(k) in (None, "")]
    if missing:
        return _fail(_err("MISSING_INPUT", f"{tid}: missing key value(s) {', '.join(missing)}",
                          fix="give " + ", ".join(missing) + " (one of the listed choices)", missing=missing),
                     **common, expected_inputs=_table_inputs(tbl, full_choices=True))
    # key values: check against the visible rows so the model gets 'allowed'
    rows = _table_rows(tbl)
    for k, v in where.items():
        vals = list(dict.fromkeys(str(r[k]) for r in rows))
        if _norm_key(v) not in {_norm_key(x) for x in vals}:
            hidden = any(_norm_key(r[k]) == _norm_key(v) for r in tbl.rows)
            norm = {_norm_key(x): x for x in vals}
            dym = [norm[c] for c in difflib.get_close_matches(_norm_key(v), list(norm), n=3, cutoff=0.5)]
            code = "UNVERIFIED_EXCLUDED" if hidden else "BAD_CHOICE"
            msg = (f"{tid}: {k} = {v!r} exists but is UNVERIFIED and excluded" if hidden
                   else f"{tid}: no row with {k} = {v!r}")
            return _fail(_err(code, msg, fix="use exactly one of 'allowed'", input=k, given=_given_text(v),
                              allowed=vals, did_you_mean=dym), **common)
        rows = [r for r in rows if _norm_key(r[k]) == _norm_key(v)]
    at_val = None
    if tbl.axis and at_raw is not None:
        col = tbl.columns[tbl.axis]
        try:
            at_val = convert_to(at_raw, col._unit, policy="strict", name=tbl.axis).value
        except EngCalcError as e:
            a = accepted_units(col._unit) if col._unit is not None else {"units": [col.unit], "note": ""}
            code = ("MISSING_UNIT" if "has no unit" in e.message else "WRONG_UNIT" if isinstance(e, DimensionError)
                    else "UNKNOWN_UNIT" if isinstance(e, UnitError) and "unknown unit" in e.message else "BAD_VALUE")
            return _fail(_err(code, e.message, fix=e.fix, input=tbl.axis, given=_given_text(at_raw),
                              declared_unit=col.unit, accepted_units=a["units"], units_note=a["note"],
                              did_you_mean=_did_you_mean_from(e.fix)), **common)
        xs = [r[tbl.axis] for r in rows if r.get(tbl.axis) is not None]
        if xs and not (min(xs) - 1e-12 <= at_val <= max(xs) + 1e-12):
            return _fail(_err("OUT_OF_RANGE", f"{tid}: {tbl.axis} = {fmt_quantity(at_val, col.unit)} is outside the "
                                              f"table range {fmt_number(min(xs))} .. {fmt_quantity(max(xs), col.unit)}"
                                              "; extrapolation is not allowed",
                              fix=f"use a {tbl.axis} inside valid_range, or tell the user the table does not cover it",
                              input=tbl.axis, given=_given_text(at_raw), given_in_declared_unit=at_val,
                              valid_range={"min": min(xs), "max": max(xs), "unit": col.unit,
                                           "text": f">= {fmt_quantity(min(xs), col.unit)} and <= "
                                                   f"{fmt_quantity(max(xs), col.unit)}"}), **common)
    elif tbl.axis and len(rows) > 1:
        return _fail(_err("MISSING_INPUT", f"{tid}: several rows match; give the axis value {tbl.axis!r}",
                          fix=f"give {tbl.axis} with its unit, e.g. '{spec[-1].get('example', '')}'",
                          missing=[tbl.axis]), **common, expected_inputs=spec)
    cols = [c for c in tbl.columns if c not in tbl.key and c != tbl.axis]
    values: dict[str, Any] = {}
    unavailable: list[str] = []
    cits: list[str] = []
    confs: list[str] = []
    method = "exact"
    first_error: EngCalcError | None = None
    with run_context(reg):
        for c in cols:
            try:
                r = tbl.lookup(where, at_val, [c])
            except TableError as e:
                if ("not available" in e.message or "cannot be interpolated" in e.message
                        or "must not be interpolated" in e.message):
                    unavailable.append(c)
                    continue
                first_error = first_error or e
                break
            values[c] = r["values"][c]["value"]
            method = r["method"]
            confs.append(r["confidence"])
            cits.extend(x for x in r["citations"] if x not in cits)
    if first_error is not None or not values:
        e = first_error
        return _fail(_err("TABLE_LOOKUP_FAILED", e.message if e else f"{tid}: no values available for {where}",
                          fix=e.fix if e else "choose another row"), **common)
    res = {"method": method, "citations": cits, "confidence": weakest(confs)}
    outputs: dict[str, dict] = {}
    for c, val in values.items():
        col = tbl.columns[c]
        if col.type in ("number", "int") and isinstance(val, (int, float)) and not isinstance(val, bool):
            outputs[c] = {"value": val, "unit": col.unit, "text": fmt_quantity(float(val), col.unit),
                          "description": col.description}
        else:
            outputs[c] = {"value": val, "text": str(val), "description": col.description}
    warnings = list(notes)
    if unavailable:
        warnings.append("not available in the table for this row: " + ", ".join(unavailable))
    conf = res["confidence"]
    if conf == "low":
        warnings.insert(0, "LOW-confidence table values (typical / rule-of-thumb data); treat them as estimates")
    used = {k: {"given": _given_text(v)} for k, v in where.items()}
    if at_val is not None:
        used[tbl.axis] = {"given": _given_text(at_raw), "value": at_val, "unit": tbl.columns[tbl.axis].unit}
    out: dict[str, Any] = {
        "ok": True, "tool": "calc_run", "id": tid, "title": tbl.title, "outputs": outputs, "inputs_used": used,
        "formula": [f"table lookup: {res['method']}"],
        "assumptions": (([f"valid range: {tbl.valid_range}"] if tbl.valid_range else [])
                        + [str(n) for n in (tbl.notes if isinstance(tbl.notes, list) else [tbl.notes])][:6])
        or ["values as tabulated in the cited source"],
        "citations": res["citations"], "confidence": conf, "confidence_meaning": CONFIDENCE_MEANING[conf],
        "warnings": list(dict.fromkeys(warnings)),
    }
    out["summary"] = _summary(tid, tbl.title, outputs, out["citations"], out["warnings"])
    out["next"] = _NEXT_RUN
    return out


# ================================================================================================
# Internal errors, dispatch, schemas
# ================================================================================================
def _internal(tool: str, e: BaseException) -> dict[str, Any]:
    return _fail(_err("INTERNAL_ERROR", f"{type(e).__name__}: {e}",
                      trace=traceback.format_exc(limit=4)), tool=tool,
                 next_hint="Tell the user the engineering calculator failed; do NOT compute the answer yourself.")


_SEARCH_NAMES = {"calc_search", "calcsearch", "search", "search_calculators", "find", "find_calculator",
                 "calculator_search", "engcalc_search", "lookup"}
_RUN_NAMES = {"calc_run", "calcrun", "run", "run_calculator", "calculate", "calculator_run", "engcalc_run",
              "execute", "compute", "calc"}


def _tool_name(name: Any) -> str | None:
    if not isinstance(name, str):
        return None
    n = name.strip().lower()
    for pre in ("functions.", "engcalc.", "tools.", "tool."):
        if n.startswith(pre):
            n = n[len(pre):]
    n = n.replace("-", "_").replace(" ", "_")
    if n in _SEARCH_NAMES:
        return "calc_search"
    if n in _RUN_NAMES:
        return "calc_run"
    return None


def dispatch(name: Any, arguments: Any = None, *, registry: Any = None) -> dict[str, Any]:
    """Route one tool call from the LLM runtime. `arguments` may be a dict or a JSON string (as OpenAI-style
    runtimes deliver it). Also accepts dispatch({"name": ..., "arguments": ...}) as one object. Never raises."""
    try:
        if isinstance(name, dict) and arguments is None:
            call = name
            if "function" in call and isinstance(call["function"], dict):
                call = call["function"]
            name, arguments = call.get("name"), call.get("arguments", call.get("parameters"))
        if isinstance(name, str) and arguments is None and name.strip().startswith("{"):
            try:
                call = _parse_jsonish(name)
                if isinstance(call, dict) and "name" in call:
                    return dispatch(call, registry=registry)
            except ValueError:
                pass
        tool = _tool_name(name)
        if isinstance(arguments, str):
            if arguments.strip():
                try:
                    arguments = _parse_jsonish(arguments)
                except ValueError as e:
                    return _fail(_err("BAD_REQUEST", f"the arguments are not valid JSON: {e}",
                                      fix="send the arguments as a JSON object, e.g. {\"query\": \"beam deflection\"}"
                                          if tool != "calc_run" else
                                          "send the arguments as a JSON object, e.g. {\"id\": \"...\", \"inputs\": "
                                          "{\"length\": \"2 m\"}}"),
                                 tool=tool or "unknown")
            else:
                arguments = {}
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            return _fail(_err("BAD_REQUEST", f"the arguments must be a JSON object, got {type(arguments).__name__}",
                              fix="send e.g. {\"query\": \"...\"} to calc_search or {\"id\": \"...\", \"inputs\": "
                                  "{...}} to calc_run"), tool=tool or "unknown")
        args = {str(k).strip().lower(): v for k, v in arguments.items()}
        if tool is None:
            # no or unknown tool name: infer from the arguments
            if name in (None, "") and any(k in args for k in _ID_KEYS[:5]):
                tool = "calc_run"
            elif name in (None, "") and any(k in args for k in ("query", "q", "text", "question")):
                tool = "calc_search"
            else:
                return _fail(_err("UNKNOWN_TOOL", f"unknown tool {name!r}",
                                  fix="call calc_search (find a calculator) or calc_run (run it)",
                                  allowed=list(TOOL_NAMES)), tool="unknown")
        if tool == "calc_search":
            return _dispatch_search(args, registry)
        return _dispatch_run(args, registry)
    except Exception as e:
        return _internal(str(name) if isinstance(name, str) else "unknown", e)


def _dispatch_search(args: dict[str, Any], registry: Any) -> dict[str, Any]:
    q = None
    for k in ("query", "q", "text", "question", "search", "task", "description", "keywords"):
        if k in args:
            q = args.pop(k)
            break
    domain = args.pop("domain", None)
    limit = args.pop("limit", DEFAULT_LIMIT)
    res = calc_search(q, domain, limit=limit, registry=registry)
    if args and res.get("ok"):
        res.setdefault("warnings", []).append("ignored unknown argument(s): " + ", ".join(sorted(args)))
    return res


def _dispatch_run(args: dict[str, Any], registry: Any) -> dict[str, Any]:
    rid = None
    for k in _ID_KEYS:
        if k in args and (k in _ID_KEYS[:5] or isinstance(args[k], str)):
            rid = args.pop(k)
            break
    inputs = None
    found_inputs = False
    for k in _INPUT_KEYS:
        if k in args:
            inputs = args.pop(k)
            found_inputs = True
            break
    output_units = args.pop("output_units", None)
    flattened = False
    if not found_inputs and args:
        if rid is None and any(k in args for k in ("query", "q", "question")):
            return _fail(_err("BAD_REQUEST", "calc_run needs an 'id'; it got a search query",
                              fix="call calc_search with the query first, then calc_run with an id from its results"),
                         tool="calc_run")
        inputs, args, flattened = dict(args), {}, True
    res = calc_run(rid, inputs, output_units=output_units, registry=registry)
    if res.get("ok") and (flattened or args):
        if flattened:
            res["warnings"].append("inputs were given at the top level; next time put them inside 'inputs'")
        if args:
            res["warnings"].append("ignored unknown argument(s): " + ", ".join(sorted(args)))
        res["summary"] = _summary(res["id"], res["title"], res["outputs"], res["citations"], res["warnings"])
    return res


def dispatch_json(name: Any, arguments: Any = None, *, registry: Any = None) -> str:
    """dispatch() with an ASCII JSON string result (for subprocess / stdio harnesses)."""
    return json.dumps(dispatch(name, arguments, registry=registry), ensure_ascii=True, default=str)


def tool_schemas(registry: Any = None) -> list[dict[str, Any]]:
    """The two tool definitions (OpenAI / Ollama 'tools' list format) with tight JSON schemas."""
    reg = _reg(registry)
    domains = _domains(reg)
    value_schema = {"anyOf": [{"type": "string"}, {"type": "number"}, {"type": "boolean"},
                              {"type": "array", "items": {"anyOf": [{"type": "string"}, {"type": "number"}]}}]}
    return [
        {"type": "function", "function": {
            "name": "calc_search",
            "description": (
                "Find engineering calculators and lookup tables for a task (mechanics, machine elements, materials, "
                "fatigue, vibration, thermal, fluids, circuits, PCB, motors/batteries, manufacturing/3D printing, "
                "acoustics, optics/cameras, units/math, engineering economics). Returns ids, one-line descriptions "
                "and every input with its unit, valid range and an example. Always search before calc_run. If "
                "'match' is 'none' or 'weak', tell the user the library may not cover the question."),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "minLength": 2, "maxLength": 200,
                              "description": "the task in a few plain words, e.g. 'bolt torque for M8 preload' or "
                                             "'pcb trace width for 2 A'"},
                    "domain": {"type": "string", "enum": domains,
                               "description": "optional: restrict the search to one domain"},
                },
                "required": ["query"],
                "additionalProperties": False,
            }}},
        {"type": "function", "function": {
            "name": "calc_run",
            "description": (
                "Run one calculator (or a 'table:...' lookup) found by calc_search. NEVER do arithmetic yourself. "
                "Give every input as a string WITH its unit, e.g. '12 mm', '3.5 kN', '25 degC' (temperature "
                "difference: '10 K'); plain numbers only for ratios/counts. Report each output with its unit, the "
                "citation and every warning. If ok is false, read error.code and error.fix (accepted_units, "
                "valid_range, allowed, missing) and call again; never invent missing values."),
            "parameters": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "pattern": _ID_PATTERN,
                           "description": "the id from calc_search, e.g. 'thermal.plane_wall_conduction' or "
                                          "'table:thermal.solids'"},
                    "inputs": {"type": "object", "additionalProperties": value_schema,
                               "description": "input name -> value with unit as a string, e.g. {\"thickness\": "
                                              "\"150 mm\", \"delta_t\": \"250 K\"}; lists as JSON arrays"},
                },
                "required": ["id", "inputs"],
                "additionalProperties": False,
            }}},
    ]

