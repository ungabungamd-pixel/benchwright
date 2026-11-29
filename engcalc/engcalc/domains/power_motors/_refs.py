"""Shared citations for the power_motors domain (one Citation per source, reused by every calculator).

Verification status of the locators (stated here so a reviewer knows what was checked):
- TI SLVA477C, SLVA372D and SLVA079: the PDFs were fetched from ti.com and their section outline and equations
  were read (SLVA477C/SLVA372D: section titles and Appendix/Sec. 8 summary formulas; SLVA079: Sec. 4 efficiency
  equation and its two worked examples, Sec. 12 Eqs. 10-11).
- maxon 'Key information' (May 2009): the catalogue text was read (pp. 36-43, incl. the motor/gear selection
  example on pp. 42-43). The text of pp. 36-37 was re-read for the stall-torque convention: the speed-torque
  line runs between n0 and MH (p. 36); 'Current gradient' (p. 37) equates the no-load current with the friction
  torque MR and gives the stall torque from the starting current (MH = kM x IA; the formula itself is typeset
  as a graphic, so it was confirmed numerically on the maxon RE 25 data sheet, see MX_RE25).
- maxon RE 25 data sheet (catalogue p. 77, April 2005): Motor Data lines 2-15 of order numbers 118740-118748 were
  read from the PDF. Stall torque = torque constant x starting current on every column (e.g. 118748: 89.7 mNm/A x
  1.47 A = 131.9 -> listed 132 mNm, while 89.7 x (1.47 - 0.007) = 131.2 would round to 131).
- TI TPS23731 data sheet (SLVSER7) Table 8-3 and TI TPS2373 data sheet (SLUSCD1C) Table 6 'Comparison of
  Operational Limits' were read on ti.com (same values in both).
- Linden 4e, Hughes & Drury 4e and Chapman 5e: chapter numbers and titles were checked against published tables
  of contents.
- IEC 61434 (It = Cn / 1 h) was checked against the IEC preview; IEC 61960-3 clause 7.7 against its contents list.
- Other textbook / standard locators (Nilsson & Riedel, Erickson & Maksimovic, HRW, Shigley, Gillespie,
  IEC 60034-1, IEC 60028, NEC, PVWatts) are given to section/chapter level from the editions named; they were
  not re-read for this port. Formulas citing them are standard results that are also derivable (see each
  calculator's formula and assumptions).
"""
from __future__ import annotations

from engcalc.core import cite

# ---- batteries --------------------------------------------------------------------------------------------
LINDEN4 = "T. B. Reddy (ed.), Linden's Handbook of Batteries, 4th ed., McGraw-Hill (2011)"
LINDEN_CH1 = cite(LINDEN4, "Ch. 1 'Basic Concepts' (cell and battery, capacity in ampere-hours, energy in "
                           "watt-hours = voltage x ampere-hours, discharge rate)")
LINDEN_CH3 = cite(LINDEN4, "Ch. 3 'Factors Affecting Battery Performance' (discharge current / C rate, Peukert "
                           "equation, type of discharge: continuous, intermittent, pulse; internal resistance)")
LINDEN_CH5 = cite(LINDEN4, "Ch. 5 'Battery Design' (series and parallel connection of cells into batteries)")
LINDEN_CH26 = cite(LINDEN4, "Ch. 26 'Lithium-Ion Batteries' (cell voltage limits, constant-current / "
                            "constant-voltage charging)")
IEC61434 = cite("IEC 61434:1996, Secondary cells and batteries containing alkaline or other non-acid "
                "electrolytes - Guide to designation of current in alkaline secondary cell and battery standards",
                "reference test current It = Cn / 1 h (It in A, Cn = rated capacity in Ah)",
                url="https://webstore.iec.ch/publication/5453")
IEC61960 = cite("IEC 61960-3:2017, Secondary cells and batteries containing alkaline or other non-acid "
                "electrolytes - Secondary lithium cells and batteries for portable applications - Part 3",
                "Clause 7.7 (battery internal resistance; the d.c. method takes the voltage change between two "
                "discharge currents)")
PEUKERT = cite("W. Peukert, Uber die Abhangigkeit der Kapacitat von der Entladestromstarke bei "
               "Bleiakkumulatoren, Elektrotechnische Zeitschrift 18 (1897)", "pp. 287-288 (empirical law "
                                                                              "I^k t = const)")

