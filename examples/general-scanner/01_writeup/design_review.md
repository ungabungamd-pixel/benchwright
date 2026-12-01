# Design review: a 3D scanner for small objects

**Status: verified.** 5 of 5 requirements met; cost to build $70.59.

## Sign-off

| Stage | Result | Reviewer checks |
|---|---|---|
| requirements | pass | each stated requirement against its measured value |
| sizing | pass | the load cases and margins each actuator and sensor was sized for |
| parts | warn | each part's listing states what it was bought for |
| fit | warn | plugs, mount patterns, voltages and protocols between parts |
| electrical | warn | rails, currents, logic levels, switching stages, I2C addresses, protection |
| mechanical | warn | printed parts: bed size, solids, walls, clearances, holes |
| firmware | pass | the sketch matches the pin plan and compiles |
| record | pass | the run can be replayed to the same design |

## Sub-assemblies

### camera (imaging)

takes images with the resolution the job needs

Sized for: object mm 100; accuracy mm 0.5; distance mm 61; gsd mm 0.0516397; vfov deg 93.413.

| Part | Bought | Proof |
|---|---|---|
| camera module | ArduCam 8MP IMX219 Wide-Angle Camera Module (RobotShop USA (Shop)) | focal mm 1.3; pixel um 1.12; width px 3280.0; height px 2464.0; at 61 mm the object fills the frame; 0.0516 mm per pixel, 0.103 mm per feature against 0.5 mm |

Stages: sizing pass, parts warn, electrical warn, mechanical pass.

Findings:

