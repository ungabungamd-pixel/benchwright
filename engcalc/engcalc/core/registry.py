"""Registry: discovers domain packages, holds calculators and tables, searches them, exports JSON schemas.

Domain packages live in engcalc/domains/<domain>/ (names starting with '_' are skipped by load_all, e.g. the
_template package). Every module in a domain package is imported; every Calculator object found at module
level is registered; every tables/*.json file is loaded as table '<domain>.<file stem>'.
"""
from __future__ import annotations

import difflib
import importlib
import os
import pkgutil
import re
import traceback
from functools import lru_cache
from typing import Any

from .calculator import _LOADING, Calculator
from .errors import EngCalcError, NotFoundError, RegistrationError
from .search import BM25, Hit, match_quality, query_groups, tokenize
from .tables import Table, load_table_file

__all__ = ["Registry", "default_registry", "reset_default_registry", "strip_quantities"]


class Registry:
    def __init__(self) -> None:
        self.calculators: dict[str, Calculator] = {}
        self.tables: dict[str, Table] = {}
        self.domains: dict[str, dict[str, Any]] = {}
        self.load_errors: dict[str, str] = {}
        self._index: BM25 | None = None

    # ------------------------------------------------------------------ registration
    def add_calculator(self, calc: Calculator) -> None:
        if not isinstance(calc, Calculator):
            raise RegistrationError(f"not a Calculator: {calc!r}")
        old = self.calculators.get(calc.id)
        if old is not None and old is not calc:
            raise RegistrationError(f"duplicate calculator id {calc.id!r} ({old.module} and {calc.module})",
                                    fix="calculator ids must be unique; rename one")
        self.calculators[calc.id] = calc
        self.domains.setdefault(calc.domain, {"title": calc.domain, "description": ""})
        self._index = None

    def add_table(self, table: Table) -> None:
        old = self.tables.get(table.id)
        if old is not None and old is not table and old.path != table.path:
            raise RegistrationError(f"duplicate table id {table.id!r} ({old.path} and {table.path})")
        self.tables[table.id] = table
        self.domains.setdefault(table.domain, {"title": table.domain, "description": ""})

    def load_package(self, package: str, *, strict: bool = True) -> list[str]:
        """Import a domain package and all its submodules; register calculators and tables. Returns the ids of
        calculators added. strict=False records errors in self.load_errors instead of raising."""
        domain = package.rsplit(".", 1)[-1].lstrip("_")
        added: list[str] = []
        _LOADING.append((package, domain))
        try:
            pkg = importlib.import_module(package)
            info = getattr(pkg, "DOMAIN_INFO", None) or {}
            self.domains[domain] = {"title": info.get("title", domain), "description": info.get("description", ""),
                                    "package": package}
            modules = [pkg]
            if hasattr(pkg, "__path__"):
                for m in sorted(pkgutil.walk_packages(pkg.__path__, prefix=package + "."), key=lambda m: m.name):
                    modules.append(importlib.import_module(m.name))
            seen: set[int] = set()
            for mod in modules:
                for obj in vars(mod).values():
                    if isinstance(obj, Calculator) and id(obj) not in seen:
                        seen.add(id(obj))
                        if not (obj.module == package or obj.module.startswith(package + ".")):
                            continue   # imported from another domain for reuse; that domain registers it
                        if obj.domain != domain:
                            raise RegistrationError(f"calculator {obj.id} is defined in package {package} but its "
                                                    f"domain is {obj.domain!r}")
                        self.add_calculator(obj)
                        added.append(obj.id)
            for d in getattr(pkg, "__path__", []):
                tdir = os.path.join(d, "tables")
                if os.path.isdir(tdir):
                    for fn in sorted(os.listdir(tdir)):
                        if fn.endswith(".json"):
                            stem = fn[:-5]
                            self.add_table(load_table_file(os.path.join(tdir, fn), expected_id=f"{domain}.{stem}"))
            self._check_table_refs(added)
        except Exception as e:
            if strict:
                raise
            self.load_errors[domain] = f"{type(e).__name__}: {e}\n" + traceback.format_exc(limit=3)
        finally:
            _LOADING.pop()
        self._index = None
        return added

    def _check_table_refs(self, ids: list[str]) -> None:
        for cid in ids:
            for inp in self.calculators[cid].inputs:
                if inp.table is not None and inp.table not in self.tables:
                    # tables of other domains may load later; load_all() re-checks at the end
                    if inp.table.split(".")[0] == self.calculators[cid].domain:
                        raise RegistrationError(f"calculator {cid}: input {inp.name!r} refers to unknown table "
                                                f"{inp.table!r}")

    def load_all(self, root: str = "engcalc.domains", *, strict: bool = False) -> "Registry":
        pkg = importlib.import_module(root)
        for m in sorted(pkgutil.iter_modules(pkg.__path__), key=lambda m: m.name):
            if m.ispkg and not m.name.startswith("_"):
                self.load_package(f"{root}.{m.name}", strict=strict)
        problems = []
        for cid, calc in self.calculators.items():
            for inp in calc.inputs:
                if inp.table is not None and inp.table not in self.tables:
                    problems.append(f"calculator {cid}: input {inp.name!r} refers to unknown table {inp.table!r}")
        if problems:
            if strict:
                raise RegistrationError("; ".join(problems))
            self.load_errors["_table_refs"] = "; ".join(problems)
        return self

    # ------------------------------------------------------------------ access
    def get(self, calc_id: str) -> Calculator:
        if not isinstance(calc_id, str):
            raise NotFoundError("calculator id must be a string")
        if calc_id in self.calculators:
            return self.calculators[calc_id]
        short = [c for c in self.calculators.values() if c.name == calc_id]
        if len(short) == 1:
            return short[0]
        close = difflib.get_close_matches(calc_id, list(self.calculators), n=3, cutoff=0.5)
        hits = [h["id"] for h in self.search(calc_id.replace(".", " ").replace("_", " "), limit=3)["results"]]
        sugg = list(dict.fromkeys(close + hits))
        raise NotFoundError(f"unknown calculator {calc_id!r}",
                            fix=("did you mean " + " or ".join(repr(s) for s in sugg) + "? " if sugg else "")
                            + "use action 'search' to find calculators")

    def table(self, table_id: str) -> Table:
        if not isinstance(table_id, str):
            raise NotFoundError(f"table id must be a string, got {type(table_id).__name__}",
                                fix="use action 'tables' to list table ids")
        if table_id in self.tables:
            return self.tables[table_id]
        close = difflib.get_close_matches(str(table_id), list(self.tables), n=3, cutoff=0.5)
        raise NotFoundError(f"unknown table {table_id!r}",
                            fix=("did you mean " + " or ".join(repr(s) for s in close) + "? " if close else "")
                            + "use action 'tables' to list tables")

    def visible(self, include_unverified: bool = False) -> list[Calculator]:
        return [c for c in self.calculators.values() if include_unverified or c.confidence != "unverified"]

    # ------------------------------------------------------------------ search
    def _doc_tokens(self, c: Calculator) -> list[str]:
        # field weighting by repetition: id/title x3, tags x2, description/input/output names x1
        name = c.id.replace(".", " ")
        t = tokenize(name) * 3 + tokenize(c.title) * 3 + tokenize(" ".join(c.tags)) * 2
        t += tokenize(c.description) + tokenize(c.domain)
        t += tokenize(" ".join(i.name + " " + i.description for i in c.inputs))
        t += tokenize(" ".join(o.name + " " + o.description for o in c.outputs))
        return t or ["_"]

    def _ensure_index(self) -> BM25:
        if self._index is None:
            self._index = BM25({cid: self._doc_tokens(c) for cid, c in self.calculators.items()})
        return self._index

    def search(self, query: str, *, domain: str | None = None, limit: int = 8,
               include_unverified: bool = False) -> dict[str, Any]:
        """Ranked calculators for a free-text query. 'match' is strong | weak | none; weak/none means the
        library probably has no calculator for this question."""
        if not isinstance(query, str) or not query.strip():
            return {"query": query, "match": "none", "results": [],
                    "note": "empty query; use action 'domains' to browse"}
        try:
            limit = max(1, min(int(limit), 50))
        except (TypeError, ValueError):
            limit = 8
        ix = self._ensure_index()
        unit_words = _unit_words()
        groups = []
        for g in query_groups(strip_quantities(query)):
            if all(ix.df.get(t, 0) == 0 for t in g):
                if g[0].isdigit() or g[0] in unit_words:
                    continue                       # a value or a unit, not a topic word
                if len(g[0]) >= 4:                 # 'thick' -> 'thickness', 'insul' -> 'insulation'
                    g = g + sorted(w for w in ix.df if w.startswith(g[0]))[:5]
            groups.append(g)
        keys = [c.id for c in self.visible(include_unverified) if domain is None or c.domain == domain]
        if domain is not None and domain not in self.domains:
            return {"query": query, "match": "none", "results": [],
                    "note": f"unknown domain {domain!r}; domains: {', '.join(sorted(self.domains))}"}
        exact = [k for k in keys if k == query.strip() or k.split(".", 1)[1] == query.strip()]
        hits: list[Hit] = ix.search(groups, keys)
        if exact:
            hits = [Hit(exact[0], float("inf"), 1.0, ["<exact id>"])] + [h for h in hits if h.key != exact[0]]
        quality = match_quality(hits)
        results = []
        for h in hits[:limit]:
            s = self.calculators[h.key].summary()
            s["score"] = round(h.score, 3) if h.score != float("inf") else 999.0
            s["coverage"] = round(h.coverage, 2)
            s["matched"] = h.matched
            results.append(s)
        out: dict[str, Any] = {"query": query, "match": quality, "results": results}
        if quality == "none":
            doms = ", ".join(sorted(self.domains)) or "(none installed yet)"
            out["note"] = ("no calculator matches this query; the library may not cover it. Domains: "
                           + doms + ". Do NOT compute it yourself without saying so.")
        elif quality == "weak":
            out["note"] = ("weak match: only some query words matched ("
                           + ", ".join(sorted({m for h in hits[:3] for m in h.matched})) + "). Check that a result "
                           "really answers the question; if none does, say the library does not cover it.")
        if self.load_errors:
            out["load_errors"] = sorted(self.load_errors)
        return out

    # ------------------------------------------------------------------ listings / export
    def list_domains(self) -> list[dict[str, Any]]:
        out = []
        for d in sorted(self.domains):
            calcs = [c for c in self.calculators.values() if c.domain == d]
            info = self.domains[d]
            out.append({"domain": d, "title": info.get("title", d), "description": info.get("description", ""),
                        "calculators": len(calcs), "tables": sum(1 for t in self.tables.values() if t.domain == d),
                        "examples": [c.id for c in calcs[:5]]})
        return out

    def export_schemas(self, *, include_unverified: bool = False, domain: str | None = None) -> list[dict]:
        return [c.json_schema(self) for c in self.visible(include_unverified)
                if domain is None or c.domain == domain]

    def run(self, calc_id: str, inputs: dict | None = None, **kw: Any) -> dict[str, Any]:
        return self.get(calc_id).run(inputs or {}, registry=self, **kw)


