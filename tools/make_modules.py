# ruff: noqa: E501 - the tables are easier to read with one part in a line
"""Writes modules.lib: power supply controllers and modules, GaN and digital transistors, arrays and IGBT modules.

Each part is set from a few typical values, which stand in the tables below. Run it after a change:
python tools/make_modules.py
"""

from pathlib import Path

LIB = Path(__file__).parents[1] / "src/simplespice/library/modules.lib"

# transistors with resistors, in kilohm: in series with the base, from base to emitter (0: none), then the names of the NPN and the PNP
_PAIRS = {"114E": (10, 10), "124E": (22, 22), "144E": (47, 47), "143E": (4.7, 4.7), "123E": (2.2, 2.2), "143Z": (4.7, 47), "114Y": (10, 47), "123J": (2.2, 47), "113Z": (1, 10), "144W": (47, 22),
          "114T": (10, 0), "143T": (4.7, 0), "115E": (100, 100), "143X": (4.7, 10), "124X": (22, 47)}
_MUN = {11: (10, 10), 12: (22, 22), 13: (47, 47), 14: (10, 47), 15: (10, 0), 16: (4.7, 0), 30: (1, 1), 31: (2.2, 2.2), 32: (4.7, 4.7), 33: (4.7, 47), 34: (22, 47), 35: (2.2, 47)}
_BCR = {"BCR108": "BCR158", "BCR112": "BCR162", "BCR116": "BCR166", "BCR133": "BCR183", "BCR135": "BCR185", "BCR141": "BCR191", "BCR142": "BCR192", "BCR148": "BCR198"}
_BCRR = ((2.2, 47), (4.7, 4.7), (4.7, 47), (10, 10), (10, 47), (22, 22), (22, 47), (47, 47))
_RN = ((4.7, 4.7), (10, 10), (22, 22), (47, 47), (2.2, 47), (4.7, 47))
DIGITAL = {"DIGNPN": ("N", 10, 10), "DIGPNP": ("P", 10, 10)}
for _k, _v in _PAIRS.items():
    for _a, _b in (("DTC", "DTA"), ("PDTC", "PDTA")):
        DIGITAL[_a + _k], DIGITAL[_b + _k] = ("N", *_v), ("P", *_v)
for _k, _v in _MUN.items():
    DIGITAL[f"MUN52{_k}"], DIGITAL[f"MUN51{_k}"] = ("N", *_v), ("P", *_v)
for (_a, _b), _v in zip(_BCR.items(), _BCRR, strict=True):
    DIGITAL[_a], DIGITAL[_b] = ("N", *_v), ("P", *_v)
for _k, _v in enumerate(_RN, 1):
    DIGITAL[f"RN140{_k}"], DIGITAL[f"RN240{_k}"] = ("N", *_v), ("P", *_v)

# gallium nitride: V, A, ohms, V to start, nC, pF at the output, gate voltage, 1 with a silicon MOSFET in series
GAN = {
    "EPC2001C": (100, 36, .0056, 1.4, 7.5, 430, 5, 0), "EPC2007C": (100, 6, .024, 1.4, 1.6, 110, 5, 0), "EPC2010C": (200, 22, .018, 1.4, 3.7, 240, 5, 0), "EPC2012C": (200, 5, .07, 1.4, 1, 64, 5, 0),
    "EPC2014C": (40, 10, .012, 1.4, 2, 150, 5, 0), "EPC2015C": (40, 53, .0032, 1.4, 8.7, 710, 5, 0), "EPC2016C": (100, 18, .012, 1.4, 3.4, 210, 5, 0), "EPC2019": (200, 8.5, .036, 1.4, 1.8, 110, 5, 0),
    "EPC2022": (100, 90, .0024, 1.4, 13.2, 840, 5, 0), "EPC2034C": (200, 48, .006, 1.4, 11, 640, 5, 0), "EPC2045": (100, 16, .0056, 1.4, 5.9, 250, 5, 0), "EPC2302": (100, 101, .0014, 1.3, 18, 1000, 5, 0),
    "GS61004B": (100, 38, .016, 1.7, 3.3, 110, 6, 0), "GS61008P": (100, 90, .007, 1.7, 8, 250, 6, 0), "GS66502B": (650, 7.5, .2, 1.7, 1.6, 17, 6, 0), "GS66504B": (650, 15, .1, 1.7, 3.3, 33, 6, 0),
    "GS66508B": (650, 30, .05, 1.7, 6.1, 65, 6, 0), "GS66516B": (650, 60, .025, 1.7, 14.2, 126, 6, 0), "IGLD60R190D1": (600, 10, .14, 1.2, 3.2, 28, 4, 0), "IGOT60R070D1": (600, 31, .055, 1.2, 5.8, 72, 4, 0),
    "INN650D150A": (650, 10, .11, 1.7, 2.3, 24, 6, 0), "INN650D080BS": (650, 18, .06, 1.7, 4, 42, 6, 0), "TPH3206PS": (600, 17, .15, 2.1, 6.2, 44, 8, 1), "TP65H035G4WS": (650, 46, .035, 4, 22, 150, 10, 1),
    "TP65H050WS": (650, 34, .05, 4, 16, 110, 10, 1), "TP65H070G4PS": (650, 29, .072, 4, 9, 70, 10, 1),
}
# transistors in one case: the models, with their pins in the order C B E (or D G S)
ARRAYS = {
    "BC846BS": ("BC846B", "BC846B"), "BC847BS": ("BC847B", "BC847B"), "BC856BS": ("BC856B", "BC856B"), "BC857BS": ("BC857B", "BC857B"), "BC847BPN": ("BC847B", "BC857B"), "BC846BPN": ("BC846B", "BC856B"),
    "MBT3904DW1": ("MMBT3904", "MMBT3904"), "MBT3906DW1": ("MMBT3906", "MMBT3906"), "MBT3946DW1": ("MMBT3904", "MMBT3906"), "DMMT3904W": ("MMBT3904", "MMBT3904"), "DMMT3906W": ("MMBT3906", "MMBT3906"),
    "2N7002DW": ("2N7002", "2N7002"), "BSS138DW": ("BSS138", "BSS138"), "BSS84DW": ("BSS84", "BSS84"), "BSS8402DW": ("2N7002", "BSS84"),
    "PUMH11": ("DTC114E", "DTC114E"), "PUMH1": ("DTC124E", "DTC124E"), "PUMH2": ("DTC144E", "DTC144E"), "PUMH9": ("DTC114Y", "DTC114Y"), "PUMD3": ("DTC114E", "DTA114E"), "PUMD9": ("DTC114Y", "DTA114Y"), "PUMD2": ("DTC124E", "DTA124E"),
    "MPQ2222": ("2N2222A",) * 4, "MPQ2907": ("2N2907A",) * 4, "MPQ3904": ("2N3904",) * 4, "MPQ3906": ("2N3906",) * 4,
    "MAT12": ("LOWN", "LOWN"), "SSM2212": ("LOWN", "LOWN"), "LM394": ("LOWN", "LOWN"), "SSM2220": ("LOWP", "LOWP"), "THAT300": ("THATN",) * 4, "THAT320": ("THATP",) * 4, "THAT340": ("THATN", "THATN", "THATP", "THATP"),
}
# pulse width controllers like the UC3842: V to start, V to stop, 1 for half of the time at most
PWM = {}
for _n, _v in {2: (16, 10, 0), 3: (8.4, 7.6, 0), 4: (16, 10, 1), 5: (8.4, 7.6, 1)}.items():
    for _p in ("UC184", "UC284", "TL284", "TL384", "KA384"):
        PWM[f"{_p}{_n}"] = _v
