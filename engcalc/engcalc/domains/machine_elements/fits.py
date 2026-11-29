"""Limits, fits and tolerances: ISO 286 tolerance classes and fits, ISO 2768 general tolerances, tolerance
stack-up (worst case and RSS), and interference (press / shrink) fits with Lame thick-cylinder stresses."""
from __future__ import annotations

import math
import re

from engcalc.core import Constraint, Golden, Input, InputError, Output, RangeError, calculator, cite, get_table

from ._common import ISO286_1, ISO286_2, band_values, shig

IT_TABLE = "machine_elements.iso286_it_grades"
DEV_TABLE = "machine_elements.iso286_shaft_deviations"
CITE_IT = cite(ISO286_1, "Table 1 (standard tolerance grades IT5-IT16)")
CITE_DEV = shig("Table A-12 (Fundamental Deviations for Shafts - Metric Series); Sec. 7-8 (Limits and Fits)")
CITE_RULES = cite(ISO286_1, "Clause 4 / Tables 2-3: hole deviations from shaft deviations (EI = -es for A-H; "
                            "ES = -ei + delta for K, M, N <= IT8 and P-ZC <= IT7, delta = IT_n - IT_(n-1))")
CITE_JS = cite(ISO286_2, "js / JS classes: +/- IT/2 (odd IT7-IT11 values rounded down to even)")

SHAFT_LETTERS = ("c", "d", "e", "f", "g", "h", "js", "k", "m", "n", "p", "r", "s", "u")
HOLE_LETTERS = tuple(x.upper() for x in SHAFT_LETTERS)


def _parse_class(text: str) -> tuple[str, int]:
    s = str(text).strip().replace(" ", "")
    m = re.fullmatch(r"([A-Za-z]{1,2})(\d{1,2})", s)
    if not m:
        raise InputError(f"tolerance class {text!r} is not like 'H7' (hole) or 'g6' (shaft)",
                         fix="write the position letter(s) and the IT grade, e.g. H7, g6, js6, K7", field="class")
    letters, grade = m.group(1), int(m.group(2))
    if letters not in SHAFT_LETTERS and letters not in HOLE_LETTERS:
        raise InputError(f"tolerance position {letters!r} is not supported",
                         fix="supported shafts: " + ", ".join(SHAFT_LETTERS) + "; holes: " + ", ".join(HOLE_LETTERS),
                         field="class")
    if not 5 <= grade <= 16:
        raise RangeError(f"IT grade {grade} is outside the tabulated IT5-IT16", field="class",
                         fix="use a grade from 5 to 16")
    return letters, grade


def _it(size: float, grade: int) -> float:
    return band_values(IT_TABLE, size, [f"it{grade}"], what="nominal size", first_inclusive=False)[f"it{grade}"]


def _js(it: float, grade: int) -> float:
    half = it / 2.0
    if 7 <= grade <= 11 and int(round(it)) % 2 == 1:
        half = (it - 1) / 2.0
    return half


