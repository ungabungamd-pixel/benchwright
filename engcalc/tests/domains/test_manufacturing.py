"""Extra tests for the manufacturing domain (all goldens also run in tests/test_golden_all.py). These check the
contract, inverse/round-trip consistency of the solve-for calculators, table integrity and provenance, and the
single-tool API behaviour (units, refusals)."""
from __future__ import annotations

import json
import math
import os
import unittest

from engcalc.core import Registry, check_registry, handle
from engcalc.domains.manufacturing import fdm, machining, plastics, sheet_metal, tolerance

DOM = "engcalc.domains.manufacturing"
TABLE_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "engcalc", "domains", "manufacturing", "tables")


def _reg() -> Registry:
    reg = Registry()
    reg.load_package("engcalc.domains.materials")   # filament densities come from materials.fdm_filaments
    reg.load_package(DOM)
    return reg


def _table(name: str) -> dict:
    with open(os.path.join(TABLE_DIR, name + ".json"), encoding="utf-8") as f:
        return json.load(f)


def _run(cid: str, **inputs) -> dict:
    r = handle({"action": "run", "id": "manufacturing." + cid, "inputs": inputs})
    if not r.get("ok"):
        raise AssertionError(f"{cid} failed: {r}")
    return {k: v["value"] for k, v in r["outputs"].items()}


class ManufacturingContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = _reg()

    def test_domain_loads_and_all_goldens_pass(self):
        self.assertNotIn("manufacturing", self.reg.load_errors)
        rep = check_registry(self.reg, domain="manufacturing")
        self.assertTrue(rep.ok, rep.text())
        self.assertGreaterEqual(rep.calculators, 40)
        self.assertEqual(rep.tables, 6)

    def test_every_calculator_has_two_value_goldens_citations_and_assumptions(self):
        for c in self.reg.calculators.values():
            if c.domain != "manufacturing":
                continue
            with self.subTest(c.id):
                self.assertGreaterEqual(len([g for g in c.golden if g.raises is None]), 2)
                self.assertTrue(c.citations)
                self.assertTrue(c.assumptions)
                for g in c.golden:
                    self.assertTrue(g.source.strip())
                    if g.kind == "hand" and g.raises is None:
                        self.assertIn("=", g.source)


