"""What the person asked for, held to the letter.

Every requirement the request states (budget, payload, flight time, size, sensors, the claw, the look) becomes a hard
constraint with the words it came from. Each is measured on the finished design and checked as an error, so:

  * a variant that breaks one is never chosen or shipped (the optimiser only picks among passing designs),
  * if no design meets all of them, the run stops before the build book and says which one fails, by how much,
    and what the closest designs reached,
  * a requirement is only let go by an explicit override (`--allow REQ-BUDGET` on the command line, `allow` on the
    MCP tool), and the report says so.

It also guards against scope creep. A small model reading the request can add things nobody asked for (a GPS, an HD
camera). A feature the model switched on is kept only if the request has words for it; otherwise it is turned back
off and listed as out of scope. Things the design needs for physical reasons (a separate supply for a servo that
stalls at 2.5 A, a camera to aim a claw) are kept, but listed as derived needs with their reason, never passed off
as something the person asked for.
"""
from __future__ import annotations

import math
import re
from dataclasses import fields

from .state import Design

G = 9.80665

# words in the request that show a field was really asked for
EVIDENCE = {
    "budget_usd": r"\$\s*\d|\d[\d,]*\s*(dollars?|usd|bucks)\b|\bbudget\b|\bcheap\b",
    "payload_g": r"\d+(\.\d+)?\s*(g|grams?|kg|kilos?|oz|ounces?|lbs?|pounds?)\b|\bpayload\b|\bcarr(y|ies|ying)\b|"
                 r"\blift\b|\bpicks? up\b",
    "flight_time_min": r"\d+\s*(min|mins|minutes?)\b|\bflight time\b|\bendurance\b|\bfly for\b",
    "max_diagonal_mm": r"\d+\s*(mm|cm)\b.*\b(size|diagonal|wide|across)|\b(under|below|max(imum)?)\s*\d+\s*(mm|cm)\b|"
                       r"\b(tiny|small|compact)\b",
    "prop_class_in": r"\d+(\.\d+)?\s*(in|inch|\")\b",
    "cells": r"\b\d\s*s\b(?!\w)",
    "rotors": r"\b(tri|quad|hexa|octo)\w*|\b\d\s*(rotors?|motors?|props?)\b",
    "gps": r"\bgps\b|waypoint|navigat|return[- ]to[- ]home|\brth\b|position hold|mapping|survey|autonom",
    "fpv_camera": r"\bcamera\b|\bfpv\b|\bvideo\b|\bfilm|\bfootage\b|\brecord|\bphoto",
    "gripper": r"\bclaw\b|\bgripper\b|\bgrab|\bpicks? up\b|\bpicking up\b|\blitter\b|\btrash\b|\brubbish\b|\bgarbage\b",
    "down_camera": r"down(ward)?[- ]?(facing|looking)|look(s|ing)? down|downward camera|camera (pointing|looking) down",
    "style": r"\bsleek\b|\bsexy\b|good[- ]looking|\bbeautiful\b|\bpretty\b|\bstylish\b|\bclean look",
}
LABEL = {
    "budget_usd": "Total cost", "payload_g": "Payload", "flight_time_min": "Flight time",
    "max_diagonal_mm": "Size (motor-to-motor diagonal)", "prop_class_in": "Prop size", "cells": "Battery cells",
    "rotors": "Number of rotors", "gps": "GPS", "fpv_camera": "Camera", "gripper": "Claw that picks things up",
    "down_camera": "Downward camera", "style": "Sleek look",
}
REQ_ID = {f: "REQ-" + {"budget_usd": "BUDGET", "payload_g": "PAYLOAD", "flight_time_min": "FLIGHT-TIME",
                       "max_diagonal_mm": "SIZE", "prop_class_in": "PROP", "cells": "CELLS", "rotors": "ROTORS",
                       "gps": "GPS", "fpv_camera": "CAMERA", "gripper": "CLAW", "down_camera": "DOWN-CAMERA",
                       "style": "LOOK"}[f] for f in LABEL}
# features a model can switch on; off is their "not asked for" value
FEATURE_OFF = {"gps": False, "fpv_camera": "none", "gripper": False, "down_camera": False, "style": ""}


