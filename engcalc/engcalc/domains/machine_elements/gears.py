"""Gears (Shigley 10e Ch. 13-15): spur pair geometry and contact ratio, interference, helical geometry, tooth
forces, Lewis bending, AGMA factors and stresses, allowable stresses, gear trains, planetary trains, worms."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, convert, get_table

from ._common import shig

GEOM = shig("Sec. 13-5 (Fundamentals); Sec. 13-12 (Tooth Systems), Table 13-2 (full depth: addendum 1m, dedendum "
            "1.25m); Sec. 13-6 (Contact Ratio mc = Lab / (p cos phi))")
CDIST = shig("Sec. 13-5: base circle rb = r cos(phi) fixed; operating pressure angle cos(phi') = rb / r' when the "
             "center distance changes (Example 13-1(b))")
INTERF = shig("Sec. 13-7 (Interference), Eqs. 13-10 to 13-13 (smallest pinion, largest gear, rack)")
HELIX = shig("Sec. 13-10 (Parallel Helical Gears): pn = pt cos(psi), tan(phi_n) = tan(phi_t) cos(psi), virtual "
             "teeth N' = N / cos^3(psi)")
FORCE = shig("Sec. 13-14 (spur force analysis): Wt = 60000 H / (pi d n), Wr = Wt tan(phi); Sec. 13-16 (helical): "
             "Wr = Wt tan(phi_t), Wa = Wt tan(psi), W = Wt / (cos(phi_n) cos(psi))")
LEWIS = shig("Sec. 14-1 (Lewis Bending Equation): sigma = Kv Wt / (F m Y); Table 14-2 (Y); Barth velocity "
             "factors Eqs. 14-4a,b and 14-5a,b (V in ft/min) and their SI forms Eqs. 14-6a-d (V in m/s): cast iron "
             "(3.05 + V)/3.05, cut/milled (6.1 + V)/6.1, hobbed/shaped (3.56 + sqrt V)/3.56, shaved/ground "
             "sqrt((5.56 + sqrt V)/5.56)")
AGMA_KV = shig("Sec. 14-7 (Dynamic Factor Kv), Eqs. 14-27 and 14-28 (AGMA, quality number Qv)")
AGMA_FACT = shig("Sec. 14-10 (Size Factor Ks = 1.192 (F sqrt(Y)/P)^0.0535); Sec. 14-11 (Load-Distribution Factor "
                 "Km: Eqs. 14-30 to 14-35, Table 14-9)")
AGMA_STRESS = shig("Sec. 14-3 (AGMA Stress Equations) and Sec. 14-5 (Geometry Factors): AGMA bending stress sigma = Wt Ko Kv Ks (1/(b mt)) (KH KB / YJ) and contact "
                   "stress sigma_c = ZE sqrt(Wt Ko Kv Ks (KH/(d b)) (ZR/ZI)) (SI forms); geometry factor I")
AGMA_ALLOW = shig("Secs. 14-4, 14-13, 14-14, 14-17: allowable bending St and contact Sc of through-hardened steel (Figs. 14-2, "
                  "14-5), stress-cycle factors YN = 1.3558 N^-0.0178, ZN = 1.4488 N^-0.023 (Figs. 14-14, 14-15), "
                  "reliability factor KR, safety factors SF and SH")
TRAIN = shig("Sec. 13-13 (Gear Trains): train value e = product of driving teeth / product of driven teeth, "
             "(train value)")
PLANET = shig("Sec. 13-13 (planetary trains): e = (nL - nA) / (nF - nA)")
WORM = shig("Sec. 13-17 (worm force analysis): efficiency e = (cos(phi_n) - f tan(lambda)) / (cos(phi_n) + f "
            "cot(lambda)); Table 13-6")

MOD_IN = Input("module", "mm", "module m (give this OR diametral_pitch)", optional=True, gt=0, max="100 mm")
DP_IN = Input("diametral_pitch", "1/mm", "diametral pitch P (teeth per inch: pass e.g. '8 1/in'); give this OR "
                                         "module", optional=True, gt=0)
PHI_IN = Input("pressure_angle", "deg", "pressure angle (normal pressure angle for helical gears)", default="20 deg",
               default_note="20 deg is the standard full-depth involute system (Shigley Table 13-1)",
               min="10 deg", max="35 deg")


def _module(module, diametral_pitch):
    return module if module is not None else 1.0 / diametral_pitch


@calculator(
    id="spur_gear_geometry",
    title="Spur gear pair geometry: pitch/base/outside diameters, center distance, contact ratio",
    description="Geometry of a standard full-depth involute spur gear pair from module (or diametral pitch), "
                "tooth counts and pressure angle: pitch, outside, root and base diameters, circular and base "
                "pitch, center distance, contact ratio, and - for a different operating center distance - the "
                "operating pressure angle and pitch diameters. Also checks interference.",
    inputs=[MOD_IN, DP_IN,
            Input("pinion_teeth", "1", "pinion tooth count", integer=True, min=5, max=1000),
            Input("gear_teeth", "1", "gear tooth count", integer=True, min=5, max=10000),
            PHI_IN,
            Input("operating_center_distance", "mm", "actual center distance if different from standard",
                  optional=True, gt=0)],
    outputs=[Output("pinion_pitch_diameter", "mm", "pinion pitch diameter d = m N"),
             Output("gear_pitch_diameter", "mm", "gear pitch diameter"),
             Output("center_distance", "mm", "standard center distance (d1 + d2)/2"),
             Output("circular_pitch", "mm", "circular pitch p = pi m"),
             Output("base_pitch", "mm", "base pitch pb = p cos(phi)"),
             Output("pinion_outside_diameter", "mm", "pinion outside diameter d + 2m"),
             Output("gear_outside_diameter", "mm", "gear outside diameter"),
             Output("pinion_root_diameter", "mm", "pinion root diameter d - 2.5m"),
             Output("gear_root_diameter", "mm", "gear root diameter"),
             Output("pinion_base_diameter", "mm", "pinion base circle diameter d cos(phi)"),
             Output("gear_base_diameter", "mm", "gear base circle diameter"),
             Output("ratio", "1", "gear ratio NG/NP"),
             Output("operating_pressure_angle", "deg", "pressure angle at the operating center distance"),
             Output("operating_pinion_pitch_diameter", "mm", "pinion pitch diameter at the operating distance"),
             Output("contact_ratio", "1", "transverse contact ratio mc"),
             Output("interference_free", "bool", "true if the pinion has enough teeth to avoid interference")],
    formula=[("d = m N;  a = (d1 + d2)/2;  p = pi m;  pb = p cos(phi);  da = d + 2m;  df = d - 2.5m;  db = d cos(phi)",
              GEOM),
             ("cos(phi') = a cos(phi) / a';  d1' = 2 a' N1/(N1 + N2)", CDIST),
             ("mc = [sqrt(ra1^2 - rb1^2) + sqrt(ra2^2 - rb2^2) - a' sin(phi')] / pb", GEOM),
             ("NP_min = 2k/((1 + 2mG) sin^2 phi) [mG + sqrt(mG^2 + (1 + 2mG) sin^2 phi)], k = 1", INTERF)],
    constraints=[Constraint.exactly(1, ["module", "diametral_pitch"])],
    assumptions=["standard full-depth teeth (addendum 1 m, dedendum 1.25 m), no profile shift",
                 "external gears", "operating center distance not smaller than standard",
                 "refused when the tip circles cannot reach (a' >= ra1 + ra2) or the contact ratio is below 1"],
    citations=[GEOM, CDIST, INTERF],
    confidence="high",
    tags=["spur gear", "gear geometry", "pitch diameter", "center distance", "contact ratio", "module",
          "diametral pitch", "base circle", "outside diameter", "gear pair"],
    golden=[
        Golden({"diametral_pitch": "2 1/in", "pinion_teeth": 16, "gear_teeth": 40, "operating_center_distance": "14.25 in"},
               {"circular_pitch": "1.571 in", "center_distance": "14 in", "pinion_base_diameter": "7.518 in",
                "gear_base_diameter": "18.794 in", "operating_pressure_angle": 22.6,
                "operating_pinion_pitch_diameter": "8.143 in"}, rel_tol=3e-3,
               source="Shigley 10e Example 13-1 (16T/40T, P = 2, 20 deg): p = 1.571 in, C = 14 in, rb = 3.759 and "
                      "9.397 in; at C' = 14.25 in phi' = 22.6 deg, dP' = 8.143 in", kind="published"),
        Golden({"module": "2 mm", "pinion_teeth": 20, "gear_teeth": 50},
               {"center_distance": 70.0, "pinion_outside_diameter": 44.0, "pinion_root_diameter": 35.0,
                "pinion_base_diameter": 37.58770, "base_pitch": 5.904263, "contact_ratio": 1.655756,
                "interference_free": True}, rel_tol=2e-6,
               source="hand: d = 40, 100 mm; a = 70; da = 44; df = 35; db = 40 cos20 = 37.5877; pb = 2pi cos20 = 5.90426;"
                      " mc = (sqrt(22^2 - 18.79385^2) + sqrt(52^2 - 46.98463^2) - 70 sin20)/5.90426 = 1.65576",
               kind="hand"),
        Golden({"module": "2 mm", "pinion_teeth": 20, "gear_teeth": 50, "operating_center_distance": "71 mm"},
               {"operating_pressure_angle": 22.11083, "contact_ratio": 1.184411,
                "operating_pinion_pitch_diameter": 40.57143}, rel_tol=2e-6,
               source="hand: cos(phi') = 70 cos20/71 -> 22.1108 deg; d1' = 2*71*20/70 = 40.5714 mm; mc = (11.43639 + "
                      "22.28103 - 71 sin(22.1108 deg) = 26.72435)/5.90426 = 1.18441", kind="hand"),
        Golden({"module": "2 mm", "pinion_teeth": 20, "gear_teeth": 50, "operating_center_distance": "69 mm"},
               raises="RangeError", source="center distance below standard: teeth jam", kind="hand"),
        Golden({"module": "2 mm", "pinion_teeth": 20, "gear_teeth": 50, "operating_center_distance": "80 mm"},
               raises="RangeError", source="hand: tip radii 22 + 52 = 74 mm < 80 mm -> the teeth never touch (the "
                                           "formula alone would give mc = -2.00)", kind="hand"),
        Golden({"module": "2 mm", "pinion_teeth": 20, "gear_teeth": 50, "operating_center_distance": "72 mm"},
               raises="RangeError", source="hand: mc = (33.71743 - sqrt(72^2 - 65.77848^2) = 29.27783)/5.90426 = "
                                           "0.752 < 1 (mc = 1 at a' = 71.417 mm)", kind="hand"),
    ],
)
def spur_gear_geometry(module, diametral_pitch, pinion_teeth, gear_teeth, pressure_angle, operating_center_distance):
    m = _module(module, diametral_pitch)
    phi = math.radians(pressure_angle)
    n1, n2 = pinion_teeth, gear_teeth
    d1, d2 = m * n1, m * n2
    a = (d1 + d2) / 2
    aw = a if operating_center_distance is None else operating_center_distance
    if aw < a * (1 - 1e-12):
        raise RangeError(f"operating center distance {aw:g} mm is below the standard {a:g} mm: the teeth would jam",
                         fix="use a >= standard center distance (or profile-shifted gears)",
                         field="operating_center_distance")
    phw = math.acos(min(1.0, a * math.cos(phi) / aw))
    rb1, rb2 = d1 / 2 * math.cos(phi), d2 / 2 * math.cos(phi)
    ra1, ra2 = d1 / 2 + m, d2 / 2 + m
    pb = math.pi * m * math.cos(phi)
    s_add = math.sqrt(ra1 ** 2 - rb1 ** 2) + math.sqrt(ra2 ** 2 - rb2 ** 2)
    mc = (s_add - aw * math.sin(phw)) / pb
    if aw >= ra1 + ra2:
        raise RangeError(f"operating center distance {aw:g} mm >= sum of the tip radii {ra1 + ra2:g} mm: the teeth "
                         "do not reach each other (no contact)",
                         fix=f"reduce the center distance toward the standard (d1 + d2)/2 = {a:g} mm",
                         field="operating_center_distance")
    if mc < 1.0:
        # mc falls monotonically with a' because a' sin(phi') = sqrt(a'^2 - (rb1 + rb2)^2); a' at which mc = 1:
        a_one = math.sqrt(max(0.0, s_add - pb) ** 2 + (rb1 + rb2) ** 2)
        if a_one > a:
            fix = (f"reduce the center distance below {a_one:.5g} mm (where mc = 1), toward the standard "
                   f"(d1 + d2)/2 = {a:g} mm; design for mc >= 1.2")
        else:
            fix = "use more teeth or a smaller pressure angle (even the standard center distance gives mc < 1)"
        raise RangeError(f"contact ratio {mc:.3g} < 1 at center distance {aw:g} mm: no continuous tooth action "
                         "(one tooth pair leaves contact before the next pair engages)", fix=fix,
                         field="operating_center_distance")
    mg = n2 / n1
    s2 = math.sin(phi) ** 2
    npmin = 2 / ((1 + 2 * mg) * s2) * (mg + math.sqrt(mg * mg + (1 + 2 * mg) * s2))
    out = {"pinion_pitch_diameter": d1, "gear_pitch_diameter": d2, "center_distance": a,
           "circular_pitch": math.pi * m, "base_pitch": pb, "pinion_outside_diameter": d1 + 2 * m,
           "gear_outside_diameter": d2 + 2 * m, "pinion_root_diameter": d1 - 2.5 * m,
           "gear_root_diameter": d2 - 2.5 * m, "pinion_base_diameter": 2 * rb1, "gear_base_diameter": 2 * rb2,
           "ratio": mg, "operating_pressure_angle": math.degrees(phw),
           "operating_pinion_pitch_diameter": 2 * aw * n1 / (n1 + n2), "contact_ratio": mc,
           "interference_free": n1 >= npmin - 1e-9}
    w = []
    if mc < 1.2:
        w.append(f"contact ratio {mc:.3g} < 1.2: gears should not be designed below 1.2 (Shigley Sec. 13-6)")
    if not out["interference_free"]:
        w.append(f"pinion with {n1} teeth interferes for ratio {mg:.3g} (needs >= {math.ceil(npmin - 1e-9)}); "
                 "use more teeth, a larger pressure angle or profile shift")
    if w:
        out["_warnings"] = w
    return out


@calculator(
    id="gear_interference_min_teeth",
    title="Minimum pinion teeth to avoid involute interference; largest gear for a pinion",
    description="Smallest number of pinion teeth that mesh without interference for a gear ratio (and with a "
                "rack), and the largest gear a given pinion can drive without interference, for full-depth "
                "(k = 1) or stub teeth.",
    inputs=[PHI_IN,
            Input("gear_ratio", "1", "gear ratio mG = NG/NP", min=1, max=1000),
            Input("pinion_teeth", "1", "pinion tooth count for the largest-gear check", integer=True, min=5, max=1000),
            Input("depth_factor", "1", "tooth depth factor k (1 full depth, 0.8 stub)", default=1.0,
                  default_note="k = 1 for full-depth teeth (Shigley Sec. 13-7)", gt=0.5, max=1.0)],
    outputs=[Output("min_pinion_teeth", "1", "smallest interference-free pinion for the ratio", integer=True),
             Output("min_pinion_teeth_exact", "1", "unrounded value of the formula"),
             Output("min_pinion_teeth_rack", "1", "smallest pinion that meshes with a rack", integer=True),
             Output("max_gear_teeth", "text", "largest interference-free gear for pinion_teeth ('none: ...' when "
                                              "the pinion interferes even with an equal gear)"),
             Output("interference_free", "bool", "true if pinion_teeth >= min for the given ratio")],
    formula=[("NP = 2k / ((1 + 2m) sin^2 phi) * [m + sqrt(m^2 + (1 + 2m) sin^2 phi)]", INTERF),
             ("NG_max = (NP^2 sin^2 phi - 4k^2) / (4k - 2 NP sin^2 phi)", INTERF),
             ("rack: NP = 2k / sin^2 phi", INTERF)],
    assumptions=["involute teeth generated without undercut correction", "external gears", "no profile shift"],
    citations=[INTERF],
    confidence="high",
    tags=["interference", "undercut", "minimum teeth", "pinion", "gear teeth", "rack"],
    golden=[
        Golden({"gear_ratio": 1, "pinion_teeth": 13}, {"min_pinion_teeth": 13, "min_pinion_teeth_exact": 12.3,
                                                       "min_pinion_teeth_rack": 18, "max_gear_teeth": "16"},
               rel_tol=3e-3, source="Shigley 10e Sec. 13-7 / Example 13-2 (20 deg, full depth): 1:1 -> 12.3 = 13 teeth; "
                                    "rack -> 17.1 = 18 teeth; a 13-tooth pinion drives at most 16.45 = 16 teeth",
               kind="published"),
        Golden({"gear_ratio": 4, "pinion_teeth": 15}, {"min_pinion_teeth": 16, "min_pinion_teeth_exact": 15.44359,
                                                       "max_gear_teeth": "45", "interference_free": False},
               rel_tol=1e-6, source="hand: m = 4: 2/(9*0.116978)*(4 + sqrt(16 + 9*0.116978)) = 15.4436 -> 16; NG_max "
                                    "= (225*0.116978 - 4)/(4 - 30*0.116978) = 45.49 -> 45", kind="hand"),
        Golden({"gear_ratio": 1, "pinion_teeth": 10},
               {"max_gear_teeth": "none: a pinion with 10 teeth interferes even with an equal 10-tooth gear (1:1 needs >= "
                                  "13 teeth)", "min_pinion_teeth": 13, "interference_free": False}, rel_tol=1e-9,
               source="hand: NG_max = (100*0.116978 - 4)/(4 - 20*0.116978) = 4.64 < 10 -> no gear is possible; 1:1 "
                      "needs 12.3 -> 13 teeth (Shigley 10e Sec. 13-7)", kind="hand"),
    ],
)
def gear_interference_min_teeth(pressure_angle, gear_ratio, pinion_teeth, depth_factor):
    k = depth_factor
    s2 = math.sin(math.radians(pressure_angle)) ** 2
    m = gear_ratio
    npx = 2 * k / ((1 + 2 * m) * s2) * (m + math.sqrt(m * m + (1 + 2 * m) * s2))
    rack = 2 * k / s2
    den = 4 * k - 2 * pinion_teeth * s2
    warnings = []
    if den <= 0:
        ng = "unlimited (the pinion meshes with a rack)"
    else:
        ng_max = math.floor((pinion_teeth ** 2 * s2 - 4 * k * k) / den + 1e-9)
        if ng_max < pinion_teeth:
            # the largest-gear formula only means something for NG >= NP: below that the pinion interferes even 1:1
            n11 = 2 * k / (3 * s2) * (1 + math.sqrt(1 + 3 * s2))
            ng = (f"none: a pinion with {pinion_teeth:g} teeth interferes even with an equal {pinion_teeth:g}-tooth gear "
                  f"(1:1 needs >= {math.ceil(n11 - 1e-9)} teeth)")
            warnings.append(ng + "; use more pinion teeth, a larger pressure angle, stub teeth or profile shift")
        else:
            ng = str(ng_max)
    out = {"min_pinion_teeth": math.ceil(npx - 1e-9), "min_pinion_teeth_exact": npx,
           "min_pinion_teeth_rack": math.ceil(rack - 1e-9), "max_gear_teeth": ng,
           "interference_free": pinion_teeth >= npx - 1e-9}
    if warnings:
        out["_warnings"] = warnings
    return out


@calculator(
    id="helical_gear_geometry",
    title="Helical gear geometry: transverse module and pressure angle, pitch diameter, virtual teeth",
    description="Geometry of a helical gear from the normal module (or normal diametral pitch), helix angle, "
                "normal pressure angle and tooth count: transverse module, transverse pressure angle, pitch "
                "diameter, axial pitch and the virtual (formative) tooth number used for Y and J.",
    inputs=[Input("normal_module", "mm", "normal module mn (give this OR normal_diametral_pitch)", optional=True, gt=0),
            Input("normal_diametral_pitch", "1/mm", "normal diametral pitch Pn (e.g. '12 1/in')", optional=True, gt=0),
            Input("helix_angle", "deg", "helix angle psi", gt=0, max="45 deg"),
            PHI_IN,
            Input("teeth", "1", "number of teeth", integer=True, min=5, max=10000)],
    outputs=[Output("transverse_module", "mm", "transverse module mt = mn / cos(psi)"),
             Output("transverse_pressure_angle", "deg", "phi_t = atan(tan(phi_n) / cos(psi))"),
             Output("pitch_diameter", "mm", "pitch diameter d = N mt"),
             Output("normal_circular_pitch", "mm", "pn = pi mn"),
             Output("axial_pitch", "mm", "px = pi mn / sin(psi)"),
             Output("virtual_teeth", "1", "virtual number of teeth N' = N / cos^3(psi)")],
    formula=[("mt = mn / cos(psi);  tan(phi_t) = tan(phi_n) / cos(psi);  d = N mt;  px = pn / sin(psi);  N' = N / "
              "cos^3(psi)", HELIX)],
    constraints=[Constraint.exactly(1, ["normal_module", "normal_diametral_pitch"])],
    assumptions=["parallel-axis helical gears", "standard full-depth teeth in the normal plane"],
    citations=[HELIX],
    confidence="high",
    tags=["helical gear", "helix angle", "transverse module", "normal module", "virtual teeth"],
    golden=[
        Golden({"normal_diametral_pitch": "12 1/in", "helix_angle": "30 deg", "teeth": 18},
               {"pitch_diameter": "1.732 in", "transverse_pressure_angle": 22.8}, rel_tol=2e-3,
               source="Shigley 10e Sec. 13-16 helical force example (18 T, Pn = 12, 30 deg): Pt = 10.39, dP = 1.732 in, "
                      "phi_t = 22.8 deg", kind="published"),
        Golden({"normal_module": "3 mm", "helix_angle": "20 deg", "teeth": 25},
               {"transverse_module": 3.192533, "pitch_diameter": 79.81333, "virtual_teeth": 30.12885,
                "axial_pitch": 27.55621}, rel_tol=2e-6,
               source="hand: mt = 3/cos20 = 3.192533; d = 25*3.192533 = 79.8133 mm; N' = 25/0.939693^3 = 30.1289; "
                      "px = pi*3/sin20 = 27.5562 mm", kind="hand"),
    ],
)
def helical_gear_geometry(normal_module, normal_diametral_pitch, helix_angle, pressure_angle, teeth):
    mn = _module(normal_module, normal_diametral_pitch)
    psi = math.radians(helix_angle)
    mt = mn / math.cos(psi)
    return {"transverse_module": mt,
            "transverse_pressure_angle": math.degrees(math.atan(math.tan(math.radians(pressure_angle)) / math.cos(psi))),
            "pitch_diameter": teeth * mt, "normal_circular_pitch": math.pi * mn,
            "axial_pitch": math.pi * mn / math.sin(psi), "virtual_teeth": teeth / math.cos(psi) ** 3}


@calculator(
    id="gear_tooth_forces",
    title="Gear tooth forces (spur or helical): tangential, radial, axial, from power or torque",
    description="Transmitted (tangential), radial and axial tooth loads and the pitch-line velocity of a spur or "
                "helical gear from the power (or torque), speed and pitch diameter. Helix angle 0 = spur gear.",
    inputs=[Input("power", "W", "transmitted power (give this OR torque)", optional=True, gt=0),
            Input("torque", "N*m", "torque on this gear (give this OR power)", optional=True, gt=0),
            Input("speed", "rad/s", "rotational speed of this gear (e.g. '1750 rpm')", gt=0),
            Input("pitch_diameter", "mm", "pitch diameter of this gear", gt=0),
            PHI_IN,
            Input("helix_angle", "deg", "helix angle (0 for spur gears)", default="0 deg",
                  default_note="0 = spur gear", min="0 deg", max="45 deg")],
    outputs=[Output("tangential_force", "N", "transmitted load Wt"),
             Output("radial_force", "N", "radial (separating) load Wr"),
             Output("axial_force", "N", "axial (thrust) load Wa"),
             Output("total_force", "N", "total tooth load W"),
             Output("pitch_line_velocity", "m/s", "pitch-line velocity V"),
             Output("torque_used", "N*m", "torque on the gear")],
    formula=[("Wt = 2 T / d = P / V;  V = omega d / 2", FORCE),
             ("tan(phi_t) = tan(phi_n)/cos(psi);  Wr = Wt tan(phi_t);  Wa = Wt tan(psi);  W = Wt/(cos(phi_n) cos(psi))",
              FORCE)],
    constraints=[Constraint.exactly(1, ["power", "torque"])],
    assumptions=["load at the pitch point, friction neglected", "single mesh, steady torque"],
    citations=[FORCE],
    confidence="high",
    tags=["gear forces", "tooth load", "tangential force", "radial force", "thrust", "helical gear", "spur gear",
          "bearing loads", "transmitted load"],
    golden=[
        Golden({"power": "2.5 kW", "speed": "1750 rpm", "pitch_diameter": "50 mm"},
               {"tangential_force": "0.546 kN", "radial_force": "0.199 kN", "pitch_line_velocity": "4.58 m/s"},
               rel_tol=2.5e-3, source="Shigley 10e Example 13-7 (pinion 20T, m = 2.5 mm, 1750 rpm, 2.5 kW): Wt = 0.546 "
                                      "kN, Wr = 0.199 kN", kind="published"),
        Golden({"power": "1 hp", "speed": "1800 rpm", "pitch_diameter": "1.732 in", "helix_angle": "30 deg"},
               {"tangential_force": "40.4 lbf", "radial_force": "17.0 lbf", "axial_force": "23.3 lbf",
                "total_force": "49.6 lbf"}, rel_tol=3e-3,
               source="Shigley 10e Sec. 13-16 helical example (1 hp, 1800 rpm, 18T, Pn = 12, phi_n 20, psi 30): Wt = "
                      "40.4, Wr = 17.0, Wa = 23.3, W = 49.6 lbf", kind="published"),
        Golden({"torque": "100 N*m", "speed": "100 rpm", "pitch_diameter": "200 mm"},
               {"tangential_force": 1000.0, "radial_force": 363.9702, "axial_force": 0.0}, rel_tol=1e-6,
               source="hand: Wt = 2*100/0.2 = 1000 N; Wr = 1000*tan20 = 363.970 N", kind="hand"),
    ],
)
def gear_tooth_forces(power, torque, speed, pitch_diameter, pressure_angle, helix_angle):
    r = pitch_diameter / 2000.0
    if torque is None:
        torque = power / speed
    wt = torque / r
    psi = math.radians(helix_angle)
    phin = math.radians(pressure_angle)
    tphit = math.tan(phin) / math.cos(psi)
    return {"tangential_force": wt, "radial_force": wt * tphit, "axial_force": wt * math.tan(psi),
            "total_force": wt / (math.cos(phin) * math.cos(psi)), "pitch_line_velocity": speed * r,
            "torque_used": torque}


# (description, constant c, form), V in m/s (Shigley 10e Eqs. 14-6a..d):
#   "linear"    Kv = (c + V)/c          "root"    Kv = (c + sqrt V)/c          "root_root"  Kv = sqrt((c + sqrt V)/c)
BARTH = {"cast_iron_cast_profile": ("cast-iron, cast profile: Kv = (3.05 + V)/3.05", 3.05, "linear"),
         "cut_or_milled": ("cut or milled profile: Kv = (6.1 + V)/6.1", 6.1, "linear"),
         "hobbed_or_shaped": ("hobbed or shaped: Kv = (3.56 + sqrt V)/3.56", 3.56, "root"),
         "shaved_or_ground": ("shaved or ground: Kv = sqrt((5.56 + sqrt V)/5.56)", 5.56, "root_root")}


def _barth_kv(manufacture: str, v: float) -> float:
    """Barth dynamic factor for pitch-line velocity v in m/s (Shigley 10e Eq. 14-6)."""
    _, c, form = BARTH[manufacture]
    if form == "linear":
        return (c + v) / c
    if form == "root":
        return (c + math.sqrt(v)) / c
    if form == "root_root":
        return math.sqrt((c + math.sqrt(v)) / c)
    raise ValueError(f"unknown Barth form {form!r}")


@calculator(
    id="lewis_bending_stress",
    title="Spur gear tooth bending stress, Lewis equation with Barth velocity factor",
    description="Lewis bending stress sigma = Kv Wt / (F m Y) of a spur gear tooth with the Lewis form factor Y "
                "(Table 14-2, 20 deg full depth, interpolated) and the Barth dynamic factor for the tooth "
                "manufacturing method; optional factor of safety against an allowable stress.",
    inputs=[Input("tangential_load", "N", "transmitted load Wt (give this OR power)", optional=True, gt=0),
            Input("power", "W", "transmitted power (give this OR tangential_load)", optional=True, gt=0),
            Input("speed", "rad/s", "speed of this gear", gt=0),
            Input("teeth", "1", "number of teeth (12..400)", min=12, max=400),
            MOD_IN, DP_IN,
            Input("face_width", "mm", "face width F", gt=0),
            Input("manufacture", description="tooth profile manufacture (Barth Kv)",
                  choices={k: v[0] for k, v in BARTH.items()}),
            Input("allowable_stress", "MPa", "allowable bending stress for a factor of safety (optional)",
                  optional=True, gt=0)],
    outputs=[Output("bending_stress", "MPa", "Lewis bending stress"),
             Output("velocity_factor", "1", "Barth dynamic factor Kv"),
             Output("lewis_y", "1", "Lewis form factor Y"),
             Output("pitch_line_velocity", "m/s", "pitch-line velocity V"),
             Output("tangential_load_used", "N", "transmitted load Wt"),
             Output("pitch_diameter", "mm", "pitch diameter m N"),
             Output("safety_factor", "1", "allowable / bending stress (0 if no allowable given)")],
    formula=[("sigma = Kv Wt / (F m Y)", LEWIS),
             ("Kv (Barth, V in m/s): cast iron (3.05 + V)/3.05; cut or milled (6.1 + V)/6.1; hobbed or shaped "
              "(3.56 + sqrt V)/3.56; shaved or ground sqrt((5.56 + sqrt V)/5.56)", LEWIS),
             ("Y = table(machine_elements.lewis_form_factor, N)", LEWIS), "Wt = P / V,  V = omega d/2"],
    constraints=[Constraint.exactly(1, ["tangential_load", "power"]), Constraint.exactly(1, ["module", "diametral_pitch"])],
    assumptions=["load at the tooth tip, one tooth carries the load", "20 deg full-depth teeth",
                 "Lewis/Barth screening method (use AGMA for final design)"],
    citations=[LEWIS],
    confidence="high",
    accuracy="Lewis screening level; AGMA 2001 is the design standard",
    tags=["lewis", "gear bending stress", "tooth strength", "spur gear stress", "barth", "velocity factor",
          "form factor"],
    golden=[
        Golden({"power": "6.93 hp", "speed": "1200 rpm", "teeth": 16, "diametral_pitch": "8 1/in",
                "face_width": "1.5 in", "manufacture": "cut_or_milled"},
               {"bending_stress": "10 ksi", "lewis_y": 0.296, "velocity_factor": 1.524}, rel_tol=2e-3,
               source="Shigley 10e Example 14-1 (P = 8, F = 1.5 in, 16 T, 1200 rpm, cut teeth): Y = 0.296, Kv = 1.524; "
                      "sigma_all = 30/3 = 10 kpsi rates H = 6.93 hp", kind="published"),
        Golden({"tangential_load": "1000 N", "speed": "1000 rpm", "teeth": 20, "module": "3 mm", "face_width": "30 mm",
                "manufacture": "hobbed_or_shaped", "allowable_stress": "200 MPa"},
               {"bending_stress": 51.68669, "velocity_factor": 1.497880, "pitch_line_velocity": 3.141593,
                "lewis_y": 0.322, "safety_factor": 3.869468}, rel_tol=2e-6,
               source="hand: d = 60 mm, V = 104.7198*0.03 = 3.141593 m/s; Kv = (3.56 + sqrt(3.141593))/3.56 = 1.497880; "
                      "Y(20) = 0.322; sigma = 1.497880*1000/(30*3*0.322) = 51.6867 MPa; SF = 200/51.6867 = 3.86947",
               kind="hand"),
        Golden({"tangential_load": "1000 N", "speed": "333.333333333333 rad/s", "teeth": 20, "module": "3 mm",
                "face_width": "30 mm", "manufacture": "shaved_or_ground"},
               {"pitch_line_velocity": 10.0, "velocity_factor": 1.252499, "bending_stress": 43.21944}, rel_tol=2e-6,
               source="hand, Shigley 10e Eq. 14-6d: V = 333.3333*0.03 = 10 m/s; Kv = sqrt((5.56 + sqrt 10)/5.56) = "
                      "sqrt(1.568755) = 1.252499 (US form Eq. 14-5b at 1968.5 ft/min: sqrt((78 + 44.368)/78) = "
                      "1.252525, agrees to 2e-5); sigma = 1.252499*1000/(30*3*0.322) = 43.2194 MPa", kind="hand"),
        Golden({"tangential_load": "1000 N", "speed": "1000 rpm", "teeth": 20, "module": "3 mm", "face_width": "30 mm",
                "manufacture": "cast_iron_cast_profile"},
               {"velocity_factor": 2.030030, "bending_stress": 70.04936}, rel_tol=2e-6,
               source="hand, Shigley 10e Eq. 14-6a: V = 3.141593 m/s; Kv = (3.05 + 3.141593)/3.05 = 2.030030; sigma = "
                      "2.030030*1000/(30*3*0.322) = 70.0494 MPa", kind="hand"),
    ],
)
def lewis_bending_stress(tangential_load, power, speed, teeth, module, diametral_pitch, face_width, manufacture,
                         allowable_stress):
    m = _module(module, diametral_pitch)
    d = m * teeth
    v = speed * d / 2000.0
    wt = tangential_load if tangential_load is not None else power / v
    kv = _barth_kv(manufacture, v)
    y = get_table("machine_elements.lewis_form_factor").value("y", {}, teeth)
    sigma = kv * wt / (face_width * m * y)
    return {"bending_stress": sigma, "velocity_factor": kv, "lewis_y": y, "pitch_line_velocity": v,
            "tangential_load_used": wt, "pitch_diameter": d,
            "safety_factor": allowable_stress / sigma if allowable_stress is not None else 0.0}


@calculator(
    id="agma_dynamic_factor",
    title="AGMA dynamic factor Kv from transmission accuracy (quality) number Qv",
    description="AGMA dynamic factor Kv = ((A + sqrt(V))/A)^B (V in ft/min) for quality number Qv 6..11, with the "
                "maximum recommended pitch-line velocity for that quality. Metric velocities are converted exactly "
                "(Shigley's SI form uses the rounded factor 200 instead of 196.85).",
    inputs=[Input("quality_number", "1", "transmission accuracy level Qv", min=6, max=11,
                  range_note="the AGMA curve fit applies to Qv 6-11"),
            Input("pitch_line_velocity", "ft/min", "pitch-line velocity V (any speed unit, e.g. '4 m/s')", gt=0)],
    outputs=[Output("kv", "1", "dynamic factor Kv"), Output("b", "1", "B = 0.25 (12 - Qv)^(2/3)"),
             Output("a", "1", "A = 50 + 56 (1 - B)"),
             Output("max_velocity", "ft/min", "maximum recommended pitch-line velocity (A + Qv - 3)^2")],
    formula=[("Kv = ((A + sqrt(V)) / A)^B  (V in ft/min);  A = 50 + 56(1 - B);  B = 0.25 (12 - Qv)^(2/3)", AGMA_KV),
             ("V_max = (A + (Qv - 3))^2  ft/min", AGMA_KV)],
    assumptions=["AGMA 2001 dynamic factor curve fit"],
    citations=[AGMA_KV],
    confidence="high",
    tags=["agma", "dynamic factor", "kv", "quality number", "gear accuracy"],
    golden=[
        Golden({"quality_number": 6, "pitch_line_velocity": "801.1 ft/min"}, {"kv": 1.377}, rel_tol=1e-3,
               source="Shigley 10e Example 14-4 (Qv = 6, V = 801 ft/min): Kv = 1.377", kind="published"),
        Golden({"quality_number": 10, "pitch_line_velocity": "10 m/s"},
               {"b": 0.3968503, "a": 83.77639, "kv": 1.183722, "max_velocity": 8240.352}, rel_tol=2e-6,
               source="hand: V = 10 m/s = 1968.504 ft/min; B = 0.25*2^(2/3) = 0.396850; A = 50 + 56*0.603150 = 83.7764; "
                      "Kv = ((83.7764 + sqrt(1968.504))/83.7764)^0.396850 = 1.18372; Vmax = (83.7764 + 7)^2 = 8240.35 "
                      "ft/min", kind="hand"),
    ],
)
def agma_dynamic_factor(quality_number, pitch_line_velocity):
    b = 0.25 * (12 - quality_number) ** (2.0 / 3.0)
    a = 50 + 56 * (1 - b)
    vmax = (a + quality_number - 3) ** 2
    out = {"kv": ((a + math.sqrt(pitch_line_velocity)) / a) ** b, "b": b, "a": a, "max_velocity": vmax}
    if pitch_line_velocity > vmax:
        out["_warnings"] = [f"V = {pitch_line_velocity:.4g} ft/min exceeds the {vmax:.4g} ft/min limit for Qv = "
                            f"{quality_number:g}; use a higher quality number"]
    return out


CMA = {"open_gearing": (0.247, 0.0167, -0.765e-4), "commercial_enclosed": (0.127, 0.0158, -0.930e-4),
       "precision_enclosed": (0.0675, 0.0128, -0.926e-4), "extra_precision_enclosed": (0.00360, 0.0102, -0.822e-4)}


@calculator(
    id="agma_gear_factors",
    title="AGMA spur gear factors: size factor Ks and load-distribution factor Km",
    description="AGMA size factor Ks = 1.192 (F sqrt(Y)/P)^0.0535 and load-distribution factor Km = 1 + Cmc (Cpf "
                "Cpm + Cma Ce) for uncrowned/crowned teeth, straddle or overhung mounting and the gearing "
                "condition (open, commercial enclosed, precision, extra-precision).",
    inputs=[Input("face_width", "in", "face width F", gt=0, max="40 in", range_note="AGMA Cpf fit is for F <= 40 in"),
            Input("pitch_diameter", "in", "pitch diameter of the pinion d", gt=0),
            Input("diametral_pitch", "1/in", "diametral pitch P (or 25.4/module in 1/in)", gt=0),
            Input("teeth", "1", "teeth of the gear whose Ks is wanted (for Y)", min=12, max=400),
            Input("gearing_condition", description="mesh alignment condition (Table 14-9)",
                  choices={k: k.replace("_", " ") for k in CMA}),
            Input("crowned", "bool", "true if the teeth are crowned (Cmc = 0.8)"),
            Input("straddle_ratio", "1", "S1/S: pinion offset from bearing span centre / bearing span (0 = centred)",
                  default=0.0, default_note="pinion centred between bearings", min=0, max=0.5),
            Input("adjusted_at_assembly", "bool", "true if the mesh is adjusted at assembly or lapped (Ce = 0.8)")],
    outputs=[Output("ks", "1", "size factor Ks (>= 1)"), Output("km", "1", "load-distribution factor Km"),
             Output("cpf", "1", "pinion proportion factor Cpf"), Output("cma", "1", "mesh alignment factor Cma"),
             Output("lewis_y", "1", "Lewis form factor used for Ks")],
    formula=[("Ks = 1.192 (F sqrt(Y) / P)^0.0535 (set to 1 if smaller)", AGMA_FACT),
             ("Cpf = F/(10d) - 0.025 (F <= 1 in); F/(10d) - 0.0375 + 0.0125 F (1 < F <= 17); F/(10d) - 0.1109 + "
              "0.0207 F - 0.000228 F^2 (17 < F <= 40); F/(10d) >= 0.05", AGMA_FACT),
             ("Cma = A + B F + C F^2 (Table 14-9);  Cpm = 1 (S1/S < 0.175) else 1.1;  Km = 1 + Cmc (Cpf Cpm + Cma Ce)",
              AGMA_FACT)],
    assumptions=["spur gears, F in inches as in the AGMA fits", "face width / pinion diameter ratio F/d <= 2"],
    citations=[AGMA_FACT],
    confidence="high",
    tags=["agma", "size factor", "load distribution", "km", "ks", "gear design factors"],
    golden=[
        Golden({"face_width": "1.5 in", "pitch_diameter": "1.7 in", "diametral_pitch": "10 1/in", "teeth": 17,
                "gearing_condition": "commercial_enclosed", "crowned": False, "adjusted_at_assembly": False},
               {"ks": 1.043, "km": 1.22, "lewis_y": 0.303}, rel_tol=3e-3,
               source="Shigley 10e Example 14-4 (17T pinion, P = 10, F = 1.5 in, commercial enclosed, uncrowned, "
                      "straddle mounted): (Ks)P = 1.043, Km = 1.22, Y = 0.303", kind="published"),
        Golden({"face_width": "1.5 in", "pitch_diameter": "1.7 in", "diametral_pitch": "10 1/in", "teeth": 17,
                "gearing_condition": "commercial_enclosed", "crowned": False, "adjusted_at_assembly": False},
               {"cpf": 0.06948529, "cma": 0.15049075, "km": 1.21997604, "ks": 1.0430995}, rel_tol=2e-6,
               source="hand: Cpf = 1.5/17 - 0.0375 + 0.0125*1.5 = 0.0694853; Cma = 0.127 + 0.0158*1.5 - 0.930e-4*2.25 = "
                      "0.1504908; Km = 1 + 0.0694853 + 0.1504908 = 1.2199760; Ks = 1.192*(1.5*sqrt(0.303)/10)^0.0535 = "
                      "1.043099", kind="hand"),
    ],
)
def agma_gear_factors(face_width, pitch_diameter, diametral_pitch, teeth, gearing_condition, crowned, straddle_ratio,
                      adjusted_at_assembly):
    f, d = face_width, pitch_diameter
    y = get_table("machine_elements.lewis_form_factor").value("y", {}, teeth)
    ks = max(1.0, 1.192 * (f * math.sqrt(y) / diametral_pitch) ** 0.0535)
    r = max(f / (10 * d), 0.05)
    if f <= 1:
        cpf = r - 0.025
    elif f <= 17:
        cpf = r - 0.0375 + 0.0125 * f
    else:
        cpf = r - 0.1109 + 0.0207 * f - 0.000228 * f * f
    a, b, c = CMA[gearing_condition]
    cma = a + b * f + c * f * f
    cmc = 0.8 if crowned else 1.0
    cpm = 1.0 if straddle_ratio < 0.175 else 1.1
    ce = 0.8 if adjusted_at_assembly else 1.0
    out = {"ks": ks, "km": 1 + cmc * (cpf * cpm + cma * ce), "cpf": cpf, "cma": cma, "lewis_y": y}
    if f / d > 2:
        out["_warnings"] = ["F/d > 2: the AGMA Km fit is intended for F/d <= 2"]
    return out


@calculator(
    id="agma_spur_stresses",
    title="AGMA spur gear bending and contact (pitting) stress",
    description="AGMA bending stress at the tooth root and Hertzian contact stress for a spur gear mesh from the "
                "transmitted load and the AGMA factors (Ko, Kv, Ks, Km, KB, J, Cp/ZE), with the pitting geometry "
                "factor I computed for external spur gears.",
    inputs=[Input("tangential_load", "N", "transmitted load Wt", gt=0),
            Input("module", "mm", "transverse module m (pass '2.54 mm' for P = 10)", gt=0),
            Input("face_width", "mm", "net face width F (b)", gt=0),
            Input("pinion_pitch_diameter", "mm", "pinion pitch diameter dP", gt=0),
            Input("pinion_teeth", "1", "pinion teeth NP", min=5, max=1000),
            Input("gear_teeth", "1", "gear teeth NG", min=5, max=10000),
            PHI_IN,
            Input("geometry_factor_j", "1", "AGMA bending geometry factor J (YJ) of the gear checked (Fig. 14-6)",
                  gt=0.1, max=0.7),
            Input("elastic_coefficient", "sqrt(MPa)", "elastic coefficient Cp / ZE (steel-steel 191 sqrt(MPa) = "
                  "2300 sqrt(psi))", gt=0),
            Input("dynamic_factor", "1", "Kv", min=1, max=3),
            Input("size_factor", "1", "Ks", default=1.0, default_note="Ks = 1 unless computed (agma_gear_factors)",
                  min=1, max=2),
            Input("load_distribution_factor", "1", "Km (KH)", min=1, max=3),
            Input("overload_factor", "1", "Ko (uniform driver and load: 1)", default=1.0,
                  default_note="Ko = 1 for a uniform power source and uniform driven machine (Shigley Sec. 14-8)", min=1, max=3),
            Input("rim_thickness_factor", "1", "KB", default=1.0, default_note="solid gear blank (backup ratio >= 1.2)",
                  min=1, max=3),
            Input("surface_condition_factor", "1", "Cf (ZR)", default=1.0, default_note="AGMA: 1 for normal surfaces",
                  min=1, max=2)],
    outputs=[Output("bending_stress", "MPa", "AGMA bending stress"),
             Output("contact_stress", "MPa", "AGMA contact stress"),
             Output("geometry_factor_i", "1", "pitting geometry factor I (ZI)")],
    formula=[("sigma = Wt Ko Kv Ks (1/(F m)) (Km KB / J)", AGMA_STRESS),
             ("I = cos(phi) sin(phi)/2 * mG/(mG + 1)  (external spur, mN = 1)", AGMA_STRESS),
             ("sigma_c = Cp sqrt(Wt Ko Kv Ks (Km / (dP F)) (Cf / I))", AGMA_STRESS)],
    assumptions=["spur gears (load sharing ratio mN = 1)", "factors from ANSI/AGMA 2001 as presented by Shigley"],
    citations=[AGMA_STRESS],
    confidence="high",
    tags=["agma", "gear stress", "bending stress", "contact stress", "pitting", "hertz", "spur gear design"],
    golden=[
        Golden({"tangential_load": "164.8 lbf", "module": "2.54 mm", "face_width": "1.5 in",
                "pinion_pitch_diameter": "1.7 in", "pinion_teeth": 17, "gear_teeth": 52, "geometry_factor_j": 0.30,
                "elastic_coefficient": "2300 sqrt(psi)", "dynamic_factor": 1.377, "size_factor": 1.043,
                "load_distribution_factor": 1.22},
               {"bending_stress": "6417 psi", "contact_stress": "70360 psi", "geometry_factor_i": 0.121},
               rel_tol=2e-3,
               source="Shigley 10e Example 14-4 (pinion: Wt = 164.8 lbf, Kv 1.377, Ks 1.043, Km 1.22, J 0.30, Cp 2300): "
                      "sigma = 6417 psi, I = 0.121, sigma_c = 70 360 psi", kind="published"),
        Golden({"tangential_load": "2000 N", "module": "3 mm", "face_width": "30 mm", "pinion_pitch_diameter": "60 mm",
                "pinion_teeth": 20, "gear_teeth": 60, "geometry_factor_j": 0.33, "elastic_coefficient": "191 sqrt(MPa)",
                "dynamic_factor": 1.2, "load_distribution_factor": 1.3},
               {"bending_stress": 105.0505, "geometry_factor_i": 0.1205227, "contact_stress": 724.3359}, rel_tol=2e-6,
               source="hand: sigma = 2000*1.2/(30*3)*(1.3/0.33) = 105.0505 MPa; I = cos20 sin20/2 * 3/4 = 0.1205225; "
                      "sigma_c = 191*sqrt(2000*1.2*1.3/(60*30)/0.1205227) = 724.336 MPa", kind="hand"),
    ],
)
def agma_spur_stresses(tangential_load, module, face_width, pinion_pitch_diameter, pinion_teeth, gear_teeth,
                       pressure_angle, geometry_factor_j, elastic_coefficient, dynamic_factor, size_factor,
                       load_distribution_factor, overload_factor, rim_thickness_factor, surface_condition_factor):
    k = tangential_load * overload_factor * dynamic_factor * size_factor
    sigma = k / (face_width * module) * load_distribution_factor * rim_thickness_factor / geometry_factor_j
    phi = math.radians(pressure_angle)
    mg = gear_teeth / pinion_teeth
    i = math.cos(phi) * math.sin(phi) / 2 * mg / (mg + 1)
    sc = elastic_coefficient * math.sqrt(k * load_distribution_factor / (pinion_pitch_diameter * face_width)
                                         * surface_condition_factor / i)
    return {"bending_stress": sigma, "contact_stress": sc, "geometry_factor_i": i}


@calculator(
    id="agma_gear_safety_factors",
    title="AGMA gear safety factors: allowable bending/contact stress of through-hardened steel",
    description="Allowable bending (St) and contact (Sc) stress numbers of through-hardened steel gears (grade 1 "
                "or 2) from Brinell hardness, stress-cycle factors YN and ZN for the number of load cycles, "
                "reliability factor KR, and the bending and wear safety factors SF and SH.",
    inputs=[Input("brinell_hardness", "1", "Brinell hardness HB", min=150, max=480,
                  range_note="through-hardened steel curves of Shigley Figs. 14-2 and 14-5"),
            Input("grade", description="AGMA metallurgical grade", choices={"1": "grade 1", "2": "grade 2"}),
            Input("load_cycles", "1", "number of load cycles N", min=1e7, max=1e10,
                  range_note="YN, ZN power fits valid above 1e7 cycles (Figs. 14-14, 14-15)"),
            Input("reliability", "1", "reliability R (0.5 to 0.9999)", min=0.5, max=0.9999),
            Input("bending_stress", "MPa", "AGMA bending stress (agma_spur_stresses)", gt=0),
            Input("contact_stress", "MPa", "AGMA contact stress (agma_spur_stresses)", gt=0),
            Input("hardness_ratio_factor", "1", "CH (ZW) for the gear; 1 for the pinion", default=1.0,
                  default_note="CH = 1 for the pinion and for equal hardness", min=1, max=1.2)],
    outputs=[Output("allowable_bending", "MPa", "St"), Output("allowable_contact", "MPa", "Sc"),
             Output("yn", "1", "bending stress-cycle factor"), Output("zn", "1", "pitting stress-cycle factor"),
             Output("kr", "1", "reliability factor KR"),
             Output("bending_safety_factor", "1", "SF = St YN / (KT KR sigma)"),
             Output("wear_safety_factor", "1", "SH = Sc ZN CH / (KT KR sigma_c)")],
    formula=[("St = 77.3 HB + 12800 psi (grade 1), 102 HB + 16400 psi (grade 2)", AGMA_ALLOW),
             ("Sc = 322 HB + 29100 psi (grade 1), 349 HB + 34300 psi (grade 2)", AGMA_ALLOW),
             ("YN = 1.3558 N^-0.0178;  ZN = 1.4488 N^-0.023", AGMA_ALLOW),
             ("KR = 0.658 - 0.0759 ln(1 - R) (0.5 < R < 0.99);  0.50 - 0.109 ln(1 - R) (0.99 <= R <= 0.9999)",
              AGMA_ALLOW),
             ("SF = St YN / (KT KR sigma);  SH = Sc ZN CH / (KT KR sigma_c);  KT = 1", AGMA_ALLOW)],
    assumptions=["through-hardened steel, temperature below 120 degC (KT = 1)", "upper-cycle-range YN/ZN fits"],
    citations=[AGMA_ALLOW],
    confidence="medium",
    accuracy="curve fits to AGMA charts",
    tags=["agma", "gear safety factor", "allowable stress", "brinell", "pitting", "gear life", "reliability"],
    golden=[
        Golden({"brinell_hardness": 240, "grade": "1", "load_cycles": 1e8, "reliability": 0.99,
                "bending_stress": "6417 psi", "contact_stress": "70360 psi"},
               {"allowable_bending": "31352 psi", "allowable_contact": "106380 psi", "yn": 0.9767775,
                "zn": 0.9484369, "kr": 1.001964, "bending_safety_factor": 4.762960, "wear_safety_factor": 1.431168},
               rel_tol=2e-6,
               source="hand: St = 77.3*240 + 12800 = 31352 psi; Sc = 322*240 + 29100 = 106380 psi; YN = 1.3558*1e8^-0.0178 "
                      "= 0.976777; ZN = 1.4488*1e8^-0.023 = 0.948437; KR(0.99) = 0.50 - 0.109 ln(0.01) = 1.001964 "
                      "(Shigley Table 14-10 lists 1.00); SF = 31352*0.976777/(1.001964*6417) = 4.76296; SH = "
                      "106380*0.948437/(1.001964*70360) = 1.43117", kind="hand"),
        Golden({"brinell_hardness": 300, "grade": "2", "load_cycles": 1e9, "reliability": 0.9,
                "bending_stress": "150 MPa", "contact_stress": "900 MPa"},
               {"allowable_bending": "47000 psi", "allowable_contact": "139000 psi", "kr": 0.8327662,
                "bending_safety_factor": 2.432193, "wear_safety_factor": 1.150209}, rel_tol=2e-6,
               source="hand: St = 102*300 + 16400 = 47000 psi = 324.054 MPa; Sc = 349*300 + 34300 = 139000 psi = 958.371 "
                      "MPa; KR(0.9) = 0.658 - 0.0759 ln(0.1) = 0.832766; YN(1e9) = 0.937553, ZN = 0.899515; SF = "
                      "324.054*0.937553/(0.832766*150) = 2.43219; SH = 958.371*0.899515/(0.832766*900) = 1.15021",
               kind="hand"),
    ],
)
def agma_gear_safety_factors(brinell_hardness, grade, load_cycles, reliability, bending_stress, contact_stress,
                             hardness_ratio_factor):
    hb = brinell_hardness
    st_psi = 77.3 * hb + 12800 if grade == "1" else 102 * hb + 16400
    sc_psi = 322 * hb + 29100 if grade == "1" else 349 * hb + 34300
    st, sc = convert(st_psi, "psi", "MPa"), convert(sc_psi, "psi", "MPa")
    yn = 1.3558 * load_cycles ** -0.0178
    zn = 1.4488 * load_cycles ** -0.023
    r = reliability
    kr = 0.658 - 0.0759 * math.log(1 - r) if r < 0.99 else 0.50 - 0.109 * math.log(1 - r)
    return {"allowable_bending": st, "allowable_contact": sc, "yn": yn, "zn": zn, "kr": kr,
            "bending_safety_factor": st * yn / (kr * bending_stress),
            "wear_safety_factor": sc * zn * hardness_ratio_factor / (kr * contact_stress)}


@calculator(
    id="gear_train_ratio",
    title="Gear train value and overall ratio from driver and driven tooth counts",
    description="Train value e = (product of driving teeth) / (product of driven teeth) of a simple or compound "
                "gear train (or belt/chain stages given as tooth counts), the overall reduction ratio 1/e, and "
                "the output speed and torque for an input speed and torque with a per-stage efficiency.",
    inputs=[Input("driver_teeth", "1", "teeth of each DRIVING gear, stage by stage", many=True, min_items=1,
                  max_items=20, min=1),
            Input("driven_teeth", "1", "teeth of each DRIVEN gear, same stage order", many=True, min_items=1,
                  max_items=20, min=1),
            Input("input_speed", "rad/s", "input shaft speed (e.g. '3000 rpm')", min=0),
            Input("input_torque", "N*m", "input shaft torque", min=0),
            Input("stage_efficiency", "1", "efficiency of each stage (mesh)", default=1.0,
                  default_note="1 = ideal (lossless) train", gt=0, max=1)],
    outputs=[Output("train_value", "1", "train value e = output speed / input speed"),
             Output("reduction_ratio", "1", "overall ratio input speed / output speed = 1/e"),
             Output("output_speed", "rad/s", "output speed"),
             Output("output_torque", "N*m", "output torque = input torque * ratio * efficiency^stages"),
             Output("overall_efficiency", "1", "efficiency^stages")],
    formula=[("e = prod(N_driver) / prod(N_driven);  n_out = e n_in", TRAIN),
             "T_out = T_in / e * eta^stages"],
    constraints=[Constraint("one driver per driven gear", lambda v: len(v["driver_teeth"]) == len(v["driven_teeth"]),
                            fix="give the same number of driver and driven tooth counts")],
    assumptions=["rigid gears, no slip", "idlers cancel (include them as driver and driven or omit them)",
                 "direction of rotation not tracked (each external mesh reverses it)"],
    citations=[TRAIN],
    confidence="high",
    tags=["gear ratio", "gear train", "reduction", "gearbox", "output speed", "output torque", "compound gear"],
    golden=[
        Golden({"driver_teeth": [20, 16], "driven_teeth": [40, 48], "input_speed": "1200 rpm",
                "input_torque": "10 N*m"},
               {"train_value": 0.1666667, "reduction_ratio": 6.0, "output_speed": "200 rpm", "output_torque": 60.0},
               rel_tol=1e-6, source="hand: e = (20*16)/(40*48) = 320/1920 = 1/6; 1200/6 = 200 rpm; 10*6 = 60 N*m",
               kind="hand"),
        Golden({"driver_teeth": [12, 15], "driven_teeth": [36, 45], "input_speed": "900 rpm", "input_torque": "2 N*m",
                "stage_efficiency": 0.98},
               {"reduction_ratio": 9.0, "output_speed": "100 rpm", "output_torque": 17.2872, "overall_efficiency": 0.9604},
               rel_tol=1e-6, source="hand: e = (12*15)/(36*45) = 1/9; 900/9 = 100 rpm; T = 2*9*0.98^2 = 17.2872 N*m",
               kind="hand"),
    ],
)
def gear_train_ratio(driver_teeth, driven_teeth, input_speed, input_torque, stage_efficiency):
    e = math.prod(driver_teeth) / math.prod(driven_teeth)
    eta = stage_efficiency ** len(driver_teeth)
    return {"train_value": e, "reduction_ratio": 1 / e, "output_speed": input_speed * e,
            "output_torque": input_torque / e * eta, "overall_efficiency": eta}


@calculator(
    id="planetary_gear_speeds",
    title="Planetary (epicyclic) gear set speeds: sun, ring, carrier (Willis equation)",
    description="Speeds of a simple planetary gear set with sun, ring and planet carrier: give the tooth counts "
                "of sun and ring and any two of the three speeds (0 = held) to get the third, the planet tooth "
                "count and the sun-to-carrier ratio with the ring fixed.",
    inputs=[Input("sun_teeth", "1", "sun gear teeth", integer=True, min=6, max=1000),
            Input("ring_teeth", "1", "ring (annulus) gear internal teeth", integer=True, min=12, max=5000),
            Input("sun_speed", "rad/s", "sun speed (signed; give two of the three speeds)", optional=True),
            Input("ring_speed", "rad/s", "ring speed (signed; 0 = held)", optional=True),
            Input("carrier_speed", "rad/s", "carrier speed (signed)", optional=True)],
    outputs=[Output("sun_speed", "rad/s", "sun speed"), Output("ring_speed", "rad/s", "ring speed"),
             Output("carrier_speed", "rad/s", "carrier speed"),
             Output("planet_teeth", "1", "planet teeth (Zr - Zs)/2"),
             Output("ratio_ring_fixed", "1", "sun / carrier speed ratio with the ring held = 1 + Zr/Zs")],
    formula=[("(n_ring - n_carrier) / (n_sun - n_carrier) = -Zs / Zr  (train value with the carrier as arm)", PLANET),
             "Zs n_sun + Zr n_ring = (Zs + Zr) n_carrier;  Zp = (Zr - Zs)/2"],
    constraints=[Constraint.exactly(2, ["sun_speed", "ring_speed", "carrier_speed"]),
                 Constraint("ring_teeth > sun_teeth", lambda v: v["ring_teeth"] > v["sun_teeth"],
                            fix="the ring has more teeth than the sun")],
    assumptions=["simple planetary set with single planets meshing sun and ring", "speeds in a fixed frame, sign "
                 "gives direction"],
    citations=[PLANET],
    confidence="high",
    tags=["planetary gear", "epicyclic", "sun gear", "ring gear", "carrier", "planetary ratio", "willis"],
    golden=[
        Golden({"sun_teeth": 20, "ring_teeth": 80, "sun_speed": "1000 rpm", "ring_speed": "0 rpm"},
               {"carrier_speed": "200 rpm", "ratio_ring_fixed": 5.0, "planet_teeth": 30.0}, rel_tol=1e-9,
               source="hand: ring fixed: n_c = 20*1000/(20 + 80) = 200 rpm; ratio = 1 + 80/20 = 5; Zp = (80 - 20)/2 = 30",
               kind="hand"),
        Golden({"sun_teeth": 20, "ring_teeth": 80, "sun_speed": "1000 rpm", "ring_speed": "100 rpm"},
               {"carrier_speed": "280 rpm"}, rel_tol=1e-9,
               source="hand: n_c = (20*1000 + 80*100)/100 = 280 rpm", kind="hand"),
        Golden({"sun_teeth": 24, "ring_teeth": 72, "carrier_speed": "100 rpm", "ring_speed": "0 rpm"},
               {"sun_speed": "400 rpm"}, rel_tol=1e-9,
               source="hand: n_s = ((24 + 72)*100 - 72*0)/24 = 400 rpm", kind="hand"),
    ],
)
def planetary_gear_speeds(sun_teeth, ring_teeth, sun_speed, ring_speed, carrier_speed):
    zs, zr = sun_teeth, ring_teeth
    if carrier_speed is None:
        carrier_speed = (zs * sun_speed + zr * ring_speed) / (zs + zr)
    elif sun_speed is None:
        sun_speed = ((zs + zr) * carrier_speed - zr * ring_speed) / zs
    else:
        ring_speed = ((zs + zr) * carrier_speed - zs * sun_speed) / zr
    out = {"sun_speed": sun_speed, "ring_speed": ring_speed, "carrier_speed": carrier_speed,
           "planet_teeth": (zr - zs) / 2, "ratio_ring_fixed": 1 + zr / zs}
    if (zr - zs) % 2:
        out["_warnings"] = ["Zr - Zs is odd: standard planets cannot mesh (needs profile shift)"]
    return out


@calculator(
    id="worm_gear_efficiency",
    title="Worm gear lead angle, efficiency and self-locking check",
    description="Lead angle of a worm from its lead and pitch diameter (or given directly), the efficiency with "
                "the worm driving, the back-driving efficiency and whether the set is self-locking, for a "
                "coefficient of friction and normal pressure angle.",
    inputs=[Input("lead_angle", "deg", "worm lead angle lambda (give this OR lead + worm_pitch_diameter)",
                  optional=True, gt=0, lt="45 deg"),
            Input("lead", "mm", "worm lead = axial pitch x number of starts", optional=True, gt=0),
            Input("worm_pitch_diameter", "mm", "worm pitch diameter", optional=True, gt=0),
            Input("friction", "1", "coefficient of friction f (depends on sliding velocity, Shigley Fig. 13-42)",
                  gt=0, max=0.3),
            Input("normal_pressure_angle", "deg", "normal pressure angle phi_n", default="20 deg",
                  default_note="common worm normal pressure angle (Shigley Table 13-6 uses 14.5 deg)",
                  min="10 deg", max="30 deg")],
    outputs=[Output("lead_angle_used", "deg", "lead angle lambda"),
             Output("efficiency", "1", "efficiency, worm driving"),
             Output("backdrive_efficiency", "1", "efficiency with the gear driving (<= 0 means self-locking)"),
             Output("self_locking", "bool", "true if the gear cannot drive the worm")],
    formula=[("tan(lambda) = L / (pi dW)", WORM),
             ("e = (cos(phi_n) - f tan(lambda)) / (cos(phi_n) + f cot(lambda))", WORM),
             ("e_back = (cos(phi_n) - f cot(lambda)) / (cos(phi_n) + f tan(lambda))  (<= 0: self-locking)", WORM)],
    constraints=[Constraint("lead_angle, or lead and worm_pitch_diameter",
                            lambda v: (v["lead_angle"] is not None) != (v["lead"] is not None and
                                                                        v["worm_pitch_diameter"] is not None)
                            and not (v["lead_angle"] is not None and (v["lead"] is not None or
                                                                       v["worm_pitch_diameter"] is not None)),
                            fix="give lead_angle, or both lead and worm_pitch_diameter")],
    assumptions=["steady sliding friction", "bearing losses excluded"],
    citations=[WORM],
    confidence="high",
    tags=["worm gear", "worm efficiency", "self locking", "lead angle", "back drive"],
    golden=[
        Golden({"lead_angle": "5 deg", "friction": 0.05, "normal_pressure_angle": "14.5 deg"}, {"efficiency": 0.626},
               rel_tol=2e-3, source="Shigley 10e Table 13-6 (f = 0.05): lead angle 5 deg -> 62.6 %", kind="published"),
        Golden({"lead_angle": "15 deg", "friction": 0.05, "normal_pressure_angle": "14.5 deg"}, {"efficiency": 0.827},
               rel_tol=2e-3, source="Shigley 10e Table 13-6 (f = 0.05): lead angle 15 deg -> 82.7 %", kind="published"),
        Golden({"lead": "6.2832 mm", "worm_pitch_diameter": "40 mm", "friction": 0.1},
               {"self_locking": True}, source="hand: tan(l) = 6.2832/(pi*40) = 0.05 -> l = 2.862 deg; f = 0.1 > "
                                              "cos20*tan(l) = 0.04698 -> self-locking", kind="hand"),
    ],
)
def worm_gear_efficiency(lead_angle, lead, worm_pitch_diameter, friction, normal_pressure_angle):
    lam = math.radians(lead_angle) if lead_angle is not None else math.atan(lead / (math.pi * worm_pitch_diameter))
    c = math.cos(math.radians(normal_pressure_angle))
    f = friction
    e = (c - f * math.tan(lam)) / (c + f / math.tan(lam))
    eb = (c - f / math.tan(lam)) / (c + f * math.tan(lam))
    return {"lead_angle_used": math.degrees(lam), "efficiency": e, "backdrive_efficiency": eb,
            "self_locking": eb <= 0}


BEVEL = shig("Sec. 13-9 (Straight Bevel Gears): pitch angles tan(gamma) = NP/NG, back-cone virtual teeth "
             "N' = N / cos(gamma); Sec. 13-15 (Force Analysis - Bevel Gearing): Wt = T / r_av, Wr = Wt tan(phi) "
             "cos(gamma), Wa = Wt tan(phi) sin(gamma)")


@calculator(
    id="bevel_gear_geometry_forces",
    title="Straight bevel gear pair: pitch angles, cone distance, virtual teeth, tooth forces",
    description="Straight bevel gear pair at 90 deg shaft angle: pitch-cone angles, pitch diameters at the large "
                "end, cone distance, virtual (back-cone) tooth numbers, and the pinion tooth forces at the mean "
                "radius of the face for a pinion torque.",
    inputs=[Input("module", "mm", "module at the large (outer) end", gt=0),
            Input("pinion_teeth", "1", "pinion teeth NP", integer=True, min=5, max=1000),
            Input("gear_teeth", "1", "gear teeth NG", integer=True, min=5, max=5000),
            Input("face_width", "mm", "face width F", gt=0),
            Input("pinion_torque", "N*m", "torque on the pinion", gt=0), PHI_IN],
    outputs=[Output("pinion_pitch_angle", "deg", "pinion pitch-cone angle gamma"),
             Output("gear_pitch_angle", "deg", "gear pitch-cone angle Gamma"),
             Output("pinion_pitch_diameter", "mm", "pinion pitch diameter (large end) m NP"),
             Output("cone_distance", "mm", "outer cone distance A0 = dP / (2 sin gamma)"),
             Output("pinion_virtual_teeth", "1", "pinion virtual teeth NP / cos(gamma)"),
             Output("gear_virtual_teeth", "1", "gear virtual teeth NG / cos(Gamma)"),
             Output("tangential_force", "N", "Wt at the mean radius"),
             Output("radial_force", "N", "pinion radial force Wr"),
             Output("axial_force", "N", "pinion axial (thrust) force Wa")],
    formula=[("tan(gamma) = NP/NG;  Gamma = 90 deg - gamma;  A0 = dP / (2 sin gamma);  N' = N / cos(gamma)", BEVEL),
             ("r_av = dP/2 - (F/2) sin(gamma);  Wt = T / r_av;  Wr = Wt tan(phi) cos(gamma);  Wa = Wt tan(phi) "
              "sin(gamma)", BEVEL)],
    constraints=[Constraint("face width below cone distance",
                            lambda v: v["face_width"] < v["module"] * v["pinion_teeth"] /
                            (2 * math.sin(math.atan(v["pinion_teeth"] / v["gear_teeth"]))),
                            fix="the face width must be smaller than the cone distance (typically <= A0/3)")],
    assumptions=["straight bevel gears, 90 deg shaft angle", "load concentrated at the mean face radius",
                 "friction neglected"],
    citations=[BEVEL],
    confidence="high",
    tags=["bevel gear", "pitch angle", "cone distance", "right angle drive", "bevel gear forces", "miter gear"],
    golden=[
        Golden({"module": "3 mm", "pinion_teeth": 20, "gear_teeth": 40, "face_width": "20 mm",
                "pinion_torque": "50 N*m"},
               {"pinion_pitch_angle": 26.56505, "gear_pitch_angle": 63.43495, "cone_distance": 67.08204,
                "pinion_virtual_teeth": 22.36068, "gear_virtual_teeth": 89.44272, "tangential_force": 1958.644,
                "radial_force": 637.6265, "axial_force": 318.8133}, rel_tol=2e-6,
               source="hand: gamma = atan(0.5) = 26.565 deg; A0 = 60/(2*0.447214) = 67.082 mm; N' = 20/0.894427 = "
                      "22.361, 40/0.447214 = 89.443; r_av = 30 - 10*0.447214 = 25.5279 mm; Wt = 50000/25.5279 = 1958.64 N; "
                      "Wr = 1958.64*0.363970*0.894427 = 637.63 N; Wa = 1958.64*0.363970*0.447214 = 318.81 N", kind="hand"),
        Golden({"module": "2 mm", "pinion_teeth": 30, "gear_teeth": 30, "face_width": "15 mm",
                "pinion_torque": "20 N*m"},
               {"pinion_pitch_angle": 45.0, "cone_distance": 42.42641, "tangential_force": 809.8248,
                "radial_force": 208.4212}, rel_tol=2e-6,
               source="hand (miter gears): gamma = 45 deg; A0 = 60/(2 sin45) = 42.4264 mm; r_av = 30 - 7.5*0.707107 = "
                      "24.6967 mm; Wt = 20000/24.6967 = 809.825 N; Wr = 809.825*0.363970*0.707107 = 208.421 N",
               kind="hand"),
    ],
)
def bevel_gear_geometry_forces(module, pinion_teeth, gear_teeth, face_width, pinion_torque, pressure_angle):
    g = math.atan(pinion_teeth / gear_teeth)
    big_g = math.pi / 2 - g
    dp = module * pinion_teeth
    rav = dp / 2 - face_width / 2 * math.sin(g)
    wt = pinion_torque * 1000.0 / rav
    tphi = math.tan(math.radians(pressure_angle))
    return {"pinion_pitch_angle": math.degrees(g), "gear_pitch_angle": math.degrees(big_g),
            "pinion_pitch_diameter": dp, "cone_distance": dp / (2 * math.sin(g)),
            "pinion_virtual_teeth": pinion_teeth / math.cos(g), "gear_virtual_teeth": gear_teeth / math.cos(big_g),
            "tangential_force": wt, "radial_force": wt * tphi * math.cos(g), "axial_force": wt * tphi * math.sin(g)}
