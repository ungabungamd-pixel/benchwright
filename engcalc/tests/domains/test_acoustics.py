"""Extra tests for the acoustics domain (stdlib unittest only).

1. The domain is loaded ON ITS OWN (strict), so its goldens and table checks run even if another domain is
   temporarily broken.
2. Independent cross-checks of the transcribed tables against their defining formulas: IEC 61672-1 Table 3 vs
   the Annex E analytic weightings, ISO 9613-2 Table 2 vs the ISO 9613-1 absorption formula, ISO 717-1 spectra
   normalization and reference curve vs the ASTM E413 contour, OSHA Table G-16a vs T = 8/2^((L-90)/5), and the
   NR-50 curve rounding check.
3. Physics properties: Delany-Bazley similarity scaling, Eyring <= Sabine, Millington = Eyring for uniform
   absorption, +6 dB per doubling of mass, rating shifts (STC, Rw) under a uniform +1 dB, room-mode ordering.
4. Refusals: malformed / out-of-range inputs give EngCalcError subclasses, never an internal error.
5. Search routes typical questions to this domain with a strong match; the single-tool API works with mixed units.
"""
from __future__ import annotations

import math
import unittest

from engcalc.core import Registry, check_registry, handle
from engcalc.core.context import run_context
from engcalc.domains.acoustics import _num as N
from engcalc.domains.acoustics import absorbers as AB
from engcalc.domains.acoustics import rooms as RM
from engcalc.domains.acoustics import transmission as TR

PKG = "engcalc.domains.acoustics"


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = Registry()
        cls.reg.load_package(PKG, strict=True)

    def run_in(self, calc, **values):
        with run_context(self.reg):
            return calc.compute(**values)

    def api(self, cid, inputs, **kw):
        return handle({"action": "run", "id": cid, "inputs": inputs, **kw}, registry=self.reg)

    def table(self, tid):
        return self.reg.tables[tid]


class IsolatedGoldens(_Base):
    def test_domain_loads_and_all_goldens_pass(self):
        rep = check_registry(self.reg, domain="acoustics")
        self.assertTrue(rep.ok, rep.text())
        self.assertGreaterEqual(rep.calculators, 52)
        self.assertEqual(rep.tables, 8)

    def test_every_calculator_has_cited_value_goldens(self):
        for cid, c in self.reg.calculators.items():
            with self.subTest(cid):
                self.assertGreaterEqual(len([g for g in c.golden if g.raises is None]), 2)
                self.assertTrue(c.citations and c.assumptions and c.formula)
                self.assertNotEqual(c.confidence, "unverified")


