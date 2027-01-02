# ruff: noqa: E501 - the tables are easier to read with one part in a line
"""Writes ics.lib: gate drivers, power switches, regulators, op-amps, comparators and function chips.

Each part is set from a few typical values, which stand in the tables below. Run it after a change:
python tools/make_ics.py
"""

import math
from pathlib import Path

LIB = Path(__file__).parents[1] / "src/simplespice/library/ics.lib"

# drivers for one MOSFET: A on, A off, ns on, ns off, supply, V to start, inverts, package
GATES = {
    "TC4420": (6, 6, 55, 55, 4.5, 18, 3.5, 0), "TC4429": (6, 6, 55, 55, 4.5, 18, 3.5, 1), "TC4422": (9, 9, 30, 33, 4.5, 18, 3.5, 0),
    "TC4421": (9, 9, 30, 33, 4.5, 18, 3.5, 1), "TC4431": (1.5, 1.5, 62, 78, 4.5, 30, 4, 1), "TC4432": (1.5, 1.5, 62, 78, 4.5, 30, 4, 0),
    "MCP1401": (.5, .5, 35, 35, 4.5, 18, 3.5, 1), "MCP1402": (.5, .5, 35, 35, 4.5, 18, 3.5, 0), "MCP1406": (6, 6, 40, 40, 4.5, 18, 3.5, 1),
    "MCP1407": (6, 6, 40, 40, 4.5, 18, 3.5, 0), "MCP1415": (1.5, 1.5, 41, 48, 4.5, 18, 3.5, 1), "MCP1416": (1.5, 1.5, 41, 48, 4.5, 18, 3.5, 0),
    "MIC4420": (6, 6, 18, 48, 4.5, 18, 3.5, 0), "MIC4429": (6, 6, 18, 48, 4.5, 18, 3.5, 1), "MIC4423": (3, 3, 33, 38, 4.5, 18, 3.5, 1),
    "MIC4424": (3, 3, 33, 38, 4.5, 18, 3.5, 0), "MIC4426": (1.5, 1.5, 20, 30, 4.5, 18, 3.5, 1), "MIC4427": (1.5, 1.5, 20, 30, 4.5, 18, 3.5, 0),
    "MAX4420": (6, 6, 40, 40, 4.5, 18, 3.5, 0), "MAX4429": (6, 6, 40, 40, 4.5, 18, 3.5, 1), "MAX4426": (1.5, 1.5, 20, 30, 4.5, 18, 3.5, 1),
    "MAX4427": (1.5, 1.5, 20, 30, 4.5, 18, 3.5, 0), "IXDN609": (9, 9, 40, 42, 4.5, 35, 4, 0), "IXDI609": (9, 9, 40, 42, 4.5, 35, 4, 1),
    "IXDN614": (14, 14, 50, 50, 4.5, 35, 4, 0), "IXDI614": (14, 14, 50, 50, 4.5, 35, 4, 1), "IXDN604": (4, 4, 29, 35, 4.5, 35, 4, 0),
    "2EDN7524": (5, 5, 19, 19, 4.5, 20, 4.2, 0), "EL7104": (4, 4, 18, 18, 4.5, 16, 3.5, 0),
}
# half bridges with two inputs: A on, A off, ns on, ns off, V of the bridge, supply, V to start and stop
HALVES = {
    "IR2106": (.2, .35, 220, 200, 600, 10, 20, 8.9, 8.2), "IR2112": (.25, .5, 125, 105, 600, 10, 20, 8.6, 8.2), "IR2113": (2.5, 2.5, 120, 94, 600, 10, 20, 8.6, 8.2),
    "IR2181": (1.9, 2.3, 180, 220, 600, 10, 20, 8.9, 8.2), "IR2213": (2, 2.5, 280, 225, 1200, 12, 20, 10.2, 9.3), "IRS2001": (.29, .6, 160, 150, 200, 10, 20, 8.9, 8.2),
    "IRS2101": (.29, .6, 160, 150, 600, 10, 20, 8.9, 8.2), "IRS2110": (2.5, 2.5, 130, 120, 500, 10, 20, 8.6, 8.2), "IRS2113": (2.5, 2.5, 130, 120, 600, 10, 20, 8.6, 8.2),
    "IRS2181": (1.9, 2.3, 180, 220, 600, 10, 20, 8.9, 8.2), "IRS2186": (4, 4, 170, 170, 600, 10, 20, 8.9, 8.2), "IRS21867": (4, 4, 170, 170, 600, 10, 20, 6, 5.5),
    "L6385": (.4, .65, 110, 105, 600, 10, 17, 9.6, 8.3), "L6386": (.4, .65, 110, 110, 600, 12, 17, 11.9, 10), "L6387": (.4, .65, 110, 105, 600, 7, 17, 6, 5.5),
    "L6388": (.4, .65, 225, 160, 600, 10, 17, 9.6, 8.3), "L6491": (4, 4, 85, 85, 600, 10, 20, 9.3, 8.7), "FAN7382": (.35, .65, 170, 200, 600, 10, 20, 8.9, 8.2),
    "FAN7392": (3, 3, 130, 150, 600, 10, 20, 8.8, 8.4), "NCP5106A": (.25, .5, 100, 100, 600, 10, 20, 8.9, 8.2), "NCP5181": (1.4, 2.2, 100, 100, 600, 10, 20, 8.9, 8.2),
    "NCP5183": (4.3, 4.3, 120, 120, 600, 9, 18, 8.8, 8.3), "MIC4604": (1, 1, 39, 20, 85, 5.5, 16, 4.8, 4.3), "DGD2106": (.29, .6, 220, 200, 600, 10, 20, 8.9, 8.2),
    "DGD2110": (2.5, 2.5, 130, 120, 500, 10, 20, 8.6, 8.2), "2EDL05N06": (.36, .7, 300, 300, 600, 10, 20, 9.1, 8.3),
}
# half bridges with one input and a pin that switches off, from that input: A on, A off, ns until a MOSFET is on and off, V, supply, start, stop
SINGLES = {
    "IR2109": (.12, .25, 750, 200, 600, 10, 20, 8.9, 8.2), "IR2184": (1.9, 2.3, 680, 270, 600, 10, 20, 8.9, 8.2), "IRS2004": (.29, .6, 680, 150, 200, 10, 20, 8.9, 8.2),
    "IRS2104": (.29, .6, 680, 150, 600, 10, 20, 8.9, 8.2), "IRS2109": (.29, .6, 750, 200, 600, 10, 20, 8.9, 8.2), "IRS2184": (1.9, 2.3, 680, 270, 600, 10, 20, 8.9, 8.2),
    "NCP5104": (.25, .5, 620, 100, 600, 10, 20, 8.9, 8.2), "DGD2104": (.29, .6, 680, 150, 600, 10, 20, 8.9, 8.2), "EG2104": (1, 1.5, 680, 150, 600, 10, 20, 8.9, 8.2),
}
# one MOSFET at the high side: the same, then 1 for an inverted input
HIGHS = {"IR2117": (.2, .42, 125, 105, 600, 10, 20, 8.6, 8.2, 0), "IR2118": (.2, .42, 125, 105, 600, 10, 20, 8.6, 8.2, 1),
         "IRS2117": (.29, .6, 140, 140, 600, 10, 20, 8.6, 8.2, 0), "IRS2118": (.29, .6, 140, 140, 600, 10, 20, 8.6, 8.2, 1),
         "FAN7371": (4, 4, 150, 150, 600, 10, 20, 9.2, 8.6, 0)}
