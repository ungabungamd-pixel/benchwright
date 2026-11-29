"""Diffraction limits of imaging: Airy disk, Rayleigh angular resolution, diffraction-limited MTF, diffraction vs
pixel pitch (when stopping down stops helping), Gaussian laser beam propagation and focusing."""
from __future__ import annotations

import math

from engcalc.core import Golden, Input, Output, calculator

from ._helpers import AIRY_K, diffraction_mtf
from ._refs import GOODMAN_OTF, HECHT_AIRY, ISO12233, SALEH_GAUSS, SALEH_LENS, SIEGMAN

_LAMBDA = Input("wavelength", "nm", "wavelength (550 nm = green, middle of the visible band)", gt=100, max=20000,
                range_note="UV (100 nm) to long-wave IR (20 um)")
_N = Input("f_number", "1", "working f-number N (use N (1 + m) at close focus)", min=0.5, max=256)


@calculator(
    id="airy_disk",
    title="Airy disk size (diffraction-limited spot) for a wavelength and f-number",
    description="Radius and diameter of the Airy disk (to the first dark ring) formed by an aberration-free "
                "lens with a circular aperture: r = 1.22 lambda N. Compare the diameter with the pixel pitch.",
    inputs=[_LAMBDA, _N],
    outputs=[Output("airy_radius", "um", "radius to the first dark ring 1.21967 lambda N"),
             Output("airy_diameter", "um", "diameter to the first dark ring 2.43934 lambda N")],
    formula=["sin(theta_1) = 1.21967 lambda / D (first zero of J1: 3.83171/pi)",
             "r_Airy = 1.21967 lambda N in the focal plane (N = f/D)"],
    assumptions=["aberration-free (diffraction-limited) lens, uniformly filled circular pupil",
                 "incoherent, monochromatic light", "small angles"],
    citations=[HECHT_AIRY],
    confidence="high",
    tags=["airy disk", "diffraction limit", "spot size", "point spread function", "diffraction blur",
          "diffraction limited"],
    golden=[
        Golden({"wavelength": "550 nm", "f_number": 8}, {"airy_radius": 5.3665475, "airy_diameter": 10.733095},
               source="hand: 1.21967*0.55 um*8 = 5.3665475 um (Hecht's 1.22 gives 5.368 um)", kind="hand"),
        Golden({"wavelength": "850 nm", "f_number": 2}, {"airy_radius": 2.0734388},
               source="hand: 1.21967*0.85*2 = 2.0734388 um", kind="hand"),
    ],
)
def airy_disk(wavelength, f_number):
    r = AIRY_K * wavelength / 1000.0 * f_number
    return {"airy_radius": r, "airy_diameter": 2.0 * r}


