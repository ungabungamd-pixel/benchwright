# Calculations

This run made 34 engcalc calculations with 8 calculators. The first part says what each calculator does, its formula, its sources and its last result in this run. The second part lists every run in order with its inputs and outputs.

## What each calculator does

### `optics_cameras.camera_fov`: Camera field of view (horizontal / vertical / diagonal) from focal length and sensor size

Formula: `FOV = 2 atan(d / (2 f)) for d = width, height, diagonal`; `crop = 43.267 mm / diagonal (35 mm frame 36 x 24 mm)`; `f_equiv = f * crop`

Ran 12 times (stages: selection). Last result: horizontal_fov = 109.42 deg, vertical_fov = 93.413 deg, diagonal_fov = 120.99 deg, sensor_diagonal = 4.5947 mm.

Sources: E. Hecht, Optics, 5th ed., Pearson (2017), Ch. 5 'Geometrical Optics', Sec. 5.2 'Lenses' (thin-lens / Gaussian lens equation 1/f = 1/s_o + 1/s_i, Newtonian form x_o x_i = f^2, transverse magnification M_T = -s_i/s_o, real-is-positive sign convention); S. F. Ray, Applied Photographic Optics, 3rd ed., Focal Press (2002), chapter on camera formats (35 mm full frame 24 mm x 36 mm, diagonal 43.3 mm; equivalent focal length scaled by the format diagonal)

### `optics_cameras.ground_sample_distance`: Ground sample distance (GSD, mm per pixel) and image footprint

Formula: `photo scale S = f / H (pinhole); GSD = p H / f  [1]`; `thin lens focused at D: GSD = p (D - f) / f  [2]`; `footprint = pixels x GSD`; `p = sensor_width / image_width_px when the pitch is not given`

Ran 12 times (stages: selection). Last result: gsd = 0.05164 mm, footprint_width = 0.16938 m, footprint_height = 0.12724 m, pixel_pitch_used = 1.12 um.

Sources: P. R. Wolf, B. A. Dewitt, B. E. Wilkinson, Elements of Photogrammetry with Applications in GIS, 4th ed., McGraw-Hill (2014), Ch. 6 'Vertical Photographs' (scale of a vertical photograph S = f / H' over flat terrain; ground distance = image distance / S); E. Hecht, Optics, 5th ed., Pearson (2017), Ch. 5 'Geometrical Optics', Sec. 5.2 'Lenses' (thin-lens / Gaussian lens equation 1/f = 1/s_o + 1/s_i, Newtonian form x_o x_i = f^2, transverse magnification M_T = -s_i/s_o, real-is-positive sign convention)

### `dynamics_vibration.mass_moment_of_inertia`: Mass moment of inertia of common solids (cylinder, tube, sphere, rod, block, cone, ...)

Formula: `solid cylinder (axis): I = m r^2 / 2; about central diameter: m (3 r^2 + L^2) / 12; end diameter: m (3 r^2 + 4 L^2) / 12`; `tube (axis): m (r^2 + ri^2) / 2; central diameter: m (3 (r^2 + ri^2) + L^2) / 12`; `thin hoop: m r^2 (axis), m r^2 / 2 (diameter); thin disk (diameter): m r^2 / 4`; `solid sphere: 2/5 m r^2; thick shell: 2/5 m (r^5 - ri^5) / (r^3 - ri^3); thin shell: 2/3 m r^2`; `hemisphere: 2/5 m r^2 (axis), 83/320 m r^2 (transverse through G)`; `slender rod: m L^2 / 12 (centre), m L^2 / 3 (end)`; `block a x b x c: m (a^2 + b^2) / 12 (centroid, axis || c), m (a^2 + b^2) / 3 (along a c-edge)`; `solid cone: 3/10 m r^2 (axis), 3/80 m (4 r^2 + h^2) (transverse through G), 3/5 m (r^2/4 + h^2) (transverse through apex)`; `m = rho V when the density is given`; `k = sqrt(I / m)`

Ran 1 time (stages: selection). Last result: inertia = 0.0023505 kg*m^2, radius_of_gyration = 0.045962 m, mass = 1.1127 kg, volume = 0.0013273 m^3.

Sources: R. C. Hibbeler, Engineering Mechanics: Dynamics, 14th ed., Pearson (2016), inside back cover table 'Center of gravity and mass moment of inertia of homogeneous solids'; D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014), Ch. 10, Sec. 10-5, Table 10-2 (some rotational inertias); R. C. Hibbeler, Engineering Mechanics: Dynamics, 14th ed., Pearson (2016), Ch. 17, Sec. 17.1, Eq. 17-4 (parallel-axis theorem I = I_G + m d^2) and Eq. 17-5 (radius of gyration k = sqrt(I/m))

