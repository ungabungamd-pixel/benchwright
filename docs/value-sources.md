# Where the values come from

This page lists the numbers Benchwright uses to design a project and says where each one comes from: bought-part
listings and prices, the stock and rules kept as data, engineering tables, CAD limits and the constants in
the code. Use it to decide how far to trust a result and to find the file to edit when you want something different.
Each section covers one place in the repository. A row gives the value, where it lives, what it controls, and its
source.

Legend: **Assumption** = a design choice or a typical figure. Every assumption a design uses is listed in its
report's assumptions table with its reason, and a value the request states replaces it.

Paths are relative to the repository root. `benchwright/design/` holds the design pipeline (`general/` is the one
design path), `benchwright/picker/` the part picker, `benchwright/rules/` the rules kept as data, `engcalc/` the
engineering calculator library and `cadforge/` the CAD rule harness.

---

## 1. Bought parts: live listings (`benchwright/picker/`)

Every bought part the part picker chooses is one specific listing, read from a shop on a stated date. For each
requirement the part had to meet, the design keeps:

| Kept | Where it comes from |
|---|---|
| The value | what the listing states, read by `extract.py` from its title or one of its fields. A spec the listing does not state fails the requirement; nothing is estimated |
| The field | where on the listing the value was read: `title`, `Description`, `Technical Details: Item Weight` ... |
| Another listing | when a spec is missing, a listing of the same product (same maker and model words) may state it; that listing's URL is named as the source |
| A computed check | a calculator run on the listing's own values (for a motor: thrust and current at full throttle from its stated kv, resistance and idle current), named by its engcalc id |
| Price, stock, shipping | the listing's price, availability and shipping (when the shop states it) on the read date |

Sources, chosen with `--shops` or `BENCHWRIGHT_SHOPS`:

| Source | File | What is read |
|---|---|---|
| Shop's catalog | `picker/shopcat.py` | one anonymous search across the Shopify stores in Shop ([shop.com/SKILL.md](https://shop.com/SKILL.md)): seller, price, availability, product page and checkout link |
| Amazon | `picker/amazon.py` | public search and product pages in a browser: title, price, availability, byline, bullet points and the technical detail tables |

What each role's listing must name, and must not name, is in `benchwright/rules/roles.json` (section 3).

Every search and page a run reads is written, in order, to its `lookups.jsonl`, and a replay answers only from that
file, so a replayed design has exactly the values and prices the original run read. `parts.md` shows, for every
picked part, the shop, the link, the price, the read date and the specs that matter with why and where each is
stated.

---

## 2. Stock and rules for parts: `benchwright/design/data/` and `benchwright/rules/`

There is no parts catalog: every bought part is read from a live listing (section 1). What is kept as data is what a
standard sets, and the rules each part is held to.

| File | What it holds | Where each value came from |
|---|---|---|
| `data/stock.json` | fasteners, small hardware and stock material (19 items) | each entry's `price_source` page and the standard its size follows |
| `rules/components.json` | ball bearing series and static ratings, wood screw diameters, clearance holes, wire ampacity, connector ratings, GT2 pitch, chip I2C addresses, LED current | the standard or maker table named in each section's `_source` (ISO 15, ASME B18.6.1, ISO 273, makers' datasheets) |
| `rules/actuators.json` | how each actuator kind is sized and its margins | the reason given with each margin |
| `rules/electrical.json` | the electrical rule check's limits | the source given with each rule |
| `data/materials.json` | filaments: each names its engcalc `filament_properties` row and a price per kg | engcalc row (section 5); PLA and PETG prices are replaced by the stock filament's listed price |
| `data/learned_formulas.json` | formulas engcalc lacks | two sources or a printed worked example each, re-checked on every use (`general/learned.py`) |
| `data/source_cache/` | which sources name each sub-assembly of a project | Wikipedia, with the date it was read; only the verdicts and URLs are kept. A run also writes the verdicts it used to its `sources.json`, and a replay reads those instead |

The board pinouts in `general/electrical.py` name the maker page each comes from. Fastener sizes (screw clearances,
tap drills, heat-set insert holes) come from cadforge's fastener table (section 6).

---

## 3. Rules kept as data: `benchwright/rules/`

