# Design review: a 3D scanner for small objects

**Status: verified.** 6 of 6 requirements met; cost to build $107.03.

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
| motor | STEPPERONLINE Nema 17 Pancake Stepper Motor 1A 17Ncm Bipolar 1.8 Degre | holding torque ncm 17.0; step deg 1.8; 8.5 N*cm at speed (0.5 x holding) against 0.295; 1.8 deg full step / 16 |
| motor driver | DRV8825 Stepper Motor Driver Module 3D Printer RAMPS1.4 RepRap StepSti | current a cont 0.75, 1.5, 2.2; drives stepper; 0.75 A against 0.70 A (0.7 x the motor's 1 A); current_a_cont: choose the 0.75 option (listed: 0.75, 1.5, 2.2) |
| bearing | 6000ZZ Budget Metal Shielded Deep Groove Ball Bearing 10x26x8mm (Simpl | od mm 26.0; static load 1960 N against 33 N (3 x the load); OD 26.0 mm for a 130 mm platter |

Stages: sizing pass, parts pass, electrical pass.

### frame or structure (structure)

carries the loads and holds the other parts where they work

Stages: no check applies to it on its own (its printed parts are checked with the design's mechanical stage).

### lighting (illumination)

lights the subject or the room

Sized for: led count 8.

| Part | Bought | Proof |
|---|---|---|
| LEDs | 2pcs 8 LEDs WS2812B 5050 RGB Pixel LED Ring Light DC 5V Full Magic Col | count 8 |

Stages: parts warn, electrical pass.

Findings:

- parts: LEDs: its listing states no active ma; 20 was taken (see the assumptions)

### controller (controller)

reads the inputs and drives the outputs; runs the firmware

Sized for: pins needed 8; adc needed 0; camera host csi; controller Raspberry Pi Zero W (My Store (Shop)); logic v 3.3.

| Part | Bought | Proof |
|---|---|---|
| controller board | Raspberry Pi Zero W (My Store (Shop)) | 12 GPIO, 0 ADC, Wi-Fi |
| microSD card | Micro SD Card 32GB High-Speed Performance (90MB/s Read, 25MB/s Write)  | storage gb 32 |
| camera cable | 30cm/11.8inch Raspberry Pi Zero Camera Cable Ribbon FFC 11.8 inch Exte | has camera cable |
| level shifter | Teyleten Robot 4 Channels Logic Level Converter Bi-Directional Module  | dims mm 14.99, 12.45, 2.03; has bidirectional, level shifter, logic level |
| USB cable | USB-A to Micro USB Cable, Micro USB Charging Cable. (Amazon) | connector micro-usb |

Stages: sizing pass, parts warn, electrical warn.

Findings:

- parts: controller board: its listing states no sleep ua; 150 was taken (see the assumptions)
- electrical: ERC-SUPPLY-RANGE: Raspberry Pi Zero W (My Store (Shop)): its listing states no supply voltage; it is wired to the 5 V rail: check its page

### power (power)

supplies every rail for as long as the request asks

Sized for: peak w 13.702; supply draw a 1.219.

| Part | Bought | Proof |
|---|---|---|
| wall supply | 12 Volt 2A Power Adapter Supply, AC 100-240V to DC 12 V Power Supply T | output v 12.0; output a 2.0; 12 V 2 A x 0.8 against 13.7 W |
| DC jack | 10 Pack DC Power Jack Panel Mount Connector, 5.5mm x 2.1mm DC Power Su | dims mm 147.07, 102.11, 11.94; power plug barrel-5.5x2.1 |
| 5 V regulator | 6 Packs 5V Buck Converter Module, 5V-30V to 5V DC DC Voltage Regulator | vin max 30.0; iout a 3.0; dims mm 17.3, 12.2, None; buck 6.0-30.0 V in, 3.0 A, 6-30 V adjustable, set to 5 V out |

Stages: sizing pass, parts pass, fit warn, electrical pass.

Findings:

- fit: driver-supply: the motor supply is inside the motor driver's input range: 12 Volt 2A Power Adapter Supply, AC 100- / DRV8825 Stepper Motor Driver Module 3D P (motor driver listing does not state its output_v; check it matches before buying)

### electronics enclosure (enclosure)

holds and protects the electronics, with openings for ports, controls, sensors and air

Stages: no check applies to it on its own (its printed parts are checked with the design's mechanical stage).

### laser_sensor (sensing)

measures the distance to the object's surface to calculate depth for each pixel.

Sized for: sensors each 1.

| Part | Bought | Proof |
|---|---|---|
| sensor | GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop)) | measures distance; measures distance by laser |

Stages: sizing pass, parts warn, electrical pass.

Findings:

- parts: sensor: its listing states no active ma; 1.5 was taken (see the assumptions)
- parts: GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop)): interface family; check it against the part's page before wiring

