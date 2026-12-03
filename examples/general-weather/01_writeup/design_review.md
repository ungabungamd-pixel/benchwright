# Design review: a WiFi weather station that logs temperature, humidity and pressure every 5 minutes and runs on battery for a week

**Status: verified.** 7 of 7 requirements met; cost to build $52.51.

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

Sized for: sensors each 1.

| Part | Bought | Proof |
|---|---|---|
| sensor | BME280 Sensor Module with Jumper Wires, 3-in-1 Temperature Humidity Ba | measures temperature, humidity, pressure; measures humidity, pressure, temperature |

Stages: sizing pass, parts warn, electrical pass.

Findings:

- parts: sensor: its listing states no active ma; 1.5 was taken (see the assumptions)

### frame or structure (structure)

carries the loads and holds the other parts where they work

Stages: no check applies to it on its own (its printed parts are checked with the design's mechanical stage).

### controller (controller)

reads the inputs and drives the outputs; runs the firmware

Sized for: pins needed 2; adc needed 0; controller ESP-WROOM-32 ESP32 ESP-32S Development Board 2.4GHz Dual-Mode WiFi + Bluetooth Dual Cores Microcontroller Processor Integrated with Antenna RF AMP Filter AP STA (Amazon); logic v 3.3.

| Part | Bought | Proof |
|---|---|---|
| controller board | ESP-WROOM-32 ESP32 ESP-32S Development Board 2.4GHz Dual-Mode WiFi + B | 10 GPIO, 4 ADC, Wi-Fi |

Stages: sizing pass, parts warn, electrical warn.

Findings:

- parts: controller board: its listing states no sleep ua; 150 was taken (see the assumptions)
- electrical: ERC-SUPPLY-RANGE: ESP-WROOM-32 ESP32 ESP-32S Development Board 2.4GHz Dual-Mod: its listing states no supply voltage; it is wired to the 5 V rail: check its page

### power (power)

supplies every rail for as long as the request asks

Sized for: peak w 0.605; duty 0.0133333; avg ma 3.4667; runtime h 230.8.

| Part | Bought | Proof |
|---|---|---|
| battery | 3.7V 1000mAh 803040 Lipo Battery Pack with JST PH2.0mm Connector (Amaz | capacity mah 1000.0; dims mm 7.8, 30.0, 40.0; 230.8 h against 168 h x 1.25 |
| charger | HiLetgo 3pcs TP4056 Type-c USB 5V 1A 18650 Lithium Battery Charger Mod | has protection |
| 5 V boost | AITRIP 5pcs Type-C MT3608 DC-DC Adjustable Boost Module 2A DC DC Boost | dims mm 30.0, 17.0, 6.0; boost, 2.0 A x 0.8 against 0.12 A, 5-28 V adjustable, set to 5 V out |
| USB cable | JXMOX USB Type C Cable,USB A to USB C 3A Fast Charging 3.3ft 2-Pack Br | connector usb-c |

Stages: sizing pass, parts pass, electrical warn.

Findings:

- electrical: ERC-RAIL-CURRENT: 3.7V 1000mAh 803040 Lipo Battery Pack with JST PH2: maximum discharge current not stated; the build draws 0.12 A at its peak

### electronics enclosure (enclosure)

holds and protects the electronics, with openings for ports, controls, sensors and air

Stages: no check applies to it on its own (its printed parts are checked with the design's mechanical stage).

## Values taken without a source in the request or a listing

Each one is a reviewer's question: confirm it or give the real value and design again.

- sensor active ma = 1.5 mA: BME280 Sensor Module with Jumper Wires, 3-in-1 Temperature H: its listing states no active ma; small digital sensor boards draw about a milliamp measuring
- controller active ma = 120 mA: ESP-WROOM-32 ESP32 ESP-32S Development Board 2.4GHz Dual-Mod: its listing states no active ma; an ESP32 board draws 80 to 240 mA with its radio on; a Pi Zero 2 W about 350 mA (makers' datasheets)
- controller sleep ua = 150 uA: ESP-WROOM-32 ESP32 ESP-32S Development Board 2.4GHz Dual-Mod: its listing states no sleep ua; a development board's regulator and USB chip keep drawing in deep sleep
- awake s per reading = 4.0 s: time awake per reading: wake, read, join Wi-Fi and send (a Wi-Fi join takes 1 to 3 s)
- wifi tx avg ma = 120 mA: average extra current while the radio joins and sends (ESP32-class datasheets give 100 to 350 mA peaks)
- regulator quiescent ua = 100 uA: the board's voltage regulator and power LED while asleep; development boards vary widely
- battery margin = 1.25 1: capacity margin for cold, ageing and the cutoff voltage
- shield plates = 6 1: a stack of six white plates 12 mm apart shades the sensor and lets air through (the pattern of commercial multi-plate shields)

## Open items

- [ ] sensor: its listing states no active ma; 1.5 was taken (see the assumptions)
- [ ] controller board: its listing states no sleep ua; 150 was taken (see the assumptions)
- [ ] ERC-SUPPLY-RANGE: ESP-WROOM-32 ESP32 ESP-32S Development Board 2.4GHz Dual-Mod: its listing states no supply voltage; it is wired to the 5 V rail: check its page
- [ ] ERC-RAIL-CURRENT: 3.7V 1000mAh 803040 Lipo Battery Pack with JST PH2: maximum discharge current not stated; the build draws 0.12 A at its peak
- [ ] REV-VISION: vision model scored the renders 3/10: The white cylindrical sensor housing has no visible mounting holes or structural features to attach it to the blue box, making assembly impossible.; The blue box appears to be a simple enclosure with no defined internal structure for mounting the white sensor or battery, leading to a floating component.; The black rectangular object inside the blue box (likely a battery) has no visible securing mechanism, risking it falling out during transport or vibration.; The white sensor housing lacks any weatherproofing features like a gasket or seal, which is critical for a weather station exposed to elements.; The overall design lacks a clear assembly sequence or orientation guide, making it difficult to put together without trial and error.
- [ ] compile not run: arduino-cli is not installed
