"""Shared citations for the units_constants_math domain (no calculators here).

Verification note: every URL below was opened while building this domain (2026-11-27); NIST, GUM and CODATA
values used in tables and goldens were transcribed from those downloaded pages. Textbook locators (Burden &
Faires, Numerical Recipes, CRC tables, Beer & Johnston, Kreyszig) were written from the cited editions as
remembered; each locator also names the topic so the passage can be found if a number is off by one edition.
"""
from __future__ import annotations

from engcalc.core import cite

# ------------------------------------------------------------------------------------------------ sources
SI9 = "BIPM, The International System of Units (SI Brochure), 9th ed. (2019)"
SI9_URL = "https://www.bipm.org/en/publications/si-brochure"
NIST811 = ("A. Thompson and B. N. Taylor, Guide for the Use of the International System of Units (SI), NIST "
           "Special Publication 811, 2008 ed.")
NIST811_B8_URL = ("https://www.nist.gov/pml/special-publication-811/nist-guide-si-appendix-b-conversion-factors/"
                  "nist-guide-si-appendix-b8")
CODATA2022 = ("NIST Reference on Constants, Units, and Uncertainty: Fundamental Physical Constants, 2022 CODATA "
              "adjustment (complete listing, accessed 2026-11-27)")
CODATA2022_URL = "https://physics.nist.gov/cuu/Constants/Table/allascii.txt"
NIST_EH = "NIST/SEMATECH e-Handbook of Statistical Methods (2012)"
NIST_EH_URL = "https://www.itl.nist.gov/div898/handbook/"
NIST_STRD = "NIST Statistical Reference Datasets (StRD), certified values (accessed 2026-11-27)"
GUM = ("JCGM 100:2008, Evaluation of measurement data - Guide to the expression of uncertainty in measurement "
       "(GUM 1995 with minor corrections), Joint Committee for Guides in Metrology (2008)")
GUM_URL = "https://www.bipm.org/documents/20126/2071204/JCGM_100_2008_E.pdf"
BURDEN9 = "R. L. Burden, J. D. Faires, Numerical Analysis, 9th ed., Brooks/Cole, Cengage Learning (2011)"
NR3 = ("W. H. Press, S. A. Teukolsky, W. T. Vetterling, B. P. Flannery, Numerical Recipes: The Art of Scientific "
       "Computing, 3rd ed., Cambridge University Press (2007)")
BRENT73 = "R. P. Brent, Algorithms for Minimization without Derivatives, Prentice-Hall (1973)"
KERNER66 = ("I. O. Kerner, Ein Gesamtschrittverfahren zur Berechnung der Nullstellen von Polynomen, Numerische "
            "Mathematik 8, 290-294 (1966)")
AS64 = ("M. Abramowitz, I. A. Stegun (eds.), Handbook of Mathematical Functions, NBS Applied Mathematics Series "
        "55, U.S. Government Printing Office (1964)")
DLMF = "NIST Digital Library of Mathematical Functions, Release 1.2 (2024)"
CRC31 = ("D. Zwillinger (ed.), CRC Standard Mathematical Tables and Formulae, 31st ed., Chapman & Hall/CRC "
         "(2003)")
KREYSZIG10 = "E. Kreyszig, Advanced Engineering Mathematics, 10th ed., John Wiley & Sons (2011)"
BEER_STATICS11 = ("F. P. Beer, E. R. Johnston, D. F. Mazurek, Vector Mechanics for Engineers: Statics, 11th ed., "
                  "McGraw-Hill Education (2016)")
ISO80000_2 = "ISO 80000-2:2019, Quantities and units - Part 2: Mathematics"
IEEE754 = "IEEE Std 754-2019, IEEE Standard for Floating-Point Arithmetic (2019)"
KNUTH2 = "D. E. Knuth, The Art of Computer Programming, Vol. 2: Seminumerical Algorithms, 3rd ed., Addison-Wesley (1997)"
ISO3 = "ISO 3:1973, Preferred numbers - Series of preferred numbers"
IEC60027_3 = ("IEC 60027-3:2002, Letter symbols to be used in electrical technology - Part 3: Logarithmic and "
              "related quantities, and their units")
ISO80000_3 = "ISO 80000-3:2019, Quantities and units - Part 3: Space and time (level of a field/power quantity)"
TR8350 = ("National Imagery and Mapping Agency, Department of Defense World Geodetic System 1984 - Its Definition "
          "and Relationships with Local Geodetic Systems, NIMA TR8350.2, 3rd ed., Amendment 1 (2000)")
