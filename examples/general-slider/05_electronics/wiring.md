# Wiring

Controller: **Raspberry Pi Pico (My Store (Shop))** (logic at 3.3 V). Pin numbers from: Raspberry Pi Pico W datasheet, pinout (I2C0 on GP4/GP5).

| Device | Signal | Controller pin | Bus |
|---|---|---|---|
| TMC2209 V2.0 Silent Stepper Driver UART 2.5A (PRIMED (Shop)) STEP/DIR/EN | STEP | 2 | GPIO |
| TMC2209 V2.0 Silent Stepper Driver UART 2.5A (PRIMED (Shop)) STEP/DIR/EN | DIR | 3 | GPIO |
| TMC2209 V2.0 Silent Stepper Driver UART 2.5A (PRIMED (Shop)) STEP/DIR/EN | EN | 6 | GPIO |
| SPST Tactile Dome Push Button Momentary Switch 12mm x 10mm OFF - (ON) - (Vetco Electronics (Shop)) | button 1 | 7 | GPIO |
| SPST Tactile Dome Push Button Momentary Switch 12mm x 10mm OFF - (ON) - (Vetco Electronics (Shop)) | button 2 | 8 | GPIO |
| 0.96 Inch OLED (LILYGO® (Shop)) | SDA | 4 | I2C (shared) |
| 0.96 Inch OLED (LILYGO® (Shop)) | SCL | 5 | I2C (shared) |

Every device also takes power and ground: the I2C boards and sensors from the controller's 3V3 pin, 5 V parts (motor driver logic, HX711, LEDs) from 5V or VBUS, and every ground to GND. Keep the motor supply's ground joined to the controller's ground.


## I/O of every part

Read from each part's own data; 'family' or 'not stated' means check that field against the part's page before wiring.

| Part | Bus | Signals | Supply | 3.3 V logic OK | Source |
|---|---|---|---|---|---|
| Cloudray 40mm 0.42N.m 1.7A 2 Phase Nema17 Open Loop Stepper Motor With 4-lead Cable (Cloudray Laser (Shop)) | - | - | not stated | ? | interface: not stated, supply: not stated |
| TMC2209 V2.0 Silent Stepper Driver UART 2.5A (PRIMED (Shop)) | uart | TX, RX | 5.5-28 V | no | interface: part, supply: part |
| 4Pack 2020 Aluminum Extrusion V-Slot 700mm Black (Amazon) | - | - | 20 V | no | interface: not stated, supply: part |
| Delrin V-Wheel (Aus3D (Shop)) | - | - | not stated | ? | interface: not stated, supply: not stated |
| Aluminium Spacers (Aus3D (Shop)) | - | - | not stated | ? | interface: not stated, supply: not stated |
| G series 2mm pitch x 6mm wide Timing Belt (sold per METER) (SeeMeCNC (Shop)) | - | - | not stated | ? | interface: not stated, supply: not stated |
| GT2 Timing Pulley 16/20 Tooth Bore 5mm 8mm Width 6mm 7075 Aluminium Gear Teeth Wheel (Kingroon 3D (Shop)) | - | - | not stated | ? | interface: not stated, supply: not stated |
| GT2 Pulleys and Idlers (80T, 20T, 16T, 6mm, 9mm) (Tensor3D (Shop)) | - | - | not stated | ? | interface: not stated, supply: not stated |
| SPST Tactile Dome Push Button Momentary Switch 12mm x 10mm OFF - (ON) - (Vetco Electronics (Shop)) | gpio | signal | not stated | ? | interface: part (name), supply: not needed (passive) |
| Raspberry Pi Pico (My Store (Shop)) | i2c | SDA, SCL | not stated | ? | interface: part, supply: not stated |
| Panel Mount DC Barrel Jack: 5.5* 2.5 / 5.5*2.1 (Firgelli Robots (Shop)) | - | - | not stated | ? | interface: not stated, supply: not stated |
| LM2596 Step-Down Adjustable DC-DC Switching Buck Converter (Addicore (Shop)) | - | - | 3-40 V | yes | interface: not stated, supply: part |
| 0.96 Inch OLED (LILYGO® (Shop)) | i2c | SDA, SCL | not stated | ? | interface: part, supply: not stated |

## Power

Rails: 3.3 V, 5 V, 12 V. Peak draw 18.34 W.
- wall supply: 12 Volt 2A Power Adapter Supply, AC 100-240V to DC 12 V Power Supply Transformer Charger Wall Plug (Amazon) (12 V for the motors; the logic runs from a 5 V buck)
- DC jack: Panel Mount DC Barrel Jack: 5.5* 2.5 / 5.5*2.1 (Firgelli Robots (Shop)) (the supply plugs in here; shipping not stated by the shop: added at checkout)
- 5 V regulator: LM2596 Step-Down Adjustable DC-DC Switching Buck Converter (Addicore (Shop)) (5 V for the logic from the 12 V supply)
