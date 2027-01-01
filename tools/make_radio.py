# ruff: noqa: E501 - the tables are easier to read with one part in a line
"""Writes radio.lib: radio transistors, diodes, amplifiers, mixers, detectors, filters and cables.

Each part is set from a few typical values, which stand in the tables below. Run it after a change:
python tools/make_radio.py
"""

import math
from pathlib import Path

LIB = Path(__file__).parents[1] / "src/simplespice/library/radio.lib"
T92, S23, S89, S223 = ("TO-92", "300 120 150"), ("SOT-23", "430 200 150"), ("SOT-89", "125 50 150"), \
    ("SOT-223", "83 30 150")
SC70, T18, T39, X4 = ("SC-70", "600 300 150"), ("TO-18", "580 200 175"), ("TO-39", "175 35 200"), \
    ("SOT-23", "430 200 150")

# name: VCEO, IC, hFE, fT in GHz, at this current in mA, capacitance collector to base and of the
# emitter in pF, package, use
NPN = {
    "BF199": (25, .025, 85, .55, 5, .3, 1.5, T92, "IF amplifier"),
    "BF240": (40, .025, 110, .4, 1, .28, 1.2, T92, "AM and FM IF amplifier"),
    "BF494": (20, .03, 115, .26, 1, .85, 2, T92, "mixer and amplifier up to VHF"),
    "BF959": (20, .1, 85, 1.1, 20, .65, 3, T92, "driver for SAW filters"),
    "BFY90": (15, .025, 50, 1.4, 25, .8, 1.5, T18, "amplifier up to UHF"),
    "2N918": (15, .05, 50, .8, 4, 1, 1.5, T18, "amplifier and oscillator up to UHF"),
    "2N5179": (12, .05, 70, 1.4, 5, .7, 1, T18, "amplifier and oscillator up to UHF"),
    "2N2857": (15, .04, 80, 1.6, 5, .6, 1, T18, "low noise up to UHF"),
    "2N3866": (30, .4, 50, .8, 50, 2, 9, T39, "1 W at 400 MHz"),
    "2N4427": (20, .4, 50, .5, 50, 2.5, 9, T39, "1 W at 175 MHz and 12 V"),
    "2N5109": (20, .4, 70, 1.2, 50, 1.8, 8, T39, "strong signals, shortwave to VHF"),
    "2N5943": (30, .4, 75, 1.2, 50, 1.6, 8, T39, "strong signals, cable TV"),
    "2N3553": (40, 1, 40, .5, 100, 8, 30, T39, "2.5 W at 175 MHz"),
    "BFR90": (15, .025, 90, 5, 14, .4, .7, X4, "low noise up to 1 GHz, 3 legs"),
    "BFR91": (12, .035, 90, 5, 30, .7, 1.5, X4, "low noise up to 1 GHz, 3 legs"),
    "BFR96": (15, .1, 80, 5, 50, 1, 4, X4, "antenna amplifier, 3 legs"),
    "BFW92": (15, .025, 60, 1.6, 25, .6, 1, X4, "antenna amplifier, 3 legs"),
    "BFR92A": (15, .025, 90, 5, 14, .35, .8, S23, "low noise up to 2 GHz"),
    "BFR505": (15, .018, 120, 9, 5, .3, .4, S23, "low noise at a small current"),
    "BFR520": (15, .07, 120, 9, 20, .4, 1, S23, "low noise up to 2 GHz"),
    "BFR540": (15, .12, 120, 9, 40, .6, 2, S23, "up to 2 GHz"),
    "BFG505": (15, .018, 120, 9, 5, .2, .4, X4, "low noise at a small current, 4 pins"),
    "BFG520": (15, .07, 120, 9, 20, .3, 1, X4, "low noise up to 2 GHz, 4 pins"),
    "BFG540": (15, .12, 120, 9, 40, .5, 2, X4, "up to 2 GHz, 4 pins"),
    "BFG35": (18, .15, 70, 4, 100, 1.2, 7, S223, "antenna amplifier"),
    "BFG135": (15, .15, 130, 7, 100, 1.2, 7, S223, "antenna amplifier"),
    "BFG591": (15, .2, 90, 7, 70, .7, 5, S223, "antenna amplifier"),
    "2SC1674": (20, .02, 90, .6, 1, .9, 1, T92, "FM tuner"),
    "2SC1923": (30, .02, 100, .55, 1, .7, 1, T92, "FM tuner and IF"),
    "2SC1906": (19, .05, 100, 1, 10, 1, 2.5, T92, "VHF amplifier and oscillator"),
    "2SC2570A": (12, .07, 100, 5, 20, .7, 1.5, T92, "low noise up to UHF"),
    "2SC3355": (12, .1, 120, 6.5, 20, .65, 1.5, T92, "low noise up to 1 GHz"),
    "2SC3356": (12, .1, 120, 7, 20, .55, 1.5, S23, "low noise up to 1 GHz"),
    "2SC3357": (12, .1, 120, 6.5, 20, .65, 1.5, S89, "low noise, strong signals"),
    "2SC3358": (12, .1, 120, 7, 20, .55, 1.5, X4, "low noise up to 1 GHz, 4 legs"),
    "2SC4226": (12, .1, 110, 4.5, 7, .7, .9, SC70, "low noise up to 1 GHz"),
    "2SC5006": (12, .1, 110, 4.5, 7, .7, .9, SC70, "low noise up to 1 GHz"),
    "NE85633": (12, .1, 120, 7, 20, .55, 1.5, S23, "low noise up to 1 GHz"),
    "MRF901": (15, .03, 80, 4.5, 15, .4, .9, X4, "low noise up to 1 GHz, 4 legs"),
    "MRF571": (10, .07, 90, 8, 50, .7, 2, X4, "low noise up to 2 GHz, 4 legs"),
    "MMBR571": (10, .07, 90, 8, 50, .7, 2, S23, "low noise up to 2 GHz"),
    "MRF951": (10, .1, 90, 8, 30, .45, 1.8, X4, "low noise up to 2 GHz, 4 pins"),
    "AT-41486": (12, .06, 150, 8, 25, .2, 1, X4, "low noise up to 4 GHz, 4 legs"),
    "AT-42085": (12, .08, 150, 8, 35, .28, 1.5, X4, "up to 4 GHz, 4 legs"),
}
PNP = {
    "BF450": (40, .025, 90, .375, 1, .35, 1.2, T92, "AM and FM amplifier"),
    "BF970": (35, .03, 50, .9, 3, .5, .9, T92, "mixer and oscillator up to UHF"),
    "BF979": (20, .05, 50, 1.35, 10, .6, 1.2, T92, "amplifier up to UHF"),
    "BFT92": (15, .025, 50, 5, 14, .6, .8, S23, "low noise up to 1 GHz"),
    "BFT93": (12, .035, 50, 5, 30, .9, 1.5, S23, "low noise up to 1 GHz"),
}
# name: volts, amps, mS at 10 mA, input capacitance in pF, gate voltage that switches it off, use
DUAL = {
    "DGMOS": (20, .03, 18, 2.5, -1, "Any dual-gate MOSFET"),
    "BF960": (20, .025, 12, 1.8, -1, "amplifier up to 900 MHz"),
    "BF961": (20, .03, 15, 3.7, -1.2, "amplifier up to 300 MHz"),
    "BF964S": (20, .03, 18.5, 2.5, -1, "amplifier up to 300 MHz"),
    "BF966S": (20, .03, 18.5, 2.2, -1, "amplifier up to 900 MHz"),
    "BF981": (20, .02, 14, 2.1, -1, "low noise up to 300 MHz"),
    "BF982": (20, .04, 25, 4, -.8, "amplifier up to 300 MHz"),
    "BF991": (20, .02, 14, 2.1, -1, "low noise up to 300 MHz, SMD"),
    "BF994S": (20, .03, 18.5, 2.5, -1, "amplifier up to 300 MHz, SMD"),
    "BF996S": (20, .03, 18, 2.3, -1, "amplifier up to 900 MHz, SMD"),
    "BF997": (20, .03, 18, 2.5, -1, "amplifier up to 1 GHz, SMD"),
    "40673": (20, .05, 12, 6, -2, "amplifier and mixer up to 400 MHz"),
    "3N211": (27, .05, 24, 5, -1, "amplifier and mixer up to 300 MHz"),
}
# name: volts, amps, siemens at this current, gate voltage where it begins, Ciss, Coss, Crss in pF
# at this voltage, use
POWER = {
    "MRF134": (65, .9, .1, .1, 3, 7, 9.7, 2.3, 28, "5 W up to 400 MHz"),
    "MRF136": (65, 2.5, .5, .5, 3, 24, 27, 5.5, 28, "15 W up to 400 MHz"),
    "MRF137": (65, 5, .75, .5, 3, 62, 74, 11, 28, "30 W up to 400 MHz"),
    "MRF150": (125, 16, 6, 5, 3, 400, 240, 40, 50, "150 W up to 150 MHz"),
    "MRF151": (125, 16, 6, 5, 3, 350, 220, 15, 50, "150 W up to 175 MHz"),
    "BLF177": (125, 16, 6.2, 5, 3, 480, 190, 14, 50, "150 W up to 108 MHz"),
    "SD2931": (125, 20, 6, 10, 3, 480, 190, 18, 50, "150 W up to 175 MHz"),
}
# GaN and GaAs: volts, amps, siemens at this current, gate voltage where it begins, Cgs, Cgd, Cds in pF
HEMT = {
    "CGH40010": (84, 3.5, .7, .6, -3, 4.3, .2, 1.1, "GaN transistor, 10 W up to 6 GHz, 28 V. The gate needs a "
                 "negative voltage"),
    "CGH40025": (84, 7, 1.4, 1.2, -3, 8.6, .4, 2.2, "GaN transistor, 25 W up to 6 GHz, 28 V. The gate needs a "
                 "negative voltage"),
    "ATF-54143": (5, .12, .41, .06, .3, 1.73, .255, .27, "GaAs transistor with little noise up to 6 GHz, "
                  "0.5 dB at 2 GHz"),
    "ATF-55143": (5, .1, .22, .01, .38, .62, .16, .17, "GaAs transistor with little noise up to 6 GHz at a "
                  "small current"),
    "ATF-34143": (5.5, .118, .23, .06, -.5, .8, .16, .16, "GaAs transistor with little noise up to 10 GHz. It "
                  "conducts without a gate voltage"),
    "SAV-541": (5, .12, .39, .06, .3, 1.7, .25, .27, "GaAs transistor with little noise up to 6 GHz"),
}
# name: dB at 100 MHz, GHz where 3 dB are lost, dBm at 1 dB of compression, V and A at the output, maker
MMIC = {
    "MMIC": (20, 3, 15, 5, .06, "Any amplifier"),
    "MAR-1": (18.5, .9, 1.5, 5, .017, ""), "MAR-3": (12.5, 2, 10, 5, .035, ""),
    "MAR-6": (22, .8, 2, 3.5, .016, ", little noise"), "MAR-8A": (31.5, .4, 12.5, 3.7, .036, ""),
    "ERA-1": (12.3, 8, 12, 3.4, .04, ""), "ERA-2": (16.2, 6, 13, 3.4, .04, ""),
    "ERA-3": (22.1, 3, 12.5, 3.2, .035, ""), "ERA-5": (20.2, 4, 18.4, 4.9, .065, ""),
    "ERA-6": (12.6, 6, 17.9, 5, .07, ""),
    "GALI-1": (12.7, 8, 12.2, 3.4, .04, ""), "GALI-2": (16.2, 6, 12.9, 3.5, .04, ""),
    "GALI-3": (22.4, 3, 12.5, 3.3, .035, ""), "GALI-5": (20.6, 4, 18, 4.4, .065, ""),
    "GALI-6": (12.2, 6, 18.2, 5, .07, ""), "GALI-51": (18.1, 4, 18, 4.5, .065, ""),
    "GALI-55": (21.9, 3, 15, 4.3, .05, ""), "GALI-74": (25.1, 1, 18.3, 4.8, .08, ""),
    "GALI-S66": (22, 2, 2.8, 3.5, .016, ", little noise"),
    "PGA-103": (25, .45, 22.5, 5, .097, ", little noise and strong signals"),
    "PSA4-5043": (25, .5, 21, 5, .058, ", little noise"),
    "SPF5189Z": (24, .5, 22.7, 5, .09, ", little noise and strong signals"),
    "SPF5043Z": (22, .8, 22, 5, .046, ", little noise"), "SBB5089Z": (20.5, 4, 20, 5, .075, ""),
    "MSA-0386": (12.5, 2.4, 10, 5, .035, ""), "MSA-0686": (20, .8, 2, 3.5, .016, ""),
    "MSA-1105": (12.5, 1.5, 17.5, 5.5, .06, ""), "HMC313": (17, 6, 14, 5, .047, ""),
    "ADL5541": (15.5, 6, 17, 5, .09, ""), "ADL5542": (20, 5, 19, 5, .093, ""),
    "ADL5544": (17.6, 6, 17.5, 5, .055, ""), "ADL5601": (15.5, 4, 18.5, 5, .083, ""),
    "ADL5602": (20, 4, 19.5, 5, .089, ""), "ADL5611": (22.2, 4, 21, 5, .094, ""),
}
# name: dB of loss, dBm of the oscillator, MHz from, to, IF up to
MIXERS = {
    "DBM": (6, 7, 1, 1000, 1000, "Any ring mixer"),
    "SBL-1": (5.5, 7, 1, 500, 500, ""), "SBL-1X": (6, 7, 10, 1000, 500, ""), "SRA-1": (5.5, 7, .5, 500, 500, ""),
    "TUF-1": (5.8, 7, 2, 600, 600, ""), "TUF-3": (5, 7, .15, 400, 400, ""), "TUF-5": (6.6, 7, 20, 1500, 1000, ""),
    "ADE-1": (5, 7, .5, 500, 500, ", SMD"), "ADE-1H": (5.3, 17, .5, 500, 500, ", SMD, for strong signals"),
    "ADE-6": (4.6, 7, .05, 250, 250, ", SMD"), "ADE-11X": (7.1, 7, 10, 2000, 1000, ", SMD"),
    "ADE-25MH": (6.9, 13, 5, 2500, 1500, ", SMD"), "ADE-35": (6.8, 7, 5, 3500, 1500, ", SMD"),
    "ADE-42MH": (7.5, 13, 5, 4200, 3500, ", SMD"),
}
# name: ratio of the impedances, MHz from, to, package
TRAFOS = {
    "T1-1T": (1, .05, 200, ""), "T1-6T": (1, .015, 300, ""), "T2-1T": (2, .07, 200, ""),
    "T4-1": (4, .2, 350, ""), "T4-6T": (4, .02, 250, ""), "T9-1": (9, .15, 200, ""), "T16-1": (16, .3, 120, ""),
    "T36-1": (36, .03, 20, ""), "TC1-1T": (1, .4, 500, ", SMD"), "TC1-1-13M": (1, 4.5, 3000, ", SMD"),
    "TC4-1T": (4, .5, 300, ", SMD"), "TCM4-19": (4, 10, 1900, ", SMD"), "ADT1-1WT": (1, .4, 800, ", SMD"),
    "ADT2-1T": (2, .4, 450, ", SMD"), "ADT4-1WT": (4, 2, 775, ", SMD"), "ADT9-1T": (9, 2, 280, ", SMD"),
    "ETC1-1-13": (1, 4.5, 3000, ", SMD"),
}
# name: Hz in the middle, width, dB of loss, ohms at both ends, title
FILTERS = {
    "RFFILTER": (433.92e6, 2e6, 2, 50, "Any filter"),
    "CFW455B": (455e3, 30e3, 4, 1500, "Ceramic filter 455 kHz, ±15 kHz"),
    "CFW455C": (455e3, 25e3, 4, 1500, "Ceramic filter 455 kHz, ±12.5 kHz"),
    "CFW455D": (455e3, 20e3, 4, 1500, "Ceramic filter 455 kHz, ±10 kHz"),
    "CFW455E": (455e3, 15e3, 6, 1500, "Ceramic filter 455 kHz, ±7.5 kHz"),
    "CFW455F": (455e3, 12e3, 6, 2000, "Ceramic filter 455 kHz, ±6 kHz"),
    "CFW455G": (455e3, 9e3, 6, 2000, "Ceramic filter 455 kHz, ±4.5 kHz"),
    "CFW455H": (455e3, 6e3, 6, 2000, "Ceramic filter 455 kHz, ±3 kHz"),
    "CFW455I": (455e3, 4e3, 7, 2000, "Ceramic filter 455 kHz, ±2 kHz"),
    "SFE10M7_MA": (10.7e6, 280e3, 4, 330, "Ceramic filter 10.7 MHz, 280 kHz wide"),
    "SFE10M7_MS2": (10.7e6, 230e3, 4, 330, "Ceramic filter 10.7 MHz, 230 kHz wide"),
    "SFE10M7_MS3": (10.7e6, 180e3, 4.5, 330, "Ceramic filter 10.7 MHz, 180 kHz wide"),
    "SFE10M7_MJ": (10.7e6, 150e3, 4.5, 330, "Ceramic filter 10.7 MHz, 150 kHz wide"),
    "SFE10M7_MHY": (10.7e6, 110e3, 5, 330, "Ceramic filter 10.7 MHz, 110 kHz wide"),
    "SFSH4M5": (4.5e6, 180e3, 4, 1000, "Ceramic filter 4.5 MHz for the sound of TV"),
    "SFSH5M5": (5.5e6, 200e3, 4, 600, "Ceramic filter 5.5 MHz for the sound of TV"),
    "XF_9M_SSB": (9e6, 2400, 3.5, 500, "Crystal filter 9 MHz for SSB, 2.4 kHz wide"),
    "XF_9M_CW": (9e6, 500, 5, 500, "Crystal filter 9 MHz for Morse, 500 Hz wide"),
    "XF_9M_AM": (9e6, 5000, 3.5, 500, "Crystal filter 9 MHz for AM, 5 kHz wide"),
    "XF_10M7_15": (10.7e6, 15e3, 2.5, 3000, "Crystal filter 10.7 MHz, 15 kHz wide"),
    "XF_10M7_7": (10.7e6, 7.5e3, 3, 1800, "Crystal filter 10.7 MHz, 7.5 kHz wide"),
    "XF_21M4_15": (21.4e6, 15e3, 2, 1500, "Crystal filter 21.4 MHz, 15 kHz wide"),
    "XF_45M_15": (45e6, 15e3, 2, 800, "Crystal filter 45 MHz, 15 kHz wide"),
    "SAW_315M": (315e6, 1e6, 2, 50, "SAW filter 315 MHz"),
    "SAW_433M92": (433.92e6, 1.7e6, 2, 50, "SAW filter 433.92 MHz"),
    "SAW_868M": (868.3e6, 2e6, 2.5, 50, "SAW filter 868.3 MHz"),
    "SAW_915M": (915e6, 26e6, 2, 50, "SAW filter 915 MHz"),
    "SAW_1090M": (1090e6, 30e6, 2, 50, "SAW filter 1090 MHz for the signals of aircraft"),
    "SAW_1575M": (1575.42e6, 20e6, 1, 50, "SAW filter 1575 MHz for GPS"),
    "SAW_2450M": (2450e6, 100e6, 1.5, 50, "Filter 2.45 GHz for WLAN and Bluetooth"),
}
# name: pF at the first voltage, pF at the second one, ohms, largest voltage, use
VARACTORS = {
    "BB105": (11.5, 3, 2.3, 25, .8, 28, "UHF tuning"), "BB112": (470, 1, 21, 8.5, 1.5, 12, "AM tuning"),
    "BB212": (560, .5, 22, 8, 1.5, 12, "AM tuning, one of a pair"),
    "BB204": (39.5, 3, 15, 30, .2, 30, "FM tuning, one of a pair"),
    "BB405": (18, 1, 2.1, 28, .75, 28, "UHF tuning"), "BB640": (69, 1, 3.05, 28, 1.15, 30, "cable TV tuning"),
    "BB644": (41.8, 1, 2.55, 28, .6, 30, "VHF tuning"), "BB664": (41.8, 1, 2.55, 28, .6, 30, "VHF tuning"),
    "BB669": (56.5, 1, 2.7, 28, .7, 30, "VHF tuning"), "BB814": (44.75, 2, 20.8, 8, .18, 18, "FM tuning, one of a pair"),
    "BB833": (9.3, 1, .75, 28, 1.8, 30, "satellite tuners"), "BB837": (6.6, 1, .52, 28, 1.5, 30, "satellite tuners"),
    "BB857": (6.6, 1, .52, 28, 1.5, 30, "satellite tuners"), "BBY53": (5.3, 1, 2.4, 3, .47, 6, "oscillators at low voltage"),
    "BBY57": (17.5, 1, 4.7, 4, .3, 10, "oscillators at low voltage"),
    "1SV149": (435, 1, 19.9, 8, 1.5, 15, "AM tuning"), "1SV101": (30, 3, 13, 9, .3, 15, "FM tuning"),
}
for _n, _c in (("1N5441A", 6.8), ("1N5443A", 10), ("1N5444A", 12), ("1N5445A", 15), ("1N5446A", 18), ("1N5448A", 22),
               ("1N5449A", 27), ("1N5450A", 33), ("1N5451A", 39), ("1N5452A", 47), ("1N5453A", 56), ("1N5455A", 82),
               ("1N5456A", 100)):
    VARACTORS[_n] = (_c, 4, round(_c * .47, 3), 30, round(1 / (6.283 * 50e6 * _c * 1e-12 * 400), 2), 30,
                     "tuning, for any frequency")
