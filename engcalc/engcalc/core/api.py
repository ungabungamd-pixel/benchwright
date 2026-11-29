"""The ONE tool a local LLM calls: handle(request) -> dict. It never raises; errors come back as data with a
fix-it hint so the model can retry. The model must never do arithmetic: it searches, runs and reports.

    handle({"action": "search", "query": "pcb trace width for current"})
    handle({"action": "run", "id": "thermal.plane_wall_conduction",
            "inputs": {"k": "1.7 W/(m*K)", "area": "0.6 m^2", "thickness": "150 mm", "delta_t": "250 K"}})
    handle({"action": "convert", "value": "3.5 kN", "to": "lbf"})
    handle({"action": "table", "id": "thermal.solids_300k", "where": {"material": "copper_pure"}})

tool_schema() returns the function-calling definition to register with the LLM runtime.
"""
from __future__ import annotations

import json
import traceback
from typing import Any

from .constants import CONSTANTS, get_constant
from .errors import EngCalcError, InputError, NotFoundError
from .units import convert_to, fmt_quantity, known_units, parse_unit, si_unit_text, unit_citations

__all__ = ["handle", "handle_json", "tool_schema", "ACTIONS"]

ACTIONS: dict[str, str] = {
    "search": "find calculators for a task: {query, domain?, limit?}",
    "describe": "full specification of one calculator (inputs, units, ranges, formula, citations): {id}",
    "run": "run a calculator: {id, inputs: {name: 'value unit'}, output_units?: {output: unit}}",
    "convert": "convert a quantity: {value: '3.5 kN', to: 'lbf'}",
    "tables": "list lookup tables: {domain?}",
    "table": "show a table, look up a row, or interpolate: {id, where?: {key: value}, at?: 'axis value', columns?}",
    "constants": "physical constants with citations: {name?}",
    "domains": "list calculator domains",
    "units": "check how a unit is read, or list all units: {unit?}",
    "help": "this help",
}
_ACTION_ALIASES = {
    "find": "search", "lookup_calculator": "search", "query": "search",
    "info": "describe", "spec": "describe", "schema": "describe", "show": "describe",
    "calc": "run", "call": "run", "calculate": "run", "compute": "run", "execute": "run", "evaluate": "run",
    "conv": "convert", "unit_convert": "convert", "conversion": "convert",
    "list_tables": "tables", "lookup": "table", "table_lookup": "table", "interpolate": "table",
    "constant": "constants", "const": "constants", "list": "domains", "list_domains": "domains",
    "unit": "units",
}
_KEY_ALIASES = {
    "tool": "id", "calculator": "id", "calculator_id": "id", "calc": "id", "calc_id": "id", "table_id": "id",
    "args": "inputs", "arguments": "inputs", "params": "inputs", "parameters": "inputs", "values": "inputs",
    "input": "inputs",
    "q": "query", "text": "query", "question": "query", "search": "query",
    "out_units": "output_units", "output_unit": "output_units",
    "from_unit": "from", "to_unit": "to", "target": "to", "target_unit": "to",
    "quantity": "value", "column": "columns",
}


def _coerce(request: Any) -> dict[str, Any]:
    if isinstance(request, str):
        s = request.strip()
        try:
            request = json.loads(s)
        except json.JSONDecodeError:
            return {"action": "search", "query": s}
    if not isinstance(request, dict):
        raise InputError("the request must be a JSON object such as {\"action\": \"search\", \"query\": \"...\"}")
    req: dict[str, Any] = {}
    for k, v in request.items():
        kk = str(k).strip().lower()
        req[_KEY_ALIASES.get(kk, kk)] = v
    act = req.get("action")
    if isinstance(act, str):
        a = act.strip().lower()
        req["action"] = _ACTION_ALIASES.get(a, a)
    elif act is None:
        if "inputs" in req and "id" in req:
            req["action"] = "run"
        elif "query" in req:
            req["action"] = "search"
        elif "value" in req and "to" in req:
            req["action"] = "convert"
        elif "id" in req:
            req["action"] = "describe"
        else:
            req["action"] = "help"
    for k in ("inputs", "output_units", "where"):
        if isinstance(req.get(k), str):
            try:
                req[k] = json.loads(req[k])
            except json.JSONDecodeError:
                raise InputError(f"'{k}' must be an object, e.g. {{\"thickness\": \"12 mm\"}}", field=k) from None
    if isinstance(req.get("columns"), str):
        req["columns"] = [req["columns"]]
    return req


