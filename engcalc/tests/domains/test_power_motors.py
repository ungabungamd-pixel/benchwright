"""Extra tests for the power_motors domain (stdlib unittest only).

1. The domain is loaded ON ITS OWN (strict), so its goldens and table checks run even if another domain is
   temporarily broken.
2. Cross-checks between calculators and physical balances: these verify each formula against an independent
   relation (inverse problems, energy balances), not against its own output.
3. Refusals: out-of-range and inconsistent inputs give RangeError/InputError, never an internal error.
4. Search routes typical questions to this domain with a strong match.
"""
from __future__ import annotations

import math
import unittest

from engcalc.core import Registry, check_registry
from engcalc.core.context import run_context
from engcalc.core.errors import EngCalcError, InputError, RangeError
from engcalc.domains.power_motors import batteries as B
from engcalc.domains.power_motors import drives as D
from engcalc.domains.power_motors import motors as M
from engcalc.domains.power_motors import regulators as R
from engcalc.domains.power_motors import solar as S
from engcalc.domains.power_motors import steppers as ST

PKG = "engcalc.domains.power_motors"


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = Registry()
        cls.reg.load_package(PKG, strict=True)

    def run_in(self, calc, **values):
        with run_context(self.reg):
            return calc.compute(**values)


class IsolatedGoldens(_Base):
    def test_domain_loads_and_all_goldens_pass(self):
        rep = check_registry(self.reg, domain="power_motors")
        self.assertEqual(rep.load_errors, {})
        self.assertGreaterEqual(rep.calculators, 45)
        self.assertGreaterEqual(rep.tables, 4)
        for g in rep.goldens:
            with self.subTest(f"{g.calculator} golden[{g.index}]"):
                self.assertTrue(g.passed, f"{g.message} (source: {g.source})")
        for tid, ok, msg in rep.table_checks:
            with self.subTest(tid):
                self.assertTrue(ok, msg)

    def test_every_calculator_has_two_value_goldens_and_a_published_one_where_claimed(self):
        n_published = 0
        for cid, c in self.reg.calculators.items():
            vg = [g for g in c.golden if g.raises is None]
            self.assertGreaterEqual(len(vg), 2, cid)
            n_published += sum(g.kind == "published" for g in c.golden)
        self.assertGreaterEqual(n_published, 6)


class ConverterConsistency(_Base):
    def test_buck_inductor_round_trip(self):
        # L sized for a ripple ratio, then fed back, must reproduce that ripple (eta = 1: TI Eqs. agree)
        a = self.run_in(R.buck_converter, vin=24.0, vout=5.0, i_out=3.0, f_sw=4e5, efficiency=1.0,
                        inductance=None, ripple_ratio=0.3)
        b = self.run_in(R.buck_converter, vin=24.0, vout=5.0, i_out=3.0, f_sw=4e5, efficiency=1.0,
                        inductance=a["inductance"], ripple_ratio=None)
        self.assertAlmostEqual(b["ripple_current"], 0.9, places=12)

    def test_buck_volt_second_balance(self):
        # (Vin - Vout) D Ts = Vout (1 - D) Ts at D = Vout / Vin (Erickson & Maksimovic Ch. 2)
        r = self.run_in(R.buck_converter, vin=12.0, vout=3.3, i_out=1.0, f_sw=1e6, efficiency=1.0,
                        inductance=4.7e-6, ripple_ratio=None)
        d = r["duty"]
        self.assertAlmostEqual((12.0 - 3.3) * d, 3.3 * (1 - d), places=12)
        self.assertAlmostEqual(r["ripple_current"], 3.3 * (1 - d) / (1e6 * 4.7e-6), places=12)

    def test_boost_inductor_round_trip_and_power_balance(self):
        a = self.run_in(R.boost_converter, vin=5.0, vout=12.0, i_out=0.8, f_sw=1e6, efficiency=1.0,
                        inductance=None, ripple_ratio=0.3)
        b = self.run_in(R.boost_converter, vin=5.0, vout=12.0, i_out=0.8, f_sw=1e6, efficiency=1.0,
                        inductance=a["inductance"], ripple_ratio=None)
        self.assertAlmostEqual(b["ripple_current"], 0.3 * 0.8 * 12.0 / 5.0, places=12)
        # lossless: Vin * I_L = Vout * Iout
        self.assertAlmostEqual(5.0 * b["inductor_current"], 12.0 * 0.8, places=12)

    def test_buck_boost_conversion_ratio(self):
        for topo, sign in (("inverting_buck_boost", -1), ("sepic", 1), ("cuk", -1)):
            r = self.run_in(R.buck_boost_duty, topology=topo, vin=9.0, vout=15.0)
            self.assertAlmostEqual(r["conversion_ratio"], sign * 15.0 / 9.0, places=12)

    def test_feedback_divider_all_three_unknowns_agree(self):
        v = self.run_in(R.feedback_divider, vref=0.8, vout=None, r_top=47e3, r_bottom=10e3, i_fb=None)["vout"]
        rt = self.run_in(R.feedback_divider, vref=0.8, vout=v, r_top=None, r_bottom=10e3, i_fb=None)["r_top"]
        rb = self.run_in(R.feedback_divider, vref=0.8, vout=v, r_top=47e3, r_bottom=None, i_fb=None)["r_bottom"]
        self.assertAlmostEqual(rt, 47e3, places=6)
        self.assertAlmostEqual(rb, 10e3, places=6)

    def test_ldo_dissipation_equals_input_minus_output_power(self):
        r = self.run_in(R.linear_regulator, vin=7.0, vout=5.0, i_load=0.3, i_quiescent=5e-3, dropout_voltage=None)
        self.assertAlmostEqual(r["p_dissipation"], 7.0 * r["input_current"] - r["output_power"], places=12)


