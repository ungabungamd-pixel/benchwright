"""Private helpers for the pcb_signal domain: shared citations, copper constants and numerical routines.

No calculators live here. Every number below carries its source in the comment next to it.
"""
from __future__ import annotations

import math

from engcalc.core import RangeError, cite, constants

# ------------------------------------------------------------------------------------------------
# Sources (one string per work; locators are added where each is used)
# ------------------------------------------------------------------------------------------------
IPC2221B = "IPC-2221B (2012), Generic Standard on Printed Board Design, IPC, Bannockburn IL"
IEC60028 = "IEC 60028:1925, International Standard of Resistance for Copper"
INCROPERA7 = ("F. P. Incropera, D. P. DeWitt, T. L. Bergman, A. S. Lavine, Fundamentals of Heat and Mass "
              "Transfer, 7th ed., John Wiley & Sons (2011)")
NILSSON11 = "J. W. Nilsson and S. A. Riedel, Electric Circuits, 11th ed., Pearson (2019)"
POZAR3 = "D. M. Pozar, Microwave Engineering, 3rd ed., John Wiley & Sons (2005)"
HAMMERSTAD1980 = ("E. Hammerstad and O. Jensen, 'Accurate Models for Microstrip Computer-Aided Design', IEEE MTT-S "
                  "International Microwave Symposium Digest, pp. 407-409 (1980)")
WHEELER1978 = ("H. A. Wheeler, 'Transmission-Line Properties of a Strip Line Between Parallel Planes', IEEE Trans. "
               "Microwave Theory Tech., vol. MTT-26, no. 11, pp. 866-876 (1978)")
COHN1954 = ("S. B. Cohn, 'Characteristic Impedance of the Shielded-Strip Transmission Line', IRE Trans. Microwave "
            "Theory Tech., vol. MTT-2, pp. 52-57 (1954)")
COHN1955 = ("S. B. Cohn, 'Shielded Coupled-Strip Transmission Line', IRE Trans. Microwave Theory Tech., "
            "vol. MTT-3, no. 5, pp. 29-38 (1955)")
ABRAMOWITZ1964 = ("M. Abramowitz and I. A. Stegun, Handbook of Mathematical Functions, NBS Applied Mathematics "
                  "Series 55 (1964)")
SIMONS2001 = "R. N. Simons, Coplanar Waveguide Circuits, Components, and Systems, Wiley-IEEE Press (2001)"
AN905 = ("J. A. Mears, National Semiconductor Application Note AN-905, Transmission Line RAPIDESIGNER Operation "
         "and Applications Guide (May 1996)")
AN905_URL = "https://www.ti.com/lit/pdf/snla035"
JOHNSON1993 = ("H. W. Johnson and M. Graham, High-Speed Digital Design: A Handbook of Black Magic, Prentice Hall "
               "PTR (1993)")
GROVER1946 = ("F. W. Grover, Inductance Calculations: Working Formulas and Tables, Van Nostrand (1946); Dover "
              "reprint (1962)")
SMITH1999 = ("L. D. Smith, R. E. Anderson, D. W. Forehand, T. J. Pelc, T. Roy, 'Power Distribution System Design "
             "Methodology and Capacitor Selection for Modern CMOS Technology', IEEE Trans. Advanced Packaging, "
             "vol. 22, no. 3, pp. 284-291 (1999)")
HAYT8 = "W. H. Hayt and J. A. Buck, Engineering Electromagnetics, 8th ed., McGraw-Hill (2012)"
STAUFFACHER1928 = ("E. R. Stauffacher, 'Short-Time Current Carrying Capacity of Copper Wire', General Electric "
                   "Review, vol. 31, no. 6 (1928) (reports I. M. Onderdonk's fusing equation)")
IEC60664 = ("IEC 60664-1:2007 (Ed. 2.0), Insulation coordination for equipment within low-voltage systems - "
            "Part 1: Principles, requirements and tests")
TI_SLUP419 = ("Texas Instruments SLUP419, 'Demystifying Clearance and Creepage Distance for High-Voltage End "
              "Equipment', Power Supply Design Seminar (March 2024)")
TI_SLUP419_URL = "https://www.ti.com/lit/pdf/slup419"

# Frequently used citation objects
CITE_IEC60028 = cite(IEC60028, "resistivity of standard annealed copper at 20 degC = 1/58 ohm*mm^2/m "
                               "(0.017241 ohm*mm^2/m); constant-mass temperature coefficient 0.00393 /K at 20 degC")
