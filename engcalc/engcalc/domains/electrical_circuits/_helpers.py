"""Private helpers for the electrical_circuits domain (no calculators here)."""
from __future__ import annotations

import math

from engcalc.core import InputError, RangeError, get_table

# ---------------------------------------------------------------------------------------------------------
# AWG (ASTM B258): d = 0.005 in * 92^((36 - n)/39); 0 = 1/0, -1 = 2/0, -2 = 3/0, -3 = 4/0
# ---------------------------------------------------------------------------------------------------------
_AWG_ZEROS = {"4/0": -3, "3/0": -2, "2/0": -1, "1/0": 0, "0000": -3, "000": -2, "00": -1, "0": 0}
AWG_CHOICES: dict[str, str] = {"4/0": "AWG 4/0 (0000)", "3/0": "AWG 3/0 (000)", "2/0": "AWG 2/0 (00)",
                                "1/0": "AWG 1/0 (0)", "0000": "same as 4/0", "000": "same as 3/0",
                                "00": "same as 2/0", "0": "same as 1/0"}
AWG_CHOICES.update({str(n): f"AWG {n}" for n in range(1, 41)})
INCH = 0.0254                     # m, exact (international inch)
CMIL_M2 = math.pi / 4 * (1e-3 * INCH) ** 2   # 1 circular mil = area of a 1-mil-diameter circle, in m^2


def awg_number(label: str) -> int:
    """AWG label ('4/0', '00', '12') -> gauge number n (-3 ... 40)."""
    s = str(label).strip()
    if s in _AWG_ZEROS:
        return _AWG_ZEROS[s]
    try:
        n = int(s)
    except ValueError:
        raise InputError(f"unknown AWG size {label!r}", fix="use 4/0, 3/0, 2/0, 1/0 or 1 ... 40") from None
    if not 1 <= n <= 40:
        raise InputError(f"AWG {n} is outside 4/0 ... 40", fix="use 4/0, 3/0, 2/0, 1/0 or 1 ... 40")
    return n


def awg_label(n: int) -> str:
    return f"{-n + 1}/0" if n <= 0 else str(n)


def awg_diameter_m(n: int) -> float:
    """ASTM B258 nominal diameter (m) of AWG n."""
    return 0.005 * INCH * 92.0 ** ((36 - n) / 39.0)


def awg_area_m2(n: int) -> float:
    d = awg_diameter_m(n)
    return math.pi * d * d / 4.0


AWG_ORDER = list(range(40, -4, -1))     # thinnest (40) ... thickest (4/0 = -3)


# ---------------------------------------------------------------------------------------------------------
# Conductor materials (table electrical_circuits.conductor_materials)
# ---------------------------------------------------------------------------------------------------------
def material_props(material: str) -> tuple[float, float]:
    row = get_table("electrical_circuits.conductor_materials").row({"material": material})
    return row["rho_20"], row["alpha_20"]


def resistivity_at(rho_20: float, alpha_20: float, t_degc: float) -> float:
    """rho(T) = rho_20 (1 + alpha_20 (T - 20 degC)) (linear model of IEC 60028)."""
    return rho_20 * (1.0 + alpha_20 * (t_degc - 20.0))


# ---------------------------------------------------------------------------------------------------------
# Preferred-number series (tables electrical_circuits.eseries / renard_r10)
# ---------------------------------------------------------------------------------------------------------
ESERIES_CHOICES = {"E3": "3 values per decade (+/-40 %)", "E6": "6 per decade (+/-20 %, common capacitors)",
                   "E12": "12 per decade (+/-10 %)", "E24": "24 per decade (+/-5 %, common resistors)",
                   "E48": "48 per decade (+/-2 %)", "E96": "96 per decade (+/-1 % resistors)"}


def series_mantissas(series: str) -> list[float]:
    tbl = get_table("electrical_circuits.eseries")
    vals = sorted(float(r["value"]) for r in tbl.rows
                  if r["series"] == series and r.get("confidence", tbl.confidence) != "unverified")
    if not vals:
        raise InputError(f"unknown E series {series!r}", fix="use one of " + ", ".join(ESERIES_CHOICES))
    return vals


def record_series_value(series: str, mantissa: float) -> None:
    """Attach the citation of the E-series row that produced a result (records the table use)."""
    tbl = get_table("electrical_circuits.eseries")
    for r in tbl.rows:
        if r["series"] == series and abs(float(r["value"]) - mantissa) < 1e-9:
            tbl.lookup({"series": series, "position": r["position"]}, None, ["value"])
            return


def r10_mantissas() -> list[float]:
    tbl = get_table("electrical_circuits.renard_r10")
    return sorted(float(r["value"]) for r in tbl.rows)


def _clean(x: float) -> float:
    return float(f"{x:.12g}")


def neighbours(x: float, mantissas: list[float]) -> tuple[float, float, float, float]:
    """Preferred values around x > 0: (next_lower_or_equal, next_higher_or_equal, nearest, mantissa_of_nearest).
    'nearest' minimises the ratio error |ln(value/x)| (ties go to the higher value)."""
    if not (x > 0 and math.isfinite(x)):
        raise RangeError("the value must be a positive finite number", fix="pass a positive value with its unit")
    dec = math.floor(math.log10(x))
    cands = sorted({(_clean(m * 10.0 ** d), m) for d in (dec - 1, dec, dec + 1) for m in mantissas})
    lower = max((c for c in cands if c[0] <= x * (1 + 1e-12)), key=lambda c: c[0])
    upper = min((c for c in cands if c[0] >= x * (1 - 1e-12)), key=lambda c: c[0])
    near = upper if abs(math.log(upper[0] / x)) <= abs(math.log(x / lower[0])) else lower
    return lower[0], upper[0], near[0], near[1]


def series_values_between(lo: float, hi: float, mantissas: list[float]) -> list[tuple[float, float]]:
    """All (value, mantissa) of a series with lo <= value <= hi."""
    out = []
    for d in range(math.floor(math.log10(lo)) - 1, math.floor(math.log10(hi)) + 2):
        for m in mantissas:
            v = _clean(m * 10.0 ** d)
            if lo * (1 - 1e-12) <= v <= hi * (1 + 1e-12):
                out.append((v, m))
    return sorted(set(out))


# ---------------------------------------------------------------------------------------------------------
# misc
# ---------------------------------------------------------------------------------------------------------
def par(*rs: float) -> float:
    """Parallel combination of positive resistances."""
    return 1.0 / sum(1.0 / r for r in rs)


def db20(x: float) -> float:
    return 20.0 * math.log10(x)
