"""Units and dimensional analysis - standard library only.

Public API
----------
parse_unit(text) -> Unit                  parse a unit expression ("kN", "W/(m^2*K)", "lbf*in", "dBm")
parse_value(text) -> list[(number, Unit)]  split "12 mm" / "5 ft 3 in" into terms (Unit None = bare number)
convert(value, from_unit, to_unit)        numeric conversion (dimension-checked, temperature-aware)
convert_to(raw, target_unit, policy=..)   read a user value ("3.5 kN", 12, "45 degF") into target_unit
to_si(value, unit) / from_si(si, unit)    SI magnitude <-> value in unit
Quantity(si, dim)                         SI magnitude + dimension; + - * / ** refuse mismatches
unit_citations(unit) -> list[dict]        where each conversion factor in a unit comes from

Grammar of unit expressions (ASCII after normalisation: micro sign -> u, Omega -> ohm, degree-C -> degC,
superscript 2 -> ^2, middle dot -> *):
    expr  := chain ('/' chain)*      engineering convention: '/' divides by the WHOLE following product,
                                       so "J/kg*K" == "J/(kg*K)" and "W/m^2*K" == "W/(m^2*K)"
    chain := power (('*' | '.' | '-' | space) power)*
    power := atom ['^' exponent] | NAME<digits>      ("m2" == "m^2", "s-1" == "s^-1")
    atom  := NAME | NUMBER | '(' expr ')' | 'sqrt(' expr ')'
Temperatures: degC/degF alone are absolute scales (offsets applied); inside a compound unit
("W/(m*degC)") they are intervals. delta_degC / delta_degF / delta_K are explicit differences.
"""
from __future__ import annotations

import difflib
import math
import re
from dataclasses import dataclass, field, replace
from fractions import Fraction
from functools import lru_cache
from typing import Any

from . import unitdefs as _defs
from .dims import (ANGLE, DIMENSIONLESS, LENGTH, MASS, QUANTITY_NAMES, TEMPERATURE, TIME, Dim, BASE_NAMES)
from .errors import DimensionError, InputError, RangeError, UnitError

__all__ = ["Unit", "UnitDef", "LevelDef", "Converted", "Quantity", "parse_unit", "parse_value", "convert",
           "convert_to", "to_si", "from_si", "unit_citations", "si_unit_text", "known_units",
           "dims_of", "fmt_number", "fmt_quantity"]


# ================================================================================================
# Definitions
# ================================================================================================
@dataclass(frozen=True)
class UnitDef:
    name: str
    factor: float            # SI value of 1 unit (scale)
    dim: Dim
    offset: float = 0.0      # absolute temperature scales only: SI = value*factor + offset
    temp: str | None = None  # 'abs' (degC, degF), 'neutral' (K, degR), 'delta' (delta_*), None
    prefixable: bool = False
    binary: bool = False
    source: str = "DEF"
    locator: str = ""
    canonical: str = ""      # the defining name (for aliases)


@dataclass(frozen=True)
class LevelDef:
    name: str
    ref_unit: str | None     # None -> pure ratio in dB
    ref_value: float | None
    ref_si: float | None
    ref_dim: Dim | None
    mult: float              # 10 for power quantities, 20 for root-power (field) quantities
    source: str
    locator: str

    @property
    def is_ratio(self) -> bool:
        return self.ref_unit is None


@dataclass(frozen=True)
class Unit:
    """A parsed unit expression."""
    text: str
    factor: float
    dim: Dim
    offset: float = 0.0
    temp: str | None = None
    level: LevelDef | None = None
    notes: tuple[str, ...] = ()
    components: tuple[str, ...] = ()   # canonical names of the unit definitions used

    @property
    def quantity(self) -> str:
        if self.level is not None:
            return "logarithmic ratio (dB)" if self.level.is_ratio else f"level re {self.level.ref_value:g} {self.level.ref_unit}"
        if self.dim == TEMPERATURE and self.temp == "delta":
            return "temperature difference"
        return self.dim.name()


_UNITS: dict[str, UnitDef] = {}
_LEVELS: dict[str, LevelDef] = {}
_PREFIXES: list[tuple[str, float, bool]] = sorted(
    [(p, f, False) for p, f in _defs.SI_PREFIXES.items()] + [(p, f, True) for p, f in _defs.BINARY_PREFIXES.items()],
    key=lambda x: -len(x[0]))
_BASE_DIM_FOR = {f"<{n}>": Dim.base(i) for i, n in enumerate(BASE_NAMES)}
_DB_PSEUDO = UnitDef("dB", 1.0, DIMENSIONLESS, source="IEC60027-3", locator="decibel used as a multiplicative label "
                     "inside compound units such as dB/m", canonical="dB")


# ================================================================================================
# Normalisation and tokenising
# ================================================================================================
_SUPERSCRIPTS = str.maketrans({"\u2070": "0", "\u00b9": "1", "\u00b2": "2", "\u00b3": "3", "\u2074": "4",
                               "\u2075": "5", "\u2076": "6", "\u2077": "7", "\u2078": "8", "\u2079": "9",
                               "\u207b": "-", "\u207a": "+"})
