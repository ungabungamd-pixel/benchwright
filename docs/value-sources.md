# Where the values come from

This page lists the numbers Benchwright uses to design a drone and says where each one comes from. That covers catalog parts and prices, engineering tables, design limits and hard-coded constants. Use it to decide how far to trust a result and to find the file to edit when you want something different. Each section covers one place in the code. A row gives the value, where it lives (`file:line` for code, file and key for data), what it controls, and its source. Where the code gives a comment as its source, the comment is quoted as written. Line numbers refer to the code as it stands now and move when a file changes.

Legend: **Assumption** = no source in the code; the value is a design choice or a typical figure nobody cited.

Paths are relative to the repository root. `benchwright/design/` holds the drone pipeline, `engcalc/` the engineering calculator library and `cadforge/` the CAD rule harness.

---

## 1. Parts catalog: `benchwright/design/data/drone_parts.json`

### What the file says about itself

The `_about` key reads: "Generic, class-typical parts: masses, ratings and prices are typical of what retailers listed for each class in 2025-2026, not one maker's datasheet." It also says to "Verify the exact part you buy." In other words, a catalog entry is a typical part for its class, not a part you can order by name.

`_units`: mass in g, price in USD, current in A, power in W, dimensions in mm, kv in rpm/V, prop diameter in inches, capacity in mAh.

When the pipeline loads the catalog, `LocalCatalog.parts()` (`benchwright/design/catalog.py:33`) tags every record with `source = "catalog (typical)"`. That tag is what shows up in the bill of materials.

### Families, counts and sources

| Family | Entries | Main fields | Per-entry source in the file |
|---|---|---|---|
| props | 5 | diameter_in, pitch_in, blades, ct, cp, mass_g, price, hub_bore_mm, frame_class_in | None |
| motors | 7 | kv, eff, max_power_w, max_current_a, mount, shaft, bell_d, height, mass_g, price, frame_class_in | None |
| escs | 4 | type (4in1 or single), current, mount, mass_g, price | None |
| flight_controllers | 3 | mcu, mount, mass_g, price | None |
| batteries | 8 | cells, chemistry, capacity_mah, c_rating, mass_g, dims, price | None |
| receivers | 1 | ELRS receiver | None |
| gps | 1 | M10 module | None |
| cameras | 2 | analog, HD (7 W) | None |
| tubes | 4 | od/id (12x10, 16x14, 18x16, 20x18 mm), price_per_m | None (see `_tube_note`) |
| hardware | 19 | screws, nuts, spacers, grommets, capacitor and similar | None |
| wire | 8 | AWG 12 to 28: od_mm, g_per_m, price_per_m | None (see `_wire_note`) |
| filaments | 4 | engcalc material key, price_per_kg | None |
| servos | 5 | MG90S, ES08MA II, MG92B, MG996R, DS3218 | `"source": "catalog (typical)"` |
| ubecs | 1 | 5 V UBEC | `"source": "catalog (typical)"` |
| down_cameras | 2 | downward cameras | `"source": "catalog (typical)"` |
| rangefinders | 1 | VL53L1X, 4 m | `"source": "catalog (typical)"` |

Total: 75 entries. No entry carries a URL, a datasheet reference or a date. The only per-entry source field is "catalog (typical)", on the gripper and camera families, and it adds no information beyond `_about`.

### Values worth knowing

| Value | Where | Used for | Source |
|---|---|---|---|
| Prop ct / cp: 3x3x3 0.14 / 0.085; 5.1x4.3x3 0.13 / 0.075; 7x4 0.105 / 0.046; 10x4.5 0.11 / 0.045; 13x4.4 0.10 / 0.04 | `props[].ct`, `props[].cp` | Static thrust and hover power through engcalc | Assumption (class-typical per `_about`) |
| Motor efficiency 0.78 to 0.85 | `motors[].eff` | Electrical power from shaft power | Assumption (class-typical per `_about`) |
| Battery 6S1P 4500 and 6S2P 9000 Li-ion, c_rating 10 | `batteries[]` | Long-endurance choices | Assumption (class-typical per `_about`) |
| Carbon tube E 70 GPa, 500 MPa flexural, density 1.55 g/cm^3 | `_tube_note` | Tube arm stiffness and strength (copied into `chassis.py:33`) | Note says "conservative typical values (verify for your supplier)" |
| Wire: silicone stranded copper, 150-200 C | `_wire_note` | Harness gauge choice | Note in the file; no maker named |
| Filament petg: engcalc `petg_bambu_basic`, $20/kg | `filaments.petg` | Arm and part material checks, print cost | engcalc row (see section 4); price Assumption |
| Filament pa-cf: engcalc `pa_copa_polymaker_dry`, $60/kg | `filaments.pa-cf` | Same | Note: "engcalc has CoPA (unfilled) data, so arm checks use CoPA, which is the weaker material" |
| Filament asa: `asa_polymaker`, $25/kg | `filaments.asa` | Same | engcalc row; price Assumption |
| Filament tpu: `tpu_95a_bambu`, $30/kg | `filaments.tpu` | Gripper pads | engcalc row; price Assumption |

Every price in this file is a typical figure from the 2025-2026 date range in `_about`. Sections 2 and 9 cover the dated price checks.

---

## 2. Price check record: `benchwright/design/data/shop_prices.json`

This file is a dated snapshot of one run of `benchwright lookup`. Only `lookup apply` writes it (`benchwright/design/lookup.py:239-241`), and no code reads it. The catalog prices in section 1 stay as they are.

- Checked at: 2026-11-27T22:39:19Z. The item timestamps run from 22:39:44Z to 22:39:50Z.
- Shops searched: NewBeeDrone, Pyrodrone, RaceDayQuads, RotorRiot, Unmanned Tech.
- Fields per item: kind, part, catalog_price, at, searched, best, options.

| Part | Catalog price | Best match found | Note |
|---|---|---|---|
| prop-13x4.4-cf | $9 | none | No in-stock title match |
| mot-3508-580 | $45 | none | No in-stock title match |
| bat-6s-3000-lipo | $55 | none | No in-stock title match |
| esc-4in1-45a-30 | $55 | NewBeeDrone Hummingbird 305 80A 3-8S, $47.99 | The match is a higher-rated part than the 45 A catalog entry |
| fc-h743-30 | $70 | TBS Lucid H7 at RaceDayQuads, $55.49 | |

The current `lookup.price_part` writes the keys `tried` and `name` where this file has `searched`, so an older version of the code wrote this file.

---

## 3. LCSC / JLCPCB parts: `benchwright/design/data/lcsc_parts.json`

The `_note` key: "Seeded from carrier-forge's hand table. verified stays false until `benchwright lookup` finds the number in JLCPCB's own part search with stock; an empty lcsc means the part is matched by spec at order time (see FAB_NOTES)."

Fields per entry: lcsc (the C number), mpn, spec, basic, verified, stock, checked, source, note.

| Item | Count |
|---|---|
| Entries | 27 |
| verified true | 25 |
| basic (JLCPCB basic library) | 13 |
| Unverified | 2: `TPS563201` and `BULK` |

