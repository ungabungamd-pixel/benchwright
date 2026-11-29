"""Linear-elastic fracture mechanics: stress intensity factor K for common through-crack geometries, critical
crack size / stress, Irwin plastic zone, ASTM E399 plane-strain size validity, C(T) and SE(B) specimen K, and
Paris-law fatigue crack growth life (closed form or numerical integration with a finite-width geometry factor).
"""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, InputError, Output, RangeError, calculator, convert, get_table

from ._refs import (ANDERSON3, ASTM_E399, BROWN_SRAWLEY1966, FEDDERSEN1966, IRWIN1960, PARIS1963, TADA3,
                    bisect_log, cite, shig6, simpson)

SNEDDON1946 = ("I. N. Sneddon, The distribution of stress in the neighbourhood of a crack in an elastic solid, "
               "Proceedings of the Royal Society of London A 187, 229-260 (1946)")

GEOMETRIES = {
    "center_crack_infinite": "through crack of length 2a in an infinite plate, beta = 1",
    "center_crack_finite_width": "central through crack 2a in a plate of width W: beta = (1 - 0.025 L^2 + "
                                 "0.06 L^4) sqrt(sec(pi L/2)), L = 2a/W",
    "edge_crack_semi_infinite": "edge crack of depth a in a semi-infinite plate, beta = 1.12",
    "edge_crack_finite_width": "single edge crack depth a in a plate of width W (a/W <= 0.6): "
                               "beta = 1.12 - 0.231(a/W) + 10.55(a/W)^2 - 21.72(a/W)^3 + 30.39(a/W)^4",
    "double_edge_crack_finite_width": "two opposite edge cracks, each depth a, plate width W: "
                                      "beta = (1.122 - 0.561 L - 0.205 L^2 + 0.471 L^3 - 0.190 L^4)/sqrt(1 - L), "
                                      "L = 2a/W",
    "embedded_penny_crack": "circular (penny) crack of radius a in an infinite body, beta = 2/pi",
}
GEOM_LIMIT = {"center_crack_finite_width": 0.95, "edge_crack_finite_width": 0.6,
              "double_edge_crack_finite_width": 0.95}
K_CITES = [cite(ANDERSON3, "Ch. 2 (stress intensity solutions for through cracks; K = beta sigma sqrt(pi a))"),
           cite(TADA3, "center-cracked and double-edge-cracked strips in tension (finite-width corrections)"),
           cite(BROWN_SRAWLEY1966, "single-edge-cracked strip polynomial, a/W <= 0.6"),
           cite(FEDDERSEN1966, "secant finite-width correction for the center crack"),
           cite(SNEDDON1946, "penny-shaped crack, K = (2/pi) sigma sqrt(pi a)")]


def beta_of(geometry: str, a: float, width: float | None, beta_user: float | None = None) -> float:
    """Geometry factor beta (K = beta sigma sqrt(pi a)); a and width in the same unit."""
    if geometry == "user_beta":
        return beta_user
    if geometry == "center_crack_infinite":
        return 1.0
    if geometry == "edge_crack_semi_infinite":
        return 1.12
    if geometry == "embedded_penny_crack":
        return 2.0 / math.pi
    if width is None:
        raise InputError(f"geometry {geometry!r} needs the plate width", field="width",
                         fix="pass width (total plate width W), e.g. '50 mm'")
    if geometry == "center_crack_finite_width":
        lam = 2.0 * a / width
        if lam > GEOM_LIMIT[geometry]:
            raise RangeError(f"2a/W = {lam:.4g} > 0.95: the crack nearly severs the plate", fix="check a and W")
        return (1.0 - 0.025 * lam ** 2 + 0.06 * lam ** 4) * math.sqrt(1.0 / math.cos(math.pi * lam / 2.0))
    if geometry == "edge_crack_finite_width":
        al = a / width
        if al > GEOM_LIMIT[geometry]:
            raise RangeError(f"a/W = {al:.4g} > 0.6, outside the edge-crack polynomial", fix="check a and W")
        return 1.12 - 0.231 * al + 10.55 * al ** 2 - 21.72 * al ** 3 + 30.39 * al ** 4
    lam = 2.0 * a / width
    if lam > GEOM_LIMIT[geometry]:
        raise RangeError(f"2a/W = {lam:.4g} > 0.95: the cracks nearly sever the plate", fix="check a and W")
    return (1.122 - 0.561 * lam - 0.205 * lam ** 2 + 0.471 * lam ** 3 - 0.190 * lam ** 4) / math.sqrt(1.0 - lam)


def _geometry_input(default=None):
    ch = dict(GEOMETRIES)
    ch["user_beta"] = "use the geometry factor beta you supply"
    if default:
        return Input("geometry", description="crack geometry", choices=ch, default=default,
                     default_note="constant geometry factor beta (Shigley 8e Ex. 6-1 approach)")
    return Input("geometry", description="crack geometry", choices=ch)


