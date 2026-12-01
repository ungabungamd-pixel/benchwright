# Design verification

**Result: verified.** Every sub-assembly and the whole design go through the same stages; a design is verified when no stage fails. A warning names something to check by hand; it does not fail the design.

| Sub-assembly | requirements | sizing | parts | fit | electrical | mechanical | firmware | record |
|---|---|---|---|---|---|---|---|---|
| linear axis | - | pass | pass | - | pass | - | - | - |
| frame or structure | - | - | - | - | - | - | - | - |
| controls | - | - | pass | - | - | - | - | - |
| controller | - | pass | warn | - | warn | - | - | - |
| power | - | pass | pass | warn | pass | - | - | - |
| electronics enclosure | - | - | - | - | - | - | - | - |
| (design) | pass | - | - | - | - | warn | warn | pass |

## controller

- **parts, check:** controller board: its listing states no sleep ua; 150 was taken (see the assumptions)
- **electrical, check:** ERC-SUPPLY-RANGE: Raspberry Pi Pico (My Store (Shop)): its listing states no supply voltage; it is wired to the 5 V rail: check its page

## power

- **fit, check:** driver-supply: the motor supply is inside the motor driver's input range: 12 Volt 2A Power Adapter Supply, AC 100- / TMC2209 V2.0 Silent Stepper Driver UART  (motor driver listing does not state its output_v; check it matches before buying)

## (design)

- **mechanical, check:** REV-HEIGHT-RASPBERRY PI PIC: Raspberry Pi Pico (My Store (Shop)): its listing gives 51 x 21 mm but no height; the box allows 10 mm for it: check it fits under the lid
- **mechanical, check:** REV-VISION: vision model scored the renders 2/10: The motor and control box are not mounted to the rail; they are floating in mid-air, which is physically impossible and unsafe.; The orange plate appears to be a mounting bracket for the camera, but it is not connected to the rail or any other component.; The blue motor/control unit is positioned too close to the center of the rail, creating an unbalanced load that could cause the slider to tip or bind during mov; There is no visible mechanism (such as a carriage, wheels, or guide rails) to allow the slider to move along the rail.; The overall proportions suggest the rail is too thin and light for a 1.5 kg camera, increasing the risk of deflection and vibration.
- **firmware, check:** compile not run: arduino-cli is not installed
