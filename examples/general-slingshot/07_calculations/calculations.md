# Calculations

This run made 42 engcalc calculations with 10 calculators. The first part says what each calculator does, its formula, its sources and its last result in this run. The second part lists every run in order with its inputs and outputs.

## What each calculator does

### `units_constants_math.evaluate_expression`: Evaluate a math expression with units (safe calculator: no arithmetic by the model)

Formula: `value = expression evaluated in IEEE 754 binary64 arithmetic on SI magnitudes, with dimensions tracked through every operation`; `trigonometric functions take radians (or an angle quantity such as [30 deg]); sind/cosd/tand take degrees; asin/acos/atan/atan2 return angles`; `deg(x) = x * 180/pi: x in radians (or an angle quantity) -> the NUMBER of degrees; rad(x) = x * pi/180: a number of degrees -> an angle in radians (as math.degrees / math.radians in the numeric solvers)  [1]`

Ran 19 times (stages: selection). Last result: value = 25162.47345, unit = 1, result = 25162.47345, si_value = 25162.4734475.

Sources: ISO 80000-2:2019, Quantities and units - Part 2: Mathematics, Clauses 2-6 (arithmetic operations, elementary functions, exponential, logarithmic, circular and hyperbolic functions); IEEE Std 754-2019, IEEE Standard for Floating-Point Arithmetic (2019), Clause 5 (operations) - binary64 arithmetic with round-to-nearest-even; BIPM, The International System of Units (SI Brochure), 9th ed. (2019), Sec. 2.3.4 and 5.4 (quantity calculus: quantity = numerical value x unit) <https://www.bipm.org/en/publications/si-brochure>

### `dynamics_vibration.kinetic_energy`: Translational kinetic energy KE = m v^2 / 2 (give any two of energy, mass, speed)

Formula: `KE = m v^2 / 2`; `v = sqrt(2 KE / m)`; `m = 2 KE / v^2`

Ran 10 times (stages: selection). Last result: energy = 2.8298 J, mass = 0.0035 kg, speed = 40.212 m/s.

Sources: D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014), Ch. 7, Sec. 7-1, Eq. 7-1 (kinetic energy K = m v^2 / 2)

### `dynamics_vibration.projectile_motion`: Projectile: range, flight time, max height, impact speed/angle (launch height allowed)

Formula: `x = v0 cos(theta) t ; y = h0 + v0 sin(theta) t - g t^2 / 2`; `t_flight = (v0 sin(theta) + sqrt(v0^2 sin^2(theta) + 2 g h0)) / g`; `R = v0 cos(theta) t_flight  (= v0^2 sin(2 theta) / g when h0 = 0)`; `H = h0 + v0^2 sin^2(theta) / (2 g)`; `v_impact = sqrt(v0^2 + 2 g h0)`

Ran 1 time (stages: selection). Last result: range = 166.38 m, time_of_flight = 5.8512 s, apex_height = 42.722 m, apex_rise = 41.222 m.

Sources: D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014), Ch. 4, Sec. 4-6, Eqs. 4-21 to 4-26 (projectile motion, trajectory, horizontal range); R. A. Serway, J. W. Jewett Jr., Physics for Scientists and Engineers, 9th ed., Brooks/Cole Cengage Learning (2014), Sec. 4.3, Eqs. 4.12 and 4.13 (projectile maximum height and horizontal range)

### `table:thermal.air_1atm`

Ran 1 time (stages: selection). Last result: rho = 1.1934 kg/m^3, cp = 1006.9 J/(kg*K), mu = 1.8117e-5 Pa*s, nu = 1.528e-5 m^2/s.

Sources: F. P. Incropera, D. P. DeWitt, T. L. Bergman, A. S. Lavine, Fundamentals of Heat and Mass Transfer, 7th ed., John Wiley & Sons (2011), Appendix A, Table A.4 (air, 250 K); F. P. Incropera, D. P. DeWitt, T. L. Bergman, A. S. Lavine, Fundamentals of Heat and Mass Transfer, 7th ed., John Wiley & Sons (2011), Appendix A, Table A.4 (air, 300 K)