@calculator(
    id="rayleigh_resolution",
    title="Rayleigh angular resolution of an aperture, and resolvable separation at a distance",
    description="Smallest angle between two point sources that a diffraction-limited circular aperture of "
                "diameter D resolves (Rayleigh criterion theta = 1.22 lambda / D), and the corresponding "
                "separation at a distance. Telescopes, long lenses, laser rangefinders.",
    inputs=[_LAMBDA, Input("aperture_diameter", "mm", "aperture (entrance pupil) diameter", gt=0, max=1e5),
            Input("distance", "m", "distance to the objects", gt=0)],
    outputs=[Output("angular_resolution", "arcsec", "Rayleigh angle"),
             Output("angular_resolution_rad", "urad", "Rayleigh angle in microradians"),
             Output("resolvable_separation", "mm", "smallest resolvable separation at the distance")],
    formula=["sin(theta) = 1.21967 lambda / D", "separation = distance * tan(theta)"],
    assumptions=["diffraction-limited optics (no aberrations, perfect focus)", "no atmospheric seeing",
                 "two equally bright incoherent point sources"],
    citations=[HECHT_AIRY],
    confidence="high",
    tags=["rayleigh criterion", "angular resolution", "resolving power", "telescope resolution",
          "diffraction limit", "resolution at distance"],
    golden=[
        Golden({"wavelength": "550 nm", "aperture_diameter": "100 mm", "distance": "1000 m"},
               {"angular_resolution": 1.3836624, "angular_resolution_rad": 6.7081844, "resolvable_separation":
                6.7081844},
               source="hand: theta = 1.21967*5.5e-7/0.1 = 6.7081844e-6 rad = 1.3836624 arcsec; at 1 km: 6.708 mm",
               kind="hand"),
        Golden({"wavelength": "500 nm", "aperture_diameter": "2.4 m", "distance": "1 km"},
               {"angular_resolution": 0.052411453},
               source="hand (Hubble-size mirror): 1.21967*5e-7/2.4 = 2.5409789e-7 rad = 0.052411453 arcsec",
               kind="hand"),
    ],
)
def rayleigh_resolution(wavelength, aperture_diameter, distance):
    th = math.asin(min(1.0, AIRY_K * wavelength * 1e-9 / (aperture_diameter / 1000.0)))
    return {"angular_resolution": math.degrees(th) * 3600.0, "angular_resolution_rad": th * 1e6,
            "resolvable_separation": distance * math.tan(th) * 1000.0}


@calculator(
    id="diffraction_mtf",
    title="Diffraction-limited MTF of a lens at a spatial frequency (circular aperture)",
    description="Modulation transfer function of an aberration-free lens with a circular aperture at a given "
                "spatial frequency, and its incoherent cutoff frequency 1/(lambda N). The upper bound on any "
                "real lens's MTF at that f-number.",
    inputs=[_LAMBDA, _N, Input("spatial_frequency", "1/mm", "spatial frequency in cycles (line pairs) per mm on "
                                "the sensor (write e.g. '100 1/mm')", min=0, max=1e5)],
    outputs=[Output("mtf", "1", "diffraction-limited MTF (contrast transfer, 0..1)"),
             Output("cutoff_frequency", "1/mm", "incoherent cutoff frequency 1/(lambda N)"),
             Output("normalized_frequency", "1", "s = nu / nu_c")],
    formula=["nu_c = 1 / (lambda N)", "s = nu / nu_c",
             "MTF(s) = (2/pi) [acos(s) - s sqrt(1 - s^2)] for s <= 1, 0 above"],
    assumptions=["aberration-free, in-focus lens with a uniformly transmitting circular pupil",
                 "incoherent, monochromatic illumination", "on axis"],
    citations=[GOODMAN_OTF],
    confidence="high",
    tags=["mtf", "modulation transfer function", "diffraction limited mtf", "cutoff frequency", "contrast",
          "lens sharpness", "lp/mm"],
    golden=[
        Golden({"wavelength": "500 nm", "f_number": 4, "spatial_frequency": "250 1/mm"},
               {"mtf": 0.39100222, "cutoff_frequency": 500.0, "normalized_frequency": 0.5},
               source="hand: nu_c = 1/(0.0005 mm*4) = 500 c/mm; s = 0.5; MTF = (2/pi)(acos 0.5 - 0.5 sqrt 0.75) = "
                      "(2/pi)(1.0471976 - 0.4330127) = 0.39100222", kind="hand"),
        Golden({"wavelength": "550 nm", "f_number": 8, "spatial_frequency": "100 1/mm"},
               {"mtf": 0.45841630, "cutoff_frequency": 227.27273},
               source="hand: nu_c = 1/(0.00055*8) = 227.27273 c/mm; s = 0.44; MTF = (2/pi)(acos 0.44 - 0.44*"
                      "0.8979978) = (2/pi)(1.1152044 - 0.3951190) = 0.45841630", kind="hand"),
        Golden({"wavelength": "550 nm", "f_number": 8, "spatial_frequency": "300 1/mm"}, {"mtf": 0.0},
               abs_tol=1e-15, source="hand: 300 c/mm > cutoff 227.27 c/mm -> MTF = 0", kind="hand"),
    ],
)
def diffraction_mtf_calc(wavelength, f_number, spatial_frequency):
    nu_c = 1.0 / (wavelength * 1e-6 * f_number)
    s = spatial_frequency / nu_c
    return {"mtf": diffraction_mtf(s), "cutoff_frequency": nu_c, "normalized_frequency": s}


