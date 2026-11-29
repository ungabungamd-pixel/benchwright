"""Units and dimensional analysis. Expected values are exact definitions from NIST SP 811 (2008) App. B.8/B.9
and the SI Brochure 9th ed. (2019), written as the defining arithmetic so they are hand-checkable."""
from __future__ import annotations

import math
import unittest
from fractions import Fraction

from engcalc.core import (DimensionError, InputError, Quantity, RangeError, UnitError, convert, convert_to,
                          parse_unit, parse_value, unit_citations)
from engcalc.core import unitdefs
from engcalc.core.dims import Dim
from engcalc.core.units import known_units

LBF = 0.45359237 * 9.80665          # NIST SP 811: lb (exact) x g_n (exact)
IN = 0.0254
MICRO = chr(0xB5)
GREEK_MU = chr(0x3BC)
DEG = chr(0xB0)
SUP2 = chr(0xB2)
OHM = chr(0x3A9)
DOT = chr(0xB7)


def close(a, b, rel=1e-12):
    return math.isclose(a, b, rel_tol=rel, abs_tol=1e-300)


class ExactConversions(unittest.TestCase):
    """NIST SP 811 (2008) App. B.8 exact factors."""

    CASES = [
        (1, "in", "mm", 25.4), (1, "ft", "m", 0.3048), (1, "yd", "m", 0.9144), (1, "mi", "m", 1609.344),
        (1, "nmi", "m", 1852.0), (1, "mil", "um", 25.4), (1, "lb", "kg", 0.45359237), (16, "oz", "lb", 1.0),
        (1, "lbf", "N", LBF), (1, "kgf", "N", 9.80665), (1, "kip", "lbf", 1000.0),
        (1, "psi", "Pa", LBF / IN ** 2), (1, "ksi", "MPa", LBF / IN ** 2 / 1000.0),
        (1, "atm", "Pa", 101325.0), (1, "bar", "kPa", 100.0), (760, "torr", "atm", 1.0),
        (1, "mmHg", "Pa", 13595.1 * 9.80665e-3), (1, "inH2O", "Pa", 1000 * 9.80665 * IN),
        (1, "BTU", "J", 1055.05585262), (1, "cal", "J", 4.184), (1, "kcal", "kJ", 4.184),
        (1, "kWh", "MJ", 3.6), (1, "mAh", "C", 3.6), (1, "Wh", "J", 3600.0),
        (1, "hp", "W", 550 * 0.3048 * LBF), (1, "hp_metric", "W", 75 * 9.80665),
        (1, "TR", "W", 12000 * 1055.05585262 / 3600), (1, "gal", "L", 231 * IN ** 3 * 1000),
        (4, "qt", "gal", 1.0), (128, "floz", "gal", 1.0), (1, "gal_imp", "L", 4.54609),
        (1, "mph", "m/s", 0.44704), (1, "knot", "m/s", 1852 / 3600), (1, "slug", "kg", LBF / 0.3048),
        (1, "cP", "Pa*s", 1e-3), (1, "cSt", "m^2/s", 1e-6), (1, "gauss", "T", 1e-4),
        (1, "deg", "rad", math.pi / 180), (1, "rev", "deg", 360.0), (60, "rpm", "rev/s", 1.0),
        (3000, "rpm", "rad/s", 3000 * 2 * math.pi / 60), (1, "h", "s", 3600.0), (1, "d", "h", 24.0),
        (1, "yr", "d", 365.25), (12, "month", "yr", 1.0), (1, "L", "m^3", 1e-3), (1, "ha", "m^2", 1e4),
        (1, "t", "kg", 1000.0), (1, "eV", "J", 1.602176634e-19), (1, "KiB", "B", 1024.0), (1, "kB", "B", 1000.0),
        (1, "B", "bit", 8.0), (1, "Mbps", "bit/s", 1e6), (1, "M", "mol/m^3", 1000.0), (1, "mM", "mol/L", 1e-3),
        (50, "%", "1", 0.5), (1, "ppm", "ppb", 1000.0), (1, "cent", "USD", 0.01), (1, "cfm", "L/min", 0.3048 ** 3 * 1000),
    ]

    def test_cases(self):
        for v, a, b, want in self.CASES:
            with self.subTest(f"{v} {a} -> {b}"):
                self.assertTrue(close(convert(v, a, b), want, 1e-12), (convert(v, a, b), want))

    def test_round_trip(self):
        for v, a, b, _ in self.CASES:
            with self.subTest(f"{a}<->{b}"):
                self.assertTrue(close(convert(convert(v, a, b), b, a), v, 1e-12))


