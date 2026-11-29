"""Shared citations for the optics_cameras domain (one Citation per source, reused by the calculators).

Verification status (so a reviewer knows what was checked and what was not):
- CHECKED against the source text or the publisher's data file during this build (2026):
  * CIE V(lambda) photopic values at 5 nm steps: read from the CIE dataset CSV (CIE 018:2019, Table 1).
  * EMVA 1288 Release 4.0 Linear: Eq. (3) photons per pixel, Eq. (14) noise model with sigma_q^2 = 1/12 DN^2,
    Eq. (21) SNR, Eqs. (24)-(28) saturation capacity, absolute sensitivity threshold and dynamic range,
    Eq. (55) SNR_max, and the Appendix G summary-data-sheet example values (text extracted from the PDF).
  * Raspberry Pi camera module data (sensor area, pixel size, resolution, focal length, FOV): official
    documentation page.
  * Sellmeier coefficients (SCHOTT N-BK7, Malitson fused silica / CaF2, Malitson & Dodge sapphire, Sultanova
    PMMA / polycarbonate) and N-BK7 n_d = 1.5168, V_d = 64.17: cross-checked on refractiveindex.info, which
    reproduces the primary sources cited in the table.
  * ISO 2720 K range 10.6-13.4 (cd/m^2): two independent secondary sources; Sekonic K / C constants: the
    manufacturer's page. IEC 62676-4:2014 DORI densities: the Axis white paper (the standard itself was not
    available). C / CS-mount flange distances: two machine-vision manufacturers. Johnson criteria: secondary
    compilation (Wikipedia, which cites the 1958 paper hosted by RIT).
- NOT re-read for this build: the chapter / section locators of the textbooks (Hecht 5e, Smith 4e, Ray 3e,
  Saleh & Teich 2e, Goodman 3e, Hartley & Zisserman 2e, Szeliski 2e, Wolf et al. 4e, McCluney 2e, Poynton 2e)
  are given at chapter / section level from memory of the editions named. The formulas citing them are
  standard first-order optics / radiometry results that are also derivable from the stated assumptions.
"""
from __future__ import annotations

from engcalc.core import cite

# ---- geometrical optics -----------------------------------------------------------------------------------
HECHT5 = "E. Hecht, Optics, 5th ed., Pearson (2017)"
HECHT_THIN = cite(HECHT5, "Ch. 5 'Geometrical Optics', Sec. 5.2 'Lenses' (thin-lens / Gaussian lens equation "
                          "1/f = 1/s_o + 1/s_i, Newtonian form x_o x_i = f^2, transverse magnification "
                          "M_T = -s_i/s_o, real-is-positive sign convention)")
HECHT_LENSMAKER = cite(HECHT5, "Sec. 5.2 'Lenses' (refraction at a spherical surface; lensmaker's formula "
                               "1/f = (n_l - n_m)/n_m * (1/R1 - 1/R2); R > 0 when the centre of curvature is on "
                               "the outgoing side)")
HECHT_THICK = cite(HECHT5, "Ch. 6 'More on Geometrical Optics', Sec. 6.1 'Thick Lenses and Lens Systems' (thick-"
                           "lens focal length 1/f = (n_l - 1)[1/R1 - 1/R2 + (n_l - 1) d/(n_l R1 R2)] and principal-"
                           "plane positions h1 = -f (n_l - 1) d/(R2 n_l), h2 = -f (n_l - 1) d/(R1 n_l))")
HECHT_COMBO = cite(HECHT5, "Sec. 5.2 'Lenses' (thin-lens combinations: 1/f = 1/f1 + 1/f2 - d/(f1 f2), back focal "
                           "distance b.f.d. = f2 (d - f1)/(d - (f1 + f2)), front focal distance); Sec. 6.2 "
                           "'Analytical Ray Tracing' (paraxial translation and refraction matrices)")
