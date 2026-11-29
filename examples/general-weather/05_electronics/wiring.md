# Wiring

Controller: **Seeed Studio XIAO ESP32C3** (logic at 3.3 V). Pin numbers from: Seeed Studio XIAO ESP32C3 wiki, pinout.

| Device | Signal | Controller pin | Bus |
|---|---|---|---|
| Adafruit BME280 Temp/Humidity/Pressure Breakout - STEMMA QT (#2652) | SDA | D4 | I2C (shared) |
| Adafruit BME280 Temp/Humidity/Pressure Breakout - STEMMA QT (#2652) | SCL | D5 | I2C (shared) |

Every device also takes power and ground: the I2C boards and sensors from the controller's 3V3 pin, 5 V parts (motor driver logic, HX711, LEDs) from 5V or VBUS, and every ground to GND. Keep the motor supply's ground joined to the controller's ground.


## I/O of every part

Read from each part's own data; 'family' or 'not stated' means check that field against the part's page before wiring.

| Part | Bus | Signals | Supply | 3.3 V logic OK | Source |
|---|---|---|---|---|---|
| Adafruit BME280 Temp/Humidity/Pressure Breakout - STEMMA QT (#2652) | i2c | SDA, SCL | not stated | ? | interface: part, supply: not stated |
| Seeed Studio XIAO ESP32C3 | uart | TX, RX | not stated | ? | interface: part (name or notes), supply: not stated |
| Adafruit Micro-Lipo Charger for LiPoly, USB Type-C (#4410) | - | - | not stated | ? | interface: not stated, supply: not stated |
| Pololu 5V Step-Up Voltage Regulator U3V40F5 (#4012) | - | - | not stated | ? | interface: not stated, supply: not stated |

## Power

Rails: 3.3 V, 5 V. Peak draw 0.38 W; average 2.74 mA.
- battery: Adafruit Lithium Ion Polymer Battery 3.7 V 1200 mAh (#258) (lasts 350 h at 2.74 mA average)
- charger: Adafruit Micro-Lipo Charger for LiPoly, USB Type-C (#4410) (charges the cell over USB, with protection)
- 5 V boost: Pololu 5V Step-Up Voltage Regulator U3V40F5 (#4012) (5 V for the 5 V parts from the 3.7 V cell)
