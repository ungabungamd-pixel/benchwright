# Wiring

Controller: **Raspberry Pi Zero W (My Store (Shop))** (logic at 3.3 V). Pin numbers from: Raspberry Pi GPIO pinout (BCM numbering), raspberrypi.com documentation.

| Device | Signal | Controller pin | Bus |
|---|---|---|---|
| DRV8825 Stepper Motor Driver Module 3D Printer RAMPS1.4 RepRap StepStick (DIYMORE (Shop)) STEP/DIR/EN | STEP | 17 | GPIO |
| DRV8825 Stepper Motor Driver Module 3D Printer RAMPS1.4 RepRap StepStick (DIYMORE (Shop)) STEP/DIR/EN | DIR | 27 | GPIO |
| DRV8825 Stepper Motor Driver Module 3D Printer RAMPS1.4 RepRap StepStick (DIYMORE (Shop)) STEP/DIR/EN | EN | 22 | GPIO |
| 2pcs 8 LEDs WS2812B 5050 RGB Pixel LED Ring Light DC 5V Full Magic Color Lamp Individually Addressable with Integrated Driver (Amazon) | signal | 18 | GPIO |
| GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop)) | SDA | 2 | I2C (shared) |
| GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop)) | SCL | 3 | I2C (shared) |
| uxcell 20 Pcs Momentary Tact Tactile Push Button Switch 12x12x8mm (Amazon) | button 1 | 23 | GPIO |
| uxcell 20 Pcs Momentary Tact Tactile Push Button Switch 12x12x8mm (Amazon) | button 2 | 24 | GPIO |

Every device also takes power and ground: the I2C boards and sensors from the controller's 3V3 pin, 5 V parts (motor driver logic, HX711, LEDs) from 5V or VBUS, and every ground to GND. Keep the motor supply's ground joined to the controller's ground.

- 2pcs 8 LEDs WS2812B 5050 RGB Pixel LED Ring Light DC 5V Full Magic Color Lamp Individually Addressable with Integrated Driver (Amazon) runs on 5 V and the controller's pins are 3.3 V. Check its input-high threshold in its datasheet: TTL-style inputs take 2.0 V and read 3.3 V as high, but WS2812 LEDs need 0.7 x VDD (3.5 V at 5 V), so put a 74AHCT125 level shifter on their data line. Any 5 V signal back to the controller goes through a 10 k / 20 k divider.

## I/O of every part

Read from each part's own data; 'family' or 'not stated' means check that field against the part's page before wiring.

| Part | Bus | Signals | Supply | 3.3 V logic OK | Source |
|---|---|---|---|---|---|
| ArduCam 8MP IMX219 Wide-Angle Camera Module (RobotShop USA (Shop)) | csi | - | not stated | ? | interface: part, supply: not stated |
| STEPPERONLINE Nema 17 Pancake Stepper Motor 1A 17Ncm Bipolar 1.8 Degree 4-Lead 23mm Body Length (Amazon) | - | - | 12 V | no | interface: not stated, supply: part |
| DRV8825 Stepper Motor Driver Module 3D Printer RAMPS1.4 RepRap StepStick (DIYMORE (Shop)) | - | - | 45 V | no | interface: not stated, supply: part |
| 2pcs 8 LEDs WS2812B 5050 RGB Pixel LED Ring Light DC 5V Full Magic Color Lamp Individually Addressable with Integrated Driver (Amazon) | gpio | DATA | 5 V | no | interface: part (name), supply: part |
| Raspberry Pi Zero W (My Store (Shop)) | csi | - | not stated | ? | interface: part, supply: not stated |
| Micro SD Card 32GB High-Speed Performance (90MB/s Read, 25MB/s Write) (Amazon) | - | - | not stated | ? | interface: not stated, supply: not stated |
| 30cm/11.8inch Raspberry Pi Zero Camera Cable Ribbon FFC 11.8 inch Extension Cable Specific Camera Cable 15 Pin 22 Pin (Amazon) | - | - | 5 V | no | interface: not stated, supply: part |
| Teyleten Robot 4 Channels Logic Level Converter Bi-Directional Module Shifter I2C IIC 3.3V - 5V (Amazon) | i2c | SDA, SCL | 3.3 V | yes | interface: part, supply: part |
| USB-A to Micro USB Cable, Micro USB Charging Cable. (Amazon) | - | - | 5 V | no | interface: not stated, supply: part |
| 10 Pack DC Power Jack Panel Mount Connector, 5.5mm x 2.1mm DC Power Supply Jack Socket Female Panel Mount Connector 2 Pin Socket Electrical Plug (Amazon) | - | - | not stated | ? | interface: not stated, supply: not stated |
| 6 Packs 5V Buck Converter Module, 5V-30V to 5V DC DC Voltage Regulator Mini MP1584EN DC-DC 3A Power Supply Adjustable Module PCB Board Power Buck Modules (Amazon) | - | - | 5-30 V | no | interface: not stated, supply: part |
| GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop)) | i2c | SDA, SCL | 3.3-5 V | yes | interface: family, supply: part |
| uxcell 20 Pcs Momentary Tact Tactile Push Button Switch 12x12x8mm (Amazon) | gpio | signal | not stated | ? | interface: part (name), supply: not needed (passive) |

## Power

Rails: 3.3 V, 5 V, 12 V. Peak draw 13.70 W.
- wall supply: 12 Volt 2A Power Adapter Supply, AC 100-240V to DC 12 V Power Supply Transformer Charger Wall Plug (Amazon) (12 V for the motors; the logic runs from a 5 V buck)
- DC jack: 10 Pack DC Power Jack Panel Mount Connector, 5.5mm x 2.1mm DC Power Supply Jack Socket Female Panel Mount Connector 2 Pin Socket Electrical Plug (Amazon) (the supply plugs in here; Amazon, for one cart: Firgelli Robots (Shop) was $5.29 less (under $10))
- 5 V regulator: 6 Packs 5V Buck Converter Module, 5V-30V to 5V DC DC Voltage Regulator Mini MP1584EN DC-DC 3A Power Supply Adjustable Module PCB Board Power Buck Modules (Amazon) (5 V for the logic from the 12 V supply)
