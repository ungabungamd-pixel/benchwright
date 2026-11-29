"""Citations shared by the acoustics modules (no calculators here).

Locators: chapter-level locators are used for books where the section number could not be checked against the
printed page; standards are located by clause / table name. Where a table was transcribed from a web
reproduction, the URL is given and the table is tagged 'medium'.
"""
from __future__ import annotations

from engcalc.core import cite

# ---- books --------------------------------------------------------------------------------------------------
KINSLER4 = ("L. E. Kinsler, A. R. Frey, A. B. Coppens, J. V. Sanders, Fundamentals of Acoustics, 4th ed., "
            "John Wiley & Sons (2000)")
BIES4 = "D. A. Bies, C. H. Hansen, Engineering Noise Control: Theory and Practice, 4th ed., Spon Press (2009)"
BIES5 = "D. A. Bies, C. H. Hansen, C. Q. Howard, Engineering Noise Control, 5th ed., CRC Press (2017)"
BIES5_REPRO_URL = ("https://github.com/jmrplens/phonometry/blob/main/docs/buildings/design/"
                   "panel-sound-insulation.md")
VER_BERANEK2 = ("I. L. Ver, L. L. Beranek (eds.), Noise and Vibration Control Engineering: Principles and "
                "Applications, 2nd ed., John Wiley & Sons (2006)")
KUTTRUFF5 = "H. Kuttruff, Room Acoustics, 5th ed., Spon Press (2009)"
COX2 = ("T. J. Cox, P. D'Antonio, Acoustic Absorbers and Diffusers: Theory, Design and Application, 2nd ed., "
        "Taylor & Francis (2009)")
EVEREST6 = "F. A. Everest, K. C. Pohlmann, Master Handbook of Acoustics, 6th ed., McGraw-Hill Education (2015)"
FASTL3 = "H. Fastl, E. Zwicker, Psychoacoustics: Facts and Models, 3rd ed., Springer (2007)"

# ---- papers -------------------------------------------------------------------------------------------------
EYRING1930 = "C. F. Eyring, Reverberation time in 'dead' rooms, J. Acoust. Soc. Am. 1(2), 217-241 (1930)"
MILLINGTON1932 = "G. Millington, A modified formula for reverberation, J. Acoust. Soc. Am. 4(1), 69-82 (1932)"
SCHROEDER1962 = ("M. R. Schroeder, K. H. Kuttruff, On frequency response curves in rooms, J. Acoust. Soc. Am. "
                 "34(1), 76-80 (1962)")
SHARP1978 = ("B. H. Sharp, Prediction methods for the sound transmission of building elements, Noise Control "
             "Engineering 11(2), 53-63 (1978)")
KURZE1971 = "U. J. Kurze, G. S. Anderson, Sound attenuation by barriers, Applied Acoustics 4(1), 35-53 (1971)"
MAEKAWA1968 = "Z. Maekawa, Noise reduction by screens, Applied Acoustics 1(3), 157-173 (1968)"
DELANY1970 = ("M. E. Delany, E. N. Bazley, Acoustical properties of fibrous absorbent materials, Applied "
              "Acoustics 3(2), 105-116 (1970)")
BERANEK1957 = "L. L. Beranek, Revised criteria for noise in buildings, Noise Control 3(1), 19-27 (1957)"

# ---- standards / regulations ----------------------------------------------------------------------------------
ISO1683 = "ISO 1683:2015, Acoustics - Preferred reference values for acoustical and vibratory levels"
IEC61672 = "IEC 61672-1:2013, Electroacoustics - Sound level meters - Part 1: Specifications"
IEC61260 = ("IEC 61260-1:2014, Electroacoustics - Octave-band and fractional-octave-band filters - Part 1: "
            "Specifications")
ISO266 = "ISO 266:1997, Acoustics - Preferred frequencies"
ISO9613_1 = ("ISO 9613-1:1993, Acoustics - Attenuation of sound during propagation outdoors - Part 1: "
             "Calculation of the absorption of sound by the atmosphere")
ISO9613_2 = ("ISO 9613-2:1996, Acoustics - Attenuation of sound during propagation outdoors - Part 2: General "
             "method of calculation")
ISO354 = "ISO 354:2003, Acoustics - Measurement of sound absorption in a reverberation room"
ISO3744 = ("ISO 3744:2010, Acoustics - Determination of sound power levels and sound energy levels of noise "
           "sources using sound pressure - Engineering methods for an essentially free field over a reflecting "
           "plane")
ISO16283 = ("ISO 16283-1:2014, Acoustics - Field measurement of sound insulation in buildings and of building "
            "elements - Part 1: Airborne sound insulation")
