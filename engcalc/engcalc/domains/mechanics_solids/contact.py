"""Hertz elastic contact: sphere-sphere / sphere-plane / ball in a socket, and parallel cylinders / cylinder on a
plane. Contact size, peak pressure, approach and the subsurface maximum shear stress (found numerically from the
closed-form stress distributions along the load axis)."""
from __future__ import annotations

import math

from engcalc.core import Golden, Input, Output, RangeError, calculator

from ._refs import C_JOHNSON_CYL, C_JOHNSON_SPHERE, C_SHIG_CONTACT, global_max


def _mat_inputs() -> list[Input]:
    return [Input("e1", "Pa", "Young's modulus of body 1", gt=0, max="1200 GPa"),
            Input("nu1", "1", "Poisson's ratio of body 1", gt=-1, lt=0.5),
            Input("e2", "Pa", "Young's modulus of body 2", gt=0, max="1200 GPa"),
            Input("nu2", "1", "Poisson's ratio of body 2", gt=-1, lt=0.5)]


def _surface2() -> Input:
    return Input("surface2", "text", "shape of body 2", choices={
        "convex": "body 2 curves away (ball on ball, roller on roller)",
        "flat": "body 2 is a plane (d2 ignored)",
        "concave": "body 2 is a conforming seat / groove of diameter d2 > d1 (ball in a socket or race)"},
                 default="convex", default_note="two convex bodies")


def _eff(d1, d2, surface2):
    if surface2 == "flat":
        return 1.0 / (2.0 / d1)
    if d2 is None:
        raise RangeError("d2 is required unless surface2 = 'flat'", fix="give d2 or set surface2 to 'flat'")
    if surface2 == "concave":
        if d2 <= d1:
            raise RangeError("a concave seat must be larger than the ball/roller (d2 > d1)",
                             fix="for a conforming seat give its diameter d2 > d1")
        return 1.0 / (2.0 / d1 - 2.0 / d2)
    return 1.0 / (2.0 / d1 + 2.0 / d2)


# Hertz theory needs the contact small compared with the radius of each body (Johnson 1985 Ch. 4: non-conforming
# surfaces, small strains, each body an elastic half-space -> a << R1, R2). Johnson gives no numeric bound; engcalc
# refuses above a / R_min = 0.1 as a conservative screening limit (at a/R = 0.1 the parabolic profile r^2/(2R) that
# Hertz uses differs from the true circular profile by only 0.25 %, at a/R = 0.3 by 2.4 %).
HERTZ_SIZE_LIMIT = 0.1


def _check_hertz_size(size: float, what: str, d1: float, d2: float | None, surface2: str) -> None:
    radii = [d1 / 2.0] + ([d2 / 2.0] if surface2 != "flat" and d2 is not None else [])
    r_min = min(radii)
    ratio = size / r_min
    if ratio > HERTZ_SIZE_LIMIT:
        raise RangeError(
            f"{what} = {size:.4g} m is {ratio:.3g} x the smallest body radius ({r_min:.4g} m), above the "
            f"{HERTZ_SIZE_LIMIT:g} screening limit: the contact is conforming or the load is too high for Hertz theory "
            "(it assumes a contact that is small compared with the radii, small strains and half-space bodies)",
            fix="reduce the force, use a less conforming seat (larger d2) or stiffer materials if that is the real "
                "design; otherwise use FE or a conformal-contact model (Johnson, Contact Mechanics, Ch. 5: "
                "non-Hertzian contact of conforming surfaces)",
            details={"size_to_radius_ratio": ratio, "limit": HERTZ_SIZE_LIMIT})


def _tau_sphere(zeta: float, nu: float) -> float:
    """(sigma_x - sigma_z)/2 / p_max on the axis of a circular Hertz contact (Shigley Eqs. 3-72, 3-73)."""
    return 0.5 * (1.5 / (1.0 + zeta * zeta) - (1.0 + nu) * (1.0 - zeta * math.atan(1.0 / zeta)))


