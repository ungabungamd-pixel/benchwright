"""Writes bench/tool_eval/cases.json: 40 plain-English engineering questions, each with the calculator that answers
it, the reference inputs, and the expected answer COMPUTED BY engcalc (never typed by hand).

    python bench/tool_eval/build_cases.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchwright import tools  # noqa: E402

# (prompt, calculator id, reference inputs, output to grade, unit to grade it in)
CASES = [
    ("What tightening torque for a zinc-plated M8 bolt at 12 kN preload?",
     "machine_elements.bolt_torque_preload", {"thread": "M8", "preload": "12 kN", "condition": "zinc_plated"},
     "torque", "N*m"),
    ("Torque to preload an M12 bolt to 30 kN with a torque coefficient of 0.18?",
     "machine_elements.bolt_torque_preload", {"thread": "M12", "preload": "30 kN", "torque_coefficient": "0.18"},
     "torque", "N*m"),
    ("Steel shaft 30 mm into a steel hub 60 mm OD, 0.03 mm interference, 40 mm engagement, friction 0.12, "
     "E 207 GPa and Poisson 0.3 for both. Contact pressure?",
     "machine_elements.press_fit_lame",
     {"diameter": "30 mm", "hub_outer_diameter": "60 mm", "interference": "0.03 mm", "shaft_modulus": "207 GPa",
      "shaft_poisson": "0.3", "hub_modulus": "207 GPa", "hub_poisson": "0.3", "length": "40 mm", "friction": "0.12"},
     "pressure", "MPa"),
    ("A 1 m steel cantilever (E 200 GPa, I 8e-6 m^4) has 2 kN at the tip. Tip deflection?",
     "mechanics_solids.beam_cantilever_point_load",
     {"load": "2 kN", "length": "1 m", "youngs_modulus": "200 GPa", "i": "8e-6 m^4"}, "delta_tip", "mm"),
    ("Aluminium cantilever 300 mm long, E 69 GPa, I 2e-8 m^4, 100 N at the end. How far does the tip drop?",
     "mechanics_solids.beam_cantilever_point_load",
     {"load": "100 N", "length": "300 mm", "youngs_modulus": "69 GPa", "i": "2e-8 m^4"}, "delta_tip", "mm"),
    ("External PCB trace for 3 A, 1 oz copper, 10 K rise: how wide?",
     "pcb_signal.trace_current_ipc2221",
     {"current": "3 A", "temp_rise": "10 K", "copper_weight": "1 oz/ft^2", "layer": "external"}, "width", "mm"),
    ("Internal layer trace carrying 1.5 A, 1 oz copper, 20 K rise. Minimum width?",
     "pcb_signal.trace_current_ipc2221",
     {"current": "1.5 A", "temp_rise": "20 K", "copper_weight": "1 oz/ft^2", "layer": "internal"}, "width", "mm"),
    ("How much current can one via with a 0.3 mm drill and 25 um plating carry at a 10 K rise?",
     "pcb_signal.via_current_capacity", {"drill_diameter": "0.3 mm", "plating_thickness": "25 um", "temp_rise": "10 K"},
     "current_each", "A"),
    ("12 V across 470 ohms: what current?", "electrical_circuits.ohms_law", {"v": "12 V", "r": "470 ohm"}, "i", "mA"),
    ("A 5 V rail drives 0.5 A. Power?", "electrical_circuits.ohms_law", {"v": "5 V", "i": "0.5 A"}, "p", "W"),
    ("Resistor for a red LED (2 V forward, 20 mA) on a 5 V supply? Exact value.",
     "electrical_circuits.led_series_resistor", {"v_supply": "5 V", "v_forward": "2 V", "i_led": "20 mA"},
     "r_exact", "ohm"),
    ("Series resistor for a white LED (3.1 V, 15 mA) from 12 V?",
     "electrical_circuits.led_series_resistor", {"v_supply": "12 V", "v_forward": "3.1 V", "i_led": "15 mA"},
     "r_exact", "ohm"),
    ("Cutoff frequency of an RC filter with 10 kohm and 100 nF?", "electrical_circuits.rc_cutoff_frequency",
     {"r": "10 kohm", "c": "100 nF"}, "f_c", "Hz"),
    ("What capacitor with 1 kohm gives a 1 kHz RC cutoff?", "electrical_circuits.rc_cutoff_frequency",
     {"r": "1 kohm", "f_c": "1 kHz"}, "c", "nF"),
    ("A MOSFET dissipates 15 W, Rjc 1.2 K/W, Rcs 0.5 K/W, max junction 150 degC, ambient 40 degC. Heatsink "
     "thermal resistance needed?", "thermal.heatsink_required_resistance",
     {"power": "15 W", "t_ambient": "40 degC", "t_junction_max": "150 degC", "r_jc": "1.2 K/W", "r_cs": "0.5 K/W"},
     "r_sa_max", "K/W"),
    ("Heat through a 0.2 m thick concrete wall, k 1.4 W/(m*K), 10 m^2, 20 K across it?",
     "thermal.plane_wall_conduction", {"k": "1.4 W/(m*K)", "area": "10 m^2", "thickness": "0.2 m", "delta_t": "20 K"},
     "q", "W"),
    ("Reynolds number for water (nu 1e-6 m^2/s) at 2 m/s in a 50 mm pipe?", "fluids.reynolds_number",
     {"velocity": "2 m/s", "length": "50 mm", "kinematic_viscosity": "1e-6 m^2/s", "geometry": "pipe"},
     "reynolds", "1"),
    ("Air at 15 m/s over a 0.5 m plate, kinematic viscosity 1.5e-5 m^2/s. Reynolds number?",
     "fluids.reynolds_number", {"velocity": "15 m/s", "length": "0.5 m", "kinematic_viscosity": "1.5e-5 m^2/s",
                                "geometry": "flat_plate"}, "reynolds", "1"),
    ("Natural frequency of a 2 kg mass on a 5000 N/m spring?", "dynamics_vibration.sdof_natural_frequency",
     {"mass": "2 kg", "stiffness": "5000 N/m"}, "natural_frequency", "Hz"),
    ("What spring stiffness puts a 0.5 kg mass at 20 Hz?", "dynamics_vibration.sdof_natural_frequency",
     {"mass": "0.5 kg", "natural_frequency": "20 Hz"}, "stiffness", "N/m"),
    ("A 25 mm solid shaft carries 5 kW at 1450 rpm. Shear stress?", "machine_elements.shaft_power_torsion",
     {"power": "5 kW", "speed": "1450 rpm", "outer_diameter": "25 mm"}, "shear_stress", "MPa"),
    ("Pinned-pinned steel column, 2 m, E 200 GPa, I 5e-7 m^4, area 8e-4 m^2. Critical buckling load?",
     "mechanics_solids.euler_buckling", {"youngs_modulus": "200 GPa", "i": "5e-7 m^4", "area": "8e-4 m^2",
                                         "length": "2 m", "end_condition": "pinned_pinned"}, "p_critical", "kN"),
    ("Cylinder, 1.5 MPa inside, inner radius 250 mm, wall 6 mm. Hoop stress?",
     "mechanics_solids.thin_wall_pressure_vessel",
     {"shape": "cylinder", "pressure": "1.5 MPa", "r_inner": "250 mm", "thickness": "6 mm"}, "hoop_stress", "MPa"),
    ("Spring: 2 mm wire, 16 mm mean diameter, 8 active coils, G 79.3 GPa, 50 N load. Rate?",
     "machine_elements.helical_spring_rate_stress",
     {"wire_diameter": "2 mm", "mean_diameter": "16 mm", "active_coils": "8", "shear_modulus": "79.3 GPa",
      "force": "50 N"}, "rate", "N/mm"),
    ("Two-stage gear train: 20T drives 60T, 15T drives 45T, 1800 rpm and 5 N*m in. Output torque (ideal)?",
     "machine_elements.gear_train_ratio",
     {"driver_teeth": [20, 15], "driven_teeth": [60, 45], "input_speed": "1800 rpm", "input_torque": "5 N*m",
      "stage_efficiency": "1"}, "output_torque", "N*m"),
    ("Ball bearing C = 20 kN, P = 3 kN, 1200 rpm. L10 life in hours?", "machine_elements.bearing_life_from_rating",
     {"dynamic_rating": "20 kN", "equivalent_load": "3 kN", "speed": "1200 rpm", "bearing_type": "ball"},
     "l10_hours", "h"),
    ("Roller bearing rated 50 kN under 8 kN at 600 rpm: L10 hours?", "machine_elements.bearing_life_from_rating",
     {"dynamic_rating": "50 kN", "equivalent_load": "8 kN", "speed": "600 rpm", "bearing_type": "roller"},
     "l10_hours", "h"),
    ("Open belt between 100 mm and 250 mm pulleys at 400 mm centres. Belt length?",
     "machine_elements.belt_drive_geometry",
     {"large_diameter": "250 mm", "small_diameter": "100 mm", "center_distance": "400 mm"}, "belt_length", "mm"),
    ("Spindle rpm for a 12 mm end mill at 120 m/min?", "manufacturing.cutting_speed_rpm",
     {"diameter": "12 mm", "cutting_speed": "120 m/min"}, "spindle_speed", "rpm"),
    ("Bend allowance for 1.5 mm sheet, 2 mm inside radius, 90 deg, K 0.33?", "manufacturing.bend_allowance",
     {"thickness": "1.5 mm", "inside_radius": "2 mm", "k_factor": "0.33", "bend_angle": "90 deg"},
     "bend_allowance", "mm"),
    ("Fatigue: sigma_a 60 MPa, sigma_m 80 MPa, Se 200 MPa, Sut 600 MPa, Sy 450 MPa. Goodman safety factor?",
     "fatigue_fracture.fluctuating_stress_safety_factors",
     {"sigma_a": "60 MPa", "sigma_m": "80 MPa", "s_e": "200 MPa", "sut": "600 MPa", "sy": "450 MPa"},
     "n_goodman", "1"),
    ("A 90 dB sound power source, free field, heard at 5 m. SPL?", "acoustics.spl_from_sound_power",
     {"lw": "90 dB", "distance": "5 m", "placement": "free_field"}, "lp", "dBSPL"),
    ("Hyperfocal distance for a 35 mm lens at f/8, CoC 0.03 mm?", "optics_cameras.hyperfocal_distance",
     {"focal_length": "35 mm", "f_number": "8", "circle_of_confusion": "0.03 mm"}, "hyperfocal_distance", "m"),
    ("NPV at 8 % of -5000 USD now then 2000 USD a year for 3 years?", "eng_economics.npv_cash_flows",
     {"rate": "8 %", "cash_flows": ["-5000 USD", "2000 USD", "2000 USD", "2000 USD"]}, "npv", "USD"),
    ("How much does a 2 m 6061-T6 aluminium bar grow when heated by 50 K?", "materials.thermal_expansion",
     {"material": "al_6061_t6", "length": "2 m", "delta_t": "50 K"}, "delta_length", "mm"),
    ("Steel rail 25 m long, CTE 12e-6 1/K, 30 K hotter. Expansion?", "materials.thermal_expansion",
     {"cte": "12e-6 1/K", "length": "25 m", "delta_t": "30 K"}, "delta_length", "mm"),
    ("Second moment of area of a 20 x 60 mm rectangle about its strong axis?", "mechanics_solids.section_rectangle",
     {"width": "20 mm", "height": "60 mm"}, "i_x", "mm^4"),
    ("How long will a 3000 mAh battery last at 250 mA, 80 % usable?", "power_motors.battery_runtime",
     {"capacity": "3000 mAh", "current": "250 mA", "usable_fraction": "80 %"}, "runtime", "h"),
    ("Spindle speed 3000 rpm with a 6 mm drill: cutting speed?", "manufacturing.cutting_speed_rpm",
     {"diameter": "6 mm", "spindle_speed": "3000 rpm"}, "cutting_speed", "m/min"),
    ("Thin sphere, 0.8 MPa, inner radius 1 m, 5 mm wall. Membrane stress?", "mechanics_solids.thin_wall_pressure_vessel",
     {"shape": "sphere", "pressure": "0.8 MPa", "r_inner": "1 m", "thickness": "5 mm"}, "hoop_stress", "MPa"),
]


def main() -> int:
    out, bad = [], []
    for n, (prompt, cid, inputs, key, unit) in enumerate(CASES, 1):
        res = tools.run(cid, inputs, {key: unit} if unit != "1" else None)
        if not res.get("ok") or key not in (res.get("outputs") or {}):
            bad.append((n, cid, res.get("error") or f"no output {key}; have {list(res.get('outputs') or {})}"))
            continue
        o = res["outputs"][key]
        d = tools.run(cid, inputs)["outputs"][key]   # the calculator's own default unit, what a model sees
        out.append({"n": n, "prompt": prompt, "id": cid, "reference_inputs": inputs, "output": key,
                    "expected": {"value": o["value"], "unit": o.get("unit", unit), "text": o["text"]},
                    "expected_default": {"value": d["value"], "unit": d.get("unit", ""), "text": d["text"]},
                    "domain": cid.split(".")[0]})
    for b in bad:
        print("BAD", *b, file=sys.stderr)
    path = Path(__file__).with_name("cases.json")
    path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(f"{len(out)} cases -> {path}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
