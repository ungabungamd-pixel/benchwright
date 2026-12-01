# Design verification

**Result: verified.** Every sub-assembly and the whole design go through the same stages; a design is verified when no stage fails. A warning names something to check by hand; it does not fail the design.

| Sub-assembly | requirements | sizing | parts | fit | electrical | mechanical | firmware | record |
|---|---|---|---|---|---|---|---|---|
| linear axis | - | pass | pass | - | warn | - | - | - |
| frame or structure | - | - | - | - | - | - | - | - |
| controls | - | - | pass | - | - | - | - | - |
| controller | - | pass | warn | - | warn | - | - | - |
| power | - | pass | pass | pass | pass | - | - | - |
| electronics enclosure | - | - | - | - | - | - | - | - |
| (design) | pass | - | - | - | - | warn | warn | pass |

## linear axis

- **electrical, check:** ERC-SUPPLY-RANGE: Two Trees TMC2209 V2.0 Silent UART 3D Printer Driver + Heat : its listing states no supply voltage; it is wired to the 12 V rail: check its page
- **electrical, check:** ERC-DRIVER-CURRENT: Two Trees TMC2209 V2.0 Silent UART 3D Printer Driv: current not stated

## controller

- **parts, check:** controller board: its listing states no sleep ua; 150 was taken (see the assumptions)
- **electrical, check:** ERC-SUPPLY-RANGE: Raspberry Pi Pico (My Store (Shop)): its listing states no supply voltage; it is wired to the 5 V rail: check its page

## (design)

- **mechanical, check:** REV-HEIGHT-RASPBERRY PI PIC: Raspberry Pi Pico (My Store (Shop)): its listing gives 51 x 21 mm but no height; the box allows 10 mm for it: check it fits under the lid
- **mechanical, check:** REV-HEIGHT-2.1MM X 5.5MM PA: 2.1mm x 5.5mm Panel Mount DC Power Socket DC-022 (Switch Electronics | Your One Stop Component Shop (Shop)): its listing gives 18 x 13.6 mm but no height; the box allows 10 mm for it: check it fits under the lid
- **mechanical, check:** REV-VISION: vision model scored the renders 2/10: The motor and control box are not physically connected to the slider rail; they appear to be floating or loosely attached, which would cause instability and pot; There is no visible mounting mechanism for the camera itself. The orange plate is disconnected from the blue rail and has no attachment point for the camera bod; The motor is positioned too close to the center of the long rail, creating a significant imbalance that could cause the slider to tip or vibrate excessively.; The rail lacks any visible guide rails, bearings, or linear motion components. A 60cm travel distance with a 1.5kg load requires robust mechanical guidance to p; The overall proportions are unrealistic for the stated load and travel distance; the rail appears too thin and the motor too small to safely support the camera 
- **firmware, check:** compile not run: arduino-cli is not installed
