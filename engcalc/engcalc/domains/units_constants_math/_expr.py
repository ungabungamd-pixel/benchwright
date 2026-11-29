"""Safe expression engine for the expression evaluator and the numeric solvers (no calculators here).

NO eval/exec: the expression is parsed with the standard-library `ast` module, every node is checked against a
whitelist (numbers, the declared variable names, pi/e/tau, + - * / % // ** and ^, comparisons, and/or/not,
'a if cond else b', calls of whitelisted math functions) and then either

* compiled into nested Python closures over floats (compile_float - fast, for root finding, quadrature, ODEs), or
* interpreted on engcalc Quantity objects (eval_quantity - dimension-checked, for evaluate_expression).

Integer literals are converted to floats before evaluation, so '9**9**9' overflows quickly instead of building
a huge integer; expression length and node count are capped.
"""
from __future__ import annotations

import ast
import math
import re
from fractions import Fraction
from typing import Callable

from engcalc.core import CalculationError, DimensionError, EngCalcError, InputError, Quantity, UnitError, parse_unit

MAX_LEN = 2000
MAX_NODES = 800
_ANGLE = parse_unit("rad").dim
_DIMLESS = parse_unit("1").dim

_UNICODE = [("\u00d7", "*"), ("\u22c5", "*"), ("\u00b7", "*"), ("\u00f7", "/"), ("\u2212", "-"), ("\u03c0", "pi"),
            ("\u00b2", "^2"), ("\u00b3", "^3"), ("\u221a", "sqrt"), ("\u2013", "-")]
CONSTANTS = {"pi": math.pi, "e": math.e, "tau": math.tau}
_BRACKET = re.compile(r"\[([^\[\]]*)\]")


def _cbrt(x: float) -> float:
    return math.copysign(abs(x) ** (1.0 / 3.0), x)


def _sign(x: float) -> float:
    return 0.0 if x == 0 else math.copysign(1.0, x)


def _intarg(name: str, x: float, hi: int) -> int:
    if x != int(x) or x < 0 or x > hi:
        raise RangeError_(f"{name}() needs a whole number from 0 to {hi}, got {x:g}")
    return int(x)


def RangeError_(msg: str) -> Exception:      # noqa: N802  (local factory to keep imports small)
    from engcalc.core import RangeError
    return RangeError(msg, fix="check the function arguments")


def _factorial(n: float) -> float:
    return float(math.factorial(_intarg("factorial", n, 170)))


def _comb(n: float, k: float) -> float:
    return float(math.comb(_intarg("comb", n, 1000), _intarg("comb", k, 1000)))


def _perm(n: float, k: float) -> float:
    return float(math.perm(_intarg("perm", n, 1000), _intarg("perm", k, 1000)))


def _round(x: float, n: float = 0.0) -> float:
    if n != int(n) or abs(n) > 15:
        raise RangeError_("round(x, n) needs a whole number of digits n between -15 and 15")
    return float(round(x, int(n)))


def _log(x: float, base: float | None = None) -> float:
    return math.log(x) if base is None else math.log(x, base)


