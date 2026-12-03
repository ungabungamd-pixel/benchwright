# Calculations

This run made 54 engcalc calculations with 5 calculators. The first part says what each calculator does, its formula, its sources and its last result in this run. The second part lists every run in order with its inputs and outputs.

## What each calculator does

### `materials.filament_properties`: 3D-printing filament properties (PLA, PETG, ABS, ASA, PC, TPU, nylon): X-Y and Z strength

Formula: `values = row(materials.fdm_filaments, material)`; `density [kg/m^3] = density [g/cm^3] * 1000`; `z_to_xy_strength_ratio = tensile_strength_z / tensile_strength_xy`

Ran 1 time (stages: housing). Last result: name = Bambu Lab PETG Basic (TDS V2.0), density = 1250 kg/m^3, tensile_modulus_xy = 1460 MPa, tensile_strength_xy = 48 MPa.

Sources: Bambu Lab, Bambu Filament Technical Data Sheets (PLA Basic V2.0, PETG Basic V2.0, PC V3.0, TPU 95A V3.0, PAHT-CF V2.0), Physical and Mechanical Properties tables <https://cdn.shopify.com/s/files/1/0380/5149/files/Bambu_PLA_Basic_Technical_Data_Sheet.pdf>; Polymaker, Technical Data Sheets (PolyLite ABS V5.5, ASA V6.0, PolyMide CoPA V5.4), Physical, Thermal and Mechanical Properties tables <https://cdn.shopify.com/s/files/1/0548/7299/7945/files/PolyLite_ABS_TDS_EN_V5.4.pdf>

### `mechanics_solids.section_rectangle`: Section properties of a solid rectangle (A, I, S, Z, r, torsion J)

Formula: `A = b h`; `I_x = b h^3 / 12, I_y = h b^3 / 12`; `S = I / c with c = half depth`; `Z_x = b h^2 / 4  [2]`; `r = sqrt(I / A)`; `J = a c^3 [1/3 - 0.21 (c/a) (1 - (c/a)^4 / 12)]  (a = longer side, c = shorter side)  [3]`

Ran 25 times (stages: housing). Last result: area = 0.00072 m^2, i_x = 1.944e-8 m^4, i_y = 9.6e-8 m^4, s_x = 2.16e-6 m^3.

Sources: J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013), App. E (properties of plane areas) and App. D / Ch. 12 (centroids, moments of inertia, parallel-axis theorem I = I_c + A d^2); J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013), Ch. 6 (inelastic bending: plastic modulus Z, rectangle Z = b h^2 / 4, circle Z = d^3 / 6, doubly symmetric I-section); W. C. Young, R. G. Budynas, A. M. Sadegh, Roark's Formulas for Stress and Strain, 8th ed., McGraw-Hill (2012), Table 10.7 (formulas for torsional properties and stresses in thick-walled sections), case 4 (solid rectangular section)

### `mechanics_solids.bending_stress`: Bending (flexure) stress sigma = M c / I = M / S

Formula: `sigma = M c / I = M / S`

Ran 25 times (stages: housing). Last result: stress = 9.5342e6 Pa, section_modulus_used = 2.16e-6 m^3.

Sources: J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013), Ch. 5 (normal stresses in beams, flexure formula sigma = M y / I, section modulus S = I / c)

### `manufacturing.fdm_part_mass_estimate`: 3D printed part: estimated plastic used, mass and filament length (shells + infill %)

Formula: `V_shell = min(A_s * t_shell, V)`; `V_core = V - V_shell`; `V_dep = V_shell + f_infill * V_core  (infill % refers to the interior volume)  [1]`; `m = rho * V_dep  [3]`; `L = V_dep / (pi*d^2/4)`

Ran 1 time (stages: housing). Last result: deposited_volume = 140.67 cm^3, mass = 175.83 g, filament_length = 58.482 m, shell_volume = 38.713 cm^3.

