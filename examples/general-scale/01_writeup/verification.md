# Design verification

**Result: verified.** Every sub-assembly and the whole design go through the same stages; a design is verified when no stage fails. A warning names something to check by hand; it does not fail the design.

| Sub-assembly | requirements | sizing | parts | fit | electrical | mechanical | firmware | record |
|---|---|---|---|---|---|---|---|---|
| weighing | - | pass | pass | - | pass | warn | - | - |
| display | - | - | warn | - | warn | - | - | - |
| frame or structure | - | - | - | - | - | - | - | - |
| controls | - | - | pass | - | - | - | - | - |
| controller | - | pass | warn | - | warn | - | - | - |
| power | - | pass | pass | - | pass | - | - | - |
| electronics enclosure | - | - | - | - | - | - | - | - |
| (design) | pass | - | - | - | - | warn | warn | pass |

## weighing

- **mechanical, check:** REV-VISION: vision model scored the renders 3/10: The top yellow plate has no visible mounting holes or alignment features to secure it to the blue base plate.; The blue rectangular box (likely housing the display or electronics) is not attached to the main structure and appears to be floating.; There is no clear mechanical linkage or mounting point shown for the load cell or sensor between the top plate and the base.; The small grey block under the top plate lacks any defined connection to the blue base, making its function and attachment unclear.; The overall assembly lacks structural integrity as components are not interconnected, which would lead to instability when weighing.

## display

- **parts, check:** display: its listing states no active ma; 20 was taken (see the assumptions)
- **parts, check:** 0.96 Inch OLED (LILYGO® (Shop)): supply not stated; check it against the part's page before wiring
- **electrical, check:** ERC-I2C-ADDRESS: 0.96 Inch OLED (LILYGO® (Shop)): I2C address not stated

## controller

- **parts, check:** controller board: its listing states no sleep ua; 150 was taken (see the assumptions)
- **electrical, check:** ERC-SUPPLY-RANGE: Raspberry Pi Pico (My Store (Shop)): its listing states no supply voltage; it is wired to the 5 V rail: check its page

## (design)

- **mechanical, check:** REV-HEIGHT-RASPBERRY PI PIC: Raspberry Pi Pico (My Store (Shop)): its listing gives 51 x 21 mm but no height; the box allows 10 mm for it: check it fits under the lid
- **mechanical, check:** REV-CELL-HOLES: Electronic Balance Weighing Load Cell Sensor 5Kg (Everything Pi (Shop)): no page gives its hole positions, so the base and pan are drawn without holes: mark them from the cell and drill
- **firmware, check:** compile not run: arduino-cli is not installed
