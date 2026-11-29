"""Bolted joints (Shigley 10e Ch. 8): torque-preload, property classes, bolt and member stiffness, external
tension loading, fatigue (Goodman) and eccentrically loaded bolt groups in shear."""
from __future__ import annotations

import math

from engcalc.core import (Constraint, Golden, Input, InputError, Output, RangeError, calculator, cite, convert,
                          get_table)

from ._common import ISO898, basic_profile, lookup_row, parse_thread, shig, thread_at_mm2

THREAD_IN = Input("thread", "text", "thread designation, e.g. 'M10', 'M12x1.25', '1/2-13'", example="M10")

TORQUE_SHORT = shig("Sec. 8-8 (Relating Bolt Torque to Bolt Tension), Eq. 8-27: T = K Fi d; Table 8-15")
TORQUE_LONG = shig("Sec. 8-8: torque coefficient K = (dm/2d)(tan(lambda) + f sec(alpha))/(1 - f tan(lambda) "
                   "sec(alpha)) + 0.625 fc (collar mean diameter 1.25 d)")
PRELOAD = shig("Sec. 8-9, Eq. 8-31: Fi = 0.75 Fp (reused) or 0.90 Fp (permanent), Fp = At Sp")
BOLT_K = shig("Sec. 8-4, Eq. 8-17 and Table 8-7: kb = Ad At E / (Ad lt + At ld); thread length Eqs. 8-13/8-14")
MEMBER_K = shig("Sec. 8-5, Eq. 8-20 (frustum stiffness), Eq. 8-22 (two equal frusta, 30 deg)")
WILEMAN = shig("Sec. 8-5, Eq. 8-23 and Table 8-8 (Wileman et al. exponential fit)")
JOINT = shig("Secs. 8-7 and 8-9: C = kb/(kb + km), Fb = C P + Fi, Fm = (1 - C) P - Fi; Eqs. 8-28, 8-29, 8-30")
FATIGUE = shig("Sec. 8-11 (Fatigue Loading of Tension Joints): sigma_a, sigma_m, sigma_i; Goodman factor of safety "
               "nf = Se (Sut - sigma_i) / (Sut sigma_a + Se (sigma_m - sigma_i)); Table 8-17")
GROUP = shig("Sec. 8-12 (Bolted and Riveted Joints Loaded in Shear): primary shear F' = V/n, secondary shear "
             "F'' = M r_n / sum(r^2)")

METRIC_CLASSES = ["4.6", "4.8", "5.6", "5.8", "6.8", "8.8", "9.8", "10.9", "12.9"]
SAE_GRADES = ["SAE 1", "SAE 2", "SAE 4", "SAE 5", "SAE 7", "SAE 8"]
CLASS_CHOICES = {**{c: f"ISO 898-1 property class {c}" for c in METRIC_CLASSES},
                 **{g: f"SAE J429 {g.replace('SAE ', 'grade ')}" for g in SAE_GRADES}}


# size ranges of Shigley Table 8-17 (fully corrected endurance strengths), nominal diameter in mm
SE_SIZE_RANGE_MM = {"8.8": (16.0, 36.0), "9.8": (1.6, 16.0), "10.9": (5.0, 36.0), "12.9": (1.6, 36.0),
                    "SAE 5": (6.35, 38.1), "SAE 7": (6.35, 38.1), "SAE 8": (6.35, 38.1)}


def strength_row(property_class: str, d_mm: float) -> dict:
    """Sp, Sut, Sy, Se (MPa; Se may be None) of a property class / SAE grade at nominal diameter d (mm)."""
    if property_class.startswith("SAE"):
        g = property_class.split()[1]
        d_in = d_mm / 25.4
        tbl = get_table("machine_elements.sae_j429_grades")
        cands = [r for r in tbl.rows if r["grade"] == g or r["grade"].startswith(g + "_")]
        for r in cands:
            if r["d_min"] - 1e-9 <= d_in <= r["d_max"] + 1e-9:
                v = lookup_row("machine_elements.sae_j429_grades", {"grade": r["grade"]}, ["sp", "sut", "sy"])
                se = r["se"]
                return {"sp": convert(v["sp"], "ksi", "MPa"), "sut": convert(v["sut"], "ksi", "MPa"),
                        "sy": convert(v["sy"], "ksi", "MPa"),
                        "se": None if se is None else convert(se, "ksi", "MPa"), "row": f"SAE grade {r['grade']}"}
        lo = min(r["d_min"] for r in cands)
        hi = max(r["d_max"] for r in cands)
        raise RangeError(f"{property_class} is tabulated for {lo:g} .. {hi:g} in, not {d_in:.4g} in",
                         fix="use a size within the grade's range (Shigley Table 8-9)", field="property_class")
    key = property_class
    if property_class == "8.8":
        key = "8.8_le_m16" if d_mm <= 16 else "8.8_gt_m16"
    tbl = get_table("machine_elements.iso898_property_classes")
    r = next(r for r in tbl.rows if r["property_class"] == key)
    if not (r["d_min"] - 1e-9 <= d_mm <= r["d_max"] + 1e-9) and property_class != "8.8":
        raise RangeError(f"class {property_class} applies to d = {r['d_min']:g} .. {r['d_max']:g} mm, not "
                         f"{d_mm:g} mm (ISO 898-1 scope)", fix="choose another class or size", field="property_class")
    if property_class == "8.8" and not (1.6 <= d_mm <= 39):
        raise RangeError(f"class 8.8 applies to d = 1.6 .. 39 mm, not {d_mm:g} mm", field="property_class")
    v = lookup_row("machine_elements.iso898_property_classes", {"property_class": key}, ["sp", "sut", "sy"])
    return {**v, "se": r["se"], "row": f"ISO 898-1 class {key}"}


