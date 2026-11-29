"""Shared citations and small numeric helpers for the fatigue_fracture domain (no calculators here).

Verification notes
- Shigley 8e Chapter 6 (pp. 257-345) and Chapter 7 (pp. 346-394) were read from the publisher's free sample
  chapters (URLs below). Every Shigley equation, table value and worked-example answer used in this domain was
  checked against that text.
- The Kt curve-fit coefficients (Pilkey 2005 / Roark 8e / Peterson 3e) were read from public transcriptions
  (amesweb.info, mechanicalc.com) of those books, not from the books themselves. Each set was checked for
  continuity at its h/r range boundary and against Kt values read from Peterson charts in Shigley's worked
  examples; one sign in a transcription failed the continuity check and was corrected (see notch.py).
  These calculators are therefore tagged 'medium'.
- Fracture-mechanics K expressions are classical results recorded from memory and cross-checked by their
  known limits (e.g. a/W -> 0 gives the infinite-plate value); they are tagged 'medium' unless noted.
"""
from __future__ import annotations

import math

from engcalc.core import RangeError, cite

# ---------------------------------------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------------------------------------
SHIGLEY8 = ("R. G. Budynas, J. K. Nisbett, Shigley's Mechanical Engineering Design, 8th ed., McGraw-Hill "
            "(2008)")
URL_CH6 = "https://highered.mheducation.com/sites/dl/free/0070668612/365766/chapter06.pdf"
URL_CH7 = "https://highered.mheducation.com/sites/dl/free/0070668612/365766/chapter07.pdf"


def shig6(locator: str, note: str = ""):
    """Citation into Shigley 8e Chapter 6 (Fatigue Failure Resulting from Variable Loading)."""
    return cite(SHIGLEY8, "Ch. 6, " + locator, url=URL_CH6, note=note)


def shig7(locator: str, note: str = ""):
    """Citation into Shigley 8e Chapter 7 (Shafts and Shaft Components)."""
    return cite(SHIGLEY8, "Ch. 7, " + locator, url=URL_CH7, note=note)


PILKEY_FSSM = ("W. D. Pilkey, Formulas for Stress, Strain, and Structural Matrices, 2nd ed., John Wiley & Sons "
               "(2005)")
ROARK8 = ("W. C. Young, R. G. Budynas, A. M. Sadegh, Roark's Formulas for Stress and Strain, 8th ed., "
          "McGraw-Hill (2012)")
PETERSON3 = ("W. D. Pilkey, D. F. Pilkey, Peterson's Stress Concentration Factors, 3rd ed., John Wiley & Sons "
             "(2008)")
KIRSCH1898 = ("G. Kirsch, Die Theorie der Elastizitaet und die Beduerfnisse der Festigkeitslehre, Zeitschrift "
              "des Vereines deutscher Ingenieure 42, 797-807 (1898)")
INGLIS1913 = ("C. E. Inglis, Stresses in a plate due to the presence of cracks and sharp corners, Transactions "
              "of the Institution of Naval Architects 55, 219-241 (1913)")
HOWLAND1930 = ("R. C. J. Howland, On the stresses in the neighbourhood of a circular hole in a strip under "
               "tension, Philosophical Transactions of the Royal Society of London A 229, 49-86 (1930)")
ASTM_E1049 = ("ASTM E1049-85 (Reapproved 2017), Standard Practices for Cycle Counting in Fatigue Analysis, "
              "ASTM International (2017)")
ASTM_E399 = ("ASTM E399-90 (Reapproved 1997), Standard Test Method for Plane-Strain Fracture Toughness of "
             "Metallic Materials, ASTM International (1997)")
EN1993_1_9 = "EN 1993-1-9:2005, Eurocode 3: Design of steel structures - Part 1-9: Fatigue, CEN (2005)"
NUSSBAUMER2006 = ("A. Nussbaumer, European standard for fatigue design of steel structures and perspectives, "
                  "Int. Conf. on Fatigue and Fracture in the Infrastructure, Philadelphia (2006)")
