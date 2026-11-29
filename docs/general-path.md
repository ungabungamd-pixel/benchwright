# The general path: any hardware project

A request that is not a drone or an RC car takes the general path (`benchwright/design/general/`). Every project goes
through the same five stages, whatever it is, and ends in the same numbered folders as a drone.

```
benchwright design "a 3D scanner for small objects"
benchwright design "a slingshot"
benchwright design "a WiFi weather station that logs temperature, humidity and pressure every 5 minutes and runs on battery for a week"
```

## What the model does, and what the tools do

The model has one job: translate the request into tool calls. It names the sub-assemblies (each a block from the
vocabulary below) and fills each block's tool arguments (`params.py`: a unit, bounds and a default for each). Every
number it gives passes a gate before a tool sees it: the argument must exist and sit inside its bounds, and a value
it says came from the request must be in the request with a unit of the same kind ("60 cm travel" is a length, never a
runtime); anything else is kept only as the model's labelled estimate. Everything after that is deterministic: engcalc
calculators, the parts screens, the CAD, the checks and the lookups. The same tool calls always give the same design.

With no model, the rules make the same calls from the request's words and the archetype notes, and every argument
falls back to its listed default; the report's assumptions table says which values came from the request, which from
the model's estimate and which from a default.

## The stages

| Stage | What happens | Who decides |
|---|---|---|
| 0 requirements | The request becomes a `GeneralSpec`: a title, every number it states as a must-pass rule (`REQ-...`, tied to the words it came from), and the features it asks for (Wi-Fi, battery, display, outdoor ...). | The planner model reads it first; a number counts only when the request has that number, a feature only when the request has a word for it. The rules decide the rest. |
| 1 breakdown | The project's sub-assemblies, each mapped to a block type the harness can size (below). | The planner model proposes a breakdown from the block vocabulary. A sub-assembly it names is kept when the request's words, the archetype notes (`data/archetypes.json`) or a source online back it; a required one it leaves out is added back with a note. |
| 1b sources | The breakdown is checked against the project's Wikipedia article (found by search when no archetype names one) and any sources the archetype lists: does the source name each sub-assembly? | `sources.py`. Only the verdicts and the URL are kept, never page text. They are cached in `data/source_cache/` so an offline run shows the last online check and its date. |
| 2 parts | Each sub-assembly's parts and what each does (the block's part roles), compared with the model's own list and checked against the sources the same way. | Block definitions; the model's list is logged against them. |
| 3 selection | Each block's sizer works out what its sub-assembly needs with engcalc calculators, screens every catalog part of the right family, and takes the cheapest that passes. The controller and power come last, from everything else's pins, buses, radio, rails and current budget against the runtime asked for. | engcalc and the catalog (`data/general_parts.json` and `general_parts_additions.json`, every value with the page it was read from). |
| 4 housing | The model picks the layout (material, lid, which face the ports go on, mounting, vents) from a short list; code draws the enclosure or frame in CadQuery around the chosen parts' real dimensions and mounting holes. Frames are sized by beam bending at the load they carry. | The mechanical model for the layout (checked: PLA is refused outdoors, wall mounting needs words for it); parametric code for the geometry. |
| 5 review | Hard geometry checks on the CAD, then a vision model scores the renders. | The checks decide; the vision score is advice and can only warn. |

Then the package: project report (PDF and Markdown) with the requirements traceability table, bill of materials and
where to buy, a step-by-step build book with a picture of each step, STEP and STL files, renders, the wiring sheet,
a firmware starting point and every calculation.

## Lemonade model switching

Each stage asks the profile's model for its role, so a machine with more memory can put a larger planner on the
breakdown and a vision model on the review, and Lemonade loads and swaps them per call (`/load`, `/unload`,
`max_loaded_models`):

