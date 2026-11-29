"""Shared citations for the dynamics_vibration domain (one object per source and locator).

Locators follow the cited editions' section/equation numbering as recalled by the builder; where the exact
equation number was not certain a section-level locator is used. They have not been re-checked page by page
against the printed books (see the domain report), with one exception: the Serway & Jewett 9e locators (Examples
2.7, 2.10, 4.2, 4.4 used by goldens, Table 5.1, Eqs. 4.12/4.13) were checked against the 9e text by the
independent domain verifier (2026-11); C_SUVAT_SJ was re-pointed to Sec. 2.6, Eqs. 2.13-2.17 because no
'Table 2.2' was found in the (partially extracted) 9e text."""
from __future__ import annotations

from engcalc.core import cite

# ---- books / standards / papers -------------------------------------------------------------------------------
HRW10 = "D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014)"
SJ9 = ("R. A. Serway, J. W. Jewett Jr., Physics for Scientists and Engineers, 9th ed., Brooks/Cole Cengage "
       "Learning (2014)")
HIB14 = "R. C. Hibbeler, Engineering Mechanics: Dynamics, 14th ed., Pearson (2016)"
HIBS14 = "R. C. Hibbeler, Engineering Mechanics: Statics, 14th ed., Pearson (2016)"
RAO5 = "S. S. Rao, Mechanical Vibrations, 5th ed. (SI), Pearson Prentice Hall (2011)"
DENHARTOG = "J. P. Den Hartog, Mechanical Vibrations, 4th ed., McGraw-Hill (1956); Dover reprint (1985)"
BLEVINS = ("R. D. Blevins, Formulas for Natural Frequency and Mode Shape, Van Nostrand Reinhold (1979); "
           "reprinted Krieger Publishing (2001)")
LEISSA = "A. W. Leissa, Vibration of Plates, NASA SP-160, U.S. Government Printing Office (1969)"
GERE8 = "J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013)"
SHIGLEY10 = ("R. G. Budynas, J. K. Nisbett, Shigley's Mechanical Engineering Design, 10th ed., McGraw-Hill "
             "Education (2015)")
NORTON5 = "R. L. Norton, Design of Machinery, 5th ed., McGraw-Hill (2012)"
SPONG = "M. W. Spong, S. Hutchinson, M. Vidyasagar, Robot Modeling and Control, John Wiley & Sons (2006)"
CRAIG3 = "J. J. Craig, Introduction to Robotics: Mechanics and Control, 3rd ed., Pearson Prentice Hall (2005)"
HARRIS6 = ("A. G. Piersol, T. L. Paez (eds.), Harris' Shock and Vibration Handbook, 6th ed., McGraw-Hill "
           "(2010)")
STEINBERG3 = "D. S. Steinberg, Vibration Analysis for Electronic Equipment, 3rd ed., John Wiley & Sons (2000)"
THORNTON5 = ("S. T. Thornton, J. B. Marion, Classical Dynamics of Particles and Systems, 5th ed., Brooks/Cole "
             "(2004)")
MILES = ("J. W. Miles, On Structural Fatigue Under Random Loading, Journal of the Aeronautical Sciences 21(11), "
         "753-762 (1954)")
NAVMAT = "NAVMAT P-9492, Navy Manufacturing Screening Program, Department of the Navy (May 1979)"
ISO21940 = ("ISO 21940-11:2016, Mechanical vibration - Rotor balancing - Part 11: Procedures and tolerances for "
            "rotors with rigid behaviour")
ISO1940 = ("ISO 1940-1:2003, Mechanical vibration - Balance quality requirements for rotors in a constant "
           "(rigid) state - Part 1: Specification and verification of balance tolerances")
ISO10816 = ("ISO 10816-1:1995, Mechanical vibration - Evaluation of machine vibration by measurements on "
            "non-rotating parts - Part 1: General guidelines")
DLMF = "NIST Digital Library of Mathematical Functions, Release 1.1.10 (2023)"

