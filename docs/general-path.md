# The design path: any hardware project

Every request takes the same path. `benchwright/design/pipeline.py` hands it to
`benchwright/design/general/pipeline.py`, and every project goes through the same seven stages and ends in the same
numbered folders. Projects differ only in the functions their words call for and the requirements those functions
produce.

```
benchwright design "a 3D scanner for small objects"
benchwright design "a slingshot"
benchwright design "a WiFi weather station that logs temperature, humidity and pressure every 5 minutes and runs on battery for a week"
benchwright design "a drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes"
```

## What the model does, and what the tools do

The model has one job: translate the request into tool calls. It names the sub-assemblies (each a block from the
vocabulary below) and proposes each block's tool arguments (`params.py`: a unit, bounds and a default for each). A
number reaches a tool only when the request states it: the argument must exist and sit inside its bounds, and the
words the model quotes must be in the request and hold that number with a unit of the same kind ("60 cm travel" is a
length, never a runtime). Any other number the model proposes is logged and not used; the sizer's listed default
stands instead. Everything after that is deterministic: engcalc calculators, the part picker, the CAD, the checks.
The same tool calls always give the same design. `tests/test_no_model_numbers.py` runs a model that answers every
call with invented numbers and checks that the design comes out the same as with no model.

With no model, the rules make the same calls from the request's words, and every argument falls back to its listed
default. The report's assumptions table says which values came from the request and which from a default.

## The stages

| Stage | What happens | Who decides |
|---|---|---|
| 1 requirements | The request becomes a `GeneralSpec`: a title, every number it states as a must-pass rule (`REQ-...`, tied to the words it came from), and the features it asks for (Wi-Fi, battery, display, outdoor ...). | The planner model reads it first; a number counts only when the request has that number, a feature only when the request has a word for it. The rules decide the rest. |
| 2 breakdown | The project's sub-assemblies, each a block (below). The rules build a breakdown from the block trigger words in the request and what those functions imply (`benchwright/rules/functions.json`); then the breakdown is checked against the project's Wikipedia article: does the source name each sub-assembly? | `breakdown.py` and `sources.py`. The planner model proposes its own breakdown from the block vocabulary; a sub-assembly it adds is kept when the request's words, a rule or a source backs it, and a required one it leaves out is added back with a note. Only source verdicts and URLs are kept, cached in `data/source_cache/`, and every run writes the verdicts it used to its own `sources.json`; a replay of a recording that has one reads only that file, so the shared cache never changes what a replay builds. |
| 3 parts | Each sub-assembly's parts and what each does (the block's part roles), compared with the model's own list. | Block definitions; the model's list is logged against them. |
| 4 selection | Each block's sizer works out what its sub-assembly needs with engcalc calculators. Every bought part comes from a live shop listing through the part picker, with the listing's words as proof for each requirement; only standard fasteners and stock material come from `data/stock.json`. The controller and power come last, from everything else's pins, buses, radio, rails and current budget against the runtime asked for. | engcalc, the part picker (`benchwright/picker/`), `live.py`, `rules/actuators.json` and `rules/components.json`. |
| 5 housing | The model picks the layout (material, lid, which face the ports go on, mounting, vents) from a short list; code draws the enclosure or frame in CadQuery around the chosen parts' real dimensions and mounting holes. Frames are sized by beam bending at the load they carry. | The mechanical model for the layout (checked: PLA is refused outdoors, wall mounting needs words for it); parametric code for the geometry. |
| 6 review | Hard geometry checks on the CAD, then a vision model scores the renders. | The checks decide; the vision score is advice and can only warn. |
| 7 package | Project report (PDF and Markdown) with the requirements traceability table, `parts.md`, the bill of materials, the build book, STEP and STL files, renders, the wiring sheet, firmware and every calculation. | `outputs.py` and `fcconfig.py`. |

## Functions, not templates

A build is described by what it does. `blocks.py` holds the vocabulary; each block has a title, what it does, its
part roles and the request words that call for it.

- **Trigger words** count anywhere in the request: "turntable" calls for a rotary axis, "GPS" for navigation, "claw"
  or "pick up" for a gripper, "flies" or "hovers" for lift.
- **Names of the thing itself** (drone, quadcopter, multirotor, UAV) count only as the head noun of the request's
  title (the `head` field of the lift block). "a drone with a claw" is a drone; "a drone landing pad" is a pad.