# --------------------------------------------------------------------------------------------------------
# 1) stress intensity factor
# --------------------------------------------------------------------------------------------------------
@calculator(
    id="stress_intensity_factor",
    title="Stress intensity factor K_I = beta sigma sqrt(pi a) for common crack geometries",
    description="Mode-I stress intensity factor of a crack under remote tension: center crack (infinite or "
                "finite-width plate), edge crack (semi-infinite or finite width), double edge cracks, embedded "
                "penny crack, or a user geometry factor. Optional fracture toughness gives the fracture safety "
                "factor KIc/K.",
    inputs=[
        _geometry_input(),
        Input("stress", "MPa", "remote (gross-section) tensile stress perpendicular to the crack", gt=0),
        Input("crack_length", "m", "crack size a: HALF-length of a center crack, depth of an edge crack, radius "
              "of a penny crack", gt=0),
        Input("width", "m", "total plate width W (finite-width geometries)", optional=True, gt=0),
        Input("beta", "1", "geometry factor (geometry user_beta)", optional=True, gt=0, max=10),
        Input("k_ic", "MPa*m^0.5", "fracture toughness for the safety factor (optional)", optional=True, gt=0),
    ],
    outputs=[Output("k_i", "MPa*m^0.5", "stress intensity factor K_I"),
             Output("beta_used", "1", "geometry factor beta", sig=5),
             Output("fracture_safety_factor", "1", "KIc / K_I (0 if k_ic not given)", sig=4)],
    formula=["K_I = beta sigma sqrt(pi a)"] + [f"{k}: {v}" for k, v in GEOMETRIES.items()],
    assumptions=["linear-elastic fracture mechanics (small-scale yielding)", "mode I, uniform remote tension",
                 "through-thickness cracks in plates (except the penny crack)"],
    citations=K_CITES + [shig6("Sec. 6-6, Eq. (6-4) (stress intensity range with beta)")],
    confidence="medium",
    accuracy="finite-width corrections within about 1% of exact solutions in their ranges (as recalled from "
             "Tada et al.)",
    notes=["The finite-width correction formulas are recorded from memory and checked by their limits "
           "(beta -> 1 or 1.12 as the crack becomes small; the double-edge formula -> 2/pi numerator as L -> 1), "
           "hence 'medium'."],
    tags=["fracture mechanics", "stress intensity factor", "k", "kic", "crack", "lefm", "edge crack",
          "center crack", "geometry factor"],
    golden=[
        Golden({"geometry": "center_crack_infinite", "stress": "100 MPa", "crack_length": "10 mm"},
               {"k_i": 17.724539}, rel_tol=1e-7,
               source="hand: K = 100*sqrt(pi*0.01) = 100*0.1772454 = 17.72454 MPa sqrt(m)", kind="hand"),
        Golden({"geometry": "edge_crack_semi_infinite", "stress": "100 MPa", "crack_length": "10 mm"},
               {"k_i": 19.851483}, rel_tol=1e-7, source="hand: K = 1.12*17.724539 = 19.851483", kind="hand"),
        Golden({"geometry": "edge_crack_finite_width", "stress": "100 MPa", "crack_length": "10 mm",
                "width": "50 mm"}, {"beta_used": 1.370664}, rel_tol=1e-7,
               source="hand: a/W = 0.2: 1.12 - 0.0462 + 0.422 - 0.17376 + 0.048624 = 1.370664", kind="hand"),
        Golden({"geometry": "center_crack_finite_width", "stress": "100 MPa", "crack_length": "25 mm",
                "width": "100 mm"}, {"beta_used": 1.186234}, rel_tol=1e-6,
               source="hand: L = 0.5: (1 - 0.00625 + 0.00375)*sqrt(sec(pi/4)) = 0.9975*1.189207 = 1.186234",
               kind="hand"),
        Golden({"geometry": "user_beta", "beta": 1.07, "stress": "115.2 ksi", "crack_length": "0.112 in",
                "k_ic": "73 ksi*in^0.5"}, {"k_i": "73.0 ksi*in^0.5", "fracture_safety_factor": 1.0}, rel_tol=4e-3,
               source="Shigley 8e Example 6-1: a_f = 0.112 in makes K = 1.07(115.2)sqrt(pi a_f) = KIc = 73 "
                      "kpsi sqrt(in)", kind="published"),
        Golden({"geometry": "edge_crack_finite_width", "stress": "100 MPa", "crack_length": "10 mm"},
               raises="InputError", source="finite-width geometry without width", kind="hand"),
    ],
)
def stress_intensity_factor(geometry, stress, crack_length, width, beta, k_ic):
    if geometry == "user_beta" and beta is None:
        raise InputError("geometry 'user_beta' needs beta", field="beta", fix="pass beta, e.g. 1.12")
    b = beta_of(geometry, crack_length, width, beta)
    k = b * stress * math.sqrt(math.pi * crack_length)
    w = []
    n = 0.0
    if k_ic is not None:
        n = k_ic / k
        if n < 1:
            w.append("K_I > KIc: fracture predicted")
    return {"k_i": k, "beta_used": b, "fracture_safety_factor": n, "_warnings": w}


