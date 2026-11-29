"""power_motors domain: batteries, regulators/DC-DC converters, PoE power budgets, DC/BLDC/stepper/servo and
induction motors, gearmotor and robot-drive sizing, and photovoltaic (solar) basics.

Modules (all imported automatically):
    _refs.py        shared citations (one Citation object per source)
    batteries.py    capacity, C-rate, runtime, Peukert, pack design, internal resistance, charge time
    regulators.py   linear regulator dissipation/thermal, buck/boost/buck-boost design, feedback divider
    poe.py          IEEE 802.3 PoE class power and cable loss
    motors.py       motor constants, DC motor model, torque/power, RMS torque, winding temperature, BLDC/AC
    steppers.py     stepper resolution (steps/mm) and step rate
    multirotor.py   rotor hover power (momentum theory), propeller thrust from C_T/C_P, multirotor T/W
    drives.py       gearmotors, inertia matching, wheel drive, robot arm joint torque, servo speed, linear axes
    solar.py        PV module output (NOCT/STC), array and battery-bank sizing, cold string voltage
    tables/*.json   battery_chemistries, pv_rating_conditions, poe_classes, poe_types, winding_materials,
                    insulation_classes
"""

DOMAIN_INFO = {
    "title": "Power, batteries and motors",
    "description": "Batteries (capacity, C-rate, runtime, Peukert, Li-ion pack design, internal resistance, "
                   "charge time, duty-cycle battery life), linear and switching regulators (LDO dissipation and "
                   "junction temperature, buck/boost/buck-boost duty, inductor and capacitor sizing, feedback "
                   "dividers), PoE power, DC/BLDC/stepper/servo/induction motor torque-speed-current, gearmotor "
                   "and robot drive sizing (wheel torque, slope, acceleration, joint torque), and solar PV basics.",
}