| Call | Role | Schema-locked answer | Gate |
|---|---|---|---|
| `general_requirements` | general | title, requirements (kind, value, words), features | numbers must be in the request; features need request words |
| `breakdown` | general | sub-assemblies (name, block from the vocabulary, purpose) | kept only with request words, archetype or source backing |
| `parts_functions` | general | parts and functions per sub-assembly | compared with the block's roles, logged |
| `housing_layout` | mechanical | material, lid, ports face, mount, vents | enum-checked; PLA refused outdoors; mounting needs words |
| `review_vision` | vision | score 0-10, issues | range-checked; a warning only |
| `learn_extract` | general | a formula from a page (only when a calculation is missing) | units check and a second source before use |

As on the drone path, every model answer has a rule fallback, so a run with no model (`--offline`) designs the same
project from the rules. The model's contribution is recorded call by call in `07_calculations/model_trace.md`.

## The rules

- **No budget given:** the cheapest design that does the task. Every screen picks the cheapest part that passes.
- **Budget below what the spec needs:** the cheapest design that meets the spec, and the report states the gap
  (`$X above the ask`).
- **Every stated requirement is a must-pass rule** with a row in the traceability table: the request words, the rule,
  what in the design satisfies it, the measured value, pass or fail. Each sub-assembly's function gets a row too.
- **A value no page gave is never guessed into a pass.** A part with no published size is left out of the box and
  flagged; a load cell with no published holes gets no holes in the CAD (the build book says to mark and drill them);
  a sensor with no published range fails the check that needs it.
- **Every value the design had to assume is listed** in the report's assumptions table with its reason (a default
  object size, a draw length, a safety factor).

## Blocks

`structure`, `enclosure`, `controller`, `power`, `rotary_axis`, `linear_axis`, `wheel_drive`, `positioner`,
`sensing`, `weighing`, `imaging`, `illumination`, `display`, `user_input`, `alert`, `timekeeping`, `storage`,
`fluid_pump`, `fan`, `elastic_launcher`, `ammo`, `fixings`. Each is defined in `blocks.py` (what it does, its part
roles, the request words that call for it) and sized in `select.py`.

| Block | How it is sized | Calculators |
|---|---|---|
| rotary_axis | inertia of the load and platter, acceleration to speed, bearing friction; torque x 2; step size under a quarter of the view step; a bearing that carries 3 x the load and leaves a printable hub | `dynamics_vibration.mass_moment_of_inertia`, `dynamics_vibration.torque_from_force`, `power_motors.motor_acceleration_torque` |
| linear_axis | rolling resistance, acceleration (and gravity if vertical) into belt torque; torque x 2; resolution | `power_motors.linear_axis_drive`, `power_motors.stepper_resolution` |
| imaging | the object fits the frame at the camera's distance (and its closest focus); two pixels per feature at the accuracy asked | `optics_cameras.camera_fov`, `optics_cameras.ground_sample_distance` |
| weighing | cell capacity at or above the load; noise-free resolution under the step asked; full-scale signal inside the ADC range | learned `noise_free_resolution_bridge` |
| sensing | the cheapest set of sensors that covers every quantity the request names | |
| elastic_launcher | band force and stored energy at full draw (neo-Hookean), shot speed with a third of the band mass moving, range | learned `neo_hookean_uniaxial_force` / `_energy`, `dynamics_vibration.kinetic_energy`, `dynamics_vibration.projectile_motion` |
| structure | section thickness from the bending moment at the load, against the filament's strength over the safety factor; stands sized against tipping | `mechanics_solids.section_rectangle`, `mechanics_solids.bending_stress`, `materials.filament_properties`, `dynamics_vibration.tip_over_stability` |
| fixings | withdrawal of the top screw against the bracket's pull-out | learned `wood_screw_withdrawal_nds` |
| controller | GPIO, ADC, buses, Wi-Fi or Bluetooth, a camera port; parts that drive 5 V back need a 5 V board or a level shifter; a Linux board is refused for a battery build | board pinouts in `electrical.py` |
| power | wall supply for the peak draw x 1.25, or the cheapest battery whose runtime at the average current (duty cycle, sleep currents, regulator) beats the runtime asked x 1.25 | `power_motors.battery_runtime` |

## One-time part lookups