HECHT_MIRROR = cite(HECHT5, "Sec. 5.4 'Mirrors' (spherical mirror formula, focal length = half the radius of "
                            "curvature, magnification -s_i/s_o)")
HECHT_SNELL = cite(HECHT5, "Ch. 4 'The Propagation of Light', Sec. 4.4 'Refraction' (Snell's law n_i sin "
                           "theta_i = n_t sin theta_t)")
HECHT_TIR = cite(HECHT5, "Sec. 4.7 'Total Internal Reflection' (critical angle sin theta_c = n_t / n_i)")
HECHT_FRESNEL = cite(HECHT5, "Sec. 4.6 'The Electromagnetic Approach' (Fresnel amplitude coefficients r_s, r_p; "
                             "reflectance R = r^2, transmittance T = 1 - R for lossless media; Brewster angle "
                             "tan theta_p = n_t / n_i; normal-incidence R = ((n_t - n_i)/(n_t + n_i))^2)")
HECHT_PRISM = cite(HECHT5, "Sec. 5.5 'Prisms' (dispersing prism, minimum deviation n = sin((delta_m + alpha)/2) "
                           "/ sin(alpha/2); thin prism delta = (n - 1) alpha)")
HECHT_PLANE = cite(HECHT5, "Sec. 5.2 'Lenses' (refraction at a single surface; a plane surface (R -> infinity) "
                           "images an object at depth s_o to s_i = -(n2/n1) s_o, the apparent-depth result)")
HECHT_FIBER = cite(HECHT5, "Sec. 5.6 'Fiberoptics' (numerical aperture NA = n_i sin theta_max = sqrt(n_f^2 - "
                           "n_c^2))")
HECHT_FILMS = cite(HECHT5, "Ch. 9 'Interference', Sec. 9.7 'Applications of Single and Multilayer Films' "
                           "(quarter-wave antireflection layer n_1 d = lambda/4; normal-incidence reflectance "
                           "R = ((n0 ns - n1^2)/(n0 ns + n1^2))^2, zero for n1 = sqrt(n0 ns))")
HECHT_STOPS = cite(HECHT5, "Sec. 5.3 'Stops' (aperture stop and entrance pupil; relative aperture and f-number "
                           "f/# = f/D; image irradiance proportional to (D/f)^2)")
HECHT_CHROM = cite(HECHT5, "Sec. 6.3 'Aberrations' (chromatic aberration; Abbe number V = (n_d - 1)/(n_F - n_C); "
                           "thin achromatic doublet in contact 1/(f1 V1) + 1/(f2 V2) = 0)")
HECHT_AIRY = cite(HECHT5, "Ch. 10 'Diffraction', Sec. 10.2 'Fraunhofer Diffraction' (circular aperture: Airy "
                          "pattern I = I0 [2 J1(u)/u]^2, first dark ring at sin theta = 1.22 lambda/D, Rayleigh "
                          "resolution criterion)")

SMITH4 = "W. J. Smith, Modern Optical Engineering, 4th ed., McGraw-Hill / SPIE Press (2008)"
SMITH_DOF = cite(SMITH4, "chapter 'Stops and Apertures' (depth of focus +/- N B for a blur spot B; depth of "
                         "field and hyperfocal distance; working f-number at finite conjugates)")
SMITH_RAD = cite(SMITH4, "chapter 'Radiometry and Photometry' (inverse-square law, Lambertian source L = M/pi, "
                         "image illuminance E = pi L t / (4 N^2 (1 + m)^2), cos^4 law of illumination fall-off)")
SMITH_PLATE = cite(SMITH4, "chapter 'Prism and Mirror Systems' (plane-parallel plate: longitudinal image "
                           "displacement (n - 1) t / n; lateral displacement of a tilted ray)")
SMITH_CHROM = cite(SMITH4, "chapter 'Aberrations' / 'Optical Materials' (longitudinal chromatic aberration of a "
                           "thin lens = f / V; achromat powers phi1 = phi V1/(V1 - V2), phi2 = -phi V2/(V1 - V2))")
