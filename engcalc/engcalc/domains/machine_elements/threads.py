"""Screw threads: ISO metric and unified geometry, stress areas, tap drills, thread stripping, engagement."""
from __future__ import annotations

import math

from engcalc.core import Golden, Input, Output, calculator, cite, get_table

from ._common import ASME_B11, ISO68, ISO724, MH31, basic_profile, parse_metric, parse_thread, parse_unified, shig

PROFILE = cite(ISO68, "Clause 4 (basic profile: H = 0.866025 P, d2 = d - 0.649519 P, D1 = d - 1.082532 P)")
BASICDIM = cite(ISO724, "Table 1 (basic dimensions d2, D1)")
AT_METRIC = shig("Table 8-1 and its footnote: At = (pi/4)((dp + dr)/2)^2, dp = d - 0.649519 p, dr = d - 1.226869 p")
AT_UNIFIED = shig("Table 8-2 and its footnote: At = (pi/4)((dp + dr)/2)^2, dp = d - 0.649519/N, dr = d - 1.299038/N")

THREAD_IN = Input("thread", "text", "thread designation: ISO metric 'M10' (coarse) or 'M10x1.25', or unified "
                                    "'1/4-20', '#10-32', '1 1/4-7'", example="M10")


@calculator(
    id="metric_thread_geometry",
    title="ISO metric thread geometry: pitch/minor diameters, tensile stress area At",
    description="Basic dimensions of an ISO metric screw thread from its designation: pitch, fundamental triangle "
                "height H, pitch diameter d2, internal minor diameter D1, bolt root diameter d3, tensile-stress "
                "area At and root area Ar. 'M10' means coarse pitch; give 'M10x1.25' for a fine pitch.",
    inputs=[Input("thread", "text", "ISO metric designation, e.g. 'M8' (coarse) or 'M8x1' (fine)", example="M10")],
    outputs=[Output("d", "mm", "nominal (major) diameter"),
             Output("p", "mm", "pitch"),
             Output("h", "mm", "height of the fundamental triangle H = 0.866025 P"),
             Output("d2", "mm", "basic pitch diameter d2 = d - 0.649519 P"),
             Output("d1", "mm", "basic minor diameter of the internal thread D1 = d - 1.082532 P"),
             Output("d3", "mm", "minor (root) diameter of the bolt d3 = d - 1.226869 P"),
             Output("at", "mm^2", "tensile-stress area At = (pi/4)((d2 + d3)/2)^2", sig=4),
             Output("ar", "mm^2", "root area Ar = (pi/4) d3^2", sig=4),
             Output("tap_drill_d_minus_p", "mm", "common tap drill D - P (about 77 % thread)"),
             Output("designation", "text", "normalised designation"),
             Output("series", "text", "coarse, fine or non-standard"),
             Output("standard", "bool", "true if the size/pitch is a row of machine_elements.metric_threads")],
    formula=[("H = (sqrt(3)/2) P;  d2 = d - 0.649519 P;  D1 = d - 1.082532 P", PROFILE),
             ("d3 = d - 1.226869 P;  At = (pi/4) ((d2 + d3)/2)^2;  Ar = (pi/4) d3^2", AT_METRIC),
             ("tap drill (approx.) = D - P", cite(MH31, "Tapping: tap drill sizes for ISO metric threads"))],
    assumptions=["basic (zero-tolerance) ISO 68-1 profile, 60 deg thread angle",
                 "single-start thread", "stress areas as defined for ISO bolts (Shigley Table 8-1)"],
    citations=[PROFILE, BASICDIM, AT_METRIC],
    confidence="high",
    tags=["thread", "screw", "bolt", "metric", "pitch diameter", "minor diameter", "stress area",
          "tensile stress area", "iso 724", "iso 261", "coarse", "fine"],
    golden=[
        Golden({"thread": "M10"}, {"d2": 9.026, "d1": 8.376, "p": 1.5}, rel_tol=6e-5,
               source="ISO 724:1993 Table 1: M10x1.5 d2 = 9.026 mm, D1 = 8.376 mm", kind="standard"),
        Golden({"thread": "M10"}, {"at": 58.0, "ar": 52.3}, rel_tol=1.5e-3,
               source="Shigley 10e Table 8-1: M10 coarse At = 58.0 mm^2, Ar = 52.3 mm^2", kind="published"),
        Golden({"thread": "M12x1.25"}, {"at": 92.1, "ar": 86.0, "series": "fine"}, rel_tol=1.5e-3,
               source="Shigley 10e Table 8-1: M12x1.25 At = 92.1 mm^2, Ar = 86.0 mm^2", kind="published"),
        Golden({"thread": "M3"}, {"at": 5.03, "d3": 2.38657, "tap_drill_d_minus_p": 2.5}, rel_tol=1.5e-3,
               source="Shigley 10e Table 8-1: M3 At = 5.03 mm^2; hand: d3 = 3 - 1.226869*0.5 = 2.38657 mm; "
                      "tap drill = 3 - 0.5 = 2.5 mm (local-harness CAD_RULES 12.1)", kind="published"),
        Golden({"thread": "M10x5"}, raises="RangeError", source="a 5 mm pitch on M10 is not a thread", kind="hand"),
        Golden({"thread": "10 mm"}, raises="InputError", source="not a metric designation", kind="hand"),
    ],
)
def metric_thread_geometry(thread):
    t = parse_metric(thread)
    g = basic_profile(t["d"], t["p"])
    out = {"d": t["d"], "p": t["p"], "h": g["h"], "d2": g["d2"], "d1": g["d1"], "d3": g["d3"], "at": g["at"],
           "ar": g["ar"], "tap_drill_d_minus_p": t["d"] - t["p"], "designation": t["designation"],
           "series": t["series"], "standard": t["standard"]}
    if not t["standard"]:
        out["_warnings"] = [f"{t['designation']} is not a row of machine_elements.metric_threads (ISO 261/262); "
                            "the basic-profile formulas still apply"]
    return out


