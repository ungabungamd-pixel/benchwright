"""Inflation: Fisher relation between market, real and inflation rates; constant vs then-current dollars;
cost-index escalation (Blank & Tarquin 7e Ch. 14 and Sec. 15.3)."""
from __future__ import annotations

from engcalc.core import Constraint, Golden, Input, Output, calculator

from . import _helpers as H
from ._refs import BT_INDEX, BT_INFL


@calculator(
    id="fisher_inflation_rates",
    title="Real vs nominal (market) interest rate and inflation: Fisher relation",
    description="(1 + i_f) = (1 + i)(1 + f): market (inflated) rate i_f, real (inflation-free) rate i and "
                "inflation rate f. Give any two; the third is calculated (i_f = i + f + i f).",
    inputs=[H.rate_input("market_rate", "market / nominal (inflated) interest rate i_f", optional=True,
                         allow_negative=True, soft_max=0.5, aliases=("nominal_rate", "inflated_rate")),
            H.rate_input("real_rate", "real (inflation-free) interest rate i", optional=True, allow_negative=True,
                         soft_max=0.5),
            H.rate_input("inflation_rate", "inflation rate f per period", optional=True, allow_negative=True,
                         soft_max=0.5, aliases=("inflation",))],
    outputs=[Output("market_rate", "%", "market (inflated) rate i_f"), Output("real_rate", "%", "real rate i"),
             Output("inflation_rate", "%", "inflation rate f")],
    formula=[("i_f = i + f + i f = (1 + i)(1 + f) - 1", BT_INFL), "i = (1 + i_f)/(1 + f) - 1",
             "f = (1 + i_f)/(1 + i) - 1"],
    assumptions=["rates per the same period (usually per year)", "constant inflation over the period"],
    citations=[BT_INFL],
    constraints=[Constraint.exactly(2, ["market_rate", "real_rate", "inflation_rate"])],
    confidence="high",
    tags=["inflation", "real interest rate", "nominal interest rate", "fisher equation", "inflated rate",
          "real return"],
    golden=[
        Golden({"real_rate": "4 %", "inflation_rate": "3 %"}, {"market_rate": 7.12}, rel_tol=1e-10,
               source="hand: i_f = 0.04 + 0.03 + 0.04*0.03 = 0.0712", kind="hand"),
        Golden({"market_rate": "10 %", "inflation_rate": "4 %"}, {"real_rate": 5.7692308}, rel_tol=1e-7,
               source="hand: i = 1.10/1.04 - 1 = 0.057692308", kind="hand"),
        Golden({"market_rate": "7 %", "real_rate": "5 %"}, {"inflation_rate": 1.9047619}, rel_tol=1e-7,
               source="hand: f = 1.07/1.05 - 1 = 0.019047619", kind="hand"),
    ],
)
def fisher_inflation_rates(market_rate, real_rate, inflation_rate):
    m, r, f = market_rate, real_rate, inflation_rate
    if m is None:
        m = (1.0 + r) * (1.0 + f) - 1.0
    elif r is None:
        r = (1.0 + m) / (1.0 + f) - 1.0
    else:
        f = (1.0 + m) / (1.0 + r) - 1.0
    return {"market_rate": H.pct(m), "real_rate": H.pct(r), "inflation_rate": H.pct(f)}


@calculator(
    id="inflation_adjusted_value",
    title="Inflation adjustment: today's dollars vs future (then-current) dollars",
    description="Converts an amount between constant-value (today's) dollars and then-current (future) dollars "
                "n years ahead at an inflation rate f: then-current = today x (1 + f)^n.",
    inputs=[Input("amount", "USD", "amount to convert", min=0),
            H.rate_input("inflation_rate", "average inflation rate per year", allow_negative=True, soft_max=0.3,
                         aliases=("inflation",)),
            Input("years", "yr", "number of years between the two dates", gt=0, max="200 yr"),
            Input("direction", description="which way to convert",
                  choices={"today_to_future": "amount is in today's dollars; find the future (then-current) amount",
                           "future_to_today": "amount is in future dollars; find its value in today's dollars"})],
    outputs=[Output("converted_amount", "USD", "the converted amount"),
             Output("factor", "1", "(1 + f)^n"),
             Output("purchasing_power_change", "%", "change in purchasing power of one dollar over the period")],
    formula=[("then-current = constant (1 + f)^n ; constant = then-current / (1 + f)^n", BT_INFL)],
    assumptions=["constant average inflation rate", "year count may be fractional"],
    citations=[BT_INFL],
    confidence="high",
    tags=["inflation", "today's dollars", "future dollars", "constant dollars", "purchasing power",
          "inflation adjusted"],
    golden=[
        Golden({"amount": "1000 USD", "inflation_rate": "3 %", "years": "10 yr", "direction": "today_to_future"},
               {"converted_amount": 1343.916379, "factor": 1.343916379}, rel_tol=1e-9,
               source="hand: 1000*1.03^10 = 1343.9164", kind="hand"),
        Golden({"amount": "1000 USD", "inflation_rate": "3 %", "years": "10 yr", "direction": "future_to_today"},
               {"converted_amount": 744.0939149, "purchasing_power_change": -25.59060851}, rel_tol=1e-9,
               source="hand: 1000/1.03^10 = 744.0939; purchasing power 1/1.343916 - 1 = -25.5906 %", kind="hand"),
    ],
)
def inflation_adjusted_value(amount, inflation_rate, years, direction):
    k = H.fp(inflation_rate, years)
    out = amount * k if direction == "today_to_future" else amount / k
    return {"converted_amount": out, "factor": k, "purchasing_power_change": H.pct(1.0 / k - 1.0)}


@calculator(
    id="cost_index_update",
    title="Escalate a past cost with a cost index (CPI, PPI, CEPCI, ENR)",
    description="C_now = C_then x (I_now / I_then): updates a historical cost estimate with any price index "
                "(consumer price index, producer price index, CEPCI, ENR building cost index). Supply the two "
                "index values from the index publisher.",
    inputs=[Input("cost_then", "USD", "known cost at the earlier date", min=0, aliases=("cost",)),
            Input("index_then", "1", "index value at the earlier date", gt=0),
            Input("index_now", "1", "index value at the later date (same index and base)", gt=0)],
    outputs=[Output("cost_now", "USD", "escalated cost"), Output("escalation", "%", "I_now/I_then - 1")],
    formula=[("C_t = C_0 (I_t / I_0)", BT_INDEX)],
    assumptions=["the index tracks the price change of this kind of item", "both index values use the same base"],
    citations=[BT_INDEX],
    confidence="high",
    tags=["cost index", "cpi", "ppi", "cepci", "enr", "escalation", "price index", "inflation adjust cost"],
    golden=[
        Golden({"cost_then": "50000 USD", "index_then": 400, "index_now": 500},
               {"cost_now": 62500.0, "escalation": 25.0}, rel_tol=1e-12,
               source="hand: 50000*500/400 = 62500", kind="hand"),
        Golden({"cost_then": "1200 USD", "index_then": 150, "index_now": 180}, {"cost_now": 1440.0}, rel_tol=1e-12,
               source="hand: 1200*180/150 = 1440", kind="hand"),
    ],
)
def cost_index_update(cost_then, index_then, index_now):
    return {"cost_now": cost_then * index_now / index_then, "escalation": H.pct(index_now / index_then - 1.0)}
