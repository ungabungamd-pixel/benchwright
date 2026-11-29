"""Citations shared by the fluids modules (no calculators here).

Locators are given at the level the author could verify: chapter/section/table names. Where a locator was written
from memory and not checked against the printed page, the calculator using it is tagged 'medium' confidence.
"""
from __future__ import annotations

from engcalc.core import cite

WHITE8 = "F. M. White, Fluid Mechanics, 8th ed., McGraw-Hill Education (2016)"
CENGEL4 = ("Y. A. Cengel, J. M. Cimbala, Fluid Mechanics: Fundamentals and Applications, 4th ed., McGraw-Hill "
           "Education (2018)")
CIMBALA_08D = "https://www.me.psu.edu/cimbala/me320/Lesson_Notes/Fluid_Mechanics_Lesson_08D.pdf"
CIMBALA_08E = "https://www.me.psu.edu/cimbala/me320/Lesson_Notes/Fluid_Mechanics_Lesson_08E.pdf"
CIMBALA_08F = "https://www.me.psu.edu/cimbala/me320/Lesson_Notes/Fluid_Mechanics_Lesson_08F.pdf"
CIMBALA_NOTES = "J. M. Cimbala, ME 320 Fluid Flow lesson notes, Penn State University (accessed 2026-11-27)"

USSA1976 = ("U.S. Standard Atmosphere, 1976, NOAA / NASA / U.S. Air Force, NOAA-S/T 76-1562, U.S. Government "
            "Printing Office, Washington DC (1976)")
NACA1135 = "Ames Research Staff, Equations, Tables, and Charts for Compressible Flow, NACA Report 1135 (1953)"
NIST_WEBBOOK = ("E. W. Lemmon, I. H. Bell, M. L. Huber, M. O. McLinden, Thermophysical Properties of Fluid Systems, "
                "in NIST Chemistry WebBook, NIST Standard Reference Database Number 69 (data retrieved 2026-11-27)")
NIST_URL = "https://webbook.nist.gov/chemistry/fluid/"

ISO5167_1 = ("ISO 5167-1:2003, Measurement of fluid flow by means of pressure differential devices inserted in "
             "circular cross-section conduits running full - Part 1: General principles and requirements")
ISO5167_2 = "ISO 5167-2:2003, Measurement of fluid flow by means of pressure differential devices - Part 2: Orifice plates"
ISO5167_3 = ("ISO 5167-3:2003, Measurement of fluid flow by means of pressure differential devices - Part 3: Nozzles "
             "and Venturi nozzles")
ISO5167_4 = "ISO 5167-4:2003, Measurement of fluid flow by means of pressure differential devices - Part 4: Venturi tubes"

COLEBROOK1939 = ("C. F. Colebrook, Turbulent flow in pipes, with particular reference to the transition region "
                 "between the smooth and rough pipe laws, J. Inst. Civil Engineers 11, 133-156 (1939)")
MOODY1944 = "L. F. Moody, Friction factors for pipe flow, Trans. ASME 66, 671-684 (1944)"
CHURCHILL1977 = ("S. W. Churchill, Friction-factor equation spans all fluid-flow regimes, Chemical Engineering "
                 "84(24), 91-92 (1977)")
SWAMEE_JAIN1976 = ("P. K. Swamee, A. K. Jain, Explicit equations for pipe-flow problems, J. Hydraulics Division "
                   "ASCE 102(HY5), 657-664 (1976)")
HAALAND1983 = ("S. E. Haaland, Simple and explicit formulas for the friction factor in turbulent pipe flow, "
               "J. Fluids Engineering 105(1), 89-90 (1983)")
CRANE_TP410 = "Crane Co., Flow of Fluids Through Valves, Fittings, and Pipe, Technical Paper No. 410 (2009)"
WILLIAMS_HAZEN1920 = "G. S. Williams, A. Hazen, Hydraulic Tables, 3rd ed., John Wiley & Sons (1920)"
WYLIE_STREETER1993 = "E. B. Wylie, V. L. Streeter, Fluid Transients in Systems, Prentice Hall (1993)"
HUEBSCHER1948 = ("R. G. Huebscher, Friction equivalents for round, square and rectangular ducts, ASHVE "
                 "Transactions 54, 101-118 (1948)")
ASHRAE_F2017 = "ASHRAE Handbook - Fundamentals, SI edition, ASHRAE (2017)"
CLIFT1978 = "R. Clift, J. R. Grace, M. E. Weber, Bubbles, Drops, and Particles, Academic Press (1978)"
WHITE_VFF3 = "F. M. White, Viscous Fluid Flow, 3rd ed., McGraw-Hill (2006)"
STOKES1851 = ("G. G. Stokes, On the effect of the internal friction of fluids on the motion of pendulums, "
              "Trans. Cambridge Philosophical Society 9, 8-106 (1851)")
ESPOSITO7 = "A. Esposito, Fluid Power with Applications, 7th ed., Pearson Prentice Hall (2009)"

# ---- frequently used citation objects ----------------------------------------------------------------------------
DARCY = cite(WHITE8, "Ch. 6, Darcy-Weisbach head loss h_f = f (L/d) V^2/(2 g); laminar f = 64/Re_d")
CONTINUITY = cite(WHITE8, "Ch. 3, conservation of mass for steady incompressible flow, Q = V A")
REYNOLDS = cite(CENGEL4, "Ch. 8, Sec. 8-2 (Reynolds number Re = rho V D / mu; laminar < ~2300, turbulent > ~4000 "
                         "in round pipes)")
HYDROSTATICS = cite(WHITE8, "Ch. 2, hydrostatic pressure distribution p = p_a + rho g h")
BERNOULLI = cite(WHITE8, "Ch. 3, Bernoulli equation and steady-flow energy equation with head loss and pump head")
CEN_MINOR = cite(CENGEL4, "Ch. 8, minor losses h_L = K_L V^2/(2g); Table 8-4 (loss coefficients)", CIMBALA_08F)
CEN_ROUGH = cite(CENGEL4, "Ch. 8, Table 8-2 (equivalent roughness of new commercial pipes) and Moody chart",
                 CIMBALA_08E)
COLEBROOK = cite(COLEBROOK1939, "Colebrook formula 1/sqrt(f) = -2 log10(eps/(3.7 D) + 2.51/(Re sqrt(f))) (as "
                                "used for the Moody chart, Moody 1944)")
CHURCHILL = cite(CHURCHILL1977, "Eq. for f over all regimes: f = 8[(8/Re)^12 + (A+B)^-1.5]^(1/12)",
                 note="equation form verified against Cimbala ME 320 Lesson 08E")
SWAMEE_JAIN = cite(SWAMEE_JAIN1976, "explicit friction factor f = 0.25/[log10(eps/(3.7D) + 5.74/Re^0.9)]^2, "
                                    "1e-6 <= eps/D <= 1e-2, 5000 <= Re <= 1e8")
HAALAND = cite(HAALAND1983, "1/sqrt(f) = -1.8 log10[(eps/D/3.7)^1.11 + 6.9/Re]")
SI_G0 = "standard acceleration of gravity g_n = 9.80665 m/s^2 (3rd CGPM 1901; engcalc constants.G0)"