# ---- circuits ---------------------------------------------------------------------------------------------
NILSSON11 = "J. W. Nilsson, S. A. Riedel, Electric Circuits, 11th ed., Pearson (2019)"
NR_OHM = cite(NILSSON11, "Sec. 2.2 (Ohm's law); Secs. 3.1-3.2 (resistors in series and in parallel)")
NR_THEVENIN = cite(NILSSON11, "Sec. 4.10 (Thevenin equivalent: source voltage behind a series resistance); "
                              "Sec. 4.12 (maximum power transfer, P_max = V_th^2 / (4 R_th))")
NR_CAP = cite(NILSSON11, "Sec. 6.2 (capacitor: stored energy w = C v^2 / 2)")

# ---- power electronics ------------------------------------------------------------------------------------
SLVA477 = ("Texas Instruments, Basic Calculation of a Buck Converter's Power Stage, Application Note SLVA477C "
           "(Rev. C, PDF retrieved 2026)")
SLVA477_URL = "https://www.ti.com/lit/an/slva477b/slva477b.pdf"
BUCK_DUTY = cite(SLVA477, "Sec. 2 'Calculate the Maximum Switch Current' (maximum duty cycle D = VOUT / (VIN x "
                          "eta); inductor ripple current dIL = (VIN - VOUT) x D / (fS x L); switch current "
                          "ISW = dIL/2 + IOUT)", url=SLVA477_URL)
BUCK_L = cite(SLVA477, "Sec. 3 'Inductor Selection' (L = VOUT x (VIN - VOUT) / (dIL x fS x VIN); ripple "
                       "estimate dIL = (0.2 to 0.4) x IOUT)", url=SLVA477_URL)
BUCK_DIODE = cite(SLVA477, "Sec. 4 'Rectifier Diode Selection' (IF = IOUT x (1 - D), PD = IF x VF)", url=SLVA477_URL)
BUCK_FB = cite(SLVA477, "Sec. 5 'Output Voltage Setting' (R1 = R2 x (VOUT / VFB - 1); divider current >= 100 x "
                        "IFB)", url=SLVA477_URL)
BUCK_COUT = cite(SLVA477, "Sec. 7 'Output Capacitor Selection' (COUT,min = dIL / (8 x fS x dVOUT); ESR ripple "
                          "dVOUT(ESR) = ESR x dIL)", url=SLVA477_URL)
SLVA372 = ("Texas Instruments, Basic Calculation of a Boost Converter's Power Stage, Application Note SLVA372D "
           "(Rev. D, 2022)")
SLVA372_URL = "https://www.ti.com/lit/an/slva372c/slva372c.pdf"
BOOST_DUTY = cite(SLVA372, "Sec. 2 'Calculate the Maximum Switch Current' (D = 1 - VIN x eta / VOUT; dIL = VIN x "
                           "D / (fS x L); ISW = dIL/2 + IOUT / (1 - D))", url=SLVA372_URL)
BOOST_L = cite(SLVA372, "Sec. 3 'Inductor Selection' (L = VIN x (VOUT - VIN) / (dIL x fS x VOUT); ripple "
                        "estimate dIL = (0.2 to 0.4) x IOUT x VOUT / VIN)", url=SLVA372_URL)
BOOST_DIODE = cite(SLVA372, "Sec. 4 'Rectifier Diode Selection' (IF = IOUT)", url=SLVA372_URL)
BOOST_COUT = cite(SLVA372, "Sec. 7 'Output Capacitor Selection' (COUT,min = IOUT x D / (fS x dVOUT); dVOUT(ESR) "
                           "= ESR x (IOUT / (1 - D) + dIL / 2))", url=SLVA372_URL)
SLVA079 = ("B. S. Lee, Understanding the Terms and Definitions of LDO Voltage Regulators, Texas Instruments "
           "Application Report SLVA079 (October 1999)")
SLVA079_URL = "https://www.ti.com/lit/an/slva079/slva079.pdf"
LDO_EFF = cite(SLVA079, "Sec. 4 'Efficiency' (efficiency = Io Vo / ((Io + Iq) Vi), Examples 1 and 2); Sec. 1 "
                        "'Dropout Voltage'", url=SLVA079_URL)
