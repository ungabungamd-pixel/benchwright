"""Stage 7b, the wiring harness: every wire as a routed path through the frame, with its gauge, length and mass.

Gauge rule for power wires (stated in the report): the smallest even AWG whose voltage drop at full throttle
stays within 1 % (engcalc wire_size_for_voltage_drop, then wire_voltage_drop for the record), and whose NEC 310.16
90 degC ampacity at 40 degC is at least 1.25 x the hover (continuous) current (engcalc wire_ampacity_nec), and
which stays under 150 degC through a 5 s full-throttle burst from 40 degC (engcalc wire_burst_temperature, the
IEC 60949 adiabatic equation). The battery lead also survives 30 s of full throttle and is never thinner than its
connector's usual pigtail (14 AWG for XT60). NEC values are for building wire in raceway, so they are conservative for silicone
wire in free air; the burst check is what sizes a wire for full-throttle current. Low-current and
signal wires use the thinnest practical gauge (22 to 28 AWG) and only their voltage drop is checked.

Bend rule: each wire bends at no less than 4 x its outer diameter (a common rule of thumb for stranded silicone
hook-up wire; typical, verify for your wire) and never tighter than 6 mm. The check confirms that every corner of the
route has room for that radius: the fillet's tangent length must fit inside both neighbouring segments.
"""
from __future__ import annotations

import math

from . import sourcing as SO
from .catalog import LocalCatalog
from .chassis import PLATE_T
from .ledger import Ledger
from .state import BomLine, Design

ROUTE_RADIUS = 6.0
BEND_K = 4.0
MAX_DROP = 1.0          # % at full throttle
NEC_CONT = 1.25
BURST_S = 5.0           # s of full throttle on every motor at once (a punch-out or a climb with a heavy load)
BURST_LIMIT_C = 150.0   # degC, under the 200 degC rating of silicone hook-up wire
END_SLACK = 15.0        # mm per wire for stripping, tinning and service loop
POWER_GAUGES = ["22", "20", "18", "16", "14", "12"]
SIGNAL_GAUGES = ["30", "28", "26", "24", "22", "20"]    # thinnest first; picked by wire_voltage_drop
SIGNAL_DROP = 2.0       # % of the supply allowed on a signal or small power lead (Benchwright assumption)
NEC_SIZES = {"18", "16", "14", "12", "10"}
# The battery lead carries every motor's current, so it gets two more rules. (1) It is never thinner than the pigtail
# its connector is normally fitted with: oscarliang.com/wires-connectors (read 2026-11-28) uses 14 AWG "for XT60
# pigtail in typical 5-7 inch FPV drones" and 16 AWG for XT30/XT60 on low-power builds. (2) It survives a sustained
# full-throttle climb, BATTERY_SUSTAIN_S of every motor flat out, under BURST_LIMIT_C (same IEC 60949 adiabatic
# equation, which ignores cooling, so it is conservative for a 30 s run).
# XT90: 12 AWG, the heaviest wire in the catalog; the burst check below decides whether it is enough.
LEAD_MIN_AWG = {"XT30": "16", "XT60": "14", "XT90": "12"}
BATTERY_SUSTAIN_S = 30.0


def _seg_len(pts) -> float:
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


STACK_SPACER_MM = 3.0     # nylon spacer between the power board and the ESC
GROMMET_MM = 4.0          # soft-mount grommet height under the flight controller


def stack_heights(design: Design) -> dict:
    """z of each layer in the stack: power board on 3 mm spacers, ESC on 3 mm spacers, FC soft-mounted on grommets."""
    L = design.layout
    zb = L.get("board", {}).get("z", L["z_bottom_plate"] + PLATE_T + 3.0)
    z_esc = zb + 1.6 + STACK_SPACER_MM
    z_fc = z_esc + design.parts["esc"]["size_mm"][2] + GROMMET_MM
    s = {"board": zb, "esc": z_esc, "fc": z_fc}
    L["stack"] = s
    return s


