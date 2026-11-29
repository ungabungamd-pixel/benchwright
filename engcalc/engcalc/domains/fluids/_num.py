"""Numerical helpers for the fluids domain (standard library only; no calculators here).

- bisect(): bracketed root finding (robust; used where a monotone function is guaranteed)
- friction factor correlations: laminar, Colebrook (iterative), Churchill, Swamee-Jain, Haaland
"""
from __future__ import annotations

import math

from engcalc.core import CalculationError, RangeError

RE_LAMINAR_MAX = 2300.0     # Cengel & Cimbala 4e Sec. 8-2: laminar below ~2300 in round pipes
RE_TURBULENT_MIN = 4000.0   # ... fully turbulent above ~4000 (transitional in between)


def bisect(fn, lo: float, hi: float, *, tol: float = 1e-13, max_iter: int = 400, log: bool = False) -> float:
    """Root of fn in [lo, hi] (fn(lo), fn(hi) must have opposite signs). log=True bisects in ln(x) (x > 0)."""
    flo, fhi = fn(lo), fn(hi)
    if flo == 0:
        return lo
    if fhi == 0:
        return hi
    if (flo > 0) == (fhi > 0):
        raise RangeError("no solution in the searched range (the equation has no root there)",
                         fix="check that the inputs are physically consistent")
    a, b = (math.log(lo), math.log(hi)) if log else (lo, hi)
    fa = flo
    for _ in range(max_iter):
        m = 0.5 * (a + b)
        x = math.exp(m) if log else m
        fm = fn(x)
        if fm == 0:
            return x
        if (fm > 0) == (fa > 0):
            a, fa = m, fm
        else:
            b = m
        if abs(b - a) <= tol * max(1.0, abs(a)):
            break
    m = 0.5 * (a + b)
    return math.exp(m) if log else m


def regime(re: float) -> str:
    if re < RE_LAMINAR_MAX:
        return "laminar"
    if re <= RE_TURBULENT_MIN:
        return "transitional"
    return "turbulent"


def f_colebrook(re: float, rr: float) -> float:
    """Darcy friction factor from the Colebrook formula, solved by fixed-point iteration on x = 1/sqrt(f).
    rr = eps/D. The iteration x <- -2 log10(rr/3.7 + 2.51 x / Re) is a contraction for Re > ~1000."""
    x = 7.0                                   # 1/sqrt(f) for f ~ 0.02
    for _ in range(200):
        arg = rr / 3.7 + 2.51 * x / re
        x_new = -2.0 * math.log10(arg)
        if abs(x_new - x) < 1e-14 * abs(x_new):
            x = x_new
            break
        x = x_new
    else:
        raise CalculationError("Colebrook iteration did not converge", fix="check Re and relative roughness")
    return 1.0 / (x * x)


def f_churchill(re: float, rr: float) -> float:
    """Churchill (1977) friction factor, valid for laminar, transitional and turbulent flow."""
    a = (2.457 * math.log(1.0 / ((7.0 / re) ** 0.9 + 0.27 * rr))) ** 16
    b = (37530.0 / re) ** 16
    return 8.0 * ((8.0 / re) ** 12 + (a + b) ** -1.5) ** (1.0 / 12.0)


def f_swamee_jain(re: float, rr: float) -> float:
    return 0.25 / (math.log10(rr / 3.7 + 5.74 / re ** 0.9)) ** 2


def f_haaland(re: float, rr: float) -> float:
    x = -1.8 * math.log10((rr / 3.7) ** 1.11 + 6.9 / re)
    return 1.0 / (x * x)


METHODS = {
    "colebrook": "Colebrook (1939) implicit formula, solved iteratively (basis of the Moody chart)",
    "churchill": "Churchill (1977) explicit formula valid for laminar, transitional and turbulent flow",
    "swamee_jain": "Swamee-Jain (1976) explicit approximation of Colebrook (within ~3% in its fit range, worst near "
                   "Re = 5000, eps/D = 0.01; typically < 1%)",
    "haaland": "Haaland (1983) explicit approximation of Colebrook (within ~1.5% for Re >= 4000)",
}


def friction_factor(re: float, rr: float, method: str) -> tuple[float, str, list[str]]:
    """(f, regime text, warnings). Laminar (Re < 2300): f = 64/Re for every method except Churchill, which covers
    all regimes itself. Transitional (2300-4000): turbulent formula with a warning."""
    warns: list[str] = []
    reg = regime(re)
    if method == "churchill":
        f = f_churchill(re, rr)
        if reg == "transitional":
            warns.append(f"Re = {re:.0f} is transitional (2300-4000): the friction factor is uncertain; the flow may "
                         "switch between laminar and turbulent")
        return f, reg, warns
    if reg == "laminar":
        return 64.0 / re, reg, warns
    if reg == "transitional":
        warns.append(f"Re = {re:.0f} is transitional (2300-4000): the turbulent formula was used; the actual "
                     "friction factor is uncertain (laminar 64/Re would give " f"{64.0 / re:.4g})")
    if method == "colebrook":
        f = f_colebrook(re, rr)
    elif method == "swamee_jain":
        f = f_swamee_jain(re, rr)
        if not (1e-6 <= rr <= 1e-2) and rr != 0:
            warns.append(f"eps/D = {rr:.3g} is outside the Swamee-Jain fit range 1e-6..1e-2")
        if re < 5000 or re > 1e8:
            warns.append(f"Re = {re:.3g} is outside the Swamee-Jain fit range 5000..1e8")
    elif method == "haaland":
        f = f_haaland(re, rr)
    else:
        raise CalculationError(f"unknown friction-factor method {method!r} (bug)")
    return f, reg, warns
