"""Geometrical (paraxial / first-order) optics: thin lens, spherical mirror, lensmaker / thick lens, thin lenses in
contact, multi-lens systems by ray-transfer (ABCD) matrices, Snell's law, critical angle, Fresnel reflectance,
prism deviation, tilted window / cover-glass shift, angular size."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator

from ._refs import (HECHT_COMBO, HECHT_FRESNEL, HECHT_LENSMAKER, HECHT_MIRROR, HECHT_PLANE, HECHT_PRISM,
                    HECHT_SNELL, HECHT_THICK, HECHT_THIN, HECHT_TIR, SMITH_PLATE)

_N_RANGE = dict(min=1.0, max=4.5, range_note="optical media: air 1.0, water 1.33, glasses 1.4-2.0, "
                                             "germanium about 4.0 in the infrared")


def _real_virtual(si: float) -> str:
    return "real" if si > 0 else "virtual"


# =====================================================================================================
@calculator(
    id="thin_lens_equation",
    title="Thin lens equation: image distance, object distance or focal length, and magnification",
    description="Gaussian thin-lens equation 1/f = 1/s_o + 1/s_i: give any two of focal length, object distance "
                "and image distance and get the third, plus the transverse magnification, whether the image is "
                "real or virtual, upright or inverted, and the Newtonian distances. Converging lenses have "
                "f > 0, diverging f < 0. A negative image distance is a virtual image on the object side.",
    inputs=[
        Input("focal_length", "mm", "focal length (positive = converging, negative = diverging)", optional=True,
              min=-1e7, max=1e7),
        Input("object_distance", "mm", "distance of the (real) object in front of the lens", optional=True, gt=0,
              max=1e9),
        Input("image_distance", "mm", "image distance behind the lens (negative = virtual image on the object "
              "side)", optional=True, min=-1e9, max=1e9),
    ],
    outputs=[
        Output("focal_length", "mm", "focal length"),
        Output("object_distance", "mm", "object distance s_o"),
        Output("image_distance", "mm", "image distance s_i (positive = real image behind the lens)"),
        Output("magnification", "1", "transverse magnification M = -s_i/s_o (negative = inverted)"),
        Output("optical_power", "1/m", "lens power 1/f in diopters (1/m)"),
        Output("image_type", "text", "'real' or 'virtual'"),
        Output("orientation", "text", "'inverted' or 'upright'"),
        Output("newton_x_object", "mm", "Newtonian object distance x_o = s_o - f (from the front focal point)"),
        Output("newton_x_image", "mm", "Newtonian image distance x_i = s_i - f (from the rear focal point)"),
    ],
    formula=["1/f = 1/s_o + 1/s_i", "M = -s_i / s_o", "x_o * x_i = f^2 with x_o = s_o - f, x_i = s_i - f",
             "power = 1/f (diopters when f in m)"],
    assumptions=["thin lens in air (thickness negligible against f and the conjugate distances)",
                 "paraxial rays (first-order optics, no aberrations)", "real object (s_o > 0)",
                 "real-is-positive sign convention: s_i > 0 real image behind the lens, s_i < 0 virtual image"],
    citations=[HECHT_THIN],
    confidence="high",
    constraints=[Constraint.exactly(2, ["focal_length", "object_distance", "image_distance"]),
                 Constraint("focal_length != 0 and image_distance != 0",
                            lambda v: v["focal_length"] != 0 and v["image_distance"] != 0,
                            fix="a zero focal length or image distance is not physical; check the value")],
    tags=["thin lens", "lens equation", "gaussian lens formula", "focal length", "object distance",
          "image distance", "magnification", "real image", "virtual image", "magnifier", "newtonian"],
    golden=[
        Golden({"focal_length": "100 mm", "object_distance": "300 mm"},
               {"image_distance": 150.0, "magnification": -0.5, "image_type": "real", "orientation": "inverted",
                "optical_power": 10.0, "newton_x_object": 200.0, "newton_x_image": 50.0},
               source="hand: 1/s_i = 1/100 - 1/300 = 2/300 -> s_i = 150 mm; M = -150/300 = -0.5; P = 1/0.1 m = "
                      "10 D; x_o = 200, x_i = 50, x_o x_i = 10000 = f^2", kind="hand"),
        Golden({"focal_length": "50 mm", "object_distance": "25 mm"},
               {"image_distance": -50.0, "magnification": 2.0, "image_type": "virtual", "orientation": "upright"},
               source="hand (magnifier): 1/s_i = 1/50 - 1/25 = -1/50 -> s_i = -50 mm; M = -(-50)/25 = 2",
               kind="hand"),
        Golden({"focal_length": "-100 mm", "object_distance": "100 mm"},
               {"image_distance": -50.0, "magnification": 0.5, "image_type": "virtual"},
               source="hand (diverging lens): 1/s_i = -1/100 - 1/100 = -2/100 -> s_i = -50 mm; M = 50/100 = 0.5",
               kind="hand"),
        Golden({"object_distance": "0.2 m", "image_distance": "200 mm"},
               {"focal_length": 100.0, "magnification": -1.0},
               source="hand (1:1 imaging): f = s_o s_i/(s_o + s_i) = 200*200/400 = 100 mm; M = -1", kind="hand"),
        Golden({"focal_length": "100 mm", "object_distance": "100 mm"}, raises="RangeError",
               source="object at the focal point: image at infinity -> refused", kind="hand"),
        Golden({"focal_length": "100 mm", "object_distance": "300 mm", "image_distance": "150 mm"},
               raises="InputError", source="all three given -> exactly two required", kind="hand"),
    ],
)
def thin_lens_equation(focal_length, object_distance, image_distance):
    f, so, si = focal_length, object_distance, image_distance
    if f is None:
        if so + si == 0:
            raise RangeError("s_o + s_i = 0 means no focusing power (f is infinite)",
                             fix="check the sign of image_distance (negative = virtual image)")
        f = so * si / (so + si)
    elif si is None:
        if so == f:
            raise RangeError("the object is at the focal point: the image is at infinity (collimated beam)",
                             fix="move the object away from the focal point, or use optics_cameras.thin_lens_system "
                                 "for afocal systems")
        si = f * so / (so - f)
    else:
        if si == f:
            raise RangeError("an image at the focal plane needs an object at infinity",
                             fix="give an image distance different from the focal length")
        so = f * si / (si - f)
        if so <= 0:
            raise RangeError(f"these values need a virtual object (s_o = {so:.6g} mm < 0); this calculator "
                             "handles real objects only",
                             fix="check the sign of the image distance; use optics_cameras.thin_lens_system for "
                                 "a lens fed by another lens")
    m = -si / so
    return {"focal_length": f, "object_distance": so, "image_distance": si, "magnification": m,
            "optical_power": 1000.0 / f, "image_type": _real_virtual(si),
            "orientation": "inverted" if m < 0 else "upright",
            "newton_x_object": so - f, "newton_x_image": si - f}


# =====================================================================================================
@calculator(
    id="spherical_mirror_equation",
    title="Spherical mirror (concave / convex): image distance and magnification",
    description="Mirror equation 1/s_o + 1/s_i = 1/f with f = R/2: image position and magnification of a "
                "concave (converging) or convex (diverging) spherical mirror. Give the radius of curvature OR "
                "the focal length (magnitudes) and the mirror type.",
    inputs=[
        Input("mirror", description="mirror type", choices={"concave": "converging (f > 0)",
                                                            "convex": "diverging (f < 0)"}),
        Input("radius", "mm", "radius of curvature (magnitude); omit when focal_length is given", optional=True,
              gt=0),
        Input("focal_length", "mm", "focal length magnitude R/2; omit when radius is given", optional=True, gt=0),
        Input("object_distance", "mm", "distance of the real object in front of the mirror", gt=0),
    ],
    outputs=[
        Output("image_distance", "mm", "image distance (positive = real image in front of the mirror, negative "
               "= virtual image behind it)"),
        Output("magnification", "1", "transverse magnification -s_i/s_o"),
        Output("focal_length_signed", "mm", "signed focal length (concave > 0, convex < 0)"),
        Output("image_type", "text", "'real' or 'virtual'"),
        Output("orientation", "text", "'inverted' or 'upright'"),
    ],
    formula=["f = R/2 (concave f > 0, convex f < 0)", "1/s_o + 1/s_i = 1/f", "M = -s_i/s_o"],
    assumptions=["paraxial rays (mirror aperture small against R; no spherical aberration)",
                 "real object in front of the mirror",
                 "sign convention: distances in front of the mirror (the side light comes from) are positive"],
    citations=[HECHT_MIRROR],
    confidence="high",
    constraints=[Constraint.exactly(1, ["radius", "focal_length"])],
    tags=["mirror", "concave mirror", "convex mirror", "spherical mirror", "mirror equation", "radius of curvature",
          "reflector"],
    golden=[
        Golden({"mirror": "concave", "radius": "200 mm", "object_distance": "300 mm"},
               {"image_distance": 150.0, "magnification": -0.5, "focal_length_signed": 100.0, "image_type": "real",
                "orientation": "inverted"},
               source="hand: f = 200/2 = 100 mm; 1/s_i = 1/100 - 1/300 -> s_i = 150 mm; M = -0.5", kind="hand"),
        Golden({"mirror": "convex", "focal_length": "100 mm", "object_distance": "100 mm"},
               {"image_distance": -50.0, "magnification": 0.5, "focal_length_signed": -100.0,
                "image_type": "virtual", "orientation": "upright"},
               source="hand: f = -100 mm; 1/s_i = -1/100 - 1/100 -> s_i = -50 mm (behind); M = 0.5", kind="hand"),
        Golden({"mirror": "concave", "focal_length": "100 mm", "object_distance": "100 mm"}, raises="RangeError",
               source="object at the focal point -> image at infinity, refused", kind="hand"),
    ],
)
def spherical_mirror_equation(mirror, radius, focal_length, object_distance):
    f = focal_length if focal_length is not None else radius / 2.0
    f = f if mirror == "concave" else -f
    if object_distance == f:
        raise RangeError("the object is at the focal point: the reflected beam is collimated (image at infinity)",
                         fix="move the object away from the focal point")
    si = f * object_distance / (object_distance - f)
    m = -si / object_distance
    return {"image_distance": si, "magnification": m, "focal_length_signed": f,
            "image_type": _real_virtual(si), "orientation": "inverted" if m < 0 else "upright"}


# =====================================================================================================
@calculator(
    id="lensmaker_equation",
    title="Lensmaker's equation (thin or thick lens): focal length, power, principal planes",
    description="Focal length of a lens from its refractive index, surface radii and centre thickness (thick-lens "
                "formula; thickness 0 = thin lens), in air or another medium, with back and front focal "
                "distances and principal-plane positions. Omit a radius for a flat (plano) surface.",
    inputs=[
        Input("n_lens", "1", "refractive index of the lens material", **_N_RANGE),
        Input("r1", "mm", "radius of the first surface (light hits it first); positive if its centre of "
              "curvature is on the outgoing side; omit for a flat surface", optional=True, min=-1e7, max=1e7),
        Input("r2", "mm", "radius of the second surface, same sign rule (a biconvex lens has r2 < 0); omit for a "
              "flat surface", optional=True, min=-1e7, max=1e7),
        Input("thickness", "mm", "centre thickness of the lens (0 = thin-lens approximation)", default="0 mm",
              default_note="0 = thin-lens approximation", min=0),
        Input("n_medium", "1", "refractive index of the surrounding medium", default=1.0,
              default_note="1.0 = air (n_air = 1.0003; the 0.03 % difference is ignored)", min=1.0, max=2.5),
    ],
    outputs=[
        Output("focal_length", "mm", "effective focal length (from the principal planes), measured in the medium"),
        Output("optical_power", "1/m", "optical power n_medium/f in diopters (1/m)"),
        Output("back_focal_distance", "mm", "distance from the second surface to the rear focal point"),
        Output("front_focal_distance", "mm", "distance from the front focal point to the first surface"),
        Output("principal_plane_1", "mm", "front principal plane position from the first vertex (+ = towards the "
               "lens interior / outgoing side)"),
        Output("principal_plane_2", "mm", "rear principal plane position from the second vertex (+ = outgoing "
               "side, - = inside the lens)"),
    ],
    formula=[("P1 = (n_l - n_m)/R1, P2 = (n_m - n_l)/R2 (P = 0 for a flat surface)", HECHT_LENSMAKER),
             ("P = P1 + P2 - (d/n_l) P1 P2;  f = n_m / P", HECHT_THICK),
             "in air: 1/f = (n_l - 1)[1/R1 - 1/R2 + (n_l - 1) d/(n_l R1 R2)]",
             "BFD = n_m (1 - d P1/n_l) / P;  FFD = n_m (1 - d P2/n_l) / P",
             "h1 = f d P2/n_l;  h2 = -f d P1/n_l"],
    assumptions=["paraxial (first-order) optics; spherical surfaces", "homogeneous lens material",
                 "same medium on both sides of the lens",
                 "sign convention: light travels left to right; R > 0 when the centre of curvature is to the right"],
    citations=[HECHT_LENSMAKER, HECHT_THICK],
    confidence="high",
    constraints=[Constraint("n_lens != n_medium", lambda v: v["n_lens"] != v["n_medium"],
                            fix="a lens with the same index as its surroundings has no power"),
                 Constraint("r1 and r2 are not zero", lambda v: v["r1"] != 0 and v["r2"] != 0,
                            fix="omit a radius for a flat surface instead of passing 0")],
    tags=["lensmaker", "lens maker formula", "radius of curvature", "biconvex", "plano-convex", "thick lens",
          "principal planes", "back focal distance", "diopter", "lens design"],
    golden=[
        Golden({"n_lens": 1.5, "r1": "100 mm", "r2": "-100 mm"},
               {"focal_length": 100.0, "optical_power": 10.0, "back_focal_distance": 100.0},
               source="hand (thin biconvex): 1/f = (1.5 - 1)(1/100 + 1/100) = 0.01 -> f = 100 mm, 10 D",
               kind="hand"),
        Golden({"n_lens": 1.5168, "r1": "51.68 mm", "thickness": "5 mm"},
               {"focal_length": 100.0, "back_focal_distance": 96.703587, "front_focal_distance": 100.0,
                "principal_plane_1": 0.0, "principal_plane_2": -3.2964135},
               rel_tol=1e-6, abs_tol=1e-9,
               source="hand (plano-convex N-BK7, curved side first): P1 = 0.5168/51.68 = 0.01 /mm, P2 = 0 -> f = "
                      "100 mm; BFD = (1 - 5*0.01/1.5168)/0.01 = 96.703587 mm; h2 = -100*5*0.01/1.5168 = "
                      "-3.2964135 mm; h1 = 0", kind="hand"),
        Golden({"n_lens": 1.5, "r1": "50 mm", "r2": "-50 mm", "thickness": "10 mm"},
               {"focal_length": 51.724138, "back_focal_distance": 48.275862},
               source="hand (thick biconvex): P = 0.01 + 0.01 - (10/1.5)(0.0001) = 0.019333333 /mm -> f = "
                      "51.724138 mm; BFD = (1 - 10*0.01/1.5)/0.019333333 = 48.275862 mm", kind="hand"),
        Golden({"n_lens": 1.5, "r1": "100 mm", "r2": "-100 mm", "n_medium": 1.333},
               {"focal_length": 399.10180},
               source="hand (lens in water): P = 2*(1.5 - 1.333)/100 = 0.00334 /mm; f = 1.333/0.00334 = "
                      "399.10180 mm", kind="hand"),
        Golden({"n_lens": 1.5}, raises="RangeError", source="both surfaces flat: no power -> refused", kind="hand"),
    ],
)
def lensmaker_equation(n_lens, r1, r2, thickness, n_medium):
    p1 = 0.0 if r1 is None else (n_lens - n_medium) / r1
    p2 = 0.0 if r2 is None else (n_medium - n_lens) / r2
    p = p1 + p2 - (thickness / n_lens) * p1 * p2
    if p == 0.0 or abs(p) < 1e-15:
        raise RangeError("the lens has zero optical power (flat plate or an afocal meniscus)",
                         fix="for a flat window use optics_cameras.window_focus_shift; check the radius signs "
                             "(a biconvex lens has r1 > 0 and r2 < 0)")
    f = n_medium / p
    return {"focal_length": f, "optical_power": 1000.0 * p,
            "back_focal_distance": n_medium * (1.0 - thickness * p1 / n_lens) / p,
            "front_focal_distance": n_medium * (1.0 - thickness * p2 / n_lens) / p,
            "principal_plane_1": f * thickness * p2 / n_lens,
            "principal_plane_2": -f * thickness * p1 / n_lens}


# =====================================================================================================
@calculator(
    id="thin_lenses_in_contact",
    title="Thin lenses in contact (incl. close-up / diopter lenses): combined focal length",
    description="Equivalent focal length of thin lenses placed in contact: their powers add, 1/f = sum 1/f_i. "
                "Use it for a close-up (diopter) lens on a camera lens: a +N diopter lens has f = 1000/N mm.",
    inputs=[Input("focal_lengths", "mm", "focal lengths of the lenses (negative for diverging lenses)", many=True,
                  min_items=1, max_items=20, min=-1e7, max=1e7)],
    outputs=[Output("focal_length", "mm", "combined focal length"),
             Output("optical_power", "1/m", "combined power in diopters (1/m)")],
    formula=["1/f = sum(1/f_i)", "power = sum(P_i), P_i = 1/f_i"],
    assumptions=["thin lenses with negligible separation", "paraxial optics", "lenses in air"],
    citations=[HECHT_COMBO],
    confidence="high",
    tags=["lenses in contact", "close-up lens", "diopter", "combined focal length", "lens power", "doublet",
          "macro filter"],
    golden=[
        Golden({"focal_lengths": ["100 mm", "100 mm"]}, {"focal_length": 50.0, "optical_power": 20.0},
               source="hand: 1/f = 1/100 + 1/100 = 0.02 -> f = 50 mm, 20 D", kind="hand"),
        Golden({"focal_lengths": ["100 mm", "-200 mm"]}, {"focal_length": 200.0, "optical_power": 5.0},
               source="hand: 1/f = 0.01 - 0.005 = 0.005 -> f = 200 mm", kind="hand"),
        Golden({"focal_lengths": ["50 mm", "1 m"]}, {"focal_length": 47.619048},
               source="hand (50 mm lens + 1 diopter close-up): 1/f = 1/50 + 1/1000 = 0.021 -> f = 47.619048 mm",
               kind="hand"),
        Golden({"focal_lengths": ["100 mm", "-100 mm"]}, raises="RangeError",
               source="powers cancel: afocal -> refused", kind="hand"),
    ],
)
def thin_lenses_in_contact(focal_lengths):
    if any(f == 0 for f in focal_lengths):
        raise RangeError("a focal length of 0 is not physical", fix="check the focal_lengths list")
    p = sum(1.0 / f for f in focal_lengths)
    if abs(p) < 1e-15:
        raise RangeError("the lens powers cancel: the combination is afocal (no finite focal length)",
                         fix="check the signs of the focal lengths")
    return {"focal_length": 1.0 / p, "optical_power": 1000.0 * p}


# =====================================================================================================
def _system_matrix(focal_lengths, separations):
    """Paraxial ray-transfer matrix [[A, B], [C, D]] from the first to the last thin lens (ray = (y, u))."""
    a, b, c, d = 1.0, 0.0, 0.0, 1.0
    for i, f in enumerate(focal_lengths):
        if i > 0:
            t = separations[i - 1]
            a, b, c, d = a + t * c, b + t * d, c, d              # translation [[1, t], [0, 1]] applied on the left
        a, b, c, d = a, b, c - a / f, d - b / f                  # thin lens [[1, 0], [-1/f, 1]]
    return a, b, c, d


@calculator(
    id="thin_lens_system",
    title="Multi-lens system (thin lenses with spacings): effective focal length, BFD, FFD",
    description="Effective focal length, back focal distance and front focal distance of up to 20 thin lenses "
                "separated by air gaps, from the paraxial ray-transfer (ABCD) matrix. Two lenses: telephoto, "
                "retrofocus, relay, Barlow or beam-expander-like layouts.",
    inputs=[Input("focal_lengths", "mm", "focal lengths in order along the light path (negative = diverging)",
                  many=True, min_items=1, max_items=20, min=-1e7, max=1e7),
            Input("separations", "mm", "gaps between consecutive lenses (one fewer than lenses; [] for one lens)",
                  many=True, min_items=0, max_items=19, min=0)],
    outputs=[Output("effective_focal_length", "mm", "effective focal length -1/C"),
             Output("back_focal_distance", "mm", "last lens to rear focal point, -A/C (negative = before the last "
                    "lens)"),
             Output("front_focal_distance", "mm", "front focal point to first lens, -D/C (positive = in front of "
                    "the first lens)"),
             Output("optical_power", "1/m", "system power -C in diopters"),
             Output("total_length", "mm", "first lens to last lens (sum of separations)")],
    formula=["translation T(d) = [[1, d], [0, 1]], thin lens L(f) = [[1, 0], [-1/f, 1]] acting on (y, u)",
             "M = L(f_n) T(d_(n-1)) ... T(d_1) L(f_1) = [[A, B], [C, D]]",
             "EFL = -1/C, BFD = -A/C, FFD = -D/C",
             "two lenses: 1/f = 1/f1 + 1/f2 - d/(f1 f2), BFD = f2 (d - f1)/(d - (f1 + f2))"],
    assumptions=["thin lenses in air", "paraxial (first-order) optics, no aberrations",
                 "lenses on a common axis"],
    citations=[HECHT_COMBO],
    confidence="high",
    constraints=[Constraint("len(separations) == len(focal_lengths) - 1",
                            lambda v: len(v["separations"]) == len(v["focal_lengths"]) - 1,
                            fix="give one separation less than the number of lenses ([] for a single lens)")],
    tags=["lens system", "two lens", "telephoto", "effective focal length", "back focal length",
          "back focal distance", "ray transfer matrix", "abcd matrix", "lens combination", "relay"],
    golden=[
        Golden({"focal_lengths": ["100 mm", "100 mm"], "separations": ["50 mm"]},
               {"effective_focal_length": 66.666667, "back_focal_distance": 33.333333,
                "front_focal_distance": 33.333333, "total_length": 50.0},
               source="hand (Hecht two-lens formulas): 1/f = 0.01 + 0.01 - 50/10000 = 0.015 -> f = 66.666667 mm; "
                      "bfd = 100 (50 - 100)/(50 - 200) = 33.333333 mm; ffd = 100 (50 - 100)/(50 - 200) = 33.333333",
               kind="hand"),
        Golden({"focal_lengths": ["100 mm", "-50 mm"], "separations": ["60 mm"]},
               {"effective_focal_length": 500.0, "back_focal_distance": 200.0, "front_focal_distance": 1100.0},
               source="hand (telephoto): 1/f = 0.01 - 0.02 + 60/5000 = 0.002 -> f = 500 mm; bfd = -50 (60 - 100)/"
                      "(60 - 50) = 200 mm; ffd = 100 (60 + 50)/(60 - 50) = 1100 mm", kind="hand"),
        Golden({"focal_lengths": ["80 mm"], "separations": []},
               {"effective_focal_length": 80.0, "back_focal_distance": 80.0, "front_focal_distance": 80.0},
               source="hand: a single thin lens: EFL = BFD = FFD = f = 80 mm", kind="hand"),
        Golden({"focal_lengths": ["100 mm", "50 mm"], "separations": ["150 mm"]}, raises="RangeError",
               source="d = f1 + f2: afocal (Keplerian telescope) -> refused", kind="hand"),
    ],
)
def thin_lens_system(focal_lengths, separations):
    if any(f == 0 for f in focal_lengths):
        raise RangeError("a focal length of 0 is not physical", fix="check the focal_lengths list")
    a, b, c, d = _system_matrix(focal_lengths, separations)
    scale = max(1.0, *(abs(1.0 / f) for f in focal_lengths))
    if abs(c) < 1e-12 * scale:
        mag = (f"; for two lenses the angular magnification is -f1/f2 = {-focal_lengths[0] / focal_lengths[-1]:.6g}"
               if len(focal_lengths) == 2 else "")
        raise RangeError("the system is afocal (telescope / beam expander): no finite focal length" + mag,
                         fix="change a spacing if a focusing system was intended")
    return {"effective_focal_length": -1.0 / c, "back_focal_distance": -a / c, "front_focal_distance": -d / c,
            "optical_power": -1000.0 * c, "total_length": float(sum(separations))}


# =====================================================================================================
@calculator(
    id="snell_refraction",
    title="Snell's law: refraction angle at an interface",
    description="Angle of the refracted ray when light passes from a medium of index n1 into n2 "
                "(n1 sin theta1 = n2 sin theta2), and the deviation. Refuses total internal reflection with the "
                "critical angle in the message.",
    inputs=[Input("n1", "1", "refractive index of the incident medium", **_N_RANGE),
            Input("n2", "1", "refractive index of the second medium", **_N_RANGE),
            Input("angle_incidence", "deg", "angle of incidence from the surface normal", min=0, lt=90)],
    outputs=[Output("angle_refraction", "deg", "refraction angle from the normal"),
             Output("deviation", "deg", "change of ray direction |theta1 - theta2|")],
    formula=["n1 sin(theta1) = n2 sin(theta2)", "deviation = |theta1 - theta2|"],
    assumptions=["isotropic, homogeneous media", "smooth planar interface (locally)",
                 "refractive indices at the wavelength of interest"],
    citations=[HECHT_SNELL, HECHT_TIR],
    confidence="high",
    tags=["snell", "refraction", "refractive index", "angle of refraction", "bending of light", "interface"],
    golden=[
        Golden({"n1": 1.0, "n2": 1.5, "angle_incidence": "30 deg"},
               {"angle_refraction": 19.471221, "deviation": 10.528779},
               source="hand: sin(theta2) = 0.5/1.5 = 0.333333 -> theta2 = asin(1/3) = 19.471221 deg", kind="hand"),
        Golden({"n1": 1.5, "n2": 1.0, "angle_incidence": "30 deg"}, {"angle_refraction": 48.590378},
               source="hand: sin(theta2) = 1.5*0.5 = 0.75 -> theta2 = 48.590378 deg", kind="hand"),
        Golden({"n1": 1.5, "n2": 1.0, "angle_incidence": "45 deg"}, raises="RangeError",
               source="1.5 sin 45 = 1.06 > 1: total internal reflection -> refused", kind="hand"),
    ],
)
def snell_refraction(n1, n2, angle_incidence):
    s2 = n1 * math.sin(math.radians(angle_incidence)) / n2
    if s2 > 1.0:
        tc = math.degrees(math.asin(n2 / n1))
        raise RangeError(f"total internal reflection: n1 sin(theta1)/n2 = {s2:.6g} > 1 (critical angle "
                         f"{tc:.6g} deg)", fix="use an incidence angle below the critical angle, or "
                                               "optics_cameras.fresnel_reflectance (R = 1 beyond it)")
    t2 = math.degrees(math.asin(s2))
    return {"angle_refraction": t2, "deviation": abs(angle_incidence - t2)}


# =====================================================================================================
@calculator(
    id="critical_angle",
    title="Critical angle for total internal reflection (TIR)",
    description="Critical angle at which light inside the denser medium is totally internally reflected: "
                "sin(theta_c) = n_rare / n_dense. Light pipes, prisms, fibres, glass-air faces.",
    inputs=[Input("n_dense", "1", "refractive index of the medium the light travels in (the denser one)",
                  **_N_RANGE),
            Input("n_rare", "1", "refractive index of the outside (less dense) medium", **_N_RANGE)],
    outputs=[Output("critical_angle", "deg", "critical angle from the surface normal")],
    formula=["sin(theta_c) = n_rare / n_dense"],
    assumptions=["smooth planar interface", "isotropic media", "indices at the wavelength of interest"],
    citations=[HECHT_TIR],
    confidence="high",
    constraints=[Constraint("n_dense > n_rare", lambda v: v["n_dense"] > v["n_rare"],
                            fix="TIR only happens going from the higher to the lower index; swap the values")],
    tags=["critical angle", "total internal reflection", "tir", "light pipe", "light guide", "prism"],
    golden=[
        Golden({"n_dense": 1.5, "n_rare": 1.0}, {"critical_angle": 41.810315},
               source="hand: asin(1/1.5) = asin(0.666667) = 41.810315 deg", kind="hand"),
        Golden({"n_dense": 1.333, "n_rare": 1.0}, {"critical_angle": 48.606626},
               source="hand (water-air): asin(1/1.333) = asin(0.7501875) = 48.606626 deg", kind="hand"),
        Golden({"n_dense": 1.0, "n_rare": 1.5}, raises="InputError", source="n_dense < n_rare -> refused",
               kind="hand"),
    ],
)
def critical_angle(n_dense, n_rare):
    return {"critical_angle": math.degrees(math.asin(n_rare / n_dense))}


# =====================================================================================================
@calculator(
    id="fresnel_reflectance",
    title="Fresnel reflectance / transmittance at an interface (s, p, unpolarised; Brewster)",
    description="Power reflectance for s- and p-polarised and unpolarised light at a dielectric interface from "
                "the Fresnel equations, the transmittance, and the Brewster angle. Normal incidence glass-air "
                "gives about 4 % per surface.",
    inputs=[Input("n1", "1", "refractive index of the incident medium", **_N_RANGE),
            Input("n2", "1", "refractive index of the second medium", **_N_RANGE),
            Input("angle_incidence", "deg", "angle of incidence from the normal (0 = normal incidence)",
                  default="0 deg", default_note="0 deg = normal incidence", min=0, lt=90)],
    outputs=[Output("reflectance_s", "1", "power reflectance, s (TE) polarisation"),
             Output("reflectance_p", "1", "power reflectance, p (TM) polarisation"),
             Output("reflectance", "1", "power reflectance for unpolarised light (R_s + R_p)/2"),
             Output("transmittance", "1", "power transmittance 1 - R for unpolarised light"),
             Output("brewster_angle", "deg", "Brewster angle atan(n2/n1), where R_p = 0"),
             Output("total_internal_reflection", "bool", "true if the angle exceeds the critical angle")],
    formula=["n1 sin(ti) = n2 sin(tt)",
             "r_s = (n1 cos ti - n2 cos tt)/(n1 cos ti + n2 cos tt);  r_p = (n2 cos ti - n1 cos tt)/(n2 cos ti + "
             "n1 cos tt)",
             "R_s = r_s^2, R_p = r_p^2, R = (R_s + R_p)/2, T = 1 - R",
             "normal incidence: R = ((n2 - n1)/(n2 + n1))^2", "theta_B = atan(n2/n1)"],
    assumptions=["lossless, non-magnetic, isotropic dielectrics", "single smooth interface (no coating, no "
                 "multiple reflections)", "beyond the critical angle R = 1 (total internal reflection)"],
    citations=[HECHT_FRESNEL],
    confidence="high",
    tags=["fresnel", "reflectance", "reflection loss", "brewster angle", "polarization", "glass reflection",
          "4 percent", "window reflection", "transmittance"],
    golden=[
        Golden({"n1": 1.0, "n2": 1.5},
               {"reflectance": 0.04, "reflectance_s": 0.04, "reflectance_p": 0.04, "transmittance": 0.96,
                "brewster_angle": 56.309932},
               source="hand (normal incidence air-glass): R = (0.5/2.5)^2 = 0.04; theta_B = atan(1.5) = 56.309932 "
                      "deg", kind="hand"),
        Golden({"n1": 1.0, "n2": 1.5, "angle_incidence": "45 deg"},
               {"reflectance_s": 0.092013363, "reflectance_p": 0.0084664590, "reflectance": 0.050239911},
               rel_tol=1e-6,
               source="hand (full precision, rounded only at the end): sin tt = 0.70710678/1.5 = 0.47140452, "
                      "cos tt = 0.88191710; r_s = (0.70710678 - 1.32287566)/(0.70710678 + 1.32287566) = "
                      "-0.30333705 -> R_s = 0.092013363; r_p = (1.06066017 - 0.88191710)/(1.06066017 + "
                      "0.88191710) = 0.092013363 (= tan(ti - tt)/tan(ti + tt)) -> R_p = 0.0084664590; R = (R_s + "
                      "R_p)/2 = 0.050239911. Check: at 45 deg r_p = r_s^2 exactly", kind="hand"),
        Golden({"n1": 1.0, "n2": 1.5, "angle_incidence": "56.309932 deg"}, {"reflectance_p": 0.0},
               abs_tol=1e-12, source="hand: at the Brewster angle atan(1.5) = 56.309932 deg, R_p = 0", kind="hand"),
        Golden({"n1": 1.5, "n2": 1.0, "angle_incidence": "60 deg"},
               {"reflectance": 1.0, "total_internal_reflection": True, "transmittance": 0.0},
               source="hand: 1.5 sin 60 = 1.299 > 1 -> TIR, R = 1", kind="hand"),
    ],
)
def fresnel_reflectance(n1, n2, angle_incidence):
    ti = math.radians(angle_incidence)
    st = n1 * math.sin(ti) / n2
    brewster = math.degrees(math.atan2(n2, n1))
    if st >= 1.0:
        return {"reflectance_s": 1.0, "reflectance_p": 1.0, "reflectance": 1.0, "transmittance": 0.0,
                "brewster_angle": brewster, "total_internal_reflection": True}
    ci, ct = math.cos(ti), math.sqrt(1.0 - st * st)
    rs = (n1 * ci - n2 * ct) / (n1 * ci + n2 * ct)
    rp = (n2 * ci - n1 * ct) / (n2 * ci + n1 * ct)
    r = 0.5 * (rs * rs + rp * rp)
    return {"reflectance_s": rs * rs, "reflectance_p": rp * rp, "reflectance": r, "transmittance": 1.0 - r,
            "brewster_angle": brewster, "total_internal_reflection": False}


# =====================================================================================================
@calculator(
    id="prism_deviation",
    title="Prism minimum deviation (and refractive index from a measured deviation)",
    description="Minimum deviation angle of a prism with apex angle A and index n, or the index from a measured "
                "minimum deviation (spectrometer method), plus the thin-prism approximation (n - 1) A.",
    inputs=[Input("apex_angle", "deg", "prism apex (refracting) angle", gt=0, lt=180),
            Input("n_prism", "1", "refractive index of the prism; omit to compute it from min_deviation",
                  optional=True, **_N_RANGE),
            Input("min_deviation", "deg", "measured minimum deviation angle; omit to compute it", optional=True,
                  min=0, lt=180),
            Input("n_medium", "1", "refractive index of the surrounding medium", default=1.0,
                  default_note="1.0 = air", min=1.0, max=2.5)],
    outputs=[Output("n_prism", "1", "refractive index of the prism"),
             Output("min_deviation", "deg", "minimum deviation angle"),
             Output("incidence_at_minimum", "deg", "angle of incidence for minimum deviation (A + delta)/2"),
             Output("thin_prism_deviation", "deg", "thin-prism approximation (n/n_m - 1) A (small A only)")],
    formula=["n/n_m = sin((A + delta_m)/2) / sin(A/2)", "delta_m = 2 asin((n/n_m) sin(A/2)) - A",
             "thin prism: delta = (n/n_m - 1) A"],
    assumptions=["symmetric passage (minimum deviation)", "single wavelength", "isotropic prism material"],
    citations=[HECHT_PRISM],
    confidence="high",
    constraints=[Constraint.exactly(1, ["n_prism", "min_deviation"])],
    tags=["prism", "minimum deviation", "dispersion", "refractive index measurement", "wedge", "thin prism"],
    golden=[
        Golden({"apex_angle": "60 deg", "n_prism": 1.5},
               {"min_deviation": 37.180756, "incidence_at_minimum": 48.590378, "thin_prism_deviation": 30.0},
               source="hand: delta = 2 asin(1.5 sin 30) - 60 = 2*48.590378 - 60 = 37.180756 deg", kind="hand"),
        Golden({"apex_angle": "60 deg", "min_deviation": "37.180756 deg"}, {"n_prism": 1.5}, rel_tol=1e-7,
               source="hand (inverse): n = sin(48.590378 deg)/sin(30 deg) = 0.75/0.5 = 1.5", kind="hand"),
        Golden({"apex_angle": "5 deg", "n_prism": 1.5}, {"min_deviation": 2.5029802, "thin_prism_deviation": 2.5},
               rel_tol=1e-6,
               source="hand: 2 asin(1.5 sin 2.5 deg) - 5 = 2 asin(0.0654291) - 5 = 2*3.7514901 - 5 = 2.5029802 deg; "
                      "thin prism 0.5*5 = 2.5 deg", kind="hand"),
        Golden({"apex_angle": "100 deg", "n_prism": 1.5}, raises="RangeError",
               source="1.5 sin 50 = 1.149 > 1: no ray passes -> refused", kind="hand"),
    ],
)
def prism_deviation(apex_angle, n_prism, min_deviation, n_medium):
    half = math.radians(apex_angle) / 2.0
    if n_prism is not None:
        nr = n_prism / n_medium
        s = nr * math.sin(half)
        if s >= 1.0:
            raise RangeError(f"(n/n_m) sin(A/2) = {s:.6g} >= 1: no ray can pass the prism symmetrically "
                             "(total internal reflection at the second face)",
                             fix="use a smaller apex angle or a lower index")
        dm = math.degrees(2.0 * math.asin(s)) - apex_angle
    else:
        dm = min_deviation
        a2 = math.radians(apex_angle + dm) / 2.0
        if a2 >= math.pi / 2:
            raise RangeError("(A + delta)/2 must be below 90 deg", fix="check the apex angle and the deviation")
        nr = math.sin(a2) / math.sin(half)
        n_prism = nr * n_medium
    return {"n_prism": n_prism, "min_deviation": dm, "incidence_at_minimum": (apex_angle + dm) / 2.0,
            "thin_prism_deviation": (nr - 1.0) * apex_angle}


# =====================================================================================================
@calculator(
    id="window_focus_shift",
    title="Plane window / filter / cover glass: focus shift and lateral ray offset",
    description="Longitudinal focus (image) shift caused by a flat plate (sensor cover glass, IR-cut filter, "
                "enclosure window) in a converging beam, and the sideways offset of a ray through a tilted plate.",
    inputs=[Input("thickness", "mm", "plate thickness", gt=0, max=1000),
            Input("n_plate", "1", "refractive index of the plate", **_N_RANGE),
            Input("tilt_angle", "deg", "angle of the ray to the plate normal (for the lateral offset)",
                  default="0 deg", default_note="0 deg = plate perpendicular to the ray", min=0, lt=90),
            Input("n_medium", "1", "refractive index around the plate", default=1.0, default_note="1.0 = air",
                  min=1.0, max=2.5)],
    outputs=[Output("focus_shift", "mm", "image moves away from the lens by t (1 - n_m/n) (paraxial)"),
             Output("lateral_offset", "mm", "sideways displacement of a ray at tilt_angle"),
             Output("refracted_angle", "deg", "ray angle inside the plate")],
    formula=[("apparent depth: s_i = (n_m/n) s_o  ->  focus shift = t (1 - n_m/n)", HECHT_PLANE),
             ("lateral offset = t sin(theta - theta') / cos(theta'), n_m sin(theta) = n sin(theta')",
              SMITH_PLATE)],
    assumptions=["flat, parallel faces", "focus shift is paraxial (small cone angles; fast beams add spherical "
                 "aberration)", "homogeneous plate"],
    citations=[HECHT_PLANE, SMITH_PLATE],
    confidence="high",
    constraints=[Constraint("n_plate > n_medium", lambda v: v["n_plate"] > v["n_medium"],
                            fix="the plate index must exceed the surrounding index")],
    tags=["window", "cover glass", "ir cut filter", "filter", "plane parallel plate", "focus shift",
          "back focus", "lateral displacement", "enclosure window", "flange distance"],
    golden=[
        Golden({"thickness": "1 mm", "n_plate": 1.5}, {"focus_shift": 0.33333333, "lateral_offset": 0.0},
               abs_tol=1e-12, source="hand: 1*(1 - 1/1.5) = 1/3 = 0.33333333 mm; normal incidence -> no offset",
               kind="hand"),
        Golden({"thickness": "3 mm", "n_plate": 1.5168, "tilt_angle": "45 deg"},
               {"refracted_angle": 27.786828, "lateral_offset": 1.0034982, "focus_shift": 1.0221519},
               rel_tol=1e-6,
               source="hand: sin(t') = 0.7071068/1.5168 = 0.4661833 -> t' = 27.786828 deg; offset = 3 sin(45 - "
                      "27.786828 deg)/cos(27.786828 deg) = 3*0.2959277/0.8846882 = 1.0034982 mm; focus shift = "
                      "3 (1 - 1/1.5168) = 1.0221519 mm", kind="hand"),
    ],
)
def window_focus_shift(thickness, n_plate, tilt_angle, n_medium):
    th = math.radians(tilt_angle)
    tp = math.asin(n_medium * math.sin(th) / n_plate)
    return {"focus_shift": thickness * (1.0 - n_medium / n_plate),
            "lateral_offset": thickness * math.sin(th - tp) / math.cos(tp),
            "refracted_angle": math.degrees(tp)}


# =====================================================================================================
@calculator(
    id="angular_size",
    title="Angular size: object size, distance and subtended angle (solve for any one)",
    description="Angle subtended by an object of a given size at a given distance (theta = 2 atan(s / 2d)), or "
                "the size from the angle and distance, or the distance from the size and angle.",
    inputs=[Input("object_size", "m", "object size (perpendicular to the line of sight)", optional=True, gt=0),
            Input("distance", "m", "distance to the object", optional=True, gt=0),
            Input("angle", "deg", "full angle subtended by the object", optional=True, gt=0, lt=180)],
    outputs=[Output("object_size", "m", "object size"), Output("distance", "m", "distance"),
             Output("angle", "deg", "full subtended angle")],
    formula=["theta = 2 atan(s / (2 d))", "s = 2 d tan(theta/2)", "d = s / (2 tan(theta/2))"],
    assumptions=["object centred on and perpendicular to the line of sight", "flat object"],
    citations=[HECHT_THIN],
    confidence="high",
    constraints=[Constraint.exactly(2, ["object_size", "distance", "angle"])],
    tags=["angular size", "subtended angle", "visual angle", "angular diameter", "size at distance"],
    golden=[
        Golden({"object_size": "1 m", "distance": "10 m"}, {"angle": 5.7248105},
               source="hand: 2 atan(0.05) = 2*2.8624052 = 5.7248105 deg", kind="hand"),
        Golden({"angle": "90 deg", "distance": "1 m"}, {"object_size": 2.0},
               source="hand: s = 2*1*tan(45 deg) = 2 m", kind="hand"),
        Golden({"object_size": "3474.8 km", "distance": "384400 km"}, {"angle": 0.51792409},
               source="hand (Moon): 2 atan(1737.4/384400) = 2 atan(0.00451977) = 0.51792409 deg",
               kind="hand"),
    ],
)
def angular_size(object_size, distance, angle):
    if angle is None:
        angle = math.degrees(2.0 * math.atan(object_size / (2.0 * distance)))
    elif object_size is None:
        object_size = 2.0 * distance * math.tan(math.radians(angle) / 2.0)
    else:
        distance = object_size / (2.0 * math.tan(math.radians(angle) / 2.0))
    return {"object_size": object_size, "distance": distance, "angle": angle}
