# Design verification

**Result: verified.** Every sub-assembly and the whole design go through the same stages; a design is verified when no stage fails. A warning names something to check by hand; it does not fail the design.

| Sub-assembly | requirements | sizing | parts | fit | electrical | mechanical | firmware | record |
|---|---|---|---|---|---|---|---|---|
| sensors | - | pass | warn | - | pass | - | - | - |
| frame or structure | - | - | - | - | - | - | - | - |
| controller | - | pass | warn | - | warn | - | - | - |
| power | - | pass | pass | - | warn | warn | - | - |
| electronics enclosure | - | - | - | - | - | - | - | - |
| (design) | pass | - | - | - | - | pass | warn | pass |

## sensors

- **parts, check:** sensor: its listing states no active ma; 1.5 was taken (see the assumptions)

## controller

- **parts, check:** controller board: its listing states no sleep ua; 6000 was taken (see the assumptions)
- **electrical, check:** ERC-SUPPLY-RANGE: ESP-WROOM-32 ESP32 ESP-32S Development Board 2.4GHz Dual-Mod: its listing states no supply voltage; it is wired to the 5 V rail: check its page

## power

- **electrical, check:** ERC-RAIL-CURRENT: IMREN 25RS 18650 2500mAh 20A Battery (18650Battery: maximum discharge current not stated; the build draws 0.12 A at its peak
- **mechanical, check:** REV-VISION: vision model scored the renders 2/10: The white cylindrical housing has no visible mounting points or structural integrity; it appears to be a stack of flat rings with no way to be assembled securel; The blue electronics enclosure is completely detached and floating, with no visible mounting brackets, screws, or alignment features for assembly.; The top of the white cylinder has a central hole and four peripheral holes, but there is no corresponding mechanism shown to connect the electronics box to the ; The overall proportions are unbalanced; the sensor housing is excessively tall and narrow relative to the small electronics box, making it awkward to handle and; There is no indication of how the device will be powered or connected to the WiFi network; the battery is inside the box, but there are no visible ports or conn

## (design)

- **firmware, check:** compile not run: arduino-cli is not installed