SMITH_DIFF = cite(SMITH4, "chapter 'Image Evaluation' (diffraction-limited depth of focus from the Rayleigh "
                          "quarter-wave criterion: +/- lambda / (2 NA^2) = +/- 2 lambda N^2)")

RAY3 = "S. F. Ray, Applied Photographic Optics, 3rd ed., Focal Press (2002)"
RAY_DOF = cite(RAY3, "chapter 'Depth of field and depth of focus' (hyperfocal distance H = f^2/(N c) + f; near "
                     "limit s (H - f)/(H + s - 2f); far limit s (H - f)/(H - s); circle of confusion from the "
                     "viewing conditions; depth of focus 2 N c (1 + m))")
RAY_CLOSEUP = cite(RAY3, "chapter 'Close-up and macro photography' (magnification m = extension / f for a lens "
                         "focused from infinity; effective aperture N (1 + m/p) with pupil magnification p; "
                         "exposure (bellows) factor (1 + m/p)^2)")
RAY_EXPOSURE = cite(RAY3, "chapter on exposure (exposure value EV = log2(N^2 / t); one EV step = one stop; "
                          "reciprocity of aperture, time and film speed)")
RAY_FORMATS = cite(RAY3, "chapter on camera formats (35 mm full frame 24 mm x 36 mm, diagonal 43.3 mm; "
                         "equivalent focal length scaled by the format diagonal)")

# ---- photonics / beams / Fourier optics -----------------------------------------------------------------
SALEH2 = "B. E. A. Saleh, M. C. Teich, Fundamentals of Photonics, 2nd ed., Wiley (2007)"
SALEH_GAUSS = cite(SALEH2, "Ch. 3 'Beam Optics', Sec. 3.1 'The Gaussian Beam' (W(z) = W0 sqrt(1 + (z/z0)^2), "
                           "Rayleigh range z0 = pi W0^2/lambda, divergence theta0 = lambda/(pi W0))")
SALEH_LENS = cite(SALEH2, "Sec. 3.2 'Transmission Through Optical Components' (Gaussian beam through a thin "
                          "lens: magnification M = Mr/sqrt(1 + r^2), r = z0/(z - f); waist W0' = M W0)")
SALEH_FIBER = cite(SALEH2, "Ch. 9 'Fiber Optics', Sec. 9.1 'Step-Index Fibers' (V = 2 pi a NA / lambda; single "
                           "mode for V < 2.405; number of modes M approx 4 V^2/pi^2 for V >> 1)")
SIEGMAN = cite("A. E. Siegman, Lasers, University Science Books (1986)", "Ch. 17 'Physical Properties of "
               "Gaussian Beams' (real beams: embedded-Gaussian / M^2 description, divergence and Rayleigh range "
               "scaled by M^2)")
GOODMAN3 = "J. W. Goodman, Introduction to Fourier Optics, 3rd ed., Roberts & Company (2005)"
GOODMAN_OTF = cite(GOODMAN3, "Ch. 6 'Frequency Analysis of Optical Imaging Systems', Sec. 6.3 (OTF of a "
                             "diffraction-limited system with a circular pupil: H = (2/pi)[arccos(s) - s sqrt(1 - "
                             "s^2)], s = nu / nu_c, incoherent cutoff nu_c = 1/(lambda N))")

# ---- computer vision / photogrammetry ------------------------------------------------------------------
HZ2 = ("R. Hartley, A. Zisserman, Multiple View Geometry in Computer Vision, 2nd ed., Cambridge University Press "
       "(2004)")
HZ_CAMERA = cite(HZ2, "Ch. 6 'Camera Models', Sec. 6.1 'Finite cameras' (pinhole projection x = f X/Z; "
                      "calibration matrix K with alpha_x = f m_x, alpha_y = f m_y and principal point x0, y0)")
