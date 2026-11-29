"""Shared citations, input factories and numeric helpers for the mechanics_solids domain (no calculators here).

Locator note: section / equation / table numbers below were written from the cited editions as remembered by
the builder; each locator also names the topic so the passage can be found if a number is off by one edition.
"""
from __future__ import annotations

import math

from engcalc.core import Input, cite

# ------------------------------------------------------------------------------------------------ sources
GERE8 = "J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013)"
SHIGLEY10 = ("R. G. Budynas, J. K. Nisbett, Shigley's Mechanical Engineering Design, 10th ed., McGraw-Hill "
             "Education (2015)")
ROARK8 = ("W. C. Young, R. G. Budynas, A. M. Sadegh, Roark's Formulas for Stress and Strain, 8th ed., "
          "McGraw-Hill (2012)")
ROARK7 = "W. C. Young, R. G. Budynas, Roark's Formulas for Stress and Strain, 7th ed., McGraw-Hill (2002)"
BEER7 = ("F. P. Beer, E. R. Johnston, J. T. DeWolf, D. F. Mazurek, Mechanics of Materials, 7th ed., McGraw-Hill "
         "Education (2015)")
BEER_STATICS11 = ("F. P. Beer, E. R. Johnston, D. F. Mazurek, Vector Mechanics for Engineers: Statics, 11th ed., "
                  "McGraw-Hill Education (2016)")
TIMO_GOODIER3 = "S. P. Timoshenko, J. N. Goodier, Theory of Elasticity, 3rd ed., McGraw-Hill (1970)"
TIMO_PLATES2 = ("S. Timoshenko, S. Woinowsky-Krieger, Theory of Plates and Shells, 2nd ed., McGraw-Hill "
                "(1959)")
JOHNSON_CM = "K. L. Johnson, Contact Mechanics, Cambridge University Press (1985)"
AISC360 = ("ANSI/AISC 360-16, Specification for Structural Steel Buildings, American Institute of Steel "
           "Construction (2016)")
AISC_MANUAL15 = "AISC Steel Construction Manual, 15th ed., American Institute of Steel Construction (2017)"
SMITH1961 = ("O. K. Smith, Eigenvalues of a symmetric 3 x 3 matrix, Communications of the ACM 4(4), p. 168 "
             "(1961)")

# ------------------------------------------------------------------------------------------------ citations
C_GERE_AXIAL = cite(GERE8, "Ch. 1 (normal stress and strain, Hooke's law, Poisson's ratio) and Ch. 2 "
                           "(changes in lengths of axially loaded members, delta = P L / (E A); strain energy "
                           "U = P^2 L / (2 E A))")
C_GERE_THERMAL = cite(GERE8, "Ch. 2 (thermal effects, misfits and prestrains: sigma = -E alpha dT for a fully "
                             "restrained bar)")
C_GERE_SHEAR = cite(GERE8, "Ch. 1 (shear stress and strain; average shear stress tau = V / A, bearing stress "
                           "sigma_b = F / (d t), single and double shear)")
C_GERE_TORSION = cite(GERE8, "Ch. 3 (torsion of circular bars and tubes: tau = T r / I_P, phi = T L / (G I_P); "
                             "transmission of power P = T omega; thin-walled tubes)")
C_GERE_G = cite(GERE8, "Ch. 3 (relationship between E, G and Poisson's ratio: G = E / (2 (1 + nu)))")
C_GERE_HOOKE = cite(GERE8, "Ch. 7 (Hooke's law for plane and triaxial stress; unit volume change and bulk "
                           "modulus K = E / (3 (1 - 2 nu)))")
C_GERE_TRANSFORM = cite(GERE8, "Ch. 7 (plane stress transformation Eqs. 7-4a,b; principal stresses and maximum "
                               "shear stresses; Mohr's circle)")
C_GERE_STRAIN = cite(GERE8, "Ch. 7 (plane strain: transformation, principal strains, strain gages and "
                            "rosettes)")
C_GERE_FLEXURE = cite(GERE8, "Ch. 5 (normal stresses in beams, flexure formula sigma = M y / I, section "
                             "modulus S = I / c)")
C_GERE_SHEARBEAM = cite(GERE8, "Ch. 5 (shear stresses in beams: tau = V Q / (I b); rectangular tau_max = "
                               "3V/(2A); circular 4V/(3A); thin-walled circular tube 2V/A; built-up beams and "
                               "shear flow q = V Q / I)")
C_GERE_BEAMTABLES = cite(GERE8, "App. H (deflections and slopes of beams), Table H-1 (cantilever beams) and "
                                "Table H-2 (simple beams)")