# three half bridges: the same, with 1 for inputs that are active low
THREES = {"IR2130": (.25, .5, 675, 425, 600, 10, 20, 8.6, 8.2, 1), "IR2136": (.2, .35, 425, 400, 600, 10, 20, 8.9, 8.2, 1),
          "FAN7388": (.35, .65, 130, 150, 600, 10, 20, 8.9, 8.2, 0), "FD6288": (1.5, 1.8, 300, 100, 250, 5, 20, 4.2, 4, 0)}
# insulated drivers: outputs, A on, A off, ns, supply of the output from, to, V to start, kV
ISODRV = {
    "UCC21540": (2, 4, 6, 33, 9.2, 25, 8.5, 5.7), "UCC21521": (2, 4, 6, 19, 9.2, 25, 8.5, 5.7), "UCC20520": (2, 4, 6, 19, 9.2, 25, 8.5, 5.7), "SI8233": (2, 4, 4, 30, 9.5, 24, 8.6, 5),
    "SI8235": (2, 4, 4, 30, 9.5, 24, 8.6, 5), "ADUM4223": (2, 4, 4, 43, 7.6, 18, 6.9, 5), "ADUM3223": (2, 4, 4, 43, 7.6, 18, 6.9, 3),
    "UCC5350": (1, 5, 5, 65, 13.2, 33, 12, 5), "UCC5310": (1, 2.4, 1.1, 60, 13.2, 33, 12, 3), "SI8271": (1, 4, 4, 60, 9.5, 30, 8.6, 2.5), "ADUM4120": (1, 2, 2, 68, 7.6, 35, 6.9, 5),
    "1EDI20N12": (1, 3.5, 4, 115, 10, 35, 9.1, 1.2), "1EDI60I12": (1, 9.4, 10, 300, 13, 35, 12, 1.2), "ADUM4121": (1, 2, 2, 53, 7.6, 35, 6.9, 5),
}
# optocouplers for gates: A, ns, mA of the LED, supply, V to start
OPTO = {"HCNW3120": (2.5, 300, 2.3, 15, 30, 12), "FOD3150": (1, 300, 2, 15, 30, 12), "FOD3182": (3, 120, 3, 10, 30, 8), "FOD3184": (3, 145, 3, 15, 30, 12), "TLP152": (2.5, 120, 2.6, 10, 30, 8),
        "TLP155E": (.6, 120, 3, 10, 30, 8), "TLP351": (.6, 400, 1.5, 10, 30, 8), "TLP5754": (4, 90, 1, 15, 30, 12), "TLP5751": (1, 90, 1, 15, 30, 12), "TLP5752": (2.5, 90, 1, 15, 30, 12),
        "ACPL_P341": (3, 120, 2, 15, 30, 12), "HCPL3020": (.4, 300, 3, 10, 30, 8), "PS9506": (2.5, 200, 2, 15, 30, 12)}
# switches to ground that protect themselves: ohms at 5 V, A, limit in A, V of the clamp
LOWSIDE = {"BSP75N": (.5, .7, 1.5, 62), "BSP76": (.2, 1.4, 7.5, 45), "BTS117": (.08, 3.5, 14, 62), "BTS141": (.028, 12, 40, 62), "VNP10N07": (.1, 5, 10, 70), "VNS3NV04": (.12, 3.5, 5, 45),
           "VND7NV04": (.06, 6, 9, 45), "VNP35N07": (.028, 18, 35, 70), "NCV8402": (.165, 2, 4.3, 46), "NCV8403": (.053, 4.5, 14, 46), "ZXMS6004": (.5, 1.3, 2.2, 65)}
# switches to the supply, for cars: ohms, A, limit in A, supply, V of the clamp from VBB to OUT
HIGHSIDE = {"BTS432": (.038, 11, 42, 4.5, 42, 58), "BTS441": (.02, 21, 65, 4.75, 41, 52), "BTS50085": (.009, 38, 90, 5, 58, 67), "BTS5016": (.016, 9, 50, 5, 28, 41), "VN750": (.06, 6, 9, 5.5, 36, 48), "VN5016A": (.016, 10, 65, 4.5, 28, 46),
            "VND5025A": (.025, 8, 60, 4.5, 28, 46), "VNQ5050": (.05, 5, 27, 4.5, 28, 46), "BSP452": (.16, .7, 1.5, 5, 34, 47), "BSP752": (.15, 1.3, 9, 6, 52, 68), "ISP452": (.16, .7, 1.5, 5, 34, 47), "TPS1H100": (.08, 4, 7, 3.5, 40, 60)}
# load switches: ohms, A, limit in A, supply, ms to rise, 1 if EN is active low
LOADS = {"TPS2041B": (.07, .5, 1, 2.7, 5.5, .6, 1), "TPS2051B": (.07, .5, 1, 2.7, 5.5, .6, 0), "TPS2061": (.07, 1, 1.5, 2.7, 5.5, .6, 1), "TPS2065": (.07, 1, 1.5, 2.7, 5.5, .6, 0), "MIC2025_1": (.14, .5, .9, 2.7, 5.5, 2.5, 0),
         "MIC2025_2": (.14, .5, .9, 2.7, 5.5, 2.5, 1), "AP22802A": (.05, 2, 2.8, 2.7, 5.5, .6, 0), "AP2280": (.08, 2, 4, 1.5, 6, 1, 0), "STMPS2141": (.09, .5, .9, 2.7, 5.5, 1, 1), "STMPS2151": (.09, .5, .9, 2.7, 5.5, 1, 0),
         "TPS22810": (.079, 2, 4, 2.7, 18, .6, 0), "MIC94060": (.077, 2, 4, 1.7, 5.5, .1, 0)}
