# Calculations

This run made 10 engcalc calculations with 5 calculators. The first part says what each calculator does, its formula, its sources and its last result in this run. The second part lists every run in order with its inputs and outputs.

## What each calculator does

### `power_motors.linear_axis_drive`: Lead screw or belt linear axis: motor torque, rpm and power for a force and speed

Formula: `lead screw: T = F l / (2 pi eta)  (from e = F l / (2 pi T))  [1]`; `belt / rack: T = F (D/2) / eta  [2]`; `n = v / l (screw) or v / (pi D) (belt)`; `P = F v`

Ran 1 time (stages: selection). Last result: motor_torque = 0.0091644 N*m, motor_speed = 75 rpm, output_power = 0.064779 W, input_power = 0.071977 W.

Sources: R. G. Budynas, J. K. Nisbett, Shigley's Mechanical Engineering Design, 10th ed., McGraw-Hill (2015), Sec. 8-2 'The Mechanics of Power Screws' (T0 = F l / (2 pi); efficiency e = F l / (2 pi T_R), Eqs. 8-1 to 8-4); D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014), Ch. 10, Module 10-1 (angular velocity), Module 10-3 (v = omega r), Module 10-4 (rotational kinetic energy), Module 10-6 (torque), Module 10-7 (Newton's second law for rotation, tau = I alpha), Table 10-2 (rotational inertias)

### `power_motors.stepper_resolution`: Stepper steps per mm and linear resolution (lead screw or belt + pulley, microstepping)

Formula: `full steps/rev = 360 deg / step_angle  [1]`; `microsteps/rev = full steps/rev * microsteps`; `travel/rev = lead (screw) or pulley_teeth * belt_pitch (belt)`; `steps/mm = microsteps/rev / travel/rev`

Ran 1 time (stages: selection). Last result: full_steps_per_rev = 200, microsteps_per_rev = 3200, travel_per_rev = 40 mm, steps_per_mm = 80 1/mm.

Sources: A. Hughes, B. Drury, Electric Motors and Drives: Fundamentals, Types and Applications, 4th ed., Newnes/Elsevier (2013), Ch. 10 'Stepping and Switched-Reluctance Motors' (step angle, steps per revolution, step rate); P. Acarnley, Stepping Motors: A Guide to Theory and Practice, 4th ed., IEE Control Engineering Series 63, The Institution of Electrical Engineers (2002), Ch. 1 (step angle and steps per revolution; step rate and speed)

### `materials.filament_properties`: 3D-printing filament properties (PLA, PETG, ABS, ASA, PC, TPU, nylon): X-Y and Z strength

Formula: `values = row(materials.fdm_filaments, material)`; `density [kg/m^3] = density [g/cm^3] * 1000`; `z_to_xy_strength_ratio = tensile_strength_z / tensile_strength_xy`

Ran 2 times (stages: housing, review). Last result: name = Bambu Lab PETG Basic (TDS V2.0), density = 1250 kg/m^3, tensile_modulus_xy = 1460 MPa, tensile_strength_xy = 48 MPa.

Sources: Bambu Lab, Bambu Filament Technical Data Sheets (PLA Basic V2.0, PETG Basic V2.0, PC V3.0, TPU 95A V3.0, PAHT-CF V2.0), Physical and Mechanical Properties tables <https://cdn.shopify.com/s/files/1/0380/5149/files/Bambu_PLA_Basic_Technical_Data_Sheet.pdf>; Polymaker, Technical Data Sheets (PolyLite ABS V5.5, ASA V6.0, PolyMide CoPA V5.4), Physical, Thermal and Mechanical Properties tables <https://cdn.shopify.com/s/files/1/0548/7299/7945/files/PolyLite_ABS_TDS_EN_V5.4.pdf>

### `manufacturing.fdm_part_mass_estimate`: 3D printed part: estimated plastic used, mass and filament length (shells + infill %)

Formula: `V_shell = min(A_s * t_shell, V)`; `V_core = V - V_shell`; `V_dep = V_shell + f_infill * V_core  (infill % refers to the interior volume)  [1]`; `m = rho * V_dep  [3]`; `L = V_dep / (pi*d^2/4)`

Ran 5 times (stages: housing). Last result: deposited_volume = 20.064 cm^3, mass = 25.08 g, filament_length = 8.3416 m, shell_volume = 16.09 cm^3.

