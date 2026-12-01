# Design verification

**Result: verified.** Every sub-assembly and the whole design go through the same stages; a design is verified when no stage fails. A warning names something to check by hand; it does not fail the design.

| Sub-assembly | requirements | sizing | parts | fit | electrical | mechanical | firmware | record |
|---|---|---|---|---|---|---|---|---|
| elastic launcher | - | pass | pass | - | - | - | - | - |
| ammunition | - | - | pass | - | - | - | - | - |
| frame or structure | - | - | - | - | - | - | - | - |
| (design) | pass | - | - | - | - | warn | - | pass |

## (design)

- **mechanical, check:** REV-VISION: vision model scored the renders 1/10: The Y-shaped geometry is structurally unsound for a slingshot frame; it lacks the necessary tension points and will likely snap under load.; The central junction is overly thick and bulky, creating a weak stress concentration point that will fail first.; The arm ends are too short and blunt, providing no secure attachment points for rubber bands or string.; The design is completely asymmetric, meaning it cannot be used as a functional tool.; There are no mounting holes or attachment features visible on the arms, making assembly impossible.
