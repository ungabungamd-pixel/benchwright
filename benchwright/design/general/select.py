"""Stage 3: choose the actuators, sensors, controller and power for every sub-assembly, from the requirements and
engcalc.

Each block has a sizer. A sizer works out what its sub-assembly needs (a torque, a force, a resolution, a runtime)
with engcalc calculators recorded in the ledger, then buys the part live (live.py): the shops are searched, each
listing's stated values are read, the sizer's own check runs on them with the margins in rules/actuators.json, and
the cheapest listing that passes is bought. Every value a sizer had to assume (no request words and no listing value
for it) is recorded with its reason and shown in the report. A listing that states no value for something a check
needs fails that check ("not stated"); it is never guessed into a pass. Standard fasteners and stock material come
from data/stock.json.

The controller and power are chosen last, from what everything else needs: the pins and buses, the radio, the
rails, and the current budget against the runtime asked for.
"""
from __future__ import annotations

import math
import re

from ..ledger import CalcFailed
from . import live as LV
from . import stock as K
from . import learned as LR

G = 9.80665


def _heaviest(m) -> float | None:
    """A stated mass as one number: a listing that states one per variant counts as its heaviest."""
    if isinstance(m, (list, tuple)):
        m = max((x for x in m if isinstance(x, (int, float))), default=None)
    return float(m) if isinstance(m, (int, float)) else None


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
        self.assumptions: list[dict] = []
        self.not_grounded: list[dict] = []
        self.subs: list[dict] = []
        self.picker = None                     # benchwright.picker.Picker, set by the pipeline
        self.pick_sources = None               # a subset of the picker's sources while exploring options
        self.lift = None                       # the lift design, when the build lifts itself
        self.bought: dict = {}                 # id(pick) -> how it was bought, so compat can buy it again to fit
        self.fit: list[dict] = []              # how the bought parts fit each other (compat.fit)
        self.unstated: list[dict] = []         # values the design needed that a bought part's listing does not state

    def buy(self, sub: dict, rs, extra=None, rank=None, alternates: int = 0):
        """A specific product for a requirement set, with proof (benchwright.picker), or a generic, unverified
        pick when this run has no part lookup."""
        if self.picker is None:
            from ...picker import Pick
            return Pick(role=rs.role, reqset=rs.to_dict(), listing=None, proof=[], qty=rs.qty,
                        status="generic, unverified", notes=["no part lookup in this run"])
        rs = with_role_rules(rs)
        pk = self.picker.pick(rs, extra, self.pick_sources, rank=rank, alternates=alternates)
        self.bought[id(pk)] = {"pk": pk, "rs": rs, "extra": extra, "rank": rank, "sources": self.pick_sources,
                               "sub": sub}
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
            if getattr(self, "screening", False):         # a candidate listing's values: that candidate fails
                return None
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
    rs.reqs = ([Req("product", "has_any", r["is"], "", f"the listing is a {rs.role}", "rules/roles.json")]
               if r["is"] else []) + \
        ([Req("product", "has_none", r["not"], "", f"the {rs.role} itself, not a spare, kit or accessory",
              "rules/roles.json")] if r["not"] else []) + list(rs.reqs)
    return rs


def Listing_(d: dict):
    from ...picker import Listing
    return Listing.from_dict(d)


def new_sub(item: dict) -> dict:
    return {"name": item["name"], "block": item["block"], "shape": item.get("shape"), "purpose": item["purpose"],
            "params": dict(item.get("params") or {}), "args": dict(item.get("args") or {}),
            "origin": item.get("origin"), "parts": [], "numbers": {}, "loads": [], "pins": [], "inside": [],
            "notes": [], "firmware": []}