PWM |= {"UCC28C40": (7, 6.6, 0), "UCC28C41": (7, 6.6, 1), "UCC28C42": (14.5, 9, 0), "UCC28C43": (8.4, 7.6, 0), "UCC28C44": (14.5, 9, 1), "UCC28C45": (8.4, 7.6, 1)}
# controllers for mains supplies: kHz, V at CS, V to start, V to stop, A of the driver, V at FB for the full current
OFFCTRL = {"NCP1200_40": (40, 1, 11.4, 9.8, .25, 3.3), "NCP1200_60": (60, 1, 11.4, 9.8, .25, 3.3), "NCP1200_100": (100, 1, 11.4, 9.8, .25, 3.3), "NCP1203_60": (60, 1, 12.8, 7.8, .25, 3),
           "NCP1203_100": (100, 1, 12.8, 7.8, .25, 3), "OB2263": (67, .8, 15.8, 9, .3, 3.4), "FAN6862": (65, .8, 16, 8.5, .3, 4)}
# converters with the switch for the mains inside: kHz, ohms, A, V, V to start, V to stop, V at FB for the full current (0: a current into FB makes it less)
OFFLINE = {"VIPER12A": (60, 27, .4, 730, 14.5, 8, 0), "VIPER22A": (60, 15, .7, 730, 14.5, 8, 0), "FSDM0265R": (67, 5, 1.5, 650, 12, 8, 2.5), "FSQ0365": (67, 3.5, 1.5, 650, 12, 8, 2.5),
           "FSDM0365R": (67, 3.6, 2.15, 650, 12, 8, 2.5), "KA5M0365R": (67, 3.6, 2.15, 650, 15, 10, 2.5), "ICE3B0365J": (67, 6.45, 1.6, 650, 18, 10.5, 4), "VIPER53": (100, .9, 2, 620, 11.5, 8.4, 4.35)}
# converters that leave out pulses: kHz, ohms, A, uA at EN or FB, 1: a current into FB stops it, 0: a current out of EN
TINY = {"TNY264": (132, 28, .25, 240, 0), "TNY266": (132, 14, .35, 240, 0), "TNY267": (132, 7.8, .45, 240, 0), "TNY268": (132, 5.2, .55, 240, 0), "TNY274": (132, 28, .25, 115, 0), "TNY275": (132, 19, .275, 115, 0), "TNY276": (132, 14, .35, 115, 0),
        "TNY277": (132, 7.8, .45, 115, 0), "TNY278": (132, 5.2, .55, 115, 0), "TNY279": (132, 3.9, .65, 115, 0), "TNY280": (132, 2.6, .75, 115, 0), "LNK304": (66, 24, .257, 49, 1), "LNK305": (66, 12, .375, 49, 1), "LNK306": (66, 7, .482, 49, 1),
        "LNK362": (132, 48, .14, 30, 1), "LNK363": (132, 29, .21, 30, 1), "LNK364": (132, 24, .25, 30, 1)}
# three pins: ohms, A
TOP = {"TOP221": (31, .25), "TOP222": (15.6, .5), "TOP223": (7.8, 1), "TOP224": (5.2, 1.5), "TOP225": (3.9, 2), "TOP226": (3.1, 2.5), "TOP227": (2.6, 3)}
# controllers for a sine shaped mains current: factor, V at CS at most, V to start, V to stop, V of ZCD high and low, A
PFC = {"L6561": (.6, 1.8, 12, 9.5, 2.1, 1.6, .4), "L6562": (.6, 1.7, 12, 9.5, 2.1, 1.6, .6), "L6562A": (.38, 1.08, 12.5, 10, 1.4, .7, .6), "MC33262": (.65, 1.5, 13, 8, 1.6, 1.4, .5), "FAN7527B": (.6, 1.8, 11.5, 8.5, 1.8, 1.5, .5)}

# modules with three pins: V, A, V in from, to, efficiency
POINT = {"R78E3V3_0A5": (3.3, .5, 6, 28, .86), "R78E5V0_0A5": (5, .5, 7, 28, .9), "R78E12_0A5": (12, .5, 15, 28, .95), "R78B3V3_1A": (3.3, 1, 6.5, 32, .86), "R78B5V0_1A": (5, 1, 6.5, 32, .91), "R78B12_1A": (12, 1, 15, 32, .95),
         "TSR_1_2412": (1.2, 1, 4.75, 36, .74), "TSR_1_2418": (1.8, 1, 4.75, 36, .82), "TSR_1_2425": (2.5, 1, 4.75, 36, .87), "TSR_1_2433": (3.3, 1, 4.75, 36, .91), "TSR_1_2450": (5, 1, 6.5, 36, .94), "TSR_1_24120": (12, 1, 15, 36, .95),
         "K7803_500": (3.3, .5, 4.75, 36, .86), "K7805_500": (5, .5, 6.5, 36, .9), "K7812_500": (12, .5, 15, 36, .94), "K7805_1000": (5, 1, 8, 36, .92), "OKI78SR3V3": (3.3, 1.5, 7, 36, .87), "OKI78SR5": (5, 1.5, 7, 36, .905), "OKI78SR12": (12, 1, 15, 36, .935)}
