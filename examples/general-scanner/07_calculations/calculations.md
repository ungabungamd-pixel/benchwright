# Calculations

This run made 12 engcalc calculations with 7 calculators. The first part says what each calculator does, its formula, its sources and its last result in this run. The second part lists every run in order with its inputs and outputs.

## What each calculator does

### `dynamics_vibration.mass_moment_of_inertia`: Mass moment of inertia of common solids (cylinder, tube, sphere, rod, block, cone, ...)

Formula: `solid cylinder (axis): I = m r^2 / 2; about central diameter: m (3 r^2 + L^2) / 12; end diameter: m (3 r^2 + 4 L^2) / 12`; `tube (axis): m (r^2 + ri^2) / 2; central diameter: m (3 (r^2 + ri^2) + L^2) / 12`; `thin hoop: m r^2 (axis), m r^2 / 2 (diameter); thin disk (diameter): m r^2 / 4`; `solid sphere: 2/5 m r^2; thick shell: 2/5 m (r^5 - ri^5) / (r^3 - ri^3); thin shell: 2/3 m r^2`; `hemisphere: 2/5 m r^2 (axis), 83/320 m r^2 (transverse through G)`; `slender rod: m L^2 / 12 (centre), m L^2 / 3 (end)`; `block a x b x c: m (a^2 + b^2) / 12 (centroid, axis || c), m (a^2 + b^2) / 3 (along a c-edge)`; `solid cone: 3/10 m r^2 (axis), 3/80 m (4 r^2 + h^2) (transverse through G), 3/5 m (r^2/4 + h^2) (transverse through apex)`; `m = rho V when the density is given`; `k = sqrt(I / m)`

Ran 1 time (stages: selection). Last result: inertia = 0.0010728 kg*m^2, radius_of_gyration = 0.042426 m, mass = 0.596 kg, volume = 0.00056549 m^3.

Sources: R. C. Hibbeler, Engineering Mechanics: Dynamics, 14th ed., Pearson (2016), inside back cover table 'Center of gravity and mass moment of inertia of homogeneous solids'; D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014), Ch. 10, Sec. 10-5, Table 10-2 (some rotational inertias); R. C. Hibbeler, Engineering Mechanics: Dynamics, 14th ed., Pearson (2016), Ch. 17, Sec. 17.1, Eq. 17-4 (parallel-axis theorem I = I_G + m d^2) and Eq. 17-5 (radius of gyration k = sqrt(I/m))

### `dynamics_vibration.torque_from_force`: Torque (moment) of a force on a lever arm tau = r F sin(angle)

Formula: `tau = r F sin(phi)`

Ran 1 time (stages: selection). Last result: torque = 0.0021041 N*m.

Sources: D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014), Ch. 10, Sec. 10-6, Eq. 10-41 (torque tau = r F sin phi)

### `power_motors.motor_acceleration_torque`: Torque to accelerate an inertia (plus friction): accelerating and braking torque

Formula: `alpha = d_omega / t  [1]`; `T_acc = J alpha  [1]`; `T_up = T_f + J alpha`; `T_down = T_f - J alpha`

Ran 1 time (stages: selection). Last result: angular_acceleration = 6.2832 rad/s^2, total_inertia = 0.0010728 kg*m^2, acceleration_torque = 0.0067406 N*m, torque_accelerating = 0.0088447 N*m.