### `dynamics_vibration.torque_from_force`: Torque (moment) of a force on a lever arm tau = r F sin(angle)

Formula: `tau = r F sin(phi)`

Ran 1 time (stages: selection). Last result: torque = 0.0042555 N*m.

Sources: D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014), Ch. 10, Sec. 10-6, Eq. 10-41 (torque tau = r F sin phi)

### `power_motors.motor_acceleration_torque`: Torque to accelerate an inertia (plus friction): accelerating and braking torque

Formula: `alpha = d_omega / t  [1]`; `T_acc = J alpha  [1]`; `T_up = T_f + J alpha`; `T_down = T_f - J alpha`

Ran 1 time (stages: selection). Last result: angular_acceleration = 0.62832 rad/s^2, total_inertia = 0.0023505 kg*m^2, acceleration_torque = 0.0014769 N*m, torque_accelerating = 0.0057324 N*m.

Sources: D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014), Ch. 10, Module 10-1 (angular velocity), Module 10-3 (v = omega r), Module 10-4 (rotational kinetic energy), Module 10-6 (torque), Module 10-7 (Newton's second law for rotation, tau = I alpha), Table 10-2 (rotational inertias); maxon motor ag, maxon DC motor and maxon EC motor: Key information, maxon catalogue, May 2009 edition, p. 39 (acceleration at constant current/torque with load inertia; mechanical time constant; multipole EC motors need 6 x pole pairs commutation steps per revolution); maxon motor ag, maxon DC motor and maxon EC motor: Key information, maxon catalogue, May 2009 edition, pp. 42-43 'Example for motor/gear selection' (JL = 130000 gcm^2, friction 300 mNm, 60 rpm cycle: 463/300/137/0 mNm; gear >= 0.28 Nm continuous, 0.46 Nm intermittent; 84:1 gear, efficiency 59 %; winding kn = 689 rpm/V, kM = 13.9 mNm/A)

### `materials.filament_properties`: 3D-printing filament properties (PLA, PETG, ABS, ASA, PC, TPU, nylon): X-Y and Z strength

Formula: `values = row(materials.fdm_filaments, material)`; `density [kg/m^3] = density [g/cm^3] * 1000`; `z_to_xy_strength_ratio = tensile_strength_z / tensile_strength_xy`

Ran 2 times (stages: housing, review). Last result: name = Bambu Lab PETG Basic (TDS V2.0), density = 1250 kg/m^3, tensile_modulus_xy = 1460 MPa, tensile_strength_xy = 48 MPa.

Sources: Bambu Lab, Bambu Filament Technical Data Sheets (PLA Basic V2.0, PETG Basic V2.0, PC V3.0, TPU 95A V3.0, PAHT-CF V2.0), Physical and Mechanical Properties tables <https://cdn.shopify.com/s/files/1/0380/5149/files/Bambu_PLA_Basic_Technical_Data_Sheet.pdf>; Polymaker, Technical Data Sheets (PolyLite ABS V5.5, ASA V6.0, PolyMide CoPA V5.4), Physical, Thermal and Mechanical Properties tables <https://cdn.shopify.com/s/files/1/0548/7299/7945/files/PolyLite_ABS_TDS_EN_V5.4.pdf>

### `manufacturing.fdm_part_mass_estimate`: 3D printed part: estimated plastic used, mass and filament length (shells + infill %)

Formula: `V_shell = min(A_s * t_shell, V)`; `V_core = V - V_shell`; `V_dep = V_shell + f_infill * V_core  (infill % refers to the interior volume)  [1]`; `m = rho * V_dep  [3]`; `L = V_dep / (pi*d^2/4)`

Ran 4 times (stages: housing). Last result: deposited_volume = 25.176 cm^3, mass = 31.47 g, filament_length = 10.467 m, shell_volume = 18.992 cm^3.

Sources: OrcaSlicer wiki, Strength settings - Infill (web page), accessed 2026, sparse infill density 'is usually calculated as a percentage of the total infill volume, not the total print volume'; not all patterns interpret density the same way <https://github.com/SoftFever/OrcaSlicer/wiki/strength_settings_infill>; Slic3r Manual, Print settings (web page), accessed 2026, fill density from 0 % to 100 % <https://manual.slic3r.org/expert-mode/print-settings>; BIPM, The International System of Units (SI Brochure), 9th ed. (2019), Table 5 (mass density kg/m^3: mass = density x volume) <https://www.bipm.org/en/publications/si-brochure>

### `dynamics_vibration.beam_point_mass_frequency`: Natural frequency of a beam carrying a point mass (cantilever, simply supported, fixed)

Formula: `cantilever: k = 3 E I / L^3, m_eff = M + 33/140 m_b`; `simply supported (mid-span): k = 48 E I / L^3, m_eff = M + 17/35 m_b`; `clamped-clamped (mid-span): k = 192 E I / L^3, m_eff = M + 13/35 m_b`; `omega_n = sqrt(k / m_eff)`

Ran 1 time (stages: review). Last result: stiffness = 3532.1 N/m, effective_mass = 0.22362 kg, omega_n = 125.68 rad/s, natural_frequency = 20.002 Hz.

Sources: S. S. Rao, Mechanical Vibrations, 5th ed. (SI), Pearson Prentice Hall (2011), Sec. 2.5 (Rayleigh's energy method: effect of the mass of the spring / beam; cantilever with tip mass, effective beam mass 0.23 m); S. S. Rao, Mechanical Vibrations, 5th ed. (SI), Pearson Prentice Hall (2011), Sec. 1.7 (spring elements: equivalent stiffness of beams, rods and shafts); J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013), Appendix H, Tables H-1 and H-2 (deflections and slopes of cantilever and simple beams)

## Every run, in order

| # | stage | calculator | inputs | key outputs |
|---|---|---|---|---|
| 1 | selection | `optics_cameras.camera_fov` | focal_length=2.75 mm, sensor_width=6.4512 mm, sensor_height=3.6287999999999996 mm | horizontal_fov=99.101 deg, vertical_fov=66.832 deg, diagonal_fov=106.77 deg, sensor_diagonal=7.4018 mm |
| 2 | selection | `optics_cameras.ground_sample_distance` | focal_length=2.75 mm, distance=0.09851741622574957 m, image_width_px=4608.0, image_height_px=2592.0, pixel_pitch=1.4 um | gsd=0.048754 mm, footprint_width=0.22466 m, footprint_height=0.12637 m, pixel_pitch_used=1.4 um |
| 3 | selection | `optics_cameras.camera_fov` | focal_length=2.75 mm, sensor_width=6.4512 mm, sensor_height=3.6287999999999996 mm | horizontal_fov=99.101 deg, vertical_fov=66.832 deg, diagonal_fov=106.77 deg, sensor_diagonal=7.4018 mm |
| 4 | selection | `optics_cameras.ground_sample_distance` | focal_length=2.75 mm, distance=0.09851741622574957 m, image_width_px=4608.0, image_height_px=2592.0, pixel_pitch=1.4 um | gsd=0.048754 mm, footprint_width=0.22466 m, footprint_height=0.12637 m, pixel_pitch_used=1.4 um |
| 5 | selection | `optics_cameras.camera_fov` | focal_length=1.3 mm, sensor_width=3.6736000000000004 mm, sensor_height=2.7596800000000004 mm | horizontal_fov=109.42 deg, vertical_fov=93.413 deg, diagonal_fov=120.99 deg, sensor_diagonal=4.5947 mm |
| 6 | selection | `optics_cameras.ground_sample_distance` | focal_length=1.3 mm, distance=0.06123898423005566 m, image_width_px=3280.0, image_height_px=2464.0, pixel_pitch=1.12 um | gsd=0.05164 mm, footprint_width=0.16938 m, footprint_height=0.12724 m, pixel_pitch_used=1.12 um |
| 7 | selection | `optics_cameras.camera_fov` | focal_length=1.8 mm, sensor_width=3.6736000000000004 mm, sensor_height=2.7596800000000004 mm | horizontal_fov=91.159 deg, vertical_fov=74.946 deg, diagonal_fov=103.84 deg, sensor_diagonal=4.5947 mm |
| 8 | selection | `optics_cameras.ground_sample_distance` | focal_length=1.8 mm, distance=0.08479243970315398 m, image_width_px=3280.0, image_height_px=2464.0, pixel_pitch=1.12 um | gsd=0.05164 mm, footprint_width=0.16938 m, footprint_height=0.12724 m, pixel_pitch_used=1.12 um |
| 9 | selection | `optics_cameras.camera_fov` | focal_length=0.76 mm, sensor_width=3.6736000000000004 mm, sensor_height=2.7596800000000004 mm | horizontal_fov=135.04 deg, vertical_fov=122.31 deg, diagonal_fov=143.39 deg, sensor_diagonal=4.5947 mm |
| 10 | selection | `optics_cameras.ground_sample_distance` | focal_length=0.76 mm, distance=0.03580125231910945 m, image_width_px=3280.0, image_height_px=2464.0, pixel_pitch=1.12 um | gsd=0.05164 mm, footprint_width=0.16938 m, footprint_height=0.12724 m, pixel_pitch_used=1.12 um |
| 11 | selection | `optics_cameras.camera_fov` | focal_length=2.8 mm, sensor_width=3.6736000000000004 mm, sensor_height=2.7596800000000004 mm | horizontal_fov=66.53 deg, vertical_fov=52.468 deg, diagonal_fov=78.736 deg, sensor_diagonal=4.5947 mm |
| 12 | selection | `optics_cameras.ground_sample_distance` | focal_length=2.8 mm, distance=0.13189935064935063 m, image_width_px=3280.0, image_height_px=2464.0, pixel_pitch=1.12 um | gsd=0.05164 mm, footprint_width=0.16938 m, footprint_height=0.12724 m, pixel_pitch_used=1.12 um |
| 13 | selection | `optics_cameras.camera_fov` | focal_length=1.8 mm, sensor_width=3.6736000000000004 mm, sensor_height=2.7596800000000004 mm | horizontal_fov=91.159 deg, vertical_fov=74.946 deg, diagonal_fov=103.84 deg, sensor_diagonal=4.5947 mm |
| 14 | selection | `optics_cameras.ground_sample_distance` | focal_length=1.8 mm, distance=0.08479243970315398 m, image_width_px=3280.0, image_height_px=2464.0, pixel_pitch=1.12 um | gsd=0.05164 mm, footprint_width=0.16938 m, footprint_height=0.12724 m, pixel_pitch_used=1.12 um |
| 15 | selection | `optics_cameras.camera_fov` | focal_length=4.0 mm, sensor_width=3.6736000000000004 mm, sensor_height=2.7596800000000004 mm | horizontal_fov=49.329 deg, vertical_fov=38.065 deg, diagonal_fov=59.741 deg, sensor_diagonal=4.5947 mm |
| 16 | selection | `optics_cameras.ground_sample_distance` | focal_length=4.0 mm, distance=0.18842764378478663 m, image_width_px=3280.0, image_height_px=2464.0, pixel_pitch=1.12 um | gsd=0.05164 mm, footprint_width=0.16938 m, footprint_height=0.12724 m, pixel_pitch_used=1.12 um |
| 17 | selection | `optics_cameras.camera_fov` | focal_length=3.04 mm, sensor_width=3.6736000000000004 mm, sensor_height=2.7596800000000004 mm | horizontal_fov=62.282 deg, vertical_fov=48.826 deg, diagonal_fov=74.157 deg, sensor_diagonal=4.5947 mm |
| 18 | selection | `optics_cameras.ground_sample_distance` | focal_length=3.04 mm, distance=0.2 m, image_width_px=3280.0, image_height_px=2464.0, pixel_pitch=1.12 um | gsd=0.072564 mm, footprint_width=0.23801 m, footprint_height=0.1788 m, pixel_pitch_used=1.12 um |
| 19 | selection | `optics_cameras.camera_fov` | focal_length=3.04 mm, sensor_width=3.6736000000000004 mm, sensor_height=2.7596800000000004 mm | horizontal_fov=62.282 deg, vertical_fov=48.826 deg, diagonal_fov=74.157 deg, sensor_diagonal=4.5947 mm |
| 20 | selection | `optics_cameras.ground_sample_distance` | focal_length=3.04 mm, distance=0.14320500927643787 m, image_width_px=3280.0, image_height_px=2464.0, pixel_pitch=1.12 um | gsd=0.05164 mm, footprint_width=0.16938 m, footprint_height=0.12724 m, pixel_pitch_used=1.12 um |
| 21 | selection | `optics_cameras.camera_fov` | focal_length=3.04 mm, sensor_width=3.6736000000000004 mm, sensor_height=2.7596800000000004 mm | horizontal_fov=62.282 deg, vertical_fov=48.826 deg, diagonal_fov=74.157 deg, sensor_diagonal=4.5947 mm |
| 22 | selection | `optics_cameras.ground_sample_distance` | focal_length=3.04 mm, distance=0.14320500927643787 m, image_width_px=3280.0, image_height_px=2464.0, pixel_pitch=1.12 um | gsd=0.05164 mm, footprint_width=0.16938 m, footprint_height=0.12724 m, pixel_pitch_used=1.12 um |
| 23 | selection | `optics_cameras.camera_fov` | focal_length=1.3 mm, sensor_width=3.6736000000000004 mm, sensor_height=2.7596800000000004 mm | horizontal_fov=109.42 deg, vertical_fov=93.413 deg, diagonal_fov=120.99 deg, sensor_diagonal=4.5947 mm |
| 24 | selection | `optics_cameras.ground_sample_distance` | focal_length=1.3 mm, distance=0.06123898423005566 m, image_width_px=3280.0, image_height_px=2464.0, pixel_pitch=1.12 um | gsd=0.05164 mm, footprint_width=0.16938 m, footprint_height=0.12724 m, pixel_pitch_used=1.12 um |
| 25 | selection | `dynamics_vibration.mass_moment_of_inertia` | shape=solid_cylinder_axis, mass=1.1126666666666667 kg, radius=0.065 m, length=0.1 m | inertia=0.0023505 kg*m^2, radius_of_gyration=0.045962 m, mass=1.1127 kg, volume=0.0013273 m^3 |
| 26 | selection | `dynamics_vibration.torque_from_force` | force=0.10911532566666667 N, lever_arm=0.039 m, angle=90 deg | torque=0.0042555 N*m |
| 27 | selection | `power_motors.motor_acceleration_torque` | load_inertia=0.0023505083333333334 kg*m^2, speed_change=0.3141592653589793 rad/s, accel_time=0.5 s, friction_torque=0.004255497701 N*m | angular_acceleration=0.62832 rad/s^2, total_inertia=0.0023505 kg*m^2, acceleration_torque=0.0014769 N*m, torque_accelerating=0.0057324 N*m |
| 28 | housing | `materials.filament_properties` | material=petg_bambu_basic | name=Bambu Lab PETG Basic (TDS V2.0), density=1250 kg/m^3, tensile_modulus_xy=1460 MPa, tensile_strength_xy=48 MPa |
| 29 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=119.879089 cm^3, surface_area=1005.961347 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2500 g/cm^3 | deposited_volume=119.88 cm^3, mass=149.85 g, filament_length=49.84 m, shell_volume=119.88 cm^3 |
| 30 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=83.949016 cm^3, surface_area=565.275884 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2500 g/cm^3 | deposited_volume=71.862 cm^3, mass=89.828 g, filament_length=29.877 m, shell_volume=67.833 cm^3 |
| 31 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=42.571722 cm^3, surface_area=289.277852 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2500 g/cm^3 | deposited_volume=36.678 cm^3, mass=45.847 g, filament_length=15.249 m, shell_volume=34.713 cm^3 |
| 32 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=43.728250 cm^3, surface_area=158.267402 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2500 g/cm^3 | deposited_volume=25.176 cm^3, mass=31.47 g, filament_length=10.467 m, shell_volume=18.992 cm^3 |
| 33 | review | `materials.filament_properties` | material=petg_bambu_basic | name=Bambu Lab PETG Basic (TDS V2.0), density=1250 kg/m^3, tensile_modulus_xy=1460 MPa, tensile_strength_xy=48 MPa |
| 34 | review | `dynamics_vibration.beam_point_mass_frequency` | support=simply_supported_center_mass, youngs_modulus=1460.0 MPa, second_moment=347.88693333333345 mm^4, length=190.4 mm, point_mass=0.18 kg, beam_mass=0.08979999999999999 kg | stiffness=3532.1 N/m, effective_mass=0.22362 kg, omega_n=125.68 rad/s, natural_frequency=20.002 Hz |