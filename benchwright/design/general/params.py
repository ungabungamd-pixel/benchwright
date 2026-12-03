"""Every block's tool arguments: what the planner model fills when it translates a request into tool calls.

Each argument has a unit, bounds and a default. The sizers read their arguments through `Ctx.arg` (select.py): the
planner's value when it gave one that passed the gate, else the default, which the report lists as an assumption
with its reason. So nothing a tool uses is hidden: it is either the request, the planner's stated estimate, a
catalog value, or a listed default.

The gate on a planner argument (`gate`):
  * the name must be one of the block's arguments and the value inside its bounds;
  * "request": the quoted words must be in the request and hold that number with a unit of the same dimension
    (converted); otherwise the value is kept as the planner's "estimate" (still bounds-checked and listed).
"""
from __future__ import annotations

import re

# block -> argument -> (unit, min, max, default, what it is)
PARAMS: dict[str, dict[str, tuple]] = {
    "rotary_axis": {
        "load_kg": ("kg", 0.0, 50.0, 1.0, "mass the axis turns"),
        "platter_mm": ("mm", 30.0, 400.0, None, "diameter of the turning part (default: 1.3 x the object)"),
        "object_mm": ("mm", 5.0, 400.0, 100.0, "largest size of what sits on it"),
        "view_step_deg": ("deg", 0.5, 180.0, 10.0, "angle per positioning step"),
        "rpm": ("rpm", 0.1, 300.0, 3.0, "turning speed"),
        "accel_s": ("s", 0.05, 10.0, 0.5, "time to reach speed"),
        "continuous": ("1", 0, 1, 1, "1 if it turns round and round"),
    },
    "linear_axis": {
        "travel_mm": ("mm", 10.0, 3000.0, 500.0, "stroke"),
        "load_kg": ("kg", 0.0, 50.0, 1.0, "mass the carriage carries"),
        "speed_mps": ("m/s", 0.001, 2.0, 0.05, "travel speed"),
        "accel_mps2": ("m/s^2", 0.01, 10.0, 0.25, "start and stop acceleration"),
        "vertical": ("1", 0, 1, 0, "1 if it lifts against gravity"),
    },
    "wheel_drive": {
        "mass_kg": ("kg", 0.05, 50.0, 1.0, "vehicle mass with battery"),
        "speed_mps": ("m/s", 0.05, 10.0, 0.5, "top speed"),
        "wheel_d_mm": ("mm", 20.0, 300.0, 65.0, "wheel diameter"),
        "slope_deg": ("deg", 0.0, 30.0, 5.0, "steepest slope"),
    },
    "positioner": {
        "arm_mm": ("mm", 5.0, 300.0, 50.0, "lever arm from the servo axis"),
        "load_kg": ("kg", 0.0, 5.0, 0.1, "mass the arm moves"),
        "travel_deg": ("deg", 10.0, 270.0, 90.0, "angle it swings"),
    },
    "sensing": {
        "measures": ("list", None, None, None, "quantities to measure: temperature, humidity, pressure, distance, "
                                               "motion, light, soil_moisture, acceleration, current, line"),
    },
    "weighing": {
        "capacity_kg": ("kg", 0.01, 500.0, 5.0, "heaviest load"),
        "resolution_g": ("g", 0.001, 1000.0, 1.0, "smallest step to read"),
        "platform_mm": ("mm", 40.0, 400.0, 180.0, "pan size"),
    },
    "imaging": {
        "object_mm": ("mm", 5.0, 2000.0, 100.0, "largest size of the subject"),
        "accuracy_mm": ("mm", 0.01, 100.0, 0.5, "smallest detail to resolve"),
    },
    "illumination": {"lux": ("lx", 10.0, 20000.0, None, "light level wanted (informational)")},
    "user_input": {"buttons": ("1", 1, 8, None, "number of buttons")},
    "fluid_pump": {
        "flow_l_min": ("L/min", 0.01, 20.0, 0.1, "flow"),
        "head_m": ("m", 0.0, 10.0, 0.5, "lift"),
    },
    "heater": {
        "hold_temp_c": ("degC", 25.0, 200.0, 60.0, "temperature to hold"),
        "ambient_c": ("degC", -20.0, 40.0, 20.0, "surrounding air"),
        "object_d_mm": ("mm", 10.0, 500.0, 85.0, "diameter of the warmed object"),
        "object_h_mm": ("mm", 5.0, 500.0, 95.0, "height of the warmed object"),
        "emissivity": ("1", 0.05, 1.0, 0.9, "surface emissivity"),
    },
    "elastic_launcher": {
        "draw_length_m": ("m", 0.2, 1.2, 0.75, "fork to pouch at full draw"),
        "stretch": ("1", 1.5, 5.5, 5.0, "band stretch ratio at full draw"),
        "pouch_g": ("g", 0.5, 20.0, 2.5, "pouch mass"),
    },
    "ammo": {"ammo_mm": ("mm", 3.0, 25.0, 9.5, "shot diameter")},
    "structure": {
        "load_kg": ("kg", 0.0, 500.0, None, "load the structure carries"),
        "reach_mm": ("mm", 10.0, 500.0, None, "distance from support to the load"),
        "height_mm": ("mm", 10.0, 250.0, None, "height"),
        "safety_factor": ("1", 1.5, 6.0, None, "safety factor on strength"),
    },
    "power": {
        "runtime_h": ("h", 0.1, 20000.0, 8.0, "battery runtime wanted"),
        "duty": ("1", 0.0, 1.0, None, "share of the time it is busy"),
    },
}

