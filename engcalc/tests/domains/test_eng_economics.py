"""Extra tests for the eng_economics domain (stdlib unittest only).

1. The domain is loaded ON ITS OWN (strict), so its goldens and table checks run even if another domain is broken.
2. The IRS MACRS tables are checked against the depreciation rule they come from (200 %/150 % DB switching to
   straight line with the half-year / mid-quarter convention) and against their column sums. This verifies the
   transcription independently of the PDF extraction.
3. Cross-checks between calculators: every closed form is compared with an independent formulation (explicit
   cash-flow sums, inverse problems, period-by-period simulation), not with its own output.
4. Refusals: bad inputs give RangeError/InputError, and a fuzz run never produces an InternalError.
5. Search routes typical questions to this domain with a strong match.
"""
from __future__ import annotations

import math
import random
import unittest

from engcalc.core import Registry, check_registry, get_table, handle
from engcalc.core.context import run_context
from engcalc.core.errors import InputError, RangeError
from engcalc.domains.eng_economics import cashflow as CF
from engcalc.domains.eng_economics import costs as CO
from engcalc.domains.eng_economics import depreciation as DE
from engcalc.domains.eng_economics import interest as IN
from engcalc.domains.eng_economics import loans as LO

PKG = "engcalc.domains.eng_economics"


def npv(rate, flows):
    return sum(c / (1.0 + rate) ** t for t, c in enumerate(flows))


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = Registry()
        cls.reg.load_package(PKG, strict=True)

    def run_in(self, calc, **values):
        with run_context(self.reg):
            return calc.compute(**values)

    def api(self, cid, **inputs):
        return handle({"action": "run", "id": f"eng_economics.{cid}", "inputs": inputs}, registry=self.reg)


class IsolatedGoldens(_Base):
    def test_domain_loads_and_all_goldens_pass(self):
        rep = check_registry(self.reg, domain="eng_economics")
        self.assertEqual(rep.load_errors, {})
        self.assertGreaterEqual(rep.calculators, 50)
        self.assertGreaterEqual(rep.tables, 5)
        for g in rep.goldens:
            with self.subTest(f"{g.calculator} golden[{g.index}]"):
                self.assertTrue(g.passed, f"{g.message} (source: {g.source})")
        for tid, ok, msg in rep.table_checks:
            with self.subTest(tid):
                self.assertTrue(ok, msg)

    def test_every_calculator_has_two_value_goldens_and_some_published(self):
        n_pub = 0
        for cid, c in self.reg.calculators.items():
            self.assertGreaterEqual(len([g for g in c.golden if g.raises is None]), 2, cid)
            self.assertTrue(c.citations, cid)
            n_pub += sum(g.kind in ("published", "standard") for g in c.golden)
        self.assertGreaterEqual(n_pub, 7)