def add_part(sub: dict, role: str, p: dict, qty: float = 1, why: str = "", inside: bool | None = None) -> dict:
    pk = p.get("_pk")
    if pk is not None and pk.listing:            # bought live: whole listings (a pack of 4 covers 4)
        if pk.qty != qty:
            pk.qty = qty
            from ...picker import extract as X
            pack = int(max(X.number(X.read(Listing_(pk.listing)).get("pack_qty")) or [1]))
            pk.packs = math.ceil(qty / pack)
        used, qty = qty, pk.packs
        if used != qty:
            why = (why + "; " if why else "") + f"{used:g} used"
    moq = (p.get("specs") or {}).get("min_order_qty")
    if isinstance(moq, (int, float)) and moq > qty:
        why = (why + "; " if why else "") + f"the shop sells at least {moq:g}"
        qty = moq
    line = {"role": role, "id": p["id"], "name": p["name"], "qty": qty, "unit_price": K.price(p),
            "mass_g": _heaviest(p.get("mass_g")), "source": p.get("price_source") or "", "datasheet": p.get("datasheet") or "",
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
        from ...picker.model import product_name
        mass = proven(pk, "mass_g")                    # its own listing, else another listing of the same product
        rec = {"id": "pick-" + re.sub(r"[^a-z0-9]+", "-", (L.shop + " " + L.title).lower()).strip("-")[:60],
               "name": f"{product_name(L.title)} ({L.shop})", "family": rs["role"], "price_usd": L.price_usd,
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


def _f(x, d=3) -> str:
    return f"{x:.{d}g}"


# ------------------------------------------------------------------------------------------------ actuators
def _rule(kind: str, key: str, why_key: str | None = None):
    """A sizing margin from rules/actuators.json, listed in the report with its reason."""
    r = LV.actuator(kind)
    return r[key]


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
    sf = ctx.assume("motor_torque_sf", _rule("stepper", "safety_factor"), "1", _rule("stepper", "safety_factor_why"))
    need_ncm = need * sf * 100
    sub["numbers"].update({"platter_mm": platter_d, "load_kg": load_kg, "inertia_kgm2": (I or {}).get("inertia"),
                           "torque_need_ncm": round(need * 100, 4), "torque_need_sf_ncm": round(need_ncm, 4),
                           "view_step_deg": step_deg, "rpm": rpm})
    frac = ctx.assume("stepper_torque_at_speed", _rule("stepper", "torque_at_speed_fraction"), "1",
                      _rule("stepper", "torque_at_speed_why"))
    micro = ctx.assume("microsteps", _rule("stepper", "microsteps"), "1", _rule("stepper", "microsteps_why"))

    def geared_test(p):                    # a geared stepper sold with its ULN2003 board
        t = K.spec(p, "pull_in_torque_ncm") or K.spec(p, "holding_torque_ncm")
        spr = K.spec(p, "steps_per_rev_output")
        gr, sd = K.spec(p, "gear_ratio"), K.spec(p, "step_deg")
        out = 360 / spr if spr else sd / gr
        mx = K.spec(p, "no_load_rpm")
        ok = t >= need_ncm and out <= step_deg / 4 and (mx is None or mx >= rpm)
        return ok, f"{_f(t)} N*cm against {_f(need_ncm)}; {out:.3g} deg per step at the output" + (
            f"; {mx:g} rpm max" if mx else "")

    def nema_test(p):
        t = K.spec(p, "holding_torque_ncm") * frac
        ok = t >= need_ncm and K.spec(p, "step_deg") / micro <= step_deg / 4
        return ok, (f"{_f(t)} N*cm at speed ({frac:g} x holding) against {_f(need_ncm)}; "
                    f"{K.spec(p, 'step_deg')} deg full step / {micro:g}")

    kit = LV.choose(ctx, sub, "geared stepper", "28byj-48 stepper motor uln2003 driver", geared_test,
                    "geared stepper with its driver board, for the turntable torque and step size",
                    alt=["28byj-48 5v stepper motor with uln2003 driver board"], generic=False)
    nema = LV.choose(ctx, sub, "stepper motor", "nema 17 stepper motor", nema_test,
                     "stepper for the turntable torque and step size", states=["holding_torque_ncm", "step_deg"],
                     generic=False, alt=["nema17 stepper motor 1.8 deg"])
    drv = None
    if nema is not None:
        drv = _stepper_driver(ctx, sub, nema, quiet=False)
    totals = []
    if kit is not None:
        totals.append((K.price(kit), "kit", kit))
    if nema is not None and drv is not None:
        totals.append((K.price(nema) + K.price(drv), "nema", nema))
    if not totals:
        d.check(f"SEL-{_tag(sub)}-MOTOR", False, f"{sub['name']}: no listing gives {_f(need_ncm)} N*cm with "
                                                 f"{step_deg / 4:g} deg steps", "selection")
        return
    _, how, m = min(totals, key=lambda t: t[0])
    if how == "kit":
        m["family"] = "stepper_geared"
        add_part(sub, "motor", m, 1, f"cheapest motor (with its driver board) giving {_f(need_ncm)} N*cm and fine "
                                     "enough steps", inside=False)
        sub["notes"].append(f"{m['name']} comes with its ULN2003 driver board")
        _motor_load(ctx, sub, m, {"name": "its ULN2003 board"})
        spr = K.spec(m, "steps_per_rev_output") or 360 / (K.spec(m, "step_deg") / K.spec(m, "gear_ratio"))
        sub["numbers"]["steps_per_rev"] = spr
    else:
        m["family"] = "motor_stepper"
        add_part(sub, "motor", m, 1, f"cheapest stepper (with its driver) giving {_f(need_ncm)} N*cm", inside=False)
        add_part(sub, "motor driver", drv, 1, "drives this motor", inside=True)
        _motor_load(ctx, sub, m, drv)
        sub["numbers"]["steps_per_rev"] = 360 / K.spec(m, "step_deg", 1.8) * micro
    d.check(f"SEL-{_tag(sub)}-TORQUE", True, f"{sub['name']}: {m['name']} meets the {_f(need_ncm)} N*cm need "
                                             f"(worked-out {_f(need * 100)} N*cm x {sf:g})", "selection")
    # bearing that carries the platter so the motor shaft only turns it
    bw = (load_kg + platter_kg) * G
    shaft_d = K.spec(m, "shaft_d_mm") or ctx.assume("motor_shaft_mm", 5, "mm", "the motor listing states no shaft "
                                                    "diameter; 5 mm (NEMA 17 and 28BYJ-48 standard shafts)")

    def btest(p):
        sl = K.spec(p, "static_load_n")
        if sl is None and K.spec(p, "weight_rating_lb"):
            sl = K.spec(p, "weight_rating_lb") * 4.4482216      # the maker's weight rating, as a static load
        od = K.spec(p, "od_mm")
        if sl is None:
            return False, "not stated"
        if od and od <= 30:                          # the platter's hub goes in the bore, round the motor shaft
            wall = (K.spec(p, "bore_mm", 8) - 0.3 - (shaft_d + 0.3)) / 2
            if wall < 1.35:
                return False, (f"its {K.spec(p, 'bore_mm')} mm bore leaves a {wall:.2f} mm hub wall round the "
                               f"{shaft_d:g} mm shaft, under 3 printed lines (1.35 mm)")
        big = od and od >= 0.5 * platter_d
        return sl >= 3 * bw and (big or platter_d <= 130), (f"static load {sl:g} N against {3 * bw:.0f} N (3 x the "
                                                            f"load); OD {od} mm for a {platter_d:g} mm platter")
    q = "lazy susan turntable bearing" if platter_d > 130 else "608zz ball bearing"
    b = LV.choose(ctx, sub, "bearing", q, btest, "bearing under the platter", states=["od_mm"],
                  alt=["6000zz ball bearing", "turntable bearing 4 inch"] if platter_d <= 130 else
                  ["lazy susan bearing 6 inch", "turntable swivel bearing"])
    if b:
        b["family"] = "bearing"
        add_part(sub, "bearing", b, 1, "carries the platter's weight", inside=False)
        sub["numbers"]["bearing_od_mm"] = K.spec(b, "od_mm")
    else:
        d.check(f"SEL-{_tag(sub)}-BEARING", False, f"{sub['name']}: no listing proves a bearing carries "
                                                   f"{3 * bw:.0f} N", "selection")


def _stepper_driver(ctx: Ctx, sub: dict, m: dict, quiet: bool) -> dict | None:
    """The cheapest stepper driver that carries the motor's current (rules/actuators.json); a TMC22xx silent driver
    when the build records sound."""
    cur = K.spec(m, "rated_current_a") or K.spec(m, "current_a")
    frac = _rule("stepper", "driver_current_fraction")
    need_a = (cur or 1.0) * frac
    if cur is None:
        ctx.assume("stepper_rated_current_a", 1.0, "A", "the stepper's listing states no rated current; 1 A taken "
                   "for the driver check (NEMA 17 motors run 0.4 to 2 A)")

    def test(p):
        a = K.spec(p, "current_a_cont")
        return a >= need_a, f"{a:g} A against {need_a:.2f} A ({frac:g} x the motor's {cur or 1.0:g} A)"
    q = "tmc2209 stepper motor driver" if quiet else "a4988 stepper motor driver"
    p = LV.choose(ctx, sub, "motor driver", q, test, "stepper driver for the motor's current",
                  states=["current_a_cont"], reqs=[LV.words_req("drives", ["stepper"], "it drives a stepper")],
                  alt=["drv8825 stepper driver", "tmc2208 stepper driver"] if not quiet else ["tmc2208 stepper driver"],
                  inside=True, generic=False)
    if p is not None:
        p["family"] = "motor_driver"
        if quiet:
            sub["notes"].append("a TMC22xx driver is used because the build records sound: its StealthChop mode runs "
                                "the stepper near silently")
    return p


def _tag(sub: dict) -> str:
    return re.sub(r"[^A-Z0-9]+", "-", sub["name"].upper()).strip("-")[:14]


def _load_ma(ctx: Ctx, p: dict, key: str, default: float, why: str) -> float:
    """A current the power budget needs, from the part's listing; when the listing states none, a stated default
    listed with the assumptions (the verification flags the part)."""
    v = K.spec(p, key)
    if isinstance(v, (int, float)):
        return float(v)
    tag = re.sub(r"[^a-z0-9]+", "_", (p.get("family") or "part").lower())
    unit = next((u for sfx, u in (("_ma", "mA"), ("_ua", "uA"), ("_a", "A"), ("_w", "W"), ("_v", "V"))
                 if key.endswith(sfx)), "")
    ctx.assume(f"{tag}_{key}", default, unit,
               f"{p.get('name', 'the part')[:60]}: its listing states no {key.replace('_', ' ')}; {why}")
    sub_unstated = getattr(ctx, "unstated", None)
    if sub_unstated is not None:
        sub_unstated.append({"part": p.get("name"), "key": key, "taken": default})
    return default


def _motor_load(ctx: Ctx, sub: dict, m: dict, drv: dict | None) -> None:
    fam = m["family"]
    if fam == "stepper_geared":
        v = K.spec(m, "supply_v") or 5
        r = K.spec(m, "phase_resistance_ohm")
        ma = (2 * v / r * 1000) if r else _load_ma(ctx, m, "active_ma", 240, "a 28BYJ-48 draws about 240 mA with "
                                                   "two coils on at 5 V (its 21 ohm coils)")
        sub["loads"].append({"name": m["name"], "rail_v": v, "active_ma": round(ma), "sleep_ua": 0, "motor": True})
        sub["pins"].append({"type": "gpio", "n": 4, "device": m["name"] + " via " + (drv or {}).get("name", "driver"),
                            "logic_v": 3.3})
    elif fam == "motor_stepper":
        cur = K.spec(m, "rated_current_a") or 1.0
        r = K.spec(m, "phase_resistance_ohm")
        w = (2 * cur ** 2 * r / 0.85) if r else 2 * cur * 12 * 0.6
        sub["loads"].append({"name": m["name"], "rail_v": 12, "active_ma": round(w / 12 * 1000), "sleep_ua": 0,
                             "motor": True, "note": "supply power taken as the copper loss of both coils at rated "
                                                    "current over 85 % driver efficiency (a chopper driver draws "
                                                    "less from the supply than the coil current)"})
        sub["pins"].append({"type": "gpio", "n": 3, "device": (drv or {}).get("name", "stepper driver") + " STEP/DIR/EN",
                            "logic_v": 3.3})
    elif fam == "servo":
        stall = K.spec(m, "stall_current_a")
        ma = stall * 1000 * 0.5 if stall else _load_ma(ctx, m, "active_ma", 350, "a standard servo draws a few "
                                                       "hundred mA moving under load")
        sub["loads"].append({"name": m["name"], "rail_v": 5, "active_ma": round(ma), "sleep_ua": 0, "motor": True})
        sub["pins"].append({"type": "pwm", "n": 1, "device": m["name"], "logic_v": 3.3})
    elif fam == "motor_dc_gear":
        stall = K.spec(m, "stall_current_a")
        ma = stall * 1000 * 0.5 if stall else _load_ma(ctx, m, "active_ma", 500, "a small gear motor under load")
        sub["loads"].append({"name": m["name"], "rail_v": K.spec(m, "supply_v") or 6, "active_ma": round(ma),
                             "sleep_ua": 0, "motor": True})
        sub["pins"].append({"type": "pwm", "n": 2, "device": (drv or {}).get("name", "driver"), "logic_v": 3.3})
    elif fam in ("linear_actuator", "solenoid"):
        cur = K.spec(m, "current_a")
        ma = cur * 1000 if cur else _load_ma(ctx, m, "active_ma", 2000 if fam == "linear_actuator" else 1000,
                                             "small 12 V actuators draw 1 to 3 A under load")
        sub["loads"].append({"name": m["name"], "rail_v": K.spec(m, "supply_v") or 12, "active_ma": round(ma),
                             "sleep_ua": 0, "motor": True})
        sub["pins"].append({"type": "gpio", "n": 2 if fam == "linear_actuator" else 1,
                            "device": (drv or {}).get("name", "driver"), "logic_v": 3.3})


PAPER_MM = {"a5": (210, 148), "a4": (297, 210), "a3": (420, 297), "letter": (279, 216), "legal": (356, 216)}


def size_linear(ctx: Ctx, sub: dict) -> None:
    s, d = ctx.spec, ctx.design
    t = s.request.lower()
    axes = 3 if re.search(r"\bcnc\b|3[- ]axis", t) else 2 if re.search(
        r"\b(?:plotters?|drawbots?|draw(?:ing)? (?:robot|machine)|engravers?|xy\b|draws? on|writes? on)", t) else 1
    paper = next((k for k in PAPER_MM if re.search(rf"\b{k}\b", t)), None)
    if axes > 1 and not s.value("travel_mm"):
        travel = ctx.assume("travel_mm", float(PAPER_MM[paper][0]) if paper else 300.0, "mm",
                            f"the long side of {paper.upper() if paper != 'letter' else 'Letter'} paper" if paper
                            else "no size in the request; a 300 mm desktop bed")
    else:
        travel = s.value("travel_mm") or ctx.assume("travel_mm", 500, "mm", "no travel in the request; 500 mm assumed")
    sub["numbers"]["axes"] = axes
    load = s.value("load_kg") or (ctx.assume("xy_head_kg", 0.3, "kg", "the pen or tool head and the other axis' "
                                                                   "moving parts") if axes > 1 else
                                  ctx.assume("linear_load_kg", 1.0, "kg", "no load in the request; 1 kg assumed"))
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
    sf = ctx.assume("motor_torque_sf", _rule("stepper", "safety_factor"), "1", _rule("stepper", "safety_factor_why"))
    teeth = 20
    pitch = LV.component("belts")["gt2"]["pitch_mm"]
    pulley_d = teeth * pitch / math.pi / 1000          # GT2 20T pitch diameter = 20 x 2 mm / pi
    drive = ctx.calc("power_motors.linear_axis_drive", {"force": f"{force} N", "linear_speed": f"{speed} m/s",
                                                        "pulley_diameter": f"{pulley_d} m", "efficiency": 0.9})
    need = (drive or {}).get("motor_torque", 0.05) * sf * 100
    sub["numbers"].update({"travel_mm": travel, "load_kg": load, "force_n": round(force, 3), "speed_mps": speed,
                           "torque_need_sf_ncm": round(need, 3), "motor_rpm": (drive or {}).get("motor_speed"),
                           "vertical": vertical})
    quiet = s.has("quiet") or bool(re.search(r"video|film|camera", s.request.lower()))
    frac = ctx.assume("stepper_torque_at_speed", _rule("stepper", "torque_at_speed_fraction"), "1",
                      _rule("stepper", "torque_at_speed_why"))
    micro = ctx.assume("microsteps", _rule("stepper", "microsteps"), "1", _rule("stepper", "microsteps_why"))

    def test(p):
        t = K.spec(p, "holding_torque_ncm") * frac
        return t >= need, f"{_f(t)} N*cm at speed ({frac:g} x holding) against {_f(need)}"
    mot = LV.choose(ctx, sub, "stepper motor", "nema 17 stepper motor", test, "stepper for the belt axis",
                    states=["holding_torque_ncm", "step_deg"], alt=["nema17 stepper motor 1.8 deg"])
    if not mot:
        d.check(f"SEL-{_tag(sub)}-MOTOR", False, f"{sub['name']}: no listing proves a stepper gives {_f(need)} N*cm",
                "selection")
        return
    mot["family"] = "motor_stepper"
    per = f"; one per axis ({'X, Y and Z' if axes == 3 else 'X and Y'})" if axes > 1 else ""
    add_part(sub, "motor", mot, axes, f"cheapest stepper giving {_f(need)} N*cm" + per, inside=False)
    drv = _stepper_driver(ctx, sub, mot, quiet)
    if drv:
        add_part(sub, "motor driver", drv, axes, "drives the stepper" + per, inside=True)
    else:
        LV.need(ctx, sub, "motor driver", "stepper motor driver", [LV.words_req("drives", ["stepper"], "drives a stepper")],
                why="drives the stepper", inside=True, qty=axes)
    for _ in range(axes):
        _motor_load(ctx, sub, mot, drv)
    d.check(f"SEL-{_tag(sub)}-TORQUE", True, f"{sub['name']}: {mot['name']} meets {_f(need)} N*cm", "selection")
    res = ctx.calc("power_motors.stepper_resolution", {"step_angle": f"{K.spec(mot, 'step_deg', 1.8)} deg",
                                                      "microsteps": micro, "pulley_teeth": teeth,
                                                      "belt_pitch": f"{pitch} mm"},
                   {"resolution": "mm"})                 # engcalc's default unit for it is um
    if res:
        sub["numbers"]["resolution_mm"] = res.get("resolution")
        sub["numbers"]["steps_per_mm"] = res.get("steps_per_mm")
    rail_len = travel + 80 + 2 * 8
    belt_len = 2 * rail_len + 60
    shaft = K.spec(mot, "shaft_d_mm") or 5
    sub["numbers"].update({"rail_len_mm": rail_len, "belt_len_mm": belt_len})
    Rq = __import__("benchwright.picker", fromlist=["Req"]).Req
    LV.need(ctx, sub, "rail", f"2020 v-slot aluminum extrusion {int(math.ceil(rail_len / 100.0) * 100)}mm",
            [Rq("length_mm", ">=", rail_len, "mm", f"{travel:g} mm travel + the carriage and both ends", "travel"),
             LV.words_req("has", ["v-slot"], "the V-slot profile the wheels run in")],
            why=f"{rail_len:.0f} mm of rail guides the carriage" + (" on each axis" if axes > 1 else ""),
            alt=["v-slot 2020 linear rail"], qty=axes)
    LV.need(ctx, sub, "carriage wheels", "v-slot wheel kit with bearings", [LV.words_req("has", ["v-slot"], "runs in "
            "the V-slot")], qty=4 * axes, why="the carriage rolls on four wheels" + (" on each axis" if axes > 1 else ""),
            alt=["openbuilds v wheel kit"])
    LV.need(ctx, sub, "eccentric spacers", "eccentric spacer 6mm v-slot", [LV.words_req("has", ["eccentric"],
            "takes up the wheel play")], qty=2 * axes, why="two wheels on eccentrics take up the play")
    LV.need(ctx, sub, "belt", "gt2 timing belt 6mm", [Rq("width_mm", "==", 6, "mm", "fits the 6 mm pulley", "GT2"),
                                                      Rq("length_mm", ">=", belt_len, "mm", "a closed loop round the "
                                                         "pulley and the idler", "the rail length"),
                                                      LV.words_req("has", ["gt2"], "the GT2 profile the pulley has")],
            why="closed loop round the pulley and the idler", alt=["gt2 belt 6mm 5m"], qty=axes)
    LV.need(ctx, sub, "pulley", f"gt2 pulley 20 teeth {shaft:g}mm bore", [
        Rq("teeth", "==", teeth, "", "the tooth count the resolution is worked out with", "power_motors.stepper_resolution"),
        Rq("bore_mm", "==", shaft, "mm", "fits the motor shaft", "the motor's listing"),
        LV.words_req("has", ["gt2"], "the GT2 profile"),
        Rq("has", "has_none", ["idler"], "", "grips the motor shaft; an idler spins free on its bearing", "the drive")],
        why=f"{teeth} teeth on the motor shaft", qty=axes)
    LV.need(ctx, sub, "idler", "gt2 idler pulley 6mm belt", [LV.words_req("has", ["gt2", "idler"], "returns the belt")],
            why="returns the belt at the far end", qty=axes)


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


def _switch(ctx: Ctx, sub: dict, amps: float, what: str, n: int = 1) -> dict:
    """A logic-level MOSFET switch board (with its flyback diode) for a load a pin cannot drive (rules/electrical.json
    ERC-INDUCTIVE-SWITCH); one per load when n loads switch on their own."""
    Rq = __import__("benchwright.picker", fromlist=["Req"]).Req
    line = LV.need(ctx, sub, "MOSFET switch", "mosfet switch module logic level", [
        Rq("current_a", ">=", round(amps, 2), "A", f"carries the {what}'s current with margin", "rules/electrical.json"),
        LV.words_req("has", ["mosfet", "logic level"], "a logic pin switches it")],
        why=f"lets a logic pin switch the {what}" + (f"; one for each of the {n}" if n > 1 else ""), inside=True,
        alt=["mosfet trigger switch module pwm"], qty=n)
    sub["pins"].append({"type": "gpio", "n": n, "device": line["name"], "logic_v": 3.3})
    return line


def count_of(text: str, nouns: str, default: int = 1) -> int:
    """How many of a thing the request asks for: "4 pumps", "two servos", "a pan-tilt" (two axes)."""
    t = text.lower()
    m = re.search(r"\b(\d+|one|two|three|four|five|six|seven|eight)[- ](?:\w+[- ]){0,2}?(?:" + nouns + r")\b", t)
    if m:
        return int(_NUM.get(m.group(1)) or m.group(1))
    return default


SERVO_V = 5.0                                      # every servo runs on the 5 V rail (_motor_load)


def servo_listed(ctx: Ctx, need_ncm: float) -> float:
    """The stall torque a servo's listing must state for `need_ncm` on the 5 V rail: listings state it at their rated
    voltage (rules/actuators.json), and the torque scales with the supply voltage."""
    rv = ctx.assume("servo_rated_v", _rule("servo", "rated_v"), "V", _rule("servo", "rated_v_why"))
    return need_ncm * max(1.0, rv / SERVO_V)


def size_positioner(ctx: Ctx, sub: dict) -> None:
    arm = sub["params"].get("arm_m") or ctx.assume("servo_arm_m", 0.05, "m", "lever arm from the servo axis")
    # the mass it moves: the planner's stated value; on a mount that aims what it carries (pan, tilt, point), the
    # request's own payload ("a 600 g camera"); else the default
    aims = re.search(r"\bpan\b|\btilt|\baim|\bpoint", ctx.spec.request.lower())
    mass = sub["params"].get("load_kg") or (ctx.spec.value("load_kg") if aims else None) or \
        ctx.assume("servo_load_kg", 0.1, "kg", "mass the servo moves")
    t = ctx.calc("power_motors.robot_arm_joint_torque", {"link_length": f"{arm} m", "link_mass": "0.01 kg",
                                                        "payload_mass": f"{mass} kg", "angle": "0 deg",
                                                        "angular_acceleration": "5 rad/s^2"})
    sf = ctx.assume("servo_sf", _rule("servo", "safety_factor"), "1", _rule("servo", "safety_factor_why"))
    need = (t or {}).get("total_torque", 0.05) * 100 * sf
    sub["numbers"]["servo_torque_need_ncm"] = round(need, 2)
    need = servo_listed(ctx, need)                     # the torque its listing must state, at its rated voltage
    sub["numbers"].update({"servo_torque_listed_ncm": round(need, 2), "load_kg": mass, "arm_mm": round(arm * 1000)})
    t = ctx.spec.request.lower()
    hand = re.search(r"\b(?:robot(?:ic)? )?hands?\b|\bfingers?\b", t) and not re.search(r"\bhand-?held\b", t)
    # a pan-tilt, or a laser dot that roams a floor (it needs both axes), takes two
    n = 2 if re.search(r"\bpan[- /]?(?:and[- ])?tilt\b|\blaser (?:toy|pointer)\b|\bcat laser\b", t) else count_of(
        t, r"servos?|axes|flaps?|latch(?:es)?|fingers?", default=5 if hand else 1)
    sub["numbers"]["servos"] = n
    p = LV.choose(ctx, sub, "servo", f"{'metal gear servo' if need > 150 else 'micro servo'}",
                  lambda p: (K.spec(p, "stall_torque_ncm") >= need, f"{_f(K.spec(p, 'stall_torque_ncm'))} N*cm "
                                                                     f"against {_f(need)}"),
                  "servo for the arm torque", states=["stall_torque_ncm"], alt=["servo motor 180 degree"])
    sub["numbers"]["servo_found"] = bool(p)
    if p:
        p["family"] = "servo"
        add_part(sub, "servo", p, n, f"cheapest servo above {_f(need)} N*cm" + (" (one per axis: pan and tilt)"
                                                                                if n == 2 and "tilt" in t else ""),
                 inside=False)
        for _ in range(n):
            _motor_load(ctx, sub, p, None)


_NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}


def arm_joints(text: str) -> int | None:
    """How many joints the request gives the arm ("4 joints", "a 5-DOF arm", "six axis"), else None."""
    m = re.search(r"\b(\d+|one|two|three|four|five|six|seven)[- ]?(?:joints?|dof|axis|axes|degrees? of freedom)\b",
                  text.lower())
    return None if not m else int(_NUM.get(m.group(1)) or m.group(1))


def size_arm(ctx: Ctx, sub: dict) -> None:
    """A serial arm of servo joints. The first joint turns the arm about a vertical axis (the base); the next ones,
    up to three, lift it (shoulder, elbow, wrist pitch); any more turn the wrist about its own axis. A lifting joint
    holds everything beyond it with the arm straight out, the worst case for gravity: the payload and gripper at the
    tip, each servo further out at its own place, and the links. The joints are sized from the tip inwards, so each
    one carries the stated mass of the servos already chosen beyond it."""
    s = ctx.spec
    reach = (s.value("reach_mm") or ctx.assume("arm_reach_mm", 250.0, "mm", "no reach in the request; 250 mm is a "
                                                "desktop arm")) / 1000.0
    load = s.value("load_kg") or ctx.assume("arm_payload_kg", 0.1, "kg", "no payload in the request")
    n = arm_joints(s.request) or int(ctx.assume("arm_joints", 4, "1", "no joint count in the request; 4 is base, "
                                                                      "shoulder, elbow and wrist"))
    lifting = max(1, min(n - 1, 3))
    rolling = max(0, n - 1 - lifting)
    rho = ctx.assume("arm_link_kg_per_m", 0.25, "kg/m", "printed PLA links at 20-30 % infill weigh about 25 g per "
                                                        "100 mm")
    servo_g = ctx.assume("arm_servo_mass_g", 60.0, "g", "a standard-size metal-gear servo when a listing states no "
                                                        "mass")
    alpha = ctx.assume("arm_accel", 2.0, "rad/s^2", "a joint reaches 60 deg/s in about half a second")
    sf = ctx.assume("servo_sf", _rule("servo", "safety_factor"), "1", _rule("servo", "safety_factor_why"))
    grip = next((x for x in ctx.subs if x["block"] == "grip"), None)
    grip_g = sum((_heaviest(p.get("mass_g")) or 0) * p["qty"] for p in grip["parts"]) if grip and grip["parts"] else 0
    if grip is not None and not grip_g:
        grip_g = ctx.assume("arm_gripper_g", 100.0, "g", "a servo gripper with printed jaws when its mass is not stated")
    tip_kg = load + grip_g / 1000.0
    link = reach / lifting
    sub["numbers"].update({"joints": n, "lifting_joints": lifting, "wrist_roll_joints": rolling, "reach_mm":
                           round(reach * 1000), "link_mm": round(link * 1000), "payload_kg": load,
                           "gripper_g": round(grip_g, 1)})
    names = {1: ["shoulder"], 2: ["elbow", "shoulder"], 3: ["wrist", "elbow", "shoulder"]}[lifting]   # tip first
    held_kg = tip_kg + rolling * servo_g / 1000.0   # wrist-roll servos ride at the tip with the gripper
    out: list[tuple[float, float]] = []        # (distance from the tip, mass kg) of each servo already chosen
    ok_all = True

    def pick(role_name: str, need: float, why: str) -> dict | None:
        need = servo_listed(ctx, need)          # the torque its listing must state, at its rated voltage
        q = ("high torque digital servo 35kg" if need > 250 else "high torque digital servo 25kg" if need > 150
             else "metal gear servo mg996r" if need > 40 else "micro servo mg90s")
        p = LV.choose(ctx, sub, "joint servo", q,
                      lambda p: (K.spec(p, "stall_torque_ncm") >= need,
                                 f"{_f(K.spec(p, 'stall_torque_ncm'))} N*cm stated against {_f(need)} "
                                 f"(the need at {SERVO_V:g} V)"),
                      f"{role_name} servo torque", states=["stall_torque_ncm"],
                      alt=["metal gear servo", "digital servo high torque"])
        if p:
            p["family"] = "servo"
            add_part(sub, f"{role_name} servo", p, 1, why, inside=False)
            _motor_load(ctx, sub, p, None)
        return p

    for i in range(lifting):                   # from the tip in: wrist, elbow, shoulder
        name = names[i]
        d = link * (i + 1)                      # this joint's distance from the tip
        moment = held_kg * d + sum(m * (d - r) for r, m in out)
        t = ctx.calc("power_motors.robot_arm_joint_torque", {
            "link_length": f"{d} m", "link_mass": f"{rho * d} kg", "payload_mass": f"{moment / d} kg",
            "angle": "0 deg", "angular_acceleration": f"{alpha} rad/s^2"})
        need = (t or {}).get("total_torque", 0) * 100 * sf
        sub["numbers"][f"{name}_torque_need_ncm"] = round(need, 1)
        p = pick(name, need, f"holds {moment * 1000 + rho * d * d / 2 * 1000:.0f} g*m straight out at {d * 1000:.0f} "
                             f"mm, x {sf:g}: {_f(need)} N*cm")
        if not p:
            ok_all = False
            continue
        out.append((d, (_heaviest(p.get("mass_g")) or servo_g) / 1000.0))
    for k in range(rolling):                    # wrist roll: turns the gripper and payload about its own axis
        r = ctx.assume("arm_wrist_roll_radius_m", 0.03, "m", "the gripper and object sit within 30 mm of the "
                                                             "wrist-roll axis")
        t = ctx.calc("power_motors.robot_arm_joint_torque", {
            "link_length": f"{r} m", "link_mass": "0 kg", "payload_mass": f"{tip_kg} kg", "angle": "0 deg",
            "angular_acceleration": f"{alpha} rad/s^2"})
        need = (t or {}).get("total_torque", 0) * 100 * sf
        ok_all = bool(pick(f"wrist roll {k + 1}" if rolling > 1 else "wrist roll", need,
                           f"turns {tip_kg * 1000:.0f} g held off its axis, x {sf:g}: {_f(need)} N*cm")) and ok_all
    # the base turns everything about a vertical axis: no gravity torque, only the arm's inertia and the friction
    # of the turntable bearing carrying the arm's weight
    total = held_kg + sum(m for _, m in out) + rho * reach
    j_eq = (held_kg * reach ** 2 + sum(m * (reach - r) ** 2 for r, m in out)) / reach ** 2
    t = ctx.calc("power_motors.robot_arm_joint_torque", {
        "link_length": f"{reach} m", "link_mass": f"{rho * reach} kg", "payload_mass": f"{j_eq} kg",
        "angle": "90 deg", "angular_acceleration": f"{alpha} rad/s^2"})
    mu = ctx.assume("arm_base_mu", 0.3, "1", "a printed turntable bearing, plastic on plastic")
    r_b = ctx.assume("arm_base_bearing_radius_m", 0.03, "m", "the base bearing ring 60 mm across")
    fr = ctx.calc("dynamics_vibration.torque_from_force", {"force": f"{mu * total * G} N", "lever_arm": f"{r_b} m",
                                                           "angle": "90 deg"})
    need = ((t or {}).get("total_torque", 0) + (fr or {}).get("torque", 0)) * 100 * sf
    sub["numbers"]["base_torque_need_ncm"] = round(need, 1)
    sub["numbers"]["arm_mass_g"] = round(total * 1000)
    ok_all = bool(pick("base", need, f"turns the {total * 1000:.0f} g arm and load (inertia and bearing friction), "
                                     f"x {sf:g}: {_f(need)} N*cm")) and ok_all
    sub["numbers"]["all_joints_sized"] = ok_all
    sub["notes"].append(f"links: {lifting} printed links of {link * 1000:.0f} mm between the lifting joints, "
                        f"{reach * 1000:.0f} mm reach to the gripper tip")
    ctx.design.check("SEL-ARM", ok_all, f"{n} joints for {load * 1000:.0f} g at {reach * 1000:.0f} mm: "
                     + ", ".join(f"{k.replace('_torque_need_ncm', '')} {v:g} N*cm" for k, v in sub["numbers"].items()
                                 if k.endswith("_torque_need_ncm")), "selection")


def size_wheel_drive(ctx: Ctx, sub: dict) -> None:
    s, d = ctx.spec, ctx.design
    mass = s.value("load_kg") or ctx.assume("vehicle_mass_kg", 1.0, "kg", "robot mass with battery")
    speed = s.value("speed_mps") or ctx.assume("vehicle_speed", 0.3, "m/s", "no speed asked: a small robot at a slow "
                                               "walk, slow enough that a sensor sees a line or an obstacle in time "
                                               "to turn")
    wd = ctx.assume("wheel_d_m", 0.065, "m", "65 mm wheels (the common TT-motor wheel)")
    flat = re.search(r"\b(?:floors?|indoors?|tables?|desks?|tracks?|mazes?|lines?|rooms?|carpets?)\b",
                     s.request.lower())
    rough = s.has("outdoor") or re.search(r"\b(?:outdoors?|outside|garden|yard|off-?road|terrain|grass|gravel|"
                                          r"ramps?|hills?|slopes?|kerbs?|curbs?)\b", s.request.lower())
    slope = ctx.assume("drive_slope_deg", 0.0 if flat and not rough else 5.0 if rough else 2.0, "deg",
                       "the request says it runs on a floor or table: flat" if flat and not rough else
                       "a gentle ramp or kerb edge outdoors" if rough else
                       "indoors unless the request says otherwise: a door threshold or a rug edge")
    w = ctx.calc("power_motors.wheel_drive_sizing", {"mass": f"{mass} kg", "wheel_diameter": f"{wd} m",
                                                     "driven_wheels": 2, "speed": f"{speed} m/s",
                                                     "rolling_coefficient": 0.03, "acceleration": "0.5 m/s^2",
                                                     "slope": f"{slope} deg", "efficiency": 0.6,
                                                     "drive_weight_fraction": 0.7})
    need_t = (w or {}).get("wheel_torque", 0.1) * 100 * 1.5
    need_rpm = speed / (math.pi * wd) * 60
    sub["numbers"].update({"wheel_torque_need_ncm": round(need_t, 2), "wheel_rpm_need": round(need_rpm, 1)})
    tf = ctx.assume("gearmotor_torque_fraction", _rule("dc_gear", "torque_fraction"), "1", _rule("dc_gear", "torque_why"))
    sp = ctx.assume("gearmotor_speed_fraction", _rule("dc_gear", "speed_fraction"), "1", _rule("dc_gear", "speed_why"))

    def test(p):
        tq = K.spec(p, "stall_torque_ncm") * tf
        rpm = K.spec(p, "no_load_rpm") * sp
        return tq >= need_t and rpm >= need_rpm, f"{_f(tq)} N*cm ({tf:g} of stall) and {rpm:.0f} rpm at load"
    m = LV.choose(ctx, sub, "gear motor", "dc gear motor tt 3-6v", test, "gearmotor per wheel", qty=2,
                  states=["stall_torque_ncm", "no_load_rpm"], alt=["n20 gear motor", "jga25-370 gear motor 12v"])
    if not m:
        d.check(f"SEL-{_tag(sub)}-MOTOR", False, f"{sub['name']}: no listing proves a gearmotor gives {_f(need_t)} "
                                                 f"N*cm at {need_rpm:.0f} rpm", "selection")
        return
    m["family"] = "motor_dc_gear"
    add_part(sub, "gearmotors", m, 2, "one per driven wheel", inside=False)
    stall = K.spec(m, "stall_current_a") or 1.0
    df = _rule("dc_gear", "driver_stall_fraction")
    drv = LV.choose(ctx, sub, "motor driver", "dual h-bridge dc motor driver",
                    lambda p: (K.spec(p, "current_a_cont") >= df * stall,
                               f"{K.spec(p, 'current_a_cont'):g} A per channel against {df * stall:.2f} A"),
                    "driver for both motors", states=["current_a_cont"], inside=True,
                    reqs=[LV.words_req("drives", ["dc"], "drives brushed DC motors")],
                    alt=["tb6612fng motor driver", "l298n motor driver"])
    if drv:
        drv["family"] = "motor_driver"
        add_part(sub, "motor driver", drv, 1, "drives both motors", inside=True)
    _motor_load(ctx, sub, m, drv)
    sub["loads"][-1]["active_ma"] *= 2
    sub["pins"][-1].update({"n": 4, "device": f"{(drv or {}).get('name', 'motor driver')} IN1-IN4"})
    Rq = __import__("benchwright.picker", fromlist=["Req"]).Req
    LV.need(ctx, sub, "wheels", f"{wd * 1000:.0f}mm robot wheel", [
        Rq("diameter_mm", "between", [wd * 1000 * 0.85, wd * 1000 * 1.15], "mm", "the wheel size the torque and speed "
           "were worked out for", "power_motors.wheel_drive_sizing")], qty=2, why="one per motor",
        alt=["tt motor wheel 65mm"])


def size_linear_actuator(ctx: Ctx, sub: dict) -> None:
    """Pushes, pulls or lifts in a straight line over a stroke: an electric linear actuator with the force and stroke,
    switched both ways by an H-bridge."""
    s, d = ctx.spec, ctx.design
    load = sub["params"].get("load_kg") or s.value("load_kg") or ctx.assume("actuator_load_kg", 5.0, "kg",
                                                                             "no load in the request")
    stroke = sub["params"].get("stroke_mm") or s.value("travel_mm") or ctx.assume("actuator_stroke_mm", 100, "mm",
                                                                                   "no travel in the request")
    sf = ctx.assume("actuator_sf", _rule("linear_actuator", "safety_factor"), "1",
                    _rule("linear_actuator", "safety_factor_why"))
    need_n = load * G * sf
    sub["numbers"].update({"force_need_n": round(need_n, 1), "stroke_need_mm": stroke})
    a = LV.choose(ctx, sub, "linear actuator", f"12v linear actuator {int(stroke)}mm stroke",
                  lambda p: (K.spec(p, "force_n") >= need_n and K.spec(p, "stroke_mm") >= stroke,
                             f"{K.spec(p, 'force_n'):g} N, {K.spec(p, 'stroke_mm'):g} mm stroke against {need_n:.0f} N, "
                             f"{stroke:g} mm"), "actuator for the force and stroke", states=["force_n", "stroke_mm"],
                  alt=["electric linear actuator 12v"])
    if not a:
        d.check(f"SEL-{_tag(sub)}-ACT", False, f"{sub['name']}: no listing proves {need_n:.0f} N over {stroke:g} mm",
                "selection")
        return
    a["family"] = "linear_actuator"
    add_part(sub, "linear actuator", a, 1, f"{need_n:.0f} N over {stroke:g} mm", inside=False)
    cur = K.spec(a, "current_a") or 3.0
    drv = LV.choose(ctx, sub, "motor driver", "dc motor driver h-bridge 12v",
                    lambda p: (K.spec(p, "current_a_cont") >= cur, f"{K.spec(p, 'current_a_cont'):g} A against {cur:g} A"),
                    "H-bridge for the actuator's current both ways", states=["current_a_cont"], inside=True,
                    reqs=[LV.words_req("drives", ["dc"], "drives a brushed DC motor both ways")],
                    alt=["bts7960 motor driver", "l298n motor driver"])
    if drv:
        drv["family"] = "motor_driver"
        add_part(sub, "motor driver", drv, 1, "runs the actuator out and back", inside=True)
    _motor_load(ctx, sub, a, drv)
    d.check(f"SEL-{_tag(sub)}-ACT", True, f"{a['name']}: {K.spec(a, 'force_n'):g} N over {K.spec(a, 'stroke_mm'):g} "
                                          f"mm against {need_n:.0f} N, {stroke:g} mm", "selection")


def size_solenoid(ctx: Ctx, sub: dict) -> None:
    """A short push or pull (a latch, a striker): a solenoid with the force at its stroke, on a MOSFET switch with a
    flyback diode."""
    d = ctx.design
    force = sub["params"].get("force_n") or ctx.assume("solenoid_force_n", 5.0, "N", "a latch needs a few newtons")
    stroke = sub["params"].get("stroke_mm") or ctx.assume("solenoid_stroke_mm", 5.0, "mm", "a latch bolt's throw")
    sf = ctx.assume("solenoid_sf", _rule("solenoid", "safety_factor"), "1", _rule("solenoid", "safety_factor_why"))
    need = force * sf
    sub["numbers"].update({"force_need_n": need, "stroke_need_mm": stroke})
    p = LV.choose(ctx, sub, "solenoid", "push pull solenoid 12v",
                  lambda p: (K.spec(p, "force_n") >= need and K.spec(p, "stroke_mm") >= stroke,
                             f"{K.spec(p, 'force_n'):g} N, {K.spec(p, 'stroke_mm'):g} mm against {need:g} N, {stroke:g} mm"),
                  "solenoid for the force and stroke", states=["force_n", "stroke_mm"],
                  alt=["electromagnet solenoid push pull"])
    if not p:
        d.check(f"SEL-{_tag(sub)}-SOL", False, f"{sub['name']}: no listing proves {need:g} N at {stroke:g} mm",
                "selection")
        return
    p["family"] = "solenoid"
    add_part(sub, "solenoid", p, 1, f"{need:g} N at {stroke:g} mm", inside=False)
    cur = K.spec(p, "current_a") or 1.0
    sw = _switch(ctx, sub, cur * 2, "solenoid")
    _motor_load(ctx, sub, p, {"name": sw["name"]})
    sub["pins"].pop()                                 # the switch's pin is the solenoid's


# ------------------------------------------------------------------------------------------------ sensing
MEASURES = {
    "temperature": r"\b(?:temperature|thermo\w*|hot|cold|heat)\b", "humidity": r"\bhumid",
    "pressure": r"\b(?:pressure|baro\w*)\b",
    "distance": r"\b(?:distance|obstacles?|range finder|how far|proximity|level)\b",
    "motion": r"\b(?:motion|presence|intruders?|pir|walks? (?:in|by|past)|someone|comes? in|enters?|counts?|visits?|"
              r"deter\w*|scares?|scaring|repel\w*|keeps? (?:\w+ ){1,3}(?:off|away|out of)|shoo\w*)\b",
    "light": r"\b(?:light level|brightness|lux|daylight|sunrise|sunset|dark)\b",
    "soil_moisture": r"\b(?:soil|moisture|plants?|water(?:ing|s)? the)\b",
    "acceleration": r"(?<!pan )(?<!pan-)(?<!pan/)\b(?:tilt|vibration|acceleration|orientation|imu|balanc\w*)\b",
    "current": r"\b(?:current|power use|watts?)\b",
    "line": r"\bline[- ]follow\w*|\bfollows? a (?:black )?line\b",
    "sound": r"\b(?:sound|music)[- ]reactive|\b(?:with|to) (?:the )?music\b|\bclap(?:s|ping)?\b|noise level|"
             r"\bmicrophone|\bloudness|\bsound level",
    "color": r"\b(?:by|its|their) colou?rs?\b|colou?r sensor|\b(?:detects?|reads?|sorts?) \w* ?colou?rs?\b",
    "co2": r"\bco2\b|carbon dioxide|\bstuffy\b|\bventilat\w* (?:needed|alert)|\bair quality\b",
    "speed": r"\bspeedometers?\b|\bodometers?\b|\bhow fast\b|\bcadence\b|\bwheel speed\b|\brpm\b|\btachometer\b",
    "alcohol": r"\balcohol\b|\bbreath(?:alyz|alys)\w*|\bbreath tester\b|\bbac\b|\bdrunk\b",
    "heart_rate": r"\bheart[- ]?(?:rate|beat)s?\b|\bpulse (?:ox\w*|rate|sensor)\b|\bbpm\b|\bspo2\b|\bblood oxygen\b",
    # a door, window, lid or gate left open: a magnetic reed contact on the frame
    "contact": r"\b(?:doors?|windows?|lids?|gates?|drawers?|mailbox(?:es)?)\b(?: \w+){0,4} (?:is|was|are|gets|got|"
               r"been|left) (?:left )?(?:open(?:ed)?|closed|shut)\b|\bopen or (?:closed|shut)\b|"
               r"\b(?:door|window|gate) (?:sensor|alarm|contact)s?\b",
}
# the search words for each quantity
SENSE_WORDS = {"temperature": "temperature", "humidity": "humidity", "pressure": "barometric pressure",
               "distance": "distance", "motion": "pir motion", "light": "light lux", "soil_moisture": "soil moisture",
               "acceleration": "accelerometer", "current": "current", "line": "line tracking ir",
               "sound": "sound microphone", "color": "color", "co2": "scd40 co2", "speed": "hall effect",
               "contact": "magnetic reed door", "alcohol": "mq-3 alcohol", "heart_rate": "max30102 heart rate"}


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


def _measures(p: dict) -> set:
    m = K.spec(p, "measures") or []
    return set(m if isinstance(m, list) else [m])


def rail_for(p: dict) -> float:
    """The rail a part runs on, from the supply its listing states: 3.3 V when it takes 3.3 V, else 5 V."""
    lo = K.spec(p, "supply_v_min")
    one = K.spec(p, "voltage_v")
    if isinstance(lo, (int, float)):
        return 3.3 if lo <= 3.4 else 5.0
    if isinstance(one, (int, float)) and one > 3.6:
        return 5.0
    return 3.3


def logic_rail(p: dict) -> float:
    """The rail a board or sensor runs on, inside the supply range its own data states (io.py reads it): 3.3 V when
    the range takes it, else 5 V when it does, else the bottom of the range; 3.3 V when nothing is stated."""
    sp = p.get("specs") or {}
    for key in ("supply_v", "voltage_v"):           # "3.3V/5V": a list of voltages it works at
        vals = [x for x in (sp.get(key) if isinstance(sp.get(key), list) else []) if isinstance(x, (int, float))]
        for v in (3.3, 5.0):
            if any(abs(x - v) <= 0.1 for x in vals):
                return v
    lo, hi = K.spec(p, "supply_v_min"), K.spec(p, "supply_v_max")   # read as the supply-range check reads them
    if not (isinstance(lo, (int, float)) and isinstance(hi, (int, float)) and hi >= lo):
        from .io import io_of
        rng = io_of(p)["supply_v"]
        if not rng:
            return 3.3
        lo, hi = rng
    for v in (3.3, 5.0):
        if lo - 0.05 <= v <= hi + 0.05:
            return v
    return 5.0 if lo > 5.0 else 3.3       # no logic rail fits: the nearest one, which the supply-range check fails


def power_rail(p: dict, default: float = 5.0) -> float:
    """The rail a motor, pump or fan runs on, inside the supply range its listing states: 5 V when the range takes it,
    else 12 V, else the top of the range; a single stated voltage is that rail."""
    lo, hi = K.spec(p, "supply_v_min"), K.spec(p, "supply_v_max")
    one = K.spec(p, "voltage_v")
    if isinstance(one, list) and one and all(isinstance(x, (int, float)) for x in one):
        lo, hi = (lo if isinstance(lo, (int, float)) else min(one)), (hi if isinstance(hi, (int, float)) else max(one))
        one = None
    if isinstance(lo, (int, float)) and isinstance(hi, (int, float)) and hi >= lo:
        for v in (5.0, 12.0):
            if lo - 0.05 <= v <= hi + 0.05:
                return v
        return float(hi)
    if isinstance(one, (int, float)):
        return float(one)
    return default


def _sensor_load(ctx: Ctx, sub: dict, p: dict) -> None:
    sub["loads"].append({"name": p["name"], "rail_v": rail_for(p),
                         "active_ma": _load_ma(ctx, p, "active_ma", 1.5, "small digital sensor boards draw about a "
                                               "milliamp measuring"),
                         "sleep_ua": K.spec(p, "sleep_ua") or 0, "sensor": True})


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
    shielded = any(x.get("shape") == "radiation_shield" for x in ctx.subs)
    outdoor = ctx.spec.has("outdoor") or shielded
    # the fewest sensors that cover every quantity: first one board for all of them, then for what is left
    left, chosen = list(want), []
    for _ in range(len(want) + 1):
        if not left:
            break
        group = left

        def test(p, group=group):
            m = _measures(p) & set(group)
            if not m:
                return False, f"measures {', '.join(sorted(_measures(p))) or 'nothing named'}, not {', '.join(group)}"
            from .io import io_of
            rng = io_of(p)["supply_v"]
            if rng and rng[1] < 3.0:              # a listing whose stated supply no rail reaches
                return False, f"its listing states a supply of at most {rng[1]:g} V, below the 3.3 V rail"
            if rng and rng[0] > 5.5:              # a 12-24 V industrial switch or a mains product, not a module
                return False, f"its listing states {rng[0]:g} V or more, past the 5 V rail a sensor board runs on"
            if how and not (part_methods(p) & how):
                return False, f"does not sense by {', '.join(sorted(how))}"
            return True, f"measures {', '.join(sorted(m))}" + (f" by {', '.join(sorted(part_methods(p) & how))}"
                                                                if how else "")
        words = " ".join(SENSE_WORDS.get(q, q) for q in group)
        mword = " ".join(sorted(how)) + " " if how else ""
        p = LV.choose(ctx, sub, "sensor", f"{mword}{words} sensor module".strip(), test,
                      f"sensor for {', '.join(group)}", states=["measures"],
                      key=lambda p, group=group: (K.price(p) or 99) / max(1, len(_measures(p) & set(group))),
                      alt=[f"{SENSE_WORDS.get(q, q)} sensor" for q in group][:3], inside=not outdoor, generic=False)
        if p is None and len(group) > 1:
            q = group[0]                                  # nothing measures them all: the first one on its own
            p = LV.choose(ctx, sub, "sensor", f"{mword}{SENSE_WORDS.get(q, q)} sensor module".strip(),
                          lambda p, q=q: test(p, [q]), f"sensor for {q}", states=["measures"], inside=not outdoor,
                          generic=False)
        if p is None:
            Rq = __import__("benchwright.picker", fromlist=["Req"]).Req
            line = LV.need(ctx, sub, "sensor", f"{mword}{SENSE_WORDS.get(group[0], group[0])} sensor",
                           [Rq("measures", "has_any", [group[0]], "", f"measures {group[0]}", "the request")],
                           why=f"measures {group[0].replace('_', ' ')}")
            rec = line.get("record") or {}
            if rec and not str(line.get("name", "")).startswith("generic"):
                # a sensor bought here is wired and powered like one the check above chose
                rec["family"] = "sensor"
                chosen.append(rec)
                io_pin(ctx, sub, rec)
                _sensor_load(ctx, sub, rec)
            left = left[1:]
            continue
        m = _measures(p) & set(left)
        p["family"] = "sensor"
        chosen.append(p)
        left = [q for q in left if q not in m]
        # soil is read where each plant grows: one probe per pot or bed the request counts
        each = count_of(t, r"plants?|pots?|planters?|beds?|zones?|trays?") if "soil_moisture" in m else 1
        sub["numbers"]["sensors_each"] = each
        add_part(sub, "sensor", p, each, f"measures {', '.join(sorted(m))}" + ("; it hangs in the radiation shield, in "
                                                                               "the air it reads" if shielded else "")
                 + (f"; one in each of the {each}" if each > 1 else ""), inside=not outdoor)
        first = io_pin(ctx, sub, p)
        _sensor_load(ctx, sub, p)
        for _ in range(each - 1):
            sub["pins"].append(dict(first))
            _sensor_load(ctx, sub, p)
    if "speed" in want and chosen:
        # a hall or reed sensor counts a magnet going past: one on the spoke, the shaft or the rotor
        Rq = __import__("benchwright.picker", fromlist=["Req"]).Req
        LV.need(ctx, sub, "magnet", "6x3mm neodymium disc magnet", [
            Rq("product", "has_any", ["magnet"], "", "a small permanent magnet the sensor counts", "the sensor")],
            why="passes the hall sensor once a turn (a spoke magnet on a bike wheel, a disc in a rotor)",
            alt=["neodymium disc magnets small"])
        if re.search(r"\bwind ?speed\b|\banemometers?\b", t):
            LV.need(ctx, sub, "bearing", "608zz bearing", [
                Rq("bore_mm", "==", 8.0, "mm", "the printed stub axle the cup rotor turns on", "housing"),
                Rq("od_mm", "==", 22.0, "mm", "the rotor's bearing seat", "housing")],
                why="the cup rotor turns on it with little friction, so light wind still turns it",
                alt=["608 2rs bearing 8x22x7"])
    if how:
        bought = [p for p in sub["parts"] if p.get("role") == "sensor"]
        off = [p["name"] for p in bought if not (part_methods(p.get("record") or p) | methods_in(p["name"])) & how]
        ctx.design.check(f"SEL-{_tag(sub)}-METHOD", not off, f"{sub['name']}: " + (
            f"senses by {', '.join(sorted(how))}, as the function says" if not off else
            f"{', '.join(off)} does not sense by {', '.join(sorted(how))}"), "selection")
    ctx.design.check(f"SEL-{_tag(sub)}-COVER", not left, f"{sub['name']}: "
                     + (f"{', '.join(c['name'] for c in chosen)} measure {', '.join(want)}" if not left else
                        f"no listing proves a sensor for {', '.join(sorted(left))}"), "selection")


def size_weighing(ctx: Ctx, sub: dict) -> None:
    s, d = ctx.spec, ctx.design
    cap = s.value("capacity_kg") or s.value("load_kg") or ctx.assume("capacity_kg", 5, "kg", "no capacity in the "
                                                                     "request; a 5 kg kitchen-scale range is assumed")
    res_g = s.value("resolution_g") or ctx.assume("resolution_g", 1, "g", "no resolution in the request; 1 g "
                                                  "(a kitchen scale's usual step) is assumed")
    amp = LV.choose(ctx, sub, "load-cell amplifier", "hx711 load cell amplifier module", None,
                    "24-bit bridge ADC for the load cell", inside=True, alt=["hx711 24 bit adc module"], generic=False)
    if amp is not None:
        amp["family"] = "adc_amp"
    # the amplifier's datasheet values when its listing states none (most HX711 boards)
    noise_nv = (K.spec(amp, "input_noise_nv_rms") if amp else None) or ctx.assume(
        "hx711_noise_nv", 50, "nV rms", "HX711 input-referred noise at gain 128 and 10 samples/s (Avia HX711 "
                                        "datasheet)")
    v_exc = (K.spec(amp, "excitation_v") if amp else None) or ctx.assume(
        "excitation_v", 4.3, "V", "the HX711 board's bridge excitation (its AVDD regulator) on a 5 V supply (HX711 "
                                  "datasheet)")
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
        p["_res"] = r
        fs_mv = out * v_exc
        rng_mv = 0.5 * v_exc / 128 * 1000
        if fs_mv > rng_mv:
            return False, f"full-scale signal {fs_mv:.2f} mV is over the HX711's {rng_mv:.1f} mV range at gain 128"
        return r <= res_g, f"{c:g} kg cell, {out} mV/V: noise-free resolution {r:.3g} g against {res_g:g} g"
    size = next((c for c in (1, 2, 3, 5, 10, 20, 50, 100, 200) if c >= cap), cap)
    with_amp = lambda p: bool(re.search(r"\bhx711\b", p.get("name", ""), re.I))
    amp_cost = K.price(amp) if amp else 99.0
    cell = LV.choose(ctx, sub, "load cell", f"{size:g}kg load cell", test, "load cell for capacity and resolution",
                     states=["capacity_kg", "rated_output_mv_v"],
                     key=lambda p: (K.price(p) or 99) + (0 if with_amp(p) else amp_cost)
                     + 0.01 * (K.spec(p, "capacity_kg") or 0),
                     alt=[f"{size:g}kg load cell hx711", "load cell weighing sensor"])
    if not cell:
        d.check("SEL-WEIGH-CELL", False, f"no listing proves a load cell carries {cap:g} kg at {res_g:g} g "
                                         "resolution", "selection")
        return
    cell["family"] = "load_cell"
    add_part(sub, "load cell", cell, 1, f"cheapest cell at or above {cap:g} kg with {res_g:g} g resolution"
             + ("; its HX711 amplifier board comes with it" if with_amp(cell) else ""), inside=False)
    if with_amp(cell):
        amp = {"id": cell["id"] + "-hx711", "name": "the HX711 board sold with the load cell", "family": "adc_amp",
               "specs": {"interface": "gpio"}, "price_usd": 0.0, "dims_mm": None}
        sub["notes"].append("the load cell's listing includes its HX711 amplifier board")
    elif amp is not None:
        add_part(sub, "load-cell amplifier", amp, 1, "24-bit bridge ADC for the load cell", inside=True)
    else:
        LV.need(ctx, sub, "load-cell amplifier", "hx711 load cell amplifier module", why="24-bit bridge ADC for the "
                "load cell", inside=True)
        amp = {"id": "hx711", "name": "HX711 amplifier", "family": "adc_amp", "specs": {"interface": "gpio"}}
    sub["numbers"]["resolution_g"] = round(cell.get("_res", 0), 4)
    sub["numbers"]["cell_capacity_kg"] = K.spec(cell, "capacity_kg")
    sub["numbers"]["cell_hole_pattern"] = (cell.get("mount_holes") or {})
    io_pin(ctx, sub, amp, amp["name"] + " DOUT/SCK")
    sub["loads"].append({"name": amp["name"], "rail_v": 5, "active_ma": K.spec(amp, "active_ma") or
                         ctx.assume("hx711_active_ma", 1.5, "mA", "HX711 datasheet: 1.5 mA typical"),
                         "sleep_ua": 1})
    d.check("SEL-WEIGH-RES", True, f"{cell['name']} with the {amp['name']}: {sub['numbers']['resolution_g']:.3g} g "
                                   f"noise-free resolution against {res_g:g} g", "selection")


VIEWING = (r"\bdoor ?bells?\b|\bsecurity\b|\bsurveillance\b|\bpet ?cams?\b|\bpet camera\b|\bbaby (?:monitor|cam)\w*|"
           r"\bwebcams?\b|\blive (?:video|view|stream)\b|\bstream\w*\b|\bcctv\b|\bwildlife cam\w*|\btrail cam\w*|"
           r"\bwatch (?:my|the|over)\b|\bsee who\b|\bcheck on\b")


def size_viewing_camera(ctx: Ctx, sub: dict) -> None:
    """A camera to look through (a doorbell, a pet or security camera): a picture good enough to recognise a face
    across a room, streamed by its own processor; no detail measured in millimetres."""
    w_min = ctx.assume("viewing_width_px", 640, "px", "VGA (640 x 480) shows a face across a room or a doorway")
    sub["numbers"]["viewing"] = True

    def test(p):
        w = K.spec(p, "width_px")
        named = re.search(r"ov2640|ov5640|ov3660|esp32-?cam|\b[2-9]\s*mp\b|1080p|720p", p.get("name", ""), re.I)
        if isinstance(w, (int, float)):
            return w >= w_min, f"{w:g} px wide against {w_min} px"
        return bool(named), "a 2 MP or better sensor named in the listing" if named else "resolution not stated"
    cam = LV.choose(ctx, sub, "camera module", "esp32-cam ov2640 camera module wifi", test,
                    "camera to see through", key=lambda p: (K.price(p) or 99) +
                    (0 if re.search(r"esp32-?cam", p.get("name", ""), re.I) else 15.0),
                    alt=["esp32 camera board ov2640", "ov5640 camera module"])
    if not cam:
        ctx.design.check(f"SEL-{_tag(sub)}-CAM", False, f"{sub['name']}: no listing proves a camera of {w_min} px "
                                                        "or more", "selection")
        return
    cam["family"] = "camera"
    self_run = bool(re.search(r"esp32-?cam", cam.get("name", ""), re.I))
    add_part(sub, "camera module", cam, 1, "streams the picture" + (" from its own ESP32" if self_run else ""),
             inside=False)
    sub["needs_host"] = "self" if self_run else (str(K.spec(cam, "interface") or "") or "not stated")
    cam.setdefault("specs", {})["interface"] = sub["needs_host"]
    sub["loads"].append({"name": cam["name"], "rail_v": 5 if self_run else 3.3,
                         "active_ma": _load_ma(ctx, cam, "active_ma", 250, "camera modules draw 150 to 300 mA "
                                               "streaming"), "sleep_ua": 0})
    ctx.design.check(f"SEL-{_tag(sub)}-VIEW", True, f"{cam['name']}: a picture to look through", "selection")


def size_imaging(ctx: Ctx, sub: dict) -> None:
    s, d = ctx.spec, ctx.design
    if re.search(VIEWING, s.request.lower()) and not s.value("accuracy_mm") and \
            not re.search(r"\bscan\w*|photogrammetry|3d model", s.request.lower()):
        size_viewing_camera(ctx, sub)
        return
    obj = s.value("object_mm") or ctx.assume("object_mm", 100, "mm", "no object size in the request; a small "
                                             "object (100 mm) is assumed")
    acc = s.value("accuracy_mm") or ctx.assume("accuracy_mm", 0.5, "mm", "no accuracy in the request; 0.5 mm "
                                               "detail is assumed for a small-object scan")
    px_per = ctx.assume("px_per_feature", 2, "px", "a feature needs at least two pixels across to be resolved "
                                                   "(sampling)")
    margin = ctx.assume("frame_margin", 1.3, "1", "the object fills at most 1/1.3 of the frame width, so it stays "
                                                 "in frame as it turns")
    sub["numbers"].update({"object_mm": obj, "accuracy_mm": acc})

    def iface(p):
        if re.search(r"esp32-?cam", p.get("name", ""), re.I):
            return "self"                              # a camera board with its own processor
        b = str(K.spec(p, "interface") or "")
        return "csi" if "csi" in b or K.spec(p, "csi_camera") else "usb" if "usb" in b else b or "not stated"

    def test(p):
        f = K.spec(p, "focal_mm")
        pix = K.spec(p, "pixel_um")
        w_px, h_px = K.spec(p, "width_px"), K.spec(p, "height_px")
        mfd = K.spec(p, "min_focus_mm")
        if not all((f, pix, w_px, h_px)):
            return False, "not stated"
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
    cam = LV.choose(ctx, sub, "camera module", "raspberry pi camera module", test, "camera for the detail asked for",
                    states=["focal_mm", "pixel_um", "width_px", "height_px"],
                    key=lambda p: (K.price(p) or 99) + (0 if iface(p) == "self" else 15.0),
                    alt=["ov5647 camera module 5mp", "esp32-cam ov2640", "imx219 camera module 8mp"])
    if not cam:
        d.check(f"SEL-{_tag(sub)}-CAM", False, f"{sub['name']}: no listing proves a camera resolves {acc:g} mm on a "
                                               f"{obj:g} mm object", "selection")
        return
    cam["family"] = "camera"
    add_part(sub, "camera module", cam, 1, f"cheapest camera (with what it needs to run) resolving {acc:g} mm",
             inside=False)
    sub["numbers"].update(cam.get("_cam", {}))
    sub["needs_host"] = iface(cam)
    cam.setdefault("specs", {})["interface"] = iface(cam)
    sub["loads"].append({"name": cam["name"], "rail_v": 5 if iface(cam) == "self" else 3.3,
                         "active_ma": _load_ma(ctx, cam, "active_ma", 250, "camera modules draw 150 to 300 mA "
                                               "streaming"), "sleep_ua": 0})
    d.check(f"SEL-{_tag(sub)}-DETAIL", True, f"{cam['name']}: {sub['numbers']['gsd_mm']:.3g} mm per pixel at "
                                             f"{sub['numbers']['distance_mm']} mm resolves {acc:g} mm features",
            "selection")


def size_simple(ctx: Ctx, sub: dict, role: str, query: str, fam: str, pin: dict | None, why: str, inside=True,
                alt=(), reqs=(), states=(), qty: int = 1) -> dict | None:
    p = LV.choose(ctx, sub, role, query, None, why, reqs=reqs, states=states, alt=alt, inside=inside, qty=qty)
    if not p:
        ctx.design.check(f"SEL-{_tag(sub)}", False, f"{sub['name']}: no listing for the {role}", "selection")
        return None
    p["family"] = fam
    add_part(sub, role, p, qty, why, inside=inside)
    if pin:
        io_pin(ctx, sub, p, n=pin.get("n"))
    cur = K.spec(p, "current_a")
    ma = K.spec(p, "active_ma") or (cur * 1000 if cur else None)
    if ma is None:
        ma = 0 if fam == "input" else _load_ma(ctx, p, "active_ma", 20, f"a small {role} board")
    sub["loads"].append({"name": p["name"], "rail_v": logic_rail(p), "active_ma": ma,
                         "sleep_ua": K.spec(p, "sleep_ua") or 0})
    return p


def task_light_leds(ctx: Ctx) -> int | None:
    """A lamp to work or read by: the LEDs for the desk illuminance a lamp head gives from its height, through
    engcalc's beam calculator (lumens spread over a cone). None when the request is not a task lamp."""
    t = ctx.spec.request.lower()
    if not re.search(r"\b(?:desk|reading|task|work|bench|study|workbench|bedside)[- ]?(?:lamps?|lights?)\b|"
                     r"\blamps?\b", t) or re.search(r"\bnight[- ]?lights?\b|\bmood\b|\bambient\b", t):
        return None
    lux = ctx.assume("task_lux", 500.0, "lx", "EN 12464-1 asks 500 lx on the desk for reading and writing")
    d = ctx.assume("lamp_height_m", 0.4, "m", "a desk lamp's head about 40 cm above the desk")
    half = ctx.assume("lamp_beam_half_angle_deg", 45.0, "deg", "the light falls on a patch of desk about 80 cm across")
    each = ctx.assume("led_lumens_each", 7.0, "lm", "WS2812B datasheet: about 2.2 cd at full white (R 0.55-0.7, G "
                                                   "1.1-1.4, B 0.2-0.4 cd) into its 120 deg cone, about 7 lm")
    r = ctx.calc("optics_cameras.led_beam_illuminance", {"luminous_flux": "100 lm", "beam_half_angle": f"{half} deg",
                                                         "distance": f"{d} m"})
    if not r or not r.get("mean_spot_illuminance"):
        return None
    flux = 100.0 * lux / r["mean_spot_illuminance"]   # the mean spot illuminance is in proportion to the flux
    return max(8, math.ceil(flux / each))


def grow_light(ctx: Ctx, sub: dict) -> bool:
    """A light for growing plants: full-spectrum LEDs with the electrical power that gives the plants the photon flux
    they need (PPFD over the plant area, at what LED grow lights deliver per joule). False when not a grow light."""
    t = ctx.spec.request.lower()
    if not re.search(r"\bgrow(?:ing)?[- ]?(?:lights?|lamps?|leds?)\b|\bplants?[- ]lights?\b|\bseedlings?\b|"
                     r"\bindoor (?:garden|herbs?)\b|\blights? for (?:my |the )?(?:plants?|herbs?)\b", t):
        return False
    ppfd = ctx.assume("grow_ppfd", 200.0, "umol/m^2/s", "herbs, leafy greens and seedlings grow well at 150-300 "
                                                        "umol/m^2/s of light on the leaves")
    area = ctx.assume("grow_area_m2", 0.09, "m^2", "a 30 x 30 cm tray or a few pots")
    reach = ctx.assume("grow_light_fraction", 0.7, "1", "about 70 % of the light lands on the plants from close above")
    eff = ctx.assume("grow_led_umol_per_j", 1.5, "umol/J", "budget full-spectrum LED strips and panels give about "
                                                           "1-2 umol of plant light per joule")
    need_w = ppfd * area / reach / eff
    said = re.search(r"\b(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|h)\s+(?:a|per|each|every)\s+day\b", t)
    hours = float(said.group(1)) if said else ctx.assume("grow_light_hours", 16.0, "h", "herbs, greens and "
                                                         "seedlings take 14-16 h of light a day")
    start = ctx.assume("grow_light_on_hour", 6.0, "h", "lights on at 6 am, off at 10 pm")
    sub["numbers"].update({"grow_ppfd": ppfd, "grow_area_m2": area, "grow_light_w_need": round(need_w, 1),
                           "light_on_h": start, "light_hours": hours})
    p = LV.choose(ctx, sub, "grow light", "full spectrum led grow light strip 12v", lambda p: (
        (K.spec(p, "power_w") or 0) >= need_w, f"{_f(K.spec(p, 'power_w'))} W against {need_w:.1f} W"),
        "grow light for the plant area", states=["power_w"],
        reqs=[LV.words_req("has", ["grow light"], "a full-spectrum grow light, made for plants")],
        alt=["full spectrum led grow light panel", "usb grow light full spectrum"])
    if not p:
        return True
    p["family"] = "led"
    add_part(sub, "grow light", p, 1, f"{_f(K.spec(p, 'power_w'))} W of full-spectrum LEDs: {ppfd:g} umol/m^2/s on "
                                      f"{area:g} m^2 needs {need_w:.1f} W", inside=False)
    v = power_rail(p, 12.0)
    w = K.spec(p, "power_w")
    sub["loads"].append({"name": p["name"], "rail_v": v, "active_ma": round(w / v * 1000), "sleep_ua": 0,
                         "motor": True})
    _switch(ctx, sub, w / v * 1.25, "grow light")
    return True


def laser_light(ctx: Ctx, sub: dict) -> bool:
    """A laser's beam or dot (a tripwire, a cat toy): a small red laser module (KY-008 class, 650 nm, under 5 mW) on
    one digital pin. False when the build's light is not a laser."""
    if not sub["params"].get("laser"):
        return False
    p = size_simple(ctx, sub, "laser module", "ky-008 laser module 650nm 5v", "led", {"type": "gpio", "n": 1, "logic_v": 5},
                    "a red dot laser module (650 nm, class 3R or less): the beam or the dot", inside=False,
                    alt=["650nm red laser diode module 5v", "laser transmitter module 5v"],
                    reqs=[LV.words_req("product", ["laser"], "a laser diode module, not a pointer pen or a level")])
    if p:
        sub["numbers"]["laser"] = True
        if sub["loads"]:
            sub["loads"][-1].update({"rail_v": 5, "active_ma": K.spec(p, "active_ma") or 30})
    return True


def size_illumination(ctx: Ctx, sub: dict) -> None:
    if laser_light(ctx, sub):
        return
    if not sub["params"].get("count") and grow_light(ctx, sub):
        return
    task = None if sub["params"].get("count") else task_light_leds(ctx)
    n = sub["params"].get("count") or task or ctx.assume("led_count", 8, "LEDs", "eight addressable LEDs light a "
                                                         "small subject or a lamp shade evenly (a ring of 8)")
    if task:
        sub["numbers"]["leds_for_task_light"] = task
    Rq = __import__("benchwright.picker", fromlist=["Req"]).Req
    p = size_simple(ctx, sub, "LEDs", "ws2812b led ring 8" if n <= 16 else f"ws2812b led strip {n} leds 5v", "led",
                    {"type": "gpio", "n": 1, "logic_v": 5},
                    f"{n:g} addressable LEDs" + (" for the desk illuminance" if task else ""), inside=False,
                    alt=["ws2812b addressable led strip 5v", "neopixel ring" if n <= 16 else "ws2812b 60 leds per meter"],
                    reqs=[Rq("count", ">=", n, "LEDs", "the light on the desk a lamp is for" if task else
                             "lights the subject from every side", "the lighting block")])
    if p:
        sub["numbers"]["led_count"] = n
        per = K.spec(p, "ma_per_led_max") or _load_ma(ctx, p, "ma_per_led_max", 60, "WS2812-class pixels draw up to "
                                                       "60 mA each at full white (rules/components.json)")
        sub["loads"][-1].update({"rail_v": 5, "active_ma": per * n, "note": "every LED at full white (the worst case)"})


def size_user_input(ctx: Ctx, sub: dict) -> None:
    t = ctx.spec.request.lower()
    if re.search(r"\bjoy-?sticks?\b|\bthumb-?sticks?\b", t):
        # a two-axis analog stick with a push switch (KY-023 class): two analog pins and one digital
        p = size_simple(ctx, sub, "joystick", "analog joystick module 2 axis", "input", None,
                        "two-axis stick to steer it, with a push switch", inside=False,
                        alt=["ky-023 joystick module", "dual axis xy joystick module"],
                        reqs=[LV.words_req("product", ["joystick"], "a two-axis analog stick")])
        if p:
            sub["params"]["qty"] = 1
            sub["numbers"]["joystick"] = True
            for axis in ("X", "Y"):
                sub["pins"].append({"type": "adc", "n": 1, "device": f"{p['name']} {axis}", "logic_v": 3.3})
            sub["pins"].append({"type": "gpio", "n": 1, "device": f"{p['name']} button", "logic_v": 3.3})
            if sub["loads"]:
                sub["loads"][-1].update({"active_ma": 1, "sleep_ua": 0})
        return
    n = sub["params"].get("buttons") or (1 if re.search(r"scale|weigh|tare", t) else 2)
    n = count_of(t, r"keys?|buttons?|switch(?:es)?", n)   # "6 keys", "a stream deck with 12 buttons"
    sub["params"]["qty"] = n
    p = size_simple(ctx, sub, "buttons", "tactile push button switch 12mm", "input",
                    {"type": "gpio", "n": n, "logic_v": 3.3}, f"{n} push buttons", inside=False, qty=n,
                    alt=["momentary push button switch panel mount"],
                    reqs=[LV.words_req("has", ["tactile"], "a momentary push button")])
    if p:
        sub["loads"][-1].update({"active_ma": 0, "sleep_ua": 0})


def size_display(ctx: Ctx, sub: dict) -> None:
    size_simple(ctx, sub, "display", "0.96 inch oled display i2c 128x64", "display", {"type": "i2c", "n": 1,
                "logic_v": 3.3}, "cheapest display that shows a line of readings", inside=False,
                alt=["lcd1602 i2c display", "ssd1306 oled i2c"], states=["bus"])
    # a 5 V-only I2C backpack pulls SDA/SCL to 5 V: io.py reads that from the part's supply range


def size_alert(ctx: Ctx, sub: dict) -> None:
    # an active buzzer has its own oscillator: one fixed note. A build that plays notes (a theremin, a melody) needs
    # a passive one, which sounds the frequency the pin drives it at
    if re.search(r"\btheremin\b|\bplays? (?:a )?(?:tones?|notes?|pitch|melod\w*|songs?|tunes?)\b|\bmelod\w*|\bpiano\b",
                 ctx.spec.request.lower()):
        size_simple(ctx, sub, "buzzer", "passive buzzer module", "audio", {"type": "gpio", "n": 1, "logic_v": 3.3},
                    "plays the notes (a passive buzzer sounds the frequency it is driven at)", inside=True,
                    alt=["passive piezo buzzer 5v"], reqs=[LV.words_req("has", ["passive"], "plays any pitch")])
        return
    size_simple(ctx, sub, "buzzer", "active buzzer module 3.3v", "audio", {"type": "gpio", "n": 1, "logic_v": 3.3},
                "sounds the alert", inside=True, alt=["5v active buzzer"])


def size_card_reader(ctx: Ctx, sub: dict) -> None:
    """A 13.56 MHz RFID reader (RC522 class) with its cards and fobs: SPI to the controller, plus its reset pin."""
    p = size_simple(ctx, sub, "RFID reader", "rc522 rfid reader module 13.56mhz", "sensor", None,
                    "reads the cards and fobs it comes with", inside=False,
                    alt=["mfrc522 rfid module", "rfid reader module spi"],
                    reqs=[LV.words_req("product", ["rfid"], "an RFID/NFC card reader")])
    if p:
        p.setdefault("specs", {}).setdefault("interface", "spi")
        io_pin(ctx, sub, p)
        sub["pins"].append({"type": "gpio", "n": 1, "device": f"{p['name']} RST", "logic_v": 3.3})
        if sub["loads"]:
            sub["loads"][-1].update({"rail_v": 3.3, "active_ma": K.spec(p, "active_ma") or
                                     _load_ma(ctx, p, "active_ma", 26, "an RC522 draws about 26 mA reading"),
                                     "sleep_ua": K.spec(p, "sleep_ua") or 10})


def size_timekeeping(ctx: Ctx, sub: dict) -> None:
    p = size_simple(ctx, sub, "real-time clock", "ds3231 rtc module i2c", "misc", None, "keeps the time through a "
                    "power cut", inside=True, alt=["ds3231 real time clock module"])
    if p:
        io_pin(ctx, sub, p)
        sub["loads"][-1].update({"rail_v": logic_rail(p), "active_ma": K.spec(p, "active_ma") or 0.2,
                                 "sleep_ua": K.spec(p, "sleep_ua") or 3})


def size_storage(ctx: Ctx, sub: dict) -> None:
    p = size_simple(ctx, sub, "microSD module", "micro sd card module spi", "misc", None, "stores the readings",
                    inside=True, alt=["microsd card breakout spi"])
    if p:
        if not K.spec(p, "interface"):                 # a card module talks SPI whatever its listing leaves out
            p.setdefault("specs", {})["interface"] = "spi"
        io_pin(ctx, sub, p)
        # a module with its own regulator and level shifter (4.5-5.5 V) goes on the 5 V rail
        rail = logic_rail(p)
        sub["loads"][-1].update({"rail_v": rail, "active_ma": K.spec(p, "active_ma") or
                                 _load_ma(ctx, p, "active_ma", 30, "SD cards draw tens of mA writing"),
                                 "sleep_ua": K.spec(p, "sleep_ua") or 100})


def size_pump(ctx: Ctx, sub: dict) -> None:
    flow = ctx.spec.value("flow_l_min") or ctx.assume("flow_l_min", 0.1, "L/min", "a drip-watering flow")
    head = ctx.assume("pump_head_m", 0.5, "m", "lift from the tank to the pot")

    def ptest(p):
        q, h = K.spec(p, "flow_l_min"), K.spec(p, "head_m")
        if q is None:
            return False, "not stated"
        if h is None and "peristaltic" in p.get("name", "").lower():
            ctx.assume("peristaltic_head", "flow independent of head", "", LV.actuator("pump")["head_note"])
            return q >= flow, f"{q} L/min (peristaltic: lifts {head:g} m at this flow)"
        if h is None:
            return False, "not stated"
        return q >= flow and h >= head, f"{q} L/min, {h} m head"
    n = count_of(ctx.spec.request, r"pumps?|liquids?|bottles?|drinks?|ingredients?|plants?|pots?")
    sub["numbers"]["pumps"] = n
    big = ctx.assume("pump_flow_max_ratio", 20.0, "1", "a pump more than 20 x the flow asked floods a small dose "
                                                     "before it can be switched off; one nearer the flow is "
                                                     "preferred unless it costs $5 more")
    p = LV.choose(ctx, sub, "pump", "mini dc water pump 5v", ptest, "pump for flow and head", states=["flow_l_min"],
                  key=lambda p: (K.price(p) or 99) + (5.0 if (K.spec(p, "flow_l_min") or 0) > big * flow else 0),
                  alt=["peristaltic pump 12v", "submersible water pump 3-6v"])
    if p:
        p["family"] = "pump"
        add_part(sub, "pump", p, n, "cheapest pump meeting flow and head" + (f"; one for each of the {n}" if n > 1
                                                                            else ""), inside=False)
        q = K.spec(p, "flow_l_min")
        sub["numbers"]["pump_flow_l_min"] = q
        if q and re.search(r"\bwater(?:s|ing)?\b|\bplants?\b|\bpots?\b|\bgarden|\birrigat", ctx.spec.request.lower()):
            dose = ctx.assume("water_dose_ml", 100.0, "mL", "about half a cup per pot each time the soil reads dry")
            sub["numbers"].update({"dose_ml": dose, "run_ms": round(dose / (q * 1000 / 60) * 1000)})
        LV.need(ctx, sub, "tubing", "silicone tubing for water pump", [
            LV.words_req("has", ["tubing"], "carries the liquid from the pump to where it goes")],
            why="carries the liquid from each pump" + (f"; cut into {n} runs" if n > 1 else ""),
            alt=["food grade silicone tube"])
        cur = K.spec(p, "current_a") or _load_ma(ctx, p, "current_a", 0.3, "small DC pumps draw a few hundred mA")
        for _ in range(n):
            sub["loads"].append({"name": p["name"], "rail_v": power_rail(p), "active_ma": cur * 1000,
                                 "sleep_ua": 0, "motor": True})
        _switch(ctx, sub, cur * 2, "pump", n)


def size_fan(ctx: Ctx, sub: dict) -> None:
    p = LV.choose(ctx, sub, "fan", "5v dc cooling fan 40mm", None, "moves air", alt=["dc brushless fan 5v"])
    if p:
        p["family"] = "fan"
        add_part(sub, "fan", p, 1, "moves air", inside=False)
        cur = K.spec(p, "current_a") or _load_ma(ctx, p, "current_a", 0.1, "small 5 V fans draw about 0.1 A")
        sub["loads"].append({"name": p["name"], "rail_v": power_rail(p), "active_ma": cur * 1000,
                             "sleep_ua": 0, "motor": True})
        _switch(ctx, sub, max(1.0, cur * 2), "fan")


def size_relay(ctx: Ctx, sub: dict) -> None:
    """A relay board that switches the user's own appliance: the load from the request's watts or the appliance's
    entry in rules/loads.json, at the mains voltage; contacts rated for it with the continuous or inrush margin. A
    garage door opener's button is a dry contact: the relay closes its two terminals."""
    Rq = __import__("benchwright.picker", fromlist=["Req"]).Req
    rules = LV.rules("loads")
    t = ctx.spec.request.lower()
    load = next((x for x in rules["loads"] if re.search(x["words"], t)), rules["loads"][-1])
    what = re.search(load["words"], t).group(0) if re.search(load["words"], t) else "appliance"
    if load.get("dry_contact"):
        v, amps = load["v"], load["a"]
        need = ctx.assume("relay_min_a", 1.0, "A", "the smallest relay boards are rated 1 A or more; the opener's "
                                                  "button carries far less")
        how = f"closes the {what}'s button terminals ({load['why']})"
    else:
        mw = re.search(r"\b(\d+(?:\.\d+)?)\s*(?:w|watts?)\b", t)
        w = float(mw.group(1)) if mw else ctx.assume(f"{what.replace(' ', '_')}_w", load["w"], "W", load["why"])
        v = ctx.assume("mains_v", rules["mains_v"], "V", rules["mains_v_why"])
        amps = w / v
        sf = ctx.assume("relay_sf", rules["continuous_sf"] if load.get("resistive") else rules["inrush_sf"], "1",
                        rules["continuous_sf_why"] if load.get("resistive") else rules["inrush_sf_why"])
        need = amps * sf
        how = f"switches the {what}: {w:g} W at {v:g} V is {amps:.2f} A, x {sf:g}"
    sub["numbers"].update({"switched": what, "load_a": round(amps, 3), "relay_need_a": round(need, 2),
                           "dry_contact": bool(load.get("dry_contact"))})
    line = LV.need(ctx, sub, "relay module", f"{'30a' if need > 10 else '10a'} relay module 1 channel 5v", [
        Rq("current_a", ">=", round(need, 2), "A", how, "rules/loads.json")],
        why=how, inside=True, alt=["5v relay module 1 channel", "relay module high low level trigger"])
    sub["loads"].append({"name": line["name"], "rail_v": 5, "active_ma": 75, "sleep_ua": 0,
                         "note": "a 5 V relay coil draws 70-90 mA while on"})
    sub["pins"].append({"type": "gpio", "n": 1, "device": line["name"], "logic_v": 3.3})
    if not load.get("dry_contact"):
        amp = LV.component("wire_ampacity_a")
        g = next((int(k) for k, x in sorted(((k, x) for k, x in amp.items() if not k.startswith("_")),
                                             key=lambda y: -int(y[0])) if x >= need), 12)
        sub["notes"].append(f"the relay goes in the {what}'s live wire at {v:g} V: {g} AWG or thicker for "
                            f"{need:.1f} A, every mains joint inside the closed box")


def size_valve(ctx: Ctx, sub: dict) -> None:
    """A normally closed solenoid valve on a line already under pressure (a tap, a hose): it shuts when the power is
    off, and a MOSFET board with a flyback diode switches its coil."""
    def test(p):
        nm = (p.get("name") or "").lower() + " " + str((p.get("specs") or {}).get("description", "")).lower()
        nc = bool(re.search(r"normally[- ]closed|\bn/?c\b", nm))
        return nc, "normally closed" if nc else "not stated as normally closed"
    p = LV.choose(ctx, sub, "solenoid valve", "12v solenoid valve normally closed 1/2 inch", test,
                  "valve that shuts without power", alt=["solenoid valve 12v water", "electric solenoid valve n/c"])
    if not p:
        ctx.design.check(f"SEL-{_tag(sub)}-VALVE", False, f"{sub['name']}: no listing proves a normally closed valve",
                         "selection")
        return
    p["family"] = "valve"
    add_part(sub, "solenoid valve", p, 1, "normally closed: shuts when the power is off", inside=False)
    v = K.spec(p, "voltage_v") or 12
    cur = K.spec(p, "current_a") or _load_ma(ctx, p, "current_a", 0.5, "a 12 V, 1/2 in solenoid valve coil draws "
                                                                      "about 0.5 A")
    if cur > 20:                                     # read in mA
        cur = cur / 1000
    sub["loads"].append({"name": p["name"], "rail_v": v, "active_ma": cur * 1000, "sleep_ua": 0, "motor": True})
    _switch(ctx, sub, cur * 2, "valve coil")
    sub["notes"].append("direct-acting and pilot valves need some line pressure to seal: a tap or hose has it; a "
                        "tank with no head above the valve needs a pump instead")


def size_audio(ctx: Ctx, sub: dict) -> None:
    """An MP3 player board with its own amplifier, a speaker within its output, and a card for the files."""
    pl = LV.choose(ctx, sub, "MP3 player", "dfplayer mini mp3 module", None, "plays the sound files", inside=True,
                   alt=["mp3 player module micro sd uart", "audio player module"])
    if not pl:
        ctx.design.check(f"SEL-{_tag(sub)}-AUDIO", False, f"{sub['name']}: no listing for an MP3 player",
                         "selection")
        return
    pl["family"] = "audio"
    pl.setdefault("specs", {}).setdefault("interface", "uart")
    add_part(sub, "MP3 player", pl, 1, "decodes the files and drives a small speaker from its own amplifier",
             inside=True)
    io_pin(ctx, sub, pl)
    sub["loads"].append({"name": pl["name"], "rail_v": 5.0, "sleep_ua": 0, "active_ma": _load_ma(
        ctx, pl, "active_ma", 400, "a 3 W speaker at full volume takes about 0.4 A from 5 V")})
    sp = LV.choose(ctx, sub, "speaker", "3w 4 ohm speaker 40mm", None, "makes the sound", inside=False,
                   alt=["small speaker 8 ohm 2w", "mini speaker 3w"])
    if sp:
        sp["family"] = "audio"
        add_part(sub, "speaker", sp, 1, "within the player's 3 W output, 4 ohm or more", inside=False)
    card = LV.choose(ctx, sub, "microSD card", "micro sd card 16gb", None, "holds the sound files", inside=False,
                     alt=["microsd card 8gb", "micro sd memory card"])
    if card:
        card["family"] = "misc"
        add_part(sub, "microSD card", card, 1, "holds the sound files (FAT32)", inside=False)


def size_conveyor(ctx: Ctx, sub: dict) -> None:
    """A belt over two rollers, the drive roller on a DC gearmotor: the roller torque carries the belt's load against
    the friction of the belt sliding on its bed, the roller speed gives the belt speed."""
    s, d = ctx.spec, ctx.design
    load = s.value("load_kg") or ctx.assume("conveyor_load_kg", 0.5, "kg", "small objects spread along a desktop belt")
    speed = s.value("speed_mps") or ctx.assume("conveyor_speed", 0.05, "m/s", "slow enough for a sensor or a camera "
                                                                              "to read each object as it passes")
    r = ctx.assume("conveyor_roller_r_m", 0.015, "m", "30 mm printed rollers")
    mu = ctx.assume("conveyor_bed_mu", 0.4, "1", "a fabric or rubber belt sliding on a printed bed")
    belt_kg = ctx.assume("conveyor_belt_kg", 0.1, "kg", "a 50 mm x 1 m rubber belt")
    fr = ctx.calc("dynamics_vibration.torque_from_force", {"force": f"{mu * (load + belt_kg) * G} N",
                                                           "lever_arm": f"{r} m", "angle": "90 deg"})
    sf = ctx.assume("conveyor_sf", 2.0, "1", "belt tension and roller bearings add to the bed friction")
    need_t = (fr or {}).get("torque", 0.05) * 100 * sf
    need_rpm = speed / (2 * math.pi * r) * 60
    sub["numbers"].update({"load_kg": load, "belt_speed_mps": speed, "roller_torque_need_ncm": round(need_t, 2),
                           "roller_rpm_need": round(need_rpm, 1)})
    _gear_drive(ctx, sub, need_t, need_rpm, "turns the drive roller", "runs the motor; PWM sets the belt speed")


def _gear_drive(ctx: Ctx, sub: dict, need_t: float, need_rpm: float, does: str, drv_does: str) -> dict | None:
    """A DC gearmotor that gives the torque at the speed (at the rules' working fractions of its stall torque and
    no-load speed), and an H-bridge rated for its stall current, two pins: direction and speed."""
    tf = ctx.assume("gearmotor_torque_fraction", _rule("dc_gear", "torque_fraction"), "1", _rule("dc_gear", "torque_why"))
    sp = ctx.assume("gearmotor_speed_fraction", _rule("dc_gear", "speed_fraction"), "1", _rule("dc_gear", "speed_why"))

    def test(p):
        tq = K.spec(p, "stall_torque_ncm") * tf
        rpm = K.spec(p, "no_load_rpm") * sp
        return tq >= need_t and rpm >= need_rpm, f"{_f(tq)} N*cm ({tf:g} of stall) and {rpm:.0f} rpm at load"
    m = LV.choose(ctx, sub, "gear motor", "dc gear motor 12v low rpm" if need_rpm < 150 else "dc gear motor tt 3-6v",
                  test, f"gearmotor: {does}", states=["stall_torque_ncm", "no_load_rpm"],
                  alt=["jga25-370 gear motor 12v", "n20 gear motor", "dc gear motor tt 3-6v"])
    if not m:
        ctx.design.check(f"SEL-{_tag(sub)}-MOTOR", False, f"{sub['name']}: no listing proves a gearmotor gives "
                                                          f"{_f(need_t)} N*cm at {need_rpm:.0f} rpm", "selection")
        return None
    m["family"] = "motor_dc_gear"
    add_part(sub, "gear motor", m, 1, f"{does}: {_f(need_t)} N*cm at {need_rpm:.0f} rpm", inside=False)
    stall = K.spec(m, "stall_current_a") or 1.0
    df = _rule("dc_gear", "driver_stall_fraction")
    drv = LV.choose(ctx, sub, "motor driver", "dc motor driver pwm",
                    lambda p: (K.spec(p, "current_a_cont") >= df * stall,
                               f"{K.spec(p, 'current_a_cont'):g} A against {df * stall:.2f} A"),
                    "driver for the gearmotor", states=["current_a_cont"], inside=True,
                    reqs=[LV.words_req("drives", ["dc"], "drives brushed DC motors")],
                    alt=["l298n motor driver", "tb6612fng motor driver"])
    if drv:
        drv["family"] = "motor_driver"
        add_part(sub, "motor driver", drv, 1, drv_does, inside=True)
    _motor_load(ctx, sub, m, drv)
    sub["pins"][-1].update({"n": 2, "device": f"{(drv or {}).get('name', 'motor driver')} IN1-IN2"})
    return m


def size_blinds(ctx: Ctx, sub: dict) -> None:
    """A roller blind or curtain wound by a gearmotor: the roller holds the blind's weight at its radius (the worst
    case, fully lowered, the whole blind hangs from it), and turns fast enough to open the window in the time set."""
    s = ctx.spec
    t = s.request.lower()
    mass = s.value("load_kg") or ctx.assume("blind_mass_kg", 1.0, "kg", "a fabric roller blind for a 1 m window "
                                                                        "with its bottom bar")
    drop = ctx.assume("blind_drop_m", 1.5, "m", "a household window's height")
    secs = ctx.assume("blind_open_s", 30.0, "s", "opens in half a minute")
    r = ctx.assume("blind_roller_r_m", 0.015, "m", "a 28-32 mm roller tube; curtain-cord pulleys are similar")
    sf = ctx.assume("blind_sf", 2.0, "1", "the spring-less roller's friction and the blind's bottom bar catching")
    if re.search(r"\btilt|venetian|slats?\b", t):
        mass = ctx.assume("tilt_rod_kg", 0.2, "kg", "a venetian blind's tilt rod turns the slats, not the whole blind")
    hold = ctx.calc("dynamics_vibration.torque_from_force", {"force": f"{mass * G} N", "lever_arm": f"{r} m",
                                                             "angle": "90 deg"})
    need_t = (hold or {}).get("torque", 0.15) * 100 * sf
    need_rpm = drop / secs / (2 * math.pi * r) * 60
    sub["numbers"].update({"blind_mass_kg": mass, "roller_torque_need_ncm": round(need_t, 2),
                           "roller_rpm_need": round(need_rpm, 1), "open_s": secs})
    _gear_drive(ctx, sub, need_t, need_rpm, "winds the blind", "runs the motor up and down")
    sub["notes"].append("the firmware stops the motor by run time; a limit switch at each end makes it exact")


def size_electromagnet(ctx: Ctx, sub: dict) -> None:
    """A lifting electromagnet: holding force above the heaviest steel part's weight with a margin for an air gap
    and a rough surface; a MOSFET board with a flyback diode switches the coil."""
    s, d = ctx.spec, ctx.design
    load = s.value("load_kg") or ctx.assume("magnet_load_kg", 0.2, "kg", "no mass in the request: a handful of "
                                                                         "screws or a small steel part")
    sf = ctx.assume("magnet_sf", 3.0, "1", "a rated holding force is on flat, thick, clean steel; a screw or a thin "
                                          "part with an air gap holds a third of it or less")
    need = load * G * sf
    sub["numbers"].update({"load_kg": load, "holding_force_need_n": round(need, 2)})
    p = LV.choose(ctx, sub, "electromagnet", "12v electromagnet holding solenoid lifting magnet",
                  lambda p: (K.spec(p, "force_n") >= need, f"{_f(K.spec(p, 'force_n'))} N against {_f(need)} N"),
                  "electromagnet for the holding force", states=["force_n"],
                  alt=["electromagnet 12v 25n", "lifting electromagnet 5v"])
    if not p:
        d.check(f"SEL-{_tag(sub)}-MAGNET", False, f"{sub['name']}: no listing proves {need:.0f} N of holding force",
                "selection")
        return
    p["family"] = "solenoid"
    add_part(sub, "electromagnet", p, 1, f"holds {need:.0f} N: {load * 1000:.0f} g x g x {sf:g}", inside=False)
    cur = K.spec(p, "current_a") or _load_ma(ctx, p, "current_a", 0.3, "a 20-25 mm, 12 V holding magnet draws about "
                                                                     "0.2-0.4 A")
    sub["loads"].append({"name": p["name"], "rail_v": K.spec(p, "voltage_v") or 12, "active_ma": cur * 1000,
                         "sleep_ua": 0, "motor": True})
    _switch(ctx, sub, max(1.0, cur * 2), "electromagnet")


def size_haptic(ctx: Ctx, sub: dict) -> None:
    """A coin vibration motor on a MOSFET board: a pin cannot drive a motor, and the board's diode takes its
    switch-off spike."""
    p = LV.choose(ctx, sub, "vibration motor", "coin vibration motor 3v 10mm", None, "buzzes when switched on",
                  alt=["mini vibration motor 3v", "vibration motor module"])
    if not p:
        ctx.design.check(f"SEL-{_tag(sub)}-HAPTIC", False, f"{sub['name']}: no listing for a vibration motor",
                         "selection")
        return
    p["family"] = "motor"
    add_part(sub, "vibration motor", p, 1, "a coin motor small enough to wear", inside=False)
    cur = K.spec(p, "current_a") or _load_ma(ctx, p, "current_a", 0.08, "a 10 mm coin motor draws about 80 mA at 3 V")
    if cur > 5:                                       # read in mA
        cur = cur / 1000
    sub["loads"].append({"name": p["name"], "rail_v": logic_rail(p), "active_ma": cur * 1000, "sleep_ua": 0,
                         "motor": True})
    _switch(ctx, sub, max(0.5, cur * 2), "vibration motor")


# ------------------------------------------------------------------------------------------------ the slingshot
def size_ammo(ctx: Ctx, sub: dict) -> None:
    dmm = ctx.spec.value("ammo_mm") or ctx.assume("ammo_mm", 9.5, "mm", "no shot size in the request; 3/8 in "
                                                  "(9.5 mm) steel, the most common slingshot shot, is assumed")

    def test(p):
        dd = K.spec(p, "diameter_mm")
        return abs(dd - dmm) <= 0.6, f"{dd:g} mm against {dmm:g} mm"
    p = LV.choose(ctx, sub, "shot", f"{dmm:g}mm steel ball slingshot ammo", test, "shot of the size asked for",
                  states=["diameter_mm"], key=lambda p: (K.price(p) or 99) / (K.spec(p, "pack_qty") or 1),
                  alt=["3/8 inch steel slingshot ammo", "steel ball slingshot ammo"])
    if not p:
        ctx.design.check("SEL-AMMO", False, f"no listing proves {dmm:g} mm shot", "selection")
        return
    p["family"] = "ammo"
    add_part(sub, "shot", p, 1, f"{K.spec(p, 'pack_qty') or '?'} per pack", inside=False)
    m = None
    if K.spec(p, "mass_g") and K.spec(p, "pack_qty") and K.spec(p, "mass_g") > 50:
        m = K.spec(p, "mass_g") / K.spec(p, "pack_qty")            # the pack's stated weight over its count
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
            return False, "not stated"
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
    b = LV.choose(ctx, sub, "elastic bands", "slingshot flat bands latex", test, "band for the shot speed",
                  alt=["slingshot latex sheet 0.7mm", "slingshot latex tube 1745"])
    if not b:
        d.check("SEL-BANDS", False, "no listing proves a band gives the shot speed" + (f" for {rng:g} m" if rng else "")
                + ("" if not ctx.not_grounded else " (a band calculation could not be grounded)"), "selection")
        return
    b["family"] = "elastic"
    nb = b["_b"]
    add_part(sub, "elastic bands", b, 1, f"cut two {nb['band_l0_mm']:.0f} mm lengths", inside=False)
    LV.need(ctx, sub, "pouch", "slingshot pouch", [LV.words_req("has", ["pouch"], "holds the shot")],
            why=f"holds the {((ammo or {}).get('numbers') or {}).get('ammo_mm', 9.5):g} mm shot")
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
    LV.need(ctx, sub, "safety glasses", "ansi z87.1 safety glasses", [LV.words_req("has", ["z87"], "rated to the ANSI "
            "Z87.1 eye-protection standard")], why="a band or a shot can come back at the face", to_run=True)


WOOD_LENGTHS_IN = (1.25, 1.5, 1.75, 2.0, 2.5, 3.0, 3.5)     # stocked wood screw lengths


def size_fixings(ctx: Ctx, sub: dict, load_n: float, grip_mm: float = 8.0) -> None:
    """Wood screws into a stud: withdrawal (learned NDS formula) against the pull-out force at the top screw. The
    thread in the stud is the screw's own length less the plate it passes through, the drywall and its tip; a stock
    screw too short for the force is replaced by one bought live, long enough."""
    d = ctx.design
    Gs = ctx.assume("stud_specific_gravity", 0.42, "1", "spruce-pine-fir stud, the lowest common framing species "
                                                       "(NDS Table 12.3.3A)")
    drywall = ctx.assume("drywall_mm", 12.5, "mm", "1/2 in drywall between the bracket and the stud")
    cands = [p for p in K.family("fastener", "hardware") if "wood" in (p["id"] + p["name"]).lower()
             or "lag" in (p["id"] + p["name"]).lower()]
    gauges = LV.component("wood_screw_diameter_mm")

    def pen_of(length_mm: float, dia_mm: float) -> float:
        """Thread in the stud, in inches: the length past the plate and the drywall, less the tapered tip (about
        one diameter long), which holds little."""
        return max(0.0, (length_mm - grip_mm - drywall - dia_mm) / 25.4)

    def dia(p):
        v = K.spec(p, "diameter_mm")
        if v:
            return v
        m = re.search(r"#\s*(\d{1,2})", str((p.get("specs") or {}).get("thread", "")) + " " + p.get("name", ""))
        return gauges.get(m.group(1)) if m else None

    rows, best = [], None
    for p in cands:
        dia_mm = dia(p)
        if not dia_mm:
            rows.append({"id": p["id"], "name": p["name"], "price_usd": K.price(p), "ok": False,
                         "detail": "screw diameter not stated"})
            continue
        length = K.spec(p, "length_mm")
        w = ctx.learned("learned.wood_screw_withdrawal_nds", {"Gs": Gs, "D": dia_mm / 25.4},
                        "wood screw withdrawal in a stud",
                        "NDS wood screw withdrawal design value formula specific gravity", "lbf/in")
        pen = pen_of(length, dia_mm) if length else None
        per = w * pen * 4.4482216 if w is not None and pen is not None else None
        ok = per is not None and per >= load_n
        rows.append({"id": p["id"], "name": p["name"], "price_usd": K.price(p), "ok": ok,
                     "detail": (f"{pen:.2f} in of thread in the stud: {per:.0f} N for the top screw against "
                                f"{load_n:.0f} N pull-out") if per is not None else
                     "length not stated" if not length else "withdrawal could not be grounded"})
        if ok and (best is None or K.order_cost(p) < K.order_cost(best[0])):
            best = (p, per, pen)
    sub.setdefault("screens", []).append({"what": "wood screws for the pull-out force (standard stock)", "rows": rows})
    why = f"two into the stud, through {grip_mm:g} mm of plate and {drywall:g} mm of drywall"
    if best:
        s, per, pen = best
        add_part(sub, "wood screws", s, 1, why, inside=False)
    else:
        s, per, pen = _longer_wood_screw(ctx, sub, load_n, Gs, gauges, pen_of, why)
    if s is not None:
        sub["numbers"].update({"withdrawal_per_screw_n": round(per, 1), "pullout_n": round(load_n, 1),
                               "screw_penetration_in": round(pen, 2), "screw_grip_mm": grip_mm})
        d.check("SEL-FIXINGS", True, f"{s['name']}: {pen:.2f} in of thread in the stud, so the top screw holds "
                                     f"{per:.0f} N in withdrawal against the {load_n:.0f} N it takes", "selection")
    else:
        d.check("SEL-FIXINGS", False, f"no wood screw found that holds {load_n:.0f} N in withdrawal through "
                                      f"{grip_mm:g} mm of plate and {drywall:g} mm of drywall", "selection")


def _longer_wood_screw(ctx: Ctx, sub: dict, load_n: float, Gs: float, gauges: dict, pen_of, why: str):
    """A wood screw bought live, long enough that its thread in the stud holds the pull-out: the shortest stocked
    length that reaches it, its gauge and length proved by the listing."""
    from ...picker import Req, ReqSet
    for gauge in ("8", "10"):
        dia_mm = gauges.get(gauge)
        if not dia_mm:
            continue
        w = ctx.learned("learned.wood_screw_withdrawal_nds", {"Gs": Gs, "D": dia_mm / 25.4},
                        "wood screw withdrawal in a stud",
                        "NDS wood screw withdrawal design value formula specific gravity", "lbf/in")
        if not w:
            continue
        need_in = load_n / 4.4482216 / w
        L = next((x for x in WOOD_LENGTHS_IN if pen_of(x * 25.4, dia_mm) >= need_in), None)
        if L is None:
            continue
        frac = {0.25: "1/4", 0.5: "1/2", 0.75: "3/4"}.get(L - int(L))
        txt = f"{int(L)}-{frac}" if frac else f"{int(L)}"
        rs = ReqSet("wood screws", f"#{gauge} x {txt} inch wood screws",
                    [Req("wood_gauge", "==", float(gauge), "", "the gauge its withdrawal is worked out for", "NDS"),
                     Req("length_mm", ">=", round(L * 25.4 - 0.5, 1), "mm",
                         f"puts {need_in:.2f} in of thread into the stud", "NDS withdrawal")],
                    qty=2, does="hold the wall bracket to the stud")
        pk = ctx.buy(sub, rs)
        if pk is None or not pk.listing:
            continue
        line = add_pick(ctx, sub, pk)
        line["role"] = "wood screws"
        line["why"] = why + f"; #{gauge} x {txt} in"
        got = (proven_num(pk, "length_mm") or L * 25.4)
        pen = pen_of(got, dia_mm)
        return {"name": line["name"]}, w * pen * 4.4482216, pen
    return None, 0.0, 0.0


def proven_num(pk, key: str):
    from ...picker.pick import proven
    v = proven(pk, key)
    return v if isinstance(v, (int, float)) else None


def request_temp_c(text: str) -> float | None:
    """A temperature the request states: "holds 25 C", "at 26 degrees", "140 F" (not a LiPo's "25C" rating)."""
    t = text.lower()
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:°\s*|deg(?:rees?)?\s*)?(c|celsius|f|fahrenheit)\b"
                  r"(?!\s*(?:lipo|li-?po|batter|rating|discharge|burst))", t)
    if not m or (m.group(2) == "c" and not re.search(r"°|deg|\s", m.group(0)[len(m.group(1)):] or "")):
        return None                                    # "25c" glued to the number is a battery's C rating
    v = float(m.group(1))
    v = (v - 32) * 5 / 9 if m.group(2).startswith("f") else v
    return v if -40 <= v <= 250 else None