# name: ohms at 10 mA, smallest ohms, pF, carrier lifetime in ns, volts, use
PINS = {
    "BA243": (.7, .4, 1.3, 120, 20, "switch for VHF tuners"), "BA244": (.4, .25, 1.3, 120, 20, "switch for VHF tuners"),
    "BA482": (.5, .3, 1, 120, 35, "switch for VHF tuners"), "BA592": (.36, .2, 1, 120, 35, "switch for tuners"),
    "BA595": (7, 2, .23, 1600, 50, "attenuators"), "BAR63-02": (1, .6, .23, 75, 50, "switch up to 3 GHz"),
    "BAR64-02": (2.1, .6, .2, 1550, 150, "attenuators and switches"), "BAR65-02": (.56, .4, .5, 80, 30, "switch up to 3 GHz"),
    "BAR67-02": (1, .5, .35, 700, 150, "switch and attenuator"), "BAR88-02": (.6, .35, .28, 500, 80, "antenna switch"),
    "BAR89-02": (.8, .4, .19, 800, 80, "antenna switch"), "BAR90-02": (.8, .4, .25, 750, 80, "antenna switch"),
    "HSMP-3890": (1.9, .8, .3, 200, 100, "switch"), "HSMP-3820": (.6, .4, .8, 70, 50, "switch and limiter"),
    "MPN3404": (.7, .3, 1.3, 120, 20, "switch for VHF tuners"), "1N5767": (14, 1.5, .4, 1300, 100, "attenuators"),
}
# name: IS, N, RS, pF, M, volts, use. Germanium below
DETECTORS = {
    "HSMS-2800": (3e-8, 1.08, 30, 1.6, .5, 75, "mixer and clamp for high voltages"),
    "HSMS-2810": (4.8e-9, 1.08, 10, 1.1, .5, 25, "mixer with little noise"),
    "HSMS-2820": (2.2e-8, 1.08, 6, .7, .5, 15, "mixer and detector up to 4 GHz"),
    "HSMS-2850": (3e-6, 1.06, 25, .18, .5, 3.8, "detector without bias, up to 1.5 GHz"),
    "HSMS-2860": (5e-8, 1.08, 6, .18, .5, 7, "detector up to 5.8 GHz"),
    "SMS3922": (3e-8, 1.08, 9, .7, .5, 20, "mixer and detector up to UHF"),
    "SMS7621": (4e-8, 1.05, 12, .1, .35, 3, "detector and mixer up to 24 GHz"),
    "SMS7630": (5e-6, 1.05, 20, .14, .4, 2, "detector without bias, for energy from radio waves"),
    "BAT15-03": (1.3e-7, 1.08, 5, .23, .2, 4, "mixer up to 12 GHz"),
    "BAT68": (8e-9, 1.05, 10, .75, .3, 8, "mixer and detector up to UHF"),
    "1N5712": (2.2e-9, 1.08, 16, 1.1, .5, 20, "mixer and detector up to UHF"),
}
GERMANIUM = {
    "1N34A": (2e-7, 1.3, 7, .8, .4, 60, .05), "1N60": (6e-7, 1.3, 20, .8, .4, 40, .05),
    "1N270": (4e-7, 1.3, 2.5, .8, .4, 100, .2), "OA90": (6e-7, 1.3, 30, .8, .4, 30, .045),
    "OA91": (3e-7, 1.3, 45, .8, .4, 115, .05), "OA95": (3e-7, 1.3, 45, .8, .4, 115, .05),
    "AA119": (5e-7, 1.3, 40, .8, .4, 45, .035),
}
# logarithmic detectors: volts for each dB, dBm of 0 V, ohms at the input, GHz, A, supply, use
LOGS = {
    "AD8307": (.025, -84, 1100, .5, .0075, "2.7 5.5", "92 dB, DC to 500 MHz"),
    "AD8310": (.024, -108, 1000, .44, .008, "2.7 5.5", "95 dB, fast, DC to 440 MHz"),
    "AD8313": (.018, -100, 900, 2.5, .0137, "2.7 5.5", "70 dB, 100 MHz to 2.5 GHz"),
    "AD8317": (-.022, 15, 500, 10, .022, "3 5.5", "55 dB, 1 MHz to 10 GHz. OUT falls with the power"),
    "AD8318": (-.025, 20, 1200, 8, .068, "4.5 5.5", "70 dB, 1 MHz to 8 GHz. OUT falls with the power"),
    "AD8319": (-.022, 15, 500, 10, .022, "3 5.5", "45 dB, 1 MHz to 10 GHz. OUT falls with the power"),
}
# name: dB lost at 1 GHz, dB between the open ports, supply, A, whether the open port has 50 ohm, use
SWITCHES = {
    "PE4259": (.35, 30, "1.8 3.3", 9e-6, 0, "10 MHz to 3 GHz"), "ADG918": (.8, 43, "1.65 2.75", 1e-7, 1, "0 to 2 GHz"),
    "ADG919": (.8, 37, "1.65 2.75", 1e-7, 0, "0 to 2 GHz"), "HMC349": (.9, 55, "4.5 5.5", 1e-3, 1, "0 to 4 GHz"),
}
_C = "Coaxial cable, "
_K = "Thin coaxial cable, "
_D = "Thick coaxial cable, "
# name: title, ohms, velocity, dB in 100 m at 100 MHz, text
CABLES = {
    "RG8": ("RG-8", 50, .66, 6.8, _D + "10.3 mm"), "RG9": ("RG-9", 51, .66, 7, _D + "two screens, 10.7 mm"),
    "RG12": ("RG-12", 75, .66, 7, _D + "with armour, 12 mm"), "RG55": ("RG-55", 53.5, .66, 15.7, _C + "two screens, 5.2 mm"),
    "RG63": ("RG-63", 125, .84, 6.6, _C + "little capacitance, 10.3 mm"),
    "RG71": ("RG-71", 93, .84, 8.9, _C + "little capacitance, two screens, 6.2 mm"),
    "RG115": ("RG-115", 50, .7, 7.5, "PTFE coaxial cable, two screens, 9.5 mm"),
    "RG141": ("RG-141", 50, .695, 12.5, "PTFE coaxial cable, 4.8 mm"), "RG165": ("RG-165", 50, .695, 7.5, "PTFE coaxial cable, 10.4 mm"),
    "RG177": ("RG-177", 50, .66, 3.1, "Very thick coaxial cable, 22.7 mm"),
    "RG180": ("RG-180", 95, .695, 18, "PTFE coaxial cable, 3.7 mm"), "RG187": ("RG-187", 75, .695, 33, "Thin PTFE coaxial cable, 2.7 mm"),
    "RG212": ("RG-212", 50, .66, 8.5, _C + "two screens, 8.4 mm"), "RG216": ("RG-216", 75, .66, 7, _D + "two screens, 10.8 mm"),
    "RG225": ("RG-225", 50, .695, 7.5, "PTFE coaxial cable, two screens, 10.9 mm"),
    "RG303": ("RG-303", 50, .695, 12.8, "PTFE coaxial cable, 4.3 mm"), "RG393": ("RG-393", 50, .695, 7.5, "PTFE coaxial cable, two screens, 9.9 mm"),
    "RG401": ("RG-401", 50, .695, 6.9, "Semi-rigid PTFE coaxial line, 6.4 mm (0.25 inch)"),
    "RD316": ("RD-316", 50, .695, 27, "Thin PTFE coaxial cable, two screens, 3 mm"),
    "COAX_0M81": ("Micro coax 0.81 mm", 50, .7, 90, "Very thin cable for small antenna plugs in devices"),
    "COAX_1M13": ("Micro coax 1.13 mm", 50, .7, 62, "Very thin cable for small antenna plugs (U.FL)"),
    "COAX_1M37": ("Micro coax 1.37 mm", 50, .7, 50, "Very thin cable for small antenna plugs (U.FL)"),
    "LMR400UF": ("LMR-400 UltraFlex", 50, .85, 4.9, _D + "flexible, 10.3 mm"), "LMR600UF": ("LMR-600 UltraFlex", 50, .87, 3.2, _D + "flexible, 15 mm"),
    "LMR1700": ("LMR-1700", 50, .89, 1, "Very thick coaxial cable, 42 mm"),
    "HYPERFLEX5": ("Hyperflex 5", 50, .8, 11.5, _C + "flexible, 5.4 mm"), "HYPERFLEX10": ("Hyperflex 10", 50, .85, 4.1, _D + "flexible, 10.3 mm"),
    "ULTRAFLEX7": ("Ultraflex 7", 50, .83, 7.3, _C + "flexible, 7.3 mm"), "ULTRAFLEX10": ("Ultraflex 10", 50, .83, 4, _D + "flexible, 10.3 mm"),
    "AIRBORNE5": ("Airborne 5", 50, .85, 11, _C + "light, 5 mm"), "AIRBORNE10": ("Airborne 10", 50, .85, 4, _D + "light, 10.3 mm"),
    "ECOFLEX5": ("Ecoflex 5", 50, .8, 10.5, _C + "flexible, 5 mm"),
    "H100": ("H100", 50, .84, 3.9, _D + "9.8 mm"), "H500": ("H500", 50, .81, 4.1, _D + "9.8 mm"), "H1000": ("H1000", 50, .83, 3.8, _D + "10.3 mm"),
    "BELDEN9913": ("Belden 9913", 50, .84, 4.3, _D + "10.3 mm"), "BELDEN1694A": ("Belden 1694A", 75, .82, 6.5, _C + "for digital video, 7 mm"),
    "BELDEN1855A": ("Belden 1855A", 75, .82, 10.8, _K + "for digital video, 4 mm"), "BELDEN8281": ("Belden 8281", 75, .66, 8.9, _C + "for video, 7.7 mm"),
    "LDF1": ('Corrugated 1/4"', 50, .86, 4.3, "Corrugated coaxial line for antennas, 9 mm"),
    "LDF6": ('Corrugated 1 1/4"', 50, .89, .85, "Corrugated coaxial line for antennas, 39 mm"),
    "LDF7": ('Corrugated 1 5/8"', 50, .88, .71, "Corrugated coaxial line for antennas, 50 mm"),
    "FSJ1": ('Flexible corrugated 1/4"', 50, .84, 5.9, "Flexible corrugated coaxial line, 7.4 mm"),
    "FSJ4": ('Flexible corrugated 1/2"', 50, .81, 3.5, "Flexible corrugated coaxial line, 13 mm"),
    "QR540": ("Cable TV line 0.540", 75, .88, 2, "Coaxial line with an aluminium tube for cable TV, 13.7 mm"),
    "CAT3": ("Cat 3 pair", 100, .6, 36, "One pair of an old telephone and network cable"),
    "CAT6A": ("Cat 6A pair", 100, .74, 19.1, "One pair of a network cable for 10 Gbit/s"),
    "CAT7A": ("Cat 7A pair", 100, .78, 18, "One screened pair of a network cable"),
    "SPE": ("Single pair Ethernet", 100, .66, 45, "The pair of automotive Ethernet, 0.13 mm²"),
    "USB3": ("USB 3 pair", 90, .7, 60, "One fast screened pair of a USB 3 cable"), "SATA": ("SATA pair", 100, .78, 50, "One screened pair of a SATA cable"),
    "HDMI": ("HDMI pair", 100, .72, 42, "One screened pair of an HDMI cable"),
    "RIBBON": ("Ribbon cable", 120, .7, 48, "Two neighbouring wires of a ribbon cable with a pitch of 1.27 mm"),
    "DMX": ("DMX and AES/EBU pair", 110, .76, 15, "One screened pair for stage lights and digital sound"),
    "TWINAX": ("Twinax 78 Ω", 78, .66, 13, "Two wires in one screen, for data and measurements, 6 mm"),
    "TWIN240": ("Twin lead 240 Ω", 240, .8, 3.5, "Flat antenna cable"), "OPEN600": ("Open line 600 Ω", 600, .97, .3, "Two wires with spacers, for antennas"),
}