### start_button (user input)

lets the user start, stop, or zero the scanning process.

| Part | Bought | Proof |
|---|---|---|
| buttons | uxcell 20 Pcs Momentary Tact Tactile Push Button Switch 12x12x8mm (Ama | has tactile |

Stages: parts pass.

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
- led active ma = 20 mA: 2pcs 8 LEDs WS2812B 5050 RGB Pixel LED Ring Light DC 5V Full: its listing states no active ma; a small LEDs board
- sensor active ma = 1.5 mA: GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop): its listing states no active ma; small digital sensor boards draw about a milliamp measuring
- sbc active ma = 400 mA: Raspberry Pi Zero W (My Store (Shop)): its listing states no active ma; an ESP32 board draws 80 to 240 mA with its radio on; a Pi Zero 2 W about 350 mA (makers' datasheets)
- sbc sleep ua = 150 A: Raspberry Pi Zero W (My Store (Shop)): its listing states no sleep ua; a development board's regulator and USB chip keep drawing in deep sleep

## Open items

- [ ] camera module: its listing states no active ma; 250 was taken (see the assumptions)
- [ ] ERC-SUPPLY-RANGE: ArduCam 8MP IMX219 Wide-Angle Camera Module (RobotShop USA (: its listing states no supply voltage; it is wired to the 3.3 V rail: check its page
- [ ] LEDs: its listing states no active ma; 20 was taken (see the assumptions)
- [ ] controller board: its listing states no sleep ua; 150 was taken (see the assumptions)
- [ ] ERC-SUPPLY-RANGE: Raspberry Pi Zero W (My Store (Shop)): its listing states no supply voltage; it is wired to the 5 V rail: check its page
- [ ] driver-supply: the motor supply is inside the motor driver's input range: 12 Volt 2A Power Adapter Supply, AC 100- / DRV8825 Stepper Motor Driver Module 3D P (motor driver listing does not state its output_v; check it matches before buying)
- [ ] sensor: its listing states no active ma; 1.5 was taken (see the assumptions)
- [ ] GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop)): interface family; check it against the part's page before wiring
- [ ] REV-HEIGHT-6 PACKS 5V BUCK : 6 Packs 5V Buck Converter Module, 5V-30V to 5V DC DC Voltage Regulator Mini MP1584EN DC-DC 3A Power Supply Adjustable Module PCB Board Power Buck Modules (Amazon): its listing gives 17.3 x 12.2 mm but no height; the box allows 10 mm for it: check it fits under the lid
- [ ] REV-VISION: vision model scored the renders 3/10: The purple vertical arm appears to lack any mounting points or structural connection to the blue base, making it impossible to assemble securely.; The yellow circular platform has no visible support structure or bearing mechanism, which would cause it to wobble or fall off during operation.; The overall proportions are inconsistent; the base is too thick relative to the arm and platform, suggesting poor scaling or design planning.; There are no visible fasteners, brackets, or alignment features between components, indicating a lack of practical assembly strategy.; The internal components (black plate) are not clearly integrated with the outer shell, raising concerns about how the scanner will be enclosed or protected.
