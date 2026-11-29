"""Thermal radiation: blackbody emission (Stefan-Boltzmann, Wien, Planck, band fractions), net exchange of a small
body with large surroundings, two-surface gray enclosures, radiation shields and view factors."""
from __future__ import annotations

import math

from engcalc.core import Golden, Input, InputError, Output, RangeError, calculator, cite, constants

from ._helpers import INC7

C_SB = cite(INC7, "Sec. 1.2.3, Eqs. 1.5 and 1.7 (Stefan-Boltzmann, net exchange with large surroundings); "
                  "Eqs. 1.8-1.9 (radiation coefficient h_r)")
C_PLANCK = cite(INC7, "Sec. 12.3, Eqs. 12.30 (Planck distribution), 12.31 (Wien's law), 12.32 (Stefan-Boltzmann), "
                      "12.34 and Table 12.2 (band emission fractions)")
C_ENCLOSURE = cite(INC7, "Sec. 13.3.2, Eq. 13.18 (two-surface enclosure) and Table 13.3 (special cases)")
C_SHIELD = cite(INC7, "Sec. 13.3.4 (radiation shields: series network, Eq. 13.19 form with shield surface "
                      "resistances)")
C_VF = cite(INC7, "Sec. 13.1, Eqs. 13.3-13.4 (reciprocity, summation); Table 13.1 (2-D geometries) and "
                  "Table 13.2 (3-D geometries)")
SIGMA = constants.SIGMA
C2_UMK = constants.H * constants.C / constants.K_B * 1e6             # second radiation constant, um*K
C1_W_UM4 = 2.0 * math.pi * constants.H * constants.C ** 2 * 1e24      # first radiation constant, W*um^4/m^2


# Bernoulli numbers B_n (n = 0..20) for the small-z expansion x^3/(e^x - 1) = sum_n B_n x^(n+2)/n! (DLMF 24.2.1)
_BERNOULLI = {0: 1.0, 1: -0.5, 2: 1.0 / 6, 4: -1.0 / 30, 6: 1.0 / 42, 8: -1.0 / 30, 10: 5.0 / 66,
              12: -691.0 / 2730, 14: 7.0 / 6, 16: -3617.0 / 510, 18: 43867.0 / 798, 20: -174611.0 / 330}


def band_fraction(lam_t_um_k: float) -> float:
    """F(0 -> lambda T): fraction of blackbody emission below lambda T.
    z = C2/(lambda T) >= 1: term-wise integration of Planck's law with 1/(e^x - 1) = sum e^(-n x):
        F = (15/pi^4) sum_n (e^(-n z)/n)(z^3 + 3 z^2/n + 6 z/n^2 + 6/n^3).
    z < 1 (long wavelengths): F = 1 - (15/pi^4) int_0^z x^3/(e^x - 1) dx with the Bernoulli-number series
        int_0^z x^3/(e^x - 1) dx = sum_n B_n z^(n+3)/((n+3) n!)  (convergent for z < 2 pi)."""
    if lam_t_um_k <= 0:
        return 0.0
    z = C2_UMK / lam_t_um_k
    if z < 1.0:
        g = sum(b * z ** (n + 3) / ((n + 3) * math.factorial(n)) for n, b in _BERNOULLI.items())
        return max(0.0, 1.0 - 15.0 / math.pi ** 4 * g)
    s = 0.0
    for n in range(1, 400):
        term = math.exp(-n * z) / n * (z ** 3 + 3 * z * z / n + 6 * z / n ** 2 + 6.0 / n ** 3)
        s += term
        if term < 1e-17 * max(s, 1e-300):
            break
    return min(1.0, 15.0 / math.pi ** 4 * s)