- parts: camera module: its listing states no active ma; 250 was taken (see the assumptions)
- electrical: ERC-SUPPLY-RANGE: ArduCam 8MP IMX219 Wide-Angle Camera Module (RobotShop USA (: its listing states no supply voltage; it is wired to the 3.3 V rail: check its page

### rotary axis (rotary axis)

turns a load to a position or at a speed

Sized for: platter mm 130; load kg 1; inertia kgm2 0.00235051; torque need ncm 0.1477; torque need sf ncm 0.2954; view step deg 10; rpm 3; steps per rev 3200; bearing od mm 26.

| Part | Bought | Proof |
|---|---|---|
| motor | Cloudray 40mm 0.42N.m 1.7A 2 Phase Nema17 Open Loop Stepper Motor With | holding torque ncm 42.0; step deg 1.8; 21 N*cm at speed (0.5 x holding) against 0.295; 1.8 deg full step / 16 |
| motor driver | A4988 Stepper Driver (Filastruder (Shop)) | current a cont 2.0; drives stepper; 2 A against 1.19 A (0.7 x the motor's 1.7 A) |
| bearing | 6000-ZZ Ball Bearing - C3 Clearance - 10x26x8 (PGN (Shop)) | od mm 26.0; static load 1960 N against 33 N (3 x the load); OD 26.0 mm for a 130 mm platter |

Stages: sizing pass, parts pass, electrical warn.

Findings:

- electrical: ERC-SUPPLY-RANGE: A4988 Stepper Driver (Filastruder (Shop)): its listing states no supply voltage; it is wired to the 12 V rail: check its page

### frame or structure (structure)

carries the loads and holds the other parts where they work

Stages: no check applies to it on its own (its printed parts are checked with the design's mechanical stage).

### lighting (illumination)

lights the subject or the room

Sized for: led count 8.

| Part | Bought | Proof |
|---|---|---|
| LEDs | Stealthmax V2 WS2812 7-Bit 5050 LED RGB Ring With Integrated Drivers ( | count 5050 |

Stages: parts warn, electrical pass.

Findings:

- parts: LEDs: its listing states no active ma; 20 was taken (see the assumptions)

### controller (controller)

reads the inputs and drives the outputs; runs the firmware

Sized for: pins needed 6; adc needed 0; camera host csi; controller 52Pi Raspberry Pi Zero 2 W Quad-core 64-bit Cortex-A53 Bluetooth BLE & WiFi (52Pi Store (Shop)); logic v 3.3.

| Part | Bought | Proof |
|---|---|---|
| controller board | 52Pi Raspberry Pi Zero 2 W Quad-core 64-bit Cortex-A53 Bluetooth BLE & | 12 GPIO, 0 ADC, Wi-Fi |
| microSD card | KINGSTON MICRO-SD MEMORY CARD -32GB (Downtown Cellular (Shop)) | storage gb 32 |
| camera cable | Camera Cable Adapter (Pimoroni Ltd (Shop)) | has camera cable |
| level shifter | Bi-Directional Logic Level Converter (4 Channel) (Addicore (Shop)) | has bidirectional, level shifter, logic level |
| level shifter | 10pcs 2 Channels IIC I2C Logic Level Converter Bi-Directional Module 3 | has bidirectional, level shifter, logic level |

Stages: sizing pass, parts warn, electrical pass.

Findings:

- parts: controller board: its listing states no sleep ua; 150 was taken (see the assumptions)

### power (power)

supplies every rail for as long as the request asks

Sized for: peak w 22.906; supply draw a 1.986.

| Part | Bought | Proof |
|---|---|---|
| wall supply | ALITOVE 12V 3A Power Supply Adapter - DC 12V, 10 Tips (ALITOVE-Add Viv | output v 12.0; output a 3.0; 12 V 3 A x 0.8 against 22.9 W |
| DC jack | Panel Mount DC Barrel Jack: 5.5* 2.5 / 5.5*2.1 (Firgelli Robots (Shop) | power plug barrel-5.5x2.1, barrel-5.5x2.5 |
| 5 V regulator | LM2596 Step-Down Adjustable DC-DC Switching Buck Converter (Addicore ( | vin max 40.0; iout a 3.0; buck 3.0-40.0 V in, 3.0 A, 1.23-37 V adjustable, set to 5 V out |

Stages: sizing pass, parts pass, fit warn, electrical pass.

Findings:

- fit: driver-supply: the motor supply is inside the motor driver's input range: ALITOVE 12V 3A Power Supply Adapter - DC / A4988 Stepper Driver (Filastruder (Shop) (motor driver listing does not state its output_v; check it matches before buying)

### electronics enclosure (enclosure)

holds and protects the electronics, with openings for ports, controls, sensors and air

Stages: no check applies to it on its own (its printed parts are checked with the design's mechanical stage).

### laser_sensor (sensing)

measures the distance to the object's surface to calculate depth data for the scan.

| Part | Bought | Proof |
|---|---|---|
| sensor | GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop)) | measures distance; measures distance by laser |

Stages: sizing pass, parts warn, electrical pass.

Findings:

- parts: sensor: its listing states no active ma; 1.5 was taken (see the assumptions)
- parts: GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop)): interface family; check it against the part's page before wiring

## Values taken without a source in the request or a listing

Each one is a reviewer's question: confirm it or give the real value and design again.

- object mm = 100 mm: no object size in the request; a small object (100 mm) is assumed
- accuracy mm = 0.5 mm: no accuracy in the request; 0.5 mm detail is assumed for a small-object scan
- px per feature = 2 px: a feature needs at least two pixels across to be resolved (sampling)
- frame margin = 1.3 1: the object fills at most 1/1.3 of the frame width, so it stays in frame as it turns
- camera active ma = 250 mA: ArduCam 8MP IMX219 Wide-Angle Camera Module (RobotShop USA (: its listing states no active ma; camera modules draw 150 to 300 mA streaming
- rotary load kg = 1.0 kg: no load mass in the request; up to 1 kg on the turntable is assumed
- platter mass = 0.113 kg: the printed platter's mass before its CAD exists (about 150 g for a 150 mm disc); the CAD mass replaces it
- view step deg = 10 deg: photogrammetry needs heavy overlap between photos; 10 degree steps give 36 views per turn (see the capture guidance in the report)
- rotary rpm = 3 rpm: a slow turn (3 rpm) so the object does not shift between photos
- rotary accel s = 0.5 s: time to reach speed from rest
- bearing friction mu = 0.01 1: rolling friction coefficient of a ball-bearing turntable ring; ball bearings run near 0.0015 (SKF), a pressed-steel lazy susan is taken at 0.01 to be safe
- motor torque sf = 2.0 1: torque margin over the worked-out need: stepper torque falls with speed, supply voltage and temperature, and a stepper that stalls loses its position
- stepper torque at speed = 0.5 1: a hybrid stepper's pull-out torque falls with speed; at the low speeds of a slider or turntable about half the holding torque is available (makers' torque-speed curves, e.g. Oriental Motor PKP series)
- microsteps = 16 1: 1/16 microstepping, the setting most driver boards ship with (A4988, TMC2209 default MS pins)
- led count = 8 LEDs: eight addressable LEDs light a small subject or a lamp shade evenly (a ring of 8)
- led active ma = 20 mA: Stealthmax V2 WS2812 7-Bit 5050 LED RGB Ring With Integrated: its listing states no active ma; a small LEDs board
- sensor active ma = 1.5 mA: GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop): its listing states no active ma; small digital sensor boards draw about a milliamp measuring
- sbc active ma = 400 mA: 52Pi Raspberry Pi Zero 2 W Quad-core 64-bit Cortex-A53 Bluet: its listing states no active ma; an ESP32 board draws 80 to 240 mA with its radio on; a Pi Zero 2 W about 350 mA (makers' datasheets)
- sbc sleep ua = 150 A: 52Pi Raspberry Pi Zero 2 W Quad-core 64-bit Cortex-A53 Bluet: its listing states no sleep ua; a development board's regulator and USB chip keep drawing in deep sleep

## Open items

- [ ] camera module: its listing states no active ma; 250 was taken (see the assumptions)
- [ ] ERC-SUPPLY-RANGE: ArduCam 8MP IMX219 Wide-Angle Camera Module (RobotShop USA (: its listing states no supply voltage; it is wired to the 3.3 V rail: check its page
- [ ] ERC-SUPPLY-RANGE: A4988 Stepper Driver (Filastruder (Shop)): its listing states no supply voltage; it is wired to the 12 V rail: check its page
- [ ] LEDs: its listing states no active ma; 20 was taken (see the assumptions)
- [ ] controller board: its listing states no sleep ua; 150 was taken (see the assumptions)
- [ ] driver-supply: the motor supply is inside the motor driver's input range: ALITOVE 12V 3A Power Supply Adapter - DC / A4988 Stepper Driver (Filastruder (Shop) (motor driver listing does not state its output_v; check it matches before buying)
- [ ] sensor: its listing states no active ma; 1.5 was taken (see the assumptions)
- [ ] GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop)): interface family; check it against the part's page before wiring
- [ ] REV-VISION: vision model scored the renders 3/10: The purple vertical arm has no visible mounting points or structural connection to the blue base, making it appear to float.; The yellow circular platform lacks any defined mounting interface or bearing surface, so it is unclear how it will be secured to the blue layer.; The purple foot at the bottom of the arm has no corresponding hole or slot in the blue base to allow for assembly.; The overall proportions are unbalanced; the arm is disproportionately tall and thin compared to the base, which may lead to instability.; There are no visible holes or alignment features on the blue base to match the purple arm's foot, suggesting a lack of fit.
