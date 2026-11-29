"""Pixels on target: pixel density at a distance, IEC 62676-4:2014 DORI categories, Johnson-criteria ranges."""
from __future__ import annotations

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, get_table

from ._refs import AXIS_DORI, AXIS_THERMAL, HECHT_THIN, IEC62676, JOHNSON1958

_DORI = ("detection", "observation", "recognition", "identification")
_JOHNSON = ("detection", "orientation", "recognition", "identification")

# Johnson (1958) counts cycles across the target's CRITICAL (minimum) dimension; one wording for both calculators.
_CRITICAL_SIZE = ("target critical (minimum) dimension, the size Johnson's criteria count cycles across: person "
                  "0.75 m, vehicle 2.3 m (Axis thermal-camera white paper); NOT a person's 1.8 m height, which "
                  "inflates the cycle count 2.4x and can report a higher Johnson level")

_OPTICS = [Input("focal_length", "mm", "lens focal length", gt=0, max=10000),
           Input("pixel_pitch", "um", "pixel pitch of the image as analysed (multiply by any binning factor)",
                 gt=0, max=100)]


def _density_px_per_m(focal_length, pixel_pitch, distance_m):
    d_mm = distance_m * 1000.0
    if d_mm <= focal_length:
        raise RangeError("the distance must exceed the focal length", fix="check the distance unit (m)")
    return 1000.0 * focal_length / (pixel_pitch / 1000.0 * (d_mm - focal_length))


def _max_distance_m(focal_length, pixel_pitch, density_px_per_m):
    rho_mm = density_px_per_m / 1000.0
    return (focal_length + focal_length / (rho_mm * pixel_pitch / 1000.0)) / 1000.0


def _highest(levels, table, column, value):
    t = get_table(table)
    best = "below " + levels[0]
    for lv in levels:
        if value >= t.value(column, {"task": lv}):
            best = lv
    return best


