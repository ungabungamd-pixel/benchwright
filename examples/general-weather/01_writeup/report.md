# Weather station

Request: *a WiFi weather station that logs temperature, humidity and pressure every 5 minutes and runs on battery for a week*

## What came out

- Cost: $43.99, the cheapest design found that does the job (no budget given)
- Requirements: 7 of 7 met
- Checks: 26 of 29 pass
- Calculations: 126 engcalc calculations

## Sub-assemblies

Breakdown checked against: https://en.wikipedia.org/wiki/Weather_station (cache, 2026-12-02).

| Sub-assembly | Block | Why it is there | Source check |
|---|---|---|---|
| sensors | sensing | rules: request words; model agrees | named in source |
| frame or structure | structure | rules: an air-temperature sensor in the open needs a ventilated radiation shield so sunlight does not heat it (WMO No. 8, Part I, Ch. 2); model agrees | not named in the sources read |
| controller | controller | rules: something reads the sensors and drives the motors; model agrees | named in source |
| power | power | rules: the electronics need a supply; model agrees | not named in the sources read |
| electronics enclosure | enclosure | rules: the electronics need a box | named in source |

## Parts and what each does

| Sub-assembly | Part | Chosen | Function | Why this one |
|---|---|---|---|---|
| sensors | sensor | BME280 3.3V 5V Digital Sensor Temperature Humidity Barometric Pressure Sensor Module I2C SPI 1.8-5V BME280 sensor module (pfdeal (Shop)) | the cheapest sensor that covers the quantity, range and accuracy | measures humidity, pressure, temperature; it hangs in the radiation shield, in the air it reads |
| controller | controller board | ESP-WROOM-32 ESP32 ESP-32S Development Board 2.4GHz Dual-Mode WiFi + Bluetooth Dual Cores Microcontroller Processor Integrated with Antenna RF AMP Filter AP STA (Amazon) |  | cheapest board with the pins, buses and radio needed |
| power | battery | IMREN 25RS 18650 2500mAh 20A Battery (18650Battery (Shop)) |  | lasts 216 h at 9.24 mA average |
| power | battery holder | 18650 Battery Holder with Leads (Alpha 3D Lab (Shop)) |  | holds the 18650 cell; shipping not stated by the shop: added at checkout |
| power | charger | HiLetgo 3pcs TP4056 Type-c USB 5V 1A 18650 Lithium Battery Charger Module Charging Board with Dual Protection Functions (Amazon) |  | charges the cell over USB, with protection |
| power | 5 V boost | AITRIP 5pcs Type-C MT3608 DC-DC Adjustable Boost Module 2A DC DC Boost Step up Converter Module 2V-24V to 5V 9V 12V 28V Power Module Booster (Amazon) |  | 5 V for the 5 V parts from the 3.7 V cell |
| power | USB cable | JXMOX USB Type C Cable,USB A to USB C 3A Fast Charging 3.3ft 2-Pack Braided (Amazon) |  | charges the battery from any USB charger |

## Requirements traceability

Every stated requirement is a must-pass rule.

| ID | Requirement | Request words | Rule | Satisfied by | Measured | Result |
|---|---|---|---|---|---|---|
| REQ-INTERVAL | Reading interval | pressure every 5 minutes | <= 300 s | firmware wake interval (06_firmware) | 300.0 s | PASS |
| REQ-RUNTIME | Battery runtime | runs on battery for a week | >= 168 h | battery runtime at the average current | 216.5 h | PASS |
| REQ-BATTERY | Feature: battery | battery | present | battery in the bill | yes | PASS |
| REQ-LOGGING | Feature: logging | logging | present | readings sent over Wi-Fi | yes | PASS |
| REQ-WIFI | Feature: wifi | wifi | present | controller ESP-WROOM-32 ESP32 ESP-32S Development Board 2.4GHz Dual-Mode WiFi + Bluetooth Dual Cores Microcontroller Processor Integrated with Antenna RF AMP Filter AP STA (Amazon) has Wi-Fi | yes | PASS |
| FUNC-SENSORS | Function: sensors | measures what the request names | a part that does it, passing its checks | sensing | BME280 3.3V 5V Digital Sensor Temperature Humidity Barometric Pressure Sensor Module I2C SPI 1.8-5V BME280 sensor module (pfdeal (Shop)) | PASS |
| FUNC-FRAME-OR-STRUCTURE | Function: frame or structure | carries the loads and holds the other parts where they work | printed parts that pass their strength and print checks | structure | printed multi-plate radiation shield (print in white) | PASS |

