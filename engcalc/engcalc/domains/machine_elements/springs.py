"""Helical springs (Shigley 10e Ch. 10): rate and stress, compression-spring geometry and buckling, wire
strength, fatigue (Zimmerli / Gerber), surge frequency, extension-spring hooks and torsion springs."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, convert, get_table

from ._common import lookup_row, shig, visible_rows

RATE = shig("Secs. 10-1 to 10-3 (Stresses in Helical Springs; The Curvature Effect, Bergstrasser K_B and Wahl K_W; "
            "Deflection of Helical Springs, k = d^4 G / (8 D^3 Na))")
ENDS = shig("Table 10-1 (Formulas for the Dimensional Characteristics of Compression Springs)")
BUCKLE = shig("Sec. 10-5 (Stability): critical free length and Table 10-2 (end-condition constants alpha)")
WIRE = shig("Sec. 10-6 (Spring Materials): Sut = A / d^m, Table 10-4; Table 10-5 (E, G); Table 10-6 (allowable "
            "torsional stress)")
FAT = shig("Sec. 10-9 (Fatigue Loading of Helical Compression Springs): Zimmerli data, Ssu = 0.67 Sut, Gerber "
           "torsional criterion; Table 6-7 (Gerber factor of safety)")
SURGE = shig("Sec. 10-8 (Critical Frequency of Helical Springs), Eqs. 10-25 to 10-27")
EXT = shig("Sec. 10-11 (Extension Springs): hook stresses at A and B; preferred range of initial tension")
TORS = shig("Sec. 10-12 (Helical Coil Torsion Springs): Ki, k' = d^4 E/(10.8 D Na), active turns with end "
            "lengths, coil diameter under load")

D_WIRE = Input("wire_diameter", "mm", "wire diameter d", gt=0, max="100 mm")
D_MEAN = Input("mean_diameter", "mm", "mean coil diameter D (give this OR outer_diameter)", optional=True, gt=0)
D_OUT = Input("outer_diameter", "mm", "outside coil diameter (give this OR mean_diameter)", optional=True, gt=0)


def _mean(d, mean_diameter, outer_diameter):
    dm = mean_diameter if mean_diameter is not None else outer_diameter - d
    c = dm / d
    if c <= 1.0:
        raise RangeError(f"spring index C = D/d = {c:.3g} is impossible (D must exceed d)",
                         fix="check the wire and coil diameters (D is the MEAN coil diameter)", field="mean_diameter")
    return dm, c


def _index_warning(c):
    if not 4 <= c <= 12:
        return [f"spring index C = {c:.3g} is outside the recommended 4..12 (Shigley, compression spring design)"]
    return []


@calculator(
    id="helical_spring_rate_stress",
    title="Helical compression / extension spring: rate, force or deflection, shear stress",
    description="Spring rate k = d^4 G / (8 D^3 Na) of a round-wire helical spring, the force for a deflection "
                "(or the deflection for a force) and the corrected torsional shear stress with the Bergstrasser "
                "factor K_B (Wahl factor also reported).",
    inputs=[D_WIRE, D_MEAN, D_OUT,
            Input("active_coils", "1", "number of active coils Na", gt=0.5, max=1000),
            Input("shear_modulus", "MPa", "shear modulus G of the wire (steel ~ 79-82 GPa, see spring_wire_strength)",
                  gt=0, max="120 GPa"),
            Input("force", "N", "axial force F (give this OR deflection)", optional=True, min=0),
            Input("deflection", "mm", "deflection y (give this OR force)", optional=True, min=0)],
    outputs=[Output("rate", "N/mm", "spring rate k"),
             Output("force", "N", "axial force"),
             Output("deflection", "mm", "deflection"),
             Output("shear_stress", "MPa", "corrected shear stress tau = K_B 8 F D / (pi d^3)"),
             Output("spring_index", "1", "spring index C = D/d"),
             Output("k_bergstrasser", "1", "K_B = (4C + 2)/(4C - 3)"),
             Output("k_wahl", "1", "K_W = (4C - 1)/(4C - 4) + 0.615/C"),
             Output("mean_diameter_used", "mm", "mean coil diameter")],
    formula=[("k = d^4 G / (8 D^3 Na);  F = k y", RATE),
             ("tau = K_B 8 F D / (pi d^3);  K_B = (4C + 2)/(4C - 3);  K_W = (4C - 1)/(4C - 4) + 0.615/C", RATE)],
    constraints=[Constraint.exactly(1, ["mean_diameter", "outer_diameter"]),
                 Constraint.exactly(1, ["force", "deflection"])],
    assumptions=["round wire, closely spaced coils (small pitch angle)", "linear elastic, static load",
                 "deflection below solid height (not checked here)"],
    citations=[RATE],
    confidence="high",
    tags=["spring rate", "spring constant", "compression spring", "extension spring", "helical spring",
          "spring stress", "wahl", "spring index", "coil spring"],
    golden=[
        Golden({"wire_diameter": "0.037 in", "mean_diameter": "0.400 in", "active_coils": 10.5,
                "shear_modulus": "11850 ksi", "force": "6.46 lbf"},
               {"rate": "4.13 lbf/in", "shear_stress": "146 ksi", "deflection": "1.56 in"}, rel_tol=4e-3,
               source="Shigley 10e Example 10-1 (No. 16 music wire, D = 0.400 in, Na = 10.5, G = 11.85 Mpsi): "
                      "k = 4.13 lbf/in; F = 6.46 lbf at Ssy = 146 kpsi; y = 1.56 in", kind="published"),
        Golden({"wire_diameter": "2 mm", "mean_diameter": "20 mm", "active_coils": 10, "shear_modulus": "79.3 GPa",
                "deflection": "10 mm"},
               {"rate": 1.9825, "force": 19.825, "k_bergstrasser": 1.135135, "k_wahl": 1.144833,
                "shear_stress": 143.2653}, rel_tol=2e-6,
               source="hand: k = 2^4*79300/(8*20^3*10) = 1.9825 N/mm; F = 19.825 N; C = 10, K_B = 42/37 = 1.135135; "
                      "K_W = 39/36 + 0.0615 = 1.144833; tau = 1.135135*8*19.825*20/(pi*8) = 143.265 MPa", kind="hand"),
        Golden({"wire_diameter": "2 mm", "outer_diameter": "2 mm", "active_coils": 10, "shear_modulus": "79.3 GPa",
                "force": "10 N"}, raises="RangeError", source="OD = d means D = 0: impossible", kind="hand"),
    ],
)
def helical_spring_rate_stress(wire_diameter, mean_diameter, outer_diameter, active_coils, shear_modulus, force,
                               deflection):
    d = wire_diameter
    dm, c = _mean(d, mean_diameter, outer_diameter)
    k = d ** 4 * shear_modulus / (8 * dm ** 3 * active_coils)
    if force is None:
        force = k * deflection
    else:
        deflection = force / k
    kb = (4 * c + 2) / (4 * c - 3)
    kw = (4 * c - 1) / (4 * c - 4) + 0.615 / c
    out = {"rate": k, "force": force, "deflection": deflection, "shear_stress": kb * 8 * force * dm / (math.pi * d ** 3),
           "spring_index": c, "k_bergstrasser": kb, "k_wahl": kw, "mean_diameter_used": dm}
    w = _index_warning(c)
    if w:
        out["_warnings"] = w
    return out


END_TYPES = {"plain": "plain ends (Ne = 0)", "plain_ground": "plain and ground (Ne = 1)",
             "squared": "squared or closed ends, not ground (Ne = 2)", "squared_ground": "squared and ground (Ne = 2)"}
ALPHA = {"fixed_fixed": ("between flat parallel surfaces (fixed ends)", 0.5),
         "fixed_hinged": ("one end on a flat surface, the other pivoted", 0.707),
         "hinged_hinged": ("both ends pivoted", 1.0),
         "fixed_free": ("one end clamped, the other free", 2.0)}


@calculator(
    id="compression_spring_geometry",
    title="Compression spring dimensions: total coils, solid length, free length / pitch, buckling",
    description="Dimensional characteristics of a helical compression spring from its end type (plain, plain "
                "ground, squared, squared and ground): total coils, solid length, free length or pitch, travel to "
                "solid, and the critical free length for buckling with the end-condition constant alpha.",
    inputs=[D_WIRE, Input("mean_diameter", "mm", "mean coil diameter D", gt=0),
            Input("active_coils", "1", "number of active coils Na", gt=0.5, max=1000),
            Input("end_type", description="end treatment", choices=END_TYPES),
            Input("free_length", "mm", "free length L0 (give this OR pitch)", optional=True, gt=0),
            Input("pitch", "mm", "coil pitch p (give this OR free_length)", optional=True, gt=0),
            Input("youngs_modulus", "MPa", "Young's modulus E of the wire", gt=0, max="450 GPa"),
            Input("shear_modulus", "MPa", "shear modulus G of the wire", gt=0, max="200 GPa"),
            Input("end_condition", description="how the spring ends are supported (buckling)",
                  choices={k: f"{v[0]} (alpha = {v[1]})" for k, v in ALPHA.items()}, default="fixed_fixed",
                  default_note="squared-and-ground ends between parallel plates: alpha = 0.5 (Shigley Table 10-2)")],
    outputs=[Output("total_coils", "1", "total number of coils Nt"),
             Output("solid_length", "mm", "solid length Ls"),
             Output("free_length", "mm", "free length L0"),
             Output("pitch", "mm", "pitch p"),
             Output("travel_to_solid", "mm", "deflection from free to solid ys = L0 - Ls"),
             Output("critical_free_length", "mm", "free length above which the spring buckles"),
             Output("buckling_stable", "bool", "true if L0 < critical free length (absolutely stable)")],
    formula=[("plain: Nt = Na, Ls = d (Nt + 1), L0 = p Na + d;  plain-ground: Nt = Na + 1, Ls = d Nt, L0 = p (Na + 1)",
              ENDS),
             ("squared: Nt = Na + 2, Ls = d (Nt + 1), L0 = p Na + 3d;  squared-ground: Nt = Na + 2, Ls = d Nt, "
              "L0 = p Na + 2d", ENDS),
             ("L0_cr = (pi D / alpha) sqrt(2 (E - G) / (2 G + E))", BUCKLE)],
    constraints=[Constraint.exactly(1, ["free_length", "pitch"])],
    assumptions=["round wire, uniform pitch", "buckling criterion for steel-like E/G (absolute stability)"],
    citations=[ENDS, BUCKLE],
    confidence="high",
    tags=["compression spring", "solid length", "free length", "pitch", "buckling", "end coils", "squared ground"],
    golden=[
        Golden({"wire_diameter": "0.037 in", "mean_diameter": "0.400 in", "active_coils": 10.5, "end_type": "squared",
                "free_length": "2.06 in", "youngs_modulus": "30000 ksi", "shear_modulus": "11500 ksi"},
               {"solid_length": "0.500 in", "total_coils": 12.5, "critical_free_length": "2.10 in",
                "buckling_stable": True}, rel_tol=2.5e-3,
               source="Shigley 10e Example 10-1: squared ends, Nt = 12.5, Ls = 0.500 in; (L0)cr = 2.63 D/alpha = "
                      "2.10 in for alpha = 0.5 (2.63 corresponds to E = 30, G = 11.5 Mpsi)", kind="published"),
        Golden({"wire_diameter": "2 mm", "mean_diameter": "20 mm", "active_coils": 10, "end_type": "squared_ground",
                "free_length": "50 mm", "youngs_modulus": "196.5 GPa", "shear_modulus": "78.6 GPa",
                "end_condition": "fixed_hinged"},
               {"total_coils": 12.0, "solid_length": 24.0, "pitch": 4.6, "travel_to_solid": 26.0,
                "critical_free_length": 72.56293, "buckling_stable": True}, rel_tol=2e-6,
               source="hand: Nt = 10 + 2 = 12; Ls = 2*12 = 24 mm; p = (50 - 2*2)/10 = 4.6 mm; ys = 26 mm; L0cr = "
                      "(pi*20/0.707)*sqrt(2*(196500 - 78600)/(2*78600 + 196500)) = 72.563 mm", kind="hand"),
        Golden({"wire_diameter": "2 mm", "mean_diameter": "20 mm", "active_coils": 10, "end_type": "plain",
                "pitch": "5 mm", "youngs_modulus": "196.5 GPa", "shear_modulus": "78.6 GPa"},
               {"free_length": 52.0, "solid_length": 22.0, "total_coils": 10.0}, rel_tol=1e-9,
               source="hand: plain ends: L0 = 5*10 + 2 = 52 mm; Nt = 10; Ls = 2*(10 + 1) = 22 mm", kind="hand"),
    ],
)
def compression_spring_geometry(wire_diameter, mean_diameter, active_coils, end_type, free_length, pitch,
                                youngs_modulus, shear_modulus, end_condition):
    d, na = wire_diameter, active_coils
    if end_type == "plain":
        nt, ls = na, d * (na + 1)
        l0f, pf = (lambda p: p * na + d), (lambda l0: (l0 - d) / na)
    elif end_type == "plain_ground":
        nt, ls = na + 1, d * (na + 1)
        l0f, pf = (lambda p: p * (na + 1)), (lambda l0: l0 / (na + 1))
    elif end_type == "squared":
        nt, ls = na + 2, d * (na + 3)
        l0f, pf = (lambda p: p * na + 3 * d), (lambda l0: (l0 - 3 * d) / na)
    else:
        nt, ls = na + 2, d * (na + 2)
        l0f, pf = (lambda p: p * na + 2 * d), (lambda l0: (l0 - 2 * d) / na)
    if free_length is None:
        free_length = l0f(pitch)
    else:
        pitch = pf(free_length)
    if free_length <= ls or pitch <= d:
        raise RangeError(f"free length {free_length:.4g} mm / pitch {pitch:.4g} mm leaves no room between coils "
                         f"(solid length {ls:.4g} mm)", fix="increase the free length or pitch", field="free_length")
    if youngs_modulus <= shear_modulus:
        raise RangeError("E must exceed G for the buckling criterion", field="youngs_modulus")
    alpha = ALPHA[end_condition][1]
    lcr = math.pi * mean_diameter / alpha * math.sqrt(2 * (youngs_modulus - shear_modulus) /
                                                     (2 * shear_modulus + youngs_modulus))
    out = {"total_coils": nt, "solid_length": ls, "free_length": free_length, "pitch": pitch,
           "travel_to_solid": free_length - ls, "critical_free_length": lcr, "buckling_stable": free_length < lcr}
    if free_length >= lcr:
        out["_warnings"] = ["the spring can buckle: guide it on a rod / in a bore, or reduce L0/D"]
    return out


WIRE_CHOICES = {"music_wire_a228": "music wire ASTM A228", "oil_tempered_a229": "oil-tempered wire ASTM A229",
                "hard_drawn_a227": "hard-drawn wire ASTM A227", "chrome_vanadium_a232": "chrome-vanadium ASTM A232",
                "chrome_silicon_a401": "chrome-silicon ASTM A401", "stainless_302_a313": "302 stainless ASTM A313"}


def wire_properties(material: str, d: float) -> dict:
    st = get_table("machine_elements.spring_wire_strength")
    rows = [r for r in visible_rows(st) if r["material"] == material]
    row = next((r for r in rows if r["d_min"] - 1e-9 <= d <= r["d_max"] + 1e-9), None)
    if row is None:
        lo, hi = min(r["d_min"] for r in rows), max(r["d_max"] for r in rows)
        raise RangeError(f"{material}: Sut constants cover d = {lo:g} .. {hi:g} mm, not {d:g} mm",
                         fix="use a wire size inside the material's range (Shigley Table 10-4)", field="wire_diameter")
    v = lookup_row("machine_elements.spring_wire_strength", {"grade": row["grade"]}, ["m", "a", "ssy_frac"])
    mt = get_table("machine_elements.spring_wire_moduli")
    mrow = next(r for r in visible_rows(mt) if r["material"] == material and r["d_min"] < d <= r["d_max"])
    mv = lookup_row("machine_elements.spring_wire_moduli", {"grade": mrow["grade"]}, ["e", "g"])
    sut = v["a"] / d ** v["m"]
    return {"sut": sut, "ssy": v["ssy_frac"] * sut, "ssy_frac": v["ssy_frac"], "e": convert(mv["e"], "GPa", "MPa"),
            "g": convert(mv["g"], "GPa", "MPa"), "m": v["m"], "a": v["a"]}


@calculator(
    id="spring_wire_strength",
    title="Spring wire tensile strength Sut = A/d^m, allowable torsional stress, E and G",
    description="Minimum tensile strength of spring wire (music wire, oil-tempered, hard-drawn, chrome-vanadium, "
                "chrome-silicon, 302 stainless) at a wire diameter, the static torsional yield allowable before "
                "set removal, the ultimate shear strength 0.67 Sut and the elastic moduli.",
    inputs=[Input("material", description="spring wire material", choices=WIRE_CHOICES), D_WIRE],
    outputs=[Output("tensile_strength", "MPa", "minimum tensile strength Sut = A / d^m"),
             Output("torsional_yield", "MPa", "allowable static torsional stress Ssy (Table 10-6, before set removal)"),
             Output("ultimate_shear", "MPa", "ultimate shear strength Ssu = 0.67 Sut"),
             Output("youngs_modulus", "MPa", "Young's modulus E"),
             Output("shear_modulus", "MPa", "shear modulus G")],
    formula=[("Sut = A / d^m  (d in mm, A in MPa*mm^m)", WIRE), ("Ssy = fraction(material) * Sut", WIRE),
             ("Ssu = 0.67 Sut", FAT)],
    assumptions=["minimum tensile strength from the Shigley log-log fit", "static compression spring, set not removed"],
    citations=[WIRE, FAT],
    confidence="medium",
    tags=["spring wire", "music wire", "tensile strength", "spring material", "torsional yield", "shear modulus",
          "chrome silicon", "stainless spring"],
    golden=[
        Golden({"material": "music_wire_a228", "wire_diameter": "0.037 in"},
               {"tensile_strength": "324 ksi", "torsional_yield": "146 ksi", "shear_modulus": "11.85e3 ksi"},
               rel_tol=3e-3,
               source="Shigley 10e Example 10-1: No. 16 music wire (0.037 in): Sut = 324 kpsi, Ssy = 0.45 Sut = 146 "
                      "kpsi, G = 11.85 Mpsi", kind="published"),
        Golden({"material": "hard_drawn_a227", "wire_diameter": "2 mm"},
               {"tensile_strength": 1562.988, "torsional_yield": 703.3446, "ultimate_shear": 1047.202,
                "youngs_modulus": 197200.0}, rel_tol=2e-6,
               source="hand: Sut = 1783/2^0.190 = 1562.988 MPa; Ssy = 0.45*1562.988 = 703.345; Ssu = 0.67*1562.988 = "
                      "1047.20 MPa; E (1.60-3.18 mm) = 197.2 GPa", kind="hand"),
        Golden({"material": "chrome_silicon_a401", "wire_diameter": "1 mm"}, raises="RangeError",
               source="chrome-silicon constants start at 1.6 mm", kind="hand"),
    ],
)
def spring_wire_strength(material, wire_diameter):
    p = wire_properties(material, wire_diameter)
    return {"tensile_strength": p["sut"], "torsional_yield": p["ssy"], "ultimate_shear": 0.67 * p["sut"],
            "youngs_modulus": p["e"], "shear_modulus": p["g"]}


@calculator(
    id="compression_spring_fatigue",
    title="Compression spring fatigue: Zimmerli endurance, Gerber factor of safety",
    description="Fatigue of a helical compression spring cycling between Fmin and Fmax: alternating and mean shear "
                "stresses (K_B corrected), the Zimmerli endurance data (unpeened or shot-peened), the Gerber "
                "torsional endurance limit and fatigue factor of safety.",
    inputs=[D_WIRE, Input("mean_diameter", "mm", "mean coil diameter D", gt=0),
            Input("force_max", "N", "maximum spring force", gt=0),
            Input("force_min", "N", "minimum spring force (preload)", min=0),
            Input("tensile_strength", "MPa", "wire tensile strength Sut (see spring_wire_strength)", gt=0, max=3500),
            Input("shot_peened", "bool", "true if the spring is shot peened")],
    outputs=[Output("tau_a", "MPa", "alternating shear stress"),
             Output("tau_m", "MPa", "mean shear stress"),
             Output("tau_max", "MPa", "maximum shear stress"),
             Output("ultimate_shear", "MPa", "Ssu = 0.67 Sut"),
             Output("endurance_gerber", "MPa", "Gerber torsional endurance limit Sse = Ssa/(1 - (Ssm/Ssu)^2)"),
             Output("nf", "1", "Gerber fatigue factor of safety")],
    formula=[("tau_a = K_B 8 Fa D/(pi d^3), tau_m = K_B 8 Fm D/(pi d^3); Fa = (Fmax - Fmin)/2, Fm = (Fmax + Fmin)/2",
              RATE),
             ("Zimmerli: unpeened Ssa = 241 MPa, Ssm = 379 MPa; peened Ssa = 398 MPa, Ssm = 534 MPa", FAT),
             ("Sse = Ssa / (1 - (Ssm/Ssu)^2);  Ssu = 0.67 Sut", FAT),
             ("nf = 0.5 (Ssu/tau_m)^2 (tau_a/Sse) [-1 + sqrt(1 + (2 tau_m Sse / (Ssu tau_a))^2)]", FAT)],
    constraints=[Constraint("force_min < force_max", lambda v: v["force_min"] < v["force_max"],
                            fix="force_min must be below force_max")],
    assumptions=["Zimmerli data: steel spring wire < 10 mm, infinite life, independent of material and size",
                 "Gerber criterion along a constant-ratio load line"],
    citations=[FAT, RATE],
    confidence="high",
    accuracy="Zimmerli data are a lower-bound fit (Shigley Sec. 10-9)",
    tags=["spring fatigue", "zimmerli", "gerber", "shot peened", "compression spring", "endurance", "cyclic"],
    golden=[
        Golden({"wire_diameter": "0.092 in", "mean_diameter": "0.4705 in", "force_max": "35 lbf",
                "force_min": "5 lbf", "tensile_strength": "284.084 ksi", "shot_peened": False},
               {"tau_a": "29.6901 ksi", "tau_m": "39.5869 ksi", "endurance_gerber": "38.1887 ksi", "nf": 1.205399},
               rel_tol=5e-4, tol={"endurance_gerber": 2e-3, "nf": 2e-3},
               source="hand, data of Shigley 10e Example 10-4 (music wire 0.092 in, OD 9/16 in, 5-35 lbf, unpeened): "
                      "C = 5.1141, K_B = 1.28643, tau_a = 29.690 kpsi, tau_m = 39.587 kpsi, Ssu = 0.67*284.084 = "
                      "190.336, Sse = 35/(1 - (55/190.336)^2) = 38.189 kpsi, Gerber nf = 1.2054 (Zimmerli in kpsi "
                      "35/55; the rounded MPa values 241/379 used here shift Sse and nf by about 0.15 %)", kind="hand"),
        Golden({"wire_diameter": "3 mm", "mean_diameter": "24 mm", "force_max": "300 N", "force_min": "100 N",
                "tensile_strength": "1700 MPa", "shot_peened": True},
               {"tau_a": 265.3802, "tau_m": 530.7604, "ultimate_shear": 1139.0, "endurance_gerber": 510.1281,
                "nf": 1.259794}, rel_tol=2e-6,
               source="hand: C = 8, K_B = 34/29; tau_a = 1.172414*8*100*24/(pi*27) = 265.380 MPa; tau_m = 530.760; "
                      "Ssu = 1139; Sse = 398/(1 - (534/1139)^2) = 510.128; nf = 0.5*(1139/530.760)^2*(265.380/510.128)"
                      "*(-1 + sqrt(1 + (2*530.760*510.128/(1139*265.380))^2)) = 1.25979", kind="hand"),
    ],
)
def compression_spring_fatigue(wire_diameter, mean_diameter, force_max, force_min, tensile_strength, shot_peened):
    d, dm = wire_diameter, mean_diameter
    c = dm / d
    if c <= 1:
        raise RangeError("D must exceed d", field="mean_diameter")
    kb = (4 * c + 2) / (4 * c - 3)
    f = kb * 8 * dm / (math.pi * d ** 3)
    ta = f * (force_max - force_min) / 2
    tm = f * (force_max + force_min) / 2
    ssa, ssm = (398.0, 534.0) if shot_peened else (241.0, 379.0)
    ssu = 0.67 * tensile_strength
    if ssm >= ssu:
        raise RangeError("Zimmerli Ssm exceeds Ssu for this wire strength", fix="check tensile_strength",
                         field="tensile_strength")
    sse = ssa / (1 - (ssm / ssu) ** 2)
    nf = 0.5 * (ssu / tm) ** 2 * (ta / sse) * (-1 + math.sqrt(1 + (2 * tm * sse / (ssu * ta)) ** 2))
    return {"tau_a": ta, "tau_m": tm, "tau_max": ta + tm, "ultimate_shear": ssu, "endurance_gerber": sse, "nf": nf}


@calculator(
    id="spring_surge_frequency",
    title="Helical spring surge (natural) frequency",
    description="Fundamental critical (surge) frequency of a helical spring from its rate and the mass of the "
                "active coils, for both ends against flat plates or one end fixed and one free. Keep the forcing "
                "frequency well below it.",
    inputs=[D_WIRE, Input("mean_diameter", "mm", "mean coil diameter D", gt=0),
            Input("active_coils", "1", "active coils Na", gt=0.5, max=1000),
            Input("shear_modulus", "MPa", "shear modulus G", gt=0, max="120 GPa"),
            Input("density", "kg/m^3", "wire density (steel about 7800 kg/m^3)", gt=0, max=25000),
            Input("ends", description="end support", choices={"fixed_fixed": "both ends against flat plates",
                                                              "fixed_free": "one end fixed, the other free"},
                  default="fixed_fixed", default_note="most compression springs sit between two plates")],
    outputs=[Output("frequency", "Hz", "fundamental surge frequency"),
             Output("rate", "N/m", "spring rate k"),
             Output("active_mass", "kg", "mass of the active coils")],
    formula=[("m = pi^2 d^2 D Na rho / 4;  k = d^4 G/(8 D^3 Na)", SURGE),
             ("f = (1/2) sqrt(k/m) (fixed-fixed);  f = (1/4) sqrt(k/m) (fixed-free)", SURGE)],
    assumptions=["uniform coil mass, end coils excluded", "lowest mode"],
    citations=[SURGE],
    confidence="high",
    tags=["spring frequency", "surge", "natural frequency", "spring resonance", "valve spring"],
    golden=[
        Golden({"wire_diameter": "2 mm", "mean_diameter": "20 mm", "active_coils": 10, "shear_modulus": "79.3 GPa",
                "density": "7850 kg/m^3"}, {"frequency": 178.8450, "rate": 1982.5, "active_mass": 0.01549528},
               rel_tol=2e-6,
               source="hand: k = 1982.5 N/m; m = pi^2*(0.002^2)*0.02*10*7850/4 = 0.0154953 kg; f = 0.5*sqrt(1982.5/"
                      "0.0154953) = 178.845 Hz", kind="hand"),
        Golden({"wire_diameter": "2 mm", "mean_diameter": "20 mm", "active_coils": 10, "shear_modulus": "79.3 GPa",
                "density": "7850 kg/m^3", "ends": "fixed_free"}, {"frequency": 89.42252}, rel_tol=2e-6,
               source="hand: fixed-free -> half of 178.845 = 89.4225 Hz", kind="hand"),
    ],
)
def spring_surge_frequency(wire_diameter, mean_diameter, active_coils, shear_modulus, density, ends):
    d, dm = wire_diameter / 1000.0, mean_diameter / 1000.0
    k = d ** 4 * shear_modulus * 1e6 / (8 * dm ** 3 * active_coils)
    m = math.pi ** 2 * d ** 2 * dm * active_coils * density / 4
    f = (0.5 if ends == "fixed_fixed" else 0.25) * math.sqrt(k / m)
    return {"frequency": f, "rate": k, "active_mass": m}


@calculator(
    id="extension_spring_hook_stress",
    title="Extension spring: hook bending/torsion stresses, body stress, preferred initial tension",
    description="Stresses in a helical extension spring with machine hooks: bending at the hook (point A, radius "
                "r1), torsion at the hook bend (point B, radius r2), the body shear stress, and the preferred "
                "range of initial-tension stress for the spring index.",
    inputs=[D_WIRE, Input("mean_diameter", "mm", "mean coil diameter D", gt=0),
            Input("force", "N", "spring force F", gt=0),
            Input("hook_radius_a", "mm", "mean radius r1 of the hook (end loop) at A", gt=0),
            Input("hook_radius_b", "mm", "mean radius r2 of the hook bend at B", gt=0)],
    outputs=[Output("sigma_a", "MPa", "bending + axial stress at hook point A"),
             Output("tau_b", "MPa", "torsional stress at hook bend B"),
             Output("tau_body", "MPa", "body shear stress K_B 8 F D/(pi d^3)"),
             Output("initial_tension_stress_low", "MPa", "preferred initial-tension stress, lower limit"),
             Output("initial_tension_stress_high", "MPa", "preferred initial-tension stress, upper limit")],
    formula=[("(K)_A = (4 C1^2 - C1 - 1)/(4 C1 (C1 - 1)), C1 = 2 r1/d;  sigma_A = F [(K)_A 16 D/(pi d^3) + 4/(pi d^2)]",
              EXT),
             ("(K)_B = (4 C2 - 1)/(4 C2 - 4), C2 = 2 r2/d;  tau_B = (K)_B 8 F D/(pi d^3)", EXT),
             ("tau_i = 231 / exp(0.105 C) +/- 6.9 (4 - (C - 3)/6.5) MPa", EXT)],
    assumptions=["machine (full) loop hooks", "static load", "C between about 4 and 12 for the initial-tension fit"],
    citations=[EXT],
    confidence="high",
    tags=["extension spring", "hook stress", "initial tension", "tension spring", "spring hook"],
    golden=[
        Golden({"wire_diameter": "1 mm", "mean_diameter": "8 mm", "force": "20 N", "hook_radius_a": "4 mm",
                "hook_radius_b": "2.5 mm"},
               {"sigma_a": 924.0081, "tau_b": 483.8310, "tau_body": 477.6844, "initial_tension_stress_low": 77.43282,
                "initial_tension_stress_high": 122.0174}, rel_tol=2e-6,
               source="hand: C1 = 8, (K)A = 247/224 = 1.102679; sigma_A = 20*(1.102679*128/pi + 4/pi) = 924.008 MPa; "
                      "C2 = 5, (K)B = 19/16; tau_B = 1.1875*8*20*8/pi = 483.831; C = 8, K_B = 34/29, tau = 477.684; "
                      "tau_i = 231/exp(0.84) = 99.725 +/- 6.9*(4 - 5/6.5) = 22.292 -> 77.433..122.017 MPa", kind="hand"),
        Golden({"wire_diameter": "2 mm", "mean_diameter": "16 mm", "force": "50 N", "hook_radius_a": "8 mm",
                "hook_radius_b": "4 mm"},
               {"sigma_a": 577.5051, "tau_b": 318.3099}, rel_tol=2e-6,
               source="hand: C1 = 8, (K)A = 1.102679; sigma_A = 50*(1.102679*16*16/(pi*8) + 4/(pi*4)) = 577.505 MPa; "
                      "C2 = 4, (K)B = 15/12 = 1.25; tau_B = 1.25*8*50*16/(pi*8) = 318.310 MPa", kind="hand"),
    ],
)
def extension_spring_hook_stress(wire_diameter, mean_diameter, force, hook_radius_a, hook_radius_b):
    d, dm, f = wire_diameter, mean_diameter, force
    c = dm / d
    if c <= 1:
        raise RangeError("D must exceed d", field="mean_diameter")
    c1, c2 = 2 * hook_radius_a / d, 2 * hook_radius_b / d
    if c1 <= 1 or c2 <= 1:
        raise RangeError("hook radii must exceed d/2", field="hook_radius_a")
    ka = (4 * c1 ** 2 - c1 - 1) / (4 * c1 * (c1 - 1))
    kbh = (4 * c2 - 1) / (4 * c2 - 4)
    kb = (4 * c + 2) / (4 * c - 3)
    mid = 231.0 / math.exp(0.105 * c)
    half = 6.9 * (4 - (c - 3) / 6.5)
    out = {"sigma_a": f * (ka * 16 * dm / (math.pi * d ** 3) + 4 / (math.pi * d ** 2)),
           "tau_b": kbh * 8 * f * dm / (math.pi * d ** 3), "tau_body": kb * 8 * f * dm / (math.pi * d ** 3),
           "initial_tension_stress_low": mid - half, "initial_tension_stress_high": mid + half}
    w = _index_warning(c)
    if w:
        out["_warnings"] = w
    return out


@calculator(
    id="torsion_spring_rate_stress",
    title="Helical torsion spring: angular rate, windup angle, bending stress, loaded coil diameter",
    description="Round-wire helical torsion spring: active turns including the straight end legs, angular rate "
                "per turn k' = d^4 E/(10.8 D Na), windup for a moment, inner-fibre bending stress with Ki, and the "
                "reduced coil inside diameter under load (pin clearance check).",
    inputs=[D_WIRE, Input("mean_diameter", "mm", "mean coil diameter D", gt=0),
            Input("body_turns", "1", "number of body turns Nb", gt=0.5, max=1000),
            Input("leg_length_1", "mm", "length of end leg 1", default="0 mm", default_note="legs ignored", min=0),
            Input("leg_length_2", "mm", "length of end leg 2", default="0 mm", default_note="legs ignored", min=0),
            Input("youngs_modulus", "MPa", "Young's modulus E of the wire", gt=0, max="450 GPa"),
            Input("moment", "N*m", "applied moment M", gt=0)],
    outputs=[Output("active_turns", "1", "Na = Nb + (l1 + l2)/(3 pi D)"),
             Output("rate_per_turn", "N*m", "angular rate k' (moment per turn)"),
             Output("windup_turns", "1", "angular deflection in turns"),
             Output("windup_angle", "deg", "angular deflection"),
             Output("bending_stress", "MPa", "inner-fibre bending stress Ki 32 M/(pi d^3)"),
             Output("ki", "1", "inner-fibre correction Ki = (4C^2 - C - 1)/(4C(C - 1))"),
             Output("coil_inner_diameter_loaded", "mm", "coil inside diameter under load D' - d, D' = Nb D/(Nb + theta)")],
    formula=[("Na = Nb + (l1 + l2)/(3 pi D);  k' = d^4 E / (10.8 D Na)", TORS),
             ("sigma = Ki 32 M/(pi d^3);  Ki = (4C^2 - C - 1)/(4C (C - 1))", TORS),
             ("D' = Nb D / (Nb + theta_turns)", TORS)],
    assumptions=["load winds the coil up (closes it)", "end legs straight, uniform bending",
                 "10.8 includes the empirical coil-friction allowance of Shigley"],
    citations=[TORS],
    confidence="high",
    tags=["torsion spring", "angular rate", "spring torque", "windup", "clothespin", "hinge spring"],
    golden=[
        Golden({"wire_diameter": "2 mm", "mean_diameter": "16 mm", "body_turns": 5, "leg_length_1": "20 mm",
                "leg_length_2": "20 mm", "youngs_modulus": "196.5 GPa", "moment": "1 N*m"},
               {"active_turns": 5.265258, "rate_per_turn": 3.455565, "windup_turns": 0.2893882,
                "windup_angle": 104.1798, "bending_stress": 1403.974, "coil_inner_diameter_loaded": 13.12462},
               rel_tol=2e-6,
               source="hand: Na = 5 + 40/(3*pi*16) = 5.265258; k' = 2^4*196500/(10.8*16*5.265258) = 3455.565 N*mm/turn; "
                      "theta = 1000/3455.565 = 0.289388 turn = 104.180 deg; C = 8, Ki = 247/224 = 1.102679; sigma = "
                      "1.102679*32*1000/(pi*8) = 1403.97 MPa; D' = 5*16/5.289388 = 15.12462 -> ID 13.12462 mm",
               kind="hand"),
        Golden({"wire_diameter": "1 mm", "mean_diameter": "10 mm", "body_turns": 10, "youngs_modulus": "200 GPa",
                "moment": "0.1 N*m"},
               {"active_turns": 10.0, "rate_per_turn": 0.1851852, "windup_turns": 0.54, "bending_stress": 1100.645},
               rel_tol=2e-6,
               source="hand: Na = 10; k' = 1*200000/(10.8*10*10) = 185.1852 N*mm/turn = 0.1851852 N*m; theta = "
                      "100/185.1852 = 0.54 turn; C = 10, Ki = 389/360 = 1.080556; sigma = 1.080556*32*100/pi = "
                      "1100.645 MPa", kind="hand"),
    ],
)
def torsion_spring_rate_stress(wire_diameter, mean_diameter, body_turns, leg_length_1, leg_length_2,
                               youngs_modulus, moment):
    d, dm = wire_diameter, mean_diameter
    c = dm / d
    if c <= 1:
        raise RangeError("D must exceed d", field="mean_diameter")
    na = body_turns + (leg_length_1 + leg_length_2) / (3 * math.pi * dm)
    kp = d ** 4 * youngs_modulus / (10.8 * dm * na)            # N*mm per turn
    m = moment * 1000.0                                         # N*mm
    theta = m / kp
    ki = (4 * c * c - c - 1) / (4 * c * (c - 1))
    dprime = body_turns * dm / (body_turns + theta)
    out = {"active_turns": na, "rate_per_turn": kp / 1000.0, "windup_turns": theta, "windup_angle": theta * 360.0,
           "bending_stress": ki * 32 * m / (math.pi * d ** 3), "ki": ki, "coil_inner_diameter_loaded": dprime - d}
    w = _index_warning(c)
    if w:
        out["_warnings"] = w
    return out