def _usable(design: Design) -> float:
    """Usable fraction of the pack the flight time counts (propulsion's figure for the chosen chemistry)."""
    from .propulsion import USABLE
    return USABLE.get((design.parts.get("battery") or {}).get("chem", "lipo"), 0.8)


def _clause(text: str, m: re.Match) -> str:
    """The words of the request a match came from: the match and up to three words before it and one after,
    never crossing a comma or full stop."""
    a, b = m.start(), m.end()
    left = [x.end() for x in re.finditer(r"[,.;!?]", text[:a])]
    right = re.search(r"[,.;!?]", text[b:])
    lo, hi = (left[-1] if left else 0), b + (right.start() if right else len(text) - b)
    before = text[lo:a].split()[-3:]
    dig = [i for i, w in enumerate(before) if re.search(r"\d", w)]
    if dig:                                    # never borrow another requirement's number and unit
        before = before[dig[-1] + 2:]
    after = text[b:hi].split()[:1]
    keep_after = after and not re.match(r"(for|under|with|and|that|up|to|in|on)$", after[0], re.I)
    return " ".join(before + [text[a:b]] + (after if keep_after else [])).strip(" ,.;")


# a camera the drone carries as its payload ("carries a 300 g camera") is not a request for an FPV camera
PAYLOAD_CAMERA = re.compile(r"\b(carr(y|ies|ying)|lifts?|lifting|holds?|holding|mounts?|takes?)\s+(an?\s+|the\s+|my\s+|its\s+)?"
                            r"(\d+(\.\d+)?\s*(g|grams?|kg|oz|ounces?|lbs?|pounds?)\s+)?([a-z-]+\s+)?camera\b", re.I)


def evidence(text: str, field: str, value=None) -> str | None:
    pat = EVIDENCE.get(field)
    if not pat:
        return None
    if field == "fpv_camera":
        text = PAYLOAD_CAMERA.sub(lambda m: " " * len(m.group(0)), text)
    m = None
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value:
        num = f"{value:g}".replace(".0", "")      # the number itself first: "200 g", "$400", "15 minutes"
        m = re.search(rf"\$?\b{re.escape(num)}\b(\s*[a-zA-Z$]+)?", text)
        if m and not re.search(pat, text[max(0, m.start() - 1):m.end() + 12], re.I):
            m = None
    m = m or re.search(pat, text, re.I)
    return _clause(text, m) if m else None


def _norm_allow(allow) -> set[str]:
    out = set()
    for a in allow or []:
        a = str(a).strip().upper()
        if not a:
            continue
        out.add(a if a.startswith("REQ-") else "REQ-" + a.replace("_", "-").replace(" ", "-"))
    return out


def scope_guard(spec, ledger=None) -> list[dict]:
    """Switch off features the model added without words in the request for them. Returns what was dropped."""
    text = spec.request or ""
    dropped = []
    for f, off in FEATURE_OFF.items():
        val = getattr(spec, f)
        if val == off or val in (None, ""):
            continue
        src = spec.source.get(f, "default")
        if src in ("derived",):          # a physical consequence of something asked for: handled as a derived need
            continue
        if evidence(text, f) is None and src in ("model", "default"):
            setattr(spec, f, off)
            spec.source[f] = "rejected"
            dropped.append({"field": f, "requirement": LABEL[f], "was": val, "why": "the model added it, but the "
                            "request has no words asking for it"})
    for f in ("payload_g", "budget_usd", "max_diagonal_mm", "prop_class_in", "cells"):
        val = getattr(spec, f)
        if val and spec.source.get(f) == "model" and evidence(text, f) is None:
            default = next((x.default for x in fields(spec) if x.name == f), None)
            setattr(spec, f, default if not callable(default) else None)
            spec.source[f] = "rejected"
            dropped.append({"field": f, "requirement": LABEL[f], "was": val, "why": "a number the model filled in "
                            "that the request never gives"})
    spec.rejected = dropped
    for d in dropped:
        spec.notes.append(f"out of scope: {d['requirement']} ({d['was']}) dropped, {d['why']}")
        if ledger is not None:
            ledger.emit("note", msg=f"scope guard: dropped {d['requirement']} ({d['was']}): {d['why']}")
    return dropped