GENERAL = """* Radio parts for SimpleSpice, written by tools/make_radio.py. Do not change this file by hand.
*
* Made from typical values, most of them from memory. The inductance of the packages is left out, so the
* transistors have up to 3 dB more gain above 1 GHz than real ones.
*
* An amplifier with its supply at the output. Its current settles around Id at Vd volts.
.subckt SSP_MMIC in out gnd params: Gain=20 Fc=3G P1=15 Vd=5 Id=60m
.param gm={10**(Gain/20)/25} Im={sqrt(0.1*10**(P1/10))/0.89125/0.7354/25}
Vb b gnd {0.2*Vd}
Rb in b 50
Eg p 0 in b 1
Rg p g 100
Cg g 0 {1/(628.3185*Fc)}
Rs out s 10k
Cs s gnd 100p
Bo out gnd I=tanh(max(V(out,gnd),0)/0.15)*{Id}*max(0,1+5*(V(s,gnd)/{Vd}-1))+{Im}*tanh({gm}*V(g)/{Im})
Ro out x 50
Cx x gnd 100n
Rx out gnd 1Meg
.ends
* A ring mixer: matched ports, and a low pass of the first order at the IF
.subckt SSP_DBM lo rf if params: Loss=6 dBm=7 F2=1G Fif=1G
R1 lo 0 50
R2 rf 0 50
Be e 0 V={2*1.570796*10**(-Loss/20)}*V(rf)*tanh(4*V(lo)/{sqrt(0.1*10**(dBm/10))})
Re e y 100
Ce y 0 {1/(628.3185*3*Fif)}
Ey z 0 y 0 1
R3 z if 50
.ends
* A band pass with three resonators and a loss that does not disturb the match
.subckt SSP_FILTER in out gnd params: F=10.7Meg BW=280k Loss=4 Z0=330
.param W={6.28318530717959*F} B={BW/F}
.param K={10**(Loss/20)}
.param Ra={Z0*(K-1)/(K+1)} Rb={2*Z0*K/(K*K-1)}
C1 in gnd {1/(B*W*Z0)}
L1 in gnd {B*Z0/W}
L2 in m {2*Z0/(B*W)}
C2 m n {B/(2*W*Z0)}
C3 n gnd {1/(B*W*Z0)}
L3 n gnd {B*Z0/W}
R1 n q {Ra}
R2 q gnd {Rb}
R3 q out {Ra}
.ends
* Two lines of a matched attenuator, K is the voltage gain at V(k): 50 ohm at both ends
.subckt SSP_ATTEN a b k
R1 a a1 50
V1 a1 a2 0
Ba a2 0 V=V(k)*(V(b)+50*I(V2))
R2 b b1 50
V2 b1 b2 0
Bb b2 0 V=V(k)*(V(a)+50*I(V1))
.ends
.subckt SSP_LOG inp inn vcc gnd out params: Slope=25m P0=-84 Rin=1.1k Iq=8m Bw=500Meg
R1 inp inn {Rin}
R2 inp gnd 1Meg
R3 inn gnd 1Meg
R4 x y 50
Ex x 0 inp inn 1
C4 y 0 {1/(314.159*Bw)}
Bs 0 s I=1m*V(y)*V(y)
Rs s 0 1k
Cs s 0 30p
Bd d 0 V=4.342944819*ln(max(V(s),1e-13)/0.05)
Bo o gnd V=min(max({Slope}*(V(d)-({P0})),0.02),max(V(vcc,gnd)-0.3,0))*(0.5+0.5*tanh(5*(V(vcc,gnd)-2)))
Ro o out 20
Bq vcc gnd I={Iq}*tanh(max(V(vcc,gnd),0))
.ends
"""

