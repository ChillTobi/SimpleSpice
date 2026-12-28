"""The component types, and the values their parts can be searched by."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Spec:
    label: str
    unit: str
    tip: str


# Typical values in SI units, without a sign also for PNP and P-channel. Only what decides
# whether a part fits: more would make the search hard to use.
SPECS = {
    "VCEO": Spec("VCEO", "V", "Largest voltage from collector to emitter"),
    "IC": Spec("IC", "A", "Largest collector current"),
    "hFE": Spec("hFE", "", "Current gain, typical, at its best collector current"),
    "fT": Spec("fT", "Hz", "Transition frequency, typical"),
    "VDS": Spec("VDS", "V", "Largest voltage from drain to source"),
    "ID": Spec("ID", "A", "Largest drain current"),
    "VGSth": Spec("VGS(th)", "V", "Gate voltage at which it begins to conduct, typical"),
    "RDSon": Spec("RDS(on)", "Ω", "Resistance when it is fully on, typical"),
    "Qg": Spec("Qg", "C", "Total gate charge, typical: less switches faster"),
    "VGSoff": Spec("VGS(off)", "V", "Gate voltage that switches it off, typical"),
    "IDSS": Spec("IDSS", "A", "Drain current at a gate voltage of 0 V, typical"),
    "VR": Spec("VR", "V", "Largest reverse voltage"),
    "IF": Spec("IF", "A", "Largest forward current"),
    "VF": Spec("VF", "V", "Forward voltage at the current IF, typical (LED: at 20 mA)"),
    "trr": Spec("trr", "s", "Reverse recovery time"),
    "VZ": Spec("VZ", "V", "Zener voltage"),
    "P": Spec("P", "W", "Largest power"),
    "Vmin": Spec("VS min", "V", "Lowest supply voltage"),
    "Vmax": Spec("VS max", "V", "Highest supply voltage"),
    "GBW": Spec("GBW", "Hz", "Bandwidth at a gain of 1, typical"),
    "SR": Spec("SR", "V/s", "Slew rate, typical: 1M is 1 V/µs"),
    "Vout": Spec("Vout", "V", "Output voltage, or the reference voltage of an adjustable part"),
    "Vinmax": Spec("Vin max", "V", "Highest input voltage"),
    "Iout": Spec("Iout", "A", "Largest output current"),
    "Vdrop": Spec("Dropout", "V", "What the input has to be above the output at full current, typical"),
    "Iq": Spec("IQ", "A", "Current that it needs for itself, typical"),
    "Fsw": Spec("Frequency", "Hz", "Switching frequency"),
    "Imin": Spec("Imin", "A", "Smallest current that it needs, typical"),
    "Imax": Spec("Imax", "A", "Largest current"),
    "TC": Spec("Drift", "ppm/K", "Change with the temperature, typical. 100 ppm/K: 0.01 % per kelvin"),
}


@dataclass(frozen=True)
class Kind:
    generic: str                    # the part that a new component is
    models: tuple[str, ...]         # .model types that fit, and SUBCKT
    pins: tuple[str, ...]           # in the order of the symbol
    specs: tuple[str, ...]


_BJT = ("VCEO", "IC", "hFE", "fT")
_FET = ("VDS", "ID", "VGSth", "RDSon", "Qg")
_CBE, _DGS, _AK = ("C", "B", "E"), ("D", "G", "S"), ("A", "K")
_REG = ("Vout", "Vinmax", "Iout", "Vdrop", "Iq")
_IGO, _IAO = ("IN", "GND", "OUT"), ("IN", "ADJ", "OUT")
_OPAMP = ("IN+", "IN-", "V+", "V-", "OUT")
KINDS = {
    "Diode": Kind("D", ("D", "SUBCKT"), _AK, ("VR", "IF", "VF", "trr")),
    "Schottky diode": Kind("SCHOTTKY", ("D", "SUBCKT"), _AK, ("VR", "IF", "VF")),
    "Zener diode": Kind("ZENER", ("D", "SUBCKT"), _AK, ("VZ", "P")),
    "LED": Kind("LED", ("D", "SUBCKT"), _AK, ("VF", "IF")),
    "NPN transistor": Kind("NPN", ("NPN", "SUBCKT"), _CBE, _BJT),
    "PNP transistor": Kind("PNP", ("PNP", "SUBCKT"), _CBE, _BJT),
    "NPN Darlington": Kind("NPND", ("NPN", "SUBCKT"), _CBE, ("VCEO", "IC", "hFE")),
    "PNP Darlington": Kind("PNPD", ("PNP", "SUBCKT"), _CBE, ("VCEO", "IC", "hFE")),
    "N-MOSFET": Kind("GNMOS", ("NMOS", "VDMOS", "SUBCKT"), _DGS, _FET),
    "P-MOSFET": Kind("GPMOS", ("PMOS", "VDMOS", "SUBCKT"), _DGS, _FET),
    "N-JFET": Kind("NJF", ("NJF", "SUBCKT"), _DGS, ("VGSoff", "IDSS")),
    "P-JFET": Kind("PJF", ("PJF", "SUBCKT"), _DGS, ("VGSoff", "IDSS")),
    "Op-amp": Kind("OPAMP_RR", ("SUBCKT",), _OPAMP, ("Vmin", "Vmax", "GBW", "SR")),
    "Comparator": Kind("LM393", ("SUBCKT",), _OPAMP, ("Vmin", "Vmax")),
    "Voltage regulator": Kind("VREG", ("SUBCKT",), _IGO, _REG),
    "Adjustable regulator": Kind("VREG_ADJ", ("SUBCKT",), _IAO, _REG[:-1]),
    "Negative regulator": Kind("VREGN", ("SUBCKT",), _IGO, _REG),
    "Adjustable negative regulator": Kind("LM337", ("SUBCKT",), _IAO, _REG[:-1]),
    "Step-down converter": Kind("BUCK", ("SUBCKT",), ("VIN", "OUT", "GND", "FB", "ON/OFF"),
                                ("Vout", "Vinmax", "Iout", "Fsw")),
    "Shunt reference": Kind("SHUNTREF", ("SUBCKT",), _AK, ("Vout", "Imin", "Imax", "TC")),
    "Adjustable shunt reference": Kind("TL431", ("SUBCKT",), ("K", "A", "REF"),
                                       ("Vout", "Imin", "Imax")),
    "Series reference": Kind("VREFS", ("SUBCKT",), _IGO, ("Vout", "Vinmax", "TC", "Iq")),
}
