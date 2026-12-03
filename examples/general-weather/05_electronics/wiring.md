# Wiring

Controller: **ESP-WROOM-32 ESP32 ESP-32S Development Board 2.4GHz Dual-Mode WiFi + Bluetooth Dual Cores Microcontroller Processor Integrated with Antenna RF AMP Filter AP STA (Amazon)** (logic at 3.3 V). Pin numbers from: Espressif ESP32-DevKitC V4 user guide, pin layout (GPIO 6-11 are flash; 0, 2, 12, 15 are boot straps).

| Device | Signal | Controller pin | Bus |
|---|---|---|---|
| BME280 3.3V 5V Digital Sensor Temperature Humidity Barometric Pressure Sensor Module I2C SPI 1.8-5V BME280 sensor module (pfdeal (Shop)) | SDA | 21 | I2C (shared) |
| BME280 3.3V 5V Digital Sensor Temperature Humidity Barometric Pressure Sensor Module I2C SPI 1.8-5V BME280 sensor module (pfdeal (Shop)) | SCL | 22 | I2C (shared) |

Every device also takes power and ground: the I2C boards and sensors from the controller's 3V3 pin, 5 V parts (motor driver logic, HX711, LEDs) from 5V or VBUS, and every ground to GND. Keep the motor supply's ground joined to the controller's ground.


## I/O of every part

Read from each part's own data; 'family' or 'not stated' means check that field against the part's page before wiring.

| Part | Bus | Signals | Supply | 3.3 V logic OK | Source |
|---|---|---|---|---|---|
| BME280 3.3V 5V Digital Sensor Temperature Humidity Barometric Pressure Sensor Module I2C SPI 1.8-5V BME280 sensor module (pfdeal (Shop)) | i2c | SDA, SCL | 1.71-3.6 V | yes | interface: part, supply: part |
| ESP-WROOM-32 ESP32 ESP-32S Development Board 2.4GHz Dual-Mode WiFi + Bluetooth Dual Cores Microcontroller Processor Integrated with Antenna RF AMP Filter AP STA (Amazon) | uart | TX, RX | not stated | ? | interface: part, supply: not stated |
| 18650 Battery Holder with Leads (Alpha 3D Lab (Shop)) | - | - | 3.7 V | no | interface: not stated, supply: part |
| HiLetgo 3pcs TP4056 Type-c USB 5V 1A 18650 Lithium Battery Charger Module Charging Board with Dual Protection Functions (Amazon) | - | - | 4.35-6 V | no | interface: not stated, supply: part |
| AITRIP 5pcs Type-C MT3608 DC-DC Adjustable Boost Module 2A DC DC Boost Step up Converter Module 2V-24V to 5V 9V 12V 28V Power Module Booster (Amazon) | - | - | 2-15 V | yes | interface: not stated, supply: part |
| JXMOX USB Type C Cable,USB A to USB C 3A Fast Charging 3.3ft 2-Pack Braided (Amazon) | - | - | not stated | ? | interface: not stated, supply: not stated |

## Power

Rails: 3.3 V, 5 V. Peak draw 0.60 W; average 9.24 mA.
- battery: IMREN 25RS 18650 2500mAh 20A Battery (18650Battery (Shop)) (lasts 216 h at 9.24 mA average)
- battery holder: 18650 Battery Holder with Leads (Alpha 3D Lab (Shop)) (holds the 18650 cell; shipping not stated by the shop: added at checkout)
- charger: HiLetgo 3pcs TP4056 Type-c USB 5V 1A 18650 Lithium Battery Charger Module Charging Board with Dual Protection Functions (Amazon) (charges the cell over USB, with protection)
- 5 V boost: AITRIP 5pcs Type-C MT3608 DC-DC Adjustable Boost Module 2A DC DC Boost Step up Converter Module 2V-24V to 5V 9V 12V 28V Power Module Booster (Amazon) (5 V for the 5 V parts from the 3.7 V cell)
- USB cable: JXMOX USB Type C Cable,USB A to USB C 3A Fast Charging 3.3ft 2-Pack Braided (Amazon) (charges the battery from any USB charger)