# insulated modules: V out, V in, A, efficiency, kV, V in from, to for a regulated one (0: it follows the input)
ISO = {}
for _i, _o in ((3.3, 3.3), (5, 3.3), (5, 5), (5, 9), (5, 12), (5, 15), (12, 5), (12, 12), (12, 15), (24, 5), (24, 12), (24, 15)):
    ISO[f"B{_i:04.1f}".replace(".0", "").replace("03.3", "03") + f"{int(_o):02d}S_1W"] = (_o, _i, round(1 / _o, 3), .78, 1.5, 0, 0)
ISO |= {"NME0505S": (5, 5, .2, .74, 1, 0, 0), "NME0512S": (12, 5, .083, .78, 1, 0, 0), "NME1205S": (5, 12, .2, .74, 1, 0, 0), "MEE1S0505": (5, 5, .2, .82, 1, 0, 0), "MEE1S1205": (5, 12, .2, .82, 1, 0, 0),
        "TMA0505S": (5, 5, .2, .71, 1, 0, 0), "TMA0512S": (12, 5, .08, .78, 1, 0, 0), "TMA1205S": (5, 12, .2, .71, 1, 0, 0), "TMA1212S": (12, 12, .08, .78, 1, 0, 0), "RB0505S": (5, 5, .2, .75, 1, 0, 0),
        "TEL3_0511": (5, 5, .6, .77, 1.5, 4.5, 9), "TEL3_1211": (5, 12, .6, .8, 1.5, 9, 18), "TEL3_1212": (12, 12, .25, .83, 1.5, 9, 18), "TEL3_2411": (5, 24, .6, .8, 1.5, 18, 36), "TEL3_2412": (12, 24, .25, .83, 1.5, 18, 36),
        "URB2405S_6W": (5, 24, 1.2, .83, 1.5, 9, 36), "URB2412S_6W": (12, 24, .5, .87, 1.5, 9, 36), "URB4805S_6W": (5, 48, 1.2, .83, 1.5, 18, 75), "URB4812S_6W": (12, 48, .5, .87, 1.5, 18, 75)}
# with a positive and a negative output: V, V in, A for each
DUAL = {"A0505S_1W": (5, 5, .1), "A0509S_1W": (9, 5, .056), "A0512S_1W": (12, 5, .042), "A0515S_1W": (15, 5, .033), "A1205S_1W": (5, 12, .1), "A1212S_1W": (12, 12, .042), "A1215S_1W": (15, 12, .033), "A2412S_1W": (12, 24, .042), "A2415S_1W": (15, 24, .033)}
# from the mains: V, A, efficiency
MAINS = {"HLK_PM01": (5, .6, .7), "HLK_PM03": (3.3, .9, .66), "HLK_PM09": (9, .33, .74), "HLK_PM12": (12, .25, .75), "HLK_PM24": (24, .125, .76), "HLK_5M05": (5, 1, .75), "HLK_5M12": (12, .42, .78), "HLK_5M24": (24, .21, .79),
         "HLK_10M05": (5, 2, .78), "HLK_10M12": (12, .83, .81), "HLK_10M24": (24, .42, .82), "HLK_20M05": (5, 3, .8), "HLK_20M12": (12, 1.6, .84), "HLK_20M24": (24, .83, .85),
         "IRM_03_5": (5, .6, .71), "IRM_03_12": (12, .25, .76), "IRM_05_5": (5, 1, .74), "IRM_05_12": (12, .42, .78), "IRM_05_24": (24, .23, .79), "IRM_10_5": (5, 2, .77), "IRM_10_12": (12, .85, .82), "IRM_10_24": (24, .42, .84),
         "IRM_20_5": (5, 4, .81), "IRM_20_12": (12, 1.8, .84), "IRM_20_24": (24, .9, .86)}

# IGBT modules, half bridge: the IGBT of the library and how many of them, V, A
IGBTS = {"BSM50GB120": ("IKW40N120H3", 1.25, 1200, 50), "BSM75GB120": ("IKW40N120H3", 1.9, 1200, 75), "FF100R12": ("IKW40N120H3", 2.5, 1200, 100), "FF150R12": ("IKW40N120H3", 3.75, 1200, 150), "FF200R12": ("IKW40N120H3", 5, 1200, 200), "FF300R12": ("IKW40N120H3", 7.5, 1200, 300),
         "SKM50GB12": ("IKW40N120H3", 1.25, 1200, 50), "SKM100GB12": ("IKW40N120H3", 2.5, 1200, 100), "SKM200GB12": ("IKW40N120H3", 5, 1200, 200), "CM100DY24": ("IKW40N120H3", 2.5, 1200, 100), "CM200DY24": ("IKW40N120H3", 5, 1200, 200)}
# three half bridges with their driver: IGBT, share of it, V, A, 1 for inputs that are active low
IPM = {"IKCM15F60GA": ("IKW20N60H3", .75, 600, 15, 0), "FSBB15CH60": ("IKW20N60H3", .75, 600, 15, 0), "FSBB20CH60": ("IKW20N60H3", 1, 600, 20, 0), "FSBB30CH60": ("IKW30N60H3", 1, 600, 30, 0), "IRAMS10UP60": ("IKW20N60H3", .5, 600, 10, 1),
       "STGIPN3H60": ("IKW20N60H3", .15, 600, 3, 0)}
# bridge rectifiers: V, A; and those for three phases
BRIDGES = {f"KBU{a}{c}": (v, a) for a in (4, 6, 8) for c, v in (("D", 200), ("G", 400), ("J", 600), ("K", 800), ("M", 1000))} | {"KBU1010": (1000, 10), "KBU1510": (1000, 15), "KBU2510": (1000, 25)}
BRIDGES3 = {"VUO26_12NO8": (1200, 30), "VUO36_16NO8": (1600, 35), "VUO52_16NO1": (1600, 55), "36MT160": (1600, 35), "SKBPC3510": (1000, 35), "SKBPC3516": (1600, 35), "SKD30_16A1": (1600, 30), "26MT120": (1200, 25)}

# references with two pins: V, smallest A, ohms, ppm per degree, largest A
SHUNTS = {"LM329": (6.9, .6e-3, .8, 50, 15e-3), "LM399": (6.95, .5e-3, .5, .5, 10e-3), "TL4050_2V0": (2.048, 60e-6, .3, 20, 15e-3), "TL4050_2V5": (2.5, 60e-6, .3, 20, 15e-3), "TL4050_4V1": (4.096, 68e-6, .5, 20, 15e-3),
          "TL4050_5V0": (5, 74e-6, .5, 20, 15e-3), "TL4050_10V": (10, 100e-6, 1, 20, 15e-3)}
