"""Stage 3: choose the actuators, sensors, controller and power for every sub-assembly, from the requirements and
engcalc.

Each block has a sizer. A sizer works out what its sub-assembly needs (a torque, a force, a resolution, a runtime)
with engcalc calculators recorded in the ledger, screens every catalog part of the right family against that need,
and takes the cheapest part that passes. Every value a sizer had to assume (no request words and no catalog value
for it) is recorded with its reason and shown in the report. A part whose page gave no value for something a check
needs fails that check ("not shown"); it is never guessed into a pass.

The controller and power are chosen last, from what everything else needs: the pins and buses, the radio, the
rails, and the current budget against the runtime asked for.
"""
from __future__ import annotations

import math
import re

from ..ledger import CalcFailed
from . import catalog as K
from . import learned as LR

G = 9.80665


# ------------------------------------------------------------------------------------------------ shared helpers
# a sizer's default name -> (block, the planner argument that replaces it, scale from the argument's unit)
ALIASES = {
    "rotary_load_kg": ("rotary_axis", "load_kg", 1), "object_mm": ("rotary_axis", "object_mm", 1),
    "view_step_deg": ("rotary_axis", "view_step_deg", 1), "rotary_rpm": ("rotary_axis", "rpm", 1),
    "rotary_accel_s": ("rotary_axis", "accel_s", 1),
    "travel_mm": ("linear_axis", "travel_mm", 1), "linear_load_kg": ("linear_axis", "load_kg", 1),
    "linear_speed": ("linear_axis", "speed_mps", 1), "linear_accel": ("linear_axis", "accel_mps2", 1),
    "vehicle_mass_kg": ("wheel_drive", "mass_kg", 1), "vehicle_speed": ("wheel_drive", "speed_mps", 1),
    "wheel_d_m": ("wheel_drive", "wheel_d_mm", 0.001),
    "servo_arm_m": ("positioner", "arm_mm", 0.001), "servo_load_kg": ("positioner", "load_kg", 1),
    "capacity_kg": ("weighing", "capacity_kg", 1), "resolution_g": ("weighing", "resolution_g", 1),
    "platform_mm": ("weighing", "platform_mm", 1),
    "accuracy_mm": ("imaging", "accuracy_mm", 1),
    "flow_l_min": ("fluid_pump", "flow_l_min", 1), "pump_head_m": ("fluid_pump", "head_m", 1),
    "hold_temp_c": ("heater", "hold_temp_c", 1), "room_temp_c": ("heater", "ambient_c", 1),
    "warm_object_d_mm": ("heater", "object_d_mm", 1), "warm_object_h_mm": ("heater", "object_h_mm", 1),
    "emissivity": ("heater", "emissivity", 1),
    "draw_length_m": ("elastic_launcher", "draw_length_m", 1),
    "stretch_at_full_draw": ("elastic_launcher", "stretch", 1),
    "pouch_mass_g": ("elastic_launcher", "pouch_g", 1), "ammo_mm": ("ammo", "ammo_mm", 1),
    "bracket_load_kg": ("structure", "load_kg", 1), "hook_reach_mm": ("structure", "reach_mm", 1),
    "stand_height_mm": ("structure", "height_mm", 1), "fork_sf": ("structure", "safety_factor", 1),
    "bracket_sf": ("structure", "safety_factor", 1),
    "runtime_h": ("power", "runtime_h", 1), "duty_cycle": ("power", "duty", 1),
}
class Ctx:
    def __init__(self, spec, ledger, design, llm=None, online: bool = False, lookup: bool | None = None):
        self.spec, self.ledger, self.design = spec, ledger, design
        self.llm, self.online = llm, online
        # one-time part lookups: on when online, or when a cached lookup can answer (the cache replays offline)
        self.lookup = True if lookup is None else lookup
        self.assumptions: list[dict] = []
        self.not_grounded: list[dict] = []
        self.subs: list[dict] = []
        self.picker = None                     # benchwright.picker.Picker, set by the pipeline
        self.pick_sources = None               # a subset of the picker's sources while exploring options
        self.lift = None                       # the lift design, when the build lifts itself
        self.bought: dict = {}                 # id(pick) -> how it was bought, so compat can buy it again to fit
        self.fit: list[dict] = []              # how the bought parts fit each other (compat.fit)

    def buy(self, sub: dict, rs, extra=None):
        """A specific product for a requirement set, with proof (benchwright.picker), or a generic, unverified
        pick when this run has no part lookup."""
        if self.picker is None:
            from ...picker import Pick
            return Pick(role=rs.role, reqset=rs.to_dict(), listing=None, proof=[], qty=rs.qty,
                        status="generic, unverified", notes=["no part lookup in this run"])
        rs = with_role_rules(rs)
        pk = self.picker.pick(rs, extra, self.pick_sources)
        self.bought[id(pk)] = {"pk": pk, "rs": rs, "extra": extra, "sources": self.pick_sources, "sub": sub}
        return pk

    def assume(self, key: str, value, unit: str, why: str, source: str = "") -> float:
        """A value the tool needs: the planner's argument for it when the planner gave one that passed its gate
        (params.gate), else the default here. Either way it is listed in the report with where it came from."""
        al = ALIASES.get(key)
        cur = getattr(self, "cur", None) or {}
        if key == "object_mm" and cur.get("block") == "imaging":
            al = ("imaging", "object_mm", 1)
        if al and cur.get("block") == al[0] and al[1] in (cur.get("args") or {}):
            a = cur["args"][al[1]]
            v = a["value"] * al[2] if isinstance(a["value"], (int, float)) else a["value"]
            why2 = (("the request: " + a["words"]) if a["source"] == "request" else
                    "the planner model's estimate for this project" + (f" ({a['words']})" if a["words"] else ""))
            self.assumptions = [x for x in self.assumptions if x["key"] != key] + [
                {"key": key, "value": v, "unit": unit, "why": why2, "source": "planner (" + a["source"] + ")"}]
            return v
        if not any(a["key"] == key for a in self.assumptions):
            self.assumptions.append({"key": key, "value": value, "unit": unit, "why": why, "source": source})
        return value

    def calc(self, cid: str, inputs: dict, units: dict | None = None) -> dict | None:
        try:
            return self.ledger.calc(cid, inputs, units)
        except CalcFailed as e:
            self.design.check(f"CALC-{cid.split('.')[-1].upper()[:24]}", False, f"{cid} refused its inputs: {e}",
                              "selection")
            return None

    def learned(self, fid: str, values: dict, topic: str, query: str | None = None,
                unit: str | None = None) -> float | None:
        try:
            return LR.use(self.ledger, fid, values, topic)
        except LR.NotGrounded as e:
            if (e.why == "not in the learned table" and self.online and self.llm is not None and query and unit
                    and fid not in getattr(self, "_tried", set())):
                self._tried = getattr(self, "_tried", set()) | {fid}
                try:                                  # search, extract with the model, check, then use
                    entry = LR.learn(topic, query, unit, self.llm, self.ledger)
                    return LR.use(self.ledger, entry["id"], values, topic)
                except (LR.NotGrounded, KeyError) as e2:
                    e = e2 if isinstance(e2, LR.NotGrounded) else LR.NotGrounded(topic, f"learned, but {e2}")
            self.not_grounded.append({"topic": e.topic, "why": e.why, "formula": fid})
            self.ledger.emit("not_grounded", topic=e.topic, why=e.why, formula=fid)
            return None


def with_role_rules(rs):
    """The requirement set plus what its role's listing must and must not be (rules/roles.json)."""
    import json
    from pathlib import Path
    from ...picker import Req
    roles = json.loads((Path(__file__).resolve().parents[2] / "rules" / "roles.json").read_text(encoding="utf-8"))
    r = roles["roles"].get(rs.role)
    if not r or any(q.key == "product" for q in rs.reqs):
        return rs
    rs.reqs = [Req("product", "has_any", r["is"], "", f"the listing is a {rs.role}", "rules/roles.json"),
               Req("product", "has_none", r["not"], "", f"the {rs.role} itself, not a spare, kit or accessory",
                   "rules/roles.json")] + list(rs.reqs)
    return rs


def new_sub(item: dict) -> dict:
    return {"name": item["name"], "block": item["block"], "shape": item.get("shape"), "purpose": item["purpose"],
            "params": dict(item.get("params") or {}), "args": dict(item.get("args") or {}),
            "origin": item.get("origin"), "parts": [], "numbers": {}, "loads": [], "pins": [], "inside": [],
            "notes": [], "firmware": []}


def add_part(sub: dict, role: str, p: dict, qty: float = 1, why: str = "", inside: bool | None = None) -> dict:
    moq = (p.get("specs") or {}).get("min_order_qty")
    if isinstance(moq, (int, float)) and moq > qty:
        why = (why + "; " if why else "") + f"the shop sells at least {moq:g}"
        qty = moq
    line = {"role": role, "id": p["id"], "name": p["name"], "qty": qty, "unit_price": K.price(p),
            "mass_g": p.get("mass_g"), "source": p.get("price_source") or "", "datasheet": p.get("datasheet") or "",
            "kind": "hardware" if p.get("family") in ("fastener", "hardware", "stock") else "buy",
            "dims_mm": p.get("dims_mm"), "mount_holes": p.get("mount_holes"), "family": p.get("family"),
            "why": why, "record": p}
    sub["parts"].append(line)
    if inside is None:
        inside = p.get("family") in ("controller", "sbc", "motor_driver", "adc_amp", "regulator", "charger",
                                      "battery_holder", "misc", "sensor_board")
    if inside and p.get("dims_mm"):
        sub["inside"].append(line)
    return line


def add_pick(ctx: "Ctx", sub: dict, pk, inside: bool = False, to_run: bool = False) -> dict:
    """A part line from a picker result: the specific listing (name, shop, price, link, read date) with the proof
    for every requirement, or a generic, unverified line that says what to buy and why nothing proved it."""
    from ...picker import Listing
    rs = pk.reqset
    if pk.listing:
        L = Listing.from_dict(pk.listing)
        from ...picker.pick import proven
        mass = proven(pk, "mass_g")                    # its own listing, else another listing of the same product
        rec = {"id": "pick-" + re.sub(r"[^a-z0-9]+", "-", (L.shop + " " + L.title).lower()).strip("-")[:60],
               "name": f"{L.title} ({L.shop})", "family": rs["role"], "price_usd": L.price_usd,
               "price_source": L.url, "datasheet": L.url, "mass_g": mass, "dims_mm": None, "specs": {},
               "read": L.read_at, "pick": pk.to_dict()}
        why = rs.get("does", "") + ("; " + "; ".join(pk.notes) if pk.notes else "")
        line = add_part(sub, rs["role"], rec, pk.packs, why, inside=inside)
        line["qty_used"] = rs["qty"]
    else:
        want = "; ".join(r["key"] + " " + r["op"] + " " + str(r["value"]) for r in rs["reqs"] if r.get("must", True))
        rec = {"id": "generic-" + re.sub(r"[^a-z0-9]+", "-", rs["role"].lower()), "family": "spec",
               "name": f"generic, unverified: any {rs['role']} with {want}", "price_usd": None,
               "price_source": "no listing proved every requirement", "specs": {}, "dims_mm": None,
               "pick": pk.to_dict()}
        line = add_part(sub, rs["role"], rec, rs["qty"], rs.get("does", "") + "; " + "; ".join(pk.notes),
                        inside=False)
        ctx.design.check(f"SEL-PICK-{re.sub(r'[^A-Z0-9]+', '-', rs['role'].upper())[:20]}", False,
                         f"{sub['name']}: {rs['role']}: " + "; ".join(pk.notes), "selection", severity="warn")
    line["to_run"] = to_run
    b = getattr(ctx, "bought", {}).get(id(pk))
    if b is not None:
        b.update({"line": line, "sub": sub, "inside": inside, "to_run": to_run})
    return line


def _pick(ctx: Ctx, sub: dict, cands: list[dict], test, what: str, key=None) -> dict | None:
    """Screen candidates with test(p) -> (ok, detail); the cheapest that passes. Records the screen."""
    rows = []
    for p in cands:
        try:
            ok, detail = test(p)
        except (TypeError, ValueError, KeyError, ZeroDivisionError) as e:
            ok, detail = False, f"not shown ({type(e).__name__}: a value the check needs is missing)"
        rows.append({"id": p["id"], "name": p["name"], "price_usd": K.price(p), "ok": bool(ok), "detail": detail})
    passing = [p for p, r in zip(cands, rows) if r["ok"] and K.price(p) is not None]
    sub.setdefault("screens", []).append({"what": what, "rows": rows})
    ctx.ledger.emit("screen", subassembly=sub["name"], what=what,
                    passed=[r["id"] for r in rows if r["ok"]], failed=[r["id"] for r in rows if not r["ok"]])
    if not passing:
        return None
    return min(passing, key=key or K.order_cost)


