# ruff: noqa: E501 - the tables are easier to read with one part in a line
"""Writes devices.lib: batteries, chargers, LED drivers, audio amplifiers, isolators, bus drivers and sensors.

Each part is set from a few typical values, which stand in the tables below. Run it after a change:
python tools/make_devices.py
"""

import math
from pathlib import Path

LIB = Path(__file__).parents[1] / "src/simplespice/library/devices.lib"

# name: watts, volts without a load, amps when shorted, cells, size
PANELS = {
    "PANEL_1W_6V": (1, 7.2, .185, 12, "small"), "PANEL_3W_6V": (3, 7.2, .58, 12, "small"), "PANEL_5W": (5, 21.6, .32, 36, "12 V"),
    "PANEL_10W": (10, 21.6, .63, 36, "12 V"), "PANEL_20W": (20, 21.6, 1.26, 36, "12 V"), "PANEL_30W": (30, 21.6, 1.88, 36, "12 V"),
    "PANEL_80W": (80, 22.1, 4.9, 36, "12 V"), "PANEL_100W": (100, 22.5, 6, 36, "12 V"), "PANEL_120W": (120, 22.5, 7.2, 36, "12 V"),
    "PANEL_160W": (160, 22.8, 9.5, 36, "12 V"), "PANEL_200W": (200, 24.3, 11.1, 40, "12 V"),
    "PANEL_250W": (250, 37.6, 8.9, 60, "roof"), "PANEL_280W": (280, 38.9, 9.6, 60, "roof"), "PANEL_300W": (300, 39.8, 10, 60, "roof"),
    "PANEL_330W": (330, 41, 10.7, 60, "roof"), "PANEL_370W": (370, 41.1, 12, 60, "roof, 120 half cells"),
    "PANEL_400W": (400, 37, 14.3, 54, "roof, 108 half cells"), "PANEL_410W": (410, 37.3, 14.6, 54, "roof, 108 half cells"),
    "PANEL_430W": (430, 38.9, 14.6, 54, "roof, 108 half cells"), "PANEL_550W": (550, 49.8, 14.5, 72, "field, 144 half cells"),
}
# open-circuit voltage of one cell over the charge in percent
OCV = {
    "LIION": ((-5, 0), (0, 3), (5, 3.45), (10, 3.55), (20, 3.65), (30, 3.7), (40, 3.75), (50, 3.81), (60, 3.88), (70, 3.97),
              (80, 4.05), (90, 4.11), (100, 4.2), (110, 4.7)),
    "LIFEPO4": ((-5, 0), (0, 2.5), (5, 3), (10, 3.2), (20, 3.25), (40, 3.29), (60, 3.31), (80, 3.33), (95, 3.36), (100, 3.45), (110, 4.2)),
    "LEAD": ((-5, 0), (0, 1.94), (25, 2.01), (50, 2.05), (75, 2.085), (100, 2.125), (110, 2.45)),
    "NIMH": ((-5, 0), (0, 1), (5, 1.17), (20, 1.24), (50, 1.28), (80, 1.33), (100, 1.41), (110, 1.47)),
}
# constant current regulators: 1N5283 to 1N5314, mA and the volts where 80 % are reached
CRD = {}
for _k, (_i, _v) in enumerate(zip(
        (.22, .24, .27, .3, .33, .39, .43, .47, .56, .62, .68, .75, .82, .91, 1, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.8, 2, 2.2, 2.4,
         2.7, 3, 3.3, 3.6, 3.9, 4.3, 4.7),
        (1, 1, 1, 1, 1, 1.05, 1.05, 1.05, 1.1, 1.13, 1.15, 1.2, 1.25, 1.29, 1.35, 1.4, 1.45, 1.5, 1.55, 1.6, 1.65, 1.75, 1.85,
         1.95, 2, 2.15, 2.25, 2.35, 2.5, 2.6, 2.75, 2.9), strict=True)):
    CRD[f"1N{5283 + _k}"] = (_i, _v, 100, "")
CRD |= {f"E-{_n}": (_i, _v, _m, "") for _n, _i, _v, _m in (
    ("101", .1, .5, 100), ("301", .3, .8, 100), ("501", .5, 1.1, 100), ("701", .7, 1.4, 100), ("102", 1, 1.7, 100),
    ("152", 1.5, 2, 100), ("202", 2, 2.3, 100), ("272", 2.7, 2.7, 100), ("352", 3.5, 3.2, 100), ("452", 4.5, 3.7, 100),
    ("562", 5.6, 4.5, 100), ("822", 8.2, 3.1, 30), ("103", 10, 3.5, 30), ("123", 12, 3.8, 30), ("153", 15, 4.3, 25), ("183", 18, 4.6, 25))}
CRD |= {"NSI45020A": (20, 1.5, 45, " for LEDs"), "NSI45025A": (25, 1.5, 45, " for LEDs"), "NSI45030A": (30, 1.5, 45, " for LEDs"),
        "NSI50350A": (350, 1.8, 50, " for LEDs"), "CL2N3": (20, 3, 90, " for LEDs"), "CL25N3": (25, 3, 90, " for LEDs")}
# switched LED drivers: ohms of the switch, largest A, supply, V at DIM for the full current, limit of the level
LEDBUCK = {"PT4115": (.6, 1.2, "6 30", 2.5, 1), "AL8805": (.25, 1, "6 36", 2.5, 1), "AL8807": (.25, 1.3, "6 36", 2.5, 1),
           "ZXLD1350": (1.5, .35, "7 30", 1.25, 2)}
# chargers for one cell: volts, factor (battery current times RPROG), largest A
CHARGERS = {"MCP73831_4V2": (4.2, 1000, .5), "MCP73832_4V2": (4.2, 1000, .5), "LTC4054": (4.2, 1000, .8), "TP4054": (4.2, 1000, .5)}
# op-amps for loudspeakers: dB, MHz, V/us, A, V from the supply, mA, supply
AUDIO = {
    "TDA2030": (90, 1.5, 8, 3.5, 2, 40, "12 36"), "TDA2030A": (80, 1.5, 8, 3.5, 2, 50, "12 44"), "TDA2040": (80, 1.5, 8, 4, 2, 45, "5 40"),
    "TDA2050": (80, 1.5, 8, 5, 2, 50, "9 50"), "TDA7294": (80, 3, 10, 10, 3, 30, "20 80"), "TDA7293": (80, 3, 15, 10, 3, 50, "24 100"),
    "LM2876": (115, 8, 9, 4, 2, 24, "20 60"), "LM3875": (120, 8, 11, 6, 2, 30, "20 84"), "LM3876": (120, 8, 11, 6, 2, 30, "24 84"),
}
# isolators: inputs at side 1, inputs at side 2, ns, output without a supply at the input, supply, maker's word
ISOLATORS = {}
for _name, _f, _r, _td, _hi, _sup in (
        ("ADUM1100", 1, 0, 10.5, 1, "3 5.5"), ("ADUM1200", 2, 0, 20, 1, "2.7 5.5"), ("ADUM1201", 1, 1, 20, 1, "2.7 5.5"),
        ("ADUM3201", 1, 1, 20, 1, "2.7 5.5"), ("ADUM1300", 3, 0, 32, 1, "2.7 5.5"), ("ADUM1301", 2, 1, 32, 1, "2.7 5.5"),
        ("ADUM1400", 4, 0, 32, 1, "2.7 5.5"), ("ADUM1401", 3, 1, 32, 1, "2.7 5.5"), ("ADUM1402", 2, 2, 32, 1, "2.7 5.5"),
        ("ISO7710", 1, 0, 11, 1, "2.25 5.5"), ("ISO7710F", 1, 0, 11, 0, "2.25 5.5"), ("ISO7720F", 2, 0, 11, 0, "2.25 5.5"),
        ("ISO7721F", 1, 1, 11, 0, "2.25 5.5"), ("ISO7730", 3, 0, 11, 1, "2.25 5.5"), ("ISO7731", 2, 1, 11, 1, "2.25 5.5"),
        ("ISO7740", 4, 0, 10.7, 1, "2.25 5.5"), ("ISO7741", 3, 1, 10.7, 1, "2.25 5.5"), ("ISO7742", 2, 2, 10.7, 1, "2.25 5.5"),
        ("ISO7740F", 4, 0, 10.7, 0, "2.25 5.5"), ("ISO7741F", 3, 1, 10.7, 0, "2.25 5.5"), ("ISO7742F", 2, 2, 10.7, 0, "2.25 5.5"),
        ("SI8610", 1, 0, 8, 0, "2.5 5.5"), ("SI8620", 2, 0, 8, 0, "2.5 5.5"), ("SI8621", 1, 1, 8, 0, "2.5 5.5"),
        ("SI8630", 3, 0, 8, 0, "2.5 5.5"), ("SI8631", 2, 1, 8, 0, "2.5 5.5"), ("SI8640", 4, 0, 8, 0, "2.5 5.5"),
        ("SI8641", 3, 1, 8, 0, "2.5 5.5"), ("SI8642", 2, 2, 8, 0, "2.5 5.5")):
    ISOLATORS[_name] = (_f, _r, _td, _hi, _sup)
