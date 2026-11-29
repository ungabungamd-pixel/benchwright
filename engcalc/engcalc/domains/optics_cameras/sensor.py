"""Image sensor radiometry and noise: photon energy, photons and electrons per pixel, EMVA 1288 SNR and dynamic
range, Nyquist frequency, and spatial-frequency unit conversion (cycles/mm, cycles/pixel, LP/PH, LW/PH)."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, calculator, constants

from ._refs import EMVA_DR, EMVA_PHOTONS, EMVA_SNR, ISO12233, SI9_CONST

_PITCH = Input("pixel_pitch", "um", "pixel pitch (square pixels)", gt=0, max=100)
_QE = Input("quantum_efficiency", "1", "total quantum efficiency at the wavelength (fraction or '%'; includes "
            "fill factor and microlenses)", gt=0, max=1)


@calculator(
    id="photon_energy",
    title="Photon energy, frequency and wavelength (E = h c / lambda); photons per joule",
    description="Convert between wavelength, frequency and photon energy (eV, J), with the number of photons "
                "per joule and the wavenumber. Give exactly one of wavelength, frequency or energy.",
    inputs=[Input("wavelength", "nm", "vacuum wavelength", optional=True, gt=0, max=1e9),
            Input("frequency", "Hz", "frequency", optional=True, gt=0, max=1e22),
            Input("energy", "eV", "photon energy", optional=True, gt=0, max=1e9)],
    outputs=[Output("wavelength", "nm", "vacuum wavelength"), Output("frequency", "Hz", "frequency"),
             Output("energy", "eV", "photon energy"), Output("energy_joule", "J", "photon energy in joules"),
             Output("photons_per_joule", "1/J", "photons per joule of radiant energy (= photons/s per W)"),
             Output("wavenumber", "1/cm", "wavenumber 1/lambda")],
    formula=["E = h nu = h c / lambda", "photons per joule = 1/E", "h, c, e exact (SI 2019)"],
    assumptions=["vacuum wavelength (air wavelengths are shorter by n_air = 1.0003)"],
    citations=[SI9_CONST],
    confidence="high",
    constraints=[Constraint.exactly(1, ["wavelength", "frequency", "energy"])],
    tags=["photon energy", "electron volt", "wavelength to energy", "frequency", "photons per watt", "eV to nm",
          "wavenumber"],
    golden=[
        Golden({"wavelength": "550 nm"},
               {"energy": 2.2542582, "energy_joule": 3.6117197e-19, "frequency": 5.4507720e14,
                "photons_per_joule": 2.7687641e18, "wavenumber": 18181.818},
               source="hand: hc = 6.62607015e-34*299792458 = 1.98644586e-25 J m; /550e-9 = 3.6117197e-19 J = "
                      "2.2542582 eV; nu = c/lambda = 5.4507720e14 Hz", kind="hand"),
        Golden({"energy": "1 eV"}, {"wavelength": 1239.8420, "frequency": 2.4179892e14},
               source="hand: lambda = h c / e = 1.98644586e-25/1.602176634e-19 = 1.2398420e-6 m = 1239.8420 nm; "
                      "nu = e/h = 2.4179892e14 Hz", kind="hand"),
        Golden({"wavelength": "850 nm"}, {"energy": 1.4586376},
               source="hand (850 nm IR LED): 1239.84198/850 = 1.4586376 eV", kind="hand"),
    ],
)
def photon_energy(wavelength, frequency, energy):
    h, c, e = constants.H, constants.C, constants.E_CHARGE
    if wavelength is not None:
        ej = h * c / (wavelength * 1e-9)
    elif frequency is not None:
        ej = h * frequency
    else:
        ej = energy * e
    lam_m = h * c / ej
    return {"wavelength": lam_m * 1e9, "frequency": ej / h, "energy": ej / e, "energy_joule": ej,
            "photons_per_joule": 1.0 / ej, "wavenumber": 0.01 / lam_m}


@calculator(
    id="photons_per_pixel",
    title="Photons and photo-electrons per pixel from sensor irradiance (EMVA 1288)",
    description="Mean number of photons hitting one pixel during the exposure, mu_p = A E t lambda / (h c), the "
                "photo-electrons eta mu_p, and the shot-noise-limited SNR sqrt(mu_e). Use the irradiance ON THE "
                "SENSOR (see optics_cameras.active_illumination_signal for a full chain).",
    inputs=[Input("irradiance", "W/m^2", "irradiance on the sensor surface (quasi-monochromatic)", min=0, max=1e9),
            _PITCH, Input("exposure_time", "s", "exposure time", gt=0, max=86400),
            Input("wavelength", "nm", "wavelength", gt=100, max=20000), _QE],
    outputs=[Output("photons", "1", "mean photons per pixel mu_p"),
             Output("electrons", "1", "mean photo-electrons mu_e = eta mu_p"),
             Output("shot_noise_snr", "1", "shot-noise-limited SNR sqrt(mu_e)")],
    formula=["mu_p = A E t_exp lambda / (h c), A = pitch^2", "mu_e = eta mu_p", "SNR_shot = sqrt(mu_e)"],
    assumptions=["quasi-monochromatic light (use the band centre for narrow sources)", "A = full pixel area "
                 "(EMVA convention: fill factor and microlenses are inside eta)", "linear sensor below saturation"],
    citations=[EMVA_PHOTONS],
    confidence="high",
    tags=["photons per pixel", "photon count", "electrons", "quantum efficiency", "irradiance", "shot noise",
          "low light", "sensitivity", "emva 1288"],
    golden=[
        Golden({"irradiance": "0.01 W/m^2", "pixel_pitch": "3.45 um", "exposure_time": "10 ms",
                "wavelength": "550 nm", "quantum_efficiency": "60 %"},
               {"photons": 3295.5215, "electrons": 1977.3129, "shot_noise_snr": 44.466987},
               source="hand: A = (3.45e-6)^2 = 1.19025e-11 m^2; energy = 0.01*1.19025e-11*0.01 = 1.19025e-15 J; "
                      "/3.6117197e-19 J = 3295.5215 photons; *0.6 = 1977.3129 e-; sqrt = 44.466987", kind="hand"),
        Golden({"irradiance": "1 W/m^2", "pixel_pitch": "10 um", "exposure_time": "1 ms",
                "wavelength": "1239.841984 nm", "quantum_efficiency": 0.5},
               {"photons": 624150.91, "electrons": 312075.45},
               source="hand: 1 eV photons (1239.841984 nm): energy 1*1e-10*1e-3 = 1e-13 J / 1.602176634e-19 J = "
                      "624150.91 photons; *0.5 = 312075.45 e-", kind="hand"),
    ],
)
def photons_per_pixel(irradiance, pixel_pitch, exposure_time, wavelength, quantum_efficiency):
    a = (pixel_pitch * 1e-6) ** 2
    mu_p = a * irradiance * exposure_time * (wavelength * 1e-9) / (constants.H * constants.C)
    mu_e = quantum_efficiency * mu_p
    return {"photons": mu_p, "electrons": mu_e, "shot_noise_snr": math.sqrt(mu_e)}


def _sigma_q2_over_k2(system_gain):
    return 0.0 if system_gain is None else (1.0 / 12.0) / (system_gain * system_gain)


@calculator(
    id="sensor_snr",
    title="Image sensor signal-to-noise ratio (EMVA 1288 linear model)",
    description="SNR of one pixel from the mean photon count, quantum efficiency and temporal dark noise "
                "(read noise incl. dark-current shot noise), with optional quantisation noise from the system "
                "gain and a saturation check against the full well / saturation capacity.",
    inputs=[Input("photons", "1", "mean photons per pixel during the exposure (see optics_cameras."
                  "photons_per_pixel)", min=0, max=1e12), _QE,
            Input("dark_noise", "1", "temporal dark noise sigma_d in electrons rms (read noise + dark shot noise)",
                  min=0, max=1e6),
            Input("system_gain", "1", "overall system gain K in DN per electron (adds quantisation noise 1/12 "
                  "DN^2); omit to ignore quantisation", optional=True, gt=0, max=1000),
            Input("saturation_capacity", "1", "saturation capacity / full well in electrons; omit to skip the "
                  "check", optional=True, gt=0, max=1e9)],
    outputs=[Output("signal_electrons", "1", "mean signal electrons eta mu_p"),
             Output("noise_electrons", "1", "total temporal noise in electrons"),
             Output("snr", "1", "signal-to-noise ratio"),
             Output("snr_db", "dB", "SNR in dB (20 log10)"),
             Output("snr_bits", "1", "SNR in bits (log2)"),
             Output("saturation", "text", "'not saturated', 'saturated' or 'unknown (no saturation_capacity)'")],
    formula=["mu_e = eta mu_p", "noise^2 = sigma_d^2 + sigma_q^2/K^2 + mu_e  (sigma_q^2 = 1/12 DN^2)",
             "SNR = mu_e / sqrt(sigma_d^2 + sigma_q^2/K^2 + mu_e)", "SNR_dB = 20 log10 SNR"],
    assumptions=["EMVA 1288 linear camera model (no non-linearity, no spatial non-uniformity / FPN)",
                 "Poisson photon shot noise", "dark noise given at the exposure time and temperature of use"],
    citations=[EMVA_SNR],
    confidence="high",
    tags=["snr", "signal to noise", "read noise", "shot noise", "dark noise", "emva 1288", "low light camera",
          "noise electrons", "full well"],
    golden=[
        Golden({"photons": 10000, "quantum_efficiency": "50 %", "dark_noise": 5},
               {"signal_electrons": 5000.0, "noise_electrons": 70.887234, "snr": 70.534562, "snr_db": 36.968039,
                "saturation": "unknown (no saturation_capacity)"},
               source="hand: mu_e = 5000; noise = sqrt(25 + 5000) = 70.887234; SNR = 70.534562 = 36.968039 dB",
               kind="hand"),
        Golden({"photons": 100, "quantum_efficiency": 0.8, "dark_noise": 3, "system_gain": 0.5,
                "saturation_capacity": 10000},
               {"noise_electrons": 9.4516313, "snr": 8.4641474, "saturation": "not saturated"},
               source="hand: sigma_q^2/K^2 = (1/12)/0.25 = 0.333333; noise = sqrt(9 + 0.333333 + 80) = 9.4516313; "
                      "SNR = 80/9.4516313 = 8.4641474", kind="hand"),
    ],
)
def sensor_snr(photons, quantum_efficiency, dark_noise, system_gain, saturation_capacity):
    mu_e = quantum_efficiency * photons
    noise = math.sqrt(dark_noise ** 2 + _sigma_q2_over_k2(system_gain) + mu_e)
    if noise == 0.0:
        noise = 1e-300
    snr = mu_e / noise
    w = []
    if saturation_capacity is None:
        sat = "unknown (no saturation_capacity)"
    elif mu_e >= saturation_capacity:
        sat = "saturated"
        w.append(f"signal {mu_e:.6g} e- reaches the saturation capacity {saturation_capacity:.6g} e-: the pixel "
                 "clips and the SNR shown is not achieved")
    else:
        sat = "not saturated"
    if mu_e <= 0:
        return {"signal_electrons": 0.0, "noise_electrons": noise, "snr": 0.0, "snr_db": -1000.0,
                "snr_bits": -1000.0, "saturation": sat,
                "_warnings": w + ["zero signal: SNR = 0 (dB / bits reported as -1000)"]}
    return {"signal_electrons": mu_e, "noise_electrons": noise, "snr": snr, "snr_db": 20.0 * math.log10(snr),
            "snr_bits": math.log2(snr), "saturation": sat, "_warnings": w}


@calculator(
    id="sensor_dynamic_range",
    title="Image sensor dynamic range (EMVA 1288) and maximum SNR",
    description="Dynamic range of a sensor/camera as the ratio of saturation capacity to the absolute "
                "sensitivity threshold (EMVA 1288), in ratio, dB and stops, plus the simple full-well / read-noise "
                "ratio and the maximum SNR sqrt(mu_e.sat).",
    inputs=[Input("saturation_capacity", "1", "saturation capacity (or full well) in electrons", gt=0, max=1e9),
            Input("dark_noise", "1", "temporal dark noise sigma_d in electrons rms", min=0, max=1e6),
            Input("system_gain", "1", "system gain K in DN per electron (adds quantisation noise); omit to ignore",
                  optional=True, gt=0, max=1000)],
    outputs=[Output("threshold_electrons", "1", "absolute sensitivity threshold mu_e.min (SNR = 1)"),
             Output("dynamic_range", "1", "DR = mu_e.sat / mu_e.min"),
             Output("dynamic_range_db", "dB", "DR in dB (20 log10)"),
             Output("dynamic_range_stops", "1", "DR in stops (log2)"),
             Output("simple_dynamic_range", "1", "full well / dark noise (common datasheet definition)"),
             Output("snr_max", "1", "maximum SNR sqrt(mu_e.sat)"),
             Output("snr_max_db", "dB", "maximum SNR in dB")],
    formula=["mu_e.min = sqrt(sigma_d^2 + sigma_q^2/K^2 + 1/4) + 1/2", "DR = mu_e.sat / mu_e.min",
             "DR_dB = 20 log10 DR", "SNR_max = sqrt(mu_e.sat)"],
    assumptions=["EMVA 1288 linear model", "DR in electrons equals DR in photons (eta cancels)"],
    citations=[EMVA_DR],
    confidence="high",
    tags=["dynamic range", "emva 1288", "full well", "read noise", "absolute sensitivity threshold", "stops",
          "hdr", "max snr", "camera sensor"],
    golden=[
        Golden({"saturation_capacity": 40951, "dark_noise": 30.8, "system_gain": 0.098},
               {"threshold_electrons": 31.4, "dynamic_range": 1303.0, "dynamic_range_db": 62.3, "snr_max": 202.0,
                "snr_max_db": 46.1},
               tol={"threshold_electrons": 2e-3, "dynamic_range": 1e-3, "dynamic_range_db": 1e-3,
                    "snr_max": 2e-3, "snr_max_db": 1e-3},
               source="EMVA 1288 Release 4.0 Linear, Appendix G summary data sheet example: K = 0.098 DN/e-, "
                      "sigma_d = 30.8 e-, mu_e.min = 31.4 e-, mu_e.sat = 40951 e-, SNR_max = 202 (46.1 dB), "
                      "DR = 1303 (62.3 dB)", kind="published"),
        Golden({"saturation_capacity": 10000, "dark_noise": 2},
               {"threshold_electrons": 2.5615528, "dynamic_range": 3903.8820, "dynamic_range_db": 71.829934,
                "dynamic_range_stops": 11.930694, "simple_dynamic_range": 5000.0, "snr_max": 100.0},
               source="hand: mu_e.min = sqrt(4 + 0.25) + 0.5 = 2.5615528; DR = 10000/2.5615528 = 3903.8820 = "
                      "71.829934 dB = 11.930694 stops; simple 10000/2 = 5000; sqrt(10000) = 100", kind="hand"),
    ],
)
def sensor_dynamic_range(saturation_capacity, dark_noise, system_gain):
    mu_min = math.sqrt(dark_noise ** 2 + _sigma_q2_over_k2(system_gain) + 0.25) + 0.5
    dr = saturation_capacity / mu_min
    simple = saturation_capacity / dark_noise if dark_noise > 0 else dr
    smax = math.sqrt(saturation_capacity)
    return {"threshold_electrons": mu_min, "dynamic_range": dr, "dynamic_range_db": 20.0 * math.log10(dr),
            "dynamic_range_stops": math.log2(dr), "simple_dynamic_range": simple, "snr_max": smax,
            "snr_max_db": 20.0 * math.log10(smax),
            "_warnings": [] if dark_noise > 0 else ["dark_noise = 0: simple DR reported as the EMVA DR"]}


@calculator(
    id="sensor_nyquist_frequency",
    title="Sensor Nyquist frequency (lp/mm) and resolution limit in LP/PH and LW/PH",
    description="Highest spatial frequency a pixel array can sample without aliasing: Nyquist = 1/(2 p) "
                "cycles (line pairs) per mm, and the same limit in line pairs and line widths per picture height.",
    inputs=[_PITCH, Input("image_height_px", "1", "image height in pixels", integer=True, min=1, max=200000)],
    outputs=[Output("nyquist_frequency", "1/mm", "Nyquist frequency 1/(2p), cycles (line pairs) per mm"),
             Output("sampling_frequency", "1/mm", "sampling frequency 1/p"),
             Output("nyquist_lp_per_ph", "1", "Nyquist in line pairs per picture height = H_px / 2"),
             Output("nyquist_lw_per_ph", "1", "Nyquist in line widths per picture height = H_px"),
             Output("sensor_height", "mm", "active image height H_px * p")],
    formula=["f_N = 1 / (2 p)", "LP/PH = H_px / 2 at Nyquist; LW/PH = 2 LP/PH"],
    assumptions=["monochrome sensor (a Bayer colour sensor resolves less, especially in red/blue)",
                 "square pixels with pitch p"],
    citations=[ISO12233],
    confidence="high",
    tags=["nyquist", "lp/mm", "line pairs per mm", "pixel resolution", "aliasing", "sensor resolution", "lw/ph",
          "sampling"],
    golden=[
        Golden({"pixel_pitch": "3.45 um", "image_height_px": 1088},
               {"nyquist_frequency": 144.92754, "sampling_frequency": 289.85507, "nyquist_lp_per_ph": 544.0,
                "nyquist_lw_per_ph": 1088.0, "sensor_height": 3.7536},
               source="hand: 1/(2*0.00345 mm) = 144.92754 lp/mm; 1088/2 = 544 LP/PH; 1088*0.00345 = 3.7536 mm",
               kind="hand"),
        Golden({"pixel_pitch": "1.12 um", "image_height_px": 2464}, {"nyquist_frequency": 446.42857},
               source="hand: 1/(2*0.00112) = 446.42857 lp/mm", kind="hand"),
    ],
)
def sensor_nyquist_frequency(pixel_pitch, image_height_px):
    p = pixel_pitch / 1000.0
    return {"nyquist_frequency": 1.0 / (2.0 * p), "sampling_frequency": 1.0 / p,
            "nyquist_lp_per_ph": image_height_px / 2.0, "nyquist_lw_per_ph": float(image_height_px),
            "sensor_height": image_height_px * p}


@calculator(
    id="spatial_frequency_units",
    title="Convert resolution units: cycles/mm (lp/mm), cycles/pixel, LP/PH, LW/PH",
    description="Convert a spatial frequency between line pairs per mm on the sensor, cycles per pixel, line "
                "pairs per picture height and line widths per picture height (ISO 12233 units). Give exactly one.",
    inputs=[_PITCH, Input("image_height_px", "1", "image height in pixels", integer=True, min=1, max=200000),
            Input("cycles_per_mm", "1/mm", "spatial frequency in cycles (line pairs) per mm", optional=True,
                  min=0),
            Input("cycles_per_pixel", "1", "spatial frequency in cycles per pixel (Nyquist = 0.5)", optional=True,
                  min=0, max=10),
            Input("lp_per_ph", "1", "line pairs per picture height", optional=True, min=0),
            Input("lw_per_ph", "1", "line widths per picture height", optional=True, min=0)],
    outputs=[Output("cycles_per_mm", "1/mm", "cycles (line pairs) per mm"),
             Output("cycles_per_pixel", "1", "cycles per pixel"),
             Output("lp_per_ph", "1", "line pairs per picture height"),
             Output("lw_per_ph", "1", "line widths per picture height")],
    formula=["cycles/pixel = cycles/mm * p", "LP/PH = cycles/pixel * H_px", "LW/PH = 2 LP/PH"],
    assumptions=["square pixels", "frequencies measured vertically relative to the picture height"],
    citations=[ISO12233],
    confidence="high",
    constraints=[Constraint.exactly(1, ["cycles_per_mm", "cycles_per_pixel", "lp_per_ph", "lw_per_ph"])],
    tags=["lp/mm", "line pairs", "lw/ph", "lp/ph", "cycles per pixel", "mtf50", "resolution units", "iso 12233"],
    golden=[
        Golden({"pixel_pitch": "1.55 um", "image_height_px": 3040, "cycles_per_mm": "100 1/mm"},
               {"cycles_per_pixel": 0.155, "lp_per_ph": 471.2, "lw_per_ph": 942.4},
               source="hand: 100*0.00155 = 0.155 c/px; *3040 = 471.2 LP/PH; *2 = 942.4 LW/PH", kind="hand"),
        Golden({"pixel_pitch": "2 um", "image_height_px": 2000, "cycles_per_pixel": 0.25},
               {"cycles_per_mm": 125.0, "lp_per_ph": 500.0, "lw_per_ph": 1000.0},
               source="hand: 0.25/0.002 = 125 c/mm; 0.25*2000 = 500 LP/PH; 1000 LW/PH", kind="hand"),
    ],
)
def spatial_frequency_units(pixel_pitch, image_height_px, cycles_per_mm, cycles_per_pixel, lp_per_ph, lw_per_ph):
    p = pixel_pitch / 1000.0
    if cycles_per_mm is not None:
        cpp = cycles_per_mm * p
    elif cycles_per_pixel is not None:
        cpp = cycles_per_pixel
    elif lp_per_ph is not None:
        cpp = lp_per_ph / image_height_px
    else:
        cpp = lw_per_ph / 2.0 / image_height_px
    w = ["above Nyquist (0.5 cycles/pixel): the sensor cannot resolve this frequency (aliasing)"] if cpp > 0.5 else []
    return {"cycles_per_mm": cpp / p, "cycles_per_pixel": cpp, "lp_per_ph": cpp * image_height_px,
            "lw_per_ph": 2.0 * cpp * image_height_px, "_warnings": w}
