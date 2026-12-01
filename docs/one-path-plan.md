# One path for every project: plan

Status: Phase 1 implemented on `phase-1/one-path` (2026-12-01). Decisions D1-D5 taken as recommended, with the
changes below. D6: the live Qwen3.5-4B runs happen on one desktop, Lemonade and the pipeline together. Phase 2
implemented on `phase-2/live-parts` (2026-12-01): see below. Phase 3 (the parts list a beginner can use, what a build needs to run, stiffness near a vibration source) on `phase-3/beginner-bom`.

## Phase 2: what was done

- **No parts catalog.** Every bought part is a live listing (`design/general/live.py`): each block's sizer keeps its
  physics and buys through one function with the role's listing rules, the specs its check reads (stated by the
  listing or another listing of the same product) and its check run on what the listing states. Only standard
  fasteners and stock material stay as stock (`data/stock.json`).
- **Rules as data** for electronics (`rules/electrical.json`, the electrical rule check in `erc.py`), every actuator
  kind (`rules/actuators.json`; linear actuator and solenoid blocks added), standard building blocks
  (`rules/components.json`: bearing series, screw sizes, wire ampacity, connector ratings, NEMA frames, chip I2C
  addresses), part fit (`rules/compat.json`) and what each listing must be (`rules/roles.json`).
- **Design verification** (`verify.py`): requirements, sizing, parts, fit, electrical, mechanical, firmware and record
  for every sub-assembly and the design, a design review, and `benchwright verify [--replay]` for CI
  (`docs/hardware-ci.md`).
- **Lift:** closed once per candidate motor, with a settling mass loop; frames must state what they carry.
- **Examples:** all seven recorded live with every part from a shop listing, every one verified
  (`bench/results/general-spread.md`).

## Phase 1: what was done

- **One path.** Project-type routing is gone (`is_drone`, `is_ground`, the drone spec in the MCP tools); every
  request runs `design/general/`. The drone and ground pipelines, their data files and their four examples are
  deleted. `tests/test_one_path.py` fails on any project-type routing.
- **Functions, not templates (D1).** `archetypes.json` is replaced by `rules/functions.json`: what each function
  implies, with the reason. All nine former templates are reproduced by the rules. Names of the thing itself (drone,
  quadcopter) count only as the head noun of the request's title.
- **New general blocks:** lift, navigation, radio link, grip. Lift designs each propeller class and pack voltage from
  engcalc and the measured UIUC propeller data and keeps the cheapest that passes; each motor is checked with its own
  kv, resistance and idle current for thrust (including its own weight) and current; the all-up mass is closed from
  listed masses. Rules: `rules/lift.json`, `rules/firmware.json`, `rules/fc_config.json`, `rules/roles.json`.
- **Part picker, moved forward from Phase 2.** `benchwright/picker/`: requirement sets in, a specific listing out
  with per-requirement proof; proof from another listing of the same product; Shop's catalog (across Shopify stores,
  published for shopping agents, no key) and Amazon (read in a browser; a person clears robot checks, logs in and
  buys); every read recorded in `lookups.jsonl` for identical offline replay.
- **No model numbers (D2).** The planner's estimates are no longer used; `tests/test_no_model_numbers.py`.
- **Custom power board (D3).** `board.py` depended on the drone spec, catalog and sourcing modules, so it was removed
  with them. It can be restored from commit `3177962` when the custom board returns as a general option.
- **CI (D7).** A `designs` job installs the CAD extra and replays every example offline.
- **Fixed on the way:** four regex word boundaries in the request reader were stored as backspace characters, so
  "for 15 minutes" was never read as a runtime.

The sections below are the plan as written before Phase 1.

Benchwright should design any hardware through one harness. A drone, an RC car, a kitchen scale and a camera slider
go through the same stages. They differ only in the requirements that calculators and rules produce from the
request. Every bought part is a specific, in-stock product with a price, a link and the listing values that prove it
fits.

This document has seven sections:

1. What the feedback showed
2. What exists today: every place the code branches on project type, verified against `main` at `d90736f`
3. The target harness
4. What happens to each piece
5. Phases, branches and PRs
6. Decisions needed before Phase 2
7. How the acceptance criteria are checked

---

## 1. What the feedback showed

A builder community reviewed a drone that Benchwright designed. Every point traces to a general gap in the harness,
not a drone-only one.

