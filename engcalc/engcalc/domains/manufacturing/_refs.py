"""Sources for the manufacturing domain (this module defines no calculators).

One string per work; cite(...) adds the locator. URLs are given only for public pages that were opened and read
while building this domain (accessed 2026).
"""
from __future__ import annotations

from engcalc.core import cite

# ---------------------------------------------------------------------------------------------- textbooks
GROOVER4 = ("M. P. Groover, Fundamentals of Modern Manufacturing: Materials, Processes, and Systems, 4th ed., "
            "John Wiley & Sons (2010)")
KALPAKJIAN6 = ("S. Kalpakjian, S. R. Schmid, Manufacturing Engineering and Technology, 6th ed., Pearson Prentice "
               "Hall (2010)")
ALTINTAS2 = ("Y. Altintas, Manufacturing Automation: Metal Cutting Mechanics, Machine Tool Vibrations, and CNC "
             "Design, 2nd ed., Cambridge University Press (2012)")
INCROPERA7 = ("F. P. Incropera, D. P. DeWitt, T. L. Bergman, A. S. Lavine, Fundamentals of Heat and Mass "
              "Transfer, 7th ed., John Wiley & Sons (2011)")
GIBSON_ASHBY2 = ("L. J. Gibson, M. F. Ashby, Cellular Solids: Structure and Properties, 2nd ed., Cambridge "
                 "University Press (1997)")
MONTGOMERY_RUNGER6 = ("D. C. Montgomery, G. C. Runger, Applied Statistics and Probability for Engineers, 6th ed., "
                      "John Wiley & Sons (2014)")
MONTGOMERY_SQC7 = "D. C. Montgomery, Introduction to Statistical Quality Control, 7th ed., John Wiley & Sons (2013)"
FISCHER2 = "B. R. Fischer, Mechanical Tolerance Stackup and Analysis, 2nd ed., CRC Press (2011)"

# ---------------------------------------------------------------------------------------------- papers
TAYLOR1907 = "F. W. Taylor, On the Art of Cutting Metals, Transactions of the ASME 28 (1907) 31-350"
MERCHANT1945 = ("M. E. Merchant, Mechanics of the Metal Cutting Process, I. Orthogonal Cutting and a Type 2 Chip; "
                "II. Plasticity Conditions in Orthogonal Cutting, J. Appl. Phys. 16 (1945) 267-275 and 318-324")
KIENZLE1952 = ("O. Kienzle, Die Bestimmung von Kraeften und Leistungen an spanenden Werkzeugen und "
               "Werkzeugmaschinen, VDI-Z 94 (1952) 299-305")
DESHPANDE2001 = ("V. S. Deshpande, M. F. Ashby, N. A. Fleck, Foam topology: bending versus stretching dominated "
                 "architectures, Acta Materialia 49 (2001) 1035-1040")
BENDER1962 = ("A. Bender, Benderizing Tolerances - A Simple Practical Probability Method of Handling Tolerances "
              "for Limit-Stack-Ups, Graphic Science (December 1962)")
CHVORINOV1940 = "N. Chvorinov, Theorie der Erstarrung von Gussstuecken, Giesserei 27 (1940)"

# ---------------------------------------------------------------------------------------------- standards
ISO294_4 = ("ISO 294-4:2018, Plastics - Injection moulding of test specimens of thermoplastic materials - "
            "Part 4: Determination of moulding shrinkage")
ISO_TR18491 = "ISO/TR 18491:2015, Welding and allied processes - Guidelines for measurement of welding energies"
EN1011_1 = ("EN 1011-1:2009, Welding - Recommendations for welding of metallic materials - Part 1: General "
            "guidance for arc welding")

# ---------------------------------------------------------------------------------------------- web / vendor
SANDVIK_TURN_URL = ("https://www.sandvik.coromant.com/en-gb/knowledge/machining-formulas-definitions/"
                    "general-turning-formulas-definitions")
SANDVIK_DRILL_URL = ("https://www.sandvik.coromant.com/en-gb/knowledge/machining-formulas-definitions/"
                     "drilling-formulas-definitions")
SANDVIK_MILL_URL = ("https://cdn.sandvik.coromant.com/files/sitecollectiondocuments/services/metal-cutting-e-learning/"
                    "formulas-and-definitions/formulas-and-deinitions-for-milling-metric-enu.pdf")