### `fluids.sphere_drag_coefficient`: Drag coefficient of a sphere vs Reynolds number (Stokes, Schiller-Naumann, White)

Formula: `stokes: C_D = 24 / Re  [1]`; `schiller_naumann: C_D = (24/Re)(1 + 0.15 Re^0.687)  [2]`; `white: C_D = 24/Re + 6/(1 + sqrt(Re)) + 0.4  [3]`

Ran 1 time (stages: selection). Last result: drag_coefficient = 0.43854.

Sources: G. G. Stokes, On the effect of the internal friction of fluids on the motion of pendulums, Trans. Cambridge Philosophical Society 9, 8-106 (1851), Stokes drag on a sphere in creeping flow: F = 3 pi mu V d, C_D = 24/Re (Re < ~1); R. Clift, J. R. Grace, M. E. Weber, Bubbles, Drops, and Particles, Academic Press (1978), Ch. 5, Table 5.2: Schiller-Naumann (1933) C_D = (24/Re)(1 + 0.15 Re^0.687), Re < 800; F. M. White, Viscous Fluid Flow, 3rd ed., McGraw-Hill (2006), Ch. 3 (flow past a sphere): curve fit C_D ~ 24/Re + 6/(1 + Re^0.5) + 0.4, 0 <= Re <= 2e5, about +/-10%

### `units_constants_math.ode_solve`: Solve ODEs dy/dt = f(t, y) (initial-value problem, system, classical Runge-Kutta 4)

Formula: `k1 = f(t, y), k2 = f(t + h/2, y + h k1/2), k3 = f(t + h/2, y + h k2/2), k4 = f(t + h, y + h k3); y <- y + h (k1 + 2 k2 + 2 k3 + k4)/6  [1]`; `error estimate: repeat with 2N steps, err = (y_2N - y_N) / 15 (Richardson, order 4)`

Ran 4 times (stages: selection). Last result: y_final = [135.133518, -80.67402847, 9.218748112, -35.2811342], error_estimate = [1e-12, 2.67e-12, 5.07e-14, -2.77e-13], t_samples = [0, 0.077989595, 0.15597919, 0.23396878, 0.31195838, 0.38994797, 0.46793757, 0.54592716, 0.62391676, 0.70190635, 0.77989595, 0.85788554, ... (101 items)], first_variable_samples = [0, 2.199425427, 4.363655464, 6.494257622, 8.592706098, 10.6603885, 12.69861192, 14.70860841, 16.69153994, 18.64850287, 20.58053203, 22.48860435, ... (101 items)].

Sources: R. L. Burden, J. D. Faires, Numerical Analysis, 9th ed., Brooks/Cole, Cengage Learning (2011), Sec. 5.4 (Runge-Kutta method of order four, Algorithm 5.2) and Sec. 5.9 (higher-order equations and systems of differential equations)

### `materials.filament_properties`: 3D-printing filament properties (PLA, PETG, ABS, ASA, PC, TPU, nylon): X-Y and Z strength

Formula: `values = row(materials.fdm_filaments, material)`; `density [kg/m^3] = density [g/cm^3] * 1000`; `z_to_xy_strength_ratio = tensile_strength_z / tensile_strength_xy`

Ran 1 time (stages: housing). Last result: name = Bambu Lab PLA Basic (TDS V2.0), density = 1240 kg/m^3, tensile_modulus_xy = 2680 MPa, tensile_strength_xy = 39 MPa.

Sources: Bambu Lab, Bambu Filament Technical Data Sheets (PLA Basic V2.0, PETG Basic V2.0, PC V3.0, TPU 95A V3.0, PAHT-CF V2.0), Physical and Mechanical Properties tables <https://cdn.shopify.com/s/files/1/0380/5149/files/Bambu_PLA_Basic_Technical_Data_Sheet.pdf>; Polymaker, Technical Data Sheets (PolyLite ABS V5.5, ASA V6.0, PolyMide CoPA V5.4), Physical, Thermal and Mechanical Properties tables <https://cdn.shopify.com/s/files/1/0548/7299/7945/files/PolyLite_ABS_TDS_EN_V5.4.pdf>

### `mechanics_solids.section_rectangle`: Section properties of a solid rectangle (A, I, S, Z, r, torsion J)

