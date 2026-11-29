# Kitchen scale

Request: *a kitchen scale that weighs up to 5 kg with 1 g resolution and shows it on a display*

## What came out

- Cost: $57.87, the cheapest design found that does the job (no budget given)
- Not priced (no page gave a price): m4 (any)
- Requirements: 7 of 7 met
- Checks: 21 of 23 pass
- Calculations: 9 engcalc calculations, 1 learned formulas

## Sub-assemblies

Breakdown checked against: https://en.wikipedia.org/wiki/Weighing_scale, https://en.wikipedia.org/wiki/Load_cell (cache, 2026-11-29).

| Sub-assembly | Block | Why it is there | Source check |
|---|---|---|---|
| load cell | weighing | archetype: scale; model agrees | named in source |
| platform and base | structure | archetype: scale | named in source |
| controller | controller | archetype: scale | named in source |
| display | display | archetype: scale; model agrees | named in source |
| tare button | user_input | archetype: scale | named in source |
| power | power | archetype: scale | named in source |
| electronics box | enclosure | archetype: scale | named in source |

## Parts and what each does

| Sub-assembly | Part | Chosen | Function | Why this one |
|---|---|---|---|---|
| load cell | load cell | Strain Gauge Load Cell - 4 Wires - 5 kg (Adafruit #4541) | capacity at or above the heaviest load | smallest cheap cell at or above 5 kg with 1 g resolution |
| load cell | load-cell amplifier | SparkFun Load Cell Amplifier - HX711 (SEN-13879) | reads the bridge with enough resolution | 24-bit bridge ADC for the load cell |
| controller | controller board | Seeed Studio XIAO ESP32C3 |  | cheapest board with the pins, buses and radio needed |
| controller | level shifter | 4-channel I2C-safe Bi-directional Logic Level Converter (Adafruit) |  | 5 V I2C parts on the 3.3 V bus; found by a one-time lookup |
| display | display | DFRobot I2C 16x2 (1602) LCD Display Module (DFR0063) |  | cheapest display that shows a line of readings |
| tare button | buttons | Tactile Button switch (6mm) x 20 pack (Adafruit #367) | one per action | 1 push buttons |
| power | USB supply | Raspberry Pi 15W USB-C Power Supply (5.1 V 3 A) |  | 5 V for everything, into the controller's USB port |

## Requirements traceability

Every stated requirement is a must-pass rule.

| ID | Requirement | Request words | Rule | Satisfied by | Measured | Result |
|---|---|---|---|---|---|---|
| REQ-CAPACITY | Weighing capacity | weighs up to 5 kg | >= 5 kg | load cell rating | 5 kg | PASS |
| REQ-RESOLUTION | Weighing resolution | 1 g resolution | <= 1 g | load cell + amplifier noise-free resolution | 0.3837 g | PASS |
| REQ-DISPLAY | Feature: display | display | present | display module | yes | PASS |
| FUNC-LOAD-CELL | Function: load cell | a strain-gauge bar that bends slightly under the weight; its amplifier turns that into a reading | a part that does it, passing its checks | weighing | Strain Gauge Load Cell - 4 Wires - 5 kg (Adafruit #4541), SparkFun Load Cell Amplifier - HX711 (SEN-13879) | PASS |
| FUNC-PLATFORM-AND-BASE | Function: platform and base | the pan the load sits on and the base, joined only through the load cell | printed parts that pass their strength and print checks | structure | printed scale base, printed weighing pan | PASS |
| FUNC-DISPLAY | Function: display | shows the weight | a part that does it, passing its checks | display | DFRobot I2C 16x2 (1602) LCD Display Module (DFR0063) | PASS |
| FUNC-TARE-BUTTON | Function: tare button | zeroes the scale | a part that does it, passing its checks | user_input | Tactile Button switch (6mm) x 20 pack (Adafruit #367) | PASS |

## Key numbers

- **load cell**: capacity_kg = 5, resolution_need_g = 1, resolution_g = 0.3837, cell_capacity_kg = 5
- **controller**: pins_needed = 5, adc_needed = 0, wifi = False, ble = False, controller = Seeed Studio XIAO ESP32C3, logic_v = 3.3
- **power**: peak_w = 0.407

## Printed parts

| Part | Material | Mass | Bounding box | Thinnest wall (measured) |
|---|---|---|---|---|
| printed enclosure box | PLA | 60 g | 144.8 x 60.8 x 26.4 mm | 2.0 mm |
| printed enclosure lid | PLA | 25 g | 144.8 x 60.8 x 5.4 mm | 2.4 mm |
| printed scale base | PLA | 117 g | 180 x 180 x 10 mm | 3.0 mm |
| printed weighing pan | PLA | 117 g | 180 x 180 x 10 mm | 4.0 mm |

## Checks

| Check | Result | Detail |
|---|---|---|
| SEL-WEIGH-RES | pass | Strain Gauge Load Cell - 4 Wires - 5 kg (Adafruit #4541) with the SparkFun Load Cell Amplifier - HX711 (SEN-13879): 0.384 g noise-free resolution against 1 g |
| SEL-FOUND-LEVEL-SHIFTER | pass | controller: level shifter not in the catalog; found 4-channel I2C-safe Bi-directional Logic Level Converter (Adafruit) at $3.95 (shops (2026-11-29)): name says level shift or level-shift or logic level; name says i2c or bss138 or bi-directional or bidirectional |
| SEL-CONTROLLER | pass | Seeed Studio XIAO ESP32C3: 5 GPIO and 0 ADC needed |
| SEL-POWER | pass | wall supply for 0.4 W peak |
| REV-SIZE-SPARKFUN LOAD CELL | WARN | SparkFun Load Cell Amplifier - HX711 (SEN-13879): no page gave its size, so the box was drawn without it; measure the board and add its size to the catalog |
| STRUCT-PAN | pass | pan: 180 x 4 mm section, 6.9 MPa at 3.31 N*m against 13.0 MPa (39 MPa / 3) |
| REV-CELL-HOLES | pass | Strain Gauge Load Cell - 4 Wires - 5 kg (Adafruit #4541): 4 published holes drawn into the base and pan |
| REV-BED-ENCLOSURE_BOX | pass | printed enclosure box: 144.8 x 60.8 x 26.4 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-ENCLOSURE_BOX | pass | printed enclosure box: 1 solid, valid B-rep |
| REV-WALL-ENCLOSURE_BOX | pass | printed enclosure box: thinnest measured wall 2.00 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-ENCLOSURE_LID | pass | printed enclosure lid: 144.8 x 60.8 x 5.4 mm, fits on a 220 x 220 x 250 mm bed |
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
| REV-VISION | WARN | vision model scored the renders 2/10: The orange top plate has a large, unsupported overhang that will likely warp or break under load.; The blue base plate is significantly larger than the electronics box, creating a massive unsupported overhang on the sides.; The electronics box is floating in the assembly; there are no visible mounting points or structural supports to hold it in place.; The display window on the electronics box is too small and poorly positioned to be readable from a normal user distance.; The overall proportions are unbalanced, with the base being disproportionately large compared to the functional components. |

## Learned formulas used

Formulas engcalc's hand-checked tables do not have, from the learned table (benchwright/design/data/learned_formulas.json). Each passed a units check and a second-source or worked-example check before use.

- **Noise-free resolution of a bridge sensor (load cell) read through an ADC, in the sensor's own units** (`capacity * 6.6 * noise_rms / (sensitivity * excitation)` -> resolution in g): https://www.analog.com/media/en/training-seminars/tutorials/MT-004.pdf; https://www.ti.com/document-viewer/lit/html/SBAS501D/GUID-6F09AA47-4DFB-4AD7-8C74-35B6E675B6F7. Check: pass: the second source's form agrees within 8.67e-14 % at three points across the valid range

## Assumptions

Values the request and the catalog did not give, with the reason for each.

| Value | Used | Why |
|---|---|---|
| platform_mm | 180.0 mm | a 180 mm square pan fits a mixing bowl |

## Vision review

Score 2/10. The orange top plate has a large, unsupported overhang that will likely warp or break under load.; The blue base plate is significantly larger than the electronics box, creating a massive unsupported overhang on the sides.; The electronics box is floating in the assembly; there are no visible mounting points or structural supports to hold it in place.; The display window on the electronics box is too small and poorly positioned to be readable from a normal user distance.; The overall proportions are unbalanced, with the base being disproportionately large compared to the functional components.

## How you check it

Every part lists the page its price and size came from, every calculated value names its engcalc calculator (07_calculations/calculations.md) and every requirement above shows what satisfies it. Confirm each part against its own listing before you order.
