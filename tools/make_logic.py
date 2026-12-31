"""Writes the models of the logic parts in src/simplespice/library: 74hc.lib, cd4000.lib and
74fast.lib.

74HC and 74HCT: typical delays at 25 °C, VCC = 4.5 V and 50 pF from TI's datasheets. Where TI
gives a typical value only at 5 V and 15 pF, 3 ns are added. Estimated: the 74HCT112, 74HCT595,
74HC238, 74HCT238, 74HCT573, 74HCT574 and the 4066, whose datasheets give only the largest values.
CD4000: typical delays at 25 °C, VCC = 5 V and 50 pF. From memory, not checked against a datasheet:
4021, 4024, 4042, 4067, 4068, 4098, 4503, 4510, 4514, 4515, 4516, 4532, 4543 and 4555.
74AHC, 74AHCT, 74AC and 74ACT: typical delays at 25 °C, 5 V and 50 pF from TI's datasheets. Where
those give only the largest value, 0.62 of it. 74LVC: at 3.3 V, 0.6 of the largest value.
74LV-A: typical delays at 5 V and 50 pF from TI's datasheets. Estimated: the 74HCT4020, 74HC594,
74HC158, 74HCT158, 74HCT4543, 74AHC158, 74LVC06 and 74LVC07, and the small 74LVC1G, 2G and 3G types.
74LS: typical delays at 5 V, many of them from memory, because the datasheets are scanned pictures.
Run it again after a change: python tools/make_logic.py
"""

import re
from dataclasses import dataclass
from pathlib import Path

FOLDER = Path(__file__).parents[1] / "src/simplespice/library"
HEADER = """\
* 74HC and 74HCT logic parts for SimpleSpice. Written by tools/make_logic.py, do not edit.
*
* VCC is a parameter, the parts have no supply pins. Inputs: 74HC switches at VCC/2, 74HCT at
* 1.4 V. The delay and the output resistance grow as VCC falls. Every input is 3.5 pF and
* 100 megaohms, so an open input reads as low. Not modelled: supply current, input protection
* diodes, setup and hold times, spread between parts and temperature.
"""
# {part: (74HC, 74HCT)} in ns
DELAYS = {
    "00": (9, 11), "02": (9, 11), "04": (9, 14), "08": (10, 15), "10": (10, 12), "11": (10, 14),
    "14": (12, 19), "27": (10, 12), "32": (10, 15), "86": (12, 16), "132": (18, 16),
    # data, enable
    "125": ((14, 16), (11, 18)), "126": ((14, 16), (12, 13)), "244": ((13, 15), (15, 17)),
    # clock, preset or clear
    "74": ((20, 20), (20, 20)), "112": ((16, 16), (17, 17)), "164": ((23, 28), (18, 19)),
    # clock, load, H to QH
    "165": ((15, 20, 15), (20, 20, 17)),
    # shift clock, register clock, enable
    "595": ((17, 17, 15), (22, 22, 20)),
    # select, data, enable
    "151": ((30, 23, 15), (20, 19, 15)), "153": ((21, 17, 11), (17, 17, 14)),
    "157": ((18, 13, 16), (15, 15, 16)), "139": ((14, 14, 11), (17, 17, 17)),
    "138": ((18, 18, 18), (23, 23, 22)), "238": ((18, 18, 18), (21, 21, 21)),
    "4051": ((22,), (23,)),
    # clock to Q, clock to RCO, ENT to RCO
    "161": ((25, 24, 17), (19, 21, 16)), "163": ((25, 24, 17), (19, 21, 16)),
    # clock to the first output, from each output to the next
    "393": ((15, 6), (16, 6)), "4040": ((16, 5), (20, 5)), "4017": ((22,),),
    # number to outputs; numbers to outputs, cascade inputs to outputs
    "42": ((15,), (17,)), "85": ((19, 14), (21, 17)), "4511": ((28,), (28,)),
    # data, enable
    "245": ((15, 23), (14, 25)), "541": ((12, 17), (13, 21)),
    # clock or latch enable to Q, data to Q (latches), enable
    "273": ((17,), (17,)), "374": ((17, 17, 16), (25, 25, 23)), "574": ((28, 28, 26), (25, 25, 26)),
    "373": ((18, 15, 17), (25, 22, 23)), "573": ((27, 24, 21), (25, 22, 23)),
    # select, control
    "4052": ((30,), (32,)), "4053": ((21,), (31,)), "4066": ((11,), (12,)),
    # clock to the first output, from each output to the next
    "4060": ((28, 6), (28, 6)),
    # sum, carry
    "283": ((21, 19), (25, 22)),
    "20": (14, 15), "21": (14, 15), "4002": (11,), "4075": (11, 12), "7266": (12,),
    "73": ((16,), (19,)), "109": ((17,), (20,)), "174": ((17,), (20,)), "175": ((16,), (16,)),
    # trigger to the output
    "123": ((28,), (28,)), "4538": ((24,), (26,)),
    # inputs to the number, to GS, to EO
    "148": ((25, 25, 20),), "154": ((17, 17), (17, 17)), "4514": ((26,),),
    # clock to Q, to MAX/MIN, to RCO
    "190": ((20, 28, 18),), "191": ((31, 39, 23),), "193": ((40, 24), (20, 14)), "194": ((17,), (18,)),
    # data, enable
    "240": ((10, 15), (12, 15)), "367": ((12, 26), (12, 17)),
    # select, data, enable
    "251": ((21, 17, 10), (21, 15, 15)), "257": ((10, 10, 15), (19, 16, 15)),
    "280": ((20,), (22,)), "688": ((30,), (17,)), "4024": ((14, 6), (20, 6)),
    # open drain
    "03": (12, 13), "05": (11,),
    "4049": (9,), "4050": (9,), "107": ((17,), (21,)), "377": ((17,), (19,)),
    "147": ((16,), (17,)), "166": ((16,), (17,)), "4015": ((17,),), "4020": ((14, 6), (20, 6)),
    "4067": ((32,), (32,)), "4515": ((26,),), "4520": ((23,), (25,)), "4543": ((31,), (34,)),
    "221": ((21,), (21,)), "423": ((28,), (30,)),
    # select, data, enable
    "158": ((18, 13, 16), (15, 15, 16)), "253": ((17, 15, 12), (19, 15, 15)),
    "258": ((10, 10, 15), (17, 14, 15)), "237": ((16, 16, 16), (19, 19, 19)),
    "259": ((18,), (20,)),
    # data, enable
    "368": ((12, 15), (14, 17)), "540": ((12, 16), (12, 17)), "640": ((10, 15), (12, 15)),
    # clock or latch enable, data, enable
    "533": ((17, 16, 15), (19, 17, 17)), "563": ((17, 16, 15), (19, 17, 17)),
    "534": ((16, 16, 15), (17, 17, 17)), "564": ((16, 16, 15), (17, 17, 17)),
    # clock, enable
    "173": ((20, 15), (20, 17)),
    # clock A to QA, clock B to the others
    "390": ((17, 18), (20, 21)),
    # clock to the first output, from each output to the next
    "93": ((13, 7), (17, 8)),
    # shift clock, load, register clock
    "597": ((17, 20, 23), (19, 23, 26)),
    # clock to the parallel outputs, to the serial output, enable
    "4094": ((19, 15, 15), (21, 18, 15)),
    # shift clock, register clock
    "594": ((17, 17),),
}
FAST_HEADER = """\
* 74AHC, 74AHCT, 74AC, 74ACT, 74LV, 74LVC and 74LS logic parts for SimpleSpice. Written by
* tools/make_logic.py, do not edit.
*
* VCC is a parameter, the parts have no supply pins. Inputs: 74AHC, 74AC, 74LV and 74LVC switch at
* VCC/2, 74AHCT, 74ACT and 74LS at 1.3 to 1.5 V. The delay and the output resistance grow as VCC falls.
* 74LS: the output is high at VCC - 1.6 V, and an input that is low gives 0.24 mA, so an open input
* reads as high. The other inputs have 100 megaohms, open they read as low. Not modelled: supply
* current, input protection diodes, setup and hold times, spread between parts and temperature.
"""
# in ns, in the same order as above
AHC_DELAYS = {
    "00": 5.2, "02": 5.1, "04": 5.3, "08": 5.8, "14": 6, "32": 5.3, "86": 6.3, "132": 5.3,
    "125": (5.3, 5.1), "126": (5.3, 5.1), "240": (5.1, 6), "244": (5.5, 6.1), "245": (5.5, 7.3),
    "541": (5, 5.6), "367": (4.4, 4.8), "74": (6.1, 6.3), "123": (7.5,), "138": (7, 7.3, 7.4),
    "139": (6.5, 6.5, 5.9), "157": (7.3, 5.6, 7.5), "174": (5.5,), "273": (7.3,),
    "373": (6.4, 6.5, 6.5), "374": (7.1, 7.1, 6.4), "573": (6.7, 6.3, 6.6), "574": (7.3, 7.3, 7.1),
    "595": (6, 5.9, 6),
    "05": 4.2, "158": (6.8, 5.6, 7.1), "164": (6.4, 4.2), "165": (6.1, 7, 7), "257": (6.2, 4.9, 6),
    "540": (5.2, 6.2), "594": (5.8, 5.4),
}
AHCT_DELAYS = {
    "00": 5.5, "02": 4, "04": 5.5, "08": 5.5, "14": 5.5, "32": 5.5, "86": 5.5, "132": 6,
    "125": (5.3, 5.1), "126": (5.3, 5.1), "240": (5.9, 8.2), "244": (5.9, 8.2), "245": (5.3, 9.7),
    "541": (6.2, 7.5), "367": (3.4, 4.1), "74": (6.3, 8.1), "123": (8,), "138": (8.1, 7.1, 7.5),
    "139": (6.5, 6.5, 5.9), "157": (6.8, 5.6, 7.1), "174": (6.3,), "273": (6.7,),
    "373": (8.5, 5.9, 7), "374": (6.4, 6.4, 7.3), "573": (6.6, 6.1, 6.5), "574": (7, 7, 6),
    "595": (6, 5.8, 6.3),
    "158": (6.8, 5.6, 7.1), "164": (4.9, 5), "165": (5.4, 6.3, 6.4), "257": (6.4, 4.9, 6),
    "540": (6, 7.5), "594": (5.8, 5.4),
}
AC_DELAYS = {
    "00": 5.2, "02": 6.5, "04": 4, "08": 5.5, "10": 4.2, "11": 4, "14": 5, "20": 7.5, "32": 5.3,
    "86": 4.5, "74": (6, 7), "109": (8,), "112": (8, 8), "138": (8.7, 8.7, 8.7),
    "139": (6.5, 6.5, 6.5), "151": (11.2, 8.4, 7.6), "153": (12.4, 8.2, 7.3), "157": (9, 5.3, 8.4),
    "161": (10.2, 10.4, 6.4), "163": (10.2, 10.4, 6.4), "174": (8.4,), "175": (7.6,),
    "238": (9.3, 10.3, 7.4), "240": (4.5, 5.3), "244": (5, 5.3), "245": (3.5, 5.3),
    "257": (8.7, 6, 8.7), "273": (7.6,), "280": (11.5,), "283": (10, 10.2), "373": (7.5, 7, 6.5),
    "374": (7.5, 7.5, 6.8), "541": (4.6, 6.5), "573": (6, 6.2, 5.3), "574": (5.8, 5.8, 5),
    "05": 3.7, "125": (6.5, 7.5), "126": (6.5, 7.3), "158": (8, 5, 7.4), "164": (8.4, 8.9),
    "251": (10.2, 7.6, 7.6), "253": (11.3, 7.5, 6.5), "540": (4, 5.5), "563": (4.7, 5.5, 5.3),
    "564": (5, 5, 5.2),
}
ACT_DELAYS = AC_DELAYS | {
    "00": 4.8, "02": 6.9, "04": 5.8, "08": 6.5, "10": 6.5, "11": 6, "14": 6.7, "20": 8.4, "32": 6.5,
    "86": 7.7, "74": (6.8, 5.8), "138": (7.4, 6.8, 6.5), "139": (7.1, 7.1, 7.4),
    "151": (12.5, 9.6, 7.5), "153": (13.6, 11.2, 7.8), "157": (9, 5.9, 8.4),
    "161": (10.2, 10.4, 6.7), "163": (10.2, 10.4, 6.7), "174": (8.7,), "175": (7.1,),
    "238": (9.7, 8.4, 8.8), "240": (5.8, 7), "244": (6, 6.5), "245": (4, 5.3),
    "373": (8.3, 8.3, 7.8), "374": (8.3, 8.3, 8), "541": (4.6, 7), "573": (5.8, 6, 5.5),
    "574": (6.5, 6.5, 6),
    "05": 5.3, "125": (6.7, 7.8), "126": (6.7, 7.8), "158": (8.4, 5.7, 7.7), "253": (12.4, 10.2, 7.1),
    "258": (8.7, 6, 8.7), "540": (4.2, 6.5), "563": (6.3, 6.5, 5.5), "564": (6.3, 6.3, 5.5),
}
del ACT_DELAYS["251"]
LVC_DELAYS = {
    "00": 2.6, "02": 2.7, "04": 2.7, "08": 2.5, "10": 2.9, "11": 2.8, "14": 3.8, "27": 2.8, "32": 2.4,
    "86": 2.8, "132": 3.2, "125": (2.9, 3.2), "126": (2.9, 3.2), "240": (3.7, 4.4), "244": (3.4, 4.2),
    "245": (3.6, 4.8), "541": (3, 4.1), "74": (3.1, 3.2), "112": (3.5, 3.3), "138": (3.6, 3.5, 3.5),
    "139": (3.6, 3.6, 3.3), "157": (3.5, 3, 3.2), "161": (4, 4.3, 3.5), "163": (4, 4.3, 3.5),
    "257": (3.7, 2.9, 3.4), "273": (3.7,), "373": (4.1, 3.9, 4.4), "374": (4.1, 4.1, 4.4),
    "573": (4.1, 3.9, 4.4), "574": (4.1, 4.1, 4.4), "595": (4, 4, 4.2),
    "06": 2.2, "07": 1.8, "258": (3.7, 2.9, 3.4), "540": (3.2, 4),
}
LS_DELAYS = {
    "00": 9.5, "02": 10, "04": 9.5, "08": 9, "10": 9.5, "11": 9, "14": 15, "20": 9.5, "21": 9, "27": 10,
    "32": 14, "86": 12, "132": 15, "125": (8, 14), "126": (8, 16), "240": (10.5, 18),
    "244": (12, 18), "245": (8, 26), "541": (12, 18), "367": (9.5, 21), "42": (17,), "73": (15,),
    "74": (19, 19), "85": (24, 14), "109": (19,), "112": (15, 15), "123": (28,),
    "138": (20, 17, 17), "139": (18, 18, 18), "148": (17, 20, 16), "151": (22, 17, 20),
    "153": (22, 14, 18), "154": (24, 19), "157": (17, 9, 13), "161": (16, 19, 9),
    "163": (16, 19, 9), "164": (19, 24), "165": (15, 24, 19), "174": (20,), "175": (15,),
    "190": (20, 33, 15), "191": (20, 33, 15), "193": (28, 17), "194": (16,), "251": (28, 17, 25),
    "257": (16, 9, 18), "273": (17.5,), "280": (30,), "283": (15.5, 11), "373": (19, 12, 20),
    "374": (17, 17, 20), "393": (13, 9), "595": (14, 18, 22), "688": (14.5,),
    "03": 16, "05": 16, "06": 10, "07": 13, "26": 16, "38": 19, "90": (13, 15), "93": (13, 9),
    "158": (15, 8.5, 13), "221": (40,), "253": (25, 15, 17), "377": (17.5,), "390": (13, 15),
    "540": (9.5, 18), "640": (8, 26),
}
# 74LV-A
LV_DELAYS = {
    "00": 4.9, "02": 5.3, "04": 5.1, "05": 3.8, "08": 5.5, "14": 6.7, "21": 4.9, "27": 5.2, "32": 4.9,
    "86": 5.3, "132": 5.3, "74": (7.2, 6.6), "123": (8.3,), "125": (4.3, 4.4), "126": (4.6, 4.6),
    "138": (7, 7.1, 6.8), "139": (5.2, 5.2, 4.9), "157": (5.4, 4.8, 5), "161": (5.9, 6.6, 6.1),
    "163": (6.1, 6.6, 6.3), "164": (6, 5.8), "165": (7.7, 7.7, 7.6), "166": (6.1,), "174": (5.5,),
    "175": (6,), "221": (8.2,), "240": (4.4, 5.6), "244": (4.9, 5.6), "245": (5.6, 7), "273": (6.2,),
    "367": (4.5, 4.9), "373": (5.5, 5.1, 5.5), "374": (5.9, 5.9, 5.5), "393": (4.9, 0.7),
    "540": (4.2, 5.3), "541": (4.3, 5.3), "573": (5.7, 5.3, 5.7), "574": (5.7, 5.7, 5.5),
    "594": (5.8, 5.4), "595": (6.4, 5.6, 5.7), "4040": (5.3, 0.8), "4051": (6.2,), "4052": (6.2,),
    "4053": (6.2,), "4066": (7,),
}
LVC1G_DELAYS = {"80": (2.7,), "332": 2.4}
LVC2G_DELAYS = {"06": 2, "07": 1.8, "17": 3, "34": 2.2, "157": (3.7, 3, 3.4)}
LVC3G_DELAYS = {"04": 2.2, "17": 3, "34": 2.2}
SINGLE = ("00", "02", "04", "08", "14", "32", "86", "125", "126")       # one or two gates in a chip
CD_HEADER = """\
* CD4000 logic parts for SimpleSpice. Written by tools/make_logic.py, do not edit.
*
* VCC is a parameter, the parts have no supply pins. Inputs switch at VCC/2. The delay and the
* output resistance fall as VCC grows. Every input is 5 pF and 100 megaohms, so an open input
* reads as low. Not modelled: supply current, input protection diodes, setup and hold times,
* spread between parts and temperature.
"""
CD_DELAYS = {
    "4001": 125, "4011": 125, "4071": 125, "4081": 125, "4023": 125, "4025": 125, "4073": 125,
    "4070": 140, "4069": 55, "4049": 45, "4050": 62, "4093": 190, "40106": 140,
    "4013": (150,), "4027": (150,), "4015": (160,), "4017": (325,), "4028": (175,),
    # clock to the first output, from each output to the next
    "4040": (180, 100), "4020": (180, 100), "4060": (370, 100),
    # clock or strobe to the parallel outputs, clock to serial out, enable
    "4094": (420, 300, 140), "4518": (280,), "4520": (280,), "4511": (590,),
    # select
    "4051": (360,), "4052": (360,), "4053": (360,), "4066": (35,), "4067": (325,),
    "4002": 125, "4012": 125, "4072": 125, "4075": 125, "4077": 140, "4068": (150,),
    "4021": (160,), "4022": (325,), "4024": (180, 100), "4042": (110,), "4098": (250,),
    # data, enable
    "4043": (150, 115), "4044": (150, 115), "4503": (75, 70),
    # clock to Q, to CO
    "4510": (200, 240), "4516": (200, 240),
    "4514": (485,), "4515": (485,), "4543": (550,), "4532": (220, 220, 220), "4555": (220, 220, 220),
}
CD_GATES = {"4001": ("OR", True, 2), "4011": ("AND", True, 2), "4071": ("OR", False, 2),
            "4081": ("AND", False, 2), "4070": ("XOR", False, 2), "4023": ("AND", True, 3),
            "4025": ("OR", True, 3), "4073": ("AND", False, 3), "4069": ("BUF", True, 1),
            "4049": ("BUF", True, 1), "4050": ("BUF", False, 1), "4077": ("XOR", True, 2),
            "4002": ("OR", True, 4), "4012": ("AND", True, 4), "4072": ("OR", False, 4),
            "4075": ("OR", False, 3)}
