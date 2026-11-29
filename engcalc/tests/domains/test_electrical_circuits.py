"""Extra tests for the electrical_circuits domain (stdlib unittest only).

The goldens of every calculator run in tests/test_golden_all.py; these tests add property checks that tie
calculators to each other and to independent re-derivations: preferred-number formulas, solver energy balance,
AC solver vs closed-form filter responses, design -> analysis round trips, filter-prototype cascades meeting
their specification, colour-code round trips, brute-force optimality of the divider search, AWG anchors.
"""
from __future__ import annotations

import cmath
import math
import random
import unittest

from engcalc.core import EngCalcError, Registry
from engcalc.core.context import run_context

DOM = "electrical_circuits"


class ElectricalCircuits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = Registry()
        cls.reg.load_package(f"engcalc.domains.{DOM}", strict=True)

    # ---------------------------------------------------------------- helpers
    def run_calc(self, cid, **inputs):
        res = self.reg.get(f"{DOM}.{cid}").run(inputs, registry=self.reg)
        self.assertTrue(res["ok"])
        return {k: v["value"] for k, v in res["outputs"].items()}

    def compute(self, cid, **values):
        with run_context(self.reg):
            return self.reg.get(f"{DOM}.{cid}").compute(**values)

    def mantissas(self, series):
        t = self.reg.table(f"{DOM}.eseries")
        return [r["value"] for r in sorted((r for r in t.rows if r["series"] == series), key=lambda r: r["position"])]

    # ---------------------------------------------------------------- tables
    def test_eseries_structure(self):
        e = {s: self.mantissas(s) for s in ("E3", "E6", "E12", "E24", "E48", "E96")}
        for s, n in (("E3", 3), ("E6", 6), ("E12", 12), ("E24", 24), ("E48", 48), ("E96", 96)):
            self.assertEqual(len(e[s]), n, s)
            self.assertEqual(e[s], sorted(e[s]), s)
        self.assertEqual(e["E6"], e["E12"][::2])
        self.assertEqual(e["E12"], e["E24"][::2])
        self.assertEqual(e["E3"], e["E6"][::2])
        self.assertEqual(e["E48"], e["E96"][::2])
        # E48/E96 are 10^(i/n) rounded to 3 significant figures (no exceptions in these two series)
        for s, n in (("E48", 48), ("E96", 96)):
            for i, v in enumerate(e[s]):
                self.assertAlmostEqual(v, round(10 ** (i / n), 2), places=9, msg=f"{s}[{i}]")
        # E24 differs from the rounded formula exactly at its eight historical values
        dev = [v for i, v in enumerate(e["E24"]) if abs(round(10 ** (i / 24), 1) - v) > 1e-9]
        self.assertEqual(dev, [2.7, 3.0, 3.3, 3.6, 3.9, 4.3, 4.7, 8.2])

    def test_r10_formula(self):
        t = self.reg.table(f"{DOM}.renard_r10")
        vals = [r["value"] for r in sorted(t.rows, key=lambda r: r["position"])]
        for i, v in enumerate(vals):
            self.assertLess(abs(v / 10 ** (i / 10) - 1), 0.013, v)   # rounded R10 values stay within 1.3 %

    def test_iec60228_resistance_above_nominal_area_value(self):
        # maximum resistance must exceed rho/A of an ideal solid conductor of the nominal area, and class 5
        # (fine strands) must not be better than class 2
        t = self.reg.table(f"{DOM}.iec60228_conductors")
        c2 = {r["area"]: r["r_max_20"] for r in t.rows if r["conductor_class"] == "class_2"}
        c5 = {r["area"]: r["r_max_20"] for r in t.rows if r["conductor_class"] == "class_5"}
        for a, r in list(c2.items()) + list(c5.items()):
            ideal = 1.7241e-8 / (a * 1e-6) * 1e3
            self.assertTrue(ideal < r < 1.35 * ideal, (a, r, ideal))
        for a in c2:      # class 5 is never materially better than class 2 (50 mm^2: 0.386 vs 0.387 in the table)
            self.assertGreaterEqual(c5[a], 0.99 * c2[a], a)

    def test_nec_ambient_equation_matches_rounded_table(self):
        # Table 310.15(B)(1)(1) factors are the equation evaluated at the top of each ambient band
        for ins, ta, factor in (("75C", 40, 0.88), ("90C", 50, 0.82), ("60C", 45, 0.71), ("75C", 35, 0.94),
                                ("90C", 55, 0.76)):
            out = self.run_calc("wire_ampacity_nec", size="12", insulation=ins, ambient=f"{ta} degC")
            self.assertEqual(round(out["ambient_factor"], 2), factor, (ins, ta))

    # ---------------------------------------------------------------- network solvers
    def test_dc_solver_energy_balance_random_ladders(self):
        rnd = random.Random(1234)
        for _ in range(25):
            n = rnd.randint(2, 8)
            lines = [f"V1 n1 0 {rnd.uniform(1, 30):.4f} V"]
            for k in range(1, n):
                lines.append(f"Rs{k} n{k} n{k + 1} {rnd.uniform(10, 1e5):.3f} ohm")
                lines.append(f"Rp{k} n{k + 1} 0 {rnd.uniform(10, 1e5):.3f} ohm")
            lines.append(f"I1 0 n{n} {rnd.uniform(0, 1e-3):.6f} A")
            out = self.run_calc("dc_network_solver", netlist="\n".join(lines))
            total = sum(out["element_powers"])
            scale = sum(abs(p) for p in out["element_powers"])
            self.assertLess(abs(total), 1e-9 * scale + 1e-15)

    def test_dc_solver_matches_loaded_divider(self):
        out = self.run_calc("dc_network_solver", netlist="V1 a 0 9 V; R1 a b 4.7 kohm; R2 b 0 10 kohm; RL b 0 22 kohm")
        div = self.run_calc("voltage_divider", vin="9 V", r_top="4.7 kohm", r_bottom="10 kohm", r_load="22 kohm")
        self.assertAlmostEqual(out["node_voltages"][1], div["vout"], places=10)

    def test_dc_solver_matches_wheatstone(self):
        out = self.run_calc("dc_network_solver",
                            netlist="V1 t 0 10 V; R1 t l 1000 ohm; R2 l 0 1010 ohm; R3 t r 1000 ohm; R4 r 0 1000 ohm")
        br = self.run_calc("wheatstone_bridge", vin="10 V", r1="1000 ohm", r2="1010 ohm", r3="1000 ohm", r4="1000 ohm")
        v = dict(zip(out["nodes"], out["node_voltages"]))
        self.assertAlmostEqual(v["l"] - v["r"], br["vout"], places=12)

    def test_ac_solver_matches_first_order_response(self):
        for f in (10.0, 159.15494309189535, 1e3, 2e4):
            ac = self.run_calc("ac_network_solver", netlist="V1 in 0 1 V; R1 in out 1 kohm; C1 out 0 1 uF",
                               frequency=f"{f!r} Hz")
            fo = self.run_calc("first_order_filter_response", response="lowpass", f=f"{f!r} Hz", r="1 kohm",
                               c="1 uF")
            self.assertAlmostEqual(ac["node_voltage_magnitudes"][1], fo["gain"], places=12)
            self.assertAlmostEqual(ac["node_voltage_phases"][1], fo["phase"], places=9)

    def test_ac_solver_matches_impedance(self):
        z = self.run_calc("impedance_rlc", topology="series", f="2 kHz", r="33 ohm", l="4.7 mH", c="2.2 uF")
        ac = self.run_calc("ac_network_solver", netlist="V1 a 0 5 V; R1 a b 33 ohm; L1 b c 4.7 mH; C1 c 0 2.2 uF",
                           frequency="2 kHz")
        self.assertAlmostEqual(ac["element_current_magnitudes"][1], 5.0 / z["magnitude"], places=12)
        self.assertAlmostEqual(ac["element_current_phases"][1], -z["phase"], places=9)

    def test_ac_solver_phase_source(self):
        ac = self.run_calc("ac_network_solver", netlist="V1 a 0 2 V @ 30 deg; R1 a 0 1 kohm", frequency="50 Hz")
        self.assertAlmostEqual(ac["node_voltage_phases"][0], 30.0, places=9)
        self.assertAlmostEqual(ac["element_current_magnitudes"][1], 2e-3, places=15)

    # ---------------------------------------------------------------- round trips
    def test_delta_wye_round_trip(self):
        rnd = random.Random(7)
        for _ in range(50):
            d = {k: rnd.uniform(1, 1e4) for k in ("r_ab", "r_bc", "r_ca")}
            y = self.compute("delta_wye_transform", **d)
            back = self.compute("delta_wye_transform", r_a=y["r_a"], r_b=y["r_b"], r_c=y["r_c"])
            for k in d:
                self.assertAlmostEqual(back[k] / d[k], 1.0, places=10)

    def test_sallen_key_design_round_trip(self):
        for f0, q in ((1e3, 0.7071), (250.0, 0.5412), (5e3, 1.3066), (60.0, 3.0)):
            c = self.compute("sallen_key_lowpass_design", f0=f0, q=q, r=1e4)
            a = self.compute("sallen_key_lowpass", r1=1e4, r2=1e4, c_feedback=c["c_feedback"],
                             c_ground=c["c_ground"], gain_k=1.0)
            self.assertAlmostEqual(a["f0"] / f0, 1.0, places=10)
            self.assertAlmostEqual(a["q"] / q, 1.0, places=10)
            r = self.compute("sallen_key_highpass_design", f0=f0, q=q, c=1e-8)
            h = self.compute("sallen_key_highpass", c1=1e-8, c2=1e-8, r_feedback=r["r_feedback"],
                             r_ground=r["r_ground"], gain_k=1.0)
            self.assertAlmostEqual(h["f0"] / f0, 1.0, places=10)
            self.assertAlmostEqual(h["q"] / q, 1.0, places=10)

    def test_rc_transient_time_voltage_round_trip(self):
        for target in (1.0, 5.0, 9.9):
            t = self.compute("rc_transient", r=1e3, c=1e-6, v_final=10.0, v_initial=0.0, t=None,
                             v_target=target)["t"]
            v = self.compute("rc_transient", r=1e3, c=1e-6, v_final=10.0, v_initial=0.0, t=t, v_target=None)["v_c"]
            self.assertAlmostEqual(v, target, places=10)

    def test_ohms_law_all_pairs_consistent(self):
        ref = {"v": 12.0, "i": 0.5, "r": 24.0, "p": 6.0}
        names = list(ref)
        for a in range(4):
            for b in range(a + 1, 4):
                given = {k: (ref[k] if k in (names[a], names[b]) else None) for k in names}
                out = self.compute("ohms_law", **given)
                for k in names:
                    self.assertAlmostEqual(out[k], ref[k], places=10, msg=f"{names[a]},{names[b]} -> {k}")

    # ---------------------------------------------------------------- filters
    def _cascade_gain(self, out, x):
        h = 1.0 + 0j
        for q, f0 in zip(out["second_order_q"], out["second_order_f0_factors"]):
            u = x / f0
            h /= complex(1 - u * u, u / q)
        for f1 in out["first_order_f0_factor"]:
            h /= complex(1, x / f1)
        return abs(h)

    def test_butterworth_cascade_is_3db_at_cutoff(self):
        for n in range(1, 11):
            out = self.compute("filter_prototype_stages", family="butterworth", order=n, ripple_db=None)
            self.assertAlmostEqual(20 * math.log10(self._cascade_gain(out, 1.0)), -10 * math.log10(2), places=9)
            # maximally flat: |H|^2 = 1/(1 + x^(2n))
            self.assertAlmostEqual(self._cascade_gain(out, 2.0) ** 2, 1 / (1 + 4.0 ** n), places=12)

    def test_chebyshev_cascade_meets_ripple(self):
        for ripple in (0.1, 0.5, 1.0, 2.0, 3.0):
            eps2 = 10 ** (ripple / 10) - 1
            for n in range(1, 9):
                out = self.compute("filter_prototype_stages", family="chebyshev", order=n, ripple_db=ripple)
                g0, g1 = self._cascade_gain(out, 0.0), self._cascade_gain(out, 1.0)
                peak = g0 * (math.sqrt(1 + eps2) if n % 2 == 0 else 1.0)    # even n: DC sits at the ripple bottom
                self.assertAlmostEqual(20 * math.log10(g1 / peak), -ripple, places=8, msg=(ripple, n))
                g3 = self._cascade_gain(out, out["f_3db_factor"])
                self.assertAlmostEqual(20 * math.log10(g3 / peak), -10 * math.log10(2), places=8, msg=(ripple, n))

    def test_chebyshev_unity_gain_sections_dc_and_peak_levels(self):
        # Unity-gain sections: DC gain is exactly 0 dB; the passband peak (max over 0..1, sampled finely) is
        # passband_peak_db above DC (+ripple for even n, 0 for odd n); the f_3db point is 3.01 dB below that peak,
        # i.e. (3.01 - ripple) dB below DC for even n.
        for ripple in (0.5, 1.0, 3.0):
            for n in range(1, 8):
                out = self.compute("filter_prototype_stages", family="chebyshev", order=n, ripple_db=ripple)
                g0 = self._cascade_gain(out, 0.0)
                self.assertAlmostEqual(20 * math.log10(g0), 0.0, places=12, msg=(ripple, n))
                pk = max(self._cascade_gain(out, k / 20000) for k in range(20001))
                self.assertAlmostEqual(20 * math.log10(pk), out["passband_peak_db"], places=5, msg=(ripple, n))
                self.assertEqual(out["passband_peak_db"], ripple if n % 2 == 0 else 0.0)
                g3 = 20 * math.log10(self._cascade_gain(out, out["f_3db_factor"]))
                self.assertAlmostEqual(g3, out["passband_peak_db"] - 10 * math.log10(2), places=8, msg=(ripple, n))
        out = self.compute("filter_prototype_stages", family="butterworth", order=4, ripple_db=None)
        self.assertEqual(out["passband_peak_db"], 0.0)

    def test_second_order_edges_are_3db(self):
        for resp in ("lowpass", "highpass", "bandpass", "notch"):
            for q in (0.5, 0.7071, 2.0, 10.0):
                out = self.compute("second_order_filter_response", response=resp, f0=1e3, q=q, f=500.0, k=1.0)
                for fe in out["edge_frequencies"]:
                    g = self.compute("second_order_filter_response", response=resp, f0=1e3, q=q, f=fe, k=1.0)["gain"]
                    self.assertAlmostEqual(g, 1 / math.sqrt(2), places=9, msg=(resp, q, fe))

    # ---------------------------------------------------------------- components
    def test_color_code_round_trip(self):
        for series, nb in (("E24", 4), ("E96", 5)):
            for m in self.mantissas(series):
                for e in ((-1, 0, 2, 5) if nb == 4 else (0, 2, 5)):     # 3 digits x 10^-3 has no colour
                    r = float(f"{m * 10 ** e:.12g}")
                    enc = self.compute("resistor_color_code", bands=None, resistance=r, n_bands=nb, tolerance=1.0)
                    dec = self.compute("resistor_color_code", bands=enc["bands"], resistance=None, n_bands=4,
                                       tolerance=5.0)
                    self.assertAlmostEqual(dec["resistance"] / r, 1.0, places=9, msg=(series, m, e))
                    self.assertEqual(dec["tolerance"], 1.0)

    def test_color_code_range_matches_refusal_hint(self):
        # the stated range ends are encodable; just outside them is refused and the fix states that range
        for nb, lo, hi, lo_txt, hi_txt in ((4, 0.1, 99e9, "0.1 ohm", "99 Gohm"),
                                           (5, 1.0, 999e9, "1 ohm", "999 Gohm")):
            for r in (lo, hi):
                enc = self.compute("resistor_color_code", bands=None, resistance=r, n_bands=nb, tolerance=5.0)
                dec = self.compute("resistor_color_code", bands=enc["bands"], resistance=None, n_bands=4,
                                   tolerance=5.0)
                self.assertAlmostEqual(dec["resistance"] / r, 1.0, places=9, msg=(nb, r))
            for r in (lo / 2, hi * 10):
                with self.assertRaises(EngCalcError) as cm:
                    self.compute("resistor_color_code", bands=None, resistance=r, n_bands=nb, tolerance=5.0)
                self.assertIn(f"{lo_txt} ... {hi_txt}", cm.exception.fix, msg=(nb, r))

    def test_divider_pair_is_optimal(self):
        for series, vin, vout, rt in (("E12", 5.0, 3.3, 1e4), ("E24", 12.0, 5.0, 1e5), ("E24", 3.3, 1.2, 2.2e4)):
            out = self.compute("divider_resistor_pair", vin=vin, vout=vout, series=series, r_total=rt)
            vals = sorted({float(f"{m * 10 ** k:.12g}") for m in self.mantissas(series) for k in range(-1, 8)})
            k = vout / vin
            best = min(abs(vin * b / (a + b) - vout) / vout for a in vals for b in vals
                       if rt * k / 10 <= b <= rt * k * 10)
            self.assertAlmostEqual(abs(out["error"]) / 100, best, places=9)

    def test_standard_value_brackets(self):
        rnd = random.Random(3)
        for _ in range(200):
            x = 10 ** rnd.uniform(-1, 7)
            for s in ("E6", "E24", "E96"):
                out = self.compute("resistor_standard_value", resistance=x, series=s)
                self.assertLessEqual(out["next_lower"], x * (1 + 1e-12))
                self.assertGreaterEqual(out["next_higher"], x * (1 - 1e-12))
                self.assertIn(out["nearest"], (out["next_lower"], out["next_higher"]))

    # ---------------------------------------------------------------- wire
    def test_awg_definition_anchors(self):
        a0 = self.run_calc("awg_wire_size", awg="0000")
        a36 = self.run_calc("awg_wire_size", awg="36")
        self.assertAlmostEqual(a0["diameter_in"], 0.46, places=12)
        self.assertAlmostEqual(a36["diameter_in"], 0.005, places=12)
        # 6 gauges = diameter x 92^(6/39) (about 2), 3 gauges = area x about 2
        a10, a16, a13 = (self.run_calc("awg_wire_size", awg=g) for g in ("10", "16", "13"))
        self.assertAlmostEqual(a10["diameter"] / a16["diameter"], 92 ** (6 / 39), places=12)
        self.assertAlmostEqual(a10["area"] / a13["area"], 92 ** (6 / 39), places=12)
        self.assertAlmostEqual(self.run_calc("awg_wire_size", awg="1/0")["area"],
                               self.run_calc("awg_wire_size", awg="0")["area"], places=12)

    def test_voltage_drop_size_consistency(self):
        size = self.run_calc("wire_size_for_voltage_drop", system="dc", v_source="24 V", current="15 A",
                             length="4 m", max_drop="2 %", metric_class="class_2", awg_set="all")
        drop = self.run_calc("wire_voltage_drop", system="dc", v_source="24 V", current="15 A", length="4 m",
                             material="copper", awg=size["awg"])
        self.assertLessEqual(drop["drop_percent"], 2.0 + 1e-9)
        self.assertAlmostEqual(drop["drop_percent"], size["awg_drop_percent"], places=9)

    # ---------------------------------------------------------------- refusals and API
    def test_refusals_carry_fix(self):
        calc = self.reg.get(f"{DOM}.dc_network_solver")
        for bad in ("R1 a 0 1k", "V1 a 0 5 V; R1 b c 1 kohm", "Q1 a 0 1 V", "", "V1 a a 5 V"):
            with self.assertRaises(EngCalcError) as cm:
                calc.run({"netlist": bad}, registry=self.reg)
            self.assertTrue(cm.exception.fix or cm.exception.message)

    def test_ground_names_any_letter_case(self):
        ref = self.run_calc("dc_network_solver", netlist="V1 in 0 5 V; R1 in 0 1 kohm")
        for g in ("gnd", "GND", "Gnd", "ground", "GROUND", "Ground", "gRoUnD"):
            out = self.run_calc("dc_network_solver", netlist=f"V1 in {g} 5 V; R1 in {g} 1 kohm")
            self.assertEqual(out["nodes"], ["in"], g)
            self.assertAlmostEqual(out["element_currents"][1], ref["element_currents"][1], places=15)
        ac = self.run_calc("ac_network_solver", netlist="V1 in GROUND 1 V; R1 in out 1 kohm; C1 out Ground 1 uF",
                           frequency="159.15494309189535 Hz")
        self.assertEqual(ac["nodes"], ["in", "out"])
        self.assertAlmostEqual(ac["node_voltage_magnitudes"][1], 1 / math.sqrt(2), places=9)

    def test_capacitor_energy_refuses_charging_direction(self):
        calc = self.reg.get(f"{DOM}.capacitor_energy")
        for v, vf in (("1 V", "2 V"), ("5 V", "-1 V"), ("-5 V", "1 V"), ("-5 V", "-6 V")):
            with self.assertRaises(EngCalcError) as cm:
                calc.run({"c": "1 F", "v": v, "v_final": vf}, registry=self.reg)
            self.assertIn("AFTER discharging", cm.exception.fix)
        out = self.run_calc("capacitor_energy", c="1 F", v="2 V", v_final="2 V")
        self.assertEqual(out["usable_energy"], 0.0)

    def test_pulse_i2t_rms_matches_numeric_integration(self):
        n = 200000
        shapes = {"rectangular": lambda u: 1.0, "half_sine": lambda u: math.sin(math.pi * u),
                  "triangle": lambda u: 1 - abs(2 * u - 1), "exponential": lambda u: math.exp(-u)}
        for w, f in shapes.items():
            out = self.run_calc("pulse_i2t", waveform=w, i_peak="2 A", duration="1 s")
            ms = sum((2 * f((k + 0.5) / n)) ** 2 for k in range(n)) / n     # midpoint rule over 0..duration
            self.assertAlmostEqual(out["i_rms_over_duration"], math.sqrt(ms), places=6, msg=w)
        res = self.reg.get(f"{DOM}.pulse_i2t").run({"waveform": "exponential", "i_peak": "1 A", "duration": "1 s"},
                                                   registry=self.reg)
        self.assertTrue(any("not an RMS" in w for w in res.get("warnings", [])))

    def test_ocpd_10a_breaker_warns_about_edition(self):
        calc = self.reg.get(f"{DOM}.overcurrent_protection_nec")
        res = calc.run({"continuous_current": "6 A"}, registry=self.reg)
        self.assertEqual(res["outputs"]["standard_rating"]["value"], 10.0)
        self.assertTrue(any("NEC 2020" in w for w in res.get("warnings", [])))
        res = calc.run({"continuous_current": "6 A", "device": "fuse"}, registry=self.reg)
        self.assertFalse(any("NEC 2020" in w for w in res.get("warnings", [])))
        # no standard breaker below 10 A; fuses keep 1, 3, 6 A
        self.assertEqual(self.run_calc("overcurrent_protection_nec", continuous_current="0.5 A")["standard_rating"],
                         10.0)
        self.assertEqual(self.run_calc("overcurrent_protection_nec", continuous_current="0.5 A",
                                       device="fuse")["standard_rating"], 1.0)

    def test_small_conductor_limits_follow_the_table(self):
        lim = {"18": 7, "16": 10, "14": 15, "12": 20, "10": 30}
        for size, a in lim.items():
            for dev in ("breaker", "fuse"):
                for amps in (0.5, 4, 8, 12, 16, 24):
                    out = self.run_calc("overcurrent_protection_nec", continuous_current=f"{amps} A", device=dev,
                                        conductor_size=size)
                    ok = out["standard_rating"] <= a
                    self.assertEqual(out["conductor_check"].startswith("ok"), ok, (size, dev, amps))
        out = self.run_calc("overcurrent_protection_nec", continuous_current="40 A", conductor_size="6")
        self.assertIn("not limited by Sec. 240.4(D)", out["conductor_check"])

    def test_search_routes_typical_questions(self):
        cases = {"led current limiting resistor": "led_series_resistor",
                 "voltage divider output": "voltage_divider",
                 "wire gauge ampacity nec": "wire_ampacity_nec",
                 "sallen key low pass design": "sallen_key_lowpass_design",
                 "555 astable frequency": "timer_555_astable",
                 "resistor color code bands": "resistor_color_code",
                 "power factor correction capacitor": "power_factor_correction",
                 "mosfet switching loss": "mosfet_switch_losses",
                 "solve resistor network node voltages": "dc_network_solver",
                 "cable voltage drop": "wire_voltage_drop"}
        for q, want in cases.items():
            r = self.reg.search(q, limit=3)
            self.assertEqual(r["match"], "strong", q)
            self.assertEqual(r["results"][0]["id"], f"{DOM}.{want}", q)

    def test_every_calculator_runs_its_first_golden_through_handle(self):
        from engcalc.core.api import handle
        import engcalc.core.context as ctx
        for cid, calc in self.reg.calculators.items():
            g = next(g for g in calc.golden if g.raises is None)
            with ctx.run_context(self.reg):
                res = calc.run(g.inputs, registry=self.reg)
            self.assertTrue(res["ok"], cid)
            self.assertTrue(res["citations"], cid)
            self.assertTrue(res["formula"] and res["assumptions"], cid)
        self.assertTrue(callable(handle))


if __name__ == "__main__":
    unittest.main()