class MacrsTables(_Base):
    """IRS Tables A-1..A-5 re-derived from the MACRS rule (Pub 946 ch. 4: DB switching to SL; conventions)."""

    @staticmethod
    def rule(rp, first_year_fraction):
        factor = 2.0 if rp <= 10 else 1.5
        d = factor / rp
        rates, bv, used = [], 1.0, 0.0
        for t in range(1, rp + 2):
            frac = first_year_fraction if t == 1 else 1.0
            remaining = rp - used
            if remaining <= 1e-12:
                break
            if t == rp + 1 or remaining <= frac:
                dep = bv
            else:
                dep = max(d * bv * frac, bv * frac / remaining)
            rates.append(100.0 * dep)
            bv -= dep
            used += frac
        return rates

    def test_columns_sum_to_100_and_have_rp_plus_1_years(self):
        with run_context(self.reg):
            tbl = get_table("eng_economics.macrs_gds_percentages")
            for conv in ("half_year", "mid_quarter_q1", "mid_quarter_q2", "mid_quarter_q3", "mid_quarter_q4"):
                for rp in (3, 5, 7, 10, 15, 20):
                    rates = [tbl.value("rate", {"convention": conv, "recovery_period": rp, "year": t})
                             for t in range(1, rp + 2)]
                    with self.subTest(conv=conv, rp=rp):
                        self.assertAlmostEqual(sum(rates), 100.0, delta=1e-6)
                        with self.assertRaises(Exception):
                            tbl.value("rate", {"convention": conv, "recovery_period": rp, "year": rp + 2})

    def test_table_matches_the_depreciation_rule(self):
        fractions = {"half_year": 0.5, "mid_quarter_q1": 10.5 / 12, "mid_quarter_q2": 7.5 / 12,
                     "mid_quarter_q3": 4.5 / 12, "mid_quarter_q4": 1.5 / 12}
        with run_context(self.reg):
            tbl = get_table("eng_economics.macrs_gds_percentages")
            for conv, frac in fractions.items():
                for rp in (3, 5, 7, 10, 15, 20):
                    expect = self.rule(rp, frac)
                    got = [tbl.value("rate", {"convention": conv, "recovery_period": rp, "year": t})
                           for t in range(1, rp + 2)]
                    with self.subTest(conv=conv, rp=rp):
                        self.assertEqual(len(expect), len(got))
                        for k, (e, g) in enumerate(zip(expect, got)):
                            # IRS rounds each rate to 0.01 % (0.001 % for 20-year); the final year is the
                            # remainder to 100 %, so it also absorbs the rounding of the earlier years
                            self.assertAlmostEqual(e, g, delta=0.03 if k == len(got) - 1 else 0.011)

    def test_nonresidential_39yr_rows_sum_to_100(self):
        with run_context(self.reg):
            tbl = get_table("eng_economics.macrs_nonresidential_39yr")
            for m in range(1, 13):
                r = tbl.row({"month": m})
                self.assertAlmostEqual(r["year_1"] + 38 * r["years_2_to_39"] + r["year_40"], 100.0, delta=1e-9)
                # year 1 = (12 - m + 0.5)/12 of a full year, to the table's rounding
                self.assertAlmostEqual(r["year_1"], (12.5 - m) / 12 * r["years_2_to_39"], delta=0.005)

    def test_macrs_schedule_sums_to_basis(self):
        for rp in ("3", "5", "7", "10", "15", "20"):
            out = self.run_in(DE.depreciation_macrs, basis=12345.0, recovery_period=rp, asset=None,
                              convention="mid_quarter_q3", year=1)
            self.assertAlmostEqual(sum(out["depreciation"]), 12345.0, delta=1e-6)
            self.assertEqual(out["book_value"][-1], 0.0)


