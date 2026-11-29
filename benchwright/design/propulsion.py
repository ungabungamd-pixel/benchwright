"""Stages 2-4 for a multirotor: concept, propulsion sizing and power / control architecture.

Search: every compatible combination of propeller, motor, battery and ESC from the part source is screened with
the same physics engcalc uses (momentum theory, C_T / C_P propeller model, battery energy, C-rate). The winner and
the runners-up are then re-run through the cited engcalc calculators and must agree with the screen to 0.1 %;
those engcalc results are what the design carries forward.

Model (each step is an engcalc calculator):
    hover thrust per rotor   T_h = m g / n                                   multirotor_thrust_to_weight
    hover power              P = T_h^1.5 / sqrt(2 rho A) / FM, FM from C_T, C_P  rotor_hover_power
    max thrust               rpm limited by kv x loaded volts and by the motor's power rating
                             T = C_T rho n^2 D^4                             propeller_static_thrust
    flight time              battery energy x usable fraction / hover electrical power   battery_runtime_power
    battery current          C-rate at full throttle                         battery_c_rate
"""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass

from .catalog import LocalCatalog
from .ledger import Ledger
from .spec import DesignSpec
from .state import BomLine, Design

G = 9.80665
ESC_EFF = 0.95                 # typical BLDC ESC efficiency at hover (assumption, stated in the report)
LOADED_RPM_FRACTION = 0.85     # loaded rpm / (kv x volts): typical for a matched prop (assumption)
CELL_V_NOMINAL = {"lipo": 3.7, "liion": 3.6}
CELL_V_LOADED = {"lipo": 3.5, "liion": 3.3}
BAT_C_USE = 0.80             # full throttle may draw at most 80 % of the pack's C rating: a 20 % margin, because
                             # hobby packs' C ratings are optimistic and they sag and heat near them (assumption).
                             # The firmware holds this with a motor-output cap (MOT_SPIN_MAX), not a current limit
USABLE = {"lipo": 0.80, "liion": 0.85}     # usable fraction of rated capacity (assumption: land at ~3.5 V / cell)
AVIONICS_W = {"fc": 1.5, "rx": 0.5, "gps": 0.6, "analog": 2.5, "hd": 7.0}
PROP_GAP_FRAC = 0.12           # sizing: tip-to-tip clearance between neighbouring props, fraction of D
HARDWARE_ALLOWANCE_G = 25.0    # screws, standoffs, ties and heat-shrink before the frame is drawn (assumption)
CONVERTER_EFF = 0.85           # the 5 V source's efficiency: the avionics' watts cost this much more at the pack
CONN_USE = 0.95                # full throttle may draw at most 95 % of the battery connector's burst rating
SCREEN_TW_MARGIN = 1.02       # the screen keeps 2 % T/W in hand for the wires, screws and solder added after it
PROP_RPM_USE = 0.95            # and spin the prop to at most 95 % of its maker's rpm limit
PROP_OVERSPEED_MAX = 1.15      # uncapped, the motor may spin the prop at most 15 % past its limit: the firmware cap
                               # trims the rest, and a lost cap must not take the prop far past its rating
MOTOR_OUTPUT_MIN = 0.90       # full throttle must need no firmware cap below 90 % (ArduPilot's own MOT_SPIN_MAX default
                               # is 95 %): a motor that would overspeed its prop or overdraw its ratings and the pack
                               # without a deep cap is the wrong kv for the build, and a lost or mistyped parameter
                               # must not be what stands between it and a burnt motor or a burst prop
ENDURANCE_RESERVE = 1.10       # the hover estimate must beat the asked flight time by 10 %: figure of merit, pack
                               # ageing and the 5 V load are estimates, so a design that only just makes it doesn't
TW_REWARD_CAP = 1.5            # thrust-to-weight above 1.5 x the target earns nothing in the objective


def connector_peak_a(name: str) -> float:
    """Burst rating of a battery connector, from engcalc's connector table (the same table the board check uses)."""
    from engcalc.core import get_table
    for r in get_table("electrical_circuits.connector_current_ratings").rows:
        if r["part"].upper() == str(name).upper():
            return float(r["i_peak"])
    raise KeyError(f"no burst rating for connector {name}")