@calculator(
    id="diffraction_vs_pixel",
    title="Diffraction vs pixel pitch: Airy disk in pixels, MTF at Nyquist, limiting f-number",
    description="Whether a camera is limited by its pixels or by lens diffraction at a given f-number: the "
                "sensor Nyquist frequency, the lens cutoff 1/(lambda N), the diffraction MTF at Nyquist, the "
                "Airy disk diameter in pixels, and the f-number at which the cutoff falls to Nyquist.",
    inputs=[_LAMBDA, _N, Input("pixel_pitch", "um", "pixel pitch", gt=0, max=100)],
    outputs=[Output("nyquist_frequency", "1/mm", "sensor Nyquist frequency 1/(2p)"),
             Output("cutoff_frequency", "1/mm", "diffraction cutoff 1/(lambda N)"),
             Output("mtf_at_nyquist", "1", "diffraction-limited MTF at the Nyquist frequency"),
             Output("airy_diameter_pixels", "1", "Airy disk diameter / pixel pitch"),
             Output("f_number_cutoff_at_nyquist", "1", "f-number where the cutoff equals Nyquist, 2p/lambda"),
             Output("limiting_factor", "text", "'diffraction' (cutoff below Nyquist) or 'pixel sampling'")],
    formula=["f_N = 1/(2p)", "nu_c = 1/(lambda N)", "MTF(f_N) = (2/pi)[acos s - s sqrt(1 - s^2)], s = f_N/nu_c",
             "Airy diameter = 2.43934 lambda N", "N_c = 2 p / lambda"],
    assumptions=["aberration-free lens (real lenses are worse at wide apertures)", "monochromatic light",
                 "monochrome sensor (Bayer sensors resolve less)"],
    citations=[GOODMAN_OTF, HECHT_AIRY, ISO12233],
    confidence="high",
    tags=["diffraction limited aperture", "dla", "stop down", "diffraction vs pixel", "airy disk pixels",
          "best aperture", "f-number sharpness", "nyquist"],
    golden=[
        Golden({"wavelength": "550 nm", "f_number": 8, "pixel_pitch": "3.45 um"},
               {"nyquist_frequency": 144.92754, "cutoff_frequency": 227.27273, "mtf_at_nyquist": 0.24707600,
                "airy_diameter_pixels": 3.1110420, "f_number_cutoff_at_nyquist": 12.545455,
                "limiting_factor": "pixel sampling"},
               source="hand: f_N = 144.92754; nu_c = 227.27273; s = 0.63768116; MTF = (2/pi)(acos s - s sqrt(1 - "
                      "s^2)) = 0.24707600; Airy 10.733095/3.45 = 3.1110420 px; N_c = 6.9/0.55 = 12.545455",
               kind="hand"),
        Golden({"wavelength": "550 nm", "f_number": 16, "pixel_pitch": "1.12 um"},
               {"mtf_at_nyquist": 0.0, "f_number_cutoff_at_nyquist": 4.0727273, "limiting_factor": "diffraction",
                "airy_diameter_pixels": 19.166241},
               abs_tol=1e-15, source="hand: nu_c = 113.63636 < f_N = 446.42857 -> MTF(f_N) = 0; N_c = 2.24/0.55 = "
                                     "4.0727273; Airy 2.4393398*0.55*16/1.12 = 19.166241 px", kind="hand"),
    ],
)
def diffraction_vs_pixel(wavelength, f_number, pixel_pitch):
    lam_mm = wavelength * 1e-6
    p_mm = pixel_pitch / 1000.0
    f_n = 1.0 / (2.0 * p_mm)
    nu_c = 1.0 / (lam_mm * f_number)
    return {"nyquist_frequency": f_n, "cutoff_frequency": nu_c, "mtf_at_nyquist": diffraction_mtf(f_n / nu_c),
            "airy_diameter_pixels": 2.0 * AIRY_K * lam_mm * f_number / p_mm,
            "f_number_cutoff_at_nyquist": 2.0 * p_mm / lam_mm,
            "limiting_factor": "diffraction" if nu_c < f_n else "pixel sampling"}


