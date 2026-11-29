"""dynamics_vibration domain: kinematics, particle and rigid-body dynamics, mass moments of inertia, impact and
shock, single/multi-degree-of-freedom vibration, continuous systems (beams, strings, rods, plates), damping,
vibration isolation and absorbers, rotor balancing and random vibration.

Every module here is imported by the registry; private helpers live in modules starting with '_'
(_refs.py: shared citations, _num.py: stdlib numerics - root bracketing, Bessel series, elliptic integral).
"""

DOMAIN_INFO = {
    "title": "Dynamics and vibration",
    "description": "Kinematics (constant acceleration, projectiles, circular motion, slider-crank, four-bar, "
                   "two-link arm), particle and rigid-body dynamics (Newton, friction, energy, power, impulse, "
                   "collisions, rotation, flywheels, gyroscopes, tipping), mass moments of inertia, impact and "
                   "shock response, SDOF/2-DOF vibration, damping, isolation, absorbers, beam/plate/string natural "
                   "frequencies, critical speeds, rotor balancing (ISO 21940 grades, single/two-plane) and "
                   "random vibration (grms, Miles).",
}
