# A small RC car toy, remote controlled or autonomous, made from commercially available parts, that dogs chase in fields; it has to be faster than a dog

**The design:** ARRMA Granite 4X4 V3 3S BLX 1/10 brushless monster truck, RTR (ARA4302V3T2), bought ready to run, with a printed TPU bumper cover and pin tethers. $468.71 for everything, 68.4 km/h on grass against the 53.1 km/h target.

## What was asked

- Request: "a small RC car toy, remote controlled or autonomous, made from commercially available parts, that dogs chase in fields; it has to be faster than a dog"
- Read as: a car, remote control, field (50 mm grass), faster than dogs: at least 53.1 km/h (faster than the fastest common breeds (border collie, German shepherd, boxer): 48.3 km/h, plus 10 %, on the terrain asked for; greyhounds (72 km/h), vizslas (64 km/h) and other sighthound-fast breeds are not covered unless the request names them)
- Budget: none given, so the rule is the cheapest design that meets every requirement
- remote control or autonomous were both allowed; remote control is used, because every ready-to-run car comes with its radio and autonomy adds a computer, GPS and obstacle sensing, which cost more and don't make it run faster

## Every vehicle checked

| Vehicle | Whole bill | Grass speed | Result |
|---|---|---|---|
| MJX Hyper Go 14209 1/14 4WD brushless truck, RTR | AUD 239.99 for the vehicle; no US price read | not shown | fails: REQ-SPEED, REQ-FIELD, PRICED |
| WLtoys 144010 1/14 4WD brushless buggy, RTR | $170.30 | 63.4 km/h | fails: REQ-FIELD, DOG-BATTERY |
| Traxxas Stampede 2WD Brushless 1/10 monster truck, RTR (136454-4) | $331.72 so far; missing a battery that fits, a charger | not shown | fails: REQ-SPEED, REQ-FIELD, PRICED |
| ARRMA Granite 4X4 V3 3S BLX 1/10 brushless monster truck, RTR (ARA4302V3T2) | $468.71 | 68.4 km/h | chosen |

Why the others don't do the job:

