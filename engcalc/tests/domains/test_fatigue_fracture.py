"""Extra checks for the fatigue_fracture domain (the goldens run in test_golden_all): internal consistency of
curve-fit coefficient sets, closed-form vs numerical integration, rainflow invariants, search coverage."""
from __future__ import annotations

import json
import math
import random
import unittest

from engcalc.core import Registry, check_registry, handle
from engcalc.domains.fatigue_fracture import damage, fracture, notch


def reg():
    r = Registry()
    r.load_package("engcalc.domains.fatigue_fracture", strict=True)
    return r


class DomainLoads(unittest.TestCase):
    def test_all_goldens_and_checks(self):
        rep = check_registry(reg())
        self.assertTrue(rep.ok, rep.text())
        self.assertGreaterEqual(rep.calculators, 36)
        self.assertGreaterEqual(rep.tables, 11)


class KtFits(unittest.TestCase):
    SETS = {"shaft_shoulder": notch.SHAFT_SHOULDER, "shaft_u_groove": notch.SHAFT_U_GROOVE,
            "flat_fillet": notch.FLAT_FILLET, "flat_fillet_pilkey": notch.FLAT_FILLET_PILKEY,
            "flat_u_notch": notch.FLAT_U_NOTCH}

    def test_continuity_at_range_boundary(self):
        """Both coefficient sets must give nearly the same Kt at the shared h/r boundary (detects typos)."""
        for name, sets in self.SETS.items():
            for load, ranges in sets.items():
                for (lo1, hi1, c1), (lo2, hi2, c2) in zip(ranges, ranges[1:]):
                    self.assertEqual(hi1, lo2)
                    x = hi1
                    for t in (0.05, 0.1, 0.2, 0.3, 0.4, 0.5):
                        def kt(coef):
                            s = math.sqrt(x)
                            c = [a + b * s + cc * x for a, b, cc in coef]
                            return c[0] + c[1] * t + c[2] * t * t + c[3] * t ** 3
                        k1, k2 = kt(c1), kt(c2)
                        with self.subTest(set=name, load=load, two_h_over_d=t):
                            tol = 0.045 if (name, load) == ("shaft_u_groove", "bending") else 0.03
                            self.assertLess(abs(k1 - k2) / k2, tol, f"{k1} vs {k2}")

    def test_roark_and_pilkey_flat_fillet_sets_agree(self):
        for load in ("tension", "in_plane_bending"):
            for x in (0.2, 0.5, 1.0, 1.9, 3.0, 8.0, 15.0):
                for t in (0.1, 0.3, 0.5):
                    a = notch.kt_fit(notch.FLAT_FILLET, load, x, t, "r")
                    b = notch.kt_fit(notch.FLAT_FILLET_PILKEY, load, x, t, "p")
                    with self.subTest(load=load, x=x, t=t):
                        self.assertLess(abs(a - b) / a, 0.03)

    def test_kt_fits_not_far_below_one_in_range(self):
        for name, sets in self.SETS.items():
            for load, ranges in sets.items():
                lo, hi = ranges[0][0], ranges[-1][1]
                for x in (lo, (lo + hi) / 7, (lo + hi) / 2, hi):
                    for t in (0.02, 0.2, 0.5, 0.8):
                        with self.subTest(set=name, load=load, x=x, t=t):
                            self.assertGreater(notch.kt_fit(sets, load, x, t, name), 0.98)

    def test_calculator_clamps_kt_to_one(self):
        r = reg()
        out = r.run("fatigue_fracture.kt_shaft_shoulder_fillet", {"big_diameter": "10 mm", "small_diameter": "2 mm",
                                                                  "fillet_radius": "40 mm", "loading": "tension"})
        self.assertEqual(out["outputs"]["k_t"]["value"], 1.0)
        self.assertTrue(any("< 1" in w for w in out["warnings"]))

    def test_hole_fit_close_to_heywood_simple_formula(self):
        r = reg()
        for lam in (0.05, 0.1, 0.2, 0.3, 0.4, 0.5):
            res = r.run("fatigue_fracture.kt_plate_circular_hole",
                        {"hole_diameter": f"{lam * 100} mm", "plate_width": "100 mm"})
            heywood = 2.0 + (1.0 - lam) ** 3
            self.assertLess(abs(res["outputs"]["kt_net"]["value"] - heywood) / heywood, 0.02)