Sources: OrcaSlicer wiki, Strength settings - Infill (web page), accessed 2026, sparse infill density 'is usually calculated as a percentage of the total infill volume, not the total print volume'; not all patterns interpret density the same way <https://github.com/SoftFever/OrcaSlicer/wiki/strength_settings_infill>; Slic3r Manual, Print settings (web page), accessed 2026, fill density from 0 % to 100 % <https://manual.slic3r.org/expert-mode/print-settings>; BIPM, The International System of Units (SI Brochure), 9th ed. (2019), Table 5 (mass density kg/m^3: mass = density x volume) <https://www.bipm.org/en/publications/si-brochure>

### `dynamics_vibration.beam_point_mass_frequency`: Natural frequency of a beam carrying a point mass (cantilever, simply supported, fixed)

Formula: `cantilever: k = 3 E I / L^3, m_eff = M + 33/140 m_b`; `simply supported (mid-span): k = 48 E I / L^3, m_eff = M + 17/35 m_b`; `clamped-clamped (mid-span): k = 192 E I / L^3, m_eff = M + 13/35 m_b`; `omega_n = sqrt(k / m_eff)`

Ran 1 time (stages: review). Last result: stiffness = 15134 N/m, effective_mass = 0.30818 kg, omega_n = 221.61 rad/s, natural_frequency = 35.27 Hz.

Sources: S. S. Rao, Mechanical Vibrations, 5th ed. (SI), Pearson Prentice Hall (2011), Sec. 2.5 (Rayleigh's energy method: effect of the mass of the spring / beam; cantilever with tip mass, effective beam mass 0.23 m); S. S. Rao, Mechanical Vibrations, 5th ed. (SI), Pearson Prentice Hall (2011), Sec. 1.7 (spring elements: equivalent stiffness of beams, rods and shafts); J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013), Appendix H, Tables H-1 and H-2 (deflections and slopes of cantilever and simple beams)

## Every run, in order

| # | stage | calculator | inputs | key outputs |
|---|---|---|---|---|
| 1 | selection | `power_motors.linear_axis_drive` | force=1.2955818749999999 N, linear_speed=0.05 m/s, pulley_diameter=0.012732395447351628 m, efficiency=0.9 | motor_torque=0.0091644 N*m, motor_speed=75 rpm, output_power=0.064779 W, input_power=0.071977 W |
| 2 | selection | `power_motors.stepper_resolution` | step_angle=1.8 deg, microsteps=16, pulley_teeth=20, belt_pitch=2.0 mm | full_steps_per_rev=200, microsteps_per_rev=3200, travel_per_rev=40 mm, steps_per_mm=80 1/mm |
| 3 | housing | `materials.filament_properties` | material=petg_bambu_basic | name=Bambu Lab PETG Basic (TDS V2.0), density=1250 kg/m^3, tensile_modulus_xy=1460 MPa, tensile_strength_xy=48 MPa |
| 4 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=51.888869 cm^3, surface_area=434.939927 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2500 g/cm^3 | deposited_volume=51.889 cm^3, mass=64.861 g, filament_length=21.573 m, shell_volume=51.889 cm^3 |
| 5 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=21.338084 cm^3, surface_area=191.791550 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2500 g/cm^3 | deposited_volume=21.338 cm^3, mass=26.673 g, filament_length=8.8713 m, shell_volume=21.338 cm^3 |
| 6 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=48.564762 cm^3, surface_area=173.858188 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2500 g/cm^3 | deposited_volume=27.788 cm^3, mass=34.736 g, filament_length=11.553 m, shell_volume=20.863 cm^3 |
| 7 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=33.557035 cm^3, surface_area=120.842588 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2500 g/cm^3 | deposited_volume=19.265 cm^3, mass=24.081 g, filament_length=8.0095 m, shell_volume=14.501 cm^3 |
| 8 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=31.984529 cm^3, surface_area=134.086071 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2500 g/cm^3 | deposited_volume=20.064 cm^3, mass=25.08 g, filament_length=8.3416 m, shell_volume=16.09 cm^3 |
| 9 | review | `materials.filament_properties` | material=petg_bambu_basic | name=Bambu Lab PETG Basic (TDS V2.0), density=1250 kg/m^3, tensile_modulus_xy=1460 MPa, tensile_strength_xy=48 MPa |
| 10 | review | `dynamics_vibration.beam_point_mass_frequency` | support=cantilever_tip_mass, youngs_modulus=1460.0 MPa, second_moment=2048.0 mm^4, length=84.0 mm, point_mass=0.3 kg, beam_mass=0.0347 kg | stiffness=15134 N/m, effective_mass=0.30818 kg, omega_n=221.61 rad/s, natural_frequency=35.27 Hz |