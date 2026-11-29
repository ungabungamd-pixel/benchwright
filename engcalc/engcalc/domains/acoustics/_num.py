"""Numerical helpers shared by the acoustics calculators (no calculators here).

Each helper names the equation it implements; the calculators cite the sources.
"""
from __future__ import annotations

import math

from engcalc.core import constants

# Dry air (U.S. Standard Atmosphere 1976): mean molar mass and ratio of specific heats.
M_AIR = 0.0289644      # kg/mol
GAMMA_AIR = 1.4
LN10 = math.log(10.0)
TEN_LG_E = 10.0 / LN10  # 4.3429... dB per neper of intensity (10 lg e)


def c_air(t_kelvin: float) -> float:
    """Speed of sound in dry air as an ideal gas: c = sqrt(gamma R T / M)."""
    return math.sqrt(GAMMA_AIR * constants.R * t_kelvin / M_AIR)


def rho_air(t_kelvin: float, p_pa: float = 101325.0) -> float:
    """Density of dry air as an ideal gas: rho = p M / (R T)."""
    return p_pa * M_AIR / (constants.R * t_kelvin)


def energy_sum(levels) -> float:
    """L = 10 lg sum 10^(L_i/10) (incoherent addition)."""
    m = max(levels)
    s = sum(10.0 ** ((x - m) / 10.0) for x in levels)
    return m + 10.0 * math.log10(s)


def energy_mean(levels) -> float:
    """L = 10 lg ((1/N) sum 10^(L_i/10))."""
    return energy_sum(levels) - 10.0 * math.log10(len(levels))


def lg(x: float) -> float:
    return math.log10(x)


# ---- IEC 61672-1:2013 Annex E analytic frequency weightings ------------------------------------------------
F1, F2, F3, F4 = 20.60, 107.7, 737.9, 12194.0
A1000, C1000 = -2.000, -0.062


def weight_c(f: float) -> float:
    f2 = f * f
    return 20.0 * lg(F4 * F4 * f2 / ((f2 + F1 * F1) * (f2 + F4 * F4))) - C1000


def weight_a(f: float) -> float:
    f2 = f * f
    r = F4 * F4 * f2 * f2 / ((f2 + F1 * F1) * math.sqrt((f2 + F2 * F2) * (f2 + F3 * F3)) * (f2 + F4 * F4))
    return 20.0 * lg(r) - A1000


# ---- IEC 61260-1:2014 base-ten band frequencies ---------------------------------------------------------------
G10 = 10.0 ** 0.3


def band_index(f: float, b: int) -> int:
    """Nearest band index x for a 1/b-octave band: f_m = 1000 * G^(x/b), G = 10^(3/10)."""
    return int(round(b * math.log10(f / 1000.0) / 0.3))


def band_mid(x: int, b: int) -> float:
    return 1000.0 * G10 ** (x / b)


def band_edges(x: int, b: int) -> tuple[float, float]:
    fm = band_mid(x, b)
    k = G10 ** (1.0 / (2 * b))
    return fm / k, fm * k


# ---- ISO 9613-1:1993 pure-tone atmospheric absorption ---------------------------------------------------------
P_REF_KPA = 101.325
T0_9613 = 293.15
T01_9613 = 273.16


def h_molar_percent(t_kelvin: float, rh_percent: float, p_kpa: float) -> float:
    """Molar concentration of water vapour h (%) from relative humidity (ISO 9613-1 Annex B, Eqs. B.1-B.3)."""
    c = -6.8346 * (T01_9613 / t_kelvin) ** 1.261 + 4.6151
    return rh_percent * (10.0 ** c) / (p_kpa / P_REF_KPA)


def iso9613_alpha_db_per_m(f: float, t_kelvin: float, rh_percent: float, p_kpa: float) -> tuple[float, float, float, float]:
    """ISO 9613-1 Eqs. (3)-(5): attenuation coefficient alpha in dB/m and the relaxation frequencies.

    Returns (alpha_dB_per_m, frO, frN, h_percent)."""
    pr = p_kpa / P_REF_KPA
    tr = t_kelvin / T0_9613
    h = h_molar_percent(t_kelvin, rh_percent, p_kpa)
    fro = pr * (24.0 + 4.04e4 * h * (0.02 + h) / (0.391 + h))
    frn = pr * tr ** -0.5 * (9.0 + 280.0 * h * math.exp(-4.170 * (tr ** (-1.0 / 3.0) - 1.0)))
    alpha = 8.686 * f * f * (1.84e-11 / pr * tr ** 0.5
                             + tr ** -2.5 * (0.01275 * math.exp(-2239.1 / t_kelvin) / (fro + f * f / fro)
                                             + 0.1068 * math.exp(-3352.0 / t_kelvin) / (frn + f * f / frn)))
    return alpha, fro, frn, h
