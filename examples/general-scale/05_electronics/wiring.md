# Wiring

Controller: **Raspberry Pi Pico (My Store (Shop))** (logic at 3.3 V). Pin numbers from: Raspberry Pi Pico W datasheet, pinout (I2C0 on GP4/GP5).

| Device | Signal | Controller pin | Bus |
|---|---|---|---|
| Weighing Sensor AD Module Dual-channel 24-bit A/D Conversion HX711 Shied (DIYMORE (Shop)) DOUT/SCK | DOUT | 2 | GPIO |
| 0.96 Inch OLED (LILYGO® (Shop)) | SDA | 4 | I2C (shared) |
| 0.96 Inch OLED (LILYGO® (Shop)) | SCL | 5 | I2C (shared) |
| SPST Tactile Dome Push Button Momentary Switch 12mm x 10mm OFF - (ON) - (Vetco Electronics (Shop)) | button 1 | 3 | GPIO |

Every device also takes power and ground: the I2C boards and sensors from the controller's 3V3 pin, 5 V parts (motor driver logic, HX711, LEDs) from 5V or VBUS, and every ground to GND. Keep the motor supply's ground joined to the controller's ground.


## I/O of every part

Read from each part's own data; 'family' or 'not stated' means check that field against the part's page before wiring.

| Part | Bus | Signals | Supply | 3.3 V logic OK | Source |
|---|---|---|---|---|---|
| Electronic Balance Weighing Load Cell Sensor 5Kg (Everything Pi (Shop)) | analog | analog out | not stated | ? | interface: part, supply: not stated |
| Weighing Sensor AD Module Dual-channel 24-bit A/D Conversion HX711 Shied (DIYMORE (Shop)) | uart | TX, RX | 2.6-5.5 V | yes | interface: part, supply: part |
| 0.96 Inch OLED (LILYGO® (Shop)) | i2c | SDA, SCL | not stated | ? | interface: part, supply: not stated |
| SPST Tactile Dome Push Button Momentary Switch 12mm x 10mm OFF - (ON) - (Vetco Electronics (Shop)) | gpio | signal | not stated | ? | interface: part (name), supply: not needed (passive) |
| Raspberry Pi Pico (My Store (Shop)) | i2c | SDA, SCL | not stated | ? | interface: part, supply: not stated |
| Yahboom Micro USB data cable 50cm/100cm (Yahboom (Shop)) | - | - | not stated | ? | interface: not stated, supply: not stated |

## Power

Rails: 3.3 V, 5 V. Peak draw 0.67 W.
- USB supply: ALITOVE 5V 2A Power Adapter - 5V Power Supply with Tips (ALITOVE-Add Vivid Color to Life (Shop)) (5 V for everything, into the controller's micro-usb port)