# =================================================================================================
@calculator(
    id="blackbody_emission",
    title="Blackbody emissive power (Stefan-Boltzmann), Wien peak wavelength, Planck spectral power",
    description="Total emissive power sigma T^4, wavelength of maximum emission (Wien) and the Planck spectral "
                "emissive power at a given wavelength (or at the peak) for a blackbody at temperature T.",
    inputs=[Input("t", "K", "absolute surface temperature", gt=0, max=1e5),
            Input("wavelength", "um", "wavelength for the spectral emissive power (default: the peak)",
                  optional=True, gt=0)],
    outputs=[Output("e_b", "W/m^2", "total blackbody emissive power sigma T^4"),
             Output("wavelength_peak", "um", "wavelength of maximum spectral emission b/T"),
             Output("spectral_power", "W/(m^2*um)", "spectral emissive power E_lambda,b at the wavelength"),
             Output("fraction_below", "1", "fraction of the total emission below the wavelength, F(0 -> lambda T)")],
    formula=["E_b = sigma T^4", "lambda_max T = b (Wien, b = 2897.77 um*K)",
             "E_lambda,b = C1 / (lambda^5 (exp(C2/(lambda T)) - 1)), C1 = 2 pi h c^2, C2 = h c / k",
             "F(0 -> lambda T) = (15/pi^4) sum_n (e^(-nz)/n)(z^3 + 3z^2/n + 6z/n^2 + 6/n^3), z = C2/(lambda T) "
             "(z >= 1); 1 - (15/pi^4) sum_n B_n z^(n+3)/((n+3) n!) (z < 1, Bernoulli numbers B_n)"],
    assumptions=["blackbody (emissivity 1); multiply by emissivity for a gray body", "emission into a hemisphere"],
    citations=[C_PLANCK, C_SB, cite("BIPM, The International System of Units (SI Brochure), 9th ed. (2019)",
                                    "Table 1 (h, c, k exact; sigma, b, C1, C2 derived)",
                                    "https://www.bipm.org/en/publications/si-brochure"),
               cite("NIST Digital Library of Mathematical Functions, F. W. J. Olver et al. (eds.), Release 1.1 (2020)",
                    "Eq. 24.2.1 (generating function of the Bernoulli numbers)", "https://dlmf.nist.gov/24.2")],
    confidence="high",
    tags=["blackbody", "stefan boltzmann", "emissive power", "wien", "planck", "infrared", "peak wavelength",
          "spectral", "radiation"],
    golden=[
        Golden({"t": "1000 K"}, {"e_b": 56703.744, "wavelength_peak": 2.897772, "spectral_power": 12866.94},
               rel_tol=1e-6,
               source="hand: sigma = 5.670374419e-8 (CODATA 2018 / SI exact) * 1000^4 = 56703.744 W/m^2; "
                      "b = 2897.772 um*K -> 2.897772 um; E_lambda = 3.741772e8/(2.897772^5 (exp(14387.769/2897.772) "
                      "- 1)) = 12866.94 W/(m^2*um)", kind="hand"),
        Golden({"t": "5800 K"}, {"wavelength_peak": 0.50}, rel_tol=2e-3,
               source="Incropera 7e Sec. 12.3 (sun as a 5800 K blackbody, Wien's law): lambda_max = 0.50 um",
               kind="published"),
        Golden({"t": "2898 K", "wavelength": "1 um"}, {"fraction_below": 0.250108}, rel_tol=1e-4,
               source="Incropera 7e Table 12.2: F(0 -> lambda T) = 0.250108 at lambda T = 2898 um*K", kind="published"),
        Golden({"t": "1000 K", "wavelength": "5 um"}, {"fraction_below": 0.633747}, rel_tol=1e-4,
               source="Incropera 7e Table 12.2: F(0 -> lambda T) = 0.633747 at lambda T = 5000 um*K", kind="published"),
        Golden({"t": "1000 K", "wavelength": "10 um"}, {"fraction_below": 0.914199}, rel_tol=1e-4,
               source="Incropera 7e Table 12.2: F(0 -> lambda T) = 0.914199 at lambda T = 10000 um*K",
               kind="published"),
    ],
)
def blackbody_emission(t, wavelength):
    peak = constants.WIEN_B * 1e6 / t
    lam = wavelength if wavelength is not None else peak
    x = C2_UMK / (lam * t)
    spec = 0.0 if x > 700 else C1_W_UM4 / (lam ** 5 * math.expm1(x))
    return {"e_b": SIGMA * t ** 4, "wavelength_peak": peak, "spectral_power": spec,
            "fraction_below": band_fraction(lam * t)}