GATES = {"00": ("AND", True, 2), "02": ("OR", True, 2), "08": ("AND", False, 2),
         "32": ("OR", False, 2), "86": ("XOR", False, 2), "10": ("AND", True, 3),
         "11": ("AND", False, 3), "27": ("OR", True, 3), "04": ("BUF", True, 1),
         "20": ("AND", True, 4), "21": ("AND", False, 4), "7266": ("XOR", True, 2),
         "34": ("BUF", False, 1), "332": ("OR", False, 3)}
GATES |= CD_GATES
OPEN_DRAIN = {"03": ("AND", True, 2), "05": ("BUF", True, 1), "06": ("BUF", True, 1),
              "07": ("BUF", False, 1), "26": ("AND", True, 2), "38": ("AND", True, 2)}
DRIVERS = {"125", "126", "244", "595", "245", "541", "373", "374", "573", "574", "240", "251", "257",
           "367", "368", "540", "533", "534", "563", "564", "640", "253", "258", "173", "4049", "4050",
           "06", "07", "38"}      # strong outputs
CD_DRIVERS = {"4049": 500, "4050": 500, "4511": 200}


@dataclass(frozen=True)
class Series:
    name: str
    delays: dict
    edge: float             # ns from 0 to VCC, without a load
    load: float             # ns that the edge and 50 pF add to the delay
    input: str              # farads
    switch: int = 0         # ohms of an analog switch at 1 V
    # the fast families
    slower: str = ""        # the length of 1 ns
    ohms: int = 0           # of the output, at 0.7 + 1 V
    ref: str = "VCC/2"      # where the inputs switch
    usual: str = "5"        # VCC