# regulators: volts out, largest volts in, A, V that it needs, A for itself, package, text
LDO = {}
for _base, _volts, _max, _amps, _drop, _iq, _pack, _text in (
        ("LF{}", (1.8, 2.5, 3.3, 5, 8, 12), 16, .5, .45, .5e-3, "TO-220", "very low drop"), ("LM78M{}", (5, 6, 8, 12, 15, 24), 35, .5, 2, 4.5e-3, "TO-220", "the small 78xx"),
        ("L78S{}", (5, 12, 15, 24), 35, 2, 2, 8e-3, "TO-220", "the stronger 78xx"), ("LM2931_{}", (5,), 26, .1, .3, .4e-3, "SOIC-8", "for cars"), ("LM2936_{}", (3.3, 5), 40, .05, .2, 15e-6, "SOT-223", "for cars, needs little for itself"),
        ("LM2937_{}", (2.5, 3.3, 5, 8, 10, 12, 15), 26, .5, .5, 2e-3, "TO-220", "for cars"), ("MIC29150_{}", (3.3, 5, 12), 26, 1.5, .35, 8e-3, "TO-220", "low drop"), ("MIC29300_{}", (5, 12), 26, 3, .37, 10e-3, "TO-220", "low drop"),
        ("TLV700_{}", (1.2, 1.8, 2.5, 2.8, 3, 3.3), 5.5, .2, .175, 31e-6, "SOT-23", "small"), ("TPS7A02_{}", (1.2, 1.8, 2.5, 3, 3.3), 6, .2, .2, 25e-9, "SOT-23", "takes only 25 nA for itself"), ("XC6203_{}", (1.8, 3, 3.3, 5), 8, .4, .45, 8e-6, "SOT-89", "needs little for itself"),
        ("HT73{}", (3, 3.3, 3.6, 5), 12, .25, .5, 4e-6, "SOT-89", "needs little for itself"), ("HT75{}", (3, 3.3, 3.6, 4.4, 5), 24, .1, .3, 2.5e-6, "SOT-89", "needs little for itself"), ("AP7333_{}", (1.8, 2.5, 3.3), 6, .3, .23, 65e-6, "SOT-23", "small"),
        ("AP2204_{}", (3.3, 5), 24, .15, .5, 20e-6, "SOT-23", "up to 24 V"), ("RT9193_{}", (1.8, 2.5, 2.8, 3.3), 5.5, .3, .22, 90e-6, "SOT-23", "low noise"), ("TLE4275_{}", (5,), 42, .45, .25, 150e-6, "DPAK", "for cars, the reset output is left out"),
        ("TLE4266_{}", (3.3, 5, 10), 45, .12, .25, 400e-6, "SOT-223", "for cars, the inhibit input is left out"), ("L4931_{}", (3.3, 5, 12), 20, .25, .4, .6e-3, "TO-220", "low drop"), ("L4941_{}", (5,), 16, 1, .45, 4e-3, "TO-220", "low drop"),
        ("LDL1117_{}", (1.8, 2.5, 3.3, 5), 18, 1.2, .35, 250e-6, "SOT-223", "low drop, fits in place of the 1117"), ("BA{}BC0", (3.3, 5, 9, 12), 16, 1, .3, .5e-3, "TO-220", "low drop"), ("MC78T{}", (5, 12, 15), 35, 3, 2.2, 5e-3, "TO-220", "the 3 A version of the 78xx")):
    for _v in _volts:
        _i, _f = int(_v), round((_v % 1) * 10)
        if _base.startswith(("LF", "BA")):
            _w = f"{_i:02d}" if not _f else f"{_i}{_f}"
        elif _base.startswith(("LM78M", "L78S", "MC78T")):
            _w = f"{_i:02d}"
        else:
            _w = f"{_i}{_f}" if _base.startswith("HT") else f"{_i}V{_f}"
        LDO[_base.format(_w)] = (_v, _max, _amps, _drop, _iq, _pack, _text)
# step-down converters: V at FB, kHz, A, supply, 1 if the lower switch is inside, package
BUCKS = {
    "MP1584": (.8, 1000, 3, 4.5, 28, 0, "SOIC-8"), "MP2307": (.925, 340, 3, 4.75, 23, 1, "SOIC-8"), "MP2315": (.791, 500, 3, 4.5, 24, 1, "SOT-23"), "MP1470": (.8, 500, 2, 4.7, 16, 1, "SOT-23"), "MP2359": (.81, 1400, 1.2, 4.5, 24, 0, "SOT-23"),
    "AP63200": (.8, 500, 2, 3.8, 32, 1, "SOT-23"), "AP3211": (.81, 1400, 1.5, 4.5, 18, 0, "SOT-23"), "RT8259": (.8, 1400, 1.2, 4.5, 24, 0, "SOT-23"), "XL4015": (1.25, 180, 5, 8, 36, 0, "TO-263"), "XL4005": (.8, 300, 5, 5, 32, 0, "TO-263"),
    "XL4016": (1.25, 180, 8, 8, 40, 0, "TO-220"), "XL1509": (1.23, 150, 2, 4.5, 40, 0, "SOIC-8"), "XL7015": (1.25, 150, .8, 8, 80, 0, "DPAK"), "L5973D": (1.235, 250, 2, 4, 36, 0, "SOIC-8"), "L7986": (.6, 250, 3, 4.5, 38, 0, "SOIC-8"),
    "AOZ1280": (.8, 1500, 1.2, 3, 26, 0, "SOT-23"), "ST1S10": (.8, 900, 3, 2.5, 18, 1, "SOIC-8"), "SY8205": (.6, 500, 5, 4.5, 30, 1, "SOIC-8"), "SY8120": (.6, 500, 2, 4.5, 18, 1, "SOT-23"), "MT2492": (.6, 600, 2, 4.5, 16, 1, "SOT-23"),
}
# step-up converters: V at FB, kHz, A of the switch, ohms, mA, supply, V of the switch, package
BOOSTS = {"XL6007": (1.25, 400, 2, .25, 2.5, 3.6, 24, 60, "SOIC-8"), "XL6019": (1.25, 180, 5, .11, 2.5, 5, 40, 60, "TO-263"), "SY7208": (.6, 1000, 2, .15, .4, 3, 25, 26, "SOT-23"), "AP3012": (1.25, 1500, .5, .6, 2, 2.6, 16, 29, "SOT-23"),
          "FP6293": (.6, 1200, 2, .12, .5, 2.6, 5.5, 20, "SOT-23")}