def rho_for(spec: DesignSpec, ledger: Ledger | None = None) -> float:
    if spec.altitude_m and ledger:
        r = ledger.calc("fluids.standard_atmosphere", {"altitude": f"{spec.altitude_m} m"})
        return r["density"]
    return 1.225


def diagonal_mm(prop_in: float, rotors: int) -> float:
    """Motor-to-motor diagonal so neighbouring props clear by PROP_GAP_FRAC x D."""
    d = prop_in * 25.4
    s = d * (1 + PROP_GAP_FRAC)                      # centre spacing of neighbours
    r = s / (2 * math.sin(math.pi / rotors))    # motors on a circle
    return 2 * r


def frame_mass_estimate_g(diag_mm: float, material: str) -> float:
    """First guess before the chassis exists (replaced by the printed parts' real mass in the verify stage)."""
    k = {"pa-cf": 0.62, "petg": 0.75, "asa": 0.70}.get(material, 0.7)
    return k * diag_mm


@dataclass
class Combo:
    prop: dict
    motor: dict
    battery: dict
    esc: dict
    fc: dict
    n: int
    extras_g: float
    extras_price: float
    avionics_w: float


def _esc_count(esc: dict, n: int) -> int:
    return n if esc.get("single") else math.ceil(n / 4)


def screen(spec: DesignSpec, c: Combo, rho: float, frame_g: float | None = None,
           rest_usd: float | None = None) -> dict:
    """Closed-form screen of one combination (same equations as the engcalc calculators).

    rest_usd: what the rest of the bill of materials (board, frame, wiring, hardware) cost on the last pass, so the
    budget check sees the whole build; None on the first pass, when only the allowance in extras_price is known."""
    n = c.n
    D = c.prop["diameter_in"] * 0.0254
    A = math.pi * D * D / 4
    chem = c.battery["chem"]
    v_nom = c.battery["cells"] * CELL_V_NOMINAL[chem]
    v_load = c.battery["cells"] * CELL_V_LOADED[chem]
    cap = c.battery["capacity_mah"] / 1000
    diag = diagonal_mm(c.prop["diameter_in"], n)
    fg = frame_g if frame_g is not None else frame_mass_estimate_g(diag, spec.frame_material)
    esc_n = _esc_count(c.esc, n)
    dry = (fg + n * (c.motor["mass_g"] + c.prop["mass_g"]) + esc_n * c.esc["mass_g"] + c.fc["mass_g"] + c.extras_g)
    wiring = 0.05 * dry
    auw = dry + wiring + c.battery["mass_g"] + spec.payload_g
    W = auw / 1000 * G
    th = W / n
    ct, cp = c.prop["ct"], c.prop["cp"]
    fm = ct ** 1.5 / (cp * math.sqrt(math.pi / 2))
    p_shaft_h = th ** 1.5 / math.sqrt(2 * rho * A) / fm
    p_elec_h = n * p_shaft_h / (c.motor["eff"] * ESC_EFF) + c.avionics_w / CONVERTER_EFF
    flight_min = v_nom * cap * USABLE[chem] / p_elec_h * 60
    n_kv = c.motor["kv"] * v_load * LOADED_RPM_FRACTION / 60
    # Full throttle is capped by the motor's power and current ratings and by what the pack can deliver (set as the
    # firmware's motor output limit or battery current limit when the prop could otherwise pull more), so neither
    # the motor nor the battery runs past its rating.
    i_bat_c = BAT_C_USE * c.battery["c_rating"] * cap
    i_bat_conn = CONN_USE * connector_peak_a(c.battery.get("connector", "XT60"))
    i_bat_max = min(i_bat_c, i_bat_conn)
    i_motor_bat = max(0.0, (i_bat_max - c.avionics_w / v_load) / n)
    p_shaft_motor = min(c.motor["max_power_w"] * c.motor["eff"],
                        c.motor["max_current_a"] * v_load * c.motor["eff"] * ESC_EFF)
    p_shaft_bat = i_motor_bat * v_load * c.motor["eff"] * ESC_EFF
    p_shaft_max = min(p_shaft_motor, p_shaft_bat)
    n_lim = (p_shaft_max / (cp * rho * D ** 5)) ** (1 / 3)
    n_prop = c.prop["rpm_limit"] * PROP_RPM_USE / 60
    n_max = min(n_kv, n_lim, n_prop)
    output_limit = min(1.0, n_max / n_kv)
    if output_limit >= 0.999:
        limited_by = ""
    elif n_prop <= n_lim:
        limited_by = "prop"
    elif p_shaft_bat < p_shaft_motor:
        limited_by = "connector" if i_bat_conn < i_bat_c else "battery"
    else:
        limited_by = "motor"
    t_max = ct * rho * n_max ** 2 * D ** 4
    p_max = cp * rho * n_max ** 3 * D ** 5
    i_motor = p_max / c.motor["eff"] / ESC_EFF / v_load
    i_total = n * i_motor + c.avionics_w / v_load
    c_needed = i_total / cap
    tw = n * t_max / W
    price = (n * (c.motor["price"] + c.prop["price"]) + esc_n * c.esc["price"] + c.fc["price"] + c.battery["price"]
             + c.extras_price)
    feas = []
    if tw < spec.tw_target * SCREEN_TW_MARGIN:
        feas.append(f"T/W {tw:.2f} < {spec.tw_target} (+{SCREEN_TW_MARGIN - 1:.0%} screening margin)")
    if flight_min < spec.flight_time_min * ENDURANCE_RESERVE:
        feas.append(f"flight {flight_min:.1f} min < {spec.flight_time_min} min + {ENDURANCE_RESERVE - 1:.0%} reserve")
    if c_needed > c.battery["c_rating"]:
        feas.append(f"needs {c_needed:.0f}C > {c.battery['c_rating']}C")
    if i_motor > c.esc["per_motor_a"]:
        feas.append(f"motor {i_motor:.1f} A > ESC {c.esc['per_motor_a']} A")
    if i_motor > c.motor["max_current_a"]:
        feas.append(f"motor {i_motor:.1f} A > motor rating {c.motor['max_current_a']} A")
    if n_kv * 60 > c.prop["rpm_limit"] * PROP_OVERSPEED_MAX:
        feas.append(f"prop overspeed {n_kv * 60:.0f} rpm > {PROP_OVERSPEED_MAX:g} x {c.prop['rpm_limit']} rpm limit")
    if output_limit < MOTOR_OUTPUT_MIN:
        feas.append(f"kv too high for this prop and pack: full throttle would need a {output_limit:.0%} motor output cap "
                    f"(limited by the {limited_by}); Benchwright needs at least {MOTOR_OUTPUT_MIN:.0%} uncapped")
    if spec.max_diagonal_mm and diag > spec.max_diagonal_mm:
        feas.append(f"diagonal {diag:.0f} mm > {spec.max_diagonal_mm:.0f} mm")
    whole = price + (rest_usd or 0.0)
    if spec.budget_usd and whole > spec.budget_usd:
        feas.append(f"parts ${whole:.0f} > budget ${spec.budget_usd:.0f}")
    return {"auw_g": auw, "frame_g_est": fg, "weight_n": W, "hover_thrust_n": th, "fm": fm, "rpm_max": n_max * 60,
            "t_max_n": t_max, "p_max_w": p_max, "i_motor_a": i_motor, "i_total_a": i_total, "c_needed": c_needed,
            "tw": tw, "hover_w": p_elec_h, "flight_min": flight_min, "price": price, "diag_mm": diag,
            "v_nom": v_nom, "v_load": v_load, "motor_output_limit": output_limit, "limited_by": limited_by,
            "build_price": whole, "rpm_kv": n_kv * 60, "rpm_limit": c.prop["rpm_limit"],
            "i_bat_limit_a": i_bat_max, "problems": feas}