class BatteryConsistency(_Base):
    def test_runtime_solve_for_each(self):
        t = self.run_in(B.battery_runtime, capacity=3.0, current=0.6, runtime=None, usable_fraction=0.9)["runtime"]
        c = self.run_in(B.battery_runtime, capacity=None, current=0.6, runtime=t, usable_fraction=0.9)["capacity"]
        i = self.run_in(B.battery_runtime, capacity=3.0, current=None, runtime=t, usable_fraction=0.9)["current"]
        self.assertAlmostEqual(c, 3.0, places=12)
        self.assertAlmostEqual(i, 0.6, places=12)

    def test_peukert_fit_reproduces_runtime(self):
        k = 1.25
        t2 = self.run_in(B.battery_peukert_runtime, rated_capacity=100.0, rated_hours=20.0, current=25.0,
                         peukert_exponent=k)["runtime"]
        fit = self.run_in(B.battery_peukert_exponent, current_1=5.0, runtime_1=20.0, current_2=25.0, runtime_2=t2)
        self.assertAlmostEqual(fit["peukert_exponent"], k, places=10)

    def test_pack_design_is_minimal_and_sufficient(self):
        r = self.run_in(B.battery_pack_design, target_voltage=36.0, required_energy=700.0, peak_current=45.0,
                        cell_voltage=3.6, cell_capacity=4.0, cell_max_current=15.0, series_rule="at_least")
        self.assertGreaterEqual(r["pack_voltage"], 36.0 - 1e-9)
        self.assertGreaterEqual(r["pack_energy"], 700.0 - 1e-9)
        self.assertGreaterEqual(r["pack_max_current"], 45.0 - 1e-9)
        p1 = r["cells_parallel"] - 1
        if p1 >= 1:   # one fewer parallel cell must fail a requirement
            self.assertTrue(p1 * 4.0 * r["pack_voltage"] < 700.0 or p1 * 15.0 < 45.0)

    def test_pack_design_exact_integer_needs_no_extra_cell(self):
        r = self.run_in(B.battery_pack_design, target_voltage=12.8, required_energy=76.8, peak_current=15.0,
                        cell_voltage=3.2, cell_capacity=6.0, cell_max_current=15.0, series_rule="at_least")
        self.assertEqual((r["cells_series"], r["cells_parallel"]), (4, 1))

    def test_under_load_power_balance(self):
        r = self.run_in(B.battery_under_load, open_circuit_voltage=11.1, internal_resistance=0.07, current=15.0)
        self.assertAlmostEqual(11.1 * 15.0, r["load_power"] + r["heat"], places=9)
        mp = self.run_in(B.battery_under_load, open_circuit_voltage=11.1, internal_resistance=0.07,
                         current=r["max_power_current"])
        self.assertAlmostEqual(mp["load_power"], r["max_power"], places=9)

    def test_supercap_round_trip(self):
        t = self.run_in(B.supercap_holdup, capacitance=1.0, holdup_time=None, v_start=5.0, v_min=2.5,
                        load_power=0.5, efficiency=0.85)["holdup_time"]
        c = self.run_in(B.supercap_holdup, capacitance=None, holdup_time=t, v_start=5.0, v_min=2.5,
                        load_power=0.5, efficiency=0.85)["capacitance"]
        self.assertAlmostEqual(c, 1.0, places=12)