- **MJX Hyper Go 14209 1/14 4WD brushless truck, RTR**: Top speed on grass: 39 km/h even on pavement, against 53.1 km/h; from the maker's 43 km/h claim on 2S times 0.908 (hobbyco.com.au: 'speeds up to 43km/h on the included 2S 3000mah Lipo Battery'). Grass is slower still. Rides over field grass: tyres 75 mm (need 100 mm), clearance not published (need 40 mm) for 50 mm grass. Not fully priced, missing vehicle price in USD, the battery's mass, whether a charger is in the box (assumed yes).
- **WLtoys 144010 1/14 4WD brushless buggy, RTR**: Rides over field grass: tyres 72 mm (need 100 mm), clearance not published (need 40 mm) for 50 mm grass. Hard-case LiPo under the body: not shown (the pack's case is not stated); a chewed lithium cell can burn (a dog chewing a lithium-ion battery started a house fire in Chapel Hill, NC, on 14 Oct 2025, ctif.org).
- **Traxxas Stampede 2WD Brushless 1/10 monster truck, RTR (136454-4)**: Top speed on grass: not shown: no page read gave the running weight (no battery that fits is in the catalog). Rides over field grass: tyres not published (need 100 mm), clearance 90 mm (need 40 mm) for 50 mm grass. Not fully priced, missing a battery that fits, a charger.

The WLtoys 144010 1/14 4WD brushless buggy, RTR is cheaper and fast enough by the power balance. It loses only on Benchwright's own rules, not on a published number: a hard-case pack; tyres at least twice the grass height and clearance at least 0.8 times it. On short-mown grass with a hard-case pack swapped in, it could do the job for less; that swap wasn't priced or checked.

## Requirements

| Requirement | Wanted | This design | Met |
|---|---|---|---|
| Top speed on grass | 53.1 km/h | 68.4 km/h | yes |
| Rides over field grass | 40.0 mm | 47 mm | yes |
| Remote controlled | radio  | Spektrum SLT3 3-channel 2.4 GHz with SLR300 receiver  | yes |

## How the numbers were worked out

- **Speed:** the maker's 80 km/h claim on 3S times 0.908 (arrma-rc.com/4x4/blx/granite: '50+ MPH (80+ km/h) speed achievable in optimum driving conditions on 3S LiPo'; the 2018 version listed 45 mph on 3S, 29 mph on 2S (bigsquidrc.com review)). That pavement speed takes 323.3 W at the wheels (97 % of it air drag), from `power_motors.wheel_drive_sizing` and `fluids.drag_force`. The same power on grass (rolling resistance 0.1 against 0.015 on asphalt) gives 68.4 km/h, solved and then checked with the same two calculators (323.3 W). Air drag is most of the load at that speed, so the grass speed leans on the drag estimate: with half the drag coefficient it is 64.2 km/h.
- **Field:** tyres 130 mm against 100 mm needed, clearance 47 mm against 40.0 mm, for 50 mm grass.
- **Launch:** 0 to 53.1 km/h in 2.51 s over 18.5 m at grass grip (`dynamics_vibration.linear_motion_constant_acceleration`).
- **Turns:** tips at 2.07 g against 0.6 g of grass grip, so it slides before it rolls (`dynamics_vibration.tip_over_stability`).
- **Battery:** about 41.6 A at full speed, 5.8 min of full speed per pack.
- **A dog hit:** 597.5 J at 68.4 km/h, about 23.9 kN through the 25 mm bumper (`dynamics_vibration.impact_stopping_force`); 149.4 J at the 50% throttle limit (34.2 km/h).
- **Printed parts:** mass from `materials.filament_properties` and `manufacturing.fdm_part_mass_estimate` at 100 % infill.

33 engcalc calculations in all (dynamics_vibration.impact_stopping_force, dynamics_vibration.kinetic_energy, dynamics_vibration.linear_motion_constant_acceleration, dynamics_vibration.tip_over_stability, fluids.drag_force, manufacturing.fdm_part_mass_estimate, materials.filament_properties, power_motors.wheel_drive_sizing); `07_calculations/calculations.md` has each with its inputs and formula.

## Dog safety

- It is a toy fast enough to hurt a dog. Drive it away from dogs, never at them.
- At the 50% throttle limit it does 34.2 km/h on grass, slower than the 53.1 km/h target: it outruns most dogs, not a collie. Full throttle is needed to stay ahead of the fastest breeds.
- Hard-case pack, a TPU bumper cover with rounded edges, and body pins on tethers so none is left in the grass to be swallowed.
- Test the failsafe every day: transmitter off, wheels must stop.

## What couldn't be checked

- the gear ratio isn't published, so the speed comes from the maker's claim and a power balance, not from the motor's kV and the gearing
- the maker's claim is for 'optimum conditions'; it is taken down by 0.908, the one ratio of a measured speed to a claim that was found (WLtoys 144010)
- rolling resistance on grass (0.1) has no published source; drag coefficient, grass grip, centre of mass height and drive efficiency are estimates
- the battery's weight: 425 g is the shipping weight of the 30C version of this pack (hobbyetc.com), used as an upper bound
- stock: a shop page read showed sold out for ARRMA Granite 4X4 V3 3S BLX 1/10 brushless monster truck; Spektrum S155 G2 55 W AC smart charger (see 02_bom/carts.md)
- how the receiver's failsafe behaves isn't stated; the build book's test is the check
- the length and height labels on the spec table were lost when read; 476 mm is taken as the length and 207 mm as the height
- bumper sizes aren't published; the cover is sized from the track, and the build book has you check the fit

## Assumptions

| Name | Value | Why |
|---|---|---|
| claim_derate | 0.908 | the one car with both a maker's claim and a test speed: WLtoys 144010, 68.1 km/h measured against a 75 km/h claim on 2S; claims are for 'optimum conditions' |
| crr_pavement | 0.015 | car tyre on asphalt is 0.01 to 0.015 (engineeringtoolbox.com rolling resistance table); top of the band |
| crr_grass | 0.1 | no grass row was found; engineeringtoolbox.com gives 0.04 to 0.08 for medium-hard soil and 0.2 to 0.4 for loose sand, so mown grass is taken as 0.1, above the soil band |
| cd | 0.9 | a bluff open-wheeled body with a frontal area of width x height; not measured |
| air_density | 1.2 | air at about 20 C at sea level |
| mu_grass | 0.6 | rubber on dry grass, an estimate; it sets launch grip and whether the car slides before it tips |
| cg_height_frac | 0.4 | centre of mass at 40 % of the overall height, an estimate; no maker publishes it |
| drive_efficiency | 0.7 | battery to wheel (ESC, motor, gears), an estimate for current and run time |
| grass_mm | 50 | a mown park or field; Benchwright's own default, change it with the request (for example 'long grass') |
| bumper_crush_mm | 25 | the printed TPU bumper's crush depth |

## Rules and calculators added for ground vehicles

- The request reader for ground vehicles (`ground/spec.py`): kind, control, terrain, what it must outrun, a dog-speed table, and the speed target as the fastest common breed plus 10 %.
- The no-budget rule: with no budget, the cheapest design that meets every requirement.
- Field rules: tyres at least twice the grass height, clearance at least 0.8 times it.
- Dog rules: hard-case battery (an error if not shown), tethered pins, a soft bumper, a throttle limit for play, and the impact energy always reported.
- No new engcalc calculators were needed: the existing wheel-drive, drag, motion, tipping and impact calculators cover it.
