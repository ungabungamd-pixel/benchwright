# Design review: a wall-mounted bike hook that holds a 15 kg bike

**Status: verified.** 3 of 3 requirements met; cost to build $4.44.

## Sign-off

| Stage | Result | Reviewer checks |
|---|---|---|
| requirements | pass | each stated requirement against its measured value |
| sizing | pass | the load cases and margins each actuator and sensor was sized for |
| parts | pass | each part's listing states what it was bought for |
| fit | - | plugs, mount patterns, voltages and protocols between parts |
| electrical | - | rails, currents, logic levels, switching stages, I2C addresses, protection |
| mechanical | warn | printed parts: bed size, solids, walls, clearances, holes |
| firmware | - | the sketch matches the pin plan and compiles |
| record | pass | the run can be replayed to the same design |

## Sub-assemblies

### frame or structure (structure)

carries the loads and holds the other parts where they work

Stages: no check applies to it on its own (its printed parts are checked with the design's mechanical stage).

### wall fixings (fixings)

fasten the project to a wall or a stud

Sized for: withdrawal per screw n 237.5; pullout n 227.2; screw penetration in 0.65; screw grip mm 5.

| Part | Bought | Proof |
|---|---|---|
| wood screws | #8 x 1-1/2" Flat Head Phillips Wood Screw Zinc (US Bolt Kits (Shop)) | wood gauge 8; length mm 38.1 |

Stages: parts pass.

## Values taken without a source in the request or a listing

Each one is a reviewer's question: confirm it or give the real value and design again.

- bracket dynamic factor = 2.0 1: hanging a bike or bag drops it onto the hook: twice the static load
- hook reach mm = 70.0 mm: the hook holds the load this far from the wall (a bike wheel's rim and tyre fit)
- sustained load factor = 0.5 1: a load left hanging for months creeps a printed plastic; the hook is sized to half the short-term strength
- bracket width mm = 40.0 mm: bracket width
- bracket sf = 2.5 1: safety factor on the printed hook
- stud specific gravity = 0.42 1: spruce-pine-fir stud, the lowest common framing species (NDS Table 12.3.3A)
- drywall mm = 12.5 mm: 1/2 in drywall between the bracket and the stud

## Open items

- [ ] REV-VISION: vision model scored the renders 2/10: The vertical support beam is extremely thin relative to the load it must bear (15 kg bike), making it highly prone to bending or snapping under stress.; The horizontal mounting arm has no visible support structure or reinforcement, creating a large unsupported span that will likely sag or break.; The junction where the arm meets the vertical beam appears to be a simple fillet without any mechanical locking or bracing, which is insufficient for a heavy lo; The overall proportions are unbalanced; the arm is too long and narrow compared to the thickness of the vertical post, violating basic engineering principles fo; There are no mounting holes or attachment points visible on the vertical post, making it unclear how this single piece will be securely fixed to the wall.