# op-amps: MHz, V/us, bias A, mA, supply, V from VCC, V from VEE, A, dB, text
OPAMPS = {
    "LM301A": (1, .5, 70e-9, 1.8, 10, 36, 1, 1, .02, 104, "old, with 30 pF for compensation inside the model"), "LM308": (.3, .15, 1.5e-9, .3, 10, 36, 1, 1, .005, 110, "little input current, with its compensation inside the model"),
    "LM748": (1, .5, 80e-9, 1.7, 10, 36, 1, 1, .025, 106, "a 741, with its compensation inside the model"), "LF355": (2.5, 5, 30e-12, 2, 10, 36, 2, 2, .02, 106, "JFET inputs"), "LF357": (20, 50, 30e-12, 5, 10, 36, 2, 2, .02, 106, "JFET inputs, needs a gain of 5 or more"),
    "MC33079": (16, 7, .3e-6, 2.1, 10, 36, 1.5, 1.5, .03, 110, "for audio, four in a case"), "MC34074": (4.5, 13, 100e-9, 1.6, 3, 44, 1, .1, .03, 100, "four in a case"), "JRC4558": (3, 1, 50e-9, 1.7, 8, 36, 1, 1, .02, 100, "for audio"),
    "KA4558": (3, 1.2, 50e-9, 1.7, 8, 36, 1, 1, .02, 100, "for audio"), "BA4558": (2, 1, 60e-9, 1.5, 8, 30, 1, 1, .02, 100, "for audio"), "BA4560": (10, 4, 50e-9, 2, 8, 36, 1, 1, .025, 100, "for audio"), "NJM4556A": (8, 3, 50e-9, 4.5, 4, 36, 1.5, 1.5, .073, 100, "for headphones, 70 mA"),
    "NJM2068": (27, 6, 150e-9, 2.5, 8, 36, 1.5, 1.5, .03, 120, "low noise"), "NJM2114": (13, 15, 500e-9, 4.5, 6, 44, 1.5, 1.5, .03, 110, "low noise"), "NJM2043": (14, 6, 500e-9, 2, 8, 36, 1.5, 1.5, .03, 110, "for audio"), "UPC4570": (15, 7, 100e-9, 2.5, 8, 36, 1.5, 1.5, .025, 110, "low noise"),
    "M5218": (7, 2.2, 180e-9, 1.5, 4, 36, 1, 1, .05, 110, "for audio"), "NE5534A": (10, 13, 500e-9, 4, 10, 40, 1.5, 1.5, .038, 100, "low noise, with its compensation inside the model"), "LME49710": (55, 20, 7e-9, 4.8, 5, 34, 1, 1, .037, 140, "for audio, very little distortion"),
    "OPA637": (80, 135, 1e-12, 7, 9, 36, 3, 3, .045, 120, "precise, needs a gain of 5 or more"), "OP90": (.02, .012, 4e-9, .014, 1.6, 36, .9, .001, .006, 118, "takes 14 uA"), "THS4631": (210, 1000, 50e-12, 11.5, 10, 32, 2, 2, .095, 80, "fast with JFET inputs"),
    "MCP6V31": (.3, .17, 5e-12, .023, 1.8, 5.5, .01, .01, .02, 130, "without offset"), "MAX44246": (5, 3.8, 300e-12, .42, 2.7, 36, .1, .1, .04, 150, "without offset"), "MAX4239": (6.5, 1.6, 1e-12, .6, 2.7, 5.5, .01, .01, .04, 140, "without offset, needs a gain of 10 or more"),
    "MAX9618": (1.5, .7, 10e-12, .059, 1.6, 5.5, .01, .01, .02, 120, "without offset"), "TSV321": (1.4, .6, 30e-9, .4, 2.5, 6, .03, .03, .06, 100, "rail to rail"), "TSV6290": (1.3, .5, 1e-12, .029, 1.5, 5.5, .01, .01, .06, 110, "takes 29 uA"),
    "TSX711": (2.7, 1.4, 1e-12, .66, 2.7, 16, .02, .02, .05, 120, "precise"), "TSB611": (.56, .18, 5e-9, .105, 2.7, 36, .05, .05, .025, 110, "takes 105 uA"), "TSH82": (65, 104, 6e-6, 9.8, 4.5, 12, .1, .1, .055, 84, "for video"),
    "CA3240": (4.5, 9, 10e-12, 4, 4, 36, 2, .1, .02, 100, "MOSFET inputs, two in a case"), "NCS20071": (3, 2.8, 5e-12, .4, 2.7, 36, .05, .05, .05, 110, "rail to rail output"), "NCS2001": (1.4, 1.5, 10e-12, .5, .9, 7, .05, .05, .03, 90, "works from 0.9 V"),
    "NCS333": (.35, .15, 60e-12, .017, 1.8, 5.5, .01, .01, .01, 140, "without offset"), "NCS325": (.35, .16, 50e-12, .021, 1.8, 5.5, .01, .01, .01, 110, "without offset"), "SGM321": (1, .52, 1e-12, .06, 2.1, 5.5, .02, .02, .02, 90, "small, takes 60 uA"), "SGM358": (1, .52, 1e-12, .06, 2.1, 5.5, .02, .02, .02, 90, "takes 60 uA"),
    "TDA1308": (5.5, 5, 10e-12, 1.5, 3, 7, .1, .1, .06, 70, "for headphones, two in a case"), "MAX4466": (.6, .3, 2.5e-12, .024, 2.4, 5.5, .02, .02, .015, 120, "for microphones, needs a gain of 5 or more"), "MAX4465": (.2, .045, 2.5e-12, .024, 2.4, 5.5, .02, .02, .015, 120, "for microphones"),
    "LA6358": (.7, .3, 45e-9, .35, 3, 32, 1.5, .01, .02, 100, "a 358"), "HA17358": (.8, .2, 45e-9, .4, 3, 32, 1.5, .01, .02, 100, "a 358"), "NJM2904": (.6, .5, 25e-9, .35, 3, 32, 1.5, .01, .02, 100, "a 358"),
}
# comparators with an open collector: us until it switches, bias A, mA to sink, mA, supply
OPEN = {"LM319": (.08, 250e-9, 25, 4, 5, 36), "KA319": (.08, 250e-9, 25, 4, 5, 36), "LP311": (1.2, 15e-9, 25, .15, 3, 36), "TLC374": (.65, 5e-12, 16, .15, 3, 16), "TLC352": (.65, 5e-12, 16, .075, 1.4, 16), "TS391": (1.3, 25e-9, 16, .5, 2, 36),
        "TLV9020": (.1, 5e-12, 20, .016, 2.7, 40), "MCP6546": (4, 1e-12, 10, .0006, 1.6, 5.5), "MCP6566": (.047, 1e-12, 30, .1, 1.8, 5.5), "CMP04": (1.3, 25e-9, 16, .2, 3, 36), "LA6393": (1.3, 25e-9, 16, .3, 2, 36), "HA17393": (1.3, 25e-9, 16, .3, 2, 36)}
# comparators that drive both ways: ns, bias A, hysteresis mV, A, ohms, uA, supply
PUSH = {"TLV3701": (56000, 80e-12, 0, .01, 300, .56, 2.7, 16), "MAX9021": (3000, 80e-9, 4, .02, 100, 2.8, 2.5, 5.5), "MAX9025": (12000, .15e-9, 4, .03, 60, 1, 1.8, 5.5), "MAX961": (4.5, 2.5e-6, 3.5, .05, 25, 5000, 2.7, 5.5), "MAX999": (4.5, 2.5e-6, 3.5, .05, 25, 5000, 2.7, 5.5),
        "TL3016": (7.6, 6e-6, 0, .03, 40, 10600, 4.75, 5.25), "TS3011": (8, 1e-12, 2, .05, 25, 470, 2.2, 5), "TS881": (2000, 1e-12, 4, .02, 80, .21, .85, 5.5), "NCS2200": (1000, 1e-12, 8, .05, 25, 10, .85, 6),
        "MCP6542": (4000, 1e-12, 3.3, .02, 80, .6, 1.6, 5.5), "MCP6567": (47, 1e-12, 3, .03, 60, 100, 1.8, 5.5)}
# amplifiers for shunts: gain, kHz, V at the inputs from, to, supply, mA
SENSE = {"MAX4173T": (20, 1700, 0, 28, 3, 28, .42), "MAX4173F": (50, 1400, 0, 28, 3, 28, .42), "MAX4173H": (100, 1200, 0, 28, 3, 28, .42), "MAX4080F": (5, 250, 4.5, 76, 4.5, 76, .075), "MAX4080T": (20, 150, 4.5, 76, 4.5, 76, .075), "MAX4080S": (60, 50, 4.5, 76, 4.5, 76, .075),
         "AD8217": (20, 500, 4.5, 80, 4.5, 80, .5), "LMP8640T": (20, 950, -2, 42, 2.7, 12, .72), "LMP8640F": (50, 450, -2, 42, 2.7, 12, .72), "LMP8640H": (100, 230, -2, 42, 2.7, 12, .72), "TSC101A": (20, 500, 2.8, 30, 4, 24, .17), "TSC101B": (50, 670, 2.8, 30, 4, 24, .17),
         "TSC101C": (100, 450, 2.8, 30, 4, 24, .17), "TSC103_20": (20, 700, 2.9, 70, 2.7, 5.5, .36), "TSC103_100": (100, 300, 2.9, 70, 2.7, 5.5, .36)}