# --------------------------------------------------------------------------------------------------------
# 2) critical crack size / stress
# --------------------------------------------------------------------------------------------------------
@calculator(
    id="critical_crack_size",
    title="Critical crack length or critical stress for fracture (K = KIc)",
    description="Crack size at which a part fractures under a given stress, or the fracture stress for a given "
                "crack, from K_I = beta sigma sqrt(pi a) = KIc. Give KIc from test data or a certified source; the "
                "table fatigue_fracture.fracture_toughness_kic is UNVERIFIED and is used only with "
                "include_unverified=true.",
    inputs=[
        Input("k_ic", "MPa*m^0.5", "plane-strain fracture toughness KIc", optional=True, gt=0),
        Input("material", description="material row of fatigue_fracture.fracture_toughness_kic (instead of k_ic); "
              "that table is UNVERIFIED (from memory, not checked), so rows are refused unless "
              "include_unverified=true", table="fatigue_fracture.fracture_toughness_kic", optional=True,
              example=""),   # no example: every row is UNVERIFIED, do not advertise one
        Input("beta", "1", "geometry factor beta (e.g. 1.0 center crack, 1.12 edge crack)", gt=0, max=10),
        Input("stress", "MPa", "applied tensile stress (to get the critical crack length)", optional=True, gt=0),
        Input("crack_length", "m", "crack size a (to get the critical stress)", optional=True, gt=0),
    ],
    outputs=[Output("crack_length_critical", "mm", "critical crack size a_c (or the given a)"),
             Output("stress_critical", "MPa", "fracture stress sigma_c (or the given stress)"),
             Output("k_ic_used", "MPa*m^0.5", "fracture toughness used")],
    formula=["a_c = (1/pi) (KIc / (beta sigma))^2", "sigma_c = KIc / (beta sqrt(pi a))"],
    assumptions=["LEFM valid (plastic zone small compared with a and the ligament)", "beta constant over the "
                 "crack length considered (for finite width iterate beta with stress_intensity_factor)"],
    constraints=[Constraint.exactly(1, ["k_ic", "material"]), Constraint.exactly(1, ["stress", "crack_length"])],
    citations=[shig6("Example 6-1, pp. 273-274 (final crack length from KIc)"),
               cite(ANDERSON3, "Ch. 2 (K-based fracture criterion K_I = K_Ic)")],
    confidence="high",
    tags=["fracture mechanics", "critical crack length", "critical crack size", "kic", "fracture toughness",
          "residual strength", "crack", "damage tolerance"],
    golden=[
        Golden({"k_ic": "73 ksi*in^0.5", "beta": 1.0, "stress": "115.2 ksi"}, {"crack_length_critical": "0.1278 in"},
               rel_tol=5e-4, source="Shigley 8e Example 6-1: a_f = (1/pi)(73/115.2)^2 = 0.1278 in", kind="published"),
        Golden({"k_ic": "73 ksi*in^0.5", "beta": 1.07, "stress": "115.2 ksi"}, {"crack_length_critical": "0.112 in"},
               rel_tol=4e-3, source="Shigley 8e Example 6-1: with beta = 1.07, a_f = 0.112 in", kind="published"),
        Golden({"k_ic": "100 MPa*m^0.5", "beta": 1.12, "stress": "500 MPa"},
               {"crack_length_critical": 10.150188, "k_ic_used": 100.0}, rel_tol=1e-6,
               source="hand: a_c = (1/pi)(100/(1.12*500))^2 = 0.03188776/pi = 0.010150188 m = 10.150188 mm",
               kind="hand"),
        Golden({"material": "steel_4340_sy860", "beta": 1.12, "stress": "500 MPa"}, raises="InputError",
               source="the KIc table is UNVERIFIED: its rows are refused by default (include_unverified=false)",
               kind="hand"),
        Golden({"k_ic": "50 MPa*m^0.5", "beta": 1.0, "crack_length": "10 mm"}, {"stress_critical": 282.0948},
               rel_tol=1e-6, source="hand: sigma_c = 50/sqrt(pi*0.01) = 50/0.1772454 = 282.0948 MPa", kind="hand"),
    ],
)
def critical_crack_size(k_ic, material, beta, stress, crack_length):
    warn = []
    if k_ic is not None:
        k = k_ic
    else:
        # input validation only lets an UNVERIFIED row through when the caller passed include_unverified=true,
        # so the body may read it; say so loudly in the result
        k = get_table("fatigue_fracture.fracture_toughness_kic").value("kic_si", {"material": material},
                                                                       include_unverified=True)
        warn.append(f"KIc = {k:g} MPa*sqrt(m) is from an UNVERIFIED table row ({material}, transcribed from memory "
                    "of Shigley Table 5-1, not checked): confirm it against test data or a certified source")
    if stress is not None:
        a_c = (k / (beta * stress)) ** 2 / math.pi
        return {"crack_length_critical": convert(a_c, "m", "mm"), "stress_critical": stress, "k_ic_used": k,
                "_warnings": warn}
    s_c = k / (beta * math.sqrt(math.pi * crack_length))
    return {"crack_length_critical": convert(crack_length, "m", "mm"), "stress_critical": s_c, "k_ic_used": k,
            "_warnings": warn}


