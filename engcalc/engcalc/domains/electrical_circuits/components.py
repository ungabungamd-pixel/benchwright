"""Component values: nearest E-series resistor and capacitor, best E-series resistor pair for a divider,
regulator feedback divider (FB-pin and LM317-style), resistor colour code (decode and encode)."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, InputError, Output, RangeError, calculator, get_table

from . import _refs as R
from ._helpers import ESERIES_CHOICES, neighbours, record_series_value, series_mantissas, series_values_between


def _std(value: float, series: str) -> dict:
    lo, hi, near, mant = neighbours(value, series_mantissas(series))
    record_series_value(series, mant)
    return {"nearest": near, "next_lower": lo, "next_higher": hi, "error": 100.0 * (near - value) / value}


_STD_FORMULA = ["candidates m * 10^k for the mantissas m of the series",
                "nearest = candidate minimising |ln(candidate / value)| (geometric distance)"]


@calculator(
    id="resistor_standard_value",
    title="Nearest standard (E-series) resistor value, next lower and next higher",
    description="Nearest E3/E6/E12/E24/E48/E96 preferred resistor value to a calculated resistance, the next "
                "lower and next higher standard values and the error of the nearest one.",
    inputs=[Input("resistance", "ohm", "calculated resistance", gt=0, max="1 Gohm"),
            Input("series", description="E series", choices=ESERIES_CHOICES)],
    outputs=[Output("nearest", "ohm", "nearest standard value"), Output("next_lower", "ohm", "standard value <= input"),
             Output("next_higher", "ohm", "standard value >= input"),
             Output("error", "%", "(nearest - resistance) / resistance")],
    formula=_STD_FORMULA,
    assumptions=["preferred values exactly as tabulated in IEC 60063 (no tolerance applied)"],
    citations=[R.ESERIES],
    confidence="high",
    tags=["standard resistor value", "e24", "e96", "e12", "preferred value", "nearest resistor", "closest resistor"],
    golden=[
        Golden({"resistance": "4.3 kohm", "series": "E12"},
               {"nearest": 4700.0, "next_lower": 3900.0, "next_higher": 4700.0, "error": 9.30232558139535},
               rel_tol=1e-9,
               source="hand: E12 neighbours 3.9k and 4.7k; ln(4.3/3.9) = 0.0976 > ln(4.7/4.3) = 0.0889 -> 4.7k; "
                      "error = 0.4/4.3 = +9.302 %", kind="hand"),
        Golden({"resistance": "1234 ohm", "series": "E96"},
               {"nearest": 1240.0, "next_lower": 1210.0, "error": 0.48622366288492706}, rel_tol=1e-9,
               source="hand: E96 neighbours 1.21k and 1.24k (IEC 60063 Table 2); 1240 is closer; error = 6/1234 = "
                      "0.486 %", kind="hand"),
        Golden({"resistance": "10 kohm", "series": "E24"},
               {"nearest": 10000.0, "next_lower": 10000.0, "next_higher": 10000.0, "error": 0.0}, abs_tol=1e-9,
               source="hand: 10k = 1.0 x 10^4 is itself an E24 value", kind="hand"),
    ],
)
def resistor_standard_value(resistance, series):
    return _std(resistance, series)


@calculator(
    id="capacitor_standard_value",
    title="Nearest standard (E-series) capacitor value, next lower and next higher",
    description="Nearest E3/E6/E12/E24 preferred capacitor value to a calculated capacitance, the next lower and "
                "next higher standard values and the error of the nearest one.",
    inputs=[Input("capacitance", "F", "calculated capacitance", gt=0, max="10 F"),
            Input("series", description="E series (capacitors are mostly E6 or E12)", choices=ESERIES_CHOICES)],
    outputs=[Output("nearest", "F", "nearest standard value"), Output("next_lower", "F", "standard value <= input"),
             Output("next_higher", "F", "standard value >= input"),
             Output("error", "%", "(nearest - capacitance) / capacitance")],
    formula=_STD_FORMULA,
    assumptions=["preferred values exactly as tabulated in IEC 60063 (no tolerance applied)"],
    citations=[R.ESERIES],
    confidence="high",
    tags=["standard capacitor value", "e6", "e12", "preferred value", "nearest capacitor"],
    golden=[
        Golden({"capacitance": "3.9 uF", "series": "E6"},
               {"nearest": 3.3e-6, "next_lower": 3.3e-6, "next_higher": 4.7e-6, "error": -15.384615384615383},
               rel_tol=1e-9,
               source="hand: E6 neighbours 3.3 and 4.7 uF; ln(3.9/3.3) = 0.1671 < ln(4.7/3.9) = 0.1866 -> 3.3 uF; "
                      "error = -0.6/3.9 = -15.38 %", kind="hand"),
        Golden({"capacitance": "47 nF", "series": "E12"}, {"nearest": 4.7e-8, "error": 0.0}, rel_tol=1e-9,
               abs_tol=1e-9, source="hand: 47 nF = 4.7 x 10^-8 F is an E12 value", kind="hand"),
    ],
)
def capacitor_standard_value(capacitance, series):
    return _std(capacitance, series)


@calculator(
    id="divider_resistor_pair",
    title="Best standard-value resistor pair for a voltage divider ratio",
    description="Searches the chosen E series for the r_top / r_bottom pair whose divider ratio is closest to "
                "vout/vin, preferring a total resistance near r_total (sets the divider current). Also works for "
                "regulator feedback dividers (vin = Vout of the regulator, vout = its reference voltage).",
    inputs=[Input("vin", "V", "divider input voltage", gt=0), Input("vout", "V", "wanted output voltage", gt=0),
            Input("series", description="E series to use", choices=ESERIES_CHOICES),
            Input("r_total", "ohm", "approximate wanted r_top + r_bottom (sets the current)", gt=0)],
    outputs=[Output("r_top", "ohm", "upper resistor (vin to output)"),
             Output("r_bottom", "ohm", "lower resistor (output to ground)"),
             Output("vout_actual", "V", "output with the chosen pair"),
             Output("error", "%", "(vout_actual - vout) / vout"),
             Output("current", "A", "divider current vin / (r_top + r_bottom)")],
    formula=["target ratio k = vout / vin = R_b / (R_t + R_b)",
             "for every series value R_b in [r_total k / 10, 10 r_total k]: R_t = the two series values around "
             "R_b (1/k - 1)", "choose minimum |error|, then total closest to r_total"],
    assumptions=["unloaded divider; resistor tolerance not included"],
    citations=[R.DIVIDERS, R.ESERIES],
    confidence="high",
    tags=["voltage divider", "resistor pair", "standard values", "e24", "e96", "feedback resistors", "divider design",
          "level shift"],
    constraints=[Constraint("vout < vin", lambda v: v["vout"] < v["vin"], fix="a resistive divider can only reduce "
                            "the voltage: vout must be below vin")],
    golden=[
        Golden({"vin": "12 V", "vout": "6 V", "series": "E24", "r_total": "20 kohm"},
               {"r_top": 10000.0, "r_bottom": 10000.0, "vout_actual": 6.0, "error": 0.0, "current": 6e-4},
               abs_tol=1e-9,
               source="hand: ratio 1/2 -> equal resistors; 10k + 10k = 20k matches r_total exactly", kind="hand"),
        Golden({"vin": "5 V", "vout": "3.3 V", "series": "E12", "r_total": "10 kohm"},
               {"r_top": 1800.0, "r_bottom": 3300.0, "vout_actual": 3.235294117647059, "error": -1.9607843137254832},
               rel_tol=1e-9,
               source="hand: need R_t/R_b = 0.51515; best E12 ratios are 0.54545 (1.2/2.2, 1.8/3.3: vout = 5/1.54545 = "
                      "3.2353 V, -1.96 %) and 0.48529 (3.3/6.8: +2.01 %); of the equal-error pairs 1.8k + 3.3k = 5.1k "
                      "is closest to 10k (checked by exhaustive search)", kind="hand"),
        Golden({"vin": "3.3 V", "vout": "1.8 V", "series": "E24", "r_total": "10 kohm"},
               {"r_top": 3000.0, "r_bottom": 3600.0, "error": 0.0}, abs_tol=1e-9,
               source="hand: R_t/R_b = 1.5/1.8 = 0.83333 exactly = 3.0/3.6 (E24); 3.0k + 3.6k = 6.6k is the exact "
                      "pair closest to 10k (1.5k+1.8k, 2.0k+2.4k, 10k+12k are farther)", kind="hand"),
    ],
)
def divider_resistor_pair(vin, vout, series, r_total):
    k = vout / vin
    mant = series_mantissas(series)
    rb_ideal = r_total * k
    best = None
    for rb, _ in series_values_between(rb_ideal / 10.0, rb_ideal * 10.0, mant):
        lo, hi, _, _ = neighbours(rb * (1.0 / k - 1.0), mant)
        for rt in {lo, hi}:
            va = vin * rb / (rt + rb)
            err = (va - vout) / vout
            key = (round(abs(err), 9), abs(rt + rb - r_total))
            if best is None or key < best[0]:
                best = (key, rt, rb, va, err)
    _, rt, rb, va, err = best
    for v in (rt, rb):
        m = float(f"{v / 10.0 ** math.floor(math.log10(v)):.12g}")
        record_series_value(series, m)
    return {"r_top": rt, "r_bottom": rb, "vout_actual": va, "error": 100.0 * err, "current": vin / (rt + rb)}


@calculator(
    id="regulator_feedback_divider",
    title="Adjustable regulator feedback resistors (FB-pin regulators and LM317-style)",
    description="Output voltage of an adjustable regulator from its feedback divider, or the missing resistor for a "
                "target output. r_top = resistor from VOUT to the FB/ADJ pin, r_bottom = from the pin to ground. "
                "fb_to_ground: the regulator holds Vref across r_bottom (most switchers and LDOs). out_to_adj: "
                "Vref is across r_top (LM317/LM337/LM1117-adj style). Give exactly two of vout, r_top, r_bottom.",
    inputs=[Input("topology", description="where the reference voltage sits", choices={
                "fb_to_ground": "FB pin regulates to Vref: Vout = Vref (1 + r_top/r_bottom)",
                "out_to_adj": "Vref between OUT and ADJ: Vout = Vref (1 + r_bottom/r_top)"}),
            Input("vref", "V", "reference / feedback voltage from the datasheet (e.g. LM317: 1.25 V)", gt=0),
            Input("vout", "V", "output voltage", optional=True, gt=0),
            Input("r_top", "ohm", "resistor from VOUT to the FB/ADJ pin", optional=True, gt=0),
            Input("r_bottom", "ohm", "resistor from the FB/ADJ pin to ground", optional=True, gt=0),
            Input("i_pin", "A", "pin current: into FB (fb_to_ground) or out of ADJ (out_to_adj)", default="0 A",
                  min=0, default_note="pin current neglected (check the datasheet I_FB / I_ADJ)")],
    outputs=[Output("vout", "V", "output voltage"), Output("r_top", "ohm", "resistor VOUT to pin"),
             Output("r_bottom", "ohm", "resistor pin to ground"),
             Output("divider_current", "A", "current through the reference resistor (Vref / R_ref)")],
    formula=["fb_to_ground: V_out = V_ref (1 + R_top/R_bottom) + I_pin R_top",
             "out_to_adj: V_out = V_ref (1 + R_bottom/R_top) + I_pin R_bottom"],
    assumptions=["ideal regulation at Vref", "resistor tolerance and Vref tolerance not included"],
    citations=[R.DIVIDERS, R.NODE_VOLTAGE],
    confidence="high",
    tags=["lm317", "feedback resistor", "adjustable regulator", "set output voltage", "fb divider", "buck feedback",
          "ldo", "vref"],
    constraints=[Constraint.exactly(2, ["vout", "r_top", "r_bottom"])],
    golden=[
        Golden({"topology": "out_to_adj", "vref": "1.25 V", "r_top": "240 ohm", "r_bottom": "720 ohm"},
               {"vout": 5.0, "divider_current": 1.25 / 240}, rel_tol=1e-9,
               source="hand: LM317-style 1.25*(1 + 720/240) = 1.25*4 = 5 V; I = 1.25/240 = 5.208 mA", kind="hand"),
        Golden({"topology": "out_to_adj", "vref": "1.25 V", "r_top": "240 ohm", "r_bottom": "720 ohm",
                "i_pin": "50 uA"}, {"vout": 5.036}, rel_tol=1e-9,
               source="hand: 5 V + 50e-6*720 = 5.036 V", kind="hand"),
        Golden({"topology": "out_to_adj", "vref": "1.25 V", "vout": "12 V", "r_top": "240 ohm"},
               {"r_bottom": 2064.0}, rel_tol=1e-9, source="hand: R_b = (12 - 1.25)/(1.25/240) = 10.75/5.2083e-3 = "
                                                         "2064 ohm", kind="hand"),
        Golden({"topology": "fb_to_ground", "vref": "0.8 V", "vout": "3.3 V", "r_top": "10 kohm"},
               {"r_bottom": 3200.0}, rel_tol=1e-9, source="hand: R_b = 0.8*1e4/(3.3 - 0.8) = 3200 ohm", kind="hand"),
        Golden({"topology": "fb_to_ground", "vref": "0.6 V", "vout": "5 V", "r_bottom": "10 kohm"},
               {"r_top": 73333.33333333334}, rel_tol=1e-9,
               source="hand: R_t = (5 - 0.6)/(0.6/1e4) = 4.4/6e-5 = 73333 ohm", kind="hand"),
        Golden({"topology": "fb_to_ground", "vref": "0.8 V", "vout": "0.5 V", "r_top": "10 kohm"},
               raises="RangeError", source="Vout below Vref is impossible", kind="hand"),
    ],
)
def regulator_feedback_divider(topology, vref, vout, r_top, r_bottom, i_pin):
    fb = topology == "fb_to_ground"
    if vout is None:
        vout = vref * (1 + r_top / r_bottom) + i_pin * r_top if fb else vref * (1 + r_bottom / r_top) + i_pin * r_bottom
    else:
        if vout <= vref:
            raise RangeError(f"Vout {vout:g} V must be above Vref {vref:g} V", fix="the regulator cannot output "
                             "less than its reference")
        if fb:
            if r_bottom is None:
                den = vout - vref - i_pin * r_top
                if den <= 0:
                    raise RangeError("the pin current alone already raises Vout above the target",
                                     fix="use a smaller r_top")
                r_bottom = vref * r_top / den
            else:
                r_top = (vout - vref) / (vref / r_bottom + i_pin)
        else:
            if r_bottom is None:
                r_bottom = (vout - vref) / (vref / r_top + i_pin)
            else:
                den = vout - vref - i_pin * r_bottom
                if den <= 0:
                    raise RangeError("the pin current alone already raises Vout above the target",
                                     fix="use a smaller r_bottom")
                r_top = vref * r_bottom / den
    return {"vout": vout, "r_top": r_top, "r_bottom": r_bottom,
            "divider_current": vref / r_bottom if fb else vref / r_top}


# ------------------------------------------------------------------------------------------------------------
_COLOR_ALIASES = {"gray": "grey", "purple": "violet", "no_band": "none", "blank": "none"}


def _color_row(name: str) -> dict:
    c = _COLOR_ALIASES.get(name.strip().lower().replace(" ", "_"), name.strip().lower())
    tbl = get_table("electrical_circuits.resistor_color_code")
    for row in tbl.rows:
        if row["color"] == c and row.get("confidence", tbl.confidence) != "unverified":
            col = next(k for k in ("multiplier", "tolerance") if row[k] is not None)
            tbl.lookup({"color": c}, None, [col])          # attach the IEC 60062 citation
            return row
    raise InputError(f"unknown band colour {name!r}", fix="colours: black, brown, red, orange, yellow, green, "
                     "blue, violet, grey, white, gold, silver, none", field="bands")


def _decode(bands: list[str]) -> tuple[float, float, list[str]]:
    n = len(bands)
    warn = []
    if n == 3:
        digits, mult, tol = bands[:2], bands[2], None
    elif n == 4:
        digits, mult, tol = bands[:2], bands[2], bands[3]
    elif n in (5, 6):
        digits, mult, tol = bands[:3], bands[3], bands[4]
        if n == 6:
            warn.append("6th band (temperature coefficient) ignored")
    else:
        raise InputError("a resistor colour code has 3, 4, 5 or 6 bands", field="bands")
    value = 0
    for b in digits:
        d = _color_row(b)["digit"]
        if d is None:
            raise InputError(f"{b!r} is not a digit colour", fix="digit bands are black ... white", field="bands")
        value = value * 10 + d
    m = _color_row(mult)["multiplier"]
    if m is None:
        raise InputError(f"{mult!r} is not a multiplier colour", field="bands")
    t = 20.0 if tol is None else _color_row(tol)["tolerance"]
    if t is None:
        raise InputError(f"{tol!r} has no tabulated tolerance meaning", fix="tolerance bands: brown 1 %, red 2 %, "
                         "green 0.5 %, blue 0.25 %, violet 0.1 %, gold 5 %, silver 10 %, none 20 %", field="bands")
    return value * m, t, warn


def _ohm_text(x: float) -> str:
    for f, p in ((1e9, "G"), (1e6, "M"), (1e3, "k")):
        if x >= f:
            return f"{float(f'{x / f:.12g}'):g} {p}ohm"
    return f"{float(f'{x:.12g}'):g} ohm"


@calculator(
    id="resistor_color_code",
    title="Resistor colour code: decode bands to ohms, or encode a value to bands",
    description="Decodes 3/4/5/6-band resistor colour codes (e.g. yellow violet red gold = 4.7 kohm +/-5 %), or "
                "encodes a resistance and tolerance into 4-band (2 digits) or 5-band (3 digits) colours.",
    inputs=[Input("bands", "text", "band colours in order, e.g. [\"yellow\", \"violet\", \"red\", \"gold\"] (give "
                                   "bands OR resistance)", many=True, min_items=3, max_items=6, optional=True),
            Input("resistance", "ohm", "value to encode (give resistance OR bands)", optional=True, gt=0),
            Input("n_bands", "1", "bands for encoding: 4 (2 digits) or 5 (3 digits)", integer=True, min=4, max=5,
                  default=4, default_note="4-band code (2 significant digits)"),
            Input("tolerance", "%", "tolerance to encode", default="5 %", min=0, max=20,
                  default_note="+/-5 % (gold band), the common carbon-film tolerance")],
    outputs=[Output("resistance", "ohm", "resistance value"), Output("tolerance", "%", "tolerance, +/- percent"),
             Output("bands", "text", "band colours", many=True)],
    formula=["value = (digits) * multiplier", "4-band: d d m t; 5-band: d d d m t; 3-band: d d m (+/-20 %)"],
    assumptions=["bands read from the end opposite the tolerance band"],
    citations=[R.COLOR_CODE],
    confidence="high",
    tags=["resistor color code", "colour code", "bands", "resistor bands", "decode resistor"],
    constraints=[Constraint.exactly(1, ["bands", "resistance"])],
    golden=[
        Golden({"bands": ["yellow", "violet", "red", "gold"]},
               {"resistance": 4700.0, "tolerance": 5.0, "bands": ["yellow", "violet", "red", "gold"]},
               source="hand: 4, 7, x100, gold 5 % -> 47*100 = 4700 ohm +/-5 % (IEC 60062)", kind="hand"),
        Golden({"bands": ["brown", "black", "black", "red", "brown"]}, {"resistance": 10000.0, "tolerance": 1.0},
               source="hand: 1, 0, 0, x100, brown 1 % -> 100*100 = 10 kohm +/-1 %", kind="hand"),
        Golden({"resistance": "4.7 kohm"}, {"bands": ["yellow", "violet", "red", "gold"]},
               source="hand: 4700 = 47 x 10^2 -> yellow violet red, 5 % -> gold", kind="hand"),
        Golden({"resistance": "0.47 ohm", "tolerance": "10 %"}, {"bands": ["yellow", "violet", "silver", "silver"]},
               source="hand: 0.47 = 47 x 0.01 -> yellow violet silver, 10 % -> silver", kind="hand"),
        Golden({"resistance": "12.1 kohm", "n_bands": 5, "tolerance": "1 %"},
               {"bands": ["brown", "red", "brown", "red", "brown"]},
               source="hand: 12100 = 121 x 10^2 -> brown red brown, red, brown 1 %", kind="hand"),
        Golden({"resistance": "4.75 kohm"}, raises="RangeError",
               source="4750 needs 3 digits -> not encodable in 4 bands", kind="hand"),
        Golden({"resistance": "0.05 ohm"}, raises="RangeError",
               source="0.05 = 50 x 10^-3 and 10^-3 has no colour: 4-band minimum is 10 x 0.01 = 0.10 ohm",
               kind="hand"),
        Golden({"resistance": "50 Gohm"}, {"bands": ["green", "black", "white", "gold"]},
               source="hand: 5e10 = 50 x 10^9 -> green black white (x10^9), 5 % gold; 4-band maximum is 99 x 10^9 "
                      "= 99 Gohm", kind="hand"),
        Golden({"resistance": "0.5 ohm", "n_bands": 5, "tolerance": "1 %"}, raises="RangeError",
               source="0.5 = 500 x 10^-3 and 10^-3 has no colour: 5-band minimum is 100 x 0.01 = 1.00 ohm",
               kind="hand"),
    ],
)
def resistor_color_code(bands, resistance, n_bands, tolerance):
    if bands is not None:
        r, t, warn = _decode(bands)
        return {"resistance": r, "tolerance": t, "bands": [b.strip().lower() for b in bands], "_warnings": warn}
    tbl = get_table("electrical_circuits.resistor_color_code")
    nd = n_bands - 2
    exp = math.floor(math.log10(resistance)) - (nd - 1)
    digits = round(resistance / 10.0 ** exp)
    if digits >= 10 ** nd:
        digits //= 10
        exp += 1
    if not math.isclose(digits * 10.0 ** exp, resistance, rel_tol=1e-9):
        raise RangeError(f"{resistance:g} ohm needs more than {nd} significant digits",
                         fix="use n_bands = 5 for 3 digits, or round to a standard value first")
    mult_rows = {round(math.log10(r["multiplier"])): r["color"] for r in tbl.rows if r["multiplier"] is not None}
    if exp not in mult_rows:
        lo = 10 ** (nd - 1) * 10.0 ** min(mult_rows)          # smallest digits (10 / 100) x smallest multiplier
        hi = (10 ** nd - 1) * 10.0 ** max(mult_rows)          # largest digits (99 / 999) x largest multiplier
        raise RangeError(f"{resistance:g} ohm needs the multiplier 10^{exp}, which has no colour",
                         fix=f"the {n_bands}-band code ({nd} digits) covers {_ohm_text(lo)} ... {_ohm_text(hi)} "
                             f"(multipliers 10^{min(mult_rows)} ... 10^{max(mult_rows)})")
    dig_rows = {r["digit"]: r["color"] for r in tbl.rows if r["digit"] is not None}
    tol_rows = {r["tolerance"]: r["color"] for r in tbl.rows if r["tolerance"] is not None}
    tol_col = next((c for tv, c in tol_rows.items() if math.isclose(tv, tolerance, rel_tol=1e-9)), None)
    if tol_col is None:
        raise RangeError(f"tolerance {tolerance:g} % has no tabulated colour",
                         fix="use 0.1, 0.25, 0.5, 1, 2, 5, 10 or 20 %")
    s = str(digits).zfill(nd)
    out = [dig_rows[int(ch)] for ch in s] + [mult_rows[exp]] + ([] if tol_col == "none" else [tol_col])
    return {"resistance": resistance, "tolerance": tolerance, "bands": out}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="resistor_power_derating",
    title="Resistor power derating with ambient temperature (linear derating curve)",
    description="Allowed dissipation of a resistor at an ambient temperature from its datasheet derating curve: "
                "full rated power up to t_rated, falling linearly to zero at t_zero (e.g. 70 degC and 155 degC "
                "for many thick-film chips; read both from the datasheet).",
    inputs=[Input("p_rated", "W", "rated power at or below t_rated", gt=0),
            Input("t_ambient", "degC", "ambient temperature around the resistor"),
            Input("t_rated", "degC", "temperature up to which full power is allowed (datasheet knee)"),
            Input("t_zero", "degC", "temperature at which the allowed power reaches zero (datasheet)")],
    outputs=[Output("p_allowed", "W", "allowed dissipation at t_ambient"),
             Output("derating_factor", "1", "p_allowed / p_rated")],
    formula=["factor = 1 for T <= T_rated", "factor = (T_zero - T)/(T_zero - T_rated) for T_rated < T < T_zero",
             "factor = 0 for T >= T_zero"],
    assumptions=["linear derating curve as drawn in the datasheet", "ambient = local air temperature near the part"],
    citations=[R.RESISTOR_DERATING],
    confidence="high",
    tags=["resistor derating", "power rating", "resistor temperature", "derating curve", "dissipation"],
    constraints=[Constraint("t_zero > t_rated", lambda v: v["t_zero"] > v["t_rated"],
                            fix="the zero-power temperature must be above the full-power knee")],
    golden=[
        Golden({"p_rated": "0.25 W", "t_ambient": "100 degC", "t_rated": "70 degC", "t_zero": "155 degC"},
               {"p_allowed": 0.16176470588235295, "derating_factor": 0.6470588235294118},
               source="hand: (155 - 100)/(155 - 70) = 55/85 = 0.64706; 0.25*0.64706 = 0.16176 W", kind="hand"),
        Golden({"p_rated": "0.25 W", "t_ambient": "50 degC", "t_rated": "70 degC", "t_zero": "155 degC"},
               {"p_allowed": 0.25, "derating_factor": 1.0}, source="hand: 50 degC <= 70 degC -> factor = 1, 0.25 W",
               kind="hand"),
    ],
)
def resistor_power_derating(p_rated, t_ambient, t_rated, t_zero):
    f = 1.0 if t_ambient <= t_rated else max(0.0, (t_zero - t_ambient) / (t_zero - t_rated))
    warn = ["at or above t_zero: no dissipation is allowed"] if f == 0 else []
    return {"p_allowed": p_rated * f, "derating_factor": f, "_warnings": warn}
