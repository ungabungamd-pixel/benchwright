"""Depreciation (SL, DB/DDB with switch, SYD, units of production, IRS MACRS tables) and after-tax relations
(Blank & Tarquin 7e Ch. 16-17; IRS Publication 946 (2025))."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, InputError, Output, RangeError, calculator, get_table

from . import _helpers as H
from ._refs import (BT_DB, BT_MACRS, BT_RECAPTURE, BT_SL, BT_SYD, BT_TAX, IRS463_AUTO, IRS_A1_A5, IRS_A7A,
                    IRS_AUTO, IRS_B1, IRS_CONV)

_MACRS = "eng_economics.macrs_gds_percentages"
_ASSETS = "eng_economics.macrs_asset_classes"
_REAL39 = "eng_economics.macrs_nonresidential_39yr"
_AUTO = "eng_economics.passenger_auto_depreciation_limits"


def _cost(name="cost"):
    return Input(name, "USD", "first cost / basis B of the asset (price + installation)", gt=0,
                 aliases=("basis", "first_cost"))


def _salvage():
    return Input("salvage_value", "USD", "estimated salvage value S at the end of the life", min=0, default="0 USD",
                 default_note="depreciate to zero", aliases=("salvage", "s"))


def _life():
    return Input("life", "1", "recovery period / useful life n in years", integer=True, min=1, max=100,
                 aliases=("n", "years"))


def _sched_out():
    """Fresh schedule Output objects for each calculator (Output instances are filled in by the Calculator)."""
    return [Output("year", "1", "year number", integer=True, many=True),
            Output("depreciation", "USD", "depreciation charge in each year", many=True),
            Output("book_value", "USD", "book value at the end of each year", many=True)]
_SALV_C = Constraint("salvage_value <= cost", lambda v: v["salvage_value"] <= v["cost"],
                     fix="salvage value cannot exceed the first cost")


def _sched(charges, cost):
    bv, out = cost, []
    for d in charges:
        bv -= d
        out.append(bv)
    return {"year": list(range(1, len(charges) + 1)), "depreciation": list(charges), "book_value": out}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="depreciation_straight_line",
    title="Straight-line depreciation schedule (annual charge and book value)",
    description="Equal depreciation each year: D = (B - S)/n, book value BV_t = B - t D.",
    inputs=[_cost(), _salvage(), _life()],
    outputs=[Output("annual_depreciation", "USD", "depreciation per year (B - S)/n"),
             Output("rate", "%", "straight-line rate 1/n")] + _sched_out(),
    formula=[("D_t = (B - S)/n ; d = 1/n ; BV_t = B - t D_t", BT_SL)],
    assumptions=["book (not tax) depreciation; full-year charges, no partial first year"],
    citations=[BT_SL],
    constraints=[_SALV_C],
    confidence="high",
    tags=["depreciation", "straight line", "book value", "sl depreciation"],
    golden=[
        Golden({"cost": "50000 USD", "salvage_value": "10000 USD", "life": 5},
               {"annual_depreciation": 8000.0, "rate": 20.0,
                "book_value": [42000.0, 34000.0, 26000.0, 18000.0, 10000.0]},
               rel_tol=1e-12, source="hand: D = (50000 - 10000)/5 = 8000; BV = 50000 - 8000 t", kind="hand"),
        Golden({"cost": "1200 USD", "life": 3},
               {"depreciation": [400.0, 400.0, 400.0], "book_value": [800.0, 400.0, 0.0]},
               rel_tol=1e-12, abs_tol=1e-9, source="hand: 1200/3 = 400 per year", kind="hand"),
    ],
)
def depreciation_straight_line(cost, salvage_value, life):
    d = (cost - salvage_value) / life
    return {"annual_depreciation": d, "rate": H.pct(1.0 / life), **_sched([d] * life, cost)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="depreciation_declining_balance",
    title="Declining balance / double declining balance (DDB) depreciation, optional switch to SL",
    description="D_t = d BV_(t-1) with d = factor/n (factor 2 = DDB, 1.5 = 150 % DB). Book value never goes "
                "below salvage. With switch_to_straight_line the charge each year is the larger of DB and "
                "straight line on the remaining book value over the remaining life.",
    inputs=[_cost(), _salvage(), _life(),
            Input("factor", "1", "declining-balance factor (2 = 200 % / DDB, 1.5 = 150 %)", gt=1, max=2, default=2,
                  default_note="double declining balance (200 %)", range_note="DB factors used in practice are "
                                                                              "1.25 to 2 (2 = DDB)"),
            Input("switch_to_straight_line", "bool", "switch to SL when it gives the larger charge", default=True,
                  default_note="switch as MACRS does (B&T 7e App. 16A.2)")],
    outputs=[Output("rate", "%", "DB rate d = factor/n"), Output("total_depreciation", "USD", "sum of charges")]
    + _sched_out(),
    formula=[("d = factor / n ; D_t = d BV_(t-1)", BT_DB),
             ("with switch: D_t = max(d BV_(t-1), (BV_(t-1) - S)/(n - t + 1))", BT_DB),
             "D_t limited so that BV_t >= S"],
    assumptions=["full-year charges (no half-year convention; use depreciation_macrs for US tax)",
                 "without the switch, BV may stay above S at the end of the life"],
    citations=[BT_DB],
    constraints=[_SALV_C],
    confidence="high",
    tags=["declining balance", "double declining balance", "ddb", "150% declining balance", "accelerated "
                                                                                            "depreciation"],
    golden=[
        Golden({"cost": "10000 USD", "life": 5},
               {"depreciation": [4000.0, 2400.0, 1440.0, 1080.0, 1080.0],
                "book_value": [6000.0, 3600.0, 2160.0, 1080.0, 0.0], "rate": 40.0}, rel_tol=1e-12, abs_tol=1e-9,
               source="hand: d = 2/5 = 0.4: 4000, 2400, 1440; year 4: DB 864 < SL 2160/2 = 1080 -> switch; year 5: "
                      "1080 -> BV 0", kind="hand"),
        Golden({"cost": "10000 USD", "life": 5, "switch_to_straight_line": False},
               {"depreciation": [4000.0, 2400.0, 1440.0, 864.0, 518.4],
                "book_value": [6000.0, 3600.0, 2160.0, 1296.0, 777.6]},
               rel_tol=1e-12, source="hand: D_t = 0.4*BV: 4000, 2400, 1440, 864, 518.4; BV_5 = 777.6", kind="hand"),
        Golden({"cost": "10000 USD", "salvage_value": "1000 USD", "life": 5, "switch_to_straight_line": False},
               {"depreciation": [4000.0, 2400.0, 1440.0, 864.0, 296.0], "total_depreciation": 9000.0},
               rel_tol=1e-12, source="hand: year 5 DB 518.4 would take BV to 777.6 < S = 1000, so D_5 = 1296 - 1000 = "
                                     "296", kind="hand"),
    ],
)
def depreciation_declining_balance(cost, salvage_value, life, factor, switch_to_straight_line):
    d = factor / life
    bv, charges = cost, []
    for t in range(1, life + 1):
        c = d * bv
        if switch_to_straight_line:
            c = max(c, (bv - salvage_value) / (life - t + 1))
        c = min(c, max(bv - salvage_value, 0.0))
        charges.append(c)
        bv -= c
    return {"rate": H.pct(d), "total_depreciation": sum(charges), **_sched(charges, cost)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="depreciation_sum_of_years_digits",
    title="Sum-of-years-digits (SYD) depreciation schedule",
    description="D_t = (n - t + 1)/SUM x (B - S) with SUM = n(n+1)/2: an accelerated method with linearly "
                "decreasing charges.",
    inputs=[_cost(), _salvage(), _life()],
    outputs=[Output("sum_of_digits", "1", "SUM = n(n+1)/2")] + _sched_out(),
    formula=[("D_t = (n - t + 1)/SUM (B - S) ; SUM = n(n+1)/2", BT_SYD)],
    assumptions=["full-year charges"],
    citations=[BT_SYD],
    constraints=[_SALV_C],
    confidence="high",
    tags=["sum of years digits", "syd", "accelerated depreciation"],
    golden=[
        Golden({"cost": "10000 USD", "salvage_value": "1000 USD", "life": 5},
               {"sum_of_digits": 15.0, "depreciation": [3000.0, 2400.0, 1800.0, 1200.0, 600.0],
                "book_value": [7000.0, 4600.0, 2800.0, 1600.0, 1000.0]}, rel_tol=1e-12,
               source="hand: SUM = 15; D = 9000*(5, 4, 3, 2, 1)/15 = 3000, 2400, 1800, 1200, 600", kind="hand"),
        Golden({"cost": "600 USD", "life": 3}, {"depreciation": [300.0, 200.0, 100.0]}, rel_tol=1e-12,
               source="hand: SUM = 6; D = 600*(3, 2, 1)/6 = 300, 200, 100", kind="hand"),
    ],
)
def depreciation_sum_of_years_digits(cost, salvage_value, life):
    s = life * (life + 1) / 2.0
    charges = [(life - t + 1) / s * (cost - salvage_value) for t in range(1, life + 1)]
    return {"sum_of_digits": s, **_sched(charges, cost)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="depreciation_units_of_production",
    title="Units-of-production depreciation (by machine hours, parts made, miles driven)",
    description="Depreciation proportional to use: D_t = (B - S) x units used in period t / lifetime units. For "
                "a 3D printer or CNC: lifetime print hours; for a vehicle: lifetime miles.",
    inputs=[_cost(), _salvage(),
            Input("lifetime_units", "1", "expected total units of use over the life (hours, parts, miles) as a "
                                         "plain number", gt=0),
            Input("units_per_period", "1", "units used in each period, same counting unit", many=True, min=0,
                  min_items=1, max_items=200)],
    outputs=[Output("rate_per_unit", "USD", "depreciation per unit of use (B - S)/U")] + _sched_out(),
    formula=[("D_t = (B - S) u_t / U", BT_SYD)],
    assumptions=["value is consumed in proportion to use", "units counted in the same unit as lifetime_units"],
    citations=[BT_SYD],
    constraints=[_SALV_C,
                 Constraint("sum(units_per_period) <= lifetime_units",
                            lambda v: sum(v["units_per_period"]) <= v["lifetime_units"] * (1 + 1e-12),
                            fix="the usage listed exceeds the lifetime units: raise lifetime_units or stop the list "
                                "when the asset is fully depreciated")],
    confidence="high",
    tags=["units of production", "uop", "usage depreciation", "machine hours", "depreciation per hour",
          "depreciation per mile"],
    golden=[
        Golden({"cost": "50000 USD", "salvage_value": "5000 USD", "lifetime_units": 100000,
                "units_per_period": [20000, 30000, 25000]},
               {"rate_per_unit": 0.45, "depreciation": [9000.0, 13500.0, 11250.0],
                "book_value": [41000.0, 27500.0, 16250.0]}, rel_tol=1e-12,
               source="hand: (50000 - 5000)/100000 = 0.45 USD/unit; 0.45*20000 = 9000, *30000 = 13500, *25000 = 11250",
               kind="hand"),
        Golden({"cost": "800 USD", "lifetime_units": 4000, "units_per_period": [1000]}, {"depreciation": [200.0]},
               rel_tol=1e-12, source="hand: 800/4000 = 0.2 USD per print hour; 1000 h -> 200 USD", kind="hand"),
        Golden({"cost": "800 USD", "lifetime_units": 4000, "units_per_period": [3000, 2000]}, raises="InputError",
               source="5000 units used > 4000 lifetime units -> refused", kind="hand"),
    ],
)
def depreciation_units_of_production(cost, salvage_value, lifetime_units, units_per_period):
    r = (cost - salvage_value) / lifetime_units
    return {"rate_per_unit": r, **_sched([r * u for u in units_per_period], cost)}


# ------------------------------------------------------------------------------------------------------------
_CONVENTIONS = {"half_year": "half-year convention (Table A-1): the default",
                "mid_quarter_q1": "mid-quarter, placed in service in the 1st quarter (Table A-2)",
                "mid_quarter_q2": "mid-quarter, 2nd quarter (Table A-3)",
                "mid_quarter_q3": "mid-quarter, 3rd quarter (Table A-4)",
                "mid_quarter_q4": "mid-quarter, 4th quarter (Table A-5)"}


_PASSENGER = {"yes": "a passenger automobile: a car, or a truck or van rated 6,000 lb gross vehicle weight or "
                     "less (electric cars included); the yearly deduction is capped by Sec. 280F (IRS Pub 946 ch. 5)",
              "no": "not a passenger automobile: not a car/light truck, or a vehicle over 6,000 lb GVWR, a taxi or "
                    "other vehicle used to carry persons/property for hire, an ambulance/hearse used in the "
                    "business, a qualified nonpersonal-use truck/van, or a car held for leasing by a business "
                    "regularly leasing cars"}
_VEHICLE_ASSETS = ("automobiles_taxis", "light_general_purpose_trucks")
_LIMIT_COLS = ("year_1", "year_2", "year_3", "year_4_and_later")
_AUTO_YEARS = range(2018, 2026)


def _auto_limits(placed_in_service_year):
    """Sec. 280F limits (100 % business use, no special allowance) for recovery years 1, 2, 3 and 4+."""
    row = get_table(_AUTO).row({"placed_in_service_year": placed_in_service_year})
    return [float(row[c]) for c in _LIMIT_COLS]


def _lowest_auto_limits():
    """Smallest limit of each recovery-year column over the table years (for the 'is this a car?' warning)."""
    rows = [_auto_limits(y) for y in _AUTO_YEARS]
    return [min(r[j] for r in rows) for j in range(4)]


@calculator(
    id="depreciation_macrs",
    title="MACRS tax depreciation of 3- to 20-year property (IRS GDS tables; car Sec. 280F limits)",
    description="US federal tax depreciation under MACRS GDS for 3-, 5-, 7-, 10-, 15- and 20-year property: "
                "deduction_t = unadjusted basis x table rate (IRS Pub 946 Tables A-1 to A-5). Give the recovery "
                "period, or an asset class from Table B-1 (e.g. 'information_systems_computers', "
                "'automobiles_taxis', 'office_furniture_fixtures_equipment'). Cars: pass "
                "passenger_automobile='yes' and placed_in_service_year to apply the Sec. 280F limits.",
    inputs=[Input("basis", "USD", "unadjusted basis (cost less any section 179 deduction / special allowance; "
                                  "for a car: the full cost)",
                  gt=0, aliases=("cost", "unadjusted_basis")),
            Input("recovery_period", description="GDS recovery period in years", optional=True,
                  choices={"3": "3-year property", "5": "5-year (computers, cars, light trucks, R&D property; cars "
                                                         "and light trucks also need passenger_automobile)",
                           "7": "7-year (office furniture, most machinery without a class life)",
                           "10": "10-year", "15": "15-year (land improvements)", "20": "20-year"}),
            Input("asset", description="asset class (table eng_economics.macrs_asset_classes), instead of "
                                       "recovery_period", optional=True, table=_ASSETS),
            Input("convention", description="MACRS convention", choices=_CONVENTIONS, default="half_year",
                  default_note="half-year applies unless more than 40 % of the year's bases were placed in service "
                               "in Q4 (see macrs_convention_test)"),
            Input("year", "1", "recovery year to report separately", integer=True, min=1, max=21, default=1,
                  default_note="first recovery year"),
            Input("passenger_automobile", description="car or light truck/van of 6,000 lb GVWR or less?",
                  optional=True, choices=_PASSENGER, aliases=("passenger_car", "is_car")),
            Input("placed_in_service_year", "1", "calendar year the car was placed in service", optional=True,
                  integer=True, min=2018, max=2025, aliases=("year_placed_in_service",),
                  range_note="years in the IRS Pub 946 / Pub 463 (2025) passenger automobile limit tables",
                  fix="for 2026 or later use the limits in that year's IRS revenue procedure; for vehicles placed "
                      "in service before 2018 see the older Pub 946 ch. 5 tables (not included here)"),
            Input("business_use", "1", "business-use share of the car's mileage, e.g. '80 %'", gt=0.5, max=1,
                  default=1.0, default_note="100 % business use",
                  range_note="listed property used 50 % or less for business must use ADS straight line (Pub 946 "
                             "ch. 5 'What Is the Business-Use Requirement?'), which these GDS tables do not cover",
                  fix="pass the share as a percent, e.g. '80 %'; at 50 % or less this calculator does not apply")],
    outputs=[Output("recovery_period_used", "1", "GDS recovery period used (years)", integer=True),
             Output("rate", "%", "table rate for each recovery year", many=True),
             Output("year", "1", "recovery year", integer=True, many=True),
             Output("depreciation", "USD", "deduction in each recovery year", many=True),
             Output("book_value", "USD", "remaining (adjusted) basis at the end of each year", many=True),
             Output("first_year_depreciation", "USD", "deduction in recovery year 1"),
             Output("selected_year_depreciation", "USD", "deduction in the requested year"),
             Output("total_depreciation", "USD", "sum of the deductions"),
             Output("deduction_limit", "USD", "car: Sec. 280F limit x business use (else empty)", many=True),
             Output("unrecovered_basis", "USD", "car: basis left at the end, figured at 100 % use (else 0)"),
             Output("post_recovery_annual_limit", "USD", "car: most deductible per later year (else 0)")],
    formula=[("D_t = unadjusted basis x rate_t (rate from IRS Pub 946 Table A-1 .. A-5)", IRS_A1_A5),
             ("3-10 yr: 200 % DB switching to SL; 15-20 yr: 150 % DB; zero salvage; convention sets year 1",
              BT_MACRS),
             ("passenger automobile: D_t = u x min(L_t, basis x rate_t), u = business-use share, L_t = limit for "
              "recovery year t (t >= 4 uses the 4th-and-later limit)", IRS_AUTO),
             ("L_t by year placed in service (no special allowance): IRS Pub 946 / Pub 463 limit tables", IRS463_AUTO),
             ("unrecovered basis = basis - sum_t min(L_t, basis x rate_t) (as if 100 % business use); after the "
              "recovery period deduct u x min(L_4, remaining unrecovered basis) per year", IRS463_AUTO)],
    assumptions=["GDS, personal property (not real property; see depreciation_macrs_nonresidential_39yr)",
                 "no section 179 / bonus depreciation unless already removed from the basis",
                 "property kept for the full recovery period (a disposal year has its own rules)",
                 "passenger automobile: basis is the full cost and NO section 179 deduction or special "
                 "depreciation allowance is claimed (the year-1 limit is the no-allowance figure, e.g. 12,200 USD "
                 "for 2025); with either, the limits also cover them: use the Pub 946 ch. 5 worksheet",
                 "passenger automobile: 12-month tax year (a short tax year reduces the limits pro rata); the "
                 "limits are NOT reduced for a car placed in service part way through the year (Pub 463)",
                 "passenger automobile: the same business-use share every year; recovery year 6 takes the lesser "
                 "of the limit and the table amount (Pub 946 worksheet line 20; Pub 463 April-2019 car example)"],
    citations=[IRS_A1_A5, IRS_CONV, BT_MACRS, IRS_AUTO, IRS463_AUTO],
    constraints=[Constraint.exactly(1, ["recovery_period", "asset"]),
                 Constraint("placed_in_service_year is given when passenger_automobile = 'yes'",
                            lambda v: v["passenger_automobile"] != "yes" or v["placed_in_service_year"] is not None,
                            fix="pass placed_in_service_year (2018-2025): the Sec. 280F limits depend on it"),
                 Constraint("placed_in_service_year is only used with passenger_automobile = 'yes'",
                            lambda v: v["placed_in_service_year"] is None or v["passenger_automobile"] == "yes",
                            fix="for a car or light truck/van rated 6,000 lb GVWR or less also pass "
                                "passenger_automobile='yes'; otherwise drop placed_in_service_year"),
                 Constraint("business_use below 100 % is only used with passenger_automobile = 'yes'",
                            lambda v: v["business_use"] >= 1.0 or v["passenger_automobile"] == "yes",
                            fix="for other property pass only the business-use part of the cost as basis and omit "
                                "business_use")],
    confidence="high",
    tags=["macrs", "tax depreciation", "irs depreciation", "gds", "half-year convention", "mid-quarter",
          "pub 946", "5-year property", "7-year property", "depreciation deduction", "depreciate a car",
          "listed property", "section 280f", "3-year property"],
    golden=[
        Golden({"basis": "10000 USD", "recovery_period": "7"},
               {"depreciation": [1429.0, 2449.0, 1749.0, 1249.0, 893.0, 892.0, 893.0, 446.0],
                "first_year_depreciation": 1429.0}, rel_tol=1e-9,
               source="IRS Pub 946 (2025) ch. 4 worksheet example: 7-year office furniture, basis $10,000, GDS 200 % "
                      "DB half-year: deductions 1,429 / 2,449 / 1,749 / 1,249 / 893 / 892 / 893 / 446",
               kind="published"),
        Golden({"basis": "4000 USD", "recovery_period": "7", "convention": "mid_quarter_q1", "year": 2},
               {"first_year_depreciation": 1000.0, "selected_year_depreciation": 857.0},
               tol={"selected_year_depreciation": 1e-3},
               source="IRS Pub 946 (2025) ch. 4 Example 2 (mid-quarter): machine, 7-year, $4,000, January (Table A-2): "
                      "1st year 25.00 % = $1,000, 2nd year 21.43 % = $857 (printed rounded to the dollar)",
               kind="published"),
        Golden({"basis": "5000 USD", "recovery_period": "5", "convention": "mid_quarter_q4", "year": 2},
               {"first_year_depreciation": 250.0, "selected_year_depreciation": 1900.0}, rel_tol=1e-9,
               source="IRS Pub 946 (2025) ch. 4 Example 2: computer, 5-year, $5,000, October (Table A-5): 1st year "
                      "5.00 % = $250, 2nd year 38.00 % = $1,900", kind="published"),
        Golden({"basis": "2000 USD", "asset": "information_systems_computers"},
               {"recovery_period_used": 5, "depreciation": [400.0, 640.0, 384.0, 230.4, 230.4, 115.2],
                "deduction_limit": [], "unrecovered_basis": 0.0}, rel_tol=1e-9, abs_tol=1e-12,
               source="hand: Table B-1 00.12 -> 5-year; Table A-1 5-year rates 20.00/32.00/19.20/11.52/11.52/5.76 % "
                      "x 2000 = 400, 640, 384, 230.4, 230.4, 115.2 (not a car: no limits)", kind="hand"),
        Golden({"basis": "14500 USD", "asset": "automobiles_taxis", "passenger_automobile": "yes",
                "placed_in_service_year": 2025},
               {"recovery_period_used": 5, "first_year_depreciation": 2900.0}, rel_tol=1e-9,
               source="IRS Pub 946 (2025) ch. 5 'Maximum Depreciation Deduction' Example: new car $14,500 placed in "
                      "service April 15, 2025, 100 % business, no section 179 / special allowance: 5-year, Table A-1 "
                      "x 0.20 = $2,900, below the $12,200 limit -> deduct $2,900", kind="published"),
        Golden({"basis": "61500 USD", "asset": "automobiles_taxis", "passenger_automobile": "yes",
                "placed_in_service_year": 2019},
               {"depreciation": [10100.0, 16100.0, 9700.0, 5760.0, 5760.0, 3542.0],
                "total_depreciation": 50962.0, "unrecovered_basis": 10538.0, "post_recovery_annual_limit": 5760.0},
               rel_tol=2e-4,
               source="IRS Pub 463 (2025) ch. 4 'Deductions in years after the recovery period' Example: car $61,500 "
                      "placed in service April 2019, 100 % business, no section 179 / special allowance: allowed "
                      "10,100 / 16,100 / 9,700 / 5,760 / 5,760 / 3,542 (year 6: 5.76 % amount 3,542 < limit 5,760), "
                      "total $50,962, unrecovered basis $10,538, then up to $5,760 a year (printed to the dollar; "
                      "exact 3,542.40)", kind="published"),
        Golden({"basis": "61500 USD", "recovery_period": "5", "passenger_automobile": "yes",
                "placed_in_service_year": 2019, "business_use": "60 %"},
               {"total_depreciation": 30577.0, "unrecovered_basis": 10538.0}, rel_tol=2e-4,
               source="IRS Pub 463 (2025) same Example at 60 % business use: allowable deductions $30,577 ($50,962 x "
                      "60 %) but the basis is still reduced by $50,962 -> unrecovered basis $10,538", kind="published"),
        Golden({"basis": "80000 USD", "asset": "automobiles_taxis", "passenger_automobile": "yes",
                "placed_in_service_year": 2025, "year": 2},
               {"depreciation": [12200.0, 19600.0, 11800.0, 7060.0, 7060.0, 4608.0],
                "deduction_limit": [12200.0, 19600.0, 11800.0, 7060.0, 7060.0, 7060.0],
                "selected_year_depreciation": 19600.0, "total_depreciation": 62328.0, "unrecovered_basis": 17672.0,
                "post_recovery_annual_limit": 7060.0}, rel_tol=1e-9,
               source="hand: Table A-1 5-yr x 80000 = 16000, 25600, 15360, 9216, 9216, 4608; 2025 limits (Pub 946 ch. 5, "
                      "no special allowance) 12200, 19600, 11800, 7060, 7060, 7060 -> lesser = 12200, 19600, 11800, "
                      "7060, 7060, 4608; total = 62328; unrecovered = 80000 - 62328 = 17672 = 7060 + 7060 + 3552 "
                      "-> 3 more years", kind="hand"),
        Golden({"basis": "70000 USD", "recovery_period": "5", "passenger_automobile": "yes",
                "placed_in_service_year": 2024, "business_use": "75 %"},
               {"depreciation": [9300.0, 14850.0, 8925.0, 5370.0, 5370.0, 3024.0],
                "deduction_limit": [9300.0, 14850.0, 8925.0, 5370.0, 5370.0, 5370.0],
                "unrecovered_basis": 7548.0, "post_recovery_annual_limit": 5370.0},
               rel_tol=1e-9,
               source="hand: 100 %: min(14000, 12400) = 12400, min(22400, 19800) = 19800, min(13440, 11900) = 11900, "
                      "min(8064, 7160) = 7160, 7160, min(4032, 7160) = 4032 (2024 limits) -> x 0.75 = 9300, 14850, "
                      "8925, 5370, 5370, 3024; unrecovered = 70000 - 62452 = 7548 = 7160 + 388 -> 2 years",
               kind="hand"),
        Golden({"basis": "80000 USD", "asset": "automobiles_taxis", "passenger_automobile": "no"},
               {"depreciation": [16000.0, 25600.0, 15360.0, 9216.0, 9216.0, 4608.0], "deduction_limit": []},
               rel_tol=1e-9,
               source="hand: not a passenger automobile (e.g. taxi for hire or over 6,000 lb GVWR): no limits, 80000 x "
                      "20.00/32.00/19.20/11.52/11.52/5.76 % = 16000, 25600, 15360, 9216, 9216, 4608", kind="hand"),
        Golden({"basis": "80000 USD", "asset": "automobiles_taxis"}, raises="InputError",
               source="car without passenger_automobile -> refused (the uncapped table amounts exceed the Sec. 280F "
                      "limits for most cars)", kind="hand"),
        Golden({"basis": "30000 USD", "recovery_period": "5", "passenger_automobile": "yes",
                "placed_in_service_year": 2025, "business_use": "50 %"}, raises="RangeError",
               source="business use 50 % is not more than 50 % -> GDS not allowed (ADS straight line) -> refused",
               kind="hand"),
        Golden({"basis": "30000 USD", "recovery_period": "5", "passenger_automobile": "yes",
                "placed_in_service_year": 2026}, raises="RangeError",
               source="2026 limits are not in the Pub 946 (2025) table -> refused", kind="hand"),
        Golden({"basis": "30000 USD", "recovery_period": "7", "passenger_automobile": "yes",
                "placed_in_service_year": 2025}, raises="RangeError",
               source="a passenger automobile is 5-year property -> 7-year refused", kind="hand"),
        Golden({"basis": "30000 USD", "asset": "information_systems_computers", "passenger_automobile": "yes",
                "placed_in_service_year": 2025}, raises="InputError",
               source="a computer class is not a car -> passenger automobile limits refused", kind="hand"),
        Golden({"basis": "1000 USD", "recovery_period": "3", "year": 6}, raises="RangeError",
               source="3-year property has only 4 recovery years -> year 6 refused", kind="hand"),
    ],
)
def depreciation_macrs(basis, recovery_period, asset, convention, year, passenger_automobile, placed_in_service_year,
                       business_use):
    if asset is not None:
        rp = int(get_table(_ASSETS).value("gds_years", {"asset": asset}))
        if rp not in (3, 5, 7, 10, 15, 20):
            raise RangeError(f"asset {asset!r} has a {rp}-year GDS period, which the GDS percentage tables A-1..A-5 "
                             "do not cover", field="asset")
        if asset in _VEHICLE_ASSETS and passenger_automobile is None:
            raise InputError(f"asset {asset!r}: say whether the vehicle is a passenger automobile. A car, or a truck "
                             "or van rated 6,000 lb gross vehicle weight or less, has its yearly deduction capped by "
                             "Sec. 280F (IRS Pub 946 ch. 5; e.g. 2025: 12,200 / 19,600 / 11,800 / 7,060 USD), so the "
                             "uncapped table amounts would overstate the deduction", field="passenger_automobile",
                             fix="pass passenger_automobile='yes' with placed_in_service_year (2018-2025) and, if "
                                 "under 100 %, business_use; pass passenger_automobile='no' only for a vehicle over "
                                 "6,000 lb GVWR, a taxi/vehicle used for hire, or another excluded vehicle")
    else:
        rp = int(recovery_period)
    is_car = passenger_automobile == "yes"
    if is_car and asset is not None and asset not in _VEHICLE_ASSETS:
        raise InputError(f"asset {asset!r} is not a car or light truck class, so it is not a passenger automobile",
                         field="passenger_automobile",
                         fix="use asset 'automobiles_taxis' or 'light_general_purpose_trucks' for a car or light "
                             "truck/van, or drop passenger_automobile")
    if is_car and rp != 5:
        raise RangeError(f"a passenger automobile is 5-year property under MACRS (Pub 946 ch. 5), not {rp}-year",
                         field="recovery_period", fix="use recovery_period '5' or asset 'automobiles_taxis'")
    if year > rp + 1:
        raise RangeError(f"{rp}-year property has {rp + 1} recovery years; year {year} does not exist", field="year",
                         fix=f"give year 1..{rp + 1}")
    tbl = get_table(_MACRS)
    rates = [tbl.value("rate", {"convention": convention, "recovery_period": rp, "year": t}) for t in range(1, rp + 2)]
    full = [basis * r / 100.0 for r in rates]            # table amounts at 100 % business use
    u = business_use
    warn = []
    if is_car:
        lim = _auto_limits(placed_in_service_year)
        caps = [lim[min(t, 4) - 1] for t in range(1, rp + 2)]
        allowed_full = [min(c, d) for c, d in zip(caps, full)]   # Pub 946 worksheet line 20, at 100 % use
        dep = [u * a for a in allowed_full]
        limits_out = [u * c for c in caps]
        unrecovered = basis - sum(allowed_full)
        if unrecovered <= 1e-9 * basis:
            unrecovered = 0.0
        post_limit = u * lim[3]
        post_years = int(math.ceil(unrecovered / lim[3] - 1e-12)) if unrecovered > 0 else 0
        if unrecovered > 0:
            capped = [t for t, (c, d) in enumerate(zip(caps, full), start=1) if d > c]
            warn.append(f"the Sec. 280F limits cut the deduction in recovery year(s) {capped}: uncapped table "
                        f"amounts {[round(u * d, 2) for d in full]} USD; {unrecovered:.2f} USD of basis is left "
                        f"after the recovery period, deductible at up to {post_limit:.2f} USD a year "
                        f"({post_years} more years if the car stays in business use)")
    else:
        dep = list(full)
        limits_out, unrecovered, post_limit = [], 0.0, 0.0
        if rp == 5 and asset is None and passenger_automobile is None:
            low = _lowest_auto_limits()
            if any(d > low[min(t, 4) - 1] for t, d in enumerate(full, start=1)):
                warn.append("if this 5-year property is a passenger automobile (a car, or a truck/van rated 6,000 lb "
                            "GVWR or less), these deductions exceed the Sec. 280F yearly limits (Pub 946 ch. 5); "
                            "pass passenger_automobile='yes' and placed_in_service_year, or "
                            "passenger_automobile='no' if it is not one")
    bv, books = basis, []
    for d in dep:
        bv -= d
        books.append(max(bv, 0.0) if abs(bv) > 1e-9 * basis else 0.0)
    return {"recovery_period_used": rp, "rate": rates, "year": list(range(1, rp + 2)), "depreciation": dep,
            "book_value": books, "first_year_depreciation": dep[0], "selected_year_depreciation": dep[year - 1],
            "total_depreciation": sum(dep), "deduction_limit": limits_out, "unrecovered_basis": unrecovered,
            "post_recovery_annual_limit": post_limit, "_warnings": warn}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="macrs_convention_test",
    title="MACRS half-year vs mid-quarter convention test (40 % fourth-quarter rule)",
    description="Mid-quarter convention applies to the year's MACRS personal property if the depreciable bases "
                "placed in service in the last 3 months of the tax year are MORE than 40 % of the bases placed "
                "in service during the whole year; otherwise the half-year convention applies.",
    inputs=[Input("quarterly_bases", "USD", "depreciable bases placed in service in quarters 1, 2, 3 and 4 of the "
                                            "tax year (4 values)", many=True, min=0, min_items=4, max_items=4)],
    outputs=[Output("fourth_quarter_share", "%", "Q4 bases / total bases"),
             Output("convention", "text", "half_year or mid_quarter"),
             Output("convention_by_quarter", "text", "convention value to pass to depreciation_macrs for property "
                                                     "placed in service in Q1..Q4", many=True)],
    formula=[("mid-quarter if B_Q4 / (B_Q1 + B_Q2 + B_Q3 + B_Q4) > 40 %, else half-year", IRS_CONV)],
    assumptions=["bases exclude nonresidential real and residential rental property and property placed in "
                 "service and disposed of in the same year (Pub 946 ch. 4)", "12-month tax year"],
    citations=[IRS_CONV],
    constraints=[Constraint("total bases > 0", lambda v: sum(v["quarterly_bases"]) > 0)],
    confidence="high",
    tags=["mid-quarter convention", "half-year convention", "40 percent test", "macrs convention"],
    golden=[
        Golden({"quarterly_bases": ["4000 USD", "0 USD", "1000 USD", "5000 USD"]},
               {"fourth_quarter_share": 50.0, "convention": "mid_quarter",
                "convention_by_quarter": ["mid_quarter_q1", "mid_quarter_q2", "mid_quarter_q3", "mid_quarter_q4"]},
               rel_tol=1e-12,
               source="IRS Pub 946 (2025) ch. 4 Example 2: machine $4,000 (Jan), furniture $1,000 (Sep), computer "
                      "$5,000 (Oct); the computer's basis is more than 40 % of the $10,000 total -> mid-quarter",
               kind="published"),
        Golden({"quarterly_bases": ["5000 USD", "2000 USD", "2000 USD", "1000 USD"]},
               {"fourth_quarter_share": 10.0, "convention": "half_year"}, rel_tol=1e-12,
               source="hand: 1000/10000 = 10 % <= 40 % -> half-year", kind="hand"),
        Golden({"quarterly_bases": ["6000 USD", "0 USD", "0 USD", "4000 USD"]},
               {"fourth_quarter_share": 40.0, "convention": "half_year"}, rel_tol=1e-12,
               source="hand: 4000/10000 = 40 % is not MORE than 40 % -> half-year", kind="hand"),
    ],
)
def macrs_convention_test(quarterly_bases):
    share = quarterly_bases[3] / sum(quarterly_bases)
    mq = share > 0.4 + 1e-12
    conv = "mid_quarter" if mq else "half_year"
    by_q = [f"mid_quarter_q{q}" for q in range(1, 5)] if mq else ["half_year"] * 4
    return {"fourth_quarter_share": H.pct(share), "convention": conv, "convention_by_quarter": by_q}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="depreciation_macrs_nonresidential_39yr",
    title="MACRS 39-year nonresidential real property depreciation (IRS Table A-7a, mid-month)",
    description="Tax depreciation of a commercial building (not land) under GDS: 39-year straight line with the "
                "mid-month convention. Year 1 depends on the month placed in service.",
    inputs=[Input("basis", "USD", "unadjusted basis of the building (exclude land)", gt=0, aliases=("cost",)),
            Input("month_placed", "1", "month of the tax year placed in service (1 = January for a calendar year)",
                  integer=True, min=1, max=12, aliases=("month",)),
            Input("year", "1", "recovery year to report separately", integer=True, min=1, max=40, default=1,
                  default_note="first recovery year")],
    outputs=[Output("first_year_rate", "%", "Table A-7a rate for year 1"),
             Output("first_year_depreciation", "USD", "deduction in year 1"),
             Output("annual_depreciation", "USD", "deduction in each of years 2-39"),
             Output("final_year_depreciation", "USD", "deduction in year 40"),
             Output("selected_year_depreciation", "USD", "deduction in the requested year")],
    formula=[("D_t = basis x rate_t (Table A-7a: year 1 by month, 2.564 % for years 2-39, remainder in year 40)",
              IRS_A7A)],
    assumptions=["GDS nonresidential real property (39-year)", "building basis only; land is not depreciable"],
    citations=[IRS_A7A, BT_MACRS],
    confidence="high",
    tags=["39-year", "nonresidential real property", "commercial building depreciation", "mid-month convention",
          "macrs real property"],
    golden=[
        Golden({"basis": "100000 USD", "month_placed": 3, "year": 2},
               {"first_year_depreciation": 2033.0, "selected_year_depreciation": 2564.0, "annual_depreciation": 2564.0},
               rel_tol=1e-9,
               source="IRS Pub 946 (2025) ch. 4 'Real property' Example 1: building $100,000 (land excluded) placed in "
                      "service March 8, Table A-7a: 1st year 2.033 % = $2,033, 2nd year 2.564 % = $2,564",
               kind="published"),
        Golden({"basis": "390000 USD", "month_placed": 1, "year": 40},
               {"first_year_depreciation": 9597.9, "selected_year_depreciation": 417.3}, rel_tol=1e-9,
               source="hand: 390000*2.461 % = 9597.9; year 40: 390000*0.107 % = 417.3", kind="hand"),
    ],
)
def depreciation_macrs_nonresidential_39yr(basis, month_placed, year):
    row = get_table(_REAL39).row({"month": month_placed})
    r = row["year_1"] if year == 1 else (row["years_2_to_39"] if year <= 39 else row["year_40"])
    return {"first_year_rate": row["year_1"], "first_year_depreciation": basis * row["year_1"] / 100.0,
            "annual_depreciation": basis * row["years_2_to_39"] / 100.0,
            "final_year_depreciation": basis * row["year_40"] / 100.0, "selected_year_depreciation": basis * r / 100.0}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="macrs_asset_class_lookup",
    title="MACRS asset class lookup: class life and GDS/ADS recovery period (IRS Table B-1)",
    description="Class life and MACRS recovery periods of common business assets (computers, office furniture, "
                "cars, trucks, trailers, land improvements, ...), from IRS Pub 946 Table B-1.",
    inputs=[Input("asset", description="asset class row of eng_economics.macrs_asset_classes", table=_ASSETS)],
    outputs=[Output("asset_class", "text", "IRS asset class number"),
             Output("description", "text", "assets included (condensed)"),
             Output("class_life", "yr", "class life"),
             Output("gds_recovery_period", "yr", "GDS (MACRS) recovery period"),
             Output("ads_recovery_period", "yr", "ADS recovery period")],
    formula=[("table lookup: IRS Pub 946 Appendix B, Table B-1", IRS_B1)],
    assumptions=["asset used in a general business activity (activity classes in Table B-2 take precedence)",
                 "the recovery period alone does not give a car's deduction: passenger automobiles have yearly "
                 "Sec. 280F limits (see depreciation_macrs)"],
    citations=[IRS_B1, IRS_AUTO],
    confidence="high",
    tags=["asset class", "recovery period", "class life", "macrs class", "irs table b-1", "how many years "
                                                                                        "depreciate"],
    golden=[
        Golden({"asset": "information_systems_computers"},
               {"asset_class": "00.12", "class_life": 6.0, "gds_recovery_period": 5.0, "ads_recovery_period": 5.0},
               source="IRS Pub 946 (2025) Table B-1, 00.12 Information Systems: class life 6, GDS 5, ADS 5",
               kind="standard"),
        Golden({"asset": "office furniture fixtures equipment"},
               {"asset_class": "00.11", "class_life": 10.0, "gds_recovery_period": 7.0, "ads_recovery_period": 10.0},
               source="IRS Pub 946 (2025) Table B-1, 00.11 Office Furniture, Fixtures, and Equipment: 10 / 7 / 10 "
                      "(also Appendix B Example 3)", kind="standard"),
        Golden({"asset": "spaceship"}, raises="InputError", source="not a row -> refused with the list", kind="hand"),
    ],
)
def macrs_asset_class_lookup(asset):
    row = get_table(_ASSETS).row({"asset": asset})
    warn = []
    if asset in _VEHICLE_ASSETS:
        warn.append("a car, or a truck/van rated 6,000 lb GVWR or less, is a passenger automobile whose yearly "
                    "depreciation is capped by Sec. 280F (IRS Pub 946 ch. 5): use depreciation_macrs with "
                    "passenger_automobile='yes' and placed_in_service_year")
    return {"asset_class": row["asset_class"], "description": row["description"], "class_life": row["class_life"],
            "gds_recovery_period": float(row["gds_years"]), "ads_recovery_period": row["ads_years"],
            "_warnings": warn}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="after_tax_cash_flow",
    title="After-tax cash flow: taxable income, income tax and CFAT for one year",
    description="Taxable income TI = gross income - operating expenses - depreciation; taxes = TI x Te; cash "
                "flow after taxes CFAT = gross income - operating expenses - taxes (a year without capital "
                "investment or salvage). Depreciation lowers taxes by D x Te (the tax shield).",
    inputs=[Input("gross_income", "USD", "gross income / revenue for the year (GI)", min=0, aliases=("revenue",)),
            Input("operating_expenses", "USD", "operating expenses for the year (E)", min=0, aliases=("expenses",)),
            Input("depreciation", "USD", "tax depreciation for the year (D)", min=0),
            H.rate_input("tax_rate", "effective income tax rate Te", soft_max=None)],
    outputs=[Output("taxable_income", "USD", "TI = GI - E - D"), Output("income_tax", "USD", "TI x Te"),
             Output("cash_flow_after_tax", "USD", "CFAT = GI - E - taxes"),
             Output("cash_flow_before_tax", "USD", "CFBT = GI - E"),
             Output("depreciation_tax_shield", "USD", "D x Te")],
    formula=[("TI = GI - E - D ; taxes = TI Te ; CFAT = GI - E - taxes", BT_TAX)],
    assumptions=["no capital investment or salvage in this year", "a negative TI produces a tax saving (offset "
                                                                  "against other income)"],
    citations=[BT_TAX],
    confidence="high",
    tags=["after tax cash flow", "cfat", "taxable income", "depreciation tax shield", "income tax"],
    golden=[
        Golden({"gross_income": "100000 USD", "operating_expenses": "40000 USD", "depreciation": "20000 USD",
                "tax_rate": "30 %"},
               {"taxable_income": 40000.0, "income_tax": 12000.0, "cash_flow_after_tax": 48000.0,
                "depreciation_tax_shield": 6000.0}, rel_tol=1e-12,
               source="hand: TI = 100000 - 40000 - 20000 = 40000; tax = 0.3*40000 = 12000; CFAT = 60000 - 12000 = "
                      "48000; shield = 0.3*20000 = 6000", kind="hand"),
        Golden({"gross_income": "10000 USD", "operating_expenses": "8000 USD", "depreciation": "5000 USD",
                "tax_rate": "25 %"}, {"taxable_income": -3000.0, "income_tax": -750.0, "cash_flow_after_tax": 2750.0},
               rel_tol=1e-12, source="hand: TI = 10000 - 8000 - 5000 = -3000; tax = -750 (saving); CFAT = 2000 + 750 "
                                     "= 2750", kind="hand"),
    ],
)
def after_tax_cash_flow(gross_income, operating_expenses, depreciation, tax_rate):
    ti = gross_income - operating_expenses - depreciation
    tax = ti * tax_rate
    warn = []
    if ti < 0:
        warn.append("taxable income is negative: the negative tax assumes the loss offsets other taxable income")
    return {"taxable_income": ti, "income_tax": tax, "cash_flow_after_tax": gross_income - operating_expenses - tax,
            "cash_flow_before_tax": gross_income - operating_expenses,
            "depreciation_tax_shield": depreciation * tax_rate,
            "_warnings": warn}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="combined_income_tax_rate",
    title="Combined (effective) federal + state income tax rate",
    description="State income tax is deductible from federal taxable income, so the single effective rate is "
                "Te = state + (1 - state) x federal.",
    inputs=[H.rate_input("federal_rate", "federal income tax rate", soft_max=None),
            H.rate_input("state_rate", "state (or local) income tax rate", soft_max=None)],
    outputs=[Output("effective_rate", "%", "combined effective income tax rate Te")],
    formula=[("Te = state + (1 - state) federal", BT_TAX)],
    assumptions=["state tax fully deductible for federal purposes", "flat marginal rates"],
    citations=[BT_TAX],
    confidence="high",
    tags=["effective tax rate", "combined tax rate", "federal and state tax", "marginal tax rate"],
    golden=[
        Golden({"federal_rate": "21 %", "state_rate": "6 %"}, {"effective_rate": 25.74}, rel_tol=1e-12,
               source="hand: 0.06 + 0.94*0.21 = 0.06 + 0.1974 = 0.2574", kind="hand"),
        Golden({"federal_rate": "35 %", "state_rate": "0 %"}, {"effective_rate": 35.0}, rel_tol=1e-12,
               source="hand: 0 + 1*0.35 = 0.35", kind="hand"),
    ],
)
def combined_income_tax_rate(federal_rate, state_rate):
    return {"effective_rate": H.pct(state_rate + (1.0 - state_rate) * federal_rate)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="gain_on_asset_sale",
    title="Gain or loss on selling a depreciated asset: depreciation recapture and capital gain",
    description="When an asset sells for more than its book value the excess up to the first cost is "
                "depreciation recapture (ordinary income); any amount above the first cost is a capital gain; a "
                "sale below book value is a capital loss.",
    inputs=[Input("first_cost", "USD", "original first cost / unadjusted basis", gt=0, aliases=("basis",)),
            Input("book_value", "USD", "book value (adjusted basis) at the time of sale", min=0),
            Input("selling_price", "USD", "selling price / market value received", min=0, aliases=("price",))],
    outputs=[Output("depreciation_recapture", "USD", "min(SP, first cost) - BV, if positive"),
             Output("capital_gain", "USD", "SP - first cost, if positive"),
             Output("capital_loss", "USD", "BV - SP, if positive"),
             Output("total_gain", "USD", "SP - BV (negative = loss)")],
    formula=[("DR = min(SP, B) - BV for SP > BV ; CG = SP - B for SP > B ; CL = BV - SP for SP < BV", BT_RECAPTURE)],
    assumptions=["book value = adjusted tax basis", "tax treatment of each part depends on current tax law"],
    citations=[BT_RECAPTURE],
    constraints=[Constraint("book_value <= first_cost", lambda v: v["book_value"] <= v["first_cost"])],
    confidence="high",
    tags=["depreciation recapture", "capital gain", "capital loss", "sell equipment", "book value"],
    golden=[
        Golden({"first_cost": "10000 USD", "book_value": "4000 USD", "selling_price": "6000 USD"},
               {"depreciation_recapture": 2000.0, "capital_gain": 0.0, "capital_loss": 0.0, "total_gain": 2000.0},
               rel_tol=1e-12, abs_tol=1e-12, source="hand: DR = 6000 - 4000 = 2000; SP < first cost so no CG",
               kind="hand"),
        Golden({"first_cost": "10000 USD", "book_value": "4000 USD", "selling_price": "12000 USD"},
               {"depreciation_recapture": 6000.0, "capital_gain": 2000.0}, rel_tol=1e-12,
               source="hand: DR = 10000 - 4000 = 6000; CG = 12000 - 10000 = 2000", kind="hand"),
        Golden({"first_cost": "10000 USD", "book_value": "4000 USD", "selling_price": "3000 USD"},
               {"capital_loss": 1000.0, "depreciation_recapture": 0.0}, rel_tol=1e-12, abs_tol=1e-12,
               source="hand: CL = 4000 - 3000 = 1000", kind="hand"),
    ],
)
def gain_on_asset_sale(first_cost, book_value, selling_price):
    dr = max(min(selling_price, first_cost) - book_value, 0.0)
    return {"depreciation_recapture": dr, "capital_gain": max(selling_price - first_cost, 0.0),
            "capital_loss": max(book_value - selling_price, 0.0), "total_gain": selling_price - book_value}