ANSCOMBE73 = "F. J. Anscombe, Graphs in Statistical Analysis, The American Statistician 27(1), 17-21 (1973)"
RAMANUJAN14 = ("S. Ramanujan, Modular equations and approximations to pi, Quarterly Journal of Pure and Applied "
               "Mathematics 45, 350-372 (1914)")

# ------------------------------------------------------------------------------------------------ citations
C_SI9_CONST = cite(SI9, "Sec. 2.2, Table 1 (the seven defining constants, exact)", url=SI9_URL)
C_SI9_PREFIX = cite(SI9, "Sec. 3, Table 7 (SI prefixes); Sec. 5.4 (writing numbers)", url=SI9_URL)
C_NIST811_B8 = cite(NIST811, "Appendix B.8 (factors for units listed alphabetically; bold = exact)",
                    url=NIST811_B8_URL)
C_NIST811_PCT = cite(NIST811, "Sec. 7.10.2 (percent: % = 0.01) and Sec. 7.10 (quantities of dimension one)",
                     url="https://www.nist.gov/pml/special-publication-811")
C_NIST811_ROUND = cite(NIST811, "Appendix B.7 (rounding converted numerical values; significant digits)",
                       url="https://www.nist.gov/pml/special-publication-811")
C_CODATA = cite(CODATA2022, "complete listing of recommended values", url=CODATA2022_URL)
C_CODATA_REL = cite(CODATA2022, "entries 'electron volt-hertz relationship', 'inverse meter-electron volt "
                                "relationship', 'electron volt-kelvin relationship' and 'speed of light in "
                                "vacuum' (energy equivalents)", url=CODATA2022_URL)

C_EH_LOCATION = cite(NIST_EH, "Sec. 1.3.5.1 (measures of location: mean, median)",
                     url=NIST_EH_URL + "eda/section3/eda351.htm")
C_EH_SCALE = cite(NIST_EH, "Sec. 1.3.5.6 (measures of scale: variance, standard deviation, range)",
                  url=NIST_EH_URL + "eda/section3/eda356.htm")
C_EH_SKEW = cite(NIST_EH, "Sec. 1.3.5.11 (measures of skewness and kurtosis)",
                 url=NIST_EH_URL + "eda/section3/eda35b.htm")
C_EH_CI = cite(NIST_EH, "Sec. 1.3.5.2 (confidence limits for the mean, one-sample t-test)",
               url=NIST_EH_URL + "eda/section3/eda352.htm")
C_EH_T2 = cite(NIST_EH, "Sec. 1.3.5.3 (two-sample t-test for equal means, pooled and unequal variances)",
               url=NIST_EH_URL + "eda/section3/eda353.htm")
C_EH_CHI_VAR = cite(NIST_EH, "Sec. 1.3.5.8 (chi-square test for the variance)",
                    url=NIST_EH_URL + "eda/section3/eda358.htm")
C_EH_GRUBBS = cite(NIST_EH, "Sec. 1.3.5.17.1 (Grubbs' test for outliers)",
                   url=NIST_EH_URL + "eda/section3/eda35h1.htm")
C_EH_NORMAL = cite(NIST_EH, "Sec. 1.3.6.6.1 (normal distribution)", url=NIST_EH_URL + "eda/section3/eda3661.htm")
C_EH_TDIST = cite(NIST_EH, "Sec. 1.3.6.6.4 (t distribution)", url=NIST_EH_URL + "eda/section3/eda3664.htm")
C_EH_CHIDIST = cite(NIST_EH, "Sec. 1.3.6.6.6 (chi-square distribution)",
                    url=NIST_EH_URL + "eda/section3/eda3666.htm")
C_EH_WEIBULL = cite(NIST_EH, "Sec. 1.3.6.6.8 (Weibull distribution) and Sec. 8.1.6.2 (Weibull reliability model)",
                    url=NIST_EH_URL + "eda/section3/eda3668.htm")
C_EH_BINOM = cite(NIST_EH, "Sec. 1.3.6.6.18 (binomial distribution)", url=NIST_EH_URL + "eda/section3/eda366i.htm")
C_EH_POISSON = cite(NIST_EH, "Sec. 1.3.6.6.19 (Poisson distribution)", url=NIST_EH_URL + "eda/section3/eda366j.htm")
C_EH_TTABLE = cite(NIST_EH, "Sec. 1.3.6.7.2 (critical values of Student's t distribution)",
                   url=NIST_EH_URL + "eda/section3/eda3672.htm")
C_EH_CHITABLE = cite(NIST_EH, "Sec. 1.3.6.7.4 (critical values of the chi-square distribution)",
                     url=NIST_EH_URL + "eda/section3/eda3674.htm")
