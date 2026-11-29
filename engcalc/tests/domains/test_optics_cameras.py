"""Extra tests for the optics_cameras domain (stdlib unittest only).

1. The domain is loaded ON ITS OWN (strict), so its goldens and table checks run even if another domain is
   temporarily broken.
2. Cross-checks between calculators and physical identities: inverse problems (DOF <-> focus planning,
   FOV <-> focal length, projection <-> back-projection), limits (thick -> thin lens, two-lens system at zero
   gap = lenses in contact), conservation (R + T = 1), and agreement of independent routes to the same number.
3. Table sanity: V(lambda) shape, normal dispersion of every Sellmeier material.
4. Refusals: out-of-range and malformed inputs give an error with a fix, never an internal error.
5. Search routes typical questions to this domain with a strong match.
"""
from __future__ import annotations

import math
import unittest

from engcalc.core import Registry, check_registry, handle
from engcalc.core.context import run_context
from engcalc.domains.optics_cameras import camera as C
from engcalc.domains.optics_cameras import diffraction as DF
from engcalc.domains.optics_cameras import dispersion as DS
from engcalc.domains.optics_cameras import dof as D
from engcalc.domains.optics_cameras import exposure as E
from engcalc.domains.optics_cameras import geometric as G
from engcalc.domains.optics_cameras import illumination as IL
from engcalc.domains.optics_cameras import sensor as S
from engcalc.domains.optics_cameras import surveillance as SV

PKG = "engcalc.domains.optics_cameras"


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = Registry()
        cls.reg.load_package(PKG, strict=True)

    def run_in(self, calc, **values):
        with run_context(self.reg):
            return calc.compute(**values)

    def api(self, cid, inputs):
        return handle({"action": "run", "id": f"optics_cameras.{cid}", "inputs": inputs}, registry=self.reg)


class IsolatedGoldens(_Base):
    def test_domain_loads_and_all_goldens_pass(self):
        rep = check_registry(self.reg, domain="optics_cameras")
        self.assertEqual(rep.load_errors, {})
        self.assertGreaterEqual(rep.calculators, 65)
        self.assertGreaterEqual(rep.tables, 6)
        for g in rep.goldens:
            with self.subTest(f"{g.calculator} golden[{g.index}]"):
                self.assertTrue(g.passed, f"{g.message} (source: {g.source})")
        for tid, ok, msg in rep.table_checks:
            with self.subTest(tid):
                self.assertTrue(ok, msg)

    def test_every_calculator_has_two_value_goldens_and_an_error_or_published_one_somewhere(self):
        n_published = 0
        for cid, c in self.reg.calculators.items():
            vg = [g for g in c.golden if g.raises is None]
            self.assertGreaterEqual(len(vg), 2, cid)
            n_published += sum(g.kind in ("published", "standard") for g in c.golden)
        self.assertGreaterEqual(n_published, 5)

    def test_no_calculator_is_unverified(self):
        for cid, c in self.reg.calculators.items():
            self.assertNotEqual(c.confidence, "unverified", cid)


