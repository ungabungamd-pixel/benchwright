"""Shared citations for the electrical_circuits domain (one Citation per source + locator).

Book locators (chapter/section) were written from the author's knowledge of these editions and were not
re-checked page by page against the printed books; every formula is also covered by hand-verified goldens.
"""
from __future__ import annotations

from engcalc.core import cite

# ---- books ------------------------------------------------------------------------------------------------
NILSSON11 = "J. W. Nilsson, S. A. Riedel, Electric Circuits, 11th ed., Pearson (2019)"
SEDRA7 = "A. S. Sedra, K. C. Smith, Microelectronic Circuits, 7th ed., Oxford University Press (2015)"
HH3 = "P. Horowitz, W. Hill, The Art of Electronics, 3rd ed., Cambridge University Press (2015)"
OAFE = ("T. Kugelstadt, Active Filter Design Techniques, Ch. 16 in R. Mancini (ed.), Op Amps for Everyone, "
        "Texas Instruments literature no. SLOD006B (2002)")

# ---- standards / application notes ------------------------------------------------------------------------
NEC2023 = "NFPA 70, National Electrical Code, 2023 ed., National Fire Protection Association (2022)"
IEC60028 = "IEC 60028:1925, International standard of resistance for copper"
IEC60228 = "IEC 60228:2004, Conductors of insulated cables"
IEC60063 = "IEC 60063:2015, Preferred number series for resistors and capacitors"
IEC60062 = "IEC 60062:2016, Marking codes for resistors and capacitors"
IEC60127 = "IEC 60127-1:2006, Miniature fuses - Part 1: Definitions for miniature fuses and general requirements"
ISO3 = "ISO 3:1973, Preferred numbers - Series of preferred numbers"
ASTMB258 = ("ASTM B258-18, Standard Specification for Standard Nominal Diameters and Cross-Sectional Areas of AWG "
            "Sizes of Solid Round Wires Used as Electrical Conductors (2018)")
GRAOVAC = ("D. Graovac, M. Puerschel, A. Kiep, MOSFET Power Losses Calculation Using the Data-Sheet Parameters, "
           "Infineon Technologies application note (2006)")
SI9 = "BIPM, The International System of Units (SI Brochure), 9th ed. (2019)"
IEC60115 = "IEC 60115-1:2020, Fixed resistors for use in electronic equipment - Part 1: Generic specification"
TI555 = ("Texas Instruments, NA555, NE555, SA555, SE555 Precision Timers, data sheet SLFS022K (September 1973, "
         "revised March 2026)")
TI555_URL = "https://www.ti.com/lit/ds/symlink/ne555.pdf"
LF_FUSEOLOGY = "Littelfuse, Fuseology Design Guide, Littelfuse Inc. (2022)"
LF_FUSEOLOGY_URL = "https://info.littelfuse.com/hubfs/Fuseology%20Design%20Guide.pdf"
EXPERTCE_NEC2023 = ("ExpertCE, Electrician's Guide for NEC 2023, lesson 'How does the 2023 NEC change standard "
                    "circuit breaker amp ratings?' (secondary source on the 2023 code change)")
EXPERTCE_NEC2023_URL = ("https://expertce.com/courses/electricians-guide-for-nec-2023/lessons/"
                        "how-does-the-2023-nec-change-standard-circuit-breaker-amp-ratings/")