# references with three pins: V, largest V in, V that they need, A for itself, ppm per degree, largest A
SERIES = {}
for _n, _volts, _v in (("MAX6126_{}", (2.048, 2.5, 3, 4.096, 5), (12.6, .2, .38e-3, .5, 10e-3)), ("LM4128_{}", (1.8, 2.048, 2.5, 3, 3.3, 4.096), (5.5, .2, 60e-6, 50, 20e-3)), ("REF32{}", (1.25, 2.048, 2.5, 3, 3.3, 4.096), (5.5, .11, 100e-6, 4, 10e-3)),
                       ("ISL21009_{}", (1.25, 2.5, 4.096, 5), (16.5, .5, 95e-6, 3, 7e-3)), ("MAX6070_{}", (1.25, 2.5, 3, 3.3, 4.096, 5), (5.5, .1, 150e-6, 2, 10e-3)), ("MAX63{}", (2.5, 4.096, 5), (36, 2.5, 1.8e-3, .5, 15e-3))):
    for _o in _volts:
        _w = {"MAX63{}": {2.5: "25", 4.096: "41", 5: "50"}.get(_o), "REF32{}": {1.25: "12", 2.048: "20", 2.5: "25", 3: "30", 3.3: "33", 4.096: "40"}.get(_o)}.get(_n) or f"{_o:.2f}".replace(".", "V").rstrip("0")
        SERIES[_n.format(_w + "0" if _w.endswith("V") else _w)] = (_o, *_v)
SERIES |= {"REF102": (10, 36, 1.4, 1.4e-3, 2.5, 10e-3), "AD588_10V": (10, 36, 3, 6e-3, 1.5, 10e-3), "AD584_10V": (10, 30, 2.5, .75e-3, 15, 10e-3), "AD584_7V5": (7.5, 30, 2.5, .75e-3, 15, 10e-3), "AD584_5V": (5, 30, 2.5, .75e-3, 15, 10e-3), "AD584_2V5": (2.5, 30, 2.5, .75e-3, 15, 10e-3)}
ADJUST = {"KA431": 2.495, "AZ431": 2.5, "TS431": 1.24, "ZR431": 2.5}

# Hall sensors: mV for each mT at 5 V; switches: mT that switch on and off
HALL = {"A1301": 25, "A1302": 13, "A1324": 50, "A1325": 31.25, "A1326": 25, "AH3503": 13, "UGN3503": 13}
HALLSW = {"OH3144E": (12, 9), "OH44E": (16, 12), "SS441A": (9, 7), "TLE4905L": (13, 11), "TLE4935L": (15, -15), "A3141": (10, 5), "SS460S": (11, -11), "AH3144": (12, 9)}
SOURCES = {"TD62783A": (.5, 1.8, 50), "UDN2981A": (.5, 1.7, 50), "TBD62783A": (.5, 0, 50)}
# ohms at the input, and 1 for a Zener diode of 7 V in front of them
DRIVERS = {"ULN2804A": ("10.5k", 0), "ULN2801A": ("1", 0), "ULN2802A": ("10.5k", 1), "ULN2805A": ("1.05k", 0)}
DMOS = ("TBD62003A", "TBD62083A")
# whole chips, out of one output each: how many outputs
WHOLE = {"ULN2801A": 8, "ULN2802A": 8, "ULN2803A": 8, "ULN2804A": 8, "ULN2805A": 8, "TBD62083A": 8, "ULN2002A": 7, "ULN2003A": 7,
         "ULN2004A": 7, "ULN2003LV": 7, "TBD62003A": 7, "TD62783A": 8, "UDN2981A": 8, "TBD62783A": 8}

PAIRS = """.model LOWN NPN(Is=3e-13 Bf=600 Vaf=200 Ikf=50m Ise=1e-14 Ne=1.5 Rb=28 Re=0.3 Rc=10 Cje=40p Cjc=25p Tf=700p)
.model LOWP PNP(Is=2e-13 Bf=165 Vaf=150 Ikf=50m Rb=28 Re=0.3 Rc=10 Cje=40p Cjc=35p Tf=800p)
.model THATN NPN(Is=8e-14 Bf=100 Vaf=130 Ikf=80m Rb=30 Re=0.5 Rc=5 Cje=12p Cjc=5p Tf=440p)
.model THATP PNP(Is=6e-14 Bf=75 Vaf=70 Ikf=50m Rb=25 Re=0.5 Rc=8 Cje=12p Cjc=7p Tf=480p)"""

GENERAL = """* Modules for SimpleSpice, written by tools/make_modules.py. Do not change this file by hand.
*
* Made from typical values, most of them from memory and not from the datasheets.
"""