class GeometricCrossChecks(_Base):
    def test_thin_lens_round_trip(self):
        a = self.run_in(G.thin_lens_equation, focal_length=35.0, object_distance=820.0, image_distance=None)
        b = self.run_in(G.thin_lens_equation, focal_length=None, object_distance=820.0,
                        image_distance=a["image_distance"])
        self.assertAlmostEqual(b["focal_length"], 35.0, places=9)
        # Newton: x_o x_i = f^2
        self.assertAlmostEqual(a["newton_x_object"] * a["newton_x_image"], 35.0 ** 2, places=6)

    def test_thick_lens_tends_to_thin_lens(self):
        thin = self.run_in(G.lensmaker_equation, n_lens=1.6, r1=80.0, r2=-120.0, thickness=0.0, n_medium=1.0)
        thick = self.run_in(G.lensmaker_equation, n_lens=1.6, r1=80.0, r2=-120.0, thickness=1e-6, n_medium=1.0)
        self.assertAlmostEqual(thin["focal_length"], thick["focal_length"], places=5)
        # thin lens in air: 1/f = (n - 1)(1/R1 - 1/R2)
        self.assertAlmostEqual(1.0 / thin["focal_length"], 0.6 * (1 / 80.0 + 1 / 120.0), places=12)

    def test_zero_gap_system_equals_lenses_in_contact(self):
        sysm = self.run_in(G.thin_lens_system, focal_lengths=[75.0, -150.0, 300.0], separations=[0.0, 0.0])
        cont = self.run_in(G.thin_lenses_in_contact, focal_lengths=[75.0, -150.0, 300.0])
        self.assertAlmostEqual(sysm["effective_focal_length"], cont["focal_length"], places=9)
        self.assertAlmostEqual(sysm["back_focal_distance"], cont["focal_length"], places=9)

    def test_two_lens_system_matches_closed_form(self):
        f1, f2, d = 60.0, 40.0, 25.0
        r = self.run_in(G.thin_lens_system, focal_lengths=[f1, f2], separations=[d])
        self.assertAlmostEqual(r["effective_focal_length"], 1.0 / (1 / f1 + 1 / f2 - d / (f1 * f2)), places=9)
        self.assertAlmostEqual(r["back_focal_distance"], f2 * (d - f1) / (d - (f1 + f2)), places=9)

    def test_fresnel_45_degree_identity(self):
        # at 45 deg incidence r_p = r_s^2 exactly (sin(2a + 2b) = sin(2a - 2b) when 2a = 90 deg), so R_p = R_s^2
        for n2 in (1.33, 1.5, 1.7, 2.4):
            r = self.run_in(G.fresnel_reflectance, n1=1.0, n2=n2, angle_incidence=45.0)
            with self.subTest(n2=n2):
                self.assertAlmostEqual(r["reflectance_p"], r["reflectance_s"] ** 2, places=14)

    def test_fresnel_energy_conservation_and_brewster_geometry(self):
        for ang in (0.0, 20.0, 45.0, 70.0, 85.0):
            r = self.run_in(G.fresnel_reflectance, n1=1.0, n2=1.52, angle_incidence=ang)
            self.assertAlmostEqual(r["reflectance"] + r["transmittance"], 1.0, places=12)
            self.assertLessEqual(r["reflectance_p"], r["reflectance_s"] + 1e-15)
        b = self.run_in(G.fresnel_reflectance, n1=1.0, n2=1.52, angle_incidence=0.0)["brewster_angle"]
        t = self.run_in(G.snell_refraction, n1=1.0, n2=1.52, angle_incidence=b)["angle_refraction"]
        self.assertAlmostEqual(b + t, 90.0, places=9)    # reflected and refracted rays are perpendicular

    def test_critical_angle_matches_snell_grazing(self):
        tc = self.run_in(G.critical_angle, n_dense=1.49, n_rare=1.0)["critical_angle"]
        t2 = self.run_in(G.snell_refraction, n1=1.49, n2=1.0, angle_incidence=tc - 1e-7)["angle_refraction"]
        self.assertAlmostEqual(t2, 90.0, delta=0.05)

    def test_uncoated_ar_matches_fresnel_normal_incidence(self):
        ar = self.run_in(DS.antireflection_coating, n_substrate=1.7, n_coating=1.38, wavelength=600.0, n_medium=1.0)
        fr = self.run_in(G.fresnel_reflectance, n1=1.0, n2=1.7, angle_incidence=0.0)
        self.assertAlmostEqual(ar["reflectance_uncoated"], fr["reflectance"], places=12)
        self.assertLess(ar["reflectance"], ar["reflectance_uncoated"])

    def test_achromat_cancels_colour(self):
        r = self.run_in(DS.achromatic_doublet, focal_length=150.0, v1=64.17, v2=36.37)
        self.assertAlmostEqual(r["power1"] / 64.17 + r["power2"] / 36.37, 0.0, places=12)
        self.assertAlmostEqual(1.0 / r["f1"] + 1.0 / r["f2"], 1.0 / 150.0, places=12)


