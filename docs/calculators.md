# Calculators

Every number Benchwright designs with comes out of an engcalc calculator: a named formula with its inputs, its sources and its limits. A run writes `calculations.md` and `calculations.jsonl` with every call it made, in order. This page lists the calculators Benchwright uses, what each one decides and which check stops the run if the answer is wrong. The last part lists every electrical calculator in engcalc, used or not, so you can call any of them yourself.

## Calling a calculator yourself

From an MCP client (Lemonade, Claude, any agent), Benchwright's MCP server has `calc_search` to find one and `calc_run` to run it (start the server with `benchwright mcp`). The answer comes back with units, warnings and sources.

From Python:

```python
from engcalc.core.registry import default_registry
r = default_registry()
r.get("pcb_signal.via_current_capacity").run({"drill_diameter": "0.3 mm", "plating_thickness": "20 um", "temp_rise": "30 K", "count": "1"})
```

## The calculators Benchwright uses

Each entry gives the formula, what it decides in a design, the checks it feeds and its sources. A check named in the report as FAIL stops the run (exit 4) unless you pass `--allow` for it.

### Propulsion

**`fluids.standard_atmosphere`**: US Standard Atmosphere 1976: T, p, density, speed of sound vs altitude (to 80 km)

Air density at the altitude and temperature you fly at, which every thrust and power figure scales with.

Formula: `H = r0 Z / (r0 + Z), r0 = 6356766 m  [1]`; `T = T_b + L_b (H - H_b) with layer bases H_b = 0, 11, 20, 32, 47, 51, 71 km' and L_b = -6.5, 0, +1.0, +2.8, 0, -2.8, -2.0 K/km'  [1]`; `p = p_b (T_b/T)^(g0 M0/(R* L_b)) if L_b != 0; p = p_b exp(-g0 M0 (H - H_b)/(R* T_b)) if L_b = 0  [1]`; `rho = p M0/(R* T); a = sqrt(1.4 R* T/M0); mu = 1.458e-6 T^1.5/(T + 110.4)  [2]`

Sources: U.S. Standard Atmosphere, 1976, NOAA / NASA / U.S. Air Force, NOAA-S/T 76-1562, U.S. Government Printing Office, Washington DC (1976), Part 1, Table 4 (layer base geopotential heights and molecular-scale temperature gradients), Eqs. 18 (geopotential H = r0 Z/(r0 + Z)), 23 (T = T_b + L_b (H - H_b)), 33a/33b (pressure), 17 (gravity g = g0 (r0/(r0+Z))^2), r0 = 6356.766 km; U.S. Standard Atmosphere, 1976, NOAA / NASA / U.S. Air Force, NOAA-S/T 76-1562, U.S. Government Printing Office, Washington DC (1976), Part 1, Sec. 1.2 / 1.3: Eq. 42 (density rho = P M0/(R* T)), Eq. 50 (speed of sound), Eq. 51 (Sutherland viscosity, beta = 1.458e-6, S = 110.4 K), Eq. 53 (thermal conductivity); constants R* = 8.31432 J/(mol K), M0 = 28.9644 g/mol, gamma = 1.4.

**`power_motors.propeller_static_thrust`**: Propeller thrust, power and torque from C_T and C_P at a given rpm

Thrust each motor and prop pair makes at a given throttle.

Formula: `n = rpm / 60  [1]`; `T = C_T rho n^2 D^4  [1]`; `P = C_P rho n^3 D^5  [1]`; `Q = P / (2 pi n)`

Feeds: PROP-TW.

Sources: B. W. McCormick, Aerodynamics, Aeronautics, and Flight Mechanics, 2nd ed., John Wiley & Sons (1995), Ch. 6 'Propellers' (thrust and power coefficients C_T = T / (rho n^2 D^4), C_P = P / (rho n^3 D^5), n in rev/s); J. B. Brandt, R. W. Deters, G. K. Ananda, O. D. Dantsker, M. S. Selig, UIUC Propeller Database, definitions of C_T and C_P (same as McCormick) and measured static C_T, C_P for small propellers; J. G. Leishman, Principles of Helicopter Aerodynamics, 2nd ed., Cambridge University Press (2006), Ch. 2 'Fundamentals of Rotor Aerodynamics' (momentum theory in hover: induced velocity v_h = sqrt(T / (2 rho A)), ideal power P = T^(3/2) / sqrt(2 rho A); disk loading; figure of merit FM = ideal power / actual power).

**`power_motors.rotor_hover_power`**: Rotor / propeller hover power from momentum theory (with figure of merit)

Electrical power to hover at the full weight, from momentum theory and the motor's efficiency.

Formula: `v_h = sqrt(T / (2 rho A))  [1]`; `P_ideal = T^(3/2) / sqrt(2 rho A)  [1]`; `P_shaft = P_ideal / FM  [1]`

Feeds: PROP-ENDURANCE.

Sources: J. G. Leishman, Principles of Helicopter Aerodynamics, 2nd ed., Cambridge University Press (2006), Ch. 2 'Fundamentals of Rotor Aerodynamics' (momentum theory in hover: induced velocity v_h = sqrt(T / (2 rho A)), ideal power P = T^(3/2) / sqrt(2 rho A); disk loading; figure of merit FM = ideal power / actual power); J. B. Brandt, R. W. Deters, G. K. Ananda, O. D. Dantsker, M. S. Selig, UIUC Propeller Database, definitions of C_T and C_P (same as McCormick) and measured static C_T, C_P for small propellers.

**`power_motors.multirotor_thrust_to_weight`**: Multirotor thrust-to-weight ratio and hover throttle margin

Thrust-to-weight ratio, so the drone can climb, turn and fight wind.

Formula: `W = m g  [1]`; `T/W = n T_max / W`; `hover fraction = W / (n T_max)`

Feeds: PROP-TW.

