# WiFi weather station

Request: *a WiFi weather station that logs temperature, humidity and pressure every 5 minutes and runs on battery for a week*

## What came out

- Cost: $27.13, the cheapest design found that does the job (no budget given)
- Requirements: 7 of 7 met
- Checks: 25 of 28 pass
- Calculations: 142 engcalc calculations

## Sub-assemblies

Breakdown checked against: https://en.wikipedia.org/wiki/Mirae_%28Wi-Fi%29 (cache, 2026-12-01).

| Sub-assembly | Block | Why it is there | Source check |
|---|---|---|---|
| sensors | sensing | rules: request words; model agrees | not named in the sources read |
| frame or structure | structure | rules: an air-temperature sensor in the open needs a ventilated radiation shield so sunlight does not heat it (WMO No. 8, Part I, Ch. 2); model agrees | not named in the sources read |
| controller | controller | rules: something reads the sensors and drives the motors; model agrees | not named in the sources read |
| power | power | rules: the electronics need a supply; model agrees | not named in the sources read |
| electronics enclosure | enclosure | rules: the electronics need a box; model agrees | not named in the sources read |

## Parts and what each does

| Sub-assembly | Part | Chosen | Function | Why this one |
|---|---|---|---|---|
| sensors | sensor | BME280 3.3V 5V Digital Sensor Temperature Humidity Barometric Pressure Sensor Module I2C SPI 1.8-5V BME280 sensor module (pfdeal (Shop)) | the cheapest sensor that covers the quantity, range and accuracy | measures humidity, pressure, temperature; it hangs in the radiation shield, in the air it reads |
| controller | controller board | Waveshare ESP32-C3 Mini Dev Board, Based on ESP32-C3FN4, 160MHz, 2.4GHz Wi-Fi & Bluetooth 5 (No Headers) (RobotShop USA (Shop)) |  | cheapest board with the pins, buses and radio needed |
| controller | USB cable | USB C to USB A 3.1 Gen 2 Data Cable, 3ft, 1-Pack, Black (Amazon) |  | connects the board to a computer to load the firmware |
| controller | header | Yellow 40Pin 1x40P Male Pin Header Strip Connector Row 2.54mm AT (Aideepen (Shop)) |  | the board is sold without its pins: solder these on so wires plug in; shipping not stated by the shop: added at checkout |
| power | battery | 3.7V 102050 1000mAh Lithium Polymer Battery (YDL Battery (Shop)) |  | lasts 231 h at 3.47 mA average |
| power | charger | TP4056 USB-C 1A Li-Ion Charger & Protection Board (DIY500AMP.COM (Shop)) |  | charges the cell over USB, with protection |
| power | 5 V boost | Mini Dc-Dc 1.2A 3V 3.3V 3.7V 4.5V To 5V 9V 12V Step-Up Current Mode Pwm Converter Dc Voltage Inverter (Eletechsup Ready Stock Factory Store 6-10days to Worldwide (Shop)) |  | 5 V for the 5 V parts from the 3.7 V cell |

## Requirements traceability

Every stated requirement is a must-pass rule.

| ID | Requirement | Request words | Rule | Satisfied by | Measured | Result |
|---|---|---|---|---|---|---|
| REQ-INTERVAL | Reading interval | pressure every 5 minutes | <= 300 s | firmware wake interval (06_firmware) | 300.0 s | PASS |
| REQ-RUNTIME | Battery runtime | runs on battery for a week | >= 168 h | battery runtime at the average current | 230.8 h | PASS |
| REQ-BATTERY | Feature: battery | battery | present | battery in the bill | yes | PASS |
| REQ-LOGGING | Feature: logging | logging | present | readings sent over Wi-Fi | yes | PASS |
| REQ-WIFI | Feature: wifi | wifi | present | controller Waveshare ESP32-C3 Mini Dev Board, Based on ESP32-C3FN4, 160MHz, 2.4GHz Wi-Fi & Bluetooth 5 (No Headers) (RobotShop USA (Shop)) has Wi-Fi | yes | PASS |
| FUNC-SENSORS | Function: sensors | measures what the request names | a part that does it, passing its checks | sensing | BME280 3.3V 5V Digital Sensor Temperature Humidity Barometric Pressure Sensor Module I2C SPI 1.8-5V BME280 sensor module (pfdeal (Shop)) | PASS |
| FUNC-FRAME-OR-STRUCTURE | Function: frame or structure | carries the loads and holds the other parts where they work | printed parts that pass their strength and print checks | structure | printed multi-plate radiation shield (print in white) | PASS |