def candidates(spec: DesignSpec, cat: LocalCatalog, extra: tuple = (0.0, 0.0, 0.0)) -> list[Combo]:
    """extra = (grams, dollars, watts) the screen must also carry: the claw's servo, its supply and sensors."""
    n = spec.rotors
    props = cat.parts("props")
    if spec.prop_class_in:
        props = [p for p in props if abs(p["frame_class_in"] - spec.prop_class_in) < 0.6] or props
    rx = cat.parts("receivers")[0]
    gps = cat.parts("gps")[0] if spec.gps else None
    cam = None
    if spec.fpv_camera != "none":
        cam = cat.get("cameras", "cam-hd-digital" if spec.fpv_camera == "hd" else "cam-fpv-analog")
    extras_g = rx["mass_g"] + (gps["mass_g"] if gps else 0) + (cam["mass_g"] if cam else 0) + HARDWARE_ALLOWANCE_G
    extras_price = rx["price"] + (gps["price"] if gps else 0) + (cam["price"] if cam else 0) + 12
    av = AVIONICS_W["fc"] + AVIONICS_W["rx"] + (AVIONICS_W["gps"] if gps else 0) + \
        (AVIONICS_W[spec.fpv_camera] if cam else 0)
    extras_g += extra[0]
    extras_price += extra[1]
    av += extra[2]
    out = []
    for prop, motor, bat, esc, fc in itertools.product(props, cat.parts("motors"), cat.parts("batteries"),
                                                       cat.parts("escs"), cat.parts("flight_controllers")):
        if prop["frame_class_in"] not in motor["frame_class_in"]:
            continue
        if spec.cells and bat["cells"] != spec.cells:
            continue
        if bat["cells"] not in motor["cells"] or bat["cells"] > esc["cells_max"] or bat["cells"] > fc["cells_max"]:
            continue
        if n != 4 and not esc.get("single"):
            continue
        if n == 4 and esc.get("single"):
            continue
        small = prop["diameter_in"] <= 3.5
        if esc.get("mount_mm") and (esc["mount_mm"] == 20.0) != small:
            continue
        if (fc["mount_mm"] == 20.0) != small and not (esc.get("single") and fc["mount_mm"] == 30.5):
            continue
        if spec.gps and fc["mcu"] != "STM32H743":
            continue
        if not spec.gps and fc["mcu"] == "STM32H743":
            continue
        out.append(Combo(prop, motor, bat, esc, fc, n, extras_g, extras_price, av))
    return out