class CameraCrossChecks(_Base):
    def test_fov_and_focal_length_are_inverse(self):
        fov = self.run_in(C.camera_fov, focal_length=12.0, sensor_format=None, sensor_width=7.2,
                          sensor_height=5.4)
        f = self.run_in(C.focal_length_for_fov, sensor_size=7.2, fov=fov["horizontal_fov"], scene_size=None,
                        distance=None)
        self.assertAlmostEqual(f["focal_length"], 12.0, places=9)

    def test_intrinsics_fov_equals_sensor_fov(self):
        fov = self.run_in(C.camera_fov, focal_length=4.74, sensor_format="rpi_camera_module_3", sensor_width=None,
                          sensor_height=None)
        k = self.run_in(C.camera_intrinsics, image_width_px=4608, image_height_px=2592, focal_length=4.74,
                        pixel_pitch=1.4, horizontal_fov=None)
        # the table area 6.45 mm vs 4608 x 1.4 um = 6.4512 mm: agree to 0.02 %
        self.assertAlmostEqual(k["horizontal_fov"], fov["horizontal_fov"], delta=0.02)

    def test_projection_back_projection_round_trip(self):
        p = self.run_in(C.pinhole_projection, x=0.31, y=-0.12, z=3.7, fx=912.0, fy=915.0, cx=640.0, cy=360.0)
        b = self.run_in(C.pinhole_back_projection, u=p["u"], v=p["v"], z=3.7, fx=912.0, fy=915.0, cx=640.0,
                        cy=360.0)
        self.assertAlmostEqual(b["x"], 0.31, places=12)
        self.assertAlmostEqual(b["y"], -0.12, places=12)

    def test_monocular_size_distance_round_trip(self):
        a = self.run_in(C.monocular_size_distance, focal_length=6.0, pixel_pitch=1.55, size_pixels=240.0,
                        object_size=0.45, distance=None)
        b = self.run_in(C.monocular_size_distance, focal_length=6.0, pixel_pitch=1.55, size_pixels=240.0,
                        object_size=None, distance=a["distance"])
        self.assertAlmostEqual(b["object_size"], 0.45, places=12)

    def test_gsd_times_pixels_equals_scene_coverage(self):
        g = self.run_in(C.ground_sample_distance, focal_length=6.0, distance=3.0, image_width_px=4056,
                        image_height_px=3040, pixel_pitch=1.55, sensor_width=None)
        s = self.run_in(C.scene_coverage, focal_length=6.0, distance=3.0, sensor_format=None,
                        sensor_width=4056 * 0.00155, sensor_height=3040 * 0.00155)
        self.assertAlmostEqual(g["footprint_width"], s["scene_width"], places=12)

    def test_stereo_depth_consistent_with_projection(self):
        fx, b, z = 800.0, 0.12, 2.5
        ul = self.run_in(C.pinhole_projection, x=0.0, y=0.0, z=z, fx=fx, fy=fx, cx=320.0, cy=240.0)["u"]
        ur = self.run_in(C.pinhole_projection, x=-b, y=0.0, z=z, fx=fx, fy=fx, cx=320.0, cy=240.0)["u"]
        d = self.run_in(C.stereo_depth, focal_length_px=fx, baseline=b * 1000.0, disparity=ul - ur,
                        disparity_step=1.0)
        self.assertAlmostEqual(d["depth"], z, places=12)

    def test_pixels_on_target_and_johnson_range_agree_on_the_critical_dimension(self):
        # at johnson_criteria_range's max range, pixels_on_target with the SAME critical dimension reaches exactly
        # that task's cycles (both calculators count cycles across the critical dimension)
        for task, cycles in (("detection", 1.0), ("orientation", 1.4), ("recognition", 4.0),
                             ("identification", 6.4)):
            for size in (0.75, 2.3):
                r = self.run_in(SV.johnson_criteria_range, focal_length=25.0, pixel_pitch=12.0, task=task,
                                target_size=size)
                p = self.run_in(SV.pixels_on_target, focal_length=25.0, pixel_pitch=12.0,
                                distance=r["max_range"] * (1 - 1e-9), target_size=size)
                with self.subTest(task=task, size=size):
                    self.assertAlmostEqual(p["cycles_on_target"], cycles, places=6)
                    self.assertEqual(p["johnson_level"], task)

    def test_target_size_guidance_is_the_same_in_both_johnson_calculators(self):
        a = next(i for i in SV.pixels_on_target.inputs if i.name == "target_size").description
        b = next(i for i in SV.johnson_criteria_range.inputs if i.name == "target_size").description
        for text in (a, b):
            self.assertIn("critical (minimum) dimension", text)
            self.assertIn("0.75 m", text)
            self.assertIn("2.3 m", text)

    def test_dori_distance_gives_exact_density(self):
        dmax = self.run_in(SV.cctv_dori_distance, focal_length=6.0, pixel_pitch=2.0, task="recognition",
                           pixel_density=None)["max_distance"]
        r = self.run_in(SV.pixels_on_target, focal_length=6.0, pixel_pitch=2.0, distance=dmax, target_size=1.0)
        self.assertAlmostEqual(r["pixel_density"], 125.0, places=9)
        self.assertEqual(r["dori_level"], "recognition")

    def test_motion_blur_uses_same_gsd(self):
        mb = self.run_in(C.motion_blur, speed=2.0, exposure_time=0.004, focal_length=8.0, pixel_pitch=3.45,
                         distance=1.5)
        g = self.run_in(C.ground_sample_distance, focal_length=8.0, distance=1.5, image_width_px=10,
                        image_height_px=10, pixel_pitch=3.45, sensor_width=None)
        self.assertAlmostEqual(mb["gsd"], g["gsd"], places=12)


