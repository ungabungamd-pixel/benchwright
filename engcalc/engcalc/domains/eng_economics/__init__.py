"""eng_economics domain: engineering economics and personal/project finance.

Modules (all imported automatically):
    _refs.py          shared citations (one Citation per source) and what was verified
    _helpers.py       interest factors, root finding, period counting (no calculators)
    interest.py       compound-interest factors and factor tables, single sums (discrete and continuous),
                      signed TVM solver, nominal/effective rates, simple interest, doubling time,
                      arithmetic/geometric gradients, perpetuities (capitalized cost)
    cashflow.py       NPV/PW, FW, AW, NPV profile, IRR (all roots), MIRR, incremental IRR, payback (simple and
                      discounted), capital recovery, annual-worth comparison of alternatives, economic service
                      life, benefit/cost ratio, bonds (price/yield), WACC, ROI/CAGR, expected value under risk
    loans.py          amortized loan payment (solve for payment/principal/rate/term, balloon), amortization
                      schedule, remaining balance / payoff amount, extra-payment payoff, APR with fees
                      (Regulation Z actuarial), savings goal / sinking fund
    inflation.py      Fisher relation (market/real/inflation rates), constant vs then-current dollars,
                      cost-index escalation
    costs.py          break-even (CVP), profit at volume, two-alternative break-even (make vs buy), markup and
                      margin, BOM cost roll-up with attrition and NRE, volume price breaks, learning curve,
                      cost-capacity (six-tenths) scaling, EOQ, total cost of ownership, energy running cost,
                      IRS standard mileage deduction, weighted decision matrix, unit-price comparison
    depreciation.py   straight line, declining balance (with switch to SL), SYD, units of production, MACRS
                      GDS (half-year and mid-quarter, IRS Pub 946 Tables A-1..A-5) with the Sec. 280F
                      passenger-car limits (Pub 946 ch. 5 / Pub 463 ch. 4), MACRS 39-year
                      nonresidential real property (Table A-7a), mid-quarter 40 % test, asset-class lookup
                      (Table B-1), after-tax cash flow, combined tax rate, gain/recapture on sale
    tables/*.json     macrs_gds_percentages, macrs_nonresidential_39yr, macrs_asset_classes,
                      irs_standard_mileage_rates, passenger_auto_depreciation_limits

Conventions used by every calculator here:
- Money is USD (no exchange rates). Interest rates are dimensionless inputs: pass '6.5 %' (or the fraction
  0.065). A bare 6.5 is refused with a hint, because it would mean 650 %.
- Per-period rates and period counts are used where the textbook method uses them (factors, NPV, IRR);
  consumer loans use an annual percentage rate (APR) and a term with a time unit ('60 months', '5 yr').
"""

DOMAIN_INFO = {
    "title": "Engineering economics and finance",
    "description": "Time value of money (interest factors F/P, P/F, A/P, P/A, A/F, F/A, P/G, A/G; single sums; "
                   "annuities; TVM solver; nominal vs effective rates; continuous compounding), NPV/IRR/MIRR, "
                   "NPV sensitivity, payback, annual worth, capital recovery, economic service life, "
                   "benefit/cost, bonds, WACC, ROI/CAGR, expected value under risk, loans (car payment, "
                   "amortization schedule, payoff amount, extra payments, APR with fees), savings goals, "
                   "inflation, depreciation (straight line, DDB, SYD, units of production, IRS MACRS tables), "
                   "after-tax cash flow, break-even and make-vs-buy, markup and margin, BOM cost roll-up with "
                   "volume price breaks, learning curves, cost scaling, EOQ, total cost of ownership, energy "
                   "running cost, IRS mileage rates, weighted decision matrix, unit-price comparison.",
}