# --------------------------------------------------------------------------------------------------------
# 3) plastic zone
# --------------------------------------------------------------------------------------------------------
@calculator(
    id="crack_tip_plastic_zone",
    title="Crack-tip plastic zone size (Irwin) and ASTM E399 plane-strain size requirement",
    description="Irwin first-order plastic zone radius r_y for plane stress and plane strain, the Irwin "
                "plane-stress plastic zone size 2 r_y, and the ASTM E399 minimum specimen dimension "
                "2.5 (K/sigma_ys)^2 for a valid plane-strain KIc.",
    inputs=[Input("k", "MPa*m^0.5", "stress intensity factor K (or KIc)", gt=0),
            Input("sigma_ys", "MPa", "0.2% offset yield strength", gt=0)],
    outputs=[Output("r_y_plane_stress", "mm", "r_y = (1/(2 pi)) (K/sigma_ys)^2"),
             Output("plastic_zone_plane_stress", "mm", "Irwin plastic zone size 2 r_y = (1/pi) (K/sigma_ys)^2"),
             Output("r_y_plane_strain", "mm", "r_y = (1/(6 pi)) (K/sigma_ys)^2"),
             Output("e399_min_size", "mm", "ASTM E399 minimum a, B and (W - a): 2.5 (K/sigma_ys)^2")],
    formula=["r_y(plane stress) = (1/(2 pi)) (K/sigma_ys)^2;  2 r_y = (1/pi)(K/sigma_ys)^2",
             "r_y(plane strain) = (1/(6 pi)) (K/sigma_ys)^2",
             ("a, B, W - a >= 2.5 (KQ/sigma_ys)^2", cite(ASTM_E399, "size requirement for a valid KIc"))],
    assumptions=["small-scale yielding", "elastic-perfectly plastic material at sigma_ys",
                 "the plane-strain factor 1/(6 pi) is Irwin's estimate (constraint raises the yield stress)"],
    citations=[cite(IRWIN1960, "plastic zone correction"),
               cite(ANDERSON3, "Sec. 2.8 (crack-tip plasticity; Irwin approach)")],
    confidence="high",
    tags=["fracture mechanics", "plastic zone", "irwin", "crack tip", "small scale yielding", "astm e399",
          "plane strain", "plane stress"],
    golden=[
        Golden({"k": "50 MPa*m^0.5", "sigma_ys": "500 MPa"},
               {"r_y_plane_stress": 1.591549, "plastic_zone_plane_stress": 3.183099, "r_y_plane_strain": 0.530516,
                "e399_min_size": 25.0}, rel_tol=1e-6,
               source="hand: (K/sigma)^2 = 0.01 m; 0.01/(2 pi) = 1.591549 mm; 0.01/pi = 3.183099 mm; "
                      "0.01/(6 pi) = 0.530516 mm; 2.5*0.01 = 25 mm", kind="hand"),
        Golden({"k": "99 MPa*m^0.5", "sigma_ys": "860 MPa"}, {"e399_min_size": 33.12939}, rel_tol=1e-6,
               source="hand: 2.5*(99/860)^2 = 2.5*0.01325176 = 0.03312939 m = 33.12939 mm", kind="hand"),
    ],
)
def crack_tip_plastic_zone(k, sigma_ys):
    q = (k / sigma_ys) ** 2
    mm = lambda x: convert(x, "m", "mm")  # noqa: E731
    return {"r_y_plane_stress": mm(q / (2 * math.pi)), "plastic_zone_plane_stress": mm(q / math.pi),
            "r_y_plane_strain": mm(q / (6 * math.pi)), "e399_min_size": mm(2.5 * q)}