SANDVIK_KC_URL = "https://www.sandvik.coromant.com/en-gb/knowledge/materials/specific-cutting-force"
ISCAR_MAT_URL = "https://www.iscar.com/lms/wp-content/uploads/2021/04/Materials-group.pdf"
SLIC3R_FLOW_URL = "https://manual.slic3r.org/advanced/flow-math"
BAYER_SNAP_URL = "https://fab.cba.mit.edu/classes/S62.12/people/vernelle.noel/Plastic_Snap_fit_design.pdf"
SSAB_HEAT_URL = "https://www.ssab.com/en/support/how-to-process/how-to-weld/welding-heat-input/heat-input"
MATHWORLD_POLYGON_URL = "https://mathworld.wolfram.com/RegularPolygon.html"

SANDVIK_TURN = cite("Sandvik Coromant, Turning formulas and definitions (web page), accessed 2026",
                    "vc = Dm*pi*n/1000; n = vc*1000/(pi*Dm); Q = vc*ap*fn [cm^3/min]; "
                    "Pc = vc*ap*fn*kc/(60*10^3) [kW]; Tc = lm/(fn*n) [min]", url=SANDVIK_TURN_URL)
SANDVIK_DRILL = cite("Sandvik Coromant, Drilling formulas and definitions (web page), accessed 2026",
                     "vf = fn*n; Q = Dc*fn*vc/4 [cm^3/min]; Pc = fn*vc*Dc*kc/(240*10^3) [kW]; "
                     "Mc = Pc*30*10^3/(pi*n) [N*m]; Ff ~ 0.5*kc*(Dc/2)*fn*sin(kr) [N]; "
                     "kc = kc1*(fz*sin kr)^-mc*(1 - gamma0/100)", url=SANDVIK_DRILL_URL)
SANDVIK_MILL = cite("Sandvik Coromant, Formulas and definitions for milling - METRIC (PDF, 2015)",
                    "vc = pi*Dcap*n/1000; fz = vf/(n*zc); Q = ap*ae*vf/1000 [cm^3/min]; "
                    "Pc = ae*ap*vf*kc/(60*10^6) [kW]; Mc = Pc*30*10^3/(pi*n) [N*m]", url=SANDVIK_MILL_URL)
SANDVIK_KC = cite("Sandvik Coromant, Specific cutting force (web page), accessed 2026",
                  "kc1 = cutting force for a chip of 1 mm^2 cross-section and 1 mm thickness, valid for a neutral "
                  "insert (rake angle 0 deg); a more positive rake lowers kc", url=SANDVIK_KC_URL)
KIENZLE = cite(KIENZLE1952, "specific cutting force law kc = kc1.1 * h^(-mc)")
ALTINTAS_MILL = cite(ALTINTAS2, "Ch. 2 (mechanics of milling: chip thickness h(phi) = c*sin(phi), c = feed per "
                                "tooth; immersion (engagement) angle from radial depth)")
SLIC3R = cite("Slic3r Manual, Flow Math (web page), accessed 2026",
              "extrusion cross-section = rectangle with semicircular ends; spacing = extrusion_width - "
              "layer_height*(1 - pi/4); bridge flow = (nozzle_diameter/2)^2*pi", url=SLIC3R_FLOW_URL)
BAYER_SNAP = ("Bayer MaterialScience LLC, Snap-Fit Joints for Plastics - A Design Guide, Pittsburgh PA (copy hosted "
              "by MIT, accessed 2026)")
SSAB_HEAT = cite("SSAB, How to weld - Welding heat input (web page), accessed 2026",
                 "thermal efficiency k: MMA 0.8, MAG (all types) 0.8, SAW 1.0, TIG 0.6 (approximate values)",
                 url=SSAB_HEAT_URL)
MATHWORLD_POLYGON = cite("E. W. Weisstein, Regular Polygon, MathWorld - A Wolfram Web Resource, accessed 2026",
                         "inradius r = R*cos(pi/n), side a = 2*R*sin(pi/n) for circumradius R",
                         url=MATHWORLD_POLYGON_URL)


def groover(locator: str, note: str = ""):
    return cite(GROOVER4, locator, note=note)


def kalpakjian(locator: str, note: str = ""):
    return cite(KALPAKJIAN6, locator, note=note)


def bayer(locator: str, note: str = ""):
    return cite(BAYER_SNAP, locator, url=BAYER_SNAP_URL, note=note)