CIRCUITS = """* The Gilbert cell with an oscillator transistor, from the circuit in the datasheet
.subckt SA612 ina inb gnd outa oscb osce outb vcc
.model N1 NPN(Is=1e-16 Bf=100 Vaf=50 Rb=50 Re=1 Rc=10 Cje=0.1p Cjc=0.1p Tf=15p Xcjc=0.7)
Bvb vb gnd V=1.4*tanh(max(V(vcc,gnd),0)/1)
Bvo vo gnd V=max(V(vcc,gnd)-1.3,0)
R1 vb ina 1.5k
R2 vb inb 1.5k
R3 vcc outa 1.5k
R4 vcc outb 1.5k
Q1 x ina e N1
Q2 y inb e N1
I1 e gnd 0.75m
Q3 outa o x N1
Q4 outb r x N1
Q5 outa r y N1
Q6 outb o y N1
Q7 vcc oscb osce N1
R5 vo oscb 18k
R6 osce gnd 25k
* the oscillator signal through a buffer
Eo o r oc 0 1
Vr r gnd 2.8
C1 osce oc 20p
R7 oc 0 10k
Iq vcc gnd 1m
.ends
.subckt MC1496 sigp gadj1 gadj2 sign bias outp carp carn outn vee
.model N1 NPN(Is=3e-16 Bf=100 Vaf=60 Rb=80 Re=1 Rc=15 Cje=0.5p Cjc=0.5p Tf=150p)
Q1 x sigp gadj1 N1
Q2 y sign gadj2 N1
Q3 outp carp x N1
Q4 outn carn x N1
Q5 outp carn y N1
Q6 outn carp y N1
Q7 gadj1 bias e1 N1
Q8 gadj2 bias e2 N1
Q9 bias bias e3 N1
R1 e1 vee 500
R2 e2 vee 500
R3 e3 vee 500
.ends
.subckt CA3046 c1 b1 e1 b2 c2 b3 c3 e3 b4 c4 e4 b5 c5 e5
.model N1 NPN(Is=3e-16 Bf=100 Vaf=60 Ikf=30m Ise=1e-15 Rb=80 Re=1.5 Rc=20 Cje=0.6p Cjc=0.58p Tf=240p Xtb=1.5)
Q1 c1 b1 e1 N1
Q2 c2 b2 e1 N1
Q3 c3 b3 e3 N1
Q4 c4 b4 e4 N1
Q5 c5 b5 e5 N1
.ends
.subckt AD603 gpos gneg in comm vneg out vpos
R1 in comm 100
Bk k 0 V=10**(({40}*min(max(V(gpos,gneg),-0.5),0.5)+10)/20)
Bo p 0 V=V(k)*V(in,comm)
Rp p g 1k
Cp g 0 1.768p
Bl o 0 V=min(max(V(g),V(vneg)+1.5),V(vpos)-1.5)
Ro o out 2
R2 gpos gneg 50Meg
R3 gpos comm 100Meg
Iq vpos vneg 12.5m
.ends
.subckt AD8367 in gain comm out vps
R1 in m 200
Vm m comm 2.5
Bk k 0 V=10**((50*min(max(V(gain,comm),0.05),0.95)-5)/20)
Bp p 0 V=V(k)*V(in,m)
Rp p g 1k
Cp g 0 0.318p
Bo o comm V=V(vps,comm)/2+{1.7}*tanh(V(g)/1.7)
Ro o out 50
R2 gain comm 100k
Iq vps comm 26m
.ends
.subckt VCA810 inp inn vc gnd vneg out vpos
Rin inp inn 1Meg
R1 inp gnd 1Meg
R2 inn gnd 1Meg
Cin inp inn 1p
R3 vc gnd 100k
Bk k 0 V=10**(-2*(min(max(V(vc,gnd),-2),0)+1))
Bo p 0 V=V(k)*V(inp,inn)
Rp p g 1k
Cp g 0 4.547p
Bl o 0 V=min(max(V(g),V(vneg)+1.6),V(vpos)-1.6)
Ro o out 1
Iq vpos vneg 20m
.ends
.subckt AD8361 in comm out vps
R1 in comm 225
Bs 0 s I=1m*V(in,comm)*V(in,comm)
Rs s 0 1k
Cs s 0 50p
Bo o comm V=min(7.5*sqrt(max(V(s),0)+1e-12),max(V(vps,comm)-0.2,0))
Ro o out 50
Iq vps comm 1.1m
.ends
* 0.5 to 31.5 dB, each input with a high level adds its part
.subckt PE4302 rf1 rf2 c16 c8 c4 c2 c1 c05 vdd gnd
Ba k 0 V=10**(-(1.5+16*V(x1)+8*V(x2)+4*V(x3)+2*V(x4)+V(x5)+0.5*V(x6))/20)
X1 rf1 rf2 k SSP_ATTEN
""" + "".join(f"B{i} x{i} 0 V=0.5+0.5*tanh((V({p},gnd)-1.3)*10)\nR{i} {p} gnd 1Meg\n"
              for i, p in enumerate("c16 c8 c4 c2 c1 c05".split(), 1)) + """Iq vdd gnd 50u
.ends
* as before, but a low level adds
.subckt HMC472 rf1 rf2 v1 v2 v3 v4 v5 v6 vdd gnd
Ba k 0 V=10**(-(1.5+16*V(x1)+8*V(x2)+4*V(x3)+2*V(x4)+V(x5)+0.5*V(x6))/20)
X1 rf1 rf2 k SSP_ATTEN
""" + "".join(f"B{i} x{i} 0 V=0.5-0.5*tanh((V(v{i},gnd)-1.8)*10)\nR{i} v{i} gnd 1Meg\n" for i in range(1, 7)) + \
    """Iq vdd gnd 2.5m
.ends
.subckt SSP_SPDT com a b s params: Ron=4 Coff=0.05p Term=0
Ba com a I=V(com,a)*((1-V(s))/{Ron}+1n)
Bb com b I=V(com,b)*(V(s)/{Ron}+1n)
C1 com a {Coff}
C2 com b {Coff}
* an open port of some types has 50 ohm
Bta a 0 I={Term}*V(a)*V(s)/50
Btb b 0 I={Term}*V(b)*(1-V(s))/50
.ends
.subckt AS179 com a b va vb
Bsa com a I=V(com,a)*((0.5+0.5*tanh((V(va,vb)-1)*4))/3+1n)
Bsb com b I=V(com,b)*((0.5+0.5*tanh((V(vb,va)-1)*4))/3+1n)
C1 com a 0.09p
C2 com b 0.09p
R1 va 0 1Meg
R2 vb 0 1Meg
.ends
* Dividers: the input counts when it crosses its middle, from about 50 mV
.subckt SSP_HALVE clk q nq
A1 nq 0 clk 0 0 nq q 0 DFLOP Td=20p
.ends
.subckt SSP_FRONT in gnd vcc c params: Iq=14m
Bb b gnd V=V(vcc,gnd)/2
R1 in b 1k
A1 in b 0 0 0 0 c 0 SCHMITT Vt=0 Vh=20m Td=100p Trise=50p
Bq vcc gnd I={Iq}*tanh(max(V(vcc,gnd),0))
.ends
.subckt SSP_ECLOUT q vcc gnd out
Bo o gnd V=max(V(vcc,gnd)-2.2,0)+1.6*V(q)
Ro o out 100
.ends
.subckt MB506 in sw1 sw2 vcc gnd out
X0 in gnd vcc c SSP_FRONT Iq=18m
X1 c q1 n1 SSP_HALVE
X2 n1 q2 n2 SSP_HALVE
X3 n2 q3 n3 SSP_HALVE
X4 n3 q4 n4 SSP_HALVE
X5 n4 q5 n5 SSP_HALVE
X6 n5 q6 n6 SSP_HALVE
X7 n6 q7 n7 SSP_HALVE
X8 n7 q8 n8 SSP_HALVE
R1 sw1 gnd 100k
R2 sw2 gnd 100k
Bn n 0 V=(V(sw1,gnd)>1.5?1:0)+(V(sw2,gnd)>1.5?1:0)
Bo q 0 V=(V(n)>1.5)?V(q6):((V(n)>0.5)?V(q7):V(q8))
X9 q vcc gnd out SSP_ECLOUT
.ends
.subckt MC12080 in sw1 sw2 sw3 vcc gnd out
X0 in gnd vcc c SSP_FRONT Iq=3.7m
* by five
A1 nb nc 0 0 0 0 d1 0 AND
A2 d1 0 c 0 0 na a 0 DFLOP Td=20p
A3 a 0 c 0 0 nb b 0 DFLOP Td=20p
A4 b 0 c 0 0 nc cc 0 DFLOP Td=20p
X1 cc q1 n1 SSP_HALVE
X2 n1 q2 n2 SSP_HALVE
X3 n2 q3 n3 SSP_HALVE
X4 n3 q4 n4 SSP_HALVE
R1 sw1 gnd 100k
R2 sw2 gnd 100k
R3 sw3 gnd 100k
Bn n 0 V=(V(sw1,gnd)>1.5?1:0)+(V(sw2,gnd)>1.5?1:0)+(V(sw3,gnd)>1.5?1:0)
Bo q 0 V=(V(n)>2.5)?V(q1):((V(n)>1.5)?V(q2):((V(n)>0.5)?V(q3):V(q4)))
X5 q vcc gnd out SSP_ECLOUT
.ends
* Antennas and coils
.subckt DIPOLE a b params: F=145Meg R=73 Q=10
X1 a b ANTENNA F={F} R={R} Q={Q}
.ends
.subckt FOLDED a b params: F=145Meg R=292 Q=7
X1 a b ANTENNA F={F} R={R} Q={Q}
.ends
.subckt GROUNDPLANE a b params: F=145Meg R=36.5 Q=10
X1 a b ANTENNA F={F} R={R} Q={Q}
.ends
* A short wire: its voltage is height times field behind a small capacitance
.subckt WHIP a gnd params: E=1m F=10Meg H=0.5 C=10p
V1 x gnd SIN(0 {E*H*1.41421356} {F}) AC {E*H*1.41421356}
C1 x a {C}
R1 a gnd 1G
.ends
.subckt FERRITEROD a b c d params: L=330u Q=150 N=0.05 F=1Meg E=1m He=10m
L1 a x {L}
V1 x y SIN(0 {E*He*1.41421356} {F}) AC {E*He*1.41421356}
R1 y b {6.28318530717959*F*L/Q}
L2 c d {L*N*N}
K1 L1 L2 0.9
R2 d 0 1G
.ends
.subckt COILLINK a b c d params: L1=1.2u L2=2.5u K=0.1 Q1=50 Q2=40 F=13.56Meg
La a x {L1}
Ra x b {6.28318530717959*F*L1/Q1}
Lb c y {L2}
Rb y d {6.28318530717959*F*L2/Q2}
Kab La Lb {K}
R1 d 0 1G
.ends
.subckt IFT p1 tap p2 s1 s2 params: F=455k C=180p Q=70 Tap=0.3 N=0.05
.param Lt={1/((6.28318530717959*F)**2*C)}
L1 p1 tap {Lt*(1-Tap)**2}
L2 tap p2 {Lt*Tap**2}
L3 s1 s2 {Lt*N**2}
K12 L1 L2 0.9999
K13 L1 L3 0.98
K23 L2 L3 0.98
C1 p1 p2 {C}
R1 p1 p2 {Q/(6.28318530717959*F*C)}
R2 s2 0 1G
.ends
* Lines from their dimensions. Copper, its loss rises with the root of the frequency
.subckt STRIPLINE a ar b br params: W=0.3m B=0.8m Er=4.4 TanD=0.02 Len=0.1
.param Xs={1/cosh(1.570796327*W/B)} Xc={tanh(1.570796327*W/B)}
.param Kr={Xs>0.70710678?log(2*(1+sqrt(Xs))/(1-sqrt(Xs)))/3.14159265359:3.14159265359/log(2*(1+sqrt(Xc))/(1-sqrt(Xc)))}
.param Zs={29.9792458*3.14159265359/sqrt(Er)*Kr}
X1 a ar b br TLINE Z0={Zs} VF={1/sqrt(Er)} Loss={8.685890*2.609e-3/(Zs*W)*0.7} Floss=100Meg TanD={TanD} Len={Len}
.ends
.subckt COPLANAR a ar b br params: W=1m S=0.2m Er=4.4 TanD=0.02 Len=0.1
.param Xk={W/(W+2*S)} Xc={sqrt(1-(W/(W+2*S))**2)}
.param Kr={Xk>0.70710678?log(2*(1+sqrt(Xk))/(1-sqrt(Xk)))/3.14159265359:3.14159265359/log(2*(1+sqrt(Xc))/(1-sqrt(Xc)))}
.param Zs={94.1825784/sqrt((Er+1)/2)/Kr}
X1 a ar b br TLINE Z0={Zs} VF={1/sqrt((Er+1)/2)} Loss={8.685890*2.609e-3/(Zs*W)} Floss=100Meg TanD={TanD*Er/(Er+1)} Len={Len}
.ends
.subckt COAXLINE a ar b br params: Di=0.9m Do=2.95m Er=2.25 TanD=0.0003 Len=1
.param Zs={59.9584916/sqrt(Er)*log(Do/Di)}
X1 a ar b br TLINE Z0={Zs} VF={1/sqrt(Er)} Loss={8.685890*2.609e-3/(6.28318530718*Zs)*(1/Di+1/Do)} Floss=100Meg TanD={TanD} Len={Len}
.ends
.subckt TWOWIRE a ar b br params: D=1m S=20m Er=1 TanD=0 Len=1
.param Zs={119.9169832/sqrt(Er)*log(S/D+sqrt((S/D)**2-1))}
X1 a ar b br TLINE Z0={Zs} VF={1/sqrt(Er)} Loss={8.685890*2.609e-3*2/(3.14159265359*Zs*D)} Floss=100Meg TanD={TanD} Len={Len}
.ends
"""