class DofAndExposureCrossChecks(_Base):
    def test_dof_planning_inverts_dof(self):
        r = self.run_in(D.depth_of_field, focal_length=85.0, f_number=5.6, focus_distance=4.0,
                        circle_of_confusion=0.02)
        near = r["near_limit"]
        # far limit as a number from the formula (the calculator returns it as text)
        hp = 85.0 ** 2 / (5.6 * 0.02)
        far = 4000.0 * hp / (hp + 85.0 - 4000.0) / 1000.0
        p = self.run_in(D.focus_for_depth_of_field, focal_length=85.0, near_limit=near, far_limit=far,
                        circle_of_confusion=0.02)
        self.assertAlmostEqual(p["focus_distance"], 4.0, places=9)
        self.assertAlmostEqual(p["f_number"], 5.6, places=9)

    def test_focus_at_hyperfocal_gives_half_h_near_and_infinite_far(self):
        h = self.run_in(D.hyperfocal_distance, focal_length=35.0, f_number=8.0,
                        circle_of_confusion=0.03)["hyperfocal_distance"]
        r = self.run_in(D.depth_of_field, focal_length=35.0, f_number=8.0, focus_distance=h * 1.0000001,
                        circle_of_confusion=0.03)
        self.assertTrue(r["far_is_infinite"])
        self.assertAlmostEqual(r["near_limit"], h / 2.0, places=5)

    def test_dof_planning_reports_any_aperture_instead_of_an_impossible_f_number(self):
        res = self.api("focus_for_depth_of_field", {"focal_length": "50 mm", "near_limit": "1 m",
                                                    "far_limit": "1.001 m", "circle_of_confusion": "0.03 mm"})
        self.assertTrue(res["ok"], res)
        out = {k: v["value"] if isinstance(v, dict) else v for k, v in res["outputs"].items()}
        self.assertEqual(out["f_number"], 0.5)
        self.assertIs(out["any_aperture_works"], True)
        self.assertTrue(any("every real aperture" in w for w in res.get("warnings", [])), res.get("warnings"))
        # an ordinary request is not clamped
        p = self.run_in(D.focus_for_depth_of_field, focal_length=35.0, near_limit=1.0, far_limit=3.0,
                        circle_of_confusion=0.03)
        self.assertFalse(p["any_aperture_works"])
        self.assertAlmostEqual(p["f_number"], 13.936291, places=5)

    def test_solved_settings_stay_inside_the_input_envelope(self):
        # every solved f-number / shutter time / ISO that is returned must be one the same calculator accepts as an
        # input (f/0.5 .. f/256, t <= 86400 s, ISO 1 .. 1e7); otherwise the call is refused
        import itertools
        n_ok = n_refused = 0
        for n1, t1, s1, x, y in itertools.product((1.4, 8, 22), (1e-4, 1 / 60, 30), (100, 3200),
                                                  (0.7, 4, 64, 200), (1e-3, 1, 600)):
            for kw in ({"f_number_2": x, "exposure_time_2": f"{y} s", "iso_2": None},
                       {"f_number_2": x, "exposure_time_2": None, "iso_2": s1 * 4},
                       {"f_number_2": None, "exposure_time_2": f"{y} s", "iso_2": s1 / 4}):
                res = self.api("equivalent_exposure", dict({"f_number_1": n1, "exposure_time_1": f"{t1} s",
                                                            "iso_1": s1},
                                                           **{k: v for k, v in kw.items() if v is not None}))
                if not res["ok"]:
                    self.assertEqual(res["error"]["type"], "RangeError", res["error"])
                    self.assertTrue(res["error"].get("fix"), res["error"])
                    n_refused += 1
                    continue
                n_ok += 1
                o = {k: v["value"] if isinstance(v, dict) else v for k, v in res["outputs"].items()}
                self.assertTrue(0.5 <= o["f_number_2"] <= 256, o)
                self.assertTrue(0 < o["exposure_time_2"] <= 86400, o)
                self.assertTrue(1 <= o["iso_2"] <= 1e7, o)
        self.assertGreater(n_ok, 50)
        self.assertGreater(n_refused, 5)

    def test_exposure_value_and_solve_are_inverse(self):
        ev = self.run_in(E.exposure_value, f_number=5.6, exposure_time=1 / 250, iso=200)
        t = self.run_in(E.exposure_solve, ev100=ev["ev100"], iso=200, f_number=5.6, exposure_time=None)
        self.assertAlmostEqual(t["exposure_time"], 1 / 250, places=12)

    def test_meter_reading_of_grey_card_matches_incident_reading(self):
        # an 18 % grey card under E lux has L = 0.18 E / pi; with K = 12.5 and C = pi K / 0.18 both agree
        e_lux = 10000.0
        lum = self.run_in(IL.lambertian_luminance, illuminance=e_lux, reflectance=0.18)["luminance"]
        a = self.run_in(E.light_meter_exposure, luminance=lum, illuminance=None, f_number=8.0, iso=100,
                        k_constant=12.5, c_constant=250.0)
        b = self.run_in(E.light_meter_exposure, luminance=None, illuminance=e_lux, f_number=8.0, iso=100,
                        k_constant=12.5, c_constant=math.pi * 12.5 / 0.18)
        self.assertAlmostEqual(a["ev100"], b["ev100"], places=9)

    def test_nd_filter_round_trips(self):
        for k in ("optical_density", "transmittance", "stops", "filter_factor"):
            base = self.run_in(E.nd_filter, optical_density=1.8, transmittance=None, stops=None, filter_factor=None)
            kw = {"optical_density": None, "transmittance": None, "stops": None, "filter_factor": None}
            kw[k] = base[k]
            r = self.run_in(E.nd_filter, **kw)
            self.assertAlmostEqual(r["optical_density"], 1.8, places=9, msg=k)

    def test_camera_equation_reduces_by_working_f_number(self):
        a = self.run_in(E.camera_image_illuminance, scene_luminance=500.0, f_number=4.0, exposure_time=0.01,
                        lens_transmittance=1.0, magnification=1.0, field_angle=0.0)
        b = self.run_in(E.camera_image_illuminance, scene_luminance=500.0, f_number=8.0, exposure_time=0.01,
                        lens_transmittance=1.0, magnification=0.0, field_angle=0.0)
        self.assertAlmostEqual(a["image_illuminance"], b["image_illuminance"], places=12)


