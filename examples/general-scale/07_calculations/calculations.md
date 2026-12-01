# Calculations

This run made 16 engcalc calculations with 5 calculators. The first part says what each calculator does, its formula, its sources and its last result in this run. The second part lists every run in order with its inputs and outputs.

## What each calculator does

### `units_constants_math.evaluate_expression`: Evaluate a math expression with units (safe calculator: no arithmetic by the model)

Formula: `value = expression evaluated in IEEE 754 binary64 arithmetic on SI magnitudes, with dimensions tracked through every operation`; `trigonometric functions take radians (or an angle quantity such as [30 deg]); sind/cosd/tand take degrees; asin/acos/atan/atan2 return angles`; `deg(x) = x * 180/pi: x in radians (or an angle quantity) -> the NUMBER of degrees; rad(x) = x * pi/180: a number of degrees -> an angle in radians (as math.degrees / math.radians in the numeric solvers)  [1]`

Ran 9 times (stages: selection). Last result: value = 0.3837209302, unit = g, result = 0.3837209302 g, si_value = 0.000383720930233.

Sources: ISO 80000-2:2019, Quantities and units - Part 2: Mathematics, Clauses 2-6 (arithmetic operations, elementary functions, exponential, logarithmic, circular and hyperbolic functions); IEEE Std 754-2019, IEEE Standard for Floating-Point Arithmetic (2019), Clause 5 (operations) - binary64 arithmetic with round-to-nearest-even; BIPM, The International System of Units (SI Brochure), 9th ed. (2019), Sec. 2.3.4 and 5.4 (quantity calculus: quantity = numerical value x unit) <https://www.bipm.org/en/publications/si-brochure>

### `materials.filament_properties`: 3D-printing filament properties (PLA, PETG, ABS, ASA, PC, TPU, nylon): X-Y and Z strength

Formula: `values = row(materials.fdm_filaments, material)`; `density [kg/m^3] = density [g/cm^3] * 1000`; `z_to_xy_strength_ratio = tensile_strength_z / tensile_strength_xy`

Ran 1 time (stages: housing). Last result: name = Bambu Lab PLA Basic (TDS V2.0), density = 1240 kg/m^3, tensile_modulus_xy = 2680 MPa, tensile_strength_xy = 39 MPa.

Sources: Bambu Lab, Bambu Filament Technical Data Sheets (PLA Basic V2.0, PETG Basic V2.0, PC V3.0, TPU 95A V3.0, PAHT-CF V2.0), Physical and Mechanical Properties tables <https://cdn.shopify.com/s/files/1/0380/5149/files/Bambu_PLA_Basic_Technical_Data_Sheet.pdf>; Polymaker, Technical Data Sheets (PolyLite ABS V5.5, ASA V6.0, PolyMide CoPA V5.4), Physical, Thermal and Mechanical Properties tables <https://cdn.shopify.com/s/files/1/0548/7299/7945/files/PolyLite_ABS_TDS_EN_V5.4.pdf>

### `mechanics_solids.section_rectangle`: Section properties of a solid rectangle (A, I, S, Z, r, torsion J)

Formula: `A = b h`; `I_x = b h^3 / 12, I_y = h b^3 / 12`; `S = I / c with c = half depth`; `Z_x = b h^2 / 4  [2]`; `r = sqrt(I / A)`; `J = a c^3 [1/3 - 0.21 (c/a) (1 - (c/a)^4 / 12)]  (a = longer side, c = shorter side)  [3]`

Ran 1 time (stages: housing). Last result: area = 0.00072 m^2, i_x = 9.6e-10 m^4, i_y = 1.944e-6 m^4, s_x = 4.8e-7 m^3.

Sources: J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013), App. E (properties of plane areas) and App. D / Ch. 12 (centroids, moments of inertia, parallel-axis theorem I = I_c + A d^2); J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013), Ch. 6 (inelastic bending: plastic modulus Z, rectangle Z = b h^2 / 4, circle Z = d^3 / 6, doubly symmetric I-section); W. C. Young, R. G. Budynas, A. M. Sadegh, Roark's Formulas for Stress and Strain, 8th ed., McGraw-Hill (2012), Table 10.7 (formulas for torsional properties and stresses in thick-walled sections), case 4 (solid rectangular section)

### `mechanics_solids.bending_stress`: Bending (flexure) stress sigma = M c / I = M / S

Formula: `sigma = M c / I = M / S`

Ran 1 time (stages: housing). Last result: stress = 6.8953e6 Pa, section_modulus_used = 4.8e-7 m^3.

Sources: J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013), Ch. 5 (normal stresses in beams, flexure formula sigma = M y / I, section modulus S = I / c)

### `manufacturing.fdm_part_mass_estimate`: 3D printed part: estimated plastic used, mass and filament length (shells + infill %)

Formula: `V_shell = min(A_s * t_shell, V)`; `V_core = V - V_shell`; `V_dep = V_shell + f_infill * V_core  (infill % refers to the interior volume)  [1]`; `m = rho * V_dep  [3]`; `L = V_dep / (pi*d^2/4)`

Ran 4 times (stages: housing). Last result: deposited_volume = 94.556 cm^3, mass = 117.25 g, filament_length = 39.312 m, shell_volume = 81.794 cm^3.

Sources: OrcaSlicer wiki, Strength settings - Infill (web page), accessed 2026, sparse infill density 'is usually calculated as a percentage of the total infill volume, not the total print volume'; not all patterns interpret density the same way <https://github.com/SoftFever/OrcaSlicer/wiki/strength_settings_infill>; Slic3r Manual, Print settings (web page), accessed 2026, fill density from 0 % to 100 % <https://manual.slic3r.org/expert-mode/print-settings>; BIPM, The International System of Units (SI Brochure), 9th ed. (2019), Table 5 (mass density kg/m^3: mass = density x volume) <https://www.bipm.org/en/publications/si-brochure>

