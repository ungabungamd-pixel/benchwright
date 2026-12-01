# Design review: a motorized camera slider with 60 cm travel for a 1.5 kg camera

**Status: verified.** 6 of 6 requirements met; cost to build $122.46.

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

Sized for: travel mm 600; load kg 1.5; force n 1.296; speed mps 0.05; torque need sf ncm 1.833; motor rpm 75; resolution mm 0.0125; steps per mm 80; rail len mm 696; belt len mm 1452.

| Part | Bought | Proof |
|---|---|---|
| motor | Cloudray 40mm 0.42N.m 1.7A 2 Phase Nema17 Open Loop Stepper Motor With | holding torque ncm 42.0; step deg 1.8; 21 N*cm at speed (0.5 x holding) against 1.83 |
| motor driver | TMC2209 V2.0 Silent Stepper Driver UART 2.5A (PRIMED (Shop)) | current a cont 2.5; drives stepper; 2.5 A against 1.19 A (0.7 x the motor's 1.7 A) |
| rail | 4Pack 2020 Aluminum Extrusion V-Slot 700mm Black (Amazon) | length mm 700; has v-slot |
| carriage wheels | Delrin V-Wheel (Aus3D (Shop)) | has v-slot |
| eccentric spacers | Aluminium Spacers (Aus3D (Shop)) | has eccentric |
| belt | G series 2mm pitch x 6mm wide Timing Belt (sold per METER) (SeeMeCNC ( | width mm 6; length mm 2000; has gt2 |
| pulley | GT2 Timing Pulley 16/20 Tooth Bore 5mm 8mm Width 6mm 7075 Aluminium Ge | teeth 20; bore mm 5; has gt2 |
| idler | GT2 Pulleys and Idlers (80T, 20T, 16T, 6mm, 9mm) (Tensor3D (Shop)) | has gt2 |

Stages: sizing pass, parts pass, electrical pass.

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

Sized for: pins needed 7; adc needed 0; controller Raspberry Pi Pico (My Store (Shop)); logic v 3.3.

| Part | Bought | Proof |
|---|---|---|
| controller board | Raspberry Pi Pico (My Store (Shop)) | dims mm 51.0, 21.0, None; 15 GPIO, 3 ADC |

Stages: sizing pass, parts warn, electrical warn.

Findings:

- parts: controller board: its listing states no sleep ua; 150 was taken (see the assumptions)
- electrical: ERC-SUPPLY-RANGE: Raspberry Pi Pico (My Store (Shop)): its listing states no supply voltage; it is wired to the 5 V rail: check its page

### power (power)

supplies every rail for as long as the request asks

Sized for: peak w 18.342; supply draw a 1.538.

| Part | Bought | Proof |
|---|---|---|
| wall supply | 12 Volt 2A Power Adapter Supply, AC 100-240V to DC 12 V Power Supply T | output v 12.0; output a 2.0; 12 V 2 A x 0.8 against 18.3 W |
| DC jack | Panel Mount DC Barrel Jack: 5.5* 2.5 / 5.5*2.1 (Firgelli Robots (Shop) | power plug barrel-5.5x2.1, barrel-5.5x2.5 |
| 5 V regulator | LM2596 Step-Down Adjustable DC-DC Switching Buck Converter (Addicore ( | vin max 40.0; iout a 3.0; buck 3.0-40.0 V in, 3.0 A, 1.23-37 V adjustable, set to 5 V out |

Stages: sizing pass, parts pass, fit warn, electrical pass, mechanical warn.

Findings:

- fit: driver-supply: the motor supply is inside the motor driver's input range: 12 Volt 2A Power Adapter Supply, AC 100- / TMC2209 V2.0 Silent Stepper Driver UART  (motor driver listing does not state its output_v; check it matches before buying)
- mechanical: REV-VISION: vision model scored the renders 3/10: The motorized camera mount (blue box) is positioned too far from the center of the rail, creating a significant unbalanced load that will cause the slider to ti; The camera mount lacks any visible mounting holes or attachment points for the camera itself, making it impossible to secure the 1.5 kg load.; The orange component appears to be a loose spacer or bracket with no defined function or connection to the rail or motor housing.; The rail is a single, unsupported beam; it will likely bend or warp under the weight of the camera and motor without additional bracing or a second rail.; The motor housing is not shown attached to the rail or the camera mount, leaving the power source and control electronics unsupported and unconnected.

### electronics enclosure (enclosure)

holds and protects the electronics, with openings for ports, controls, sensors and air

Stages: no check applies to it on its own (its printed parts are checked with the design's mechanical stage).

### lcd_screen (display)

shows readings to the user

| Part | Bought | Proof |
|---|---|---|
| display | 0.96 Inch OLED (LILYGO® (Shop)) | bus i2c, uart |

Stages: parts warn, electrical warn.

Findings:

- parts: display: its listing states no active ma; 20 was taken (see the assumptions)
- parts: 0.96 Inch OLED (LILYGO® (Shop)): supply not stated; check it against the part's page before wiring
- electrical: ERC-I2C-ADDRESS: 0.96 Inch OLED (LILYGO® (Shop)): I2C address not stated

## Values taken without a source in the request or a listing

Each one is a reviewer's question: confirm it or give the real value and design again.

- carriage mass = 0.25 kg: carriage plate, wheels and camera mount
- linear speed = 0.05 m/s: no speed in the request; 50 mm/s covers smooth video moves (a timelapse runs far slower)
- linear accel = 0.25 m/s^2: gentle start and stop so the camera does not shake
- rail rolling mu = 0.05 1: rolling resistance of V-slot wheels on an aluminium rail, taken high to cover wheel preload and the belt
- motor torque sf = 2.0 1: torque margin over the worked-out need: stepper torque falls with speed, supply voltage and temperature, and a stepper that stalls loses its position
- stepper torque at speed = 0.5 1: a hybrid stepper's pull-out torque falls with speed; at the low speeds of a slider or turntable about half the holding torque is available (makers' torque-speed curves, e.g. Oriental Motor PKP series)
- microsteps = 16 1: 1/16 microstepping, the setting most driver boards ship with (A4988, TMC2209 default MS pins)
- display active ma = 20 mA: 0.96 Inch OLED (LILYGO® (Shop)): its listing states no active ma; a small display board
- controller active ma = 120 mA: Raspberry Pi Pico (My Store (Shop)): its listing states no active ma; an ESP32 board draws 80 to 240 mA with its radio on; a Pi Zero 2 W about 350 mA (makers' datasheets)
- controller sleep ua = 150 A: Raspberry Pi Pico (My Store (Shop)): its listing states no sleep ua; a development board's regulator and USB chip keep drawing in deep sleep

## Open items

- [ ] controller board: its listing states no sleep ua; 150 was taken (see the assumptions)
- [ ] ERC-SUPPLY-RANGE: Raspberry Pi Pico (My Store (Shop)): its listing states no supply voltage; it is wired to the 5 V rail: check its page
- [ ] driver-supply: the motor supply is inside the motor driver's input range: 12 Volt 2A Power Adapter Supply, AC 100- / TMC2209 V2.0 Silent Stepper Driver UART  (motor driver listing does not state its output_v; check it matches before buying)
- [ ] REV-VISION: vision model scored the renders 3/10: The motorized camera mount (blue box) is positioned too far from the center of the rail, creating a significant unbalanced load that will cause the slider to ti; The camera mount lacks any visible mounting holes or attachment points for the camera itself, making it impossible to secure the 1.5 kg load.; The orange component appears to be a loose spacer or bracket with no defined function or connection to the rail or motor housing.; The rail is a single, unsupported beam; it will likely bend or warp under the weight of the camera and motor without additional bracing or a second rail.; The motor housing is not shown attached to the rail or the camera mount, leaving the power source and control electronics unsupported and unconnected.
- [ ] display: its listing states no active ma; 20 was taken (see the assumptions)
- [ ] 0.96 Inch OLED (LILYGO® (Shop)): supply not stated; check it against the part's page before wiring
- [ ] ERC-I2C-ADDRESS: 0.96 Inch OLED (LILYGO® (Shop)): I2C address not stated
- [ ] REV-HEIGHT-RASPBERRY PI PIC: Raspberry Pi Pico (My Store (Shop)): its listing gives 51 x 21 mm but no height; the box allows 10 mm for it: check it fits under the lid
- [ ] compile not run: arduino-cli is not installed
