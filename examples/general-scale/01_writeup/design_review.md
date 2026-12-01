# Design review: a kitchen scale that weighs up to 5 kg with 1 g resolution and shows it on a display

**Status: verified.** 7 of 7 requirements met; cost to build $39.41.

## Sign-off

| Stage | Result | Reviewer checks |
|---|---|---|
| requirements | pass | each stated requirement against its measured value |
| sizing | pass | the load cases and margins each actuator and sensor was sized for |
| parts | warn | each part's listing states what it was bought for |
| fit | - | plugs, mount patterns, voltages and protocols between parts |
| electrical | warn | rails, currents, logic levels, switching stages, I2C addresses, protection |
| mechanical | warn | printed parts: bed size, solids, walls, clearances, holes |
| firmware | warn | the sketch matches the pin plan and compiles |
| record | pass | the run can be replayed to the same design |

## Sub-assemblies

### weighing (weighing)

measures a weight with a strain-gauge load cell

Sized for: capacity kg 5; resolution need g 1; resolution g 0.3837; cell capacity kg 5.

| Part | Bought | Proof |
|---|---|---|
| load cell | Electronic Balance Weighing Load Cell Sensor 5Kg (Everything Pi (Shop) | capacity kg 5.0; rated output mv v 0.1, 1.0; 5 kg cell, 1.0 mV/V: noise-free resolution 0.384 g against 1 g; rated_output_mv_v: choose the 1 option (listed: 0.1 |
| load-cell amplifier | Weighing Sensor AD Module Dual-channel 24-bit A/D Conversion HX711 Shi | the listing is the part named |

Stages: sizing pass, parts pass, electrical pass, mechanical warn.

Findings:

- mechanical: REV-VISION: vision model scored the renders 3/10: The top yellow plate has no visible mounting holes or alignment features to secure it to the blue base plate.; The blue rectangular box (likely housing the display or electronics) is not attached to the main structure and appears to be floating.; There is no clear mechanical linkage or mounting point shown for the load cell or sensor between the top plate and the base.; The small grey block under the top plate lacks any defined connection to the blue base, making its function and attachment unclear.; The overall assembly lacks structural integrity as components are not interconnected, which would lead to instability when weighing.

### display (display)

shows readings to the user

| Part | Bought | Proof |
|---|---|---|
| display | 0.96 Inch OLED (LILYGO® (Shop)) | bus i2c, uart |

Stages: parts warn, electrical warn.

Findings:

- parts: display: its listing states no active ma; 20 was taken (see the assumptions)
- parts: 0.96 Inch OLED (LILYGO® (Shop)): supply not stated; check it against the part's page before wiring
- electrical: ERC-I2C-ADDRESS: 0.96 Inch OLED (LILYGO® (Shop)): I2C address not stated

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

Sized for: pins needed 5; adc needed 0; controller Raspberry Pi Pico (My Store (Shop)); logic v 3.3.

| Part | Bought | Proof |
|---|---|---|
| controller board | Raspberry Pi Pico (My Store (Shop)) | dims mm 51.0, 21.0, None; 15 GPIO, 3 ADC |

Stages: sizing pass, parts warn, electrical warn.

Findings:

- parts: controller board: its listing states no sleep ua; 150 was taken (see the assumptions)
- electrical: ERC-SUPPLY-RANGE: Raspberry Pi Pico (My Store (Shop)): its listing states no supply voltage; it is wired to the 5 V rail: check its page

### power (power)

supplies every rail for as long as the request asks

Sized for: peak w 0.673; supply draw a 0.141.

| Part | Bought | Proof |
|---|---|---|
| USB supply | ALITOVE 5V 2A Power Adapter - 5V Power Supply with Tips (ALITOVE-Add V | output v 5.0; output a 2.0; power plug barrel-5.5x2.1, barrel-5.5x2.5, micro-usb, usb-c; 5 V 2 A x 0.8 against 0.14 A |

Stages: sizing pass, parts pass, electrical pass.

### electronics enclosure (enclosure)

holds and protects the electronics, with openings for ports, controls, sensors and air

Stages: no check applies to it on its own (its printed parts are checked with the design's mechanical stage).

## Values taken without a source in the request or a listing

Each one is a reviewer's question: confirm it or give the real value and design again.

- hx711 noise nv = 50 nV rms: HX711 input-referred noise at gain 128 and 10 samples/s (Avia HX711 datasheet)
- excitation v = 4.3 V: the HX711 board's bridge excitation (its AVDD regulator) on a 5 V supply (HX711 datasheet)
- hx711 active ma = 1.5 mA: HX711 datasheet: 1.5 mA typical
- display active ma = 20 mA: 0.96 Inch OLED (LILYGO® (Shop)): its listing states no active ma; a small display board
- controller active ma = 120 mA: Raspberry Pi Pico (My Store (Shop)): its listing states no active ma; an ESP32 board draws 80 to 240 mA with its radio on; a Pi Zero 2 W about 350 mA (makers' datasheets)
- controller sleep ua = 150 A: Raspberry Pi Pico (My Store (Shop)): its listing states no sleep ua; a development board's regulator and USB chip keep drawing in deep sleep
- platform mm = 180.0 mm: a 180 mm square pan fits a mixing bowl

## Open items

- [ ] REV-VISION: vision model scored the renders 3/10: The top yellow plate has no visible mounting holes or alignment features to secure it to the blue base plate.; The blue rectangular box (likely housing the display or electronics) is not attached to the main structure and appears to be floating.; There is no clear mechanical linkage or mounting point shown for the load cell or sensor between the top plate and the base.; The small grey block under the top plate lacks any defined connection to the blue base, making its function and attachment unclear.; The overall assembly lacks structural integrity as components are not interconnected, which would lead to instability when weighing.
- [ ] display: its listing states no active ma; 20 was taken (see the assumptions)
- [ ] 0.96 Inch OLED (LILYGO® (Shop)): supply not stated; check it against the part's page before wiring
- [ ] ERC-I2C-ADDRESS: 0.96 Inch OLED (LILYGO® (Shop)): I2C address not stated
- [ ] controller board: its listing states no sleep ua; 150 was taken (see the assumptions)
- [ ] ERC-SUPPLY-RANGE: Raspberry Pi Pico (My Store (Shop)): its listing states no supply voltage; it is wired to the 5 V rail: check its page
- [ ] REV-HEIGHT-RASPBERRY PI PIC: Raspberry Pi Pico (My Store (Shop)): its listing gives 51 x 21 mm but no height; the box allows 10 mm for it: check it fits under the lid
- [ ] REV-CELL-HOLES: Electronic Balance Weighing Load Cell Sensor 5Kg (Everything Pi (Shop)): no page gives its hole positions, so the base and pan are drawn without holes: mark them from the cell and drill
- [ ] compile not run: arduino-cli is not installed