def deviations(size: float, cls: str) -> dict:
    """Upper/lower deviation (um) of a tolerance class at a nominal size (mm)."""
    letters, grade = _parse_class(cls)
    if size <= 1.0 and grade >= 14:
        raise RangeError("IT14-IT16 are not used for sizes up to 1 mm (ISO 286-1)", field="class")
    it = _it(size, grade)
    low = letters.lower()
    if low in ("h", "js"):
        if low == "h":
            es, ei = 0.0, -it
        else:
            es = _js(it, grade)
            ei = -es
        if letters.isupper():
            return {"upper": -ei, "lower": -es, "it": it, "kind": "hole", "letters": letters, "grade": grade}
        return {"upper": es, "lower": ei, "it": it, "kind": "shaft", "letters": letters, "grade": grade}
    if size > 400:
        raise RangeError(f"fundamental deviations are tabulated up to 400 mm, not {size:g} mm",
                         fix="only h/H and js/JS are available from 400 to 500 mm", field="size")
    dev = band_values(DEV_TABLE, size, [low], what="nominal size")[low]
    if letters.islower():                                      # shaft
        if low in ("c", "d", "e", "f", "g"):
            es = dev
            ei = es - it
        else:
            ei = dev if (low != "k" or 4 <= grade <= 7) else 0.0
            es = ei + it
        return {"upper": es, "lower": ei, "it": it, "kind": "shaft", "letters": letters, "grade": grade}
    # hole
    if low in ("c", "d", "e", "f", "g"):
        lower = -dev
        upper = lower + it
    else:
        if low in ("k", "m", "n") and not 6 <= grade <= 8:
            raise RangeError(f"hole class {cls}: K, M and N are implemented for IT6-IT8 only", field="class",
                             fix="use grade 6, 7 or 8")
        if low in ("p", "r", "s", "u") and grade < 6:
            raise RangeError(f"hole class {cls}: P-U are implemented from IT6", field="class")
        if low == "m" and grade == 6 and 250 < size <= 315:
            raise RangeError("M6 over 250 to 315 mm has a special ISO 286-2 value that is not reproduced here",
                             fix="read it from ISO 286-2", field="class")
        apply_delta = (low in ("k", "m", "n") and grade <= 8) or (low in ("p", "r", "s", "u") and grade <= 7)
        delta = 0.0
        if apply_delta and size > 3:
            delta = it - _it(size, grade - 1)
        ei_shaft = dev if low != "k" else band_values(DEV_TABLE, size, ["k"], what="nominal size")["k"]
        upper = -ei_shaft + delta
        lower = upper - it
    return {"upper": upper, "lower": lower, "it": it, "kind": "hole", "letters": letters, "grade": grade}


SIZE_IN = Input("size", "mm", "nominal (basic) size", gt=0, max="500 mm",
                range_note="ISO 286 tables here cover sizes up to 500 mm (deviations up to 400 mm)")


