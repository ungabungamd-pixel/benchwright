"""Extra tests for the units_constants_math domain (all goldens also run in tests/test_golden_all.py).

Besides the contract this file is the UNIT-CONVERSION COVERAGE AUDIT of the engcalc core:
* every core unit that NIST SP 811 Appendix B.8 lists is checked against the NIST factor (printed precision);
* every printed factor quoted in the core unit table's own locators is checked against the core factor;
* every one of the 367 B.8 units converts through convert_units_extended exactly by its NIST factor;
* the core physical constants are checked against the CODATA 2022 table.
It also cross-checks the t / chi-square implementations against the complete NIST and GUM tables, and fuzzes
the safe expression engine.
"""
from __future__ import annotations

import json
import math
import os
import random
import re
import time
import unittest

import engcalc
from engcalc.core import Registry, check_registry, constants, parse_unit
from engcalc.core import unitdefs

DOM = "engcalc.domains.units_constants_math"
TABLES = os.path.join(os.path.dirname(__file__), "..", "..", "engcalc", "domains", "units_constants_math", "tables")


def _table(name: str) -> dict:
    with open(os.path.join(TABLES, name + ".json"), encoding="ascii") as f:
        return json.load(f)


def _printed_rel_tol(printed: str) -> float:
    """Half a unit in the last printed digit of a NIST factor like '4.448 222 E+00', relative."""
    mant = printed.split("E")[0].replace(" ", "")
    digits = mant.replace(".", "").lstrip("0")
    dec = len(mant.split(".")[1]) if "." in mant else 0
    return 0.5 * 10.0 ** (-dec) / float(mant) if digits else 1e-12


