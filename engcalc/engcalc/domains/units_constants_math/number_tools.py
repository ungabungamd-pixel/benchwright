"""Number helpers that small models get wrong: rounding (significant figures / increments, with an explicit
tie rule), percentages, proportions, number bases / two's complement, fractions (inch fractions) and ISO 3
preferred numbers."""
from __future__ import annotations

import math
from decimal import ROUND_CEILING, ROUND_DOWN, ROUND_FLOOR, ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal, localcontext
from fractions import Fraction

from engcalc.core import (Constraint, Golden, Input, InputError, Output, RangeError, calculator, cite, get_table)

from ._refs import C_IEEE754, C_ISO3, C_KNUTH_RADIX, C_NIST811_PCT, C_NIST811_ROUND, KNUTH2

ISO80000_1 = "ISO 80000-1:2009, Quantities and units - Part 1: General"
C_ISO80000_1_ROUND = cite(ISO80000_1, "Annex B (rounding of numbers: rule A - to the even multiple on a tie; rule B "
                                      "- to the larger multiple)")
_MODES = {"half_even": ROUND_HALF_EVEN, "half_away_from_zero": ROUND_HALF_UP, "up": ROUND_CEILING,
          "down": ROUND_FLOOR, "toward_zero": ROUND_DOWN}


def _dec(x: float) -> Decimal:
    return Decimal(repr(float(x)))


@calculator(
    id="round_value",
    title="Round a number to significant figures or to a multiple (increment), with a stated tie rule",
    description="Rounds a value to n significant figures, or to the nearest / next-higher / next-lower multiple of "
                "an increment (e.g. layer height 0.2 mm, 0.5 mm grid, 5 N steps). Works on the decimal value as "
                "written, so 2.675 to 0.01 rounds to 2.68 (not 2.67 as binary floats would).",
    inputs=[Input("value", "1", "number to round (plain number in any unit)"),
            Input("significant_figures", "1", "number of significant figures", optional=True, integer=True, min=1,
                  max=17, aliases=("sig_figs", "sf")),
            Input("increment", "1", "round to a multiple of this (same unit as value), e.g. 0.2", optional=True, gt=0,
                  aliases=("multiple", "step")),
            Input("mode", "text", "rounding rule", default="half_away_from_zero",
                  default_note="the everyday rule (ISO 80000-1 Annex B rule B for ties: away from zero)",
                  choices={"half_away_from_zero": "nearest; ties away from zero (2.5 -> 3, -2.5 -> -3)",
                           "half_even": "nearest; ties to even (2.5 -> 2, 3.5 -> 4; IEEE 754 default, ISO rule A)",
                           "up": "toward +infinity (ceiling)", "down": "toward -infinity (floor)",
                           "toward_zero": "truncate"})],
    outputs=[Output("rounded", "1", "rounded value", sig=15),
             Output("rounded_text", "text", "rounded value written with its significant digits"),
             Output("change", "1", "rounded - value", sig=6)],
    formula=["significant figures: q = 10^(floor(log10|x|) - n + 1); rounded = round(x / q) * q",
             "increment: rounded = round(x / increment) * increment",
             "computed in decimal arithmetic on the shortest decimal representation of the input"],
    assumptions=["the input is the decimal number as written (e.g. 2.675 is exactly 2.675)"],
    citations=[C_ISO80000_1_ROUND, C_NIST811_ROUND, C_IEEE754],
    confidence="high",
    constraints=[Constraint.exactly(1, ["significant_figures", "increment"])],
    tags=["round", "rounding", "significant figures", "sig figs", "decimal places", "nearest multiple",
          "round up", "round down", "ceil", "floor", "layer height", "grid"],
    golden=[
        Golden({"value": 123456, "significant_figures": 3}, {"rounded": 123000.0},
               source="hand: 123456 -> 3 s.f. -> 1.23e5 = 123000", kind="hand"),
        Golden({"value": 0.0012345, "significant_figures": 3}, {"rounded": 0.00123, "rounded_text": "0.00123"},
               source="hand: 0.0012345 -> 3 s.f. = 0.00123 (4th digit 4 < 5)", kind="hand"),
        Golden({"value": 2.37, "increment": 0.2}, {"rounded": 2.4}, rel_tol=1e-12,
               source="hand: 2.37/0.2 = 11.85 -> 12; 12*0.2 = 2.4", kind="hand"),
        Golden({"value": 2.5, "increment": 1, "mode": "half_even"}, {"rounded": 2.0},
               source="ISO 80000-1 Annex B rule A / IEEE 754 roundTiesToEven: 2.5 = 2", kind="standard"),
        Golden({"value": -2.5, "increment": 1}, {"rounded": -3.0},
               source="hand: tie rounded away from zero: -2.5 = -3", kind="hand"),
        Golden({"value": 2.01, "increment": 0.2, "mode": "up"}, {"rounded": 2.2}, rel_tol=1e-12,
               source="hand: 2.01/0.2 = 10.05 -> ceiling 11; 11*0.2 = 2.2", kind="hand"),
        Golden({"value": 2.675, "increment": 0.01}, {"rounded": 2.68}, rel_tol=1e-12,
               source="hand: decimal 2.675 = 267.5 hundredths -> tie away from zero -> 268 = 2.68", kind="hand"),
    ],
)
def round_value(value, significant_figures, increment, mode):
    rm = _MODES[mode]
    x = _dec(value)
    with localcontext() as ctx:
        ctx.prec = 60
        if significant_figures is not None:
            if value == 0:
                return {"rounded": 0.0, "rounded_text": "0", "change": 0.0}
            e = x.adjusted()
            q = Decimal(1).scaleb(e - significant_figures + 1)
            r = x.quantize(q, rounding=rm)
            if r.adjusted() > e:      # carried into the next decade (e.g. 9.99 -> 10.0)
                q = Decimal(1).scaleb(r.adjusted() - significant_figures + 1)
                r = r.quantize(q, rounding=rm)
            exp = int(q.as_tuple().exponent)
            text = f"{r:f}" if -15 <= exp <= 15 else f"{r:E}"
        else:
            if abs(value) / increment > 1e15:
                raise RangeError(f"value / increment = {abs(value) / increment:.3g} is beyond double precision "
                                 "(> 1e15 steps): rounding to this increment is meaningless",
                                 fix="use a larger increment, or significant_figures instead")
            inc = _dec(increment)
            n = (x / inc).quantize(Decimal(1), rounding=rm)
            r = n * inc
            text = f"{r.normalize():f}"
    rf = float(r)
    return {"rounded": rf, "rounded_text": text, "change": rf - value}