class SensorAndIlluminationCrossChecks(_Base):
    def test_snr_is_one_at_the_absolute_threshold(self):
        dr = self.run_in(S.sensor_dynamic_range, saturation_capacity=20000.0, dark_noise=7.0, system_gain=0.3)
        snr = self.run_in(S.sensor_snr, photons=dr["threshold_electrons"], quantum_efficiency=1.0, dark_noise=7.0,
                          system_gain=0.3, saturation_capacity=None)
        self.assertAlmostEqual(snr["snr"], 1.0, places=12)

    def test_active_illumination_matches_photons_per_pixel(self):
        a = self.run_in(IL.active_illumination_signal, radiant_intensity=800.0, distance=7.0,
                        target_reflectance=0.4, f_number=1.8, exposure_time=0.015, pixel_pitch=2.9,
                        wavelength=850.0, quantum_efficiency=0.25, lens_transmittance=0.92)
        p = self.run_in(S.photons_per_pixel, irradiance=a["sensor_irradiance"], pixel_pitch=2.9,
                        exposure_time=0.015, wavelength=850.0, quantum_efficiency=0.25)
        self.assertAlmostEqual(a["signal_electrons"], p["electrons"], places=9)

    def test_photon_energy_routes_agree(self):
        a = self.run_in(S.photon_energy, wavelength=940.0, frequency=None, energy=None)
        b = self.run_in(S.photon_energy, wavelength=None, frequency=a["frequency"], energy=None)
        c = self.run_in(S.photon_energy, wavelength=None, frequency=None, energy=a["energy"])
        self.assertAlmostEqual(b["wavelength"], 940.0, places=9)
        self.assertAlmostEqual(c["wavelength"], 940.0, places=9)

    def test_led_beam_and_ir_illuminator_use_the_same_cone(self):
        led = self.run_in(IL.led_beam_illuminance, luminous_flux=250.0, beam_half_angle=20.0, distance=3.0)
        sa = self.run_in(IL.solid_angle_cone, half_angle=20.0, solid_angle=None)
        ir = self.run_in(IL.ir_illuminator_irradiance, radiant_intensity=None, radiant_flux=250.0,
                         beam_half_angle=20.0, distance=3.0, incidence_angle=0.0)
        self.assertAlmostEqual(led["solid_angle"], sa["solid_angle"], places=12)
        self.assertAlmostEqual(led["average_intensity"], ir["radiant_intensity"], places=9)

    def test_diffraction_routes_agree(self):
        a = self.run_in(DF.airy_disk, wavelength=550.0, f_number=5.6)
        v = self.run_in(DF.diffraction_vs_pixel, wavelength=550.0, f_number=5.6, pixel_pitch=2.0)
        self.assertAlmostEqual(a["airy_diameter"] / 2.0, v["airy_diameter_pixels"], places=9)
        m = self.run_in(DF.diffraction_mtf_calc, wavelength=550.0, f_number=5.6,
                        spatial_frequency=v["nyquist_frequency"])
        self.assertAlmostEqual(m["mtf"], v["mtf_at_nyquist"], places=12)
        nyq = self.run_in(S.sensor_nyquist_frequency, pixel_pitch=2.0, image_height_px=1000)
        self.assertAlmostEqual(nyq["nyquist_frequency"], v["nyquist_frequency"], places=9)

    def test_mtf_decreases_with_frequency(self):
        last = 1.0 + 1e-12
        for nu in range(0, 400, 10):
            m = self.run_in(DF.diffraction_mtf_calc, wavelength=550.0, f_number=4.0, spatial_frequency=float(nu))
            self.assertLessEqual(m["mtf"], last)
            last = m["mtf"]