# ================================================================================================
@calculator(
    id="bolt_torque_preload",
    title="Bolt tightening torque <-> preload (T = K Fi d), with torque-factor table",
    description="Short-form torque-tension relation for threaded fasteners: give the preload to get the "
                "tightening torque, or the torque to get the preload. K comes from a number or from the bolt "
                "condition (zinc plated 0.20, lubricated 0.18, black 0.30 ... Shigley Table 8-15).",
    inputs=[THREAD_IN,
            Input("torque_coefficient", "1", "torque coefficient K (give this OR condition)", optional=True,
                  gt=0.03, max=0.5, range_note="published K values are 0.09-0.30"),
            Input("condition", description="bolt condition (give this OR torque_coefficient)", optional=True,
                  table="machine_elements.torque_factors"),
            Input("preload", "N", "bolt preload Fi (give this OR torque)", optional=True, gt=0),
            Input("torque", "N*m", "tightening torque T (give this OR preload)", optional=True, gt=0)],
    outputs=[Output("torque", "N*m", "tightening torque"),
             Output("preload", "N", "bolt preload (clamp force)"),
             Output("k", "1", "torque coefficient used"),
             Output("preload_stress", "MPa", "preload stress Fi / At")],
    formula=[("T = K * Fi * d   (d = nominal diameter)", TORQUE_SHORT)],
    constraints=[Constraint.exactly(1, ["torque_coefficient", "condition"]),
                 Constraint.exactly(1, ["preload", "torque"])],
    assumptions=["K lumps thread and under-head friction; real preload scatters widely for the same torque",
                 "standard hex / socket head bearing face"],
    citations=[TORQUE_SHORT],
    confidence="medium",
    accuracy="torque control gives the preload only approximately (friction scatter)",
    tags=["bolt torque", "tightening torque", "preload", "clamp force", "torque spec", "k factor",
          "nut factor", "screw torque", "torque wrench"],
    golden=[
        Golden({"thread": "M10", "torque_coefficient": 0.2, "preload": "25 kN"},
               {"torque": 50.0, "preload_stress": 431.112}, rel_tol=2e-6,
               source="hand: T = 0.2*25000*0.010 = 50 N*m; At = 57.9896 mm^2 -> 25000/57.9896 = 431.112 MPa",
               kind="hand"),
        Golden({"thread": "1/2-13", "condition": "zinc_plated", "torque": "900 lbf*in"},
               {"preload": "9000 lbf", "k": 0.2}, rel_tol=1e-9,
               source="hand: K = 0.20 (Shigley Table 8-15, zinc plated); Fi = 900/(0.2*0.5) = 9000 lbf",
               kind="hand"),
        Golden({"thread": "M8", "condition": "lubricated", "preload": "15 kN"}, {"torque": 21.6, "k": 0.18},
               rel_tol=1e-9, source="hand: K = 0.18 (Table 8-15, lubricated); T = 0.18*15000*0.008 = 21.6 N*m",
               kind="hand"),
        Golden({"thread": "M10", "torque_coefficient": 0.2, "preload": "25 kN", "torque": "50 N*m"},
               raises="InputError", source="preload and torque both given", kind="hand"),
    ],
)
def bolt_torque_preload(thread, torque_coefficient, condition, preload, torque):
    t = parse_thread(thread)
    k = torque_coefficient if torque_coefficient is not None else \
        get_table("machine_elements.torque_factors").value("k", {"condition": condition})
    d_m = t["d"] / 1000.0
    if preload is None:
        preload = torque / (k * d_m)
    else:
        torque = k * preload * d_m
    return {"torque": torque, "preload": preload, "k": k, "preload_stress": preload / thread_at_mm2(t)}


@calculator(
    id="bolt_torque_coefficient",
    title="Bolt torque coefficient K from thread and under-head friction (thread mechanics)",
    description="Torque coefficient K of a bolt from the screw-thread torque equation: lead angle, thread "
                "friction f (60 deg thread, sec 30 deg) and collar / under-head friction fc; then the torque "
                "for a given preload, split into thread and collar parts.",
    inputs=[THREAD_IN,
            Input("thread_friction", "1", "coefficient of friction in the threads f", gt=0, max=0.6),
            Input("collar_friction", "1", "coefficient of friction under the head / nut fc", min=0, max=0.6),
            Input("preload", "N", "bolt preload Fi", gt=0),
            Input("collar_diameter", "mm", "mean bearing (collar) diameter; default 1.25 d (hex washer face "
                  "1.5 d, Shigley Sec. 8-8)", optional=True, gt=0)],
    outputs=[Output("k", "1", "torque coefficient K"),
             Output("torque", "N*m", "tightening torque T = K Fi d"),
             Output("torque_thread", "N*m", "part of the torque spent in the threads"),
             Output("torque_collar", "N*m", "part of the torque spent under the head / nut"),
             Output("lead_angle", "deg", "thread lead angle lambda"),
             Output("dm", "mm", "mean (pitch) diameter used")],
    formula=[("tan(lambda) = l / (pi dm),  l = P (single start),  dm = d2 = d - 0.649519 P", TORQUE_LONG),
             ("K = (dm/(2d)) (tan(lambda) + f sec 30deg) / (1 - f tan(lambda) sec 30deg) + fc dc / (2 d)",
              TORQUE_LONG),
             "T = K Fi d"],
    assumptions=["single-start 60 deg thread", "uniform friction coefficients", "dm taken as the pitch diameter",
                 "dc = 1.25 d unless given (washer face = 1.5 d)"],
    citations=[TORQUE_LONG, TORQUE_SHORT],
    confidence="high",
    tags=["torque coefficient", "nut factor", "k factor", "thread friction", "bolt torque", "preload"],
    golden=[
        Golden({"thread": "M10", "thread_friction": 0.15, "collar_friction": 0.15, "preload": "25 kN"},
               {"k": 0.20}, rel_tol=0.03,
               source="Shigley 10e Sec. 8-8: with f = fc = 0.15, K is about 0.20 regardless of size or pitch",
               kind="published"),
        Golden({"thread": "M10", "thread_friction": 0.15, "collar_friction": 0.15, "preload": "25 kN"},
               {"k": 0.196732, "torque": 49.1830, "torque_collar": 23.4375, "lead_angle": 3.02815},
               rel_tol=2e-5,
               source="hand: dm = 10 - 0.649519*1.5 = 9.025722; tan(l) = 1.5/(pi*9.025722) = 0.0529005; "
                      "K = (9.025722/20)*(0.0529005 + 0.15*1.154701)/(1 - 0.15*0.0529005*1.154701) + 0.625*0.15 = "
                      "0.196732; T = 0.196732*25000*0.01 = 49.183 N*m; collar 0.09375*250 = 23.4375 N*m",
               kind="hand"),
        Golden({"thread": "M12", "thread_friction": 0.10, "collar_friction": 0.12, "preload": "30 kN",
                "collar_diameter": "18 mm"}, {"k": 0.165926, "torque": 59.7333}, rel_tol=2e-5,
               source="hand: dm = 12 - 0.649519*1.75 = 10.863342; tan(l) = 1.75/(pi*10.863342) = 0.051277; thread "
                      "term = (10.863342/24)*(0.051277 + 0.115470)/(1 - 0.10*0.051277*1.154701) = 0.075926; collar "
                      "= 0.12*18/24 = 0.09; K = 0.165926; T = 0.165926*30000*0.012 = 59.733 N*m", kind="hand"),
    ],
)
def bolt_torque_coefficient(thread, thread_friction, collar_friction, preload, collar_diameter):
    t = parse_thread(thread)
    d, p = t["d"], t["p"]
    dm = basic_profile(d, p)["d2"]
    tl = p / (math.pi * dm)
    sec = 1.0 / math.cos(math.radians(30.0))
    k_thread = (dm / (2 * d)) * (tl + thread_friction * sec) / (1 - thread_friction * tl * sec)
    dc = collar_diameter if collar_diameter is not None else 1.25 * d
    k_collar = collar_friction * dc / (2 * d)
    k = k_thread + k_collar
    fd = preload * d / 1000.0
    return {"k": k, "torque": k * fd, "torque_thread": k_thread * fd, "torque_collar": k_collar * fd,
            "lead_angle": math.degrees(math.atan(tl)), "dm": dm}