class FractureMechanics(unittest.TestCase):
    def test_finite_width_factors_reduce_to_infinite_plate(self):
        self.assertAlmostEqual(fracture.beta_of("center_crack_finite_width", 1e-6, 1.0), 1.0, places=9)
        self.assertAlmostEqual(fracture.beta_of("edge_crack_finite_width", 1e-6, 1.0), 1.12, places=5)
        self.assertAlmostEqual(fracture.beta_of("double_edge_crack_finite_width", 1e-6, 1.0), 1.122, places=5)

    def test_paris_numeric_matches_closed_form_for_small_cracks(self):
        r = reg()
        base = {"c_paris": 6.89e-12, "m_paris": 3.0, "delta_sigma": "80 MPa", "a_initial": "0.2 mm",
                "a_final": "1 mm"}
        closed = r.run("fatigue_fracture.paris_crack_growth_life", dict(base, beta=1.12))
        numeric = r.run("fatigue_fracture.paris_crack_growth_life",
                        dict(base, geometry="edge_crack_finite_width", width="1 m"))
        c, n = closed["outputs"]["cycles"]["value"], numeric["outputs"]["cycles"]["value"]
        self.assertLess(abs(c - n) / c, 2e-3)

    def test_paris_us_and_si_constants_agree(self):
        r = reg()
        base = {"material_class": "ferritic_pearlitic_steel", "delta_sigma": "100 MPa", "beta": 1.12,
                "a_initial": "1 mm", "a_final": "10 mm"}
        si = r.run("fatigue_fracture.paris_crack_growth_life", dict(base, c_units="si"))["outputs"]["cycles"]["value"]
        us = r.run("fatigue_fracture.paris_crack_growth_life", dict(base, c_units="us"))["outputs"]["cycles"]["value"]
        self.assertLess(abs(si - us) / si, 5e-3)

    def test_variable_beta_critical_size_meets_kic(self):
        r = reg()
        res = r.run("fatigue_fracture.paris_crack_growth_life",
                    {"material_class": "martensitic_steel", "delta_sigma": "150 MPa", "geometry":
                     "edge_crack_finite_width", "width": "40 mm", "a_initial": "1 mm", "k_ic": "60 MPa*m^0.5"})
        af = res["outputs"]["a_final_used"]["value"] / 1000.0
        k = fracture.beta_of("edge_crack_finite_width", af, 0.040) * 150 * math.sqrt(math.pi * af)
        self.assertAlmostEqual(k, 60.0, places=6)


class Rainflow(unittest.TestCase):
    def test_half_cycle_bookkeeping(self):
        rnd = random.Random(1234)
        for _ in range(200):
            seq = [rnd.uniform(-100, 100) for _ in range(rnd.randint(2, 60))]
            cyc, nrev = damage.rainflow_cycles(seq, repeating=False)
            self.assertAlmostEqual(sum(2 * c for _, _, c in cyc), max(nrev - 1, 0), places=9)

    def test_repeating_mode_gives_full_cycles_only(self):
        rnd = random.Random(99)
        for _ in range(200):
            seq = [rnd.uniform(-100, 100) for _ in range(rnd.randint(3, 60))]
            cyc, _ = damage.rainflow_cycles(seq, repeating=True)
            self.assertTrue(all(c == 1.0 for _, _, c in cyc))
            self.assertAlmostEqual(max(r for r, _, _ in cyc), max(seq) - min(seq), places=9)


