# Design review: a slingshot

**Status: verified.** 2 of 2 requirements met; cost to build $15.85.

## Sign-off

| Stage | Result | Reviewer checks |
|---|---|---|
| requirements | pass | each stated requirement against its measured value |
| sizing | pass | the load cases and margins each actuator and sensor was sized for |
| parts | pass | each part's listing states what it was bought for |
| fit | - | plugs, mount patterns, voltages and protocols between parts |
| electrical | - | rails, currents, logic levels, switching stages, I2C addresses, protection |
| mechanical | warn | printed parts: bed size, solids, walls, clearances, holes |
| firmware | - | the sketch matches the pin plan and compiles |
| record | pass | the run can be replayed to the same design |

## Sub-assemblies

### elastic launcher (elastic launcher)

stores energy in stretched elastic and gives it to a projectile

Sized for: force per band n 24.6839; energy per band j 8.3607; speed mps 60.4561; band l0 mm 150; band mass g 3.804; speed low mps 54.8093; speed high mps 70.7585; band area mm2 13.6345; ammo g 3.552; shot energy j 6.49117.

| Part | Bought | Proof |
|---|---|---|
| elastic bands | 1745 High Performance Latex Slingshot Looped Tube Band with Bowstring  | tube 4.5/1.7 mm: 60.5 m/s |
| pouch | Slingshots Pouches, Ultra Fiber Leather Slingshots Ball Pouch (Amazon) | has pouch |
| safety glasses | Anti-Scratch Safety Glasses, ANSI Z87.1 — Clear or Yellow (CARGO CONTR | has z87 |

Stages: sizing pass, parts pass.

### ammunition (ammo)

the projectile

Sized for: ammo mm 9.525; ammo g 3.552.

| Part | Bought | Proof |
|---|---|---|
| shot | 1mm-10mm Carbon Steel Ball Bearings Catapult/Slingshot Ammo Smooth Sol | diameter mm 3.175, 4.762, 5.556, 6.35, 7.144, 7.938, 8.731, 9.525; 9.525 mm against 9.5 mm; diameter_mm: choose the 9.525 option (listed: 3.175, 4.762, 5.556, 6 |

Stages: parts pass.

### frame or structure (structure)

carries the loads and holds the other parts where they work

Stages: no check applies to it on its own (its printed parts are checked with the design's mechanical stage).

## Values taken without a source in the request or a listing

Each one is a reviewer's question: confirm it or give the real value and design again.

- ammo mm = 9.5 mm: no shot size in the request; 3/8 in (9.5 mm) steel, the most common slingshot shot, is assumed
- steel density = 7850 kg/m^3: carbon steel
- draw length m = 0.75 m: fork to pouch at full draw for an adult holding the frame at arm's length and drawing to the cheek
- stretch at full draw = 5.0 1: each band stretched to 5 times its relaxed length at full draw; natural latex breaks above about 7 to 8 (see the band source), so 5 keeps a margin
- band return efficiency = 0.8 1: share of the stored energy a latex band gives back on release (hysteresis loss); taken as 80 %
- latex shear modulus mpa = 0.365 MPa: small-strain shear modulus of natural rubber: the neo-Hookean fit to Treloar's data (Destrade et al. 2017, Table 1, 3.7235 kgf/cm2); published values run 0.3 MPa (Engineering ToolBox) to about 0.5 MPa (a latex-sheet datasheet), and the report shows the shot speed at both ends
- band effective mass = 1/3 of the band mass: a stretched band moving with the pouch carries a third of its own mass at the pouch's speed (the effective mass of a uniform spring, Rayleigh; https://en.wikipedia.org/wiki/Effective_mass_(spring%E2%80%93mass_system))
- latex density = 930 kg/m^3: natural rubber latex (gum rubber)
- pouch mass g = 2.5 g: a small leather or microfibre pouch
- fork sf = 3.0 1: safety factor on the frame: a fork that breaks at full draw throws the bands at the face
- fork arm mm = 55.0 mm: fork arm length from the crotch to the band slot
- fork gap mm = 80.0 mm: inside width between the fork tips: clears the pouch and the shot with room for an off-centre release
- handle len mm = 100.0 mm: grip length for a full hand (adult hand breadth is about 80 to 95 mm)
- handle width mm = 28.0 mm: grip width (front to back of the handle)

## Open items

- [ ] REV-VISION: vision model scored the renders 1/10: The Y-shaped geometry is structurally unsound for a slingshot frame; it lacks the necessary tension points and will likely snap under load.; The central junction is overly thick and bulky, creating a weak stress concentration point that will fail first.; The arm ends are too short and blunt, providing no secure attachment points for rubber bands or string.; The design is completely asymmetric, meaning it cannot be used as a functional tool.; There are no mounting holes or attachment features visible on the arms, making assembly impossible.