- **What functions imply** is data in `benchwright/rules/functions.json`, applied until nothing changes. Each rule
  fires on the blocks already in the build (and, where it says so, on request words or feature flags), adds a block,
  a structure shape or a setting, and gives the reason shown in the report. For example: a launcher implies
  ammunition and a fork; a load cell implies a platform, a display and a tare button; an outdoor air-temperature
  sensor implies a radiation shield; wheel drive implies a chassis. No rule names a project.
- **General rules in code** (`breakdown.py`): anything that lifts itself gets a radio control link; anything with a
  motor or a sensor gets a controller, power and, unless it flies on a bought frame, an enclosure.
- **The planner's own sub-assemblies** are checked by name: a name that is another block's words is sized as that
  block ("gps_module" is navigation, "vr_controller" is FPV video); one named after a part another block already
  buys or carries (a flight controller's IMU, the lift's motors) is left out; and an FPV build's camera is the FPV
  camera unless the request asks for photos.

`design_spec` (MCP) and `rule_breakdown` return the sub-assemblies and the rule behind each one, so the breakdown can
be read before a run.

## Lemonade model switching

Each stage asks the profile's model for its role, so a machine with more memory can put a larger planner on the
breakdown and a vision model on the review, and Lemonade loads and swaps them per call (`/load`, `/unload`,
`max_loaded_models`):

| Call | Role | Schema-locked answer | Gate |
|---|---|---|---|
| `general_requirements` | general | title, requirements (kind, value, words), features | numbers must be in the request; features need request words |
| `breakdown` | general | sub-assemblies (name, block from the vocabulary, purpose) | kept only with request words, a rule or a source backing it |
| `args_<block>` | general | each block's tool arguments (name, value, source, words) | in bounds, and stated in the request with a unit of the same kind; otherwise not used |
| `parts_functions` | general | parts and functions per sub-assembly | compared with the block's roles, logged |
| `housing_layout` | mechanical | material, lid, ports face, mount, vents | enum-checked; PLA refused outdoors; mounting needs words |
| `review_vision` | vision | score 0-10, issues | range-checked; a warning only |
| `learn_extract` | general | a formula from a page (only when a calculation is missing) | units check and a second source before use |

Every model answer has a rule fallback, so a run with no model (`--offline`) designs the same project from the
rules. The model's contribution is recorded call by call in `07_calculations/model_trace.md`.

## The rules

- **No budget given:** the cheapest design that does the task. Every choice takes the cheapest part that passes.
- **Budget below what the spec needs:** the cheapest design that meets the spec, and the report states the gap
  (`$X above the ask`).
- **Every stated requirement is a must-pass rule** with a row in the traceability table: the request words, the rule,
  what in the design satisfies it, the measured value, pass or fail. Each sub-assembly's function gets a row too.
- **A value no page gave is never guessed into a pass.** A listing that does not state a spec fails that
  requirement; a part with no published size is left out of the box and flagged; a load cell with no published holes
  gets no holes in the CAD (the build book says to mark and drill them).
- **Every value the design had to assume is listed** in the report's assumptions table with its reason (a default
  object size, a draw length, a safety factor).
- **A function no block designs is named, not dropped.** `rules/scope.json` lists them: walking on legs, moving on
  or under water, a mains heating appliance, an arm or stand adjusted by hand. When the request names one, the design
  keeps what the blocks can build and adds a `REQ-SCOPE-*` requirement for that function, which fails, so the run
  says what it left out.
- **The firmware drives what the wiring sheet wires.** Every pin on the sheet is driven or read by the firmware;
  every output answers to its name from the serial monitor ("RELAY on", "SERVO1 120", "PUMP2 1500"), and a Wi-Fi
  build serves a page that takes the same commands. A pin left untouched fails the firmware stage.

## Blocks

