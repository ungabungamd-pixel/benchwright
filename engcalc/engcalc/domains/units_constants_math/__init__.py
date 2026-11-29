"""units_constants_math domain: physical constants (CODATA 2022), unit-conversion coverage (NIST SP 811 App. B.8),
a unit-aware expression evaluator, numbers/rounding helpers, trigonometry, plane and solid geometry, section
properties of shapes the mechanics domain does not cover, statistics for test data, regression, interpolation
and numeric solvers (roots, quadrature, ODEs, linear and nonlinear systems, eigenvalues). Standard library only.

Module map:
    constants_units.py   physical_constant, convert_units_extended, fuel economy, photon/wave, mass-energy,
                         local gravity, decibel/neper ratios, gas flow at reference conditions
    number_tools.py      rounding, percent change/part-whole, proportion, number bases, fractions, ISO 3
    expressions.py       evaluate_expression (safe, unit-aware)
    trig.py              trig functions, triangles, vectors, slopes, DMS, 2-D rotation
    geometry_plane.py    circles, segments, ellipses, polygons, bolt circles, 3-point circle, distances
    sections.py          polygon section properties (Green's theorem), general triangle, trapezoid
    sections_more.py     semicircle/half ring, ellipse, channel, angle, regular polygon, rotated axes
    solids.py            volumes and surface areas, tank fill, Pappus-Guldinus
    stats_tools.py       descriptive statistics, distributions, confidence intervals, tests, capability, GUM
    stats_more.py        F-test, one-way ANOVA, paired t-test, weighted mean
    regression.py        linear / polynomial / linearised-model least squares
    interpolation.py     1-D, 2-D, spline and Lagrange interpolation
    numerics.py          root finding, polynomial roots, integration, derivatives, minimisation, ODEs,
                         linear and nonlinear systems
    linear_algebra.py    symmetric eigenvalues / eigenvectors (Jacobi)

Private helpers: _refs (citations), _expr (whitelisted AST expression engine, no eval), _special (incomplete
beta/gamma; t, chi-square, F, binomial, Poisson), _linalg (pivoted elimination, Householder least squares),
_datasets (NIST StRD reference data used by goldens).
"""

DOMAIN_INFO = {
    "title": "Units, constants and engineering math",
    "description": "CODATA 2022 constants, NIST SP 811 conversion factors (incl. units the core lacks), a safe "
                   "unit-aware expression evaluator, rounding/percent/number-base helpers, trigonometry and "
                   "triangle solvers, plane/solid geometry and section properties, statistics and uncertainty "
                   "(t, chi-square, F, ANOVA, GUM), regression, interpolation and numeric solvers (roots, "
                   "integrals, ODEs, linear/nonlinear systems, eigenvalues).",
}
