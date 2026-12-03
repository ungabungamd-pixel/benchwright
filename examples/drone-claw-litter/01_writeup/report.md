# Drone

Request: *a drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes, under 500 dollars*

## What came out

- Cost: $378.21 against $500.00 asked
- Requirements: 8 of 8 met
- Checks: 23 of 24 pass
- Calculations: 782 engcalc calculations

## Sub-assemblies

Breakdown checked against: https://en.wikipedia.org/wiki/Drone (cache, 2026-12-01).

| Sub-assembly | Block | Why it is there | Source check |
|---|---|---|---|
| lift | lift | rules: request words | not named in the sources read |
| navigation | navigation | rules: request words; model agrees | not named in the sources read |
| gripper | grip | rules: request words; model agrees | not named in the sources read |
| radio control link | radio_link | rules: anything that flies needs a manual control link (ArduPilot: an RC transmitter is required for safe flight) | not named in the sources read |
| controller | controller | rules: something reads the sensors and drives the motors | not named in the sources read |
| power | power | rules: the electronics need a supply; model agrees | not named in the sources read |

## Parts and what each does

| Sub-assembly | Part | Chosen | Function | Why this one |
|---|---|---|---|---|
| lift | motor | MAD BSC 3120 500KV 700KV 1000KV 6S-12S Brushless Motor (Amazon) |  | spins a propeller; four of them hold the build up and steer it |
| lift | propeller | Gemfan 1045 Propeller CW CCW (Dronehint.com (Shop)) |  | turns motor power into thrust; shipping not stated by the shop: added at checkout |
| lift | flight battery | 22.2V 6000mAh 65C 6S LiPo Battery XT60 Plug (OntProduct (Shop)) | energy for the flight time asked | stores the energy for the flight; shipping not stated by the shop: added at checkout |
| lift | speed controller | JHEMCU RuiBet 45A 4 In 1 Brushless ESC 3-6S 30.5X30.5 M4 BLHELI_S Dshot600 ESC (MiOT Store (Shop)) | switches the battery current to each motor | switches the battery current to each motor at the speed the flight controller asks; shipping not stated by the shop: added at checkout |
| lift | frame | DarwinFPV X10 Long Range FPV Drone Frame (DarwinFPV - Official Store (Shop)) | holds the motors at their spacing and carries everything | holds the motors at the right spacing and carries every other part; shipping not stated by the shop: added at checkout |
| lift | flight controller | MicoAir F405 V2 Flight Controller with BMI088 SPL06, Support Ardupilot INAV (RoboFusion (Shop)) | keeps it level and flies it | keeps the build level and flies it, reading the radio and sensors; shipping not stated by the shop: added at checkout |
| lift | battery charger | C6 50W 1-6S Compact AC Balance Charger (Rotor Riot (Shop)) |  | charges the 6S flight battery (needed to use it); shipping not stated by the shop: added at checkout |
| navigation | GNSS receiver | MicoAir MG-A01 M10 GPS 25mm Standard Size with Compass QMC5883L Module (Amazon) |  | tells the flight controller where it is and which way it points |
| gripper | gripper servo | MG996R 55g Metal Gear Torque Digital Servo 15KG (DIYMORE (Shop)) | closes the jaws with the force the object needs | opens and closes the claw; shipping not stated by the shop: added at checkout |
| radio control link | radio receiver | RadioMaster XR2 Nano 2.4GHz ExpressLRS Receiver (NewBeeDrone (Shop)) | receives the stick commands | receives the pilot's stick commands; shipping not stated by the shop: added at checkout |
| radio control link | radio transmitter | RadioMaster T8L Radio Transmitter ELRS 2.4G Controller Mode 2 (FpvFaster (Shop)) | the handheld controller (needed to operate it) | the handheld controller the pilot flies with (needed to operate the receiver); shipping not stated by the shop: added at checkout |

## Requirements traceability

Every stated requirement is a must-pass rule.

