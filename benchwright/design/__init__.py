"""Benchwright Design: one sentence in ("a quadcopter that carries a 300 g camera for 15 minutes"), a checked
hardware design out: sized parts bought off the shelf, a power board, printable chassis parts, a wiring harness,
DFM and flight checks, renders, a step-by-step assembly manual and a bill of materials.

Stages (each one a function of the design state; every number comes from an engcalc calculator):
    1  requirements    sentence -> DesignSpec (LLM, schema-locked; or the rule parser offline)
    2  concept         airframe class, rotor count and layout, prop size range
    3  propulsion      size motors, props and battery from the thrust and energy budget; parts from the catalog
    4  power           battery C-rate, wire gauges, control architecture (FC, ESC, receiver, GPS)
    5  layout          place motors, stack, battery and payload; centre of gravity
    6  board           power distribution board sized from the layout (netlist, checks, KiCad files)
    7  chassis         printable frame parts sized by arm stress and deflection; STEP / STL / 3MF
    8  harness         wire routes, lengths and bend radii
    9  verify          mass and CoG recheck, thrust-to-weight, flight time, prop clearance, DFM, interference
   10  optimise        variants scored on cost, performance, mass and looks (vision model on renders)
   11  deliver         renders, print plate, PCB view, assembly manual, BOM, report
"""