| File | What it holds | Source of each entry |
|---|---|---|
| `functions.json` | what each function implies: blocks to add, the shape a structure takes, settings a block needs; and words that describe a structure by its form | each rule's `why`, shown in the report (for example WMO No. 8 for the radiation shield and the weather quantities) |
| `roles.json` | per bought-part role, the product words its listing must name and must not name | the role's meaning: a charger is a charger, not an adapter |
| `compat.json` | which bought parts must fit each other: plugs, mount patterns, voltages, radio protocol and band, currents, buses | each rule's `what`, shown in `parts.md` and the report |
| `lift.json` | every value the lift block uses that is not a calculator result | per value, below |
| `firmware.json` | what each flight-controller firmware can do (ArduPilot, PX4, INAV, Betaflight), and which to prefer | each firmware's own documentation pages, listed per firmware |
| `fc_config.json` | each firmware's settings, keyed by what the build has | each setting cites the firmware's documentation page; values in `{braces}` come from the design |

### `lift.json`

| Value | Used for | Source |
|---|---|---|
| rotors 4 | rotor count | Leishman, Principles of Helicopter Aerodynamics 2e, Ch. 1: four fixed-pitch rotors are the fewest that control roll, pitch and yaw without a tilting rotor |
| tw_min 2.0 | thrust at full throttle against weight | engcalc `power_motors.multirotor_thrust_to_weight` target default: a common design guideline for camera and utility multirotors |
| prop_sizes_in 5, 7, 10, 13 | propeller classes designed | the standard multirotor classes; every check uses the bought propeller's own size |
| cells 4, 6 | pack voltages designed | the two common LiPo pack voltages for multirotors; the cheaper passing one is kept |
| cell_nominal_v 3.7 V | pack voltage | engcalc table `power_motors.battery_chemistries`, `li_ion_lco` (Linden's Handbook of Batteries 4e, Ch. 26) |
| usable_fraction 0.8 | usable share of the pack | Assumption: land with 20 % left, the usual LiPo practice |
| plan_pitch_ratio 0.45 | where the propeller search aims | planning only; every check uses the bought propeller's stated pitch |
| pitch_ratio_range 0.3 to 0.75 | propeller pitch accepted | inside the measured UIUC range (0.3 to 1.25) and the range multirotor propellers are sold in |
| tip_gap_fraction 0.1 | gap between neighbouring propeller tips | Assumption |
| esc_efficiency 0.95 | speed controller efficiency at hover | Assumption; the motor's own losses come from its listed resistance and idle current |
| avionics_w 5.0 W | flight controller, GNSS and radio receiver | Assumption: about 1 A at 5 V |
| mass_tolerance 0.02 | when the mass loop stops | the all-up mass changes by less than 2 % |
| hardware_g 40 g | screws, standoffs, wires, straps and connectors not listed as parts | Assumption |
| frame_capacity | the frame must state a maximum take-off weight, weight class, payload or largest battery, and every stated limit must hold | the frame maker's own listing; with no stated limit nothing shows the frame can carry the build |

The flight controller settings in `fc_config.json` take their values from the design: the picked battery's stated
capacity, the reserve from `usable_fraction`, the cell count, and the rotor count. Battery failsafe voltages (3.5 V
and 3.3 V per cell) and failsafe actions are the levels ArduPilot's battery failsafe page gives; the Betaflight
warning and minimum cell voltages are 3.50 V and 3.30 V. Ports depend on how the board is wired, so they are written
as per-part instructions in `setup.md`.

---

## 4. Tool arguments and defaults: `benchwright/design/general/params.py`

Every argument a block's tool takes has a unit, bounds and a default. A value reaches the tool only when the request
states it (with a unit of the same kind); otherwise the default stands, and the report lists it as an assumption with
its reason. A planner model's own estimates are not used.

Other defaults a sizer needs are declared where they are used, through `ctx.assume(key, value, unit, why)` in
`general/select.py`, and listed in the report the same way. Examples:

| Value | Where | Used for | Source |
|---|---|---|---|
| battery_margin 1.25 | `size_power` | battery capacity margin | Assumption: cold, ageing and the cutoff voltage |
| wall supply at peak draw x 1.25 | `size_power` | supply current | Assumption |
| grip_mu 0.5 | `size_grip` | jaw friction | Monkman et al., Robot Grippers (2007): about 0.5 to 0.8 for rubber-padded jaws; the low end is used |
| grip_accel 3.0 m/s^2 | `size_grip` | acceleration while carrying | Assumption |
| grip_arm_m 0.07 m | `size_grip` | jaw contact distance from the servo axis | Assumption |
| hold_temp_c 60 degC, room_temp_c 20 degC | `size_heater` | heater sizing when the request gives no temperature | Assumption: drinking-warm coffee, indoor air |
| heater power x 1.5 | `size_heater` | warm-up margin | Assumption |
| bracket_dynamic_factor 2.0 | structure sizing | a load dropped onto a hook | Assumption |
| hook_reach_mm 70 | structure sizing | distance of the load from the wall | Assumption: a bike wheel's rim and tyre fit |

---

## 5. engcalc: engineering tables and calculators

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

862 calculators (721 high, 125 medium, 16 low). 125 tables, not counting `_template`; every row carries its own source and confidence.

| Domain | Tables | Rows |
|---|---|---|
| acoustics | 8 | 123 |
| dynamics_vibration | 6 | 91 |
| electrical_circuits | 10 | 355 |
| eng_economics | 5 | 384 |
| fatigue_fracture | 11 | 89 |
| fluids | 6 | 392 |
| machine_elements | 26 | 446 |
| manufacturing | 6 | 76 |
| materials | 6 | 102 |
| mechanics_solids | 7 | 54 |
| optics_cameras | 6 | 130 |
| pcb_signal | 5 | 289 |
| power_motors | 7 | 218 |
| thermal | 9 | 184 |
| units_constants_math | 7 | 960 |

### Calculators the lift and grip blocks call

| Calculator | Confidence | Cited source(s) |
|---|---|---|
| power_motors.propeller_static_coefficients | medium | Brandt, Deters, Ananda, Dantsker and Selig, UIUC Propeller Data; McCormick, Aerodynamics, Aeronautics, and Flight Mechanics, 2nd ed. |
| power_motors.motor_propeller_operating_point | high | Drela, First-Order DC Electric Motor Model; Drela, QPROP Formulation (2006); McCormick; Leishman, Principles of Helicopter Aerodynamics, 2nd ed. |
| power_motors.multirotor_thrust_to_weight | high | Halliday, Resnick and Walker, Fundamentals of Physics, 10th ed. |
| power_motors.battery_runtime_power | high | Linden's Handbook of Batteries, 4th ed. (2011); Erickson and Maksimovic, Fundamentals of Power Electronics, 2nd ed. |
| power_motors.battery_c_rate | high | IEC 61434:1996; Linden |
| power_motors.rotor_tip_clearance | high | CRC Standard Mathematical Tables and Formulas, 33rd ed. |
| machine_elements.friction_grip_force | high | Monkman, Hesse, Steinmann and Schunk, Robot Grippers (2007) |

engcalc also has `power_motors.rotor_excitation_frequencies` (Leishman; Rao, Mechanical Vibrations, 6th ed.), the
1/rev and blade-pass frequencies a spinning rotor puts into its mount, for use through `calc_run`.

The other blocks' calculators are listed per block in [The design path](general-path.md#blocks), and every
calculator a design uses, with its formula and sources, in [Calculators](calculators.md).

### Tables the design reads

**Measured propeller data**, `power_motors/tables/uiuc_static_props.json`: 185 rows of static thrust and power
coefficients of small two-blade propellers (UIUC Propeller Data), read by `propeller_static_coefficients`.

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

To see the full per-table list with sources, run engcalc's own table listing from the repository, or open each JSON file. Every file names its sources at the top.

---

## 6. cadforge: tables, rules and profiles

The design path reads cadforge's fastener table (`cadforge/tables/fasteners.yaml`) for screw clearances, tap drills
and heat-set insert holes, and uses its FDM slip-fit range (0.10 to 0.20 mm per side) in the CAD and the fit checks.
cadforge gives each value one of these letters (`forge_interfaces/findings.py`):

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

## 7. Constants in the code

### CAD and review: `general/housing.py`, `general/review.py`

| Value | Where | Used for | Source |
|---|---|---|---|
| WALL 2.4 mm, FLOOR 2.4 mm | housing.py | enclosure walls and floor | 5 perimeters at 0.45 mm line width, rounded up |
| CLEAR 2.0 mm | housing.py | board to wall | Assumption |
| WIRE_HEADROOM 14.0 mm | housing.py | space above a pin header | Dupont jumpers stand about 14 mm above a header |
| STANDOFF_H 5.0 mm | housing.py | board standoffs | Assumption |
| BED 220 x 220 x 250 mm | housing.py | print bed fit | Assumption |
| slip 0.15 mm per side | housing.py | sliding fits | cadforge profile FDM slip fit (0.10 to 0.20 mm) |
| MIN_WALL 1.35 mm | review.py | thinnest printed wall | three 0.45 mm line widths |
| vision score under 5 | review.py | `REV-VISION` warning | Assumption; advice only |

### Part picker: `benchwright/picker/`

| Value | Where | Used for | Source |
|---|---|---|---|
| PROOF_SEARCHES 8 | pick.py | searches for other listings of the same product, per part per source | Assumption |
| PROOF_PAGES 2 | pick.py | product pages read per proof search at a paced source | Assumption |
| TTL_S 24 h | cache.py | how long a shared-cache page is reused | Assumption: one search per part per shop per day |
| PACE_S 1.0 s | shopcat.py | time between Shop catalog calls | Assumption |
| PACE_S 3.0 s (`BENCHWRIGHT_AMAZON_PACE`) | amazon.py | time between Amazon pages | Assumption |
| HUMAN_WAIT_S 600 s | amazon.py | how long a run waits for a person to clear a robot check | Assumption |

### Other

| Value | Where | Used for | Source |
|---|---|---|---|
| G = 9.80665 m/s^2 | lift.py, select.py, housing.py | standard gravity | Standard value (CGPM 1901) |
| REL_TOL 0.01 | general/learned.py | agreement between a learned formula's two sources | Assumption |
| temperature 0.2 | design/llm.py | model sampling | Assumption |
| max_tokens 4096 | design/llm.py | model reply length | Assumption |

---

## 8. Prices: where they come from and when

Prices move. Every price Benchwright shows names the page it came from and when.

- **Picked parts** (`parts.md`): the listing's price on the read date shown next to it, for whole packs, plus
  shipping when the shop states it. A replay uses the same recorded price.
- **Stock items** (fasteners, small hardware, material): the single-unit list price on the `price_source` page, read
  in November 2026.
- **Printed parts**: the deposited filament mass (engcalc `manufacturing.fdm_part_mass_estimate`) times the
  filament's price per kg in `materials.json`.
- **Cost to run**: items needed to use the build (a radio transmitter, a battery charger) are priced the same way
  and totalled apart from the cost to build.

Check the price and stock on the shop's own page before you order. Benchwright never signs in or buys.

---

## 9. Changing a value

| To change | Edit |
|---|---|
| What a function implies | `benchwright/rules/functions.json` |
| What a bought part's listing must and must not be | `benchwright/rules/roles.json` |
| Which bought parts must fit each other | `benchwright/rules/compat.json` |
| Lift assumptions (thrust-to-weight, propeller classes, pack voltages, usable capacity, avionics power) | `benchwright/rules/lift.json` |
| Firmware capabilities or flight controller settings | `benchwright/rules/firmware.json`, `benchwright/rules/fc_config.json` |
| Where parts are looked up | `--shops`, or `BENCHWRIGHT_SHOPS` |
| A tool argument's bounds or default | `benchwright/design/general/params.py` |
| How a listing's words are read into a spec | `benchwright/picker/extract.py` (`SPECS`, `WORDS`, `PRODUCT`) |
| An electrical rule, an actuator margin or a standard size | `benchwright/rules/electrical.json`, `actuators.json`, `components.json` |
| A stock fastener or material | `benchwright/design/data/stock.json`, with the page each value came from |
| A filament price | `benchwright/design/data/materials.json` |
| A material property, battery chemistry, propeller coefficient or other engineering table | The JSON under `engcalc/engcalc/domains/<domain>/tables/`; give each row a `source`, a `locator` and a confidence |
| A CAD rule, fastener size, fit or tolerance | `cadforge/rules/*.yaml` (with a key from `rules/_sources.yaml`) or `cadforge/tables/*.yaml` |
| Printer settings and clearances for cadforge | A calibrated `cadforge/profiles/printers/<printer>-<filament>.yaml`, made from `cadforge coupon`; leave `fdm_default.yaml` as the baseline |
| Enclosure walls, clearances and the bed size | the constants at the top of `benchwright/design/general/housing.py` |
| Review limits | the constants at the top of `benchwright/design/general/review.py` |

After changing a value, run the design again. The report states the assumptions it used, so check that the new
value appears there.