_SUP_RUN = re.compile("[\u2070\u00b9\u00b2\u00b3\u2074-\u2079\u207b\u207a]+")
_REPLACE = [("\u00b5", "u"), ("\u03bc", "u"), ("\u2126", "ohm"), ("\u03a9", "ohm"), ("\u2103", "degC"),
            ("\u2109", "degF"), ("\u212b", "angstrom"), ("\u00c5", "angstrom"), ("\u00b7", "*"), ("\u22c5", "*"),
            ("\u00d7", "*"), ("\u2022", "*"), ("\u2219", "*"), ("\u2212", "-"), ("\u2013", "-"),
            ("\u221a", "sqrt"), ("\u2032", "arcmin"), ("\u2033", "arcsec"), ("**", "^"), ("\u2009", " "),
            ("\u00a0", " "), ("\u202f", " ")]
_DEG_C = re.compile(r"(?:\u00b0|\bdeg(?:ree)?s?)\s*(?:C|celsius|Celsius)\b")
_DEG_F = re.compile(r"(?:\u00b0|\bdeg(?:ree)?s?)\s*(?:F|fahrenheit|Fahrenheit)\b")
_DEG_R = re.compile(r"(?:\u00b0|\bdeg(?:ree)?s?)\s*(?:R|rankine|Rankine)\b")
_DEG_K = re.compile(r"\u00b0\s*K\b")
_ROOT = re.compile(r"(?:\u221a|\bsqrt)\s*([A-Za-z_]+)")   # "sqrt Hz" / root-sign Hz -> sqrt(Hz)


def _normalize(text: str) -> str:
    s = text.strip()
    s = _SUP_RUN.sub(lambda m: "^" + m.group(0).translate(_SUPERSCRIPTS), s)
    s = _DEG_C.sub("degC", s)
    s = _DEG_F.sub("degF", s)
    s = _DEG_R.sub("degR", s)
    s = _DEG_K.sub("K", s)
    s = _ROOT.sub(lambda m: "sqrt(" + m.group(1) + ")", s)
    for a, b in _REPLACE:
        s = s.replace(a, b)
    s = s.replace("\u00b0", "deg")
    return s.strip()


_TOKEN = re.compile(r"""
    (?P<ws>\s+)
  | (?P<name>inH2O|mmH2O|g0|dBm/Hz|[A-Za-z_][A-Za-z_]*|%|\$)
  | (?P<num>(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)
  | (?P<op>[\^*/().+-])
""", re.VERBOSE)


@dataclass
class _Tok:
    kind: str
    text: str
    ws_before: bool


def _tokenize(s: str, original: str) -> list[_Tok]:
    toks: list[_Tok] = []
    pos, ws = 0, False
    while pos < len(s):
        m = _TOKEN.match(s, pos)
        if not m:
            ch = s[pos]
            raise UnitError(f"unsupported character {ch!r} in unit '{original}'",
                            fix="use ASCII unit names, e.g. 'um' for micrometre, 'ohm', 'degC', 'm^2'")
        pos = m.end()
        kind = m.lastgroup
        if kind == "ws":
            ws = True
            continue
        toks.append(_Tok(kind, m.group(0), ws))
        ws = False
    return toks


