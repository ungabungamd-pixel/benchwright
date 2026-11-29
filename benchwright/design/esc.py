"""NOT USED, DO NOT FABRICATE. The pipeline no longer generates this board. Known fault: _fet(mirror=True) moves the
high-side gate pad to the pin-1 position under the standard PowerPAK SO-8 footprint name, so Q1, Q3 and Q5 would be
fitted with gate and source swapped. The FET values are class-typical, not real part numbers, and the placement
rotations were never checked against a fab's footprint library. Kept only as a starting point for a real design.

The per-motor ESC power stage: a reference design of the board that drives one motor, sized from this drone's
own currents and voltages.

Three half-bridges (six N-MOSFETs in 5 x 6 mm power packages), one half-bridge gate driver per phase (IR2101 pinout,
SOIC-8) with bootstrap diode and capacitor, gate resistors, ceramic bulk capacitors right at the bridges, and pads for
the battery, the three motor wires and the six PWM inputs. The drone in the build book uses a bought 4-in-1 ESC; this
board shows the power electronics inside one channel of it, designed and checked from first principles.

The engineering, every number through engcalc:
  * MOSFET choice: conduction and switching loss at full throttle (mosfet_switch_losses) and the junction
    temperature it gives (junction_temperature), against a voltage rating with room for switching spikes. The gate
    resistor and PWM frequency are part of the loop: a design that runs too hot is tried again with a stiffer gate
    drive, then a lower PWM frequency, then the next part, and every attempt is logged.
  * Gate drive timing from the Miller charge (mosfet_gate_drive), bootstrap capacitor from the gate charge.
  * Switching spike from the commutation-loop inductance (trace_inductance) and the turn-off time.
  * Gate traces: microstrip impedance, edge-rate critical length and propagation delay, to show whether they need
    controlled impedance or termination (at these edge rates they do not, and the report says why).
  * Phase and battery copper against IPC-2221 current tables, and the copper's own resistance and loss.

Placement and routing are rule-based (a fixed, reviewed topology scaled to the parts), and the result goes through the
same clearance, connectivity and fab checks as the power board.
"""
from __future__ import annotations

import math
from pathlib import Path

from . import board as B
from .board import Board, Fp, Pad, Track

# Class-typical 5 x 6 mm power MOSFETs (PowerPAK SO-8 / DFN5x6 class). Choose a real part with these values or
# better; `benchwright lookup` matches them to in-stock JLCPCB/LCSC parts.
FETS = [
    {"id": "n30v-1m2", "vds": 30, "rds_mohm": 1.2, "qg_nc": 46, "qgd_nc": 9, "vpl": 3.0, "rg_int": 1.0, "price": 0.45},
    {"id": "n40v-1m6", "vds": 40, "rds_mohm": 1.6, "qg_nc": 52, "qgd_nc": 10, "vpl": 3.2, "rg_int": 1.2, "price": 0.55},
    {"id": "n60v-2m8", "vds": 60, "rds_mohm": 2.8, "qg_nc": 48, "qgd_nc": 11, "vpl": 4.5, "rg_int": 1.3, "price": 0.70},
    {"id": "n80v-4m5", "vds": 80, "rds_mohm": 4.5, "qg_nc": 44, "qgd_nc": 10, "vpl": 4.8, "rg_int": 1.4, "price": 0.85},
]
RTH_JA_STILL = 25.0      # K/W, 5x6 power package on a 2 oz copper pad with vias, still air (datasheet class)
AIRFLOW = 0.5            # the ESC sits in the prop wash; forced air roughly halves junction-to-air resistance
RTH_JA = RTH_JA_STILL * AIRFLOW
RDS_HOT = 1.5            # Rds(on) at 100-125 C over the 25 C value, typical
T_AMB = 40.0             # degC inside a closed frame on a warm day
TJ_MAX = 125.0           # design limit (parts are rated 150 C)
V_DRIVE = 12.0           # driver supply
R_DRIVER = 30.0          # ohm, effective output resistance of an IR2101-class driver at the Miller plateau
PWM_STEPS = [48e3, 24e3]
CERAMIC_BULK = [(50.0, "10u 50V"), (100.0, "4.7u 100V")]    # (rated V, value) for the 1210 bus ceramic
BOOT_DIODE_VR = 75.0     # 1N4148WS reverse voltage rating
VCC_CAP_V = 25.0         # the 1 uF driver-supply ceramics are 25 V parts
RG_STEPS = [22.0, 10.0, 4.7]
L_LOOP_PER_MM = 0.6      # nH/mm, wide plane-backed loop, rough; replaced by trace_inductance below
PITCH_MIN = 11.0
X0 = 12.5
H = 43.0
# rows (board y grows downward)
Y_HS, Y_LS, Y_PH = 9.5, 19.6, 14.6
Y_DRV = 34.0
VBAT_ZONE = (0.5, 11.0)
PHASE_ZONE = (11.4, 21.0)
GND_BAND = (21.4, 27.2)