HC = Series("74HC", {p: d[0] for p, d in DELAYS.items()}, 3, 3, "3.5p", 330)
HCT = Series("74HCT", {p: d[1] for p, d in DELAYS.items() if len(d) > 1}, 3, 3, "3.5p", 330)
CD = Series("CD", CD_DELAYS, 100, 64, "5p", 2100)
_AHC, _AC = "1.6e-9*VCC/(VCC-1)**1.5", "1.846e-9*VCC/(VCC-0.6)**1.5"
_LVC = "1.198e-9*VCC/(VCC-0.8)**1.5"
LS = Series("74LS", LS_DELAYS, 6, 4, "4p", 0, "1e-9", 0, "1.3")
FAST = [
    Series("74AHC", AHC_DELAYS, 2, 2, "2p", 0, _AHC, 95),
    Series("74AHCT", AHCT_DELAYS, 2, 2, "2p", 0, _AHC, 95, "1.4"),
    Series("74AHC1G", {p: AHC_DELAYS[p] for p in SINGLE}, 2, 2, "2p", 0, _AHC, 95),
    Series("74AHCT1G", {p: AHCT_DELAYS[p] for p in SINGLE}, 2, 2, "2p", 0, _AHC, 95, "1.4"),
    Series("74AC", AC_DELAYS, 1.5, 1.4, "4.5p", 0, _AC, 46),
    Series("74ACT", ACT_DELAYS, 1.5, 1.4, "4.5p", 0, _AC, 46, "1.5"),
    Series("74LVC", LVC_DELAYS, 1.5, 1.4, "4p", 0, _LVC, 31, usual="3.3"),
    Series("74LVC2G", {p: LVC_DELAYS[p] for p in (*SINGLE, "74")} | LVC2G_DELAYS, 1.5, 1.4,
           "4p", 0, _LVC, 31, usual="3.3"),
    Series("74LVC1G", LVC1G_DELAYS, 1.5, 1.4, "4p", 0, _LVC, 31, usual="3.3"),
    Series("74LVC3G", LVC3G_DELAYS, 1.5, 1.4, "4p", 0, _LVC, 31, usual="3.3"),
    Series("74LV", LV_DELAYS, 2, 2, "2p", 115, _AHC, 95),
    LS]


class Model:
    def __init__(self, part: str, series: Series, pins: str) -> None:
        self.part, self.series = part, series
        self.count = 0
        self.pins = set(pins.lower().split())
        self.edge, self.delay_of_load = series.edge, series.load
        self.lines = [f".subckt {series.name}{part} {pins} params: VCC={series.usual}"]
        if series is CD:
            self.schmitt = "Vt={0.488*VCC} Vh={0.1*VCC}"
            self.lines += [".param k={5e-9/VCC}",                               # 1 ns at 5 V
                           f".param r={{{CD_DRIVERS.get(part, 2000)}/VCC}} t={{VCC/2}}"]
            if part in ("4069", "4049", "4050"):                                # fast ones
                self.edge, self.delay_of_load = 40, 34 if part == "4069" else 24
            return
        if series.slower:
            low, high = ("1.2", "0.4") if series is LS else ("1.3", "0.35")
            self.schmitt = f"Vt={low} Vh={high}" if series.ref != "VCC/2" else \
                "Vt={0.456*VCC} Vh={0.1*VCC}"
            strong = 24 if part in DRIVERS else 50
            ohms = f"{strong}" if series is LS else f"{{{series.ohms}/(VCC-0.7)}}"
            self.lines += [f".param k={{{series.slower}}}", f".param r={ohms} t={{{series.ref}}}"]
            return
        ohms = 114 if part in DRIVERS else 171          # 30 and 45 ohms at 4.5 V
        hct = series is HCT
        low, high = "1.2+0.175*(VCC-4.5)", "0.35+0.025*(VCC-4.5)"
        self.schmitt = f"Vt={{{low}}} Vh={{{high}}}" if hct else "Vt={0.456*VCC} Vh={0.1*VCC}"
        self.lines += [
            ".param k={1e-9*1.242*VCC/(VCC-1.35)**1.5}",      # 1 ns at 4.5 V
            f".param r={{{ohms}/(VCC-0.7)}} t={{{'1.4' if hct else 'VCC/2'}}}"]

    @property
    def delays(self):
        return self.series.delays[self.part]

    def add(self, line: str) -> None:
        self.lines.append(line)

    def logic(self, kind: str, inputs, q: str = "0", nq: str = "0", more: str = "") -> None:
        # nets inside must not have the name of a pin; capital letters are no difference
        for net in (*inputs, q, nq):
            assert net.lower() not in self.pins or net.isupper() or net[-1].isdigit(), net
        self.count += 1
        inputs = [*inputs, *["0"] * (5 - len(inputs))]
        self.add(f"A{self.count} {' '.join(inputs)} {nq} {q} 0 {kind} {more}".strip())

    def load(self, *pins: str) -> None:
        for pin in pins:
            self.add(f"C{pin} {pin} 0 {self.series.input}")
            self.add(f"R{pin} {pin} 0 100Meg")
            if self.series is LS:
                self.add(f"B{pin} {pin} 0 I=-0.12m*(1-tanh((V({pin})-1.5)/0.2))")

    def level(self, delay: float, ref: str = "0.5") -> str:
        """The output stage; delay is the one of the datasheet. Nets inside go from 0 to 1 V."""
        return f"Ref={ref} {self.stage(delay)} Rout={{r}}"

    def stage(self, delay: float) -> str:
        high = "VCC-1.6" if self.series is LS else "VCC"
        return f"Vhigh={{{high}}} Td={{{delay - self.delay_of_load:g}*k}} Trise={{{self.edge}*k}}"

    def read(self, **nets: str) -> None:
        """Inputs: pin="net", or pin="/net" for one that is active low."""
        assert not self.pins & {net.strip("/") for net in nets.values()}, nets
        self.load(*nets)
        for pin, net in nets.items():
            side = {"nq": net[1:]} if net[0] == "/" else {"q": net}
            self.logic("BUF", [pin], more="Ref={t}", **side)

    def write(self, pin: str, net: str, delay: float, inverted: bool = False) -> None:
        side = {"nq": pin} if inverted else {"q": pin}
        self.logic("BUF", [net], more=self.level(delay), **side)

    def write_tristate(self, pin: str, net: str, enable: str, delay: float) -> None:
        self.logic("BUF", [net], q=f"{pin}o", more=f"Ref=0.5 {self.stage(delay)}")
        self.add(f"B{pin}o {pin} 0 I=(V({pin})-V({pin}o))*V({enable})/{{r}}")
        self.add(f"Rz{pin} {pin} 0 1G")

    def later(self, net: str, new: str, delay: float) -> None:
        """The net again, some ns later."""
        self.logic("BUF", [net], q=new, more=f"Td={{{max(delay, 0.01):g}*k}}")

    def text(self) -> str:
        return "\n".join([*self.lines, ".ends"])


def gate(part: str, series: Series) -> Model:
    kind, inverted, count = GATES[part]
    pins = "ABCD"[:count]
    m = Model(part, series, " ".join(pins) + " Y")
    m.load(*pins)
    m.logic(kind, pins, **{"nq" if inverted else "q": "Y"}, more=m.level(m.delays, "{t}"))
    return m


def open_drain(part: str, series: Series) -> Model:
    """The output only pulls low."""
    kind, inverted, count = OPEN_DRAIN[part]
    pins = "AB"[:count]
    m = Model(part, series, " ".join(pins) + " Y")
    m.load(*pins)
    late = max(m.delays - m.delay_of_load, 0.1)
    m.logic(kind, pins, **{"q" if inverted else "nq": "low"},
            more=f"Ref={{t}} Td={{{late:g}*k}} Trise={{{m.edge}*k}}")
    m.add("BY Y 0 I=V(Y)*(V(low)/{r}+1n)")
    m.add("CY Y 0 4p")
    return m


def schmitt(part: str, series: Series) -> Model:
    pins = "AB" if part in ("132", "4093") else "A"
    m = Model(part, series, " ".join(pins) + " Y")
    m.load(*pins)
    for pin in pins:
        m.logic("SCHMITT", [pin], q=f"{pin}s", more=m.schmitt)
    m.logic("AND", [f"{pin}s" for pin in pins], more=m.level(m.delays),
            **{"q" if part == "17" else "nq": "Y"})
    return m


def tristate(part: str, series: Series) -> Model:
    m = Model(part, series, "A OE Y")
    data, enable = m.delays
    if series.slower:
        data -= 0.6                         # of the stage that reads the input
    m.read(A="i", OE="e1" if part == "126" else "/e1")
    m.logic("BUF", ["e1"], q="en", more=f"Td={{{enable - 2:g}*k}} Trise={{2*k}}")
    if part in ("240", "368"):
        m.logic("BUF", ["i"], nq="i2")
    m.write_tristate("Y", "i2" if part in ("240", "368") else "i", "en", data)
    return m


def flipflop(m: Model, data: str, clock: str) -> None:
    """With PRE and CLR. Both together make both outputs high, as in the real part."""
    delay = m.delays[0]
    m.logic("AND", ["ps", "ncs"], q="s")
    m.logic("AND", ["cs", "nps"], q="r")
    m.logic("DFLOP", [data, "0", clock, "s", "r"], q="i", nq="ni")
    m.logic("OR", ["i", "ps"], q="Q", more=m.level(delay))
    m.logic("OR", ["ni", "cs"], q="NQ", more=m.level(delay))


def d_flipflop(part: str, series: Series) -> Model:
    m = Model(part, series, "D CLK PRE CLR Q NQ")
    m.read(D="d1", CLK="c")
    m.load("PRE", "CLR")
    m.logic("BUF", ["PRE"], q="nps", nq="ps", more="Ref={t}")
    m.logic("BUF", ["CLR"], q="ncs", nq="cs", more="Ref={t}")
    flipflop(m, "d1", "c")
    return m


def jk_flipflop(part: str, series: Series) -> Model:
    m = Model(part, series, "J K CLK PRE CLR Q NQ")
    m.read(J="j1", K="/nk", CLK="/c")
    m.load("PRE", "CLR")
    m.logic("BUF", ["PRE"], q="nps", nq="ps", more="Ref={t}")
    m.logic("BUF", ["CLR"], q="ncs", nq="cs", more="Ref={t}")
    m.logic("AND", ["j1", "ni"], q="d1")
    m.logic("AND", ["nk", "i"], q="d2")
    m.logic("OR", ["d1", "d2"], q="d3")
    flipflop(m, "d3", "c")
    return m


def shift_164(part: str, series: Series) -> Model:
    outs = [f"Q{c}" for c in "ABCDEFGH"]
    m = Model(part, series, "A B CLK CLR " + " ".join(outs))
    clock, clear = m.delays
    m.read(A="a1", B="b1", CLK="c", CLR="/r")
    m.logic("AND", ["a1", "b1"], q="s0")
    for i, out in enumerate(outs):
        m.logic("DFLOP", [f"s{i}", "0", "c", "0", "r"], q=f"s{i + 1}")
        m.write(out, f"s{i + 1}", clock)
    return m