CITE_OHM = cite(NILSSON11, "Sec. 2.2 (Ohm's law; resistance R = rho*l/A)")
CITE_FOURIER = cite(INCROPERA7, "Sec. 3.1.1, Eq. 3.6 (conduction resistance R = L/(k*A))")
CITE_CU_K = cite(INCROPERA7, "Appendix A, Table A.1 (copper, pure, 300 K: rho = 8933 kg/m^3, k = 401 W/(m*K))")
CITE_AN905_COPPER = cite(AN905, "Microstrip and stripline Z0 (Side Two): standard copper cladding thicknesses "
                                "1/2 oz = 1.78e-3 cm (0.7 mil), 1 oz = 3.556e-3 cm (1.4 mil)", AN905_URL)

# ------------------------------------------------------------------------------------------------
# Copper data
# ------------------------------------------------------------------------------------------------
RHO_CU_20C = 1.0 / 58.0 * 1e-6      # ohm*m; IEC 60028: 1/58 ohm*mm^2/m = 1.72414e-8 ohm*m (annealed copper)
ALPHA_CU_20C = 0.00393              # 1/K at 20 degC; IEC 60028
T_REF_20C = 293.15                  # K (20 degC), the IEC 60028 reference temperature
K_CU = 401.0                        # W/(m*K); Incropera 7e Table A.1, pure copper at 300 K
RHO_MASS_CU = 8933.0                # kg/m^3; Incropera 7e Table A.1, pure copper at 300 K
MIL_PER_OZ = 1.4                    # mil of copper per oz/ft^2: AN-905 standard cladding (1 oz = 1.4 mil)

ETA0 = constants.Z0                 # ohm, impedance of free space (CODATA 2018)
C0 = constants.C                    # m/s, speed of light in vacuum (exact)
MU0 = constants.MU0                 # N/A^2 (CODATA 2018)
EPS0 = constants.EPS0               # F/m (CODATA 2018)


def copper_resistivity(t_kelvin: float, rho20: float = RHO_CU_20C, alpha20: float = ALPHA_CU_20C) -> float:
    """rho(T) = rho20 * (1 + alpha20 * (T - 293.15 K)) (IEC 60028 linear model)."""
    return rho20 * (1.0 + alpha20 * (t_kelvin - T_REF_20C))


def thickness_from(thickness, copper_weight, *, per_oz: float) -> float:
    """Copper thickness in the caller's unit: the explicit thickness, or copper weight (oz/ft^2) * per_oz,
    where per_oz is the thickness of 1 oz/ft^2 in that same unit (AN-905 convention 1 oz = 1.4 mil)."""
    if thickness is not None:
        return thickness
    return copper_weight * per_oz


# ------------------------------------------------------------------------------------------------
# Complete elliptic integral of the first kind (Abramowitz & Stegun 17.6: arithmetic-geometric mean)
#
# Conformal-mapping moduli such as k = tanh(pi W/2b) round to exactly 1.0 in floating point long before the
# geometry is unreasonable (tanh(19.6) == 1.0), so sqrt(1 - k^2) cannot be used for the complement. Every
# routine below therefore takes the complementary modulus k' (and ln(1/k') for when k' itself underflows)
# computed by the caller from an exact identity, and evaluates
#     K(k) = pi / (2 AGM(1, k'))                       (A&S 17.6: a0 = 1, b0 = k')
#     K(k) = ln(4/k')  for k' < 1e-8                   (A&S 17.3.26, limiting form as k' -> 0; the next term,
#                                                      (k'^2/4)(ln(4/k') - 1), is below 1e-15 relative there)
# ------------------------------------------------------------------------------------------------
LN2 = math.log(2.0)
LN4 = math.log(4.0)
_K_ASYMPTOTIC_BELOW = 1e-8


def _agm1(m: float) -> float:
    """Arithmetic-geometric mean AGM(1, m) for 0 < m <= 1 (A&S 17.6)."""
    a, g = 1.0, m
    for _ in range(80):
        if abs(a - g) <= 1e-16 * a:
            break
        a, g = 0.5 * (a + g), math.sqrt(a * g)
    return a


def k_of_complement(kp: float, ln_inv_kp: float | None = None) -> float:
    """K(k) for the modulus k whose COMPLEMENTARY modulus is kp = sqrt(1 - k^2), 0 <= kp <= 1.

    ln_inv_kp = ln(1/kp) may be passed so that the result stays exact when kp underflows to 0."""
    if kp >= _K_ASYMPTOTIC_BELOW:
        return math.pi / (2.0 * _agm1(min(kp, 1.0)))
    if ln_inv_kp is None:
        if not kp > 0.0:
            raise RangeError("elliptic modulus is exactly 1 (K is infinite)", fix="check the geometry inputs")
        ln_inv_kp = -math.log(kp)
    return LN4 + ln_inv_kp


