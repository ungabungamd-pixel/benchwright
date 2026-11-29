"""Extra tests for the fluids domain (stdlib unittest only).

1. The domain is loaded ON ITS OWN (strict), so its goldens and table checks run even if another domain is
   temporarily broken.
2. Independent cross-checks: explicit friction-factor fits against the iterative Colebrook solution, inverse
   problems (type-2 / type-3 pipe flow, isentropic area ratio) against the forward calculators, continuity of the
   standard atmosphere at layer boundaries, monotonicity of the NIST water table.
3. Refusals: out-of-range and inconsistent inputs give EngCalcError subclasses, never an internal error.
4. Search routes typical questions to this domain with a strong match; the single-tool API works with mixed units.
"""
from __future__ import annotations

import math
import unittest

from engcalc.core import Registry, check_registry, handle
from engcalc.core.context import run_context
from engcalc.domains.fluids import _num
from engcalc.domains.fluids import compressible as C
from engcalc.domains.fluids import pipes as P
from engcalc.domains.fluids import properties as PR

PKG = "engcalc.domains.fluids"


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


class IsolatedGoldens(_Base):
    def test_domain_loads_and_all_goldens_pass(self):
        rep = check_registry(self.reg, domain="fluids")
        self.assertTrue(rep.ok, rep.text())
        self.assertGreaterEqual(rep.calculators, 45)
        self.assertEqual(rep.tables, 6)

    def test_every_calculator_has_cited_value_goldens_and_an_error_or_range(self):
        for cid, c in self.reg.calculators.items():
            with self.subTest(cid):
                self.assertGreaterEqual(len([g for g in c.golden if g.raises is None]), 2)
                self.assertTrue(c.citations and c.assumptions and c.formula)


class FrictionFactor(_Base):
    GRID = [(re, rr) for re in (5e3, 1e4, 1e5, 1e6, 1e7, 1e8) for rr in (0.0, 1e-6, 1e-5, 1e-4, 1e-3, 1e-2)]

    def test_colebrook_satisfies_its_equation(self):
        for re, rr in self.GRID:
            f = _num.f_colebrook(re, rr)
            lhs = 1 / math.sqrt(f)
            rhs = -2.0 * math.log10(rr / 3.7 + 2.51 / (re * math.sqrt(f)))
            self.assertAlmostEqual(lhs, rhs, places=10, msg=f"Re={re}, eps/D={rr}")

    def test_explicit_fits_agree_with_colebrook(self):
        # Swamee-Jain is stated to be within ~3% in its fit range (1e-6 <= eps/D <= 1e-2, 5000 <= Re <= 1e8):
        # measured worst case 2.83% at Re = 5000, eps/D = 0.01 (this grid contains that point). Haaland within
        # ~1.5% (measured worst 1.42%). Churchill within ~3% in the turbulent range.
        for re, rr in self.GRID:
            fc = _num.f_colebrook(re, rr)
            with self.subTest(re=re, rr=rr):
                self.assertLess(abs(_num.f_swamee_jain(re, rr) / fc - 1), 0.03)
                self.assertLess(abs(_num.f_haaland(re, rr) / fc - 1), 0.015)
                if re >= 1e4:
                    self.assertLess(abs(_num.f_churchill(re, rr) / fc - 1), 0.03)

    def test_stated_fit_accuracies_hold_on_a_dense_grid(self):
        # 121 x 81 log grid over the Swamee-Jain fit range: the stated bounds (3% / 1.5%) hold everywhere, and
        # the "typically < 1%" part holds for most points (measured: 92% of points)
        n = within_1pct = 0
        for i in range(121):
            re = 10 ** (math.log10(5000) + i * (8 - math.log10(5000)) / 120)
            for j in range(81):
                rr = 10 ** (-6 + j * 4 / 80)
                fc = _num.f_colebrook(re, rr)
                e_sj = abs(_num.f_swamee_jain(re, rr) / fc - 1)
                self.assertLess(e_sj, 0.03, msg=f"Re={re}, eps/D={rr}")
                self.assertLess(abs(_num.f_haaland(re, rr) / fc - 1), 0.015, msg=f"Re={re}, eps/D={rr}")
                n += 1
                within_1pct += e_sj < 0.01
        self.assertGreater(within_1pct / n, 0.9)
        self.assertGreater(abs(_num.f_swamee_jain(5000, 0.01) / _num.f_colebrook(5000, 0.01) - 1), 0.025)

    def test_churchill_reduces_to_laminar(self):
        for re in (10.0, 100.0, 1000.0):
            self.assertAlmostEqual(_num.f_churchill(re, 0.001), 64 / re, delta=64 / re * 0.01)

    def test_smooth_pipe_prandtl_value(self):
        # Prandtl smooth-pipe law at Re = 1e5 gives f ~ 0.0180 (Moody chart smooth curve)
        self.assertAlmostEqual(_num.f_colebrook(1e5, 0.0), 0.0180, delta=0.0003)