@calculator(
    id="unified_thread_geometry",
    title="Unified inch thread (UNC/UNF) geometry and tensile stress area",
    description="Basic dimensions of a unified inch screw thread from its designation ('1/4-20', '#10-32', "
                "'1 1/4-7'): pitch, pitch diameter, minor diameters, tensile-stress area At and root area Ar "
                "as defined for Shigley Table 8-2.",
    inputs=[Input("thread", "text", "unified designation, e.g. '1/4-20', '#10-32 UNF', '3/8-16 UNC'",
                  example="1/4-20")],
    outputs=[Output("d", "in", "basic major diameter"),
             Output("tpi", "1", "threads per inch N", integer=True),
             Output("p", "in", "pitch 1/N"),
             Output("d2", "in", "basic pitch diameter dp = d - 0.649519/N"),
             Output("d1", "in", "basic minor diameter of the internal thread D1 = d - 1.082532/N"),
             Output("dr", "in", "minor diameter used for Ar, dr = d - 1.299038/N"),
             Output("at", "in^2", "tensile-stress area At = (pi/4)(d - 0.9743/N)^2", sig=4),
             Output("ar", "in^2", "root area Ar = (pi/4) dr^2", sig=4),
             Output("designation", "text", "normalised designation"),
             Output("series", "text", "UNC, UNF or UN (non-standard pitch for the size)")],
    formula=[("dp = d - 0.649519/N;  dr = d - 1.299038/N;  At = (pi/4)((dp + dr)/2)^2;  Ar = (pi/4) dr^2",
              AT_UNIFIED),
             ("numbered sizes: d = 0.060 + 0.013 * size_number in", cite(ASME_B11, "numbered sizes (Table 2 note)")),
             ("D1 = d - 1.082532/N (basic internal minor diameter)", cite(ASME_B11, "basic profile (Fig. 1)"))],
    assumptions=["basic (zero-tolerance) 60 deg unified profile", "single-start thread"],
    citations=[AT_UNIFIED, cite(ASME_B11, "basic profile and standard series")],
    confidence="high",
    tags=["thread", "screw", "bolt", "unified", "unc", "unf", "inch", "tpi", "stress area"],
    golden=[
        Golden({"thread": "1/4-20"}, {"at": 0.0318, "ar": 0.0269, "series": "UNC"}, rel_tol=2e-3,
               source="Shigley 10e Table 8-2: 1/4-20 UNC At = 0.0318 in^2, Ar = 0.0269 in^2", kind="published"),
        Golden({"thread": "1/2-13 UNC"}, {"at": 0.1419, "ar": 0.1257, "d": 0.5, "tpi": 13}, rel_tol=1e-3,
               source="Shigley 10e Table 8-2: 1/2-13 UNC At = 0.1419 in^2, Ar = 0.1257 in^2", kind="published"),
        Golden({"thread": "#10-32"}, {"at": 0.0200, "d": 0.19, "series": "UNF"}, rel_tol=2.5e-3,
               source="Shigley 10e Table 8-2: #10-32 UNF At = 0.0200 in^2; d = 0.060 + 0.013*10 = 0.190 in",
               kind="published"),
        Golden({"thread": "M10"}, raises="InputError", source="metric designation given to the unified tool",
               kind="hand"),
    ],
)
def unified_thread_geometry(thread):
    t = parse_unified(thread)
    d, n = t["d_in"], t["tpi"]
    dp = d - 0.649519 / n
    dr = d - 1.299038 / n
    out = {"d": d, "tpi": n, "p": 1.0 / n, "d2": dp, "d1": d - 1.082532 / n, "dr": dr,
           "at": math.pi / 4 * ((dp + dr) / 2) ** 2, "ar": math.pi / 4 * dr ** 2,
           "designation": t["designation"], "series": t["series"]}
    if not t["standard"]:
        out["_warnings"] = [f"{t['designation']}: {n} TPI is not the UNC or UNF pitch for this size"]
    return out


