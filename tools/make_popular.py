# ruff: noqa: E501 - the tables are easier to read with one part in a line
"""Writes popular.lib: more regulators and op-amps, modules for hobby projects, LED drivers and classic chips.

The values are typical ones from memory, not checked against a datasheet.
Run it again after a change: python tools/make_popular.py
"""

import math
from pathlib import Path

from make_logic import CD, HC, Model
from make_more_logic import latch_75, wide_gate
from make_motor_drivers import COAST, COAST_HIGH, DIRECT, bridge

LIB = Path(__file__).parents[1] / "src/simplespice/library/popular.lib"

# regulators: volts out, largest volts in, A, V that it needs, A for itself, package, text
REGULATORS = {
    "MC7805": ("5", 35, 1, 2, 5e-3, "TO-220", "the classic"), "L78L": ("3.3 5 6 8 9 12 15 18 24", 30, .1, 1.7, 4e-3, "TO-92", "small"),
    "L78M": ("5 6 8 9 12 15 24", 35, .5, 2, 4e-3, "DPAK", "medium size"), "LF50": ("5", 18, .5, .45, .5e-3, "TO-220", "low dropout"),
    "LF80": ("8", 18, .5, .45, .5e-3, "TO-220", "low dropout"), "LF120": ("12", 18, .5, .45, .5e-3, "TO-220", "low dropout"),
    "LP2980": ("3 3.3 5", 16, .05, .12, 80e-6, "SOT-23", "low dropout"), "LP2981": ("2.8 3 3.3 5", 16, .1, .2, 95e-6, "SOT-23", "low dropout"),
    "LP2992": ("1.8 2.5 3.3 5", 16, .25, .45, 65e-6, "SOT-23", "low noise"), "LP3962": ("1.8 2.5 3.3 5", 7, 1.5, .38, 5e-3, "TO-263", "fast"),
    "LP3965": ("1.8 2.5 3.3 5", 7, 1.5, .38, 5e-3, "TO-263", "fast"), "LP38690": ("1.8 2.5 3.3 5", 10, 1, .45, 55e-6, "DPAK", "for ceramic capacitors"),
    "LP38692": ("1.8 2.5 3.3 5", 10, 1, .45, 55e-6, "SOT-223", "for ceramic capacitors"), "LP3985": ("2.5 2.8 3 3.3 5", 6, .15, .06, 85e-6, "SOT-23", "low noise"),
    "LP5912": ("1.8 2.5 2.8 3.3", 6.5, .5, .095, 30e-6, "SON 3x3", "low noise"), "LP5900": ("1.8 2.5 2.8 3 3.3", 5.5, .15, .08, 25e-6, "SOT-23", "very low noise"),
    "TLV705": ("1.2 1.8 2.8 3.3", 5.5, .2, .145, 35e-6, "SOT-23", "small"), "TLV707": ("1.2 1.8 2.5 2.8 3.3", 5.5, .2, .175, 25e-6, "SOT-23", "small"),
    "TLV709": ("3 3.3 5", 30, .15, .69, 3.2e-6, "SOT-23", "hardly any current for itself"), "TLV713": ("1.2 1.8 2.5 2.8 3.3", 5.5, .15, .23, 50e-6, "SOT-23", "works without capacitors"),
    "TLV733": ("1.2 1.8 2.5 2.8 3.3", 5.5, .3, .122, 34e-6, "SOT-23", "works without capacitors"), "TLV743": ("1.2 1.8 2.5 3.3", 5.5, .3, .18, 34e-6, "SOT-23", "small"),
    "TLV755": ("1.2 1.8 2.5 3.3 5", 5.5, .5, .238, 25e-6, "SOT-23", "small"), "TLV757": ("1.2 1.8 2.5 3.3 5", 5.5, 1, .425, 25e-6, "SOT-23", "small"),
    "TPS715": ("2.5 3 3.3 5", 24, .05, .415, 3.2e-6, "SOT-23", "hardly any current for itself"), "TPS727": ("1.8 2.5 2.8 3.3", 5.5, .2, .065, 7.9e-6, "SOT-23", "small"),
    "TPS730": ("1.8 2.5 2.8 3 3.3", 5.5, .2, .12, 170e-6, "SOT-23", "low noise"), "TPS763": ("1.8 2.5 3 3.3 5", 10, .15, .3, 85e-6, "SOT-23", "low dropout"),
    "TPS767D3": ("1.8 2.5 3.3", 10, 1, .35, 85e-6, "SOIC-8", "low dropout"), "TPS770": ("1.8 2.5 2.8 3.3 5", 10, .05, .035, 17e-6, "SOT-23", "low dropout"),
    "TPS779": ("1.8 2.5 3", 10, .25, .2, 92e-6, "SOIC-8", "low dropout"), "TPS782": ("1.8 2.5 2.8 3.3", 5.5, .15, .13, .5e-6, "SOT-23", "0.5 µA for itself"),
    "TPS797": ("1.8 3 3.3", 5.5, .01, .11, 1.2e-6, "SOT-23", "for microcontrollers"), "TPS7A05": ("1.8 2.5 3 3.3", 5.5, .2, .235, 1e-6, "SOT-23", "1 µA for itself"),
    "TPS7B69": ("3.3 5", 40, .15, .45, 15e-6, "SOT-223", "for cars"), "TPS7B82": ("3.3 5", 40, .3, .525, 2.7e-6, "DPAK", "for cars"),
    "REG1117": ("2.85 3.3 5", 15, .8, 1.1, 4e-3, "SOT-223", "the 1117 of TI"), "REG113": ("2.5 2.85 3 3.3 5", 10, .4, .25, 400e-6, "SOT-23", "low noise"),
    "TLE4264": ("5", 45, .15, .22, 170e-6, "SOT-223", "for cars"), "TLE4267": ("5", 40, .4, .3, 1e-3, "TO-263", "for cars"),
    "TLE4270": ("5", 42, .65, .35, .65e-3, "TO-263", "for cars"), "TLE4274": ("3.3 5 8.5 10", 40, .4, .25, 100e-6, "DPAK", "for cars"),
    "TLE4296": ("3.3 5", 45, .03, .25, 90e-6, "SOT-23", "for cars"), "L4949": ("5", 28, .1, .2, 200e-6, "SOIC-8", "for cars"),
    "LE33": ("3.3", 20, .1, .2, .5e-3, "TO-92", "very low dropout"), "LE50": ("5", 20, .1, .2, .5e-3, "TO-92", "very low dropout"),
    "LD2985": ("1.8 2.5 3 3.3 5", 16, .15, .28, 85e-6, "SOT-23", "low noise"), "LD2980": ("3 3.3 5", 16, .05, .12, 80e-6, "SOT-23", "low dropout"),
    "LD3985": ("1.8 2.5 2.8 3 3.3", 6, .15, .06, 85e-6, "SOT-23", "low noise"), "LD39050": ("2.5 3.3", 5.5, .5, .2, 20e-6, "SON 3x3", "small"),
    "LD39100": ("1.2 1.8 2.5 3.3", 5.5, 1, .2, 20e-6, "SON 3x3", "small"), "LD39200": ("1.2 2.5 3.3", 6, 2, .13, 100e-6, "SON 3x3", "small"),
    "LDK120": ("1.8 2.5 3 3.3", 5.5, .2, .1, 30e-6, "SOT-23", "small"), "LDL112": ("1.2 1.8 2.5 3.3", 5.5, 1.2, .35, 250e-6, "SOIC-8", "small"),
    "KF33": ("3.3", 20, .5, .4, .5e-3, "DPAK", "very low dropout"), "KF50": ("5", 20, .5, .4, .5e-3, "DPAK", "very low dropout"),
    "NCP500": ("1.8 2.5 2.7 3 3.3 5", 6, .15, .17, 175e-6, "SOT-23", "low noise"), "NCP551": ("1.5 1.8 2.5 3 3.3 5", 12, .15, .13, 4e-6, "SOT-23", "4 µA for itself"),
    "NCP511": ("1.5 1.8 2.5 2.8 3.3 5", 6, .15, .1, 40e-6, "SOT-23", "small"), "NCP4681": ("1.8 2.5 3.3", 5.25, .15, .25, 1e-6, "SOT-23", "1 µA for itself"),
    "NCP718": ("1.8 2.5 3 3.3 5", 24, .3, .345, 4e-6, "SOT-23", "4 µA for itself"), "NCV4264": ("3.3 5", 45, .1, .22, 110e-6, "SOT-223", "for cars"),
    "NCV4275": ("3.3 5", 45, .45, .25, 150e-6, "TO-263", "for cars"), "MC33269": ("3.3 5 12", 20, .8, 1, 5.5e-3, "DPAK", "medium dropout"),
    "MC33275": ("2.5 3 3.3 5", 13, .3, .26, 125e-6, "SOT-223", "low dropout"), "LM2930": ("5 8", 26, .15, .32, 4e-3, "TO-220", "for cars"),
    "LM330": ("5", 26, .15, .32, 3.5e-3, "TO-220", "low dropout"), "LM341": ("5 12 15", 35, .5, 2, 4e-3, "TO-220", "medium size"),
    "MIC5201": ("3 3.3 4.8 5", 20, .2, .27, 100e-6, "SOT-223", "low dropout"), "MIC5203": ("2.8 3 3.3 3.6 5", 16, .08, .3, 180e-6, "SOT-23", "small"),
    "MIC5207": ("1.8 2.5 3 3.3 5", 16, .18, .165, 80e-6, "SOT-23", "low noise"), "MIC5209": ("2.5 3 3.3 5", 16, .5, .35, 80e-6, "SOT-223", "low noise"),
    "MIC5225": ("1.8 2.5 3 3.3 5", 16, .15, .31, 29e-6, "SOT-23", "small"), "MIC5233": ("1.8 2.5 3 3.3 5", 36, .1, .27, 18e-6, "SOT-23", "up to 36 V"),
    "MIC5235": ("1.8 2.5 3 3.3 5", 24, .15, .31, 18e-6, "SOT-23", "up to 24 V"), "MIC5504": ("1.2 1.8 2.5 2.8 3.3", 5.5, .3, .16, 38e-6, "SOT-23", "small"),
    "MIC29500": ("3.3 5", 26, 5, .37, 15e-3, "TO-220", "5 A"),
    "MIC29750": ("3.3 5", 26, 7.5, .425, 35e-3, "TO-247", "7.5 A"), "MIC37100": ("1.5 1.8 2.5 3.3", 6, 1, .28, 1e-3, "SOT-223", "1 A"),
    "MIC39100": ("1.8 2.5 3.3 5", 16, 1, .41, 400e-6, "SOT-223", "1 A"), "MIC39150": ("1.8 2.5", 16, 1.5, .375, 4e-3, "TO-263", "1.5 A"),
    "MCP1754": ("1.8 3.3 5", 16, .15, .3, 56e-6, "SOT-23", "small"), "MCP1755": ("1.8 3.3 5", 16, .3, .3, 68e-6, "SOT-223", "small"),
    "MCP1790": ("3 3.3 5", 30, .07, .5, 70e-6, "SOT-223", "for cars"), "MCP1799": ("3.3 5", 45, .08, .3, 25e-6, "SOT-23", "for cars"),
    "MCP1801": ("1.8 2.5 3 3.3 5", 10, .15, .2, 25e-6, "SOT-23", "small"), "MCP1802": ("1.8 2.5 3 3.3 5", 10, .3, .2, 25e-6, "SOT-23", "small"),
    "MCP1804": ("1.8 2.5 3 3.3 5 12", 28, .15, .55, 50e-6, "SOT-89", "up to 28 V"), "MCP1810": ("1.2 1.8 2.5 3 3.3", 5.5, .15, .38, 20e-9, "SON 3x3", "20 nA for itself"),
    "MCP1824": ("1.2 1.8 2.5 3 3.3 5", 6, .3, .2, 120e-6, "SOT-223", "small"), "MCP1827": ("1.2 1.8 2.5 3 3.3 5", 6, 1.5, .33, 120e-6, "TO-220", "1.5 A"),
    "TC1014": ("1.8 2.5 2.7 3 3.3 5", 6, .05, .085, 50e-6, "SOT-23", "small"), "TC1185": ("1.8 2.5 2.7 3 3.3 5", 6, .15, .27, 50e-6, "SOT-23", "small"),
    "TC1262": ("2.5 2.8 3 3.3 5", 6, .5, .35, 80e-6, "TO-220", "small"), "TC1264": ("1.8 2.5 3 3.3", 6, .8, .45, 80e-6, "TO-220", "small"),
    "AP1117": ("1.8 2.5 3.3 5", 18, 1, 1.15, 4e-3, "SOT-223", "another 1117"), "AZ1117": ("1.2 1.8 2.5 3.3 5", 15, 1, 1.15, 4e-3, "SOT-223", "another 1117"),
    "SPX1117": ("1.8 2.5 3.3 5", 15, .8, 1.1, 5e-3, "SOT-223", "another 1117"), "AP130": ("1.8 2.5 3 3.3 5", 6, .3, .25, 30e-6, "SOT-23", "small"),
    "AP2111": ("1.2 1.8 2.5 3.3", 6, .6, .25, 55e-6, "SOT-223", "small"), "AP2114": ("1.2 1.8 2.5 3.3", 6, 1, .45, 60e-6, "SOT-223", "small"),
    "AP2120": ("1.8 2.5 3 3.3", 6, .15, .2, 25e-6, "SOT-23", "small"), "AP2125": ("1.8 2.5 3 3.3", 6, .3, .2, 60e-6, "SOT-23", "small"),
    "AP2127": ("1.2 1.8 2.5 2.8 3 3.3", 6, .3, .17, 60e-6, "SOT-23", "small"), "AP2138": ("1.8 2.5 3 3.3", 6.6, .25, .25, 1e-6, "SOT-23", "1 µA for itself"),
    "AP2204": ("3 5", 24, .15, .2, 20e-6, "SOT-23", "up to 24 V"), "AP2210": ("2.5 3 3.3 5", 13.2, .3, .25, 250e-6, "SOT-23", "low noise"),
    "AP7361": ("1.2 1.8 2.5 3.3", 6, 1, .36, 60e-6, "SOT-223", "small"), "AP7365": ("1.2 1.8 2.5 3.3", 6, .6, .3, 35e-6, "SOT-89", "small"),
    "AP7370": ("3 3.3 5", 18, .3, .55, 1.3e-6, "SOT-89", "1.3 µA for itself"), "AP7380": ("3.3 5", 24, .15, .7, 2e-6, "SOT-89", "2 µA for itself"),
    "RT9058": ("3.3 5", 36, .1, .6, 2e-6, "SOT-89", "2 µA for itself"), "RT9078": ("1.8 2.5 2.8 3 3.3", 5.5, .3, .15, 2e-6, "SOT-23", "2 µA for itself"),
    "RT9166": ("1.8 2.5 3.3", 5.5, .6, .4, 220e-6, "SOT-223", "small"), "RT9167": ("1.8 2.5 2.8 3 3.3 5", 5.5, .3, .22, 80e-6, "SOT-23", "small"),
    "HT7130": ("3", 30, .03, .1, 2.5e-6, "TO-92", "2.5 µA for itself"), "HT7133": ("3.3", 30, .03, .1, 2.5e-6, "TO-92", "2.5 µA for itself"),
    "HT7150": ("5", 30, .03, .1, 2.5e-6, "TO-92", "2.5 µA for itself"), "XC6201": ("1.8 2.5 3 3.3 5", 10, .2, .4, 2e-6, "SOT-23", "2 µA for itself"),
    "XC6210": ("1.8 2.5 3 3.3", 6, .7, .1, 35e-6, "SOT-89", "0.7 A"), "XC6220": ("1.8 2.5 3 3.3 5", 6, 1, .3, 8e-6, "SOT-89", "1 A"),
    "XC6219": ("1.8 2.5 2.8 3 3.3", 6, .15, .2, 25e-6, "SOT-23", "small"), "BA50": ("5", 16, 1, .3, .5e-3, "TO-220", "1 A"),
    "BA33": ("3.3", 16, 1, .3, .5e-3, "TO-220", "1 A"), "TA48M": ("3.3 5 8 12", 29, .5, .3, .4e-3, "DPAK", "low dropout"),
    "MAX8863": ("2.8 3.1", 6.5, .12, .055, 80e-6, "SOT-23", "small"), "MAX8510": ("1.8 2.5 2.8 3 3.3", 6, .12, .12, 40e-6, "SOT-23", "very low noise"),
    "MAX8881": ("1.8 2.5 3.3 5", 12, .2, .09, 3.5e-6, "SOT-23", "3.5 µA for itself"), "MAX1726": ("1.8 2.5 3.3 5", 12, .02, .3, 2e-6, "SOT-23", "2 µA for itself"),
    "MAX8902": ("1.8 2.5 3.3", 5.5, .5, .1, 80e-6, "SON 3x3", "very low noise"), "MAX15006": ("3.3 5", 40, .05, .3, 10e-6, "SON 3x3", "for cars"),
}