# ================================================================================================
# Parser
# ================================================================================================
class _Parser:
    def __init__(self, toks: list[_Tok], original: str, allow_numbers: bool = False):
        self.allow_numbers = allow_numbers
        self.t = toks
        self.i = 0
        self.src = original
        self.components: list[str] = []
        self.abs_temps: list[str] = []
        self.names = 0
        self.single: UnitDef | None = None
        self.had_number = False
        self.had_exponent = False

    def peek(self, k: int = 0) -> _Tok | None:
        j = self.i + k
        return self.t[j] if j < len(self.t) else None

    def err(self, msg: str) -> UnitError:
        return UnitError(f"cannot parse unit '{self.src}': {msg}",
                         fix="write units like 'mm', 'kN', 'W/(m^2*K)', 'lbf*in', 'm/s^2', 'degC'")

    def parse(self) -> tuple[float, Dim]:
        if not self.t:
            raise self.err("empty unit")
        f, d = self.expr()
        if self.peek() is not None:
            raise self.err(f"unexpected {self.peek().text!r}")
        return f, d

    def expr(self) -> tuple[float, Dim]:
        if self.peek() is not None and self.peek().text == "/":   # "/s" -> "1/s"
            f, d = 1.0, DIMENSIONLESS
        else:
            f, d = self.chain()
        while self.peek() is not None and self.peek().text == "/":
            self.i += 1
            f2, d2 = self.chain()
            f, d = f / f2, d / d2
        return f, d

    def chain(self) -> tuple[float, Dim]:
        f, d = self.power()
        while True:
            tk = self.peek()
            if tk is None or tk.text in ("/", ")"):
                break
            if tk.text in ("*", ".", "-"):
                self.i += 1
            elif tk.kind in ("name", "num") or tk.text == "(":
                pass  # implicit multiplication ("N m", "kg m^-3")
            else:
                raise self.err(f"unexpected {tk.text!r}")
            f2, d2 = self.power()
            f, d = f * f2, d * d2
        return f, d

    def power(self) -> tuple[float, Dim]:
        start = self.peek()
        f, d = self.atom()
        nxt = self.peek()
        # inline exponent right after a unit name: m2, s-1, cm3
        if start is not None and start.kind == "name" and nxt is not None and not nxt.ws_before:
            if nxt.kind == "num" and re.fullmatch(r"\d+", nxt.text):
                self.i += 1
                return self._apply_exp(f, d, Fraction(int(nxt.text)))
            nn = self.peek(1)
            if nxt.text == "-" and nn is not None and nn.kind == "num" and not nn.ws_before \
                    and re.fullmatch(r"\d+", nn.text):
                self.i += 2
                return self._apply_exp(f, d, -Fraction(int(nn.text)))
        if nxt is not None and nxt.text == "^":
            self.i += 1
            return self._apply_exp(f, d, self.exponent())
        return f, d

    def _apply_exp(self, f: float, d: Dim, p: Fraction) -> tuple[float, Dim]:
        self.had_exponent = True
        return f ** float(p), d ** p

    def exponent(self) -> Fraction:
        tk = self.peek()
        if tk is None:
            raise self.err("missing exponent after '^'")
        if tk.text == "(":
            self.i += 1
            p = self._signed_number()
            if self.peek() is not None and self.peek().text == "/":
                self.i += 1
                den = self._signed_number()
                if den == 0:
                    raise self.err("zero denominator in exponent")
                p = p / den
            if self.peek() is None or self.peek().text != ")":
                raise self.err("missing ')' in exponent")
            self.i += 1
            return p
        return self._signed_number()

    def _signed_number(self) -> Fraction:
        sign = 1
        tk = self.peek()
        if tk is not None and tk.text in ("-", "+"):
            sign = -1 if tk.text == "-" else 1
            self.i += 1
            tk = self.peek()
        if tk is None or tk.kind != "num":
            raise self.err("exponent must be a number")
        self.i += 1
        try:
            fr = Fraction(tk.text).limit_denominator(1000)
        except (ValueError, ZeroDivisionError) as e:
            raise self.err(f"bad exponent {tk.text!r}") from e
        return sign * fr

    def atom(self) -> tuple[float, Dim]:
        tk = self.peek()
        if tk is None:
            raise self.err("unit ends unexpectedly")
        if tk.text == "(":
            self.i += 1
            f, d = self.expr()
            if self.peek() is None or self.peek().text != ")":
                raise self.err("missing ')'")
            self.i += 1
            self.names += 2  # parentheses make it a compound
            return f, d
        if tk.kind == "num":
            prev = self.t[self.i - 1].text if self.i > 0 else None
            if not (self.allow_numbers or (self.i == 0 and tk.text == "1") or prev == "/"):
                raise UnitError(f"cannot parse unit '{self.src}': a number inside a unit is only allowed as "
                                "'1/...' or right after '/' (e.g. 'L/100km')",
                                fix="write the value as one decimal number followed by the unit, e.g. '3.5 in'")
            self.i += 1
            self.had_number = True
            v = float(tk.text)
            if v == 0 or not math.isfinite(v):
                raise self.err("numeric factor must be finite and non-zero")
            return v, DIMENSIONLESS
        if tk.kind == "name":
            self.i += 1
            if tk.text == "sqrt" and self.peek() is not None and self.peek().text == "(":
                self.i += 1
                f, d = self.expr()
                if self.peek() is None or self.peek().text != ")":
                    raise self.err("missing ')' after sqrt(")
                self.i += 1
                self.names += 2
                return f ** 0.5, d ** Fraction(1, 2)
            ud = _resolve(tk.text, self.src)
            self.names += 1
            self.single = ud
            self.components.append(ud.canonical or ud.name)
            if ud.temp == "abs":
                self.abs_temps.append(tk.text)
            return ud.factor, ud.dim
        raise self.err(f"unexpected {tk.text!r}")


def _resolve(name: str, src: str = "") -> UnitDef:
    d = _UNITS.get(name)
    if d is not None:
        return d
    if name in ("dB", "decibel", "decibels"):
        return _DB_PSEUDO
    if name in _LEVELS:
        raise UnitError(f"'{name}' is a logarithmic level and cannot be combined with other units in '{src}'",
                        fix=f"use '{name}' on its own, or a linear unit (e.g. 'W', 'V', 'Pa')")
    for p, pf, is_bin in _PREFIXES:
        if len(name) > len(p) and name.startswith(p):
            base = _UNITS.get(name[len(p):])
            if base is not None and base.prefixable and (base.binary or not is_bin):
                return replace(base, name=name, factor=base.factor * pf, offset=0.0)
    raise _unknown_unit(name, src or name)


@lru_cache(maxsize=1)
def _all_spellings() -> tuple[str, ...]:
    out = set(_UNITS) | set(_LEVELS) | set(_defs.COMPOUND_ALIASES) | set(_defs.QUALIFIED_ALIASES)
    for n, d in list(_UNITS.items()):
        if d.prefixable:
            for p, _, is_bin in _PREFIXES:
                if d.binary or not is_bin:
                    out.add(p + n)
    return tuple(sorted(out))


def _unknown_unit(name: str, src: str) -> UnitError:
    where = "" if src == name else f" in '{src}'"
    if name in _defs.AMBIGUOUS:
        return UnitError(f"unit '{name}'{where} is not accepted", fix=_defs.AMBIGUOUS[name])
    spell = _all_spellings()
    ci = [s for s in spell if s.lower() == name.lower()]
    sugg = ci or difflib.get_close_matches(name, spell, n=4, cutoff=0.75)
    fix = ("did you mean " + " or ".join(f"'{s}'" for s in sugg[:4]) + "? " if sugg else "") +         "Units are case-sensitive (mW = milliwatt, MW = megawatt, mm = millimetre)."
    return UnitError(f"unknown unit '{name}'{where}", fix=fix)