@calculator(
    id="percent_change",
    title="Percent change, ratio and percent difference between two values",
    description="Change from an initial to a final value: absolute change, percent change (relative to the "
                "initial value), ratio final/initial and the symmetric percent difference (relative to the mean).",
    inputs=[Input("initial", "1", "initial / reference value (any unit, same as final)", aliases=("old", "reference")),
            Input("final", "1", "final / new value", aliases=("new",))],
    outputs=[Output("change", "1", "final - initial"),
             Output("percent_change", "%", "(final - initial) / |initial| * 100"),
             Output("ratio", "1", "final / initial"),
             Output("percent_difference", "%", "|final - initial| / mean(|final|, |initial|) * 100")],
    formula=["change = final - initial", "percent change = change / |initial| * 100 %",
             "ratio = final / initial", "percent difference = |change| / ((|initial| + |final|)/2) * 100 %"],
    assumptions=["both values in the same unit"],
    citations=[C_NIST811_PCT],
    confidence="high",
    tags=["percent change", "percentage increase", "percentage decrease", "ratio", "percent difference",
          "relative change", "growth"],
    golden=[
        Golden({"initial": 80, "final": 100},
               {"change": 20.0, "percent_change": 25.0, "ratio": 1.25, "percent_difference": 22.2222222},
               rel_tol=1e-8, source="hand: 20/80 = 25 %; 100/80 = 1.25; 20/90 = 22.2222 %", kind="hand"),
        Golden({"initial": 50, "final": 35}, {"percent_change": -30.0, "ratio": 0.7},
               rel_tol=1e-12, source="hand: (35 - 50)/50 = -0.30 = -30 %", kind="hand"),
        Golden({"initial": 0, "final": 5}, raises="RangeError", source="percent change from zero is undefined",
               kind="hand"),
    ],
)
def percent_change(initial, final):
    if initial == 0:
        raise RangeError("percent change from an initial value of 0 is undefined",
                         fix="use the absolute change, or a non-zero reference value")
    ch = final - initial
    mean = (abs(initial) + abs(final)) / 2.0
    return {"change": ch, "percent_change": ch / abs(initial) * 100.0, "ratio": final / initial,
            "percent_difference": abs(ch) / mean * 100.0}