| Feedback | Where it comes from in the code | The general fix |
|---|---|---|
| "H743 flight controller, 30.5x30.5, 8 UARTs": no maker, no product | `drone_parts.json` is a catalog of class-typical made-up parts. `catalog.py:33` stamps every record "catalog (typical)" | The part picker (Phase 2). Every bought part is a real listing, and each requirement is proved by a value the listing states |
| ArduPilot/INAV chosen where manual FPV flying suits Betaflight | `propulsion.py:224` and `firmware.py:21` choose firmware from "has GPS" | A firmware-capability rule. The controller's firmware must support every capability the project needs (position hold, missions, gripper, OSD). The choice comes from a cited data table of what each firmware supports |
| AIO camera with a 25 mW transmitter: no OSD link to the flight controller, short range, and no goggles or monitor listed | Hardcoded in `drone_parts.json` and `carts.py:89` | Three general rules. Compatibility: a video camera that shows flight data needs a link to the controller (OSD protocol). Range: the transmitter power comes from a link-budget calculator and the stated range. Needs-to-operate: a video transmitter needs a receiver and a screen |
| VL53L1X rangefinder on an outdoor 10" drone, but it is an indoor sensor that sunlight blinds | `drone_parts.json` holds a single rangefinder, so it is always picked | An operating-environment rule. The request sets indoor or outdoor (GPS implies outdoor). A sensor passes only if its listing or datasheet states the conditions it works in. An unstated rating fails |
| Printed frames: stiffness is what matters, and PLA as printed is far below carbon | The arm check exists only in `chassis.py`, inside the drone path, and uses ideal filament values | A general stiffness and vibration check for printed structure near a vibration source (motor, propeller, wheel, pump, fan). It uses as-printed material values from cited data and engcalc frequency calculators. When it fails, it switches material, then falls back to buying the part |
| "Flight is not one equation" | Only thrust and energy were checked | Treat the requirement set as the product: thrust, current, vibration, environment, compatibility, firmware, needs-to-operate, all as general rules. The report states which checks ran |

---

## 2. What exists today

### 2.1 Routing: three paths, not two

| Where | Condition | Effect |
|---|---|---|
| `design/pipeline.py:261-265` | `is_ground(text)` (`ground/spec.py:16`, regex for car, truck, rover, ugv and so on, with no air words) | Runs `ground.pipeline.run`. Drops the `allow`, `electronics`, `mechanical`, `carts`, `optimise`, `manual` and `lookup` arguments |
| `design/pipeline.py:266-269` | `not is_drone(text)` (`general/spec.py:14,75`, regex for drone, quad, uav, fpv and so on) | Runs `general.pipeline.run` |
| `design/pipeline.py:270-375` | anything left | Runs the 11-stage drone pipeline |
| `design/pipeline.py:261` | `spec` passed in | Skips routing and always takes the drone path |
| `cli.py:174-177` | `is_drone(request)` | Shows the build-or-buy prompt for drones only |
| `cli.py:187-191` | `design.variant == "general"` | Uses a different rule for "requirements not met" |
| `mcp_server.py:169-240` | `design_spec` / `design_run` | Always build a drone `DesignSpec` and pass `spec=`, so a slingshot sent here takes the drone path |
| `intent.py:23` | `THING` regex hardcodes drone, quad, rc car, rover | Decides only design request versus chat. It does not route |

The keyword routing also misroutes requests today:

- "a robot car that follows a line" and "a phone holder for my car" take the ground path.
- "a quad-channel relay timer" and "a stand for my FPV goggles" take the drone path.
- "an RC plane" takes the general path.

### 2.2 Secondary switches on the design's shape

| Where | What it switches |
|---|---|
| `design/console.py` (:84, 110, 115-120, 131, 150, 187, 194, 200-202) | Progress and summary lines for general, ground and drone designs |
| `design/record.py:145-199` | Title card and build-book pages |
| `evidence.py:228-229` | Calls the drone `requirements.unmet` on every design. On a general design it raises `KeyError`, which is swallowed, so the record wrongly says "every requirement met". This is a bug, fixed in Phase 1 |
| `design/package.py:97` | Drone package layout |
| `ground/pipeline.py:173-178` | Uses the drone `requirements.unmet` |

Cross-imports that the general path depends on, and must keep through the change:

- `ledger`, `state`, `trace` and `llm`
- `render.Item/_box/_mesh/draw`
- `package.FOLDERS/_models/slug`
- `ground.outputs.Doc` and its colours
- the filament table inside `drone_parts.json` (`general/catalog.py:116`, `ground/pipeline.py:38`)

### 2.3 Project-type logic inside the general path

The general path is not free of per-project decisions either. It switches on per-project templates and shapes:

