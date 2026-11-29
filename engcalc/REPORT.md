# engcalc integration report (2026-11-27)

## Totals
| item | count |
|---|---:|
| domains | 15 |
| calculators | **850** (713 high, 122 medium, 15 low, 0 unverified) |
| lookup tables | **121**, 3667 rows, every row cited; 50 rows are UNVERIFIED and excluded by default |
| golden tests | **2683**: 2317 value goldens (371 published worked examples, 78 standard values, 1868 hand-verified) and 366 refusal goldens |
| table checks | 316 |
| units / constants | about 120 cited units with SI and binary prefixes; 19 core CODATA 2022 constants |
| unittest | 677 tests, 27,325 subtests |

## Pass rate
- Golden tests: **2683/2683 (100 %)**. Table checks: **316/316**. Unittest: **677 tests, 27,325 subtests, 0 failures, 0 errors, 0 skipped**.
- **Registry completeness:** in an instrumented load, 850 calculators were created and all 850 were registered. There were 0 load errors and all table references resolve.
- **Through the tool, `tests/test_tool.py` shows that:**
  - every calculator is found by `calc_search` on its id;
  - all 2317 value goldens give the same result through `dispatch("calc_run", <JSON string>)`;
  - all 366 refusal goldens come back with a machine-readable code (0 INTERNAL_ERROR);
  - the first and last verified row of all 121 tables can be read with `calc_run("table:...")`.
- **How the 366 refusals are reported:** OUTSIDE_VALIDITY 171, CONSTRAINT_VIOLATED 70, OUT_OF_RANGE 43, BAD_VALUE 42, BAD_CHOICE 14, WRONG_UNIT 8, TABLE_LOOKUP_FAILED 5, MISSING_UNIT 4, UNVERIFIED_EXCLUDED 3, RESULT_OUT_OF_RANGE 3, CALCULATION_FAILED 2, UNKNOWN_UNIT 1.

## Per domain (calculators / high-medium-low / tables / rows (UNVERIFIED) / goldens / verifier findings fixed)
| domain | calcs | H/M/L | tables | rows (UNVERIFIED) | goldens | fixed |
|---|---:|---|---:|---:|---:|---:|
| mechanics_solids | 68 | 66/2/0 | 7 | 54 (1) | 177 | 3 |
| machine_elements | 62 | 48/13/1 | 26 | 446 (11) | 191 | 7 |
| materials | 18 | 10/7/1 | 6 | 102 (0) | 73 | 7 |
| fatigue_fracture | 36 | 28/8/0 | 11 | 89 (27) | 166 | 5 |
| dynamics_vibration | 86 | 84/1/1 | 6 | 91 (0) | 251 | 4 |
| thermal | 60 | 44/14/2 | 9 | 184 (9) | 209 | 8 |
| fluids | 49 | 38/11/0 | 6 | 392 (0) | 164 | 7 |
| electrical_circuits | 73 | 66/7/0 | 7 | 314 (0) | 232 | 9 |
| pcb_signal | 37 | 19/11/7 | 5 | 289 (0) | 129 | 6 |
| power_motors | 51 | 40/10/1 | 6 | 33 (0) | 142 | 6 |
| manufacturing | 40 | 24/14/2 | 6 | 76 (2) | 104 | 5 |
| acoustics | 53 | 41/12/0 | 8 | 123 (0) | 186 | 6 |
| optics_cameras | 67 | 60/7/0 | 6 | 130 (0) | 192 | 4 |
| units_constants_math | 93 | 90/3/0 | 7 | 960 (0) | 284 | 7 |
| eng_economics | 57 | 55/2/0 | 5 | 384 (0) | 183 | 6 |
| **total** | **850** | **713/122/15** | **121** | **3667 (50)** | **2683** | **90** |

## Integration work
1. **Two stale CLI tests fixed.** They were written before the production domains existed:
   - "loan amortization" was expected to be out of scope; the out-of-scope check now uses "sourdough bread fermentation".
   - The schema export was expected to hold only the 3 template calculators; it is now checked per domain and for more than 800 production calculators.
2. **Search ranking fixed for the merged index** (`core/registry.py`, `core/search.py`).
   - Numbers with a unit in a query ("2 A", "350 K", "150 mm", "12V") are now ignored for ranking. Before, "air properties at 350 K" ranked water properties first because its description says "0 to 350 degC".
   - Bare numbers ("ISO 286", "6061", "555 timer") and calendar spans ("5 year property") are kept as identifiers.
   - "should", "would" and "could" are dropped from queries.
3. **New tool, `engcalc/tool.py`.**
   - `tool_schemas()` gives the two tool definitions with tight schemas: `additionalProperties` false, a domain enum and an id pattern.
   - `calc_search(query, domain?)` returns the top 5 calculators. Each has an id, a one-line description, every input (unit, quantity, range, example, required/optional/default, choices) and the cross-input rules. Matching tables come back as `table:<id>`.
   - `calc_run(id, inputs)` returns outputs with units, inputs used, formula, assumptions, citations, confidence, accuracy, warnings and a quotable summary.
   - `dispatch()` and `dispatch_json()` never raise. There are 20 error codes, with machine-readable fields: `accepted_units`, `valid_range`, `allowed`, `did_you_mean`, `missing`, `expected_inputs`, `rule`.
   - Common weak-model call shapes are repaired instead of refused: JSON-string arguments, tool_call objects, Python-literal dicts, fenced JSON, inputs sent as a string, a list or flattened at the top level, `{value, unit}` objects, and id variants.
   - New CLI command: `python -m engcalc tool ...`.