def _tau_cyl(zeta: float, nu: float) -> float:
    """Largest principal shear / p_max on the symmetry plane of a cylinder contact (Shigley Eq. 3-75)."""
    s = math.sqrt(1.0 + zeta * zeta)
    sx = -2.0 * nu * (s - zeta)
    sy = -((1.0 + 2.0 * zeta * zeta) / s - 2.0 * zeta)
    sz = -1.0 / s
    return max(abs(sx - sy), abs(sy - sz), abs(sz - sx)) / 2.0


@calculator(
    id="hertz_contact_spheres",
    title="Hertz contact of spheres (ball on ball, ball on flat, ball in socket)",
    description="Contact radius, maximum contact pressure, mutual approach and maximum subsurface shear stress "
                "(with its depth) for two elastic spheres, a sphere on a flat, or a ball in a conforming spherical "
                "seat, pressed together by a force F.",
    inputs=[Input("force", "N", "normal contact force F", gt=0, aliases=("f", "load")),
            Input("d1", "m", "diameter of sphere 1 (the ball)", gt=0),
            Input("d2", "m", "diameter of sphere 2 / seat (omit for a flat)", gt=0, optional=True),
            _surface2(), *_mat_inputs()],
    outputs=[Output("contact_radius", "m", "radius a of the circular contact area"),
             Output("max_pressure", "Pa", "peak contact pressure p_max = 3 F / (2 pi a^2) (= max compressive stress)"),
             Output("mean_pressure", "Pa", "mean contact pressure F / (pi a^2)"),
             Output("approach", "m", "mutual approach of distant points delta = a^2 / R"),
             Output("effective_radius", "m", "effective radius R = 1 / (1/R1 +/- 1/R2)"),
             Output("effective_modulus", "Pa", "contact modulus E* = 1 / ((1 - nu1^2)/E1 + (1 - nu2^2)/E2)"),
             Output("tau_max_1", "Pa", "maximum subsurface shear stress in body 1"),
             Output("depth_tau_max_1", "m", "depth below the surface of tau_max_1"),
             Output("tau_max_2", "Pa", "maximum subsurface shear stress in body 2"),
             Output("tau_ratio_1", "1", "tau_max_1 / p_max (0.31 for nu = 0.3)")],
    formula=["1/R = 2/d1 + 2/d2 (convex), 2/d1 (flat), 2/d1 - 2/d2 (concave seat)",
             "1/E* = (1 - nu1^2)/E1 + (1 - nu2^2)/E2", "a = (3 F R / (4 E*))^(1/3)", "p_max = 3 F / (2 pi a^2)",
             "delta = a^2 / R",
             ("on the axis: sigma_x = sigma_y = -p [(1 - zeta atan(1/zeta))(1 + nu) - 1/(2(1 + zeta^2))], "
              "sigma_z = -p / (1 + zeta^2), zeta = z / a; tau_max = max_z (sigma_x - sigma_z)/2", C_SHIG_CONTACT)],
    assumptions=["linear elastic, isotropic bodies", "frictionless contact", "contact radius small compared with "
                 "the radii (non-conforming surfaces): refused when a exceeds 0.1 x the smaller body radius "
                 "(engcalc screening limit for Johnson's a << R condition, not a published bound)",
                 "static load, no yielding (compare tau_max with ~0.5 S_y)"],
    citations=[C_JOHNSON_SPHERE, C_SHIG_CONTACT],
    confidence="high",
    tags=["hertz", "contact stress", "ball", "sphere", "ball bearing", "contact pressure", "point contact",
          "indentation", "ball on flat", "ball in socket", "rolling element"],
    golden=[
        Golden({"force": "100 N", "d1": "20 mm", "d2": "20 mm", "e1": "200 GPa", "nu1": 0.3, "e2": "200 GPa",
                "nu2": 0.3},
               {"effective_radius": 0.005, "effective_modulus": 1.098901099e11, "contact_radius": 1.505535106e-4,
                "max_pressure": 2.106491025e9, "approach": 4.533271908e-6}, rel_tol=1e-8,
               source="hand: R = 1/(100 + 100) = 5 mm; E* = 200e9/(2*0.91) = 1.0989011e11; a = (3*100*0.005/"
                      "(4*1.0989e11))^(1/3) = (3.4125e-12)^(1/3) = 1.5055351e-4 m (= Shigley's cbrt(3F/8*(2*0.91/E)/"
                      "(1/d1 + 1/d2))); p = 300/(2 pi a^2) = 2106.49 MPa; delta = a^2/R = 4.53327e-6 m", kind="hand"),
        Golden({"force": "100 N", "d1": "20 mm", "d2": "20 mm", "e1": "200 GPa", "nu1": 0.3, "e2": "200 GPa",
                "nu2": 0.3},
               {"tau_ratio_1": 0.31}, tol={"tau_ratio_1": 1e-2},
               source="Johnson, Contact Mechanics (1985) Ch. 4 / Shigley 10e Fig. 3-37: for nu = 0.3 the maximum "
                      "shear stress below a circular contact is ~0.31 p_max at z ~ 0.48 a", kind="published"),
        Golden({"force": "1 kN", "d1": "10 mm", "surface2": "flat", "e1": "200 GPa", "nu1": 0.3, "e2": "200 GPa",
                "nu2": 0.3},
               {"contact_radius": 3.243577058e-4, "max_pressure": 4.538297337e9, "approach": 2.104158427e-5},
               rel_tol=1e-8,
               source="hand: steel ball on steel flat: R = 5 mm; a = (3*1000*0.005/(4*1.0989e11))^(1/3) = 3.243577e-4 "
                      "m; p = 3000/(2 pi a^2) = 4538.30 MPa; delta = a^2/0.005 = 2.10416e-5 m", kind="hand"),
        Golden({"force": "100 N", "d1": "10 mm", "d2": "10.6 mm", "surface2": "concave", "e1": "200 GPa",
                "nu1": 0.3, "e2": "200 GPa", "nu2": 0.3},
               {"effective_radius": 0.0883333333, "contact_radius": 3.921110594e-4, "max_pressure": 3.105440432e8},
               rel_tol=1e-8,
               source="hand: ball in a 10.6 mm seat: 1/R = 200 - 188.679 -> R = 88.333 mm; a = (3*100*0.0883333/"
                      "(4*1.0989e11))^(1/3) = (6.02875e-11)^(1/3) = 3.921111e-4 m (a/R1 = 0.078, inside the 0.1 "
                      "limit); p = 300/(2 pi a^2) = 310.544 MPa", kind="hand"),
        Golden({"force": "1 kN", "d1": "10 mm", "d2": "10.6 mm", "surface2": "concave", "e1": "200 GPa", "nu1": 0.3,
                "e2": "200 GPa", "nu2": 0.3},
               raises="RangeError",
               source="hand: same seat at 1 kN: a = 8.447777e-4 m = 0.169 x the 5 mm ball radius > 0.1 -> refused "
                      "(too conforming / too much load for Hertz)", kind="hand"),
        Golden({"force": "1 kN", "d1": "10 mm", "d2": "10.001 mm", "surface2": "concave", "e1": "200 GPa", "nu1": 0.3,
                "e2": "200 GPa", "nu2": 0.3},
               raises="RangeError",
               source="hand: near-perfect conformity: R = 1/(200 - 199.98) = 50.005 m -> a = (3*1000*50.005/"
                      "(4*1.0989e11))^(1/3) = 6.99e-3 m, larger than the 5 mm ball radius -> refused", kind="hand"),
        Golden({"force": "100 kN", "d1": "2 mm", "surface2": "flat", "e1": "3.5 GPa", "nu1": 0.3, "e2": "3.5 GPa",
                "nu2": 0.3},
               raises="RangeError",
               source="hand: 2 mm polymer ball on a polymer flat at 100 kN: E* = 3.5e9/1.82 = 1.923e9; a = "
                      "(3*1e5*1e-3/(4*1.923e9))^(1/3) = 3.39e-3 m = 3.4 x the 1 mm ball radius -> refused", kind="hand"),
    ],
)
def hertz_contact_spheres(force, d1, d2, surface2, e1, nu1, e2, nu2):
    r = _eff(d1, d2, surface2)
    es = 1.0 / ((1 - nu1 ** 2) / e1 + (1 - nu2 ** 2) / e2)
    a = (3.0 * force * r / (4.0 * es)) ** (1.0 / 3.0)
    _check_hertz_size(a, "contact radius a", d1, d2, surface2)
    p = 3.0 * force / (2.0 * math.pi * a * a)
    z1, t1 = global_max(lambda z: _tau_sphere(z, nu1), 1e-6, 3.0)
    _, t2 = global_max(lambda z: _tau_sphere(z, nu2), 1e-6, 3.0)
    return {"contact_radius": a, "max_pressure": p, "mean_pressure": force / (math.pi * a * a), "approach": a * a / r,
            "effective_radius": r, "effective_modulus": es, "tau_max_1": t1 * p, "depth_tau_max_1": z1 * a,
            "tau_max_2": t2 * p, "tau_ratio_1": t1}


