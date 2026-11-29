"""Extra tests for the mechanics_solids domain (stdlib unittest only).

Every calculator's goldens run in tests/test_golden_all.py. These tests tie calculators to each other and to
independent re-derivations: superposition solvers vs closed-form beam cases, numeric superposition checks of the
statically indeterminate beams, Mohr's circle vs stress transformation, 3-D principal stresses vs invariants,
Lame boundary conditions and thin-wall limits, rotating-disk hole factor, Hertz subsurface constants, truss
equilibrium, composite sections vs dedicated sections, torsion fits vs the Beer table, plate strip limits,
column transition continuity, search routing and a malformed-input fuzz (never an InternalError).
"""
from __future__ import annotations

import math
import random
import unittest

from engcalc.core import Registry, handle
from engcalc.core.context import run_context

DOM = "mechanics_solids"


class MechanicsSolids(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = Registry()
        cls.reg.load_package(f"engcalc.domains.{DOM}", strict=True)
        cls.rnd = random.Random(20261127)

    # ---------------------------------------------------------------- helpers
    def run_calc(self, cid, **inputs):
        res = self.reg.get(f"{DOM}.{cid}").run(inputs, registry=self.reg)
        self.assertTrue(res["ok"])
        return {k: v["value"] for k, v in res["outputs"].items()}

    def compute(self, cid, **values):
        with run_context(self.reg):
            return self.reg.get(f"{DOM}.{cid}").compute(**values)

    def close(self, a, b, rel=1e-9, abs_=0.0, msg=""):
        self.assertTrue(math.isclose(a, b, rel_tol=rel, abs_tol=abs_), f"{a} != {b} {msg}")

    # ---------------------------------------------------------------- contract
    def test_contract_minimums(self):
        self.assertGreaterEqual(len(self.reg.calculators), 60)
        for cid, c in self.reg.calculators.items():
            with self.subTest(cid):
                self.assertGreaterEqual(len([g for g in c.golden if g.raises is None]), 2)
                self.assertTrue(c.citations and c.assumptions and c.formula)
                self.assertIn(c.confidence, ("high", "medium", "low"))

    # ---------------------------------------------------------------- beams
    def test_ss_multi_load_matches_single_load_case(self):
        L, E, I = 5.0, 70e9, 3e-6
        for _ in range(25):
            a = self.rnd.uniform(0.05, 4.95)
            P = self.rnd.uniform(100, 5000)
            one = self.compute("beam_simply_supported_point_load", load=P, length=L, a=a, youngs_modulus=E, i=I)
            multi = self.compute("beam_simply_supported_multi_load", length=L, youngs_modulus=E, i=I,
                                 point_loads=[P], load_positions=[a], udl=None)
            self.close(multi["reaction_left"], one["reaction_left"], 1e-12)
            self.close(multi["m_max"], one["m_max"], 1e-12)
            self.close(multi["delta_max"], one["delta_max"], 1e-9)
            self.close(multi["x_delta_max"], one["x_delta_max"], 1e-5)
            self.close(multi["slope_left"], one["slope_left"], 1e-12)
            self.close(multi["slope_right"], one["slope_right"], 1e-12)

    def test_ss_multi_load_udl_matches_udl_case(self):
        w, L, E, I = 3000.0, 4.2, 200e9, 2e-6
        u = self.compute("beam_simply_supported_udl", w=w, length=L, youngs_modulus=E, i=I)
        m = self.compute("beam_simply_supported_multi_load", length=L, youngs_modulus=E, i=I, point_loads=None,
                         load_positions=None, udl=w)
        self.close(m["m_max"], u["m_max"], 1e-12)
        self.close(m["x_m_max"], L / 2, 1e-12)
        self.close(m["delta_max"], u["delta_max"], 1e-10)
        self.close(m["slope_left"], u["slope_end"], 1e-12)

    def test_ss_multi_load_v_max_mixed_signs(self):
        """v_max must equal the largest |V| over the whole span for upward/downward point loads and udl of either
        sign (independent re-derivation: V from statics, sampled just left and right of every break)."""
        L, E, I = 3.0, 200e9, 1e-5
        for _ in range(60):
            n = self.rnd.randint(1, 4)
            ps = [self.rnd.choice((-1, 1)) * self.rnd.uniform(100, 20000) for _ in range(n)]
            xs = [self.rnd.uniform(0.0, L) for _ in range(n)]
            w = self.rnd.choice((0.0, self.rnd.uniform(-8000, 8000)))
            m = self.compute("beam_simply_supported_multi_load", length=L, youngs_modulus=E, i=I, point_loads=ps,
                             load_positions=xs, udl=w if w else None)
            r1 = (sum(p * (L - a) for p, a in zip(ps, xs)) + w * L * L / 2) / L

            def v_left(x):  # shear just left of x
                return r1 - sum(p for p, a in zip(ps, xs) if a < x) - w * x

            def v_right(x):
                return r1 - sum(p for p, a in zip(ps, xs) if a <= x) - w * x
            pts = sorted(set([0.0, L] + xs))
            ref = max(max(abs(v_left(x)) for x in pts[1:]), max(abs(v_right(x)) for x in pts[:-1]))
            dense = max(abs(v_right(L * k / 3000)) for k in range(3000))
            with self.subTest(ps=ps, xs=xs, w=w):
                self.close(m["v_max"], ref, 1e-12, 1e-9)
                self.assertGreaterEqual(m["v_max"] * (1 + 1e-12) + 1e-9, dense)

    def test_cantilever_multi_matches_single(self):
        L, E, I = 1.5, 200e9, 1e-7
        for _ in range(20):
            a = self.rnd.uniform(0.05, L)
            P = self.rnd.uniform(10, 500)
            one = self.compute("beam_cantilever_point_load", load=P, length=L, a=a, youngs_modulus=E, i=I)
            m = self.compute("beam_cantilever_multi_load", length=L, youngs_modulus=E, i=I, point_loads=[P],
                             load_positions=[a], udl=None)
            self.close(m["delta_tip"], one["delta_tip"], 1e-12)
            self.close(m["slope_tip"], one["slope_tip"], 1e-12)
            self.close(m["moment_wall"], one["m_max"], 1e-12)
            self.close(m["delta_max"], one["delta_tip"], 1e-9)
        u = self.compute("beam_cantilever_udl", w=400.0, length=L, youngs_modulus=E, i=I)
        m = self.compute("beam_cantilever_multi_load", length=L, youngs_modulus=E, i=I, point_loads=None,
                         load_positions=None, udl=400.0)
        self.close(m["delta_tip"], u["delta_tip"], 1e-12)
        self.close(m["slope_tip"], u["slope_tip"], 1e-12)

    @staticmethod
    def _ss_point(P, L, a, x, ei):
        b = L - a
        if x <= a:
            return P * b * x * (L * L - b * b - x * x) / (6 * L * ei)
        return P * a * (L - x) * (L * L - a * a - (L - x) ** 2) / (6 * L * ei)

    def test_fixed_fixed_by_independent_superposition(self):
        """Simple beam + both fixed-end moments (moments taken from the calculator) must give zero end slopes, and
        the maximum of that curve must equal the closed-form delta_max."""
        L, E, I, P = 3.7, 200e9, 4e-6, 7000.0
        ei = E * I
        for _ in range(12):
            a = self.rnd.uniform(0.2, 3.5)
            out = self.compute("beam_fixed_fixed_point_load", load=P, length=L, a=a, youngs_modulus=E, i=I)
            ma, mb = out["moment_left"], out["moment_right"]
            th_a = P * a * (L - a) * (2 * L - a) / (6 * L * ei) - ma * L / (3 * ei) - mb * L / (6 * ei)
            th_b = P * a * (L - a) * (L + a) / (6 * L * ei) - ma * L / (6 * ei) - mb * L / (3 * ei)
            self.assertLess(abs(th_a) + abs(th_b), 1e-12)

            def v(x):
                return (self._ss_point(P, L, a, x, ei) - ma * x * (L - x) * (2 * L - x) / (6 * L * ei)
                        - mb * x * (L * L - x * x) / (6 * L * ei))
            xs = [L * k / 20000 for k in range(20001)]
            xm = max(xs, key=v)
            self.close(v(xm), out["delta_max"], 1e-6)
            self.close(xm, out["x_delta_max"], 0, 2 * L / 20000)
            self.close(v(a), out["delta_load"], 1e-9)

    def test_propped_cantilever_by_independent_superposition(self):
        L, E, I, P = 4.0, 200e9, 1e-5, 16000.0
        ei = E * I
        for a in [0.3, 1.0, 1.6, 1.7, 2.0, 3.0, 3.8]:
            out = self.compute("beam_propped_cantilever_point_load", load=P, length=L, a=a, youngs_modulus=E, i=I)
            m = out["moment_fixed"]

            def v(x):
                return self._ss_point(P, L, a, x, ei) - m * x * (L * L - x * x) / (6 * L * ei)
            th_b = P * a * (L - a) * (L + a) / (6 * L * ei) - m * L / (3 * ei)
            self.assertLess(abs(th_b), 1e-12)
            xs = [L * k / 40000 for k in range(40001)]
            xm = max(xs, key=v)
            self.close(v(xm), out["delta_max"], 1e-6, msg=f"a={a}")
            self.close(xm, out["x_delta_max"], 0, 2 * L / 40000)
            self.close(out["reaction_pinned"] + out["reaction_fixed"], P, 1e-12)

    def test_propped_udl_and_triangular_closed_forms(self):
        out = self.compute("beam_propped_cantilever_udl", w=1.0, length=1.0, youngs_modulus=1.0, i=1.0)
        xs = [k / 100000 for k in range(100001)]
        v = [x * (1 - 3 * x * x + 2 * x ** 3) / 48 for x in xs]
        k = max(range(len(xs)), key=lambda j: v[j])
        self.close(out["delta_max"], v[k], 1e-8)
        tri = self.compute("beam_simply_supported_triangular_load", w0=1.0, length=1.0, youngs_modulus=1.0, i=1.0)
        v = [x * (7 - 10 * x * x + 3 * x ** 4) / 360 for x in xs]
        k = max(range(len(xs)), key=lambda j: v[j])
        self.close(tri["delta_max"], v[k], 1e-8)
        self.close(tri["x_delta_max"], xs[k], 0, 2e-5)

    def test_overhang_and_end_moment_consistency(self):
        o = self.compute("beam_overhang_end_load", load=500.0, length=2.0, overhang=0.6, youngs_modulus=200e9, i=1e-6)
        em = self.compute("beam_simply_supported_end_moment", moment=300.0, length=2.0, youngs_modulus=200e9, i=1e-6)
        self.close(o["delta_span_up"], em["delta_max"], 1e-12)
        self.close(o["reaction_near"] - o["reaction_far"], 500.0, 1e-12)

    def test_curved_beam_tends_to_straight_beam(self):
        out = self.compute("curved_beam_stress", section="rectangle", r_inner=10.0, depth=0.02, width=0.01, moment=10.0,
                           sense="opening", axial_force=0.0)
        self.close(out["sigma_inner"], out["sigma_straight"], 2e-3)
        self.close(-out["sigma_outer"], out["sigma_straight"], 2e-3)

    # ---------------------------------------------------------------- stress transformation
    def test_mohr_vs_transformation(self):
        for _ in range(30):
            sx, sy, t = (self.rnd.uniform(-300e6, 300e6) for _ in range(3))
            m = self.compute("mohr_circle_plane_stress", sigma_x=sx, sigma_y=sy, tau_xy=t)
            p = self.compute("plane_stress_transformation", sigma_x=sx, sigma_y=sy, tau_xy=t, theta=m["theta_p1"])
            self.close(p["sigma_x1"], m["sigma_1"], 1e-9, 1e-3)
            self.close(p["tau_x1y1"], 0.0, 0, 1e-3)
            s = self.compute("plane_stress_transformation", sigma_x=sx, sigma_y=sy, tau_xy=t, theta=m["theta_s1"])
            self.close(s["tau_x1y1"], m["tau_max_in_plane"], 1e-9, 1e-3)
            self.close(s["sigma_x1"], m["sigma_avg"], 1e-9, 1e-3)
            q = self.compute("principal_stresses_3d", sigma_x=sx, sigma_y=sy, sigma_z=0.0, tau_xy=t, tau_yz=0.0,
                             tau_zx=0.0)
            got = sorted([q["sigma_1"], q["sigma_2"], q["sigma_3"]])
            want = sorted([m["sigma_1"], m["sigma_2"], 0.0])
            for g, w in zip(got, want):
                self.close(g, w, 1e-9, 1e-3)
            self.close(q["von_mises"], m["von_mises"], 1e-9, 1e-3)

    def test_principal_3d_invariants(self):
        for _ in range(40):
            c = [self.rnd.uniform(-100, 100) for _ in range(6)]
            o = self.compute("principal_stresses_3d", sigma_x=c[0], sigma_y=c[1], sigma_z=c[2], tau_xy=c[3],
                             tau_yz=c[4], tau_zx=c[5])
            s1, s2, s3 = o["sigma_1"], o["sigma_2"], o["sigma_3"]
            self.assertTrue(s1 >= s2 >= s3)
            self.close(s1 + s2 + s3, o["i1"], 1e-9, 1e-9)
            self.close(s1 * s2 + s2 * s3 + s3 * s1, o["i2"], 1e-8, 1e-6)
            self.close(s1 * s2 * s3, o["i3"], 1e-7, 1e-4)

    def test_elastic_constants_round_trip(self):
        for _ in range(20):
            e = self.rnd.uniform(1e9, 400e9)
            nu = self.rnd.uniform(-0.5, 0.49)
            a = self.compute("elastic_constants_isotropic", youngs_modulus=e, shear_modulus=None, poisson_ratio=nu,
                             bulk_modulus=None)
            b = self.compute("elastic_constants_isotropic", youngs_modulus=None, shear_modulus=a["shear_modulus"],
                             poisson_ratio=None, bulk_modulus=a["bulk_modulus"])
            self.close(b["youngs_modulus"], e, 1e-9)
            self.close(b["poisson_ratio"], nu, 1e-8, 1e-12)

    # ---------------------------------------------------------------- vessels, disks
    def test_lame_boundary_conditions_and_thin_limit(self):
        for _ in range(20):
            pi, po = self.rnd.uniform(0, 50e6), self.rnd.uniform(0, 50e6)
            ri = self.rnd.uniform(0.01, 0.2)
            ro = ri * self.rnd.uniform(1.05, 4)
            a = self.compute("thick_wall_cylinder", p_inner=pi, p_outer=po, r_inner=ri, r_outer=ro, radius=ri,
                             ends="closed")
            b = self.compute("thick_wall_cylinder", p_inner=pi, p_outer=po, r_inner=ri, r_outer=ro, radius=ro,
                             ends="closed")
            self.close(a["radial_stress"], -pi, 1e-12, 1e-6)
            self.close(b["radial_stress"], -po, 1e-12, 1e-6)
            sa = self.compute("thick_wall_sphere", p_inner=pi, p_outer=po, r_inner=ri, r_outer=ro, radius=None)
            self.close(sa["radial_stress"], -pi, 1e-12, 1e-6)
        thin = self.compute("thin_wall_pressure_vessel", shape="cylinder", pressure=1e6, r_inner=1.0, thickness=0.005,
                            ends="closed")
        thick = self.compute("thick_wall_cylinder", p_inner=1e6, p_outer=0.0, r_inner=1.0, r_outer=1.005,
                             radius=1.0025, ends="closed")
        self.close(thick["hoop_stress"], thin["hoop_stress"], 5e-3)

    def test_rotating_disk_small_hole_doubles_stress(self):
        solid = self.compute("rotating_disk_stress", density=7850.0, speed=500.0, poisson_ratio=0.3, r_outer=0.3,
                             r_inner=None, radius=None)
        holed = self.compute("rotating_disk_stress", density=7850.0, speed=500.0, poisson_ratio=0.3, r_outer=0.3,
                             r_inner=1e-6, radius=None)
        self.close(holed["hoop_stress_max"] / solid["hoop_stress_max"], 2.0, 1e-6)

    # ---------------------------------------------------------------- contact
    def test_hertz_constants(self):
        base = dict(force=500.0, d1=0.02, d2=0.03, surface2="convex", e1=200e9, e2=200e9)
        for nu in (0.25, 0.3, 0.35):
            c = self.compute("hertz_contact_cylinders", length=0.01, nu1=nu, nu2=nu, **base)
            self.close(c["tau_ratio_1"], 0.3003, 2e-3)
            self.close(c["depth_tau_max_1"] / c["half_width"], 0.786, 3e-3)
        s = self.compute("hertz_contact_spheres", nu1=0.3, nu2=0.3, **base)
        self.close(s["tau_ratio_1"], 0.310, 3e-3)
        self.close(s["depth_tau_max_1"] / s["contact_radius"], 0.481, 5e-3)
        # Johnson's form of the sphere radius equals Shigley's
        r = 1 / (1 / 0.01 + 1 / 0.015)
        estar = 1 / (2 * (1 - 0.09) / 200e9)
        self.close(s["contact_radius"], (3 * 500 * r / (4 * estar)) ** (1 / 3), 1e-12)

    def test_hertz_cylinder_low_poisson_tau(self):
        """Below nu ~0.242 the governing shear is (sigma_x - sigma_z)/2: larger than 0.300 and shallower."""
        base = dict(force=1000.0, length=0.02, d1=0.02, d2=0.02, surface2="convex", e1=200e9, e2=200e9, nu2=0.3)

        def t13(z, nu):  # independent dense scan of (sigma_x - sigma_z)/2 / p (Shigley Eq. 3-75)
            s = math.sqrt(1 + z * z)
            return (1 / s - 2 * nu * (s - z)) / 2
        prev = None
        for nu in (0.0, 0.1, 0.2, 0.211):
            c = self.compute("hertz_contact_cylinders", nu1=nu, **base)
            ref = max(t13(k * 1e-4, nu) for k in range(30001))
            with self.subTest(nu=nu):
                self.close(c["tau_ratio_1"], ref, 1e-6)
                self.assertGreater(c["tau_ratio_1"], 0.3003)
                self.assertLess(c["depth_tau_max_1"] / c["half_width"], 0.786)
                if prev is not None:
                    self.assertLess(c["tau_ratio_1"], prev)
                prev = c["tau_ratio_1"]
        for nu in (0.25, 0.3, 0.45):
            c = self.compute("hertz_contact_cylinders", nu1=nu, **base)
            self.close(c["tau_ratio_1"], 0.3003, 2e-3)

    def test_hertz_size_limit(self):
        """Hertz is refused once the contact size exceeds 0.1 x the smaller body radius (spheres and cylinders)."""
        from engcalc.core.errors import RangeError
        mat = dict(e1=200e9, nu1=0.3, e2=200e9, nu2=0.3)
        estar = 1 / (2 * (1 - 0.09) / 200e9)
        # ball on flat, d1 = 10 mm (R = 5 mm): a = 0.1 R at F = 4 E* a^3 / (3 R)
        f_lim = 4 * estar * (0.1 * 0.005) ** 3 / (3 * 0.005)
        ok = self.compute("hertz_contact_spheres", force=f_lim * 0.999, d1=0.01, d2=None, surface2="flat", **mat)
        self.assertLess(ok["contact_radius"], 0.1 * 0.005)
        with self.assertRaises(RangeError):
            self.compute("hertz_contact_spheres", force=f_lim * 1.001, d1=0.01, d2=None, surface2="flat", **mat)
        # convex pair: the SMALLER body governs (d1 = 40 mm, d2 = 4 mm -> R_min = 2 mm, R_eff = 1/(50 + 500))
        r_eff = 1 / (2 / 0.04 + 2 / 0.004)
        f_lim = 4 * estar * (0.1 * 0.002) ** 3 / (3 * r_eff)
        self.compute("hertz_contact_spheres", force=f_lim * 0.999, d1=0.04, d2=0.004, surface2="convex", **mat)
        with self.assertRaises(RangeError):
            self.compute("hertz_contact_spheres", force=f_lim * 1.001, d1=0.04, d2=0.004, surface2="convex", **mat)
        # cylinder on flat, d1 = 10 mm, l = 10 mm: b = sqrt(4 F' R / (pi E*)) = 0.1 R at F' = pi E* (0.1 R)^2 / (4 R)
        fl = math.pi * estar * (0.1 * 0.005) ** 2 / (4 * 0.005) * 0.01
        c = self.compute("hertz_contact_cylinders", force=fl * 0.999, length=0.01, d1=0.01, d2=None, surface2="flat",
                         **mat)
        self.assertLess(c["half_width"], 0.1 * 0.005)
        with self.assertRaises(RangeError):
            self.compute("hertz_contact_cylinders", force=fl * 1.001, length=0.01, d1=0.01, d2=None,
                         surface2="flat", **mat)

    # ---------------------------------------------------------------- truss
    def test_truss_equilibrium_and_indeterminate(self):
        xs, ys = [0.0, 2.0, 4.0, 6.0, 1.0, 3.0, 5.0], [0.0, 0.0, 0.0, 0.0, 1.5, 1.5, 1.5]
        ms = [1, 2, 3, 1, 5, 2, 6, 3, 5, 6]
        me = [2, 3, 4, 5, 2, 6, 3, 7, 6, 7]
        ms.append(7)
        me.append(4)
        loads_n = [2, 3, 6]
        fx = [self.rnd.uniform(-1e3, 1e3) for _ in loads_n]
        fy = [self.rnd.uniform(-5e3, 0) for _ in loads_n]
        out = self.compute("truss_2d_solver", node_x=xs, node_y=ys, member_start=ms, member_end=me,
                           support_nodes=[1, 4], support_types=["pin", "roller_y"], load_nodes=loads_n, load_fx=fx,
                           load_fy=fy, youngs_modulus=200e9, areas=[5e-4])
        self.assertEqual(out["determinacy"], "statically determinate")
        self.close(sum(out["reactions_x"]) + sum(fx), 0.0, 0, 1e-6)
        self.close(sum(out["reactions_y"]) + sum(fy), 0.0, 0, 1e-6)
        # forces of a determinate truss do not depend on E or A
        out2 = self.compute("truss_2d_solver", node_x=xs, node_y=ys, member_start=ms, member_end=me,
                            support_nodes=[1, 4], support_types=["pin", "roller_y"], load_nodes=loads_n, load_fx=fx,
                            load_fy=fy, youngs_modulus=70e9, areas=[1e-4 * (k + 1) for k in range(len(ms))])
        for f1, f2 in zip(out["member_forces"], out2["member_forces"]):
            self.close(f1, f2, 1e-8, 1e-6)
        # node equilibrium of every free joint from the member forces
        for n in range(1, len(xs) + 1):
            if n in (1, 4):
                continue
            sx = sum(fx[k] for k, nd in enumerate(loads_n) if nd == n)
            sy = sum(fy[k] for k, nd in enumerate(loads_n) if nd == n)
            for e, (i, j) in enumerate(zip(ms, me)):
                if n in (i, j):
                    o = j if n == i else i
                    lx, ly = xs[o - 1] - xs[n - 1], ys[o - 1] - ys[n - 1]
                    ln = math.hypot(lx, ly)
                    sx += out["member_forces"][e] * lx / ln
                    sy += out["member_forces"][e] * ly / ln
            self.close(sx, 0.0, 0, 1e-6)
            self.close(sy, 0.0, 0, 1e-6)
        # one redundant member -> indeterminate, still in equilibrium
        out3 = self.compute("truss_2d_solver", node_x=xs, node_y=ys, member_start=ms + [1], member_end=me + [6],
                            support_nodes=[1, 4], support_types=["pin", "roller_y"], load_nodes=loads_n, load_fx=fx,
                            load_fy=fy, youngs_modulus=200e9, areas=[5e-4])
        self.assertTrue(out3["determinacy"].startswith("statically indeterminate (degree 1)"))
        self.close(sum(out3["reactions_y"]) + sum(fy), 0.0, 0, 1e-6)

    # ---------------------------------------------------------------- sections, torsion, plates, columns
    def test_composite_matches_dedicated_sections(self):
        ib = self.run_calc("section_i_beam", depth="300 mm", flange_width="200 mm", flange_thickness="20 mm",
                           web_thickness="10 mm")
        cs = self.run_calc("composite_section_rectangles", widths=["200 mm", "10 mm", "200 mm"],
                           heights=["20 mm", "260 mm", "20 mm"], y_centers=["290 mm", "150 mm", "10 mm"])
        self.close(cs["i_x"], ib["i_x"], 1e-12)
        self.close(cs["i_y"], ib["i_y"], 1e-12)
        self.close(cs["s_x_top"], ib["s_x"], 1e-12)
        bx = self.run_calc("section_box", width="80 mm", height="120 mm", wall="6 mm")
        cs = self.run_calc("composite_section_rectangles", widths=["80 mm", "68 mm"], heights=["120 mm", "108 mm"],
                           y_centers=["0 m", "0 m"], holes=[False, True])
        self.close(cs["i_x"], bx["i_x"], 1e-12)

    def test_rect_torsion_fit_vs_beer_table(self):
        t = self.reg.table(f"{DOM}.torsion_rect_coefficients")
        for row in t.rows:
            r = row["a_over_b"]
            out = self.compute("torsion_rectangular_bar", torque=1.0, side_a=r, side_b=1.0, length=1.0,
                               shear_modulus=1.0)
            self.close(1.0 / (out["tau_max"] * r), row["c1"], 5e-3, msg=f"c1 at {r}")
            self.close(out["torsion_constant"] / r, row["c2"], 5e-3, msg=f"c2 at {r}")

    def test_plate_strip_limits_and_circular_ratio(self):
        nu = 0.3
        inf = self.reg.table(f"{DOM}.plate_rect_infinite_strip")
        ss = inf.row({"edge": "simply_supported"})
        fx = inf.row({"edge": "fixed"})
        self.close(ss["beta_max"], 0.75, 1e-12)
        self.close(ss["alpha"], 5 * 12 * (1 - nu * nu) / 384, 2e-3)
        self.close(fx["alpha"], 12 * (1 - nu * nu) / 384, 2e-3)
        c = self.compute("circular_plate_uniform_load", pressure=1e4, radius=0.1, thickness=0.002, youngs_modulus=70e9,
                         poisson_ratio=nu, edge="clamped")
        s = self.compute("circular_plate_uniform_load", pressure=1e4, radius=0.1, thickness=0.002, youngs_modulus=70e9,
                         poisson_ratio=nu, edge="simply_supported")
        self.close(s["deflection_max"] / c["deflection_max"], (5 + nu) / (1 + nu), 1e-12)

    def test_column_transitions(self):
        e, sy, area, i = 200e9, 350e6, 1e-3, 5e-7
        r = math.sqrt(i / area)
        s1 = math.sqrt(2 * math.pi ** 2 * e / sy)
        L = s1 * r
        for f in (0.999999, 1.000001):
            o = self.compute("column_euler_johnson", youngs_modulus=e, i=i, area=area, length=L * f, yield_strength=sy,
                             end_condition=None, k_basis="recommended", k_factor=1.0)
            self.close(o["sigma_critical"], sy / 2, 1e-4)
        fy, E = 50.0, 29000.0
        lim = 4.71 * math.sqrt(E / fy)
        a = self.compute("column_aisc_e3", yield_strength=fy, area=1.0, radius_of_gyration=1.0, length=lim * 0.99999,
                         youngs_modulus=E, end_condition=None, k_basis="recommended", k_factor=1.0)
        b = self.compute("column_aisc_e3", yield_strength=fy, area=1.0, radius_of_gyration=1.0, length=lim * 1.00001,
                         youngs_modulus=E, end_condition=None, k_basis="recommended", k_factor=1.0)
        self.close(a["fcr"], b["fcr"], 3e-3)
        sec = self.compute("column_secant_formula", load=1e4, eccentricity=0.0, c=0.02, area=area, i=i, length=1.0,
                           youngs_modulus=e, yield_strength=sy, end_condition="pinned_pinned", k_basis="theoretical",
                           k_factor=None)
        self.close(sec["sigma_max"], 1e4 / area, 1e-12)

    def test_us_units_equal_si(self):
        si = self.run_calc("beam_simply_supported_udl", w="14.5939 kN/m", length="6.096 m", youngs_modulus="199.948 GPa",
                           i="208.1231e6 mm^4")
        us = self.run_calc("beam_simply_supported_udl", w="1 kip/ft", length="20 ft", youngs_modulus="29000 ksi",
                           i="500 in^4")
        self.close(si["delta_max"], us["delta_max"], 1e-4)

    # ---------------------------------------------------------------- routing and robustness
    def test_search_routes_to_this_domain(self):
        queries = {
            "simply supported beam deflection point load": "beam_simply_supported_point_load",
            "mohr circle principal stress": "mohr_circle_plane_stress",
            "euler buckling column critical load": "euler_buckling",
            "hoop stress pressure vessel": "thin_wall_pressure_vessel",
            "hertz contact ball": "hertz_contact_spheres",
            "truss member forces": "truss_2d_solver",
            "strain gauge rosette": "strain_rosette",
            "shear flow nail spacing": "shear_flow_fastener_spacing",
            "curved beam crane hook": "curved_beam_stress",
            "aisc column strength": "column_aisc_e3",
        }
        for q, cid in queries.items():
            with self.subTest(q):
                r = self.reg.search(q, limit=3)
                self.assertEqual(r["match"], "strong")
                self.assertEqual(r["results"][0]["id"], f"{DOM}.{cid}")

    def test_fuzz_no_internal_errors(self):
        odd = [None, "", 0, -1, 1e308, float("nan"), True, [], {}, [1, 2], ["1 m", "x"], "12", "1e999 m", "nan m",
               "((m", "-5 mm", "0 mm", "250 degC", "x" * 300, "45 deg", "3 kN", "1e-30 m^4", ["0 N"], [0, 0],
               "pinned_pinned", "rectangle", "1 rev"]
        rnd = random.Random(11)
        for cid, calc in sorted(self.reg.calculators.items()):
            names = [i.name for i in calc.inputs]
            for _ in range(40):
                req = {"action": "run", "id": cid, "inputs": {n: rnd.choice(odd) for n in names if rnd.random() < 0.9}}
                r = handle(req, registry=self.reg)
                with self.subTest(cid):
                    self.assertNotEqual(r.get("error", {}).get("type"), "InternalError", (req, r.get("error")))
                    if not r.get("ok"):
                        self.assertNotIn("internal error", r["error"]["message"])


if __name__ == "__main__":
    unittest.main()
