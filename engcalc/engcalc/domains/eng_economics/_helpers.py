"""Private helpers for eng_economics: interest factors, period counting, root finding. No calculators here.

All rates are FRACTIONS per period (0.05 = 5 %). Factor names follow Blank & Tarquin 7e Ch. 2.
"""
from __future__ import annotations

import math

from engcalc.core import RangeError

_ZERO = 1e-12   # below this |i| the i = 0 limits are used (closed forms lose precision)


def fp(i: float, n: float) -> float:
    """(F/P, i, n) = (1 + i)^n."""
    return math.exp(n * math.log1p(i))


def pf(i: float, n: float) -> float:
    """(P/F, i, n) = 1 / (1 + i)^n."""
    return math.exp(-n * math.log1p(i))


def fa(i: float, n: float) -> float:
    """(F/A, i, n) = ((1 + i)^n - 1) / i ; limit n at i = 0."""
    if abs(i) < _ZERO:
        return float(n)
    return math.expm1(n * math.log1p(i)) / i


def pa(i: float, n: float) -> float:
    """(P/A, i, n) = ((1 + i)^n - 1) / (i (1 + i)^n) ; limit n at i = 0."""
    if abs(i) < _ZERO:
        return float(n)
    return -math.expm1(-n * math.log1p(i)) / i


def ap(i: float, n: float) -> float:
    """(A/P, i, n) capital recovery factor."""
    return 1.0 / pa(i, n)


def af(i: float, n: float) -> float:
    """(A/F, i, n) sinking fund factor."""
    return 1.0 / fa(i, n)


def pg(i: float, n: float) -> float:
    """(P/G, i, n) arithmetic-gradient present worth factor (gradient starts at the end of period 2)."""
    if abs(i) < _ZERO:
        return n * (n - 1) / 2.0
    return (pa(i, n) - n * pf(i, n)) / i


def ag(i: float, n: float) -> float:
    """(A/G, i, n) arithmetic-gradient uniform series factor."""
    if abs(i) < _ZERO:
        return (n - 1) / 2.0
    return 1.0 / i - n / math.expm1(n * math.log1p(i))


def annuity_due(i: float, due: bool) -> float:
    """Multiplier (1 + i) for payments at the BEGINNING of each period, else 1."""
    return 1.0 + i if due else 1.0


def whole_periods(term_years: float, per_year: int, name: str = "term") -> int:
    """Number of payment periods = term * per_year; refuse a term that is not a whole number of periods."""
    n = term_years * per_year
    k = int(round(n))
    if k < 1 or abs(n - k) > 1e-6 * max(1.0, abs(n)):
        raise RangeError(f"{name} = {term_years:g} yr is {n:.6g} payment periods at {per_year} per year; it must be "
                         "a whole number of periods", field=name,
                         fix=f"give the term as a whole number of payments, e.g. '{max(k, 1) * 12 // per_year} "
                             "months' for monthly payments, or '5 yr'")
    return k


def bisect(f, lo: float, hi: float, tol: float = 1e-14, maxit: int = 400) -> float:
    """Root of f on [lo, hi]; f(lo) and f(hi) must have opposite signs (or one is zero)."""
    flo, fhi = f(lo), f(hi)
    if flo == 0.0:
        return lo
    if fhi == 0.0:
        return hi
    if (flo > 0) == (fhi > 0):
        raise ValueError("bisect: no sign change")
    for _ in range(maxit):
        mid = 0.5 * (lo + hi)
        fm = f(mid)
        if fm == 0.0 or (hi - lo) < tol * max(1.0, abs(mid)):
            return mid
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return 0.5 * (lo + hi)


def rate_roots(f, lo: float = -0.99, hi: float = 10.0, points: int = 6000) -> list[float]:
    """All roots of f(i) for i in [lo, hi] found by scanning a grid in ln(1 + i) and bisecting sign changes.

    Roots closer together than the grid spacing (~0.1 % in 1 + i) may be missed; this is noted where used.
    """
    a, b = math.log1p(lo), math.log1p(hi)
    xs = [math.expm1(a + (b - a) * k / points) for k in range(points + 1)]
    roots: list[float] = []
    prev_x, prev_f = xs[0], f(xs[0])
    if prev_f == 0.0:
        roots.append(prev_x)
    for x in xs[1:]:
        fx = f(x)
        if fx == 0.0:
            roots.append(x)
        elif prev_f != 0.0 and (fx > 0) != (prev_f > 0):
            roots.append(bisect(f, prev_x, x))
        prev_x, prev_f = x, fx
    out: list[float] = []
    for r in sorted(roots):
        if not out or abs(r - out[-1]) > 1e-9:
            out.append(r)
    return out


