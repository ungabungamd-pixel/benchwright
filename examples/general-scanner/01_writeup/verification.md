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
| button | - | - | pass | - | - | - | - | - |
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

## (design)

- **mechanical, check:** REV-VISION: vision model scored the renders 3/10: The vertical purple support structure appears to lack a proper mounting point or connection to the base, making it unstable and likely to fall over.; The yellow circular platform is floating above the blue base without any visible support or attachment mechanism, which would cause it to drop during printing o; The overall proportions are unbalanced; the vertical support is disproportionately tall and thin compared to the base and platform, risking structural failure.; There are no visible mounting holes or alignment features on the base or platform to ensure the components fit together securely.; The design lacks clear separation between functional parts, making it difficult to assemble or disassemble the scanner.
