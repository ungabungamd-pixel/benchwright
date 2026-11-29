# Calculations

This run made 7 engcalc calculations with 3 calculators. The first part says what each calculator does, its formula, its sources and its last result in this run. The second part lists every run in order with its inputs and outputs.

## What each calculator does

### `power_motors.battery_runtime`: Battery runtime, capacity or current (Ah / A / h, solve for the missing one)

Formula: `runtime = capacity * usable_fraction / current`; `C-rate = current / (capacity / 1 h)`

Ran 3 times (stages: selection). Last result: capacity = 2 Ah, current = 0.0027422 A, runtime = 583.47 h, c_rate = 0.0013711.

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
| 1 | selection | `power_motors.battery_runtime` | capacity=2.8 A*h, current=0.002742226666666667 A, usable_fraction=0.8 | capacity=2.8 Ah, current=0.0027422 A, runtime=816.85 h, c_rate=0.00097937 |
| 2 | selection | `power_motors.battery_runtime` | capacity=1.2 A*h, current=0.002742226666666667 A, usable_fraction=0.8 | capacity=1.2 Ah, current=0.0027422 A, runtime=350.08 h, c_rate=0.0022852 |
| 3 | selection | `power_motors.battery_runtime` | capacity=2.0 A*h, current=0.002742226666666667 A, usable_fraction=0.8 | capacity=2 Ah, current=0.0027422 A, runtime=583.47 h, c_rate=0.0013711 |
| 4 | housing | `materials.filament_properties` | material=petg_bambu_basic | name=Bambu Lab PETG Basic (TDS V2.0), density=1250 kg/m^3, tensile_modulus_xy=1460 MPa, tensile_strength_xy=48 MPa |
| 5 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=36.241987 cm^3, surface_area=307.417486 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2500 g/cm^3 | deposited_volume=36.242 cm^3, mass=45.302 g, filament_length=15.068 m, shell_volume=36.242 cm^3 |
| 6 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=16.298298 cm^3, surface_area=147.255356 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2500 g/cm^3 | deposited_volume=16.298 cm^3, mass=20.373 g, filament_length=6.776 m, shell_volume=16.298 cm^3 |
| 7 | housing | `manufacturing.fdm_part_mass_estimate` | part_volume=113.853945 cm^3, surface_area=988.330422 cm^2, shell_thickness=1.2 mm, infill=0.25, density=1.2500 g/cm^3 | deposited_volume=113.85 cm^3, mass=142.32 g, filament_length=47.335 m, shell_volume=113.85 cm^3 |