def _f(x, d=3) -> str:
    return f"{x:.{d}g}"


# ------------------------------------------------------------------------------------------------ actuators
def size_rotary(ctx: Ctx, sub: dict) -> None:
    s, d = ctx.spec, ctx.design
    obj_mm = s.value("object_mm") or ctx.assume("object_mm", 100, "mm", "no object size in the request; a small "
                                                "object (100 mm) is assumed")
    load_kg = s.value("load_kg") or ctx.assume("rotary_load_kg", 1.0, "kg", "no load mass in the request; up to 1 kg "
                                               "on the turntable is assumed")
    platter_d = sub["params"].get("platter_mm") or round(max(120.0, obj_mm * 1.3) / 10) * 10
    platter_kg = 0.15 * (platter_d / 150) ** 2                       # printed 4 mm disc at 25 % infill, estimated
    ctx.assume("platter_mass", round(platter_kg, 3), "kg", "the printed platter's mass before its CAD exists "
                                                         "(about 150 g for a 150 mm disc); the CAD mass replaces it")
    step_deg = sub["params"].get("view_step_deg") or ctx.assume(
        "view_step_deg", 10, "deg", "photogrammetry needs heavy overlap between photos; 10 degree steps give 36 "
                                    "views per turn (see the capture guidance in the report)")
    rpm = sub["params"].get("rpm") or ctx.assume("rotary_rpm", 3, "rpm", "a slow turn (3 rpm) so the object does "
                                                 "not shift between photos")
    accel_t = ctx.assume("rotary_accel_s", 0.5, "s", "time to reach speed from rest")
    I = ctx.calc("dynamics_vibration.mass_moment_of_inertia",
                 {"shape": "solid_cylinder_axis", "mass": f"{load_kg + platter_kg} kg", "radius": f"{platter_d / 2000} m",
                  "length": f"{obj_mm / 1000} m"})
    mu = ctx.assume("bearing_friction_mu", 0.01, "1", "rolling friction coefficient of a ball-bearing turntable "
                                                    "ring; ball bearings run near 0.0015 (SKF), a pressed-steel "
                                                    "lazy susan is taken at 0.01 to be safe")
    r_ring = platter_d / 2000 * 0.6
    fr = ctx.calc("dynamics_vibration.torque_from_force", {"force": f"{mu * (load_kg + platter_kg) * G} N",
                                                          "lever_arm": f"{r_ring} m", "angle": "90 deg"})
    acc = ctx.calc("power_motors.motor_acceleration_torque",
                   {"load_inertia": f"{I['inertia'] if I else 0.001} kg*m^2", "speed_change": f"{rpm * 2 * math.pi / 60} rad/s",
                    "accel_time": f"{accel_t} s", "friction_torque": f"{fr['torque'] if fr else 0} N*m"})
    need = (acc or {}).get("acceleration_torque", 0.05)
    sf = ctx.assume("motor_torque_sf", 2.0, "1", "torque margin over the worked-out need (stepper torque falls "
                                                 "with speed and supply)")
    need_ncm = need * sf * 100
    sub["numbers"].update({"platter_mm": platter_d, "load_kg": load_kg, "inertia_kgm2": (I or {}).get("inertia"),
                           "torque_need_ncm": round(need * 100, 4), "torque_need_sf_ncm": round(need_ncm, 4),
                           "view_step_deg": step_deg, "rpm": rpm})

    def test(p):
        fam = p["family"]
        if fam == "stepper_geared":
            t = K.spec(p, "pull_in_torque_ncm") or K.spec(p, "holding_torque_ncm")
            steps = K.spec(p, "steps_per_rev_output")
            mx = K.spec(p, "max_rpm")
            ok = t >= need_ncm and 360 / steps <= step_deg / 4 and (mx is None or mx >= rpm)
            return ok, f"{_f(t)} N*cm against {_f(need_ncm)}; {360 / steps:.3g} deg per step" + (
                f"; {mx} rpm max" if mx else "")
        if fam == "motor_stepper":
            t = K.spec(p, "holding_torque_ncm") * 0.5
            ok = t >= need_ncm and K.spec(p, "step_deg") / 16 <= step_deg / 4
            return ok, (f"{_f(t)} N*cm at speed (half the holding torque, taken for speed) against {_f(need_ncm)}; "
                        f"{K.spec(p, 'step_deg')} deg full step")
        if fam == "servo":
            rot = K.spec(p, "rotation_deg", 180)
            return rot >= 360, f"turns {rot} deg; a full turn is needed"
        if fam == "motor_dc_gear":
            return False, "no position feedback for set steps"
        return False, "not a rotary actuator"

    cands = K.family("stepper_geared", "motor_stepper", "servo", "motor_dc_gear")
    # a motor needs its driver: screen on motor + driver price
    def total(p):
        if kit_has_driver(p):
            return K.price(p)
        drv = _driver_for(p)
        return K.price(p) + (K.price(drv) if drv and K.price(drv) else 99)
    m = _pick(ctx, sub, cands, test, "motor for the turntable torque and step size", key=total)
    if not m:
        d.check(f"SEL-{_tag(sub)}-MOTOR", False, f"{sub['name']}: no catalog motor gives {_f(need_ncm)} N*cm with "
                                                 f"{step_deg / 4:g} deg steps", "selection")
        return
    add_part(sub, "motor", m, 1, f"cheapest motor (with its driver) giving {_f(need_ncm)} N*cm and fine enough steps",
             inside=False)
    drv = _driver_for(m)
    if drv:
        add_part(sub, "motor driver", drv, 1, "drives this motor", inside=drv["id"] != m["id"])
        _motor_load(sub, m, drv)
    elif kit_has_driver(m):
        sub["notes"].append(f"{m['name']} comes with its ULN2003 driver board")
        _motor_load(sub, m, {"name": "its ULN2003 board"})
    d.check(f"SEL-{_tag(sub)}-TORQUE", True, f"{sub['name']}: {m['name']} meets the {_f(need_ncm)} N*cm need "
                                             f"(worked-out {_f(need * 100)} N*cm x {sf:g})", "selection")
    sub["numbers"]["steps_per_rev"] = (K.spec(m, "steps_per_rev_output") if m["family"] == "stepper_geared"
                                       else 360 / K.spec(m, "step_deg", 1.8) * 16)
    # bearing that carries the platter so the motor shaft only turns it
    bw = (load_kg + platter_kg) * G
    shaft_d = K.spec(m, "shaft_d_mm", 5)

    def btest(p):
        sl = K.spec(p, "static_load_n")
        if sl is None and K.spec(p, "weight_rating_lb"):
            sl = K.spec(p, "weight_rating_lb") * 4.4482216      # the maker's weight rating, as a static load
        od = K.spec(p, "od_mm")
        if sl is None:
            return False, "static load not shown"
        if od and od <= 30:                          # the platter's hub goes in the bore, round the motor shaft
            wall = (K.spec(p, "bore_mm", 8) - 0.3 - (shaft_d + 0.3)) / 2
            if wall < 1.35:
                return False, (f"its {K.spec(p, 'bore_mm')} mm bore leaves a {wall:.2f} mm hub wall round the "
                               f"{shaft_d:g} mm shaft, under 3 printed lines (1.35 mm)")
        big = od and od >= 0.5 * platter_d
        return sl >= 3 * bw and (big or platter_d <= 130), (f"static load {sl:g} N against {3 * bw:.0f} N (3 x the "
                                                            f"load); OD {od} mm for a {platter_d:g} mm platter")
    b = _pick(ctx, sub, K.family("bearing"), btest, "bearing under the platter")
    if b:
        add_part(sub, "bearing", b, 1, "carries the platter's weight", inside=False)
        sub["numbers"]["bearing_od_mm"] = K.spec(b, "od_mm")
    else:
        d.check(f"SEL-{_tag(sub)}-BEARING", False, f"{sub['name']}: no catalog bearing carries {3 * bw:.0f} N",
                "selection")


def kit_has_driver(p: dict) -> bool:
    """A motor sold with its driver board (the page's name or specs say so)."""
    t = (p["id"] + " " + p["name"] + " " + str((p.get("specs") or {}).get("includes", ""))).lower()
    return bool(re.search(r"uln2003|driver board|with driver", t)) and p["family"] in ("stepper_geared", "motor_stepper")


def _is_kit_with_motor(p: dict) -> bool:
    t = (p["id"] + " " + p["name"]).lower()
    return p["family"] == "motor_driver" and bool(re.search(r"28byj|stepper motor", t))


def _driver_for(m: dict) -> dict | None:
    if kit_has_driver(m):
        return None
    if m["family"] == "stepper_geared":
        own = [p for p in K.family("motor_driver") if "uln2003" in (p["id"] + p["name"]).lower()
               and not _is_kit_with_motor(p)]
        if own:
            return K.cheapest(own)
        return None
    if m["family"] == "motor_stepper":
        cur = K.spec(m, "rated_current_a", 1.0)
        ok = [p for p in K.family("motor_driver") if K.spec(p, "motor_type", "") == "stepper"
              and (K.spec(p, "current_a_cont") or 0) >= 0.7 * cur]
        return K.cheapest(ok)
    if m["family"] == "motor_dc_gear":
        cur = K.spec(m, "stall_current_a", 1.0)
        ok = [p for p in K.family("motor_driver") if "dc" in str(K.spec(p, "motor_type", ""))
              and (K.spec(p, "current_a_cont") or 0) >= 0.5 * cur]
        return K.cheapest(ok)
    return None


def _tag(sub: dict) -> str:
    return re.sub(r"[^A-Z0-9]+", "-", sub["name"].upper()).strip("-")[:14]


def _motor_load(sub: dict, m: dict, drv: dict | None) -> None:
    fam = m["family"]
    if fam == "stepper_geared":
        v = K.spec(m, "supply_v", 5)
        r = K.spec(m, "phase_resistance_ohm")
        ma = (2 * v / r * 1000) if r else 240
        sub["loads"].append({"name": m["name"], "rail_v": v, "active_ma": round(ma), "sleep_ua": 0, "motor": True})
        sub["pins"].append({"type": "gpio", "n": 4, "device": m["name"] + " via " + (drv or {}).get("name", "driver"),
                            "logic_v": 3.3})
    elif fam == "motor_stepper":
        cur = K.spec(m, "rated_current_a", 1.0)
        r = K.spec(m, "phase_resistance_ohm")
        w = (2 * cur ** 2 * r / 0.85) if r else 2 * cur * 12 * 0.6
        sub["loads"].append({"name": m["name"], "rail_v": 12, "active_ma": round(w / 12 * 1000), "sleep_ua": 0,
                             "motor": True, "note": "supply power taken as the copper loss of both coils at rated "
                                                    "current over 85 % driver efficiency (a chopper driver draws "
                                                    "less from the supply than the coil current)"})
        sub["pins"].append({"type": "gpio", "n": 3, "device": (drv or {}).get("name", "stepper driver") + " STEP/DIR/EN",
                            "logic_v": 3.3})
    elif fam == "servo":
        sub["loads"].append({"name": m["name"], "rail_v": 5, "active_ma": round((K.spec(m, "stall_current_a") or 0.7)
                                                                              * 1000 * 0.5), "sleep_ua": 0, "motor": True})
        sub["pins"].append({"type": "pwm", "n": 1, "device": m["name"], "logic_v": 3.3})
    elif fam == "motor_dc_gear":
        sub["loads"].append({"name": m["name"], "rail_v": K.spec(m, "supply_v", 6),
                             "active_ma": round((K.spec(m, "stall_current_a") or 1) * 1000 * 0.5), "sleep_ua": 0,
                             "motor": True})
        sub["pins"].append({"type": "pwm", "n": 2, "device": (drv or {}).get("name", "driver"), "logic_v": 3.3})


