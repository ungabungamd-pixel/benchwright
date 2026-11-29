# Slingshot

Request: *a slingshot*

## What came out

- Cost: $21.22, the cheapest design found that does the job (no budget given)
- Requirements: 2 of 2 met
- Checks: 10 of 11 pass
- Calculations: 42 engcalc calculations, 2 learned formulas

## Sub-assemblies

Breakdown checked against: https://en.wikipedia.org/wiki/Slingshot (online, 2026-11-28).

| Sub-assembly | Block | Why it is there | Source check |
|---|---|---|---|
| frame and fork | structure | archetype: slingshot | named in source |
| bands and pouch | elastic_launcher | archetype: slingshot; model agrees | named in source |
| ammunition | ammo | archetype: slingshot; model agrees | named in source |

## Parts and what each does

| Sub-assembly | Part | Chosen | Function | Why this one |
|---|---|---|---|---|
| bands and pouch | elastic bands | SimpleShot Premium latex tube 1745, 10 m | stretched at full draw, store the shot's energy | cut two 267 mm lengths |
| bands and pouch | pouch | SimpleShot Pit Microfiber Slingshot Pouch, 12-pack (Large, for 3/8 in ammo) | holds the shot and releases it | holds the shot |
| bands and pouch | safety glasses | Liberty Safety 1715C iNOX Fuse I Rimless safety glasses, clear lens (Full Source) |  | a band or a shot can come back at the face |
| ammunition | shot | 3/8" (9.5 mm) steel slingshot ammo, 75-count (Keep Shooting) | mass and size the bands are matched to | 75 per pack |

## Requirements traceability

Every stated requirement is a must-pass rule.

| ID | Requirement | Request words | Rule | Satisfied by | Measured | Result |
|---|---|---|---|---|---|---|
| FUNC-FRAME-AND-FORK | Function: frame and fork | the Y-shaped frame held in the hand; the fork tips carry the bands | printed parts that pass their strength and print checks | structure | printed slingshot frame (print flat, 100 % infill) | PASS |
| FUNC-BANDS-AND-POUCH | Function: bands and pouch | two elastic bands stretched at full draw store the energy; the pouch holds the shot | a part that does it, passing its checks | elastic_launcher | SimpleShot Premium latex tube 1745, 10 m, SimpleShot Pit Microfiber Slingshot Pouch, 12-pack (Large, for 3/8 in ammo) | PASS |

## Key numbers

- **bands and pouch**: force_per_band_n = 14.38, energy_per_band_j = 4.424, speed_mps = 40.21, band_l0_mm = 266.7, band_mass_g = 6.763, speed_low_mps = 36.46, speed_high_mps = 47.06, band_area_mm2 = 13.63, ammo_g = 3.5, shot_energy_j = 2.83
- **ammunition**: ammo_mm = 9.5, ammo_g = 3.5

## Printed parts

| Part | Material | Mass | Bounding box | Thinnest wall (measured) |
|---|---|---|---|---|
| printed slingshot frame (print flat, 100 % infill) | PLA | 96 g | 106.9 x 185.1 x 12 mm | 10.32 mm |

## Checks

| Check | Result | Detail |
|---|---|---|
| SEL-BANDS | pass | SimpleShot Premium latex tube 1745, 10 m: 40.2 m/s with 3.5 g shot, 2.8 J; draw force 29 N |
| SAFE-EYES | pass | the shot carries 2.8 J: shoot only at a backstop, with safety glasses on, never at people or animals |
| STRUCT-FORK ARM | pass | fork arm: 15 x 8 mm section, 4.9 MPa at 0.79 N*m against 13.0 MPa (39 MPa / 3) |
| STRUCT-HANDLE | pass | handle: 28 x 12 mm section, 4.7 MPa at 3.16 N*m against 13.0 MPa (39 MPa / 3) |
| REV-BED-FRAME | pass | printed slingshot frame (print flat, 100 % infill): 106.9 x 185.1 x 12 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-FRAME | pass | printed slingshot frame (print flat, 100 % infill): 1 solid, valid B-rep |
| REV-WALL-FRAME | pass | printed slingshot frame (print flat, 100 % infill): thinnest measured wall 10.32 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-INT | pass | no two placed parts overlap |
| REV-SLOT | pass | band slots 21 mm for 20 mm bands |
| REV-GAP | pass | fork gap 80 mm against 4 x the shot (38 mm) |
| REV-VISION | WARN | vision model scored the renders 2/10: The Y-shaped structure lacks a clear pivot point or axle, making it impossible to function as a slingshot frame.; The two arms are identical in length and shape, which is mechanically unsound for a slingshot that requires asymmetrical tension.; The central junction is too thick and bulky, likely causing interference with the rubber band and preventing smooth operation.; There are no mounting holes or attachment points visible for securing the frame to a handle or base.; The overall proportions are unbalanced; the arms are too long relative to the central hub, suggesting poor structural integrity. |