class PassengerAutoLimits(_Base):
    """Sec. 280F limits (IRS Pub 946 ch. 5 worksheet, Pub 463 ch. 4) re-implemented independently."""

    A1_5YR = (20.0, 32.0, 19.2, 11.52, 11.52, 5.76)     # Pub 946 Table A-1, 5-year column

    def limits(self, year):
        with run_context(self.reg):
            row = get_table("eng_economics.passenger_auto_depreciation_limits").row({"placed_in_service_year": year})
        return [row["year_1"], row["year_2"], row["year_3"], row["year_4_and_later"]]

    def test_table_has_every_year_2018_2025_and_limits_rise_after_year_1(self):
        for y in range(2018, 2026):
            lim = self.limits(y)
            with self.subTest(y=y):
                self.assertTrue(all(x > 0 for x in lim))
                self.assertGreater(lim[1], lim[0])          # 2nd-year limit is the largest
                self.assertGreater(lim[0], lim[2])
                self.assertGreater(lim[2], lim[3])
        with run_context(self.reg):
            row = get_table("eng_economics.passenger_auto_depreciation_limits").row({"placed_in_service_year": 2025})
        self.assertEqual(row["year_1_with_special_allowance"] - row["year_1"], 8000)   # 20,200 vs 12,200

    def test_capped_schedule_matches_the_worksheet(self):
        rnd = random.Random(3)
        for _ in range(120):
            y = rnd.randint(2018, 2025)
            basis = rnd.choice([9000.0, 30000.0, 52000.0, 61500.0, 80000.0, 150000.0, rnd.uniform(5e3, 2e5)])
            u = rnd.choice([1.0, 0.9, 0.75, 0.51])
            out = self.run_in(DE.depreciation_macrs, basis=basis, recovery_period="5", asset=None,
                              convention="half_year", year=1, passenger_automobile="yes", placed_in_service_year=y,
                              business_use=u)
            lim = self.limits(y)
            caps = [lim[min(t, 4) - 1] for t in range(1, 7)]
            allowed = [min(c, basis * r / 100.0) for c, r in zip(caps, self.A1_5YR)]   # worksheet line 20
            with self.subTest(y=y, basis=basis, u=u):
                for got, a in zip(out["depreciation"], allowed):
                    self.assertAlmostEqual(got, u * a, delta=1e-9 * basis)
                for got, c in zip(out["deduction_limit"], caps):
                    self.assertAlmostEqual(got, u * c, delta=1e-9)
                self.assertAlmostEqual(out["unrecovered_basis"], basis - sum(allowed), delta=1e-6)
                self.assertAlmostEqual(out["post_recovery_annual_limit"], u * lim[3], delta=1e-9)
                self.assertTrue(all(d <= u * c + 1e-9 for d, c in zip(out["depreciation"], caps)))
                if u == 1.0:
                    self.assertAlmostEqual(out["total_depreciation"] + out["unrecovered_basis"], basis, delta=1e-6)

    def test_verifier_case_80000_car_is_capped(self):
        r = self.api("depreciation_macrs", basis="80000 USD", asset="automobiles_taxis", passenger_automobile="yes",
                     placed_in_service_year=2025, year=2)
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["outputs"]["first_year_depreciation"]["value"], 12200.0)
        self.assertEqual(r["outputs"]["selected_year_depreciation"]["value"], 19600.0)
        self.assertTrue(any("Sec. 280F" in w for w in r.get("warnings", [])), r.get("warnings"))
        self.assertIn("eng_economics.passenger_auto_depreciation_limits", [t["table"] for t in r["tables_used"]])

    def test_car_asset_needs_the_passenger_automobile_answer(self):
        for asset in ("automobiles_taxis", "light_general_purpose_trucks"):
            r = self.api("depreciation_macrs", basis="80000 USD", asset=asset)
            with self.subTest(asset=asset):
                self.assertFalse(r["ok"], r)
                self.assertEqual(r["error"]["type"], "InputError")
                self.assertIn("passenger_automobile", r["error"]["fix"])

    def test_plain_5_year_property_warns_only_above_the_lowest_limits(self):
        hi = self.api("depreciation_macrs", basis="80000 USD", recovery_period="5")
        self.assertTrue(any("passenger automobile" in w for w in hi.get("warnings", [])), hi.get("warnings"))
        lo = self.api("depreciation_macrs", basis="40000 USD", recovery_period="5")
        self.assertFalse(lo.get("warnings"), lo.get("warnings"))
        comp = self.api("depreciation_macrs", basis="80000 USD", asset="information_systems_computers")
        self.assertFalse(comp.get("warnings"), comp.get("warnings"))
        no = self.api("depreciation_macrs", basis="80000 USD", recovery_period="5", passenger_automobile="no")
        self.assertFalse(no.get("warnings"), no.get("warnings"))

    def test_asset_lookup_points_cars_to_the_limits(self):
        car = self.api("macrs_asset_class_lookup", asset="automobiles_taxis")
        self.assertTrue(any("Sec. 280F" in w for w in car.get("warnings", [])), car.get("warnings"))
        pc = self.api("macrs_asset_class_lookup", asset="information_systems_computers")
        self.assertFalse(pc.get("warnings"), pc.get("warnings"))