def size_linear(ctx: Ctx, sub: dict) -> None:
    s, d = ctx.spec, ctx.design
    travel = s.value("travel_mm") or ctx.assume("travel_mm", 500, "mm", "no travel in the request; 500 mm assumed")
    load = s.value("load_kg") or ctx.assume("linear_load_kg", 1.0, "kg", "no load in the request; 1 kg assumed")
    carriage_kg = ctx.assume("carriage_mass", 0.25, "kg", "carriage plate, wheels and camera mount")
    speed = sub["params"].get("speed_mps") or s.value("speed_mps") or ctx.assume(
        "linear_speed", 0.05, "m/s", "no speed in the request; 50 mm/s covers smooth video moves (a timelapse runs "
                                     "far slower)")
    acc = ctx.assume("linear_accel", 0.25, "m/s^2", "gentle start and stop so the camera does not shake")
    mu = ctx.assume("rail_rolling_mu", 0.05, "1", "rolling resistance of V-slot wheels on an aluminium rail, taken "
                                                "high to cover wheel preload and the belt")
    vertical = bool(re.search(r"\bvertical|lift|up and down|elevat", s.request.lower()))
    m = load + carriage_kg
    force = m * G * mu + m * acc + (m * G if vertical else 0)
    sf = ctx.assume("motor_torque_sf", 2.0, "1", "torque margin over the worked-out need")
    pulley_d = 12.73e-3        # GT2 20T pitch diameter = 20 x 2 mm / pi
    drive = ctx.calc("power_motors.linear_axis_drive", {"force": f"{force} N", "linear_speed": f"{speed} m/s",
                                                        "pulley_diameter": f"{pulley_d} m", "efficiency": 0.9})
    need = (drive or {}).get("motor_torque", 0.05) * sf * 100
    sub["numbers"].update({"travel_mm": travel, "load_kg": load, "force_n": round(force, 3), "speed_mps": speed,
                           "torque_need_sf_ncm": round(need, 3), "motor_rpm": (drive or {}).get("motor_speed"),
                           "vertical": vertical})
    quiet = s.has("quiet") or bool(re.search(r"video|film|camera", s.request.lower()))

    def test(p):
        if p["family"] != "motor_stepper":
            return False, "a belt axis here is driven by a NEMA stepper"
        t = K.spec(p, "holding_torque_ncm") * 0.5
        return t >= need, f"{_f(t)} N*cm at speed (half the holding torque) against {_f(need)}"
    mot = _pick(ctx, sub, K.family("motor_stepper"), test, "stepper for the belt axis")
    if not mot:
        d.check(f"SEL-{_tag(sub)}-MOTOR", False, f"{sub['name']}: no stepper gives {_f(need)} N*cm", "selection")
        return
    add_part(sub, "motor", mot, 1, f"cheapest stepper giving {_f(need)} N*cm", inside=False)
    drvs = [p for p in K.family("motor_driver") if K.spec(p, "motor_type", "") == "stepper"
            and (K.spec(p, "current_a_cont") or 0) >= 0.7 * K.spec(mot, "rated_current_a", 1.0)]
    if quiet:
        q = [p for p in drvs if "tmc" in (p["id"] + p["name"]).lower()]
        if q:
            drvs = q
            sub["notes"].append("a TMC2209-class driver is used because the camera records video: its "
                                "StealthChop mode runs the stepper near silently")
    drv = K.cheapest(drvs)
    if drv:
        add_part(sub, "motor driver", drv, 1, "drives the stepper", inside=True)
    _motor_load(sub, mot, drv)
    d.check(f"SEL-{_tag(sub)}-TORQUE", True, f"{sub['name']}: {mot['name']} meets {_f(need)} N*cm", "selection")
    res = ctx.calc("power_motors.stepper_resolution", {"step_angle": f"{K.spec(mot, 'step_deg', 1.8)} deg",
                                                      "microsteps": 16, "pulley_teeth": 20, "belt_pitch": "2 mm"},
                    {"resolution": "mm"})                 # engcalc's default unit for it is um
    if res:
        sub["numbers"]["resolution_mm"] = res.get("resolution")
        sub["numbers"]["steps_per_mm"] = res.get("steps_per_mm")
    rail_len = travel + 80 + 2 * 8
    sub["numbers"]["rail_len_mm"] = rail_len
    for words, role, qty, why in (("2020", "rail", math.ceil(rail_len / 1000 * 100) / 100, f"{rail_len:.0f} mm of rail"),
                                  ("v wheel", "carriage wheels", 4, "carriage rolls on four wheels"),
                                  ("eccentric spacer", "eccentric spacers", 2, "two wheels on eccentrics take up the "
                                                                                "play"),
                                  ("gt2 belt", "belt", math.ceil((2 * rail_len + 60) / 1000 * 10) / 10,
                                   "closed loop round the pulley and the idler"),
                                  ("gt2 pulley", "pulley", 1, "20 teeth on the motor shaft"),
                                  ("gt2 idler", "idler", 1, "returns the belt at the far end")):
        p = _find_any(words)
        q = qty
        unit = ((p or {}).get("specs") or {}).get("length_mm")
        if p and role in ("rail", "belt") and unit:
            q = max(1, math.ceil(qty * 1000 / unit))
        need_part(ctx, sub, words, role, {"rail": f"2020 V-slot rail, {rail_len:.0f} mm",
                                          "carriage wheels": "V-slot wheel kit for 2020 rail (M5)",
                                          "eccentric spacers": "6 mm eccentric spacer for V-slot wheels (M5)",
                                          "belt": f"GT2 belt, 6 mm wide, {2 * rail_len + 60:.0f} mm",
                                          "pulley": "GT2 20-tooth pulley, 5 mm bore",
                                          "idler": "GT2 idler for a 6 mm belt"}[role], q, why)


def io_pin(ctx: "Ctx", sub: dict, rec: dict, device: str | None = None, n: int | None = None) -> dict:
    """The controller pins a part needs, read from the part's own data (io.py): its bus, signals, the logic voltage
    it runs at and whether it drives 5 V back. A field that came from the family's usual I/O or that no data states is
    a warning naming the part, so the builder checks it against the part's page; the design goes on."""
    from .io import pin_for
    pin, io = pin_for(rec, device)
    if n and pin["type"] in ("gpio", "pwm"):
        pin["n"] = n
    sub["pins"].append(pin)
    weak = {k: v for k, v in io["source"].items() if v in ("family", "not stated")}
    if weak:
        tag = re.sub(r"[^A-Z0-9]+", "-", rec.get("name", "part").upper())[:22]
        ctx.design.check(f"IO-{tag}", False, f"{rec.get('name')}: " + ", ".join(f"{k} {v}" for k, v in weak.items())
                         + "; check it against the part's page before wiring", "selection", severity="warn")
    return pin


def need_part(ctx: "Ctx", sub: dict, words: str, role: str, spec_text: str, qty: float = 1, why: str = "",
              inside: bool = False, query: str | None = None, require: list | None = None,
              family: str = "misc") -> dict:
    """The catalog part that matches `words`, or, when the catalog has none, a line that says exactly what to buy
    (any part meeting `spec_text`). The design still completes; the line is not priced, the bill says so, and a
    warning names it, so nothing is hidden and nothing is guessed."""
    p = _find_any(words) if words else None
    if p:
        return add_part(sub, role, p, qty, why, inside=inside)
    if require and getattr(ctx, "lookup", False):      # a one-time lookup for a part this project will buy
        from . import shop
        rec = shop.lookup({"role": role, "query": query or spec_text, "require": require, "family": family},
                          ctx.spec.request, online=getattr(ctx, "shop_online", ctx.online), ledger=ctx.ledger)
        if rec:
            ctx.design.check(f"SEL-FOUND-{re.sub(r'[^A-Z0-9]+', '-', role.upper())[:16]}", True,
                             f"{sub['name']}: {role} not in the catalog; found {rec['name']} at "
                             f"${rec['price_usd']:.2f} ({rec['found']['source']}): " + "; ".join(rec["found"]["rules"]),
                             "selection")
            return add_part(sub, role, rec, qty, why + "; found by a one-time lookup", inside=False)
    slug = re.sub(r"[^a-z0-9]+", "-", spec_text.lower()).strip("-")[:40]
    rec = {"id": "spec-" + slug, "name": "any " + spec_text, "family": "spec", "price_usd": None,
           "price_source": "not in the catalog: buy any part that meets this spec", "specs": {}, "dims_mm": None}
    ctx.design.check(f"SEL-SPEC-{slug.upper()[:20]}", False, f"{sub['name']}: no catalog part for the {role}; the bill "
                     f"lists it as 'any {spec_text}' (not priced)", "selection", severity="warn")
    return add_part(sub, role, rec, qty, why, inside=False)


def _find_any(words: str) -> dict | None:
    hits = K.find(words)
    if not hits:
        ws = words.split()
        hits = [p for p in K.parts() if all(w in (p["id"] + " " + p["name"]).lower().replace("-", " ") for w in ws)]
    return K.cheapest(hits) or (hits[0] if hits else None)


def size_positioner(ctx: Ctx, sub: dict) -> None:
    arm = sub["params"].get("arm_m") or ctx.assume("servo_arm_m", 0.05, "m", "lever arm from the servo axis")
    mass = sub["params"].get("load_kg") or ctx.assume("servo_load_kg", 0.1, "kg", "mass the servo moves")
    t = ctx.calc("power_motors.robot_arm_joint_torque", {"link_length": f"{arm} m", "link_mass": "0.01 kg",
                                                        "payload_mass": f"{mass} kg", "angle": "0 deg",
                                                        "angular_acceleration": "5 rad/s^2"})
    need = (t or {}).get("total_torque", 0.05) * 100 * 2
    p = _pick(ctx, sub, K.family("servo"), lambda p: (K.spec(p, "stall_torque_ncm") >= need,
                                                      f"{K.spec(p, 'stall_torque_ncm')} N*cm against {_f(need)}"),
              "servo for the arm torque")
    if p:
        add_part(sub, "servo", p, 1, f"cheapest servo above {_f(need)} N*cm", inside=False)
        _motor_load(sub, p, None)


def size_wheel_drive(ctx: Ctx, sub: dict) -> None:
    s, d = ctx.spec, ctx.design
    mass = s.value("load_kg") or ctx.assume("vehicle_mass_kg", 1.0, "kg", "robot mass with battery")
    speed = s.value("speed_mps") or ctx.assume("vehicle_speed", 0.5, "m/s", "walking-pace robot")
    wd = ctx.assume("wheel_d_m", 0.065, "m", "65 mm wheels (the common TT-motor wheel)")
    w = ctx.calc("power_motors.wheel_drive_sizing", {"mass": f"{mass} kg", "wheel_diameter": f"{wd} m",
                                                     "driven_wheels": 2, "speed": f"{speed} m/s",
                                                     "rolling_coefficient": 0.03, "acceleration": "0.5 m/s^2",
                                                     "slope": "5 deg", "efficiency": 0.6, "drive_weight_fraction": 0.7})
    need_t = (w or {}).get("wheel_torque", 0.1) * 100 * 1.5
    need_rpm = speed / (math.pi * wd) * 60
    sub["numbers"].update({"wheel_torque_need_ncm": round(need_t, 2), "wheel_rpm_need": round(need_rpm, 1)})

    def test(p):
        tq = K.spec(p, "stall_torque_ncm") * 0.4
        rpm = K.spec(p, "no_load_rpm") * 0.7
        return tq >= need_t and rpm >= need_rpm, f"{_f(tq)} N*cm (40 % of stall) and {rpm:.0f} rpm at load"
    m = _pick(ctx, sub, K.family("motor_dc_gear"), test, "gearmotor per wheel")
    if m:
        add_part(sub, "gearmotors", m, 2, "one per driven wheel", inside=False)
        drv = _driver_for(m)
        if drv:
            add_part(sub, "motor driver", drv, 1, "drives both motors", inside=True)
        _motor_load(sub, m, drv)
        sub["loads"][-1]["active_ma"] *= 2
        sub["pins"][-1].update({"n": 4, "device": f"{(drv or {}).get('name', 'motor driver')} IN1-IN4"})
    else:
        d.check(f"SEL-{_tag(sub)}-MOTOR", False, f"{sub['name']}: no gearmotor gives {_f(need_t)} N*cm at "
                                                 f"{need_rpm:.0f} rpm", "selection")


# ------------------------------------------------------------------------------------------------ sensing
MEASURES = {
    "temperature": r"\btemperature|thermo|hot|cold|heat\b", "humidity": r"\bhumid", "pressure": r"\bpressure|baro",
    "distance": r"\bdistance|obstacle|range finder|how far|proximity|level\b",
    "motion": r"\bmotion|presence|intruder|pir|walks? (?:in|by|past)|someone|comes? in|enters?|counts?|visits?\b",
    "light": r"\blight level|brightness|lux|daylight\b", "soil_moisture": r"\bsoil|moisture|plant|water(?:ing|s)? the\b",
    "acceleration": r"\btilt|vibration|acceleration|orientation|imu\b", "current": r"\bcurrent|power use|watt",
    "line": r"\bline[- ]follow\w*|follows? a (?:black )?line\b",
}