# RS-485: supply, Mbit/s, driver and receiver delay in ns, rise in ns, mA, kohm at the bus, threshold of the receiver in mV
RS485 = {
    "MAX481": ("4.75 5.25", 2.5, 30, 90, 15, .5, 12, 0), "MAX483": ("4.75 5.25", .25, 800, 800, 700, .35, 12, 0),
    "MAX485": ("4.75 5.25", 2.5, 30, 90, 15, .5, 12, 0), "MAX487": ("4.75 5.25", .25, 800, 800, 700, .25, 48, 0),
    "MAX1487": ("4.75 5.25", 2.5, 30, 90, 15, .3, 48, 0), "ST485": ("4.75 5.25", 2.5, 30, 130, 15, .3, 24, 0),
    "SP485": ("4.75 5.25", 10, 30, 60, 10, .9, 12, 0), "SN65HVD3082": ("4.5 5.5", .2, 700, 75, 900, .42, 96, -100),
    "MAX3483": ("3 3.6", .25, 900, 75, 900, 1, 12, 0), "MAX3485": ("3 3.6", 10, 22, 62, 10, 1, 12, 0),
    "ADM3485": ("3 3.6", 10, 22, 65, 8, 1, 12, 0), "SP3485": ("3 3.6", 10, 20, 50, 10, 1, 12, 0),
    "SN65HVD10": ("3 3.6", 32, 8, 12, 5, 9, 24, -50), "SN65HVD11": ("3 3.6", 10, 25, 30, 20, 9, 96, -50),
    "SN65HVD12": ("3 3.6", 1, 130, 30, 100, 9, 96, -50), "SN65HVD75": ("3 3.6", 20, 9, 50, 7, .75, 96, -50),
    "THVD1410": ("3 5.5", .5, 250, 60, 300, .7, 96, -90), "THVD1429": ("3 5.5", 20, 12, 40, 10, .7, 96, -90),
}
DUPLEX = {"MAX488": (.25, 800, 800, 700, .35), "MAX490": (2.5, 30, 90, 15, .5)}
# CAN: pins, supply, ns to dominant, ns of the receiver, mA, text
CAN = {
    "MCP2551": ("old", "4.5 5.5", 50, 60, 10, "1 Mbit/s. RS to ground selects the full speed, high switches the driver off"),
    "TJA1050": ("old", "4.75 5.25", 55, 60, 7.5, "1 Mbit/s. RS is the pin S here: high = only listening"),
    "SN65HVD231": ("old3", "3 3.6", 50, 40, 10, "3.3 V, 1 Mbit/s. RS high = asleep"),
    "MCP2561": ("new", "4.5 5.5", 55, 60, 7.5, "1 Mbit/s. STB high = asleep. The pin SPLIT is left out"),
    "MCP2562": ("vio", "4.5 5.5", 55, 60, 7.5, "1 Mbit/s. VIO is the supply of the logic pins, 1.8 V to 5.5 V. STB high = asleep"),
    "TJA1051": ("new", "4.5 5.5", 55, 60, 7.5, "1 Mbit/s. STB is the pin S here: high = only listening"),
    "TJA1051T3": ("vio", "4.5 5.5", 55, 60, 7.5, "1 Mbit/s. VIO is the supply of the logic pins. STB is the pin S here: high = only listening"),
    "TCAN1042": ("new", "4.5 5.5", 50, 60, 2.5, "5 Mbit/s. STB high = asleep"),
    "TCAN1042V": ("vio", "4.5 5.5", 50, 60, 2.5, "5 Mbit/s. VIO is the supply of the logic pins. STB high = asleep"),
}
LIN = {"TJA1020": "EN is the pin NSLP here", "MCP2003": "EN is the pin CS here", "TLIN1029": "EN high = awake"}
# current sensors: mV for each ampere at the nominal supply, offset as share of it, nominal supply, milliohms, kHz, mA, limit in A, both ways
AMPS = {}
for _n, _mv, _a, _b in (("05AB", 400, 5, 1), ("10AB", 200, 10, 1), ("20AB", 100, 20, 1), ("10AU", 400, 10, 0), ("20AU", 200, 20, 0), ("40AU", 100, 40, 0)):
    AMPS[f"ACS723_{_n}"] = (_mv, .5 if _b else .1, 5, .65, 80, 10, _a, _b)
for _n, _mv, _a, _b in (("2P5AB", 800, 2.5, 1), ("05AB", 400, 5, 1), ("10AB", 200, 10, 1), ("20AB", 100, 20, 1), ("30AB", 66, 30, 1), ("10AU", 400, 10, 0), ("20AU", 200, 20, 0), ("30AU", 133, 30, 0)):
    AMPS[f"ACS724_{_n}"] = (_mv, .5 if _b else .1, 5, 1.2, 120, 10, _a, _b)
for _n, _mv, _a, _b in (("10AB", 132, 10, 1), ("20AB", 66, 20, 1), ("30AB", 44, 30, 1), ("10AU", 264, 10, 0), ("20AU", 132, 20, 0), ("30AU", 88, 30, 0)):
    AMPS[f"ACS725_{_n}"] = (_mv, .5 if _b else .1, 3.3, 1.2, 120, 10, _a, _b)
for _n, _mv, _a, _b in (("050B", 40, 50, 1), ("100B", 20, 100, 1), ("150B", 13.3, 150, 1), ("200B", 10, 200, 1), ("050U", 60, 50, 0), ("100U", 40, 100, 0), ("150U", 26.7, 150, 0), ("200U", 20, 200, 0)):
    AMPS[f"ACS758_{_n}"] = (_mv, .5 if _b else .12, 5, .1, 120, 10, _a, _b)