## Key numbers

- **controller**: pins_needed = 2, adc_needed = 0, wifi = True, ble = False, controller = Waveshare ESP32-C3 Mini Dev Board, Based on ESP32-C3FN4, 160MHz, 2.4GHz Wi-Fi & Bluetooth 5 (No Headers) (RobotShop USA (Shop)), logic_v = 3.3
- **power**: peak_w = 0.605, duty = 0.01333, avg_ma = 3.467, runtime_h = 230.8

## Printed parts

| Part | Material | Mass | Bounding box | Thinnest wall (measured) |
|---|---|---|---|---|
| printed enclosure box | PETG | 64 g | 71.3 x 42.8 x 68.4 mm | 2.0 mm |
| printed enclosure lid | PETG | 10 g | 71.3 x 42.8 x 5.4 mm | 2.4 mm |
| printed multi-plate radiation shield (print in white) | PETG | 142 g | 100.5 x 136.3 x 72.3 mm | 1.98 mm |

## Checks

| Check | Result | Detail |
|---|---|---|
| SEL-SENSORS-COVER | pass | sensors: BME280 3.3V 5V Digital Sensor Temperature Humidity Barometric Pressure Sensor Module I2C SPI 1.8-5V BME280 sensor module (pfdeal (Shop)) measure temperature, humidity, pressure |
| SEL-CONTROLLER | pass | Waveshare ESP32-C3 Mini Dev Board, Based on ESP32-C3FN4, 160MHz, 2.4GHz Wi-Fi & Bluetooth 5 (No Headers) (RobotShop USA (Shop)): 2 GPIO and 0 ADC needed |
| SEL-POWER | pass | 3.7V 102050 1000mAh Lithium Polymer Battery (YDL Battery (Shop)): 231 h at 3.47 mA average (asked 168 h) |
| REV-BED-ENCLOSURE_BOX | pass | printed enclosure box: 71.3 x 42.8 x 68.4 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-ENCLOSURE_BOX | pass | printed enclosure box: 1 solid, valid B-rep |
| REV-WALL-ENCLOSURE_BOX | pass | printed enclosure box: thinnest measured wall 2.00 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-ENCLOSURE_LID | pass | printed enclosure lid: 71.3 x 42.8 x 5.4 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-ENCLOSURE_LID | pass | printed enclosure lid: 1 solid, valid B-rep |
| REV-WALL-ENCLOSURE_LID | pass | printed enclosure lid: thinnest measured wall 2.40 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-RADIATION_SHIELD | pass | printed multi-plate radiation shield (print in white): 100.5 x 136.3 x 72.3 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-RADIATION_SHIELD | pass | printed multi-plate radiation shield (print in white): 1 solid, valid B-rep |
| REV-WALL-RADIATION_SHIELD | pass | printed multi-plate radiation shield (print in white): thinnest measured wall 1.98 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-FIT-BOARDS | pass | every board inside the box has 1 mm or more to the walls and lid |
| REV-HOLES | pass | no board with published mounting holes; boards sit on the floor on foam tape |
| REV-INT | pass | no two placed parts overlap |
| REV-VISION | WARN | vision model scored the renders 2/10: The white cylindrical sensor housing has no visible mounting holes or attachment points to the blue enclosure, making assembly impossible.; The blue enclosure lid is shown floating without any corresponding mounting holes or clips to secure it to the base.; The black rectangular component inside the blue box has no visible connection points (pins, wires, or slots) to interface with the electronics.; The white sensor housing appears to be a single solid piece with no ventilation slots or openings for the sensors to function.; The overall design lacks a clear structural relationship between the two main components, suggesting they are not designed to fit together. |
| ERC-SUPPLY-RANGE-1 | pass | sensors: BME280 3.3V 5V Digital Sensor Temperature Humidity Barometri: on the 3.3 V rail; its listing states 1.71-3.6 V |
| ERC-SUPPLY-RANGE-2 | WARN | controller: Waveshare ESP32-C3 Mini Dev Board, Based on ESP32-C3FN4, 160: its listing states no supply voltage; it is wired to the 5 V rail: check its page |
| ERC-RAIL-CURRENT-3 | pass | power: Mini Dc-Dc 1.2A 3V 3.3V 3.7V 4.5V To 5V 9V 12V Ste: 0.12 A on the low rails against 1.2 A x 0.8 |
| ERC-RAIL-CURRENT-4 | WARN | power: 3.7V 102050 1000mAh Lithium Polymer Battery (YDL B: maximum discharge current not stated; the build draws 0.12 A at its peak |
| ERC-PIN-BUDGET-5 | pass | controller: 2 signals, each on its own pin of the Waveshare ESP32-C3 Mini Dev Board, Based |
| ERC-I2C-ADDRESS-6 | pass | sensors: BME280 3.3V 5V Digital Sensor Temperature Humidity Barometri at 0x76, 0x77 |
| ERC-LITHIUM-PROTECTION-7 | pass | power: 3.7V 102050 1000mAh Lithium Polymer Battery (YDL B: the charger board's listing states protection |
| ERC-CONNECTOR-CURRENT-8 | pass | power: TP4056 USB-C 1A Li-Ion Charger & Protect: usb-c rated 3 A (USB Type-C specification: 3 A with a standard cable (5 A needs an e-marked cable)); the build draws 0.12 A |
| ERC-CONNECTOR-CURRENT-9 | pass | power: Mini Dc-Dc 1.2A 3V 3.3V 3.7V 4.5V To 5V : dupont rated 3 A (2.54 mm crimp housings (Molex KK 254 / dupont style): 3 A per contact); the build draws 0.12 A |
| ERC-WIRE-GAUGE-10 | pass | power: 3.3 V rail, 0.00 A peak: 28 AWG or thicker (chassis wiring ratings (Handbook of Electronic Tables and Formulas; PowerStream wire gauge table, chassis wiring column)) |
| ERC-WIRE-GAUGE-11 | pass | power: 5 V rail, 0.12 A peak: 28 AWG or thicker (chassis wiring ratings (Handbook of Electronic Tables and Formulas; PowerStream wire gauge table, chassis wiring column)) |
| ERC-RUNTIME-12 | pass | power: runtime 230.8 h against 168 h asked |

## Assumptions

Values the request and the catalog did not give, with the reason for each.

| Value | Used | Why |
|---|---|---|
| sensor_active_ma | 1.5 mA | BME280 3.3V 5V Digital Sensor Temperature Humidity Barometri: its listing states no active ma; small digital sensor boards draw about a milliamp measuring |
| controller_active_ma | 120 mA | Waveshare ESP32-C3 Mini Dev Board, Based on ESP32-C3FN4, 160: its listing states no active ma; an ESP32 board draws 80 to 240 mA with its radio on; a Pi Zero 2 W about 350 mA (makers' datasheets) |
| controller_sleep_ua | 150 A | Waveshare ESP32-C3 Mini Dev Board, Based on ESP32-C3FN4, 160: its listing states no sleep ua; a development board's regulator and USB chip keep drawing in deep sleep |
| awake_s_per_reading | 4.0 s | time awake per reading: wake, read, join Wi-Fi and send (a Wi-Fi join takes 1 to 3 s) |
| wifi_tx_avg_ma | 120 mA | average extra current while the radio joins and sends (ESP32-class datasheets give 100 to 350 mA peaks) |
| regulator_quiescent_ua | 100 uA | the board's voltage regulator and power LED while asleep; development boards vary widely |
| battery_margin | 1.25 1 | capacity margin for cold, ageing and the cutoff voltage |
| shield_plates | 6 1 | a stack of six white plates 12 mm apart shades the sensor and lets air through (the pattern of commercial multi-plate shields) |

## Vision review

Score 2/10. The white cylindrical sensor housing has no visible mounting holes or attachment points to the blue enclosure, making assembly impossible.; The blue enclosure lid is shown floating without any corresponding mounting holes or clips to secure it to the base.; The black rectangular component inside the blue box has no visible connection points (pins, wires, or slots) to interface with the electronics.; The white sensor housing appears to be a single solid piece with no ventilation slots or openings for the sensors to function.; The overall design lacks a clear structural relationship between the two main components, suggesting they are not designed to fit together.

## How you check it

Every part lists the page its price and size came from, every calculated value names its engcalc calculator (07_calculations/calculations.md) and every requirement above shows what satisfies it. Confirm each part against its own listing before you order.