@calculator(
    id="iso286_tolerance_limits",
    title="ISO 286 tolerance class limits for a hole or shaft (e.g. 25 H7, 25 g6)",
    description="Upper and lower deviations, IT tolerance and the maximum/minimum size of one feature from its "
                "ISO 286 tolerance class: holes C D E F G H JS K M N P R S U, shafts c d e f g h js k m n p r s u, "
                "grades IT5-IT16.",
    inputs=[SIZE_IN, Input("tolerance_class", "text", "tolerance class, e.g. 'H7' (hole) or 'g6' (shaft)",
                           example="H7")],
    outputs=[Output("upper_deviation", "um", "upper deviation (ES for holes, es for shafts)"),
             Output("lower_deviation", "um", "lower deviation (EI for holes, ei for shafts)"),
             Output("max_size", "mm", "maximum limit of size"),
             Output("min_size", "mm", "minimum limit of size"),
             Output("tolerance", "um", "IT tolerance (upper - lower)"),
             Output("feature", "text", "hole or shaft")],
    formula=[("shafts c..g: es = fundamental deviation, ei = es - IT; shafts k..u: ei = f.d., es = ei + IT", CITE_DEV),
             ("holes: EI = -es (C..G, H); ES = -ei + delta (K, M, N <= IT8; P..U <= IT7); delta = 0 for D <= 3 mm",
              CITE_RULES),
             ("js/JS: +/- IT/2", CITE_JS), ("IT from ISO 286-1 Table 1", CITE_IT)],
    assumptions=["nominal size in the band 'over a up to and including b'", "k shaft: ei from the table for IT4-IT7, "
                 "otherwise 0"],
    citations=[CITE_IT, CITE_DEV, CITE_RULES, CITE_JS],
    confidence="medium",
    tags=["tolerance", "iso 286", "limits", "h7", "g6", "hole tolerance", "shaft tolerance", "deviation",
          "it grade", "tolerance class"],
    golden=[
        Golden({"size": "25 mm", "tolerance_class": "H7"}, {"upper_deviation": 21.0, "lower_deviation": 0.0,
                                                          "max_size": 25.021}, rel_tol=1e-9,
               source="ISO 286-2 / Shigley Table A-11: IT7 at 18-30 mm = 0.021 mm -> H7 = +21/0 um", kind="standard"),
        Golden({"size": "25 mm", "tolerance_class": "g6"}, {"upper_deviation": -7.0, "lower_deviation": -20.0},
               rel_tol=1e-9, source="local-harness CAD_RULES 12.4 (ISO 286-2): g6 at 18-30 mm = -7/-20 um",
               kind="standard"),
        Golden({"size": "18 mm", "tolerance_class": "K7"}, {"upper_deviation": 6.0, "lower_deviation": -12.0},
               rel_tol=1e-9, source="hand: ISO 286-1 rule ES = -ei(k) + delta = -1 + (18 - 11) = +6 um, EI = 6 - 18 "
                                    "= -12 um (ISO 286-2 K7 10-18 mm: +6/-12)", kind="hand"),
        Golden({"size": "40 mm", "tolerance_class": "js7"}, {"upper_deviation": 12.0, "lower_deviation": -12.0},
               rel_tol=1e-9, source="hand: IT7 = 25 um (odd) -> js7 = +/-12 um (ISO 286-2 rounding rule)",
               kind="hand"),
        Golden({"size": "100 mm", "tolerance_class": "N7"}, {"upper_deviation": -10.0, "lower_deviation": -45.0},
               rel_tol=1e-9, source="hand: ES = -ei(n) + delta = -23 + (35 - 22) = -10 um; EI = -10 - 35 = -45 um",
               kind="hand"),
        Golden({"size": "25 mm", "tolerance_class": "Q7"}, raises="InputError", source="Q is not a position",
               kind="hand"),
    ],
)
def iso286_tolerance_limits(size, tolerance_class):
    dv = deviations(size, tolerance_class)
    return {"upper_deviation": dv["upper"], "lower_deviation": dv["lower"], "max_size": size + dv["upper"] / 1000.0,
            "min_size": size + dv["lower"] / 1000.0, "tolerance": dv["upper"] - dv["lower"], "feature": dv["kind"]}