AMPS |= {"ACS711_12AB": (110, .5, 3.3, .6, 100, 4, 12.5, 1), "ACS711_25AB": (55, .5, 3.3, .6, 100, 4, 25, 1)}
# sensors whose output is a share of the supply: factor, offset, smallest and largest value, unit, supply, mA, ohms, text
RATIO = {
    "MPX5010": (.09, .04, 0, 10, "kPa", 5, 5, "Pressure sensor, 0 to 10 kPa"), "MPX5050": (.018, .04, 0, 50, "kPa", 5, 7, "Pressure sensor, 0 to 50 kPa"),
    "MPX5100": (.009, .04, 0, 100, "kPa", 5, 7, "Pressure sensor, 0 to 100 kPa"), "MPX5500": (.0018, .04, 0, 500, "kPa", 5, 7, "Pressure sensor, 0 to 500 kPa"),
    "MPX5700": (.0012858, .04, 0, 700, "kPa", 5, 7, "Pressure sensor, 0 to 700 kPa"), "MPX4115A": (.009, -.095, 15, 115, "kPa", 5.1, 7, "Absolute pressure sensor for weather and height, 15 to 115 kPa"),
    "MPX4250A": (.004, -.04, 20, 250, "kPa", 5.1, 7, "Absolute pressure sensor for engines, 20 to 250 kPa"),
    "MPXV7002": (.2, .5, -2, 2, "kPa", 5, 10, "Pressure sensor for the flow of air, -2 to 2 kPa"), "MPXV7007": (.057, .5, -7, 7, "kPa", 5, 7, "Pressure sensor, -7 to 7 kPa"),
    "MPXV5004": (.2, .2, 0, 3.92, "kPa", 5, 10, "Pressure sensor for levels of water, 0 to 3.9 kPa"),
    "HIH4000": (.0062, .16, 0, 100, "%", 5, .2, "Humidity sensor, 0 to 100 %"), "HIH5030": (.00636, .1515, 0, 100, "%", 3.3, .2, "Humidity sensor, 0 to 100 %"),
}
# pressure bridges: mV at the largest pressure and 10 V, kPa
BRIDGES = {"MPX2010": (25, 10), "MPX2050": (40, 50), "MPX2100": (40, 100), "MPX2200": (40, 200)}
# light-dependent resistors: kohm at 10 lux, exponent
LDRS = {"GL5516": (7.5, .5), "GL5528": (15, .6), "GL5537": (25, .6), "GL5539": (45, .7), "GL5549": (90, .8)}
# relays: volts, ohms of the coil, ms on, ms off, contact A, text
RELAYS = {
    "JQC3FF_5": (5, 70, 10, 5, 10, "JQC-3FF"), "JQC3FF_12": (12, 400, 10, 5, 10, "JQC-3FF"), "JQC3FF_24": (24, 1600, 10, 5, 10, "JQC-3FF"),
    "HF115F_5": (5, 62, 15, 8, 16, "HF115F"), "HF115F_12": (12, 360, 15, 8, 16, "HF115F"), "HF115F_24": (24, 1440, 15, 8, 16, "HF115F"),
    "TQ2_5": (5, 178, 3, 3, 1, "TQ2, one of two contacts"), "TQ2_12": (12, 1028, 3, 3, 1, "TQ2, one of two contacts"), "TQ2_24": (24, 2880, 3, 3, 1, "TQ2, one of two contacts"),
    "REED_5": (5, 500, .5, .2, .5, "reed relay"), "REED_12": (12, 1000, .5, .2, .5, "reed relay"), "REED_24": (24, 2150, .5, .2, .5, "reed relay"),
}
# MOSFET relays: ohms, volts, A, mA of the LED, ms on, ms off
PHOTOMOS = {"CPC1017N": (16, 60, .1, 1, 3, 1), "TLP222A": (1, 60, .5, 3, .8, .1), "AQV212": (.34, 60, .55, 1, .65, .08), "AQV252": (.08, 60, 2.5, .6, 1.1, .05),
            "AQY212": (.83, 60, .55, 1, 1, .05), "AQY210": (18, 350, .13, 1, .5, .08), "AQV214": (30, 400, .12, 1, .3, .05), "TLP240A": (.035, 60, 4, 2, 2, .2)}
GDT = {"GDT_90": 90, "GDT_150": 150, "GDT_230": 230, "GDT_350": 350, "GDT_470": 470, "GDT_600": 600}
# Peltier modules: volts for each kelvin, ohms, watts for each kelvin, A
PELTIERS = {"TEC1_12703": (.0509, 3.3, .32, 3), "TEC1_12704": (.0509, 2.5, .41, 4), "TEC1_12706": (.0509, 1.98, .5, 6), "TEC1_12710": (.0509, 1.08, .82, 10),
            "TEC1_12715": (.0509, .78, 1.2, 15)}
# step-up converters: V at FB, kHz, A, ohms of the switch, mA, supply from, to, V of the switch, text
BOOSTS = {"MT3608": (.6, 1200, 4, .08, 1.6, 2, 24, 28), "SX1308": (.6, 1200, 4, .08, 1.6, 2, 24, 28), "XL6009": (1.25, 400, 4, .2, 2.5, 5, 32, 60)}

GENERAL = """* Devices for SimpleSpice, written by tools/make_devices.py. Do not change this file by hand.
*
* Made from typical values, most of them from memory and not from the datasheets.
"""

CIRCUITS = """* --- batteries that run empty. V(soc) is 1 when full. Speed makes the time of the charge run faster
.subckt SSP_CELL p n s soc params: Cap=3 SoC=50 Ri=40m Speed=1
* s has the percent, and the caller sets the voltage between o and n from it
Vs p p1 0
R1 p1 p2 {0.6*Ri}
R2 p2 n {0.4*Ri}
C2 p2 n {20/(Speed*0.4*Ri)}
Bq 0 q I=u(time-1p)*I(Vs)
Cq q 0 {36*Cap/Speed}
Rq q 0 1T
Bs s 0 V=min(max({SoC}+V(q),-5),110)
Bo soc 0 V=min(max(V(s)/100,0),1)
.ends
* --- chargers
.subckt SSP_CHARGER vin gnd bat prog stat done params: Vreg=4.2 K=1000 Iq=0.2m
* STAT sinks current while it charges, DONE when the cell is full
X1 vin gnd ok SSP_UVLO Von=3.7 Voff=3.5
A1 bat gnd 0 0 0 0 lv 0 SCHMITT Vt={0.67*Vreg} Vh=50m
Bp p gnd V=V(ok)*(0.1+0.9*V(lv))
Vp p prog 0
Rp prog gnd 10Meg
Bc vin bat I=V(ok)*V(run)*min({K}*max(I(Vp),0),100*max({Vreg}-V(bat,gnd),0))*tanh(max(V(vin,bat)-50m,0)*4)
Bt t 0 V=(V(lv)>0.5 && V(bat,gnd)>{0.965*Vreg} && 100*max({Vreg}-V(bat,gnd),0)<{0.1*K}*max(I(Vp),1u))?V(ok):0
A2 t 0 0 0 0 0 t1 0 BUF Td=1m
A3 t t1 0 0 0 0 set 0 AND
Br r 0 V=(V(bat,gnd)<{0.964*Vreg} || V(ok)<0.5)?1:0
A4 set r 0 0 0 run full 0 SRFLOP Trise=10u
Bs stat gnd I=V(ok)*V(run)*V(stat,gnd)/50
Bd done gnd I=V(ok)*V(full)*V(done,gnd)/50
R1 stat gnd 100Meg
R2 done gnd 100Meg
R3 bat gnd 10Meg
Iq vin gnd {Iq}
.ends
.subckt CHARGER vin gnd bat prog chrg stdby params: Vreg=4.2 K=1000
X1 vin gnd bat prog chrg stdby SSP_CHARGER Vreg={Vreg} K={K}
.ends
.subckt TP4056 temp prog gnd vcc bat stdby chrg ce
Rt temp gnd 100Meg
Rc vcc ce 1Meg
* TEMP at ground is off; else the charge stops outside of 45 to 80 percent of VCC
Be e 0 V=(V(ce,gnd)>1.2 && (V(temp,gnd)<0.1 || (V(temp,gnd)>0.45*V(vcc,gnd) && V(temp,gnd)<0.8*V(vcc,gnd))))?1:0
Bv v gnd V=V(vcc,gnd)*V(e)
Vv v v1 0
Bi vcc gnd I=I(Vv)
X1 v1 gnd bat prog chrg stdby SSP_CHARGER K=1200
.ends
* --- protection of one lithium cell
.subckt DW01A od cs oc td vcc gnd
Bq vcc gnd I=3u*tanh(max(V(vcc,gnd),0))
Rt td gnd 100Meg
Rcs cs gnd 10Meg
Ba a 0 V=V(vcc,gnd)
* too full: 4.3 V, until 4.1 V. Empty: 2.4 V, until 3 V. Each with its delay
A1 a 0 0 0 0 0 x1 0 SCHMITT Vt=4.2 Vh=0.1
R1 x1 x2 1Meg
C1 x2 0 115n
A2 x2 0 0 0 0 noc 0 0 SCHMITT Vt=0.5 Vh=0.01
A3 a 0 0 0 0 y1 0 0 SCHMITT Vt=2.7 Vh=0.3
Bc i1 0 V=u(time-1p)*((V(cs,gnd)>0.15)?1:0)
R2 i1 i2 1Meg
C2 i2 0 14n
Bs s1 0 V=u(time-1p)*((V(cs,gnd)>1.35)?1:0)
R3 s1 s2 1Meg
C3 s2 0 7p
R4 y1 y2 1Meg
C4 y2 0 58n
Bo b 0 V=max(max(V(y2),V(i2)),V(s2))
A4 b 0 0 0 0 nod 0 0 SCHMITT Vt=0.5 Vh=0.01
Bd od gnd V=V(nod)*V(vcc,gnd)
Be oc gnd V=V(noc)*V(vcc,gnd)+(1-V(noc))*min(V(cs,gnd),0)
.ends
.subckt FS8205A s1 g1 d g2 s2
M1 d g1 s1 MF
M2 d g2 s2 MF
.model MF VDMOS(nchan Vto=0.9 Kp=60 Rs=5m Rd=9m Ksubthres=60m Rg=2 Cgs=550p Cgdmax=300p Cgdmin=60p Cjo=150p Is=1e-10 Rb=10m Bv=21 Ibv=1m)
.ends
* --- constant currents
.subckt CRD a k params: I=10m Vk=2 Vmax=100
Bi a k I=V(a,k)>0?{I}*tanh(V(a,k)*{1.0986/Vk}):0
D1 k a DB
.model DB D(Is=1e-12 N=1 Rs=1)
.ends
"""

