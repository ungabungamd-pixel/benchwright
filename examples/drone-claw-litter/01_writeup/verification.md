# Design verification

**Result: verified.** Every sub-assembly and the whole design go through the same stages; a design is verified when no stage fails. A warning names something to check by hand; it does not fail the design.

| Sub-assembly | requirements | sizing | parts | fit | electrical | mechanical | firmware | record |
|---|---|---|---|---|---|---|---|---|
| lift | - | pass | pass | warn | pass | - | - | - |
| navigation | - | - | pass | - | - | - | - | - |
| gripper | - | - | pass | - | - | - | - | - |
| radio control link | - | - | pass | pass | - | - | - | - |
| controller | - | - | - | - | - | - | - | - |
| power | - | - | - | - | - | - | - | - |
| (design) | pass | - | - | - | - | warn | pass | pass |

## lift

- **fit, check:** battery-lead: the battery plugs into the speed controller's power lead: HRB 6S 22.2V 7000mAh 100C XT90 Graphene  / FT-BLS60A 4in1 60A 2-6S BLHeli_S ESC (Fp (speed controller listing does not state its connector; check it matches before buying)

## (design)

- **mechanical, check:** REV-VISION: vision model scored the renders 2/10: The center hub is a floating block with no visible connection to the arms or motor mounts.; The arm structure is incomplete; one arm has a motor mount but no blade, while others lack structural definition.; The overall proportions are unrealistic for a functional drone, making it appear unstable and unbalanced.; There is no indication of how the claw mechanism or payload would be attached or secured.; The design lacks any structural integrity, as the arms appear to be single thin lines without thickness or support.