def size_heater(ctx: Ctx, sub: dict) -> None:
    """Heat lost from the warm surface at the set temperature: natural convection from the side (vertical plate)
    and the top (horizontal plate facing up) through engcalc, plus radiation; the heater supplies that x 1.5. A water
    tank (an aquarium) is held at the request's temperature by a submersible heater; anything else by a pad."""
    t = ctx.spec.request.lower()
    tank = re.search(r"\baquariums?\b|\bfish ?tanks?\b|\bturtle tanks?\b|\bwater (?:tank|bath)\b|\breptile water\b", t)
    t_set = ctx.spec.value("temp_c") or request_temp_c(ctx.spec.request) or (
        ctx.assume("hold_temp_c", 25.0, "degC", "tropical fish keep well at 24-26 degC; no temperature in the "
                   "request") if tank else
        ctx.assume("hold_temp_c", 60.0, "degC", "drinking-warm coffee is served around 60 degC; no temperature in "
                   "the request"))
    room = ctx.assume("room_temp_c", 20.0, "degC", "indoor air")
    if tank:
        # the tank's glass is at the water's temperature: its sides and its open top lose the heat
        l_mm = ctx.assume("tank_length_mm", 500.0, "mm", "a common 40 L (10 gal) tank: 50 x 25 x 32 cm")
        w_mm = ctx.assume("tank_width_mm", 250.0, "mm", "the same tank's depth front to back")
        h_mm = ctx.assume("tank_height_mm", 320.0, "mm", "the same tank's height")
        side = 2 * (l_mm + w_mm) * h_mm * 1e-6
        top = l_mm * w_mm * 1e-6
        top_len = top / (2 * (l_mm + w_mm) * 1e-3)    # area over perimeter, the plate's characteristic length
    else:
        d_mm = ctx.assume("warm_object_d_mm", 85.0, "mm", "a typical mug's diameter")
        h_mm = ctx.assume("warm_object_h_mm", 95.0, "mm", "a typical mug's height")
        side = math.pi * d_mm * h_mm * 1e-6
        top = math.pi * (d_mm / 2) ** 2 * 1e-6
        top_len = d_mm / 4000
    q = 0.0
    for geo, L, A in (("vertical_plate", h_mm / 1000, side), ("horizontal_plate_facing_up", top_len, top)):
        r = ctx.calc("thermal.natural_convection", {"geometry": geo, "length": f"{L} m", "t_surface": f"{t_set} degC",
                                                    "t_fluid": f"{room} degC", "fluid": "air", "area": f"{A} m^2"})
        q += (r or {}).get("q", 0)
    eps = ctx.assume("emissivity", 0.9, "1", "glass" if tank else "a glazed ceramic mug")
    rad = ctx.calc("thermal.radiation_small_body", {"emissivity": eps, "area": f"{side + top} m^2",
                                                    "t_surface": f"{t_set} degC", "t_surroundings": f"{room} degC"})
    q += (rad or {}).get("q", 0) if rad else 0
    sf = ctx.assume("heater_sf", _rule("heater", "safety_factor"), "1", _rule("heater", "safety_factor_why"))
    need_w = q * sf
    sub["numbers"].update({"heat_loss_w": round(q, 2), "heater_need_w": round(need_w, 2), "hold_temp_c": t_set})
    v = 12 if need_w > 8 or tank else 5
    role, query, alt = (("water heater", "12v submersible aquarium heater", ["12v aquarium heater", "12v immersion "
                         "heater water"]) if tank else
                        ("heater pad", f"{v}v heating pad", [f"{v}v silicone heater pad", f"{v}v heating film"]))
    pad = LV.choose(ctx, sub, role, query, lambda p: (
        abs(K.spec(p, "voltage_v") - v) <= 0.6 and K.spec(p, "power_w") >= need_w,
        f"{K.spec(p, 'voltage_v'):g} V, {K.spec(p, 'power_w'):g} W against {v} V, {need_w:.1f} W"),
        f"heater for {need_w:.1f} W at {v} V", states=["voltage_v", "power_w"], alt=alt)
    if pad:
        pad["family"] = "heater"
        add_part(sub, role, pad, 1, f"loses {q:.1f} W at {t_set:g} degC; x {sf:g} to warm up", inside=False)
        name = pad["name"]
        w = K.spec(pad, "power_w")
    else:
        name, w = f"{v} V {role}", need_w
    sub["loads"].append({"name": name, "rail_v": v, "active_ma": round(w / v * 1000), "sleep_ua": 0,
                         "motor": True})
    _switch(ctx, sub, w / v * 2, "heater")
    # the loop needs the warmed surface's temperature: a contact probe, not an air sensor
    ts = LV.choose(ctx, sub, "temperature sensor", "ds18b20 waterproof temperature probe", None,
                   "closes the loop on the warm surface (a contact probe)",
                   reqs=[LV.words_req("has", ["probe", "waterproof"], "a contact probe, not an air sensor")],
                   alt=["10k ntc thermistor probe"])
    if ts:
        ts["family"] = "sensor"
        add_part(sub, "temperature sensor", ts, 1, "closes the loop on the warm surface (a contact probe)",
                 inside=False)
        io_pin(ctx, sub, ts)
    ctx.design.check("SEL-HEATER", pad is not None,
                     f"{sub['name']}: {q:.1f} W lost at {t_set:g} degC (convection and radiation); heater sized at "
                     f"{need_w:.1f} W" + ("" if pad else "; no listing proves a heater of that power"), "selection")