@calculator(
    id="gaussian_beam",
    title="Gaussian laser beam: Rayleigh range, beam radius at a distance, divergence (with M^2)",
    description="Propagation of a Gaussian (TEM00) or real (M^2 > 1) laser beam from its waist: Rayleigh range, "
                "1/e^2 beam radius and diameter at a distance, and far-field half-angle divergence.",
    inputs=[_LAMBDA, Input("waist_radius", "mm", "1/e^2 intensity radius at the waist w0", gt=0, max=10000),
            Input("distance", "m", "distance from the waist", min=0),
            Input("m_squared", "1", "beam quality factor M^2", default=1.0,
                  default_note="1 = ideal TEM00 Gaussian beam", min=1.0, max=1000)],
    outputs=[Output("rayleigh_range", "m", "Rayleigh range z_R = pi w0^2 / (M^2 lambda)"),
             Output("beam_radius", "mm", "1/e^2 radius at the distance"),
             Output("beam_diameter", "mm", "1/e^2 diameter at the distance"),
             Output("divergence_half_angle", "mrad", "far-field half-angle divergence M^2 lambda / (pi w0)")],
    formula=["z_R = pi w0^2 / (M^2 lambda)", "w(z) = w0 sqrt(1 + (z/z_R)^2)", "theta = M^2 lambda / (pi w0)"],
    assumptions=["paraxial beam, free space (n = 1)", "radius is the 1/e^2 intensity radius",
                 "M^2 > 1 handled with the embedded-Gaussian model"],
    citations=[SALEH_GAUSS, SIEGMAN],
    confidence="high",
    tags=["gaussian beam", "laser", "rayleigh range", "beam divergence", "beam waist", "laser spot size",
          "m squared", "laser pointer", "line laser"],
    golden=[
        Golden({"wavelength": "632.8 nm", "waist_radius": "0.5 mm", "distance": "10 m"},
               {"rayleigh_range": 1.2411475, "beam_radius": 4.0594400, "beam_diameter": 8.1188800,
                "divergence_half_angle": 0.40285299},
               source="hand (HeNe): z_R = pi*(5e-4)^2/6.328e-7 = 1.2411475 m; w = 0.5 sqrt(1 + (10/1.2411475)^2) "
                      "= 4.0594400 mm; theta = 6.328e-7/(pi*5e-4) = 4.0285299e-4 rad", kind="hand"),
        Golden({"wavelength": "1064 nm", "waist_radius": "1 mm", "distance": "5 m", "m_squared": 1.5},
               {"rayleigh_range": 1.9684164, "beam_radius": 2.7298669, "divergence_half_angle": 0.50802258},
               source="hand: z_R = pi*1e-6/(1.5*1.064e-6) = 1.9684164 m; w = 1*sqrt(1 + (5/1.9684164)^2) = 2.7298669 "
                      "mm; theta = 1.5*1.064e-6/(pi*1e-3) = 0.50802258 mrad", kind="hand"),
    ],
)
def gaussian_beam(wavelength, waist_radius, distance, m_squared):
    lam = wavelength * 1e-9
    w0 = waist_radius / 1000.0
    zr = math.pi * w0 * w0 / (m_squared * lam)
    w = w0 * math.sqrt(1.0 + (distance / zr) ** 2)
    return {"rayleigh_range": zr, "beam_radius": w * 1000.0, "beam_diameter": 2000.0 * w,
            "divergence_half_angle": m_squared * lam / (math.pi * w0) * 1000.0}