# ---- kinematics ------------------------------------------------------------------------------------------------
C_SUVAT = cite(HRW10, "Ch. 2, Sec. 2-4, Table 2-1, Eqs. 2-11, 2-15, 2-16, 2-17, 2-18 (constant acceleration)")
C_SUVAT_SJ = cite(SJ9, "Sec. 2.6, Eqs. 2.13-2.17 (analysis model: particle under constant acceleration)")
C_FREEFALL = cite(HRW10, "Ch. 2, Sec. 2-5 (free-fall acceleration)")
C_PROJ = cite(HRW10, "Ch. 4, Sec. 4-6, Eqs. 4-21 to 4-26 (projectile motion, trajectory, horizontal range)")
C_PROJ_SJ = cite(SJ9, "Sec. 4.3, Eqs. 4.12 and 4.13 (projectile maximum height and horizontal range)")
C_CIRC = cite(HRW10, "Ch. 4, Sec. 4-7, Eqs. 4-34 and 4-35 (uniform circular motion a = v^2/r, T = 2 pi r/v)")
C_ROTKIN = cite(HRW10, "Ch. 10, Sec. 10-2, Table 10-1 (equations of motion for constant angular acceleration)")
C_ROTLIN = cite(HRW10, "Ch. 10, Sec. 10-3, Eqs. 10-18, 10-22, 10-23 (v = omega r, a_t = alpha r, "
                       "a_r = omega^2 r)")
C_SLIDER = cite(NORTON5, "Ch. 13, Sec. 13.2 (slider-crank kinematics: exact piston position, and the series "
                         "approximation of piston acceleration)")
C_SLIDER_RAO = cite(RAO5, "Sec. 9.7 (balancing of reciprocating engines: slider-crank piston displacement and "
                          "acceleration)")
C_GRASHOF = cite(NORTON5, "Ch. 2, Sec. 2.13, Eq. 2.8 (Grashof condition S + L <= P + Q)")
C_FOURBAR = cite(NORTON5, "Ch. 4, Sec. 4.5, Eqs. 4.10 and 4.13 (algebraic position solution of the fourbar "
                          "linkage, open and crossed circuits); Sec. 4.10 (transmission angle)")
C_TWOLINK = cite(SPONG, "Ch. 1, Sec. 1.3 and Ch. 3, Sec. 3.3 (two-link planar arm: forward and inverse "
                        "kinematics, elbow-up / elbow-down solutions)")
C_TWOLINK_CRAIG = cite(CRAIG3, "Ch. 4, Sec. 4.4 (algebraic and geometric solution of planar arms)")

# ---- particle / rigid-body dynamics -----------------------------------------------------------------------------
C_NEWTON = cite(HRW10, "Ch. 5, Sec. 5-1, Eq. 5-1 (F_net = m a)")
C_FRICTION = cite(HRW10, "Ch. 6, Sec. 6-1, Eqs. 6-1 and 6-2 (static and kinetic friction)")
C_FRICTION_TABLE = cite(SJ9, "Ch. 5, Table 5.1 (coefficients of friction; values approximate)")
C_ATWOOD = cite(HRW10, "Ch. 5, Sec. 5-3 (two blocks connected over a pulley; Atwood machine) and Ch. 10, "
                       "Sec. 10-7 (pulley with rotational inertia, tau = I alpha)")
C_INCLINE = cite(HIB14, "Ch. 13, Sec. 13.4 (equations of motion in rectangular coordinates; block on an incline "
                        "with Coulomb friction)")
C_CURVE = cite(HRW10, "Ch. 6, Sec. 6-3 (uniform circular motion: car on a flat curve and on a banked curve)")
C_CENTRIP = cite(HRW10, "Ch. 6, Sec. 6-3, Eq. 6-18 (centripetal force F = m v^2 / R)")
C_WORK = cite(HRW10, "Ch. 7, Sec. 7-3, Eq. 7-7 (work done by a constant force W = F d cos phi)")
C_KE = cite(HRW10, "Ch. 7, Sec. 7-1, Eq. 7-1 (kinetic energy K = m v^2 / 2)")
C_PE = cite(HRW10, "Ch. 8, Sec. 8-1, Eq. 8-9 (gravitational potential energy U = m g y)")
C_SPRING_PE = cite(HRW10, "Ch. 7, Eq. 7-21 (spring force F = -k x); Ch. 8, Eq. 8-11 (U = k x^2 / 2)")
C_POWER = cite(HRW10, "Ch. 7, Sec. 7-6, Eqs. 7-47 and 7-48 (power P = F v cos phi)")
C_ROTPOWER = cite(HRW10, "Ch. 10, Sec. 10-8, Eq. 10-55 (rotational power P = tau omega)")
C_IMPULSE = cite(HRW10, "Ch. 9, Sec. 9-6, Eqs. 9-30, 9-31 and 9-35 (impulse J = F_avg dt = change of momentum)")
C_RESTITUTION = cite(HIB14, "Ch. 15, Sec. 15.4 (central impact: coefficient of restitution e, Eq. 15-11)")
C_COLLISION = cite(HRW10, "Ch. 9, Secs. 9-8 and 9-9, Eqs. 9-53, 9-67, 9-68, 9-75, 9-76 (inelastic and elastic "
                          "collisions in one dimension)")