class MotorConsistency(_Base):
    def test_kv_kt_round_trip(self):
        a = self.run_in(M.motor_constants, kv=920.0, kt=None, ke=None)
        b = self.run_in(M.motor_constants, kv=None, kt=a["kt"], ke=None)
        self.assertAlmostEqual(b["kv"], 920.0, places=9)
        self.assertAlmostEqual(a["kv"] * a["kt"] * 1000.0, 30000.0 / math.pi, places=8)  # maxon p. 36

    def test_operating_point_energy_balance_and_inverse(self):
        kw = dict(voltage=24.0, resistance=0.8, kt=0.06, no_load_current=0.3)
        r = self.run_in(M.dc_motor_operating_point, torque=0.4, speed=None, current=None, **kw)
        omega = r["speed"] * 2 * math.pi / 60
        friction = 0.06 * 0.3 * omega
        self.assertAlmostEqual(r["input_power"], r["output_power"] + r["copper_loss"] + friction, places=9)
        back = self.run_in(M.dc_motor_operating_point, torque=None, speed=omega, current=None, **kw)
        self.assertAlmostEqual(back["torque"], 0.4, places=9)

    def test_datasheet_max_efficiency_matches_operating_point(self):
        ds = self.run_in(M.dc_motor_from_datasheet, voltage=12.0, no_load_speed=588.0, no_load_current=0.2,
                         stall_torque=0.196, stall_current=10.0)
        op = self.run_in(M.dc_motor_operating_point, voltage=12.0, resistance=ds["resistance"], kt=ds["kt"],
                         no_load_current=0.2, torque=None, speed=None, current=ds["current_at_max_efficiency"])
        self.assertAlmostEqual(op["efficiency"], ds["max_efficiency"], places=9)
        self.assertAlmostEqual(op["speed"], ds["speed_at_max_efficiency"], places=6)
        # efficiency is lower on both sides of the optimum
        for i in (ds["current_at_max_efficiency"] * 0.8, ds["current_at_max_efficiency"] * 1.25):
            e = self.run_in(M.dc_motor_operating_point, voltage=12.0, resistance=1.2, kt=0.02, no_load_current=0.2,
                            torque=None, speed=None, current=i)["efficiency"]
            self.assertLess(e, ds["max_efficiency"])

    def test_winding_resistance_inverse(self):
        r = self.run_in(M.winding_resistance_temperature, material="copper", r_ref=3.3, t_ref=22.0, r_hot=None,
                        t_hot=95.0)["r_hot"]
        t = self.run_in(M.winding_resistance_temperature, material="copper", r_ref=3.3, t_ref=22.0, r_hot=r,
                        t_hot=None)["t_hot"]
        self.assertAlmostEqual(t, 95.0, places=9)

    def test_winding_temperature_heat_balance(self):
        r = self.run_in(M.motor_winding_temperature, current=1.5, r_ref=2.0, t_ref=25.0, rth_winding_housing=4.0,
                        rth_housing_ambient=9.0, t_ambient=30.0, max_winding_temperature=None)
        self.assertAlmostEqual(r["temperature_rise"], r["copper_loss"] * 13.0, places=9)

    def test_insulation_class_warning(self):
        res = M.motor_winding_temperature.run({"current": "3 A", "r_ref": "1 ohm", "rth_winding_housing": "6 K/W",
                                               "rth_housing_ambient": "4 K/W", "t_ambient": "40 degC",
                                               "insulation_class": "A"}, registry=self.reg)
        self.assertGreater(res["outputs"]["winding_temperature"]["value"], 105.0)
        self.assertTrue(any("class A" in w for w in res.get("warnings", [])))
        used = [t["table"] for t in res.get("tables_used", [])]
        self.assertIn("power_motors.insulation_classes", used)

    def test_regen_energy_balance(self):
        r = self.run_in(M.regen_bus_voltage_rise, inertia=2e-4, speed_from=400.0, speed_to=100.0, efficiency=0.9,
                        bus_capacitance=2.2e-3, bus_voltage=48.0, max_bus_voltage=60.0)
        self.assertAlmostEqual(0.5 * 2.2e-3 * (r["final_bus_voltage"] ** 2 - 48.0 ** 2), r["energy_to_bus"], places=9)

    def test_winding_selection_line_passes_through_point(self):
        r = self.run_in(M.motor_winding_selection, operating_speed=4000.0, operating_torque=0.05,
                        speed_torque_gradient=8000.0, supply_voltage=12.0, speed_margin=0.0)
        # on the speed-torque line of that winding at 12 V, the speed at 0.05 N*m equals 4000 rpm
        self.assertAlmostEqual(r["min_speed_constant"] * 12.0 - 8000.0 * 0.05, 4000.0, places=9)

    def test_rms_of_constant_torque_is_that_torque(self):
        r = self.run_in(M.motor_rms_torque, torques=[0.7, 0.7, 0.7], durations=[1.0, 2.0, 0.5],
                        rated_continuous_torque=None)
        self.assertAlmostEqual(r["rms_torque"], 0.7, places=12)

    # maxon catalogue April 2005 p. 77, RE 25 10 W (order numbers 118740-118748), Motor Data lines 2, 3, 4, 6, 7
    # (inputs) and 8, 13, 14, 15 (published results): U [V], n0 [rpm], MH [mNm], I0 [mA], IA [mA], R [ohm],
    # eta_max [%], kM [mNm/A], kn [rpm/V]
    RE25 = [(4.5, 5370, 131, 80, 16500, 0.273, 87, 7.97, 1200), (8.0, 5330, 132, 45, 9230, 0.867, 87, 14.3, 669),
            (9.0, 5240, 119, 39, 7310, 1.23, 86, 16.3, 585), (12.0, 4860, 129, 26, 5500, 2.18, 87, 23.4, 407),
            (15.0, 4990, 131, 22, 4570, 3.28, 87, 28.5, 335), (18.0, 4790, 126, 17, 3520, 5.11, 87, 35.7, 268),
            (24.0, 5200, 136, 14, 3100, 7.73, 87, 43.8, 218), (32.0, 5530, 144, 12, 2610, 12.3, 87, 55.0, 173),
            (48.0, 5090, 132, 7, 1470, 32.6, 87, 89.7, 106)]

    # line 12 'Max. power output at nominal voltage' [mW], by nominal voltage
    RE25_PMAX_MW = {4.5: 18400, 8.0: 18300, 9.0: 16300, 12.0: 16400, 15.0: 17000, 18.0: 15700, 24.0: 18500,
                    32.0: 20700, 48.0: 17500}

    def _re25(self, row, conv):
        u, n0, mh, i0, ia = row[:5]
        return self.run_in(M.dc_motor_from_datasheet, voltage=u, no_load_speed=n0 * math.pi / 30,
                           no_load_current=i0 / 1000, stall_torque=mh / 1000, stall_current=ia / 1000,
                           stall_torque_convention=conv)

    def test_datasheet_reproduces_every_maxon_re25_winding(self):
        for row in self.RE25:
            with self.subTest(voltage=row[0]):
                r = self._re25(row, "maxon")
                self.assertAlmostEqual(r["resistance"] / row[5], 1.0, delta=0.01)
                self.assertAlmostEqual(r["max_efficiency"] * 100 / row[6], 1.0, delta=0.01)
                self.assertAlmostEqual(r["kt"] * 1000 / row[7], 1.0, delta=0.01)
                self.assertAlmostEqual(r["kv"] / row[8], 1.0, delta=0.01)
                self.assertAlmostEqual(r["max_power"] * 1000 / self.RE25_PMAX_MW[row[0]], 1.0, delta=0.01)

    def test_maxon_stall_torque_is_km_times_starting_current(self):
        # the data sheet's MH matches kM x IA (maxon convention) at least as well as kM x (IA - I0) on every
        # column, and strictly better in total
        err_maxon = err_shaft = 0.0
        for u, n0, mh, i0, ia, r, eta, km, kn in self.RE25:
            err_maxon += abs(km * ia / 1000 - mh)
            err_shaft += abs(km * (ia - i0) / 1000 - mh)
        self.assertLess(err_maxon, err_shaft)

    def test_stall_torque_convention_only_moves_the_torque_side(self):
        row = (12.0, 8020, 16.68, 36, 1200)
        a, b = self._re25(row, "shaft"), self._re25(row, "maxon")
        for k in ("resistance", "ke", "kv", "max_efficiency", "current_at_max_efficiency", "speed_at_max_efficiency",
                  "speed_at_max_power"):
            self.assertAlmostEqual(a[k], b[k], places=12, msg=k)
        self.assertAlmostEqual(b["kt"], 0.0139, places=12)               # MH / IA
        self.assertAlmostEqual(a["kt"] / b["kt"], 1.2 / 1.164, places=12)  # IA / (IA - I0)
        self.assertAlmostEqual(b["stall_torque_shaft"], 0.0139 * 1.164, places=12)

    def test_datasheet_warns_and_points_to_the_other_convention(self):
        inputs = {"voltage": "12 V", "no_load_speed": "8020 rpm", "no_load_current": "36 mA",
                  "stall_torque": "16.68 mN*m", "stall_current": "1.2 A"}
        res = M.dc_motor_from_datasheet.run(inputs, registry=self.reg)
        self.assertTrue(any("stall_torque_convention = 'maxon'" in w for w in res.get("warnings", [])),
                        res.get("warnings"))
        res = M.dc_motor_from_datasheet.run({**inputs, "stall_torque_convention": "maxon"}, registry=self.reg)
        self.assertEqual(res.get("warnings", []), [])

    def test_winding_temperature_refuses_beyond_any_winding_and_warns_above_hottest_class(self):
        base = {"r_ref": "1 ohm", "rth_winding_housing": "6 K/W", "rth_housing_ambient": "4 K/W",
                "t_ambient": "25 degC"}
        with self.assertRaises(RangeError):      # verifier case: 3244 degC used to be returned as a success
            M.motor_winding_temperature.run({**base, "current": "4.9 A"}, registry=self.reg)
        res = M.motor_winding_temperature.run({**base, "current": "3.5 A"}, registry=self.reg)
        self.assertGreater(res["outputs"]["winding_temperature"]["value"], 220.0)
        self.assertTrue(any("hottest insulation class (R, 220 degC)" in w for w in res.get("warnings", [])))
        res = M.motor_winding_temperature.run({**base, "current": "2 A"}, registry=self.reg)
        self.assertEqual(res.get("warnings", []), [])

    def test_winding_temperature_refusal_is_continuous_with_the_heat_balance(self):
        # just below the 300 degC bound the result still satisfies dT = P Rth
        kw = dict(r_ref=1.0, t_ref=25.0, rth_winding_housing=6.0, rth_housing_ambient=4.0, t_ambient=25.0,
                  max_winding_temperature=None, insulation_class=None)
        r = self.run_in(M.motor_winding_temperature, current=3.6, **kw)   # 283.9 degC
        self.assertLess(r["winding_temperature"], 300.0)
        self.assertAlmostEqual(r["temperature_rise"], r["copper_loss"] * 10.0, places=9)
        with self.assertRaises(RangeError):
            self.run_in(M.motor_winding_temperature, current=3.7, **kw)   # 314.8 degC

    def test_bldc_frequency_cites_chapman_5e_chapter_3(self):
        from engcalc.domains.power_motors._refs import CH_FREQ, CH_SLIP
        self.assertTrue(CH_FREQ.locator.startswith("Ch. 3 'AC Machinery Fundamentals'"), CH_FREQ.locator)
        self.assertTrue(CH_SLIP.locator.startswith("Ch. 6 'Induction Motors'"), CH_SLIP.locator)