def _registry(registry: Any) -> Any:
    if registry is not None:
        return registry
    from .registry import default_registry
    return default_registry()


def _bool(v: Any) -> bool:
    return v is True or (isinstance(v, str) and v.strip().lower() in ("true", "yes", "1"))


def handle(request: Any, *, registry: Any = None) -> dict[str, Any]:
    """Dispatch one tool call. Never raises."""
    action = None
    req: dict[str, Any] = {}
    try:
        req = _coerce(request)
        action = req["action"]
        reg = _registry(registry)
        if action == "help":
            return {"ok": True, "action": "help", "actions": ACTIONS,
                    "rules": ["never do arithmetic yourself: run a calculator or convert",
                              "give every quantity as a string WITH its unit, e.g. '12 mm', '3.5 kN', '25 degC'",
                              "temperature differences: '10 K' or '10 delta_degC'",
                              "report outputs with units, plus the citations and every warning",
                              "if search returns match 'none' or 'weak', say the library may not cover it"]}
        if action == "search":
            out = reg.search(str(req.get("query", "")), domain=req.get("domain"), limit=req.get("limit", 8),
                             include_unverified=_bool(req.get("include_unverified")))
            return {"ok": True, "action": "search", **out,
                    "next": "call action 'run' with an id and inputs (strings with units); 'describe' shows the "
                            "full input list"}
        if action == "describe":
            calc = reg.get(_need(req, "id"))
            return {"ok": True, "action": "describe", **calc.describe(reg)}
        if action == "run":
            calc = reg.get(_need(req, "id"))
            try:
                res = calc.run(req.get("inputs") or {}, policy=req.get("policy") or "strict",
                               output_units=req.get("output_units"), registry=reg,
                               include_unverified=_bool(req.get("include_unverified")))
            except EngCalcError as e:
                return _error(e, "run", {"id": calc.id, "expected_inputs": [
                    {k: v for k, v in spec.items()
                     if k in ("name", "unit", "required", "example", "choices", "min", "max", "gt", "lt", "default")}
                    for spec in calc.describe(reg)["inputs"]]})
            return {"action": "run", **res}
        if action == "convert":
            return _convert(req)
        if action == "tables":
            dom = req.get("domain")
            return {"ok": True, "action": "tables",
                    "tables": [t.summary() for t in reg.tables.values() if dom is None or t.domain == dom]}
        if action == "table":
            tbl = reg.table(_need(req, "id"))
            if not req.get("where") and req.get("at") is None and not req.get("columns"):
                return {"ok": True, "action": "table", **tbl.describe(
                    include_unverified=_bool(req.get("include_unverified")))}
            from .context import run_context
            with run_context(reg):
                res = tbl.lookup(req.get("where") or {}, req.get("at"), req.get("columns"),
                                 include_unverified=_bool(req.get("include_unverified")))
            return {"ok": True, "action": "table", **res}
        if action == "constants":
            name = req.get("name") or req.get("id")
            if name:
                return {"ok": True, "action": "constants", **get_constant(str(name)).to_dict()}
            return {"ok": True, "action": "constants", "constants": [c.to_dict() for c in CONSTANTS.values()]}
        if action == "domains":
            out = {"ok": True, "action": "domains", "domains": reg.list_domains()}
            if reg.load_errors:
                out["load_errors"] = {k: v.splitlines()[0] for k, v in reg.load_errors.items()}
            return out
        if action == "units":
            u = req.get("unit") or req.get("value") or req.get("id")
            if u:
                pu = parse_unit(str(u))
                d = {"ok": True, "action": "units", "unit": pu.text, "quantity": pu.quantity,
                     "citations": unit_citations(pu)}
                if pu.level is None:
                    d.update(si_factor=pu.factor, si_unit=si_unit_text(pu.dim), dimension=str(pu.dim))
                    if pu.offset:
                        d["si_offset"] = pu.offset
                if pu.notes:
                    d["notes"] = list(pu.notes)
                return d
            return {"ok": True, "action": "units",
                    "units": [{"unit": r["unit"], "aliases": r["aliases"], "quantity": r["quantity"]}
                              for r in known_units()],
                    "prefixes": "SI prefixes (k, M, m, u, n, ...) apply to SI units; binary (Ki, Mi) to bit/B"}
        raise NotFoundError(f"unknown action {action!r}", fix="actions: " + ", ".join(ACTIONS))
    except EngCalcError as e:
        return _error(e, action)
    except Exception as e:  # last-resort guard: the tool must never crash the harness
        return {"ok": False, "action": action, "error": {
            "type": "InternalError", "message": f"{type(e).__name__}: {e}",
            "fix": "this is a bug in engcalc; report it with the request",
            "trace": traceback.format_exc(limit=4)}}