# op-amps: MHz, V/us, bias A, mA, supply, V from VCC, V from VEE, A, dB, text
OPAMPS = {
    "MC4558": (2.8, 1.6, 80e-9, 2.5, 8, 36, 1.5, 1.5, .02, 106, "bipolar, dual"), "MC33171": (1.8, 2.1, 20e-9, .18, 3, 44, 1, .2, .02, 114, "low power"),
    "MC33071": (4.5, 13, 100e-9, 1.9, 3, 44, .8, .3, .03, 100, "fast, one supply"), "TLE2161": (6.4, 10, 3e-12, .28, 7, 36, 1.3, 1.3, .03, 100, "JFET inputs, stable at a gain of 5 or more"),
    "OPA241": (.035, .01, 4e-9, .025, 2.7, 36, .1, .1, .004, 120, "25 µA"), "OPA244": (.43, .1, 10e-9, .05, 2.6, 36, .9, .1, .01, 106, "50 µA"),
    "OPA342": (1, 1, .2e-12, .15, 2.5, 5.5, .02, .02, .015, 110, "rail to rail"), "OPA404": (6.4, 35, 1e-12, 2.5, 10, 36, 2, 2, .02, 100, "JFET inputs"),
    "OPA606": (13, 35, 7e-12, 6.5, 10, 36, 2, 2, .02, 118, "JFET inputs"), "OPA705": (1, .6, 1e-12, .16, 4, 12, .1, .1, .015, 120, "rail to rail"),
    "OPA725": (20, 30, 30e-12, 4.3, 4, 12, .15, .15, .04, 120, "fast CMOS"), "OPA827": (22, 28, 3e-12, 4.8, 8, 40, 3, 3, .03, 126, "JFET inputs, 4 nV/√Hz"),
    "OPA842": (200, 400, 20e-6, 20, 8, 12.6, 1.8, 1.8, .1, 110, "low distortion"), "OPA843": (800, 1000, 20e-6, 20, 8, 12.6, 1.8, 1.8, .1, 110, "low distortion, stable at a gain of 3 or more"),
    "OPA846": (1750, 625, 10e-6, 12.6, 8, 12.6, 1.7, 1.7, .08, 90, "1.2 nV/√Hz, stable at a gain of 7 or more"), "OPA890": (115, 400, .1e-6, 1.1, 3, 12, 1, 1, .04, 62, "low power"),
    "MCP606": (.155, .08, 1e-12, .019, 2.5, 6, .02, .02, .017, 121, "19 µA"), "MCP616": (.19, .08, 15e-9, .019, 2.3, 5.5, .02, .02, .017, 120, "19 µA, bipolar inputs"),
    "MCP6031": (.01, .004, 1e-12, .0009, 1.8, 5.5, .02, .02, .005, 115, "0.9 µA"), "MCP6051": (.385, .15, 1e-12, .03, 1.8, 6, .02, .02, .026, 115, "30 µA"),
    "MCP6061": (.73, .25, 1e-12, .06, 1.8, 6, .02, .02, .026, 115, "60 µA"), "MCP6071": (1.2, .5, 1e-12, .11, 1.8, 6, .02, .02, .028, 115, "110 µA"),
    "MCP6141": (.1, .024, 1e-12, .0006, 1.4, 6, .02, .02, .002, 115, "0.6 µA, stable at a gain of 10 or more"), "MCP6421": (.09, .05, 1e-12, .0044, 1.8, 5.5, .02, .02, .02, 115, "4.4 µA"),
    "MCP6441": (.009, .003, 1e-12, .00045, 1.4, 6, .02, .02, .003, 110, "0.45 µA"), "MCP6471": (2, 1.1, 1e-12, .1, 2, 5.5, .02, .02, .025, 115, "100 µA"),
    "MCP6481": (4, 2.7, 1e-12, .24, 2.2, 5.5, .02, .02, .032, 115, "240 µA"), "MCP6491": (7.5, 6, 1e-12, .53, 2.4, 5.5, .02, .02, .035, 115, "530 µA"),
    "MCP6V11": (.08, .03, 5e-12, .0075, 1.6, 5.5, .02, .02, .02, 130, "zero drift, 7.5 µA"), "MCP6V26": (2, 1, 7e-12, .62, 2.3, 5.5, .02, .02, .022, 142, "zero drift"),
    "MCP6V51": (2, 1.1, 60e-12, .47, 4.5, 45, .05, .05, .02, 160, "zero drift, up to 45 V"), "MCP6V61": (1, .45, 1e-12, .08, 1.8, 5.5, .02, .02, .03, 130, "zero drift"),
    "MCP6V71": (2, 1, 1e-12, .17, 2, 5.5, .02, .02, .03, 130, "zero drift"), "MCP6V81": (5, 4, 5e-12, .5, 2.2, 5.5, .02, .02, .03, 130, "zero drift"),
    "MCP621": (20, 30, 5e-12, 2.5, 2.5, 5.5, .05, .05, .08, 117, "sets its offset to zero itself"), "MCP631": (24, 10, 4e-12, 2.5, 2.5, 5.5, .05, .05, .07, 115, "24 MHz"),
    "MCP651": (50, 30, 6e-12, 6, 2.5, 5.5, .05, .05, .1, 114, "50 MHz"), "MCP661": (60, 32, 6e-12, 6, 2.5, 5.5, .05, .05, .09, 117, "60 MHz"),
    "MCP6H01": (1.2, .8, 10e-12, .135, 3.5, 16, .03, .03, .03, 117, "up to 16 V"), "MCP6H81": (5.5, 4, 10e-12, .7, 3.5, 12, .05, .05, .04, 110, "up to 12 V"),
    "MCP6H91": (10, 10, 10e-12, 2, 3.5, 12, .05, .05, .04, 110, "up to 12 V"), "TS914": (.8, .4, 1e-12, .2, 2.7, 16, .05, .05, .04, 100, "rail to rail, quad"),
    "TS271": (2.1, 4.5, 1e-12, .8, 3, 16, 1.2, .02, .03, 84, "CMOS"), "TS272": (3.5, 5.5, 1e-12, 1, 3, 16, 1.2, .02, .03, 84, "CMOS, dual"),
    "TS462": (12, 4, 200e-9, 2, 2.7, 10, .1, .1, .03, 92, "for audio, dual"), "TS512": (3, 1.5, 50e-9, .5, 6, 30, 1, 1, .02, 100, "for filters, dual"),
    "TS522": (15, 7, 250e-9, 2, 4.5, 30, 1, 1, .035, 100, "for audio, dual"), "TS921": (4, 1.3, 15e-9, 1, 2.7, 12, .1, .1, .08, 92, "80 mA for headphones"),
    "TS931": (.1, .05, 1e-12, .02, 2.7, 10, .05, .05, .01, 100, "20 µA"), "TS941": (.01, .0045, 1e-12, .0012, 2.5, 10, .05, .05, .002, 105, "1.2 µA"),
    "TS951": (3, 1, 50e-9, .9, 2.7, 12, .1, .1, .03, 94, "rail to rail"), "TS971": (12, 4, 200e-9, 2, 2.7, 12, .1, .1, .04, 96, "for audio"),
    "TS1851": (.48, .18, 27e-9, .12, 1.8, 6, .05, .05, .03, 92, "from 1.8 V"), "TS1871": (1.6, .54, 40e-9, .4, 1.8, 6, .05, .05, .06, 92, "from 1.8 V"),
    "TSV521": (1.15, .89, 10e-12, .045, 2.7, 5.5, .02, .02, .05, 130, "45 µA"), "TSV611": (.12, .04, 1e-12, .01, 1.5, 5.5, .02, .02, .05, 108, "10 µA"),
    "TSV621": (.42, .14, 1e-12, .029, 1.5, 5.5, .02, .02, .05, 110, "29 µA"), "TSV631": (.88, .34, 1e-12, .06, 1.5, 5.5, .02, .02, .05, 115, "60 µA"),
    "TSV711": (.12, .05, 1e-12, .009, 1.5, 5.5, .02, .02, .05, 120, "9 µA, exact"), "TSV731": (.9, .33, 1e-12, .06, 1.5, 5.5, .02, .02, .05, 120, "60 µA, exact"),
    "TSV991": (20, 10, 1e-12, .82, 2.5, 5.5, .02, .02, .035, 100, "stable at a gain of 4 or more"), "TSX561": (.9, 1.1, 1e-12, .24, 3, 16, .03, .03, .08, 120, "up to 16 V"),
    "TSX631": (.2, .12, 1e-12, .045, 3.3, 16, .03, .03, .03, 120, "45 µA, up to 16 V"), "TSX7191": (9, 2.3, 1e-12, .66, 2.7, 16, .03, .03, .05, 120, "exact, up to 16 V, stable at a gain of 10 or more"),
    "TSX921": (10, 17, 10e-12, 2.8, 4, 16, .05, .05, .07, 105, "fast, up to 16 V"), "TSZ181": (3, 4.7, 30e-12, .8, 2.2, 5.5, .02, .02, .025, 130, "zero drift"),
    "TSB571": (2.5, .9, 8e-9, .38, 4, 36, .1, .1, .06, 120, "rail to rail, up to 36 V"), "TSB712": (6, 3, 2e-9, 1.8, 2.7, 36, .1, .1, .05, 120, "exact, up to 36 V, dual"),
    "TSH22": (25, 15, 750e-9, 2, 3, 30, 1, .2, .03, 100, "fast, one supply, dual"), "TSH70": (90, 100, 6e-6, 9.8, 3, 12, .1, .1, .07, 84, "for video"),
    "TSH80": (100, 100, 6e-6, 8.2, 4.5, 12, .1, .1, .055, 84, "for video"), "LMV710": (5, 5, 4e-12, 1.2, 2.7, 5.5, .05, .05, .03, 110, "small"),
    "LMV751": (5, 2.3, 1.5e-12, .6, 2.7, 5, .05, .05, .015, 120, "6.5 nV/√Hz"), "LMV791": (17, 9.5, .1e-12, 1.15, 1.8, 5.5, .03, .03, .05, 110, "5.8 nV/√Hz"),
    "LMV796": (17, 9.5, .1e-12, 1.15, 1.8, 5.5, .03, .03, .05, 110, "5.8 nV/√Hz"), "LMV821": (5.6, 1.9, 40e-9, .22, 2.5, 5.5, .05, .05, .04, 100, "small"),
    "LMV931": (1.5, .42, 14e-9, .1, 1.8, 5.5, .05, .05, .04, 100, "from 1.8 V"), "LMH6601": (250, 260, 5e-12, 9.6, 2.4, 5.5, .1, .1, .15, 66, "for video"),
    "LMH6609": (900, 1400, 2e-6, 7, 6, 12, 1.2, 1.2, .09, 70, "for video"), "LMH6611": (345, 460, 6e-6, 3.2, 2.7, 11, .1, .1, .1, 103, "low power"),
    "LMH6618": (130, 55, 1.5e-6, 1.25, 2.7, 11, .05, .05, .03, 98, "low power"), "LMH6624": (1500, 350, 13e-6, 12, 5, 12, 1.2, 1.2, .09, 81, "0.92 nV/√Hz, stable at a gain of 10 or more"),
    "LMH6639": (190, 170, 1e-6, 3.6, 3, 12, .1, .1, .1, 100, "low power"), "LMH6642": (130, 130, 1.5e-6, 2.7, 2.7, 12.8, .05, .05, .07, 96, "low power"),
    "LMH6645": (55, 22, .4e-6, .73, 2.5, 12, .05, .05, .03, 87, "low power"), "LMH6654": (250, 200, 5e-6, 4.5, 4.5, 12, 1.2, 1.2, .07, 67, "4.5 nV/√Hz"),
    "LMH6657": (270, 700, 5e-6, 6.2, 3, 12, 1.2, .9, .1, 75, "for one supply"), "LMC6022": (.35, .11, .04e-12, .043, 4.75, 15.5, .05, .05, .02, 120, "43 µA, dual"),
    "LMC6032": (1.4, 1.1, .04e-12, .4, 4.75, 15.5, .1, .1, .02, 126, "CMOS, dual"), "LM6161": (50, 300, 2e-6, 5, 4.75, 36, 1.8, 1.8, .06, 58, "fast"),
    "LM7301": (4, 1.25, 90e-9, .6, 1.8, 32, .1, .1, .01, 97, "rail to rail"), "LM7321": (20, 18, 1e-6, 1.3, 2.5, 32, .2, .2, .065, 80, "rail to rail, for any capacitance"),
    "LM7332": (21, 15, 1e-6, 1.4, 2.5, 32, .2, .2, .07, 77, "rail to rail, dual"), "LM7372": (120, 3000, 2.7e-6, 6.5, 9, 36, 1.5, 1.5, .15, 85, "strong, dual"),
    "LM8261": (21, 12, 1e-6, .97, 2.5, 30, .1, .1, .05, 78, "rail to rail, for any capacitance"), "LM148": (1, .5, 30e-9, .6, 8, 44, 1.5, 1.5, .025, 104, "four 741 in a case"),
    "LF441": (1, 1, 10e-12, .15, 10, 36, 1.5, 1.5, .02, 100, "JFET inputs, low power"), "LF442": (1, 1, 10e-12, .2, 10, 36, 1.5, 1.5, .02, 106, "JFET inputs, low power, dual"),
    "LF451": (4, 13, 50e-12, 1.8, 10, 36, 1.5, 1.5, .02, 106, "JFET inputs"), "LF453": (4, 13, 50e-12, 1.8, 10, 36, 1.5, 1.5, .02, 106, "JFET inputs, dual"),
    "LF155": (2.5, 5, 30e-12, 2, 10, 44, 2, 2, .02, 106, "JFET inputs"), "LF156": (5, 12, 30e-12, 5, 10, 44, 2, 2, .02, 106, "JFET inputs"),
    "NE5535": (1, 15, 65e-9, 1.8, 12, 36, 1.5, 1.5, .02, 106, "dual"), "NE5230": (.6, .25, 40e-9, 1.1, 1.8, 15, .1, .1, .01, 103, "from 1.8 V"),
    "NE5539": (1200, 600, 5e-6, 14, 16, 24, 4, 4, .04, 52, "very fast, stable at a gain of 7 or more"), "NJM2115": (12, 4, 100e-9, 1.8, 2, 14, .3, .3, .02, 80, "low noise, dual"),
    "NJM4560": (10, 4, 40e-9, 2.2, 8, 36, 1.5, 1.5, .04, 100, "for audio, dual"), "NJM4565": (10, 4, 50e-9, 2.3, 8, 36, 1.5, 1.5, .04, 100, "for audio, dual"),
    "BA4580": (5, 5, 100e-9, 3, 4, 32, 1.5, 1.5, .05, 110, "for audio, dual"), "UPC4574": (14, 6, 100e-9, 2, 8, 36, 1.5, 1.5, .02, 110, "low noise, quad"),
    "M5220": (10, 6.5, 200e-9, 5, 4, 50, 1.5, 1.5, .05, 110, "low noise, for audio"), "CA3100": (38, 70, .7e-6, 8.5, 13, 36, 2, 2, .03, 61, "fast"),
    "CA3160": (4, 10, 5e-12, 2, 5, 16, .02, .02, .02, 110, "like the CA3130, but stable without a capacitor"), "CA3260": (4, 10, 5e-12, 1.2, 4, 16, .02, .02, .02, 110, "two CA3160 in a case"),
    "ICL7611": (1.4, 1.6, 1e-12, 1, 2, 16, .1, .1, .01, 98, "CMOS, at its highest current"), "ICL7621": (.48, .16, 1e-12, .1, 2, 16, .1, .1, .01, 102, "CMOS, dual"),
    "ICL7652": (.45, .5, 15e-12, 2, 5, 16, .15, .15, .005, 150, "chopper amplifier"), "MAX406": (.008, .005, .1e-12, .001, 2.5, 10, .05, .05, .002, 120, "1 µA"),
    "MAX412": (28, 4.5, 80e-9, 2.5, 4.8, 10.5, 1.1, 1.1, .02, 122, "1.8 nV/√Hz, dual"), "MAX420": (.5, .5, 10e-12, 1.3, 6, 33, .2, .2, .005, 150, "chopper amplifier"),
    "MAX4230": (10, 10, 50e-12, 1.1, 2.7, 5.5, .05, .05, .2, 110, "200 mA"), "MAX4250": (3, .3, 1e-12, .4, 2.4, 5.5, .05, .05, .04, 116, "7.9 nV/√Hz"),
    "MAX4322": (5, 2, 50e-9, .65, 2.4, 6.5, .05, .05, .05, 106, "rail to rail"), "MAX4400": (.8, 1, 1e-12, .32, 2.5, 5.5, .05, .05, .03, 110, "small"),
    "MAX4464": (.04, .02, 1e-12, .00075, 1.8, 5.5, .02, .02, .01, 110, "0.75 µA"), "MAX4475": (10, 3, 1e-12, 2.2, 2.7, 5.5, .05, .05, .048, 120, "4.5 nV/√Hz"),
    "MAX4488": (42, 10, 1e-12, 2.2, 2.7, 5.5, .05, .05, .048, 120, "4.5 nV/√Hz, stable at a gain of 5 or more"), "MAX4490": (10, 10, 50e-12, .8, 2.7, 5.5, .05, .05, .05, 110, "small"),
    "MAX44244": (1, .8, 80e-12, .09, 2.7, 36, .05, .05, .02, 140, "zero drift, up to 36 V, quad"), "MAX44260": (15, 7, .01e-12, .75, 1.8, 5.5, .02, .02, .05, 110, "from 1.8 V"),
    "MAX44280": (50, 30, .1e-12, .75, 1.7, 5.5, .02, .02, .05, 110, "50 MHz, stable at a gain of 5 or more"), "MAX9617": (1.5, .7, 10e-12, .059, 1.8, 5.5, .02, .02, .05, 138, "zero drift"),
    "MAX9620": (1.5, .7, 10e-12, .059, 1.8, 5.5, .02, .02, .05, 138, "zero drift"), "MAX9632": (55, 30, 30e-9, 3.9, 4.5, 36, 1.5, 1.3, .05, 130, "0.94 nV/√Hz"),
    "MAX9636": (1.5, .9, .1e-12, .036, 2.1, 5.5, .02, .02, .05, 110, "36 µA"), "MAX9912": (.2, .1, 1e-12, .004, 1.8, 5.5, .02, .02, .015, 110, "4 µA, dual"),
    "MAX9943": (2.4, .35, 4e-9, .55, 6, 38, .2, .2, .02, 130, "exact, up to 38 V"), "TLV2221": (.51, .18, 1e-12, .11, 2.7, 10, .05, .05, .003, 90, "110 µA"),
    "TLV2241": (.0055, .002, 100e-12, .001, 2.5, 12, .05, .05, .0005, 110, "1 µA"), "TLV2361": (7, 3, 20e-9, 1.4, 2, 5, .1, .1, .01, 80, "low supply"),
    "TLV2721": (.51, .25, 1e-12, .11, 2.7, 10, .05, .05, .003, 90, "110 µA"), "TLV2731": (2, 1.25, 1e-12, .75, 2.7, 10, .05, .05, .01, 90, "2 MHz"),
    "THS4001": (270, 400, 2.5e-6, 7.8, 5, 32, 1.5, 1.5, .1, 80, "fast, up to 32 V"), "THS4011": (290, 310, 2e-6, 7.8, 9, 32, 1.5, 1.5, .11, 88, "fast, up to 32 V"),
    "THS4021": (3500, 470, 3e-6, 7.8, 9, 32, 1.5, 1.5, .1, 96, "1.5 nV/√Hz, stable at a gain of 10 or more"), "THS4041": (165, 400, 2.5e-6, 8, 9, 32, 1.5, 1.5, .1, 90, "for any capacitance"),
    "THS4051": (70, 240, 2.5e-6, 8.5, 9, 32, 1.5, 1.5, .1, 80, "low cost"), "THS4061": (180, 400, 3e-6, 7.8, 9, 32, 1.5, 1.5, .115, 78, "fast, up to 32 V"),
    "THS4081": (175, 230, 1.2e-6, 3.4, 9, 32, 1.5, 1.5, .085, 80, "low power, up to 32 V"), "THS4271": (400, 1000, 6e-6, 22, 5, 15, 1, 1, .16, 75, "low distortion"),
    "THS4281": (40, 35, .5e-6, .75, 2.7, 16.5, .1, .1, .055, 95, "low power, rail to rail"),
}
# comparators with an open collector: us until it switches, bias A, mA to sink, mA, supply
OPEN = {"LM306": (.028, 16e-6, 100, 5.5, 12, 24), "MCP65R41": (4, 1e-12, 30, .0025, 1.8, 5.5), "TLV3402": (80, 80e-12, 5, .00047, 2.5, 16),
        "TLV3401": (80, 80e-12, 5, .00047, 2.5, 16), "MAX9015": (17, .15e-9, 5, .001, 1.8, 5.5), "TS393": (.6, 1e-12, 16, .009, 2.7, 16), "BA10393": (1.3, 50e-9, 16, .4, 2, 36), "UPC393": (1.3, 25e-9, 16, .6, 2, 32)}