# how a sensor senses: named for a function (its name, its purpose, or the request's '<method> sensor' words), the
# part bought for it must sense that way too, read from the part's own name or its "method" spec
METHODS = {
    "laser": r"\blaser|\blidar|time[- ]of[- ]flight|\btof\b|\bvl53",
    "ultrasonic": r"\bultrason|\bsonar\b|\bhc-sr04|\bjsn-sr",
    "pir": r"\bpir\b|passive infra-?red",
    "infrared": r"(?<!passive )\binfra-?red|\bir (?:distance|proximity|sensor|range)|\bgp2y",
    "capacitive": r"\bcapacitive", "resistive": r"\bresistive",
    "hall": r"\bhall[- ]effect|\bhall sensor", "thermocouple": r"\bthermocouple", "thermistor": r"\bthermistor|\bntc\b",
}
_NOUN = r"(?:[\w-]+\s+){0,2}(?:sensors?|sensing|rangefinders?|range finders?|distance|ranging|scanner|probe|detector)"


def methods_in(text: str) -> set:
    t = (text or "").lower()
    return {m for m, rx in METHODS.items() if re.search(rx, t)}


def wanted_methods(ctx: "Ctx", sub: dict) -> set:
    """The sensing methods this function names: in its own name or purpose, or as '<method> ... sensor' in the
    request (a bare 'laser' elsewhere in the request may be a light source, so it does not count)."""
    own = methods_in(sub.get("name", "").replace("_", " ") + " " + (sub.get("purpose") or ""))
    t = ctx.spec.request.lower()
    said = {m for m, rx in METHODS.items() if re.search(f"(?:{rx})\\w*[\\s-]+{_NOUN}", t)}
    return own | said


def part_methods(p: dict) -> set:
    m = K.spec(p, "method")
    return ({m} if isinstance(m, str) else set(m or [])) | methods_in(p.get("name", ""))


def size_sensing(ctx: Ctx, sub: dict) -> None:
    t = ctx.spec.request.lower()
    defaults = list(sub["params"].get("measures") or [])        # what a function rule says it measures
    planned = ((sub.get("args") or {}).get("measures") or {}).get("value") or []
    want = [m for m in planned if m in MEASURES]                # the planner's call
    for k, rx in MEASURES.items():                              # the request's own words
        if k not in want and re.search(rx, t):
            want.append(k)
    want = want or defaults                                     # the rule's only when nothing else names one
    if not want:
        ctx.design.check(f"SEL-{_tag(sub)}", False, f"{sub['name']}: the request names nothing to measure", "selection")
        return
    sub["numbers"]["measures"] = want
    how = wanted_methods(ctx, sub)
    if how:
        sub["numbers"]["sensing_method"] = sorted(how)
    # the cheapest SET of sensors that covers every quantity the catalog can cover (exact, up to three sensors;
    # ties broken on the ids), so no sensor is bought for a quantity another one already measures
    import itertools
    cands = [p for p in K.family("sensor") if K.price(p) is not None and set(K.spec(p, "measures", [])) & set(want)
             and (not how or part_methods(p) & how)]                # it must sense the way the function says
    coverable = set(want) & set().union(*[set(K.spec(p, "measures", [])) for p in cands]) if cands else set()
    best_set = None
    for r in range(1, 4):
        for combo in itertools.combinations(cands, r):
            if coverable <= set().union(*[set(K.spec(p, "measures", [])) for p in combo]):
                key = (round(sum(K.order_cost(p) for p in combo), 2), tuple(sorted(p["id"] for p in combo)))
                if best_set is None or key < best_set[0]:
                    best_set = (key, combo)
        if best_set:
            break
    picks = list(best_set[1]) if best_set else []
    left = set(want)
    chosen = []
    while left:
        best = None
        for p in picks:
            m = set(K.spec(p, "measures", [])) & left
            if m and p not in chosen:
                best = (0, p, m)
                break
        if best is None:
            for q in sorted(left):
                words = {"line": "line sensor reflectance", "soil_moisture": "soil moisture sensor"}.get(
                    q, q.replace("_", " ") + " sensor")
                mword = " or ".join(sorted(how)) + " " if how else ""
                req = [["name", "has", [q.replace("_", " ").split()[0], "sensor"]]]
                if how:
                    req.append(["name", "has", sorted(how)])
                line = need_part(ctx, sub, "", "sensor", f"{mword}{q.replace('_', ' ')} sensor board", 1,
                                 f"measures {q.replace('_', ' ')}" + (f" by {mword.strip()}" if how else ""),
                                 query=(mword + words).strip(), require=req, family="sensor")
                io_pin(ctx, sub, line.get("record") or line, line["name"])
                sub["loads"].append({"name": line["name"], "rail_v": 3.3, "active_ma": 20, "sleep_ua": 0,
                                     "sensor": True, "note": "spec-line part: current taken as 20 mA"})
            left = set()
            break
        _, p, m = best
        chosen.append(p)
        left -= m
        shielded = any(x.get("shape") == "radiation_shield" for x in ctx.subs)
        add_part(sub, "sensor", p, 1, f"part of the cheapest set that covers the quantities; this one: "
                                      f"{', '.join(sorted(m))}" + ("; it hangs in the radiation shield, in the air it "
                                                                  "reads" if shielded else ""),
                 inside=not (ctx.spec.has("outdoor") or shielded))
        iface = K.spec(p, "interface", "i2c")
        v5 = (K.spec(p, "supply_v_min") or 3.3) >= 4.5
        io_pin(ctx, sub, p)
        sub["loads"].append({"name": p["name"], "rail_v": 3.3 if (K.spec(p, "supply_v_min", 3.3) or 3.3) <= 3.3 else 5,
                             "active_ma": K.spec(p, "active_ma") or 1.0, "sleep_ua": K.spec(p, "sleep_ua") or 0,
                             "sensor": True})
    if how:
        bought = [p for p in sub["parts"] if p.get("role") == "sensor"]
        off = [p["name"] for p in bought if not (part_methods(p.get("record") or p) | methods_in(p["name"])) & how]
        ctx.design.check(f"SEL-{_tag(sub)}-METHOD", not off, f"{sub['name']}: " + (
            f"senses by {', '.join(sorted(how))}, as the function says" if not off else
            f"{', '.join(off)} does not sense by {', '.join(sorted(how))}"), "selection")
    ctx.design.check(f"SEL-{_tag(sub)}-COVER", not left, f"{sub['name']}: "
                     + (f"{', '.join(c['name'] for c in chosen)} measure {', '.join(want)}" if not left else
                        f"nothing measures {', '.join(sorted(left))}"), "selection")


def size_weighing(ctx: Ctx, sub: dict) -> None:
    s, d = ctx.spec, ctx.design
    cap = s.value("capacity_kg") or s.value("load_kg") or ctx.assume("capacity_kg", 5, "kg", "no capacity in the "
                                                                     "request; a 5 kg kitchen-scale range is assumed")
    res_g = s.value("resolution_g") or ctx.assume("resolution_g", 1, "g", "no resolution in the request; 1 g "
                                                  "(a kitchen scale's usual step) is assumed")
    amp = K.cheapest(K.family("adc_amp"))
    if not amp:
        d.check("SEL-WEIGH-AMP", False, "no load-cell amplifier in the catalog", "selection")
        return
    noise_nv = K.spec(amp, "input_noise_nv_rms") or ctx.assume(
        "hx711_noise_nv", 50, "nV rms", "HX711 input-referred noise at gain 128 and 10 samples/s",
        amp.get("datasheet", ""))
    v_exc = K.spec(amp, "excitation_v") or ctx.assume("excitation_v", 4.3, "V", "the HX711 board's bridge excitation "
                                                      "(its AVDD regulator) on a 5 V supply", amp.get("datasheet", ""))
    sub["numbers"].update({"capacity_kg": cap, "resolution_need_g": res_g})

    def test(p):
        c = K.spec(p, "capacity_kg")
        out = K.spec(p, "rated_output_mv_v")
        if c < cap:
            return False, f"{c:g} kg is under the {cap:g} kg asked for"
        r = ctx.learned("learned.noise_free_resolution_bridge",
                        {"capacity": c * 1000, "noise_rms": noise_nv / 1000, "sensitivity": out, "excitation": v_exc},
                        "load cell noise-free resolution",
                        "ADC noise-free resolution peak-to-peak 6.6 rms formula", "g")
        if r is None:
            return False, "resolution could not be grounded (learned formula missing)"
        p.setdefault("_res", r)
        fs_mv = out * v_exc
        rng_mv = 0.5 * v_exc / 128 * 1000
        if fs_mv > rng_mv:
            return False, f"full-scale signal {fs_mv:.2f} mV is over the HX711's {rng_mv:.1f} mV range at gain 128"
        return r <= res_g, f"{c:g} kg cell, {out} mV/V: noise-free resolution {r:.3g} g against {res_g:g} g"
    cell = _pick(ctx, sub, K.family("load_cell"), test, "load cell for capacity and resolution",
                 key=lambda p: (K.price(p), K.spec(p, "capacity_kg")))
    if not cell:
        d.check("SEL-WEIGH-CELL", False, f"no catalog load cell carries {cap:g} kg at {res_g:g} g resolution",
                "selection")
        return
    add_part(sub, "load cell", cell, 1, f"smallest cheap cell at or above {cap:g} kg with {res_g:g} g resolution",
             inside=False)
    add_part(sub, "load-cell amplifier", amp, 1, "24-bit bridge ADC for the load cell", inside=True)
    sub["numbers"]["resolution_g"] = round(cell.get("_res", 0), 4)
    sub["numbers"]["cell_capacity_kg"] = K.spec(cell, "capacity_kg")
    sub["numbers"]["cell_hole_pattern"] = (cell.get("mount_holes") or {})
    io_pin(ctx, sub, amp, amp["name"] + " DOUT/SCK")
    sub["loads"].append({"name": amp["name"], "rail_v": 5, "active_ma": K.spec(amp, "active_ma") or 1.5, "sleep_ua": 1})
    d.check("SEL-WEIGH-RES", True, f"{cell['name']} with the {amp['name']}: {sub['numbers']['resolution_g']:.3g} g "
                                   f"noise-free resolution against {res_g:g} g", "selection")


def size_imaging(ctx: Ctx, sub: dict) -> None:
    s, d = ctx.spec, ctx.design
    obj = s.value("object_mm") or ctx.assume("object_mm", 100, "mm", "no object size in the request; a small "
                                             "object (100 mm) is assumed")
    acc = s.value("accuracy_mm") or ctx.assume("accuracy_mm", 0.5, "mm", "no accuracy in the request; 0.5 mm "
                                               "detail is assumed for a small-object scan")
    px_per = ctx.assume("px_per_feature", 2, "px", "a feature needs at least two pixels across to be resolved "
                                                   "(sampling)")
    margin = ctx.assume("frame_margin", 1.3, "1", "the object fills at most 1/1.3 of the frame width, so it stays "
                                                 "in frame as it turns")
    sub["numbers"].update({"object_mm": obj, "accuracy_mm": acc})

    def test(p):
        f = K.spec(p, "focal_mm")
        pix = K.spec(p, "pixel_um")
        w_px, h_px = K.spec(p, "width_px"), K.spec(p, "height_px")
        mfd = K.spec(p, "min_focus_mm")
        if not all((f, pix, w_px, h_px)):
            return False, "focal length, pixel size or resolution not shown"
        sw = w_px * pix / 1000
        fov = ctx.calc("optics_cameras.camera_fov", {"focal_length": f"{f} mm", "sensor_width": f"{sw} mm",
                                                     "sensor_height": f"{h_px * pix / 1000} mm"})
        if not fov:
            return False, "field of view not computed"
        half_v = math.radians(fov["vertical_fov"] / 2)         # the object's height fits the short side
        dist_m = (obj * margin / 2) / math.tan(half_v) / 1000
        if mfd and dist_m * 1000 < mfd:
            dist_m = mfd / 1000
        gsd = ctx.calc("optics_cameras.ground_sample_distance", {"focal_length": f"{f} mm", "distance": f"{dist_m} m",
                                                                 "image_width_px": w_px, "image_height_px": h_px,
                                                                 "pixel_pitch": f"{pix} um"})
        if not gsd:
            return False, "sample distance not computed"
        g_mm = gsd["gsd"]                                 # the calculator gives it in mm
        p["_cam"] = {"distance_mm": round(dist_m * 1000), "gsd_mm": g_mm, "vfov_deg": fov["vertical_fov"]}
        ok = g_mm * px_per <= acc and (not mfd or mfd <= dist_m * 1000 + 1)
        return ok, (f"at {dist_m * 1000:.0f} mm the object fills the frame; {g_mm:.3g} mm per pixel, "
                    f"{g_mm * px_per:.3g} mm per feature against {acc:g} mm")

    def total(p):
        h = _host_cost(p)
        return K.price(p) + h
    cam = _pick(ctx, sub, K.family("camera"), test, "camera for the detail asked for", key=total)
    if not cam:
        d.check(f"SEL-{_tag(sub)}-CAM", False, f"{sub['name']}: no catalog camera resolves {acc:g} mm on a "
                                               f"{obj:g} mm object", "selection")
        return
    add_part(sub, "camera module", cam, 1, f"cheapest camera (with what it needs to run) resolving {acc:g} mm",
             inside=False)
    sub["numbers"].update(cam.get("_cam", {}))
    sub["needs_host"] = K.spec(cam, "interface", "csi")
    sub["loads"].append({"name": cam["name"], "rail_v": 5 if cam["family"] == "controller" else 3.3,
                         "active_ma": K.spec(cam, "active_ma") or 250, "sleep_ua": 0})
    d.check(f"SEL-{_tag(sub)}-DETAIL", True, f"{cam['name']}: {sub['numbers']['gsd_mm']:.3g} mm per pixel at "
                                             f"{sub['numbers']['distance_mm']} mm resolves {acc:g} mm features",
            "selection")