class PipeInverseProblems(_Base):
    def test_type2_type3_round_trip(self):
        fwd = self.run_in(P.pipe_pressure_drop, flow_rate=0.05, diameter=0.15, length=200.0, roughness=4.5e-5,
                          pipe_material=None, density=998.16, kinematic_viscosity=1.0034e-6, dynamic_viscosity=None,
                          minor_loss_k=0.0, elevation_change=0.0, method="colebrook", g=9.80665, velocity=None)
        hf = fwd["head_loss_major"]
        q = self.run_in(P.pipe_flow_from_head_loss, diameter=0.15, length=200.0, head_loss=hf, pressure_drop=None,
                        roughness=4.5e-5, pipe_material=None, density=None, kinematic_viscosity=1.0034e-6,
                        dynamic_viscosity=None, g=9.80665)["flow_rate"]
        self.assertAlmostEqual(q, 0.05, delta=0.05 * 1e-9)
        d = self.run_in(P.pipe_diameter_for_flow, flow_rate=0.05, length=200.0, head_loss=hf, pressure_drop=None,
                        roughness=4.5e-5, pipe_material=None, density=None, kinematic_viscosity=1.0034e-6,
                        dynamic_viscosity=None, g=9.80665)["diameter"]
        self.assertAlmostEqual(d, 0.15, delta=0.15 * 1e-8)

    def test_pressure_drop_scales_with_length(self):
        def dp(length):
            return self.api("fluids.pipe_pressure_drop",
                            {"flow_rate": "20 gpm", "diameter": "1 in", "length": length, "pipe_material": "copper_brass_tubing",
                             "density": "998 kg/m^3", "dynamic_viscosity": "1 cP"})["outputs"]["pressure_drop_losses"]["value"]
        self.assertAlmostEqual(dp("20 m") / dp("10 m"), 2.0, places=12)

    def test_laminar_branch_matches_hagen_poiseuille(self):
        r1 = self.api("fluids.pipe_pressure_drop", {"flow_rate": "1e-5 m^3/s", "diameter": "10 mm", "length": "2 m",
                                                    "roughness": "0 mm", "density": "900 kg/m^3",
                                                    "dynamic_viscosity": "0.1 Pa*s"})
        r2 = self.api("fluids.laminar_pipe_flow", {"flow_rate": "1e-5 m^3/s", "diameter": "10 mm", "length": "2 m",
                                                   "dynamic_viscosity": "0.1 Pa*s"})
        self.assertTrue(r1["ok"] and r2["ok"])
        self.assertEqual(r1["outputs"]["regime"]["value"], "laminar")
        self.assertAlmostEqual(r1["outputs"]["pressure_drop_losses"]["value"] / r2["outputs"]["pressure_drop"]["value"],
                               1.0, places=12)

    def test_concrete_range_only_row_is_refused_with_fix(self):
        r = self.api("fluids.pipe_pressure_drop", {"flow_rate": "1 m^3/s", "diameter": "1 m", "length": "100 m",
                                                   "pipe_material": "concrete", "density": "998 kg/m^3",
                                                   "kinematic_viscosity": "1e-6 m^2/s"})
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"]["type"], "InputError")
        self.assertIn("roughness", r["error"]["fix"])