@calculator(
    id="percentage_part_whole",
    title="Percentage: part = percent x whole (give any two, get the third)",
    description="Solves part = percent/100 * whole for the missing one: '15 % of 240', 'what percent of 240 is 36', "
                "'36 is 15 % of what'. Give exactly two of part, whole, percent.",
    inputs=[Input("part", "1", "the part (same unit as whole)", optional=True),
            Input("whole", "1", "the whole / base value", optional=True),
            Input("percent", "%", "percentage (bare number = percent, e.g. 15)", optional=True, aliases=("pct",))],
    outputs=[Output("part", "1", "part"), Output("whole", "1", "whole"), Output("percent", "%", "percentage"),
             Output("remainder", "1", "whole - part")],
    formula=["part = percent / 100 * whole"],
    assumptions=["part and whole in the same unit"],
    citations=[C_NIST811_PCT],
    confidence="high",
    constraints=[Constraint.exactly(2, ["part", "whole", "percent"])],
    tags=["percent", "percentage", "percent of", "what percent", "fraction", "proportion", "share"],
    golden=[
        Golden({"whole": 240, "percent": 15}, {"part": 36.0, "remainder": 204.0}, rel_tol=1e-12,
               source="hand: 0.15*240 = 36", kind="hand"),
        Golden({"part": 36, "whole": 240}, {"percent": 15.0}, rel_tol=1e-12, source="hand: 36/240 = 0.15 = 15 %",
               kind="hand"),
        Golden({"part": 36, "percent": "15 %"}, {"whole": 240.0}, rel_tol=1e-12, source="hand: 36/0.15 = 240",
               kind="hand"),
    ],
)
def percentage_part_whole(part, whole, percent):
    if part is None:
        part = percent / 100.0 * whole
    elif whole is None:
        if percent == 0:
            raise RangeError("percent = 0 cannot give a whole", fix="give a non-zero percentage")
        whole = part / (percent / 100.0)
    else:
        if whole == 0:
            raise RangeError("whole = 0: the percentage is undefined", fix="give a non-zero whole")
        percent = part / whole * 100.0
    return {"part": part, "whole": whole, "percent": percent, "remainder": whole - part}


@calculator(
    id="proportion_solve",
    title="Proportion / rule of three: a / b = c / d, solve for the missing value",
    description="Solves the proportion a/b = c/d for whichever term is missing (scaling recipes, drawings, gear "
                "or pulley ratios, unit prices). Give exactly three of a, b, c, d.",
    inputs=[Input("a", "1", "first ratio numerator", optional=True),
            Input("b", "1", "first ratio denominator", optional=True),
            Input("c", "1", "second ratio numerator", optional=True),
            Input("d", "1", "second ratio denominator", optional=True)],
    outputs=[Output("a", "1", "a"), Output("b", "1", "b"), Output("c", "1", "c"), Output("d", "1", "d"),
             Output("ratio", "1", "a / b = c / d")],
    formula=["a / b = c / d  =>  a = b c / d, b = a d / c, c = a d / b, d = b c / a"],
    assumptions=["a, b in consistent units; c, d in consistent units"],
    citations=[cite("D. Zwillinger (ed.), CRC Standard Mathematical Tables and Formulae, 31st ed., Chapman & "
                    "Hall/CRC (2003)", "Ch. 2 (Algebra: proportions)")],
    confidence="high",
    constraints=[Constraint.exactly(3, ["a", "b", "c", "d"])],
    tags=["proportion", "rule of three", "ratio", "scale", "scaling", "cross multiply"],
    golden=[
        Golden({"a": 3, "b": 4, "c": 9}, {"d": 12.0, "ratio": 0.75}, rel_tol=1e-12, source="hand: d = 4*9/3 = 12",
               kind="hand"),
        Golden({"b": 250, "c": 2.5, "d": 100}, {"a": 6.25}, rel_tol=1e-12, source="hand: a = 250*2.5/100 = 6.25",
               kind="hand"),
    ],
)
def proportion_solve(a, b, c, d):
    if a is None:
        a = b * c / d
    elif b is None:
        b = a * d / c
    elif c is None:
        c = a * d / b
    else:
        d = b * c / a
    if b == 0 or d == 0:
        raise RangeError("a denominator is zero", fix="b and d must be non-zero")
    return {"a": a, "b": b, "c": c, "d": d, "ratio": a / b}


_DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"


def _parse_int(text: str, base: int | None) -> int:
    s = text.strip().replace("_", "").replace(" ", "")
    neg = s.startswith("-")
    if s[:1] in "+-":
        s = s[1:]
    low = s.lower()
    b = base
    if b is None:
        if low.startswith("0x"):
            b, s = 16, s[2:]
        elif low.startswith("0b"):
            b, s = 2, s[2:]
        elif low.startswith("0o"):
            b, s = 8, s[2:]
        else:
            b = 10
    elif (b == 16 and low.startswith("0x")) or (b == 2 and low.startswith("0b")) or (b == 8 and low.startswith("0o")):
        s = s[2:]
    if not s or len(s) > 200:
        raise InputError(f"cannot read {text!r} as an integer", fix="e.g. '255', '0xFF', '0b1010', '-12'")
    try:
        v = int(s, b)
    except ValueError:
        raise InputError(f"cannot read {text!r} as a base-{b} integer",
                         fix=f"use only the digits {_DIGITS[:b]!r} (or a 0x / 0b / 0o prefix)") from None
    return -v if neg else v


@calculator(
    id="number_base_conversion",
    title="Integer base conversion: decimal, hex, binary, octal, two's complement",
    description="Converts an integer between bases 2-36 (prefixes 0x, 0b, 0o understood) and, for a given bit "
                "width, shows the two's-complement bit pattern and its signed / unsigned readings (registers, "
                "masks, sensor raw values).",
    inputs=[Input("value", "text", "integer as text: '255', '0xFF', '0b1010', '-12', 'ff' with from_base 16",
                  aliases=("number",)),
            Input("from_base", "1", "base of the text when it has no prefix", optional=True, integer=True, min=2,
                  max=36, aliases=("base",)),
            Input("bits", "1", "register / word width for two's complement (e.g. 8, 16, 32)", optional=True,
                  integer=True, min=1, max=128, aliases=("width",))],
    outputs=[Output("decimal", "text", "value in decimal"), Output("hexadecimal", "text", "value in hex (0x...)"),
             Output("binary", "text", "value in binary (0b...)"), Output("octal", "text", "value in octal (0o...)"),
             Output("bits_needed", "1", "bits needed for the magnitude (unsigned)", integer=True),
             Output("twos_complement_hex", "text", "two's-complement pattern in hex for the given width"),
             Output("twos_complement_binary", "text", "two's-complement pattern in binary for the given width"),
             Output("unsigned_reading", "text", "the bit pattern read as an unsigned integer"),
             Output("signed_reading", "text", "the bit pattern read as a signed two's-complement integer")],
    formula=["positional notation: v = sum(d_i * base^i)",
             "two's complement (n bits): pattern = v mod 2^n; signed reading = pattern - 2^n if pattern >= 2^(n-1)"],
    assumptions=["integers only (no fractional digits)", "two's-complement range for n bits: -2^(n-1) .. 2^n - 1"],
    citations=[C_KNUTH_RADIX],
    confidence="high",
    tags=["hex", "hexadecimal", "binary", "octal", "decimal", "base conversion", "radix", "two's complement",
          "register", "bitmask", "embedded", "signed", "unsigned"],
    golden=[
        Golden({"value": "0xFF"}, {"decimal": "255", "binary": "0b11111111", "octal": "0o377", "bits_needed": 8},
               source="hand: 0xFF = 15*16 + 15 = 255 = 0b11111111 = 3*64 + 7*8 + 7 = 0o377", kind="hand"),
        Golden({"value": "-1", "bits": 8}, {"twos_complement_hex": "0xFF", "unsigned_reading": "255",
                                           "signed_reading": "-1"},
               source="hand: -1 mod 2^8 = 255 = 0xFF", kind="hand"),
        Golden({"value": "200", "bits": 8}, {"signed_reading": "-56", "twos_complement_binary": "0b11001000"},
               source="hand: 200 >= 128 so signed = 200 - 256 = -56; 200 = 128+64+8 = 0b11001000", kind="hand"),
        Golden({"value": "z1", "from_base": 36}, {"decimal": "1261"},
               source="hand: z1 (base 36) = 35*36 + 1 = 1261", kind="hand"),
        Golden({"value": "300", "bits": 8}, raises="RangeError", source="300 does not fit in 8 bits", kind="hand"),
    ],
)
def number_base_conversion(value, from_base, bits):
    v = _parse_int(value, from_base)
    sign = "-" if v < 0 else ""
    m = abs(v)
    out = {"decimal": str(v), "hexadecimal": f"{sign}0x{m:X}", "binary": f"{sign}0b{m:b}",
           "octal": f"{sign}0o{m:o}", "bits_needed": max(1, m.bit_length())}
    if bits is not None:
        lo, hi = -(1 << (bits - 1)), (1 << bits) - 1
        if not lo <= v <= hi:
            raise RangeError(f"{v} does not fit in {bits} bits (two's-complement range {lo} .. {hi})",
                             fix="use a wider word (more bits)")
        pat = v % (1 << bits)
        signed = pat - (1 << bits) if pat >= (1 << (bits - 1)) else pat
        hex_digits = (bits + 3) // 4
        out.update({"twos_complement_hex": f"0x{pat:0{hex_digits}X}", "twos_complement_binary": f"0b{pat:0{bits}b}",
                    "unsigned_reading": str(pat), "signed_reading": str(signed)})
    else:
        out.update({"twos_complement_hex": "n/a (give bits)", "twos_complement_binary": "n/a (give bits)",
                    "unsigned_reading": str(v) if v >= 0 else "n/a (negative)", "signed_reading": str(v)})
    return out