# --------------------------------------------------------------------------------------------------------
# 4) ASTM E399 validity
# --------------------------------------------------------------------------------------------------------
@calculator(
    id="kic_validity_astm_e399",
    title="ASTM E399 plane-strain validity check of a fracture toughness test (size criterion)",
    description="Checks the ASTM E399 size requirement a, B, (W - a) >= 2.5 (KQ/sigma_ys)^2 for a candidate "
                "toughness KQ to qualify as a valid plane-strain KIc.",
    inputs=[Input("k_q", "MPa*m^0.5", "candidate (conditional) toughness KQ", gt=0),
            Input("sigma_ys", "MPa", "0.2% offset yield strength at the test temperature", gt=0),
            Input("thickness", "m", "specimen thickness B", gt=0),
            Input("crack_length", "m", "crack length a", gt=0),
            Input("width", "m", "specimen width W", gt=0)],
    outputs=[Output("required_size", "mm", "2.5 (KQ/sigma_ys)^2"),
             Output("valid", "bool", "true if a, B and W - a all meet the size requirement"),
             Output("limiting_dimension", "text", "the smallest of a, B, W - a"),
             Output("size_ratio", "1", "smallest dimension / required size (>= 1 is valid)", sig=4)],
    formula=["required = 2.5 (KQ/sigma_ys)^2", "valid if min(a, B, W - a) >= required"],
    assumptions=["only the size criterion is checked; the other E399 conditions (Pmax/PQ <= 1.10, "
                 "0.45 <= a/W <= 0.55, precrack rules) must be checked separately"],
    constraints=[Constraint("crack_length < width", lambda v: v["crack_length"] < v["width"],
                            fix="the crack must be shorter than the specimen width")],
    citations=[cite(ASTM_E399, "size requirement 2.5 (KQ/sigma_ys)^2")],
    confidence="high",
    tags=["fracture toughness", "astm e399", "kic", "plane strain", "validity", "specimen size", "test"],
    golden=[
        Golden({"k_q": "50 MPa*m^0.5", "sigma_ys": "500 MPa", "thickness": "30 mm", "crack_length": "26 mm",
                "width": "52 mm"}, {"required_size": 25.0, "valid": True, "size_ratio": 1.04}, rel_tol=1e-9,
               source="hand: 2.5*(50/500)^2 = 0.025 m = 25 mm; min(26, 30, 26) = 26 mm >= 25; 26/25 = 1.04",
               kind="hand"),
        Golden({"k_q": "60 MPa*m^0.5", "sigma_ys": "500 MPa", "thickness": "20 mm", "crack_length": "26 mm",
                "width": "52 mm"}, {"required_size": 36.0, "valid": False, "limiting_dimension": "thickness B"},
               rel_tol=1e-9, source="hand: 2.5*(60/500)^2 = 0.036 m = 36 mm > B = 20 mm -> not valid", kind="hand"),
    ],
)
def kic_validity_astm_e399(k_q, sigma_ys, thickness, crack_length, width):
    req = 2.5 * (k_q / sigma_ys) ** 2
    dims = {"crack length a": crack_length, "thickness B": thickness, "ligament W - a": width - crack_length}
    name = min(dims, key=dims.get)
    return {"required_size": convert(req, "m", "mm"), "valid": dims[name] >= req, "limiting_dimension": name,
            "size_ratio": dims[name] / req}


# --------------------------------------------------------------------------------------------------------
# 5) specimen K (C(T), SE(B))
# --------------------------------------------------------------------------------------------------------
def f_ct(al):
    return (2 + al) * (0.886 + 4.64 * al - 13.32 * al ** 2 + 14.72 * al ** 3 - 5.6 * al ** 4) / (1 - al) ** 1.5


def f_seb(al):
    return 3 * math.sqrt(al) * (1.99 - al * (1 - al) * (2.15 - 3.93 * al + 2.7 * al ** 2)) / (
        2 * (1 + 2 * al) * (1 - al) ** 1.5)