LDO_THERMAL = cite(SLVA079, "Sec. 12 'Power Dissipation and Junction Temperature', Eq. 10 (PD(max) = (TJmax - TA) "
                            "/ R_thetaJA) and Eq. 11 (PD = (Vi - Vo) Io)", url=SLVA079_URL)
ERICKSON2 = "R. W. Erickson, D. Maksimovic, Fundamentals of Power Electronics, 2nd ed., Kluwer Academic (2001)"
EM_EFF = cite(ERICKSON2, "Ch. 1 'Introduction' (efficiency eta = P_out / P_in, loss P_loss = P_in - P_out)")
EM_CCM = cite(ERICKSON2, "Ch. 2 'Principles of Steady-State Converter Analysis' (inductor volt-second balance; "
                         "M(D) = D for the buck, 1/(1 - D) for the boost, -D/(1 - D) for the buck-boost)")
EM_DCM = cite(ERICKSON2, "Ch. 5 'The Discontinuous Conduction Mode' (CCM/DCM boundary: inductor ripple "
                         "half-amplitude equals the average inductor current)")
EM_TOPOLOGIES = cite(ERICKSON2, "Ch. 6 'Converter Circuits' (SEPIC M = D/(1 - D), Cuk M = -D/(1 - D))")
EM_RMS = cite(ERICKSON2, "Appendix A 'RMS Values of Commonly Observed Converter Waveforms' (pulsating and "
                         "trapezoidal waveforms)")

# ---- PoE --------------------------------------------------------------------------------------------------
IEEE8023 = cite("IEEE Std 802.3-2022, IEEE Standard for Ethernet", "Clause 33 (DTE power via MDI, Type 1/2 PSE "
                "and PD class power, cable loop resistance) and Clause 145 (power over 4 pairs, Type 3/4)")
TI_POE_LIMITS = cite("Texas Instruments, TPS23731 (IEEE 802.3bt PoE PD controller) data sheet, SLVSER7 (October "
                     "2020)", "Sec. 8.4.1 'PoE Overview', Table 8-3 'Comparison of "
                     "Operational Limits' (per Type: power loop resistance max, PSE output power min, PSE static "
                     "output voltage min, PD input power max, static PD input voltage for PD power <= 13 W and "
                     "> 13 W); the same table is Table 6 of the TPS2373 data sheet SLUSCD1C",
                     url="https://www.ti.com/document-viewer/lit/html/SLVSER7/GUID-BCD10938-C807-42CB-A573-"
                         "E01336120831")

# ---- motors -----------------------------------------------------------------------------------------------
HUGHES4 = ("A. Hughes, B. Drury, Electric Motors and Drives: Fundamentals, Types and Applications, 4th ed., "
           "Newnes/Elsevier (2013)")
HD_DC = cite(HUGHES4, "Ch. 3 'Conventional D.C. Motors' (T = k I, E = k omega, V = E + I R with the same "
                      "constant k in SI units; steady-state characteristics; dynamic behaviour and time-constants)")
HD_PM = cite(HUGHES4, "Ch. 9 'Synchronous and Brushless Permanent Magnet Machines and Drives'")
HD_STEP = cite(HUGHES4, "Ch. 10 'Stepping and Switched-Reluctance Motors' (step angle, steps per revolution, "
                        "step rate)")
HD_SELECT = cite(HUGHES4, "Ch. 11 'Motor/Drive Selection' (load torque, inertia, gearing, duty and rating)")
MAXON = "maxon motor ag, maxon DC motor and maxon EC motor: Key information, maxon catalogue, May 2009 edition"
MX_CONST = cite(MAXON, "p. 36 (motor as energy converter; speed constant kn and torque constant kM are not "
                       "independent: kn x kM = 30000/pi in rpm/V x mNm/A)")
MX_LINE = cite(MAXON, "pp. 36-37 'Motor diagrams' (p. 36: speed-torque line between the no-load speed n0 and the "
                      "stall torque MH; p. 37 'Current gradient': the no-load current I0 is equivalent to the "
                      "friction torque MR, stall torque MH = kM x IA with the starting current IA; 'Efficiency "
                      "curve': maximum efficiency is calculated from IA and I0)")
