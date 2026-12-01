# Calculations

This run made 79 engcalc calculations with 11 calculators. The first part says what each calculator does, its formula, its sources and its last result in this run. The second part lists every run in order with its inputs and outputs.

## What each calculator does

### `units_constants_math.solid_sphere`: Sphere or spherical shell: volume, surface area

Formula: `V = pi D^3 / 6`; `S = pi D^2`

Ran 1 time (stages: selection). Last result: volume = 4.5247e-7 m^3, surface_area = 0.00028502 m^2, enclosed_volume = 0 m^3.

Sources: D. Zwillinger (ed.), CRC Standard Mathematical Tables and Formulae, 31st ed., Chapman & Hall/CRC (2003), Ch. 4 (Geometry): solids - prisms, cylinders, cones and frusta, pyramids, spheres, spherical caps, ellipsoids, tori

### `units_constants_math.evaluate_expression`: Evaluate a math expression with units (safe calculator: no arithmetic by the model)

Formula: `value = expression evaluated in IEEE 754 binary64 arithmetic on SI magnitudes, with dimensions tracked through every operation`; `trigonometric functions take radians (or an angle quantity such as [30 deg]); sind/cosd/tand take degrees; asin/acos/atan/atan2 return angles`; `deg(x) = x * 180/pi: x in radians (or an angle quantity) -> the NUMBER of degrees; rad(x) = x * pi/180: a number of degrees -> an angle in radians (as math.degrees / math.radians in the numeric solvers)  [1]`

Ran 43 times (stages: selection). Last result: value = 37929.66374, unit = 1, result = 37929.66374, si_value = 37929.663742.

Sources: ISO 80000-2:2019, Quantities and units - Part 2: Mathematics, Clauses 2-6 (arithmetic operations, elementary functions, exponential, logarithmic, circular and hyperbolic functions); IEEE Std 754-2019, IEEE Standard for Floating-Point Arithmetic (2019), Clause 5 (operations) - binary64 arithmetic with round-to-nearest-even; BIPM, The International System of Units (SI Brochure), 9th ed. (2019), Sec. 2.3.4 and 5.4 (quantity calculus: quantity = numerical value x unit) <https://www.bipm.org/en/publications/si-brochure>

### `dynamics_vibration.kinetic_energy`: Translational kinetic energy KE = m v^2 / 2 (give any two of energy, mass, speed)

Formula: `KE = m v^2 / 2`; `v = sqrt(2 KE / m)`; `m = 2 KE / v^2`

Ran 22 times (stages: selection). Last result: energy = 6.4912 J, mass = 0.003552 kg, speed = 60.456 m/s.

Sources: D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014), Ch. 7, Sec. 7-1, Eq. 7-1 (kinetic energy K = m v^2 / 2)

### `dynamics_vibration.projectile_motion`: Projectile: range, flight time, max height, impact speed/angle (launch height allowed)

Formula: `x = v0 cos(theta) t ; y = h0 + v0 sin(theta) t - g t^2 / 2`; `t_flight = (v0 sin(theta) + sqrt(v0^2 sin^2(theta) + 2 g h0)) / g`; `R = v0 cos(theta) t_flight  (= v0^2 sin(2 theta) / g when h0 = 0)`; `H = h0 + v0^2 sin^2(theta) / (2 g)`; `v_impact = sqrt(v0^2 + 2 g h0)`

Ran 1 time (stages: selection). Last result: range = 374.19 m, time_of_flight = 8.7533 s, apex_height = 94.675 m, apex_rise = 93.175 m.

Sources: D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014), Ch. 4, Sec. 4-6, Eqs. 4-21 to 4-26 (projectile motion, trajectory, horizontal range); R. A. Serway, J. W. Jewett Jr., Physics for Scientists and Engineers, 9th ed., Brooks/Cole Cengage Learning (2014), Sec. 4.3, Eqs. 4.12 and 4.13 (projectile maximum height and horizontal range)

### `table:thermal.air_1atm`

Ran 1 time (stages: selection). Last result: rho = 1.1934 kg/m^3, cp = 1006.9 J/(kg*K), mu = 1.8117e-5 Pa*s, nu = 1.528e-5 m^2/s.

