# Wall-mounted bike hook

Request: *a wall-mounted bike hook that holds a 15 kg bike*

## What came out

- Cost: $16.01, the cheapest design found that does the job (no budget given)
- Requirements: 3 of 3 met
- Checks: 6 of 7 pass
- Calculations: 47 engcalc calculations, 1 learned formulas

## Sub-assemblies

Breakdown checked against: https://en.wikipedia.org/wiki/Bracket_(architecture), https://en.wikipedia.org/wiki/Bicycle_parking_rack (online, 2026-11-29).

| Sub-assembly | Block | Why it is there | Source check |
|---|---|---|---|
| bracket | structure | archetype: wall bracket; model agrees | named in source |
| wall fixings | fixings | archetype: wall bracket; model agrees | named in source |

## Parts and what each does

| Sub-assembly | Part | Chosen | Function | Why this one |
|---|---|---|---|---|
| wall fixings | wood screws | Centerline #8 x 1" flat head Square-X self-countersinking wood screws, 100-pack (Rockler #69590) | withdrawal strength in the stud above the pull-out force | two into the stud |

## Requirements traceability

Every stated requirement is a must-pass rule.

| ID | Requirement | Request words | Rule | Satisfied by | Measured | Result |
|---|---|---|---|---|---|---|
| REQ-LOAD | Load it carries or holds | holds a 15 kg bike | >= 15 kg | printed structure sized by beam bending; screws by withdrawal | 15.0 kg | PASS |
| REQ-WALL | Feature: wall | wall | present | wall tabs or the wall bracket | yes | PASS |
| FUNC-BRACKET | Function: bracket | a cantilever arm off a wall plate that carries the load | printed parts that pass their strength and print checks | structure | printed wall hook (print on its side) | PASS |

## Key numbers

- **wall fixings**: withdrawal_per_screw_n = 367.1, pullout_n = 230.6

## Printed parts

| Part | Material | Mass | Bounding box | Thinnest wall (measured) |
|---|---|---|---|---|
| printed wall hook (print on its side) | PETG | 168 g | 40 x 94.5 x 187 mm | 5.01 mm |

## Checks

| Check | Result | Detail |
|---|---|---|
| STRUCT-HOOK ARM | pass | hook arm: 40 x 16.5 mm section, 11.3 MPa at 20.59 N*m against 12.0 MPa (48 MPa / 4) |
| SEL-FIXINGS | pass | Centerline #8 x 1" flat head Square-X self-countersinking wood screws, 100-pack (Rockler #69590): the top screw holds 367 N in withdrawal against the 231 N it takes |
| REV-BED-BRACKET | pass | printed wall hook (print on its side): 40 x 94.5 x 187 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-BRACKET | pass | printed wall hook (print on its side): 1 solid, valid B-rep |
| REV-WALL-BRACKET | pass | printed wall hook (print on its side): thinnest measured wall 5.01 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-INT | pass | no two placed parts overlap |
| REV-VISION | WARN | vision model scored the renders 2/10: The vertical support beam is extremely thin (likely 10-15mm), which will flex and fail under the 15kg load.; The horizontal mounting plate is too small and lacks sufficient depth to securely grip a bike frame or handlebars.; The connection between the vertical and horizontal parts is a weak, unsupported fillet that will snap under stress.; The overall geometry is inefficient; a simple L-bracket or a single piece of extruded aluminum would be far stronger and easier to print.; There are no visible mounting holes or screw threads, making it impossible to attach to a wall without additional hardware. |

## Learned formulas used

Formulas engcalc's hand-checked tables do not have, from the learned table (benchwright/design/data/learned_formulas.json). Each passed a units check and a second-source or worked-example check before use.

- **Reference withdrawal design value of a wood screw in side grain, per inch of thread penetration (NDS 2018)** (`[2850 lbf/in] * Gs**2 * (D / [1 in])` -> W in lbf/in): https://awc.org/wp-content/uploads/2026/08/AWC_NDS2018-withCommentary_20240204_AWCWebsite_Chapter-12-Dowel-Type-Fasteners.pdf; https://www.engineeringtoolbox.com/wood-screws-allowable-withdrawal-load-d_1815.html. Check: pass: reproduces the worked example in NDS 2018 Table 12.2B (#8 wood screw, D = 0.164 in, G = 0.50: 117 lbs/in) (116.9 against 117 lbf/in, 0.13 %)

## Assumptions

Values the request and the catalog did not give, with the reason for each.

| Value | Used | Why |
|---|---|---|
| bracket_dynamic_factor | 2.0 1 | hanging a bike or bag drops it onto the hook: twice the static load |
| hook_reach_mm | 70.0 mm | the hook holds the load this far from the wall (a bike wheel's rim and tyre fit) |
| sustained_load_factor | 0.5 1 | a load left hanging for months creeps a printed plastic; the hook is sized to half the short-term strength |
| bracket_width_mm | 40.0 mm | bracket width |
| bracket_sf | 2.0 1 | the planner model's estimate for this project (standard for bike hooks) (planner (estimate)) |
| stud_specific_gravity | 0.42 1 | spruce-pine-fir stud, the lowest common framing species (NDS Table 12.3.3A) |
| screw_penetration_in | 1.0 in | thread length in the stud behind 12.5 mm of drywall |

## Vision review

Score 2/10. The vertical support beam is extremely thin (likely 10-15mm), which will flex and fail under the 15kg load.; The horizontal mounting plate is too small and lacks sufficient depth to securely grip a bike frame or handlebars.; The connection between the vertical and horizontal parts is a weak, unsupported fillet that will snap under stress.; The overall geometry is inefficient; a simple L-bracket or a single piece of extruded aluminum would be far stronger and easier to print.; There are no visible mounting holes or screw threads, making it impossible to attach to a wall without additional hardware.

## How you check it

Every part lists the page its price and size came from, every calculated value names its engcalc calculator (07_calculations/calculations.md) and every requirement above shows what satisfies it. Confirm each part against its own listing before you order.