@calculator(
    id="pixels_on_target",
    title="Pixels on target: pixel density (px/m), DORI level and Johnson level at a distance",
    description="Pixel density on a target at a distance (pixels per metre), the number of pixels and cycles "
                "across a target of given size, and the highest IEC 62676-4:2014 DORI category "
                "(detection / observation / recognition / identification) and Johnson-criteria level reached.",
    inputs=_OPTICS + [Input("distance", "m", "distance to the target", gt=0),
                      Input("target_size", "m", _CRITICAL_SIZE + "; for pixels across a face use 0.16 m (the "
                            "IEC 62676-4 face width)", gt=0)],
    outputs=[Output("pixel_density", "1/m", "pixels per metre at the target"),
             Output("pixels_on_target", "1", "pixels across the target size"),
             Output("cycles_on_target", "1", "cycles (line pairs) across the target = pixels / 2"),
             Output("dori_level", "text", "highest IEC 62676-4:2014 category met (by px/m)"),
             Output("johnson_level", "text", "highest Johnson-criteria level met (by cycles across target_size, "
                    "valid only when target_size is the critical dimension)")],
    formula=[("rho = f / (p (D - f)) (thin lens)", HECHT_THIN), "pixels = rho * target_size",
             "cycles = pixels / 2 (Nyquist)",
             ("DORI thresholds 25 / 62.5 / 125 / 250 px/m", IEC62676),
             ("Johnson thresholds 1.0 / 1.4 / 4.0 / 6.4 cycles", JOHNSON1958)],
    assumptions=["target perpendicular to the line of sight, near the image centre",
                 "pixel density counts sampling only: lens blur, focus, compression, noise and lighting reduce "
                 "what is really resolved", "one cycle needs at least two pixels",
                 "johnson_level assumes target_size is the target's critical (minimum) dimension (person 0.75 m, "
                 "vehicle 2.3 m), as in optics_cameras.johnson_criteria_range; dori_level uses px/m only and does "
                 "not depend on target_size"],
    citations=[HECHT_THIN, IEC62676, AXIS_DORI, JOHNSON1958, AXIS_THERMAL],
    confidence="medium",
    accuracy="threshold tables are MEDIUM confidence; the pixel density itself is exact geometry",
    tags=["pixel density", "pixels per meter", "dori", "iec 62676", "cctv", "surveillance", "security camera",
          "identification", "recognition", "detection", "johnson criteria", "pixels on target", "face"],
    golden=[
        Golden({"focal_length": "8 mm", "pixel_pitch": "2.9 um", "distance": "20 m", "target_size": "0.75 m"},
               {"pixel_density": 137.98623, "pixels_on_target": 103.48967, "cycles_on_target": 51.744836,
                "dori_level": "recognition", "johnson_level": "identification"},
               source="hand (person, critical dimension 0.75 m): rho = 8/(0.0029*19992) = 0.13798623 px/mm = "
                      "137.98623 px/m (>= 125, < 250 -> recognition); 0.75*137.98623 = 103.48967 px -> 51.744836 "
                      "cycles (>= 6.4)", kind="hand"),
        Golden({"focal_length": "4 mm", "pixel_pitch": "2 um", "distance": "100 m", "target_size": "0.5 m"},
               {"pixel_density": 20.00080, "cycles_on_target": 5.0002, "dori_level": "below detection",
                "johnson_level": "recognition"},
               source="hand: rho = 4/(0.002*99996) = 0.0200008 px/mm = 20.0008 px/m (< 25); 0.5*20.0008/2 = "
                      "5.0002 cycles (>= 4.0, < 6.4)", kind="hand"),
        Golden({"focal_length": "4 mm", "pixel_pitch": "2 um", "distance": "200 m", "target_size": "0.75 m"},
               {"pixel_density": 10.00020, "pixels_on_target": 7.500150, "cycles_on_target": 3.7500750,
                "johnson_level": "orientation"},
               source="hand (person, critical dimension 0.75 m): rho = 4/(0.002*199996) = 0.0100002 px/mm = "
                      "10.0002 px/m; 0.75*10.0002 = 7.50015 px -> 3.750075 cycles (>= 1.4, < 4.0 -> orientation; "
                      "the 1.8 m height would wrongly give 9.0 cycles, identification)", kind="hand"),
    ],
)
def pixels_on_target(focal_length, pixel_pitch, distance, target_size):
    rho = _density_px_per_m(focal_length, pixel_pitch, distance)
    px = rho * target_size
    return {"pixel_density": rho, "pixels_on_target": px, "cycles_on_target": px / 2.0,
            "dori_level": _highest(_DORI, "optics_cameras.iec62676_dori", "pixel_density", rho),
            "johnson_level": _highest(_JOHNSON, "optics_cameras.johnson_criteria", "cycles", px / 2.0)}