def size_navigation(ctx: Ctx, sub: dict) -> None:
    from ...picker import Req, ReqSet
    if not any(x["block"] == "lift" for x in ctx.subs):
        # a build on the ground (a tracker, a logger): a serial GPS module the controller reads on its UART pins
        p = LV.choose(ctx, sub, "GNSS receiver", "neo-6m gps module uart", lambda p: (
            bool(re.search(r"\bgps\b|\bgnss\b|neo-?[678]m|\bm10\b|\bl76\b|atgm336", p.get("name", ""), re.I)),
            "a GPS receiver"), "position from satellites", inside=True,
            alt=["gps module uart ceramic antenna", "atgm336h gps module"])
        if p:
            p["family"] = "sensor"
            add_part(sub, "GNSS receiver", p, 1, "position from satellites, over a serial link", inside=True)
            sub["pins"].append({"type": "uart", "n": 1, "device": p["name"], "logic_v": 3.3,
                                "signals": ["TX", "RX"]})
            sub["loads"].append({"name": p["name"], "rail_v": logic_rail(p), "active_ma": K.spec(p, "active_ma")
                                 or _load_ma(ctx, p, "active_ma", 45, "a NEO-6M draws about 45 mA tracking"),
                                 "sleep_ua": 0})
        return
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


def fpv_rules() -> dict:
    import json
    from pathlib import Path
    return json.loads((Path(__file__).resolve().parents[2] / "rules" / "fpv.json").read_text(encoding="utf-8"))


