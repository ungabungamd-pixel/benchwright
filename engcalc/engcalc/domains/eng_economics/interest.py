"""Time value of money: interest factors, single sums, the signed TVM equation, nominal/effective rates,
simple interest, doubling time, gradient series and perpetuities (Blank & Tarquin 7e Ch. 1-5)."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator

from . import _helpers as H
from ._refs import (BT_AF, BT_CAPCOST, BT_COMBINE, BT_CONT, BT_EFF, BT_FIND_IN, BT_FP, BT_GEOM, BT_GRAD, BT_PA,
                    BT_SIMPLE)

_FACTOR_FORMULAS = [
    ("F/P = (1+i)^n ; P/F = 1/(1+i)^n", BT_FP),
    ("P/A = ((1+i)^n - 1)/(i (1+i)^n) ; A/P = 1/(P/A)", BT_PA),
    ("F/A = ((1+i)^n - 1)/i ; A/F = 1/(F/A)", BT_AF),
    ("P/G = (1/i) [P/A - n/(1+i)^n] ; A/G = 1/i - n/((1+i)^n - 1)", BT_GRAD),
    "i = 0 limits: F/P = P/F = 1, F/A = P/A = n, A/P = A/F = 1/n, P/G = n(n-1)/2, A/G = (n-1)/2",
]


def _factors(i, n):
    return {"fp": H.fp(i, n), "pf": H.pf(i, n), "fa": H.fa(i, n), "af": H.af(i, n), "pa": H.pa(i, n),
            "ap": H.ap(i, n), "pg": H.pg(i, n), "ag": H.ag(i, n)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="compound_interest_factors",
    title="Compound interest factors F/P, P/F, A/P, P/A, A/F, F/A, P/G, A/G for i and n",
    description="The eight discrete compound-interest factors (single amount, uniform series, arithmetic "
                "gradient) for an interest rate i per period and n periods, end-of-period convention - the "
                "numbers printed in the interest tables at the back of an engineering economy textbook.",
    inputs=[H.rate_input("i", "interest rate per period", max_rate=1.0, soft_max=None, aliases=("rate",)),
            Input("n", "1", "number of interest periods (whole number)", integer=True, min=1, max=1000,
                  aliases=("periods",))],
    outputs=[Output("fp", "1", "(F/P,i,n) single-payment compound amount factor"),
             Output("pf", "1", "(P/F,i,n) single-payment present worth factor"),
             Output("fa", "1", "(F/A,i,n) uniform-series compound amount factor"),
             Output("af", "1", "(A/F,i,n) sinking fund factor"),
             Output("pa", "1", "(P/A,i,n) uniform-series present worth factor"),
             Output("ap", "1", "(A/P,i,n) capital recovery factor"),
             Output("pg", "1", "(P/G,i,n) arithmetic gradient present worth factor (first gradient payment at "
                               "end of period 2)"),
             Output("ag", "1", "(A/G,i,n) arithmetic gradient uniform series factor")],
    formula=_FACTOR_FORMULAS,
    assumptions=["discrete compounding once per period", "cash flows at the END of each period",
                 "constant interest rate over the n periods"],
    citations=[BT_FP],
    confidence="high",
    tags=["interest factor", "compound interest table", "F/P", "P/F", "A/P", "P/A", "A/F", "F/A", "P/G", "A/G",
          "capital recovery factor", "sinking fund factor", "present worth factor", "time value of money"],
    golden=[
        Golden({"i": "10 %", "n": 5},
               {"fp": 1.61051, "pf": 0.6209213, "fa": 6.1051, "af": 0.1637975, "pa": 3.7907868, "ap": 0.2637975,
                "pg": 6.8618015, "ag": 1.8101260}, rel_tol=1e-6,
               source="hand: 1.1^5 = 1.61051; P/A = sum(1/1.1^t, t=1..5) = 3.7907868; F/A = sum(1.1^(5-t)) = "
                      "6.1051; P/G = sum((t-1)/1.1^t) = 6.8618015; A/G = P/G / P/A = 1.8101260 (agrees with the "
                      "10 % compound interest table to its 4-5 printed digits)", kind="hand"),
        Golden({"i": "8 %", "n": 10}, {"ap": 0.1490295, "pa": 6.7100814, "pg": 25.976831, "fa": 14.486562},
               rel_tol=1e-6,
               source="hand: P/A = sum(1/1.08^t, t=1..10) = 6.7100814; A/P = 1/6.7100814 = 0.1490295; P/G = "
                      "sum((t-1)/1.08^t) = 25.976831; F/A = sum(1.08^(10-t)) = 14.486562", kind="hand"),
        Golden({"i": "0 %", "n": 10}, {"fp": 1.0, "fa": 10.0, "pa": 10.0, "ap": 0.1, "pg": 45.0, "ag": 4.5},
               source="hand: i = 0 limits: P/A = n = 10; A/P = 1/10 = 0.1; P/G = 10*9/2 = 45; A/G = 9/2 = 4.5",
               kind="hand"),
        Golden({"i": 10, "n": 5}, raises="RangeError",
               source="bare 10 would be 1000 % per period -> refused with the hint to pass '10 %'", kind="hand"),
        Golden({"i": "10 %", "n": 0}, raises="RangeError", source="n must be >= 1", kind="hand"),
    ],
)
def compound_interest_factors(i, n):
    return _factors(i, n)


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="compound_interest_table",
    title="Compound interest factor table for n = 1..N (textbook appendix table)",
    description="Generates the full compound-interest table for one rate i: for every n from 1 to n_max the "
                "factors F/P, P/F, F/A, A/F, P/A, A/P, P/G and A/G (lists, one entry per n).",
    inputs=[H.rate_input("i", "interest rate per period", soft_max=None, aliases=("rate",)),
            Input("n_max", "1", "last period number in the table", integer=True, min=1, max=120)],
    outputs=[Output("n", "1", "period numbers 1..n_max", integer=True, many=True),
             Output("fp", "1", "F/P for each n", many=True), Output("pf", "1", "P/F for each n", many=True),
             Output("fa", "1", "F/A for each n", many=True), Output("af", "1", "A/F for each n", many=True),
             Output("pa", "1", "P/A for each n", many=True), Output("ap", "1", "A/P for each n", many=True),
             Output("pg", "1", "P/G for each n", many=True), Output("ag", "1", "A/G for each n", many=True)],
    formula=_FACTOR_FORMULAS,
    assumptions=["discrete end-of-period compounding", "constant rate"],
    citations=[BT_FP],
    confidence="high",
    tags=["interest table", "compound interest table", "factor table", "appendix table"],
    golden=[
        Golden({"i": "10 %", "n_max": 3},
               {"n": [1, 2, 3], "fp": [1.1, 1.21, 1.331], "pa": [0.9090909, 1.7355372, 2.4868520],
                "fa": [1.0, 2.1, 3.31], "pg": [0.0, 0.8264463, 2.3290759], "ag": [0.0, 0.4761905, 0.9365559]},
               rel_tol=1e-6, abs_tol=1e-12,
               source="hand: P/A(3) = 1/1.1 + 1/1.21 + 1/1.331 = 2.4868520; F/A(3) = 1 + 1.1 + 1.21 = 3.31; "
                      "P/G(2) = 1/1.21 = 0.8264463; P/G(3) = 1/1.21 + 2/1.331 = 2.3290759; A/G(3) = 2.3290759/"
                      "2.4868520 = 0.9365559", kind="hand"),
        Golden({"i": "5 %", "n_max": 2}, {"fp": [1.05, 1.1025], "af": [1.0, 0.4878049]}, rel_tol=1e-6,
               source="hand: 1.05^2 = 1.1025; A/F(2) = 0.05/(1.1025 - 1) = 0.4878049", kind="hand"),
    ],
)
def compound_interest_table(i, n_max):
    rows = [_factors(i, k) for k in range(1, n_max + 1)]
    out = {"n": list(range(1, n_max + 1))}
    for key in ("fp", "pf", "fa", "af", "pa", "ap", "pg", "ag"):
        out[key] = [r[key] for r in rows]
    return out


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="single_sum_compound",
    title="Compound growth of a single sum: solve for P, F, annual rate or years (any compounding)",
    description="F = P (1 + r/m)^(m t) for annual, semiannual, quarterly, monthly, weekly or daily compounding, "
                "or F = P e^(r t) for continuous compounding. Give any three of present value, future value, "
                "nominal annual rate and years; the fourth is calculated.",
    inputs=[Input("present_value", "USD", "amount now (P)", optional=True, gt=0, aliases=("p", "principal")),
            Input("future_value", "USD", "amount after the time (F)", optional=True, gt=0, aliases=("f",)),
            H.rate_input("annual_rate", "nominal annual interest rate r", optional=True, aliases=("rate", "r")),
            Input("years", "yr", "time t (any time unit, e.g. '18 months')", optional=True, gt=0, max="1000 yr",
                  aliases=("time", "t")),
            Input("compounding", description="how often interest is compounded", choices=H.COMPOUNDING,
                  default="annually", default_note="engineering-economy convention: interest compounded once per "
                                                   "year (period)")],
    outputs=[Output("present_value", "USD", "amount now"), Output("future_value", "USD", "amount after t"),
             Output("annual_rate", "%", "nominal annual rate"), Output("years", "yr", "time"),
             Output("interest_earned", "USD", "F - P"),
             Output("effective_annual_rate", "%", "effective annual rate for this compounding")],
    formula=[("F = P (1 + r/m)^(m t)", BT_FP), ("F = P e^(r t)  (continuous)", BT_CONT),
             ("r = m [(F/P)^(1/(m t)) - 1] ; r = ln(F/P)/t (continuous)", BT_FIND_IN),
             "t = ln(F/P) / (m ln(1 + r/m)) ; t = ln(F/P)/r (continuous)",
             "i_eff = (1 + r/m)^m - 1 ; e^r - 1 (continuous)"],
    assumptions=["constant nominal rate", "no deposits or withdrawals between now and t",
                 "fractional compounding periods are treated with the same exponential formula"],
    citations=[BT_FP, BT_EFF],
    constraints=[Constraint.exactly(3, ["present_value", "future_value", "annual_rate", "years"])],
    confidence="high",
    tags=["compound interest", "future value", "present value", "continuous compounding", "growth",
          "discount", "investment growth", "how long to grow"],
    golden=[
        Golden({"present_value": "1000 USD", "annual_rate": "5 %", "years": "10 yr"},
               {"future_value": 1628.894627, "interest_earned": 628.894627}, rel_tol=1e-8,
               source="hand: F = 1000*1.05^10 = 1628.894627", kind="hand"),
        Golden({"present_value": "1000 USD", "annual_rate": "5 %", "years": "120 months",
                "compounding": "monthly"},
               {"future_value": 1647.009498, "effective_annual_rate": 5.1161898}, rel_tol=1e-8,
               source="hand: F = 1000*(1 + 0.05/12)^120 = 1647.009498; i_eff = (1+0.05/12)^12 - 1 = 5.1161898 %",
               kind="hand"),
        Golden({"present_value": "1000 USD", "annual_rate": "5 %", "years": "10 yr", "compounding": "continuous"},
               {"future_value": 1648.721271}, rel_tol=1e-9,
               source="hand: F = 1000*e^(0.05*10) = 1000*e^0.5 = 1648.721271", kind="hand"),
        Golden({"present_value": "1000 USD", "future_value": "2000 USD", "annual_rate": "7.2 %"},
               {"years": 9.9696021}, rel_tol=1e-7,
               source="hand: t = ln 2 / ln 1.072 = 0.693147/0.069526 = 9.9696021 yr", kind="hand"),
        Golden({"present_value": "1000 USD", "future_value": "2000 USD", "years": "10 yr"},
               {"annual_rate": 7.1773463}, rel_tol=1e-7,
               source="hand: r = 2^(1/10) - 1 = 0.071773463 = 7.1773463 %", kind="hand"),
        Golden({"present_value": "1000 USD", "annual_rate": "5 %"}, raises="InputError",
               source="only two of the four given -> refused (exactly 3 required)", kind="hand"),
    ],
)
def single_sum_compound(present_value, future_value, annual_rate, years, compounding):
    m = H.periods_per_year(compounding)
    p, f, r, t = present_value, future_value, annual_rate, years
    if f is None:
        f = p * H.growth_factor(r, t, compounding)
    elif p is None:
        p = f / H.growth_factor(r, t, compounding)
    elif r is None:
        ratio = f / p
        r = math.log(ratio) / t if m is None else m * math.expm1(math.log(ratio) / (m * t))
    else:
        ratio = f / p
        if r == 0:
            raise RangeError("with a 0 % rate the amount never changes, so the time cannot be solved",
                             field="annual_rate", fix="give a non-zero rate")
        denom = r if m is None else m * math.log1p(r / m)
        t = math.log(ratio) / denom
        if t <= 0:
            raise RangeError(f"future_value {f:.2f} USD is not larger than present_value {p:.2f} USD at a positive "
                             "rate, so no positive time gives it", field="future_value",
                             fix="check which amount is the present and which the future value")
    warn = []
    if r < 0:
        warn.append(f"solved rate is negative ({100 * r:.4g} %): the future value is below the present value")
    return {"present_value": p, "future_value": f, "annual_rate": H.pct(r), "years": t, "interest_earned": f - p,
            "effective_annual_rate": H.pct(H.effective_annual(r, compounding)), "_warnings": warn}


# ------------------------------------------------------------------------------------------------------------
def _tvm_residual(n, i, pv, pmt, fv, due):
    return pv * H.fp(i, n) + pmt * H.annuity_due(i, due) * H.fa(i, n) + fv


@calculator(
    id="tvm_solver",
    title="Time value of money solver (financial-calculator N, I, PV, PMT, FV with signs)",
    description="The five-key TVM equation of financial calculators: PV (1+i)^n + PMT (1+i*b) ((1+i)^n - 1)/i "
                "+ FV = 0. Give any four of n, rate per period, pv, pmt, fv and the fifth is solved. SIGN "
                "CONVENTION: money you receive is positive, money you pay out is negative (a loan you take: "
                "pv = +20000 USD, pmt negative).",
    inputs=[Input("n", "1", "number of periods (payments)", optional=True, gt=0, max=100000,
                  aliases=("periods", "nper")),
            H.rate_input("rate", "interest rate PER PERIOD (annual rate / periods per year)", optional=True,
                         soft_max=0.3, aliases=("i", "i_per_period")),
            Input("pv", "USD", "present value (received = positive, paid = negative)", optional=True),
            Input("pmt", "USD", "payment each period (received = positive, paid = negative)", optional=True),
            Input("fv", "USD", "future value at the end of period n (received = positive, paid = negative)",
                  optional=True),
            Input("timing", description="when the periodic payments occur", choices=H.TIMING, default="end",
                  default_note="ordinary annuity (end of period) - the convention for loans")],
    outputs=[Output("n", "1", "number of periods"), Output("rate", "%", "interest rate per period"),
             Output("pv", "USD", "present value"), Output("pmt", "USD", "payment per period"),
             Output("fv", "USD", "future value"),
             Output("total_payments", "USD", "pmt * n (sum of all periodic payments, signed)")],
    formula=[("PV (1+i)^n + PMT (1 + i b) ((1+i)^n - 1)/i + FV = 0 ; b = 1 for payments at the beginning, else 0",
              BT_COMBINE),
             ("i = 0: PV + PMT n + FV = 0", BT_FP),
             "n = ln[(PMT (1+i b)/i - FV) / (PV + PMT (1+i b)/i)] / ln(1+i)",
             ("rate: root of the equation found numerically between -99 % and 1000 % per period", BT_FIND_IN)],
    assumptions=["constant rate per period; payments equal and evenly spaced",
                 "compounding period = payment period (convert an annual rate first: monthly i = APR/12)",
                 "sign convention: inflows positive, outflows negative"],
    citations=[BT_COMBINE, BT_PA, BT_AF],
    constraints=[Constraint.exactly(4, ["n", "rate", "pv", "pmt", "fv"])],
    confidence="high",
    tags=["tvm", "financial calculator", "pmt", "pv", "fv", "nper", "rate", "annuity", "loan", "savings",
          "time value of money"],
    golden=[
        Golden({"n": 60, "rate": "0.5 %", "pv": "20000 USD", "fv": "0 USD"}, {"pmt": -386.6560306},
               rel_tol=1e-8,
               source="hand: A = 20000*0.005*1.005^60/(1.005^60 - 1) = 386.6560306 USD (paid, so negative); the "
                      "familiar $386.66/month for $20,000 at 6 %/yr over 60 months", kind="hand"),
        Golden({"n": 120, "rate": "0.5 %", "pv": "-1000 USD", "pmt": "-100 USD"}, {"fv": 18207.331415},
               rel_tol=1e-8,
               source="hand: FV = 1000*1.005^120 + 100*sum(1.005^(120-t), t=1..120) = 1819.3967 + 16387.9347 = "
                      "18207.3314 USD", kind="hand"),
        Golden({"n": 12, "rate": "1 %", "pmt": "-100 USD", "fv": "0 USD", "timing": "beginning"},
               {"pv": 1136.762825}, rel_tol=1e-8,
               source="hand: PV = 100*sum(1/1.01^t, t=1..12)*1.01 = 100*11.2550775*1.01 = 1136.762825 USD",
               kind="hand"),
        Golden({"n": 3, "pv": "1000 USD", "pmt": "0 USD", "fv": "-1331 USD"}, {"rate": 10.0}, rel_tol=1e-9,
               source="hand: 1000*(1+i)^3 = 1331 -> i = 1.331^(1/3) - 1 = 0.10", kind="hand"),
        Golden({"rate": "10 %", "pv": "1000 USD", "pmt": "0 USD", "fv": "-2000 USD"}, {"n": 7.2725409},
               rel_tol=1e-7, source="hand: n = ln 2 / ln 1.1 = 7.2725409", kind="hand"),
        Golden({"n": 10, "pv": "1000 USD", "pmt": "100 USD", "fv": "500 USD"}, raises="RangeError",
               source="all cash flows positive -> no rate can balance the equation (sign error) -> refused",
               kind="hand"),
    ],
)
def tvm_solver(n, rate, pv, pmt, fv, timing):
    due = timing == "beginning"
    warn = []
    if rate is None:
        if all(x >= 0 for x in (pv, pmt, fv)) or all(x <= 0 for x in (pv, pmt, fv)):
            raise RangeError("pv, pmt and fv all have the same sign, so no interest rate balances them",
                             fix="use the sign convention: money received positive, money paid negative "
                                 "(e.g. loan: pv = '20000 USD', pmt = '-386.66 USD')", field="pv")
        lo, hi = H.rate_bounds(n)
        roots = H.rate_roots(lambda i: _tvm_residual(n, i, pv, pmt, fv, due), lo, hi)
        if not roots:
            raise RangeError(f"no rate between {100 * lo:.3g} % and {100 * hi:.4g} % per period satisfies the TVM "
                             "equation",
                             fix="check the signs and magnitudes of pv, pmt and fv", field="rate")
        rate = min(roots, key=abs)
        if len(roots) > 1:
            warn.append("several rates satisfy the equation: " + ", ".join(f"{100 * r:.6g} %" for r in roots)
                        + f"; reported the one nearest zero ({100 * rate:.6g} %)")
    i = rate
    k = H.annuity_due(i, due) if i is not None else 1.0
    if fv is None:
        fv = -(pv * H.fp(i, n) + pmt * k * H.fa(i, n))
    elif pv is None:
        pv = -(fv + pmt * k * H.fa(i, n)) * H.pf(i, n)
    elif pmt is None:
        pmt = -(fv + pv * H.fp(i, n)) / (k * H.fa(i, n))
    elif n is None:
        if abs(i) < 1e-12:
            if pmt == 0:
                raise RangeError("with a 0 % rate and no payment the balance never changes; n cannot be solved",
                                 field="pmt", fix="give a non-zero payment or rate")
            n = -(pv + fv) / pmt
        else:
            c = pmt * k / i
            num, den = c - fv, pv + c
            if den == 0 or num / den <= 0:
                raise RangeError("no number of periods satisfies the equation (the payment never reaches the "
                                 "target, e.g. it does not even cover the interest)",
                                 fix="increase the payment, or check the signs (received +, paid -)", field="pmt")
            n = math.log(num / den) / math.log1p(i)
        if n <= 0:
            raise RangeError(f"the solution n = {n:.6g} is not positive", field="n",
                             fix="check the signs of pv, pmt and fv (received +, paid -)")
        if abs(n - round(n)) > 1e-6:
            warn.append(f"n = {n:.6g} is not a whole number: the last payment is a partial one")
    return {"n": n, "rate": H.pct(i), "pv": pv, "pmt": pmt, "fv": fv, "total_payments": pmt * n, "_warnings": warn}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="effective_interest_rate",
    title="Nominal (APR) vs effective annual interest rate (APY), any compounding incl. continuous",
    description="Converts a nominal annual rate r compounded m times per year (or continuously) to the "
                "effective annual rate (APY) and back, and gives the effective rate per compounding period and "
                "per payment period. Give exactly one of nominal_rate or effective_rate.",
    inputs=[H.rate_input("nominal_rate", "nominal annual rate r (APR)", optional=True, max_rate=2.0,
                         aliases=("apr", "r")),
            H.rate_input("effective_rate", "effective annual rate (APY)", optional=True, max_rate=5.0,
                         aliases=("apy", "ear")),
            Input("compounding", description="compounding frequency of the nominal rate", choices=H.COMPOUNDING),
            Input("payments_per_year", "1", "payment periods per year, for the effective rate per payment period",
                  integer=True, min=1, max=365, default=12, default_note="monthly payments (most consumer loans)")],
    outputs=[Output("nominal_rate", "%", "nominal annual rate r"),
             Output("effective_annual_rate", "%", "effective annual rate i_a (APY)"),
             Output("rate_per_compounding_period", "%", "r/m (continuous: instantaneous, reported as r/365)"),
             Output("rate_per_payment_period", "%", "effective rate per payment period")],
    formula=[("i_a = (1 + r/m)^m - 1", BT_EFF), ("i_a = e^r - 1  (continuous)", BT_CONT),
             ("r = m [(1 + i_a)^(1/m) - 1] ; r = ln(1 + i_a)  (continuous)", BT_EFF),
             ("i per payment period = (1 + r/m)^(m/PPY) - 1 ; e^(r/PPY) - 1 (continuous)", BT_EFF)],
    assumptions=["constant nominal rate", "compounding at equal intervals"],
    citations=[BT_EFF, BT_CONT],
    constraints=[Constraint.exactly(1, ["nominal_rate", "effective_rate"])],
    confidence="high",
    tags=["APR", "APY", "effective interest rate", "nominal rate", "compounding", "continuous compounding",
          "monthly rate", "credit card interest"],
    golden=[
        Golden({"nominal_rate": "12 %", "compounding": "monthly"},
               {"effective_annual_rate": 12.682503, "rate_per_compounding_period": 1.0,
                "rate_per_payment_period": 1.0}, rel_tol=1e-7,
               source="hand: (1 + 0.12/12)^12 - 1 = 1.01^12 - 1 = 0.12682503", kind="hand"),
        Golden({"nominal_rate": "18 %", "compounding": "monthly"}, {"effective_annual_rate": 19.561817},
               rel_tol=1e-7, source="hand: 1.015^12 - 1 = 0.19561817", kind="hand"),
        Golden({"nominal_rate": "12 %", "compounding": "continuous"}, {"effective_annual_rate": 12.749685},
               rel_tol=1e-7, source="hand: e^0.12 - 1 = 0.12749685", kind="hand"),
        Golden({"effective_rate": "6.09 %", "compounding": "semiannually"}, {"nominal_rate": 6.0}, rel_tol=1e-9,
               source="hand: r = 2*(1.0609^(1/2) - 1) = 2*(1.03 - 1) = 0.06", kind="hand"),
        Golden({"nominal_rate": "12 %", "compounding": "quarterly", "payments_per_year": 12},
               {"rate_per_payment_period": 0.99016340}, rel_tol=1e-7,
               source="hand: (1 + 0.12/4)^(4/12) - 1 = 1.03^(1/3) - 1 = 0.0099016340", kind="hand"),
    ],
)
def effective_interest_rate(nominal_rate, effective_rate, compounding, payments_per_year):
    m = H.periods_per_year(compounding)
    if nominal_rate is None:
        r = math.log1p(effective_rate) if m is None else m * math.expm1(math.log1p(effective_rate) / m)
    else:
        r = nominal_rate
    ia = H.effective_annual(r, compounding)
    if m is None:
        per_comp = r / 365.0
        per_pay = math.expm1(r / payments_per_year)
    else:
        per_comp = r / m
        per_pay = math.expm1(m / payments_per_year * math.log1p(r / m))
    return {"nominal_rate": H.pct(r), "effective_annual_rate": H.pct(ia),
            "rate_per_compounding_period": H.pct(per_comp), "rate_per_payment_period": H.pct(per_pay)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="simple_interest",
    title="Simple interest I = P r t (solve for interest, principal, rate or time)",
    description="Simple (non-compounded) interest: interest is earned only on the original principal. Give any "
                "three of principal, annual rate, time and interest.",
    inputs=[Input("principal", "USD", "original principal P", optional=True, gt=0, aliases=("p",)),
            H.rate_input("annual_rate", "simple annual interest rate", optional=True, aliases=("rate", "r")),
            Input("time", "yr", "time the money is borrowed or invested", optional=True, gt=0, max="1000 yr",
                  aliases=("years", "t")),
            Input("interest", "USD", "simple interest earned or owed", optional=True, min=0)],
    outputs=[Output("principal", "USD", "principal"), Output("annual_rate", "%", "annual rate"),
             Output("time", "yr", "time"), Output("interest", "USD", "interest I = P r t"),
             Output("total", "USD", "principal plus interest")],
    formula=[("I = P r t ; total = P (1 + r t)", BT_SIMPLE)],
    assumptions=["interest on the original principal only (no compounding)", "rate constant over the time"],
    citations=[BT_SIMPLE],
    constraints=[Constraint.exactly(3, ["principal", "annual_rate", "time", "interest"])],
    confidence="high",
    tags=["simple interest", "interest", "I = Prt", "short term loan"],
    golden=[
        Golden({"principal": "10000 USD", "annual_rate": "5 %", "time": "3 yr"},
               {"interest": 1500.0, "total": 11500.0}, source="hand: I = 10000*0.05*3 = 1500 USD", kind="hand"),
        Golden({"principal": "1000 USD", "interest": "50 USD", "time": "6 months"}, {"annual_rate": 10.0},
               rel_tol=1e-9, source="hand: r = I/(P t) = 50/(1000*0.5) = 0.10", kind="hand"),
        Golden({"annual_rate": "4 %", "time": "2 yr", "interest": "400 USD"}, {"principal": 5000.0},
               rel_tol=1e-9, source="hand: P = 400/(0.04*2) = 5000 USD", kind="hand"),
    ],
)
def simple_interest(principal, annual_rate, time, interest):
    p, r, t, i = principal, annual_rate, time, interest
    if i is None:
        i = p * r * t
    elif p is None:
        if r * t == 0:
            raise RangeError("rate x time is zero, so the principal cannot be solved", field="annual_rate")
        p = i / (r * t)
    elif r is None:
        r = i / (p * t)
    else:
        if r == 0:
            raise RangeError("with a 0 % rate no time produces interest", field="annual_rate",
                             fix="give a non-zero rate")
        t = i / (p * r)
    return {"principal": p, "annual_rate": H.pct(r), "time": t, "interest": i, "total": p + i}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="time_to_multiply",
    title="Doubling time (or time to grow k-fold) at compound interest, with rule-of-72 estimate",
    description="Number of compounding periods for money (or any quantity growing at a constant percentage) to "
                "multiply by k: n = ln k / ln(1 + i). k = 2 gives the doubling time; the rule-of-72 estimate is "
                "shown for comparison.",
    inputs=[H.rate_input("rate", "growth/interest rate per period", soft_max=None, aliases=("i",)),
            Input("multiple", "1", "growth multiple k (2 = double, 3 = triple)", gt=1, max=1e6, default=2,
                  default_note="k = 2: doubling time")],
    outputs=[Output("periods", "1", "exact number of periods n = ln k / ln(1+i)"),
             Output("rule_of_72_estimate", "1", "rule-of-72 doubling estimate 72/(100 i) (approximation, for "
                                                "comparison only; meaningful for k = 2)")],
    formula=[("(1 + i)^n = k  ->  n = ln k / ln(1 + i)", BT_FIND_IN),
             "rule of 72 (approximation): n_double ~ 72 / (100 i)"],
    assumptions=["constant compound rate per period", "the time unit of n is the period of the rate"],
    citations=[BT_FIND_IN],
    confidence="high",
    tags=["doubling time", "rule of 72", "how long to double", "growth", "compound interest"],
    golden=[
        Golden({"rate": "10 %"}, {"periods": 7.2725409, "rule_of_72_estimate": 7.2}, rel_tol=1e-7,
               source="hand: ln 2/ln 1.1 = 0.693147/0.0953102 = 7.2725409; 72/10 = 7.2", kind="hand"),
        Golden({"rate": "6 %", "multiple": 3}, {"periods": 18.854177}, rel_tol=1e-7,
               source="hand: ln 3/ln 1.06 = 1.0986123/0.0582689 = 18.854177", kind="hand"),
        Golden({"rate": "0 %"}, raises="RangeError", source="0 % growth never doubles -> refused", kind="hand"),
    ],
)
def time_to_multiply(rate, multiple):
    if rate <= 0:
        raise RangeError("a rate of 0 % never multiplies the amount", field="rate", fix="give a positive rate")
    return {"periods": math.log(multiple) / math.log1p(rate), "rule_of_72_estimate": 72.0 / (100.0 * rate)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="gradient_series_present_worth",
    title="Present, annual and future worth of an arithmetic or geometric gradient cash-flow series",
    description="A series that starts at base_amount at the end of period 1 and then grows each period either "
                "by a fixed amount G (arithmetic gradient) or by a fixed percentage g (geometric gradient), for "
                "n periods at interest rate i. Give exactly one of arithmetic_gradient or geometric_rate.",
    inputs=[Input("base_amount", "USD", "cash flow at the end of period 1 (A1)", aliases=("a1", "first_payment")),
            Input("n", "1", "number of periods", integer=True, min=1, max=1000, aliases=("periods",)),
            H.rate_input("i", "interest rate per period", soft_max=None, aliases=("rate",)),
            Input("arithmetic_gradient", "USD", "change in cash flow each period (G, may be negative)",
                  optional=True, aliases=("g_amount", "gradient")),
            H.rate_input("geometric_rate", "growth rate of the cash flow each period (g, may be negative)",
                         optional=True, allow_negative=True, soft_max=None, aliases=("growth_rate",))],
    outputs=[Output("present_worth", "USD", "equivalent value at time 0"),
             Output("annual_worth", "USD", "equivalent uniform amount per period"),
             Output("future_worth", "USD", "equivalent value at the end of period n"),
             Output("last_cash_flow", "USD", "cash flow in period n")],
    formula=[("arithmetic: P = A1 (P/A,i,n) + G (P/G,i,n) ; A = A1 + G (A/G,i,n)", BT_GRAD),
             ("geometric: P = A1 [1 - ((1+g)/(1+i))^n] / (i - g) ; g = i: P = n A1/(1+i)", BT_GEOM),
             "A = P (A/P,i,n) ; F = P (F/P,i,n)"],
    assumptions=["end-of-period cash flows", "the gradient starts between period 1 and period 2",
                 "constant interest rate"],
    citations=[BT_GRAD, BT_GEOM],
    constraints=[Constraint.exactly(1, ["arithmetic_gradient", "geometric_rate"])],
    confidence="high",
    tags=["gradient", "arithmetic gradient", "geometric gradient", "escalating cost", "growing payments",
          "present worth", "salary growth", "maintenance cost increasing"],
    golden=[
        Golden({"base_amount": "1000 USD", "n": 5, "i": "10 %", "arithmetic_gradient": "100 USD"},
               {"present_worth": 4476.9669, "annual_worth": 1181.0126, "future_worth": 7210.2,
                "last_cash_flow": 1400.0}, rel_tol=1e-7,
               source="hand: P = 1000/1.1 + 1100/1.21 + 1200/1.331 + 1300/1.4641 + 1400/1.61051 = 4476.9669; "
                      "A = 1000 + 100*(A/G,10%,5) = 1000 + 100*1.8101260 = 1181.0126; F = sum (1000+100(t-1))*"
                      "1.1^(5-t) = 7210.2", kind="hand"),
        Golden({"base_amount": "1000 USD", "n": 5, "i": "10 %", "geometric_rate": "5 %"},
               {"present_worth": 4150.5913, "future_worth": 6684.56875, "last_cash_flow": 1215.50625},
               rel_tol=1e-7,
               source="hand: P = sum 1000*1.05^(t-1)/1.1^t (t=1..5) = 4150.5913; F = P*1.1^5 = 6684.56875; "
                      "A5 = 1000*1.05^4 = 1215.50625", kind="hand"),
        Golden({"base_amount": "500 USD", "n": 10, "i": "8 %", "geometric_rate": "8 %"},
               {"present_worth": 4629.6296}, rel_tol=1e-7,
               source="hand: g = i: P = n A1/(1+i) = 10*500/1.08 = 4629.6296", kind="hand"),
    ],
)
def gradient_series_present_worth(base_amount, n, i, arithmetic_gradient, geometric_rate):
    if arithmetic_gradient is not None:
        g_amt = arithmetic_gradient
        p = base_amount * H.pa(i, n) + g_amt * H.pg(i, n)
        last = base_amount + g_amt * (n - 1)
    else:
        g = geometric_rate
        if abs(g - i) < 1e-12:
            p = n * base_amount / (1.0 + i)
        else:
            p = base_amount * (1.0 - math.exp(n * (math.log1p(g) - math.log1p(i)))) / (i - g)
        last = base_amount * H.fp(g, n - 1)
    return {"present_worth": p, "annual_worth": p * H.ap(i, n), "future_worth": p * H.fp(i, n),
            "last_cash_flow": last}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="capitalized_cost_perpetuity",
    title="Capitalized cost / perpetuity: P = A / i (endowment needed for a forever annual amount)",
    description="Present worth of an amount A paid every period forever (P = A/i), or the perpetual amount a "
                "fund P supports (A = P i). Used for capitalized cost of permanent projects and endowments. Give "
                "exactly one of annual_amount or present_worth.",
    inputs=[Input("annual_amount", "USD", "amount A per period, forever", optional=True, min=0,
                  aliases=("a", "payment")),
            Input("present_worth", "USD", "fund / capitalized cost P", optional=True, min=0, aliases=("p",)),
            H.rate_input("i", "interest rate per period", soft_max=None, aliases=("rate",))],
    outputs=[Output("annual_amount", "USD", "perpetual amount per period"),
             Output("present_worth", "USD", "present worth of the perpetual series")],
    formula=[("P = A / i ; A = P i", BT_CAPCOST)],
    assumptions=["infinite life (perpetual series)", "end-of-period payments", "constant rate"],
    citations=[BT_CAPCOST],
    constraints=[Constraint.exactly(1, ["annual_amount", "present_worth"])],
    confidence="high",
    tags=["capitalized cost", "perpetuity", "endowment", "infinite life", "permanent investment"],
    golden=[
        Golden({"annual_amount": "50000 USD", "i": "5 %"}, {"present_worth": 1000000.0}, rel_tol=1e-12,
               source="hand: P = 50000/0.05 = 1000000 USD", kind="hand"),
        Golden({"present_worth": "200000 USD", "i": "4 %"}, {"annual_amount": 8000.0}, rel_tol=1e-12,
               source="hand: A = 200000*0.04 = 8000 USD", kind="hand"),
        Golden({"annual_amount": "100 USD", "i": "0 %"}, raises="RangeError",
               source="i = 0 makes a perpetuity infinite -> refused", kind="hand"),
    ],
)
def capitalized_cost_perpetuity(annual_amount, present_worth, i):
    if i <= 0:
        raise RangeError("a perpetuity needs a positive interest rate (P = A/i is infinite at i = 0)", field="i",
                         fix="give i > 0")
    if present_worth is None:
        return {"annual_amount": annual_amount, "present_worth": annual_amount / i}
    return {"annual_amount": present_worth * i, "present_worth": present_worth}