@calculator(
    id="iso286_fit",
    title="ISO 286 fit between hole and shaft (e.g. 8 mm H7/g6): clearance or interference",
    description="Limits of the hole and the shaft, maximum and minimum clearance (negative = interference) and "
                "the fit type (clearance / transition / interference) for an ISO 286 hole/shaft pair, with the "
                "preferred-fit name when it is one of Shigley Table 7-9.",
    inputs=[SIZE_IN,
            Input("fit", "text", "fit as 'H7/g6' (give this OR hole_class + shaft_class)", optional=True,
                  example="H7/g6"),
            Input("hole_class", "text", "hole class, e.g. 'H7'", optional=True),
            Input("shaft_class", "text", "shaft class, e.g. 'g6'", optional=True)],
    outputs=[Output("hole_max", "mm", "hole maximum size"), Output("hole_min", "mm", "hole minimum size"),
             Output("shaft_max", "mm", "shaft maximum size"), Output("shaft_min", "mm", "shaft minimum size"),
             Output("max_clearance", "mm", "maximum clearance = hole max - shaft min (negative = interference)"),
             Output("min_clearance", "mm", "minimum clearance = hole min - shaft max (negative = interference)"),
             Output("max_interference", "mm", "maximum interference = max(0, shaft max - hole min)"),
             Output("fit_type", "text", "clearance, transition or interference"),
             Output("fit_name", "text", "preferred-fit name (Shigley Table 7-9) or 'not a preferred fit'")],
    formula=["hole and shaft limits from iso286_tolerance_limits",
             ("c_max = ES - ei;  c_min = EI - es", shig("Sec. 7-8 (Limits and Fits): Dmax = D + dD, dmin = d + dF - dd; clearance = hole - shaft")),
             "clearance if c_min >= 0; interference if c_max <= 0; otherwise transition"],
    constraints=[Constraint("give fit, or hole_class and shaft_class",
                            lambda v: (v["fit"] is not None) != (v["hole_class"] is not None and
                                                                 v["shaft_class"] is not None)
                            and (v["fit"] is None or (v["hole_class"] is None and v["shaft_class"] is None)),
                            fix="pass fit='H7/g6', or hole_class='H7' and shaft_class='g6'")],
    assumptions=["hole and shaft at the same nominal size", "20 degC reference temperature (ISO 1)"],
    citations=[CITE_IT, CITE_DEV, CITE_RULES, shig("Table 7-9 (Descriptions of Preferred Fits Using the Basic Hole "
                                                    "System)")],
    confidence="medium",
    tags=["fit", "iso 286", "h7 g6", "press fit", "clearance fit", "interference fit", "transition fit",
          "bearing fit", "limits and fits", "shaft hole fit"],
    golden=[
        Golden({"size": "34 mm", "fit": "H11/c11"},
               {"hole_max": 34.160, "hole_min": 34.000, "shaft_max": 33.880, "shaft_min": 33.720,
                "max_clearance": 0.440, "min_clearance": 0.120, "fit_type": "clearance", "fit_name": "loose running"},
               rel_tol=1e-9, source="Shigley 10e Example 7-7, Sec. 7-8 Limits and Fits (loose running fit, 34 mm "
                                    "H11/c11): D = 34.000-34.160 mm, d = 33.720-33.880 mm (numbering also 7-7 in the "
                                    "8e Ch. 7 sample, where 7-6 is the key example)", kind="published"),
        Golden({"size": "8 mm", "hole_class": "H7", "shaft_class": "g6"},
               {"hole_max": 8.015, "shaft_min": 7.986, "shaft_max": 7.995, "max_clearance": 0.029,
                "min_clearance": 0.005, "fit_type": "clearance"}, rel_tol=1e-9,
               source="local-harness CAD_RULES.md 12.4 golden example: 8 H7/g6 -> hole 8.000-8.015, shaft "
                      "7.986-7.995, clearance +0.005...+0.029 (ISO 286-2)", kind="standard"),
        Golden({"size": "8 mm", "fit": "H7/p6"}, {"max_clearance": 0.0, "min_clearance": -0.024,
                                                 "max_interference": 0.024, "fit_type": "interference"},
               abs_tol=1e-12, source="CAD_RULES.md 12.4: 8 H7/p6 -> clearance -0.024...0.000 (interference)",
               kind="standard"),
        Golden({"size": "2 in", "fit": "H7/s6"}, {"hole_max": "2.0012 in", "shaft_min": "2.0021 in",
                                                  "shaft_max": "2.0028 in", "fit_name": "medium drive"},
               rel_tol=4e-5, source="Shigley 10e Example 7-8, Sec. 7-8 (medium drive fit, 2 in basic H7/s6): D = "
                                    "2.0000-2.0012 in, d = 2.0021-2.0028 in (hand: 50.8 mm, IT7 30 um, s = +53 um, "
                                    "IT6 19 um)",
               kind="published"),
        Golden({"size": "8 mm", "fit": "H7/g6", "hole_class": "H7"}, raises="InputError",
               source="fit and classes both given", kind="hand"),
    ],
)
def iso286_fit(size, fit, hole_class, shaft_class):
    if fit is not None:
        parts = [p.strip() for p in str(fit).replace("-", "/").split("/")]
        if len(parts) != 2:
            raise InputError(f"fit {fit!r} must look like 'H7/g6'", field="fit")
        hole_class, shaft_class = parts
    h = deviations(size, hole_class)
    s = deviations(size, shaft_class)
    if h["kind"] != "hole" or s["kind"] != "shaft":
        raise InputError("the hole class must be upper case (H7) and the shaft class lower case (g6)", field="fit",
                         fix="e.g. fit='H7/g6'")
    cmax = (h["upper"] - s["lower"]) / 1000.0
    cmin = (h["lower"] - s["upper"]) / 1000.0
    ftype = "clearance" if cmin >= 0 else ("interference" if cmax <= 0 else "transition")
    key = f"{h['letters']}{h['grade']}/{s['letters']}{s['grade']}"
    tbl = get_table("machine_elements.preferred_fits")
    name = "not a preferred fit"
    if any(r["fit"] == key for r in tbl.rows):
        name = tbl.lookup({"fit": key}, None, ["name"])["values"]["name"]["value"]
    return {"hole_max": size + h["upper"] / 1000.0, "hole_min": size + h["lower"] / 1000.0,
            "shaft_max": size + s["upper"] / 1000.0, "shaft_min": size + s["lower"] / 1000.0,
            "max_clearance": cmax, "min_clearance": cmin, "max_interference": max(0.0, -cmin),
            "fit_type": ftype, "fit_name": name}