# NIST SP 811 B.8 row key -> the same unit written for the engcalc core (curated by hand; 1:1 definitions only)
CORE_EQUIVALENTS = {
    "acceleration_of_free_fall_standard": "gn", "ampere_hour": "Ah", "angstrom": "angstrom",
    "astronomical_unit": "au", "atmosphere_standard": "atm", "bar": "bar", "british_thermal_unit_it": "BTU",
    "british_thermal_unit_it_per_hour": "BTU/h", "british_thermal_unit_it_per_second": "BTU/s",
    "british_thermal_unit_it_per_pound": "BTU/lb", "british_thermal_unit_it_per_pound_degree_fahrenheit":
        "BTU/(lb*degF)", "british_thermal_unit_it_per_hour_square_foot_degree_fahrenheit": "BTU/(h*ft^2*degF)",
    "british_thermal_unit_it_inch_per_hour_square_foot_degree_fahrenheit": "BTU*in/(h*ft^2*degF)",
    "british_thermal_unit_it_per_cubic_foot": "BTU/ft^3", "calorie_it": "cal_IT", "calorie_th": "cal",
    "kilocalorie_th": "kcal", "calorie_th_per_gram": "cal/g", "centipoise": "cP", "centistokes": "cSt",
    "cubic_foot": "ft^3", "cubic_foot_per_minute": "cfm", "cubic_foot_per_second": "ft^3/s", "cubic_inch": "in^3",
    "cubic_yard": "yd^3", "day": "d", "degree_angle": "deg", "dyne": "dyn", "dyne_centimeter": "dyn*cm",
    "erg": "erg", "erg_per_second": "erg/s", "electronvolt": "eV", "foot": "ft", "foot_per_minute": "ft/min",
    "foot_per_second": "ft/s", "foot_per_hour": "ft/h", "foot_per_second_squared": "ft/s^2",
    "foot_pound_force": "ft*lbf", "foot_pound_force_per_second": "ft*lbf/s", "foot_pound_force_per_minute":
        "ft*lbf/min", "gallon_u_s": "gal", "gallon_canadian_and_u_k_imperial": "gal_imp",
    "gallon_u_s_per_minute": "gpm", "gauss": "gauss", "gon_also_called_grade": "gon", "gamma": "nT",
    "gram_per_cubic_centimeter": "g/cm^3", "hectare": "ha", "horsepower_550_ft_lbf_s": "hp",
    "horsepower_metric": "hp_metric", "hour": "h", "inch": "in", "inch_of_mercury_conventional": "inHg",
    "inch_of_water_conventional": "inH2O", "inch_per_second": "in/s", "inch_per_second_squared": "in/s^2",
    "inch_to_the_fourth_power": "in^4", "foot_to_the_fourth_power": "ft^4", "kilogram_force": "kgf",
    "kilogram_force_meter": "kgf*m", "kilogram_force_per_square_centimeter": "kgf/cm^2",
    "kilogram_force_per_square_meter": "kgf/m^2", "kilogram_force_per_square_millimeter": "kgf/mm^2",
    "kilometer_per_hour": "km/h", "kilowatt_hour": "kWh", "kip_1_kip_1000_lbf": "kip", "kip_per_square_inch": "ksi",
    "knot_nautical_mile_per_hour": "knot", "liter": "L", "micron": "micron", "mil_0_001_in": "mil", "mile": "mi",
    "mile_nautical": "nmi", "mile_per_hour": "mph", "millibar": "mbar", "millimeter_of_mercury_conventional": "mmHg",
    "millimeter_of_water_conventional_mm_h_2o": "mmH2O", "minute": "min", "minute_angle": "arcmin",
    "ounce_avoirdupois": "oz", "ounce_avoirdupois_force": "ozf", "ounce_avoirdupois_force_inch": "ozf*in",
    "ounce_u_s_fluid": "floz", "pint_u_s_liquid": "pint", "poise": "P", "pound_avoirdupois": "lb",
    "pound_force": "lbf", "pound_force_foot": "lbf*ft", "pound_force_inch": "lbf*in",
    "pound_force_per_square_foot": "lbf/ft^2", "pound_force_per_square_inch": "psi",
    "pound_force_per_inch": "lbf/in", "pound_force_per_foot": "lbf/ft", "pound_per_cubic_foot": "lb/ft^3",
    "pound_per_cubic_inch": "lb/in^3", "pound_per_hour": "lb/h", "pound_per_second": "lb/s",
    "pound_per_gallon_u_s": "lb/gal", "pound_foot_squared": "lb*ft^2", "pound_inch_squared": "lb*in^2",
    "quart_u_s_liquid": "qt", "revolution": "rev", "revolution_per_minute": "rpm", "rpm_revolution_per_minute": "rpm",
    "second_angle": "arcsec", "slug": "slug", "slug_per_cubic_foot": "slug/ft^3", "square_foot": "ft^2",
    "square_inch": "in^2", "square_mile": "mi^2", "square_yard": "yd^2", "stokes": "St", "ton_metric": "t",
    "tonne_called_metric_ton_in_u_s": "t", "ton_short_2000_lb": "short_ton", "ton_long_2240_lb": "long_ton",
    "ton_of_refrigeration_12_000_btu_it_h": "TR", "torr": "torr", "watt_hour": "Wh", "watt_second": "W*s",
    "watt_per_square_centimeter": "W/cm^2", "watt_per_square_inch": "W/in^2", "yard": "yd", "mho": "S",
    "ohm_centimeter": "ohm*cm", "degree_fahrenheit_temperature_interval": "delta_degF",
    "degree_rankine_temperature_interval": "delta_degR", "degree_celsius_temperature_interval": "delta_degC",
    "fermi": "fm", "shake": "10 ns", "stere": "m^3", "are": "dam^2", "barn": "1e-28 m^2",
    "calorie_th_per_second": "cal/s", "kilocalorie_th_per_second": "kcal/s", "cubic_inch_per_minute": "in^3/min",
}


def _reg() -> Registry:
    reg = Registry()
    reg.load_package(DOM)
    return reg


class Contract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = _reg()

    def test_domain_loads_and_goldens_pass(self):
        self.assertEqual(self.reg.load_errors, {})
        rep = check_registry(self.reg)
        self.assertTrue(rep.ok, rep.text())
        self.assertGreaterEqual(len(self.reg.calculators), 93)
        self.assertEqual(len(self.reg.tables), 7)

    def test_two_value_goldens_and_citations(self):
        for c in self.reg.calculators.values():
            self.assertGreaterEqual(sum(g.raises is None for g in c.golden), 2, c.id)
            self.assertTrue(c.citations, c.id)
            for g in c.golden:
                self.assertTrue(g.source.strip(), c.id)


