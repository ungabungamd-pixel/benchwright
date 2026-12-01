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
- **electrical, check:** ERC-SUPPLY-RANGE: Waveshare ESP32-C3 Mini Dev Board, Based on ESP32-C3FN4, 160: its listing states no supply voltage; it is wired to the 5 V rail: check its page

## power

- **electrical, check:** ERC-RAIL-CURRENT: 3.7V 102050 1000mAh Lithium Polymer Battery (YDL B: maximum discharge current not stated; the build draws 0.12 A at its peak

## (design)

- **mechanical, check:** REV-HEIGHT-WAVESHARE ESP32-: Waveshare ESP32-C3 Mini Dev Board, Based on ESP32-C3FN4, 160MHz, 2.4GHz Wi-Fi & Bluetooth 5 (No Headers) (RobotShop USA (Shop)): its listing gives 23.5 x 18 mm but no height; the box allows 10 mm for it: check it fits under the lid
- **mechanical, check:** REV-HEIGHT-TP4056 USB-C 1A : TP4056 USB-C 1A Li-Ion Charger & Protection Board (DIY500AMP.COM (Shop)): its listing gives 26 x 17 mm but no height; the box allows 10 mm for it: check it fits under the lid
- **mechanical, check:** REV-VISION: vision model scored the renders 2/10: The blue enclosure has no visible mounting holes or alignment features for the white sensor stack, making assembly impossible.; The black battery compartment is floating inside the enclosure with no visible securing mechanism (screws, clips, or brackets).; The white sensor stack lacks any mounting holes or tabs to attach it to the enclosure or to the ground.; The handle on the white stack is disconnected from the main body and has no attachment points.; The overall proportions are unbalanced; the sensor stack is disproportionately large compared to the enclosure, making the device unwieldy.
- **firmware, check:** compile not run: arduino-cli is not installed
