"""materials domain: cited material property tables and material-derived calculators.

Tables (tables/*.json, ids materials.<name>):
    metals          aluminium alloys, carbon/alloy steels, stainless steels, titanium, copper, brass
    fdm_filaments   3D-printing filaments (PLA, PETG, ABS, ASA, PC, TPU, nylon, nylon-CF), printed-specimen data
    polymers_bulk   common bulk (moulded) polymers, textbook property RANGES
    nonmetals       glass (soda-lime, borosilicate) and an FR-4 PCB laminate
    wood_clear      clear-wood strength of US species, green and 12 % moisture content
    wood_mp         intersection moisture content Mp for the wood moisture adjustment

Calculators: property lookups for every table, a universal text lookup, and derived calculations (thermal
expansion, thermal stress, CTE mismatch, bimetal curvature, specific stiffness/strength and lightweight
comparison, rule of mixtures, thermal diffusivity, part mass, wood moisture adjustment and density, UTS from
Brinell hardness).
"""

DOMAIN_INFO = {
    "title": "Materials: property tables and material-derived calculations",
    "description": "Cited property tables for metals (aluminium, steels, stainless, titanium, copper, brass), "
                   "3D-printing filaments (PLA, PETG, ABS, ASA, PC, TPU, nylon), bulk polymers, glass, FR-4 and "
                   "wood; plus thermal expansion, thermal stress, CTE mismatch, bimetal curvature, specific "
                   "stiffness/strength (Ashby indices), rule of mixtures, thermal diffusivity, part mass and wood "
                   "moisture adjustment.",
}
