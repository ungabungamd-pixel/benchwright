"""Calculator framework: declarative inputs/outputs with units and ranges, formula, assumptions, citations,
confidence and golden tests. The contract is checked when the module is imported, so a builder sees every
mistake immediately (RegistrationError lists all problems at once).

    from engcalc.core import calculator, Input, Output, Golden, cite

    @calculator(
        id="plane_wall_conduction",
        title="Steady conduction through a plane wall",
        description="Heat rate through a flat wall from Fourier's law.",
        inputs=[Input("k", "W/(m*K)", "thermal conductivity of the wall", gt=0),
                Input("area", "m^2", "wall area normal to the heat flow", gt=0),
                Input("thickness", "m", "wall thickness", gt=0),
                Input("delta_t", "delta_K", "temperature difference across the wall", min=0)],
        outputs=[Output("q", "W", "heat rate"), Output("r_th", "K/W", "conduction thermal resistance")],
        formula=["q = k * A * dT / L", "R_th = L / (k * A)"],
        assumptions=["steady state", "one-dimensional conduction", "constant k"],
        citations=[cite("Incropera et al., Fundamentals of Heat and Mass Transfer, 7th ed., Wiley (2011)",
                        "Sec. 1.2.1, Eq. 1.2; Sec. 3.1, Eq. 3.6")],
        confidence="high",
        golden=[Golden({...}, {...}, source="Incropera 7e Example 1.1: q = 1700 W", kind="published"), ...],
    )
    def plane_wall_conduction(k, area, thickness, delta_t):
        q = k * area * delta_t / thickness
        return {"q": q, "r_th": thickness / (k * area)}

THE UNIT YOU DECLARE IS THE UNIT YOU GET: the function receives every quantity as a float in the Input's
declared unit, and must return every output as a float in the Output's declared unit. Users may pass any
compatible unit ("12 mm", "0.5 in"); the framework converts, range-checks and refuses mismatches.
"""
from __future__ import annotations

import difflib
import inspect
import json
import math
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

from .citations import CONFIDENCE_LEVELS, Citation, as_citation, check_confidence, is_ascii
from .context import record_table_use, run_context  # noqa: F401  (record_table_use re-exported for builders)
from .dims import CURRENCY, TEMPERATURE
from .errors import (ERROR_TYPES, CalculationError, EngCalcError, InputError, NotFoundError, RangeError,
                     RegistrationError, UnitError)
from .units import Unit, convert, convert_to, fmt_number, fmt_quantity, parse_unit

__all__ = ["Input", "Output", "Constraint", "Golden", "GoldenOutcome", "Calculator", "calculator",
           "GOLDEN_KINDS", "INPUT_KINDS"]

INPUT_KINDS = ("quantity", "choice", "bool", "int", "text")
GOLDEN_KINDS = {
    "published": "a worked example or tabulated result printed in a book, paper, app note or datasheet",
    "standard": "a value printed in a standard (IPC, ISO, ASTM, IEEE, ...)",
    "hand": "hand-verified arithmetic; the source text must show the arithmetic (contains '=')",
}
_NAME = re.compile(r"^[a-z][a-z0-9_]*$")
_DELTA_NAME = re.compile(r"(^|_)(delta|dt|rise|drop|diff|difference|lmtd|superheat|subcool|subcooling|"
                         r"gradient|span|swing)(_|$)|^d_?t(_|$)", re.I)
_MAX_TEXT = 4000


# ================================================================================================
# Declarations
# ================================================================================================
@dataclass
class Input:
    """One calculator input.

    unit: declared unit (the function receives the value in THIS unit). Special values:
          'text' (free string), 'bool' (true/false). Use '1' for pure numbers (ratios, counts, coefficients).
          Temperatures: 'K', 'degC', 'degF' are ABSOLUTE; 'delta_K', 'delta_degC', 'delta_degF' are DIFFERENCES.
    min/max: inclusive bounds; gt/lt: exclusive bounds (numbers in the declared unit, or strings with units).
    soft_min/soft_max: outside these a warning is added (e.g. 'typical range of the correlation').
    choices: allowed strings (list, or dict value -> description). table: a table id whose keys are the choices.
    default: number in the declared unit or string with unit; default_note (required with a default) says
             where the default comes from.
    range_note: why the bounds exist (e.g. 'IPC-2221 chart envelope'); fix: what to do when outside them.
    """
    name: str
    unit: str = "1"
    description: str = ""
    min: Any = None
    max: Any = None
    gt: Any = None
    lt: Any = None
    soft_min: Any = None
    soft_max: Any = None
    soft_note: str = ""
    default: Any = None
    default_note: str = ""
    choices: Any = None
    table: str | None = None
    integer: bool = False
    range_note: str = ""
    fix: str = ""
    example: Any = None
    aliases: tuple = ()
    abs_temp_ok: bool = False
    optional: bool = False      # may be omitted: the function then receives None (for solve-for calculators)
    many: bool = False          # a list of values (JSON array); the function receives a list
    min_items: int = 1
    max_items: int = 10000
    # filled in by Calculator
    kind: str = field(default="", init=False)
    _unit: Unit | None = field(default=None, init=False, repr=False)
    _bounds: dict = field(default_factory=dict, init=False, repr=False)
    _default_value: Any = field(default=None, init=False, repr=False)
    _choices: dict = field(default_factory=dict, init=False, repr=False)

    @property
    def required(self) -> bool:
        return self.default is None and not self.optional


@dataclass
class Output:
    """One calculator output. unit: declared unit the function returns (or 'text' / 'bool').
    many=True: the function returns a list of numbers (e.g. a payment schedule).
    min/max: optional sanity bounds on the result; violation raises RangeError (or warns if warn_only)."""
    name: str
    unit: str = "1"
    description: str = ""
    integer: bool = False
    min: float | None = None
    max: float | None = None
    warn_only: bool = False
    bound_note: str = ""
    many: bool = False
    sig: int | None = None      # significant figures in the 'text' field (default 5; money: 2 decimals)
    kind: str = field(default="", init=False)
    _unit: Unit | None = field(default=None, init=False, repr=False)


@dataclass
class Constraint:
    """A rule across inputs, checked on values in declared units: Constraint("r_outer > r_inner",
    lambda v: v["r_outer"] > v["r_inner"], fix="r_outer must be the larger radius").
    Omitted optional inputs are None in `v`."""
    text: str
    check: Callable[[dict], bool]
    fix: str = ""

    @classmethod
    def exactly(cls, n: int, names: Iterable[str], fix: str = "") -> "Constraint":
        """Exactly n of the named (optional) inputs must be given - the 'solve for the missing one' pattern."""
        names = list(names)
        text = f"exactly {n} of {', '.join(names)} must be given"
        return cls(text, lambda v: sum(v.get(k) is not None for k in names) == n,
                   fix or f"give exactly {n} of: {', '.join(names)} (the others are calculated)")


