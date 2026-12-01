# Slingshot

Request: *a slingshot*

## What came out

- Cost: $15.85, the cheapest design found that does the job (no budget given)
- Requirements: 2 of 2 met
- Checks: 10 of 11 pass
- Calculations: 79 engcalc calculations, 2 learned formulas

## Sub-assemblies

Breakdown checked against: https://en.wikipedia.org/wiki/Slingshot (cache, 2026-12-01).

| Sub-assembly | Block | Why it is there | Source check |
|---|---|---|---|
| elastic launcher | elastic_launcher | rules: request words; model agrees | named in source |
| ammunition | ammo | rules: a launcher throws a projectile; model agrees | named in source |
| frame or structure | structure | rules: an elastic launcher's two band ends need two posts with a gap the shot passes through: a fork | named in source |

## Parts and what each does

| Sub-assembly | Part | Chosen | Function | Why this one |
|---|---|---|---|---|
| elastic launcher | elastic bands | 1745 High Performance Latex Slingshot Looped Tube Band with Bowstring Natural (Armament Mfg. (Shop)) | stretched at full draw, store the shot's energy | cut two 150 mm lengths |
| elastic launcher | pouch | Slingshots Pouches, Ultra Fiber Leather Slingshots Ball Pouch (Amazon) | holds the shot and releases it | holds the 9.525 mm shot |
| elastic launcher | safety glasses | Anti-Scratch Safety Glasses, ANSI Z87.1 — Clear or Yellow (CARGO CONTROL CENTER (Shop)) |  | a band or a shot can come back at the face; shipping not stated by the shop: added at checkout |
| ammunition | shot | 1mm-10mm Carbon Steel Ball Bearings Catapult/Slingshot Ammo Smooth Solid Balls (HomeDIYer (Shop)) | mass and size the bands are matched to | 100.0 per pack |

## Requirements traceability

Every stated requirement is a must-pass rule.

| ID | Requirement | Request words | Rule | Satisfied by | Measured | Result |
|---|---|---|---|---|---|---|
| FUNC-ELASTIC-LAUNCHER | Function: elastic launcher | stores energy in stretched elastic and gives it to a projectile | a part that does it, passing its checks | elastic_launcher | 1745 High Performance Latex Slingshot Looped Tube Band with Bowstring Natural (Armament Mfg. (Shop)), Slingshots Pouches, Ultra Fiber Leather Slingshots Ball Pouch (Amazon) | PASS |
| FUNC-FRAME-OR-STRUCTURE | Function: frame or structure | carries the loads and holds the other parts where they work | printed parts that pass their strength and print checks | structure | printed slingshot frame (print flat, 100 % infill) | PASS |

## Key numbers

- **elastic launcher**: force_per_band_n = 24.68, energy_per_band_j = 8.361, speed_mps = 60.46, band_l0_mm = 150, band_mass_g = 3.804, speed_low_mps = 54.81, speed_high_mps = 70.76, band_area_mm2 = 13.63, ammo_g = 3.552, shot_energy_j = 6.491
- **ammunition**: ammo_mm = 9.525, ammo_g = 3.552

## Printed parts

| Part | Material | Mass | Bounding box | Thinnest wall (measured) |
|---|---|---|---|---|
| printed slingshot frame (print flat, 100 % infill) | PETG | 97 g | 106.9 x 185.1 x 12 mm | 10.93 mm |

## Checks

| Check | Result | Detail |
|---|---|---|
| SEL-BANDS | pass | 1745 High Performance Latex Slingshot Looped Tube Band with Bowstring Natural (Armament Mfg. (Shop)): 60.5 m/s with 3.552 g shot, 6.5 J; draw force 49 N |
| SAFE-EYES | pass | the shot carries 6.5 J: shoot only at a backstop, with safety glasses on, never at people or animals |
| STRUCT-FORK ARM | pass | fork arm: 15 x 8 mm section, 8.5 MPa at 1.36 N*m against 16.0 MPa (48 MPa / 3) |
| STRUCT-HANDLE | pass | handle: 28 x 12 mm section, 8.1 MPa at 5.43 N*m against 16.0 MPa (48 MPa / 3) |
| REV-BED-FRAME | pass | printed slingshot frame (print flat, 100 % infill): 106.9 x 185.1 x 12 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-FRAME | pass | printed slingshot frame (print flat, 100 % infill): 1 solid, valid B-rep |
| REV-WALL-FRAME | pass | printed slingshot frame (print flat, 100 % infill): thinnest measured wall 10.93 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-INT | pass | no two placed parts overlap |
| REV-SLOT | pass | band slots 21 mm for 20 mm bands |
| REV-GAP | pass | fork gap 80 mm against 4 x the shot (38 mm) |
| REV-VISION | WARN | vision model scored the renders 1/10: The Y-shaped geometry is structurally unsound for a slingshot frame; it lacks the necessary tension points and will likely snap under load.; The central junction is overly thick and bulky, creating a weak stress concentration point that will fail first.; The arm ends are too short and blunt, providing no secure attachment points for rubber bands or string.; The design is completely asymmetric, meaning it cannot be used as a functional tool.; There are no mounting holes or attachment features visible on the arms, making assembly impossible. |

