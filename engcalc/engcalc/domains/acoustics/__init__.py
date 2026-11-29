"""Acoustics and noise control.

Sound levels and decibel arithmetic, frequency weightings and bands, propagation outdoors (spreading, ISO 9613
atmospheric absorption, barriers), room acoustics (Sabine / Eyring / Millington reverberation, room constant,
modes), sound insulation (mass law, coincidence, double walls, composite walls, STC / Rw ratings, room-to-room
level difference, enclosures, mufflers), absorbers (Helmholtz, perforated, panel, porous Delany-Bazley), noise
criteria (NC, NR) and occupational noise exposure (OSHA / NIOSH dose, hearing-protector NRR).

Sound PRESSURE levels are declared in 'dBSPL' (re 20 uPa, ISO 1683), so '70 dB', '70 dBSPL' and '0.063 Pa' are
all accepted. Generic levels (sums of levels, sound power levels re 1 pW, transmission losses) are declared in
'dB'. A-weighted levels are passed as plain dB values: write '85 dB', not '85 dBA' (the core units engine has no
dBA unit).
"""

DOMAIN_INFO = {
    "title": "Acoustics, noise control and soundproofing",
    "description": "Decibel addition/subtraction, Leq, SPL/intensity/power levels, A/C weighting, octave bands, "
                   "distance attenuation, ISO 9613 air absorption, barriers, reverberation time (Sabine/Eyring/"
                   "Millington), room modes, absorption tables, mass law, coincidence, double walls, composite "
                   "walls, STC and Rw ratings, enclosures, mufflers, Helmholtz/panel/perforated/porous absorbers, "
                   "NC/NR criteria, OSHA/NIOSH noise dose and hearing-protector NRR.",
}
