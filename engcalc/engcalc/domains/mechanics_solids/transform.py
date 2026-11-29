"""Stress transformation, Mohr's circle, 3-D principal stresses, static failure criteria and combined loading.
Sign convention (tensor): normal stress tension +; tau_xy positive acts in +y on the +x face. Angles are
measured counterclockwise from the x axis."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator

from ._refs import (C_GERE_COMBINED, C_GERE_FLEXURE, C_GERE_TORSION, C_GERE_TRANSFORM, C_SHIG_3D, C_SHIG_BRITTLE,
                    C_SHIG_FAILURE, C_SHIG_MOHR, C_SMITH, principal_3d, von_mises_principal)


def _st(name: str, what: str, default: bool = False) -> Input:
    if default:
        return Input(name, "Pa", what, default=0.0, default_note="0 = component absent")
    return Input(name, "Pa", what)


# ------------------------------------------------------------------------------------------------ transformation
@calculator(
    id="plane_stress_transformation",
    title="Plane stress transformation: stresses on an element rotated by theta",
    description="Normal and shear stresses on the faces of a plane-stress element rotated counterclockwise by "
                "angle theta from the x axis (e.g. stress along a weld or a fibre direction).",
    inputs=[_st("sigma_x", "normal stress on the x face (tension +)"), _st("sigma_y", "normal stress on the y face"),
            _st("tau_xy", "shear stress tau_xy (positive: +y direction on the +x face)"),
            Input("theta", "deg", "rotation of the new x1 axis from x, counterclockwise positive, e.g. '30 deg'",
                  min=-360, max=360)],
    outputs=[Output("sigma_x1", "Pa", "normal stress on the face normal to x1"),
             Output("sigma_y1", "Pa", "normal stress on the face normal to y1"),
             Output("tau_x1y1", "Pa", "shear stress on the rotated element")],
    formula=["sigma_x1 = (sx + sy)/2 + (sx - sy)/2 cos 2theta + txy sin 2theta",
             "tau_x1y1 = -(sx - sy)/2 sin 2theta + txy cos 2theta", "sigma_y1 = sx + sy - sigma_x1"],
    assumptions=["plane stress (sigma_z = tau_xz = tau_yz = 0)", "equilibrium of a small element (any material)"],
    citations=[C_GERE_TRANSFORM],
    confidence="high",
    tags=["stress transformation", "rotated element", "inclined plane", "plane stress", "stress on a plane",
          "weld direction", "oblique section"],
    golden=[
        Golden({"sigma_x": "16000 psi", "sigma_y": "6000 psi", "tau_xy": "4000 psi", "theta": "45 deg"},
               {"sigma_x1": "15000 psi", "sigma_y1": "7000 psi", "tau_x1y1": "-5000 psi"}, rel_tol=1e-9,
               source="hand: avg = 11000, (sx - sy)/2 = 5000, 2theta = 90 deg: sx1 = 11000 + 0 + 4000 = 15000 psi; "
                      "t = -5000*1 + 0 = -5000 psi; sy1 = 22000 - 15000 = 7000 psi", kind="hand"),
        Golden({"sigma_x": "100 MPa", "sigma_y": "0 MPa", "tau_xy": "0 MPa", "theta": "30 deg"},
               {"sigma_x1": "75 MPa", "sigma_y1": "25 MPa", "tau_x1y1": "-43.30127019 MPa"}, rel_tol=1e-9,
               source="hand: uniaxial 100 MPa at 30 deg: sx1 = 50 + 50*cos60 = 75; t = -50*sin60 = -43.30127; "
                      "sy1 = 25 MPa", kind="hand"),
    ],
)
def plane_stress_transformation(sigma_x, sigma_y, tau_xy, theta):
    t = math.radians(theta)
    a, b = (sigma_x + sigma_y) / 2.0, (sigma_x - sigma_y) / 2.0
    sx1 = a + b * math.cos(2 * t) + tau_xy * math.sin(2 * t)
    return {"sigma_x1": sx1, "sigma_y1": sigma_x + sigma_y - sx1,
            "tau_x1y1": -b * math.sin(2 * t) + tau_xy * math.cos(2 * t)}


# ------------------------------------------------------------------------------------------------ Mohr 2-D
@calculator(
    id="mohr_circle_plane_stress",
    title="Mohr's circle / principal stresses for plane stress (with max shear and von Mises)",
    description="Principal stresses, their direction, maximum in-plane and absolute shear stress, Mohr's circle "
                "centre and radius, and von Mises stress for a plane-stress state sigma_x, sigma_y, tau_xy.",
    inputs=[_st("sigma_x", "normal stress on the x face (tension +)"),
            _st("sigma_y", "normal stress on the y face", default=True),
            _st("tau_xy", "shear stress tau_xy (positive: +y direction on the +x face; Shigley 'cw' = negative)")],
    outputs=[Output("sigma_1", "Pa", "maximum in-plane principal stress"),
             Output("sigma_2", "Pa", "minimum in-plane principal stress"),
             Output("tau_max_in_plane", "Pa", "maximum in-plane shear stress = Mohr circle radius R"),
             Output("sigma_avg", "Pa", "centre of Mohr's circle (normal stress on the max-shear planes)"),
             Output("theta_p1", "deg", "angle from x to the sigma_1 direction (counterclockwise +)"),
             Output("theta_s1", "deg", "angle from x to the plane of maximum positive shear, theta_p1 - 45 deg"),
             Output("tau_max_absolute", "Pa", "absolute maximum shear including sigma_3 = 0 (out of plane)"),
             Output("von_mises", "Pa", "von Mises equivalent stress sqrt(sx^2 - sx sy + sy^2 + 3 txy^2)")],
    formula=["C = (sx + sy) / 2, R = sqrt(((sx - sy)/2)^2 + txy^2)", "sigma_1,2 = C +/- R",
             "theta_p1 = atan2(2 txy, sx - sy) / 2", "theta_s1 = theta_p1 - 45 deg",
             "tau_abs = max(|s1 - s2|, |s1|, |s2|) / 2",
             ("sigma_vm = sqrt(sx^2 - sx sy + sy^2 + 3 txy^2)", C_SHIG_FAILURE)],
    assumptions=["plane stress (third principal stress = 0)", "angle measured counterclockwise from x"],
    citations=[C_GERE_TRANSFORM, C_SHIG_MOHR],
    confidence="high",
    tags=["mohr's circle", "principal stress", "maximum shear stress", "plane stress", "von mises", "stress state",
          "principal angle", "combined stress", "biaxial stress"],
    golden=[
        Golden({"sigma_x": "12300 psi", "sigma_y": "-4200 psi", "tau_xy": "-4700 psi"},
               {"sigma_1": "13540 psi", "sigma_2": "-5440 psi", "tau_max_in_plane": "9490 psi", "theta_p1": -14.8,
                "sigma_avg": "4050 psi"}, rel_tol=4e-3,
               source="Gere & Goodno, Mechanics of Materials 8e, Example 7-3: sigma1 = 13,540 psi, sigma2 = -5,440 "
                      "psi, theta_p1 = -14.8 deg, tau_max = 9,490 psi (book rounds; exact 13544.9 / -5444.9 / "
                      "-14.835 deg / 9494.9)", kind="published"),
        Golden({"sigma_x": "80 MPa", "tau_xy": "-50 MPa"},
               {"sigma_1": "104 MPa", "sigma_2": "-24 MPa", "tau_max_in_plane": "64.0 MPa", "theta_p1": -25.7},
               rel_tol=2e-3,
               source="Shigley 10e Example 3-4: sigma_x = 80 MPa, tau_xy = 50 MPa cw (= -50 MPa tensor sign): "
                      "sigma1 = 104, sigma2 = -24, tau = 64.0 MPa, 2 phi_p = 51.3 deg cw -> -25.7 deg", kind="published"),
        Golden({"sigma_x": "80 MPa", "tau_xy": "-50 MPa"},
               {"sigma_1": "104.0312424 MPa", "von_mises": "117.8982612 MPa", "tau_max_absolute": "64.0312424 MPa",
                "theta_s1": -70.6700959}, rel_tol=1e-8,
               source="hand: R = sqrt(40^2 + 50^2) = 64.0312424; s1 = 104.0312424; vM = sqrt(80^2 + 3*50^2) = "
                      "sqrt(13900) = 117.8982612 MPa; theta_s1 = -25.6700959 - 45 = -70.6700959 deg; s2 < 0 < s1 so "
                      "tau_abs = R", kind="hand"),
    ],
)
def mohr_circle_plane_stress(sigma_x, sigma_y, tau_xy):
    c = (sigma_x + sigma_y) / 2.0
    r = math.hypot((sigma_x - sigma_y) / 2.0, tau_xy)
    s1, s2 = c + r, c - r
    tp = 0.0 if r == 0.0 else math.degrees(0.5 * math.atan2(2.0 * tau_xy, sigma_x - sigma_y))
    vm = math.sqrt(max(0.0, sigma_x ** 2 - sigma_x * sigma_y + sigma_y ** 2 + 3.0 * tau_xy ** 2))
    return {"sigma_1": s1, "sigma_2": s2, "tau_max_in_plane": r, "sigma_avg": c, "theta_p1": tp,
            "theta_s1": tp - 45.0, "tau_max_absolute": max(abs(s1 - s2), abs(s1), abs(s2)) / 2.0, "von_mises": vm}


# ------------------------------------------------------------------------------------------------ 3-D principal
@calculator(
    id="principal_stresses_3d",
    title="Principal stresses of a general 3-D stress state (invariants, max shear, von Mises)",
    description="Solves the characteristic cubic of a full 3-D stress tensor for the three principal stresses, and "
                "returns the stress invariants, absolute maximum shear stress, von Mises and octahedral shear "
                "stress. Omitted components are zero.",
    inputs=[_st("sigma_x", "normal stress x", True), _st("sigma_y", "normal stress y", True),
            _st("sigma_z", "normal stress z", True), _st("tau_xy", "shear stress xy", True),
            _st("tau_yz", "shear stress yz", True), _st("tau_zx", "shear stress zx", True)],
    outputs=[Output("sigma_1", "Pa", "largest principal stress"), Output("sigma_2", "Pa", "intermediate principal"),
             Output("sigma_3", "Pa", "smallest principal stress"),
             Output("tau_max", "Pa", "absolute maximum shear (sigma_1 - sigma_3) / 2"),
             Output("von_mises", "Pa", "von Mises equivalent stress"),
             Output("tau_octahedral", "Pa", "octahedral shear stress sqrt(2)/3 * von Mises"),
             Output("i1", "Pa", "first invariant sx + sy + sz"),
             Output("i2", "Pa^2", "second invariant sx sy + sy sz + sz sx - txy^2 - tyz^2 - tzx^2"),
             Output("i3", "Pa^3", "third invariant (determinant of the stress tensor)")],
    formula=[("sigma^3 - I1 sigma^2 + I2 sigma - I3 = 0", C_SHIG_3D),
             ("roots by the trigonometric method: q = I1/3, p = sqrt(tr((S - qI)^2)/6), "
              "phi = acos(det((S - qI)/p)/2)/3, s = q + 2p cos(phi + 2 pi k/3)", C_SMITH),
             "tau_max = (sigma_1 - sigma_3) / 2",
             ("sigma_vm = sqrt(((s1 - s2)^2 + (s2 - s3)^2 + (s3 - s1)^2) / 2)", C_SHIG_FAILURE)],
    assumptions=["symmetric stress tensor (tau_xy = tau_yx etc.)"],
    citations=[C_SHIG_3D],
    confidence="high",
    tags=["principal stresses 3d", "triaxial stress", "stress tensor", "eigenvalues", "invariants",
          "absolute maximum shear", "octahedral shear", "von mises 3d", "three-dimensional stress"],
    golden=[
        Golden({"sigma_x": "50 MPa", "sigma_y": "-20 MPa", "sigma_z": "10 MPa"},
               {"sigma_1": "50 MPa", "sigma_2": "10 MPa", "sigma_3": "-20 MPa", "tau_max": "35 MPa"}, rel_tol=1e-12,
               source="hand: no shear -> principal stresses are the normal stresses sorted; tau = (50 + 20)/2 = 35 MPa",
               kind="hand"),
        Golden({"sigma_x": "2 MPa", "sigma_y": "2 MPa", "sigma_z": "5 MPa", "tau_xy": "1 MPa"},
               {"sigma_1": "5 MPa", "sigma_2": "3 MPa", "sigma_3": "1 MPa", "i1": 9e6, "i2": 23e12, "i3": 15e18},
               rel_tol=1e-9,
               source="hand: [[2,1,0],[1,2,0],[0,0,5]] MPa has eigenvalues 2 +/- 1 and 5 -> 5, 3, 1 MPa; "
                      "I1 = 9, I2 = 4 + 10 + 10 - 1 = 23 (= 5*3 + 3*1 + 1*5), I3 = 5*(4 - 1) = 15", kind="hand"),
        Golden({"sigma_x": "10 MPa", "sigma_y": "10 MPa", "sigma_z": "10 MPa", "tau_xy": "10 MPa",
                "tau_yz": "10 MPa", "tau_zx": "10 MPa"},
               {"sigma_1": "30 MPa", "sigma_2": 0.0, "sigma_3": 0.0, "von_mises": "30 MPa",
                "tau_octahedral": "14.14213562 MPa"}, rel_tol=1e-9, abs_tol=1e-3,
               source="hand: 10 MPa * ones(3,3) has eigenvalues 30, 0, 0 MPa; vM = sqrt((30^2 + 0 + 30^2)/2) = 30; "
                      "tau_oct = sqrt(2)/3*30 = 14.142136 MPa", kind="hand"),
    ],
)
def principal_stresses_3d(sigma_x, sigma_y, sigma_z, tau_xy, tau_yz, tau_zx):
    s1, s2, s3 = principal_3d(sigma_x, sigma_y, sigma_z, tau_xy, tau_yz, tau_zx)
    vm = von_mises_principal(s1, s2, s3)
    i1 = sigma_x + sigma_y + sigma_z
    i2 = (sigma_x * sigma_y + sigma_y * sigma_z + sigma_z * sigma_x - tau_xy ** 2 - tau_yz ** 2 - tau_zx ** 2)
    i3 = (sigma_x * sigma_y * sigma_z + 2 * tau_xy * tau_yz * tau_zx - sigma_x * tau_yz ** 2 - sigma_y * tau_zx ** 2
          - sigma_z * tau_xy ** 2)
    return {"sigma_1": s1, "sigma_2": s2, "sigma_3": s3, "tau_max": (s1 - s3) / 2.0, "von_mises": vm,
            "tau_octahedral": math.sqrt(2.0) / 3.0 * vm, "i1": i1, "i2": i2, "i3": i3}


# ------------------------------------------------------------------------------------------------ ductile yield
@calculator(
    id="yield_safety_factor_ductile",
    title="Static yield check of a ductile material: von Mises (DE) and Tresca (MSS) safety factors",
    description="Safety factors against yielding of a ductile material (steel, aluminium) under a general stress "
                "state, by the distortion-energy (von Mises) and maximum-shear-stress (Tresca) theories. "
                "Omitted stress components are zero (plane stress: give sigma_x, sigma_y, tau_xy).",
    inputs=[_st("sigma_x", "normal stress x (tension +)", True), _st("sigma_y", "normal stress y", True),
            _st("sigma_z", "normal stress z", True), _st("tau_xy", "shear stress xy", True),
            _st("tau_yz", "shear stress yz", True), _st("tau_zx", "shear stress zx", True),
            Input("yield_strength", "Pa", "tensile yield strength S_y, e.g. '250 MPa', '50 ksi'", gt=0,
                  max="5000 MPa", aliases=("sy",))],
    outputs=[Output("von_mises", "Pa", "von Mises equivalent stress"),
             Output("tau_max", "Pa", "absolute maximum shear stress (sigma_1 - sigma_3) / 2"),
             Output("n_von_mises", "1", "safety factor S_y / sigma_vm (distortion energy)"),
             Output("n_tresca", "1", "safety factor S_y / (sigma_1 - sigma_3) (maximum shear stress)"),
             Output("yields", "bool", "true if either safety factor is below 1")],
    formula=["principal stresses s1 >= s2 >= s3 of the 3-D tensor",
             "sigma_vm = sqrt(((s1 - s2)^2 + (s2 - s3)^2 + (s3 - s1)^2) / 2)",
             "n_DE = S_y / sigma_vm", "n_MSS = S_y / (s1 - s3)"],
    assumptions=["ductile, isotropic material with equal tensile and compressive yield", "static loading (no "
                 "fatigue)", "stress concentrations included in the given stresses if relevant"],
    citations=[C_SHIG_FAILURE, C_SHIG_3D],
    confidence="high",
    tags=["factor of safety", "safety factor", "yield", "von mises", "distortion energy", "tresca",
          "maximum shear stress theory", "failure criterion", "ductile", "static failure", "strength check"],
    golden=[
        Golden({"sigma_x": "60 ksi", "sigma_y": "40 ksi", "tau_xy": "-15 ksi", "yield_strength": "100 ksi"},
               {"von_mises": "58.94913 ksi", "n_von_mises": 1.6963779, "n_tresca": 1.4699882, "yields": False},
               rel_tol=1e-6,
               source="hand (stress state of Shigley 10e Example 5-1(b)): vM = sqrt(3600 - 2400 + 1600 + 3*225) = "
                      "sqrt(3475) = 58.949 ksi -> n = 1.696 (book 1.70); sigma_A = 50 + 18.028 = 68.028, sigma_B = "
                      "31.972, sigma_3 = 0 -> n_MSS = 100/68.028 = 1.470 (book 1.47)", kind="hand"),
        Golden({"sigma_y": "40 ksi", "tau_xy": "45 ksi", "yield_strength": "100 ksi"},
               {"von_mises": "87.607077 ksi", "n_von_mises": 1.1414603, "n_tresca": 1.0153462}, rel_tol=1e-6,
               source="hand (stress state of Shigley 10e Example 5-1(c)): vM = sqrt(1600 + 3*2025) = sqrt(7675) = "
                      "87.607; n = 1.1415; sigma_1,3 = 20 +/- 49.244 -> n_MSS = 100/98.489 = 1.0153", kind="hand"),
        Golden({"sigma_x": "30 ksi", "sigma_y": "30 ksi", "sigma_z": "30 ksi", "yield_strength": "100 ksi"},
               raises="RangeError", source="hydrostatic stress: both criteria give an infinite safety factor -> "
                                           "refused with explanation (Shigley Example 5-1(e))", kind="hand"),
    ],
)
def yield_safety_factor_ductile(sigma_x, sigma_y, sigma_z, tau_xy, tau_yz, tau_zx, yield_strength):
    s1, s2, s3 = principal_3d(sigma_x, sigma_y, sigma_z, tau_xy, tau_yz, tau_zx)
    vm = von_mises_principal(s1, s2, s3)
    scale = max(abs(s1), abs(s3), 1e-300)
    if vm <= 1e-12 * scale or vm == 0.0:
        raise RangeError("the stress state is zero or purely hydrostatic: von Mises and Tresca stresses are 0 and "
                         "the yield safety factor is unbounded (ductile metals do not yield under hydrostatic "
                         "stress)", fix="check the stress inputs; brittle fracture may still govern")
    n_vm = yield_strength / vm
    n_tr = yield_strength / (s1 - s3)
    return {"von_mises": vm, "tau_max": (s1 - s3) / 2.0, "n_von_mises": n_vm, "n_tresca": n_tr,
            "yields": bool(n_vm < 1.0 or n_tr < 1.0)}


# ------------------------------------------------------------------------------------------------ brittle
@calculator(
    id="brittle_fracture_mohr",
    title="Brittle material fracture check: Brittle Coulomb-Mohr and Modified Mohr safety factors",
    description="Safety factors against fracture of a brittle material (cast iron, ceramics, some printed parts) "
                "with different tensile and compressive ultimate strengths, for plane stress.",
    inputs=[_st("sigma_x", "normal stress x (tension +)"), _st("sigma_y", "normal stress y", True),
            _st("tau_xy", "shear stress xy", True),
            Input("s_ut", "Pa", "ultimate tensile strength S_ut", gt=0, aliases=("sut",)),
            Input("s_uc", "Pa", "ultimate compressive strength S_uc as a POSITIVE magnitude", gt=0, aliases=("suc",))],
    outputs=[Output("sigma_a", "Pa", "larger in-plane principal stress"),
             Output("sigma_b", "Pa", "smaller in-plane principal stress"),
             Output("n_brittle_coulomb_mohr", "1", "safety factor by Brittle Coulomb-Mohr (BCM)"),
             Output("n_modified_mohr", "1", "safety factor by Modified Mohr (MM)")],
    formula=["BCM: sA >= sB >= 0: n = Sut/sA; sA >= 0 >= sB: 1/n = sA/Sut - sB/Suc; 0 >= sA >= sB: n = -Suc/sB",
             "MM: sA >= sB >= 0 or (sA >= 0 >= sB and |sB/sA| <= 1): n = Sut/sA; sA >= 0 >= sB and |sB/sA| > 1: "
             "1/n = (Suc - Sut) sA / (Suc Sut) - sB/Suc; 0 >= sA >= sB: n = -Suc/sB"],
    assumptions=["brittle, isotropic material", "plane stress (third principal stress = 0)", "static loading"],
    citations=[C_SHIG_BRITTLE],
    confidence="high",
    tags=["brittle", "cast iron", "coulomb-mohr", "modified mohr", "fracture", "safety factor", "failure criterion",
          "compressive strength", "ceramic", "brittle failure"],
    golden=[
        Golden({"sigma_x": "20 ksi", "sigma_y": "-30 ksi", "s_ut": "31 ksi", "s_uc": "109 ksi"},
               {"n_brittle_coulomb_mohr": 1.0864952, "n_modified_mohr": 1.3570281}, rel_tol=1e-6,
               source="hand (ASTM 30 cast iron strengths Sut = 31, Suc = 109 kpsi as in Shigley Ch. 5): BCM 1/n = "
                      "20/31 + 30/109 = 0.920390 -> 1.08650; MM |sB/sA| = 1.5 > 1: 1/n = 78*20/(109*31) + 30/109 = "
                      "0.461675 + 0.275229 -> 1.35703", kind="hand"),
        Golden({"sigma_x": "15 ksi", "sigma_y": "5 ksi", "s_ut": "31 ksi", "s_uc": "109 ksi"},
               {"n_brittle_coulomb_mohr": 2.0666667, "n_modified_mohr": 2.0666667}, rel_tol=1e-6,
               source="hand: biaxial tension, both theories n = Sut/sA = 31/15 = 2.066667", kind="hand"),
        Golden({"sigma_x": "-50 ksi", "sigma_y": "-20 ksi", "s_ut": "31 ksi", "s_uc": "109 ksi"},
               {"sigma_a": "-20 ksi", "n_brittle_coulomb_mohr": 2.18, "n_modified_mohr": 2.18}, rel_tol=1e-9,
               source="hand: biaxial compression, n = Suc/|sB| = 109/50 = 2.18", kind="hand"),
    ],
)
def brittle_fracture_mohr(sigma_x, sigma_y, tau_xy, s_ut, s_uc):
    c = (sigma_x + sigma_y) / 2.0
    r = math.hypot((sigma_x - sigma_y) / 2.0, tau_xy)
    sa, sb = c + r, c - r
    if abs(sa) == 0.0 and abs(sb) == 0.0:
        raise RangeError("zero stress state: safety factor unbounded", fix="give the stresses")
    if sb >= 0:
        n_bcm = s_ut / sa
        n_mm = n_bcm
    elif sa <= 0:
        n_bcm = -s_uc / sb
        n_mm = n_bcm
    else:
        n_bcm = 1.0 / (sa / s_ut - sb / s_uc)
        if abs(sb / sa) <= 1.0:
            n_mm = s_ut / sa
        else:
            n_mm = 1.0 / ((s_uc - s_ut) * sa / (s_uc * s_ut) - sb / s_uc)
    return {"sigma_a": sa, "sigma_b": sb, "n_brittle_coulomb_mohr": n_bcm, "n_modified_mohr": n_mm}


# ------------------------------------------------------------------------------------------------ shaft
@calculator(
    id="shaft_combined_stress",
    title="Round shaft under bending + torsion + axial load: stresses and static safety factors",
    description="Maximum bending, axial and torsional stresses at the outer surface of a solid or hollow round "
                "shaft, the resulting von Mises and Tresca stresses and static yield safety factors.",
    inputs=[Input("d_outer", "m", "shaft outer diameter", gt=0, aliases=("diameter", "d")),
            Input("d_inner", "m", "bore diameter for a hollow shaft (omit for solid)", min=0, optional=True),
            Input("moment", "N*m", "bending moment magnitude M at the section", min=0, aliases=("m", "bending_moment")),
            Input("torque", "N*m", "torque magnitude T at the section", min=0, aliases=("t",)),
            Input("axial_force", "N", "axial force (tension +, compression -)", default=0.0,
                  default_note="0 = no axial load"),
            Input("yield_strength", "Pa", "tensile yield strength S_y", gt=0, max="5000 MPa", aliases=("sy",))],
    outputs=[Output("sigma_bending", "Pa", "bending stress 32 M do / (pi (do^4 - di^4))"),
             Output("sigma_axial", "Pa", "axial stress F / A (sign of F)"),
             Output("sigma_max", "Pa", "largest normal-stress magnitude at the critical fibre sigma_b + |sigma_a|"),
             Output("tau_torsion", "Pa", "torsional shear stress 16 T do / (pi (do^4 - di^4))"),
             Output("von_mises", "Pa", "von Mises stress sqrt(sigma^2 + 3 tau^2)"),
             Output("tau_max", "Pa", "maximum shear stress sqrt((sigma/2)^2 + tau^2)"),
             Output("n_von_mises", "1", "static yield safety factor S_y / sigma_vm"),
             Output("n_tresca", "1", "static yield safety factor S_y / (2 tau_max)")],
    formula=[("sigma_b = M c / I = 32 M do / (pi (do^4 - di^4))", C_GERE_FLEXURE),
             ("tau = T c / J = 16 T do / (pi (do^4 - di^4))", C_GERE_TORSION), "sigma_a = 4 F / (pi (do^2 - di^2))",
             ("sigma_vm = sqrt(sigma^2 + 3 tau^2), tau_max = sqrt((sigma/2)^2 + tau^2)", C_SHIG_FAILURE)],
    assumptions=["stresses at the outer fibre where bending and torsion peak together", "static loading: for "
                 "rotating shafts the bending stress alternates - use a fatigue (Goodman / DE-Goodman) check",
                 "no stress concentration (multiply by Kt / Kts at shoulders, keyways)", "transverse shear neglected"],
    citations=[C_GERE_COMBINED, C_SHIG_FAILURE],
    confidence="high",
    tags=["shaft", "combined loading", "bending and torsion", "von mises", "tresca", "axle", "drive shaft",
          "safety factor", "shaft stress", "torque and moment"],
    constraints=[Constraint("d_inner < d_outer", lambda v: v["d_inner"] is None or v["d_inner"] < v["d_outer"],
                            fix="the bore must be smaller than the outer diameter")],
    golden=[
        Golden({"d_outer": "50 mm", "moment": "1 kN*m", "torque": "1.5 kN*m", "yield_strength": "350 MPa"},
               {"sigma_bending": "81.4873309 MPa", "tau_torsion": "61.1154981 MPa", "von_mises": "133.5870407 MPa",
                "n_von_mises": 2.6200146, "tau_max": "73.4516874 MPa", "n_tresca": 2.3825184}, rel_tol=1e-7,
               source="hand: sigma = 32*1000/(pi*0.05^3) = 81.48733 MPa; tau = 16*1500/(pi*0.05^3) = 61.11550 MPa; "
                      "vM = sqrt(81.48733^2 + 3*61.11550^2) = 133.58704 MPa; n = 350/133.587 = 2.62001; tau_max = "
                      "sqrt(40.74367^2 + 61.1155^2) = 73.45169 MPa; n_T = 350/146.9034 = 2.38252", kind="hand"),
        Golden({"d_outer": "60 mm", "d_inner": "40 mm", "moment": "2 kN*m", "torque": "0 N*m",
                "axial_force": "-50 kN", "yield_strength": "250 MPa"},
               {"sigma_bending": "117.5298041 MPa", "sigma_axial": "-31.8309886 MPa", "sigma_max": "149.3607927 MPa",
                "n_von_mises": 1.6737994}, rel_tol=1e-7,
               source="hand: I = pi*(0.06^4 - 0.04^4)/64 = 5.105088e-7 m^4; sigma_b = 2000*0.03/5.105088e-7 = "
                      "117.52980 MPa; A = pi*(0.06^2 - 0.04^2)/4 = 1.5707963e-3 m^2; sigma_a = -50000/1.5708e-3 = "
                      "-31.83099 MPa; compression fibre |-117.53 - 31.83| = 149.36079 MPa; n = 250/149.36 = 1.67380",
               kind="hand"),
    ],
)
def shaft_combined_stress(d_outer, d_inner, moment, torque, axial_force, yield_strength):
    do, di = d_outer, (d_inner or 0.0)
    k4 = math.pi * (do ** 4 - di ** 4)
    sb = 32.0 * moment * do / k4
    sa = 4.0 * axial_force / (math.pi * (do * do - di * di))
    s = sb + abs(sa)
    tau = 16.0 * torque * do / k4
    vm = math.sqrt(s * s + 3.0 * tau * tau)
    tm = math.sqrt((s / 2.0) ** 2 + tau * tau)
    if vm == 0.0:
        raise RangeError("all loads are zero: no stress, safety factor unbounded", fix="give M, T or F")
    return {"sigma_bending": sb, "sigma_axial": sa, "sigma_max": s, "tau_torsion": tau, "von_mises": vm,
            "tau_max": tm, "n_von_mises": yield_strength / vm, "n_tresca": yield_strength / (2.0 * tm)}


# ------------------------------------------------------------------------------------------------ axial + bending
@calculator(
    id="combined_axial_biaxial_bending",
    title="Axial force plus bending about one or both axes: max and min normal stress",
    description="Normal stresses at the extreme corners of a doubly symmetric section (rectangle, I, box, round) "
                "carrying an axial force and bending moments about both principal axes, e.g. an eccentrically "
                "loaded post or a bracket.",
    inputs=[Input("axial_force", "N", "axial force P (tension +, compression -)", aliases=("p",)),
            Input("moment_x", "N*m", "bending moment magnitude about the x (strong) axis", min=0, aliases=("mx",)),
            Input("moment_y", "N*m", "bending moment magnitude about the y axis", min=0, default=0.0,
                  default_note="0 = uniaxial bending", aliases=("my",)),
            Input("area", "m^2", "cross-sectional area A", gt=0),
            Input("i_x", "m^4", "second moment about x", gt=0),
            Input("c_y", "m", "distance from the x axis to the extreme fibre", gt=0),
            Input("i_y", "m^4", "second moment about y (needed when moment_y > 0)", gt=0, optional=True),
            Input("c_x", "m", "distance from the y axis to the extreme fibre (needed when moment_y > 0)", gt=0,
                  optional=True)],
    outputs=[Output("sigma_axial", "Pa", "P / A"), Output("sigma_bending_x", "Pa", "M_x c_y / I_x"),
             Output("sigma_bending_y", "Pa", "M_y c_x / I_y"),
             Output("sigma_max", "Pa", "most tensile corner stress P/A + Mx cy/Ix + My cx/Iy"),
             Output("sigma_min", "Pa", "most compressive corner stress P/A - Mx cy/Ix - My cx/Iy"),
             Output("full_compression", "bool", "true if the whole section is in compression (sigma_max <= 0)")],
    formula=["sigma = P/A +/- M_x c_y / I_x +/- M_y c_x / I_y (superposition)"],
    assumptions=["linear elastic, small deflection (no P-delta amplification: see column_secant_formula for "
                 "slender columns)", "doubly symmetric section with corners at (c_x, c_y)", "bending about the "
                 "principal axes"],
    citations=[C_GERE_COMBINED, C_GERE_FLEXURE],
    confidence="high",
    tags=["combined stress", "axial and bending", "eccentric load", "biaxial bending", "superposition", "post",
          "bracket", "kern", "P/A + Mc/I"],
    constraints=[Constraint("i_y and c_x given when moment_y > 0",
                            lambda v: v["moment_y"] == 0 or (v["i_y"] is not None and v["c_x"] is not None),
                            fix="give i_y and c_x for bending about the y axis")],
    golden=[
        Golden({"axial_force": "-100 kN", "moment_x": "10 kN*m", "area": "0.02 m^2", "i_x": "6.6666667e-5 m^4",
                "c_y": "0.1 m"},
               {"sigma_axial": "-5 MPa", "sigma_bending_x": "15 MPa", "sigma_max": "10 MPa", "sigma_min": "-20 MPa",
                "full_compression": False}, rel_tol=1e-6,
               source="hand: 100x200 mm rectangle: P/A = -100e3/0.02 = -5 MPa; Mc/I = 10e3*0.1/6.6667e-5 = 15 MPa; "
                      "max = 10, min = -20 MPa", kind="hand"),
        Golden({"axial_force": "0 N", "moment_x": "10 kN*m", "moment_y": "2 kN*m", "area": "0.02 m^2",
                "i_x": "6.6666667e-5 m^4", "c_y": "0.1 m", "i_y": "1.6666667e-5 m^4", "c_x": "0.05 m"},
               {"sigma_bending_y": "6 MPa", "sigma_max": "21 MPa", "sigma_min": "-21 MPa"}, rel_tol=1e-6,
               source="hand: My cx/Iy = 2000*0.05/1.66667e-5 = 6 MPa; max = 15 + 6 = 21 MPa, min = -21 MPa",
               kind="hand"),
    ],
)
def combined_axial_biaxial_bending(axial_force, moment_x, moment_y, area, i_x, c_y, i_y, c_x):
    sa = axial_force / area
    sbx = moment_x * c_y / i_x
    sby = moment_y * c_x / i_y if moment_y > 0 else 0.0
    smax = sa + sbx + sby
    return {"sigma_axial": sa, "sigma_bending_x": sbx, "sigma_bending_y": sby, "sigma_max": smax,
            "sigma_min": sa - sbx - sby, "full_compression": bool(smax <= 0)}
