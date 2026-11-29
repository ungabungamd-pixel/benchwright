"""Lookup tables: JSON data files with per-row citations, exact lookup and (where declared valid) interpolation.

File: engcalc/domains/<domain>/tables/<name>.json, table id "<domain>.<name>". Format (see CONTRIBUTING.md):

{
  "id": "thermal.air_1atm",
  "title": "Air at 1 atm: thermophysical properties",
  "description": "...",
  "confidence": "high",                       # default for rows; a row may override
  "key": ["material"],                        # discrete key columns (exact match), may be []
  "axis": "T",                                # optional numeric column for interpolation
  "interpolation": "linear",                  # "none" | "linear" | "log" (log: linear in ln(y))
  "columns": {"T": {"unit": "K", "description": "..."},
              "k": {"unit": "W/(m*K)", "description": "...", "interp": "linear"},
              "material": {"type": "text", "description": "..."}},
  "sources": {"inc7": {"citation": "Incropera ..., 7th ed., Wiley (2011)", "url": ""}},
  "rows": [{"T": 300, "k": 0.0263, "source": "inc7", "locator": "Table A.4"}, ...],
  "checks": [{"where": {}, "at": "325 K", "column": "k", "expected": 0.02815, "rel_tol": 0.01,
              "source": "..."}]
}

Rules: every row has "source" (a key of "sources") and "locator"; null means "not available"; numbers are in
the column unit; rows with confidence "unverified" are excluded from choices/lookups unless asked for.
Interpolation never extrapolates: out-of-table values are refused with the table range in the message.
"""
from __future__ import annotations

import difflib
import json
import math
import os
import re
from dataclasses import dataclass, field
from typing import Any

from .citations import CONFIDENCE_LEVELS, Citation, confidence_rank, is_ascii, weakest
from .context import current_registry, record_table_use
from .errors import EngCalcError, NotFoundError, RegistrationError, TableError, UnitError
from .units import Unit, convert_to, fmt_number, fmt_quantity, parse_unit

__all__ = ["Table", "Column", "get_table", "load_table_file"]