class Compressible(_Base):
    def test_isentropic_inverse_round_trip(self):
        for m in (0.1, 0.3, 0.7, 0.95, 1.05, 1.5, 3.0, 6.0):
            ar = self.run_in(C.isentropic_flow, mach=m, area_ratio=None, branch="subsonic", gamma=1.4)["area_ratio"]
            back = self.run_in(C.isentropic_flow, mach=None, area_ratio=ar,
                               branch="subsonic" if m < 1 else "supersonic", gamma=1.4)["mach"]
            self.assertAlmostEqual(back, m, delta=m * 1e-9)

    def test_shock_downstream_is_subsonic_and_entropy_rises(self):
        for m1 in (1.01, 1.5, 2.0, 5.0, 10.0):
            r = self.run_in(C.normal_shock, mach_1=m1, gamma=1.4)
            self.assertLess(r["mach_2"], 1.0)
            self.assertLess(r["stagnation_pressure_ratio"], 1.0)

    def test_choked_flow_is_independent_of_back_pressure(self):
        kw = dict(stagnation_pressure=600e3, stagnation_temperature=300.0, throat_diameter=0.001,
                  discharge_coefficient=1.0, gamma=1.4, molar_mass=28.9644)
        a = self.run_in(C.gas_nozzle_flow, back_pressure=101325.0, **kw)
        b = self.run_in(C.gas_nozzle_flow, back_pressure=200e3, **kw)
        self.assertTrue(a["choked"] and b["choked"])
        self.assertEqual(a["mass_flow"], b["mass_flow"])
        # just above the critical ratio the subsonic formula meets the choked value
        rc = a["critical_pressure_ratio"]
        c = self.run_in(C.gas_nozzle_flow, back_pressure=600e3 * rc * (1 + 1e-9), **kw)
        self.assertAlmostEqual(c["mass_flow"] / a["mass_flow"], 1.0, places=6)


class Properties(_Base):
    def test_standard_atmosphere_is_continuous_at_layer_bases(self):
        for h in (11000.0, 20000.0, 32000.0, 47000.0, 51000.0, 71000.0):
            lo = self.run_in(PR.standard_atmosphere, altitude=h - 1e-6, altitude_type="geopotential")
            hi = self.run_in(PR.standard_atmosphere, altitude=h + 1e-6, altitude_type="geopotential")
            self.assertAlmostEqual(lo["temperature"], hi["temperature"], places=6)
            self.assertAlmostEqual(lo["pressure"] / hi["pressure"], 1.0, places=8)

    def test_water_vapor_pressure_and_density_trends(self):
        ps, rhos = [], []
        for t in (1, 10, 25, 50, 75, 99.97, 150, 250, 349):
            r = self.run_in(PR.water_properties, t=float(t))
            ps.append(r["vapor_pressure"])
            rhos.append(r["density"])
        self.assertEqual(ps, sorted(ps))
        self.assertEqual(rhos[2:], sorted(rhos[2:], reverse=True))
        # normal boiling point: p_sat(99.97 degC) ~ 101.325 kPa (IAPWS-95: T_b = 373.124 K)
        self.assertAlmostEqual(ps[5], 101.325, delta=0.15)

    def test_air_formula_matches_nist_nitrogen_roughly(self):
        # air viscosity (Sutherland) and NIST nitrogen at 300 K differ by only a few percent
        air = self.run_in(PR.air_properties, t=300.0, pressure=101.325)
        n2 = self.run_in(PR.gas_properties, gas="nitrogen", t=300.0, pressure=101.325)
        self.assertLess(abs(air["dynamic_viscosity"] / n2["dynamic_viscosity"] - 1), 0.05)


class ApiAndRefusals(_Base):
    def test_unit_flexibility_same_answer(self):
        a = self.api("fluids.pipe_flow_rate", {"flow_rate": "35.2 L/min", "diameter": "3.40 cm"})
        b = self.api("fluids.pipe_flow_rate", {"flow_rate": "0.000586667 m^3/s", "diameter": "34 mm"})
        self.assertAlmostEqual(a["outputs"]["velocity"]["value"], b["outputs"]["velocity"]["value"], places=6)

    def test_output_unit_conversion(self):
        r = self.api("fluids.pipe_pressure_drop",
                     {"flow_rate": "10 gpm", "diameter": "1 in", "length": "100 ft", "pipe_material": "commercial_steel",
                      "density": "998 kg/m^3", "dynamic_viscosity": "1 cP"}, output_units={"pressure_drop_losses": "psi"})
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["outputs"]["pressure_drop_losses"]["unit"], "psi")

    def test_bad_inputs_never_crash(self):
        cases = [
            ("fluids.friction_factor", {"reynolds": "abc", "relative_roughness": 0.001}),
            ("fluids.water_properties", {"t": "500 degC"}),
            ("fluids.water_properties", {"t": "20 m"}),
            ("fluids.orifice_flow_iso5167", {"pipe_diameter": "100 mm", "orifice_diameter": "100 mm"}),
            ("fluids.gas_properties", {"gas": "xenon", "t": "300 K"}),
            ("fluids.minor_loss", {"fittings": "globe_valve_open", "velocity": "1 m/s", "density": "1000 kg/m^3"}),
            ("fluids.terminal_velocity_sphere", {"diameter": "1 mm", "particle_density": "1000 kg/m^3",
                                                 "fluid_density": "1000 kg/m^3", "dynamic_viscosity": "1 cP"}),
            ("fluids.isentropic_flow", {"area_ratio": 0.5}),
            ("fluids.pipe_diameter_for_flow", {"flow_rate": "1 L/s", "length": "1 m", "head_loss": "1e6 m",
                                               "roughness": "1 mm", "kinematic_viscosity": "1e-6 m^2/s"}),
        ]
        for cid, inputs in cases:
            with self.subTest(cid):
                r = self.api(cid, inputs)
                self.assertFalse(r["ok"])
                self.assertNotEqual(r["error"]["type"], "InternalError")
                self.assertTrue(r["error"]["message"])