_DIM = {"kg": "mass", "g": "mass", "mm": "length", "m": "length", "deg": "angle", "rpm": "rate", "s": "time",
        "h": "time", "m/s": "speed", "m/s^2": "accel", "degC": "temp", "L/min": "flow", "lx": "light", "1": "count"}


def schema(block: str) -> dict | None:
    p = PARAMS.get(block)
    if not p:
        return None
    names = sorted(p)
    return {"type": "object", "additionalProperties": False, "required": ["args"],
            "properties": {"args": {"type": "array", "maxItems": len(names), "items": {
                "type": "object", "additionalProperties": False, "required": ["name", "value", "source", "words"],
                "properties": {"name": {"type": "string", "enum": names},
                               "value": {"type": ["number", "array"], "items": {"type": "string"}},
                               "source": {"type": "string", "enum": ["request", "estimate"]},
                               "words": {"type": "string"}}}}}}


def describe(block: str) -> str:
    return "; ".join(f"{k} ({u}, {lo:g} to {hi:g}): {what}" if lo is not None else f"{k}: {what}"
                     for k, (u, lo, hi, _, what) in sorted(PARAMS.get(block, {}).items()))


def _in_request(value: float, unit: str, words: str, request: str) -> bool:
    """The number, with a unit of the argument's dimension, is in the quoted words, and the words are in the
    request."""
    from .spec import _quantities
    if not words or words.lower() not in request.lower():
        return False
    dim = _DIM.get(unit)
    base = {"kg": ("kg", 1), "g": ("kg", 0.001), "mm": ("mm", 1), "m": ("mm", 1000), "s": ("s", 1),
            "h": ("s", 3600), "m/s": ("m/s", 1), "degC": ("degC", 1), "L/min": ("L/min", 1)}
    for q in _quantities(words):
        v, u = q[0], q[1]
        if u == "g":                                  # grams are a mass like kilograms: "600 g" states 0.6 kg
            v, u = v / 1000.0, "kg"
        if unit in base and base[unit][0] == u:
            if abs(v - value * base[unit][1]) <= 1e-6 * max(1.0, abs(v)):
                return True
        elif dim == "count" and abs(q[2] - value) < 1e-9:
            return True
    if dim in ("count", "angle", "rate"):
        return any(abs(float(n) - value) < 1e-9 for n in re.findall(r"\d+(?:\.\d+)?", words))
    return False


def gate(block: str, args: list, request: str) -> tuple[dict, list[str]]:
    """Planner arguments -> {name: {"value", "source", "words"}} and notes on what was dropped or relabelled."""
    spec = PARAMS.get(block, {})
    out, notes = {}, []
    for a in args or []:
        if not isinstance(a, dict) or a.get("name") not in spec:
            continue
        name, v = a["name"], a.get("value")
        unit, lo, hi, _, _ = spec[name]
        if unit == "list":
            if isinstance(v, list) and v:
                out[name] = {"value": [str(x).lower().replace(" ", "_") for x in v][:8], "source": "estimate",
                             "words": ""}
            continue
        if not isinstance(v, (int, float)) or not (lo <= v <= hi):
            notes.append(f"{block}: the planner gave {name} = {v!r}, outside {lo:g} to {hi:g} {unit}; dropped")
            continue
        # a number reaches the design only when the request states it: a model's estimate is never used, the
        # sizer's stated default (listed under assumptions in the report) stands instead
        src = a.get("source", "estimate")
        if src != "request" or not _in_request(float(v), unit, str(a.get("words") or ""), request):
            notes.append(f"{block}: the planner proposed {name} = {v:g} {unit}, which the request does not state; "
                         "not used (the design keeps its listed default)")
            continue
        out[name] = {"value": float(v), "source": src, "words": str(a.get("words") or "")[:120]}
    return out, notes