class TableSanity(_Base):
    def test_v_lambda_shape(self):
        t = self.reg.table("optics_cameras.cie_photopic_v")
        vals = [(r["wavelength"], r["v"]) for r in t.rows]
        self.assertEqual(len(vals), 81)
        peak = max(vals, key=lambda x: x[1])
        self.assertEqual(peak, (555, 1.0))
        for (w0, v0), (w1, v1) in zip(vals, vals[1:]):
            if w1 <= 555:
                self.assertGreater(v1, v0, w1)
            else:
                self.assertLess(v1, v0, w1)

    def test_every_sellmeier_material_has_normal_dispersion_in_the_visible(self):
        t = self.reg.table("optics_cameras.sellmeier")
        for mat in t.choices():
            with self.subTest(mat):
                r = self.run_in(DS.refractive_index_sellmeier, material=mat, wavelength=587.5618)
                self.assertGreater(r["n_f"], r["n_d"])
                self.assertGreater(r["n_d"], r["n_c"])
                self.assertTrue(1.3 < r["n_d"] < 1.9)

    def test_sensor_rows_consistent_with_pixel_counts(self):
        t = self.reg.table("optics_cameras.sensor_formats")
        for fmt in t.choices():
            row = t.lookup({"sensor_format": fmt}, None, ["width", "height"])["values"]
            self.assertGreater(row["width"]["value"], row["height"]["value"], fmt)
            if fmt.startswith("rpi_"):
                px = t.lookup({"sensor_format": fmt}, None, ["pixel_pitch", "h_px"])["values"]
                width = px["pixel_pitch"]["value"] * px["h_px"]["value"] / 1000.0
                self.assertAlmostEqual(width, row["width"]["value"], delta=0.01 * row["width"]["value"])