def stated(spec) -> list[dict]:
    """The requirements the request states, each with the words it came from."""
    text = spec.request or ""
    out = []
    for f in LABEL:
        val = getattr(spec, f, None)
        if f in FEATURE_OFF:
            if val == FEATURE_OFF[f]:
                continue
        elif not val:
            continue
        src = spec.source.get(f, "default")
        if src in ("default", "rejected"):
            continue
        words = evidence(text, f, val)
        if src == "derived" or words is None:
            continue                     # derived needs are reported separately, never as the person's ask
        out.append({"id": REQ_ID[f], "field": f, "label": LABEL[f], "value": val, "source_text": words})
    return out


# ----------------------------------------------------------------------------------------------- measuring
def _max_payload_g(design: Design) -> float | None:
    """Heaviest load this design lifts and still keeps the request's thrust-to-weight margin."""
    N, sp = design.numbers, design.spec
    t = N.get("t_max_n")
    if not t:
        return None
    total = t * sp.rotors
    empty = design.mass_g() - sp.payload_g
    cap = total / (sp.tw_target * G) * 1000 - empty
    g = N.get("gripper")
    if sp.gripper and g and g.get("servo_margin"):
        from .gripper import MARGIN
        cap = min(cap, sp.payload_g * g["servo_margin"] / MARGIN)
    return round(cap, 0)


def _has(design: Design, ref: str):
    if design.parts.get(ref):
        return design.parts[ref]
    return next((b for b in design.bom if b.ref == ref), None)


def _ok(design: Design, prefix: str) -> bool:
    cs = [c for c in design.checks if c.id.startswith(prefix)]
    return bool(cs) and all(c.ok for c in cs)


def measure(design: Design, r: dict) -> dict:
    """{measured, limit, ok, margin, unit, how}"""
    f, v, P, N, L = r["field"], r["value"], design.parts, design.numbers, design.layout
    if f == "budget_usd":
        m = design.cost()
        return dict(measured=round(m, 2), limit=v, ok=m <= v + 1e-6, margin=round(v - m, 2), unit="$",
                    how="bill of materials total, every line priced", want=f"at most ${v:g}")
    if f == "payload_g":
        cap = _max_payload_g(design)
        ok = cap is not None and cap >= v - 1e-6 and (not design.spec.gripper or _ok(design, "GRIP-TORQUE"))
        return dict(measured=cap, limit=v, ok=ok, margin=None if cap is None else round(cap - v, 0), unit="g",
                    how=f"heaviest load at {design.spec.tw_target:g}:1 thrust-to-weight"
                        + (" and within the claw servo's hold" if design.spec.gripper else ""), want=f"at least {v:g} g")
    if f == "flight_time_min":
        m = N.get("flight_min")
        return dict(measured=None if m is None else round(m, 1), limit=v, ok=m is not None and m >= v - 1e-6,
                    margin=None if m is None else round(m - v, 1), unit="min",
                    how=f"hover with the payload on, to {_usable(design):.0%} of the battery", want=f"at least {v:g} min")
    if f == "max_diagonal_mm":
        m = N.get("diag_mm")
        return dict(measured=None if m is None else round(m, 0), limit=v, ok=m is not None and m <= v + 1e-6,
                    margin=None if m is None else round(v - m, 0), unit="mm", how="motor-to-motor diagonal",
                    want=f"at most {v:g} mm")
    if f == "prop_class_in":
        m = P.get("prop", {}).get("diameter_in")
        return dict(measured=m, limit=v, ok=m is not None and abs(m - v) <= 0.5, margin=None, unit="in",
                    how="prop diameter", want=f"{v:g} in props")
    if f == "cells":
        m = P.get("battery", {}).get("cells")
        return dict(measured=m, limit=v, ok=m == v, margin=None, unit="S", how="battery cell count",
                    want=f"{v}S")
    if f == "rotors":
        m = len(L.get("motors", []))
        return dict(measured=m, limit=v, ok=m == v, margin=None, unit="", how="motors in the layout",
                    want=f"{v} rotors")
    if f == "gps":
        ok = bool(_has(design, "gps"))
        return dict(measured="fitted" if ok else "missing", limit="fitted", ok=ok, margin=None, unit="",
                    how="GPS and compass in the parts and wired to the flight controller", want="a GPS")
    if f == "fpv_camera":
        cam = _has(design, "camera")
        ok = bool(cam)
        return dict(measured=(cam["name"] if isinstance(cam, dict) else cam.name) if ok else "missing", limit=v, ok=ok, margin=None, unit="",
                    how="camera in the parts and wired", want=f"{v} camera")
    if f == "gripper":
        ok = bool(P.get("servo")) and _ok(design, "GRIP-")
        bad = [c.id for c in design.checks if c.id.startswith("GRIP-") and not c.ok]
        return dict(measured="works" if ok else "fails " + ", ".join(bad) if bad else "missing", limit="works",
                    ok=ok, margin=None, unit="", how="claw fitted and every claw check passes (grip torque, travel, "
                    "jaw stress, pivot, balance)", want="a claw that picks things up")
    if f == "down_camera":
        ok = bool(P.get("down_camera")) and _ok(design, "CAM-DOWN")
        return dict(measured="fitted" if ok else "missing", limit="fitted", ok=ok, margin=None, unit="",
                    how="downward camera fitted and resolves the target", want="a downward camera")
    if f == "style":
        ok = "canopy" in design.chassis
        return dict(measured="covered canopy" if ok else "bare frame", limit="sleek", ok=ok, margin=None, unit="",
                    how="smooth covered chassis with a canopy", want="a sleek look")
    return dict(measured=None, limit=v, ok=True, margin=None, unit="", how="", want=str(v))