@calculator(
    id="fracture_specimen_k_e399",
    title="Stress intensity of ASTM E399 compact tension C(T) and three-point bend SE(B) specimens",
    description="K for a compact tension specimen, K = P/(B sqrt(W)) f(a/W), or a single-edge-notch bend "
                "specimen with span S = 4W, K = P S/(B W^1.5) f(a/W), with the ASTM E399 geometry functions.",
    inputs=[Input("specimen", description="specimen type",
                  choices={"compact_tension": "C(T) compact tension specimen",
                           "single_edge_bend": "SE(B) three-point bend specimen, span S = 4W"}),
            Input("load", "N", "applied load P", gt=0),
            Input("thickness", "m", "specimen thickness B", gt=0),
            Input("width", "m", "specimen width W", gt=0),
            Input("crack_length", "m", "crack length a", gt=0)],
    outputs=[Output("k", "MPa*m^0.5", "stress intensity factor"),
             Output("f_geometry", "1", "geometry function f(a/W)", sig=5),
             Output("a_over_w", "1", "a/W", sig=4)],
    formula=["C(T): K = P/(B sqrt(W)) f, f = (2 + x)(0.886 + 4.64x - 13.32x^2 + 14.72x^3 - 5.6x^4)/(1 - x)^1.5",
             "SE(B), S = 4W: K = P S/(B W^1.5) f, f = 3 sqrt(x)[1.99 - x(1 - x)(2.15 - 3.93x + 2.7x^2)]/"
             "(2(1 + 2x)(1 - x)^1.5)", "x = a/W"],
    assumptions=["standard E399 proportions (C(T) W = 2B, SE(B) S = 4W)", "linear-elastic",
                 "E399 testing requires 0.45 <= a/W <= 0.55"],
    citations=[cite(ASTM_E399, "annexes for the SE(B) and C(T) specimens: stress intensity expressions")],
    confidence="medium",
    accuracy="standard expressions; recorded from memory and checked against the commonly quoted f(0.5) values "
             "(C(T) 9.66, SE(B) 2.66)",
    tags=["fracture toughness", "astm e399", "compact tension", "ct specimen", "three point bend", "senb",
          "specimen", "kq"],
    golden=[
        Golden({"specimen": "compact_tension", "load": "10 kN", "thickness": "25 mm", "width": "50 mm",
                "crack_length": "25 mm"}, {"f_geometry": 9.659079, "k": 17.278685}, rel_tol=1e-6,
               source="hand: x = 0.5: f = 2.5*(0.886 + 2.32 - 3.33 + 1.84 - 0.35)/0.5^1.5 = 2.5*1.366/0.3535534 = "
                      "9.659079; K = 10000/(0.025*sqrt(0.05))*9.659079 Pa sqrt(m) = 17.278685 MPa sqrt(m)",
               kind="hand"),
        Golden({"specimen": "single_edge_bend", "load": "5 kN", "thickness": "25 mm", "width": "50 mm",
                "crack_length": "25 mm"}, {"f_geometry": 2.6625, "k": 9.52565}, rel_tol=1e-5,
               source="hand: x = 0.5: f = 3*0.7071068*(1.99 - 0.25*0.86)/(2*2*0.3535534) = 2.6625; "
                      "K = 5000*0.2/(0.025*0.05^1.5)*2.6625 = 9.52565 MPa sqrt(m)", kind="hand"),
        Golden({"specimen": "compact_tension", "load": "10 kN", "thickness": "25 mm", "width": "50 mm",
                "crack_length": "5 mm"}, raises="RangeError", source="a/W = 0.1 < 0.2: outside the expression",
               kind="hand"),
    ],
)
def fracture_specimen_k_e399(specimen, load, thickness, width, crack_length):
    al = crack_length / width
    if not 0.2 <= al <= 0.8:
        raise RangeError(f"a/W = {al:.4g} is outside 0.2-0.8", fix="E399 specimens use 0.45 <= a/W <= 0.55")
    w = []
    if not 0.45 <= al <= 0.55:
        w.append("a/W outside 0.45-0.55: not a valid E399 test geometry (K expression still applies)")
    if specimen == "compact_tension":
        f = f_ct(al)
        k_si = load / (thickness * math.sqrt(width)) * f
    else:
        f = f_seb(al)
        k_si = load * 4.0 * width / (thickness * width ** 1.5) * f
    return {"k": convert(k_si, "Pa*m^0.5", "MPa*m^0.5"), "f_geometry": f, "a_over_w": al, "_warnings": w}


# --------------------------------------------------------------------------------------------------------
# 6) Paris-law crack growth life
# --------------------------------------------------------------------------------------------------------
C_UNITS = {"si": "C in (m/cycle)/(MPa*sqrt(m))^m", "us": "C in (in/cycle)/(ksi*sqrt(in))^m"}