# =================================================================================================
@calculator(
    id="blackbody_band_fraction",
    title="Fraction of blackbody radiation in a wavelength band (visible, IR window, camera band)",
    description="Fraction of total blackbody emission between two wavelengths at temperature T, and the emitted "
                "power in that band (times emissivity for a gray surface). E.g. visible light from the sun, "
                "8-14 um thermal-camera band from a 300 K object.",
    inputs=[Input("t", "K", "absolute temperature of the emitter", gt=0, max=1e5),
            Input("wavelength_low", "um", "lower band edge (0 allowed)", min=0),
            Input("wavelength_high", "um", "upper band edge", gt=0),
            Input("emissivity", "1", "band-average emissivity (gray surface)", default=1.0, gt=0, max=1,
                  default_note="blackbody")],
    outputs=[Output("fraction", "1", "fraction of total emission in the band F(lambda1 -> lambda2)"),
             Output("band_power", "W/m^2", "emitted power in the band, eps F sigma T^4"),
             Output("total_power", "W/m^2", "total emitted power eps sigma T^4")],
    formula=["F(l1 -> l2) = F(0 -> l2 T) - F(0 -> l1 T)", "q''_band = eps F sigma T^4"],
    assumptions=["diffuse gray surface with constant emissivity over the band"],
    citations=[C_PLANCK],
    constraints=[],
    confidence="high",
    tags=["band fraction", "blackbody", "visible", "infrared", "thermal camera", "spectral band", "solar",
          "radiation"],
    golden=[
        Golden({"t": "1000 K", "wavelength_low": "2 um", "wavelength_high": "4 um"},
               {"fraction": 0.414149}, rel_tol=2e-4,
               source="Incropera 7e Table 12.2: F(0 -> 4000 um*K) - F(0 -> 2000 um*K) = 0.480877 - 0.066728 = "
                      "0.414149", kind="published"),
        Golden({"t": "5800 K", "wavelength_low": "0.38 um", "wavelength_high": "0.78 um"},
               {"fraction": 0.466313}, rel_tol=1e-4,
               source="hand from the Planck series: F(0 -> 4524 um*K) = 0.567945, F(0 -> 2204 um*K) = 0.101632 "
                      "(consistent with Table 12.2 interpolation) -> 0.466313", kind="hand"),
        Golden({"t": "300 K", "wavelength_low": "8 um", "wavelength_high": "4 um"}, raises="RangeError",
               source="upper edge below lower edge -> refused", kind="hand"),
    ],
)
def blackbody_band_fraction(t, wavelength_low, wavelength_high, emissivity):
    if not wavelength_high > wavelength_low:
        raise RangeError("wavelength_high must exceed wavelength_low", fix="swap the band edges")
    f = band_fraction(wavelength_high * t) - band_fraction(wavelength_low * t)
    tot = emissivity * SIGMA * t ** 4
    return {"fraction": f, "band_power": f * tot, "total_power": tot}


# =================================================================================================
@calculator(
    id="radiation_small_body",
    title="Net radiation from a surface to large surroundings, and radiation coefficient h_rad",
    description="Net radiative exchange of a small gray surface with large isothermal surroundings (room, sky "
                "approximation, enclosure walls much larger than the part), and the linearized radiation "
                "coefficient h_r to combine with convection.",
    inputs=[Input("emissivity", "1", "surface emissivity (see table thermal.emissivity)", gt=0, max=1),
            Input("area", "m^2", "radiating surface area", gt=0),
            Input("t_surface", "K", "surface temperature", gt=0),
            Input("t_surroundings", "K", "surroundings temperature", gt=0)],
    outputs=[Output("q", "W", "net radiation heat rate from the surface (negative = absorbed)"),
             Output("heat_flux", "W/m^2", "net radiative heat flux"),
             Output("h_rad", "W/(m^2*K)", "radiation heat transfer coefficient eps sigma (Ts + Tsur)(Ts^2 + Tsur^2)")],
    formula=["q = eps sigma A (Ts^4 - Tsur^4)", "h_r = eps sigma (Ts + Tsur)(Ts^2 + Tsur^2)",
             "q = h_r A (Ts - Tsur)"],
    assumptions=["gray diffuse surface", "surroundings large compared with the surface and isothermal (act as a "
                 "blackbody)", "non-participating medium"],
    citations=[C_SB],
    confidence="high",
    tags=["radiation", "emissivity", "stefan boltzmann", "heat loss", "radiation coefficient", "h_rad",
          "surroundings", "combined convection radiation"],
    golden=[
        Golden({"emissivity": 0.8, "area": "0.2199115 m^2", "t_surface": "200 degC", "t_surroundings": "25 degC"},
               {"q": 421.0}, rel_tol=2e-3,
               source="Incropera 7e Example 1.2 (70 mm steam pipe, eps = 0.8, 200 degC in a 25 degC room, per metre): "
                      "q'_rad = 421 W/m", kind="published"),
        Golden({"emissivity": 0.8, "area": "1 m^2", "t_surface": "473 K", "t_surroundings": "298 K"},
               {"h_rad": 10.930801}, rel_tol=1e-6,
               source="hand: h_r = 0.8*5.670374e-8*(473+298)*(473^2+298^2) = 0.8*5.670374e-8*771*312533 = 10.93080",
               kind="hand"),
        Golden({"emissivity": 0.9, "area": "0.01 m^2", "t_surface": "350 K", "t_surroundings": "300 K"},
               {"q": 3.5244921, "h_rad": 7.0489842}, rel_tol=1e-6,
               source="hand: q = 0.9*5.670374e-8*0.01*(350^4 - 300^4) = 0.9*5.670374e-8*0.01*6.9063e9 = 3.52449 W; "
                      "h_r = 0.9*5.670374e-8*650*212500 = 7.04898", kind="hand"),
    ],
)
def radiation_small_body(emissivity, area, t_surface, t_surroundings):
    flux = emissivity * SIGMA * (t_surface ** 4 - t_surroundings ** 4)
    hr = emissivity * SIGMA * (t_surface + t_surroundings) * (t_surface ** 2 + t_surroundings ** 2)
    return {"q": flux * area, "heat_flux": flux, "h_rad": hr}


