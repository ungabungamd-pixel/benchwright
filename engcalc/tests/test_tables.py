"""Table framework: validation, exact lookup, interpolation, refusal outside the table, provenance."""
from __future__ import annotations

import json
import os
import tempfile
import unittest

from engcalc.core import (Golden, Input, NotFoundError, Output, RegistrationError, Registry, Table, TableError,
                          get_table, load_table_file)
from engcalc.core.context import run_context

from .helpers import CURVE, SOLIDS, make_calc, table_data


class Validation(unittest.TestCase):
    def bad(self, needle, data, **kw):
        with self.assertRaises(RegistrationError) as cm:
            Table(data, **kw)
        self.assertIn(needle, str(cm.exception))

    def test_valid_tables(self):
        self.assertEqual(Table(SOLIDS).id, "testdom.solids")
        self.assertEqual(Table(CURVE).axis, "x")

    def test_row_needs_citation(self):
        d = table_data(SOLIDS)
        del d["rows"][0]["locator"]
        self.bad("locator is required", d)
        d = table_data(SOLIDS)
        d["rows"][0]["source"] = "zzz"
        self.bad("not in sources", d)
        d = table_data(SOLIDS, sources={"a": {"citation": "Undated pamphlet"}, "b": {"citation": "B (2020)"}})
        self.bad("no year and no URL", d)

    def test_schema_rules(self):
        self.bad("unknown top-level keys", table_data(SOLIDS, colour="blue"))
        self.bad("must look like", table_data(SOLIDS, id="NoDots"))
        self.bad("must equal", SOLIDS, expected_id="testdom.other")
        self.bad("confidence must be one of", table_data(SOLIDS, confidence="sure"))
        d = table_data(SOLIDS)
        d["columns"]["k"]["unit"] = "W/furlong"
        self.bad("bad unit", d)
        d = table_data(SOLIDS)
        d["rows"][0]["k"] = "hot"
        self.bad("finite number", d)
        d = table_data(SOLIDS)
        del d["rows"][0]["rho"]
        self.bad("use null", d)
        d = table_data(SOLIDS)
        d["rows"][1]["material"] = "alpha_metal"
        self.bad("duplicate key", d)
        d = table_data(SOLIDS)
        d["rows"][0]["colour"] = "red"
        self.bad("unknown fields", d)
        self.bad("axis", table_data(CURVE, axis="label"))
        d = table_data(SOLIDS)
        d["title"] = "Caf" + chr(0xE9)
        self.bad("ASCII", d)
        d = table_data(SOLIDS)
        d["rows"][0]["cell_sources"] = {"k": {"source": "a"}}
        self.bad("cell_sources", d)

    def test_load_file(self):
        tmp = tempfile.TemporaryDirectory(prefix="engcalc_test_")
        self.addCleanup(tmp.cleanup)
        p = os.path.join(tmp.name, "solids.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(SOLIDS, f)
        self.assertEqual(load_table_file(p, expected_id="testdom.solids").id, "testdom.solids")
        with open(p, "w", encoding="utf-8") as f:
            f.write("{not json")
        with self.assertRaises(RegistrationError):
            load_table_file(p)


class Lookup(unittest.TestCase):
    def setUp(self):
        self.t = Table(SOLIDS)
        self.c = Table(CURVE)

    def test_exact_lookup_and_citation(self):
        r = self.t.lookup({"material": "alpha_metal"})
        self.assertEqual(r["values"]["k"], {"value": 100.0, "unit": "W/(m*K)"})
        self.assertEqual(r["method"], "exact")
        self.assertIn("Fixture Source A, 2nd ed. (2019), Table 1", r["citations"])
        self.assertEqual(self.t.value("k", {"material": "Alpha Metal"}), 100.0)     # normalised key
        self.assertEqual(self.t.row({"material": "alpha_metal"})["rho"], 1000.0)

    def test_cell_source_override(self):
        r = self.t.lookup({"material": "beta_metal"}, columns=["k"])
        self.assertEqual(r["citations"], ["Fixture Source B (2021), Table 9 <https://example.org/b>"])

    def test_null_value_refused(self):
        with self.assertRaises(TableError) as cm:
            self.t.value("rho", {"material": "beta_metal"})
        self.assertIn("not available", cm.exception.message)

    def test_unknown_key_suggests(self):
        with self.assertRaises(TableError) as cm:
            self.t.value("k", {"material": "alpha_metl"})
        self.assertIn("alpha_metal", cm.exception.fix)
        with self.assertRaises(TableError):
            self.t.value("k", {})                 # missing key
        with self.assertRaises(TableError):
            self.t.value("k", {"colour": "x"})    # not a key column
        with self.assertRaises(TableError):
            self.t.value("zzz", {"material": "alpha_metal"})

    def test_unverified_rows_excluded_by_default(self):
        self.assertEqual(self.t.choices(), ["alpha_metal", "beta_metal"])
        self.assertIn("gamma_guess", self.t.choices(include_unverified=True))
        with self.assertRaises(TableError) as cm:
            self.t.value("k", {"material": "gamma_guess"})
        self.assertIn("UNVERIFIED", cm.exception.message)
        r = self.t.lookup({"material": "gamma_guess"}, include_unverified=True)
        self.assertEqual(r["confidence"], "unverified")
        self.assertEqual(self.t.describe()["unverified_rows_hidden"], 1)

    def test_linear_interpolation(self):
        r = self.c.lookup({"group": "lin"}, "350 K", ["y"])
        self.assertAlmostEqual(r["values"]["y"]["value"], 700.0, places=12)
        self.assertIn("linear interpolation", r["method"])
        self.assertEqual(len(r["citations"]), 2)          # both bracketing rows are cited
        self.assertAlmostEqual(self.c.value("y", {"group": "lin"}, "76.85 degC"), 700.0, places=9)
        self.assertEqual(self.c.value("y", {"group": "lin"}, 400), 800.0)          # exact row
        self.assertEqual(self.c.value("label", {"group": "lin"}, 350), "same")     # equal text either side

    def test_log_interpolation(self):
        d = table_data(CURVE, interpolation="log")
        t = Table(d)
        self.assertAlmostEqual(t.value("y", {"group": "exp"}, 2), 100.0, places=9)

    def test_column_interp_override(self):
        d = table_data(CURVE)
        d["columns"]["y"]["interp"] = "none"
        t = Table(d)
        with self.assertRaises(TableError):
            t.value("y", {"group": "lin"}, 350)
        self.assertEqual(t.value("y", {"group": "lin"}, 300), 600.0)

    def test_no_extrapolation(self):
        with self.assertRaises(TableError) as cm:
            self.c.value("y", {"group": "lin"}, "600 K")
        self.assertIn("300 .. 500 K", cm.exception.message)
        self.assertIn("extrapolation is not allowed", cm.exception.message)
        with self.assertRaises(TableError):
            self.c.value("y", {"group": "lin"}, "290 K")

    def test_text_columns_not_interpolated(self):
        with self.assertRaises(TableError):
            self.c.value("label", {"group": "lin"}, 450)

    def test_interpolation_none_table(self):
        t = Table(table_data(CURVE, interpolation="none"))
        with self.assertRaises(TableError) as cm:
            t.value("y", {"group": "lin"}, 350)
        self.assertIn("must not be interpolated", cm.exception.message)

    def test_axis_needed_when_several_rows(self):
        with self.assertRaises(TableError) as cm:
            self.c.lookup({"group": "lin"})
        self.assertIn("give the axis value", cm.exception.message)

    def test_bad_axis_value(self):
        with self.assertRaises(TableError):
            self.c.value("y", {"group": "lin"}, "350 kg")
        with self.assertRaises(TableError):
            self.c.value("y", {"group": "lin"}, "350")          # strict: axis needs a unit when given as text

    def test_checks(self):
        d = table_data(CURVE, checks=[{"where": {"group": "lin"}, "at": "350 K", "column": "y", "expected": 700,
                                       "source": "hand: (600+800)/2 = 700"},
                                      {"where": {"group": "lin"}, "at": "350 K", "column": "y", "expected": 701,
                                       "source": "wrong on purpose"}])
        res = Table(d).run_checks()
        self.assertEqual([ok for ok, _ in res], [True, False])


class InCalculators(unittest.TestCase):
    def test_table_backed_choice_and_provenance(self):
        reg = Registry()
        reg.add_table(Table(SOLIDS))

        def fn(material, thickness):
            return {"k": get_table("testdom.solids").value("k", {"material": material}) / thickness}
        calc = make_calc(id="tbl", fn=fn,
                         inputs=[Input("material", table="testdom.solids", description="material"),
                                 Input("thickness", "m", "thickness", gt=0)],
                         outputs=[Output("k", "W/(m^2*K)", "conductance")],
                         golden=[Golden({"material": "alpha_metal", "thickness": "1 m"}, {"k": 100.0},
                                        source="hand: 100/1 = 100", kind="hand"),
                                 Golden({"material": "beta_metal", "thickness": "50 cm"}, {"k": 100.0},
                                        source="hand: 50/0.5 = 100", kind="hand")])
        reg.add_calculator(calc)
        self.assertTrue(all(o.passed for o in calc.run_goldens(reg)))
        res = calc.run({"material": "alpha metal", "thickness": "1 m"}, registry=reg)
        self.assertEqual(res["tables_used"][0]["table"], "testdom.solids")
        self.assertIn("Fixture Source A", res["tables_used"][0]["citations"][0])
        with self.assertRaises(Exception) as cm:
            calc.run({"material": "gamma_guess", "thickness": "1 m"}, registry=reg)
        self.assertIn("UNVERIFIED", str(cm.exception))
        schema = calc.json_schema(reg)
        self.assertEqual(schema["parameters"]["properties"]["material"]["enum"], ["alpha_metal", "beta_metal"])

    def test_get_table_uses_run_registry(self):
        reg = Registry()
        reg.add_table(Table(SOLIDS))
        with run_context(reg):
            self.assertIs(get_table("testdom.solids"), reg.tables["testdom.solids"])
            with self.assertRaises(NotFoundError):
                get_table("testdom.nope")


if __name__ == "__main__":
    unittest.main()