class Prefixes(unittest.TestCase):
    def test_si_prefixes(self):
        self.assertEqual(parse_unit("kN").factor, 1000.0)
        self.assertEqual(parse_unit("MPa").factor, 1e6)
        self.assertTrue(close(parse_unit("uF").factor, 1e-6))
        self.assertTrue(close(parse_unit("pF").factor, 1e-12))
        self.assertTrue(close(parse_unit("mohm").factor, 1e-3))     # milliohm
        self.assertEqual(parse_unit("Mohm").factor, 1e6)            # megaohm: case matters
        self.assertEqual(parse_unit("GHz").factor, 1e9)
        self.assertTrue(close(parse_unit("daN").factor, 10.0))
        self.assertTrue(close(parse_unit("Qm").factor, 1e30))       # CGPM 2022 prefixes
        self.assertTrue(close(parse_unit("qm").factor, 1e-30))

    def test_micro_spellings(self):
        for s in ("um", MICRO + "m", GREEK_MU + "m", "micron"):
            with self.subTest(s):
                self.assertTrue(close(parse_unit(s).factor, 1e-6))

    def test_case_sensitive_suggestions(self):
        with self.assertRaises(UnitError) as cm:
            parse_unit("MPA")
        self.assertIn("MPa", cm.exception.fix)
        with self.assertRaises(UnitError) as cm:
            parse_unit("mw")
        self.assertIn("mW", cm.exception.fix)
        self.assertIn("MW", cm.exception.fix)

    def test_binary_prefix_only_for_information(self):
        self.assertEqual(parse_unit("MiB").factor, 8 * 2 ** 20)
        with self.assertRaises(UnitError):
            parse_unit("Kim")          # no binary prefixes on metres

    def test_non_prefixable(self):
        for s in ("kmin", "kdeg", "mpsi", "kt"):
            with self.subTest(s), self.assertRaises(UnitError):
                parse_unit(s)


class Grammar(unittest.TestCase):
    def same(self, a, b):
        ua, ub = parse_unit(a), parse_unit(b)
        self.assertEqual(ua.dim, ub.dim, (a, b))
        self.assertTrue(close(ua.factor, ub.factor), (a, b, ua.factor, ub.factor))

    def test_equivalent_spellings(self):
        self.same("m^2", "m**2")
        self.same("m2", "m^2")
        self.same("m" + SUP2, "m^2")
        self.same("kg/m3", "kg/m^3")
        self.same("s-1", "1/s")
        self.same("/s", "1/s")
        self.same("N m", "N*m")
        self.same("N" + DOT + "m", "N*m")
        self.same("N-m", "N*m")
        self.same("N.m", "N*m")
        self.same("Nm", "N*m")
        self.same("m/s/s", "m/s^2")
        self.same("k" + OHM, "kohm")
        self.same("W/m" + SUP2 + "K", "W/(m^2*K)")

    def test_slash_takes_whole_product(self):
        # engineering convention: J/kg*K means J/(kg*K)
        self.same("J/kg*K", "J/(kg*K)")
        self.same("W/m^2*K", "W/(m^2*K)")

    def test_common_compound_aliases(self):
        self.same("W/mK", "W/(m*K)")
        self.same("lb-ft", "lbf*ft")
        self.same("in-lb", "lbf*in")
        self.same("kg-cm", "kgf*cm")
        self.same("oz-in", "ozf*in")
        self.assertIn("interpreted", parse_unit("W/mK").notes[0])

    def test_fractional_exponents(self):
        u = parse_unit("V/sqrt(Hz)")
        self.assertEqual(u.dim, parse_unit("V").dim / parse_unit("Hz").dim ** Fraction(1, 2))
        self.same("V/" + chr(0x221A) + "Hz", "V/sqrt(Hz)")
        self.same("Hz^(1/2)", "Hz^0.5")

    def test_numeric_factor_only_after_slash(self):
        self.assertTrue(close(parse_unit("L/100km").factor, 1e-3 / 100e3))
        with self.assertRaises(UnitError):
            parse_unit("m 2")
        with self.assertRaises(UnitError):
            parse_unit("2 m")

    def test_dimension_names(self):
        self.assertEqual(parse_unit("N*m").quantity, "energy, work or torque")
        self.assertEqual(parse_unit("W/(m*K)").quantity, "thermal conductivity")
        self.assertEqual(parse_unit("delta_degC").quantity, "temperature difference")

    def test_bad_syntax(self):
        for s in ("m^", "(m", "m)", "m^x", "m+s", "kg//m"):
            with self.subTest(s), self.assertRaises(UnitError):
                parse_unit(s)


