# engcalc

Cited engineering calculators, lookup tables and a units / dimensional-analysis engine, built to be called by
small local LLMs. The model never does arithmetic: it searches, runs a calculator with inputs written as strings
with units, and reports the outputs together with the formula, assumptions, citations and warnings that come back.
Every check (units, dimensions, valid ranges, cross-input rules, table limits) happens inside the library.

- **Python standard library only** (supply-chain rule; enforced by `tests/test_repo_rules.py`). Python >= 3.10.
  No pip / npm / GitHub packages, no numpy / sympy / pint, no dependency manifests.
- Every equation, table row, conversion factor and constant carries a **citation** and a **confidence** tag.
- Every calculator declares typed inputs **with units and valid ranges**, refuses bad input with a fix-it message,
  shows its formula and assumptions, and ships **>= 2 golden tests** from published worked examples, standards or
  hand-verified arithmetic.

## What it covers

853 calculators and 121 cited lookup tables (3667 rows) in 15 domains:

| domain | calculators | tables | covers |
|---|---:|---:|---|
| `mechanics_solids` | 68 | 7 | section properties; axial / bending / shear / torsion stress; beam reactions, moments, slopes, deflections (standard cases + multi-load superposition); stress transformation, Mohr's circle, von Mises / Tresca; Euler / Johnson / secant columns; pressure vessels, plates, Hertz contact, trusses |
| `machine_elements` | 62 | 26 | ISO metric / unified threads, tap drills, thread stripping, bolt torque-preload, ISO 898-1 classes, joint stiffness and fatigue, bolt groups, ISO 273 clearance holes, ISO 286 limits and fits, ISO 2768, tolerance stack-up, press fits, springs, spur / helical / bevel gears, belts, chains, rolling bearings, shafts, keys, clutches, couplings, power / lead / ball screws |
| `materials` | 18 | 6 | property tables (aluminium, steels, stainless, titanium, copper, brass, 3D-printing filaments, polymers, glass, FR-4, wood); thermal expansion and stress, CTE mismatch, bimetal curvature, Ashby indices |
| `fatigue_fracture` | 36 | 11 | Marin endurance limit, S-N lines, Basquin, Goodman / Soderberg / Gerber / ASME-elliptic / Langer, Kt and Kf, Miner, rainflow, LEFM stress intensity and critical crack size, fatigue reliability |
| `dynamics_vibration` | 86 | 6 | kinematics, projectiles, slider-crank, four-bar, two-link arm; Newton, friction, energy, impulse, collisions, rotation, flywheels, gyroscopes, tipping; mass moments of inertia; SDOF / 2-DOF vibration, isolation, absorbers, beams / strings / membranes, balancing, shock, random vibration |
| `thermal` | 60 | 9 | conduction, fins and heat sinks, forced and natural convection, radiation, passive enclosure temperature, transients, electronics cooling (junction temperature, heat-sink sizing, PCB copper spreading), heat exchangers (LMTD, effectiveness-NTU), boiling CHF, energy balances |
| `fluids` | 49 | 6 | water / steam / gas / air properties, standard atmosphere, hydrostatics, buoyancy, Reynolds number, Darcy-Weisbach / Colebrook / Churchill, minor losses, pipe sizing, pumps and fans (affinity, NPSH), ISO 5167 meters, drag, terminal velocity, isentropic compressible flow |
| `electrical_circuits` | 73 | 7 | Ohm's law, networks, dividers, bridges, DC / AC network solvers, RC / RL / RLC transients, 555 timers, impedance, AC and three-phase power, filters (RC, Sallen-Key, MFB, Butterworth / Chebyshev), op-amp stages, LEDs, diodes, Zener, BJT / MOSFET switches, rectifiers, wiring (AWG, NEC ampacity, voltage drop), fuses |
| `pcb_signal` | 37 | 5 | IPC-2221 trace current, trace and via resistance, via current and parasitics, microstrip / stripline / differential / coplanar impedance, propagation delay and skew, terminations, line losses, decoupling and PDN impedance, IPC-2221B / IEC 60664 clearance and creepage |
| `power_motors` | 54 | 6 | batteries (capacity, C-rate, runtime, Peukert, Li-ion packs, charge time, duty-cycle life), LDO and buck / boost / buck-boost design, PoE, DC / BLDC / stepper motors, gearmotors, drive sizing, PV |
| `manufacturing` | 40 | 6 | FDM / FFF extrusion flow and speed limits, walls, filament use, part mass and cost, dimensional and e-step calibration, hole compensation, infill scaling, snap fits; machining (cutting speed / rpm, feeds, chip thickness, cutting power, Taylor tool life, Merchant, surface finish, scallop, tapping, move time); sheet metal (bend allowance, flat length, K-factor, bending force, springback, minimum bend radius, blanking, deep drawing); injection clamp force and cooling time, shrinkage; Chvorinov casting; weld heat input; statistical tolerance stack, process capability |
| `acoustics` | 53 | 8 | dB arithmetic, Leq, SPL / intensity / power levels, A / C weighting, octave bands, distance attenuation, ISO 9613 air absorption, barriers, reverberation (Sabine / Eyring / Millington), room modes, mass law, coincidence, double walls, STC and Rw, absorbers, NC / NR criteria, OSHA noise dose |
| `optics_cameras` | 67 | 6 | thin / thick lenses, mirrors, refraction, Fresnel, prisms, dispersion, AR coatings, fibre NA; camera FOV, scene coverage, GSD, pixel density / DORI / Johnson criteria, depth of field, hyperfocal, exposure and light metering, sensors (EMVA 1288), diffraction, illumination |
| `units_constants_math` | 93 | 7 | CODATA 2022 constants, NIST SP 811 conversions, a safe unit-aware expression evaluator, rounding / percent / number bases, trigonometry and triangle solvers, plane / solid geometry, section properties, statistics and GUM uncertainty, regression, interpolation, numeric solvers |
| `eng_economics` | 57 | 5 | time value of money (all interest factors, TVM solver, nominal vs effective rates), NPV / IRR / MIRR, payback, annual worth, economic life, benefit / cost, bonds, WACC; loans (payment, amortisation, APR with fees, payoff); depreciation (IRS MACRS, Sec. 280F car limits); costing (break-even, BOM roll-up, price breaks, markup / margin, EOQ, mileage) |