Formula: `A = b h`; `I_x = b h^3 / 12, I_y = h b^3 / 12`; `S = I / c with c = half depth`; `Z_x = b h^2 / 4  [2]`; `r = sqrt(I / A)`; `J = a c^3 [1/3 - 0.21 (c/a) (1 - (c/a)^4 / 12)]  (a = longer side, c = shorter side)  [3]`

Ran 2 times (stages: housing). Last result: area = 0.000336 m^2, i_x = 4.032e-9 m^4, i_y = 2.1952e-8 m^4, s_x = 6.72e-7 m^3.

Sources: J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013), App. E (properties of plane areas) and App. D / Ch. 12 (centroids, moments of inertia, parallel-axis theorem I = I_c + A d^2); J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013), Ch. 6 (inelastic bending: plastic modulus Z, rectangle Z = b h^2 / 4, circle Z = d^3 / 6, doubly symmetric I-section); W. C. Young, R. G. Budynas, A. M. Sadegh, Roark's Formulas for Stress and Strain, 8th ed., McGraw-Hill (2012), Table 10.7 (formulas for torsional properties and stresses in thick-walled sections), case 4 (solid rectangular section)

### `mechanics_solids.bending_stress`: Bending (flexure) stress sigma = M c / I = M / S

Formula: `sigma = M c / I = M / S`

Ran 2 times (stages: housing). Last result: stress = 4.7067e6 Pa, section_modulus_used = 6.72e-7 m^3.

Sources: J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013), Ch. 5 (normal stresses in beams, flexure formula sigma = M y / I, section modulus S = I / c)

### `manufacturing.fdm_part_mass_estimate`: 3D printed part: estimated plastic used, mass and filament length (shells + infill %)

Formula: `V_shell = min(A_s * t_shell, V)`; `V_core = V - V_shell`; `V_dep = V_shell + f_infill * V_core  (infill % refers to the interior volume)  [1]`; `m = rho * V_dep  [3]`; `L = V_dep / (pi*d^2/4)`

Ran 1 time (stages: housing). Last result: deposited_volume = 77.384 cm^3, mass = 95.957 g, filament_length = 32.173 m, shell_volume = 23.466 cm^3.

Sources: OrcaSlicer wiki, Strength settings - Infill (web page), accessed 2026, sparse infill density 'is usually calculated as a percentage of the total infill volume, not the total print volume'; not all patterns interpret density the same way <https://github.com/SoftFever/OrcaSlicer/wiki/strength_settings_infill>; Slic3r Manual, Print settings (web page), accessed 2026, fill density from 0 % to 100 % <https://manual.slic3r.org/expert-mode/print-settings>; BIPM, The International System of Units (SI Brochure), 9th ed. (2019), Table 5 (mass density kg/m^3: mass = density x volume) <https://www.bipm.org/en/publications/si-brochure>

## Every run, in order