class Refusals(_Base):
    BAD = ["abc", -1, "-5 mm", "1e400 m", {"x": 1}, [1, 2], True, "", "5 kg", None, 0, "0 mm", 1e308,
           "1e-300 m", "nan", "inf mm", "90 deg", "180 deg"]

    def test_malformed_inputs_never_cause_internal_errors(self):
        n = 0
        for cid, c in self.reg.calculators.items():
            g = next(g for g in c.golden if g.raises is None)
            for name in g.inputs:
                for bad in self.BAD:
                    inputs = dict(g.inputs)
                    inputs[name] = bad
                    res = self.api(cid.split(".", 1)[1], inputs)
                    n += 1
                    if not res["ok"]:
                        with self.subTest(cid=cid, field=name, bad=repr(bad)):
                            self.assertNotIn(res["error"]["type"], ("InternalError",), res["error"])
                            self.assertNotIn("internal error", res["error"]["message"], res["error"])
                            self.assertNotIn("(bug)", res["error"]["message"], res["error"])
                            self.assertTrue(res["error"].get("fix") or res["error"].get("message"))
        self.assertGreater(n, 1000)

    def test_specific_refusals(self):
        cases = [
            ("thin_lens_equation", {"focal_length": "50 mm", "object_distance": "50 mm"}, "RangeError"),
            ("snell_refraction", {"n1": 1.5, "n2": 1.0, "angle_incidence": "80 deg"}, "RangeError"),
            ("camera_fov", {"focal_length": 4}, "InputError"),                        # bare number for a length
            ("luminous_radiant_conversion", {"wavelength": "940 nm", "radiant_flux": "1 W"}, "RangeError"),
            ("depth_of_field", {"focal_length": "50 mm", "f_number": 8, "focus_distance": "5 m",
                                "circle_of_confusion": "-0.03 mm"}, "RangeError"),
            ("refractive_index_sellmeier", {"material": "unobtainium", "wavelength": "550 nm"}, "InputError"),
            ("light_meter_exposure", {"luminance": "100 cd/m^2", "illuminance": "100 lx", "f_number": 4},
             "InputError"),
            # solved settings no camera can use (verifier reproductions)
            ("equivalent_exposure", {"f_number_1": 8, "exposure_time_1": "1 ms", "iso_1": 100,
                                     "exposure_time_2": "10 s", "iso_2": 100}, "RangeError"),       # f/800
            ("flash_guide_number", {"guide_number": "60 m", "iso": 6400, "distance": "0.5 m"}, "RangeError"),  # f/960
            ("flash_guide_number", {"guide_number": "10 m", "distance": "100 m"}, "RangeError"),     # f/0.1
            ("light_meter_exposure", {"luminance": "0.0001 cd/m^2", "f_number": 22, "iso": 1}, "RangeError"),  # 700 d
            ("exposure_solve", {"ev100": -10, "f_number": 256}, "RangeError"),
            ("focus_for_depth_of_field", {"focal_length": "50 mm", "near_limit": "0.3 m",
                                          "circle_of_confusion": "0.01 mm"}, "RangeError"),         # f/454
            ("f_number_aperture", {"focal_length": "50 mm", "aperture_diameter": "200 mm"}, "RangeError"),  # NA 2
        ]
        for cid, inputs, err in cases:
            with self.subTest(cid):
                res = self.api(cid, inputs)
                self.assertFalse(res["ok"], res)
                self.assertEqual(res["error"]["type"], err, res["error"])
                if err == "RangeError":
                    self.assertTrue(res["error"].get("fix"), res["error"])

    def test_results_carry_provenance(self):
        res = self.api("camera_fov", {"focal_length": "6 mm", "sensor_format": "rpi_hq_camera"})
        self.assertTrue(res["ok"], res)
        self.assertTrue(res["citations"] and res["formula"] and res["assumptions"])
        self.assertTrue(any(t.get("table") == "optics_cameras.sensor_formats" or "sensor_formats" in str(t)
                            for t in res.get("tables_used", [])), res.get("tables_used"))