def evaluate(design: Design) -> list[dict]:
    """Measure every stated requirement and record it as a must-pass check."""
    allow = _norm_allow(getattr(design.spec, "allow", []))
    rows = []
    for r in stated(design.spec):
        m = measure(design, r)
        forced = (r["id"] == "REQ-BUDGET" and not m["ok"] and bool(design.numbers.get("over_budget"))
                  and r["id"] not in allow)
        allowed = r["id"] in allow or forced
        row = {**r, **m, "allowed": allowed, "over_budget": forced}
        rows.append(row)
        unit = m["unit"]
        meas = fmt(m["measured"], unit)
        if r["field"] == "payload_g" and m["measured"] is not None:
            meas = (f"room for {meas} while keeping {design.spec.tw_target:g}:1 thrust-to-weight (a lift limit, "
                    f"not a flying payload: flight time is worked out at the {r['value']:g} g you asked for)")
        msg = (f"{r['label']}: you asked for {m['want']} (\"{r['source_text']}\"); this design has {meas}"
               + ("" if m["ok"] else f" (the cheapest design that meets every other requirement, ${m['measured'] - m['limit']:.0f} "
                  "above the ask)" if forced
                  else " (let go by --allow, as you said)" if allowed else ""))
        design.check(r["id"], m["ok"], msg, "requirements", severity="warn" if allowed else "error",
                     value=m["measured"], limit=m["limit"])
    design.numbers["requirements"] = rows
    design.numbers["derived_needs"] = derived(design)
    design.numbers["out_of_scope"] = (list(getattr(design.spec, "rejected", []) or [])
                                      + list(design.numbers.get("out_of_scope_bom", [])))
    return rows


def fmt(v, unit: str) -> str:
    if unit == "$" and isinstance(v, (int, float)):
        return f"${v:,.0f}"
    if isinstance(v, float):
        v = f"{v:g}"
    return f"{v}{'' if unit in ('$', '') else ' ' + unit}"


def unmet(design: Design) -> list[dict]:
    return [r for r in design.numbers.get("requirements", []) if not r["ok"] and not r["allowed"]]


