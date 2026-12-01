# Design verification

**Result: verified.** Every sub-assembly and the whole design go through the same stages; a design is verified when no stage fails. A warning names something to check by hand; it does not fail the design.

| Sub-assembly | requirements | sizing | parts | fit | electrical | mechanical | firmware | record |
|---|---|---|---|---|---|---|---|---|
| lift | - | pass | pass | warn | pass | - | - | - |
| navigation | - | - | pass | - | - | - | - | - |
| gripper | - | - | pass | - | - | - | - | - |
| radio control link | - | - | pass | pass | - | - | - | - |
| controller | - | - | - | - | - | pass | - | - |
| power | - | - | - | - | - | - | - | - |
| (design) | pass | - | - | - | - | warn | pass | pass |

## lift

- **fit, check:** battery-lead: the battery plugs into the speed controller's power lead: HRB 6S 22.2V 7000mAh 100C XT90 Graphene  / FT-BLS60A 4in1 60A 2-6S BLHeli_S ESC (Fp (speed controller listing does not state its connector; check it matches before buying)

## (design)

- **mechanical, check:** REV-VISION: vision model scored the renders 2/10: No visible motor mounts or structural attachment points between the red box and the arms, making it impossible to secure the components.; The propeller blades are floating in space with no connection to the arms or motor housing, indicating a missing mechanical linkage.; The overall proportions are unrealistic; the arms appear too thin and long relative to the body, which would likely lead to excessive vibration and instability.; There is no indication of a landing gear or protective frame, which is critical for a litter-picking drone that needs to interact with the ground.; The design lacks any symmetry or balance considerations, suggesting that the weight distribution would be uneven and the drone would be uncontrollable in flight
