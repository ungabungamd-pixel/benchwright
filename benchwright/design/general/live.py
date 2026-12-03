"""Every bought part comes from a live shop listing at design time (benchwright.picker), the same way for every kind
of part: an actuator, a sensor, a board, a supply, a bearing, a belt.

A block's sizer works out what its part must do (a torque, a capacity, a resolution) and calls choose() with:

- the role (rules/roles.json says what the listing's title must and must not name),
- the search words and the specs its own check reads (each must be stated by the listing, or by another listing of
  the same product: the picker looks there),
- its check, run on a record built from what the listing states (record()).

The picker searches, reads every listing, proves each requirement from the listing's words and keeps the cheapest that
passes. A listing that states nothing for a value the check needs fails that check; nothing is guessed. When no listing
passes, the bill names the part as "generic, unverified" with what it must meet, and the design goes on.

Standard sizes a listing names (a 608 bearing, a #8 wood screw, a WS2812 pixel, a BME280's I2C address) read their
values from rules/components.json, the standard's own table.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from ...picker import Listing, Req, ReqSet, Value
from ...picker.model import product_name

RULES = Path(__file__).resolve().parents[2] / "rules"


@lru_cache(maxsize=None)
def rules(name: str) -> dict:
    return json.loads((RULES / f"{name}.json").read_text(encoding="utf-8"))


def actuator(kind: str) -> dict:
    return rules("actuators")["kinds"][kind]


def component(section: str) -> dict:
    return rules("components")[section]


# the keys a sizer reads, from the keys the listing reader gives (first stated wins)
ALIAS = {"shaft_d_mm": ["shaft_d_mm", "shaft_mm"], "phase_resistance_ohm": ["resistance_ohm"],
         "current_a_cont": ["current_cont_a", "current_a"], "current_a_peak": ["current_burst_a"],
         "supply_v_min": ["supply_v_min", "input_v"], "supply_v_max": ["supply_v_max", "input_v_max"],
         "vin_min": ["input_v", "supply_v_min"], "vin_max": ["input_v_max", "supply_v_max"],
         "iout_a": ["output_a", "current_a"], "vout": ["output_v"], "supply_v": ["voltage_v", "supply_v_max"],
         "capacity_gb": ["storage_gb"], "max_rpm": ["no_load_rpm"], "pull_in_torque_ncm": ["torque_ncm"]}


def _one(v):
    return v[0] if isinstance(v, list) and len(v) == 1 else v


def record(L: Listing, specs: dict, role: str) -> dict:
    """A part record from what one listing (and listings of the same product) state, keyed the way the sizers and
    the wiring, CAD and firmware stages read parts."""
    s: dict = {k: _one(v.v) for k, v in specs.items()}
    for key, srcs in ALIAS.items():
        if s.get(key) is None:
            for k in srcs:
                if s.get(k) is not None:
                    s[key] = s[k]
                    break
    # a servo sold in several torques ("20kg 25kg 30kg 35kg") is picked by option: one torque in its description
    # describes only one of them
    multi = isinstance(s.get("torque_kgcm"), list) and len(s["torque_kgcm"]) > 1 and \
        not isinstance(s.get("stall_torque_ncm"), list)
    if "torque_kgcm" in s and (s.get("stall_torque_ncm") is None or multi) and \
            "servo" in (specs.get("product") or Value([], "", "")).v:
        v = s["torque_kgcm"]
        s["stall_torque_ncm"] = [x * 9.80665 for x in v] if isinstance(v, list) else v * 9.80665
    words = lambda k: [w for w in (specs[k].v if k in specs and isinstance(specs[k].v, list) else [])]
    if words("bus"):
        s["interface"] = " ".join(words("bus"))
    if "servo" in words("product") and not re.search(r"\bbus\s*servo|serial\s*(?:bus\s*)?servo|smart\s*servo|"
                                                     r"dynamixel|\blx-?\d+", L.title.lower()):
        s["interface"] = "pwm"            # a hobby servo takes a pulse; a page's "uart" or "analog" is about something else
    radio = words("radio")
    s["wifi"], s["ble"] = "wifi" in radio, "ble" in radio
    has = words("has")
    s["csi_camera"] = "csi" in has
    if words("drives"):
        s["motor_type"] = "stepper" if "stepper" in words("drives") else words("drives")[0]
    if words("regulates"):
        s["type"] = words("regulates")[0]
    if words("chemistry"):
        s["chemistry"] = words("chemistry")[0]
    conn = words("connector") + [w for w in words("power_plug") if w not in words("connector")]
    if conn:
        s["connector"] = " ".join(conn)
        s["usb"] = next((w for w in conn if "usb" in w), "")
    if words("method"):
        s["method"] = words("method")
    title = (L.title or "").lower()
    # standard sizes the listing names
    bb = component("ball_bearings")
    m = re.search(r"(?<![\d])(6\d{2,3}|62\d|6[89]\d{2})(?:-?\s*(?:zz|2rs|rs|2z|z))?\b", title)
    if m and m.group(1) in bb["sizes"] and re.search(r"bearing", title):
        b, o, w = bb["sizes"][m.group(1)]
        for k, v in (("bore_mm", b), ("od_mm", o), ("width_mm", w)):
            if s.get(k) is None:
                s[k] = v
                s.setdefault("_standard", {})[k] = f"{m.group(1)} bearing, {bb['_source']}"
        if s.get("static_load_n") is None and m.group(1) in bb["static_load_n"]:
            s["static_load_n"] = bb["static_load_n"][m.group(1)]
            s.setdefault("_standard", {})["static_load_n"] = f"{m.group(1)} bearing, {bb['_source']}"
    m = re.search(r"\bnema\s*-?\s*(8|11|14|17|23)\b", title)
    if m and m.group(1) in component("nema_frames"):
        fr = component("nema_frames")[m.group(1)]
        for k, key in (("hole_spacing_mm", "mount_hole_spacing_mm"), ("shaft_d_mm", "shaft_d_mm"),
                       ("pilot_d_mm", "pilot_d_mm"), ("thread", "mount_thread")):
            if s.get(key) is None:
                s[key] = fr[k]
                s.setdefault("_standard", {})[key] = f"NEMA {m.group(1)} frame ({component('nema_frames')['_source']})"
    for model, vals in component("geared_steppers").items():
        if not model.startswith("_") and model in title.replace("-", ""):
            for key, v in vals.items():
                if s.get(key) is None:
                    s[key] = v
                    s.setdefault("_standard", {})[key] = component("geared_steppers")["_source"]
    if s.get("screw_gauge") is not None and s.get("diameter_mm") is None:
        g = str(int(s["screw_gauge"])) if not isinstance(s["screw_gauge"], list) else str(int(s["screw_gauge"][0]))
        d = component("wood_screw_diameter_mm").get(g)
        if d:
            s["diameter_mm"] = d
            s.setdefault("_standard", {})["diameter_mm"] = "ASME B18.6.1 #" + g
    if s.get("i2c_addr") is None:
        for chip, addrs in component("i2c_addresses").items():
            if not chip.startswith("_") and chip in title.replace("-", ""):
                s["i2c_addr"] = addrs
                s.setdefault("_standard", {})["i2c_addr"] = f"{chip.upper()} datasheet default"
                break
    for chip, v in component("led_current").items():
        if chip in title and s.get("ma_per_led_max") is None:
            s["ma_per_led_max"] = v["ma_per_led_max"]
            s.setdefault("_standard", {})["ma_per_led_max"] = v["source"]
    dims = s.get("dims_mm") if isinstance(s.get("dims_mm"), list) and len(s.get("dims_mm")) == 3 else None
    if dims is None:                   # no size stated: a standard board or module's own, so it still gets its place
        for key, v in component("module_footprints").items():
            if key.startswith("_"):
                continue
            if re.search(v["match"], title):
                dims = list(v["dims_mm"])
                s["dims_mm"] = dims
                s.setdefault("_standard", {})["dims_mm"] = v["source"]
                break
    slug =re.sub(r"[^a-z0-9]+", "-", (L.shop + " " + L.title).lower()).strip("-")[:60]
    return {"id": "live-" + slug, "name": f"{product_name(L.title)} ({L.shop})", "family": role, "price_usd": L.price_usd,
            "price_source": L.url, "datasheet": L.url, "mass_g": s.get("mass_g"), "dims_mm": dims,
            "mount_holes": None, "specs": s, "read": L.read_at, "listing": L.to_dict()}


def _stated(pk) -> dict:
    return {k: Value(v["v"], v["field"], v["text"], v.get("listing", "")) for k, v in (pk.stated or {}).items()}


# a spec worked out from another one the listing states: name the option in the listing's own terms
SOLD_AS = {"stall_torque_ncm": "torque_kgcm"}


def choose(ctx, sub: dict, role: str, query: str, test=None, what: str = "", states=(), reqs=(), key=None,
           qty: int = 1, alt=(), inside: bool = False, does: str = "", generic: bool = True):
    """The cheapest live listing for a role that passes the block's check, as a part record (None when no listing
    passes; then, with generic, the bill gets a 'generic, unverified' line naming what to buy)."""
    from .select import add_pick
    need = [Req(k, "stated", None, "", f"{what or 'the check'} reads it", "the block's check") for k in states]
    if inside:
        need.append(Req("dims_mm", "stated", None, "mm", "it goes inside the printed box, which is drawn round it",
                        "housing", must=False))   # preferred: a board with no size is flagged to place by hand
    rs = ReqSet(role, query, need + list(reqs), qty=qty, does=does or what, alt_queries=list(alt))

    def run(p):
        ctx.screening = True                       # a calculator refusing a candidate's values fails that candidate
        try:
            return test(p)
        except (TypeError, ValueError, KeyError, ZeroDivisionError, AttributeError):
            return False, "not stated"
        finally:
            ctx.screening = False

    def variants(p):
        """The record as each variant the listing names for a spec the check reads ("10mm / 12mm / 14mm"): the check
        passes on a variant, and the buyer is told to choose it."""
        for k in states:
            v = (p.get("specs") or {}).get(k)
            if isinstance(v, list) and len(v) > 1 and all(isinstance(x, (int, float)) for x in v):
                # say it as the listing sells it: a servo's torque derived from its kg*cm options in kg*cm
                sold = SOLD_AS.get(k, k)
                shown = (p.get("specs") or {}).get(sold)
                if not (isinstance(shown, list) and len(shown) == len(v)):
                    sold, shown = k, v
                by = dict(zip(sorted(v), sorted(shown)))
                for x in sorted(v):
                    q = dict(p, specs=dict(p["specs"], **{k: x}))
                    yield q, (f"{sold}: choose the {by[x]:.4g} option (listed: "
                              f"{', '.join(f'{y:.4g}' for y in sorted(shown))})")
                return
        yield p, None

    def extra(L, specs):
        if test is None:
            return []
        ok, detail, note = False, "not stated", None
        for q, n in variants(record(L, specs, role)):
            ok, detail = run(q)
            if ok:
                note = n
                break
        return [{"req": what or "the block's check", "key": "check", "must": True, "ok": bool(ok),
                 "value": (f"{detail}; {note}" if note else detail), "num": None, "vals": [], "field": "", "text": "",
                 "listing": L.url, "why": what, "by": "sizer", "variant_note": note}]

    rank = (lambda L, specs: key(record(L, specs, role))) if key else None
    pk = ctx.buy(sub, rs, extra, rank=rank)
    sub.setdefault("screens", []).append({"what": what or role, "rows": [
        {"id": s.get("url"), "name": f"{product_name(s.get('title') or '')} ({s.get('shop')})", "price_usd": s.get("price"),
         "ok": s.get("ok"), "detail": "; ".join(s.get("failed") or []) or "passes"} for s in pk.screened]})
    if not pk.listing:
        if generic:
            add_pick(ctx, sub, pk, inside=False)
        return None
    p = record(Listing.from_dict(pk.listing), _stated(pk), role)
    if test is not None:                  # the check again on the chosen variant: it keeps what it worked out
        for q, n in variants(p):
            if run(q)[0]:
                p = q
                if n:
                    pk.notes.append(n)
                break
    p["_pk"] = pk
    p["pick"] = pk.to_dict()
    p["price_usd"] = pk.unit_price
    return p


def need(ctx, sub: dict, role: str, query: str, reqs=(), qty: int = 1, why: str = "", inside: bool = False,
         alt=(), to_run: bool = False, states=()) -> dict:
    """A part the block needs as such (a switch board, a clock, a card): bought live with its requirements, its line
    on the bill either way."""
    from .select import add_pick
    rq = [Req(k, "stated", None, "", "the design reads it", "the block") for k in states]
    if inside:
        rq.append(Req("dims_mm", "stated", None, "mm", "it goes inside the printed box, which is drawn round it",
                      "housing", must=False))
    rs = ReqSet(role, query, rq + list(reqs), qty=qty, does=why, alt_queries=list(alt))
    pk = ctx.buy(sub, rs)
    line = add_pick(ctx, sub, pk, inside=inside, to_run=to_run)
    if pk.listing:
        rec = record(Listing.from_dict(pk.listing), _stated(pk), role)
        line["record"] = dict(line.get("record") or {}, specs=rec["specs"], dims_mm=rec["dims_mm"]) | {"_pk": pk}
        line["dims_mm"] = rec["dims_mm"]
        if inside and rec["dims_mm"] and line not in sub["inside"]:
            sub["inside"].append(line)
    return line


def words_req(key: str, words: list, why: str, by: str = "the block") -> Req:
    return Req(key, "has_any", list(words), "", why, by)
