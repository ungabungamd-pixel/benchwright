# Wiring

Controller: **UNO R3 Official Version ATMEGA16U2+MEGA328P Chip (pfdeal (Shop))** (logic at 5.0 V). Pin numbers from: Arduino Uno R3/R4 pinout (docs.arduino.cc).

| Device | Signal | Controller pin | Bus |
|---|---|---|---|
| Weighing Sensor AD Module Dual-channel 24-bit A/D Conversion HX711 Shied (DIYMORE (Shop)) DOUT/SCK | DOUT | 2 | GPIO |
| Weighing Sensor AD Module Dual-channel 24-bit A/D Conversion HX711 Shied (DIYMORE (Shop)) DOUT/SCK | SCK | 3 | GPIO |
| 0.96 Inch OLED (LILYGO® (Shop)) | SDA | A4 | I2C (shared) |
| 0.96 Inch OLED (LILYGO® (Shop)) | SCL | A5 | I2C (shared) |
| SPST Tactile Dome Push Button Momentary Switch 12mm x 10mm OFF - (ON) - (Vetco Electronics (Shop)) | button 1 | 4 | GPIO |

Every device also takes power and ground: the I2C boards and sensors from the controller's 3V3 pin, 5 V parts (motor driver logic, HX711, LEDs) from 5V or VBUS, and every ground to GND. Keep the motor supply's ground joined to the controller's ground.


## I/O of every part

Read from each part's own data; 'family' or 'not stated' means check that field against the part's page before wiring.

| Part | Bus | Signals | Supply | 3.3 V logic OK | Source |
|---|---|---|---|---|---|
| Electronic Balance Weighing Load Cell Sensor 5Kg (Everything Pi (Shop)) | analog | analog out | not stated | ? | interface: part, supply: not stated |
| Weighing Sensor AD Module Dual-channel 24-bit A/D Conversion HX711 Shied (DIYMORE (Shop)) | gpio | DOUT, SCK | 2.6-5.5 V | yes | interface: part (name), supply: part |
| 0.96 Inch OLED (LILYGO® (Shop)) | i2c | SDA, SCL | not stated | ? | interface: part, supply: not stated |
| SPST Tactile Dome Push Button Momentary Switch 12mm x 10mm OFF - (ON) - (Vetco Electronics (Shop)) | gpio | signal | not stated | ? | interface: part (name), supply: not needed (passive) |
| UNO R3 Official Version ATMEGA16U2+MEGA328P Chip (pfdeal (Shop)) | - | - | 5-9 V | no | interface: not stated, supply: part |

## Power

Rails: 3.3 V, 5 V. Peak draw 0.67 W.
- USB supply: RAK 5V 3A USB-C Power Supply Adapter | Universal Plug Options (US/UK/EU/AU) | 15W Charger (RAKwireless Store (Shop)) (5 V for everything)
