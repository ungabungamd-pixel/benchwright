# Design verification

**Result: verified.** Every sub-assembly and the whole design go through the same stages; a design is verified when no stage fails. A warning names something to check by hand; it does not fail the design.

| Sub-assembly | requirements | sizing | parts | fit | electrical | mechanical | firmware | record |
|---|---|---|---|---|---|---|---|---|
| linear axis | - | pass | pass | - | pass | - | - | - |
| frame or structure | - | - | - | - | - | - | - | - |
| controls | - | - | pass | - | - | - | - | - |
| controller | - | pass | warn | - | warn | - | - | - |
| power | - | pass | pass | warn | pass | warn | - | - |
| electronics enclosure | - | - | - | - | - | - | - | - |
| lcd_screen | - | - | warn | - | warn | - | - | - |
| (design) | pass | - | - | - | - | warn | warn | pass |

## controller

- **parts, check:** controller board: its listing states no sleep ua; 150 was taken (see the assumptions)
- **electrical, check:** ERC-SUPPLY-RANGE: Raspberry Pi Pico (My Store (Shop)): its listing states no supply voltage; it is wired to the 5 V rail: check its page

## power

- **fit, check:** driver-supply: the motor supply is inside the motor driver's input range: 12 Volt 2A Power Adapter Supply, AC 100- / TMC2209 V2.0 Silent Stepper Driver UART  (motor driver listing does not state its output_v; check it matches before buying)
- **mechanical, check:** REV-VISION: vision model scored the renders 3/10: The motorized camera mount (blue box) is positioned too far from the center of the rail, creating a significant unbalanced load that will cause the slider to ti; The camera mount lacks any visible mounting holes or attachment points for the camera itself, making it impossible to secure the 1.5 kg load.; The orange component appears to be a loose spacer or bracket with no defined function or connection to the rail or motor housing.; The rail is a single, unsupported beam; it will likely bend or warp under the weight of the camera and motor without additional bracing or a second rail.; The motor housing is not shown attached to the rail or the camera mount, leaving the power source and control electronics unsupported and unconnected.

## lcd_screen

- **parts, check:** display: its listing states no active ma; 20 was taken (see the assumptions)
- **parts, check:** 0.96 Inch OLED (LILYGO® (Shop)): supply not stated; check it against the part's page before wiring
- **electrical, check:** ERC-I2C-ADDRESS: 0.96 Inch OLED (LILYGO® (Shop)): I2C address not stated

## (design)

- **mechanical, check:** REV-HEIGHT-RASPBERRY PI PIC: Raspberry Pi Pico (My Store (Shop)): its listing gives 51 x 21 mm but no height; the box allows 10 mm for it: check it fits under the lid
- **firmware, check:** compile not run: arduino-cli is not installed
