"""Extra checks for the machine_elements domain: table data cross-checked against the defining formulas of the
standards (catches transcription errors), secondary-source spot checks, thread parsing, refusals and search."""
from __future__ import annotations

import math
import unittest

from engcalc.core import Registry, handle

DOM = "engcalc.domains.machine_elements"


def _reg():
    reg = Registry()
    reg.load_package(DOM)
    return reg


class TableIntegrity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = _reg()

    def t(self, name):
        return self.reg.tables[f"machine_elements.{name}"]

    def test_metric_stress_areas_match_iso_formula(self):
        """Shigley Table 8-1 At/Ar vs At = pi/4 (d - 0.938194 p)^2, Ar = pi/4 (d - 1.226869 p)^2 (3 sig. figs)."""
        n = 0
        for r in self.t("metric_threads").rows:
            if r["at"] is None:
                continue
            at = math.pi / 4 * (r["d"] - 0.938194 * r["p"]) ** 2
            ar = math.pi / 4 * (r["d"] - 1.226869 * r["p"]) ** 2
            with self.subTest(r["designation"]):
                self.assertAlmostEqual(r["at"] / at, 1.0, delta=0.008)
                self.assertAlmostEqual(r["ar"] / ar, 1.0, delta=0.008)
            n += 1
        self.assertGreaterEqual(n, 40)

    def test_metric_designations_consistent(self):
        for r in self.t("metric_threads").rows:
            with self.subTest(r["designation"]):
                self.assertEqual(r["designation"], f"{r['size']}x{r['p']:g}")
                self.assertEqual(r["size"], f"M{r['d']:g}")
                self.assertLess(r["p"], 0.3 * r["d"])

    def test_unified_numbered_sizes_follow_asme_rule(self):
        for r in self.t("unified_threads").rows:
            if r["size"].startswith("#"):
                with self.subTest(r["size"]):
                    self.assertAlmostEqual(r["d"], 0.060 + 0.013 * int(r["size"][1:]), places=9)

    def test_unified_stress_areas_match_shigley_table_8_2(self):
        # Shigley 10e Table 8-2 printed values: (size, tpi) -> At in^2
        printed = {("1/4", 20): 0.0318, ("1/4", 28): 0.0364, ("5/16", 18): 0.0524, ("3/8", 16): 0.0775,
                   ("1/2", 13): 0.1419, ("1/2", 20): 0.1599, ("#10", 32): 0.0200, ("1", 8): 0.606}
        d = {r["size"]: r["d"] for r in self.t("unified_threads").rows}
        for (size, tpi), at in printed.items():
            with self.subTest(size=size, tpi=tpi):
                self.assertAlmostEqual(math.pi / 4 * (d[size] - 0.9743 / tpi) ** 2 / at, 1.0, delta=0.003)

    def _bands(self, rows):
        return sorted(rows, key=lambda r: r["to"])

    def test_iso286_it_grades_follow_tolerance_factor_rule(self):
        """ISO 286-1: IT = k i, i = 0.45 D^(1/3) + 0.001 D (D = geometric mean of the band); k = 7, 10, 16, 25, 40,
        64, 100, 160, 250, 400, 640, 1000 for IT5..IT16. ISO rounding makes the table differ by up to ~10 %."""
        k = {5: 7, 6: 10, 7: 16, 8: 25, 9: 40, 10: 64, 11: 100, 12: 160, 13: 250, 14: 400, 15: 640, 16: 1000}
        rows = self._bands(self.t("iso286_it_grades").rows)
        for r in rows:
            if r["over"] < 3:
                continue
            dm = math.sqrt(r["over"] * r["to"])
            i = 0.45 * dm ** (1 / 3) + 0.001 * dm
            for g, kk in k.items():
                with self.subTest(band=r["band"], grade=g):
                    self.assertAlmostEqual(r[f"it{g}"] / (kk * i), 1.0, delta=0.12)
        for a, b in zip(rows, rows[1:]):
            self.assertEqual(a["to"], b["over"])
            for g in k:
                self.assertLess(a[f"it{g}"], b[f"it{g}"])
        for r in rows:
            for g in range(5, 16):
                self.assertLess(r[f"it{g}"], r[f"it{g + 1}"])

    def test_iso286_shaft_deviations_follow_formulae(self):
        """ISO 286-1 fundamental-deviation formulae on the main bands (sub-bands share c..n values)."""
        rows = self._bands(self.t("iso286_shaft_deviations").rows)
        it = {r["to"]: r for r in self.t("iso286_it_grades").rows}
        main_edges = [3, 6, 10, 18, 30, 50, 80, 120, 180, 250, 315, 400]

        def main_band(r):
            for lo, hi in zip([0] + main_edges, main_edges):
                if lo <= r["over"] and r["to"] <= hi:
                    return lo, hi
            raise AssertionError(r)

        for r in rows:
            lo, hi = main_band(r)
            if lo < 3:
                continue
            dmain = math.sqrt(lo * hi)
            itr = it[hi]
            checks = {"d": -16 * dmain ** 0.44, "e": -11 * dmain ** 0.41, "f": -5.5 * dmain ** 0.41,
                      "g": -2.5 * dmain ** 0.34, "k": 0.6 * dmain ** (1 / 3), "n": 5 * dmain ** 0.34}
            for col, val in checks.items():
                with self.subTest(band=r["band"], col=col):
                    self.assertLessEqual(abs(r[col] - val), max(1.0, 0.05 * abs(val)))
            with self.subTest(band=r["band"], col="m"):
                self.assertEqual(r["m"], itr["it7"] - itr["it6"])
            with self.subTest(band=r["band"], col="p"):
                self.assertTrue(0 <= r["p"] - itr["it7"] <= 5)
            with self.subTest(band=r["band"], col="r"):
                self.assertLessEqual(abs(r["r"] - math.sqrt(r["p"] * r["s"])), max(1.5, 0.02 * r["r"]))
            self.assertEqual(r["h"], 0)
            if r["over"] >= 50:
                dsub = math.sqrt(r["over"] * r["to"])
                with self.subTest(band=r["band"], col="s"):
                    self.assertLessEqual(abs(r["s"] - (itr["it7"] + 0.4 * dsub)), max(1.0, 0.02 * r["s"]))
                with self.subTest(band=r["band"], col="u"):
                    self.assertLessEqual(abs(r["u"] - (itr["it7"] + dsub)), max(1.0, 0.02 * r["u"]))
        for a, b in zip(rows, rows[1:]):
            self.assertEqual(a["to"], b["over"])

    def test_band_tables_are_contiguous(self):
        for name in ("iso2768_linear", "din6885_parallel_keys"):
            rows = self._bands(self.t(name).rows)
            for a, b in zip(rows, rows[1:]):
                with self.subTest(name, band=b["band"]):
                    self.assertEqual(a["to"], b["over"])

    def test_clearance_holes_are_ordered(self):
        for r in self.t("iso273_clearance_holes").rows:
            d = float(r["size"][1:])
            with self.subTest(r["size"]):
                self.assertTrue(d < r["fine"] < r["medium"] < r["coarse"])

    def test_iso898_classes_ordered(self):
        for r in self.t("iso898_property_classes").rows:
            with self.subTest(r["property_class"]):
                self.assertTrue(r["sp"] < r["sy"] < r["sut"] or r["property_class"] in ("4.6", "5.6"))
                self.assertLess(r["sp"], r["sut"])