def _gauge_for(design: Design, ledger: Ledger, cat: LocalCatalog, name: str, i_full: float, i_cont: float,
               one_way_m: float, v: float, cache: dict, min_awg: str | None = None,
               burst_s: float = BURST_S) -> tuple[str, dict]:
    key = (name if min_awg or burst_s != BURST_S else "", round(i_full, 1), round(i_cont, 1), round(one_way_m, 3))
    if key in cache:
        return cache[key]
    r = ledger.calc("wire_size_for_voltage_drop", {"system": "dc", "v_source": f"{v:.3f} V",
                                                   "current": f"{i_full:.3f} A", "length": f"{one_way_m:.4f} m",
                                                   "max_drop": f"{MAX_DROP} %", "metric_class": "class_5"})
    awg = str(r.get("awg")) if r.get("awg") is not None else "12"
    # engcalc returns its own label (e.g. "14"); start from the catalog gauge at least that thick
    try:
        need = int(awg)
    except ValueError:
        need = 0
    pick = next((g for g in POWER_GAUGES if int(g) <= need), POWER_GAUGES[-1])
    if min_awg and int(pick) > int(min_awg):
        pick = min_awg
    while True:
        if pick in NEC_SIZES:
            amp = ledger.calc("wire_ampacity_nec", {"size": pick, "insulation": "90C", "ambient": "40 degC",
                                                    "conductors": 2})["ampacity"]
        else:
            amp = 0.0
        if pick not in NEC_SIZES and i_cont <= 3.0:
            break           # thin wire for a small continuous current (receiver, board feed): drop rule only
        if amp >= NEC_CONT * i_cont:
            break
        i = POWER_GAUGES.index(pick)
        if i + 1 >= len(POWER_GAUGES):
            break
        pick = POWER_GAUGES[i + 1]
    while True:              # then thick enough for the full-throttle burst
        b = ledger.calc("wire_burst_temperature", {"awg": pick, "current": f"{i_full:.3f} A",
                                                    "duration": f"{burst_s:g} s",
                                                    "limit_temperature": f"{BURST_LIMIT_C:g} degC"})
        i = POWER_GAUGES.index(pick)
        if b["ok"] or i + 1 >= len(POWER_GAUGES):
            break
        pick = POWER_GAUGES[i + 1]
    if pick in NEC_SIZES:
        amp = ledger.calc("wire_ampacity_nec", {"size": pick, "insulation": "90C", "ambient": "40 degC",
                                                "conductors": 2})["ampacity"]
    d = ledger.calc("wire_voltage_drop", {"system": "dc", "v_source": f"{v:.3f} V", "current": f"{i_full:.3f} A",
                                          "length": f"{one_way_m:.4f} m", "material": "copper", "awg": pick})
    out = (pick, {"drop_percent": round(d["drop_percent"], 3), "nec_ampacity_a": round(amp, 2) if amp else None,
                  "engcalc_awg_for_drop": awg, "burst_c": round(b["final_temperature"], 1), "burst_ok": bool(b["ok"]),
                  "i_full_a": round(i_full, 2), "i_cont_a": round(i_cont, 2), "name": name, "burst_s": burst_s,
                  "min_awg": min_awg})
    cache[key] = out
    return out


def _signal_gauge(ledger: Ledger, current: float, one_way_m: float, v: float, cache: dict) -> tuple[str, float]:
    """Thinnest gauge whose round-trip drop stays within SIGNAL_DROP % of the supply at this current."""
    key = ("sig", round(current, 3), round(one_way_m, 3), round(v, 2))
    if key in cache:
        return cache[key]
    for g in SIGNAL_GAUGES:
        d = ledger.calc("wire_voltage_drop", {"system": "dc", "v_source": f"{v:.3f} V", "current": f"{current:.3f} A",
                                              "length": f"{one_way_m:.4f} m", "material": "copper", "awg": g})
        if d["drop_percent"] <= SIGNAL_DROP or g == SIGNAL_GAUGES[-1]:
            cache[key] = (g, round(d["drop_percent"], 3))
            return cache[key]