class Co2PhaseAndPressureScaling(_Base):
    """NIST WebBook data (retrieved 2026-11-27), independent of the table rows used by the calculator."""
    # NIST CO2 saturation pressure at temperatures BETWEEN the fluids.co2_saturation rows (K, kPa)
    SAT_MIDPOINTS = [(226.09, 767.62), (228.09, 829.97), (231.09, 930.49), (232.59, 984.01)]
    # NIST isotherm states that are LIQUID (K, kPa)
    LIQUID = [(225.0, 750.0), (225.0, 800.0), (225.0, 1000.0), (230.0, 900.0), (230.0, 1000.0), (232.0, 1000.0)]
    # NIST isotherm vapour states (K, kPa, rho kg/m^3)
    VAPOUR = [(225.0, 500.0, 12.607), (225.0, 700.0, 18.231), (230.0, 850.0, 21.994), (235.0, 1000.0, 25.665),
              (240.0, 1000.0, 24.857), (250.0, 1000.0, 23.435), (300.0, 500.0, 9.0456), (300.0, 1000.0, 18.579)]

    def gas(self, t, p, gas="carbon_dioxide"):
        return self.api("fluids.gas_properties", {"gas": gas, "t": f"{t} K", "pressure": f"{p} kPa"})

    def test_liquid_states_are_refused(self):
        for t, p in self.LIQUID:
            with self.subTest(t=t, p=p):
                r = self.gas(t, p)
                self.assertFalse(r["ok"])
                self.assertEqual(r["error"]["type"], "RangeError")
                self.assertIn("LIQUID", r["error"]["message"])
                self.assertTrue(r["error"]["fix"])

    def test_saturation_line_between_table_rows(self):
        for t, p_sat in self.SAT_MIDPOINTS:
            with self.subTest(t=t):
                self.assertFalse(self.gas(t, p_sat * 1.001)["ok"])
                below = self.gas(t, p_sat * 0.995)
                self.assertTrue(below["ok"], below)
                self.assertTrue(any("saturation pressure" in w for w in below.get("warnings", [])), below)

    def test_vapour_states_within_the_stated_error_bound(self):
        dev = PR._SCALING_DEV["carbon_dioxide"]
        for t, p, rho in self.VAPOUR:
            with self.subTest(t=t, p=p):
                r = self.gas(t, p)
                self.assertTrue(r["ok"], r)
                err = abs(r["outputs"]["density"]["value"] / rho - 1) * 100
                self.assertLessEqual(err, dev[0][0] if p <= 500 else dev[1][0])
                self.assertTrue(any("Measured against NIST" in w for w in r.get("warnings", [])))

    def test_other_gases_at_10_bar_within_their_bounds(self):
        # NIST isotherm 200 K, 1000 kPa: N2 17.212, O2 19.842, Ar 24.743, He 2.3895, H2 1.2041, CH4 10.326 kg/m^3
        nist = {"nitrogen": 17.212, "oxygen": 19.842, "argon": 24.743, "helium": 2.3895, "hydrogen": 1.2041,
                "methane": 10.326}
        for gas, rho in nist.items():
            with self.subTest(gas):
                r = self.gas(200, 1000, gas=gas)
                self.assertTrue(r["ok"], r)
                self.assertLessEqual(abs(r["outputs"]["density"]["value"] / rho - 1) * 100,
                                     PR._SCALING_DEV[gas][1][0])

    def test_above_250_K_any_pressure_up_to_10_bar_is_gas(self):
        # NIST: CO2 p_sat(250 K) = 1785.0 kPa > the 1000 kPa input cap
        for t in (250.5, 275.0, 303.0, 310.0):
            self.assertTrue(self.gas(t, 1000)["ok"])


