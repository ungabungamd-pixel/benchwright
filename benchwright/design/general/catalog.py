"""The general parts catalog (data/general_parts.json): every part's real dimensions, mounting holes, mass, price and
the page each value was read from. Plus the filaments for printed parts (data/drone_parts.json)."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


@lru_cache(maxsize=1)
def _parts() -> tuple:
    """general_parts.json plus general_parts_additions.json (parts added and values patched later, each with the
    page it was read from)."""
    p = DATA / "general_parts.json"
    d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"parts": []}
    parts = [dict(x) for x in d.get("parts", [])]
    f = DATA / "found_parts.json"                  # parts a one-time lookup found for a project (shop.py)
    if f.exists():
        ids0 = {x["id"] for x in parts}
        parts += [x for x in json.loads(f.read_text(encoding="utf-8")).get("parts", []) if x.get("id") not in ids0]
    a = DATA / "general_parts_additions.json"
    if a.exists():
        add = json.loads(a.read_text(encoding="utf-8"))
        ids = {x["id"] for x in parts}
        parts += [x for x in add.get("add", []) if x.get("id") not in ids]
        by = {x["id"]: x for x in parts}
        for pt in add.get("patch", []):
            x = by.get(pt.get("id"))
            if x is None:
                continue
            x["specs"] = dict(x.get("specs") or {}, **{k: v for k, v in (pt.get("specs") or {}).items() if v is not None})
            for k in ("mount_holes", "dims_mm", "mass_g", "price_usd", "price_source", "datasheet"):
                if pt.get(k) is not None:
                    x[k] = pt[k]
            x["notes"] = ((x.get("notes") or "") + " | patched: " + str(pt.get("note") or "") + " "
                          + str(pt.get("source") or "")).strip()
    return tuple(parts)


def parts() -> list[dict]:
    return list(_parts())


def get(pid: str) -> dict | None:
    return next((p for p in _parts() if p["id"] == pid), None)


def family(*fams: str) -> list[dict]:
    return [p for p in _parts() if p.get("family") in fams]


_TEXT_KEYS = {"measures", "interface", "type", "frame", "sensor", "material", "chemistry", "motor_type", "connector",
              "usb", "profile", "focus", "fov_basis", "resolution", "range", "accuracy", "thread", "head", "standard"}
_NO_PARSE = {"gpio"}                 # "40-pin header" is not a count of free GPIO


def spec(p: dict, key: str, default=None):
    """A spec value. Text the catalog keeps verbatim ("516 (32 x 16.128 gearing)", "taper 18 x 22") reads as its
    number for numeric keys: the mean for a taper, else the first number; text with no number reads as missing."""
    v = (p.get("specs") or {}).get(key)
    if v is None:
        return default
    if isinstance(v, str) and key not in _TEXT_KEYS:
        if key in _NO_PARSE:
            return default
        if v.strip().lower() in ("true", "yes"):
            return True
        if v.strip().lower() in ("false", "no"):
            return False
        import re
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
    """Parts whose id or name has every word (lowercase)."""
    ws = words.lower().split()
    out = []
    for p in _parts():
        if fam and p.get("family") != fam:
            continue
        hay = (p["id"] + " " + p.get("name", "")).lower()
        if all(w in hay for w in ws):
            out.append(p)
    return out


@lru_cache(maxsize=1)
def filaments() -> dict:
    d = json.loads((DATA / "drone_parts.json").read_text(encoding="utf-8"))["filaments"]
    out = dict(d)
    pla = next((p for p in _parts() if p.get("family") in ("stock", "filament") and "pla" in p["id"]), None)
    out["pla"] = {"engcalc": "pla_bambu_basic",
                  "price_per_kg": price(pla) if pla and price(pla) else d["petg"]["price_per_kg"],
                  "source": (pla or {}).get("price_source") or "catalog filament price (PETG, same price class)"}
    pg = next((p for p in _parts() if p.get("family") in ("stock", "filament") and "petg" in p["id"]), None)
    if pg and price(pg):
        out["petg"] = dict(out["petg"], price_per_kg=price(pg), source=pg.get("price_source"))
    return out
