"""Physical constants with citations. Use these instead of typing numbers into calculators.

The seven defining constants of the SI are exact (SI Brochure 9th ed., 2019, Table 1). R, F, sigma, the Wien
constant and the molar volume are exact consequences of them and are computed here, not typed. Measured
constants (G, mu0, eps0, Z0, m_e, m_u) are CODATA 2018 recommended values.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .citations import Citation
from .errors import NotFoundError

_SI9 = Citation("BIPM, The International System of Units (SI Brochure), 9th ed. (2019)", "Table 1 (defining "
                "constants, exact)", "https://www.bipm.org/en/publications/si-brochure")
_CODATA = Citation("E. Tiesinga, P. J. Mohr, D. B. Newell, B. N. Taylor, CODATA Recommended Values of the "
                   "Fundamental Physical Constants: 2018, Rev. Mod. Phys. 93, 025010 (2021)",
                   "recommended values (online: NIST Reference on Constants, Units, and Uncertainty)", "https://physics.nist.gov/cuu/Constants/")
_CGPM1901 = Citation("3rd CGPM (1901), declaration on the unit of mass and the definition of weight; "
                     "NIST SP 811 (2008) App. B.8", "standard acceleration of gravity g_n = 9.80665 m/s^2, exact",
                     "https://www.nist.gov/pml/special-publication-811")
_CGPM1954 = Citation("10th CGPM (1954), Resolution 4; NIST SP 811 (2008) App. B.8",
                     "standard atmosphere = 101325 Pa, exact", "https://www.nist.gov/pml/special-publication-811")
_SI9_T0 = Citation("BIPM, The International System of Units (SI Brochure), 9th ed. (2019)",
                   "Sec. 2.3.1 (Celsius temperature t = T - T0, T0 = 273.15 K)",
                   "https://www.bipm.org/en/publications/si-brochure")


@dataclass(frozen=True)
class Constant:
    name: str
    symbol: str
    value: float
    unit: str
    description: str
    citation: Citation
    exact: bool
    relative_uncertainty: float = 0.0

    def to_dict(self) -> dict:
        return {"name": self.name, "symbol": self.symbol, "value": self.value, "unit": self.unit,
                "description": self.description, "exact": self.exact,
                "relative_uncertainty": self.relative_uncertainty, "citation": self.citation.text()}


# --- defining constants (exact) ------------------------------------------------------------------
C = 299792458.0                 # m/s
H = 6.62607015e-34              # J*s
E_CHARGE = 1.602176634e-19      # C
K_B = 1.380649e-23              # J/K
N_A = 6.02214076e23             # 1/mol

# --- exact derived ---------------------------------------------------------------------------------
R = N_A * K_B                                            # J/(mol*K)   CODATA 2018: 8.314462618...
F = N_A * E_CHARGE                                       # C/mol       CODATA 2018: 96485.33212...
SIGMA = 2 * math.pi ** 5 * K_B ** 4 / (15 * H ** 3 * C ** 2)   # W/(m^2*K^4)  CODATA 2018: 5.670374419e-8


def _wien_x() -> float:
    """Root of x = 5 (1 - exp(-x)) (Planck's law maximum in wavelength), by Newton iteration."""
    x = 5.0
    for _ in range(50):
        f = x - 5.0 + 5.0 * math.exp(-x)
        x -= f / (1.0 + -5.0 * math.exp(-x))
    return x


WIEN_B = H * C / (K_B * _wien_x())                       # m*K         CODATA 2018: 2.897771955e-3
G0 = 9.80665                                             # m/s^2, exact
ATM = 101325.0                                           # Pa, exact
T0 = 273.15                                              # K, exact
V_M = R * T0 / ATM                                       # m^3/mol at 273.15 K, 101.325 kPa (CODATA 2018: 22.41396954e-3)

# --- measured (CODATA 2018) ------------------------------------------------------------------------
G = 6.67430e-11                 # m^3/(kg*s^2), rel. unc. 2.2e-5
MU0 = 1.25663706212e-6          # N/A^2, rel. unc. 1.5e-10
EPS0 = 8.8541878128e-12         # F/m, rel. unc. 1.5e-10
Z0 = 376.730313668              # ohm, rel. unc. 1.5e-10
M_E = 9.1093837015e-31          # kg, rel. unc. 3.0e-10
M_U = 1.66053906660e-27         # kg (atomic mass constant = 1 Da), rel. unc. 3.0e-10

CONSTANTS: dict[str, Constant] = {k.name: k for k in [
    Constant("c", "c", C, "m/s", "speed of light in vacuum", _SI9, True),
    Constant("h", "h", H, "J*s", "Planck constant", _SI9, True),
    Constant("e", "e", E_CHARGE, "C", "elementary charge", _SI9, True),
    Constant("k_B", "k", K_B, "J/K", "Boltzmann constant", _SI9, True),
    Constant("N_A", "N_A", N_A, "1/mol", "Avogadro constant", _SI9, True),
    Constant("R", "R", R, "J/(mol*K)", "molar gas constant, R = N_A * k (exact)", _SI9, True),
    Constant("F", "F", F, "C/mol", "Faraday constant, F = N_A * e (exact)", _SI9, True),
    Constant("sigma", "sigma", SIGMA, "W/(m^2*K^4)",
             "Stefan-Boltzmann constant, 2 pi^5 k^4 / (15 h^3 c^2) (exact)", _SI9, True),
    Constant("wien_b", "b", WIEN_B, "m*K", "Wien wavelength displacement law constant, h c / (k x), "
             "x = 4.965114231744276... (exact)", _SI9, True),
    Constant("g0", "g_n", G0, "m/s^2", "standard acceleration of gravity", _CGPM1901, True),
    Constant("atm", "atm", ATM, "Pa", "standard atmosphere", _CGPM1954, True),
    Constant("T0", "T_0", T0, "K", "zero of the Celsius scale (273.15 K)", _SI9_T0, True),
    Constant("V_m", "V_m", V_M, "m^3/mol", "molar volume of an ideal gas at 273.15 K and 101.325 kPa, R T0 / atm",
             _SI9, True),
    Constant("G", "G", G, "m^3/(kg*s^2)", "Newtonian constant of gravitation", _CODATA, False, 2.2e-5),
    Constant("mu0", "mu_0", MU0, "N/A^2", "vacuum magnetic permeability", _CODATA, False, 1.5e-10),
    Constant("eps0", "epsilon_0", EPS0, "F/m", "vacuum electric permittivity", _CODATA, False, 1.5e-10),
    Constant("Z0", "Z_0", Z0, "ohm", "characteristic impedance of vacuum", _CODATA, False, 1.5e-10),
    Constant("m_e", "m_e", M_E, "kg", "electron mass", _CODATA, False, 3.0e-10),
    Constant("m_u", "m_u", M_U, "kg", "atomic mass constant (1 Da)", _CODATA, False, 3.0e-10),
]}


def get_constant(name: str) -> Constant:
    if name in CONSTANTS:
        return CONSTANTS[name]
    low = {k.lower(): k for k in CONSTANTS}
    if name.lower() in low:
        return CONSTANTS[low[name.lower()]]
    raise NotFoundError(f"unknown constant {name!r}", fix="available: " + ", ".join(CONSTANTS))
