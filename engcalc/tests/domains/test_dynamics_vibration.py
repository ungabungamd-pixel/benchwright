"""Extra tests for the dynamics_vibration domain (stdlib unittest only).

1. The domain is loaded ON ITS OWN (strict), so its goldens and table checks run even if another domain is
   temporarily broken.
2. Independent checks of tabulated data: every beam frequency parameter satisfies its frequency equation
   (scaled forms, independent of the calculator code); the stdlib Bessel series and elliptic integral match
   published values; circular-plate table values match the exact roots.
3. Cross-checks between calculators and against independent methods: constant-acceleration round trips,
   parallel-axis consistency of the inertia formulas, transmissibility crossover, isolator design round trip,
   half-sine shock amplification against an RK4 time integration, forward/inverse arm kinematics, four-bar loop
   closure, two-plane balancing round trip, free-vibration energy and continuity at critical damping, pendulum
   amplitude series.
4. Refusals and the single-tool API (mixed units, search routing).
"""
from __future__ import annotations

import cmath
import math
import random
import unittest

from engcalc.core import EngCalcError, Registry, check_registry, handle
from engcalc.core.context import run_context
from engcalc.domains.dynamics_vibration import _num
from engcalc.domains.dynamics_vibration import balancing as BAL
from engcalc.domains.dynamics_vibration import forced as FO
from engcalc.domains.dynamics_vibration import inertia as IN
from engcalc.domains.dynamics_vibration import kinematics as KI
from engcalc.domains.dynamics_vibration import mechanisms as ME
from engcalc.domains.dynamics_vibration import rotation as RO
from engcalc.domains.dynamics_vibration import sdof as SD
from engcalc.domains.dynamics_vibration import shock_random as SH

PKG = "engcalc.domains.dynamics_vibration"
DOMAIN = "dynamics_vibration"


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
    def test_goldens_and_table_checks(self):
        rep = check_registry(self.reg, DOMAIN)
        self.assertGreaterEqual(rep.calculators, 80)
        self.assertGreaterEqual(rep.tables, 6)
        for g in rep.goldens:
            with self.subTest(f"{g.calculator} golden[{g.index}]"):
                self.assertTrue(g.passed, f"{g.message} (source: {g.source})")
        for tid, ok, msg in rep.table_checks:
            with self.subTest(tid):
                self.assertTrue(ok, msg)

    def test_contract_basics(self):
        for cid, c in self.reg.calculators.items():
            with self.subTest(cid):
                self.assertLessEqual(len(c.title), 90)
                self.assertGreaterEqual(len([g for g in c.golden if g.raises is None]), 2)
                self.assertTrue(c.citations)
                self.assertIn(c.confidence, ("high", "medium", "low", "unverified"))