MORE = """* --- amplifiers for loudspeakers with a fixed gain
.subckt SSP_HALF_AMP inp inn vs gnd out params: G=50 Hi=1.5 Lo=1.5 Imax=1.5 Ro=0.3 Bw=100k Iq=7m Rin=150k
R1 inp gnd {Rin}
R2 inn gnd {Rin}
Bx x 0 V=0.5*V(vs,gnd)+{G}*V(inp,inn)
Rx x y 1k
Cx y 0 {1/(6283.1853*Bw)}
Bo o gnd V=min(max(V(y),{Lo}),max(V(vs,gnd)-{Hi},{Lo}))
Ro o ol {Ro}
Bl ol out I={Imax}*tanh(V(ol,out)*10)
Rl out gnd 1Meg
Bq vs gnd I={Iq}*tanh(max(V(vs,gnd),0))+max(V(ol,out)>0?{Imax}*tanh(V(ol,out)*10):0,0)
.ends
.subckt SSP_BRIDGE_AMP x vs gnd outp outn params: Hi=0.5 Lo=0.5 Imax=2 Ro=0.2 Eff=0 Iq=4m
* x is the signal between the outputs
Bp p gnd V=min(max(0.5*V(vs,gnd)+0.5*V(x),{Lo}),max(V(vs,gnd)-{Hi},{Lo}))
Bn n gnd V=min(max(0.5*V(vs,gnd)-0.5*V(x),{Lo}),max(V(vs,gnd)-{Hi},{Lo}))
R1 p p1 {Ro}
R2 n n1 {Ro}
Bl1 p1 outp I={Imax}*tanh(V(p1,outp)*10)
Bl2 n1 outn I={Imax}*tanh(V(n1,outn)*10)
* class AB takes the current of the load from the supply, class D only its power
Bq vs gnd I={Iq}*tanh(max(V(vs,gnd),0))+(1-{Eff})*{Imax}*abs(tanh(V(p1,outp)*10))+{Eff}*1.1*abs(V(p,n)*{Imax}*tanh(V(p1,outp)*10))/max(V(vs,gnd),1)
R3 outp gnd 1Meg
R4 outn gnd 1Meg
.ends
.subckt LM380 inp inn vs gnd out
X1 inp inn vs gnd out SSP_HALF_AMP G=50 Hi=2 Lo=2 Imax=1.3 Iq=7m
.ends
.subckt LM384 inp inn vs gnd out
X1 inp inn vs gnd out SSP_HALF_AMP G=50 Hi=2 Lo=2 Imax=1.3 Iq=8.5m
.ends
.subckt TDA7052 in sgnd vs gnd outp outn
R1 in sgnd 100k
R2 sgnd gnd 100Meg
Bx x 0 V=89*V(in,sgnd)
X1 x vs gnd outp outn SSP_BRIDGE_AMP Hi=0.6 Lo=0.6 Imax=1.2 Ro=0.05
.ends
.subckt TDA2822M in1p in1n in2p in2n vs gnd out1 out2
X1 in1p in1n vs gnd out1 SSP_HALF_AMP G=89 Hi=0.5 Lo=0.3 Imax=1 Iq=3m Rin=100k
X2 in2p in2n vs gnd out2 SSP_HALF_AMP G=89 Hi=0.5 Lo=0.3 Imax=1 Iq=3m Rin=100k
.ends
.subckt PAM8403 inl inr nshdn vdd gnd loutp loutn routp routn
* class D without the switching at 260 kHz: the outputs have its average
R1 inl v 10k
R2 inr v 10k
Bv v gnd V=V(vdd,gnd)/2
R3 vdd nshdn 1Meg
Bon on 0 V=0.5+0.5*tanh((V(nshdn,gnd)-1)*20)
Bl x1 0 V=V(on)*16*V(inl,v)
Br x2 0 V=V(on)*16*V(inr,v)
X1 x1 vdd gnd loutp loutn SSP_BRIDGE_AMP Hi=0.05 Lo=0.05 Ro=0.2 Eff=1 Iq=5m
X2 x2 vdd gnd routp routn SSP_BRIDGE_AMP Hi=0.05 Lo=0.05 Ro=0.2 Eff=1 Iq=5m
.ends
.subckt TPA2005D1 inp inn nshdn vdd gnd outp outn
* the same: 300k / RI is the gain
Vp inp p 0
Vn inn n 0
Bv v gnd V=V(vdd,gnd)/2
R1 p v 1
R2 n v 1
R3 vdd nshdn 1Meg
Bon on 0 V=0.5+0.5*tanh((V(nshdn,gnd)-1)*20)
Bx x 0 V=V(on)*300k*(I(Vp)-I(Vn))
X1 x vdd gnd outp outn SSP_BRIDGE_AMP Hi=0.05 Lo=0.05 Ro=0.25 Eff=1 Iq=2.8m
.ends
* --- isolators and level shifters
.subckt SSP_ISOCH in v1 g1 v2 g2 out params: High=1 Td=10n
Bin in g1 I=1u*tanh((V(in,g1)-{High}*V(v1,g1))*10)
Bx x 0 V=V(in,g1)/max(V(v1,g1),1)
A1 x 0 0 0 0 0 a 0 SCHMITT Vt=0.5 Vh=0.1 Td={Td}
X1 v1 g1 ok SSP_UVLO Von=2 Voff=1.8
X2 v2 g2 o2 SSP_UVLO Von=2 Voff=1.8
Bs s 0 V=V(ok)*V(a)+(1-V(ok))*{High}
A2 s 0 0 0 0 0 q 0 BUF Ref=0.5 Trise=2n
Bp v2 out I=V(o2)*max(V(q),0)*30m*tanh(V(v2,out)/1.5)
Bn out g2 I=V(o2)*max(1-V(q),0)*30m*tanh(V(out,g2)/1.5)
Rz out g2 10Meg
Rin in g1 1G
Cz out g2 10p
.ends
.subckt SSP_I2CISO s1 v1 g1 s2 v2 g2 params: Td=150n
* side 1 pulls down to 0.75 V only and sees less than 0.5 V as low: so it does not hold itself
Ra1 s1 g1 100Meg
Ra2 s2 g2 100Meg
A1 s1 g1 0 0 0 l1 0 0 SCHMITT Vt=0.55 Vh=0.05 Td={Td} Trise=10n
Bx x 0 V=V(s2,g2)/max(V(v2,g2),1)
A2 x 0 0 0 0 l2 0 0 SCHMITT Vt=0.45 Vh=0.05 Td={Td} Trise=10n
Bo2 s2 g2 I=V(l1)*V(ok)*60m*tanh(V(s2,g2)*3)
Bo1 s1 g1 I=V(l2)*V(ok)*20m*tanh(max(V(s1,g1)-0.72,0)*5)
Bok ok 0 V=(V(v1,g1)>2.5 && V(v2,g2)>2.5)?1:0
.ends
.subckt ADUM1250 vdd1 sda1 scl1 gnd1 vdd2 sda2 scl2 gnd2
X1 sda1 vdd1 gnd1 sda2 vdd2 gnd2 SSP_I2CISO
X2 scl1 vdd1 gnd1 scl2 vdd2 gnd2 SSP_I2CISO
Bq1 vdd1 gnd1 I=2.8m*tanh(max(V(vdd1,gnd1),0))
Bq2 vdd2 gnd2 I=2.7m*tanh(max(V(vdd2,gnd2),0))
R1 gnd1 0 1T
R2 gnd2 0 1T
.ends
.subckt ISO1540 vdd1 sda1 scl1 gnd1 vdd2 sda2 scl2 gnd2
X1 sda1 vdd1 gnd1 sda2 vdd2 gnd2 SSP_I2CISO Td=80n
X2 scl1 vdd1 gnd1 scl2 vdd2 gnd2 SSP_I2CISO Td=80n
Bq1 vdd1 gnd1 I=2.4m*tanh(max(V(vdd1,gnd1),0))
Bq2 vdd2 gnd2 I=1.7m*tanh(max(V(vdd2,gnd2),0))
R1 gnd1 0 1T
R2 gnd2 0 1T
.ends
.subckt PCA9306 vref1 sda1 scl1 gnd vref2 sda2 scl2 en
* two transistors whose gates EN holds one threshold above VREF1
M0 en en vref1 gnd MP
M1 sda2 en sda1 gnd MP
M2 scl2 en scl1 gnd MP
R1 vref2 gnd 100Meg
R2 en gnd 100Meg
.model MP NMOS(Level=1 Vto=0.6 Kp=0.1 Lambda=0 Cgso=0 Cgdo=0)
C1 sda1 gnd 4p
C2 sda2 gnd 4p
C3 scl1 gnd 4p
C4 scl2 gnd 4p
.ends
* --- buses
.subckt SSP_485OUT d en a b vcc gnd params: Td=30n Tr=15n
A1 d gnd 0 0 0 dn dp 0 SCHMITT Vt=1.4 Vh=0.1 Td={Td} Trise={Tr}
Bap vcc a I=V(en)*V(dp)*200m*tanh(max(V(vcc,a),0)/4)
Ban a gnd I=V(en)*V(dn)*200m*tanh(max(V(a,gnd),0)/4)
Bbp vcc b I=V(en)*V(dn)*200m*tanh(max(V(vcc,b),0)/4)
Bbn b gnd I=V(en)*V(dp)*200m*tanh(max(V(b,gnd),0)/4)
.ends
.subckt SSP_485IN a b r on vcc gnd params: Td=90n Rb=12k Vt=0 Vh=35m
Ra a gnd {Rb}
Rb b gnd {Rb}
Ca a gnd 15p
Cb b gnd 15p
A3 a b 0 0 0 rn rp 0 SCHMITT Vt={Vt} Vh={Vh} Td={Td} Trise=5n
Brh vcc r I=V(on)*V(rp)*50m*tanh(V(vcc,r)/1.9)
Brl r gnd I=V(on)*V(rn)*50m*tanh(V(r,gnd)/1.25)
Rr r gnd 10Meg
Cr r gnd 10p
.ends
.subckt SSP_RS485 r nre de d a b vcc gnd params: Td=30n Tr=90n Trise=15n Iq=0.5m Rb=12k Vt=0
Bq vcc gnd I={Iq}*tanh(max(V(vcc,gnd),0))
Rd d vcc 2Meg
Rde de gnd 2Meg
Rre nre vcc 2Meg
A2 de gnd 0 0 0 0 en 0 SCHMITT Vt=1.4 Vh=0.1 Td=30n Trise=15n
A4 nre gnd 0 0 0 on 0 0 SCHMITT Vt=1.4 Vh=0.1 Td=20n
X1 d en a b vcc gnd SSP_485OUT Td={Td} Tr={Trise}
X2 a b r on vcc gnd SSP_485IN Td={Tr} Rb={Rb} Vt={Vt}
.ends
.subckt SSP_RS485D r d a b y z vcc gnd params: Td=30n Tr=90n Trise=15n Iq=0.5m
Bq vcc gnd I={Iq}*tanh(max(V(vcc,gnd),0))
Rd d vcc 2Meg
Von on 0 1
X1 d on y z vcc gnd SSP_485OUT Td={Td} Tr={Trise}
X2 a b r on vcc gnd SSP_485IN Td={Tr}
Ry y gnd 1Meg
Rz z gnd 1Meg
.ends
.subckt SSP_CAN d r off canh canl vcc gnd vio params: Vc=2.5 Vd=0.5 Td=50n Tr=60n Iq=5m
Bq vcc gnd I={Iq}*tanh(max(V(vcc,gnd),0))
Rd d vio 50k
Roff off gnd 200k
Bc c gnd V={Vc}*tanh(max(V(vcc,gnd),0))
R1 canh c 30k
R2 canl c 30k
Bd d1 0 V=V(d,gnd)/max(V(vio,gnd),1)
A1 d1 0 0 0 0 x 0 0 SCHMITT Vt=0.45 Vh=0.05 Td={Td} Trise=35n
Bon on 0 V=0.5-0.5*tanh((V(off,gnd)/max(V(vio,gnd),1)-0.5)*20)
Bh vcc h I=V(x)*V(on)*100m*tanh(max(V(vcc,h)-{Vd},0)/1.1)
Vh h canh 0
Bl canl gnd I=V(x)*V(on)*100m*tanh(max(V(canl,gnd)-{Vd},0)/1.1)
A2 canh canl 0 0 0 low hi 0 SCHMITT Vt=0.7 Vh=0.05 Td={Tr} Trise=10n
Bro r gnd I=V(hi)*50m*tanh(V(r,gnd)/1.25)
Brh vio r I=V(low)*50m*tanh(V(vio,r)/1.9)
Rr r gnd 10Meg
Cr r gnd 10p
Ch canh gnd 32p
Cl canl gnd 32p
Rv vio gnd 10Meg
.ends
.subckt SSP_LIN rxd en txd lin vs gnd
Bq vs gnd I=(5u+1m*V(on))*tanh(max(V(vs,gnd),0))
Re en gnd 350k
Rt txd gnd 350k
A1 en gnd 0 0 0 0 on 0 SCHMITT Vt=1.4 Vh=0.3
A2 txd gnd 0 0 0 low 0 0 SCHMITT Vt=1.4 Vh=0.2 Td=5u Trise=8u
D1 vs p DL
R1 p lin 30k
.model DL D(Is=1e-12 Rs=1)
Bl lin gnd I=V(low)*V(on)*100m*tanh(max(V(lin,gnd)-0.6,0)/1.5)
Bx x 0 V=V(lin,gnd)/max(V(vs,gnd),1)
A3 x 0 0 0 0 rl 0 0 SCHMITT Vt=0.5 Vh=0.07 Td=4u
Br rxd gnd I=V(rl)*V(on)*20m*tanh(V(rxd,gnd)*4)
Rr rxd gnd 10Meg
C1 lin gnd 30p
.ends
.subckt SSP_1488 a b vcc vee gnd out
Ra a x1 1Meg
Rb b x2 1Meg
Vx1 x1 x0 0
Vx2 x2 x0 0
Vx0 x0 gnd 5
Bn n 0 V=min(V(a,gnd),V(b,gnd))
A1 n 0 0 0 0 h l 0 SCHMITT Vt=1.4 Vh=0.1 Td=200n Trise=100n
Bh vcc out I=V(h)*10m*tanh(max(V(vcc,out)-1.5,0)*2)
Bl out vee I=V(l)*10m*tanh(max(V(out,vee)-1.5,0)*2)
Rz out gnd 1Meg
Cz out gnd 100p
.ends
.subckt MC1488 a1 a2 b2 a3 b3 a4 b4 o1 o2 o3 o4 vcc gnd vee
X1 a1 a1 vcc vee gnd o1 SSP_1488
X2 a2 b2 vcc vee gnd o2 SSP_1488
X3 a3 b3 vcc vee gnd o3 SSP_1488
X4 a4 b4 vcc vee gnd o4 SSP_1488
Iq vcc vee 15m
.ends
.subckt SSP_1489 in vcc gnd out params: Vt=1 Vh=0.25
Ri in gnd 4k
A1 in gnd 0 0 0 h l 0 SCHMITT Vt={Vt} Vh={Vh} Td=40n Trise=50n
Bh vcc out I=V(h)*V(vcc,out)/5k
Bl out gnd I=V(l)*20m*tanh(V(out,gnd)*5)
Rz out gnd 10Meg
Cz out gnd 10p
.ends
.subckt MC1489 a1 a2 a3 a4 o1 o2 o3 o4 vcc gnd
X1 a1 vcc gnd o1 SSP_1489
X2 a2 vcc gnd o2 SSP_1489
X3 a3 vcc gnd o3 SSP_1489
X4 a4 vcc gnd o4 SSP_1489
Iq vcc gnd 16m
.ends
.subckt MC1489A a1 a2 a3 a4 o1 o2 o3 o4 vcc gnd
X1 a1 vcc gnd o1 SSP_1489 Vt=1.35 Vh=0.5
X2 a2 vcc gnd o2 SSP_1489 Vt=1.35 Vh=0.5
X3 a3 vcc gnd o3 SSP_1489 Vt=1.35 Vh=0.5
X4 a4 vcc gnd o4 SSP_1489 Vt=1.35 Vh=0.5
Iq vcc gnd 16m
.ends
.subckt AM26C31 a1 a2 a3 a4 g ng y1 z1 y2 z2 y3 z3 y4 z4 vcc gnd
Be on 0 V=(V(g,gnd)>1.4 || V(ng,gnd)<1.4)?1:0
R1 g gnd 1Meg
R2 ng gnd 1Meg
""" + "".join(f"R{k}a a{k} gnd 1Meg\nX{k} a{k} on y{k} z{k} vcc gnd SSP_485OUT Td=7n Tr=5n\nR{k}y y{k} gnd 1Meg\nR{k}z z{k} gnd 1Meg\n" for k in range(1, 5)) + """Iq vcc gnd 1.5m
.ends
.subckt AM26C32 a1 b1 a2 b2 a3 b3 a4 b4 g ng y1 y2 y3 y4 vcc gnd
Be on 0 V=(V(g,gnd)>1.4 || V(ng,gnd)<1.4)?1:0
R1 g gnd 1Meg
R2 ng gnd 1Meg
""" + "".join(f"X{k} a{k} b{k} y{k} on vcc gnd SSP_485IN Td=17n Rb=17k Vh=30m\n" for k in range(1, 5)) + """Iq vcc gnd 10m
.ends
* --- sensors
.subckt SSP_AMPS ipp ipn vcc i gnd params: R=1m G=0.1 Off=0.5 Bw=80k Iq=10m
Rp ipp a {R}
Vi a ipn 0
Bq vcc gnd I={Iq}*tanh(max(V(vcc,gnd),0))
Bi i gnd V=min(max(V(vcc,gnd)*({Off}+{G}*I(Vi))*tanh(max(V(vcc,gnd)-2,0)*5),0.02),max(V(vcc,gnd)-0.02,0.02))
.ends
.subckt SSP_RATIO vcc out gnd params: K=0.01 Off=0.04 X=0 Lo=0 Hi=100 Iq=7m T=1m
Bq vcc gnd I={Iq}*tanh(max(V(vcc,gnd),0))
Bi i 0 V=min(max(V(vcc,gnd)*({K}*min(max({X},{Lo}),{Hi})+{Off}),0.02),max(V(vcc,gnd)-0.1,0.02))
Ri i f 1k
Ci f 0 {T/1000}
Bo o gnd V=V(f)
Ro o out 10
Rl out gnd 1Meg
.ends
.subckt SSP_BRIDGE vp vn sp sn params: R=350 K=0
* K is the change of each resistor
R1 vp sp {R*(1-K)}
R2 sp vn {R*(1+K)}
R3 vp sn {R*(1+K)}
R4 sn vn {R*(1-K)}
.ends
.subckt LOADCELL vp vn sp sn params: Load=0.5 S=2m R=350
X1 vp vn sp sn SSP_BRIDGE R={R} K={Load*S}
.ends
.subckt STRAINGAUGE a b params: R=120 K=2 Strain=500
R1 a b {R*(1+K*Strain*1e-6)}
.ends
.subckt FSR402 a b params: Force=1
* newtons
R1 a b {Force>0.02?1/(1/(8k*Force**-0.9+150)+1e-7):10Meg}
.ends
.subckt NI100 a b params: dT=0
B1 a b I=V(a,b)/(100*(1+5.485e-3*(temper+{dT})+6.65e-6*(temper+{dT})**2+2.805e-11*(temper+{dT})**4))
.ends
.subckt NI1000 a b params: dT=0
B1 a b I=V(a,b)/(1000*(1+5.485e-3*(temper+{dT})+6.65e-6*(temper+{dT})**2+2.805e-11*(temper+{dT})**4))
.ends
.subckt CU50 a b params: dT=0
B1 a b I=V(a,b)/(50*(1+4.28e-3*(temper+{dT})))
.ends
.subckt PT500 a b params: dT=0
X1 a b PTR R0=500 dT={dT}
.ends
.subckt SSP_ACCEL vcc gnd o1 o2 o3 params: S=0.1 X=0 Y=0 Z=0 Iq=0.35m
* S is the share of the supply for each g
Bq vcc gnd I={Iq}*tanh(max(V(vcc,gnd),0))
B1 a gnd V=V(vcc,gnd)*min(max(0.5+{S*X},0.04),0.96)
B2 b gnd V=V(vcc,gnd)*min(max(0.5+{S*Y},0.04),0.96)
B3 c gnd V=V(vcc,gnd)*min(max(0.5+{S*Z},0.04),0.96)
R1 a o1 32k
R2 b o2 32k
R3 c o3 32k
.ends
.subckt ADXL335 vcc gnd xout yout zout params: X=0 Y=0 Z=1
X1 vcc gnd xout yout zout SSP_ACCEL S=0.1 X={X} Y={Y} Z={Z}
.ends
.subckt ADXL203 vcc gnd xout yout params: X=0 Y=0
X1 vcc gnd xout yout nc SSP_ACCEL S=0.2 X={X} Y={Y} Iq=0.7m
R1 nc gnd 1Meg
.ends
.subckt TEMT6000 c e params: Lux=100
Bp c b I={Lux}*2.5n*tanh(max(V(c,b)+0.5,0)*10)
Q1 c b e QN
Rb b e 1G
.model QN NPN(Is=1e-14 Bf=200 Vaf=100 Cje=5p Cjc=5p Tf=5n Rc=20)
.ends
.subckt OPT101 vs gnd out params: Light=1
* microwatts on the photodiode, 0.45 A/W into 1 megohm
Bq vs gnd I=120u*tanh(max(V(vs,gnd),0))
Bi i 0 V=min(7.5m+0.45*max({Light},0),max(V(vs,gnd)-1.15,0))
Ri i f 1k
Ci f 0 11.37n
Bo o gnd V=V(f)
Ro o out 50
Rl out gnd 10Meg
.ends
.subckt GASSENSOR h1 h2 a b params: PPM=100 R0=10k N=0.45 Rh=33
* R0 is the resistance at 1000 ppm
R1 h1 h2 {Rh}
R2 a b {R0*(1000/max(PPM,1))**N}
.ends
.subckt LVDT p1 p2 s1 ct s2 params: X=0.5 G=0.5 Lp=10m Rp=100
* X from -1 to 1 is the place of the core, G the output for each volt at X = 1
Rp p1 a {Rp}
Vp a b 0
Lp b p2 {Lp}
B1 s1 c1 V={0.5+0.5*X}*{G}*V(b,p2)
B2 ct c2 V={0.5-0.5*X}*{G}*V(b,p2)
R1 c1 ct 50
R2 c2 s2 50
Rg ct 0 1G
.ends
.subckt ELECTRET p n params: Pa=0.1 F=1k S=3u
* a transistor whose current follows the sound: S ampere for each pascal
Bi p n I=(0.3m+{S*Pa*1.41421356}*sin(6.28318530718*{F}*time))*tanh(max(V(p,n),0)*3)
C1 p n 30p
R1 p n 100k
.ends
.subckt PIEZO a b params: F=4k C=20n Q=15
* the plate has a mechanical resonance at F
C1 a b {C}
R1 a b 10Meg
L2 a x {10/(C*(6.28318530718*F)**2)}
C2 x y {C/10}
R2 y b {10/(6.28318530718*F*C*Q)}
.ends
.subckt CURRENTTRAFO p1 p2 s1 s2 params: N=1000 Lm=10 Rs=50
* one turn through the core
Vp p1 x 0
Ls s1 s2 {Lm}
Bs s2 s1 I=I(Vp)/{N}
Rs s1 s2 1Meg
Rw x p2 10u
R1 s2 0 1G
.ends
.subckt SCT013_000 p1 p2 s1 s2
X1 p1 p2 s1 s2 CURRENTTRAFO N=2000 Lm=8
.ends
.subckt SCT013_030 p1 p2 s1 s2
X1 p1 p2 s1 s2 CURRENTTRAFO N=1860 Lm=8
Rb s1 s2 62
.ends
.subckt LA55P ipp ipn vcc vee out
Rp ipp a 50u
Vi a ipn 0
Rf 0 f 1k
Bf 0 f I=1m*I(Vi)
Cf f 0 0.8n
Bo vcc x I=max(V(f),0)/1000*tanh(max(V(vcc,out)-0.8,0)*2)
Bn x vee I=max(-V(f),0)/1000*tanh(max(V(out,vee)-0.8,0)*2)
Vx x out 0
Iq vcc vee 10m
R1 out vee 1G
.ends
.subckt LTS25NP ipp ipn vcc out gnd
Rp ipp a 180u
Vi a ipn 0
Bi i gnd V=min(max(0.5*V(vcc,gnd)+0.025*I(Vi),0.5),max(V(vcc,gnd)-0.5,0.5))
Ri i f 1k
Ci f gnd 0.8n
Bo o gnd V=V(f,gnd)
Ro o out 1
Iq vcc gnd 28m
.ends
* --- parts of everyday
.subckt GDT a b params: V=230 Arc=15
Bx 0 x I=1u*(0.5+0.5*tanh((max(abs(V(a,b))/{V},3*V(x)*tanh(abs(I(Vs))/0.3))-1)*40)-V(x))
C1 x 0 0.05p
R1 x 0 1T
Vs a m 0
Ba m b I=V(m,b)/1G+(0.5+0.5*tanh((V(x)-0.5)*30))*tanh(V(m,b)/2)*max(abs(V(m,b))-{Arc},0)/0.05
C2 a b 1p
.ends
.subckt PELTIER p n qc params: Se=50.9m R=2 K=0.5 Tc=25 Th=25
* V(qc) has the watts that it takes from the cold side
Vs p x 0
R1 x y {R}
V1 y n {Se*(Th-Tc)}
Bq qc 0 V={Se*(Tc+273.15)}*I(Vs)-{0.5*R}*I(Vs)*I(Vs)-{K*(Th-Tc)}
R2 qc 0 1G
.ends
.subckt PHOTOMOS a k d1 d2 params: Ron=1 Ift=1m Ton=1m Toff=0.1m
D1 a x LED
Vs x k 0
.model LED D(Is=1e-16 N=1.5 Rs=3 Bv=6)
A1 i 0 0 0 0 0 on 0 SCHMITT Vt={0.9*Ift*1000} Vh={0.1*Ift*1000}
Bi i 0 V=1000*I(Vs)
Bc 0 c I=V(on)*1u*(1.05-V(c))-(1-V(on))*{Ton/Toff}*1u*V(c)
C1 c 0 {1.5e-6*Ton}
R1 c 0 1T
Bs d1 d2 I=V(d1,d2)*((0.5+0.5*tanh((V(c)-0.5)*20))/{Ron}+1n)
R2 k 0 1T
R3 d2 0 1T
.ends
.subckt ROTARY6 com p1 p2 p3 p4 p5 p6 params: Pos=1
""" + "".join(f"R{k} com p{k} {{abs(Pos-{k})<0.5?10m:1G}}\n" for k in range(1, 7)) + """.ends
.subckt DIPSWITCH4 a1 a2 a3 a4 b1 b2 b3 b4 params: S1=0 S2=0 S3=0 S4=0
""" + "".join(f"R{k} a{k} b{k} {{S{k}>0.5?50m:1G}}\n" for k in range(1, 5)) + """.ends
.subckt SSP_DOTBAR l1 l2 l3 l4 l5 l6 l7 l8 l9 l10 sig rlo rhi refout adj mode vp vm params: T1=0.1 T2=0.2 T3=0.3 T4=0.4 T5=0.5 T6=0.6 T7=0.7 T8=0.8 T9=0.9
Bq vp vm I=2.4m*tanh(max(V(vp,vm),0))
Bref vp refo I=min(max(1.28-V(refo,adj),0)*10,20m)*tanh(max(V(vp,refo),0)*3)
Vm refo refout 0
Iadj vp adj 75u
R0 sig vm 20k
Rh rhi rlo 10k
Rmode mode vm 10Meg
Bm m 0 V=0.5+0.5*tanh((V(mode,vp)+0.1)*40)
V11 s11 0 0
""" + "".join(f"Bs{k} s{k} 0 V=0.5+0.5*tanh((V(sig,rlo)-{'1' if k == 10 else '{T%d}' % k}*V(rhi,rlo))*300)\n"
              f"Bl{k} l{k} vm I=V(s{k})*max(V(m),1-V(s{k + 1}))*10*max(I(Vm),0)*tanh(max(V(l{k},vm),0)*4)\nRl{k} l{k} vm 100Meg\n"
              for k in range(1, 11)) + """.ends
* --- power
.subckt IR2153 vcc rt ct com lo vs ho vb
X1 vcc com ok SSP_UVLO Von=9 Voff=8
D1 com vcc DZ
.model DZ D(Is=1e-14 Bv=15.6 Ibv=5m Rs=5)
Bq vcc com I=(0.15m+0.5m*V(ok))*tanh(max(V(vcc,com),0))
* RT goes up and down and charges CT between a third and two thirds of VCC
Bx x 0 V=V(ct,com)/max(V(vcc,com),1)
A1 x 0 0 0 0 up dn 0 SCHMITT Vt=0.5 Vh=0.16667 Td=50n Trise=20n
Br r com V=V(vcc,com)*V(up)*V(ok)
Rr r rt 75
Rc ct com 100Meg
A2 up 0 0 0 0 0 u1 0 BUF Td=1.2u
A3 dn 0 0 0 0 0 d1 0 BUF Td=1.2u
A4 up u1 ok 0 0 0 gl 0 AND Td=20n Trise=20n
A5 dn d1 ok 0 0 0 gh 0 AND Td=20n Trise=20n
X3 gl vcc lo com SSP_DRIVE Isrc=0.2 Isnk=0.4 Roh=30 Rol=15
X4 gh vb ho vs SSP_DRIVE Isrc=0.2 Isnk=0.4 Roh=30 Rol=15
* the real one leaks here too. Without a load, ngspice does not find where to start otherwise.
Rlk vs com 100Meg
.ends
"""


