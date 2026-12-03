# 3D scanner

Request: *a 3D scanner for small objects*

## What came out

- Cost: $107.03, the cheapest design found that does the job (no budget given)
- Requirements: 6 of 6 met
- Checks: 38 of 44 pass
- Calculations: 34 engcalc calculations

## Sub-assemblies

Breakdown checked against: https://en.wikipedia.org/wiki/3D_scanning (cache, 2026-12-02).

| Sub-assembly | Block | Why it is there | Source check |
|---|---|---|---|
| camera | imaging | rules: request words; model agrees | named in source |
| rotary axis | rotary_axis | rules: a fixed camera sees every side of an object only if the object turns in front of it (photogrammetry needs overlapping views all round) | named in source |
| frame or structure | structure | rules: the camera is held at the distance and height that fit the turning object in the frame; model agrees | named in source |
| lighting | illumination | rules: even light from view to view keeps the photos matching | named in source |
| controller | controller | rules: something reads the sensors and drives the motors; model agrees | named in source |
| power | power | rules: the electronics need a supply | named in source |
| electronics enclosure | enclosure | rules: the electronics need a box | named in source |
| laser_sensor | sensing | model (a source names it) | named in source |
| start_button | user_input | model (a source names it) | named in source |

## Parts and what each does

| Sub-assembly | Part | Chosen | Function | Why this one |
|---|---|---|---|---|
| camera | camera module | ArduCam 8MP IMX219 Wide-Angle Camera Module (RobotShop USA (Shop)) | pixels and field of view for the detail asked for | cheapest camera (with what it needs to run) resolving 0.5 mm |
| rotary axis | motor | STEPPERONLINE Nema 17 Pancake Stepper Motor 1A 17Ncm Bipolar 1.8 Degree 4-Lead 23mm Body Length (Amazon) | the torque and step size the load needs | cheapest stepper (with its driver) giving 0.295 N*cm |
| rotary axis | motor driver | DRV8825 Stepper Motor Driver Module 3D Printer RAMPS1.4 RepRap StepStick (DIYMORE (Shop)) | switches the motor current | drives this motor |
| rotary axis | bearing | 6000ZZ Budget Metal Shielded Deep Groove Ball Bearing 10x26x8mm (Simply Bearings Ltd (Shop)) | carries the load so the motor only turns it | carries the platter's weight |
| lighting | LEDs | 2pcs 8 LEDs WS2812B 5050 RGB Pixel LED Ring Light DC 5V Full Magic Color Lamp Individually Addressable with Integrated Driver (Amazon) | light where it is needed | 8 addressable LEDs |
| controller | controller board | Raspberry Pi Zero W (My Store (Shop)) |  | cheapest board with the pins, buses and radio needed |
| controller | microSD card | Micro SD Card 32GB High-Speed Performance (90MB/s Read, 25MB/s Write) (Amazon) |  | the operating system card; Amazon, for one cart: Downtown Cellular (Shop) was $4.00 less (under $10) |
| controller | camera cable | 30cm/11.8inch Raspberry Pi Zero Camera Cable Ribbon FFC 11.8 inch Extension Cable Specific Camera Cable 15 Pin 22 Pin (Amazon) |  | the Zero's smaller camera connector needs its own cable; Amazon, for one cart: Pimoroni Ltd (Shop) was $2.99 less (under $10) |
| controller | level shifter | Teyleten Robot 4 Channels Logic Level Converter Bi-Directional Module Shifter I2C IIC 3.3V - 5V (Amazon) |  | lifts the LED data line from 3.3 V to 5 V (ERC-LOGIC-HIGH: WS2812 input high is 0.7 x VDD); Amazon, for one cart: Si Tai Electronic Components Store (Shop) was $5.81 less (under $10) |
| controller | USB cable | USB-A to Micro USB Cable, Micro USB Charging Cable. (Amazon) |  | connects the board to a computer to load the firmware; Amazon, for one cart: Yahboom (Shop) was $3.00 less (under $10) |
| power | wall supply | 12 Volt 2A Power Adapter Supply, AC 100-240V to DC 12 V Power Supply Transformer Charger Wall Plug (Amazon) |  | 12 V for the motors; the logic runs from a 5 V buck |
| power | DC jack | 10 Pack DC Power Jack Panel Mount Connector, 5.5mm x 2.1mm DC Power Supply Jack Socket Female Panel Mount Connector 2 Pin Socket Electrical Plug (Amazon) |  | the supply plugs in here; Amazon, for one cart: Firgelli Robots (Shop) was $5.29 less (under $10) |
| power | 5 V regulator | 6 Packs 5V Buck Converter Module, 5V-30V to 5V DC DC Voltage Regulator Mini MP1584EN DC-DC 3A Power Supply Adjustable Module PCB Board Power Buck Modules (Amazon) |  | 5 V for the logic from the 12 V supply |
| laser_sensor | sensor | GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop)) | the cheapest sensor that covers the quantity, range and accuracy | measures distance |
| start_button | buttons | uxcell 20 Pcs Momentary Tact Tactile Push Button Switch 12x12x8mm (Amazon) | one per action | 2 push buttons; 2 used |

