# Wiring

Controller: **Seeed Studio XIAO ESP32C3** (logic at 3.3 V). Pin numbers from: Seeed Studio XIAO ESP32C3 wiki, pinout.

| Device | Signal | Controller pin | Bus |
|---|---|---|---|
| SparkFun Load Cell Amplifier - HX711 (SEN-13879) DOUT/SCK | DOUT | D0 | GPIO |
| SparkFun Load Cell Amplifier - HX711 (SEN-13879) DOUT/SCK | SCK | D1 | GPIO |
| DFRobot I2C 16x2 (1602) LCD Display Module (DFR0063) | SDA | D4 | I2C (shared) |
| DFRobot I2C 16x2 (1602) LCD Display Module (DFR0063) | SCL | D5 | I2C (shared) |
| Tactile Button switch (6mm) x 20 pack (Adafruit #367) | button 1 | D2 | GPIO |

Every device also takes power and ground: the I2C boards and sensors from the controller's 3V3 pin, 5 V parts (motor driver logic, HX711, LEDs) from 5V or VBUS, and every ground to GND. Keep the motor supply's ground joined to the controller's ground.

- SparkFun Load Cell Amplifier - HX711 (SEN-13879) DOUT/SCK runs on 5 V and the controller's pins are 3.3 V. Check its input-high threshold in its datasheet: TTL-style inputs take 2.0 V and read 3.3 V as high, but WS2812 LEDs need 0.7 x VDD (3.5 V at 5 V), so put a 74AHCT125 level shifter on their data line. Any 5 V signal back to the controller goes through a 10 k / 20 k divider.

## Power

Rails: 3.3 V, 5 V. Peak draw 0.41 W.
- USB supply: Raspberry Pi 15W USB-C Power Supply (5.1 V 3 A) (5 V for everything, into the controller's USB port)