CIRCUITS = """* --- transistors
.subckt SSP_DIGNPN c b e params: R1=10k R2=10k
Rs b bi {R1}
Rp bi e {R2}
Q1 c bi e QN
.model QN NPN(Is=2e-14 Bf=250 Vaf=80 Ikf=80m Rb=20 Rc=1 Re=0.3 Cje=8p Cjc=3p Tf=500p Tr=60n)
.ends
.subckt SSP_DIGPNP c b e params: R1=10k R2=10k
Rs b bi {R1}
Rp bi e {R2}
Q1 c bi e QP
.model QP PNP(Is=2e-14 Bf=250 Vaf=60 Ikf=80m Rb=20 Rc=1 Re=0.3 Cje=8p Cjc=4p Tf=600p Tr=80n)
.ends
.subckt SSP_GANFET d g s params: Vth=1.4 Ron=10m Kp=30 Cgs=500p Cgd=5p Cds=200p Si=0
* it also conducts backwards, when the gate is above the drain. With Si there is the diode of a silicon MOSFET
M1 di gi s s MG
Rd d di {0.4*Ron}
Rg g gi 1
Cgs gi s {Cgs}
Cgd gi di {Cgd}
Cds di s {Cds}
Rz g s 10Meg
D1 s d DB
.model MG NMOS(Level=1 Vto={Vth} Kp={Kp} Lambda=0.001 Is=1e-60)
.model DB D(Is={Si>0.5?1e-9:1e-60} N=1.3 Rs={0.5*Ron})
.ends
* --- power supply controllers
.subckt SSP_CYCLE ok i th run params: F=65k Dmax=0.75
* RUN begins with each period and ends when I is above TH, both in volts
Vck ck 0 PULSE(0 1 2u 10n 10n {0.05/F} {1/F})
Vmx mx 0 PULSE(0 1 {2u+Dmax/F} 10n 10n {0.05/F} {1/F})
Bgo go 0 V=(V(th)>1m && V(ok)>0.5)?1:0
Bd di 0 V=max(V(i)-V(th),-1)
A1 di 0 0 0 0 0 over 0 SCHMITT Vt=0 Vh=1m Td=80n
A2 run 0 0 0 0 0 r1 0 BUF Td=250n
A3 over r1 run 0 0 0 trip 0 AND Td=5n
Bn nok 0 V=V(ok)>0.5?0:1
A4 trip mx nok 0 0 0 clr 0 OR Td=2n
A5 go 0 ck 0 clr 0 run 0 DFLOP Td=5n
.ends
.subckt SSP_HVSW drain source run i params: Ron=10 Ilim=1 Vbr=650
Rg run g 1k
Cg g 0 150p
S1 drain m g 0 SX
.model SX SW(Vt=0.5 Vh=-0.3 Ron={Ron} Roff=100Meg)
Vm m source 0
Bi i 0 V=I(Vm)
D1 source drain DB
.model DB D(Is=1e-10 N=1.2 Rs=2 Bv={1.1*Vbr})
* not too fast, and damped: ngspice gives up at a sharper edge on a coil without losses
C1 drain source 50p
R2 drain y 200
C2 y source 50p
.ends
.subckt SSP_OFFLINE drain source fb vdd params: F=65k Ron=10 Ilim=1 Vbr=650 Von=12 Voff=8 Vfb=2.5 Cur=0
X1 vdd source ok SSP_UVLO Von={Von} Voff={Voff}
* from the drain until it starts, then VDD needs its own supply
Bs drain vdd I=(1-V(ok))*1m*tanh(max(V(drain,vdd)-20,0)/10)
Bq vdd source I=(0.02m+2m*V(ok))*tanh(max(V(vdd,source),0))
Bfb source fb I={0.5m*(1-Cur)}*V(ok)*tanh(max({1.3*Vfb+0.1}-V(fb,source),0)*5)
Rfb fb source {1Meg*(1-Cur)+1.2k*Cur}
Cfb fb source 20p
Bth th 0 V={Ilim}*min(max({1-Cur}*(V(fb,source)-0.5)/{abs(Vfb-0.5)+1m}+{Cur}*(1-V(fb,source)/1.08),0),1)*V(ok)
X2 ok i th run SSP_CYCLE F={F} Dmax=0.72
X3 drain source run i SSP_HVSW Ron={Ron} Ilim={Ilim} Vbr={Vbr}
.ends
.subckt SSP_TINY drain source en bp params: F=132k Ron=10 Ilim=0.4 Ien=115u Into=0
* a period without a pulse while the current at EN or FB is above IEN
X1 bp source ok SSP_UVLO Von=5.7 Voff=4.8
Bs drain bp I=3m*tanh(max(5.8-V(bp,source),0)*20)*tanh(max(V(drain,bp)-3,0)/5)*(1-V(run))
Bq bp source I=0.25m*V(ok)*tanh(max(V(bp,source),0))
Dz source bp DZ
.model DZ D(Is=1e-14 Bv=6.3 Ibv=1m Rs=5)
Bv x source V={1.3+0.35*Into}*V(ok)
Vx x y 0
Bl y en I={(1-2*Into)*1.6*Ien}*tanh(max({1-2*Into}*V(y,en),0)*20)
Ce en source 5p
Re en source 10Meg
Bth th 0 V=({1-2*Into}*I(Vx))<{Ien}?{Ilim}:0
X2 ok i th run SSP_CYCLE F={F} Dmax=0.65
X3 drain source run i SSP_HVSW Ron={Ron} Ilim={Ilim} Vbr=700
.ends
.subckt SSP_TOP drain control source params: Ron=5 Ilim=1
* the more current into CONTROL, the shorter the pulse: 67 % at 2 mA, 2 % at 6 mA
X1 control source ok SSP_UVLO Von=5.7 Voff=4.7
Bs drain control I=(1-V(ok))*2m*tanh(max(V(drain,control)-10,0)/10)
Bq control source I=1.2m*V(ok)+0.1m*tanh(max(V(control,source),0))
Bz control x I=V(ok)*max(V(control,source)-5.7,0)/15
Vz x source 0
Bf f 0 V=min(max(0.67-160*(I(Vz)-0.7m),0.017),0.67)
Rf f d 10k
Cf d 0 2.2n
Vsaw saw 0 PULSE(0 1 2u 9.8u 0.1u 10n 10u)
Bth th 0 V=V(saw)>V(d)?1u:{Ilim}
Bt t2 0 V=max(V(th),0)+1.1m
Bi2 i2 0 V=V(i)+(V(saw)>V(d)?1:0)
X2 ok i2 t2 run SSP_CYCLE F=100k Dmax=0.67
X3 drain source run i SSP_HVSW Ron={Ron} Ilim={Ilim} Vbr=700
.ends
.subckt SSP_OFFCTRL fb cs gnd drv vcc hv params: F=65k Vcs=1 Von=12 Voff=8 Idrv=0.25 Vfb=3
X1 vcc gnd ok SSP_UVLO Von={Von} Voff={Voff}
Bs hv vcc I=(1-V(ok))*4m*tanh(max(V(hv,vcc)-20,0)/10)
Bq vcc gnd I=(0.02m+1m*V(ok))*tanh(max(V(vcc,gnd),0))
Bfb gnd fb I=0.4m*V(ok)*tanh(max({1.4*Vfb}-V(fb,gnd),0)*5)
Rfb fb gnd 1Meg
Cfb fb gnd 20p
Rcs cs gnd 1Meg
Bth th 0 V={Vcs}*min(max((V(fb,gnd)-0.3)/{Vfb-0.3},0),1)*V(ok)
Bi i 0 V=V(cs,gnd)
X2 ok i th run SSP_CYCLE F={F} Dmax=0.78
A1 run 0 0 0 0 0 x 0 BUF Trise=20n
X3 x vcc drv gnd SSP_DRIVE Isrc={Idrv} Isnk={2*Idrv} Roh={4/Idrv} Rol={2/Idrv}
.ends
.subckt SSP_PFC inv comp mult cs zcd gnd gd vcc params: K=0.6 Vcl=1.7 Von=12 Voff=9.5 Vzh=2.1 Vzl=1.6 Idrv=0.6
X1 vcc gnd ok SSP_UVLO Von={Von} Voff={Voff}
Bq vcc gnd I=(0.05m+3m*V(ok))*tanh(max(V(vcc,gnd),0))
Bp vp gnd V=7*V(ok)
Rp vp gnd 1Meg
Br r gnd V=2.5*V(ok)
X2 r inv vp gnd comp SSP_OPAMP Aol=5k GBW=1Meg SR=1Meg Ib=0.1u Iq=0 Hi=1.2 Lo=2.2 Isrc=4m Isnk=4m Ro=100
Rm mult gnd 1Meg
Rc cs gnd 1Meg
Rz zcd gnd 100k
Dz1 zcd zh DZ
Vzh zh gnd 5
Dz2 gnd zcd DZ
.model DZ D(Is=1e-12 Rs=20)
Bth th 0 V=min({K}*max(V(comp,gnd)-2.5,0)*max(V(mult,gnd),0),{Vcl})
* it starts when the coil is empty, or 130 us after the last pulse
Bz z 0 V=V(zcd,gnd)
A1 z 0 0 0 0 nz 0 0 SCHMITT Vt={(Vzh+Vzl)/2} Vh={(Vzh-Vzl)/2}
Bt 0 t I=u(time-1p)*(V(run)>0.5?-1m*V(t):1u*V(ok))
Ct t 0 130p
Rt t 0 1G
A2 t 0 0 0 0 0 late 0 SCHMITT Vt=0.9 Vh=0.1
* only the moment when ZCD falls
A8 nz 0 0 0 0 old 0 0 BUF Td=300n
A9 nz old 0 0 0 0 fell 0 AND
A3 fell late 0 0 0 0 go 0 OR Td=300n
Bd di 0 V=max(V(cs,gnd)-V(th)-5m,-1)
A4 di 0 0 0 0 0 over 0 SCHMITT Vt=0 Vh=1m Td=200n
Bn nok 0 V=V(ok)>0.5?0:1
A5 over nok 0 0 0 0 clr 0 OR Td=2n
Vone one 0 1
A6 one 0 go 0 clr 0 run 0 DFLOP Td=5n
A7 run 0 0 0 0 0 x 0 BUF Trise=20n
X3 x vcc gd gnd SSP_DRIVE Isrc={Idrv} Isnk={Idrv} Roh={4/Idrv} Rol={2/Idrv}
.ends
* --- modules, as averages without their switching
.subckt SSP_DCDC ip in op on params: Vo=5 Vi=5 Io=0.2 Eff=0.8 Reg=1 Vmin=4.5 Iq=5m
Bon e 0 V=(0.5+0.5*tanh((V(ip,in)-{0.93*Vmin})*{60/Vmin}))*({Reg}+(1-{Reg})*V(ip,in)/{Vi}*1.1)
Rs e s 1k
Cs s 0 1u
Bo x o I=min(max({Vo}*V(s)-V(o,on),0)/{(0.005*Reg+0.1*(1-Reg))*Vo/Io},{1.5*Io})
Vx x on 0
C1 o on {20u*Io}
Ro o op {0.002*Vo/Io}
Rl op on {2000*Vo/Io}
Bi ip in I=({Vo}*max(-I(Vx),0)*{1/Eff-Iq*Vi/(Vo*Io)}/max(V(ip,in),0.3*{Vi})+{Iq})*tanh(max(V(ip,in),0)*2)
Rg on in 10G
Cg on in 30p
.ends
.subckt DCDCMODULE ip in op on params: Vo=5 Vi=5 Io=0.2
X1 ip in op on SSP_DCDC Vo={Vo} Vi={Vi} Io={Io} Eff=0.8 Reg=1 Vmin={0.5*Vi} Iq={0.05*Vo*Io/Vi}
.ends
.subckt MAINSMODULE l n op on params: Vo=5 Io=1
X1 l n op on SSP_MAINS Vo={Vo} Io={Io} Eff=0.8
.ends
.subckt SSP_MAINS l n op on params: Vo=5 Io=0.6 Eff=0.7
R1 l a {3/(Vo*Io)+1}
D1 a p DM
D2 n p DM
D3 m a DM
D4 m n DM
.model DM D(Is=1e-9 N=1.8 Rs=0.1 Bv=1000)
C1 p m {2u*Vo*Io+2u}
X1 p m op on SSP_DCDC Vo={Vo} Vi=300 Io={Io} Eff={Eff} Vmin=80 Iq=0.3m
Rb p m 2Meg
.ends
* --- drivers
.subckt SSP_SOURCEDRV in vs out gnd params: Vd=1.8 Ilim=0.5
Rin in gnd 20k
A1 in gnd 0 0 0 0 h 0 SCHMITT Vt=1.7 Vh=0.1 Trise=100n
Bo vs out I=V(h)*{3*Ilim}*tanh(max(V(vs,out)-{0.8*Vd},0)/{3*(0.2*Vd*1+0.7*(Vd<0.1?1:0))})
D1 gnd out DC
.model DC D(Is=1e-12 N=1.3 Rs=0.5)
Rz vs gnd 10Meg
.ends
.subckt SSP_DMOSDRV in out com gnd
Rin in gnd 100k
Bx x 0 V=0.5+0.5*tanh((V(in,gnd)-1.7)*5)
Rx x y 10k
Cx y 0 10p
Bo out gnd I=V(y)*0.6*tanh(V(out,gnd)/0.85)
D1 out com DC
D2 gnd out DC
.model DC D(Is=1e-12 N=1.3 Rs=0.5)
.ends
* --- sensors
.subckt SSP_HALLSW vcc out gnd b params: Field=0 On=10 Off=6
Rb b 0 100Meg
Bq vcc gnd I=4m*tanh(max(V(vcc,gnd),0))
Bh h 0 V=({Field}+V(b))*tanh(max(V(vcc,gnd)-2,0)*5)
Bc c 0 V=0.5+0.5*tanh(120*((V(h)-{(On+Off)/2})/{(On-Off)/2}+2*(V(m)-0.5)))
Rm c m 1k
Cm m 0 1n
Bo out gnd I=50m*tanh(V(out,gnd)*2.5)*(0.5+0.5*tanh(20*(V(m)-0.5)))
Co out gnd 20p
Ro out gnd 100Meg
.ends
.subckt SSP_HALLLIN vcc out gnd params: Field=0 S=13
Bq vcc gnd I=7m*tanh(max(V(vcc,gnd),0))
Bi i 0 V=min(max(V(vcc,gnd)*(0.5+{S/5000}*{Field}),0.2),max(V(vcc,gnd)-0.2,0.2))*tanh(max(V(vcc,gnd)-2,0)*5)
Ri i f 1k
Ci f 0 8n
Bo o gnd V=V(f)
Ro o out 2
.ends
.subckt ZMCT103C p1 p2 s1 s2
* 5 A become 5 mA, with a resistor between S1 and S2
Vp p1 a 0
Rp a b 0.2m
E1 b p2 VALUE={V(x,s2)/1000}
Bs s2 x I=I(Vp)/1000
Lm x s2 20
Rs x s1 110
Rg p2 s2 1T
.ends
.subckt ZMPT101B p1 p2 s1 s2
* 2 mA become 2 mA, with a resistor in series with P1 that sets the current
Rp p1 a 130
Vp a b 0
E1 b p2 VALUE={V(x,s2)}
Bs s2 x I=I(Vp)
Lm x s2 25
Rs x s1 130
Rg p2 s2 1T
.ends
* --- everyday parts
.subckt ENCODER a b c params: Speed=10
* SPEED is the number of steps in a second, negative backwards. C is the common contact
Ba a c I=V(a,c)*(sin(6.2831853*{Speed}*time)>0?0.1:1n)
Bb b c I=V(b,c)*(sin(6.2831853*{Speed}*time-1.5707963)>0?0.1:1n)
.ends
.subckt THERMOSTAT a b params: Topen=80
* a switch of two metals that opens at TOPEN. It has the temperature of the circuit
Bs a b I=V(a,b)*(temper<{Topen}?50:1n)
.ends
.subckt RN8 com r1 r2 r3 r4 r5 r6 r7 r8 params: R=10k
R1 com r1 {R}
R2 com r2 {R}
R3 com r3 {R}
R4 com r4 {R}
R5 com r5 {R}
R6 com r6 {R}
R7 com r7 {R}
R8 com r8 {R}
.ends
.subckt RN4 a1 a2 a3 a4 b1 b2 b3 b4 params: R=10k
R1 a1 b1 {R}
R2 a2 b2 {R}
R3 a3 b3 {R}
R4 a4 b4 {R}
.ends
.subckt SSP_BRIDGE3 l1 l2 l3 p n params: Vr=1600 If=30
* without stored charge: three ideal phases that take over from each other would make it ring
D1 l1 p DB
D2 l2 p DB
D3 l3 p DB
D4 n l1 DB
D5 n l2 DB
D6 n l3 DB
.model DB D(Is={If/exp((1.0-0.1)/(1.8*0.02585))} N=1.8 Rs={0.1/If} Bv={Vr*1.2} Ibv=10u Cjo={10p*If})
.ends
"""


