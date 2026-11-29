"""Extra tests for the thermal domain (stdlib unittest). The golden tests of every calculator run in
tests/test_golden_all.py; these check the numerical building blocks against independently published values,
physical limits, cross-calculator consistency and the single-tool API."""
from __future__ import annotations

import math
import unittest

import engcalc
from engcalc.core import Registry
from engcalc.domains.thermal import _helpers as H
from engcalc.domains.thermal import electronics, exchangers, extended_surfaces, radiation, transient


class BesselFunctions(unittest.TestCase):
    # Abramowitz & Stegun (1964), Table 9.1 (J0, J1) and Table 9.8 (I0, I1, K0, K1), 10 significant digits
    REF = {("J", 0, 1.0): 0.7651976866, ("J", 1, 1.0): 0.4400505857, ("J", 0, 10.0): -0.2459357645,
           ("J", 1, 10.0): 0.0434727462, ("I", 0, 1.0): 1.2660658778, ("I", 1, 1.0): 0.5651591040,
           ("I", 0, 2.0): 2.2795853023, ("I", 1, 2.0): 1.5906368546, ("K", 0, 1.0): 0.4210244382,
           ("K", 1, 1.0): 0.6019072302, ("K", 0, 2.0): 0.1138938727, ("K", 1, 2.0): 0.1398658818,
           ("K", 0, 0.1): 2.4270690247, ("K", 1, 0.1): 9.8538447809, ("I", 1, 1.5): 0.9816664285,
           ("K", 1, 1.5): 0.2773878004}

    def test_against_tables(self):
        f = {"J": H.bessel_j, "I": H.bessel_i, "K": H.bessel_k}
        for (kind, n, x), v in self.REF.items():
            with self.subTest(f"{kind}{n}({x})"):
                self.assertAlmostEqual(f[kind](n, x) / v, 1.0, delta=2e-9)

    def test_method_switch_is_continuous(self):
        for n in (0, 1):
            self.assertAlmostEqual(H.bessel_j(n, 25.0 - 1e-9), H.bessel_j(n, 25.0), delta=1e-9)
            self.assertAlmostEqual(H.bessel_i_scaled(n, 30.0 - 1e-9) / H.bessel_i_scaled(n, 30.0), 1.0, delta=1e-9)

    def test_j1_zeros(self):
        # A&S Table 9.5: j_{1,s} = 3.8317059702, 7.0155866698, 10.1734681351
        z = H.bessel_j1_zeros(3)
        for got, ref in zip(z, (3.8317059702, 7.0155866698, 10.1734681351)):
            self.assertAlmostEqual(got, ref, places=9)

    def test_wronskian_large_argument(self):
        # DLMF 10.28.2: I0(x) K1(x) + I1(x) K0(x) = 1/x
        for x in (0.5, 5.0, 40.0, 300.0):
            w = H.bessel_i_scaled(0, x) * H.bessel_k_scaled(1, x) + H.bessel_i_scaled(1, x) * H.bessel_k_scaled(0, x)
            self.assertAlmostEqual(w * x, 1.0, delta=1e-8)


class BlackbodyFractions(unittest.TestCase):
    def test_table_12_2(self):
        # Incropera 7e Table 12.2, F(0 -> lambda T); table built with slightly older radiation constants -> 1e-4
        for lt, f in ((1000, 0.000321), (2000, 0.066728), (3000, 0.273232), (4000, 0.480877), (6000, 0.737818),
                      (8000, 0.856288), (10000, 0.914199)):
            with self.subTest(lt):
                # printed to 6 decimals: allow 1e-4 relative or 5e-7 absolute (last-digit rounding)
                self.assertAlmostEqual(radiation.band_fraction(lt), f, delta=max(1e-4 * f, 5e-7))

    def test_limits_and_branch_continuity(self):
        self.assertEqual(radiation.band_fraction(0.0), 0.0)
        self.assertAlmostEqual(radiation.band_fraction(1e7), 1.0, places=9)
        lt_switch = radiation.C2_UMK          # z = 1: both expansions must agree here
        self.assertAlmostEqual(radiation.band_fraction(lt_switch * (1 - 1e-12)),
                               radiation.band_fraction(lt_switch * (1 + 1e-12)), places=10)
        # independent oracle: Simpson integration of Planck's law, F = 1 - (15/pi^4) int_0^z x^3/(e^x - 1) dx
        z = radiation.C2_UMK / 20000.0
        n = 20000
        hh = z / n
        f = [(i * hh) ** 3 / math.expm1(i * hh) if i else 0.0 for i in range(n + 1)]
        g = hh / 3 * (f[0] + f[-1] + 4 * sum(f[1:-1:2]) + 2 * sum(f[2:-1:2]))
        self.assertAlmostEqual(radiation.band_fraction(20000), 1 - 15 / math.pi ** 4 * g, places=10)