class Values(unittest.TestCase):
    def test_value_parsing(self):
        self.assertEqual(parse_value("12mm")[0][0], 12.0)
        self.assertTrue(close(convert_to("3.5kN", "N").value, 3500.0))
        self.assertTrue(close(convert_to("1e-3 m", "mm").value, 1.0))
        self.assertTrue(close(convert_to("1/2 in", "mm").value, 12.7))
        self.assertTrue(close(convert_to("0.5 in", "mm").value, 12.7))
        self.assertTrue(close(convert_to("5 ft 3 in", "m").value, 5 * 0.3048 + 3 * 0.0254))
        self.assertTrue(close(convert_to("1 h 30 min", "s").value, 5400.0))
        self.assertTrue(close(convert_to("1 h + 30 min", "min").value, 90.0))
        self.assertTrue(close(convert_to("$100", "USD").value, 100.0))
        self.assertTrue(close(convert_to("-2.5e3 Pa", "kPa").value, -2.5))

    def test_refusals(self):
        for s, why in (("1,000 N", "commas"), ("3 1/2", "mixed numbers"), ("", "empty"), ("abc", "<number>"),
                       ("12 mm 5", "unit")):
            with self.subTest(s), self.assertRaises(UnitError) as cm:
                convert_to(s, "1" if s == "3 1/2" else "mm")
            self.assertIn(why, str(cm.exception))

    def test_ambiguous_units_refused_with_reason(self):
        for s, word in (("10 ton", "short_ton"), ("5 KB", "KiB"), ("2 Cal", "kcal"), ("4.7k", "prefix")):
            with self.subTest(s), self.assertRaises(UnitError) as cm:
                convert_to(s, "kg" if "ton" in s else "B" if "KB" in s else "J" if "Cal" in s else "ohm")
            self.assertIn(word, cm.exception.fix)

    def test_bare_number_policy(self):
        with self.assertRaises(InputError) as cm:
            convert_to(4.7, "kohm")
        self.assertIn("no unit", cm.exception.message)
        self.assertIn("4.7 kohm", cm.exception.fix)
        c = convert_to(4.7, "kohm", policy="declared")
        self.assertEqual(c.value, 4.7)
        self.assertTrue(c.bare and c.notes)
        self.assertEqual(convert_to(0.25, "1").value, 0.25)          # dimensionless: always fine
        self.assertEqual(convert_to("0.25", "1").value, 0.25)
        self.assertEqual(convert_to("25 %", "1").value, 0.25)
        with self.assertRaises(InputError):
            convert_to(True, "m")

    def test_dimension_mismatch_hints(self):
        cases = [("5 kg", "N", "kgf"), ("10 N", "kg", "MASS"), ("3 g", "m/s^2", "gn"), ("45 F", "degC", "degF"),
                 ("3000 rpm", "Hz", "angle"), ("5 kg*cm", "N*m", "kgf*cm"), ("12 oz", "L", "floz"),
                 ("1 W/(mK)", "W/(m*K)", "millikelvin")]
        for raw, tgt, hint in cases:
            with self.subTest(raw), self.assertRaises(DimensionError) as cm:
                convert_to(raw, tgt)
            self.assertIn(hint, cm.exception.fix)

    def test_angle_is_tracked(self):
        with self.assertRaises(DimensionError):
            convert_to("45 deg", "1")       # an angle cannot feed a plain number (e.g. an efficiency)
        self.assertTrue(close(convert_to("45 deg", "rad").value, math.pi / 4))
        self.assertTrue(close(convert_to("50 rev/s", "rpm").value, 3000.0))

    def test_qualified_spellings_warn(self):
        self.assertIn("GAUGE", convert_to("30 psig", "kPa").notes[0])
        self.assertIn("RMS", convert_to("120 VAC", "V").notes[0])
        self.assertIn("PEAK-TO-PEAK", convert_to("3.3 Vpp", "V").notes[0])
        self.assertEqual(convert_to("12 VDC", "V").notes, [])