def ellip_k(k: float) -> float:
    """K(k) with modulus k (0 <= k < 1): K = pi / (2 * AGM(1, sqrt(1 - k^2)))."""
    if not 0.0 <= k < 1.0:
        raise RangeError(f"elliptic modulus k = {k!r} must be in [0, 1)", fix="check the geometry inputs")
    return k_of_complement(math.sqrt((1.0 - k) * (1.0 + k)))


def k_ratio(k: float, kp: float | None = None, ln_inv_kp: float | None = None) -> float:
    """K(k') / K(k) for 0 < k < 1, k' = sqrt(1 - k^2).

    When k is close to 1 pass kp (and ln_inv_kp = ln(1/kp)) computed without cancellation; K(k') is evaluated
    from k itself (K(k') = pi/(2 AGM(1, k))), so a small k needs no special care."""
    if not k > 0.0:
        raise RangeError(f"elliptic modulus k = {k!r} must be > 0", fix="check the geometry inputs")
    if kp is None:
        if not k < 1.0:
            raise RangeError(f"elliptic modulus k = {k!r} must be < 1", fix="check the geometry inputs")
        kp = math.sqrt((1.0 - k) * (1.0 + k))
    return k_of_complement(min(k, 1.0)) / k_of_complement(kp, ln_inv_kp)


# Moduli built from hyperbolic functions, with their complements from exact identities ---------------------
def ln_cosh(x: float) -> float:
    """ln(cosh x) without overflow."""
    x = abs(x)
    return x + math.log1p(math.exp(-2.0 * x)) - LN2


def ln_sinh(x: float) -> float:
    """ln(sinh x) for x > 0 without overflow."""
    if x < 20.0:
        return math.log(math.sinh(x))
    return x + math.log1p(-math.exp(-2.0 * x)) - LN2


def _modulus(k: float, ln_inv_kp: float) -> tuple[float, float, float]:
    kp = math.exp(-ln_inv_kp) if ln_inv_kp < 700.0 else 0.0
    return k, kp, ln_inv_kp


def tanh_modulus(x: float) -> tuple[float, float, float]:
    """(k, k', ln(1/k')) for k = tanh(x), x > 0: k' = sech(x) exactly (1 - tanh^2 = sech^2)."""
    return _modulus(math.tanh(x), ln_cosh(x))


def tanh_product_modulus(a: float, c: float) -> tuple[float, float, float]:
    """(k, k', ln(1/k')) for k = tanh(a) tanh(c), a, c > 0.

    1 - tanh^2(x) tanh^2(y) = sech^2(x) + tanh^2(x) sech^2(y) (from 1 - tanh^2 = sech^2), taken with x = min(a, c)
    so that the bracket below is between 1 and 2."""
    x, y = min(a, c), max(a, c)
    ln_kp2 = -2.0 * ln_cosh(x) + math.log1p(math.tanh(x) ** 2 * math.exp(2.0 * (ln_cosh(x) - ln_cosh(y))))
    return _modulus(math.tanh(a) * math.tanh(c), -0.5 * ln_kp2)


def tanh_ratio_modulus(a: float, c: float) -> tuple[float, float, float]:
    """(k, k', ln(1/k')) for k = tanh(a)/tanh(c), 0 < a < c.

    1 - k^2 = (tanh c - tanh a)(tanh c + tanh a)/tanh^2 c with tanh c - tanh a = sinh(c - a)/(cosh a cosh c)."""
    ta, tc = math.tanh(a), math.tanh(c)
    ln_kp2 = ln_sinh(c - a) + math.log(ta + tc) - ln_cosh(a) - ln_cosh(c) - 2.0 * math.log(tc)
    return _modulus(ta / tc, -0.5 * ln_kp2)


def sinh_ratio_modulus(a: float, c: float) -> tuple[float, float, float]:
    """(k, k', ln(1/k')) for k = sinh(a)/sinh(c), 0 < a < c.

    1 - k^2 = sinh(c - a) sinh(c + a)/sinh^2 c (sinh^2 c - sinh^2 a = sinh(c + a) sinh(c - a))."""
    ln_kp2 = ln_sinh(c - a) + ln_sinh(c + a) - 2.0 * ln_sinh(c)
    return _modulus(math.exp(ln_sinh(a) - ln_sinh(c)), -0.5 * ln_kp2)


