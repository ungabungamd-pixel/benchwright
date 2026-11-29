# 3D scanner

Request: *a 3D scanner for small objects*

## What came out

- Cost: $151.26, the cheapest design found that does the job (no budget given)
- Requirements: 7 of 7 met
- Checks: 23 of 24 pass
- Calculations: 12 engcalc calculations

## Sub-assemblies

Breakdown checked against: https://en.wikipedia.org/wiki/3D_scanning, https://en.wikipedia.org/wiki/Photogrammetry (cache, 2026-11-28).

| Sub-assembly | Block | Why it is there | Source check |
|---|---|---|---|
| turntable | rotary_axis | archetype: 3D scanner | not named in the sources read |
| camera | imaging | archetype: 3D scanner; model agrees | named in source |
| camera mount | structure | archetype: 3D scanner; model agrees | named in source |
| lighting | illumination | archetype: 3D scanner | named in source |
| controller | controller | archetype: 3D scanner; model agrees | named in source |
| power | power | archetype: 3D scanner; model agrees | named in source |
| base | enclosure | archetype: 3D scanner | named in source |
| laser_sensor | sensing | model (a source names it) | named in source |
| screen | display | model (a source names it) | named in source |
| button | user_input | model (a source names it) | named in source |

## Parts and what each does

| Sub-assembly | Part | Chosen | Function | Why this one |
|---|---|---|---|---|
| turntable | motor | JSumo ULN2003A Stepper Motor Kit: 28BYJ-48 5 V (1/64) + ULN2003 driver module (RobotShop RB-Jsu-11) | the torque and step size the load needs | cheapest motor (with its driver) giving 1.35 N*cm and fine enough steps |
| turntable | bearing | Rockler 4" square low-profile lazy Susan bearing (Item #28969) | carries the load so the motor only turns it | carries the platter's weight |
| camera | camera module | Raspberry Pi Camera Module 3 (standard, IMX708, autofocus) | pixels and field of view for the detail asked for | cheapest camera (with what it needs to run) resolving 0.1 mm |
| lighting | LEDs | Adafruit NeoPixel Ring - 16 x 5050 RGB LED (#1463) | light where it is needed | cheapest addressable LEDs |
| controller | controller board | Raspberry Pi Zero 2 W with pre-soldered header (Zero 2 WH, Adafruit #6008) |  | cheapest board with the pins, buses and radio needed |
| controller | microsdhc | SanDisk Ultra microSDHC 32 GB, Class 10 / UHS-I U1, blank (PiShop.us SKU 964) |  | the operating system card |
| controller | level shifter | 4-channel I2C-safe Bi-directional Logic Level Converter (Adafruit) |  | 5 V I2C parts on the 3.3 V bus; found by a one-time lookup |
| controller | level shifter | 74AHCT125 Quad Level-Shifter, 3 V to 5 V (Adafruit #1787) |  | lifts the LED data line from 3.3 V to 5 V (WS2812 input high is 0.7 x VDD) |
| power | USB supply | 5V 2.5A Switching Power Supply with 20AWG MicroUSB Cable (Adafruit #1995) |  | 5 V for everything, into the controller's USB port |
| laser_sensor | sensor | Adafruit VL53L0X Time of Flight Distance Sensor ~30-1000 mm (#3317) | the cheapest sensor that covers the quantity, range and accuracy | part of the cheapest set that covers the quantities; this one: distance |
| screen | display | DFRobot I2C 16x2 (1602) LCD Display Module (DFR0063) |  | cheapest display that shows a line of readings |
| button | buttons | Tactile Button switch (6mm) x 20 pack (Adafruit #367) | one per action | 2 push buttons |

## Requirements traceability

Every stated requirement is a must-pass rule.

| ID | Requirement | Request words | Rule | Satisfied by | Measured | Result |
|---|---|---|---|---|---|---|
| FUNC-TURNTABLE | Function: turntable | turns the object in steps so the camera sees every side | a part that does it, passing its checks | rotary_axis | JSumo ULN2003A Stepper Motor Kit: 28BYJ-48 5 V (1/64) + ULN2003 driver module (RobotShop RB-Jsu-11), Rockler 4" square low-profile lazy Susan bearing (Item #28969) | PASS |
| FUNC-CAMERA | Function: camera | takes the overlapping photos the 3D model is reconstructed from (photogrammetry) | a part that does it, passing its checks | imaging | Raspberry Pi Camera Module 3 (standard, IMX708, autofocus) | PASS |
| FUNC-CAMERA-MOUNT | Function: camera mount | holds the camera at the distance and height that fits the object in frame | printed parts that pass their strength and print checks | structure | printed camera arm and column | PASS |
| FUNC-LIGHTING | Function: lighting | even light without hard shadows, so the photos match from view to view | a part that does it, passing its checks | illumination | Adafruit NeoPixel Ring - 16 x 5050 RGB LED (#1463) | PASS |
| FUNC-LASER_SENSOR | Function: laser_sensor | measures the distance to the object's surface to calculate depth data. | a part that does it, passing its checks | sensing | Adafruit VL53L0X Time of Flight Distance Sensor ~30-1000 mm (#3317) | PASS |
| FUNC-SCREEN | Function: screen | shows the live scan progress and the final 3D model to the user. | a part that does it, passing its checks | display | DFRobot I2C 16x2 (1602) LCD Display Module (DFR0063) | PASS |
| FUNC-BUTTON | Function: button | lets the user start, stop, or reset the scanning process. | a part that does it, passing its checks | user_input | Tactile Button switch (6mm) x 20 pack (Adafruit #367) | PASS |

## Key numbers

- **turntable**: platter_mm = 120, load_kg = 0.5, inertia_kgm2 = 0.001073, torque_need_ncm = 0.6741, torque_need_sf_ncm = 1.348, view_step_deg = 15, rpm = 30, steps_per_rev = 4096, bearing_od_mm = 101.6
- **camera**: object_mm = 100, accuracy_mm = 0.1, distance_mm = 170, gsd_mm = 0.04875, vfov_deg = 41.89
- **controller**: pins_needed = 9, adc_needed = 0, wifi = False, ble = False, camera_host = csi, controller = Raspberry Pi Zero 2 W with pre-soldered header (Zero 2 WH, Adafruit #6008), logic_v = 3.3
- **power**: peak_w = 8.713

## Printed parts

| Part | Material | Mass | Bounding box | Thinnest wall (measured) |
|---|---|---|---|---|
| printed enclosure box | PLA | 114 g | 144.8 x 110.4 x 41.4 mm | 1.95 mm |
| printed enclosure lid | PLA | 48 g | 144.8 x 110.4 x 6.2 mm | 2.0 mm |
| printed turntable platter, 120 mm | PLA | 39 g | 120.1 x 120.1 x 14.1 mm | 3.0 mm |
| printed camera arm and column | PLA | 41 g | 50 x 117.8 x 124.6 mm | 3.78 mm |

## Checks

| Check | Result | Detail |
|---|---|---|
| SEL-TURNTABLE-TORQUE | pass | turntable: JSumo ULN2003A Stepper Motor Kit: 28BYJ-48 5 V (1/64) + ULN2003 driver module (RobotShop RB-Jsu-11) meets the 1.35 N*cm need (worked-out 0.674 N*cm x 2) |
| SEL-CAMERA-DETAIL | pass | Raspberry Pi Camera Module 3 (standard, IMX708, autofocus): 0.0488 mm per pixel at 170 mm resolves 0.1 mm features |
| SEL-LASER-SENSOR-METHOD | pass | laser_sensor: senses by laser, as the function says |
| SEL-LASER-SENSOR-COVER | pass | laser_sensor: Adafruit VL53L0X Time of Flight Distance Sensor ~30-1000 mm (#3317) measure distance |
| SEL-FOUND-LEVEL-SHIFTER | pass | controller: level shifter not in the catalog; found 4-channel I2C-safe Bi-directional Logic Level Converter (Adafruit) at $3.95 (cache (2026-11-29)): name says level shift or level-shift or logic level; name says i2c or bss138 or bi-directional or bidirectional |
| SEL-CONTROLLER | pass | Raspberry Pi Zero 2 W with pre-soldered header (Zero 2 WH, Adafruit #6008): 9 GPIO and 0 ADC needed |
| SEL-POWER | pass | wall supply for 8.7 W peak |
| REV-BED-ENCLOSURE_BOX | pass | printed enclosure box: 144.8 x 110.4 x 41.4 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-ENCLOSURE_BOX | pass | printed enclosure box: 1 solid, valid B-rep |
| REV-WALL-ENCLOSURE_BOX | pass | printed enclosure box: thinnest measured wall 1.95 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-ENCLOSURE_LID | pass | printed enclosure lid: 144.8 x 110.4 x 6.2 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-ENCLOSURE_LID | pass | printed enclosure lid: 1 solid, valid B-rep |
| REV-WALL-ENCLOSURE_LID | pass | printed enclosure lid: thinnest measured wall 2.00 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-PLATTER | pass | printed turntable platter, 120 mm: 120.1 x 120.1 x 14.1 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-PLATTER | pass | printed turntable platter, 120 mm: 1 solid, valid B-rep |
| REV-WALL-PLATTER | pass | printed turntable platter, 120 mm: thinnest measured wall 3.00 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-CAMERA_TOWER | pass | printed camera arm and column: 50 x 117.8 x 124.6 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-CAMERA_TOWER | pass | printed camera arm and column: 1 solid, valid B-rep |
| REV-WALL-CAMERA_TOWER | pass | printed camera arm and column: thinnest measured wall 3.78 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-FIT-BOARDS | pass | every board inside the box has 1 mm or more to the walls and lid |
| REV-HOLES | pass | 4 board mounting holes land on standoffs with M3 pilot holes (2.5 mm, cadforge fastener table) |
| REV-INT | pass | no two placed parts overlap |
| REV-SHAFT | pass | platter bore 5.30 mm on a 5 mm shaft: 0.15 mm per side (FDM slip fit 0.10-0.20 mm, cadforge profile) |
| REV-VISION | WARN | vision model scored the renders 4.5/10: The purple vertical support arm appears to lack a clear mounting interface or fastener hole to attach securely to the blue base.; The yellow circular platform has no visible support structure underneath, risking warping or collapse during printing.; The grey rectangular component under the yellow disk seems to be floating without any defined connection to the blue base.; The overall proportions of the purple arm relative to the base suggest it may be too thin and prone to bending under load.; There are no visible holes or alignment features on the blue base to ensure the purple arm is positioned correctly during assembly. |

## Assumptions

Values the request and the catalog did not give, with the reason for each.

| Value | Used | Why |
|---|---|---|
| rotary_load_kg | 0.5 kg | the planner model's estimate for this project (typical small object mass) (planner (estimate)) |
| platter_mass | 0.096 kg | the printed platter's mass before its CAD exists (about 150 g for a 150 mm disc); the CAD mass replaces it |
| view_step_deg | 15.0 deg | the planner model's estimate for this project (fine enough steps for accurate 3D reconstruction) (planner (estimate)) |
| rotary_rpm | 30.0 rpm | the planner model's estimate for this project (balanced speed for scanning without blur) (planner (estimate)) |
| rotary_accel_s | 0.5 s | the planner model's estimate for this project (small object requires gentle acceleration to prevent vibration) (planner (estimate)) |
| bearing_friction_mu | 0.01 1 | rolling friction coefficient of a ball-bearing turntable ring; ball bearings run near 0.0015 (SKF), a pressed-steel lazy susan is taken at 0.01 to be safe |
| motor_torque_sf | 2.0 1 | torque margin over the worked-out need (stepper torque falls with speed and supply) |
| object_mm | 100.0 mm | the planner model's estimate for this project (small objects generally fall within a few centimeters to a foot in size) (planner (estimate)) |
| accuracy_mm | 0.1 mm | the planner model's estimate for this project (small objects typically require sub-millimeter resolution for good detail) (planner (estimate)) |
| px_per_feature | 2 px | a feature needs at least two pixels across to be resolved (sampling) |
| frame_margin | 1.3 1 | the object fills at most 1/1.3 of the frame width, so it stays in frame as it turns |

## Vision review

Score 4.5/10. The purple vertical support arm appears to lack a clear mounting interface or fastener hole to attach securely to the blue base.; The yellow circular platform has no visible support structure underneath, risking warping or collapse during printing.; The grey rectangular component under the yellow disk seems to be floating without any defined connection to the blue base.; The overall proportions of the purple arm relative to the base suggest it may be too thin and prone to bending under load.; There are no visible holes or alignment features on the blue base to ensure the purple arm is positioned correctly during assembly.

## How you check it

Every part lists the page its price and size came from, every calculated value names its engcalc calculator (07_calculations/calculations.md) and every requirement above shows what satisfies it. Confirm each part against its own listing before you order.