def _need(req: dict, key: str) -> Any:
    v = req.get(key)
    if v in (None, ""):
        raise InputError(f"action '{req.get('action')}' needs '{key}'", field=key,
                         fix="use action 'search' to find ids" if key == "id" else None)
    return v


def _error(e: EngCalcError, action: Any, extra: dict | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {"ok": False, "action": action, "error": e.to_dict()}
    if extra:
        out.update(extra)
    return out


def _convert(req: dict) -> dict[str, Any]:
    value = req.get("value")
    to = _need(req, "to")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        frm = _need(req, "from")
        value = f"{value!r} {frm}"
    elif isinstance(value, str) and req.get("from"):
        value = f"{value} {req['from']}"
    if not isinstance(value, str) or not value.strip():
        raise InputError("convert needs 'value' as a string with a unit, e.g. '3.5 kN'", field="value")
    c = convert_to(value, str(to), policy="strict", name="value")
    from .units import parse_value
    cits = []
    for _, u in parse_value(value):
        if u is not None:
            cits += unit_citations(u)
    cits += unit_citations(str(to))
    seen, uniq = set(), []
    for x in cits:
        k = (x["unit"], x["source"])
        if k not in seen:
            seen.add(k)
            uniq.append(x)
    out = {"ok": True, "action": "convert", "given": c.given, "value": c.value, "unit": parse_unit(str(to)).text,
           "text": fmt_quantity(c.value, parse_unit(str(to)).text, 8), "citations": uniq}
    if c.notes:
        out["warnings"] = c.notes
    return out


def handle_json(text: str, *, registry: Any = None) -> str:
    """JSON in, JSON out (ASCII only), for subprocess / stdio harnesses."""
    return json.dumps(handle(text, registry=registry), ensure_ascii=True, default=str)


def tool_schema() -> dict[str, Any]:
    """Function-calling definition of the single engcalc tool (OpenAI / Ollama 'tools' format)."""
    return {
        "type": "function",
        "function": {
            "name": "engcalc",
            "description": (
                "Engineering calculator library with cited formulas, unit conversion and lookup tables. NEVER do "
                "arithmetic yourself. Step 1: action='search' with a short description of the task. Step 2: "
                "action='run' with the calculator id and inputs as strings WITH units (e.g. '12 mm', '3.5 kN', "
                "'25 degC', '10 K' for a temperature difference). Report the outputs with units, the citations and "
                "every warning. If a run fails, read error.fix and retry. If search returns match 'none' or "
                "'weak', tell the user the library may not cover the question. Other actions: describe, convert, "
                "table, tables, constants, domains, units, help."),
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": list(ACTIONS), "description": "what to do"},
                    "query": {"type": "string", "description": "search: what you need, in plain words"},
                    "domain": {"type": "string", "description": "optional domain filter for search / tables"},
                    "id": {"type": "string", "description": "calculator id from search (run/describe), or a table "
                                                            "id (table)"},
                    "inputs": {"type": "object", "additionalProperties": True,
                               "description": "run: input name -> value with unit as a string, e.g. "
                                              "{\"thickness\": \"12 mm\", \"force\": \"3.5 kN\"}"},
                    "output_units": {"type": "object", "additionalProperties": {"type": "string"},
                                     "description": "run (optional): output name -> unit to report it in"},
                    "value": {"type": "string", "description": "convert: the quantity, e.g. '3.5 kN'"},
                    "to": {"type": "string", "description": "convert: target unit, e.g. 'lbf'"},
                    "where": {"type": "object", "additionalProperties": True,
                              "description": "table: key column values, e.g. {\"material\": \"copper_pure\"}"},
                    "at": {"type": "string", "description": "table: axis value to interpolate at, e.g. '350 K'"},
                    "columns": {"type": "array", "items": {"type": "string"},
                                "description": "table: columns to return"},
                    "name": {"type": "string", "description": "constants: constant name, e.g. 'g0', 'R', 'sigma'"},
                    "unit": {"type": "string", "description": "units: a unit to check, e.g. 'W/(m*K)'"},
                    "limit": {"type": "integer", "description": "search: max results (default 8)"},
                },
                "required": ["action"],
            },
        },
    }