class RoundTrips(unittest.TestCase):
    """Solve-for calculators must be exact inverses of themselves."""

    def test_cutting_speed_rpm_inverse(self):
        n = machining.cutting_speed_rpm.compute(diameter=12.0, cutting_speed=180.0)["spindle_speed"]
        vc = machining.cutting_speed_rpm.compute(diameter=12.0, spindle_speed=n)["cutting_speed"]
        self.assertAlmostEqual(vc, 180.0, places=9)

    def test_shrinkage_inverse(self):
        m = plastics.shrinkage_compensation.compute(part_size=63.0, shrinkage=0.015)["mold_size"]
        s = plastics.shrinkage_compensation.compute(part_size=63.0, mold_size=m)["shrinkage"]
        self.assertAlmostEqual(s, 0.015, places=12)

    def test_taylor_inverse_and_fit(self):
        t = machining.taylor_tool_life.compute(taylor_n=0.3, taylor_c=350.0, cutting_speed=150.0)["tool_life"]
        v = machining.taylor_tool_life.compute(taylor_n=0.3, taylor_c=350.0, tool_life=t)["cutting_speed"]
        self.assertAlmostEqual(v, 150.0, places=9)
        t2 = machining.taylor_tool_life.compute(taylor_n=0.3, taylor_c=350.0, cutting_speed=220.0)["tool_life"]
        fit = machining.taylor_constants_from_tests.compute(speed_1=150.0, life_1=t, speed_2=220.0, life_2=t2)
        self.assertAlmostEqual(fit["taylor_n"], 0.3, places=9)
        self.assertAlmostEqual(fit["taylor_c"], 350.0, places=6)

    def test_bend_then_k_factor_recovers_k(self):
        for k in (0.3, 0.42, 0.5):
            for angle in (30.0, 90.0, 135.0):
                bd = sheet_metal.bend_allowance.compute(thickness=1.5, inside_radius=2.0, k_factor=k,
                                                        bend_angle=angle)["bend_deduction"]
                kk = sheet_metal.k_factor_from_test_bend.compute(flange_a=40.0, flange_b=25.0,
                                                                 flat_length=65.0 - bd, bend_angle=angle,
                                                                 thickness=1.5, inside_radius=2.0)["k_factor"]
                self.assertAlmostEqual(kk, k, places=9)

    def test_flat_length_matches_sum_of_single_bends(self):
        args = dict(thickness=2.0, inside_radius=3.0, k_factor=0.38)
        bd1 = sheet_metal.bend_allowance.compute(bend_angle=90.0, **args)["bend_deduction"]
        bd2 = sheet_metal.bend_allowance.compute(bend_angle=45.0, **args)["bend_deduction"]
        flat = sheet_metal.sheet_flat_length.compute(flanges=[30.0, 50.0, 20.0], bend_angles=[90.0, 45.0],
                                                     **args)["flat_length"]
        self.assertAlmostEqual(flat, 100.0 - bd1 - bd2, places=9)

    def test_snap_fit_strain_deflection_inverse(self):
        common = dict(length=18.0, width=6.0, thickness=1.6, secant_modulus=2100.0, mu=0.4, angle=25.0,
                      design="tapered_half", resin=None, frequent_disassembly=False, plastic=None,
                      same_material=False)
        y = plastics.snap_fit_cantilever.compute(strain=0.025, deflection=None, **common)["deflection"]
        e = plastics.snap_fit_cantilever.compute(strain=None, deflection=y, **common)["strain"]
        self.assertAlmostEqual(e, 0.025, places=12)

    def test_scallop_inverse(self):
        h = machining.ballnose_scallop.compute(tool_diameter=8.0, stepover=0.6, scallop_height=None)["scallop_height"]
        ae = machining.ballnose_scallop.compute(tool_diameter=8.0, stepover=None, scallop_height=h)["stepover"]
        self.assertAlmostEqual(ae, 0.6, places=9)

    def test_surface_finish_inverse(self):
        ra = machining.turning_surface_finish.compute(feed=0.15, nose_radius=0.8, target_ra=None)["ra"]
        f = machining.turning_surface_finish.compute(feed=None, nose_radius=0.8, target_ra=ra)["feed"]
        self.assertAlmostEqual(f, 0.15, places=12)

    def test_chip_thinning_inverse(self):
        h = machining.milling_chip_thickness.compute(cutter_diameter=12.0, radial_depth=1.2, feed_per_tooth=0.08,
                                                     target_chip_thickness=None)["max_chip_thickness"]
        fz = machining.milling_chip_thickness.compute(cutter_diameter=12.0, radial_depth=1.2, feed_per_tooth=None,
                                                      target_chip_thickness=h)["feed_per_tooth"]
        self.assertAlmostEqual(fz, 0.08, places=12)

    def test_polygon_tolerance_mode_meets_tolerance(self):
        for d, tol in ((3.0, 0.01), (25.0, 0.005), (100.0, 0.1)):
            r = fdm.polygon_hole_compensation.compute(diameter=d, segments=None, chord_tolerance=tol)
            self.assertLessEqual(r["chordal_error"], tol * (1 + 1e-12))
            fewer = fdm.polygon_hole_compensation.compute(diameter=d, segments=r["segments"] - 1,
                                                          chord_tolerance=None)
            self.assertGreater(fewer["chordal_error"], tol)

    def test_flow_speed_inverse(self):
        q = fdm.fdm_extrusion_flow.compute(layer_height=0.28, line_width=0.5, print_speed=120.0,
                                           volumetric_flow=None)["volumetric_flow"]
        v = fdm.fdm_extrusion_flow.compute(layer_height=0.28, line_width=0.5, print_speed=None,
                                           volumetric_flow=q)["print_speed"]
        self.assertAlmostEqual(v, 120.0, places=9)