SZELISKI2 = "R. Szeliski, Computer Vision: Algorithms and Applications, 2nd ed., Springer (2022)"
SZ_STEREO = cite(SZELISKI2, "Ch. 12 'Depth estimation', Sec. 12.1 'Epipolar geometry' (rectified stereo pair: "
                            "disparity d = f B / Z)")
WOLF4 = ("P. R. Wolf, B. A. Dewitt, B. E. Wilkinson, Elements of Photogrammetry with Applications in GIS, 4th ed., "
         "McGraw-Hill (2014)")
WOLF_SCALE = cite(WOLF4, "Ch. 6 'Vertical Photographs' (scale of a vertical photograph S = f / H' over flat "
                         "terrain; ground distance = image distance / S)")

# ---- photography standards and data -------------------------------------------------------------------
ISO2720 = cite("ISO 2720:1974, Photography - General purpose photographic exposure meters (photoelectric type) - "
               "Guide to product specification", "exposure-meter equations for reflected light N^2/t = L S / K "
               "and incident light N^2/t = E S / C; recommended K = 10.6 to 13.4 with L in cd/m^2",
               url="https://www.iso.org/standard/7690.html")
SEKONIC = cite("Sekonic, 'How are your exposure meters calibrated?' (manufacturer FAQ, retrieved 2026)",
               "K = 12.5; C = 340 (Lumisphere, hemispherical receptor); C = 250 (Lumidisc, flat receptor)",
               url="https://answers.sekonic.com/5851973/How-are-your-exposure-meters-calibrated")
ISO1230 = cite("ISO 1230:1992, Photography - Determination of guide numbers for electronic flash equipment",
               "guide number = flash-to-subject distance x f-number for a stated film speed")
ISO5_1 = cite("ISO 5-1:2009, Photography and graphic technology - Density measurements - Part 1: Geometry and "
              "functional notation", "transmittance density D = -log10(T)")
ISO12233 = cite("ISO 12233:2017, Photography - Electronic still picture imaging - Resolution and spatial "
                "frequency responses", "units of spatial frequency: cycles per pixel, line widths per picture "
                "height (LW/PH) = 2 x line pairs per picture height")
ISO8596 = cite("ISO 8596:2017, Ophthalmic optics - Visual acuity testing - Standard and clinical optotypes and "
               "their presentation", "Landolt ring: decimal visual acuity 1.0 resolves a gap subtending 1 minute "
               "of arc")
EMVA1288 = ("EMVA Standard 1288, Standard for Characterization of Image Sensors and Cameras, Release 4.0 Linear "
            "(16 June 2021)")
EMVA_URL = "https://www.emva.org/wp-content/uploads/EMVA1288Linear_4.0Release.pdf"
EMVA_PHOTONS = cite(EMVA1288, "Sec. 2.1, Eq. (3): mean photons per pixel mu_p = A E t_exp lambda / (h c); "
                              "mu_e = eta mu_p (total quantum efficiency incl. fill factor)", url=EMVA_URL)
EMVA_SNR = cite(EMVA1288, "Sec. 2.4, Eq. (14) (sigma_y^2 = K^2 (sigma_d^2 + sigma_e^2) + sigma_q^2, sigma_q^2 = "
                          "1/12 DN^2, shot noise sigma_e^2 = mu_e); Sec. 2.6, Eq. (21): SNR = eta mu_p / "
                          "sqrt(sigma_d^2 + sigma_q^2/K^2 + eta mu_p)", url=EMVA_URL)
EMVA_DR = cite(EMVA1288, "Sec. 2.7, Eqs. (24)-(28): saturation capacity mu_e.sat = eta mu_p.sat; absolute "
                         "sensitivity threshold mu_e.min = sqrt(sigma_d^2 + sigma_q^2/K^2 + 1/4) + 1/2; DR = "
                         "mu_p.sat / mu_p.min (ratio and 20 log10 DR); Sec. 6, Eq. (55) SNR_max = sqrt(mu_e.sat)",
               url=EMVA_URL)