def _fet(ref, net_d, net_s, net_g, mirror=False):
    xs = [-1.905, -0.635, 0.635, 1.905]
    gx = xs[0] if mirror else xs[-1]
    sx = xs[1:] if mirror else xs[:-1]
    pads = [Pad("D", 0.0, -0.6, 4.2, 3.8, net_d)]
    pads += [Pad(str(i + 1), x, 2.7, 0.65, 1.2, net_s) for i, x in enumerate(sx)]
    pads.append(Pad("4", gx, 2.7, 0.65, 1.2, net_g))
    return Fp(ref, "NMOS", "PowerPAK_SO8_5x6", 0, 0, pads, "Q", body=(5.0, 6.0, 1.0),
              desc="N-MOSFET, 5x6 mm power package", pin_names={"D": "D", "1": "S", "2": "S", "3": "S", "4": "G"})


def _soic8(ref, nets: dict):
    """IR2101-pinout driver, turned so pins 8..5 (VB, HO, VS, LO) face the bridge and 1..4 (VCC, HIN, LIN, COM)
    face the input pads."""
    top = ["8", "7", "6", "5"]
    bot = ["1", "2", "3", "4"]
    names = {"1": "VCC", "2": "HIN", "3": "LIN", "4": "COM", "5": "LO", "6": "VS", "7": "HO", "8": "VB"}
    xs = [-1.905, -0.635, 0.635, 1.905]
    pads = [Pad(n, x, -2.7, 0.6, 1.55, nets[names[n]]) for n, x in zip(top, xs)]
    pads += [Pad(n, x, 2.7, 0.6, 1.55, nets[names[n]]) for n, x in zip(bot, xs)]
    return Fp(ref, "IR2101", "SOIC-8_3.9x4.9mm_P1.27mm", 0, 0, pads, "U", body=(3.9, 4.9, 1.5),
              desc="half-bridge gate driver, IR2101 pinout", pin_names=names)


def _two(ref, value, name, kind, n1, n2, pitch, pw, ph, vertical=True, body=None):
    if vertical:
        pads = [Pad("1", 0, -pitch / 2, pw, ph, n1), Pad("2", 0, pitch / 2, pw, ph, n2)]
    else:
        pads = [Pad("1", -pitch / 2, 0, ph, pw, n1), Pad("2", pitch / 2, 0, ph, pw, n2)]
    return Fp(ref, value, name, 0, 0, pads, kind, body=body)


R0402 = dict(pitch=1.0, pw=0.6, ph=0.55)
C0603 = dict(pitch=1.6, pw=0.95, ph=0.9)
D_SOD323 = dict(pitch=2.4, pw=0.6, ph=0.7)
C1210 = dict(pitch=2.9, pw=2.6, ph=1.1)


