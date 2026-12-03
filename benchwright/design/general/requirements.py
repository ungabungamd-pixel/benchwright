"""Every stated requirement as a must-pass rule, measured on the finished design: the traceability table.

Each row: the requirement id, the request words it came from, the rule, what in the design satisfies it (the
sub-assembly and part, or the check), the measured value and pass or fail. A requirement nothing in the design can
measure fails ("not measured"); it is never passed by default.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from .spec import FLAGS


@lru_cache(maxsize=1)
def _scope() -> list[dict]:
    p = Path(__file__).resolve().parents[2] / "rules" / "scope.json"
    return json.loads(p.read_text(encoding="utf-8"))["beyond"]


def beyond_scope(request: str) -> list[dict]:
    """The functions the request names that no building block designs (rules/scope.json), each with the words that
    name it."""
    t = request.lower()
    out = []
    for r in _scope():
        m = re.search(r["words"], t)
        if m and not (r.get("unless") and re.search(r["unless"], t)):
            out.append(dict(r, matched=m.group(0)))
    return out


def _sub(subs, block):
    return next((s for s in subs if s["block"] == block), None)


def _part(subs, block, role):
    s = _sub(subs, block)
    return next((p for p in (s or {}).get("parts", []) if p["role"] == role), None) if s else None


def _cmp(op, got, want):
    if got is None:
        return False
    if op == ">=":
        return got >= want - 1e-9
    if op == "<=":
        return got <= want + 1e-9
    return abs(got - want) <= 0.06 * max(abs(want), 1e-9)


def evaluate(design, subs: list[dict], info: dict) -> list[dict]:
    spec = design.spec
    rows = []
    N = {s["block"]: s["numbers"] for s in subs}
    for n in spec.needs:
        k, want = n.kind, n.value
        got, by = None, ""
        if k == "budget_usd":
            got, by = design.cost(), "the whole bill of materials"
        elif k == "load_kg" and "lift" in N:
            lift_ok = any(c.id == "SEL-LIFT" and c.ok for c in design.checks)
            grip_ok = "grip" not in N or not any(c.id.startswith("SEL-PICK-GRIPPER") or c.id == "SEL-GRIP"
                                                 for c in design.checks if not c.ok)
            got = want if lift_ok and grip_ok else None
            by = (f"carried in the all-up mass ({N['lift'].get('auw_g')} g) at thrust-to-weight "
                  f"{N['lift'].get('thrust_to_weight')}" + (f"; held by a {N['grip'].get('grip_force_n')} N grip"
                                                             if "grip" in N else ""))
        elif k == "load_kg" and "arm" in N:
            a = N["arm"]
            got = a.get("payload_kg") if a.get("all_joints_sized") else None
            by = (f"every joint's servo holds it straight out at {a.get('reach_mm')} mm (shoulder needs "
                  f"{a.get('shoulder_torque_need_ncm')} N*cm with the safety factor)")
        elif k == "load_kg" and N.get("positioner", {}).get("load_kg") is not None:
            p = N["positioner"]
            sized = p.get("servo_found") and abs(p["load_kg"] - want) < 1e-6
            got = want if sized else None
            by = (f"each servo holds {p['load_kg']:g} kg at {p.get('arm_mm', 0):g} mm: "
                  f"{p.get('servo_torque_need_ncm')} N*cm with the safety factor at 5 V")
        elif k == "reach_mm":
            a = N.get("arm", {})
            got = a.get("reach_mm") if a.get("all_joints_sized") else None
            by = ("the arm's links from the shoulder to the gripper tip" if got is not None else
                  "not every joint has a servo that holds the load at this reach")
        elif k == "load_kg":
            if "linear_axis" in N:
                got, by = N["linear_axis"].get("load_kg"), "linear axis motor sized for this load (SEL torque check)"
                if any(c.id.startswith("SEL-") and "TORQUE" in c.id and not c.ok for c in design.checks):
                    got = None
            elif "rotary_axis" in N:
                got, by = N["rotary_axis"].get("load_kg"), "turntable motor and bearing sized for this load"
            else:
                st = [c for c in design.checks if c.id.startswith("STRUCT-")]
                ok = st and all(c.ok for c in st)
                br = next((p for p in info.get("parts", []) if p["name"] == "bracket"), None)
                fx = next((c for c in design.checks if c.id == "SEL-FIXINGS"), None)
                if br is not None:
                    ok = ok and fx is not None and fx.ok
                got = want if ok else None
                by = ("printed structure sized by beam bending" + ("; screws by withdrawal" if br else ""))
        elif k == "capacity_kg":
            got, by = N.get("weighing", {}).get("cell_capacity_kg"), "load cell rating"
        elif k == "resolution_g":
            got, by = N.get("weighing", {}).get("resolution_g"), "load cell + amplifier noise-free resolution"
        elif k == "object_mm":
            fits = []
            if "imaging" in N and N["imaging"].get("distance_mm"):
                fits.append(N["imaging"]["object_mm"])
            if "rotary_axis" in N:
                fits.append(N["rotary_axis"].get("platter_mm", 0) / 1.3 * 1.3 if N["rotary_axis"].get("platter_mm") else None)
            got = min([f for f in fits if f is not None], default=None)
            by = "camera frame at its distance and the platter size"
        elif k == "accuracy_mm":
            g = N.get("imaging", {}).get("gsd_mm")
            got, by = (g * 2 if g else None), "two pixels per feature at the camera distance"
        elif k == "travel_mm":
            rl = N.get("linear_axis", {}).get("rail_len_mm")
            got, by = (rl - 80 - 16 if rl else None), "rail length less the carriage and end plates"
        elif k == "runtime_h" and N.get("lift", {}).get("flight_time_min") is not None:
            got, by = N["lift"]["flight_time_min"] / 60.0, ("hover flight time from the flight battery's stated "
                                                            "capacity, landing with the reserve (battery_runtime_power)")
        elif k == "runtime_h":
            got, by = N.get("power", {}).get("runtime_h"), "battery runtime at the average current"
        elif k == "interval_s":
            got, by = (want if "controller" in N else None), "firmware wake interval (06_firmware)"
        elif k == "range_m":
            got, by = N.get("elastic_launcher", {}).get("range_m"), "shot speed, flight with air drag (RK4)"
        elif k == "speed_mps":
            got = N.get("elastic_launcher", {}).get("speed_mps") or N.get("linear_axis", {}).get("speed_mps")
            by = "worked-out speed"
        elif k == "ammo_mm":
            got = N.get("ammo", {}).get("ammo_mm")
            by = "shot chosen from the catalog" + (f" (the nearest stocked size to {want:g} mm)" if got and got != want
                                                   else "")
        elif k == "per_day":
            got, by = (want if "timekeeping" in N and "controller" in N else None), "clock and firmware schedule"
        elif k == "max_mass_g":
            got, by = design.mass_g(), "sum of part masses"
        elif k == "max_size_mm":
            dims = [max(p.get("bbox_mm") or [0]) for p in info.get("parts", [])]
            got, by = (max(dims) if dims else None), "largest printed part"
        ok = _cmp(n.op, got, want)
        row = {"id": n.id, "label": n.label, "words": n.text, "rule": f"{n.op} {want:g} {n.unit}",
               "measured": None if got is None else round(got, 4), "unit": n.unit, "by": by, "ok": ok,
               "source": n.source}
        if k == "budget_usd" and not ok and got is not None:
            # the owner's rule: when the budget cannot meet the spec, build the cheapest design that does and show
            # the gap. Every screen already took the cheapest part that passes, so this is that design.
            row["gap"] = round(got - want, 2)
            row["by"] = f"the cheapest design that meets the spec, ${got - want:,.2f} above the ask"
        rows.append(row)
    for f in spec.flags:
        ok, by = _flag(f, design, subs, info)
        rows.append({"id": f"REQ-{f.upper().replace('_', '-')}", "label": f"Feature: {f.replace('_', '-')}",
                     "words": f, "rule": "present", "measured": "yes" if ok else "no", "unit": "", "by": by, "ok": ok,
                     "source": "rules"})
    # a design must do something: a lone placeholder plate (no block that works, no structure drawn for a job)
    # means nothing in it does what the request asks
    support = {"structure", "enclosure", "controller", "power", "fixings"}
    working = [s for s in subs if s["block"] not in support]
    shaped = [s for s in subs if s["block"] == "structure" and (s.get("shape") or "generic") != "generic"]
    if not working and not shaped:
        rows.append({"id": "REQ-FUNCTION", "label": "Does what the request asks", "words": spec.request,
                     "rule": "a block that does the job, or a structure drawn for it", "measured": "a generic plate",
                     "unit": "", "by": "no block's trigger words are in the request, so nothing in the design works "
                     "toward it; the request may name a function no block designs yet", "ok": False,
                     "source": "breakdown"})
    for r in beyond_scope(spec.request):
        rows.append({"id": f"REQ-SCOPE-{r['id']}", "label": f"Does it: {r['what']}", "words": r["matched"],
                     "rule": "a building block that designs it", "measured": "no block", "unit": "",
                     "by": r["why"], "ok": False, "source": "rules/scope.json"})
    for s in subs:
        if s["block"] in ("enclosure", "fixings", "power", "controller", "ammo"):
            continue
        if s["block"] == "structure":
            mine = [p for p in info.get("parts", []) if p["sub"] == s["name"]]
            fails = [c for c in design.checks if (c.id.startswith("STRUCT-") or any(
                c.id.endswith(p["name"].upper()) for p in mine)) and not c.ok and c.severity == "error"]
            rows.append({"id": f"FUNC-{s['name'].upper().replace(' ', '-')[:20]}", "label": f"Function: {s['name']}",
                         "words": s["purpose"], "rule": "printed parts that pass their strength and print checks",
                         "measured": ", ".join(p["title"] for p in mine) or "none", "unit": "", "by": "structure",
                         "ok": bool(mine) and not fails, "source": "breakdown"})
            continue
        fails = [c for c in design.checks if c.id.startswith("SEL-") and not c.ok and c.severity == "error"
                 and (c.message.startswith(s["name"]) or s["name"].upper().replace(" ", "-")[:10] in c.id)]
        # a placeholder no listing proved ("generic, unverified: any joint servo ...") does not do the job
        real = [p for p in s["parts"] if not str(p.get("name", "")).startswith("generic")]
        has_parts = bool(real) and len(real) == len(s["parts"])
        rows.append({"id": f"FUNC-{s['name'].upper().replace(' ', '-')[:20]}", "label": f"Function: {s['name']}",
                     "words": s["purpose"], "rule": "a part that does it, passing its checks",
                     "measured": ", ".join(p["name"] for p in s["parts"][:2]) or "none", "unit": "",
                     "by": s["block"], "ok": has_parts and not fails, "source": "breakdown"})
    return rows


def _flag(f, design, subs, info):
    parts = [p for s in subs for p in s["parts"]]
    has = lambda w: any(w in (p["id"] + " " + p["name"]).lower() for p in parts)
    ctrl = next((s.get("record") for s in subs if s["block"] == "controller"), None) or {}
    sp = ctrl.get("specs") or {}
    if f == "wifi":
        return bool(sp.get("wifi")), f"controller {ctrl.get('name', '-')} has Wi-Fi" if sp.get("wifi") else "no Wi-Fi"
    if f == "bluetooth":
        return bool(sp.get("ble")), "controller Bluetooth"
    if f == "battery" or f == "handheld":
        b = any("battery" in str(p.get("family", "")) and "charger" not in str(p.get("family", ""))
                for p in parts) or not any(s["loads"] for s in subs)
        return b, "battery in the bill" if b else "no battery"
    if f == "display":
        return any(p["family"] == "display" for p in parts), "display module"
    if f == "logging":
        return bool(sp.get("wifi")) or has("microsd"), "readings sent over Wi-Fi" if sp.get("wifi") else "microSD card"
    if f == "alert":
        return bool(sp.get("wifi")) or any(p["family"] == "audio" for p in parts), "phone message over Wi-Fi or a buzzer"
    if f == "outdoor":
        mat = info.get("layout", {}).get("material")
        return mat in ("petg", "asa"), f"enclosure in {str(mat).upper()} (PLA softens in sun)"
    if f == "wall":
        ok = info.get("layout", {}).get("mount") == "wall" or any(p["name"] == "bracket" for p in info.get("parts", []))
        return ok, "wall tabs or the wall bracket"
    if f == "quiet":
        return has("tmc") or not any(l.get("motor") for s in subs for l in s["loads"]), "silent stepper driver"
    if f == "automatic" or f == "standalone":
        return bool(ctrl), "controller runs it without a computer"
    if f == "waterproof":
        return False, "no waterproof rating is worked out"
    if f == "app":
        return bool(sp.get("wifi") or sp.get("ble")), "radio for a phone"
    if f == "solar":
        return any("solar" in p["name"].lower() for p in parts), "solar panel"
    if f == "usb_c":
        port = str(sp.get("usb") or "").lower()
        named = next((p["name"] for p in parts if re.search(r"\busb[- ]?c\b|type[- ]?c\b", p["name"], re.I)), None)
        if port == "usb-c":
            return True, f"controller {ctrl.get('name', '-')} takes power on its USB-C port"
        if named:
            return True, f"{named} has the USB-C input"
        return False, f"the power input is {port or 'not stated'}, not USB-C"
    return False, "not measured"