def shortfall(spec: DesignSpec, c: Combo, r: dict) -> float:
    """How far a combination misses its targets, as a sum of fractions (0 = meets all). Ranks compromises."""
    f = max(0.0, 1 - r["flight_min"] / (spec.flight_time_min * ENDURANCE_RESERVE)) + max(0.0, 1 - r["tw"] / spec.tw_target)
    f += max(0.0, r["c_needed"] / c.battery["c_rating"] - 1) + max(0.0, r["i_motor_a"] / c.esc["per_motor_a"] - 1)
    f += max(0.0, r["i_motor_a"] / c.motor["max_current_a"] - 1)
    f += 2 * max(0.0, MOTOR_OUTPUT_MIN - r["motor_output_limit"])     # a mismatched kv is a safety miss
    f += max(0.0, r["rpm_kv"] / (c.prop["rpm_limit"] * PROP_OVERSPEED_MAX) - 1)
    if spec.max_diagonal_mm:
        f += max(0.0, r["diag_mm"] / spec.max_diagonal_mm - 1)
    if spec.budget_usd:
        f += max(0.0, r["build_price"] / spec.budget_usd - 1)
    return f


def objective(r: dict, weights: dict, tw_target: float = 2.0) -> float:
    """Lower is better. Cost in USD, mass in 100 g, a small reward for flight-time and T/W margin. Thrust past
    TW_REWARD_CAP x the target earns nothing: it only adds current, heat and a twitchy tune."""
    return (weights.get("cost", 1.0) * r["price"] + weights.get("mass", 0.5) * r["auw_g"] / 10
            - weights.get("perf", 1.0) * 4 * (min(r["flight_min"], 60) + 3 * min(r["tw"], TW_REWARD_CAP * tw_target)))