Sources: F. P. Incropera, D. P. DeWitt, T. L. Bergman, A. S. Lavine, Fundamentals of Heat and Mass Transfer, 7th ed., John Wiley & Sons (2011), Appendix A, Table A.4 (air, 250 K); F. P. Incropera, D. P. DeWitt, T. L. Bergman, A. S. Lavine, Fundamentals of Heat and Mass Transfer, 7th ed., John Wiley & Sons (2011), Appendix A, Table A.4 (air, 300 K)

### `fluids.sphere_drag_coefficient`: Drag coefficient of a sphere vs Reynolds number (Stokes, Schiller-Naumann, White)

Formula: `stokes: C_D = 24 / Re  [1]`; `schiller_naumann: C_D = (24/Re)(1 + 0.15 Re^0.687)  [2]`; `white: C_D = 24/Re + 6/(1 + sqrt(Re)) + 0.4  [3]`

Ran 1 time (stages: selection). Last result: drag_coefficient = 0.43128.

Sources: G. G. Stokes, On the effect of the internal friction of fluids on the motion of pendulums, Trans. Cambridge Philosophical Society 9, 8-106 (1851), Stokes drag on a sphere in creeping flow: F = 3 pi mu V d, C_D = 24/Re (Re < ~1); R. Clift, J. R. Grace, M. E. Weber, Bubbles, Drops, and Particles, Academic Press (1978), Ch. 5, Table 5.2: Schiller-Naumann (1933) C_D = (24/Re)(1 + 0.15 Re^0.687), Re < 800; F. M. White, Viscous Fluid Flow, 3rd ed., McGraw-Hill (2006), Ch. 3 (flow past a sphere): curve fit C_D ~ 24/Re + 6/(1 + Re^0.5) + 0.4, 0 <= Re <= 2e5, about +/-10%

### `units_constants_math.ode_solve`: Solve ODEs dy/dt = f(t, y) (initial-value problem, system, classical Runge-Kutta 4)

Formula: `k1 = f(t, y), k2 = f(t + h/2, y + h k1/2), k3 = f(t + h/2, y + h k2/2), k4 = f(t + h, y + h k3); y <- y + h (k1 + 2 k2 + 2 k3 + k4)/6  [1]`; `error estimate: repeat with 2N steps, err = (y_2N - y_N) / 15 (Richardson, order 4)`

Ran 4 times (stages: selection). Last result: y_final = [206.4628785, -139.3846965, 6.840159934, -40.06111726], error_estimate = [1.54e-11, 3.03e-11, -9.18e-15, -8.32e-13], t_samples = [0, 0.10718351, 0.21436702, 0.32155054, 0.42873405, 0.53591756, 0.64310107, 0.75028458, 0.8574681, 0.96465161, 1.0718351, 1.1790186, ... (101 items)], first_variable_samples = [0, 4.50730833, 8.872730347, 13.10658258, 17.21815087, 21.21582128, 25.1071905, 28.89915957, 32.59801364, 36.20949035, 39.73883849, 43.1908687, ... (101 items)].

Sources: R. L. Burden, J. D. Faires, Numerical Analysis, 9th ed., Brooks/Cole, Cengage Learning (2011), Sec. 5.4 (Runge-Kutta method of order four, Algorithm 5.2) and Sec. 5.9 (higher-order equations and systems of differential equations)

### `materials.filament_properties`: 3D-printing filament properties (PLA, PETG, ABS, ASA, PC, TPU, nylon): X-Y and Z strength

Formula: `values = row(materials.fdm_filaments, material)`; `density [kg/m^3] = density [g/cm^3] * 1000`; `z_to_xy_strength_ratio = tensile_strength_z / tensile_strength_xy`

Ran 1 time (stages: housing). Last result: name = Bambu Lab PETG Basic (TDS V2.0), density = 1250 kg/m^3, tensile_modulus_xy = 1460 MPa, tensile_strength_xy = 48 MPa.

