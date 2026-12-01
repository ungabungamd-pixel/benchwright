# Design verification

**Result: verified.** Every sub-assembly and the whole design go through the same stages; a design is verified when no stage fails. A warning names something to check by hand; it does not fail the design.

| Sub-assembly | requirements | sizing | parts | fit | electrical | mechanical | firmware | record |
|---|---|---|---|---|---|---|---|---|
| camera | - | pass | warn | - | warn | pass | - | - |
| rotary axis | - | pass | pass | - | warn | - | - | - |
| frame or structure | - | - | - | - | - | - | - | - |
| lighting | - | - | warn | - | pass | - | - | - |
| controller | - | pass | warn | - | pass | - | - | - |
| power | - | pass | pass | warn | pass | - | - | - |
| electronics enclosure | - | - | - | - | - | - | - | - |
| laser_sensor | - | pass | warn | - | pass | - | - | - |
| (design) | pass | - | - | - | - | warn | pass | pass |

## camera

- **parts, check:** camera module: its listing states no active ma; 250 was taken (see the assumptions)
- **electrical, check:** ERC-SUPPLY-RANGE: ArduCam 8MP IMX219 Wide-Angle Camera Module (RobotShop USA (: its listing states no supply voltage; it is wired to the 3.3 V rail: check its page

## rotary axis

- **electrical, check:** ERC-SUPPLY-RANGE: A4988 Stepper Driver (Filastruder (Shop)): its listing states no supply voltage; it is wired to the 12 V rail: check its page

## lighting

- **parts, check:** LEDs: its listing states no active ma; 20 was taken (see the assumptions)

## controller

- **parts, check:** controller board: its listing states no sleep ua; 150 was taken (see the assumptions)

## power

- **fit, check:** driver-supply: the motor supply is inside the motor driver's input range: ALITOVE 12V 3A Power Supply Adapter - DC / A4988 Stepper Driver (Filastruder (Shop) (motor driver listing does not state its output_v; check it matches before buying)

## laser_sensor

- **parts, check:** sensor: its listing states no active ma; 1.5 was taken (see the assumptions)
- **parts, check:** GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop)): interface family; check it against the part's page before wiring

## (design)

- **mechanical, check:** REV-VISION: vision model scored the renders 3/10: The purple vertical arm has no visible mounting points or structural connection to the blue base, making it appear to float.; The yellow circular platform lacks any defined mounting interface or bearing surface, so it is unclear how it will be secured to the blue layer.; The purple foot at the bottom of the arm has no corresponding hole or slot in the blue base to allow for assembly.; The overall proportions are unbalanced; the arm is disproportionately tall and thin compared to the base, which may lead to instability.; There are no visible holes or alignment features on the blue base to match the purple arm's foot, suggesting a lack of fit.
