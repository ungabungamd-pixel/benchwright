"""The electrical rule check: rules/electrical.json applied to the bought parts, the pin plan and the power budget,
the way a schematic tool checks a schematic before layout.

Every finding names its rule, the sub-assembly and the part, the values it compared and where each came from (the
part's listing, a standard in rules/components.json, or a stated default listed with the assumptions). A value no
listing states is a warning naming the part, never a pass. Each finding is also a design check (ERC-...), so a failing
rule fails the design's verification.
"""
from __future__ import annotations

import re

from . import live as LV
from . import stock as K


def _rule(rid: str) -> dict:
    return next(r for r in LV.rules("electrical")["rules"] if r["id"] == rid)


def _lines(subs: list[dict]):
    for s in subs:
        for p in s["parts"]:
            yield s, p


def _line_for(subs, name: str):
    return next(((s, p) for s, p in _lines(subs) if p.get("name") == name), (None, None))


def _spec(line, key):
    return K.spec((line or {}).get("record") or {}, key) if line else None


def check(ctx, subs: list[dict], pp: dict) -> list[dict]:
    out: list[dict] = []

    def add(rid, ok, sub, detail, severity="error", part=None):
        out.append({"id": rid, "what": _rule(rid)["what"], "ok": bool(ok), "severity": "info" if ok else severity,
                    "sub": sub, "part": part, "detail": detail})

    roles = {p["role"] for _, p in _lines(subs)}
    ctrl_sub = next((s for s in subs if s["block"] == "controller"), None)
    logic = (pp or {}).get("logic_v") or 3.3

    # ERC-SUPPLY-RANGE: each load on a rail its part accepts
    for s in subs:
        for ld in s["loads"]:
            sub_, line = _line_for(subs, ld["name"])
            if line is None or line.get("family") in ("input",):
                continue
            from .io import io_of
            if line.get("record") and io_of(line["record"])["source"].get("supply") == "not needed (passive)":
                continue                               # a reed contact: its stated voltage is its contact rating
            v = ld["rail_v"]
            drv = next((p for p in s["parts"] if p["role"] == "motor driver"), None)
            if line.get("family") in ("motor_stepper", "motor_dc_gear", "linear_actuator") and drv is not None:
                line = drv                             # a motor behind a driver: the rail feeds the driver
            lo, hi = _spec(line, "supply_v_min"), _spec(line, "supply_v_max")
            if isinstance(lo, (int, float)) and isinstance(hi, (int, float)) and hi >= lo:
                add("ERC-SUPPLY-RANGE", lo - 0.05 <= v <= hi + 0.05, s["name"],
                    f"{line['name'][:60]}: on the {v:g} V rail; its listing states {lo:g}-{hi:g} V", part=line["name"])
            elif isinstance(_spec(line, "voltage_v"), (int, float)) and line.get("family") == "motor_driver":
                nv = _spec(line, "voltage_v")              # one voltage on a driver is its highest motor supply,
                if nv <= 5.5:                              # or, at a logic level, its logic supply
                    add("ERC-SUPPLY-RANGE", False, s["name"], f"{line['name'][:60]}: its listing states only "
                        f"{nv:g} V, its logic level; the motor supply is not stated: check its page takes {v:g} V",
                        severity="warn", part=line["name"])
                else:
                    add("ERC-SUPPLY-RANGE", v <= nv + 0.05, s["name"],
                        f"{line['name'][:60]}: on the {v:g} V rail; its listing states motor supply up to {nv:g} V",
                        part=line["name"])
            elif isinstance(_spec(line, "voltage_v"), (int, float)) and line.get("family") in ("controller", "sbc") \
                    and _spec(line, "voltage_v") <= 3.6 and _spec(line, "usb") and v <= 5.25:
                # a development board's one low voltage is its logic level: it takes 5 V at its USB and 5V/VIN pins
                add("ERC-SUPPLY-RANGE", True, s["name"], f"{line['name'][:60]}: {_spec(line, 'voltage_v'):g} V is its "
                    f"logic level; the board takes {v:g} V at its USB port and 5V/VIN pin", part=line["name"])
            elif isinstance(_spec(line, "voltage_v"), (int, float)):
                nv = _spec(line, "voltage_v")
                add("ERC-SUPPLY-RANGE", abs(nv - v) <= 0.1 * nv + 0.05, s["name"],
                    f"{line['name'][:60]}: on the {v:g} V rail; its listing states {nv:g} V", part=line["name"])
            else:
                add("ERC-SUPPLY-RANGE", False, s["name"], f"{line['name'][:60]}: its listing states no supply voltage; "
                    f"it is wired to the {v:g} V rail: check its page", severity="warn", part=line["name"])

    # ERC-RAIL-CURRENT: what each rail draws against its source's rating, derated
    power = next((s for s in subs if s["block"] == "power"), None)
    derate = _rule("ERC-RAIL-CURRENT")["derate"]
    if power is not None and power["numbers"].get("peak_ma_by_rail"):
        peak = {float(k): v for k, v in power["numbers"]["peak_ma_by_rail"].items()}
        src = {p["role"]: p for p in power["parts"]}
        sup = src.get("USB supply") or src.get("wall supply")
        buck = src.get("5 V regulator") or src.get("5 V boost")
        if sup is not None:
            a = _spec(sup, "output_a")
            v = _spec(sup, "output_v") or 5
            draw = sum(ma for r, ma in peak.items() if (r > 6) == (v > 6) or buck is None) / 1000
            if buck is not None and v > 6:
                draw += sum(ma * r / v / 0.85 for r, ma in peak.items() if r <= 6) / 1000
            power["numbers"]["supply_draw_a"] = round(draw, 3)      # what flows through the supply's plug
            if isinstance(a, (int, float)):
                add("ERC-RAIL-CURRENT", draw <= a * derate, power["name"],
                    f"{sup['name'][:50]}: {draw:.2f} A peak against {a:g} A x {derate:g}", part=sup["name"])
            else:
                add("ERC-RAIL-CURRENT", False, power["name"], f"{sup['name'][:50]}: output current not stated",
                    severity="warn", part=sup["name"])
        if buck is not None:
            a = _spec(buck, "iout_a")
            draw = sum(ma for r, ma in peak.items() if r <= 6) / 1000
            if isinstance(a, (int, float)):
                add("ERC-RAIL-CURRENT", draw <= a * derate, power["name"],
                    f"{buck['name'][:50]}: {draw:.2f} A on the low rails against {a:g} A x {derate:g}", part=buck["name"])
            else:
                add("ERC-RAIL-CURRENT", False, power["name"], f"{buck['name'][:50]}: output current not stated",
                    severity="warn", part=buck["name"])
        bat = src.get("battery")
        if bat is not None:
            a = _spec(bat, "max_discharge_a")
            draw = sum(peak.values()) / 1000
            if isinstance(a, (int, float)):
                add("ERC-RAIL-CURRENT", draw <= a * derate, power["name"],
                    f"{bat['name'][:50]}: {draw:.2f} A peak against {a:g} A x {derate:g}", part=bat["name"])
            else:
                add("ERC-RAIL-CURRENT", False, power["name"], f"{bat['name'][:50]}: maximum discharge current not "
                    f"stated; the build draws {draw:.2f} A at its peak", severity="warn", part=bat["name"])

    # ERC-LOGIC-HIGH and ERC-LOGIC-OVERVOLTAGE: signal levels between the controller and each part
    if ctrl_sub is not None and ctrl_sub.get("record"):
        shifter = "level shifter" in roles
        for s in subs:
            for pin in s["pins"]:
                if pin["type"] in ("csi",):
                    continue
                if pin.get("drives5") and logic < 4.5:
                    add("ERC-LOGIC-OVERVOLTAGE", shifter, s["name"],
                        f"{pin['device'][:60]} drives 5 V into {logic:g} V pins" + ("; a level shifter is between them"
                                                                                   if shifter else "; no level shifter"),
                        part=pin["device"])
                if (pin.get("logic_v") or 3.3) >= 4.5 and logic < 4.5 and pin["type"] in ("gpio", "pwm"):
                    vih = _rule("ERC-LOGIC-HIGH")["vih_fraction"] * pin["logic_v"]
                    led = bool(re.search(r"ws28|neopixel|sk68|led", pin["device"], re.I))
                    if led:
                        add("ERC-LOGIC-HIGH", shifter, s["name"],
                            f"{pin['device'][:60]} reads high above {vih:.2f} V; a {logic:g} V pin gives {logic:g} V"
                            + ("; a level shifter lifts it" if shifter else "; no level shifter"), part=pin["device"])
                    else:
                        add("ERC-LOGIC-HIGH", False, s["name"],
                            f"{pin['device'][:60]} runs on 5 V and the pin gives {logic:g} V: check its input-high "
                            "threshold (TTL inputs read 2.0 V as high; CMOS needs 0.7 x VDD)", severity="warn",
                            part=pin["device"])

    # ERC-INDUCTIVE-SWITCH: every motor load has a driver or switch stage
    for s in subs:
        for ld in s["loads"]:
            if not ld.get("motor"):
                continue
            _, line = _line_for(subs, ld["name"])
            fam = (line or {}).get("family", "")
            own = fam == "servo" or "uln2003" in (" ".join(s.get("notes", [])) + ld["name"]).lower() or \
                s["block"] == "lift"
            stage = any(p["role"] in ("motor driver", "MOSFET switch", "speed controller") for p in s["parts"])
            add("ERC-INDUCTIVE-SWITCH", own or stage, s["name"],
                f"{ld['name'][:60]}: " + ("its own driver electronics" if own else "a driver or switch stage in this "
                                          "sub-assembly" if stage else "no driver or MOSFET switch: a pin cannot "
                                          "drive it"), part=ld["name"])

    # ERC-DRIVER-CURRENT: a motor driver carries its motor's current
    for s in subs:
        drv = next((p for p in s["parts"] if p["role"] == "motor driver"), None)
        mot = next((p for p in s["parts"] if p.get("family") in ("motor_stepper", "motor_dc_gear", "linear_actuator")),
                   None)
        if drv is None or mot is None or not drv.get("record"):
            continue
        a = _spec(drv, "current_a_cont")
        if mot["family"] == "motor_stepper":
            need = (_spec(mot, "rated_current_a") or 1.0) * LV.actuator("stepper")["driver_current_fraction"]
        elif mot["family"] == "motor_dc_gear":
            need = (_spec(mot, "stall_current_a") or 1.0) * LV.actuator("dc_gear")["driver_stall_fraction"]
        else:
            need = _spec(mot, "current_a") or 3.0
        if isinstance(a, (int, float)):
            add("ERC-DRIVER-CURRENT", a >= need, s["name"], f"{drv['name'][:50]}: {a:g} A against {need:.2f} A for "
                f"{mot['name'][:40]}", part=drv["name"])
        else:
            add("ERC-DRIVER-CURRENT", False, s["name"], f"{drv['name'][:50]}: current not stated", severity="warn",
                part=drv["name"])

    # ERC-PIN-BUDGET: every signal got a pin
    for r in (pp or {}).get("pins", []):
        if str(r.get("pin", "")).startswith("NO "):
            add("ERC-PIN-BUDGET", False, ctrl_sub["name"] if ctrl_sub else "controller",
                f"{r['device'][:60]} {r['signal']}: {r['pin'].lower()}", part=r["device"])
    if pp and pp.get("pins") and not any(not x["ok"] for x in out if x["id"] == "ERC-PIN-BUDGET"):
        add("ERC-PIN-BUDGET", True, ctrl_sub["name"] if ctrl_sub else "controller",
            f"{len(pp['pins'])} signals, each on its own pin of the {pp.get('board', 'controller')[:40]}")

    # ERC-I2C-ADDRESS: no two parts on the bus at one address
    devs = []
    for s in subs:
        for pin in s["pins"]:
            if pin["type"] == "i2c":
                _, line = _line_for(subs, pin["device"])
                a = (((line or {}).get("record") or {}).get("specs") or {}).get("i2c_addr")
                devs.append((s["name"], pin["device"], sorted(a) if isinstance(a, list) else [a] if a else []))
    for i, (sn, dn, a) in enumerate(devs):
        if not a:
            add("ERC-I2C-ADDRESS", False, sn, f"{dn[:60]}: I2C address not stated", severity="warn", part=dn)
            continue
        clash = [d2 for _, d2, b in devs[i + 1:] if b and set(a) & set(b)]
        for d2 in clash:
            b = next(x[2] for x in devs if x[1] == d2)
            free = (len(a) > 1 or len(b) > 1) and len(set(a) | set(b)) > 1
            add("ERC-I2C-ADDRESS", False, sn, f"{dn[:40]} ({', '.join(hex(int(x)) for x in a)}) and {d2[:40]} "
                f"({', '.join(hex(int(x)) for x in b)}) share an address" + ("; set one to its other address" if free
                                                                               else ""),
                severity="warn" if free else "error", part=dn)
        if not clash:
            add("ERC-I2C-ADDRESS", True, sn, f"{dn[:60]} at {', '.join(hex(int(x)) for x in a)}", part=dn)

    # ERC-LITHIUM-PROTECTION
    for s, p in _lines(subs):
        if p["role"] in ("battery",) and re.search(r"li-?po|li-?ion|lithium|18650|3\.7\s*v",
                                                    p["name"], re.I):
            prot = "protection" in ((((p.get("record") or {}).get("specs") or {}).get("has")) or [])
            ch = next((q for q in s["parts"] if q["role"] == "charger"), None)
            chp = ch is not None and "protection" in ((((ch.get("record") or {}).get("specs") or {}).get("has")) or [])
            add("ERC-LITHIUM-PROTECTION", prot or chp, s["name"],
                f"{p['name'][:50]}: " + ("its listing states protection" if prot else "the charger board's listing "
                                         "states protection" if chp else "no listing states a protection circuit"),
                part=p["name"])

    # ERC-CONNECTOR-CURRENT: the supply's plug carries the build's current
    if power is not None:
        conns = LV.component("connectors")
        for p in power["parts"]:
            plug = str(_spec(p, "connector") or "")
            peak_a = sum((power["numbers"].get("peak_ma_by_rail") or {}).values()) / 1000
            if p["role"] in ("wall supply", "USB supply", "DC jack", "power terminal") and \
                    power["numbers"].get("supply_draw_a") is not None:
                peak_a = power["numbers"]["supply_draw_a"]    # the supply side: its input, not every rail's sum
            own = _spec(p, "current_a")
            if isinstance(own, list):
                own = min((x for x in own if isinstance(x, (int, float))), default=None)
            if p["role"] in ("DC jack", "power terminal") and isinstance(own, (int, float)):
                # the part is the connector: its own listing's rating decides, not a table's for a type it mentions
                add("ERC-CONNECTOR-CURRENT", peak_a <= own, power["name"],
                    f"{p['name'][:40]}: rated {own:g} A (its listing); the build draws {peak_a:.2f} A", part=p["name"])
                continue
            for c in plug.split():
                if c in conns:
                    add("ERC-CONNECTOR-CURRENT", peak_a <= conns[c]["current_a"], power["name"],
                        f"{p['name'][:40]}: {c} rated {conns[c]['current_a']:g} A ({conns[c]['source']}); the build "
                        f"draws {peak_a:.2f} A", part=p["name"])

    # ERC-WIRE-GAUGE: the thinnest wire for each rail's current
    if power is not None and power["numbers"].get("peak_ma_by_rail"):
        amp = LV.component("wire_ampacity_a")
        wires = []
        for r, ma in sorted(power["numbers"]["peak_ma_by_rail"].items(), key=lambda x: float(x[0])):
            a = ma / 1000
            g = next((int(k) for k, v in sorted(((k, v) for k, v in amp.items() if not k.startswith("_")),
                                                key=lambda x: -int(x[0])) if v >= a), None)
            wires.append({"rail_v": float(r), "amps": round(a, 3), "awg": g})
            add("ERC-WIRE-GAUGE", g is not None, power["name"],
                f"{float(r):g} V rail, {a:.2f} A peak: {g} AWG or thicker ({amp['_source']})" if g else
                f"{float(r):g} V rail, {a:.2f} A: thicker than the table lists")
        power["numbers"]["wires"] = wires

    # ERC-RUNTIME
    lift = next((s for s in subs if s["block"] == "lift"), None)
    if ctx.spec.value("runtime_h") and (power is not None or lift is not None):
        want = ctx.spec.value("runtime_h")
        if lift is not None:                           # the flight battery powers everything on a build that flies
            ft = lift["numbers"].get("flight_time_min")
            rt, where, src = (ft / 60 if isinstance(ft, (int, float)) else None), lift["name"], "flight time"
        else:
            rt, where, src = power["numbers"].get("runtime_h"), power["name"], "runtime"
        add("ERC-RUNTIME", isinstance(rt, (int, float)) and rt >= want, where,
            f"{src} {rt * 60 if src == 'flight time' else rt:.4g} {'min' if src == 'flight time' else 'h'} against "
            f"{want * 60 if src == 'flight time' else want:g} {'min' if src == 'flight time' else 'h'} asked"
            if isinstance(rt, (int, float)) else f"no battery sized against {want:g} h asked")

    for i, r in enumerate(out, 1):
        ctx.design.check(f"{r['id']}-{i}", r["ok"], f"{r['sub']}: {r['detail']}", "electrical", severity=r["severity"]
                         if r["severity"] != "info" else "error")
    return out