class Temperatures(unittest.TestCase):
    """SI Brochure 9th ed. Sec. 2.3.1 (T0 = 273.15 K) and NIST SP 811 App. B.9 (degF, degR)."""

    def test_absolute(self):
        self.assertTrue(close(convert(0, "degC", "K"), 273.15))
        self.assertTrue(close(convert(32, "degF", "degC") + 1.0, 1.0))
        self.assertTrue(close(convert(-40, "degC", "degF"), -40.0))
        self.assertTrue(close(convert(212, "degF", "K"), 373.15))
        self.assertTrue(close(convert(491.67, "degR", "K"), 273.15))
        self.assertTrue(close(convert(300, "K", "degC"), 26.85))
        self.assertTrue(close(convert_to("77 degF", "degC").value, 25.0))
        self.assertTrue(close(convert_to("25 " + DEG + "C", "K").value, 298.15))
        self.assertTrue(close(convert_to("25 deg C", "K").value, 298.15))
        self.assertTrue(close(convert_to("25 degrees Celsius", "K").value, 298.15))

    def test_differences(self):
        self.assertTrue(close(convert(10, "delta_degC", "delta_degF"), 18.0))
        self.assertTrue(close(convert(9, "delta_degF", "delta_K"), 5.0))
        c = convert_to("25 degC", "delta_K")         # a rise of 25 degC is 25 K, never 298.15 K
        self.assertTrue(close(c.value, 25.0))
        self.assertIn("DIFFERENCE", c.notes[0])
        self.assertTrue(close(convert_to("18 degF", "delta_K").value, 10.0))
        self.assertTrue(close(convert_to("10 K", "delta_degC").value, 10.0))

    def test_difference_refused_for_absolute(self):
        with self.assertRaises(InputError):
            convert_to("10 delta_degC", "K")

    def test_below_absolute_zero(self):
        with self.assertRaises(RangeError):
            convert_to("-300 degC", "K")
        with self.assertRaises(RangeError):
            convert_to("-1 K", "degC")

    def test_compound_units_use_intervals(self):
        u = parse_unit("W/(m*degC)")
        self.assertEqual(u.dim, parse_unit("W/(m*K)").dim)
        self.assertTrue(close(u.factor, 1.0))
        self.assertTrue(close(convert(1, "BTU/(lb*degF)", "J/(kg*K)"), 1055.05585262 / 0.45359237 * 1.8))
        self.assertTrue(any("interval" in n for n in u.notes))


class Levels(unittest.TestCase):
    """IEC 60027-3 (dBm re 1 mW, dBV re 1 V) and ISO 1683 (p0 = 20 uPa)."""

    def test_power_levels(self):
        self.assertTrue(close(convert_to("30 dBm", "W").value, 1.0))
        self.assertTrue(close(convert_to("1 W", "dBm").value, 30.0))
        self.assertTrue(close(convert_to("0 dBW", "dBm").value, 30.0))
        self.assertTrue(close(convert_to("-30 dBm", "uW").value, 1.0))

    def test_noise_density(self):
        kt = 1.380649e-23 * 290.0          # W/Hz at 290 K
        self.assertTrue(close(convert_to(f"{kt!r} W/Hz", "dBm/Hz").value, 10 * math.log10(kt / 1e-3)))

    def test_root_power_levels(self):
        self.assertTrue(close(convert_to("94 dBSPL", "Pa").value, 20e-6 * 10 ** (94 / 20)))
        self.assertTrue(close(convert_to("1 Pa", "dBSPL").value, 20 * math.log10(1 / 20e-6)))
        self.assertTrue(close(convert_to("0 dBV", "dBuV").value, 120.0))

    def test_ratio_rules(self):
        c = convert_to("3 dB", "dBm")
        self.assertEqual(c.value, 3.0)
        self.assertTrue(c.notes)
        self.assertEqual(convert_to("6 dBi", "dB").value, 6.0)
        with self.assertRaises(InputError):
            convert_to("20 dBm", "dB")         # an absolute level is not a gain
        with self.assertRaises(InputError):
            convert_to("3 dB", "W")            # a ratio has no absolute value
        with self.assertRaises(InputError):
            convert_to("2 W", "dB")
        with self.assertRaises(RangeError):
            convert_to("0 W", "dBm")

    def test_db_inside_compound_units(self):
        self.assertTrue(close(convert_to("0.5 dB/m", "dB/ft").value, 0.5 * 0.3048))