# =================================================================================================
_ENCL = {
    "parallel_plates": "large (infinite) parallel plates, A1 = A2 = area1, F12 = 1",
    "concentric_cylinders": "long concentric cylinders: give r1 (inner), r2 (outer) and length",
    "concentric_spheres": "concentric spheres: give r1 (inner), r2 (outer)",
    "small_body_in_cavity": "small convex object (area1) inside a large cavity: q = eps1 sigma A1 (T1^4 - T2^4)",
    "general": "any two-surface enclosure: give area1, area2 and the view factor f12",
}


@calculator(
    id="radiation_two_surface_enclosure",
    title="Radiation exchange in a two-surface gray enclosure (plates, coaxial cylinders, spheres)",
    description="Net radiation exchange between two diffuse gray surfaces that form an enclosure: parallel "
                "plates, long concentric cylinders (cryogenic / vacuum-jacketed lines), concentric spheres, a "
                "small body in a large cavity, or a general case with A1, A2, F12.",
    inputs=[Input("configuration", description="enclosure geometry", choices=_ENCL),
            Input("t1", "K", "temperature of surface 1 (inner / first)", gt=0),
            Input("t2", "K", "temperature of surface 2 (outer / second)", gt=0),
            Input("eps1", "1", "emissivity of surface 1", gt=0, max=1),
            Input("eps2", "1", "emissivity of surface 2", gt=0, max=1),
            Input("area1", "m^2", "area of surface 1 (plates, small body, general)", optional=True, gt=0),
            Input("area2", "m^2", "area of surface 2 (general)", optional=True, gt=0),
            Input("f12", "1", "view factor from 1 to 2 (general)", optional=True, gt=0, max=1),
            Input("r1", "m", "inner radius (cylinders, spheres)", optional=True, gt=0),
            Input("r2", "m", "outer radius (cylinders, spheres)", optional=True, gt=0),
            Input("length", "m", "cylinder length", optional=True, gt=0)],
    outputs=[Output("q12", "W", "net radiation from surface 1 to surface 2 (negative = 1 gains heat)"),
             Output("heat_flux1", "W/m^2", "net flux based on area 1"),
             Output("area1_used", "m^2", "area of surface 1 used")],
    formula=["q12 = sigma (T1^4 - T2^4) / [(1 - eps1)/(eps1 A1) + 1/(A1 F12) + (1 - eps2)/(eps2 A2)]"],
    assumptions=["diffuse gray isothermal surfaces", "non-participating medium (vacuum or transparent gas)",
                 "uniform radiosity on each surface"],
    citations=[C_ENCLOSURE],
    confidence="high",
    tags=["radiation", "enclosure", "concentric cylinders", "parallel plates", "dewar", "vacuum insulation",
          "cryogenic", "gray body", "radiation exchange"],
    golden=[
        Golden({"configuration": "concentric_cylinders", "t1": "77 K", "t2": "300 K", "eps1": 0.02, "eps2": 0.05,
                "r1": "10 mm", "r2": "25 mm", "length": "1 m"},
               {"q12": -0.50}, rel_tol=5e-3,
               source="Incropera 7e Sec. 13.3 worked example (cryogenic fluid in a 20 mm tube, eps1 = 0.02, 77 K, "
                      "inside a 50 mm tube, eps2 = 0.05, 300 K, evacuated): q' = -0.50 W/m (heat gain)",
               kind="published"),
        Golden({"configuration": "parallel_plates", "t1": "400 K", "t2": "300 K", "eps1": 0.8, "eps2": 0.5,
                "area1": "1 m^2"}, {"q12": 441.02912}, rel_tol=1e-6,
               source="hand: q'' = 5.670374e-8*(400^4 - 300^4)/(1/0.8 + 1/0.5 - 1) = 5.670374e-8*1.75e10/2.25 = "
                      "441.029 W/m^2", kind="hand"),
        Golden({"configuration": "small_body_in_cavity", "t1": "350 K", "t2": "300 K", "eps1": 0.9, "eps2": 0.5,
                "area1": "0.01 m^2"}, {"q12": 3.5244921}, rel_tol=1e-6,
               source="hand: A1/A2 -> 0: q = 0.9*5.670374e-8*0.01*(350^4 - 300^4) = 3.52449 W (same as "
                      "radiation_small_body)", kind="hand"),
        Golden({"configuration": "concentric_cylinders", "t1": "77 K", "t2": "300 K", "eps1": 0.02, "eps2": 0.05,
                "r1": "10 mm"}, raises="InputError", source="missing r2 and length -> refused", kind="hand"),
    ],
)
def radiation_two_surface_enclosure(configuration, t1, t2, eps1, eps2, area1, area2, f12, r1, r2, length):
    def need(**kw):
        miss = [k for k, v in kw.items() if v is None]
        if miss:
            raise InputError(f"configuration {configuration!r} needs {', '.join(miss)}", fix=_ENCL[configuration],
                             field=miss[0])
    drive = SIGMA * (t1 ** 4 - t2 ** 4)
    if configuration == "parallel_plates":
        need(area1=area1)
        a1 = area1
        q = drive * a1 / (1.0 / eps1 + 1.0 / eps2 - 1.0)
    elif configuration in ("concentric_cylinders", "concentric_spheres"):
        if configuration == "concentric_cylinders":
            need(r1=r1, r2=r2, length=length)
            a1, ratio = 2.0 * math.pi * r1 * length, r1 / r2
        else:
            need(r1=r1, r2=r2)
            a1, ratio = 4.0 * math.pi * r1 ** 2, (r1 / r2) ** 2
        if not r2 > r1:
            raise RangeError("r2 must exceed r1", fix="r1 is the inner, r2 the outer radius")
        q = drive * a1 / (1.0 / eps1 + (1.0 - eps2) / eps2 * ratio)
    elif configuration == "small_body_in_cavity":
        need(area1=area1)
        a1 = area1
        q = eps1 * a1 * drive
    else:
        need(area1=area1, area2=area2, f12=f12)
        a1 = area1
        if area1 * f12 > area2 * (1 + 1e-9):
            raise RangeError("reciprocity violated: A1 F12 must not exceed A2 (F21 <= 1)",
                             fix="check f12 and the areas")
        q = drive / ((1 - eps1) / (eps1 * area1) + 1.0 / (area1 * f12) + (1 - eps2) / (eps2 * area2))
    return {"q12": q, "heat_flux1": q / a1, "area1_used": a1}