@calculator(
    id="bolt_preload_from_class",
    title="Recommended bolt preload and tightening torque from property class (8.8, 10.9, SAE 5...)",
    description="Proof load Fp = At Sp, recommended preload Fi = 0.75 Fp for reusable or 0.90 Fp for permanent "
                "connections, and the tightening torque T = K Fi d for a metric property class (ISO 898-1) or "
                "an SAE J429 grade.",
    inputs=[THREAD_IN,
            Input("property_class", description="bolt property class / grade", choices=CLASS_CHOICES),
            Input("connection", description="reusable (Fi = 0.75 Fp) or permanent (Fi = 0.90 Fp)",
                  choices={"reusable": "non-permanent joint, fastener reused: Fi = 0.75 Fp",
                           "permanent": "permanent connection: Fi = 0.90 Fp"}),
            Input("torque_coefficient", "1", "torque coefficient K", default=0.2,
                  default_note="Shigley 10e Sec. 8-8: K = 0.20 when the bolt condition is not stated",
                  gt=0.03, max=0.5)],
    outputs=[Output("at", "mm^2", "tensile-stress area At"),
             Output("proof_strength", "MPa", "minimum proof strength Sp"),
             Output("tensile_strength", "MPa", "minimum tensile strength Sut"),
             Output("yield_strength", "MPa", "minimum yield strength Sy"),
             Output("proof_load", "N", "proof load Fp = At Sp"),
             Output("preload", "N", "recommended preload Fi"),
             Output("torque", "N*m", "tightening torque T = K Fi d"),
             Output("strength_row", "text", "table row used")],
    formula=[("Fp = At * Sp", PRELOAD), ("Fi = 0.75 Fp (reusable) or 0.90 Fp (permanent)", PRELOAD),
             ("T = K Fi d", TORQUE_SHORT)],
    assumptions=["minimum (not typical) material strengths", "torque-controlled tightening with the given K",
                 "At from the basic thread profile"],
    citations=[PRELOAD, TORQUE_SHORT, cite(ISO898, "Table 3 (property classes)"),
               shig("Tables 8-9 and 8-11 (SAE and metric bolt strengths)")],
    confidence="high",
    tags=["bolt preload", "proof load", "torque", "8.8", "10.9", "12.9", "grade 5", "grade 8", "property class",
          "bolt torque chart", "clamp force", "tightening"],
    golden=[
        Golden({"thread": "M10", "property_class": "8.8", "connection": "reusable"}, {"proof_load": 33700.0},
               rel_tol=2e-3, source="ISO 898-1:2013 Table 5: proof load M10 class 8.8 = 33 700 N (At 58.0, Sp 580)",
               kind="standard"),
        Golden({"thread": "M10", "property_class": "8.8", "connection": "reusable"},
               {"preload": 25225.5, "torque": 50.4509, "proof_strength": 580.0}, rel_tol=2e-6,
               source="hand: At = 57.9896 mm^2; Fp = 580*57.9896 = 33634.0 N; Fi = 0.75*33634.0 = 25225.5 N; "
                      "T = 0.2*25225.5*0.010 = 50.451 N*m", kind="hand"),
        Golden({"thread": "M10", "property_class": "10.9", "connection": "reusable"}, {"proof_load": 48100.0},
               rel_tol=2e-3, source="ISO 898-1:2013 Table 5: proof load M10 class 10.9 = 48 100 N", kind="standard"),
        Golden({"thread": "1/2-13", "property_class": "SAE 5", "connection": "permanent"},
               {"proof_load": "12.0615 kip", "preload": "10.8553 kip", "torque": "1085.53 lbf*in"}, rel_tol=2e-5,
               source="hand: At = (pi/4)(0.5 - 0.9743/13)^2 = 0.141900 in^2; Sp = 85 kpsi (Shigley Table 8-9); "
                      "Fp = 85*0.141900 = 12.0615 kip; Fi = 0.9*12.0615 = 10.8553 kip; T = 0.2*10855.3*0.5 = "
                      "1085.53 lbf*in", kind="hand"),
        Golden({"thread": "M20", "property_class": "9.8", "connection": "reusable"}, raises="RangeError",
               source="class 9.8 is defined only up to M16", kind="hand"),
    ],
)
def bolt_preload_from_class(thread, property_class, connection, torque_coefficient):
    t = parse_thread(thread)
    if property_class.startswith("SAE") != (t["system"] == "unified"):
        warn = ["metric property class on an inch thread (or SAE grade on a metric thread): check the pairing"]
    else:
        warn = []
    s = strength_row(property_class, t["d"])
    at = thread_at_mm2(t)
    fp = at * s["sp"]
    fi = (0.75 if connection == "reusable" else 0.90) * fp
    out = {"at": at, "proof_strength": s["sp"], "tensile_strength": s["sut"], "yield_strength": s["sy"],
           "proof_load": fp, "preload": fi, "torque": torque_coefficient * fi * t["d"] / 1000.0,
           "strength_row": s["row"]}
    if warn:
        out["_warnings"] = warn
    return out


