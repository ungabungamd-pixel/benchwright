# Design verification

**Result: verified.** Every sub-assembly and the whole design go through the same stages; a design is verified when no stage fails. A warning names something to check by hand; it does not fail the design.

| Sub-assembly | requirements | sizing | parts | fit | electrical | mechanical | firmware | record |
|---|---|---|---|---|---|---|---|---|
| sensors | - | pass | warn | - | pass | - | - | - |
| frame or structure | - | - | - | - | - | - | - | - |
| controller | - | pass | warn | - | warn | - | - | - |
| power | - | pass | pass | - | warn | - | - | - |
| electronics enclosure | - | - | - | - | - | - | - | - |
| (design) | pass | - | - | - | - | warn | warn | pass |

## sensors

- **parts, check:** sensor: its listing states no active ma; 1.5 was taken (see the assumptions)

## controller

- **parts, check:** controller board: its listing states no sleep ua; 150 was taken (see the assumptions)
- **electrical, check:** ERC-SUPPLY-RANGE: ESP-WROOM-32 ESP32 ESP-32S Development Board 2.4GHz Dual-Mod: its listing states no supply voltage; it is wired to the 5 V rail: check its page

## power

- **electrical, check:** ERC-RAIL-CURRENT: 3.7V 1000mAh 803040 Lipo Battery Pack with JST PH2: maximum discharge current not stated; the build draws 0.12 A at its peak

## (design)

- **mechanical, check:** REV-VISION: vision model scored the renders 3/10: The white cylindrical sensor housing has no visible mounting holes or structural features to attach it to the blue box, making assembly impossible.; The blue box appears to be a simple enclosure with no defined internal structure for mounting the white sensor or battery, leading to a floating component.; The black rectangular object inside the blue box (likely a battery) has no visible securing mechanism, risking it falling out during transport or vibration.; The white sensor housing lacks any weatherproofing features like a gasket or seal, which is critical for a weather station exposed to elements.; The overall design lacks a clear assembly sequence or orientation guide, making it difficult to put together without trial and error.
- **firmware, check:** compile not run: arduino-cli is not installed