_QTY = re.compile(r"(?<![\w.])[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?(\s*)([A-Za-z%$][A-Za-z0-9_^/*.]*)")


def strip_quantities(query: str) -> str:
    """Drop values with units ('2 A', '350 K', '150 mm', '12V') from a search query: they are numbers for the
    run, not topic words, and a number that happens to occur in a description ('0 to 350 degC') must not decide
    the ranking. Bare numbers ('ISO 286', '6061', '555 timer') are kept: they are often identifiers."""
    from .dims import TIME
    from .units import parse_unit

    def repl(m: "re.Match[str]") -> str:
        space, unit = m.group(1), m.group(2).rstrip(".")
        if not space and unit.lower() in ("d", "nd", "st", "rd", "th"):    # '3d printer', '2nd order'
            return m.group(0)
        try:
            u = parse_unit(unit)
        except EngCalcError:
            return m.group(0)
        if u.dim == TIME and u.factor >= 86400.0:      # '5 year property', '30 year mortgage': identifiers
            return m.group(0)
        return " "
    return _QTY.sub(repl, query)


@lru_cache(maxsize=1)
def _unit_words() -> frozenset:
    """Lower-case unit spellings: query words like 'mm' or 'kohm' are values, not topics."""
    from .units import known_units
    rows = known_units()
    return frozenset({r["unit"].lower() for r in rows} | {a.lower() for r in rows for a in r.get("aliases", [])}
                     | {"mm", "cm", "km", "um", "nm", "kn", "mpa", "kpa", "gpa", "kw", "mw", "ma", "mv", "kv",
                        "kohm", "mohm", "uf", "nf", "pf", "uh", "mh", "khz", "mhz", "ghz", "ms", "us", "ns"})


_DEFAULT: Registry | None = None


def default_registry() -> Registry:
    """Process-wide registry with every domain under engcalc.domains loaded (errors recorded, not raised).

    ENGCALC_EXTRA_PACKAGES (comma-separated importable package names) loads additional domain packages,
    e.g. private domains kept outside this repository, or 'engcalc.domains._template' for testing."""
    global _DEFAULT
    if _DEFAULT is None:
        reg = Registry()
        _DEFAULT = reg          # set first so a get_table() during import cannot recurse
        reg.load_all(strict=False)
        for pkg in filter(None, (p.strip() for p in os.environ.get("ENGCALC_EXTRA_PACKAGES", "").split(","))):
            reg.load_package(pkg, strict=False)
    return _DEFAULT


def reset_default_registry() -> None:
    global _DEFAULT
    _DEFAULT = None


_ = EngCalcError