# ---- citations ----------------------------------------------------------------------------------------------
OHM = cite(NILSSON11, "Sec. 2.2 (Ohm's law v = iR, p = i^2 R = v^2/R); Sec. 1.6 (power p = vi)")
SERIES_PARALLEL_R = cite(NILSSON11, "Sec. 3.1 (resistors in series), Sec. 3.2 (resistors in parallel)")
DIVIDERS = cite(NILSSON11, "Sec. 3.3 and 3.4 (voltage-divider and current-divider circuits)")
WHEATSTONE = cite(NILSSON11, "Sec. 3.6 (the Wheatstone bridge)")
DELTA_WYE = cite(NILSSON11, "Sec. 3.7 (delta-to-wye (pi-to-tee) equivalent circuits)")
NODE_VOLTAGE = cite(NILSSON11, "Sec. 4.2-4.4 (node-voltage method, including voltage sources)")
THEVENIN = cite(NILSSON11, "Sec. 4.10 (Thevenin and Norton equivalents), Sec. 4.12 (maximum power transfer)")
SUPERPOSITION = cite(NILSSON11, "Sec. 4.13 (superposition)")
INDUCTOR = cite(NILSSON11, "Sec. 6.1 (inductor: v = L di/dt, w = L i^2 / 2)")
CAPACITOR = cite(NILSSON11, "Sec. 6.2 (capacitor: i = C dv/dt, w = C v^2 / 2)")
LC_COMBINE = cite(NILSSON11, "Sec. 6.3 (series-parallel combinations of inductance and capacitance)")
FIRST_ORDER = cite(NILSSON11, "Sec. 7.1-7.4 (natural and step response of RL and RC circuits; general solution "
                              "x(t) = x_f + (x_0 - x_f) e^(-t/tau))")
SECOND_ORDER = cite(NILSSON11, "Sec. 8.1-8.4 (natural and step response of parallel and series RLC circuits)")
SECOND_ORDER_EX = cite(NILSSON11, "Example 8.1 (parallel RLC, R = 200 ohm, L = 50 mH, C = 0.2 uF)")
RMS = cite(NILSSON11, "Sec. 9.1 (the sinusoidal source; rms value of a periodic function)")
PHASOR_Z = cite(NILSSON11, "Sec. 9.4 (impedance and reactance of R, L, C), Sec. 9.5-9.6 (series and parallel "
                           "impedance combinations)")
TRANSFORMER = cite(NILSSON11, "Sec. 9.11 (the ideal transformer, impedance reflection)")
AC_POWER = cite(NILSSON11, "Sec. 10.2-10.5 (average and reactive power, power factor, complex power)")
THREE_PHASE = cite(NILSSON11, "Sec. 11.6 (power calculations in balanced three-phase circuits)")
FREQ_SELECTIVE = cite(NILSSON11, "Sec. 14.2-14.3 (series RC and RL low-pass and high-pass filters, "
                                 "w_c = 1/(RC) = R/L)")
BANDPASS_RLC = cite(NILSSON11, "Sec. 14.4 (series RLC band-pass: w_0 = 1/sqrt(LC), Q = w_0/beta, beta = R/L)")

SS_INVERTING = cite(SEDRA7, "Sec. 2.2 (the inverting configuration, G = -R2/R1; Sec. 2.2.4 weighted summer)")
SS_NONINV = cite(SEDRA7, "Sec. 2.3 (the noninverting configuration, G = 1 + R2/R1; voltage follower)")
SS_DIFF = cite(SEDRA7, "Sec. 2.4 (difference amplifiers; instrumentation amplifier)")
SS_INTEGRATOR = cite(SEDRA7, "Sec. 2.5 (the inverting integrator, unity-gain frequency 1/(CR))")
SS_OFFSET = cite(SEDRA7, "Sec. 2.6 (DC imperfections: offset voltage, input bias and offset currents)")
SS_BANDWIDTH = cite(SEDRA7, "Sec. 2.7 (frequency response of closed-loop amplifiers, f_3dB = f_t / (1 + R2/R1))")
SS_SLEW = cite(SEDRA7, "Sec. 2.8 (slew rate, full-power bandwidth f_M = SR / (2 pi V_omax))")
SS_DIODE = cite(SEDRA7, "Sec. 4.2 (forward-bias region, i = I_S (e^(v/V_T) - 1), V_T = kT/q); Sec. 4.3 "
                        "(small-signal resistance r_d = V_T / I_D)")
SS_ZENER = cite(SEDRA7, "Sec. 4.4 (Zener diodes; use of the Zener as a shunt regulator)")
SS_RECTIFIER = cite(SEDRA7, "Sec. 4.5 (rectifier with a filter capacitor - the peak rectifier: V_r = V_p/(f C R), "
                            "conduction interval, diode currents)")