@calculator(
    id="bolt_material_strength",
    title="Bolt property class strengths: proof, tensile, yield (ISO 898-1 8.8/10.9/12.9, SAE J429)",
    description="Minimum proof strength, tensile strength and yield strength of a bolt property class (ISO "
                "898-1) or SAE grade at a given nominal diameter (class 8.8 changes at M16; SAE 2 and 5 change "
                "with size).",
    inputs=[Input("property_class", description="property class / grade", choices=CLASS_CHOICES),
            Input("nominal_diameter", "mm", "nominal bolt diameter (e.g. '10 mm' or '0.5 in')", gt=0, max="100 mm")],
    outputs=[Output("proof_strength", "MPa", "minimum proof strength Sp"),
             Output("tensile_strength", "MPa", "minimum tensile strength Sut"),
             Output("yield_strength", "MPa", "minimum yield strength Sy"),
             Output("strength_row", "text", "table row used")],
    formula=["Sp, Sut, Sy = table(property class, size range)"],
    assumptions=["minimum specified values (not typical)", "carbon / alloy steel fasteners at room temperature"],
    citations=[cite(ISO898, "Table 3"), shig("Tables 8-9 and 8-11")],
    confidence="high",
    tags=["bolt strength", "proof strength", "property class", "8.8", "10.9", "12.9", "grade 8", "grade 5",
          "yield strength", "tensile strength", "iso 898"],
    golden=[
        Golden({"property_class": "8.8", "nominal_diameter": "20 mm"},
               {"proof_strength": 600.0, "tensile_strength": 830.0, "yield_strength": 660.0},
               source="Shigley 10e Table 8-11: class 8.8, M16-M36: Sp = 600, Sut = 830, Sy = 660 MPa", kind="published"),
        Golden({"property_class": "10.9", "nominal_diameter": "12 mm"},
               {"proof_strength": 830.0, "tensile_strength": 1040.0, "yield_strength": 940.0},
               source="Shigley 10e Table 8-11: class 10.9: Sp = 830, Sut = 1040, Sy = 940 MPa", kind="published"),
        Golden({"property_class": "SAE 5", "nominal_diameter": "0.5 in"},
               {"proof_strength": "85 ksi", "tensile_strength": "120 ksi", "yield_strength": "92 ksi"}, rel_tol=1e-9,
               source="Shigley 10e Table 8-9: SAE grade 5, 1/4-1 in: Sp = 85, Sut = 120, Sy = 92 kpsi", kind="published"),
        Golden({"property_class": "SAE 8", "nominal_diameter": "2 in"}, raises="RangeError",
               source="SAE grades are tabulated only to 1 1/2 in", kind="hand"),
    ],
)
def bolt_material_strength(property_class, nominal_diameter):
    s = strength_row(property_class, nominal_diameter)
    return {"proof_strength": s["sp"], "tensile_strength": s["sut"], "yield_strength": s["sy"],
            "strength_row": s["row"]}


@calculator(
    id="bolt_stiffness",
    title="Bolt axial stiffness kb from shank and threaded lengths in the grip",
    description="Axial stiffness of a bolt (or cap screw) in a joint: unthreaded and threaded lengths in the "
                "grip from the standard thread length (Shigley Eqs. 8-13/8-14) unless given, then kb as two "
                "springs in series.",
    inputs=[THREAD_IN,
            Input("bolt_length", "mm", "bolt length L (under the head)", gt=0),
            Input("grip", "mm", "grip length l (clamped thickness; for a cap screw in a tapped hole use the "
                  "effective grip of Shigley Table 8-7)", gt=0),
            Input("youngs_modulus", "MPa", "Young's modulus of the bolt", default="207 GPa",
                  default_note="carbon steel E = 207 GPa (Shigley 10e Table A-5)", gt=0, max="450 GPa"),
            Input("thread_length", "mm", "threaded length LT; default from Shigley Eq. 8-14 (metric) / 8-13 (inch)",
                  optional=True, gt=0)],
    outputs=[Output("kb", "N/mm", "bolt axial stiffness"),
             Output("thread_length_used", "mm", "threaded length LT used"),
             Output("ld", "mm", "unthreaded (shank) length in the grip"),
             Output("lt", "mm", "threaded length in the grip"),
             Output("ad", "mm^2", "major-diameter area Ad = pi d^2/4"),
             Output("at", "mm^2", "tensile-stress area At")],
    formula=[("LT = 2d + 6 (L <= 125), 2d + 12 (125 < L <= 200), 2d + 25 (L > 200) mm; inch: 2d + 1/4 (L <= 6 in), "
              "2d + 1/2 in", BOLT_K),
             ("ld = L - LT (>= 0);  lt = l - ld", BOLT_K),
             ("kb = Ad At E / (Ad lt + At ld)", BOLT_K)],
    assumptions=["linear elastic bolt", "head and nut deformation neglected", "threaded section stiffness based "
                 "on At"],
    citations=[BOLT_K],
    confidence="high",
    tags=["bolt stiffness", "kb", "spring rate", "bolted joint", "grip", "thread length"],
    golden=[
        Golden({"thread": "M12", "bolt_length": "60 mm", "grip": "40 mm"},
               {"kb": 539162.0, "thread_length_used": 30.0, "ld": 30.0, "lt": 10.0}, rel_tol=2e-6,
               source="hand: LT = 2*12 + 6 = 30 mm; ld = 60 - 30 = 30; lt = 40 - 30 = 10; Ad = 113.0973, At = 84.2665 "
                      "mm^2; kb = 113.0973*84.2665*207000/(113.0973*10 + 84.2665*30) = 539162 N/mm", kind="hand"),
        Golden({"thread": "M8", "bolt_length": "20 mm", "grip": "12 mm"}, {"kb": 631497.0, "ld": 0.0, "lt": 12.0},
               rel_tol=2e-6, source="hand: LT = 2*8 + 6 = 22 > L -> fully threaded, ld = 0, lt = 12; kb = At E/lt = "
                                    "36.60854*207000/12 = 631497 N/mm", kind="hand"),
        Golden({"thread": "3/8-16", "bolt_length": "2 in", "grip": "1.5 in", "youngs_modulus": "30000 ksi"},
               {"kb": "1.93466e6 lbf/in"}, rel_tol=2e-5,
               source="hand: LT = 2*0.375 + 0.25 = 1.0 in; ld = 1.0, lt = 0.5 in; Ad = 0.110447, At = 0.077490 in^2; "
                      "kb = 0.110447*0.077490*30e6/(0.110447*0.5 + 0.077490*1.0) = 1.93466e6 lbf/in", kind="hand"),
        Golden({"thread": "M12", "bolt_length": "60 mm", "grip": "25 mm"}, raises="RangeError",
               source="shank (30 mm) longer than the grip: the nut cannot clamp", kind="hand"),
    ],
)
def bolt_stiffness(thread, bolt_length, grip, youngs_modulus, thread_length):
    t = parse_thread(thread)
    d = t["d"]
    if thread_length is None:
        if t["system"] == "metric":
            lt_std = 2 * d + (6 if bolt_length <= 125 else 12 if bolt_length <= 200 else 25)
        else:
            lt_std = 2 * d + (6.35 if bolt_length <= 152.4 else 12.7)
    else:
        lt_std = thread_length
    if grip > bolt_length:
        raise RangeError(f"grip {grip:g} mm is longer than the bolt {bolt_length:g} mm", field="grip",
                         fix="the bolt must be longer than the grip (plus the nut height)")
    ld = max(0.0, bolt_length - lt_std)
    if ld >= grip:
        raise RangeError(f"the unthreaded shank ({ld:g} mm) is not shorter than the grip ({grip:g} mm): the nut "
                         "would run onto the shank", field="bolt_length",
                         fix="use a shorter bolt or a longer thread length, or a fully threaded screw")
    lt = grip - ld
    ad = math.pi / 4 * d * d
    at = thread_at_mm2(t)
    kb = ad * at * youngs_modulus / (ad * lt + at * ld)
    return {"kb": kb, "thread_length_used": lt_std, "ld": ld, "lt": lt, "ad": ad, "at": at}


