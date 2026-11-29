"""Private helpers for the thermal domain: shared citations, special functions (Bessel), root finding and
fluid-property lookup. Standard library only. Nothing in here is a Calculator.

Special functions are implemented from their defining integral / series / asymptotic representations in the
NIST Digital Library of Mathematical Functions (DLMF), and checked in tests/domains/test_thermal.py against
values printed in Abramowitz & Stegun (1964) Table 9.8 / 9.1.
"""
from __future__ import annotations

import math

from engcalc.core import EngCalcError, InputError, RangeError, cite, get_table

# ------------------------------------------------------------------------------------------------
# Sources (one string per work; locators are given where each is used)
# ------------------------------------------------------------------------------------------------
INC7 = ("F. P. Incropera, D. P. DeWitt, T. L. Bergman, A. S. Lavine, Fundamentals of Heat and Mass Transfer, "
        "7th ed., John Wiley & Sons (2011)")
CENGEL5 = ("Y. A. Cengel, A. J. Ghajar, Heat and Mass Transfer: Fundamentals and Applications, 5th ed., "
           "McGraw-Hill Education (2015)")
CB8 = ("Y. A. Cengel, M. A. Boles, Thermodynamics: An Engineering Approach, 8th ed., McGraw-Hill Education "
       "(2015)")
SERWAY9 = ("R. A. Serway, J. W. Jewett, Physics for Scientists and Engineers, 9th ed., Brooks/Cole Cengage "
           "Learning (2014)")
DLMF = "NIST Digital Library of Mathematical Functions, F. W. J. Olver et al. (eds.), Release 1.1 (2020)"
AS1964 = ("M. Abramowitz, I. A. Stegun (eds.), Handbook of Mathematical Functions, NBS Applied Mathematics "
          "Series 55 (1964)")
IPC2221B = "IPC-2221B (2012), Generic Standard on Printed Board Design"
JESD51_12 = "JEDEC JESD51-12 (2005), Guidelines for Reporting and Using Electronic Package Thermal Information"
CHURCHILL_CHU_PLATE = ("S. W. Churchill, H. H. S. Chu, Correlating equations for laminar and turbulent free "
                       "convection from a vertical plate, Int. J. Heat Mass Transfer 18, 1323-1329 (1975)")
CHURCHILL_CHU_CYL = ("S. W. Churchill, H. H. S. Chu, Correlating equations for laminar and turbulent free "
                     "convection from a horizontal cylinder, Int. J. Heat Mass Transfer 18, 1049-1053 (1975)")
CHURCHILL_BERNSTEIN = ("S. W. Churchill, M. Bernstein, A correlating equation for forced convection from gases "
                       "and liquids to a circular cylinder in crossflow, J. Heat Transfer 99, 300-306 (1977)")
GNIELINSKI = ("V. Gnielinski, New equations for heat and mass transfer in turbulent pipe and channel flow, "
              "Int. Chem. Eng. 16, 359-368 (1976)")
WHITAKER = ("S. Whitaker, Forced convection heat transfer correlations for flow in pipes, past flat plates, "
            "single cylinders, single spheres, and for flow in packed beds and tube bundles, AIChE J. 18, "
            "361-371 (1972)")
YOVANOVICH1998 = ("M. M. Yovanovich, J. R. Culham, P. Teertstra, Analytical modeling of spreading resistance in "
                  "flux tubes, half spaces, and compound disks, IEEE Trans. Components, Packaging, and "
                  "Manufacturing Technology Part A 21(1), 168-176 (1998)")
INFINEON_AN2008_03 = "Infineon Technologies, Application Note AN2008-03, Thermal equivalent circuit models (2008)"

# frequently used Citation objects
C_FOURIER = cite(INC7, "Sec. 1.2.1, Eqs. 1.1-1.2 (Fourier's law); Sec. 3.1.1-3.1.2, Eqs. 3.4, 3.6 and 3.9 "
                       "(plane wall, conduction and convection resistances)")
C_NEWTON = cite(INC7, "Sec. 1.2.2, Eq. 1.3a (Newton's law of cooling); Sec. 3.1.1, Eq. 3.9 (R = 1/(hA))")
C_TABLE_A1 = cite(INC7, "Appendix A, Table A.1 (metallic solids, 300 K)")
C_TABLE_A4 = cite(INC7, "Appendix A, Table A.4 (air at atmospheric pressure)")
C_TABLE_A6 = cite(INC7, "Appendix A, Table A.6 (saturated water)")
C_IDEAL_GAS_BETA = cite(INC7, "Sec. 9.2 (volumetric thermal expansion coefficient beta; beta = 1/T for an "
                               "ideal gas)")