def shift_165(part: str, series: Series) -> Model:
    ins = "ABCDEFGH"
    m = Model(part, series, "SER " + " ".join(ins) + " LD CLK INH QH NQH")
    m.read(SER="s0", LD="/l", CLK="c1", INH="c2")
    m.load(*ins)
    m.logic("OR", ["c1", "c2"], q="ck")
    for i, pin in enumerate(ins):
        m.logic("BUF", [pin], q=f"d{i}", nq=f"n{i}", more="Ref={t}")
        m.logic("AND", ["l", f"d{i}"], q=f"p{i}")
        m.logic("AND", ["l", f"n{i}"], q=f"r{i}")
        m.logic("DFLOP", [f"s{i}", "0", "ck", f"p{i}", f"r{i}"], q=f"s{i + 1}")
    m.write("QH", "s8", m.delays[0])
    m.write("NQH", "s8", m.delays[0], inverted=True)
    return m


def shift_595(part: str, series: Series) -> Model:
    outs = [f"Q{c}" for c in "ABCDEFGH"]
    last = "RCLR" if part == "594" else "OE"            # 594: always on, clears both registers
    m = Model(part, series, f"SER SRCLK SRCLR RCLK {last} " + " ".join(outs) + " QHS")
    shift, store, *enable = m.delays
    m.read(SER="s0", SRCLK="c", SRCLR="/r", RCLK="rc", **{last: "/e1"})
    if enable:
        m.logic("BUF", ["e1"], q="en", more=f"Td={{{enable[0] - 2:g}*k}} Trise={{2*k}}")
    for i, out in enumerate(outs):
        m.logic("DFLOP", [f"s{i}", "0", "c", "0", "r"], q=f"s{i + 1}")
        if enable:
            m.logic("DFLOP", [f"s{i + 1}", "0", "rc"], q=f"o{i}")
            m.write_tristate(out, f"o{i}", "en", store)
        else:
            m.logic("DFLOP", [f"s{i + 1}", "0", "rc", "0", "e1"], q=f"o{i}")
            m.write(out, f"o{i}", store)
    m.write("QHS", "s8", shift)
    return m


def shift_166(part: str, series: Series) -> Model:
    """Loads with the clock while LD is low."""
    ins = "ABCDEFGH"
    m = Model(part, series, "SER " + " ".join(ins) + " LD CLK INH CLR QH")
    m.read(SER="s0", LD="/l", CLK="c1", INH="c2", CLR="/rs",
           **{pin: f"x{i}" for i, pin in enumerate(ins)})
    m.logic("BUF", ["l"], nq="nl")
    m.logic("OR", ["c1", "c2"], q="ck")
    for i in range(8):
        m.logic("AND", ["l", f"x{i}"], q=f"u{i}")
        m.logic("AND", ["nl", f"s{i}"], q=f"v{i}")
        m.logic("OR", [f"u{i}", f"v{i}"], q=f"w{i}")
        m.logic("DFLOP", [f"w{i}", "0", "ck", "0", "rs"], q=f"s{i + 1}")
    m.write("QH", "s8", m.delays[0])
    return m


def shift_597(part: str, series: Series) -> Model:
    """RCLK stores the inputs, LD low copies them at once into the shift register."""
    ins = "ABCDEFGH"
    m = Model(part, series, "SER " + " ".join(ins) + " RCLK LD CLK CLR QH")
    m.read(SER="s0", RCLK="rc", LD="/l", CLK="ck", CLR="/rs",
           **{pin: f"x{i}" for i, pin in enumerate(ins)})
    m.logic("BUF", ["rs"], nq="nrs")
    for i in range(8):
        m.logic("DFLOP", [f"x{i}", "0", "rc"], q=f"d{i}", nq=f"n{i}")
        m.logic("AND", ["l", f"d{i}", "nrs"], q=f"p{i}")
        m.logic("AND", ["l", f"n{i}"], q=f"v{i}")
        m.logic("OR", [f"v{i}", "rs"], q=f"r{i}")
        m.logic("DFLOP", [f"s{i}", "0", "ck", f"p{i}", f"r{i}"], q=f"s{i + 1}")
    m.write("QH", "s8", m.delays[0])
    return m


def register_377(part: str, series: Series) -> Model:
    """Takes the inputs with the clock while G is low."""
    m = Model(part, series, " ".join([*(f"D{i}" for i in range(8)), "CLK G",
                                      *(f"Q{i}" for i in range(8))]))
    m.read(**{f"D{i}": f"x{i}" for i in range(8)}, CLK="ck", G="/g1")
    m.logic("BUF", ["g1"], nq="g2")
    for i in range(8):
        m.logic("AND", [f"x{i}", "g1"], q=f"u{i}")
        m.logic("AND", [f"o{i}", "g2"], q=f"v{i}")
        m.logic("OR", [f"u{i}", f"v{i}"], q=f"w{i}")
        m.logic("DFLOP", [f"w{i}", "0", "ck"], q=f"o{i}")
        m.write(f"Q{i}", f"o{i}", m.delays[0])
    return m


def register_173(part: str, series: Series) -> Model:
    """Takes the inputs while G1 and G2 are low, is on while OE1 and OE2 are low."""
    m = Model(part, series, "D0 D1 D2 D3 CLK G1 G2 CLR OE1 OE2 Q0 Q1 Q2 Q3")
    clock, enable = m.delays
    m.read(**{f"D{i}": f"x{i}" for i in range(4)}, CLK="ck", G1="/g3", G2="/g4", CLR="rs",
           OE1="/e1", OE2="/e2")
    m.logic("AND", ["g3", "g4"], q="take", nq="keep")
    m.logic("AND", ["e1", "e2"], q="en", more=f"Td={{{enable - 2:g}*k}} Trise={{2*k}}")
    for i in range(4):
        m.logic("AND", [f"x{i}", "take"], q=f"u{i}")
        m.logic("AND", [f"o{i}", "keep"], q=f"v{i}")
        m.logic("OR", [f"u{i}", f"v{i}"], q=f"w{i}")
        m.logic("DFLOP", [f"w{i}", "0", "ck", "0", "rs"], q=f"o{i}")
        m.write_tristate(f"Q{i}", f"o{i}", "en", clock)
    return m


def latch_259(part: str, series: Series) -> Model:
    """G low writes D into the selected latch. With CLR low the others are 0."""
    outs = [f"Q{i}" for i in range(8)]
    m = Model(part, series, "A B C D G CLR " + " ".join(outs))
    m.read(A="a0", B="b0", C="c0", D="d1", G="/g1", CLR="/rs")
    for net in "abc":
        m.logic("BUF", [f"{net}0"], nq=f"n{net}")
    m.logic("BUF", ["d1"], nq="d2")
    for n, out in enumerate(outs):
        term = [f"{net}0" if n >> i & 1 else f"n{net}" for i, net in enumerate("abc")]
        m.logic("AND", ["g1", *term], q=f"op{n}", nq=f"no{n}")
        m.logic("AND", [f"op{n}", "d1"], q=f"s{n}")
        m.logic("AND", [f"op{n}", "d2"], q=f"u{n}")
        m.logic("AND", [f"no{n}", "rs"], q=f"v{n}")
        m.logic("OR", [f"u{n}", f"v{n}"], q=f"r{n}")
        m.logic("SRFLOP", [f"s{n}", f"r{n}"], q=f"o{n}")
        m.write(out, f"o{n}", m.delays[0])
    return m


def decoder_237(part: str, series: Series) -> Model:
    """3 to 8, the selected output is high. Holds the number while LE is high."""
    outs = [f"Y{i}" for i in range(8)]
    m = Model(part, series, "A B C LE G1 G2 " + " ".join(outs))
    m.read(A="a0", B="b0", C="c0", LE="/op", G1="e1", G2="/e2")
    m.logic("AND", ["e1", "e2"], q="en")
    for net in "abc":
        latch(m, f"{net}0", "op", f"{net}1")
        m.logic("BUF", [f"{net}1"], nq=f"n{net}")
    for n, out in enumerate(outs):
        term = [f"{net}1" if n >> i & 1 else f"n{net}" for i, net in enumerate("abc")]
        m.logic("AND", ["en", *term], q=out, more=m.level(m.delays[0]))
    return m


def two_part_counter(part: str, series: Series) -> Model:
    """A counter to 2 (clock CKA) and one to 5 (90, 390) or 8 (93, clock CKB). They count when the
    clock falls. 90 and 93: R1 and R2 high clear, S1 and S2 high of the 90 set 9."""
    control = {"90": "R1 R2 S1 S2", "93": "R1 R2", "390": "CLR"}[part]
    m = Model(part, series, f"CKA CKB {control} QA QB QC QD")
    m.read(CKA="/ca", CKB="/cb")
    if part == "390":
        m.read(CLR="rs")
    else:
        m.read(R1="ra", R2="rb")
        m.logic("AND", ["ra", "rb"], q="r3")
        if part == "93":
            m.logic("BUF", ["r3"], q="rs")
    top, low = "0", "rs"
    if part == "90":
        m.read(S1="sa", S2="sb")
        m.logic("AND", ["sa", "sb"], q="nine", nq="nn")
        m.logic("AND", ["r3", "nn"], q="rs")
        m.logic("OR", ["r3", "nine"], q="rm")
        top, low = "nine", "rm"
    first, other = m.delays
    m.logic("DFLOP", ["nq0", "0", "ca", top, "rs"], q="q0", nq="nq0")
    m.write("QA", "q0", first)
    if part == "93":
        for i, pin in enumerate(("QB", "QC", "QD"), 1):
            clock = "cb" if i == 1 else f"nq{i - 1}"
            m.logic("DFLOP", [f"nq{i}", "0", clock, "0", "rs"], q=f"q{i}", nq=f"nq{i}",
                    more=f"Td={{{other}*k}}")
            m.write(pin, f"q{i}", first)
        return m
    m.logic("AND", ["nq1", "nq3"], q="x1")
    m.logic("XOR", ["q1", "q2"], q="x2")
    m.logic("AND", ["q1", "q2"], q="x3")
    for i, pin in enumerate(("QB", "QC", "QD"), 1):
        m.logic("DFLOP", [f"x{i}", "0", "cb", top if i == 3 else "0", "rs" if i == 3 else low],
                q=f"q{i}", nq=f"nq{i}")
        m.write(pin, f"q{i}", other)
    return m


def encoder_147(part: str, series: Series) -> Model:
    """The highest input that is low, as a number from 1 to 9. The outputs are active low too."""
    m = Model(part, series, " ".join(f"D{i}" for i in range(1, 10)) + " A B C D")
    m.read(**{f"D{i}": f"/x{i}" for i in range(1, 10)})
    for i in (2, 4, 5, 6, 8, 9):
        m.logic("BUF", [f"x{i}"], nq=f"y{i}")
    m.logic("AND", ["x1", "y2", "y4", "y6", "y8"], q="u1")
    m.logic("AND", ["x3", "y4", "y6", "y8"], q="u2")
    m.logic("AND", ["x5", "y6", "y8"], q="u3")
    m.logic("AND", ["x7", "y8"], q="u4")
    m.logic("OR", ["u1", "u2", "u3", "u4", "x9"], q="c0")
    m.logic("OR", ["x2", "x3"], q="w1")
    m.logic("AND", ["w1", "y4", "y5"], q="w2")
    m.logic("OR", ["w2", "x6", "x7"], q="w3")
    m.logic("AND", ["w3", "y8", "y9"], q="c1")
    m.logic("OR", ["x4", "x5", "x6", "x7"], q="w4")
    m.logic("AND", ["w4", "y8", "y9"], q="c2")
    m.logic("OR", ["x8", "x9"], q="c3")
    for i, pin in enumerate("ABCD"):
        m.write(pin, f"c{i}", m.delays[0], inverted=True)
    return m