RPI_DOC = cite("Raspberry Pi Ltd, Camera documentation, 'Hardware specification' table (retrieved 2026)",
               "Camera Module 2 / 3 / 3 Wide, HQ, AI and Global Shutter cameras: sensor, resolution, image area, "
               "pixel size, focal length, field of view",
               url="https://www.raspberrypi.com/documentation/accessories/camera.html")

# ---- radiometry / photometry ---------------------------------------------------------------------------
SI9_KCD = cite("BIPM, The International System of Units (SI Brochure), 9th ed. (2019)", "Sec. 2.2, Table 1: "
               "luminous efficacy of monochromatic radiation of frequency 540 x 10^12 Hz, K_cd = 683 lm/W (exact)",
               url="https://www.bipm.org/en/publications/si-brochure")
SI9_CONST = cite("BIPM, The International System of Units (SI Brochure), 9th ed. (2019)", "Table 1 (exact "
                 "defining constants h, c, e)", url="https://www.bipm.org/en/publications/si-brochure")
CIE_V = cite("CIE 018:2019, The Basis of Physical Photometry, 3rd ed.; CIE dataset 'CIE spectral luminous "
             "efficiency for photopic vision' (2019), DOI 10.25039/CIE.DS.dktna2s3", "Table 1 (V(lambda), "
             "wavelengths in standard air); X_v = K_m * X_e,lambda * V(lambda) for monochromatic radiation, "
             "K_m = 683 lm/W", url="https://cie.co.at/datatable/cie-spectral-luminous-efficiency-photopic-vision")
MCCLUNEY2 = "W. R. McCluney, Introduction to Radiometry and Photometry, 2nd ed., Artech House (2014)"
MCC_BASICS = cite(MCCLUNEY2, "Ch. 1-2 (radiometric and photometric quantities: intensity, irradiance / "
                             "illuminance, radiance / luminance; inverse-square law E = I cos(theta)/d^2; "
                             "Lambert's cosine law; Lambertian reflector L = rho E / pi; solid angle of a right "
                             "circular cone 2 pi (1 - cos alpha))")

# ---- surveillance / target acquisition -----------------------------------------------------------------
IEC62676 = cite("IEC 62676-4:2014, Video surveillance systems for use in security applications - Part 4: "
                "Application guidelines", "observation categories (detection, observation, recognition, "
                "identification) and minimum pixel densities on the target in px/m")
AXIS_DORI = cite("Axis Communications, white paper 'Pixel density based on IEC 62676-4:2014' (retrieved 2026)",
                 "DORI table: 4 / 10 / 20 / 40 px across a 16 cm face width = 25 / 63 (62.5) / 125 / 250 px/m",
                 url="https://whitepapers.axis.com/en/pixel-density-based-on-iec-62676-4-2014")
AXIS_THERMAL = cite("Axis Communications, white paper 'Thermal cameras' (retrieved 2026)",
                    "section 'Detection range according to Johnson's criteria': a person is typically defined with a "
                    "critical width of 0.75 m, a vehicle with a critical length of 2.3 m",
                    url="https://whitepapers.axis.com/thermal-cameras")
JOHNSON1958 = cite("J. Johnson, Analysis of image forming systems, Image Intensifier Symposium (AD 220160), U.S. "
                   "Army Research and Development Laboratories, Fort Belvoir VA (1958), pp. 244-273",
                   "cycles (line pairs) across the target critical dimension for 50 % probability: detection "
                   "1.0, orientation 1.4, recognition 4.0, identification 6.4",
                   url="https://home.cis.rit.edu/~cnspci/references/johnson1958.pdf")

# ---- video ---------------------------------------------------------------------------------------------
POYNTON2 = cite("C. Poynton, Digital Video and HD: Algorithms and Interfaces, 2nd ed., Morgan Kaufmann (2012)",
                "chapters on raster images / sample rates and chroma subsampling (4:4:4, 4:2:2, 4:2:0 sample "
                "ratios)")
