# 3D scanner

Request: *a 3D scanner for small objects*

## What came out

- Cost: $70.59, the cheapest design found that does the job (no budget given)
- Requirements: 5 of 5 met
- Checks: 37 of 42 pass
- Calculations: 24 engcalc calculations

## Sub-assemblies

Breakdown checked against: https://en.wikipedia.org/wiki/3D_scanning (cache, 2026-12-01).

| Sub-assembly | Block | Why it is there | Source check |
|---|---|---|---|
| camera | imaging | rules: request words; model agrees | named in source |
| rotary axis | rotary_axis | rules: a fixed camera sees every side of an object only if the object turns in front of it (photogrammetry needs overlapping views all round) | named in source |
| frame or structure | structure | rules: the camera is held at the distance and height that fit the turning object in the frame; model agrees | named in source |
| lighting | illumination | rules: even light from view to view keeps the photos matching | named in source |
| controller | controller | rules: something reads the sensors and drives the motors; model agrees | named in source |
| power | power | rules: the electronics need a supply; model agrees | named in source |
| electronics enclosure | enclosure | rules: the electronics need a box | named in source |
| laser_sensor | sensing | model (a source names it) | named in source |

## Parts and what each does

| Sub-assembly | Part | Chosen | Function | Why this one |
|---|---|---|---|---|
| camera | camera module | ArduCam 8MP IMX219 Wide-Angle Camera Module (RobotShop USA (Shop)) | pixels and field of view for the detail asked for | cheapest camera (with what it needs to run) resolving 0.5 mm |
| rotary axis | motor | Cloudray 40mm 0.42N.m 1.7A 2 Phase Nema17 Open Loop Stepper Motor With 4-lead Cable (Cloudray Laser (Shop)) | the torque and step size the load needs | cheapest stepper (with its driver) giving 0.295 N*cm |
| rotary axis | motor driver | A4988 Stepper Driver (Filastruder (Shop)) | switches the motor current | drives this motor |
| rotary axis | bearing | 6000-ZZ Ball Bearing - C3 Clearance - 10x26x8 (PGN (Shop)) | carries the load so the motor only turns it | carries the platter's weight |
| lighting | LEDs | Stealthmax V2 WS2812 7-Bit 5050 LED RGB Ring With Integrated Drivers (Central 3D Printing (Shop)) | light where it is needed | 8 addressable LEDs |
| controller | controller board | 52Pi Raspberry Pi Zero 2 W Quad-core 64-bit Cortex-A53 Bluetooth BLE & WiFi (52Pi Store (Shop)) |  | cheapest board with the pins, buses and radio needed |
| controller | microSD card | KINGSTON MICRO-SD MEMORY CARD -32GB (Downtown Cellular (Shop)) |  | the operating system card; shipping not stated by the shop: added at checkout |
| controller | camera cable | Camera Cable Adapter (Pimoroni Ltd (Shop)) |  | the Zero's smaller camera connector needs its own cable; shipping not stated by the shop: added at checkout |
| controller | level shifter | Bi-Directional Logic Level Converter (4 Channel) (Addicore (Shop)) |  | 5 V parts drive lines back into 3.3 V pins (rules/electrical.json ERC-LOGIC-OVERVOLTAGE); shipping not stated by the shop: added at checkout |
| controller | level shifter | 10pcs 2 Channels IIC I2C Logic Level Converter Bi-Directional Module 3.3V to 5V Shifter (Si Tai Electronic Components Store (Shop)) |  | lifts the LED data line from 3.3 V to 5 V (ERC-LOGIC-HIGH: WS2812 input high is 0.7 x VDD); shipping not stated by the shop: added at checkout |
| power | wall supply | ALITOVE 12V 3A Power Supply Adapter - DC 12V, 10 Tips (ALITOVE-Add Vivid Color to Life (Shop)) |  | 12 V for the motors; the logic runs from a 5 V buck |
| power | DC jack | Panel Mount DC Barrel Jack: 5.5* 2.5 / 5.5*2.1 (Firgelli Robots (Shop)) |  | the supply plugs in here; shipping not stated by the shop: added at checkout |
| power | 5 V regulator | LM2596 Step-Down Adjustable DC-DC Switching Buck Converter (Addicore (Shop)) |  | 5 V for the logic from the 12 V supply |
| laser_sensor | sensor | GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop)) | the cheapest sensor that covers the quantity, range and accuracy | measures distance |

## Requirements traceability

Every stated requirement is a must-pass rule.