class TableCrossChecks(_Base):
    def test_iec61672_table_matches_annex_e_formula(self):
        t = self.table("acoustics.frequency_weightings")
        rows = sorted(t.rows, key=lambda r: r["frequency"])
        self.assertEqual(len(rows), 34)
        for i, r in enumerate(rows):
            fe = 1000.0 * 10.0 ** (0.1 * (i - 20))          # exact base-ten mid-frequency
            with self.subTest(f=r["frequency"]):
                self.assertLess(abs(N.weight_a(fe) - r["a"]), 0.051)
                self.assertLess(abs(N.weight_c(fe) - r["c"]), 0.051)
        self.assertAlmostEqual(N.weight_a(1000.0), 0.0, delta=0.002)
        self.assertAlmostEqual(N.weight_c(1000.0), 0.0, delta=0.002)

    def test_octave_flags(self):
        t = self.table("acoustics.frequency_weightings")
        octs = sorted(r["frequency"] for r in t.rows if r["octave_band"])
        self.assertEqual(octs, [16, 31.5, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000])

    def test_iso9613_table_matches_formula(self):
        t = self.table("acoustics.air_attenuation_iso9613")
        bands = [63, 125, 250, 500, 1000, 2000, 4000, 8000]
        for r in t.rows:
            for i, b in enumerate(bands):
                fe = 1000.0 * 10.0 ** (0.3 * (i - 4))
                a = N.iso9613_alpha_db_per_m(fe, r["temperature"] + 273.15, r["humidity"], 101.325)[0] * 1000.0
                tab = r[f"a{b}"]
                tol = 0.51 if tab >= 100 else 0.06     # half a rounding unit (+ margin for x.x5 boundary cases)
                with self.subTest(t=r["temperature"], rh=r["humidity"], band=b):
                    self.assertLess(abs(a - tab), tol)

    def test_iso717_spectra_are_normalized_and_reference_matches_astm_contour(self):
        t = self.table("acoustics.iso717_airborne")
        rows = sorted(t.rows, key=lambda r: r["frequency"])
        for col in ("spectrum_c", "spectrum_ctr"):
            total = 10 * math.log10(sum(10 ** (r[col] / 10) for r in rows))
            self.assertLess(abs(total), 0.02, col)
        stc = {r["frequency"]: r["contour"] for r in self.table("acoustics.stc_contour").rows}
        for r in rows:
            if r["frequency"] in stc:
                self.assertEqual(r["reference"], stc[r["frequency"]] + 52)

    def test_iso717_spectrum1_is_a_weighted_pink_noise(self):
        rows = sorted(self.table("acoustics.iso717_airborne").rows, key=lambda r: r["frequency"])
        aw = {r["frequency"]: r["a"] for r in self.table("acoustics.frequency_weightings").rows}
        for r in rows:
            self.assertLess(abs((aw[r["frequency"]] - 10.0) - r["spectrum_c"]), 0.51, r["frequency"])

    def test_osha_table_matches_formula(self):
        for r in self.table("acoustics.osha_reference_duration").rows:
            self.assertAlmostEqual(r["duration"], 8.0 / 2 ** ((r["level"] - 90) / 5.0), places=12)

    def test_nr50_curve_rounds_to_published_values(self):
        t = self.table("acoustics.nr_coefficients")
        got = [math.floor(r["a"] + 50 * r["b"] + 0.5 + 1e-9) for r in sorted(t.rows, key=lambda r: r["frequency"])][1:]
        self.assertEqual(got, [75, 66, 59, 54, 50, 47, 45, 44])

    def test_nc_curves_monotonic(self):
        rows = sorted(self.table("acoustics.nc_curves").rows, key=lambda r: r["nc"])
        for b in (63, 125, 250, 500, 1000, 2000, 4000, 8000):
            col = [r[f"l{b}"] for r in rows]
            self.assertEqual(col, sorted(col), b)
        for r in rows:   # every curve falls with frequency
            vals = [r[f"l{b}"] for b in (63, 125, 250, 500, 1000, 2000, 4000, 8000)]
            self.assertEqual(vals, sorted(vals, reverse=True), r["nc"])

    def test_absorption_coefficients_in_range(self):
        for r in self.table("acoustics.absorption_coefficients").rows:
            for b in (125, 250, 500, 1000, 2000, 4000):
                self.assertTrue(0 < r[f"a{b}"] < 1, (r["material"], b))