## Learned formulas used

Formulas engcalc's hand-checked tables do not have, from the learned table (benchwright/design/data/learned_formulas.json). Each passed a units check and a second-source or worked-example check before use.

- **Strain energy stored in a rubber strip in uniaxial tension (incompressible neo-Hookean)** (`G / 2 * (lam**2 + 2/lam - 3) * V0` -> U in J): https://maths.universityofgalway.ie/~destrade/Publis/destrade_110.pdf; https://en.wikipedia.org/wiki/Neo-Hookean_solid. Check: pass: the second source's form agrees within 0 % at three points across the valid range
- **Force in a rubber strip in uniaxial tension (incompressible neo-Hookean)** (`G * A0 * (lam - lam**-2)` -> F in N): https://en.wikipedia.org/wiki/Neo-Hookean_solid; https://maths.universityofgalway.ie/~destrade/Publis/destrade_110.pdf. Check: pass: the second source's form agrees within 1.84e-14 % at three points across the valid range

## Assumptions

Values the request and the catalog did not give, with the reason for each.

| Value | Used | Why |
|---|---|---|
| ammo_mm | 10.0 mm | the planner model's estimate for this project (standard small ball size) (planner (estimate)) |
| draw_length_m | 0.8 m | the planner model's estimate for this project (standard adult draw length) (planner (estimate)) |
| stretch_at_full_draw | 3.0 1 | the planner model's estimate for this project (moderate stretch ratio suitable for full draw energy storage) (planner (estimate)) |
| band_return_efficiency | 0.8 1 | share of the stored energy a latex band gives back on release (hysteresis loss); taken as 80 % |
| latex_shear_modulus_mpa | 0.365 MPa | small-strain shear modulus of natural rubber: the neo-Hookean fit to Treloar's data (Destrade et al. 2017, Table 1, 3.7235 kgf/cm2); published values run 0.3 MPa (Engineering ToolBox) to about 0.5 MPa (a latex-sheet datasheet), and the report shows the shot speed at both ends |
| band_effective_mass | 1/3 of the band mass | a stretched band moving with the pouch carries a third of its own mass at the pouch's speed (the effective mass of a uniform spring, Rayleigh; https://en.wikipedia.org/wiki/Effective_mass_(spring%E2%80%93mass_system)) |
| cut_band_width_mm | 20.0 mm | width to cut flat bands from a latex sheet |
| latex_density | 930 kg/m^3 | natural rubber latex (gum rubber) |
| pouch_mass_g | 3.0 g | the planner model's estimate for this project (typical mass for a standard rubber band pouch) (planner (estimate)) |
| fork_sf | 3.0 1 | the planner model's estimate for this project (moderate safety margin for recreational use) (planner (estimate)) |
| fork_arm_mm | 55.0 mm | fork arm length from the crotch to the band slot |
| fork_gap_mm | 80.0 mm | inside width between the fork tips: clears the pouch and the shot with room for an off-centre release |
| handle_len_mm | 100.0 mm | grip length for a full hand (adult hand breadth is about 80 to 95 mm) |
| handle_width_mm | 28.0 mm | grip width (front to back of the handle) |

## Vision review

Score 2/10. The Y-shaped structure lacks a clear pivot point or axle, making it impossible to function as a slingshot frame.; The two arms are identical in length and shape, which is mechanically unsound for a slingshot that requires asymmetrical tension.; The central junction is too thick and bulky, likely causing interference with the rubber band and preventing smooth operation.; There are no mounting holes or attachment points visible for securing the frame to a handle or base.; The overall proportions are unbalanced; the arms are too long relative to the central hub, suggesting poor structural integrity.

## How you check it

Every part lists the page its price and size came from, every calculated value names its engcalc calculator (07_calculations/calculations.md) and every requirement above shows what satisfies it. Confirm each part against its own listing before you order.