# ================================================================================================
# Bootstrap the unit table
# ================================================================================================
def _bootstrap() -> None:
    for row in _defs.UNITS:
        name, factor, base_expr, aliases, flags, src, loc = row
        fl = set(flags.split())
        if base_expr in _BASE_DIM_FOR:
            f, d = 1.0, _BASE_DIM_FOR[base_expr]
        elif base_expr == "1":
            f, d = 1.0, DIMENSIONLESS
        else:
            p = _Parser(_tokenize(base_expr, base_expr), base_expr, allow_numbers=True)
            f, d = p.parse()
        temp = "abs" if "abs" in fl else "neutral" if "neutral" in fl else "delta" if "delta" in fl else None
        offset = _defs.TEMPERATURE_OFFSETS.get(name, 0.0) if temp == "abs" else 0.0
        ud = UnitDef(name, factor * f, d, offset, temp, "p" in fl, "b" in fl, src, loc, name)
        for n in (name,) + tuple(aliases):
            if n in _UNITS:
                raise RuntimeError(f"duplicate unit spelling {n!r}")
            _UNITS[n] = ud
    for name, (aliases, ref_unit, ref_value, mult, src, loc) in _defs.LEVEL_UNITS.items():
        if ref_unit is None:
            ld = LevelDef(name, None, None, None, None, mult, src, loc)
        else:
            ru = parse_unit(ref_unit)
            ld = LevelDef(name, ref_unit, ref_value, ref_value * ru.factor, ru.dim, mult, src, loc)
        for n in (name,) + tuple(aliases):
            _LEVELS[n] = ld


# ================================================================================================
# Public parsing
# ================================================================================================
@lru_cache(maxsize=8192)
def parse_unit(text: str) -> Unit:
    """Parse a unit expression. Raises UnitError with a fix-it hint on failure."""
    if isinstance(text, Unit):
        return text
    if not isinstance(text, str):
        raise UnitError(f"unit must be a string, got {type(text).__name__}")
    t = _normalize(text)
    if t in ("", "1", "dimensionless", "-", "none", "unitless"):
        return Unit("1", 1.0, DIMENSIONLESS)
    notes: list[str] = []
    lv = _LEVELS.get(t)
    if lv is not None:
        return Unit(t, 1.0, DIMENSIONLESS, level=lv, components=(lv.name,))
    if t in _defs.QUALIFIED_ALIASES:
        plain, note = _defs.QUALIFIED_ALIASES[t]
        if note:
            notes.append(f"'{t}' read as '{plain}': {note}")
        t = plain
    if t in _defs.COMPOUND_ALIASES:
        notes.append(f"interpreted '{t}' as '{_defs.COMPOUND_ALIASES[t]}'")
        t = _defs.COMPOUND_ALIASES[t]
    p = _Parser(_tokenize(t, text), text)
    f, d = p.parse()
    comps = tuple(dict.fromkeys(p.components))
    is_single = p.names == 1 and not p.had_number and not p.had_exponent and p.single is not None
    if is_single and p.single.temp is not None:
        u = p.single
        return Unit(t, u.factor, u.dim, u.offset, u.temp, notes=tuple(notes), components=comps)
    if p.abs_temps:
        notes.append(f"{'/'.join(sorted(set(p.abs_temps)))} inside the compound unit '{t}' is a temperature "
                     "interval (1 degC = 1 K, 1 degF = 5/9 K)")
    if not math.isfinite(f) or f == 0:
        raise UnitError(f"unit '{text}' has a non-finite or zero scale factor")
    return Unit(t, f, d, notes=tuple(notes), components=comps)


def dims_of(unit: str) -> Dim:
    return parse_unit(unit).dim


_VALUE = re.compile(r"""^\s*
    (?P<num>[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)
    (?:\s*/\s*(?P<den>\d+(?:\.\d+)?)(?![\d.eE]))?
    \s*(?P<unit>.*?)\s*$""", re.VERBOSE | re.DOTALL)
_TERM_SPLIT = re.compile(r"(?<=[A-Za-z%$\)])\s*(?:\+\s*|\s+)(?=[-+]?(?:\d|\.\d))")


def parse_value(text: str) -> list[tuple[float, Unit | None]]:
    """Split a value string into (number, Unit) terms. Unit is None for a bare number.

    "12 mm" -> [(12, mm)], "5 ft 3 in" -> [(5, ft), (3, in)], "1/2 in" -> [(0.5, in)], "7" -> [(7, None)].
    """
    if not isinstance(text, str):
        raise UnitError(f"expected a string like '12 mm', got {type(text).__name__}")
    s = text.replace("\u2212", "-").strip()
    if s.startswith("$"):
        s = s[1:].strip() + " USD"
    if not s:
        raise UnitError("empty value", fix="give a value like '12 mm'")
    if "," in s:
        raise UnitError(f"cannot read {text!r}: commas are not allowed",
                        fix="drop thousands separators and use '.' for decimals, e.g. '1500.5 N'")
    pieces = _TERM_SPLIT.split(s)
    out: list[tuple[float, Unit | None]] = []
    for piece in pieces:
        m = _VALUE.match(piece)
        if not m:
            raise UnitError(f"cannot read {text!r} as '<number> <unit>'",
                            fix="write a single number followed by a unit, e.g. '12 mm', '3.5 kN', '45 degF'")
        num = float(m.group("num"))
        if m.group("den"):
            den = float(m.group("den"))
            if den == 0:
                raise UnitError(f"cannot read {text!r}: division by zero")
            num = num / den
        if not math.isfinite(num):
            raise UnitError(f"cannot read {text!r}: value is not finite")
        ut = m.group("unit")
        if ut and re.fullmatch(r"[\d\s./^*()+-]+", ut):
            raise UnitError(f"cannot read {text!r}: mixed numbers like '3 1/2' or expressions are not accepted",
                            fix="write one decimal number followed by a unit, e.g. '3.5 in'")
        if ut.startswith("/"):
            ut = "1" + ut
        out.append((num, parse_unit(ut) if ut else None))
    if len(out) > 1:
        if any(u is None for _, u in out):
            raise UnitError(f"cannot read {text!r}: every term of a multi-part value needs a unit",
                            fix="e.g. '5 ft 3 in' or '1 h 30 min'")
        for _, u in out:
            if u.level is not None or u.temp in ("abs",):
                raise UnitError(f"cannot read {text!r}: levels and absolute temperatures cannot be summed",
                                fix="give a single value")
        d0 = out[0][1].dim
        for _, u in out[1:]:
            if u.dim != d0:
                raise DimensionError(f"cannot read {text!r}: its parts have different dimensions "
                                     f"({d0.name()} vs {u.dim.name()})")
    return out


