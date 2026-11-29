"""Extra tests for the materials domain (goldens run in tests/test_golden_all.py; these check data integrity,
the cross-table helpers, provenance and the single-tool API behaviour)."""
from __future__ import annotations

import json
import math
import os
import unittest

from engcalc.core import Registry, check_registry, handle

DOM = "engcalc.domains.materials"
TABLE_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "engcalc", "domains", "materials", "tables")


def _reg() -> Registry:
    reg = Registry()
    reg.load_package(DOM)
    return reg


def _rows(name: str) -> list[dict]:
    with open(os.path.join(TABLE_DIR, name + ".json"), encoding="utf-8") as f:
        return json.load(f)["rows"]


class MaterialsContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = _reg()

    def test_domain_loads_and_all_goldens_pass(self):
        self.assertEqual(self.reg.load_errors, {})
        rep = check_registry(self.reg)
        self.assertTrue(rep.ok, rep.text())
        self.assertGreaterEqual(len(self.reg.calculators), 18)
        self.assertEqual(len(self.reg.tables), 6)

    def test_every_calculator_has_two_value_goldens_with_sources(self):
        for c in self.reg.calculators.values():
            with self.subTest(c.id):
                vals = [g for g in c.golden if g.raises is None]
                self.assertGreaterEqual(len(vals), 2)
                for g in c.golden:
                    self.assertTrue(g.source.strip())


class TableIntegrity(unittest.TestCase):
    def test_metals_physically_consistent(self):
        for r in _rows("metals"):
            with self.subTest(r["material"]):
                self.assertLessEqual(r["yield_strength"], r["tensile_strength"])
                self.assertTrue(1.0 < r["density"] < 22.0)            # g/cm^3
                self.assertTrue(40 < r["youngs_modulus"] < 450)        # GPa
                self.assertTrue(5 < r["cte"] < 30)                     # um/(m*K)
                self.assertIn(r["basis"], ("typical", "minimum"))
                if r["poisson"] is not None:
                    self.assertTrue(0.2 < r["poisson"] < 0.5)

    def test_filaments_z_not_stronger_than_xy(self):
        for r in _rows("fdm_filaments"):
            with self.subTest(r["material"]):
                self.assertLessEqual(r["tensile_strength_z"], r["tensile_strength_xy"])
                self.assertTrue(0.9 < r["density"] < 1.5)

    def test_wood_each_species_has_green_and_dry_and_dry_is_stronger(self):
        rows = _rows("wood_clear")
        species = sorted({r["species"] for r in rows})
        for s in species:
            with self.subTest(s):
                g = [r for r in rows if r["species"] == s and r["moisture"] == "green"]
                d = [r for r in rows if r["species"] == s and r["moisture"] == "12%"]
                self.assertEqual((len(g), len(d)), (1, 1))
                self.assertGreater(d[0]["mor"], g[0]["mor"])
                self.assertGreater(d[0]["moe"], g[0]["moe"])
                self.assertGreater(d[0]["compression_parallel"], g[0]["compression_parallel"])

    def test_polymer_ranges_ordered(self):
        for r in _rows("polymers_bulk"):
            with self.subTest(r["material"]):
                for lo, hi in (("sg_min", "sg_max"), ("modulus_min", "modulus_max"), ("ts_min", "ts_max"),
                               ("elong_min", "elong_max")):
                    self.assertLessEqual(r[lo], r[hi])

    def test_cross_table_keys_are_unique(self):
        keys = []
        for t in ("metals", "fdm_filaments", "polymers_bulk", "nonmetals"):
            keys += [r["material"] for r in _rows(t)]
        self.assertEqual(len(keys), len(set(keys)))

    def test_wood_mp_keys_used_by_mapping_exist(self):
        from engcalc.domains.materials.wood import _MP_KEY
        mp_keys = {r["species"] for r in _rows("wood_mp")}
        wood_keys = {r["species"] for r in _rows("wood_clear")}
        for src, dst in _MP_KEY.items():
            self.assertIn(src, wood_keys)
            self.assertIn(dst, mp_keys)