_ID = re.compile(r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")
_COL = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
_TOP_KEYS = {"id", "title", "description", "confidence", "key", "axis", "interpolation", "columns", "sources",
             "rows", "checks", "notes", "valid_range"}
_ROW_META = {"source", "locator", "confidence", "note", "url", "cell_sources"}
_INTERP = ("none", "linear", "log")


@dataclass
class Column:
    name: str
    type: str                 # number | int | text | bool
    unit: str = "1"
    description: str = ""
    interp: str | None = None
    _unit: Unit | None = field(default=None, repr=False)


def _norm_key(s: Any) -> str:
    return re.sub(r"[\s\-]+", "_", str(s).strip().lower())


class Table:
    def __init__(self, data: dict, *, path: str = "", expected_id: str | None = None):
        self.path = path
        where = f"table {path or data.get('id', '?')}: "
        p: list[str] = []
        if not isinstance(data, dict):
            raise RegistrationError(where + "top level must be a JSON object")
        extra = set(data) - _TOP_KEYS
        if extra:
            p.append(f"unknown top-level keys {sorted(extra)}")
        self.id = data.get("id", "")
        if not isinstance(self.id, str) or not _ID.match(self.id):
            p.append(f"id {self.id!r} must look like 'domain.table_name'")
        if expected_id and self.id != expected_id:
            p.append(f"id {self.id!r} must equal {expected_id!r} (domain folder + file name)")
        self.domain = self.id.split(".")[0] if isinstance(self.id, str) else ""
        self.title = data.get("title", "")
        self.description = data.get("description", "")
        self.notes = data.get("notes", [])
        self.valid_range = data.get("valid_range", "")
        if not self.title or not self.description:
            p.append("title and description are required")
        self.confidence = data.get("confidence")
        if self.confidence not in CONFIDENCE_LEVELS:
            p.append(f"confidence must be one of {CONFIDENCE_LEVELS}")
        key = data.get("key", [])
        if isinstance(key, str):
            key = [key]
        self.key: list[str] = list(key)
        self.axis: str | None = data.get("axis")
        self.interpolation = data.get("interpolation", "none" if not self.axis else "linear")
        if self.interpolation not in _INTERP:
            p.append(f"interpolation must be one of {_INTERP}")

        # columns
        self.columns: dict[str, Column] = {}
        cols = data.get("columns")
        if not isinstance(cols, dict) or not cols:
            p.append("columns must be a non-empty object")
            cols = {}
        for name, spec in cols.items():
            if not _COL.match(name) or name in _ROW_META:
                p.append(f"bad column name {name!r}")
                continue
            if not isinstance(spec, dict):
                p.append(f"column {name!r}: spec must be an object")
                continue
            ctype = spec.get("type", "number")
            if ctype not in ("number", "int", "text", "bool"):
                p.append(f"column {name!r}: type must be number|int|text|bool")
                continue
            col = Column(name, ctype, spec.get("unit", "1"), spec.get("description", ""), spec.get("interp"))
            if not col.description:
                p.append(f"column {name!r}: description is required")
            if ctype in ("number", "int"):
                try:
                    col._unit = parse_unit(col.unit)
                except UnitError as e:
                    p.append(f"column {name!r}: bad unit {col.unit!r}: {e.message}")
            if col.interp is not None and col.interp not in _INTERP:
                p.append(f"column {name!r}: interp must be one of {_INTERP}")
            self.columns[name] = col
        for k in self.key:
            if k not in self.columns:
                p.append(f"key column {k!r} is not a column")
            elif self.columns[k].type not in ("text", "int"):
                p.append(f"key column {k!r} must be text or int")
        if self.axis is not None:
            if self.axis not in self.columns or self.columns[self.axis].type != "number":
                p.append(f"axis {self.axis!r} must be a number column")
            if self.axis in self.key:
                p.append("the axis cannot also be a key column")

        # sources
        self.sources: dict[str, dict] = {}
        srcs = data.get("sources")
        if not isinstance(srcs, dict) or not srcs:
            p.append("sources must be a non-empty object: {key: {citation, url}}")
            srcs = {}
        for sk, sv in srcs.items():
            if not isinstance(sv, dict) or not sv.get("citation"):
                p.append(f"source {sk!r} needs a 'citation'")
                continue
            c = Citation(sv["citation"], "", sv.get("url", ""))
            p.extend(f"source {sk!r}: {x}" for x in c.problems() if "locator" not in x)
            self.sources[sk] = sv

        # rows
        self.rows: list[dict] = []
        rows = data.get("rows")
        if not isinstance(rows, list) or not rows:
            p.append("rows must be a non-empty list")
            rows = []
        seen_keys: set = set()
        for ri, row in enumerate(rows):
            tag = f"row {ri}: "
            if not isinstance(row, dict):
                p.append(tag + "must be an object")
                continue
            unknown = set(row) - set(self.columns) - _ROW_META
            if unknown:
                p.append(tag + f"unknown fields {sorted(unknown)}")
            missing = [c for c in self.columns if c not in row]
            if missing:
                p.append(tag + f"missing columns {missing} (use null for 'not available')")
            if row.get("source") not in self.sources:
                p.append(tag + f"source {row.get('source')!r} is not in sources")
            if not str(row.get("locator", "")).strip():
                p.append(tag + "locator is required (table / page / equation in the source)")
            conf = row.get("confidence", self.confidence)
            if conf not in CONFIDENCE_LEVELS:
                p.append(tag + f"confidence must be one of {CONFIDENCE_LEVELS}")
            for cname, col in self.columns.items():
                v = row.get(cname)
                if v is None:
                    if cname in self.key or cname == self.axis:
                        p.append(tag + f"key/axis column {cname!r} cannot be null")
                    continue
                if col.type == "number" and (isinstance(v, bool) or not isinstance(v, (int, float))
                                             or not math.isfinite(v)):
                    p.append(tag + f"{cname} must be a finite number, got {v!r}")
                elif col.type == "int" and (isinstance(v, bool) or not isinstance(v, int)):
                    p.append(tag + f"{cname} must be an integer, got {v!r}")
                elif col.type == "text" and not isinstance(v, str):
                    p.append(tag + f"{cname} must be text, got {v!r}")
                elif col.type == "bool" and not isinstance(v, bool):
                    p.append(tag + f"{cname} must be true/false, got {v!r}")
            cs = row.get("cell_sources", {})
            if not isinstance(cs, dict):
                p.append(tag + "cell_sources must be an object")
            else:
                for cname, spec in cs.items():
                    if cname not in self.columns:
                        p.append(tag + f"cell_sources names unknown column {cname!r}")
                    elif not isinstance(spec, dict) or spec.get("source") not in self.sources \
                            or not spec.get("locator"):
                        p.append(tag + f"cell_sources[{cname!r}] needs a known source and a locator")
            ident = tuple(_norm_key(row.get(k)) for k in self.key) + \
                ((row.get(self.axis),) if self.axis else ())
            if ident in seen_keys:
                p.append(tag + f"duplicate key {ident}")
            seen_keys.add(ident)
            self.rows.append(row)
        self.checks = data.get("checks", [])
        if not isinstance(self.checks, list):
            p.append("checks must be a list")
            self.checks = []

        # ASCII everywhere
        for s in _strings(data):
            if not is_ascii(s):
                p.append(f"text must be ASCII: {s[:60]!r}")
                break
        if p:
            raise RegistrationError(where + "; ".join(p), fix="see CONTRIBUTING.md (table format)",
                                    details={"table": self.id, "problems": p})

    # ---------------------------------------------------------------------------------------------
    def _conf(self, row: dict) -> str:
        return row.get("confidence", self.confidence)

    def _visible(self, include_unverified: bool) -> list[dict]:
        return [r for r in self.rows if include_unverified or self._conf(r) != "unverified"]

    def citation(self, row: dict, column: str | None = None) -> Citation:
        spec = row
        if column and column in row.get("cell_sources", {}):
            spec = row["cell_sources"][column]
        s = self.sources[spec["source"]]
        return Citation(s["citation"], spec.get("locator", ""), spec.get("url", s.get("url", "")),
                        row.get("note", "") if spec is row else spec.get("note", ""))

    def choices(self, include_unverified: bool = False) -> list[str]:
        """Allowed key strings (single-key tables): unique, in file order."""
        if len(self.key) != 1:
            return []
        out = []
        for r in self._visible(include_unverified):
            k = str(r[self.key[0]])
            if k not in out:
                out.append(k)
        return out

    def _match(self, where: dict, include_unverified: bool) -> list[dict]:
        if not isinstance(where, dict):
            raise TableError(f"{self.id}: 'where' must be an object of key-column values")
        unknown = [k for k in where if k not in self.key]
        if unknown:
            raise TableError(f"{self.id}: {unknown} are not key columns", fix=f"key columns: {self.key}"
                             + (f"; the interpolation axis is {self.axis!r} (pass it as 'at')" if self.axis else ""))
        missing = [k for k in self.key if k not in where]
        if missing:
            raise TableError(f"{self.id}: missing key value(s) for {missing}",
                             fix=self._key_listing(include_unverified))
        rows = self._visible(include_unverified)
        for k, v in where.items():
            nv = _norm_key(v)
            sel = [r for r in rows if _norm_key(r[k]) == nv]
            if not sel:
                options = sorted({str(r[k]) for r in rows})
                hidden = [r for r in self.rows if _norm_key(r[k]) == nv and r not in rows]
                if hidden:
                    raise TableError(f"{self.id}: {k}={v!r} exists but is UNVERIFIED and excluded by default",
                                     fix="choose a verified row, or pass include_unverified=true knowingly")
                close = difflib.get_close_matches(nv, [_norm_key(o) for o in options], n=3, cutoff=0.5)
                hint = ("did you mean " + " or ".join(repr(o) for o in options if _norm_key(o) in close) + "? "
                        if close else "")
                raise TableError(f"{self.id}: no row with {k} = {v!r}", fix=hint + f"available {k}: "
                                 + ", ".join(options[:60]) + (" ..." if len(options) > 60 else ""))
            rows = sel
        return rows

    def _key_listing(self, include_unverified: bool) -> str:
        parts = []
        for k in self.key:
            vals = sorted({str(r[k]) for r in self._visible(include_unverified)})
            parts.append(f"{k}: " + ", ".join(vals[:40]) + (" ..." if len(vals) > 40 else ""))
        return "; ".join(parts) if parts else "this table has no key columns"

    def _axis_value(self, at: Any) -> float:
        v = self._axis_value_raw(at)
        if not math.isfinite(v):
            raise TableError(f"{self.id}: the axis value must be finite, got {at!r}")
        return v

    def _axis_value_raw(self, at: Any) -> float:
        col = self.columns[self.axis]
        if isinstance(at, bool):
            raise TableError(f"{self.id}: the axis value must be a quantity, got {at!r}")
        if isinstance(at, (int, float)):
            return float(at)
        if isinstance(at, dict):
            if self.axis not in at or len(at) != 1:
                raise TableError(f"{self.id}: 'at' must give the axis {self.axis!r} only")
            at = at[self.axis]
            if isinstance(at, (int, float)) and not isinstance(at, bool):
                return float(at)
        try:
            return convert_to(at, col._unit, policy="strict", name=self.axis).value
        except EngCalcError as e:
            raise TableError(f"{self.id}: bad axis value {at!r}: {e.message}", fix=e.fix) from None

    def lookup(self, where: dict | None = None, at: Any = None, columns: list[str] | None = None, *,
               include_unverified: bool = False) -> dict[str, Any]:
        """Exact row lookup by key columns, optionally interpolated along the axis.

        Returns {"table", "where", "at", "method", "values": {col: {"value", "unit"}}, "citations",
        "confidence"}. Raises TableError (with the available keys / table range) when out of table."""
        if where is not None and not isinstance(where, dict):
            raise TableError(f"{self.id}: 'where' must be an object of key-column values",
                             fix=self._key_listing(include_unverified))
        if columns is not None and (not isinstance(columns, (list, tuple))
                                    or not all(isinstance(c, str) for c in columns)):
            raise TableError(f"{self.id}: 'columns' must be a list of column names",
                             fix="columns: " + ", ".join(self.columns))
        where = dict(where or {})
        if self.axis and self.axis in where and at is None:
            at = where.pop(self.axis)
        rows = self._match(where, include_unverified)
        cols = columns or [c for c in self.columns if c not in self.key and c != self.axis]
        bad = [c for c in cols if c not in self.columns]
        if bad:
            raise TableError(f"{self.id}: unknown column(s) {bad}", fix="columns: " + ", ".join(self.columns))
        method = "exact"
        used: list[tuple[dict, float]] = []
        if self.axis is None or at is None:
            if self.axis is not None and len(rows) > 1:
                vals = [r[self.axis] for r in rows]
                raise TableError(f"{self.id}: several rows match; give the axis value 'at' ({self.axis})",
                                 fix=f"{self.axis} range {fmt_number(min(vals))} .. {fmt_number(max(vals))} "
                                     f"{self.columns[self.axis].unit}")
            if len(rows) != 1:
                raise TableError(f"{self.id}: {len(rows)} rows match {where}", fix=self._key_listing(False))
            used = [(rows[0], 1.0)]
        else:
            x = self._axis_value(at)
            rows = sorted(rows, key=lambda r: r[self.axis])
            xs = [r[self.axis] for r in rows]
            unit = self.columns[self.axis].unit
            exact = [r for r in rows if math.isclose(r[self.axis], x, rel_tol=1e-12, abs_tol=1e-12)]
            if exact:
                used = [(exact[0], 1.0)]
            else:
                if x < xs[0] or x > xs[-1]:
                    raise TableError(f"{self.id}: {self.axis} = {fmt_quantity(x, unit)} is outside the table range "
                                     f"{fmt_number(xs[0])} .. {fmt_quantity(xs[-1], unit)}"
                                     + (f" for {where}" if where else "") + "; extrapolation is not allowed",
                                     fix=f"use a {self.axis} between {fmt_number(xs[0])} and "
                                         f"{fmt_quantity(xs[-1], unit)}, or a source that covers your value")
                if self.interpolation == "none":
                    raise TableError(f"{self.id}: no row at {self.axis} = {fmt_quantity(x, unit)} and this table "
                                     "must not be interpolated",
                                     fix="tabulated values: " + ", ".join(fmt_number(v) for v in xs[:40]))
                i = next(j for j in range(1, len(xs)) if xs[j] > x)
                lo, hi = rows[i - 1], rows[i]
                t = (x - xs[i - 1]) / (xs[i] - xs[i - 1])
                used = [(lo, 1.0 - t), (hi, t)]
                method = (f"{self.interpolation} interpolation in {self.axis} between {fmt_number(xs[i - 1])} and "
                          f"{fmt_quantity(xs[i], unit)}")
        values: dict[str, dict] = {}
        for c in cols:
            col = self.columns[c]
            if len(used) == 1:
                v = used[0][0][c]
                if v is None:
                    raise TableError(f"{self.id}: {c} is not available for this row", fix="choose another row "
                                     "or column")
            else:
                if col.type != "number":
                    if used[0][0][c] == used[1][0][c]:
                        v = used[0][0][c]
                    else:
                        raise TableError(f"{self.id}: column {c} ({col.type}) cannot be interpolated",
                                         fix=f"request numeric columns, or use a tabulated {self.axis}")
                else:
                    a, b = used[0][0][c], used[1][0][c]
                    if a is None or b is None:
                        raise TableError(f"{self.id}: {c} is not available at one of the bracketing rows")
                    mode = col.interp or self.interpolation
                    if mode == "none":
                        raise TableError(f"{self.id}: column {c} must not be interpolated",
                                         fix=f"use a tabulated {self.axis}")
                    t = used[1][1]
                    if mode == "log":
                        if a <= 0 or b <= 0:
                            raise TableError(f"{self.id}: log interpolation of {c} needs positive values")
                        v = math.exp(math.log(a) + t * (math.log(b) - math.log(a)))
                    else:
                        v = a + t * (b - a)
            entry = {"value": v}
            if col.type in ("number", "int"):
                entry["unit"] = col.unit
            values[c] = entry
        cits, seen = [], set()
        for r, _ in used:
            for c in cols:
                ct = self.citation(r, c).text()
                if ct not in seen:
                    seen.add(ct)
                    cits.append(ct)
        conf = weakest(self._conf(r) for r, _ in used)
        result = {"table": self.id, "where": where, "method": method, "values": values, "citations": cits,
                  "confidence": conf}
        if at is not None:
            result["at"] = at if isinstance(at, (str, int, float)) else str(at)
        record_table_use({"table": self.id, "where": where, **({"at": result["at"]} if "at" in result else {}),
                          "method": method, "citations": cits, "confidence": conf})
        return result

    def value(self, column: str, where: dict | None = None, at: Any = None, *,
              include_unverified: bool = False) -> float:
        """Single number (in the column's unit) - the call a calculator body uses."""
        return self.lookup(where, at, [column], include_unverified=include_unverified)["values"][column]["value"]

    def row(self, where: dict | None = None, *, include_unverified: bool = False) -> dict[str, Any]:
        """{column: value} of the single exact-match row (raw, column units)."""
        res = self.lookup(where, None, [c for c in self.columns], include_unverified=include_unverified)
        return {k: v["value"] for k, v in res["values"].items()}

    def describe(self, max_rows: int = 60, include_unverified: bool = False) -> dict[str, Any]:
        vis = self._visible(include_unverified)
        d = {"id": self.id, "title": self.title, "description": self.description, "confidence": self.confidence,
             "key": self.key, "axis": self.axis, "interpolation": self.interpolation if self.axis else "none",
             "columns": {c.name: {"type": c.type, **({"unit": c.unit} if c.type in ("number", "int") else {}),
                                  "description": c.description} for c in self.columns.values()},
             "sources": {k: v["citation"] for k, v in self.sources.items()},
             "n_rows": len(vis)}
        if self.key and len(self.key) == 1:
            d["choices"] = self.choices(include_unverified)
        if self.axis:
            xs = [r[self.axis] for r in vis]
            d["axis_range"] = [min(xs), max(xs)] if xs else []
        hidden = len(self.rows) - len(vis)
        if hidden:
            d["unverified_rows_hidden"] = hidden
        if self.valid_range:
            d["valid_range"] = self.valid_range
        if self.notes:
            d["notes"] = self.notes
        d["rows"] = [{k: v for k, v in r.items() if k != "cell_sources"} for r in vis[:max_rows]]
        if len(vis) > max_rows:
            d["rows_truncated"] = True
        return d

    def summary(self) -> dict[str, Any]:
        return {"id": self.id, "title": self.title, "key": self.key, "axis": self.axis,
                "columns": [c for c in self.columns], "rows": len(self.rows), "confidence": self.confidence}

    def run_checks(self) -> list[tuple[bool, str]]:
        out = []
        for i, chk in enumerate(self.checks):
            try:
                v = self.value(chk["column"], chk.get("where", {}), chk.get("at"),
                               include_unverified=chk.get("include_unverified", False))
                exp = chk["expected"]
                if isinstance(exp, str):
                    exp = convert_to(exp, self.columns[chk["column"]]._unit).value
                rt = chk.get("rel_tol", 1e-9)
                ok = math.isclose(v, exp, rel_tol=rt, abs_tol=chk.get("abs_tol", 0.0))
                out.append((ok, f"check {i} ({chk.get('source', 'no source')}): got {fmt_number(v, 8)}, "
                                f"expected {fmt_number(exp, 8)} (rel_tol {rt:g})"))
            except Exception as e:
                out.append((False, f"check {i} crashed: {type(e).__name__}: {e}"))
        return out


def _strings(x: Any):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield str(k)
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)


def load_table_file(path: str, expected_id: str | None = None) -> Table:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        raise RegistrationError(f"table {path}: cannot read JSON: {e}") from None
    return Table(data, path=path, expected_id=expected_id)


def get_table(table_id: str) -> Table:
    """The table with this id from the current run's registry (or the default registry).
    Call it INSIDE calculator functions, not at import time."""
    reg = current_registry()
    return reg.table(table_id)


_ = (confidence_rank, NotFoundError, os)