# comparators that drive both ways: ns, bias A, hysteresis mV, A, ohms, uA, supply
PUSH = {"LM361": (14, 10e-6, 0, .03, 50, 18000, 5, 20), "NCV2200": (1100, 1e-12, 0, .07, 30, 10, .85, 6), 
        "MAX9140": (40, 90e-9, 2, .05, 40, 150, 2.7, 5.5), 
        "TS3022": (38, 86e-9, 3, .05, 40, 73, 1.8, 5)}
# amplifiers with a gain set by RG: kOhm in 1 + k/RG, MHz, mA, V from the rails, bias A, supply, smallest gain
INAMPS = {"INA114": (50, 1, 2.2, 1.5, .5e-9, 4.5, 36), "INA131": (50, .07, 2.2, 1.5, .5e-9, 4.5, 36), "INA101": (40, .3, 6.7, 2.5, 15e-9, 10, 40), "INA103": (6, 6, 9, 2, 2.5e-6, 18, 50),
          "AMP02": (50, 1.2, 5, 2, 2e-9, 9, 36), "INA166": (6, .45, 10, 2, 2.5e-6, 9, 36)}
# amplifiers with four resistors: kOhm at the inputs, kOhm behind, MHz, V/us, mA, V from the rails, supply
DIFFAMPS = {"INA106": (10, 100, .5, 3, 1.5, 2, 10, 36), "INA132": (40, 40, .3, .1, .16, .8, 2.7, 36), "INA133": (25, 25, 1.5, 5, .95, 1, 4.5, 36), "INA137": (12, 6, 4, 14, 2.4, 2, 8, 36),
            "INA152": (40, 40, .8, .4, .5, .05, 2.7, 20), "INA154": (25, 25, 3.1, 14, 2.4, 2, 8, 36), 
            "SSM2141": (25, 25, 3, 9.5, 2.5, 2, 9, 36), "SSM2143": (12, 6, 7, 10, 2.7, 2, 9, 36), "AD8271": (10, 10, 15, 30, 2.3, 1.2, 5, 36)}
