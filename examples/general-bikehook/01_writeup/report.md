# Wall-mounted bike hook

Request: *a wall-mounted bike hook that holds a 15 kg bike*

## What came out

- Cost: $4.44, the cheapest design found that does the job (no budget given)
- Requirements: 3 of 3 met
- Checks: 6 of 7 pass
- Calculations: 54 engcalc calculations, 1 learned formulas

## Sub-assemblies

Breakdown checked against: https://en.wikipedia.org/wiki/Bicycle_tools (cache, 2026-12-01).

| Sub-assembly | Block | Why it is there | Source check |
|---|---|---|---|
| frame or structure | structure | rules: request words; shape: a load hung on a wall needs a bracket and fixings into the wall; model agrees | named in source |
| wall fixings | fixings | rules: a load hung on a wall needs a bracket and fixings into the wall; model agrees | named in source |

## Parts and what each does

| Sub-assembly | Part | Chosen | Function | Why this one |
|---|---|---|---|---|
| wall fixings | wood screws | #8 x 1-1/2" Flat Head Phillips Wood Screw Zinc (US Bolt Kits (Shop)) | withdrawal strength in the stud above the pull-out force | two into the stud, through 5 mm of plate and 12.5 mm of drywall; #8 x 1-1/2 in |

## Requirements traceability

Every stated requirement is a must-pass rule.

| ID | Requirement | Request words | Rule | Satisfied by | Measured | Result |
|---|---|---|---|---|---|---|
| REQ-LOAD | Load it carries or holds | holds a 15 kg bike | >= 15 kg | printed structure sized by beam bending; screws by withdrawal | 15.0 kg | PASS |
| REQ-WALL | Feature: wall | wall | present | wall tabs or the wall bracket | yes | PASS |
| FUNC-FRAME-OR-STRUCTURE | Function: frame or structure | carries the loads and holds the other parts where they work | printed parts that pass their strength and print checks | structure | printed wall hook (print on its side) | PASS |

## Key numbers

- **wall fixings**: withdrawal_per_screw_n = 237.5, pullout_n = 227.2, screw_penetration_in = 0.65, screw_grip_mm = 5

## Printed parts

| Part | Material | Mass | Bounding box | Thinnest wall (measured) |
|---|---|---|---|---|
| printed wall hook (print on its side) | PETG | 176 g | 40 x 96 x 190 mm | 5.01 mm |

## Checks

| Check | Result | Detail |
|---|---|---|
| STRUCT-HOOK ARM | pass | hook arm: 40 x 18 mm section, 9.5 MPa at 20.59 N*m against 9.6 MPa (48 MPa / 5) |
| SEL-FIXINGS | pass | #8 x 1-1/2" Flat Head Phillips Wood Screw Zinc (US Bolt Kits (Shop)): 0.65 in of thread in the stud, so the top screw holds 237 N in withdrawal against the 227 N it takes |
| REV-BED-BRACKET | pass | printed wall hook (print on its side): 40 x 96 x 190 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-BRACKET | pass | printed wall hook (print on its side): 1 solid, valid B-rep |
| REV-WALL-BRACKET | pass | printed wall hook (print on its side): thinnest measured wall 5.01 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-INT | pass | no two placed parts overlap |
| REV-VISION | WARN | vision model scored the renders 2/10: The vertical support beam is extremely thin relative to the load it must bear (15 kg bike), making it highly prone to bending or snapping under stress.; The horizontal mounting arm has no visible support structure or reinforcement, creating a large unsupported span that will likely sag or break.; The junction where the arm meets the vertical beam appears to be a simple fillet without any mechanical locking or bracing, which is insufficient for a heavy lo; The overall proportions are unbalanced; the arm is too long and narrow compared to the thickness of the vertical post, violating basic engineering principles fo; There are no mounting holes or attachment points visible on the vertical post, making it unclear how this single piece will be securely fixed to the wall. |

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
| bracket_sf | 2.5 1 | safety factor on the printed hook |
| stud_specific_gravity | 0.42 1 | spruce-pine-fir stud, the lowest common framing species (NDS Table 12.3.3A) |
| drywall_mm | 12.5 mm | 1/2 in drywall between the bracket and the stud |

## Vision review

Score 2/10. The vertical support beam is extremely thin relative to the load it must bear (15 kg bike), making it highly prone to bending or snapping under stress.; The horizontal mounting arm has no visible support structure or reinforcement, creating a large unsupported span that will likely sag or break.; The junction where the arm meets the vertical beam appears to be a simple fillet without any mechanical locking or bracing, which is insufficient for a heavy lo; The overall proportions are unbalanced; the arm is too long and narrow compared to the thickness of the vertical post, violating basic engineering principles fo; There are no mounting holes or attachment points visible on the vertical post, making it unclear how this single piece will be securely fixed to the wall.

## How you check it

Every part lists the page its price and size came from, every calculated value names its engcalc calculator (07_calculations/calculations.md) and every requirement above shows what satisfies it. Confirm each part against its own listing before you order.
