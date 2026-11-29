"""Manufacturing: 3D printing (FDM/FFF), machining (speeds, feeds, power, tool life), sheet metal (bending,
blanking, drawing), injection molding basics, welding heat input, casting solidification and tolerance analysis.

Process formulas follow named textbooks (Groover 4e, Kalpakjian & Schmid 6e, Altintas 2e, Incropera 7e),
tool-maker formula sheets (Sandvik Coromant), the Slic3r flow model, the Bayer snap-fit design guide and the
standards named in each calculator. Every table row carries its citation and confidence; rows that could not be
checked are tagged 'unverified' and hidden by default.
"""

DOMAIN_INFO = {
    "title": "Manufacturing (3D printing, machining, sheet metal, molding, welding, tolerances)",
    "description": "FDM/FFF extrusion flow and max print speed, wall/perimeter thickness, filament length/mass, "
                   "printed-part mass and cost, shrinkage/scale compensation, polygon hole compensation, "
                   "dimensional calibration fits, extruder e-steps/flow calibration, infill (cellular solid) "
                   "stiffness/strength scaling, snap-fit cantilevers; machining speeds and feeds (cutting speed, "
                   "rpm, feed per tooth, chip thinning), metal removal rate, cutting power and torque for turning, "
                   "milling and drilling (Kienzle kc1/mc table), turning surface finish, Taylor tool life, "
                   "economic cutting speed, Merchant orthogonal cutting, tapping feed, ball-nose scallop height, "
                   "acceleration-limited move time; sheet metal bend allowance/deduction, "
                   "K-factor, flat length, bending force, springback, minimum bend radius, blanking/punching force "
                   "and clearance, deep drawing; injection molding clamp force and cooling time; weld heat input; "
                   "Chvorinov casting solidification; statistical tolerance stack-up and process capability.",
}