class PhysicalConsistency(unittest.TestCase):
    def test_drilling_torque_equals_lip_force_model(self):
        # Sandvik Pc = fn*vc*Dc*kc/240e3 is the same as M = kc*D^2*fn/8 (two lips, chip width D/2, feed fn/2)
        r = machining.drilling_power.compute(diameter=14.0, spindle_speed=900.0, cutting_speed=None, feed=0.25,
                                             point_angle=140.0, kc=2200.0, material=None, rake_angle=0.0)
        self.assertAlmostEqual(r["torque"], 2200.0 * 14.0 ** 2 * 0.25 / 8.0 / 1000.0, places=9)

    def test_turning_torque_two_ways(self):
        r = machining.turning_power.compute(diameter=60.0, spindle_speed=700.0, cutting_speed=None, depth_of_cut=1.0,
                                            feed=0.3, entering_angle=90.0, kc=1800.0, material=None,
                                            rake_angle=0.0, efficiency=1.0)
        self.assertAlmostEqual(r["torque"], r["net_power"] * 30e3 / (math.pi * 700.0), places=9)

    def test_rss_never_exceeds_worst_case(self):
        r = tolerance.tolerance_stack_statistical.compute(nominals=[10.0, 20.0, 5.0, 4.0], directions=[1, -1, 1, 1],
                                                          tol_plus=[0.1, 0.2, 0.05, 0.3],
                                                          tol_minus=[0.05, 0.2, 0.05, 0.0], tolerance_sigma=3.0)
        self.assertLessEqual(r["rss_tolerance"], r["worst_case_tolerance"])
        self.assertLessEqual(r["mrss_tolerance"], r["worst_case_tolerance"])
        self.assertAlmostEqual(sum(r["contributions_percent"]), 100.0, places=9)

    def test_capability_ppm_symmetry(self):
        r = tolerance.process_capability.compute(mean=0.0, std_dev=1.0, lsl=-2.0, usl=2.0)
        self.assertAlmostEqual(r["ppm_below"], r["ppm_above"], places=9)
        self.assertAlmostEqual(r["yield_percent"], 100.0 - r["ppm_total"] / 1e4, places=9)

    def test_cooling_time_scales_with_thickness_squared(self):
        args = dict(geometry="plate", alpha=0.1, t_melt=240.0, t_mold=60.0, t_eject=95.0, criterion="centerline")
        t1 = plastics.molding_cooling_time.compute(thickness=2.0, **args)["cooling_time"]
        t2 = plastics.molding_cooling_time.compute(thickness=4.0, **args)["cooling_time"]
        self.assertAlmostEqual(t2 / t1, 4.0, places=9)


class TableIntegrity(unittest.TestCase):
    def test_every_row_has_source_and_locator(self):
        for name in ("kc1_material_groups", "snap_fit_friction", "snap_fit_permissible_strain", "min_bend_radius",
                     "punch_die_clearance", "weld_thermal_efficiency"):
            t = _table(name)
            for r in t["rows"]:
                with self.subTest(table=name, row=r[t["key"][0]]):
                    self.assertIn(r["source"], t["sources"])
                    self.assertTrue(r["locator"].strip())

    def test_kc1_values_physically_ordered(self):
        rows = {r["material"]: r for r in _table("kc1_material_groups")["rows"]}
        self.assertLess(rows["aluminum_wrought_non_hardenable"]["kc1"], rows["steel_nonalloy_lowc_annealed"]["kc1"])
        self.assertLess(rows["steel_nonalloy_lowc_annealed"]["kc1"], rows["stainless_austenitic_duplex"]["kc1"])
        self.assertLess(rows["stainless_austenitic_duplex"]["kc1"], rows["hrsa_ni_co_based_annealed"]["kc1"])
        for r in rows.values():
            if r["mc"] is not None:
                self.assertTrue(0.1 < r["mc"] < 0.4, r["material"])

    def test_friction_ranges_ordered(self):
        for r in _table("snap_fit_friction")["rows"]:
            self.assertLess(r["mu_min"], r["mu_max"], r["plastic"])

    def test_unverified_rows_hidden_by_default(self):
        r = handle({"action": "run", "id": "manufacturing.min_bend_radius",
                    "inputs": {"thickness": "1 mm", "material": "titanium"}})
        self.assertFalse(r["ok"])


