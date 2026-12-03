# Calculations

This run made 126 engcalc calculations with 3 calculators. The first part says what each calculator does, its formula, its sources and its last result in this run. The second part lists every run in order with its inputs and outputs.

## What each calculator does

### `power_motors.battery_runtime`: Battery runtime, capacity or current (Ah / A / h, solve for the missing one)

Formula: `runtime = capacity * usable_fraction / current`; `C-rate = current / (capacity / 1 h)`

Ran 122 times (stages: selection). Last result: capacity = 2.5 Ah, current = 0.0092387 A, runtime = 216.48 h, c_rate = 0.0036955.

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
| 1 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 2 | selection | `power_motors.battery_runtime` | capacity=0.3 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.3 Ah, current=0.0092387 A, runtime=25.978 h, c_rate=0.030796 |
| 3 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 4 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 5 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 6 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 7 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 8 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 9 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 10 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 11 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 12 | selection | `power_motors.battery_runtime` | capacity=0.72 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.72 Ah, current=0.0092387 A, runtime=62.347 h, c_rate=0.012831 |
| 13 | selection | `power_motors.battery_runtime` | capacity=0.3 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.3 Ah, current=0.0092387 A, runtime=25.978 h, c_rate=0.030796 |
| 14 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 15 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0092387 A, runtime=86.593 h, c_rate=0.0092387 |
| 16 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 17 | selection | `power_motors.battery_runtime` | capacity=2.0 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2 Ah, current=0.0092387 A, runtime=173.19 h, c_rate=0.0046193 |
| 18 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 19 | selection | `power_motors.battery_runtime` | capacity=0.85 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.85 Ah, current=0.0092387 A, runtime=73.604 h, c_rate=0.010869 |
| 20 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 21 | selection | `power_motors.battery_runtime` | capacity=0.45 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.45 Ah, current=0.0092387 A, runtime=38.967 h, c_rate=0.02053 |
| 22 | selection | `power_motors.battery_runtime` | capacity=0.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.5 Ah, current=0.0092387 A, runtime=43.296 h, c_rate=0.018477 |
| 23 | selection | `power_motors.battery_runtime` | capacity=0.6 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.6 Ah, current=0.0092387 A, runtime=51.956 h, c_rate=0.015398 |
| 24 | selection | `power_motors.battery_runtime` | capacity=0.65 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.65 Ah, current=0.0092387 A, runtime=56.285 h, c_rate=0.014213 |
| 25 | selection | `power_motors.battery_runtime` | capacity=0.8 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.8 Ah, current=0.0092387 A, runtime=69.274 h, c_rate=0.011548 |
| 26 | selection | `power_motors.battery_runtime` | capacity=0.85 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.85 Ah, current=0.0092387 A, runtime=73.604 h, c_rate=0.010869 |
| 27 | selection | `power_motors.battery_runtime` | capacity=0.95 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.95 Ah, current=0.0092387 A, runtime=82.263 h, c_rate=0.0097249 |
| 28 | selection | `power_motors.battery_runtime` | capacity=1.0 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=1 Ah, current=0.0092387 A, runtime=86.593 h, c_rate=0.0092387 |
| 29 | selection | `power_motors.battery_runtime` | capacity=0.3 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.3 Ah, current=0.0092387 A, runtime=25.978 h, c_rate=0.030796 |
| 30 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 31 | selection | `power_motors.battery_runtime` | capacity=3.8 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3.8 Ah, current=0.0092387 A, runtime=329.05 h, c_rate=0.0024312 |
| 32 | selection | `power_motors.battery_runtime` | capacity=3.0 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3 Ah, current=0.0092387 A, runtime=259.78 h, c_rate=0.0030796 |
| 33 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 34 | selection | `power_motors.battery_runtime` | capacity=0.4 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.4 Ah, current=0.0092387 A, runtime=34.637 h, c_rate=0.023097 |
| 35 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 36 | selection | `power_motors.battery_runtime` | capacity=0.75 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.75 Ah, current=0.0092387 A, runtime=64.944 h, c_rate=0.012318 |
| 37 | selection | `power_motors.battery_runtime` | capacity=0.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.5 Ah, current=0.0092387 A, runtime=43.296 h, c_rate=0.018477 |
| 38 | selection | `power_motors.battery_runtime` | capacity=0.21 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.21 Ah, current=0.0092387 A, runtime=18.184 h, c_rate=0.043994 |
| 39 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 40 | selection | `power_motors.battery_runtime` | capacity=0.8 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.8 Ah, current=0.0092387 A, runtime=69.274 h, c_rate=0.011548 |
| 41 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 42 | selection | `power_motors.battery_runtime` | capacity=0.15 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.15 Ah, current=0.0092387 A, runtime=12.989 h, c_rate=0.061591 |
| 43 | selection | `power_motors.battery_runtime` | capacity=0.3 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.3 Ah, current=0.0092387 A, runtime=25.978 h, c_rate=0.030796 |
| 44 | selection | `power_motors.battery_runtime` | capacity=0.95 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.95 Ah, current=0.0092387 A, runtime=82.263 h, c_rate=0.0097249 |
| 45 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 46 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 47 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 48 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 49 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 50 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 51 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 52 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 53 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 54 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 55 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 56 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 57 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 58 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 59 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 60 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 61 | selection | `power_motors.battery_runtime` | capacity=5.0 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=5 Ah, current=0.0092387 A, runtime=432.96 h, c_rate=0.0018477 |
| 62 | selection | `power_motors.battery_runtime` | capacity=1.85 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=1.85 Ah, current=0.0092387 A, runtime=160.2 h, c_rate=0.0049939 |
| 63 | selection | `power_motors.battery_runtime` | capacity=0.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.5 Ah, current=0.0092387 A, runtime=43.296 h, c_rate=0.018477 |
| 64 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 65 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 66 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 67 | selection | `power_motors.battery_runtime` | capacity=4.0 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=4 Ah, current=0.0092387 A, runtime=346.37 h, c_rate=0.0023097 |
| 68 | selection | `power_motors.battery_runtime` | capacity=0.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.5 Ah, current=0.0092387 A, runtime=43.296 h, c_rate=0.018477 |
| 69 | selection | `power_motors.battery_runtime` | capacity=0.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.5 Ah, current=0.0092387 A, runtime=43.296 h, c_rate=0.018477 |
| 70 | selection | `power_motors.battery_runtime` | capacity=0.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.5 Ah, current=0.0092387 A, runtime=43.296 h, c_rate=0.018477 |
| 71 | selection | `power_motors.battery_runtime` | capacity=1.1 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=1.1 Ah, current=0.0092387 A, runtime=95.252 h, c_rate=0.0083988 |
| 72 | selection | `power_motors.battery_runtime` | capacity=0.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.5 Ah, current=0.0092387 A, runtime=43.296 h, c_rate=0.018477 |
| 73 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 74 | selection | `power_motors.battery_runtime` | capacity=0.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.5 Ah, current=0.0092387 A, runtime=43.296 h, c_rate=0.018477 |
| 75 | selection | `power_motors.battery_runtime` | capacity=0.28 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.28 Ah, current=0.0092387 A, runtime=24.246 h, c_rate=0.032995 |
| 76 | selection | `power_motors.battery_runtime` | capacity=0.35 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.35 Ah, current=0.0092387 A, runtime=30.307 h, c_rate=0.026396 |
| 77 | selection | `power_motors.battery_runtime` | capacity=0.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.5 Ah, current=0.0092387 A, runtime=43.296 h, c_rate=0.018477 |
| 78 | selection | `power_motors.battery_runtime` | capacity=0.3 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.3 Ah, current=0.0092387 A, runtime=25.978 h, c_rate=0.030796 |
| 79 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 80 | selection | `power_motors.battery_runtime` | capacity=0.15 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.15 Ah, current=0.0092387 A, runtime=12.989 h, c_rate=0.061591 |
| 81 | selection | `power_motors.battery_runtime` | capacity=2.6 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.6 Ah, current=0.0092387 A, runtime=225.14 h, c_rate=0.0035533 |
| 82 | selection | `power_motors.battery_runtime` | capacity=0.85 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=0.85 Ah, current=0.0092387 A, runtime=73.604 h, c_rate=0.010869 |
| 83 | selection | `power_motors.battery_runtime` | capacity=1.8 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=1.8 Ah, current=0.0092387 A, runtime=155.87 h, c_rate=0.0051326 |
| 84 | selection | `power_motors.battery_runtime` | capacity=3.0 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3 Ah, current=0.0092387 A, runtime=259.78 h, c_rate=0.0030796 |
| 85 | selection | `power_motors.battery_runtime` | capacity=3.0 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3 Ah, current=0.0092387 A, runtime=259.78 h, c_rate=0.0030796 |
| 86 | selection | `power_motors.battery_runtime` | capacity=3.0 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3 Ah, current=0.0092387 A, runtime=259.78 h, c_rate=0.0030796 |
| 87 | selection | `power_motors.battery_runtime` | capacity=4.2 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=4.2 Ah, current=0.0092387 A, runtime=363.69 h, c_rate=0.0021997 |
| 88 | selection | `power_motors.battery_runtime` | capacity=3.4 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3.4 Ah, current=0.0092387 A, runtime=294.41 h, c_rate=0.0027173 |
| 89 | selection | `power_motors.battery_runtime` | capacity=3.3 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3.3 Ah, current=0.0092387 A, runtime=285.76 h, c_rate=0.0027996 |
| 90 | selection | `power_motors.battery_runtime` | capacity=2.2 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.2 Ah, current=0.0092387 A, runtime=190.5 h, c_rate=0.0041994 |
| 91 | selection | `power_motors.battery_runtime` | capacity=2.0 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2 Ah, current=0.0092387 A, runtime=173.19 h, c_rate=0.0046193 |
| 92 | selection | `power_motors.battery_runtime` | capacity=1.8 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=1.8 Ah, current=0.0092387 A, runtime=155.87 h, c_rate=0.0051326 |
| 93 | selection | `power_motors.battery_runtime` | capacity=2.2 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.2 Ah, current=0.0092387 A, runtime=190.5 h, c_rate=0.0041994 |
| 94 | selection | `power_motors.battery_runtime` | capacity=3.4 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3.4 Ah, current=0.0092387 A, runtime=294.41 h, c_rate=0.0027173 |
| 95 | selection | `power_motors.battery_runtime` | capacity=2.4 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.4 Ah, current=0.0092387 A, runtime=207.82 h, c_rate=0.0038494 |
| 96 | selection | `power_motors.battery_runtime` | capacity=3.2 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3.2 Ah, current=0.0092387 A, runtime=277.1 h, c_rate=0.0028871 |
| 97 | selection | `power_motors.battery_runtime` | capacity=6.8 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=6.8 Ah, current=0.0092387 A, runtime=588.83 h, c_rate=0.0013586 |
| 98 | selection | `power_motors.battery_runtime` | capacity=3.0 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3 Ah, current=0.0092387 A, runtime=259.78 h, c_rate=0.0030796 |
| 99 | selection | `power_motors.battery_runtime` | capacity=2.0 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2 Ah, current=0.0092387 A, runtime=173.19 h, c_rate=0.0046193 |
| 100 | selection | `power_motors.battery_runtime` | capacity=3.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3.5 Ah, current=0.0092387 A, runtime=303.07 h, c_rate=0.0026396 |
| 101 | selection | `power_motors.battery_runtime` | capacity=2.6 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.6 Ah, current=0.0092387 A, runtime=225.14 h, c_rate=0.0035533 |
| 102 | selection | `power_motors.battery_runtime` | capacity=3.4 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3.4 Ah, current=0.0092387 A, runtime=294.41 h, c_rate=0.0027173 |
| 103 | selection | `power_motors.battery_runtime` | capacity=3.12 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3.12 Ah, current=0.0092387 A, runtime=270.17 h, c_rate=0.0029611 |
| 104 | selection | `power_motors.battery_runtime` | capacity=3.0 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3 Ah, current=0.0092387 A, runtime=259.78 h, c_rate=0.0030796 |
| 105 | selection | `power_motors.battery_runtime` | capacity=3.4 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3.4 Ah, current=0.0092387 A, runtime=294.41 h, c_rate=0.0027173 |
| 106 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 107 | selection | `power_motors.battery_runtime` | capacity=1.2 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=1.2 Ah, current=0.0092387 A, runtime=103.91 h, c_rate=0.0076989 |
| 108 | selection | `power_motors.battery_runtime` | capacity=3.0 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3 Ah, current=0.0092387 A, runtime=259.78 h, c_rate=0.0030796 |
| 109 | selection | `power_motors.battery_runtime` | capacity=3.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3.5 Ah, current=0.0092387 A, runtime=303.07 h, c_rate=0.0026396 |
| 110 | selection | `power_motors.battery_runtime` | capacity=3.2 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3.2 Ah, current=0.0092387 A, runtime=277.1 h, c_rate=0.0028871 |
| 111 | selection | `power_motors.battery_runtime` | capacity=3.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3.5 Ah, current=0.0092387 A, runtime=303.07 h, c_rate=0.0026396 |
| 112 | selection | `power_motors.battery_runtime` | capacity=18.65 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=18.65 Ah, current=0.0092387 A, runtime=1615 h, c_rate=0.00049537 |
| 113 | selection | `power_motors.battery_runtime` | capacity=3.4 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3.4 Ah, current=0.0092387 A, runtime=294.41 h, c_rate=0.0027173 |
| 114 | selection | `power_motors.battery_runtime` | capacity=3.4 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3.4 Ah, current=0.0092387 A, runtime=294.41 h, c_rate=0.0027173 |
| 115 | selection | `power_motors.battery_runtime` | capacity=3.0 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3 Ah, current=0.0092387 A, runtime=259.78 h, c_rate=0.0030796 |
| 116 | selection | `power_motors.battery_runtime` | capacity=3.4 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3.4 Ah, current=0.0092387 A, runtime=294.41 h, c_rate=0.0027173 |
| 117 | selection | `power_motors.battery_runtime` | capacity=3.3 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3.3 Ah, current=0.0092387 A, runtime=285.76 h, c_rate=0.0027996 |
| 118 | selection | `power_motors.battery_runtime` | capacity=3.4 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3.4 Ah, current=0.0092387 A, runtime=294.41 h, c_rate=0.0027173 |
| 119 | selection | `power_motors.battery_runtime` | capacity=2.6 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.6 Ah, current=0.0092387 A, runtime=225.14 h, c_rate=0.0035533 |
| 120 | selection | `power_motors.battery_runtime` | capacity=3.0 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3 Ah, current=0.0092387 A, runtime=259.78 h, c_rate=0.0030796 |
| 121 | selection | `power_motors.battery_runtime` | capacity=3.0 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=3 Ah, current=0.0092387 A, runtime=259.78 h, c_rate=0.0030796 |
| 122 | selection | `power_motors.battery_runtime` | capacity=2.5 A*h, current=0.009238666666666668 A, usable_fraction=0.8 | capacity=2.5 Ah, current=0.0092387 A, runtime=216.48 h, c_rate=0.0036955 |
| 123 | housing | `materials.filament_properties` | material=petg_bambu_basic | name=Bambu Lab PETG Basic (TDS V2.0), density=1250 kg/m^3, tensile_modulus_xy=1460 MPa, tensile_strength_xy=48 MPa |
| 124 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=33.312643 cm^3, surface_area=281.470286 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2500 g/cm^3 | deposited_volume=33.313 cm^3, mass=41.641 g, filament_length=13.85 m, shell_volume=33.313 cm^3 |
| 125 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=14.197434 cm^3, surface_area=129.122556 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2500 g/cm^3 | deposited_volume=14.197 cm^3, mass=17.747 g, filament_length=5.9026 m, shell_volume=14.197 cm^3 |
| 126 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=113.853945 cm^3, surface_area=988.330422 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2500 g/cm^3 | deposited_volume=113.85 cm^3, mass=142.32 g, filament_length=47.335 m, shell_volume=113.85 cm^3 |