# =================================================================================================
@calculator(
    id="radiation_shields",
    title="Radiation shields between two large parallel plates (multilayer insulation estimate)",
    description="Net radiation between two large parallel gray plates with N thin radiation shields between "
                "them; each shield has an emissivity on each face. Gives the flux with and without shields and the "
                "reduction factor (vacuum MLI, heat shields, reflective foils).",
    inputs=[Input("t1", "K", "hot plate temperature", gt=0),
            Input("t2", "K", "cold plate temperature", gt=0),
            Input("eps1", "1", "emissivity of plate 1", gt=0, max=1),
            Input("eps2", "1", "emissivity of plate 2", gt=0, max=1),
            Input("shield_emissivities", "1", "emissivity of each shield (both faces equal), one entry per shield",
                  many=True, min_items=1, max_items=200, gt=0, max=1),
            Input("area", "m^2", "plate area (for the heat rate)", default=1.0, gt=0,
                  default_note="per square metre")],
    outputs=[Output("heat_flux", "W/m^2", "net flux with the shields"),
             Output("heat_flux_no_shield", "W/m^2", "net flux without shields"),
             Output("reduction_factor", "1", "flux with shields / flux without"),
             Output("q", "W", "heat rate with the shields over the area")],
    formula=["q'' = sigma (T1^4 - T2^4) / [1/eps1 + 1/eps2 - 1 + sum_i (2/eps_s,i - 1)]",
             "no shield: q'' = sigma (T1^4 - T2^4) / (1/eps1 + 1/eps2 - 1)"],
    assumptions=["large parallel plates (F = 1 between neighbours)", "thin shields of negligible conduction "
                 "resistance", "diffuse gray surfaces", "vacuum or transparent gas (no conduction/convection)"],
    citations=[C_SHIELD, C_ENCLOSURE],
    confidence="high",
    tags=["radiation shield", "MLI", "multilayer insulation", "foil", "heat shield", "vacuum", "parallel plates"],
    golden=[
        Golden({"t1": "400 K", "t2": "300 K", "eps1": 0.8, "eps2": 0.5, "shield_emissivities": [0.05]},
               {"heat_flux_no_shield": 441.02912, "heat_flux": 24.056134, "reduction_factor": 0.054545455},
               rel_tol=1e-6,
               source="hand: no shield 9.92316e2/2.25 = 441.029 W/m^2 (sigma*(400^4-300^4) = 992.3155); with one "
                      "eps = 0.05 shield the denominator is 2.25 + 2/0.05 - 1 = 41.25 -> 24.0561 W/m^2; ratio "
                      "2.25/41.25 = 0.0545455", kind="hand"),
        Golden({"t1": "500 K", "t2": "300 K", "eps1": 1.0, "eps2": 1.0, "shield_emissivities": [1.0, 1.0, 1.0]},
               {"reduction_factor": 0.25}, rel_tol=1e-12,
               source="hand: blackbody plates and N = 3 black shields: denominator 1 + 3*(2 - 1) = 4 -> 1/(N + 1) = "
                      "0.25 (Incropera Sec. 13.3.4: N equal shields reduce the flux by 1/(N+1))", kind="hand"),
    ],
)
def radiation_shields(t1, t2, eps1, eps2, shield_emissivities, area):
    drive = SIGMA * (t1 ** 4 - t2 ** 4)
    base = 1.0 / eps1 + 1.0 / eps2 - 1.0
    tot = base + sum(2.0 / e - 1.0 for e in shield_emissivities)
    return {"heat_flux": drive / tot, "heat_flux_no_shield": drive / base, "reduction_factor": base / tot,
            "q": drive / tot * area}