@calculator(
    id="tap_drill_size",
    title="Tap drill diameter for a given percentage of thread (metric or inch)",
    description="Tap drill diameter for a tapped hole from the major diameter, pitch and desired percentage of "
                "full thread (Machinery's Handbook rule), plus the common D - P drill and the basic internal "
                "minor diameter for comparison.",
    inputs=[THREAD_IN,
            Input("percent_thread", "%", "desired percentage of full thread height", default="75 %",
                  default_note="75 % thread is the usual shop default for tapping (Machinery's Handbook, "
                               "tap drill tables)", min="50 %", max="100 %",
                  range_note="the tap-drill rule is used for 50-100 % thread",
                  fix="use 60-75 % for hard or tough materials, up to 100 % only for soft materials")],
    outputs=[Output("drill", "mm", "tap drill diameter for the requested thread percentage"),
             Output("drill_d_minus_p", "mm", "simple rule D - P (about 77 % thread)"),
             Output("d1_basic", "mm", "basic minor diameter of the internal thread D1 = D - 1.082532 P"),
             Output("pitch", "mm", "thread pitch")],
    formula=[("drill = D - (percent_thread * P) / 76.98   (D, P in mm; = D - 0.01299 * % / TPI in inch)",
              cite(MH31, "Tapping and thread cutting: tap drill size formula (percentage of full thread)")),
             ("D1 = D - 1.082532 P", PROFILE)],
    assumptions=["'percentage of thread' as defined in Machinery's Handbook (100 % = 1.299 P total depth)",
                 "drilled hole equals the drill size (no oversize from drill wander)"],
    citations=[cite(MH31, "Tapping and thread cutting: tap drill size formula and tables"), PROFILE],
    confidence="medium",
    accuracy="drilled holes typically run slightly oversize; choose the nearest standard drill",
    tags=["tap drill", "tapping", "drill size", "thread percentage", "tapped hole", "pilot hole"],
    golden=[
        Golden({"thread": "1/4-20"}, {"drill": "0.201 in"}, rel_tol=2e-3,
               source="Machinery's Handbook tap drill table: 1/4-20 UNC at about 75 % thread -> No. 7 drill "
                      "(0.2010 in); hand: 0.25 - 0.01299*75/20 = 0.20129 in", kind="published"),
        Golden({"thread": "M6"}, {"drill": 5.025721, "drill_d_minus_p": 5.0, "d1_basic": 4.917468},
               rel_tol=1e-6, source="hand: 6 - 75*1/76.98 = 5.025721 mm; D - P = 6 - 1 = 5.0 mm; "
                                    "D1 = 6 - 1.082532*1 = 4.917468 mm", kind="hand"),
        Golden({"thread": "M8", "percent_thread": "60 %"}, {"drill": 7.025721, "drill_d_minus_p": 6.75},
               rel_tol=1e-6, source="hand: 8 - 60*1.25/76.98 = 8 - 0.974279 = 7.025721 mm; D - P = 8 - 1.25 = "
                                    "6.75 mm (the nearest standard drill, 6.8 mm, is listed in CAD_RULES 12.1)",
               kind="hand"),
        Golden({"thread": "M6", "percent_thread": "120 %"}, raises="RangeError", source="above 100 % thread",
               kind="hand"),
    ],
)
def tap_drill_size(thread, percent_thread):
    t = parse_thread(thread)
    d, p = t["d"], t["p"]
    return {"drill": d - percent_thread * p / 76.98, "drill_d_minus_p": d - p, "d1_basic": d - 1.082532 * p,
            "pitch": p}