@calculator(
    id="cctv_dori_distance",
    title="Maximum distance for a DORI task (IEC 62676-4) or a pixel density",
    description="Farthest distance at which a camera still delivers the pixel density needed for an IEC "
                "62676-4:2014 observation category (detection 25, observation 62.5, recognition 125, "
                "identification 250 px/m), or for any required pixel density.",
    inputs=_OPTICS + [
        Input("task", description="DORI category (row of optics_cameras.iec62676_dori); omit when giving "
              "pixel_density", table="optics_cameras.iec62676_dori", optional=True),
        Input("pixel_density", "1/m", "required pixels per metre at the target (write e.g. '250 1/m'); omit "
              "when giving task", optional=True, gt=0, max=1e7)],
    outputs=[Output("max_distance", "m", "maximum distance meeting the density"),
             Output("pixel_density_used", "1/m", "pixel density requirement used")],
    formula=["rho = f / (p (D - f))  ->  D_max = f + f / (rho p)"],
    assumptions=["horizontal pixel density at the target plane", "thin lens focused at the target",
                 "sampling only (good focus, lighting and low compression are still needed)"],
    citations=[HECHT_THIN, IEC62676, AXIS_DORI],
    confidence="medium",
    constraints=[Constraint.exactly(1, ["task", "pixel_density"])],
    tags=["dori", "cctv", "max distance", "identification distance", "recognition distance", "iec 62676",
          "surveillance camera range", "pixels per meter"],
    golden=[
        Golden({"focal_length": "8 mm", "pixel_pitch": "2.9 um", "task": "identification"},
               {"max_distance": 11.042483, "pixel_density_used": 250.0},
               source="hand: D = 8 + 8/(0.25 px/mm*0.0029 mm) = 8 + 11034.483 = 11042.483 mm", kind="hand"),
        Golden({"focal_length": "12 mm", "pixel_pitch": "2 um", "pixel_density": "25 1/m"},
               {"max_distance": 240.012},
               source="hand: D = 12 + 12/(0.025*0.002) = 12 + 240000 = 240012 mm", kind="hand"),
    ],
)
def cctv_dori_distance(focal_length, pixel_pitch, task, pixel_density):
    rho = pixel_density if pixel_density is not None else \
        get_table("optics_cameras.iec62676_dori").value("pixel_density", {"task": task})
    return {"max_distance": _max_distance_m(focal_length, pixel_pitch, rho), "pixel_density_used": rho}


@calculator(
    id="johnson_criteria_range",
    title="Johnson criteria range: max distance to detect / recognise / identify a target",
    description="Maximum range at which a target of given critical dimension spans the Johnson (1958) number of "
                "cycles for detection (1.0), orientation (1.4), recognition (4.0) or identification (6.4), at "
                "2 pixels per cycle. Works for visible and thermal cameras.",
    inputs=_OPTICS + [
        Input("task", description="discrimination task (row of optics_cameras.johnson_criteria)",
              table="optics_cameras.johnson_criteria"),
        Input("target_size", "m", _CRITICAL_SIZE, gt=0)],
    outputs=[Output("max_range", "m", "maximum range for the task (50 % probability, sampling-limited)"),
             Output("cycles_required", "1", "cycles across the target required"),
             Output("pixels_required", "1", "pixels across the target required (2 per cycle)")],
    formula=["pixels = 2 N_cycles", "rho = pixels / target_size", "R = f + f / (rho p)"],
    assumptions=["sampling-limited (2 pixels per cycle); real optics, atmosphere, contrast and noise shorten "
                 "the range", "50 % probability of a trained observer", "target perpendicular to the line of "
                 "sight"],
    citations=[JOHNSON1958, HECHT_THIN, AXIS_THERMAL],
    confidence="medium",
    tags=["johnson criteria", "detection range", "recognition range", "identification range", "thermal camera",
          "target acquisition", "dri", "night vision"],
    golden=[
        Golden({"focal_length": "50 mm", "pixel_pitch": "12 um", "task": "recognition", "target_size": "2.3 m"},
               {"max_range": 1197.9667, "cycles_required": 4.0, "pixels_required": 8.0},
               source="hand: rho = 8/2.3 = 3.4782609 px/m; R = 50 + 50/(0.0034782609*0.012) mm = 50 + 1197916.7 = "
                      "1197966.7 mm", kind="hand"),
        Golden({"focal_length": "25 mm", "pixel_pitch": "17 um", "task": "detection", "target_size": "1.8 m"},
               {"max_range": 1323.5544, "pixels_required": 2.0},
               source="hand: rho = 2/1.8 = 1.1111111 px/m; R = 25 + 25/(0.0011111111*0.017) = 25 + 1323529.4 = "
                      "1323554.4 mm", kind="hand"),
    ],
)
def johnson_criteria_range(focal_length, pixel_pitch, task, target_size):
    n = get_table("optics_cameras.johnson_criteria").value("cycles", {"task": task})
    rho = 2.0 * n / target_size
    return {"max_range": _max_distance_m(focal_length, pixel_pitch, rho), "cycles_required": n,
            "pixels_required": 2.0 * n}
