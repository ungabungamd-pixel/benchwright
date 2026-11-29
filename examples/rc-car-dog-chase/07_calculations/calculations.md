# Calculations

This run made 33 engcalc calculations with 8 calculators. The first part says what each calculator does, its formula, its sources and its last result in this run. The second part lists every run in order with its inputs and outputs.

## What each calculator does

### `materials.filament_properties`: 3D-printing filament properties (PLA, PETG, ABS, ASA, PC, TPU, nylon): X-Y and Z strength

Formula: `values = row(materials.fdm_filaments, material)`; `density [kg/m^3] = density [g/cm^3] * 1000`; `z_to_xy_strength_ratio = tensile_strength_z / tensile_strength_xy`

Ran 8 times (stages: chassis). Last result: name = Bambu Lab TPU 95A (TDS V3.0), density = 1200 kg/m^3, tensile_modulus_xy = 9.2 MPa, tensile_strength_xy = 29.6 MPa.

Sources: Bambu Lab, Bambu Filament Technical Data Sheets (PLA Basic V2.0, PETG Basic V2.0, PC V3.0, TPU 95A V3.0, PAHT-CF V2.0), Physical and Mechanical Properties tables <https://cdn.shopify.com/s/files/1/0380/5149/files/Bambu_PLA_Basic_Technical_Data_Sheet.pdf>; Polymaker, Technical Data Sheets (PolyLite ABS V5.5, ASA V6.0, PolyMide CoPA V5.4), Physical, Thermal and Mechanical Properties tables <https://cdn.shopify.com/s/files/1/0548/7299/7945/files/PolyLite_ABS_TDS_EN_V5.4.pdf>

### `manufacturing.fdm_part_mass_estimate`: 3D printed part: estimated plastic used, mass and filament length (shells + infill %)

Formula: `V_shell = min(A_s * t_shell, V)`; `V_core = V - V_shell`; `V_dep = V_shell + f_infill * V_core  (infill % refers to the interior volume)  [1]`; `m = rho * V_dep  [3]`; `L = V_dep / (pi*d^2/4)`

Ran 8 times (stages: chassis). Last result: deposited_volume = 0.82479 cm^3, mass = 0.98975 g, filament_length = 0.34291 m, shell_volume = 0.82479 cm^3.

Sources: OrcaSlicer wiki, Strength settings - Infill (web page), accessed 2026, sparse infill density 'is usually calculated as a percentage of the total infill volume, not the total print volume'; not all patterns interpret density the same way <https://github.com/SoftFever/OrcaSlicer/wiki/strength_settings_infill>; Slic3r Manual, Print settings (web page), accessed 2026, fill density from 0 % to 100 % <https://manual.slic3r.org/expert-mode/print-settings>; BIPM, The International System of Units (SI Brochure), 9th ed. (2019), Table 5 (mass density kg/m^3: mass = density x volume) <https://www.bipm.org/en/publications/si-brochure>

### `power_motors.wheel_drive_sizing`: Wheeled robot / vehicle drive sizing: force, wheel torque, rpm and power (slope, accel)

Formula: `F_roll = f_r m g cos(theta)  [1]`; `F_grade = m g sin(theta)  [1]`; `F_acc = m a  [2]`; `F = F_roll + F_grade + F_acc`; `T_wheel = F (d/2) / n`; `n_wheel = v / (pi d)`; `P = F v; P_motor = F v / (n eta)`; `traction limit: F <= mu * m g cos(theta) * drive_weight_fraction  [2]`

Ran 4 times (stages: verify). Last result: rolling_force = 3.2464 N, grade_force = 0 N, acceleration_force = 0 N, total_force = 3.2464 N.

Sources: T. D. Gillespie, Fundamentals of Vehicle Dynamics, Society of Automotive Engineers (1992), Ch. 2 'Acceleration Performance' (force balance along the road incl. grade W sin(theta)); Ch. 4 'Road Loads' (rolling resistance R_x = f_r W); D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014), Ch. 5-6 (Newton's second law; weight and normal force on an incline; friction); D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014), Ch. 10, Module 10-1 (angular velocity), Module 10-3 (v = omega r), Module 10-4 (rotational kinetic energy), Module 10-6 (torque), Module 10-7 (Newton's second law for rotation, tau = I alpha), Table 10-2 (rotational inertias)

### `fluids.drag_force`: Aerodynamic / hydrodynamic drag force and power (F = Cd rho V^2 A / 2)

Formula: `q = rho V^2 / 2`; `F_D = C_D q A`; `P = F_D V`

Ran 4 times (stages: verify). Last result: drag_force = 13.782 N, dynamic_pressure = 216.32 Pa, power = 261.69 W.

