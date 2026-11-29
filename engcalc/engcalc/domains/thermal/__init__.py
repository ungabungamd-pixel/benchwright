"""Thermal domain: heat transfer for design work.

Conduction (walls, cylinders, spheres, composite layers, shape factors, contact and interface resistance, heat
generation), extended surfaces (straight, pin and annular fins, plate-fin and pin-fin heat sinks), convection (forced
external and internal flow, natural convection, enclosures, passive surface temperature with radiation, pool-boiling
critical heat flux), radiation (blackbody, exchange, enclosures, shields, view
factors), transient conduction (lumped, semi-infinite, one-term series), electronics cooling (junction temperature,
required heat-sink resistance, psi/theta measurements, thermal networks, PCB copper spreading and effective
conductivity, spreading resistance, Foster networks), heat exchangers (LMTD incl. condensers / evaporators,
effectiveness-NTU, rating, overall U), energy balances (sensible / latent heat, heating time, heating water through
ice / steam, fluid streams, mixing, Carnot limits) and property tables (air, water, solids, contact resistance,
emissivity, fouling, latent heats, typical h).

Not in this domain (other domains have them): IPC-2221 trace current / temperature rise ->
pcb_signal.trace_current_ipc2221; via thermal resistance -> pcb_signal.via_resistance_thermal; thermal expansion
-> materials.thermal_expansion and materials.cte_mismatch.
"""

DOMAIN_INFO = {
    "title": "Thermal / heat transfer",
    "description": "Conduction, fins and heat sinks, forced and natural convection, passive (convection + "
                   "radiation) surface temperature, boiling critical heat flux, radiation, transient heating "
                   "and cooling, electronics cooling (junction temperature, heat-sink sizing, thermal networks, PCB "
                   "copper spreading, spreading resistance, Foster transients), heat exchangers, energy balances, "
                   "and cited property tables for air, water and solids. NOT here: IPC-2221 trace heating "
                   "(pcb_signal.trace_current_ipc2221), via thermal resistance (pcb_signal.via_resistance_thermal), "
                   "thermal expansion (materials.thermal_expansion).",
}