Sources: D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014), Ch. 5-6 (Newton's second law; weight and normal force on an incline; friction).

**`power_motors.battery_runtime_power`**: Battery runtime for a constant-power load (Wh, through a converter)

Flight time from the pack's usable energy and the hover power.

Formula: `E = V * C`; `E_usable = E * usable_fraction`; `runtime = E_usable * efficiency / P_load`; `I_batt = P_load / (efficiency * V)`

Feeds: PROP-ENDURANCE, REQ-FLIGHT-TIME.

Sources: T. B. Reddy (ed.), Linden's Handbook of Batteries, 4th ed., McGraw-Hill (2011), Ch. 1 'Basic Concepts' (cell and battery, capacity in ampere-hours, energy in watt-hours = voltage x ampere-hours, discharge rate); R. W. Erickson, D. Maksimovic, Fundamentals of Power Electronics, 2nd ed., Kluwer Academic (2001), Ch. 1 'Introduction' (efficiency eta = P_out / P_in, loss P_loss = P_in - P_out).

**`power_motors.battery_c_rate`**: Battery C-rate <-> current (It = Cn / 1 h)

Whether the pack can deliver the full-throttle current without sagging or overheating.

Formula: `It = Cn / 1 h`; `I = c_rate * It`; `t = 1 h / c_rate`

Feeds: BAT-CRATE.

Sources: IEC 61434:1996, Secondary cells and batteries containing alkaline or other non-acid electrolytes - Guide to designation of current in alkaline secondary cell and battery standards, reference test current It = Cn / 1 h (It in A, Cn = rated capacity in Ah); T. B. Reddy (ed.), Linden's Handbook of Batteries, 4th ed., McGraw-Hill (2011), Ch. 1 'Basic Concepts' (cell and battery, capacity in ampere-hours, energy in watt-hours = voltage x ampere-hours, discharge rate).

### Frame and claw

**`materials.filament_properties`**: 3D-printing filament properties (PLA, PETG, ABS, ASA, PC, TPU, nylon): X-Y and Z strength

Strength, stiffness and density of each printable material, from the maker's data sheet.

Formula: `values = row(materials.fdm_filaments, material)`; `density [kg/m^3] = density [g/cm^3] * 1000`; `z_to_xy_strength_ratio = tensile_strength_z / tensile_strength_xy`

Feeds: ARM-SF, ARM-SAG, ARM-FREQ.

Sources: Bambu Lab, Bambu Filament Technical Data Sheets (PLA Basic V2.0, PETG Basic V2.0, PC V3.0, TPU 95A V3.0, PAHT-CF V2.0), Physical and Mechanical Properties tables; Polymaker, Technical Data Sheets (PolyLite ABS V5.5, ASA V6.0, PolyMide CoPA V5.4), Physical, Thermal and Mechanical Properties tables.

**`mechanics_solids.section_rectangle`**: Section properties of a solid rectangle (A, I, S, Z, r, torsion J)

Area and second moment of the arm's cross-section.

Formula: `A = b h`; `I_x = b h^3 / 12, I_y = h b^3 / 12`; `S = I / c with c = half depth`; `Z_x = b h^2 / 4  [2]`

Feeds: ARM-SF, ARM-SAG.

Sources: J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013), App. E (properties of plane areas) and App. D / Ch. 12 (centroids, moments of inertia, parallel-axis theorem I = I_c + A d^2); J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013), Ch. 6 (inelastic bending: plastic modulus Z, rectangle Z = b h^2 / 4, circle Z = d^3 / 6, doubly symmetric I-section); W. C. Young, R. G. Budynas, A. M. Sadegh, Roark's Formulas for Stress and Strain, 8th ed., McGraw-Hill (2012), Table 10.7 (formulas for torsional properties and stresses in thick-walled sections), case 4 (solid rectangular section).

**`mechanics_solids.section_circle`**: Section properties of a solid round bar or round tube (A, I, J, S, Z, r)

The same for round tube arms.

Formula: `A = pi (do^2 - di^2) / 4`; `I = pi (do^4 - di^4) / 64`; `J = 2 I`; `S = 2 I / do`

Feeds: ARM-SF, ARM-SAG.

Sources: J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013), App. E (properties of plane areas) and App. D / Ch. 12 (centroids, moments of inertia, parallel-axis theorem I = I_c + A d^2); J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013), Ch. 6 (inelastic bending: plastic modulus Z, rectangle Z = b h^2 / 4, circle Z = d^3 / 6, doubly symmetric I-section).

**`mechanics_solids.bending_stress`**: Bending (flexure) stress sigma = M c / I = M / S

Stress at the arm root under full thrust, against the material's layer strength.

Formula: `sigma = M c / I = M / S`

Feeds: ARM-SF.

Sources: J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013), Ch. 5 (normal stresses in beams, flexure formula sigma = M y / I, section modulus S = I / c).

**`mechanics_solids.beam_cantilever_point_load`**: Cantilever beam, point load at the tip or at distance a from the wall

How far the arm tip bends under full thrust; also the claw fingers under the payload.

Formula: `M_wall = P a`; `delta_tip = P a^2 (3 L - a) / (6 E I)`; `delta(a) = P a^3 / (3 E I)`; `theta_tip = P a^2 / (2 E I)`

Feeds: ARM-SAG, GRIP-JAW-STRESS.

Sources: J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013), App. H (deflections and slopes of beams), Table H-1 (cantilever beams) and Table H-2 (simple beams); W. C. Young, R. G. Budynas, A. M. Sadegh, Roark's Formulas for Stress and Strain, 8th ed., McGraw-Hill (2012), Table 8.1 (shear, moment, slope and deflection formulas for elastic straight beams): case 1 concentrated intermediate load, case 2 distributed load, case 3 concentrated moment; end conditions a (free-fixed), c (simply supported-fixed), d (fixed-fixed), e (simply supported both ends); R. G. Budynas, J. K. Nisbett, Shigley's Mechanical Engineering Design, 10th ed., McGraw-Hill Education (2015), Table A-9 (shear, moment and deflection of beams).

**`dynamics_vibration.beam_point_mass_frequency`**: Natural frequency of a beam carrying a point mass (cantilever, simply supported, fixed)

The arm's first bending mode, kept away from the motor's rotation rate so it doesn't resonate.

Formula: `cantilever: k = 3 E I / L^3, m_eff = M + 33/140 m_b`; `simply supported (mid-span): k = 48 E I / L^3, m_eff = M + 17/35 m_b`; `clamped-clamped (mid-span): k = 192 E I / L^3, m_eff = M + 13/35 m_b`; `omega_n = sqrt(k / m_eff)`

Feeds: ARM-FREQ.

Sources: S. S. Rao, Mechanical Vibrations, 5th ed. (SI), Pearson Prentice Hall (2011), Sec. 2.5 (Rayleigh's energy method: effect of the mass of the spring / beam; cantilever with tip mass, effective beam mass 0.23 m); S. S. Rao, Mechanical Vibrations, 5th ed. (SI), Pearson Prentice Hall (2011), Sec. 1.7 (spring elements: equivalent stiffness of beams, rods and shafts); J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013), Appendix H, Tables H-1 and H-2 (deflections and slopes of cantilever and simple beams).

**`manufacturing.fdm_part_mass_estimate`**: 3D printed part: estimated plastic used, mass and filament length (shells + infill %)

Mass of every printed part from its CAD volume, walls and infill.

Formula: `V_shell = min(A_s * t_shell, V)`; `V_core = V - V_shell`; `V_dep = V_shell + f_infill * V_core  (infill % refers to the interior volume)  [1]`; `m = rho * V_dep  [3]`

Feeds: MASS-MATCH.

Sources: OrcaSlicer wiki, Strength settings - Infill (web page), accessed 2026, sparse infill density 'is usually calculated as a percentage of the total infill volume, not the total print volume'; not all patterns interpret density the same way; Slic3r Manual, Print settings (web page), accessed 2026, fill density from 0 % to 100 %; BIPM, The International System of Units (SI Brochure), 9th ed. (2019), Table 5 (mass density kg/m^3: mass = density x volume).

**`machine_elements.gear_train_ratio`**: Gear train value and overall ratio from driver and driven tooth counts

Claw gear ratio between the servo pinion and the jaws.

Formula: `e = prod(N_driver) / prod(N_driven);  n_out = e n_in  [1]`; `T_out = T_in / e * eta^stages`

Feeds: GRIP-TORQUE.

Sources: R. G. Budynas, J. K. Nisbett, Shigley's Mechanical Engineering Design, 10th ed., McGraw-Hill Education (2015), Sec. 13-13 (Gear Trains): train value e = product of driving teeth / product of driven teeth, (train value).

**`mechanics_solids.pin_shear_bearing`**: Pin / bolt / rivet in single or double shear: shear and bearing stress

Shear and bearing stress on the claw's hinge pins.

Formula: `A_s = n pi d^2 / 4 (n = 1 single, 2 double)`; `tau = F / A_s`; `sigma_b = F / (d t)`

Feeds: GRIP-PIN.

Sources: J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013), Ch. 1 (shear stress and strain; average shear stress tau = V / A, bearing stress sigma_b = F / (d t), single and double shear).