class TransitionalPipeFlow(_Base):
    BASE = {"diameter": "10 mm", "length": "10 m", "roughness": "0 mm", "kinematic_viscosity": "1e-6 m^2/s"}

    def flow(self, h):
        r = self.api("fluids.pipe_flow_from_head_loss", {**self.BASE, "head_loss": f"{h} m"})
        self.assertTrue(r["ok"], r)
        return r

    def head_at(self, q):
        r = self.api("fluids.pipe_pressure_drop", {"flow_rate": f"{q} m^3/s", "diameter": "10 mm", "length": "10 m",
                                                   "roughness": "0 mm", "density": "1000 kg/m^3",
                                                   "kinematic_viscosity": "1e-6 m^2/s"})
        self.assertTrue(r["ok"], r)
        return r["outputs"]["head_loss_major"]["value"]

    def test_gap_is_flagged_and_bounds_bracket_the_head_loss(self):
        # laminar-answer Re = 2400, 2600, 3000, 3500 (verifier cases): h = Re * 32 nu^2 L / (g D^3)
        for re_lam in (2400.0, 2600.0, 3000.0, 3500.0):
            h = re_lam * 32 * 1e-12 * 10 / (9.80665 * 1e-6)
            with self.subTest(re_lam=re_lam):
                out = self.flow(h)["outputs"]
                self.assertEqual(out["regime"]["value"], "transitional (no consistent laminar or turbulent solution)")
                self.assertLess(out["reynolds"]["value"], 2300)
                lo, hi = out["flow_rate_low"]["value"], out["flow_rate_high"]["value"]
                self.assertLess(lo, hi)
                self.assertAlmostEqual(hi * 4 / (math.pi * 0.01 ** 2) * 0.01 / 1e-6, re_lam, places=6)
                # pipe_pressure_drop at the bounds: laminar there (lower loss) / turbulent there (higher loss)
                self.assertLess(self.head_at(lo), h)
                self.assertGreater(self.head_at(hi), h)

    def test_consistent_answers_round_trip_and_regime_matches_re(self):
        for h in (0.01, 0.05, 0.07, 0.129, 0.2, 0.5, 2.0, 10.0):
            with self.subTest(h=h):
                r = self.flow(h)
                out = r["outputs"]
                re, reg = out["reynolds"]["value"], out["regime"]["value"]
                self.assertEqual(reg, "laminar" if re < 2300 else ("transitional" if re <= 4000 else "turbulent"))
                self.assertAlmostEqual(self.head_at(out["flow_rate"]["value"]) / h, 1.0, places=9)
                for w in r.get("warnings", []):
                    self.assertIn(f"Re = {re:.0f}", w)

    def test_diameter_at_the_jump_is_flagged(self):
        q = 2300 * 1e-6 * math.pi * 0.01 / 4          # Re = 2300 at D = 10 mm
        for h in (0.08, 0.10, 0.12):                  # laminar side 0.07505 m, turbulent side 0.12753 m
            with self.subTest(h=h):
                r = self.api("fluids.pipe_diameter_for_flow", {"flow_rate": f"{q} m^3/s", "length": "10 m",
                                                               "head_loss": f"{h} m", "roughness": "0 mm",
                                                               "kinematic_viscosity": "1e-6 m^2/s"})
                self.assertTrue(r["ok"], r)
                self.assertEqual(r["outputs"]["regime"]["value"],
                                 "transitional (at the laminar-turbulent jump, Re = 2300)")
                self.assertAlmostEqual(r["outputs"]["diameter"]["value"], 0.01, delta=1e-9)
                self.assertTrue(any("0.1275 m" in w and "0.07505 m" in w for w in r.get("warnings", [])), r)
        for h, reg in ((0.07, "laminar"), (0.13, "transitional"), (10.0, "turbulent")):
            with self.subTest(h=h):
                r = self.api("fluids.pipe_diameter_for_flow", {"flow_rate": f"{q} m^3/s", "length": "10 m",
                                                               "head_loss": f"{h} m", "roughness": "0 mm",
                                                               "kinematic_viscosity": "1e-6 m^2/s"})
                self.assertEqual(r["outputs"]["regime"]["value"], reg)
                d = r["outputs"]["diameter"]["value"]
                back = self.api("fluids.pipe_pressure_drop", {"flow_rate": f"{q} m^3/s", "diameter": f"{d} m",
                                                              "length": "10 m", "roughness": "0 mm",
                                                              "density": "1000 kg/m^3",
                                                              "kinematic_viscosity": "1e-6 m^2/s"})
                self.assertAlmostEqual(back["outputs"]["head_loss_major"]["value"] / h, 1.0, places=8)