def g(value):
    return f"{value:.4g}"


def bjt(name, kind, row):
    _, ic, hfe, ft, ma, ccb, ceb, *_ = row
    amps, itf = ma * 1e-3, 2 * ic
    cjc = ccb * (1 + 8 / .6) ** .3 * 1e-12                      # the table is for about 8 V
    cje, re = ceb * 1e-12 * 1.18, min(1, .025 / ic)
    late = (1 / (2 * math.pi * ft * 1e9) - .0258 / amps * (cje * 1.72 + ccb * 1e-12) - re * ccb * 1e-12
            - min(4, .15 / ic) * ccb * 1e-12)
    tf = late / (1 + 2 * (amps / (amps + itf)) ** 2 * (1 + 2 * itf / (amps + itf)) * math.exp(-8 / 4.33))
    assert tf > 0, name
    rb = max(3, .7 / ic) if ft > 2 else max(5, 1 / ic)
    return (f".model {name} {kind}(Is=1e-16 Bf={g(hfe * 1.06)} Vaf=40 Ikf={g(4 * ic)} Ise=1e-15 Ne=2 Br=5 Rb={g(min(rb, 40))} "
            f"Re={g(re)} Rc={g(min(4, .15 / ic))} Cje={g(cje)} Vje=0.75 Mje=0.33 Cjc={g(cjc)} Vjc=0.6 Mjc=0.3 "
            f"Xcjc=0.7 Tf={g(tf)} Xtf=2 Vtf=3 Itf={g(itf)} Tr=1n Xtb=1.5)")