**`optics_cameras.ground_sample_distance`**: Ground sample distance (GSD, mm per pixel) and image footprint

What one pixel of the down camera covers on the ground, so you can line the claw up.

Formula: `photo scale S = f / H (pinhole); GSD = p H / f  [1]`; `thin lens focused at D: GSD = p (D - f) / f  [2]`; `footprint = pixels x GSD`; `p = sensor_width / image_width_px when the pitch is not given`

Feeds: REQ-CLAW.

Sources: P. R. Wolf, B. A. Dewitt, B. E. Wilkinson, Elements of Photogrammetry with Applications in GIS, 4th ed., McGraw-Hill (2014), Ch. 6 'Vertical Photographs' (scale of a vertical photograph S = f / H' over flat terrain; ground distance = image distance / S); E. Hecht, Optics, 5th ed., Pearson (2017), Ch. 5 'Geometrical Optics', Sec. 5.2 'Lenses' (thin-lens / Gaussian lens equation 1/f = 1/s_o + 1/s_i, Newtonian form x_o x_i = f^2, transverse magnification M_T = -s_i/s_o, real-is-positive sign convention).

**`dynamics_vibration.center_of_mass`**: Centre of mass (CG) of a set of point masses / parts in 3-D

Centre of gravity of the whole build, against the thrust centre.

Formula: `M = sum m_i`; `x_cm = sum(m_i x_i) / M (same for y, z)`

Feeds: CG-OFFSET, GRIP-CG-SHIFT.

Sources: D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014), Ch. 9, Sec. 9-1, Eqs. 9-5 to 9-8 (center of mass of a system of particles).

### Wiring

**`electrical_circuits.wire_ampacity_nec`**: Copper conductor ampacity (NEC Table 310.16) with ambient and bundling correction

Smallest gauge that carries each lead's current without overheating.

Formula: `I = I_table * sqrt((T_c - T_a)/(T_c - 30 degC)) * F_bundle`; `F_bundle: 1-3: 1.00; 4-6: 0.80; 7-9: 0.70; 10-20: 0.50; 21-30: 0.45; 31-40: 0.40; 41+: 0.35`

Feeds: HARNESS-DROP.

Sources: NFPA 70, National Electrical Code, 2023 ed., National Fire Protection Association (2022), Table 310.16 (ampacities of insulated conductors, 30 degC ambient, not more than three current-carrying conductors); NFPA 70, National Electrical Code, 2023 ed., National Fire Protection Association (2022), Sec. 310.15(B), Equation 310.15(B) (ambient temperature correction I' = I sqrt((Tc - Ta')/(Tc - Ta))); NFPA 70, National Electrical Code, 2023 ed., National Fire Protection Association (2022), Table 310.15(C)(1) (adjustment factors for more than three current-carrying conductors).

**`electrical_circuits.wire_burst_temperature`**: Copper wire temperature after a current burst (adiabatic, IEC 60949)

Thickens a power wire until it stays under 150 degC through a 5 s full-throttle burst from 40 degC.

Formula: `I^2 t = K^2 S^2 ln((theta_f + beta)/(theta_i + beta))  =>  theta_f = (theta_i + beta) exp(I^2 t / (K^2 S^2)) - beta`; `copper: K = 226 A s^0.5/mm^2, beta = 234.5 degC`

Feeds: HARNESS-BURST.

Sources: IEC 60949:1988+A1:2008, Calculation of thermally permissible short-circuit currents, taking into account non-adiabatic heating effects, Sec. 3 (adiabatic equation), Table I (copper: K = 226 A s^0.5/mm^2, beta = 234.5 degC); ASTM B258-18, Standard Specification for Standard Nominal Diameters and Cross-Sectional Areas of AWG Sizes of Solid Round Wires Used as Electrical Conductors (2018), Table 1.

**`electrical_circuits.wire_size_for_voltage_drop`**: Minimum copper wire size / gauge for a current, run length and allowed voltage drop

Gauge that keeps each lead's voltage drop under its limit.

Formula: `k = 2 (DC / single-phase) or sqrt(3) (three-phase)`; `A_min = k I L rho(T) / V_d,max`; `metric: R_max,20(class) (1 + 0.00393 (T - 20)) * k I L <= V_d,max`

Feeds: HARNESS-DROP, HARNESS-SMALL-DROP.

Sources: IEC 60028:1925, International standard of resistance for copper, standard annealed copper at 20 degC: resistivity 1/58 ohm*mm^2/m, temperature coefficient 0.00393 per K; ASTM B258-18, Standard Specification for Standard Nominal Diameters and Cross-Sectional Areas of AWG Sizes of Solid Round Wires Used as Electrical Conductors (2018), AWG definition: geometric progression of 39 steps from 0000 (0.4600 in) to 36 (0.0050 in), d = 0.005 in * 92^((36 - n)/39); Table 1; IEC 60228:2004, Conductors of insulated cables, Table 2 (class 2 conductors) and Table 3 (class 5 conductors), maximum DC resistance at 20 degC.

**`electrical_circuits.wire_voltage_drop`**: Cable voltage drop and power loss (DC, single-phase, three-phase)

The drop each chosen wire actually has at its length and current.

Formula: `R_1 = rho(T) L / A (one conductor)`; `DC / single-phase: V_d = 2 I R_1, P = 2 I^2 R_1`; `three-phase: V_d = sqrt(3) I R_1, P = 3 I^2 R_1`

Feeds: HARNESS-DROP, HARNESS-SMALL-DROP.