| # | stage | calculator | inputs | key outputs |
|---|---|---|---|---|
| 1 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 365000.0 Pa', 'A0 = 1.4e-05 m^2', 'lam = 3.0'], result_unit=N | value=14.76222222, unit=N, result=14.76222222 N, si_value=14.7622222222 |
| 2 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 365000.0 Pa', 'V0 = 3.7333333333333333e-06 m^3', 'lam = 3.0'], result_unit=J | value=4.542222222, unit=J, result=4.542222222 J, si_value=4.54222222222 |
| 3 | selection | `dynamics_vibration.kinetic_energy` | energy=7.267555555555555 J, mass=0.008814666666666667 kg | energy=7.2676 J, mass=0.0088147 kg, speed=40.607 m/s |
| 4 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 300000.0 Pa', 'A0 = 1.4e-05 m^2', 'lam = 3.0'], result_unit=N | value=12.13333333, unit=N, result=12.13333333 N, si_value=12.1333333333 |
| 5 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 300000.0 Pa', 'V0 = 3.7333333333333333e-06 m^3', 'lam = 3.0'], result_unit=J | value=3.733333333, unit=J, result=3.733333333 J, si_value=3.73333333333 |
| 6 | selection | `dynamics_vibration.kinetic_energy` | energy=5.973333333333333 J, mass=0.008814666666666667 kg | energy=5.9733 J, mass=0.0088147 kg, speed=36.815 m/s |
| 7 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 500000.0 Pa', 'A0 = 1.4e-05 m^2', 'lam = 3.0'], result_unit=N | value=20.22222222, unit=N, result=20.22222222 N, si_value=20.2222222222 |
| 8 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 500000.0 Pa', 'V0 = 3.7333333333333333e-06 m^3', 'lam = 3.0'], result_unit=J | value=6.222222222, unit=J, result=6.222222222 J, si_value=6.22222222222 |
| 9 | selection | `dynamics_vibration.kinetic_energy` | energy=9.955555555555556 J, mass=0.008814666666666667 kg | energy=9.9556 J, mass=0.0088147 kg, speed=47.527 m/s |
| 10 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 365000.0 Pa', 'A0 = 1.4e-05 m^2', 'lam = 3.0'], result_unit=N | value=14.76222222, unit=N, result=14.76222222 N, si_value=14.7622222222 |
| 11 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 365000.0 Pa', 'V0 = 3.7333333333333333e-06 m^3', 'lam = 3.0'], result_unit=J | value=4.542222222, unit=J, result=4.542222222 J, si_value=4.54222222222 |
| 12 | selection | `dynamics_vibration.kinetic_energy` | energy=7.267555555555555 J, mass=0.008814666666666667 kg | energy=7.2676 J, mass=0.0088147 kg, speed=40.607 m/s |
| 13 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 300000.0 Pa', 'A0 = 1.4e-05 m^2', 'lam = 3.0'], result_unit=N | value=12.13333333, unit=N, result=12.13333333 N, si_value=12.1333333333 |
| 14 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 300000.0 Pa', 'V0 = 3.7333333333333333e-06 m^3', 'lam = 3.0'], result_unit=J | value=3.733333333, unit=J, result=3.733333333 J, si_value=3.73333333333 |
| 15 | selection | `dynamics_vibration.kinetic_energy` | energy=5.973333333333333 J, mass=0.008814666666666667 kg | energy=5.9733 J, mass=0.0088147 kg, speed=36.815 m/s |
| 16 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 500000.0 Pa', 'A0 = 1.4e-05 m^2', 'lam = 3.0'], result_unit=N | value=20.22222222, unit=N, result=20.22222222 N, si_value=20.2222222222 |
| 17 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 500000.0 Pa', 'V0 = 3.7333333333333333e-06 m^3', 'lam = 3.0'], result_unit=J | value=6.222222222, unit=J, result=6.222222222 J, si_value=6.22222222222 |
| 18 | selection | `dynamics_vibration.kinetic_energy` | energy=9.955555555555556 J, mass=0.008814666666666667 kg | energy=9.9556 J, mass=0.0088147 kg, speed=47.527 m/s |
| 19 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 365000.0 Pa', 'A0 = 1.36345121165797e-05 m^2', 'lam = 3.0'], result_unit=N | value=14.37683555, unit=N, result=14.37683555 N, si_value=14.376835554 |
| 20 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 365000.0 Pa', 'V0 = 3.6358698977545867e-06 m^3', 'lam = 3.0'], result_unit=J | value=4.423641709, unit=J, result=4.423641709 J, si_value=4.42364170893 |
| 21 | selection | `dynamics_vibration.kinetic_energy` | energy=7.077826734295595 J, mass=0.008754239336607844 kg | energy=7.0778 J, mass=0.0087542 kg, speed=40.212 m/s |
| 22 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 300000.0 Pa', 'A0 = 1.36345121165797e-05 m^2', 'lam = 3.0'], result_unit=N | value=11.81657717, unit=N, result=11.81657717 N, si_value=11.8165771677 |
| 23 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 300000.0 Pa', 'V0 = 3.6358698977545867e-06 m^3', 'lam = 3.0'], result_unit=J | value=3.635869898, unit=J, result=3.635869898 J, si_value=3.63586989775 |
| 24 | selection | `dynamics_vibration.kinetic_energy` | energy=5.817391836407339 J, mass=0.008754239336607844 kg | energy=5.8174 J, mass=0.0087542 kg, speed=36.456 m/s |
| 25 | selection | `units_constants_math.evaluate_expression` | expression=G * A0 * (lam - lam**-2), variables=['G = 500000.0 Pa', 'A0 = 1.36345121165797e-05 m^2', 'lam = 3.0'], result_unit=N | value=19.69429528, unit=N, result=19.69429528 N, si_value=19.6942952795 |
| 26 | selection | `units_constants_math.evaluate_expression` | expression=G / 2 * (lam**2 + 2/lam - 3) * V0, variables=['G = 500000.0 Pa', 'V0 = 3.6358698977545867e-06 m^3', 'lam = 3.0'], result_unit=J | value=6.059783163, unit=J, result=6.059783163 J, si_value=6.05978316292 |
| 27 | selection | `dynamics_vibration.kinetic_energy` | energy=9.695653060678898 J, mass=0.008754239336607844 kg | energy=9.6957 J, mass=0.0087542 kg, speed=47.065 m/s |
| 28 | selection | `dynamics_vibration.kinetic_energy` | mass=3.5 g, speed=40.212007357900156 m/s | energy=2.8298 J, mass=0.0035 kg, speed=40.212 m/s |
| 29 | selection | `dynamics_vibration.projectile_motion` | v0=40.212007357900156 m/s, angle=45 deg, h0=1.5 m | range=166.38 m, time_of_flight=5.8512 s, apex_height=42.722 m, apex_rise=41.222 m |
| 30 | selection | `table:thermal.air_1atm` | T=20 degC | rho=1.1934 kg/m^3, cp=1006.9 J/(kg*K), mu=1.8117e-5 Pa*s, nu=1.528e-5 m^2/s |
| 31 | selection | `units_constants_math.evaluate_expression` | expression=rho * v * d / mu, variables=['rho = 1.1933621 kg/m^3', 'v = 40.212007357900156 m/s', 'd = 9.5 mm', 'mu = 1.8117499999999997e-05 Pa*s'] | value=25162.47345, unit=1, result=25162.47345, si_value=25162.4734475 |
| 32 | selection | `fluids.sphere_drag_coefficient` | reynolds=25162.473447521585, correlation=white | drag_coefficient=0.43854 |
| 33 | selection | `units_constants_math.ode_solve` | derivatives=['vx', 'vy', '-0.005299342104953377*sqrt(vx^2+vy^2)*vx', '-9.80665-0.005299342104953377*sqrt(vx^2+vy^2)*vy'], variables=['x', 'y', 'vx', 'vy'], initial=[0, 1.5, 34.8246199091083, 20.106003678950074], t_start=0, t_end=6.100483585923853, steps=1000, output_points=101 | y_final=[137.1793181, -58.15633524, 13.68321899, -30.93074838], error_estimate=[4.38e-13, 7.85e-13, 2.04e-14, -6.66e-14], t_samples=[0, 0.061004836, 0.12200967, 0.18301451, 0.24401934, 0.30502418, 0.36602902, 0.42703385, 0.48803869, 0.54904352, 0.61004836, 0.67105319, ... (101 items)], first_variable_samples=[0, 2.110813235, 4.194905817, 6.253135588, 8.28631945, 10.29523561, 12.28062562, 14.24319636, 16.18362174, 18.1025444, 20.00057723, 21.8783048, ... (101 items)] |
| 34 | selection | `units_constants_math.ode_solve` | derivatives=['vx', 'vy', '-0.005299342104953377*sqrt(vx^2+vy^2)*vx', '-9.80665-0.005299342104953377*sqrt(vx^2+vy^2)*vy'], variables=['x', 'y', 'vx', 'vy'], initial=[0, 1.5, 32.93974803218789, 23.064659878866415], t_start=0, t_end=6.703881525060325, steps=1000, output_points=101 | y_final=[139.1852086, -65.9161238, 12.04656022, -32.62116358], error_estimate=[6.21e-13, 1.27e-12, 3.19e-14, -1.18e-13], t_samples=[0, 0.067038815, 0.13407763, 0.20111645, 0.26815526, 0.33519408, 0.40223289, 0.46927171, 0.53631052, 0.60334934, 0.67038815, 0.73742697, ... (101 items)], first_variable_samples=[0, 2.192665288, 4.354944164, 6.487940803, 8.592701866, 10.67021997, 12.72143692, 14.74724658, 16.74849762, 18.72599601, 20.68050723, 22.61275844, ... (101 items)] |
| 35 | selection | `units_constants_math.ode_solve` | derivatives=['vx', 'vy', '-0.005299342104953377*sqrt(vx^2+vy^2)*vx', '-9.80665-0.005299342104953377*sqrt(vx^2+vy^2)*vy'], variables=['x', 'y', 'vx', 'vy'], initial=[0, 1.5, 30.804184783178872, 25.84778009028217], t_start=0, t_end=7.271480085509766, steps=1000, output_points=101 | y_final=[138.4849764, -73.47963938, 10.56345829, -34.0655414], error_estimate=[7.86e-13, 1.89e-12, 3.91e-14, -1.89e-13], t_samples=[0, 0.072714801, 0.1454296, 0.2181444, 0.2908592, 0.363574, 0.43628881, 0.50900361, 0.58171841, 0.65443321, 0.72714801, 0.79986281, ... (101 items)], first_variable_samples=[0, 2.222807658, 4.412329058, 6.569912406, 8.696830361, 10.79428505, 12.86341265, 14.90528749, 16.92092591, 18.91128963, 20.87728894, 22.81978559, ... (101 items)] |
| 36 | selection | `units_constants_math.ode_solve` | derivatives=['vx', 'vy', '-0.005299342104953377*sqrt(vx^2+vy^2)*vx', '-9.80665-0.005299342104953377*sqrt(vx^2+vy^2)*vy'], variables=['x', 'y', 'vx', 'vy'], initial=[0, 1.5, 28.434183087894546, 28.434183087894546], t_start=0, t_end=7.798959499501776, steps=1000, output_points=101 | y_final=[135.133518, -80.67402847, 9.218748112, -35.2811342], error_estimate=[1e-12, 2.67e-12, 5.07e-14, -2.77e-13], t_samples=[0, 0.077989595, 0.15597919, 0.23396878, 0.31195838, 0.38994797, 0.46793757, 0.54592716, 0.62391676, 0.70190635, 0.77989595, 0.85788554, ... (101 items)], first_variable_samples=[0, 2.199425427, 4.363655464, 6.494257622, 8.592706098, 10.6603885, 12.69861192, 14.70860841, 16.69153994, 18.64850287, 20.58053203, 22.48860435, ... (101 items)] |
| 37 | housing | `materials.filament_properties` | material=pla_bambu_basic | name=Bambu Lab PLA Basic (TDS V2.0), density=1240 kg/m^3, tensile_modulus_xy=2680 MPa, tensile_strength_xy=39 MPa |
| 38 | housing | `mechanics_solids.section_rectangle` | width=15.0 mm, height=8 mm | area=0.00012 m^2, i_x=6.4e-10 m^4, i_y=2.25e-9 m^4, s_x=1.6e-7 m^3 |
| 39 | housing | `mechanics_solids.bending_stress` | moment=0.790724 N*m, section_modulus=1.6000000000000003e-07 m^3 | stress=4.942e6 Pa, section_modulus_used=1.6e-7 m^3 |
| 40 | housing | `mechanics_solids.section_rectangle` | width=28.0 mm, height=12 mm | area=0.000336 m^2, i_x=4.032e-9 m^4, i_y=2.1952e-8 m^4, s_x=6.72e-7 m^3 |
| 41 | housing | `mechanics_solids.bending_stress` | moment=3.162896 N*m, section_modulus=6.720000000000001e-07 m^3 | stress=4.7067e6 Pa, section_modulus_used=6.72e-7 m^3 |
| 42 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=77.384405 cm^3, surface_area=195.551635 cm^2, shell_thickness=1.2 mm, infill=1.0, density=1.2400 g/cm^3 | deposited_volume=77.384 cm^3, mass=95.957 g, filament_length=32.173 m, shell_volume=23.466 cm^3 |