def _host_cost(cam: dict) -> float:
    iface = K.spec(cam, "interface", "")
    if iface == "csi":
        hosts = [p for p in K.family("sbc") if K.spec(p, "csi_camera")]
        h = K.cheapest(hosts)
        return K.price(h) if h else 999
    if iface in ("self", "integrated"):
        return 0
    if iface == "dvp":
        hosts = [p for p in K.family("controller") if K.spec(p, "camera_interface")]
        h = K.cheapest(hosts)
        return K.price(h) if h else 999
    return 0


def size_simple(ctx: Ctx, sub: dict, fam: tuple, role: str, pin: dict | None, why: str, inside=True,
                words: str | None = None) -> dict | None:
    cands = K.family(*fam)
    if words:
        w = [p for p in cands if all(x in (p["id"] + p["name"]).lower() for x in words.split())]
        cands = w or cands
    p = K.cheapest(cands)
    if not p:
        ctx.design.check(f"SEL-{_tag(sub)}", False, f"{sub['name']}: no catalog {role}", "selection")
        return None
    add_part(sub, role, p, sub["params"].get("qty", 1), why, inside=inside)
    if pin:
        io_pin(ctx, sub, p, n=pin.get("n"))
    ma = K.spec(p, "active_ma") or K.spec(p, "current_a", 0) * 1000 or 5
    sub["loads"].append({"name": p["name"], "rail_v": K.spec(p, "supply_v", 3.3) or 3.3, "active_ma": ma,
                         "sleep_ua": K.spec(p, "sleep_ua") or 0})
    return p


def size_illumination(ctx: Ctx, sub: dict) -> None:
    p = size_simple(ctx, sub, ("led",), "LEDs", {"type": "gpio", "n": 1, "logic_v": 5}, "cheapest addressable LEDs",
                    inside=False)
    if p:
        n = K.spec(p, "count", 8)
        ma = K.spec(p, "ma_per_led_max", 60) * n
        sub["loads"][-1].update({"rail_v": 5, "active_ma": ma, "note": "every LED at full white (the worst case)"})


def size_user_input(ctx: Ctx, sub: dict) -> None:
    t = ctx.spec.request.lower()
    n = sub["params"].get("buttons") or (1 if re.search(r"scale|weigh|tare", t) else 2)
    sub["params"]["qty"] = n
    p = size_simple(ctx, sub, ("input",), "buttons", {"type": "gpio", "n": n, "logic_v": 3.3},
                    f"{n} push buttons", inside=False, words="button")
    if p:
        sub["loads"][-1].update({"active_ma": 0, "sleep_ua": 0})


def size_display(ctx: Ctx, sub: dict) -> None:
    p = size_simple(ctx, sub, ("display",), "display", {"type": "i2c", "n": 1, "logic_v": 3.3}, "cheapest display "
                    "that shows a line of readings", inside=False)
    # a 5 V-only I2C backpack pulls SDA/SCL to 5 V: io.py reads that from the part's supply range


def size_alert(ctx: Ctx, sub: dict) -> None:
    size_simple(ctx, sub, ("audio",), "buzzer", {"type": "gpio", "n": 1, "logic_v": 3.3}, "sounds the alert",
                inside=True, words="buzzer")


def size_timekeeping(ctx: Ctx, sub: dict) -> None:
    line = need_part(ctx, sub, "ds3231", "real-time clock", "DS3231 I2C real-time clock board with a coin cell", 1,
                     "keeps the time through a power cut", inside=True)
    io_pin(ctx, sub, line.get("record") or line, line["name"])
    sub["loads"].append({"name": line["name"], "rail_v": 3.3, "active_ma": 0.2, "sleep_ua": 3})


def size_storage(ctx: Ctx, sub: dict) -> None:
    line = need_part(ctx, sub, "microsd breakout", "microSD module", "SPI microSD card breakout, 3.3 V logic", 1,
                     "stores the readings", inside=True)
    io_pin(ctx, sub, line.get("record") or line, line["name"])
    sub["loads"].append({"name": line["name"], "rail_v": 3.3, "active_ma": 30, "sleep_ua": 100})


def size_pump(ctx: Ctx, sub: dict) -> None:
    flow = ctx.spec.value("flow_l_min") or ctx.assume("flow_l_min", 0.1, "L/min", "a drip-watering flow")
    head = ctx.assume("pump_head_m", 0.5, "m", "lift from the tank to the pot")
    def ptest(p):
        q, h = K.spec(p, "flow_l_min"), K.spec(p, "head_m")
        if q is None:
            return False, "flow not shown"
        if h is None and "peristaltic" in str(K.spec(p, "type", "")).lower():
            ctx.assume("peristaltic_head", "flow independent of head", "", "a peristaltic pump is positive "
                       "displacement: its flow is set by the rotor speed, not the head, for a small lift like this")
            return q >= flow, f"{q} L/min (peristaltic: lifts {head:g} m at this flow)"
        if h is None:
            return False, "head not shown"
        return q >= flow and h >= head, f"{q} L/min, {h} m head"
    p = _pick(ctx, sub, K.family("pump"), ptest, "pump for flow and head")
    if p:
        add_part(sub, "pump", p, 1, "cheapest pump meeting flow and head", inside=False)
        sub["loads"].append({"name": p["name"], "rail_v": K.spec(p, "supply_v", 5),
                             "active_ma": (K.spec(p, "current_a") or 0.3) * 1000, "sleep_ua": 0, "motor": True})
        fet = need_part(ctx, sub, "mosfet", "MOSFET switch", f"logic-level MOSFET switch board, "
                        f"{(K.spec(p, 'current_a') or 0.5) * 2:g} A or more", 1, "lets a logic pin switch the pump",
                        inside=True)
        sub["pins"].append({"type": "gpio", "n": 1, "device": fet["name"], "logic_v": 3.3})


def size_fan(ctx: Ctx, sub: dict) -> None:
    p = K.cheapest(K.family("fan"))
    if p:
        add_part(sub, "fan", p, 1, "moves air", inside=False)
        sub["loads"].append({"name": p["name"], "rail_v": K.spec(p, "supply_v", 5),
                             "active_ma": (K.spec(p, "current_a") or 0.1) * 1000, "sleep_ua": 0, "motor": True})
        need_part(ctx, sub, "mosfet", "MOSFET switch", "logic-level MOSFET switch board, 1 A or more", 1,
                  "switches the fan", inside=True)
        sub["pins"].append({"type": "gpio", "n": 1, "device": "fan switch", "logic_v": 3.3})


# ------------------------------------------------------------------------------------------------ the slingshot
def size_ammo(ctx: Ctx, sub: dict) -> None:
    dmm = ctx.spec.value("ammo_mm") or ctx.assume("ammo_mm", 9.5, "mm", "no shot size in the request; 3/8 in "
                                                  "(9.5 mm) steel, the most common slingshot shot, is assumed")
    cands = K.family("ammo")

    def test(p):
        dd = K.spec(p, "diameter_mm")
        return abs(dd - dmm) <= 0.6, f"{dd} mm against {dmm:g} mm"
    p = _pick(ctx, sub, cands, test, "shot of the size asked for", key=lambda p: K.price(p) / (K.spec(p, "count", 1) or 1))
    if not p:
        ctx.design.check("SEL-AMMO", False, f"no catalog shot is {dmm:g} mm", "selection")
        return
    add_part(sub, "shot", p, 1, f"{K.spec(p, 'count', '?')} per pack", inside=False)
    m = p.get("mass_g") or K.spec(p, "mass_g")
    if not m:
        v = ctx.calc("units_constants_math.solid_sphere", {"diameter": f"{K.spec(p, 'diameter_mm')} mm"})
        m = (v or {}).get("volume", 0) * 7850 * 1000          # steel 7.85 g/cm3
        ctx.assume("steel_density", 7850, "kg/m^3", "carbon steel")
    sub["numbers"].update({"ammo_mm": K.spec(p, "diameter_mm"), "ammo_g": round(m, 3)})


def range_with_drag(ctx: Ctx, v0: float, m_kg: float, d_mm: float, h0: float = 1.5) -> dict | None:
    """Range of a sphere launched at v0 with quadratic air drag: air density and viscosity from engcalc's air table
    (20 degC), the drag coefficient from its sphere correlation at the launch Reynolds number, then the equations of
    motion integrated with engcalc's RK4 solver at 30, 35, 40 and 45 deg; the longest is the range."""
    air = ctx.calc("table:thermal.air_1atm", {"T": "20 degC"})
    if not air:
        return None
    re_ = ctx.calc("units_constants_math.evaluate_expression",
                   {"expression": "rho * v * d / mu", "variables": [f"rho = {air['rho']} kg/m^3", f"v = {v0} m/s",
                                                                    f"d = {d_mm} mm", f"mu = {air['mu']} Pa*s"]})
    cd = ctx.calc("fluids.sphere_drag_coefficient", {"reynolds": (re_ or {}).get("value", 4e4), "correlation": "white"})
    if not cd:
        return None
    k = air["rho"] * cd["drag_coefficient"] * math.pi * (d_mm / 1000) ** 2 / 4 / (2 * m_kg)
    best = None
    for ang in (30, 35, 40, 45):
        a = math.radians(ang)
        t_end = 2 * v0 * math.sin(a) / G + 2
        r = ctx.calc("units_constants_math.ode_solve", {
            "derivatives": ["vx", "vy", f"-{k}*sqrt(vx^2+vy^2)*vx", f"-{G}-{k}*sqrt(vx^2+vy^2)*vy"],
            "variables": ["x", "y", "vx", "vy"], "initial": [0, h0, v0 * math.cos(a), v0 * math.sin(a)],
            "t_start": 0, "t_end": t_end, "steps": 1000, "output_points": 101})
        if not r:
            continue
        rows = [[float(c) for c in ln.split("|")] for ln in str(r["samples_table"]).splitlines()[1:]]
        x = None
        for p, q in zip(rows, rows[1:]):
            if p[2] >= 0 > q[2]:
                x = p[1] + (q[1] - p[1]) * p[2] / (p[2] - q[2])
                break
        if x is not None and (best is None or x > best["range_m"]):
            best = {"range_m": round(x, 1), "angle_deg": ang, "drag_coefficient": round(cd["drag_coefficient"], 3)}
    return best