Confidence of the calculators: 713 high, 122 medium (empirical correlations, stated accuracy), 15 low (rules of
thumb; their results carry a LOW-confidence warning), 0 unverified.

Verification status (2026-11-27): 2683 golden tests (2317 value goldens: 371 published worked examples, 78 values
printed in standards, 1868 hand-verified; plus 366 refusal goldens) and 316 table checks, all passing; the
unittest suite (677 tests, 27,325 subtests) passes, including every golden re-run through the harness tool.

## The harness tool: two functions (engcalc/tool.py)

Register two tools with the LLM runtime and route every call through `dispatch`:

```python
from engcalc import tool_schemas, dispatch, dispatch_json

tools = tool_schemas()          # [calc_search, calc_run] in OpenAI / Ollama / llama.cpp 'tools' format
result = dispatch(tool_call.name, tool_call.arguments)   # arguments: dict or JSON string; never raises
```

Over a subprocess: `python -m engcalc tool calc_search '{"query": "..."}'`, `python -m engcalc tool calc_run -`
(arguments on stdin), `python -m engcalc tool --schemas`. Output is ASCII JSON; exit code 0 = ok, 2 = error.

**`calc_search(query, domain?)`** returns the top 5 calculators: `id`, one-line `description`, `domain`,
`confidence`, every input (`name`, `unit`, `quantity`, `range`, `example`, `required` / `optional` / `default`,
`choices`) and the outputs with units, plus `rules` (cross-input constraints such as "exactly 2 of v, i, r, p
must be given"). Lookup tables whose subject matches every topic word come back in `tables` with ids
`table:<domain>.<name>`. `match` is `strong`, `weak` or `none`; on `none` the response tells the model to say the
library does not cover the question. Values with units in the query ("for 2 A", "at 350 K") are ignored for
ranking.

```json
{"query": "pcb trace width for 2 A"}
-> {"ok": true, "match": "strong", "results": [{"id": "pcb_signal.trace_current_ipc2221",
    "description": "PCB trace current capacity, width or temperature rise (IPC-2221)",
    "inputs": [{"name": "current", "unit": "A", "range": "> 0 A and <= 35 A", "example": "1 A", "optional": true},
               {"name": "layer", "type": "choice", "choices": ["external", "internal"], "required": true}, ...],
    "rules": ["exactly 2 of current, width, temp_rise must be given", ...]}, ...]}
```

**`calc_run(id, inputs)`** with inputs as `{"name": "value unit"}` returns `outputs` (`value`, `unit`, `text`,
`description`), `inputs_used` (what was given and the converted value), `formula`, `assumptions`, `citations`,
`confidence`, `accuracy` (correlations), `tables_used`, `warnings` and a ready-to-quote `summary` string. Any
unit of the right dimension is accepted and converted ("5.9 in", "450 delta_degF"); bare numbers are accepted
only for dimensionless inputs. `calc_run("table:thermal.air_1atm", {"T": "77 degC"})` reads a cited table row
(interpolated where the table allows it, never extrapolated).

Small-model call shapes that are repaired instead of refused: arguments as a JSON string, an OpenAI `tool_call`
object, a Python-literal dict, a fenced json block, `inputs` as a JSON string / a list of `{name, value, unit}` /
a list of `"name=value"`, `{"value": 150, "unit": "mm"}` objects, inputs flattened at the top level, id without
the domain prefix or in different case, tool-name aliases (`search`, `run`, `functions.calc_run`). Each repair
adds a warning.

### Error codes

Every failure is `{"ok": false, "error": {"code", "message", "fix", ...}, "next": "..."}`. The extra fields are
machine-readable so a weak model can repair the call without understanding the prose:

| code | meaning | extra fields |
|---|---|---|
| `BAD_REQUEST` | malformed call: arguments not an object, `query` / `id` missing, inputs not an object | `example_call`, `expected_inputs` |
| `UNKNOWN_TOOL` | tool name is not calc_search / calc_run | `allowed` |
| `UNKNOWN_DOMAIN` | domain filter unknown | `allowed`, `did_you_mean` |
| `UNKNOWN_ID` | no calculator or table has this id | `did_you_mean` |
| `MISSING_INPUT` | required inputs not given (ask the user; never invent) | `missing`, `expected_inputs`, `rules` |
| `UNKNOWN_INPUT` | input name not valid for the calculator | `unknown`, `did_you_mean` (name -> name), `valid_inputs` |
| `DUPLICATE_INPUT` | same input given twice (name and alias) | `input` |
| `MISSING_UNIT` | dimensional input given as a bare number (add the user's unit; never guess) | `input`, `expected_quantity`, `declared_unit`, `accepted_units`, `example` |
| `WRONG_UNIT` | unit of the wrong dimension (kg for a force, degC for a length) | `input` or `output`, `expected_quantity`, `accepted_units` |
| `UNKNOWN_UNIT` | unit spelling not recognised | `did_you_mean`, `accepted_units` |
| `BAD_VALUE` | value unreadable (thousands commas, words, wrong type, bad list) | `input`, `example` |
| `BAD_CHOICE` | value not one of the options | `allowed`, `did_you_mean` |
| `UNVERIFIED_EXCLUDED` | chosen table row is UNVERIFIED and excluded | `allowed` |
| `OUT_OF_RANGE` | input outside the method's valid range | `valid_range` (`min` / `max` / `gt` / `lt`, `unit`, `text`, `note`), `given_in_declared_unit` |
| `OUTSIDE_VALIDITY` | the calculator refused this combination of inputs | `input` (when known) |
| `RESULT_OUT_OF_RANGE` | the result falls outside the calculator's validity | `output` |
| `CONSTRAINT_VIOLATED` | a cross-input rule is broken | `rule`, `rules`, `expected_inputs` |
| `TABLE_LOOKUP_FAILED` | table has no value for these keys / axis | - |
| `CALCULATION_FAILED` | numeric failure (division by zero, overflow) | - |
| `INTERNAL_ERROR` | a bug in engcalc; the model must not compute the answer itself | `trace` |

Example: `calc_run("thermal.plane_wall_conduction", {..., "thickness": 150})` returns `MISSING_UNIT` with
`accepted_units: ["m", "mm", "cm", "km", "um", ..., "in", "ft", ...]`; `{"preload": "25 kg"}` for a force returns
`WRONG_UNIT` with `fix: "a MASS unit was given where a FORCE is expected: use 'kgf' or 'lbf'"`;
`{"k": "6000 W/(m*K)"}` returns `OUT_OF_RANGE` with `valid_range: {"gt": 0, "max": 5000, "unit": "W/(m*K)"}`.

## Other interfaces

- **Single tool** (`engcalc/core/api.py`): `handle({"action": "search" | "describe" | "run" | "convert" |
  "tables" | "table" | "constants" | "domains" | "units" | "help", ...})` with `tool_schema()`; also never raises.
  Over a subprocess: `python -m engcalc call '<json>'`.
- **CLI** for people:

```
python -m engcalc search pcb trace width for 2 A
python -m engcalc describe thermal.plane_wall_conduction
python -m engcalc run thermal.plane_wall_conduction k="1.7 W/(m*K)" area="0.6 m^2" thickness="150 mm" delta_t="250 K"
python -m engcalc convert "3.5 kN" lbf
python -m engcalc table thermal.air_1atm --at "350 K"
python -m engcalc domains | tables | constants sigma | units "W/mK"
python -m engcalc test                  # every golden test + every table check
python -m unittest discover -s tests -t .
```

## Citation and confidence policy

- Every calculator cites the book / standard / paper it implements: source with edition and year, plus a locator
  (chapter, section, equation, table, example, page) or a public authoritative URL (standards bodies, NIST, IRS,
  manufacturer application notes). Formula lines from different sources are tagged `[n]`. A third-party software
  library is never cited as the source of a formula.
- Every table row has its own source and locator (and per-cell sources where a cell comes from elsewhere). Every
  unit conversion factor cites NIST SP 811 / the SI Brochure; constants cite CODATA 2022.
- Confidence tags: `high` (exact definitions, standard values, textbook formulas checked against the source),
  `medium` (empirical correlations with stated scatter, transcriptions not yet double-checked), `low` (rules of
  thumb, typical / datasheet values; results carry a warning), `unverified` (not checked).
- **Never invented numbers.** Anything that could not be checked is tagged `unverified`: it is excluded from
  search results, choices and lookups, and a request for it is refused with `UNVERIFIED_EXCLUDED`. Currently 50
  of 3667 table rows are UNVERIFIED (`fatigue_fracture.fracture_toughness_kic`, most of
  `fatigue_fracture.steels_astm_min_strength`, a few rows of `machine_elements.iso273_clearance_holes`,
  `machine_elements.spring_wire_strength`, `manufacturing.min_bend_radius`, `mechanics_solids.elastic_constants`,
  `thermal.emissivity` and `thermal.solids`); `python -m engcalc table <id>` shows how many rows each hides.
- Golden tests: each expected value names where it comes from - `published` (book / paper worked example with
  edition and example number), `standard` (a value printed in a standard) or `hand` (the arithmetic written out in
  full). Golden values are never produced by running this code and pasting the output.

## Units engine (engcalc/core/units.py)

- Ten tracked dimensions: the 7 SI base quantities plus angle, information (bit) and currency (USD).
- SI prefixes (incl. ronna / quetta), binary prefixes for bit / B, ~120 units with NIST SP 811 / SI Brochure citations.
- Parses `12 mm`, `3.5kN`, `0.5 in`, `1/2 in`, `5 ft 3 in`, `1 h 30 min`, `45 degF`, `25 degC` (also the degree
  sign), `12 um` (also the micro sign), `m^2` (also superscript 2), `W/(m^2*K)`, `W/mK`, `lb-ft`, `kg-cm` (servo
  torque), `V/sqrt(Hz)`, `30 dBm`, `94 dBSPL`, `$100`.
- Absolute temperatures vs differences are explicit (`degC` vs `delta_degC`); a "25 degC" rise is read as 25 K
  with a warning.
- Refuses with a reason: dimension mismatches (with hints: mass vs force, rpm vs Hz, `F` = farad, `g` = gram),
  ambiguous units (`ton`, `KB`, `Cal`), bare numbers for dimensional inputs, commas, mixed numbers.

## Layout

```
engcalc/
  tool.py      the two-tool harness interface (calc_search, calc_run, dispatch, tool_schemas)
  core/        units, dims, unitdefs (cited unit table), constants, citations, calculator, tables,
               registry, search (BM25), api (single tool), cli, testing
  domains/     one package per domain (auto-discovered); _template/ = worked example, not loaded in production
tests/         unittest suite (stdlib only); tests/test_tool.py drives the tool like an LLM would
CONTRIBUTING.md  the contract for domain builders
```