HH_SWITCH = cite(HH3, "Sec. 2.2.1 (transistor switch: drive the base with I_B well above I_C / beta_min)")
HH_LED = cite(HH3, "Sec. 12.5 (optoelectronics: emitters - driving LEDs through a series current-limiting resistor)")

OAFE_SK_LP = cite(OAFE, "Sec. 16.3.2 (second-order low-pass filter: Sallen-Key topology)")
OAFE_MFB_LP = cite(OAFE, "Sec. 16.3.2 (second-order low-pass filter: multiple-feedback topology)")
OAFE_SK_HP = cite(OAFE, "Sec. 16.4.2 (second-order high-pass filter: Sallen-Key topology)")
OAFE_FUND = cite(OAFE, "Sec. 16.2 (fundamentals of low-pass filters: Butterworth and Tschebyscheff "
                       "characteristics, quality factor Q)")

NEC_AMPACITY = cite(NEC2023, "Table 310.16 (ampacities of insulated conductors, 30 degC ambient, not more than "
                             "three current-carrying conductors)")
NEC_AMBIENT = cite(NEC2023, "Sec. 310.15(B), Equation 310.15(B) (ambient temperature correction "
                            "I' = I sqrt((Tc - Ta')/(Tc - Ta)))")
NEC_BUNDLE = cite(NEC2023, "Table 310.15(C)(1) (adjustment factors for more than three current-carrying "
                           "conductors)")
NEC_SMALL = cite(NEC2023, "Sec. 240.4(D) (small conductors: maximum overcurrent protection)")
NEC_STD_RATINGS = cite(NEC2023, "Sec. 240.6(A) and Table 240.6(A) (standard ampere ratings 10 ... 6000 A; "
                                "additional standard fuse ratings 1, 3, 6 and 601 A)")
NEC2023_10A_BREAKER = cite(EXPERTCE_NEC2023, "Table 240.6(A) updated in 2023 to permit 10 A circuit breakers "
                                             "(previous minimum standard breaker 15 A; 10 A was listed only among "
                                             "the additional fuse ratings)", url=EXPERTCE_NEC2023_URL)
NEC_NEXT_SIZE = cite(NEC2023, "Sec. 240.4(B) (overcurrent devices rated 800 A or less: next higher standard "
                              "rating permitted)")
NEC_CONTINUOUS = cite(NEC2023, "Sec. 210.20(A) (continuous loads: overcurrent device rated not less than "
                               "125 % of the continuous load plus the noncontinuous load)")
NEC_VDROP = cite(NEC2023, "Sec. 210.19 informational note (voltage drop: 3 % on a branch circuit, 5 % total "
                          "recommended)")
NEC_TABLE8 = cite(NEC2023, "Chapter 9, Table 8 (conductor properties: area, DC resistance at 75 degC)")

AWG = cite(ASTMB258, "AWG definition: geometric progression of 39 steps from 0000 (0.4600 in) to 36 "
                     "(0.0050 in), d = 0.005 in * 92^((36 - n)/39); Table 1")
COPPER_STD = cite(IEC60028, "standard annealed copper at 20 degC: resistivity 1/58 ohm*mm^2/m, "
                            "temperature coefficient 0.00393 per K")
IEC60228_CIT = cite(IEC60228, "Table 2 (class 2 conductors) and Table 3 (class 5 conductors), maximum DC "
                              "resistance at 20 degC")
ESERIES = cite(IEC60063, "Table 1 (E3, E6, E12, E24) and Table 2 (E48, E96)")
COLOR_CODE = cite(IEC60062, "colour code for resistors (digits, multipliers, tolerances)")
R10 = cite(ISO3, "Table 1 (basic series R10)")
FUSE_DERATING = cite(LF_FUSEOLOGY, "Fuse Characteristics, Terms, and Consideration Factors (pp. 3-5), "
                                   "'Rerating' (fuses operated at no more than 75 % of the nominal rating at "
                                   "25 degC); Fuse Selection Checklist (p. 6), Selection Factors 1 and 3 and the "
                                   "Temperature Rerating Curves: fuse nominal current rating = normal operating "
                                   "current / (0.75 x percent of rating), worked example 1.5 A -> 2.0 A at 25 degC "
                                   "and 1.5 A / (0.75 x 0.80) = 2.5 A at 75 degC", url=LF_FUSEOLOGY_URL)
