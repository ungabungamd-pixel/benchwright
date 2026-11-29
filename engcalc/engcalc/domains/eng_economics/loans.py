"""Loans and savings: amortized payment (solve any of payment/principal/rate/term, balloon), amortization
schedule, payoff balance, extra-payment payoff, APR including fees (Reg Z actuarial), savings goal."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator

from . import _helpers as H
from ._refs import BT_AF, BT_COMBINE, BT_FIND_IN, BT_FP, BT_PA, REGZ_J

_MAX_PERIODS = 1200


def _ppy(default_note="monthly payments"):
    return Input("payments_per_year", "1", "payments per year (12 = monthly, 26 = biweekly, 52 = weekly, "
                                           "1 = annual)", integer=True, min=1, max=365, default=12,
                 default_note=default_note)


def _apr(optional=False):
    return H.rate_input("annual_rate", "annual percentage rate (APR, nominal; rate per payment = APR / payments "
                                       "per year)", optional=optional, soft_max=0.36,
                        aliases=("apr", "rate", "interest_rate"))


def _term(optional=False):
    return Input("term", "yr", "loan term (any time unit, e.g. '60 months' or '5 yr')", optional=optional, gt=0,
                 max="100 yr", aliases=("loan_term", "duration"))


def _schedule(principal, i, payment, extra):
    """Period-by-period amortization (no rounding to cents). Returns lists and totals."""
    bal = principal
    rows = []
    for k in range(1, _MAX_PERIODS * 3 + 1):
        interest = bal * i
        pay = min(payment + extra, bal + interest)
        prin = pay - interest
        bal = bal - prin
        if abs(bal) < 1e-9 * max(1.0, principal):
            bal = 0.0
        rows.append((k, pay, interest, prin, bal))
        if bal <= 0.0:
            return rows
    raise RangeError("the loan is not paid off within 3600 payments", field="payment",
                     fix="increase the payment")


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="loan_payment",
    title="Loan payment calculator (car loan, mortgage): solve payment, principal, APR or term",
    description="Fixed-payment amortized loan: P = A (P/A, i, n) + balloon (P/F, i, n), i = APR / payments per "
                "year. Give any three of principal, annual_rate, term and payment; the fourth is calculated "
                "(e.g. 'how much car can I afford at 450 USD/month', 'how many months to pay it off').",
    inputs=[Input("principal", "USD", "amount borrowed (price - down payment - trade-in)", optional=True, gt=0,
                  aliases=("loan_amount", "amount")),
            _apr(optional=True), _term(optional=True),
            Input("payment", "USD", "payment per period", optional=True, gt=0, aliases=("monthly_payment", "pmt")),
            _ppy(),
            Input("balloon", "USD", "final lump sum due with the last payment", min=0, default="0 USD",
                  default_note="fully amortizing loan (no balloon)")],
    outputs=[Output("payment", "USD", "payment per period"), Output("principal", "USD", "amount borrowed"),
             Output("annual_rate", "%", "APR"),
             Output("number_of_payments", "1", "number of payments (may be fractional when the term was solved)"),
             Output("term_months", "month", "term in months"),
             Output("total_paid", "USD", "all payments plus balloon (when a solved term is fractional: the k whole "
                                         "payments plus the final payoff one period later)"),
             Output("total_interest", "USD", "total paid - principal"),
             Output("periodic_rate", "%", "interest rate per payment period")],
    formula=[("P = A (P/A,i,n) + B (P/F,i,n) ; i = APR/m, n = term * m", BT_PA),
             ("A = (P - B (P/F,i,n)) (A/P,i,n)", BT_PA),
             ("n = ln[(A - B i)/(A - P i)] / ln(1 + i)", BT_FIND_IN),
             ("fractional solved n: k = floor(n) payments of A, then B_k (1 + i) one period later; "
              "B_k = P (F/P,i,k) - A (F/A,i,k) ; total = k A + B_k (1 + i)", BT_COMBINE),
             ("APR = m i, the unit-period rate times unit periods per year (actuarial method)", REGZ_J),
             "i solved numerically (bisection) when the APR is unknown"],
    assumptions=["fixed rate, equal payments at the end of each period", "no fees (see apr_with_fees)",
                 "payments not rounded to cents (results can differ from a lender's by cents)",
                 "first payment one period after the loan starts"],
    citations=[BT_PA, REGZ_J],
    constraints=[Constraint.exactly(3, ["principal", "annual_rate", "term", "payment"])],
    confidence="high",
    tags=["loan", "car loan", "auto loan", "mortgage", "monthly payment", "amortization", "apr", "affordability",
          "how much can i borrow", "payoff time"],
    golden=[
        Golden({"principal": "20000 USD", "annual_rate": "6 %", "term": "60 months"},
               {"payment": 386.6560306, "total_interest": 3199.361835, "number_of_payments": 60}, rel_tol=1e-8,
               source="hand: i = 0.005, A = 20000*0.005*1.005^60/(1.005^60 - 1) = 386.6560 USD; interest = 60*"
                      "386.6560 - 20000 = 3199.3618", kind="hand"),
        Golden({"payment": "500 USD", "annual_rate": "5 %", "term": "5 yr"}, {"principal": 26495.353162},
               rel_tol=1e-8, source="hand: P = 500*sum(1/(1+0.05/12)^t, t=1..60) = 26495.3532 USD", kind="hand"),
        Golden({"principal": "10000 USD", "annual_rate": "12 %", "payment": "300 USD"},
               {"number_of_payments": 40.748907, "term_months": 40.748907, "total_interest": 2224.952582},
               rel_tol=1e-7,
               source="hand: n = ln(300/(300 - 100))/ln 1.01 = ln 1.5/ln 1.01 = 40.748907; 40 full payments + "
                      "final B_40*1.01: B_40 = 10000*1.01^40 - 300*(1.01^40 - 1)/0.01 -> interest = 12000 + "
                      "B_40*1.01 - 10000 = 2224.9526", kind="hand"),
        Golden({"principal": "20000 USD", "term": "60 months", "payment": "386.6560306 USD"}, {"annual_rate": 6.0},
               rel_tol=1e-7, source="hand: inverse of golden 0 -> APR = 12*0.5 % = 6 %", kind="hand"),
        Golden({"principal": "12000 USD", "annual_rate": "0 %", "term": "48 months"}, {"payment": 250.0},
               rel_tol=1e-12, source="hand: 0 % APR: A = 12000/48 = 250 USD", kind="hand"),
        Golden({"principal": "30000 USD", "annual_rate": "6 %", "term": "60 months", "balloon": "10000 USD"},
               {"payment": 436.6560306}, rel_tol=1e-8,
               source="hand: A = (30000 - 10000/1.005^60)*(A/P,0.5%,60) = (30000 - 7413.7220)*0.019332802 = "
                      "436.6560 USD", kind="hand"),
        Golden({"principal": "30000 USD", "annual_rate": "6 %", "payment": "500 USD", "balloon": "10000 USD"},
               {"number_of_payments": 50.38843842, "total_paid": 35225.06392, "total_interest": 5225.063919},
               rel_tol=1e-8,
               source="hand: n = ln((500 - 10000*0.005)/(500 - 30000*0.005))/ln 1.005 = ln(450/350)/ln 1.005 = "
                      "50.388438; B_50 = 30000*1.005^50 - 500*(1.005^50 - 1)/0.005 = 10174.19295; final payment at "
                      "period 51 = 10174.19295*1.005 = 10225.06392; total = 50*500 + 10225.06392 = 35225.06392; "
                      "interest = 5225.06392 (period-by-period simulation and exact fractions agree)", kind="hand"),
        Golden({"principal": "10000 USD", "annual_rate": "12 %", "payment": "90 USD"}, raises="RangeError",
               source="payment 90 < monthly interest 100 -> never paid off -> refused", kind="hand"),
        Golden({"principal": "20000 USD", "annual_rate": 6, "term": "60 months"}, raises="RangeError",
               source="bare 6 = 600 % -> refused with the hint to pass '6 %'", kind="hand"),
    ],
)
def loan_payment(principal, annual_rate, term, payment, payments_per_year, balloon):
    m = payments_per_year
    warn = []
    p, a, b = principal, payment, balloon
    if annual_rate is None:
        n = H.whole_periods(term, m)
        if a * n + b < p - 1e-9 * p:
            raise RangeError(f"the payments total {a * n + b:.2f} USD, less than the principal {p:.2f} USD, so the "
                             "rate would be negative", field="payment", fix="check the payment and term")
        if a * H.pa(1.0, n) + b * H.pf(1.0, n) > p:
            raise RangeError("the payments imply a rate above 100 % per payment period", field="payment",
                             fix="check the payment, principal and term")
        i = H.bisect(lambda x: a * H.pa(x, n) + b * H.pf(x, n) - p, 0.0, 1.0)
    else:
        i = annual_rate / m
        if term is not None:
            n = H.whole_periods(term, m)
            if a is None:
                a = (p - b * H.pf(i, n)) * H.ap(i, n)
                if a <= 0:
                    raise RangeError("the balloon is so large that no periodic payment is needed",
                                     field="balloon", fix="reduce the balloon below principal*(1+i)^n")
            else:
                p = a * H.pa(i, n) + b * H.pf(i, n)
        else:
            if a <= p * i:
                raise RangeError(f"the payment {a:.2f} USD does not exceed the interest per period {p * i:.2f} USD, "
                                 "so the balance never falls", field="payment",
                                 fix=f"pay more than {p * i:.2f} USD per period")
            if b >= p:
                raise RangeError("the balloon is not smaller than the principal", field="balloon")
            n = (p - b) / a if i == 0 else math.log((a - b * i) / (a - p * i)) / math.log1p(i)
    if n > _MAX_PERIODS * 3:
        raise RangeError(f"{n:.0f} payments is beyond this calculator's range", field="term")
    k = math.floor(n + 1e-9)
    if n - k > 1e-6:
        # solved term that is not a whole number of payments: k regular payments, then the remaining balance
        # (including any balloon) is paid one period later -> total = k A + B_k (1 + i)
        bal_k = p * H.fp(i, k) - a * H.fa(i, k)
        final = bal_k * (1.0 + i)
        total = a * k + final
        if b > 0:
            warn.append(f"{n:.4f} payments: {k} payments of {a:.2f} USD, then a final payment of {final:.2f} USD "
                        f"at payment {k + 1} (the remaining balance, which includes the {b:.2f} USD balloon); "
                        f"{k + 1} payments in total")
        else:
            warn.append(f"{n:.4f} payments: {k} full payments of {a:.2f} USD and a smaller final payment of "
                        f"{final:.2f} USD ({k + 1} payments in total)")
    else:
        total = a * n + b
    return {"payment": a, "principal": p, "annual_rate": H.pct(i * m), "number_of_payments": n,
            "term_months": n * 12.0 / m, "total_paid": total, "total_interest": total - p,
            "periodic_rate": H.pct(i), "_warnings": warn}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="loan_amortization_schedule",
    title="Loan amortization schedule (interest, principal, balance per payment), extra payments",
    description="Payment-by-payment table of a fixed-rate amortized loan: interest = balance x i, principal = "
                "payment - interest. An optional extra principal payment each period shortens the loan.",
    inputs=[Input("principal", "USD", "amount borrowed", gt=0, aliases=("loan_amount",)), _apr(), _term(), _ppy(),
            Input("extra_payment", "USD", "extra principal paid with every payment", min=0, default="0 USD",
                  default_note="no extra payment")],
    outputs=[Output("period", "1", "payment number", integer=True, many=True),
             Output("payment", "USD", "amount paid each period", many=True),
             Output("interest", "USD", "interest part of each payment", many=True),
             Output("principal_paid", "USD", "principal part of each payment", many=True),
             Output("balance", "USD", "balance after each payment", many=True),
             Output("regular_payment", "USD", "scheduled payment without the extra"),
             Output("number_of_payments", "1", "payments actually made", integer=True),
             Output("total_interest", "USD", "sum of interest"), Output("total_paid", "USD", "sum of payments")],
    formula=[("A = P (A/P,i,n), i = APR/m", BT_PA),
             "I_k = B_(k-1) i ; principal_k = min(A + extra, B_(k-1) + I_k) - I_k ; B_k = B_(k-1) - principal_k"],
    assumptions=["fixed rate; payments at the end of each period", "no rounding to cents",
                 "extra payment applied entirely to principal"],
    citations=[BT_PA],
    confidence="high",
    tags=["amortization schedule", "amortization table", "loan schedule", "principal and interest",
          "extra payment", "car loan", "mortgage"],
    golden=[
        Golden({"principal": "1000 USD", "annual_rate": "12 %", "term": "3 months"},
               {"period": [1, 2, 3], "interest": [10.0, 6.6997789, 3.3665556],
                "principal_paid": [330.0221115, 333.3223326, 336.6555559], "balance": [669.9778885, 336.6555559, 0.0],
                "regular_payment": 340.0221115, "number_of_payments": 3, "total_interest": 20.0663345},
               rel_tol=1e-7, abs_tol=1e-9,
               source="hand: i = 1 %, A = 1000*0.01*1.01^3/(1.01^3 - 1) = 340.02211; I1 = 10.00, B1 = 1000 - 330.02211 "
                      "= 669.97789; I2 = 6.69978, B2 = 336.65556; I3 = 3.36656, B3 = 0; total interest = 3*340.02211 - "
                      "1000 = 20.06633", kind="hand"),
        Golden({"principal": "10000 USD", "annual_rate": "10 %", "term": "3 yr", "payments_per_year": 1},
               {"interest": [1000.0, 697.8851964, 365.5589124], "regular_payment": 4021.148036}, rel_tol=1e-8,
               source="hand: A = 10000*(A/P,10%,3) = 4021.14804; I1 = 1000; B1 = 6978.85196; I2 = 697.88520; B2 = "
                      "3655.58912; I3 = 365.55891", kind="hand"),
        Golden({"principal": "1000 USD", "annual_rate": "12 %", "term": "3 months", "extra_payment": "100 USD"},
               {"payment": [440.0221115, 440.0221115, 137.0121115], "total_interest": 17.0563344}, rel_tol=1e-7,
               source="hand: pay 440.02211: B1 = 1000 + 10 - 440.02211 = 569.97789; B2 = 569.97789*1.01 - 440.02211 "
                      "= 135.65556; final = 135.65556*1.01 = 137.01211; interest = 10 + 5.69978 + 1.35656 = 17.05633",
               kind="hand"),
    ],
)
def loan_amortization_schedule(principal, annual_rate, term, payments_per_year, extra_payment):
    m = payments_per_year
    n = H.whole_periods(term, m)
    if n > _MAX_PERIODS:
        raise RangeError(f"{n} payments is more than the {_MAX_PERIODS} this schedule lists", field="term",
                         fix="use loan_payment for the totals of very long loans")
    i = annual_rate / m
    a = principal * H.ap(i, n)
    rows = _schedule(principal, i, a, extra_payment)
    return {"period": [r[0] for r in rows], "payment": [r[1] for r in rows], "interest": [r[2] for r in rows],
            "principal_paid": [r[3] for r in rows], "balance": [r[4] for r in rows], "regular_payment": a,
            "number_of_payments": len(rows), "total_interest": sum(r[2] for r in rows),
            "total_paid": sum(r[1] for r in rows)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="loan_balance_after_payments",
    title="Remaining loan balance / payoff amount after k payments (car or mortgage payoff)",
    description="Balance still owed on a fixed-rate amortized loan after a number of payments: B_k = P (1+i)^k - "
                "A ((1+i)^k - 1)/i, equal to the present value of the remaining payments. Also interest and "
                "principal paid so far.",
    inputs=[Input("principal", "USD", "original amount borrowed", gt=0, aliases=("loan_amount",)), _apr(), _term(),
            _ppy(), Input("payments_made", "1", "number of payments already made", integer=True, min=0,
                          max=3600, aliases=("k",))],
    outputs=[Output("remaining_balance", "USD", "balance owed right after payment k (payoff amount, before "
                                                "per-diem interest)"),
             Output("payment", "USD", "scheduled payment per period"),
             Output("interest_paid", "USD", "interest paid in the first k payments"),
             Output("principal_paid", "USD", "principal repaid in the first k payments"),
             Output("payments_remaining", "1", "payments left", integer=True)],
    formula=[("B_k = P (F/P,i,k) - A (F/A,i,k) = A (P/A,i,n-k)", BT_COMBINE),
             "interest paid = k A - (P - B_k)"],
    assumptions=["all scheduled payments made on time, no extra payments", "no rounding to cents",
                 "payoff quoted right after a payment (no accrued interest)"],
    citations=[BT_COMBINE, BT_FP, BT_AF],
    confidence="high",
    tags=["payoff amount", "remaining balance", "loan balance", "car payoff", "mortgage balance",
          "principal remaining"],
    golden=[
        Golden({"principal": "20000 USD", "annual_rate": "6 %", "term": "60 months", "payments_made": 24},
               {"remaining_balance": 12709.776660, "interest_paid": 1989.521395, "payments_remaining": 36},
               rel_tol=1e-8,
               source="hand: A = 386.65603; B_24 = PV of the 36 remaining payments = 386.65603*(P/A,0.5%,36) = "
                      "386.65603*32.871016 = 12709.7767; interest = 24*386.65603 - (20000 - 12709.7767) = 1989.5214",
               kind="hand"),
        Golden({"principal": "1000 USD", "annual_rate": "12 %", "term": "3 months", "payments_made": 1},
               {"remaining_balance": 669.9778885, "interest_paid": 10.0}, rel_tol=1e-8,
               source="hand: B_1 = 1000*1.01 - 340.02211 = 669.97789; interest = 1000*0.01 = 10", kind="hand"),
        Golden({"principal": "1000 USD", "annual_rate": "12 %", "term": "3 months", "payments_made": 4},
               raises="RangeError", source="4 payments made on a 3-payment loan -> refused", kind="hand"),
    ],
)
def loan_balance_after_payments(principal, annual_rate, term, payments_per_year, payments_made):
    m = payments_per_year
    n = H.whole_periods(term, m)
    k = payments_made
    if k > n:
        raise RangeError(f"payments_made = {k} exceeds the {n} payments of the loan", field="payments_made",
                         fix=f"give 0..{n}")
    i = annual_rate / m
    a = principal * H.ap(i, n)
    bal = 0.0 if k == n else a * H.pa(i, n - k)
    return {"remaining_balance": bal, "payment": a, "interest_paid": k * a - (principal - bal),
            "principal_paid": principal - bal, "payments_remaining": n - k}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="loan_payoff_extra_payment",
    title="Pay off a loan early: months and interest saved by extra payments or a lump sum",
    description="Starting from the current balance, simulates payoff with the regular payment and with an extra "
                "amount every period and/or a lump sum now, and reports payments, interest and time saved "
                "(car payoff, credit card, mortgage prepayment).",
    inputs=[Input("balance", "USD", "current loan balance", gt=0, aliases=("current_balance", "principal")),
            _apr(), Input("regular_payment", "USD", "current payment per period", gt=0, aliases=("payment",)),
            Input("extra_payment", "USD", "additional principal paid every period", min=0, default="0 USD",
                  default_note="no extra per-period payment"),
            Input("lump_sum", "USD", "one-time principal payment made now", min=0, default="0 USD",
                  default_note="no lump sum"),
            _ppy()],
    outputs=[Output("payments_without", "1", "payments left with the regular payment only", integer=True),
             Output("payments_with", "1", "payments left with the extra/lump-sum payments", integer=True),
             Output("payments_saved", "1", "payments_without - payments_with", integer=True),
             Output("interest_without", "USD", "interest still to pay with the regular payment only"),
             Output("interest_with", "USD", "interest still to pay with the extra payments"),
             Output("interest_saved", "USD", "interest_without - interest_with"),
             Output("time_saved", "month", "payments saved expressed in months"),
             Output("final_payment_with", "USD", "size of the last (partial) payment with the extra payments")],
    formula=["I_k = B_(k-1) i ; pay_k = min(A + extra, B_(k-1) + I_k) ; B_k = B_(k-1) + I_k - pay_k ; i = APR/m",
             ("closed form check: n = ln[A/(A - B i)] / ln(1+i)", BT_FIND_IN)],
    assumptions=["fixed rate", "payments at the end of each period", "no prepayment penalty",
                 "no rounding to cents"],
    citations=[BT_FIND_IN, BT_PA],
    constraints=[Constraint("lump_sum < balance", lambda v: v["lump_sum"] < v["balance"],
                            fix="a lump sum >= the balance pays the loan off immediately")],
    confidence="high",
    tags=["pay off loan early", "extra payment", "pay extra", "paying extra", "save interest", "how much interest "
          "will i save", "car payoff", "prepayment", "interest saved", "months saved", "lump sum",
          "credit card payoff", "debt payoff"],
    golden=[
        Golden({"balance": "10000 USD", "annual_rate": "12 %", "regular_payment": "300 USD",
                "extra_payment": "100 USD"},
               {"payments_without": 41, "payments_with": 29, "payments_saved": 12, "interest_without": 2224.952582,
                "interest_with": 1564.883703, "interest_saved": 660.068879, "time_saved": 12.0}, rel_tol=1e-7,
               source="hand: without: 40 payments of 300 + final B_40*1.01, B_40 = 10000*1.01^40 - 300*(1.01^40 - "
                      "1)/0.01 -> interest 2224.9526 (n = ln 1.5/ln 1.01 = 40.75 -> 41 payments); with 400: n = "
                      "ln(4/3)/ln 1.01 = 28.91 -> 29 payments, interest = 28*400 + B_28*1.01 - 10000 = 1564.8837",
               kind="hand"),
        Golden({"balance": "10000 USD", "annual_rate": "12 %", "regular_payment": "300 USD", "lump_sum": "2000 USD"},
               {"payments_with": 32, "interest_with": 1351.305072}, rel_tol=1e-7,
               source="hand: balance 8000 at 300/month: n = ln(300/(300 - 80))/ln 1.01 = 31.17 -> 32 payments; "
                      "interest = 31*300 + B_31*1.01 - 8000 = 1351.3051", kind="hand"),
        Golden({"balance": "10000 USD", "annual_rate": "12 %", "regular_payment": "100 USD"}, raises="RangeError",
               source="payment 100 equals the monthly interest 100 -> never paid off -> refused", kind="hand"),
    ],
)
def loan_payoff_extra_payment(balance, annual_rate, regular_payment, extra_payment, lump_sum, payments_per_year):
    i = annual_rate / payments_per_year
    if regular_payment <= balance * i:
        raise RangeError(f"the regular payment {regular_payment:.2f} USD does not exceed the interest per period "
                         f"{balance * i:.2f} USD: the loan is never paid off", field="regular_payment",
                         fix=f"pay more than {balance * i:.2f} USD per period")
    base = _schedule(balance, i, regular_payment, 0.0)
    fast = _schedule(balance - lump_sum, i, regular_payment, extra_payment)
    i0 = sum(r[2] for r in base)
    i1 = sum(r[2] for r in fast)
    saved = len(base) - len(fast)
    return {"payments_without": len(base), "payments_with": len(fast), "payments_saved": saved,
            "interest_without": i0, "interest_with": i1, "interest_saved": i0 - i1,
            "time_saved": saved * 12.0 / payments_per_year, "final_payment_with": fast[-1][1]}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="apr_with_fees",
    title="True APR of a loan including upfront fees (Truth in Lending actuarial APR)",
    description="The payment is set on the full loan amount at the note rate, but prepaid finance charges "
                "(origination fee, points) reduce the amount financed. The APR is the rate at which the payments "
                "repay the amount financed (Regulation Z actuarial method).",
    inputs=[Input("loan_amount", "USD", "loan amount on the note", gt=0, aliases=("principal",)),
            Input("fees", "USD", "prepaid finance charges deducted or paid at closing (origination, points)",
                  min=0, aliases=("prepaid_finance_charges", "points")),
            H.rate_input("note_rate", "contract (note) interest rate, nominal annual", soft_max=0.36,
                         aliases=("annual_rate", "rate")),
            _term(), _ppy()],
    outputs=[Output("payment", "USD", "payment per period on the loan amount at the note rate"),
             Output("amount_financed", "USD", "loan amount - prepaid finance charges"),
             Output("apr", "%", "annual percentage rate (actuarial)"),
             Output("finance_charge", "USD", "total of payments - amount financed")],
    formula=[("A = L (A/P, r/m, n)", BT_PA), ("L - fees = A (P/A, j, n) ; APR = m j", REGZ_J)],
    assumptions=["regular payment schedule with equal periods; first period of normal length",
                 "all fees are prepaid finance charges", "APR not rounded (Reg Z tolerance is 1/8 %)"],
    citations=[REGZ_J, BT_PA],
    constraints=[Constraint("fees < loan_amount", lambda v: v["fees"] < v["loan_amount"])],
    confidence="high",
    tags=["apr", "true apr", "loan fees", "origination fee", "points", "truth in lending", "regulation z",
          "finance charge"],
    golden=[
        Golden({"loan_amount": "10000 USD", "fees": "300 USD", "note_rate": "6 %", "term": "36 months"},
               {"payment": 304.2193745, "amount_financed": 9700.0, "apr": 8.0573353, "finance_charge": 1251.897483},
               rel_tol=1e-7,
               source="hand: A = 10000*(A/P,0.5%,36) = 304.21937; j solves 9700 = 304.21937*(P/A,j,36): j = "
                      "0.671445 %/month (check: (P/A) = 31.8850 -> 9700.0); APR = 12*0.671445 = 8.05734 %; finance "
                      "charge = 36*304.21937 - 9700 = 1251.8975", kind="hand"),
        Golden({"loan_amount": "10000 USD", "fees": "0 USD", "note_rate": "6 %", "term": "36 months"},
               {"apr": 6.0}, rel_tol=1e-8, source="hand: no fees -> APR = note rate = 6 %", kind="hand"),
    ],
)
def apr_with_fees(loan_amount, fees, note_rate, term, payments_per_year):
    m = payments_per_year
    n = H.whole_periods(term, m)
    a = loan_amount * H.ap(note_rate / m, n)
    af_ = loan_amount - fees
    if a * H.pa(2.0, n) > af_:
        raise RangeError("the fees are so large that the APR exceeds 200 % per payment period", field="fees",
                         fix="check the fees and the loan amount")
    j = H.bisect(lambda x: a * H.pa(x, n) - af_, 0.0, 2.0)
    return {"payment": a, "amount_financed": af_, "apr": H.pct(m * j), "finance_charge": a * n - af_}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="savings_goal",
    title="Savings goal / sinking fund: future value of deposits, or deposit needed for a target",
    description="Future value of an initial deposit plus regular deposits at a nominal annual rate compounded "
                "each deposit period, or the regular deposit needed to reach a target amount. Give exactly one "
                "of periodic_deposit or target.",
    inputs=[H.rate_input("annual_rate", "nominal annual interest rate (compounded each deposit period)",
                         soft_max=0.3, aliases=("rate",)),
            Input("years", "yr", "saving period", gt=0, max="100 yr", aliases=("term", "time")),
            Input("periodic_deposit", "USD", "deposit each period", optional=True, min=0, aliases=("deposit",)),
            Input("target", "USD", "amount wanted at the end", optional=True, gt=0, aliases=("goal",)),
            Input("initial_deposit", "USD", "amount in the account at the start", min=0, default="0 USD",
                  default_note="start from zero"),
            Input("deposits_per_year", "1", "deposits per year", integer=True, min=1, max=365, default=12,
                  default_note="monthly deposits"),
            Input("timing", description="when deposits are made", choices=H.TIMING, default="end",
                  default_note="ordinary annuity (deposit at the end of each period)")],
    outputs=[Output("future_value", "USD", "balance at the end"),
             Output("periodic_deposit", "USD", "deposit per period"),
             Output("total_deposited", "USD", "initial + all periodic deposits"),
             Output("interest_earned", "USD", "future value - total deposited")],
    formula=[("F = P0 (F/P,i,n) + D (F/A,i,n) (1 + i b) ; i = r/m, n = years m", BT_AF),
             ("D = [F - P0 (F/P,i,n)] (A/F,i,n) / (1 + i b)", BT_AF)],
    assumptions=["constant rate; compounding period = deposit period", "no taxes or fees"],
    citations=[BT_AF, BT_FP],
    constraints=[Constraint.exactly(1, ["periodic_deposit", "target"])],
    confidence="high",
    tags=["savings", "savings goal", "sinking fund", "future value of annuity", "retirement", "monthly deposit",
          "how much to save"],
    golden=[
        Golden({"annual_rate": "6 %", "years": "10 yr", "periodic_deposit": "100 USD"},
               {"future_value": 16387.934681, "total_deposited": 12000.0, "interest_earned": 4387.934681},
               rel_tol=1e-8, source="hand: 100*(1.005^120 - 1)/0.005 = 16387.9347", kind="hand"),
        Golden({"annual_rate": "6 %", "years": "10 yr", "periodic_deposit": "100 USD", "timing": "beginning"},
               {"future_value": 16469.874354}, rel_tol=1e-8, source="hand: 16387.9347*1.005 = 16469.8744",
               kind="hand"),
        Golden({"annual_rate": "5 %", "years": "5 yr", "target": "10000 USD"}, {"periodic_deposit": 147.0456698},
               rel_tol=1e-8, source="hand: i = 0.05/12; D = 10000*i/((1+i)^60 - 1) = 147.04567 USD", kind="hand"),
        Golden({"annual_rate": "7 %", "years": "20 yr", "periodic_deposit": "200 USD", "initial_deposit": "5000 USD"},
               {"future_value": 124379.02621}, rel_tol=1e-8,
               source="hand: 5000*(1+0.07/12)^240 + 200*((1+0.07/12)^240 - 1)/(0.07/12) = 124379.0262", kind="hand"),
    ],
)
def savings_goal(annual_rate, years, periodic_deposit, target, initial_deposit, deposits_per_year, timing):
    m = deposits_per_year
    n = H.whole_periods(years, m, "years")
    i = annual_rate / m
    k = H.annuity_due(i, timing == "beginning")
    grown = initial_deposit * H.fp(i, n)
    warn = []
    if periodic_deposit is None:
        d = (target - grown) / (H.fa(i, n) * k)
        if d < 0:
            warn.append("the initial deposit alone exceeds the target; no periodic deposit is needed")
            d = 0.0
    else:
        d = periodic_deposit
    fv = grown + d * H.fa(i, n) * k
    dep = initial_deposit + d * n
    return {"future_value": fv, "periodic_deposit": d, "total_deposited": dep, "interest_earned": fv - dep,
            "_warnings": warn}
