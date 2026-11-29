"""Extra tests for the pcb_signal domain (the goldens run in tests/test_golden_all.py).

Property and consistency checks: solve-for round trips, agreement between independent methods, limiting cases
with exact answers, table sanity (monotonic standards tables), and single-tool API behaviour for the inputs a
weak model typically gets wrong.
"""
from __future__ import annotations

import json
import math
import unittest

from engcalc.core import Registry, check_registry, handle
from engcalc.core.context import run_context


class PcbSignal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = Registry()
        cls.reg.load_package("engcalc.domains.pcb_signal", strict=True)

    # -------------------------------------------------------------------------------- helpers
    def run_calc(self, cid, **inputs):
        res = self.reg.get("pcb_signal." + cid).run(inputs, registry=self.reg)
        return {k: v["value"] for k, v in res["outputs"].items()}, res

    def call(self, req):
        return handle(req, registry=self.reg)

    # -------------------------------------------------------------------------------- contract
    def test_domain_self_test_passes(self):
        rep = check_registry(self.reg, domain="pcb_signal")
        self.assertTrue(rep.ok, rep.text())
        self.assertGreaterEqual(rep.calculators, 30)
        self.assertEqual(rep.tables, 5)

    # -------------------------------------------------------------------------------- numerics
    def test_elliptic_k_closed_form(self):
        # K(1/sqrt(2)) = Gamma(1/4)^2 / (4 sqrt(pi)) (Abramowitz & Stegun 17.3.x special value)
        from engcalc.domains.pcb_signal._common import ellip_k
        exact = math.gamma(0.25) ** 2 / (4.0 * math.sqrt(math.pi))
        self.assertAlmostEqual(ellip_k(1.0 / math.sqrt(2.0)), exact, places=13)
        self.assertAlmostEqual(ellip_k(0.0), math.pi / 2.0, places=15)

    def test_ipc2221_solve_round_trip(self):
        for layer in ("external", "internal"):
            for i in (0.2, 1.0, 5.0, 20.0):
                for dt in (10.0, 30.0, 100.0):
                    out, _ = self.run_calc("trace_current_ipc2221", current=f"{i} A", temp_rise=f"{dt} K",
                                           thickness="35 um", layer=layer)
                    back, _ = self.run_calc("trace_current_ipc2221", width=f"{out['width_mil']} mil",
                                            temp_rise=f"{dt} K", thickness="35 um", layer=layer)
                    self.assertAlmostEqual(back["current"], i, delta=1e-9 * i)
                    rise, _ = self.run_calc("trace_current_ipc2221", width=f"{out['width_mil']} mil",
                                            current=f"{i} A", thickness="35 um", layer=layer)
                    self.assertAlmostEqual(rise["temp_rise"], dt, delta=1e-9 * dt)

    def test_ipc2221_internal_needs_wider_trace(self):
        # k_int = k_ext/2 -> A_int/A_ext = 2^(1/0.725) at equal current and rise (IPC-2221 Sec. 6.2)
        ext, _ = self.run_calc("trace_current_ipc2221", current="3 A", temp_rise="10 K", thickness="35 um",
                               layer="external")
        inn, _ = self.run_calc("trace_current_ipc2221", current="3 A", temp_rise="10 K", thickness="35 um",
                               layer="internal")
        self.assertAlmostEqual(inn["width"] / ext["width"], 2.0 ** (1.0 / 0.725), places=12)

    def test_microstrip_round_trip_and_monotonic(self):
        for er in (2.2, 3.5, 4.4, 10.2):
            for u in (0.1, 0.5, 1.0, 2.0, 8.0):
                z, _ = self.run_calc("microstrip_impedance", width=f"{u} mm", height="1 mm", er=er, thickness="20 um")
                z_wider, _ = self.run_calc("microstrip_impedance", width=f"{u * 1.05} mm", height="1 mm", er=er,
                                           thickness="20 um")
                self.assertLess(z_wider["z0"], z["z0"])
                self.assertTrue((er + 1) / 2 * 0.95 < z["e_eff"] < er)
                w, _ = self.run_calc("microstrip_impedance", z0_target=f"{z['z0']} ohm", height="1 mm", er=er,
                                     thickness="20 um")
                self.assertAlmostEqual(w["width"], u, delta=1e-9 * u)

    def test_microstrip_methods_agree_roughly(self):
        # Hammerstad-Jensen vs the IPC-2141/AN-905 quick formula: AN-905 states ~3 % for w <= 2h; allow 6 %
        for w in (0.2, 0.5, 1.0, 1.8):
            hj, _ = self.run_calc("microstrip_impedance", width=f"{w} mm", height="1 mm", er=4.3, thickness="35 um")
            ipc, _ = self.run_calc("microstrip_impedance_ipc2141", width=f"{w} mm", height="1 mm", er=4.3,
                                   thickness="35 um")
            self.assertLess(abs(ipc["z0"] / hj["z0"] - 1.0), 0.06, (w, hj["z0"], ipc["z0"]))

    def test_stripline_wheeler_matches_cohn_exact(self):
        for wb in (0.1, 0.2, 0.5, 1.0, 2.0, 5.0):
            out, _ = self.run_calc("stripline_impedance", width=f"{wb} mm", plane_spacing="1 mm", er=1,
                                   thickness="0 um")
            self.assertLess(abs(out["z0"] / out["z0_zero_thickness_exact"] - 1.0), 5e-3, wb)

    def test_stripline_thickness_lowers_impedance_and_round_trips(self):
        thin, _ = self.run_calc("stripline_impedance", width="0.2 mm", plane_spacing="0.5 mm", er=4.2,
                                thickness="0 um")
        thick, _ = self.run_calc("stripline_impedance", width="0.2 mm", plane_spacing="0.5 mm", er=4.2,
                                 thickness="35 um")
        self.assertLess(thick["z0"], thin["z0"])
        back, _ = self.run_calc("stripline_impedance", z0_target=f"{thick['z0']} ohm", plane_spacing="0.5 mm",
                                er=4.2, thickness="35 um")
        self.assertAlmostEqual(back["width"], 0.2, delta=1e-9)

    def test_coupled_stripline_limits(self):
        far, _ = self.run_calc("coupled_stripline", width="0.2 mm", spacing="5 mm", plane_spacing="0.5 mm", er=4)
        self.assertAlmostEqual(far["z0_even"], far["z0_single"], delta=1e-6 * far["z0_single"])
        self.assertAlmostEqual(far["z0_odd"], far["z0_single"], delta=1e-6 * far["z0_single"])
        near, _ = self.run_calc("coupled_stripline", width="0.2 mm", spacing="0.1 mm", plane_spacing="0.5 mm", er=4)
        self.assertGreater(near["z0_even"], near["z0_single"])
        self.assertLess(near["z0_odd"], near["z0_single"])

    def test_cpw_air_has_unit_permittivity_and_ground_lowers_z(self):
        for ground in (False, True):
            out, _ = self.run_calc("cpw_impedance", center_width="0.5 mm", gap="0.2 mm", height="1 mm", er=1,
                                   bottom_ground=ground)
            self.assertAlmostEqual(out["e_eff"], 1.0, places=12)
        cpw, _ = self.run_calc("cpw_impedance", center_width="1 mm", gap="0.2 mm", height="1.6 mm", er=4.4,
                               bottom_ground=False)
        gcpw, _ = self.run_calc("cpw_impedance", center_width="1 mm", gap="0.2 mm", height="1.6 mm", er=4.4,
                                bottom_ground=True)
        self.assertLess(gcpw["z0"], cpw["z0"])

    # -------------------------------------------------------------------------------- wide / thin geometries
    def test_elliptic_ratio_accurate_at_both_ends(self):
        from engcalc.domains.pcb_signal._common import k_of_complement, k_ratio, tanh_modulus, _agm1
        # the two branches of K(k) (AGM and the A&S 17.3.26 limiting form ln(4/k')) meet at k' = 1e-8
        for kp in (1.0000001e-8, 1e-8, 0.9999999e-8):
            agm = math.pi / (2.0 * _agm1(kp))
            self.assertAlmostEqual(k_of_complement(kp) / agm, 1.0, delta=1e-14)
        # small modulus: K(k') -> ln(4/k), K(k) -> pi/2 (the old sqrt(1 - k^2) route lost 3e-6 here)
        self.assertAlmostEqual(k_ratio(1e-6), math.log(4e6) / (math.pi / 2.0), delta=1e-11)
        # reciprocity K(k')/K(k) * K(k)/K(k') = 1, including a modulus that rounds to 1.0 (tanh 30)
        for x in (0.3, 2.0, 10.0, 30.0):
            k, kp, ln_inv = tanh_modulus(x)
            self.assertAlmostEqual(k_ratio(k, kp, ln_inv) * k_ratio(kp, k, -math.log(k)), 1.0, delta=1e-13)

    def test_wide_stripline_is_solved_and_tends_to_parallel_plates(self):
        # tanh(pi W/2b) == 1.0 above W/b ~ 12: these used to be refused as 'too wide'
        for wb in (12.0, 12.17, 12.2, 16.7, 50.0, 1000.0):
            out, res = self.run_calc("stripline_impedance", width=f"{wb} mm", plane_spacing="1 mm", er=1,
                                     thickness="0 um")
            self.assertLess(abs(out["z0"] / out["z0_zero_thickness_exact"] - 1.0), 1.5e-2, wb)
            self.assertTrue(any("W/b" in w for w in res.get("warnings", [])), wb)
        # two parallel-plate lines (each plane b/2 away) in parallel: Z0 -> eta0 b/(4 W) as W/b -> infinity
        big, _ = self.run_calc("stripline_impedance", width="100 mm", plane_spacing="1 mm", er=1, thickness="0 um")
        self.assertAlmostEqual(big["z0_zero_thickness_exact"] / (376.730313668 / 400.0), 1.0, delta=5e-3)
        # both sides of the AGM / asymptotic switch (sech x = 1e-8 at W/b = 12.1683) follow the same smooth
        # function (eta0/4)(pi/2)/ln(4 cosh x), x = pi W/2b, to round-off
        for wb in (12.168, 12.169):
            out, _ = self.run_calc("stripline_impedance", width=f"{wb} mm", plane_spacing="1 mm", er=1,
                                   thickness="0 um")
            x = math.pi * wb / 2.0
            ref = 376.730313668 / 4.0 * (math.pi / 2.0) / math.log(4.0 * math.cosh(x))
            self.assertAlmostEqual(out["z0_zero_thickness_exact"] / ref, 1.0, delta=1e-12, msg=wb)
        out = self.call({"action": "run", "id": "pcb_signal.stripline_impedance",
                         "inputs": {"z0_target": "5 ohm", "plane_spacing": "1 mm", "er": 1}})
        self.assertTrue(out["ok"], out)

    def test_wide_coupled_stripline_is_solved(self):
        out, _ = self.run_calc("coupled_stripline", width="4 mm", spacing="0.3 mm", plane_spacing="0.3 mm", er=4.3)
        self.assertGreater(out["z0_even"], out["z0_single"])
        self.assertLess(out["z0_odd"], out["z0_single"])
        far, _ = self.run_calc("coupled_stripline", width="4 mm", spacing="10 mm", plane_spacing="0.3 mm", er=4.3)
        self.assertAlmostEqual(far["z0_odd"] / far["z0_single"], 1.0, delta=1e-9)

    def test_gcpw_thin_substrate_tends_to_parallel_plate(self):
        prev = None
        for h in (0.01, 0.002, 0.0005):
            out, res = self.run_calc("cpw_impedance", center_width="1 mm", gap="0.2 mm", height=f"{h} mm", er=4.4,
                                     bottom_ground=True)
            pp = 376.730313668 * h / (math.sqrt(4.4) * 1.0)
            ratio = out["z0"] / pp
            self.assertTrue(0.9 < ratio < 1.0, (h, ratio))
            if prev is not None:
                self.assertGreater(ratio, prev)         # fringing shrinks as h -> 0
            prev = ratio
            self.assertTrue(any("parallel-plate" in w for w in res.get("warnings", [])))

    def test_cpw_fix_text_matches_the_branch(self):
        inputs = {"center_width": "1 mm", "gap": "0.2 mm", "height": "0.01 mm", "er": 4.4}
        no_gnd = self.call({"action": "run", "id": "pcb_signal.cpw_impedance",
                            "inputs": dict(inputs, bottom_ground=False)})
        self.assertFalse(no_gnd["ok"])
        self.assertIn("bottom_ground=true", no_gnd["error"]["fix"])
        gnd = self.call({"action": "run", "id": "pcb_signal.cpw_impedance", "inputs": dict(inputs, bottom_ground=True)})
        self.assertTrue(gnd["ok"], gnd)
        bad = self.call({"action": "run", "id": "pcb_signal.cpw_impedance",
                         "inputs": dict(inputs, height="0.0001 mm", bottom_ground=True)})
        self.assertFalse(bad["ok"])
        self.assertNotIn("bottom_ground=true", bad["error"]["fix"])

    def test_cpw_wide_gaps_without_ground_do_not_crash(self):
        # k1 = sinh(pi S/4h)/sinh(pi (S+2W)/4h) < 1e-8 here, so sqrt(1 - k1^2) == 1.0 (used to raise)
        zs = [self.run_calc("cpw_impedance", center_width="1 mm", gap=f"{g} mm", height="1 mm", er=4.4,
                            bottom_ground=False)[0]["z0"] for g in (1, 5, 12, 20, 40)]
        self.assertEqual(zs, sorted(zs))

    # -------------------------------------------------------------------------------- loss validity
    def test_microstrip_loss_refuses_when_skin_depth_exceeds_a_third_of_the_copper(self):
        base = {"width": "0.3 mm", "height": "0.2 mm", "er": 4.4, "tan_delta": 0.02, "length": "1000 mm"}
        low = self.call({"action": "run", "id": "pcb_signal.microstrip_loss",
                         "inputs": dict(base, frequency="100 kHz")})
        self.assertFalse(low["ok"])
        self.assertEqual(low["error"]["type"], "RangeError")
        self.assertIn("trace_resistance", low["error"]["fix"])
        self.assertIn("31.08 MHz", low["error"]["fix"])
        ok, _ = self.run_calc("microstrip_loss", frequency="31.1 MHz", **base)
        # above the cut-off the skin-effect loss is at least the DC strip loss R'/(2 Z0) (2 t/delta_s >= 6 x)
        dc, _ = self.run_calc("trace_resistance", width="0.3 mm", length="1000 mm", thickness="35.56 um")
        dc_db_per_m = dc["r_per_length"] / (2.0 * ok["z0"]) * 20.0 * math.log10(math.e)
        self.assertGreater(ok["loss_conductor"], dc_db_per_m)
        heavy, _ = self.run_calc("microstrip_loss", frequency="10 MHz", thickness="70 um", **base)
        self.assertGreater(heavy["loss_conductor"], 0.0)
        thin = self.call({"action": "run", "id": "pcb_signal.microstrip_loss",
                          "inputs": dict(base, frequency="50 MHz", thickness="17.78 um")})
        self.assertFalse(thin["ok"])

    # -------------------------------------------------------------------------------- source ranges
    def test_differential_microstrip_holds_an905_practical_range(self):
        for z0, ok in (("12 ohm", False), ("19.9 ohm", False), ("20 ohm", True), ("75 ohm", True),
                       ("150 ohm", False), ("150.1 ohm", False)):
            out = self.call({"action": "run", "id": "pcb_signal.differential_microstrip",
                             "inputs": {"z0": z0, "spacing": "0.2 mm", "height": "0.2 mm"}})
            self.assertEqual(out["ok"], ok, (z0, out))
        # z0 = 100 ohm itself is allowed, but Zdiff = 194.6 ohm (s/h = 3) is outside 20..150
        out = self.call({"action": "run", "id": "pcb_signal.differential_microstrip",
                         "inputs": {"z0": "100 ohm", "spacing": "3 mm", "height": "1 mm"}})
        self.assertFalse(out["ok"])
        self.assertIn("150", out["error"]["message"])

    def test_ipc2221_thickness_and_weight_share_limits(self):
        def run(**copper):
            return self.call({"action": "run", "id": "pcb_signal.trace_current_ipc2221",
                              "inputs": dict({"current": "2 A", "temp_rise": "10 K", "layer": "external"}, **copper)})
        for oz, um, ok in ((0.45, 0.45 * 35.56, False), (0.5, 17.78, True), (3.0, 106.68, True),
                           (3.05, 3.05 * 35.56, False)):
            a, b = run(copper_weight=f"{oz} oz/ft^2"), run(thickness=f"{um} um")
            self.assertEqual((a["ok"], b["ok"]), (ok, ok), (oz, a, b))
            if ok:
                self.assertAlmostEqual(a["outputs"]["width"]["value"], b["outputs"]["width"]["value"], places=9)
        self.assertFalse(run(thickness="15 um")["ok"])
        self.assertFalse(run(thickness="110 um")["ok"])

    def test_loaded_line_keeps_inductance(self):
        # Z0' = sqrt(L/(C0 + CD)) and t_pd' = sqrt(L (C0 + CD)): L = Z0 t_pd = Z0' t_pd' is unchanged by loading
        for c_load in ("0 pF", "4 pF", "40 pF"):
            out, _ = self.run_calc("loaded_line", z0="50 ohm", e_eff=3.0, load_capacitance=c_load, length="100 mm")
            unloaded = 50.0 * math.sqrt(3.0) / 299792458.0 * 1e9          # ps/mm * ohm
            self.assertAlmostEqual(out["z0_loaded"] * out["delay_per_length_loaded"] / unloaded, 1.0, delta=1e-12)

    def test_skin_depth_scales_with_inverse_sqrt_frequency(self):
        a, _ = self.run_calc("skin_depth", frequency="1 MHz")
        b, _ = self.run_calc("skin_depth", frequency="100 MHz")
        self.assertAlmostEqual(a["skin_depth"] / b["skin_depth"], 10.0, places=10)

    def test_via_array_scales_with_count(self):
        one, _ = self.run_calc("via_resistance_thermal", drill_diameter="0.3 mm", plating_thickness="25 um",
                               length="1.6 mm")
        nine, _ = self.run_calc("via_resistance_thermal", drill_diameter="0.3 mm", plating_thickness="25 um",
                                length="1.6 mm", count=9)
        self.assertAlmostEqual(nine["r_th_total"] * 9, one["r_th_each"], places=9)

    def test_bulk_capacitance_all_solve_directions(self):
        base = {"capacitance": "200 uF", "current": "1 A", "duration": "10 us", "droop": "50 mV"}
        for missing in base:
            given = {k: v for k, v in base.items() if k != missing}
            out, _ = self.run_calc("bulk_capacitance_droop", **given)
            expect = {"capacitance": 200.0, "current": 1.0, "duration": 10.0, "droop": 0.05}[missing]
            self.assertAlmostEqual(out[missing], expect, delta=1e-12 * expect)

    # -------------------------------------------------------------------------------- tables
    def _rows(self, tid):
        with run_context(self.reg):
            return self.reg.table(tid).describe(max_rows=100000)["rows"]

    def test_ipc2221_table_monotonic(self):
        rows = self._rows("pcb_signal.ipc2221_spacing")
        cats = sorted({r["category"] for r in rows})
        self.assertEqual(cats, ["A5", "A6", "A7", "B1", "B2", "B3", "B4"])
        for c in cats:
            seq = [r["spacing"] for r in sorted((r for r in rows if r["category"] == c), key=lambda r: r["v_max"])]
            self.assertEqual(len(seq), 9)
            self.assertEqual(seq, sorted(seq), c)
        b = {r["category"]: r["spacing"] for r in rows if r["band"] == "301-500"}
        self.assertGreaterEqual(b["B3"], b["B2"])
        self.assertGreaterEqual(b["B2"], b["B1"])

    def test_iec_clearance_and_creepage_tables_monotonic(self):
        cl = self._rows("pcb_signal.iec60664_clearance")
        for pd in ("1", "2", "3"):
            seq = [r["clearance"] for r in sorted((r for r in cl if r["pollution_degree"] == pd),
                                                  key=lambda r: r["impulse_voltage"])]
            self.assertEqual(seq, sorted(seq), pd)
        by = {(r["pollution_degree"], r["impulse_voltage"]): r["clearance"] for r in cl}
        for (pd, u), v in by.items():
            if pd != "1":
                self.assertGreaterEqual(v, by[(str(int(pd) - 1), u)])
        cr = self._rows("pcb_signal.iec60664_creepage")
        cols = sorted({r["column"] for r in cr})
        for c in cols:
            seq = [r["creepage"] for r in sorted((r for r in cr if r["column"] == c), key=lambda r: r["voltage"])]
            self.assertEqual(seq, sorted(seq), c)
        val = {(r["column"], r["voltage"]): r["creepage"] for r in cr}
        for (c, v), x in val.items():
            if c.startswith("pd2") or c.startswith("pd3"):
                self.assertGreaterEqual(x, val[("pd1", v)])
            if c.endswith("mg2"):
                self.assertGreaterEqual(x, val[(c[:-1] + "1", v)])
            if c.endswith("mg3"):
                self.assertGreaterEqual(x, val[(c[:-1] + "2", v)])

    def test_impulse_table_increases_with_category(self):
        rows = self._rows("pcb_signal.iec60664_impulse")
        order = {"I": 0, "II": 1, "III": 2, "IV": 3}
        for v in {r["voltage_ln"] for r in rows}:
            seq = [r["impulse"] for r in sorted((r for r in rows if r["voltage_ln"] == v),
                                                key=lambda r: order[r["category"]])]
            self.assertEqual(seq, sorted(seq))

    def test_reinforced_creepage_is_double_basic(self):
        for v in ("50 V", "230 V", "400 V", "690 V"):
            b, _ = self.run_calc("creepage_iec60664", working_voltage=v, pollution_degree="2", material_group="II",
                                 insulation="basic")
            r, _ = self.run_calc("creepage_iec60664", working_voltage=v, pollution_degree="2", material_group="II",
                                 insulation="reinforced")
            self.assertAlmostEqual(r["creepage"], 2.0 * b["creepage"], places=12)

    def test_low_confidence_rows_are_flagged(self):
        _, res = self.run_calc("creepage_iec60664", working_voltage="230 V", insulation="basic")
        self.assertTrue(any("LOW confidence" in w for w in res.get("warnings", [])))
        _, res = self.run_calc("creepage_iec60664", working_voltage="400 V", material_group="I", insulation="basic")
        self.assertFalse(any("a table row used is LOW" in w for w in res.get("warnings", [])))

    # -------------------------------------------------------------------------------- API / weak-model inputs
    def test_bare_number_is_refused_with_fix(self):
        out = self.call({"action": "run", "id": "pcb_signal.trace_current_ipc2221",
                         "inputs": {"current": 3, "temp_rise": "10 K", "thickness": "35 um", "layer": "external"}})
        self.assertFalse(out["ok"])
        self.assertEqual(out["error"]["field"], "current")
        self.assertIn("3 A", out["error"]["fix"])

    def test_copper_weight_mass_unit_is_refused(self):
        out = self.call({"action": "run", "id": "pcb_signal.trace_current_ipc2221",
                         "inputs": {"current": "1 A", "temp_rise": "10 K", "copper_weight": "1 oz",
                                    "layer": "external"}})
        self.assertFalse(out["ok"])
        self.assertEqual(out["error"]["type"], "DimensionError")
        self.assertIn("oz/ft^2", out["error"]["fix"])

    def test_temperature_rise_given_in_degc_is_a_difference(self):
        a = self.call({"action": "run", "id": "pcb_signal.trace_current_ipc2221",
                       "inputs": {"current": "2 A", "temp_rise": "20 degC", "thickness": "35 um", "layer": "external"}})
        b = self.call({"action": "run", "id": "pcb_signal.trace_current_ipc2221",
                       "inputs": {"current": "2 A", "temp_rise": "20 K", "thickness": "35 um", "layer": "external"}})
        self.assertTrue(a["ok"] and b["ok"])
        self.assertAlmostEqual(a["outputs"]["width"]["value"], b["outputs"]["width"]["value"], places=12)

    def test_layer_choice_is_forgiving_but_strict(self):
        ok = self.call({"action": "run", "id": "pcb_signal.trace_current_ipc2221",
                        "inputs": {"current": "1 A", "temp_rise": "10 K", "thickness": "35 um", "layer": "External"}})
        self.assertTrue(ok["ok"])
        bad = self.call({"action": "run", "id": "pcb_signal.trace_current_ipc2221",
                         "inputs": {"current": "1 A", "temp_rise": "10 K", "thickness": "35 um", "layer": "top"}})
        self.assertFalse(bad["ok"])
        self.assertIn("external", bad["error"]["fix"])

    def test_results_carry_provenance_and_are_ascii(self):
        out = self.call({"action": "run", "id": "pcb_signal.microstrip_impedance",
                         "inputs": {"z0_target": "50 ohm", "height": "0.2 mm", "er": 4.2}})
        self.assertTrue(out["ok"])
        for key in ("formula", "assumptions", "citations", "confidence"):
            self.assertTrue(out[key])
        json.dumps(out, ensure_ascii=True).encode("ascii")

    def test_search_finds_domain_calculators(self):
        cases = {"how wide should a pcb trace be for 3 A": "pcb_signal.trace_current_ipc2221",
                 "50 ohm microstrip width": "pcb_signal.microstrip_impedance",
                 "creepage distance mains 230 V": "pcb_signal.creepage_iec60664",
                 "thermal via array thermal resistance": "pcb_signal.via_resistance_thermal",
                 "decoupling capacitor self resonant frequency": "pcb_signal.capacitor_impedance",
                 "plane capacitance": "pcb_signal.plane_capacitance"}
        for q, cid in cases.items():
            res = self.reg.search(q, limit=3)
            self.assertEqual(res["match"], "strong", q)
            self.assertEqual(res["results"][0]["id"], cid, q)


if __name__ == "__main__":
    unittest.main()
