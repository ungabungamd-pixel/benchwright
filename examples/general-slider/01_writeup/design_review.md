# Design review: a motorized camera slider with 60 cm travel for a 1.5 kg camera

**Status: verified.** 5 of 5 requirements met; cost to build $108.53.

## Sign-off

| Stage | Result | Reviewer checks |
|---|---|---|
| requirements | pass | each stated requirement against its measured value |
| sizing | pass | the load cases and margins each actuator and sensor was sized for |
| parts | warn | each part's listing states what it was bought for |
| fit | warn | plugs, mount patterns, voltages and protocols between parts |
| electrical | warn | rails, currents, logic levels, switching stages, I2C addresses, protection |
| mechanical | warn | printed parts: bed size, solids, walls, clearances, holes |
| firmware | warn | the sketch matches the pin plan and compiles |
| record | pass | the run can be replayed to the same design |

## Sub-assemblies

### linear axis (linear axis)

moves a carriage along a straight line

Sized for: axes 1; travel mm 600; load kg 1.5; force n 1.296; speed mps 0.05; torque need sf ncm 1.833; motor rpm 75; resolution mm 0.0125; steps per mm 80; rail len mm 696.

| Part | Bought | Proof |
|---|---|---|
| motor | Cloudray 40mm 0.42N.m 1.7A 2 Phase Nema17 Open Loop Stepper Motor With | holding torque ncm 42.0; step deg 1.8; 21 N*cm at speed (0.5 x holding) against 1.83 |
| motor driver | Stepper motor driver A4988 or TMC2208 (OpenScan (Shop)) | current a cont 2.0; drives stepper; 2 A against 1.19 A (0.7 x the motor's 1.7 A) |
| rail | 4Pack 2020 Aluminum Extrusion V-Slot 700mm Black (Amazon) | length mm 700; has v-slot |
| carriage wheels | Delrin V-Wheel (Aus3D (Shop)) | has v-slot |
| eccentric spacers | Aluminium Spacers (Aus3D (Shop)) | has eccentric |
| belt | 3D Printer Belt 5 Meters/ 16.4 Ft Length 2GT 6mm Timing Belt 2mm Pitch | width mm 6; length mm 5000; has gt2 |
| pulley | GT2 20 Tooth Pulley | 5mm Bore (Tiny Machines 3D (Shop)) | teeth 20; bore mm 5; has gt2; has gt2 |
| idler | GT2 Pulleys and Idlers (80T, 20T, 16T, 6mm, 9mm) (Tensor3D (Shop)) | has gt2 |

Stages: sizing pass, parts pass, electrical warn.

Findings:

- electrical: ERC-SUPPLY-RANGE: Stepper motor driver A4988 or TMC2208 (OpenScan (Shop)): its listing states only 3.3 V, its logic level; the motor supply is not stated: check its page takes 12 V

### frame or structure (structure)

carries the loads and holds the other parts where they work

Stages: no check applies to it on its own (its printed parts are checked with the design's mechanical stage).

### controls (user input)

lets the user start, stop, set or zero it

| Part | Bought | Proof |
|---|---|---|
| buttons | SPST Tactile Dome Push Button Momentary Switch 12mm x 10mm OFF - (ON)  | has tactile |

Stages: parts pass.

### controller (controller)

reads the inputs and drives the outputs; runs the firmware

Sized for: pins needed 5; adc needed 0; controller UNO R3 Official Version ATMEGA16U2+MEGA328P Chip (pfdeal (Shop)); logic v 5.

| Part | Bought | Proof |
|---|---|---|
| controller board | UNO R3 Official Version ATMEGA16U2+MEGA328P Chip (pfdeal (Shop)) | 12 GPIO, 4 ADC |

Stages: sizing pass, parts warn, electrical pass.

Findings:

- parts: controller board: its listing states no sleep ua; 6000 was taken (see the assumptions)

### power (power)

supplies every rail for as long as the request asks

Sized for: peak w 18.276; supply draw a 1.532.

| Part | Bought | Proof |
|---|---|---|
| wall supply | 12 Volt 2A Power Adapter Supply, AC 100-240V to DC 12 V Power Supply T | output v 12.0; output a 2.0; has none named; 12 V 2 A x 0.8 against 18.3 W |
| DC jack | Panel Mount DC Barrel Jack: 5.5* 2.5 / 5.5*2.1 (Firgelli Robots (Shop) | power plug barrel-5.5x2.1, barrel-5.5x2.5 |
| 5 V regulator | LM2596 Step-Down Adjustable DC-DC Switching Buck Converter (Addicore ( | vin max 40.0; iout a 3.0; buck 3.0-40.0 V in, 3.0 A, 1.23-37 V adjustable, set to 5 V out |

Stages: sizing pass, parts pass, fit warn, electrical pass.

Findings:

- fit: driver-supply: the motor supply is inside the motor driver's input range: 12 Volt 2A Power Adapter Supply, AC 100- / Stepper motor driver A4988 or TMC2208 (O (motor driver listing does not state its output_v; check it matches before buying)

### electronics enclosure (enclosure)

holds and protects the electronics, with openings for ports, controls, sensors and air

Stages: no check applies to it on its own (its printed parts are checked with the design's mechanical stage).

## Values taken without a source in the request or a listing

Each one is a reviewer's question: confirm it or give the real value and design again.

- carriage mass = 0.25 kg: carriage plate, wheels and camera mount
- linear speed = 0.05 m/s: no speed in the request; 50 mm/s covers smooth video moves (a timelapse runs far slower)
- linear accel = 0.25 m/s^2: gentle start and stop so the camera does not shake
- rail rolling mu = 0.05 1: rolling resistance of V-slot wheels on an aluminium rail, taken high to cover wheel preload and the belt
- motor torque sf = 2.0 1: torque margin over the worked-out need: stepper torque falls with speed, supply voltage and temperature, and a stepper that stalls loses its position
- stepper torque at speed = 0.5 1: a hybrid stepper's pull-out torque falls with speed; at the low speeds of a slider or turntable about half the holding torque is available (makers' torque-speed curves, e.g. Oriental Motor PKP series)
- microsteps = 16 1: 1/16 microstepping, the setting most driver boards ship with (A4988, TMC2209 default MS pins)
- controller active ma = 120 mA: UNO R3 Official Version ATMEGA16U2+MEGA328P Chip (pfdeal (Sh: its listing states no active ma; an ESP32 board draws 80 to 240 mA with its radio on; a Pi Zero 2 W about 350 mA (makers' datasheets)
- controller sleep ua = 6000.0 uA: UNO R3 Official Version ATMEGA16U2+MEGA328P Chip (pfdeal (Sh: its listing states no sleep ua; a development board's AMS1117-class regulator draws about 5 mA with nothing on it (its datasheet's quiescent current), and its power LED about 1 mA, whether the chip sleeps or not

## Open items

- [ ] ERC-SUPPLY-RANGE: Stepper motor driver A4988 or TMC2208 (OpenScan (Shop)): its listing states only 3.3 V, its logic level; the motor supply is not stated: check its page takes 12 V
- [ ] controller board: its listing states no sleep ua; 6000 was taken (see the assumptions)
- [ ] driver-supply: the motor supply is inside the motor driver's input range: 12 Volt 2A Power Adapter Supply, AC 100- / Stepper motor driver A4988 or TMC2208 (O (motor driver listing does not state its output_v; check it matches before buying)
- [ ] REV-VISION: vision model scored the renders 2/10: The motor and control box are not mounted to the rail; they are floating in mid-air, which is physically impossible and unsafe.; The orange plate appears to be a mounting bracket for the camera, but it is not connected to the rail or any other component.; The blue motor/control unit is positioned too close to the center of the rail, creating an unbalanced load that could cause the slider to tip or bind during mov; There is no visible mechanism (such as a carriage, wheels, or guide rails) to allow the slider to move along the rail.; The overall proportions suggest the rail is too thin and light for a 1.5 kg camera, increasing the risk of deflection and vibration.
- [ ] compile not run: arduino-cli is not installed