C_FILM = cite(INC7, "Sec. 7.1 (properties at the film temperature T_f = (T_s + T_inf)/2)")


# ------------------------------------------------------------------------------------------------
# Root finding (bisection with secant acceleration guarded by the bracket)
# ------------------------------------------------------------------------------------------------
def bisect(f, lo: float, hi: float, *, tol: float = 1e-13, maxit: int = 300) -> float:
    """Root of f in [lo, hi] (f(lo), f(hi) must have opposite signs). Pure bisection: robust, ~45 steps for
    1e-13 relative width. Raises RangeError if the bracket does not contain a sign change."""
    flo, fhi = f(lo), f(hi)
    if flo == 0.0:
        return lo
    if fhi == 0.0:
        return hi
    if (flo > 0) == (fhi > 0):
        raise RangeError("no solution in the physically allowed range for these inputs",
                         fix="check that the requested target is reachable (e.g. a target temperature between "
                             "the initial and the final temperature)")
    for _ in range(maxit):
        mid = 0.5 * (lo + hi)
        fm = f(mid)
        if fm == 0.0:
            return mid
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
        if abs(hi - lo) <= tol * max(1.0, abs(lo), abs(hi)):
            break
    return 0.5 * (lo + hi)


# ------------------------------------------------------------------------------------------------
# Bessel functions of order 0 and 1 (real argument)
# ------------------------------------------------------------------------------------------------
def _a_k(nu: int, k: int) -> float:
    """DLMF 10.17.1: a_k(nu) = (4nu^2 - 1^2)(4nu^2 - 3^2)...(4nu^2 - (2k-1)^2) / (k! 8^k)."""
    num = 1.0
    mu = 4.0 * nu * nu
    for j in range(1, k + 1):
        num *= (mu - (2 * j - 1) ** 2)
    return num / (math.factorial(k) * 8.0 ** k)


