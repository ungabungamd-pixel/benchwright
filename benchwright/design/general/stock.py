"""Standard building-block stock (data/stock.json): fasteners, small hardware and stock material whose sizes a
standard sets, so a design can name the size and assume the item. Every other part is bought live (live.py).

Also the helpers every part record uses, bought live or from stock: a spec value, the price, the order cost, and the
filaments for printed parts (data/materials.json, with the price of the filament bought for this run when there is
one).
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


@lru_cache(maxsize=1)
def _parts() -> tuple:
    d = json.loads((DATA / "stock.json").read_text(encoding="utf-8"))
    return tuple(dict(x) for x in d.get("parts", []))


def parts() -> list[dict]:
    return list(_parts())


def get(pid: str) -> dict | None:
    return next((p for p in _parts() if p["id"] == pid), None)


def family(*fams: str) -> list[dict]:
    return [p for p in _parts() if p.get("family") in fams]


_TEXT_KEYS = {"measures", "interface", "type", "frame", "sensor", "material", "chemistry", "motor_type", "connector",
              "usb", "profile", "focus", "fov_basis", "resolution", "range", "accuracy", "thread", "head", "standard",
              "method", "regulates", "display_type"}
_NO_PARSE = {"gpio"}                 # "40-pin header" is not a count of free GPIO


def spec(p: dict, key: str, default=None):
    """A spec value. Text kept verbatim ("516 (32 x 16.128 gearing)", "taper 18 x 22") reads as its number for
    numeric keys: the mean for a taper, else the first number; text with no number reads as missing. A list of
    numbers (a listing that names several variants) reads as its smallest."""
    v = (p.get("specs") or {}).get(key)
    if v is None:
        return default
    if isinstance(v, list) and v and all(isinstance(x, (int, float)) for x in v) and key not in _TEXT_KEYS:
        return min(v)
    if isinstance(v, str) and key not in _TEXT_KEYS:
        if key in _NO_PARSE:
            return default
        if v.strip().lower() in ("true", "yes"):
            return True
        if v.strip().lower() in ("false", "no"):
            return False
        nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", v)]
        if not nums:
            return default
        if "taper" in v.lower() and len(nums) >= 2:
            return sum(nums[:2]) / 2
        return nums[0]
    return v


def price(p: dict) -> float | None:
    v = p.get("price_usd")
    return float(v) if isinstance(v, (int, float)) else None


def order_cost(p: dict) -> float | None:
    """What buying it costs: the price times the shop's minimum order, if it has one."""
    v = price(p)
    moq = (p.get("specs") or {}).get("min_order_qty")
    return None if v is None else v * (moq if isinstance(moq, (int, float)) and moq > 1 else 1)


def cheapest(cands: list[dict], key=None) -> dict | None:
    priced = [c for c in cands if price(c) is not None]
    if not priced:
        return None
    return min(priced, key=key or order_cost)


def find(words: str, fam: str | None = None) -> list[dict]:
    """Stock items whose id or name has every word (lowercase)."""
    ws = words.lower().split()
    out = []
    for p in _parts():
        if fam and p.get("family") != fam:
            continue
        hay = (p["id"] + " " + p.get("name", "")).lower()
        if all(w in hay for w in ws):
            out.append(p)
    return out


BOUGHT_FILAMENT: dict = {}           # material -> {"price_per_kg", "source"}: the filament bought for this run


def filaments() -> dict:
    d = json.loads((DATA / "materials.json").read_text(encoding="utf-8"))["filaments"]
    out = {k: dict(v) for k, v in d.items()}
    out.setdefault("pla", {"engcalc": "pla_bambu_basic", "price_per_kg": out["petg"]["price_per_kg"],
                           "source": "PETG price (the same price class)"})
    for mat in ("pla", "petg"):
        st = next((p for p in family("stock") if mat in p["id"] and "filament" in p["id"]), None)
        if st and price(st):
            out[mat] = dict(out[mat], price_per_kg=price(st), source=st.get("price_source"))
        if mat in BOUGHT_FILAMENT:
            out[mat] = dict(out[mat], **BOUGHT_FILAMENT[mat])
    return out