| ID | Requirement | Request words | Rule | Satisfied by | Measured | Result |
|---|---|---|---|---|---|---|
| FUNC-CAMERA | Function: camera | takes images with the resolution the job needs | a part that does it, passing its checks | imaging | ArduCam 8MP IMX219 Wide-Angle Camera Module (RobotShop USA (Shop)) | PASS |
| FUNC-ROTARY-AXIS | Function: rotary axis | turns a load to a position or at a speed | a part that does it, passing its checks | rotary_axis | Cloudray 40mm 0.42N.m 1.7A 2 Phase Nema17 Open Loop Stepper Motor With 4-lead Cable (Cloudray Laser (Shop)), A4988 Stepper Driver (Filastruder (Shop)) | PASS |
| FUNC-FRAME-OR-STRUCTURE | Function: frame or structure | carries the loads and holds the other parts where they work | printed parts that pass their strength and print checks | structure | printed camera arm and column | PASS |
| FUNC-LIGHTING | Function: lighting | lights the subject or the room | a part that does it, passing its checks | illumination | Stealthmax V2 WS2812 7-Bit 5050 LED RGB Ring With Integrated Drivers (Central 3D Printing (Shop)) | PASS |
| FUNC-LASER_SENSOR | Function: laser_sensor | measures the distance to the object's surface to calculate depth data for the scan. | a part that does it, passing its checks | sensing | GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop)) | PASS |

## Key numbers

- **camera**: object_mm = 100, accuracy_mm = 0.5, distance_mm = 61, gsd_mm = 0.05164, vfov_deg = 93.41
- **rotary axis**: platter_mm = 130, load_kg = 1, inertia_kgm2 = 0.002351, torque_need_ncm = 0.1477, torque_need_sf_ncm = 0.2954, view_step_deg = 10, rpm = 3, steps_per_rev = 3200, bearing_od_mm = 26
- **lighting**: led_count = 8
- **controller**: pins_needed = 6, adc_needed = 0, wifi = False, ble = False, camera_host = csi, controller = 52Pi Raspberry Pi Zero 2 W Quad-core 64-bit Cortex-A53 Bluetooth BLE & WiFi (52Pi Store (Shop)), logic_v = 3.3
- **power**: peak_w = 22.91, supply_draw_a = 1.986

## Printed parts

| Part | Material | Mass | Bounding box | Thinnest wall (measured) |
|---|---|---|---|---|
| printed enclosure box | PETG | 72 g | 95.8 x 95.8 x 36.4 mm | 2.0 mm |
| printed enclosure lid | PETG | 36 g | 95.8 x 95.8 x 14.2 mm | 2.4 mm |
| printed turntable platter, 130 mm | PETG | 46 g | 130.1 x 130.1 x 12.1 mm | 2.2 mm |
| printed camera arm and column | PETG | 31 g | 50 x 48 x 119.6 mm | 6.0 mm |

## Checks