## Requirements traceability

Every stated requirement is a must-pass rule.

| ID | Requirement | Request words | Rule | Satisfied by | Measured | Result |
|---|---|---|---|---|---|---|
| FUNC-CAMERA | Function: camera | takes images with the resolution the job needs | a part that does it, passing its checks | imaging | ArduCam 8MP IMX219 Wide-Angle Camera Module (RobotShop USA (Shop)) | PASS |
| FUNC-ROTARY-AXIS | Function: rotary axis | turns a load to a position or at a speed | a part that does it, passing its checks | rotary_axis | STEPPERONLINE Nema 17 Pancake Stepper Motor 1A 17Ncm Bipolar 1.8 Degree 4-Lead 23mm Body Length (Amazon), DRV8825 Stepper Motor Driver Module 3D Printer RAMPS1.4 RepRap StepStick (DIYMORE (Shop)) | PASS |
| FUNC-FRAME-OR-STRUCTURE | Function: frame or structure | carries the loads and holds the other parts where they work | printed parts that pass their strength and print checks | structure | printed camera arm and column | PASS |
| FUNC-LIGHTING | Function: lighting | lights the subject or the room | a part that does it, passing its checks | illumination | 2pcs 8 LEDs WS2812B 5050 RGB Pixel LED Ring Light DC 5V Full Magic Color Lamp Individually Addressable with Integrated Driver (Amazon) | PASS |
| FUNC-LASER_SENSOR | Function: laser_sensor | measures the distance to the object's surface to calculate depth for each pixel. | a part that does it, passing its checks | sensing | GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop)) | PASS |
| FUNC-START_BUTTON | Function: start_button | lets the user start, stop, or zero the scanning process. | a part that does it, passing its checks | user_input | uxcell 20 Pcs Momentary Tact Tactile Push Button Switch 12x12x8mm (Amazon) | PASS |

## Key numbers

- **camera**: object_mm = 100, accuracy_mm = 0.5, distance_mm = 61, gsd_mm = 0.05164, vfov_deg = 93.41
- **rotary axis**: platter_mm = 130, load_kg = 1, inertia_kgm2 = 0.002351, torque_need_ncm = 0.1477, torque_need_sf_ncm = 0.2954, view_step_deg = 10, rpm = 3, steps_per_rev = 3200, bearing_od_mm = 26
- **lighting**: led_count = 8
- **controller**: pins_needed = 8, adc_needed = 0, wifi = False, ble = False, camera_host = csi, controller = Raspberry Pi Zero W (My Store (Shop)), logic_v = 3.3
- **power**: peak_w = 13.7, supply_draw_a = 1.219
- **laser_sensor**: sensors_each = 1

## Printed parts

| Part | Material | Mass | Bounding box | Thinnest wall (measured) |
|---|---|---|---|---|
| printed enclosure box | PETG | 150 g | 195.2 x 127.4 x 38.3 mm | 2.0 mm |
| printed enclosure lid | PETG | 90 g | 195.2 x 127.4 x 14.2 mm | 2.4 mm |
| printed turntable platter, 130 mm | PETG | 46 g | 130.1 x 130.1 x 12.1 mm | 2.2 mm |
| printed camera arm and column | PETG | 32 g | 50 x 48 x 121.5 mm | 6.0 mm |

## Checks