@calculator(
    id="iso2768_general_tolerance",
    title="ISO 2768-1 general tolerance for an untoleranced linear dimension (f, m, c, v)",
    description="Permissible deviation (+/-) of a linear dimension without an individual tolerance, from ISO "
                "2768-1 class f (fine), m (medium), c (coarse) or v (very coarse); e.g. 'ISO 2768-m' on a drawing.",
    inputs=[Input("size", "mm", "nominal dimension", min="0.5 mm", max="4000 mm",
                  range_note="ISO 2768-1 Table 1 covers 0.5 to 4000 mm"),
            Input("tolerance_class", description="general tolerance class",
                  choices={"f": "fine", "m": "medium", "c": "coarse", "v": "very coarse"})],
    outputs=[Output("tolerance", "mm", "permissible deviation, +/-"),
             Output("max_size", "mm", "upper limit"), Output("min_size", "mm", "lower limit")],
    formula=["tolerance = table(ISO 2768-1, class, size band)", "limits = size +/- tolerance"],
    assumptions=["linear dimensions only (not angles, radii or chamfers)", "drawing states the general class"],
    citations=[cite("ISO 2768-1:1989, General tolerances - Part 1: Tolerances for linear and angular dimensions "
                    "without individual tolerance indications", "Table 1")],
    confidence="medium",
    tags=["general tolerance", "iso 2768", "untoleranced", "title block tolerance", "2768-m", "machining tolerance"],
    golden=[
        Golden({"size": "50 mm", "tolerance_class": "m"}, {"tolerance": 0.3, "max_size": 50.3},
               source="local-harness CAD_RULES.md 12.5 (ISO 2768-1): class m, 30-120 mm = +/-0.3 mm", kind="standard"),
        Golden({"size": "10 mm", "tolerance_class": "f"}, {"tolerance": 0.1},
               source="CAD_RULES.md 12.5: class f, 6-30 mm = +/-0.1 mm", kind="standard"),
        Golden({"size": "0.5 mm", "tolerance_class": "m"}, {"tolerance": 0.1},
               source="ISO 2768-1 Table 1: class m, 0.5-3 mm = +/-0.1 mm (first band includes 0.5)", kind="standard"),
        Golden({"size": "2 mm", "tolerance_class": "v"}, raises="RangeError",
               source="class v has no tolerance for 0.5-3 mm", kind="hand"),
    ],
)
def iso2768_general_tolerance(size, tolerance_class):
    tbl = get_table("machine_elements.iso2768_linear")
    row = next(r for r in tbl.rows if (r["over"] < size or (r["over"] == 0.5 and size == 0.5)) and size <= r["to"])
    if row[tolerance_class] is None:
        raise RangeError(f"ISO 2768-1 gives no class-{tolerance_class} tolerance for {size:g} mm",
                         fix="use class c, or give an explicit tolerance", field="tolerance_class")
    t = tbl.lookup({"band": row["band"]}, None, [tolerance_class])["values"][tolerance_class]["value"]
    return {"tolerance": t, "max_size": size + t, "min_size": size - t}