class OneTermEigenvalues(unittest.TestCase):
    # Incropera 7e Table 5.1 (zeta1, C1)
    ROWS = {("plane_wall", 10.0): (1.4289, 1.2620), ("long_cylinder", 0.1): (0.4417, 1.0246),
            ("long_cylinder", 10.0): (2.1795, 1.5677), ("sphere", 0.1): (0.5423, 1.0298),
            ("plane_wall", 1.0): (0.8603, 1.1191)}

    def test_table_5_1(self):
        for (g, bi), (z, c) in self.ROWS.items():
            zz, cc = transient._eigen(g, bi)
            with self.subTest(f"{g} Bi={bi}"):
                self.assertAlmostEqual(zz, z, delta=6e-5)
                self.assertAlmostEqual(cc, c, delta=6e-5)

    def test_small_biot_matches_lumped(self):
        # for Bi -> 0 the one-term centre temperature tends to the lumped result exp(-Bi Fo)
        out = transient.transient_one_term.compute(geometry="plane_wall", dimension=0.01, h=10.0, k=100.0,
                                                   alpha=1e-5, time=50.0, t_initial=400.0, t_fluid=300.0,
                                                   position=0.0)
        lumped = math.exp(-out["biot"] * out["fourier"])
        self.assertAlmostEqual(out["theta_center"], lumped, delta=2e-3)


class SpreadingResistance(unittest.TestCase):
    def test_approaches_half_space_limit(self):
        limit = 8.0 / (3.0 * math.pi ** 2)       # R k a for an isoflux disk on a half space
        vals = []
        for eps in (0.2, 0.05, 0.01):
            s = electronics._spreading_series(eps, 2.0, 1e4)
            vals.append(s / (math.pi * eps))     # = R k a
        self.assertTrue(vals[0] < vals[1] < vals[2] < limit)
        self.assertAlmostEqual(vals[2] / limit, 1.0, delta=0.016)

    def test_thin_poorly_cooled_plate_spreads_worse(self):
        thick = electronics.spreading_resistance.compute(source_radius=0.005, source_area=None, plate_radius=0.05,
                                                         plate_area=None, thickness=0.01, k=200.0, h=100.0)
        thin = electronics.spreading_resistance.compute(source_radius=0.005, source_area=None, plate_radius=0.05,
                                                        plate_area=None, thickness=0.001, k=200.0, h=100.0)
        self.assertGreater(thin["r_spreading"], thick["r_spreading"])


class FinsAndExchangers(unittest.TestCase):
    def test_annular_fin_tends_to_straight_fin(self):
        # very large base radius: annular fin behaves like a straight fin of length r2c - r1
        m, r1, lc = 50.0, 2.0, 0.02
        eta_a = extended_surfaces.annular_fin_efficiency(m, r1, r1 + lc)
        self.assertAlmostEqual(eta_a, math.tanh(m * lc) / (m * lc), delta=2e-3)

    def test_eps_ntu_round_trip_and_ordering(self):
        for arr in ("counterflow", "parallel", "shell_and_tube", "crossflow_both_unmixed", "crossflow_cmax_mixed",
                    "crossflow_cmin_mixed"):
            for cr in (0.0, 0.3, 0.8):
                e = exchangers.effectiveness(arr, 1.5, cr)
                back = exchangers.heat_exchanger_effectiveness.compute(arrangement=arr, c_ratio=cr, ntu=None,
                                                                       effectiveness=e, shell_passes=1)
                with self.subTest(f"{arr} Cr={cr}"):
                    self.assertAlmostEqual(back["ntu_out"], 1.5, delta=1e-8)
        for cr in (0.2, 0.7, 1.0):
            self.assertGreater(exchangers.effectiveness("counterflow", 2.0, cr),
                               exchangers.effectiveness("parallel", 2.0, cr))
        for arr in ("counterflow", "parallel", "shell_and_tube"):
            self.assertAlmostEqual(exchangers.effectiveness(arr, 2.0, 0.0), 1 - math.exp(-2.0), places=12)