| Check | Result | Detail |
|---|---|---|
| SEL-CAMERA-DETAIL | pass | ArduCam 8MP IMX219 Wide-Angle Camera Module (RobotShop USA (Shop)): 0.0516 mm per pixel at 61 mm resolves 0.5 mm features |
| SEL-ROTARY-AXIS-TORQUE | pass | rotary axis: STEPPERONLINE Nema 17 Pancake Stepper Motor 1A 17Ncm Bipolar 1.8 Degree 4-Lead 23mm Body Length (Amazon) meets the 0.295 N*cm need (worked-out 0.148 N*cm x 2) |
| IO-GY-530-VL53L0X-TOF-LAS | WARN | GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop)): interface family; check it against the part's page before wiring |
| SEL-LASER-SENSOR-METHOD | pass | laser_sensor: senses by laser, as the function says |
| SEL-LASER-SENSOR-COVER | pass | laser_sensor: GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop)) measure distance |
| SEL-CONTROLLER | pass | Raspberry Pi Zero W (My Store (Shop)): 8 GPIO and 0 ADC needed |
| SEL-POWER | pass | wall supply for 13.7 W peak |
| SEL-FIT-DRIVER-SUPPLY-1 | WARN | the motor supply is inside the motor driver's input range: wall supply [12.0] / motor driver not stated (motor driver listing does not state its output_v; check it matches before buying) |
| REV-HEIGHT-6 PACKS 5V BUCK  | WARN | 6 Packs 5V Buck Converter Module, 5V-30V to 5V DC DC Voltage Regulator Mini MP1584EN DC-DC 3A Power Supply Adjustable Module PCB Board Power Buck Modules (Amazon): its listing gives 17.3 x 12.2 mm but no height; the box allows 10 mm for it: check it fits under the lid |
| REV-BED-ENCLOSURE_BOX | pass | printed enclosure box: 195.2 x 127.4 x 38.3 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-ENCLOSURE_BOX | pass | printed enclosure box: 1 solid, valid B-rep |
| REV-WALL-ENCLOSURE_BOX | pass | printed enclosure box: thinnest measured wall 2.00 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-ENCLOSURE_LID | pass | printed enclosure lid: 195.2 x 127.4 x 14.2 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-ENCLOSURE_LID | pass | printed enclosure lid: 1 solid, valid B-rep |
| REV-WALL-ENCLOSURE_LID | pass | printed enclosure lid: thinnest measured wall 2.40 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-PLATTER | pass | printed turntable platter, 130 mm: 130.1 x 130.1 x 12.1 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-PLATTER | pass | printed turntable platter, 130 mm: 1 solid, valid B-rep |
| REV-WALL-PLATTER | pass | printed turntable platter, 130 mm: thinnest measured wall 2.20 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-CAMERA_TOWER | pass | printed camera arm and column: 50 x 48 x 121.5 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-CAMERA_TOWER | pass | printed camera arm and column: 1 solid, valid B-rep |
| REV-WALL-CAMERA_TOWER | pass | printed camera arm and column: thinnest measured wall 6.00 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-FIT-BOARDS | pass | every board inside the box has 1 mm or more to the walls and lid |
| REV-HOLES | pass | no board with published mounting holes; boards sit on the floor on foam tape |
| REV-INT | pass | no two placed parts overlap |
| REV-SHAFT | pass | platter bore 5.30 mm on a 5 mm shaft: 0.15 mm per side (FDM slip fit 0.10-0.20 mm, cadforge profile) |
| REV-VIB-ENCLOSURE_LID | pass | printed enclosure lid: first natural frequency 20 Hz carrying STEPPERONLINE Nema 17 Pancake Stepper Mo (180 g, simply supported center mass); excitations shaft speed 0.05 Hz, full-step rate 10 Hz |
| REV-VISION | WARN | vision model scored the renders 3/10: The purple vertical arm appears to lack any mounting points or structural connection to the blue base, making it impossible to assemble securely.; The yellow circular platform has no visible support structure or bearing mechanism, which would cause it to wobble or fall off during operation.; The overall proportions are inconsistent; the base is too thick relative to the arm and platform, suggesting poor scaling or design planning.; There are no visible fasteners, brackets, or alignment features between components, indicating a lack of practical assembly strategy.; The internal components (black plate) are not clearly integrated with the outer shell, raising concerns about how the scanner will be enclosed or protected. |
| ERC-SUPPLY-RANGE-1 | WARN | camera: ArduCam 8MP IMX219 Wide-Angle Camera Module (RobotShop USA (: its listing states no supply voltage; it is wired to the 3.3 V rail: check its page |
| ERC-SUPPLY-RANGE-2 | pass | rotary axis: DRV8825 Stepper Motor Driver Module 3D Printer RAMPS1.4 RepR: on the 12 V rail; its listing states motor supply up to 45 V |
| ERC-SUPPLY-RANGE-3 | pass | lighting: 2pcs 8 LEDs WS2812B 5050 RGB Pixel LED Ring Light DC 5V Full: on the 5 V rail; its listing states 5-5 V |
| ERC-SUPPLY-RANGE-4 | WARN | controller: Raspberry Pi Zero W (My Store (Shop)): its listing states no supply voltage; it is wired to the 5 V rail: check its page |
| ERC-SUPPLY-RANGE-5 | pass | laser_sensor: GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop): on the 3.3 V rail; its listing states 3.3-5 V |
| ERC-RAIL-CURRENT-6 | pass | power: 12 Volt 2A Power Adapter Supply, AC 100-240V to DC: 1.22 A peak against 2 A x 0.8 |
| ERC-RAIL-CURRENT-7 | pass | power: 6 Packs 5V Buck Converter Module, 5V-30V to 5V DC : 1.13 A on the low rails against 3 A x 0.8 |
| ERC-LOGIC-HIGH-8 | pass | lighting: 2pcs 8 LEDs WS2812B 5050 RGB Pixel LED Ring Light DC 5V Full reads high above 3.50 V; a 3.3 V pin gives 3.3 V; a level shifter lifts it |
| ERC-INDUCTIVE-SWITCH-9 | pass | rotary axis: STEPPERONLINE Nema 17 Pancake Stepper Motor 1A 17Ncm Bipolar: a driver or switch stage in this sub-assembly |
| ERC-DRIVER-CURRENT-10 | pass | rotary axis: DRV8825 Stepper Motor Driver Module 3D Printer RAM: 0.75 A against 0.70 A for STEPPERONLINE Nema 17 Pancake Stepper Mo |
| ERC-PIN-BUDGET-11 | pass | controller: 8 signals, each on its own pin of the Raspberry Pi Zero W (My Store (Shop)) |
| ERC-I2C-ADDRESS-12 | pass | laser_sensor: GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop) at 0x29 |
| ERC-CONNECTOR-CURRENT-13 | pass | power: 12 Volt 2A Power Adapter Supply, AC 100-: barrel-5.5x2.1 rated 2.5 A (CUI PJ-002A 5.5 x 2.1 mm DC jack: 2.5 A rated); the build draws 1.22 A |
| ERC-CONNECTOR-CURRENT-14 | pass | power: 10 Pack DC Power Jack Panel Mount Connec: barrel-5.5x2.1 rated 2.5 A (CUI PJ-002A 5.5 x 2.1 mm DC jack: 2.5 A rated); the build draws 1.22 A |
| ERC-WIRE-GAUGE-15 | pass | power: 3.3 V rail, 0.25 A peak: 28 AWG or thicker (chassis wiring ratings (Handbook of Electronic Tables and Formulas; PowerStream wire gauge table, chassis wiring column)) |
| ERC-WIRE-GAUGE-16 | pass | power: 5 V rail, 0.88 A peak: 28 AWG or thicker (chassis wiring ratings (Handbook of Electronic Tables and Formulas; PowerStream wire gauge table, chassis wiring column)) |
| ERC-WIRE-GAUGE-17 | pass | power: 12 V rail, 0.71 A peak: 28 AWG or thicker (chassis wiring ratings (Handbook of Electronic Tables and Formulas; PowerStream wire gauge table, chassis wiring column)) |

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
| led_active_ma | 20 mA | 2pcs 8 LEDs WS2812B 5050 RGB Pixel LED Ring Light DC 5V Full: its listing states no active ma; a small LEDs board |
| sensor_active_ma | 1.5 mA | GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop): its listing states no active ma; small digital sensor boards draw about a milliamp measuring |
| sbc_active_ma | 400 mA | Raspberry Pi Zero W (My Store (Shop)): its listing states no active ma; an ESP32 board draws 80 to 240 mA with its radio on; a Pi Zero 2 W about 350 mA (makers' datasheets) |
| sbc_sleep_ua | 150 A | Raspberry Pi Zero W (My Store (Shop)): its listing states no sleep ua; a development board's regulator and USB chip keep drawing in deep sleep |

## Vision review

Score 3/10. The purple vertical arm appears to lack any mounting points or structural connection to the blue base, making it impossible to assemble securely.; The yellow circular platform has no visible support structure or bearing mechanism, which would cause it to wobble or fall off during operation.; The overall proportions are inconsistent; the base is too thick relative to the arm and platform, suggesting poor scaling or design planning.; There are no visible fasteners, brackets, or alignment features between components, indicating a lack of practical assembly strategy.; The internal components (black plate) are not clearly integrated with the outer shell, raising concerns about how the scanner will be enclosed or protected.

## How you check it

Every part lists the page its price and size came from, every calculated value names its engcalc calculator (07_calculations/calculations.md) and every requirement above shows what satisfies it. Confirm each part against its own listing before you order.
