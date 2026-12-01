# Kitchen scale

Request: *a kitchen scale that weighs up to 5 kg with 1 g resolution and shows it on a display*

## What came out

- Cost: $40.36, the cheapest design found that does the job (no budget given)
- Requirements: 8 of 8 met
- Checks: 28 of 34 pass
- Calculations: 16 engcalc calculations, 1 learned formulas
- Could not ground: load cell noise-free resolution (sensitivity = 0.15 mV/V is outside the formula's valid range 0.3 to 5); load cell noise-free resolution (sensitivity = 0.1 mV/V is outside the formula's valid range 0.3 to 5); load cell noise-free resolution (sensitivity = 0.15 mV/V is outside the formula's valid range 0.3 to 5); load cell noise-free resolution (sensitivity = 0.1 mV/V is outside the formula's valid range 0.3 to 5); load cell noise-free resolution (sensitivity = 0.1 mV/V is outside the formula's valid range 0.3 to 5); load cell noise-free resolution (sensitivity = 0.15 mV/V is outside the formula's valid range 0.3 to 5)

## Sub-assemblies

Breakdown checked against: https://en.wikipedia.org/wiki/Weighing_scale (cache, 2026-12-01).

| Sub-assembly | Block | Why it is there | Source check |
|---|---|---|---|
| weighing | weighing | rules: request words; model agrees | named in source |
| display | display | rules: request words; model agrees | named in source |
| frame or structure | structure | rules: a load cell needs a platform above it and a base below it that carry the load only through the cell; model agrees | named in source |
| controls | user_input | rules: a tare button zeroes the container | named in source |
| controller | controller | rules: something reads the sensors and drives the motors | named in source |
| power | power | rules: the electronics need a supply | named in source |
| electronics enclosure | enclosure | rules: the electronics need a box | named in source |

## Parts and what each does

| Sub-assembly | Part | Chosen | Function | Why this one |
|---|---|---|---|---|
| weighing | load cell | Electronic Balance Weighing Load Cell Sensor 5Kg (Everything Pi (Shop)) | capacity at or above the heaviest load | cheapest cell at or above 5 kg with 1 g resolution |
| weighing | load-cell amplifier | Weighing Sensor AD Module Dual-channel 24-bit A/D Conversion HX711 Shied (DIYMORE (Shop)) | reads the bridge with enough resolution | 24-bit bridge ADC for the load cell |
| display | display | 0.96 Inch OLED (LILYGO® (Shop)) |  | cheapest display that shows a line of readings |
| controls | buttons | SPST Tactile Dome Push Button Momentary Switch 12mm x 10mm OFF - (ON) - (Vetco Electronics (Shop)) | one per action | 1 push buttons |
| controller | controller board | Raspberry Pi Pico (My Store (Shop)) |  | cheapest board with the pins, buses and radio needed |
| controller | USB cable | Yahboom Micro USB data cable 50cm/100cm (Yahboom (Shop)) |  | connects the board to a computer to load the firmware; shipping not stated by the shop: added at checkout |
| power | USB supply | ALITOVE 5V 2A Power Adapter - 5V Power Supply with Tips (ALITOVE-Add Vivid Color to Life (Shop)) |  | 5 V for everything, into the controller's micro-usb port |

## Requirements traceability

Every stated requirement is a must-pass rule.

| ID | Requirement | Request words | Rule | Satisfied by | Measured | Result |
|---|---|---|---|---|---|---|
| REQ-CAPACITY | Weighing capacity | weighs up to 5 kg | >= 5 kg | load cell rating | 5.0 kg | PASS |
| REQ-RESOLUTION | Weighing resolution | 1 g resolution | <= 1 g | load cell + amplifier noise-free resolution | 0.3837 g | PASS |
| REQ-LOAD | Load it carries or holds | 5 kg | >= 5 kg | printed structure sized by beam bending | 5.0 kg | PASS |
| REQ-DISPLAY | Feature: display | display | present | display module | yes | PASS |
| FUNC-WEIGHING | Function: weighing | measures a weight with a strain-gauge load cell | a part that does it, passing its checks | weighing | Electronic Balance Weighing Load Cell Sensor 5Kg (Everything Pi (Shop)), Weighing Sensor AD Module Dual-channel 24-bit A/D Conversion HX711 Shied (DIYMORE (Shop)) | PASS |
| FUNC-DISPLAY | Function: display | shows readings to the user | a part that does it, passing its checks | display | 0.96 Inch OLED (LILYGO® (Shop)) | PASS |
| FUNC-FRAME-OR-STRUCTURE | Function: frame or structure | carries the loads and holds the other parts where they work | printed parts that pass their strength and print checks | structure | printed scale base, printed weighing pan | PASS |
| FUNC-CONTROLS | Function: controls | lets the user start, stop, set or zero it | a part that does it, passing its checks | user_input | SPST Tactile Dome Push Button Momentary Switch 12mm x 10mm OFF - (ON) - (Vetco Electronics (Shop)) | PASS |