def size_fpv_video(ctx: Ctx, sub: dict) -> None:
    """rules/fpv.json: camera, video transmitter and goggles on one video system, the one the request names or the
    default; each listing must state that system."""
    from ...picker import Req, ReqSet
    r = fpv_rules()
    text = ctx.spec.request.lower()
    system = next((k for k, v in r["systems"].items() if re.search(v["words"], text)), r["default"])
    s = r["systems"][system]
    why = (f"the request names {system}" if system != r["default"] or re.search(s["words"], text)
           else r["default_why"])
    sub["numbers"]["video_system"] = system
    ctx.ledger.emit("note", msg=f"{sub['name']}: {system} video ({why})")
    same = Req("video_system", "has_any", [system], "", f"{system} video, so the parts work together ({why})",
               "rules/fpv.json")
    band = Req("video_band", "has_any", [s["band"]], "", f"sends on {s['band'][:-3]} GHz, the band the goggles "
               "receive", "rules/fpv.json", must=False)
    mass = Req("mass_g", ">=", 0.1, "g", "its mass goes into the all-up mass", "mass loop", must=False)
    if s["combined"]:
        unit = ReqSet("video air unit", f"{system} air unit camera vtx", [same, mass], qty=1,
                      does="the camera and video transmitter in one, sending the picture to the goggles")
        add_pick(ctx, sub, ctx.buy(sub, unit))
    else:
        cam = ReqSet("FPV camera", f"{system} fpv camera", [same, mass], qty=1,
                     does="the small camera the pilot sees through")
        add_pick(ctx, sub, ctx.buy(sub, cam))
        pw = r.get("vtx_power_mw_min") or {}
        power = ([Req("tx_power_mw", ">=", pw["value"], "mW", pw["why"], "rules/fpv.json vtx_power_mw_min")]
                 if pw and not re.search(pw.get("except_words") or r"$^", text) else [])
        vtx = ReqSet("video transmitter", f"{system} 5.8ghz fpv vtx video transmitter",
                     [same, band, mass, *power,
                      Req("supply_v_max", "stated", None, "V", "its input range, to wire it to the flight pack or "
                          "5 V", "rules/fpv.json vtx_power", must=False)],
                     qty=1, does="sends the camera's picture to the goggles")
        add_pick(ctx, sub, ctx.buy(sub, vtx))
    gog = ReqSet("FPV goggles", f"{system} fpv goggles 5.8ghz", [same], qty=1,
                 does="show the pilot what the camera sees, live")
    add_pick(ctx, sub, ctx.buy(sub, gog), to_run=True)