ISO717 = ("ISO 717-1:2013, Acoustics - Rating of sound insulation in buildings and of building elements - "
          "Part 1: Airborne sound insulation")
ASTM_E413 = "ASTM E413-22, Classification for Rating Sound Insulation, ASTM International (2022)"
ASTM_C423 = ("ASTM C423-17, Standard Test Method for Sound Absorption and Sound Absorption Coefficients by the "
             "Reverberation Room Method, ASTM International (2017)")
ISO9612 = "ISO 9612:2009, Acoustics - Determination of occupational noise exposure - Engineering method"
ISO1996_1 = ("ISO 1996-1:2016, Acoustics - Description, measurement and assessment of environmental noise - "
             "Part 1: Basic quantities and assessment procedures")
IEC60268_4 = "IEC 60268-4:2018, Sound system equipment - Part 4: Microphones"
IEC60268_5 = "IEC 60268-5:2003, Sound system equipment - Part 5: Loudspeakers"
ADI_AN1112 = "J. Lewis, Microphone Specifications Explained, Analog Devices Application Note AN-1112 (2011)"
OSHA_1910_95 = ("U.S. Department of Labor, OSHA, 29 CFR 1910.95 Occupational noise exposure (hearing "
                "conservation amendment 1983; text accessed 2026-11-27)")
OSHA_URL = "https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.95"
OSHA_APPA_URL = "https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.95AppA"
OSHA_APPB_URL = "https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.95AppB"
NIOSH98 = ("NIOSH, Criteria for a Recommended Standard: Occupational Noise Exposure, Revised Criteria 1998, "
           "DHHS (NIOSH) Publication No. 98-126 (1998)")
NIOSH_URL = "https://www.cdc.gov/niosh/docs/98-126/"
NIOSH_BULLETIN = ("NIOSH Science Bulletin, Understanding Noise Exposure Limits: Occupational vs. General "
                  "Environmental Noise (2016-02-08; formerly on the NIOSH Science Blog)")
NIOSH_BULLETIN_URL = "https://www.cdc.gov/niosh/bulletin/2016/noise.html"
OSHA_OTM = ("U.S. Department of Labor, OSHA, OSHA Technical Manual (OTM) Section III: Chapter 5, Noise (page "
            "marked 'Updated: July 6, 2022'; text accessed 2026-11-27)")
OSHA_OTM_URL = "https://www.osha.gov/otm/section-3-health-hazards/chapter-5"
OSHA_LOI_2021 = ("U.S. Department of Labor, OSHA, standard interpretation letter of 2021-12-16, 'Application of the "
                 "Environmental Protection Agency's (EPA) proposed noise reduction rating (subject fit) (NRR (SF))'")
OSHA_LOI_2021_URL = "https://www.osha.gov/laws-regs/standardinterpretations/2021-12-16_0"
USSA1976 = ("U.S. Standard Atmosphere, 1976, NOAA / NASA / U.S. Air Force, NOAA-S/T 76-1562, U.S. Government "
            "Printing Office (1976)")

# ---- shared Citation objects ----------------------------------------------------------------------------------
C_LEVELS = cite(KINSLER4, "Ch. 5 (acoustic intensity I = p_rms^2/(rho c), specific acoustic impedance rho c, "
                          "decibel scales: sound pressure level and intensity level)")
C_REFVALUES = cite(ISO1683, "Table 1 (reference values in air: p0 = 20 uPa, I0 = 1 pW/m^2, W0 = 1 pW)")
C_COMBINE = cite(BIES4, "Ch. 1 (combining sound pressure levels: addition, subtraction and averaging of "
                        "decibels)")
C_SOUND_SPEED = cite(KINSLER4, "Ch. 5 (speed of sound in an ideal gas c = sqrt(gamma r T_K))")
C_AIR_M = cite(USSA1976, "Part 1 (sea-level mean molar mass of dry air M0 = 28.9644 kg/kmol; gamma = 1.40)")
C_SABINE = cite(KINSLER4, "Ch. 12 (architectural acoustics: Sabine reverberation time T = 0.161 V / A, "
                          "room constant, steady-state SPL in a room)")
C_SABINE_ISO = cite(ISO354, "clause on calculation of the equivalent sound absorption area "
                            "(A = 55.3 V / (c T) - 4 V m, with m = alpha / (10 lg e))")
C_EYRING = cite(EYRING1930, "reverberation formula T = 0.161 V / (-S ln(1 - alpha_mean))")
C_MILLINGTON = cite(MILLINGTON1932, "reverberation formula T = 0.161 V / (-sum S_i ln(1 - alpha_i))")
C_ROOM_BIES = cite(BIES4, "Ch. 7 (sound in enclosed spaces: Sabine/Eyring/Millington-Sette, room constant, "
                          "direct + reverberant field, critical distance)")
