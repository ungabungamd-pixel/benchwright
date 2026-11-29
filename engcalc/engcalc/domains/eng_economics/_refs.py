"""Shared citations for the eng_economics domain (one Citation per source).

Verification status (so a reviewer knows what was checked, 2026-11):
- Blank & Tarquin, Engineering Economy 7e: every section number/title used below was checked against the
  publisher's table of contents (McGraw-Hill front matter PDF, URL in BT7_TOC). Equation numbers were NOT
  checked, so locators stop at section level. The formulas are the standard textbook relations and each
  calculator's goldens re-derive them independently (series sums, inverse problems).
- IRS Publication 946 (2025): Tables A-1 to A-5 and A-7a were extracted digit by digit from the IRS PDF
  (irs.gov/pub/irs-pdf/p946.pdf); every A-1..A-5 column sums to 100.00 %. Table B-1 rows were read from the
  same PDF. The worked examples (7-year office furniture worksheet; mid-quarter Example 2; nonresidential real
  property Example 1) and the convention rules were read from the HTML edition (irs.gov/publications/p946).
- IRS passenger-automobile depreciation limits (Pub 946 (2025) ch. 5 and Pub 463 (2025) ch. 4): limit tables,
  definitions, worksheet and the unrecovered-basis examples read from the HTML editions (2026-11). The two
  publications disagree on the 2020 no-allowance year-1 limit (Pub 946 footnote 5 = $10,200 vs Pub 463 $10,100
  in two tables); $10,100 is used. Pub 946's own 2019-car example (allowed = limit in year 6) conflicts with its
  worksheet; Pub 463's 2019-car example follows the worksheet (lesser of limit and table amount) and is used.
- IRS standard mileage rates: read from irs.gov/tax-professionals/standard-mileage-rates (2026-11).
- Regulation Z Appendix J: the page was fetched; its equations are images, so only the general statement
  (actuarial method, APR = unit-period rate x unit-periods per year) is relied on.
- GAO-20-195G Appendix VII (learning curves, unit and cumulative-average formulations, the $1,000 / 80 % worked
  example): read from the PDF text (2026-11).
- Wright (1936), Harris (1913), Horngren 15e Ch. 3 and Nahmias & Olsen 7e: bibliographic data from memory /
  catalogue listings; locators are chapter level and were not re-read. The formulas they back are exact
  definitions of the stated models.
"""
from __future__ import annotations

from engcalc.core import cite

# ---- Blank & Tarquin, Engineering Economy, 7th ed. ---------------------------------------------------------
BT7 = "L. Blank, A. Tarquin, Engineering Economy, 7th ed., McGraw-Hill (2012)"
BT7_TOC = "https://highered.mheducation.com/sites/dl/free/0073376302/907815/TOC.pdf"


def bt(locator: str, note: str = ""):
    """Citation into Blank & Tarquin 7e at section level (section titles verified against the TOC)."""
    return cite(BT7, locator, url=BT7_TOC, note=note)


BT_SIMPLE = bt("Sec. 1.8 'Simple and Compound Interest'")
BT_ROR = bt("Sec. 1.4 'Interest Rate and Rate of Return'")
BT_FP = bt("Sec. 2.1 'Single-Amount Factors (F/P and P/F)'")
BT_PA = bt("Sec. 2.2 'Uniform-Series Present Worth Factor and Capital Recovery Factor (P/A and A/P)'")
BT_AF = bt("Sec. 2.3 'Sinking Fund Factor and Uniform-Series Compound Amount Factor (A/F and F/A)'")
BT_GRAD = bt("Sec. 2.5 'Arithmetic Gradient Factors (P/G and A/G)'")
BT_GEOM = bt("Sec. 2.6 'Geometric Gradient Series Factors'")
BT_FIND_IN = bt("Sec. 2.7 'Determining i or n for Known Cash Flow Values'")
BT_COMBINE = bt("Sec. 3.2 'Calculations Involving Uniform Series and Randomly Placed Single Amounts'")
BT_EFF = bt("Sec. 4.1-4.3 'Nominal and Effective Interest Rate Statements', 'Effective Annual Interest Rates', "
            "'Effective Interest Rates for Any Time Period'")