class Helpers(unittest.TestCase):
    def test_choice_lists_match_tables(self):
        from engcalc.domains.materials._helpers import MATERIAL_CHOICES, WOOD_SPECIES
        expected = [r["material"] for t in ("metals", "fdm_filaments", "polymers_bulk", "nonmetals")
                    for r in _rows(t)]
        self.assertEqual(sorted(MATERIAL_CHOICES), sorted(expected))
        self.assertEqual(sorted(WOOD_SPECIES), sorted({r["species"] for r in _rows("wood_clear")}))

    def test_material_props_canonical_units(self):
        from engcalc.core.context import run_context
        from engcalc.domains.materials._helpers import material_props
        reg = _reg()
        with run_context(reg):
            v, _ = material_props("al_6061_t6", ["density", "youngs_modulus", "strength", "cte"])
            self.assertAlmostEqual(v["density"], 2700.0, places=9)
            self.assertAlmostEqual(v["youngs_modulus"], 68.9, places=12)
            self.assertAlmostEqual(v["strength"], 276.0, places=12)
            self.assertAlmostEqual(v["cte"], 23.6e-6, places=15)
            v, w = material_props("pla_bambu_basic", ["youngs_modulus"])
            self.assertAlmostEqual(v["youngs_modulus"], 2.68, places=12)
            self.assertTrue(any("X-Y" in x for x in w))