4. **Bug found and fixed:** calculators with list-valued defaults crashed search results. These were `machine_elements.member_stiffness_frusta`, `machine_elements.member_stiffness_wileman` and `mechanics_solids.truss_2d_solver`.
5. **New tests, `tests/test_tool.py` (50 tests):**
   - schema checks, using a stdlib JSON-schema checker;
   - one test per error code;
   - a scripted "weak model" that repairs its call using only the error fields;
   - garbage fuzzing;
   - the CLI;
   - the parity checks listed under Pass rate.

## UNVERIFIED items (excluded by default; requests return UNVERIFIED_EXCLUDED)
No calculator is UNVERIFIED. These 50 table rows are:
- `fatigue_fracture.fracture_toughness_kic`, all 7 rows: Shigley Table 5-1 transcribed from memory, with no public copy to check.
- `fatigue_fracture.steels_astm_min_strength`, 20 of 23 rows: Shigley Table A-20 rows not quoted in the free Chapter 6/7 examples.
- `machine_elements.iso273_clearance_holes`, 8 rows: M1, M1.2, M1.4, M3.5, M18, M22, M27, M33.
- `machine_elements.spring_wire_strength`, 3 rows: phosphor bronze ASTM B159.
- `manufacturing.min_bend_radius`, 2 rows: titanium and titanium alloys.
- `mechanics_solids.elastic_constants`, 1 row: titanium alloys (one digit of G is uncertain).
- `thermal.emissivity`, 8 rows: polished Al, Al foil, anodized Al, polished Cu, polished stainless, window glass, water, skin.
- `thermal.solids`, 1 row: FR-4 through-plane.

**Low-confidence calculators** (their results carry a warning):
- dynamics_vibration.friction_material_pair
- machine_elements.tapped_hole_min_engagement
- manufacturing.fdm_part_mass_estimate, manufacturing.infill_cellular_scaling
- materials.filament_properties
- pcb_signal: trace_fusing_current, microstrip_impedance_ipc2141, differential_microstrip, edge_rate_rules, creepage_iec60664, via_current_capacity, via_parasitics
- power_motors.battery_pack_voltage_window
- thermal.typical_convection_coefficient, thermal.surface_emissivity

**Caveat:** 1868 of the 2317 value goldens are hand-verified arithmetic. They prove the code computes the cited formula correctly. They do not prove the formula was transcribed correctly; the 449 published or standard goldens and the 90 verifier fixes cover that.

## Gaps worth adding next
None of these topics has a calculator today, based on a keyword survey of all 850.
1. **Control:** PID tuning (Ziegler-Nichols, Cohen-Coon, IMC), step-response metrics, gain and phase margin (Ogata 5e; Astrom & Hagglund 2e).
2. **Robot kinematics:** differential-drive and Ackermann turning radius, encoder odometry, DH forward kinematics (Siegwart 2e; Craig 4e).
3. **Embedded:**
   - ADC LSB and quantization SNR (Analog Devices MT-001), and ENOB
   - UART baud-rate error
   - I2C pull-up resistor range (NXP UM10204)
   - crystal load capacitors (ST AN2867)
   - PWM prescaler resolution
   - FFT bin width and window ENBW (Harris 1978)
4. **RF:** free-space path loss and Friis link budget (ITU-R P.525), VSWR and return loss, cascaded noise figure.
5. **Protection / EMC:** TVS/ESD clamping, reverse-polarity MOSFET, input LC or ferrite filter damping, inrush limiting.
6. **BMS:** coulomb-counting state of charge, passive cell balancing.
7. **Printed-assembly joining:** heat-set insert holes, adhesive lap shear (Volkersen), pneumatic cylinder force.
8. **Signal integrity:** crosstalk (NEXT/FEXT), jitter budget, PLL loop filter.
9. **Data:** check the 50 UNVERIFIED rows against the printed sources, then re-tag them.
10. **Search:**
    - The synonym list is short, so "furnace wall heat loss" still matches only weakly.
    - A `calc_search` response is about 6-8 kB of JSON (roughly 2k tokens). A compact mode would help 4k-context models.

## Files
- `engcalc/tool.py` (new)
- `tests/test_tool.py` (new)
- `README.md` (rewritten: coverage per domain, how to use the tool, error-code table, citation policy)
- `engcalc/__init__.py` (exports the tool functions)
- `engcalc/core/cli.py` (new `tool` command)
- `engcalc/core/registry.py`, `engcalc/core/search.py` (search fix)
- `tests/test_cli.py` (stale assumptions fixed)

Nothing outside the engcalc repo was modified, and `local-engineer` was only read.