| Where | What is project-specific |
|---|---|
| `data/archetypes.json` and `general/blocks.py:133-144` | Nine regex-matched project templates: slingshot, 3d_scanner, camera_slider, weather_station, scale, wall_bracket, pet_feeder, plant_waterer, robot_car |
| `general/breakdown.py:43-56, 87-94, 122-136` | An archetype seeds the blocks and suppresses word triggers. `_shape_from_words` maps words to a CAD shape (hook → wall_bracket, slingshot → y_fork, car → chassis_plate) |
| `general/sources.py:122-141` | Archetype search terms and source URLs |
| `general/select.py` | Per-block defaults that encode one example: heater = a coffee mug (:1058), launcher = an adult slingshot (:915), linear axis = a camera carriage (:336), rotary axis = a scanner object (:157), wheel drive = a 1 kg robot at walking pace (:475). Also the `elastic_launcher` special case (:1418) |
| `general/housing.py:664-698` | Bespoke CAD per shape: y_fork, camera_tower, rail_ends, radiation_shield, scale_platform, wall_bracket, hopper, stand, chassis_plate |
| `general/outputs.py:39-156` | Build steps per shape (slingshot, bracket, scale, platter, tower, shield) |
| `general/electrical.py:183, 294-424` | Per-block firmware snippets, and a scanner script when a Raspberry Pi is picked |
| `general/review.py:177-191` | Platter-shaft and slingshot slot/gap checks |

### 2.4 Places where a model's number reaches the design

The rule is: no model output number ends up in the design. Today it does in these places:

| Where | What |
|---|---|
| `general/params.py`, `general/select.py:62-75` (`Ctx.assume`) | The planner's `source: "estimate"` values pass a bounds gate and become design inputs. Examples: the mug temperature, the slingshot draw length and stretch |
| `design/specialists.py:226-278` | Model-chosen ArduPilot claw parameters within range gates (`GRIP_NEUTRAL`, `RNGFND1_MAX_CM` and others) |
| `design/specialists.py:98-105` | Model-written jaw CAD replaces the parametric jaw when it passes geometry checks |
| `design/optimise.py:64-67, 110-114` | Model objective weights and a model looks score choose the variant |
| `design/pipeline.py:54`, `ground/pipeline.py:135` | Free-text concept lines, which can carry numbers |

The drone and ground spec readers are already grounded: a number from the model must appear in the request text.

### 2.5 Part sources today

| Source | Used by | State |
|---|---|---|
| `data/drone_parts.json` | Drone path only | 25 KB of class-typical made-up parts. 3 named motors whose sources are overwritten by `LocalCatalog` |
| `data/rc_vehicles.json` | Ground path only | 4 real ready-to-run cars with shop, price and date. Not the made-up pattern, but a fixed list |
| `data/general_parts.json` + additions | General path | Real named parts with datasheets and prices. Hand-curated and dated |
| `general/shop.py` | General path | Live lookup: Adafruit and Pololu search pages, Shopify `/search/suggest.json`, the Mouser API. An unstated spec fails. Price, then URL, breaks ties. Cached in `lookup_cache/`, winners stored in `found_parts.json` |
| `design/lookup.py` | CLI only, by hand | Checks drone-shop prices. Its output `shop_prices.json` is read by nothing |
| `design/carts.py` | Drone path | Per-shop carts with hardcoded FPV queries and a 0.35-3x price window |
| `design/catalog.py` `WebSource` | Nothing | A model read each listing. Never instantiated |

Problems found in `shop.py` that Phase 2 fixes:

- The stored record's `specs` come from the need, not from the listing (`shop.py:275`). The proof is lost.
- Offline runs write `found_parts.json`, which is why that file shows a diff after running the tests.
- There is no shipping cost, no tie-break beyond URL, and no per-requirement proof.
- The search-page adapters conflict with the shops' published crawl rules (see 2.6).

### 2.6 What the shops' robots.txt files allow

Checked on 2026-11-30 with a named user agent:

| Shop | Search path | Product data path |
|---|---|---|
| RaceDayQuads (Shopify) | `Disallow: /search`, so `suggest.json` is excluded | Sitemap listed. `/products.json` answers |
| Pyrodrone, NewBeeDrone, Unmanned Tech (Shopify) | Not disallowed | Sitemap listed. They answer `429` to quick requests, so they rate-limit |
| RotorRiot | No robots rules returned | `429` |
| GetFPV (Magento) | `/catalog/` and filter URLs disallowed | Sitemap listed |
| Adafruit | `Disallow: /search` and `/api/` | Sitemap listed |
| Pololu | `Disallow: /search` | Product pages allowed |
| SparkFun | `Disallow: /search*` and `/api/`, `Crawl-delay: 10` | Product pages allowed |

So "search through `/search/suggest.json`" cannot be the general method if the picker respects robots.txt. The
method that works for every shop:

1. Read the shop's robots.txt.
2. Download its product sitemap, which every shop advertises. Keep it as an index of product URLs for up to 24 hours;
   it never supplies prices or specs.