Sources: F. M. White, Fluid Mechanics, 8th ed., McGraw-Hill Education (2016), Ch. 7, drag and lift coefficients: F_D = C_D (rho V^2/2) A, F_L = C_L (rho V^2/2) A

### `dynamics_vibration.linear_motion_constant_acceleration`: Constant-acceleration motion (SUVAT): give any 3 of s, v0, v, a, t

Formula: `v = v0 + a t`; `s = v0 t + a t^2 / 2`; `v^2 = v0^2 + 2 a s`; `s = (v0 + v) t / 2`; `s = v t - a t^2 / 2`

Ran 2 times (stages: verify). Last result: s = 18.488 m, v0 = 0 m/s, v = 14.75 m/s, a = 5.884 m/s^2.

Sources: D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014), Ch. 2, Sec. 2-4, Table 2-1, Eqs. 2-11, 2-15, 2-16, 2-17, 2-18 (constant acceleration); R. A. Serway, J. W. Jewett Jr., Physics for Scientists and Engineers, 9th ed., Brooks/Cole Cengage Learning (2014), Sec. 2.6, Eqs. 2.13-2.17 (analysis model: particle under constant acceleration)

### `dynamics_vibration.tip_over_stability`: Tip-over stability: tipping angle and lateral acceleration to tip; tip or slide first

Formula: `tan(theta_tip) = b / h`; `a_tip = g b / h`; `slides first if mu_s < b / h, else tips`

Ran 4 times (stages: verify). Last result: tip_angle = 64.274 deg, tip_lateral_acceleration = 20.353 m/s^2, tip_lateral_acceleration_g = 2.0755 gn, stability_factor = 2.0755.

Sources: R. C. Hibbeler, Engineering Mechanics: Statics, 14th ed., Pearson (2016), Ch. 8, Sec. 8.2 (problems involving dry friction: impending tipping versus slipping)

### `dynamics_vibration.impact_stopping_force`: Average deceleration and force to stop a moving mass in a distance or time

Formula: `a = v^2 / (2 d) = v / t`; `d = v t / 2`; `F = m a`

Ran 2 times (stages: verify). Last result: deceleration = 7220 m/s^2, deceleration_g = 736.24 gn, average_force = 23901 N, stopping_distance = 0.025 m.

Sources: D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014), Ch. 2, Sec. 2-4, Table 2-1, Eqs. 2-11, 2-15, 2-16, 2-17, 2-18 (constant acceleration); D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014), Ch. 5, Sec. 5-1, Eq. 5-1 (F_net = m a); D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014), Ch. 9, Sec. 9-6, Eqs. 9-30, 9-31 and 9-35 (impulse J = F_avg dt = change of momentum)

### `dynamics_vibration.kinetic_energy`: Translational kinetic energy KE = m v^2 / 2 (give any two of energy, mass, speed)

Formula: `KE = m v^2 / 2`; `v = sqrt(2 KE / m)`; `m = 2 KE / v^2`

Ran 1 time (stages: verify). Last result: energy = 149.38 J, mass = 3.3104 kg, speed = 9.5 m/s.

Sources: D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014), Ch. 7, Sec. 7-1, Eq. 7-1 (kinetic energy K = m v^2 / 2)

## Every run, in order