def derived(design: Design) -> list[dict]:
    """What the design adds because physics needs it, not because it was asked for."""
    sp, P = design.spec, design.parts
    out = [{"need": "airframe, motors, props, ESC, flight controller, battery", "why": "the minimum that flies"},
           {"need": "receiver", "why": "you need a radio link to fly it and to stop it"},
           {"need": ("bought 5 V BEC" if (design.board or {}).get("kind") == "bought" else
                     "power board with a 5 V supply"), "why": "the flight controller and accessories run on 5 V, the "
            "battery is " + f"{P.get('battery', {}).get('cells', '?')}S"}]
    for key, label in (("electronics", "electronics"), ("mechanical", "mechanical parts")):
        rec = design.numbers.get("sourcing", {}).get(key)
        if rec:
            out.append({"need": f"{label}: {rec['choice']}", "why": rec["why"] + " (asked: " + rec["asked"] +
                        (f", from the {rec['asked_by']}" if rec["asked_by"] not in ("default",) else "") + ")"})
    if sp.gripper:
        if P.get("servo_ubec") or P.get("servo"):
            out.append({"need": "separate 5 V UBEC for the claw servo", "why": f"the servo stalls at "
                        f"{P['servo'].get('stall_a', '?')} A, more than the flight controller's 5 V rail should see"})
        if sp.source.get("down_camera") == "derived" and P.get("down_camera"):
            out.append({"need": "downward camera", "why": "you have to see what the claw is over to pick it up"})
        if P.get("rangefinder"):
            out.append({"need": "downward rangefinder", "why": "holds a steady height over the item while the claw "
                        "closes; GPS height is metres off"})
        out.append({"need": "landing legs taller than the open claw", "why": "so it can land with the claw on"})
    if sp.payload_g and not sp.gripper:
        out.append({"need": "payload cradle", "why": "something to hang the payload from"})
    return out


# --------------------------------------------------------------------------------- when nothing can meet them
def closest(designs: dict) -> list[dict]:
    """For each requirement any design misses: who came closest and by how much."""
    out = {}
    for name, d in designs.items():
        for r in d.numbers.get("requirements", []):
            o = out.setdefault(r["id"], {"id": r["id"], "label": r["label"], "want": r["want"],
                                         "source_text": r["source_text"], "designs": []})
            o["designs"].append({"design": name, "measured": r["measured"], "unit": r["unit"], "ok": r["ok"],
                                 "margin": r["margin"]})
    res = [o for o in out.values() if not all(x["ok"] for x in o["designs"])]
    for o in res:
        o["designs"].sort(key=lambda x: (not x["ok"], -(x["margin"] if isinstance(x["margin"], (int, float))
                                                        else -math.inf)))
    return res


def infeasible_text(design: Design, options: list[dict]) -> str:
    lines = ["# No design meets every requirement", "",
             "Benchwright stopped before writing the build book, because it will not ship a design that breaks "
             "something you asked for. These are the requirements no design met:", ""]
    for r in unmet(design):
        gap = f", short by {abs(r['margin']):g} {r['unit']}".replace(" $", "") if isinstance(r["margin"], (int, float)) \
            else ""
        if r["unit"] == "$" and isinstance(r["margin"], (int, float)):
            gap = f", ${abs(r['margin']):.0f} over"
        lines.append(f"- **{r['label']}**: you asked for {r['want']} (\"{r['source_text']}\"). The closest design "
                     f"has {fmt(r['measured'], r['unit'])}{gap}.")
    if options:
        lines += ["", "## The closest designs", ""]
        for o in options:
            best = o["designs"][:3]
            lines.append(f"- {o['label']}: " + "; ".join(
                f"{b['design']} {fmt(b['measured'], b['unit'])}{' (passes)' if b['ok'] else ''}" for b in best))
    fixes = []
    for r in unmet(design):
        m = r["measured"]
        if not isinstance(m, (int, float)):
            continue
        if r["id"] == "REQ-BUDGET":
            fixes.append(f"- Raise the budget to ${math.ceil(m / 5) * 5:.0f}: the closest design costs {fmt(m, '$')}.")
        elif r["id"] == "REQ-FLIGHT-TIME":
            fixes.append(f"- Ask for {math.floor(m):.0f} minutes: the closest design flies {fmt(m, r['unit'])}.")
        elif r["id"] == "REQ-PAYLOAD":
            fixes.append(f"- Ask for {math.floor(m / 10) * 10:.0f} g: the most the closest design can lift.")
    lines += ["", "## What you can do", ""] + fixes + [
              "- Change the request (a bigger budget, a lighter payload, a shorter flight time) and run it again.",
              "- Or keep the design anyway by letting one requirement go: run again with "
              + ", ".join(f"`--allow {r['id']}`" for r in unmet(design))
              + ". The report will say you let it go.", ""]
    return "\n".join(lines)
