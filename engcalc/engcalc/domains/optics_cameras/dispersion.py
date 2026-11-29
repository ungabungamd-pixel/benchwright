"""Optical materials and dispersion: Sellmeier index, Abbe number, chromatic focal shift, thin achromatic doublet,
quarter-wave antireflection coating, step-index optical fibre NA and V-number."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite, get_table

from ._refs import HECHT_CHROM, HECHT_FIBER, HECHT_FILMS, HECHT_FRESNEL, SALEH_FIBER, SMITH_CHROM

SCHOTT_TIE29 = cite("SCHOTT AG, Technical Information TIE-29: Refractive Index and Dispersion (2016)",
                    "spectral lines used for n_d, n_F, n_C: d = 587.5618 nm (He), F = 486.1327 nm (H), "
                    "C = 656.2725 nm (H); Sellmeier formula n^2 - 1 = sum B_i lambda^2/(lambda^2 - C_i)")

LINE_D_UM = 0.5875618
LINE_F_UM = 0.4861327
LINE_C_UM = 0.6562725
_N_RANGE = dict(min=1.0, max=4.5, range_note="optical media: air 1.0, water 1.33, glasses 1.4-2.0, "
                                             "germanium about 4.0 in the infrared")


def _sellmeier_n(row: dict, lam_um: float) -> float:
    l2 = lam_um * lam_um
    s = 1.0
    for b, c in ((row["b1"], row["c1"]), (row["b2"], row["c2"]), (row["b3"], row["c3"])):
        if b != 0.0:
            s += b * l2 / (l2 - c)
    return math.sqrt(s)


@calculator(
    id="refractive_index_sellmeier",
    title="Refractive index vs wavelength (Sellmeier): BK7, fused silica, CaF2, sapphire, PMMA, PC",
    description="Refractive index of a tabulated optical material at any wavelength inside its fit range from "
                "the Sellmeier dispersion formula, plus n_d, n_F, n_C and the Abbe number V_d computed from the "
                "same formula.",
    inputs=[Input("material", description="optical material (row of optics_cameras.sellmeier)",
                  table="optics_cameras.sellmeier"),
            Input("wavelength", "nm", "vacuum/air wavelength (the fits use air wavelengths)", gt=100, max=20000,
                  range_note="each material has its own validity range (checked against the table)")],
    outputs=[Output("n", "1", "refractive index at the wavelength"),
             Output("n_d", "1", "index at the helium d line 587.5618 nm"),
             Output("n_f", "1", "index at the hydrogen F line 486.1327 nm"),
             Output("n_c", "1", "index at the hydrogen C line 656.2725 nm"),
             Output("abbe_number", "1", "Abbe number V_d = (n_d - 1)/(n_F - n_C)")],
    formula=["n^2 - 1 = B1 L^2/(L^2 - C1) + B2 L^2/(L^2 - C2) + B3 L^2/(L^2 - C3), L in um, C_i in um^2",
             "V_d = (n_d - 1)/(n_F - n_C)"],
    assumptions=["room temperature (as measured by each source)", "isotropic material (sapphire: ordinary ray)",
                 "wavelength inside the fit's validity range"],
    citations=[SCHOTT_TIE29, HECHT_CHROM],
    confidence="high",
    accuracy="Sellmeier fits reproduce the measured indices to about 1e-5 (glasses, crystals) inside their range; "
             "the one-term polymer fits are coarser (their Abbe number is not reliable)",
    tags=["refractive index", "sellmeier", "dispersion", "bk7", "fused silica", "quartz", "caf2", "sapphire",
          "acrylic", "pmma", "polycarbonate", "abbe number", "glass index"],
    golden=[
        Golden({"material": "n_bk7", "wavelength": "587.5618 nm"}, {"n": 1.5168, "n_d": 1.5168,
                                                                    "abbe_number": 64.17},
               tol={"n": 3e-5, "n_d": 3e-5, "abbe_number": 1e-3},
               source="SCHOTT N-BK7 data sheet: n_d = 1.51680, V_d = 64.17", kind="published"),
        Golden({"material": "fused_silica", "wavelength": "587.5618 nm"}, {"n": 1.4584637},
               source="hand (Malitson 1965 formula): L^2 = 0.34522887; terms 0.6961663 L^2/(L^2 - 0.0046791) = "
                      "0.7057316, 0.4079426 L^2/(L^2 - 0.0135121) = 0.4245596, 0.8974794 L^2/(L^2 - 97.934) = "
                      "-0.0031749; n = sqrt(1 + 1.1271163) = 1.4584637", kind="hand"),
        Golden({"material": "pmma_acrylic", "wavelength": "589.3 nm"}, {"n": 1.4905364},
               source="hand (Sultanova fit): L^2 = 0.34727449; 1.1819 L^2/(L^2 - 0.011313) = 1.2216987; n = "
                      "sqrt(2.2216987) = 1.4905364", kind="hand"),
        Golden({"material": "n_bk7", "wavelength": "3000 nm"}, raises="RangeError",
               source="3 um is outside the N-BK7 fit range 0.3-2.5 um -> refused", kind="hand"),
    ],
)
def refractive_index_sellmeier(material, wavelength):
    row = get_table("optics_cameras.sellmeier").lookup(
        {"material": material}, None, ["b1", "b2", "b3", "c1", "c2", "c3", "lambda_min", "lambda_max"])["values"]
    row = {k: v["value"] for k, v in row.items()}
    lam = wavelength / 1000.0
    if not row["lambda_min"] <= lam <= row["lambda_max"]:
        raise RangeError(f"{wavelength:g} nm is outside the {material} Sellmeier fit range "
                         f"{row['lambda_min'] * 1000:g}-{row['lambda_max'] * 1000:g} nm",
                         fix="use a wavelength inside the range or another material", field="wavelength")
    nd, nf, nc = (_sellmeier_n(row, x) for x in (LINE_D_UM, LINE_F_UM, LINE_C_UM))
    return {"n": _sellmeier_n(row, lam), "n_d": nd, "n_f": nf, "n_c": nc, "abbe_number": (nd - 1.0) / (nf - nc)}


@calculator(
    id="abbe_number",
    title="Abbe number (V-number of a glass) from n_d, n_F, n_C",
    description="Abbe number V_d = (n_d - 1)/(n_F - n_C) and the principal dispersion n_F - n_C from catalogue "
                "refractive indices. High V = low dispersion (crown), low V = high dispersion (flint).",
    inputs=[Input("n_d", "1", "index at the d line (587.56 nm)", **_N_RANGE),
            Input("n_f", "1", "index at the F line (486.13 nm)", **_N_RANGE),
            Input("n_c", "1", "index at the C line (656.27 nm)", **_N_RANGE)],
    outputs=[Output("abbe_number", "1", "Abbe number V_d"),
             Output("principal_dispersion", "1", "n_F - n_C")],
    formula=["V_d = (n_d - 1)/(n_F - n_C)"],
    assumptions=["normal dispersion (n_F > n_C)", "indices at the standard Fraunhofer lines"],
    citations=[HECHT_CHROM, SCHOTT_TIE29],
    confidence="high",
    constraints=[Constraint("n_f > n_c", lambda v: v["n_f"] > v["n_c"],
                            fix="n_F (blue) must exceed n_C (red) for normal dispersion; check the order")],
    tags=["abbe number", "dispersion", "v number glass", "crown", "flint", "constringence"],
    golden=[
        Golden({"n_d": 1.5168, "n_f": 1.5224, "n_c": 1.5143}, {"abbe_number": 63.802469, "principal_dispersion":
                                                               0.0081},
               source="hand: 0.5168/(1.5224 - 1.5143) = 0.5168/0.0081 = 63.802469", kind="hand"),
        Golden({"n_d": 1.62, "n_f": 1.64, "n_c": 1.62}, {"abbe_number": 31.0},
               source="hand: 0.62/0.02 = 31", kind="hand"),
    ],
)
def abbe_number(n_d, n_f, n_c):
    return {"abbe_number": (n_d - 1.0) / (n_f - n_c), "principal_dispersion": n_f - n_c}


@calculator(
    id="chromatic_focal_shift",
    title="Longitudinal chromatic aberration of a thin lens (F-C focal shift = f/V)",
    description="Distance between the blue (F) and red (C) foci of a single thin lens, f/V. Shows why a "
                "singlet blurs colour and when an achromat is needed.",
    inputs=[Input("focal_length", "mm", "focal length at the d line", min=-1e7, max=1e7),
            Input("abbe_number", "1", "Abbe number V_d of the lens material", min=10, max=120,
                  range_note="optical materials have V_d between about 17 and 95")],
    outputs=[Output("focal_shift", "mm", "longitudinal chromatic aberration f_C - f_F = f/V (positive lens: red "
                    "focus farther)"),
             Output("power_spread", "1/m", "power difference P_F - P_C = P/V in diopters")],
    formula=["f_C - f_F = f / V", "P_F - P_C = P / V"],
    assumptions=["thin lens", "paraxial", "first-order (f/V small compared with f)"],
    citations=[SMITH_CHROM, HECHT_CHROM],
    confidence="high",
    constraints=[Constraint("focal_length != 0", lambda v: v["focal_length"] != 0, fix="give a non-zero f")],
    tags=["chromatic aberration", "longitudinal chromatic", "color fringing", "focal shift", "singlet",
          "dispersion"],
    golden=[
        Golden({"focal_length": "100 mm", "abbe_number": 64.17}, {"focal_shift": 1.5583606},
               source="hand: 100/64.17 = 1.5583606 mm (N-BK7 singlet)", kind="hand"),
        Golden({"focal_length": "50 mm", "abbe_number": 30}, {"focal_shift": 1.6666667, "power_spread": 0.66666667},
               source="hand: 50/30 = 1.6666667 mm; P = 20 D, 20/30 = 0.6666667 D", kind="hand"),
    ],
)
def chromatic_focal_shift(focal_length, abbe_number):
    return {"focal_shift": focal_length / abbe_number, "power_spread": 1000.0 / focal_length / abbe_number}


@calculator(
    id="achromatic_doublet",
    title="Thin achromatic doublet: element focal lengths for crown + flint glasses",
    description="Focal lengths of the two thin elements (in contact) of an achromat that brings the F and C "
                "foci together, from the wanted total focal length and the two Abbe numbers.",
    inputs=[Input("focal_length", "mm", "wanted focal length of the doublet", min=-1e7, max=1e7),
            Input("v1", "1", "Abbe number of the first glass (usually the crown, high V)", min=10, max=120),
            Input("v2", "1", "Abbe number of the second glass (usually the flint, low V)", min=10, max=120)],
    outputs=[Output("f1", "mm", "focal length of element 1"), Output("f2", "mm", "focal length of element 2"),
             Output("power1", "1/m", "power of element 1 (diopters)"),
             Output("power2", "1/m", "power of element 2 (diopters)")],
    formula=["P1 = P V1/(V1 - V2)", "P2 = -P V2/(V1 - V2)", "P1 + P2 = P and P1/V1 + P2/V2 = 0"],
    assumptions=["thin elements in contact", "corrects primary (F-C) colour only; secondary spectrum remains",
                 "paraxial"],
    citations=[SMITH_CHROM, HECHT_CHROM],
    confidence="high",
    constraints=[Constraint("v1 != v2", lambda v: v["v1"] != v["v2"],
                            fix="two different glasses are needed (same V cannot be achromatised)"),
                 Constraint("focal_length != 0", lambda v: v["focal_length"] != 0, fix="give a non-zero f")],
    tags=["achromat", "achromatic doublet", "crown flint", "lens design", "chromatic correction", "doublet"],
    golden=[
        Golden({"focal_length": "100 mm", "v1": 60, "v2": 30},
               {"f1": 50.0, "f2": -100.0, "power1": 20.0, "power2": -10.0},
               source="hand: P = 10 D; P1 = 10*60/30 = 20 D -> 50 mm; P2 = -10*30/30 = -10 D -> -100 mm; check "
                      "20/60 - 10/30 = 0", kind="hand"),
        Golden({"focal_length": "200 mm", "v1": 64.17, "v2": 36.37}, {"f1": 86.644850, "f2": -152.87325},
               source="hand (N-BK7 + F2): P = 5 D; P1 = 5*64.17/27.80 = 11.541367 D -> 86.644850 mm; "
                      "P2 = -5*36.37/27.80 = -6.541367 D -> -152.87325 mm", kind="hand"),
    ],
)
def achromatic_doublet(focal_length, v1, v2):
    p = 1.0 / focal_length
    p1 = p * v1 / (v1 - v2)
    p2 = -p * v2 / (v1 - v2)
    return {"f1": 1.0 / p1, "f2": 1.0 / p2, "power1": 1000.0 * p1, "power2": 1000.0 * p2}


@calculator(
    id="antireflection_coating",
    title="Quarter-wave antireflection (AR) coating: thickness and residual reflectance",
    description="Physical thickness of a single quarter-wave AR layer, its normal-incidence reflectance at the "
                "design wavelength, the uncoated reflectance, and the ideal coating index sqrt(n0 ns).",
    inputs=[Input("n_substrate", "1", "refractive index of the substrate (glass, plastic)", **_N_RANGE),
            Input("n_coating", "1", "refractive index of the coating (e.g. MgF2 1.38)", **_N_RANGE),
            Input("wavelength", "nm", "design wavelength", gt=100, max=20000),
            Input("n_medium", "1", "refractive index of the incident medium", default=1.0,
                  default_note="1.0 = air", min=1.0, max=2.5)],
    outputs=[Output("thickness", "nm", "physical thickness lambda/(4 n_coating)"),
             Output("reflectance", "1", "reflectance with the coating at the design wavelength"),
             Output("reflectance_uncoated", "1", "reflectance of the bare substrate"),
             Output("ideal_coating_index", "1", "index giving zero reflectance, sqrt(n0 ns)")],
    formula=[("d = lambda / (4 n1)", HECHT_FILMS),
             ("R = ((n0 ns - n1^2)/(n0 ns + n1^2))^2", HECHT_FILMS),
             ("R_bare = ((ns - n0)/(ns + n0))^2", HECHT_FRESNEL), "n1_ideal = sqrt(n0 ns)"],
    assumptions=["normal incidence", "single homogeneous non-absorbing layer", "at the design wavelength only",
                 "back surface of the substrate ignored"],
    citations=[HECHT_FILMS, HECHT_FRESNEL],
    confidence="high",
    tags=["anti reflection", "ar coating", "quarter wave", "mgf2", "thin film", "coating thickness", "reflectance"],
    golden=[
        Golden({"n_substrate": 1.52, "n_coating": 1.38, "wavelength": "550 nm"},
               {"thickness": 99.637681, "reflectance": 0.012600790, "reflectance_uncoated": 0.042579995,
                "ideal_coating_index": 1.2328828},
               source="hand (MgF2 on crown glass): d = 550/(4*1.38) = 99.637681 nm; R = ((1.52 - 1.9044)/(1.52 + "
                      "1.9044))^2 = 0.012600790; bare ((0.52/2.52))^2 = 0.042579995; sqrt(1.52) = 1.2328828",
               kind="hand"),
        Golden({"n_substrate": 2.25, "n_coating": 1.5, "wavelength": "600 nm"},
               {"thickness": 100.0, "reflectance": 0.0, "reflectance_uncoated": 0.14792899},
               abs_tol=1e-12, source="hand: n1 = sqrt(2.25) = 1.5 is ideal -> R = 0; d = 600/6 = 100 nm; bare "
                                     "(1.25/3.25)^2 = 0.14792899", kind="hand"),
    ],
)
def antireflection_coating(n_substrate, n_coating, wavelength, n_medium):
    a = n_medium * n_substrate
    return {"thickness": wavelength / (4.0 * n_coating),
            "reflectance": ((a - n_coating ** 2) / (a + n_coating ** 2)) ** 2,
            "reflectance_uncoated": ((n_substrate - n_medium) / (n_substrate + n_medium)) ** 2,
            "ideal_coating_index": math.sqrt(a)}


@calculator(
    id="fiber_numerical_aperture",
    title="Optical fibre / light guide numerical aperture and acceptance angle",
    description="Numerical aperture NA = sqrt(n_core^2 - n_clad^2) of a step-index fibre or light guide, the "
                "acceptance half-angle in the outside medium, and the relative index difference.",
    inputs=[Input("n_core", "1", "core refractive index", **_N_RANGE),
            Input("n_cladding", "1", "cladding refractive index", **_N_RANGE),
            Input("n_outside", "1", "index of the medium the light comes from", default=1.0,
                  default_note="1.0 = air", min=1.0, max=2.5)],
    outputs=[Output("numerical_aperture", "1", "NA = sqrt(n_core^2 - n_clad^2)"),
             Output("acceptance_half_angle", "deg", "maximum ray angle to the axis accepted from outside"),
             Output("acceptance_full_angle", "deg", "full acceptance cone angle"),
             Output("relative_index_difference", "1", "Delta = (n_core^2 - n_clad^2)/(2 n_core^2)")],
    formula=["NA = n0 sin(theta_max) = sqrt(n_core^2 - n_clad^2)", "Delta = (n1^2 - n2^2)/(2 n1^2)"],
    assumptions=["step-index fibre / light guide", "meridional rays", "straight fibre; NA/n0 >= 1 means every "
                 "ray from the outside medium is guided (acceptance 90 deg)"],
    citations=[HECHT_FIBER],
    confidence="high",
    constraints=[Constraint("n_core > n_cladding", lambda v: v["n_core"] > v["n_cladding"],
                            fix="guiding requires the core index to exceed the cladding index")],
    tags=["fiber", "fibre", "numerical aperture", "acceptance angle", "light guide", "pof", "optical fiber"],
    golden=[
        Golden({"n_core": 1.48, "n_cladding": 1.46},
               {"numerical_aperture": 0.24248711, "acceptance_half_angle": 14.033378,
                "relative_index_difference": 0.013422206},
               source="hand: NA = sqrt(2.1904 - 2.1316) = sqrt(0.0588) = 0.24248711; asin(NA) = 14.033378 deg; "
                      "Delta = 0.0588/4.3808 = 0.013422206", kind="hand"),
        Golden({"n_core": 1.492, "n_cladding": 1.402},
               {"numerical_aperture": 0.51035282, "acceptance_full_angle": 61.374667},
               source="hand (PMMA plastic fibre): NA = sqrt(2.226064 - 1.965604) = sqrt(0.26046) = 0.51035282; "
                      "2 asin(NA) = 61.374667 deg", kind="hand"),
    ],
)
def fiber_numerical_aperture(n_core, n_cladding, n_outside):
    na = math.sqrt(n_core ** 2 - n_cladding ** 2)
    warnings = []
    if na / n_outside >= 1.0:
        half = 90.0
        warnings.append("NA >= n_outside: every ray from the outside medium is accepted (acceptance 90 deg)")
    else:
        half = math.degrees(math.asin(na / n_outside))
    return {"numerical_aperture": na, "acceptance_half_angle": half, "acceptance_full_angle": 2.0 * half,
            "relative_index_difference": (n_core ** 2 - n_cladding ** 2) / (2.0 * n_core ** 2),
            "_warnings": warnings}


@calculator(
    id="fiber_v_number",
    title="Step-index fibre V-number: single-mode check, cutoff wavelength, mode count",
    description="Normalised frequency V = pi d NA / lambda of a step-index fibre, whether it is single-mode "
                "(V < 2.405), its single-mode cutoff wavelength, and the approximate number of guided modes.",
    inputs=[Input("core_diameter", "um", "core diameter", gt=0, max=5000),
            Input("numerical_aperture", "1", "fibre numerical aperture", gt=0, max=1.0),
            Input("wavelength", "nm", "operating wavelength", gt=100, max=20000)],
    outputs=[Output("v_number", "1", "normalised frequency V"),
             Output("single_mode", "bool", "true if V < 2.405"),
             Output("cutoff_wavelength", "nm", "wavelength above which the fibre is single-mode"),
             Output("mode_count", "1", "approximate number of modes 4 V^2/pi^2 (meaningful for V >> 1)")],
    formula=["V = 2 pi a NA / lambda = pi d NA / lambda", "single-mode if V < 2.405",
             "lambda_c = pi d NA / 2.405", "M approx 4 V^2 / pi^2"],
    assumptions=["step-index, weakly guiding fibre", "mode count formula only for V >> 1"],
    citations=[SALEH_FIBER],
    confidence="high",
    tags=["fiber", "v number", "single mode", "multimode", "cutoff wavelength", "mode count", "normalized frequency"],
    golden=[
        Golden({"core_diameter": "8.2 um", "numerical_aperture": 0.14, "wavelength": "1550 nm"},
               {"v_number": 2.3268054, "single_mode": True, "cutoff_wavelength": 1499.6043},
               source="hand: V = pi*8.2*0.14/1.55 = 2.3268054 < 2.405; lambda_c = pi*8.2*0.14/2.405 um = "
                      "1499.6043 nm", kind="hand"),
        Golden({"core_diameter": "50 um", "numerical_aperture": 0.2, "wavelength": "850 nm"},
               {"v_number": 36.959914, "single_mode": False, "mode_count": 553.63322},
               source="hand: V = pi*50*0.2/0.85 = 36.959914; M = 4*36.959914^2/pi^2 = 553.63322", kind="hand"),
    ],
)
def fiber_v_number(core_diameter, numerical_aperture, wavelength):
    v = math.pi * core_diameter * numerical_aperture / (wavelength / 1000.0)
    return {"v_number": v, "single_mode": v < 2.405,
            "cutoff_wavelength": math.pi * core_diameter * numerical_aperture / 2.405 * 1000.0,
            "mode_count": 4.0 * v * v / math.pi ** 2}