INA250 = {"INA250A1": .2, "INA250A2": .5, "INA250A3": .8, "INA250A4": 2}
ZXCT = {"ZXCT1009": (4e-6, 2.5, 20, 2000), "ZXCT1010": (3.5e-6, 2.5, 20, 300), "ZXCT1008": (4e-6, 2.5, 20, 2000)}
RESETS = {"L": 4.63, "M": 4.38, "T": 3.08, "S": 2.93, "R": 2.63}
DETECT = {"KA75270": 2.7, "KA75290": 2.9, "KA75330": 3.3, "KA75420": 4.2, "KA75450": 4.5}
# digital potentiometers: ohms, steps, ohms of the wiper, first number
POTS = {"MCP41010": (10e3, 256, 52), "MCP41050": (50e3, 256, 73), "MCP41100": (100e3, 256, 73), "MCP4131_5K": (5e3, 128, 75), "MCP4131_10K": (10e3, 128, 75), "MCP4131_50K": (50e3, 128, 75), "MCP4131_100K": (100e3, 128, 75), "MCP4151_10K": (10e3, 256, 75), "MCP4151_100K": (100e3, 256, 75),
        "AD5160_5K": (5e3, 256, 50), "AD5160_10K": (10e3, 256, 50), "AD5160_50K": (50e3, 256, 50), "AD5160_100K": (100e3, 256, 50), "X9C102": (1e3, 99, 40), "X9C103": (10e3, 99, 40), "X9C503": (50e3, 99, 40), "X9C104": (100e3, 99, 40)}
# amplifiers for thermocouples: gain, mV for each degree, type, supply
TCAMP = {"AD8494": (96.7, 5, "J", 2.7, 36), "AD8495": (122.4, 5, "K", 2.7, 36), "AD8496": (90.35, 5, "J", 2.7, 36), "AD8497": (114.9, 5, "K", 2.7, 36), "AD594": (193.4, 10, "J", 5, 30), "AD595": (247.3, 10, "K", 5, 30)}
LOOPS = {"XTR115": 2.5, "XTR116": 4.096}

GENERAL = """* Chips for SimpleSpice, written by tools/make_ics.py. Do not change this file by hand.
*
* Made from typical values, most of them from memory and not from the datasheets.
"""