def g(value):
    return f"{value:.5g}"


def gan(volts, amps, ohms, start, charge, output, gate, cascode):
    """The gate takes the charge at its voltage, a quarter of it while the drain falls."""
    lead = ohms * 0.4
    return (f"Vth={start} Ron={g(ohms)} Kp={g(1 / ((ohms - lead) * (gate - start)))} Cgs={g(.72e-9 * charge / gate)} Cgd={g(.25e-9 * charge / (.5 * volts + gate))} "
            f"Cds={g(output * 1e-12)} Si={cascode}")


def model_line(name):
    """The line of a transistor in the other files: a part only brings the models along that it has inside."""
    for file in (PAIRS, *(f.read_text(encoding="utf-8") for f in sorted(LIB.parent.glob("*.lib")) if f != LIB)):
        for line in file.splitlines():
            if line.lower().startswith(f".model {name.lower()} "):
                return line
    raise ValueError(name)


def pins(name):
    """The pins of an array, in the order of its models."""
    fets = ARRAYS[name][0][:2] in ("2N", "BS") and ARRAYS[name][0] in ("2N7002", "BSS138", "BSS84")
    return " ".join(f"{p}{k}" for k in range(1, len(ARRAYS[name]) + 1) for p in ("dgs" if fets else "cbe"))


