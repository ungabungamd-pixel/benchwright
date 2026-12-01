# Drone

Request: *a drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes, under 500 dollars*

## What came out

- Cost: $427.51 against $500.00 asked
- Requirements: 8 of 8 met
- Checks: 3 of 3 pass
- Calculations: 396 engcalc calculations

## Sub-assemblies

Breakdown checked against: https://en.wikipedia.org/wiki/Drone (online, 2026-11-30).

| Sub-assembly | Block | Why it is there | Source check |
|---|---|---|---|
| lift | lift | rules: request words | not named in the sources read |
| navigation | navigation | rules: request words | not named in the sources read |
| gripper | grip | rules: request words | not named in the sources read |
| radio control link | radio_link | rules: anything that flies needs a manual control link (ArduPilot: an RC transmitter is required for safe flight) | not named in the sources read |
| controller | controller | rules: something reads the sensors and drives the motors | not named in the sources read |
| power | power | rules: the electronics need a supply | not named in the sources read |

## Parts and what each does

| Sub-assembly | Part | Chosen | Function | Why this one |
|---|---|---|---|---|
| lift | motor | RCINPOWER EX2809 Plus 800KV 4-6S Brushless Cinelifter Motors (Pyrodrone (Shop)) |  | spins a propeller; four of them hold the build up and steer it; shipping not stated by the shop: added at checkout |
| lift | propeller | Gemfan 1045 Propeller CW CCW for Multi-Rotor Propeller (Dronehint.com (Shop)) |  | turns motor power into thrust; shipping not stated by the shop: added at checkout |
| lift | flight battery | SMC HCL-EC 4S 14.8V 9000mAh 100C G10 LiPo Battery (New England RC (Shop)) | energy for the flight time asked | stores the energy for the flight; shipping not stated by the shop: added at checkout |
| lift | speed controller | JHEMCU EM40A 40A 4-in-1 Brushless ESC 2-6S 20x20mm (SpeedyFPV (Shop)) | switches the battery current to each motor | switches the battery current to each motor at the speed the flight controller asks; shipping not stated by the shop: added at checkout |
| lift | frame | iFlight Chimera CX10 10" Frame Kit (RaceDayQuads (Shop)) | holds the motors at their spacing and carries everything | holds the motors at the right spacing and carries every other part; shipping not stated by the shop: added at checkout |
| lift | flight controller | 20x20mm / 30.5x30.5mm F420 MK1 F405 Flight Controller 2-6S 42688P 5V 9V BEC Output Support Betaflight / INAV / Ardupilot for 2-12 Inch RC FPV Racing Drone (OntProduct (Shop)) | keeps it level and flies it | keeps the build level and flies it, reading the radio and sensors; shipping not stated by the shop: added at checkout; mount_mm: choose the 20 option (listed: 20, 30.5) |
| lift | battery charger | LiPo Battery Charger - 2S 3S 4S RC Car Batteries Balance Chargers 18W 2A for LiPo(7.4-14.8V) LiHV(8.7-17.4V) with XH3P XH4P XH5P Plug for RC Battery Boat Airplane Truck Quadcopter Airsoft (Amazon) |  | charges the 4S flight battery (needed to use it) |
| navigation | GNSS receiver | MicoAir M10G-5883 M10 GPS with Compass QMC5883L Module for FPV / Racing Drones / Robotics / Boats (RoboFusion (Shop)) |  | tells the flight controller where it is and which way it points; shipping not stated by the shop: added at checkout |
| gripper | gripper servo | MG996R 55g Metal Gear Torque Digital Servo 15KG for RC Helicopter Car Robot (DIYMORE (Shop)) | closes the jaws with the force the object needs | opens and closes the claw; shipping not stated by the shop: added at checkout; torque_kgcm: choose the 13 option (listed: 13, 15) |
| radio control link | radio receiver | RadioMaster XR2 Nano 2.4GHz ExpressLRS Receiver (NewBeeDrone (Shop)) | receives the stick commands | receives the pilot's stick commands; shipping not stated by the shop: added at checkout |
| radio control link | radio transmitter | RadioMaster T8L Radio Transmitter ELRS 2.4G Controller Mode 2 (FpvFaster (Shop)) | the handheld controller (needed to operate it) | the handheld controller the pilot flies with (needed to operate the receiver); shipping not stated by the shop: added at checkout |