def sign_changes(values) -> int:
    """Number of sign changes in a sequence, zeros skipped (Descartes' rule of signs, B&T 7e Sec. 7.4)."""
    s = [v for v in values if v != 0]
    return sum(1 for a, b in zip(s, s[1:]) if (a > 0) != (b > 0))


def npv(rate: float, flows) -> float:
    """Sum of flows[t] / (1 + rate)^t, t = 0..N (Horner's rule in x = 1/(1 + rate))."""
    x = 1.0 / (1.0 + rate)
    acc = 0.0
    for cf in reversed(flows):
        acc = acc * x + cf
    return acc


def rate_bounds(n_periods: float, lo: float = -0.99, hi: float = 10.0) -> tuple[float, float]:
    """Search interval for a per-period rate so that (1 + i)^(+/-n) stays inside the float range."""
    n = max(float(n_periods), 1.0)
    return max(lo, math.expm1(-600.0 / n)), min(hi, math.expm1(600.0 / n))


def pct(x: float) -> float:
    """Fraction -> percent (outputs are declared in '%')."""
    return 100.0 * x


COMPOUNDING = {
    "annually": "once per year (m = 1)",
    "semiannually": "twice per year (m = 2)",
    "quarterly": "4 times per year (m = 4)",
    "monthly": "12 times per year (m = 12)",
    "weekly": "52 times per year (m = 52)",
    "daily": "365 times per year (m = 365)",
    "continuous": "continuously (limit m -> infinity, factor e^(r t))",
}
_M = {"annually": 1, "semiannually": 2, "quarterly": 4, "monthly": 12, "weekly": 52, "daily": 365}


def periods_per_year(compounding: str) -> int | None:
    """m for a COMPOUNDING choice; None for continuous."""
    return _M.get(compounding)


def growth_factor(rate: float, years: float, compounding: str) -> float:
    """(1 + r/m)^(m t), or e^(r t) for continuous compounding."""
    m = periods_per_year(compounding)
    if m is None:
        return math.exp(rate * years)
    return math.exp(m * years * math.log1p(rate / m))


def effective_annual(rate: float, compounding: str) -> float:
    """Effective annual rate for nominal rate r: (1 + r/m)^m - 1, or e^r - 1 (continuous)."""
    m = periods_per_year(compounding)
    if m is None:
        return math.expm1(rate)
    return math.expm1(m * math.log1p(rate / m))


def rate_input(name: str, description: str, *, optional: bool = False, max_rate: float = 1.0,
               allow_negative: bool = False, soft_max: float | None = 0.3, aliases: tuple = (), **kw):
    """An interest/discount/growth rate input: dimensionless, given as '6.5 %' or the fraction 0.065.

    max_rate <= 1 makes the core suggest "'6.5 %'" when a bare 6.5 is passed (it would mean 650 %)."""
    from engcalc.core import Input
    bounds = {"gt": -1.0} if allow_negative else {"min": 0.0}
    note = "rates are fractions: '6.5 %' = 0.065; " + ("must be > -100 %" if allow_negative else "must be >= 0")
    return Input(name, "1", description + " (as a percent, e.g. '6.5 %'; a bare 0.065 also means 6.5 %)",
                 optional=optional, max=max_rate, range_note=note, aliases=aliases,
                 soft_max=soft_max, soft_note=("unusually high; if you meant e.g. 0.5 %, pass '0.5 %'"
                                               if soft_max is not None else ""), **kw, **bounds)


TIMING = {"end":"payments at the END of each period (ordinary annuity: loans, most savings plans)",
          "beginning": "payments at the BEGINNING of each period (annuity due: leases, rent, deposits made "
                       "up front)"}