class Physics(_Base):
    def test_delany_bazley_similarity_scaling(self):
        # alpha depends only on X = rho f / sigma and k d: (sigma, d, f) ~ (2 sigma, d/2, 2 f)
        for sigma, d, f in [(10000, 0.05, 500), (8000, 0.1, 300), (30000, 0.03, 1500)]:
            a = self.run_in(AB.porous_absorber_delany_bazley, flow_resistivity=sigma, thickness=d, frequency=f,
                            air_gap=0.0, air_temperature=293.15)["alpha"]
            b = self.run_in(AB.porous_absorber_delany_bazley, flow_resistivity=2 * sigma, thickness=d / 2,
                            frequency=2 * f, air_gap=0.0, air_temperature=293.15)["alpha"]
            self.assertAlmostEqual(a, b, places=10)
            self.assertTrue(0.0 <= a <= 1.0)

    def test_delany_bazley_thicker_absorbs_more_at_low_frequency(self):
        al = [self.run_in(AB.porous_absorber_delany_bazley, flow_resistivity=15000, thickness=d, frequency=250,
                          air_gap=0.0, air_temperature=293.15)["alpha"] for d in (0.025, 0.05, 0.1)]
        self.assertEqual(al, sorted(al))

    def test_eyring_below_sabine_and_millington_equals_eyring_for_uniform_alpha(self):
        for a in (0.05, 0.2, 0.5, 0.8):
            kw = dict(volume=150.0, areas=[50.0, 80.0, 40.0], alphas=[a, a, a], extra_absorption=0.0,
                      air_attenuation=0.0, air_temperature=293.15)
            sab = self.run_in(RM.reverberation_time, method="sabine", **kw)["t60"]
            ey = self.run_in(RM.reverberation_time, method="eyring", **kw)["t60"]
            mi = self.run_in(RM.reverberation_time, method="millington_sette", **kw)["t60"]
            self.assertLess(ey, sab)
            self.assertAlmostEqual(mi, ey, places=12)

    def test_sabine_constant_is_0161_at_20c(self):
        self.assertAlmostEqual(RM._sabine_k(293.15), 0.161, delta=0.0005)

    def test_mass_law_six_db_per_doubling(self):
        def tl(m):
            return self.run_in(TR.mass_law_transmission_loss, frequency=1000.0, surface_density=m, density=None,
                               thickness=None, incidence="normal", rho_c=413.3)["tl"]
        self.assertAlmostEqual(tl(40.0) - tl(20.0), 20 * math.log10(2), delta=0.01)

    def test_stc_and_rw_shift_by_one_db(self):
        base = [20, 24, 27, 29, 33, 36, 38, 41, 43, 45, 47, 48, 49, 47, 46, 50]
        s1 = self.run_in(TR.stc_rating, tl=base)["stc"]
        s2 = self.run_in(TR.stc_rating, tl=[x + 1 for x in base])["stc"]
        self.assertEqual(s2, s1 + 1)
        r1 = self.run_in(TR.weighted_sound_reduction_index, r=base)
        r2 = self.run_in(TR.weighted_sound_reduction_index, r=[x + 1 for x in base])
        self.assertEqual(r2["rw"], r1["rw"] + 1)
        self.assertEqual((r2["c"], r2["ctr"]), (r1["c"], r1["ctr"]))

    def test_stc_fit_respects_both_rules(self):
        base = [18, 25, 22, 30, 35, 37, 40, 44, 46, 30, 49, 50, 52, 53, 55, 56]
        r = self.run_in(TR.stc_rating, tl=base)
        self.assertLessEqual(r["sum_deficiencies"], 32.0)
        self.assertLessEqual(r["max_deficiency"], 8.0)

    def test_room_modes_sorted_and_axial_count(self):
        r = self.run_in(RM.room_modes, length=6.0, width=4.5, height=2.7, f_max=120.0, air_temperature=293.15,
                        sound_speed=None)
        self.assertEqual(r["frequencies"], sorted(r["frequencies"]))
        c = N.c_air(293.15)
        expected_axial = sum(int(120.0 // (c / (2 * L))) for L in (6.0, 4.5, 2.7))
        self.assertEqual(r["axial_count"], expected_axial)

    def test_composite_with_identical_elements_equals_element(self):
        r = self.run_in(TR.composite_transmission_loss, areas=[3.0, 5.0, 2.0], tls=[40.0, 40.0, 40.0])
        self.assertAlmostEqual(r["tl"], 40.0, places=10)

    def test_dose_is_100_percent_at_reference_duration(self):
        from engcalc.domains.acoustics import criteria as CR
        for crit, lv in (("osha", 97.0), ("niosh", 91.0)):
            t = self.run_in(CR.permissible_exposure_time, level=lv, criterion=crit)["allowed_time"]
            d = self.run_in(CR.noise_exposure_dose, levels=[lv], durations=[t * 3600.0], criterion=crit,
                            threshold=None)
            self.assertAlmostEqual(d["dose"], 100.0, places=9)

    def test_sharp_single_panel_matches_bies_hansen_point_b(self):
        # Independent check against the Bies & Hansen 5th ed. design-chart point B, TL(f_c) = 20 lg(f_c m) +
        # 10 lg(eta) - 44 (a separately printed formula, not the Eq. 7.44 used in the code); the chart rounds
        # the constant, so agreement within 0.5 dB is expected for panels with TL0(f_c) well above 15 dB.
        for m, fc, eta in ((10.0, 2500.0, 0.01), (5.0, 4000.0, 0.03), (25.0, 1000.0, 0.005),
                           (15.0, 2000.0, 0.1)):
            with self.subTest(m=m, fc=fc, eta=eta):
                r = self.run_in(TR.single_panel_tl_sharp, frequency=fc, surface_density=m, critical_frequency=fc,
                                loss_factor=eta, rho_c=413.3)
                point_b = 20 * math.log10(fc * m) + 10 * math.log10(eta) - 44
                self.assertAlmostEqual(r["tl"], point_b, delta=0.5)
                # above f_c the damping-controlled line rises 9 dB/octave (20 lg f + 10 lg f)
                r2 = self.run_in(TR.single_panel_tl_sharp, frequency=2 * fc, surface_density=m,
                                 critical_frequency=fc, loss_factor=eta, rho_c=413.3)
                self.assertAlmostEqual(r2["tl"] - r["tl"], 30 * math.log10(2), delta=0.01)

    def test_osha_pel_and_action_level_use_their_own_thresholds(self):
        from engcalc.domains.acoustics import criteria as CR

        def dose(levels, hours):
            return self.run_in(CR.noise_exposure_dose, levels=levels, durations=[h * 3600.0 for h in hours],
                               criterion="osha", threshold=None)
        # 75 dB is below the 80 dB integration threshold of 1910.95(d)(2)(i): it must not push the TWA over 85
        r = dose([87.0, 75.0], [6.0, 2.0])
        self.assertLess(r["twa"], 85.0)
        self.assertFalse(r["action_level_reached"])
        self.assertIn("below the 85 dBA action level", r["status"])
        # the 85 dB part counts for the action level but not for the PEL (90 dB threshold): no PEL claim
        r = dose([95.0, 85.0], [3.0, 5.0])
        self.assertAlmostEqual(r["dose"], 106.25, places=9)
        self.assertAlmostEqual(r["dose_pel"], 75.0, places=9)
        self.assertFalse(r["exceeds_limit"])
        self.assertTrue(r["action_level_reached"])
        self.assertTrue(r["status"].startswith("within the OSHA PEL"))
        r = dose([100.0, 95.0], [4.0, 4.0])
        self.assertAlmostEqual(r["dose_pel"], 300.0, places=9)
        self.assertTrue(r["exceeds_limit"])
        self.assertTrue(r["status"].startswith("OVER the OSHA PEL"))

    def test_energy_sum_of_n_equal_levels(self):
        for n in (2, 3, 10):
            self.assertAlmostEqual(N.energy_sum([70.0] * n), 70.0 + 10 * math.log10(n), places=12)


class ApiAndRefusals(_Base):
    def test_mixed_units(self):
        a = self.api("acoustics.mass_law_transmission_loss",
                     {"frequency": "500 Hz", "surface_density": "2.048 lb/ft^2", "incidence": "field"})
        b = self.api("acoustics.mass_law_transmission_loss",
                     {"frequency": "0.5 kHz", "surface_density": "10 kg/m^2", "incidence": "field"})
        self.assertTrue(a["ok"] and b["ok"], (a, b))
        self.assertAlmostEqual(a["outputs"]["tl"]["value"], b["outputs"]["tl"]["value"], delta=0.01)

    def test_spl_input_accepts_pascal_and_db(self):
        a = self.api("acoustics.plane_wave_quantities", {"spl": "1 Pa"})
        b = self.api("acoustics.plane_wave_quantities", {"spl": "93.9794 dB"})
        self.assertAlmostEqual(a["outputs"]["p_rms"]["value"], b["outputs"]["p_rms"]["value"], delta=1e-5)

    def test_temperature_in_degf(self):
        r = self.api("acoustics.acoustic_wavelength", {"frequency": "1 kHz", "air_temperature": "68 degF"})
        self.assertTrue(r["ok"], r)
        self.assertAlmostEqual(r["outputs"]["sound_speed"]["value"], 343.2368, delta=1e-3)

    def test_table_material_input_and_provenance(self):
        r = self.api("acoustics.material_absorption", {"material": "Glass Heavy-Plate"})
        self.assertTrue(r["ok"], r)
        self.assertIn("tables_used", r)
        self.assertEqual(r["outputs"]["alpha_125"]["value"], 0.2)

    def test_rw_c_ctr_are_reported_in_db(self):
        r = self.api("acoustics.weighted_sound_reduction_index", {"r": ["40 dB"] * 16})
        self.assertTrue(r["ok"], r)
        for k in ("rw", "c", "ctr"):
            self.assertEqual(r["outputs"][k]["unit"], "dB")
            self.assertTrue(r["outputs"][k]["text"].endswith(" dB"), r["outputs"][k])

    def test_osha_threshold_input_is_refused_with_a_fix(self):
        r = self.api("acoustics.noise_exposure_dose", {"levels": ["95 dB"], "durations": ["8 h"],
                                                       "criterion": "osha", "threshold": "80 dB"})
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"]["type"], "InputError")
        self.assertIn("dose_pel", r["error"]["fix"])

    def test_dba_spelling_is_refused_with_a_fix(self):
        r = self.api("acoustics.combine_sound_levels", {"levels": ["85 dBA", "88 dBA"]})
        self.assertFalse(r["ok"])
        self.assertIn("dB", r["error"]["fix"] + r["error"]["message"])

    def test_db_paren_a_is_never_read_as_a_level(self):
        # the core parses 'dB(A)' as dB*ampere; acoustics inputs must refuse it rather than misread it
        for cid, inputs in [("acoustics.combine_sound_levels", {"levels": ["85 dB(A)"]}),
                            ("acoustics.plane_wave_quantities", {"spl": "85 dB(A)"}),
                            ("acoustics.distance_attenuation", {"level_1": "85 dB(A)", "distance_1": "1 m",
                                                                "distance_2": "2 m", "source_type": "point"})]:
            r = self.api(cid, inputs)
            self.assertFalse(r["ok"], cid)
            self.assertNotEqual(r["error"]["type"], "InternalError")

    def test_bad_inputs_never_crash(self):
        bad = [
            ("acoustics.reverberation_time", {"volume": "100 m^3", "areas": ["10 m^2"], "alphas": [0.1, 0.2]}),
            ("acoustics.reverberation_time", {"volume": 100, "areas": ["10 m^2"], "alphas": [0.1]}),
            ("acoustics.reverberation_time", {"volume": "-1 m^3", "areas": ["10 m^2"], "alphas": [0.1]}),
            ("acoustics.stc_rating", {"tl": "not a list"}),
            ("acoustics.stc_rating", {"tl": ["40 dB"] * 16 + ["1 m"]}),
            ("acoustics.barrier_attenuation", {"source_height": "1 m"}),
            ("acoustics.atmospheric_absorption", {"frequency": "1 kHz", "temperature": "-30 degC",
                                                  "humidity": "50 %"}),
            ("acoustics.atmospheric_absorption", {"frequency": "1 kHz", "temperature": "0 degC",
                                                  "humidity": "1 %"}),
            ("acoustics.porous_absorber_delany_bazley", {"flow_resistivity": "100 Pa*s/m^2", "thickness": "5 cm",
                                                         "frequency": "8 kHz"}),
            ("acoustics.noise_exposure_dose", {"levels": ["70 dB"], "durations": ["1 h"], "criterion": "osha",
                                               "threshold": "80 dB"}),
            ("acoustics.weighted_overall_level", {"frequencies": ["1 kHz"], "levels": ["80 dB"],
                                                  "weighting": "B"}),
            ("acoustics.room_modes", {"length": "5 m", "width": "4 m", "height": "3 m", "f_max": "5000 Hz"}),
            ("acoustics.helmholtz_resonator", {"cavity_volume": "0 L", "neck_radius": "1 cm",
                                               "neck_length": "1 cm", "outer_end": "flanged"}),
            ("acoustics.nc_rating", {"levels": ["40 dB"] * 7}),
            ("acoustics.expansion_chamber_muffler", {"frequency": "100 Hz", "chamber_length": "0.3 m",
                                                     "pipe_diameter": "5 cm", "chamber_area": "0.1 m^2"}),
            ("acoustics.subtract_background_noise", {"total_level": "60 dB", "background_level": "60 dB"}),
        ]
        for cid, inputs in bad:
            with self.subTest(cid=cid, inputs=inputs):
                r = self.api(cid, inputs)
                if r["ok"]:
                    # room_modes with a high f_max is allowed (truncated with a warning)
                    self.assertIn("warnings", r)
                    continue
                self.assertNotEqual(r["error"]["type"], "InternalError")
                self.assertTrue(r["error"]["message"])

    def test_room_modes_truncation_warns(self):
        r = self.api("acoustics.room_modes", {"length": "5 m", "width": "4 m", "height": "3 m", "f_max": "1000 Hz"})
        self.assertTrue(r["ok"], r)
        self.assertEqual(len(r["outputs"]["frequencies"]["value"]), 500)
        self.assertTrue(any("500" in w for w in r["warnings"]))


class Search(_Base):
    CASES = [
        ("add two noise levels in decibels", "acoustics.combine_sound_levels"),
        ("reverberation time of my room", "acoustics.reverberation_time"),
        ("sound transmission class of a wall", "acoustics.stc_rating"),
        ("mass law drywall transmission loss", "acoustics.mass_law_transmission_loss"),
        ("noise through wall to neighbour", "acoustics.receiving_room_level"),
        ("earplugs NRR", "acoustics.hearing_protector_nrr"),
        ("room modes of my studio", "acoustics.room_modes"),
        ("Helmholtz resonator bottle frequency", "acoustics.helmholtz_resonator"),
        ("noise barrier fence attenuation", "acoustics.barrier_attenuation"),
        ("air absorption of sound humidity", "acoustics.atmospheric_absorption"),
        ("muffler expansion chamber", "acoustics.expansion_chamber_muffler"),
        ("MEMS microphone dBFS", "acoustics.microphone_output_digital"),
        ("NC rating of HVAC noise", "acoustics.nc_rating"),
        ("noise enclosure for 3d printer", "acoustics.enclosure_insertion_loss"),
        ("how long can I be exposed to 100 dBA", "acoustics.permissible_exposure_time"),
        ("how many acoustic panels do I need", "acoustics.absorption_for_target_reverb"),
    ]

    def test_typical_questions_find_the_right_calculator(self):
        for q, cid in self.CASES:
            with self.subTest(q):
                r = handle({"action": "search", "query": q, "limit": 3}, registry=self.reg)
                self.assertEqual(r["match"], "strong", r)
                self.assertEqual(r["results"][0]["id"], cid)


if __name__ == "__main__":
    unittest.main()