@calculator(
    id="gaussian_beam_focus",
    title="Focusing a laser beam with a lens: focused spot size and waist position",
    description="Waist radius and position after a thin lens for a Gaussian beam whose waist is at the lens "
                "(typical collimated laser), with the focused depth (Rayleigh range). For z_R >> f the spot "
                "radius is about M^2 lambda f / (pi w).",
    inputs=[_LAMBDA, Input("input_beam_radius", "mm", "1/e^2 radius of the (collimated) beam at the lens", gt=0,
                           max=10000),
            Input("focal_length", "mm", "lens focal length", gt=0, max=1e6),
            Input("m_squared", "1", "beam quality factor M^2", default=1.0,
                  default_note="1 = ideal TEM00 Gaussian beam", min=1.0, max=1000)],
    outputs=[Output("focused_waist_radius", "um", "1/e^2 radius of the focused waist"),
             Output("focused_spot_diameter", "um", "1/e^2 diameter of the focused waist"),
             Output("waist_distance", "mm", "distance from the lens to the new waist"),
             Output("focused_rayleigh_range", "mm", "Rayleigh range of the focused beam (half the depth of focus)")],
    formula=["z_R = pi w^2 / (M^2 lambda) (input beam, waist at the lens)",
             "w0' = w / sqrt(1 + (z_R/f)^2)", "z' = f / (1 + (f/z_R)^2)", "z_R' = pi w0'^2 / (M^2 lambda)"],
    assumptions=["input waist located at the thin lens", "aberration-free lens much larger than the beam",
                 "paraxial", "M^2 constant through the lens"],
    citations=[SALEH_LENS, SIEGMAN],
    confidence="high",
    tags=["laser focus", "spot size", "focused beam", "gaussian beam", "lens focusing", "laser cutting",
          "laser engraving"],
    golden=[
        Golden({"wavelength": "1064 nm", "input_beam_radius": "2 mm", "focal_length": "100 mm"},
               {"focused_waist_radius": 16.933479, "focused_spot_diameter": 33.866958, "waist_distance": 99.992831,
                "focused_rayleigh_range": 0.84664360},
               source="hand: z_R = pi*4e-6/1.064e-6 = 11810.499 mm; w0' = 2/sqrt(1 + 118.10499^2) = 0.016933479 mm; "
                      "z' = 100/(1 + (100/11810.499)^2) = 99.992831 mm (approx lambda f/(pi w) = 16.934 um)",
               kind="hand"),
        Golden({"wavelength": "1064 nm", "input_beam_radius": "2 mm", "focal_length": "100 mm", "m_squared": 2},
               {"focused_waist_radius": 33.863317},
               source="hand: z_R = pi*4/(2*1.064e-3) = 5905.2493 mm; w0' = 2/sqrt(1 + 59.052493^2) = 0.033863317 mm "
                      "(about twice the M^2 = 1 spot since z_R >> f)", kind="hand"),
    ],
)
def gaussian_beam_focus(wavelength, input_beam_radius, focal_length, m_squared):
    lam_mm = wavelength * 1e-6
    zr = math.pi * input_beam_radius ** 2 / (m_squared * lam_mm)
    w0p = input_beam_radius / math.sqrt(1.0 + (zr / focal_length) ** 2)
    return {"focused_waist_radius": w0p * 1000.0, "focused_spot_diameter": 2000.0 * w0p,
            "waist_distance": focal_length / (1.0 + (focal_length / zr) ** 2),
            "focused_rayleigh_range": math.pi * w0p * w0p / (m_squared * lam_mm)}