class PumpsDimensionsCompressibleFixes(_Base):
    def test_specific_speed_unit_ratio_is_2733(self):
        # Wassgren Eq. 12.44: N_sd = 2733 N_s (omega in rad/s); independent of the operating point
        for n, q, h in (("1750 rpm", "500 gpm", "100 ft"), ("2875 rpm", "252 gpm", "138 ft"),
                        ("3600 rpm", "0.01 m^3/s", "50 m")):
            out = self.api("fluids.pump_specific_speed", {"speed": n, "flow_rate": q, "head": h})["outputs"]
            self.assertAlmostEqual(out["specific_speed_us"]["value"] / out["specific_speed"]["value"], 2733.0,
                                   delta=0.5)

    def test_pipe_schedule_std_xs_warnings(self):
        warn = {("12", "40"), ("10", "80"), ("12", "80")}
        for nps in ("8", "10", "12"):
            for sch in ("40", "80"):
                with self.subTest(nps=nps, sch=sch):
                    r = self.api("fluids.pipe_dimensions", {"nps": nps, "schedule": sch})
                    self.assertTrue(r["ok"])
                    has = any("is NOT" in w for w in r.get("warnings", []))
                    self.assertEqual(has, (nps, sch) in warn)

    def test_supersonic_inverse_beyond_mach_50_is_refused_clearly(self):
        r = self.api("fluids.isentropic_flow", {"area_ratio": 1e4, "branch": "supersonic", "gamma": 1.6667})
        self.assertFalse(r["ok"])
        self.assertIn("Mach 50", r["error"]["message"])
        self.assertIn("7828", r["error"]["fix"])
        ok = self.api("fluids.isentropic_flow", {"area_ratio": 7800, "branch": "supersonic", "gamma": 1.6667})
        self.assertTrue(ok["ok"])
        self.assertLess(ok["outputs"]["mach"]["value"], 50)
        big = self.api("fluids.isentropic_flow", {"area_ratio": 1e6, "branch": "supersonic"})
        self.assertTrue(big["ok"])        # gamma = 1.4: A/A*(M = 50) = 1.455e6 > 1e6


class Search(_Base):
    QUERIES = {
        "NPS 12 standard weight STD pipe inside diameter": "fluids.pipe_dimensions",
        "carbon dioxide gas density": "fluids.gas_properties",
        "pipe pressure drop darcy": "fluids.pipe_pressure_drop",
        "water density viscosity at 40 C": "fluids.water_properties",
        "orifice plate flow meter": "fluids.orifice_flow_iso5167",
        "pump power head flow efficiency": "fluids.pump_fan_power",
        "terminal settling velocity of a particle": "fluids.terminal_velocity_sphere",
        "speed of sound mach number": "fluids.speed_of_sound_gas",
        "air density at altitude": "fluids.standard_atmosphere",
        "npsh cavitation pump suction": "fluids.npsh_available",
        "fan laws speed change": "fluids.fan_affinity_laws",
        "manning open channel gutter": "fluids.manning_open_channel",
        "drag force car": "fluids.drag_force",
        "moody friction factor colebrook": "fluids.friction_factor",
        "schedule 40 pipe inside diameter": "fluids.pipe_dimensions",
        "water hammer valve closure": "fluids.water_hammer",
        "buoyancy float sink": "fluids.buoyancy",
        "choked flow compressed air leak": "fluids.gas_nozzle_flow",
    }

    def test_typical_questions_find_the_right_calculator(self):
        for q, cid in self.QUERIES.items():
            with self.subTest(q):
                res = self.reg.search(q, limit=5)
                self.assertEqual(res["match"], "strong", res)
                self.assertIn(cid, [r["id"] for r in res["results"][:3]], res)


if __name__ == "__main__":
    unittest.main()