def plan_harness(design: Design, cat: LocalCatalog, ledger: Ledger) -> dict:
    spec, P, N, L = design.spec, design.parts, design.numbers, design.layout
    n = spec.rotors
    s = stack_heights(design)
    v = N.get("v_nom", 3.7 * P["battery"]["cells"])
    stack = L["stack_mount_mm"]
    core = L["core_half_mm"]
    zb = L["z_bottom_plate"]
    z_arm_top = zb + PLATE_T + N.get("arm_h_mm", 10.0)
    i_full_m = N["i_motor_a"]
    i_hover_m = N["hover_w"] / n / v
    N["i_hover_motor_a"] = round(i_hover_m, 2)
    singles = bool(P["esc"].get("single"))
    board_pads = design.board.get("pads_drone_mm", {}) if design.board else {}
    wires: list[dict] = []
    cache: dict = {}

    def add(name, group, pts, gauge, conductors, current, note="", step="", drop=None, v_src=5.0):
        if gauge is None:           # small leads: gauge from the voltage-drop calculator, not a fixed pick
            gauge, drop = _signal_gauge(ledger, max(current, 0.01), (_seg_len(pts) + END_SLACK) / 1000, v_src, cache)
            note = note or f"{drop:.2f} % drop at {current:.2f} A"
        name, note, step = (SO.relabel(design, x) for x in (name, note, step))
        wires.append({"name": name, "group": group, "path": [[round(c, 2) for c in p] for p in pts], "awg": gauge,
                      "conductors": conductors, "current_a": round(current, 2), "drop_percent": drop,
                      "note": note, "step": step})

    # --- motor phase leads (3 per motor), along the top of each arm
    for m in L["motors"]:
        a = math.radians(m["angle"])
        ux, uy = math.cos(a), math.sin(a)
        r_m = math.hypot(m["x"], m["y"])
        if singles:
            r_esc = core + 0.4 * (r_m - core)
            start = [r_esc * ux, r_esc * uy, z_arm_top + 4]
        else:
            r0 = stack / 2 + 4
            start = [r0 * ux, r0 * uy, s["esc"] + 1]
        pts = [start]
        if not singles:
            pts.append([core * ux, core * uy, z_arm_top + 1.5])
        pts.append([(r_m - 18) * ux, (r_m - 18) * uy, z_arm_top + 1.5])
        pts.append([(r_m - 6) * ux, (r_m - 6) * uy, z_arm_top + 1.0])
        one_way = (_seg_len(pts) + END_SLACK) / 1000
        g, info = _gauge_for(design, ledger, cat, "phase", i_full_m, i_hover_m, one_way, v, cache)
        add(f"motor {m['i']} phase leads", "phase", pts, g, 3, i_full_m,
            f"{info['drop_percent']:.2f} % drop at full throttle", "Solder the three motor wires to the ESC pads, "
            "lay them along the arm and strap them down; swap any two if the motor spins the wrong way.",
            drop=info["drop_percent"])
    # --- battery lead
    bat = L["battery"]
    blen = bat["size"][0]
    plug = [-blen / 2 - 25, 0.0, bat["z"] + bat["size"][2] / 2]
    if singles:
        end = board_pads.get("BAT+", [0, 6, s["board"] + 1.6])
    else:
        end = [-(stack / 2 + 3), 0.0, s["esc"] + 1]
    pts = [plug, [-core - 2, 0.0, (L["z_top_plate"] + end[2]) / 2], end]
    i_full = N["i_total_a"]
    i_cont = N["hover_w"] / v
    conn = P["battery"].get("connector", "XT60")
    g, info = _gauge_for(design, ledger, cat, "battery", i_full, i_cont, (_seg_len(pts) + END_SLACK) / 1000, v, cache,
                         min_awg=LEAD_MIN_AWG.get(conn), burst_s=BATTERY_SUSTAIN_S)
    add(f"battery lead ({conn} pigtail, + and -)", "battery", pts, g, 2, i_full,
        f"{info['drop_percent']:.2f} % drop at {i_full:.0f} A full throttle; NEC ampacity "
        f"{info['nec_ampacity_a']} A vs {i_cont:.1f} A hover; {info['burst_c']:.0f} degC after {BATTERY_SUSTAIN_S:g} s "
        f"at full throttle" + (f"; never thinner than the {LEAD_MIN_AWG[conn]} AWG {conn} pigtail" if conn in
                               LEAD_MIN_AWG else ""), f"Solder the {conn} pigtail to the "
        + ("power board's BAT pads" if singles else "4-in-1 ESC's battery pads")
        + " (red to +), add the bulk capacitor across the same pads, and run the lead out the back.",
        drop=info["drop_percent"])
    # --- ESC power leads (singles: PDB tap -> ESC on the arm)
    if singles:
        for k, m in enumerate(L["motors"], 1):
            a = math.radians(m["angle"])
            r_m = math.hypot(m["x"], m["y"])
            r_esc = core + 0.4 * (r_m - core)
            tap = board_pads.get(f"ESC{k}+", [0, 0, s["board"] + 1.6])
            pts = [tap, [core * math.cos(a), core * math.sin(a), z_arm_top + 2],
                   [(r_esc - 20) * math.cos(a), (r_esc - 20) * math.sin(a), z_arm_top + 4]]
            g, info = _gauge_for(design, ledger, cat, "esc", i_full_m, i_hover_m, (_seg_len(pts) + END_SLACK) / 1000,
                                 v, cache)
            add(f"ESC {k} power leads (+ and -)", "esc_power", pts, g, 2, i_full_m,
                f"{info['drop_percent']:.2f} % drop at full throttle",
                f"Solder ESC {k}'s power leads to the board's ESC{k}+ and ESC{k}- pads.", drop=info["drop_percent"])
    else:
        vin = board_pads.get("VIN+", [-8, 10, s["board"] + 1.6])
        pts = [[-(stack / 2 + 3), 2.0, s["esc"] + 1], vin]
        add("power board feed (VIN+ and VIN-)", "feed", pts, None, 2, design.board.get("copper", {}).get("i_feed_a", 0.3)
            if design.board else 0.3, "", "Run a short pair from the ESC's battery pads down to the power board's "
            "VIN+ and VIN- pads (it taps VBAT for the 5 V supply and the voltage sense).",
            v_src=design.numbers.get("power", {}).get("v_low", v))
    # --- flight controller power (board FC pads -> FC)
    fcpad = board_pads.get("FC:VBAT", [-15, 0, s["board"] + 1.6])
    add("flight controller power (VBAT sense, GND, 5 V)", "fc", [fcpad, [fcpad[0], fcpad[1], s["fc"]],
        [-(stack / 2 - 4), 0, s["fc"] + 1]], None, 3, 0.4, "", "Connect the board's FC pads to the flight "
        "controller's VBAT, GND and 5 V inputs.")
    # --- peripherals from the 5 V AUX pads
    aux = board_pads.get("5V AUX:5V", [15, 0, s["board"] + 1.6])
    rx_at = [-core + 8, 0.0, L["z_top_plate"] - 4]
    add("receiver (5 V, GND, TX, RX)", "rx", [aux, [aux[0], aux[1], s["fc"]], rx_at], None, 4, 0.1, "",
        "Wire the receiver to 5 V, GND and a free UART on the flight controller; antennas out the back.")
    if spec.gps:
        gps_at = [core - 12, 0.0, L["z_top_plate"] + PLATE_T + 2]
        add("GPS and compass (5 V, GND, TX, RX, SDA, SCL)", "gps", [aux, [aux[0], aux[1], s["fc"]], gps_at],
            None, 6, 0.12, "", "Mount the GPS on the top plate, arrow forward, and wire it to a UART and the I2C pads.")
    if spec.fpv_camera != "none":
        cam_at = [core - 2, 0.0, (s["fc"] + L["z_top_plate"]) / 2]
        if spec.fpv_camera == "hd":
            add("HD camera and video transmitter (VBAT, GND, TX, RX)", "camera", [fcpad, cam_at], None, 4, 0.4, "",
                "Power the HD video unit from VBAT and connect its UART for on-screen display.", v_src=v)
        else:
            add("FPV camera (5 V, GND, video)", "camera", [aux, cam_at], None, 3, 0.2, "",
                "Wire the camera to 5 V, GND and the flight controller's camera-in pad.")
    # --- the claw: servo on its own UBEC, the downward camera and rangefinder off the 5 V AUX pads
    C = L.get("claw")
    if spec.gripper and C and P.get("servo"):
        sv, cs = C["servo"], C["camera"]
        stall = float(P["servo"].get("stall_a", 1.0))
        ub = C["ubec"]
        from .power_ratings import servo_ubec
        u_rec = servo_ubec(design, cat)
        ubec_in = ledger.calc("converter_power_balance", {"vin": f"{v:.3f} V", "vout": "5 V", "i_out": f"{stall:.3f} A",
                                                          "efficiency": f"{u_rec['eff']:g}"})["i_in"]
        bat_pad = board_pads.get("BAT+") if singles else [-(stack / 2 + 3), -2.0, s["esc"] + 1]
        bat_pad = bat_pad or [-(stack / 2 + 3), -2.0, s["esc"] + 1]
        srv_in = board_pads.get("SERVO IN:5V", [0, -20, s["board"] + 1.6])
        srv = board_pads.get("SERVO:S", [0, -20, s["board"] + 1.6])
        drop_z = zb - 1.0
        add("servo UBEC input (VBAT, GND)", "claw_power", [bat_pad, [bat_pad[0], ub["y"], drop_z], [ub["x"] - 14,
            ub["y"], ub["z"]]], None, 2, ubec_in, "",
            "UBEC in to the battery pads (red to +).", v_src=v)
        add("servo UBEC output (5 V, GND)", "claw_power", [[ub["x"] + 14, ub["y"], ub["z"]],
            [srv_in[0], srv_in[1], drop_z], srv_in], None, 2, stall, "",
            "UBEC out to SERVO IN 5V and GND.")
        fcp = [-(stack / 2 - 4), 0, s["fc"] + 1]
        add("claw servo signal (FC servo output to SERVO IN S)", "claw", [fcp, [srv_in[0] - 2.54, srv_in[1], s["fc"]],
            [srv_in[0] - 2.54, srv_in[1], srv_in[2]]], None, 1, 0.01, "",
            "Flight controller output 9 to SERVO IN S.")
        add("claw servo lead (signal, 5 V, GND)", "claw", [srv, [srv[0], srv[1], drop_z],
            [sv["x"], sv["y"], sv["top"]]], None, 3, stall, "",
            "Servo lead to SERVO (orange to S, red to 5V, brown to GND).")
        if P.get("down_camera"):
            add("downward camera (5 V, GND, video)", "claw", [aux, [aux[0], aux[1], drop_z], [cs["x"], cs["y"],
                cs["z"]]], None, 3, float(P["down_camera"].get("i_a", 0.25)), "",
                "Camera to 5V AUX, video to the flight controller's camera input.")
        if P.get("rangefinder"):
            rf = C["rangefinder"]
            add("rangefinder (5 V, GND, SDA, SCL)", "claw", [aux, [aux[0], aux[1], drop_z], [rf["x"], rf["y"],
                rf["z"]]], None, 4, float(P["rangefinder"].get("i_a", 0.02)), "",
                "Rangefinder to 5V AUX and the compass's I2C pads (SDA to SDA, SCL to SCL).")
    # --- one gauge per group (every arm gets the same wire), then lengths, masses and the bend check
    for grp in ("phase", "esc_power"):
        ws = [w for w in wires if w["group"] == grp]
        if ws:
            g = min((w["awg"] for w in ws), key=int)
            for w in ws:
                if w["awg"] != g:
                    w["drop_percent"] = round(ledger.calc("wire_voltage_drop", {
                        "system": "dc", "v_source": f"{v:.3f} V", "current": f"{w['current_a']:.3f} A",
                        "length": f"{(_seg_len(w['path']) + END_SLACK) / 1000:.4f} m", "material": "copper",
                        "awg": g})["drop_percent"], 3)
                    w["awg"] = g
    tight = []
    for w in wires:
        cw = cat.wire(w["awg"])
        w["od_mm"] = cw["od_mm"]
        w["length_mm"] = round(_seg_len(w["path"]) + END_SLACK, 1)
        w["mass_g"] = round(w["length_mm"] / 1000 * cw["g_per_m"] * w["conductors"], 2)
        r = max(ROUTE_RADIUS, BEND_K * cw["od_mm"])
        w["bend_radius_mm"] = round(r, 1)
        if w["drop_percent"] is not None and not w["note"]:
            w["note"] = f"{w['drop_percent']:.2f} % drop at full throttle"
        pts = w["path"]
        nseg = len(pts) - 1
        for j, (a, b, c) in enumerate(zip(pts, pts[1:], pts[2:])):
            u = [b[i] - a[i] for i in range(3)]
            t = [c[i] - b[i] for i in range(3)]
            lu, lt = math.hypot(*u), math.hypot(*t)
            if lu < 1e-6 or lt < 1e-6:
                continue
            cosang = max(-1.0, min(1.0, sum(u[i] * t[i] for i in range(3)) / (lu * lt)))
            turn = math.acos(cosang)                      # 0 = straight on
            tangent = r * math.tan(turn / 2)
            room_u = lu if j == 0 else lu / 2              # an inner segment is shared by two bends
            room_t = lt if j + 2 == nseg else lt / 2
            if tangent > min(room_u, room_t) + 1e-6:
                tight.append(f"{w['name']} at {[round(x) for x in b]}")
    design.check("HARNESS-BEND", not tight, "every corner has room for a bend of at least "
                 f"{BEND_K:g} x the wire's diameter" if not tight else "too tight to bend: " + "; ".join(tight[:4]),
                 "harness", severity="warn", value=len(tight), limit=0)
    power = ("phase", "battery", "esc_power")
    worst = max((w["drop_percent"] for w in wires if w["drop_percent"] is not None and w["group"] in power),
                default=0.0)
    design.check("HARNESS-DROP", worst <= MAX_DROP + 1e-6, f"worst power-wire drop {worst:.2f} % at full throttle "
                 f"(limit {MAX_DROP} %)", "harness", value=worst, limit=MAX_DROP)
    small = [w for w in wires if w["drop_percent"] is not None and w["group"] not in power]
    worst_s = max((w["drop_percent"] for w in small), default=0.0)
    design.check("HARNESS-SMALL-DROP", worst_s <= SIGNAL_DROP + 1e-6, f"all {len(small)} small leads sized by "
                 f"voltage drop; worst {worst_s:.2f} % of its supply (limit {SIGNAL_DROP:g} %)", "harness",
                 value=worst_s, limit=SIGNAL_DROP)
    sized = [info for key, (g, info) in cache.items() if isinstance(info, dict) and "burst_c" in info]
    hot = [f"{x['name']} {x['burst_c']:.0f} degC" for x in sized if not x["burst_ok"]]
    worst_b = max(sized, key=lambda x: x["burst_c"], default=None)
    design.check("HARNESS-BURST", not hot, (f"every power wire stays under {BURST_LIMIT_C:g} degC through a "
                 f"{BURST_S:g} s full-throttle burst ({BATTERY_SUSTAIN_S:g} s for the battery lead); hottest "
                 f"{worst_b['name']} at {worst_b['burst_c']:.0f} degC ({worst_b['i_full_a']:.0f} A)"
                 if worst_b else "no power wires") if not hot else
                 "too hot in a full-throttle burst: " + "; ".join(hot[:4]), "harness",
                 value=worst_b["burst_c"] if worst_b else 0, limit=BURST_LIMIT_C)
    weak = [f"{x['name']}: {x['nec_ampacity_a']} A < {NEC_CONT:g} x {x['i_cont_a']:.1f} A" for x in sized
            if x["nec_ampacity_a"] is not None and x["nec_ampacity_a"] < NEC_CONT * x["i_cont_a"] - 1e-9]
    design.check("HARNESS-AMPACITY", not weak, f"every power wire's NEC ampacity covers {NEC_CONT:g} x its hover "
                 "current" if not weak else "; ".join(weak[:4]), "harness", value=len(weak), limit=0)
    lead = next((x for x in sized if x["name"] == "battery"), None)
    if lead:
        bw = next(w for w in wires if w["group"] == "battery")
        thin = bool(lead["min_awg"]) and int(bw["awg"]) > int(lead["min_awg"])
        ok = lead["burst_ok"] and not thin
        design.check("HARNESS-BATTERY-LEAD", ok, f"battery lead {bw['awg']} AWG carries {lead['i_full_a']:.1f} A "
                     f"full throttle for {BATTERY_SUSTAIN_S:g} s at {lead['burst_c']:.0f} degC (limit "
                     f"{BURST_LIMIT_C:g} degC)" + (f", and is no thinner than the {lead['min_awg']} AWG pigtail its "
                     "connector is fitted with" if lead["min_awg"] else ""), "harness",
                     value=lead["burst_c"], limit=BURST_LIMIT_C)
    longest = max(wires, key=lambda w: w["length_mm"])
    design.check("HARNESS-LENGTH", longest["length_mm"] < 2.5 * L["radius_mm"] + 60, f"longest wire "
                 f"{longest['length_mm']:.0f} mm ({longest['name']})", "harness", severity="warn",
                 value=longest["length_mm"])
    total = round(sum(w["mass_g"] for w in wires), 1)
    N["harness_g"] = total
    design.harness = {"wires": wires, "mass_g": total, "rules": {"max_drop_percent": MAX_DROP, "nec_continuous":
                      NEC_CONT, "route_radius_mm": ROUTE_RADIUS, "bend_k": BEND_K}}
    ledger.emit("harness", wires=len(wires), mass_g=total,
                gauges=sorted({w["awg"] for w in wires}, key=int))
    return design.harness


def add_bom(design: Design, cat: LocalCatalog) -> None:
    if not design.harness:
        return
    per: dict[str, float] = {}
    for w in design.harness["wires"]:
        per[w["awg"]] = per.get(w["awg"], 0.0) + w["length_mm"] * w["conductors"] / 1000
    for awg, m in sorted(per.items(), key=lambda kv: int(kv[0])):
        cw = cat.wire(awg)
        qty = math.ceil(m * 2) / 2            # buy in half metres
        design.bom.append(BomLine(f"wire_{awg}", f"{awg} AWG silicone wire (red + black), {m:.2f} m used", qty,
                                  cw["price_per_m"], cw["g_per_m"] * m / qty, "catalog (typical)", "wire"))