C_KUTTRUFF_MODES = cite(KUTTRUFF5, "Ch. 3 (normal modes of a rectangular room; Schroeder frequency "
                                   "f_s = 2000 sqrt(T/V))")
C_KINSLER_MODES = cite(KINSLER4, "Ch. 9 (rectangular cavity normal modes f = (c/2) sqrt((l/Lx)^2 + (m/Ly)^2 + "
                                 "(n/Lz)^2))")
C_TL_BIES = cite(BIES4, "Ch. 8 (partitions, enclosures and barriers: mass law, coincidence, Sharp's single and "
                        "double panel prediction, composite partitions, enclosures)")
C_TL_KINSLER = cite(KINSLER4, "Ch. 6 (reflection and transmission at normal incidence) and Ch. 12 "
                              "(transmission through walls, mass law)")
C_TL_VER = cite(VER_BERANEK2, "Ch. 11 (sound transmission through partitions: normal, field and random "
                              "incidence mass law)")
C_SHARP_BIES5 = cite(BIES5, "Sec. 7.2 (Eq. 7.40 normal-incidence mass law TL0 = 10 lg[1 + (pi f m/(rho c))^2]; "
                            "Eq. 7.42 field incidence TL0 - 5.5 dB for one-third-octave bands; Sharp's method: "
                            "field-incidence mass law up to f_c/2, straight line in lg f from f_c/2 to f_c, Eq. 7.44 "
                            "TL = 10 lg[1 + (pi f m/(rho c))^2] + 10 lg(2 eta f/(pi f_c)) from f_c upward; "
                            "design-chart point B TL = 20 lg(f_c m) + 10 lg eta - 44)", url=BIES5_REPRO_URL,
                     note="equation numbers and constants checked against a public reproduction of the 5th "
                          "edition (URL), not against the printed page")
C_SHARP = cite(SHARP1978,"single and double panel prediction method (mass law, coincidence region, "
                          "mass-air-mass resonance)")
C_MUFFLER = cite(KINSLER4, "Ch. 10 (pipes, resonators and filters: expansion chamber, Helmholtz resonator, end "
                           "corrections 0.6a unflanged and 0.85a flanged)")
C_OSHA = cite(OSHA_1910_95, "Table G-16 and Appendix A (dose D = 100 sum C/T, T = 8 / 2^((L-90)/5), "
                            "TWA = 16.61 log10(D/100) + 90; Table A-1)", url=OSHA_APPA_URL)
C_OSHA_MONITOR = cite(OSHA_1910_95, "paragraph (d)(2)(i) (levels from 80 to 130 dB integrated for the hearing "
                                    "conservation program); paragraph (c) action level 85 dB TWA", url=OSHA_URL)
C_OSHA_NRR = cite(OSHA_1910_95, "Appendix B (estimated A-weighted exposure under a protector: TWA(dBC) - NRR, "
                                "or TWA(dBA) - (NRR - 7))", url=OSHA_APPB_URL)
C_OSHA_OTM_THRESHOLD = cite(OSHA_OTM, "Appendix A, Table A-2 'Effect of Threshold Settings on Dosimeter Readout' "
                                      "(80-dBA threshold for the hearing conservation program / action level, "
                                      "90-dBA threshold for the PEL; 5-dB exchange, 90 dBA PEL)", url=OSHA_OTM_URL)
C_OSHA_DERATE = cite(OSHA_OTM, "Appendix F 'Noise Reduction Rating' (50 % safety factor on the NRR, beyond the "
                               "7-dB subtraction, used when considering engineering controls: 98 dBA - [(25 - 7) x "
                               "50 %] = 89 dBA; not used for hearing-protector adequacy: 98 - (25 - 7) = 80 dBA)",
                     url=OSHA_OTM_URL)
C_OSHA_DERATE_LOI = cite(OSHA_LOI_2021, "OSHA applies a 50 percent safety factor to the laboratory-based NRR, "
                                        "above and beyond the 7 dB subtraction ('NRR-7/2'), when considering "
                                        "engineering controls; not when evaluating HPD adequacy under the HCP",
                         url=OSHA_LOI_2021_URL)
C_NIOSH = cite(NIOSH98,"Ch. 1 (recommended exposure limit 85 dBA 8-h TWA with a 3-dB exchange rate; daily "
                        "dose and TWA = 10 log10(D/100) + 85)", url=NIOSH_URL)