| # | stage | calculator | inputs | key outputs |
|---|---|---|---|---|
| 1 | chassis | `materials.filament_properties` | material=tpu_95a_bambu | name=Bambu Lab TPU 95A (TDS V3.0), density=1200 kg/m^3, tensile_modulus_xy=9.2 MPa, tensile_strength_xy=29.6 MPa |
| 2 | chassis | `manufacturing.fdm_part_mass_estimate` | part_volume=27.382014 cm^3, surface_area=271.132160 cm^2, shell_thickness=1.2 mm, infill=1.0, density=1.2000 g/cm^3 | deposited_volume=27.382 cm^3, mass=32.858 g, filament_length=11.384 m, shell_volume=27.382 cm^3 |
| 3 | chassis | `materials.filament_properties` | material=tpu_95a_bambu | name=Bambu Lab TPU 95A (TDS V3.0), density=1200 kg/m^3, tensile_modulus_xy=9.2 MPa, tensile_strength_xy=29.6 MPa |
| 4 | chassis | `manufacturing.fdm_part_mass_estimate` | part_volume=0.824790 cm^3, surface_area=13.673614 cm^2, shell_thickness=1.2 mm, infill=1.0, density=1.2000 g/cm^3 | deposited_volume=0.82479 cm^3, mass=0.98975 g, filament_length=0.34291 m, shell_volume=0.82479 cm^3 |
| 5 | chassis | `materials.filament_properties` | material=tpu_95a_bambu | name=Bambu Lab TPU 95A (TDS V3.0), density=1200 kg/m^3, tensile_modulus_xy=9.2 MPa, tensile_strength_xy=29.6 MPa |
| 6 | chassis | `manufacturing.fdm_part_mass_estimate` | part_volume=26.573009 cm^3, surface_area=263.789076 cm^2, shell_thickness=1.2 mm, infill=1.0, density=1.2000 g/cm^3 | deposited_volume=26.573 cm^3, mass=31.888 g, filament_length=11.048 m, shell_volume=26.573 cm^3 |
| 7 | chassis | `materials.filament_properties` | material=tpu_95a_bambu | name=Bambu Lab TPU 95A (TDS V3.0), density=1200 kg/m^3, tensile_modulus_xy=9.2 MPa, tensile_strength_xy=29.6 MPa |
| 8 | chassis | `manufacturing.fdm_part_mass_estimate` | part_volume=0.824790 cm^3, surface_area=13.673614 cm^2, shell_thickness=1.2 mm, infill=1.0, density=1.2000 g/cm^3 | deposited_volume=0.82479 cm^3, mass=0.98975 g, filament_length=0.34291 m, shell_volume=0.82479 cm^3 |
| 9 | chassis | `materials.filament_properties` | material=tpu_95a_bambu | name=Bambu Lab TPU 95A (TDS V3.0), density=1200 kg/m^3, tensile_modulus_xy=9.2 MPa, tensile_strength_xy=29.6 MPa |
| 10 | chassis | `manufacturing.fdm_part_mass_estimate` | part_volume=39.517092 cm^3, surface_area=381.278419 cm^2, shell_thickness=1.2 mm, infill=1.0, density=1.2000 g/cm^3 | deposited_volume=39.517 cm^3, mass=47.421 g, filament_length=16.429 m, shell_volume=39.517 cm^3 |
| 11 | chassis | `materials.filament_properties` | material=tpu_95a_bambu | name=Bambu Lab TPU 95A (TDS V3.0), density=1200 kg/m^3, tensile_modulus_xy=9.2 MPa, tensile_strength_xy=29.6 MPa |
| 12 | chassis | `manufacturing.fdm_part_mass_estimate` | part_volume=0.824790 cm^3, surface_area=13.673614 cm^2, shell_thickness=1.2 mm, infill=1.0, density=1.2000 g/cm^3 | deposited_volume=0.82479 cm^3, mass=0.98975 g, filament_length=0.34291 m, shell_volume=0.82479 cm^3 |
| 13 | chassis | `materials.filament_properties` | material=tpu_95a_bambu | name=Bambu Lab TPU 95A (TDS V3.0), density=1200 kg/m^3, tensile_modulus_xy=9.2 MPa, tensile_strength_xy=29.6 MPa |
| 14 | chassis | `manufacturing.fdm_part_mass_estimate` | part_volume=40.326097 cm^3, surface_area=388.621503 cm^2, shell_thickness=1.2 mm, infill=1.0, density=1.2000 g/cm^3 | deposited_volume=40.326 cm^3, mass=48.391 g, filament_length=16.766 m, shell_volume=40.326 cm^3 |
| 15 | chassis | `materials.filament_properties` | material=tpu_95a_bambu | name=Bambu Lab TPU 95A (TDS V3.0), density=1200 kg/m^3, tensile_modulus_xy=9.2 MPa, tensile_strength_xy=29.6 MPa |
| 16 | chassis | `manufacturing.fdm_part_mass_estimate` | part_volume=0.824790 cm^3, surface_area=13.673614 cm^2, shell_thickness=1.2 mm, infill=1.0, density=1.2000 g/cm^3 | deposited_volume=0.82479 cm^3, mass=0.98975 g, filament_length=0.34291 m, shell_volume=0.82479 cm^3 |
| 17 | verify | `power_motors.wheel_drive_sizing` | mass=1.0709 kg, wheel_diameter=0.0720 m, driven_wheels=4, speed=18.9167 m/s, rolling_coefficient=0.015, acceleration=0 m/s^2, slope=0 deg, efficiency=1, friction_coefficient=0.6, drive_weight_fraction=1 | rolling_force=0.15753 N, grade_force=0 N, acceleration_force=0 N, total_force=0.15753 N |
| 18 | verify | `fluids.drag_force` | drag_coefficient=0.9, area=0.02205 m^2, velocity=18.9167 m/s, density=1.2 kg/m^3 | drag_force=4.2608 N, dynamic_pressure=214.7 Pa, power=80.601 W |
| 19 | verify | `power_motors.wheel_drive_sizing` | mass=1.0709 kg, wheel_diameter=0.0720 m, driven_wheels=4, speed=17.6151 m/s, rolling_coefficient=0.1, acceleration=0 m/s^2, slope=0 deg, efficiency=1, friction_coefficient=0.6, drive_weight_fraction=1 | rolling_force=1.0502 N, grade_force=0 N, acceleration_force=0 N, total_force=1.0502 N |
| 20 | verify | `fluids.drag_force` | drag_coefficient=0.9, area=0.02205 m^2, velocity=17.6151 m/s, density=1.2 kg/m^3 | drag_force=3.6946 N, dynamic_pressure=186.18 Pa, power=65.082 W |
| 21 | verify | `dynamics_vibration.linear_motion_constant_acceleration` | v0=0 m/s, v=14.7500 m/s, a=5.8840 m/s^2 | s=18.488 m, v0=0 m/s, v=14.75 m/s, a=5.884 m/s^2 |
| 22 | verify | `dynamics_vibration.tip_over_stability` | cg_height=0.0420 m, edge_distance=0.1050 m, mu_s=0.6 | tip_angle=68.199 deg, tip_lateral_acceleration=24.517 m/s^2, tip_lateral_acceleration_g=2.5 gn, stability_factor=2.5 |
| 23 | verify | `dynamics_vibration.impact_stopping_force` | mass=1.0709 kg, speed=17.6111 m/s, stopping_distance=0.0250 m | deceleration=6203 m/s^2, deceleration_g=632.53 gn, average_force=6642.8 N, stopping_distance=0.025 m |
| 24 | verify | `dynamics_vibration.tip_over_stability` | cg_height=0.0560 m, edge_distance=0.0885 m, mu_s=0.6 | tip_angle=57.676 deg, tip_lateral_acceleration=15.498 m/s^2, tip_lateral_acceleration_g=1.5804 gn, stability_factor=1.5804 |
| 25 | verify | `power_motors.wheel_drive_sizing` | mass=3.3104 kg, wheel_diameter=0.1300 m, driven_wheels=4, speed=20.1667 m/s, rolling_coefficient=0.015, acceleration=0 m/s^2, slope=0 deg, efficiency=1, friction_coefficient=0.6, drive_weight_fraction=1 | rolling_force=0.48696 N, grade_force=0 N, acceleration_force=0 N, total_force=0.48696 N |
| 26 | verify | `fluids.drag_force` | drag_coefficient=0.9, area=0.07079 m^2, velocity=20.1667 m/s, density=1.2 kg/m^3 | drag_force=15.547 N, dynamic_pressure=244.02 Pa, power=313.52 W |
| 27 | verify | `power_motors.wheel_drive_sizing` | mass=3.3104 kg, wheel_diameter=0.1300 m, driven_wheels=4, speed=18.9877 m/s, rolling_coefficient=0.1, acceleration=0 m/s^2, slope=0 deg, efficiency=1, friction_coefficient=0.6, drive_weight_fraction=1 | rolling_force=3.2464 N, grade_force=0 N, acceleration_force=0 N, total_force=3.2464 N |
| 28 | verify | `fluids.drag_force` | drag_coefficient=0.9, area=0.07079 m^2, velocity=18.9877 m/s, density=1.2 kg/m^3 | drag_force=13.782 N, dynamic_pressure=216.32 Pa, power=261.69 W |
| 29 | verify | `dynamics_vibration.linear_motion_constant_acceleration` | v0=0 m/s, v=14.7500 m/s, a=5.8840 m/s^2 | s=18.488 m, v0=0 m/s, v=14.75 m/s, a=5.884 m/s^2 |
| 30 | verify | `dynamics_vibration.tip_over_stability` | cg_height=0.0828 m, edge_distance=0.1710 m, mu_s=0.6 | tip_angle=64.163 deg, tip_lateral_acceleration=20.253 m/s^2, tip_lateral_acceleration_g=2.0652 gn, stability_factor=2.0652 |
| 31 | verify | `dynamics_vibration.impact_stopping_force` | mass=3.3104 kg, speed=19.0000 m/s, stopping_distance=0.0250 m | deceleration=7220 m/s^2, deceleration_g=736.24 gn, average_force=23901 N, stopping_distance=0.025 m |
| 32 | verify | `dynamics_vibration.kinetic_energy` | mass=3.3104 kg, speed=9.5000 m/s | energy=149.38 J, mass=3.3104 kg, speed=9.5 m/s |
| 33 | verify | `dynamics_vibration.tip_over_stability` | cg_height=0.0848 m, edge_distance=0.1760 m, mu_s=0.6 | tip_angle=64.274 deg, tip_lateral_acceleration=20.353 m/s^2, tip_lateral_acceleration_g=2.0755 gn, stability_factor=2.0755 |