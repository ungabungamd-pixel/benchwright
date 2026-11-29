"""The _template domain must always be a passing example of the full contract."""
from __future__ import annotations

import unittest

from engcalc.core import check_registry

from .helpers import template_registry


class Template(unittest.TestCase):
    def setUp(self):
        self.reg = template_registry()

    def test_all_goldens_and_checks_pass(self):
        rep = check_registry(self.reg)
        self.assertTrue(rep.ok, rep.text())
        self.assertEqual(rep.calculators, 3)
        self.assertEqual(rep.tables, 2)

    def test_each_calculator_meets_contract_minimums(self):
        for c in self.reg.calculators.values():
            with self.subTest(c.id):
                value_goldens = [g for g in c.golden if g.raises is None]
                self.assertGreaterEqual(len(value_goldens), 2)
                self.assertTrue(any(g.raises for g in c.golden), "template shows an error golden too")
                self.assertTrue(c.citations and c.assumptions and c.formula)

    def test_incropera_example_1_1(self):
        """Incropera 7e Example 1.1: q'' = 2833 W/m^2, q = 1700 W."""
        # wall 0.5 m x 1.2 m = 0.6 m^2; surfaces 1400 K and 1150 K -> dT = 250 K; L = 0.15 m; k = 1.7 W/(m*K)
        r = self.reg.run("template.plane_wall_conduction",
                         {"k": "1.7 W/(m*K)", "area": "0.6 m^2", "thickness": "0.15 m", "delta_t": "250 K"})
        self.assertAlmostEqual(r["outputs"]["q"]["value"], 1700.0, places=9)
        self.assertEqual(r["outputs"]["heat_flux"]["text"], "2833.3 W/m^2")

    def test_table_provenance_in_result(self):
        r = self.reg.run("template.wall_conduction_material",
                         {"material": "stainless_aisi304", "area": "1 m^2", "thickness": "1 m", "delta_t": "1 K"})
        self.assertEqual(r["outputs"]["k_used"]["value"], 14.9)
        self.assertIn("AISI 304", r["tables_used"][0]["citations"][0])

    def test_interpolated_result_is_medium_confidence(self):
        r = self.reg.run("template.air_properties", {"t": "325 K"})
        self.assertEqual(r["confidence"], "medium")
        self.assertEqual(r["tables_used"][0]["confidence"], "medium")
        self.assertIn("interpolation", r["tables_used"][0]["method"])


if __name__ == "__main__":
    unittest.main()
