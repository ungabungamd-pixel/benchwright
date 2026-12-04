"""The lift function: a build that holds itself up in the air with its own rotors.

It goes through the same stages as every other block. Calculators turn the request (payload, flight time) into
requirement sets; the picker turns each set into a specific listing with proof; calculators then check the picked
parts' own stated values (kv, winding resistance, idle current, capacity, C rating, masses) and the all-up mass is
closed from the listings' stated masses. Rules come from benchwright/rules/lift.json and firmware.json.

Propeller size and pack voltage are not chosen by a rule of thumb: each standard propeller class and pack voltage is
designed in turn, and the one that passes every check at the lowest cost is kept.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from ...picker import Req, ReqSet
from ...picker import extract as X
from ...picker.pick import proven
from ..ledger import CalcFailed

RULES = Path(__file__).resolve().parents[2] / "rules"
G = 9.80665


def rules() -> dict:
    return json.loads((RULES / "lift.json").read_text(encoding="utf-8"))


def firmware_table() -> dict:
    return json.loads((RULES / "firmware.json").read_text(encoding="utf-8"))


def _v(r: dict, k: str):
    return r[k]["value"]


def _num(specs: dict, *keys) -> float | None:
    for k in keys:
        v = X.number(specs.get(k))
        if v:
            return max(v) if k.startswith("current") else v[0]
    return None


def needed_caps(subs: list[dict], text: str) -> tuple[set, str]:
    caps = {"stabilise"}
    blocks = {s["block"] for s in subs}
    if "navigation" in blocks:
        caps |= {"position_hold", "return_home"}
    if "grip" in blocks:
        caps.add("gripper")
    if "rangefinding" in blocks:
        caps.add("rangefinder")
    if "video_link" in blocks:
        caps.add("osd")
    return caps, ("navigation" if caps & {"position_hold", "missions"} else "manual")


def firmwares_for(caps: set, style: str) -> list[str]:
    t = firmware_table()
    ok = [f for f, d in t["firmwares"].items() if caps <= set(d["caps"])]
    order = t["preference"][style]
    return sorted(ok, key=order.index)


def serial_needs(subs: list[dict]) -> list[str]:
    uses = []
    for s in subs:
        for need in s.get("serial", []):
            uses.append(need)
    return uses


MOTOR_CANDIDATES = 5             # motors that passed at the first mass guess, each closed on its own
MASS_PASSES = 10                 # passes of the all-up mass loop
FREE_PASSES = 3                  # passes before the mass the lift is sized for may only rise


class Lift:
    def __init__(self, ctx, sub):
        self.ctx, self.sub, self.R = ctx, sub, rules()
        if any(s.get("block") == "fpv_video" for s in getattr(ctx, "subs", None) or []):
            self.R["tw_min"] = self.R["tw_min_fpv"]     # flown by hand through goggles
        self.trace: list[dict] = []
        self.hover_w_max = None          # per motor, when the frame's largest battery sets an energy budget
        self._alts: list = []            # the next cheapest motors that passed at the first mass guess

    def calc(self, cid, inputs):
        """A calculator run while designing an option; a refusal means the option fails (it is recorded in the
        ledger, not as a failed check of the design)."""
        try:
            return self.ctx.ledger.calc(cid, inputs)
        except CalcFailed:
            return None

    # ------------------------------------------------------------------------------------------- one design
    def design(self, d_in: float, cells: int, fixed_g: float, others: dict) -> dict:
        """Design for one propeller class and pack voltage. The cheapest motor that passes at the first mass guess may
        not close the design (a heavy motor raises the all-up mass past what it lifts; an inefficient one needs more
        battery than the frame takes), so the design is closed once with the motor re-picked each pass, then once
        with each of the next cheapest motors that passed held fixed, and the cheapest design that closes is kept."""
        first = self._close(d_in, cells, fixed_g, others)
        outs = [first]
        if first["fails"]:
            for alt in list(self._alts)[:MOTOR_CANDIDATES]:
                o = self._close(d_in, cells, fixed_g, others, motor_fixed=alt)
                outs.append(o)
                self.ctx.ledger.emit("note", msg=f"lift: {d_in:g} in on {cells}S with {alt.listing.get('title', '')[:50]}"
                                                 f": " + ("closes" if not o["fails"] else o["fails"][0][:100]))
        closing = [o for o in outs if not o["fails"]]
        best = min(closing, key=lambda o: o.get("cost") or 1e9) if closing else outs[0]
        # sized for well above what its parts weigh: close once more from just above the real mass, with the same
        # motor, and keep it when it also closes and costs less (a smaller battery, a lighter frame)
        sized, real = best["numbers"].get("sized_for_g"), best["numbers"].get("auw_g")
        if closing and sized and real and sized > real * 1.1 and best["picks"].get("motor") is not None:
            lighter = self._close(d_in, cells, fixed_g, others, motor_fixed=best["picks"]["motor"], seed_g=real * 1.05,
                                  free=0)
            if not lighter["fails"] and (lighter.get("cost") or 1e9) <= (best.get("cost") or 1e9):
                self.ctx.ledger.emit("note", msg=f"lift: {d_in:g} in on {cells}S sized again for "
                                                 f"{lighter['numbers'].get('sized_for_g') or lighter['numbers']['auw_g']:.0f} g "
                                                 f"instead of {sized:.0f} g: ${lighter['cost']:.2f} against ${best['cost']:.2f}")
                best = lighter
        best["numbers"]["motors_tried"] = len(outs)
        return self.within_frame_battery(best, d_in, cells, fixed_g, others, best["V"], self.ctx.spec.value("runtime_h"))

    def _close(self, d_in: float, cells: int, fixed_g: float, others: dict, motor_fixed=None, seed_g=None,
               free: int | None = None) -> dict:
        """Pick every lift part, close the all-up mass, check thrust, current and flight time with the picked parts'
        own values. With motor_fixed, that motor is kept through every pass."""
        R, ctx = self.R, self.ctx
        V = cells * _v(R, "cell_nominal_v")
        tw, n_rot = _v(R, "tw_min"), _v(R, "rotors")
        t_need_h = ctx.spec.value("runtime_h") or None
        out = {"d_in": d_in, "cells": cells, "V": V, "picks": {}, "fails": [], "numbers": {}}
        D = d_in * 0.0254
        plan = self.calc("power_motors.propeller_static_coefficients",
                         {"diameter": f"{d_in} in", "pitch": f"{_v(R, 'plan_pitch_ratio') * d_in} in", "blades": 2})
        if not plan:
            out["fails"].append("no propeller data for this size")
            return out
        free = FREE_PASSES if free is None else free
        auw_g = seed_g or fixed_g + 400.0 * (d_in / 7.0)  # a seed for the mass loop only; the result is the picks'
        prev = None
        others_g = auw_g * 0.85                            # all-up mass without the motors (seed; then from picks)
        for loop in range(MASS_PASSES):
            w = auw_g / 1000.0 * G
            t_h, t_max = w / n_rot, tw * w / n_rot
            n_max = math.sqrt(t_max / (plan["ct_low"] * 1.225 * D ** 4))
            kv_ideal = n_max * 60.0 / V
            if motor_fixed is not None:
                motor = motor_fixed
            else:
                motor = self.pick_motor(d_in, cells, V, kv_ideal, t_max, plan, others_g)
                if loop == 0:
                    self._alts = list(getattr(motor, "alternates", []) or [])
            prop = self.pick_prop(d_in)
            out["picks"].update({"motor": motor, "propeller": prop})
            if not motor.listing or not prop.listing:
                for role, pk in (("motor", motor), ("propeller", prop)):
                    if not pk.listing:
                        out["fails"].append(f"{role}: " + "; ".join(pk.notes)[:300])
                return out
            # the bought propeller's own pitch, conservative coefficients
            pitch = proven(prop, "pitch_in") or _v(R, "plan_pitch_ratio") * d_in
            cf = self.calc("power_motors.propeller_static_coefficients",
                           {"diameter": f"{d_in} in", "pitch": f"{pitch} in", "blades": 2})
            kv, rm, i0 = proven(motor, "kv"), proven(motor, "resistance_ohm"), proven(motor, "no_load_current_a")
            full = self.calc("power_motors.motor_propeller_operating_point",
                             {"kv": f"{kv} rpm/V", "resistance": f"{rm} ohm", "no_load_current": f"{i0} A",
                              "voltage": f"{V} V", "diameter": f"{d_in} in", "ct": cf["ct_low"], "cp": cf["cp_high"]})
            hover = self.calc("power_motors.motor_propeller_operating_point",
                              {"kv": f"{kv} rpm/V", "resistance": f"{rm} ohm", "no_load_current": f"{i0} A",
                               "voltage": f"{V} V", "diameter": f"{d_in} in", "ct": cf["ct_low"],
                               "cp": cf["cp_high"], "thrust": f"{t_h} N"})
            if not full or not hover:
                out["fails"].append("the motor cannot hover this mass on this propeller")
                return out
            i_full = full["current"]
            p_batt = n_rot * hover["input_power"] / _v(R, "esc_efficiency") + _v(R, "avionics_w")
            i_peak = n_rot * i_full / _v(R, "esc_efficiency") + _v(R, "avionics_w") / V
            need_ah = p_batt * (t_need_h or 0.1) / (V * _v(R, "usable_fraction"))
            bat = self.pick_battery(cells, need_ah, i_peak)
            esc = self.pick_esc(cells, i_full)
            frame = self.pick_frame(d_in, auw_g, bat)
            fc = self.pick_fc(cells, esc)
            out["picks"].update({"flight battery": bat, "speed controller": esc, "frame": frame,
                                 "flight controller": fc})
            fit_fails = self.fit(out["picks"])
            masses, mass_fails = {}, []
            for role, pk in out["picks"].items():
                m = _mass(pk)
                if m is None:
                    if any(r["key"] == "mass_g" for r in pk.reqset["reqs"]):
                        mass_fails.append(f"{role}: mass not stated")
                    m = 0.0
                n = {"motor": n_rot, "propeller": n_rot}.get(role, 1)
                masses[role] = m * n / max(1, _per_listing(pk, role, n))
            new_auw = fixed_g + sum(masses.values()) + _v(R, "hardware_g")
            others_g = new_auw - masses.get("motor", 0.0)
            out["numbers"].update({"auw_g": round(new_auw, 1), "masses_g": {k: round(v, 1) for k, v in masses.items()},
                                   "hover_thrust_n": round(t_h, 3), "max_thrust_need_n": round(t_max, 3),
                                   "full_thrust_n": round(full["thrust"], 3), "full_current_a": round(i_full, 2),
                                   "hover_throttle": round(hover["throttle"], 3), "battery_power_w": round(p_batt, 1),
                                   "peak_current_a": round(i_peak, 1), "pitch_in": pitch, "kv": kv,
                                   "ct_low": round(cf["ct_low"], 4), "cp_high": round(cf["cp_high"], 4)})
            tol = _v(R, "mass_tolerance")
            if prev is not None and abs(new_auw - prev) / prev < tol:
                auw_g = new_auw
                break
            # parts come in steps (a pack size, a frame), so the mass can swing between two sets of parts; after
            # FREE_PASSES the mass the lift is sized for only rises, and the design closes once its parts weigh no
            # more than it: every check then runs at a mass at least the real one
            if loop >= free and new_auw <= auw_g * (1 + tol):
                out["numbers"]["sized_for_g"] = round(auw_g, 1)
                break
            prev, auw_g = new_auw, (new_auw if loop < free else max(new_auw, auw_g))
        else:
            # every number above was computed for the mass the pass started from; if the mass never settled, they
            # do not describe the parts picked, so the option fails rather than report them
            mass_fails.append(f"the all-up mass did not settle in {MASS_PASSES} passes (last {prev:.0f} g)")
        out["fails"] = list(dict.fromkeys(out["fails"] + mass_fails + fit_fails))      # the last mass pass only
        self.final_checks(out, auw_g, V, t_need_h)
        return out

    def within_frame_battery(self, out, d_in, cells, fixed_g, others, V, t_need_h):
        """When the battery the flight needs is larger than the frame takes, design once more with motors efficient
        enough at hover for the frame's largest battery to last the flight: the energy budget is that battery's
        usable energy over the flight time, less the avionics, through the speed controllers, shared by the rotors."""
        from . import compat
        frame = out["picks"].get("frame")
        if self.hover_w_max is not None or not t_need_h or frame is None or \
                not any("frame is made to take" in f for f in out["fails"]):
            return out
        caps = [x for x in compat.values(frame, "battery_max_mah") if isinstance(x, (int, float))]
        if not caps:
            return out
        R = self.R
        e_wh = max(caps) / 1000.0 * V * _v(R, "usable_fraction")
        w = (e_wh / t_need_h - _v(R, "avionics_w")) * _v(R, "esc_efficiency") / _v(R, "rotors")
        if w <= 0:
            return out
        self.ctx.ledger.emit("note", msg=f"lift: {d_in:g} in on {cells}S: the frame takes up to {max(caps):g} mAh; "
                                         f"designing again with motors that hover on {w:.0f} W or less each")
        self.hover_w_max = w
        try:
            again = self.design(d_in, cells, fixed_g, others)
        finally:
            self.hover_w_max = None
        return again if len(again["fails"]) <= len(out["fails"]) else out

    def fit(self, picks: dict) -> list[str]:
        """The lift's parts must fit each other (rules/compat.json): a part that does not is bought again to fit,
        or an adapter is added, before its mass goes into the loop."""
        from . import compat
        picks.pop("adapter", None)
        slots = [{"role": r, "pk": p, "sub": self.sub, "set": (lambda new, r=r: picks.__setitem__(r, new)),
                  "add": (lambda p: picks.__setitem__("adapter", p))} for r, p in picks.items()]
        return [f"{f['a']} and {f['b']}: {f['what']} ({f['note']})" for f in compat.fit(self.ctx, slots)
                if f["status"] == "does not fit"]

    def final_checks(self, out, auw_g, V, t_need_h):
        R, n = self.R, out["numbers"]
        tw = self.calc("power_motors.multirotor_thrust_to_weight",
                       {"mass": f"{auw_g / 1000} kg", "rotors": _v(R, "rotors"),
                        "max_thrust_per_rotor": f"{n['full_thrust_n']} N", "target_ratio": _v(R, "tw_min")})
        if tw:
            n["thrust_to_weight"] = round(tw["thrust_to_weight"], 3)
            if tw["thrust_to_weight"] < _v(R, "tw_min"):
                out["fails"].append(f"thrust-to-weight {tw['thrust_to_weight']:.2f} below {_v(R, 'tw_min')}")
        bat = out["picks"].get("flight battery")
        if bat is not None and bat.listing:
            cap = proven(bat, "capacity_mah")
            rt = self.calc("power_motors.battery_runtime_power",
                           {"voltage": f"{V} V", "capacity": f"{cap / 1000} Ah", "load_power": f"{n['battery_power_w']} W",
                            "usable_fraction": _v(R, "usable_fraction")})
            if rt:
                n["flight_time_min"] = round(rt["runtime"] * 60, 1)
                if t_need_h and rt["runtime"] < t_need_h:
                    out["fails"].append(f"flight time {rt['runtime'] * 60:.1f} min below {t_need_h * 60:g} min")
            c = proven(bat, "c_rating")
            if c and cap:
                cr = self.calc("power_motors.battery_c_rate", {"capacity": f"{cap / 1000} Ah",
                                                               "current": f"{n['peak_current_a']} A"})
                if cr:
                    n["peak_c_rate"] = round(cr["c_rate"], 2)
                    if cr["c_rate"] > c:
                        out["fails"].append(f"peak draw {cr['c_rate']:.1f} C above the pack's {c:g} C")
        for role, pk in out["picks"].items():
            if pk.status != "verified":
                out["fails"].append(f"{role}: " + ("; ".join(pk.notes)[:300] or "no listing proved every requirement"))
        gap = self.calc("power_motors.rotor_tip_clearance",
                        {"rotors": _v(R, "rotors"), "propeller_diameter": f"{out['d_in']} in",
                         "gap": f"{_v(R, 'tip_gap_fraction') * out['d_in']} in"})
        if gap:
            n["min_wheelbase_mm"] = round(gap["min_circle_diameter"] * 1000, 1)
        out["cost"] = round(sum(pk.total or 0 for pk in out["picks"].values()), 2)

    # ------------------------------------------------------------------------------------------- requirement sets
    def pick_motor(self, d_in, cells, V, kv_ideal, t_max, plan, others_g):
        # at least the kv that reaches the thrust with no losses; a higher kv gives more thrust and more current, and
        # the current check against the motor's own rating is what bounds it (3x keeps the search on relevant motors)
        lo, hi = kv_ideal, kv_ideal * 3.0
        kvq = round(kv_ideal * 1.7, -2)                     # queries in round steps, so the mass loop reuses them
        rs = ReqSet("motor", f"{d_in:g} inch brushless motor {kvq:.0f}kv",
                    [Req("kv", "between", [round(lo), round(hi)], "rpm/V",
                         "the speed this propeller must reach for the thrust the build needs at this pack voltage",
                         "power_motors.propeller_static_coefficients"),
                     Req("cells_max", ">=", cells, "S", f"rated for the {cells}S pack", "rules/lift.json cells"),
                     Req("resistance_ohm", "<=", 1.0, "ohm", "its winding resistance is needed to check thrust and "
                         "current", "power_motors.motor_propeller_operating_point"),
                     Req("no_load_current_a", "<=", 10, "A", "its idle current is needed to check thrust and current",
                         "power_motors.motor_propeller_operating_point"),
                     Req("mass_g", ">=", 1, "g", "its mass goes into the all-up mass", "mass loop")],
                    qty=_v(self.R, "rotors"), does="spins a propeller; four of them hold the build up and steer it",
                    alt_queries=[f"{kvq:.0f}kv brushless motor {cells}S",
                                 f"{round(kv_ideal * 1.3, -2):.0f}kv brushless motor",
                                 f"{round(kv_ideal * 2.2, -2):.0f}kv brushless motor",
                                 f"brushless drone motor {d_in:g} inch prop"])
        R = self.R

        def extra(L, specs):
            kv, rm, i0 = _num(specs, "kv"), _num(specs, "resistance_ohm"), _num(specs, "no_load_current_a")
            imax = _num(specs, "current_burst_a", "current_a", "current_cont_a")
            if not (kv and rm and i0 is not None) or rm > 1.0:      # a listing's mis-stated resistance fails above
                return []
            m_each = (X.number(specs.get("mass_g")) or [None])[0]
            # the motor lifts its own weight too: the thrust needed includes this motor's stated mass
            need = (_v(R, "tw_min") * (others_g + _v(R, "rotors") * m_each) / 1000.0 * G / _v(R, "rotors")
                    if m_each else t_max)
            # a listing sold in several kv variants passes on the first variant that meets thrust and current
            listed = X.number(specs.get("kv"))
            kvs = [x for x in listed if lo <= x <= hi] or [kv]
            r = None
            for k in kvs:
                r = self.calc("power_motors.motor_propeller_operating_point",
                              {"kv": f"{k} rpm/V", "resistance": f"{rm} ohm", "no_load_current": f"{i0} A",
                               "voltage": f"{V} V", "diameter": f"{d_in} in", "ct": plan["ct_low"],
                               "cp": plan["cp_high"]})
                if r and r["thrust"] >= need and imax is not None and r["current"] <= imax:
                    break
            rows = [{"req": f"thrust at full throttle >= {need:.2f} N (with this motor's own mass)", "key": "thrust",
                     "must": True,
                     "ok": bool(r and r["thrust"] >= need), "value": f"{r['thrust']:.2f} N" if r else "not computed",
                     "field": "engcalc power_motors.motor_propeller_operating_point", "text": "", "listing": L.url,
                     "why": R["tw_min"]["why"], "by": "rules/lift.json tw_min",
                     # several kv values on one listing are variants: name the one to buy even when only one of
                     # them is in range ("500KV 700KV 1000KV" with 700 the only fit)
                     "variant": k if len(set(listed)) > 1 else None}]
            if r:
                rows.append({"req": "current at full throttle within the motor's rating", "key": "current",
                             "must": True, "ok": imax is not None and r["current"] <= imax,
                             "value": f"{r['current']:.1f} A vs " + (f"{imax:g} A" if imax else "not stated"),
                             "field": "engcalc power_motors.motor_propeller_operating_point", "text": "",
                             "listing": L.url, "why": "the motor must not be driven past its stated current",
                             "by": "listing"})
            if r and self.hover_w_max is not None:
                t_h = t_max / _v(R, "tw_min")
                h = self.calc("power_motors.motor_propeller_operating_point",
                              {"kv": f"{k} rpm/V", "resistance": f"{rm} ohm", "no_load_current": f"{i0} A",
                               "voltage": f"{V} V", "diameter": f"{d_in} in", "ct": plan["ct_low"],
                               "cp": plan["cp_high"], "thrust": f"{t_h} N"})
                rows.append({"req": f"hover power <= {self.hover_w_max:.0f} W", "key": "hover_power", "must": True,
                             "ok": bool(h and h["input_power"] <= self.hover_w_max),
                             "value": f"{h['input_power']:.0f} W" if h else "not computed",
                             "field": "engcalc power_motors.motor_propeller_operating_point", "text": "",
                             "listing": L.url, "why": "efficient enough that the largest battery the frame takes "
                             "lasts the flight", "by": "power_motors.battery_runtime_power"})
            return rows
        pk = chosen_variant(self.ctx.buy(self.sub, rs, extra, alternates=MOTOR_CANDIDATES))
        pk.alternates = [chosen_variant(a) for a in (getattr(pk, "alternates", None) or [])]
        return pk

    def pick_prop(self, d_in):
        lo, hi = _v(self.R, "pitch_ratio_range")
        p = round(_v(self.R, "plan_pitch_ratio") * d_in, 1)
        rs = ReqSet("propeller", f"{d_in:g}x{p:g} drone propeller",
                    [Req("diameter_in", "==", d_in, "in", "the size every thrust check was run for", "lift design"),
                     Req("pitch_in", "between", [round(lo * d_in, 2), round(hi * d_in, 2)], "in",
                         "inside the measured propeller data the thrust checks use",
                         "power_motors.propeller_static_coefficients"),
                     Req("rotation", "has_all", ["cw", "ccw"], "", "half the rotors spin each way so their torques "
                         "cancel and the build can hold its heading: the set must have both directions",
                         "Leishman, Principles of Helicopter Aerodynamics 2e, Ch. 1 (multirotor yaw control)"),
                     Req("blades", "in", [2], "", "two blades: the measured data is for two-blade propellers",
                         "power_motors.propeller_static_coefficients", must=False),
                     Req("mass_g", ">=", 0.1, "g", "its mass goes into the all-up mass", "mass loop")],
                    qty=_v(self.R, "rotors"), does="turns motor power into thrust",
                    alt_queries=[f"{int(d_in):d}{int(round(p * 10)) if p < 10 else int(p)} multirotor propeller",
                                 f"{d_in:g} inch drone propellers CW CCW"])

        def extra(L, specs):
            b = X.number(specs.get("blades"))
            if b and b[0] != 2:
                return [{"req": "two blades", "key": "blades", "must": True, "ok": False, "value": f"{b[0]:g} blades",
                         "field": "title", "text": "", "listing": L.url, "why": "the thrust data is for two blades",
                         "by": "power_motors.propeller_static_coefficients"}]
            return []
        return self.ctx.buy(self.sub, rs, extra)

    def pick_battery(self, cells, need_ah, i_peak):
        mah = math.ceil(need_ah * 1000 / 500) * 500
        rs = ReqSet("flight battery", f"{cells}S {mah}mAh lipo battery",
                    [Req("cells_min", "==", cells, "S", f"the {cells}S pack every motor check used", "lift design"),
                     Req("cells_max", "==", cells, "S", f"the {cells}S pack every motor check used", "lift design"),
                     Req("capacity_mah", ">=", round(need_ah * 1000), "mAh",
                         "enough energy for the flight time asked, landing with the reserve",
                         "power_motors.battery_runtime_power"),
                     Req("c_rating", ">=", 1, "C", "its discharge rating is needed to check the peak current", "listing"),
                     Req("connector", "has_any", ["xt60", "xt90", "xt30", "ec5"], "", "the main power connector",
                         "listing"),
                     Req("mass_g", ">=", 1, "g", "its mass goes into the all-up mass", "mass loop")],
                    qty=1, does="stores the energy for the flight",
                    alt_queries=[f"{cells}S lipo XT60 {mah}mAh", f"{cells}S {mah + 500}mAh lipo"])

        def extra(L, specs):
            cap, c = _num(specs, "capacity_mah"), _num(specs, "c_rating")
            if not (cap and c):
                return []
            ok = c * cap / 1000 >= i_peak
            return [{"req": f"C rating x capacity >= peak current {i_peak:.1f} A", "key": "peak_current", "must": True,
                     "ok": ok, "value": f"{c * cap / 1000:.0f} A", "field": "c_rating x capacity_mah", "text": "",
                     "listing": L.url, "why": "the pack must deliver full throttle on every motor",
                     "by": "power_motors.battery_c_rate"}]
        return self.ctx.buy(self.sub, rs, extra)

    def pick_esc(self, cells, i_full):
        amps = max(20, math.ceil(i_full / 10) * 10)
        rs = ReqSet("speed controller", f"4in1 ESC {amps}A {cells}S",
                    [Req("form", "has_any", ["4in1"], "", "one board drives all four motors", "rules/lift.json rotors"),
                     Req("current_a", ">=", round(i_full, 1), "A", "each motor's current at full throttle",
                         "power_motors.motor_propeller_operating_point"),
                     Req("cells_max", ">=", cells, "S", f"rated for the {cells}S pack", "lift design"),
                     Req("mount_mm", "in", [20.0, 30.5], "mm", "a standard stack the flight controller mounts on",
                         "listing"),
                     Req("mass_g", ">=", 1, "g", "its mass goes into the all-up mass", "mass loop", must=False)],
                    qty=1, does="switches the battery current to each motor at the speed the flight controller asks",
                    alt_queries=[f"4 in 1 ESC {cells}S 30.5x30.5", f"4in1 ESC {amps + 10}A"])
        return self.ctx.buy(self.sub, rs)

    def pick_frame(self, d_in, auw_g, bat=None):
        rs = ReqSet("frame", f"{d_in:g} inch drone frame kit carbon",
                    [Req("max_prop_in", "between", [d_in, round(d_in * 1.5, 1)], "in",
                         "the propellers must fit with clearance, on a frame made for this size (a much larger frame "
                         "carries its own extra mass and arm length for nothing)", "lift design"),
                     Req("mass_g", ">=", 1, "g", "its mass goes into the all-up mass", "mass loop")],
                    qty=1, does="holds the motors at the right spacing and carries every other part",
                    # frames made to carry a load (long-range, payload) are the ones that state what they carry
                    alt_queries=[f"{d_in:g} inch long range frame", f"{d_in:g} inch drone frame payload",
                                 f"{d_in:g} inch quadcopter frame", f"{d_in:g} inch FPV frame"])

        def extra(L, specs):
            # what carries the build must say what it can carry (rules/lift.json frame_capacity), and every weight
            # limit it states must hold: the all-up mass within its take-off weight or class, everything it carries
            # within its payload. The largest battery it takes is a fit between two parts, checked with the others
            # (rules/compat.json battery-in-frame), where the battery can be bought again to fit
            def first(k):
                ns = X.number(specs.get(k))
                return min(ns) if ns else None                           # a weight limit stated twice: the smaller
            fm = first("mass_g") or 0.0
            limits = [("max_takeoff_g", "all-up mass", auw_g, "its stated maximum take-off weight"),
                      ("weight_class_g", "all-up mass", auw_g, "its stated weight class"),
                      ("max_payload_g", "everything it carries", auw_g - fm, "its stated payload")]
            rows = []
            for key, what, need, said in limits:
                cap = first(key)
                if cap is None:
                    continue
                v = specs[key]
                rows.append({"req": f"{what} {need:.0f} g within {said}", "key": key, "must": True,
                             "ok": need <= cap, "value": f"{cap:g} g", "field": v.field, "text": v.text,
                             "listing": v.listing or L.url, "why": "a frame is made to carry what its maker states, "
                             "and no more", "by": "rules/lift.json frame_capacity"})
            if not rows and specs.get("battery_max_mah") is not None:
                v = specs["battery_max_mah"]
                top = max(X.number(v))
                rows.append({"req": "states the largest battery it takes", "key": "battery_max_mah", "must": True,
                             "ok": True, "value": f"{top:g} mAh", "field": v.field, "text": v.text,
                             "listing": v.listing or L.url, "why": "the battery is fitted to it with the other parts",
                             "by": "rules/lift.json frame_capacity"})
            if not rows:
                rows.append({"req": "states what it can carry (take-off weight, weight class, payload or battery)",
                             "key": "frame_capacity", "must": True, "ok": False, "value": "not stated",
                             "field": "", "text": "", "listing": L.url,
                             "why": "with no stated limit nothing shows the frame can carry this build",
                             "by": "rules/lift.json frame_capacity"})
            return rows
        return self.ctx.buy(self.sub, rs, extra)

    def pick_fc(self, cells, esc):
        caps, style = needed_caps(self.ctx.subs, self.ctx.spec.request)
        fws = firmwares_for(caps, style)
        uses = serial_needs(self.ctx.subs)
        mount = (X.number(X.read(_L(esc.listing)).get("mount_mm")) if esc.listing else []) or [30.5, 20.0]
        fw = fws[0] if fws else "ardupilot"
        rs = ReqSet("flight controller", f"{fw} flight controller {mount[0]:g}x{mount[0]:g}",
                    [Req("firmware", "has_any", fws, "", "it must run a firmware that can " + ", ".join(sorted(caps)),
                         "rules/firmware.json"),
                     Req("uarts", ">=", max(1, len(uses)), "", f"{len(uses)} serial ports: " + ", ".join(uses)
                         if uses else "a serial port for the radio receiver", "serial needs of the other parts"),
                     Req("mount_mm", "in", mount, "mm", "mounts on the speed controller's stack", "speed controller"),
                     Req("cells_max", ">=", cells, "S", f"powered from the {cells}S pack", "lift design"),
                     Req("mass_g", ">=", 0.1, "g", "its mass goes into the all-up mass", "mass loop", must=False)],
                    qty=1, does="keeps the build level and flies it, reading the radio and sensors")
        self.sub["firmware_choice"] = {"needs": sorted(caps), "candidates": fws}
        return self.ctx.buy(self.sub, rs)


def chosen_variant(pk):
    """A motor sold in several kv variants: the variant its thrust and current checks passed on is the one every
    later calculation uses and the one the parts list says to choose."""
    k = next((r.get("variant") for r in pk.proof if r.get("key") == "thrust" and r.get("variant")), None)
    if k is None:
        return pk
    for r in pk.proof:
        if r.get("key") == "kv":
            r["num"] = k
            r["value"] = f"choose the {k:g} option"
    pk.notes = [n for n in pk.notes if not n.startswith("kv: choose the")] + [f"kv: choose the {k:g} option"]
    return pk


def _L(d: dict):
    from ...picker import Listing
    return Listing.from_dict(d)


def _mass(pk) -> float | None:
    if not pk or not pk.listing:
        return None
    return proven(pk, "mass_g")


def _per_listing(pk, role, n) -> int:
    """How many of the part one listing's stated mass covers: a 4-pack's weight is often per motor; take the stated
    weight as one unit unless the listing says it is the set's weight."""
    return 1 if role not in ("propeller",) else 1