def _frustum(e: float, d: float, dsmall: float, t: float, tan_a: float) -> float:
    num = (2 * t * tan_a + dsmall - d) * (dsmall + d)
    den = (2 * t * tan_a + dsmall + d) * (dsmall - d)
    return math.pi * e * d * tan_a / math.log(num / den)


@calculator(
    id="member_stiffness_frusta",
    title="Bolted-joint member stiffness km by pressure frusta (layers of different materials)",
    description="Member (clamped parts) stiffness of a bolted joint by the conical-frustum method: two cones "
                "from the washer faces meet at mid-grip; each layer piece is a frustum spring and all act in "
                "series. Works for any stack of layers (steel plate on aluminium, gasket-free).",
    inputs=[Input("bolt_diameter", "mm", "nominal bolt diameter d (hole assumed = d)", gt=0),
            Input("layer_thickness", "mm", "thickness of each clamped layer, head side first", many=True,
                  min_items=1, max_items=20, gt=0),
            Input("layer_modulus", "MPa", "Young's modulus of each layer (same order)", many=True, min_items=1,
                  max_items=20, gt=0, max="450 GPa"),
            Input("washer_diameter", "mm", "washer-face diameter at both ends; default 1.5 d (Shigley)",
                  optional=True, gt=0),
            Input("cone_half_angle", "deg", "frustum half-apex angle", default="30 deg",
                  default_note="Shigley 10e Sec. 8-5 recommends 30 deg", min="20 deg", max="45 deg")],
    outputs=[Output("km", "N/mm", "member stiffness"),
             Output("grip", "mm", "total grip l = sum of layer thicknesses"),
             Output("frustum_stiffness", "N/mm", "stiffness of each frustum piece (head side to nut side)",
                    many=True)],
    formula=[("k_i = pi E d tan(a) / ln[ (2 t tan(a) + D - d)(D + d) / ((2 t tan(a) + D + d)(D - d)) ]", MEMBER_K),
             "D = washer diameter + 2 z tan(a) at the piece's end nearer its washer face",
             "1/km = sum(1/k_i)"],
    constraints=[Constraint("len(layer_thickness) == len(layer_modulus)",
                            lambda v: len(v["layer_thickness"]) == len(v["layer_modulus"]),
                            fix="give one modulus per layer")],
    assumptions=["pressure cones of half-angle a from both washer faces", "hole diameter = bolt diameter",
                 "linear elastic members, no gasket", "symmetrical washer faces"],
    citations=[MEMBER_K],
    confidence="high",
    accuracy="frustum model; Shigley notes FE results within a few percent for 30 deg",
    tags=["member stiffness", "km", "bolted joint", "frustum", "joint stiffness", "clamped parts"],
    golden=[
        Golden({"bolt_diameter": "12 mm", "layer_thickness": ["15 mm", "15 mm"],
                "layer_modulus": ["207 GPa", "207 GPa"]}, {"km": 2498097.0, "grip": 30.0}, rel_tol=1e-4,
               source="hand, Shigley Eq. 8-22: km = 0.5774*pi*207000*12/(2*ln(5*(0.5774*30 + 6)/(0.5774*30 + 30))) "
                      "= 2.498097e6 N/mm (0.5774 vs tan 30 deg -> 5e-5 difference)", kind="hand"),
        Golden({"bolt_diameter": "10 mm", "layer_thickness": ["10 mm", "20 mm"],
                "layer_modulus": ["207 GPa", "71 GPa"], "washer_diameter": "15 mm"},
               {"km": 918188.0, "frustum_stiffness": [4595304.0, 8437480.0, 1328075.0]}, rel_tol=2e-6,
               source="hand (Shigley Example 8-2 method): mid-grip 15 mm; steel 0-10 mm: D = 15, t = 10 -> k1 = "
                      "4.595304e6; aluminium 10-15 mm: D = 15 + 2*10*tan30 = 26.54701, t = 5 -> k2 = 8.437480e6; "
                      "aluminium from the nut side: D = 15, t = 15 -> k3 = 1.328075e6; km = 1/(1/k1+1/k2+1/k3) = "
                      "918188 N/mm", kind="hand"),
        Golden({"bolt_diameter": "10 mm", "layer_thickness": ["10 mm"], "layer_modulus": ["207 GPa", "71 GPa"]},
               raises="InputError", source="one modulus per layer", kind="hand"),
    ],
)
def member_stiffness_frusta(bolt_diameter, layer_thickness, layer_modulus, washer_diameter, cone_half_angle):
    d = bolt_diameter
    dw = washer_diameter if washer_diameter is not None else 1.5 * d
    if dw <= d:
        raise RangeError(f"washer diameter {dw:g} mm must exceed the bolt diameter {d:g} mm", field="washer_diameter")
    tan_a = math.tan(math.radians(cone_half_angle))
    grip = sum(layer_thickness)
    mid = grip / 2.0
    head, nut = [], []
    z0 = 0.0
    for t, e in zip(layer_thickness, layer_modulus):
        z1 = z0 + t
        a, b = z0, min(z1, mid)               # piece in the head-side cone
        if b > a:
            head.append(_frustum(e, d, dw + 2 * a * tan_a, b - a, tan_a))
        a, b = max(z0, mid), z1               # piece in the nut-side cone (measured from the nut face)
        if b > a:
            nut.append(_frustum(e, d, dw + 2 * (grip - b) * tan_a, b - a, tan_a))
        z0 = z1
    pieces = head + list(reversed(nut))
    km = 1.0 / sum(1.0 / k for k in pieces)
    return {"km": km, "grip": grip, "frustum_stiffness": pieces}