MULTIPLIERS = {"AD534": (1, 20, 4, 16, 36, 3), "AD734": (40, 450, 9, 16, 33, 3)}

# optocouplers: share of the LED's current in %, at mA
OPTOS = {"TLP185": (200, 5), "TLP291": (200, 5), "TLP521GB": (300, 5), "TLP785": (200, 5), "LTV847": (200, 5), "ACPL847": (130, 5), "K1010": (200, 5), "ACPL217": (200, 5), "EL3H7": (200, 5), "LTV356T": (200, 5)}
# fast ones with a transistor: share in %, mA, ns, mA that the output can take; and with two transistors
FAST = {"6N135": (18, 16, 200, 8), "6N136": (24, 16, 200, 8), "HCPL4503": (24, 16, 200, 8), "6N138": (1300, 1.6, 1600, 60), "6N139": (1600, .5, 5000, 60), "HCPL4701": (3500, .04, 65000, 60)}
# two photodiodes: share of each, ratio of the two
LINEAR = {"IL300": (.7, 1), "HCNR200": (.48, 1), "HCNR201": (.48, 1), "LOC110": (1, 1)}
# sensors with light: % of the LED's current for a white surface, or a free slot; 1 if it is a slot, mm
BARRIERS = {"TCRT5000": (10, 0, 2.5), "CNY70": (5, 0, .5), "QRD1114": (5, 0, 1), "ITR20001": (4, 0, 1), "ITR9608": (10, 1, 5), "TCST2103": (20, 1, 3), "H21A1": (5, 1, 3), "EE_SX1041": (10, 1, 5)}
# MOSFET relays: V, A, ohms, mA, ms on and off
PHOTO = {"PVT412": (400, .14, 27, 3, 2, .5), "PVG612": (60, 1, .5, 5, 2, .5), "PVN012": (20, 2.5, .1, 3, 5, .5), "PVA3354": (300, .15, 23, 2, .1, .11), "G3VM_61A1": (60, .5, 1, 1.6, .8, .1), "G3VM_351A": (350, .11, 35, 1, .3, .1),
         "G3VM_601BY": (600, .1, 45, 1, 1.5, 1), "ASSR1218": (60, .2, 10, .5, .15, .05), "LAA110": (350, .12, 35, 2, 1, .25), "LCA110": (350, .12, 35, 2, 1, .25), "LCA710": (60, 1, .6, 1, 2.5, .25), 
         "TLP172A": (60, .4, 2, 1, .3, .1), "TLP3542": (60, 2.5, .1, 3, 1.5, .2)}