## Key numbers

- **sensors**: sensors_each = 1
- **controller**: pins_needed = 2, adc_needed = 0, wifi = True, ble = False, controller = ESP-WROOM-32 ESP32 ESP-32S Development Board 2.4GHz Dual-Mode WiFi + Bluetooth Dual Cores Microcontroller Processor Integrated with Antenna RF AMP Filter AP STA (Amazon), logic_v = 3.3
- **power**: peak_w = 0.605, duty = 0.01333, avg_ma = 9.239, runtime_h = 216.5

## Printed parts

| Part | Material | Mass | Bounding box | Thinnest wall (measured) |
|---|---|---|---|---|
| printed enclosure box | PETG | 42 g | 93.8 x 57.8 x 26.4 mm | 2.0 mm |
| printed enclosure lid | PETG | 18 g | 93.8 x 57.8 x 5.4 mm | 2.4 mm |
| printed multi-plate radiation shield (print in white) | PETG | 142 g | 100.5 x 136.3 x 72.3 mm | 1.98 mm |

## Checks

| Check | Result | Detail |
|---|---|---|
| SEL-SENSORS-COVER | pass | sensors: BME280 3.3V 5V Digital Sensor Temperature Humidity Barometric Pressure Sensor Module I2C SPI 1.8-5V BME280 sensor module (pfdeal (Shop)) measure temperature, humidity, pressure |
| SEL-CONTROLLER | pass | ESP-WROOM-32 ESP32 ESP-32S Development Board 2.4GHz Dual-Mode WiFi + Bluetooth Dual Cores Microcontroller Processor Integrated with Antenna RF AMP Filter AP STA (Amazon): 2 GPIO and 0 ADC needed |
| SEL-POWER | pass | IMREN 25RS 18650 2500mAh 20A Battery (18650Battery (Shop)): 216 h at 9.24 mA average (asked 168 h) |
| REV-BED-ENCLOSURE_BOX | pass | printed enclosure box: 93.8 x 57.8 x 26.4 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-ENCLOSURE_BOX | pass | printed enclosure box: 1 solid, valid B-rep |
| REV-WALL-ENCLOSURE_BOX | pass | printed enclosure box: thinnest measured wall 2.00 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-ENCLOSURE_LID | pass | printed enclosure lid: 93.8 x 57.8 x 5.4 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-ENCLOSURE_LID | pass | printed enclosure lid: 1 solid, valid B-rep |
| REV-WALL-ENCLOSURE_LID | pass | printed enclosure lid: thinnest measured wall 2.40 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-RADIATION_SHIELD | pass | printed multi-plate radiation shield (print in white): 100.5 x 136.3 x 72.3 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-RADIATION_SHIELD | pass | printed multi-plate radiation shield (print in white): 1 solid, valid B-rep |
| REV-WALL-RADIATION_SHIELD | pass | printed multi-plate radiation shield (print in white): thinnest measured wall 1.98 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-FIT-BOARDS | pass | every board inside the box has 1 mm or more to the walls and lid |
| REV-HOLES | pass | no board with published mounting holes; boards sit on the floor on foam tape |
| REV-INT | pass | no two placed parts overlap |
| REV-VISION | WARN | vision model scored the renders 2/10: The white cylindrical housing has no visible mounting points or structural integrity; it appears to be a stack of flat rings with no way to be assembled securel; The blue electronics enclosure is completely detached and floating, with no visible mounting brackets, screws, or alignment features for assembly.; The top of the white cylinder has a central hole and four peripheral holes, but there is no corresponding mechanism shown to connect the electronics box to the ; The overall proportions are unbalanced; the sensor housing is excessively tall and narrow relative to the small electronics box, making it awkward to handle and; There is no indication of how the device will be powered or connected to the WiFi network; the battery is inside the box, but there are no visible ports or conn |
| ERC-SUPPLY-RANGE-1 | pass | sensors: BME280 3.3V 5V Digital Sensor Temperature Humidity Barometri: on the 3.3 V rail; its listing states 1.71-3.6 V |
| ERC-SUPPLY-RANGE-2 | WARN | controller: ESP-WROOM-32 ESP32 ESP-32S Development Board 2.4GHz Dual-Mod: its listing states no supply voltage; it is wired to the 5 V rail: check its page |
| ERC-RAIL-CURRENT-3 | pass | power: AITRIP 5pcs Type-C MT3608 DC-DC Adjustable Boost M: 0.12 A on the low rails against 2 A x 0.8 |
| ERC-RAIL-CURRENT-4 | WARN | power: IMREN 25RS 18650 2500mAh 20A Battery (18650Battery: maximum discharge current not stated; the build draws 0.12 A at its peak |
| ERC-PIN-BUDGET-5 | pass | controller: 2 signals, each on its own pin of the ESP-WROOM-32 ESP32 ESP-32S Development B |
| ERC-I2C-ADDRESS-6 | pass | sensors: BME280 3.3V 5V Digital Sensor Temperature Humidity Barometri at 0x76, 0x77 |
| ERC-LITHIUM-PROTECTION-7 | pass | power: IMREN 25RS 18650 2500mAh 20A Battery (18650Battery: its listing states protection |
| ERC-CONNECTOR-CURRENT-8 | pass | power: HiLetgo 3pcs TP4056 Type-c USB 5V 1A 186: usb-c rated 3 A (USB Type-C specification: 3 A with a standard cable (5 A needs an e-marked cable)); the build draws 0.12 A |
| ERC-CONNECTOR-CURRENT-9 | pass | power: AITRIP 5pcs Type-C MT3608 DC-DC Adjustab: usb-c rated 3 A (USB Type-C specification: 3 A with a standard cable (5 A needs an e-marked cable)); the build draws 0.12 A |
| ERC-CONNECTOR-CURRENT-10 | pass | power: JXMOX USB Type C Cable,USB A to USB C 3A: usb-c rated 3 A (USB Type-C specification: 3 A with a standard cable (5 A needs an e-marked cable)); the build draws 0.12 A |
| ERC-WIRE-GAUGE-11 | pass | power: 3.3 V rail, 0.00 A peak: 28 AWG or thicker (chassis wiring ratings (Handbook of Electronic Tables and Formulas; PowerStream wire gauge table, chassis wiring column)) |
| ERC-WIRE-GAUGE-12 | pass | power: 5 V rail, 0.12 A peak: 28 AWG or thicker (chassis wiring ratings (Handbook of Electronic Tables and Formulas; PowerStream wire gauge table, chassis wiring column)) |
| ERC-RUNTIME-13 | pass | power: runtime 216.5 h against 168 h asked |

## Assumptions

Values the request and the catalog did not give, with the reason for each.

| Value | Used | Why |
|---|---|---|
| sensor_active_ma | 1.5 mA | BME280 3.3V 5V Digital Sensor Temperature Humidity Barometri: its listing states no active ma; small digital sensor boards draw about a milliamp measuring |
| controller_active_ma | 120 mA | ESP-WROOM-32 ESP32 ESP-32S Development Board 2.4GHz Dual-Mod: its listing states no active ma; an ESP32 board draws 80 to 240 mA with its radio on; a Pi Zero 2 W about 350 mA (makers' datasheets) |
| controller_sleep_ua | 6000.0 uA | ESP-WROOM-32 ESP32 ESP-32S Development Board 2.4GHz Dual-Mod: its listing states no sleep ua; a development board's AMS1117-class regulator draws about 5 mA with nothing on it (its datasheet's quiescent current), and its power LED about 1 mA, whether the chip sleeps or not |
| awake_s_per_reading | 4.0 s | time awake per reading: wake, read, join Wi-Fi and send (a Wi-Fi join takes 1 to 3 s) |
| wifi_tx_avg_ma | 120 mA | average extra current while the radio joins and sends (ESP32-class datasheets give 100 to 350 mA peaks) |
| regulator_quiescent_ua | 100 uA | the board's voltage regulator and power LED while asleep; development boards vary widely |
| battery_margin | 1.25 1 | capacity margin for cold, ageing and the cutoff voltage |
| shield_plates | 6 1 | a stack of six white plates 12 mm apart shades the sensor and lets air through (the pattern of commercial multi-plate shields) |

## Vision review

Score 2/10. The white cylindrical housing has no visible mounting points or structural integrity; it appears to be a stack of flat rings with no way to be assembled securel; The blue electronics enclosure is completely detached and floating, with no visible mounting brackets, screws, or alignment features for assembly.; The top of the white cylinder has a central hole and four peripheral holes, but there is no corresponding mechanism shown to connect the electronics box to the ; The overall proportions are unbalanced; the sensor housing is excessively tall and narrow relative to the small electronics box, making it awkward to handle and; There is no indication of how the device will be powered or connected to the WiFi network; the battery is inside the box, but there are no visible ports or conn

## How you check it

Every part lists the page its price and size came from, every calculated value names its engcalc calculator (07_calculations/calculations.md) and every requirement above shows what satisfies it. Confirm each part against its own listing before you order.