class PassiveCooling(unittest.TestCase):
    def test_energy_balance_closes(self):
        from engcalc.domains.thermal import convection, passive_cooling, radiation as rad
        out = passive_cooling.passive_surface_temperature.compute(
            power=20.0, area=0.3, geometry="vertical_plate", length=0.2, emissivity=0.85, t_ambient=308.15,
            t_surroundings=None)
        nc = convection.natural_convection.compute(geometry="vertical_plate", length=0.2, t_surface=out["t_surface"],
                                                   t_fluid=308.15, fluid="air", k=None, nu=None, alpha=None, pr=None,
                                                   beta=None, area=0.3, g=9.80665)
        rb = rad.radiation_small_body.compute(emissivity=0.85, area=0.3, t_surface=out["t_surface"],
                                              t_surroundings=308.15)
        self.assertAlmostEqual(nc["q"] + rb["q"], 20.0, delta=1e-6)


class ViewFactorRules(unittest.TestCase):
    def test_reciprocity_and_summation(self):
        vf = radiation.view_factor.compute
        none = dict(r_i=None, r_j=None, separation=None, x=None, y=None, z=None, w_i=None, w_j=None, w_k=None,
                    angle=None, d=None, pitch=None)
        a = vf(**{**none, "configuration": "three_sided_enclosure_2d", "w_i": 3.0, "w_j": 4.0, "w_k": 5.0})
        b = vf(**{**none, "configuration": "three_sided_enclosure_2d", "w_i": 3.0, "w_j": 5.0, "w_k": 4.0})
        self.assertAlmostEqual(a["f_ij"] + b["f_ij"], 1.0, places=12)      # summation from surface i
        d = vf(**{**none, "configuration": "coaxial_parallel_disks", "r_i": 0.5, "r_j": 1.0, "separation": 1.0})
        self.assertAlmostEqual(0.25 * d["f_ij"], 1.0 * d["f_ji"], places=12)
        far = vf(**{**none, "configuration": "aligned_parallel_rectangles", "x": 1.0, "y": 1.0, "separation": 1e-3})
        self.assertAlmostEqual(far["f_ij"], 1.0, delta=3e-3)