def check_fpv_power(ctx: Ctx, subs: list[dict]) -> None:
    """After the lift has chosen its pack: the video transmitter runs from the pack (VBAT pad) or from 5 V."""
    sub = next((s for s in subs if s["block"] == "fpv_video"), None)
    if sub is None or ctx.lift is None:
        return
    line = next((p for p in sub["parts"] if p["role"] in ("video transmitter", "video air unit")), None)
    if line is None:
        return
    from . import stock as K
    rec = line.get("record") or {}
    lo, hi = K.spec(rec, "supply_v_min"), K.spec(rec, "supply_v_max")
    cmin, cmax = K.spec(rec, "cells_min"), K.spec(rec, "cells_max")
    if not isinstance(lo, (int, float)) and isinstance(cmin, (int, float)) and isinstance(cmax, (int, float)):
        lo, hi = cmin * 3.5, cmax * 4.2                # "2-6S": the packs it is rated for, empty to full
    cells = ctx.lift["cells"]
    pack = (cells * 3.5, cells * 4.2)                   # a LiPo pack from loaded empty to full charge
    if isinstance(lo, (int, float)) and isinstance(hi, (int, float)):
        if lo <= pack[0] and hi >= pack[1]:
            ok, how = True, f"on the flight controller's battery pad: {lo:g}-{hi:g} V covers the {cells}S pack " \
                            f"({pack[0]:.1f}-{pack[1]:.1f} V)"
        elif lo <= 5.0 <= hi:
            ok, how = True, f"on the flight controller's 5 V pad: {lo:g}-{hi:g} V takes 5 V (not the {cells}S pack)"
        else:
            ok, how = False, f"{lo:g}-{hi:g} V takes neither the {cells}S pack ({pack[0]:.1f}-{pack[1]:.1f} V) nor 5 V"
    else:
        ok, how = True, "its input range is not stated: wire it as its manual says (most take 2-6S or 5 V)"
    sub["notes"].append(f"video transmitter {how}")
    ctx.design.check("ERC-VTX-POWER", ok, f"{line['name'][:50]}: {how}", "electrical",
                     severity="error" if not ok else "warn" if "not stated" in how else "error")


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
    need = servo_listed(ctx, need)                     # stated at its rated voltage, run at 5 V
    rs = ReqSet("gripper servo", f"metal gear servo {max(5, math.ceil(need))}kg",
                [Req("torque_kgcm", ">=", round(need, 2), "kgf*cm", "closes the jaws hard enough that friction holds "
                     f"the heaviest object while moving, run at {SERVO_V:g} V", "machine_elements.friction_grip_force"),
                 Req("mass_g", ">=", 1, "g", "its mass goes into the all-up mass", "mass loop")],
                qty=1, does="opens and closes the claw")
    add_pick(ctx, sub, ctx.buy(sub, rs))
    sub["pins"].append({"type": "pwm", "n": 1, "device": "gripper servo", "logic_v": 3.3})