def flipflop_80(part: str, series: Series) -> Model:
    m = Model(part, series, "D CLK NQ")
    m.read(D="d1", CLK="ck")
    m.logic("DFLOP", ["d1", "0", "ck"], q="i")
    m.write("NQ", "i", m.delays[0], inverted=True)
    return m


def selected(m: Model, pins: str, count: int, first: str = "x") -> list[list[str]]:
    """Read the select pins; the nets that are high when each number is selected."""
    m.load(*pins)
    select, data = m.delays[0], m.delays[1] if len(m.delays) > 1 else m.delays[0]
    for i, pin in enumerate(pins):
        m.logic("BUF", [pin], q=f"{first}{i}", nq=f"n{i}",
                more=f"Ref={{t}} Td={{{max(select - data, 0.01):g}*k}}")
    return [[f"{first}{i}" if n >> i & 1 else f"n{i}" for i in range(len(pins))]
            for n in range(count)]


def multiplexer(part: str, series: Series) -> Model:
    count, select = {"151": (8, "ABC"), "153": (4, "AB")}.get(part, (2, "S"))
    ins = ["A", "B"] if count == 2 else [f"D{i}" for i in range(count)]
    m = Model(part, series, " ".join([*ins, *select, "G", "Y"]) + (" W" if part == "151" else ""))
    _, data, enable = m.delays
    m.read(**{pin: f"i{n}" for n, pin in enumerate(ins)}, G="/g1")
    if enable > data:
        m.later("g1", "g2", enable - data)
    terms = selected(m, select, count)
    for n, term in enumerate(terms):
        m.logic("AND", [f"i{n}", *term, "g2" if enable > data else "g1"], q=f"a{n}")
    if count == 8:
        m.logic("OR", [f"a{n}" for n in range(4)], q="o1")
        m.logic("OR", [f"a{n}" for n in range(4, 8)], q="o2")
        m.logic("OR", ["o1", "o2"], q="o")
        m.write("W", "o", data, inverted=True)
    else:
        m.logic("OR", [f"a{n}" for n in range(count)], q="o")
    m.write("Y", "o", data, inverted=part == "158")
    return m


def decoder(part: str, series: Series) -> Model:
    small = part in ("139", "4555")
    outs = [f"Y{i}" for i in range(4 if small else 8)]
    if not small:
        m = Model(part, series, "A B C G1 G2A G2B " + " ".join(outs))
        m.read(G1="e1", G2A="/e2", G2B="/e3")
        m.logic("AND", ["e1", "e2", "e3"], q="en")
    else:
        m = Model(part, series, "A B G " + " ".join(outs))
        m.read(G="/en")
    for out, term in zip(outs, selected(m, "AB" if small else "ABC", len(outs))):
        m.logic("AND", ["en", *term], more=m.level(m.delays[1]),
                **{"q" if part in ("238", "4555") else "nq": out})
    return m


def octal(part: str, series: Series) -> Model:
    """Eight flip-flops (273, 374, 574) or latches (373, 573) with a common clock.

    533, 534, 563 and 564: with inverted outputs."""
    clock = "LE" if part in ("373", "573", "533", "563") else "CLK"
    sign = "/" if part in ("533", "534", "563", "564") else ""
    control = "CLR" if part == "273" else "OE"
    m = Model(part, series, " ".join([*(f"D{i}" for i in range(8)), clock, control,
                                      *(f"Q{i}" for i in range(8))]))
    m.read(**{f"D{i}": f"{sign}x{i}" for i in range(8)}, **{clock: "ck", control: "/ctl"})
    delay = m.delays[0]
    if part != "273":
        m.logic("BUF", ["ctl"], q="en", more=f"Td={{{m.delays[2] - 2:g}*k}} Trise={{2*k}}")
    if clock == "LE":
        delay = m.delays[1]
        m.later("ck", "op", m.delays[0] - delay)
    for i in range(8):
        if clock == "LE":
            latch(m, f"x{i}", "op", f"o{i}")
        else:
            m.logic("DFLOP", [f"x{i}", "0", "ck", "0", "ctl" if part == "273" else "0"], q=f"o{i}")
        if part == "273":
            m.write(f"Q{i}", f"o{i}", delay)
        else:
            m.write_tristate(f"Q{i}", f"o{i}", "en", delay)
    return m


def buffer_541(part: str, series: Series) -> Model:
    m = Model(part, series, " ".join([*(f"A{i}" for i in range(8)), "OE1 OE2",
                                      *(f"Y{i}" for i in range(8))]))
    data, enable = m.delays
    sign = "/" if part == "540" else ""
    m.read(**{f"A{i}": f"{sign}x{i}" for i in range(8)}, OE1="/e1", OE2="/e2")
    m.logic("AND", ["e1", "e2"], q="en", more=f"Td={{{enable - 2:g}*k}} Trise={{2*k}}")
    for i in range(8):
        m.write_tristate(f"Y{i}", f"x{i}", "en", data)
    return m


def transceiver(part: str, series: Series) -> Model:
    """245: from A to B while DIR is high, else from B to A. 640: inverted."""
    pins = [f"{side}{i}" for side in "AB" for i in range(8)]
    m = Model(part, series, " ".join(["DIR OE", *pins]))
    data, enable = m.delays
    sign = "/" if part == "640" else ""
    m.read(DIR="ab", OE="/e1", **{pin: f"{sign}x{pin.lower()}" for pin in pins})
    m.logic("BUF", ["ab"], nq="ba")
    for side, direction in (("b", "ab"), ("a", "ba")):
        m.logic("AND", ["e1", direction], q=f"en{side}",
                more=f"Td={{{enable - 2:g}*k}} Trise={{2*k}}")
    for i in range(8):
        m.write_tristate(f"B{i}", f"xa{i}", "enb", data)
        m.write_tristate(f"A{i}", f"xb{i}", "ena", data)
    return m


def comparator(part: str, series: Series) -> Model:
    """Two numbers of 4 bits. The inputs LTI, EQI and GTI are from the chip for the lower bits."""
    m = Model(part, series, "A0 A1 A2 A3 B0 B1 B2 B3 LTI EQI GTI LT EQ GT")
    data, cascade = m.delays
    m.read(LTI="li", EQI="ei", GTI="gi", **{f"A{i}": f"x{i}" for i in range(4)},
           **{f"B{i}": f"y{i}" for i in range(4)})
    for i in range(4):
        m.logic("XOR", [f"x{i}", f"y{i}"], q=f"d{i}", nq=f"s{i}")
        higher = [f"s{k}" for k in range(3, i, -1)]
        m.logic("AND", [f"x{i}", f"d{i}", *higher], q=f"g{i}")
        m.logic("AND", [f"y{i}", f"d{i}", *higher], q=f"l{i}")
    m.logic("AND", ["s0", "s1", "s2", "s3"], q="same")
    m.logic("OR", [f"g{i}" for i in range(4)], q="more1")
    m.logic("OR", [f"l{i}" for i in range(4)], q="less1")
    late = data - cascade
    for net in ("same", "more1", "less1"):
        m.later(net, f"{net}x", late)
    m.logic("AND", ["samex", "ei"], q="oe")
    m.logic("BUF", ["ei"], nq="nei")
    # with equal numbers and EQI low the other two inputs decide; both low makes both high
    m.logic("AND", ["samex", "nei"], q="ask")
    m.logic("BUF", ["li"], nq="nli")
    m.logic("BUF", ["gi"], nq="ngi")
    m.logic("AND", ["ask", "nli"], q="g8")
    m.logic("AND", ["ask", "ngi"], q="l8")
    m.logic("OR", ["more1x", "g8"], q="og")
    m.logic("OR", ["less1x", "l8"], q="ol")
    for pin, net in (("LT", "ol"), ("EQ", "oe"), ("GT", "og")):
        m.write(pin, net, cascade)
    return m


def counter(part: str, series: Series) -> Model:
    """4 bits, all change together. The 161 clears at once, the 163 with the next clock."""
    m = Model(part, series, "CLK CLR LD ENP ENT A B C D QA QB QC QD RCO")
    clock, carry, enable = m.delays
    m.read(CLK="ck", CLR="/r", ENP="e1", ENT="e2",
           **{pin: f"d{i}" for i, pin in enumerate("ABCD")})
    m.load("LD")
    m.logic("BUF", ["LD"], q="nl", nq="l", more="Ref={t}")
    m.logic("AND", ["e1", "e2"], q="e")
    m.logic("BUF", ["r"], nq="nr")
    for i in range(4):
        m.logic("AND", ["e", *[f"q{k}" for k in range(i)]], q=f"t{i}")
        m.logic("XOR", [f"q{i}", f"t{i}"], q=f"x{i}")
        clear = ["nr"] if part == "163" else []
        m.logic("AND", [f"x{i}", "nl", *clear], q=f"a{i}")
        m.logic("AND", [f"d{i}", "l", *clear], q=f"b{i}")
        m.logic("OR", [f"a{i}", f"b{i}"], q=f"n{i}")
        m.logic("DFLOP", [f"n{i}", "0", "ck", "0", "r" if part == "161" else "0"], q=f"q{i}")
        m.write(f"Q{'ABCD'[i]}", f"q{i}", clock)
    m.logic("AND", [f"q{i}" for i in range(4)], q="full")
    m.later("full", "late", carry - enable)
    m.logic("AND", ["late", "e2"], q="c1")
    m.write("RCO", "c1", enable)
    return m


def ripple_counter(part: str, series: Series) -> Model:
    """Every stage is the clock of the next. Counts when CLK falls."""
    outs = [f"Q{c}" for c in ("ABCD" if part == "393" else "ABCDEFGHIJKL")]
    if part == "4024":
        outs = [f"Q{i}" for i in range(1, 8)]
    if part == "4020":
        outs = ["Q1", None, None, *[f"Q{i}" for i in range(4, 15)]]
    m = Model(part, series, "CLK CLR " + " ".join(filter(None, outs)))
    first, stage = m.delays
    m.read(CLK="/n0", CLR="r")
    for i, out in enumerate(outs, 1):
        m.logic("DFLOP", [f"n{i}", "0", f"n{i - 1}", "0", "r"], q=f"s{i}", nq=f"n{i}",
                more=f"Td={{{stage}*k}}")
        if out:
            m.write(out, f"s{i}", first - stage)
    return m