@calculator(
    id="tolerance_stackup",
    title="Tolerance stack-up of a 1-D dimension chain: worst case and RSS (statistical)",
    description="Nominal value and limits of a gap (or any resulting dimension) in a one-dimensional chain of "
                "dimensions with symmetric tolerances: worst-case sum of tolerances and root-sum-square "
                "(statistical) estimate.",
    inputs=[Input("nominals", "mm", "nominal value of each dimension in the chain", many=True, min_items=1,
                  max_items=200),
            Input("tolerances", "mm", "symmetric tolerance +/- of each dimension (same order)", many=True,
                  min_items=1, max_items=200, min=0),
            Input("signs", "1", "+1 if the dimension adds to the gap, -1 if it subtracts (same order)", many=True,
                  min_items=1, max_items=200, min=-1, max=1)],
    outputs=[Output("nominal", "mm", "nominal resulting dimension sum(s_i * x_i)"),
             Output("worst_case_tolerance", "mm", "worst-case tolerance sum(|t_i|)"),
             Output("rss_tolerance", "mm", "statistical tolerance sqrt(sum(t_i^2))"),
             Output("min_worst_case", "mm", "minimum resulting dimension, worst case"),
             Output("max_worst_case", "mm", "maximum resulting dimension, worst case"),
             Output("min_rss", "mm", "minimum resulting dimension, RSS"),
             Output("max_rss", "mm", "maximum resulting dimension, RSS")],
    formula=[("w = sum(s_i x_i);  t_w = sum(t_i)  (worst case)", shig("Sec. 1-14 (Dimensions and Tolerances: "
                                                                         "tolerance of a stack is the sum)")),
             ("t_rss = sqrt(sum(t_i^2))", cite("D. C. Montgomery, G. C. Runger, Applied Statistics and Probability "
                                                "for Engineers, 6th ed., Wiley (2014)",
                                                "Ch. 5 (linear functions of independent random variables: "
                                                "variances add)"))],
    constraints=[Constraint("all lists the same length",
                            lambda v: len(v["nominals"]) == len(v["tolerances"]) == len(v["signs"]),
                            fix="give one tolerance and one sign per nominal"),
                 Constraint("signs are +1 or -1", lambda v: all(s in (-1.0, 1.0) for s in v["signs"]),
                            fix="use +1 or -1 for each sign")],
    assumptions=["one-dimensional chain, symmetric tolerances", "RSS: independent, centred, normally distributed "
                 "dimensions whose tolerances are the same multiple of sigma (e.g. +/-3 sigma)"],
    citations=[shig("Sec. 1-14 (Dimensions and Tolerances)")],
    confidence="high",
    tags=["tolerance stack", "stack-up", "worst case", "rss", "gap analysis", "assembly tolerance", "statistical"],
    golden=[
        Golden({"nominals": ["50 mm", "20 mm", "29.5 mm"], "tolerances": ["0.1 mm", "0.05 mm", "0.05 mm"],
                "signs": [1, -1, -1]},
               {"nominal": 0.5, "worst_case_tolerance": 0.2, "min_worst_case": 0.3, "max_worst_case": 0.7,
                "rss_tolerance": 0.1224745, "min_rss": 0.3775255}, rel_tol=1e-6,
               source="hand: gap = 50 - 20 - 29.5 = 0.5 mm; WC = 0.1 + 0.05 + 0.05 = 0.2 -> 0.3..0.7; RSS = "
                      "sqrt(0.01 + 0.0025 + 0.0025) = 0.1224745 -> 0.3775..0.6225 mm", kind="hand"),
        Golden({"nominals": ["41 mm", "10 mm", "10 mm", "10 mm", "10 mm"],
                "tolerances": ["0.3 mm", "0.2 mm", "0.2 mm", "0.2 mm", "0.2 mm"], "signs": [1, -1, -1, -1, -1]},
               {"nominal": 1.0, "worst_case_tolerance": 1.1, "min_worst_case": -0.1, "rss_tolerance": 0.5,
                "min_rss": 0.5}, rel_tol=1e-9,
               source="hand: 41 - 4*10 = 1.0; WC = 0.3 + 4*0.2 = 1.1 -> -0.1..2.1 (can interfere); RSS = "
                      "sqrt(0.09 + 4*0.04) = 0.5 -> 0.5..1.5 mm", kind="hand"),
    ],
)
def tolerance_stackup(nominals, tolerances, signs):
    nom = sum(s * x for s, x in zip(signs, nominals))
    wc = sum(tolerances)
    rss = math.sqrt(sum(t * t for t in tolerances))
    out = {"nominal": nom, "worst_case_tolerance": wc, "rss_tolerance": rss, "min_worst_case": nom - wc,
           "max_worst_case": nom + wc, "min_rss": nom - rss, "max_rss": nom + rss}
    if nom - wc < 0 <= nom + wc:
        out["_warnings"] = ["the worst-case range includes zero / negative values: parts can interfere"]
    return out