class StressLife(unittest.TestCase):
    def test_reliability_factor_matches_table(self):
        r = reg()
        for rel, ke in ((90, 0.897), (95, 0.868), (99, 0.814), (99.9, 0.753), (99.99, 0.702), (99.999, 0.659),
                        (99.9999, 0.620)):
            out = r.run("fatigue_fracture.marin_reliability_factor", {"reliability": f"{rel} %"})
            self.assertAlmostEqual(out["outputs"]["k_e"]["value"], ke, delta=1.5e-3)

    def test_temperature_polynomial_close_to_table(self):
        r = reg()
        for t in range(70, 1001, 30):
            out = r.run("fatigue_fracture.marin_temperature_factor", {"temperature": f"{t} degF"})["outputs"]
            self.assertLess(abs(out["k_d_polynomial"]["value"] - out["k_d_table"]["value"]), 0.02)

    def test_sn_line_continuous_at_1000_and_1e6_cycles(self):
        r = reg()
        args = {"sut": "700 MPa", "s_e": "250 MPa", "f": 0.85}
        lo = r.run("fatigue_fracture.sn_curve_estimate", dict(args, n_cycles=999.999))["outputs"]["strength"]["value"]
        hi = r.run("fatigue_fracture.sn_curve_estimate", dict(args, n_cycles=1000))["outputs"]["strength"]["value"]
        self.assertAlmostEqual(lo, hi, delta=1e-3)
        self.assertAlmostEqual(hi, 0.85 * 700, places=6)
        e6 = r.run("fatigue_fracture.sn_curve_estimate", dict(args, n_cycles=1e6))["outputs"]["strength"]["value"]
        self.assertAlmostEqual(e6, 250.0, places=6)

    def test_strain_life_round_trip(self):
        r = reg()
        mat = {"e_modulus": "207 GPa", "sigma_f_prime": "1100 MPa", "b": -0.09, "eps_f_prime": 0.6, "c": -0.58}
        for rev in (20.0, 3e3, 1e5, 1e7):
            eps = r.run("fatigue_fracture.strain_life_coffin_manson", dict(mat, reversals=rev))
            back = r.run("fatigue_fracture.strain_life_coffin_manson",
                         dict(mat, strain_amplitude=eps["outputs"]["strain_amplitude_out"]["value"]))
            self.assertAlmostEqual(back["outputs"]["reversals_2n"]["value"] / rev, 1.0, places=6)

    def test_eurocode_curve_continuous_at_5e6(self):
        r = reg()
        dd = (2 / 5) ** (1 / 3) * 71
        a = r.run("fatigue_fracture.eurocode3_fatigue_resistance",
                  {"detail_category": "71", "stress_range": f"{dd * 1.0000001} MPa", "gamma_mf": 1.0,
                   "constant_amplitude": False})["outputs"]["cycles_to_failure"]["value"]
        b = r.run("fatigue_fracture.eurocode3_fatigue_resistance",
                  {"detail_category": "71", "stress_range": f"{dd * 0.9999999} MPa", "gamma_mf": 1.0,
                   "constant_amplitude": False})["outputs"]["cycles_to_failure"]["value"]
        self.assertAlmostEqual(a / 5e6, 1.0, places=5)
        self.assertAlmostEqual(b / 5e6, 1.0, places=5)

    def test_neuber_elastic_limit(self):
        r = reg()
        out = r.run("fatigue_fracture.neuber_notch_stress_strain",
                    {"kt": 2.5, "nominal_stress": "20 MPa", "e_modulus": "200 GPa", "k_prime": "5000 MPa",
                     "n_prime": 0.1})["outputs"]
        self.assertAlmostEqual(out["local_stress"]["value"], 50.0, places=6)