CIRCUITS = """* --- gate drivers
.subckt SSP_HB1 in sd vcc com vb ho vs lo params: Ton=680n Toff=150n Isrc=0.2 Isnk=0.4 Roh=30 Rol=15 Von=8.9 Voff=8.2
X1 vcc com ok SSP_UVLO Von={Von} Voff={Voff}
X2 vb vs okb SSP_UVLO Von={Von} Voff={Voff}
Rin in com 200K
Rsd sd com 200K
Ei i 0 in com 1
Es s 0 sd com 1
A1 i 0 0 0 0 0 h 0 SCHMITT Vt=1.8 Vh=0.4
A2 s 0 0 0 0 0 on 0 SCHMITT Vt=1.8 Vh=0.4
A3 h 0 0 0 0 0 h1 0 BUF Td={Toff}
A4 h 0 0 0 0 0 h2 0 BUF Td={Ton}
A5 h1 h2 on ok okb 0 xh 0 AND Trise=2n
A6 h1 h2 0 0 0 xn 0 0 OR
A7 xn on ok 0 0 0 xl 0 AND Trise=2n
X5 xh vb ho vs SSP_DRIVE Isrc={Isrc} Isnk={Isnk} Roh={Roh} Rol={Rol}
X6 xl vcc lo com SSP_DRIVE Isrc={Isrc} Isnk={Isnk} Roh={Roh} Rol={Rol}
Bq vcc com I=0.15m*tanh(2*max(V(vcc,com),0))
Bb vb vs I=30u*tanh(2*max(V(vb,vs),0))
* the real one leaks here too. Without a load, ngspice does not find where to start otherwise.
Rlk vs com 100Meg
.ends
.subckt SSP_HS hin vcc com vb ho vs params: Ton=125n Toff=105n Isrc=0.2 Isnk=0.42 Roh=30 Rol=12 Von=8.6 Voff=8.2 Inv=0
X1 vcc com ok SSP_UVLO Von={Von} Voff={Voff}
X2 vb vs okb SSP_UVLO Von={Von} Voff={Voff}
X3 hin com ok y SSP_INPUT Ton={Ton} Toff={Toff} Vt=6 Vh=1
Bz z 0 V={Inv}+(1-2*{Inv})*V(y)
A1 z ok okb 0 0 0 x 0 AND Trise=2n
X5 x vb ho vs SSP_DRIVE Isrc={Isrc} Isnk={Isnk} Roh={Roh} Rol={Rol}
Bq vcc com I=0.15m*tanh(2*max(V(vcc,com),0))
Bb vb vs I=50u*tanh(2*max(V(vb,vs),0))
* the real one leaks here too. Without a load, ngspice does not find where to start otherwise.
Rlk vs com 100Meg
.ends
.subckt SSP_IN3 in vcc com x params: Inv=0
* an input that is not connected is off
R1 in vcc {Inv>0.5?200k:1G}
R2 in com {Inv>0.5?1G:200k}
Bx x com V={Inv}*(5-min(V(in,com),5))+(1-{Inv})*V(in,com)
.ends
.subckt SSP_ISODRV in vcci gnd vdd out vss params: Td=40n Isrc=4 Isnk=4 Roh=1 Rol=1 Von=8.6
X1 vcci gnd ok SSP_UVLO Von=2.7 Voff=2.5
X2 in gnd ok x SSP_INPUT Ton={Td} Toff={Td} Vt=1.4 Vh=0.4
X4 vdd vss oka SSP_UVLO Von={Von} Voff={0.93*Von}
A3 x oka 0 0 0 0 y 0 AND Trise=2n
X6 y vdd out vss SSP_DRIVE Isrc={Isrc} Isnk={Isnk} Roh={Roh} Rol={Rol}
Bq vcci gnd I=1m*tanh(max(V(vcci,gnd),0))
Bqa vdd vss I=1m*tanh(max(V(vdd,vss),0))
Ra vss gnd 1T
Ca vss gnd 0.6p
.ends
.subckt SSP_OPTODRV a k vdd vo vss params: Imax=2 Td=200n Ift=2m Von=12
Vs a a1 0
D1 a1 k LED
.model LED D(Is=2e-13 N=1.85 Rs=2 Cjo=30p Bv=5)
X1 vdd vss u SSP_UVLO Von={Von} Voff={0.9*Von}
Bi i 0 V=I(Vs)*1000
A1 i 0 0 0 0 0 l 0 SCHMITT Vt={0.85*Ift*1000} Vh={0.15*Ift*1000} Td={Td-20n}
A2 l u 0 0 0 0 h 0 AND Td=10n Trise=20n
Bh vdd vo I=V(h)*{Imax}*tanh(V(vdd,vo)/3)
Bl vo vss I=(1-V(h))*{Imax}*tanh(V(vo,vss)/3)
Bq vdd vss I=2m*tanh(max(V(vdd,vss),0))
Rk k 0 1T
Rv vss 0 1T
.ends
* --- power switches
.subckt SSP_LOWSIDE d g s params: Ron=0.1 Ilim=5 Vcl=60
Rg g s 50k
Bon 0 x I=1u*(0.5+0.5*tanh((V(g,s)-2)*5)-V(x))
C1 x 0 10p
Rx x 0 1T
Bd d m I=V(x)*{Ilim}*tanh(V(d,m)/{Ilim*Ron})
Vm m s 0
Bz d s I=max(V(d,s)-{Vcl},0)/0.2+1n*V(d,s)
D1 s d DB
.model DB D(Is=1n N=1 Rs=10m)
.ends
.subckt SSP_HIGHSIDE vbb in gnd out params: Ron=0.05 Ilim=20 Vmin=5 Vcl=45
Rin in gnd 20k
X1 vbb gnd ok SSP_UVLO Von={0.9*Vmin} Voff={0.8*Vmin}
A1 in gnd 0 0 0 0 h 0 SCHMITT Vt=2 Vh=0.2
A2 h ok 0 0 0 0 on 0 AND
Bx 0 x I=1u*(V(on)-V(x))
C1 x 0 50p
Rx x 0 1T
Bd vbb out I=V(x)*{Ilim}*tanh(V(vbb,out)/{Ilim*Ron})
Bz vbb out I=max(V(vbb,out)-{Vcl},0)/0.2+1n*V(vbb,out)
D1 out vbb DB
.model DB D(Is=1n N=1 Rs=10m)
Bq vbb gnd I=(5u+1.5m*V(on))*tanh(max(V(vbb,gnd),0))
.ends
.subckt SSP_USBSW vin gnd en out params: Ron=0.1 Ilim=1 Vmin=2.7 Tr=1m Inv=0
Ren en gnd 10Meg
X1 vin gnd ok SSP_UVLO Von={0.9*Vmin} Voff={0.85*Vmin}
Bo o 0 V=V(ok)*({Inv}+(1-2*{Inv})*(0.5+0.5*tanh((V(en,gnd)-1)*20)))
* the gate rises with a ramp and falls faster
Bg 0 g I=1u*(V(o)>0.5?min(max((1.05-V(g))*50,0),1):-10*min(max(V(g)*50,0),1))
C1 g 0 {1u*Tr}
Rg g 0 1T
Bs vin m I={Ilim}*tanh(max(V(vin,gnd)*min(V(g),1)-V(out,gnd),0)/{Ilim*Ron})*(0.5+0.5*tanh((V(g)-0.02)*200))
Vm m out 0
Bq vin gnd I=(1u+50u*V(o))*tanh(max(V(vin,gnd),0))
Rz out gnd 10Meg
.ends
* --- amplifiers
.subckt CA3080 inp inn iabc vcc vee out
D1 iabc x DA
Vi x vee 0
.model DA D(Is=1e-15)
Rin inp inn 26k
Bb inp vee I=max(I(Vi),0)/250
Bc inn vee I=max(I(Vi),0)/250
Bo vee o I=max(I(Vi),0)*tanh(V(inp,inn)/(2*8.617e-5*(temper+273.15)))
Vo o out 0
D3 out vh DA
D4 vl out DA
Bh vh 0 V=V(vcc)-1.6
Bl vl 0 V=V(vee)+1.4
Co out vee 5p
Rz out vee 1G
Bq vcc vee I=2*max(I(Vi),0)
.ends
.subckt LM3900 inp inn vcc gnd out
* the difference of the input currents drives the output
D1 inp a DI
Va a gnd 0
D2 inn b DI
Vb b gnd 0
.model DI D(Is=1e-14)
Bx x 0 V=min(max(1Meg*(I(Va)-I(Vb)),-5),5)
X1 x 0 vcc gnd out SSP_OPAMP Aol=2800 GBW=2.5Meg SR=5Meg Ib=0 Rin=1T Iq=1.6m Hi=1.1 Lo=0.09 Isrc=10m Isnk=1.3m Ro=100
.ends
.subckt SSP_IOUT vp vn iout params: G=10m Off=0
* a current of G for each volt between VP and VN
Bo vp iout I=max({G}*V(vp,vn)+{Off},0)*tanh(max(V(vp,iout)-1,0)*3)
Bn vn iout I=100n*tanh(max(V(vn,iout),0))
Ro iout 0 100Meg
.ends
.subckt SSP_INA250 inp inn vs gnd ref out params: G=0.5
Rs inp a 2m
Vs a inn 0
Rr ref gnd 1Meg
Bd d gnd V={G}*I(Vs)+V(ref,gnd)
X1 d out vs gnd out SSP_OPAMP Aol=1Meg GBW=50k SR=0.2Meg Iq=200u Hi=0.1 Lo=0.05 Isrc=8m Isnk=8m Ro=10
.ends
.subckt SSP_TCAMP inp inn vcc vee ref out params: G=122.4 S=5m
* S volts for each degree, with the temperature of the circuit added for the cold end
R1 inp vee 100Meg
R2 inn vee 100Meg
Bd d 0 V={G}*V(inp,inn)+{S}*temper+V(ref)
X1 d out vcc vee out SSP_OPAMP Aol=100k GBW=50k SR=0.1Meg Iq=180u Hi=0.1 Lo=0.02 Isrc=5m Isnk=5m Ro=10
.ends
.subckt SSM2164 iin vc iout vcc gnd vee
* current in, current out, 33 mV for each dB less
Vi iin gnd 0
Rv vc gnd 5k
Bo iout gnd I=I(Vi)*10**(-min(max(V(vc,gnd),-0.66),3.3)/0.66)
Ro iout gnd 10Meg
Iq vcc vee 1.5m
.ends
.subckt THAT2181 in ecp ecn out vcc gnd vee
* current in, current out, 6.1 mV for each dB more
Vi in gnd 0
R1 ecp gnd 1Meg
R2 ecn gnd 1Meg
Bo out gnd I=I(Vi)*10**(min(max(V(ecp,ecn),-0.7),0.25)/0.122)
Ro out gnd 10Meg
Iq vcc vee 2.4m
.ends
.subckt LOG101 i1 i2 vcc vee gnd out
V1 i1 gnd 0
V2 i2 gnd 0
Bd d 0 V=V(gnd)+log10(max(I(V1),100p)/max(I(V2),100p))
X1 d out vcc vee out SSP_OPAMP Aol=100k GBW=40k SR=0.1Meg Iq=1m Hi=2 Lo=2 Isrc=18m Isnk=18m Ro=10
.ends
.subckt SSP_RMS vin cav vout vcc com vee params: Rin=16.7k Iq=1.2m
R1 vin com {Rin}
Bs s com V=min(V(vin,com)**2/max(V(c2,com),1m),20)
R2 s c2 25k
Vc c2 cav 0
Cc cav com 10p
Bo o com V=max(V(c2,com),0)
Ro o vout 1
Iq vcc vee {Iq}
.ends
.subckt RCV420 inp ct inn ref vcc vee com out
* 4 to 20 mA from IN+ to CT become 0 to 5 V
R1 inp ct 75
R2 inn ct 75
Br r com V=10*tanh(max(V(vcc,com)-10,0)*2)
Rr r ref 1
Bd d 0 V=V(com)+4.166667*(V(inp,inn)-0.3)
X1 d out vcc vee out SSP_OPAMP Aol=100k GBW=150k SR=1.5Meg Iq=3m Hi=3 Lo=2 Isrc=10m Isnk=5m Ro=1
.ends
.subckt SSP_LOOP vp iret iin vreg io params: Vr=5
* the current of the loop is 100 times the one into IIN
Vi iin iret 0
Vt iret io 0
Ereg r iret VALUE={min(Vr,max(V(vp,iret)-2,0))}
Vx r vreg 0
Bs vp iret I=max(I(Vx),0)
Bx vp io I=max(100*I(Vi)-I(Vt),0)*tanh(max(V(vp,io)-5,0)*2)
Bq vp iret I=0.15m*tanh(max(V(vp,iret),0))
.ends
* --- generators
.subckt SSP_TRIANGLE tc1 tc2 i1 i2 sq params: Vpp=1
* a capacitor between TC1 and TC2 that is charged with V(i1) and discharged with V(i2) ampere
Bc tc2 tc1 I=u(time-1p)*(V(sq)>0.5?V(i1):-V(i2))
Rc tc1 tc2 1G
A1 tc1 tc2 0 0 0 sq 0 0 SCHMITT Vt=0 Vh={Vpp/2} Trise=5n
.ends
.subckt XR2206 vcc gnd tc1 tc2 tr1 tr2 fski mo sto synco bias wa1 wa2
Bb b gnd V=V(vcc,gnd)/2
Rb b bias 1k
R0 b tc2 1
* TR1 and TR2 are held at 3 V, the current out of one of them sets the frequency 1 / (R C)
B1 x1 gnd V=min(3,V(vcc,gnd)/2)
B2 x2 gnd V=min(3,V(vcc,gnd)/2)
V1 x1 tr1 0
V2 x2 tr2 0
Rf fski vcc 1Meg
Bi i 0 V=min(max((V(fski,gnd)>1.4?I(V1):I(V2)),1n),3m)
X1 tc1 tc2 i i sq SSP_TRIANGLE Vpp=1.5
Rw1 vcc wa1 100k
Rw2 wa2 gnd 100k
* less than about 1k between WAVEA1 and WAVEA2 gives a sine
Bt t 0 V=min(max(V(tc1,tc2)/0.75,-1),1)
Bw w 0 V=V(wa1,wa2)<0.05*V(vcc,gnd)?60u*sin(1.5707963*V(t)):160u*V(t)
Bm gnd mo I=V(w)*tanh(max(V(vcc,mo)-1,0)*3)
Rm mo gnd 10Meg
Bs s gnd V=V(mo,gnd)
Rs s sto 600
Bq synco gnd I=V(sq)*2m*tanh(V(synco,gnd)*5)
Rq synco gnd 100Meg
Iq vcc gnd 14m
.ends
.subckt ICL8038 vcc vee fmbi fmsw dca1 dca2 tc sq tri sine
R1 vcc fmbi 2.2k
R2 fmbi vee 7.8k
Rf fmsw vee 1G
B1 x1 0 V=V(fmsw)
B2 x2 0 V=V(fmsw)
V1 dca1 x1 0
V2 dca2 x2 0
* the currents from VCC: TC is charged with the first and discharged with twice the second less the first
Bi1 i1 0 V=max(I(V1),0)
Bi2 i2 0 V=max(2*I(V2)-I(V1),0)
Bm m 0 V=(V(vcc)+V(vee))/2
Bx x 0 V=(V(tc)-V(m))/max(V(vcc,vee),1)
A1 x 0 0 0 0 s 0 0 SCHMITT Vt=0 Vh=0.166667 Trise=5n
Bc vee tc I=u(time-1p)*(V(s)>0.5?V(i1):-V(i2))
Rc tc vee 1G
Bt t 0 V=V(tc)
Rt t tri 200
Bn n 0 V=V(m)+0.11*V(vcc,vee)*sin(1.5707963*min(max(V(x)*6,-1),1))
Rn n sine 1k
Bq sq vee I=(1-V(s))*10m*tanh(V(sq,vee)*5)
Rq sq vee 100Meg
Iq vcc vee 12m
.ends
.subckt AD654 fout lcom rt vin vee ct1 ct2 vcc
Rv vin vee 250Meg
Bv x vee V=min(max(V(vin,vee),0),max(V(vcc,vee)-4,0))
V1 x rt 0
* f = I / (10 V CT)
Bi i 0 V=min(max(I(V1),1n),2m)/5
Bm m vee V=V(vcc,vee)/2
Rm m ct2 1
X1 ct1 ct2 i i sq SSP_TRIANGLE Vpp=1
Bq fout lcom I=V(sq)*20m*tanh(V(fout,lcom)*3)
Rq fout lcom 100Meg
Rl lcom vee 100Meg
Iq vcc vee 2m
.ends
.subckt SSP_MR vdd gnd mr reset params: Vt=3.08 Tdel=200m High=0
Rmr mr vdd 20k
Bm m 0 V=V(mr,gnd)>0.25*max(V(vdd,gnd),1)?1:0
Rw wdi 0 1G
X1 vdd gnd m wdi q SSP_RESET Vt={Vt} Vh=5m Td={Tdel}
Bq q2 0 V={High}+(1-2*{High})*V(q)
X2 q2 vdd reset gnd SSP_DRIVE Isrc=5m Isnk=10m Roh=150 Rol=100
Co reset gnd 10p
Bi vdd gnd I=6u*tanh(max(V(vdd,gnd),0))
.ends
.subckt SSP_DETECT gnd reset vdd params: Vt=3.3
X1 vdd gnd mr wdi q SSP_RESET Vt={Vt} Vh=50m Td=10u
Ra mr m1 1G
Vm m1 0 1
Rb wdi 0 1G
Bo reset gnd I=(1-V(q))*20m*tanh(V(reset,gnd)*5)*(0.5+0.5*tanh((V(vdd,gnd)-0.8)*10))
Rz reset gnd 100Meg
Co reset gnd 10p
Bq vdd gnd I=0.3m*tanh(max(V(vdd,gnd),0))
.ends
.subckt SSP_DIGIPOT a w b params: R=10k N=256 Rw=50 Code=128
R1 a x {R*(1-min(max(floor(Code+0.5),0),N)/N)+1m}
R2 x b {R*min(max(floor(Code+0.5),0),N)/N+1m}
R3 x w {Rw}
.ends
"""