class DriveConsistency(_Base):
    def test_gearmotor_forward_inverse(self):
        req = self.run_in(D.gearmotor_motor_requirement, load_torque=3.0, load_speed=40.0, ratio=27.0,
                          efficiency=0.7)
        out = self.run_in(D.gearmotor_output, motor_torque=req["motor_torque"], motor_speed=req["motor_speed"],
                          ratio=27.0, efficiency=0.7)
        self.assertAlmostEqual(out["output_torque"], 3.0, places=12)
        self.assertAlmostEqual(out["output_speed"], 40.0, places=12)

    def test_optimal_ratio_maximises_load_acceleration(self):
        jl, jm = 0.02, 1.5e-5
        iopt = self.run_in(D.gear_inertia_matching, load_inertia=jl, motor_inertia=jm, ratio=10.0)["optimal_ratio"]

        def acc(i):
            return i / (jm * i * i + jl)
        self.assertGreater(acc(iopt), acc(iopt * 1.1))
        self.assertGreater(acc(iopt), acc(iopt / 1.1))

    def test_wheel_drive_power_equals_torque_times_speed(self):
        r = self.run_in(D.wheel_drive_sizing, mass=15.0, wheel_diameter=0.12, driven_wheels=2, speed=0.8,
                        rolling_coefficient=0.03, acceleration=0.2, slope=5.0, efficiency=1.0,
                        friction_coefficient=None, drive_weight_fraction=1.0)
        omega = r["wheel_speed"] * 2 * math.pi / 60
        self.assertAlmostEqual(2 * r["wheel_torque"] * omega, r["wheel_power"], places=9)

    def test_traction_warning(self):
        with run_context(self.reg):
            res = D.wheel_drive_sizing.run({"mass": "10 kg", "wheel_diameter": "0.1 m", "driven_wheels": 2,
                                            "speed": "1 m/s", "rolling_coefficient": 0.02, "slope": "30 deg",
                                            "friction_coefficient": 0.3}, registry=self.reg)
        self.assertTrue(any("WHEEL SLIP" in w for w in res.get("warnings", [])))

    def test_stepper_speed_round_trip(self):
        f = self.run_in(ST.stepper_speed, step_angle=1.8, microsteps=8, step_rate=None, speed=450.0)["step_rate"]
        n = self.run_in(ST.stepper_speed, step_angle=1.8, microsteps=8, step_rate=f, speed=None)["speed"]
        self.assertAlmostEqual(n, 450.0, places=9)

    def test_pv_at_stc_gives_nameplate(self):
        # ambient chosen so the NOCT model gives a 25 degC cell: Ta = 25 - (45 - 20) * 1000/800 = -6.25 degC
        r = self.run_in(S.pv_module_output, p_stc=400.0, irradiance=1000.0, t_ambient=25.0 - (45.0 - 20.0) * 1000 / 800,
                        noct=45.0, gamma_pmax=-0.0035)
        self.assertAlmostEqual(r["cell_temperature"], 25.0, places=9)
        self.assertAlmostEqual(r["power"], 400.0, places=9)