def dual(name, row):
    volts, _, ms, cin, off, _ = row
    inner = ms * 1e-3 * 1.05 / (1 - ms * 1e-3 * 1.05 * 2)
    kp = inner ** 2 / .02
    caps = f"Cgs={g(cin * .8)}p Cgdmax=0.05p Cgdmin=0.02p Cjo=0.5p"
    return (f".subckt {name} d g2 g1 s\nM1 x g1 s MF1\nM2 d g2 x MF2\n"
            f".model MF1 VDMOS(nchan Vto={off} Kp={g(kp)} Rs=2 Rd=2 Ksubthres=40m Rg=5 {caps} Is=1e-14)\n"
            f".model MF2 VDMOS(nchan Vto={off} Kp={g(kp)} Rs=1 Rd=5 Ksubthres=40m Rg=5 Cgs={g(cin * .5)}p Cgdmax=0.1p "
            f"Cgdmin=0.05p Cjo=4p Is=1e-14 Bv={volts + 4} Ibv=10u)\n.ends")


def power(name, row):
    volts, _, gm, at, vto, ciss, coss, crss, vds, _ = row
    rs = .02 / gm
    kp = (gm / (1 - gm * rs)) ** 2 / (2 * at)
    return (f".model {name} VDMOS(nchan Vto={vto} Kp={g(kp)} Rs={g(rs)} Rd={g(1.2 / gm)} Ksubthres=60m Rg={g(.6 / gm)} "
            f"Cgs={g(ciss - crss)}p Cgdmax={g(crss * 4)}p Cgdmin={g(crss * .95)}p Cjo={g((coss - crss) * (1 + vds / .8) ** .5)}p "
            f"Is=1e-12 Bv={volts} Ibv=1m)")


