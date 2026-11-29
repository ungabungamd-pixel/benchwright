"""Special functions for the statistics calculators (standard library only; no calculators here).

* regularized incomplete beta I_x(a, b): continued fraction (DLMF 8.17.22; NR3 Sec. 6.4, modified Lentz)
* regularized incomplete gamma P(a, x), Q(a, x): series / continued fraction (DLMF 8.2; NR3 Sec. 6.2)
* Student t, chi-square, binomial, Poisson distribution functions and quantiles built on them
  (A&S 26.7.1 / 26.4.19 / 26.5.24 relations)
Quantiles are found by bracketing + bisection on the CDF to full double precision (no tabulated constants).
"""
from __future__ import annotations

import math
from statistics import NormalDist

from engcalc.core import CalculationError

_EPS = 1e-15
_TINY = 1e-300
_NORMAL = NormalDist()


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for I_x(a,b) (modified Lentz), NR3 Eq. 6.4.5."""
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > _TINY else _TINY)
    h = d
    for m in range(1, 10000):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > _TINY else _TINY)
        c = 1.0 + aa / c
        c = c if abs(c) > _TINY else _TINY
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > _TINY else _TINY)
        c = 1.0 + aa / c
        c = c if abs(c) > _TINY else _TINY
        de = d * c
        h *= de
        if abs(de - 1.0) < _EPS:
            return h
    raise CalculationError("incomplete beta continued fraction did not converge")


def betainc(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta function I_x(a, b), a, b > 0, 0 <= x <= 1."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbt = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)
    bt = math.exp(lbt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def gammainc_p(a: float, x: float) -> float:
    """Regularized lower incomplete gamma P(a, x), a > 0, x >= 0."""
    if x <= 0.0:
        return 0.0
    gln = math.lgamma(a)
    if x < a + 1.0:       # series
        ap, s = a, 1.0 / a
        de = s
        for _ in range(100000):
            ap += 1.0
            de *= x / ap
            s += de
            if abs(de) < abs(s) * _EPS:
                return s * math.exp(-x + a * math.log(x) - gln)
        raise CalculationError("incomplete gamma series did not converge")
    # continued fraction for Q (modified Lentz)
    b = x + 1.0 - a
    c = 1.0 / _TINY
    d = 1.0 / b
    h = d
    for i in range(1, 100000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        d = d if abs(d) > _TINY else _TINY
        c = b + an / c
        c = c if abs(c) > _TINY else _TINY
        d = 1.0 / d
        de = d * c
        h *= de
        if abs(de - 1.0) < _EPS:
            q = math.exp(-x + a * math.log(x) - gln) * h
            return 1.0 - q
    raise CalculationError("incomplete gamma continued fraction did not converge")


# ------------------------------------------------------------------------------------------------ normal
def norm_cdf(z: float) -> float:
    return _NORMAL.cdf(z)


def norm_ppf(p: float) -> float:
    return _NORMAL.inv_cdf(p)


# ------------------------------------------------------------------------------------------------ t
def t_cdf(t: float, nu: float) -> float:
    """P(T <= t) for Student's t with nu > 0 degrees of freedom (A&S 26.7.1 via I_x)."""
    x = nu / (nu + t * t)
    tail = 0.5 * betainc(0.5 * nu, 0.5, x)
    return 1.0 - tail if t > 0 else tail


def t_sf(t: float, nu: float) -> float:
    return t_cdf(-t, nu)


def _bisect_increasing(f, target: float, lo: float, hi: float) -> float:
    """Solve f(x) = target for increasing f on [lo, hi] (hi grown until bracketed)."""
    for _ in range(2000):
        if f(hi) >= target:
            break
        lo, hi = hi, hi * 2.0
    else:
        raise CalculationError("quantile bracket not found")
    for _ in range(300):
        mid = 0.5 * (lo + hi)
        if mid == lo or mid == hi:
            break
        if f(mid) < target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def t_ppf(p: float, nu: float) -> float:
    """Quantile t with P(T <= t) = p."""
    if not 0.0 < p < 1.0:
        raise CalculationError("probability must be strictly between 0 and 1")
    if p == 0.5:
        return 0.0
    if p < 0.5:
        return -t_ppf(1.0 - p, nu)
    # work with the upper tail for accuracy: find t > 0 with sf(t) = 1 - p
    q = 1.0 - p

    def g(t):           # increasing in t
        return -0.5 * betainc(0.5 * nu, 0.5, nu / (nu + t * t))
    return _bisect_increasing(g, -q, 0.0, 1.0)


# ------------------------------------------------------------------------------------------------ chi-square
def chi2_cdf(x: float, nu: float) -> float:
    return gammainc_p(0.5 * nu, 0.5 * x) if x > 0 else 0.0


def chi2_ppf(p: float, nu: float) -> float:
    if not 0.0 < p < 1.0:
        raise CalculationError("probability must be strictly between 0 and 1")
    return _bisect_increasing(lambda x: chi2_cdf(x, nu), p, 0.0, max(1.0, nu))


# ------------------------------------------------------------------------------------------------ F
def f_cdf(x: float, d1: float, d2: float) -> float:
    """P(F <= x) = I_{d1 x / (d1 x + d2)}(d1/2, d2/2) (A&S 26.6.2)."""
    if x <= 0:
        return 0.0
    return betainc(0.5 * d1, 0.5 * d2, d1 * x / (d1 * x + d2))


def f_ppf(p: float, d1: float, d2: float) -> float:
    if not 0.0 < p < 1.0:
        raise CalculationError("probability must be strictly between 0 and 1")
    return _bisect_increasing(lambda x: f_cdf(x, d1, d2), p, 0.0, 1.0)


# ------------------------------------------------------------------------------------------------ discrete
def binom_pmf(k: int, n: int, p: float) -> float:
    if k < 0 or k > n:
        return 0.0
    if p == 0.0:
        return 1.0 if k == 0 else 0.0
    if p == 1.0:
        return 1.0 if k == n else 0.0
    lg = (math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1) + k * math.log(p)
          + (n - k) * math.log1p(-p))
    return math.exp(lg)


def binom_cdf(k: int, n: int, p: float) -> float:
    """P(X <= k) = I_{1-p}(n - k, k + 1) (A&S 26.5.24)."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    if p == 0.0:
        return 1.0
    if p == 1.0:
        return 0.0
    return betainc(n - k, k + 1, 1.0 - p)


def poisson_pmf(k: int, lam: float) -> float:
    if k < 0:
        return 0.0
    if lam == 0.0:
        return 1.0 if k == 0 else 0.0
    return math.exp(-lam + k * math.log(lam) - math.lgamma(k + 1))


def poisson_cdf(k: int, lam: float) -> float:
    """P(X <= k) = Q(k + 1, lambda) = 1 - P(k + 1, lambda) (A&S 26.4.21)."""
    if k < 0:
        return 0.0
    if lam == 0.0:
        return 1.0
    return 1.0 - gammainc_p(k + 1.0, lam)
