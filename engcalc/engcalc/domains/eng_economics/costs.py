"""Cost estimating and cost decisions: break-even (CVP), make-vs-buy break-even, markup/margin, BOM roll-up,
volume price breaks, learning curves, cost-capacity scaling, EOQ, total cost of ownership, energy running
cost and the IRS mileage deduction."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, get_table

from . import _helpers as H
from ._refs import (BT_BE, BT_BE2, BT_CAPACITY, BT_CR, BT_GEOM, BT_LCC, BT_MAA, BT_UNIT, HARRIS1913, HORNGREN15,
                    GAO_LC, IRS_MILEAGE, NAHMIAS7, SI_BROCHURE, WRIGHT1936)


def _cvp_inputs():
    return [Input("fixed_costs", "USD", "fixed costs for the period (tooling, rent, the printer itself)", min=0,
                  aliases=("fixed_cost", "fc")),
            Input("price_per_unit", "USD", "selling price per unit", gt=0, aliases=("price",)),
            Input("variable_cost_per_unit", "USD", "variable cost per unit (material, energy, labor per part)",
                  min=0, aliases=("variable_cost", "vc"))]


_CM = Constraint("price_per_unit > variable_cost_per_unit",
                 lambda v: v["price_per_unit"] > v["variable_cost_per_unit"],
                 fix="the price must exceed the variable cost per unit, otherwise every unit loses money")


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="break_even_analysis",
    title="Break-even quantity and revenue (cost-volume-profit), units for a target profit",
    description="Break-even point Q_BE = fixed costs / (price - variable cost per unit), the contribution margin "
                "and margin ratio, and the volume needed for a target profit.",
    inputs=_cvp_inputs() + [Input("target_profit", "USD", "desired profit for the period", min=0, default="0 USD",
                                  default_note="0 = break-even")],
    outputs=[Output("break_even_quantity", "1", "units to break even (fractional; round up)"),
             Output("break_even_revenue", "USD", "revenue at break-even"),
             Output("contribution_margin", "USD", "price - variable cost per unit"),
             Output("contribution_margin_ratio", "%", "contribution margin / price"),
             Output("required_quantity", "1", "units for the target profit (fixed + target)/margin")],
    formula=[("Q_BE = FC / (p - v)", BT_BE), ("CM = p - v ; CM ratio = CM / p ; Q_target = (FC + profit)/CM",
                                              HORNGREN15)],
    assumptions=["linear costs and revenue in the relevant range", "everything produced is sold",
                 "constant price and variable cost per unit"],
    citations=[BT_BE, HORNGREN15],
    constraints=[_CM],
    confidence="high",
    tags=["break even", "breakeven", "cvp", "contribution margin", "how many to sell", "target profit"],
    golden=[
        Golden({"fixed_costs": "50000 USD", "price_per_unit": "25 USD", "variable_cost_per_unit": "15 USD",
                "target_profit": "20000 USD"},
               {"break_even_quantity": 5000.0, "break_even_revenue": 125000.0, "contribution_margin": 10.0,
                "contribution_margin_ratio": 40.0, "required_quantity": 7000.0}, rel_tol=1e-12,
               source="hand: Q = 50000/(25 - 15) = 5000; revenue 25*5000 = 125000; CM ratio 10/25 = 40 %; "
                      "(50000 + 20000)/10 = 7000", kind="hand"),
        Golden({"fixed_costs": "1200 USD", "price_per_unit": "8 USD", "variable_cost_per_unit": "3 USD"},
               {"break_even_quantity": 240.0}, rel_tol=1e-12, source="hand: 1200/(8 - 3) = 240 parts", kind="hand"),
        Golden({"fixed_costs": "1200 USD", "price_per_unit": "3 USD", "variable_cost_per_unit": "3 USD"},
               raises="InputError", source="price = variable cost -> no break-even -> refused", kind="hand"),
    ],
)
def break_even_analysis(fixed_costs, price_per_unit, variable_cost_per_unit, target_profit):
    cm = price_per_unit - variable_cost_per_unit
    q = fixed_costs / cm
    return {"break_even_quantity": q, "break_even_revenue": q * price_per_unit, "contribution_margin": cm,
            "contribution_margin_ratio": H.pct(cm / price_per_unit),
            "required_quantity": (fixed_costs + target_profit) / cm}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="cvp_profit_at_volume",
    title="Profit, average unit cost and margin of safety at a given sales volume",
    description="Revenue, total cost, profit and average cost per unit at a planned quantity, with the margin "
                "of safety (how far sales can drop before reaching break-even).",
    inputs=_cvp_inputs() + [Input("quantity", "1", "units produced and sold", gt=0, aliases=("volume",))],
    outputs=[Output("revenue", "USD", "p Q"), Output("total_cost", "USD", "FC + v Q"),
             Output("profit", "USD", "revenue - total cost"),
             Output("average_unit_cost", "USD", "total cost / Q"),
             Output("margin_of_safety", "%", "(Q - Q_BE)/Q (negative = below break-even)")],
    formula=[("profit = (p - v) Q - FC ; average cost = FC/Q + v", BT_BE),
             ("margin of safety = (Q - Q_BE)/Q", HORNGREN15)],
    assumptions=["linear costs and revenue", "all units sold"],
    citations=[BT_BE, HORNGREN15],
    constraints=[_CM],
    confidence="high",
    tags=["profit", "unit cost", "margin of safety", "cvp", "volume", "average cost per part"],
    golden=[
        Golden({"fixed_costs": "50000 USD", "price_per_unit": "25 USD", "variable_cost_per_unit": "15 USD",
                "quantity": 8000},
               {"revenue": 200000.0, "total_cost": 170000.0, "profit": 30000.0, "average_unit_cost": 21.25,
                "margin_of_safety": 37.5}, rel_tol=1e-12,
               source="hand: 25*8000 = 200000; 50000 + 15*8000 = 170000; profit 30000; 170000/8000 = 21.25; "
                      "(8000 - 5000)/8000 = 37.5 %", kind="hand"),
        Golden({"fixed_costs": "1200 USD", "price_per_unit": "8 USD", "variable_cost_per_unit": "3 USD",
                "quantity": 120}, {"profit": -600.0, "margin_of_safety": -100.0}, rel_tol=1e-12,
               source="hand: 5*120 - 1200 = -600; (120 - 240)/120 = -100 %", kind="hand"),
    ],
)
def cvp_profit_at_volume(fixed_costs, price_per_unit, variable_cost_per_unit, quantity):
    cm = price_per_unit - variable_cost_per_unit
    tc = fixed_costs + variable_cost_per_unit * quantity
    return {"revenue": price_per_unit * quantity, "total_cost": tc, "profit": cm * quantity - fixed_costs,
            "average_unit_cost": tc / quantity, "margin_of_safety": H.pct((quantity - fixed_costs / cm) / quantity)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="two_alternative_breakeven",
    title="Make vs buy / two-option break-even quantity (fixed + variable cost crossover)",
    description="Quantity at which two options with different fixed and per-unit costs cost the same, e.g. "
                "buying a 3D printer (high fixed, low per part) vs ordering parts from a service (no fixed, high "
                "per part). Below the crossover the lower-fixed-cost option is cheaper.",
    inputs=[Input("fixed_cost_a", "USD", "fixed cost of option A", min=0),
            Input("variable_cost_a", "USD", "cost per unit of option A", min=0),
            Input("fixed_cost_b", "USD", "fixed cost of option B", min=0),
            Input("variable_cost_b", "USD", "cost per unit of option B", min=0),
            Input("name_a", "text", "label of option A", default="A", default_note="generic label"),
            Input("name_b", "text", "label of option B", default="B", default_note="generic label")],
    outputs=[Output("crossover_quantity", "1", "quantity where both total costs are equal"),
             Output("cost_at_crossover", "USD", "total cost of either option at the crossover"),
             Output("cheaper_below", "text", "option that is cheaper for quantities below the crossover"),
             Output("cheaper_above", "text", "option that is cheaper for quantities above the crossover")],
    formula=[("F_A + v_A Q = F_B + v_B Q  ->  Q* = (F_B - F_A)/(v_A - v_B)", BT_BE2)],
    assumptions=["linear total cost for each option", "same quality/output from both options"],
    citations=[BT_BE2],
    confidence="high",
    tags=["make or buy", "make vs buy", "breakeven between alternatives", "crossover", "buy a 3d printer or "
          "outsource", "in house vs outsource"],
    golden=[
        Golden({"fixed_cost_a": "800 USD", "variable_cost_a": "2 USD", "fixed_cost_b": "0 USD",
                "variable_cost_b": "12 USD", "name_a": "own printer", "name_b": "print service"},
               {"crossover_quantity": 80.0, "cost_at_crossover": 960.0, "cheaper_below": "print service",
                "cheaper_above": "own printer"}, rel_tol=1e-12,
               source="hand: Q* = (0 - 800)/(2 - 12) = 80 parts; cost = 800 + 2*80 = 960 = 12*80", kind="hand"),
        Golden({"fixed_cost_a": "5000 USD", "variable_cost_a": "3 USD", "fixed_cost_b": "2000 USD",
                "variable_cost_b": "5 USD"},
               {"crossover_quantity": 1500.0, "cost_at_crossover": 9500.0, "cheaper_below": "B", "cheaper_above": "A"},
               rel_tol=1e-12, source="hand: Q* = (2000 - 5000)/(3 - 5) = 1500; 5000 + 3*1500 = 9500", kind="hand"),
        Golden({"fixed_cost_a": "100 USD", "variable_cost_a": "2 USD", "fixed_cost_b": "200 USD",
                "variable_cost_b": "3 USD"}, raises="RangeError",
               source="A has lower fixed AND lower variable cost -> no crossover -> refused with 'A always cheaper'",
               kind="hand"),
    ],
)
def two_alternative_breakeven(fixed_cost_a, variable_cost_a, fixed_cost_b, variable_cost_b, name_a, name_b):
    dv = variable_cost_a - variable_cost_b
    if dv == 0:
        cheap = name_a if fixed_cost_a < fixed_cost_b else name_b
        raise RangeError(f"both options have the same cost per unit, so there is no crossover: {cheap} (lower "
                         "fixed cost) is cheaper at every quantity", field="variable_cost_a",
                         fix="no break-even exists; choose the option with the lower fixed cost")
    q = (fixed_cost_b - fixed_cost_a) / dv
    if q <= 0:
        cheap = name_a if (fixed_cost_a <= fixed_cost_b and variable_cost_a <= variable_cost_b) else name_b
        raise RangeError(f"no positive crossover: {cheap} has both the lower (or equal) fixed cost and the lower "
                         "cost per unit, so it is cheaper at every quantity", field="fixed_cost_a",
                         fix=f"choose {cheap}; no break-even quantity exists")
    below = name_a if fixed_cost_a < fixed_cost_b else name_b
    above = name_b if below == name_a else name_a
    return {"crossover_quantity": q, "cost_at_crossover": fixed_cost_a + variable_cost_a * q, "cheaper_below": below,
            "cheaper_above": above}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="markup_margin_price",
    title="Markup vs gross margin: price from cost, cost from price, convert markup to margin",
    description="Markup is profit / cost; gross margin is profit / price. Give two of cost, price, markup and "
                "margin (at least one of them a cost or price) and the rest is calculated. 50 % markup = 33.3 % "
                "margin.",
    inputs=[Input("cost", "USD", "unit cost", optional=True, gt=0),
            Input("price", "USD", "selling price", optional=True, gt=0, aliases=("selling_price",)),
            Input("markup", "1", "markup on cost as a percent, e.g. '50 %' (a bare 0.5 also means 50 %; a bare 5 "
                                 "means 500 %)", optional=True, min=0, max=10, soft_max=1.0,
                  soft_note="markup above 100 % of cost; if you meant e.g. 5 %, pass '5 %' (a bare 5 means 500 %)",
                  range_note="markup is a fraction: '50 %' = 0.5 (max 1000 %)",
                  fix="pass the markup with a percent sign, e.g. '50 %'"),
            Input("margin", "1", "gross margin on price as a percent, e.g. '25 %'", optional=True, min=0, lt=1,
                  range_note="margin is a fraction of the price and must be below 100 %")],
    outputs=[Output("cost", "USD", "unit cost"), Output("price", "USD", "selling price"),
             Output("profit", "USD", "price - cost"), Output("markup", "%", "(price - cost)/cost"),
             Output("margin", "%", "(price - cost)/price")],
    formula=[("markup = (P - C)/C ; margin = (P - C)/P ; P = C (1 + markup) = C / (1 - margin)", HORNGREN15),
             "margin = markup/(1 + markup) ; markup = margin/(1 - margin)"],
    assumptions=["single unit price and cost", "margin here is gross margin (before overhead)"],
    citations=[HORNGREN15],
    constraints=[Constraint.exactly(2, ["cost", "price", "markup", "margin"]),
                 Constraint("cost or price is given", lambda v: v["cost"] is not None or v["price"] is not None,
                            fix="markup and margin alone fix only the ratio; give the cost or the price too")],
    confidence="high",
    tags=["markup", "margin", "gross margin", "pricing", "selling price", "profit margin", "cost plus"],
    golden=[
        Golden({"cost": "10 USD", "markup": "50 %"}, {"price": 15.0, "margin": 33.333333, "profit": 5.0},
               rel_tol=1e-7, source="hand: P = 10*1.5 = 15; margin = 5/15 = 33.333 %", kind="hand"),
        Golden({"cost": "10 USD", "margin": "50 %"}, {"price": 20.0, "markup": 100.0}, rel_tol=1e-12,
               source="hand: P = 10/(1 - 0.5) = 20; markup = 10/10 = 100 %", kind="hand"),
        Golden({"price": "100 USD", "margin": "25 %"}, {"cost": 75.0, "markup": 33.333333}, rel_tol=1e-7,
               source="hand: C = 100*(1 - 0.25) = 75; markup = 25/75 = 33.333 %", kind="hand"),
        Golden({"cost": "10 USD", "markup": "200 %"}, {"price": 30.0, "margin": 66.666667}, rel_tol=1e-7,
               source="hand: P = 10*(1 + 2) = 30; margin = 20/30 = 66.667 % (above the 100 % soft limit: computed, "
                      "with a warning)", kind="hand"),
        Golden({"markup": "50 %", "margin": "20 %"}, raises="InputError",
               source="neither cost nor price given -> refused", kind="hand"),
    ],
)
def markup_margin_price(cost, price, markup, margin):
    c, p = cost, price
    if c is not None and p is None:
        p = c * (1.0 + markup) if markup is not None else c / (1.0 - margin)
    elif p is not None and c is None:
        c = p / (1.0 + markup) if markup is not None else p * (1.0 - margin)
    warn = ["price is below cost: negative markup and margin"] if p < c else []
    return {"cost": c, "price": p, "profit": p - c, "markup": H.pct((p - c) / c), "margin": H.pct((p - c) / p),
            "_warnings": warn}


def _ceil_parts(x: float) -> int:
    """ceil(x) that ignores float round-off: an exact whole number of parts must not round up by one part.

    x = q N (1 + a) carries a few ulps of error (a = '10 %' is the float 0.1, not 1/10), so a fixed 1e-9 slack
    fails above ~1e7 parts. The slack is 16 ulp(x) (relative ~4e-15), at least 1e-9; checked against exact
    fractions for q = 0.001..100, N = 1..1e7, attrition 0..100 % in 0.1 % steps (tests)."""
    return int(math.ceil(x - max(1e-9, 16.0 * math.ulp(x))))


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="bom_cost_rollup",
    title="BOM cost roll-up: parts to order, cost per assembly with attrition, NRE and labor",
    description="Bill-of-materials cost for a build of N assemblies: for each line, parts to order = ceil(qty "
                "per assembly x N x (1 + attrition)) and line cost = parts to order x unit cost; plus NRE "
                "(setup, stencil, tooling) spread over the build and assembly labor per unit.",
    inputs=[Input("quantities_per_assembly", "1", "quantity of each BOM line used in one assembly", many=True, gt=0,
                  min_items=1, max_items=500, aliases=("quantities", "qty")),
            Input("unit_costs", "USD", "unit price of each BOM line at the order quantity", many=True, min=0,
                  min_items=1, max_items=500, aliases=("prices",)),
            Input("build_quantity", "1", "number of assemblies to build", integer=True, min=1, max=10000000,
                  aliases=("units", "n")),
            Input("attrition", "1", "extra fraction ordered per line for scrap/feeder loss, e.g. '5 %' (omit = "
                                    "none)", many=True, optional=True, min=0, max=1, min_items=1, max_items=500),
            Input("nre_cost", "USD", "one-time cost for the whole build (setup, stencil, tooling, fixtures)", min=0,
                  default="0 USD", default_note="no NRE"),
            Input("labor_cost_per_unit", "USD", "assembly/test cost per assembly", min=0, default="0 USD",
                  default_note="materials only"),
            Input("line_names", "text", "BOM line names (optional)", many=True, optional=True, min_items=1,
                  max_items=500)],
    outputs=[Output("order_quantities", "1", "parts to order per line", integer=True, many=True),
             Output("line_costs", "USD", "cost of each line for the whole build", many=True),
             Output("material_cost_total", "USD", "sum of line costs"),
             Output("material_cost_per_assembly", "USD", "material cost / build quantity"),
             Output("nre_per_assembly", "USD", "NRE / build quantity"),
             Output("cost_per_assembly", "USD", "material + NRE + labor per assembly"),
             Output("total_build_cost", "USD", "cost of the whole build"),
             Output("most_expensive_line", "text", "line with the largest cost")],
    formula=[("order_j = ceil(q_j N (1 + a_j)) ; line_j = order_j c_j (unit method)", BT_UNIT),
             "cost per assembly = sum(line_j)/N + NRE/N + labor"],
    assumptions=["unit prices already reflect the order quantity (use volume_price_breaks per line)",
                 "attrition applied per line before rounding up to whole parts (float round-off of a few ulps "
                 "is ignored, so an exact whole count such as 5 x 5000000 x 1.10 is not rounded up by one)"],
    citations=[BT_UNIT],
    constraints=[Constraint("all BOM lists have the same length",
                            lambda v: len({len(v[k]) for k in ("quantities_per_assembly", "unit_costs", "attrition",
                                                               "line_names") if v.get(k) is not None}) == 1,
                            fix="give one entry per BOM line in every list")],
    confidence="high",
    tags=["bom", "bill of materials", "bom cost", "pcb cost", "cost per board", "attrition", "nre",
          "cost roll-up", "build cost"],
    golden=[
        Golden({"quantities_per_assembly": [2, 1], "unit_costs": ["0.10 USD", "1.50 USD"], "build_quantity": 100,
                "attrition": ["5 %", "0 %"], "nre_cost": "200 USD", "labor_cost_per_unit": "3 USD",
                "line_names": ["R1 10k", "U1 MCU"]},
               {"order_quantities": [210, 100], "line_costs": [21.0, 150.0], "material_cost_total": 171.0,
                "material_cost_per_assembly": 1.71, "nre_per_assembly": 2.0, "cost_per_assembly": 6.71,
                "total_build_cost": 671.0, "most_expensive_line": "U1 MCU"}, rel_tol=1e-12,
               source="hand: ceil(2*100*1.05) = 210, 210*0.10 = 21; 100*1.50 = 150; 171/100 = 1.71; 200/100 = 2; "
                      "1.71 + 2 + 3 = 6.71; total 171 + 200 + 300 = 671", kind="hand"),
        Golden({"quantities_per_assembly": [5, 3], "unit_costs": ["0.001 USD", "0.002 USD"],
                "build_quantity": 5000000, "attrition": ["10 %", "10 %"]},
               {"order_quantities": [27500000, 16500000], "line_costs": [27500.0, 33000.0]}, rel_tol=1e-12,
               source="hand: 5*5000000*1.10 = 27500000 exactly (not 27500001); 3*5000000*1.10 = 16500000; "
                      "27500000*0.001 = 27500; 16500000*0.002 = 33000", kind="hand"),
        Golden({"quantities_per_assembly": [4, 10], "unit_costs": ["0.25 USD", "0.02 USD"], "build_quantity": 10},
               {"order_quantities": [40, 100], "line_costs": [10.0, 2.0], "cost_per_assembly": 1.2}, rel_tol=1e-12,
               source="hand: 4*10 = 40 -> 10.00; 10*10 = 100 -> 2.00; (10 + 2)/10 = 1.20", kind="hand"),
    ],
)
def bom_cost_rollup(quantities_per_assembly, unit_costs, build_quantity, attrition, nre_cost, labor_cost_per_unit,
                    line_names):
    k = len(unit_costs)
    att = attrition or [0.0] * k
    names = line_names or [f"line {j + 1}" for j in range(k)]
    orders = [_ceil_parts(q * build_quantity * (1.0 + a)) for q, a in zip(quantities_per_assembly, att)]
    lines = [o * c for o, c in zip(orders, unit_costs)]
    mat = sum(lines)
    n = build_quantity
    return {"order_quantities": orders, "line_costs": lines, "material_cost_total": mat,
            "material_cost_per_assembly": mat / n, "nre_per_assembly": nre_cost / n,
            "cost_per_assembly": mat / n + nre_cost / n + labor_cost_per_unit,
            "total_build_cost": mat + nre_cost + labor_cost_per_unit * n,
            "most_expensive_line": names[max(range(k), key=lambda j: lines[j])]}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="volume_price_breaks",
    title="Volume price breaks: unit price at a quantity and cheapest order quantity",
    description="All-units quantity discount (distributor price breaks): the unit price of the highest break not "
                "above the order quantity applies to all units. Finds the cost of the quantity needed and checks "
                "whether ordering up to a higher break is cheaper overall (e.g. 100 resistors cost less than 80).",
    inputs=[Input("break_quantities", "1", "price-break quantities, ascending (first = minimum order)", many=True,
                  integer=True, min=1, min_items=1, max_items=50),
            Input("unit_prices", "USD", "unit price at each break", many=True, min=0, min_items=1, max_items=50),
            Input("quantity_needed", "1", "number of parts needed", integer=True, min=1, aliases=("quantity",))],
    outputs=[Output("unit_price", "USD", "unit price at the quantity needed"),
             Output("cost_at_needed_quantity", "USD", "cost of buying exactly the quantity needed (or the "
                                                      "minimum order)"),
             Output("best_order_quantity", "1", "order quantity with the lowest total cost", integer=True),
             Output("best_order_cost", "USD", "total cost at the best order quantity"),
             Output("best_unit_price", "USD", "unit price at the best order quantity"),
             Output("savings", "USD", "cost_at_needed_quantity - best_order_cost"),
             Output("extra_parts", "1", "spare parts received with the best order", integer=True)],
    formula=[("price(Q) = p_k for b_k <= Q < b_(k+1) (all-units discount); cost = Q price(Q)", NAHMIAS7),
             "candidates: Q_needed and every break above it; choose the lowest cost (ties -> smaller Q)"],
    assumptions=["all-units discount (the break price applies to every unit)", "spare parts have no value",
                 "no shipping or reel fees"],
    citations=[NAHMIAS7],
    constraints=[Constraint("same length", lambda v: len(v["break_quantities"]) == len(v["unit_prices"]),
                            fix="give one unit price per break quantity"),
                 Constraint("break_quantities ascending",
                            lambda v: all(a < b for a, b in zip(v["break_quantities"], v["break_quantities"][1:])),
                            fix="list the break quantities in increasing order without repeats")],
    confidence="high",
    tags=["price break", "quantity discount", "volume pricing", "moq", "digikey", "mouser", "reel",
          "cheapest quantity to buy", "bom pricing"],
    golden=[
        Golden({"break_quantities": [1, 10, 100], "unit_prices": ["0.50 USD", "0.30 USD", "0.10 USD"],
                "quantity_needed": 80},
               {"unit_price": 0.3, "cost_at_needed_quantity": 24.0, "best_order_quantity": 100, "best_order_cost": 10.0,
                "savings": 14.0, "extra_parts": 20}, rel_tol=1e-12,
               source="hand: 80 parts at 0.30 = 24.00; 100 parts at 0.10 = 10.00 -> order 100, save 14.00",
               kind="hand"),
        Golden({"break_quantities": [1, 10, 100], "unit_prices": ["0.50 USD", "0.30 USD", "0.10 USD"],
                "quantity_needed": 5},
               {"cost_at_needed_quantity": 2.5, "best_order_quantity": 5, "savings": 0.0}, rel_tol=1e-12, abs_tol=1e-12,
               source="hand: 5*0.50 = 2.50 < 10*0.30 = 3.00 < 100*0.10 = 10.00 -> buy 5", kind="hand"),
    ],
)
def volume_price_breaks(break_quantities, unit_prices, quantity_needed):
    def price(q):
        p = None
        for b, u in zip(break_quantities, unit_prices):
            if q >= b:
                p = u
        return p

    warn = []
    q0 = quantity_needed
    if q0 < break_quantities[0]:
        warn.append(f"{q0} is below the minimum order {break_quantities[0]}; the minimum order is used")
        q0 = break_quantities[0]
    cands = [q0] + [b for b in break_quantities if b > q0]
    costs = [(q * price(q), q) for q in cands]
    best_cost, best_q = min(costs, key=lambda x: (x[0], x[1]))
    c0 = q0 * price(q0)
    return {"unit_price": price(q0), "cost_at_needed_quantity": c0, "best_order_quantity": best_q,
            "best_order_cost": best_cost, "best_unit_price": price(best_q), "savings": c0 - best_cost,
            "extra_parts": best_q - quantity_needed, "_warnings": warn}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="learning_curve",
    title="Learning curve: time (and cost) of the Nth unit, cumulative and average time",
    description="Log-linear learning curve: each doubling of cumulative quantity multiplies the time by the "
                "learning rate (80 % curve: unit 2 takes 80 % of unit 1). 'unit' model: T_N = T_1 N^b; "
                "'cumulative_average' model (Wright 1936): the AVERAGE of the first N units is T_1 N^b; "
                "b = log2(learning rate).",
    inputs=[Input("first_unit_time", "h", "time (labor hours) for the first unit", gt=0, aliases=("t1",)),
            Input("learning_rate", "1", "learning rate per doubling, e.g. '80 %'", gt=0, max=1, soft_min=0.6,
                  soft_note="most published curves lie between 60 % and 100 %",
                  range_note="a fraction: '80 %' = 0.8; 100 % = no learning"),
            Input("unit_number", "1", "unit number N (cumulative quantity)", integer=True, min=1, max=200000,
                  aliases=("n", "quantity")),
            Input("model", description="which quantity follows the power law",
                  choices={"unit": "unit formulation (unit theory, Crawford): the time of unit N is T1 N^b "
                                   "(GAO-20-195G App. VII)",
                           "cumulative_average": "cumulative-average (Wright) model: the average time of the "
                                                 "first N units is T1 N^b"},
                  default="unit", default_note="unit formulation Y = A X^b with Y = cost of the Xth unit (GAO-20-195G "
                                               "App. VII 'Unit Formulation')"),
            Input("labor_rate", "USD/h", "labor cost per hour (for the cost outputs)", min=0, default="0 USD/h",
                  default_note="0 = cost outputs are zero")],
    outputs=[Output("unit_time", "h", "time of unit N"),
             Output("cumulative_time", "h", "total time of units 1..N"),
             Output("average_time", "h", "average time per unit over 1..N"),
             Output("exponent", "1", "b = ln(learning rate)/ln 2"),
             Output("unit_cost", "USD", "unit_time x labor_rate"),
             Output("cumulative_cost", "USD", "cumulative_time x labor_rate")],
    formula=[("b = ln(LR)/ln 2 ; Y = T_1 N^b", GAO_LC),
             ("unit model: T_N = T_1 N^b (Y = cost of the Nth unit) ; cumulative = sum_{k=1..N} T_1 k^b", GAO_LC),
             ("cumulative-average model: avg_N = T_1 N^b (Y = average of the first N units) ; cumulative = N avg_N ; "
              "T_N = cum_N - cum_(N-1)", WRIGHT1936)],
    assumptions=["constant learning rate over the range", "no interruptions (forgetting) or design changes"],
    citations=[GAO_LC, WRIGHT1936],
    confidence="medium",
    accuracy="the log-linear law is an empirical model; real learning rates vary with process and labor content",
    tags=["learning curve", "experience curve", "wright", "production time", "labor hours", "cost reduction",
          "80% curve"],
    golden=[
        Golden({"first_unit_time": "1000 h", "learning_rate": "80 %", "unit_number": 3},
               {"unit_time": 702.0, "exponent": -0.322}, tol={"unit_time": 1e-3, "exponent": 2e-3},
               source="GAO-20-195G (2020) App. VII 'Unit Formulation' example: first unit $1,000, 80 % slope, b = "
                      "ln 0.8/ln 2 = -0.322; cost of the third unit Y = 1000*3^-0.322 = $702 (second $800, fourth "
                      "$640); hours used in place of dollars (same law)", kind="published"),
        Golden({"first_unit_time": "1000 h", "learning_rate": "80 %", "unit_number": 4},
               {"unit_time": 640.0}, tol={"unit_time": 1e-9},
               source="GAO-20-195G (2020) App. VII 'Unit Formulation' example: cost of the fourth unit = $640 "
                      "(= 1000*0.8^2)", kind="published"),
        Golden({"first_unit_time": "100 h", "learning_rate": "80 %", "unit_number": 8},
               {"unit_time": 51.2, "cumulative_time": 534.59135, "average_time": 66.823919, "exponent": -0.32192809},
               rel_tol=1e-7,
               source="hand: b = ln 0.8/ln 2 = -0.3219281; T_8 = 100*0.8^3 = 51.2 h; units 1..8: 100, 80, 70.210, 64, "
                      "59.564, 56.168, 53.449, 51.2 -> sum 534.591 h, average 66.824 h", kind="hand"),
        Golden({"first_unit_time": "100 h", "learning_rate": "80 %", "unit_number": 4, "model": "cumulative_average"},
               {"average_time": 64.0, "cumulative_time": 256.0, "unit_time": 45.368889}, rel_tol=1e-7,
               source="hand: avg_4 = 100*0.8^2 = 64; cum = 256; cum_3 = 3*100*3^b = 210.63111; T_4 = 256 - "
                      "210.63111 = 45.36889", kind="hand"),
        Golden({"first_unit_time": "2 h", "learning_rate": "80 %", "unit_number": 2, "labor_rate": "50 USD/h"},
               {"unit_time": 1.6, "unit_cost": 80.0, "cumulative_cost": 180.0}, rel_tol=1e-12,
               source="hand: T_2 = 2*0.8 = 1.6 h -> 80 USD; cumulative 3.6 h -> 180 USD", kind="hand"),
    ],
)
def learning_curve(first_unit_time, learning_rate, unit_number, model, labor_rate):
    b = math.log(learning_rate) / math.log(2.0)
    n = unit_number
    if model == "unit":
        unit = first_unit_time * n ** b
        cum = sum(first_unit_time * k ** b for k in range(1, n + 1))
    else:
        cum = first_unit_time * n ** (b + 1.0)
        unit = cum - (first_unit_time * (n - 1) ** (b + 1.0) if n > 1 else 0.0)
    return {"unit_time": unit, "cumulative_time": cum, "average_time": cum / n, "exponent": b,
            "unit_cost": unit * labor_rate, "cumulative_cost": cum * labor_rate}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="cost_capacity_scaling",
    title="Cost-capacity (six-tenths rule) scaling of equipment or plant cost to a new size",
    description="Estimates the cost of a different size of the same kind of equipment or plant: C2 = C1 (Q2/Q1)^x "
                "with a cost-capacity exponent x (0.6 by the six-tenths rule; equipment-specific exponents are "
                "better). Capacities are plain numbers in the same unit (litres, kW, parts/h).",
    inputs=[Input("known_cost", "USD", "cost of the known size C1", gt=0),
            Input("known_capacity", "1", "capacity of the known size Q1 (plain number)", gt=0),
            Input("new_capacity", "1", "capacity of the new size Q2 (same unit as Q1)", gt=0),
            Input("exponent", "1", "cost-capacity exponent x", gt=0, max=1.5, default=0.6,
                  default_note="six-tenths rule (Blank & Tarquin 7e Sec. 15.4); use the equipment-specific value "
                               "when known", soft_min=0.3, soft_max=1.0,
                  soft_note="published exponents for equipment mostly lie between about 0.3 and 1")],
    outputs=[Output("estimated_cost", "USD", "C2"), Output("capacity_ratio", "1", "Q2/Q1"),
             Output("cost_ratio", "1", "C2/C1"),
             Output("unit_cost_change", "%", "change of cost per unit of capacity")],
    formula=[("C2 = C1 (Q2/Q1)^x", BT_CAPACITY)],
    assumptions=["same technology and cost basis (date, location) for both sizes; escalate with cost_index_update "
                 "first", "within the size range where the exponent was fitted"],
    citations=[BT_CAPACITY],
    confidence="medium",
    accuracy="order-of-magnitude (study) estimate; the exponent varies by equipment type",
    tags=["cost capacity", "six tenths rule", "power sizing", "scale up cost", "cost estimate", "economy of scale"],
    golden=[
        Golden({"known_cost": "100000 USD", "known_capacity": 1000, "new_capacity": 2000},
               {"estimated_cost": 151571.65665, "cost_ratio": 1.5157165665, "unit_cost_change": -24.214171675},
               rel_tol=1e-8,
               source="hand: 2^0.6 = 1.5157165665 -> 151571.66 USD; per unit 1.5157165665/2 - 1 = -24.2141717 %",
               kind="hand"),
        Golden({"known_cost": "50000 USD", "known_capacity": 200, "new_capacity": 500, "exponent": 0.6},
               {"estimated_cost": 86643.105394}, rel_tol=1e-8, source="hand: 50000*2.5^0.6 = 50000*1.7328621 = "
                                                                     "86643.11 USD", kind="hand"),
    ],
)
def cost_capacity_scaling(known_cost, known_capacity, new_capacity, exponent):
    r = new_capacity / known_capacity
    k = r ** exponent
    return {"estimated_cost": known_cost * k, "capacity_ratio": r, "cost_ratio": k,
            "unit_cost_change": H.pct(k / r - 1.0)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="economic_order_quantity",
    title="Economic order quantity (EOQ, Harris lot size) and annual inventory cost",
    description="Order (or batch) size that minimizes ordering/setup cost plus holding cost: Q* = sqrt(2 D S / H), "
                "with annual demand D, cost per order S and holding cost H per unit per year.",
    inputs=[Input("annual_demand", "1", "units used per year (plain number)", gt=0, aliases=("demand",)),
            Input("order_cost", "USD", "fixed cost per order or setup (shipping, handling, machine setup)", gt=0,
                  aliases=("setup_cost",)),
            Input("holding_cost", "USD", "cost to hold ONE unit for ONE year (storage, capital, obsolescence)", gt=0)],
    outputs=[Output("eoq", "1", "economic order quantity Q*"),
             Output("orders_per_year", "1", "D / Q*"),
             Output("cycle_time", "yr", "time between orders Q*/D"),
             Output("total_annual_cost", "USD", "ordering + holding cost per year at Q*: D S/Q + H Q/2")],
    formula=[("Q* = sqrt(2 D S / H) ; TC = D S / Q + H Q / 2", HARRIS1913), ("same EOQ model", NAHMIAS7)],
    assumptions=["constant, known demand", "instant replenishment, no shortages", "no quantity discounts "
                 "(check volume_price_breaks)"],
    citations=[HARRIS1913, NAHMIAS7],
    confidence="high",
    tags=["eoq", "economic order quantity", "economic lot size", "optimal order quantity", "lot size", "batch size",
          "inventory", "how many to order", "holding cost", "ordering cost"],
    golden=[
        Golden({"annual_demand": 1000, "order_cost": "10 USD", "holding_cost": "0.5 USD"},
               {"eoq": 200.0, "orders_per_year": 5.0, "cycle_time": 0.2, "total_annual_cost": 100.0}, rel_tol=1e-12,
               source="hand: sqrt(2*1000*10/0.5) = sqrt(40000) = 200; 1000/200 = 5; TC = 5*10 + 0.5*100 = 100",
               kind="hand"),
        Golden({"annual_demand": 12000, "order_cost": "50 USD", "holding_cost": "2 USD"},
               {"eoq": 774.59667, "total_annual_cost": 1549.1933}, rel_tol=1e-7,
               source="hand: sqrt(2*12000*50/2) = sqrt(600000) = 774.597; TC = sqrt(2*D*S*H) = sqrt(2400000) = "
                      "1549.19", kind="hand"),
    ],
)
def economic_order_quantity(annual_demand, order_cost, holding_cost):
    q = math.sqrt(2.0 * annual_demand * order_cost / holding_cost)
    return {"eoq": q, "orders_per_year": annual_demand / q, "cycle_time": q / annual_demand,
            "total_annual_cost": annual_demand * order_cost / q + holding_cost * q / 2.0}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="total_cost_of_ownership",
    title="Total cost of ownership (TCO): present worth, equivalent annual cost, cost per use",
    description="Life-cycle cost of owning an asset (car, printer, machine, tool): purchase price, operating cost "
                "each year (optionally growing by a percentage), resale value at the end, all discounted at a "
                "rate i. Gives the nominal total, the present worth, the equivalent annual cost and the cost per "
                "unit of use (per mile, per print hour, per part).",
    inputs=[Input("purchase_price", "USD", "purchase price paid now", gt=0, aliases=("price", "first_cost")),
            Input("years", "1", "ownership period in years", integer=True, min=1, max=50, aliases=("n", "life")),
            H.rate_input("discount_rate", "discount / interest rate per year (opportunity cost of money)",
                         soft_max=0.5, aliases=("rate", "i")),
            Input("annual_operating_cost", "USD", "operating cost in year 1 (fuel/energy, maintenance, insurance)",
                  min=0, default="0 USD", default_note="purchase and resale only", aliases=("aoc",)),
            H.rate_input("operating_cost_growth", "yearly growth of the operating cost", allow_negative=True,
                         soft_max=0.3, default=0, default_note="constant operating cost"),
            Input("resale_value", "USD", "resale / salvage value at the end of the period", min=0, default="0 USD",
                  default_note="no resale value", aliases=("salvage_value",)),
            Input("annual_usage", "1", "uses per year as a plain number (miles, print hours, parts)", gt=0,
                  default=1, default_note="1 = cost per use equals the equivalent annual cost")],
    outputs=[Output("total_nominal_cost", "USD", "price + sum of operating costs - resale (undiscounted)"),
             Output("present_worth_cost", "USD", "present worth of all costs net of resale"),
             Output("equivalent_annual_cost", "USD", "PW x (A/P,i,n)"),
             Output("monthly_equivalent", "USD", "equivalent annual cost / 12 (budgeting figure)"),
             Output("cost_per_use", "USD", "equivalent annual cost / annual usage")],
    formula=[("PW = P + sum_{t=1..n} AOC_1 (1+g)^(t-1)/(1+i)^t - S/(1+i)^n", BT_LCC),
             ("geometric gradient of the operating cost", BT_GEOM), ("EAC = PW (A/P,i,n)", BT_CR),
             "cost per use = EAC / annual usage"],
    assumptions=["costs at the end of each year, price now, resale at the end of year n",
                 "financing cost not included (use loan_payment; at a loan rate equal to i it does not change PW)"],
    citations=[BT_LCC, BT_GEOM, BT_CR],
    constraints=[Constraint("resale_value <= purchase_price", lambda v: v["resale_value"] <= v["purchase_price"],
                            fix="resale value above the price is not a cost of ownership problem")],
    confidence="high",
    tags=["total cost of ownership", "tco", "life cycle cost", "cost per mile", "cost of owning a car",
          "cost per print hour", "ownership cost"],
    golden=[
        Golden({"purchase_price": "30000 USD", "years": 5, "discount_rate": "5 %", "annual_operating_cost": "3000 USD",
                "resale_value": "12000 USD", "annual_usage": 12000},
               {"total_nominal_cost": 33000.0, "present_worth_cost": 33586.116014,
                "equivalent_annual_cost": 7757.546366,
                "cost_per_use": 0.64646220}, rel_tol=1e-8,
               source="hand: PW = 30000 + 3000*(P/A,5%,5) - 12000/1.05^5 = 30000 + 3000*4.3294767 - 9402.3134 = "
                      "33586.1160; EAC = 33586.1160*(A/P,5%,5) = 33586.1160*0.2309748 = 7757.5464; per mile "
                      "7757.5464/12000 = 0.646462", kind="hand"),
        Golden({"purchase_price": "1000 USD", "years": 3, "discount_rate": "8 %", "annual_operating_cost": "200 USD",
                "operating_cost_growth": "3 %", "resale_value": "300 USD"},
               {"total_nominal_cost": 1318.18, "present_worth_cost": 1292.082635, "equivalent_annual_cost": 501.371365},
               rel_tol=1e-8,
               source="hand: costs 200, 206, 212.18; nominal 1000 + 618.18 - 300 = 1318.18; PW = 1000 + 200/1.08 + "
                      "206/1.1664 + 212.18/1.259712 - 300/1.259712 = 1292.0826; EAC = 1292.0826/2.5770970 = 501.3714",
               kind="hand"),
    ],
)
def total_cost_of_ownership(purchase_price, years, discount_rate, annual_operating_cost, operating_cost_growth,
                            resale_value, annual_usage):
    n, i, g = years, discount_rate, operating_cost_growth
    costs = [annual_operating_cost * H.fp(g, t - 1) for t in range(1, n + 1)]
    pw = purchase_price + sum(c * H.pf(i, t) for t, c in enumerate(costs, start=1)) - resale_value * H.pf(i, n)
    eac = pw * H.ap(i, n)
    return {"total_nominal_cost": purchase_price + sum(costs) - resale_value, "present_worth_cost": pw,
            "equivalent_annual_cost": eac, "monthly_equivalent": eac / 12.0, "cost_per_use": eac / annual_usage}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="operating_energy_cost",
    title="Electricity running cost of a device (kWh and cost per hour, month, year)",
    description="Energy and electricity cost of a device drawing an average power for some hours per day: "
                "E = P x hours x days; cost = E x price (3D printer, PC, server, heater, compressor).",
    inputs=[Input("power", "W", "average electrical power drawn while running", gt=0),
            Input("hours_per_day", "h", "running time per day", gt=0, max="24 h"),
            Input("electricity_price", "USD/kWh", "electricity price", min=0, aliases=("price",)),
            Input("days_per_year", "1", "days per year the device runs", integer=True, min=1, max=366, default=365,
                  default_note="runs every day")],
    outputs=[Output("energy_per_year", "kWh", "energy used per year"),
             Output("cost_per_year", "USD", "electricity cost per year"),
             Output("cost_per_month", "USD", "cost per year / 12"),
             Output("cost_per_hour", "USD/h", "cost per running hour")],
    formula=[("E = P t ; kWh = 3.6 MJ", SI_BROCHURE), ("cost = E x price (unit method)", BT_UNIT)],
    assumptions=["constant average power while running; standby power not included", "flat electricity tariff"],
    citations=[SI_BROCHURE, BT_UNIT],
    confidence="high",
    tags=["electricity cost", "energy cost", "running cost", "kwh", "power bill", "3d printer electricity"],
    golden=[
        Golden({"power": "150 W", "hours_per_day": "4 h", "electricity_price": "0.15 USD/kWh"},
               {"energy_per_year": 219.0, "cost_per_year": 32.85, "cost_per_month": 2.7375, "cost_per_hour": 0.0225},
               rel_tol=1e-12, source="hand: 0.150 kW*4 h*365 = 219 kWh; 219*0.15 = 32.85 USD; /12 = 2.7375; "
                                     "0.15 kW*0.15 = 0.0225 USD/h", kind="hand"),
        Golden({"power": "1 kW", "hours_per_day": "24 h", "electricity_price": "20 cent/kWh", "days_per_year": 30},
               {"energy_per_year": 720.0, "cost_per_year": 144.0}, rel_tol=1e-12,
               source="hand: 1 kW*24 h*30 = 720 kWh; 720*0.20 = 144 USD", kind="hand"),
    ],
)
def operating_energy_cost(power, hours_per_day, electricity_price, days_per_year):
    kwh = power / 1000.0 * hours_per_day * days_per_year
    cost = kwh * electricity_price
    return {"energy_per_year": kwh, "cost_per_year": cost, "cost_per_month": cost / 12.0,
            "cost_per_hour": power / 1000.0 * electricity_price}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="vehicle_mileage_deduction",
    title="IRS standard mileage rate deduction for business, charity or medical driving",
    description="Deduction = miles driven x IRS standard mileage rate for the period (table "
                "eng_economics.irs_standard_mileage_rates, 2011-2026). Distances in km are converted.",
    inputs=[Input("distance", "mi", "distance driven for the purpose", gt=0, aliases=("miles",)),
            Input("period", description="tax period: a year, or year_h1/year_h2 for split years (2011, 2022, 2026)",
                  table="eng_economics.irs_standard_mileage_rates"),
            Input("purpose", description="purpose of the driving",
                  choices={"business": "business use", "charity": "service of a charitable organization",
                           "medical_moving": "medical, or armed-forces moving"},
                  default="business", default_note="business use rate")],
    outputs=[Output("rate", "cent/mi", "IRS standard mileage rate"), Output("deduction", "USD", "distance x rate")],
    formula=[("deduction = distance x rate(period, purpose)", IRS_MILEAGE)],
    assumptions=["standard mileage method chosen instead of actual expenses", "parking and tolls are extra"],
    citations=[IRS_MILEAGE],
    confidence="high",
    tags=["mileage rate", "irs mileage", "standard mileage", "business miles", "car expense deduction",
          "reimbursement per mile"],
    golden=[
        Golden({"distance": "10000 mi", "period": "2025"}, {"rate": 70.0, "deduction": 7000.0}, rel_tol=1e-12,
               source="hand: IRS 2025 business rate 70 cents/mile; 10000*0.70 = 7000 USD", kind="hand"),
        Golden({"distance": "1000 km", "period": "2024", "purpose": "medical_moving"},
               {"rate": 21.0, "deduction": 130.48795}, rel_tol=1e-7,
               source="hand: 1000 km = 621.37119 mi; IRS 2024 medical rate 21 cents/mile; 621.37119*0.21 = 130.48795 "
                      "USD", kind="hand"),
        Golden({"distance": "500 mi", "period": "2022_h2"}, {"deduction": 312.5}, rel_tol=1e-12,
               source="hand: IRS Jul-Dec 2022 business rate 62.5 cents/mile; 500*0.625 = 312.50 USD", kind="hand"),
    ],
)
def vehicle_mileage_deduction(distance, period, purpose):
    rate = get_table("eng_economics.irs_standard_mileage_rates").value(purpose, {"period": period})
    return {"rate": rate, "deduction": distance * rate / 100.0}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="weighted_decision_matrix",
    title="Weighted decision matrix (multi-attribute scoring) to choose between design options",
    description="Weighted evaluation of alternatives: R_j = sum_i w_i r_ij with the weights normalized to sum to "
                "1. Scores are given as ONE flat list, alternative by alternative: for 2 alternatives and 3 "
                "criteria pass [A_c1, A_c2, A_c3, B_c1, B_c2, B_c3]. Higher score is better.",
    inputs=[Input("weights", "1", "importance weight of each criterion (any positive scale; normalized here)",
                  many=True, min=0, min_items=1, max_items=50),
            Input("scores", "1", "scores of every alternative on every criterion, alternative by alternative "
                                 "(higher = better)", many=True, min_items=1, max_items=2500),
            Input("names", "text", "names of the alternatives (optional)", many=True, optional=True, min_items=1,
                  max_items=50)],
    outputs=[Output("weighted_scores", "1", "weighted score R_j of each alternative", many=True),
             Output("normalized_weights", "1", "weights scaled to sum to 1", many=True),
             Output("best", "text", "alternative with the highest weighted score"),
             Output("best_index", "1", "1-based position of the best alternative", integer=True)],
    formula=[("w_i' = w_i / sum w ; R_j = sum_i w_i' r_ij ; choose max R_j", BT_MAA)],
    assumptions=["scores on a common scale where higher is better (invert cost-type criteria before scoring)",
                 "criteria are independent (additive value model)", "ties go to the first alternative listed"],
    citations=[BT_MAA],
    constraints=[Constraint("sum(weights) > 0", lambda v: sum(v["weights"]) > 0,
                            fix="give at least one positive weight"),
                 Constraint("len(scores) is a multiple of len(weights)",
                            lambda v: len(v["scores"]) % len(v["weights"]) == 0,
                            fix="give one score per criterion for every alternative, alternative by alternative"),
                 Constraint("names match the number of alternatives",
                            lambda v: v.get("names") is None
                            or len(v["names"]) * len(v["weights"]) == len(v["scores"]),
                            fix="give one name per alternative")],
    confidence="high",
    tags=["decision matrix", "weighted scoring", "pugh matrix", "multi attribute", "trade study", "choose design",
          "selection matrix", "concept selection"],
    golden=[
        Golden({"weights": [3, 2, 5], "scores": [8, 6, 7, 5, 9, 8], "names": ["servo A", "servo B"]},
               {"weighted_scores": [7.1, 7.3], "normalized_weights": [0.3, 0.2, 0.5], "best": "servo B",
                "best_index": 2}, rel_tol=1e-12,
               source="hand: weights /10 -> 0.3, 0.2, 0.5; A = 0.3*8 + 0.2*6 + 0.5*7 = 7.1; B = 0.3*5 + 0.2*9 + 0.5*8 "
                      "= 7.3", kind="hand"),
        Golden({"weights": [1, 1], "scores": [4, 2, 3, 3, 1, 5]},
               {"weighted_scores": [3.0, 3.0, 3.0], "best": "alternative 1"}, rel_tol=1e-12,
               source="hand: equal weights: (4+2)/2 = 3, (3+3)/2 = 3, (1+5)/2 = 3; tie -> first", kind="hand"),
    ],
)
def weighted_decision_matrix(weights, scores, names):
    total = sum(weights)
    w = [x / total for x in weights]
    k = len(weights)
    n_alt = len(scores) // k
    rs = [sum(w[i] * scores[j * k + i] for i in range(k)) for j in range(n_alt)]
    nm = names or [f"alternative {j + 1}" for j in range(n_alt)]
    best = max(range(n_alt), key=lambda j: (rs[j], -j))
    return {"weighted_scores": rs, "normalized_weights": w, "best": nm[best], "best_index": best + 1}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="unit_price_comparison",
    title="Unit price comparison: cost per kg / per unit across package sizes",
    description="Price per unit of quantity for several offers (filament spools, resin bottles, cable reels, "
                "fastener boxes) and the cheapest one. Quantities are plain numbers in one common unit (kg, m, "
                "pieces).",
    inputs=[Input("prices", "USD", "price of each offer", many=True, min=0, min_items=2, max_items=200),
            Input("quantities", "1", "amount in each offer, all in the same unit (e.g. kg)", many=True, gt=0,
                  min_items=2, max_items=200),
            Input("names", "text", "names of the offers (optional)", many=True, optional=True, min_items=2,
                  max_items=200)],
    outputs=[Output("price_per_unit", "USD", "price / quantity for each offer", many=True),
             Output("cheapest", "text", "offer with the lowest price per unit"),
             Output("cheapest_index", "1", "1-based position of the cheapest offer", integer=True),
             Output("premium_over_cheapest", "%", "how much more each offer costs per unit than the cheapest",
                    many=True)],
    formula=[("unit price = price / quantity (unit method)", BT_UNIT)],
    assumptions=["equal quality; shipping and tax included in the prices if they differ"],
    citations=[BT_UNIT],
    constraints=[Constraint("same length", lambda v: len(v["prices"]) == len(v["quantities"])
                            and (v.get("names") is None or len(v["names"]) == len(v["prices"])),
                            fix="give one price and one quantity (and name) per offer")],
    confidence="high",
    tags=["unit price", "price per kg", "cost per unit", "cheapest", "compare prices", "filament price",
          "best deal"],
    golden=[
        Golden({"prices": ["20 USD", "45 USD", "18 USD"], "quantities": [1, 2.5, 0.75],
                "names": ["1 kg spool", "2.5 kg spool", "750 g spool"]},
               {"price_per_unit": [20.0, 18.0, 24.0], "cheapest": "2.5 kg spool", "cheapest_index": 2,
                "premium_over_cheapest": [11.111111, 0.0, 33.333333]}, rel_tol=1e-7, abs_tol=1e-12,
               source="hand: 20/1 = 20; 45/2.5 = 18; 18/0.75 = 24 -> cheapest 18 USD/kg; 20/18 - 1 = 11.11 %; "
                      "24/18 - 1 = 33.33 %", kind="hand"),
        Golden({"prices": ["5 USD", "8 USD"], "quantities": [100, 200]},
               {"price_per_unit": [0.05, 0.04], "cheapest_index": 2}, rel_tol=1e-12,
               source="hand: 5/100 = 0.05; 8/200 = 0.04 USD per piece", kind="hand"),
    ],
)
def unit_price_comparison(prices, quantities, names):
    u = [p / q for p, q in zip(prices, quantities)]
    j = min(range(len(u)), key=lambda x: u[x])
    nm = names or [f"offer {x + 1}" for x in range(len(u))]
    prem = [H.pct(x / u[j] - 1.0) if u[j] > 0 else 0.0 for x in u]
    return {"price_per_unit": u, "cheapest": nm[j], "cheapest_index": j + 1, "premium_over_cheapest": prem}
