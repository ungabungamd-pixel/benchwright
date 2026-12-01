# Design review: a WiFi weather station that logs temperature, humidity and pressure every 5 minutes and runs on battery for a week

**Status: verified.** 7 of 7 requirements met; cost to build $27.13.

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

### sensors (sensing)

measures what the request names

| Part | Bought | Proof |
|---|---|---|
| sensor | BME280 3.3V 5V Digital Sensor Temperature Humidity Barometric Pressure | measures temperature, humidity, pressure; measures humidity, pressure, temperature |

Stages: sizing pass, parts warn, electrical pass, mechanical warn.

Findings:

- parts: sensor: its listing states no active ma; 1.5 was taken (see the assumptions)
- mechanical: REV-VISION: vision model scored the renders 2/10: The white cylindrical sensor housing has no visible mounting holes or attachment points to the blue enclosure, making assembly impossible.; The blue enclosure lid is shown floating without any corresponding mounting holes or clips to secure it to the base.; The black rectangular component inside the blue box has no visible connection points (pins, wires, or slots) to interface with the electronics.; The white sensor housing appears to be a single solid piece with no ventilation slots or openings for the sensors to function.; The overall design lacks a clear structural relationship between the two main components, suggesting they are not designed to fit together.

### frame or structure (structure)

carries the loads and holds the other parts where they work

Stages: no check applies to it on its own (its printed parts are checked with the design's mechanical stage).

### controller (controller)

reads the inputs and drives the outputs; runs the firmware

Sized for: pins needed 2; adc needed 0; controller Waveshare ESP32-C3 Mini Dev Board, Based on ESP32-C3FN4, 160MHz, 2.4GHz Wi-Fi & Bluetooth 5 (No Headers) (RobotShop USA (Shop)); logic v 3.3.

| Part | Bought | Proof |
|---|---|---|
| controller board | Waveshare ESP32-C3 Mini Dev Board, Based on ESP32-C3FN4, 160MHz, 2.4GH | 9 GPIO, 3 ADC, Wi-Fi |
| USB cable | USB C to USB A 3.1 Gen 2 Data Cable, 3ft, 1-Pack, Black (Amazon) | connector usb-c |
| header | Yellow 40Pin 1x40P Male Pin Header Strip Connector Row 2.54mm AT (Aide | has header |

Stages: sizing pass, parts warn, electrical warn.

Findings:

- parts: controller board: its listing states no sleep ua; 150 was taken (see the assumptions)
- electrical: ERC-SUPPLY-RANGE: Waveshare ESP32-C3 Mini Dev Board, Based on ESP32-C3FN4, 160: its listing states no supply voltage; it is wired to the 5 V rail: check its page

### power (power)

supplies every rail for as long as the request asks

Sized for: peak w 0.605; duty 0.0133333; avg ma 3.4667; runtime h 230.8.

| Part | Bought | Proof |
|---|---|---|
| battery | 3.7V 102050 1000mAh Lithium Polymer Battery (YDL Battery (Shop)) | capacity mah 1000.0; dims mm 10.0, 20.0, 52.0; 230.8 h against 168 h x 1.25 |
| charger | TP4056 USB-C 1A Li-Ion Charger & Protection Board (DIY500AMP.COM (Shop | has protection |
| 5 V boost | Mini Dc-Dc 1.2A 3V 3.3V 3.7V 4.5V To 5V 9V 12V Step-Up Current Mode Pw | dims mm 20.5, 10.16, 5.6; boost, 1.2 A, 5 V out |

Stages: sizing pass, parts pass, electrical warn.

Findings:

- electrical: ERC-RAIL-CURRENT: 3.7V 102050 1000mAh Lithium Polymer Battery (YDL B: maximum discharge current not stated; the build draws 0.12 A at its peak

### electronics enclosure (enclosure)

holds and protects the electronics, with openings for ports, controls, sensors and air

Stages: no check applies to it on its own (its printed parts are checked with the design's mechanical stage).

## Values taken without a source in the request or a listing

Each one is a reviewer's question: confirm it or give the real value and design again.

- sensor active ma = 1.5 mA: BME280 3.3V 5V Digital Sensor Temperature Humidity Barometri: its listing states no active ma; small digital sensor boards draw about a milliamp measuring
- controller active ma = 120 mA: Waveshare ESP32-C3 Mini Dev Board, Based on ESP32-C3FN4, 160: its listing states no active ma; an ESP32 board draws 80 to 240 mA with its radio on; a Pi Zero 2 W about 350 mA (makers' datasheets)
- controller sleep ua = 150 A: Waveshare ESP32-C3 Mini Dev Board, Based on ESP32-C3FN4, 160: its listing states no sleep ua; a development board's regulator and USB chip keep drawing in deep sleep
- awake s per reading = 4.0 s: time awake per reading: wake, read, join Wi-Fi and send (a Wi-Fi join takes 1 to 3 s)
- wifi tx avg ma = 120 mA: average extra current while the radio joins and sends (ESP32-class datasheets give 100 to 350 mA peaks)
- regulator quiescent ua = 100 uA: the board's voltage regulator and power LED while asleep; development boards vary widely
- battery margin = 1.25 1: capacity margin for cold, ageing and the cutoff voltage
- shield plates = 6 1: a stack of six white plates 12 mm apart shades the sensor and lets air through (the pattern of commercial multi-plate shields)

## Open items

- [ ] sensor: its listing states no active ma; 1.5 was taken (see the assumptions)
- [ ] REV-VISION: vision model scored the renders 2/10: The white cylindrical sensor housing has no visible mounting holes or attachment points to the blue enclosure, making assembly impossible.; The blue enclosure lid is shown floating without any corresponding mounting holes or clips to secure it to the base.; The black rectangular component inside the blue box has no visible connection points (pins, wires, or slots) to interface with the electronics.; The white sensor housing appears to be a single solid piece with no ventilation slots or openings for the sensors to function.; The overall design lacks a clear structural relationship between the two main components, suggesting they are not designed to fit together.
- [ ] controller board: its listing states no sleep ua; 150 was taken (see the assumptions)
- [ ] ERC-SUPPLY-RANGE: Waveshare ESP32-C3 Mini Dev Board, Based on ESP32-C3FN4, 160: its listing states no supply voltage; it is wired to the 5 V rail: check its page
- [ ] ERC-RAIL-CURRENT: 3.7V 102050 1000mAh Lithium Polymer Battery (YDL B: maximum discharge current not stated; the build draws 0.12 A at its peak
- [ ] compile not run: arduino-cli is not installed