class TableData(_Base):
    # scaled frequency equations (divided by cosh to stay bounded); independent of the calculator code
    EQS = {
        "cos(x) cosh(x) + 1 = 0": lambda x: math.cos(x) + 1.0 / math.cosh(x),
        "cos(x) cosh(x) - 1 = 0": lambda x: math.cos(x) - 1.0 / math.cosh(x),
        "tan(x) - tanh(x) = 0": lambda x: math.sin(x) - math.cos(x) * math.tanh(x),
        "tan(x) + tanh(x) = 0": lambda x: math.sin(x) + math.cos(x) * math.tanh(x),
        "sin(x) = 0 (lambda = n pi)": math.sin,
        "cos(x) = 0 (lambda = (2n - 1) pi / 2)": math.cos,
    }

    def test_beam_lambda_values_are_roots(self):
        t = self.reg.table("dynamics_vibration.beam_modes")
        for row in t.rows:
            with self.subTest(f"{row['boundary']} mode {row['mode']}"):
                f = self.EQS[row["frequency_equation"]]
                lam = row["lambda_n"]
                lo, hi = lam * (1 - 2e-8), lam * (1 + 2e-8)
                self.assertLess(f(lo) * f(hi), 0.0, "table value is not within 2e-8 of a root")

    def test_beam_lambda_ordering_and_mode_count(self):
        t = self.reg.table("dynamics_vibration.beam_modes")
        by_bc = {}
        for row in t.rows:
            by_bc.setdefault(row["boundary"], []).append((row["mode"], row["lambda_n"]))
        for bc, vals in by_bc.items():
            with self.subTest(bc):
                vals.sort()
                self.assertEqual([m for m, _ in vals], [1, 2, 3, 4, 5])
                self.assertTrue(all(b > a for (_, a), (_, b) in zip(vals, vals[1:])))

    def test_bessel_series_against_published_values(self):
        # Abramowitz & Stegun (1964) Table 9.1 / 9.8 values at x = 1, and the first zero of J0 (Table 9.5)
        self.assertAlmostEqual(_num.bessel_j(0, 1.0), 0.7651976865579666, places=12)
        self.assertAlmostEqual(_num.bessel_j(1, 1.0), 0.4400505857449335, places=12)
        self.assertAlmostEqual(_num.bessel_i(0, 1.0), 1.2660658777520082, places=12)
        self.assertAlmostEqual(_num.bessel_i(1, 1.0), 0.5651591039924851, places=12)
        self.assertAlmostEqual(_num.bessel_j(0, 2.404825557695773), 0.0, places=12)

    def test_elliptic_integral_against_published_values(self):
        # A&S Table 17.1: K(0) = pi/2, K(30 deg) = 1.6857503548, K(45 deg) = 1.8540746773
        self.assertAlmostEqual(_num.ellipk(0.0), math.pi / 2, places=14)
        self.assertAlmostEqual(_num.ellipk(math.sin(math.radians(30))), 1.6857503548, places=9)
        self.assertAlmostEqual(_num.ellipk(math.sin(math.radians(45))), 1.8540746773, places=9)

    def test_circular_clamped_table_matches_exact_roots(self):
        t = self.reg.table("dynamics_vibration.plate_frequency_parameters")
        cases = {"circular_clamped_n0_s0": (0, 0), "circular_clamped_n1_s0": (1, 0),
                 "circular_clamped_n2_s0": (2, 0), "circular_clamped_n0_s1": (0, 1)}
        for case, (n, s) in cases.items():
            with self.subTest(case):
                f = lambda x: _num.bessel_j(n, x) * _num.bessel_i(n + 1, x) + _num.bessel_i(n, x) * _num.bessel_j(n + 1, x)
                roots = _num.bracket_roots(f, 0.5, 15.0, s + 1)
                tab = t.row({"plate_case": case})["lambda_sq"]
                self.assertAlmostEqual(roots[s] ** 2 / tab, 1.0, delta=3e-4)


class Kinematics(_Base):
    def test_suvat_round_trips(self):
        rnd = random.Random(7)
        names = ["s", "v0", "v", "a", "t"]
        for _ in range(60):
            v0 = rnd.uniform(-20, 20)
            a = rnd.choice([rnd.uniform(-10, -0.5), rnd.uniform(0.5, 10)])
            t = rnd.uniform(0.1, 5)
            full = self.run_in(KI.linear_motion_constant_acceleration, v0=v0, a=a, t=t)
            for keep in (("v0", "a", "s"), ("v", "a", "t"), ("v0", "v", "t"), ("s", "t", "a"), ("v0", "v", "a")):
                vals = {k: full[k] for k in keep}
                out = self.run_in(KI.linear_motion_constant_acceleration, **vals)
                # the recovered motion must satisfy both kinematic equations
                self.assertAlmostEqual(out["v"], out["v0"] + out["a"] * out["t"], delta=1e-7 * (1 + abs(out["v"])))
                self.assertAlmostEqual(out["s"], out["v0"] * out["t"] + 0.5 * out["a"] * out["t"] ** 2,
                                       delta=1e-7 * (1 + abs(out["s"])))
                for k in names:
                    self.assertTrue(math.isfinite(out[k]))

    def test_projectile_level_ground_reduces_to_range_formula(self):
        for ang in (5, 20, 45, 70, 85):
            out = self.api("dynamics_vibration.projectile_motion", {"v0": "30 m/s", "angle": f"{ang} deg"})
            self.assertTrue(out["ok"], out)
            r = out["outputs"]["range"]["value"]
            self.assertAlmostEqual(r, 900 * math.sin(math.radians(2 * ang)) / 9.80665, delta=1e-9 * r)

    def test_launch_angle_inverse_of_projectile(self):
        out = self.api("dynamics_vibration.launch_angle_for_target",
                       {"v0": "25 m/s", "distance": "40 m", "target_height": "3 m"})
        self.assertTrue(out["ok"], out)
        for key in ("angle_low", "angle_high"):
            th = math.radians(out["outputs"][key]["value"])
            t = 40 / (25 * math.cos(th))
            y = 25 * math.sin(th) * t - 0.5 * 9.80665 * t * t
            self.assertAlmostEqual(y, 3.0, delta=1e-8)


