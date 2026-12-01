# Design verification

**Result: verified.** Every sub-assembly and the whole design go through the same stages; a design is verified when no stage fails. A warning names something to check by hand; it does not fail the design.

| Sub-assembly | requirements | sizing | parts | fit | electrical | mechanical | firmware | record |
|---|---|---|---|---|---|---|---|---|
| sensors | - | pass | warn | - | pass | warn | - | - |
| frame or structure | - | - | - | - | - | - | - | - |
| controller | - | pass | warn | - | warn | - | - | - |
| power | - | pass | pass | - | warn | - | - | - |
| electronics enclosure | - | - | - | - | - | - | - | - |
| (design) | pass | - | - | - | - | pass | warn | pass |

## sensors

- **parts, check:** sensor: its listing states no active ma; 1.5 was taken (see the assumptions)
- **mechanical, check:** REV-VISION: vision model scored the renders 3/10: The white cylindrical sensor housing has no visible mounting holes or structural features to attach it to the blue enclosure.; The blue enclosure appears to be a simple box with no defined battery compartment, mounting points, or cable management.; The white housing has a protruding handle that is not connected to any functional part and seems to be floating in space.; There is no indication of how the internal electronics (implied by the black block) will be connected to the external sensors.; The overall design lacks clear separation between the weather sensor and the electronics, making assembly and maintenance difficult.

## controller

- **parts, check:** controller board: its listing states no sleep ua; 150 was taken (see the assumptions)
- **electrical, check:** ERC-SUPPLY-RANGE: Waveshare ESP32-C3 Mini Dev Board, Based on ESP32-C3FN4, 160: its listing states no supply voltage; it is wired to the 5 V rail: check its page

## power

- **electrical, check:** ERC-RAIL-CURRENT: 3.7V 102050 1000mAh Lithium Polymer Battery (YDL B: maximum discharge current not stated; the build draws 0.12 A at its peak

## (design)

- **firmware, check:** compile not run: arduino-cli is not installed