C_ROCKET = cite(HRW10, "Ch. 9, Sec. 9-12, Eq. 9-88 (second rocket equation v_f - v_i = v_rel ln(M_i / M_f))")
C_TORQUE = cite(HRW10, "Ch. 10, Sec. 10-6, Eq. 10-41 (torque tau = r F sin phi)")
C_ROTNEWTON = cite(HRW10, "Ch. 10, Sec. 10-7, Eq. 10-45 (Newton's second law for rotation tau_net = I alpha)")
C_ROTKE = cite(HRW10, "Ch. 10, Sec. 10-4, Eq. 10-34 (rotational kinetic energy K = I omega^2 / 2)")
C_ROTWORK = cite(HRW10, "Ch. 10, Sec. 10-8, Eqs. 10-52 to 10-54 (rotational work W = tau dtheta; "
                        "work-kinetic energy theorem for rotation)")
C_ROLL = cite(HRW10, "Ch. 11, Sec. 11-2, Eq. 11-10 (rolling down a ramp a = g sin theta / (1 + I/(M R^2)))")
C_ANGMOM = cite(HRW10, "Ch. 11, Secs. 11-8 and 11-11, Eqs. 11-31 and 11-33 (L = I omega; conservation of "
                       "angular momentum)")
C_PRECESS = cite(HRW10, "Ch. 11, Sec. 11-12, Eq. 11-46 (precession rate of a gyroscope Omega = M g r / "
                        "(I omega))")
C_FLYWHEEL = cite(SHIGLEY10, "Ch. 16, Sec. 16-12 (flywheels: coefficient of speed fluctuation "
                             "Cs = (omega2 - omega1)/omega, E2 - E1 = Cs I omega^2)")
C_TIP = cite(HIBS14, "Ch. 8, Sec. 8.2 (problems involving dry friction: impending tipping versus slipping)")
C_CM = cite(HRW10, "Ch. 9, Sec. 9-1, Eqs. 9-5 to 9-8 (center of mass of a system of particles)")

# ---- inertia / pendulums ---------------------------------------------------------------------------------------
C_INERTIA_TABLE = cite(HIB14, "inside back cover table 'Center of gravity and mass moment of inertia of "
                              "homogeneous solids'")
C_INERTIA_HRW = cite(HRW10, "Ch. 10, Sec. 10-5, Table 10-2 (some rotational inertias)")
C_PARALLEL = cite(HIB14, "Ch. 17, Sec. 17.1, Eq. 17-4 (parallel-axis theorem I = I_G + m d^2) and Eq. 17-5 "
                         "(radius of gyration k = sqrt(I/m))")
C_PEND = cite(HRW10, "Ch. 15, Sec. 15-4, Eq. 15-28 (simple pendulum T = 2 pi sqrt(L/g)) and Eq. 15-29 "
                     "(physical pendulum T = 2 pi sqrt(I/(m g h)))")
C_PEND_EXACT = cite(THORNTON5, "Ch. 4, Sec. 4.4 (the plane pendulum: period for finite amplitude "
                               "T = 4 sqrt(L/g) K(k), k = sin(theta0/2))")
C_AGM = cite(DLMF, "Sec. 19.8(i), Eq. 19.8.5 (K(k) = pi / (2 AGM(1, k')))", url="https://dlmf.nist.gov/19.8")
C_BESSEL_J = cite(DLMF, "Sec. 10.2(ii), Eq. 10.2.2 (power series of J_n)", url="https://dlmf.nist.gov/10.2")
C_BESSEL_I = cite(DLMF, "Sec. 10.25(ii), Eq. 10.25.2 (power series of I_n)", url="https://dlmf.nist.gov/10.25")

# ---- vibration -------------------------------------------------------------------------------------------------
C_SDOF = cite(RAO5, "Sec. 2.2 (free vibration of an undamped translational system: omega_n = sqrt(k/m), "
                    "omega_n = sqrt(g/delta_st))")
C_SDOF_HRW = cite(HRW10, "Ch. 15, Sec. 15-1, Eqs. 15-12 and 15-13 (omega = sqrt(k/m), T = 2 pi sqrt(m/k))")
C_DAMPED = cite(RAO5, "Sec. 2.6 (free vibration with viscous damping: c_c = 2 sqrt(k m), zeta = c/c_c, "
                      "omega_d = omega_n sqrt(1 - zeta^2); under-, critically and overdamped solutions)")
C_LOGDEC = cite(RAO5, "Sec. 2.6.3 (logarithmic decrement delta = ln(x_1/x_(m+1))/m, "
                      "zeta = delta / sqrt(4 pi^2 + delta^2))")