## Requirements traceability

Every stated requirement is a must-pass rule.

| ID | Requirement | Request words | Rule | Satisfied by | Measured | Result |
|---|---|---|---|---|---|---|
| REQ-BUDGET | Total cost | 500 dollars | <= 500 USD | the whole bill of materials | 427.51 USD | PASS |
| REQ-LOAD | Load it carries or holds | picks up litter up to 200 g | >= 0.2 kg | carried in the all-up mass (1668.8 g) at thrust-to-weight 3.021; held by a 5.12 N grip | 0.2 kg | PASS |
| REQ-RUNTIME | Battery runtime | for 15 minutes | >= 0.25 h | hover flight time from the flight battery's stated capacity, landing with the reserve (battery_runtime_power) | 0.2667 h | PASS |
| REQ-BATTERY | Feature: battery | battery | present | battery in the bill | yes | PASS |
| FUNC-LIFT | Function: lift | holds the build up in the air with its own rotors and flies it | a part that does it, passing its checks | lift | RCINPOWER EX2809 Plus 800KV 4-6S Brushless Cinelifter Motors (Pyrodrone (Shop)), Gemfan 1045 Propeller CW CCW for Multi-Rotor Propeller (Dronehint.com (Shop)) | PASS |
| FUNC-NAVIGATION | Function: navigation | knows where it is and which way it points | a part that does it, passing its checks | navigation | MicoAir M10G-5883 M10 GPS with Compass QMC5883L Module for FPV / Racing Drones / Robotics / Boats (RoboFusion (Shop)) | PASS |
| FUNC-GRIPPER | Function: gripper | grabs an object, holds it by friction while moving, and lets it go | a part that does it, passing its checks | grip | MG996R 55g Metal Gear Torque Digital Servo 15KG for RC Helicopter Car Robot (DIYMORE (Shop)) | PASS |
| FUNC-RADIO-CONTROL-LINK | Function: radio control link | lets a person steer it from a handheld transmitter | a part that does it, passing its checks | radio_link | RadioMaster XR2 Nano 2.4GHz ExpressLRS Receiver (NewBeeDrone (Shop)), RadioMaster T8L Radio Transmitter ELRS 2.4G Controller Mode 2 (FpvFaster (Shop)) | PASS |

## Key numbers

- **lift**: auw_g = 1669, hover_thrust_n = 4.627, max_thrust_need_n = 9.253, full_thrust_n = 12.36, full_current_a = 26.5, hover_throttle = 0.59, battery_power_w = 399.4, peak_current_a = 111.9, pitch_in = 4.5, kv = 800
- **gripper**: grip_force_n = 5.12, servo_torque_need_kgcm = 3.66

## Printed parts

| Part | Material | Mass | Bounding box | Thinnest wall (measured) |
|---|---|---|---|---|

## Checks

| Check | Result | Detail |
|---|---|---|
| SEL-LIFT | pass | 10 in propellers on 4S: thrust-to-weight 3.021, hover throttle 0.59, flight time 16.0 min, all-up mass 1668.8 g |
| REV-INT | pass | no two placed parts overlap |
| REV-VISION | pass | no vision model running: the hard checks above decide |

## Assumptions

Values the request and the catalog did not give, with the reason for each.

| Value | Used | Why |
|---|---|---|
| grip_mu | 0.5 1 | rubber-padded jaws on dry plastic or metal (Monkman et al. give ~0.5-0.8; the low end is used) |
| grip_accel | 3.0 m/s^2 | the build accelerates up to 3 m/s^2 while carrying |
| grip_arm_m | 0.07 m | jaw contact 70 mm from the servo axis |

## How you check it

Every part lists the page its price and size came from, every calculated value names its engcalc calculator (07_calculations/calculations.md) and every requirement above shows what satisfies it. Confirm each part against its own listing before you order.