STRIP = cite(MH31, "Strength of screw threads: shear areas of external and internal threads (FED-STD-H28/2B "
                   "formulas, length of engagement)")


@calculator(
    id="thread_stripping_strength",
    title="Thread stripping vs bolt break: shear areas, strip loads, required engagement length",
    description="Compares the tensile break load of the screw (At * Sut) with the thread-stripping loads of the "
                "external (screw) and internal (nut / tapped hole) threads, using shear areas from the basic "
                "60 deg profile. Gives the engagement length needed so that the screw breaks before either "
                "thread strips.",
    inputs=[THREAD_IN,
            Input("engagement_length", "mm", "length of thread engagement Le", gt=0),
            Input("bolt_tensile_strength", "MPa", "tensile strength of the screw material Sut (e.g. 800 MPa for "
                  "class 8.8 <= M16)", gt=0, max=2500),
            Input("bolt_shear_strength", "MPa", "ultimate shear strength of the screw material (steel: about "
                  "0.67 Sut, Shigley Eq. 6-54)", gt=0, max=2000),
            Input("nut_shear_strength", "MPa", "ultimate shear strength of the nut / tapped-part material",
                  gt=0, max=2000)],
    outputs=[Output("as_external", "mm^2", "stripping shear area of the external (screw) thread"),
             Output("as_internal", "mm^2", "stripping shear area of the internal thread"),
             Output("f_strip_external", "N", "load that strips the screw thread"),
             Output("f_strip_internal", "N", "load that strips the internal thread"),
             Output("f_bolt_break", "N", "tensile break load of the screw At * Sut"),
             Output("weakest", "text", "first failure mode: bolt_tensile, external_strip or internal_strip"),
             Output("le_required", "mm", "engagement length at which both strip loads equal the break load"),
             Output("le_over_d", "1", "given engagement length / nominal diameter")],
    formula=[("As_ext = pi n Le D1 [1/(2n) + 0.57735 (d2 - D1)] = 0.75 pi D1 Le   (basic dimensions)", STRIP),
             ("As_int = pi n Le d [1/(2n) + 0.57735 (d - d2)] = 0.875 pi d Le   (basic dimensions)", STRIP),
             ("F_strip = tau_u * As;  F_break = Sut * At", AT_METRIC),
             "Le_req = max(F_break / (tau_bolt * 0.75 pi D1), F_break / (tau_nut * 0.875 pi d))"],
    assumptions=["basic profile dimensions (no tolerances): real stripping areas are smaller, so the strip loads "
                 "are upper bounds", "load shared uniformly by all engaged threads",
                 "no nut dilation or thread bending", "full-depth threads over the whole engagement length"],
    citations=[STRIP, PROFILE, AT_METRIC],
    confidence="medium",
    accuracy="upper-bound strip loads; tolerance-based FED-STD-H28/2B areas are smaller - keep a margin",
    tags=["thread stripping", "engagement length", "tapped hole", "nut", "shear area", "bolt strength",
          "thread strength", "strip"],
    golden=[
        Golden({"thread": "M10", "engagement_length": "10 mm", "bolt_tensile_strength": "800 MPa",
                "bolt_shear_strength": "500 MPa", "nut_shear_strength": "200 MPa"},
               {"as_external": 197.360, "as_internal": 274.889, "f_strip_external": 98679.8,
                "f_strip_internal": 54977.9, "f_bolt_break": 46391.7, "weakest": "bolt_tensile",
                "le_required": 8.43825}, rel_tol=2e-5,
               source="hand: D1 = 10 - 1.082532*1.5 = 8.376202; As_ext = 0.75*pi*8.376202*10 = 197.360 mm^2; "
                      "As_int = 0.875*pi*10*10 = 274.889 mm^2; F_ext = 500*197.360 = 98679.8 N; F_int = "
                      "200*274.889 = 54977.9 N; At = (pi/4)*(10 - 0.938194*1.5)^2 = 57.9896; F_break = 800*57.9896 "
                      "= 46391.7 N; Le_req = 46391.7/(200*0.875*pi*10) = 8.43825 mm", kind="hand"),
        Golden({"thread": "M6", "engagement_length": "4 mm", "bolt_tensile_strength": "1040 MPa",
                "bolt_shear_strength": "620 MPa", "nut_shear_strength": "150 MPa"},
               {"f_strip_internal": 9896.02, "f_bolt_break": 20928.3, "weakest": "internal_strip",
                "le_required": 8.45929}, rel_tol=2e-5,
               source="hand: As_int = 0.875*pi*6*4 = 65.9734 mm^2; F_int = 150*65.9734 = 9896.02 N; At = "
                      "(pi/4)*(6 - 0.938194)^2 = 20.1234 mm^2; F_break = 1040*20.1234 = 20928.3 N; Le_req = "
                      "20928.3/(150*0.875*pi*6) = 8.45929 mm", kind="hand"),
        Golden({"thread": "M6", "engagement_length": "0 mm", "bolt_tensile_strength": "800 MPa",
                "bolt_shear_strength": "500 MPa", "nut_shear_strength": "200 MPa"}, raises="RangeError",
               source="zero engagement is refused", kind="hand"),
    ],
)
def thread_stripping_strength(thread, engagement_length, bolt_tensile_strength, bolt_shear_strength,
                              nut_shear_strength):
    t = parse_thread(thread)
    d, p = t["d"], t["p"]
    g = basic_profile(d, p)
    at = g["at"] if t["system"] == "metric" else math.pi / 4 * (d - 0.9742785 * p) ** 2
    k_ext = 0.75 * math.pi * g["d1"]          # area per mm of engagement
    k_int = 0.875 * math.pi * d
    as_ext, as_int = k_ext * engagement_length, k_int * engagement_length
    f_ext, f_int = bolt_shear_strength * as_ext, nut_shear_strength * as_int
    f_break = bolt_tensile_strength * at
    modes = {"bolt_tensile": f_break, "external_strip": f_ext, "internal_strip": f_int}
    weakest = min(modes, key=modes.get)
    le_req = max(f_break / (bolt_shear_strength * k_ext), f_break / (nut_shear_strength * k_int))
    out = {"as_external": as_ext, "as_internal": as_int, "f_strip_external": f_ext, "f_strip_internal": f_int,
           "f_bolt_break": f_break, "weakest": weakest, "le_required": le_req, "le_over_d": engagement_length / d}
    if weakest != "bolt_tensile":
        out["_warnings"] = [f"the thread strips ({weakest}) before the screw breaks; lengthen the engagement to "
                            f">= {le_req:.3g} mm or use a stronger internal thread / insert"]
    return out