def size(design: Design, cat: LocalCatalog, ledger: Ledger, weights: dict | None = None,
         frame_g: float | None = None, rest_usd: float | None = None) -> list[dict]:
    """Choose propulsion and power parts. Returns the ranked feasible screen (top 5) for the report."""
    spec = design.spec
    weights = weights or {"cost": 1.0, "mass": 0.5, "perf": 1.0}
    rho = rho_for(spec, ledger)
    ranked = []
    combos = candidates(spec, cat, tuple(design.numbers.get("gripper_extra", (0.0, 0.0, 0.0))))
    infeasible = {}
    for c in combos:
        r = screen(spec, c, rho, frame_g, rest_usd)
        if r["problems"]:
            for p in r["problems"]:
                infeasible[p.split(" ")[0]] = infeasible.get(p.split(" ")[0], 0) + 1
            continue
        ranked.append((objective(r, weights, spec.tw_target), c, r))
    ranked.sort(key=lambda x: x[0])
    ledger.emit("screen", combos=len(combos), feasible=len(ranked), rejected_by=infeasible)
    design.numbers.pop("over_budget", None)
    if not ranked and spec.budget_usd:
        # Only the budget can't be met: build the cheapest combination that meets every other target and say by
        # how much it is over, instead of a compromise that misses something else.
        money = [(r["build_price"], objective(r, weights, spec.tw_target), c, r) for c in combos
                 for r in [screen(spec, c, rho, frame_g, rest_usd)]
                 if r["problems"] and all(p.startswith("parts $") for p in r["problems"])]
        if money:
            money.sort(key=lambda x: (x[0], x[1]))
            price, obj, c, r = money[0]
            ranked = [(obj, c, r)]
            design.numbers["over_budget"] = {"budget_usd": spec.budget_usd, "screened_usd": round(price, 2)}
            design.history.append({"stage": "propulsion", "note": f"no combination meets every target under the "
                                   f"${spec.budget_usd:.0f} budget; built the cheapest that meets every other target "
                                   f"(${price:.0f} screened)"})
            ledger.emit("note", msg=f"nothing meets every requirement under ${spec.budget_usd:.0f}: building the "
                                    f"cheapest design that meets the rest (${price:.0f} screened) and showing the gap")
    if not ranked:
        # Nothing meets every target: take the best compromise and say what it misses.
        allr = [(shortfall(spec, c, screen(spec, c, rho, frame_g, rest_usd)),
                 objective(screen(spec, c, rho, frame_g, rest_usd), weights, spec.tw_target),
                 c) for c in combos]
        if not allr:
            raise ValueError("no compatible parts in the catalog for this request")
        allr.sort(key=lambda x: (x[0], x[1]))
        c = allr[0][2]
        ranked = [(allr[0][1], c, screen(spec, c, rho, frame_g, rest_usd))]
        design.history.append({"stage": "propulsion", "note": "no combination meets every target; best "
                                                              "compromise: " + "; ".join(ranked[0][2]["problems"])})
    _, best, r = ranked[0]
    design.parts.update(prop=best.prop, motor=best.motor, battery=best.battery, esc=best.esc, fc=best.fc)
    design.numbers.update({k: round(v, 4) if isinstance(v, float) else v for k, v in r.items() if k != "problems"})
    design.numbers["rest_usd_screened"] = rest_usd
    design.numbers["rho"] = rho
    verify_with_engcalc(design, best, r, ledger, rho)
    return [{"prop": c.prop["name"], "motor": c.motor["name"], "battery": c.battery["name"], "esc": c.esc["name"],
             "auw_g": round(rr["auw_g"]), "tw": round(rr["tw"], 2), "flight_min": round(rr["flight_min"], 1),
             "price": round(rr["price"])} for _, c, rr in ranked[:5]]