class Mechanisms(_Base):
    def test_two_link_round_trip(self):
        rnd = random.Random(3)
        for _ in range(100):
            l1, l2 = rnd.uniform(0.1, 1), rnd.uniform(0.1, 1)
            t1, t2 = rnd.uniform(-170, 170), rnd.uniform(5, 175) * rnd.choice([-1, 1])
            fk = self.run_in(ME.two_link_arm_forward_kinematics, l1=l1, l2=l2, theta1=t1, theta2=t2)
            ik = self.run_in(ME.two_link_arm_inverse_kinematics, l1=l1, l2=l2, x=fk["x"], y=fk["y"],
                             elbow="down" if t2 > 0 else "up")
            self.assertAlmostEqual(ik["theta2"], t2, delta=1e-7)
            d = (ik["theta1"] - t1 + 180) % 360 - 180
            self.assertAlmostEqual(d, 0.0, delta=1e-7)

    def test_fourbar_loop_closure(self):
        rnd = random.Random(11)
        checked = 0
        for _ in range(300):
            a, b, c, d = (rnd.uniform(0.5, 5) for _ in range(4))
            th2 = rnd.uniform(0, 360)
            for circuit in ("open", "crossed"):
                try:
                    out = self.run_in(ME.fourbar_linkage_position, a=a, b=b, c=c, d=d, theta2=th2, circuit=circuit)
                except EngCalcError:
                    continue
                t2, t3, t4 = (math.radians(x) for x in (th2, out["theta3"], out["theta4"]))
                ax, ay = a * math.cos(t2), a * math.sin(t2)
                bx, by = d + c * math.cos(t4), c * math.sin(t4)
                self.assertAlmostEqual(math.hypot(bx - ax, by - ay), b, delta=1e-7 * b)
                self.assertAlmostEqual(ax + b * math.cos(t3), bx, delta=1e-7 * (a + b + c + d))
                self.assertAlmostEqual(ay + b * math.sin(t3), by, delta=1e-7 * (a + b + c + d))
                checked += 1
        self.assertGreater(checked, 100)

    def test_slider_crank_velocity_is_derivative_of_position(self):
        r, l, w = 0.04, 0.15, 200.0
        for th in (10, 47, 90, 133, 200, 300):
            h = 1e-4
            p = lambda d: self.run_in(ME.slider_crank_kinematics, crank_radius=r, rod_length=l, crank_angle=d,
                                      crank_speed=w)["piston_position"]
            num = (p(th + h) - p(th - h)) / (2 * math.radians(h)) * w
            out = self.run_in(ME.slider_crank_kinematics, crank_radius=r, rod_length=l, crank_angle=th,
                              crank_speed=w)
            self.assertAlmostEqual(out["piston_velocity"], num, delta=1e-5 * r * w)


