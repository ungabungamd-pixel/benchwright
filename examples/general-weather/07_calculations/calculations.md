# Calculations

This run made 142 engcalc calculations with 3 calculators. The first part says what each calculator does, its formula, its sources and its last result in this run. The second part lists every run in order with its inputs and outputs.

## What each calculator does

### `power_motors.battery_runtime`: Battery runtime, capacity or current (Ah / A / h, solve for the missing one)

Formula: `runtime = capacity * usable_fraction / current`; `C-rate = current / (capacity / 1 h)`

Ran 138 times (stages: selection). Last result: capacity = 1 Ah, current = 0.0034667 A, runtime = 230.77 h, c_rate = 0.0034667.

Sources: T. B. Reddy (ed.), Linden's Handbook of Batteries, 4th ed., McGraw-Hill (2011), Ch. 1 'Basic Concepts' (cell and battery, capacity in ampere-hours, energy in watt-hours = voltage x ampere-hours, discharge rate); IEC 61434:1996, Secondary cells and batteries containing alkaline or other non-acid electrolytes - Guide to designation of current in alkaline secondary cell and battery standards, reference test current It = Cn / 1 h (It in A, Cn = rated capacity in Ah) <https://webstore.iec.ch/publication/5453>; T. B. Reddy (ed.), Linden's Handbook of Batteries, 4th ed., McGraw-Hill (2011), Ch. 3 'Factors Affecting Battery Performance' (discharge current / C rate, Peukert equation, type of discharge: continuous, intermittent, pulse; internal resistance)

### `materials.filament_properties`: 3D-printing filament properties (PLA, PETG, ABS, ASA, PC, TPU, nylon): X-Y and Z strength

Formula: `values = row(materials.fdm_filaments, material)`; `density [kg/m^3] = density [g/cm^3] * 1000`; `z_to_xy_strength_ratio = tensile_strength_z / tensile_strength_xy`

Ran 1 time (stages: housing). Last result: name = Bambu Lab PETG Basic (TDS V2.0), density = 1250 kg/m^3, tensile_modulus_xy = 1460 MPa, tensile_strength_xy = 48 MPa.

Sources: Bambu Lab, Bambu Filament Technical Data Sheets (PLA Basic V2.0, PETG Basic V2.0, PC V3.0, TPU 95A V3.0, PAHT-CF V2.0), Physical and Mechanical Properties tables <https://cdn.shopify.com/s/files/1/0380/5149/files/Bambu_PLA_Basic_Technical_Data_Sheet.pdf>; Polymaker, Technical Data Sheets (PolyLite ABS V5.5, ASA V6.0, PolyMide CoPA V5.4), Physical, Thermal and Mechanical Properties tables <https://cdn.shopify.com/s/files/1/0548/7299/7945/files/PolyLite_ABS_TDS_EN_V5.4.pdf>

### `manufacturing.fdm_part_mass_estimate`: 3D printed part: estimated plastic used, mass and filament length (shells + infill %)

Formula: `V_shell = min(A_s * t_shell, V)`; `V_core = V - V_shell`; `V_dep = V_shell + f_infill * V_core  (infill % refers to the interior volume)  [1]`; `m = rho * V_dep  [3]`; `L = V_dep / (pi*d^2/4)`

Ran 3 times (stages: housing). Last result: deposited_volume = 113.85 cm^3, mass = 142.32 g, filament_length = 47.335 m, shell_volume = 113.85 cm^3.

Sources: OrcaSlicer wiki, Strength settings - Infill (web page), accessed 2026, sparse infill density 'is usually calculated as a percentage of the total infill volume, not the total print volume'; not all patterns interpret density the same way <https://github.com/SoftFever/OrcaSlicer/wiki/strength_settings_infill>; Slic3r Manual, Print settings (web page), accessed 2026, fill density from 0 % to 100 % <https://manual.slic3r.org/expert-mode/print-settings>; BIPM, The International System of Units (SI Brochure), 9th ed. (2019), Table 5 (mass density kg/m^3: mass = density x volume) <https://www.bipm.org/en/publications/si-brochure>

## Every run, in order

