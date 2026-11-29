"""Dimension vectors.

Ten base dimensions. The first seven are the SI base quantities (BIPM SI Brochure 9th ed., 2019, Table 2).
Three more are tracked deliberately so that common LLM mistakes are refused instead of silently accepted:

* angle (rad)       - SI treats the radian as dimensionless; here it is a dimension so that "45" is never
                      silently taken as radians, "45 deg" cannot feed an efficiency input, and rpm -> Hz
                      (a hidden factor 2*pi) is refused. Torque (N*m) and energy (J) share dimensions.
* information (bit) - so MB vs Mb vs MiB are distinct and checkable (IEC 80000-13).
* currency (USD)    - so money is never confused with a pure number. No exchange rates exist offline.

Exponents are Fractions, so V/sqrt(Hz) (noise density) is exact.
"""
from __future__ import annotations

from fractions import Fraction
from typing import Iterable

BASE_SYMBOLS = ("m", "kg", "s", "A", "K", "mol", "cd", "rad", "bit", "USD")
BASE_NAMES = ("length", "mass", "time", "current", "temperature", "amount", "luminous_intensity",
              "angle", "information", "currency")
_N = len(BASE_SYMBOLS)


def _frac(x) -> Fraction:
    if isinstance(x, Fraction):
        return x
    if isinstance(x, int):
        return Fraction(x)
    if isinstance(x, float):
        f = Fraction(x).limit_denominator(1000)
        if abs(float(f) - x) > 1e-12:
            raise ValueError(f"exponent {x!r} is not a simple fraction")
        return f
    return Fraction(x)


class Dim:
    """Immutable dimension vector (exponents of the ten base dimensions)."""

    __slots__ = ("e",)

    def __init__(self, exps: Iterable = ()):
        e = tuple(_frac(x) for x in exps)
        if len(e) < _N:
            e = e + (Fraction(0),) * (_N - len(e))
        if len(e) != _N:
            raise ValueError(f"Dim needs {_N} exponents, got {len(e)}")
        object.__setattr__(self, "e", e)

    def __setattr__(self, k, v):  # immutable
        raise AttributeError("Dim is immutable")

    @classmethod
    def base(cls, index: int) -> "Dim":
        e = [0] * _N
        e[index] = 1
        return cls(e)

    @classmethod
    def from_dict(cls, d: dict[str, int | Fraction]) -> "Dim":
        e = [0] * _N
        for k, v in d.items():
            if k in BASE_SYMBOLS:
                e[BASE_SYMBOLS.index(k)] = v
            elif k in BASE_NAMES:
                e[BASE_NAMES.index(k)] = v
            else:
                raise KeyError(f"unknown base dimension {k!r}")
        return cls(e)

    # --- algebra -------------------------------------------------------------------------------------
    def __mul__(self, other: "Dim") -> "Dim":
        return Dim(a + b for a, b in zip(self.e, other.e))

    def __truediv__(self, other: "Dim") -> "Dim":
        return Dim(a - b for a, b in zip(self.e, other.e))

    def __pow__(self, p) -> "Dim":
        p = _frac(p)
        return Dim(a * p for a in self.e)

    def __eq__(self, other) -> bool:
        return isinstance(other, Dim) and self.e == other.e

    def __ne__(self, other) -> bool:
        return not self.__eq__(other)

    def __hash__(self) -> int:
        return hash(self.e)

    @property
    def dimensionless(self) -> bool:
        return all(x == 0 for x in self.e)

    def without_angle(self) -> "Dim":
        e = list(self.e)
        e[7] = Fraction(0)
        return Dim(e)

    def as_dict(self) -> dict[str, str]:
        return {BASE_SYMBOLS[i]: str(x) for i, x in enumerate(self.e) if x != 0}

    # --- text ----------------------------------------------------------------------------------------
    def __str__(self) -> str:
        """Base-unit expression, ASCII, e.g. 'kg*m^2/s^2'. Dimensionless -> '1'."""
        num, den = [], []
        for sym, x in zip(BASE_SYMBOLS, self.e):
            if x == 0:
                continue
            target = num if x > 0 else den
            a = abs(x)
            target.append(sym if a == 1 else f"{sym}^{a}" if a.denominator == 1 else f"{sym}^({a})")
        if not num and not den:
            return "1"
        s = "*".join(num) if num else "1"
        if den:
            s += "/" + (den[0] if len(den) == 1 else "(" + "*".join(den) + ")")
        return s

    def __repr__(self) -> str:
        return f"Dim({self})"

    def name(self) -> str:
        """Human quantity name if known (e.g. 'pressure or stress'), else the base-unit expression."""
        return QUANTITY_NAMES.get(self, f"[{self}]")