@calculator(
    id="member_stiffness_wileman",
    title="Bolted-joint member stiffness km, Wileman exponential fit (same-material members)",
    description="Member stiffness of a bolted joint whose clamped parts are all one material (steel, aluminum, "
                "copper, gray cast iron) from the finite-element fit km = E d A exp(B d / l).",
    inputs=[Input("bolt_diameter", "mm", "nominal bolt diameter d", gt=0),
            Input("grip", "mm", "grip length l", gt=0),
            Input("material", description="member material (Shigley Table 8-8)",
                  table="machine_elements.wileman_member_stiffness"),
            Input("youngs_modulus", "MPa", "Young's modulus (default: the table value; required for "
                  "general_expression)", optional=True, gt=0, max="450 GPa")],
    outputs=[Output("km", "N/mm", "member stiffness"),
             Output("a", "1", "Wileman A"), Output("b", "1", "Wileman B"),
             Output("youngs_modulus_used", "MPa", "Young's modulus used")],
    formula=[("km = E d A exp(B d / l)", WILEMAN)],
    assumptions=["all members the same material", "standard washer faces", "Wileman FE fit"],
    citations=[WILEMAN],
    confidence="high",
    tags=["member stiffness", "km", "wileman", "bolted joint", "joint stiffness"],
    golden=[
        Golden({"bolt_diameter": "12 mm", "grip": "30 mm", "material": "steel"}, {"km": 2511949.0},
               rel_tol=2e-6, source="hand: km = 206800*12*0.78715*exp(0.62873*12/30) = 2.511949e6 N/mm "
                                    "(E, A, B from Shigley Table 8-8)", kind="hand"),
        Golden({"bolt_diameter": "10 mm", "grip": "20 mm", "material": "aluminum"}, {"km": 778265.6},
               rel_tol=2e-6, source="hand: km = 71000*10*0.79670*exp(0.63816*10/20) = 778265.6 N/mm", kind="hand"),
        Golden({"bolt_diameter": "10 mm", "grip": "20 mm", "material": "general_expression"}, raises="InputError",
               source="general expression needs a Young's modulus", kind="hand"),
    ],
)
def member_stiffness_wileman(bolt_diameter, grip, material, youngs_modulus):
    tbl = get_table("machine_elements.wileman_member_stiffness")
    ab = lookup_row("machine_elements.wileman_member_stiffness", {"material": material}, ["a", "b"])
    if youngs_modulus is None:
        if material == "general_expression":
            raise InputError("the general expression needs youngs_modulus", field="youngs_modulus",
                             fix="pass youngs_modulus, e.g. '200 GPa'")
        youngs_modulus = convert(tbl.value("e", {"material": material}), "GPa", "MPa")
    km = youngs_modulus * bolt_diameter * ab["a"] * math.exp(ab["b"] * bolt_diameter / grip)
    return {"km": km, "a": ab["a"], "b": ab["b"], "youngs_modulus_used": youngs_modulus}


@calculator(
    id="bolted_joint_external_load",
    title="Preloaded bolted joint under external tension: bolt load, separation, load factors",
    description="Tension joint with preload Fi and external load P per bolt: joint constant C, bolt and member "
                "loads, the load that separates the joint, the load factor nL, the yielding (proof) factor np "
                "and the joint-separation factor n0.",
    inputs=[Input("kb", "N/mm", "bolt stiffness", gt=0), Input("km", "N/mm", "member stiffness", gt=0),
            Input("preload", "N", "preload per bolt Fi", gt=0),
            Input("external_load", "N", "external tensile load per bolt P", gt=0),
            Input("tensile_stress_area", "mm^2", "bolt tensile-stress area At", gt=0),
            Input("proof_strength", "MPa", "bolt proof strength Sp", gt=0, max=2000)],
    outputs=[Output("c", "1", "joint stiffness constant C = kb/(kb + km)"),
             Output("bolt_load", "N", "bolt tension Fb"),
             Output("member_load", "N", "member load Fm (negative = compression)"),
             Output("separation_load", "N", "external load that separates the joint P0 = Fi/(1 - C)"),
             Output("load_factor", "1", "load factor nL = (Sp At - Fi)/(C P)"),
             Output("proof_factor", "1", "yielding factor of safety np = Sp At / Fb"),
             Output("separation_factor", "1", "joint separation factor n0 = Fi / (P (1 - C))"),
             Output("separated", "bool", "true if P >= P0 (joint open; the bolt carries all of P)")],
    formula=[("C = kb / (kb + km);  Fb = C P + Fi;  Fm = (1 - C) P - Fi", JOINT),
             ("np = Sp At / (C P + Fi);  nL = (Sp At - Fi) / (C P);  n0 = Fi / (P (1 - C))", JOINT),
             "after separation (P >= Fi/(1 - C)): Fb = P, Fm = 0"],
    assumptions=["linear elastic bolt and members", "load introduced at the joint faces (Shigley model)",
                 "static loading"],
    citations=[JOINT],
    confidence="high",
    tags=["bolted joint", "joint constant", "separation", "bolt load", "load factor", "preload", "tension joint",
          "factor of safety"],
    golden=[
        Golden({"kb": "500000 N/mm", "km": "1500000 N/mm", "preload": "20000 N", "external_load": "8000 N",
                "tensile_stress_area": "58 mm^2", "proof_strength": "600 MPa"},
               {"c": 0.25, "bolt_load": 22000.0, "member_load": -14000.0, "separation_load": 26666.6667,
                "load_factor": 7.4, "proof_factor": 1.581818, "separation_factor": 3.333333, "separated": False},
               rel_tol=1e-6,
               source="hand: C = 0.5/(0.5+1.5) = 0.25; Fb = 0.25*8000 + 20000 = 22000 N; Fm = 0.75*8000 - 20000 = "
                      "-14000 N; P0 = 20000/0.75 = 26666.67 N; nL = (600*58 - 20000)/(0.25*8000) = 7.4; np = "
                      "34800/22000 = 1.581818; n0 = 20000/(8000*0.75) = 3.333333", kind="hand"),
        Golden({"kb": "500000 N/mm", "km": "1500000 N/mm", "preload": "20000 N", "external_load": "30000 N",
                "tensile_stress_area": "58 mm^2", "proof_strength": "600 MPa"},
               {"bolt_load": 30000.0, "member_load": 0.0, "separated": True, "proof_factor": 1.16,
                "separation_factor": 0.888889}, rel_tol=1e-6,
               source="hand: P = 30000 > P0 = 26666.67 -> joint open, Fb = P = 30000 N, Fm = 0; np = 34800/30000 = "
                      "1.16; n0 = 20000/(30000*0.75) = 0.888889", kind="hand"),
    ],
)
def bolted_joint_external_load(kb, km, preload, external_load, tensile_stress_area, proof_strength):
    c = kb / (kb + km)
    p0 = preload / (1 - c)
    separated = external_load >= p0
    if separated:
        fb, fm = external_load, 0.0
    else:
        fb = c * external_load + preload
        fm = (1 - c) * external_load - preload
    cap = proof_strength * tensile_stress_area
    out = {"c": c, "bolt_load": fb, "member_load": fm, "separation_load": p0,
           "load_factor": (cap - preload) / (c * external_load), "proof_factor": cap / fb,
           "separation_factor": preload / (external_load * (1 - c)), "separated": separated}
    w = []
    if separated:
        w.append("the joint separates (P >= Fi/(1 - C)): the bolt carries the whole external load")
    if preload > cap:
        w.append("preload exceeds the proof load At*Sp")
    if w:
        out["_warnings"] = w
    return out


