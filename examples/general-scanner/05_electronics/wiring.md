# Wiring

Controller: **52Pi Raspberry Pi Zero 2 W Quad-core 64-bit Cortex-A53 Bluetooth BLE & WiFi (52Pi Store (Shop))** (logic at 3.3 V). Pin numbers from: Raspberry Pi GPIO pinout (BCM numbering), raspberrypi.com documentation.

| Device | Signal | Controller pin | Bus |
|---|---|---|---|
| A4988 Stepper Driver (Filastruder (Shop)) STEP/DIR/EN | STEP | 17 | GPIO |
| A4988 Stepper Driver (Filastruder (Shop)) STEP/DIR/EN | DIR | 27 | GPIO |
| A4988 Stepper Driver (Filastruder (Shop)) STEP/DIR/EN | EN | 22 | GPIO |
| Stealthmax V2 WS2812 7-Bit 5050 LED RGB Ring With Integrated Drivers (Central 3D Printing (Shop)) | signal | 23 | GPIO |
| SPST Tactile Dome Push Button Momentary Switch 12mm x 10mm OFF - (ON) - (Vetco Electronics (Shop)) | button 1 | 24 | GPIO |
| SPST Tactile Dome Push Button Momentary Switch 12mm x 10mm OFF - (ON) - (Vetco Electronics (Shop)) | button 2 | 25 | GPIO |

Every device also takes power and ground: the I2C boards and sensors from the controller's 3V3 pin, 5 V parts (motor driver logic, HX711, LEDs) from 5V or VBUS, and every ground to GND. Keep the motor supply's ground joined to the controller's ground.


## I/O of every part

Read from each part's own data; 'family' or 'not stated' means check that field against the part's page before wiring.

| Part | Bus | Signals | Supply | 3.3 V logic OK | Source |
|---|---|---|---|---|---|
| ArduCam 8MP IMX219 Wide-Angle Camera Module (RobotShop USA (Shop)) | csi | - | not stated | ? | interface: part, supply: not stated |
| Cloudray 40mm 0.42N.m 1.7A 2 Phase Nema17 Open Loop Stepper Motor With 4-lead Cable (Cloudray Laser (Shop)) | - | - | not stated | ? | interface: not stated, supply: not stated |
| A4988 Stepper Driver (Filastruder (Shop)) | - | - | not stated | ? | interface: not stated, supply: not stated |
| Stealthmax V2 WS2812 7-Bit 5050 LED RGB Ring With Integrated Drivers (Central 3D Printing (Shop)) | gpio | DATA | 4-7 V | no | interface: part (name), supply: part |
| 52Pi Raspberry Pi Zero 2 W Quad-core 64-bit Cortex-A53 Bluetooth BLE & WiFi (52Pi Store (Shop)) | csi | - | 5 V | no | interface: part, supply: part |
| KINGSTON MICRO-SD MEMORY CARD -32GB (Downtown Cellular (Shop)) | - | - | not stated | ? | interface: not stated, supply: not stated |
| Camera Cable Adapter (Pimoroni Ltd (Shop)) | csi | - | not stated | ? | interface: part, supply: not stated |
| 10pcs 2 Channels IIC I2C Logic Level Converter Bi-Directional Module 3.3V to 5V Shifter (Si Tai Electronic Components Store (Shop)) | i2c | SDA, SCL | not stated | ? | interface: part, supply: not stated |
| USB C to USB A 3.1 Gen 2 Data Cable, 3ft, 1-Pack, Black (Amazon) | - | - | 20 V | no | interface: not stated, supply: part |
| Panel Mount DC Barrel Jack: 5.5* 2.5 / 5.5*2.1 (Firgelli Robots (Shop)) | - | - | not stated | ? | interface: not stated, supply: not stated |
| LM2596 Step-Down Adjustable DC-DC Switching Buck Converter (Addicore (Shop)) | - | - | 3-40 V | yes | interface: not stated, supply: part |
| SPST Tactile Dome Push Button Momentary Switch 12mm x 10mm OFF - (ON) - (Vetco Electronics (Shop)) | gpio | signal | not stated | ? | interface: part (name), supply: not needed (passive) |

## Power

Rails: 3.3 V, 5 V, 12 V. Peak draw 22.90 W.
- wall supply: ALITOVE 12V 3A Power Supply Adapter - DC 12V, 10 Tips (ALITOVE-Add Vivid Color to Life (Shop)) (12 V for the motors; the logic runs from a 5 V buck)
- DC jack: Panel Mount DC Barrel Jack: 5.5* 2.5 / 5.5*2.1 (Firgelli Robots (Shop)) (the supply plugs in here; shipping not stated by the shop: added at checkout)
- 5 V regulator: LM2596 Step-Down Adjustable DC-DC Switching Buck Converter (Addicore (Shop)) (5 V for the logic from the 12 V supply)