- Every `checked` date falls between 2026-11-27T22:39:19Z and 22:39:43Z.
- Each `source` string is either "JLCPCB part search, number confirmed" or "... found by search 'X', ratings read from its listing".
- `TPS563201` has an empty lcsc and the note "no in-stock part met the ratings; tried TPS563201DDCR (3 results, 0 fit)".
- `BULK` (the bulk capacitor) has no lcsc, no checked date and no source. `lookup fetch` skips it.
- The lowest stock was N30V-1M2, with 297 units.
- The four FET entries (n30v, n40v, n60v, n80v) carry the same Rds(on) and Qg as the `FETS` table in `esc.py:33-38` (section 6).

Stock and price change daily. A `verified` flag means the part number existed with stock at the `checked` time, nothing more.

---

## 4. engcalc: engineering tables and calculators

### How engcalc cites

`engcalc/engcalc/core/citations.py` defines the rules. Every equation, table row and conversion factor carries a `Citation` with these fields:

- `source`: the work, including a year (and an edition for books). A citation with no year and no URL fails its check (`Citation.problems`).
- `locator`: chapter, section, table, equation or page. A public URL may stand in for it.
- `url`, `note`: optional.

All citation text must be ASCII. Each calculator, table row and constant also carries one confidence tag (`CONFIDENCE_LEVELS`, line 19):

| Tag | Meaning, as written in `citations.py` |
|---|---|
| high | "exact definition, standard value, or textbook formula/value checked against the cited source" |
| medium | "published empirical correlation with known scatter, or a transcription not yet double-checked" |
| low | "rule of thumb, typical/datasheet value, or a source of limited authority" |
| unverified | "NOT checked against a source; excluded from defaults and never used silently" |