C_EH_CAPABILITY = cite(NIST_EH, "Sec. 6.1.6 (process capability: Cp, Cpk, Cpm, Cpu, Cpl and approximate "
                                "confidence limits)", url=NIST_EH_URL + "pmc/section1/pmc16.htm")
C_EH_LSQ = cite(NIST_EH, "Sec. 4.1.4.1 (linear least squares regression)",
                url=NIST_EH_URL + "pmd/section1/pmd141.htm")
C_STRD_UNIV = cite(NIST_STRD, "univariate summary statistics datasets (NumAcc1-4, Mavro, Michelso, Lew)",
                   url="https://www.itl.nist.gov/div898/strd/univ/homepage.html")
C_STRD_LLS = cite(NIST_STRD, "linear least squares regression datasets (Norris, Pontius, Wampler1, NoInt1)",
                  url="https://www.itl.nist.gov/div898/strd/lls/lls.shtml")
C_GUM_COMB = cite(GUM, "Sec. 5.1.2, Eq. (10) (law of propagation of uncertainty, uncorrelated inputs) and "
                       "Sec. 5.1.6, Eq. (12) (relative form for a product of powers)", url=GUM_URL)
C_GUM_WS = cite(GUM, "Annex G.4.1, Eq. (G.2b) (Welch-Satterthwaite effective degrees of freedom), G.6.4 "
                     "(coverage factor k = t_p(v_eff)) and Table G.2 (t_p(v))", url=GUM_URL)
C_GUM_TYPEB = cite(GUM, "Sec. 4.3.7 (rectangular distribution: u = a/sqrt(3)) and 4.3.9 (triangular: "
                        "u = a/sqrt(6))", url=GUM_URL)

C_AS_NORMAL = cite(AS64, "Ch. 26, Sec. 26.2 (normal probability function)")
C_AS_T = cite(AS64, "Ch. 26, Sec. 26.7 (Student's t distribution: A(t|v) = 1 - I_x(v/2, 1/2), x = v/(v+t^2))")
C_AS_CHI = cite(AS64, "Ch. 26, Sec. 26.4 (chi-square distribution: P(chi^2|v) = P(v/2, chi^2/2))")
C_AS_BINOM = cite(AS64, "Ch. 26, Sec. 26.1 and 26.5 (binomial distribution and its relation to the incomplete "
                        "beta function)")
C_DLMF_BETA = cite(DLMF, "Sec. 8.17 (incomplete beta function I_x(a,b), continued fraction Eq. 8.17.22)",
                   url="https://dlmf.nist.gov/8.17")
C_DLMF_GAMMA = cite(DLMF, "Sec. 8.2 (incomplete gamma functions P(a,x), Q(a,x))", url="https://dlmf.nist.gov/8.2")
C_DLMF_GAMMAFN = cite(DLMF, "Sec. 5.2 (gamma function)", url="https://dlmf.nist.gov/5.2")
C_NR3_SPECIAL = cite(NR3, "Sec. 6.2 (incomplete gamma function: series and continued fraction) and Sec. 6.4 "
                          "(incomplete beta function: continued fraction (6.4.5) by the modified Lentz method)")

C_BURDEN_ROOTS = cite(BURDEN9, "Sec. 2.1 (bisection method) and Sec. 2.3 (Newton and secant methods)")
C_BRENT_ZERO = cite(BRENT73, "Ch. 4 (an algorithm with guaranteed convergence for finding a zero of a function)")
C_BRENT_MIN = cite(BRENT73, "Ch. 5 (an algorithm with guaranteed convergence for finding a minimum of a "
                            "function of one variable: golden section + parabolic interpolation)")
C_NR3_ROOT = cite(NR3, "Sec. 9.3 (Van Wijngaarden-Dekker-Brent method) and Sec. 10.3 (parabolic interpolation "
                       "and Brent's method in one dimension)")
C_KERNER = cite(KERNER66, "simultaneous (Weierstrass / Durand-Kerner) iteration for all polynomial zeros")
C_BURDEN_POLY = cite(BURDEN9, "Sec. 2.6 (zeros of polynomials, Horner's method, deflation)")
C_BURDEN_INTERP = cite(BURDEN9, "Sec. 3.1 (interpolation and the Lagrange polynomial)")
C_BURDEN_SPLINE = cite(BURDEN9, "Sec. 3.5 (cubic spline interpolation; natural spline Algorithm 3.4)")
C_BURDEN_DIFF = cite(BURDEN9, "Sec. 4.1 (numerical differentiation, three- and five-point formulas) and Sec. 4.2 "
                              "(Richardson's extrapolation)")