Sources: Bambu Lab, Bambu Filament Technical Data Sheets (PLA Basic V2.0, PETG Basic V2.0, PC V3.0, TPU 95A V3.0, PAHT-CF V2.0), Physical and Mechanical Properties tables <https://cdn.shopify.com/s/files/1/0380/5149/files/Bambu_PLA_Basic_Technical_Data_Sheet.pdf>; Polymaker, Technical Data Sheets (PolyLite ABS V5.5, ASA V6.0, PolyMide CoPA V5.4), Physical, Thermal and Mechanical Properties tables <https://cdn.shopify.com/s/files/1/0548/7299/7945/files/PolyLite_ABS_TDS_EN_V5.4.pdf>

### `mechanics_solids.section_rectangle`: Section properties of a solid rectangle (A, I, S, Z, r, torsion J)

Formula: `A = b h`; `I_x = b h^3 / 12, I_y = h b^3 / 12`; `S = I / c with c = half depth`; `Z_x = b h^2 / 4  [2]`; `r = sqrt(I / A)`; `J = a c^3 [1/3 - 0.21 (c/a) (1 - (c/a)^4 / 12)]  (a = longer side, c = shorter side)  [3]`

Ran 2 times (stages: housing). Last result: area = 0.000336 m^2, i_x = 4.032e-9 m^4, i_y = 2.1952e-8 m^4, s_x = 6.72e-7 m^3.

Sources: J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013), App. E (properties of plane areas) and App. D / Ch. 12 (centroids, moments of inertia, parallel-axis theorem I = I_c + A d^2); J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013), Ch. 6 (inelastic bending: plastic modulus Z, rectangle Z = b h^2 / 4, circle Z = d^3 / 6, doubly symmetric I-section); W. C. Young, R. G. Budynas, A. M. Sadegh, Roark's Formulas for Stress and Strain, 8th ed., McGraw-Hill (2012), Table 10.7 (formulas for torsional properties and stresses in thick-walled sections), case 4 (solid rectangular section)

### `mechanics_solids.bending_stress`: Bending (flexure) stress sigma = M c / I = M / S

Formula: `sigma = M c / I = M / S`

Ran 2 times (stages: housing). Last result: stress = 8.081e6 Pa, section_modulus_used = 6.72e-7 m^3.

Sources: J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013), Ch. 5 (normal stresses in beams, flexure formula sigma = M y / I, section modulus S = I / c)

### `manufacturing.fdm_part_mass_estimate`: 3D printed part: estimated plastic used, mass and filament length (shells + infill %)

Formula: `V_shell = min(A_s * t_shell, V)`; `V_core = V - V_shell`; `V_dep = V_shell + f_infill * V_core  (infill % refers to the interior volume)  [1]`; `m = rho * V_dep  [3]`; `L = V_dep / (pi*d^2/4)`

Ran 1 time (stages: housing). Last result: deposited_volume = 77.384 cm^3, mass = 96.731 g, filament_length = 32.173 m, shell_volume = 23.466 cm^3.

Sources: OrcaSlicer wiki, Strength settings - Infill (web page), accessed 2026, sparse infill density 'is usually calculated as a percentage of the total infill volume, not the total print volume'; not all patterns interpret density the same way <https://github.com/SoftFever/OrcaSlicer/wiki/strength_settings_infill>; Slic3r Manual, Print settings (web page), accessed 2026, fill density from 0 % to 100 % <https://manual.slic3r.org/expert-mode/print-settings>; BIPM, The International System of Units (SI Brochure), 9th ed. (2019), Table 5 (mass density kg/m^3: mass = density x volume) <https://www.bipm.org/en/publications/si-brochure>

## Every run, in order