class ApiBehaviour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = _reg()

    def run_ok(self, cid, inputs, **kw):
        r = self.reg.run(cid, inputs, **kw)
        self.assertTrue(r["ok"])
        return r

    def test_lookup_attaches_row_citations(self):
        r = self.run_ok("materials.metal_properties", {"material": "al_7075_t6"})
        used = r["tables_used"]
        self.assertTrue(any("aerospacemetals.com" in c for u in used for c in u["citations"]))
        self.assertEqual(r["outputs"]["yield_strength"]["value"], 503)

    def test_steel_row_cites_both_shigley_and_callister(self):
        r = self.run_ok("materials.metal_properties", {"material": "steel_1045_cd"})
        cits = " ".join(c for u in r["tables_used"] for c in u["citations"])
        self.assertIn("Shigley", cits)
        self.assertIn("Callister", cits)
        self.assertEqual(r["tables_used"][0]["confidence"], "medium")

    def test_output_units_conversion(self):
        r = self.run_ok("materials.metal_properties", {"material": "al_6061_t6"},
                        output_units={"yield_strength": "ksi"})
        self.assertAlmostEqual(r["outputs"]["yield_strength"]["value"], 276 / 6.894757293168361, places=6)

    def test_thermal_stress_round_trip(self):
        a = self.run_ok("materials.thermal_stress", {"material": "steel_1018_cd", "delta_t": "40 K"})
        s = a["outputs"]["stress"]["value"]
        b = self.run_ok("materials.thermal_stress", {"material": "steel_1018_cd", "stress": f"{s} MPa"})
        self.assertAlmostEqual(b["outputs"]["delta_t"]["value"], 40.0, places=9)
        self.assertTrue(any("yield" in w for w in a["warnings"]))

    def test_filament_has_no_cte_gives_fix(self):
        res = handle({"action": "run", "id": "materials.thermal_expansion",
                      "inputs": {"material": "pla_bambu_basic", "length": "100 mm", "delta_t": "20 K"}})
        self.assertFalse(res["ok"])
        self.assertIn("cte", res["error"]["fix"])

    def test_degc_on_delta_input_is_a_difference(self):
        r = self.run_ok("materials.thermal_expansion", {"cte": "10 ppm/K", "length": "1 m", "delta_t": "25 degC"})
        self.assertAlmostEqual(r["outputs"]["delta_length"]["value"], 2.5e-4, places=15)

    def test_bare_number_length_refused(self):
        res = handle({"action": "run", "id": "materials.thermal_expansion",
                      "inputs": {"cte": "10 ppm/K", "length": 1, "delta_t": "25 K"}})
        self.assertFalse(res["ok"])

    def test_bimetal_symmetry(self):
        base = {"youngs_modulus_1": "200 GPa", "youngs_modulus_2": "70 GPa", "thickness_1": "1 mm",
                "thickness_2": "0.5 mm", "delta_t": "60 K", "length": "40 mm"}
        a = self.run_ok("materials.bimetal_strip_curvature", {**base, "cte_1": "12 ppm/K", "cte_2": "23 ppm/K"})
        swapped = {"youngs_modulus_1": "70 GPa", "youngs_modulus_2": "200 GPa", "thickness_1": "0.5 mm",
                   "thickness_2": "1 mm", "delta_t": "60 K", "length": "40 mm", "cte_1": "23 ppm/K",
                   "cte_2": "12 ppm/K"}
        b = self.run_ok("materials.bimetal_strip_curvature", swapped)
        self.assertTrue(math.isclose(a["outputs"]["curvature"]["value"], -b["outputs"]["curvature"]["value"],
                                     rel_tol=1e-12))

    def test_wood_moisture_monotonic(self):
        vals = [self.run_ok("materials.wood_moisture_adjustment",
                            {"species": "oak_white", "property": "mor", "moisture_content": f"{m} %"})
                ["outputs"]["value"]["value"] for m in (8, 10, 12, 16, 20, 24)]
        self.assertEqual(vals, sorted(vals, reverse=True))

    def test_lightweight_comparison_is_reciprocal(self):
        a = self.run_ok("materials.lightweight_material_comparison",
                        {"material_a": "al_7075_t6", "material_b": "petg_bambu_basic", "design": "plate_stiffness"})
        b = self.run_ok("materials.lightweight_material_comparison",
                        {"material_a": "petg_bambu_basic", "material_b": "al_7075_t6", "design": "plate_stiffness"})
        self.assertAlmostEqual(a["outputs"]["mass_ratio_b_to_a"]["value"] * b["outputs"]["mass_ratio_b_to_a"]["value"],
                               1.0, places=12)

    # ---- fixes from the verifier review (2026-11-27) ----------------------------------------------
    def test_lightweight_glass_stiffness_works_strength_needs_explicit_value(self):
        r = self.run_ok("materials.lightweight_material_comparison",
                        {"material_a": "al_6061_t6", "material_b": "glass_soda_lime", "design": "plate_stiffness"})
        self.assertAlmostEqual(r["outputs"]["mass_ratio_b_to_a"]["value"], 0.9210502, places=6)
        self.run_ok("materials.lightweight_material_comparison",
                    {"material_a": "glass_borosilicate_borofloat33", "material_b": "pmma_acrylic",
                     "design": "beam_stiffness"})
        res = handle({"action": "run", "id": "materials.lightweight_material_comparison",
                      "inputs": {"material_a": "glass_borosilicate_borofloat33", "material_b": "pmma_acrylic",
                                 "design": "plate_strength"}})
        self.assertFalse(res["ok"])
        self.assertIn("strength_a", res["error"]["fix"])          # the fix names an input this calculator has
        calc = self.reg.calculators["materials.lightweight_material_comparison"]
        self.assertIn("strength_a", [i.name for i in calc.inputs])
        ok = self.run_ok("materials.lightweight_material_comparison",
                         {"material_a": "glass_borosilicate_borofloat33", "material_b": "pmma_acrylic",
                          "design": "plate_strength", "strength_a": "25 MPa"})
        self.assertTrue(any("explicit strength_a" in w for w in ok["warnings"]))

    def test_lightweight_offers_only_materials_with_density(self):
        from engcalc.domains.materials.mechanics import LIGHTWEIGHT_CHOICES
        self.assertNotIn("fr4_isola_370hr", LIGHTWEIGHT_CHOICES)   # no tabulated density
        self.assertIn("glass_soda_lime", LIGHTWEIGHT_CHOICES)

    def test_lightweight_index_outputs_carry_their_unit(self):
        r = self.run_ok("materials.lightweight_material_comparison",
                        {"material_a": "al_6061_t6", "material_b": "steel_1020_hr", "design": "tie_stiffness"},
                        output_units={"index_a": "%"})
        self.assertEqual(r["outputs"]["index_a"]["value"], "25.519 MJ/kg (E/rho)")
        self.assertNotIn("%", r["outputs"]["index_a"]["value"])

    def test_fr4_cte_warns_in_plane_and_gives_z_axis_value(self):
        for cid, inputs in (("materials.thermal_expansion",
                             {"material": "fr4_isola_370hr", "length": "1.6 mm", "delta_t": "100 K"}),
                            ("materials.cte_mismatch", {"material_a": "fr4_isola_370hr", "material_b": "al_6061_t6",
                                                        "length": "100 mm", "delta_t": "50 K"}),
                            ("materials.thermal_stress", {"material": "fr4_isola_370hr", "delta_t": "40 K"})):
            with self.subTest(cid):
                r = self.run_ok(cid, inputs)
                w = " ".join(r["warnings"] or [])
                self.assertIn("IN-PLANE", w)
                self.assertIn("45 ppm/K", w)
                self.assertIn("230 ppm/K", w)
        # the z-axis value passed explicitly gives the thickness growth
        r = self.run_ok("materials.thermal_expansion", {"cte": "45 ppm/K", "length": "1.6 mm", "delta_t": "100 K"})
        self.assertAlmostEqual(r["outputs"]["delta_length"]["value"], 45e-6 * 1.6e-3 * 100, places=15)

    def test_nonmetals_laminate_z_cte_and_glass_isotropic(self):
        rows = {r["material"]: r for r in _rows("nonmetals")}
        fr4 = rows["fr4_isola_370hr"]
        self.assertGreater(fr4["cte_z"], fr4["cte"])
        self.assertGreater(fr4["cte_z_above_tg"], fr4["cte_z"])
        for g in ("glass_soda_lime", "glass_borosilicate_borofloat33"):
            self.assertIsNone(rows[g]["cte_z"])
        self.assertEqual(rows["glass_borosilicate_borofloat33"]["specific_heat"], 830)
        self.assertNotIn("cell_sources", rows["glass_borosilicate_borofloat33"])

    def test_brinell_lower_limits(self):
        res = handle({"action": "run", "id": "materials.uts_from_brinell_hardness",
                      "inputs": {"hardness_brinell": 5}})
        self.assertFalse(res["ok"])
        self.assertIn("steel", res["error"]["fix"])
        r = self.run_ok("materials.uts_from_brinell_hardness", {"hardness_brinell": 60, "material_class": "cast_iron"})
        self.assertTrue(any("ASTM A48" in w for w in r["warnings"]))
        r = self.run_ok("materials.uts_from_brinell_hardness", {"hardness_brinell": 200, "material_class": "cast_iron"})
        self.assertFalse(r.get("warnings"))
        from engcalc.domains.materials.mechanics import HB_MAX_STEEL, HB_MIN_STEEL
        self.assertAlmostEqual(HB_MIN_STEEL, 95.493, places=3)
        self.assertAlmostEqual(HB_MAX_STEEL, 653.45, places=2)

    def test_every_wood_density_formula_line_is_cited(self):
        calc = self.reg.calculators["materials.wood_density"]
        for line in calc.formula:
            self.assertRegex(line, r"\[\d+\]$")
        self.assertTrue(any("Ch. 4" in c.text() for c in calc.citations))

    def test_search_finds_materials_calculators(self):
        cases = {"PLA filament layer strength": "materials.filament_properties",
                 "6061 aluminum yield strength": "materials.metal_properties",
                 "douglas fir bending strength": "materials.wood_properties",
                 "bimetal strip curvature": "materials.bimetal_strip_curvature",
                 "rule of mixtures carbon fiber": "materials.rule_of_mixtures"}
        for q, cid in cases.items():
            with self.subTest(q):
                r = self.reg.search(q, limit=3)
                self.assertEqual(r["match"], "strong")
                self.assertIn(cid, [x["id"] for x in r["results"]])


if __name__ == "__main__":
    unittest.main()