Sources: J. W. Nilsson, S. A. Riedel, Electric Circuits, 11th ed., Pearson (2019), Sec. 2.2 (Ohm's law v = iR, p = i^2 R = v^2/R); Sec. 1.6 (power p = vi); IEC 60028:1925, International standard of resistance for copper, standard annealed copper at 20 degC: resistivity 1/58 ohm*mm^2/m, temperature coefficient 0.00393 per K; J. W. Nilsson, S. A. Riedel, Electric Circuits, 11th ed., Pearson (2019), Sec. 11.6 (power calculations in balanced three-phase circuits).

**`power_motors.converter_power_balance`**: DC-DC converter input power, input current and loss from efficiency

Battery-side current of each 5 V converter from its load and efficiency, which sizes its input wire and feed trace.

Formula: `eta = P_out / P_in  [1]`; `P_loss = P_in - P_out`; `I_in = P_in / Vin`

Feeds: HARNESS-DROP, BOARD-FEED-TRACE.

Sources: R. W. Erickson, D. Maksimovic, Fundamentals of Power Electronics, 2nd ed., Kluwer Academic (2001), Ch. 1 'Introduction' (efficiency eta = P_out / P_in, loss P_loss = P_in - P_out).

**`electrical_circuits.connector_current_rating`**: Connector current check against continuous and burst ratings, smallest that fits

Battery connector current at hover and at full throttle, against its derated rating.

Formula: `continuous_use = i_continuous / (derating x I_rated,cont)`; `peak_use = i_peak / I_rated,peak`; `fits when both <= 100 %`

Feeds: CONNECTOR-CONT, CONNECTOR-PEAK.

Sources: Benchwright compilation (2026) of AMASS XT-series and J.S.T. SH/GH/PH/XH headline current ratings, table electrical_circuits.connector_current_ratings (continuous and burst rating per connector family); NASA Preferred Reliability Practice PD-ED-1201, EEE Parts Derating, Table 1, Typical Part Derating Guidelines: capacitors max. 60 % of rated voltage; semiconductor devices max. 75 % of rated voltage.

### Power board and bus

**`electrical_circuits.dc_bus_voltage_ratings`**: Voltage ratings for a battery bus: TVS diode, electrolytic and ceramic capacitors, MOSFETs

Voltage every part on the battery bus must be rated for: full-charge voltage, spikes, and the derating rule (SD-18, NASA PD-ED-1201).

Formula: `V_work = V_full + V_spike`; `TVS: smallest SMBJ with V_R >= V_full (1 + margin); its V_C is the surge ceiling of the bus`; `electrolytic: V_rated >= max(V_work / derating_e, V_C), rounded up to an offered step`; `ceramic: V_rated >= max(V_work / derating_c, V_C), rounded up to an offered step`

Feeds: PART-RATINGS.

Sources: NSWC Crane, SD-18 Part Requirement and Application Guide, Capacitors Derating, Rev. B (2007), Derating Requirements and Table 1: fixed ceramic chip 60 % of rated voltage below T_S; fixed aluminium electrolytic 70 % below T_S = T_MAX - 30 degC ('apply additional derating where high voltage surges are known to occur'); NASA Preferred Reliability Practice PD-ED-1201, EEE Parts Derating, Table 1, Typical Part Derating Guidelines: capacitors max. 60 % of rated voltage; semiconductor devices max. 75 % of rated voltage.

**`electrical_circuits.motor_bus_capacitor`**: Bulk capacitor for a motor bus: capacitance from the allowed droop, RMS ripple current

Bulk capacitance and ripple current the bus capacitor needs at full throttle.

Formula: `dQ = I_peak D (1 - D) / f_pwm`; `dV = droop x v_bus`; `C_min = dQ / dV, rounded up to E6`; `I_ripple,rms = I_peak sqrt(D (1 - D))`

Feeds: BUS-CAP-RIPPLE.

Sources: R. W. Erickson, D. Maksimovic, Fundamentals of Power Electronics, 2nd ed., Kluwer Academic (2001), Ch. 2 'Principles of Steady-State Converter Analysis' (capacitor charge balance: the input capacitor supplies the switch current above the average input current during the on time, so dQ = I D (1 - D) / f_sw and dV = dQ / C; its RMS current is I sqrt(D (1 - D)), largest at D = 0.5).

**`pcb_signal.trace_current_ipc2221`**: PCB trace current capacity, width or temperature rise (IPC-2221)

Trace width for each current on the board at the allowed temperature rise (IPC-2221).

Formula: `I = k * dT^0.44 * A^0.725   (I in A, dT in degC, A in mil^2)`; `k = 0.048 (external layer), 0.024 (internal layer)`; `A = w * t;  w = A / t;  dT = (I / (k * A^0.725))^(1/0.44);  A = (I / (k * dT^0.44))^(1/0.725)`; `t = 1.4 mil per oz/ft^2 when copper_weight is given  [2]`

Feeds: BOARD-5V-TRACE, BOARD-FEED-TRACE, ESC-PHASE-COPPER.

Sources: IPC-2221B (2012), Generic Standard on Printed Board Design, IPC, Bannockburn IL, Sec. 6.2 (conductor current-carrying capacity) and Fig. 6-4 (conductor sizing charts); chart fit I = k * dT^0.44 * A^0.725 with A in mil^2, k = 0.048 for external and 0.024 for internal conductors; J. A. Mears, National Semiconductor Application Note AN-905, Transmission Line RAPIDESIGNER Operation and Applications Guide (May 1996), Microstrip and stripline Z0 (Side Two): standard copper cladding thicknesses 1/2 oz = 1.78e-3 cm (0.7 mil), 1 oz = 3.556e-3 cm (1.4 mil).

**`pcb_signal.via_current_capacity`**: Via current capacity estimate (IPC-2221 external formula on the barrel area)

Current one via carries, so the 5 V return has enough of them.

Formula: `A = pi * t * (d - t)  (plated barrel: annulus between the drilled diameter d and the finished hole d - 2t)`; `I = 0.048 * dT^0.44 * A^0.725  (A in mil^2, the IPC-2221 external-conductor fit)  [1]`; `I_total = N * I`

Feeds: BOARD-VIA.

Sources: IPC-2221B (2012), Generic Standard on Printed Board Design, IPC, Bannockburn IL, Sec. 6.2 (conductor current-carrying capacity) and Fig. 6-4 (conductor sizing charts); chart fit I = k * dT^0.44 * A^0.725 with A in mil^2, k = 0.048 for external and 0.024 for internal conductors.

**`electrical_circuits.regulator_feedback_divider`**: Adjustable regulator feedback resistors (FB-pin regulators and LM317-style)

Output voltage the 5 V buck's feedback resistors actually set.

Formula: `fb_to_ground: V_out = V_ref (1 + R_top/R_bottom) + I_pin R_top`; `out_to_adj: V_out = V_ref (1 + R_bottom/R_top) + I_pin R_bottom`

Feeds: BOARD-5V-SET.

Sources: J. W. Nilsson, S. A. Riedel, Electric Circuits, 11th ed., Pearson (2019), Sec. 3.3 and 3.4 (voltage-divider and current-divider circuits); J. W. Nilsson, S. A. Riedel, Electric Circuits, 11th ed., Pearson (2019), Sec. 4.2-4.4 (node-voltage method, including voltage sources).

### Motor power stage (esc.py, not generated in v0.1: its high-side gate pad is on the wrong pin)

**`electrical_circuits.mosfet_switch_losses`**: MOSFET switch power loss: conduction, switching and gate-drive losses

Conduction and switching loss in each MOSFET at full current.

Formula: `I_rms = I sqrt(D)`; `P_cond = I_rms^2 R_DS(on)`; `P_sw = V I (t_r + t_f) f_sw / 2`; `P_gate = Q_g V_gs f_sw`

Feeds: ESC-THERMAL.

Sources: D. Graovac, M. Puerschel, A. Kiep, MOSFET Power Losses Calculation Using the Data-Sheet Parameters, Infineon Technologies application note (2006), conduction losses P = R_DS(on) I_rms^2; switching losses with linearised current/voltage transitions E = V I t / 2; gate-charge loss P = Q_g V_gs f_sw.

**`thermal.junction_temperature`**: Junction temperature through a thermal resistance chain (Tj = Ta + P * sum R)

MOSFET junction temperature from that loss and the board's thermal path.

Formula: `T_j = T_a + P * (R_1 + R_2 + ... + R_n)`; `T_node,i = T_a + P * sum_{m>i} R_m`; `margin = T_j,max - T_j (only with T_j,max)`

Feeds: ESC-THERMAL.

Sources: F. P. Incropera, D. P. DeWitt, T. L. Bergman, A. S. Lavine, Fundamentals of Heat and Mass Transfer, 7th ed., John Wiley & Sons (2011), Sec. 3.1.2-3.1.3, Eq. 3.12 (series resistances) and Fig. 3.3 (parallel paths); JEDEC JESD51-12 (2005), Guidelines for Reporting and Using Electronic Package Thermal Information, Sec. 3-4 (definitions of theta_JA, theta_JC and the characterization parameters psi_JT, psi_JB; T_J = T_ref + P * theta or psi).

**`electrical_circuits.mosfet_gate_drive`**: MOSFET gate drive: gate current and Miller-plateau switching times

Gate charge, drive current and bootstrap needs of the gate driver.

Formula: `I_G,on = (V_drive - V_plateau) / R_G`; `I_G,off = V_plateau / R_G`; `t_on = Q_GD / I_G,on, t_off = Q_GD / I_G,off`

Feeds: ESC-GATE-SI.

Sources: D. Graovac, M. Puerschel, A. Kiep, MOSFET Power Losses Calculation Using the Data-Sheet Parameters, Infineon Technologies application note (2006), switching times from the gate charge: gate current (V_drive - V_plateau)/R_G at turn-on and V_plateau/R_G at turn-off; Miller interval t = Q_GD / I_G.

**`electrical_circuits.capacitor_standard_value`**: Nearest standard (E-series) capacitor value, next lower and next higher

Rounds each computed capacitance to a part you can buy (E-series).

Formula: `candidates m * 10^k for the mantissas m of the series`; `nearest = candidate minimising |ln(candidate / value)| (geometric distance)`

Feeds: BOM-SCHEMATIC.

Sources: IEC 60063:2015, Preferred number series for resistors and capacitors, Table 1 (E3, E6, E12, E24) and Table 2 (E48, E96).

**`pcb_signal.trace_inductance`**: Partial self-inductance of a straight PCB trace (Grover bar formula)

Inductance of the power loop's copper.

Formula: `L = 0.2 * l * [ln(2 l / (w + t)) + 0.5 + 0.2235 * (w + t) / l]  (L in nH, l, w, t in mm)  [1]`

Feeds: ESC-SPIKE.

Sources: F. W. Grover, Inductance Calculations: Working Formulas and Tables, Van Nostrand (1946); Dover reprint (1962), straight conductor of rectangular cross-section (Rosa/Grover bar formula): L = 0.002 l [ln(2l/(B + C)) + 1/2 + 0.2235 (B + C)/l] uH, l in cm.

**`electrical_circuits.inductor_voltage_didt`**: Inductor voltage from current slew, v = L di/dt (give any two)

Voltage spike that inductance makes at each switching edge.

Formula: `v = L di/dt`

Feeds: ESC-SPIKE, PART-RATINGS.

Sources: J. W. Nilsson, S. A. Riedel, Electric Circuits, 11th ed., Pearson (2019), Sec. 6.1 (inductor: v = L di/dt, w = L i^2 / 2).

**`pcb_signal.trace_resistance`**: PCB trace DC resistance, voltage drop and power loss (copper, temperature corrected)

Resistance and heat of the phase copper.

Formula: `rho(T) = rho20 * (1 + 0.00393/K * (T - 20 degC))  [1]`; `R = rho(T) * L / (w * t);  R_sheet = rho(T) / t;  squares = L / w  [2]`; `V = I * R;  P = I^2 * R`; `t = 1.4 mil (35.56 um) per oz/ft^2 when copper_weight is given  [3]`

Feeds: ESC-PHASE-COPPER.

Sources: IEC 60028:1925, International Standard of Resistance for Copper, resistivity of standard annealed copper at 20 degC = 1/58 ohm*mm^2/m (0.017241 ohm*mm^2/m); constant-mass temperature coefficient 0.00393 /K at 20 degC; J. W. Nilsson and S. A. Riedel, Electric Circuits, 11th ed., Pearson (2019), Sec. 2.2 (Ohm's law; resistance R = rho*l/A); J. A. Mears, National Semiconductor Application Note AN-905, Transmission Line RAPIDESIGNER Operation and Applications Guide (May 1996), Microstrip and stripline Z0 (Side Two): standard copper cladding thicknesses 1/2 oz = 1.78e-3 cm (0.7 mil), 1 oz = 3.556e-3 cm (1.4 mil).

**`pcb_signal.edge_rate_rules`**: Rise time: knee frequency, bandwidth, edge length, when a trace needs termination

Whether gate traces are short enough for their edge rate to count as lumped.

Formula: `F_knee = 0.5 / Tr  [1]`; `f_3dB = ln(9) / (2 pi Tr) = 0.35 / Tr  [3]`; `edge length l = Tr / t_pd,  t_pd = sqrt(e_eff)/c;  lumped if length < l/6  [2]`

Feeds: ESC-GATE-SI.

Sources: H. W. Johnson and M. Graham, High-Speed Digital Design: A Handbook of Black Magic, Prentice Hall PTR (1993), Sec. 1.1 (knee frequency F_knee = 0.5/T_r); H. W. Johnson and M. Graham, High-Speed Digital Design: A Handbook of Black Magic, Prentice Hall PTR (1993), Ch. 1 (lumped versus distributed systems: a circuit behaves as lumped when its dimensions are below about 1/6 of the effective length of the rising edge, l = T_r / D); J. W. Nilsson and S. A. Riedel, Electric Circuits, 11th ed., Pearson (2019), Sec. 7.2-7.4 (first-order step response v = 1 - exp(-t/tau): 10-90 % rise time tau ln 9; with f_3dB = 1/(2 pi tau): f_3dB = ln 9 / (2 pi T_r) = 0.35/T_r).

**`pcb_signal.propagation_delay`**: Propagation delay and velocity on a PCB trace

Signal delay on the gate and PWM traces.

Formula: `v = c / sqrt(e_eff);  t_pd = sqrt(e_eff) / c;  delay = t_pd * length  [1]`

Feeds: ESC-GATE-SI.

Sources: D. M. Pozar, Microwave Engineering, 3rd ed., John Wiley & Sons (2005), Sec. 2.1 (TEM wave on a line: phase velocity v_p = c/sqrt(e_eff), wavelength lambda = v_p/f, beta = 2 pi/lambda); quasi-TEM PCB lines use the effective permittivity; J. A. Mears, National Semiconductor Application Note AN-905, Transmission Line RAPIDESIGNER Operation and Applications Guide (May 1996), Side Two intrinsic delay: stripline t_pd = sqrt(er)/c (example er = 2.8 -> 56 ps/cm, 142 ps/in).

**`pcb_signal.microstrip_impedance`**: Microstrip impedance or width for a target impedance (Hammerstad-Jensen)

Impedance of those traces over the ground plane.

Formula: `u = w/h;  Z01(u) = (eta0/(2 pi)) ln(f(u)/u + sqrt(1 + (2/u)^2));  f(u) = 6 + (2 pi - 6) exp(-(30.666/u)^0.7528)  [1]`; `e_eff0(u) = (er+1)/2 + (er-1)/2 (1 + 10/u)^(-a b);  a = 1 + ln((u^4 + (u/52)^2)/(u^4 + 0.432))/49 + ln(1 + (u/18.1)^3)/18.7;  b = 0.564 ((er - 0.9)/(er + 3))^0.053`; `du1 = (t/(pi h)) ln(1 + 4 e h / (t coth^2(sqrt(6.517 u))));  dur = (1 + 1/cosh(sqrt(er - 1))) du1/2`; `Z0 = Z01(u + dur)/sqrt(e_eff0(u + dur));  e_eff = e_eff0(u + dur) * (Z01(u + du1)/Z01(u + dur))^2`

Feeds: ESC-GATE-SI.

Sources: E. Hammerstad and O. Jensen, 'Accurate Models for Microstrip Computer-Aided Design', IEEE MTT-S International Microwave Symposium Digest, pp. 407-409 (1980), Z01(u), f(u), e_eff(u, er) with a(u), b(er); finite-thickness corrections du1, dur (u1 = u + du1, ur = u + dur); D. M. Pozar, Microwave Engineering, 3rd ed., John Wiley & Sons (2005), Sec. 2.1 (TEM line: Z0 = sqrt(L/C), v_p = 1/sqrt(L C)); hence C' = sqrt(e_eff)/(c Z0), L' = Z0 sqrt(e_eff)/c, t_pd = sqrt(e_eff)/c.

## Electrical calculators in engcalc

These are all of engcalc's electrical, power and PCB calculators. A tick means Benchwright calls it in a design. The rest are there for parts Benchwright doesn't design yet (fuses, LEDs, pull-ups, filters, transformers and so on); you can run any of them through `calc_run` or from Python.

| | Calculator | What it computes |
|---|---|---|
|  | `electrical_circuits.ac_network_solver` | AC circuit solver at one frequency: phasor node voltages and currents (R, L, C) |
|  | `electrical_circuits.ac_power` | AC power, single or three phase: P, Q, S, current and power factor |
|  | `electrical_circuits.awg_wire_size` | AWG wire gauge: diameter, cross-section (mm^2, circular mils), copper resistance |
|  | `electrical_circuits.bjt_saturated_switch` | BJT saturated switch (low-side): base resistor, base current, transistor power |
|  | `electrical_circuits.capacitor_current_dvdt` | Capacitor current from slew rate, i = C dv/dt (give any two) |
|  | `electrical_circuits.capacitor_energy` | Energy and charge stored in a capacitor (and usable energy between two voltages) |
| ✓ | `electrical_circuits.capacitor_standard_value` | Nearest standard (E-series) capacitor value, next lower and next higher |
|  | `electrical_circuits.capacitors_series_parallel` | Capacitors in series and in parallel (any number) |
|  | `electrical_circuits.comparator_hysteresis` | Comparator with hysteresis (Schmitt trigger): switching thresholds |
|  | `electrical_circuits.conductor_resistance` | Wire / conductor DC resistance at temperature (copper or aluminium, AWG or mm^2) |
| ✓ | `electrical_circuits.connector_current_rating` | Connector current check against continuous and burst ratings, smallest that fits |
|  | `electrical_circuits.current_divider` | Current divider: split of a current among parallel resistors |
| ✓ | `electrical_circuits.dc_bus_voltage_ratings` | Voltage ratings for a battery bus: TVS diode, electrolytic and ceramic capacitors, MOSFETs |
|  | `electrical_circuits.dc_network_solver` | DC circuit solver: node voltages and branch currents of a resistor network |
|  | `electrical_circuits.delta_wye_transform` | Delta (pi) to wye / star (tee) resistor network conversion, both directions |
|  | `electrical_circuits.diode_shockley` | Diode current-voltage (Shockley equation): current from voltage or voltage from current |
|  | `electrical_circuits.divider_resistor_pair` | Best standard-value resistor pair for a voltage divider ratio |
|  | `electrical_circuits.filter_prototype_stages` | Butterworth / Chebyshev filter stages: f0 factor and Q of each section |
|  | `electrical_circuits.first_order_filter_response` | First-order low-pass / high-pass response: gain (dB) and phase at a frequency |
|  | `electrical_circuits.fuse_rating_electronics` | Miniature fuse rating for an electronic circuit (derating, standard R10 value) |
|  | `electrical_circuits.impedance_rlc` | Impedance of series or parallel R, L, C at a frequency (magnitude, phase) |
|  | `electrical_circuits.inductor_energy` | Energy stored in an inductor and its flux linkage |
| ✓ | `electrical_circuits.inductor_voltage_didt` | Inductor voltage from current slew, v = L di/dt (give any two) |
|  | `electrical_circuits.inductors_series_parallel` | Inductors in series and in parallel (any number, no coupling) |
|  | `electrical_circuits.instrumentation_amplifier` | Three-op-amp instrumentation amplifier: gain, or gain resistor for a target gain |
|  | `electrical_circuits.lc_resonance` | LC resonant frequency (or the L or C for a target frequency) |
|  | `electrical_circuits.led_series_resistor` | LED current-limiting resistor (single LED or series string), with E-series value |
|  | `electrical_circuits.mfb_lowpass` | Multiple-feedback (MFB) low-pass filter analysis: f0, Q and gain |
| ✓ | `electrical_circuits.mosfet_gate_drive` | MOSFET gate drive: gate current and Miller-plateau switching times |
| ✓ | `electrical_circuits.mosfet_switch_losses` | MOSFET switch power loss: conduction, switching and gate-drive losses |
| ✓ | `electrical_circuits.motor_bus_capacitor` | Bulk capacitor for a motor bus: capacitance from the allowed droop, RMS ripple current |
|  | `electrical_circuits.ohms_law` | Ohm's law and resistor power: give any two of V, I, R, P |
|  | `electrical_circuits.opamp_closed_loop_bandwidth` | Op-amp closed-loop bandwidth from gain-bandwidth product and noise gain |
|  | `electrical_circuits.opamp_difference_amplifier` | Op-amp difference amplifier: output, differential and common-mode gain |
|  | `electrical_circuits.opamp_gain_resistor_design` | Op-amp gain resistor design: feedback resistor for a target gain, E-series value |
|  | `electrical_circuits.opamp_integrator` | Op-amp inverting integrator: unity-gain frequency and output ramp rate |
|  | `electrical_circuits.opamp_inverting_amplifier` | Inverting op-amp amplifier: inverting gain, dB, noise gain, input resistance, output |
|  | `electrical_circuits.opamp_noninverting_amplifier` | Non-inverting op-amp amplifier (and follower): gain, dB, output |
|  | `electrical_circuits.opamp_output_offset` | Op-amp DC output offset from input offset voltage and bias current |
|  | `electrical_circuits.opamp_slew_rate_limit` | Op-amp slew-rate limit: full-power bandwidth or maximum undistorted amplitude |
|  | `electrical_circuits.opamp_summing_amplifier` | Inverting summing amplifier (weighted summer / audio mixer) |
|  | `electrical_circuits.overcurrent_protection_nec` | Breaker / fuse size for a load (NEC 125 % continuous rule, standard ratings) |
|  | `electrical_circuits.parallel_resistor_for_target` | Resistor to put in parallel to reach a target resistance |
|  | `electrical_circuits.power_factor_correction` | Power-factor correction capacitor (kvar and capacitance) |
|  | `electrical_circuits.pulse_i2t` | I^2 t (Joule integral) of a current pulse: rectangular, half-sine, triangle, exponential |
|  | `electrical_circuits.rc_cutoff_frequency` | RC filter cutoff frequency (-3 dB), or the R or C for a target cutoff |
|  | `electrical_circuits.rc_transient` | RC charge / discharge: capacitor voltage at time t, or time to reach a voltage |
|  | `electrical_circuits.reactance` | Reactance of a capacitor or an inductor at a frequency |
|  | `electrical_circuits.rectifier_filter_capacitor` | Rectifier with filter capacitor: ripple voltage or capacitor size, diode currents |
| ✓ | `electrical_circuits.regulator_feedback_divider` | Adjustable regulator feedback resistors (FB-pin regulators and LM317-style) |
|  | `electrical_circuits.resistor_color_code` | Resistor colour code: decode bands to ohms, or encode a value to bands |
|  | `electrical_circuits.resistor_power_derating` | Resistor power derating with ambient temperature (linear derating curve) |
|  | `electrical_circuits.resistor_standard_value` | Nearest standard (E-series) resistor value, next lower and next higher |
|  | `electrical_circuits.resistors_series_parallel` | Resistors in series and in parallel (any number) |
|  | `electrical_circuits.rl_cutoff_frequency` | RL filter cutoff frequency (-3 dB), or the R or L for a target cutoff |
|  | `electrical_circuits.rl_transient` | RL current rise / decay: inductor current at time t, or time to reach a current |
|  | `electrical_circuits.rlc_second_order` | RLC circuit damping: natural frequency, damping ratio, Q, roots, critical R |
|  | `electrical_circuits.rlc_series_step_response` | Series RLC step response: capacitor voltage and current at time t |
|  | `electrical_circuits.sallen_key_highpass` | Sallen-Key high-pass filter analysis: f0, Q and gain from R and C values |
|  | `electrical_circuits.sallen_key_highpass_design` | Sallen-Key high-pass design (unity gain, equal capacitors): resistor values |
|  | `electrical_circuits.sallen_key_lowpass` | Sallen-Key low-pass filter analysis: f0, Q and gain from R and C values |
|  | `electrical_circuits.sallen_key_lowpass_design` | Sallen-Key low-pass design (unity gain, equal resistors): capacitor values |
|  | `electrical_circuits.second_order_filter_response` | Second-order (biquad) filter response: gain, phase, peaking and -3 dB edges |
|  | `electrical_circuits.source_load_power` | Source with internal resistance driving a load: power, efficiency, maximum power |
|  | `electrical_circuits.timer_555_astable` | 555 timer astable oscillator: frequency, high/low times, duty cycle |
|  | `electrical_circuits.timer_555_monostable` | 555 timer monostable (one-shot): output pulse width |
|  | `electrical_circuits.transformer_ideal` | Ideal transformer: secondary voltage, currents and turns ratio |
|  | `electrical_circuits.transformer_impedance_reflection` | Transformer impedance reflection / matching turns ratio |
|  | `electrical_circuits.voltage_divider` | Resistive voltage divider (loaded or unloaded, with tolerance worst case) |
|  | `electrical_circuits.waveform_rms_current` | RMS, average, crest and form factor of standard current waveforms |
|  | `electrical_circuits.waveform_rms_voltage` | RMS, average, crest and form factor of standard voltage waveforms |
|  | `electrical_circuits.wheatstone_bridge` | Wheatstone bridge output voltage, balance and output resistance |
| ✓ | `electrical_circuits.wire_burst_temperature` | Copper wire temperature after a current burst (adiabatic, IEC 60949) |
| ✓ | `electrical_circuits.wire_ampacity_nec` | Copper conductor ampacity (NEC Table 310.16) with ambient and bundling correction |
| ✓ | `electrical_circuits.wire_size_for_voltage_drop` | Minimum copper wire size / gauge for a current, run length and allowed voltage drop |
| ✓ | `electrical_circuits.wire_voltage_drop` | Cable voltage drop and power loss (DC, single-phase, three-phase) |
|  | `electrical_circuits.zener_shunt_regulator` | Zener shunt regulator: series resistor, Zener and resistor power |
|  | `pcb_signal.bulk_capacitance_droop` | Bulk / hold-up capacitance for a load current step and allowed droop (C = I dt / dV) |
|  | `pcb_signal.capacitor_impedance` | Decoupling capacitor impedance vs frequency with ESR and ESL; self-resonant frequency |
|  | `pcb_signal.clearance_iec60664` | Minimum clearance in air for mains / high-voltage insulation (IEC 60664-1) |
|  | `pcb_signal.conductor_spacing_ipc2221` | Minimum PCB conductor spacing for a voltage (IPC-2221B Table 6-1) |
|  | `pcb_signal.copper_weight_thickness` | PCB copper weight (oz/ft^2) to thickness and back |
|  | `pcb_signal.coupled_stripline` | Edge-coupled stripline differential pair impedance (Cohn exact, zero thickness) |
|  | `pcb_signal.cpw_impedance` | Coplanar waveguide impedance (CPW and grounded / conductor-backed CPW) |
|  | `pcb_signal.creepage_iec60664` | Minimum creepage distance along a PCB surface (IEC 60664-1 Table F.4) |
|  | `pcb_signal.dielectric_loss` | Dielectric loss of a PCB transmission line (stripline or microstrip) from tan(delta) |
|  | `pcb_signal.differential_microstrip` | Edge-coupled microstrip differential impedance (AN-905 / IPC quick formula) |
| ✓ | `pcb_signal.edge_rate_rules` | Rise time: knee frequency, bandwidth, edge length, when a trace needs termination |
|  | `pcb_signal.electrical_length` | Electrical length: phase (degrees) of a trace at a frequency, or length for a phase |
|  | `pcb_signal.ground_bounce` | Ground bounce / simultaneous switching noise V = N L dI/dt |
|  | `pcb_signal.length_matching_skew` | Length mismatch to timing skew (and allowed mismatch for a skew budget) |
|  | `pcb_signal.line_capacitance_inductance` | Transmission line capacitance and inductance per length from Z0 and e_eff |
|  | `pcb_signal.line_termination` | Reflections and series termination: Gamma at load and source, launched and arrival voltage |
|  | `pcb_signal.loaded_line` | Capacitively loaded line: reduced impedance and extra delay (bus with many loads) |
| ✓ | `pcb_signal.microstrip_impedance` | Microstrip impedance or width for a target impedance (Hammerstad-Jensen) |
|  | `pcb_signal.microstrip_impedance_ipc2141` | Microstrip impedance, IPC-2141 / AN-905 quick formula (87/sqrt(er+1.41)) |
|  | `pcb_signal.microstrip_loss` | Microstrip insertion loss: conductor (skin effect) + dielectric loss over a length |
|  | `pcb_signal.pdn_target_impedance` | Power distribution network (PDN) target impedance |
|  | `pcb_signal.plane_capacitance` | Power-ground plane pair capacitance (parallel plate) |
|  | `pcb_signal.plane_cavity_resonance` | Power-ground plane pair cavity resonance frequency (mode m, n) |
| ✓ | `pcb_signal.propagation_delay` | Propagation delay and velocity on a PCB trace |
|  | `pcb_signal.skin_depth` | Skin depth and surface resistance of a conductor (copper by default) |
|  | `pcb_signal.stripline_impedance` | Stripline (inner-layer) impedance or width for a target impedance (Wheeler; Cohn check) |
|  | `pcb_signal.thevenin_termination` | Thevenin (split) end termination resistors for a line impedance and termination voltage |
| ✓ | `pcb_signal.trace_current_ipc2221` | PCB trace current capacity, width or temperature rise (IPC-2221) |
|  | `pcb_signal.trace_fusing_current` | Trace fusing (melting) current for a short pulse (Onderdonk equation) |
| ✓ | `pcb_signal.trace_inductance` | Partial self-inductance of a straight PCB trace (Grover bar formula) |
| ✓ | `pcb_signal.trace_resistance` | PCB trace DC resistance, voltage drop and power loss (copper, temperature corrected) |
| ✓ | `pcb_signal.via_current_capacity` | Via current capacity estimate (IPC-2221 external formula on the barrel area) |
|  | `pcb_signal.via_land_annular_ring` | Via/pad annular ring, minimum land diameter (IPC-2221) and drill aspect ratio |
|  | `pcb_signal.via_pair_loop_inductance` | Loop inductance of a via pair (e.g. decoupling-capacitor power and ground vias) |
|  | `pcb_signal.via_parasitics` | Via parasitic capacitance and inductance, and the edge-rate degradation they cause |
|  | `pcb_signal.via_resistance_thermal` | Via barrel DC resistance and thermal resistance (single via or via array) |
|  | `pcb_signal.via_stub_resonance` | Via stub (or open stub) quarter-wave resonance frequency |
|  | `power_motors.battery_bank_autonomy` | Off-grid battery bank capacity for days of autonomy (solar storage sizing) |
| ✓ | `power_motors.battery_c_rate` | Battery C-rate <-> current (It = Cn / 1 h) |
|  | `power_motors.battery_charge_time` | Battery charge time at constant current (CC phase estimate) |
|  | `power_motors.battery_internal_resistance` | Battery DC internal resistance from a two-current (load step) measurement |
|  | `power_motors.battery_life_duty_cycle` | Battery life of a duty-cycled device (sleep/active currents, average current) |
|  | `power_motors.battery_pack` | Battery pack from S series x P parallel cells: voltage, capacity, energy |
|  | `power_motors.battery_pack_design` | Design a battery pack: choose S and P cells for voltage, energy and peak current |
|  | `power_motors.battery_pack_limits` | Battery pack resistance, max current, voltage sag and heat at max current |
|  | `power_motors.battery_pack_voltage_window` | Pack voltage window (nominal / full / empty) for a cell chemistry (typical values) |
|  | `power_motors.battery_peukert_exponent` | Fit the Peukert exponent k from two constant-current discharge tests |
|  | `power_motors.battery_peukert_runtime` | Battery runtime at high current with Peukert's law |
|  | `power_motors.battery_runtime` | Battery runtime, capacity or current (Ah / A / h, solve for the missing one) |
| ✓ | `power_motors.battery_runtime_power` | Battery runtime for a constant-power load (Wh, through a converter) |
|  | `power_motors.battery_under_load` | Battery terminal voltage, power and heat under load (Thevenin model, max power) |
|  | `power_motors.bldc_electrical_frequency` | BLDC / PMSM electrical frequency, eRPM and commutation rate from rpm and poles |
|  | `power_motors.boost_converter` | Boost (step-up) converter design: duty cycle, inductor, ripple, peak/input current (CCM) |
|  | `power_motors.boost_output_capacitor` | Boost converter minimum output capacitance and maximum ESR for a ripple voltage |
|  | `power_motors.buck_boost_duty` | Inverting, SEPIC or Cuk step-up/down converter: duty cycle and switch voltage (ideal CCM) |
|  | `power_motors.buck_converter` | Buck (step-down) converter design: duty cycle, inductor, ripple, peak/RMS current (CCM) |
|  | `power_motors.buck_output_capacitor` | Buck converter minimum output capacitance and maximum ESR for a ripple voltage |
| ✓ | `power_motors.converter_power_balance` | DC-DC converter input power, input current and loss from efficiency |
|  | `power_motors.dc_motor_from_datasheet` | DC motor model from datasheet: R, Kt, Kv, max power, max efficiency point |
|  | `power_motors.dc_motor_operating_point` | DC motor operating point: current, speed, torque, power, efficiency at a voltage |
|  | `power_motors.dc_motor_time_constants` | DC motor electrical (L/R) and mechanical (R J / Kt^2) time constants |
|  | `power_motors.feedback_divider` | Regulator feedback divider: Vout = Vref (1 + R_top / R_bottom), solve for any one |
|  | `power_motors.gear_inertia_matching` | Reflected load inertia through a gear ratio and the optimal (inertia-matched) ratio |
|  | `power_motors.gearmotor_motor_requirement` | Motor torque, speed and power needed to drive a load through a gearbox |
|  | `power_motors.gearmotor_output` | Gearmotor output torque, speed and power from motor torque/speed, ratio and efficiency |
|  | `power_motors.induction_motor_slip` | AC induction motor synchronous speed, slip and rotor frequency |
|  | `power_motors.linear_axis_drive` | Lead screw or belt linear axis: motor torque, rpm and power for a force and speed |
|  | `power_motors.linear_regulator` | Linear regulator (LDO) power dissipation, efficiency and dropout check |
|  | `power_motors.linear_regulator_thermal` | Linear regulator junction temperature and maximum allowed dissipation (theta_JA) |
|  | `power_motors.motor_acceleration_torque` | Torque to accelerate an inertia (plus friction): accelerating and braking torque |
|  | `power_motors.motor_constants` | Motor constants: speed constant Kv (rpm/V) <-> torque constant Kt (N*m/A) <-> back-EMF Ke |
|  | `power_motors.motor_rms_torque` | RMS (effective) torque and peak torque of a motor duty cycle |
|  | `power_motors.motor_winding_selection` | Motor winding selection: minimum Kv (speed constant) for an operating point and voltage |
|  | `power_motors.motor_winding_temperature` | Steady-state motor winding temperature from current and thermal resistances |
| ✓ | `power_motors.multirotor_thrust_to_weight` | Multirotor thrust-to-weight ratio and hover throttle margin |
|  | `power_motors.poe_cable_loss` | PoE (or any DC feed) cable current, loss and device voltage for a load power |
|  | `power_motors.poe_class_power` | PoE class power budget: PSE output and PD input power (IEEE 802.3 class 0-8) |
| ✓ | `power_motors.propeller_static_thrust` | Propeller thrust, power and torque from C_T and C_P at a given rpm |
|  | `power_motors.pv_array_sizing` | Solar array size for a daily energy, or daily energy of an array (peak sun hours) |
|  | `power_motors.pv_module_output` | Solar panel (PV module) power at real irradiance and temperature (NOCT model) |
|  | `power_motors.pv_string_voltage` | PV string open-circuit voltage at the coldest temperature vs inverter/MPPT max voltage |
|  | `power_motors.regen_bus_voltage_rise` | Regenerative braking: DC bus voltage rise from braking an inertia (brake resistor check) |
|  | `power_motors.robot_arm_joint_torque` | Robot arm / servo joint torque: gravity holding torque plus inertial torque |
| ✓ | `power_motors.rotor_hover_power` | Rotor / propeller hover power from momentum theory (with figure of merit) |
|  | `power_motors.servo_speed` | Hobby servo speed rating (s per 60 deg) to deg/s, rad/s and rpm |
|  | `power_motors.stepper_resolution` | Stepper steps per mm and linear resolution (lead screw or belt + pulley, microstepping) |
|  | `power_motors.stepper_speed` | Stepper step rate (pulse frequency) <-> shaft speed (rpm), with microstepping |
|  | `power_motors.supercap_holdup` | Capacitor / supercapacitor hold-up time or required capacitance (constant power) |
|  | `power_motors.wheel_drive_sizing` | Wheeled robot / vehicle drive sizing: force, wheel torque, rpm and power (slope, accel) |
|  | `power_motors.wheel_speed` | Wheel rpm and ground speed from motor rpm, gear ratio and wheel diameter |
|  | `power_motors.winding_resistance_temperature` | Winding temperature from resistance rise (IEC 60034-1), or resistance at a temperature |

168 electrical calculators, 25 used by Benchwright. engcalc has 857 calculators in all; `calc_search` finds the rest.
