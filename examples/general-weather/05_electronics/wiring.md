# Wiring

Controller: **Waveshare ESP32-C3 Mini Dev Board, Based on ESP32-C3FN4, 160MHz, 2.4GHz Wi-Fi & Bluetooth 5 (No Headers) (RobotShop USA (Shop))** (logic at 3.3 V). Pin numbers from: Seeed Studio XIAO ESP32C3 wiki, pinout.

| Device | Signal | Controller pin | Bus |
|---|---|---|---|
| BME280 3.3V 5V Digital Sensor Temperature Humidity Barometric Pressure Sensor Module I2C SPI 1.8-5V BME280 sensor module (pfdeal (Shop)) | SDA | D4 | I2C (shared) |
| BME280 3.3V 5V Digital Sensor Temperature Humidity Barometric Pressure Sensor Module I2C SPI 1.8-5V BME280 sensor module (pfdeal (Shop)) | SCL | D5 | I2C (shared) |

Every device also takes power and ground: the I2C boards and sensors from the controller's 3V3 pin, 5 V parts (motor driver logic, HX711, LEDs) from 5V or VBUS, and every ground to GND. Keep the motor supply's ground joined to the controller's ground.


## I/O of every part

Read from each part's own data; 'family' or 'not stated' means check that field against the part's page before wiring.

| Part | Bus | Signals | Supply | 3.3 V logic OK | Source |
|---|---|---|---|---|---|
| BME280 3.3V 5V Digital Sensor Temperature Humidity Barometric Pressure Sensor Module I2C SPI 1.8-5V BME280 sensor module (pfdeal (Shop)) | i2c | SDA, SCL | 1.71-3.6 V | yes | interface: part, supply: part |
| Waveshare ESP32-C3 Mini Dev Board, Based on ESP32-C3FN4, 160MHz, 2.4GHz Wi-Fi & Bluetooth 5 (No Headers) (RobotShop USA (Shop)) | i2c | SDA, SCL | not stated | ? | interface: part, supply: not stated |
| USB C to USB A 3.1 Gen 2 Data Cable, 3ft, 1-Pack, Black (Amazon) | - | - | 20 V | no | interface: not stated, supply: part |
| Yellow 40Pin 1x40P Male Pin Header Strip Connector Row 2.54mm AT (Aideepen (Shop)) | - | - | not stated | ? | interface: not stated, supply: not stated |
| TP4056 USB-C 1A Li-Ion Charger & Protection Board (DIY500AMP.COM (Shop)) | - | - | not stated | ? | interface: not stated, supply: not stated |
| Mini Dc-Dc 1.2A 3V 3.3V 3.7V 4.5V To 5V 9V 12V Step-Up Current Mode Pwm Converter Dc Voltage Inverter (Eletechsup Ready Stock Factory Store 6-10days to Worldwide (Shop)) | pwm | PWM | not stated | ? | interface: part (name), supply: not stated |

## Power

Rails: 3.3 V, 5 V. Peak draw 0.60 W; average 3.47 mA.
- battery: 3.7V 102050 1000mAh Lithium Polymer Battery (YDL Battery (Shop)) (lasts 231 h at 3.47 mA average)
- charger: TP4056 USB-C 1A Li-Ion Charger & Protection Board (DIY500AMP.COM (Shop)) (charges the cell over USB, with protection)
- 5 V boost: Mini Dc-Dc 1.2A 3V 3.3V 3.7V 4.5V To 5V 9V 12V Step-Up Current Mode Pwm Converter Dc Voltage Inverter (Eletechsup Ready Stock Factory Store 6-10days to Worldwide (Shop)) (5 V for the 5 V parts from the 3.7 V cell)