# ================================================================================================
# Conversion
# ================================================================================================
def to_si(value: float, unit: str | Unit, *, temperature: str = "absolute") -> float:
    """SI magnitude of `value` in `unit`. temperature='difference' ignores scale offsets (degC/degF)."""
    u = parse_unit(unit)
    if u.level is not None:
        if u.level.is_ratio:
            raise UnitError(f"'{u.text}' is a pure dB ratio and has no SI magnitude")
        return u.level.ref_si * 10.0 ** (value / u.level.mult)
    if u.temp == "abs" and temperature == "absolute":
        return value * u.factor + u.offset
    return value * u.factor


def from_si(si: float, unit: str | Unit, *, temperature: str = "absolute") -> float:
    """Value in `unit` of an SI magnitude (inverse of to_si)."""
    u = parse_unit(unit)
    if u.level is not None:
        if u.level.is_ratio:
            raise UnitError(f"'{u.text}' is a pure dB ratio and has no SI magnitude")
        if si <= 0:
            raise RangeError(f"a level in {u.text} is undefined for a non-positive quantity ({si:g})")
        return u.level.mult * math.log10(si / u.level.ref_si)
    if u.temp == "abs" and temperature == "absolute":
        return (si - u.offset) / u.factor
    return si / u.factor


def _mismatch_hint(got: Unit, want: Unit) -> str:
    g, w = got.dim, want.dim
    accel = LENGTH / (TIME ** 2)
    if g.without_angle() == w.without_angle() and g != w:
        return ("the dimensions differ only by an angle: angular quantities need an angle unit "
                "(rad, deg, rev, rpm). 1 Hz is one cycle per second; for that write 'rev/s'.")
    if w == MASS * LENGTH ** 2 / TIME ** 2 and g == MASS * LENGTH:
        return "servo / torque ratings like 'kg-cm' mean kgf*cm: write 'kgf*cm', 'N*m' or 'lbf*in'."
    if g * accel == w:
        return "a MASS unit was given where a FORCE is expected: use 'kgf' or 'lbf' (not 'kg' or 'lb')."
    if g == w * accel:
        return "a FORCE unit was given where a MASS is expected: use 'kg' or 'lb' (not 'kgf' or 'lbf')."
    if w == accel and g == MASS:
        return "'g' is the gram; for standard gravity write 'gn' (9.80665 m/s^2)."
    if w == TEMPERATURE and got.text in ("C", "F"):
        return "'C' is coulomb and 'F' is farad: write 'degC' or 'degF'."
    if w == MASS * LENGTH ** 2 / TIME ** 2 and g == MASS * LENGTH:
        return "servo / torque ratings like 'kg-cm' mean kgf*cm: write 'kgf*cm', 'N*m' or 'lbf*in'."
    if "mK" in got.text:
        return "'mK' is millikelvin: for per-metre-per-kelvin write 'W/(m*K)'."
    if w == LENGTH ** 3 and g == MASS:
        return "'oz' is an ounce of MASS: for volume write 'floz' (US fluid ounce)."
    return f"this input needs {_a(want.quantity)} unit such as '{want.text}'."


def _a(noun: str) -> str:
    return ("an " if noun[:1].lower() in "aeiou" else "a ") + noun


def _check_dims(got: Unit, want: Unit, name: str, given: str) -> None:
    if got.dim != want.dim:
        raise DimensionError(
            f"{name}: '{given}' is {_a(got.quantity)} ([{got.dim}]) but {_a(want.quantity)} ([{want.dim}]) "
            f"is expected (unit {want.text})", fix=_mismatch_hint(got, want), field=name)