## Every run, in order

| # | stage | calculator | inputs | key outputs |
|---|---|---|---|---|
| 1 | selection | `units_constants_math.evaluate_expression` | expression=capacity * 6.6 * noise_rms / (sensitivity * excitation), variables=['capacity = 5000.0 g', 'noise_rms = 0.05 uV', 'sensitivity = 2.0 mV/V', 'excitation = 4.3 V'], result_unit=g | value=0.1918604651, unit=g, result=0.1918604651 g, si_value=0.000191860465116 |
| 2 | selection | `units_constants_math.evaluate_expression` | expression=capacity * 6.6 * noise_rms / (sensitivity * excitation), variables=['capacity = 5000.0 g', 'noise_rms = 0.05 uV', 'sensitivity = 1.0 mV/V', 'excitation = 4.3 V'], result_unit=g | value=0.3837209302, unit=g, result=0.3837209302 g, si_value=0.000383720930233 |
| 3 | selection | `units_constants_math.evaluate_expression` | expression=capacity * 6.6 * noise_rms / (sensitivity * excitation), variables=['capacity = 5000.0 g', 'noise_rms = 0.05 uV', 'sensitivity = 1.0 mV/V', 'excitation = 4.3 V'], result_unit=g | value=0.3837209302, unit=g, result=0.3837209302 g, si_value=0.000383720930233 |
| 4 | selection | `units_constants_math.evaluate_expression` | expression=capacity * 6.6 * noise_rms / (sensitivity * excitation), variables=['capacity = 5000.0 g', 'noise_rms = 0.05 uV', 'sensitivity = 1.0 mV/V', 'excitation = 4.3 V'], result_unit=g | value=0.3837209302, unit=g, result=0.3837209302 g, si_value=0.000383720930233 |
| 5 | selection | `units_constants_math.evaluate_expression` | expression=capacity * 6.6 * noise_rms / (sensitivity * excitation), variables=['capacity = 10000.0 g', 'noise_rms = 0.05 uV', 'sensitivity = 1.0 mV/V', 'excitation = 4.3 V'], result_unit=g | value=0.7674418605, unit=g, result=0.7674418605 g, si_value=0.000767441860465 |
| 6 | selection | `units_constants_math.evaluate_expression` | expression=capacity * 6.6 * noise_rms / (sensitivity * excitation), variables=['capacity = 5000.0 g', 'noise_rms = 0.05 uV', 'sensitivity = 1.0 mV/V', 'excitation = 4.3 V'], result_unit=g | value=0.3837209302, unit=g, result=0.3837209302 g, si_value=0.000383720930233 |
| 7 | selection | `units_constants_math.evaluate_expression` | expression=capacity * 6.6 * noise_rms / (sensitivity * excitation), variables=['capacity = 5000.0 g', 'noise_rms = 0.05 uV', 'sensitivity = 1.0 mV/V', 'excitation = 4.3 V'], result_unit=g | value=0.3837209302, unit=g, result=0.3837209302 g, si_value=0.000383720930233 |
| 8 | selection | `units_constants_math.evaluate_expression` | expression=capacity * 6.6 * noise_rms / (sensitivity * excitation), variables=['capacity = 5000.0 g', 'noise_rms = 0.05 uV', 'sensitivity = 2.0 mV/V', 'excitation = 4.3 V'], result_unit=g | value=0.1918604651, unit=g, result=0.1918604651 g, si_value=0.000191860465116 |
| 9 | selection | `units_constants_math.evaluate_expression` | expression=capacity * 6.6 * noise_rms / (sensitivity * excitation), variables=['capacity = 5000.0 g', 'noise_rms = 0.05 uV', 'sensitivity = 1.0 mV/V', 'excitation = 4.3 V'], result_unit=g | value=0.3837209302, unit=g, result=0.3837209302 g, si_value=0.000383720930233 |
| 10 | housing | `materials.filament_properties` | material=pla_bambu_basic | name=Bambu Lab PLA Basic (TDS V2.0), density=1240 kg/m^3, tensile_modulus_xy=2680 MPa, tensile_strength_xy=39 MPa |
| 11 | housing | `mechanics_solids.section_rectangle` | width=180.0 mm, height=4 mm | area=0.00072 m^2, i_x=9.6e-10 m^4, i_y=1.944e-6 m^4, s_x=4.8e-7 m^3 |
| 12 | housing | `mechanics_solids.bending_stress` | moment=3.3097443749999993 N*m, section_modulus=4.8e-07 m^3 | stress=6.8953e6 Pa, section_modulus_used=4.8e-7 m^3 |
| 13 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=24.963043 cm^3, surface_area=208.213486 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2400 g/cm^3 | deposited_volume=24.963 cm^3, mass=30.954 g, filament_length=10.378 m, shell_volume=24.963 cm^3 |
| 14 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=8.712751 cm^3, surface_area=81.836653 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2400 g/cm^3 | deposited_volume=8.7128 cm^3, mass=10.804 g, filament_length=3.6223 m, shell_volume=8.7128 cm^3 |
| 15 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=132.528230 cm^3, surface_area=682.870548 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2400 g/cm^3 | deposited_volume=94.59 cm^3, mass=117.29 g, filament_length=39.326 m, shell_volume=81.944 cm^3 |
| 16 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=132.842389 cm^3, surface_area=681.613911 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2400 g/cm^3 | deposited_volume=94.556 cm^3, mass=117.25 g, filament_length=39.312 m, shell_volume=81.794 cm^3 |