## Key numbers

- **weighing**: capacity_kg = 5, resolution_need_g = 1, resolution_g = 0.3837, cell_capacity_kg = 5
- **controller**: pins_needed = 5, adc_needed = 0, wifi = False, ble = False, controller = Raspberry Pi Pico (My Store (Shop)), logic_v = 3.3
- **power**: peak_w = 0.673, supply_draw_a = 0.141

## Printed parts

| Part | Material | Mass | Bounding box | Thinnest wall (measured) |
|---|---|---|---|---|
| printed enclosure box | PLA | 31 g | 77.8 x 42.8 x 26.4 mm | 2.0 mm |
| printed enclosure lid | PLA | 11 g | 77.8 x 42.8 x 5.4 mm | 2.4 mm |
| printed scale base | PLA | 117 g | 180 x 180 x 10 mm | 3.0 mm |
| printed weighing pan | PLA | 117 g | 180 x 180 x 10 mm | 4.0 mm |

## Checks

| Check | Result | Detail |
|---|---|---|
| SEL-WEIGH-RES | pass | Electronic Balance Weighing Load Cell Sensor 5Kg (Everything Pi (Shop)) with the Weighing Sensor AD Module Dual-channel 24-bit A/D Conversion HX711 Shied (DIYMORE (Shop)): 0.384 g noise-free resolution against 1 g |
| IO-0-96-INCH-OLED-LILYGO- | WARN | 0.96 Inch OLED (LILYGO® (Shop)): supply not stated; check it against the part's page before wiring |
| SEL-CONTROLLER | pass | Raspberry Pi Pico (My Store (Shop)): 5 GPIO and 0 ADC needed |
| SEL-POWER | pass | wall supply for 0.7 W peak |
| REV-HEIGHT-RASPBERRY PI PIC | WARN | Raspberry Pi Pico (My Store (Shop)): its listing gives 51 x 21 mm but no height; the box allows 10 mm for it: check it fits under the lid |
| STRUCT-PAN | pass | pan: 180 x 4 mm section, 6.9 MPa at 3.31 N*m against 13.0 MPa (39 MPa / 3) |
| REV-CELL-HOLES | WARN | Electronic Balance Weighing Load Cell Sensor 5Kg (Everything Pi (Shop)): no page gives its hole positions, so the base and pan are drawn without holes: mark them from the cell and drill |
| REV-BED-ENCLOSURE_BOX | pass | printed enclosure box: 77.8 x 42.8 x 26.4 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-ENCLOSURE_BOX | pass | printed enclosure box: 1 solid, valid B-rep |
| REV-WALL-ENCLOSURE_BOX | pass | printed enclosure box: thinnest measured wall 2.00 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-ENCLOSURE_LID | pass | printed enclosure lid: 77.8 x 42.8 x 5.4 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-ENCLOSURE_LID | pass | printed enclosure lid: 1 solid, valid B-rep |
| REV-WALL-ENCLOSURE_LID | pass | printed enclosure lid: thinnest measured wall 2.40 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-SCALE_BASE | pass | printed scale base: 180 x 180 x 10 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-SCALE_BASE | pass | printed scale base: 1 solid, valid B-rep |
| REV-WALL-SCALE_BASE | pass | printed scale base: thinnest measured wall 3.00 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-SCALE_PAN | pass | printed weighing pan: 180 x 180 x 10 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-SCALE_PAN | pass | printed weighing pan: 1 solid, valid B-rep |
| REV-WALL-SCALE_PAN | pass | printed weighing pan: thinnest measured wall 4.00 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-FIT-BOARDS | pass | every board inside the box has 1 mm or more to the walls and lid |
| REV-HOLES | pass | no board with published mounting holes; boards sit on the floor on foam tape |
| REV-INT | pass | no two placed parts overlap |
| REV-VISION | WARN | vision model scored the renders 3/10: The orange top plate has a large, unsupported overhang that will likely warp or break under its own weight.; The blue electronics box is positioned too far from the center of the base, creating a significant imbalance and risk of tipping.; The grey sensor module appears to be floating without any visible mounting holes or structural support.; The blue intermediate plate is too thin and small to effectively distribute the load from the top plate to the base.; The overall design lacks a central mounting point or structural spine to hold the components together securely. |
| ERC-SUPPLY-RANGE-1 | pass | weighing: Weighing Sensor AD Module Dual-channel 24-bit A/D Conversion: on the 5 V rail; its listing states 2.6-5.5 V |
| ERC-SUPPLY-RANGE-2 | pass | display: 0.96 Inch OLED (LILYGO® (Shop)): on the 3.3 V rail; its listing states 3.3 V |
| ERC-SUPPLY-RANGE-3 | WARN | controller: Raspberry Pi Pico (My Store (Shop)): its listing states no supply voltage; it is wired to the 5 V rail: check its page |
| ERC-RAIL-CURRENT-4 | pass | power: ALITOVE 5V 2A Power Adapter - 5V Power Supply with: 0.14 A peak against 2 A x 0.8 |
| ERC-PIN-BUDGET-5 | pass | controller: 4 signals, each on its own pin of the Raspberry Pi Pico (My Store (Shop)) |
| ERC-I2C-ADDRESS-6 | WARN | display: 0.96 Inch OLED (LILYGO® (Shop)): I2C address not stated |
| ERC-CONNECTOR-CURRENT-7 | pass | power: ALITOVE 5V 2A Power Adapter - 5V Power S: usb-c rated 3 A (USB Type-C specification: 3 A with a standard cable (5 A needs an e-marked cable)); the build draws 0.14 A |
| ERC-CONNECTOR-CURRENT-8 | pass | power: ALITOVE 5V 2A Power Adapter - 5V Power S: micro-usb rated 1.8 A (USB Battery Charging 1.2: 1.8 A on a micro-B connector); the build draws 0.14 A |
| ERC-CONNECTOR-CURRENT-9 | pass | power: ALITOVE 5V 2A Power Adapter - 5V Power S: barrel-5.5x2.1 rated 2.5 A (CUI PJ-002A 5.5 x 2.1 mm DC jack: 2.5 A rated); the build draws 0.14 A |
| ERC-WIRE-GAUGE-10 | pass | power: 3.3 V rail, 0.02 A peak: 28 AWG or thicker (chassis wiring ratings (Handbook of Electronic Tables and Formulas; PowerStream wire gauge table, chassis wiring column)) |
| ERC-WIRE-GAUGE-11 | pass | power: 5 V rail, 0.12 A peak: 28 AWG or thicker (chassis wiring ratings (Handbook of Electronic Tables and Formulas; PowerStream wire gauge table, chassis wiring column)) |