# name -> (function, min args, max args (None = any), help)
FUNCTIONS: dict[str, tuple[Callable, int, int | None, str]] = {
    "sqrt": (math.sqrt, 1, 1, "square root"), "cbrt": (_cbrt, 1, 1, "cube root (real)"),
    "exp": (math.exp, 1, 1, "e^x"), "ln": (math.log, 1, 1, "natural log"),
    "log": (_log, 1, 2, "log(x) natural log, log(x, base)"), "log10": (math.log10, 1, 1, "base-10 log"),
    "log2": (math.log2, 1, 1, "base-2 log"),
    "sin": (math.sin, 1, 1, "sine (radians)"), "cos": (math.cos, 1, 1, "cosine (radians)"),
    "tan": (math.tan, 1, 1, "tangent (radians)"), "asin": (math.asin, 1, 1, "arcsine -> radians"),
    "acos": (math.acos, 1, 1, "arccosine -> radians"), "atan": (math.atan, 1, 1, "arctangent -> radians"),
    "atan2": (math.atan2, 2, 2, "atan2(y, x) -> radians"),
    "sind": (lambda x: math.sin(math.radians(x)), 1, 1, "sine of degrees"),
    "cosd": (lambda x: math.cos(math.radians(x)), 1, 1, "cosine of degrees"),
    "tand": (lambda x: math.tan(math.radians(x)), 1, 1, "tangent of degrees"),
    "asind": (lambda x: math.degrees(math.asin(x)), 1, 1, "arcsine -> degrees"),
    "acosd": (lambda x: math.degrees(math.acos(x)), 1, 1, "arccosine -> degrees"),
    "atand": (lambda x: math.degrees(math.atan(x)), 1, 1, "arctangent -> degrees"),
    "atan2d": (lambda y, x: math.degrees(math.atan2(y, x)), 2, 2, "atan2(y, x) -> degrees"),
    "sinh": (math.sinh, 1, 1, ""), "cosh": (math.cosh, 1, 1, ""), "tanh": (math.tanh, 1, 1, ""),
    "asinh": (math.asinh, 1, 1, ""), "acosh": (math.acosh, 1, 1, ""), "atanh": (math.atanh, 1, 1, ""),
    "deg": (math.degrees, 1, 1, "deg(x): x in radians (or an angle [x rad]) -> the number of degrees"),
    "rad": (math.radians, 1, 1, "rad(x): x = a number of degrees -> radians (an angle quantity in unit mode)"),
    "abs": (abs, 1, 1, "absolute value"), "sign": (_sign, 1, 1, "-1, 0 or 1"),
    "min": (min, 1, None, "smallest argument"), "max": (max, 1, None, "largest argument"),
    "floor": (lambda x: float(math.floor(x)), 1, 1, ""), "ceil": (lambda x: float(math.ceil(x)), 1, 1, ""),
    "trunc": (lambda x: float(math.trunc(x)), 1, 1, ""), "round": (_round, 1, 2, "round(x[, digits]), half to even"),
    "hypot": (math.hypot, 1, None, "sqrt(a^2 + b^2 + ...)"), "pow": (lambda a, b: _pow(a, b), 2, 2, "a^b"),
    "gamma": (math.gamma, 1, 1, "gamma function"), "lgamma": (math.lgamma, 1, 1, "ln |gamma(x)|"),
    "erf": (math.erf, 1, 1, "error function"), "erfc": (math.erfc, 1, 1, "complementary error function"),
    "factorial": (_factorial, 1, 1, "n! (n <= 170)"), "comb": (_comb, 2, 2, "n choose k"),
    "perm": (_perm, 2, 2, "permutations n P k"),
}
FUNCTION_LIST = ", ".join(sorted(FUNCTIONS))


def _pow(a: float, b: float) -> float:
    r = a ** b
    if isinstance(r, complex):
        raise RangeError_(f"{a:g} ** {b:g} is not a real number (negative base with a fractional exponent)")
    return r


def normalise(text: str, *, what: str = "expression") -> str:
    if not isinstance(text, str):
        raise InputError(f"the {what} must be a string such as 'x**2 - 2'")
    s = text.strip()
    for a, b in _UNICODE:
        s = s.replace(a, b)
    if not s:
        raise InputError(f"the {what} is empty", fix="give a formula such as 'x**2 - 2'")
    if len(s) > MAX_LEN:
        raise InputError(f"the {what} is longer than {MAX_LEN} characters", fix="split it into shorter pieces")
    if not s.isascii():
        bad = sorted({ch for ch in s if ord(ch) > 127})
        raise InputError(f"the {what} contains characters that are not allowed: {bad!r}",
                         fix="use ASCII: * for multiply, / divide, ** or ^ power, sqrt(), pi")
    if "\\" in s or ";" in s or "__" in s:
        raise InputError(f"the {what} contains forbidden syntax", fix="use only numbers, names, operators and "
                                                                     "math functions")
    return s.replace("^", "**")