@calculator(
    id="fraction_approximation",
    title="Best fraction for a decimal (inch fractions 1/64, or any max denominator)",
    description="Closest fraction to a decimal number: binary inch fractions (denominator 2, 4, 8, 16, 32, 64 ...) "
                "for drills, stock and tape measures, or the best rational approximation with denominator up to a "
                "limit. Also writes mixed numbers such as 1 3/8.",
    inputs=[Input("value", "1", "decimal number (e.g. inches)"),
            Input("max_denominator", "1", "largest allowed denominator", integer=True, default=64,
                  default_note="1/64 is the usual finest inch fraction", min=1, max=1000000),
            Input("binary_only", "bool", "only power-of-two denominators (inch fractions)", default=True,
                  default_note="inch-fraction use is the common case")],
    outputs=[Output("numerator", "1", "numerator (improper fraction)", integer=True),
             Output("denominator", "1", "denominator", integer=True),
             Output("fraction", "text", "fraction as text, mixed number when |value| >= 1 (e.g. 1 3/8)"),
             Output("fraction_value", "1", "decimal value of the fraction", sig=10),
             Output("error", "1", "fraction_value - value", sig=6)],
    formula=["binary: n = round(x * 2^k) / 2^k with the largest 2^k <= max_denominator, then reduced",
             "general: best rational approximation by continued fractions with q <= max_denominator"],
    assumptions=["ties in binary rounding go to the even numerator"],
    citations=[cite(KNUTH2, "Sec. 4.5.3 (continued fractions and best rational approximations)"), C_KNUTH_RADIX],
    confidence="high",
    tags=["fraction", "inch fraction", "decimal to fraction", "1/64", "mixed number", "rational approximation",
          "drill size", "imperial"],
    golden=[
        Golden({"value": 0.375}, {"numerator": 3, "denominator": 8, "fraction": "3/8"},
               source="hand: 0.375*64 = 24 -> 24/64 = 3/8", kind="hand"),
        Golden({"value": 1.3}, {"fraction": "1 19/64", "error": -0.003125}, rel_tol=1e-9,
               source="hand: 1.3*64 = 83.2 -> 83/64 = 1 19/64 = 1.296875, error -0.003125", kind="hand"),
        Golden({"value": 3.14159265, "max_denominator": 7, "binary_only": False},
               {"numerator": 22, "denominator": 7}, source="hand: best approximation with q <= 7 is 22/7 = 3.142857",
               kind="hand"),
        Golden({"value": 3.14159265, "max_denominator": 200, "binary_only": False},
               {"numerator": 355, "denominator": 113}, source="hand: 355/113 = 3.14159292 (Zu Chongzhi's ratio)",
               kind="hand"),
    ],
)
def fraction_approximation(value, max_denominator, binary_only):
    if binary_only:
        den = 1 << int(math.floor(math.log2(max_denominator)))
        num = round(value * den)
        fr = Fraction(num, den)
    else:
        fr = Fraction(repr(float(value))).limit_denominator(max_denominator)
    n, d = fr.numerator, fr.denominator
    whole, rem = divmod(abs(n), d)
    sgn = "-" if n < 0 else ""
    if rem == 0:
        text = f"{sgn}{whole}"
    elif whole == 0:
        text = f"{sgn}{rem}/{d}"
    else:
        text = f"{sgn}{whole} {rem}/{d}"
    fv = n / d
    return {"numerator": n, "denominator": d, "fraction": text, "fraction_value": fv, "error": fv - value}


