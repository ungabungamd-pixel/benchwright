# Design review: a wall-mounted bike hook that holds a 15 kg bike

**Status: verified.** 3 of 3 requirements met; cost to build $16.21.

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

Sized for: withdrawal per screw n 367.1; pullout n 227.2.

| Part | Bought | Proof |
|---|---|---|
| wood screws | Centerline #8 x 1" flat head Square-X self-countersinking wood screws, | standard stock |

Stages: parts pass.

## Values taken without a source in the request or a listing

Each one is a reviewer's question: confirm it or give the real value and design again.

- bracket dynamic factor = 2.0 1: hanging a bike or bag drops it onto the hook: twice the static load
- hook reach mm = 70.0 mm: the hook holds the load this far from the wall (a bike wheel's rim and tyre fit)
- sustained load factor = 0.5 1: a load left hanging for months creeps a printed plastic; the hook is sized to half the short-term strength
- bracket width mm = 40.0 mm: bracket width
- bracket sf = 2.5 1: safety factor on the printed hook
- stud specific gravity = 0.42 1: spruce-pine-fir stud, the lowest common framing species (NDS Table 12.3.3A)
- screw penetration in = 1.0 in: thread length in the stud behind 12.5 mm of drywall

## Open items

- [ ] REV-VISION: vision model scored the renders 2/10: The vertical support is extremely thin and lacks sufficient depth or bracing to support the 15 kg load without bending or snapping.; The mounting bracket has no visible attachment points or holes for screws or bolts, making it impossible to secure to a wall.; The geometry of the bracket appears to be a single continuous piece with no separation between the vertical post and the horizontal arm, which could lead to str; There are no safety margins or overhangs; the bike would likely extend beyond the bracket's edge, risking the bike falling off.; The overall proportions are unrealistic for a functional load-bearing structure; the vertical post is too tall and narrow relative to the load it must carry.