# shift registers that hold the currents of LEDs: outputs, factor of 1.25 V / REXT, largest mA, V, supply
SINKS = {"TLC5916": (8, 15, 120, 20, 3, 5.5), "TLC59025": (16, 15.5, 45, 17, 3, 5.5), "STP08CP05": (8, 15.5, 100, 20, 3, 5.5), "STP16CP05": (16, 15.5, 100, 20, 3, 5.5), "MBI5024": (16, 15, 45, 17, 3, 5.5), "MBI5026": (16, 15, 90, 17, 3, 5.5),
         "MBI5168": (8, 15, 120, 17, 3, 5.5), "A6276": (16, 15, 90, 24, 4.5, 5.5), "CAT4016": (16, 41, 100, 6, 3, 5.5), "STP08DP05": (8, 15.5, 100, 20, 3, 5.5)}
# full bridges with two inputs: ohms of the high and the low side, A, V to start, what the inputs do, supply
BRIDGES = {"BA6209": ((.9, .5), 1.6, 5.5, COAST, 6, 18), "TA7291P": ((.9, .8), 1, 3.8, COAST, 4.5, 20), "TA8428K": ((.8, .5), 1.5, 6.5, COAST, 7, 27), "MX1508": ((.25, .25), 1.5, 1.8, COAST, 2, 9.6), "TLE5205": ((.2, .2), 5, 5.5, COAST_HIGH, 6, 40),
           "TLE5206": ((.2, .2), 5, 5.5, DIRECT, 6, 40), "MC33886": ((.12, .12), 5, 4.8, DIRECT, 5, 40), "MC33926": ((.12, .12), 5, 4.8, DIRECT, 5, 28), "TB67H450": ((.3, .3), 3.5, 4.2, COAST, 4.5, 44), "TB67H451": ((.3, .3), 3.5, 4.2, COAST, 4.5, 44),
           "L9110S": ((.9, .6), .8, 2.3, COAST, 2.5, 12), "AT8236": ((.2, .2), 4, 5.3, COAST, 5.5, 36)}
# drivers for one MOSFET: A, ns on, ns off, supply, V to start, inverts
GATES = {"MIC4416": (1.2, 42, 42, 4.5, 18, 4, 0), "MIC4417": (1.2, 42, 42, 4.5, 18, 4, 1), "MIC4422": (9, 30, 35, 4.5, 18, 4, 0), "MIC4421": (9, 30, 35, 4.5, 18, 4, 1), "MIC4451": (12, 30, 35, 4.5, 18, 4, 1), "MIC4452": (12, 30, 35, 4.5, 18, 4, 0)}
# half bridges with two inputs: A on, A off, ns on, ns off, V, supply, V to start and stop
HALVES = {"HIP4081A": (2.6, 2.4, 60, 55, 80, 9.5, 15, 8.8, 8.3), "HIP4082": (1.4, 1.3, 75, 55, 80, 8.5, 15, 7.5, 7), "LT1160": (1.5, 1.5, 250, 250, 60, 10, 15, 9, 8.6), "HIP2100": (2, 2, 20, 20, 100, 9, 14, 7.3, 6.8), "HIP2101": (2, 2, 25, 25, 100, 9, 14, 7.3, 6.8)}
OPTODRIVERS = {"FOD3180": (2, 105, 3, 10, 20, 8), "ACPL3120": (2, 200, 2.3, 15, 30, 12), "HCPL3150": (.5, 300, 2.2, 15, 30, 12), "TLP155": (.6, 120, 3, 10, 30, 8), "PC923": (.5, 300, 3, 15, 30, 10)}
# unijunction transistors: ratio, ohms between the bases, uA at the peak; and programmable ones
UJTS = {"2N2646": (.65, 7e3), "2N2647": (.75, 7e3), "2N4870": (.65, 6e3), "2N4871": (.77, 6e3)}
PUTS = {"2N6027": 1, "2N6028": 3}
BIPOLARS = {"BU208A": ("NPN", 700, 5, 9, 7e6, "TO-3", "for the line output of old television sets, 1500 V from base"), "BUX85": ("NPN", 450, 2, 50, 20e6, "TO-220", "for mains circuits"),
            "2SC2655": ("NPN", 50, 2, 150, 100e6, "TO-92", "small, but strong"), "2SA1020": ("PNP", 50, 2, 150, 100e6, "TO-92", "small, but strong")}
IRRECEIVERS = {"TSOP4838": 38, "TSOP4836": 36, "TSOP4840": 40, "TSOP4856": 56, "VS1838B": 38}


def g(value):
    return f"{value:.5g}"


def levels(text):
    """The part's name for each of its voltages."""
    return [(float(v), v.replace(".", "V") if "." in v else v + "V") for v in text.split()]


def regulators():
    """Name, volts and the other values for each part. A family with one voltage has it in its name."""
    for family, (volts, *rest) in REGULATORS.items():
        for value, label in levels(volts):
            if family.startswith("L78"):
                label = "33" if value == 3.3 else f"{value:02.0f}"
                yield family + label, value, *rest
                continue
            yield (family if len(volts.split()) == 1 else f"{family}_{label}"), value, *rest


SHARED = """* Popular parts for SimpleSpice, written by tools/make_popular.py. Do not change this file by hand.
* Own models with typical values.
*
"""