| Check | Result | Detail |
|---|---|---|
| SEL-CAMERA-DETAIL | pass | ArduCam 8MP IMX219 Wide-Angle Camera Module (RobotShop USA (Shop)): 0.0516 mm per pixel at 61 mm resolves 0.5 mm features |
| SEL-ROTARY-AXIS-TORQUE | pass | rotary axis: Cloudray 40mm 0.42N.m 1.7A 2 Phase Nema17 Open Loop Stepper Motor With 4-lead Cable (Cloudray Laser (Shop)) meets the 0.295 N*cm need (worked-out 0.148 N*cm x 2) |
| IO-GY-530-VL53L0X-TOF-LAS | WARN | GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop)): interface family; check it against the part's page before wiring |
| SEL-LASER-SENSOR-METHOD | pass | laser_sensor: senses by laser, as the function says |
| SEL-LASER-SENSOR-COVER | pass | laser_sensor: GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop)) measure distance |
| SEL-CONTROLLER | pass | 52Pi Raspberry Pi Zero 2 W Quad-core 64-bit Cortex-A53 Bluetooth BLE & WiFi (52Pi Store (Shop)): 6 GPIO and 0 ADC needed |
| SEL-POWER | pass | wall supply for 22.9 W peak |
| SEL-FIT-DRIVER-SUPPLY-1 | WARN | the motor supply is inside the motor driver's input range: wall supply [12.0] / motor driver not stated (motor driver listing does not state its output_v; check it matches before buying) |
| REV-BED-ENCLOSURE_BOX | pass | printed enclosure box: 95.8 x 95.8 x 36.4 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-ENCLOSURE_BOX | pass | printed enclosure box: 1 solid, valid B-rep |
| REV-WALL-ENCLOSURE_BOX | pass | printed enclosure box: thinnest measured wall 2.00 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-ENCLOSURE_LID | pass | printed enclosure lid: 95.8 x 95.8 x 14.2 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-ENCLOSURE_LID | pass | printed enclosure lid: 1 solid, valid B-rep |
| REV-WALL-ENCLOSURE_LID | pass | printed enclosure lid: thinnest measured wall 2.40 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-PLATTER | pass | printed turntable platter, 130 mm: 130.1 x 130.1 x 12.1 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-PLATTER | pass | printed turntable platter, 130 mm: 1 solid, valid B-rep |
| REV-WALL-PLATTER | pass | printed turntable platter, 130 mm: thinnest measured wall 2.20 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-CAMERA_TOWER | pass | printed camera arm and column: 50 x 48 x 119.6 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-CAMERA_TOWER | pass | printed camera arm and column: 1 solid, valid B-rep |
| REV-WALL-CAMERA_TOWER | pass | printed camera arm and column: thinnest measured wall 6.00 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-FIT-BOARDS | pass | every board inside the box has 1 mm or more to the walls and lid |
| REV-HOLES | pass | no board with published mounting holes; boards sit on the floor on foam tape |
| REV-INT | pass | no two placed parts overlap |
| REV-SHAFT | pass | platter bore 5.30 mm on a 5 mm shaft: 0.15 mm per side (FDM slip fit 0.10-0.20 mm, cadforge profile) |
| REV-VISION | WARN | vision model scored the renders 3/10: The purple vertical arm has no visible mounting points or structural connection to the blue base, making it appear to float.; The yellow circular platform lacks any defined mounting interface or bearing surface, so it is unclear how it will be secured to the blue layer.; The purple foot at the bottom of the arm has no corresponding hole or slot in the blue base to allow for assembly.; The overall proportions are unbalanced; the arm is disproportionately tall and thin compared to the base, which may lead to instability.; There are no visible holes or alignment features on the blue base to match the purple arm's foot, suggesting a lack of fit. |
| ERC-SUPPLY-RANGE-1 | WARN | camera: ArduCam 8MP IMX219 Wide-Angle Camera Module (RobotShop USA (: its listing states no supply voltage; it is wired to the 3.3 V rail: check its page |
| ERC-SUPPLY-RANGE-2 | WARN | rotary axis: A4988 Stepper Driver (Filastruder (Shop)): its listing states no supply voltage; it is wired to the 12 V rail: check its page |
| ERC-SUPPLY-RANGE-3 | pass | lighting: Stealthmax V2 WS2812 7-Bit 5050 LED RGB Ring With Integrated: on the 5 V rail; its listing states 4-7 V |
| ERC-SUPPLY-RANGE-4 | pass | controller: 52Pi Raspberry Pi Zero 2 W Quad-core 64-bit Cortex-A53 Bluet: on the 5 V rail; its listing states 5 V |
| ERC-SUPPLY-RANGE-5 | pass | laser_sensor: GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop): on the 3.3 V rail; its listing states 3.3-5 V |
| ERC-RAIL-CURRENT-6 | pass | power: ALITOVE 12V 3A Power Supply Adapter - DC 12V, 10 T: 1.99 A peak against 3 A x 0.8 |
| ERC-RAIL-CURRENT-7 | pass | power: LM2596 Step-Down Adjustable DC-DC Switching Buck C: 1.13 A on the low rails against 3 A x 0.8 |
| ERC-LOGIC-OVERVOLTAGE-8 | pass | laser_sensor: GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop) drives 5 V into 3.3 V pins; a level shifter is between them |
| ERC-INDUCTIVE-SWITCH-9 | pass | rotary axis: Cloudray 40mm 0.42N.m 1.7A 2 Phase Nema17 Open Loop Stepper : a driver or switch stage in this sub-assembly |
| ERC-DRIVER-CURRENT-10 | pass | rotary axis: A4988 Stepper Driver (Filastruder (Shop)): 2 A against 1.19 A for Cloudray 40mm 0.42N.m 1.7A 2 Phase Nema1 |
| ERC-PIN-BUDGET-11 | pass | controller: 6 signals, each on its own pin of the 52Pi Raspberry Pi Zero 2 W Quad-core 64- |
| ERC-I2C-ADDRESS-12 | pass | laser_sensor: GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop) at 0x29 |
| ERC-CONNECTOR-CURRENT-13 | pass | power: ALITOVE 12V 3A Power Supply Adapter - DC: barrel-5.5x2.1 rated 2.5 A (CUI PJ-002A 5.5 x 2.1 mm DC jack: 2.5 A rated); the build draws 1.99 A |
| ERC-CONNECTOR-CURRENT-14 | pass | power: Panel Mount DC Barrel Jack: 5.5* 2.5 / 5: barrel-5.5x2.1 rated 2.5 A (CUI PJ-002A 5.5 x 2.1 mm DC jack: 2.5 A rated); the build draws 1.99 A |
| ERC-WIRE-GAUGE-15 | pass | power: 3.3 V rail, 0.25 A peak: 28 AWG or thicker (chassis wiring ratings (Handbook of Electronic Tables and Formulas; PowerStream wire gauge table, chassis wiring column)) |
| ERC-WIRE-GAUGE-16 | pass | power: 5 V rail, 0.88 A peak: 28 AWG or thicker (chassis wiring ratings (Handbook of Electronic Tables and Formulas; PowerStream wire gauge table, chassis wiring column)) |
| ERC-WIRE-GAUGE-17 | pass | power: 12 V rail, 1.47 A peak: 26 AWG or thicker (chassis wiring ratings (Handbook of Electronic Tables and Formulas; PowerStream wire gauge table, chassis wiring column)) |