| ID | Requirement | Request words | Rule | Satisfied by | Measured | Result |
|---|---|---|---|---|---|---|
| REQ-BUDGET | Total cost | 500 dollars | <= 500 USD | the whole bill of materials | 378.21 USD | PASS |
| REQ-LOAD | Load it carries or holds | picks up litter up to 200 g | >= 0.2 kg | carried in the all-up mass (1573.2 g) at thrust-to-weight 2.599; held by a 5.12 N grip | 0.2 kg | PASS |
| REQ-RUNTIME | Battery runtime | for 15 minutes | >= 0.25 h | hover flight time from the flight battery's stated capacity, landing with the reserve (battery_runtime_power) | 0.2583 h | PASS |
| REQ-BATTERY | Feature: battery | battery | present | battery in the bill | yes | PASS |
| FUNC-LIFT | Function: lift | holds the build up in the air with its own rotors and flies it | a part that does it, passing its checks | lift | MAD BSC 3120 500KV 700KV 1000KV 6S-12S Brushless Motor (Amazon), Gemfan 1045 Propeller CW CCW (Dronehint.com (Shop)) | PASS |
| FUNC-NAVIGATION | Function: navigation | knows where it is and which way it points | a part that does it, passing its checks | navigation | MicoAir MG-A01 M10 GPS 25mm Standard Size with Compass QMC5883L Module (Amazon) | PASS |
| FUNC-GRIPPER | Function: gripper | grabs an object, holds it by friction while moving, and lets it go | a part that does it, passing its checks | grip | MG996R 55g Metal Gear Torque Digital Servo 15KG (DIYMORE (Shop)) | PASS |
| FUNC-RADIO-CONTROL-LINK | Function: radio control link | lets a person steer it from a handheld transmitter | a part that does it, passing its checks | radio_link | RadioMaster XR2 Nano 2.4GHz ExpressLRS Receiver (NewBeeDrone (Shop)), RadioMaster T8L Radio Transmitter ELRS 2.4G Controller Mode 2 (FpvFaster (Shop)) | PASS |

## Key numbers

- **lift**: auw_g = 1573, hover_thrust_n = 5.007, max_thrust_need_n = 10.01, full_thrust_n = 13.01, full_current_a = 17.29, hover_throttle = 0.615, battery_power_w = 412.3, peak_current_a = 73, pitch_in = 4.5, kv = 500
- **gripper**: grip_force_n = 5.12, servo_torque_need_kgcm = 3.66

## Printed parts

| Part | Material | Mass | Bounding box | Thinnest wall (measured) |
|---|---|---|---|---|
| printed gripper mount with the servo's cradle | PETG | 25 g | 67.5 x 49.7 x 22.8 mm | 3.0 mm |
| printed jaw on the servo horn | PETG | 3 g | 12 x 16 x 51 mm | 1.81 mm |
| printed fixed jaw, screwed to the mount | PETG | 7 g | 8 x 68.7 x 49 mm | 4.0 mm |

## Checks