CLASSICS = """* --- regulators with more pins
.subckt LM723 inp inn vref comp cl cs vcc vc out vz vee
* reference, amplifier, transistor at the output and a transistor that limits the current
Bq vcc vee I=1.3m*tanh(max(V(vcc,vee),0)/3)
Bref vee rr I=(7.15*tanh(max(V(vcc,vee)-2.5,0)*0.4)-V(rr,vee))/2
Rr rr vref 0.5
Rk rr vee 1Meg
Ri inp inn 1Meg
Bg vee comp I=150u*tanh(V(inp,inn)*20/3)
Rc comp vee 4Meg
Cc comp vee 5p
Dh comp vcc DC
Dl vee comp DC
Q1 vcc comp b QS
Q2 vc b out QP 1
Rb b out 15k
Q3 comp cl cs QS
Dz out vz DZ
.model DC D(Is=1e-15 Rs=10)
.model DZ D(Is=1e-14 Bv=100 Rs=10)
.model QS NPN(Is=1e-14 Bf=150 Vaf=80 Cje=2p Cjc=1p Tf=0.5n)
.model QP NPN(Is=1e-13 Bf=60 Vaf=80 Ikf=0.3 Rc=2 Cje=20p Cjc=8p Tf=1n)
.ends
.subckt L200 in lim gnd ref out
* holds REF at 2.77 V, and the voltage between OUT and LIM at 0.45 V or less
Bq in gnd I=4.2m*tanh(max(V(in,gnd),0))
Rr ref gnd 1Meg
Bi 0 x I=1m*tanh((2.77-V(ref,gnd))*300)-1m*(1+tanh((V(out,lim)-0.45)*150))
Rx x 0 1Meg
Cx x 0 300p
D1 x hi DL
Vhi hi 0 2
D2 lo x DL
Vlo lo 0 0
Bo in out I=max(V(x),0)*1.6*tanh(max(V(in,out)-1.2,0)*2)+1n*V(in,out)
.model DL D(Is=1e-12 N=0.05)
.ends
* --- unijunction transistors
.subckt SSP_UJT e b1 b2 params: Eta=0.65 Rbb=7k
* the emitter's current makes the part below it conduct, 50 uA halve its resistance
Ve e e1 0
D1 e1 x DE
.model DE D(Is=1e-14 N=1.2 Rs=6 Cjo=10p)
R2 b2 x {(1-Eta)*Rbb}
Bn 0 n I=1u*(max(I(Ve),0)/50u-V(n))
Rn n 0 1T
Cn n 0 0.3p
B1 x b1 I=V(x,b1)*(1+max(V(n),0))/{Eta*Rbb}
.ends
.subckt SSP_PUT a g k params: M=1
Q1 p g a QP
Q2 g p k QN
Rp p k {150k*M}
Cp p k 2p
.model QP PNP(Is=1e-15 Bf=30 Br=2 Rc=1 Cje=10p Cjc=5p Tf=20n Tr=100n)
.model QN NPN(Is=1e-15 Bf=80 Br=2 Rc=1 Cje=10p Cjc=5p Tf=5n Tr=100n)
.ends
* --- optocouplers
.subckt SSP_FASTOPTO a k vcc vo vb gnd params: K=0.2 Td=200n Imax=8m
Vs a a1 0
D1 a1 k LED
.model LED D(Is=2e-13 N=1.85 Rs=3 Cjo=40p Bv=5)
Bi 0 x I=1u*(max(I(Vs),0)*1000-V(x))
Rx x 0 1T
Cx x 0 {1u*Td/0.7}
* VB takes current away from the transistor
Rb vb gnd 1Meg
Bb vb gnd I=1u*tanh(V(vb,gnd)-0.7)
Bo vo gnd I=min(V(x)/1000*{K},{Imax})*tanh(max(V(vcc,gnd)-2,0))*tanh(V(vo,gnd)*12)*(0.5+0.5*tanh((V(vb,gnd)+0.4)*20))+1n*V(vo,gnd)
Bq vcc gnd I=(50u+V(x)*10u)*tanh(max(V(vcc,gnd),0))
.ends
.subckt SSP_LINOPTO a k c1 a1 c2 a2 params: K1=0.005 K3=1
* each photodiode gets its share of the light, its current flows from cathode to anode
Vs a x 0
D0 x k LED
.model LED D(Is=1e-18 N=1.7 Rs=3 Cjo=60p Bv=5)
Bl 0 l I=1u*(max(I(Vs),0)*1000-V(l))
Rl l 0 1T
Cl l 0 0.5p
Bp1 c1 a1 I=V(l)/1000*{K1}*tanh(max(V(c1,a1)+0.4,0)*20)
Bp2 c2 a2 I=V(l)/1000*{K1*K3}*tanh(max(V(c2,a2)+0.4,0)*20)
Dp1 a1 c1 DP
Dp2 a2 c2 DP
.model DP D(Is=1e-11 N=1.3 Rs=50 Cjo=10p Bv=100)
.ends
.subckt SSP_BARRIER a k c e x params: K=0.1
* X says how much light arrives: 0 V for none, 1 V for all of it. Open is all of it
Vs a a1 0
D1 a1 k LED
.model LED D(Is=1e-18 N=1.45 Rs=2 Cjo=40p Bv=5)
Vx vx 0 1
Rx vx x 1Meg
Bi 0 i I=1u*(max(I(Vs),0)*1000*min(max(V(x),0),1)-V(i))
Ri i 0 1T
Ci i 0 10p
Bc c e I=max(V(i),0)/1000*{K}*tanh(max(V(c,e),0)*8)+1n*V(c,e)
.ends
* --- modules
.subckt SERVO vcc gnd sig pos params: Lo=0.5 Hi=2.5 Angle=180 Start=90 Speed=600
* POS gives 10 mV for each degree. The length of a pulse, LO to HI in ms, sets the angle
Ri sig gnd 50k
A1 sig gnd 0 0 0 0 p 0 SCHMITT Vt=1.5 Vh=0.3
A2 p 0 0 0 0 0 pd 0 BUF Td=20u
A3 p 0 0 0 0 np 0 0 BUF Td=1n
A4 pd np 0 0 0 0 win 0 AND Td=1n
A5 p pd 0 0 0 res 0 0 OR Td=1n
Bw 0 w I=1u*V(p)-1m*V(res)*V(w)
Cw w 0 1n
Rw w 0 1T
Bh w h I=1m*V(win)*V(w,h)
Ch h 0 0.1n
Rh h 0 1T
* without a pulse it stays where it is
A6 win 0 0 0 0 0 got 0 SRFLOP Td=5n
Vst st 0 PWL(0 0 1u 1)
Bt t 0 V={Angle}*min(max((V(h)-{Lo})/{Hi-Lo},0),1)-V(d)
Bd 0 d I=V(st)*V(got)*1m*tanh(max(V(vcc,gnd)-3.5,0)*3)*{Speed/100}*tanh(V(t))+(1-V(st))*({Start}-V(d))
Cd d 0 10u
Rd d 0 1T
Bp pos 0 V=V(d)/100
Bq vcc gnd I=(6m+200m*V(got)*abs(tanh(V(t))))*tanh(max(V(vcc,gnd),0))
.ends
.subckt HCSR04 vcc trig echo gnd params: Dist=50
* a pulse at TRIG starts it. ECHO is high for 58.3 us for each cm
Bq vcc gnd I=2m*tanh(max(V(vcc,gnd),0))
Rt trig gnd 10k
Vh one 0 1
A1 trig gnd 0 0 0 nt 0 0 SCHMITT Vt=1.5 Vh=0.3
A2 one 0 nt 0 done 0 run 0 DFLOP Td=10n
Bw 0 w I=1u*V(run)-10m*(1-V(run))*V(w)
Cw w 0 1n
Rw w 0 1T
Ba a 0 V=V(w)-0.46
Bb b 0 V=V(w)-0.46-min({Dist}*0.0583,38)
A3 a 0 0 0 0 0 s1 0 SCHMITT Vt=0 Vh=1m
A4 b 0 0 0 0 ns2 done 0 SCHMITT Vt=0 Vh=1m
A5 s1 ns2 0 0 0 0 e 0 AND Td=10n Trise=100n
Be gnd echo I=(V(e)*V(vcc,gnd)-V(echo,gnd))/100
.ends
.subckt SSP_MODULE vcc out gnd params: On=1 For=2 Vh=3.3 Iq=50u Ro=1k
Bq vcc gnd I={Iq}*tanh(max(V(vcc,gnd),0))
Ve e 0 PULSE(0 1 {On} 10u 10u {For} 1e6)
Bo gnd out I=(V(e)*min({Vh},max(V(vcc,gnd)-0.1,0))-V(out,gnd))/{Ro}
.ends
.subckt PIR_SR501 vcc out gnd params: On=1 Hold=3
X1 vcc out gnd SSP_MODULE On={On} For={Hold} Vh=3.3 Iq=50u
.ends
.subckt TTP223 vcc out gnd params: On=10m For=50m
X1 vcc out gnd SSP_MODULE On={On} For={For} Vh=5.5 Iq=3u Ro=100
.ends
.subckt SSP_IRRX vs out gnd ir params: F=38k
* light that blinks with F pulls OUT low. IR is the light: 1 V for a strong one
Bq vs gnd I=0.45m*tanh(max(V(vs,gnd),0))
Rir ir gnd 1Meg
Bn in 0 V=V(ir,gnd)
L1 in a {10k/6.283185/F}
C1 a x {1/(6.283185*F*10k)}
R1 x 0 1k
* the size of it, over some periods
Be 0 env I=1u*(max(V(x),0)*3.2-V(env))
Re env 0 1T
Ce env 0 {6u/F}
A1 env 0 0 0 0 0 s 0 SCHMITT Vt=0.25 Vh=0.08 Trise=1u
Rp vs out 33k
Bo out gnd I=V(s)*5m*tanh(V(out,gnd)*20)
.ends
.subckt BUZZER p n params: F=2.3k V=5 I=30m
* beeps by itself: its current is switched with F
Bs s 0 V=0.5+0.5*tanh(20*sin(6.283185*{F}*time))
Bi p n I={I}*(0.17+1.92*V(s))*tanh(max(V(p,n)-0.3*{V},0)*2/{V})
C1 p n 10n
.ends
.subckt BUZZER_PASSIVE p n params: R=16 L=0.5m F=2.4k
* a small magnetic loudspeaker with one tone that it likes
R1 p a {R}
L1 a b {L}
Rr b n {R}
Lr b n {R/(6.283185*F*8)}
Cr b n {8/(6.283185*F*R)}
.ends
.subckt JOYSTICK vcc gnd vrx vry sw params: X=0.5 Y=0.5 Press=0
* two potentiometers of 10k and a button to ground
Rx1 vcc vrx {10k*(1-min(max(X,0.005),0.995))}
Rx2 vrx gnd {10k*min(max(X,0.005),0.995)}
Ry1 vcc vry {10k*(1-min(max(Y,0.005),0.995))}
Ry2 vry gnd {10k*min(max(Y,0.005),0.995)}
Rs sw gnd {1e9*(1-min(max(Press,0),1))+1}
.ends
* --- logic for motors
.subckt L297 clock cwccw halffull reset enable vref sens1 sens2 control a b c d inh1 inh2 home vcc gnd params: F=20k
Bq vcc gnd I=50m*tanh(max(V(vcc,gnd),0))
Ri1 clock gnd 100k
Ri2 cwccw gnd 100k
Ri3 halffull gnd 100k
Ri4 reset gnd 100k
Ri5 enable gnd 100k
Ri6 control gnd 100k
Ri7 vref gnd 1Meg
Ri8 sens1 gnd 1Meg
Ri9 sens2 gnd 1Meg
A1 clock gnd 0 0 0 0 ck 0 SCHMITT Vt=1.6 Vh=0.3
A2 cwccw gnd 0 0 0 down 0 0 SCHMITT Vt=1.6 Vh=0.3
A3 halffull gnd 0 0 0 full half 0 SCHMITT Vt=1.6 Vh=0.3
A4 reset gnd 0 0 0 nr 0 0 SCHMITT Vt=1.6 Vh=0.3
A5 enable gnd 0 0 0 0 en 0 SCHMITT Vt=1.6 Vh=0.3
A6 control gnd 0 0 0 ni phases 0 SCHMITT Vt=1.6 Vh=0.3
* one of eight states, and it adds 1, 2, -1 or -2
A10 down full 0 0 0 0 s1 0 OR Td=1n
A11 q0 half 0 0 0 0 d0 0 XOR Td=1n
A12 q0 half 0 0 0 0 c0 0 AND Td=1n
A13 q1 s1 0 0 0 0 x1 0 XOR Td=1n
A14 x1 c0 0 0 0 0 d1 0 XOR Td=1n
A15 q1 s1 0 0 0 0 g1 0 AND Td=1n
A16 x1 c0 0 0 0 0 g2 0 AND Td=1n
A17 g1 g2 0 0 0 0 c1 0 OR Td=1n
A18 q2 down 0 0 0 0 x2 0 XOR Td=1n
A19 x2 c1 0 0 0 0 d2 0 XOR Td=1n
A20 d0 0 ck 0 nr n0 q0 0 DFLOP Td=200n
A21 d1 0 ck 0 nr n1 q1 0 DFLOP Td=200n
A22 d2 0 ck 0 nr n2 q2 0 DFLOP Td=200n
* states 0 to 7: BD D AD A AC C BC B
Bs st 0 V=V(q0)+2*V(q1)+4*V(q2)
A30 n2 q1 0 0 0 0 a1 0 AND Td=1n
A31 q2 n1 n0 0 0 0 a2 0 AND Td=1n
A32 a1 a2 0 0 0 0 pa 0 OR Td=1n
A33 q2 q1 0 0 0 0 b1 0 AND Td=1n
A34 n2 n1 n0 0 0 0 b2 0 AND Td=1n
A35 b1 b2 0 0 0 0 pb 0 OR Td=1n
A36 q2 n1 0 0 0 0 e1 0 AND Td=1n
A37 q2 q1 n0 0 0 0 e2 0 AND Td=1n
A38 e1 e2 0 0 0 0 pc 0 OR Td=1n
A39 n2 n1 0 0 0 0 f1 0 AND Td=1n
A40 n2 q1 n0 0 0 0 f2 0 AND Td=1n
A41 f1 f2 0 0 0 0 pd 0 OR Td=1n
A42 pa pb 0 0 0 0 on1 0 OR Td=1n
A43 pc pd 0 0 0 0 on2 0 OR Td=1n
* an oscillator switches on, the voltage at a sense resistor off again
Vosc osc 0 PULSE(0 1 0 20n 20n 1u {1/F})
Bc1 m1 0 V=V(sens1,vref)
Bc2 m2 0 V=V(sens2,vref)
A50 m1 0 0 0 0 0 r1 0 SCHMITT Vt=0 Vh=2m Td=500n
A51 m2 0 0 0 0 0 r2 0 SCHMITT Vt=0 Vh=2m Td=500n
A52 r1 0 0 0 0 nr1 0 0 BUF Td=1n
A53 r2 0 0 0 0 nr2 0 0 BUF Td=1n
A54 osc nr1 0 0 0 0 t1 0 AND Td=1n
A55 osc nr2 0 0 0 0 t2 0 AND Td=1n
A56 t1 r1 0 0 0 0 k1 0 SRFLOP Td=5n
A57 t2 r2 0 0 0 0 k2 0 SRFLOP Td=5n
* CONTROL high chops the phases, low chops INH1 and INH2
A58 k1 ni 0 0 0 0 kp1 0 OR Td=1n
A59 k2 ni 0 0 0 0 kp2 0 OR Td=1n
A60 k1 phases 0 0 0 0 ki1 0 OR Td=1n
A61 k2 phases 0 0 0 0 ki2 0 OR Td=1n
A62 pa kp1 en 0 0 0 oa 0 AND Td=100n Trise=50n
A63 pb kp1 en 0 0 0 ob 0 AND Td=100n Trise=50n
A64 pc kp2 en 0 0 0 oc 0 AND Td=100n Trise=50n
A65 pd kp2 en 0 0 0 od 0 AND Td=100n Trise=50n
A66 on1 ki1 en 0 0 0 oi1 0 AND Td=100n Trise=50n
A67 on2 ki2 en 0 0 0 oi2 0 AND Td=100n Trise=50n
A68 n0 n1 n2 0 0 0 hm 0 AND Td=100n
Ba gnd a I=(V(oa)*max(V(vcc,gnd)-0.5,0)-V(a,gnd))/100
Bb gnd b I=(V(ob)*max(V(vcc,gnd)-0.5,0)-V(b,gnd))/100
Bc gnd c I=(V(oc)*max(V(vcc,gnd)-0.5,0)-V(c,gnd))/100
Bd gnd d I=(V(od)*max(V(vcc,gnd)-0.5,0)-V(d,gnd))/100
Bi1 gnd inh1 I=(V(oi1)*max(V(vcc,gnd)-0.5,0)-V(inh1,gnd))/100
Bi2 gnd inh2 I=(V(oi2)*max(V(vcc,gnd)-0.5,0)-V(inh2,gnd))/100
Bh home gnd I=(1-V(hm))*V(home,gnd)/50+1n*V(home,gnd)
.ends
.subckt MC33035 sa sb sc fwd en brake verr isen at bt ct ab bb cb fault vcc gnd params: F=25k
* hall sensors, 60 degrees apart or 120, decide which two of six MOSFETs are on
Bq vcc gnd I=15m*tanh(max(V(vcc,gnd)/5,0))
Vr r5 gnd 5
Rh1 r5 sa 20k
Rh2 r5 sb 20k
Rh3 r5 sc 20k
Re r5 en 100k
Rf r5 fwd 100k
Rb r5 brake 100k
Rv verr gnd 1Meg
Ris isen gnd 1Meg
A1 sa gnd 0 0 0 na ha 0 SCHMITT Vt=1.8 Vh=0.3
A2 sb gnd 0 0 0 nb hb 0 SCHMITT Vt=1.8 Vh=0.3
A3 sc gnd 0 0 0 nc hc 0 SCHMITT Vt=1.8 Vh=0.3
A4 fwd gnd 0 0 0 0 f 0 SCHMITT Vt=1.6 Vh=0.3
A5 en gnd 0 0 0 0 e 0 SCHMITT Vt=1.6 Vh=0.3
A6 brake gnd 0 0 0 nbr br 0 SCHMITT Vt=1.6 Vh=0.3
X1 vcc gnd ok SSP_UVLO Von=8.9 Voff=8.7
* the current limit ends a period of the oscillator
Vosc ramp 0 PULSE(1.5 4.1 0 {0.93/F} {0.05/F} 1n {1/F})
Vclk osc 0 PULSE(0 1 0 20n 20n {0.03/F} {1/F})
Bp pw 0 V=V(verr,gnd)-V(ramp)
A7 pw 0 0 0 0 0 w 0 SCHMITT Vt=0 Vh=5m
Bl il 0 V=V(isen,gnd)-0.1
A8 il 0 0 0 0 nl l 0 SCHMITT Vt=0 Vh=1m Td=200n
A9 osc nl 0 0 0 0 set 0 AND Td=1n
A10 set l 0 0 0 0 lim 0 SRFLOP Td=5n
* three sensors that are the same are an error
A11 ha hb hc 0 0 0 all 0 AND Td=1n
A12 na nb nc 0 0 0 none 0 AND Td=1n
A13 all none 0 0 0 good 0 0 OR Td=1n
A14 good e ok nbr 0 0 run 0 AND Td=10n
A15 run w lim 0 0 0 low 0 AND Td=10n
* forward: A and not B, B and not C, C and not A. Backwards the two sides change places
A20 ha nb 0 0 0 0 p1 0 AND Td=1n
A21 hb nc 0 0 0 0 p2 0 AND Td=1n
A22 hc na 0 0 0 0 p3 0 AND Td=1n
A23 na hb 0 0 0 0 m1 0 AND Td=1n
A24 nb hc 0 0 0 0 m2 0 AND Td=1n
A25 nc ha 0 0 0 0 m3 0 AND Td=1n
""" + "\n".join(f"""Bt{k} ut{k} 0 V=V(run)*(V(f)*V(p{k})+(1-V(f))*V(m{k}))
Bm{k} um{k} 0 V=max(V(low)*(V(f)*V(m{k})+(1-V(f))*V(p{k})),V(br)*V(ok))
A3{k} ut{k} 0 0 0 0 0 t{k} 0 BUF Td=100n Trise=50n
A4{k} um{k} 0 0 0 0 0 b{k} 0 BUF Td=100n Trise=50n
Bo{k} {o}t gnd I=V(t{k})*50m*tanh(V({o}t,gnd)*4)+1n*V({o}t,gnd)
Bu{k} gnd {o}b I=0.1*tanh((V(b{k})*max(V(vcc,gnd)-1.5,0)-V({o}b,gnd))*0.5)""" for k, o in ((1, "a"), (2, "b"), (3, "c"))) + """
A50 good ok nl e 0 0 fine 0 AND Td=10n
Bf fault gnd I=(1-V(fine))*16m*tanh(V(fault,gnd)*4)+1n*V(fault,gnd)
.ends
"""