def parse(text: str, *, what: str = "expression") -> ast.Expression:
    s = normalise(text, what=what)
    return _parse_norm(s, text, what)


def _parse_norm(s: str, original: str, what: str) -> ast.Expression:
    try:
        tree = ast.parse(s, mode="eval")
    except SyntaxError as e:
        hint = "use * for multiplication (2*x, not 2x), ** or ^ for powers, balanced parentheses"
        if re.search(r"\d\s*[A-Za-z]", s):
            hint += "; units go in square brackets, e.g. [3 m] (only in evaluate_expression)"
        raise InputError(f"cannot read the {what} {original!r}: {e.msg} (column {e.offset})", fix=hint) from None
    except (RecursionError, MemoryError, ValueError) as e:
        raise InputError(f"cannot read the {what}: {type(e).__name__}", fix="simplify the expression") from None
    n = sum(1 for _ in ast.walk(tree))
    if n > MAX_NODES:
        raise InputError(f"the {what} is too complex ({n} syntax nodes > {MAX_NODES})", fix="simplify it")
    return tree


def names_used(tree: ast.AST) -> set[str]:
    return {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}


def _unknown(name: str, variables) -> InputError:
    if name in FUNCTIONS:
        return InputError(f"{name!r} is a function: call it with parentheses, e.g. {name}(x)")
    allowed = ", ".join(sorted(variables)) or "(none)"
    return InputError(f"unknown name {name!r} in the expression",
                      fix=f"variables available: {allowed}; constants: pi, e, tau; functions: {FUNCTION_LIST}")


