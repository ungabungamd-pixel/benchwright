"""Plain words for the parts list: what a kind of part does, a spec's name and unit, a requirement as a sentence, a
short product name. Generated from the same data the picker checks (picker/extract.py SPECS, rules/roles.json), so
every spec a listing can state reads the same way everywhere."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from ...picker import extract as X
from ...picker.model import product_name

ROLES = Path(__file__).resolve().parents[2] / "rules" / "roles.json"
UNIT_SUFFIX = re.compile(r"_(mah|mm|g|kg|a|v|ncm|n|w|ua|ma|deg|in|um|px|rpm|mp|lb|nm|db|gb|cfm|l|s|mhz|kgcm|mv_v|"
                         r"l_min|m|pct)$")
NAMES = {"kv": "kV rating", "c_rating": "discharge rating", "cells_max": "cells (max)", "cells_min": "cells (min)",
         "mount_mm": "mount pattern", "uarts": "serial ports", "max_prop_in": "largest propeller",
         "battery_max_mah": "largest battery", "max_takeoff_g": "maximum take-off weight",
         "max_payload_g": "maximum payload", "weight_class_g": "weight class", "dims_mm": "size",
         "mass_g": "weight", "pack_qty": "pack of", "i2c_addr": "I2C address", "supply_v_min": "lowest supply",
         "supply_v_max": "highest supply", "current_a_cont": "continuous current", "rated_output_mv_v": "sensitivity",
         "stall_torque_ncm": "stall torque", "holding_torque_ncm": "holding torque", "no_load_rpm": "speed (no load)",
         "flow_l_min": "flow", "head_m": "lift height", "storage_gb": "capacity", "capacity_mah": "capacity",
         "capacity_kg": "capacity", "thread_m": "thread", "bore_mm": "bore", "od_mm": "outside diameter",
         "teeth": "teeth", "count": "LEDs", "measures": "measures", "bus": "connects over", "has": "has",
         "power_plug": "plug", "connector": "connector", "drives": "drives", "regulates": "type",
         "protocol": "protocol", "gnss": "receives", "firmware": "runs", "radio": "radio"}
UNITS = {"mAh": "mAh", "N*cm": "N·cm", "kgf*cm": "kg·cm", "uA": "µA", "um": "µm", "1": ""}


@lru_cache(maxsize=1)
def _roles() -> dict:
    return json.loads(ROLES.read_text(encoding="utf-8"))["roles"]


def role_does(role: str, fallback: str = "") -> str:
    return (_roles().get(role) or {}).get("does") or fallback


def spec_name(key: str) -> str:
    if key in NAMES:
        return NAMES[key]
    return UNIT_SUFFIX.sub("", key).replace("_", " ")


def spec_unit(key: str) -> str:
    u = X.SPECS.get(key, ("",))[0]
    return UNITS.get(u, u)


def value_text(key: str, v) -> str:
    u = spec_unit(key)
    if key == "dims_mm" and isinstance(v, (list, tuple)):
        nums = [f"{x:g}" for x in v if isinstance(x, (int, float))]
        return " x ".join(nums) + " mm"
    if key == "i2c_addr":
        vals = v if isinstance(v, list) else [v]
        return ", ".join(hex(int(x)) for x in vals if isinstance(x, (int, float)))
    if isinstance(v, (list, tuple)):
        parts = [f"{x:g}" if isinstance(x, (int, float)) else str(x).upper() if len(str(x)) <= 5 else str(x)
                 for x in v]
        return ", ".join(parts) + (f" {u}" if u and all(isinstance(x, (int, float)) for x in v) else "")
    if isinstance(v, (int, float)):
        return f"{v:g} {u}".strip()
    return str(v)


def requirement_text(r: dict) -> str:
    """A requirement as a buyer would say it: 'capacity at least 1000 mAh', 'states its size'."""
    key, op, v = r["key"], r["op"], r.get("value")
    name, u = spec_name(key), spec_unit(key)
    num = lambda x: f"{x:g} {u}".strip() if isinstance(x, (int, float)) else str(x)
    if op == "stated":
        return f"states its {name}"
    if op == ">=":
        return f"{name} at least {num(v)}"
    if op == "<=":
        return f"{name} at most {num(v)}"
    if op == "between":
        return f"{name} between {v[0]:g} and {v[1]:g} {u}".strip()
    if op == "==":
        return f"{name} {num(v)}"
    if op in ("has_any", "in"):
        return f"{name} {' or '.join(map(str, v))}"
    if op == "has_all":
        return f"{name} {' and '.join(map(str, v))}"
    if op == "has_none":
        return f"not a {' or '.join(map(str, v))}"
    return f"{name} {op} {v}"


def short_name(title: str, limit: int = 70) -> str:
    t = product_name(title)
    if len(t) <= limit:
        return t
    cut = t[:limit].rsplit(" ", 1)[0].rstrip(" ,-–/|(")
    return cut + "…"


def where(field: str) -> str:
    f = (field or "").split(":")[-1].strip().lower()
    if not f or f == "listing":
        return "worked out from the listing's values"
    if f == "title":
        return "stated in the title"
    if f.startswith("engcalc"):
        return "worked out with engcalc from the listing's values"
    return f"stated in the listing's {f}"