class ApiBehaviour(unittest.TestCase):
    def test_sfm_and_inch_diameter_convert(self):
        out = _run("cutting_speed_rpm", diameter="0.5 in", cutting_speed="400 ft/min")
        self.assertAlmostEqual(out["spindle_speed"], 400 * 12 / (math.pi * 0.5), places=6)

    def test_feed_in_inch_per_rev(self):
        out = _run("turning_power", diameter="2 in", spindle_speed="600 rpm", depth_of_cut="0.05 in",
                   feed="0.008 in/rev", kc="2000 N/mm^2")
        vc = math.pi * 50.8 * 600 / 1000
        self.assertAlmostEqual(out["mrr"], vc * 1.27 * 0.2032, places=6)

    def test_bare_number_for_length_refused(self):
        r = handle({"action": "run", "id": "manufacturing.bend_allowance",
                    "inputs": {"thickness": 2, "inside_radius": "2 mm", "bend_angle": "90 deg", "k_factor": 0.4}})
        self.assertFalse(r["ok"])

    def test_percent_input_for_fraction(self):
        out = _run("shrinkage_compensation", part_size="100 mm", shrinkage="0.6 %")
        self.assertAlmostEqual(out["mold_size"], 100 / 0.994, places=9)

    def test_infill_given_as_bare_percentage_number_is_refused_with_hint(self):
        r = handle({"action": "run", "id": "manufacturing.infill_cellular_scaling",
                    "inputs": {"relative_density": 20, "solid_modulus": "2 GPa", "solid_strength": "40 MPa",
                               "architecture": "open_cell_foam"}})
        self.assertFalse(r["ok"])
        self.assertIn("%", r["error"]["fix"])

    def test_snap_fit_resin_and_friction_tables(self):
        out = _run("snap_fit_cantilever", length="19 mm", width="9.5 mm", thickness="3.28 mm", resin="makrolon_pc",
                   secant_modulus="1815 MPa", plastic="pc", same_material=True, angle="30 deg", design="tapered_half")
        self.assertAlmostEqual(out["strain"], 0.04, places=12)
        self.assertAlmostEqual(out["mu_used"], 0.6, places=12)

    def test_search_finds_manufacturing(self):
        r = handle({"action": "search", "query": "3d printer max volumetric flow print speed"})
        self.assertEqual(r["match"], "strong")
        self.assertEqual(r["results"][0]["id"], "manufacturing.fdm_extrusion_flow")


def _full(cid: str, **inputs) -> dict:
    return handle({"action": "run", "id": "manufacturing." + cid, "inputs": inputs})