def hemt(name, row):
    volts, _, gm, at, vto, cgs, cgd, cds, _ = row
    return (f".model {name} VDMOS(nchan Vto={vto} Kp={g(gm ** 2 / (2 * at))} Rs=1m Rd={g(.25 / gm)} Ksubthres=30m "
            f"Rg={g(.6 / gm)} Cgs={cgs}p Cgdmax={g(cgd * 1.2)}p Cgdmin={cgd}p Cjo={cds}p M=0.01 Is=1e-18 N=2 Bv={volts} Ibv=1m)")


def junction(row):
    """Capacitance at 0 V, voltage and exponent of a curve through both points."""
    c1, v1, c2, v2, *_ = row
    vj = .75
    m = math.log(c1 / c2) / math.log((vj + v2) / (vj + v1))
    while m > 2.2:                                              # the steep ones
        vj += .25
        m = math.log(c1 / c2) / math.log((vj + v2) / (vj + v1))
    return c1 * (1 + v1 / vj) ** m, vj, m


def varactor(name, row):
    (cj, vj, m), rs, volts = junction(row), row[4], row[5]
    if m < .88:
        return f".model {name} D(Is=1e-14 N=1.1 Rs={rs} Cjo={cj:.5g}p Vj={vj} M={m:.5g} Bv={volts + 2} Ibv=10u)"
    # ngspice does not take a larger exponent in a diode
    return f".subckt {name} a k\nX1 a k SSP_VARACTOR Cj={cj:.5g}p Vj={vj} M={m:.5g} Cp=0.001p Rs={rs} Bv={volts + 2}\n.ends"