`structure`, `enclosure`, `controller`, `power`, `rotary_axis`, `linear_axis`, `wheel_drive`, `arm`, `positioner`,
`sensing`, `weighing`, `imaging`, `illumination`, `display`, `user_input`, `alert`, `audio`, `haptic`,
`timekeeping`, `storage`, `fluid_pump`, `valve`, `relay`, `heater`, `fan`, `conveyor`, `blinds`, `electromagnet`,
`linear_actuator`, `solenoid`, `elastic_launcher`, `ammo`, `lift`, `navigation`, `radio_link`, `fpv_video`, `grip`,
`fixings`.
Each is defined in `blocks.py` and sized in `select.py` (`SIZERS`; lift in `lift.py`). A block can name blocks it
`replaces` (an arm does the lifting a "lift a 200 g ..." would otherwise call a linear actuator for; a relay switches
the user's own heater, so no heater is bought) and words it `covers` (a planner's "joint_motor_1" is part of the arm).

Which projects each block serves, most common first:

| Projects | Blocks |
|---|---|
| robot cars, line followers, obstacle avoiders, self-balancing robots | `wheel_drive`, `sensing` |
| smart home: lamps, appliances, garage doors, thermostats for a heater you own | `relay`, `sensing` |
| plant watering, cocktail machines (one pump per liquid), sprinklers on a tap or hose | `fluid_pump`, `valve` |
| locks, flaps, pan-tilt mounts (two servos), robotic hands (a servo per finger), sorting flaps | `positioner` |
| robot arms | `arm`, `grip` |
| plotters, drawbots, CNC (two or three belt axes), camera sliders | `linear_axis` |
| turntables, feeders, scanners | `rotary_axis` |
| motorized blinds and curtains | `blinds` |
| conveyor belts and sorters | `conveyor`, `sensing`, `positioner` |
| music players, talking doorbells, sound effects | `audio` |
| wearables and notifiers | `haptic` |
| magnetic pick-up | `electromagnet` |
| drones | `lift`, `navigation`, `radio_link`, `fpv_video`, `grip` |

| Block | How it is sized | Calculators |
|---|---|---|
| rotary_axis | inertia of the load and platter, acceleration to speed, bearing friction; torque x 2; step size under a quarter of the view step; a bearing that carries 3 x the load and leaves a printable hub | `dynamics_vibration.mass_moment_of_inertia`, `dynamics_vibration.torque_from_force`, `power_motors.motor_acceleration_torque` |
| linear_axis | rolling resistance, acceleration (and gravity if vertical) into belt torque; torque x 2; resolution | `power_motors.linear_axis_drive`, `power_motors.stepper_resolution` |
| wheel_drive | torque and speed at the wheels for the mass, slope and top speed | `power_motors.wheel_drive_sizing` |
| imaging | the object fits the frame at the camera's distance (and its closest focus); two pixels per feature at the accuracy asked | `optics_cameras.camera_fov`, `optics_cameras.ground_sample_distance` |
| weighing | cell capacity at or above the load; noise-free resolution under the step asked; full-scale signal inside the ADC range | learned `noise_free_resolution_bridge` |
| sensing | the cheapest set of sensors that covers every quantity the request names | |
| heater | heat lost by convection and radiation at the set temperature, x 1.5 | `thermal.natural_convection`, `thermal.radiation_small_body` |
| elastic_launcher | band force and stored energy at full draw (neo-Hookean), shot speed with a third of the band mass moving, range | learned `neo_hookean_uniaxial_force` / `_energy`, `dynamics_vibration.kinetic_energy`, `dynamics_vibration.projectile_motion` |
| lift | each standard propeller class and pack voltage designed in turn (below) | `power_motors.propeller_static_coefficients`, `power_motors.motor_propeller_operating_point`, `power_motors.multirotor_thrust_to_weight`, `power_motors.battery_runtime_power`, `power_motors.battery_c_rate`, `power_motors.rotor_tip_clearance` |
| navigation | a GNSS receiver with a compass, for position hold and return home | |
| radio_link | a receiver the flight controller reads over a serial link, and a handheld transmitter on the same protocol | |
| fpv_video | an FPV camera, a video transmitter and goggles on one video system (`rules/fpv.json`: the one the request names, else analog, whose parts all work together on 5.8 GHz); each listing must state it, and the transmitter must run from the flight pack or 5 V (`ERC-VTX-POWER`) | |
| grip | jaw force to hold the object by friction through the build's acceleration, then the servo torque at the jaw arm | `machine_elements.friction_grip_force` |
| arm | joints sized from the tip in, arm straight out: each lifting joint holds the payload, the gripper, every servo beyond it at its stated mass and the links; torque x 2; the base by the arm's inertia and its bearing's friction | `power_motors.robot_arm_joint_torque`, `dynamics_vibration.torque_from_force` |
| positioner | servo torque at the arm length, x 2; one servo per axis (pan-tilt: two) or per finger | `power_motors.robot_arm_joint_torque` |
| relay | the appliance's watts (the request's, or `rules/loads.json`) at the mains voltage, x 1.25 for a steady load or x 2 for a motor or lamp's switch-on surge; a garage door opener's button is a dry contact | |
| valve | a normally closed solenoid valve, so the line shuts without power, on a MOSFET board with a flyback diode | |
| audio | an MP3 board with its amplifier, a speaker within its output, a card for the files | |
| haptic | a coin vibration motor on a MOSFET board | |
| conveyor | roller torque for the load sliding on the bed, roller speed for the belt speed; a gearmotor at 40 % of stall and 70 % of no-load speed, and an H-bridge | `dynamics_vibration.torque_from_force` |
| blinds | the blind's weight on the roller (a tilt rod: the rod alone), x 2; the speed that opens the window in the time set; a gearmotor and an H-bridge | `dynamics_vibration.torque_from_force` |
| electromagnet | holding force above the steel's weight x 3 (a rated force is on thick flat steel) | |
| structure | section thickness from the bending moment at the load, against the filament's strength over the safety factor; stands sized against tipping | `mechanics_solids.section_rectangle`, `mechanics_solids.bending_stress`, `materials.filament_properties`, `dynamics_vibration.tip_over_stability` |
| fixings | withdrawal of the top screw against the bracket's pull-out | learned `wood_screw_withdrawal_nds` |
| controller | GPIO, ADC, buses, Wi-Fi or Bluetooth, a camera port; parts that drive 5 V back need a 5 V board or a level shifter; a Linux board is refused for a battery build | board pinouts in `electrical.py` |
| power | wall supply for the peak draw x 1.25, or the cheapest battery whose runtime at the average current (duty cycle, sleep currents, regulator) beats the runtime asked x 1.25, and whose rated current, derated, covers the peak; motors on 5 V past what a board's USB passes get their own 5 V supply, wired through a screw terminal past a barrel jack's 2.5 A | `power_motors.battery_runtime` |