def rerate(design: Design, cat: LocalCatalog, ledger: Ledger, frame_g: float, rest_usd: float | None = None) -> bool:
    """Keep the chosen parts and refresh their numbers at the real frame mass. Used when the bill of materials comes
    out lighter than the parts were sized for: the parts met every target at the heavier weight, so they still do,
    and picking again would only swap between two part sets. Returns False if the parts no longer pass."""
    spec = design.spec
    ids = tuple(design.parts[k]["id"] for k in ("prop", "motor", "battery", "esc", "fc"))
    combos = candidates(spec, cat, tuple(design.numbers.get("gripper_extra", (0.0, 0.0, 0.0))))
    c = next((c for c in combos if (c.prop["id"], c.motor["id"], c.battery["id"], c.esc["id"], c.fc["id"]) == ids),
             None)
    if c is None:
        return False
    rho = design.numbers.get("rho") or rho_for(spec, ledger)
    r = screen(spec, c, rho, frame_g, rest_usd)
    if r["problems"]:
        return False
    design.numbers.update({k: round(v, 4) if isinstance(v, float) else v for k, v in r.items() if k != "problems"})
    verify_with_engcalc(design, c, r, ledger, rho)
    return True


def verify_with_engcalc(design: Design, c: Combo, r: dict, ledger: Ledger, rho: float) -> None:
    """Re-run the chosen combination through the cited calculators; they must agree with the screen."""
    n, D_in = c.n, c.prop["diameter_in"]
    p = ledger.calc("power_motors.propeller_static_thrust",
                    {"rpm": f"{r['rpm_max']:.6f} rpm", "diameter": f"{D_in} in", "ct": c.prop["ct"],
                     "cp": c.prop["cp"], "air_density": f"{rho} kg/m^3"})
    tw = ledger.calc("power_motors.multirotor_thrust_to_weight",
                     {"mass": f"{r['auw_g']:.6f} g", "rotors": n, "max_thrust_per_rotor": f"{p['thrust']:.8f} N",
                      "target_ratio": design.spec.tw_target})
    hov = ledger.calc("power_motors.rotor_hover_power",
                      {"thrust": f"{tw['hover_thrust_per_rotor']:.8f} N", "rotor_diameter": f"{D_in} in",
                       "rotors": n, "figure_of_merit": round(p["figure_of_merit"], 10),
                       "air_density": f"{rho} kg/m^3"})
    p_elec = hov["total_shaft_power"] / (c.motor["eff"] * ESC_EFF) + c.avionics_w / CONVERTER_EFF
    rt = ledger.calc("power_motors.battery_runtime_power",
                     {"voltage": f"{r['v_nom']} V", "capacity": f"{c.battery['capacity_mah']} mAh",
                      "load_power": f"{p_elec:.8f} W", "usable_fraction": USABLE[c.battery["chem"]]})
    i_total = n * p["power"] / c.motor["eff"] / ESC_EFF / r["v_load"] + c.avionics_w / r["v_load"]
    design.numbers.update(rpm_kv=round(r["rpm_kv"], 1), rpm_limit=r["rpm_limit"],
                          i_bat_limit_a=round(r["i_bat_limit_a"], 2), avionics_w=round(c.avionics_w, 3),
                          hover_avionics_w=round(c.avionics_w / CONVERTER_EFF, 3))
    cr = ledger.calc("power_motors.battery_c_rate",
                     {"capacity": f"{c.battery['capacity_mah']} mAh", "current": f"{i_total:.8f} A"})
    runtime_min = _runtime_minutes(rt)
    pairs = {"t_max_n": p["thrust"], "tw": tw["thrust_to_weight"], "hover_w": p_elec, "flight_min": runtime_min,
             "c_needed": cr["c_rate"]}
    for k, v in pairs.items():
        if abs(v - r[k]) > 1e-3 * max(abs(r[k]), 1e-9):
            raise AssertionError(f"screen and engcalc disagree on {k}: {r[k]} vs {v}")
    design.numbers.update({k: round(v, 4) for k, v in pairs.items()})
    design.numbers["hover_throttle_fraction"] = round(tw["hover_thrust_fraction"], 4)
    design.numbers["disk_loading_n_m2"] = round(hov["disk_loading"], 2)
    design.numbers["fm"] = round(p["figure_of_merit"], 4)
    ok_tw = tw["thrust_to_weight"] >= design.spec.tw_target
    design.check("PROP-TW", ok_tw, f"thrust-to-weight {tw['thrust_to_weight']:.2f} (target "
                                   f"{design.spec.tw_target:g})", "propulsion", value=tw["thrust_to_weight"],
                 limit=design.spec.tw_target)
    need_min = design.spec.flight_time_min * ENDURANCE_RESERVE
    design.check("PROP-ENDURANCE", runtime_min >= need_min - 1e-9,
                 f"hover flight time {runtime_min:.1f} min with motors, ESCs and the {c.avionics_w / CONVERTER_EFF:.1f} W "
                 f"5 V load (target {design.spec.flight_time_min:g} min + {ENDURANCE_RESERVE - 1:.0%} reserve = "
                 f"{need_min:.1f} min)", "propulsion", value=runtime_min, limit=need_min)
    lim = c.prop["rpm_limit"]
    design.check("PROP-RPM", r["rpm_max"] <= lim * 1.0001,
                 f"full-throttle {r['rpm_max']:.0f} rpm against the {c.prop.get('family', 'prop')} limit "
                 f"{lim:,} rpm ({c.prop.get('rpm_rule', 'maker')})"
                 + (f"; uncapped the motor would reach {r['rpm_kv']:.0f} rpm, so the firmware caps motor output at "
                    f"{r['motor_output_limit'] * 100:.0f} %" if r["motor_output_limit"] < 0.999 else ""),
                 "propulsion", value=round(r["rpm_max"]), limit=lim)
    ol = r["motor_output_limit"]
    design.check("PROP-MATCH", ol >= MOTOR_OUTPUT_MIN - 1e-9,
                 f"full throttle needs {'no' if ol >= 0.995 else f'a {ol:.0%}'} motor output cap"
                 + (f" (limited by the {r['limited_by']})" if ol < 0.995 else "")
                 + f"; Benchwright needs at least {MOTOR_OUTPUT_MIN:.0%} uncapped, so a lost or mistyped MOT_SPIN_MAX "
                   "can't overspeed the prop or overdraw the motors and pack",
                 "propulsion", value=round(ol, 3), limit=MOTOR_OUTPUT_MIN)
    c_lim = BAT_C_USE * c.battery["c_rating"]
    capped = r["motor_output_limit"] < 0.999 and r.get("limited_by") in ("battery", "connector")
    design.check("BAT-CRATE", cr["c_rate"] <= c_lim * 1.0001,
                 f"full-throttle draw {i_total:.1f} A = {cr['c_rate']:.1f}C, {cr['c_rate'] / c.battery['c_rating']:.0%}"
                 f" of a {c.battery['c_rating']}C pack (limit {BAT_C_USE:.0%})"
                 + (f"; held there by capping motor output at {r['motor_output_limit'] * 100:.0f} % (MOT_SPIN_MAX), an "
                    "estimate from the motor model, not a measured current limit" if capped else ""),
                 "power", value=cr["c_rate"], limit=round(c_lim, 2))
    i_motor = p["power"] / c.motor["eff"] / ESC_EFF / r["v_load"]
    design.check("MOTOR-CURRENT", i_motor <= c.motor["max_current_a"] * 1.001,
                 f"{i_motor:.1f} A per motor at full throttle, motor rated {c.motor['max_current_a']} A"
                 + (f" (firmware motor output limit {r['motor_output_limit'] * 100:.0f} %)"
                    if r["motor_output_limit"] < 0.999 else ""), "power", value=i_motor,
                 limit=c.motor["max_current_a"])
    design.check("ESC-CURRENT", i_motor <= c.esc["per_motor_a"],
                 f"{i_motor:.1f} A per motor at full throttle, ESC rated {c.esc['per_motor_a']} A",
                 "power", value=i_motor, limit=c.esc["per_motor_a"])


