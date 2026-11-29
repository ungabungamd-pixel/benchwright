"""Rolling-contact bearings (Shigley 10e Ch. 11, ISO 281): rating life, catalog rating for a design life and
reliability, equivalent load with X/Y factors, variable loading, and deep-groove bearing sizes."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite, get_table

from ._common import ISO281, lookup_row, shig

LIFE = shig("Sec. 11-3 (Bearing Load Life at Rated Reliability): L10 = (C10/F)^a, a = 3 ball, 10/3 roller")
WEIBULL = shig("Sec. 11-4 / 11-5 (Reliability vs Life; Relating Load, Life and Reliability) with x0 = 0.02, "
               "theta - x0 = 4.439, b = 1.483")
EQUIV = shig("Sec. 11-6 (Combined Radial and Thrust Loading): Fe = X V Fr + Y Fa, Table 11-1")
VAR = shig("Sec. 11-7 (Variable Loading): equivalent load Fe = (sum f_i F_i^a)^(1/a)")
TYPE_IN = Input("bearing_type", description="rolling element type",
                choices={"ball": "ball bearing (a = 3)", "roller": "roller bearing (a = 10/3)"})
X0, THETA_X0, B_WEIBULL = 0.02, 4.439, 1.483


def _a(bearing_type):
    return 3.0 if bearing_type == "ball" else 10.0 / 3.0


def _x_of_r(r):
    return X0 + THETA_X0 * math.log(1.0 / r) ** (1.0 / B_WEIBULL)


@calculator(
    id="bearing_life_from_rating",
    title="Rolling bearing rating life L10 (revolutions and hours) from C and equivalent load",
    description="Basic rating life of a ball or roller bearing from its basic dynamic load rating C and the "
                "equivalent load P (times an application factor), in millions of revolutions and hours at a speed; "
                "also the life at another reliability with the Weibull parameters of Shigley.",
    inputs=[Input("dynamic_rating", "N", "basic dynamic load rating C (C10, 1e6 revolutions basis)", gt=0),
            Input("equivalent_load", "N", "equivalent radial load P", gt=0),
            Input("speed", "rad/s", "rotational speed (e.g. '1500 rpm')", gt=0), TYPE_IN,
            Input("application_factor", "1", "application (load) factor af", default=1.0,
                  default_note="1 = smooth load (Shigley Table 11-5 gives 1.0-1.1 for precision gearing)", min=1, max=4),
            Input("reliability", "1", "reliability for the second life value", default=0.99,
                  default_note="0.99 is a common design reliability (Shigley Sec. 11-4)", min=0.5, max=0.9999)],
    outputs=[Output("l10_mrev", "1", "rating life L10 in millions of revolutions"),
             Output("l10_hours", "h", "rating life L10 in hours"),
             Output("life_at_reliability_hours", "h", "life at the given reliability (Weibull)"),
             Output("load_ratio", "1", "C / (af P)")],
    formula=[("L10 = (C / (af P))^a  [1e6 rev];  hours = L10 * 1e6 / (60 n[rpm])", LIFE),
             ("L_R = L10 [x0 + (theta - x0) (ln(1/R))^(1/b)]", WEIBULL)],
    assumptions=["constant load and speed", "ISO 281 basic rating life (no lubrication / contamination factor)",
                 "rating basis 1e6 revolutions"],
    citations=[LIFE, WEIBULL, cite(ISO281, "Clause 6 (basic rating life L10 = (C/P)^p)")],
    confidence="high",
    accuracy="statistical life: 10 % of bearings fail before L10",
    tags=["bearing life", "l10", "rating life", "ball bearing", "roller bearing", "dynamic load rating", "hours"],
    golden=[
        Golden({"dynamic_rating": "14 kN", "equivalent_load": "2 kN", "speed": "1500 rpm", "bearing_type": "ball"},
               {"l10_mrev": 343.0, "l10_hours": 3811.111, "life_at_reliability_hours": 836.8803}, rel_tol=2e-6,
               source="hand: (14/2)^3 = 343 Mrev; 343e6/(60*1500) = 3811.11 h; x(0.99) = 0.02 + 4.439*(ln(1/0.99))^"
                      "(1/1.483) = 0.219590 -> 836.88 h", kind="hand"),
        Golden({"dynamic_rating": "14 kN", "equivalent_load": "2 kN", "speed": "1500 rpm", "bearing_type": "roller"},
               {"l10_mrev": 656.1354, "l10_hours": 7290.393}, rel_tol=2e-6,
               source="hand: 7^(10/3) = 656.135 Mrev; /(60*1500) -> 7290.39 h", kind="hand"),
        Golden({"dynamic_rating": "7900 lbf", "equivalent_load": "890.9 lbf", "speed": "720 rpm", "bearing_type": "ball"},
               {"l10_hours": 16150}, rel_tol=2e-3,
               source="Shigley 10e Sec. 11-6 worked example (SKF 6210, Fe = 890 lbf, C10 = 7900 lbf, 720 rpm): L10 about "
                      "16 150 h; hand: (7900/890.9)^3 = 697.2 Mrev -> 16 140 h", kind="hand"),
    ],
)
def bearing_life_from_rating(dynamic_rating, equivalent_load, speed, bearing_type, application_factor, reliability):
    ratio = dynamic_rating / (application_factor * equivalent_load)
    l10 = ratio ** _a(bearing_type)
    rpm = speed * 60 / (2 * math.pi)
    hours = l10 * 1e6 / (60 * rpm)
    out = {"l10_mrev": l10, "l10_hours": hours, "life_at_reliability_hours": hours * _x_of_r(reliability),
           "load_ratio": ratio}
    if ratio < 1:
        out["_warnings"] = ["equivalent load exceeds the dynamic rating; life below 1e6 revolutions"]
    return out


@calculator(
    id="bearing_rating_for_life",
    title="Required bearing catalog rating C10 for a design life, speed, load and reliability",
    description="Catalog dynamic load rating C10 a bearing must have to reach a design life (hours at a speed) "
                "at a design load with a desired reliability and application factor (Weibull reliability-life "
                "relation of Shigley Sec. 11-5). Use it to pick a bearing from a catalogue.",
    inputs=[Input("design_load", "N", "design radial (equivalent) load FD", gt=0),
            Input("design_life", "h", "desired life (e.g. '30000 h')", gt=0),
            Input("speed", "rad/s", "speed (e.g. '300 rpm')", gt=0), TYPE_IN,
            Input("reliability", "1", "desired reliability RD", default=0.9,
                  default_note="0.90 = catalogue L10 basis", min=0.5, max=0.9999),
            Input("application_factor", "1", "application factor af", default=1.0,
                  default_note="1 = smooth load", min=1, max=4),
            Input("rating_life_revolutions", "1", "catalogue rating life basis LR in revolutions", default=1e6,
                  default_note="1e6 revolutions (ISO 281, SKF); Timken uses 90e6 (3000 h at 500 rpm)", gt=0)],
    outputs=[Output("required_rating", "N", "required catalogue rating C10"),
             Output("dimensionless_life", "1", "xD = LD / LR"),
             Output("design_life_revolutions", "1", "design life in revolutions")],
    formula=[("xD = 60 LD nD / LR", WEIBULL),
             ("C10 = af FD [xD / (x0 + (theta - x0)(ln(1/RD))^(1/b))]^(1/a)", WEIBULL)],
    assumptions=["Weibull parameters of Shigley's example manufacturer (x0 = 0.02, theta - x0 = 4.439, b = 1.483)",
                 "constant load and speed"],
    citations=[WEIBULL, LIFE],
    confidence="high",
    tags=["bearing selection", "catalog rating", "c10", "bearing life", "reliability", "dynamic load rating"],
    golden=[
        Golden({"design_load": "2 kN", "design_life": "5000 h", "speed": "1725 rpm", "bearing_type": "ball"},
               {"required_rating": "16.1 kN", "dimensionless_life": 517.5}, rel_tol=3e-3,
               source="Shigley 10e Example 11-1 (5000 h at 1725 rpm, 2 kN, R = 0.90): C10 = 16.1 kN; xD = 517.5",
               kind="published"),
        Golden({"design_load": "3 kN", "design_life": "30000 h", "speed": "300 rpm", "bearing_type": "ball",
                "reliability": 0.99, "application_factor": 1.2},
               {"required_rating": 48591.82, "dimensionless_life": 540.0}, rel_tol=2e-6,
               source="hand: xD = 60*30000*300/1e6 = 540; x(0.99) = 0.219590; C10 = 1.2*3000*(540/0.219590)^(1/3) = "
                      "48591.8 N", kind="hand"),
        Golden({"design_load": "3 kN", "design_life": "30000 h", "speed": "300 rpm", "bearing_type": "roller",
                "reliability": 0.99, "application_factor": 1.2},
               {"required_rating": 37457.36}, rel_tol=2e-6,
               source="hand: C10 = 1.2*3000*(540/0.219590)^0.3 = 37457.4 N", kind="hand"),
    ],
)
def bearing_rating_for_life(design_load, design_life, speed, bearing_type, reliability, application_factor,
                            rating_life_revolutions):
    rpm = speed * 60 / (2 * math.pi)
    rev = 60 * design_life * rpm
    xd = rev / rating_life_revolutions
    c = application_factor * design_load * (xd / _x_of_r(reliability)) ** (1 / _a(bearing_type))
    return {"required_rating": c, "dimensionless_life": xd, "design_life_revolutions": rev}


@calculator(
    id="ball_bearing_equivalent_load",
    title="Deep-groove ball bearing equivalent radial load from radial + axial load (X, Y factors)",
    description="Equivalent radial load Fe = X V Fr + Y Fa of a deep-groove ball bearing with combined radial and "
                "thrust load, with e and Y interpolated in Fa/C0 (Shigley Table 11-1) and the rotation factor V "
                "(inner ring rotating 1.0, outer ring rotating 1.2).",
    inputs=[Input("radial_load", "N", "radial load Fr", gt=0), Input("axial_load", "N", "axial (thrust) load Fa", min=0),
            Input("static_rating", "N", "basic static load rating C0", gt=0),
            Input("rotating_ring", description="which ring rotates relative to the load",
                  choices={"inner": "inner ring rotates (V = 1)", "outer": "outer ring rotates (V = 1.2)"},
                  default="inner", default_note="most shafts: inner ring rotates, V = 1")],
    outputs=[Output("equivalent_load", "N", "equivalent radial load Fe"),
             Output("fa_over_c0", "1", "Fa / C0"), Output("e", "1", "limit e"),
             Output("x", "1", "radial factor X"), Output("y", "1", "axial factor Y")],
    formula=[("Fa/(V Fr) <= e: X = 1, Y = 0;  else X = 0.56, Y = Y2(Fa/C0)", EQUIV), ("Fe = X V Fr + Y Fa", EQUIV)],
    assumptions=["single-row deep-groove ball bearing", "linear interpolation in Table 11-1"],
    citations=[EQUIV],
    confidence="high",
    tags=["equivalent load", "bearing load", "axial load", "thrust", "x y factors", "deep groove ball bearing"],
    golden=[
        Golden({"radial_load": "500 lbf", "axial_load": "400 lbf", "static_rating": "4450 lbf"},
               {"equivalent_load": "890.94 lbf", "e": 0.284529, "y": 1.527355, "x": 0.56}, rel_tol=1e-5,
               source="hand (data of the Shigley 10e Sec. 11-6 SKF 6210 example; text gives Fe = 890 lbf): Fa/C0 = "
                      "0.089888; e = 0.28 + 0.005888/0.026*0.02 = 0.284529; Y = 1.55 - 0.005888/0.026*0.10 = 1.527355; "
                      "Fe = 0.56*500 + 1.527355*400 = 890.94 lbf", kind="hand"),
        Golden({"radial_load": "3000 N", "axial_load": "1000 N", "static_rating": "15000 N"},
               {"equivalent_load": 3329.048, "e": 0.2676190, "y": 1.649048}, rel_tol=2e-6,
               source="hand: Fa/C0 = 0.066667; e = 0.26 + (0.010667/0.014)*0.01 = 0.267619; Fa/Fr = 0.333 > e -> Y = 1.71"
                      " - 0.761905*0.08 = 1.649048; Fe = 0.56*3000 + 1.649048*1000 = 3329.05 N", kind="hand"),
        Golden({"radial_load": "3000 N", "axial_load": "500 N", "static_rating": "15000 N", "rotating_ring": "outer"},
               {"equivalent_load": 3600.0, "x": 1.0, "y": 0.0}, rel_tol=1e-9,
               source="hand: Fa/C0 = 0.0333 -> e = 0.2276; Fa/(1.2*3000) = 0.139 < e -> Fe = 1.2*3000 = 3600 N",
               kind="hand"),
    ],
)
def ball_bearing_equivalent_load(radial_load, axial_load, static_rating, rotating_ring):
    v = 1.0 if rotating_ring == "inner" else 1.2
    r = axial_load / static_rating
    if axial_load == 0:
        return {"equivalent_load": v * radial_load, "fa_over_c0": 0.0, "e": 0.0, "x": 1.0, "y": 0.0}
    if r < 0.014 or r > 0.56:
        raise RangeError(f"Fa/C0 = {r:.4g} is outside Table 11-1 (0.014 .. 0.56)", field="axial_load",
                         fix="for Fa/C0 < 0.014 use the bearing maker's factors; above 0.56 the axial load is too high "
                             "for a deep-groove bearing")
    vals = get_table("machine_elements.ball_bearing_xy_factors").lookup({}, r, ["e", "y2"])["values"]
    e, y2 = vals["e"]["value"], vals["y2"]["value"]
    if axial_load / (v * radial_load) <= e:
        x, y = 1.0, 0.0
    else:
        x, y = 0.56, y2
    return {"equivalent_load": x * v * radial_load + y * axial_load, "fa_over_c0": r, "e": e, "x": x, "y": y}


@calculator(
    id="bearing_variable_load_equivalent",
    title="Equivalent bearing load for a variable load cycle (cubic mean load)",
    description="Single equivalent load giving the same bearing life as a duty cycle of different loads, each "
                "acting for a fraction of the revolutions: Fe = (sum f_i F_i^a)^(1/a), a = 3 ball, 10/3 roller.",
    inputs=[Input("loads", "N", "equivalent load of each step", many=True, min_items=1, max_items=100, min=0),
            Input("fractions", "1", "fraction of the revolutions spent at each load (sums to 1)", many=True,
                  min_items=1, max_items=100, min=0, max=1),
            TYPE_IN],
    outputs=[Output("equivalent_load", "N", "equivalent constant load")],
    formula=[("Fe = (sum f_i F_i^a)^(1/a)", VAR)],
    constraints=[Constraint("one fraction per load", lambda v: len(v["loads"]) == len(v["fractions"]),
                            fix="give one fraction per load"),
                 Constraint("fractions sum to 1", lambda v: abs(sum(v["fractions"]) - 1.0) < 1e-6,
                            fix="fractions of revolutions must add up to 1")],
    assumptions=["fractions are of revolutions (not of time unless the speed is constant)", "Palmgren-Miner summation"],
    citations=[VAR],
    confidence="high",
    tags=["bearing duty cycle", "variable load", "equivalent load", "cubic mean", "bearing life"],
    golden=[
        Golden({"loads": ["5000 N", "3000 N", "1000 N"], "fractions": [0.3, 0.5, 0.2], "bearing_type": "ball"},
               {"equivalent_load": 3713.271}, rel_tol=2e-6,
               source="hand: (0.3*5000^3 + 0.5*3000^3 + 0.2*1000^3)^(1/3) = (37.5e9 + 13.5e9 + 0.2e9)^(1/3) = 3713.27 N",
               kind="hand"),
        Golden({"loads": ["4000 N", "2000 N"], "fractions": [0.5, 0.5], "bearing_type": "roller"},
               {"equivalent_load": 3342.531}, rel_tol=2e-6,
               source="hand: (0.5*4000^(10/3) + 0.5*2000^(10/3))^0.3 = 3342.53 N", kind="hand"),
        Golden({"loads": ["4000 N", "2000 N"], "fractions": [0.5, 0.6], "bearing_type": "ball"}, raises="InputError",
               source="fractions sum to 1.1", kind="hand"),
    ],
)
def bearing_variable_load_equivalent(loads, fractions, bearing_type):
    a = _a(bearing_type)
    return {"equivalent_load": sum(f * x ** a for f, x in zip(fractions, loads)) ** (1 / a)}


@calculator(
    id="deep_groove_bearing_dimensions",
    title="Deep-groove ball bearing size lookup: bore, outside diameter, width (608, 6205, 6800 ...)",
    description="Boundary dimensions (bore d, outside diameter D, width B) of common deep-groove ball bearings "
                "(623-626, 608, 688, 60xx, 62xx, 63xx, 68xx, 69xx). Load ratings come from the maker's catalogue.",
    inputs=[Input("designation", description="bearing designation, e.g. 608 or 6205",
                  table="machine_elements.deep_groove_ball_bearings")],
    outputs=[Output("bore", "mm", "bore diameter d"), Output("outside_diameter", "mm", "outside diameter D"),
             Output("width", "mm", "width B")],
    formula=["d, D, B = table(ISO 15 dimension series, designation)"],
    assumptions=["open bearing; shielded (ZZ/2RS) versions have the same boundary dimensions"],
    citations=[cite("ISO 15:2017, Rolling bearings - Radial bearings - Boundary dimensions, general plan",
                    "dimension series 8, 9, 0, 2, 3")],
    confidence="medium",
    tags=["bearing size", "608", "6205", "bearing dimensions", "bore", "ball bearing", "skateboard bearing"],
    golden=[
        Golden({"designation": "608"}, {"bore": 8.0, "outside_diameter": 22.0, "width": 7.0},
               source="local-harness CAD_RULES.md 12.6: bearing_608 = 8 x 22 x 7 mm", kind="standard"),
        Golden({"designation": "6205"}, {"bore": 25.0, "outside_diameter": 52.0, "width": 15.0},
               source="ISO 15 dimension series 02, bore code 05: 25 x 52 x 15 mm", kind="standard"),
    ],
)
def deep_groove_bearing_dimensions(designation):
    v = lookup_row("machine_elements.deep_groove_ball_bearings", {"designation": designation}, ["d", "outer_d", "b"])
    return {"bore": v["d"], "outside_diameter": v["outer_d"], "width": v["b"]}