## The lift block

`lift.py`, with its rules in `benchwright/rules/lift.json` and `firmware.json`. A build that holds itself up in the
air with its own rotors goes through the same stages as every other block:

1. **Each option in turn.** Every standard propeller class in `prop_sizes_in` (5, 7, 10, 13 in) is designed on
   every pack voltage in `cells` (4S, 6S). Nothing is chosen by a rule of thumb.
2. **Propeller data.** `power_motors.propeller_static_coefficients` gives static thrust and power coefficients from
   measured UIUC propeller data (table `power_motors.uiuc_static_props`), first at a planning pitch, then at the
   bought propeller's own stated pitch.
3. **Real listings.** The motor, propellers, flight battery, speed controller, frame and flight controller are each a
   requirement set for the part picker. The frame must be made for the propeller size (up to 1.5 times it) and must
   state what it can carry: a maximum take-off weight, a weight class, a payload or the largest battery it takes
   (`frame_capacity` in `lift.json`). Every weight limit it states must hold: the all-up mass within its take-off
   weight, everything it carries within its payload. A frame that states none is not picked, so a cheap light frame
   cannot end up carrying a heavy pack. The battery's size against the frame's is a part fit (`battery-in-frame` in
   `compat.json`): the battery is bought again within it. When the flight needs more battery than the frame takes,
   the option is designed once more with motors efficient enough at hover for the frame's largest battery to last
   the flight (that battery's usable energy over the flight time, less the avionics, per rotor).
4. **Each motor's own values.** `power_motors.motor_propeller_operating_point` runs on the picked motor's stated kv,
   winding resistance and idle current: thrust at full throttle must be at least twice the hover thrust (including
   the motor's own weight), and the current must stay within the motor's rating.
5. **Mass closed from listings.** The all-up mass is the sum of the listings' stated masses plus the payload and a
   hardware allowance; the loop repeats until it changes by less than 2 %.
6. **Final checks.** Thrust-to-weight, flight time from the picked battery's stated capacity, peak C-rate against its
   stated rating, and the minimum wheelbase for the tip gap.
7. **Choice.** The cheapest option that passes every check is kept. It is then compared once more across every shop.

A flight battery needs a balance charger for its cell count, so the charger is added as a part to run the build
(listed apart in `parts.md`). The firmware the build needs follows from its functions (`firmware.json`: navigation
needs position hold and return home, a gripper needs gripper support); the flight controller's listing must state
support for one such firmware. `fcconfig.py` then writes its settings from `benchwright/rules/fc_config.json`: an
ArduPilot parameter file or a Betaflight CLI script, plus `firmware/setup.md` with every setting, its value and why,
and the per-port settings to make for how the board is wired.

## The part picker

`benchwright/picker/`. A requirement set goes in: a role, search words, and a list of requirements (each a spec key,
an operator, a value, the reason and where the number came from). One specific in-stock listing comes out, with,
for every requirement, the value the listing states and the field it came from.

1. **Search** each source once. A result whose title already states a failing value is set aside unread.
2. **Read** each remaining listing's stated specs (`extract.py`) and check every requirement. A spec the listing does
   not state fails ("not stated"); nothing is guessed.
3. **Prove** missing specs from another listing of the same product (same maker and model words), naming that
   listing as the source.
4. **Extra checks** a block supplies (a calculator run on the listing's values, such as thrust at full throttle) add
   proof rows the same way.
5. **Choose**: passes every requirement, then in stock, then the lowest total for whole packs (plus shipping when the
   shop states it), then the most requirements proved, then shop name and URL.

`benchwright/rules/roles.json` adds to every requirement set what that role's listing must name and must not name,
so a search for a charger cannot return a charger adapter, or a search for propellers a motor sold with propellers.
When no listing passes, the line is "generic, unverified" and says which requirement failed where.

### Parts that fit each other

After every block is sized, `compat.py` checks each pair of bought parts that connect, by the rules in
`benchwright/rules/compat.json`: the battery's plug and the speed controller's power lead, the flight controller's
mount pattern and the speed controller's stack, a pack's cell count and what each board is rated for, the charger's
cell count, the receiver's and transmitter's protocol and band, a motor driver's current for its motor, a supply's
output inside a board's input range, and a sensor's bus on the controller. The lift runs the same check inside its
mass loop, so a part bought again to fit has its own mass in the all-up mass.

Two parts that do not fit are fixed in this order:

1. The part named first in the rule's `repick` is bought again: the same requirement set, the same block checks and
   the same shops, with one more requirement, the other part's stated value.
2. Then the other part, the same way.
3. For a plug, an adapter whose listing names both plugs ("EC5 female to XT60 male").

A value neither listing states is reported as "check before buying", never assumed. `parts.md` lists every pair
under "How the parts fit together", and each pair is a `SEL-FIT-...` check in the report.

Sources (`--shops`, default `shop,amazon`):

- **Shop's catalog** (`shopcat.py`): one anonymous search across the Shopify stores in Shop, the source Shopify
  publishes for shopping agents ([shop.com/SKILL.md](https://shop.com/SKILL.md)). Each result carries the seller,
  price, availability, product page and a checkout link the buyer opens.
- **Amazon** (`amazon.py`): public search and product pages read in a browser. When Amazon shows a robot check, the
  run pauses, opens the page in a visible window, and goes on when a person has cleared it. The person signs in and
  buys; Benchwright never buys.

Every read is cached (`cache.py`): the run's own `lookups.jsonl` records every search and page in order, and a replay
answers only from it, so a rerun gives the identical design offline. A shared cache keeps pages read in the last 24
hours. Every run looks its parts up live, with or without a model.

### Every block buys the same way

Each block's sizer works out what its part must do (a torque, a capacity, a resolution, a runtime) with engcalc, then
buys through `live.choose` (`design/general/live.py`):

1. the role's listing rules (`rules/roles.json`: a stepper motor, not a stepper driver; a board, not a bare chip);
2. the specs its own check reads, each stated by the listing or by another listing of the same product;
3. its check, run on a record built from what the listing states, with the margins in `rules/actuators.json`;
4. the cheapest listing that passes, or, ranked by the block's whole cost, a motor with the driver it needs.

A listing that states no value for something the check needs fails that check. When no listing passes, the bill
names the part as "generic, unverified" with what it must meet.

Listings that sell several variants are read for the one bought:

- a shop's variant page sells the option it names ("6s 8000mah 85c"): that option's values are the ones checked,
  and a spec the page lists once per size (each pack's weight) follows it by position;
- a listing that names several sizes with no option ("10mm / 12mm / 14mm"): the check runs on each size, passes on
  the first that passes, and the bill tells the buyer which option to choose; a spec listed per size follows the
  size a requirement chose, and with none chosen the mass budget takes the heaviest;
- a choice of sizes ("1mm-10mm steel balls") states no size at all: neither end is read as the size.

The bill names each part by its product name, without the compatibility tail shops add to titles.

### The parts list

`parts.md` is written for someone building their first project. Each part says what it does in one plain sentence
for its kind of part (`rules/roles.json`, `does`) and what it does in this build, who makes it, and why this one: the
number it was sized for and up to three specs in plain words with units (`plain.py`), each with why and where the
listing states it. The option to choose, shipping and the shop are their own lines: a part bought at another shop than Amazon says it saved more than $10 there or Amazon's delivery was over two weeks (`rules/shops.json`), and one bought at Amazon though a small store was cheaper says by how much. A part no listing proves says in plain
words what to look for. What the build needs to be used comes from `rules/needs.json`: parts bought live and listed
under "to run it" (the USB cable that fits the board's own socket, pin headers for a board sold without them), and
the tools for the bench (a printer for the printed parts, a soldering iron, a screwdriver).

### Stiffness near a vibration source

A printed part that carries a motor, fan or pump declares how it holds it (span, section, support). `vib.py` works
out its first natural frequency with engcalc (`dynamics_vibration.beam_point_mass_frequency`), with the carried mass
and the filament's as-printed modulus, and checks it against each frequency the source excites at its running speed
(`rules/vibration.json`: shaft speed, a stepper's full-step rate, a fan's blade-pass) with a 20 % separation margin.
A part too close fails the mechanical stage and names a stiffer filament that would clear it. A build that flies gets
the rule that its flight controller is soft-mounted. Standard sizes a listing names, such as a 608
bearing, a #8 wood screw or a BME280's I2C address, read from `rules/components.json`, the standard's own table; the
listing's own value wins when it states one. Fasteners, small hardware and stock material, whose sizes a standard
sets, come from `data/stock.json`; a fastener that file does not carry is bought live.

### Verification

Every design ends with the electrical rule check (`erc.py`, `rules/electrical.json`) and the verification stages for
every sub-assembly: requirements, sizing, parts, fit, electrical, mechanical, firmware and record. The results are
`verification.md`, `verification.json` and `design_review.md`; `benchwright verify` gates a repository's CI on them.
See [Design verification: CI for hardware](hardware-ci.md).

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

- **A function rule:** an entry in `implies` in `benchwright/rules/functions.json`.
- **A block:** a definition in `blocks.py`, a sizer in `select.py` (`SIZERS`), and, if it needs a shape, a generator
  in `housing.py`, or in `mechanisms.py` for a block whose servos or gear motor need printed parts to hold them and to
  ride on them. A block whose working parts must be printed is listed in `UNDRAWN` in `review.py`, so a design that
  draws nothing for it fails `REV-CAD-<BLOCK>` instead of passing with a placeholder plate.
- **A part role:** an entry in `benchwright/rules/roles.json` saying what the listing must and must not name.
- **A fit rule:** an entry in `benchwright/rules/compat.json`: two roles, the spec each listing states, how they
  relate (`share`, `le`, `ge`, `within`), which to buy again first, and whether an adapter may join them.
- **A spec a listing states:** a pattern in `SPECS` or `WORDS` in `benchwright/picker/extract.py`, so every
  listing that writes it is read the same way.
- **An electrical rule, an actuator margin or a standard size:** `rules/electrical.json`, `rules/actuators.json`,
  `rules/components.json`.
- **A stock item:** an entry in `data/stock.json` (fasteners, small hardware, stock material only), with the page its
  price and every value came from.
- **A formula:** an entry in `data/learned_formulas.json` with two sources or a worked example; `pytest
  tests/test_general.py` re-runs every entry's checks.

Each is walked through in [How to change things](tweaking.md).
