"""Mechanics of solids: statics, stress and strain, section properties, beams, torsion, combined stress and
Mohr's circle, columns and buckling, thin/thick pressure vessels, rotating disks, flat plates, Hertz contact,
plane trusses.

Modules
    _refs.py        shared citations and numeric helpers (no calculators)
    sections.py     section properties (rectangle, round/tube, box, I, tee, composite, parallel axis)
    stress_strain.py axial members, elastic constants, Hooke's law, thermal stress with a gap, pins, rosettes,
                    generic elastic constants table
    transform.py    stress transformation, Mohr's circle, 3-D principal stresses, yield/fracture criteria,
                    combined loading
    beams.py        standard beam cases, superposition solvers, flexure, transverse shear, curved beams
    torsion.py      round shafts, shaft sizing, rectangular bars, thin-walled sections
    columns.py      Euler, Euler-Johnson, secant formula, AISC 360-16 Chapter E
    vessels.py      thin and thick (Lame) cylinders/spheres, rotating disks
    plates.py       circular and rectangular plates under uniform pressure
    contact.py      Hertz contact of spheres and cylinders
    statics.py      force resultants, plane truss solver, capstan (belt) friction, parabolic cables
    tables/*.json   elastic constants, column K factors, Euler C constants, plate coefficients, torsion
                    coefficients

Related calculators live in other domains (not duplicated here): press / shrink fits
(machine_elements.press_fit_lame), stress concentration factors (fatigue_fracture.kt_*), restrained thermal
stress without a gap (materials.thermal_stress), shaft power-torque-speed (dynamics_vibration.power_torque_speed),
friction coefficients (dynamics_vibration.friction_coefficients), impact on an elastic member
(dynamics_vibration.impact_on_spring), alloy-specific properties (materials.*).
"""

DOMAIN_INFO = {
    "title": "Mechanics of solids (statics, stress, beams, torsion, columns, vessels, plates, contact)",
    "description": "Section properties; axial, bending, shear and torsional stress; beam reactions, moments, "
                   "slopes and deflections for standard cases plus a multi-load superposition solver; "
                   "stress transformation, Mohr's circle, 3-D principal stresses, von Mises / Tresca / "
                   "Mohr failure criteria; Euler, Johnson, secant and AISC column buckling; thin and thick "
                   "(Lame) pressure vessels and rotating disks; circular and rectangular plates; Hertz contact; "
                   "statics (resultants, plane truss solver, belt friction, cables).",
}