def layout(values: dict, pitch: float = PITCH_MIN) -> tuple[Board, dict]:
    """The board for three phases. values: rg (ohm), cboot (text), fet (dict), cbulk (text), celec (text).
    pitch: bridge-to-bridge spacing, set by the phase copper width the current needs."""
    PITCH = pitch
    W = X0 + 2 * PITCH + 6.0
    half = PITCH / 2 - 1.9           # phase / VBAT zone half-width
    b = Board(W, H)
    info = {"lanes": {}, "gate_len_mm": []}
    for k, ph in enumerate("ABC"):
        xc = X0 + k * PITCH
        P = f"PHASE_{ph}"
        nets = {"VB": f"VB_{ph}", "HO": f"HO_{ph}", "VS": P, "LO": f"LO_{ph}", "VCC": "VCC", "HIN": f"HIN_{ph}",
                "LIN": f"LIN_{ph}", "COM": "GND"}
        hs = b.add_fp(_fet(f"Q{2 * k + 1}", "VBAT", P, f"GH_{ph}", mirror=True), xc, Y_HS)
        ls = b.add_fp(_fet(f"Q{2 * k + 2}", P, "GND", f"GL_{ph}"), xc, Y_LS)
        hs.value = ls.value = values["fet"]["id"].upper()
        b.add_fp(Fp(f"J{3 + k}", f"MOTOR {ph}", "MotorPad_D3.0_Drill1.5", 0, 0,
                    [Pad("1", 0, 0, 3.0, 3.0, P, "thru", 1.5)], "J", desc=f"motor wire {ph}"), xc, Y_PH)
        b.add_fp(_soic8(f"U{k + 1}", nets), xc, Y_DRV)
        # bulk ceramics across VBAT and GND at each bridge (GND side drops to the bottom pour through two vias)
        c = b.add_fp(_two(f"C{k + 1}", values["cbulk"], "C_1210_3225Metric", "C", "VBAT", "GND",
                          vertical=False, **C1210), xc, 3.0)
        b.add_track([(c.x + 1.45, 3.0), (c.x + 2.7, 3.0)], 0.8, "GND")
        for vy in (2.3, 3.7):
            b.add_via(xc + 2.7, vy, "GND")
        # LO: straight up through Rg_L to the low-side gate
        b.add_fp(_two(f"R{2 * k + 2}", f"{values['rg']:g}R", "R_0402_1005Metric", "R", f"GL_{ph}", f"LO_{ph}",
                      **R0402), xc + 1.905, 28.6)
        b.add_track([(xc + 1.905, Y_DRV - 2.7), (xc + 1.905, 29.1)], 0.3, f"LO_{ph}")
        b.add_track([(xc + 1.905, 28.1), (xc + 1.905, Y_LS + 2.7)], 0.3, f"GL_{ph}")
        # VS, HO, VB to the lanes on the left of the bridge
        l_vs, l_ho, l_vb = xc - 4.2, xc - 4.95, xc - 6.2
        b.add_track([(xc + 0.635, Y_DRV - 2.7), (xc + 0.635, 28.5), (l_vs, 28.5), (l_vs, 20.0), (xc - 3.2, 20.0)],
                    0.3, P)
        b.add_track([(xc - 0.635, Y_DRV - 2.7), (xc - 0.635, 29.25), (l_ho, 29.25), (l_ho, 25.0)], 0.3, f"HO_{ph}")
        b.add_fp(_two(f"R{2 * k + 1}", f"{values['rg']:g}R", "R_0402_1005Metric", "R", f"GH_{ph}", f"HO_{ph}",
                      **R0402), l_ho, 24.5)
        b.add_track([(l_ho, 24.0), (l_ho, 13.0), (xc - 1.905, 13.0), (xc - 1.905, Y_HS + 2.7)], 0.3, f"GH_{ph}")
        b.add_track([(xc - 1.905, Y_DRV - 2.7), (xc - 1.905, 30.0), (l_vb, 30.0), (l_vb, 30.9)], 0.3, f"VB_{ph}")
        # bootstrap cap tight under the driver's VB pin (it is that pin's decoupling), its VS leg runs down the lane
        b.add_track([(l_vb, 30.0), (l_vb, 27.8)], 0.3, f"VB_{ph}")
        b.add_fp(_two(f"C{4 + k}", values["cboot"], "C_0603_1608Metric", "C", P, f"VB_{ph}", **C0603), l_vb, 27.0)
        b.add_track([(l_vb, 26.2), (l_vb, 17.8)], 0.3, P)
        b.add_via(l_vb, 17.8, P)
        b.add_track([(l_vb, 17.8), (xc - 3.0, 17.8)], 0.4, P, layer="B.Cu")
        b.add_via(xc - 3.0, 17.8, P)
        # bootstrap diode VCC -> VB, and the driver's supply decoupling
        b.add_fp(_two(f"D{k + 1}", "1N4148WS", "D_SOD-323", "D", f"VB_{ph}", "VCC", **D_SOD323), l_vb, 32.1)
        b.add_fp(_two(f"C{7 + k}", "1u", "C_0603_1608Metric", "C", "VCC", "GND", **C0603), xc - 3.2, 37.6)
        b.add_track([(l_vb, 33.3), (l_vb, 36.8), (xc - 3.2, 36.8)], 0.3, "VCC")
        b.add_track([(xc - 1.905, Y_DRV + 2.7), (xc - 3.2, Y_DRV + 2.7), (xc - 3.2, 36.8)], 0.3, "VCC")
        b.add_track([(xc - 3.2, 38.4), (xc - 3.2, 39.4)], 0.3, "GND")
        b.add_via(xc - 3.2, 39.4, "GND")
        b.add_track([(xc - 1.905, Y_DRV + 2.7), (xc - 1.905, 38.2)], 0.3, "VCC")
        b.add_via(xc - 1.905, 38.2, "VCC")
        # COM to ground, PWM inputs straight down to their pads
        b.add_track([(xc + 1.905, Y_DRV + 2.7), (xc + 3.0, Y_DRV + 2.7)], 0.3, "GND")
        b.add_via(xc + 3.0, Y_DRV + 2.7, "GND")
        for n, x in ((f"HIN_{ph}", xc - 0.635), (f"LIN_{ph}", xc + 0.635)):
            b.add_fp(Fp(f"J{6 + 2 * k + (n.startswith('LIN'))}", n.replace("_", " "), "SignalPad_1.0x2.0", 0, 0,
                        [Pad("1", 0, 0, 0.9, 2.0, n)], "J", desc="PWM input"), x, 41.0)
            b.add_track([(x, Y_DRV + 2.7), (x, 40.0)], 0.3, n)
        # GND band stitching between the routes
        for vx, vy in ((xc - 2.6, 25.6), (xc - 0.6, 25.6), (xc + 0.9, 24.6), (xc + 3.2, 24.8), (xc + 3.2, 22.4)):
            b.add_via(vx, vy, "GND")
        # zones for this bridge
        b.zones.append(("VBAT", "F.Cu", [(xc - half, VBAT_ZONE[0]), (xc + half, VBAT_ZONE[0]),
                                         (xc + half, VBAT_ZONE[1]), (xc - half, VBAT_ZONE[1])]))
        b.zones.append((P, "F.Cu", [(xc - half, PHASE_ZONE[0]), (xc + half, PHASE_ZONE[0]),
                                    (xc + half, PHASE_ZONE[1]), (xc - half, PHASE_ZONE[1])]))
        b.texts.append((ph, xc + 2.4, Y_PH, 1.4))
        info["lanes"][ph] = {"gate_hs_mm": (Y_DRV - 2.7 - 29.25) + (l_ho - (xc - 0.635)) * -1 + (29.25 - 13.0) +
                             (xc - 1.905 - l_ho) + (13.0 - Y_HS - 2.7),
                             "gate_ls_mm": Y_DRV - 2.7 - (Y_LS + 2.7)}
    # battery input, bulk electrolytic, driver supply and logic ground
    b.add_fp(Fp("J1", "VBAT", "BatteryPad_D3.2_Drill1.6", 0, 0, [Pad("1", 0, 0, 3.4, 3.4, "VBAT", "thru", 1.6)], "J",
                desc="battery +"), 3.2, 3.5)
    b.add_fp(Fp("J2", "GND", "BatteryPad_D3.2_Drill1.6", 0, 0, [Pad("1", 0, 0, 3.4, 3.4, "GND", "thru", 1.6)], "J",
                desc="battery -"), 3.2, 24.0)
    b.add_fp(Fp("C10", values["celec"], "CP_Radial_D10_P5.0", 0, 0,
                [Pad("1", 0, -2.5, 1.8, 1.8, "VBAT", "thru", 0.9), Pad("2", 0, 2.5, 1.8, 1.8, "GND", "thru", 0.9)], "C",
                body=(10, 10, 20), desc="bulk electrolytic, on short leads"), 3.0, 11.0)
    b.add_fp(Fp("J12", "VCC 12V", "SignalPad_2x2", 0, 0, [Pad("1", 0, 0, 2.0, 2.0, "VCC")], "J",
                desc="driver supply 12 V"), 2.4, 38.2)
    b.add_track([(2.4, 38.2), (4.6, 38.2)], 0.4, "VCC")
    b.add_via(4.6, 38.2, "VCC")
    b.add_track([(4.6, 38.2), (X0 + 2 * PITCH - 1.905, 38.2)], 0.4, "VCC", layer="B.Cu")
    b.add_fp(Fp("J13", "GND", "SignalPad_2x2", 0, 0, [Pad("1", 0, 0, 2.0, 2.0, "GND")], "J", desc="logic ground"),
             2.4, 41.4)
    b.add_track([(2.4, 41.4), (4.6, 41.4)], 0.4, "GND")
    b.add_via(4.6, 41.4, "GND")
    b.zones.append(("VBAT", "F.Cu", [(0.5, VBAT_ZONE[0]), (W - 0.5, VBAT_ZONE[0]), (W - 0.5, 6.6), (0.5, 6.6)]))
    b.zones.append(("VBAT", "F.Cu", [(0.5, 6.0), (5.2, 6.0), (5.2, 9.4), (0.5, 9.4)]))
    b.zones.append(("GND", "F.Cu", [(0.5, GND_BAND[0]), (W - 0.5, GND_BAND[0]), (W - 0.5, GND_BAND[1]),
                                    (0.5, GND_BAND[1])]))
    b.zones.append(("GND", "F.Cu", [(0.5, 13.0), (5.2, 13.0), (5.2, 21.8), (0.5, 21.8)]))
    b.zones.append(("GND", "B.Cu", [(0, 0), (W, 0), (W, H), (0, H)]))
    b.texts.append(("BENCHWRIGHT ESC", W - 7.5, 42.0, 0.9))
    info["phase_w_mm"] = 2 * half
    info["pitch"] = PITCH
    return b, info