def decade_counter(part: str, series: Series) -> Model:
    """One of ten outputs (4022: eight) is high. Inside it is a ring of five flip-flops (four)."""
    size = 4 if part == "4022" else 5
    last = size - 1
    m = Model(part, series, "CLK INH CLR " + " ".join(f"Q{i}" for i in range(2 * size)) + " CO")
    delay = m.delays[0]
    m.read(CLK="c1", INH="/c2", CLR="r")
    m.logic("AND", ["c1", "c2"], q="ck")
    for i in range(size):
        m.logic("DFLOP", [f"n{last}" if i == 0 else f"s{i - 1}", "0", "ck", "0", "r"],
                q=f"s{i}", nq=f"n{i}")
    terms = [("n0", f"n{last}"), *[(f"s{i}", f"n{i + 1}") for i in range(last)],
             (f"s{last}", "s0"), *[(f"n{i}", f"s{i + 1}") for i in range(last)]]
    for i, term in enumerate(terms):
        m.logic("AND", term, q=f"Q{i}", more=m.level(delay))
    m.write("CO", f"n{last}", delay)
    return m


def adder(part: str, series: Series) -> Model:
    m = Model(part, series, "A1 A2 A3 A4 B1 B2 B3 B4 CI S1 S2 S3 S4 CO")
    total, carry = m.delays
    m.read(CI="k0", **{f"A{i}": f"x{i}" for i in range(1, 5)},
           **{f"B{i}": f"y{i}" for i in range(1, 5)})
    for i in range(1, 5):
        m.logic("XOR", [f"x{i}", f"y{i}"], q=f"h{i}")
        m.logic("AND", [f"x{i}", f"y{i}"], q=f"g{i}")
        m.logic("AND", [f"h{i}", f"k{i - 1}"], q=f"p{i}")
        m.logic("OR", [f"g{i}", f"p{i}"], q=f"k{i}")
        m.logic("XOR", [f"h{i}", f"k{i - 1}"], q=f"z{i}")
        m.write(f"S{i}", f"z{i}", total)
    m.write("CO", "k4", carry)
    return m


def conduct(m: Model, name: str, a: str, b: str, on: str, low: str = "0") -> None:
    """An analog switch between two pins, on while a net is at 1 V."""
    m.add(f"B{name} {a} {b} I=V({a},{b})*(V({on})*max({{VCC}}-V({low}),0.1)/{m.series.switch}+1n)")


def analog_switch(part: str, series: Series) -> Model:
    """The switches conduct in both directions. VEE is the most negative signal."""
    count, select, sides = {"4051": (8, "ABC", "X"), "4052": (4, "AB", "XY"),
                            "4053": (2, "A", "X")}[part]
    channels = [f"{side}{i}" for side in sides for i in range(count)]
    m = Model(part, series, " ".join([*sides, *channels, *select, "INH VEE"]))
    m.read(INH="/on")
    delay = max(m.delays[0] - 5, 0)
    for n, term in enumerate(selected(m, select, count, "s")):
        m.logic("AND", ["on", *term], q=f"g{n}", more=f"Td={{{delay:g}*k}} Trise={{10*k}}")
        for side in sides:
            conduct(m, f"{side if side != 'X' else ''}{n}", f"{side}{n}", side, f"g{n}", "VEE")
    for side in sides:
        m.add(f"R{side.lower()} {side} 0 1G")
    return m


def single_switch(part: str, series: Series) -> Model:
    m = Model(part, series, "A B C")
    m.load("C")
    m.logic("BUF", ["C"], q="on", more=f"Ref={{t}} Td={{{m.delays[0] - 5:g}*k}} Trise={{10*k}}")
    conduct(m, "s", "A", "B", "on")
    m.add("Ra A 0 1G")
    m.add("Rb B 0 1G")
    return m


def cd_flipflop(part: str, series: Series) -> Model:
    """4013 and 4027. S and R are active high, both together make both outputs high."""
    m = Model(part, series, ("D" if part == "4013" else "J K") + " CLK S R Q NQ")
    m.load("S", "R")
    m.logic("BUF", ["S"], q="ps", nq="nps", more="Ref={t}")
    m.logic("BUF", ["R"], q="cs", nq="ncs", more="Ref={t}")
    if part == "4013":
        m.read(D="d1", CLK="ck")
    else:
        m.read(J="j1", K="/nk", CLK="ck")
        m.logic("AND", ["j1", "ni"], q="d2")
        m.logic("AND", ["nk", "i"], q="d3")
        m.logic("OR", ["d2", "d3"], q="d1")
    m.logic("AND", ["ps", "ncs"], q="s1")
    m.logic("AND", ["cs", "nps"], q="r1")
    m.logic("DFLOP", ["d1", "0", "ck", "s1", "r1"], q="i", nq="ni")
    m.logic("OR", ["i", "ps"], q="Q", more=m.level(m.delays[0]))
    m.logic("OR", ["ni", "cs"], q="NQ", more=m.level(m.delays[0]))
    return m


def shift_4015(part: str, series: Series) -> Model:
    m = Model(part, series, "D CLK R Q1 Q2 Q3 Q4")
    m.read(D="s0", CLK="ck", R="clr")
    for i in range(4):
        m.logic("DFLOP", [f"s{i}", "0", "ck", "0", "clr"], q=f"s{i + 1}")
        m.write(f"Q{i + 1}", f"s{i + 1}", m.delays[0])
    return m


def latch(m: Model, data: str, open_: str, q: str) -> None:
    """Follows its input while the second net is high."""
    m.logic("AND", [data, open_], q=f"{q}s")
    m.logic("BUF", [data], nq=f"{q}n")
    m.logic("AND", [f"{q}n", open_], q=f"{q}r")
    m.logic("SRFLOP", [f"{q}s", f"{q}r"], q=q)


def shift_4094(part: str, series: Series) -> Model:
    outs = [f"Q{i}" for i in range(1, 9)]
    m = Model(part, series, "D CLK STR OE " + " ".join(outs) + " QS")
    parallel, serial, enable = m.delays
    m.read(D="s0", CLK="ck", STR="st", OE="e1")
    edge = 20 if series is CD else 2
    m.logic("BUF", ["e1"], q="en", more=f"Td={{{enable - edge:g}*k}} Trise={{{edge}*k}}")
    for i, out in enumerate(outs):
        m.logic("DFLOP", [f"s{i}", "0", "ck"], q=f"s{i + 1}")
        latch(m, f"s{i + 1}", "st", f"o{i}")
        m.write_tristate(out, f"o{i}", "en", parallel)
    m.write("QS", "s8", serial)
    return m


def oscillator_counter(part: str, series: Series) -> Model:
    """14 stages behind two inverters, which make an oscillator with a crystal or with RC."""
    outs = {i: f"Q{i}" for i in (*range(4, 11), 12, 13, 14)}
    m = Model(part, series, "RS RTC CTC R " + " ".join(outs.values()))
    first, stage = m.delays
    m.load("RS")
    m.read(R="clr")
    m.logic("BUF", ["clr"], nq="run")
    m.logic("BUF", ["RS"], q="o1", more="Ref={t}")
    m.logic("AND", ["o1", "run"], q="o2", nq="n0")
    slow = 1 if series is CD else 0.1
    m.write("RTC", "o2", 100 * slow, inverted=True)
    m.write("CTC", "o2", 150 * slow)
    for i in range(1, 15):
        m.logic("DFLOP", [f"n{i}", "0", f"n{i - 1}", "0", "clr"], q=f"s{i}", nq=f"n{i}",
                more=f"Td={{{first / 4 - 20 * slow if i <= 4 else stage:g}*k}}")
        if i in outs:
            m.write(outs[i], f"s{i}", 80 * slow)
    return m


def cd_decoder(part: str, series: Series) -> Model:
    outs = [f"Y{i}" for i in range(10)]
    m = Model(part, series, "A B C D " + " ".join(outs))
    delay = m.delays[0]
    for out, term in zip(outs, selected(m, "ABCD", 10)):
        m.logic("AND", term, more=m.level(delay), **{"nq" if part == "42" else "q": out})
    return m


def dual_counter(part: str, series: Series) -> Model:
    """4520: binary, 4518: decimal. Counts when CLK rises while EN is high."""
    m = Model(part, series, "CLK EN R QA QB QC QD")
    m.read(CLK="c1", EN="e1", R="clr")
    m.logic("AND", ["c1", "e1"], q="ck")
    toggles = {1: ["q0"], 2: ["q0", "q1"], 3: ["q0", "q1", "q2"]}
    if part == "4518":
        toggles[1] = ["q0", "nq3"]
        m.logic("AND", ["q0", "q1", "q2"], q="u1")
        m.logic("AND", ["q0", "q3"], q="u2")
        m.logic("OR", ["u1", "u2"], q="t3")
        del toggles[3]
    for i, nets in toggles.items():
        m.logic("AND", nets, q=f"t{i}")
    m.logic("BUF", ["nq0"], q="x0")
    for i in range(4):
        if i:
            m.logic("XOR", [f"q{i}", f"t{i}"], q=f"x{i}")
        m.logic("DFLOP", [f"x{i}", "0", "ck", "0", "clr"], q=f"q{i}", nq=f"nq{i}")
        m.write(f"Q{'ABCD'[i]}", f"q{i}", m.delays[0])
    return m


def segments(part: str, series: Series) -> Model:
    """4511: number to 7 segments, with a latch. Dark above 9. 4543: PH inverts the outputs."""
    dark = {"A": (1, 4, 6), "B": (5, 6), "C": (2,), "D": (1, 4, 7, 9), "E": (1, 3, 4, 5, 7, 9),
            "F": (1, 2, 3, 7), "G": (0, 1, 7)}
    if part == "4543":                                  # its 6 and 9 have all their strokes
        dark |= {"A": (1, 4), "D": (1, 4, 7)}
        control, nets = "LD BI PH", {"LD": "op", "BI": "/bl1", "PH": "turn"}
    else:
        control, nets = "LE BL LT", {"LE": "/op", "BL": "bl1", "LT": "/lamp"}
    m = Model(part, series, f"A B C D {control} " + " ".join(f"Q{s}" for s in dark))
    m.read(**nets, **{pin: f"d{i}" for i, pin in enumerate("ABCD")})
    for i in range(4):
        latch(m, f"d{i}", "op", f"b{i}")
        m.logic("BUF", [f"b{i}"], nq=f"m{i}")
    for n in range(10):
        m.logic("AND", [f"{'b' if n >> i & 1 else 'm'}{i}" for i in range(4)], q=f"is{n}")
    m.logic("OR", ["b1", "b2"], q="w1")
    m.logic("AND", ["b3", "w1"], nq="ok1")
    for name, numbers in dark.items():
        nets = [f"is{n}" for n in numbers]
        if len(nets) > 5:
            m.logic("OR", nets[4:], q="w2")
            nets = [*nets[:4], "w2"]
        m.logic("OR", nets, nq=f"on{name}1")
        m.logic("AND", [f"on{name}1", "ok1", "bl1"], q=f"on{name}2")
        last = ("XOR", "turn") if part == "4543" else ("OR", "lamp")
        m.logic(last[0], [f"on{name}2", last[1]], q=f"Q{name}", more=m.level(m.delays[0]))
    return m