class Inertia(_Base):
    def I(self, shape, **kw):
        return self.run_in(IN.mass_moment_of_inertia, shape=shape, mass=kw.pop("mass", 2.0), density=None,
                           radius=kw.get("radius"), inner_radius=kw.get("inner_radius"), length=kw.get("length"),
                           width=kw.get("width"), height=kw.get("height"))["inertia"]

    def test_parallel_axis_consistency(self):
        m = 2.0
        self.assertAlmostEqual(self.I("slender_rod_center", length=1.3) + m * 0.65 ** 2,
                               self.I("slender_rod_end", length=1.3), places=12)
        self.assertAlmostEqual(self.I("cuboid_center", length=0.4, width=0.3, height=0.1) + m * (0.2 ** 2 + 0.15 ** 2),
                               self.I("cuboid_edge", length=0.4, width=0.3, height=0.1), places=12)
        self.assertAlmostEqual(self.I("solid_cone_transverse_cm", radius=0.2, height=0.6) + m * (0.75 * 0.6) ** 2,
                               self.I("solid_cone_transverse_apex", radius=0.2, height=0.6), places=12)
        self.assertAlmostEqual(self.I("solid_cylinder_diameter_center", radius=0.1, length=0.5) + m * 0.25 ** 2,
                               self.I("solid_cylinder_diameter_end", radius=0.1, length=0.5), places=12)

    def test_limits(self):
        self.assertAlmostEqual(self.I("hollow_cylinder_axis", radius=0.1, inner_radius=1e-9, length=0.2),
                               self.I("solid_cylinder_axis", radius=0.1, length=0.2), places=12)
        self.assertAlmostEqual(self.I("hollow_sphere", radius=0.1, inner_radius=0.1 * (1 - 1e-7)),
                               self.I("thin_spherical_shell", radius=0.1), delta=1e-8)
        self.assertAlmostEqual(self.I("solid_cylinder_diameter_center", radius=0.1, length=1e-9),
                               self.I("thin_disk_diameter", radius=0.1), places=12)

    def test_pendulum_amplitude_series(self):
        for deg in (2, 5, 10, 20):
            th = math.radians(deg)
            out = self.run_in(IN.simple_pendulum, length=1.0, period=None, amplitude=deg, g=9.80665)
            series = 1 + th ** 2 / 16 + 11 * th ** 4 / 3072   # standard small-amplitude expansion of 2K(k)/pi
            self.assertAlmostEqual(out["amplitude_correction"], series, delta=5e-7 if deg <= 10 else 2e-5)


