"""Illumination: point-source illuminance (inverse-square + cosine law), LED beam spot, IR illuminator irradiance,
luminous <-> radiant flux via the CIE V(lambda) table, Lambertian luminance, the active-illumination (IR LED)
signal budget down to electrons per pixel, and the solid angle of a cone."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, constants, get_table

from ._refs import CIE_V, EMVA_PHOTONS, MCC_BASICS, SI9_KCD, SMITH_RAD

K_CD = 683.0          # lm/W, SI defining constant (540 THz); CIE K_m for photopic V(lambda)

_HALF = Input("beam_half_angle", "deg", "beam half-angle (cone half-angle; a '60 deg beam' is 30 deg)", gt=0,
              max=90, range_note="up to a hemisphere (90 deg half-angle)")


def _cone_sr(half_deg: float) -> float:
    return 2.0 * math.pi * (1.0 - math.cos(math.radians(half_deg)))


@calculator(
    id="point_source_illuminance",
    title="Illuminance (lux) from a point source: inverse-square and cosine law",
    description="Illuminance on a surface at a distance from a source of known luminous intensity (candela), "
                "E = I cos(theta) / d^2, with theta the angle between the surface normal and the source.",
    inputs=[Input("luminous_intensity", "cd", "luminous intensity of the source towards the surface", min=0),
            Input("distance", "m", "source-to-surface distance", gt=0),
            Input("incidence_angle", "deg", "angle between the surface normal and the direction to the source",
                  default="0 deg", default_note="0 = surface faces the source", min=0, max=90)],
    outputs=[Output("illuminance", "lx", "illuminance on the surface (1 fc = 1 lm/ft^2 = 10.764 lx)")],
    formula=["E = I cos(theta) / d^2"],
    assumptions=["point source: distance at least about 5x the source size (far field)", "no reflections from "
                 "surroundings", "intensity is the value in the direction of the surface"],
    citations=[MCC_BASICS, SMITH_RAD],
    confidence="high",
    tags=["inverse square", "lux", "illuminance", "candela", "point source", "cosine law", "lighting",
          "foot candle", "how many lux", "candela to lux", "lux at distance", "light level"],
    golden=[
        Golden({"luminous_intensity": "1000 cd", "distance": "2 m"}, {"illuminance": 250.0},
               source="hand: 1000/2^2 = 250 lx", kind="hand"),
        Golden({"luminous_intensity": "1000 cd", "distance": "2 m", "incidence_angle": "60 deg"},
               {"illuminance": 125.0}, source="hand: 1000*cos 60/4 = 125 lx", kind="hand"),
        Golden({"luminous_intensity": "100 cd", "distance": "10 ft"}, {"illuminance": 10.763910},
               source="hand: 100/3.048^2 = 10.763910 lx (= 1 foot-candle: 1 cd at 1 ft)", kind="hand"),
    ],
)
def point_source_illuminance(luminous_intensity, distance, incidence_angle):
    return {"illuminance": luminous_intensity * math.cos(math.radians(incidence_angle)) / distance ** 2}


@calculator(
    id="led_beam_illuminance",
    title="LED / flashlight beam: intensity (cd), spot size and lux from lumens and beam angle",
    description="Average luminous intensity of a light whose flux is spread uniformly over a cone, the on-axis "
                "illuminance at a distance, the spot diameter and the mean illuminance over the spot.",
    inputs=[Input("luminous_flux", "lm", "luminous flux in the beam (lumens)", gt=0), _HALF,
            Input("distance", "m", "distance to the target", gt=0)],
    outputs=[Output("solid_angle", "sr", "beam solid angle 2 pi (1 - cos alpha)"),
             Output("average_intensity", "cd", "average luminous intensity flux / solid angle"),
             Output("center_illuminance", "lx", "on-axis illuminance I / d^2"),
             Output("spot_diameter", "m", "illuminated spot diameter 2 d tan(alpha) on a flat target"),
             Output("mean_spot_illuminance", "lx", "flux / spot area on a flat target")],
    formula=["Omega = 2 pi (1 - cos alpha)", "I = Phi / Omega", "E_axis = I / d^2", "D_spot = 2 d tan(alpha)",
             "E_mean = Phi / (pi (d tan alpha)^2)"],
    assumptions=["uniform intensity inside the cone and none outside (real beams have a soft edge: use the "
                 "datasheet's intensity for accuracy)", "flat target perpendicular to the beam axis",
                 "far field"],
    citations=[MCC_BASICS],
    confidence="medium",
    accuracy="top-hat beam approximation; real LED / reflector beams peak on axis",
    tags=["led", "beam angle", "lumens to lux", "lumens to candela", "flashlight", "spotlight", "spot size",
          "illuminance", "lighting"],
    golden=[
        Golden({"luminous_flux": "100 lm", "beam_half_angle": "30 deg", "distance": "2 m"},
               {"solid_angle": 0.84178721, "average_intensity": 118.79487, "center_illuminance": 29.698717,
                "spot_diameter": 2.3094011, "mean_spot_illuminance": 23.873241},
               source="hand: Omega = 2 pi (1 - 0.8660254) = 0.84178721 sr; I = 100/0.84178721 = 118.79487 cd; "
                      "E = 118.79487/4 = 29.698717 lx; spot 4 tan 30 = 2.3094011 m; 100/(pi 1.1547005^2) = 23.873241",
               kind="hand"),
        Golden({"luminous_flux": "1000 lm", "beam_half_angle": "90 deg", "distance": "1 m"},
               {"average_intensity": 159.15494},
               source="hand (hemisphere): Omega = 2 pi = 6.2831853 sr; I = 1000/6.2831853 = 159.15494 cd",
               kind="hand"),
    ],
)
def led_beam_illuminance(luminous_flux, beam_half_angle, distance):
    om = _cone_sr(beam_half_angle)
    i = luminous_flux / om
    w = []
    if beam_half_angle >= 89.999:
        spot, mean = 0.0, 0.0
        w.append("90 deg half-angle: the spot on a flat target is unbounded (spot diameter and mean illuminance "
                 "reported as 0)")
    else:
        r = distance * math.tan(math.radians(beam_half_angle))
        spot, mean = 2.0 * r, luminous_flux / (math.pi * r * r)
    return {"solid_angle": om, "average_intensity": i, "center_illuminance": i / distance ** 2,
            "spot_diameter": spot, "mean_spot_illuminance": mean, "_warnings": w}


@calculator(
    id="ir_illuminator_irradiance",
    title="IR / LED illuminator irradiance at a distance (radiometric, W/sr -> W/m^2)",
    description="Irradiance on a target from an infrared (or any) LED illuminator given its radiant intensity "
                "(mW/sr, from the datasheet) or its radiant flux and beam half-angle (uniform cone), plus the "
                "spot diameter. Use for night-vision cameras, IR depth sensors, line-of-sight links.",
    inputs=[Input("radiant_intensity", "mW/sr", "radiant intensity on axis; omit when giving radiant_flux",
                  optional=True, gt=0),
            Input("radiant_flux", "mW", "total optical output power in the beam; omit when giving "
                  "radiant_intensity", optional=True, gt=0), _HALF,
            Input("distance", "m", "distance to the target", gt=0),
            Input("incidence_angle", "deg", "angle of the target surface normal to the beam", default="0 deg",
                  default_note="0 = target faces the illuminator", min=0, max=90)],
    outputs=[Output("irradiance", "W/m^2", "irradiance on the target I cos(theta) / d^2"),
             Output("radiant_intensity", "mW/sr", "radiant intensity used (given, or flux / cone solid angle)"),
             Output("spot_diameter", "m", "beam spot diameter 2 d tan(alpha)")],
    formula=["I = Phi / (2 pi (1 - cos alpha)) when the flux is given (uniform cone)", "E = I cos(theta) / d^2",
             "D_spot = 2 d tan(alpha)"],
    assumptions=["far field, point-source behaviour", "uniform cone when computed from flux", "no atmospheric "
                 "absorption or scattering", "electrical-to-optical efficiency already in the radiant values"],
    citations=[MCC_BASICS],
    confidence="high",
    constraints=[Constraint.exactly(1, ["radiant_intensity", "radiant_flux"])],
    tags=["ir illuminator", "infrared led", "850 nm", "940 nm", "irradiance", "mw/sr", "night vision",
          "radiant intensity", "ir flood light"],
    golden=[
        Golden({"radiant_intensity": "500 mW/sr", "beam_half_angle": "15 deg", "distance": "5 m"},
               {"irradiance": 0.02, "spot_diameter": 2.6794919},
               source="hand: E = 0.5 W/sr / 25 m^2 = 0.02 W/m^2; spot 10 tan 15 = 2.6794919 m", kind="hand"),
        Golden({"radiant_flux": "1 W", "beam_half_angle": "45 deg", "distance": "3 m"},
               {"radiant_intensity": 543.38897, "irradiance": 0.060376552, "spot_diameter": 6.0},
               source="hand: Omega = 2 pi (1 - 0.70710678) = 1.8403024 sr; I = 1000/1.8403024 = 543.38897 mW/sr; "
                      "E = 0.54338897/9 = 0.060376552 W/m^2", kind="hand"),
    ],
)
def ir_illuminator_irradiance(radiant_intensity, radiant_flux, beam_half_angle, distance, incidence_angle):
    i_mw = radiant_intensity if radiant_intensity is not None else radiant_flux / _cone_sr(beam_half_angle)
    spot = 0.0 if beam_half_angle >= 89.999 else 2.0 * distance * math.tan(math.radians(beam_half_angle))
    return {"irradiance": i_mw / 1000.0 * math.cos(math.radians(incidence_angle)) / distance ** 2,
            "radiant_intensity": i_mw, "spot_diameter": spot}


@calculator(
    id="luminous_radiant_conversion",
    title="Lumens <-> watts for monochromatic light (683 lm/W x CIE V(lambda))",
    description="Convert radiant flux (W) to luminous flux (lm) or back for monochromatic light (laser, narrow "
                "LED) using the CIE photopic luminous efficiency V(lambda) table: Phi_v = 683 lm/W V(lambda) "
                "Phi_e. Infrared (> 780 nm) and UV (< 380 nm) have no photometric value.",
    inputs=[Input("wavelength", "nm", "wavelength in air", min=380, max=780,
                  range_note="V(lambda) is defined 380-780 nm; outside it the light is invisible (0 lm)",
                  fix="for infrared or UV light work in radiometric units (W, W/sr, W/m^2)"),
            Input("radiant_flux", "W", "radiant flux; omit when giving luminous_flux", optional=True, min=0),
            Input("luminous_flux", "lm", "luminous flux; omit when giving radiant_flux", optional=True, min=0)],
    outputs=[Output("luminous_flux", "lm", "luminous flux"), Output("radiant_flux", "W", "radiant flux"),
             Output("v_lambda", "1", "photopic luminous efficiency V(lambda) (linear interpolation, 5 nm table)"),
             Output("luminous_efficacy", "lm/W", "luminous efficacy of the radiation 683 V(lambda)")],
    formula=[("Phi_v = K_m V(lambda) Phi_e, K_m = 683 lm/W", CIE_V),
             ("K_cd = 683 lm/W at 540 THz (SI definition of the candela)", SI9_KCD)],
    assumptions=["monochromatic (or very narrow-band) light; broadband sources need the spectral integral",
                 "photopic (daylight-adapted) vision, CIE 2-degree observer", "V linearly interpolated between "
                 "the 5 nm table rows"],
    citations=[CIE_V, SI9_KCD],
    confidence="high",
    constraints=[Constraint.exactly(1, ["radiant_flux", "luminous_flux"])],
    tags=["lumens to watts", "watts to lumens", "luminous efficacy", "v lambda", "photopic", "laser lumens",
          "683 lm/w", "photometry", "radiometry"],
    golden=[
        Golden({"wavelength": "555 nm", "radiant_flux": "1 W"}, {"luminous_flux": 683.0, "v_lambda": 1.0},
               source="CIE 018:2019 Table 1: V(555 nm) = 1 -> 683 lm/W x 1 W = 683 lm", kind="standard"),
        Golden({"wavelength": "650 nm", "radiant_flux": "1 W"}, {"luminous_flux": 73.081, "v_lambda": 0.107},
               source="hand: V(650 nm) = 0.107 (CIE table); 683*0.107 = 73.081 lm", kind="hand"),
        Golden({"wavelength": "532 nm", "radiant_flux": "5 mW"}, {"luminous_flux": 3.0159232},
               source="hand (green laser): V(532) = 0.862 + 0.4*(0.9148501 - 0.862) = 0.88314004; 683*0.88314004*"
                      "0.005 = 3.0159232 lm", kind="hand"),
        Golden({"wavelength": "555 nm", "luminous_flux": "1 lm"}, {"radiant_flux": 0.0014641288},
               source="hand: 1/683 = 0.0014641288 W", kind="hand"),
        Golden({"wavelength": "850 nm", "radiant_flux": "1 W"}, raises="RangeError",
               source="850 nm is infrared: outside V(lambda) -> refused", kind="hand"),
    ],
)
def luminous_radiant_conversion(wavelength, radiant_flux, luminous_flux):
    v = get_table("optics_cameras.cie_photopic_v").value("v", {}, wavelength)
    eff = K_CD * v
    if radiant_flux is not None:
        luminous_flux = eff * radiant_flux
    else:
        if v < 1e-4 and luminous_flux > 0:
            raise RangeError(f"V({wavelength:g} nm) = {v:.3g} is almost zero: the radiant power for this luminous "
                             "flux is huge and ill-defined", fix="use a wavelength nearer the visible peak")
        radiant_flux = luminous_flux / eff
    return {"luminous_flux": luminous_flux, "radiant_flux": radiant_flux, "v_lambda": v, "luminous_efficacy": eff}


@calculator(
    id="lambertian_luminance",
    title="Luminance of a diffuse (Lambertian) surface from illuminance and reflectance",
    description="Luminance (cd/m^2, nits) of a matte surface lit by a given illuminance: L = rho E / pi, and "
                "its luminous exitance rho E. Converts a lux level into the scene luminance a camera sees "
                "(e.g. an 18 % grey card).",
    inputs=[Input("illuminance", "lx", "illuminance on the surface", min=0, max=1e7),
            Input("reflectance", "1", "diffuse reflectance (fraction or '%'; 18 % grey card = 0.18)", min=0,
                  max=1)],
    outputs=[Output("luminance", "cd/m^2", "luminance L = rho E / pi"),
             Output("luminous_exitance", "lx", "luminous exitance M = rho E (lm/m^2)")],
    formula=["M = rho E", "L = M / pi (Lambertian)"],
    assumptions=["ideal diffuse (Lambertian) reflector: same luminance from every direction",
                 "glossy / retro-reflective surfaces deviate strongly"],
    citations=[MCC_BASICS, SMITH_RAD],
    confidence="high",
    tags=["luminance", "nits", "cd/m2", "lambertian", "reflectance", "grey card", "lux to nits", "scene brightness"],
    golden=[
        Golden({"illuminance": "1000 lx", "reflectance": "18 %"}, {"luminance": 57.295780, "luminous_exitance": 180.0},
               source="hand: 0.18*1000/pi = 57.295780 cd/m^2", kind="hand"),
        Golden({"illuminance": "100000 lx", "reflectance": 0.9}, {"luminance": 28647.890},
               source="hand: 0.9*100000/pi = 28647.890 cd/m^2", kind="hand"),
    ],
)
def lambertian_luminance(illuminance, reflectance):
    m = reflectance * illuminance
    return {"luminance": m / math.pi, "luminous_exitance": m}


@calculator(
    id="active_illumination_signal",
    title="Active (IR LED) illumination budget: target irradiance to electrons per pixel",
    description="Signal a camera gets from a target lit by its own illuminator (e.g. 850/940 nm IR LEDs): target "
                "irradiance, Lambertian target radiance, sensor irradiance through the lens, photons and "
                "photo-electrons per pixel, and the shot-noise-limited SNR. Sizes IR illuminators for night "
                "vision and machine vision.",
    inputs=[Input("radiant_intensity", "mW/sr", "illuminator radiant intensity towards the target", gt=0),
            Input("distance", "m", "illuminator / camera to target distance", gt=0),
            Input("target_reflectance", "1", "diffuse reflectance of the target at the wavelength (fraction or "
                  "'%')", gt=0, max=1),
            Input("f_number", "1", "lens f-number", min=0.5, max=256),
            Input("exposure_time", "s", "exposure time", gt=0, max=3600),
            Input("pixel_pitch", "um", "pixel pitch", gt=0, max=100),
            Input("wavelength", "nm", "illuminator wavelength", gt=100, max=20000),
            Input("quantum_efficiency", "1", "sensor quantum efficiency at the wavelength (fraction or '%')", gt=0,
                  max=1),
            Input("lens_transmittance", "1", "lens (and filter / window) transmittance", default=1.0,
                  default_note="1.0 = ideal lossless optics", gt=0, max=1)],
    outputs=[Output("target_irradiance", "W/m^2", "irradiance on the target I / d^2"),
             Output("target_radiance", "W/(m^2*sr)", "radiance of the Lambertian target rho E / pi"),
             Output("sensor_irradiance", "W/m^2", "irradiance on the sensor pi L T / (4 N^2)"),
             Output("photons_per_pixel", "1", "mean photons per pixel"),
             Output("signal_electrons", "1", "mean photo-electrons per pixel"),
             Output("shot_noise_snr", "1", "shot-noise-limited SNR sqrt(electrons) (add read noise with "
                    "optics_cameras.sensor_snr)")],
    formula=[("E_t = I / d^2", MCC_BASICS), ("L = rho E_t / pi", MCC_BASICS),
             ("E_s = pi L T / (4 N^2)", SMITH_RAD), ("mu_p = p^2 E_s t lambda / (h c); mu_e = eta mu_p",
                                                     EMVA_PHOTONS)],
    assumptions=["illuminator co-located with the camera, target on axis and facing it", "Lambertian target, "
                 "far field (inverse-square)", "lens focused far away (magnification << 1), no cos^4 fall-off",
                 "no ambient light, no atmospheric loss", "quasi-monochromatic illuminator"],
    citations=[MCC_BASICS, SMITH_RAD, EMVA_PHOTONS],
    confidence="high",
    tags=["ir illumination", "night vision", "active illumination", "ir led range", "electrons per pixel",
          "illuminator sizing", "850 nm", "940 nm", "radiometric budget", "tof", "machine vision lighting"],
    golden=[
        Golden({"radiant_intensity": "500 mW/sr", "distance": "10 m", "target_reflectance": 0.5, "f_number": 2,
                "exposure_time": "20 ms", "pixel_pitch": "3 um", "wavelength": "850 nm",
                "quantum_efficiency": "30 %"},
               {"target_irradiance": 0.005, "target_radiance": 7.9577472e-4, "sensor_irradiance": 1.5625e-4,
                "photons_per_pixel": 120.34685, "signal_electrons": 36.104055, "shot_noise_snr": 6.0086650},
               source="hand: E_t = 0.5/100 = 0.005 W/m^2; L = 0.5*0.005/pi = 7.9577472e-4; E_s = pi L/16 = "
                      "1.5625e-4 W/m^2; mu_p = 9e-12*1.5625e-4*0.02*8.5e-7/1.98644586e-25 = 120.34685; mu_e = "
                      "36.104055", kind="hand"),
        Golden({"radiant_intensity": "1000 mW/sr", "distance": "20 m", "target_reflectance": 0.2, "f_number": 1.4,
                "exposure_time": "33 ms", "pixel_pitch": "2 um", "wavelength": "940 nm",
                "quantum_efficiency": 0.15, "lens_transmittance": 0.9},
               {"sensor_irradiance": 5.7397959e-5, "photons_per_pixel": 35.852670, "signal_electrons": 5.3779005},
               source="hand: E_t = 1/400 = 0.0025; E_s = 0.2*0.0025*0.9/(4*1.96) = 5.7397959e-5 W/m^2; mu_p = "
                      "4e-12*5.7397959e-5*0.033*9.4e-7/1.98644586e-25 = 35.852670; mu_e = 5.3779005", kind="hand"),
    ],
)
def active_illumination_signal(radiant_intensity, distance, target_reflectance, f_number, exposure_time,
                               pixel_pitch, wavelength, quantum_efficiency, lens_transmittance):
    e_t = radiant_intensity / 1000.0 / distance ** 2
    rad = target_reflectance * e_t / math.pi
    e_s = math.pi * rad * lens_transmittance / (4.0 * f_number ** 2)
    mu_p = (pixel_pitch * 1e-6) ** 2 * e_s * exposure_time * (wavelength * 1e-9) / (constants.H * constants.C)
    mu_e = quantum_efficiency * mu_p
    return {"target_irradiance": e_t, "target_radiance": rad, "sensor_irradiance": e_s,
            "photons_per_pixel": mu_p, "signal_electrons": mu_e, "shot_noise_snr": math.sqrt(mu_e)}


@calculator(
    id="solid_angle_cone",
    title="Solid angle of a cone (steradians) from its half-angle, or the half-angle from steradians",
    description="Solid angle of a right circular cone Omega = 2 pi (1 - cos alpha) from its half-angle, or the "
                "half-angle for a solid angle, with the fraction of a full sphere.",
    inputs=[Input("half_angle", "deg", "cone half-angle; omit when giving solid_angle", optional=True, gt=0,
                  max=180),
            Input("solid_angle", "sr", "solid angle; omit when giving half_angle", optional=True, gt=0,
                  max=12.566370614359172, range_note="a full sphere is 4 pi sr")],
    outputs=[Output("solid_angle", "sr", "solid angle"), Output("half_angle", "deg", "cone half-angle"),
             Output("full_angle", "deg", "full cone angle"),
             Output("sphere_fraction", "1", "fraction of the full sphere Omega / (4 pi)")],
    formula=["Omega = 2 pi (1 - cos alpha)", "alpha = acos(1 - Omega/(2 pi))"],
    assumptions=["right circular cone"],
    citations=[MCC_BASICS],
    confidence="high",
    constraints=[Constraint.exactly(1, ["half_angle", "solid_angle"])],
    tags=["solid angle", "steradian", "cone", "beam angle", "sr"],
    golden=[
        Golden({"half_angle": "90 deg"}, {"solid_angle": 6.2831853, "sphere_fraction": 0.5, "full_angle": 180.0},
               source="hand: hemisphere 2 pi (1 - 0) = 6.2831853 sr = half the sphere", kind="hand"),
        Golden({"half_angle": "30 deg"}, {"solid_angle": 0.84178721, "sphere_fraction": 0.066987298},
               source="hand: 2 pi (1 - 0.8660254) = 0.84178721 sr; /4 pi = 0.066987298", kind="hand"),
        Golden({"solid_angle": "1 sr"}, {"half_angle": 32.770537},
               source="hand: acos(1 - 1/(2 pi)) = acos(0.84084506) = 32.770537 deg", kind="hand"),
    ],
)
def solid_angle_cone(half_angle, solid_angle):
    if solid_angle is None:
        solid_angle = _cone_sr(half_angle)
    else:
        half_angle = math.degrees(math.acos(1.0 - solid_angle / (2.0 * math.pi)))
    return {"solid_angle": solid_angle, "half_angle": half_angle, "full_angle": 2.0 * half_angle,
            "sphere_fraction": solid_angle / (4.0 * math.pi)}