3. Match product titles locally.
4. Fetch only the few candidate product pages or product `.json`/JSON-LD, honouring `Crawl-delay` and backing off on `429`.

This is one search per part per shop per run, and it replays from cache. Decision D4 below.

---

## 3. The target harness

One pipeline, with the same stages for every request:

```
request
  -> spec: needs with the words they came from; numbers only from the request (rule parse + grounded model reading)
  -> functions: what the thing must do (lift, drive, grip, position, sense, navigate, link, display, heat, pump,
     power, control, structure, enclose ...), each triggered by request words or implied by another function's rule
  -> requirements: calculators (engcalc) + rules turn needs and functions into numbers and requirement sets
  -> parts: one requirement set per bought part -> the picker -> a specific listing with per-requirement proof
  -> compatibility: cross-part checks (mount, connector, voltage, current, protocol); a mismatch re-picks
  -> structure: printed or bought parts sized by calculators; stiffness/vibration check near vibration sources
  -> checks: every rule's check, re-run on the picked parts
  -> firmware/config: written for whichever controller and firmware were picked (ESP32, Arduino, ArduPilot, ...)
  -> BOM + build book + report: plain-English lines, why each spec matters, cost to build and cost to run
```

### Where the knowledge lives

The knowledge lives in data and calculators, not in branches:

- **Functions** (`benchwright/rules/functions/*.yaml`): one file per function. Each one says:
  - what it is triggered by: words, or implication by another function;
  - which calculators produce its requirements;
  - which part roles it needs and the requirement template for each (data, not code);
  - which checks it adds;
  - what each part needs in order to operate.

  The `lift` function, for example, needs thrust from rotating propellers. It produces requirements through the
  thrust, hover-power and current calculators. It needs the roles motor, propeller, speed controller, battery and
  stabilising controller. It adds the checks thrust-to-weight ≥ the cited minimum for controlled flight, propeller
  clearance, and vibration on the structure that holds the motors.

  A multirotor is just a request whose functions include `lift`. The same file serves a ducted lifter or a
  propeller-driven boat (with `propel`).
- **Rules** (`benchwright/rules/*.yaml`): cross-cutting rules keyed on functions or part properties, never on a
  project name. Examples:
  - operating environment;
  - firmware capability;
  - OSD and telemetry links;
  - needs-to-operate;
  - stiffness near a vibration source;
  - connector and voltage compatibility;
  - current derating.

  Every threshold carries a citation, like engcalc's calculators.
- **Calculators** (`engcalc`): every number. The local Python math in the drone and ground modules moves here
  (section 4).
- **Part data**: material properties (as-printed, cited), firmware capability tables, connector ratings and shop
  definitions. Products come from the picker, not from a hand-written catalog.

### Structure and CAD

The per-shape CAD generators (y_fork, wall_bracket, chassis_plate and so on) become a library of parametric
geometry. Function rules choose from it through what the structure must do (hold two loads at a set spacing, mount N
motors on a circle of diameter D, carry a platform on a load cell), never through the project's name. Section 6, D1.

### Parts come from live online listings

There is no pre-built catalog. Every design run looks up every bought part online, at run time:

- **Price and stock are read live**, from the product page or the official API, at the moment the design is made.
- **The shop's product list** (its sitemap) is only an index of where products live. It is refreshed when older
  than 24 hours, and it never supplies a price, stock or spec.
- **The cache is for replay.** It records what a run read, so `--replay` of that run gives identical output without
  the network. A new design never uses another design's cached results as its parts.
- **If no shop answers**, because the network is down or every shop refuses, the line says "generic, unverified: no
  live listing found", names the requirement set it needed, and lists the shops tried. It is never filled from a
  stored list.

Today the general path looks up parts only with `--lookup` or in live mode, and otherwise uses
`general_parts.json`. After Phase 2, lookup is always on. The offline option only replays a recorded run.

### What models do

Models still read the request, name functions backed by the request's words, and map requests to tool calls. They
never supply a number.

Where a value is needed and the request does not state one (for example the mug temperature), it comes from a cited
default in data, chosen by a rule, or the run asks the user. The planner's "estimate" path is removed (D2).

---

## 4. What happens to each piece

Each piece goes to one of:

- **(a)** an engcalc calculator
- **(b)** a general rule or check
- **(c)** part or reference data
- **(d)** deleted
- **(k)** kept as shared harness code, made type-neutral

"After" means the piece is deleted only once the one path reproduces what it did.

### Routing and entry points