Tables live in `engcalc/engcalc/domains/<domain>/tables/<name>.json`. Each row has a `source` (a key into the table's `sources` list), a `locator` and a confidence. Single cells can override the row's source through `cell_sources`. Physical constants are in `engcalc/engcalc/core/constants.py`. `G0 = 9.80665` is exact (CGPM 1901), and the measured constants are CODATA 2018, even though a `codata_2022` table also exists.

### Size

857 calculators (717 high, 124 medium, 16 low). 126 tables, not counting `_template`; every row carries its own source and confidence.

| Domain | Tables | Rows |
|---|---|---|
| acoustics | 8 | 123 |
| dynamics_vibration | 6 | 91 |
| electrical_circuits | 7 | 314 |
| eng_economics | 5 | 384 |
| fatigue_fracture | 11 | 89 |
| fluids | 6 | 392 |
| machine_elements | 26 | 446 |
| manufacturing | 6 | 76 |
| materials | 6 | 102 |
| mechanics_solids | 7 | 54 |
| optics_cameras | 6 | 130 |
| pcb_signal | 5 | 289 |
| power_motors | 6 | 33 |
| thermal | 9 | 184 |
| units_constants_math | 7 | 960 |

### Calculators the drone pipeline calls

| Calculator | Confidence | Cited source(s) | Used by |
|---|---|---|---|
| propeller_static_thrust | high | McCormick (1995); UIUC propeller database; Leishman (2006) | propulsion.py |
| multirotor_thrust_to_weight | high | Halliday (2014) | propulsion.py |
| rotor_hover_power | high | Leishman (2006) | propulsion.py |
| battery_runtime_power | high | Linden's Handbook of Batteries, 4th ed. (2011); Erickson (2001) | propulsion.py |
| battery_c_rate | high | IEC 61434:1996; Linden | propulsion.py |
| fluids.standard_atmosphere | high | U.S. Standard Atmosphere (1976) | propulsion.py (air density at altitude) |
| materials.filament_properties | low | Bambu Lab and Polymaker technical data sheets | chassis.py, gripper.py |
| fdm_part_mass_estimate | low | OrcaSlicer wiki, Slic3r, SI Brochure | chassis.py |
| section_rectangle, section_circle, beam_cantilever_point_load, bending_stress, pin_shear_bearing | high | Gere & Goodno, 8th ed. (2013); Roark, 8th ed.; Shigley, 10th ed. | chassis.py, gripper.py |
| beam_point_mass_frequency | high | Rao, Mechanical Vibrations, 5th ed. (2011) | chassis.py |
| center_of_mass | high | Halliday | chassis.py |
| gear_train_ratio | high | Shigley, Sec. 13-13 | gripper.py |
| ground_sample_distance | high | Wolf (2014); Hecht (2017) | gripper.py (downward camera) |
| trace_current_ipc2221 | medium | IPC-2221B (2012), Sec. 6.2 and Fig. 6-4 | board.py, esc.py |
| trace_resistance | high | IEC 60028:1925 | board.py, esc.py |
| trace_inductance | medium | Grover (1946) | esc.py |
| microstrip_impedance | high | Hammerstad & Jensen (1980); Pozar | esc.py |
| edge_rate_rules | low | Johnson & Graham (1993) | esc.py |
| propagation_delay | high | (as cited in engcalc) | esc.py |
| mosfet_gate_drive, mosfet_switch_losses | medium | Infineon application note, Graovac (2006) | esc.py |
| junction_temperature | high | Incropera (2011); JEDEC JESD51-12 | esc.py |
| capacitor_standard_value | high | IEC 60063:2015 (E series) | esc.py |
| wire_size_for_voltage_drop | medium | IEC 60028, ASTM B258-18, IEC 60228, NEC 2023 | harness.py |
| wire_ampacity_nec | medium | NFPA 70 (2023), Table 310.16 | harness.py |
| wire_voltage_drop | high | (as cited in engcalc) | harness.py |

IPC-2221 details, from `engcalc/engcalc/domains/pcb_signal/current.py`: the fit is I = k x dT^0.44 x A^0.725 (A in mil^2), with k = 0.048 for outer layers and 0.024 for inner layers. The charts end at 35 A, cover 0.5 to 3 oz copper and a rise of up to 100 K. The calculator's description says "Conservative legacy method; IPC-2152 (2009) charts supersede it".

### Tables the drone pipeline reads

**Filaments**, `materials/tables/fdm_filaments.json`. All 9 rows are low confidence and cite Bambu Lab or Polymaker technical data sheets.

| Material | Density g/cm^3 | Modulus XY MPa | UTS XY MPa | UTS Z MPa |
|---|---|---|---|---|
| PLA | 1.24 | 2680 | 39 | 35 |
| PETG | 1.25 | 1460 | 48 | 39 |
| ABS | 1.04 | 2246.6 | 33.4 | 29.7 |
| ASA | 1.13 | 2379 | 43.8 | 32 |
| PC | 1.2 | 2110 | 55 | 34 |
| TPU | 1.2 | 9.2 | 29.6 | 23.2 |
| CoPA, dry | 1.12 | 2703 | 78 | 45.8 |
| CoPA, wet | 1.12 | 724 | 34.3 | 13.7 |
| PAHT-CF | 1.06 | 3860 | 88 | 64 |

**Battery chemistries**, `power_motors/tables/battery_chemistries.json`: 8 rows, all low confidence, citing Linden's Handbook of Batteries, 4th ed. (2011). NMC/NCA is 3.6 V nominal, 4.2 V max, 2.5 V min. LCO ("LiPo") is 3.7 / 4.2 / 3.0 V.

**Wire and passives**: `electrical_circuits/tables/nec_ampacity_copper.json` (20 rows, medium, NFPA 70 2023), `iec60228_conductors.json` (38 rows, medium, IEC 60228:2004) and `eseries.json` (189 rows, high, IEC 60063:2015).

**PCB spacing**: `pcb_signal/tables/ipc2221_spacing.json` (63 rows: 45 medium, 18 low; IPC-2221B 2012).

To see the full per-table list with sources, run engcalc's own table listing from the repository, or open each JSON file. Every file names its sources at the top.

---

## 5. cadforge: tables, rules and profiles

The drone pipeline in `benchwright/design/` does not import cadforge. Its constants are separate copies, although some match cadforge values (for example `chassis.py:31` CLEAR 3.4 mm is cadforge's M3 medium clearance). cadforge gives each value one of these letters (`forge_interfaces/findings.py`):

| Letter | Meaning |
|---|---|
| V | Read in the cited source |
| S | A secondary reproduction of a paywalled standard |
| D | Derived by the harness from cited rules |
| U | Unverified; a check on it may only WARN or INFO |

### Tables: `cadforge/tables/*.yaml`

| File | Contents | Confidence and source |
|---|---|---|
| fasteners.yaml | M2 to M8: d, pitch, tap drill, clearance fine/medium/coarse (H12/H13/H14), ISO 4762 head, counterbore (DIN 974 and a mh variant, depth = k + 0.4), ISO 4032 nut, CNC Kitchen insert, plus iso4762_lengths and stock | Mostly V. Counterbore depth D. Insert `od_std` and the M8 insert row U. M3 row: clearance 3.2 / 3.4 / 3.6, insert hole 4.0, min wall 1.6, insert length 5.7 / 3.0, od 4.6 |
| iso2768.yaml | General tolerances, classes f and m in 6 bands | S (AMES reproduction) |
| iso286.yaml | H7 hole and g6, h6, f7, k6, n6, p6, s6 shafts in um over 3 to 50 mm; 10 preferred fits, 4 not tabulated | S; s6 outside 10 to 18 mm is U |
| self_tap.yaml | Screws into plastic: pilot 0.8 d (0.88 d for high-strength plastics), boss OD 2.0 d, engagement 2 d | V (EJOT, TR Fastenings) |

### Rules: `cadforge/rules/*.yaml`

69 rule rows, split as asm 16, cnc 5, export 2, fasteners 13, fdm 14, fits 3, im 4, part 5, sheet 7. `rules/_sources.yaml` holds 42 citation keys, and each rule names its keys. The rule set version is `rules-2026.11.26-draft1`. Some example parameters:

| Rule | Value | Confidence |
|---|---|---|
| FDM-WALL-01 | hard 0.8 mm, warn 1.2 mm, load path 1.5 mm | per rule row |
| FDM-HOLE-01 | minimum hole 2.0 mm | per rule row |
| FAST-CLR-01 | tolerance 0.05 mm | per rule row |
| FIT-PRESS-01 | safety factor 1.5 | per rule row |
| FAST-PRELOAD-01 | 0.75 / 0.9 of proof load, K 0.2 | U |
| FAST-LT-01 | see the rule row | U |

### Profile: `cadforge/profiles/fdm_default.yaml`

This is an uncalibrated printer profile, and each value carries a `src` key.

| Value | Setting | Confidence |
|---|---|---|
| 0.4 mm | nozzle | D |
| 0.45 mm | line_width | V |
| 45 degrees from vertical | overhang limit | V |
| 5 mm warn, 10 mm max | bridge length | V |
| 0.2 mm | accuracy | V |
| 0.05 mm | gap_per_side, press | U |
| 0.10 / 0.20 / 0.30 / 0.50 mm | gap_per_side: tight / slip / running / print_in_place | per key `src` |
| 0.0 mm | hole_comp_radius | D |
| [256, 256, 256] mm | build_volume | U (placeholder) |
| 0.30 mm | clearance_static | D |
| 1.00 mm | clearance_pcb | D |

For a calibrated profile, print the coupons from `cadforge coupon` and save the result as `profiles/printers/<printer>-<filament>.yaml`.

---

## 6. Hard-coded constants in `benchwright/design/*.py`

### Request defaults: `spec.py`

| Value | Where | Used for | Source |
|---|---|---|---|
| rotors 4 | spec.py:21 | Default rotor count | Assumption |
| flight_time_min 10.0 | spec.py:26 | Default endurance target | Assumption |
| tw_target 2.0 | spec.py:27 | Default thrust-to-weight | Assumption |
| frame_material "pa-cf" | spec.py:33 | Default print material | Assumption |
| printer_bed_mm 256 x 256 x 256 | spec.py:34 | Bed size check | Assumption (the same figure as cadforge's U placeholder) |
| tw 4.0 for racing / freestyle | spec.py:217 | Thrust-to-weight by use | Assumption |
| tw 2.5 for camera use | spec.py:221 | Thrust-to-weight by use | Assumption |
| payload 150 g for a gripper | spec.py:228 | Default litter payload | "typical litter ceiling: a half-full can or bottle" |
| payload_min 2 g | spec.py:230-231 | Smallest item | "2 g = a bottle cap" |
| grip_open 80 mm | spec.py:233 | Jaw opening | "a 500 ml bottle is ~65 mm across; 80 mm open leaves room to aim" |
| Payload box from about 1 g/cm^3, 20 mm minimum side, proportions 1.4 / 1 / 0.8 | spec.py:241-243 | Payload size when only mass is given | "density ~1 g/cm^3 (typical of cameras / parcels)" |
| 2 % grounding tolerance | spec.py:171 | Treat a parsed number as stated | Assumption |
| oz 28.3495 g, lb 453.592 g | spec.py:107, spec.py:187 | Unit conversion | Exact unit definitions (no citation in the code) |

### Requirements: `requirements.py`

| Value | Where | Used for | Source |
|---|---|---|---|
| G = 9.80665 | requirements.py:26 | Standard gravity | Standard value (no citation in the code) |
| 0.5 in | requirements.py:205 | Prop size meets a requested class | Assumption |
| Usable share in the flight time text | requirements.py:59-62, requirements.py:203 | Text that explains flight time | Reads `USABLE` in propulsion.py for the battery's chemistry |
| Max payload from tw_target and the gripper MARGIN | requirements.py:153-166 | Payload headroom check | Derived from the constants above |

### Propulsion sizing: `propulsion.py`

| Value | Where | Used for | Source |
|---|---|---|---|
| G = 9.80665 | propulsion.py:27 | Standard gravity | Standard value |
| ESC_EFF 0.95 | propulsion.py:28 | ESC loss at hover | "typical BLDC ESC efficiency at hover (assumption, stated in the report)" |
| BAT_C_USE 0.95 | propulsion.py:32 | Full throttle draws at most this share of the pack's C rating; above it the firmware caps battery current (ArduPilot `MOT_BAT_CURR_MAX`) | Assumption: 5 % margin under the maker's rating |
| LOADED_RPM_FRACTION 0.85 | propulsion.py:29 | Loaded rpm over kv x volts | "typical for a matched prop (assumption)" |
| CELL_V_NOMINAL lipo 3.7, liion 3.6 | propulsion.py:30 | Pack voltage | Assumption (matches engcalc battery_chemistries, section 4) |
| CELL_V_LOADED lipo 3.5, liion 3.3 | propulsion.py:31 | Voltage under load | Assumption |
| USABLE lipo 0.80, liion 0.85 | propulsion.py:32 | Usable share of capacity | "usable fraction of rated capacity (assumption: land at ~3.5 V / cell)" |
| AVIONICS_W fc 1.5, rx 0.5, gps 0.6, analog 2.5, hd 7.0 | propulsion.py:33 | Non-motor power draw | Assumption |
| PROP_GAP_FRAC 0.12 | propulsion.py:34 | Sizing: tip-to-tip clearance, fraction of prop diameter | Assumption |
| HARDWARE_ALLOWANCE_G 25.0 | propulsion.py:35 | Screws, standoffs, ties and heat-shrink before the frame is drawn | Assumption (verify.py reads the same constant) |
| Air density 1.225 kg/m^3 | propulsion.py:41 | Sea-level air when no altitude is given | Sea-level standard value; with an altitude, engcalc's standard atmosphere is used |
| Frame mass k: pa-cf 0.62, petg 0.75, asa 0.70, other 0.7 g per mm of diagonal | propulsion.py:54 | First frame-mass estimate | Assumption |
| Wiring 5 % of dry mass | propulsion.py:88 | Mass estimate | Assumption |
| FM = ct^1.5 / (cp x sqrt(pi/2)) | propulsion.py:93 | Prop figure of merit | Momentum theory (no citation in the code) |
| Prop class match within 0.6 in | propulsion.py:139 | Motor and prop pairing | Assumption |
| +$12 hardware | propulsion.py:146 | Cost estimate | Assumption |
| Prop of 3.5 in or less means a 20 mm stack | propulsion.py:165 | ESC and FC mount pattern | Assumption |
| Weights cost 1, mass 0.5, perf 1; score = cost x price + mass x AUW/10 - perf x 4 x (min(flight, 60) + 3 x min(tw, 6)) | propulsion.py:192-193, propulsion.py:200 | Ranking candidate builds | Assumption |
| 0.1 % | propulsion.py:259 | Screening must agree with engcalc | Assumption |
| 1.001 | propulsion.py:276 | Motor current limit tolerance | Assumption |

### Verification loop: `verify.py`

| Value | Where | Used for | Source |
|---|---|---|---|
| MAX_LOOPS 5 | verify.py:22 | Redesign passes (mass or budget) | Assumption |
| MASS_TOL 0.02 | verify.py:23 | Sizing mass vs BOM mass | "2 % between the sizing weight and the bill of materials" |
| PROP_CLEAR_MM 6.0 | verify.py:24 | Check: mm between neighbouring prop tips in the drawn frame | "a common minimum" |
| MIN_WALL 1.2 mm | verify.py:25 | Thinnest printed wall | "three 0.4 mm lines" |
| BED_MARGIN 5.0 mm | verify.py:26 | Margin to the bed edge | Assumption |
| extras = HARDWARE_ALLOWANCE_G | verify.py:33-34 | Hardware mass | The propulsion.py constant |
| /1.05 | verify.py:49 | Removes the 5 % wiring factor | Matches propulsion.py:88 |
| +3 mm | verify.py:120 | Prop plane above the motor | Assumption |

### Frame: `chassis.py`

| Value | Where | Used for | Source |
|---|---|---|---|
| SF_MIN 2.5 | chassis.py:27 | Safety factor on printed structure | "printed structural parts (assumption: layer adhesion, creep, impact; stated in the report)" |
| SAG_MAX 0.01 | chassis.py:28 | Arm tip deflection over length at full thrust | Assumption |
| FREQ_BAND 0.15 | chassis.py:29 | Arm first mode kept 15 % away from hover rotation frequency | Assumption |
| PLATE_T 3.0 mm | chassis.py:30 | Plate thickness | Assumption |
| CLEAR 3.4 mm | chassis.py:31 | Screw holes | "M3 clearance hole (ISO 273 medium)" |
| STACK_GAP 25.0 mm | chassis.py:32 | Plate spacing | "(M3 x 25 posts)" |
| CF_E 70e9 Pa, CF_STRENGTH 500e6 Pa, CF_RHO 1550 kg/m^3 | chassis.py:33 | Carbon tube arms | "carbon tube, typical conservative values (catalog note)" |
| Rayleigh factors 33/140 | chassis.py:59-61 | Arm self-mass in the frequency check | Standard Rayleigh result (no citation in the code) |
| Root clamp 6 mm inside the plate | chassis.py:74 | Arm root position | Assumption |
| Arm search: height 4 to 16 mm in 0.5 mm steps, width 10 to 26 mm | chassis.py:80-81 | Arm section search | Assumption |
| Fallback 26 x 16 mm | chassis.py:101 | Arm section when nothing passes | Assumption |
| pad_d = bell + 4 mm | chassis.py:91 | Motor pad size | Assumption |
| +15 g | chassis.py:154 | Tube arm point mass at the tip | Assumption |
| BAT_PROP_CLEAR 5.0 mm | chassis.py:204 | Prop tip to battery in plan | Assumption |
| core_half = max(stack/2 + 9, battery width/2 + 4, 26) mm | chassis.py:213 | Centre plate size | Assumption |
| core_r x 1.08 | chassis.py:214 | Plate corner radius | Assumption |
| 3 % of motor radius | chassis.py:272 | Centre of gravity offset limit | Assumption |
| Legs at least 30 mm; payload 15 mm off the ground | chassis.py:371-375 | Landing leg height | Assumption |
| Canopy in PETG if the frame is PETG, else ASA | chassis.py:455 | Canopy material | Assumption |
| Infill: canopy 0.15, leg 0.3, jaw 0.6, grip_pad 1.0, claw_frame 0.5, other 0.4 | chassis.py:491 | Print mass and cost | Assumption |
| Shell 1.2 mm | chassis.py:494 | Print mass estimate | Assumption |
| Filament price from `price_per_kg` | chassis.py:498 | Print cost | Catalog (section 1) |

### Gripper: `gripper.py`

| Value | Where | Used for | Source |
|---|---|---|---|
| LOAD_FACTOR 2.0 g | gripper.py:37 | Vertical acceleration the grip must hold | "(assumption, stated)" |
| SF 1.5 | gripper.py:38 | Safety factor on grip force | "(assumption)" |
| MU 0.6 | gripper.py:39 | Pad friction | "TPU pad on plastic / aluminium, dry (assumption; typical 0.5-0.8)" |
| ETA_MESH 0.9 | gripper.py:40 | Printed gear efficiency | "(assumption)" |
| SERVO_DERATE 0.8 | gripper.py:41 | Servo torque on the drone's rail | "the rated stall torque is at 4.8-5 V on a bench; on the drone's rail use 80 %" |
| MARGIN 1.15 | gripper.py:42 | Torque margin after derate | Assumption |
| MODULE 1.0 mm | gripper.py:43 | Gear module | Assumption |
| JAW_TEETH 20 | gripper.py:44 | Jaw gear | Assumption |
| PINIONS (20, 10, 8) | gripper.py:45 | Pinion teeth tried (1:1, 2:1, 2.5:1) | Assumption |
| APPROACH_M 1.5 m | gripper.py:46 | Camera aiming height | Assumption |
| TARGET_MM 30 | gripper.py:47 | Smallest item to see | "a bottle cap" |
| MIN_PX 8 | gripper.py:48 | Pixels across the smallest item | Assumption |
| PAD_W 20 mm | gripper.py:49 | Pad width | Assumption |
| JAW_T 6 mm | gripper.py:50 | Jaw thickness | Assumption |
| ARM_W 9 mm | gripper.py:51 | Jaw arm width | Assumption |
| ITEM_W 56 mm | gripper.py:52 | Item drawn in the claw | "a crushed can" |
| JAW_ALLOW_FRAC 0.25 | gripper.py:53 | Allowed jaw stress as a share of the frame filament's XY tensile strength | Assumption (layer adhesion and creep); the strength itself comes from engcalc `materials.filament_properties` |
| Litter item masses | gripper.py:59-60 | Example loads | Assumption |
| Jaw length 72 mm; load point 0.75 L | gripper.py:70, gripper.py:75 | Jaw beam check | Assumption |
| Jaw modulus | gripper.py:89-90 | Jaw deflection | engcalc `materials.filament_properties`, `tensile_modulus_xy`, for the frame filament |
| Pin 3 mm | gripper.py:94 | Jaw pivot | Assumption |
| 90 degrees | gripper.py:113 | Servo travel limit | Assumption |
| Hold power = hold current x 5.0 V / eff | gripper.py:195 | UBEC load | `eff` of the UBEC the run picked (catalog, 0.85) |
| 20 MPa | gripper.py:203 | Pin bearing stress limit | Assumption |
| GRIP_GRAB = 1500 + travel/90 x 500 us | gripper.py:419 | Servo PWM for grab | Assumption (standard servo PWM span) |
| Firmware parameter dict | gripper.py:421-423 | ArduPilot gripper setup | Assumption |

### Power board: `board.py`

| Value | Where | Used for | Source |
|---|---|---|---|
| CLEARANCE 0.2 mm | board.py:39 | Copper to copper | "(2-layer fab minimum is usually 0.127-0.15 mm)" |
| ZONE_CLEAR 0.25 mm | board.py:40 | Zone fill to other copper | Assumption |
| EDGE_CLEAR 0.4 mm | board.py:41 | Copper to edge | Assumption |
| HOLE_CLEAR 0.3 mm | board.py:42 | Copper to unplated hole | Assumption |
| VIA_D 0.6, VIA_DRILL 0.3 mm | board.py:43 | Via size | Assumption (meets fab.py JLC minimums) |
| TRACK_SIG 0.3 mm | board.py:44 | Signal tracks | Assumption |
| TRACK_5V 0.8 mm | board.py:45 | 5 V tracks | Assumption |
| TRACK_VBAT_FEED 0.6 mm | board.py:46 | Battery sense feed | Assumption |
| COPPER_OZ 2.0 | board.py:47 | Outer copper weight | "the usual choice for power boards" |
| TEMP_RISE_K 30.0 | board.py:48 | Allowed trace rise for IPC-2221 | Assumption |
| THICKNESS 1.6 mm | board.py:49 | Board thickness | Assumption |
| BUCK_VIN_MAX 17.0 V | board.py:50 | Buck allowed only below this | "TPS563201 input range, verified offline in carrier-forge from the KiCad symbol" |
| STACK 30.5 mm | board.py:51 | Mount pattern | Assumption (common 30.5 mm stack) |
| M3_HOLE 3.2 mm | board.py:52 | Board mount holes | Assumption |
| BAND_Y (0.5, 7.4) | board.py:53 | Battery copper band | Assumption |
| FR4_DENSITY 1.85 g/cm^3 | board.py:55 | Board mass | "typical" |
| LOAD_5V_A fc 0.30, rx 0.10, gps 0.12, camera_analog 0.20 A | board.py:57 | 5 V budget | "typical figures for the class (verify against the parts you buy)" (board.py:56) |
| MARGIN_5V 1.3 | board.py:58 | 5 V supply margin | Assumption |
| SRN6045 land | board.py:153 | Inductor footprint | "UNVERIFIED (typical for the 6x6 mm size)" |
| SMB land | board.py:154 | TVS footprint | "typical" |
| Feed current | board.py:580 | VBAT feed trace width | engcalc `converter_power_balance` at the loaded pack voltage (power_ratings.py) |
| Tap current fallback 20 A, cap 35 A | board.py:584-589 | Battery pad sizing | The 35 A cap is the end of the IPC-2221 chart range in engcalc (current.py:39) |
| 2.0 A | board.py:603 | 5 V block limit | Assumption |
| +3 mm | board.py:812 | Board height above its spacer | Assumption |
| Mass = FR4 + 8.96 x area x 0.07 x 2 x 0.6 + 1.5 g | board.py:820 | Board mass | Assumption (copper density 8.96, 60 % fill) |
| PCB $3 | board.py:846 | Board cost | "fab (typical price for 5 pcs / 5)" |
| TVS part | board.py:316, board.py:854 | Surge diode | engcalc `dc_bus_voltage_ratings` (power_ratings.py) |
| Bus capacitor (only on a PDB, where the board carries the ESC bus) | board.py:322, board.py:858 | Bulk capacitor | `bus_caps` in the catalog, picked from engcalc `motor_bus_capacitor` and `dc_bus_voltage_ratings` |
| Buck part prices 0.6 / 0.4 / 0.2 / 0.05 USD | board.py:853-857 | Buck BOM | "carrier-forge block (datasheet values UNVERIFIED offline)" |
| 5 V module when no buck | board.py:868 | UBEC line | The lightest catalog `ubecs` entry whose input range and current clear the pack (power_ratings.py) |

The buck circuit values themselves (0.768 V reference, 10 uF in, 100 nF bootstrap, 2.2 uH, 2 x 22 uF out, 3 A max) live in `benchwright/pcb/buck_tps563201.py`. Its `REFERENCE` dictionary marks each one "UNVERIFIED" except the input range and pinout, which were read from the KiCad symbol.

### Bus ratings and 5 V source: `power_ratings.py`

Every voltage rating on the battery bus comes from engcalc. Only these inputs are fixed.

| Value | Where | Used for | Source |
|---|---|---|---|
| CELL_FULL_V 4.2 V | power_ratings.py:20 | Pack voltage at full charge | LiPo / Li-ion full charge |
| CELL_LOADED_V 3.3 V | power_ratings.py:21 | Lowest input the 5 V source sees | Assumption (matches the firmware critical voltage) |
| BUCK_VIN_MAX 17.0 V | power_ratings.py:22 | On-board buck only below this | TPS563201 input range from the KiCad symbol (carrier-forge) |
| VCC_DRIVE 12 V | power_ratings.py:23 | Gate-driver supply for the boot diode and VCC cap checks | Same as esc.py V_DRIVE |
| SERVO_STALL_MARGIN 1.2 | power_ratings.py:69 | Servo UBEC current over servo stall current | Assumption |
| TVS stand-off margin 5 % | `dc_bus_voltage_ratings` default | TVS choice | Benchwright assumption (charger tolerance, warm pack) |
| Electrolytic 70 %, ceramic 60 % | `dc_bus_voltage_ratings` defaults | Capacitor voltage derating | NSWC Crane SD-18, Capacitors Derating, Rev. B |
| Semiconductor 75 % | `dc_bus_voltage_ratings` default | MOSFET V_DS derating | NASA PD-ED-1201, Table 1 |
| PWM 24 kHz, droop 5 %, duty 50 % | `motor_bus_capacitor` defaults | Bus capacitance | AM32 / BLHeli_32 default PWM; Erickson and Maksimovic, Fundamentals of Power Electronics, Ch. 2, for the charge balance; 50 % duty is the worst case |
| Connector derating 80 % | `connector_current_rating` default | Continuous connector current | Benchwright assumption (NASA PD-ED-1201 asks 50-75 % for flight hardware) |

The gates these feed are listed in [calculators.md](calculators.md).

### ESC: `esc.py`

| Value | Where | Used for | Source |
|---|---|---|---|
| FETS: n30v 1.2 mOhm, Qg 46 nC; n40v 1.6 / 52; n60v 2.8 / 48; n80v 4.5 / 44 (plus qgd, vpl, rg_int, price) | esc.py:33-38 | MOSFET choice | Matches the lcsc_parts.json entries (section 3) |
| RTH_JA_STILL 25 K/W | esc.py:39 | Junction to air, still air | "(datasheet class)" |
| AIRFLOW 0.5 | esc.py:40 | Prop wash cooling | "forced air roughly halves junction-to-air resistance" |
| RDS_HOT 1.5 | esc.py:42 | Hot Rds(on) factor | "typical" |
| T_AMB 40 C | esc.py:43 | Ambient | "inside a closed frame on a warm day" |
| TJ_MAX 125 C | esc.py:44 | Junction limit | "design limit (parts are rated 150 C)" |
| V_DRIVE 12 V | esc.py:45 | Gate driver supply | Assumption |
| R_DRIVER 30 ohm | esc.py:46 | Driver resistance | "effective output resistance of an IR2101-class driver at the Miller plateau" |
| PWM_STEPS 48 kHz, 24 kHz | esc.py:47 | Switching frequencies tried | Assumption |
| RG_STEPS 22, 10, 4.7 ohm | esc.py:48 | Gate resistors tried | Assumption |
| L_LOOP_PER_MM 0.6 nH/mm | esc.py:49 | First loop inductance | "rough; replaced by trace_inductance below" |
| Loop width 6 mm | esc.py:210 | Loop inductance input | Assumption |
| Full current fallback 0.7 x per-motor current; hover 0.3 | esc.py:219-220 | Loss cases | Assumption |
| Vds at least the TVS clamp, and at least v_full / 75 % | esc.py | FET voltage rating | engcalc `dc_bus_voltage_ratings` (NASA PD-ED-1201 75 %) |
| Duty 33.3 % with f_sw / 3 | esc.py:239-241 | Loss model | Assumption |
| Spike at most 0.9 x Vds | esc.py:247, esc.py:279 | Overshoot check | Assumption |
| Cboot = 10 x Qg, snapped to E6 | esc.py | Bootstrap capacitor | Rule of thumb (stated input); E6 from IEC 60063 via engcalc |
| Turn-off spike = L x di/dt | esc.py | Overshoot check | engcalc `inductor_voltage_didt` |
| CERAMIC_BULK 10u 50V, 4.7u 100V | esc.py:48 | Bus ceramic | The first one whose rating clears `ceramic_rated` from `dc_bus_voltage_ratings` |
| BOOT_DIODE_VR 75 V | esc.py:49 | 1N4148WS reverse rating | Datasheet value (stated input); checked against clamp + 12 V |
| VCC_CAP_V 25 V | esc.py:50 | Driver supply ceramics | Stated input; checked against 12 V / 60 % |
| Electrolytic on the ESC: 470 uF at `electrolytic_rated` | esc.py | ESC capacitors | engcalc `dc_bus_voltage_ratings` (SD-18 70 %) |
| Phase length 12 mm | esc.py:295 | Phase trace | Assumption |
| er 4.5, t 0.07 mm | esc.py:303-304 | Microstrip impedance input | Assumption (typical FR4) |

### Wiring harness: `harness.py`

The module docstring calls its ampacity basis "NEC 310.16 90 degC ampacity at 40 degC... conservative for silicone wire in free air". It calls the bend radius "a common rule of thumb... typical, verify".

| Value | Where | Used for | Source |
|---|---|---|---|
| ROUTE_RADIUS 6 mm | harness.py:22 | Routing bend radius | Assumption |
| BEND_K 4 | harness.py:23 | Bend radius as multiple of OD | Docstring: rule of thumb, "typical, verify" |
| MAX_DROP 1.0 % | harness.py:24 | Voltage drop at full throttle | Assumption |
| NEC_CONT 1.25 | harness.py:25 | Continuous load factor | NEC (named in the docstring) |
| END_SLACK 15 mm | harness.py:26 | Wire length per end | "for stripping, tinning and service loop" |
| POWER_GAUGES 22 to 12 AWG | harness.py:27 | Gauges tried | Assumption |
| NEC_SIZES 18 to 10 AWG | harness.py:28 | Gauges the NEC table covers | NEC Table 310.16 range |
| STACK_SPACER_MM 3.0 | harness.py:35 | Power board to ESC spacer | "nylon spacer between the power board and the ESC" |
| GROMMET_MM 4.0 | harness.py:36 | FC grommet height | "soft-mount grommet height under the flight controller" |
| metric_class "class_5" | harness.py:57 | Fine-stranded conductor class | IEC 60228 via engcalc |
| NEC 90 C column, 40 C ambient, 2 conductors | harness.py:67 | Ampacity lookup | NEC via engcalc |
| 3.0 A | harness.py:71 | Below this, thin signal wire | Assumption |
| SIGNAL_GAUGES 30 to 20 AWG | harness.py:28 | Gauges tried for signal and small power leads | Assumption |
| SIGNAL_DROP 2.0 % | harness.py:29 | Allowed drop on a small lead | Assumption; each lead's gauge comes from engcalc `wire_voltage_drop` |
| UBEC input current | harness.py:220 | Servo UBEC feed | engcalc `converter_power_balance` with the catalog UBEC's `eff` |
| Battery connector | harness.py:161 | Lead and connector check | The battery's own connector, checked by engcalc `connector_current_rating` |

### Firmware parameters: `firmware.py` and `specialists.py`

| Value | Where | Used for | Source |
|---|---|---|---|
| FRAME_CLASS {4: 1, 6: 2, 8: 3, 3: 7} | firmware.py:18 | ArduPilot frame class by rotor count | ArduPilot parameter values (no citation in the code) |
| BATT_LOW_VOLT cells x 3.5, BATT_CRT_VOLT cells x 3.3 | firmware.py:22 | Battery failsafes | Assumption |
| MOT_BAT_VOLT_MAX cells x 4.2, MIN cells x 3.3 | firmware.py:23-24 | Thrust scaling | Assumption |
| MOT_THST_HOVER default 0.35 | firmware.py:25 | Hover throttle when not computed | Assumption |
| DSHOT600, vbat_min 330, warn 350 | firmware.py:38-40 | Betaflight setup | Assumption |
| RNGFND1_TYPE 16, ADDR 41, MAX_CM 200-400, ORIENT 25, SERVO9_FUNCTION 28, grip ranges | specialists.py:223-226 | Firmware review rules | ArduPilot parameter values (no citation in the code) |
| GRIP_GRAB +-25 us | specialists.py:260 | Review tolerance | Assumption |
| 25 % | specialists.py:197 | Board review tolerance | Assumption |

### Design ranking: `optimise.py`

| Value | Where | Used for | Source |
|---|---|---|---|
| VARIANTS weights | optimise.py:30-35 | Named design variants | Assumption |
| Rule weights 1 / 1 / 0.5 / 0.5, raised to 2.5 / 2.0 / 1.5 / 2.0 by request keywords | optimise.py:50-58 | Objective weights when no model is used | Assumption |
| Looks score base 3 with steps +1.5, +1.5, -1, +0.5, +1.0, +0.8, +0.5 | optimise.py:71-96 | Rule-based looks score | Assumption |
| Performance capped at 1.5x | optimise.py:102-103 | Score normalisation | Assumption |
| -5 per error | optimise.py:129-133 | Overall score penalty | Assumption |

### Fabrication: `fab.py`

| Value | Where | Used for | Source |
|---|---|---|---|
| JLC_RULES: track/space 0.127, via drill 0.3, via pad 0.6, annular ring 0.13, PTH 0.3, NPTH 0.5, edge 0.3, silk 0.8, max size 500 mm | fab.py:31-33 | Fab rule check | "as published on jlcpcb.com/capabilities (check the page before ordering)" |
| MASK_EXPAND 0.05 mm | fab.py:34 | Solder mask expansion | Assumption |
| 0.5 % | fab.py:279 | Render-back size tolerance | Assumption |

### Build guide: `workshop.py`

| Value | Where | Used for | Source |
|---|---|---|---|
| Solder 63/37 at 183 C melt, 330 C iron; SAC305 at 217 / 370 C | workshop.py:43 | Soldering steps | Assumption (no citation in the code) |
| Heat shrink 1.5 to 12.7 mm | workshop.py:44 | Shrink sizes | "standard 2:1 tube sizes" |
| Hex key sizes per thread | workshop.py:46-47 | Tool list | Assumption |
| Prop nut per shaft | workshop.py:48 | Tool list | Assumption |
| Shrink fit: supplied ID at least 1.3 x OD, recovered at most 0.9 x OD | workshop.py:55-60 | Shrink choice | Assumption |

### Shop search: `carts.py` and `lookup.py`

| Value | Where | Used for | Source |
|---|---|---|---|
| SHOPIFY: 4 shops | carts.py:39-40 | Shops searched for carts | Assumption |
| SHIP_EST $7.0 | carts.py:41 | Shipping per order | "typical US ground shipping per order at these shops, an estimate (free over a threshold)" |
| ORDER_PENALTY $3.0 | carts.py:42 | Cost of one more order | "what one more separate order "costs" you in hassle, in dollars, when choosing shops" |
| PRICE_BAND (0.35, 3.0) | carts.py:43 | Match must cost 0.35x to 3x the catalog price | Assumption |
| SHOPS: 4 USD shops plus Unmanned Tech (GBP) | lookup.py:30-32 | Shops priced by lookup | Assumption |

### Other modules

| Value | Where | Used for | Source |
|---|---|---|---|
| 9.81 | report.py:116 | Gravity in report text | Rounded standard value |
| Usable share in the flight time text | report.py:129-130 | Report explanation | `USABLE` for the battery's chemistry |
| "target 2.5" | report.py:163 | Arm safety factor in the report text | Matches SF_MIN at chassis.py:27 |
| "3 A", stall x 1.2 | rationale.py:110 | Rationale text | Assumption |
| temperature 0.2 | llm.py:95 | Model sampling | Assumption |
| max_tokens 4096 | llm.py:50 | Model reply length | Assumption |
| TIMEOUT_S 40 | cadsandbox.py:21 | CAD script time limit | Assumption |
| timeout 15 s | catalog.py:64 | WebSource request | Assumption |

---

## 7. Prices: where they come from and when

Prices move. Every price Benchwright shows is either a typical figure or a snapshot from one moment, and the real price can differ.

- **Catalog prices** (`drone_parts.json`) are class-typical figures for 2025-2026, per `_about`. They are not tied to a shop or a date, and no command changes them.
- **Board part prices** are in `lcsc_parts.json` and `esc.py:33-38`, and the bus capacitor and UBEC prices are catalog entries (section 1).
- **`benchwright lookup fetch [--design D] [--table T] [-o lookup.json]`** checks each `lcsc_parts.json` entry against JLCPCB's own part search. It also prices the prop, motor, battery, ESC and flight controller of a design at the shops in `lookup.py:30-32`. The best match is the cheapest in-stock USD offer whose title matches the part. It writes `lookup.json` and changes nothing else.
- **`benchwright lookup apply LOOKUP.json`** merges the verified part numbers into `lcsc_parts.json` and overwrites `shop_prices.json` with the new snapshot. It does not change catalog prices. When no offer matches, the catalog's typical price stands.
- **`benchwright carts fetch --design D [-o OUT] [--offline]`** searches the shops in `carts.py:39-40` live and builds one cart per shop, using `PRICE_BAND`, `SHIP_EST` and `ORDER_PENALTY` to choose. It then tests each cart link and writes `carts.json`, `carts.md`, `cart_lcsc.csv` and Mouser and DigiKey files. It never signs in and never buys. `--offline` skips the live search. `benchwright design --carts` runs the same step at the end of a design.
- **`benchwright carts show CARTS.json`** prints an existing carts file.
- `catalog.py:59` defines a `WebSource`, but no command line option uses it. Live listings are checked with `benchwright lookup` instead.

Check the price and stock on the shop's own page before you order.

---

## 8. Values that disagreed between files (fixed)

An earlier check found these. Each is now fixed, and the claw drone was run again with every check passing. Two new gates keep them fixed: PART-RATINGS fails when a TVS, capacitor or MOSFET rating does not clear the pack's full voltage with its derating, and BOM-SCHEMATIC fails when the fab BOM and the schematic name different parts.

| Was | Now | Why |
|---|---|---|
| The bulk capacitor was in the BOM twice, as catalog hardware and as a board line | One bus capacitor. On a carrier board (bought 4-in-1 ESC) it is a hardware line soldered across the ESC battery pads. On a PDB (Benchwright's own ESC) it sits on the board. BOM-SCHEMATIC fails on two | One part, in the place that keeps the loop to the FETs short |
| The board used a 35 V bulk cap up to 6S, while the catalog said 50 V for 6S. A full 6S pack is 25.2 V, so 35 V left no margin for a surge | The rating comes from `dc_bus_voltage_ratings`: at least v_full / 70 % and at least the TVS clamp. Capacitance comes from `motor_bus_capacitor`. The claw drone gets 1500 uF 50 V | SD-18 derating, and the TVS clamp is what the bus reaches in a surge |
| The BOM named SMBJ18A / 26A / 36A while the fab map gave every "TVS" SMBJ30A | The TVS is picked by `dc_bus_voltage_ratings` and keyed by part number everywhere: schematic value, BOM and LCSC map. The claw drone gets SMBJ28A (clamp 45.4 V, under the 50 V caps) | One part name from one calculation |
| The "680n" spec said X7R, but its part number is X5R | Specs in `lcsc_parts.json` match their part numbers (1u, 680n and 10u 25 V are X5R; 10u 50 V is X7R; 4.7u 100 V is X7S) | The part number is what gets placed |
| UBEC efficiency was 0.9 in the gripper and 0.85 in the harness | Both read the `eff` of the UBEC the run picked from the catalog (0.85) | One stated figure per part |
| Report and requirement text said 80 % usable for every pack | Both read `USABLE` for the battery's chemistry (LiPo 80 %, Li-ion 85 %), the same figure the flight-time maths uses | The text now says what the maths did |
| The jaw check always used PA-CF's 60 MPa and a 3.5 GPa modulus | Strength and modulus come from engcalc `filament_properties` for the frame filament; the allowed stress is a quarter of the XY strength (JAW_ALLOW_FRAC) | The jaw is printed in the frame filament |
| shop_prices.json used `searched` | Converted to the `tried` and `name` shape that `lookup` writes | One file shape |
| `PROP_GAP` meant 0.12 x D in sizing and 6 mm in verification | Two names: PROP_GAP_FRAC (sizing) and PROP_CLEAR_MM (check) | They are different quantities |
| The 25 g hardware allowance was written twice | One constant, HARDWARE_ALLOWANCE_G in propulsion.py, read by verify.py | Change it in one place |
| M3 holes are 3.2 mm on the board and 3.4 mm on the frame | Kept, on purpose | The board hole is drilled (ISO 273 fine fits); FDM holes print undersize, so printed parts use ISO 273 medium |

Fixed inputs that remain, stated rather than calculated: the buck block's inductor and capacitors (TPS563201 reference design from carrier-forge, used at 4S and below only) and the bootstrap capacitor rule of 10 x Qg. The buck's feedback divider is still the reference design's, but `regulator_feedback_divider` now checks the voltage it sets (BOARD-5V-SET, within 2 %), and `via_current_capacity` checks the 5 V return vias (BOARD-VIA). Benchwright designs no fuse, so it runs no fuse calculator; engcalc has one, listed in [Calculators](calculators.md).

---

## 9. The general path's values

| File | What it holds | Where each value came from |
|---|---|---|
| `benchwright/design/data/general_parts.json` | 125 parts for any project (controllers, motors, drivers, sensors, power, motion hardware, fasteners, stock) | each entry's `price_source` and `datasheet` pages, read 2026-11; a value no page gave is null with the reason in `notes` |
| `benchwright/design/data/general_parts_additions.json` | parts added and values corrected later | the same, one page per value |
| `benchwright/design/data/found_parts.json` | parts a one-time lookup found for a project | the shop page, price and date, the project and the rules it passed (`shop.py`) |
| `benchwright/design/data/learned_formulas.json` | formulas engcalc lacks | two sources or a printed worked example each, re-checked on every use (`learned.py`) |
| `benchwright/design/data/archetypes.json` | usual sub-assemblies of some kinds of project | Wikipedia and the sources listed per archetype |
| `benchwright/design/general/params.py` | every tool argument's unit, bounds and default | defaults are design assumptions; a run lists each one it used, with its reason, in the report |

The board pinouts in `general/electrical.py` name the maker page each comes from. Fastener sizes (screw clearances,
tap drills, heat-set insert holes) come from cadforge's fastener table, not from the general path.

## 10. Changing a value

| To change | Edit |
|---|---|
| A part, its mass, rating or price, or add a part | `benchwright/design/data/drone_parts.json` (keep the `_units`) |
| A board part number or its stock check | Run `benchwright lookup fetch`, then `benchwright lookup apply`; or edit `benchwright/design/data/lcsc_parts.json` by hand and leave `verified` false |
| Shops searched, shipping estimate, price band | `benchwright/design/carts.py:39-43` and `benchwright/design/lookup.py:30-32` |
| A material property, battery chemistry, wire ampacity or other engineering table | The JSON under `engcalc/engcalc/domains/<domain>/tables/`; give each row a `source`, a `locator` and a confidence |
| A CAD rule, fastener size, fit or tolerance | `cadforge/rules/*.yaml` (with a key from `rules/_sources.yaml`) or `cadforge/tables/*.yaml` |
| Printer settings and clearances for cadforge | A calibrated `cadforge/profiles/printers/<printer>-<filament>.yaml`, made from `cadforge coupon`; leave `fdm_default.yaml` as the baseline |
| Request defaults (rotor count, flight time, thrust-to-weight, material, bed size, gripper payload) | `benchwright/design/spec.py` (lines in section 6) |
| Sizing assumptions (ESC efficiency, usable capacity, avionics power) | `benchwright/design/propulsion.py:28-34` |
| Frame safety factor, stiffness and frequency limits | `benchwright/design/chassis.py:27-33` |
| Gripper friction, derate and margins | `benchwright/design/gripper.py:37-53` |
| Board clearances, copper and 5 V budget | `benchwright/design/board.py:39-58` |
| Bus part derating (TVS margin, capacitor and MOSFET percentages, bus droop) | The input defaults of `dc_bus_voltage_ratings` and `motor_bus_capacitor` in `engcalc/engcalc/domains/electrical_circuits/`, or pass other inputs from `power_ratings.py` |
| Bus capacitors and UBECs on offer | `bus_caps` and `ubecs` in `drone_parts.json` |
| ESC thermal and drive assumptions | `benchwright/design/esc.py:33-49` |
| Wire drop and bend limits | `benchwright/design/harness.py:22-36` |
| Fab minimums | `benchwright/design/fab.py:31-34` (check the fab's current capabilities first) |
| Verification tolerances | `benchwright/design/verify.py:22-26` |

After changing a constant in the code, run the design again. The report states the assumptions it used, so check that the new value appears there.