class DomainGuards(unittest.TestCase):
    """Sweeps that the goldens cannot cover: refusals must replace physically impossible answers."""

    def test_smith_dolan_never_returns_nonsense_in_compression(self):
        r = reg()
        rnd = random.Random(653)
        for _ in range(400):
            sut = rnd.uniform(100, 400)
            se = rnd.uniform(0.2, 0.6) * sut
            sm = -rnd.uniform(0.01, 1.5) * sut
            sa = rnd.uniform(0.05, 3.0) * abs(sm)
            args = {"sigma_a": f"{sa} MPa", "sigma_m": f"{sm} MPa", "s_e": f"{se} MPa", "sut": f"{sut} MPa"}
            with self.subTest(**args):
                if sa / abs(sm) < 1.0:
                    with self.assertRaises(Exception) as cm:
                        r.run("fatigue_fracture.brittle_fatigue_smith_dolan", args)
                    self.assertEqual(type(cm.exception).__name__, "RangeError")
                    self.assertIn("S_uc", cm.exception.fix)
                else:
                    out = r.run("fatigue_fracture.brittle_fatigue_smith_dolan", args)["outputs"]
                    s_a, s_m = out["s_a"]["value"], out["s_m"]["value"]
                    self.assertGreater(out["n"]["value"], 0.0)
                    self.assertTrue(-sut * (1 + 1e-9) <= s_m <= 0.0, s_m)
                    self.assertAlmostEqual(s_a, se + (se / sut - 1.0) * s_m, delta=1e-9 * sut)   # on Eq. (6-53)

    def test_smith_dolan_verifier_cases_refused(self):
        r = reg()
        for sa, sm in ((5.0, -20.0), (20.0, -60.0)):   # Ex. 6-13 material, |r| < 1
            with self.subTest(sa=sa, sm=sm), self.assertRaises(Exception) as cm:
                r.run("fatigue_fracture.brittle_fatigue_smith_dolan",
                      {"sigma_a": f"{sa} ksi", "sigma_m": f"{sm} ksi", "s_e": "12.6 ksi", "sut": "31 ksi"})
            self.assertEqual(type(cm.exception).__name__, "RangeError")

    def test_heywood_kf_never_below_one(self):
        r = reg()
        for nt in ("transverse_hole", "shoulder", "groove"):
            for kt in (1.1, 1.5, 2.0, 3.0, 5.0):
                for rad in (0.005, 0.02, 0.05, 0.1, 0.3, 1.0, 3.0):
                    for sut in (300.0, 450.0, 690.0, 1000.0, 1400.0):
                        args = {"kt": kt, "method": "heywood_steel", "notch_radius": f"{rad} mm",
                                "sut": f"{sut} MPa", "notch_type": nt}
                        with self.subTest(**args):
                            try:
                                out = r.run("fatigue_fracture.fatigue_notch_factor", args)["outputs"]
                            except Exception as e:  # noqa: BLE001
                                self.assertEqual(type(e).__name__, "RangeError")
                                self.assertIn("Kf = Kt", e.fix)
                                continue
                            self.assertGreaterEqual(out["k_f"]["value"], 1.0)
                            self.assertLessEqual(out["k_f"]["value"], kt)
                            self.assertTrue(0.0 <= out["q_used"]["value"] <= 1.0)

    def test_combined_peak_equals_brute_force_phase_sweep(self):
        r = reg()
        rnd = random.Random(655)
        for _ in range(150):
            v = {"sigma_bending_a": rnd.uniform(0, 200), "sigma_bending_m": rnd.uniform(-200, 200),
                 "sigma_axial_a": rnd.uniform(0, 100), "sigma_axial_m": rnd.uniform(-100, 100),
                 "tau_torsion_a": rnd.uniform(0, 80), "tau_torsion_m": rnd.uniform(-80, 80),
                 "kf_bending": rnd.uniform(1, 3), "kf_axial": rnd.uniform(1, 3), "kfs_torsion": rnd.uniform(1, 2.5)}
            args = {k: (f"{x} MPa" if not k.startswith("kf") else x) for k, x in v.items()}
            out = r.run("fatigue_fracture.combined_loading_fatigue_stresses", args)["outputs"]
            brute = 0.0
            for i in range(2001):                       # in-phase: every component at sin(wt) = s
                s = -1.0 + i / 1000.0
                sig = (v["kf_bending"] * (v["sigma_bending_m"] + s * v["sigma_bending_a"])
                       + v["kf_axial"] * (v["sigma_axial_m"] + s * v["sigma_axial_a"]))
                tau = v["kfs_torsion"] * (v["tau_torsion_m"] + s * v["tau_torsion_a"])
                brute = max(brute, math.sqrt(sig ** 2 + 3 * tau ** 2))
            with self.subTest(**args):
                self.assertAlmostEqual(out["sigma_vm_max"]["value"], brute, delta=1e-9 * max(brute, 1.0))
                self.assertLessEqual(out["sigma_vm_max"]["value"],
                                     out["sigma_vm_max_conservative"]["value"] * (1 + 1e-12))