C_HALFPOWER = cite(RAO5, "Sec. 3.4 (quality factor and bandwidth: Q = 1/(2 zeta) ~= omega_n / (omega_2 - "
                         "omega_1), half-power points)")
C_LOSSFACTOR = cite(RAO5, "Sec. 2.9 (hysteretic damping: loss coefficient) and Sec. 3.4 (Q = 1/(2 zeta)); "
                          "loss factor eta = 2 zeta at resonance")
C_COULOMB = cite(RAO5, "Sec. 2.8 (free vibration with Coulomb damping: amplitude drops by 4 mu N / k per "
                       "cycle; motion stops when |x| <= mu N / k)")
C_SPRINGS = cite(RAO5, "Sec. 1.7 (spring elements: combination of springs in parallel and in series)")
C_HARMONIC = cite(RAO5, "Sec. 3.4 (response of a damped system to a harmonic force: magnification factor "
                        "X k / F0 = 1/sqrt((1 - r^2)^2 + (2 zeta r)^2), phase tan(phi) = 2 zeta r / (1 - r^2))")
C_BASE = cite(RAO5, "Sec. 3.6 (response of a damped system to harmonic motion of the base: displacement "
                    "transmissibility and relative motion)")
C_UNBAL = cite(RAO5, "Sec. 3.7 (response of a damped system to rotating unbalance: M X / (m e) = r^2 / "
                     "sqrt((1 - r^2)^2 + (2 zeta r)^2))")
C_ISOLATION = cite(RAO5, "Sec. 9.10 (vibration isolation: force transmissibility T_f; isolation only for "
                         "r > sqrt(2))")
C_ISOL_HARRIS = cite(HARRIS6, "Ch. 30 (vibration isolation: transmissibility of a viscously damped isolator)")
C_ABSORBER = cite(RAO5, "Sec. 9.11 (vibration absorbers: undamped absorber tuned to the forcing frequency; "
                        "the two natural frequencies of the combined system)")
C_DENHARTOG = cite(DENHARTOG, "Ch. 3, Sec. 3.3 (damped vibration absorber: mu = m/M, Omega_n^2 = K/M, "
                              "f = omega_a/Omega_n, critical damping c_c = 2 m Omega_n; optimum tuning "
                              "f = 1/(1 + mu), optimum damping (c/c_c)^2 = 3 mu / (8 (1 + mu)^3), peak "
                              "amplification sqrt(1 + 2/mu))")
C_ABSORBER_DAMPED = cite(RAO5, "Sec. 9.11.2 (damped dynamic vibration absorber: omega_n^2 = k1/m1, "
                               "f = omega_a/omega_n, zeta = c2/c_c with c_c = 2 m2 omega_n; Den Hartog optimum "
                               "tuning and damping)")
C_2DOF = cite(RAO5, "Sec. 5.3 (free vibration analysis of an undamped two-degree-of-freedom system: "
                    "frequency equation and mode ratios)")
C_TORSION = cite(RAO5, "Sec. 2.3 (free vibration of an undamped torsional system: k_t = G J / l, "
                       "omega_n = sqrt(k_t / J0)) and Sec. 5.5 (two-rotor torsional system)")
C_DUNKERLEY = cite(RAO5, "Sec. 7.2 (Dunkerley's formula: 1/omega_1^2 ~= sum 1/omega_ii^2)")
C_RAYLEIGH = cite(RAO5, "Sec. 7.3 (Rayleigh's method for shafts carrying several masses: "
                        "omega^2 = g sum(m_i y_i) / sum(m_i y_i^2))")
C_SHAFT_CRIT = cite(SHIGLEY10, "Ch. 7, Sec. 7-6 (critical speeds for shafts: uniform shaft, Rayleigh's "
                               "equation, Dunkerley's equation)")
C_EFFMASS = cite(RAO5, "Sec. 2.5 (Rayleigh's energy method: effect of the mass of the spring / beam; "
                       "cantilever with tip mass, effective beam mass 0.23 m)")
C_BEAMSTIFF = cite(RAO5, "Sec. 1.7 (spring elements: equivalent stiffness of beams, rods and shafts)")
C_BEAMSTIFF_GERE = cite(GERE8, "Appendix H, Tables H-1 and H-2 (deflections and slopes of cantilever and "
                               "simple beams)")
C_BEAM_CONT = cite(RAO5, "Sec. 8.5 (lateral vibration of beams: frequency equations and beta_n l values for "
                         "common boundary conditions)")