@calculator(
    id="paris_crack_growth_life",
    title="Fatigue crack growth life by the Paris law da/dN = C (dK)^m",
    description="Cycles to grow a crack from a_initial to a_final (or to the critical size set by KIc) under a "
                "constant stress range, with a constant geometry factor (closed form) or a finite-width edge / "
                "center crack geometry factor (numerical integration). C and m from the table of steels "
                "(Barsom & Rolfe) or user values.",
    inputs=[
        Input("material_class", description="steel class for conservative C and m (instead of c_paris/m_paris)",
              table="fatigue_fracture.paris_constants_steels", optional=True),
        Input("c_paris", "1", "Paris coefficient C (units set by c_units)", optional=True, gt=0),
        Input("m_paris", "1", "Paris exponent m", optional=True, min=1.5, max=8),
        Input("c_units", description="unit system of C", choices=C_UNITS, default="si",
              default_note="SI: m/cycle with MPa*sqrt(m)"),
        Input("delta_sigma", "MPa", "nominal stress range sigma_max - sigma_min (uncracked section)", gt=0),
        Input("sigma_max", "MPa", "maximum stress, used with KIc for the final crack (default = delta_sigma, R = 0)",
              optional=True, gt=0),
        Input("geometry", description="geometry factor model",
              choices={"constant_beta": "constant beta (give beta)",
                       "edge_crack_finite_width": "single edge crack, beta(a/W) polynomial (give width)",
                       "center_crack_finite_width": "center crack 2a, Tada finite-width beta (give width)"},
              default="constant_beta", default_note="constant beta as in Shigley 8e Example 6-1"),
        Input("beta", "1", "constant geometry factor (geometry constant_beta)", optional=True, gt=0, max=10),
        Input("width", "m", "plate width W (finite-width geometries)", optional=True, gt=0),
        Input("a_initial", "m", "initial crack size a_i (half-length for a center crack)", gt=0),
        Input("a_final", "m", "final crack size a_f (omit to use the critical size from k_ic)", optional=True, gt=0),
        Input("k_ic", "MPa*m^0.5", "fracture toughness for the critical crack size", optional=True, gt=0),
    ],
    outputs=[Output("cycles", "1", "cycles to grow the crack from a_i to a_f"),
             Output("a_final_used", "mm", "final crack size used"),
             Output("delta_k_initial", "MPa*m^0.5", "stress intensity range at a_i"),
             Output("delta_k_final", "MPa*m^0.5", "stress intensity range at a_f"),
             Output("dadn_initial", "mm", "crack growth per cycle at a_i (mm per cycle)", sig=4)],
    formula=["dK = beta dsigma sqrt(pi a)   (Eq. 6-4);  da/dN = C dK^m   (Eq. 6-5)",
             "N = integral_ai^af da / (C (beta dsigma sqrt(pi a))^m)   (Eq. 6-6)",
             "constant beta, m != 2: N = (af^(1-m/2) - ai^(1-m/2)) / (C (beta dsigma sqrt(pi))^m (1 - m/2)); "
             "m = 2: N = ln(af/ai) / (C (beta dsigma sqrt(pi))^2)",
             "a_f from KIc = beta sigma_max sqrt(pi a_f) (solved numerically for a variable beta)"],
    assumptions=["stage II (Paris) crack growth, LEFM", "constant-amplitude stress range; no retardation",
                 "Table 6-1 constants are conservative for steels at R = 0",
                 "stress range based on the uncracked nominal section (Shigley Ex. 6-1)"],
    constraints=[Constraint("give material_class, or both c_paris and m_paris",
                            lambda v: (v["material_class"] is not None and v["c_paris"] is None and v["m_paris"] is None)
                            or (v["material_class"] is None and v["c_paris"] is not None and v["m_paris"] is not None),
                            fix="pass material_class (e.g. ferritic_pearlitic_steel) or c_paris + m_paris"),
                 Constraint("give a_final or k_ic", lambda v: v["a_final"] is not None or v["k_ic"] is not None,
                            fix="pass a_final, or k_ic to stop at the critical crack size")],
    citations=[shig6("Sec. 6-6, Eqs. (6-4) to (6-6) and Table 6-1, pp. 270-274; Example 6-1"),
               cite(PARIS1963, "crack propagation law")],
    confidence="high",
    accuracy="crack growth data scatter by a factor of ~2 in rate; life estimate only",
    tags=["fracture mechanics", "paris law", "crack growth", "fatigue crack", "da/dn", "damage tolerance",
          "remaining life", "inspection interval"],
    golden=[
        Golden({"c_paris": 3.8e-11, "m_paris": 3.0, "c_units": "us", "delta_sigma": "115.2 ksi", "beta": 1.07,
                "a_initial": "0.004 in", "k_ic": "73 ksi*in^0.5"},
               {"cycles": 64.7e3, "a_final_used": "0.112 in"}, tol={"a_final_used": 4e-3}, rel_tol=3e-3,
               source="Shigley 8e Example 6-1: a_f = 0.112 in, N_f = 64.7(10^3) cycles", kind="published"),
        Golden({"c_paris": 1e-10, "m_paris": 2.0, "delta_sigma": "100 MPa", "beta": 1.0, "a_initial": "1 mm",
                "a_final": "10 mm"}, {"cycles": 732935.6}, rel_tol=1e-6,
               source="hand: m = 2: N = ln(10)/(1e-10*(100*sqrt(pi))^2) = 2.302585/3.141593e-6 = 732935.6",
               kind="hand"),
        Golden({"material_class": "ferritic_pearlitic_steel", "delta_sigma": "100 MPa", "beta": 1.12,
                "a_initial": "1 mm", "a_final": "10 mm"}, {"cycles": 802312.1}, rel_tol=1e-6,
               source="hand: C = 6.89e-12, m = 3: N = 2(0.001^-0.5 - 0.01^-0.5)/(6.89e-12*(1.12*100*sqrt(pi))^3) "
                      "= 43.24555/5.390115e-5 = 802312", kind="hand"),
        Golden({"material_class": "ferritic_pearlitic_steel", "delta_sigma": "100 MPa", "a_initial": "1 mm",
                "a_final": "10 mm"}, raises="InputError", source="constant_beta without beta", kind="hand"),
    ],
)
def paris_crack_growth_life(material_class, c_paris, m_paris, c_units, delta_sigma, sigma_max, geometry, beta,
                            width, a_initial, a_final, k_ic):
    warn = []
    if material_class is not None:
        row = get_table("fatigue_fracture.paris_constants_steels").row({"material_class": material_class})
        c, m = (row["c_si"] if c_units == "si" else row["c_us"]), row["m"]
    else:
        c, m = c_paris, m_paris
    if geometry == "constant_beta":
        if beta is None:
            raise InputError("geometry 'constant_beta' needs beta", field="beta", fix="pass beta, e.g. 1.12")
        bfun = lambda a: beta  # noqa: E731
        amax = None
    else:
        if width is None:
            raise InputError(f"geometry {geometry!r} needs width", field="width", fix="pass the plate width W")
        bfun = lambda a: beta_of(geometry, a, width)  # noqa: E731
        warn.append("finite-width geometry factor from stress_intensity_factor (medium confidence: formula "
                    "recalled, checked by its limits); the life is integrated numerically")
        amax = GEOM_LIMIT[geometry] * width * (1.0 if geometry == "edge_crack_finite_width" else 0.5)
    smax = sigma_max if sigma_max is not None else delta_sigma
    # final crack size (SI, m)
    a_c = None
    if k_ic is not None:
        if geometry == "constant_beta":
            a_c = (k_ic / (beta * smax)) ** 2 / math.pi
        else:
            g = lambda a: bfun(a) * smax * math.sqrt(math.pi * a) - k_ic  # noqa: E731
            if g(a_initial) >= 0:
                a_c = a_initial
            elif g(amax) < 0:
                a_c = amax
                warn.append("KIc not reached before the geometry limit of the beta formula; a_f set to that limit")
            else:
                a_c = bisect_log(g, a_initial, amax, what="critical crack size")
        if a_c <= a_initial:
            raise RangeError("the initial crack is already at or above the critical size (K_max >= KIc)",
                             fix="fracture on the first cycle; reduce the stress or the crack size")
    af = a_final if a_final is not None else a_c
    if a_final is not None and a_c is not None and a_c < a_final:
        warn.append(f"critical crack size {a_c * 1e3:.4g} mm < a_final: a_final replaced by the critical size")
        af = a_c
    if af <= a_initial:
        raise RangeError("a_final must exceed a_initial", fix="check the crack sizes")
    if amax is not None and af > amax:
        raise RangeError("a_final is beyond the range of the geometry factor", fix="reduce a_final or use another model")
    # unit system for C
    if c_units == "si":
        ds, ai, aff, to_len = delta_sigma, a_initial, af, (lambda x: x)
    else:
        ds = convert(delta_sigma, "MPa", "ksi")
        ai, aff = convert(a_initial, "m", "in"), convert(af, "m", "in")
        to_len = lambda x: convert(x, "in", "m")  # noqa: E731
    if geometry == "constant_beta":
        k0 = c * (beta * ds * math.sqrt(math.pi)) ** m
        if abs(m - 2.0) < 1e-12:
            n = math.log(aff / ai) / k0
        else:
            n = (aff ** (1 - m / 2) - ai ** (1 - m / 2)) / (k0 * (1 - m / 2))
    else:
        def integrand(s):
            a = math.exp(s)
            return a / (c * (bfun(to_len(a)) * ds * math.sqrt(math.pi * a)) ** m)
        n = simpson(integrand, math.log(ai), math.log(aff), 4000)
    dk_i = bfun(a_initial) * delta_sigma * math.sqrt(math.pi * a_initial)
    dk_f = bfun(af) * delta_sigma * math.sqrt(math.pi * af)
    dk_i_u = dk_i if c_units == "si" else convert(dk_i, "MPa*m^0.5", "ksi*in^0.5")
    rate = c * dk_i_u ** m
    rate_mm = convert(rate, "m" if c_units == "si" else "in", "mm")
    return {"cycles": n, "a_final_used": convert(af, "m", "mm"), "delta_k_initial": dk_i, "delta_k_final": dk_f,
            "dadn_initial": rate_mm, "_warnings": warn}