class Vibration(_Base):
    def test_transmissibility_crossover(self):
        for z in (0.0, 0.05, 0.2, 0.7):
            out = self.run_in(FO.vibration_transmissibility, forcing_frequency=math.sqrt(2) * 10,
                              natural_frequency=10.0, damping_ratio=z)
            self.assertAlmostEqual(out["transmissibility"], 1.0, places=12)

    def test_isolator_design_round_trip(self):
        for iso, z in ((90, 0.0), (95, 0.05), (80, 0.2)):
            d = self.run_in(FO.isolator_design, forcing_frequency=25.0, isolation_target=iso, mass=50.0,
                            mounts=4, damping_ratio=z)
            t = self.run_in(FO.vibration_transmissibility, forcing_frequency=25.0,
                            natural_frequency=d["max_natural_frequency"], damping_ratio=z)
            self.assertAlmostEqual(t["isolation"], iso, delta=1e-8)

    def test_free_response_energy_and_continuity(self):
        m, k = 2.0, 800.0
        for t in (0.0, 0.013, 0.1, 0.77):
            out = self.run_in(SD.free_vibration_response, mass=m, stiffness=k, damping_ratio=0.0, x0=0.01, v0=0.3, t=t)
            e = 0.5 * k * out["x"] ** 2 + 0.5 * m * out["v"] ** 2
            self.assertAlmostEqual(e, 0.5 * k * 1e-4 + 0.5 * m * 0.09, delta=1e-12)
        xs = [self.run_in(SD.free_vibration_response, mass=m, stiffness=k, damping_ratio=z, x0=0.01, v0=0.3, t=0.05)["x"]
              for z in (1 - 1e-7, 1.0, 1 + 1e-7)]
        self.assertAlmostEqual(xs[0], xs[1], delta=1e-8)
        self.assertAlmostEqual(xs[2], xs[1], delta=1e-8)

    def test_half_sine_amplification_against_time_integration(self):
        def rk4_max(td_over_t):
            wn = 2 * math.pi            # T = 1 s
            td = td_over_t
            a = lambda t: math.sin(math.pi * t / td) if t <= td else 0.0
            # z'' + wn^2 z = a(t) (unit static response 1/wn^2); amplification = wn^2 max|z|
            z, v, t, h, best = 0.0, 0.0, 0.0, min(td, 1.0) / 4000.0, 0.0
            tend = td + 2.0
            while t < tend:
                def f(tt, zz, vv):
                    return vv, a(tt) - wn * wn * zz
                k1 = f(t, z, v)
                k2 = f(t + h / 2, z + h / 2 * k1[0], v + h / 2 * k1[1])
                k3 = f(t + h / 2, z + h / 2 * k2[0], v + h / 2 * k2[1])
                k4 = f(t + h, z + h * k3[0], v + h * k3[1])
                z += h / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0])
                v += h / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1])
                t += h
                best = max(best, abs(z))
            return best * wn * wn
        for r in (0.1, 0.3, 0.5, 0.8, 1.5):
            out = self.run_in(SH.shock_pulse_response, pulse_shape="half_sine", peak_acceleration=1.0, duration=r,
                              natural_frequency=1.0)
            self.assertAlmostEqual(out["amplification"], rk4_max(r), delta=2e-4)

    def test_two_plane_balancing_round_trip(self):
        rnd = random.Random(5)
        for _ in range(30):
            alpha = [[complex(rnd.uniform(-2, 2), rnd.uniform(-2, 2)) for _ in range(2)] for _ in range(2)]
            w_true = [complex(rnd.uniform(-1, 1), rnd.uniform(-1, 1)) * 1e-3 for _ in range(2)]
            v0 = [-(alpha[i][0] * w_true[0] + alpha[i][1] * w_true[1]) for i in range(2)]
            t1, t2 = cmath.rect(2e-3, 0.3), cmath.rect(3e-3, 2.0)
            v1 = [v0[i] + alpha[i][0] * t1 for i in range(2)]
            v2 = [v0[i] + alpha[i][1] * t2 for i in range(2)]
            P = lambda z: (abs(z), math.degrees(cmath.phase(z)))
            args = {}
            for tag, vv in (("0", v0), ("1", v1), ("2", v2)):
                (args[f"amp_l{tag}"], args[f"phase_l{tag}"]), (args[f"amp_r{tag}"], args[f"phase_r{tag}"]) = \
                    P(vv[0]), P(vv[1])
            args.update(trial1_mass=abs(t1), trial1_angle=math.degrees(cmath.phase(t1)), trial2_mass=abs(t2),
                        trial2_angle=math.degrees(cmath.phase(t2)))
            out = self.run_in(BAL.two_plane_balancing, **args)
            w1 = cmath.rect(out["correction1_mass"], math.radians(out["correction1_angle"]))
            w2 = cmath.rect(out["correction2_mass"], math.radians(out["correction2_angle"]))
            self.assertAlmostEqual(abs(w1 - w_true[0]), 0.0, delta=1e-12)
            self.assertAlmostEqual(abs(w2 - w_true[1]), 0.0, delta=1e-12)

    def test_absorber_split_frequencies_bracket_tuning(self):
        out = self.run_in(FO.vibration_absorber, main_mass=100.0, main_stiffness=1e6, absorber_mass=10.0,
                          tune_frequency=None)
        fn = out["main_natural_frequency"]
        self.assertLess(out["split_frequency_low"], fn)
        self.assertGreater(out["split_frequency_high"], fn)
        mu = 0.1
        self.assertAlmostEqual((out["split_frequency_low"] / fn) ** 2, 1 + mu / 2 - math.sqrt(mu + mu * mu / 4),
                               places=12)

    @staticmethod
    def _x1_amplification(m1, k1, m2, k2, c, w):
        """|X1| k1 / F0 of the exact 2-DOF system (force on m1, damper c between m1 and m2), independent of
        the calculator code: X1/F0 = Z22 / (Z11 Z22 - Z12^2)."""
        z22 = complex(k2 - m2 * w * w, c * w)
        z11 = complex(k1 + k2 - m1 * w * w, c * w)
        z12 = complex(k2, c * w)
        return abs(z22 / (z11 * z22 - z12 * z12)) * k1

    def _frf_peak(self, m1, k1, m2, k2, c, n=4000):
        wn = math.sqrt(k1 / m1)
        lo, hi = 0.6 * wn, 1.3 * wn
        h = (hi - lo) / n
        amp = lambda w: self._x1_amplification(m1, k1, m2, k2, c, w)
        i = max(range(n + 1), key=lambda j: amp(lo + j * h))
        a, b = lo + (i - 1) * h, lo + (i + 1) * h
        for _ in range(60):                                   # ternary refinement of the grid maximum
            p, q = a + (b - a) / 3, b - (b - a) / 3
            if amp(p) < amp(q):
                a = p
            else:
                b = q
        return amp(0.5 * (a + b))

    def test_absorber_den_hartog_optimum_against_exact_frequency_response(self):
        """With the calculator's optimal k2 and c, the exact 2-DOF peak must sit just above Den Hartog's fixed-
        point height sqrt(1 + 2/mu) (<= +0.5 % up to mu = 0.25) and below the peaks for 0.8 c and 1.25 c. The
        old absorber-referenced c (too low by 1/(1 + mu)) gives +0.7 % at mu = 0.05 and +8.8 % at mu = 0.25."""
        m1, k1 = 100.0, 1e6
        for mu in (0.02, 0.05, 0.1, 0.25):
            with self.subTest(mu=mu):
                m2 = mu * m1
                out = self.run_in(FO.vibration_absorber, main_mass=m1, main_stiffness=k1, absorber_mass=m2,
                                  tune_frequency=None)
                k2, c = out["optimal_absorber_stiffness"], out["optimal_damping_coefficient"]
                target = out["optimal_peak_amplification"]
                peak = self._frf_peak(m1, k1, m2, k2, c)
                self.assertGreaterEqual(peak, target * (1 - 1e-9))
                self.assertLess(peak / target, 1.005)
                self.assertGreater(self._frf_peak(m1, k1, m2, k2, 0.8 * c), peak)
                self.assertGreater(self._frf_peak(m1, k1, m2, k2, 1.25 * c), peak)
                # the two damping ratios describe the same damper against different critical dampings
                self.assertAlmostEqual(out["optimal_damping_ratio"] * 2 * m2 * math.sqrt(k1 / m1), c, places=9)
                self.assertAlmostEqual(out["optimal_damping_ratio_absorber"] * 2 * math.sqrt(k2 * m2), c, places=9)

    def test_spin_up_friction_always_opposes_rotation(self):
        """Independent check: integrate I dw/dt = tau - tau_f sign(w) step by step and compare the time to reach
        the target; and the work-energy balance W_drive + W_friction = dE for speeding up and slowing down."""
        cases = [(2.0, 0.0, 2.0, 0.0, 50.0, 50.0), (2.0, -10.0, 2.0, 0.0, 50.0, 8.333333333333334),
                 (2.0, 1.0, 2.0, 40.0, 50.0, 20.0), (0.002, 0.1, 0.02, 314.1592653589793, 0.0, 7.853981633974483),
                 (0.5, -1.0, 0.25, 10.0, 30.0, 8.0)]
        for inertia, tau, tau_f, w_target, w0, t_expect in cases:
            with self.subTest(tau=tau, tau_f=tau_f, w0=w0, w_target=w_target):
                out = self.run_in(RO.spin_up_time, inertia=inertia, drive_torque=tau, friction_torque=tau_f,
                                  target_speed=w_target, initial_speed=w0)
                self.assertAlmostEqual(out["time"], t_expect, places=9)
                self.assertAlmostEqual(out["drive_work"] + out["friction_work"], out["kinetic_energy_change"],
                                       delta=1e-9 * max(1.0, abs(out["kinetic_energy_change"])))
                # explicit time stepping with friction opposing the current rotation direction
                w, t, dt = w0, 0.0, t_expect / 50000.0
                up = w_target > w0
                while (w < w_target) if up else (w > w_target):
                    sgn = 1.0 if w > 0 else (-1.0 if w < 0 else (1.0 if tau > 0 else -1.0))
                    w += (tau - tau_f * sgn) / inertia * dt
                    t += dt
                self.assertAlmostEqual(t / t_expect, 1.0, delta=1e-4)