C_GERE_INDET = cite(GERE8, "Ch. 10 (statically indeterminate beams: propped cantilever and fixed-end beams)")
C_GERE_COMBINED = cite(GERE8, "Ch. 8 (applications of plane stress: pressure vessels, combined loadings) and "
                              "Ch. 11 (eccentric axial loads)")
C_GERE_VESSEL = cite(GERE8, "Ch. 8 (thin-walled spherical vessels sigma = p r / (2 t); cylindrical vessels "
                            "hoop sigma_1 = p r / t, longitudinal sigma_2 = p r / (2 t); r = inner radius, "
                            "valid for r / t > 10)")
C_GERE_COLUMNS = cite(GERE8, "Ch. 11 (columns: Euler load P_cr = pi^2 E I / L_e^2, effective length L_e = K L, "
                             "slenderness L_e / r; secant formula for eccentric loads)")
C_GERE_SECTIONS = cite(GERE8, "App. E (properties of plane areas) and App. D / Ch. 12 (centroids, moments of "
                              "inertia, parallel-axis theorem I = I_c + A d^2)")
C_SHIG_MOHR = cite(SHIGLEY10, "Sec. 3-6 (Mohr's circle for plane stress), Eqs. (3-8) to (3-10)")
C_SHIG_3D = cite(SHIGLEY10, "Sec. 3-7 (general three-dimensional stress: characteristic cubic "
                            "sigma^3 - I1 sigma^2 + I2 sigma - I3 = 0, tau_max = (sigma_1 - sigma_3) / 2)")
C_SHIG_STRAIN = cite(SHIGLEY10, "Sec. 3-8 (elastic strain: generalized Hooke's law for triaxial stress)")
C_SHIG_TORSION = cite(SHIGLEY10, "Sec. 3-12 (torsion: round bars, rectangular bars, closed thin-walled tubes "
                                 "tau = T / (2 A_m t), open thin-walled sections tau = 3 T / (L c^2))")
C_SHIG_FAILURE = cite(SHIGLEY10, "Ch. 5, Sec. 5-4 (maximum-shear-stress theory), Sec. 5-5 (distortion-energy "
                                 "theory, von Mises stress Eqs. (5-12), (5-14), (5-15))")
C_SHIG_BRITTLE = cite(SHIGLEY10, "Ch. 5, Sec. 5-9 (Brittle Coulomb-Mohr Eq. (5-31) and Modified Mohr Eq. (5-32) "
                                 "for brittle materials, plane stress with sigma_A >= sigma_B)")
C_SHIG_COLUMNS = cite(SHIGLEY10, "Sec. 4-12 (long columns with central loading, Euler), Sec. 4-13 "
                                 "(intermediate-length columns, J. B. Johnson parabola, transition slenderness "
                                 "(l/k)_1 = sqrt(2 pi^2 C E / S_y)), Sec. 4-14 (columns with eccentric loading, "
                                 "secant formula)")
C_SHIG_CYL = cite(SHIGLEY10, "Sec. 3-14 (stresses in pressurized cylinders: Lame tangential, radial and "
                             "longitudinal stresses; thin-wall average hoop stress p (d_i + t) / (2 t))")
C_SHIG_DISK = cite(SHIGLEY10, "Sec. 3-15 (stresses in rotating rings: tangential and radial stress of a "
                              "rotating disk of constant thickness)")
C_SHIG_CURVED = cite(SHIGLEY10, "Sec. 3-18 (curved beams in bending: Winkler-Bach theory, r_n = A / integral "
                                "dA / r, sigma_i = M c_i / (A e r_i), sigma_o = -M c_o / (A e r_o); Table 3-4 "
                                "neutral-axis radius of rectangular and circular sections)")
C_SHIG_CONTACT = cite(SHIGLEY10, "Sec. 3-19 (contact stresses: spherical contact Eqs. (3-72) to (3-74), "
                                 "cylindrical contact Eqs. (3-75) to (3-77); Figs. 3-37 and 3-38)")
C_SHIG_BEAMTABLE = cite(SHIGLEY10, "Table A-9 (shear, moment and deflection of beams)")
C_SHIG_MATERIALS = cite(SHIGLEY10, "Table A-5 (physical constants of materials)")
C_SHIG_EULER_C = cite(SHIGLEY10, "Table 4-2 (end-condition constants for Euler columns)")
C_ROARK_BEAMS = cite(ROARK8, "Table 8.1 (shear, moment, slope and deflection formulas for elastic straight "
                             "beams): case 1 concentrated intermediate load, case 2 distributed load, case 3 "
                             "concentrated moment; end conditions a (free-fixed), c (simply supported-fixed), "
                             "d (fixed-fixed), e (simply supported both ends)")
C_ROARK_TORSION = cite(ROARK8, "Table 10.7 (formulas for torsional properties and stresses in thick-walled "
                               "sections), case 4 (solid rectangular section)")
