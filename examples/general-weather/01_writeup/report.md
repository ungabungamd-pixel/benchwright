# WiFi weather station

Request: *a WiFi weather station that logs temperature, humidity and pressure every 5 minutes and runs on battery for a week*

## What came out

- Cost: $59.02, the cheapest design found that does the job (no budget given)
- Requirements: 7 of 7 met
- Checks: 15 of 16 pass
- Calculations: 7 engcalc calculations

## Sub-assemblies

Breakdown checked against: https://en.wikipedia.org/wiki/Weather_station, https://en.wikipedia.org/wiki/Stevenson_screen (cache, 2026-11-29).

| Sub-assembly | Block | Why it is there | Source check |
|---|---|---|---|
| sensors | sensing | archetype: weather station; model agrees | named in source |
| radiation shield | structure | archetype: weather station; model agrees | named in source |
| controller | controller | archetype: weather station; model agrees | named in source |
| power | power | archetype: weather station; model agrees | named in source |
| electronics box | enclosure | archetype: weather station | named in source |

## Parts and what each does

| Sub-assembly | Part | Chosen | Function | Why this one |
|---|---|---|---|---|
| sensors | sensor | Adafruit BME280 Temp/Humidity/Pressure Breakout - STEMMA QT (#2652) | the cheapest sensor that covers the quantity, range and accuracy | part of the cheapest set that covers the quantities; this one: humidity, pressure, temperature; it hangs in the radiation shield, in the air it reads |
| controller | controller board | Seeed Studio XIAO ESP32C3 |  | cheapest board with the pins, buses and radio needed |
| power | battery | Adafruit Lithium Ion Polymer Battery 3.7 V 1200 mAh (#258) |  | lasts 350 h at 2.74 mA average |
| power | charger | Adafruit Micro-Lipo Charger for LiPoly, USB Type-C (#4410) |  | charges the cell over USB, with protection |
| power | 5 V boost | Pololu 5V Step-Up Voltage Regulator U3V40F5 (#4012) |  | 5 V for the 5 V parts from the 3.7 V cell |

## Requirements traceability

Every stated requirement is a must-pass rule.

| ID | Requirement | Request words | Rule | Satisfied by | Measured | Result |
|---|---|---|---|---|---|---|
| REQ-INTERVAL | Reading interval | pressure every 5 minutes | <= 300 s | firmware wake interval (06_firmware) | 300.0 s | PASS |
| REQ-RUNTIME | Battery runtime | runs on battery for a week | >= 168 h | battery runtime at the average current | 350.1 h | PASS |
| REQ-BATTERY | Feature: battery | battery | present | battery in the bill | yes | PASS |
| REQ-LOGGING | Feature: logging | logging | present | readings sent over Wi-Fi | yes | PASS |
| REQ-WIFI | Feature: wifi | wifi | present | controller Seeed Studio XIAO ESP32C3 has Wi-Fi | yes | PASS |
| FUNC-SENSORS | Function: sensors | measure the weather values the request names | a part that does it, passing its checks | sensing | Adafruit BME280 Temp/Humidity/Pressure Breakout - STEMMA QT (#2652) | PASS |
| FUNC-RADIATION-SHIELD | Function: radiation shield | keeps sun and rain off the sensor while air flows past it, so it reads air temperature | printed parts that pass their strength and print checks | structure | printed multi-plate radiation shield (print in white) | PASS |

## Key numbers

- **controller**: pins_needed = 2, adc_needed = 0, wifi = True, ble = False, controller = Seeed Studio XIAO ESP32C3, logic_v = 3.3
- **power**: peak_w = 0.375, duty = 0.01333, avg_ma = 2.742, runtime_h = 350.1

## Printed parts

| Part | Material | Mass | Bounding box | Thinnest wall (measured) |
|---|---|---|---|---|
| printed enclosure box | PETG | 45 g | 95 x 65.8 x 26.4 mm | 2.0 mm |
| printed enclosure lid | PETG | 20 g | 95 x 65.8 x 5.4 mm | 2.4 mm |
| printed multi-plate radiation shield (print in white) | PETG | 142 g | 100.5 x 136.3 x 72.3 mm | 1.98 mm |

## Checks

| Check | Result | Detail |
|---|---|---|
| SEL-SENSORS-COVER | pass | sensors: Adafruit BME280 Temp/Humidity/Pressure Breakout - STEMMA QT (#2652) measure temperature, humidity, pressure |
| SEL-CONTROLLER | pass | Seeed Studio XIAO ESP32C3: 2 GPIO and 0 ADC needed |
| SEL-POWER | pass | Adafruit Lithium Ion Polymer Battery 3.7 V 1200 mAh (#258): 350 h at 2.74 mA average (asked 168 h) |
| REV-BED-ENCLOSURE_BOX | pass | printed enclosure box: 95 x 65.8 x 26.4 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-ENCLOSURE_BOX | pass | printed enclosure box: 1 solid, valid B-rep |
| REV-WALL-ENCLOSURE_BOX | pass | printed enclosure box: thinnest measured wall 2.00 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-ENCLOSURE_LID | pass | printed enclosure lid: 95 x 65.8 x 5.4 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-ENCLOSURE_LID | pass | printed enclosure lid: 1 solid, valid B-rep |
| REV-WALL-ENCLOSURE_LID | pass | printed enclosure lid: thinnest measured wall 2.40 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-RADIATION_SHIELD | pass | printed multi-plate radiation shield (print in white): 100.5 x 136.3 x 72.3 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-RADIATION_SHIELD | pass | printed multi-plate radiation shield (print in white): 1 solid, valid B-rep |
| REV-WALL-RADIATION_SHIELD | pass | printed multi-plate radiation shield (print in white): thinnest measured wall 1.98 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-FIT-BOARDS | pass | every board inside the box has 1 mm or more to the walls and lid |
| REV-HOLES | pass | no board with published mounting holes; boards sit on the floor on foam tape |
| REV-INT | pass | no two placed parts overlap |
| REV-VISION | WARN | vision model scored the renders 3/10: The cylindrical sensor housing lacks a defined top cap or mounting interface, making it impossible to seal or attach the electronics.; The blue enclosure has no visible mounting points, screws, or alignment features for the cylindrical unit.; The internal layout of the blue box shows components with no clear separation or standoff spacing, risking short circuits.; The green component (likely a battery) is placed directly on top of other components without any protective housing or thermal management.; The overall design lacks a clear assembly sequence, as the parts do not interlock or fit together in a logical manner. |

## Assumptions

Values the request and the catalog did not give, with the reason for each.

| Value | Used | Why |
|---|---|---|
| awake_s_per_reading | 4.0 s | time awake per reading: wake, read, join Wi-Fi and send (a Wi-Fi join takes 1 to 3 s) |
| wifi_tx_avg_ma | 120 mA | average extra current while the radio joins and sends (ESP32-class datasheets give 100 to 350 mA peaks) |
| regulator_quiescent_ua | 100 uA | the board's voltage regulator and power LED while asleep; development boards vary widely |
| battery_margin | 1.25 1 | capacity margin for cold, ageing and the cutoff voltage |
| shield_plates | 6 1 | a stack of six white plates 12 mm apart shades the sensor and lets air through (the pattern of commercial multi-plate shields) |

## Vision review

Score 3/10. The cylindrical sensor housing lacks a defined top cap or mounting interface, making it impossible to seal or attach the electronics.; The blue enclosure has no visible mounting points, screws, or alignment features for the cylindrical unit.; The internal layout of the blue box shows components with no clear separation or standoff spacing, risking short circuits.; The green component (likely a battery) is placed directly on top of other components without any protective housing or thermal management.; The overall design lacks a clear assembly sequence, as the parts do not interlock or fit together in a logical manner.

## How you check it

Every part lists the page its price and size came from, every calculated value names its engcalc calculator (07_calculations/calculations.md) and every requirement above shows what satisfies it. Confirm each part against its own listing before you order.
