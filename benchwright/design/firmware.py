"""Stage 9b: a firmware starting point that matches the wiring: motor order, protocol, UARTs, battery cells,
current limit. Betaflight CLI for FPV builds, an ArduPilot parameter file when there is a GPS. These are starting
points to load on the bench with the props off, not a tune."""
from __future__ import annotations

from pathlib import Path

from .state import Design

# per-cell loaded-voltage thresholds (low warning, critical, motor-scaling floor), Benchwright assumptions: Li-ion
# packs sag lower than LiPo under load, so a LiPo 3.5 V/cell warning would land a Li-ion pack minutes early
LOW_V = {"lipo": (3.5, 3.3, 3.3), "liion": (3.1, 2.9, 2.9)}


def write(design: Design, arch: dict, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    P, N, spec = design.parts, design.numbers, design.spec
    cells = P["battery"]["cells"]
    uarts = {l["to"]: l["uart"] for l in arch["links"] if l.get("uart")}
    limit = round(min(1.0, N.get("motor_output_limit", 1.0)) * 100)
    if spec.gps or spec.gripper:           # the claw needs ArduPilot's gripper and rangefinder support
        frame_class = {4: 1, 6: 2, 8: 3, 3: 7}.get(spec.rotors, 1)
        from .propulsion import USABLE
        chem = P["battery"].get("chem", "lipo")
        cap = int(P["battery"]["capacity_mah"])
        low_mah = round(cap * (1 - USABLE.get(chem, 0.8)))
        v_low, v_crit, v_min = LOW_V.get(chem, LOW_V["lipo"])
        lines = ["# ArduPilot starting parameters written by Benchwright. Load with the props OFF, then calibrate",
                 "# the accelerometer, compass and radio, and check motor order and spin in the motor test.",
                 f"FRAME_CLASS,{frame_class}", "FRAME_TYPE,1", "MOT_PWM_TYPE,6", f"BATT_MONITOR,4",
                 f"# low-battery failsafe: by charge used, matching the flight-time model ({USABLE.get(chem, 0.8):.0%}"
                 f" of {cap} mAh usable), with a {v_low:.2f} V/cell loaded-voltage floor for {chem}. Calibrate the",
                 "# current sensor (BATT_AMP_PERVLT) first, or the mAh count is wrong.",
                 f"BATT_LOW_MAH,{low_mah}", f"BATT_CRT_MAH,{round(low_mah / 2)}",
                 f"BATT_LOW_VOLT,{cells * v_low:.1f}", f"BATT_CRT_VOLT,{cells * v_crit:.1f}",
                 f"BATT_CAPACITY,{cap}", f"MOT_BAT_VOLT_MAX,{cells * 4.2:.1f}",
                 f"MOT_BAT_VOLT_MIN,{cells * v_min:.1f}",
                 f"MOT_THST_HOVER,{N.get('hover_throttle_fraction', 0.35):.2f}"]
        if limit < 100:
            # full throttle would spin the props past their limit or pull more than the motors, the pack or the
            # battery connector are rated for: cap the motor output. MOT_SPIN_MAX needs no current sensor.
            why = {"prop": "prop rpm limit", "connector": "battery connector burst rating", "battery": "pack C rating",
                   "motor": "motor rating"}.get(N.get("limited_by", ""), "ratings")
            lines += [f"# motor output cap ({why}): full throttle is {limit} % of the motors' range",
                      f"MOT_SPIN_MAX,{min(0.95, limit / 100):.2f}",
                      "# MOT_SPIN_MAX is an estimate from the motor model, not a measured current limit. Once the",
                      "# current sensor is calibrated (BATT_CURR_PIN, BATT_AMP_PERVLT), uncomment the next line for a",
                      "# second, measured cap on the battery current at the design's full-throttle figure:",
                      f"# MOT_BAT_CURR_MAX,{N.get('i_total_a', 0):.0f}"]
        for dev, ser in (("rx", "23"), ("gps", "5")):
            if dev in uarts:
                k = uarts[dev][-1]
                lines.append(f"SERIAL{k}_PROTOCOL,{ser}")
        if spec.gripper:
            from . import gripper as GR
            lines.append("# claw: servo on output 9 (Gripper library), downward rangefinder on I2C")
            lines += [f"{k},{v}" for k, v in GR.firmware_params(design).items()]
        path = out_dir / "ardupilot.param"
    else:
        lines = ["# Betaflight CLI starting point written by Benchwright. Paste into the CLI with the props OFF,",
                 "# then check motor order and direction on the Motors tab before the first flight.",
                 "set motor_pwm_protocol = DSHOT600", "set dshot_bidir = ON",
                 f"set motor_output_limit = {limit}", f"set vbat_min_cell_voltage = 330",
                 f"set vbat_warning_cell_voltage = 350", f"set force_battery_cell_count = {cells}",
                 "set small_angle = 180"]
        if "rx" in uarts:
            lines += [f"serial {int(uarts['rx'][-1]) - 1} 64 115200 57600 0 115200", "set serialrx_provider = CRSF"]
        if "vtx" in uarts:
            lines.append(f"serial {int(uarts['vtx'][-1]) - 1} 131073 115200 57600 0 115200")
            lines.append("set osd_displayport_device = MSP")
        lines.append("save")
        path = out_dir / "betaflight_cli.txt"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    design.files["firmware"] = str(path)
    return path