Sources: OrcaSlicer wiki, Strength settings - Infill (web page), accessed 2026, sparse infill density 'is usually calculated as a percentage of the total infill volume, not the total print volume'; not all patterns interpret density the same way <https://github.com/SoftFever/OrcaSlicer/wiki/strength_settings_infill>; Slic3r Manual, Print settings (web page), accessed 2026, fill density from 0 % to 100 % <https://manual.slic3r.org/expert-mode/print-settings>; BIPM, The International System of Units (SI Brochure), 9th ed. (2019), Table 5 (mass density kg/m^3: mass = density x volume) <https://www.bipm.org/en/publications/si-brochure>

### `units_constants_math.evaluate_expression`: Evaluate a math expression with units (safe calculator: no arithmetic by the model)

Formula: `value = expression evaluated in IEEE 754 binary64 arithmetic on SI magnitudes, with dimensions tracked through every operation`; `trigonometric functions take radians (or an angle quantity such as [30 deg]); sind/cosd/tand take degrees; asin/acos/atan/atan2 return angles`; `deg(x) = x * 180/pi: x in radians (or an angle quantity) -> the NUMBER of degrees; rad(x) = x * pi/180: a number of degrees -> an angle in radians (as math.degrees / math.radians in the numeric solvers)  [1]`

Ran 2 times (stages: housing). Last result: value = 82.53644882, unit = lbf/in, result = 82.53644882 lbf/in, si_value = 14454.3470741.

Sources: ISO 80000-2:2019, Quantities and units - Part 2: Mathematics, Clauses 2-6 (arithmetic operations, elementary functions, exponential, logarithmic, circular and hyperbolic functions); IEEE Std 754-2019, IEEE Standard for Floating-Point Arithmetic (2019), Clause 5 (operations) - binary64 arithmetic with round-to-nearest-even; BIPM, The International System of Units (SI Brochure), 9th ed. (2019), Sec. 2.3.4 and 5.4 (quantity calculus: quantity = numerical value x unit) <https://www.bipm.org/en/publications/si-brochure>

## Every run, in order

