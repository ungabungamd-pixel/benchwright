"""pcb_signal: printed-circuit-board current capacity, impedance, signal integrity, power-delivery decoupling
and electrical spacing calculators.

Modules:
    current.py      IPC-2221 trace current / width / temperature rise, trace resistance, copper weight,
                    fusing current, trace inductance
    vias.py         via barrel resistance and thermal resistance, via current, via parasitics, stubs, lands
    impedance.py    microstrip (Hammerstad-Jensen, IPC-2141/AN-905), stripline (Wheeler, Cohn), coupled
                    stripline, differential microstrip, coplanar waveguide
    propagation.py  delay, electrical length, skew, L/C per length, loaded lines, edge rate, terminations
    losses.py       skin depth, dielectric loss, microstrip loss
    pdn.py          decoupling capacitor impedance, target impedance, bulk capacitance, plane capacitance,
                    via-pair loop inductance, plane cavity resonance, ground bounce
    spacing.py      IPC-2221B conductor spacing, IEC 60664-1 clearance and creepage
    tables/*.json   cited lookup tables (spacing tables, laminate permittivity)
"""

DOMAIN_INFO = {
    "title": "PCB design and signal integrity",
    "description": "PCB trace current capacity (IPC-2221), trace and via resistance, via current and "
                   "parasitics, microstrip/stripline/differential/coplanar impedance, propagation delay and "
                   "skew, terminations, line losses, decoupling and power-delivery impedance, and conductor "
                   "spacing / clearance / creepage (IPC-2221B, IEC 60664-1).",
}