SIZERS = {"heater": size_heater, "rotary_axis": size_rotary, "linear_axis": size_linear, "positioner": size_positioner,
          "wheel_drive": size_wheel_drive, "sensing": size_sensing, "weighing": size_weighing,
          "imaging": size_imaging, "illumination": size_illumination, "display": size_display,
          "user_input": size_user_input, "alert": size_alert, "timekeeping": size_timekeeping,
          "storage": size_storage, "fluid_pump": size_pump, "fan": size_fan, "ammo": size_ammo,
          "linear_actuator": size_linear_actuator, "solenoid": size_solenoid,
          "navigation": size_navigation, "radio_link": size_radio_link, "grip": size_grip,
          "fpv_video": size_fpv_video, "arm": size_arm,
          "relay": size_relay, "valve": size_valve, "audio": size_audio, "haptic": size_haptic,
          "conveyor": size_conveyor, "electromagnet": size_electromagnet, "blinds": size_blinds,
          "card_reader": size_card_reader}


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
            elif t == "csi":
                continue
            else:
                need[t] = need.get(t, 0) + p["n"]
            if (p.get("logic_v") or 3.3) >= 4.5 and p["type"] not in ("i2c",):
                need["logic5"].append(p["device"])
    return need


def board_sleep_ua(c: dict) -> tuple[float, str]:
    """What a board draws with its chip asleep, when its listing does not say: a full development board keeps its
    linear regulator, its USB-serial chip and its power LED on; a board made for batteries does not."""
    n = (c.get("id", "") + " " + c.get("name", "")).lower()
    if re.search(r"low[- ]power|deep[- ]sleep\s*\d|firebeetle|tinypico|xiao|lolin\s*d32|feather|thing\s*plus", n):
        return 150.0, "a board made for batteries: its regulator draws tens of uA and its chip about 10 uA asleep"
    if re.search(r"devkit|dev\s*kit|development\s*board|nodemcu|wroom-?32\b.*(?:board|dev)|esp-?32s\b|\buno\b|\bnano\b",
                 n):
        return 6000.0, ("a development board's AMS1117-class regulator draws about 5 mA with nothing on it (its "
                        "datasheet's quiescent current), and its power LED about 1 mA, whether the chip sleeps or not")
    return 1000.0, "a board whose regulator and LED are not stated: about 1 mA kept on while the chip sleeps"


NATIVE_USB = (r"pro ?micro|32u4|leonardo|rp2040|\bpico\b|uno r4|nano r4|\br4\b|ra4m1|esp32-?s[23]|samd\d*|"
              r"\bxiao\b(?!.*esp32-?c3)|teensy|qt ?py|feather m[04]")


def size_controller(ctx: Ctx, sub: dict) -> None:
    s, d = ctx.spec, ctx.design
    others = [x for x in ctx.subs if x is not sub]
    need = pin_needs(others)
    wifi = s.has("wifi") or s.has("app") or (s.has("alert") and not any(x["block"] == "alert" for x in others))
    ble = s.has("bluetooth")
    host = next((x.get("needs_host") for x in others if x.get("needs_host")), None)
    # a macro pad or keyboard types into a computer: a chip with native USB (USB HID), not a USB-serial bridge
    hid = bool(re.search(r"\bmacro ?(?:pad|keyboard|keys?)\b|\bkeyboard\b|\bshortcut keys?\b|\bstream ?deck\b|"
                         r"\bhot ?keys?\b|\bhid\b", s.request.lower()))
    battery = s.has("battery") or bool(s.value("runtime_h")) or s.has("solar")
    # pins: i2c uses 2, spi 4, uart 2 each
    gpio_total = need["gpio"] + need["pwm"] + 2 * need["i2c"] + 4 * need["spi"] + 2 * need["uart"]
    sub["numbers"].update({"pins_needed": gpio_total, "adc_needed": need["adc"], "wifi": wifi, "ble": ble,
                           "camera_host": host})
    cam_line = next((p for x in others for p in x["parts"] if p.get("family") == "camera"), None)
    cam = (cam_line or {}).get("record")
    from .electrical import board_pinout, logic_v

    def test(p):
        sbc = bool(re.search(r"raspberry\s*pi(?!\s*pico)|single[- ]board", p.get("name", ""), re.I))
        p["family"] = "sbc" if sbc else "controller"
        if host == "csi" and not (sbc and (K.spec(p, "csi_camera") or re.search(r"raspberry\s*pi", p["name"], re.I))):
            return False, "the camera needs a CSI camera port (a Raspberry Pi)"
        bp = board_pinout(p)
        free = K.spec(p, "gpio")
        if bp[0] != "generic":
            free = min(free, len(bp[4])) if free else len(bp[4])   # only the pins the pinout table lists as free
        if not free:
            return False, "not stated"
        adc = 0 if sbc else (len(bp[5]) if bp[0] != "generic" else K.spec(p, "adc") or 0)
        if free < gpio_total:
            return False, f"{free} GPIO against {gpio_total} needed"
        if adc < need["adc"]:
            return False, f"{adc} ADC inputs against {need['adc']}"
        if wifi and not K.spec(p, "wifi"):
            return False, "no Wi-Fi stated"
        if ble and not K.spec(p, "ble"):
            return False, "no Bluetooth stated"
        if hid and not re.search(NATIVE_USB, p.get("name", ""), re.I):
            return False, "its chip has no native USB, so it cannot type as a keyboard"
        back5 = [q["device"] for x in others for q in x["pins"] if q.get("drives5")]
        p["_back5"] = bool(back5 and logic_v(p) < 4.5)
        if battery and sbc:
            return False, ("a Linux board cannot deep-sleep like a microcontroller: it draws hundreds of mA while on "
                           "(Zero 2 W: 350 mA typical, Raspberry Pi docs)")
        return True, f"{free} GPIO, {adc} ADC" + (", Wi-Fi" if K.spec(p, "wifi") else "")

    if cam is not None and K.spec(cam, "interface") == "self" and test(dict(cam))[0]:
        sub["notes"].append(f"the {cam['name']} runs the build itself: its own processor has the pins needed")
        sub["numbers"]["controller"] = cam["name"]
        c = cam
    else:
        if host == "csi":
            q, alt = "raspberry pi zero 2 w", ["raspberry pi 4 model b", "raspberry pi zero w"]
        elif wifi or ble:
            q, alt = "esp32 development board wifi", ["esp32-devkitc", "esp32-c3 development board",
                                                      "raspberry pi pico w"]
        else:
            q, alt = (("pro micro atmega32u4", ["raspberry pi pico rp2040", "arduino nano r4"]) if hid else
                      ("arduino nano board", ["esp32 development board", "raspberry pi pico", "arduino uno r3"]))
        c = LV.choose(ctx, sub, "controller board", q, test, "controller for the pins, radio and camera",
                      key=lambda p: (K.price(p) or 99) + (3.0 if p.get("_back5") else 0)
                      # a USB-C input asked for: a board whose own port is USB-C, unless it costs $5 more
                      + (5.0 if s.has("usb_c") and str(K.spec(p, "usb") or "").lower() != "usb-c" else 0),
                      alt=alt, inside=True)
        if not c:
            d.check("SEL-CONTROLLER", False, f"no listing proves a controller has {gpio_total} GPIO, {need['adc']} ADC"
                    + (", Wi-Fi" if wifi else "") + (" and a CSI camera port" if host == "csi" else ""), "selection")
            return
        add_part(sub, "controller board", c, 1, "cheapest board with the pins, buses and radio needed", inside=True)
        Rq = __import__("benchwright.picker", fromlist=["Req"]).Req
        if c["family"] == "sbc":                      # what a Linux board needs before it runs: its OS card
            LV.need(ctx, sub, "microSD card", "microsd card 32gb", [Rq("storage_gb", ">=", 16, "GB", "holds the "
                    "operating system", "Raspberry Pi docs: 16 GB or more")], why="the operating system card",
                    to_run=True)
            if cam is not None and "zero" in c["name"].lower():
                LV.need(ctx, sub, "camera cable", "raspberry pi zero camera cable",
                        [LV.words_req("has", ["camera cable"], "the Zero's 22-pin camera connector")],
                        why="the Zero's smaller camera connector needs its own cable")
        sub["numbers"]["controller"] = c["name"]
        ma = K.spec(c, "active_ma") or _load_ma(ctx, c, "active_ma", 120 if c["family"] != "sbc" else 400,
                                                 "an ESP32 board draws 80 to 240 mA with its radio on; a Pi Zero 2 W "
                                                 "about 350 mA (makers' datasheets)")
        sub["loads"].append({"name": c["name"], "rail_v": 5, "active_ma": ma,
                             "sleep_ua": K.spec(c, "sleep_ua") or _load_ma(ctx, c, "sleep_ua", *board_sleep_ua(c)),
                             "controller": True})
    sub["record"] = c
    logic = logic_v(c)
    sub["numbers"]["logic_v"] = logic
    if c.get("_back5"):                                # 5 V signals into 3.3 V pins: a level shifter between them
        i2c5 = any(q.get("drives5") and q["type"] == "i2c" for x in others for q in x["pins"])
        LV.need(ctx, sub, "level shifter", "i2c logic level converter bidirectional 3.3v 5v",
                [LV.words_req("has", ["bidirectional", "i2c safe"] if i2c5 else ["bidirectional"],
                              "two-way, so I2C lines and 5 V outputs pass both ways")],
                why="5 V parts drive lines back into 3.3 V pins (rules/electrical.json ERC-LOGIC-OVERVOLTAGE)",
                inside=True)
    if logic < 4.5:
        leds = [p for x in others for p in x["parts"] if p.get("family") == "led"]
        if leds:                                      # WS2812 data needs 0.7 x 5 V: a 3.3 V pin is not enough
            LV.need(ctx, sub, "level shifter", "74ahct125 level shifter 3v to 5v",
                    [LV.words_req("has", ["level shifter"], "lifts a 3.3 V signal to 5 V")],
                    why="lifts the LED data line from 3.3 V to 5 V (ERC-LOGIC-HIGH: WS2812 input high is 0.7 x VDD)",
                    inside=True, alt=["logic level shifter 3.3v to 5v"])
        for dev in need["logic5"]:
            sub["notes"].append(f"{dev} runs on 5 V and the controller's pins are 3.3 V: see the wiring sheet")
    d.check("SEL-CONTROLLER", True, f"{c['name']}: {sub['numbers']['pins_needed']} GPIO and {need['adc']} ADC needed",
            "selection")


