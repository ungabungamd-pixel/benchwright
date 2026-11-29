# Wiring

Controller: **Seeed Studio XIAO ESP32C3** (logic at 3.3 V). Pin numbers from: Seeed Studio XIAO ESP32C3 wiki, pinout.

| Device | Signal | Controller pin | Bus |
|---|---|---|---|
| Pololu #1182 A4988 Stepper Motor Driver Carrier STEP/DIR/EN | STEP | D0 | GPIO |
| Pololu #1182 A4988 Stepper Motor Driver Carrier STEP/DIR/EN | DIR | D1 | GPIO |
| Pololu #1182 A4988 Stepper Motor Driver Carrier STEP/DIR/EN | EN | D2 | GPIO |
| Tactile Button switch (6mm) x 20 pack (Adafruit #367) | button 1 | D3 | GPIO |
| Tactile Button switch (6mm) x 20 pack (Adafruit #367) | button 2 | D6 | GPIO |

Every device also takes power and ground: the I2C boards and sensors from the controller's 3V3 pin, 5 V parts (motor driver logic, HX711, LEDs) from 5V or VBUS, and every ground to GND. Keep the motor supply's ground joined to the controller's ground.


## Power

Rails: 3.3 V, 5 V, 12 V. Peak draw 8.61 W.
- wall supply: Adafruit 12V DC 1000mA regulated switching power adapter, UL listed (#798) (12 V for the motor; the logic runs from a 5 V buck)
- DC jack: Adafruit Panel Mount 2.1mm DC barrel jack (#610) (the supply plugs in here)
- 5 V regulator: Pololu 5V, 3.2A Step-Down Voltage Regulator D36V28F5 (#3782) (5 V for the logic from the 12 V supply)