class LimitChecks(_Base):
    def test_pv_string_exactly_at_the_limit_passes_and_just_above_fails(self):
        cases = [  # (voc, beta, t_min, n, limit) with n * Voc_cold == limit exactly in decimal arithmetic
            (40.0, -0.003, -10.0, 3, 132.6), (36.0, -0.003, -15.0, 4, 161.28), (22.0, -0.0035, -20.0, 4, 101.86)]
        for voc, beta, t, n, lim in cases:
            with self.subTest(limit=lim):
                at = self.run_in(S.pv_string_voltage, voc_stc=voc, beta_voc=beta, t_min=t, modules_series=n,
                                 max_input_voltage=lim)
                self.assertTrue(at["within_limit"])
                self.assertEqual(at["max_modules_series"], n)
                above = self.run_in(S.pv_string_voltage, voc_stc=voc, beta_voc=beta, t_min=t, modules_series=n,
                                    max_input_voltage=lim * (1 - 1e-6))
                self.assertFalse(above["within_limit"])
                self.assertEqual(above["max_modules_series"], n - 1)

    def test_poe_types_table_is_self_consistent(self):
        # P_PSE - P_PD = I^2 R_loop with I = P_PSE / V_PSE (the class power is defined at that current)
        from engcalc.core import get_table
        with run_context(self.reg):
            tbl = get_table("power_motors.poe_types")
        for r in tbl.rows:
            with self.subTest(r["poe_type"]):
                i = r["pse_power_min"] / r["pse_voltage_min"]
                self.assertAlmostEqual(r["pse_power_min"] - i * i * r["loop_resistance_max"], r["pd_power_max"],
                                       delta=0.006 * r["pd_power_max"])   # TI rounds 12.95 -> 13 W, 71.28 -> 71.3 W

    def _poe(self, **inputs):
        return self.reg.calculators["power_motors.poe_cable_loss"].run(inputs, registry=self.reg)

    def test_poe_worst_case_channels_give_no_warning(self):
        for inputs in ({"pd_power": "12.95 W", "v_pse": "44 V", "loop_resistance": "20 ohm", "poe_type": "type1"},
                       {"pd_power": "25.5 W", "v_pse": "50 V", "loop_resistance": "12.5 ohm", "poe_type": "type2"},
                       {"pd_power": "51 W", "v_pse": "50 V", "loop_resistance": "6.25 ohm", "poe_type": "type3"},
                       {"pd_power": "71.3 W", "v_pse": "52 V", "loop_resistance": "6.25 ohm", "poe_type": "type4"}):
            with self.subTest(inputs["poe_type"]):
                self.assertEqual(self._poe(**inputs).get("warnings", []), [])

    def test_poe_degenerate_operating_point_is_flagged(self):
        # verifier case: 24.2 W from 44 V through 20 ohm is the maximum-power-transfer point (V_PD = 22 V, 1.1 A)
        base = {"pd_power": "24.2 W", "v_pse": "44 V", "loop_resistance": "20 ohm"}
        w = self._poe(**base).get("warnings", [])
        self.assertTrue(any("100 % of the most this cable can deliver" in x for x in w), w)
        self.assertTrue(any("below 37 V" in x for x in w), w)
        w = self._poe(**base, poe_type="type1").get("warnings", [])
        for frag in ("exceeds the maximum PD input power 13 W", "minimum static PD input voltage 37 V",
                     "exceeds 0.35 A"):
            self.assertTrue(any(frag in x for x in w), (frag, w))

    def test_poe_type2_above_13w_needs_42_5_volts(self):
        w = self._poe(pd_power="20 W", v_pse="50 V", loop_resistance="20 ohm", poe_type="type2").get("warnings", [])
        self.assertTrue(any("minimum static PD input voltage 42.5 V" in x for x in w), w)
        self.assertTrue(any("12.5 ohm worst-case channel" in x for x in w), w)
        # the same 20 W at a healthy 3 ohm channel is fine
        self.assertEqual(self._poe(pd_power="20 W", v_pse="50 V", loop_resistance="3 ohm",
                                   poe_type="type2").get("warnings", []), [])

    def test_generic_dc_feed_gets_no_poe_warnings(self):
        self.assertEqual(self._poe(pd_power="5 W", v_pse="12 V", loop_resistance="1 ohm").get("warnings", []), [])