@calculator(
    id="bolt_fatigue_goodman",
    title="Bolt fatigue factor of safety (Goodman) for a preloaded tension joint",
    description="Fatigue of a preloaded bolt under a fluctuating external load Pmin..Pmax per bolt: alternating, "
                "mean and preload stresses and the Goodman fatigue factor of safety along the preload load line. "
                "Sut and Se come from the inputs or from the property class (Shigley Table 8-17).",
    inputs=[THREAD_IN,
            Input("joint_constant", "1", "joint stiffness constant C = kb/(kb + km)", gt=0, lt=1),
            Input("preload", "N", "preload Fi", gt=0),
            Input("load_max", "N", "maximum external load per bolt Pmax", gt=0),
            Input("load_min", "N", "minimum external load per bolt Pmin", default="0 N",
                  default_note="0 = load cycles between zero and Pmax (Shigley's usual case)", min=0),
            Input("property_class", description="bolt class to take Sut and Se from (or give both strengths)",
                  optional=True, choices={c: CLASS_CHOICES[c] for c in ("8.8", "9.8", "10.9", "12.9", "SAE 5",
                                                                        "SAE 7", "SAE 8")}),
            Input("ultimate_strength", "MPa", "bolt tensile strength Sut", optional=True, gt=0, max=2500),
            Input("endurance_strength", "MPa", "fully corrected endurance strength Se of the bolt", optional=True,
                  gt=0, max=800)],
    outputs=[Output("sigma_a", "MPa", "alternating stress sigma_a = C (Pmax - Pmin)/(2 At)"),
             Output("sigma_m", "MPa", "mean stress sigma_m = C (Pmax + Pmin)/(2 At) + Fi/At"),
             Output("sigma_i", "MPa", "preload stress sigma_i = Fi / At"),
             Output("nf", "1", "Goodman fatigue factor of safety"),
             Output("sa", "MPa", "alternating strength on the load line Sa = nf sigma_a"),
             Output("ultimate_strength_used", "MPa", "Sut used"),
             Output("endurance_strength_used", "MPa", "Se used")],
    formula=[("sigma_a = C (Pmax - Pmin) / (2 At);  sigma_m = C (Pmax + Pmin) / (2 At) + Fi / At", FATIGUE),
             ("nf = Se (Sut - sigma_i) / (Sut sigma_a + Se (sigma_m - sigma_i))", FATIGUE)],
    constraints=[Constraint("load_min < load_max", lambda v: v["load_min"] < v["load_max"],
                            fix="load_min must be below load_max"),
                 Constraint("property_class OR (ultimate_strength and endurance_strength)",
                            lambda v: (v["property_class"] is not None and v["ultimate_strength"] is None and
                                       v["endurance_strength"] is None) or
                                      (v["property_class"] is None and v["ultimate_strength"] is not None and
                                       v["endurance_strength"] is not None),
                            fix="give property_class, or both ultimate_strength and endurance_strength")],
    assumptions=["rolled threads, endurance strength fully corrected (includes Kf)",
                 "Goodman criterion with the preload load line (sigma_m increases with sigma_a from sigma_i)",
                 "joint does not separate"],
    citations=[FATIGUE, shig("Table 8-17 (Fully Corrected Endurance Strengths for Bolts and Screws with Rolled "
                             "Threads)")],
    confidence="high",
    tags=["bolt fatigue", "goodman", "fatigue factor of safety", "bolted joint", "cyclic load", "endurance"],
    golden=[
        Golden({"thread": "M20", "joint_constant": 0.3, "preload": "110000 N", "load_max": "30000 N",
                "property_class": "8.8"},
               {"sigma_a": 18.38277, "sigma_m": 467.7395, "sigma_i": 449.3567, "nf": 2.785340,
                "endurance_strength_used": 129.0, "ultimate_strength_used": 830.0}, rel_tol=2e-6,
               source="hand: At = (pi/4)(20 - 0.938194*2.5)^2 = 244.7944 mm^2; sa = 0.3*30000/(2*244.7944) = "
                      "18.38277; si = 110000/244.7944 = 449.3567; sm = 467.7395; Sut = 830 (class 8.8 > M16), Se = "
                      "129 MPa (Shigley Table 8-17); nf = 129*(830 - 449.3567)/(830*18.38277 + 129*18.38277) = "
                      "2.785340", kind="hand"),
        Golden({"thread": "M12", "joint_constant": 0.25, "preload": "50000 N", "load_max": "12000 N",
                "load_min": "4000 N", "ultimate_strength": "1040 MPa", "endurance_strength": "162 MPa"},
               {"sigma_a": 11.86711, "sigma_m": 617.0895, "nf": 4.470107}, rel_tol=2e-6,
               source="hand: At = 84.26654 mm^2; sa = 0.25*8000/(2*84.26654) = 11.86711; sm = 0.25*16000/(2*84.26654) "
                      "+ 50000/84.26654 = 617.0895; si = 593.3553; nf = 162*(1040 - 593.3553)/(1040*11.86711 + "
                      "162*23.73421) = 4.470107", kind="hand"),
        Golden({"thread": "M12", "joint_constant": 0.25, "preload": "50000 N", "load_max": "12000 N",
                "property_class": "8.8"}, raises="RangeError",
               source="class 8.8 has no tabulated Se below M16 (Shigley Table 8-17)", kind="hand"),
    ],
)
def bolt_fatigue_goodman(thread, joint_constant, preload, load_max, load_min, property_class, ultimate_strength,
                         endurance_strength):
    t = parse_thread(thread)
    at = thread_at_mm2(t)
    if property_class is not None:
        s = strength_row(property_class, t["d"])
        lo, hi = SE_SIZE_RANGE_MM.get(property_class, (0.0, 1e9))
        if not (lo - 1e-6 <= t["d"] <= hi + 1e-6):
            s["se"] = None
        elif property_class == "8.8":
            s["se"] = lookup_row("machine_elements.iso898_property_classes", {"property_class": "8.8_gt_m16"},
                                 ["se"])["se"]
        if s["se"] is None:
            raise RangeError(f"{s['row']} has no tabulated endurance strength (Shigley Table 8-17) at this size",
                             fix="give ultimate_strength and endurance_strength explicitly", field="property_class")
        ultimate_strength, endurance_strength = s["sut"], s["se"]
    c = joint_constant
    sa = c * (load_max - load_min) / (2 * at)
    sm = c * (load_max + load_min) / (2 * at) + preload / at
    si = preload / at
    if si >= ultimate_strength:
        raise RangeError("preload stress exceeds the tensile strength", fix="reduce the preload", field="preload")
    nf = endurance_strength * (ultimate_strength - si) / (ultimate_strength * sa + endurance_strength * (sm - si))
    return {"sigma_a": sa, "sigma_m": sm, "sigma_i": si, "nf": nf, "sa": nf * sa,
            "ultimate_strength_used": ultimate_strength, "endurance_strength_used": endurance_strength}