MX_RE25 = cite("maxon motor ag, maxon DC motor RE 25, 25 mm, Precious Metal Brushes CLL, 10 Watt, maxon catalogue "
               "April 2005 edition", "p. 77, Motor Data lines 2-15 for order numbers 118740-118748 (nominal "
               "voltage, no-load speed, stall torque, no-load current, starting current, terminal resistance, max. "
               "power output, max. efficiency, torque constant, speed constant)",
               url="https://medesign.seas.upenn.edu/uploads/Guides/Maxon118743.pdf")
MX_ACCEL = cite(MAXON, "p. 39 (acceleration at constant current/torque with load inertia; mechanical time "
                       "constant; multipole EC motors need 6 x pole pairs commutation steps per revolution)")
MX_THERMAL = cite(MAXON, "p. 40 'Thermal behavior' (winding temperature rise dT_W = (Rth1 + Rth2) x P_J with the "
                         "current I or I_RMS; winding resistance rises with the copper temperature coefficient)")
MX_SELECT = cite(MAXON, "p. 41 'Motor selection' (peak torque and effective (quadratically averaged, RMS) torque "
                        "of the work cycle; drive data referred to the motor shaft)")
MX_EXAMPLE = cite(MAXON, "pp. 42-43 'Example for motor/gear selection' (JL = 130000 gcm^2, friction 300 mNm, "
                         "60 rpm cycle: 463/300/137/0 mNm; gear >= 0.28 Nm continuous, 0.46 Nm intermittent; "
                         "84:1 gear, efficiency 59 %; winding kn = 689 rpm/V, kM = 13.9 mNm/A)")
CHAPMAN5 = "S. J. Chapman, Electric Machinery Fundamentals, 5th ed., McGraw-Hill (2012)"
CH_FREQ = cite(CHAPMAN5, "Ch. 3 'AC Machinery Fundamentals' (the rotating magnetic field: relationship between "
                         "electrical frequency and speed of field rotation, f_e = n_m P / 120 for P poles)")
CH_SLIP = cite(CHAPMAN5, "Ch. 6 'Induction Motors' (synchronous speed n_sync = 120 f_e / P; slip s = (n_sync - "
                         "n_m) / n_sync; rotor frequency f_r = s f_e)")
ACARNLEY4 = cite("P. Acarnley, Stepping Motors: A Guide to Theory and Practice, 4th ed., IEE Control Engineering "
                 "Series 63, The Institution of Electrical Engineers (2002)", "Ch. 1 (step angle and steps per "
                                                                             "revolution; step rate and speed)")
IEC60034 = cite("IEC 60034-1:2017, Rotating electrical machines - Part 1: Rating and performance",
                "Clause 8.6 (winding temperature by the resistance method: (theta2 + k) / (theta1 + k) = R2 / R1, "
                "k = 235 for copper, 225 for aluminium)")
IEC60085 = cite("IEC 60085:2007, Electrical insulation - Thermal evaluation and designation",
                "thermal classes Y 90, A 105, E 120, B 130, F 155, H 180, N 200, R 220 degC")
IEC60028 = cite("IEC 60028:1925, International standard of resistance for copper",
                "annealed copper at 20 degC: resistivity 1/58 ohm*mm^2/m, temperature coefficient 0.00393 1/K")
INCROPERA7 = cite("F. P. Incropera, D. P. DeWitt, T. L. Bergman, A. S. Lavine, Fundamentals of Heat and Mass "
                  "Transfer, 7th ed., John Wiley & Sons (2011)", "Sec. 3.1 (thermal resistance; series thermal "
                                                                 "circuit dT = q x sum(R_th))")

# ---- mechanics --------------------------------------------------------------------------------------------
HRW10 = "D. Halliday, R. Resnick, J. Walker, Fundamentals of Physics, 10th ed., John Wiley & Sons (2014)"
HRW_ROT = cite(HRW10, "Ch. 10, Module 10-1 (angular velocity), Module 10-3 (v = omega r), Module 10-4 (rotational "
                      "kinetic energy), Module 10-6 (torque), Module 10-7 (Newton's second law for rotation, "
                      "tau = I alpha), Table 10-2 (rotational inertias)")
HRW_FORCE = cite(HRW10, "Ch. 5-6 (Newton's second law; weight and normal force on an incline; friction)")
SHIGLEY10 = ("R. G. Budynas, J. K. Nisbett, Shigley's Mechanical Engineering Design, 10th ed., McGraw-Hill "
             "(2015)")
