# Wiring

Controller: **Raspberry Pi Zero 2 W with pre-soldered header (Zero 2 WH, Adafruit #6008)** (logic at 3.3 V). Pin numbers from: Raspberry Pi GPIO pinout (BCM numbering), raspberrypi.com documentation.

| Device | Signal | Controller pin | Bus |
|---|---|---|---|
| JSumo ULN2003A Stepper Motor Kit: 28BYJ-48 5 V (1/64) + ULN2003 driver module (RobotShop RB-Jsu-11) via its ULN2003 board | IN1 | 17 | GPIO |
| JSumo ULN2003A Stepper Motor Kit: 28BYJ-48 5 V (1/64) + ULN2003 driver module (RobotShop RB-Jsu-11) via its ULN2003 board | IN2 | 27 | GPIO |
| JSumo ULN2003A Stepper Motor Kit: 28BYJ-48 5 V (1/64) + ULN2003 driver module (RobotShop RB-Jsu-11) via its ULN2003 board | IN3 | 22 | GPIO |
| JSumo ULN2003A Stepper Motor Kit: 28BYJ-48 5 V (1/64) + ULN2003 driver module (RobotShop RB-Jsu-11) via its ULN2003 board | IN4 | 23 | GPIO |
| Adafruit NeoPixel Ring - 16 x 5050 RGB LED (#1463) | signal | 24 | GPIO |
| Adafruit VL53L0X Time of Flight Distance Sensor ~30-1000 mm (#3317) | SDA | 2 | I2C (shared) |
| Adafruit VL53L0X Time of Flight Distance Sensor ~30-1000 mm (#3317) | SCL | 3 | I2C (shared) |
| DFRobot I2C 16x2 (1602) LCD Display Module (DFR0063) | SDA | 2 | I2C (shared) |
| DFRobot I2C 16x2 (1602) LCD Display Module (DFR0063) | SCL | 3 | I2C (shared) |
| Tactile Button switch (6mm) x 20 pack (Adafruit #367) | button 1 | 25 | GPIO |
| Tactile Button switch (6mm) x 20 pack (Adafruit #367) | button 2 | 5 | GPIO |

Every device also takes power and ground: the I2C boards and sensors from the controller's 3V3 pin, 5 V parts (motor driver logic, HX711, LEDs) from 5V or VBUS, and every ground to GND. Keep the motor supply's ground joined to the controller's ground.

- Adafruit NeoPixel Ring - 16 x 5050 RGB LED (#1463) runs on 5 V and the controller's pins are 3.3 V. Check its input-high threshold in its datasheet: TTL-style inputs take 2.0 V and read 3.3 V as high, but WS2812 LEDs need 0.7 x VDD (3.5 V at 5 V), so put a 74AHCT125 level shifter on their data line. Any 5 V signal back to the controller goes through a 10 k / 20 k divider.

## I/O of every part

Read from each part's own data; 'family' or 'not stated' means check that field against the part's page before wiring.

| Part | Bus | Signals | Supply | 3.3 V logic OK | Source |
|---|---|---|---|---|---|
| JSumo ULN2003A Stepper Motor Kit: 28BYJ-48 5 V (1/64) + ULN2003 driver module (RobotShop RB-Jsu-11) | - | - | 5 V | no | interface: not stated, supply: part |
| Raspberry Pi Camera Module 3 (standard, IMX708, autofocus) | csi | - | not stated | ? | interface: part, supply: not stated |
| Adafruit NeoPixel Ring - 16 x 5050 RGB LED (#1463) | gpio | DATA | 5 V | no | interface: part (name), supply: part |
| Raspberry Pi Zero 2 W with pre-soldered header (Zero 2 WH, Adafruit #6008) | - | - | 5 V | yes | interface: not stated, supply: part |
| SanDisk Ultra microSDHC 32 GB, Class 10 / UHS-I U1, blank (PiShop.us SKU 964) | - | - | not stated | ? | interface: not stated, supply: not stated |
| 4-channel I2C-safe Bi-directional Logic Level Converter (Adafruit) | i2c | SDA, SCL | not stated | ? | interface: part (name), supply: not stated |
| 74AHCT125 Quad Level-Shifter, 3 V to 5 V (Adafruit #1787) | - | - | 4.5-5.5 V | no | interface: not stated, supply: part |
| Adafruit VL53L0X Time of Flight Distance Sensor ~30-1000 mm (#3317) | i2c | SDA, SCL | 3-5 V | yes | interface: part, supply: part |
| DFRobot I2C 16x2 (1602) LCD Display Module (DFR0063) | i2c | SDA, SCL | 5 V | no | interface: part, supply: part |
| Tactile Button switch (6mm) x 20 pack (Adafruit #367) | gpio | signal | not stated | ? | interface: part (name), supply: not needed (passive) |

## Power

Rails: 3.3 V, 5 V. Peak draw 8.71 W.
- USB supply: 5V 2.5A Switching Power Supply with 20AWG MicroUSB Cable (Adafruit #1995) (5 V for everything, into the controller's USB port)
