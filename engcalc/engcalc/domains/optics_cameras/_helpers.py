"""Private helpers shared by the optics_cameras calculators (no calculators in this module)."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Input, fmt_quantity, get_table

SENSOR_TABLE = "optics_cameras.sensor_formats"

# Full-frame 35 mm diagonal sqrt(36^2 + 24^2) mm, the reference for crop factor / 35 mm-equivalent focal length.
FULL_FRAME_DIAGONAL_MM = math.hypot(36.0, 24.0)

# First zero of the Bessel function J1 (3.8317059702...) divided by pi: Airy first dark ring at
# sin(theta) = 1.21967 lambda / D (Hecht writes 1.22).
J1_FIRST_ZERO = 3.8317059702075125
AIRY_K = J1_FIRST_ZERO / math.pi


def sensor_inputs(width_desc: str = "sensor active-area width (long side)",
                  height_desc: str = "sensor active-area height (short side)") -> list[Input]:
    """The three optional sensor inputs: a table format OR explicit width and height."""
    return [
        Input("sensor_format", description="sensor format / camera module (row of optics_cameras.sensor_formats); "
              "omit it when giving sensor_width and sensor_height", table=SENSOR_TABLE, optional=True),
        Input("sensor_width", "mm", width_desc + "; omit when sensor_format is given", optional=True, gt=0,
              max=200, range_note="sensors larger than 200 mm are outside this calculator's scope"),
        Input("sensor_height", "mm", height_desc + "; omit when sensor_format is given", optional=True, gt=0,
              max=200, range_note="sensors larger than 200 mm are outside this calculator's scope"),
    ]


SENSOR_CONSTRAINT = Constraint(
    "give sensor_format, or both sensor_width and sensor_height (not both ways)",
    lambda v: (v.get("sensor_format") is not None and v.get("sensor_width") is None
               and v.get("sensor_height") is None)
    or (v.get("sensor_format") is None and v.get("sensor_width") is not None
        and v.get("sensor_height") is not None),
    fix="pass sensor_format (e.g. 'rpi_hq_camera', 'full_frame_35mm') OR sensor_width and sensor_height in mm")


def resolve_sensor(sensor_format, sensor_width, sensor_height) -> tuple[float, float]:
    """Sensor width and height in mm, from the table row or the explicit inputs."""
    if sensor_format is not None:
        row = get_table(SENSOR_TABLE).lookup({"sensor_format": sensor_format}, None, ["width", "height"])["values"]
        return row["width"]["value"], row["height"]["value"]
    return sensor_width, sensor_height


def length_text(value_m: float) -> str:
    """Human-readable length in metres (5 significant figures)."""
    return fmt_quantity(value_m, "m", 5)


def diffraction_mtf(s: float) -> float:
    """Diffraction-limited incoherent MTF of a circular pupil at normalised frequency s = nu / nu_c (Goodman 3e
    Sec. 6.3): (2/pi)(acos s - s sqrt(1 - s^2)) for 0 <= s <= 1, else 0."""
    if s >= 1.0:
        return 0.0
    if s <= 0.0:
        return 1.0
    return (2.0 / math.pi) * (math.acos(s) - s * math.sqrt(1.0 - s * s))

