# Wiring

Controller: **UNO R3 Official Version ATMEGA16U2+MEGA328P Chip (pfdeal (Shop))** (logic at 5.0 V). Pin numbers from: Arduino Uno R3/R4 pinout (docs.arduino.cc).

| Device | Signal | Controller pin | Bus |
|---|---|---|---|
| Stepper motor driver A4988 or TMC2208 (OpenScan (Shop)) STEP/DIR/EN | STEP | 2 | GPIO |
| Stepper motor driver A4988 or TMC2208 (OpenScan (Shop)) STEP/DIR/EN | DIR | 3 | GPIO |
| Stepper motor driver A4988 or TMC2208 (OpenScan (Shop)) STEP/DIR/EN | EN | 4 | GPIO |
| SPST Tactile Dome Push Button Momentary Switch 12mm x 10mm OFF - (ON) - (Vetco Electronics (Shop)) | button 1 | 5 | GPIO |
| SPST Tactile Dome Push Button Momentary Switch 12mm x 10mm OFF - (ON) - (Vetco Electronics (Shop)) | button 2 | 6 | GPIO |

Every device also takes power and ground: the I2C boards and sensors from the controller's 3V3 pin, 5 V parts (motor driver logic, HX711, LEDs) from 5V or VBUS, and every ground to GND. Keep the motor supply's ground joined to the controller's ground.


## I/O of every part

Read from each part's own data; 'family' or 'not stated' means check that field against the part's page before wiring.

| Part | Bus | Signals | Supply | 3.3 V logic OK | Source |
|---|---|---|---|---|---|
| Cloudray 40mm 0.42N.m 1.7A 2 Phase Nema17 Open Loop Stepper Motor With 4-lead Cable (Cloudray Laser (Shop)) | - | - | not stated | ? | interface: not stated, supply: not stated |
| Stepper motor driver A4988 or TMC2208 (OpenScan (Shop)) | - | - | not stated | ? | interface: not stated, supply: not stated |
| 4Pack 2020 Aluminum Extrusion V-Slot 700mm Black (Amazon) | - | - | 20 V | no | interface: not stated, supply: part |
| Delrin V-Wheel (Aus3D (Shop)) | - | - | not stated | ? | interface: not stated, supply: not stated |
| Aluminium Spacers (Aus3D (Shop)) | - | - | not stated | ? | interface: not stated, supply: not stated |
| 3D Printer Belt 5 Meters/ 16.4 Ft Length 2GT 6mm Timing Belt 2mm Pitch 6mm Width Rubber Fiberglass Reinforced (Amazon) | - | - | not stated | ? | interface: not stated, supply: not stated |
| GT2 20 Tooth Pulley | 5mm Bore (Tiny Machines 3D (Shop)) | - | - | not stated | ? | interface: not stated, supply: not stated |
| GT2 Pulleys and Idlers (80T, 20T, 16T, 6mm, 9mm) (Tensor3D (Shop)) | - | - | not stated | ? | interface: not stated, supply: not stated |
| SPST Tactile Dome Push Button Momentary Switch 12mm x 10mm OFF - (ON) - (Vetco Electronics (Shop)) | gpio | signal | not stated | ? | interface: part (name), supply: not needed (passive) |
| UNO R3 Official Version ATMEGA16U2+MEGA328P Chip (pfdeal (Shop)) | - | - | 5-9 V | no | interface: not stated, supply: part |
| Panel Mount DC Barrel Jack: 5.5* 2.5 / 5.5*2.1 (Firgelli Robots (Shop)) | - | - | not stated | ? | interface: not stated, supply: not stated |
| LM2596 Step-Down Adjustable DC-DC Switching Buck Converter (Addicore (Shop)) | - | - | 3-40 V | yes | interface: not stated, supply: part |

## Power

Rails: 3.3 V, 5 V, 12 V. Peak draw 18.28 W.
- wall supply: 12 Volt 2A Power Adapter Supply, AC 100-240V to DC 12 V Power Supply Transformer Charger Wall Plug (Amazon) (12 V for the motors; the logic runs from a 5 V buck)
- DC jack: Panel Mount DC Barrel Jack: 5.5* 2.5 / 5.5*2.1 (Firgelli Robots (Shop)) (the supply plugs in here; shipping not stated by the shop: added at checkout)
- 5 V regulator: LM2596 Step-Down Adjustable DC-DC Switching Buck Converter (Addicore (Shop)) (5 V for the logic from the 12 V supply)