def size_launcher(ctx: Ctx, sub: dict, ammo: dict | None) -> None:
    s, d = ctx.spec, ctx.design
    m_ball = ((ammo or {}).get("numbers") or {}).get("ammo_g") or 3.5
    draw = ctx.assume("draw_length_m", 0.75, "m", "fork to pouch at full draw for an adult holding the frame at "
                                                 "arm's length and drawing to the cheek")
    lam = ctx.assume("stretch_at_full_draw", 5.0, "1", "each band stretched to 5 times its relaxed length at full "
                                                       "draw; natural latex breaks above about 7 to 8 (see the "
                                                       "band source), so 5 keeps a margin")
    l0 = draw / lam
    hyst = ctx.assume("band_return_efficiency", 0.8, "1", "share of the stored energy a latex band gives back on "
                                                         "release (hysteresis loss); taken as 80 %")
    target_v = None
    rng = s.value("range_m")
    d_ammo = ((ammo or {}).get("numbers") or {}).get("ammo_mm") or 9.5
    if rng:
        # the slowest launch speed whose range with air drag reaches the distance asked for
        lo, hi = 5.0, 150.0
        for _ in range(12):
            mid = (lo + hi) / 2
            r = range_with_drag(ctx, mid, m_ball / 1000, d_ammo)
            if r and r["range_m"] >= rng:
                hi = mid
            else:
                lo = mid
        target_v = hi
    bands = K.family("elastic")

    Gm_default = ctx.assume("latex_shear_modulus_mpa", 0.365, "MPa",
                            "small-strain shear modulus of natural rubber: the neo-Hookean fit to Treloar's data "
                            "(Destrade et al. 2017, Table 1, 3.7235 kgf/cm2); published values run 0.3 MPa "
                            "(Engineering ToolBox) to about 0.5 MPa (a latex-sheet datasheet), and the report shows "
                            "the shot speed at both ends")
    ctx.assume("band_effective_mass", "1/3", "of the band mass", "a stretched band moving with the pouch carries a "
               "third of its own mass at the pouch's speed (the effective mass of a uniform spring, Rayleigh; "
               "https://en.wikipedia.org/wiki/Effective_mass_(spring%E2%80%93mass_system))")

    def speed_for(a0, Gm, band_kg, pouch_g):
        f = ctx.learned("learned.neo_hookean_uniaxial_force", {"G": Gm * 1e6, "A0": a0, "lam": lam},
                        "elastic band force at full draw",
                        "neo-Hookean rubber uniaxial tension force stretch formula", "N")
        u = ctx.learned("learned.neo_hookean_uniaxial_energy", {"G": Gm * 1e6, "V0": a0 * l0, "lam": lam},
                        "elastic band stored energy",
                        "neo-Hookean strain energy density uniaxial stretch formula", "J")
        if f is None or u is None:
            return None
        m_eff = m_ball / 1000 + pouch_g / 1000 + band_kg / 3
        ke = ctx.calc("dynamics_vibration.kinetic_energy", {"energy": f"{2 * u * hyst} J", "mass": f"{m_eff} kg"})
        return f, u, (ke or {}).get("speed")

    def test(p):
        t_mm = K.spec(p, "thickness_mm")
        w_mm = K.spec(p, "width_mm")
        if K.spec(p, "od_mm") and K.spec(p, "id_mm"):
            a0 = math.pi / 4 * (K.spec(p, "od_mm") ** 2 - K.spec(p, "id_mm") ** 2) * 1e-6
            shape = f"tube {K.spec(p, 'od_mm')}/{K.spec(p, 'id_mm')} mm"
        elif t_mm and w_mm and w_mm <= 40:
            a0 = t_mm * w_mm * 1e-6
            shape = f"{t_mm} x {w_mm:g} mm flat band"
        elif t_mm and w_mm:
            cut = ctx.assume("cut_band_width_mm", 20.0, "mm", "width to cut flat bands from a latex sheet")
            a0 = t_mm * cut * 1e-6
            shape = f"{t_mm} mm sheet cut {cut:g} mm wide"
        else:
            return False, "thickness or width not shown"
        Gm = K.spec(p, "shear_modulus_mpa") or Gm_default
        band_kg = a0 * l0 * 2 * ctx.assume("latex_density", 930, "kg/m^3", "natural rubber latex (gum rubber)")
        pouch_g = ctx.assume("pouch_mass_g", 2.5, "g", "a small leather or microfibre pouch")
        r = speed_for(a0, Gm, band_kg, pouch_g)
        if r is None or r[2] is None:
            return False, "band force, energy or speed could not be grounded"
        f, u, v = r
        lo = speed_for(a0, 0.3, band_kg, pouch_g)
        hi = speed_for(a0, 0.5, band_kg, pouch_g)
        p["_b"] = {"force_per_band_n": f, "energy_per_band_j": u, "speed_mps": v, "band_l0_mm": l0 * 1000,
                   "band_mass_g": band_kg * 1000, "speed_low_mps": (lo or [0, 0, 0])[2],
                   "speed_high_mps": (hi or [0, 0, 0])[2], "band_area_mm2": a0 * 1e6}
        if target_v:
            return v >= target_v, f"{shape}: {v:.1f} m/s against {target_v:.1f} m/s for {rng:g} m"
        return v >= 20, f"{shape}: {v:.1f} m/s"
    b = _pick(ctx, sub, bands, test, "band for the shot speed")
    if not b:
        d.check("SEL-BANDS", False, "no catalog band gives the shot speed" + (f" for {rng:g} m" if rng else "")
                + ("" if not ctx.not_grounded else " (a band calculation could not be grounded)"), "selection")
        return
    nb = b["_b"]
    add_part(sub, "elastic bands", b, 1, f"cut two {nb['band_l0_mm']:.0f} mm lengths", inside=False)
    need_part(ctx, sub, "pouch", "pouch", f"slingshot pouch for {m_ball:g} g, "
              f"{((ammo or {}).get('numbers') or {}).get('ammo_mm', 9.5):g} mm shot", 1, "holds the shot",
              query="slingshot pouch", require=[["name", "has", ["pouch"]], ["text", "has", "slingshot"]])
    ke = ctx.calc("dynamics_vibration.kinetic_energy", {"mass": f"{m_ball} g", "speed": f"{nb['speed_mps']} m/s"})
    sub["numbers"].update({k: round(v, 4) for k, v in nb.items()})
    sub["numbers"]["ammo_g"] = m_ball
    sub["numbers"]["shot_energy_j"] = (ke or {}).get("energy")
    sub["numbers"]["draw_force_n"] = round(2 * nb["force_per_band_n"], 2)
    pm = ctx.calc("dynamics_vibration.projectile_motion", {"v0": f"{nb['speed_mps']} m/s", "angle": "45 deg",
                                                           "h0": "1.5 m"})
    sub["numbers"]["range_no_drag_m"] = (pm or {}).get("range")
    rd = range_with_drag(ctx, nb["speed_mps"], m_ball / 1000, d_ammo)
    if rd:
        sub["numbers"].update({"range_m": rd["range_m"], "range_angle_deg": rd["angle_deg"],
                               "drag_coefficient": rd["drag_coefficient"]})
    d.check("SEL-BANDS", True, f"{b['name']}: {nb['speed_mps']:.1f} m/s with {m_ball:g} g shot, "
                               f"{(ke or {}).get('energy', 0):.1f} J; draw force {2 * nb['force_per_band_n']:.0f} N",
            "selection")
    d.check("SAFE-EYES", True, f"the shot carries {(ke or {}).get('energy', 0):.1f} J: shoot only at a backstop, with "
                               "safety glasses on, never at people or animals", "selection", severity="warn")
    need_part(ctx, sub, "safety glasses", "safety glasses", "ANSI Z87.1 safety glasses", 1,
              "a band or a shot can come back at the face", query="safety glasses",
              require=[["name", "has", ["glasses"]], ["flag", "z87"]])


def size_fixings(ctx: Ctx, sub: dict, load_n: float) -> None:
    """Wood screws into a stud: withdrawal (learned NDS formula) against the pull-out force at the top screws."""
    d = ctx.design
    Gs = ctx.assume("stud_specific_gravity", 0.42, "1", "spruce-pine-fir stud, the lowest common framing species "
                                                       "(NDS Table 12.3.3A)")
    pen_in = ctx.assume("screw_penetration_in", 1.0, "in", "thread length in the stud behind 12.5 mm of drywall")
    cands = [p for p in K.family("fastener", "hardware") if "wood" in (p["id"] + p["name"]).lower()
             or "lag" in (p["id"] + p["name"]).lower()]

    def test(p):
        dia_mm = K.spec(p, "diameter_mm")
        if not dia_mm:
            return False, "screw diameter not shown"
        w = ctx.learned("learned.wood_screw_withdrawal_nds", {"Gs": Gs, "D": dia_mm / 25.4},
                        "wood screw withdrawal in a stud",
                        "NDS wood screw withdrawal design value formula specific gravity", "lbf/in")
        if w is None:
            return False, "withdrawal could not be grounded"
        per = w * pen_in * 4.4482216
        p["_w"] = per
        return per >= load_n, f"{per:.0f} N for the top screw against {load_n:.0f} N pull-out"
    s = _pick(ctx, sub, cands, test, "wood screws for the pull-out force")
    if s:
        add_part(sub, "wood screws", s, 1, "two into the stud", inside=False)
        sub["numbers"].update({"withdrawal_per_screw_n": round(s["_w"], 1), "pullout_n": round(load_n, 1)})
        d.check("SEL-FIXINGS", True, f"{s['name']}: the top screw holds {s['_w']:.0f} N in withdrawal against the "
                                     f"{load_n:.0f} N it takes", "selection")
    else:
        d.check("SEL-FIXINGS", False, f"no catalog wood screw holds {load_n:.0f} N in withdrawal (or it could not be "
                                      "grounded)", "selection")


def size_heater(ctx: Ctx, sub: dict) -> None:
    """Heat lost from the warm surface at the set temperature: natural convection from the side (vertical plate)
    and the top (horizontal plate facing up) through engcalc, plus radiation; the heater supplies that x 1.5."""
    t_set = ctx.spec.value("temp_c") or ctx.assume("hold_temp_c", 60.0, "degC", "drinking-warm coffee is served "
                                                  "around 60 degC; no temperature in the request")
    room = ctx.assume("room_temp_c", 20.0, "degC", "indoor air")
    d_mm = ctx.assume("warm_object_d_mm", 85.0, "mm", "a typical mug's diameter")
    h_mm = ctx.assume("warm_object_h_mm", 95.0, "mm", "a typical mug's height")
    side = math.pi * d_mm * h_mm * 1e-6
    top = math.pi * (d_mm / 2) ** 2 * 1e-6
    q = 0.0
    for geo, L, A in (("vertical_plate", h_mm / 1000, side), ("horizontal_plate_facing_up", d_mm / 4000, top)):
        r = ctx.calc("thermal.natural_convection", {"geometry": geo, "length": f"{L} m", "t_surface": f"{t_set} degC",
                                                    "t_fluid": f"{room} degC", "fluid": "air", "area": f"{A} m^2"})
        q += (r or {}).get("q", 0)
    eps = ctx.assume("emissivity", 0.9, "1", "a glazed ceramic mug")
    rad = ctx.calc("thermal.radiation_small_body", {"emissivity": eps, "area": f"{side + top} m^2",
                                                    "t_surface": f"{t_set} degC", "t_surroundings": f"{room} degC"})
    q += (rad or {}).get("q", 0) if rad else 0
    need_w = q * 1.5
    sub["numbers"].update({"heat_loss_w": round(q, 2), "heater_need_w": round(need_w, 2), "hold_temp_c": t_set})
    v = 12 if need_w > 8 else 5
    pad = need_part(ctx, sub, "heating pad", "heater pad", f"{v} V heater pad, {need_w:.0f} W or more", 1,
                    f"loses {q:.1f} W at {t_set:g} degC; x 1.5 to warm up", query=f"{v}V heating pad",
                    require=[["name", "has", ["heating pad", "heater pad", "heating mat", "heating film",
                                              "warming pad", "silicone heater"]],
                             ["volts", "~", v, 0.6], ["watts", ">=", round(need_w, 1)]], family="heater")
    sub["loads"].append({"name": pad["name"], "rail_v": v, "active_ma": round(need_w / v * 1000), "sleep_ua": 0,
                         "motor": v > 6})
    need_part(ctx, sub, "mosfet", "MOSFET switch", f"logic-level MOSFET switch board, {need_w / v * 2:.1f} A or more",
              1, "switches the heater", inside=True, query="mosfet driver",
              require=[["flag", "mosfet"], ["amps", ">=", round(need_w / v * 1.5, 2)]])
    sub["pins"].append({"type": "gpio", "n": 1, "device": "heater switch", "logic_v": 3.3})
    # the loop needs the warmed surface's temperature: a contact probe, not an air sensor
    ts = K.cheapest([p for p in K.family("sensor") if "temperature" in (K.spec(p, "measures", []) or [])
                     and re.search(r"probe|waterproof|thermistor|thermocouple|contact", p["name"], re.I)])
    if not ts:
        need_part(ctx, sub, "", "temperature probe", "contact temperature probe (DS18B20 or 10 k NTC thermistor)",
                  1, "closes the loop on the warm surface", query="temperature sensor probe",
                  require=[["name", "has", ["probe", "thermistor", "waterproof"]]], family="sensor")
    if ts:
        add_part(sub, "temperature sensor", ts, 1, "closes the loop on the warm surface (a contact probe)",
                 inside=False)
        io_pin(ctx, sub, ts)
    ctx.design.check("SEL-HEATER", True, f"{sub['name']}: {q:.1f} W lost at {t_set:g} degC (convection and "
                                         f"radiation); heater sized at {need_w:.1f} W", "selection")