@calculator(
    id="tapped_hole_min_engagement",
    title="Minimum thread engagement in a tapped hole (rule of thumb: 1d steel, 2d aluminium)",
    description="Rule-of-thumb minimum length of engagement for a screw in a tapped hole, as a multiple of the "
                "nominal diameter, by the tapped material (table machine_elements.thread_engagement_guidelines).",
    inputs=[THREAD_IN,
            Input("material", description="tapped-part material", table="machine_elements.thread_engagement_guidelines")],
    outputs=[Output("le_min", "mm", "minimum engagement length"),
             Output("factor", "1", "engagement length / nominal diameter")],
    formula=["Le_min = factor(material) * d"],
    assumptions=["full-depth tapped thread", "screw strength class matched to the material (rule of thumb)"],
    citations=[cite("Nord-Lock Group, The experts: thread engagement in a tapped hole (2015)",
                    "recommended engagement by material",
                    url="https://www.nord-lock.com/insights/bolting-tips/2015/the-experts-thread-engagement-in-a-"
                        "tapped-hole/")],
    confidence="low",
    tags=["thread engagement", "tapped hole", "aluminium", "cast iron", "how deep", "screw depth", "rule of thumb"],
    golden=[
        Golden({"thread": "M6", "material": "aluminium"}, {"le_min": 12.0, "factor": 2.0},
               source="hand: Nord-Lock rule 2 x d for aluminium -> 2*6 = 12 mm", kind="hand"),
        Golden({"thread": "M8", "material": "steel"}, {"le_min": 8.0},
               source="hand: Nord-Lock rule 1 x d for steel -> 1*8 = 8 mm", kind="hand"),
        Golden({"thread": "1/4-20", "material": "cast_iron"}, {"le_min": 9.525},
               source="hand: 1.5 x d for cast iron -> 1.5*6.35 = 9.525 mm", kind="hand"),
    ],
)
def tapped_hole_min_engagement(thread, material):
    t = parse_thread(thread)
    f = get_table("machine_elements.thread_engagement_guidelines").value("factor", {"material": material})
    return {"le_min": f * t["d"], "factor": f}