## Learned formulas used

Formulas engcalc's hand-checked tables do not have, from the learned table (benchwright/design/data/learned_formulas.json). Each passed a units check and a second-source or worked-example check before use.

- **Strain energy stored in a rubber strip in uniaxial tension (incompressible neo-Hookean)** (`G / 2 * (lam**2 + 2/lam - 3) * V0` -> U in J): https://maths.universityofgalway.ie/~destrade/Publis/destrade_110.pdf; https://en.wikipedia.org/wiki/Neo-Hookean_solid. Check: pass: the second source's form agrees within 0 % at three points across the valid range
- **Force in a rubber strip in uniaxial tension (incompressible neo-Hookean)** (`G * A0 * (lam - lam**-2)` -> F in N): https://en.wikipedia.org/wiki/Neo-Hookean_solid; https://maths.universityofgalway.ie/~destrade/Publis/destrade_110.pdf. Check: pass: the second source's form agrees within 1.84e-14 % at three points across the valid range

## Assumptions

Values the request and the catalog did not give, with the reason for each.

| Value | Used | Why |
|---|---|---|
| ammo_mm | 9.5 mm | no shot size in the request; 3/8 in (9.5 mm) steel, the most common slingshot shot, is assumed |
| steel_density | 7850 kg/m^3 | carbon steel |
| draw_length_m | 0.75 m | fork to pouch at full draw for an adult holding the frame at arm's length and drawing to the cheek |
| stretch_at_full_draw | 5.0 1 | each band stretched to 5 times its relaxed length at full draw; natural latex breaks above about 7 to 8 (see the band source), so 5 keeps a margin |
| band_return_efficiency | 0.8 1 | share of the stored energy a latex band gives back on release (hysteresis loss); taken as 80 % |
| latex_shear_modulus_mpa | 0.365 MPa | small-strain shear modulus of natural rubber: the neo-Hookean fit to Treloar's data (Destrade et al. 2017, Table 1, 3.7235 kgf/cm2); published values run 0.3 MPa (Engineering ToolBox) to about 0.5 MPa (a latex-sheet datasheet), and the report shows the shot speed at both ends |
| band_effective_mass | 1/3 of the band mass | a stretched band moving with the pouch carries a third of its own mass at the pouch's speed (the effective mass of a uniform spring, Rayleigh; https://en.wikipedia.org/wiki/Effective_mass_(spring%E2%80%93mass_system)) |
| latex_density | 930 kg/m^3 | natural rubber latex (gum rubber) |
| pouch_mass_g | 2.5 g | a small leather or microfibre pouch |
| fork_sf | 3.0 1 | safety factor on the frame: a fork that breaks at full draw throws the bands at the face |
| fork_arm_mm | 55.0 mm | fork arm length from the crotch to the band slot |
| fork_gap_mm | 80.0 mm | inside width between the fork tips: clears the pouch and the shot with room for an off-centre release |
| handle_len_mm | 100.0 mm | grip length for a full hand (adult hand breadth is about 80 to 95 mm) |
| handle_width_mm | 28.0 mm | grip width (front to back of the handle) |

## Vision review

Score 1/10. The Y-shaped geometry is structurally unsound for a slingshot frame; it lacks the necessary tension points and will likely snap under load.; The central junction is overly thick and bulky, creating a weak stress concentration point that will fail first.; The arm ends are too short and blunt, providing no secure attachment points for rubber bands or string.; The design is completely asymmetric, meaning it cannot be used as a functional tool.; There are no mounting holes or attachment features visible on the arms, making assembly impossible.

## How you check it

Every part lists the page its price and size came from, every calculated value names its engcalc calculator (07_calculations/calculations.md) and every requirement above shows what satisfies it. Confirm each part against its own listing before you order.