def ratio_modulus(s: float, w: float) -> tuple[float, float, float]:
    """(k, k', ln(1/k')) for the CPW modulus k = S/(S + 2W): k' = 2 sqrt(W (S + W))/(S + 2W) exactly."""
    kp = 2.0 * math.sqrt(w * (s + w)) / (s + 2.0 * w)
    return s / (s + 2.0 * w), kp, -math.log(kp)


# ------------------------------------------------------------------------------------------------
# Hammerstad & Jensen (1980) microstrip
# ------------------------------------------------------------------------------------------------
def hj_z01(u: float) -> float:
    """Impedance of the air-filled microstrip, zero thickness, u = w/h."""
    f = 6.0 + (2.0 * math.pi - 6.0) * math.exp(-((30.666 / u) ** 0.7528))
    return ETA0 / (2.0 * math.pi) * math.log(f / u + math.sqrt(1.0 + (2.0 / u) ** 2))


def hj_eeff0(u: float, er: float) -> float:
    """Static effective permittivity, zero thickness."""
    a = (1.0 + math.log((u ** 4 + (u / 52.0) ** 2) / (u ** 4 + 0.432)) / 49.0
         + math.log(1.0 + (u / 18.1) ** 3) / 18.7)
    b = 0.564 * ((er - 0.9) / (er + 3.0)) ** 0.053
    return (er + 1.0) / 2.0 + (er - 1.0) / 2.0 * (1.0 + 10.0 / u) ** (-a * b)


def hj_microstrip(u: float, t_over_h: float, er: float) -> tuple[float, float]:
    """(Z0, e_eff) with the Hammerstad-Jensen finite-thickness correction (t_over_h = 0: none)."""
    if t_over_h > 0.0:
        coth = 1.0 / math.tanh(math.sqrt(6.517 * u))
        du1 = t_over_h / math.pi * math.log(1.0 + 4.0 * math.e / (t_over_h * coth ** 2))
        dur = 0.5 * (1.0 + 1.0 / math.cosh(math.sqrt(er - 1.0))) * du1
    else:
        du1 = dur = 0.0
    u1, ur = u + du1, u + dur
    ee_r = hj_eeff0(ur, er)
    z0 = hj_z01(ur) / math.sqrt(ee_r)
    e_eff = ee_r * (hj_z01(u1) / hj_z01(ur)) ** 2
    return z0, e_eff


# ------------------------------------------------------------------------------------------------
# Wheeler (1978) stripline, centred strip of thickness t between planes spaced b
# ------------------------------------------------------------------------------------------------
def wheeler_stripline_z0(w: float, b: float, t: float, er: float) -> float:
    bt = b - t
    if t > 0.0:
        x = t / b
        m = 2.0 / (1.0 + (2.0 / 3.0) * x / (1.0 - x))
        dw = x / (math.pi * (1.0 - x)) * (1.0 - 0.5 * math.log((x / (2.0 - x)) ** 2
                                                             + (0.0796 * x / (w / b + 1.1 * x)) ** m))
    else:
        dw = 0.0
    wp = w / bt + dw                       # W'/(b - t)
    q = 8.0 / (math.pi * wp)
    return ETA0 / (4.0 * math.pi * math.sqrt(er)) * math.log(
        1.0 + 4.0 / (math.pi * wp) * (q + math.sqrt(q * q + 6.27)))


# ------------------------------------------------------------------------------------------------
# Root finding
# ------------------------------------------------------------------------------------------------
def solve_decreasing(f, target: float, lo: float, hi: float, *, what: str, fix: str) -> float:
    """x in [lo, hi] (lo > 0) with f(x) = target for a DECREASING f, by bisection in log(x)."""
    f_lo, f_hi = f(lo), f(hi)
    if not f_hi <= target <= f_lo:
        raise RangeError(f"{what}: the target {target:.6g} is outside the reachable range "
                         f"{f_hi:.6g} .. {f_lo:.6g} of this method", fix=fix)
    a, b = math.log(lo), math.log(hi)
    for _ in range(200):
        m = 0.5 * (a + b)
        if f(math.exp(m)) > target:
            a = m
        else:
            b = m
        if b - a < 1e-14:
            break
    return math.exp(0.5 * (a + b))


def check_positive(name: str, value: float, fix: str = "") -> None:
    if not value > 0.0:
        raise RangeError(f"{name} = {value:.6g} must be positive", fix=fix or "check the inputs")