def bessel_j(n: int, x: float) -> float:
    """J_n(x), n = 0 or 1.
    |x| < 25: trapezoidal rule on the periodic integral J_n(x) = (1/2pi) int_0^2pi cos(n t - x sin t) dt
    (DLMF 10.9.2), which converges exponentially for periodic analytic integrands.
    |x| >= 25: Hankel asymptotic expansion (DLMF 10.17.3), truncated before the terms start to grow."""
    if n not in (0, 1):
        raise ValueError("only orders 0 and 1 are implemented")
    sign = 1.0
    if x < 0:
        x = -x
        sign = -1.0 if n == 1 else 1.0
    if x < 25.0:
        m = int(1.5 * x) + 48
        s = 0.0
        for j in range(m):
            t = 2.0 * math.pi * j / m
            s += math.cos(n * t - x * math.sin(t))
        return sign * s / m
    w = x - n * math.pi / 2.0 - math.pi / 4.0
    p = q = 0.0
    last = float("inf")
    for k in range(0, 60):
        term = _a_k(n, k) / x ** k
        if abs(term) > last:
            break
        last = abs(term)
        if k % 2 == 0:
            p += (-1) ** (k // 2) * term
        else:
            q += (-1) ** ((k - 1) // 2) * term
        if abs(term) < 1e-17:
            break
    return sign * math.sqrt(2.0 / (math.pi * x)) * (math.cos(w) * p - math.sin(w) * q)


def bessel_j1_zeros(count: int) -> list[float]:
    """First `count` positive zeros of J1 (McMahon start (k + 1/4) pi, Newton with J1' = J0 - J1/x;
    DLMF 10.21.19 and 10.6.2)."""
    out = []
    for k in range(1, count + 1):
        x = (k + 0.25) * math.pi - 3.0 / (8.0 * (k + 0.25) * math.pi)
        for _ in range(50):
            j1 = bessel_j(1, x)
            d = bessel_j(0, x) - j1 / x
            dx = j1 / d
            x -= dx
            if abs(dx) < 1e-14 * x:
                break
        out.append(x)
    return out


def bessel_i_scaled(n: int, x: float) -> float:
    """exp(-x) * I_n(x) for x >= 0, n = 0 or 1. Power series (DLMF 10.25.2) for x <= 30, asymptotic
    expansion (DLMF 10.40.1) above."""
    if n not in (0, 1):
        raise ValueError("only orders 0 and 1 are implemented")
    if x < 0:
        raise ValueError("x must be >= 0")
    if x <= 30.0:
        term = (x / 2.0) ** n / math.factorial(n)
        s = term
        k = 0
        while True:
            k += 1
            term *= (x * x / 4.0) / (k * (k + n))
            s += term
            if term < 1e-17 * s:
                break
        return s * math.exp(-x)
    s = 0.0
    last = float("inf")
    for k in range(0, 60):
        term = _a_k(n, k) / x ** k
        if abs(term) > last:
            break
        last = abs(term)
        s += (-1) ** k * term
        if abs(term) < 1e-17:
            break
    return s / math.sqrt(2.0 * math.pi * x)


def bessel_k_scaled(n: int, x: float) -> float:
    """exp(x) * K_n(x) for x > 0, n = 0 or 1, from K_n(x) = int_0^inf exp(-x cosh t) cosh(n t) dt
    (DLMF 10.32.9), trapezoidal rule (doubly-exponentially decaying analytic integrand)."""
    if n not in (0, 1):
        raise ValueError("only orders 0 and 1 are implemented")
    if not x > 0:
        raise ValueError("x must be > 0")
    t_max = math.acosh(1.0 + 60.0 / x)
    h = min(0.02, 0.2 / math.sqrt(x))
    m = int(t_max / h) + 1
    s = 0.5  # t = 0 endpoint: exp(0) * cosh(0) / 2
    for j in range(1, m + 1):
        t = j * h
        s += math.exp(-x * (math.cosh(t) - 1.0)) * math.cosh(n * t)
    return s * h


def bessel_i(n: int, x: float) -> float:
    return bessel_i_scaled(n, x) * math.exp(x)


def bessel_k(n: int, x: float) -> float:
    return bessel_k_scaled(n, x) * math.exp(-x)


# ------------------------------------------------------------------------------------------------
# Fluid properties for convection correlations
# ------------------------------------------------------------------------------------------------
FLUID_CHOICES = {
    "air": "dry air at 1 atm, properties from table thermal.air_1atm (Incropera 7e Table A.4, 100-1200 K)",
    "water": "saturated liquid water, properties from table thermal.water_saturated (Incropera 7e Table A.6, "
             "273.15-450 K)",
    "custom": "give the fluid properties yourself (k, nu, pr and, where needed, alpha / beta)",
}


_COLD_WATER_FIX = ("for water near its density maximum (about 4 degC) give fluid = 'custom' with an effective "
                   "beta_eff = (rho_inf - rho_s) / (rho_mean (T_s - T_inf)) built from the two densities (e.g. from "
                   "fluids.water_properties), using its magnitude, and remember that the buoyant flow then runs "
                   "opposite to the usual direction; better, use a dedicated cold-water natural-convection "
                   "correlation or test data")


def fluid_props(fluid: str, t_film: float | None, given: dict, need: tuple,
                t_span: tuple[float, float] | None = None) -> tuple[dict, list[str]]:
    """Properties for a correlation. fluid 'air'/'water': looked up at t_film (K) in the cited tables;
    'custom': every name in `need` must be in `given` (non-None). Returns (props, warnings).
    Available names: k, nu, pr, alpha, beta, rho, cp, mu.
    t_span = (T_surface, T_fluid) for natural convection: with water it is checked against the density maximum
    (the tabulated beta_f changes sign between 275 K and 280 K)."""
    warnings: list[str] = []
    if fluid == "custom":
        missing = [n for n in need if given.get(n) is None]
        if missing:
            raise InputError(f"fluid = 'custom' needs the properties {missing}",
                             fix="give " + ", ".join(missing) + " (evaluated at the film temperature), or "
                                 "set fluid to 'air' or 'water' to use the built-in property tables",
                             field=missing[0])
        return {n: given[n] for n in need}, warnings
    extra = [n for n, v in given.items() if v is not None]
    if extra:
        raise InputError(f"properties {extra} were given but fluid = {fluid!r} takes them from its table",
                         fix="omit the explicit properties, or set fluid = 'custom' to use your own values",
                         field=extra[0])
    if t_film is None:
        raise InputError(f"fluid = {fluid!r} needs the film / bulk temperature to look up its properties",
                         fix="give the temperature (e.g. t_film = '320 K')")
    if fluid == "air":
        tbl = get_table("thermal.air_1atm")
        row = tbl.lookup({}, t_film, ["rho", "cp", "mu", "nu", "k", "alpha", "pr"])["values"]
        p = {c: row[c]["value"] for c in row}
        p["beta"] = 1.0 / t_film          # ideal gas
        warnings.append(f"air properties interpolated at {t_film:.2f} K from Incropera 7e Table A.4 (1 atm); "
                        "beta = 1/T (ideal gas)")
    elif fluid == "water":
        if "beta" in need and t_film > 380.0:
            raise RangeError(f"the water expansion coefficient beta is tabulated only up to 380 K (film temperature "
                             f"{t_film:.1f} K)", fix="use fluid = custom and give beta (and the other properties)")
        tbl = get_table("thermal.water_saturated")
        cols = ["v_f", "cp_f", "mu_f", "k_f"] + (["beta_f"] if "beta" in need else [])
        row = tbl.lookup({}, t_film, cols)["values"]
        rho = 1.0 / row["v_f"]["value"]
        cp, mu, k = row["cp_f"]["value"], row["mu_f"]["value"], row["k_f"]["value"]
        p = {"rho": rho, "cp": cp, "mu": mu, "k": k, "nu": mu / rho, "pr": cp * mu / k, "alpha": k / (rho * cp)}
        if "beta" in need:
            p["beta"] = row["beta_f"]["value"]
            if p["beta"] <= 0.0:
                raise RangeError(f"water at the film temperature {t_film:.2f} K ({t_film - 273.15:.2f} degC) has "
                                 f"beta = {p['beta']:.3g} 1/K <= 0: it is below the density maximum of water near "
                                 "4 degC (Incropera 7e Table A.6: beta_f changes sign between 275 K and 280 K), so "
                                 "the buoyancy is reversed and the natural-convection correlations here (Boussinesq, "
                                 "beta at the film temperature) do not apply", fix=_COLD_WATER_FIX)
            if t_span is not None:
                lo = min(t_span)
                b_lo = tbl.value("beta_f", {}, lo) if lo >= 273.15 else -1.0
                if b_lo <= 0.0:
                    warnings.append(f"the colder temperature ({lo - 273.15:.2f} degC) is at or below the density "
                                    "maximum of water near 4 degC (tabulated beta_f <= 0 there; below 0 degC the "
                                    "water would freeze): buoyancy reverses inside part of the boundary layer and "
                                    "the correlation result can be substantially wrong - " + _COLD_WATER_FIX)
        warnings.append(f"water properties interpolated at {t_film:.2f} K from Incropera 7e Table A.6 "
                        "(saturated liquid); Pr = cp*mu/k, nu = mu*v_f, alpha = k*v_f/cp")
        if t_film > 380.0:
            warnings.append("water table rows above 380 K are LOW confidence (transcription less certain)")
    else:  # pragma: no cover - choices are validated by the framework
        raise InputError(f"unknown fluid {fluid!r}")
    return {n: p[n] for n in need}, warnings


def check_range(name: str, value: float, lo: float | None, hi: float | None, why: str, fix: str) -> None:
    """Refuse a computed quantity outside a correlation's validity range."""
    if (lo is not None and value < lo) or (hi is not None and value > hi):
        rng = f"{'-inf' if lo is None else f'{lo:g}'} .. {'inf' if hi is None else f'{hi:g}'}"
        raise RangeError(f"{name} = {value:.4g} is outside {rng} ({why})", fix=fix)


def solid_k(k: float | None, material: str | None) -> tuple[float, list[str]]:
    """Thermal conductivity: the explicit k, or the row of table thermal.solids (attached to the result)."""
    if material is None:
        return k, []
    v = get_table("thermal.solids").lookup({"material": material}, None, ["k", "T_ref"])["values"]
    kk, tref = v["k"]["value"], v["T_ref"]["value"]
    return kk, [f"k = {kk:g} W/(m*K) for {material} at {tref:g} K from table thermal.solids"]


def solid_props(material: str) -> dict:
    """rho, cp, k (and T_ref) of a table thermal.solids row; refuses rows without cp."""
    tbl = get_table("thermal.solids")
    v = tbl.lookup({"material": material}, None, ["k", "rho", "T_ref"])["values"]
    out = {c: v[c]["value"] for c in v}
    try:
        out["cp"] = tbl.value("cp", {"material": material})
    except EngCalcError:
        raise InputError(f"table thermal.solids has no specific heat for {material!r}",
                         fix="give density, cp and k explicitly instead of material", field="material") from None
    return out
