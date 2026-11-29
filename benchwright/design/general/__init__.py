"""The general design path: any hardware project that is not a drone or a bought RC car.

Every project takes the same five stages, whatever it is:

   1 breakdown    the project's sub-assemblies (planner model, checked against the request, the archetype notes
                  and sources online; rules when no model runs)
   2 parts        each sub-assembly's parts and what each one does, checked the same way
   3 selection    actuators, sensors, controller and power per sub-assembly, from the requirements and engcalc
   4 housing      the model picks layout and features; code draws the enclosure or frame in CadQuery from the
                  chosen parts' real dimensions
   5 review       hard geometry checks (clearance, wall thickness, fits, mounting holes, interference, printer bed)
                  and a vision model scoring the renders

The rules are the same as on the drone and ground paths: every number comes from an engcalc calculator (or a
learned formula that passed its own checks), every stated requirement is a must-pass check, a request with no budget
gets the cheapest design that does the job, and a value nothing gave is never guessed into a pass.
"""
from .spec import GeneralSpec, build_spec  # noqa: F401