# =================================================================================================
_VF = {
    "coaxial_parallel_disks": "disk i (radius r_i) to coaxial parallel disk j (radius r_j) at separation L",
    "aligned_parallel_rectangles": "equal, directly opposed parallel rectangles x by y at separation L",
    "perpendicular_rectangles": "rectangles with a common edge of length x at 90 deg: surface i is x by y, "
                                "surface j is x by z",
    "parallel_plates_2d": "infinitely long parallel strips of widths w_i, w_j with centrelines aligned, "
                          "separation L",
    "inclined_plates_2d": "infinitely long strips of equal width with a common edge, included angle alpha",
    "perpendicular_plates_2d": "infinitely long strips of widths w_i, w_j with a common edge at 90 deg",
    "three_sided_enclosure_2d": "long three-sided enclosure with widths w_i, w_j, w_k",
    "plane_and_row_of_cylinders": "infinite plane (i) and a parallel row of cylinders (j) of diameter d at pitch s",
}


def _vf_need(cfg, **kw):
    miss = [k for k, v in kw.items() if v is None]
    if miss:
        raise InputError(f"configuration {cfg!r} needs {', '.join(miss)}", fix=_VF[cfg], field=miss[0])


@calculator(
    id="view_factor",
    title="Radiation view factor F_ij for standard configurations (disks, rectangles, strips)",
    description="Geometric view (shape / configuration) factor between two surfaces for standard 2-D and 3-D "
                "configurations, and the reverse factor F_ji from reciprocity.",
    inputs=[Input("configuration", description="geometry", choices=_VF),
            Input("r_i", "m", "radius of disk i", optional=True, gt=0),
            Input("r_j", "m", "radius of disk j", optional=True, gt=0),
            Input("separation", "m", "distance L between the surfaces", optional=True, gt=0),
            Input("x", "m", "rectangle side x (common edge for perpendicular rectangles)", optional=True, gt=0),
            Input("y", "m", "rectangle side y (surface i)", optional=True, gt=0),
            Input("z", "m", "rectangle side z (surface j of perpendicular rectangles)", optional=True, gt=0),
            Input("w_i", "m", "strip width of surface i", optional=True, gt=0),
            Input("w_j", "m", "strip width of surface j", optional=True, gt=0),
            Input("w_k", "m", "third side width (three-sided enclosure)", optional=True, gt=0),
            Input("angle", "deg", "included angle between inclined strips", optional=True, gt=0, max=180),
            Input("d", "m", "cylinder diameter (row of cylinders)", optional=True, gt=0),
            Input("pitch", "m", "centre-to-centre spacing of the cylinders", optional=True, gt=0)],
    outputs=[Output("f_ij", "1", "view factor from surface i to surface j"),
             Output("f_ji", "1", "view factor from surface j to surface i (reciprocity A_i F_ij = A_j F_ji)")],
    formula=["disks: R = r/L, S = 1 + (1 + R_j^2)/R_i^2, F_ij = (S - sqrt(S^2 - 4 (r_j/r_i)^2))/2",
             "aligned rectangles (X = x/L, Y = y/L): F = (2/(pi X Y)) {ln[(1+X^2)(1+Y^2)/(1+X^2+Y^2)]^(1/2) + "
             "X (1+Y^2)^(1/2) atan[X/(1+Y^2)^(1/2)] + Y (1+X^2)^(1/2) atan[Y/(1+X^2)^(1/2)] - X atan X - Y atan Y}",
             "perpendicular rectangles (H = z/x, W = y/x): Incropera Table 13.2 closed form",
             "2-D strips: Hottel crossed-string results of Table 13.1", "A_i F_ij = A_j F_ji"],
    assumptions=["diffuse surfaces", "exact geometric factors for the idealized shapes"],
    citations=[C_VF],
    confidence="high",
    tags=["view factor", "shape factor", "configuration factor", "radiation", "disks", "rectangles",
          "crossed strings"],
    golden=[
        Golden({"configuration": "aligned_parallel_rectangles", "x": "1 m", "y": "1 m", "separation": "1 m"},
               {"f_ij": 0.1998, "f_ji": 0.1998}, rel_tol=5e-4,
               source="Incropera 7e Table 13.2 / Fig. 13.4: aligned parallel squares with X/L = Y/L = 1 -> F = 0.1998 "
                      "(Howell catalog value 0.19982)", kind="published"),
        Golden({"configuration": "perpendicular_rectangles", "x": "1 m", "y": "1 m", "z": "1 m"},
               {"f_ij": 0.2000}, rel_tol=5e-4,
               source="Incropera 7e Table 13.2 / Fig. 13.6: perpendicular squares with a common edge, Y/X = Z/X = 1 "
                      "-> F = 0.200 (Howell catalog value 0.20004)", kind="published"),
        Golden({"configuration": "coaxial_parallel_disks", "r_i": "1 m", "r_j": "1 m", "separation": "1 m"},
               {"f_ij": 0.38196601, "f_ji": 0.38196601}, rel_tol=1e-8,
               source="hand: R_i = R_j = 1, S = 1 + 2/1 = 3, F = (3 - sqrt(9 - 4))/2 = (3 - sqrt 5)/2 = 0.381966",
               kind="hand"),
        Golden({"configuration": "perpendicular_rectangles", "x": "1 m", "y": "1 m", "z": "2 m"},
               {"f_ij": 0.2328526, "f_ji": 0.1164263}, rel_tol=1e-6,
               source="hand (Table 13.2 formula, W = 1, H = 2): F_ij = 0.2328526; F_ji = (1*1)/(1*2)*0.2328526 = "
                      "0.1164263 (Incropera Fig. 13.6 reads ~0.23)", kind="hand"),
        Golden({"configuration": "parallel_plates_2d", "w_i": "1 m", "w_j": "1 m", "separation": "1 m"},
               {"f_ij": 0.41421356}, rel_tol=1e-8,
               source="hand: F = (sqrt((1+1)^2 + 4) - sqrt(0 + 4))/(2*1) = (2.828427 - 2)/2 = 0.4142136", kind="hand"),
        Golden({"configuration": "inclined_plates_2d", "angle": "90 deg"}, {"f_ij": 0.29289322}, rel_tol=1e-8,
               source="hand: F = 1 - sin(45 deg) = 0.2928932", kind="hand"),
        Golden({"configuration": "three_sided_enclosure_2d", "w_i": "1 m", "w_j": "1 m", "w_k": "1 m"},
               {"f_ij": 0.5, "f_ji": 0.5}, rel_tol=1e-12,
               source="hand: F = (1 + 1 - 1)/(2*1) = 0.5", kind="hand"),
        Golden({"configuration": "plane_and_row_of_cylinders", "d": "10 mm", "pitch": "20 mm"},
               {"f_ij": 0.65757337}, rel_tol=1e-7,
               source="hand: F = 1 - sqrt(1 - 0.25) + 0.5 atan(sqrt((4e-4 - 1e-4)/1e-4)) = 1 - 0.8660254 + "
                      "0.5*1.0471976 = 0.6575734", kind="hand"),
        Golden({"configuration": "coaxial_parallel_disks", "r_i": "1 m"}, raises="InputError",
               source="missing r_j and separation -> refused", kind="hand"),
    ],
)
def view_factor(configuration, r_i, r_j, separation, x, y, z, w_i, w_j, w_k, angle, d, pitch):
    cfg = configuration
    if cfg == "coaxial_parallel_disks":
        _vf_need(cfg, r_i=r_i, r_j=r_j, separation=separation)
        ri, rj = r_i / separation, r_j / separation
        s = 1.0 + (1.0 + rj * rj) / (ri * ri)
        f = 0.5 * (s - math.sqrt(s * s - 4.0 * (r_j / r_i) ** 2))
        fji = f * r_i ** 2 / r_j ** 2
    elif cfg == "aligned_parallel_rectangles":
        _vf_need(cfg, x=x, y=y, separation=separation)
        xx, yy = x / separation, y / separation
        f = 2.0 / (math.pi * xx * yy) * (
            math.log(math.sqrt((1 + xx * xx) * (1 + yy * yy) / (1 + xx * xx + yy * yy)))
            + xx * math.sqrt(1 + yy * yy) * math.atan(xx / math.sqrt(1 + yy * yy))
            + yy * math.sqrt(1 + xx * xx) * math.atan(yy / math.sqrt(1 + xx * xx))
            - xx * math.atan(xx) - yy * math.atan(yy))
        fji = f
    elif cfg == "perpendicular_rectangles":
        _vf_need(cfg, x=x, y=y, z=z)
        hh, ww = z / x, y / x
        h2, w2 = hh * hh, ww * ww
        a = (1 + w2) * (1 + h2) / (1 + w2 + h2)
        b = (w2 * (1 + w2 + h2) / ((1 + w2) * (w2 + h2))) ** w2
        c = (h2 * (1 + h2 + w2) / ((1 + h2) * (h2 + w2))) ** h2
        f = 1.0 / (math.pi * ww) * (ww * math.atan(1 / ww) + hh * math.atan(1 / hh)
                                    - math.sqrt(h2 + w2) * math.atan(1 / math.sqrt(h2 + w2))
                                    + 0.25 * math.log(a * b * c))
        fji = f * y / z
    elif cfg == "parallel_plates_2d":
        _vf_need(cfg, w_i=w_i, w_j=w_j, separation=separation)
        wi, wj = w_i / separation, w_j / separation
        f = (math.sqrt((wi + wj) ** 2 + 4) - math.sqrt((wj - wi) ** 2 + 4)) / (2 * wi)
        fji = f * w_i / w_j
    elif cfg == "inclined_plates_2d":
        _vf_need(cfg, angle=angle)
        f = 1.0 - math.sin(math.radians(angle) / 2.0)
        fji = f
    elif cfg == "perpendicular_plates_2d":
        _vf_need(cfg, w_i=w_i, w_j=w_j)
        r = w_j / w_i
        f = (1.0 + r - math.sqrt(1.0 + r * r)) / 2.0
        fji = f * w_i / w_j
    elif cfg == "three_sided_enclosure_2d":
        _vf_need(cfg, w_i=w_i, w_j=w_j, w_k=w_k)
        if not (w_i < w_j + w_k and w_j < w_i + w_k and w_k < w_i + w_j):
            raise RangeError("the three widths cannot form a triangle", fix="each width must be shorter than the "
                             "sum of the other two")
        f = (w_i + w_j - w_k) / (2.0 * w_i)
        fji = (w_i + w_j - w_k) / (2.0 * w_j)
    else:
        _vf_need(cfg, d=d, pitch=pitch)
        if not pitch >= d:
            raise RangeError("pitch must be >= diameter (cylinders cannot overlap)", fix="check d and pitch")
        q = d / pitch
        f = 1.0 - math.sqrt(1.0 - q * q) + q * math.atan(math.sqrt((pitch ** 2 - d ** 2) / d ** 2))
        fji = f * pitch / (math.pi * d)
    return {"f_ij": f, "f_ji": fji}