def _d(**kw) -> Dim:
    return Dim.from_dict(kw)


DIMENSIONLESS = Dim()
LENGTH = _d(m=1)
MASS = _d(kg=1)
TIME = _d(s=1)
CURRENT = _d(A=1)
TEMPERATURE = _d(K=1)
AMOUNT = _d(mol=1)
LUMINOUS = _d(cd=1)
ANGLE = _d(rad=1)
INFORMATION = _d(bit=1)
CURRENCY = _d(USD=1)

# Quantity names for messages and JSON schema. Where two quantities share a dimension the name says so.
QUANTITY_NAMES: dict[Dim, str] = {
    DIMENSIONLESS: "dimensionless",
    LENGTH: "length",
    MASS: "mass",
    TIME: "time",
    CURRENT: "electric current",
    TEMPERATURE: "temperature",
    AMOUNT: "amount of substance",
    LUMINOUS: "luminous intensity",
    ANGLE: "angle",
    INFORMATION: "information (bits)",
    CURRENCY: "money (USD)",
    _d(m=2): "area",
    _d(m=3): "volume",
    _d(m=4): "second moment of area",
    _d(m=-1): "inverse length (wavenumber, curvature)",
    _d(m=1, s=-1): "velocity",
    _d(m=1, s=-2): "acceleration",
    _d(s=-1): "frequency or rate",
    _d(rad=1, s=-1): "angular velocity",
    _d(rad=1, s=-2): "angular acceleration",
    _d(kg=1, m=1, s=-2): "force",
    _d(kg=1, m=-1, s=-2): "pressure or stress (or energy density)",
    _d(kg=1, m=2, s=-2): "energy, work or torque",
    _d(kg=1, m=2, s=-3): "power",
    _d(kg=1, m=1, s=-1): "momentum or impulse",
    _d(kg=1, m=2, s=-1): "angular momentum",
    _d(kg=1, m=2): "mass moment of inertia",
    _d(kg=1, m=-3): "density",
    _d(kg=1, m=-2): "areal (surface) density",
    _d(kg=1, m=-1): "linear density",
    _d(kg=1, s=-2): "stiffness (force per length) or surface tension",
    _d(kg=1, m=-1, s=-1): "dynamic viscosity",
    _d(m=2, s=-1): "kinematic viscosity or diffusivity",
    _d(m=3, s=-1): "volumetric flow rate",
    _d(kg=1, s=-1): "mass flow rate",
    _d(A=1, s=1): "electric charge",
    _d(kg=1, m=2, s=-3, A=-1): "voltage",
    _d(kg=1, m=2, s=-3, A=-2): "electrical resistance",
    _d(kg=-1, m=-2, s=3, A=2): "electrical conductance",
    _d(kg=-1, m=-2, s=4, A=2): "capacitance",
    _d(kg=1, m=2, s=-2, A=-2): "inductance",
    _d(kg=1, m=2, s=-2, A=-1): "magnetic flux",
    _d(kg=1, s=-2, A=-1): "magnetic flux density",
    _d(kg=1, m=3, s=-3, A=-2): "electrical resistivity",
    _d(kg=1, m=1, s=-3, A=-1): "electric field strength",
    _d(A=1, m=-2): "current density",
    _d(kg=1, m=1, s=-3, K=-1): "thermal conductivity",
    _d(kg=1, s=-3, K=-1): "heat transfer coefficient",
    _d(kg=1, s=-3): "heat flux or irradiance",
    _d(m=2, s=-2, K=-1): "specific heat capacity",
    _d(kg=1, m=2, s=-2, K=-1): "heat capacity or entropy",
    _d(K=1, kg=-1, m=-2, s=3): "thermal resistance",
    _d(K=-1): "thermal expansion coefficient",
    _d(m=2, s=-2): "specific energy",
    _d(kg=1, mol=-1): "molar mass",
    _d(mol=1, m=-3): "concentration",
    _d(kg=1, m=2, s=-2, mol=-1): "molar energy",
    _d(bit=1, s=-1): "data rate",
    _d(cd=1, rad=2): "luminous flux",
    _d(cd=1, rad=2, m=-2): "illuminance",
    _d(cd=1, m=-2): "luminance",
    _d(USD=1, kg=-1, m=-2, s=2): "price per energy",
}