def convert(value: float, from_unit: str | Unit, to_unit: str | Unit) -> float:
    """Convert a number between units. Absolute temperatures shift by the scale offsets; differences
    (delta_degC, delta_degF, delta_K) and compound units scale only."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise UnitError(f"convert() needs a number, got {type(value).__name__}")
    fu, tu = parse_unit(from_unit), parse_unit(to_unit)
    return _convert_term(float(value), fu, tu, "value", f"{fmt_number(value, 12)} {fu.text}", list(fu.notes)).value


@dataclass
class Converted:
    value: float                 # in the target unit
    given: str                   # what the caller passed, as text
    notes: list[str] = field(default_factory=list)
    si: float | None = None      # SI magnitude (None for pure dB ratios)
    bare: bool = False           # True if a bare number was taken in the target unit


def _bare(x: float, tu: Unit, policy: str, name: str, given: str) -> Converted:
    if not math.isfinite(x):
        raise InputError(f"{name}: value must be finite, got {given}", field=name)
    if tu.level is None and tu.dim.dimensionless:
        return Converted(x, given, [], x * tu.factor, bare=True)
    if policy == "declared":
        if tu.temp in ("abs", "neutral") and to_si(x, tu) < 0:
            raise RangeError(f"{name}: {x:g} {tu.text} is below absolute zero", field=name)
        si = None if (tu.level is not None and tu.level.is_ratio) else to_si(x, tu)
        return Converted(x, given, [f"{name}: no unit given, so {given} was taken as {x:g} {tu.text}"], si, True)
    example = f"'{x:g} {tu.text}'"
    raise InputError(f"{name}: {given} has no unit, but this input is {_a(tu.quantity)} (declared in {tu.text})",
                     fix=f"pass the value as a string with its unit, e.g. {example}; any {tu.quantity} unit "
                         f"is accepted and converted", field=name)


def convert_to(raw: Any, target: str | Unit, *, policy: str = "strict", name: str = "value") -> Converted:
    """Read a user value into `target` units.

    raw: number or string ("3.5 kN", "45 degF", "5 ft 3 in", "30 dBm", "12").
    policy: 'strict' (default) - a bare number for a dimensional target is REFUSED;
            'declared' - a bare number is taken in the target unit and a warning note is added.
    Dimensionless targets ('1', '%') always accept bare numbers (in the target unit).
    """
    if policy not in ("strict", "declared"):
        raise InputError(f"unknown units policy {policy!r}", fix="policy must be 'strict' (default) or 'declared'")
    tu = parse_unit(target)
    if isinstance(raw, bool):
        raise InputError(f"{name}: expected a quantity, got a boolean ({raw})", field=name)
    if isinstance(raw, (int, float)):
        return _bare(float(raw), tu, policy, name, repr(raw))
    if not isinstance(raw, str):
        raise InputError(f"{name}: expected a number or a string like '12 mm', got {type(raw).__name__}",
                         field=name)
    given = raw.strip()
    try:
        terms = parse_value(given)
    except UnitError as e:
        raise type(e)(f"{name}: {e.message}", fix=e.fix, field=name) from None
    if len(terms) == 1 and terms[0][1] is None:
        return _bare(terms[0][0], tu, policy, name, repr(given))
    notes: list[str] = []
    if len(terms) > 1:
        if tu.level is None:
            _check_dims(terms[0][1], tu, name, given)
        si = sum(n * u.factor for n, u in terms)
        for _, u in terms:
            notes.extend(u.notes)
        if tu.level is not None:
            return _level_from_linear(si, given, tu, name, notes)
        if tu.temp in ("abs",):
            raise InputError(f"{name}: a multi-part value cannot be an absolute temperature", field=name)
        return Converted(si / tu.factor, given, notes, si)
    num, gu = terms[0]
    notes.extend(gu.notes)
    return _convert_term(num, gu, tu, name, given, notes)


def _convert_term(num: float, gu: Unit, tu: Unit, name: str, given: str, notes: list[str]) -> Converted:
    if tu.level is not None or gu.level is not None:
        return _level_path(num, gu, tu, name, given, notes)
    _check_dims(gu, tu, name, given)
    if tu.dim == TEMPERATURE and (tu.temp is not None or gu.temp is not None):
        absolute = tu.temp in ("abs", "neutral")
        if absolute:
            if gu.temp == "delta":
                raise InputError(f"{name}: '{given}' is a temperature DIFFERENCE, but an absolute temperature is "
                                 "expected", fix="give an absolute temperature such as '25 degC', '77 degF' or "
                                                 "'298.15 K' (or convert the difference to a delta_ unit)",
                                 field=name)
            si = num * gu.factor + (gu.offset if gu.temp == "abs" else 0.0)
            if si < -1e-12:
                raise RangeError(f"{name}: '{given}' is below absolute zero", field=name,
                                 fix="check the sign and the temperature scale (degC, degF, K)")
            val = (si - (tu.offset if tu.temp == "abs" else 0.0)) / tu.factor
            return Converted(val, given, notes, si)
        if gu.temp == "abs":
            notes.append(f"{name}: '{given}' was read as a temperature DIFFERENCE of {fmt_number(num, 6)} "
                         f"{gu.text} (= {fmt_number(num * gu.factor, 6)} K), not as an absolute temperature")
        si = num * gu.factor
        return Converted(si / tu.factor, given, notes, si)
    si = num * gu.factor
    return Converted(si / tu.factor, given, notes, si)


def _level_from_linear(si: float, given: str, tu: Unit, name: str, notes: list[str]) -> Converted:
    lv = tu.level
    if si <= 0:
        raise RangeError(f"{name}: '{given}' is not positive, so it has no level in {tu.text}", field=name)
    val = lv.mult * math.log10(si / lv.ref_si)
    notes.append(f"{name}: '{given}' converted to {val:.6g} {tu.text}")
    return Converted(val, given, notes, si)


def _level_path(num: float, gu: Unit, tu: Unit, name: str, given: str, notes: list[str]) -> Converted:
    tl, gl = tu.level, gu.level
    if tl is not None and gl is not None:
        if tl.is_ratio:
            if gl.is_ratio:
                return Converted(num, given, notes, None)
            raise InputError(f"{name}: '{given}' is an absolute level ({gl.name}, re {gl.ref_value:g} {gl.ref_unit}) "
                             f"but this input is a ratio/gain in dB", field=name,
                             fix="give a gain or loss in dB, e.g. '3 dB'")
        if gl.is_ratio:
            notes.append(f"{name}: '{given}' was read as {num:g} {tl.name}")
            return Converted(num, given, notes, tl.ref_si * 10.0 ** (num / tl.mult))
        if gl.ref_dim != tl.ref_dim:
            raise DimensionError(f"{name}: '{given}' ({gl.name}) cannot be converted to {tl.name}", field=name,
                                 fix=f"give a value in {tl.name} or a linear value in {tl.ref_unit}")
        si = gl.ref_si * 10.0 ** (num / gl.mult)
        return Converted(tl.mult * math.log10(si / tl.ref_si), given, notes, si)
    if tl is not None:   # linear given, level wanted
        if tl.is_ratio:
            raise InputError(f"{name}: '{given}' is a linear value but this input is a ratio in dB", field=name,
                             fix="give the ratio in dB, e.g. '3 dB' (use a dB-conversion calculator for a "
                                 "linear ratio)")
        if gu.dim != tl.ref_dim:
            raise DimensionError(f"{name}: '{given}' is {_a(gu.quantity)} and cannot be expressed in {tl.name}",
                                 field=name, fix=f"give a value in {tl.name} or in {tl.ref_unit}")
        return _level_from_linear(num * gu.factor, given, tu, name, notes)
    # level given, linear wanted
    if gl.is_ratio:
        raise InputError(f"{name}: '{given}' is a dB ratio and cannot be converted to {tu.text}", field=name,
                         fix=f"give a value in {tu.text}, or an absolute level such as dBm/dBV/dBSPL")
    if gl.ref_dim != tu.dim:
        raise DimensionError(f"{name}: '{given}' ({gl.name}) cannot be converted to {tu.text}", field=name,
                             fix=f"this input needs {_a(tu.quantity)}")
    si = gl.ref_si * 10.0 ** (num / gl.mult)
    return Converted(si / tu.factor, given, notes, si)


# ================================================================================================
# Citations, listing, display
# ================================================================================================
def unit_citations(unit: str | Unit) -> list[dict[str, str]]:
    """Source of every conversion factor used by a unit expression."""
    u = parse_unit(unit)
    out, seen = [], set()
    names = list(u.components)
    for n in names:
        d = _UNITS.get(n)
        if d is None and n in _LEVELS:
            lv = _LEVELS[n]
            src, loc, label = lv.source, lv.locator, lv.name
        elif d is None and n == "dB":
            src, loc, label = _DB_PSEUDO.source, _DB_PSEUDO.locator, "dB"
        elif d is None:
            continue
        else:
            src, loc, label = d.source, d.locator, d.canonical
        key = (label, src)
        if key in seen:
            continue
        seen.add(key)
        s = _defs.SOURCES[src]
        out.append({"unit": label, "source": s["citation"], "locator": loc, "url": s.get("url", "")})
    return out


def known_units() -> list[dict[str, Any]]:
    """One row per defined unit (canonical names only), for documentation / the API."""
    rows, seen = [], set()
    for n, d in _UNITS.items():
        if d.canonical in seen:
            continue
        seen.add(d.canonical)
        aliases = sorted(k for k, v in _UNITS.items() if v is d and k != d.canonical)
        rows.append({"unit": d.canonical, "aliases": aliases, "quantity": d.dim.name(),
                     "si_factor": d.factor, "si_unit": si_unit_text(d.dim), "prefixable": d.prefixable,
                     "source": _defs.SOURCES[d.source]["citation"], "locator": d.locator})
    for n, lv in _LEVELS.items():
        if n != lv.name:
            continue
        rows.append({"unit": lv.name, "aliases": sorted(k for k, v in _LEVELS.items() if v is lv and k != n),
                     "quantity": "logarithmic level", "reference": None if lv.is_ratio else f"{lv.ref_value:g} {lv.ref_unit}",
                     "source": _defs.SOURCES[lv.source]["citation"], "locator": lv.locator})
    return rows


_SI_NAMED: dict[Dim, str] = {}


def si_unit_text(dim: Dim) -> str:
    """Named SI unit for a dimension where one exists (N, Pa, J, W, V, ohm ...), else base units."""
    if not _SI_NAMED:
        for n in ("N", "Pa", "J", "W", "C", "V", "ohm", "S", "F", "H", "Wb", "T", "Hz"):
            _SI_NAMED.setdefault(_UNITS[n].dim, n)
    return _SI_NAMED.get(dim, str(dim))


def fmt_number(x: float, sig: int = 5) -> str:
    if isinstance(x, bool):
        return str(x).lower()
    if x == 0:
        return "0"
    if not math.isfinite(x):
        return str(x)
    r = float(f"{x:.{sig}g}")                      # rounded to `sig` significant figures
    if 1e-4 <= abs(r) < 10.0 ** sig:              # plain notation when no digits would be faked
        dec = max(0, sig - 1 - math.floor(math.log10(abs(r))))
        s = f"{r:.{dec}f}"
        if "." in s:
            s = s.rstrip("0").rstrip(".")
        return s
    mant, exp = f"{x:.{sig - 1}e}".split("e")
    if "." in mant:
        mant = mant.rstrip("0").rstrip(".")
    return f"{mant}e{int(exp)}"


def fmt_quantity(x: float, unit: str, sig: int = 5) -> str:
    if unit in ("", "1"):
        return fmt_number(x, sig)
    return f"{fmt_number(x, sig)} {unit}"


# ================================================================================================
# Quantity
# ================================================================================================
def _as_q(x: Any) -> "Quantity":
    if isinstance(x, Quantity):
        return x
    if isinstance(x, bool):
        raise TypeError("booleans are not quantities")
    if isinstance(x, (int, float, Fraction)):
        return Quantity(float(x), DIMENSIONLESS)
    if isinstance(x, str):
        return Quantity.parse(x)
    raise TypeError(f"cannot use {type(x).__name__} as a quantity")


class Quantity:
    """An SI magnitude with a dimension. Arithmetic refuses dimension mismatches.

    Absolute temperatures are stored in kelvin, so Quantity('25 degC') - Quantity('20 degC') == 5 K.
    """

    __slots__ = ("si", "dim")

    def __init__(self, si: float, dim: Dim = DIMENSIONLESS):
        object.__setattr__(self, "si", float(si))
        object.__setattr__(self, "dim", dim)

    def __setattr__(self, k, v):
        raise AttributeError("Quantity is immutable")

    @classmethod
    def of(cls, value: float, unit: str, *, temperature: str = "absolute") -> "Quantity":
        u = parse_unit(unit)
        if u.level is not None:
            if u.level.is_ratio:
                raise UnitError("a pure dB ratio is not a Quantity; use the dB value directly")
            return cls(to_si(value, u), u.level.ref_dim)
        return cls(to_si(value, u, temperature=temperature), u.dim)

    @classmethod
    def parse(cls, text: str, *, temperature: str = "absolute") -> "Quantity":
        terms = parse_value(text)
        if len(terms) == 1:
            num, u = terms[0]
            if u is None:
                return cls(num, DIMENSIONLESS)
            return cls.of(num, u, temperature=temperature)
        return cls(sum(n * u.factor for n, u in terms), terms[0][1].dim)

    def to(self, unit: str, *, temperature: str = "absolute") -> float:
        u = parse_unit(unit)
        want = u.level.ref_dim if (u.level is not None and not u.level.is_ratio) else u.dim
        if want != self.dim:
            raise DimensionError(f"cannot express {self} ({self.dim.name()}) in '{u.text}' ({u.quantity})",
                                 fix=_mismatch_hint(Unit(str(self.dim), 1.0, self.dim), u))
        return from_si(self.si, u, temperature=temperature)

    def compatible(self, unit: str) -> bool:
        try:
            return parse_unit(unit).dim == self.dim
        except UnitError:
            return False

    def _same(self, other: "Quantity", op: str) -> None:
        if self.dim != other.dim:
            raise DimensionError(f"cannot {op} {self} ({self.dim.name()}) and {other} ({other.dim.name()})",
                                 fix="both sides must have the same dimension; check the units")

    def __add__(self, other):
        o = _as_q(other)
        self._same(o, "add")
        return Quantity(self.si + o.si, self.dim)

    def __radd__(self, other):
        return _as_q(other).__add__(self)

    def __sub__(self, other):
        o = _as_q(other)
        self._same(o, "subtract")
        return Quantity(self.si - o.si, self.dim)

    def __rsub__(self, other):
        return _as_q(other).__sub__(self)

    def __mul__(self, other):
        o = _as_q(other)
        return Quantity(self.si * o.si, self.dim * o.dim)

    __rmul__ = __mul__

    def __truediv__(self, other):
        o = _as_q(other)
        if o.si == 0:
            raise ZeroDivisionError("division by a zero quantity")
        return Quantity(self.si / o.si, self.dim / o.dim)

    def __rtruediv__(self, other):
        return _as_q(other).__truediv__(self)

    def __pow__(self, p):
        if isinstance(p, Quantity):
            if not p.dim.dimensionless:
                raise DimensionError("an exponent must be dimensionless")
            p = p.si
        if self.dim.dimensionless:
            return Quantity(self.si ** p, self.dim)
        fp = Fraction(p).limit_denominator(1000) if not isinstance(p, Fraction) else p
        if abs(float(fp) - float(p)) > 1e-12:
            raise DimensionError(f"cannot raise a dimensional quantity to the irrational power {p!r}")
        return Quantity(self.si ** float(fp), self.dim ** fp)

    def sqrt(self) -> "Quantity":
        return self ** Fraction(1, 2)

    def __neg__(self):
        return Quantity(-self.si, self.dim)

    def __pos__(self):
        return self

    def __abs__(self):
        return Quantity(abs(self.si), self.dim)

    def _cmp(self, other, op):
        o = _as_q(other)
        self._same(o, "compare")
        return op(self.si, o.si)

    def __lt__(self, other):
        return self._cmp(other, lambda a, b: a < b)

    def __le__(self, other):
        return self._cmp(other, lambda a, b: a <= b)

    def __gt__(self, other):
        return self._cmp(other, lambda a, b: a > b)

    def __ge__(self, other):
        return self._cmp(other, lambda a, b: a >= b)

    def __eq__(self, other):
        try:
            o = _as_q(other)
        except (TypeError, UnitError):
            return NotImplemented
        return self.dim == o.dim and self.si == o.si

    def __hash__(self):
        return hash((self.si, self.dim))

    def __float__(self):
        if not self.dim.dimensionless:
            raise DimensionError(f"{self} is not dimensionless; use .to(unit) to get a number")
        return self.si

    def __repr__(self):
        return f"Quantity({self.si!r}, {self.dim!r})"

    def __str__(self):
        return fmt_quantity(self.si, si_unit_text(self.dim), 6)


_bootstrap()