@calculator(
    id="bolt_group_eccentric_shear",
    title="Eccentrically loaded bolt group in shear: force on each bolt (primary + secondary)",
    description="Shear force on every bolt of a bolt pattern loaded by an in-plane force applied away from the "
                "pattern centroid: direct (primary) shear V/n plus moment (secondary) shear M r / sum(r^2). "
                "Returns each bolt's resultant and the most loaded bolt.",
    inputs=[Input("x", "mm", "bolt x coordinates", many=True, min_items=2, max_items=100),
            Input("y", "mm", "bolt y coordinates (same order)", many=True, min_items=2, max_items=100),
            Input("force_x", "N", "applied force, x component"),
            Input("force_y", "N", "applied force, y component"),
            Input("load_x", "mm", "x coordinate of the load's line of action point"),
            Input("load_y", "mm", "y coordinate of the load's line of action point")],
    outputs=[Output("centroid_x", "mm", "x of the bolt-group centroid"),
             Output("centroid_y", "mm", "y of the bolt-group centroid"),
             Output("moment", "N*m", "moment of the load about the centroid (counterclockwise +)"),
             Output("primary_shear", "N", "direct shear per bolt |V|/n"),
             Output("bolt_forces", "N", "resultant shear force on each bolt (input order)", many=True),
             Output("max_bolt_force", "N", "largest bolt force"),
             Output("max_bolt_index", "1", "1-based index of the most loaded bolt", integer=True)],
    formula=[("centroid = mean of bolt coordinates (equal bolt areas)", GROUP),
             ("M = (xp - xc) Fy - (yp - yc) Fx;  F'_i = -F/n;  F''_i = M (y_i', -x_i') / sum(r^2)", GROUP),
             "F_i = |F'_i + F''_i|"],
    constraints=[Constraint("len(x) == len(y)", lambda v: len(v["x"]) == len(v["y"]),
                            fix="give one y per x")],
    assumptions=["rigid connected member, elastic bolts of equal area and stiffness", "bolts in shear only "
                 "(friction ignored)", "load in the plane of the bolt pattern"],
    citations=[GROUP],
    confidence="high",
    tags=["bolt group", "eccentric load", "bolt pattern", "shear", "secondary shear", "bracket", "moment"],
    golden=[
        Golden({"x": ["50 mm", "50 mm", "-50 mm", "-50 mm"], "y": ["50 mm", "-50 mm", "50 mm", "-50 mm"],
                "force_x": "0 N", "force_y": "-10 kN", "load_x": "300 mm", "load_y": "0 mm"},
               {"bolt_forces": [12500.0, 12500.0, 9013.878, 9013.878], "max_bolt_force": 12500.0,
                "moment": -3000.0, "primary_shear": 2500.0}, rel_tol=1e-6,
               source="hand: M = 0.300*(-10000) = -3000 N*m; sum r^2 = 4*5000 = 20000 mm^2; F'' = 3e6*r/20000 = "
                      "150 N/mm * r; bolt (50,50): (-7500, 2500 + 7500) -> 12500 N; bolt (-50,50): (-7500, 2500 - 7500)"
                      " -> sqrt(7500^2 + 5000^2) = 9013.878 N", kind="hand"),
        Golden({"x": ["0 mm", "100 mm"], "y": ["0 mm", "0 mm"], "force_x": "0 N", "force_y": "-6000 N",
                "load_x": "250 mm", "load_y": "0 mm"},
               {"bolt_forces": [9000.0, 15000.0], "max_bolt_index": 2}, rel_tol=1e-9,
               source="hand: centroid x = 50; M = 200*(-6000) = -1.2e6 N*mm; sum r^2 = 5000; F'' = 1.2e6*50/5000 = "
                      "12000 N; bolt 2: 3000 + 12000 = 15000 N; bolt 1: 12000 - 3000 = 9000 N", kind="hand"),
        Golden({"x": ["0 mm", "60 mm", "30 mm"], "y": ["0 mm", "0 mm", "50 mm"], "force_x": "2000 N",
                "force_y": "-5000 N", "load_x": "150 mm", "load_y": "25 mm"},
               {"bolt_forces": [4330.025, 7370.620, 6803.457], "max_bolt_index": 2, "centroid_y": 16.666667},
               rel_tol=1e-6,
               source="hand: centroid (30, 16.6667); M = 120*(-5000) - 8.3333*2000 = -616666.7 N*mm; sum r^2 = "
                      "3466.667; bolt 1 r = (-30, -16.667): F = (-666.67 - 616666.7*(-16.667)/3466.67, 1666.67 + "
                      "616666.7*(-30)/3466.67) = (2298.08, -3669.87) -> 4330.03 N; bolt 2 -> (2298.08, 7003.21) -> "
                      "7370.62 N; bolt 3 -> (-6596.15, 1666.67) -> 6803.46 N", kind="hand"),
    ],
)
def bolt_group_eccentric_shear(x, y, force_x, force_y, load_x, load_y):
    n = len(x)
    xc, yc = sum(x) / n, sum(y) / n
    m = (load_x - xc) * force_y - (load_y - yc) * force_x            # N*mm
    s = sum((xi - xc) ** 2 + (yi - yc) ** 2 for xi, yi in zip(x, y))
    if s == 0 and m != 0:
        raise RangeError("all bolts are at the centroid; the group cannot resist a moment",
                         fix="give distinct bolt coordinates")
    forces = []
    for xi, yi in zip(x, y):
        rx, ry = xi - xc, yi - yc
        fx = -force_x / n + (m * ry / s if s else 0.0)
        fy = -force_y / n - (m * rx / s if s else 0.0)
        forces.append(math.hypot(fx, fy))
    imax = max(range(n), key=lambda i: forces[i])
    return {"centroid_x": xc, "centroid_y": yc, "moment": m / 1000.0, "primary_shear": math.hypot(force_x, force_y) / n,
            "bolt_forces": forces, "max_bolt_force": forces[imax], "max_bolt_index": imax + 1}