class UnitAudit(unittest.TestCase):
    """Coverage audit of the core unit table against NIST SP 811 Appendix B.8."""

    @classmethod
    def setUpClass(cls):
        cls.b8 = {r["unit"]: r for r in _table("nist_sp811_factors")["rows"]}
        cls.reg = _reg()

    def test_b8_table_integrity(self):
        self.assertEqual(len(self.b8), 367)
        for k, r in self.b8.items():
            parse_unit(r["to_unit"])                       # every target is an engcalc unit
            self.assertGreater(r["factor"], 0, k)
            self.assertRegex(r["printed"], r"^\d+(\.[\d ]+)? E[+-]\d\d$", k)

    def test_core_units_match_nist_b8(self):
        problems = []
        for key, expr in CORE_EQUIVALENTS.items():
            self.assertIn(key, self.b8, f"curated key {key!r} not in the B.8 table")
            row = self.b8[key]
            if expr[0].isdigit():                          # '10 ns', '1e-28 m^2'
                num, unit = expr.split(" ", 1)
                core = float(num) * parse_unit(unit).factor
                dim = parse_unit(unit).dim
            else:
                u = parse_unit(expr)
                core, dim = u.factor, u.dim
            to = parse_unit(row["to_unit"])
            self.assertEqual(dim, to.dim, f"{key}: dimension mismatch {expr!r} vs {row['to_unit']!r}")
            ratio = core / to.factor
            tol = 1e-12 if row["exact"] else _printed_rel_tol(row["printed"])
            if not math.isclose(ratio, row["factor"], rel_tol=tol + 1e-15):
                problems.append(f"{key}: core {expr} = {ratio:.10g} {row['to_unit']} but NIST prints "
                                f"{row['printed']} ({row['factor']:.10g}), rel diff {ratio / row['factor'] - 1:.2e}")
        self.assertEqual(problems, [])
        self.assertGreaterEqual(len(CORE_EQUIVALENTS), 120)

    def test_core_locator_printed_values(self):
        """The core unit table quotes NIST's printed factor in many locators ('= 4.448222 E+00'); check them."""
        pat = re.compile(r"=\s*([0-9]\.[0-9 ]+)\s*E([+-]\d+)")
        checked = 0
        problems = []
        for name, factor, base, _al, _fl, _src, loc in unitdefs.UNITS:
            m = pat.search(loc)
            if not m or name in ("rev", "rpm"):            # rev/rpm quote the rpm factor in rad/s
                continue
            printed = float(m.group(1).replace(" ", "") + "e" + m.group(2))
            mant = m.group(1).replace(" ", "")
            tol = 0.5 * 10.0 ** -(len(mant.split(".")[1])) / float(mant)
            si = parse_unit(name).factor
            checked += 1
            if not math.isclose(si, printed, rel_tol=tol + 1e-12):
                problems.append(f"{name}: factor {si:.10g} vs printed {printed:.10g}")
        self.assertEqual(problems, [])
        self.assertGreater(checked, 40)

    def test_every_b8_unit_converts_by_its_factor(self):
        calc = self.reg.calculators["units_constants_math.convert_units_extended"]
        for key, row in self.b8.items():
            res = calc.run({"value": 1, "from_unit": key, "to_unit": row["to_unit"]}, registry=self.reg)
            got = res["outputs"]["result"]["value"]
            self.assertTrue(math.isclose(got, row["factor"], rel_tol=1e-12), f"{key}: {got} vs {row['factor']}")

    def test_core_unit_names_keep_their_core_meaning(self):
        """Every core unit name / alias converts through convert_units_extended exactly as the core 'convert'
        action does (same dimension; same factor - a name that is also a B.8 key may use NIST's printed factor,
        which must then agree with the core to the digits NIST prints). Guards against B.8 keys shadowing core
        units ('gal' = U.S. gallon, not the galileo)."""
        from engcalc.core.units import si_unit_text
        calc = self.reg.calculators["units_constants_math.convert_units_extended"]
        names = []
        for name, _f, _b, aliases, _fl, _s, _l in unitdefs.UNITS:
            names.extend((name,) + tuple(aliases))
        checked = 0
        problems = []
        for name in names:
            try:
                u = parse_unit(name)
            except Exception:
                continue
            if u.level is not None or u.temp == "abs":
                continue
            si = si_unit_text(u.dim)
            core = engcalc.handle({"action": "convert", "value": f"2 {name}", "to": si})
            # temperature differences cannot be converted to an absolute 'K' by the convert action: use the core
            # unit table factor that the convert action applies
            core_si = core["value"] if core["ok"] else 2.0 * u.factor
            ext = calc.run({"value": 2, "from_unit": name}, registry=self.reg)["outputs"]
            back = calc.run({"value": core_si, "from_unit": si, "to_unit": name}, registry=self.reg)["outputs"]
            row = self.b8.get(re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_"))
            via_b8 = "NIST SP 811" in ext["from_definition"]["value"]
            tol = 1e-12 if not via_b8 or row["exact"] else _printed_rel_tol(row["printed"]) + 1e-12
            checked += 1
            if ext["si_unit"]["value"] != si:
                problems.append(f"{name}: dimension {ext['si_unit']['value']} vs core {si}")
            elif not math.isclose(ext["si_value"]["value"], core_si, rel_tol=tol):
                problems.append(f"{name}: {ext['si_value']['value']!r} {si} vs core {core_si!r}")
            elif not math.isclose(back["result"]["value"], 2.0, rel_tol=tol):
                problems.append(f"{name} (as to_unit): {back['result']['value']!r} vs 2")
        self.assertEqual(problems, [])
        self.assertGreaterEqual(checked, 285)

    def test_gallon_and_galileo(self):
        def run(**kw):
            return engcalc.handle({"action": "run", "id": "units_constants_math.convert_units_extended",
                                   "inputs": kw})
        # 1 US gal = 231 in^3 = 231 * 0.0254^3 m^3 = 3.785411784 L (NIST SP 811 App. B.8, exact definition)
        r = run(value=10, from_unit="gal", to_unit="L")
        self.assertTrue(r["ok"], r)
        self.assertAlmostEqual(r["outputs"]["result"]["value"], 37.85411784, places=9)
        r = run(value=37.85411784, from_unit="L", to_unit="gal")
        self.assertTrue(r["ok"], r)
        self.assertAlmostEqual(r["outputs"]["result"]["value"], 10.0, places=9)
        r = run(value=10, from_unit="gal")
        self.assertEqual(r["outputs"]["si_unit"]["value"], "m^3")
        # the galileo (NIST B.8 'gal (Gal)' = 1.0 E-02 m/s^2, exact) by its symbol, its name or its table key
        for text in ("Gal", "galileo", "gal_galileo"):
            r = run(value=10, from_unit=text)
            self.assertTrue(r["ok"], (text, r))
            self.assertEqual(r["outputs"]["si_unit"]["value"], "m/s^2", text)
            self.assertAlmostEqual(r["outputs"]["si_value"]["value"], 0.1, places=15)
        # case variants that the core reads as a different unit are refused, naming both meanings
        for text in ("GAL", "Rad", "RAD"):
            r = run(value=1, from_unit=text)
            self.assertFalse(r["ok"], text)
            self.assertEqual(r["error"]["type"], "InputError", text)
            self.assertIn("ambiguous", r["error"]["message"], text)

    def test_units_missing_from_core_are_reachable(self):
        calc = self.reg.calculators["units_constants_math.convert_units_extended"]
        for name in ("acre", "grain", "carat", "troy ounce", "therm (U.S.)", "light year", "parsec", "oersted",
                     "maxwell", "curie", "roentgen", "darcy", "denier", "poundal", "barrel"):
            with self.subTest(name=name):
                res = calc.run({"value": 1, "from_unit": name}, registry=self.reg)
                self.assertGreater(res["outputs"]["result"]["value"], 0)


class ConstantsAudit(unittest.TestCase):
    MAP = {"c": "speed_of_light_in_vacuum", "h": "planck_constant", "e": "elementary_charge",
           "k_B": "boltzmann_constant", "N_A": "avogadro_constant", "R": "molar_gas_constant", "F": "faraday_constant",
           "sigma": "stefan_boltzmann_constant", "wien_b": "wien_wavelength_displacement_law_constant",
           "g0": "standard_acceleration_of_gravity", "atm": "standard_atmosphere",
           "V_m": "molar_volume_of_ideal_gas_273_15_k_101_325_kpa", "G": "newtonian_constant_of_gravitation",
           "mu0": "vacuum_mag_permeability", "eps0": "vacuum_electric_permittivity",
           "Z0": "characteristic_impedance_of_vacuum", "m_e": "electron_mass", "m_u": "atomic_mass_constant"}

    def test_core_constants_agree_with_codata_2022(self):
        rows = {r["quantity"]: r for r in _table("codata_2022")["rows"]}
        self.assertEqual(len(rows), 355)
        for name, key in self.MAP.items():
            core = constants.CONSTANTS[name]
            row = rows[key]
            if core.exact and row["exact"]:
                tol = 1e-9          # CODATA prints exact derived values truncated to 10 digits
            else:
                tol = 5e-9          # core uses CODATA 2018 for measured constants
            self.assertTrue(math.isclose(core.value, row["value"], rel_tol=tol),
                            f"{name}: core {core.value!r} vs CODATA 2022 {row['value']!r}")

    def test_constant_aliases_resolve(self):
        from engcalc.domains.units_constants_math.constants_units import CASE_SENSITIVE_SYMBOLS, CONSTANT_ALIASES
        keys = {r["quantity"] for r in _table("codata_2022")["rows"]}
        for alias, key in list(CONSTANT_ALIASES.items()) + list(CASE_SENSITIVE_SYMBOLS.items()):
            self.assertIn(key, keys, alias)
        # a lower-case alias must not silently capture a case-sensitive symbol of a different constant
        for sym, key in CASE_SENSITIVE_SYMBOLS.items():
            low = sym.lower()
            if low in CONSTANT_ALIASES:
                self.assertEqual(CONSTANT_ALIASES[low], key, sym)

    def test_case_sensitive_symbols(self):
        def q(text):
            return engcalc.handle({"action": "run", "id": "units_constants_math.physical_constant",
                                   "inputs": {"quantity": text}})
        # CODATA 2022: G = 6.674 30 e-11 m^3 kg^-1 s^-2; g_n = 9.806 65 m s^-2 (exact); G_0 = 7.748 091 729 e-5 S;
        # mu_N = 5.050 783 7393 e-27 J/T (nuclear magneton); mu_n = -9.662 3653 e-27 J/T (neutron mag. mom.)
        for text, value in (("G", 6.6743e-11), ("g", 9.80665), ("g0", 9.80665), ("g_n", 9.80665),
                            ("G0", 7.748091729e-5), ("G_0", 7.748091729e-5), ("mu_N", 5.0507837393e-27),
                            ("mu_n", -9.6623653e-27)):
            r = q(text)
            self.assertTrue(r["ok"], (text, r))
            self.assertTrue(math.isclose(r["outputs"]["value"]["value"], value, rel_tol=1e-9), text)
        self.assertTrue(q("g")["warnings"])                       # says that G is the gravitational constant
        for text in ("MU_N", "Mu_n"):
            r = q(text)
            self.assertFalse(r["ok"], text)
            self.assertEqual(r["error"]["type"], "InputError")


class DistributionTables(unittest.TestCase):
    def test_t_quantiles_reproduce_nist_table(self):
        from engcalc.domains.units_constants_math._special import t_ppf
        for r in _table("student_t_critical")["rows"]:
            for col, p in (("p0_90", .90), ("p0_95", .95), ("p0_975", .975), ("p0_99", .99), ("p0_995", .995),
                           ("p0_999", .999)):
                self.assertLessEqual(abs(t_ppf(p, r["df"]) - r[col]), 0.0005 + 1e-9, (r["df"], col))

    def test_chi_square_quantiles_reproduce_nist_table(self):
        from engcalc.domains.units_constants_math._special import chi2_ppf
        for r in _table("chi_square_critical")["rows"]:
            for col, v in r.items():
                if col.startswith(("lower_", "upper_")):
                    p = float(col.split("_", 1)[1].replace("_", "."))
                    # one unit in the last printed digit: the NIST table itself is off by 0.001 in a few
                    # places (e.g. nu = 8, 0.999: printed 26.125, exact 26.1245)
                    self.assertLessEqual(abs(chi2_ppf(p, r["df"]) - v), 0.0011, (r["df"], col))

    def test_gum_table_g2(self):
        from engcalc.domains.units_constants_math._special import t_ppf
        for r in _table("gum_coverage_factors")["rows"]:
            for col, p in (("p68_27", .6827), ("p90", .90), ("p95", .95), ("p95_45", .9545), ("p99", .99),
                           ("p99_73", .9973)):
                # GUM prints 2 decimals (3 for v = 100) and a few entries are rounded coarsely: v = 35 at 90 % is
                # printed 1.70 (exact 1.690), v = 1 at 99.73 % 235.80 (exact 235.784)
                tol = max(0.011, 1e-4 * r[col])
                self.assertLessEqual(abs(t_ppf(0.5 + p / 2, r["df"]) - r[col]), tol, (r["df"], col))

    def test_iso3_series_consistency(self):
        rows = {r["series"]: [float(v) for v in r["values"].split()] for r in _table("iso3_preferred_numbers")["rows"]}
        for name, n in (("R5", 5), ("R10", 10), ("R20", 20), ("R40", 40)):
            vals = rows[name]
            self.assertEqual(len(vals), n)
            for i, v in enumerate(vals):
                self.assertLess(abs(v / 10 ** (i / n) - 1), 0.013, (name, v))
        for small, big in (("R5", "R10"), ("R10", "R20"), ("R20", "R40")):
            self.assertTrue(set(rows[small]) <= set(rows[big]), (small, big))


class ExpressionSafety(unittest.TestCase):
    # strings handed to the SAFE expression engine, which must refuse them (nothing here is ever executed)
    BAD = ["__import__('os').system('dir')", "().__class__", "x.__class__", "open('f')", "exec('1')",
           "eval('1')", "globals()", "[1, 2]", "{1: 2}", "lambda: 1", "(x for x in [1])", "a if b",
           "9**9**9**9", "factorial(10000)", "comb(10**6, 5)", "1; 2", "x = 1", "'abc' * 3", "f'{1}'",
           "\\x41", "sin.__doc__", "(" * 300 + "1" + ")" * 300, "2 x", "[1 m] [2 m]", "[1 bogusunit]"]

    def test_bad_expressions_refused_cleanly(self):
        for expr in self.BAD:
            for cid in ("units_constants_math.evaluate_expression", "units_constants_math.integrate"):
                inputs = {"expression": expr}
                if cid.endswith("integrate"):
                    inputs.update({"lower": 0, "upper": 1})
                t0 = time.time()
                r = engcalc.handle({"action": "run", "id": cid, "inputs": inputs})
                self.assertLess(time.time() - t0, 2.0, expr)
                self.assertFalse(r["ok"], (cid, expr, r.get("outputs")))
                self.assertNotIn("internal error", r["error"]["message"].lower(), (cid, expr, r["error"]))
                self.assertNotEqual(r["error"]["type"], "InternalError", (cid, expr))

    def test_random_fuzz_never_crashes(self):
        rnd = random.Random(1234)
        alphabet = "x0123456789+-*/^().,[] eEsqrtlogpinmkg_abc'\"=<>!%"
        for _ in range(600):
            s = "".join(rnd.choice(alphabet) for _ in range(rnd.randint(1, 30)))
            r = engcalc.handle({"action": "run", "id": "units_constants_math.evaluate_expression",
                                "inputs": {"expression": s}})
            if not r["ok"]:
                self.assertNotEqual(r["error"]["type"], "InternalError", s)
                self.assertNotIn("internal error", r["error"]["message"].lower(), (s, r["error"]))

    def test_deg_rad_mean_the_same_in_unit_and_float_mode(self):
        """deg(x): radians -> number of degrees; rad(x): number of degrees -> radians, in evaluate_expression
        (unit mode) exactly as in the numeric solvers (float mode, math.degrees / math.radians)."""
        from engcalc.domains.units_constants_math._expr import compile_float
        f_deg, f_rad = compile_float("deg(x)", ["x"]), compile_float("rad(x)", ["x"])
        for x in (0.0, 0.25, 1.0, math.pi / 2, -3.0, 180.0, 1e3):
            r = engcalc.handle({"action": "run", "id": "units_constants_math.evaluate_expression",
                                "inputs": {"expression": "deg(x)", "variables": [f"x = {x!r}"]}})
            self.assertTrue(r["ok"], r)
            self.assertTrue(math.isclose(r["outputs"]["value"]["value"], f_deg({"x": x}), rel_tol=1e-15,
                                         abs_tol=1e-300), x)
            self.assertTrue(math.isclose(f_deg({"x": x}), x * 180.0 / math.pi, rel_tol=1e-15, abs_tol=1e-300))
            r = engcalc.handle({"action": "run", "id": "units_constants_math.evaluate_expression",
                                "inputs": {"expression": "rad(x)", "variables": [f"x = {x!r}"]}})
            self.assertTrue(r["ok"], r)
            self.assertEqual(r["outputs"]["dimension"]["value"], "angle")
            self.assertTrue(math.isclose(r["outputs"]["si_value"]["value"], f_rad({"x": x}), rel_tol=1e-15,
                                         abs_tol=1e-300), x)
        # an angle quantity given to deg() is used as it is: deg([30 deg]) = 30
        r = engcalc.handle({"action": "run", "id": "units_constants_math.evaluate_expression",
                            "inputs": {"expression": "deg([30 deg])"}})
        self.assertAlmostEqual(r["outputs"]["value"]["value"], 30.0, places=12)

    def test_units_flow_through(self):
        r = engcalc.handle({"action": "run", "id": "units_constants_math.evaluate_expression",
                            "inputs": {"expression": "0.5 * m * v^2", "variables": ["m = 1200 kg", "v = 100 km/h"],
                                       "result_unit": "kJ"}})
        self.assertTrue(r["ok"], r)
        self.assertAlmostEqual(r["outputs"]["value"]["value"], 0.5 * 1200 * (100 / 3.6) ** 2 / 1000, places=9)


class ApiAndSearch(unittest.TestCase):
    def test_search_finds_domain_calculators(self):
        for q, want in (("convert acre to square meters", "convert_units_extended"),
                        ("NIST CODATA electron mass", "physical_constant"),
                        ("Grubbs outlier test", "grubbs_outlier_test"),
                        ("bolt circle hole positions", "bolt_circle_pattern"),
                        ("measurement uncertainty budget expanded uncertainty", "combined_uncertainty")):
            r = engcalc.handle({"action": "search", "query": q, "limit": 5})
            ids = [x["id"] for x in r["results"]]
            self.assertIn(f"units_constants_math.{want}", ids, (q, ids))

    def test_run_through_single_tool(self):
        r = engcalc.handle({"action": "run", "id": "units_constants_math.root_find",
                            "inputs": {"expression": "x^2 - 2", "lower": 0, "upper": 2}})
        self.assertTrue(r["ok"], r)
        self.assertAlmostEqual(r["outputs"]["root"]["value"], math.sqrt(2), places=12)
        r = engcalc.handle({"action": "table", "id": "units_constants_math.codata_2022",
                            "where": {"quantity": "proton_mass"}})
        self.assertTrue(r["ok"], r)


if __name__ == "__main__":
    unittest.main()