C_BLEVINS_BEAM = cite(BLEVINS, "Ch. 8, Table 8-1 (natural frequencies of single-span Euler-Bernoulli beams: "
                               "lambda_i = beta_i L)")
C_STRING = cite(RAO5, "Sec. 8.2 (transverse vibration of a string or cable: f_n = n c / (2 l), "
                      "c = sqrt(P / rho))")
C_STRING_HRW = cite(HRW10, "Ch. 16, Eq. 16-26 (v = sqrt(tau/mu)) and Eq. 16-66 (f = n v / (2 L))")
C_ROD = cite(RAO5, "Sec. 8.3 (longitudinal vibration of a bar) and Sec. 8.4 (torsional vibration of a shaft): "
                   "wave speeds sqrt(E/rho), sqrt(G/rho) and the natural frequencies for fixed/free ends")
C_PLATE_SS = cite(LEISSA, "Ch. 4, Sec. 4.1 (rectangular plate simply supported on all edges: "
                          "omega = pi^2 (m^2/a^2 + n^2/b^2) sqrt(D/(rho h)))")
C_PLATE_CIRC = cite(LEISSA, "Ch. 2, Sec. 2.1 (solid circular plates: clamped and simply supported frequency "
                            "equations; omega a^2 sqrt(rho h / D) = lambda^2) and Table 2.1 (clamped plate)")
C_PLATE_BLEVINS = cite(BLEVINS, "Ch. 11 (plates: flexural rigidity D = E h^3 / (12 (1 - nu^2)); frequency "
                                "parameters lambda^2)")

# ---- impact / shock / random -------------------------------------------------------------------------------------
C_IMPACT = cite(GERE8, "Ch. 2, Sec. 2.8 (impact loading: delta_max = delta_st + sqrt(delta_st^2 + "
                       "2 h delta_st), impact factor; mass striking with velocity v)")
C_SHOCK = cite(RAO5, "Sec. 4.5 (response to impulse and pulse loads) and Sec. 4.6 (response spectrum)")
C_SHOCK_HARRIS = cite(HARRIS6, "Ch. 8 (transient response to step and pulse functions: rectangular and "
                               "half-sine pulse response of an undamped system)")
C_RANDOM = cite(STEINBERG3, "Ch. 8 (random vibration: overall grms as the square root of the area under the "
                            "acceleration PSD; segments with constant dB/octave slopes)")
C_MILES = cite(MILES, "rms response of a lightly damped SDOF system to broadband random excitation, "
                      "x_rms = sqrt((pi/2) f_n Q W(f_n))")
C_MILES_STEIN = cite(STEINBERG3, "Ch. 8 (Miles' equation for the grms response of a resonance; 3-sigma rule)")
C_NAVMAT = cite(NAVMAT, "random vibration screening profile: 20-80 Hz +3 dB/oct, 80-350 Hz 0.04 g^2/Hz, "
                        "350-2000 Hz -3 dB/oct, overall 6.06 grms")
C_VIBCONV = cite(RAO5, "Sec. 1.10 (harmonic motion: velocity and acceleration of x = X sin(omega t); "
                       "peak, rms and peak-to-peak values)")
C_VIBCONV_HARRIS = cite(HARRIS6, "Ch. 1 (relations between displacement, velocity and acceleration amplitudes "
                                 "of sinusoidal vibration)")

# ---- balancing ---------------------------------------------------------------------------------------------------
C_UNBAL_FORCE = cite(RAO5, "Sec. 3.7 and Sec. 9.5 (rotating unbalance force F = m e omega^2)")
C_ISO_GRADE = cite(ISO21940, "Sec. 6 (balance quality grades G: e_per * Omega = G; U_per = e_per * m) and "
                             "Table 1 (balance quality grades for representative rigid rotors)")
C_ISO1940 = cite(ISO1940, "Sec. 5, Table 1 and Fig. 2 (balance quality grades; permissible residual specific "
                          "unbalance versus maximum service speed)")
C_BAL1 = cite(RAO5, "Sec. 9.5.1 (single-plane balancing with a trial weight: vector method)")
C_BAL2 = cite(RAO5, "Sec. 9.5.2 (two-plane balancing: influence-coefficient method)")
C_ENGINE = cite(RAO5, "Sec. 9.7 (unbalanced forces of a reciprocating engine: primary m r omega^2 cos(theta), "
                      "secondary m r omega^2 (r/l) cos(2 theta))")
C_ISO10816 = cite(ISO10816, "Annex B, Table B.1 (typical zone boundaries A/B, B/C, C/D for machine classes "
                            "I-IV, r.m.s. vibration velocity 10-1000 Hz)")