PRESS = shig("Sec. 3-16 (Press and Shrink Fits): interface pressure and tangential stresses; Sec. 7-8 (stress and "
             "torque capacity in interference fits)")


@calculator(
    id="press_fit_lame",
    title="Press / shrink fit: interface pressure, hub and shaft stresses, torque and axial capacity",
    description="Interference fit of a (solid or hollow) shaft in a hub from the diametral interference: Lame "
                "thick-cylinder interface pressure for different materials, tangential stresses at the "
                "interface, hub bore von Mises stress, and the friction torque and axial force the fit can hold.",
    inputs=[Input("diameter", "mm", "nominal interface diameter d", gt=0),
            Input("hub_outer_diameter", "mm", "hub outside diameter", gt=0),
            Input("shaft_inner_diameter", "mm", "shaft bore (0 = solid shaft)", default="0 mm",
                  default_note="solid shaft", min=0),
            Input("interference", "mm", "diametral interference delta (shaft diameter - hole diameter)", gt=0),
            Input("shaft_modulus", "MPa", "Young's modulus of the shaft", gt=0, max="450 GPa"),
            Input("shaft_poisson", "1", "Poisson ratio of the shaft", gt=0, lt=0.5),
            Input("hub_modulus", "MPa", "Young's modulus of the hub", gt=0, max="450 GPa"),
            Input("hub_poisson", "1", "Poisson ratio of the hub", gt=0, lt=0.5),
            Input("length", "mm", "engaged length of the fit", gt=0),
            Input("friction", "1", "coefficient of friction at the interface", gt=0, max=0.6)],
    outputs=[Output("pressure", "MPa", "interface pressure p"),
             Output("hub_hoop_stress", "MPa", "hub tangential stress at the bore (tension)"),
             Output("shaft_hoop_stress", "MPa", "shaft tangential stress at the interface (compression)"),
             Output("hub_von_mises", "MPa", "von Mises stress at the hub bore (plane stress, sigma_r = -p)"),
             Output("axial_capacity", "N", "axial force to push the shaft out F = pi f p l d"),
             Output("torque_capacity", "N*m", "torque transmitted by friction T = (pi/2) f p l d^2")],
    formula=[("p = delta / { d/Eo [(do^2 + d^2)/(do^2 - d^2) + nu_o] + d/Ei [(d^2 + di^2)/(d^2 - di^2) - nu_i] }",
              PRESS),
             ("sigma_t,hub = p (do^2 + d^2)/(do^2 - d^2);  sigma_t,shaft = -p (d^2 + di^2)/(d^2 - di^2)", PRESS),
             ("F = pi f p l d;  T = (pi/2) f p l d^2", PRESS),
             "sigma_vm = sqrt(st^2 - st*sr + sr^2), sr = -p"],
    constraints=[Constraint("hub_outer_diameter > diameter > shaft_inner_diameter",
                            lambda v: v["hub_outer_diameter"] > v["diameter"] > v["shaft_inner_diameter"],
                            fix="the hub OD must exceed the interface diameter, which must exceed the shaft bore")],
    assumptions=["linear elastic, plane stress, long cylinders of equal length", "uniform interface pressure",
                 "no yielding; friction coefficient constant", "interference is diametral"],
    citations=[PRESS],
    confidence="high",
    tags=["press fit", "shrink fit", "interference fit", "lame", "hub stress", "interface pressure",
          "torque capacity", "bearing seat"],
    golden=[
        Golden({"diameter": "50 mm", "hub_outer_diameter": "100 mm", "interference": "0.05 mm",
                "shaft_modulus": "207 GPa", "shaft_poisson": 0.3, "hub_modulus": "207 GPa", "hub_poisson": 0.3,
                "length": "40 mm", "friction": 0.12},
               {"pressure": 77.625, "hub_hoop_stress": 129.375, "shaft_hoop_stress": -77.625,
                "hub_von_mises": 181.125, "axial_capacity": 58527.87, "torque_capacity": 1463.197}, rel_tol=2e-6,
               source="hand, same-material form of Shigley Sec. 3-16: p = E delta/(2R^3)*[(ro^2 - R^2)(R^2)/(ro^2)] = "
                      "207000*0.025/(2*15625)*(1875*625/2500) = 77.625 MPa; hub = 77.625*12500/7500 = 129.375; vm = "
                      "sqrt(129.375^2 + 129.375*77.625 + 77.625^2) = 181.125; F = pi*0.12*77.625*40*50 = 58527.9 N; "
                      "T = (pi/2)*0.12*77.625*40*2500 = 1463.2 N*m", kind="hand"),
        Golden({"diameter": "30 mm", "hub_outer_diameter": "60 mm", "shaft_inner_diameter": "10 mm",
                "interference": "0.03 mm", "shaft_modulus": "207 GPa", "shaft_poisson": 0.29,
                "hub_modulus": "71 GPa", "hub_poisson": 0.33, "length": "25 mm", "friction": 0.15},
               {"pressure": 30.52527, "hub_hoop_stress": 50.87544, "shaft_hoop_stress": -38.15658,
                "torque_capacity": 161.8278}, rel_tol=2e-6,
               source="hand: A = (30/71000)*((3600+900)/(3600-900) + 0.33) = 8.43662e-4; B = (30/207000)*((900+100)/"
                      "(900-100) - 0.29) = 1.39130e-4; p = 0.03/(A+B) = 30.52527 MPa; hub = p*4500/2700 = 50.87544; "
                      "shaft = -p*1000/800 = -38.15658; T = (pi/2)*0.15*30.52527*25*900 = 161.828 N*m", kind="hand"),
    ],
)
def press_fit_lame(diameter, hub_outer_diameter, shaft_inner_diameter, interference, shaft_modulus, shaft_poisson,
                   hub_modulus, hub_poisson, length, friction):
    d, do, di = diameter, hub_outer_diameter, shaft_inner_diameter
    a = (d / hub_modulus) * ((do ** 2 + d ** 2) / (do ** 2 - d ** 2) + hub_poisson)
    b = (d / shaft_modulus) * ((d ** 2 + di ** 2) / (d ** 2 - di ** 2) - shaft_poisson)
    p = interference / (a + b)
    st_h = p * (do ** 2 + d ** 2) / (do ** 2 - d ** 2)
    st_s = -p * (d ** 2 + di ** 2) / (d ** 2 - di ** 2)
    vm = math.sqrt(st_h ** 2 + st_h * p + p ** 2)
    return {"pressure": p, "hub_hoop_stress": st_h, "shaft_hoop_stress": st_s, "hub_von_mises": vm,
            "axial_capacity": math.pi * friction * p * length * d,
            "torque_capacity": math.pi / 2 * friction * p * length * d * d / 1000.0}