class CrossChecks(_Base):
    def test_factor_identities(self):
        for i in (0.0, 0.001, 0.05, 0.1, 0.35):
            for n in (1, 2, 7, 30, 120):
                f = self.run_in(IN.compound_interest_factors, i=i, n=n)
                self.assertAlmostEqual(f["fp"] * f["pf"], 1.0, places=12)
                self.assertAlmostEqual(f["pa"] * f["ap"], 1.0, places=12)
                self.assertAlmostEqual(f["ap"], f["af"] + i, places=12)
                self.assertAlmostEqual(f["fa"], f["pa"] * f["fp"], delta=1e-9 * f["fa"])
                self.assertAlmostEqual(f["ag"], f["pg"] * f["ap"], delta=1e-9 * max(1, f["ag"]))
                pg_sum = sum((t - 1) / (1 + i) ** t for t in range(1, n + 1))
                self.assertAlmostEqual(f["pg"], pg_sum, delta=1e-9 * max(1.0, pg_sum))

    def test_loan_payment_inverse_problems(self):
        base = self.run_in(LO.loan_payment, principal=31750.0, annual_rate=0.0749, term=6.0, payment=None,
                           payments_per_year=12, balloon=0.0)
        a = base["payment"]
        p = self.run_in(LO.loan_payment, principal=None, annual_rate=0.0749, term=6.0, payment=a,
                        payments_per_year=12, balloon=0.0)
        self.assertAlmostEqual(p["principal"], 31750.0, delta=1e-6)
        r = self.run_in(LO.loan_payment, principal=31750.0, annual_rate=None, term=6.0, payment=a,
                        payments_per_year=12, balloon=0.0)
        self.assertAlmostEqual(r["annual_rate"], 7.49, delta=1e-7)
        n = self.run_in(LO.loan_payment, principal=31750.0, annual_rate=0.0749, term=None, payment=a,
                        payments_per_year=12, balloon=0.0)
        self.assertAlmostEqual(n["number_of_payments"], 72.0, delta=1e-6)
        tvm = self.run_in(IN.tvm_solver, n=72.0, rate=0.0749 / 12, pv=31750.0, pmt=None, fv=0.0, timing="end")
        self.assertAlmostEqual(-tvm["pmt"], a, delta=1e-9)

    def test_schedule_closes_and_matches_balance_calculator(self):
        s = self.run_in(LO.loan_amortization_schedule, principal=24000.0, annual_rate=0.065, term=5.0,
                        payments_per_year=12, extra_payment=0.0)
        self.assertEqual(s["number_of_payments"], 60)
        self.assertEqual(s["balance"][-1], 0.0)
        self.assertAlmostEqual(sum(s["principal_paid"]), 24000.0, delta=1e-6)
        self.assertAlmostEqual(s["total_interest"], 60 * s["regular_payment"] - 24000.0, delta=1e-6)
        for k in (1, 17, 36, 59):
            b = self.run_in(LO.loan_balance_after_payments, principal=24000.0, annual_rate=0.065, term=5.0,
                            payments_per_year=12, payments_made=k)
            self.assertAlmostEqual(b["remaining_balance"], s["balance"][k - 1], delta=1e-6)

    def test_extra_payment_simulation_matches_schedule(self):
        s = self.run_in(LO.loan_amortization_schedule, principal=15000.0, annual_rate=0.09, term=4.0,
                        payments_per_year=12, extra_payment=75.0)
        p = self.run_in(LO.loan_payoff_extra_payment, balance=15000.0, annual_rate=0.09,
                        regular_payment=s["regular_payment"], extra_payment=75.0, lump_sum=0.0, payments_per_year=12)
        self.assertEqual(p["payments_without"], 48)
        self.assertEqual(p["payments_with"], s["number_of_payments"])
        self.assertAlmostEqual(p["interest_with"], s["total_interest"], delta=1e-6)

    def test_solved_term_total_matches_simulation_with_and_without_balloon(self):
        rnd = random.Random(21)
        for _ in range(60):
            p = rnd.uniform(5e3, 5e5)
            apr = rnd.choice([0.0, 0.029, 0.06, 0.12, 0.2])
            m = rnd.choice([12, 26, 4])
            i = apr / m
            b = rnd.choice([0.0, 0.0, rnd.uniform(0.05, 0.6) * p])
            a = p * i * rnd.uniform(1.05, 4.0) + (p - b) / rnd.uniform(30.0, 300.0)   # > interest per period
            out = self.run_in(LO.loan_payment, principal=p, annual_rate=apr, term=None, payment=a,
                              payments_per_year=m, balloon=b)
            n = out["number_of_payments"]
            k = math.floor(n + 1e-9)
            # period-by-period: pay A while the term lasts; the final payment clears the balance
            bal, paid = p, 0.0
            for t in range(1, k + 1):
                bal = bal * (1 + i) - a
                paid += a
            if n - k > 1e-6:
                paid += bal * (1 + i)       # one more period of interest, then pay everything (incl. balloon)
            else:
                paid += bal                 # whole n: the balance left is the balloon, paid with payment n
                self.assertAlmostEqual(bal, b, delta=1e-6 * p)
            with self.subTest(p=p, apr=apr, m=m, b=b):
                self.assertAlmostEqual(out["total_paid"], paid, delta=1e-7 * p)

    def test_balloon_warning_names_the_real_final_payment(self):
        r = self.api("loan_payment", principal="30000 USD", annual_rate="6 %", payment="500 USD", balloon="10000 USD")
        self.assertTrue(r["ok"], r)
        w = " ".join(r.get("warnings", []))
        self.assertIn("10225.06", w)
        self.assertNotIn("smaller", w)
        self.assertAlmostEqual(r["outputs"]["total_interest"]["value"], 5225.0639193, delta=1e-6)

    def test_apr_with_fees_is_the_rate_on_the_amount_financed(self):
        a = self.run_in(LO.apr_with_fees, loan_amount=18000.0, fees=540.0, note_rate=0.055, term=5.0,
                        payments_per_year=12)
        r = self.run_in(LO.loan_payment, principal=a["amount_financed"], annual_rate=None, term=5.0,
                        payment=a["payment"], payments_per_year=12, balloon=0.0)
        self.assertAlmostEqual(a["apr"], r["annual_rate"], delta=1e-7)
        self.assertGreater(a["apr"], 5.5)

    def test_npv_irr_mirr_consistency(self):
        rnd = random.Random(11)
        for _ in range(40):
            n = rnd.randint(2, 15)
            flows = [-rnd.uniform(500, 5000)] + [rnd.uniform(50, 1500) for _ in range(n)]
            if sum(flows) <= 0:
                continue
            irr = self.run_in(CF.irr_cash_flows, cash_flows=flows)["irr"] / 100.0
            if not 0.0 <= irr < 1.0:
                continue
            self.assertAlmostEqual(npv(irr, flows), 0.0, delta=1e-7 * abs(flows[0]))
            m = self.run_in(CF.mirr_cash_flows, cash_flows=flows, finance_rate=irr, reinvestment_rate=irr)
            self.assertAlmostEqual(m["mirr"] / 100.0, irr, delta=1e-9)
            r = rnd.uniform(0.0, 0.3)
            out = self.run_in(CF.npv_cash_flows, rate=r, cash_flows=flows)
            self.assertAlmostEqual(out["npv"], npv(r, flows), delta=1e-8 * abs(flows[0]))

    def test_gradients_equal_explicit_sums(self):
        g = self.run_in(IN.gradient_series_present_worth, base_amount=700.0, n=12, i=0.07, arithmetic_gradient=-25.0,
                        geometric_rate=None)
        self.assertAlmostEqual(g["present_worth"], npv(0.07, [0.0] + [700.0 - 25.0 * t for t in range(12)]),
                               delta=1e-8)
        g = self.run_in(IN.gradient_series_present_worth, base_amount=700.0, n=12, i=0.07, arithmetic_gradient=None,
                        geometric_rate=0.04)
        self.assertAlmostEqual(g["present_worth"], npv(0.07, [0.0] + [700.0 * 1.04 ** t for t in range(12)]),
                               delta=1e-8)

    def test_tco_bond_savings_against_explicit_cash_flows(self):
        t = self.run_in(CO.total_cost_of_ownership, purchase_price=42000.0, years=7, discount_rate=0.06,
                        annual_operating_cost=2900.0, operating_cost_growth=0.025, resale_value=9000.0, annual_usage=1)
        flows = [42000.0] + [2900.0 * 1.025 ** k for k in range(7)]
        flows[-1] -= 9000.0
        self.assertAlmostEqual(t["present_worth_cost"], npv(0.06, flows), delta=1e-7)
        b = self.run_in(CF.bond_price_yield, face_value=1000.0, coupon_rate=0.045, coupons_per_year=2,
                        years_to_maturity=7.0, price=None, market_yield=0.052)
        self.assertAlmostEqual(b["price"], npv(0.026, [0.0] + [22.5] * 13 + [1022.5]), delta=1e-8)
        s = self.run_in(LO.savings_goal, annual_rate=0.048, years=8.0, periodic_deposit=250.0, target=None,
                        initial_deposit=3000.0, deposits_per_year=12, timing="end")
        tv = self.run_in(IN.tvm_solver, n=96.0, rate=0.004, pv=-3000.0, pmt=-250.0, fv=None, timing="end")
        self.assertAlmostEqual(s["future_value"], tv["fv"], delta=1e-7)

    def test_capital_recovery_and_aw_comparison_agree(self):
        cr = self.run_in(CF.capital_recovery_annual_cost, first_cost=8000.0, salvage_value=1500.0, rate=0.09, life=6,
                         annual_operating_cost=700.0)
        aw = self.run_in(CF.annual_worth_comparison, first_costs=[8000.0, 1.0], annual_costs=[700.0, 1.0],
                         lives=[6, 1], rate=0.09, salvage_values=[1500.0, 0.0], annual_benefits=None, names=None)
        self.assertAlmostEqual(aw["equivalent_annual_cost"][0], cr["equivalent_annual_cost"], delta=1e-9)
        esl = self.run_in(CF.economic_service_life, first_cost=8000.0, market_values=[6000.0, 1500.0],
                          operating_costs=[700.0, 700.0], rate=0.09)
        cr2 = self.run_in(CF.capital_recovery_annual_cost, first_cost=8000.0, salvage_value=1500.0, rate=0.09, life=2,
                          annual_operating_cost=700.0)
        self.assertAlmostEqual(esl["total_annual_cost"][1], cr2["equivalent_annual_cost"], delta=1e-9)

    def test_rate_round_trips(self):
        for comp in ("annually", "semiannually", "quarterly", "monthly", "weekly", "daily", "continuous"):
            e = self.run_in(IN.effective_interest_rate, nominal_rate=0.0873, effective_rate=None, compounding=comp,
                            payments_per_year=12)
            back = self.run_in(IN.effective_interest_rate, nominal_rate=None,
                               effective_rate=e["effective_annual_rate"] / 100, compounding=comp, payments_per_year=12)
            self.assertAlmostEqual(back["nominal_rate"], 8.73, delta=1e-9)
        s = self.run_in(IN.single_sum_compound, present_value=1000.0, future_value=None, annual_rate=0.0873,
                        years=3.25, compounding="quarterly")
        f = self.run_in(IN.single_sum_compound, present_value=None, future_value=s["future_value"], annual_rate=0.0873,
                        years=3.25, compounding="quarterly")
        self.assertAlmostEqual(f["present_value"], 1000.0, delta=1e-9)

    def test_depreciation_schedules_reach_salvage(self):
        for calc in (DE.depreciation_straight_line, DE.depreciation_sum_of_years_digits):
            out = self.run_in(calc, cost=23000.0, salvage_value=2500.0, life=7)
            self.assertAlmostEqual(sum(out["depreciation"]), 20500.0, delta=1e-8)
            self.assertAlmostEqual(out["book_value"][-1], 2500.0, delta=1e-8)
        ddb = self.run_in(DE.depreciation_declining_balance, cost=23000.0, salvage_value=2500.0, life=7, factor=2.0,
                          switch_to_straight_line=True)
        self.assertAlmostEqual(ddb["book_value"][-1], 2500.0, delta=1e-8)
        self.assertTrue(all(b >= 2500.0 - 1e-9 for b in ddb["book_value"]))

    def test_learning_curve_models(self):
        u = self.run_in(CO.learning_curve, first_unit_time=40.0, learning_rate=0.85, unit_number=64, model="unit",
                        labor_rate=0.0)
        self.assertAlmostEqual(u["unit_time"], 40.0 * 0.85 ** 6, delta=1e-9)   # 64 = 2^6 doublings
        c = self.run_in(CO.learning_curve, first_unit_time=40.0, learning_rate=0.85, unit_number=64,
                        model="cumulative_average", labor_rate=0.0)
        self.assertAlmostEqual(c["average_time"], 40.0 * 0.85 ** 6, delta=1e-9)
        g = self.run_in(CO.learning_curve, first_unit_time=1000.0, learning_rate=0.8, unit_number=2, model="unit",
                        labor_rate=0.0)
        self.assertAlmostEqual(g["unit_time"], 800.0, delta=1e-9)   # GAO-20-195G App. VII: unit 2 = $800

    def test_bom_order_quantities_equal_exact_fractions(self):
        from fractions import Fraction
        for pct in range(0, 101, 1):
            a_str = f"{pct} %"
            for q, n in ((5, 5000000), (3, 10000000), (10, 10000000), (7, 1234567), (1, 9999999), (25, 400000)):
                r = self.api("bom_cost_rollup", quantities_per_assembly=[q], unit_costs=["1 USD"], build_quantity=n,
                             attrition=[a_str])
                exact = Fraction(q) * n * (1 + Fraction(pct, 100))
                want = -((-exact.numerator) // exact.denominator)
                with self.subTest(q=q, n=n, a=a_str):
                    self.assertTrue(r["ok"], r)
                    self.assertEqual(r["outputs"]["order_quantities"]["value"], [want])

    def test_bare_markup_number_warns(self):
        r = self.api("markup_margin_price", cost="10 USD", markup=5)
        self.assertTrue(r["ok"], r)
        self.assertTrue(any("'5 %'" in w for w in r.get("warnings", [])), r.get("warnings"))
        r2 = self.api("markup_margin_price", cost="10 USD", markup="5 %")
        self.assertFalse(r2.get("warnings"), r2.get("warnings"))
        self.assertAlmostEqual(r2["outputs"]["price"]["value"], 10.5, delta=1e-12)


class Refusals(_Base):
    def test_typical_mistakes_are_refused_with_a_fix(self):
        cases = [
            ("loan_payment", {"principal": "20000 USD", "annual_rate": 6.5, "term": "60 months"}, "RangeError"),
            ("loan_payment", {"principal": 20000, "annual_rate": "6.5 %", "term": "60 months"}, "InputError"),
            ("loan_payment", {"principal": "20000 USD", "annual_rate": "6.5 %", "term": "60.5 months"}, "RangeError"),
            ("loan_payment", {"principal": "20000 USD", "annual_rate": "6.5 %"}, "InputError"),
            ("npv_cash_flows", {"rate": "8 %", "cash_flows": ["-100 USD"]}, "InputError"),
            ("irr_cash_flows", {"cash_flows": ["-100 USD", "-50 USD"]}, "RangeError"),
            ("depreciation_macrs", {"basis": "1000 USD"}, "InputError"),
            ("depreciation_macrs", {"basis": "60000 USD", "asset": "automobiles_taxis"}, "InputError"),
            ("depreciation_macrs", {"basis": "60000 USD", "recovery_period": "5", "passenger_automobile": "yes"},
             "InputError"),
            ("depreciation_macrs", {"basis": "60000 USD", "recovery_period": "5", "passenger_automobile": "yes",
                                    "placed_in_service_year": 2025, "business_use": "40 %"}, "RangeError"),
            ("volume_price_breaks", {"break_quantities": [10, 1], "unit_prices": ["1 USD", "2 USD"],
                                     "quantity_needed": 5}, "InputError"),
            ("vehicle_mileage_deduction", {"distance": "100 mi", "period": "1999"}, "InputError"),
        ]
        for cid, inputs, etype in cases:
            with self.subTest(cid=cid, inputs=inputs):
                r = self.api(cid, **inputs)
                self.assertFalse(r["ok"], r)
                self.assertEqual(r["error"]["type"], etype, r["error"])
                self.assertTrue(r["error"].get("fix") or r["error"].get("message"), r["error"])

    def test_compute_raises_typed_errors(self):
        with self.assertRaises(RangeError):
            self.run_in(LO.loan_payoff_extra_payment, balance=5000.0, annual_rate=0.24, regular_payment=100.0,
                        extra_payment=0.0, lump_sum=0.0, payments_per_year=12)
        with self.assertRaises(InputError):
            self.run_in(CO.markup_margin_price, cost=None, price=None, markup=0.5, margin=0.2)

    def test_fuzz_never_internal_error(self):
        odd = [None, "", 0, -1, 1e308, float("nan"), True, [], {}, [1, 2], "12", "1e999 USD", "nan USD", "5 %%",
               "-5 USD", "0 %", "100 %", "250 %", "1e6 USD", "0 USD", "3 months", "1e5 yr", ["1 USD", "x"],
               ["-1000 USD", "1e300 USD"], ["0 USD", "0 USD"], [1, 2, 3, 4], "half_year", "2025", "x" * 3000]
        rnd = random.Random(5)
        for cid, calc in self.reg.calculators.items():
            names = [i.name for i in calc.inputs]
            for _ in range(40):
                req = {"action": "run", "id": cid, "inputs": {n: rnd.choice(odd) for n in names if rnd.random() < 0.9}}
                r = handle(req, registry=self.reg)
                with self.subTest(cid=cid):
                    self.assertNotEqual(r.get("error", {}).get("type"), "InternalError", (req, r.get("error")))

    def test_golden_inputs_perturbed_never_internal_error(self):
        """Valid-looking inputs scaled around the goldens: results or structured errors only."""
        rnd = random.Random(9)
        for cid, calc in self.reg.calculators.items():
            for g in calc.golden:
                if g.raises:
                    continue
                for _ in range(6):
                    inputs = {}
                    for k, v in g.inputs.items():
                        if isinstance(v, str) and v[:1] in "-0123456789":
                            num, _, unit = v.partition(" ")
                            try:
                                inputs[k] = f"{float(num) * rnd.choice([0, 0.01, 0.5, 2, 37, 1e4]):g} {unit}".strip()
                            except ValueError:
                                inputs[k] = v
                        else:
                            inputs[k] = v
                    r = handle({"action": "run", "id": cid, "inputs": inputs}, registry=self.reg)
                    with self.subTest(cid=cid):
                        self.assertNotEqual(r.get("error", {}).get("type"), "InternalError", (inputs, r.get("error")))
                        if r["ok"]:
                            for o in r["outputs"].values():
                                vals = o["value"] if isinstance(o["value"], list) else [o["value"]]
                                for x in vals:
                                    if isinstance(x, float):
                                        self.assertTrue(math.isfinite(x), (cid, inputs))


class Search(_Base):
    def test_typical_questions_route_here(self):
        cases = {
            "car loan monthly payment": "loan_payment",
            "payoff amount after 24 payments": "loan_balance_after_payments",
            "how much interest will I save paying extra on my car loan": "loan_payoff_extra_payment",
            "amortization schedule": "loan_amortization_schedule",
            "net present value of cash flows": "npv_cash_flows",
            "internal rate of return": "irr_cash_flows",
            "macrs depreciation 5 year property": "depreciation_macrs",
            "depreciate my car for business": "depreciation_macrs",
            "section 280f car depreciation limit": "depreciation_macrs",
            "break even quantity": "break_even_analysis",
            "should I buy a 3d printer or outsource parts": "two_alternative_breakeven",
            "markup vs margin": "markup_margin_price",
            "bom cost per board with attrition": "bom_cost_rollup",
            "price breaks for 100 resistors": "volume_price_breaks",
            "APR with origination fee": "apr_with_fees",
            "effective annual rate monthly compounding": "effective_interest_rate",
            "payback period": "payback_period",
            "economic order quantity": "economic_order_quantity",
            "irs mileage rate": "vehicle_mileage_deduction",
            "when to replace equipment economic life": "economic_service_life",
            "bond yield to maturity": "bond_price_yield",
            "rule of 72 doubling time": "time_to_multiply",
        }
        for q, want in cases.items():
            with self.subTest(q=q):
                r = self.reg.search(q, limit=3)
                self.assertEqual(r["match"], "strong", r)
                self.assertEqual(r["results"][0]["id"], f"eng_economics.{want}", [x["id"] for x in r["results"]])


if __name__ == "__main__":
    unittest.main()