Sources: D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014), Ch. 10, Module 10-1 (angular velocity), Module 10-3 (v = omega r), Module 10-4 (rotational kinetic energy), Module 10-6 (torque), Module 10-7 (Newton's second law for rotation, tau = I alpha), Table 10-2 (rotational inertias); maxon motor ag, maxon DC motor and maxon EC motor: Key information, maxon catalogue, May 2009 edition, p. 39 (acceleration at constant current/torque with load inertia; mechanical time constant; multipole EC motors need 6 x pole pairs commutation steps per revolution); maxon motor ag, maxon DC motor and maxon EC motor: Key information, maxon catalogue, May 2009 edition, pp. 42-43 'Example for motor/gear selection' (JL = 130000 gcm^2, friction 300 mNm, 60 rpm cycle: 463/300/137/0 mNm; gear >= 0.28 Nm continuous, 0.46 Nm intermittent; 84:1 gear, efficiency 59 %; winding kn = 689 rpm/V, kM = 13.9 mNm/A)

### `optics_cameras.camera_fov`: Camera field of view (horizontal / vertical / diagonal) from focal length and sensor size

Formula: `FOV = 2 atan(d / (2 f)) for d = width, height, diagonal`; `crop = 43.267 mm / diagonal (35 mm frame 36 x 24 mm)`; `f_equiv = f * crop`

Ran 2 times (stages: selection). Last result: horizontal_fov = 99.101 deg, vertical_fov = 66.832 deg, diagonal_fov = 106.77 deg, sensor_diagonal = 7.4018 mm.

Sources: E. Hecht, Optics, 5th ed., Pearson (2017), Ch. 5 'Geometrical Optics', Sec. 5.2 'Lenses' (thin-lens / Gaussian lens equation 1/f = 1/s_o + 1/s_i, Newtonian form x_o x_i = f^2, transverse magnification M_T = -s_i/s_o, real-is-positive sign convention); S. F. Ray, Applied Photographic Optics, 3rd ed., Focal Press (2002), chapter on camera formats (35 mm full frame 24 mm x 36 mm, diagonal 43.3 mm; equivalent focal length scaled by the format diagonal)

### `optics_cameras.ground_sample_distance`: Ground sample distance (GSD, mm per pixel) and image footprint

Formula: `photo scale S = f / H (pinhole); GSD = p H / f  [1]`; `thin lens focused at D: GSD = p (D - f) / f  [2]`; `footprint = pixels x GSD`; `p = sensor_width / image_width_px when the pitch is not given`

Ran 2 times (stages: selection). Last result: gsd = 0.048754 mm, footprint_width = 0.22466 m, footprint_height = 0.12637 m, pixel_pitch_used = 1.4 um.

Sources: P. R. Wolf, B. A. Dewitt, B. E. Wilkinson, Elements of Photogrammetry with Applications in GIS, 4th ed., McGraw-Hill (2014), Ch. 6 'Vertical Photographs' (scale of a vertical photograph S = f / H' over flat terrain; ground distance = image distance / S); E. Hecht, Optics, 5th ed., Pearson (2017), Ch. 5 'Geometrical Optics', Sec. 5.2 'Lenses' (thin-lens / Gaussian lens equation 1/f = 1/s_o + 1/s_i, Newtonian form x_o x_i = f^2, transverse magnification M_T = -s_i/s_o, real-is-positive sign convention)

### `materials.filament_properties`: 3D-printing filament properties (PLA, PETG, ABS, ASA, PC, TPU, nylon): X-Y and Z strength

Formula: `values = row(materials.fdm_filaments, material)`; `density [kg/m^3] = density [g/cm^3] * 1000`; `z_to_xy_strength_ratio = tensile_strength_z / tensile_strength_xy`

Ran 1 time (stages: housing). Last result: name = Bambu Lab PLA Basic (TDS V2.0), density = 1240 kg/m^3, tensile_modulus_xy = 2680 MPa, tensile_strength_xy = 39 MPa.

Sources: Bambu Lab, Bambu Filament Technical Data Sheets (PLA Basic V2.0, PETG Basic V2.0, PC V3.0, TPU 95A V3.0, PAHT-CF V2.0), Physical and Mechanical Properties tables <https://cdn.shopify.com/s/files/1/0380/5149/files/Bambu_PLA_Basic_Technical_Data_Sheet.pdf>; Polymaker, Technical Data Sheets (PolyLite ABS V5.5, ASA V6.0, PolyMide CoPA V5.4), Physical, Thermal and Mechanical Properties tables <https://cdn.shopify.com/s/files/1/0548/7299/7945/files/PolyLite_ABS_TDS_EN_V5.4.pdf>

### `manufacturing.fdm_part_mass_estimate`: 3D printed part: estimated plastic used, mass and filament length (shells + infill %)

Formula: `V_shell = min(A_s * t_shell, V)`; `V_core = V - V_shell`; `V_dep = V_shell + f_infill * V_core  (infill % refers to the interior volume)  [1]`; `m = rho * V_dep  [3]`; `L = V_dep / (pi*d^2/4)`

Ran 4 times (stages: housing). Last result: deposited_volume = 33.402 cm^3, mass = 41.418 g, filament_length = 13.887 m, shell_volume = 25.649 cm^3.

Sources: OrcaSlicer wiki, Strength settings - Infill (web page), accessed 2026, sparse infill density 'is usually calculated as a percentage of the total infill volume, not the total print volume'; not all patterns interpret density the same way <https://github.com/SoftFever/OrcaSlicer/wiki/strength_settings_infill>; Slic3r Manual, Print settings (web page), accessed 2026, fill density from 0 % to 100 % <https://manual.slic3r.org/expert-mode/print-settings>; BIPM, The International System of Units (SI Brochure), 9th ed. (2019), Table 5 (mass density kg/m^3: mass = density x volume) <https://www.bipm.org/en/publications/si-brochure>

## Every run, in order

| # | stage | calculator | inputs | key outputs |
|---|---|---|---|---|
| 1 | selection | `dynamics_vibration.mass_moment_of_inertia` | shape=solid_cylinder_axis, mass=0.596 kg, radius=0.06 m, length=0.05 m | inertia=0.0010728 kg*m^2, radius_of_gyration=0.042426 m, mass=0.596 kg, volume=0.00056549 m^3 |
| 2 | selection | `dynamics_vibration.torque_from_force` | force=0.058447634 N, lever_arm=0.036 m, angle=90 deg | torque=0.0021041 N*m |
| 3 | selection | `power_motors.motor_acceleration_torque` | load_inertia=0.0010727999999999998 kg*m^2, speed_change=3.1415926535897927 rad/s, accel_time=0.5 s, friction_torque=0.002104114824 N*m | angular_acceleration=6.2832 rad/s^2, total_inertia=0.0010728 kg*m^2, acceleration_torque=0.0067406 N*m, torque_accelerating=0.0088447 N*m |
| 4 | selection | `optics_cameras.camera_fov` | focal_length=4.74 mm, sensor_width=6.4512 mm, sensor_height=3.6287999999999996 mm | horizontal_fov=68.471 deg, vertical_fov=41.892 deg, diagonal_fov=75.964 deg, sensor_diagonal=7.4018 mm |
| 5 | selection | `optics_cameras.ground_sample_distance` | focal_length=4.74 mm, distance=0.1698082010582011 m, image_width_px=4608, image_height_px=2592, pixel_pitch=1.4 um | gsd=0.048754 mm, footprint_width=0.22466 m, footprint_height=0.12637 m, pixel_pitch_used=1.4 um |
| 6 | selection | `optics_cameras.camera_fov` | focal_length=2.75 mm, sensor_width=6.4512 mm, sensor_height=3.6287999999999996 mm | horizontal_fov=99.101 deg, vertical_fov=66.832 deg, diagonal_fov=106.77 deg, sensor_diagonal=7.4018 mm |
| 7 | selection | `optics_cameras.ground_sample_distance` | focal_length=2.75 mm, distance=0.09851741622574957 m, image_width_px=4608, image_height_px=2592, pixel_pitch=1.4 um | gsd=0.048754 mm, footprint_width=0.22466 m, footprint_height=0.12637 m, pixel_pitch_used=1.4 um |
| 8 | housing | `materials.filament_properties` | material=pla_bambu_basic | name=Bambu Lab PLA Basic (TDS V2.0), density=1240 kg/m^3, tensile_modulus_xy=2680 MPa, tensile_strength_xy=39 MPa |
| 9 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=91.501180 cm^3, surface_area=766.374296 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2400 g/cm^3 | deposited_volume=91.501 cm^3, mass=113.46 g, filament_length=38.042 m, shell_volume=91.501 cm^3 |
| 10 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=43.984624 cm^3, surface_area=311.190955 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2400 g/cm^3 | deposited_volume=39.003 cm^3, mass=48.364 g, filament_length=16.216 m, shell_volume=37.343 cm^3 |
| 11 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=36.935925 cm^3, surface_area=249.790550 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2400 g/cm^3 | deposited_volume=31.715 cm^3, mass=39.327 g, filament_length=13.186 m, shell_volume=29.975 cm^3 |
| 12 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=56.660586 cm^3, surface_area=213.740017 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2400 g/cm^3 | deposited_volume=33.402 cm^3, mass=41.418 g, filament_length=13.887 m, shell_volume=25.649 cm^3 |