## Assumptions

Values the request and the catalog did not give, with the reason for each.

| Value | Used | Why |
|---|---|---|
| object_mm | 100 mm | no object size in the request; a small object (100 mm) is assumed |
| accuracy_mm | 0.5 mm | no accuracy in the request; 0.5 mm detail is assumed for a small-object scan |
| px_per_feature | 2 px | a feature needs at least two pixels across to be resolved (sampling) |
| frame_margin | 1.3 1 | the object fills at most 1/1.3 of the frame width, so it stays in frame as it turns |
| camera_active_ma | 250 mA | ArduCam 8MP IMX219 Wide-Angle Camera Module (RobotShop USA (: its listing states no active ma; camera modules draw 150 to 300 mA streaming |
| rotary_load_kg | 1.0 kg | no load mass in the request; up to 1 kg on the turntable is assumed |
| platter_mass | 0.113 kg | the printed platter's mass before its CAD exists (about 150 g for a 150 mm disc); the CAD mass replaces it |
| view_step_deg | 10 deg | photogrammetry needs heavy overlap between photos; 10 degree steps give 36 views per turn (see the capture guidance in the report) |
| rotary_rpm | 3 rpm | a slow turn (3 rpm) so the object does not shift between photos |
| rotary_accel_s | 0.5 s | time to reach speed from rest |
| bearing_friction_mu | 0.01 1 | rolling friction coefficient of a ball-bearing turntable ring; ball bearings run near 0.0015 (SKF), a pressed-steel lazy susan is taken at 0.01 to be safe |
| motor_torque_sf | 2.0 1 | torque margin over the worked-out need: stepper torque falls with speed, supply voltage and temperature, and a stepper that stalls loses its position |
| stepper_torque_at_speed | 0.5 1 | a hybrid stepper's pull-out torque falls with speed; at the low speeds of a slider or turntable about half the holding torque is available (makers' torque-speed curves, e.g. Oriental Motor PKP series) |
| microsteps | 16 1 | 1/16 microstepping, the setting most driver boards ship with (A4988, TMC2209 default MS pins) |
| led_count | 8 LEDs | eight addressable LEDs light a small subject or a lamp shade evenly (a ring of 8) |
| led_active_ma | 20 mA | Stealthmax V2 WS2812 7-Bit 5050 LED RGB Ring With Integrated: its listing states no active ma; a small LEDs board |
| sensor_active_ma | 1.5 mA | GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop): its listing states no active ma; small digital sensor boards draw about a milliamp measuring |
| sbc_active_ma | 400 mA | 52Pi Raspberry Pi Zero 2 W Quad-core 64-bit Cortex-A53 Bluet: its listing states no active ma; an ESP32 board draws 80 to 240 mA with its radio on; a Pi Zero 2 W about 350 mA (makers' datasheets) |
| sbc_sleep_ua | 150 A | 52Pi Raspberry Pi Zero 2 W Quad-core 64-bit Cortex-A53 Bluet: its listing states no sleep ua; a development board's regulator and USB chip keep drawing in deep sleep |

## Vision review

Score 3/10. The purple vertical arm has no visible mounting points or structural connection to the blue base, making it appear to float.; The yellow circular platform lacks any defined mounting interface or bearing surface, so it is unclear how it will be secured to the blue layer.; The purple foot at the bottom of the arm has no corresponding hole or slot in the blue base to allow for assembly.; The overall proportions are unbalanced; the arm is disproportionately tall and thin compared to the base, which may lead to instability.; There are no visible holes or alignment features on the blue base to match the purple arm's foot, suggesting a lack of fit.

## How you check it

Every part lists the page its price and size came from, every calculated value names its engcalc calculator (07_calculations/calculations.md) and every requirement above shows what satisfies it. Confirm each part against its own listing before you order.