def _cap_text(r: dict) -> str:
    f = r["next_higher"]                     # farads, the standard value at or above the target
    return f"{f * 1e9:.0f}n" if f < 1e-6 else f"{f * 1e6:g}u"


def _loop_nh(ledger) -> tuple[float, float]:
    """Commutation loop: bulk ceramic -> high-side FET -> low-side FET -> ground vias -> back, on wide copper."""
    loop_mm = (Y_LS + 2.7) - 3.0 + 2 * 1.45 + 4.0
    r = ledger.calc("trace_inductance", {"length": f"{loop_mm:.1f} mm", "width": "6.0 mm"})
    return r["inductance"], loop_mm


def design_esc(design, ledger, out_dir: Path) -> dict:
    """Size, choose, lay out and check the ESC power stage for one motor of this drone."""
    P, N = design.parts, design.numbers
    cells = int(P["battery"].get("cells", 4))
    vmax = cells * 4.2
    i_full = float(N.get("i_motor_a") or P["esc"].get("per_motor_a", 30) * 0.7)
    i_hover = float(N.get("i_hover_a") or i_full * 0.3)
    # six-step drive: each FET carries the motor current for one third of the electrical cycle and only switches
    # at the PWM rate during that third; each phase wire carries current two thirds of the time
    i_phase_rms = i_full * math.sqrt(2 / 3)
    l_nh, loop_mm = _loop_nh(ledger)
    bus = N["power"]["bus"]
    vds_min = bus["mosfet_vds_min"]
    attempts, chosen = [], None
    for fet in FETS:
        if fet["vds"] < vds_min:
            attempts.append({"fet": fet["id"], "ok": False, "why": f"{fet['vds']} V rating is under the {vds_min:.1f} V "
                             "that dc_bus_voltage_ratings asks for (75 % derating, and the TVS clamp)"})
            ledger.emit("loop", to="esc", reason=f"{fet['id']} rejected: {fet['vds']} V part, needs {vds_min:.1f} V")
            continue
        for f_sw in PWM_STEPS:
            for rg in RG_STEPS:
                gd = ledger.calc("mosfet_gate_drive", {"v_drive": f"{V_DRIVE} V", "v_plateau": f"{fet['vpl']} V",
                                                        "r_gate": f"{R_DRIVER + rg + fet['rg_int']} ohm",
                                                        "q_gd": f"{fet['qgd_nc']} nC"})
                t_ns = max(gd["t_switch_on"], gd["t_switch_off"]) * 1e9
                loss = ledger.calc("mosfet_switch_losses", {
                    "i_on": f"{i_full:.2f} A", "duty": "33.3 %", "r_ds_on": f"{fet['rds_mohm'] * RDS_HOT:.2f} mohm",
                    "v_off": f"{vmax:.1f} V", "t_rise": f"{t_ns:.1f} ns", "t_fall": f"{t_ns:.1f} ns",
                    "f_sw": f"{f_sw / 3e3:.3f} kHz", "q_g": f"{fet['qg_nc']} nC", "v_gs": f"{V_DRIVE} V"})
                p = loss["p_mosfet"]
                tj = ledger.calc("junction_temperature", {"power": f"{p:.3f} W", "t_ambient": f"{T_AMB} degC",
                                                          "resistances": [f"{RTH_JA} K/W"]})
                tjc = tj["t_junction"] - 273.15
                spike = ledger.calc("inductor_voltage_didt", {"l": f"{l_nh:.3f} nH",
                                                              "di_dt": f"{i_full / t_ns:.4f} A/ns"})["v"]
                hot, spiky = tjc > TJ_MAX, vmax + spike > 0.9 * fet["vds"]
                ok = not hot and not spiky
                why = "; ".join(x for x in (f"junction {tjc:.0f} C over the {TJ_MAX:.0f} C limit" if hot else "",
                                            f"{vmax + spike:.0f} V turn-off peak over 90 % of {fet['vds']} V"
                                            if spiky else "") if x)
                attempts.append({"fet": fet["id"], "f_sw_khz": f_sw / 1e3, "rg_ohm": rg, "t_switch_ns": round(t_ns, 1),
                                 "p_cond_w": round(loss["p_conduction"], 3), "p_sw_w": round(loss["p_switching"], 3),
                                 "loss_w": round(p, 3), "tj_c": round(tjc, 1), "peak_v": round(vmax + spike, 1),
                                 "ok": ok, "why": why})
                ledger.emit("loop", to="esc", reason=(f"{fet['id']} at {f_sw / 1e3:g} kHz, Rg {rg:g} ohm: {p:.2f} W, "
                                                     f"Tj {tjc:.0f} C, peak {vmax + spike:.0f} V") +
                            ("" if ok else f" ({why})"))
                if ok:
                    chosen = {"fet": fet, "f_sw": f_sw, "rg": rg, "t_ns": t_ns, "loss_w": p, "tj_c": tjc,
                              "spike": spike, "loss": loss}
                    break
                if spiky:
                    break            # a stiffer gate only makes the spike worse: next frequency or part
            if chosen:
                break
        if chosen:
            break
    if chosen is None:
        a = min((x for x in attempts if "tj_c" in x), key=lambda x: x["tj_c"])
        fet = next(f for f in FETS if f["id"] == a["fet"])
        chosen = {"fet": fet, "f_sw": a["f_sw_khz"] * 1e3, "rg": a["rg_ohm"], "t_ns": a["t_switch_ns"],
                  "loss_w": a["loss_w"], "tj_c": a["tj_c"], "spike": a["peak_v"] - vmax, "loss": {}}
    fet, rg, t_ns, spike = chosen["fet"], chosen["rg"], chosen["t_ns"], chosen["spike"]
    design.check("ESC-THERMAL", chosen["tj_c"] <= TJ_MAX, f"{fet['id']} at {i_full:.1f} A full throttle, "
                 f"{chosen['f_sw'] / 1e3:g} kHz PWM, {rg:g} ohm gate resistor: {chosen['loss_w']:.2f} W per FET, "
                 f"junction {chosen['tj_c']:.0f} C (limit {TJ_MAX:.0f} C at {T_AMB:.0f} C ambient)", "esc",
                 value=round(chosen["tj_c"], 1), limit=TJ_MAX)
    design.check("ESC-SPIKE", vmax + spike <= 0.9 * fet["vds"], f"turn-off spike {spike:.1f} V from the "
                 f"{l_nh:.1f} nH commutation loop at {i_full:.1f} A in {t_ns:.0f} ns: {vmax + spike:.1f} V peak "
                 f"against 90 % of the {fet['vds']} V rating", "esc", value=round(vmax + spike, 1),
                 limit=0.9 * fet["vds"])
    # bootstrap capacitor: ten times the gate charge keeps the droop under a tenth of a volt per cycle
    cb = ledger.calc("capacitor_standard_value", {"capacitance": f"{10 * fet['qg_nc']:.0f} nF", "series": "E6"})
    cboot = _cap_text(cb)
    droop = fet["qg_nc"] * 1e-9 / cb["next_higher"]
    # phase copper: IPC-2221 width for the phase RMS current sets the bridge pitch
    need = ledger.calc("trace_current_ipc2221", {"current": f"{i_phase_rms:.2f} A", "temp_rise": f"{B.TEMP_RISE_K} K",
                                                 "copper_weight": f"{B.COPPER_OZ} oz/ft^2", "layer": "external"})
    w_need = need["width"]
    pitch = max(PITCH_MIN, math.ceil((w_need + 3.8 + 0.4) * 2) / 2)
    # bus capacitors from the ratings calculator: the ceramic on the commutation loop and the electrolytic
    cer = [(v, t) for v, t in CERAMIC_BULK if v >= bus["ceramic_rated"] - 1e-9]
    cer_v, cer_txt = cer[0] if cer else CERAMIC_BULK[-1]
    el_v = bus["electrolytic_rated"]
    b, info = layout({"rg": rg, "cboot": cboot, "fet": fet, "cbulk": cer_txt, "celec": f"{el_v:g}V 470u"}, pitch)
    rated = {"cbulk_v": cer_v, "celec_v": el_v, "fet_vds": fet["vds"], "boot_diode_vr": BOOT_DIODE_VR,
             "vcc_cap_v": VCC_CAP_V}
    phase_w = info["phase_w_mm"]
    res = ledger.calc("trace_resistance", {"width": f"{phase_w:.2f} mm", "length": "12 mm",
                                           "copper_weight": f"{B.COPPER_OZ} oz/ft^2"})
    r_ohm = res["r"]
    design.check("ESC-PHASE-COPPER", phase_w >= w_need - 1e-6, f"phase copper {phase_w:.1f} mm wide; IPC-2221 needs "
                 f"{w_need:.1f} mm for the {i_phase_rms:.1f} A RMS phase current at {B.TEMP_RISE_K} K rise on "
                 f"{B.COPPER_OZ:g} oz copper; {r_ohm * 1e3:.2f} mOhm, {i_phase_rms ** 2 * r_ohm:.2f} W", "esc",
                 value=round(phase_w, 2), limit=round(w_need, 2))
    # gate traces: impedance, lumped-length limit for this edge, delay
    ms = ledger.calc("microstrip_impedance", {"width": "0.3 mm", "height": f"{B.THICKNESS - 0.14:.2f} mm",
                                              "er": "4.5", "thickness": "0.07 mm"})
    z0, e_eff = ms["z0"], ms["e_eff"]
    edge = ledger.calc("edge_rate_rules", {"rise_time": f"{t_ns * 1000:.0f} ps", "e_eff": f"{e_eff:.3f}"})
    crit_mm = edge["max_lumped_length"]
    gate_max = max(max(v["gate_hs_mm"], v["gate_ls_mm"]) for v in info["lanes"].values())
    pd = ledger.calc("propagation_delay", {"e_eff": f"{e_eff:.3f}", "length": f"{gate_max:.1f} mm"})
    design.check("ESC-GATE-SI", gate_max < crit_mm, f"longest gate trace {gate_max:.0f} mm against the "
                 f"{crit_mm:.0f} mm lumped-length limit for a {t_ns:.0f} ns edge ({z0:.0f} ohm microstrip, "
                 f"{pd['delay']:.0f} ps delay): it behaves as a plain wire, so it needs no controlled impedance or "
                 "termination", "esc", value=round(gate_max, 1), limit=round(crit_mm, 1))
    B.fill_zones(b)
    findings = B.drc(b)
    nl = B.netlist_of(b)
    from ..pcb.checks import check_electrical
    erc = check_electrical(nl, rails=("GND", "VBAT", "VCC"))
    design.check("ESC-DRC", not findings, "ESC board rule check clean (clearance, edge, holes, zone fill, "
                 "connectivity)" if not findings else f"{len(findings)} ESC board rule violations: " +
                 "; ".join(f["msg"] for f in findings[:3]), "esc", value=len(findings), limit=0)
    design.check("ESC-ERC", erc.ok(), "ESC electrical check clean" if erc.ok() else
                 "; ".join(f.message for f in erc.errors()[:3]), "esc")
    out_dir.mkdir(parents=True, exist_ok=True)
    title = f"Benchwright ESC power stage (reference), one motor, {cells}S, {i_full:.0f} A"
    pcb = out_dir / "esc_power_stage.kicad_pcb"
    pcb.write_text(B.to_kicad(b, title), encoding="utf-8")
    png = B.draw_board(b, out_dir / "esc_power_stage.png", title)
    calcs = {"cells": cells, "vbat_max_v": vmax, "i_full_a": round(i_full, 2), "i_hover_a": round(i_hover, 2),
             "i_phase_rms_a": round(i_phase_rms, 2), "fet": fet, "f_sw_khz": chosen["f_sw"] / 1e3, "rg_ohm": rg,
             "r_driver_ohm": R_DRIVER, "v_drive": V_DRIVE, "rth_ja": RTH_JA, "rth_ja_still": RTH_JA_STILL,
             "t_amb_c": T_AMB, "tj_max_c": TJ_MAX, "t_switch_ns": round(t_ns, 1),
             "loss_w": round(chosen["loss_w"], 3), "tj_c": round(chosen["tj_c"], 1), "attempts": attempts,
             "cboot": cboot, "cboot_droop_v": round(droop, 3), "loop_mm": round(loop_mm, 1), "loop_nh": round(l_nh, 2),
             "spike_v": round(spike, 2), "peak_v": round(vmax + spike, 1), "z0_ohm": round(z0, 1),
             "e_eff": round(e_eff, 3), "critical_mm": round(crit_mm, 1), "gate_max_mm": round(gate_max, 1),
             "gate_delay_ps": round(pd["delay"], 1), "pitch_mm": pitch,
             "phase_w_mm": round(phase_w, 2), "phase_w_need_mm": round(w_need, 2), "phase_r_mohm": round(r_ohm * 1e3, 3),
             "drc": findings, "erc_errors": [f.message for f in erc.errors()], "parts": len(nl.components),
             "nets": len(nl.nets), "size_mm": [round(b.w, 1), b.h, B.THICKNESS], "title": title, **rated,
             "stackup": {"layers": "2", "core": f"FR-4, {B.THICKNESS} mm", "copper": f"{B.COPPER_OZ:g} oz outer",
                         "gate trace": f"0.3 mm microstrip over the bottom ground pour, about {z0:.0f} ohm "
                                       "(not controlled: lumped at these edge rates)"}}
    ledger.emit("board", name="esc", size=[round(b.w, 1), b.h], drc=len(findings), erc_errors=len(erc.errors()),
                png=str(png), fet=fet["id"], tj_c=round(chosen["tj_c"], 1))
    design.files.update({"esc_kicad_pcb": str(pcb), "esc_png": str(png)})
    design.numbers["esc_board"] = calcs
    design._esc_obj = b
    return {"board": b, "calcs": calcs, "png": png, "title": title, "pcb": pcb}