def text():
    out = [GENERAL + CIRCUITS + "*"]
    out += [bjt(n, "NPN", r) for n, r in NPN.items()] + [bjt(n, "PNP", r) for n, r in PNP.items()]
    out += [dual(n, r) for n, r in DUAL.items()] + [power(n, r) for n, r in POWER.items()]
    out += [hemt(n, r) for n, r in HEMT.items()] + [varactor(n, r) for n, r in VARACTORS.items()]
    out += [".model 2SK192A NJF(Beta=1.75m Vto=-2 Lambda=8m Rd=5 Rs=5 Cgs=3.5p Cgd=1.5p Pb=0.8 Is=1e-14)",
            ".model U310 NJF(Beta=2.33m Vto=-4 Lambda=8m Rd=5 Rs=5 Cgs=7p Cgd=3.5p Pb=0.8 Is=1e-14)"]

    def sub(name, pins, body, params=""):
        out.append(f".subckt {name} {pins}{' params: ' + params if params else ''}\n{body}\n.ends")
    for n, (gain, fc, p1, vd, amps, _) in MMIC.items():
        if n == "MMIC":
            sub(n, "in out gnd", "X1 in out gnd SSP_MMIC Gain={Gain} Fc={Fc} P1={P1} Vd={Vd} Id={Id}",
                "Gain=20 Fc=3G P1=15 Vd=5 Id=60m")
        else:
            sub(n, "in out gnd", f"X1 in out gnd SSP_MMIC Gain={gain} Fc={fc}G P1={p1} Vd={vd} Id={amps}")
    for n, (loss, dbm, _, _, mid, _) in MIXERS.items():
        if n == "DBM":
            sub(n, "lo rf if", "X1 lo rf if SSP_DBM Loss={Loss} dBm={dBm} Fif={Fif}", "Loss=6 dBm=7 Fif=1G")
        else:
            sub(n, "lo rf if", f"X1 lo rf if SSP_DBM Loss={loss} dBm={dbm} Fif={mid}Meg")
    for n, (ratio, low, high, _) in TRAFOS.items():
        sub(n, "p1 p2 s1 ct s2", f"X1 p1 p2 s1 ct s2 RFTRAFO Ratio={ratio} Z0=50 Flow={low}Meg Fhigh={high}Meg")
    for n, (f, bw, loss, ohms, _) in FILTERS.items():
        if n == "RFFILTER":
            sub(n, "in out gnd", "X1 in out gnd SSP_FILTER F={F} BW={BW} Loss={Loss} Z0={Z0}",
                "F=433.92Meg BW=2Meg Loss=2 Z0=50")
        else:
            sub(n, "in out gnd", f"X1 in out gnd SSP_FILTER F={f:g} BW={bw:g} Loss={loss} Z0={ohms}".replace(
                f"{f:g}", f"{f:.9g}", 1))
    for n, (r10, low, pf, ns, volts, _) in PINS.items():
        sub(n, "a k", f"X1 a k SSP_PIN R10={r10} Rmin={low} Tau={ns}n C={pf}p Bv={volts}")
    for n, (isat, e, rs, pf, m, volts, _) in DETECTORS.items():
        out.append(f".model {n} D(Is={isat} N={e} Rs={rs} Cjo={pf}p Vj=0.5 M={m} Eg=0.69 Xti=2 Bv={volts} Ibv=100u)")
    for n, (isat, e, rs, pf, m, volts, _) in GERMANIUM.items():
        out.append(f".model {n} D(Is={isat} N={e} Rs={rs} Cjo={pf}p Vj=0.3 M={m} Eg=0.67 Xti=3 Bv={volts} Ibv=100u)")
    for n, (slope, p0, ohms, bw, amps, _, _) in LOGS.items():
        sub(n, "inp inn vcc gnd out", f"X1 inp inn vcc gnd out SSP_LOG Slope={slope} P0={p0} Rin={ohms} Iq={amps} Bw={bw}G")
    for n, (loss, apart, _, amps, term, _) in SWITCHES.items():
        ron, xc = 100 * (10 ** (loss / 20) - 1), 50 * 10 ** (apart / 20) / (2 if term else 1)
        sub(n, "com a b ctl vdd gnd", "Bs s 0 V=0.5+0.5*tanh((V(ctl,gnd)-0.5*V(vdd,gnd))*10)\nR1 ctl gnd 1Meg\n"
            f"Iq vdd gnd {amps}\nX1 com a b s SSP_SPDT Ron={g(ron)} Coff={g(1e12 / (6.2832e9 * xc))}p Term={term}")
    for n, (_, ohms, vf, loss, _) in CABLES.items():
        sub(n, "a ar b br", f"X1 a ar b br TLINE Z0={ohms} VF={vf} Loss={g(loss / 100)} Floss=100Meg Len={{Len}}", "Len=1")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    LIB.write_text(text(), encoding="utf-8", newline="\n")