BT_CONT = bt("Sec. 4.8 'Effective Interest Rate for Continuous Compounding'")
BT_PW = bt("Sec. 5.2 'Present Worth Analysis of Equal-Life Alternatives'; Sec. 5.4 'Future Worth Analysis'")
BT_CAPCOST = bt("Sec. 5.5 'Capitalized Cost Analysis'; Sec. 6.4 'AW of a Permanent Investment'")
BT_CR = bt("Sec. 6.2 'Calculation of Capital Recovery and AW Values'")
BT_AW = bt("Sec. 6.3 'Evaluating Alternatives by Annual Worth Analysis'")
BT_LCC = bt("Sec. 6.5 'Life-Cycle Cost Analysis'")
BT_IRR = bt("Sec. 7.2 'Rate of Return Calculation Using a PW or AW Relation'; Sec. 7.4 'Multiple Rate of Return "
            "Values'")
BT_MIRR = bt("Sec. 7.5 'Techniques to Remove Multiple Rates of Return' (modified ROR approach)")
BT_BOND = bt("Sec. 7.6 'Rate of Return of a Bond Investment'")
BT_INCR = bt("Sec. 8.2 'Calculation of Incremental Cash Flows for ROR Analysis'; Sec. 8.3 'Interpretation of "
             "Rate of Return on the Extra Investment'")
BT_BC = bt("Sec. 9.2 'Benefit/Cost Analysis of a Single Project'")
BT_WACC = bt("Sec. 10.2 'Debt-Equity Mix and Weighted Average Cost of Capital'; Sec. 10.3 'Determination of the "
             "Cost of Debt Capital'")
BT_MAA = bt("Sec. 10.6 'Multiple-Attribute Analysis: Identification and Importance of Each Attribute'; Sec. 10.7 "
            "'Evaluation Measure for Multiple Attributes'")
BT_ESL = bt("Sec. 11.2 'Economic Service Life'")
BT_BE = bt("Sec. 13.1 'Breakeven Analysis for a Single Project'")
BT_BE2 = bt("Sec. 13.2 'Breakeven Analysis Between Two Alternatives'")
BT_PAYBACK = bt("Sec. 13.3 'Payback Analysis'")
BT_INFL = bt("Sec. 14.1 'Understanding the Impact of Inflation'; Sec. 14.2-14.3 (PW and FW adjusted for "
             "inflation)")
BT_UNIT = bt("Sec. 15.1 'Understanding How Cost Estimation Is Accomplished'; Sec. 15.2 'Unit Method'")
BT_INDEX = bt("Sec. 15.3 'Cost Indexes'")
BT_CAPACITY = bt("Sec. 15.4 'Cost Estimating Relationships: Cost-Capacity Equations'")
BT_SENS = bt("Sec. 18.1 'Determining Sensitivity to Parameter Variation'")
BT_EV = bt("Sec. 18.3 'Estimate Variability and the Expected Value'; Sec. 19.4 'Expected Value and Standard "
           "Deviation'")
BT_SL = bt("Sec. 16.1 'Depreciation Terminology'; Sec. 16.2 'Straight Line (SL) Depreciation'")
BT_DB = bt("Sec. 16.3 'Declining Balance (DB) and Double Declining Balance (DDB) Depreciation'; App. 16A.2 "
           "'Switching between Depreciation Methods'")
BT_SYD = bt("App. 16A.1 'Sum-of-Year Digits (SYD) and Unit-of-Production (UOP) Depreciation'")
BT_MACRS = bt("Sec. 16.4 'Modified Accelerated Cost Recovery System (MACRS)'; Sec. 16.5 'Determining the MACRS "
              "Recovery Period'")
BT_TAX = bt("Sec. 17.1 'Income Tax Terminology and Basic Relations'; Sec. 17.2 'Calculation of Cash Flow after "
            "Taxes'")
BT_RECAPTURE = bt("Sec. 17.4 'Depreciation Recapture and Capital Gains (Losses)'")

# ---- IRS ---------------------------------------------------------------------------------------------------
IRS946 = "Internal Revenue Service, Publication 946 (2025), How To Depreciate Property"
IRS946_URL = "https://www.irs.gov/publications/p946"
IRS_A1_A5 = cite(IRS946, "Appendix A, Tables A-1 (half-year convention) and A-2 to A-5 (mid-quarter convention, "
                         "placed in service in quarters 1-4): 3-, 5-, 7-, 10-, 15- and 20-year property",
                 url=IRS946_URL)
IRS_A7A = cite(IRS946, "Appendix A, Table A-7a (nonresidential real property, mid-month convention, straight "
                       "line, 39 years)", url=IRS946_URL)
IRS_B1 = cite(IRS946, "Appendix B, Table B-1 (Table of Class Lives and Recovery Periods: specific depreciable "
                      "assets used in all business activities) and Table B-2 (asset class 37.11)", url=IRS946_URL)