@dataclass
class Golden:
    """A golden test. inputs: as a user would pass them (strings with units preferred). expected: output name ->
    number (in the output's declared unit) or string with unit, or exact text/bool.
    source: WHERE the expected values come from (book + edition + example number, or the hand arithmetic).
    kind: 'published' | 'standard' | 'hand'. raises: an error type name if the inputs must be refused."""
    inputs: dict
    expected: dict | None = None
    source: str = ""
    kind: str = "published"
    rel_tol: float = 1e-6
    abs_tol: float = 0.0
    tol: dict = field(default_factory=dict)
    raises: str | None = None
    policy: str = "strict"
    note: str = ""


@dataclass
class GoldenOutcome:
    calculator: str
    index: int
    passed: bool
    message: str
    source: str
    kind: str


# ================================================================================================
# Calculator
# ================================================================================================
# (package, domain) pairs of the packages Registry.load_package is importing right now (innermost last), so
# calculators in packages outside engcalc.domains (ENGCALC_EXTRA_PACKAGES) still get their domain.
_LOADING: list[tuple[str, str]] = []


def _infer_domain(module: str) -> str | None:
    parts = module.split(".")
    if len(parts) >= 3 and parts[0] == "engcalc" and parts[1] == "domains":
        return parts[2].lstrip("_")
    for pkg, dom in reversed(_LOADING):
        if module == pkg or module.startswith(pkg + "."):
            return dom
    return None


def _norm_choice(s: str) -> str:
    return re.sub(r"[\s\-]+", "_", s.strip().lower())