@calculator(
    id="preferred_number",
    title="Nearest ISO 3 preferred number (Renard series R5, R10, R20, R40)",
    description="Nearest, next-lower and next-higher preferred number of a Renard series for a calculated size or "
                "rating (plate thickness, shaft size, tank volume, speed steps), in any decade.",
    inputs=[Input("value", "1", "calculated value (any unit, > 0)", gt=0),
            Input("series", "text", "Renard series", table="units_constants_math.iso3_preferred_numbers",
                  default="R10", default_note="R10 (25 % steps) is the usual general-purpose series")],
    outputs=[Output("nearest", "1", "nearest preferred number (geometric distance)", sig=6),
             Output("lower", "1", "next preferred number at or below the value", sig=6),
             Output("upper", "1", "next preferred number at or above the value", sig=6),
             Output("nearest_error", "%", "(nearest - value) / value * 100", sig=4)],
    formula=["value = m * 10^k with 1 <= m < 10; pick neighbours of m in the series; nearest by |ln(p/m)|"],
    assumptions=["basic series values 1.00 .. 9.xx of ISO 3 Table 1, repeated every decade"],
    citations=[C_ISO3],
    confidence="medium",
    tags=["preferred numbers", "Renard", "R10", "R20", "R40", "standard sizes", "ISO 3", "series"],
    golden=[
        Golden({"value": 3.3, "series": "R10"}, {"nearest": 3.15, "lower": 3.15, "upper": 4.0}, rel_tol=1e-12,
               source="ISO 3 Table 1, R10: ... 3.15, 4.00 ...; ln(3.3/3.15) = 0.047 < ln(4/3.3) = 0.19", kind="standard"),
        Golden({"value": 47, "series": "R20"}, {"nearest": 45.0, "lower": 45.0, "upper": 50.0}, rel_tol=1e-12,
               source="ISO 3 Table 1, R20: ... 4.50, 5.00 ...; ln(47/45) = 0.043 < ln(50/47) = 0.062", kind="standard"),
        Golden({"value": 0.007, "series": "R5"}, {"nearest": 0.0063, "upper": 0.01}, rel_tol=1e-9,
               source="ISO 3 Table 1, R5: 6.30, (10.0); 7e-3 between 6.3e-3 and 1e-2, nearer 6.3e-3", kind="standard"),
    ],
)
def preferred_number(value, series):
    vals = [float(x) for x in get_table("units_constants_math.iso3_preferred_numbers")
            .row({"series": series})["values"].split()]
    k = math.floor(math.log10(value))
    m = value / 10.0 ** k
    if m >= 10.0:            # float edge
        k, m = k + 1, m / 10.0
    seq = vals + [10.0]
    lower = max(x for x in seq if x <= m * (1 + 1e-12))
    upper = min(x for x in seq if x >= m * (1 - 1e-12))
    near = lower if abs(math.log(m / lower)) <= abs(math.log(upper / m)) else upper
    sc = 10.0 ** k
    return {"nearest": near * sc, "lower": lower * sc, "upper": upper * sc,
            "nearest_error": (near * sc - value) / value * 100.0}