URL_NUSSBAUMER = "https://infoscience.epfl.ch/record/116049"
ANDERSON3 = ("T. L. Anderson, Fracture Mechanics: Fundamentals and Applications, 3rd ed., CRC Press / Taylor & "
             "Francis (2005)")
TADA3 = "H. Tada, P. C. Paris, G. R. Irwin, The Stress Analysis of Cracks Handbook, 3rd ed., ASME Press (2000)"
BROWN_SRAWLEY1966 = ("W. F. Brown Jr., J. E. Srawley, Plane Strain Crack Toughness Testing of High Strength "
                     "Metallic Materials, ASTM STP 410, ASTM (1966)")
FEDDERSEN1966 = "C. E. Feddersen, discussion in ASTM STP 410, ASTM (1966), pp. 77-79"
IRWIN1960 = ("G. R. Irwin, Plastic zone near a crack and fracture toughness, Proc. 7th Sagamore Ordnance "
             "Materials Research Conference, Syracuse University (1960)")
PARIS1963 = ("P. C. Paris, F. Erdogan, A critical analysis of crack propagation laws, Journal of Basic "
             "Engineering 85, 528-534 (1963)")
DOWLING4 = "N. E. Dowling, Mechanical Behavior of Materials, 4th ed., Pearson (2013)"
MORROW1968 = ("J. Morrow, Fatigue properties of metals, Sec. 3.2 in Fatigue Design Handbook, SAE AE-4, Society "
              "of Automotive Engineers (1968)")
SWT1970 = ("K. N. Smith, P. Watson, T. H. Topper, A stress-strain function for the fatigue of metals, Journal "
           "of Materials 5(4), 767-778 (1970)")
NEUBER1961 = ("H. Neuber, Theory of stress concentration for shear-strained prismatical bodies with arbitrary "
              "nonlinear stress-strain law, Journal of Applied Mechanics 28, 544-550 (1961)")
RAMBERG_OSGOOD1943 = ("W. Ramberg, W. R. Osgood, Description of stress-strain curves by three parameters, NACA "
                      "Technical Note 902 (1943)")
BASQUIN1910 = "O. H. Basquin, The exponential law of endurance tests, Proc. ASTM 10, 625-630 (1910)"
MINER1945 = "M. A. Miner, Cumulative damage in fatigue, Journal of Applied Mechanics 12, A159-A164 (1945)"

# ---------------------------------------------------------------------------------------------------------
# Numeric helpers (pure stdlib)
# ---------------------------------------------------------------------------------------------------------


def bisect(f, lo: float, hi: float, *, tol: float = 1e-13, max_iter: int = 300, what: str = "root") -> float:
    """Root of f on [lo, hi] by bisection (f(lo), f(hi) must bracket a sign change)."""
    flo, fhi = f(lo), f(hi)
    if flo == 0:
        return lo
    if fhi == 0:
        return hi
    if (flo > 0) == (fhi > 0):
        raise RangeError(f"no solution for the {what} in the searched interval",
                         fix="check the inputs; the requested value may be outside the model's range")
    for _ in range(max_iter):
        mid = 0.5 * (lo + hi)
        fm = f(mid)
        if fm == 0 or (hi - lo) <= tol * max(1.0, abs(mid)):
            return mid
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return 0.5 * (lo + hi)


def bisect_log(f, lo: float, hi: float, *, what: str = "root") -> float:
    """Bisection in log space for a positive root spanning many decades."""
    r = bisect(lambda s: f(math.exp(s)), math.log(lo), math.log(hi), tol=1e-15, what=what)
    return math.exp(r)


def simpson(f, a: float, b: float, n: int = 2000) -> float:
    """Composite Simpson rule with n (even) intervals."""
    if n % 2:
        n += 1
    h = (b - a) / n
    s = f(a) + f(b)
    for i in range(1, n):
        s += (4 if i % 2 else 2) * f(a + i * h)
    return s * h / 3.0