C_ROARK_THICK = cite(ROARK8, "Ch. 13, Table 13.5 (thick-walled pressure vessels: cylindrical and spherical "
                             "vessels under uniform internal and external pressure)")
C_ROARK_PLATES = cite(ROARK8, "Ch. 11, Table 11.4 (rectangular plates: case 1a all edges simply supported, "
                              "case 8a all edges fixed, uniform load over the entire plate, nu = 0.3)")
C_ROARK7_PLATES = cite(ROARK7, "Ch. 10, Table 26 (flat plates with straight boundaries: all edges simply "
                               "supported / all edges fixed, uniform load, nu = 0.3)")
C_TG_ELASTIC = cite(TIMO_GOODIER3, "Ch. 1 (Hooke's law; relations between the elastic constants E, G, nu, "
                                   "lambda and the bulk modulus)")
C_TG_DISK = cite(TIMO_GOODIER3, "Ch. 4 (two-dimensional problems in polar coordinates: rotating disks of uniform "
                                "thickness)")
C_TG_THICK_SPHERE = cite(TIMO_GOODIER3, "Ch. 12 (axially symmetrical stress distribution: hollow sphere under "
                                        "internal and external pressure)")
C_TWK_CIRC = cite(TIMO_PLATES2, "Ch. 3 (symmetrical bending of circular plates), Sec. 15 (uniformly loaded "
                                "circular plates: clamped and simply supported edges)")
C_TWK_STRIP = cite(TIMO_PLATES2, "Ch. 1 (bending of long rectangular plates to a cylindrical surface: uniformly "
                                 "loaded strip with simply supported or built-in edges)")
C_JOHNSON_SPHERE = cite(JOHNSON_CM, "Ch. 4 (normal contact of elastic solids, Hertz theory): circular contact "
                                    "a = (3 F R / (4 E*))^(1/3), p0 = 3 F / (2 pi a^2), approach delta = a^2 / R")
C_JOHNSON_CYL = cite(JOHNSON_CM, "Ch. 4 (two-dimensional contact of cylinders: half-width "
                                 "b = (4 F' R / (pi E*))^(1/2), p0 = 2 F' / (pi b); subsurface tau_1 max = 0.30 p0 "
                                 "at z = 0.78 b)")
C_AISC_E3 = cite(AISC360, "Chapter E, Sec. E3 (flexural buckling of members without slender elements), "
                          "Eqs. E3-1 to E3-4; Sec. E1 (phi_c = 0.90 LRFD, Omega_c = 1.67 ASD)")
C_AISC_K = cite(AISC360, "Commentary to Appendix 7, Table C-A-7.1 (approximate values of effective length "
                         "factor K: theoretical and recommended design values)")
C_AISC_BEAMS = cite(AISC_MANUAL15, "Part 3, Table 3-23 (shears, moments and deflections), 'beam fixed at one end, "
                                   "supported at other' and 'beam fixed at both ends' concentrated-load cases")
C_SMITH = cite(SMITH1961, "closed-form trigonometric eigenvalues of a real symmetric 3 x 3 matrix")
C_BEER_TORSION = cite(BEER7, "Sec. 3.12 (torsion of noncircular members), Table 3.1 (coefficients c1, c2 for "
                             "rectangular bars in torsion)")
C_BEER_RESULTANT = cite(BEER_STATICS11, "Ch. 2 (resultant of concurrent coplanar forces by rectangular "
                                        "components) and Ch. 3 (moment of a force about a point, "
                                        "M_O = x F_y - y F_x)")
C_BEER_BELT = cite(BEER_STATICS11, "Ch. 8 (friction), belt friction: T2 / T1 = exp(mu_s beta)")
C_BEER_CABLE = cite(BEER_STATICS11, "Ch. 7 (cables with distributed loads; parabolic cable: T0 = w L^2 / (8 h) for "
                                    "level supports, T = sqrt(T0^2 + w^2 x^2), length s = integral of "
                                    "sqrt(1 + (dy/dx)^2) dx)")

# ------------------------------------------------------------------------------------------------ inputs
E_NOTE = "no engineering solid exceeds ~1200 GPa (diamond ~1050 GPa)"


def inp_e(name: str = "youngs_modulus", what: str = "Young's modulus E of the material") -> Input:
    return Input(name, "Pa", f"{what}, e.g. '200 GPa' (steel), '70 GPa' (aluminium), '3.5 GPa' (PLA)", gt=0,
                 max="1200 GPa", range_note=E_NOTE,
                 fix="give E with a unit, e.g. '200 GPa' or '29000 ksi' (not MPa by mistake)")