@calculator(
    id="hertz_contact_cylinders",
    title="Hertz contact of parallel cylinders (roller on roller, roller on flat, in a groove)",
    description="Half-width of the rectangular contact band, maximum contact pressure and maximum subsurface shear "
                "stress (with depth) for two parallel elastic cylinders of length l, a cylinder on a flat, or a "
                "cylinder in a conforming cylindrical groove (cam followers, rollers, wheels on rails, gear teeth "
                "approximation).",
    inputs=[Input("force", "N", "total normal force F over the length l", gt=0, aliases=("f", "load")),
            Input("length", "m", "contact length l of the cylinders", gt=0, aliases=("l",)),
            Input("d1", "m", "diameter of cylinder 1", gt=0),
            Input("d2", "m", "diameter of cylinder 2 / groove (omit for a flat)", gt=0, optional=True),
            _surface2(), *_mat_inputs()],
    outputs=[Output("half_width", "m", "half-width b of the contact band"),
             Output("max_pressure", "Pa", "peak contact pressure p_max = 2 F / (pi b l)"),
             Output("effective_radius", "m", "effective radius R = 1 / (1/R1 +/- 1/R2)"),
             Output("tau_max_1", "Pa", "maximum subsurface shear stress in body 1"),
             Output("depth_tau_max_1", "m", "depth of tau_max_1 below the surface"),
             Output("tau_max_2", "Pa", "maximum subsurface shear stress in body 2"),
             Output("tau_ratio_1", "1", "tau_max_1 / p_max: 0.300 at z = 0.786 b for nu1 >= 0.242; larger and "
                                        "shallower for lower nu (0.330 at 0.32 b for nu = 0.2, 0.5 at the surface "
                                        "for nu = 0)")],
    formula=["b = sqrt( (2 F / (pi l)) [(1 - nu1^2)/E1 + (1 - nu2^2)/E2] / (1/d1 +/- 1/d2) )",
             "p_max = 2 F / (pi b l)",
             ("sigma_x = -2 nu p (sqrt(1 + zeta^2) - zeta), sigma_y = -p ((1 + 2 zeta^2)/sqrt(1 + zeta^2) - 2 zeta), "
              "sigma_z = -p / sqrt(1 + zeta^2), zeta = z / b; tau_max = max_z of the largest principal shear",
              C_SHIG_CONTACT)],
    assumptions=["linear elastic, isotropic", "frictionless", "long cylinders (plane strain), uniform load along l",
                 "non-conforming surfaces (b small compared with the radii): refused when b exceeds 0.1 x the "
                 "smaller body radius (engcalc screening limit for Johnson's b << R condition, not a published "
                 "bound)"],
    citations=[C_JOHNSON_CYL, C_SHIG_CONTACT],
    confidence="high",
    tags=["hertz", "contact stress", "roller", "cylinder", "line contact", "cam follower", "wheel on rail",
          "roller bearing", "contact pressure", "pin in hole"],
    golden=[
        Golden({"force": "1 kN", "length": "20 mm", "d1": "20 mm", "d2": "20 mm", "e1": "200 GPa", "nu1": 0.3,
                "e2": "200 GPa", "nu2": 0.3},
               {"half_width": 5.382025608e-5, "max_pressure": 5.914313855e8, "effective_radius": 0.005}, rel_tol=1e-8,
               source="hand: b = sqrt(2*1000/(pi*0.02)*(2*0.91/200e9)/(1/0.02 + 1/0.02)) = sqrt(2.896620e-9) = "
                      "5.382026e-5 m (= Johnson sqrt(4 F' R/(pi E*)) with R = 5 mm); p = 2000/(pi*b*0.02) = "
                      "591.431 MPa", kind="hand"),
        Golden({"force": "1 kN", "length": "20 mm", "d1": "20 mm", "d2": "20 mm", "e1": "200 GPa", "nu1": 0.3,
                "e2": "200 GPa", "nu2": 0.3},
               {"tau_ratio_1": 0.300, "depth_tau_max_1": 4.2307e-5}, tol={"tau_ratio_1": 2e-3, "depth_tau_max_1": 1e-2},
               source="Shigley 10e Sec. 3-19 / Fig. 3-38 and Johnson (1985) Ch. 4: tau_max = 0.300 p_max at z = 0.786 b "
                      "(here 0.786*5.38203e-5 = 4.2303e-5 m)", kind="published"),
        Golden({"force": "1 kN", "length": "20 mm", "d1": "20 mm", "d2": "20 mm", "e1": "200 GPa", "nu1": 0,
                "e2": "200 GPa", "nu2": 0.3},
               {"tau_ratio_1": 0.5}, tol={"tau_ratio_1": 1e-4},
               source="hand (low Poisson ratio): nu1 = 0 -> sigma_x = 0; at the surface sigma_z = -p, so "
                      "(sigma_x - sigma_z)/2 = 0.5 p and it only falls with depth (= 1/(2 sqrt(1 + zeta^2))); "
                      "above the nu-independent 0.300", kind="hand"),
        Golden({"force": "1 kN", "length": "10 mm", "d1": "10 mm", "d2": "10.001 mm", "surface2": "concave",
                "e1": "200 GPa", "nu1": 0.3, "e2": "200 GPa", "nu2": 0.3},
               raises="RangeError",
               source="hand: roller in a near-conforming groove: R = 1/(200 - 199.98) = 50.005 m -> b = sqrt(2*1000/"
                      "(pi*0.01)*(2*0.91/200e9)*2*50.005) = 7.61e-3 m, larger than the 5 mm roller radius -> refused",
               kind="hand"),
    ],
)
def hertz_contact_cylinders(force, length, d1, d2, surface2, e1, nu1, e2, nu2):
    r = _eff(d1, d2, surface2)
    k = (1 - nu1 ** 2) / e1 + (1 - nu2 ** 2) / e2
    b = math.sqrt(2.0 * force / (math.pi * length) * k * 2.0 * r)
    _check_hertz_size(b, "half-width b", d1, d2, surface2)
    p = 2.0 * force / (math.pi * b * length)
    z1, t1 = global_max(lambda z: _tau_cyl(z, nu1), 1e-6, 3.0)
    _, t2 = global_max(lambda z: _tau_cyl(z, nu2), 1e-6, 3.0)
    return {"half_width": b, "max_pressure": p, "effective_radius": r, "tau_max_1": t1 * p, "depth_tau_max_1": z1 * b,
            "tau_max_2": t2 * p, "tau_ratio_1": t1}