class SearchRouting(_Base):
    QUERIES = {
        "field of view of a 6 mm lens on a 1/2.3 inch sensor": "optics_cameras.camera_fov",
        "depth of field near and far limit": "optics_cameras.depth_of_field",
        "hyperfocal distance": "optics_cameras.hyperfocal_distance",
        "what focal length do I need to see 2 m wide at 5 m": "optics_cameras.focal_length_for_fov",
        "ground sample distance drone camera": "optics_cameras.ground_sample_distance",
        "thin lens image distance": "optics_cameras.thin_lens_equation",
        "how many lux from 1000 candela at 2 m": "optics_cameras.point_source_illuminance",
        "ir illuminator range night vision camera": "optics_cameras.active_illumination_signal",
        "airy disk diffraction limit f-number": "optics_cameras.airy_disk",
        "motion blur shutter speed pixels": "optics_cameras.motion_blur",
        "stereo camera depth from disparity": "optics_cameras.stereo_depth",
        "nd filter stops": "optics_cameras.nd_filter",
        "pixels per meter identification cctv": "optics_cameras.cctv_dori_distance",
        "c mount lens on cs mount camera adapter": "optics_cameras.lens_mount_adapter",
        "refractive index of acrylic": "optics_cameras.refractive_index_sellmeier",
        "image sensor dynamic range read noise full well": "optics_cameras.sensor_dynamic_range",
        "camera intrinsics focal length in pixels": "optics_cameras.camera_intrinsics",
        "video bandwidth 1080p 30 fps": "optics_cameras.video_data_rate",
        "lumens to watts 532 nm laser": "optics_cameras.luminous_radiant_conversion",
        "laser beam divergence spot size": "optics_cameras.gaussian_beam",
        "sensor nyquist lp/mm pixel pitch": "optics_cameras.sensor_nyquist_frequency",
        "extension tube macro magnification": "optics_cameras.close_up_magnification",
        "focus shift cover glass ir filter": "optics_cameras.window_focus_shift",
    }

    def test_typical_questions_route_here(self):
        for q, want in self.QUERIES.items():
            with self.subTest(q):
                res = self.reg.search(q, limit=3)
                ids = [r["id"] for r in res["results"]]
                self.assertEqual(res["match"], "strong", res)
                self.assertIn(want, ids[:2], ids)


if __name__ == "__main__":
    unittest.main()