def size_navigation(ctx: Ctx, sub: dict) -> None:
    from ...picker import Req, ReqSet
    sub.setdefault("serial", []).append("GNSS receiver")
    rs = ReqSet("GNSS receiver", "M10 GPS module compass",
                [Req("gnss", "has_all", ["gps", "compass"], "", "position for position hold and return home, and a "
                     "compass for heading", "rules/firmware.json position_hold"),
                 Req("mass_g", ">=", 0.1, "g", "its mass goes into the all-up mass", "mass loop")],
                qty=1, does="tells the flight controller where it is and which way it points")
    add_pick(ctx, sub, ctx.buy(sub, rs))


def size_radio_link(ctx: Ctx, sub: dict) -> None:
    from ...picker import Req, ReqSet
    sub.setdefault("serial", []).append("radio receiver")
    rx = ReqSet("radio receiver", "ELRS 2.4GHz receiver",
                [Req("protocol", "has_any", ["elrs", "crsf"], "", "a serial (CRSF) link the flight controller reads",
                     "listing"),
                 Req("mass_g", ">=", 0.1, "g", "its mass goes into the all-up mass", "mass loop", must=False)],
                qty=1, does="receives the pilot's stick commands")
    add_pick(ctx, sub, ctx.buy(sub, rx))
    tx = ReqSet("radio transmitter", "ELRS radio transmitter controller",
                [Req("protocol", "has_any", ["elrs"], "", "the same protocol as the receiver", "receiver")],
                qty=1, does="the handheld controller the pilot flies with (needed to operate the receiver)")
    add_pick(ctx, sub, ctx.buy(sub, tx), to_run=True)


def size_grip(ctx: Ctx, sub: dict) -> None:
    from ...picker import Req, ReqSet
    m = ctx.spec.value("load_kg") or ctx.assume("grip_mass_kg", 0.1, "kg", "no object mass in the request")
    mu = ctx.assume("grip_mu", 0.5, "1", "rubber-padded jaws on dry plastic or metal (Monkman et al. give ~0.5-0.8; "
                                         "the low end is used)")
    acc = ctx.assume("grip_accel", 3.0, "m/s^2", "the build accelerates up to 3 m/s^2 while carrying")
    arm = ctx.assume("grip_arm_m", 0.07, "m", "jaw contact 70 mm from the servo axis")
    g = ctx.calc("machine_elements.friction_grip_force", {"mass": f"{m} kg", "friction_coefficient": mu,
                                                          "acceleration": f"{acc} m/s^2", "lever_arm": f"{arm} m"})
    need = (g or {}).get("actuator_torque_kgcm")
    if need is None:
        ctx.design.check("SEL-GRIP", False, f"{sub['name']}: the grip force could not be computed", "selection")
        return
    sub["numbers"].update({"grip_force_n": round(g["grip_force"], 2), "servo_torque_need_kgcm": round(need, 2)})
    rs = ReqSet("gripper servo", f"metal gear servo {max(5, math.ceil(need))}kg",
                [Req("torque_kgcm", ">=", round(need, 2), "kgf*cm", "closes the jaws hard enough that friction holds "
                     "the heaviest object while moving", "machine_elements.friction_grip_force"),
                 Req("mass_g", ">=", 1, "g", "its mass goes into the all-up mass", "mass loop")],
                qty=1, does="opens and closes the claw")
    add_pick(ctx, sub, ctx.buy(sub, rs))
    sub["pins"].append({"type": "pwm", "n": 1, "device": "gripper servo", "logic_v": 3.3})


SIZERS = {"heater": size_heater, "rotary_axis": size_rotary, "linear_axis": size_linear, "positioner": size_positioner,
          "wheel_drive": size_wheel_drive, "sensing": size_sensing, "weighing": size_weighing,
          "imaging": size_imaging, "illumination": size_illumination, "display": size_display,
          "user_input": size_user_input, "alert": size_alert, "timekeeping": size_timekeeping,
          "storage": size_storage, "fluid_pump": size_pump, "fan": size_fan, "ammo": size_ammo,
          "navigation": size_navigation, "radio_link": size_radio_link, "grip": size_grip}


# ------------------------------------------------------------------------------------------------ controller
def pin_needs(subs: list[dict]) -> dict:
    need = {"gpio": 0, "pwm": 0, "adc": 0, "i2c": 0, "spi": 0, "uart": 0, "onewire": 0, "logic5": []}
    for s in subs:
        for p in s["pins"]:
            t = {"analog": "adc"}.get(p["type"], p["type"])
            if t in ("i2c", "spi", "uart"):
                need[t] = max(need[t], 1) if t != "uart" else need[t] + 1
            elif t == "onewire":
                need["gpio"] += 1
            else:
                need[t] = need.get(t, 0) + p["n"]
            if (p.get("logic_v") or 3.3) >= 4.5 and p["type"] not in ("i2c",):
                need["logic5"].append(p["device"])
    return need


def size_controller(ctx: Ctx, sub: dict) -> None:
    s, d = ctx.spec, ctx.design
    others = [x for x in ctx.subs if x is not sub]
    need = pin_needs(others)
    wifi = s.has("wifi") or s.has("app") or (s.has("alert") and not any(x["block"] == "alert" for x in others))
    ble = s.has("bluetooth")
    host = next((x.get("needs_host") for x in others if x.get("needs_host")), None)
    battery = s.has("battery") or bool(s.value("runtime_h"))
    # pins: i2c uses 2, spi 4, uart 2 each
    gpio_total = need["gpio"] + need["pwm"] + 2 * need["i2c"] + 4 * need["spi"] + 2 * need["uart"]
    sub["numbers"].update({"pins_needed": gpio_total, "adc_needed": need["adc"], "wifi": wifi, "ble": ble,
                           "camera_host": host})
    cam = next((p for x in others for p in x["parts"] if p["family"] == "camera"), None)

    def test(p):
        fam = p["family"]
        if host == "csi" and not (fam == "sbc" and K.spec(p, "csi_camera")):
            return False, "the camera needs a CSI camera port (a Raspberry Pi)"
        if host == "self" and cam and p["id"] != cam["id"] and fam != "sbc":
            pass
        from .electrical import board_pinout
        bp = board_pinout(p)
        free = K.spec(p, "gpio") or (len(bp[4]) if bp[0] != "generic" else 0)
        if bp[0] != "generic":
            free = min(free, len(bp[4]))             # only the pins the pinout table lists as free to use
        adc = K.spec(p, "adc") or len(bp[5])
        if fam == "sbc":
            adc = 0
        if free < gpio_total:
            return False, f"{free} GPIO against {gpio_total} needed"
        if adc < need["adc"]:
            return False, f"{adc} ADC inputs against {need['adc']}"
        if wifi and not K.spec(p, "wifi"):
            return False, "no Wi-Fi"
        if ble and not K.spec(p, "ble"):
            return False, "no Bluetooth"
        logic = __import__("benchwright.design.general.electrical", fromlist=["x"]).logic_v(p)
        back5 = [q["device"] for x in others for q in x["pins"] if q.get("drives5")]
        p["_back5"] = bool(back5 and logic < 4.5)
        if battery and fam == "sbc":
            return False, ("a Linux board cannot deep-sleep like a microcontroller: it draws hundreds of mA while on "
                           "(Zero 2 W: 350 mA typical, Raspberry Pi docs)")
        return True, f"{free} GPIO, {adc} ADC" + (", Wi-Fi" if K.spec(p, "wifi") else "")

    def accessories(p) -> list[tuple[str, str]]:
        """What a board needs before it runs this build: an OS card, a header to solder, a camera cable."""
        out = []
        if p["family"] != "sbc":
            return out
        out.append(("microsdhc", "the operating system card"))
        if "unpopulated" in str((p.get("specs") or {}).get("gpio", "")).lower():
            out.append(("header 2x20", "the GPIO header to solder on"))
        if cam and K.spec(cam, "interface") == "csi" and "zero" in p["name"].lower():
            out.append(("zero camera cable", "the Zero's smaller camera connector needs its own cable (the camera "
                                              "ships with the standard one)"))
        return out

    def acc_cost(p):
        c = 0.0
        for w, _ in accessories(p):
            a = _find_any(w)
            c += (K.price(a) or 0) if a else 0
        return c

    cands = K.family("controller", "sbc")
    if cam and K.spec(cam, "interface") == "self":
        # a camera board with its own processor can also be the controller when it has the pins
        cands = cands + [cam]
    c = _pick(ctx, sub, cands, test, "controller for the pins, radio and camera",
              key=lambda p: 0 if (cam and p["id"] == cam["id"]) else
              K.price(p) + acc_cost(p) + (3.0 if p.get("_back5") else 0))     # a level shifter costs about this
    if not c:
        d.check("SEL-CONTROLLER", False, f"no catalog controller has {gpio_total} GPIO, {need['adc']} ADC"
                + (", Wi-Fi" if wifi else "") + (" and a CSI camera port" if host == "csi" else ""), "selection")
        return
    if cam and c["id"] == cam["id"]:
        sub["notes"].append(f"the {cam['name']} runs the build itself: its own processor has the pins needed")
        sub["numbers"]["controller"] = cam["name"]
    else:
        add_part(sub, "controller board", c, 1, "cheapest board with the pins, buses and radio needed", inside=True)
        for w, why in accessories(c):
            need_part(ctx, sub, w, w, {"microsdhc": "microSD card, 16 GB or more",
                                       "header 2x20": "2 x 20 male pin header, 2.54 mm",
                                       "zero camera cable": "Raspberry Pi Zero camera cable (22-pin to 15-pin)"}[w],
                      1, why, query={"microsdhc": "microSD card", "header 2x20": "2x20 male header",
                                     "zero camera cable": "pi zero camera cable"}[w],
                      require={"microsdhc": [["text", "has", "microsd"], ["gb", ">=", 16]],
                               "header 2x20": [["text", "has", "2x20"]],
                               "zero camera cable": [["text", "has", "zero"], ["text", "has", "camera"]]}[w])
        sub["numbers"]["controller"] = c["name"]
        sub["loads"].append({"name": c["name"], "rail_v": 5, "active_ma": K.spec(c, "active_ma") or
                             (K.spec(c, "load_w", 2) / 5 * 1000), "sleep_ua": K.spec(c, "deep_sleep_ua") or
                             (K.spec(c, "idle_w", 0.5) / 5 * 1e6), "controller": True})
    sub["record"] = c
    from .electrical import logic_v
    logic = logic_v(c)
    sub["numbers"]["logic_v"] = logic
    if c.get("_back5"):                                # 5 V signals into 3.3 V pins: a level shifter between them
        i2c5 = any(q.get("drives5") and q["type"] == "i2c" for x in others for q in x["pins"])
        if i2c5:      # I2C lines are open-drain and two-way: only a BSS138-type (or I2C) shifter carries them
            need_part(ctx, sub, "i2c level shifter", "level shifter", "bidirectional I2C-safe 3.3 V / 5 V level "
                      "shifter (BSS138 type)", 1, "5 V I2C parts on the 3.3 V bus", inside=True,
                      query="i2c safe bidirectional logic level converter",
                      require=[["name", "has", ["level shift", "level-shift", "logic level"]],
                               ["name", "has", ["i2c", "bss138", "bi-directional", "bidirectional"]]])
        else:
            need_part(ctx, sub, "level shifter bidirectional", "level shifter", "5 V to 3.3 V logic level shifter",
                      1, "the 5 V parts drive lines back into 3.3 V pins", inside=True,
                      query="bidirectional level shifter",
                      require=[["name", "has", ["level shift", "level-shift", "logic level"]],
                               ["text", "has", "5v"]])
    if logic < 4.5:
        leds = [p for x in others for p in x["parts"] if p.get("family") == "led"]
        if leds:                                      # WS2812 data needs 0.7 x 5 V: a 3.3 V pin is not enough
            need_part(ctx, sub, "74ahct125", "level shifter", "3.3 V to 5 V logic level shifter (74AHCT125 or "
                      "74HCT245)", 1, "lifts the LED data line from 3.3 V to 5 V (WS2812 input high is 0.7 x VDD)",
                      inside=True, query="level shifter 3V to 5V",
                      require=[["name", "has", ["level shift", "level-shift"]], ["name", "has", ["3v to 5v", "3.3v to 5v"]]])
        for dev in need["logic5"]:
            sub["notes"].append(f"{dev} runs on 5 V and the controller's pins are 3.3 V: see the wiring sheet")
    d.check("SEL-CONTROLLER", True, f"{c['name']}: {sub['numbers']['pins_needed']} GPIO and {need['adc']} ADC needed",
            "selection")