def and_8(part: str, series: Series) -> Model:
    m = Model(part, series, "A B C D E F G H Y W")
    m.read(**{pin: f"i{n}" for n, pin in enumerate("ABCDEFGH")})
    m.logic("AND", [f"i{n}" for n in range(4)], q="h1")
    m.logic("AND", ["h1", *[f"i{n}" for n in range(4, 8)]], q="h2")
    m.write("Y", "h2", m.delays[0], inverted=True)
    m.write("W", "h2", m.delays[0])
    return m


def jk_more(part: str, series: Series) -> Model:
    """73 and 107: clear only, changes when CLK falls. 109: K is active low, changes when CLK rises."""
    if part == "109":
        m = Model(part, series, "J NK CLK PRE CLR Q NQ")
        m.read(J="j1", NK="k1", CLK="ck")
        m.load("PRE", "CLR")
        m.logic("BUF", ["PRE"], q="nps", nq="ps", more="Ref={t}")
        m.logic("BUF", ["CLR"], q="ncs", nq="cs", more="Ref={t}")
    else:
        m = Model(part, series, "J K CLK CLR Q NQ")
        m.read(J="j1", K="/k1", CLK="/ck", CLR="/rs")
    m.logic("AND", ["j1", "ni"], q="d1")
    m.logic("AND", ["k1", "i"], q="d2")
    m.logic("OR", ["d1", "d2"], q="d3")
    if part == "109":
        flipflop(m, "d3", "ck")
    else:
        m.logic("DFLOP", ["d3", "0", "ck", "0", "rs"], q="i", nq="ni")
        m.write("Q", "i", m.delays[0])
        m.write("NQ", "ni", m.delays[0])
    return m


def d_flipflops(part: str, series: Series) -> Model:
    """Six (174) or four with inverted outputs (175)."""
    count = 6 if part == "174" else 4
    outs = [f"Q{i}" for i in range(count)] + [f"NQ{i}" for i in range(count) if part == "175"]
    m = Model(part, series, " ".join([*(f"D{i}" for i in range(count)), "CLK CLR", *outs]))
    m.read(**{f"D{i}": f"x{i}" for i in range(count)}, CLK="ck", CLR="/rs")
    for i in range(count):
        m.logic("DFLOP", [f"x{i}", "0", "ck", "0", "rs"], q=f"o{i}")
        m.write(f"Q{i}", f"o{i}", m.delays[0])
        if part == "175":
            m.write(f"NQ{i}", f"o{i}", m.delays[0], inverted=True)
    return m


def monostable(part: str, series: Series) -> Model:
    """A pulse of Factor*R*C, longer with every new trigger. R from RC to VCC, C from RC to ground.

    123: starts when A falls, or B or CLR rises. 423: not with CLR. 221: like the 123, but a new
    trigger during the pulse does nothing. Others: starts when A rises or B falls."""
    factor = {"123": 0.45, "423": 0.45, "221": 0.7, "4538": 0.7, "4098": 0.5}[part]
    m = Model(part, series, "A B CLR RC Q NQ")
    m.lines[0] += f" Factor={factor}"
    delay = m.delays[0]
    m.read(B="b1", CLR="run", A="/a1" if part in ("123", "221", "423") else "a1")
    if part == "423":
        m.logic("AND", ["a1", "b1"], q="go")
    elif part in ("123", "221"):
        m.logic("AND", ["a1", "b1", "run"], q="go")
    else:
        m.logic("BUF", ["b1"], nq="b2")
        m.logic("OR", ["a1", "b2"], q="go")
    m.later("go", "go1", 1)
    m.logic("BUF", ["run"], nq="rs")
    m.add(".param top={VCC*(1-0.95*exp(-Factor))} bottom={0.05*VCC}")
    m.logic("BUF", ["RC"], nq="empty", more="Ref={bottom}")
    m.logic("BUF", ["RC"], q="full", more="Ref={top}")
    m.logic("OR", ["rs", "empty"], q="stop")
    m.logic("DFLOP", ["one", "0", "go1", "0", "stop"], q="dis", nq="ndis")
    if part != "221":
        m.add("Vone one 0 1")
    m.add("Bdis RC 0 I=V(RC)*V(dis)/5")
    m.add("Rrc RC 0 1G")
    m.logic("AND", ["full", "ndis"], q="over")
    m.logic("OR", ["over", "rs"], q="end1")
    m.logic("AND", ["dis", "run"], q="set1")
    m.logic("SRFLOP", ["set1", "end1"], q="out1", nq="one" if part == "221" else "0")
    m.write("Q", "out1", delay)
    m.write("NQ", "out1", delay, inverted=True)
    return m


def priority_encoder(part: str, series: Series) -> Model:
    """148: all pins active low, 4532: active high. The highest number wins."""
    low = part == "148"
    m = Model(part, series, " ".join([*(f"D{i}" for i in range(8)), "EI A0 A1 A2 GS EO"]))
    sign = "/" if low else ""
    m.read(EI=f"{sign}en", **{f"D{i}": f"{sign}x{i}" for i in range(8)})
    number, group, cascade = m.delays
    for i in (2, 4, 5, 6):
        m.logic("BUF", [f"x{i}"], nq=f"y{i}")
    m.logic("OR", ["x4", "x5", "x6", "x7"], q="c2")
    m.logic("OR", ["x0", "x1", "x2", "x3", "c2"], q="any", nq="none")
    m.logic("OR", ["x2", "x3"], q="w1")
    m.logic("AND", ["w1", "y4", "y5"], q="w2")
    m.logic("OR", ["w2", "x6", "x7"], q="c1")
    m.logic("AND", ["x1", "y2", "y4", "y6"], q="u1")
    m.logic("AND", ["x3", "y4", "y6"], q="u2")
    m.logic("AND", ["x5", "y6"], q="u3")
    m.logic("OR", ["u1", "u2", "u3", "x7"], q="c0")
    for net, pin, delay in (("c0", "A0", number), ("c1", "A1", number), ("c2", "A2", number),
                            ("any", "GS", group), ("none", "EO", cascade)):
        m.logic("AND", ["en", net], more=m.level(delay), **{"nq" if low else "q": pin})
    return m


def decoder_16(part: str, series: Series) -> Model:
    """154: the selected output is low, G1 and G2 are active low. 4514: high, with a latch.
    4515: low, with a latch."""
    outs = [f"Y{i}" for i in range(16)]
    m = Model(part, series, "A B C D " + ("G1 G2 " if part == "154" else "LE INH ") + " ".join(outs))
    m.read(**{pin: f"x{i}" for i, pin in enumerate("ABCD")},
           **({"G1": "/e1", "G2": "/e2"} if part == "154" else {"LE": "op", "INH": "/en"}))
    if part == "154":
        m.logic("AND", ["e1", "e2"], q="en")
    for i in range(4):
        if part != "154":
            latch(m, f"x{i}", "op", f"s{i}")
        else:
            m.logic("BUF", [f"x{i}"], q=f"s{i}")
        m.logic("BUF", [f"s{i}"], nq=f"n{i}")
    for n, out in enumerate(outs):
        term = [f"{'s' if n >> i & 1 else 'n'}{i}" for i in range(4)]
        m.logic("AND", ["en", *term], more=m.level(m.delays[0]),
                **{"q" if part == "4514" else "nq": out})
    return m


def up_down(m: Model, decimal: bool, enable: str) -> None:
    """Four flip-flops q0 to q3 with the clock ck, load l (at once), clear rs.

    Nets uw (up) and dw (down)."""
    for i in range(4):
        m.logic("BUF", [f"x{i}"], nq=f"y{i}")
        m.logic("AND", ["l", f"x{i}", "nrs"], q=f"p{i}")
        m.logic("AND", ["l", f"y{i}"], q=f"v{i}")
        m.logic("OR", [f"v{i}", "rs"], q=f"r{i}")
    if decimal:
        m.logic("OR", ["q2", "q3"], q="z23")
        m.logic("OR", ["q1", "z23"], q="z123")
        m.logic("AND", ["uw", "q0", "nq3"], q="g1")
        m.logic("AND", ["dw", "nq0", "z123"], q="h1")
        m.logic("AND", ["uw", "q0", "q1"], q="g2")
        m.logic("AND", ["dw", "nq0", "nq1", "z23"], q="h2")
        m.logic("AND", ["uw", "q0", "q1", "q2"], q="j3")
        m.logic("AND", ["uw", "q0", "q3"], q="k3")
        m.logic("OR", ["j3", "k3"], q="g3")
        m.logic("AND", ["dw", "nq0", "nq1", "nq2"], q="h3")
        m.logic("AND", ["uw", "q0", "q3"], q="top")
    else:
        for i in range(1, 4):
            m.logic("AND", ["uw", *[f"q{k}" for k in range(i)]], q=f"g{i}")
            m.logic("AND", ["dw", *[f"nq{k}" for k in range(i)]], q=f"h{i}")
        m.logic("AND", ["uw", "q0", "q1", "q2", "q3"], q="top")
    m.logic("AND", ["dw", "nq0", "nq1", "nq2", "nq3"], q="zero")
    m.logic("OR", ["top", "zero"], q="end1")
    m.logic("BUF", [enable], q="t0")
    for i in range(4):
        if i:
            m.logic("OR", [f"g{i}", f"h{i}"], q=f"w{i}")
            m.logic("AND", [f"w{i}", enable], q=f"t{i}")
        m.logic("XOR", [f"q{i}", f"t{i}"], q=f"d{i}")
        m.logic("DFLOP", [f"d{i}", "0", "ck", f"p{i}", f"r{i}"], q=f"q{i}", nq=f"nq{i}")
        m.write(f"Q{'ABCD'[i]}", f"q{i}", m.delays[0])


def up_down_counter(part: str, series: Series) -> Model:
    data = {pin: f"x{i}" for i, pin in enumerate("ABCD")}
    if series is CD:
        m = Model(part, series, "CLK CI UD PE R A B C D QA QB QC QD CO")
        m.read(CLK="ck", CI="/en", UD="uw", PE="l", R="rs", **data)
        m.logic("BUF", ["uw"], nq="dw")
        m.logic("BUF", ["rs"], nq="nrs")
        up_down(m, part == "4510", "en")
        m.logic("AND", ["en", "end1"], nq="CO", more=m.level(m.delays[1]))
    elif part == "193":
        m = Model(part, series, "UP DOWN CLR LOAD A B C D QA QB QC QD CO BO")
        m.read(UP="cu", DOWN="cd", CLR="rs", LOAD="/l", **data)
        m.logic("BUF", ["rs"], nq="nrs")
        m.logic("BUF", ["cu"], nq="ncu")
        m.logic("BUF", ["cd"], nq="ncd")
        m.logic("SRFLOP", ["ncu", "ncd"], q="uw", nq="dw")      # the clock that was low last
        m.logic("AND", ["cu", "cd"], q="ck")
        m.add("Vone one 0 1")
        up_down(m, False, "one")
        m.logic("AND", ["q0", "q1", "q2", "q3", "ncu"], nq="CO", more=m.level(m.delays[1]))
        m.logic("AND", ["nq0", "nq1", "nq2", "nq3", "ncd"], nq="BO", more=m.level(m.delays[1]))
    else:
        m = Model(part, series, "CLK CTEN DU LOAD A B C D QA QB QC QD MAX RCO")
        m.read(CLK="ck", CTEN="/en", DU="dw", LOAD="/l", **data)
        m.logic("BUF", ["dw"], nq="uw")
        m.add("Vrs rs 0 0")
        m.add("Vnrs nrs 0 1")
        up_down(m, part == "190", "en")
        m.logic("BUF", ["ck"], nq="nck")
        m.write("MAX", "end1", m.delays[1])
        m.logic("AND", ["end1", "nck", "en"], nq="RCO", more=m.level(m.delays[2]))
    return m


