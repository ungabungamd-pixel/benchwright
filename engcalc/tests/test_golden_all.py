"""Runs EVERY golden test of EVERY production calculator and every table check. Domain builders do not
need to write anything here: adding Golden(...) entries to a calculator is enough."""
from __future__ import annotations

import unittest

from engcalc.core import Registry, check_registry


class AllGoldens(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = Registry().load_all(strict=True)     # any contract violation fails here, loudly

    def test_goldens(self):
        rep = check_registry(self.reg)
        for g in rep.goldens:
            with self.subTest(f"{g.calculator} golden[{g.index}]"):
                self.assertTrue(g.passed, f"{g.message} (source: {g.source})")

    def test_table_checks(self):
        rep = check_registry(self.reg)
        for tid, ok, msg in rep.table_checks:
            with self.subTest(tid):
                self.assertTrue(ok, msg)

    def test_every_calculator_has_two_cited_value_goldens(self):
        for cid, c in self.reg.calculators.items():
            with self.subTest(cid):
                vg = [g for g in c.golden if g.raises is None]
                self.assertGreaterEqual(len(vg), 2)
                self.assertTrue(all(g.source.strip() for g in vg))

    def test_every_table_row_is_cited(self):
        for tid, t in self.reg.tables.items():
            for i, row in enumerate(t.rows):
                with self.subTest(f"{tid} row {i}"):
                    self.assertTrue(t.citation(row).text())


if __name__ == "__main__":
    unittest.main()
