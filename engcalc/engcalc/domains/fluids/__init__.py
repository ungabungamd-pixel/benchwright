"""Fluid mechanics domain: fluid properties (water, gases, air, standard atmosphere), hydrostatics, Reynolds number,
pipe and duct flow (Darcy-Weisbach with Colebrook / Churchill / Swamee-Jain / Haaland, minor losses, type-2 and
type-3 pipe problems, laminar flow, Hazen-Williams, water hammer), pumps and fans (power, affinity laws, specific
speed, NPSH, operating point), flow meters (ISO 5167 orifice, venturi, nozzles; generic dp meter; weirs), external
flow (drag, lift, sphere drag, terminal velocity, flat-plate boundary layer), compressible flow (speed of sound,
isentropic relations, normal shock, choked gas flow) and open-channel flow (Manning, critical depth).

Modules:
    _refs.py        citations shared by the modules (no calculators)
    _num.py         numerical helpers: bracketed root finding, Colebrook solver, friction-factor correlations
    properties.py   water / gas / air / standard atmosphere / viscosity conversion
    statics.py      hydrostatic pressure, manometer, buoyancy, force on a submerged plane, capillary rise
    flow.py         continuity, Reynolds number, hydraulic diameter, Bernoulli, dynamic pressure, tank draining
    pipes.py        friction factor, pipe pressure drop, solve-for-flow, solve-for-diameter, minor losses, area
                    changes, laminar (Hagen-Poiseuille), Hazen-Williams, water hammer, pipe schedule, ducts
    pumps.py        pump/fan power, affinity laws, specific speed, NPSH available, operating point, hydraulic
                    cylinder
    meters.py       ISO 5167 orifice / venturi / nozzle, generic differential-pressure meter, weirs
    external.py     drag, lift, sphere drag coefficient, terminal velocity, flat-plate boundary layer
    compressible.py speed of sound, isentropic flow, normal shock, choked (critical) gas flow
    openchannel.py  Manning uniform flow, critical depth
    tables/         water_saturated (NIST), gases_1atm (NIST), co2_saturation (NIST), pipe_roughness,
                    minor_loss_k, pipe_schedule
"""

DOMAIN_INFO = {
    "title": "Fluid mechanics",
    "description": "Fluid properties (water, steam, gases, air, standard atmosphere), hydrostatics and buoyancy, "
                   "Reynolds number, pipe and duct pressure drop (Darcy-Weisbach, Colebrook, Churchill, minor "
                   "losses), pipe sizing, pumps and fans (power, affinity laws, NPSH), ISO 5167 flow meters, drag "
                   "and terminal velocity, compressible flow (isentropic, normal shock, choked flow) and "
                   "open-channel flow.",
}