class Calculator:
    """A validated calculator. Create with the @calculator decorator."""

    def __init__(self, fn: Callable, *, id: str, title: str, description: str, inputs: Iterable[Input],
                 outputs: Iterable[Output], formula: Iterable, assumptions: Iterable[str],
                 citations: Iterable[Citation], confidence: str, golden: Iterable[Golden],
                 tags: Iterable[str] = (), domain: str | None = None, accuracy: str = "",
                 constraints: Iterable[Constraint] = (), notes: Iterable[str] = ()):
        self.fn = fn
        self.module = getattr(fn, "__module__", "")
        dom = domain or _infer_domain(self.module)
        self.inputs: list[Input] = list(inputs)
        self.outputs: list[Output] = list(outputs)
        self.assumptions = list(assumptions)
        self.citations: list[Citation] = []
        self.formula: list[str] = []
        self.golden: list[Golden] = list(golden)
        self.tags = [t.strip() for t in tags]
        self.constraints = list(constraints)
        self.notes = list(notes)
        self.title = title
        self.description = description
        self.accuracy = accuracy
        self.confidence = confidence
        problems: list[str] = []

        # ---- identity ----
        if not dom:
            problems.append("domain could not be inferred (module is not under engcalc.domains); pass domain=")
            dom = "unknown"
        if not _NAME.match(dom):
            problems.append(f"domain {dom!r} must match {_NAME.pattern}")
        short = id
        if "." in id:
            d0, _, short = id.partition(".")
            if d0 != dom:
                problems.append(f"id {id!r} has domain prefix {d0!r} but the module's domain is {dom!r}")
        if not _NAME.match(short or ""):
            problems.append(f"id {id!r} must be lowercase snake_case matching {_NAME.pattern}")
        self.domain = dom
        self.id = f"{dom}.{short}"
        self.name = short
        where = f"calculator {self.id}: "

        # ---- text fields ----
        for label, val in (("title", title), ("description", description)):
            if not isinstance(val, str) or not val.strip():
                problems.append(f"{label} is required")
        if isinstance(title, str) and len(title) > 90:
            problems.append("title must be <= 90 characters (put detail in description)")
        try:
            check_confidence(confidence)
        except ValueError as e:
            problems.append(str(e))
        if not self.assumptions or not all(isinstance(a, str) and a.strip() for a in self.assumptions):
            problems.append("assumptions must be a non-empty list of strings (state at least one, e.g. "
                            "'steady state', 'ideal components', 'linear elastic material')")

        # ---- citations & formula ----
        for c in citations:
            try:
                c = as_citation(c)
            except TypeError as e:
                problems.append(str(e))
                continue
            problems.extend(c.problems())
            self.citations.append(c)
        if not self.citations:
            problems.append("at least one citation is required: cite(source_with_edition_and_year, locator)")
        for item in formula:
            if isinstance(item, tuple) and len(item) == 2:
                text, c = item
                try:
                    c = as_citation(c)
                except TypeError as e:
                    problems.append(str(e))
                    continue
                problems.extend(c.problems())
                if c not in self.citations:
                    self.citations.append(c)
                self.formula.append(f"{text}  [{self.citations.index(c) + 1}]")
            elif isinstance(item, str) and item.strip():
                self.formula.append(item)
            else:
                problems.append(f"formula entries must be strings or (string, Citation) tuples, got {item!r}")
        if not self.formula:
            problems.append("formula is required: list the equations exactly as implemented")

        # ---- inputs ----
        seen: set[str] = set()
        for inp in self.inputs:
            if not isinstance(inp, Input):
                problems.append(f"inputs must be Input objects, got {inp!r}")
                continue
            problems.extend(self._prepare_input(inp, seen))
        # ---- outputs ----
        oseen: set[str] = set()
        for out in self.outputs:
            if not isinstance(out, Output):
                problems.append(f"outputs must be Output objects, got {out!r}")
                continue
            problems.extend(self._prepare_output(out, oseen))
        if not self.outputs:
            problems.append("at least one Output is required")
        for c in self.constraints:
            if not isinstance(c, Constraint) or not callable(c.check) or not c.text:
                problems.append(f"constraints must be Constraint(text, check, fix), got {c!r}")

        # ---- function signature ----
        try:
            sig = inspect.signature(fn)
            pnames = []
            for p in sig.parameters.values():
                if p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD):
                    problems.append("the function must not take *args/**kwargs")
                    continue
                if p.default is not inspect.Parameter.empty:
                    problems.append(f"function parameter {p.name!r} has a default; declare defaults on "
                                    "Input(default=..., default_note=...) instead")
                pnames.append(p.name)
            inames = [i.name for i in self.inputs if isinstance(i, Input)]
            if sorted(pnames) != sorted(inames):
                problems.append(f"function parameters {pnames} do not match input names {inames}")
        except (TypeError, ValueError) as e:
            problems.append(f"cannot inspect function signature: {e}")

        # ---- golden tests ----
        n_value = 0
        for gi, g in enumerate(self.golden):
            if not isinstance(g, Golden):
                problems.append(f"golden[{gi}] must be a Golden(...)")
                continue
            problems.extend(self._check_golden(gi, g))
            if g.raises is None:
                n_value += 1
        if n_value < 2:
            problems.append(f"at least 2 golden tests with expected values are required (found {n_value}); "
                            "use published worked examples or hand-verified values and cite each one")

        # ---- ASCII ----
        texts = [title, description, accuracy] + self.assumptions + self.formula + self.tags + self.notes
        texts += [i.description for i in self.inputs if isinstance(i, Input)]
        texts += [o.description for o in self.outputs if isinstance(o, Output)]
        texts += [g.source for g in self.golden if isinstance(g, Golden)]
        for t in texts:
            if isinstance(t, str) and not is_ascii(t):
                problems.append(f"text must be ASCII (write 'um', 'ohm', 'degC', 'deg'): {t!r}")

        if problems:
            raise RegistrationError(where + "; ".join(problems),
                                    fix="see CONTRIBUTING.md (calculator contract)",
                                    details={"calculator": self.id, "problems": problems})
        self.__doc__ = fn.__doc__
        self.__name__ = getattr(fn, "__name__", short)

    # ---------------------------------------------------------------------------------------------
    def _prepare_input(self, inp: Input, seen: set[str]) -> list[str]:
        p: list[str] = []
        tag = f"input {inp.name!r}: "
        if not isinstance(inp.name, str) or not _NAME.match(inp.name):
            return [f"input name {inp.name!r} must be lowercase snake_case"]
        if inp.name in seen:
            p.append(tag + "duplicate input name")
        seen.add(inp.name)
        if not inp.description or not inp.description.strip():
            p.append(tag + "description is required")
        if inp.default is not None and not (inp.default_note or "").strip():
            p.append(tag + "default_note is required with a default (say where the default value comes from)")
        if inp.min is not None and inp.gt is not None:
            p.append(tag + "give min OR gt, not both")
        if inp.max is not None and inp.lt is not None:
            p.append(tag + "give max OR lt, not both")
        if inp.choices is not None or inp.table is not None:
            inp.kind = "choice"
            if inp.table is not None and inp.choices is not None:
                p.append(tag + "give choices OR table, not both")
            if inp.choices is not None:
                ch = inp.choices
                if isinstance(ch, dict):
                    items = {str(k): str(v) for k, v in ch.items()}
                elif isinstance(ch, (list, tuple)):
                    items = {str(k): "" for k in ch}
                else:
                    items = {}
                if not items or not all(isinstance(k, str) and k for k in items):
                    p.append(tag + "choices must be a non-empty list of strings (or dict value -> description)")
                inp._choices = items
        elif inp.unit == "text":
            inp.kind = "text"
        elif inp.unit == "bool":
            inp.kind = "bool"
        else:
            try:
                u = parse_unit(inp.unit)
            except UnitError as e:
                return p + [tag + f"bad unit {inp.unit!r}: {e}"]
            inp._unit = u
            if inp.integer:
                inp.kind = "int"
                if not (u.dim.dimensionless and u.level is None):
                    p.append(tag + "integer inputs must be dimensionless (unit '1')")
            else:
                inp.kind = "quantity"
            if u.dim == TEMPERATURE and u.temp in ("abs", "neutral") and _DELTA_NAME.search(inp.name) \
                    and not inp.abs_temp_ok:
                p.append(tag + f"the name looks like a temperature DIFFERENCE but the unit {inp.unit!r} is an "
                         "absolute temperature; declare unit='delta_K' (or 'delta_degC'/'delta_degF'), or set "
                         "abs_temp_ok=True if it really is an absolute temperature")
            for b in ("min", "max", "gt", "lt", "soft_min", "soft_max"):
                raw = getattr(inp, b)
                if raw is None:
                    continue
                try:
                    inp._bounds[b] = self._spec_value(raw, inp)
                except EngCalcError as e:
                    p.append(tag + f"bad {b} {raw!r}: {e.message}")
            lo = inp._bounds.get("min", inp._bounds.get("gt"))
            hi = inp._bounds.get("max", inp._bounds.get("lt"))
            if lo is not None and hi is not None and lo >= hi:
                p.append(tag + f"lower bound {lo:g} must be below upper bound {hi:g}")
        if inp.optional and inp.default is not None:
            p.append(tag + "optional inputs have no default (the function receives None when omitted)")
        if inp.many and not (isinstance(inp.min_items, int) and isinstance(inp.max_items, int)
                             and 0 <= inp.min_items <= inp.max_items):
            p.append(tag + "min_items/max_items must be integers with 0 <= min_items <= max_items")
        if inp.default is not None:
            if inp.many:
                if not isinstance(inp.default, (list, tuple)):
                    p.append(tag + "the default of a many=True input must be a list")
                else:
                    vals = []
                    for x in inp.default:
                        v, err = self._default_one(inp, x)
                        if err:
                            p.append(tag + err)
                        vals.append(v)
                    inp._default_value = vals
            else:
                inp._default_value, err = self._default_one(inp, inp.default)
                if err:
                    p.append(tag + err)
        for a in inp.aliases:
            if not isinstance(a, str) or not a:
                p.append(tag + "aliases must be non-empty strings")
        return p

    def _default_one(self, inp: Input, d: Any) -> tuple[Any, str | None]:
        """Validate one builder-given default value; returns (value in declared unit, problem or None)."""
        if inp.kind == "choice":
            if inp.table is None and str(d) not in inp._choices:
                return d, f"default {d!r} is not one of the choices"
            return str(d), None
        if inp.kind == "text":
            return d, None if isinstance(d, str) else "text default must be a string"
        if inp.kind == "bool":
            return d, None if isinstance(d, bool) else "bool default must be True or False"
        if inp._unit is None:
            return d, None
        try:
            v = self._spec_value(d, inp)
        except EngCalcError as e:
            return d, f"bad default {d!r}: {e.message}"
        if inp.kind == "int" and v != int(v):
            return d, "integer default must be a whole number"
        msg = self._range_problem(inp, v)
        if msg:
            return d, f"default {d!r} is out of range: {msg}"
        return (int(v) if inp.kind == "int" else v), None

    @staticmethod
    def _spec_value(raw: Any, inp: Input) -> float:
        """A bound or default given by the builder: number = declared unit; string must carry a unit."""
        if isinstance(raw, bool):
            raise InputError("a boolean is not a quantity")
        if isinstance(raw, (int, float)):
            if not math.isfinite(raw):
                raise InputError("must be finite")
            return float(raw)
        return convert_to(raw, inp._unit, policy="strict", name=inp.name).value

    def _prepare_output(self, out: Output, seen: set[str]) -> list[str]:
        tag = f"output {out.name!r}: "
        if not isinstance(out.name, str) or not _NAME.match(out.name):
            return [f"output name {out.name!r} must be lowercase snake_case"]
        p = []
        if out.name in seen:
            p.append(tag + "duplicate output name")
        seen.add(out.name)
        if not out.description or not out.description.strip():
            p.append(tag + "description is required")
        if out.many and out.unit == "bool":
            p.append(tag + "many=True outputs must be numbers or text")
        if out.sig is not None and not (isinstance(out.sig, int) and 1 <= out.sig <= 15):
            p.append(tag + "sig must be an integer from 1 to 15")
        if out.unit == "text":
            out.kind = "text"
        elif out.unit == "bool":
            out.kind = "bool"
        else:
            try:
                out._unit = parse_unit(out.unit)
            except UnitError as e:
                return p + [tag + f"bad unit {out.unit!r}: {e}"]
            out.kind = "int" if out.integer else "quantity"
        return p

    def _check_golden(self, gi: int, g: Golden) -> list[str]:
        tag = f"golden[{gi}]: "
        p = []
        if not isinstance(g.inputs, dict):
            return [tag + "inputs must be a dict"]
        names = {i.name for i in self.inputs if isinstance(i, Input)}
        aliases = {a for i in self.inputs if isinstance(i, Input) for a in i.aliases}
        bad = [k for k in g.inputs if k not in names and k not in aliases]
        if bad:
            p.append(tag + f"unknown input names {bad}")
        if not (g.source or "").strip():
            p.append(tag + "source is required (where the expected values come from)")
        if g.kind not in GOLDEN_KINDS:
            p.append(tag + f"kind must be one of {list(GOLDEN_KINDS)}")
        if g.kind == "hand" and g.raises is None and "=" not in (g.source or ""):
            p.append(tag + "a 'hand' golden must show the arithmetic in source (e.g. 'q = 0.04*2*20/0.05 = 32 W')")
        if g.policy not in ("strict", "declared"):
            p.append(tag + "policy must be 'strict' or 'declared'")
        if g.raises is not None:
            if g.raises not in ERROR_TYPES:
                p.append(tag + f"raises must be one of {sorted(ERROR_TYPES)}")
            if g.expected:
                p.append(tag + "give expected OR raises, not both")
        else:
            if not isinstance(g.expected, dict) or not g.expected:
                p.append(tag + "expected must be a non-empty dict of output values")
            else:
                onames = {o.name for o in self.outputs if isinstance(o, Output)}
                badk = [k for k in g.expected if k not in onames]
                if badk:
                    p.append(tag + f"unknown output names {badk}")
                for k in g.tol:
                    if k not in onames:
                        p.append(tag + f"tol given for unknown output {k!r}")
        return p

    # ---------------------------------------------------------------------------------------------
    @property
    def input_map(self) -> dict[str, Input]:
        return {i.name: i for i in self.inputs}

    @property
    def output_map(self) -> dict[str, Output]:
        return {o.name: o for o in self.outputs}

    def __repr__(self) -> str:
        return f"<Calculator {self.id}>"

    def __call__(self, **values: Any) -> dict[str, Any]:
        return self.compute(**values)

    # ---------------------------------------------------------------------------------------------
    @staticmethod
    def _range_problem(inp: Input, v: float) -> str | None:
        b = inp._bounds
        u = inp.unit
        note = f" ({inp.range_note})" if inp.range_note else ""
        if "min" in b and v < b["min"]:
            return f"must be >= {fmt_quantity(b['min'], u)}{note}"
        if "gt" in b and not v > b["gt"]:
            return f"must be > {fmt_quantity(b['gt'], u)}{note}"
        if "max" in b and v > b["max"]:
            return f"must be <= {fmt_quantity(b['max'], u)}{note}"
        if "lt" in b and not v < b["lt"]:
            return f"must be < {fmt_quantity(b['lt'], u)}{note}"
        return None

    def _range_fix(self, inp: Input, v: float) -> str:
        b = inp._bounds
        lo = b.get("min", b.get("gt"))
        hi = b.get("max", b.get("lt"))
        parts = []
        if inp.fix:
            parts.append(inp.fix)
        if lo is not None and hi is not None:
            parts.append(f"use a value between {fmt_quantity(lo, inp.unit)} and {fmt_quantity(hi, inp.unit)}")
        elif lo is not None:
            parts.append(f"use a value {'>' if 'gt' in b else '>='} {fmt_quantity(lo, inp.unit)}")
        elif hi is not None:
            parts.append(f"use a value {'<' if 'lt' in b else '<='} {fmt_quantity(hi, inp.unit)}")
        if inp._unit is not None and inp._unit.dim.dimensionless and inp._unit.level is None and hi is not None \
                and hi <= 1.0 and 1.0 < v <= 100.0:
            parts.append(f"if {fmt_number(v)} is a percentage, pass '{fmt_number(v)} %' (= {fmt_number(v / 100)})")
        return "; ".join(parts) if parts else "check the value and its unit"

    def _check_range(self, inp: Input, v: float, given: str, warnings: list[str], label: str = "") -> None:
        label = label or inp.name
        msg = self._range_problem(inp, v)
        if msg:
            shown = f"'{given}'" if given and given != fmt_number(v) else ""
            conv = f" (= {fmt_quantity(v, inp.unit)})" if shown else f" = {fmt_quantity(v, inp.unit)}"
            raise RangeError(f"{label}{(' = ' + shown) if shown else ''}{conv} is out of range: {msg}",
                             fix=self._range_fix(inp, v), field=inp.name)
        b = inp._bounds
        if ("soft_min" in b and v < b["soft_min"]) or ("soft_max" in b and v > b["soft_max"]):
            lo = fmt_quantity(b["soft_min"], inp.unit) if "soft_min" in b else "-"
            hi = fmt_quantity(b["soft_max"], inp.unit) if "soft_max" in b else "-"
            warnings.append(f"{label} = {fmt_quantity(v, inp.unit)} is outside the typical range {lo} .. {hi}"
                            + (f" ({inp.soft_note})" if inp.soft_note else "") + "; check the result")

    def _choice_value(self, inp: Input, raw: Any, registry: Any, include_unverified: bool) -> str:
        if not isinstance(raw, str):
            raw = str(raw)
        if inp.table is not None:
            tbl = registry.table(inp.table)
            options = {k: "" for k in tbl.choices(include_unverified=include_unverified)}
            all_options = tbl.choices(include_unverified=True)
        else:
            options = inp._choices
            all_options = list(options)
        s = raw.strip()
        if s in options:
            return s
        norm = {_norm_choice(k): k for k in options}
        if _norm_choice(s) in norm:
            return norm[_norm_choice(s)]
        if inp.table is not None and s in all_options:
            raise InputError(f"{inp.name}: table row {s!r} in {inp.table} is UNVERIFIED and is excluded by default",
                             fix="choose a verified row, or pass include_unverified=true knowingly", field=inp.name)
        close = difflib.get_close_matches(_norm_choice(s), list(norm), n=3, cutoff=0.5)
        hint = ("did you mean " + " or ".join(repr(norm[c]) for c in close) + "? " if close else "")
        listing = ", ".join(list(options)[:40]) + (" ..." if len(options) > 40 else "")
        raise InputError(f"{inp.name}: {raw!r} is not an allowed value", fix=f"{hint}allowed: {listing}",
                         field=inp.name)

    @staticmethod
    def _bool_value(inp: Input, raw: Any) -> bool:
        if isinstance(raw, bool):
            return raw
        if isinstance(raw, (int, float)) and raw in (0, 1):
            return bool(raw)
        if isinstance(raw, str) and raw.strip().lower() in ("true", "yes", "y", "1", "on"):
            return True
        if isinstance(raw, str) and raw.strip().lower() in ("false", "no", "n", "0", "off"):
            return False
        raise InputError(f"{inp.name}: expected true or false, got {raw!r}", field=inp.name,
                         fix="pass true or false")

    def _int_value(self, inp: Input, raw: Any, warnings: list[str], label: str = "") -> int:
        label = label or inp.name
        if isinstance(raw, bool):
            raise InputError(f"{label}: expected a whole number, got a boolean", field=inp.name)
        if isinstance(raw, str):
            try:
                raw = float(raw.strip())
            except ValueError:
                raise InputError(f"{label}: expected a whole number, got {raw!r}", field=inp.name,
                                 fix="pass a plain integer such as 20") from None
        if not isinstance(raw, (int, float)) or not math.isfinite(raw) or float(raw) != int(raw):
            raise InputError(f"{label}: expected a whole number, got {raw!r}", field=inp.name,
                             fix="pass a plain integer such as 20")
        v = int(raw)
        self._check_range(inp, float(v), str(v), warnings, label)
        return v

    # ---------------------------------------------------------------------------------------------
    def _resolve_names(self, given: dict) -> dict[str, Any]:
        """Map user keys (exact, alias, case-insensitive) to input names; refuse unknown keys."""
        imap = self.input_map
        alias = {a: i.name for i in self.inputs for a in i.aliases}
        lower = {i.name.lower(): i.name for i in self.inputs}
        out: dict[str, Any] = {}
        unknown = []
        for k, v in given.items():
            name = k if k in imap else alias.get(k) or lower.get(str(k).lower()) or alias.get(str(k).lower())
            if name is None:
                unknown.append(k)
                continue
            if name in out:
                raise InputError(f"input {name!r} was given twice (as {k!r})", field=name)
            out[name] = v
        if unknown:
            hints = []
            for k in unknown:
                c = difflib.get_close_matches(str(k).lower(), list(imap), n=1, cutoff=0.5)
                hints.append(f"{k!r}" + (f" (did you mean {c[0]!r}?)" if c else ""))
            raise InputError(f"{self.id}: unknown input(s) " + ", ".join(hints),
                             fix="valid inputs: " + self._inputs_brief(), field=str(unknown[0]))
        return out

    def _inputs_brief(self) -> str:
        parts = []
        for i in self.inputs:
            s = i.name
            if i.kind == "quantity":
                s += f" [{i.unit}]"
            elif i.kind == "choice":
                s += " [choice]"
            elif i.kind in ("bool", "int", "text"):
                s += f" [{i.kind}]"
            if i.many:
                s += " (list)"
            if i.optional:
                s += " (optional)"
            elif not i.required:
                s += f" (default {i.default})"
            parts.append(s)
        return ", ".join(parts)

    def _example_for(self, inp: Input) -> str:
        if inp.example is not None:
            return str(inp.example)
        for g in self.golden:
            if inp.name in g.inputs and g.inputs[inp.name] is not None:
                v = g.inputs[inp.name]
                return json.dumps(v) if isinstance(v, (list, tuple)) else str(v)
        if inp.default is not None:
            return str(inp.default)
        return f"1 {inp.unit}" if inp.kind == "quantity" else ""

    def prepare(self, inputs: dict, *, policy: str = "strict", registry: Any = None,
                include_unverified: bool = False) -> tuple[dict[str, Any], dict[str, dict], list[str]]:
        """Parse, convert and validate user inputs. Returns (values in declared units, echo, warnings)."""
        if inputs is None:
            inputs = {}
        if not isinstance(inputs, dict):
            raise InputError(f"{self.id}: inputs must be an object mapping input names to values",
                             fix="valid inputs: " + self._inputs_brief())
        if registry is None:
            from .context import current_registry
            registry = current_registry()
        given = self._resolve_names(inputs)
        missing = [i for i in self.inputs if i.required and (i.name not in given or given[i.name] is None)]
        if missing:
            need = "; ".join(f"{i.name} ({i.description}; e.g. '{self._example_for(i)}')" if i.kind == "quantity"
                             else f"{i.name} ({i.description})" for i in missing)
            raise InputError(f"{self.id}: missing required input(s): " + ", ".join(i.name for i in missing),
                             fix="provide " + need, field=missing[0].name)
        values: dict[str, Any] = {}
        echo: dict[str, dict] = {}
        warnings: list[str] = []
        for inp in self.inputs:
            if inp.name not in given:
                if inp.optional:
                    values[inp.name] = None
                    echo[inp.name] = {"value": None, "omitted": True}
                    continue
                values[inp.name] = inp._default_value
                echo[inp.name] = {"value": inp._default_value, "default_used": True}
                if inp.kind == "quantity":
                    echo[inp.name]["unit"] = inp.unit
                continue
            raw = given[inp.name]
            if inp.optional and raw is None:
                values[inp.name] = None
                echo[inp.name] = {"value": None, "omitted": True}
                continue
            if inp.many:
                items = self._as_list(inp, raw)
                vals = [self._coerce_one(inp, x, policy, registry, include_unverified, warnings,
                                         f"{inp.name}[{j}]") for j, x in enumerate(items)]
                values[inp.name] = vals
                echo[inp.name] = {"value": vals}
            else:
                v = self._coerce_one(inp, raw, policy, registry, include_unverified, warnings, inp.name)
                values[inp.name] = v
                echo[inp.name] = {"value": v}
            if inp.kind == "quantity":
                echo[inp.name]["unit"] = inp.unit
                if isinstance(raw, (str, list)):
                    echo[inp.name]["given"] = raw
        self._check_constraints(values)
        return values, echo, warnings

    def _as_list(self, inp: Input, raw: Any) -> list:
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError:
                raw = None
        if not isinstance(raw, (list, tuple)):
            ex = self._example_for(inp)
            raise InputError(f"{inp.name}: expects a list (JSON array) of values", field=inp.name,
                             fix=f"pass e.g. {ex if ex.startswith('[') else '[' + repr(ex) + ', ...]'}")
        if not inp.min_items <= len(raw) <= inp.max_items:
            raise InputError(f"{inp.name}: needs between {inp.min_items} and {inp.max_items} items, got {len(raw)}",
                             field=inp.name)
        return list(raw)

    def _coerce_one(self, inp: Input, raw: Any, policy: str, registry: Any, include_unverified: bool,
                    warnings: list[str], label: str) -> Any:
        """One user value -> value in the declared unit / kind, range-checked."""
        if inp.kind == "quantity":
            c = convert_to(raw, inp._unit, policy=policy, name=label)
            warnings.extend(c.notes)
            self._check_range(inp, c.value, c.given.strip("'"), warnings, label)
            return c.value
        if inp.kind == "int":
            return self._int_value(inp, raw, warnings, label)
        if inp.kind == "choice":
            return self._choice_value(inp, raw, registry, include_unverified)
        if inp.kind == "bool":
            return self._bool_value(inp, raw)
        if not isinstance(raw, str):
            raise InputError(f"{label}: expected text, got {type(raw).__name__}", field=inp.name)
        if len(raw) > _MAX_TEXT:
            raise InputError(f"{label}: text longer than {_MAX_TEXT} characters", field=inp.name)
        return raw

    def _check_constraints(self, values: dict[str, Any]) -> None:
        for c in self.constraints:
            try:
                ok = bool(c.check(values))
            except Exception as e:  # a constraint must never crash the tool
                raise CalculationError(f"{self.id}: constraint {c.text!r} could not be evaluated: {e}") from None
            if not ok:
                shown = ", ".join(f"{k} = {fmt_quantity(v, self.input_map[k].unit) if isinstance(v, float) else v}"
                                  for k, v in values.items() if k in c.text)
                raise InputError(f"{self.id}: constraint violated: {c.text}" + (f" (got {shown})" if shown else ""),
                                 fix=c.fix or f"change the inputs so that {c.text}")

    def _validate_values(self, values: dict[str, Any]) -> dict[str, Any]:
        """For compute(): values already in declared units; apply defaults and check types/ranges."""
        imap = self.input_map
        unknown = [k for k in values if k not in imap]
        if unknown:
            raise InputError(f"{self.id}: unknown input(s) {unknown}", fix="valid inputs: " + self._inputs_brief())
        from .context import current_registry
        out: dict[str, Any] = {}
        warn: list[str] = []
        for inp in self.inputs:
            if inp.name not in values or (inp.optional and values[inp.name] is None):
                if inp.required:
                    raise InputError(f"{self.id}: missing required input {inp.name!r}", field=inp.name)
                out[inp.name] = None if inp.optional else inp._default_value
                continue
            v = values[inp.name]
            items = self._as_list(inp, v) if inp.many else [v]
            res = []
            for j, x in enumerate(items):
                label = f"{inp.name}[{j}]" if inp.many else inp.name
                if inp.kind == "quantity":
                    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
                        raise InputError(f"{self.id}: {label} must be a finite number in {inp.unit} for compute(); "
                                         "use run() to pass strings with units", field=inp.name)
                    self._check_range(inp, float(x), "", warn, label)
                    res.append(float(x))
                elif inp.kind == "int":
                    res.append(self._int_value(inp, x, warn, label))
                elif inp.kind == "bool":
                    res.append(self._bool_value(inp, x))
                elif inp.kind == "choice":
                    res.append(self._choice_value(inp, x, current_registry(), False))
                else:
                    if not isinstance(x, str):
                        raise InputError(f"{label}: expected text", field=inp.name)
                    res.append(x)
            out[inp.name] = res if inp.many else res[0]
        self._check_constraints(out)
        return out

    def _execute(self, values: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
        try:
            raw = self.fn(**values)
        except EngCalcError:
            raise
        except ZeroDivisionError:
            raise CalculationError(f"{self.id}: division by zero - an input is probably zero, or two inputs "
                                   "that must differ are equal", fix="check the inputs") from None
        except OverflowError:
            raise CalculationError(f"{self.id}: numeric overflow - the inputs are far outside a sensible range",
                                   fix="check the inputs and their units") from None
        except ValueError as e:
            raise CalculationError(f"{self.id}: math error ({e}) - the inputs are outside the formula's domain",
                                   fix="check the inputs and their units") from None
        except Exception as e:
            raise CalculationError(f"{self.id}: internal error {type(e).__name__}: {e}",
                                   fix="this is a bug in the calculator; report it") from None
        if not isinstance(raw, dict):
            raise CalculationError(f"{self.id}: calculator returned {type(raw).__name__}, expected a dict (bug)")
        out = dict(raw)
        warnings = out.pop("_warnings", []) or []
        if isinstance(warnings, str):
            warnings = [warnings]
        omap = self.output_map
        missing = [k for k in omap if k not in out]
        extra = [k for k in out if k not in omap]
        if missing or extra:
            raise CalculationError(f"{self.id}: outputs do not match the declaration (missing {missing}, extra "
                                   f"{extra}) - bug in the calculator")
        for k, o in omap.items():
            v = out[k]
            if o.many:
                if not isinstance(v, (list, tuple)):
                    raise CalculationError(f"{self.id}: output {k!r} must be a list (bug)")
                out[k] = [self._check_out_value(k, o, x, warnings, f"{k}[{j}]") for j, x in enumerate(v)]
            else:
                out[k] = self._check_out_value(k, o, v, warnings, k)
        return out, [str(w) for w in warnings]

    def _check_out_value(self, k: str, o: Output, v: Any, warnings: list, label: str) -> Any:
        if o.kind == "quantity":
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise CalculationError(f"{self.id}: output {label!r} is not a number (bug)")
            if not math.isfinite(v):
                raise CalculationError(f"{self.id}: output {label!r} is not finite ({v}); the inputs are outside "
                                       "the range where the formula is defined", fix="check the inputs")
            v = float(v)
        elif o.kind == "int":
            if isinstance(v, bool) or not isinstance(v, (int, float)) or float(v) != int(v):
                raise CalculationError(f"{self.id}: output {label!r} is not a whole number (bug)")
            v = int(v)
        elif o.kind == "bool":
            if not isinstance(v, bool):
                raise CalculationError(f"{self.id}: output {label!r} is not a bool (bug)")
        elif not isinstance(v, str):
            raise CalculationError(f"{self.id}: output {label!r} is not text (bug)")
        if o.kind in ("quantity", "int") and (o.min is not None or o.max is not None):
            if (o.min is not None and v < o.min) or (o.max is not None and v > o.max):
                rng = f"{'-inf' if o.min is None else fmt_number(o.min)} .. " \
                      f"{'inf' if o.max is None else fmt_number(o.max)} {o.unit}"
                msg = (f"{self.id}: result {label} = {fmt_quantity(v, o.unit)} is outside the valid range "
                       f"{rng}" + (f" ({o.bound_note})" if o.bound_note else ""))
                if o.warn_only:
                    warnings.append(msg)
                else:
                    raise RangeError(msg, fix="the inputs lead outside the validity of this calculator; "
                                              "change them or use a different method", field=k)
        return v

    # ---------------------------------------------------------------------------------------------
    def compute(self, **values: Any) -> dict[str, Any]:
        """Programmatic call with values already in the DECLARED units (floats / str / bool / int).
        Defaults, ranges and constraints are applied. Returns {output_name: value in declared unit}."""
        vals = self._validate_values(values)
        out, _ = self._execute(vals)
        return out

    def run(self, inputs: dict | None = None, *, policy: str = "strict", output_units: dict | None = None,
            registry: Any = None, include_unverified: bool = False) -> dict[str, Any]:
        """Full user-facing run: parse units, check ranges, compute, convert outputs, attach provenance.
        Raises EngCalcError subclasses on bad input (the API layer turns them into error dicts)."""
        if registry is None:
            from .context import current_registry
            registry = current_registry()
        with run_context(registry) as ctx:
            values, echo, warnings = self.prepare(inputs or {}, policy=policy, registry=registry,
                                                  include_unverified=include_unverified)
            out, w2 = self._execute(values)
            tables_used = list(ctx.tables_used)
        warnings.extend(w2)
        if self.confidence == "unverified":
            warnings.insert(0, "UNVERIFIED calculator: its formula/values have not been checked against the "
                               "cited source; do not rely on this result without an independent check")
        elif self.confidence == "low":
            warnings.insert(0, "LOW-confidence calculator (rule of thumb or typical values); treat the result as "
                               "an estimate")
        outputs = self._format_outputs(out, output_units or {})
        result: dict[str, Any] = {
            "ok": True,
            "id": self.id,
            "title": self.title,
            "outputs": outputs,
            "inputs": echo,
            "formula": list(self.formula),
            "assumptions": list(self.assumptions),
            "citations": [c.text() for c in self.citations],
            "confidence": self.confidence,
        }
        if self.accuracy:
            result["accuracy"] = self.accuracy
        if tables_used:
            result["tables_used"] = tables_used
        if warnings:
            result["warnings"] = list(dict.fromkeys(warnings))
        return result

    def _format_outputs(self, out: dict[str, Any], output_units: dict) -> dict[str, dict]:
        if not isinstance(output_units, dict):
            raise InputError("output_units must be an object mapping output names to units, e.g. {'width': 'mil'}")
        omap = self.output_map
        bad = [k for k in output_units if k not in omap]
        if bad:
            raise InputError(f"{self.id}: output_units names unknown outputs {bad}",
                             fix="outputs: " + ", ".join(omap))
        res: dict[str, dict] = {}
        for k, o in omap.items():
            v = out[k]
            vals = v if o.many else [v]
            unit = o.unit
            if o.kind == "quantity" and k in output_units and output_units[k] not in (None, "", o.unit):
                unit = str(output_units[k])
                try:
                    vals = [convert(x, o._unit, unit) for x in vals]
                except EngCalcError as e:
                    raise type(e)(f"output {k}: cannot express in {unit!r}: {e.message}", fix=e.fix,
                                  field=k) from None
            if o.kind == "quantity" and o.sig is None and parse_unit(unit).dim == CURRENCY:
                texts = [f"{x:.2f} {unit}" for x in vals]
            elif o.kind == "quantity":
                texts = [fmt_quantity(x, unit, o.sig or 5) for x in vals]
            elif o.kind == "bool":
                texts = [str(x).lower() for x in vals]
            else:
                texts = [str(x) for x in vals]
            if o.many:
                text = "[" + ", ".join(texts[:12]) + (f", ... ({len(texts)} items)]" if len(texts) > 12 else "]")
                entry: dict[str, Any] = {"value": vals, "text": text}
            else:
                entry = {"value": vals[0], "text": texts[0]}
            if o.kind in ("quantity", "int"):
                entry["unit"] = unit
            entry["description"] = o.description
            res[k] = entry
        return res

    # ---------------------------------------------------------------------------------------------
    def run_goldens(self, registry: Any = None) -> list[GoldenOutcome]:
        outcomes = []
        for gi, g in enumerate(self.golden):
            try:
                outcomes.append(self._run_golden(gi, g, registry))
            except Exception as e:  # never let a golden crash the test runner
                outcomes.append(GoldenOutcome(self.id, gi, False, f"golden crashed: {type(e).__name__}: {e}",
                                              g.source, g.kind))
        return outcomes

    def _run_golden(self, gi: int, g: Golden, registry: Any) -> GoldenOutcome:
        def done(ok: bool, msg: str) -> GoldenOutcome:
            return GoldenOutcome(self.id, gi, ok, msg, g.source, g.kind)
        try:
            res = self.run(g.inputs, policy=g.policy, registry=registry)
        except EngCalcError as e:
            if g.raises is not None:
                want = ERROR_TYPES[g.raises]
                if isinstance(e, want):
                    return done(True, f"refused as expected ({type(e).__name__}: {e.message})")
                return done(False, f"expected {g.raises} but got {type(e).__name__}: {e.message}")
            return done(False, f"run failed: {type(e).__name__}: {e}")
        if g.raises is not None:
            return done(False, f"expected {g.raises} but the run succeeded: "
                               + ", ".join(f"{k}={v['text']}" for k, v in res["outputs"].items()))
        fails = []
        for k, exp in g.expected.items():
            o = self.output_map[k]
            got_all = res["outputs"][k]["value"]
            if o.many:
                if not isinstance(exp, (list, tuple)) or len(exp) != len(got_all):
                    fails.append(f"{k}: expected a list of {len(exp) if isinstance(exp, (list, tuple)) else '?'} "
                                 f"items, got {len(got_all)}")
                    continue
                pairs = [(f"{k}[{j}]", e, gv) for j, (e, gv) in enumerate(zip(exp, got_all))]
            else:
                pairs = [(k, exp, got_all)]
            for label, e, got in pairs:
                if o.kind in ("text", "bool"):
                    if got != e:
                        fails.append(f"{label}: expected {e!r}, got {got!r}")
                    continue
                exp_v = convert_to(e, o._unit, policy="strict", name=label).value if isinstance(e, str) else float(e)
                rt = g.tol.get(k, g.rel_tol)
                if not math.isclose(got, exp_v, rel_tol=rt, abs_tol=g.abs_tol):
                    err = abs(got - exp_v) / abs(exp_v) if exp_v else abs(got - exp_v)
                    fails.append(f"{label}: expected {fmt_quantity(exp_v, o.unit, 8)}, got "
                                 f"{fmt_quantity(got, o.unit, 8)} (rel err {err:.3g} > tol {rt:g})")
        if fails:
            return done(False, "; ".join(fails))
        return done(True, "ok")

    # ---------------------------------------------------------------------------------------------
    def input_spec(self, inp: Input) -> dict[str, Any]:
        d: dict[str, Any] = {"name": inp.name, "kind": inp.kind, "description": inp.description,
                             "required": inp.required}
        if inp.kind in ("quantity", "int"):
            d["unit"] = inp.unit
            d["quantity"] = inp._unit.quantity
        for b, v in inp._bounds.items():
            d[b] = v
        if inp.range_note:
            d["range_note"] = inp.range_note
        if inp.soft_note:
            d["soft_note"] = inp.soft_note
        if inp.default is not None:
            d["default"] = inp.default
            d["default_note"] = inp.default_note
        if inp.kind == "choice":
            if inp.table:
                d["table"] = inp.table
            else:
                d["choices"] = list(inp._choices)
                if any(inp._choices.values()):
                    d["choice_descriptions"] = dict(inp._choices)
        ex = self._example_for(inp)
        if ex:
            d["example"] = ex
        if inp.aliases:
            d["aliases"] = list(inp.aliases)
        if inp.optional:
            d["optional"] = True
        if inp.many:
            d["many"] = True
            d["min_items"], d["max_items"] = inp.min_items, inp.max_items
        return d

    def describe(self, registry: Any = None) -> dict[str, Any]:
        d: dict[str, Any] = {
            "id": self.id, "title": self.title, "domain": self.domain, "description": self.description,
            "confidence": self.confidence,
            "inputs": [self.input_spec(i) for i in self.inputs],
            "outputs": [{"name": o.name, "kind": o.kind, "description": o.description,
                         **({"unit": o.unit, "quantity": o._unit.quantity} if o._unit is not None else {}),
                         **({"many": True} if o.many else {})}
                        for o in self.outputs],
            "formula": list(self.formula), "assumptions": list(self.assumptions),
            "citations": [c.text() for c in self.citations],
        }
        if registry is not None:
            for spec in d["inputs"]:
                if spec.get("table"):
                    try:
                        spec["choices"] = registry.table(spec["table"]).choices()
                    except EngCalcError:
                        pass
        if self.accuracy:
            d["accuracy"] = self.accuracy
        if self.constraints:
            d["constraints"] = [c.text for c in self.constraints]
        if self.notes:
            d["notes"] = list(self.notes)
        g = next((g for g in self.golden if g.raises is None), None)
        if g is not None:
            d["example"] = {"inputs": dict(g.inputs), "expected": dict(g.expected), "source": g.source}
        if self.tags:
            d["tags"] = list(self.tags)
        return d

    def summary(self) -> dict[str, Any]:
        return {"id": self.id, "title": self.title, "domain": self.domain, "confidence": self.confidence,
                "inputs": self._inputs_brief(),
                "outputs": ", ".join(f"{o.name}" + (f" [{o.unit}]" if o._unit is not None else "")
                                     for o in self.outputs)}

    def json_schema(self, registry: Any = None) -> dict[str, Any]:
        """Function-calling schema for this calculator's inputs (OpenAI / Ollama 'parameters' format)."""
        props: dict[str, Any] = {}
        required = []
        for inp in self.inputs:
            desc = inp.description.rstrip(".")
            if inp.kind == "quantity":
                q = inp._unit.quantity
                rng = []
                b = inp._bounds
                for key, sym in (("min", ">="), ("gt", ">"), ("max", "<="), ("lt", "<")):
                    if key in b:
                        rng.append(f"{sym} {fmt_quantity(b[key], inp.unit)}")
                ex = self._example_for(inp)
                p: dict[str, Any] = {
                    "type": "string" if not (inp._unit.dim.dimensionless and inp._unit.level is None)
                    else ["number", "string"],
                    "description": f"{desc}. {q}; give the value WITH a unit, e.g. '{ex}' (declared unit "
                                   f"{inp.unit}; any {q} unit is converted)"
                                   + (f". Valid: {', '.join(rng)}" if rng else "")
                                   + (f" ({inp.range_note})" if inp.range_note else "")}
                if ex:
                    p["examples"] = [ex]
            elif inp.kind == "int":
                p = {"type": "integer", "description": desc}
                if "min" in inp._bounds:
                    p["minimum"] = int(math.ceil(inp._bounds["min"]))
                if "max" in inp._bounds:
                    p["maximum"] = int(math.floor(inp._bounds["max"]))
            elif inp.kind == "choice":
                p = {"type": "string", "description": desc}
                if inp.table:
                    choices = []
                    if registry is not None:
                        try:
                            choices = registry.table(inp.table).choices()
                        except EngCalcError:
                            choices = []
                    if choices:
                        p["enum"] = choices
                    p["description"] += f" (a row key of table {inp.table})"
                else:
                    p["enum"] = list(inp._choices)
            elif inp.kind == "bool":
                p = {"type": "boolean", "description": desc}
            else:
                p = {"type": "string", "description": desc}
            if inp.many:
                item = {k: v for k, v in p.items() if k not in ("description", "examples")}
                p = {"type": "array", "items": item, "minItems": inp.min_items, "maxItems": inp.max_items,
                     "description": "LIST of values: " + p["description"]}
            if inp.optional:
                p["description"] += " (optional: omit it if unknown / to have it calculated)"
            if inp.default is not None:
                p["default"] = inp.default
            props[inp.name] = p
            if inp.required:
                required.append(inp.name)
        return {
            "name": self.id,
            "description": f"{self.title}. {self.description}".strip(),
            "parameters": {"type": "object", "properties": props, "required": required,
                           "additionalProperties": False},
        }


def calculator(*, id: str, title: str, description: str, inputs: Iterable[Input], outputs: Iterable[Output],
               formula: Iterable, assumptions: Iterable[str], citations: Iterable[Citation], confidence: str,
               golden: Iterable[Golden], tags: Iterable[str] = (), domain: str | None = None,
               accuracy: str = "", constraints: Iterable[Constraint] = (),
               notes: Iterable[str] = ()) -> Callable[[Callable], Calculator]:
    """Decorator: turns a plain function into a validated Calculator (see module docstring)."""
    def deco(fn: Callable) -> Calculator:
        return Calculator(fn, id=id, title=title, description=description, inputs=inputs, outputs=outputs,
                          formula=formula, assumptions=assumptions, citations=citations, confidence=confidence,
                          golden=golden, tags=tags, domain=domain, accuracy=accuracy, constraints=constraints,
                          notes=notes)
    return deco


_ = (CONFIDENCE_LEVELS, NotFoundError)  # re-exported names used by other modules