| # | stage | calculator | inputs | key outputs |
|---|---|---|---|---|
| 1 | selection | `units_constants_math.solid_sphere` | diameter=9.525 mm | volume=4.5247e-7 m^3, surface_area=0.00028502 m^2, enclosed_volume=0 m^3 |
| 2 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 365000.0 Pa', 'A0 = 0.00027 m^2', 'lam = 5.0'], result_unit=N | value=488.808, unit=N, result=488.808 N, si_value=488.808 |
| 3 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 365000.0 Pa', 'V0 = 4.05e-05 m^3', 'lam = 5.0'], result_unit=J | value=165.564, unit=J, result=165.564 J, si_value=165.564 |
| 4 | selection | `dynamics_vibration.kinetic_energy` | energy=264.9024 J, mass=0.031162000000000002 kg | energy=264.9 J, mass=0.031162 kg, speed=130.39 m/s |
| 5 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 300000.0 Pa', 'A0 = 0.00027 m^2', 'lam = 5.0'], result_unit=N | value=401.76, unit=N, result=401.76 N, si_value=401.76 |
| 6 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 300000.0 Pa', 'V0 = 4.05e-05 m^3', 'lam = 5.0'], result_unit=J | value=136.08, unit=J, result=136.08 J, si_value=136.08 |
| 7 | selection | `dynamics_vibration.kinetic_energy` | energy=217.72800000000004 J, mass=0.031162000000000002 kg | energy=217.73 J, mass=0.031162 kg, speed=118.21 m/s |
| 8 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 500000.0 Pa', 'A0 = 0.00027 m^2', 'lam = 5.0'], result_unit=N | value=669.6, unit=N, result=669.6 N, si_value=669.6 |
| 9 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 500000.0 Pa', 'V0 = 4.05e-05 m^3', 'lam = 5.0'], result_unit=J | value=226.8, unit=J, result=226.8 J, si_value=226.8 |
| 10 | selection | `dynamics_vibration.kinetic_energy` | energy=362.88000000000005 J, mass=0.031162000000000002 kg | energy=362.88 J, mass=0.031162 kg, speed=152.61 m/s |
| 11 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 365000.0 Pa', 'A0 = 6.400000000000001e-07 m^2', 'lam = 5.0'], result_unit=N | value=1.158656, unit=N, result=1.158656 N, si_value=1.158656 |
| 12 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 365000.0 Pa', 'V0 = 9.600000000000001e-08 m^3', 'lam = 5.0'], result_unit=J | value=0.392448, unit=J, result=0.392448 J, si_value=0.392448 |
| 13 | selection | `dynamics_vibration.kinetic_energy` | energy=0.6279168 J, mass=0.0061115200000000005 kg | energy=0.62792 J, mass=0.0061115 kg, speed=14.335 m/s |
| 14 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 300000.0 Pa', 'A0 = 6.400000000000001e-07 m^2', 'lam = 5.0'], result_unit=N | value=0.95232, unit=N, result=0.95232 N, si_value=0.95232 |
| 15 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 300000.0 Pa', 'V0 = 9.600000000000001e-08 m^3', 'lam = 5.0'], result_unit=J | value=0.32256, unit=J, result=0.32256 J, si_value=0.32256 |
| 16 | selection | `dynamics_vibration.kinetic_energy` | energy=0.5160960000000001 J, mass=0.0061115200000000005 kg | energy=0.5161 J, mass=0.0061115 kg, speed=12.996 m/s |
| 17 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 500000.0 Pa', 'A0 = 6.400000000000001e-07 m^2', 'lam = 5.0'], result_unit=N | value=1.5872, unit=N, result=1.5872 N, si_value=1.5872 |
| 18 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 500000.0 Pa', 'V0 = 9.600000000000001e-08 m^3', 'lam = 5.0'], result_unit=J | value=0.5376, unit=J, result=0.5376 J, si_value=0.5376 |
| 19 | selection | `dynamics_vibration.kinetic_energy` | energy=0.8601600000000001 J, mass=0.0061115200000000005 kg | energy=0.86016 J, mass=0.0061115 kg, speed=16.778 m/s |
| 20 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 365000.0 Pa', 'A0 = 1.36345121165797e-05 m^2', 'lam = 5.0'], result_unit=N | value=24.68392074, unit=N, result=24.68392074 N, si_value=24.6839207359 |
| 21 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 365000.0 Pa', 'V0 = 2.045176817486955e-06 m^3', 'lam = 5.0'], result_unit=J | value=8.36068283, unit=J, result=8.36068283 J, si_value=8.36068282989 |
| 22 | selection | `dynamics_vibration.kinetic_energy` | energy=13.377092527818673 J, mass=0.007320009626841912 kg | energy=13.377 J, mass=0.00732 kg, speed=60.456 m/s |
| 23 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 300000.0 Pa', 'A0 = 1.36345121165797e-05 m^2', 'lam = 5.0'], result_unit=N | value=20.28815403, unit=N, result=20.28815403 N, si_value=20.2881540295 |
| 24 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 300000.0 Pa', 'V0 = 2.045176817486955e-06 m^3', 'lam = 5.0'], result_unit=J | value=6.871794107, unit=J, result=6.871794107 J, si_value=6.87179410676 |
| 25 | selection | `dynamics_vibration.kinetic_energy` | energy=10.994870570809871 J, mass=0.007320009626841912 kg | energy=10.995 J, mass=0.00732 kg, speed=54.809 m/s |
| 26 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 500000.0 Pa', 'A0 = 1.36345121165797e-05 m^2', 'lam = 5.0'], result_unit=N | value=33.81359005, unit=N, result=33.81359005 N, si_value=33.8135900491 |
| 27 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 500000.0 Pa', 'V0 = 2.045176817486955e-06 m^3', 'lam = 5.0'], result_unit=J | value=11.45299018, unit=J, result=11.45299018 J, si_value=11.4529901779 |
| 28 | selection | `dynamics_vibration.kinetic_energy` | energy=18.324784284683115 J, mass=0.007320009626841912 kg | energy=18.325 J, mass=0.00732 kg, speed=70.758 m/s |
| 29 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 365000.0 Pa', 'A0 = 1.36345121165797e-05 m^2', 'lam = 5.0'], result_unit=N | value=24.68392074, unit=N, result=24.68392074 N, si_value=24.6839207359 |
| 30 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 365000.0 Pa', 'V0 = 2.045176817486955e-06 m^3', 'lam = 5.0'], result_unit=J | value=8.36068283, unit=J, result=8.36068283 J, si_value=8.36068282989 |
| 31 | selection | `dynamics_vibration.kinetic_energy` | energy=13.377092527818673 J, mass=0.007320009626841912 kg | energy=13.377 J, mass=0.00732 kg, speed=60.456 m/s |
| 32 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 300000.0 Pa', 'A0 = 1.36345121165797e-05 m^2', 'lam = 5.0'], result_unit=N | value=20.28815403, unit=N, result=20.28815403 N, si_value=20.2881540295 |
| 33 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 300000.0 Pa', 'V0 = 2.045176817486955e-06 m^3', 'lam = 5.0'], result_unit=J | value=6.871794107, unit=J, result=6.871794107 J, si_value=6.87179410676 |
| 34 | selection | `dynamics_vibration.kinetic_energy` | energy=10.994870570809871 J, mass=0.007320009626841912 kg | energy=10.995 J, mass=0.00732 kg, speed=54.809 m/s |
| 35 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 500000.0 Pa', 'A0 = 1.36345121165797e-05 m^2', 'lam = 5.0'], result_unit=N | value=33.81359005, unit=N, result=33.81359005 N, si_value=33.8135900491 |
| 36 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 500000.0 Pa', 'V0 = 2.045176817486955e-06 m^3', 'lam = 5.0'], result_unit=J | value=11.45299018, unit=J, result=11.45299018 J, si_value=11.4529901779 |
| 37 | selection | `dynamics_vibration.kinetic_energy` | energy=18.324784284683115 J, mass=0.007320009626841912 kg | energy=18.325 J, mass=0.00732 kg, speed=70.758 m/s |
| 38 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 365000.0 Pa', 'A0 = 2.12057504117311e-05 m^2', 'lam = 5.0'], result_unit=N | value=38.39089055, unit=N, result=38.39089055 N, si_value=38.3908905454 |
| 39 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 365000.0 Pa', 'V0 = 3.180862561759665e-06 m^3', 'lam = 5.0'], result_unit=J | value=13.00336615, unit=J, result=13.00336615 J, si_value=13.0033661525 |
| 40 | selection | `dynamics_vibration.kinetic_energy` | energy=20.805385843957616 J, mass=0.008024134788290992 kg | energy=20.805 J, mass=0.0080241 kg, speed=72.012 m/s |
| 41 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 300000.0 Pa', 'A0 = 2.12057504117311e-05 m^2', 'lam = 5.0'], result_unit=N | value=31.55415661, unit=N, result=31.55415661 N, si_value=31.5541566127 |
| 42 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 300000.0 Pa', 'V0 = 3.180862561759665e-06 m^3', 'lam = 5.0'], result_unit=J | value=10.68769821, unit=J, result=10.68769821 J, si_value=10.6876982075 |
| 43 | selection | `dynamics_vibration.kinetic_energy` | energy=17.10031713201996 J, mass=0.008024134788290992 kg | energy=17.1 J, mass=0.0080241 kg, speed=65.286 m/s |
| 44 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 500000.0 Pa', 'A0 = 2.12057504117311e-05 m^2', 'lam = 5.0'], result_unit=N | value=52.59026102, unit=N, result=52.59026102 N, si_value=52.5902610211 |
| 45 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 500000.0 Pa', 'V0 = 3.180862561759665e-06 m^3', 'lam = 5.0'], result_unit=J | value=17.81283035, unit=J, result=17.81283035 J, si_value=17.8128303459 |
| 46 | selection | `dynamics_vibration.kinetic_energy` | energy=28.5005285533666 J, mass=0.008024134788290992 kg | energy=28.501 J, mass=0.0080241 kg, speed=84.283 m/s |
| 47 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 365000.0 Pa', 'A0 = 2.12057504117311e-05 m^2', 'lam = 5.0'], result_unit=N | value=38.39089055, unit=N, result=38.39089055 N, si_value=38.3908905454 |
| 48 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 365000.0 Pa', 'V0 = 3.180862561759665e-06 m^3', 'lam = 5.0'], result_unit=J | value=13.00336615, unit=J, result=13.00336615 J, si_value=13.0033661525 |
| 49 | selection | `dynamics_vibration.kinetic_energy` | energy=20.805385843957616 J, mass=0.008024134788290992 kg | energy=20.805 J, mass=0.0080241 kg, speed=72.012 m/s |
| 50 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 300000.0 Pa', 'A0 = 2.12057504117311e-05 m^2', 'lam = 5.0'], result_unit=N | value=31.55415661, unit=N, result=31.55415661 N, si_value=31.5541566127 |
| 51 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 300000.0 Pa', 'V0 = 3.180862561759665e-06 m^3', 'lam = 5.0'], result_unit=J | value=10.68769821, unit=J, result=10.68769821 J, si_value=10.6876982075 |
| 52 | selection | `dynamics_vibration.kinetic_energy` | energy=17.10031713201996 J, mass=0.008024134788290992 kg | energy=17.1 J, mass=0.0080241 kg, speed=65.286 m/s |
| 53 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 500000.0 Pa', 'A0 = 2.12057504117311e-05 m^2', 'lam = 5.0'], result_unit=N | value=52.59026102, unit=N, result=52.59026102 N, si_value=52.5902610211 |
| 54 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 500000.0 Pa', 'V0 = 3.180862561759665e-06 m^3', 'lam = 5.0'], result_unit=J | value=17.81283035, unit=J, result=17.81283035 J, si_value=17.8128303459 |
| 55 | selection | `dynamics_vibration.kinetic_energy` | energy=28.5005285533666 J, mass=0.008024134788290992 kg | energy=28.501 J, mass=0.0080241 kg, speed=84.283 m/s |
| 56 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 365000.0 Pa', 'A0 = 1.36345121165797e-05 m^2', 'lam = 5.0'], result_unit=N | value=24.68392074, unit=N, result=24.68392074 N, si_value=24.6839207359 |
| 57 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 365000.0 Pa', 'V0 = 2.045176817486955e-06 m^3', 'lam = 5.0'], result_unit=J | value=8.36068283, unit=J, result=8.36068283 J, si_value=8.36068282989 |
| 58 | selection | `dynamics_vibration.kinetic_energy` | energy=13.377092527818673 J, mass=0.007320009626841912 kg | energy=13.377 J, mass=0.00732 kg, speed=60.456 m/s |
| 59 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 300000.0 Pa', 'A0 = 1.36345121165797e-05 m^2', 'lam = 5.0'], result_unit=N | value=20.28815403, unit=N, result=20.28815403 N, si_value=20.2881540295 |
| 60 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 300000.0 Pa', 'V0 = 2.045176817486955e-06 m^3', 'lam = 5.0'], result_unit=J | value=6.871794107, unit=J, result=6.871794107 J, si_value=6.87179410676 |
| 61 | selection | `dynamics_vibration.kinetic_energy` | energy=10.994870570809871 J, mass=0.007320009626841912 kg | energy=10.995 J, mass=0.00732 kg, speed=54.809 m/s |
| 62 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 500000.0 Pa', 'A0 = 1.36345121165797e-05 m^2', 'lam = 5.0'], result_unit=N | value=33.81359005, unit=N, result=33.81359005 N, si_value=33.8135900491 |
| 63 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 500000.0 Pa', 'V0 = 2.045176817486955e-06 m^3', 'lam = 5.0'], result_unit=J | value=11.45299018, unit=J, result=11.45299018 J, si_value=11.4529901779 |
| 64 | selection | `dynamics_vibration.kinetic_energy` | energy=18.324784284683115 J, mass=0.007320009626841912 kg | energy=18.325 J, mass=0.00732 kg, speed=70.758 m/s |
| 65 | selection | `dynamics_vibration.kinetic_energy` | mass=3.552 g, speed=60.45608742589357 m/s | energy=6.4912 J, mass=0.003552 kg, speed=60.456 m/s |
| 66 | selection | `dynamics_vibration.projectile_motion` | v0=60.45608742589357 m/s, angle=45 deg, h0=1.5 m | range=374.19 m, time_of_flight=8.7533 s, apex_height=94.675 m, apex_rise=93.175 m |
| 67 | selection | `table:thermal.air_1atm` | T=20 degC | rho=1.1934 kg/m^3, cp=1006.9 J/(kg*K), mu=1.8117e-5 Pa*s, nu=1.528e-5 m^2/s |
| 68 | selection | `units_constants_math.evaluate_expression` | expression=rho * v * d / mu, variables=['rho = 1.1933621 kg/m^3', 'v = 60.45608742589357 m/s', 'd = 9.525 mm', 'mu = 1.8117499999999997e-05 Pa*s'] | value=37929.66374, unit=1, result=37929.66374, si_value=37929.663742 |
| 69 | selection | `fluids.sphere_drag_coefficient` | reynolds=37929.66374199058, correlation=white | drag_coefficient=0.43128 |
| 70 | selection | `units_constants_math.ode_solve` | derivatives=['vx', 'vy', '-0.00516240088079968*sqrt(vx^2+vy^2)*vx', '-9.80665-0.00516240088079968*sqrt(vx^2+vy^2)*vy'], variables=['x', 'y', 'vx', 'vy'], initial=[0, 1.5, 52.35650752423681, 30.228043712946782], t_start=0, t_end=8.164805252139473, steps=1000, output_points=101 | y_final=[213.2816034, -93.27238701, 12.00592408, -35.95054294], error_estimate=[6.08e-12, 8.07e-12, -1.41e-14, -2.01e-13], t_samples=[0, 0.081648053, 0.16329611, 0.24494416, 0.32659221, 0.40824026, 0.48988832, 0.57153637, 0.65318442, 0.73483247, 0.81648053, 0.89812858, ... (101 items)], first_variable_samples=[0, 4.221364917, 8.339775601, 12.36077657, 16.28948309, 20.13062309, 23.88857405, 27.56739547, 31.17085757, 34.70246682, 38.16548854, 41.56296706, ... (101 items)] |
| 71 | selection | `units_constants_math.ode_solve` | derivatives=['vx', 'vy', '-0.00516240088079968*sqrt(vx^2+vy^2)*vx', '-9.80665-0.00516240088079968*sqrt(vx^2+vy^2)*vy'], variables=['x', 'y', 'vx', 'vy'], initial=[0, 1.5, 49.52272760463473, 34.67618718147132], t_start=0, t_end=9.071974054640744, steps=1000, output_points=101 | y_final=[215.0806315, -109.2320462, 9.961257086, -37.70737198], error_estimate=[8.89e-12, 1.35e-11, -4.86e-15, -3.87e-13], t_samples=[0, 0.090719741, 0.18143948, 0.27215922, 0.36287896, 0.4535987, 0.54431844, 0.63503818, 0.72575792, 0.81647766, 0.90719741, 0.99791715, ... (101 items)], first_variable_samples=[0, 4.430434787, 8.741509282, 12.94043745, 17.03381591, 21.02769073, 24.92761522, 28.7387002, 32.46565788, 36.11284022, 39.68427272, 43.18368407, ... (101 items)] |
| 72 | selection | `units_constants_math.ode_solve` | derivatives=['vx', 'vy', '-0.00516240088079968*sqrt(vx^2+vy^2)*vx', '-9.80665-0.00516240088079968*sqrt(vx^2+vy^2)*vy'], variables=['x', 'y', 'vx', 'vy'], initial=[0, 1.5, 46.31204982532089, 38.86042392749057], t_start=0, t_end=9.92532086441151, steps=1000, output_points=101 | y_final=[212.7224803, -124.7432266, 8.256903825, -39.04999852], error_estimate=[1.21e-11, 2.09e-11, -4.74e-15, -5.94e-13], t_samples=[0, 0.099253209, 0.19850642, 0.29775963, 0.39701283, 0.49626604, 0.59551925, 0.69477246, 0.79402567, 0.89327888, 0.99253209, 1.0917853, ... (101 items)], first_variable_samples=[0, 4.527097754, 8.921512581, 13.19210055, 17.34689335, 21.39319553, 25.33766756, 29.18639706, 32.9449603, 36.61847532, 40.21164808, 43.72881272, ... (101 items)] |
| 73 | selection | `units_constants_math.ode_solve` | derivatives=['vx', 'vy', '-0.00516240088079968*sqrt(vx^2+vy^2)*vx', '-9.80665-0.00516240088079968*sqrt(vx^2+vy^2)*vy'], variables=['x', 'y', 'vx', 'vy'], initial=[0, 1.5, 42.74890938285611, 42.74890938285611], t_start=0, t_end=10.718351196964532, steps=1000, output_points=101 | y_final=[206.4628785, -139.3846965, 6.840159934, -40.06111726], error_estimate=[1.54e-11, 3.03e-11, -9.18e-15, -8.32e-13], t_samples=[0, 0.10718351, 0.21436702, 0.32155054, 0.42873405, 0.53591756, 0.64310107, 0.75028458, 0.8574681, 0.96465161, 1.0718351, 1.1790186, ... (101 items)], first_variable_samples=[0, 4.50730833, 8.872730347, 13.10658258, 17.21815087, 21.21582128, 25.1071905, 28.89915957, 32.59801364, 36.20949035, 39.73883849, 43.1908687, ... (101 items)] |
| 74 | housing | `materials.filament_properties` | material=petg_bambu_basic | name=Bambu Lab PETG Basic (TDS V2.0), density=1250 kg/m^3, tensile_modulus_xy=1460 MPa, tensile_strength_xy=48 MPa |
| 75 | housing | `mechanics_solids.section_rectangle` | width=15.0 mm, height=8 mm | area=0.00012 m^2, i_x=6.4e-10 m^4, i_y=2.25e-9 m^4, s_x=1.6e-7 m^3 |
| 76 | housing | `mechanics_solids.bending_stress` | moment=1.3576145000000002 N*m, section_modulus=1.6000000000000003e-07 m^3 | stress=8.4851e6 Pa, section_modulus_used=1.6e-7 m^3 |
| 77 | housing | `mechanics_solids.section_rectangle` | width=28.0 mm, height=12 mm | area=0.000336 m^2, i_x=4.032e-9 m^4, i_y=2.1952e-8 m^4, s_x=6.72e-7 m^3 |
| 78 | housing | `mechanics_solids.bending_stress` | moment=5.430458000000001 N*m, section_modulus=6.720000000000001e-07 m^3 | stress=8.081e6 Pa, section_modulus_used=6.72e-7 m^3 |
| 79 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=77.384405 cm^3, surface_area=195.551635 cm^2, shell_thickness=1.2 mm, infill=1.0, density=1.2500 g/cm^3 | deposited_volume=77.384 cm^3, mass=96.731 g, filament_length=32.173 m, shell_volume=23.466 cm^3 |