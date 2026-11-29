"""electrical_circuits: DC/AC circuit analysis and small-circuit design.

Ohm's law and power, series/parallel R/L/C, dividers, bridges, delta-wye, Thevenin/maximum power, a DC and a
single-frequency AC network solver (modified nodal analysis), RC/RL/RLC transients, 555 timing, reactance and
impedance, AC/three-phase power and power-factor correction, waveform RMS values, first- and second-order
filters (Sallen-Key, multiple feedback, Butterworth/Chebyshev stage tables), op-amp stages, LED/Zener/diode/
BJT/MOSFET switching basics, rectifier ripple, AWG and metric wire data, conductor resistance, voltage drop,
NEC ampacity and overcurrent-protection sizing, fuse I^2t, E-series standard values and the resistor colour
code.
"""

DOMAIN_INFO = {
    "title": "Electrical circuits",
    "description": "Ohm's law and power, resistor/capacitor/inductor networks, dividers, bridges, DC and AC "
                   "network solvers, RC/RL/RLC transients, 555 timers, impedance, AC and three-phase power, "
                   "filters (RC, Sallen-Key, MFB, Butterworth/Chebyshev), op-amp stages, LEDs, diodes, Zener, "
                   "BJT/MOSFET switches, rectifiers, wire gauge (AWG, mm^2), conductor resistance, voltage "
                   "drop, NEC ampacity, fuses/breakers, E-series values and resistor colour code.",
}