| Piece | To | Notes |
|---|---|---|
| `is_drone`, `DRONE_WORDS` (`general/spec.py:14,75`) | d | |
| `is_ground` (`ground/spec.py:16`) | d | |
| Routing in `pipeline.run` (:261-269) | d | `pipeline.run` becomes the one path |
| `cli.py:174-177` build-or-buy prompt | b | It becomes a general question asked when a rule offers a build-or-buy choice for any part |
| `cli.py:187-191` | k | One "requirements not met" rule |
| `mcp_server.py` `design_spec` and `design_run` | k | Rewritten on the one path's spec and run |
| `intent.py:23` `THING` regex | b | Detects design requests from function triggers, not a list of project names |
| `console.py` and `record.py` branches | k | One summary format driven by the requirement rows |
| `evidence.py:228` | k | Uses the one path's requirement rows, which also fixes the bug |

### Drone pipeline (`benchwright/design/*.py`)

| Piece | To | Notes |
|---|---|---|
| `pipeline.py` drone stages, `concept()` rotor-count naming | d after | Rotor count becomes a calculator-and-rule output of `lift` (thrust per rotor against available propellers and motors) |
| `spec.py` (drone spec reader) | d after | Its grounding test (model numbers must appear in the request) moves to the general spec reader. The T/W targets by use (2.0, 2.5, 4.0) become cited rule data. The gripper defaults (150 g, 80 mm) become cited data or a question to the user |
| `requirements.py` field list and labels | d after | `unmet`, `closest` and `fmt` become the general requirement-row helpers (k). The max-payload formula becomes a calculator (a) |
| `propulsion.py` `screen()` local math | a | New calculators: loaded rpm from kv (with the loaded-speed factor as a cited input), motor/pack/propeller-limited max rpm and output cap, hover rpm and rotation frequency, electrical hover power through ESC, motor and avionics efficiencies, all-up-weight budget, rotor-circle diagonal and propeller-tip clearance. The existing `propeller_static_thrust`, `multirotor_thrust_to_weight`, `rotor_hover_power`, `battery_runtime_power` and `battery_c_rate` stay |
| `propulsion.py` compatibility rules (4-in-1 for quads, ≤3.5" on 20 mm, GPS ⇒ H743) | b / d | Mount pattern and ESC form factor become compatibility checks on listing values. "GPS ⇒ H743" is deleted; the firmware-capability and serial-port rules replace it |
| `propulsion.py` firmware choice, DShot600, ELRS | b | The firmware-capability rule, and a protocol compatibility check between controller and speed controller or receiver |
| `propulsion.py` assumption constants (:28-51) | c | Cited rule and calculator inputs |
| `esc.py` | d | Dead code; nothing imports it |
| `gripper.py` grip force and servo torque | a | Grip force F = m·g·n·SF/(2μ) and servo torque become calculators. The beam, stress, pin, gear and GSD calculators already exist |
| `gripper.py` litter-item table, jaw sizes, "approach from 1.5 m" | c / b | Object sizes come from the request, or from cited data when it names the object. Jaw geometry goes in the parametric library. The approach height becomes a rule output of `sense` |
| `chassis.py` arm search, rotation frequency, plate check | a + b | The general stiffness/vibration check (section 5.5). Layout geometry goes in the parametric library (k) |
| `chassis.py` "legs when payload", canopy when sleek | b / d | Legs become a ground-clearance rule (a hanging payload or grip needs clearance below). The canopy is deleted (looks-only) |
| `harness.py` | k | Wire gauge already runs through engcalc. Made function-neutral and used for every project with wiring |
| `wiring.py` (always says XT60) | k | Takes connector names from the picked parts |
| `board.py`, `board_report.py`, `fab.py` (custom power board) | k or d | D3 |
| `firmware.py` | b + k | The general firmware/config stage. Writes config for the picked controller and firmware. `FRAME_CLASS` and the battery-failsafe thresholds come from calculators and cited data |
| `specialists.py` | d | Its model numbers in firmware and its model CAD are removed (D2). The board copper review is already engcalc-checked; it goes with `board.py` (D3) |
| `optimise.py` | d | Model weights and the looks score pick designs. Replaced by the deterministic ordering in the picker and rules: pass all, then cheapest |
| `power_ratings.py` | k | Bus TVS, capacitor and connector ratings already use engcalc; becomes a general power-bus rule. Cell voltages become cited data |
| `verify.py` mass loop, CG, clearances | k + a | The mass-closure loop becomes a harness stage for every project. Propeller-tip clearance becomes a calculator |
| `catalog.py` (`LocalCatalog`, `WebSource`) | d | Replaced by the picker |
| `lookup.py`, `shop_prices.json` | d | Replaced by the picker's adapters. The JLCPCB check moves into the picker as the LCSC/JLCPCB adapter |
| `carts.py` | k | Carts are built from the picker's results, for any project. The hardcoded queries and price window are deleted |
| `sourcing.py` | b | Build-or-buy becomes a general rule. Its estimated prices are deleted |
| `manual.py`, `report.py`, `workshop.py`, `skillart.py`, `fasteners.py` | k | Become step generators driven by the parts and joints in the design, not by drone step titles. `report.py`'s re-computed arithmetic is replaced by the ledger's values |
| `rationale.py` | k | Becomes the BOM "why" lines (section 5.7) |
| `render.py`, `package.py` | k | Split the shared helpers from the drone scene |
| `record.py`, `cadsandbox.py`, `state.py`, `trace.py`, `ledger.py`, `llm.py` | k | `state.py` drops the drone-only fields and the `DesignSpec` import |

### Ground path (`design/ground/`)

| Piece | To | Notes |
|---|---|---|
| `spec.py` dog-speed target | c | Cited speed data, used when a request names an animal. The rule is general: "must outrun X" ⇒ speed ≥ X × margin |
| `screen.py` local battery current and run-time, grass-speed solve | a | `battery_runtime_power` exists. Add a calculator for top speed against rolling resistance |
| `screen.py` tyre ≥ 2 × grass, clearance, tip-over, dog-safety checks | b | General ground-clearance and tip-over rules on `drive`. Safety checks on bystanders and animals become a general rule for any moving part |
| `pipeline.py` "always buy a ready-to-run car" | b | Build-or-buy at assembly level: the picker can return a complete vehicle when a listing meets the whole requirement set |
| `cad.py` TPU bumper | k | Parametric library |
| `outputs.py` `Doc` and colours | k | Move to a shared module |
| `data/rc_vehicles.json` | c / d | The cars become picker candidates through the shop adapters. The cited assumptions move to rule data |

### General path (`design/general/`)

| Piece | To | Notes |
|---|---|---|
| `data/archetypes.json`, `match_archetype`, archetype seeding in breakdown and sources | d after | Functions and implication rules replace them (D1) |
| `_shape_from_words` | b | Structure is chosen by what it must carry (D1) |
| `select.py` sizers and the `SIZERS` dispatch | k | Become the per-function requirement producers. Their hardcoded calculator IDs move into the function data |
| `select.py` per-example defaults (mug, slingshot, camera carriage, scanner object, 1 kg robot) | c / d | Cited defaults, or ask the user (D2) |
| `housing.py` shape generators | k | Parametric library, chosen by function rules |
| `outputs.py` per-shape steps | k | Generated from parts and joints |
| `electrical.py` per-block firmware, scanner script | k | The general firmware/config stage |
| `review.py` slingshot and platter checks | b | General checks: clearance between moving parts, fit of a shaft in a bore |
| `params.py` estimate path | d | D2 |
| `shop.py` | k | Becomes the picker (Phase 2) |

### Data files

| File | To |
|---|---|
| `drone_parts.json` | d as a part source. Its filament table moves to `materials.json` (c) with as-printed values and sources |
| `rc_vehicles.json` | See the ground path |
| `archetypes.json` | d (D1) |
| `shop_prices.json` | d |
| `general_parts.json` (+ additions) | d as a part source. No design picks from a pre-built list. Its entries can seed test fixtures for the matcher |
| `found_parts.json` | d. Replaced by the picker's per-run cache, which replays one run and is never read as a catalog by another run. Tests stop writing to the repo |
| `lcsc_parts.json` | c. Used by the LCSC/JLCPCB adapter |

### Examples

The three drone examples, `rc-car-dog-chase`, and the six general examples are regenerated by the one path. An example
the one path cannot reproduce yet is removed, after you approve.

---

## 5. New general rules

None of these names a project type.

### 5.1 Operating environment

The spec gets an `environment` field, read from the request: indoor, outdoor, wet, dusty, temperature range,
sunlight. Some functions imply it; `navigate` with GNSS implies outdoor.

Every part with an environment-sensitive function (optical sensors, electronics enclosure, motors, batteries) needs
the listing or datasheet to state the matching rating: outdoor or sunlight immunity, IP rating, temperature range.
An unstated rating fails.

### 5.2 Firmware capability

A cited table lists what each controller firmware supports: position hold, waypoint missions, gripper output,
rangefinder, OSD, telemetry protocols, and the supported boards.

The needed capabilities come from the functions. The picker requires the controller's listing to state support for
a firmware that has them all. Among firmwares that fit, the rule prefers the one whose documented scope is closest
to the use: piloted-only versus autonomous.

### 5.3 Links between parts

Each part role declares the links it needs: serial ports (with the use of each one), I2C, PWM outputs, OSD or video,
power rails, connector types.

A compatibility check counts what the picked controller states against what is needed. For example: radio, GNSS,
video control and telemetry need 4 serial ports, and this board states 8. A mismatch re-picks.

### 5.4 Range

A new engcalc calculator: free-space path loss and link budget (Friis, with ITU-R P.525 cited). From the requested
range it produces the minimum transmit power or receiver sensitivity for video, control and telemetry links. Legal
power limits are rule data per region.

### 5.5 Stiffness and vibration near a vibration source

This runs for any structural part that is printed, or bought without a stated stiffness, and that carries or sits
next to a part declaring an excitation frequency:

- motors and propellers: rotation and blade-pass frequency;
- wheels;
- pumps;
- fans.

The check:

1. Compute the first natural frequency with engcalc (`beam_natural_frequency_section`, `rectangular_plate_ss_frequency`, `beam_point_mass_frequency`).
2. Compare it with the excitation band, using a cited separation margin.
3. Use as-printed material values (cited, with layer direction), not ideal resin values.

If the check fails, Benchwright tries the stiffer listed materials. If none passes, it turns the part into a bought
part with a requirement set (mount pattern, size, material) for the picker.

A controller with an IMU mounted on such a structure also gets the rule "isolation mounts required".

### 5.6 Needs to operate

Every part role declares what it needs in order to be used:

- battery → a charger for its chemistry and cell count;
- radio receiver → a transmitter on the same protocol;
- video transmitter → goggles or a screen on the same system;
- microcontroller → a USB cable of its connector type;
- 3D-printed parts → a printer or a print service.

These items are picked like any other part. The BOM lists them under "to run it", with a "skip if you already own
one" flag.

### 5.7 The BOM line

Each line has:

- the product, maker, shop, link, price and date checked;
- one plain sentence on what the part does;
- the one to three specs that matter, each with why (generated from the requirement that produced it). For example:
  "8 serial ports: the radio, GPS, video control and telemetry each need one; this board has 8".

The BOM totals give "cost to build" and "cost to run it", with items you may already own listed separately.

---

## 6. Phases, branches and PRs

All work branches from `main`, with one branch and one PR per phase, in small commits.

### Phase 1: one path (`phase-1/one-path`)

1. Add tests that fail on any project-type routing. They grep the pipeline, CLI, MCP and intent for the routing
   symbols, and check that requests that used to be misrouted reach the one path.
2. Add the function and rule data model and loader (`benchwright/rules/`), and move the general path's per-block
   triggers into it.
3. Add the new engcalc calculators listed in section 4, each with a citation, a valid range and golden tests.
4. Build the picker core early, since the new blocks cannot choose parts without it: requirement sets, the listing
   and proof records, the run cache, and the Amazon reader (Phase 2, item 2), with proof across listings of the same
   product (Phase 2, item 3). Then write the `lift`, `propel`, `drive`, `grip`, `navigate`, `link` and `structure`
   function files on top of it. No stored catalog is a source of picks.
5. Move firmware/config, harness, power-bus, mass-closure and the build-book generators into the shared harness.
6. Remove the routing, then delete the drone, ground and archetype code once the regenerated examples match (after
   approval, see D5).
7. Make the evidence record use the one path's requirement rows.

### Phase 2: the part picker (`phase-2/part-picker`)

1. Requirement sets as data, produced by function rules.
2. One adapter interface with these adapters:
   - **Amazon, first.** A browser (Playwright driving the installed Edge) reads Amazon's public search and product
     pages: title, price, availability, brand, part number, the bullet points and the "Technical Details" and
     "Product information" tables. Rules:
     - one search per part per run, at a human pace, cached;
     - no log-in and no purchasing;
     - no CAPTCHA solving and no disguising the browser. When Amazon shows a robot check, the run pauses, shows the
       page in a visible window for the user to clear, and continues.

     Tested 2026-11-30: a search returned 48 results with prices, and a product page gave price, stock, maker part
     number, weight, rated current and power.
   - Shopify hobby shops (sitemap-first, product `.json`);
   - schema.org product pages (Adafruit, Pololu, SparkFun, GetFPV);
   - DigiKey and Mouser APIs, when their keys are set;
   - LCSC/JLCPCB.

   Every adapter is cached and replayable offline.
3. **Proof across listings of the same product.** A spec the chosen listing does not state can be proved by another
   listing of the same product: the same maker and the same model or part number, for example the maker's own page
   or a hobby shop. The record names the listing and field each value came from. A spec no listing states still
   fails.
4. The order of choice:
   1. passes every requirement;
   2. in stock;
   3. lowest total cost, including shipping when the source states it;
   4. more requirements proved by stated values;
   5. shop name;
   6. product URL.
5. Every pick records each requirement, the value the listing states and the field it came from. No match ⇒ the
   requirement that failed and the shops it failed at, plus a line marked "generic, unverified".
6. Compatibility checks after picking, re-picking on a mismatch.
7. **Buying stays with the person.** The person clears any robot check, logs in and buys. Benchwright builds one
   Amazon add-to-cart link for the whole parts list (Amazon's `cart/add.html?ASIN.1=...&Quantity.1=...` form), which
   the person opens in their own browser and confirms; links for the other shops' carts likewise.

### Phase 3: a BOM a beginner can use (`phase-3/beginner-bom`)

Sections 5.5 to 5.7, plus the plain-language lines throughout the build book and report.

---

## 7. Decisions needed before Phase 2

These are places where the brief and the code disagree, or where the answer is yours.

**D1. The general path has its own per-project templates** (archetypes, structure shapes, per-example defaults;
section 2.3). The brief says no project type gets hardcoded decisions, and also that the six general examples must
regenerate and still meet every requirement.

- **Recommendation:** remove archetypes in Phase 1 as well. Keep the CAD shape generators as a parametric library
  chosen by function rules.
- **Risk:** some examples may lose sub-assemblies the templates used to add (for example, the scanner's lighting).
  Those come back as implication rules, such as "imaging implies illumination when the request asks for even light".

**D2. Model numbers.** The planner's "estimate" values, the model firmware parameters and the model scores do put
model numbers into designs today (section 2.4). Removing them means:

- the mug-warmer temperature, the slingshot draw length and similar values come from cited defaults in data;
- otherwise the run asks the user.

- **Recommendation:** cited defaults, each listed in the report under "assumed, change it if yours differs".

**D3. The custom power board** (`board.py`, `fab.py`, `board_report.py`, `specialists` board review, about 1,900
lines) exists only for drones.

- **Option 1:** keep it as a general "custom board" option any project can choose, through the build-or-buy rule.
- **Option 2:** delete it, along with the `claw-drone-custom-board` example.
- **Recommendation:** keep and generalise it, but in a later phase. Phase 1 picks bought controllers and power
  modules for every project.

**D4. Shop search versus robots.txt.** (Decided: Amazon is read through a browser at a human pace, with a person
clearing robot checks, logging in and buying; the other shops sitemap-first.) `/search/suggest.json` is disallowed at RaceDayQuads, Adafruit, Pololu and
SparkFun (section 2.6), so the current `shop.py` adapters don't respect robots.txt.

- **Recommendation:** sitemap-first lookup for every shop. Prices, stock and specs are always read live from the
  product page or JSON.
- **Cost:** one sitemap download per shop per day, a few MB each, plus a handful of product-page reads per part.

**D5. Large deletions.** Phase 1 removes:

- the drone pipeline modules (about 9,000 lines);
- `design/ground/` (about 1,400 lines);
- `drone_parts.json`, `rc_vehicles.json`, `archetypes.json`, `shop_prices.json`;
- the drone/ground tests that only cover deleted code.

This happens only after the regenerated examples match. Do you approve these deletions once that holds?

**D6. Where the live acceptance run happens.** The Qwen3.5-4B / gpu-8gb drone run needs Lemonade on an 8 GB GPU,
either this desktop or the laptop.

**D7. CI coverage.** CI does not install the `[cad]` extra, so every full design run is skipped there today. "CI
green" would not prove the examples regenerate.

- **Recommendation:** add a CI job that installs `[cad]` on Ubuntu with Python 3.11 and replays the examples offline
  from their cassettes and lookup caches.

---

## 8. How the acceptance criteria are checked

| Acceptance criterion | Evidence |
|---|---|
| No project-type routing in the pipeline | A test that greps `benchwright/` for `is_drone`, `is_ground`, `archetype` and the routing branches, and fails if any are found. Plus routing tests on the formerly misrouted requests |
| Six general examples regenerate and meet every requirement | Replay from cassette and cache in the CAD CI job. Every requirement row is `ok` |
| The drone request runs through the one path | A live run on gpu-8gb with Qwen3.5-4B. For every bought part: a specific product with live price and link, per-requirement proof, cost to build and cost to run, and plain-English lines. Thrust, flight-time and current checks pass. The run's folder is committed under `examples/` |
| Offline reruns are identical | Run the replay twice and compare hashes of `design.json`, the BOM and the report text |
| Picker tests | Requirement pass/fail; an unstated spec fails; the tie-break is deterministic under shuffled offers; a cache replay makes no network calls; robots-disallowed paths are never fetched |
| No model number in the design | A test that runs a replay with a model stub returning out-of-range and invented numbers, and asserts that none reach `design.json`. Each number in `design.json` traces to the request, a calculator in the ledger, a listing or cited data |