IRS_CONV = cite(IRS946, "Ch. 4 'Figuring Depreciation Under MACRS': 'Which Convention Applies?' (half-year; "
                        "mid-quarter if bases placed in service in the last 3 months are more than 40 % of the "
                        "year's total) and 'Using the MACRS Percentage Tables' (rates apply to the unadjusted "
                        "basis)", url=IRS946_URL)
IRS_AUTO = cite(IRS946, "Ch. 5 'Additional Rules for Listed Property': 'Passenger Automobiles' (4 wheels, 6,000 lb "
                        "GVWR or less, exclusions), 'What Is the Business-Use Requirement?' (more than 50 % business "
                        "use, else ADS straight line), 'Do the Passenger Automobile Limits Apply?' (limits by year "
                        "placed in service, reduced by the business-use share), 'Depreciation Worksheet for "
                        "Passenger Automobiles' (deduction = lesser of the limit and the table amount) and "
                        "'Deductions After the Recovery Period'", url=IRS946_URL)
IRS463 = "Internal Revenue Service, Publication 463 (2025), Travel, Gift, and Car Expenses"
IRS463_AUTO = cite(IRS463, "Ch. 4 'Transportation', 'Depreciation Limits' (limit tables; 'Reduction for personal "
                           "use'; 'Car used less than full year': limits are not reduced) and 'Deductions in years "
                           "after the recovery period' (unrecovered basis, April 2019 $61,500 car Example)",
                   url="https://www.irs.gov/publications/p463")
IRS_MILEAGE = cite("Internal Revenue Service, Standard mileage rates (web page, rates for 2011 to 2026)",
                   "table 'Mileage rates for all years (cents/mile)'",
                   url="https://www.irs.gov/tax-professionals/standard-mileage-rates")

# ---- Regulation Z (Truth in Lending) ------------------------------------------------------------------------
REGZ_J = cite("Consumer Financial Protection Bureau, Regulation Z (Truth in Lending), 12 CFR Part 1026, "
              "Appendix J - Annual Percentage Rate Computations for Closed-End Credit Transactions (2011)",
              "par. (b) actuarial method: APR = unit-period rate x number of unit-periods in a year; amount "
              "financed = present value of the payments at the unit-period rate",
              url="https://www.consumerfinance.gov/rules-policy/regulations/1026/j/")

# ---- other sources -----------------------------------------------------------------------------------------
WRIGHT1936 = cite("T. P. Wright, Factors Affecting the Cost of Airplanes, Journal of the Aeronautical Sciences "
                  "3(4), 122-128 (1936)", "whole paper (log-linear 80 % learning curve of cumulative average "
                                          "cost vs cumulative quantity)")
GAO_LC = cite("U.S. Government Accountability Office, Cost Estimating and Assessment Guide: Best Practices for "
               "Developing and Managing Program Costs, GAO-20-195G (2020)",
               "Appendix VII 'Learning Curve Analysis' (pp. 378-380): 'Unit Formulation' (Y = A X^b, Y = cost of "
               "the Xth unit, b = ln(slope)/ln 2; example T1 = $1,000, 80 %: units 2, 3, 4 = $800, $702, $640) and "
               "'Cumulative Average Formulation' (same form, Y = cumulative average of the first X units; Wright "
               "1936)", url="https://www.gao.gov/products/gao-20-195g",
               note="PDF text read 2026-11 (copy hosted at energy.gov/sites/default/files/2024-08/gao-20-195g.pdf)")
HARRIS1913 = cite("F. W. Harris, How Many Parts to Make at Once, Factory, The Magazine of Management 10(2), "
                  "135-136, 152 (1913)", "whole paper (economic lot size Q = sqrt(2 D S / H))")
NAHMIAS7 = cite("S. Nahmias, T. L. Olsen, Production and Operations Analysis, 7th ed., Waveland Press (2015)",
                "Ch. 4 (inventory control subject to known demand: EOQ; quantity discount models, all-units "
                "discounts)", note="chapter-level locator, not re-read for this port")
HORNGREN15 = cite("C. T. Horngren, S. M. Datar, M. V. Rajan, Cost Accounting: A Managerial Emphasis, 15th ed., "
                  "Pearson (2015)", "Ch. 3 'Cost-Volume-Profit Analysis' (contribution margin, breakeven "
                                    "point, target operating income, margin of safety)")
SI_BROCHURE = cite("BIPM, The International System of Units (SI Brochure), 9th ed. (2019)",
                   "Sec. 2.3.4 and Table 8 (hour, day; energy = power x time)",
                   url="https://www.bipm.org/en/publications/si-brochure")