SH_SCREW = cite(SHIGLEY10, "Sec. 8-2 'The Mechanics of Power Screws' (T0 = F l / (2 pi); efficiency e = F l / "
                           "(2 pi T_R), Eqs. 8-1 to 8-4)")
SH_GEARS = cite(SHIGLEY10, "Ch. 13 'Gears - General' (gear trains: speed ratio, torque ratio)")
GILLESPIE = cite("T. D. Gillespie, Fundamentals of Vehicle Dynamics, Society of Automotive Engineers (1992)",
                 "Ch. 2 'Acceleration Performance' (force balance along the road incl. grade W sin(theta)); Ch. 4 "
                 "'Road Loads' (rolling resistance R_x = f_r W)")

# ---- solar ------------------------------------------------------------------------------------------------
PVPMC_NOCT = cite("Sandia National Laboratories, PV Performance Modeling Collaborative (PVPMC), 'NOCT Cell "
                  "Temperature' (accessed 2026)", "model T_c = T_a + (E/800)(NOCT - 20)(1 - eta/tau_alpha) x "
                  "9.5/(5.7 + 3.8 v); the reduced form used here drops the eta/tau_alpha term and takes the NOCT "
                  "wind speed", url="https://pvpmc.sandia.gov/modeling-guide/2-dc-module-iv/cell-temperature/"
                                    "noct-cell-temperature/")
PVWATTS = cite("A. P. Dobos, PVWatts Version 5 Manual, NREL Technical Report NREL/TP-6A20-62641 (September 2014)",
               "module DC power model P_dc = (E/1000) x P_dc0 x (1 + gamma (T_cell - 25 degC))",
               url="https://www.osti.gov/biblio/1158421")
IEC61215 = cite("IEC 61215:2005, Crystalline silicon terrestrial photovoltaic (PV) modules - Design "
                "qualification and type approval", "Clause 10.5 (nominal operating cell temperature, NOCT: "
                                                   "800 W/m^2, 20 degC ambient, 1 m/s wind, open circuit)")
IEC60904 = cite("IEC 60904-3:2019, Photovoltaic devices - Part 3: Measurement principles for terrestrial "
                "photovoltaic (PV) solar devices with reference spectral irradiance data",
                "reference spectral irradiance AM1.5G, total 1000 W/m^2 (with 25 degC cell temperature: STC)")
SANDIA_SAPV = cite("Sandia National Laboratories, Stand-Alone Photovoltaic Systems: A Handbook of Recommended "
                   "Design Practices, SAND87-7023 (updated 1995)", "system sizing worksheets (daily load, days of "
                   "storage, allowable depth of discharge, battery and array sizing with peak sun hours)")
NEC690 = cite("NFPA 70, National Electrical Code, 2020 ed., National Fire Protection Association (2019)",
              "Art. 690.7(A) (maximum PV system voltage: module open-circuit voltage corrected to the lowest "
              "expected ambient temperature with the manufacturer's temperature coefficient)")

# ---- rotors and propellers (multirotor.py) ----------------------------------------------------------------
LEISHMAN = cite("J. G. Leishman, Principles of Helicopter Aerodynamics, 2nd ed., Cambridge University Press (2006)",
                "Ch. 2 'Fundamentals of Rotor Aerodynamics' (momentum theory in hover: induced velocity "
                "v_h = sqrt(T / (2 rho A)), ideal power P = T^(3/2) / sqrt(2 rho A); disk loading; figure of merit "
                "FM = ideal power / actual power)")
MCCORMICK_PROP = cite("B. W. McCormick, Aerodynamics, Aeronautics, and Flight Mechanics, 2nd ed., John Wiley & Sons "
                      "(1995)", "Ch. 6 'Propellers' (thrust and power coefficients C_T = T / (rho n^2 D^4), "
                                "C_P = P / (rho n^3 D^5), n in rev/s)")
UIUC_PROPDB = cite("J. B. Brandt, R. W. Deters, G. K. Ananda, O. D. Dantsker, M. S. Selig, UIUC Propeller Database",
                   "definitions of C_T and C_P (same as McCormick) and measured static C_T, C_P for small propellers",
                   url="https://m-selig.ae.illinois.edu/props/propDB.html")