def shift_194(part: str, series: Series) -> Model:
    """S1 S0: 00 holds, 01 shifts from A to D, 10 from D to A, 11 loads."""
    m = Model(part, series, "CLK CLR S0 S1 SR SL A B C D QA QB QC QD")
    m.read(CLK="ck", CLR="/rs", S0="a1", S1="b1", SR="q0", SL="q5",
           **{pin: f"x{i}" for i, pin in enumerate("ABCD", 1)})
    m.logic("BUF", ["a1"], nq="a2")
    m.logic("BUF", ["b1"], nq="b2")
    for i in range(1, 5):
        m.logic("AND", ["a2", "b2", f"q{i}"], q=f"g{i}")
        m.logic("AND", ["a1", "b2", f"q{i - 1}"], q=f"h{i}")
        m.logic("AND", ["a2", "b1", f"q{i + 1}"], q=f"j{i}")
        m.logic("AND", ["a1", "b1", f"x{i}"], q=f"k{i}")
        m.logic("OR", [f"g{i}", f"h{i}", f"j{i}", f"k{i}"], q=f"d{i}")
        m.logic("DFLOP", [f"d{i}", "0", "ck", "0", "rs"], q=f"q{i}")
        m.write(f"Q{'ABCD'[i - 1]}", f"q{i}", m.delays[0])
    return m


def shift_4021(part: str, series: Series) -> Model:
    ins = [f"P{i}" for i in range(1, 9)]
    m = Model(part, series, "SER CLK PS " + " ".join(ins) + " Q6 Q7 Q8")
    m.read(SER="s0", CLK="ck", PS="l", **{pin: f"x{i}" for i, pin in enumerate(ins)})
    for i in range(8):
        m.logic("BUF", [f"x{i}"], nq=f"y{i}")
        m.logic("AND", ["l", f"x{i}"], q=f"u{i}")
        m.logic("AND", ["l", f"y{i}"], q=f"v{i}")
        m.logic("DFLOP", [f"s{i}", "0", "ck", f"u{i}", f"v{i}"], q=f"s{i + 1}")
    for i in (6, 7, 8):
        m.write(f"Q{i}", f"s{i}", m.delays[0])
    return m


def tristate_multiplexer(part: str, series: Series) -> Model:
    count, select = {"251": (8, "ABC"), "253": (4, "AB")}.get(part, (2, "S"))
    ins = ["A", "B"] if count == 2 else [f"D{i}" for i in range(count)]
    m = Model(part, series, " ".join([*ins, *select, "OE", "Y"]) + (" W" if part == "251" else ""))
    _, data, enable = m.delays
    m.read(**{pin: f"i{n}" for n, pin in enumerate(ins)}, OE="/e1")
    m.logic("BUF", ["e1"], q="en", more=f"Td={{{enable - 2:g}*k}} Trise={{2*k}}")
    for n, term in enumerate(selected(m, select, count)):
        m.logic("AND", [f"i{n}", *term], q=f"a{n}")
    if count == 8:
        m.logic("OR", [f"a{n}" for n in range(4)], q="o1")
        m.logic("OR", [*[f"a{n}" for n in range(4, 8)], "o1"], q="o2", nq="o3")
        m.write_tristate("W", "o3", "en", data)
    else:
        m.logic("OR", [f"a{n}" for n in range(count)], **{"nq" if part == "258" else "q": "o2"})
    m.write_tristate("Y", "o2", "en", data)
    return m


def parity(part: str, series: Series) -> Model:
    m = Model(part, series, "A B C D E F G H I EVEN ODD")
    m.read(**{pin: f"x{i}" for i, pin in enumerate("ABCDEFGHI")})
    m.logic("BUF", ["x0"], q="p0")
    for i in range(1, 9):
        m.logic("XOR", [f"p{i - 1}", f"x{i}"], q=f"p{i}")
    m.write("ODD", "p8", m.delays[0])
    m.write("EVEN", "p8", m.delays[0], inverted=True)
    return m


def equal_8(part: str, series: Series) -> Model:
    m = Model(part, series, " ".join([*(f"P{i}" for i in range(8)), *(f"Q{i}" for i in range(8)),
                                      "G EQ"]))
    m.read(G="/en", **{f"P{i}": f"x{i}" for i in range(8)}, **{f"Q{i}": f"y{i}" for i in range(8)})
    for i in range(8):
        m.logic("XOR", [f"x{i}", f"y{i}"], q=f"d{i}")
    m.logic("OR", [f"d{i}" for i in range(4)], nq="s1")
    m.logic("OR", [f"d{i}" for i in range(4, 8)], nq="s2")
    m.logic("AND", ["en", "s1", "s2"], nq="EQ", more=m.level(m.delays[0]))
    return m


def latches_4042(part: str, series: Series) -> Model:
    """Open while CLK has the level of POL."""
    m = Model(part, series, "D0 D1 D2 D3 CLK POL Q0 Q1 Q2 Q3 NQ0 NQ1 NQ2 NQ3")
    m.read(CLK="c1", POL="c2", **{f"D{i}": f"x{i}" for i in range(4)})
    m.logic("XOR", ["c1", "c2"], nq="op")
    for i in range(4):
        latch(m, f"x{i}", "op", f"o{i}")
        m.write(f"Q{i}", f"o{i}", m.delays[0])
        m.write(f"NQ{i}", f"o{i}", m.delays[0], inverted=True)
    return m


def sr_latch(part: str, series: Series) -> Model:
    """4043: inputs active high, S wins. 4044: active low, R wins."""
    m = Model(part, series, "S R EN Q")
    data, enable = m.delays
    sign = "/" if part == "4044" else ""
    m.read(S=f"{sign}s1", R=f"{sign}r1", EN="e1")
    m.logic("BUF", ["e1"], q="on", more=f"Td={{{enable - 20:g}*k}} Trise={{20*k}}")
    m.logic("BUF", ["r1" if sign else "s1"], nq="no")
    m.logic("AND", ["s1", "no"] if sign else ["s1"], q="s2")
    m.logic("AND", ["r1"] if sign else ["r1", "no"], q="r2")
    m.logic("SRFLOP", ["s2", "r2"], q="o1")
    m.write_tristate("Q", "o1", "on", data)
    return m


def switch_16(part: str, series: Series) -> Model:
    m = Model(part, series, "X " + " ".join(f"X{i}" for i in range(16)) + " A B C D INH")
    m.read(INH="/on")
    for n, term in enumerate(selected(m, "ABCD", 16, "s")):
        m.logic("AND", ["on", *term], q=f"g{n}", more=f"Td={{{m.delays[0] - 5:g}*k}} Trise={{10*k}}")
        conduct(m, f"{n}", f"X{n}", "X", f"g{n}")
    m.add("Rx X 0 1G")
    return m


BUILDERS = {**dict.fromkeys(GATES, gate), **dict.fromkeys(OPEN_DRAIN, open_drain),
            "14": schmitt, "132": schmitt, "17": schmitt,
            **dict.fromkeys(("125", "126", "244", "240", "367", "368", "4503"), tristate),
            "74": d_flipflop,
            "112": jk_flipflop, "164": shift_164, "165": shift_165, "595": shift_595,
            "594": shift_595, "166": shift_166, "597": shift_597, "377": register_377,
            "173": register_173, "259": latch_259, "237": decoder_237, "147": encoder_147,
            "80": flipflop_80, **dict.fromkeys(("90", "93", "390"), two_part_counter),
            **dict.fromkeys(("151", "153", "157", "158"), multiplexer),
            **dict.fromkeys(("138", "139", "238"), decoder), "4051": analog_switch,
            **dict.fromkeys(("161", "163"), counter), "4017": decade_counter,
            **dict.fromkeys(("393", "4040"), ripple_counter), "283": adder,
            "4093": schmitt, "40106": schmitt, "4013": cd_flipflop, "4027": cd_flipflop,
            "4015": shift_4015, "4094": shift_4094, "4020": ripple_counter,
            "4060": oscillator_counter, "4028": cd_decoder, "4518": dual_counter,
            "4520": dual_counter, "4511": segments, "4543": segments, "4052": analog_switch,
            "4053": analog_switch, "4066": single_switch, "42": cd_decoder, "85": comparator,
            "245": transceiver, "640": transceiver, "541": buffer_541, "540": buffer_541,
            **dict.fromkeys(("273", "373", "374", "573", "574", "533", "534", "563", "564"), octal),
            "4068": and_8, "73": jk_more, "107": jk_more, "109": jk_more, "174": d_flipflops,
            "175": d_flipflops,
            **dict.fromkeys(("123", "221", "423", "4538", "4098"), monostable), "148": priority_encoder,
            "4532": priority_encoder, "154": decoder_16, "4514": decoder_16, "4515": decoder_16,
            "4555": decoder,
            **dict.fromkeys(("190", "191", "193", "4510", "4516"), up_down_counter),
            "194": shift_194, "4021": shift_4021, "251": tristate_multiplexer,
            "257": tristate_multiplexer, "253": tristate_multiplexer,
            "258": tristate_multiplexer, "280": parity, "688": equal_8, "4022": decade_counter,
            "4024": ripple_counter, "4042": latches_4042, "4043": sr_latch, "4044": sr_latch,
            "4067": switch_16}


def libraries() -> dict[Path, str]:
    """{file: its text}"""
    hc = [BUILDERS[part](part, series).text() + "\n" for part in sorted(HC.delays, key=int)
          for series in (HC, HCT) if part in series.delays]
    cd = [BUILDERS[part](part, CD).text() + "\n" for part in sorted(CD.delays, key=int)]
    fast = [BUILDERS[part](part, series).text() + "\n" for series in FAST
            for part in sorted(series.delays, key=int)]
    # the pulse of these is 1.0·R·C, not 0.45·R·C
    fast = [re.sub(r"(Factor)=0\.\d+", r"\1=1", text, count=1)
            if text.startswith((".subckt 74AHC", ".subckt 74LV")) else text for text in fast]
    return {FOLDER / "74fast.lib": "\n".join([FAST_HEADER, *fast]),
            FOLDER / "74hc.lib": "\n".join([HEADER, *hc]),
            FOLDER / "cd4000.lib": "\n".join([CD_HEADER, *cd])}


if __name__ == "__main__":
    for path, content in libraries().items():
        path.write_text(content, encoding="utf-8", newline="\n")
        print(path)