class ApiAndRefusals(_Base):
    def test_mixed_units_via_api(self):
        out = self.api("dynamics_vibration.circular_motion", {"radius": "4 in", "omega": "3000 rpm"})
        self.assertTrue(out["ok"], out)
        self.assertAlmostEqual(out["outputs"]["speed"]["value"], 0.1016 * 314.1592653589793, places=9)
        out = self.api("dynamics_vibration.random_vibration_grms",
                       {"frequencies": ["20 Hz", "2000 Hz"], "psd": ["0.04 gn^2/Hz", "0.04 gn^2/Hz"]})
        self.assertTrue(out["ok"], out)

    def test_refusals_are_typed_errors(self):
        bad = [
            ("dynamics_vibration.sdof_natural_frequency", {"mass": 3, "stiffness": "1 N/m"}),       # bare number
            ("dynamics_vibration.random_vibration_grms", {"frequencies": ["20 Hz", "2000 Hz"],
                                                         "psd": ["0.04 g^2/Hz", "0.04 g^2/Hz"]}),   # gram^2/Hz
            ("dynamics_vibration.beam_natural_frequency", {"boundary": "welded", "youngs_modulus": "200 GPa",
                                                          "second_moment": "1e-8 m^4", "mass_per_length": "1 kg/m",
                                                          "length": "1 m"}),
            ("dynamics_vibration.two_link_arm_inverse_kinematics", {"l1": "1 m", "l2": "1 m", "x": "5 m", "y": "0 m"}),
        ]
        for cid, inputs in bad:
            with self.subTest(cid):
                out = self.api(cid, inputs)
                self.assertFalse(out["ok"])
                self.assertNotEqual(out["error"]["type"], "InternalError")
                self.assertTrue(out["error"].get("fix"))

    def test_search_routes_typical_questions(self):
        queries = {
            "natural frequency of a cantilever beam": "dynamics_vibration.beam",
            "vibration isolation mount selection": "dynamics_vibration.isolator_design",
            "moment of inertia of a solid cylinder": "dynamics_vibration.mass_moment_of_inertia",
            "balance grade G6.3 permissible unbalance": "dynamics_vibration.iso_balance_tolerance",
            "projectile range and time of flight": "dynamics_vibration.projectile_motion",
            "timing belt tension from pluck frequency": "dynamics_vibration.string_belt_frequency",
            "random vibration grms from psd": "dynamics_vibration.random_vibration_grms",
            "drop test shock peak g half sine": "dynamics_vibration.drop_impact_shock",
            "damping ratio from logarithmic decrement": "dynamics_vibration.logarithmic_decrement",
            "two link robot arm inverse kinematics": "dynamics_vibration.two_link_arm_inverse_kinematics",
        }
        for q, prefix in queries.items():
            with self.subTest(q):
                res = self.reg.search(q, limit=5)
                ids = [r["id"] for r in res["results"]]
                self.assertTrue(any(i.startswith(prefix) for i in ids[:3]), f"{q!r} -> {ids}")
                self.assertEqual(res["match"], "strong", f"{q!r} -> {res['match']}")

    def test_deterministic_fuzz_never_internal_error(self):
        """Mutated golden inputs (garbage, wrong units, extremes) must give ok results or typed refusals."""
        rnd = random.Random(2024)
        garbage = ["abc", None, "", 0, -1, "nan", "inf m", [], {}, True, "1 V", "1e308 m", "-1e308 m", "1e-300 m"]
        n = 0
        for cid, calc in sorted(self.reg.calculators.items()):
            for g in calc.golden:
                for _ in range(3):
                    inp = dict(g.inputs)
                    key = rnd.choice(list(inp))
                    val = inp[key]
                    choice = rnd.choice(garbage)
                    if isinstance(val, str) and " " in val and rnd.random() < 0.5:
                        unit = val.split(" ", 1)[1]
                        choice = rnd.choice([f"0 {unit}", f"-1 {unit}", f"1e300 {unit}", f"1e-300 {unit}"])
                    inp[key] = choice
                    out = self.api(cid, inp)
                    n += 1
                    if not out["ok"]:
                        self.assertNotEqual(out["error"]["type"], "InternalError", f"{cid} {inp} -> {out['error']}")
                        self.assertNotIn("bug", out["error"]["message"], f"{cid} {inp} -> {out['error']}")
        self.assertGreater(n, 500)


if __name__ == "__main__":
    unittest.main()