class Api(unittest.TestCase):
    def test_bare_number_for_stress_is_refused(self):
        out = handle({"action": "run", "id": "fatigue_fracture.marin_surface_factor",
                      "inputs": {"finish": "machined", "sut": 520}}, registry=reg())
        self.assertIs(out["ok"], False, out)
        self.assertEqual(out["error"]["type"], "InputError", out)
        self.assertEqual(out["error"]["field"], "sut", out)
        ok = handle({"action": "run", "id": "fatigue_fracture.marin_surface_factor",
                     "inputs": {"finish": "machined", "sut": "520 MPa"}}, registry=reg())
        self.assertIs(ok["ok"], True, ok)

    def test_unverified_kic_rows_need_explicit_opt_in(self):
        r = reg()
        args = {"material": "steel_4340_sy860", "beta": 1.12, "stress": "500 MPa"}
        out = handle({"action": "run", "id": "fatigue_fracture.critical_crack_size", "inputs": args}, registry=r)
        self.assertIs(out["ok"], False, out)
        self.assertIn("UNVERIFIED", out["error"]["message"])
        opt = handle({"action": "run", "id": "fatigue_fracture.critical_crack_size", "inputs": args,
                      "include_unverified": True}, registry=r)
        self.assertIs(opt["ok"], True, opt)
        self.assertAlmostEqual(opt["outputs"]["k_ic_used"]["value"], 99.0)
        self.assertTrue(any("UNVERIFIED" in w for w in opt["warnings"]), opt.get("warnings"))
        self.assertEqual(r.table("fatigue_fracture.fracture_toughness_kic").choices(), [])

    def test_search_finds_domain_calculators(self):
        r = reg()
        for query, expect in (("goodman fatigue safety factor mean stress", "fluctuating_stress_safety_factors"),
                              ("rainflow cycle counting", "rainflow_count"),
                              ("stress intensity factor crack", "stress_intensity_factor"),
                              ("notch sensitivity fatigue notch factor", "fatigue_notch_factor"),
                              ("marin surface factor machined", "marin_surface_factor"),
                              ("paris law crack growth", "paris_crack_growth_life"),
                              ("stress concentration shaft shoulder fillet", "kt_shaft_shoulder_fillet")):
            hits = r.search(query, limit=5)
            ids = [h["id"] if isinstance(h, dict) else h.id for h in
                   (hits["results"] if isinstance(hits, dict) else hits)]
            with self.subTest(query=query):
                self.assertIn("fatigue_fracture." + expect, ids)

    def test_json_round_trip_is_ascii(self):
        r = reg()
        res = r.run("fatigue_fracture.endurance_limit_marin",
                    {"sut": "690 MPa", "finish": "machined", "loading": "bending", "diameter": "32 mm"})
        json.dumps(res).encode("ascii")


if __name__ == "__main__":
    unittest.main()