C_BURDEN_QUAD = cite(BURDEN9, "Sec. 4.3 (Simpson's rule) and Sec. 4.6 (adaptive quadrature methods)")
C_BURDEN_RK4 = cite(BURDEN9, "Sec. 5.4 (Runge-Kutta method of order four, Algorithm 5.2) and Sec. 5.9 "
                             "(higher-order equations and systems of differential equations)")
C_BURDEN_LINSYS = cite(BURDEN9, "Sec. 6.1 (Gaussian elimination with backward substitution), Sec. 6.2 (partial "
                                "pivoting), Sec. 6.3 (matrix inversion) and Sec. 6.4 (determinants)")
C_BURDEN_NEWTONSYS = cite(BURDEN9, "Sec. 10.2 (Newton's method for systems of nonlinear equations)")
C_BURDEN_LSQ = cite(BURDEN9, "Sec. 8.1 (discrete least squares approximation, linear and polynomial)")
C_NR3_LSQ = cite(NR3, "Sec. 15.2 (fitting data to a straight line) and Sec. 15.4 (general linear least squares; "
                      "solution by orthogonal decomposition is preferred to the normal equations)")
C_NR3_INTERP = cite(NR3, "Sec. 3.1 (preliminaries: linear and polynomial interpolation in tables), Sec. 3.6 "
                         "(interpolation on a grid in multidimensions, bilinear interpolation)")

C_CRC_PLANE = cite(CRC31, "Ch. 4 (Geometry): plane figures - circles, segments, sectors, ellipses, regular "
                          "polygons, triangles")
C_CRC_SOLIDS = cite(CRC31, "Ch. 4 (Geometry): solids - prisms, cylinders, cones and frusta, pyramids, spheres, "
                           "spherical caps, ellipsoids, tori")
C_CRC_TRIG = cite(CRC31, "Ch. 4 (Geometry: plane triangles - law of sines, law of cosines, Heron's formula) and "
                         "Ch. 6 (trigonometric functions)")
C_CRC_COORD = cite(CRC31, "Ch. 4 (Geometry: analytic geometry in the plane and in space - distance, rotation of "
                          "axes, circle through three points)")
C_AS_TRIG = cite(AS64, "Ch. 4, Sec. 4.3 (circular functions) and Sec. 4.4 (inverse circular functions)")
C_KREYSZIG_GREEN = cite(KREYSZIG10, "Sec. 10.4 (Green's theorem in the plane: area and moments of a region from "
                                    "a line integral around its boundary)")
C_KREYSZIG_VEC = cite(KREYSZIG10, "Sec. 9.1-9.3 (vectors, inner product, vector product)")
C_BEER_CENTROID = cite(BEER_STATICS11, "Ch. 5 (centroids of areas and lines; theorems of Pappus-Guldinus)")
C_BEER_INERTIA = cite(BEER_STATICS11, "Ch. 9 (moments of inertia of areas: parallel-axis theorem, product of "
                                      "inertia, principal axes and principal moments, Mohr's circle)")
C_RAMANUJAN = cite(RAMANUJAN14, "second approximation for the perimeter of an ellipse, "
                                "pi (a+b) (1 + 3h/(10 + sqrt(4 - 3h)))")

C_ISO80000_2 = cite(ISO80000_2, "Clauses 2-6 (arithmetic operations, elementary functions, exponential, "
                                "logarithmic, circular and hyperbolic functions)")
C_IEEE754 = cite(IEEE754, "Clause 5 (operations) - binary64 arithmetic with round-to-nearest-even")
C_KNUTH_RADIX = cite(KNUTH2, "Sec. 4.1 (positional number systems; radix conversion; complement notations)")
C_ISO3 = cite(ISO3, "Table 1 (basic series R5, R10, R20, R40)")
C_IEC60027_3 = cite(IEC60027_3, "Sec. 4 (field and power quantities: L_F = 20 lg(F/F0) dB = ln(F/F0) Np, L_P = 10 "
                                "lg(P/P0) dB; 1 Np = (20/ln 10) dB)")
C_TR8350_GRAVITY = cite(TR8350, "Ch. 4, Eq. (4-1) (Somigliana normal gravity on the ellipsoid) and Eq. (4-3) "
                                "(normal gravity above the ellipsoid, second-order Taylor series); Table 3.1, "
                                "Table 3.4 (WGS 84 constants)")
C_ANSCOMBE = cite(ANSCOMBE73, "Table 1 data set I and the common fitted line y = 3 + 0.5 x, r = 0.82")