def g(value):
    return f"{value:.5g}"


def text():
    out = [GENERAL + CIRCUITS + MORE + "*"]

    def sub(name, pins, body, params=""):
        out.append(f".subckt {name} {pins}{' params: ' + params if params else ''}\n{body}\n.ends")
    for n, points in OCV.items():
        cap, ri = {"LIION": (3, "40m"), "LIFEPO4": (20, "5m"), "LEAD": (7, "5m"), "NIMH": (2, "25m")}[n]
        curve = ",".join(f"{x},{y}" for x, y in points)
        cells = 6 if n == "LEAD" else 1
        sub(n + "_CELL", "p n soc", "X1 p m s soc SSP_CELL Cap={Cap} SoC={SoC} Ri={Ri*Cells} Speed={Speed}\n"
            f"Bv m n V={{Cells}}*pwl(V(s),{curve})", f"Cap={cap} SoC=50 Ri={ri} Cells={cells} Speed=1")
    for n, (_, voc, isc, cells, _) in PANELS.items():
        sub(n, "p n", f"X1 p n SOLARPANEL Sun={{Sun}} Voc={voc} Isc={isc} Cells={cells}", "Sun=1")
    for n, (ma, vk, high, _) in CRD.items():
        sub(n, "a k", f"X1 a k CRD I={ma}m Vk={vk} Vmax={high}")
    for n, (ron, amps, _, full, most) in LEDBUCK.items():
        sub(n, "vin gnd sw csn dim", f"""X1 vin gnd ok SSP_UVLO Von=5.5 Voff=5
Rd dim d5 200k
Bd d5 gnd V=min({2 * full if most == 1 else full},V(vin,gnd))
Bl l 0 V=V(dim,gnd)<0.25?0:min(V(dim,gnd)/{full},{most})
* the voltage at the sense resistor goes up and down around 0.1 V
Be e 0 V=V(vin,csn)*10-V(l)
A1 e 0 0 0 0 lo 0 0 SCHMITT Vt=0 Vh=0.15 Td=50n
Bo o 0 V=V(l)>0.01?V(ok):0
A2 lo o 0 0 0 0 on 0 AND Trise=20n
Bs sw gnd I=V(on)*{2 * amps}*tanh(V(sw,gnd)/{g(2 * amps * ron)})
Rs sw gnd 10Meg
Cs sw gnd 50p
Rc csn vin 1Meg
Iq vin gnd 0.15m""")
    for n, (volts, k, _) in CHARGERS.items():
        if n == "MCP73831_4V2":             # STAT goes high when the cell is full
            sub(n, "stat vss vbat vdd prog", f"X1 vdd vss vbat prog s d SSP_CHARGER Vreg={volts} K={k}\n"
                "R1 vdd s 1Meg\nR2 vdd d 1Meg\nBs stat vss I=(V(s,vss)<1?1:0)*V(stat,vss)/50-(V(d,vss)<1?1:0)*V(vdd,stat)/100\nR3 stat vss 100Meg")
        else:
            sub(n, "chrg gnd bat vcc prog", f"X1 vcc gnd bat prog chrg d SSP_CHARGER Vreg={volts} K={k}\nR1 d gnd 1Meg")
    for n, (db, ghz, sr, amps, drop, iq, _) in AUDIO.items():
        sub(n, "inp inn vcc vee out", f"X1 inp inn vcc vee out SSP_OPAMP Aol={g(10 ** (db / 20))} GBW={ghz}Meg SR={sr}Meg Ib=0.2u "
            f"Rin=5Meg Iq={iq}m Hi={drop} Lo={drop} Isrc={amps} Isnk={amps} Ro=0.1")
    for n, (fwd, rev, td, high, _) in ISOLATORS.items():
        total = fwd + rev
        one = [("i" if k < fwd else "o") + "abcd"[k] + "1" for k in range(total)]
        two = [("o" if k < fwd else "i") + "abcd"[k] + "2" for k in range(total)]
        body = [f"X{k} {one[k]} vdd1 gnd1 vdd2 gnd2 {two[k]} SSP_ISOCH High={high} Td={td}n" if k < fwd else
                f"X{k} {two[k]} vdd2 gnd2 vdd1 gnd1 {one[k]} SSP_ISOCH High={high} Td={td}n" for k in range(total)]
        sub(n, f"vdd1 {' '.join(one)} gnd1 vdd2 {' '.join(two)} gnd2", "\n".join(body) + f"\nB1 vdd1 gnd1 I={g(.5 + .5 * total)}m*tanh(max(V(vdd1,gnd1),0))"
            f"\nB2 vdd2 gnd2 I={g(.5 + .6 * total)}m*tanh(max(V(vdd2,gnd2),0))\nR1 gnd1 0 1T\nR2 gnd2 0 1T\nC1 gnd1 gnd2 1p")
    for n, bits in (("TXS0102", 2), ("TXS0104E", 4), ("TXS0108E", 8)):
        sub(n, "vcca " + " ".join(f"a{k}" for k in range(1, bits + 1)) + " oe vccb " + " ".join(f"b{k}" for k in range(1, bits + 1)) + " gnd",
            "\n".join(f"X{k} vcca gnd a{k} b{k} oe vccb TXS0101" for k in range(1, bits + 1)))
    for n, (_, _, td, tr, rise, iq, rb, vt) in RS485.items():
        sub(n, "r nre de d a b vcc gnd", f"X1 r nre de d a b vcc gnd SSP_RS485 Td={td}n Tr={tr}n Trise={rise}n Iq={iq}m Rb={rb}k Vt={vt}m")
    for n, (_, td, tr, rise, iq) in DUPLEX.items():
        sub(n, "r d a b y z vcc gnd", f"X1 r d a b y z vcc gnd SSP_RS485D Td={td}n Tr={tr}n Trise={rise}n Iq={iq}m")
    for n, (pins, _, td, tr, iq, _) in CAN.items():
        three = pins == "old3"
        mod = f"Vc={2.3 if three else 2.5} Vd={.3 if three else .8} Td={td}n Tr={tr}n Iq={iq}m"
        if pins[:3] == "old":
            sub(n, "d r rs canh canl vref vcc gnd", f"X1 d r rs canh canl vcc gnd vcc SSP_CAN {mod}\nBr x gnd V=V(vcc,gnd)/2\nR1 x vref 100")
        elif pins == "new":
            sub(n, "txd rxd stb canh canl vcc gnd", f"X1 txd rxd stb canh canl vcc gnd vcc SSP_CAN {mod}")
        else:
            sub(n, "txd rxd stb canh canl vcc gnd vio", f"X1 txd rxd stb canh canl vcc gnd vio SSP_CAN {mod}")
    for n in LIN:
        sub(n, "rxd en txd lin vs gnd", "X1 rxd en txd lin vs gnd SSP_LIN")
    for n in ("MAX202", "SP232", "ICL232", "ST232"):
        sub(n, "vcc gnd vsp vsn t1in t1out t2in t2out r1in r1out r2in r2out", "X1 vcc gnd vsp vsn t1in t1out t2in t2out r1in r1out r2in r2out MAX232")
    for n, (mv, off, volts, mohm, khz, ma, _, _) in AMPS.items():
        core = f"X1 ipp ipn vcc i gnd SSP_AMPS R={mohm}m G={g(mv / 1000 / volts)} Off={off} Iq={ma}m"
        if n.startswith(("ACS724", "ACS725")):
            sub(n, "ipp ipn vcc out filt gnd", core + f"\nRi i filt 1.8k\nCi filt gnd {g(1e9 / (2 * math.pi * 1800 * khz * 1e3))}n\nBo o gnd V=V(filt,gnd)\nRo o out 2")
        else:
            sub(n, "ipp ipn vcc out gnd", core + f"\nRi i f 1k\nCi f gnd {g(1e6 / (2 * math.pi * khz * 1e3))}n\nBo o gnd V=V(f,gnd)\nRo o out 2")
    for n, (k, off, low, high, unit, _, ma, _) in RATIO.items():
        var = "RH" if unit == "%" else "kPa"
        sub(n, "vcc out gnd", f"X1 vcc out gnd SSP_RATIO K={k} Off={off} X={{{var}}} Lo={low} Hi={high} Iq={ma}m", f"{var}={g((low + high) / 2 or 1)}")
    for n, (mv, kpa) in BRIDGES.items():
        sub(n, "vp vn sp sn", f"X1 vp vn sp sn SSP_BRIDGE R=1.67k K={{kPa*{g(mv / 1e4 / kpa)}}}", f"kPa={g(kpa / 2)}")
    for n, (k, gamma) in LDRS.items():
        sub(n, "a b", f"X1 a b LDR Lux={{Lux}} R10={k}k Gamma={gamma}", "Lux=100")
    for n, (volts, ohms, on, off, *_) in RELAYS.items():
        sub(n, "a1 a2 com nc no", f"X1 a1 a2 com nc no RELAY V={volts} R={ohms} Ton={on}m Toff={off}m")
    for n, (ron, _, _, ma, on, off) in PHOTOMOS.items():
        sub(n, "a k d1 d2", f"X1 a k d1 d2 PHOTOMOS Ron={ron} Ift={ma}m Ton={on}m Toff={off}m")
    for n, volts in GDT.items():
        sub(n, "a b", f"X1 a b GDT V={volts}")
    for n, (se, ohms, k, _) in PELTIERS.items():
        sub(n, "p n qc", f"X1 p n qc PELTIER Se={se} R={ohms} K={k} Tc={{Tc}} Th={{Th}}", "Tc=25 Th=25")
    for n, (ref, khz, amps, ron, ma, low, *_) in BOOSTS.items():
        sub(n, "vin sw gnd fb en", f"X1 vin sw gnd fb c en SSP_BOOST Vref={ref} F={khz}k Ilim={amps} Ron={ron} Iq={ma}m Von={low - .1}\n"
            f"Rc c c1 {'60k' if khz > 1000 else '15k'}\nCc c1 gnd {'2n' if khz > 1000 else '22n'}\nRe en vin 1Meg")
    pins = " ".join(f"l{k}" for k in range(1, 11)) + " sig rlo rhi refout adj mode vp vm"
    sub("LM3915", pins, f"X1 {pins} SSP_DOTBAR " + " ".join(f"T{k}={g(10 ** (-3 * (10 - k) / 20))}" for k in range(1, 10)))
    sub("LM3916", pins, f"X1 {pins} SSP_DOTBAR " + " ".join(f"T{k}={g(10 ** ((db - 3) / 20))}" for k, db in enumerate((-20, -10, -7, -5, -3, -1, 0, 1, 2), 1)))
    for n in ("TL594", "KA7500B"):
        pins = "in1p in1n fb dtc ct rt gnd c1 e1 e2 c2 vcc oc ref in2n in2p"
        sub(n, pins, f"X1 {pins} TL494")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    LIB.write_text(text(), encoding="utf-8", newline="\n")