def text():
    out = [GENERAL + CIRCUITS + "*"]

    def sub(name, nodes, body, params=""):
        out.append(f".subckt {name} {nodes}{' params: ' + params if params else ''}\n{body}\n.ends")
    for n, (kind, r1, r2) in DIGITAL.items():
        args = "R1={R1} R2={R2}" if n.startswith("DIG") else f"R1={r1}k R2={f'{r2}k' if r2 else '100Meg'}"
        sub(n, "c b e", f"X1 c b e SSP_DIG{kind}{'PN' if kind == 'N' else 'NP'} {args}", "R1=10k R2=10k" if n.startswith("DIG") else "")
    for n, values in GAN.items():
        sub(n, "d g s", f"X1 d g s SSP_GANFET {gan(*values)}")
    for n, models in ARRAYS.items():
        names, lines = pins(n).split(), []
        for k, m in enumerate(models):
            a = " ".join(names[3 * k:3 * k + 3])
            lines.append(f"X{k + 1} {a} {m}" if m.startswith("DT") else f"M{k + 1} {a} {a.split()[2]} {m}" if names[0] == "d1" else f"Q{k + 1} {a} {m}")
        sub(n, " ".join(names), "\n".join(lines + [model_line(m) for m in dict.fromkeys(models) if not m.startswith("DT")]))
    for n, m in (("BCV61", "BC847B"), ("BCV62", "BC857B")):
        # C2 and the two bases are joined: the current out of C2 flows in C1 too
        sub(n, "c1 c2b e1 e2", f"Q1 c1 c2b e1 {m}\nQ2 c2b c2b e2 {m}\n{model_line(m)}")
    for n in ("LM3046", "CA3086"):
        nodes = "c1 b1 e1 b2 c2 b3 c3 e3 b4 c4 e4 b5 c5 e5"
        sub(n, nodes, f"X1 {nodes} CA3046")
    for n, (a, b, half) in PWM.items():
        sub(n, "comp vfb cs rtct gnd out vcc vref", f"X1 comp vfb cs rtct gnd out vcc vref SSP_UC384X Von={a} Voff={b} Half={half}")
    for n, (khz, cs, a, b, amps, fb) in OFFCTRL.items():
        sub(n, "fb cs gnd drv vcc hv", f"X1 fb cs gnd drv vcc hv SSP_OFFCTRL F={khz}k Vcs={cs} Von={a} Voff={b} Idrv={amps} Vfb={fb}")
    for n, (khz, ohms, amps, volts, a, b, fb) in OFFLINE.items():
        sub(n, "drain source fb vdd", f"X1 drain source fb vdd SSP_OFFLINE F={khz}k Ron={ohms} Ilim={amps} Vbr={volts} Von={a} Voff={b} Vfb={fb} Cur={0 if fb else 1}")
    for n, (khz, ohms, amps, ua, into) in TINY.items():
        sub(n, "drain source en bp", f"X1 drain source en bp SSP_TINY F={khz}k Ron={ohms} Ilim={amps} Ien={ua}u Into={into}")
    for n, (ohms, amps) in TOP.items():
        sub(n, "drain control source", f"X1 drain control source SSP_TOP Ron={ohms} Ilim={amps}")
    for n, (k, cl, a, b, zh, zl, amps) in PFC.items():
        sub(n, "inv comp mult cs zcd gnd gd vcc", f"X1 inv comp mult cs zcd gnd gd vcc SSP_PFC K={k} Vcl={cl} Von={a} Voff={b} Vzh={zh} Vzl={zl} Idrv={amps}")
    for n, (vo, io, low, _, eff) in POINT.items():
        sub(n, "in gnd out", f"X1 in gnd out gnd SSP_DCDC Vo={vo} Vi=12 Io={io} Eff={eff} Vmin={low} Iq=2m")
    for n, (vo, vi, io, eff, _, low, _) in ISO.items():
        sub(n, "ip in op on", f"X1 ip in op on SSP_DCDC Vo={vo} Vi={vi} Io={io} Eff={eff} Reg={1 if low else 0} Vmin={low or g(.6 * vi)} Iq={g(.1 * vo * io / vi)}")
    for n, (vo, vi, io) in DUAL.items():
        args = f"SSP_DCDC Vo={vo} Vi={vi} Io={io} Eff=0.78 Reg=0 Vmin={g(.6 * vi)} Iq={g(.1 * vo * io / vi)}"
        sub(n, "ip in op com on", f"X1 ip in op com {args}\nX2 ip in com on {args}")
    for n, (vo, io, eff) in MAINS.items():
        sub(n, "l n op on", f"X1 l n op on SSP_MAINS Vo={vo} Io={io} Eff={eff}")
    for n, (model, many, *_) in IGBTS.items():
        sub(n, "p mid n g1 e1 g2 e2", f"X1 p g1 mid {model} m={many}\nX2 mid g2 n {model} m={many}\nR1 e1 mid 1m\nR2 e2 n 1m")
    for n, (model, many, _, _, inv) in IPM.items():
        rows = [f"Xh{k} hin{k} vcc com h{k} SSP_IN3 Inv={inv}\nXl{k} lin{k} vcc com l{k} SSP_IN3 Inv={inv}\n"
                f"Xd{k} h{k} l{k} vcc com vb{k} a{k} vs{k} b{k} SSP_HALF Ton=400n Toff=400n Isrc=0.25 Isnk=0.5 Roh=40 Rol=20 Von=11 Voff=10 Vonb=10.5 Voffb=10\n"
                f"Ra{k} a{k} ga{k} 47\nRd{k} b{k} gb{k} 47\nXa{k} p ga{k} vs{k} {model} m={many}\nXb{k} vs{k} gb{k} n {model} m={many}\nDb{k} vcc d{k} DX\nRb{k} d{k} vb{k} 20" for k in (1, 2, 3)]
        sub(n, "hin1 hin2 hin3 lin1 lin2 lin3 vcc com p vb1 vs1 vb2 vs2 vb3 vs3 n", "\n".join(rows) + "\n.model DX D(Is=1e-12 N=1.3 Rs=1 Bv=700)")
    for n, (volts, amps) in BRIDGES.items():
        sub(n, "ac1 ac2 p n", f"X1 ac1 ac2 p n BRIDGE Vf=1.0 If={amps} Vr={volts}")
    for n, (volts, amps) in BRIDGES3.items():
        sub(n, "l1 l2 l3 p n", f"X1 l1 l2 l3 p n SSP_BRIDGE3 Vr={volts} If={amps}")
    for n, (volts, low, ohms, drift, _) in SHUNTS.items():
        sub(n, "a k", f"X1 a k SSP_SHUNT Vr={volts} It={g(low * 2)} Rz={ohms} Iq={g(low * .8)} Tc={drift}u")
    for n, (volts, _, drop, quiet, drift, amps) in SERIES.items():
        sub(n, "in gnd out", f"X1 in gnd out SSP_LDO Vo={volts} Iq={g(quiet)} Ilim={g(2.5 * amps)} Vfl={g(.5 * drop if drop > 1 else 0)} Vs={g(drop * (.5 if drop > 1 else 1))} Rl=0.05 Tc={g(drift * 1e-6)} Rr=1e-5")
    for n, volts in ADJUST.items():
        sub(n, "k a ref", f"X1 k a ref SSP_TL431 Vr={volts} Gm=5 Ir={'1u' if volts < 2 else '2u'} Iq=0.3m Vs={g(.65 * volts)} Ilim=150m")
    for n, mv in HALL.items():
        sub(n, "vcc out gnd", f"X1 vcc out gnd SSP_HALLLIN Field={{Field}} S={mv}", "Field=0")
    for n, (on, off) in HALLSW.items():
        sub(n, "vcc out gnd b", f"X1 vcc out gnd b SSP_HALLSW Field={{Field}} On={on} Off={off}", "Field=0")
    for n, (amps, drop, _) in SOURCES.items():
        sub(n, "in vs out gnd", f"X1 in vs out gnd SSP_SOURCEDRV Vd={drop} Ilim={amps}")
    for n, (ohms, zener) in DRIVERS.items():
        start = f"Dz iz in DZ\nRb iz b {ohms}\n.model DZ D(Is=1e-14 Bv=7 Ibv=0.1m)" if zener else f"Rb in b {ohms}"
        sub(n, "in out com gnd", f"{start}\nQ1 out b x QD 0.3\nQ2 out x gnd QD\nR1 b x 7.2k\nR2 x gnd 3k\nD1 out com DC\nD2 gnd out DC\n"
            ".model QD NPN(Is=2e-14 Bf=110 Vaf=100 Ikf=1 Rc=0.8 Re=0.95 Cje=30p Cjc=15p Tf=2n Tr=100n)\n.model DC D(Is=1e-12 N=1.3 Rs=1.5)")
    for n in DMOS:
        sub(n, "in out com gnd", "X1 in out com gnd SSP_DMOSDRV")
    for n, many in WHOLE.items():
        source, ends = n in SOURCES, range(1, many + 1)
        nodes = [*(f"in{k}" for k in ends), *(f"out{k}" for k in ends), "vs" if source else "com", "gnd"]
        rows = [f"X{k} in{k} vs out{k} gnd {n}" if source else f"X{k} in{k} out{k} com gnd {n}" for k in ends]
        sub(f"{n}_{many}CH", " ".join(nodes), "\n".join(rows))
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    LIB.write_text(text(), encoding="utf-8", newline="\n")
