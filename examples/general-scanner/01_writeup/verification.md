# Design verification

**Result: verified.** Every sub-assembly and the whole design go through the same stages; a design is verified when no stage fails. A warning names something to check by hand; it does not fail the design.

| Sub-assembly | requirements | sizing | parts | fit | electrical | mechanical | firmware | record |
|---|---|---|---|---|---|---|---|---|
| camera | - | pass | warn | - | warn | pass | - | - |
| rotary axis | - | pass | pass | - | pass | - | - | - |
| frame or structure | - | - | - | - | - | - | - | - |
| lighting | - | - | warn | - | pass | - | - | - |
| controller | - | pass | warn | - | warn | - | - | - |
| power | - | pass | pass | warn | pass | - | - | - |
| electronics enclosure | - | - | - | - | - | - | - | - |
| laser_sensor | - | pass | warn | - | pass | - | - | - |
| start_button | - | - | pass | - | - | - | - | - |
| (design) | pass | - | - | - | - | warn | pass | pass |

## camera

- **parts, check:** camera module: its listing states no active ma; 250 was taken (see the assumptions)
- **electrical, check:** ERC-SUPPLY-RANGE: ArduCam 8MP IMX219 Wide-Angle Camera Module (RobotShop USA (: its listing states no supply voltage; it is wired to the 3.3 V rail: check its page

## lighting

- **parts, check:** LEDs: its listing states no active ma; 20 was taken (see the assumptions)

## controller

- **parts, check:** controller board: its listing states no sleep ua; 150 was taken (see the assumptions)
- **electrical, check:** ERC-SUPPLY-RANGE: Raspberry Pi Zero W (My Store (Shop)): its listing states no supply voltage; it is wired to the 5 V rail: check its page

## power

- **fit, check:** driver-supply: the motor supply is inside the motor driver's input range: 12 Volt 2A Power Adapter Supply, AC 100- / DRV8825 Stepper Motor Driver Module 3D P (motor driver listing does not state its output_v; check it matches before buying)

## laser_sensor

- **parts, check:** sensor: its listing states no active ma; 1.5 was taken (see the assumptions)
- **parts, check:** GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop)): interface family; check it against the part's page before wiring

## (design)

- **mechanical, check:** REV-HEIGHT-6 PACKS 5V BUCK : 6 Packs 5V Buck Converter Module, 5V-30V to 5V DC DC Voltage Regulator Mini MP1584EN DC-DC 3A Power Supply Adjustable Module PCB Board Power Buck Modules (Amazon): its listing gives 17.3 x 12.2 mm but no height; the box allows 10 mm for it: check it fits under the lid
- **mechanical, check:** REV-VISION: vision model scored the renders 3/10: The purple vertical arm appears to lack any mounting points or structural connection to the blue base, making it impossible to assemble securely.; The yellow circular platform has no visible support structure or bearing mechanism, which would cause it to wobble or fall off during operation.; The overall proportions are inconsistent; the base is too thick relative to the arm and platform, suggesting poor scaling or design planning.; There are no visible fasteners, brackets, or alignment features between components, indicating a lack of practical assembly strategy.; The internal components (black plate) are not clearly integrated with the outer shell, raising concerns about how the scanner will be enclosed or protected.
