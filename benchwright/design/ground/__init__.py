"""Ground vehicles: a request for a car, truck or rover goes here instead of the drone stages.

The same rules hold as for drones: every number comes from an engcalc calculator or a page read and dated in the
catalog, every stated requirement is a must-pass check, a request without a budget gets the cheapest design that
meets every requirement, and a value no page gave is never guessed into a pass.
"""
from .spec import GroundSpec, build_spec, is_ground  # noqa: F401