## Learned formulas used

Formulas engcalc's hand-checked tables do not have, from the learned table (benchwright/design/data/learned_formulas.json). Each passed a units check and a second-source or worked-example check before use.

- **Noise-free resolution of a bridge sensor (load cell) read through an ADC, in the sensor's own units** (`capacity * 6.6 * noise_rms / (sensitivity * excitation)` -> resolution in g): https://www.analog.com/media/en/training-seminars/tutorials/MT-004.pdf; https://www.ti.com/document-viewer/lit/html/SBAS501D/GUID-6F09AA47-4DFB-4AD7-8C74-35B6E675B6F7. Check: pass: the second source's form agrees within 8.67e-14 % at three points across the valid range

## Assumptions

Values the request and the catalog did not give, with the reason for each.

| Value | Used | Why |
|---|---|---|
| hx711_noise_nv | 50 nV rms | HX711 input-referred noise at gain 128 and 10 samples/s (Avia HX711 datasheet) |
| excitation_v | 4.3 V | the HX711 board's bridge excitation (its AVDD regulator) on a 5 V supply (HX711 datasheet) |
| hx711_active_ma | 1.5 mA | HX711 datasheet: 1.5 mA typical |
| display_active_ma | 20 mA | 0.96 Inch OLED (LILYGO® (Shop)): its listing states no active ma; a small display board |
| controller_active_ma | 120 mA | Raspberry Pi Pico (My Store (Shop)): its listing states no active ma; an ESP32 board draws 80 to 240 mA with its radio on; a Pi Zero 2 W about 350 mA (makers' datasheets) |
| controller_sleep_ua | 150 A | Raspberry Pi Pico (My Store (Shop)): its listing states no sleep ua; a development board's regulator and USB chip keep drawing in deep sleep |
| platform_mm | 180.0 mm | a 180 mm square pan fits a mixing bowl |

## Vision review

Score 3/10. The orange top plate has a large, unsupported overhang that will likely warp or break under its own weight.; The blue electronics box is positioned too far from the center of the base, creating a significant imbalance and risk of tipping.; The grey sensor module appears to be floating without any visible mounting holes or structural support.; The blue intermediate plate is too thin and small to effectively distribute the load from the top plate to the base.; The overall design lacks a central mounting point or structural spine to hold the components together securely.

## How you check it

Every part lists the page its price and size came from, every calculated value names its engcalc calculator (07_calculations/calculations.md) and every requirement above shows what satisfies it. Confirm each part against its own listing before you order.