def g(value):
    return f"{value:.5g}"


def slope(ohms, amps, limit):
    """Resistance at little current, so that it is right at the rated one, before the limit begins."""
    x = amps / limit
    return g(ohms * x / math.atanh(x))


def drive(on, off):
    """Currents and resistances of an output."""
    return f"Isrc={g(on)} Isnk={g(off)} Roh={g(6 / on)} Rol={g(5 / off)}"


def text():
    out = [GENERAL + CIRCUITS + "*"]

    def sub(name, pins, body, params=""):
        out.append(f".subckt {name} {pins}{' params: ' + params if params else ''}\n{body}\n.ends")
    for n, (on, off, t1, t2, _, _, start, inv) in GATES.items():
        sub(n, "in vdd com out", f"X1 in vdd com out SSP_GATE Ton={t2 if inv else t1}n Toff={t1 if inv else t2}n Isrc={g(1.3 * on)} Isnk={g(1.3 * off)} "
            f"Roh={g(5 / on)} Rol={g(4 / off)} Von={start} Voff={g(start - .2)} Inv={inv}")
    for n, (on, off, t1, t2, _, _, _, a, b) in HALVES.items():
        sub(n, "hin lin vcc com vb ho vs lo", f"X1 hin lin vcc com vb ho vs lo SSP_HALF Ton={t1}n Toff={t2}n {drive(on, off)} Von={a} Voff={b} Vonb={a} Voffb={b}")
    for n, (on, off, t1, t2, _, _, _, a, b) in SINGLES.items():
        sub(n, "in sd vcc com vb ho vs lo", f"X1 in sd vcc com vb ho vs lo SSP_HB1 Ton={t1}n Toff={t2}n {drive(on, off)} Von={a} Voff={b}")
    for n, (on, off, t1, t2, _, _, _, a, b, inv) in HIGHS.items():
        sub(n, "in vcc com vb ho vs", f"X1 in vcc com vb ho vs SSP_HS Ton={t2 if inv else t1}n Toff={t1 if inv else t2}n {drive(on, off)} Von={a} Voff={b} Inv={inv}")
    for n, (on, off, t1, t2, _, _, _, a, b, inv) in THREES.items():
        sub(n, "hin1 hin2 hin3 lin1 lin2 lin3 vcc com vb1 ho1 vs1 vb2 ho2 vs2 vb3 ho3 vs3 lo1 lo2 lo3", "\n".join(
            f"Xh{k} hin{k} vcc com h{k} SSP_IN3 Inv={inv}\nXl{k} lin{k} vcc com l{k} SSP_IN3 Inv={inv}\n"
            f"X{k} h{k} l{k} vcc com vb{k} ho{k} vs{k} lo{k} SSP_HALF Ton={t1}n Toff={t2}n {drive(on, off)} Von={a} Voff={b} Vonb={a} Voffb={b}" for k in (1, 2, 3)))
    for n, (count, on, off, td, _, _, start, _) in ISODRV.items():
        mod = f"SSP_ISODRV Td={td}n Isrc={on} Isnk={off} Roh={g(6 / on)} Rol={g(4 / off)} Von={start}"
        if count == 1:
            sub(n, "vcci in gnd vdd out vss", f"X1 in vcci gnd vdd out vss {mod}")
        else:
            sub(n, "ina inb dis vcci gnd vdda outa vssa vddb outb vssb", "Rd dis gnd 200k\nBa a gnd V=V(dis,gnd)>1.4?0:V(ina,gnd)\nBb b gnd V=V(dis,gnd)>1.4?0:V(inb,gnd)\n"
                f"R1 ina gnd 200k\nR2 inb gnd 200k\nX1 a vcci gnd vdda outa vssa {mod}\nX2 b vcci gnd vddb outb vssb {mod}")
    for n, (amps, td, ma, _, _, start) in OPTO.items():
        sub(n, "a k vdd vo vss", f"X1 a k vdd vo vss SSP_OPTODRV Imax={g(1.2 * amps)} Td={td}n Ift={ma}m Von={start}")
    for n, (ron, amps, lim, clamp) in LOWSIDE.items():
        sub(n, "d g s", f"X1 d g s SSP_LOWSIDE Ron={slope(ron, amps, lim)} Ilim={lim} Vcl={clamp}")
    for n, (ron, amps, lim, low, _, clamp) in HIGHSIDE.items():
        sub(n, "vbb in gnd out", f"X1 vbb in gnd out SSP_HIGHSIDE Ron={slope(ron, amps, lim)} Ilim={lim} Vmin={low} Vcl={clamp}")
    for n, (ron, amps, lim, low, _, rise, inv) in LOADS.items():
        sub(n, "vin gnd en out", f"X1 vin gnd en out SSP_USBSW Ron={slope(ron, amps, lim)} Ilim={lim} Vmin={low} Tr={rise}m Inv={inv}")
    for n, (volts, _, amps, drop, iq, *_) in LDO.items():
        floor = .75 * drop if drop > 1 else 0
        sub(n, "in gnd out", f"X1 in gnd out SSP_LDO Vo={volts} Iq={g(iq)} Ilim={g(1.5 * amps)} Vfl={g(floor)} Vs={g((drop - floor) * .97 / math.atanh(2 / 3))} Rl={g(.01 * drop / amps)}")
    for n, (ref, khz, amps, low, _, sync, _) in BUCKS.items():
        sub(n, "vin out gnd fb en", f"X1 vin out gnd fb en SSP_BUCKH Vref={ref} F={khz}k Ilim={g(1.6 * amps)} Rx={g(.12 / amps)} Von={g(min(.9 * low, 4))}" +
            ("\n* the lower switch, as a diode with almost no voltage\nD1 gnd out DS\n.model DS D(Is=1e-7 N=0.15 Rs=0.03)" if sync else ""))
    for n, (ref, khz, amps, ron, ma, low, *_) in BOOSTS.items():
        quick = khz > 700
        sub(n, "vin sw gnd fb en", f"X1 vin sw gnd fb c en SSP_BOOST Vref={ref} F={khz}k Ilim={amps} Ron={ron} Iq={ma}m Von={g(low - .1)}\n"
            f"Rc c c1 {'60k' if quick else '15k'}\nCc c1 gnd {'2n' if quick else '22n'}\nRe en vin 1Meg")
    for n, (mhz, sr, ib, ma, _, _, hi, lo, amps, db, _) in OPAMPS.items():
        sub(n, "inp inn vcc vee out", f"X1 inp inn vcc vee out SSP_OPAMP Aol={g(10 ** (db / 20))} GBW={mhz}Meg SR={sr}Meg Ib={g(ib)} Rin={'1T' if ib < 1e-9 else '5Meg'} "
            f"Iq={ma}m Hi={hi} Lo={lo} Isrc={amps} Isnk={amps} Ro=50")
    for n, (us, ib, sink, ma, _, _) in OPEN.items():
        sub(n, "inp inn vcc vee out", f"X1 inp inn vcc vee out SSP_COMPARATOR Ib={g(ib)} Isnk={sink}m Iq={ma}m K={g(.42 / us)}")
    for n, (td, ib, mv, amps, ohms, ua, _, _) in PUSH.items():
        sub(n, "inp inn vcc vee out", f"X1 inp inn vcc vee out SSP_PUSHCOMP Td={td}n Ib={g(ib)} Vh={mv}m Isc={amps} Roh={ohms} Rol={ohms} Iq={ua}u")
    for n, (gain, khz, _, _, _, _, ma) in SENSE.items():
        sub(n, "inp inn vcc com out", f"X1 inp inn vcc com com out SSP_SENSE Gain={gain} BW={khz}k SR={g(khz * 4e3)} Iq={ma}m Ib=20u Hi=0.1 Lo=3m")
    for n, gain in INA250.items():
        sub(n, "inp inn vs gnd ref out", f"X1 inp inn vs gnd ref out SSP_INA250 G={gain}")
    for n, (offset, *_) in ZXCT.items():
        sub(n, "vp vn iout", f"X1 vp vn iout SSP_IOUT G=10m Off={offset}")
    for n, high in (("MAX811", 0), ("MAX812", 1), ("ADM811", 0)):
        for letter, volts in RESETS.items():
            sub(n + letter, "gnd reset mr vdd", f"X1 vdd gnd mr reset SSP_MR Vt={volts} Tdel={{Tdel}} High={high}", "Tdel=200m")
    for n, volts in DETECT.items():
        sub(n, "gnd reset vdd", f"X1 gnd reset vdd SSP_DETECT Vt={volts}")
    for n, (ohms, steps, wiper) in POTS.items():
        sub(n, "a w b", f"X1 a w b SSP_DIGIPOT R={g(ohms)} N={steps} Rw={wiper} Code={{Code}}", f"Code={steps // 2}")
    for n, (gain, mv, *_) in TCAMP.items():
        sub(n, "inp inn vcc vee ref out" if n.startswith("AD84") else "inp inn vcc vee com out", f"X1 inp inn vcc vee {'ref' if n.startswith('AD84') else 'com'} out SSP_TCAMP G={gain} S={mv}m")
    for n, volts in LOOPS.items():
        sub(n, "vp iret iin vreg io", f"X1 vp iret iin vreg io SSP_LOOP Vr={volts}")
    sub("AD536", "vin cav vout vcc com vee", "X1 vin cav vout vcc com vee SSP_RMS Rin=16.7k Iq=1.2m")
    sub("AD637", "vin cav vout vcc com vee", "X1 vin cav vout vcc com vee SSP_RMS Rin=8k Iq=2.2m")
    for n in ("ICM7555", "TS555", "ILC555"):
        sub(n, "gnd trig out rst cv thrs dis vcc", "X1 gnd trig out rst cv thrs dis vcc LMC555")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    LIB.write_text(text(), encoding="utf-8", newline="\n")