class QuantityArithmetic(unittest.TestCase):
    def test_add_and_refuse_mismatch(self):
        q = Quantity.parse("1 m") + Quantity.parse("50 cm")
        self.assertTrue(close(q.to("mm"), 1500.0))
        with self.assertRaises(DimensionError) as cm:
            Quantity.parse("3 m") + Quantity.parse("2 s")
        self.assertIn("length", cm.exception.message)
        self.assertIn("time", cm.exception.message)
        with self.assertRaises(DimensionError):
            Quantity.parse("3 m") + 2
        with self.assertRaises(DimensionError):
            Quantity.parse("3 m") < Quantity.parse("3 kg")

    def test_mul_div_pow(self):
        w = Quantity.parse("2 N") * Quantity.parse("3 m")
        self.assertTrue(close(w.to("J"), 6.0))
        p = w / Quantity.parse("2 s")
        self.assertTrue(close(p.to("W"), 3.0))
        a = Quantity.parse("4 m^2").sqrt()
        self.assertTrue(close(a.to("m"), 2.0))
        self.assertTrue(close((Quantity.parse("3 mm") ** 3).to("mm^3"), 27.0))
        self.assertTrue(close(float(Quantity.parse("10 mm") / Quantity.parse("2 cm")), 0.5))
        with self.assertRaises(DimensionError):
            float(Quantity.parse("2 m"))
        with self.assertRaises(DimensionError):
            Quantity.parse("2 m").to("s")

    def test_temperature_quantities_are_kelvin(self):
        d = Quantity.parse("25 degC") - Quantity.parse("20 degC")
        self.assertTrue(close(d.to("delta_K"), 5.0))
        self.assertTrue(close(Quantity.parse("77 degF").to("degC"), 25.0))

    def test_str_is_ascii(self):
        s = str(Quantity.parse("4.7 kohm"))
        self.assertTrue(s.isascii())
        self.assertIn("ohm", s)


class Formatting(unittest.TestCase):
    def test_fmt_number(self):
        from engcalc.core import fmt_number
        cases = [(0.0, "0"), (1700.0, "1700"), (2833.3333, "2833.3"), (0.300386, "0.30039"), (25.4, "25.4"),
                 (-40.0, "-40"), (1.8405e-5, "1.8405e-5"), (111210.49, "1.1121e5"), (299792458.0, "2.9979e8"),
                 (12345.0, "12345"), (0.0001, "0.0001")]
        for x, want in cases:
            with self.subTest(x):
                self.assertEqual(fmt_number(x), want)
        self.assertEqual(fmt_number(299792458.0, 9), "299792458")


class UnitTableIntegrity(unittest.TestCase):
    def test_every_unit_cites_a_known_source(self):
        for row in unitdefs.UNITS:
            with self.subTest(row[0]):
                self.assertIn(row[5], unitdefs.SOURCES)
                self.assertTrue(row[6].strip(), "locator missing")
        for name, spec in unitdefs.LEVEL_UNITS.items():
            self.assertIn(spec[4], unitdefs.SOURCES)

    def test_sources_have_year_or_url(self):
        import re
        for k, s in unitdefs.SOURCES.items():
            with self.subTest(k):
                self.assertTrue(re.search(r"(1[5-9]|20)\d\d", s["citation"]) or s.get("url"))

    def test_unit_citations(self):
        cits = unit_citations("lbf*in")
        self.assertEqual({c["unit"] for c in cits}, {"lbf", "in"})
        self.assertTrue(all("NIST" in c["source"] for c in cits))
        self.assertTrue(unit_citations("dBm"))

    def test_known_units_listing(self):
        rows = known_units()
        self.assertGreater(len(rows), 100)
        names = {r["unit"] for r in rows}
        for n in ("m", "lbf", "degC", "dBm", "rpm", "psi", "BTU"):
            self.assertIn(n, names)

    def test_dims_algebra(self):
        L = Dim.from_dict({"m": 1})
        T = Dim.from_dict({"s": 1})
        self.assertEqual(str(L / T ** 2), "m/s^2")
        self.assertTrue((L / L).dimensionless)
        self.assertEqual((L ** Fraction(1, 2)) ** 2, L)


if __name__ == "__main__":
    unittest.main()
