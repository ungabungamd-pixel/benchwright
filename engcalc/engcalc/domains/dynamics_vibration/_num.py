"""Private numerical helpers (standard library only) and shared Input factories for dynamics_vibration.

- bisect / bracket_roots: robust root finding for frequency equations (beams, circular plates).
- bessel_j / bessel_i: power series of the Bessel functions J_n and I_n (NIST DLMF Eqs. 10.2.2, 10.25.2);
  accurate to ~1e-12 relative for the arguments used here (x < 25).
- ellipk: complete elliptic integral of the first kind by the arithmetic-geometric mean (DLMF Eq. 19.8.5).
"""
from __future__ import annotations

import math

from engcalc.core import Input, constants

G_NOTE = "standard acceleration of gravity g_n = 9.80665 m/s^2 (3rd CGPM 1901, exact)"


def g_input(desc: str = "gravitational acceleration") -> Input:
    """A fresh 'g' input (each calculator needs its own Input object)."""
    return Input("g", "m/s^2", desc, gt=0, max=300, default=constants.G0, default_note=G_NOTE,
                 range_note="positive; 300 m/s^2 exceeds any planetary surface gravity in the solar system "
                            "except the Sun")


def bisect(f, a: float, b: float, iters: int = 200) -> float:
    """Root of f in [a, b] (f(a), f(b) of opposite sign)."""
    fa = f(a)
    fb = f(b)
    if fa == 0.0:
        return a
    if fb == 0.0:
        return b
    if (fa < 0) == (fb < 0):
        raise ValueError("root not bracketed")
    for _ in range(iters):
        m = 0.5 * (a + b)
        fm = f(m)
        if fm == 0.0 or (b - a) < 1e-15 * max(1.0, abs(m)):
            return m
        if (fa < 0) == (fm < 0):
            a, fa = m, fm
        else:
            b = m
    return 0.5 * (a + b)


def bracket_roots(f, lo: float, hi: float, count: int, step: float = 0.01) -> list[float]:
    """First `count` sign-change roots of a continuous f on (lo, hi), scanning with `step`."""
    out: list[float] = []
    x = lo
    fx = f(x)
    while x < hi and len(out) < count:
        y = x + step
        fy = f(y)
        if fx == 0.0:
            out.append(x)
        elif (fx < 0) != (fy < 0):
            out.append(bisect(f, x, y))
        x, fx = y, fy
    return out


def bessel_j(n: int, x: float) -> float:
    """J_n(x) = sum_k (-1)^k (x/2)^(2k+n) / (k! (k+n)!)  (DLMF 10.2.2)."""
    term = (0.5 * x) ** n / math.factorial(n)
    total = 0.0
    k = 0
    while True:
        total += term
        k += 1
        term *= -(0.25 * x * x) / (k * (k + n))
        if k > 8 and abs(term) < 1e-17 * max(1.0, abs(total)):
            return total + term
        if k > 400:
            return total


def bessel_i(n: int, x: float) -> float:
    """I_n(x) = sum_k (x/2)^(2k+n) / (k! (k+n)!)  (DLMF 10.25.2)."""
    term = (0.5 * x) ** n / math.factorial(n)
    total = 0.0
    k = 0
    while True:
        total += term
        k += 1
        term *= (0.25 * x * x) / (k * (k + n))
        if k > 8 and abs(term) < 1e-17 * abs(total):
            return total + term
        if k > 400:
            return total


def ellipk(k: float) -> float:
    """Complete elliptic integral of the first kind K(k), modulus k in [0, 1): pi / (2 AGM(1, sqrt(1-k^2)))."""
    if not 0.0 <= k < 1.0:
        raise ValueError("modulus must be in [0, 1)")
    a, b = 1.0, math.sqrt(1.0 - k * k)
    for _ in range(60):
        if abs(a - b) <= 1e-16 * a:
            break
        a, b = 0.5 * (a + b), math.sqrt(a * b)
    return math.pi / (2.0 * a)


def first_nonneg_root(a: float, b: float, c: float) -> float | None:
    """Smallest t >= 0 with a t^2 + b t + c = 0 (None if there is none)."""
    if a == 0.0:
        if b == 0.0:
            return 0.0 if c == 0.0 else None
        t = -c / b
        return t if t >= 0.0 else None
    disc = b * b - 4.0 * a * c
    if disc < 0.0:
        if disc > -1e-12 * (b * b + abs(4.0 * a * c)):
            disc = 0.0
        else:
            return None
    sq = math.sqrt(disc)
    # numerically stable pair
    q = -0.5 * (b + math.copysign(sq, b)) if b != 0.0 else -0.5 * sq
    roots = []
    if q != 0.0:
        roots.extend([q / a, c / q])
    else:
        roots.append(0.0)
    cands = [r for r in roots if r >= -1e-12]
    if not cands:
        return None
    return max(0.0, min(cands))