| Check | Result | Detail |
|---|---|---|
| SEL-LIFT | pass | 10 in propellers on 6S: thrust-to-weight 2.599, hover throttle 0.615, flight time 15.5 min, all-up mass 1573.2 g |
| SEL-FIT-BATTERY-LEAD-1 | pass | the battery plugs into the speed controller's power lead: flight battery ['xt60'] / speed controller ['xt60'] |
| SEL-FIT-BATTERY-IN-FRAME-2 | pass | the battery is no larger than the frame is made to take: flight battery [6000.0] / frame [8000.0] |
| SEL-FIT-STACK-3 | pass | the flight controller bolts onto the speed controller's stack: flight controller [30.5] / speed controller [30.5] |
| SEL-FIT-PACK-VOLTAGE-4 | pass | the board is rated for the battery's voltage: flight battery [6.0] / motor [6.0] |
| SEL-FIT-PACK-VOLTAGE-5 | pass | the board is rated for the battery's voltage: flight battery [6.0] / flight controller [6.0] |
| SEL-FIT-PACK-VOLTAGE-6 | pass | the board is rated for the battery's voltage: flight battery [6.0] / speed controller [6.0] |
| SEL-FIT-CHARGER-CELLS-7 | pass | the charger balances every cell of the battery: flight battery [6.0] / battery charger [6.0] |
| SEL-FIT-RADIO-PROTOCOL-8 | pass | the transmitter speaks the receiver's radio protocol: radio receiver ['elrs'] / radio transmitter ['elrs'] |
| SEL-FIT-RADIO-BAND-9 | pass | the transmitter and receiver use the same band: radio receiver [2400.0] / radio transmitter [2400.0, 2480.0] |
| REV-BED-GRIPPER_MOUNT | pass | printed gripper mount with the servo's cradle: 67.5 x 49.7 x 22.8 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-GRIPPER_MOUNT | pass | printed gripper mount with the servo's cradle: 1 solid, valid B-rep |
| REV-WALL-GRIPPER_MOUNT | pass | printed gripper mount with the servo's cradle: thinnest measured wall 3.00 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-JAW_MOVING | pass | printed jaw on the servo horn: 12 x 16 x 51 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-JAW_MOVING | pass | printed jaw on the servo horn: 1 solid, valid B-rep |
| REV-WALL-JAW_MOVING | pass | printed jaw on the servo horn: thinnest measured wall 1.81 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-JAW_FIXED | pass | printed fixed jaw, screwed to the mount: 8 x 68.7 x 49 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-JAW_FIXED | pass | printed fixed jaw, screwed to the mount: 1 solid, valid B-rep |
| REV-WALL-JAW_FIXED | pass | printed fixed jaw, screwed to the mount: thinnest measured wall 4.00 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-INT | pass | no two placed parts overlap |
| REV-CAD-GRIP | pass | gripper: drawn |
| REV-VIB-IMU | pass | flight controller: a flight controller's gyro on a frame with spinning propellers is soft-mounted (rubber grommets on its stack screws), or motor vibration reads as motion (ArduPilot docs: vibration isolation) |
| REV-VISION | WARN | vision model scored the renders 2/10: No visible motor mounts or structural attachment points between the red box and the arms, making it impossible to secure the components.; The propeller blades are floating in space with no connection to the arms or motor housing, indicating a missing mechanical linkage.; The overall proportions are unrealistic; the arms appear too thin and long relative to the body, which would likely lead to excessive vibration and instability.; There is no indication of a landing gear or protective frame, which is critical for a litter-picking drone that needs to interact with the ground.; The design lacks any symmetry or balance considerations, suggesting that the weight distribution would be uneven and the drone would be uncontrollable in flight |
| ERC-RUNTIME-1 | pass | lift: flight time 15.5 min against 15 min asked |

## Assumptions

Values the request and the catalog did not give, with the reason for each.

| Value | Used | Why |
|---|---|---|
| grip_mu | 0.5 1 | rubber-padded jaws on dry plastic or metal (Monkman et al. give ~0.5-0.8; the low end is used) |
| grip_accel | 3.0 m/s^2 | the build accelerates up to 3 m/s^2 while carrying |
| grip_arm_m | 0.07 m | jaw contact 70 mm from the servo axis |
| servo_rated_v | 6.0 V | hobby servo listings state stall torque at 6 V (some also at 4.8 or 7.4 V), and a servo's torque scales with its supply voltage; on the 5 V rail it gives 5/6 of the 6 V figure, so the torque a listing must state is the need x 6 / 5 |

## Vision review

Score 2/10. No visible motor mounts or structural attachment points between the red box and the arms, making it impossible to secure the components.; The propeller blades are floating in space with no connection to the arms or motor housing, indicating a missing mechanical linkage.; The overall proportions are unrealistic; the arms appear too thin and long relative to the body, which would likely lead to excessive vibration and instability.; There is no indication of a landing gear or protective frame, which is critical for a litter-picking drone that needs to interact with the ground.; The design lacks any symmetry or balance considerations, suggesting that the weight distribution would be uneven and the drone would be uncontrollable in flight

## How you check it

Every part lists the page its price and size came from, every calculated value names its engcalc calculator (07_calculations/calculations.md) and every requirement above shows what satisfies it. Confirm each part against its own listing before you order.