class CadRulesSecondary(unittest.TestCase):
    """local-harness CAD_RULES.md 12.4 (ISO 286 via SimplyBearings / AMES, conf S) spot checks, in um."""
    CAD = {  # band upper size -> class -> (upper, lower)
        6: {"H7": (12, 0), "g6": (-4, -12), "h6": (0, -8), "f7": (-10, -22), "k6": (9, 1), "n6": (16, 8),
            "p6": (20, 12), "s6": (27, 19)},
        10: {"H7": (15, 0), "g6": (-5, -14), "h6": (0, -9), "f7": (-13, -28), "k6": (10, 1), "n6": (19, 10),
             "p6": (24, 15), "s6": (32, 23)},
        18: {"H7": (18, 0), "g6": (-6, -17), "h6": (0, -11), "f7": (-16, -34), "k6": (12, 1), "n6": (23, 12),
             "p6": (29, 18), "s6": (39, 28)},
        30: {"H7": (21, 0), "g6": (-7, -20), "h6": (0, -13), "f7": (-20, -41), "k6": (15, 2), "n6": (28, 15),
             "p6": (35, 22), "s6": (48, 35)},
        50: {"H7": (25, 0), "g6": (-9, -25), "h6": (0, -16), "f7": (-25, -50), "k6": (18, 2), "n6": (33, 17),
             "p6": (42, 26), "s6": (59, 43)},
    }

    def test_limits_match_cad_rules_table(self):
        reg = _reg()
        for size, classes in self.CAD.items():
            for cls, (up, lo) in classes.items():
                with self.subTest(size=size, cls=cls):
                    r = reg.run("machine_elements.iso286_tolerance_limits", {"size": f"{size} mm",
                                                                            "tolerance_class": cls})
                    self.assertAlmostEqual(r["outputs"]["upper_deviation"]["value"], up, places=9)
                    self.assertAlmostEqual(r["outputs"]["lower_deviation"]["value"], lo, places=9)