class VerifierRegressions(unittest.TestCase):
    """Findings of the domain verifier: each case below was wrong or misleading before the fix."""

    def test_chvorinov_mold_constant_units_follow_the_exponent(self):
        # n = 1.5 with B in min/in^1.5: t = 2*0.5^1.5 = 0.70711 min (was refused)
        out = _run("chvorinov_solidification", volume="10 in^3", surface_area="20 in^2",
                   mold_constant="2 min/in^1.5", exponent=1.5)
        self.assertAlmostEqual(out["solidification_time"], 2 * 0.5 ** 1.5, places=12)
        self.assertEqual(out["mold_constant_unit"], "min/cm^1.5")
        # same B stated in min/cm^1.5 gives the same time
        out2 = _run("chvorinov_solidification", volume="10 in^3", surface_area="20 in^2",
                    mold_constant=f"{out['mold_constant']!r} min/cm^1.5", exponent=1.5)
        self.assertAlmostEqual(out2["solidification_time"], out["solidification_time"], places=12)
        # n = 2: inch input converts exactly (2 min/in^2, V/A = 0.5 in -> 0.5 min)
        self.assertAlmostEqual(_run("chvorinov_solidification", volume="10 in^3", surface_area="20 in^2",
                                    mold_constant="2 min/in^2")["solidification_time"], 0.5, places=12)

    def test_chvorinov_mismatched_b_refused(self):
        # B in time/length^2 with n = 1.5 used to be converted with the n = 2 factor (37 % low, no warning)
        r = _full("chvorinov_solidification", volume="10 in^3", surface_area="20 in^2", mold_constant="2 min/in^2",
                  exponent=1.5)
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"]["type"], "DimensionError")
        self.assertIn("reference casting", r["error"]["fix"])

    def test_chvorinov_b_output_cannot_be_mislabelled(self):
        # B fitted with n = 1.5 is min/cm^1.5: converting it to min/in^2 must be refused, not silently done
        r = handle({"action": "run", "id": "manufacturing.chvorinov_solidification",
                    "inputs": {"volume": "500 cm^3", "surface_area": "400 cm^2", "ref_time": "1.5 min",
                               "ref_volume": "100 cm^3", "ref_area": "150 cm^2", "exponent": 1.5},
                    "output_units": {"mold_constant": "min/in^2"}})
        self.assertFalse(r["ok"])

    def test_extruder_flow_percent_output(self):
        out = _run("extruder_calibration", current_value="100 %", expected="0.45 mm", measured="0.48 mm")
        self.assertAlmostEqual(out["new_value"], 0.9375, places=12)
        self.assertAlmostEqual(out["new_flow_percent"], 93.75, places=10)

    def test_filament_table_density_warns_low_confidence(self):
        r = _full("filament_length_mass", filament_diameter="1.75 mm", material="pla_bambu_basic", length="100 m")
        self.assertTrue(r["ok"])
        self.assertTrue(any("LOW-confidence" in w and "density" in w for w in r.get("warnings", [])), r)
        r2 = _full("filament_length_mass", filament_diameter="1.75 mm", density="1.24 g/cm^3", length="100 m")
        self.assertNotIn("warnings", r2)

    def test_springback_overbend_past_180_warns(self):
        r = _full("sheet_springback", inside_radius="20 mm", thickness="1 mm", yield_strength="300 MPa",
                  modulus="200 GPa", bend_angle="175 deg")
        self.assertTrue(r["ok"])
        # hand: x = 0.03, Ri/Rf = 0.910108, Rf = 21.97541, Ks = 41/44.95082 = 0.912108, 175/Ks = 191.86 deg
        self.assertAlmostEqual(r["outputs"]["overbend_angle"]["value"], 191.863, places=2)
        self.assertTrue(any("NOT achievable" in w for w in r.get("warnings", [])), r)
        r90 = _full("sheet_springback", inside_radius="10 mm", thickness="1 mm", yield_strength="300 MPa",
                    modulus="200 GPa", bend_angle="90 deg")
        self.assertNotIn("warnings", r90)

    def test_k_factor_message_matches_check(self):
        a = math.radians(90.0)
        bd = 2 * math.tan(a / 2) * 4.0 - a * (2.0 + 0.55 * 2.0)          # test bend implying K = 0.55
        r = _full("k_factor_from_test_bend", flange_a="50 mm", flange_b="30 mm", flat_length=f"{80 - bd!r} mm",
                  bend_angle="90 deg", thickness="2 mm", inside_radius="2 mm")
        self.assertTrue(r["ok"])
        self.assertAlmostEqual(r["outputs"]["k_factor"]["value"], 0.55, places=9)
        bad = _full("k_factor_from_test_bend", flange_a="25 mm", flange_b="25 mm", flat_length="46 mm",
                    bend_angle="90 deg", thickness="1 mm", inside_radius="1 mm")
        self.assertFalse(bad["ok"])
        self.assertIn("0 < K <= 0.6", bad["error"]["message"])


if __name__ == "__main__":
    unittest.main()