def sinks(name, many, factor, amps):
    """A shift register, a latch for each output and a current source behind it."""
    rows = ["Bq vdd gnd I=5m*tanh(max(V(vdd,gnd),0))", "Vref r1 gnd 1.25", "Vm r1 rext 0",
            f"Bi i 0 V=min(max(I(Vm),0)*{factor * 1000},{amps})"]
    for k, (pin, node) in enumerate((("sdi", "0 s"), ("clk", "0 ck"), ("le", "0 l"), ("oe", "on 0"))):
        rows += [f"A{k} {pin} gnd 0 0 0 {node} 0 SCHMITT Vt=1.5 Vh=0.3 Td=5n", f"R{k} {pin} gnd 500k"]
    for k in range(many):
        rows += [f"As{k} {f's{k - 1}' if k else 's'} 0 ck 0 0 n{k} s{k} 0 DFLOP Td=15n",
                 f"Aa{k} s{k} l 0 0 0 0 x{k} 0 AND Td=2n", f"Ab{k} n{k} l 0 0 0 0 y{k} 0 AND Td=2n",
                 f"Al{k} x{k} y{k} 0 0 0 0 q{k} 0 SRFLOP Td=5n", f"Ao{k} q{k} on 0 0 0 0 o{k} 0 AND Td=40n Trise=40n",
                 f"Bo{k} out{k} gnd I=(V(o{k})*V(i)*1m+1n)*tanh(V(out{k},gnd)*6)"]
    rows += [f"Bs gnd sdo I=(V(s{many - 1})*V(vdd,gnd)-V(sdo,gnd))/100"]
    return "\n".join(rows)


def and_or(part, series):
    """4085: two times two ANDs, a NOR and INH. 4086: four ANDs in one."""
    if part == "4085":
        m = Model(part, series, "A B C D INH Y")
        m.read(A="i0", B="i1", C="i2", D="i3", INH="off")
        m.logic("AND", ["i0", "i1"], q="x1")
        m.logic("AND", ["i2", "i3"], q="x2")
        m.logic("OR", ["x1", "x2", "off"], q="x")
    else:
        m = Model(part, series, "A B C D E F G H INH EN Y")
        m.read(**{p: f"i{k}" for k, p in enumerate("ABCDEFGH")}, INH="off", EN="/noen")
        for k in range(4):
            m.logic("AND", [f"i{2 * k}", f"i{2 * k + 1}"], q=f"x{k}")
        m.logic("OR", ["x0", "x1", "x2", "x3", "off"], q="u")
        m.logic("OR", ["u", "noen"], q="x")
    m.write("Y", "x", 200, inverted=True)
    return m


def divider_4521(part, series, first=18, stages=24):
    """24 stages, the last seven have outputs. The test makes one with fewer."""
    m = Model(part, series, "IN RST " + " ".join(f"Q{k}" for k in range(first, stages + 1)))
    m.read(IN="ck", RST="r")
    m.logic("BUF", ["ck"], nq="k0")
    for k in range(1, stages + 1):
        m.logic("DFLOP", [f"n{k}", "0", f"{'k0' if k == 1 else f'n{k - 1}'}", "0", "r"], q=f"s{k}", nq=f"n{k}")
    for k in range(first, stages + 1):
        m.write(f"Q{k}", f"s{k}", 400)
    return m


def timer_4047():
    """An oscillator with its resistor and capacitor as parameters, and a flip-flop behind it."""
    k = "{5e-9/VCC}"
    return f""".subckt CD4047 AST RST OSC Q NQ params: VCC=5 R=100k C=1n
.param rq={{2000/VCC}} t={{VCC/2}}
* with AST high: OSC has a period of 2.2 R C, and Q half of its frequency
Ra AST 0 100Meg
Rr RST 0 100Meg
A1 AST 0 0 0 0 0 on 0 BUF Ref={{t}}
A2 RST 0 0 0 0 0 rs 0 BUF Ref={{t}}
A3 on 0 0 0 0 off 0 0 BUF
Bw 0 w I=V(on)*1u*(2*V(x)-1)-V(off)*1m*(V(w)+0.4)
Cw w 0 {{1.1u*R*C}}
Rw w 0 1T
A4 w 0 0 0 0 x 0 0 SCHMITT Vt=0 Vh=0.5 Td=1n
A5 x on 0 0 0 0 o 0 AND Td=1n
A6 nh 0 o 0 rs nh h 0 DFLOP Td=1n
A7 o 0 0 0 0 0 OSC 0 BUF Ref=0.5 Vhigh={{VCC}} Td={{20*{k[1:-1]}}} Trise={{60*{k[1:-1]}}} Rout={{rq}}
A8 h 0 0 0 0 NQ Q 0 BUF Ref=0.5 Vhigh={{VCC}} Td={{100*{k[1:-1]}}} Trise={{60*{k[1:-1]}}} Rout={{rq}}
.ends"""