When a design needs a part its catalog does not have (a level shifter, a plug adapter, a pouch, a heater pad, a big
enough battery), it looks that one part up at shops before it gives up on it (`shop.py`; on in live runs and with
`benchwright design --lookup`). It is a single search for a part this project will buy, not a crawl:

1. The search goes to shops that publish structured product data: Adafruit and Pololu (schema.org Product data on
   each product page), US-dollar Shopify shops (their `suggest.json`), and Mouser when `MOUSER_API_KEY` is set.
2. Each offer's specs are read by rule (volts, amps, mAh, watts, mm, a standard such as Z87.1, a connector) from its
   own name first, then its description, so a page that mentions another product does not lend that product's number.
3. Every requirement of the need must be stated and pass; a spec the offer does not state fails.
4. The cheapest passing offer that is in stock and priced in US dollars wins; ties break on the URL.

The parsed result is cached per query (`data/lookup_cache/`), so the same project gives the same answer when run
again; only the winning part is saved, to `data/found_parts.json`, with the project it was found for and the rules it
passed. When nothing passes, the bill keeps a line that says exactly what to buy ("any 3.3 V to 5 V logic level
shifter ..."), unpriced and flagged. Amazon and Google Shopping are not sources: their terms forbid automated queries
outside their own APIs.

## The learned formula table

When a calculation the design needs is not in engcalc, `learned.py` looks for it in the learned table
(`data/learned_formulas.json`). An entry stores only the formula and its citations: the expression, each variable
with its unit and valid range, the output unit, the source links and the standard texts that give it. It is used only
while it passes two checks, re-run in every process that uses it and in the test suite:

1. **Units:** the expression, evaluated through engcalc's dimension engine with each variable in its stated unit,
   gives the stated output unit.
2. **Agreement:** a second, independent source's form of the relation agrees within 1 % at three points across the
   valid range, or a worked example printed in a source is reproduced.

Inputs outside the valid range are refused. An entry that fails either check goes to `learned_quarantine.json` and is
never used; the design then says which calculation it could not ground. When a needed formula is in neither table and
a model is running online, `learn()` searches the web (pirate textbook hosts are skipped), has the model extract the
formula from the page it read, extracts the same relation from a second page, and runs the same checks. engcalc's own
hand-checked tables are never touched.

| Entry | Sources | Check |
|---|---|---|
| neo-Hookean uniaxial force | Wikipedia "Neo-Hookean solid"; Destrade, Saccomandi and Sgura 2017 (Eqs. 2.3, 2.7, 2.8) | the Cauchy-stress form (Wolfram) agrees |
| neo-Hookean stored energy | Destrade et al. 2017; Wikipedia | the work integral of the force agrees |
| wood screw withdrawal (NDS 2018 Eq. 12.2-2) | AWC NDS 2018 Ch. 12; Engineering ToolBox | reproduces NDS Table 12.2B (#8 at G = 0.50: 117 lbs/in) |
| lag screw withdrawal (NDS 2018 Eq. 12.2-1) | AWC NDS 2018 Ch. 12; USDA Wood Handbook Ch. 8 | reproduces NDS Table 12.2A (1/4 in at G = 0.50: 225 lbs/in) |
| bridge-sensor noise-free resolution | Analog Devices MT-004; TI ADS1220 datasheet Sec. 7.1 | TI's log form agrees |

## Adding to it

- **A part:** add an entry to `data/general_parts_additions.json` (`add`), with the page its price and every value
  came from; null for anything no page gives. Correct an existing part with a `patch` entry.
- **An archetype:** add an entry to `data/archetypes.json` with its sub-assemblies, block types, the terms a source
  uses for each, and the sources. Projects without one still work from the block trigger words.
- **A block:** a definition in `blocks.py`, a sizer in `select.py` (`SIZERS`), and, if it needs a shape, a generator
  in `housing.py`.
- **A formula:** an entry in `data/learned_formulas.json` with two sources or a worked example; `pytest
  tests/test_general.py` re-runs every entry's checks.