# ------------------------------------------------------------------------------------------------ power
def makes_5v(p: dict) -> bool:
    """A converter's listing states 5 V out, or an adjustable range that takes in 5 V (it is set to 5 V)."""
    v, lo, hi = K.spec(p, "output_v"), K.spec(p, "output_v_min"), K.spec(p, "output_v_max")
    if isinstance(v, (int, float)) and abs(v - 5) <= 0.25:
        return True
    if isinstance(lo, (int, float)) and isinstance(hi, (int, float)):
        return lo <= 5 <= hi
    if v is None and lo is None:
        raise ValueError("not stated")                # the check needs it stated: the picker looks further
    return False


def out_text(p: dict) -> str:
    v, lo, hi = K.spec(p, "output_v"), K.spec(p, "output_v_min"), K.spec(p, "output_v_max")
    if isinstance(lo, (int, float)) and isinstance(hi, (int, float)):
        return f"{lo:g}-{hi:g} V adjustable, set to 5 V"
    return f"{v:g} V" if isinstance(v, (int, float)) else "output not stated"


def dc_out():
    """Every supply the power block buys gives DC: an AC-AC transformer's output would feed AC to the board."""
    Rq = __import__("benchwright.picker", fromlist=["Req"]).Req
    return Rq("has", "has_none", ["ac output"], "", "gives DC: an AC-AC adapter's output is AC", "the power block")


def size_power(ctx: Ctx, sub: dict) -> None:
    s, d = ctx.spec, ctx.design
    loads = [l for x in ctx.subs for l in x["loads"]]
    if not loads:
        sub["notes"].append("nothing draws power")
        return
    runtime_h = s.value("runtime_h")
    moves = any(x["block"] == "wheel_drive" for x in ctx.subs)        # a vehicle cannot trail a wall cable
    battery = s.has("battery") or bool(runtime_h) or s.has("handheld") or moves or s.has("solar")   # a panel charges a cell
    if moves and not runtime_h:
        runtime_h = ctx.assume("vehicle_runtime_h", 0.5, "h", "no run time asked: half an hour of driving between "
                                                              "charges")
    rails = sorted({round(l["rail_v"], 1) for l in loads})
    motor12 = any(l.get("motor") and l["rail_v"] > 6 for l in loads)
    peak_ma = {v: sum(l["active_ma"] for l in loads if round(l["rail_v"], 1) == v) for v in rails}
    peak_w = sum(v * a / 1000 for v, a in peak_ma.items())
    sub["numbers"].update({"rails_v": rails, "peak_ma_by_rail": peak_ma, "peak_w": round(peak_w, 3)})
    derate = LV.rules("electrical")["rules"][1]["derate"]
    ctrl = next((x.get("record") for x in ctx.subs if x["block"] == "controller"), None) or {}
    hid = re.search(r"\bmacro ?(?:pad|keyboard|keys?)\b|\bkeyboard\b|\bshortcut keys?\b|\bstream ?deck\b|"
                    r"\bhot ?keys?\b|\bhid\b", s.request.lower())
    if not battery and hid and sum(peak_ma.values()) <= 500 and not motor12:
        # a keyboard is powered by the computer it types into, through its USB cable
        sub["notes"].append("powered from the computer's USB port it types into")
        d.check("SEL-POWER", True, f"{peak_w:.2f} W from the computer's USB port (500 mA available)", "selection")
        return
    if not battery:
        if motor12:
            # what the 12 V supply's plug carries: the 12 V loads, plus the low rails through a buck (85 %)
            draw = sum(a / 1000 if v > 6 else v * a / 1000 / (12 * 0.85) for v, a in peak_ma.items())
            sub["numbers"]["supply_draw_a"] = round(draw, 3)
            jack_a = LV.component("connectors")["barrel-5.5x2.1"]["current_a"]
            barrel = draw <= jack_a
            Rq = __import__("benchwright.picker", fromlist=["Req"]).Req
            sup = LV.choose(ctx, sub, "wall supply", "12v 2a power supply adapter" if barrel else "12v 5a power supply",
                            lambda p: (
                abs(K.spec(p, "output_v") - 12) <= 0.6 and K.spec(p, "output_a") * 12 * derate >= peak_w,
                f"{K.spec(p, 'output_v'):g} V {K.spec(p, 'output_a'):g} A x {derate:g} against {peak_w:.1f} W"),
                "12 V supply for the motors", states=["output_v", "output_a"],
                reqs=[dc_out()] + ([] if barrel else [Rq("power_plug", "has_none", ["barrel-5.5x2.1",
                                                                                     "barrel-5.5x2.5"], "",
                                           f"wires to screw terminals: a barrel plug is rated below {draw:.1f} A",
                                           "ERC-CONNECTOR-CURRENT")]),
                alt=["12v 3a power adapter", "12v 5a power supply", "12v 10a power supply"])
            if sup:
                sup["family"] = "power_supply"
                add_part(sub, "wall supply", sup, 1, "12 V for the motors; the logic runs from a 5 V buck",
                         inside=False)
                if barrel:
                    LV.need(ctx, sub, "DC jack", "panel mount dc barrel jack 5.5x2.1mm",
                            [LV.words_req("power_plug", ["barrel-5.5x2.1"], "takes the supply's 5.5 x 2.1 mm plug")],
                            why="the supply plugs in here", inside=True)
                else:                                # past a barrel jack's rating the supply's wires screw in
                    LV.need(ctx, sub, "power terminal", "screw terminal block 2 pin 5.08mm", [
                        Rq("current_a", ">=", round(draw * 1.25, 2), "A", f"carries the {draw:.1f} A the supply "
                           "delivers, with margin, past a barrel jack's rating", "rules/electrical.json "
                           "ERC-CONNECTOR-CURRENT")],
                        why=f"the supply's wires screw in here: {draw:.1f} A is past a 5.5 x 2.1 mm jack's "
                            f"{jack_a:g} A", inside=True, alt=["pcb screw terminal block", "terminal block 2 position"])
                low = 1.25 * sum(a for v, a in peak_ma.items() if v <= 5.5)
                buck = LV.choose(ctx, sub, "5 V regulator", "buck converter 12v to 5v 3a", lambda p: (
                    "buck" in str(K.spec(p, "type")) and K.spec(p, "vin_max") >= 13 and K.spec(p, "iout_a") * 1000 >= low
                    and makes_5v(p),
                    f"{K.spec(p, 'type')} {K.spec(p, 'vin_min')}-{K.spec(p, 'vin_max')} V in, {K.spec(p, 'iout_a')} A, "
                    f"{out_text(p)} out"),
                    "5 V buck from 12 V", states=["vin_max", "iout_a"], inside=True,
                    alt=["lm2596 step down converter", "mini560 step down 5v"])
                if buck:
                    buck["family"] = "regulator"
                    add_part(sub, "5 V regulator", buck, 1, "5 V for the logic from the 12 V supply", inside=True)
            ok = sup is not None
        elif sum(l["active_ma"] for l in loads if not l.get("controller") and l["rail_v"] <= 6) > ctx.assume(
                "usb_board_ma", 500.0, "mA", "a development board's USB input passes about 500 mA through its fuse "
                                             "and diode; motors and LEDs past that take their own 5 V supply"):
            # servos, 5 V motors or LED strips draw more than a board's USB input passes: a 5 V supply with a barrel
            # plug feeds the rail directly, and the controller takes 5 V from the same rail
            need_a = sum(peak_ma.values()) / 1000
            jack_a = LV.component("connectors")["barrel-5.5x2.1"]["current_a"]
            barrel = need_a <= jack_a                 # within a barrel jack's rating: a plug-in adapter
            sup = LV.choose(ctx, sub, "wall supply", "5v 3a power supply adapter 5.5x2.1mm" if barrel else
                            "5v 10a power supply", lambda p: (
                abs(K.spec(p, "output_v") - 5) < 0.6 and K.spec(p, "output_a") * derate >= need_a,
                f"{K.spec(p, 'output_v'):g} V {K.spec(p, 'output_a'):g} A x {derate:g} against {need_a:.2f} A"),
                "5 V supply for the motors and logic", states=["output_v", "output_a"],
                reqs=[dc_out()] + ([LV.words_req("power_plug", ["barrel-5.5x2.1"], "its plug fits the 5.5 x 2.1 mm "
                                                 "jack")] if barrel else [__import__(
                    "benchwright.picker", fromlist=["Req"]).Req(
                    "power_plug", "has_none", ["barrel-5.5x2.1", "barrel-5.5x2.5"], "",
                    f"wires to screw terminals: a barrel plug is rated below {need_a:.1f} A", "ERC-CONNECTOR-CURRENT")]),
                alt=["5v 4a power adapter 5.5x2.1mm", "5v 6a power supply", "5v 10a power supply"])
            if sup:
                sup["family"] = "power_supply"
                add_part(sub, "wall supply", sup, 1, f"5 V at {need_a:.1f} A peak to the motor rail; the controller "
                                                     "takes 5 V from the same rail", inside=False)
                if barrel:
                    LV.need(ctx, sub, "DC jack", "panel mount dc barrel jack 5.5x2.1mm",
                            [LV.words_req("power_plug", ["barrel-5.5x2.1"], "takes the supply's 5.5 x 2.1 mm plug")],
                            why="the supply plugs in here", inside=True)
                else:                            # past a barrel jack's rating the supply's wires screw in
                    Rq = __import__("benchwright.picker", fromlist=["Req"]).Req
                    LV.need(ctx, sub, "power terminal", "screw terminal block 2 pin 5.08mm", [
                        Rq("current_a", ">=", round(need_a * 1.25, 2), "A", f"carries the {need_a:.1f} A peak with "
                           "margin, past a barrel jack's rating", "rules/electrical.json ERC-CONNECTOR-CURRENT")],
                        why=f"the supply's wires screw in here: {need_a:.1f} A is past a 5.5 x 2.1 mm jack's "
                            f"{jack_a:g} A", inside=True, alt=["pcb screw terminal block", "terminal block 2 position"])
            ok = sup is not None
        else:
            port = str(K.spec(ctrl, "usb") or "")
            need_a = sum(peak_ma.values()) / 1000

            def test(p):
                v, a = K.spec(p, "output_v"), K.spec(p, "output_a")
                return abs(v - 5) < 0.6 and a * derate >= need_a, (f"{v:g} V {a:g} A x {derate:g} against "
                                                                   f"{need_a:.2f} A")
            # a USB supply has a USB plug: the board's own port when its listing names it, else any USB
            want = [port] if port in ("usb-c", "micro-usb") else ["usb-c", "micro-usb", "usb-a", "mini-usb"]
            sup = LV.choose(ctx, sub, "USB supply", "5v usb power supply " + ("usb-c" if port == "usb-c" else
                                                                             "micro usb" if port else "adapter"),
                            test, "5 V USB supply", states=["output_v", "output_a"],
                            reqs=[dc_out(), LV.words_req("power_plug", want, f"its plug fits the board's {port} port"
                                                         if port in ("usb-c", "micro-usb") else
                                                         "a USB plug for the board's USB port")],
                            alt=["5v 2a power adapter", "5v 3a usb power supply"])
            if sup:
                sup["family"] = "power_supply"
                add_part(sub, "USB supply", sup, 1, "5 V for everything" + (f", into the controller's {port} port"
                                                                            if port else ""), inside=False)
            ok = sup is not None
        d.check("SEL-POWER", ok, f"wall supply for {peak_w:.1f} W peak" + ("" if ok else ": no listing proves one"),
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
    peak_a = sum(peak_ma.values()) / 1000
    need_mah = avg_ma * want_h * margin / 0.8

    def test(p):
        cap = K.spec(p, "capacity_mah")
        r = ctx.calc("power_motors.battery_runtime", {"capacity": f"{cap / 1000} A*h", "current": f"{avg_ma / 1000} A",
                                                       "usable_fraction": 0.8})
        h = (r or {}).get("runtime", 0)
        maxa = K.spec(p, "max_discharge_a")
        p["_rt"] = h
        okc = maxa is None or maxa * derate >= peak_a     # the same derating the rail-current check applies
        nom = K.spec(p, "nominal_v") or K.spec(p, "voltage_v")
        if nom is not None and not (3.0 <= nom <= 4.3):
            return False, f"{nom:g} V: not a single lithium cell"
        return h >= want_h * margin and okc, (f"{h:.1f} h against {want_h:g} h x {margin:g}"
                                              + (f"; {maxa:g} A max x {derate:g} against {peak_a:.2f} A peak"
                                                 if maxa else ""))
    size = next((c for c in (500, 1000, 1200, 2000, 2500, 3000, 3500, 5000, 6000, 10000) if c >= need_mah), need_mah)
    bat = LV.choose(ctx, sub, "battery", f"3.7v lipo battery {size:.0f}mah jst", test, "battery for the runtime",
                    states=["capacity_mah"], inside=True,
                    alt=[f"3.7v lithium polymer battery {size:.0f}mah", "18650 rechargeable battery 3.7v"])
    if not bat:
        d.check("SEL-POWER", False, f"no listing proves a battery of {need_mah:.0f} mAh or more", "selection")
        sub["numbers"]["runtime_h"] = None
        return
    bat["family"] = "battery"
    add_part(sub, "battery", bat, 1, f"lasts {bat['_rt']:.0f} h at {avg_ma:.2f} mA average", inside=True)
    sub["numbers"]["runtime_h"] = round(bat["_rt"], 1)
    if "18650" in bat["name"]:
        LV.need(ctx, sub, "battery holder", "18650 battery holder", [LV.words_req("product", ["holder"], "holds the "
                "cell")], why="holds the 18650 cell", inside=True)
    chem = str(K.spec(bat, "chemistry") or "lipo").lower()
    if chem.startswith("li") or "18650" in bat["name"]:
        ch = LV.choose(ctx, sub, "charger", "tp4056 lithium battery charger module usb-c protection", None,
                       "charges the cell over USB, with protection", inside=True,
                       reqs=[LV.words_req("has", ["protection"], "cuts the cell off before over-discharge "
                                                                 "(ERC-LITHIUM-PROTECTION)")],
                       alt=["tp4056 charging module with protection"])
        if ch:
            ch["family"] = "charger"
            add_part(sub, "charger", ch, 1, "charges the cell over USB, with protection", inside=True)
        if s.has("solar"):
            # the panel refills each day what the build uses in a day, on a short winter day's sun
            daily_wh = avg_ma / 1000 * 3.7 * 24
            sun_h = ctx.assume("solar_peak_sun_h", 2.5, "h", "a winter day gives 2-3 peak sun hours in most of the "
                                                             "US and Europe")
            eff = ctx.assume("solar_charge_eff", 0.6, "1", "a small panel into a linear charger: about 60 % of its "
                                                           "rated power reaches the cell (heat, angle, the charger's "
                                                           "voltage drop)")
            panel_w = daily_wh / (sun_h * eff)
            sub["numbers"].update({"daily_wh": round(daily_wh, 3), "solar_w_need": round(panel_w, 2)})
            pv = LV.choose(ctx, sub, "solar panel", "6v solar panel 2w", lambda p: (
                (K.spec(p, "power_w") or 0) >= panel_w and 5.0 <= (K.spec(p, "voltage_v") or 0) <= 7.0,
                f"{_f(K.spec(p, 'power_w'))} W at {_f(K.spec(p, 'voltage_v'))} V against {panel_w:.2f} W; the "
                "charger takes 4.5-8 V in"), "solar panel for a day's use", states=["power_w", "voltage_v"],
                alt=["6v solar panel 3w", "5v solar panel 1w"])
            if pv:
                pv["family"] = "power_supply"
                add_part(sub, "solar panel", pv, 1, f"refills the {daily_wh:.2f} Wh a day uses on {sun_h:g} sun "
                                                    "hours; its leads go to the charger's IN+ and IN- pads",
                         inside=False)
        if any(v >= 4.5 for v in rails):
            boosted = sum(a for v, a in peak_ma.items() if v <= 6)   # every rail the boost feeds, motors too
            boost = LV.choose(ctx, sub, "5 V boost", "5v boost converter module", lambda p: (
                "boost" in str(K.spec(p, "type")) and (K.spec(p, "iout_a") or 0) * 1000 * derate >= boosted
                and makes_5v(p), f"{K.spec(p, 'type')}, {K.spec(p, 'iout_a')} A x {derate:g} against "
                                 f"{boosted / 1000:.2f} A, {out_text(p)} out"), "5 V boost from the cell", inside=True,
                alt=["mt3608 boost converter", "step up 3.7v to 5v"])
            if boost:
                boost["family"] = "regulator"
                add_part(sub, "5 V boost", boost, 1, "5 V for the 5 V parts from the 3.7 V cell", inside=True)
    d.check("SEL-POWER", True, f"{bat['name']}: {bat['_rt']:.0f} h at {avg_ma:.2f} mA average "
                               f"(asked {want_h:g} h)", "selection")


def run(ctx: Ctx, items: list[dict]) -> list[dict]:
    """Size every sub-assembly; the controller and power go last."""
    subs = [new_sub(i) for i in items]
    ctx.subs = subs
    ammo = next((x for x in subs if x["block"] == "ammo"), None)
    for sub in sorted(subs, key=lambda x: x["block"] == "arm"):   # the arm carries the gripper: size it after
        b = sub["block"]
        if b in SIZERS:
            ctx.cur = sub
            ctx.design.current_sub = sub["name"]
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
            ctx.design.current_sub = sub["name"]
            size_launcher(ctx, sub, ammo)
    for sub in subs:
        if sub["block"] == "lift":
            ctx.cur = sub
            ctx.design.current_sub = sub["name"]
            from .lift import size_lift
            size_lift(ctx, sub)
    check_fpv_power(ctx, subs)
    for sub in subs:
        if sub["block"] == "controller":
            ctx.cur = sub
            ctx.design.current_sub = sub["name"]
            if ctx.lift is not None:
                sub["notes"].append("the lift's flight controller is the controller")
                continue
            size_controller(ctx, sub)
    for sub in subs:
        if sub["block"] == "power":
            ctx.cur = sub
            ctx.design.current_sub = sub["name"]
            if ctx.lift is not None:
                sub["notes"].append("the lift's flight battery powers everything; the flight controller makes 5 V")
                continue
            size_power(ctx, sub)
    ctx.design.current_sub = None
    if ctx.picker is not None:
        from . import needs
        needs.buy(ctx, subs)                  # what the parts need to be used (rules/needs.json)
        from . import compat
        compat.fit(ctx, compat.build_slots(ctx), record=True)
    ctx.subs = subs
    return subs