def _runtime_minutes(rt: dict) -> float:
    for k in ("runtime", "runtime_h", "time"):
        if k in rt:
            return rt[k] * 60
    raise KeyError(f"battery_runtime_power outputs: {list(rt)}")


def control_architecture(design: Design, cat: LocalCatalog) -> dict:
    """Stage 4b: how the actuators are controlled, as a signal graph the board and harness stages read."""
    spec = design.spec
    n = spec.rotors
    esc = design.parts["esc"]
    fc = design.parts["fc"]
    links = [{"from": "battery", "to": "pdb", "kind": "power", "net": "VBAT"}]
    esc_n = _esc_count(esc, n)
    for i in range(esc_n):
        links.append({"from": "pdb", "to": f"esc{i + 1}", "kind": "power", "net": "VBAT"})
    for m in range(n):
        e = f"esc{m + 1}" if esc.get("single") else "esc1"
        links.append({"from": "fc", "to": e, "kind": "signal", "protocol": "DShot600", "motor": m + 1})
        links.append({"from": e, "to": f"motor{m + 1}", "kind": "phase", "wires": 3})
    links.append({"from": "pdb", "to": "fc", "kind": "power", "net": "5V", "note": "5 V BEC on the PDB"})
    links.append({"from": "pdb", "to": "fc", "kind": "signal", "protocol": "analog", "net": "VBAT_SENSE"})
    uart = 1
    peripherals = [("rx", "CRSF (ExpressLRS)")]
    if spec.gps:
        peripherals.append(("gps", "UBX + I2C compass"))
    if spec.fpv_camera == "hd":
        peripherals.append(("vtx", "MSP DisplayPort"))
    for dev, proto in peripherals:
        links.append({"from": "fc", "to": dev, "kind": "signal", "protocol": proto, "uart": f"UART{uart}"})
        uart += 1
    if spec.fpv_camera == "analog":
        links.append({"from": "camera", "to": "fc", "kind": "video", "protocol": "analog CVBS (OSD on FC)"})
    if uart - 1 > fc["uarts"]:
        design.check("FC-UARTS", False, f"needs {uart - 1} UARTs, {fc['name']} has {fc['uarts']}", "power")
    else:
        design.check("FC-UARTS", True, f"{uart - 1} of {fc['uarts']} UARTs used", "power")
    firmware = "ArduPilot (or INAV)" if spec.gps else "Betaflight"
    arch = {"links": links, "firmware": firmware, "esc_count": esc_n, "motor_protocol": "DShot600"}
    design.numbers["firmware"] = firmware
    return arch


