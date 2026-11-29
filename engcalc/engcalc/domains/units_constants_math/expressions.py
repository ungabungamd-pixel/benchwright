"""evaluate_expression: a safe, unit-aware arithmetic engine so that a small model never does arithmetic itself.

Quantities are written in square brackets ([10 kN]) or as named variables ('L = 2 m'); every operation is
dimension-checked by the engcalc core Quantity type and the result is expressed in the requested unit."""
from __future__ import annotations

from engcalc.core import DimensionError, Golden, Input, InputError, Output, calculator, cite, fmt_number, parse_unit
from engcalc.core.units import si_unit_text

from ._expr import FUNCTION_LIST, eval_quantity, parse_variables
from ._refs import C_IEEE754, C_ISO80000_2, SI9, SI9_URL

_ANGLE = parse_unit("rad").dim


@calculator(
    id="evaluate_expression",
    title="Evaluate a math expression with units (safe calculator: no arithmetic by the model)",
    description="Evaluates an arithmetic expression exactly as written, with dimension checking: quantities in "
                "square brackets ([10 kN] * [2 m]) or named variables ('F = 10 kN'), operators + - * / ** ^ %, "
                "comparisons, 'a if cond else b', and math functions (sqrt, exp, ln, log10, sin, cos, tan, asin, "
                "atan2, sind, cosd, hypot, min, max, abs, floor, round, gamma, erf ...). The result is given in "
                "result_unit (any compatible unit) or in coherent SI units.",
    inputs=[Input("expression", "text", "expression, e.g. '[10 kN] * [2 m] / ([200 GPa] * [100 mm^2])' or "
                                        "'F * L / (E * A)' with variables", aliases=("expr", "formula")),
            Input("variables", "text", "variable definitions 'name = value unit', e.g. ['F = 10 kN', 'L = 2 m']",
                  many=True, optional=True, max_items=100, aliases=("vars",)),
            Input("result_unit", "text", "unit for the result (e.g. 'mm', 'MPa', 'kW'); omitted = SI",
                  optional=True, aliases=("unit", "to"))],
    outputs=[Output("value", "1", "numerical value of the result, in 'unit'", sig=10),
             Output("unit", "text", "unit of 'value'"),
             Output("result", "text", "result with its unit"),
             Output("si_value", "1", "value in coherent SI units", sig=12),
             Output("si_unit", "text", "coherent SI unit of the result"),
             Output("dimension", "text", "physical dimension of the result")],
    formula=["value = expression evaluated in IEEE 754 binary64 arithmetic on SI magnitudes, with dimensions "
             "tracked through every operation",
             "trigonometric functions take radians (or an angle quantity such as [30 deg]); sind/cosd/tand take "
             "degrees; asin/acos/atan/atan2 return angles",
             ("deg(x) = x * 180/pi: x in radians (or an angle quantity) -> the NUMBER of degrees; rad(x) = x * pi/180: "
              "a number of degrees -> an angle in radians (as math.degrees / math.radians in the numeric solvers)",
              C_ISO80000_2)],
    assumptions=["an absolute temperature in brackets ([25 degC]) is converted to kelvin; use delta_degC / K for "
                 "temperature differences", "^ means power (as **)", "no implicit multiplication: write 2*x"],
    citations=[C_ISO80000_2, C_IEEE754, cite(SI9, "Sec. 2.3.4 and 5.4 (quantity calculus: quantity = numerical "
                                                  "value x unit)", url=SI9_URL)],
    confidence="high",
    notes=["Functions: " + FUNCTION_LIST + "; constants pi, e, tau."],
    tags=["calculator", "evaluate", "expression", "formula", "arithmetic", "math", "compute", "units",
          "dimensional analysis", "unit check", "plug in numbers"],
    golden=[
        Golden({"expression": "[10 kN] * [2 m] / ([200 GPa] * [100 mm^2])", "result_unit": "mm"},
               {"value": 1.0, "unit": "mm", "dimension": "length"}, rel_tol=1e-12,
               source="hand: delta = F L/(E A) = 10e3*2/(200e9*100e-6) = 1e-3 m = 1 mm", kind="hand"),
        Golden({"expression": "k * A * dT / L", "variables": ["k = 1.7 W/(m*K)", "A = 0.6 m^2", "dT = 250 K",
                                                             "L = 0.15 m"], "result_unit": "W"},
               {"value": 1700.0}, rel_tol=1e-12,
               source="Incropera et al., Fundamentals of Heat and Mass Transfer 7e, Example 1.1: q = k A dT/L = "
                      "1700 W", kind="published"),
        Golden({"expression": "sqrt(2)"}, {"value": 1.41421356237, "dimension": "dimensionless"}, rel_tol=1e-11,
               source="hand: 1.41421356237^2 = 2.0000000000", kind="hand"),
        Golden({"expression": "sind(30) + cos(pi) + 2^3"}, {"value": 7.5}, rel_tol=1e-12,
               source="hand: 0.5 + (-1) + 8 = 7.5", kind="hand"),
        Golden({"expression": "deg(pi/2)"}, {"value": 90.0, "dimension": "dimensionless"}, rel_tol=1e-12,
               source="hand: deg(x) = x*180/pi, so deg(pi/2) = (pi/2)*180/pi = 90 (degrees)", kind="hand"),
        Golden({"expression": "deg([0.5 rad]) + deg(asin(1))"}, {"value": 118.6478897565}, rel_tol=1e-11,
               source="hand: 0.5*180/pi = 28.6478897565 deg; asin(1) = pi/2 -> 90 deg; sum = 118.6478897565",
               kind="hand"),
        Golden({"expression": "rad(180)"}, {"value": 3.14159265359, "unit": "rad", "dimension": "angle"},
               rel_tol=1e-11, source="hand: rad(x) = x*pi/180, so rad(180) = pi = 3.14159265359 rad", kind="hand"),
        Golden({"expression": "rad(180)", "result_unit": "deg"}, {"value": 180.0, "unit": "deg"}, rel_tol=1e-12,
               source="hand: rad(180) = pi rad = 180 deg", kind="hand"),
        Golden({"expression": "deg([2 m])"}, raises="DimensionError",
               source="deg() needs radians (a plain number or an angle), not a length", kind="hand"),
        Golden({"expression": "[1 m] + [1 s]"}, raises="DimensionError",
               source="adding a length to a time is refused", kind="hand"),
        Golden({"expression": "[2 m] * [3 m]", "result_unit": "kg"}, raises="DimensionError",
               source="an area cannot be expressed in kg", kind="hand"),
        Golden({"expression": "__import__('os').system('dir')"}, raises="InputError",
               source="anything outside the arithmetic whitelist is refused", kind="hand"),
    ],
)
def evaluate_expression(expression, variables, result_unit):
    env, notes = parse_variables(variables)
    q, notes2 = eval_quantity(expression, env)
    notes += notes2
    si_u = si_unit_text(q.dim)
    if q.dim == _ANGLE:
        si_u = "rad"
    if result_unit is not None and str(result_unit).strip():
        ru = str(result_unit).strip()
        try:
            u = parse_unit(ru)
        except Exception as e:     # UnitError carries the fix
            raise InputError(f"result_unit: {getattr(e, 'message', e)}", fix=getattr(e, "fix", ""),
                             field="result_unit") from None
        want = u.level.ref_dim if (u.level is not None and not u.level.is_ratio) else u.dim
        if want != q.dim:
            raise DimensionError(f"the result has dimension {q.dim.name()} ({q.si:g} {si_u}) and cannot be "
                                 f"expressed in {ru!r} ({u.quantity})", fix=f"use a {q.dim.name()} unit such as "
                                                                          f"'{si_u}'", field="result_unit")
        val = q.to(ru)
        unit = ru
    else:
        val, unit = q.si, si_u
    shown = "" if unit in ("1", "") else " " + unit
    return {"value": val, "unit": unit, "result": f"{fmt_number(val, 10)}{shown}", "si_value": q.si,
            "si_unit": si_u, "dimension": q.dim.name(), "_warnings": notes}