| # | stage | calculator | inputs | key outputs |
|---|---|---|---|---|
| 1 | housing | `materials.filament_properties` | material=petg_bambu_basic | name=Bambu Lab PETG Basic (TDS V2.0), density=1250 kg/m^3, tensile_modulus_xy=1460 MPa, tensile_strength_xy=48 MPa |
| 2 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=6 mm | area=0.00024 m^2, i_x=7.2e-10 m^4, i_y=3.2e-8 m^4, s_x=2.4e-7 m^3 |
| 3 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=2.4e-07 m^3 | stress=8.5808e7 Pa, section_modulus_used=2.4e-7 m^3 |
| 4 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=6.5 mm | area=0.00026 m^2, i_x=9.1542e-10 m^4, i_y=3.4667e-8 m^4, s_x=2.8167e-7 m^3 |
| 5 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=2.8166666666666674e-07 m^3 | stress=7.3115e7 Pa, section_modulus_used=2.8167e-7 m^3 |
| 6 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=7.0 mm | area=0.00028 m^2, i_x=1.1433e-9 m^4, i_y=3.7333e-8 m^4, s_x=3.2667e-7 m^3 |
| 7 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=3.2666666666666673e-07 m^3 | stress=6.3043e7 Pa, section_modulus_used=3.2667e-7 m^3 |
| 8 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=7.5 mm | area=0.0003 m^2, i_x=1.4062e-9 m^4, i_y=4e-8 m^4, s_x=3.75e-7 m^3 |
| 9 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=3.7499999999999996e-07 m^3 | stress=5.4917e7 Pa, section_modulus_used=3.75e-7 m^3 |
| 10 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=8.0 mm | area=0.00032 m^2, i_x=1.7067e-9 m^4, i_y=4.2667e-8 m^4, s_x=4.2667e-7 m^3 |
| 11 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=4.266666666666667e-07 m^3 | stress=4.8267e7 Pa, section_modulus_used=4.2667e-7 m^3 |
| 12 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=8.5 mm | area=0.00034 m^2, i_x=2.0471e-9 m^4, i_y=4.5333e-8 m^4, s_x=4.8167e-7 m^3 |
| 13 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=4.816666666666667e-07 m^3 | stress=4.2756e7 Pa, section_modulus_used=4.8167e-7 m^3 |
| 14 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=9.0 mm | area=0.00036 m^2, i_x=2.43e-9 m^4, i_y=4.8e-8 m^4, s_x=5.4e-7 m^3 |
| 15 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=5.400000000000001e-07 m^3 | stress=3.8137e7 Pa, section_modulus_used=5.4e-7 m^3 |
| 16 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=9.5 mm | area=0.00038 m^2, i_x=2.8579e-9 m^4, i_y=5.0667e-8 m^4, s_x=6.0167e-7 m^3 |
| 17 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=6.016666666666667e-07 m^3 | stress=3.4228e7 Pa, section_modulus_used=6.0167e-7 m^3 |
| 18 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=10.0 mm | area=0.0004 m^2, i_x=3.3333e-9 m^4, i_y=5.3333e-8 m^4, s_x=6.6667e-7 m^3 |
| 19 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=6.666666666666668e-07 m^3 | stress=3.0891e7 Pa, section_modulus_used=6.6667e-7 m^3 |
| 20 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=10.5 mm | area=0.00042 m^2, i_x=3.8588e-9 m^4, i_y=5.6e-8 m^4, s_x=7.35e-7 m^3 |
| 21 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=7.350000000000001e-07 m^3 | stress=2.8019e7 Pa, section_modulus_used=7.35e-7 m^3 |
| 22 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=11.0 mm | area=0.00044 m^2, i_x=4.4367e-9 m^4, i_y=5.8667e-8 m^4, s_x=8.0667e-7 m^3 |
| 23 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=8.066666666666665e-07 m^3 | stress=2.553e7 Pa, section_modulus_used=8.0667e-7 m^3 |
| 24 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=11.5 mm | area=0.00046 m^2, i_x=5.0696e-9 m^4, i_y=6.1333e-8 m^4, s_x=8.8167e-7 m^3 |
| 25 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=8.816666666666667e-07 m^3 | stress=2.3358e7 Pa, section_modulus_used=8.8167e-7 m^3 |
| 26 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=12.0 mm | area=0.00048 m^2, i_x=5.76e-9 m^4, i_y=6.4e-8 m^4, s_x=9.6e-7 m^3 |
| 27 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=9.6e-07 m^3 | stress=2.1452e7 Pa, section_modulus_used=9.6e-7 m^3 |
| 28 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=12.5 mm | area=0.0005 m^2, i_x=6.5104e-9 m^4, i_y=6.6667e-8 m^4, s_x=1.0417e-6 m^3 |
| 29 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=1.0416666666666667e-06 m^3 | stress=1.977e7 Pa, section_modulus_used=1.0417e-6 m^3 |
| 30 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=13.0 mm | area=0.00052 m^2, i_x=7.3233e-9 m^4, i_y=6.9333e-8 m^4, s_x=1.1267e-6 m^3 |
| 31 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=1.126666666666667e-06 m^3 | stress=1.8279e7 Pa, section_modulus_used=1.1267e-6 m^3 |
| 32 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=13.5 mm | area=0.00054 m^2, i_x=8.2012e-9 m^4, i_y=7.2e-8 m^4, s_x=1.215e-6 m^3 |
| 33 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=1.215e-06 m^3 | stress=1.695e7 Pa, section_modulus_used=1.215e-6 m^3 |
| 34 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=14.0 mm | area=0.00056 m^2, i_x=9.1467e-9 m^4, i_y=7.4667e-8 m^4, s_x=1.3067e-6 m^3 |
| 35 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=1.306666666666667e-06 m^3 | stress=1.5761e7 Pa, section_modulus_used=1.3067e-6 m^3 |
| 36 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=14.5 mm | area=0.00058 m^2, i_x=1.0162e-8 m^4, i_y=7.7333e-8 m^4, s_x=1.4017e-6 m^3 |
| 37 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=1.4016666666666669e-06 m^3 | stress=1.4692e7 Pa, section_modulus_used=1.4017e-6 m^3 |
| 38 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=15.0 mm | area=0.0006 m^2, i_x=1.125e-8 m^4, i_y=8e-8 m^4, s_x=1.5e-6 m^3 |
| 39 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=1.4999999999999998e-06 m^3 | stress=1.3729e7 Pa, section_modulus_used=1.5e-6 m^3 |
| 40 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=15.5 mm | area=0.00062 m^2, i_x=1.2413e-8 m^4, i_y=8.2667e-8 m^4, s_x=1.6017e-6 m^3 |
| 41 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=1.6016666666666666e-06 m^3 | stress=1.2858e7 Pa, section_modulus_used=1.6017e-6 m^3 |
| 42 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=16.0 mm | area=0.00064 m^2, i_x=1.3653e-8 m^4, i_y=8.5333e-8 m^4, s_x=1.7067e-6 m^3 |
| 43 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=1.7066666666666667e-06 m^3 | stress=1.2067e7 Pa, section_modulus_used=1.7067e-6 m^3 |
| 44 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=16.5 mm | area=0.00066 m^2, i_x=1.4974e-8 m^4, i_y=8.8e-8 m^4, s_x=1.815e-6 m^3 |
| 45 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=1.8150000000000002e-06 m^3 | stress=1.1347e7 Pa, section_modulus_used=1.815e-6 m^3 |
| 46 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=17.0 mm | area=0.00068 m^2, i_x=1.6377e-8 m^4, i_y=9.0667e-8 m^4, s_x=1.9267e-6 m^3 |
| 47 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=1.9266666666666667e-06 m^3 | stress=1.0689e7 Pa, section_modulus_used=1.9267e-6 m^3 |
| 48 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=17.5 mm | area=0.0007 m^2, i_x=1.7865e-8 m^4, i_y=9.3333e-8 m^4, s_x=2.0417e-6 m^3 |
| 49 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=2.0416666666666673e-06 m^3 | stress=1.0087e7 Pa, section_modulus_used=2.0417e-6 m^3 |
| 50 | housing | `mechanics_solids.section_rectangle` | width=40.0 mm, height=18.0 mm | area=0.00072 m^2, i_x=1.944e-8 m^4, i_y=9.6e-8 m^4, s_x=2.16e-6 m^3 |
| 51 | housing | `mechanics_solids.bending_stress` | moment=20.593965 N*m, section_modulus=2.1600000000000005e-06 m^3 | stress=9.5342e6 Pa, section_modulus_used=2.16e-6 m^3 |
| 52 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=140.665208 cm^3, surface_area=322.610823 cm^2, shell_thickness=1.2 mm, infill=1.0, density=1.2500 g/cm^3 | deposited_volume=140.67 cm^3, mass=175.83 g, filament_length=58.482 m, shell_volume=38.713 cm^3 |
| 53 | housing | `units_constants_math.evaluate_expression` | expression=[2850 lbf/in] * Gs**2 * (D / [1 in]), variables=['Gs = 0.42', 'D = 0.1641732283464567 in'], result_unit=lbf/in | value=82.53644882, unit=lbf/in, result=82.53644882 lbf/in, si_value=14454.3470741 |
| 54 | housing | `units_constants_math.evaluate_expression` | expression=[2850 lbf/in] * Gs**2 * (D / [1 in]), variables=['Gs = 0.42', 'D = 0.1641732283464567 in'], result_unit=lbf/in | value=82.53644882, unit=lbf/in, result=82.53644882 lbf/in, si_value=14454.3470741 |