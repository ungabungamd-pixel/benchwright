"""Fatigue and fracture: stress-life (S-N) estimates, Marin endurance-limit factors, mean-stress criteria
(Goodman, Soderberg, Gerber, ASME-elliptic, Langer, Smith-Dolan), notch sensitivity and fatigue notch factors,
theoretical stress concentration factors (Kt) for common geometries, cumulative damage (Miner, rainflow
counting, Eurocode 3 detail categories), strain-life (Coffin-Manson, Morrow, SWT, Neuber), linear-elastic
fracture mechanics (K, critical crack size, plastic zone, ASTM E399 checks, Paris-law crack growth) and
reliability-based safety factors (stress-strength interference, design factor for a reliability goal).

Modules
    _refs.py        shared citations and numeric helpers (no calculators)
    endurance.py    Marin factors, endurance limit, fatigue-strength fraction f, S-N line, Basquin
    mean_stress.py  fluctuating-stress safety factors, finite life with mean stress, brittle (Smith-Dolan),
                    combined-loading von Mises stresses, Kfm (notch mean-stress factor)
    damage.py       Palmgren-Miner, S-N spectrum damage, ASTM E1049 rainflow counting, rainflow damage,
                    EN 1993-1-9 fatigue resistance of welded/structural details
    notch.py        notch sensitivity q and Kf (Neuber, Heywood), Kt curve fits for shafts, bars and plates,
                    Shigley Table 7-1 first-iteration Kt
    fracture.py     stress intensity K, critical crack size / stress, Irwin plastic zone, ASTM E399 size
                    validity, C(T) and SE(B) specimen K, Paris-law crack-growth life
    strain_life.py  Coffin-Manson strain-life (with Morrow / SWT mean-stress forms), Neuber notch-root
                    stress and strain with a Ramberg-Osgood cyclic curve
    reliability.py  stress-strength interference (normal, lognormal), design factor for a reliability goal
    tables/*.json   Marin surface/temperature/reliability factors, Paris constants, Heywood parameters,
                    first-iteration Kt, fatigue ratios, EN 1993-1-9 partial factors, ASTM minimum steel
                    strengths, plane-strain fracture toughness

Primary verified source: Budynas & Nisbett, Shigley's Mechanical Engineering Design, 8th ed. (2008),
Chapters 6 and 7 (publisher's free sample chapters, text checked line by line).
"""

DOMAIN_INFO = {
    "title": "Fatigue and fracture (S-N, Marin, Goodman/Gerber, Kt/Kf, Miner, rainflow, LEFM, reliability)",
    "description": "Endurance limit with Marin factors (surface, size, load, temperature, reliability); fatigue "
                   "strength fraction and S-N line; Basquin; fatigue safety factors for fluctuating stress "
                   "(modified Goodman, Soderberg, Gerber, ASME-elliptic, Langer first-cycle yield, Smith-Dolan "
                   "for cast iron); finite life with mean stress (Goodman, Gerber, Soderberg, Morrow, SWT); "
                   "combined bending/axial/torsion von Mises fatigue stresses; notch sensitivity (Neuber, "
                   "Heywood) and fatigue notch factor Kf; stress concentration factors Kt for shaft shoulder "
                   "fillets, shaft U-grooves, flat-bar fillets and notches, plate holes, elliptical holes, "
                   "keyseats and ring grooves; Palmgren-Miner damage; ASTM E1049 rainflow counting; "
                   "Eurocode 3 (EN 1993-1-9) weld detail fatigue; strain-life (Coffin-Manson, Morrow, SWT) and "
                   "Neuber notch strain; stress intensity factor K, critical crack length, plastic zone, "
                   "ASTM E399 validity and specimen K; Paris-law crack growth life; stress-strength "
                   "interference reliability and reliability-based design factor.",
}