class Refusals(_Base):
    CASES = [
        ("power_motors.buck_converter", {"vin": "5 V", "vout": "3.3 V", "i_out": "1 A", "f_sw": "1 MHz",
                                         "efficiency": "50 %", "inductance": "2.2 uH"}, RangeError),   # D >= 1
        ("power_motors.boost_converter", {"vin": "5 V", "vout": "12 V", "i_out": "1 A", "f_sw": "1 MHz",
                                          "inductance": "1 uH", "ripple_ratio": 0.3}, InputError),     # both given
        ("power_motors.stepper_resolution", {"step_angle": "1.7 deg", "lead": "8 mm"}, RangeError),
        ("power_motors.induction_motor_slip", {"frequency": "50 Hz", "poles": 3, "speed": "900 rpm"}, InputError),
        ("power_motors.linear_regulator", {"vin": "3.3 V", "vout": "5 V", "i_load": "0.1 A"}, InputError),
        ("power_motors.pv_module_output", {"p_stc": "100 W", "irradiance": "1000 W/m^2", "t_ambient": "25 degC",
                                           "noct": "45 degC", "gamma_pmax": "+0.4 %/K"}, RangeError),
        ("power_motors.battery_pack_voltage_window", {"chemistry": "alkaline_mno2", "cells_series": 2}, RangeError),
        ("power_motors.motor_constants", {"kv": 1000}, InputError),        # bare number on a dimensional input
        ("power_motors.winding_resistance_temperature", {"r_ref": "1 ohm", "t_ref": "20 degC", "r_hot": "0.5 ohm"},
         RangeError),                                                     # -107.5 degC: swapped resistances
        ("power_motors.motor_winding_temperature", {"current": "4.9 A", "r_ref": "1 ohm", "rth_winding_housing":
                                                    "6 K/W", "rth_housing_ambient": "4 K/W", "t_ambient": "25 degC"},
         RangeError),                                                     # 3244 degC
        ("power_motors.dc_motor_from_datasheet", {"voltage": "12 V", "no_load_speed": "6000 rpm",
                                                  "no_load_current": "0.1 A", "stall_torque": "0.1 N*m",
                                                  "stall_current": "5 A", "stall_torque_convention": "catalog"},
         InputError),                                                     # unknown convention
        ("power_motors.poe_cable_loss", {"pd_power": "10 W", "v_pse": "48 V", "loop_resistance": "10 ohm",
                                         "poe_type": "type5"}, InputError),
    ]

    def test_bad_inputs_are_refused_with_the_right_error(self):
        for cid, inputs, err in self.CASES:
            with self.subTest(cid):
                with self.assertRaises(err):
                    self.reg.calculators[cid].run(inputs, registry=self.reg)

    def test_api_never_raises_on_garbage(self):
        from engcalc.core.api import handle
        junk = [None, "", "abc", -1, 0, 1e308, [], {}, "1 furlong", "nan V", "-5 A", True]
        for cid, calc in self.reg.calculators.items():
            for j in junk:
                inputs = {i.name: j for i in calc.inputs}
                with run_context(self.reg):
                    r = handle({"action": "run", "id": cid, "inputs": inputs})
                with self.subTest(cid=cid, junk=repr(j)):
                    self.assertIsInstance(r, dict)
                    if not r.get("ok"):
                        self.assertNotEqual(r["error"]["type"], "InternalError", r["error"])
                        self.assertNotIn("internal error", r["error"]["message"])


class SearchRouting(_Base):
    QUERIES = {
        "how long will my battery last mAh": "power_motors.battery_runtime",
        "battery pack design 18650 cells": "power_motors.battery_pack_design",
        "buck converter inductor ripple": "power_motors.buck_converter",
        "boost converter duty cycle": "power_motors.boost_converter",
        "ldo power dissipation": "power_motors.linear_regulator",
        "kv to torque constant": "power_motors.motor_constants",
        "stepper steps per mm belt": "power_motors.stepper_resolution",
        "robot wheel torque slope": "power_motors.wheel_drive_sizing",
        "servo arm joint torque": "power_motors.robot_arm_joint_torque",
        "how many solar panels do I need": "power_motors.pv_array_sizing",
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