| # | stage | calculator | inputs | key outputs |
|---|---|---|---|---|
| 1 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 2 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 3 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 4 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 5 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 6 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 7 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 8 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 9 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 10 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 11 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 12 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 13 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 14 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 15 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 16 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 17 | selection | `power_motors.battery_runtime` | capacity=0.45 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=0.45 Ah, current=0.0034667 A, runtime=103.85 h, c_rate=0.0077037 |
| 18 | selection | `power_motors.battery_runtime` | capacity=0.5 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=0.5 Ah, current=0.0034667 A, runtime=115.38 h, c_rate=0.0069333 |
| 19 | selection | `power_motors.battery_runtime` | capacity=0.6 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=0.6 Ah, current=0.0034667 A, runtime=138.46 h, c_rate=0.0057778 |
| 20 | selection | `power_motors.battery_runtime` | capacity=0.65 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=0.65 Ah, current=0.0034667 A, runtime=150 h, c_rate=0.0053333 |
| 21 | selection | `power_motors.battery_runtime` | capacity=0.8 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=0.8 Ah, current=0.0034667 A, runtime=184.62 h, c_rate=0.0043333 |
| 22 | selection | `power_motors.battery_runtime` | capacity=0.85 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=0.85 Ah, current=0.0034667 A, runtime=196.15 h, c_rate=0.0040784 |
| 23 | selection | `power_motors.battery_runtime` | capacity=0.95 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=0.95 Ah, current=0.0034667 A, runtime=219.23 h, c_rate=0.0036491 |
| 24 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 25 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 26 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 27 | selection | `power_motors.battery_runtime` | capacity=8.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=8 Ah, current=0.0034667 A, runtime=1846.2 h, c_rate=0.00043333 |
| 28 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 29 | selection | `power_motors.battery_runtime` | capacity=0.9 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=0.9 Ah, current=0.0034667 A, runtime=207.69 h, c_rate=0.0038519 |
| 30 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 31 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 32 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 33 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 34 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 35 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 36 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 37 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0034667 A, runtime=576.92 h, c_rate=0.0013867 |
| 38 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 39 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 40 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 41 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 42 | selection | `power_motors.battery_runtime` | capacity=0.3 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=0.3 Ah, current=0.0034667 A, runtime=69.231 h, c_rate=0.011556 |
| 43 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 44 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 45 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 46 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 47 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 48 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 49 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 50 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 51 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 52 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 53 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 54 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 55 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 56 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 57 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 58 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 59 | selection | `power_motors.battery_runtime` | capacity=1.1 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1.1 Ah, current=0.0034667 A, runtime=253.85 h, c_rate=0.0031515 |
| 60 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 61 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 62 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 63 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 64 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 65 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 66 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 67 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 68 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 69 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 70 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 71 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 72 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 73 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 74 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 75 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 76 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 77 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 78 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 79 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 80 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 81 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 82 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 83 | selection | `power_motors.battery_runtime` | capacity=0.85 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=0.85 Ah, current=0.0034667 A, runtime=196.15 h, c_rate=0.0040784 |
| 84 | selection | `power_motors.battery_runtime` | capacity=3.3 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3.3 Ah, current=0.0034667 A, runtime=761.54 h, c_rate=0.0010505 |
| 85 | selection | `power_motors.battery_runtime` | capacity=3.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3 Ah, current=0.0034667 A, runtime=692.31 h, c_rate=0.0011556 |
| 86 | selection | `power_motors.battery_runtime` | capacity=3.3 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3.3 Ah, current=0.0034667 A, runtime=761.54 h, c_rate=0.0010505 |
| 87 | selection | `power_motors.battery_runtime` | capacity=3.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3 Ah, current=0.0034667 A, runtime=692.31 h, c_rate=0.0011556 |
| 88 | selection | `power_motors.battery_runtime` | capacity=3.4 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3.4 Ah, current=0.0034667 A, runtime=784.62 h, c_rate=0.0010196 |
| 89 | selection | `power_motors.battery_runtime` | capacity=2.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=2 Ah, current=0.0034667 A, runtime=461.54 h, c_rate=0.0017333 |
| 90 | selection | `power_motors.battery_runtime` | capacity=3.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3 Ah, current=0.0034667 A, runtime=692.31 h, c_rate=0.0011556 |
| 91 | selection | `power_motors.battery_runtime` | capacity=3.2 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3.2 Ah, current=0.0034667 A, runtime=738.46 h, c_rate=0.0010833 |
| 92 | selection | `power_motors.battery_runtime` | capacity=3.5 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3.5 Ah, current=0.0034667 A, runtime=807.69 h, c_rate=0.00099048 |
| 93 | selection | `power_motors.battery_runtime` | capacity=3.5 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3.5 Ah, current=0.0034667 A, runtime=807.69 h, c_rate=0.00099048 |
| 94 | selection | `power_motors.battery_runtime` | capacity=2.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=2 Ah, current=0.0034667 A, runtime=461.54 h, c_rate=0.0017333 |
| 95 | selection | `power_motors.battery_runtime` | capacity=1.8 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1.8 Ah, current=0.0034667 A, runtime=415.38 h, c_rate=0.0019259 |
| 96 | selection | `power_motors.battery_runtime` | capacity=3.5 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3.5 Ah, current=0.0034667 A, runtime=807.69 h, c_rate=0.00099048 |
| 97 | selection | `power_motors.battery_runtime` | capacity=3.4 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3.4 Ah, current=0.0034667 A, runtime=784.62 h, c_rate=0.0010196 |
| 98 | selection | `power_motors.battery_runtime` | capacity=4.2 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=4.2 Ah, current=0.0034667 A, runtime=969.23 h, c_rate=0.0008254 |
| 99 | selection | `power_motors.battery_runtime` | capacity=3.4 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3.4 Ah, current=0.0034667 A, runtime=784.62 h, c_rate=0.0010196 |
| 100 | selection | `power_motors.battery_runtime` | capacity=3.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3 Ah, current=0.0034667 A, runtime=692.31 h, c_rate=0.0011556 |
| 101 | selection | `power_motors.battery_runtime` | capacity=2.2 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=2.2 Ah, current=0.0034667 A, runtime=507.69 h, c_rate=0.0015758 |
| 102 | selection | `power_motors.battery_runtime` | capacity=5.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=5 Ah, current=0.0034667 A, runtime=1153.8 h, c_rate=0.00069333 |
| 103 | selection | `power_motors.battery_runtime` | capacity=3.4 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3.4 Ah, current=0.0034667 A, runtime=784.62 h, c_rate=0.0010196 |
| 104 | selection | `power_motors.battery_runtime` | capacity=18.65 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=18.65 Ah, current=0.0034667 A, runtime=4303.8 h, c_rate=0.00018588 |
| 105 | selection | `power_motors.battery_runtime` | capacity=3.5 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3.5 Ah, current=0.0034667 A, runtime=807.69 h, c_rate=0.00099048 |
| 106 | selection | `power_motors.battery_runtime` | capacity=3.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3 Ah, current=0.0034667 A, runtime=692.31 h, c_rate=0.0011556 |
| 107 | selection | `power_motors.battery_runtime` | capacity=3.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3 Ah, current=0.0034667 A, runtime=692.31 h, c_rate=0.0011556 |
| 108 | selection | `power_motors.battery_runtime` | capacity=3.4 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3.4 Ah, current=0.0034667 A, runtime=784.62 h, c_rate=0.0010196 |
| 109 | selection | `power_motors.battery_runtime` | capacity=6.6 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=6.6 Ah, current=0.0034667 A, runtime=1523.1 h, c_rate=0.00052525 |
| 110 | selection | `power_motors.battery_runtime` | capacity=2.4 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=2.4 Ah, current=0.0034667 A, runtime=553.85 h, c_rate=0.0014444 |
| 111 | selection | `power_motors.battery_runtime` | capacity=3.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3 Ah, current=0.0034667 A, runtime=692.31 h, c_rate=0.0011556 |
| 112 | selection | `power_motors.battery_runtime` | capacity=3.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3 Ah, current=0.0034667 A, runtime=692.31 h, c_rate=0.0011556 |
| 113 | selection | `power_motors.battery_runtime` | capacity=3.4 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3.4 Ah, current=0.0034667 A, runtime=784.62 h, c_rate=0.0010196 |
| 114 | selection | `power_motors.battery_runtime` | capacity=3.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3 Ah, current=0.0034667 A, runtime=692.31 h, c_rate=0.0011556 |
| 115 | selection | `power_motors.battery_runtime` | capacity=3.5 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3.5 Ah, current=0.0034667 A, runtime=807.69 h, c_rate=0.00099048 |
| 116 | selection | `power_motors.battery_runtime` | capacity=3.2 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3.2 Ah, current=0.0034667 A, runtime=738.46 h, c_rate=0.0010833 |
| 117 | selection | `power_motors.battery_runtime` | capacity=3.1 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3.1 Ah, current=0.0034667 A, runtime=715.38 h, c_rate=0.0011183 |
| 118 | selection | `power_motors.battery_runtime` | capacity=2.3 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=2.3 Ah, current=0.0034667 A, runtime=530.77 h, c_rate=0.0015072 |
| 119 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 120 | selection | `power_motors.battery_runtime` | capacity=1.1 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1.1 Ah, current=0.0034667 A, runtime=253.85 h, c_rate=0.0031515 |
| 121 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 122 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 123 | selection | `power_motors.battery_runtime` | capacity=1.1 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1.1 Ah, current=0.0034667 A, runtime=253.85 h, c_rate=0.0031515 |
| 124 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 125 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 126 | selection | `power_motors.battery_runtime` | capacity=1.1 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1.1 Ah, current=0.0034667 A, runtime=253.85 h, c_rate=0.0031515 |
| 127 | selection | `power_motors.battery_runtime` | capacity=0.45 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=0.45 Ah, current=0.0034667 A, runtime=103.85 h, c_rate=0.0077037 |
| 128 | selection | `power_motors.battery_runtime` | capacity=0.5 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=0.5 Ah, current=0.0034667 A, runtime=115.38 h, c_rate=0.0069333 |
| 129 | selection | `power_motors.battery_runtime` | capacity=0.6 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=0.6 Ah, current=0.0034667 A, runtime=138.46 h, c_rate=0.0057778 |
| 130 | selection | `power_motors.battery_runtime` | capacity=0.65 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=0.65 Ah, current=0.0034667 A, runtime=150 h, c_rate=0.0053333 |
| 131 | selection | `power_motors.battery_runtime` | capacity=0.8 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=0.8 Ah, current=0.0034667 A, runtime=184.62 h, c_rate=0.0043333 |
| 132 | selection | `power_motors.battery_runtime` | capacity=0.85 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=0.85 Ah, current=0.0034667 A, runtime=196.15 h, c_rate=0.0040784 |
| 133 | selection | `power_motors.battery_runtime` | capacity=0.95 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=0.95 Ah, current=0.0034667 A, runtime=219.23 h, c_rate=0.0036491 |
| 134 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 135 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 136 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 137 | selection | `power_motors.battery_runtime` | capacity=3.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=3 Ah, current=0.0034667 A, runtime=692.31 h, c_rate=0.0011556 |
| 138 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.003466666666666667 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0034667 A, runtime=230.77 h, c_rate=0.0034667 |
| 139 | housing | `materials.filament_properties` | material=petg_bambu_basic | name=Bambu Lab PETG Basic (TDS V2.0), density=1250 kg/m^3, tensile_modulus_xy=1460 MPa, tensile_strength_xy=48 MPa |
| 140 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=52.160091 cm^3, surface_area=416.367642 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2500 g/cm^3 | deposited_volume=50.513 cm^3, mass=63.141 g, filament_length=21.001 m, shell_volume=49.964 cm^3 |
| 141 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=10.296474 cm^3, surface_area=95.390556 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2500 g/cm^3 | deposited_volume=10.296 cm^3, mass=12.871 g, filament_length=4.2808 m, shell_volume=10.296 cm^3 |
| 142 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=113.853945 cm^3, surface_area=988.330422 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2500 g/cm^3 | deposited_volume=113.85 cm^3, mass=142.32 g, filament_length=47.335 m, shell_volume=113.85 cm^3 |