def size_lift(ctx, sub) -> None:
    R = rules()
    # what it carries: the payload and every part on board; a part used on the ground (the handheld transmitter,
    # the goggles, the charger) is not lifted
    fixed_g = 1000.0 * (ctx.spec.value("load_kg") or 0.0) + sum(
        (p.get("mass_g") or 0) * p["qty"] for s in ctx.subs if s is not sub for p in s["parts"] if not p.get("to_run"))
    lift = Lift(ctx, sub)
    tried = []
    # every option is explored on every shop: a motor's kv and cell rating are often stated at only one of them, and
    # a design that closes only on what one shop states fails whenever that shop's listings change
    every = ctx.picker.sources if ctx.picker is not None else None
    for d_in in _v(R, "prop_sizes_in"):
        for cells in _v(R, "cells"):
            ctx.ledger.emit("note", msg=f"lift: designing for {d_in:g} in propellers on {cells}S")
            tried.append(lift.design(d_in, cells, fixed_g, {}))
            r = tried[-1]
            ctx.ledger.emit("note", msg=f"lift: {d_in:g} in on {cells}S: " + (
                f"passes, ${r.get('cost', 0):.2f}" if not r["fails"] else "fails: " + "; ".join(r["fails"])[:400]))
    ok = [r for r in tried if not r["fails"]]
    best = min(ok, key=lambda r: (r.get("cost", 1e9), r["d_in"], r["cells"])) if ok else \
        min(tried, key=lambda r: (len(r["fails"]), r.get("cost", 1e9), r["d_in"], r["cells"]))
    if every and len(every) > 1:                      # the chosen option, compared across every source
        ctx.pick_sources = None
        ctx.picker.proof_sources = every              # and a missing spec may be proved on any of them
        ctx.ledger.emit("note", msg=f"lift: comparing {best['d_in']:g} in on {best['cells']}S across every shop")
        again = lift.design(best["d_in"], best["cells"], fixed_g, {})
        ctx.picker.proof_sources = None
        if not again["fails"] or len(again["fails"]) <= len(best["fails"]):
            best = again
    from .select import add_pick
    for role, pk in best["picks"].items():
        add_pick(ctx, sub, pk)
    # needs to operate: a LiPo flight battery needs a balance charger for its cell count
    cells = best["cells"]
    ch = ReqSet("battery charger", f"lipo balance charger {cells}S",
                [Req("chemistry", "has_any", ["lipo", "lihv"], "", "charges the flight battery's chemistry", "battery"),
                 Req("cells_max", ">=", cells, "S", f"balances a {cells}S pack cell by cell", "battery")],
                qty=1, does=f"charges the {cells}S flight battery (needed to use it)",
                alt_queries=[f"{cells}S lipo charger balance", "lipo battery charger balance"])
    add_pick(ctx, sub, ctx.buy(sub, ch), to_run=True)
    sub["numbers"].update(best["numbers"] | {"propeller_in": best["d_in"], "cells": best["cells"],
                                             "pack_voltage_v": best["V"], "lift_cost_usd": best.get("cost")})
    sub["lift_options"] = [{"propeller_in": r["d_in"], "cells": r["cells"], "cost": r.get("cost"),
                            "fails": r["fails"]} for r in tried]
    tag = "LIFT"
    if best["fails"]:
        for f in best["fails"]:
            ctx.design.check(f"SEL-{tag}", False, f"{sub['name']}: {f}", "selection")
    else:
        n = best["numbers"]
        ctx.design.check(f"SEL-{tag}", True, f"{best['d_in']:g} in propellers on {best['cells']}S: thrust-to-weight "
                         f"{n.get('thrust_to_weight')}, hover throttle {n.get('hover_throttle')}, flight time "
                         f"{n.get('flight_time_min')} min, all-up mass {n.get('auw_g')} g", "selection")
    ctx.lift = best