TIMER555_EQ = cite(TI555, "Sec. 6.3.1 Monostable Operation (t_w = 1.1 R_A C); Sec. 6.3.2 Astable Operation, "
                          "Eq. 1-4 (t_H = 0.693 (R_A + R_B) C, t_L = 0.693 R_B C, T = 0.693 (R_A + 2 R_B) C, "
                          "f = 1.44 / ((R_A + 2 R_B) C); C swings between the threshold level ~0.67 V_CC and the "
                          "trigger level ~0.33 V_CC)", url=TI555_URL)
TIMER555_LEVELS = cite(TI555, "Sec. 5.5 Electrical Characteristics (THRES voltage level typ 10 V at V_CC = 15 V "
                              "and 3.3 V at 5 V, NE555 range 8.8-11.2 V at 15 V; TRIG voltage level typ 5 V at "
                              "15 V and 1.67 V at 5 V)", url=TI555_URL)
JOULE_INTEGRAL = cite(IEC60127, "definitions (Joule integral I^2 t = integral of i^2 dt over the stated time)")
RESISTOR_DERATING = cite(IEC60115, "rated dissipation and derating curve (full rated power up to the rated "
                                   "ambient temperature, linear reduction to zero at the upper category "
                                   "temperature)")
MOSFET_GATE = cite(GRAOVAC, "switching times from the gate charge: gate current (V_drive - V_plateau)/R_G at "
                            "turn-on and V_plateau/R_G at turn-off; Miller interval t = Q_GD / I_G")
MOSFET_LOSSES = cite(GRAOVAC, "conduction losses P = R_DS(on) I_rms^2; switching losses with linearised "
                              "current/voltage transitions E = V I t / 2; gate-charge loss P = Q_g V_gs f_sw")

# ---- derating ---------------------------------------------------------------------------------------------
SD18_CAPS = ("NSWC Crane, SD-18 Part Requirement and Application Guide, Capacitors Derating, Rev. B (2007)")
SD18_CAPS_URL = ("https://www.navsea.navy.mil/Portals/103/Documents/NSWC_Crane/SD-18/PDFs/Products/Capacitors/"
                 "CapacitorsDeratingRevB.pdf")
NASA1201 = "NASA Preferred Reliability Practice PD-ED-1201, EEE Parts Derating"
NASA1201_URL = "https://extapps.ksc.nasa.gov/Reliability/Documents/Preferred_Practices/1201.pdf"
CAP_DERATING = cite(SD18_CAPS, "Derating Requirements and Table 1: fixed ceramic chip 60 % of rated voltage below "
                               "T_S; fixed aluminium electrolytic 70 % below T_S = T_MAX - 30 degC ('apply "
                               "additional derating where high voltage surges are known to occur')", url=SD18_CAPS_URL)
SEMI_DERATING = cite(NASA1201, "Table 1, Typical Part Derating Guidelines: capacitors max. 60 % of rated voltage; "
                               "semiconductor devices max. 75 % of rated voltage", url=NASA1201_URL)
CONNECTOR_SRC = ("Benchwright compilation (2026) of AMASS XT-series and J.S.T. SH/GH/PH/XH headline current "
                 "ratings")
CONNECTOR_RATINGS = cite(CONNECTOR_SRC, "table electrical_circuits.connector_current_ratings (continuous and burst "
                                        "rating per connector family)")
IEC60949 = cite("IEC 60949:1988+A1:2008, Calculation of thermally permissible short-circuit currents, taking into "
                "account non-adiabatic heating effects", "Sec. 3 (adiabatic equation I^2 t = K^2 S^2 ln((theta_f + "
                "beta)/(theta_i + beta))), Table I (copper: K = 226 A s^0.5/mm^2, beta = 234.5 degC)")
