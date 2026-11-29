"""Cash-flow evaluation: NPV/FW/AW, IRR, MIRR, incremental IRR, payback, capital recovery, alternatives by
annual worth, economic service life, benefit/cost ratio, bonds, WACC and ROI (Blank & Tarquin 7e Ch. 5-13)."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator

from . import _helpers as H
from ._refs import (BT_AW, BT_BC, BT_BOND, BT_CR, BT_ESL, BT_EV, BT_FIND_IN, BT_INCR, BT_IRR, BT_MIRR, BT_PAYBACK,
                    BT_PW, BT_ROR, BT_SENS, BT_WACC)


def _flows(name="cash_flows", desc="net cash flow of each period, starting at time 0 (investment negative, "
                                   "income positive), e.g. ['-1000 USD', '300 USD', '400 USD']"):
    return Input(name, "USD", desc, many=True, min_items=2, max_items=1201)


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="npv_cash_flows",
    title="Net present value (NPV / PW), future worth and annual worth of a cash-flow series",
    description="Discounts a list of end-of-period net cash flows (index 0 = now) at rate i per period: "
                "NPV = sum CF_t/(1+i)^t. Also gives the PV of inflows and outflows, future worth, equivalent "
                "annual worth and the profitability index.",
    inputs=[H.rate_input("rate", "discount rate / MARR per period", soft_max=0.5, aliases=("i", "marr")),
            _flows()],
    outputs=[Output("npv", "USD", "net present value (present worth) at time 0"),
             Output("pv_inflows", "USD", "present value of the positive cash flows"),
             Output("pv_outflows", "USD", "present value of the negative cash flows (as a positive number)"),
             Output("future_worth", "USD", "equivalent value at the last period N: NPV (1+i)^N"),
             Output("annual_worth", "USD", "equivalent uniform amount per period: NPV (A/P,i,N)"),
             Output("profitability_index", "text", "PV(inflows) / PV(outflows) to 6 significant figures, or "
                                                   "'undefined' when there are no negative cash flows"),
             Output("decision", "text", "accept/reject at this rate")],
    formula=[("NPV = sum_{t=0..N} CF_t / (1+i)^t", BT_PW), ("FW = NPV (1+i)^N", BT_PW),
             ("AW = NPV (A/P,i,N)", BT_CR), "PI = PV(inflows) / PV(outflows)"],
    assumptions=["cash flows occur at the END of each period (index 0 = now)", "constant discount rate",
                 "the rate's period equals the cash-flow period"],
    citations=[BT_PW, BT_CR],
    confidence="high",
    tags=["npv", "net present value", "present worth", "discounted cash flow", "dcf", "future worth",
          "annual worth", "profitability index", "project evaluation", "investment"],
    golden=[
        Golden({"rate": "10 %", "cash_flows": ["-1000 USD", "500 USD", "500 USD", "500 USD"]},
               {"npv": 243.425995, "pv_inflows": 1243.425995, "pv_outflows": 1000.0, "future_worth": 324.0,
                "annual_worth": 97.885196, "decision": "accept: NPV > 0 at this rate",
                "profitability_index": "1.24343"},
               rel_tol=1e-8,
               source="hand: 500/1.1 + 500/1.21 + 500/1.331 = 454.5455 + 413.2231 + 375.6574 = 1243.4260; "
                      "NPV = 243.4260; FW = -1000*1.331 + 500*(1.21 + 1.1 + 1) = 324.0; AW = 243.4260/2.4868520 = "
                      "97.8852; PI = 1243.4260/1000 = 1.24343", kind="hand"),
        Golden({"rate": "5 %", "cash_flows": ["-370000 USD", "420000 USD"]}, {"npv": 30000.0}, rel_tol=1e-10,
               source="hand: 420000/1.05 = 400000; NPV = 400000 - 370000 = 30000 USD", kind="hand"),
        Golden({"rate": "0 %", "cash_flows": ["-100 USD", "30 USD", "30 USD"]},
               {"npv": -40.0, "decision": "reject: NPV < 0 at this rate"}, rel_tol=1e-12,
               source="hand: i = 0: NPV = -100 + 30 + 30 = -40", kind="hand"),
        Golden({"rate": "10 %", "cash_flows": ["0 USD", "110 USD", "121 USD"]},
               {"npv": 200.0, "profitability_index": "undefined (no negative cash flows)"}, rel_tol=1e-12,
               source="hand: PV of an income stream: 110/1.1 + 121/1.21 = 100 + 100 = 200 USD", kind="hand"),
        Golden({"rate": "10 %", "cash_flows": [-1000, 500]}, raises="InputError",
               source="bare numbers have no currency unit -> refused (pass '-1000 USD')", kind="hand"),
    ],
)
def npv_cash_flows(rate, cash_flows):
    pv_terms = [cf * H.pf(rate, t) for t, cf in enumerate(cash_flows)]
    total = sum(pv_terms)
    pin = sum(x for x in pv_terms if x > 0)
    pout = -sum(x for x in pv_terms if x < 0)
    n = len(cash_flows) - 1
    pi = f"{pin / pout:.6g}" if pout > 0 else "undefined (no negative cash flows)"
    if total > 0:
        dec = "accept: NPV > 0 at this rate"
    elif total < 0:
        dec = "reject: NPV < 0 at this rate"
    else:
        dec = "indifferent: NPV = 0 (the rate equals the IRR)"
    return {"npv": total, "pv_inflows": pin, "pv_outflows": pout, "future_worth": total * H.fp(rate, n),
            "annual_worth": total * H.ap(rate, n), "profitability_index": pi, "decision": dec}


# ------------------------------------------------------------------------------------------------------------
def _irr_all(flows):
    if H.sign_changes(flows) == 0:
        raise RangeError("all cash flows have the same sign, so no rate of return exists",
                         field="cash_flows", fix="the investment must be negative and the returns positive")
    lo, hi = H.rate_bounds(len(flows) - 1)
    roots = H.rate_roots(lambda r: H.npv(r, flows), lo, hi)
    if not roots:
        raise RangeError(f"NPV does not cross zero for any rate between {100 * lo:.3g} % and {100 * hi:.4g} % per "
                         "period",
                         field="cash_flows", fix="check the cash flows (signs and magnitudes)")
    return roots


@calculator(
    id="irr_cash_flows",
    title="Internal rate of return (IRR / ROR) of a cash-flow series, with multiple-root check",
    description="The rate i* that makes NPV = 0 for a list of end-of-period cash flows (index 0 = now). All "
                "roots between -99 % and 1000 % per period are searched; non-conventional series (several sign "
                "changes) can have several IRRs, which are all reported with a warning.",
    inputs=[_flows()],
    outputs=[Output("irr", "%", "internal rate of return per period (the smallest non-negative root, else "
                                "the root nearest zero)"),
             Output("all_rates", "%", "every rate found that makes NPV = 0", many=True),
             Output("sign_changes", "1", "number of sign changes in the series (upper bound on the number of "
                                         "IRRs, Descartes' rule)", integer=True)],
    formula=[("0 = sum_{t=0..N} CF_t / (1+i*)^t", BT_IRR),
             ("number of real roots i* > -1 <= number of sign changes (Descartes)", BT_IRR),
             "roots found by scanning ln(1+i) on a fine grid and bisecting each sign change"],
    assumptions=["end-of-period cash flows", "roots closer than about 0.1 % of (1+i) apart may merge"],
    citations=[BT_IRR],
    confidence="high",
    tags=["irr", "internal rate of return", "rate of return", "ror", "yield", "investment return",
          "multiple irr"],
    golden=[
        Golden({"cash_flows": ["-1000 USD", "0 USD", "0 USD", "1331 USD"]}, {"irr": 10.0, "sign_changes": 1},
               rel_tol=1e-9, source="hand: 1000 (1+i)^3 = 1331 -> i = 1.331^(1/3) - 1 = 0.10", kind="hand"),
        Golden({"cash_flows": ["-1000 USD", "500 USD", "500 USD", "500 USD"]}, {"irr": 23.375193},
               rel_tol=1e-7,
               source="hand: check 500/1.23375193 + 500/1.23375193^2 + 500/1.23375193^3 = 405.268 + 328.484 + "
                      "266.248 = 1000.000 (NPV = 0 at i = 23.375193 %)", kind="hand"),
        Golden({"cash_flows": ["-100 USD", "230 USD", "-132 USD"]},
               {"irr": 10.0, "all_rates": [10.0, 20.0], "sign_changes": 2}, rel_tol=1e-7,
               source="hand: with x = 1/(1+i): 132x^2 - 230x + 100 = 0 -> x = (230 +/- 10)/264 = 0.909091 or "
                      "0.833333 -> i = 10 % and 20 %", kind="hand"),
        Golden({"cash_flows": ["100 USD", "50 USD"]}, raises="RangeError",
               source="no sign change -> no IRR -> refused", kind="hand"),
    ],
)
def irr_cash_flows(cash_flows):
    roots = _irr_all(cash_flows)
    nonneg = [r for r in roots if r >= 0]
    best = nonneg[0] if nonneg else min(roots, key=abs)
    warn = []
    if len(roots) > 1:
        warn.append("several IRRs exist (non-conventional cash flows): " + ", ".join(f"{100 * r:.6g} %" for r in roots)
                    + "; use NPV at your MARR or the MIRR (eng_economics.mirr_cash_flows) to decide")
    return {"irr": H.pct(best), "all_rates": [H.pct(r) for r in roots], "sign_changes": H.sign_changes(cash_flows),
            "_warnings": warn}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="mirr_cash_flows",
    title="Modified internal rate of return (MIRR) with finance and reinvestment rates",
    description="MIRR: negative cash flows are discounted to time 0 at the finance rate, positive cash flows are "
                "compounded to period N at the reinvestment rate, and the single rate linking the two is "
                "returned. Always unique, so it resolves multiple-IRR series.",
    inputs=[_flows(),
            H.rate_input("finance_rate", "rate paid on money borrowed / used to discount negative flows",
                         soft_max=0.5),
            H.rate_input("reinvestment_rate", "rate earned on positive flows when reinvested (often the MARR)",
                         soft_max=0.5)],
    outputs=[Output("mirr", "%", "modified internal rate of return per period"),
             Output("pv_negative", "USD", "present value of the negative flows at the finance rate (positive)"),
             Output("fv_positive", "USD", "future value at period N of the positive flows at the reinvestment "
                                          "rate")],
    formula=[("PV_neg = sum_{CF_t<0} |CF_t| / (1+i_f)^t ; FV_pos = sum_{CF_t>0} CF_t (1+i_r)^(N-t)", BT_MIRR),
             ("MIRR = (FV_pos / PV_neg)^(1/N) - 1", BT_MIRR)],
    assumptions=["end-of-period cash flows", "N = number of periods after time 0"],
    citations=[BT_MIRR],
    confidence="high",
    tags=["mirr", "modified irr", "modified rate of return", "reinvestment rate", "multiple irr"],
    golden=[
        Golden({"cash_flows": ["-1000 USD", "500 USD", "500 USD", "500 USD"], "finance_rate": "10 %",
                "reinvestment_rate": "10 %"}, {"mirr": 18.285815, "fv_positive": 1655.0, "pv_negative": 1000.0},
               rel_tol=1e-7,
               source="hand: FV_pos = 500*(1.21 + 1.1 + 1) = 1655; MIRR = (1655/1000)^(1/3) - 1 = 0.18285815",
               kind="hand"),
        Golden({"cash_flows": ["-1000 USD", "-500 USD", "800 USD", "900 USD"], "finance_rate": "8 %",
                "reinvestment_rate": "12 %"}, {"mirr": 7.0757192, "pv_negative": 1462.962963, "fv_positive": 1796.0},
               rel_tol=1e-7,
               source="hand: PV_neg = 1000 + 500/1.08 = 1462.962963; FV_pos = 800*1.12 + 900 = 1796; MIRR = "
                      "(1796/1462.962963)^(1/3) - 1 = 0.070757192", kind="hand"),
    ],
)
def mirr_cash_flows(cash_flows, finance_rate, reinvestment_rate):
    n = len(cash_flows) - 1
    pv_neg = -sum(cf * H.pf(finance_rate, t) for t, cf in enumerate(cash_flows) if cf < 0)
    fv_pos = sum(cf * H.fp(reinvestment_rate, n - t) for t, cf in enumerate(cash_flows) if cf > 0)
    if pv_neg <= 0 or fv_pos <= 0:
        raise RangeError("MIRR needs at least one negative and one positive cash flow", field="cash_flows",
                         fix="include the investment (negative) and the returns (positive)")
    return {"mirr": H.pct((fv_pos / pv_neg) ** (1.0 / n) - 1.0), "pv_negative": pv_neg, "fv_positive": fv_pos}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="incremental_irr",
    title="Incremental IRR between two alternatives (is the extra investment worth it?)",
    description="For two mutually exclusive alternatives with equal-length cash-flow lists, forms the "
                "incremental series (B - A, where B costs more up front), finds its IRR and its NPV at the MARR, "
                "and picks the alternative: the extra investment is justified if incremental IRR >= MARR.",
    inputs=[_flows("cash_flows_a", "cash flows of the LOWER-first-cost alternative A, from time 0"),
            _flows("cash_flows_b", "cash flows of the HIGHER-first-cost alternative B, from time 0"),
            H.rate_input("marr", "minimum attractive rate of return per period", soft_max=0.5,
                         aliases=("rate",))],
    outputs=[Output("incremental_irr", "%", "IRR of the incremental cash flows B - A"),
             Output("incremental_npv", "USD", "NPV of B - A at the MARR"),
             Output("incremental_flows", "USD", "the incremental series B - A", many=True),
             Output("choice", "text", "which alternative to select")],
    formula=[("dCF_t = CF_B,t - CF_A,t", BT_INCR), ("0 = sum dCF_t / (1 + di*)^t", BT_IRR),
             ("select B if di* >= MARR (equivalently dNPV(MARR) >= 0), else A", BT_INCR)],
    assumptions=["equal lives (equal-length lists; for unequal lives use the LCM of lives or annual worth)",
                 "A alone is acceptable (do-nothing has been ruled out)"],
    citations=[BT_INCR, BT_IRR],
    constraints=[Constraint("len(cash_flows_a) == len(cash_flows_b)",
                            lambda v: len(v["cash_flows_a"]) == len(v["cash_flows_b"]),
                            fix="give both alternatives over the same number of periods")],
    confidence="high",
    tags=["incremental irr", "incremental analysis", "mutually exclusive", "compare alternatives",
          "rate of return on extra investment"],
    golden=[
        Golden({"cash_flows_a": ["-1000 USD", "400 USD", "400 USD", "400 USD"],
                "cash_flows_b": ["-1500 USD", "600 USD", "600 USD", "600 USD"], "marr": "8 %"},
               {"incremental_irr": 9.7010257, "incremental_npv": 15.419397,
                "incremental_flows": [-500.0, 200.0, 200.0, 200.0], "choice": "B (extra investment earns >= MARR)"},
               rel_tol=1e-7,
               source="hand: dCF = [-500, 200, 200, 200]; (P/A,i,3) = 2.5 at i = 9.7010257 % (check: 200/1.097010 + "
                      "200/1.097010^2 + 200/1.097010^3 = 500.00); dNPV(8 %) = -500 + 200*2.5770970 = 15.4194",
               kind="hand"),
        Golden({"cash_flows_a": ["-100 USD", "120 USD"], "cash_flows_b": ["-200 USD", "230 USD"], "marr": "12 %"},
               {"incremental_irr": 10.0, "incremental_npv": -1.7857143,
                "choice": "A (extra investment earns < MARR)"}, rel_tol=1e-7,
               source="hand: dCF = [-100, 110] -> di* = 10 %; dNPV(12 %) = -100 + 110/1.12 = -1.7857", kind="hand"),
    ],
)
def incremental_irr(cash_flows_a, cash_flows_b, marr):
    d = [b - a for a, b in zip(cash_flows_a, cash_flows_b)]
    roots = _irr_all(d)
    nonneg = [r for r in roots if r >= 0]
    r = nonneg[0] if nonneg else min(roots, key=abs)
    dnpv = H.npv(marr, d)
    warn = []
    if len(roots) > 1:
        warn.append("the incremental series has several IRRs (" + ", ".join(f"{100 * x:.6g} %" for x in roots)
                    + "); decide with the incremental NPV at the MARR")
    choice = "B (extra investment earns >= MARR)" if dnpv >= 0 else "A (extra investment earns < MARR)"
    return {"incremental_irr": H.pct(r), "incremental_npv": dnpv, "incremental_flows": d, "choice": choice,
            "_warnings": warn}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="payback_period",
    title="Payback period (simple or discounted) from a cash-flow list",
    description="Time until the cumulative (optionally discounted) cash flow turns non-negative. Index 0 is the "
                "investment; cash flow within a period is assumed uniform, so the payback is interpolated.",
    inputs=[_flows(),
            H.rate_input("rate", "discount rate per period for discounted payback", soft_max=0.5, default=0,
                         default_note="0 % = simple (undiscounted) payback")],
    outputs=[Output("payback", "1", "payback period in periods (interpolated within the period)"),
             Output("payback_whole_periods", "1", "first whole period at whose end the cumulative cash flow is "
                                                  ">= 0", integer=True),
             Output("cumulative", "USD", "cumulative (discounted) cash flow at the end of each period", many=True)],
    formula=[("0 = sum_{t=0..n_p} CF_t / (1+i)^t  (i = 0: simple payback)", BT_PAYBACK),
             "n_p = (k-1) + |cum_(k-1)| / PV(CF_k), k = first period with cum_k >= 0"],
    assumptions=["cash flow spread uniformly within each period (for the interpolation)",
                 "payback ignores cash flows after the payback point - use NPV/IRR for the decision"],
    citations=[BT_PAYBACK],
    confidence="high",
    tags=["payback", "payback period", "discounted payback", "breakeven time", "years to pay back"],
    golden=[
        Golden({"cash_flows": ["-1000 USD", "300 USD", "300 USD", "300 USD", "300 USD"]},
               {"payback": 3.3333333, "payback_whole_periods": 4,
                "cumulative": [-1000.0, -700.0, -400.0, -100.0, 200.0]}, rel_tol=1e-7,
               source="hand: cumulative -1000, -700, -400, -100, +200; n_p = 3 + 100/300 = 3.3333", kind="hand"),
        Golden({"cash_flows": ["-1000 USD", "300 USD", "300 USD", "300 USD", "300 USD", "300 USD"],
                "rate": "10 %"}, {"payback": 4.2632667, "payback_whole_periods": 5}, rel_tol=1e-6,
               source="hand: PVs 272.727, 247.934, 225.394, 204.904, 186.276; cumulative after 4 = -49.040; "
                      "n_p = 4 + 49.040/186.276 = 4.26327", kind="hand"),
        Golden({"cash_flows": ["-1000 USD", "300 USD", "300 USD", "300 USD", "300 USD"], "rate": "10 %"},
               raises="RangeError", source="discounted cumulative is still -49.04 after 4 periods -> no payback "
                                           "within the horizon -> refused with the deficit", kind="hand"),
    ],
)
def payback_period(cash_flows, rate):
    cum, c = [], 0.0
    for t, cf in enumerate(cash_flows):
        c += cf * H.pf(rate, t)
        cum.append(c)
    if cum[0] >= 0:
        raise RangeError("the time-0 cash flow is not an investment (it is >= 0), so payback is undefined",
                         field="cash_flows", fix="put the investment first as a negative amount")
    for k in range(1, len(cum)):
        if cum[k] >= 0:
            pv_k = cum[k] - cum[k - 1]
            return {"payback": (k - 1) + (-cum[k - 1]) / pv_k, "payback_whole_periods": k, "cumulative": cum}
    raise RangeError(f"the cumulative cash flow is still {cum[-1]:.2f} USD after {len(cum) - 1} periods: the "
                     "investment does not pay back within the given horizon", field="cash_flows",
                     fix="extend the cash-flow list if later periods exist; otherwise the answer is 'no payback'")


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="capital_recovery_annual_cost",
    title="Capital recovery and equivalent annual cost of owning an asset (first cost, salvage, life)",
    description="Capital recovery CR = P (A/P,i,n) - S (A/F,i,n): the equivalent annual cost of buying an asset "
                "for P and selling it for S after n years at interest i. Adding the annual operating cost gives "
                "the total equivalent annual cost (e.g. of a 3D printer, CNC or car).",
    inputs=[Input("first_cost", "USD", "purchase price / first cost P", gt=0, aliases=("p", "price")),
            Input("salvage_value", "USD", "resale / salvage value S at the end of the life", min=0, default="0 USD",
                  default_note="no resale value", aliases=("salvage", "s")),
            H.rate_input("rate", "interest rate / MARR per year", soft_max=0.5, aliases=("i", "marr")),
            Input("life", "1", "life n in years (periods)", integer=True, min=1, max=200, aliases=("n", "years")),
            Input("annual_operating_cost", "USD", "operating and maintenance cost per year (AOC)", min=0,
                  default="0 USD", default_note="capital recovery only", aliases=("aoc",))],
    outputs=[Output("capital_recovery", "USD", "capital recovery cost per year"),
             Output("equivalent_annual_cost", "USD", "capital recovery + annual operating cost"),
             Output("monthly_equivalent", "USD", "equivalent annual cost / 12 (for budgeting; not discounted "
                                                 "monthly)")],
    formula=[("CR = P (A/P,i,n) - S (A/F,i,n) = (P - S)(A/P,i,n) + S i", BT_CR), "EAC = CR + AOC"],
    assumptions=["end-of-year cash flows", "constant AOC each year", "salvage received at the end of year n"],
    citations=[BT_CR],
    constraints=[Constraint("salvage_value <= first_cost", lambda v: v["salvage_value"] <= v["first_cost"],
                            fix="the salvage value cannot exceed the first cost here")],
    confidence="high",
    tags=["capital recovery", "equivalent annual cost", "annual worth", "cost of ownership", "eac",
          "depreciation cost", "machine hour rate"],
    golden=[
        Golden({"first_cost": "10000 USD", "salvage_value": "2000 USD", "rate": "10 %", "life": 5},
               {"capital_recovery": 2310.379846}, rel_tol=1e-8,
               source="hand: CR = (10000 - 2000)*(A/P,10%,5) + 2000*0.10 = 8000*0.26379748 + 200 = 2310.3798",
               kind="hand"),
        Golden({"first_cost": "1200 USD", "rate": "0 %", "life": 4, "annual_operating_cost": "100 USD"},
               {"capital_recovery": 300.0, "equivalent_annual_cost": 400.0, "monthly_equivalent": 33.333333},
               rel_tol=1e-8, source="hand: i = 0: CR = 1200/4 = 300; EAC = 300 + 100 = 400; /12 = 33.3333",
               kind="hand"),
    ],
)
def capital_recovery_annual_cost(first_cost, salvage_value, rate, life, annual_operating_cost):
    cr = first_cost * H.ap(rate, life) - salvage_value * H.af(rate, life)
    eac = cr + annual_operating_cost
    return {"capital_recovery": cr, "equivalent_annual_cost": eac, "monthly_equivalent": eac / 12.0}


# ------------------------------------------------------------------------------------------------------------
def _same_len(*names):
    def check(v):
        lens = {len(v[n]) for n in names if v.get(n) is not None}
        return len(lens) <= 1
    return Constraint("all alternative lists have the same length", check,
                      fix="give one entry per alternative in every list (same order)")


@calculator(
    id="annual_worth_comparison",
    title="Compare alternatives (different lives) by annual worth / equivalent annual cost",
    description="For several mutually exclusive alternatives given as lists (one entry per alternative): first "
                "cost, annual operating cost, salvage value, life and optional annual benefit. Computes each "
                "alternative's annual worth AW = benefit - CR - AOC over its own life and selects the best.",
    inputs=[Input("first_costs", "USD", "first cost of each alternative", many=True, min_items=2, max_items=50),
            Input("annual_costs", "USD", "annual operating cost of each alternative", many=True, min_items=2,
                  max_items=50),
            Input("lives", "1", "life in years of each alternative", integer=True, min=1, max=200, many=True,
                  min_items=2, max_items=50),
            H.rate_input("rate", "MARR per year", soft_max=0.5, aliases=("i", "marr")),
            Input("salvage_values", "USD", "salvage value of each alternative (omit = all zero)", many=True,
                  optional=True, min=0, min_items=2, max_items=50),
            Input("annual_benefits", "USD", "annual revenue/benefit of each alternative (omit = cost-only "
                                            "comparison)", many=True, optional=True, min_items=2, max_items=50),
            Input("names", "text", "names of the alternatives (optional)", many=True, optional=True, min_items=2,
                  max_items=50)],
    outputs=[Output("annual_worth", "USD", "AW of each alternative (negative = net cost)", many=True),
             Output("equivalent_annual_cost", "USD", "CR + AOC of each alternative", many=True),
             Output("best", "text", "alternative with the highest annual worth"),
             Output("best_index", "1", "1-based position of the best alternative", integer=True)],
    formula=[("AW_j = B_j - [P_j (A/P,i,n_j) - S_j (A/F,i,n_j)] - AOC_j", BT_AW),
             ("select the largest AW (least equivalent annual cost)", BT_AW)],
    assumptions=["each alternative can be repeated with identical cash flows (repeatability), so AW over one "
                 "life equals AW over the LCM of lives", "end-of-year cash flows; constant AOC and benefits"],
    citations=[BT_AW, BT_CR],
    constraints=[_same_len("first_costs", "annual_costs", "lives", "salvage_values", "annual_benefits", "names")],
    confidence="high",
    tags=["annual worth", "compare alternatives", "equivalent annual cost", "different lives", "which to buy",
          "machine selection", "lcm"],
    golden=[
        Golden({"first_costs": ["10000 USD", "15000 USD"], "annual_costs": ["2000 USD", "1200 USD"],
                "lives": [5, 8], "salvage_values": ["1000 USD", "3000 USD"], "rate": "10 %",
                "names": ["printer A", "printer B"]},
               {"annual_worth": [-4474.177327, -3749.328211], "best": "printer B", "best_index": 2}, rel_tol=1e-8,
               source="hand: A: 10000*0.26379748 - 1000*0.16379748 + 2000 = 4474.1773; B: 15000*0.18744402 - "
                      "3000*0.08744402 + 1200 = 3749.3282 -> B has the lower cost", kind="hand"),
        Golden({"first_costs": ["20000 USD", "30000 USD"], "annual_costs": ["1500 USD", "2500 USD"],
                "lives": [4, 6], "salvage_values": ["0 USD", "5000 USD"], "annual_benefits": ["6000 USD", "9000 USD"],
                "rate": "8 %"},
               {"annual_worth": [-1538.416089, 692.115344], "best": "alternative 2", "best_index": 2}, rel_tol=1e-8,
               source="hand: AW1 = 6000 - 20000*(A/P,8%,4) - 1500 = 6000 - 6038.4161 - 1500 = -1538.4161; AW2 = "
                      "9000 - 30000*(A/P,8%,6) + 5000*(A/F,8%,6) - 2500 = 9000 - 6489.4618 + 681.5771 - 2500 = "
                      "692.1153", kind="hand"),
    ],
)
def annual_worth_comparison(first_costs, annual_costs, lives, rate, salvage_values, annual_benefits, names):
    k = len(first_costs)
    sv = salvage_values or [0.0] * k
    bens = annual_benefits or [0.0] * k
    nm = names or [f"alternative {j + 1}" for j in range(k)]
    eac = [p * H.ap(rate, n) - s * H.af(rate, n) + c for p, c, n, s in zip(first_costs, annual_costs, lives, sv)]
    aw = [b - e for b, e in zip(bens, eac)]
    j = max(range(k), key=lambda x: aw[x])
    warn = []
    if annual_benefits is not None and aw[j] < 0:
        warn.append("even the best alternative has a negative annual worth: doing nothing may be better")
    return {"annual_worth": aw, "equivalent_annual_cost": eac, "best": nm[j], "best_index": j + 1,
            "_warnings": warn}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="economic_service_life",
    title="Economic service life: when to replace an asset (minimum equivalent annual cost)",
    description="For an asset bought for P with a market value MV_k at the end of each year k and operating cost "
                "AOC_j in year j, computes the total equivalent annual cost of keeping it k years (capital "
                "recovery + equivalent AOC) for every k, and the retention period with the lowest cost.",
    inputs=[Input("first_cost", "USD", "purchase price P", gt=0, aliases=("p",)),
            Input("market_values", "USD", "market (resale) value at the end of years 1, 2, ..., N", many=True,
                  min=0, min_items=1, max_items=100),
            Input("operating_costs", "USD", "operating cost in years 1, 2, ..., N", many=True, min=0, min_items=1,
                  max_items=100),
            H.rate_input("rate", "interest rate / MARR per year", soft_max=0.5, aliases=("i", "marr"))],
    outputs=[Output("total_annual_cost", "USD", "equivalent annual cost of keeping the asset k = 1..N years",
                    many=True),
             Output("capital_recovery", "USD", "capital recovery part for each k", many=True),
             Output("operating_annual_cost", "USD", "equivalent annual operating cost for each k", many=True),
             Output("economic_service_life", "1", "k (years) with the minimum total annual cost", integer=True),
             Output("minimum_annual_cost", "USD", "the minimum total equivalent annual cost")],
    formula=[("CR_k = P (A/P,i,k) - MV_k (A/F,i,k)", BT_ESL),
             ("AOC_eq,k = [sum_{j=1..k} AOC_j (P/F,i,j)] (A/P,i,k)", BT_ESL),
             ("Total AW_k = CR_k + AOC_eq,k ; ESL = argmin_k", BT_ESL)],
    assumptions=["end-of-year cash flows", "the asset can be sold at MV_k at the end of year k",
                 "the replacement repeats the same cost pattern"],
    citations=[BT_ESL],
    constraints=[Constraint("len(market_values) == len(operating_costs)",
                            lambda v: len(v["market_values"]) == len(v["operating_costs"]),
                            fix="give one market value and one operating cost per year")],
    confidence="high",
    tags=["economic service life", "replacement", "when to replace", "keep or replace", "minimum cost life",
          "car replacement", "equipment replacement"],
    golden=[
        Golden({"first_cost": "20000 USD", "market_values": ["15000 USD", "11250 USD", "8500 USD", "6500 USD",
                                                             "4750 USD"],
                "operating_costs": ["2500 USD", "2700 USD", "3000 USD", "4500 USD", "7500 USD"], "rate": "10 %"},
               {"total_annual_cost": [9500.0, 8761.904762, 8191.842900, 8010.450334, 8319.953809],
                "economic_service_life": 4, "minimum_annual_cost": 8010.450334}, rel_tol=1e-8,
               source="hand: k=1: 20000*1.1 - 15000 + 2500 = 9500; k=2: (20000*1.21 - 11250 + 2500*1.1 + 2700)/2.1 "
                      "= 18400/2.1 = 8761.9048; k=3..5 by the same future-worth balance: 8191.8429, 8010.4503, "
                      "8319.9538 -> ESL = 4 years", kind="hand"),
        Golden({"first_cost": "1000 USD", "market_values": ["800 USD", "500 USD"],
                "operating_costs": ["100 USD", "300 USD"], "rate": "10 %"},
               {"total_annual_cost": [400.0, 533.333333], "economic_service_life": 1}, rel_tol=1e-8,
               source="hand: k=1: 1000*1.1 - 800 + 100 = 400; k=2: (1000*1.21 - 500 + 100*1.1 + 300)/2.1 = 1120/2.1 "
                      "= 533.3333", kind="hand"),
    ],
)
def economic_service_life(first_cost, market_values, operating_costs, rate):
    cr, aoc, tot = [], [], []
    pw_aoc = 0.0
    for k in range(1, len(market_values) + 1):
        pw_aoc += operating_costs[k - 1] * H.pf(rate, k)
        c = first_cost * H.ap(rate, k) - market_values[k - 1] * H.af(rate, k)
        a = pw_aoc * H.ap(rate, k)
        cr.append(c)
        aoc.append(a)
        tot.append(c + a)
    j = min(range(len(tot)), key=lambda x: tot[x])
    warn = []
    if j == len(tot) - 1 and len(tot) > 1:
        warn.append("the minimum is at the last year given: the economic life may be longer than the data")
    return {"total_annual_cost": tot, "capital_recovery": cr, "operating_annual_cost": aoc,
            "economic_service_life": j + 1, "minimum_annual_cost": tot[j], "_warnings": warn}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="benefit_cost_ratio",
    title="Benefit/cost ratio (conventional and modified B/C) of a project",
    description="Conventional B/C = (B - D)/(I + M&O) and modified B/C = (B - D - M&O)/I, where all amounts are "
                "equivalent values on the same basis (all PW or all AW at the same rate). A project is "
                "justified if B/C >= 1.",
    inputs=[Input("benefits", "USD", "equivalent benefits B (PW or AW)", min=0),
            Input("initial_cost", "USD", "equivalent initial investment I (same basis)", gt=0,
                  aliases=("investment", "costs")),
            Input("disbenefits", "USD", "equivalent disbenefits D (same basis)", min=0, default="0 USD",
                  default_note="no disbenefits"),
            Input("om_costs", "USD", "equivalent operating and maintenance costs M&O (same basis)", min=0,
                  default="0 USD", default_note="no M&O costs")],
    outputs=[Output("conventional_bc", "1", "(B - D) / (I + M&O)"),
             Output("modified_bc", "1", "(B - D - M&O) / I"),
             Output("net_benefit", "USD", "B - D - I - M&O"),
             Output("justified", "bool", "true if B/C >= 1")],
    formula=[("B/C = (B - D) / (I + M&O)", BT_BC), ("modified B/C = (B - D - M&O) / I", BT_BC)],
    assumptions=["all amounts converted to the same equivalence basis (PW, AW or FW) at the same rate"],
    citations=[BT_BC],
    confidence="high",
    tags=["benefit cost ratio", "b/c", "public project", "cost benefit analysis"],
    golden=[
        Golden({"benefits": "500000 USD", "disbenefits": "50000 USD", "initial_cost": "300000 USD",
                "om_costs": "50000 USD"},
               {"conventional_bc": 1.2857143, "modified_bc": 1.3333333, "net_benefit": 100000.0, "justified": True},
               rel_tol=1e-7,
               source="hand: (500000 - 50000)/(300000 + 50000) = 1.285714; (500000 - 50000 - 50000)/300000 = "
                      "1.333333; net = 500000 - 50000 - 300000 - 50000 = 100000", kind="hand"),
        Golden({"benefits": "100 USD", "initial_cost": "120 USD"},
               {"conventional_bc": 0.8333333, "justified": False}, rel_tol=1e-7,
               source="hand: 100/120 = 0.833333 < 1 -> not justified", kind="hand"),
    ],
)
def benefit_cost_ratio(benefits, initial_cost, disbenefits, om_costs):
    conv = (benefits - disbenefits) / (initial_cost + om_costs)
    return {"conventional_bc": conv, "modified_bc": (benefits - disbenefits - om_costs) / initial_cost,
            "net_benefit": benefits - disbenefits - initial_cost - om_costs, "justified": conv >= 1.0}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="bond_price_yield",
    title="Bond price from yield, or yield to maturity from price (coupon bond)",
    description="Price of a coupon bond = PW of the coupons plus PW of the face value at the market yield per "
                "coupon period; or the yield to maturity (nominal annual, e.g. bond-equivalent yield for "
                "semiannual coupons) that equates the price. Give exactly one of price or market_yield.",
    inputs=[Input("face_value", "USD", "face (par) value paid at maturity", gt=0, aliases=("par",)),
            H.rate_input("coupon_rate", "annual coupon rate on the face value", soft_max=0.3),
            Input("coupons_per_year", "1", "coupon payments per year", integer=True, min=1, max=12, default=2,
                  default_note="semiannual coupons (usual for US bonds)"),
            Input("years_to_maturity", "yr", "time to maturity", gt=0, max="100 yr", aliases=("years", "maturity")),
            Input("price", "USD", "bond price (to solve the yield)", optional=True, gt=0),
            H.rate_input("market_yield", "nominal annual market yield / yield to maturity (to solve the price)",
                         optional=True, soft_max=0.3, aliases=("ytm", "yield"))],
    outputs=[Output("price", "USD", "bond price"),
             Output("market_yield", "%", "nominal annual yield to maturity (coupon-period rate x coupons/yr)"),
             Output("coupon_payment", "USD", "coupon per period = face x coupon rate / coupons per year"),
             Output("current_yield", "%", "annual coupons / price")],
    formula=[("price = I (P/A, y/m, n m) + V (P/F, y/m, n m) ; I = V b / m", BT_BOND),
             ("yield: root of the same equation in y", BT_FIND_IN)],
    assumptions=["price on a coupon date (no accrued interest)", "all coupons paid; bond held to maturity",
                 "yield quoted as nominal annual = rate per coupon period x coupons per year"],
    citations=[BT_BOND],
    constraints=[Constraint.exactly(1, ["price", "market_yield"])],
    confidence="high",
    tags=["bond", "bond price", "yield to maturity", "ytm", "coupon", "current yield", "fixed income"],
    golden=[
        Golden({"face_value": "1000 USD", "coupon_rate": "6 %", "years_to_maturity": "10 yr", "market_yield": "8 %"},
               {"price": 864.0967366, "coupon_payment": 30.0, "current_yield": 6.9436670}, rel_tol=1e-8,
               source="hand: 30*(P/A,4%,20) + 1000*(P/F,4%,20) = 30*13.5903263 + 1000*0.4563869 = 407.7098 + "
                      "456.3869 = 864.0967; current yield = 60/864.0967 = 6.94367 %", kind="hand"),
        Golden({"face_value": "1000 USD", "coupon_rate": "5 %", "coupons_per_year": 1, "years_to_maturity": "5 yr",
                "market_yield": "6 %"}, {"price": 957.8763621}, rel_tol=1e-8,
               source="hand: 50*(P/A,6%,5) + 1000/1.06^5 = 50*4.2123638 + 747.2582 = 957.8764", kind="hand"),
        Golden({"face_value": "1000 USD", "coupon_rate": "6 %", "years_to_maturity": "10 yr",
                "price": "864.0967366 USD"},
               {"market_yield": 8.0}, rel_tol=1e-7,
               source="hand: inverse of the first golden: price 864.0967 = 30*(P/A,4%,20) + 1000*(P/F,4%,20) -> "
                      "yield = 2*4 % = 8 %", kind="hand"),
        Golden({"face_value": "1000 USD", "coupon_rate": "7 %", "years_to_maturity": "3 yr", "market_yield": "7 %"},
               {"price": 1000.0}, rel_tol=1e-10, source="hand: yield = coupon rate -> price = par = 1000",
               kind="hand"),
    ],
)
def bond_price_yield(face_value, coupon_rate, coupons_per_year, years_to_maturity, price, market_yield):
    m = coupons_per_year
    n = H.whole_periods(years_to_maturity, m, "years_to_maturity")
    c = face_value * coupon_rate / m

    def price_at(y):
        i = y / m
        return c * H.pa(i, n) + face_value * H.pf(i, n)

    if price is None:
        price = price_at(market_yield)
    else:
        if price >= c * n + face_value:
            raise RangeError(f"price {price:.2f} USD is at or above the undiscounted sum of all payments "
                             f"({c * n + face_value:.2f} USD), so the yield would be <= 0", field="price",
                             fix="check the price")
        if price_at(10.0 * m) > price:
            raise RangeError(f"price {price:.2f} USD implies a yield above 1000 % per year", field="price",
                             fix="check the price, face value and coupon")
        market_yield = H.bisect(lambda y: price_at(y) - price, 0.0, 10.0 * m)
    return {"price": price, "market_yield": H.pct(market_yield), "coupon_payment": c,
            "current_yield": H.pct(c * m / price)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="wacc",
    title="Weighted average cost of capital (WACC) with after-tax cost of debt",
    description="WACC = E/(D+E) * cost of equity + D/(D+E) * cost of debt * (1 - tax rate). Used as a floor for "
                "the MARR.",
    inputs=[Input("equity_value", "USD", "equity financing amount E", min=0),
            Input("debt_value", "USD", "debt financing amount D", min=0),
            H.rate_input("cost_of_equity", "required return on equity", soft_max=0.4),
            H.rate_input("cost_of_debt", "before-tax interest rate on debt", soft_max=0.4),
            H.rate_input("tax_rate", "effective income tax rate (interest is tax deductible)", soft_max=None,
                         default=0, default_note="0 % = before-tax WACC")],
    outputs=[Output("wacc", "%", "weighted average cost of capital"),
             Output("equity_fraction", "%", "E/(D+E)"), Output("debt_fraction", "%", "D/(D+E)"),
             Output("after_tax_cost_of_debt", "%", "cost of debt x (1 - tax rate)")],
    formula=[("WACC = (E/(D+E)) r_E + (D/(D+E)) r_D (1 - T_e)", BT_WACC)],
    assumptions=["market (or book) values of debt and equity as given", "interest fully tax deductible"],
    citations=[BT_WACC],
    constraints=[Constraint("equity_value + debt_value > 0", lambda v: v["equity_value"] + v["debt_value"] > 0,
                            fix="give a non-zero amount of equity or debt")],
    confidence="high",
    tags=["wacc", "cost of capital", "marr", "debt equity mix", "hurdle rate"],
    golden=[
        Golden({"equity_value": "600000 USD", "debt_value": "400000 USD", "cost_of_equity": "12 %",
                "cost_of_debt": "8 %", "tax_rate": "25 %"},
               {"wacc": 9.6, "equity_fraction": 60.0, "after_tax_cost_of_debt": 6.0}, rel_tol=1e-10,
               source="hand: 0.6*12 + 0.4*8*(1 - 0.25) = 7.2 + 2.4 = 9.6 %", kind="hand"),
        Golden({"equity_value": "500 USD", "debt_value": "500 USD", "cost_of_equity": "10 %", "cost_of_debt": "6 %"},
               {"wacc": 8.0}, rel_tol=1e-10, source="hand: 0.5*10 + 0.5*6 = 8 %", kind="hand"),
    ],
)
def wacc(equity_value, debt_value, cost_of_equity, cost_of_debt, tax_rate):
    v = equity_value + debt_value
    we, wd = equity_value / v, debt_value / v
    rd = cost_of_debt * (1.0 - tax_rate)
    return {"wacc": H.pct(we * cost_of_equity + wd * rd), "equity_fraction": H.pct(we), "debt_fraction": H.pct(wd),
            "after_tax_cost_of_debt": H.pct(rd)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="roi_cagr",
    title="Return on investment (ROI) and compound annual growth rate (CAGR)",
    description="Total return (final value + income - investment)/investment, and the equivalent compound "
                "annual growth rate over the holding period: CAGR = ((final + income)/investment)^(1/t) - 1.",
    inputs=[Input("initial_investment", "USD", "amount invested at the start", gt=0, aliases=("cost",)),
            Input("final_value", "USD", "value at the end (sale price, account value)", min=0),
            Input("years", "yr", "holding period", gt=0, max="200 yr", default="1 yr",
                  default_note="1 year: the annualized return equals the total return", aliases=("time",)),
            Input("income", "USD", "other cash received during the holding period (dividends, rent), assumed at "
                                   "the end", default="0 USD", default_note="no interim income")],
    outputs=[Output("total_return", "%", "ROI = (final + income - investment)/investment"),
             Output("gain", "USD", "final + income - investment"),
             Output("cagr", "%", "compound annual growth rate")],
    formula=[("ROI = (F + I - P) / P", BT_ROR), ("CAGR = ((F + I)/P)^(1/t) - 1", BT_FIND_IN)],
    assumptions=["income treated as received at the end of the holding period", "no taxes or fees unless "
                                                                                 "included in the values"],
    citations=[BT_ROR, BT_FIND_IN],
    confidence="high",
    tags=["roi", "return on investment", "cagr", "annualized return", "growth rate", "investment return"],
    golden=[
        Golden({"initial_investment": "1000 USD", "final_value": "1500 USD", "years": "5 yr"},
               {"total_return": 50.0, "gain": 500.0, "cagr": 8.4471771}, rel_tol=1e-7,
               source="hand: (1500 - 1000)/1000 = 50 %; 1.5^(1/5) - 1 = 0.084471771", kind="hand"),
        Golden({"initial_investment": "2000 USD", "final_value": "1800 USD", "years": "2 yr"},
               {"total_return": -10.0, "cagr": -5.1316702}, rel_tol=1e-7,
               source="hand: (1800 - 2000)/2000 = -10 %; 0.9^(1/2) - 1 = -0.051316702", kind="hand"),
    ],
)
def roi_cagr(initial_investment, final_value, years, income):
    end = final_value + income
    if end <= 0:
        raise RangeError("final value plus income is zero: the CAGR is -100 %", field="final_value",
                         fix="the investment was lost entirely; total return is -100 %")
    return {"total_return": H.pct((end - initial_investment) / initial_investment), "gain": end - initial_investment,
            "cagr": H.pct((end / initial_investment) ** (1.0 / years) - 1.0)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="npv_profile",
    title="NPV profile: net present value at several discount rates (rate sensitivity)",
    description="NPV of one cash-flow list evaluated at each rate of a list (the NPV-vs-rate curve). Shows how "
                "sensitive the decision is to the MARR; NPV crosses zero at the IRR.",
    inputs=[_flows(),
            Input("rates", "1", "discount rates to evaluate, e.g. ['0 %', '5 %', '10 %']", many=True, min=0, max=1,
                  min_items=1, max_items=200, range_note="rates are fractions: '6.5 %' = 0.065")],
    outputs=[Output("npv", "USD", "NPV at each rate", many=True),
             Output("rates_percent", "%", "the rates, as percent", many=True)],
    formula=[("NPV(i_k) = sum_t CF_t / (1 + i_k)^t for each rate i_k", BT_SENS), ("NPV definition", BT_PW)],
    assumptions=["end-of-period cash flows", "each rate applied to every period"],
    citations=[BT_SENS, BT_PW],
    confidence="high",
    tags=["npv profile", "sensitivity analysis", "npv vs rate", "what if interest rate", "discount rate sensitivity"],
    golden=[
        Golden({"cash_flows": ["-1000 USD", "500 USD", "500 USD", "500 USD"], "rates": ["0 %", "10 %", "20 %"]},
               {"npv": [500.0, 243.425995, 53.240741], "rates_percent": [0.0, 10.0, 20.0]}, rel_tol=1e-8,
               abs_tol=1e-12,
               source="hand: 0 %: -1000 + 1500 = 500; 10 %: 243.4260 (see npv_cash_flows); 20 %: 416.6667 + 347.2222 + "
                      "289.3519 - 1000 = 53.2407", kind="hand"),
        Golden({"cash_flows": ["-100 USD", "110 USD"], "rates": ["10 %"]}, {"npv": [0.0]}, abs_tol=1e-12,
               source="hand: -100 + 110/1.1 = 0 (the rate equals the IRR)", kind="hand"),
    ],
)
def npv_profile(cash_flows, rates):
    return {"npv": [H.npv(r, cash_flows) for r in rates], "rates_percent": [H.pct(r) for r in rates]}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="expected_value_risk",
    title="Expected value and standard deviation of uncertain outcomes (decision under risk)",
    description="For a discrete set of possible outcomes (e.g. NPVs or profits of a project under different "
                "scenarios) with probabilities that sum to 1: expected value E = sum p x, standard deviation and "
                "the probability of a loss.",
    inputs=[Input("outcomes", "USD", "possible outcome values (e.g. NPV in each scenario)", many=True, min_items=2,
                  max_items=1000),
            Input("probabilities", "1", "probability of each outcome (fractions or '30 %'); must sum to 1", many=True,
                  min=0, max=1, min_items=2, max_items=1000)],
    outputs=[Output("expected_value", "USD", "E(X) = sum p_i x_i"),
             Output("standard_deviation", "USD", "sqrt(sum p_i (x_i - E)^2)"),
             Output("probability_of_loss", "%", "sum of p_i for outcomes below zero")],
    formula=[("E(X) = sum P(X_i) X_i", BT_EV), ("sigma^2 = sum (X_i - E(X))^2 P(X_i)", BT_EV)],
    assumptions=["outcomes are mutually exclusive and exhaustive", "probabilities sum to 1 (within 1e-6)"],
    citations=[BT_EV],
    constraints=[Constraint("len(outcomes) == len(probabilities)",
                            lambda v: len(v["outcomes"]) == len(v["probabilities"]),
                            fix="give one probability per outcome"),
                 Constraint("probabilities sum to 1", lambda v: abs(sum(v["probabilities"]) - 1.0) <= 1e-6,
                            fix="the probabilities must add up to 1 (100 %)")],
    confidence="high",
    tags=["expected value", "risk", "probability", "scenario analysis", "standard deviation", "decision under risk",
          "expected npv"],
    golden=[
        Golden({"outcomes": ["-1000 USD", "2000 USD", "5000 USD"], "probabilities": [0.3, 0.5, 0.2]},
               {"expected_value": 1700.0, "standard_deviation": 2100.0, "probability_of_loss": 30.0}, rel_tol=1e-12,
               source="hand: E = -300 + 1000 + 1000 = 1700; var = 0.3*2700^2 + 0.5*300^2 + 0.2*3300^2 = 2187000 + "
                      "45000 + 2178000 = 4410000 -> sigma = 2100", kind="hand"),
        Golden({"outcomes": ["100 USD", "300 USD"], "probabilities": ["50 %", "50 %"]},
               {"expected_value": 200.0, "standard_deviation": 100.0, "probability_of_loss": 0.0}, rel_tol=1e-12,
               abs_tol=1e-12, source="hand: E = 0.5*100 + 0.5*300 = 200; sigma = sqrt(0.5*100^2 + 0.5*100^2) = 100",
               kind="hand"),
        Golden({"outcomes": ["100 USD", "300 USD"], "probabilities": [0.5, 0.6]}, raises="InputError",
               source="probabilities sum to 1.1 -> refused", kind="hand"),
    ],
)
def expected_value_risk(outcomes, probabilities):
    e = sum(p * x for p, x in zip(probabilities, outcomes))
    var = sum(p * (x - e) ** 2 for p, x in zip(probabilities, outcomes))
    return {"expected_value": e, "standard_deviation": math.sqrt(var),
            "probability_of_loss": H.pct(sum(p for p, x in zip(probabilities, outcomes) if x < 0))}