def logic():
    return [and_or("4085", CD).text(), and_or("4086", CD).text(), divider_4521("4521", CD).text(), timer_4047(),
            wide_gate("4078", HC, 15).text(), latch_75("75", HC).text()]


def text():
    out = [SHARED + CLASSICS + "*"]

    def sub(name, pins, body, params=""):
        out.append(f".subckt {name} {pins}{' params: ' + params if params else ''}\n{body}\n.ends")
    for n, volts, _, amps, drop, iq, *_ in regulators():
        floor = .75 * drop if drop > 1 else 0
        sub(n, "in gnd out", f"X1 in gnd out SSP_LDO Vo={volts} Iq={g(iq)} Ilim={g(1.5 * amps)} Vfl={g(floor)} Vs={g((drop - floor) * .97 / math.atanh(2 / 3))} Rl={g(.01 * drop / amps)}")
    for n, (mhz, sr, ib, ma, _, _, hi, lo, amps, db, _) in OPAMPS.items():
        sub(n, "inp inn vcc vee out", f"X1 inp inn vcc vee out SSP_OPAMP Aol={g(10 ** (db / 20))} GBW={mhz}Meg SR={sr}Meg Ib={g(ib)} Rin={'1T' if ib < 1e-9 else '5Meg'} "
            f"Iq={ma}m Hi={hi} Lo={lo} Isrc={amps} Isnk={amps} Ro=50")
    for n, (us, ib, sink, ma, _, _) in OPEN.items():
        sub(n, "inp inn vcc vee out", f"X1 inp inn vcc vee out SSP_COMPARATOR Ib={g(ib)} Isnk={sink}m Iq={ma}m K={g(.42 / us)}")
    for n, (td, ib, mv, amps, ohms, ua, _, _) in PUSH.items():
        sub(n, "inp inn vcc vee out", f"X1 inp inn vcc vee out SSP_PUSHCOMP Td={td}n Ib={g(ib)} Vh={mv}m Isc={amps} Roh={ohms} Rol={ohms} Iq={ua}u")
    for n, (kilo, mhz, ma, rail, ib, *_) in INAMPS.items():
        first = f"SSP_OPAMP GBW=20Meg Ib={g(ib)} Rin=10G Aol=10Meg SR=40Meg Iq=0 Hi=1 Lo=1 Ro=20"
        sub(n, "inp inn rg1 rg2 vcc vee out ref", f"X1 inp rg2 vcc vee a {first}\nX2 inn rg1 vcc vee b {first}\nR1 a rg2 {kilo / 2}K\nR2 b rg1 {kilo / 2}K\n"
            f"R3 b m 40K\nR4 m out 40K\nR5 a p 40K\nR6 p ref 40K\nX3 p m vcc vee out SSP_OPAMP GBW={2 * mhz}Meg Aol=10Meg SR=4Meg Iq={ma}m Hi={rail} Lo={rail} Isrc=10m Isnk=10m Ro=20\nRg rg1 rg2 "
            + ("505.05" if n == "INA131" else "1G"))
    for n, (r1, r2, mhz, sr, ma, rail, *_) in DIFFAMPS.items():
        sub(n, "inp inn vcc vee out ref sense", f"R1 inn m {r1}K\nR2 m sense {r2}K\nR3 inp p {r1}K\nR4 p ref {r2}K\nRz sense out 10Meg\n"
            f"X1 p m vcc vee out SSP_OPAMP GBW={g(mhz * (1 + r2 / r1))}Meg Aol=1Meg SR={sr}Meg Iq={ma}m Hi={rail} Lo={rail} Isrc=30m Isnk=30m Ro=30")
    for n, (mhz, sr, ma, *_, rail) in MULTIPLIERS.items():
        ins = "\n".join(f"R{p} {p} 0 1G" for p in ("x1", "x2", "y1", "y2", "z1", "z2"))
        sub(n, "x1 x2 y1 y2 z1 z2 out vcc vee", f"{ins}\nBp p 0 V=min(max(V(x1,x2),-12),12)*min(max(V(y1,y2),-12),12)/10\nEz z 0 z1 z2 1\n"
            f"X1 p z vcc vee out SSP_OPAMP Aol=1Meg GBW={mhz}Meg SR={sr}Meg Iq={ma}m Hi={rail} Lo={rail} Isrc=30m Isnk=30m Ro=30")
    for n, (ctr, ma) in OPTOS.items():
        sub(n, "a k c e", f"X1 a k c b e SSP_OPTO CTR={ctr / 100} Iref={ma}m\nRb b e 1G")
    for n, (ctr, _, ns, ma) in FAST.items():
        sub(n, "a k vcc vo vb gnd", f"X1 a k vcc vo vb gnd SSP_FASTOPTO K={ctr / 100} Td={ns}n Imax={ma}m")
    for n, (share, ratio) in LINEAR.items():
        sub(n, "a k c1 a1 c2 a2", f"X1 a k c1 a1 c2 a2 SSP_LINOPTO K1={share / 100:g} K3={ratio}")
    for n, (share, *_) in BARRIERS.items():
        sub(n, "a k c e x", f"X1 a k c e x SSP_BARRIER K={share / 100}")
    for n, (_, _, ohms, ma, on, off) in PHOTO.items():
        sub(n, "a k d1 d2", f"X1 a k d1 d2 PHOTOMOS Ron={ohms} Ift={ma}m Ton={on}m Toff={off}m")
    for n, (many, factor, amps, *_) in SINKS.items():
        sub(n, f"sdi clk le oe rext {' '.join(f'out{k}' for k in range(many))} sdo vdd gnd", sinks(n, many, factor, amps))
    for n, (ohms, amps, start, inputs, *_) in BRIDGES.items():
        out.append(bridge(n, "vm in1 in2 gnd out1 out2", inputs, ohms, amps, uvlo=(start, start - .2)))
    for n, (amps, t1, t2, _, _, start, inv) in GATES.items():
        sub(n, "in vdd com out", f"X1 in vdd com out SSP_GATE Ton={t2 if inv else t1}n Toff={t1 if inv else t2}n Isrc={g(1.3 * amps)} Isnk={g(1.3 * amps)} "
            f"Roh={g(5 / amps)} Rol={g(4 / amps)} Von={start} Voff={g(start - .2)} Inv={inv}")
    for n, (on, off, t1, t2, _, _, _, a, b) in HALVES.items():
        sub(n, "hin lin vcc com vb ho vs lo", f"X1 hin lin vcc com vb ho vs lo SSP_HALF Ton={t1}n Toff={t2}n Isrc={on} Isnk={off} Roh={g(6 / on)} Rol={g(5 / off)} Von={a} Voff={b} Vonb={g(a - 1)} Voffb={g(b - 1)}")
    for n, (amps, td, ma, _, _, start) in OPTODRIVERS.items():
        sub(n, "a k vdd vo vss", f"X1 a k vdd vo vss SSP_OPTODRV Imax={g(1.2 * amps)} Td={td}n Ift={ma}m Von={start}")
    for n, (eta, ohms) in UJTS.items():
        sub(n, "e b1 b2", f"X1 e b1 b2 SSP_UJT Eta={eta} Rbb={g(ohms)}")
    for n, m in PUTS.items():
        sub(n, "a g k", f"X1 a g k SSP_PUT M={m}")
    for n, (kind, _, amps, gain, ft, *_) in BIPOLARS.items():
        out.append(f".model {n} {kind}(Is={g(3e-14 * amps)} Bf={gain * 1.15:g} Nf=1 Vaf=150 Ikf={g(amps * .8)} Ise={g(1e-13 * amps)} Ne=1.6 Br=3 Rb={g(4 / amps)} Rc={g(.15 / amps)} Re={g(.04 / amps)} "
                   f"Cje={g(120 * amps)}p Cjc={g(30 * amps)}p Tf={g(1 / (2 * math.pi * ft) * .9)} Tr={g(2e6 / ft * 1e-6)})")
    sub("BRX49", "a g k", "X1 a g k SSP_SCR Igt=60u Ih=3m Vdrm=400 Rs=250m Von=1")
    for n, khz in IRRECEIVERS.items():
        sub(n, "vs out gnd ir", f"X1 vs out gnd ir SSP_IRRX F={khz}k")
    # keys: the one with this number connects its row with its column
    for rows, columns in ((4, 4), (4, 3)):
        sub(f"KEYPAD{rows}X{columns}", " ".join([*(f"r{k}" for k in range(1, rows + 1)), *(f"c{k}" for k in range(1, columns + 1))]),
            "\n".join(f"R{r * columns + c + 1} r{r + 1} c{c + 1} {{20+1e9*min(abs(Key-{r * columns + c + 1}),1)}}" for r in range(rows) for c in range(columns)), "Key=0")
    led = ".model DS D(Is=1e-19 N=1.85 Rs=5 Cjo=20p Eg=1.9)"
    sub("BARGRAPH10", " ".join([f"a{k}" for k in range(1, 11)] + [f"k{k}" for k in range(1, 11)]), "\n".join(f"D{k} a{k} k{k} DS" for k in range(1, 11)) + "\n" + led)
    segments = ["sa", "sb", "sc", "sd", "se", "sf", "sg", "dot"]
    for digits in (2, 4):
        for kind in ("CC", "CA"):
            sub(f"SEG7X{digits}_{kind}", " ".join([*segments, *(f"c{d}" for d in range(1, digits + 1))]),
                "\n".join(f"D{d}{k} {s} c{d} DS" if kind == "CC" else f"D{d}{k} c{d} {s} DS" for d in range(1, digits + 1) for k, s in enumerate(segments)) + "\n" + led)
    sub("LEDMATRIX8X8", " ".join([*(f"r{k}" for k in range(1, 9)), *(f"c{k}" for k in range(1, 9))]),
        "\n".join(f"D{r}{c} r{r} c{c} DS" for r in range(1, 9) for c in range(1, 9)) + "\n" + led)
    return "\n".join([*out, *logic()]) + "\n"


if __name__ == "__main__":
    LIB.write_text(text(), encoding="utf-8", newline="\n")
