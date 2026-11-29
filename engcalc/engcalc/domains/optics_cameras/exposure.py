"""Photographic exposure: exposure value, solving shutter / aperture, reciprocity (equivalent exposures), ISO 2720
light-meter equations, f-number / entrance pupil / T-stop, ND filters, flash guide number, the camera equation
(image-plane illuminance) and cos^4 natural vignetting."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator

from ._refs import (HECHT_STOPS, ISO1230, ISO2720, ISO5_1, RAY_EXPOSURE, SEKONIC, SMITH_RAD)

_N_MIN, _N_MAX = 0.5, 256.0       # f-number envelope of every f-number input AND every solved f-number
_T_MAX = 86400.0                  # longest exposure (one day), for inputs AND solved shutter times
_ISO_MIN, _ISO_MAX = 1.0, 1e7     # ISO envelope, for inputs AND solved ISO values
_N = dict(min=_N_MIN, max=_N_MAX, range_note="lenses range from about f/0.7 to f/128; pinholes to f/256")
_T = dict(gt=0, max=_T_MAX, range_note="exposure time up to one day")
_ISO = dict(min=_ISO_MIN, max=_ISO_MAX, range_note="ISO speed (arithmetic scale)")


def _check_solved_n(n: float, field: str, fix_high: str, fix_low: str) -> None:
    """Refuse a SOLVED f-number that no camera can set (same f/0.5 .. f/256 envelope as the inputs)."""
    if n > _N_MAX:
        raise RangeError(f"the required f-number f/{n:.4g} is above f/256 (no lens stops down that far)",
                         fix=fix_high, field=field)
    if n < _N_MIN:
        raise RangeError(f"the required f-number f/{n:.4g} is below f/0.5 (no lens is that fast)",
                         fix=fix_low, field=field)


def _check_solved_t(t: float, field: str, fix: str) -> None:
    """Refuse a SOLVED shutter time longer than one day (same envelope as the exposure-time inputs)."""
    if t > _T_MAX:
        raise RangeError(f"the exposure would be {t:.4g} s (more than one day, {_T_MAX:.0f} s)", fix=fix,
                         field=field)


def _check_solved_iso(s: float, field: str, fix_high: str, fix_low: str) -> None:
    """Refuse a SOLVED ISO outside ISO 1 .. 10 000 000 (same envelope as the ISO inputs)."""
    if s > _ISO_MAX:
        raise RangeError(f"the required ISO {s:.4g} is above ISO 10 000 000", fix=fix_high, field=field)
    if s < _ISO_MIN:
        raise RangeError(f"the required ISO {s:.4g} is below ISO 1", fix=fix_low, field=field)


@calculator(
    id="exposure_value",
    title="Exposure value (EV) from f-number and shutter time, and EV at ISO 100",
    description="Exposure value EV = log2(N^2/t) of a camera setting, and EV100: the scene brightness (exposure "
                "value at ISO 100) that the setting exposes correctly at the given ISO. Also the APEX aperture "
                "and time values.",
    inputs=[Input("f_number", "1", "f-number N", **_N), Input("exposure_time", "s", "shutter time t", **_T),
            Input("iso", "1", "ISO speed of the sensor setting", default=100, default_note="ISO 100 (EV100 "
                  "reference)", **_ISO)],
    outputs=[Output("ev", "1", "exposure value of the setting, log2(N^2/t)"),
             Output("ev100", "1", "scene exposure value at ISO 100 that this setting suits: EV - log2(ISO/100)"),
             Output("aperture_value", "1", "APEX aperture value Av = 2 log2 N"),
             Output("time_value", "1", "APEX time value Tv = -log2 t")],
    formula=["EV = log2(N^2 / t) = Av + Tv", "Av = 2 log2(N), Tv = -log2(t)", "EV100 = EV - log2(S/100)"],
    assumptions=["t in seconds, N the marked f-number", "one EV = one stop = a factor 2 of exposure"],
    citations=[RAY_EXPOSURE, ISO2720],
    confidence="high",
    tags=["exposure value", "ev", "ev100", "stops", "shutter speed", "aperture", "apex", "light value"],
    golden=[
        Golden({"f_number": 1, "exposure_time": "1 s"}, {"ev": 0.0, "ev100": 0.0}, abs_tol=1e-12,
               source="definition: EV 0 = f/1 at 1 s (EV = log2(1/1) = 0)", kind="hand"),
        Golden({"f_number": 16, "exposure_time": "8 ms", "iso": 400},
               {"ev": 14.965784, "ev100": 12.965784, "aperture_value": 8.0, "time_value": 6.9657843},
               source="hand: log2(256/0.008) = log2(32000) = 14.965784; EV100 = 14.965784 - log2(4) = 12.965784",
               kind="hand"),
        Golden({"f_number": 2.8, "exposure_time": "16.666667 ms"}, {"ev": 8.8777443}, rel_tol=1e-6,
               source="hand: log2(7.84*60) = log2(470.4) = 8.8777443", kind="hand"),
    ],
)
def exposure_value(f_number, exposure_time, iso):
    ev = math.log2(f_number * f_number / exposure_time)
    return {"ev": ev, "ev100": ev - math.log2(iso / 100.0), "aperture_value": 2.0 * math.log2(f_number),
            "time_value": -math.log2(exposure_time)}


@calculator(
    id="exposure_solve",
    title="Solve shutter time or f-number for a scene EV100 and ISO",
    description="Shutter time for a chosen f-number, or f-number for a chosen shutter time, that correctly "
                "exposes a scene of exposure value EV100 (e.g. 15 = bright sun, sunny-16 rule) at a given ISO.",
    inputs=[Input("ev100", "1", "scene exposure value at ISO 100 (from a meter or a table)", min=-10, max=25),
            Input("iso", "1", "ISO speed", default=100, default_note="ISO 100", **_ISO),
            Input("f_number", "1", "chosen f-number; omit to solve for it", optional=True, **_N),
            Input("exposure_time", "s", "chosen shutter time; omit to solve for it", optional=True, **_T)],
    outputs=[Output("f_number", "1", "f-number"), Output("exposure_time", "s", "shutter time"),
             Output("ev", "1", "exposure value of the setting EV100 + log2(ISO/100)")],
    formula=["EV = EV100 + log2(S/100)", "N^2 / t = 2^EV", "t = N^2 / 2^EV;  N = sqrt(t 2^EV)"],
    assumptions=["correct exposure as defined by the meter calibration (mid-grey)", "no reciprocity failure",
                 "a solved f-number outside f/0.5 .. f/256 or a solved shutter time over one day (86400 s) is "
                 "refused"],
    citations=[RAY_EXPOSURE, ISO2720],
    confidence="high",
    constraints=[Constraint.exactly(1, ["f_number", "exposure_time"])],
    tags=["exposure", "shutter speed", "aperture", "sunny 16", "ev100", "iso", "exposure calculator"],
    golden=[
        Golden({"ev100": 15, "iso": 100, "f_number": 16}, {"exposure_time": 0.0078125, "ev": 15.0},
               source="hand (sunny 16): t = 256/2^15 = 0.0078125 s = 1/128 s", kind="hand"),
        Golden({"ev100": 12, "iso": 400, "exposure_time": "4 ms"}, {"f_number": 8.0954308, "ev": 14.0},
               source="hand: EV = 12 + 2 = 14; N = sqrt(0.004*16384) = sqrt(65.536) = 8.0954308", kind="hand"),
        Golden({"ev100": -10, "f_number": 256}, raises="RangeError",
               source="hand: t = 65536/2^-10 = 6.711e7 s > 86400 s (one day) -> refused", kind="hand"),
        Golden({"ev100": 25, "exposure_time": "1 s"}, raises="RangeError",
               source="hand: N = sqrt(1*2^25) = 5793 > f/256 -> refused", kind="hand"),
    ],
)
def exposure_solve(ev100, iso, f_number, exposure_time):
    ev = ev100 + math.log2(iso / 100.0)
    k = 2.0 ** ev
    if exposure_time is None:
        exposure_time = f_number * f_number / k
        _check_solved_t(exposure_time, "exposure_time", fix="raise the ISO or open the aperture (smaller f_number)")
    else:
        f_number = math.sqrt(exposure_time * k)
        _check_solved_n(f_number, "f_number",
                        fix_high="use a shorter exposure_time or a lower ISO, or add an ND filter "
                                 "(optics_cameras.nd_filter)",
                        fix_low="use a longer exposure_time or a higher ISO")
    return {"f_number": f_number, "exposure_time": exposure_time, "ev": ev}


@calculator(
    id="equivalent_exposure",
    title="Equivalent exposure (reciprocity): trade f-number, shutter time and ISO",
    description="Keep the same image brightness when changing settings: from a reference (N1, t1, ISO1) give two "
                "of the new f-number, shutter time and ISO and get the third (t S / N^2 constant).",
    inputs=[Input("f_number_1", "1", "reference f-number", **_N),
            Input("exposure_time_1", "s", "reference shutter time", **_T),
            Input("iso_1", "1", "reference ISO", **_ISO),
            Input("f_number_2", "1", "new f-number (omit to solve)", optional=True, **_N),
            Input("exposure_time_2", "s", "new shutter time (omit to solve)", optional=True, **_T),
            Input("iso_2", "1", "new ISO (omit to solve)", optional=True, **_ISO)],
    outputs=[Output("f_number_2", "1", "new f-number"), Output("exposure_time_2", "s", "new shutter time"),
             Output("iso_2", "1", "new ISO")],
    formula=["t S / N^2 = constant", "t2 = t1 (N2/N1)^2 (S1/S2)", "S2 = S1 (t1/t2) (N2/N1)^2",
             "N2 = N1 sqrt((t2/t1) (S2/S1))"],
    assumptions=["reciprocity holds (no long-exposure reciprocity failure)", "same scene light",
                 "image brightness only (noise and depth of field change)",
                 "a solved value is refused when no camera can set it: f-number outside f/0.5 .. f/256, shutter "
                 "time over one day (86400 s), ISO outside 1 .. 10 000 000 (the same limits as the inputs)"],
    citations=[RAY_EXPOSURE, HECHT_STOPS],
    confidence="high",
    constraints=[Constraint.exactly(2, ["f_number_2", "exposure_time_2", "iso_2"])],
    tags=["equivalent exposure", "reciprocity", "stops", "iso change", "shutter aperture trade"],
    golden=[
        Golden({"f_number_1": 8, "exposure_time_1": "8 ms", "iso_1": 100, "f_number_2": 4, "iso_2": 100},
               {"exposure_time_2": 0.002},
               source="hand: 2 stops wider: t2 = 0.008*(4/8)^2 = 0.002 s", kind="hand"),
        Golden({"f_number_1": 8, "exposure_time_1": "8 ms", "iso_1": 100, "f_number_2": 8,
                "exposure_time_2": "2 ms"}, {"iso_2": 400.0},
               source="hand: S2 = 100*(0.008/0.002)*(8/8)^2 = 400", kind="hand"),
        Golden({"f_number_1": 8, "exposure_time_1": "8 ms", "iso_1": 100, "exposure_time_2": "33.333333 ms",
                "iso_2": 100}, {"f_number_2": 16.329932}, rel_tol=1e-6,
               source="hand: N2 = 8 sqrt(0.033333333/0.008) = 8*2.0412415 = 16.329932", kind="hand"),
        Golden({"f_number_1": 8, "exposure_time_1": "1 ms", "iso_1": 100, "exposure_time_2": "10 s", "iso_2": 100},
               raises="RangeError",
               source="hand: N2 = 8 sqrt(10/0.001) = 800 > f/256 -> refused (use an ND filter)", kind="hand"),
        Golden({"f_number_1": 1.4, "exposure_time_1": "30 s", "iso_1": 100, "f_number_2": 64, "iso_2": 1},
               raises="RangeError",
               source="hand: t2 = 30*(64/1.4)^2*(100/1) = 6.27e6 s > 86400 s -> refused", kind="hand"),
        Golden({"f_number_1": 2, "exposure_time_1": "1 s", "iso_1": 100000, "f_number_2": 16,
                "exposure_time_2": "1 ms"}, raises="RangeError",
               source="hand: S2 = 1e5*(1/0.001)*(16/2)^2 = 6.4e9 > ISO 1e7 -> refused", kind="hand"),
    ],
)
def equivalent_exposure(f_number_1, exposure_time_1, iso_1, f_number_2, exposure_time_2, iso_2):
    k = exposure_time_1 * iso_1 / (f_number_1 * f_number_1)
    if exposure_time_2 is None:
        exposure_time_2 = k * f_number_2 ** 2 / iso_2
        _check_solved_t(exposure_time_2, "exposure_time_2",
                        fix="use a wider aperture (smaller f_number_2) or a higher iso_2")
    elif iso_2 is None:
        iso_2 = k * f_number_2 ** 2 / exposure_time_2
        _check_solved_iso(iso_2, "iso_2",
                          fix_high="use a longer exposure_time_2 or a wider aperture (smaller f_number_2)",
                          fix_low="use a shorter exposure_time_2 or a smaller aperture (larger f_number_2), or add "
                                  "an ND filter (optics_cameras.nd_filter)")
    else:
        f_number_2 = math.sqrt(exposure_time_2 * iso_2 / k)
        _check_solved_n(f_number_2, "f_number_2",
                        fix_high="use a shorter exposure_time_2 or a lower iso_2, or add an ND filter "
                                 "(optics_cameras.nd_filter) to absorb the extra light",
                        fix_low="use a longer exposure_time_2 or a higher iso_2")
    return {"f_number_2": f_number_2, "exposure_time_2": exposure_time_2, "iso_2": iso_2}


@calculator(
    id="light_meter_exposure",
    title="Light-meter exposure (ISO 2720): EV100 and shutter time from luminance or illuminance",
    description="Exposure from a reflected-light reading (scene luminance in cd/m^2, constant K) or an "
                "incident-light reading (illuminance in lux, constant C), per the ISO 2720 meter equations: "
                "EV100 and the shutter time at a chosen f-number and ISO.",
    inputs=[Input("luminance", "cd/m^2", "scene luminance (reflected reading); omit when giving illuminance",
                  optional=True, gt=0, max=1e10),
            Input("illuminance", "lx", "illuminance on the subject (incident reading); omit when giving "
                  "luminance", optional=True, gt=0, max=1e7),
            Input("f_number", "1", "chosen f-number", **_N),
            Input("iso", "1", "ISO speed", default=100, default_note="ISO 100", **_ISO),
            Input("k_constant", "1", "reflected-light calibration constant K (in cd*s/m^2)", default=12.5,
                  default_note="12.5 (Sekonic; inside the ISO 2720 range 10.6-13.4)", min=5, max=30,
                  soft_min=10.6, soft_max=13.4,
                  soft_note="outside the ISO 2720:1974 recommended range 10.6-13.4 (some makers use 14)"),
            Input("c_constant", "1", "incident-light calibration constant C (in lx*s)", default=250.0,
                  default_note="250 = Sekonic flat (Lumidisc) receptor; 340 for a hemispherical Lumisphere",
                  min=100, max=1000)],
    outputs=[Output("ev100", "1", "exposure value at ISO 100"),
             Output("ev", "1", "exposure value at the given ISO"),
             Output("exposure_time", "s", "shutter time at the chosen f-number and ISO")],
    formula=["reflected: N^2 / t = L S / K  ->  EV100 = log2(L * 100 / K)",
             "incident: N^2 / t = E S / C  ->  EV100 = log2(E * 100 / C)",
             "EV = EV100 + log2(S/100);  t = N^2 / 2^EV"],
    assumptions=["reflected metering assumes an average (mid-grey) scene", "S = ISO arithmetic speed",
                 "constants as given (meters differ by maker: K 12.5 or 14 are common)",
                 "a solved shutter time over one day (86400 s) is refused (raise the ISO or open the aperture)"],
    citations=[ISO2720, SEKONIC],
    confidence="medium",
    accuracy="K and C differ by meter maker (about 1/6 EV between K = 12.5 and 14)",
    constraints=[Constraint.exactly(1, ["luminance", "illuminance"])],
    tags=["light meter", "exposure meter", "luminance", "lux to ev", "illuminance", "incident light",
          "reflected light", "iso 2720", "k constant", "cd/m2 to ev"],
    golden=[
        Golden({"luminance": "4096 cd/m^2", "f_number": 16}, {"ev100": 15.0, "exposure_time": 0.0078125},
               source="hand: EV100 = log2(4096*100/12.5) = log2(32768) = 15; t = 256/32768 = 0.0078125 s",
               kind="hand"),
        Golden({"illuminance": "2560 lx", "f_number": 4}, {"ev100": 10.0, "exposure_time": 0.015625},
               source="hand: EV100 = log2(2560*100/250) = log2(1024) = 10; t = 16/1024 = 0.015625 s", kind="hand"),
        Golden({"illuminance": "2560 lx", "f_number": 4, "iso": 400}, {"ev": 12.0, "exposure_time": 0.00390625},
               source="hand: EV = 10 + 2 = 12; t = 16/4096 = 0.00390625 s", kind="hand"),
        Golden({"luminance": "0.0001 cd/m^2", "f_number": 22, "iso": 1}, raises="RangeError",
               source="hand: EV100 = log2(0.0001*100/12.5) = -10.288; EV = -10.288 - log2(100) = -16.932; "
                      "t = 484/2^-16.932 = 6.05e7 s (about 700 days) > 86400 s -> refused", kind="hand"),
        Golden({"illuminance": "0.001 lx", "f_number": 16, "iso": 100}, raises="RangeError",
               source="hand: EV100 = log2(0.001*100/250) = -11.288; t = 256*2^11.288 = 6.4e5 s > 86400 s -> refused",
               kind="hand"),
    ],
)
def light_meter_exposure(luminance, illuminance, f_number, iso, k_constant, c_constant):
    ev100 = math.log2(luminance * 100.0 / k_constant) if luminance is not None else \
        math.log2(illuminance * 100.0 / c_constant)
    ev = ev100 + math.log2(iso / 100.0)
    t = f_number * f_number / 2.0 ** ev
    _check_solved_t(t, "exposure_time", fix="raise the ISO or open the aperture (smaller f_number), or stack "
                                            "several shorter exposures")
    return {"ev100": ev100, "ev": ev, "exposure_time": t}


@calculator(
    id="f_number_aperture",
    title="f-number, entrance pupil diameter, image-space NA, T-stop and stops from f/1",
    description="Relation between focal length, entrance-pupil (aperture) diameter and f-number N = f/D, with "
                "the image-space numerical aperture 1/(2N), the T-stop for a lens transmittance, and the APEX "
                "aperture value (stops from f/1).",
    inputs=[Input("focal_length", "mm", "focal length", gt=0, max=100000),
            Input("aperture_diameter", "mm", "entrance pupil diameter; omit to compute it", optional=True, gt=0),
            Input("f_number", "1", "f-number; omit to compute it", optional=True, **_N),
            Input("transmittance", "1", "lens transmittance (for the T-stop)", default=1.0,
                  default_note="1.0 = ideal lossless lens (T-stop = f-number)", gt=0, max=1)],
    outputs=[Output("f_number", "1", "f-number N = f/D"),
             Output("aperture_diameter", "mm", "entrance pupil diameter D = f/N"),
             Output("numerical_aperture", "1", "image-space NA = 1/(2N) (object at infinity)"),
             Output("t_stop", "1", "T-stop N / sqrt(T)"),
             Output("aperture_value", "1", "stops from f/1, Av = 2 log2 N")],
    formula=["N = f / D", "NA = 1/(2N) (Abbe sine condition, infinite conjugate)", "T = N / sqrt(tau)",
             "Av = 2 log2(N)"],
    assumptions=["object at infinity", "D is the ENTRANCE PUPIL diameter (not the front glass diameter)",
                 "aplanatic lens for the NA relation",
                 "a solved f-number outside f/0.5 .. f/256 (the f-number input limits) is refused: below f/0.5 the "
                 "NA 1/(2N) would exceed 1, impossible in air"],
    citations=[HECHT_STOPS, SMITH_RAD],
    confidence="high",
    constraints=[Constraint.exactly(1, ["aperture_diameter", "f_number"])],
    tags=["f-number", "f stop", "aperture", "entrance pupil", "numerical aperture", "t-stop", "relative aperture",
          "lens speed"],
    golden=[
        Golden({"focal_length": "50 mm", "aperture_diameter": "25 mm"},
               {"f_number": 2.0, "numerical_aperture": 0.25, "aperture_value": 2.0, "t_stop": 2.0},
               source="hand: N = 50/25 = 2; NA = 1/4; Av = 2 log2 2 = 2", kind="hand"),
        Golden({"focal_length": "100 mm", "f_number": 2.8},
               {"aperture_diameter": 35.714286, "numerical_aperture": 0.17857143, "aperture_value": 2.9708537},
               source="hand: D = 100/2.8 = 35.714286 mm; NA = 1/5.6 = 0.17857143; 2 log2 2.8 = 2.9708537",
               kind="hand"),
        Golden({"focal_length": "50 mm", "f_number": 2, "transmittance": 0.8}, {"t_stop": 2.2360680},
               source="hand: 2/sqrt(0.8) = 2.2360680", kind="hand"),
        Golden({"focal_length": "50 mm", "aperture_diameter": "200 mm"}, raises="RangeError",
               source="hand: N = 50/200 = 0.25 < f/0.5 (NA = 2 > 1, impossible) -> refused", kind="hand"),
        Golden({"focal_length": "1000 mm", "aperture_diameter": "2 mm"}, raises="RangeError",
               source="hand: N = 1000/2 = 500 > f/256 -> refused", kind="hand"),
    ],
)
def f_number_aperture(focal_length, aperture_diameter, f_number, transmittance):
    if f_number is None:
        f_number = focal_length / aperture_diameter
        _check_solved_n(f_number, "f_number",
                        fix_high="check that focal_length and aperture_diameter are in the right units (both "
                                 "lengths); f-numbers above f/256 are outside this calculator's range",
                        fix_low="the entrance pupil cannot exceed twice the focal length (NA would be > 1): use the "
                                "entrance-pupil diameter, not the front-element or filter-thread size, and check "
                                "the units")
    else:
        aperture_diameter = focal_length / f_number
    return {"f_number": f_number, "aperture_diameter": aperture_diameter, "numerical_aperture": 0.5 / f_number,
            "t_stop": f_number / math.sqrt(transmittance), "aperture_value": 2.0 * math.log2(f_number)}


@calculator(
    id="nd_filter",
    title="Neutral density (ND) filter: optical density, transmittance, stops, filter factor",
    description="Convert between an ND filter's optical density (ND 0.9, ND 3.0), transmittance, light "
                "reduction in stops (ND8 = 3 stops, '10-stop') and filter factor (ND8, ND1000). Give exactly one.",
    inputs=[Input("optical_density", "1", "optical density D (e.g. 0.9, 3.0)", optional=True, min=0, max=12),
            Input("transmittance", "1", "transmittance T (fraction, or '%')", optional=True, gt=0, max=1),
            Input("stops", "1", "light reduction in stops", optional=True, min=0, max=40),
            Input("filter_factor", "1", "filter factor (exposure multiplier, e.g. 8 for ND8)", optional=True,
                  min=1, max=1e12)],
    outputs=[Output("optical_density", "1", "optical density D = -log10 T"),
             Output("transmittance", "1", "transmittance T"),
             Output("stops", "1", "stops = log2(1/T)"),
             Output("filter_factor", "1", "filter factor = 1/T (multiply the exposure time by this)")],
    formula=[("D = -log10(T)", ISO5_1), "factor = 1/T", "stops = log2(factor) = D / log10(2)"],
    assumptions=["spectrally neutral filter", "reflections of stacked filters ignored"],
    citations=[ISO5_1, RAY_EXPOSURE],
    confidence="high",
    constraints=[Constraint.exactly(1, ["optical_density", "transmittance", "stops", "filter_factor"])],
    tags=["nd filter", "neutral density", "optical density", "nd8", "nd1000", "10 stop", "filter factor",
          "transmittance", "long exposure"],
    golden=[
        Golden({"filter_factor": 8}, {"stops": 3.0, "transmittance": 0.125, "optical_density": 0.90308999},
               source="hand: ND8: log2 8 = 3 stops; T = 1/8 = 0.125; D = log10 8 = 0.90308999", kind="hand"),
        Golden({"optical_density": 3.0}, {"transmittance": 0.001, "filter_factor": 1000.0, "stops": 9.9657843},
               source="hand: T = 10^-3; factor 1000; log2(1000) = 9.9657843 stops", kind="hand"),
        Golden({"transmittance": "50 %"}, {"stops": 1.0, "filter_factor": 2.0},
               source="hand: T = 0.5 -> 1 stop, factor 2", kind="hand"),
    ],
)
def nd_filter(optical_density, transmittance, stops, filter_factor):
    if optical_density is not None:
        t = 10.0 ** (-optical_density)
    elif transmittance is not None:
        t = transmittance
    elif stops is not None:
        t = 2.0 ** (-stops)
    else:
        t = 1.0 / filter_factor
    return {"optical_density": -math.log10(t), "transmittance": t, "stops": -math.log2(t), "filter_factor": 1.0 / t}


@calculator(
    id="flash_guide_number",
    title="Flash guide number: subject distance or f-number, with ISO scaling",
    description="Guide number GN = distance x f-number (at ISO 100): the flash-to-subject distance for an "
                "f-number, or the f-number for a distance, with GN scaled by sqrt(ISO/100).",
    inputs=[Input("guide_number", "m", "guide number at ISO 100 in metres (GN 36 = 36 m at f/1)", gt=0, max=1000),
            Input("iso", "1", "ISO speed used", default=100, default_note="ISO 100 (the rating speed)", **_ISO),
            Input("f_number", "1", "f-number; omit to solve for it", optional=True, **_N),
            Input("distance", "m", "flash-to-subject distance; omit to solve for it", optional=True, gt=0)],
    outputs=[Output("distance", "m", "flash-to-subject distance"), Output("f_number", "1", "f-number"),
             Output("guide_number_at_iso", "m", "guide number at the used ISO")],
    formula=[("GN = d * N (at the rated speed)", ISO1230), "GN_S = GN_100 sqrt(S/100) (inverse-square law)",
             "d = GN_S / N;  N = GN_S / d"],
    assumptions=["bare flash, inverse-square fall-off (no bounce)", "full power, same zoom/beam setting as the "
                 "rating", "ambient light negligible",
                 "a solved f-number outside f/0.5 .. f/256 (the f-number input limits) is refused"],
    citations=[ISO1230, SMITH_RAD],
    confidence="medium",
    constraints=[Constraint.exactly(1, ["f_number", "distance"])],
    tags=["flash", "guide number", "speedlight", "strobe", "flash distance", "flash exposure"],
    golden=[
        Golden({"guide_number": "36 m", "f_number": 4}, {"distance": 9.0, "guide_number_at_iso": 36.0},
               source="hand: d = 36/4 = 9 m", kind="hand"),
        Golden({"guide_number": "36 m", "iso": 400, "distance": "9 m"}, {"f_number": 8.0, "guide_number_at_iso": 72.0},
               source="hand: GN = 36*sqrt(4) = 72 m; N = 72/9 = 8", kind="hand"),
        Golden({"guide_number": "60 m", "iso": 6400, "distance": "0.5 m"}, raises="RangeError",
               source="hand: GN = 60*sqrt(64) = 480 m; N = 480/0.5 = 960 > f/256 -> refused (lower the flash power)",
               kind="hand"),
        Golden({"guide_number": "10 m", "distance": "100 m"}, raises="RangeError",
               source="hand: N = 10/100 = 0.1 < f/0.5 -> refused (flash too weak for that distance)", kind="hand"),
    ],
)
def flash_guide_number(guide_number, iso, f_number, distance):
    gn = guide_number * math.sqrt(iso / 100.0)
    if distance is None:
        distance = gn / f_number
    else:
        f_number = gn / distance
        _check_solved_n(f_number, "f_number",
                        fix_high="the flash is too strong for this distance: lower the flash power (or the ISO), "
                                 "move the flash farther away, or put an ND filter on the lens",
                        fix_low="the flash is too weak for this distance: move the flash closer, raise the ISO, "
                                "or use a more powerful flash (higher guide number)")
    return {"distance": distance, "f_number": f_number, "guide_number_at_iso": gn}


@calculator(
    id="camera_image_illuminance",
    title="Camera equation: sensor-plane illuminance and exposure from scene luminance",
    description="Illuminance on the sensor from the scene luminance, f-number, lens transmittance, "
                "magnification and field angle (cos^4 fall-off): E = pi L T cos^4(theta) / (4 N^2 (1 + m)^2), "
                "and the photometric exposure H = E t.",
    inputs=[Input("scene_luminance", "cd/m^2", "luminance of the scene element", min=0, max=1e10),
            Input("f_number", "1", "f-number", **_N),
            Input("exposure_time", "s", "exposure time", **_T),
            Input("lens_transmittance", "1", "lens transmittance", default=1.0,
                  default_note="1.0 = ideal lossless lens", gt=0, max=1),
            Input("magnification", "1", "image magnification (0 = distant scene)", default=0.0,
                  default_note="0 = scene at infinity", min=0, max=100),
            Input("field_angle", "deg", "angle of the scene point off the optical axis", default="0 deg",
                  default_note="0 = on axis", min=0, lt=90)],
    outputs=[Output("image_illuminance", "lx", "illuminance on the sensor"),
             Output("photometric_exposure", "lx*s", "exposure H = E t"),
             Output("working_f_number", "1", "working f-number N (1 + m)")],
    formula=["E = pi L T cos^4(theta) / (4 N^2 (1 + m)^2)", "H = E t"],
    assumptions=["Lambertian scene element, lens free of vignetting except cos^4", "pupil magnification 1",
                 "paraxial f-number relation (slower than about f/1)"],
    citations=[SMITH_RAD, HECHT_STOPS],
    confidence="high",
    tags=["camera equation", "image illuminance", "sensor illuminance", "exposure", "luminance", "lux on sensor",
          "photometric exposure"],
    golden=[
        Golden({"scene_luminance": "1000 cd/m^2", "f_number": 4, "exposure_time": "10 ms"},
               {"image_illuminance": 49.087385, "photometric_exposure": 0.49087385},
               source="hand: E = pi*1000/(4*16) = 49.087385 lx; H = 0.49087385 lx*s", kind="hand"),
        Golden({"scene_luminance": "4000 cd/m^2", "f_number": 2.8, "exposure_time": "10 ms",
                "lens_transmittance": 0.9, "field_angle": "20 deg"},
               {"image_illuminance": 281.20276},
               source="hand: cos^4(20 deg) = 0.77972824; E = pi*4000*0.9*0.77972824/(4*7.84) = 281.20276 lx",
               kind="hand"),
        Golden({"scene_luminance": "1000 cd/m^2", "f_number": 4, "exposure_time": "10 ms", "magnification": 1},
               {"image_illuminance": 12.271846, "working_f_number": 8.0},
               source="hand (1:1 macro): E = pi*1000/(4*16*4) = 12.271846 lx", kind="hand"),
    ],
)
def camera_image_illuminance(scene_luminance, f_number, exposure_time, lens_transmittance, magnification,
                             field_angle):
    c4 = math.cos(math.radians(field_angle)) ** 4
    e = math.pi * scene_luminance * lens_transmittance * c4 / (4.0 * f_number ** 2 * (1.0 + magnification) ** 2)
    return {"image_illuminance": e, "photometric_exposure": e * exposure_time,
            "working_f_number": f_number * (1.0 + magnification)}


@calculator(
    id="natural_vignetting_cos4",
    title="Natural vignetting (cos^4 law): relative illumination and fall-off in stops",
    description="Relative illumination at a field angle from the cos^4 law of an ideal lens, and the light "
                "fall-off in stops; give the field angle, or the image height (e.g. the sensor half-diagonal) "
                "and the focal length.",
    inputs=[Input("field_angle", "deg", "field angle off axis; omit when giving image_height and focal_length",
                  optional=True, min=0, lt=90),
            Input("image_height", "mm", "distance of the image point from the image centre", optional=True,
                  min=0),
            Input("focal_length", "mm", "focal length (with image_height)", optional=True, gt=0)],
    outputs=[Output("relative_illumination", "1", "illumination relative to the image centre, cos^4(theta)"),
             Output("falloff_stops", "1", "light fall-off in stops, -log2(cos^4 theta)"),
             Output("field_angle", "deg", "field angle used")],
    formula=["theta = atan(h / f)", "E(theta)/E(0) = cos^4(theta)", "stops = -log2(cos^4 theta)"],
    assumptions=["ideal thin lens without pupil aberration or mechanical vignetting (real wide-angle / "
                 "retrofocus lenses often do better, cheap lenses worse)", "Lambertian, uniform scene"],
    citations=[SMITH_RAD],
    confidence="high",
    constraints=[Constraint("give field_angle, or image_height and focal_length",
                            lambda v: (v["field_angle"] is not None and v["image_height"] is None
                                       and v["focal_length"] is None)
                            or (v["field_angle"] is None and v["image_height"] is not None
                                and v["focal_length"] is not None),
                            fix="pass field_angle alone, or image_height with focal_length")],
    tags=["vignetting", "cos4", "cosine fourth", "light falloff", "relative illumination", "corner shading",
          "lens shading"],
    golden=[
        Golden({"field_angle": "30 deg"}, {"relative_illumination": 0.5625, "falloff_stops": 0.83007500},
               source="hand: cos^4 30 = 0.75^2 = 0.5625; -log2(0.5625) = 0.83007500 stops", kind="hand"),
        Golden({"image_height": "21.633308 mm", "focal_length": "24 mm"},
               {"field_angle": 42.031114, "relative_illumination": 0.30439952, "falloff_stops": 1.7159620},
               source="hand (full-frame corner, 24 mm; half-diagonal sqrt(468) = 21.633308 mm): atan(21.633308/24) "
                      "= 42.031114 deg; (h/f)^2 = 468/576 = 0.8125; cos^4 = 1/(1 + 0.8125)^2 = 1/3.28515625 = "
                      "0.30439952; -log2(0.30439952) = 1.7159620 stops", kind="hand"),
    ],
)
def natural_vignetting_cos4(field_angle, image_height, focal_length):
    th = math.radians(field_angle) if field_angle is not None else math.atan(image_height / focal_length)
    c4 = math.cos(th) ** 4
    return {"relative_illumination": c4, "falloff_stops": -math.log2(c4), "field_angle": math.degrees(th)}