def inp_g(name: str = "shear_modulus") -> Input:
    return Input(name, "Pa", "shear modulus G, e.g. '79.3 GPa' (steel), '26.9 GPa' (aluminium)", gt=0,
                 max="600 GPa", range_note="no engineering solid has G above ~600 GPa")


def inp_nu(name: str = "poisson_ratio") -> Input:
    return Input(name, "1", "Poisson's ratio nu (about 0.3 for metals)", gt=-1, lt=0.5,
                 range_note="isotropic stability requires -1 < nu < 0.5",
                 aliases=("nu", "poisson") if name == "poisson_ratio" else ())


def inp_i(name: str = "i", what: str = "second moment of area I about the bending (neutral) axis") -> Input:
    return Input(name, "m^4", f"{what}, e.g. '8e6 mm^4' or '110 in^4'", gt=0,
                 aliases=("moment_of_inertia", "second_moment", "area_moment") if name == "i" else ())


def inp_len(name: str = "length", what: str = "span (distance between supports) or member length L") -> Input:
    return Input(name, "m", what, gt=0, aliases=("span", "l") if name == "length" else ())


# ------------------------------------------------------------------------------------------------ numerics
def golden_max(f, lo: float, hi: float, iters: int = 200) -> tuple[float, float]:
    """Maximise a unimodal f on [lo, hi] by golden-section search. Returns (x, f(x))."""
    g = (math.sqrt(5.0) - 1.0) / 2.0
    a, b = lo, hi
    c = b - g * (b - a)
    d = a + g * (b - a)
    fc, fd = f(c), f(d)
    for _ in range(iters):
        if b - a <= 1e-15 * max(1.0, abs(a), abs(b)):
            break
        if fc > fd:
            b, d, fd = d, c, fc
            c = b - g * (b - a)
            fc = f(c)
        else:
            a, c, fc = c, d, fd
            d = a + g * (b - a)
            fd = f(d)
    x = (a + b) / 2.0
    return x, f(x)


def global_max(f, lo: float, hi: float, n: int = 2000, extra: tuple = ()) -> tuple[float, float]:
    """Maximise f on [lo, hi]: dense scan (plus the given extra points), then golden-section refinement in the
    bracket around the best scan point. Robust for piecewise-smooth beam responses."""
    pts = [lo + (hi - lo) * k / n for k in range(n + 1)] + [x for x in extra if lo <= x <= hi]
    best_x, best_f = lo, f(lo)
    for x in pts:
        fx = f(x)
        if fx > best_f:
            best_x, best_f = x, fx
    step = (hi - lo) / n
    a, b = max(lo, best_x - step), min(hi, best_x + step)
    x, fx = golden_max(f, a, b)
    if fx > best_f:
        return x, fx
    return best_x, best_f


def bisect_root(f, lo: float, hi: float, iters: int = 200) -> float:
    """Root of f on [lo, hi] (f(lo), f(hi) of opposite sign) by bisection."""
    flo = f(lo)
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        fm = f(mid)
        if fm == 0.0 or hi - lo <= 1e-15 * max(1.0, abs(mid)):
            return mid
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return 0.5 * (lo + hi)


def principal_3d(sx: float, sy: float, sz: float, txy: float, tyz: float, tzx: float) -> tuple[float, float, float]:
    """Principal stresses (descending) of a symmetric 3x3 stress tensor (O. K. Smith 1961 trigonometric form)."""
    p1 = txy * txy + tyz * tyz + tzx * tzx
    if p1 == 0.0:
        s = sorted((sx, sy, sz), reverse=True)
        return s[0], s[1], s[2]
    q = (sx + sy + sz) / 3.0
    p2 = (sx - q) ** 2 + (sy - q) ** 2 + (sz - q) ** 2 + 2.0 * p1
    p = math.sqrt(p2 / 6.0)
    bxx, byy, bzz = (sx - q) / p, (sy - q) / p, (sz - q) / p
    bxy, byz, bzx = txy / p, tyz / p, tzx / p
    det = (bxx * (byy * bzz - byz * byz) - bxy * (bxy * bzz - byz * bzx) + bzx * (bxy * byz - byy * bzx))
    r = max(-1.0, min(1.0, det / 2.0))
    phi = math.acos(r) / 3.0
    e1 = q + 2.0 * p * math.cos(phi)
    e3 = q + 2.0 * p * math.cos(phi + 2.0 * math.pi / 3.0)
    e2 = 3.0 * q - e1 - e3
    s = sorted((e1, e2, e3), reverse=True)
    return s[0], s[1], s[2]


def von_mises_principal(s1: float, s2: float, s3: float) -> float:
    return math.sqrt(max(0.0, 0.5 * ((s1 - s2) ** 2 + (s2 - s3) ** 2 + (s3 - s1) ** 2)))