_BIN = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b,
        ast.Div: lambda a, b: a / b, ast.Pow: _pow, ast.Mod: lambda a, b: a % b,
        ast.FloorDiv: lambda a, b: float(a // b)}
_CMP = {ast.Lt: lambda a, b: a < b, ast.LtE: lambda a, b: a <= b, ast.Gt: lambda a, b: a > b,
        ast.GtE: lambda a, b: a >= b, ast.Eq: lambda a, b: a == b, ast.NotEq: lambda a, b: a != b}


# ================================================================================================ float mode
def compile_float(text: str, variables: list[str] | tuple[str, ...], *, what: str = "expression"
                  ) -> Callable[[dict], float]:
    """Compile an expression of the named variables into fn(env: dict[str, float]) -> float."""
    s = normalise(text, what=what)
    if "[" in s or "]" in s:
        raise InputError(f"units in square brackets are not allowed in this {what}",
                         fix="give plain numbers in the units the calculator states (e.g. x in the same unit "
                             "as the bracket a, b)")
    tree = _parse_norm(s, text, what)
    var = set(variables)
    for nm in names_used(tree):
        if nm not in var and nm not in CONSTANTS and nm not in FUNCTIONS:
            raise _unknown(nm, var)
    return _cf(tree.body, var, what)


def _cf(node: ast.AST, var: set[str], what: str) -> Callable[[dict], float]:
    if isinstance(node, ast.Constant):
        v = node.value
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise InputError(f"only numbers are allowed as constants in the {what}, got {v!r}")
        try:
            f = float(v)
        except OverflowError:
            raise InputError(f"the number {v} in the {what} is too large") from None
        return lambda env: f
    if isinstance(node, ast.Name):
        nm = node.id
        if nm in var:
            return lambda env: env[nm]
        if nm in CONSTANTS:
            c = CONSTANTS[nm]
            return lambda env: c
        raise _unknown(nm, var)
    if isinstance(node, ast.BinOp):
        op = _BIN.get(type(node.op))
        if op is None:
            raise InputError(f"operator {type(node.op).__name__} is not allowed (use + - * / ** % //)")
        lf, rf = _cf(node.left, var, what), _cf(node.right, var, what)
        return lambda env: op(lf(env), rf(env))
    if isinstance(node, ast.UnaryOp):
        of = _cf(node.operand, var, what)
        if isinstance(node.op, ast.USub):
            return lambda env: -of(env)
        if isinstance(node.op, ast.UAdd):
            return of
        if isinstance(node.op, ast.Not):
            return lambda env: 0.0 if of(env) else 1.0
        raise InputError("operator ~ is not allowed")
    if isinstance(node, ast.Compare):
        parts = [_cf(node.left, var, what)] + [_cf(c, var, what) for c in node.comparators]
        ops = []
        for o in node.ops:
            if type(o) not in _CMP:
                raise InputError(f"comparison {type(o).__name__} is not allowed")
            ops.append(_CMP[type(o)])

        def cmp(env):
            vals = [p(env) for p in parts]
            return 1.0 if all(op(vals[i], vals[i + 1]) for i, op in enumerate(ops)) else 0.0
        return cmp
    if isinstance(node, ast.BoolOp):
        parts = [_cf(v, var, what) for v in node.values]
        if isinstance(node.op, ast.And):
            return lambda env: 1.0 if all(p(env) for p in parts) else 0.0
        return lambda env: 1.0 if any(p(env) for p in parts) else 0.0
    if isinstance(node, ast.IfExp):
        tf, bf, ef = _cf(node.test, var, what), _cf(node.body, var, what), _cf(node.orelse, var, what)
        return lambda env: bf(env) if tf(env) else ef(env)
    if isinstance(node, ast.Call):
        fn, args = _check_call(node, what)
        argf = [_cf(a, var, what) for a in args]
        return lambda env: float(fn(*[a(env) for a in argf]))
    raise InputError(f"{type(node).__name__} is not allowed in the {what}",
                     fix="use numbers, variable names, + - * / ** ^ %, comparisons, 'a if c else b' and the math "
                         "functions " + FUNCTION_LIST)


def _check_call(node: ast.Call, what: str) -> tuple[Callable, list[ast.AST]]:
    if not isinstance(node.func, ast.Name) or node.func.id not in FUNCTIONS:
        nm = node.func.id if isinstance(node.func, ast.Name) else type(node.func).__name__
        raise InputError(f"unknown function {nm!r} in the {what}", fix="functions: " + FUNCTION_LIST)
    if node.keywords or any(isinstance(a, ast.Starred) for a in node.args):
        raise InputError("function arguments must be plain positional values")
    fn, lo, hi, _ = FUNCTIONS[node.func.id]
    n = len(node.args)
    if n < lo or (hi is not None and n > hi):
        want = f"{lo}" if lo == hi else (f"{lo} or more" if hi is None else f"{lo} to {hi}")
        raise InputError(f"{node.func.id}() takes {want} argument(s), got {n}")
    return fn, node.args


def float_call(fn: Callable[[dict], float], env: dict, what: str = "expression") -> float:
    """Evaluate a compiled float expression, turning math errors into clear refusals."""
    try:
        v = fn(env)
    except ZeroDivisionError:
        raise CalculationError(f"division by zero while evaluating the {what} at "
                               + ", ".join(f"{k} = {v:.6g}" for k, v in env.items())) from None
    except OverflowError:
        raise CalculationError(f"numeric overflow while evaluating the {what} at "
                               + ", ".join(f"{k} = {v:.6g}" for k, v in env.items())) from None
    except ValueError as e:
        raise CalculationError(f"math domain error ({e}) while evaluating the {what} at "
                               + ", ".join(f"{k} = {v:.6g}" for k, v in env.items()),
                               fix="check the formula and the interval (e.g. sqrt or log of a negative number)"
                               ) from None
    except TypeError as e:
        raise CalculationError(f"cannot evaluate the {what}: {e}") from None
    if not math.isfinite(v):
        raise CalculationError(f"the {what} is not finite ({v}) at "
                               + ", ".join(f"{k} = {x:.6g}" for k, x in env.items()),
                               fix="check the formula and the interval")
    return v


# ================================================================================================ unit mode
def split_brackets(text: str) -> tuple[str, dict[str, Quantity], list[str]]:
    """Replace [<number> <unit>] literals by placeholder names; returns (expression, quantities, notes)."""
    if not isinstance(text, str):
        raise InputError("the expression must be a string")
    s = text
    for a, b in _UNICODE:
        if a not in ("\u00b2", "\u00b3"):      # keep superscripts inside units for the unit parser
            s = s.replace(a, b)
    q: dict[str, Quantity] = {}
    notes: list[str] = []

    def rep(m):
        lit = m.group(1).strip()
        name = f"q{len(q)}_"
        try:
            qq = Quantity.parse(lit)
        except EngCalcError as e:
            raise InputError(f"cannot read the quantity [{lit}]: {e.message}", fix=e.fix or
                             "write a number and a unit inside the brackets, e.g. [12.5 mm]") from None
        _temp_note(lit, notes)
        q[name] = qq
        return f" {name} "
    s = _BRACKET.sub(rep, s)
    if "[" in s or "]" in s:
        raise InputError("unbalanced or nested square brackets in the expression",
                         fix="write each quantity as [number unit], e.g. [10 kN] * [2 m]")
    return s, q, notes


def _temp_note(text: str, notes: list[str]) -> None:
    if re.search(r"(deg\s*[CF]\b|degC|degF|celsius|fahrenheit|\u00b0\s*[CF])", text, re.I) and "delta" not in text:
        notes.append(f"'{text}' is an ABSOLUTE temperature and was converted to kelvin; for a temperature "
                     "difference use delta_degC / delta_degF / K")


def _q(x) -> Quantity:
    return x if isinstance(x, Quantity) else Quantity(float(x))


def _dimless(q: Quantity, fname: str) -> float:
    if q.dim != _DIMLESS:
        raise DimensionError(f"{fname}() needs a dimensionless argument, got {q} ({q.dim.name()})",
                             fix="divide by a reference quantity first, e.g. ln([p] / [1 bar])")
    return q.si


def _angle_arg(q: Quantity, fname: str) -> float:
    if q.dim == _ANGLE or q.dim == _DIMLESS:
        return q.si
    raise DimensionError(f"{fname}() needs an angle (e.g. [30 deg]) or a plain number in radians, got {q}")


def _same(qs: list[Quantity], fname: str) -> None:
    for x in qs[1:]:
        if x.dim != qs[0].dim:
            raise DimensionError(f"{fname}() arguments must have the same dimension ({qs[0]} vs {x})")


def _uq_call(fname: str, args: list[Quantity]) -> Quantity:
    fn, lo, hi, _ = FUNCTIONS[fname]
    if fname == "sqrt":
        if args[0].si < 0:
            raise RangeError_(f"sqrt of a negative quantity {args[0]}")
        return args[0] ** Fraction(1, 2)
    if fname == "cbrt":
        a = args[0]
        r = (Quantity(abs(a.si), a.dim)) ** Fraction(1, 3)
        return Quantity(math.copysign(r.si, a.si), r.dim)
    if fname == "abs":
        return abs(args[0])
    if fname == "sign":
        return Quantity(_sign(args[0].si))
    if fname in ("min", "max"):
        _same(args, fname)
        pick = min if fname == "min" else max
        return pick(args, key=lambda x: x.si)
    if fname == "hypot":
        _same(args, fname)
        return Quantity(math.hypot(*[a.si for a in args]), args[0].dim)
    if fname == "pow":
        return _uq_pow(args[0], args[1])
    if fname in ("sin", "cos", "tan"):
        return Quantity(fn(_angle_arg(args[0], fname)))
    if fname in ("sind", "cosd", "tand"):
        if args[0].dim == _ANGLE:
            raise DimensionError(f"{fname}() takes a plain number of degrees; for an angle quantity use "
                                 f"{fname[:-1]}([30 deg])")
        return Quantity(fn(_dimless(args[0], fname)))
    if fname in ("asin", "acos", "atan", "asind", "acosd", "atand"):
        base = fname.rstrip("d") if fname.endswith("d") else fname
        return Quantity(FUNCTIONS[base][0](_dimless(args[0], fname)), _ANGLE)
    if fname in ("atan2", "atan2d"):
        _same(args, fname)
        return Quantity(math.atan2(args[0].si, args[1].si), _ANGLE)
    if fname == "deg":
        # same meaning as in float mode (math.degrees): radians -> NUMBER of degrees. A plain number is taken as
        # radians; an angle quantity ([0.5 rad], asin(x)) is used as it is. deg(pi/2) = 90.
        return Quantity(math.degrees(_angle_arg(args[0], fname)))
    if fname == "rad":
        # same meaning as in float mode (math.radians): a number of DEGREES -> radians, returned as an angle so that
        # result_unit 'deg' and sin() work. rad(180) = pi rad. An angle quantity is returned unchanged.
        a = args[0]
        if a.dim == _ANGLE:
            return a
        return Quantity(math.radians(_dimless(a, fname)), _ANGLE)
    vals = [_dimless(a, fname) for a in args]
    return Quantity(float(fn(*vals)))


def _uq_pow(a: Quantity, b: Quantity) -> Quantity:
    e = _dimless(b, "power exponent")
    if a.dim == _DIMLESS:
        return Quantity(_pow(a.si, e))
    if a.si < 0 and e != int(e):
        raise RangeError_(f"{a} ** {e:g} is not real (negative quantity with a fractional exponent)")
    try:
        return a ** e
    except DimensionError as ex:
        raise DimensionError(f"cannot raise {a} to the power {e:g}: {ex.message}",
                             fix="exponents of dimensional quantities must be simple fractions") from None


def eval_quantity(text: str, variables: dict[str, Quantity]) -> tuple[Quantity, list[str]]:
    """Evaluate a unit-aware expression. Variables map names to Quantity objects."""
    s, lits, notes = split_brackets(text)
    s = normalise(s)
    tree = _parse_norm(s, text, "expression")
    env = dict(variables)
    env.update(lits)
    for nm in names_used(tree):
        if nm not in env and nm not in CONSTANTS and nm not in FUNCTIONS:
            raise _unknown(nm, set(variables))
    try:
        return _ev(tree.body, env), notes
    except ZeroDivisionError:
        raise CalculationError("division by zero in the expression", fix="check the values") from None
    except OverflowError:
        raise CalculationError("numeric overflow in the expression", fix="check the values and units") from None
    except ValueError as e:
        raise CalculationError(f"math domain error in the expression ({e})",
                               fix="check the arguments of sqrt/log/asin/acos") from None
    except TypeError as e:
        raise CalculationError(f"cannot evaluate the expression: {e}") from None


def _truth(q: Quantity) -> bool:
    return q.si != 0.0


def _ev(node: ast.AST, env: dict[str, Quantity]) -> Quantity:
    if isinstance(node, ast.Constant):
        v = node.value
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise InputError(f"only numbers are allowed as constants, got {v!r}")
        try:
            return Quantity(float(v))
        except OverflowError:
            raise InputError(f"the number {v} is too large") from None
    if isinstance(node, ast.Name):
        if node.id in env:
            return env[node.id]
        if node.id in CONSTANTS:
            return Quantity(CONSTANTS[node.id])
        raise _unknown(node.id, set(env))
    if isinstance(node, ast.BinOp):
        a, b = _ev(node.left, env), _ev(node.right, env)
        t = type(node.op)
        if t is ast.Add:
            return a + b
        if t is ast.Sub:
            return a - b
        if t is ast.Mult:
            return a * b
        if t is ast.Div:
            return a / b
        if t is ast.Pow:
            return _uq_pow(a, b)
        if t in (ast.Mod, ast.FloorDiv):
            if a.dim != b.dim:
                raise DimensionError("% and // need operands of the same dimension")
            if b.si == 0:
                raise ZeroDivisionError
            return Quantity(a.si % b.si, a.dim) if t is ast.Mod else Quantity(float(a.si // b.si))
        raise InputError(f"operator {t.__name__} is not allowed")
    if isinstance(node, ast.UnaryOp):
        a = _ev(node.operand, env)
        if isinstance(node.op, ast.USub):
            return -a
        if isinstance(node.op, ast.UAdd):
            return a
        if isinstance(node.op, ast.Not):
            return Quantity(0.0 if _truth(a) else 1.0)
        raise InputError("operator ~ is not allowed")
    if isinstance(node, ast.Compare):
        vals = [_ev(node.left, env)] + [_ev(c, env) for c in node.comparators]
        ok = True
        for i, o in enumerate(node.ops):
            if type(o) not in _CMP:
                raise InputError(f"comparison {type(o).__name__} is not allowed")
            if vals[i].dim != vals[i + 1].dim:
                raise DimensionError(f"cannot compare {vals[i]} with {vals[i + 1]} (different dimensions)")
            ok = ok and _CMP[type(o)](vals[i].si, vals[i + 1].si)
        return Quantity(1.0 if ok else 0.0)
    if isinstance(node, ast.BoolOp):
        vals = [_ev(v, env) for v in node.values]
        f = all if isinstance(node.op, ast.And) else any
        return Quantity(1.0 if f(_truth(v) for v in vals) else 0.0)
    if isinstance(node, ast.IfExp):
        return _ev(node.body, env) if _truth(_ev(node.test, env)) else _ev(node.orelse, env)
    if isinstance(node, ast.Call):
        _check_call(node, "expression")
        return _uq_call(node.func.id, [_ev(a, env) for a in node.args])
    raise InputError(f"{type(node).__name__} is not allowed in an expression",
                     fix="use numbers, [quantity unit] literals, variable names, + - * / ** ^, comparisons and "
                         "the functions " + FUNCTION_LIST)


_VAR = re.compile(r"^\s*([A-Za-z][A-Za-z0-9_]*)\s*=\s*(.+?)\s*$", re.S)


def parse_variables(items: list[str] | None) -> tuple[dict[str, Quantity], list[str]]:
    """['F = 10 kN', 'L = 2 m'] -> {'F': Quantity, ...}."""
    out: dict[str, Quantity] = {}
    notes: list[str] = []
    for it in items or []:
        m = _VAR.match(it if isinstance(it, str) else "")
        if not m:
            raise InputError(f"cannot read the variable definition {it!r}",
                             fix="write each variable as 'name = value unit', e.g. 'F = 10 kN' or 'n = 3'")
        name, val = m.group(1), m.group(2)
        if name in FUNCTIONS or name in CONSTANTS or name.endswith("_"):
            raise InputError(f"{name!r} cannot be used as a variable name (it is a function/constant name or "
                             "ends with '_')", fix="choose another name")
        if name in out:
            raise InputError(f"variable {name!r} is defined twice")
        try:
            out[name] = Quantity.parse(val)
        except EngCalcError as e:
            raise InputError(f"cannot read the value of {name}: {e.message}", fix=e.fix or
                             "write 'name = number unit', e.g. 'L = 2.5 m'") from None
        except (UnitError, ValueError) as e:
            raise InputError(f"cannot read the value of {name}: {e}") from None
        _temp_note(val, notes)
    return out, notes