class Tables(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = Registry()
        cls.reg.load_package("engcalc.domains.thermal", strict=True)

    def test_air_table_internally_consistent(self):
        t = self.reg.table("thermal.air_1atm")
        for r in t.rows:
            with self.subTest(r["T"]):
                self.assertAlmostEqual(r["mu"] / r["rho"] / r["nu"], 1.0, delta=5e-3)
                self.assertAlmostEqual(r["k"] / (r["rho"] * r["cp"]) / r["alpha"], 1.0, delta=5e-3)
                self.assertAlmostEqual(r["cp"] * r["mu"] / r["k"] / r["pr"], 1.0, delta=5e-3)

    def test_water_table_pr_consistent(self):
        for r in self.reg.table("thermal.water_saturated").rows:
            if r["pr_f"] is not None:
                with self.subTest(r["T"]):
                    self.assertAlmostEqual(r["cp_f"] * r["mu_f"] / r["k_f"] / r["pr_f"], 1.0, delta=1.5e-2)

    def test_unverified_row_hidden(self):
        self.assertNotIn("fr4_laminate_through_plane", self.reg.table("thermal.solids").choices())


class SingleToolApi(unittest.TestCase):
    def test_delta_temperature_not_read_as_absolute(self):
        # local-engineer bug: '25 degC' on an LMTD input was read as 298.15 K (area 11.9x too small)
        r = engcalc.handle({"action": "run", "id": "thermal.heat_exchanger_area",
                            "inputs": {"lmtd": "25 degC", "q": "10 kW", "u": "500 W/(m^2*K)"}})
        self.assertTrue(r["ok"], r)
        self.assertAlmostEqual(r["outputs"]["area_out"]["value"], 0.8, places=9)

    def test_bare_number_refused_for_dimensional_input(self):
        r = engcalc.handle({"action": "run", "id": "thermal.plane_wall_conduction",
                            "inputs": {"k": 1.7, "area": "1 m^2", "thickness": "0.1 m", "delta_t": "10 K"}})
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"]["type"], "InputError")

    def test_run_attaches_table_provenance(self):
        r = engcalc.handle({"action": "run", "id": "thermal.natural_convection",
                            "inputs": {"geometry": "vertical_plate", "length": "0.3 m", "t_surface": "350 K",
                                       "t_fluid": "300 K"}})
        self.assertTrue(r["ok"], r)
        self.assertTrue(any(t["table"] == "thermal.air_1atm" for t in r.get("tables_used", [])))

    def test_search_finds_thermal_tools(self):
        for q, want in (("heat sink thermal resistance fins", "thermal.plate_fin_heatsink"),
                        ("natural convection vertical plate", "thermal.natural_convection"),
                        ("time constant cooling lumped", "thermal.lumped_capacitance"),
                        ("log mean temperature difference", "thermal.lmtd")):
            r = engcalc.handle({"action": "search", "query": q, "domain": "thermal", "limit": 3})
            with self.subTest(q):
                self.assertIn(want, [x["id"] for x in r["results"]])


def _run(calc_id, inputs, **extra):
    return engcalc.handle({"action": "run", "id": calc_id, "inputs": inputs, **extra})


class PhaseBoundariesAndLimits(unittest.TestCase):
    """Regression checks for verifier findings: no silent convention at phase boundaries, no 'safe' verdict
    without a limit, isothermal streams in the LMTD, cold-water natural convection."""

    def test_water_boundary_needs_phase(self):
        for t0, t1 in (("0 degC", "30 degC"), ("20 degC", "100 degC"), ("100 degC", "120 degC"),
                       ("-5 degC", "0 degC")):
            r = _run("thermal.water_heating_energy", {"mass": "1 kg", "t_start": t0, "t_end": t1})
            with self.subTest(f"{t0} -> {t1}"):
                self.assertFalse(r["ok"])
                self.assertEqual(r["error"]["type"], "InputError")
                self.assertIn("_phase", r["error"]["fix"])

    def test_water_boundary_continuous_with_neighbours(self):
        # ice at 0 degC must behave like ice just below 0 degC (difference = c_ice * 1 mK only)
        near = _run("thermal.water_heating_energy", {"mass": "2 kg", "t_start": "-0.001 degC", "t_end": "30 degC"})
        at = _run("thermal.water_heating_energy", {"mass": "2 kg", "t_start": "0 degC", "t_end": "30 degC",
                                                   "start_phase": "solid"})
        self.assertAlmostEqual(near["outputs"]["q_total"]["value"] - at["outputs"]["q_total"]["value"],
                               2 * 2090 * 0.001, delta=1e-6)
        # liquid at 100 degC must behave like water just below 100 degC
        near = _run("thermal.water_heating_energy", {"mass": "1 kg", "t_start": "20 degC", "t_end": "99.999 degC"})
        at = _run("thermal.water_heating_energy", {"mass": "1 kg", "t_start": "20 degC", "t_end": "100 degC",
                                                   "end_phase": "liquid"})
        self.assertAlmostEqual(at["outputs"]["q_total"]["value"] - near["outputs"]["q_total"]["value"],
                               4186 * 0.001, delta=1e-6)

    def test_water_path_reverses_exactly(self):
        up = _run("thermal.water_heating_energy", {"mass": "1 kg", "t_start": "-20 degC", "t_end": "150 degC"})
        down = _run("thermal.water_heating_energy", {"mass": "1 kg", "t_start": "150 degC", "t_end": "-20 degC"})
        self.assertAlmostEqual(up["outputs"]["q_total"]["value"], -down["outputs"]["q_total"]["value"], places=6)
        self.assertAlmostEqual(up["outputs"]["q_latent"]["value"], 3.33e5 + 2.26e6, places=6)

    def test_junction_never_reports_safe_without_limit(self):
        r = _run("thermal.junction_temperature", {"power": "3 W", "t_ambient": "40 degC", "resistances": ["62 K/W"]})
        self.assertTrue(r["ok"], r)
        self.assertNotIn(r["outputs"]["within_limit"]["value"], ("yes", True))
        self.assertTrue(r["outputs"]["within_limit"]["value"].startswith("not checked"))
        self.assertTrue(any("NOT checked" in w for w in r["warnings"]))

    def test_condenser_lmtd_matches_eps_ntu(self):
        # condensing hot side at 100 degC, water 20 -> 60 degC: eps = 40/80 = 0.5 with Cr = 0, NTU = -ln(1 - eps);
        # q = C_min * 40 = UA * LMTD  ->  LMTD = 40 / NTU
        r = _run("thermal.lmtd", {"t_hot_in": "100 degC", "t_hot_out": "100 degC", "t_cold_in": "20 degC",
                                  "t_cold_out": "60 degC", "arrangement": "parallel"})
        self.assertTrue(r["ok"], r)
        ntu = exchangers.heat_exchanger_effectiveness.compute(arrangement="counterflow", c_ratio=0.0, ntu=None,
                                                              effectiveness=0.5, shell_passes=1)["ntu_out"]
        self.assertAlmostEqual(r["outputs"]["lmtd"]["value"], 40.0 / ntu, places=9)
        self.assertEqual(r["outputs"]["f_correction"]["value"], 1.0)

    def test_lmtd_wrong_way_stream_refused(self):
        r = _run("thermal.lmtd", {"t_hot_in": "100 degC", "t_hot_out": "60 degC", "t_cold_in": "40 degC",
                                  "t_cold_out": "30 degC"})
        self.assertFalse(r["ok"])
        self.assertIn("swapped", r["error"]["fix"])

    def test_cold_water_natural_convection(self):
        for cid in ("thermal.natural_convection", "thermal.rayleigh_number"):
            inputs = {"length": "0.1 m", "t_surface": "0 degC", "t_fluid": "4 degC", "fluid": "water"}
            if cid == "thermal.natural_convection":
                inputs["geometry"] = "vertical_plate"
            r = _run(cid, inputs)
            with self.subTest(cid):
                self.assertFalse(r["ok"])
                self.assertEqual(r["error"]["type"], "RangeError")
                self.assertIn("density maximum", r["error"]["message"])
                self.assertIn("custom", r["error"]["fix"])
        # film temperature above 4 degC but the cold surface below it: result with a warning
        r = _run("thermal.natural_convection", {"geometry": "vertical_plate", "length": "0.1 m",
                                                "t_surface": "2 degC", "t_fluid": "25 degC", "fluid": "water"})
        self.assertTrue(r["ok"], r)
        self.assertTrue(any("density maximum" in w for w in r["warnings"]))
        # ordinary warm water: no such warning
        r = _run("thermal.natural_convection", {"geometry": "vertical_plate", "length": "0.1 m",
                                                "t_surface": "40 degC", "t_fluid": "20 degC", "fluid": "water"})
        self.assertTrue(r["ok"], r)
        self.assertFalse(any("density maximum" in w for w in r.get("warnings", [])))

    def test_latent_heat_without_substance_has_no_fake_temperature(self):
        r = _run("thermal.latent_heat", {"mass": "1 kg", "phase_change": "fusion", "latent_heat": "200 kJ/kg"})
        self.assertTrue(r["ok"], r)
        self.assertTrue(r["outputs"]["transition_temperature"]["value"].startswith("not known"))
        self.assertNotIn("unit", r["outputs"]["transition_temperature"])

    def test_emissivity_unverified_rows_hidden_and_flagged(self):
        reg = Registry()
        reg.load_package("engcalc.domains.thermal", strict=True)
        choices = reg.table("thermal.emissivity").choices()
        self.assertIn("paint_black", choices)
        self.assertNotIn("aluminum_anodized", choices)
        r = _run("thermal.surface_emissivity", {"surface": "aluminum_anodized"}, include_unverified=True)
        self.assertTrue(r["ok"], r)
        self.assertTrue(any("UNVERIFIED" in w for w in r["warnings"]))

    def test_domain_description_points_elsewhere_for_missing_tools(self):
        d = {x["domain"]: x for x in engcalc.handle({"action": "domains"})["domains"]}["thermal"]["description"]
        for other in ("pcb_signal.trace_current_ipc2221", "pcb_signal.via_resistance_thermal",
                      "materials.thermal_expansion"):
            self.assertIn(other, d)
            self.assertTrue(engcalc.handle({"action": "describe", "id": other})["ok"])


if __name__ == "__main__":
    unittest.main()