# ------------------------------------------------------------------------------------------------ power
def size_power(ctx: Ctx, sub: dict) -> None:
    s, d = ctx.spec, ctx.design
    loads = [l for x in ctx.subs for l in x["loads"]]
    if not loads:
        sub["notes"].append("nothing draws power")
        return
    runtime_h = s.value("runtime_h")
    battery = s.has("battery") or bool(runtime_h) or s.has("handheld")
    rails = sorted({round(l["rail_v"], 1) for l in loads})
    motor12 = any(l.get("motor") and l["rail_v"] > 6 for l in loads)
    peak_ma = {v: sum(l["active_ma"] for l in loads if round(l["rail_v"], 1) == v) for v in rails}
    peak_w = sum(v * a / 1000 for v, a in peak_ma.items())
    sub["numbers"].update({"rails_v": rails, "peak_ma_by_rail": peak_ma, "peak_w": round(peak_w, 3)})
    if not battery:
        if motor12:
            sup = _pick(ctx, sub, K.family("power_supply"),
                        lambda p: (K.spec(p, "output_v") == 12 and K.spec(p, "output_a", 0) * 12 >= 1.25 * peak_w,
                                   f"{K.spec(p, 'output_v')} V {K.spec(p, 'output_a')} A against {peak_w:.1f} W x 1.25"),
                        "12 V supply for the motor")
            if sup:
                add_part(sub, "wall supply", sup, 1, "12 V for the motor; the logic runs from a 5 V buck",
                         inside=False)
                need_part(ctx, sub, "barrel jack", "DC jack", "panel-mount 5.5 x 2.1 mm DC barrel jack", 1,
                          "the supply plugs in here", inside=True, query="panel mount barrel jack 2.1mm",
                          require=[["text", "has", "barrel"], ["flag", "barrel_21"]])
                buck = _pick(ctx, sub, K.family("regulator"),
                             lambda p: (str(K.spec(p, "type", "")).lower().startswith("buck") and
                                        (K.spec(p, "vin_max") or 0) >= 13 and (K.spec(p, "iout_a") or 0) * 1000 >=
                                        1.25 * sum(a for v, a in peak_ma.items() if v <= 5.5),
                                        f"{K.spec(p, 'type')} {K.spec(p, 'vin_min')}-{K.spec(p, 'vin_max')} V in, "
                                        f"{K.spec(p, 'iout_a')} A"), "5 V buck from 12 V")
                if buck:
                    add_part(sub, "5 V regulator", buck, 1, "5 V for the logic from the 12 V supply", inside=True)
            ok = sup is not None
        else:
            ctrl0 = next((x.get("record") for x in ctx.subs if x["block"] == "controller"), None) or {}
            port0 = str((ctrl0.get("specs") or {}).get("usb", "")).lower()

            def plug_fits(p):
                plug = str((p.get("specs") or {}).get("connector", "")).lower()
                return ("usb-c" in plug) == ("usb-c" in port0 or port0.startswith("c") or "type-c" in port0)                     if port0 and ("usb" in plug or "micro" in plug) else True
            sup = _pick(ctx, sub, K.family("power_supply"),
                        lambda p: (abs(K.spec(p, "output_v", 0) - 5) < 0.6 and K.spec(p, "output_a", 0) * 1000 >=
                                   1.25 * sum(peak_ma.values()),
                                   f"{K.spec(p, 'output_v')} V {K.spec(p, 'output_a')} A against "
                                   f"{sum(peak_ma.values()):.0f} mA x 1.25"
                                   + ("" if plug_fits(p) else "; its plug needs an adapter to the board")),
                        "5 V USB supply", key=lambda p: K.order_cost(p) + (0 if plug_fits(p) else 3.0))
            if sup:
                ctrl = next((x.get("record") for x in ctx.subs if x["block"] == "controller"), None) or {}
                port = str((ctrl.get("specs") or {}).get("usb", "")).lower()
                plug = str((sup.get("specs") or {}).get("connector", "")).lower()
                fits = plug_fits(sup)
                if fits or not port:
                    add_part(sub, "USB supply", sup, 1, "5 V for everything, into the controller's USB port",
                             inside=False)
                else:
                    add_part(sub, "USB supply", sup, 1, "5 V for everything", inside=False)
                    need_part(ctx, sub, "", "plug adapter", f"USB adapter from the supply's plug ({plug.split(' ')[0]}) "
                              f"to the board's {port.split(' ')[0]} port, {sum(peak_ma.values()) / 1000 * 1.25:.1f} A "
                              "or more", 1, "the supply's plug does not fit the board")
            ok = sup is not None
        if not ok:                         # the catalog has no supply big enough: say exactly what to buy
            v = 12 if motor12 else 5
            need_part(ctx, sub, "", "wall supply", f"{v} V wall supply, {peak_w * 1.25 / v:.1f} A or more", 1,
                      f"{peak_w:.1f} W peak x 1.25", query=f"{v}V power supply",
                      require=[["name", "has", ["power supply", "adapter", "wall"]],
                               ["volts", "~", v, 0.3 if v < 6 else 0.6], ["amps", ">=", round(peak_w * 1.25 / v, 2)]],
                      family="power_supply")
        d.check("SEL-POWER", True, f"wall supply for {peak_w:.1f} W peak" + ("" if ok else " (spec line, not priced)"),
                "selection")
        return
    # battery: average current from the duty cycle, then the cheapest battery that lasts
    interval = s.value("interval_s")
    awake_s = ctx.assume("awake_s_per_reading", 4.0, "s", "time awake per reading: wake, read, join Wi-Fi and send "
                                                          "(a Wi-Fi join takes 1 to 3 s)") if interval else None
    if interval:
        duty = min(1.0, awake_s / interval)
    else:
        duty = ctx.assume("duty_cycle", 0.25 if any(l.get("motor") for l in loads) else 1.0, "1",
                          "share of the time it is busy (no reading interval in the request)")
    wifi_ma = 0
    if s.has("wifi"):
        wifi_ma = ctx.assume("wifi_tx_avg_ma", 120, "mA", "average extra current while the radio joins and sends "
                                                          "(ESP32-class datasheets give 100 to 350 mA peaks)")
    avg_ma = sum((l["active_ma"] + (wifi_ma if l.get("controller") else 0)) * duty + l.get("sleep_ua", 0) / 1000 *
                 (1 - duty) for l in loads)
    reg_q = ctx.assume("regulator_quiescent_ua", 100, "uA", "the board's voltage regulator and power LED while "
                                                            "asleep; development boards vary widely")
    avg_ma += reg_q / 1000 * (1 - duty)
    sub["numbers"].update({"duty": duty, "avg_ma": round(avg_ma, 4)})
    want_h = runtime_h or ctx.assume("runtime_h", 8, "h", "no runtime in the request; a working day")
    margin = ctx.assume("battery_margin", 1.25, "1", "capacity margin for cold, ageing and the cutoff voltage")

    def test(p):
        cap = K.spec(p, "capacity_mah")
        if not cap:
            return False, "capacity not shown"
        r = ctx.calc("power_motors.battery_runtime", {"capacity": f"{cap / 1000} A*h", "current": f"{avg_ma / 1000} A",
                                                       "usable_fraction": 0.8})
        h = (r or {}).get("runtime", 0)
        peak_a = sum(peak_ma.values()) / 1000
        maxa = K.spec(p, "max_discharge_a")
        p["_rt"] = h
        okc = maxa is None or maxa >= peak_a
        return h >= want_h * margin and okc, (f"{h:.1f} h against {want_h:g} h x {margin:g}"
                                              + (f"; {maxa:g} A max against {peak_a:.2f} A peak" if maxa else ""))

    def total(p):
        extra = 0
        if p.get("specs", {}).get("chemistry", "").lower().startswith("li") and K.spec(p, "cells", 1) == 1:
            for w in ("18650 holder", "charger"):
                q = _find_any(w) if "holder" not in w or "18650" in p["name"].lower() else None
                extra += K.price(q) if q and K.price(q) else 0
        return K.price(p) + extra
    bat = _pick(ctx, sub, K.family("battery"), test, "battery for the runtime", key=total)
    if not bat:
        need_mah = avg_ma * want_h * margin / 0.8
        need_part(ctx, sub, "", "battery", f"1S lithium battery, {need_mah:.0f} mAh or more, with protection", 1,
                  f"{avg_ma:.2f} mA average for {want_h:g} h x {margin:g}, 80 % usable",
                  query=f"lithium ion polymer battery 3.7V {int(need_mah)}mAh",
                  require=[["name", "has", ["battery", "cell"]], ["volts", "~", 3.7, 0.1],
                           ["mah", ">=", round(need_mah)]], family="battery")
        d.check("SEL-POWER", True, f"no catalog battery is big enough: the bill names a {need_mah:.0f} mAh cell "
                                   "(not priced)", "selection")
        sub["numbers"]["runtime_h"] = round(want_h * margin, 1)
        return
    add_part(sub, "battery", bat, 1, f"lasts {bat['_rt']:.0f} h at {avg_ma:.2f} mA average", inside=True)
    sub["numbers"]["runtime_h"] = round(bat["_rt"], 1)
    if "18650" in bat["name"].lower() or "18650" in bat["id"]:
        h = _find_any("18650 holder")
        if h:
            add_part(sub, "battery holder", h, 1, "holds the 18650 cell", inside=True)
    chem = str(K.spec(bat, "chemistry", "")).lower()
    if chem.startswith("li"):
        ch = _find_any("charger") or K.cheapest(K.family("charger"))
        if ch:
            add_part(sub, "charger", ch, 1, "charges the cell over USB, with protection", inside=True)
        if any(v >= 4.5 for v in rails) and K.spec(bat, "cells", 1) == 1:
            boost = _pick(ctx, sub, K.family("regulator"),
                          lambda p: (str(K.spec(p, "type", "")).lower().startswith("boost"),
                                     f"{K.spec(p, 'type')}"), "5 V boost from the cell")
            if boost:
                add_part(sub, "5 V boost", boost, 1, "5 V for the 5 V parts from the 3.7 V cell", inside=True)
    d.check("SEL-POWER", True, f"{bat['name']}: {bat['_rt']:.0f} h at {avg_ma:.2f} mA average "
                               f"(asked {want_h:g} h)", "selection")


def run(ctx: Ctx, items: list[dict]) -> list[dict]:
    """Size every sub-assembly; the controller and power go last."""
    subs = [new_sub(i) for i in items]
    ctx.subs = subs
    ammo = next((x for x in subs if x["block"] == "ammo"), None)
    for sub in subs:
        b = sub["block"]
        if b in SIZERS:
            ctx.cur = sub
            ctx.ledger.emit("note", msg=f"sizing {sub['name']} ({b})")
            SIZERS[b](ctx, sub)
    # a sub-assembly only the planner asked for, with nothing to do, is dropped (not failed)
    for sub in list(subs):
        if str(sub.get("origin", "")).startswith("model") and not sub["parts"] and sub["block"] in SIZERS:
            ctx.design.checks = [c for c in ctx.design.checks if not c.id.startswith(f"SEL-{_tag(sub)}")]
            ctx.ledger.emit("note", msg=f"{sub['name']} ({sub['block']}), added by the planner, had nothing to "
                                        "size; left out")
            subs.remove(sub)
    for sub in subs:
        if sub["block"] == "elastic_launcher":
            ctx.cur = sub
            size_launcher(ctx, sub, ammo)
    for sub in subs:
        if sub["block"] == "lift":
            ctx.cur = sub
            from .lift import size_lift
            size_lift(ctx, sub)
    for sub in subs:
        if sub["block"] == "controller":
            ctx.cur = sub
            if ctx.lift is not None:
                sub["notes"].append("the lift's flight controller is the controller")
                continue
            size_controller(ctx, sub)
    for sub in subs:
        if sub["block"] == "power":
            ctx.cur = sub
            if ctx.lift is not None:
                sub["notes"].append("the lift's flight battery powers everything; the flight controller makes 5 V")
                continue
            size_power(ctx, sub)
    if ctx.picker is not None:
        from . import compat
        compat.fit(ctx, compat.build_slots(ctx), record=True)
    ctx.subs = subs
    return subs