def add_bom(design: Design, cat: LocalCatalog) -> None:
    spec, P = design.spec, design.parts
    n = spec.rotors
    esc_n = _esc_count(P["esc"], n)
    design.bom = [b for b in design.bom if b.kind not in ("buy",)]
    add = design.bom.append
    add(BomLine("motor", P["motor"]["name"], n, P["motor"]["price"], P["motor"]["mass_g"], P["motor"]["source"]))
    add(BomLine("prop", P["prop"]["name"] + " (2 CW + 2 CCW per 4)", n, P["prop"]["price"], P["prop"]["mass_g"],
                P["prop"]["source"]))
    add(BomLine("esc", P["esc"]["name"], esc_n, P["esc"]["price"], P["esc"]["mass_g"], P["esc"]["source"]))
    add(BomLine("fc", P["fc"]["name"], 1, P["fc"]["price"], P["fc"]["mass_g"], P["fc"]["source"]))
    add(BomLine("battery", P["battery"]["name"], 1, P["battery"]["price"], P["battery"]["mass_g"],
                P["battery"]["source"]))
    rx = cat.parts("receivers")[0]
    add(BomLine("rx", rx["name"], 1, rx["price"], rx["mass_g"], rx["source"]))
    if spec.gps:
        g = cat.parts("gps")[0]
        add(BomLine("gps", g["name"], 1, g["price"], g["mass_g"], g["source"]))
    if spec.fpv_camera != "none":
        cam = cat.get("cameras", "cam-hd-digital" if spec.fpv_camera == "hd" else "cam-fpv-analog")
        add(BomLine("camera", cam["name"], 1, cam["price"], cam["mass_g"], cam["source"]))
    if spec.payload_g:
        add(BomLine("payload", f"payload: {spec.payload_desc}" + (f" picked up by the claw (up to {spec.payload_g:g} g, "
                    "not bought)" if spec.gripper else ""), 1, 0.0, spec.payload_g, "yours"))