class Behaviour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = _reg()

    def run_(self, cid, inputs, **kw):
        return self.reg.run(f"machine_elements.{cid}", inputs, **kw)

    def test_thread_designation_variants(self):
        for text, d, p in (("M10 x 1.25", 10, 1.25), ("m8", 8, 1.25), ("M10" + chr(0xD7) + "1.5", 10, 1.5),
                           ("M12*1.5", 12, 1.5)):
            with self.subTest(text):
                r = self.run_("metric_thread_geometry", {"thread": text})
                self.assertAlmostEqual(r["outputs"]["d"]["value"], d)
                self.assertAlmostEqual(r["outputs"]["p"]["value"], p)
        for text, d, tpi in (("#10-24 UNC", 0.19, 24), ("10-32", 0.19, 32), ("1-8", 1.0, 8), ("1 1/4-7", 1.25, 7),
                             ("1-1/4-7", 1.25, 7), ("3/8-16-2A", 0.375, 16), ("#1-64", 0.073, 64)):
            with self.subTest(text):
                r = self.run_("unified_thread_geometry", {"thread": text})
                self.assertAlmostEqual(r["outputs"]["d"]["value"], d, places=9)
                self.assertEqual(r["outputs"]["tpi"]["value"], tpi)

    def test_nonstandard_pitch_warns(self):
        r = self.run_("metric_thread_geometry", {"thread": "M10x0.9"})
        self.assertFalse(r["outputs"]["standard"]["value"])
        self.assertTrue(any("not a row" in w for w in r["warnings"]))

    def test_output_unit_conversion(self):
        r = self.run_("bolt_preload_from_class", {"thread": "M10", "property_class": "8.8", "connection": "reusable"},
                      output_units={"torque": "lbf*ft"})
        self.assertAlmostEqual(r["outputs"]["torque"]["value"], 50.45095 / 1.3558179483314004, places=4)

    def test_table_citations_are_attached(self):
        r = self.run_("clearance_hole_iso273", {"size": "M5"})
        self.assertEqual(r["tables_used"][0]["table"], "machine_elements.iso273_clearance_holes")
        self.assertIn("ISO 273", r["tables_used"][0]["citations"][0] + " ".join(r["citations"]))

    def test_unverified_rows_hidden(self):
        r = handle({"action": "run", "id": "machine_elements.clearance_hole_iso273", "inputs": {"size": "M18"}})
        self.assertFalse(r["ok"])
        self.assertIn("UNVERIFIED", r["error"]["message"] + r["error"].get("fix", ""))

    def test_refusals_carry_fix(self):
        bad = [("spur_gear_geometry", {"module": "2 mm", "pinion_teeth": 20, "gear_teeth": 50,
                                       "operating_center_distance": "60 mm"}),
               ("iso286_fit", {"size": "600 mm", "fit": "H7/g6"}),
               ("ball_bearing_equivalent_load", {"radial_load": "1 kN", "axial_load": "10 N", "static_rating": "10 kN"}),
               ("bolt_stiffness", {"thread": "M12", "bolt_length": "60 mm", "grip": "25 mm"})]
        for cid, inputs in bad:
            with self.subTest(cid):
                r = handle({"action": "run", "id": f"machine_elements.{cid}", "inputs": inputs})
                self.assertFalse(r["ok"])
                self.assertTrue(r["error"]["fix"])

    def test_fit_type_classification(self):
        cases = {"H7/g6": "clearance", "H7/k6": "transition", "H7/s6": "interference", "H7/h6": "clearance"}
        for fit, kind in cases.items():
            with self.subTest(fit):
                r = self.run_("iso286_fit", {"size": "25 mm", "fit": fit})
                self.assertEqual(r["outputs"]["fit_type"]["value"], kind)

    def test_iso286_fit_feeds_press_fit(self):
        fit = self.run_("iso286_fit", {"size": "25 mm", "fit": "H7/s6"})
        inter = fit["outputs"]["max_interference"]["value"]
        self.assertAlmostEqual(inter, 0.048, places=9)       # s6 es = +48 um, H7 EI = 0
        r = self.run_("press_fit_lame", {"diameter": "25 mm", "hub_outer_diameter": "50 mm",
                                         "interference": f"{inter} mm", "shaft_modulus": "207 GPa",
                                         "shaft_poisson": 0.3, "hub_modulus": "207 GPa", "hub_poisson": 0.3,
                                         "length": "20 mm", "friction": 0.15})
        # same-material closed form p = E delta (do^2 - d^2) / (2 d do^2)
        p = 207000 * 0.048 * (2500 - 625) / (2 * 25 * 2500)
        self.assertAlmostEqual(r["outputs"]["pressure"]["value"], p, places=9)

    def test_belt_inverse_is_consistent(self):
        a = self.run_("belt_drive_geometry", {"large_diameter": "160 mm", "small_diameter": "40 mm",
                                              "center_distance": "300 mm"})
        b = self.run_("belt_drive_geometry", {"large_diameter": "160 mm", "small_diameter": "40 mm",
                                              "belt_length": f"{a['outputs']['belt_length']['value']} mm"})
        self.assertAlmostEqual(b["outputs"]["center_distance"]["value"], 300.0, places=6)

    def test_barth_si_forms_match_us_forms(self):
        """Shigley 10e Eqs. 14-4/14-5 (V in ft/min) vs the SI forms 14-6 the calculator uses (V in m/s): the SI
        constants are rounded conversions (600 ft/min = 3.048 m/s, ...), so both must agree to ~0.2 %. Catches a
        dropped square root (e.g. shaved/ground Kv = sqrt((78 + sqrt V)/78))."""
        us = {"cast_iron_cast_profile": lambda f: (600 + f) / 600, "cut_or_milled": lambda f: (1200 + f) / 1200,
              "hobbed_or_shaped": lambda f: (50 + math.sqrt(f)) / 50,
              "shaved_or_ground": lambda f: math.sqrt((78 + math.sqrt(f)) / 78)}
        for manuf, kv_us in us.items():
            for v in (0.5, 2.0, 10.0, 25.0):              # pitch-line velocity, m/s (d = 60 mm)
                with self.subTest(manuf=manuf, v=v):
                    r = self.run_("lewis_bending_stress", {"tangential_load": "1 kN", "speed": f"{v / 0.03!r} rad/s",
                                                           "teeth": 20, "module": "3 mm", "face_width": "30 mm",
                                                           "manufacture": manuf})
                    self.assertAlmostEqual(r["outputs"]["pitch_line_velocity"]["value"], v, places=9)
                    self.assertAlmostEqual(r["outputs"]["velocity_factor"]["value"] / kv_us(v / 0.00508), 1.0,
                                           delta=2e-3)

    def test_drive_center_distance_refusals(self):
        """Pitch circles that touch or overlap (C <= (D + d)/2) must be refused, open belts included."""
        bad = [("belt_drive_geometry", {"large_diameter": "200 mm", "small_diameter": "100 mm",
                                        "center_distance": "149.9 mm"}),
               ("belt_drive_geometry", {"large_diameter": "200 mm", "small_diameter": "100 mm",
                                        "center_distance": "149.9 mm", "crossed": True}),
               ("timing_belt_drive", {"pitch": "2 mm", "small_pulley_teeth": 20, "large_pulley_teeth": 60,
                                      "center_distance": "25 mm"}),
               ("roller_chain_drive", {"chain": "ANSI_40", "small_sprocket_teeth": 17, "large_sprocket_teeth": 34,
                                       "center_distance": "103 mm", "small_sprocket_speed": "100 rpm"}),
               ("spur_gear_geometry", {"module": "2 mm", "pinion_teeth": 20, "gear_teeth": 50,
                                       "operating_center_distance": "71.5 mm"})]
        for cid, inputs in bad:
            with self.subTest(cid):
                r = handle({"action": "run", "id": f"machine_elements.{cid}", "inputs": inputs})
                self.assertFalse(r["ok"])
                self.assertEqual(r["error"]["type"], "RangeError")
                self.assertTrue(r["error"]["fix"])
        ok = self.run_("belt_drive_geometry", {"large_diameter": "200 mm", "small_diameter": "100 mm",
                                               "center_distance": "150.1 mm"})
        self.assertGreater(ok["outputs"]["wrap_small"]["value"], 0)
        ok = self.run_("spur_gear_geometry", {"module": "2 mm", "pinion_teeth": 20, "gear_teeth": 50,
                                              "operating_center_distance": "71.4 mm"})
        self.assertGreaterEqual(ok["outputs"]["contact_ratio"]["value"], 1.0)

    def test_power_screw_self_locking_consistent_with_lower_torque(self):
        for f in (0.05, 0.1, 0.2, 0.3):
            r = self.run_("power_screw_torque", {"major_diameter": "20 mm", "pitch": "4 mm", "thread_form": "acme",
                                                 "friction": f, "load": "1 kN"})
            with self.subTest(f=f):
                self.assertEqual(r["outputs"]["self_locking"]["value"], r["outputs"]["lower_torque"]["value"] > 0)


class Search(unittest.TestCase):
    QUERIES = {
        "bolt tightening torque M10 class 8.8": "bolt_preload_from_class",
        "clearance hole for M3 screw": "clearance_hole_iso273",
        "tap drill size": "tap_drill_size",
        "H7 g6 fit": "iso286_fit",
        "compression spring rate": "helical_spring_rate_stress",
        "bearing life L10": "bearing_life_from_rating",
        "GT2 timing belt": "timing_belt_drive",
        "key size for shaft": "parallel_key_size_din6885",
        "planetary gear speeds": "planetary_gear_speeds",
        "thread stripping": "thread_stripping_strength",
        "lewis bending stress gear": "lewis_bending_stress",
        "roller chain sprocket links": "roller_chain_drive",
    }

    def test_typical_questions_find_the_calculator(self):
        reg = _reg()
        for q, cid in self.QUERIES.items():
            with self.subTest(q):
                res = reg.search(q, limit=3)
                self.assertEqual(res["match"], "strong")
                self.assertIn(f"machine_elements.{cid}", [x["id"] for x in res["results"]])


if __name__ == "__main__":
    unittest.main()
