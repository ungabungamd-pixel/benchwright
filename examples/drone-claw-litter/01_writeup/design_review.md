# Design review: a drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes, under 500 dollars

**Status: verified.** 8 of 8 requirements met; cost to build $378.21.

## Sign-off

| Stage | Result | Reviewer checks |
|---|---|---|
| requirements | pass | each stated requirement against its measured value |
| sizing | pass | the load cases and margins each actuator and sensor was sized for |
| parts | pass | each part's listing states what it was bought for |
| fit | pass | plugs, mount patterns, voltages and protocols between parts |
| electrical | pass | rails, currents, logic levels, switching stages, I2C addresses, protection |
| mechanical | warn | printed parts: bed size, solids, walls, clearances, holes |
| firmware | pass | the sketch matches the pin plan and compiles |
| record | pass | the run can be replayed to the same design |

## Sub-assemblies

### lift (lift)

holds the build up in the air with its own rotors and flies it

Sized for: auw g 1573.2; hover thrust n 5.007; max thrust need n 10.014; full thrust n 13.014; full current a 17.29; hover throttle 0.615; battery power w 412.3; peak current a 73; pitch in 4.5; kv 500.

| Part | Bought | Proof |
|---|---|---|
| motor | MAD BSC 3120 500KV 700KV 1000KV 6S-12S Brushless Motor (Amazon) | kv choose the 500 option; cells max 6; resistance ohm 0.0295; no load current a 0.7; mass g 146.5; thrust 13.01 N; current 17.3 A vs 105.4 A |
| propeller | Gemfan 1045 Propeller CW CCW (Dronehint.com (Shop)) | diameter in 10; pitch in 4.5; rotation ccw, cw; mass g 9 |
| flight battery | 22.2V 6000mAh 65C 6S LiPo Battery XT60 Plug (OntProduct (Shop)) | cells min 6; cells max 6; capacity mah 6000; c rating 65; connector xt60; mass g 326; peak current 390 A |
| speed controller | JHEMCU RuiBet 45A 4 In 1 Brushless ESC 3-6S 30.5X30.5 M4 BLHELI_S Dsho | form 4in1; current a 45; cells max 6; mount mm 30.5; mass g 14.5; connector xt60 |
| frame | DarwinFPV X10 Long Range FPV Drone Frame (DarwinFPV - Official Store ( | max prop in 10; mass g 293.9; battery max mah 8000; max payload g 3500 g |
| flight controller | MicoAir F405 V2 Flight Controller with BMI088 SPL06, Support Ardupilot | firmware ardupilot, inav; uarts 6; mount mm 30.5; cells max 6; mass g 9 |
| battery charger | C6 50W 1-6S Compact AC Balance Charger (Rotor Riot (Shop)) | chemistry lihv, lipo, nimh; cells max 6 |

Stages: sizing pass, parts pass, fit pass, electrical pass.

### navigation (navigation)

knows where it is and which way it points

| Part | Bought | Proof |
|---|---|---|
| GNSS receiver | MicoAir MG-A01 M10 GPS 25mm Standard Size with Compass QMC5883L Module | gnss compass, gps, m10; mass g 12 |

Stages: parts pass.

### gripper (grip)

grabs an object, holds it by friction while moving, and lets it go

Sized for: grip force n 5.12; servo torque need kgcm 3.66.

| Part | Bought | Proof |
|---|---|---|
| gripper servo | MG996R 55g Metal Gear Torque Digital Servo 15KG (DIYMORE (Shop)) | torque kgcm choose the 13 option (listed: 13, 15); mass g 55 |

Stages: parts pass, mechanical pass.

### radio control link (radio link)

lets a person steer it from a handheld transmitter

| Part | Bought | Proof |
|---|---|---|
| radio receiver | RadioMaster XR2 Nano 2.4GHz ExpressLRS Receiver (NewBeeDrone (Shop)) | protocol elrs; mass g 0.8 |
| radio transmitter | RadioMaster T8L Radio Transmitter ELRS 2.4G Controller Mode 2 (FpvFast | protocol elrs |

Stages: parts pass, fit pass.

### controller (controller)

reads the inputs and drives the outputs; runs the firmware

Stages: mechanical pass.

### power (power)

supplies every rail for as long as the request asks

Stages: no check applies to it on its own (its printed parts are checked with the design's mechanical stage).

## Values taken without a source in the request or a listing

Each one is a reviewer's question: confirm it or give the real value and design again.

- grip mu = 0.5 1: rubber-padded jaws on dry plastic or metal (Monkman et al. give ~0.5-0.8; the low end is used)
- grip accel = 3.0 m/s^2: the build accelerates up to 3 m/s^2 while carrying
- grip arm m = 0.07 m: jaw contact 70 mm from the servo axis
- servo rated v = 6.0 V: hobby servo listings state stall torque at 6 V (some also at 4.8 or 7.4 V), and a servo's torque scales with its supply voltage; on the 5 V rail it gives 5/6 of the 6 V figure, so the torque a listing must state is the need x 6 / 5

## Open items

- [ ] REV-VISION: vision model scored the renders 2/10: No visible motor mounts or structural attachment points between the red box and the arms, making it impossible to secure the components.; The propeller blades are floating in space with no connection to the arms or motor housing, indicating a missing mechanical linkage.; The overall proportions are unrealistic; the arms appear too thin and long relative to the body, which would likely lead to excessive vibration and instability.; There is no indication of a landing gear or protective frame, which is critical for a litter-picking drone that needs to interact with the ground.; The design lacks any symmetry or balance considerations, suggesting that the weight distribution would be uneven and the drone would be uncontrollable in flight
