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
    "R1": Spec("R1", "Ω", "Resistor inside, in series with the base"),
    "R2": Spec("R2", "Ω", "Resistor inside, from base to emitter"),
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
    "VF1": Spec("VF 1", "V", "Forward voltage of the first LED at 20 mA, typical"),
    "VF2": Spec("VF 2", "V", "Forward voltage of the second LED at 20 mA, typical"),
    "VFr": Spec("VF red", "V", "Forward voltage of the red LED at 20 mA, typical"),
    "VFg": Spec("VF green", "V", "Forward voltage of the green LED at 20 mA, typical"),
    "VFb": Spec("VF blue", "V", "Forward voltage of the blue LED at 20 mA, typical"),
    "Cv": Spec("C", "F", "Capacitance at a reverse voltage of 3 V or 4 V, typical"),
    "Ratio": Spec("Ratio", "", "Largest capacitance divided by the smallest, over the tuning range"),
    "Rs10": Spec("Rs", "Ω", "Resistance for radio frequencies at 10 mA, typical"),
    "trr": Spec("trr", "s", "Reverse recovery time"),
    "VZ": Spec("VZ", "V", "Zener voltage"),
    "P": Spec("P", "W", "Largest power"),
    "Vmin": Spec("VS min", "V", "Lowest supply voltage"),
    "Vmax": Spec("VS max", "V", "Highest supply voltage"),
    "GBW": Spec("GBW", "Hz", "Bandwidth at a gain of 1, typical"),
    "SR": Spec("SR", "V/s", "Slew rate, typical: 1M is 1 V/µs"),
    "Vout": Spec("Vout", "V", "Output voltage, or the reference voltage of an adjustable part"),
    "Vin": Spec("Vin", "V", "Input voltage, typical"),
    "Eff": Spec("Efficiency", "%", "Output power in percent of the input power at full load, typical"),
    "Vinmax": Spec("Vin max", "V", "Highest input voltage"),
    "Iout": Spec("Iout", "A", "Largest output current"),
    "Vdrop": Spec("Dropout", "V", "What the input has to be above the output at full current, typical"),
    "Iq": Spec("IQ", "A", "Current that it needs for itself, typical"),
    "Isw": Spec("Switch", "A", "Largest current of the switch inside, typical"),
    "Vstart": Spec("Start", "V", "Supply voltage at which it starts, typical"),
    "Vstop": Spec("Stop", "V", "Supply voltage at which it stops again, typical"),
    "Dmax": Spec("Duty max", "%", "Largest part of a period that the output is on, typical"),
    "VCES": Spec("VCES", "V", "Largest voltage from collector to emitter"),
    "VCEsat": Spec("VCE(sat)", "V", "Voltage that is left when it is on, typical"),
    "VGEth": Spec("VGE(th)", "V", "Gate voltage at which it begins to conduct, typical"),
    "Fsw": Spec("Frequency", "Hz", "Switching frequency"),
    "Imin": Spec("Imin", "A", "Smallest current that it needs, typical"),
    "Imax": Spec("Imax", "A", "Largest current"),
    "TC": Spec("Drift", "ppm/K", "Change with the temperature, typical. 100 ppm/K: 0.01 % per kelvin"),
    "Gain": Spec("Gain", "", "Output voltage divided by the voltage between the inputs"),
    "BW": Spec("Bandwidth", "Hz", "Frequency at which the gain has fallen by 3 dB, typical"),
    "Mu": Spec("µ", "", "Amplification factor: the most a triode can amplify"),
    "Gm": Spec("gm", "S", "Transconductance: change of the anode current per volt at the grid"),
    "Va": Spec("Va", "V", "Largest anode voltage"),
    "CTR": Spec("CTR", "%", "Current of the transistor in percent of the LED current, typical"),
    "VDRM": Spec("VDRM", "V", "Largest voltage while it is off"),
    "ITrms": Spec("IT", "A", "Largest current, effective value"),
    "IGT": Spec("IGT", "A", "Gate current that switches it on, typical"),
    "VWM": Spec("VWM", "V", "Voltage that it leaves alone"),
    "VBR": Spec("VBR", "V", "Voltage at which it begins to conduct, typical"),
    "VC": Spec("VC", "V", "Largest voltage during a pulse"),
    "IPP": Spec("IPP", "A", "Largest current of a pulse"),
    "R25": Spec("R25", "Ω", "Resistance at 25 °C"),
    "Tsw": Spec("Tsw", "°C", "Temperature at which the resistance has grown to about 10 times"),
    "Ihold": Spec("Ihold", "A", "Largest current that it lets pass for ever, at 25 °C"),
    "Itrip": Spec("Itrip", "A", "Smallest current at which it is sure to trip, at 25 °C"),
    "Vtrip": Spec("Vmax", "V", "Largest voltage that it withstands when it has tripped"),
    "B": Spec("β", "K", "How fast the resistance falls with the temperature"),
    "Seebeck": Spec("Per K", "V", "Voltage for each K of difference, at about 100 °C"),
    "V1mA": Spec("V1mA", "V", "Voltage at 1 mA"),
    "F": Spec("Frequency", "Hz", "Frequency of the crystal or oscillator"),
    "Vbat": Spec("Voltage", "V", "Voltage without a load"),
    "Ri": Spec("Ri", "Ω", "Inner resistance"),
    "Vmot": Spec("Voltage", "V", "Rated voltage of the motor"),
    "Nmot": Spec("Speed", "rpm", "Speed at the rated voltage without a load"),
    "Inl": Spec("I no load", "A", "Current without a load"),
    "Istall": Spec("I stall", "A", "Current when the shaft is held"),
    "Tstall": Spec("Torque", "Nm", "Torque when the shaft is held, much more than it can give for long"),
    "Iph": Spec("Current", "A", "Rated current of one winding"),
    "Rph": Spec("R", "Ω", "Resistance of a winding (brushless motor: between two phases)"),
    "Thold": Spec("Torque", "Nm", "Holding torque with rated current in both windings"),
    "Cap": Spec("Capacity", "Ah", "Charge of a full battery"),
    "Cnom": Spec("C", "F", "Capacitance without a voltage"),
    "Vrat": Spec("Voltage", "V", "Rated voltage"),
    "Rnom": Spec("R", "Ω", "Resistance"),
    "ESR": Spec("ESR", "Ω", "Series resistance at 100 kHz, typical or at most"),
    "Lnom": Spec("L", "H", "Inductance with a small current"),
    "Isat": Spec("Isat", "A", "Current at which 30 % of the inductance is lost, typical"),
    "Rdc": Spec("Rdc", "Ω", "Resistance of the wire, typical"),
    "Fres": Spec("Resonance", "Hz", "Self-resonance: above it is a capacitor"),
    "Qmax": Spec("Q max", "", "Largest quality factor, reactance divided by resistance"),
    "Z100": Spec("Z", "Ω", "Impedance at 100 MHz"),
    "Lpri": Spec("Primary", "H", "Inductance of the whole primary coil"),
    "Turns": Spec("Turns", "", "Turns of the primary coil divided by those of the first secondary"),
    "Nsec": Spec("Turns", "", "Turns of the second winding for each turn of the first"),
    "Leak": Spec("Leakage", "H", "Leakage inductance, seen from the primary"),
    "Rpri": Spec("R", "Ω", "Resistance of the primary coil"),
    "Vsec": Spec("Vs", "V", "Secondary voltage at full load, effective value"),
    "VA": Spec("Power", "VA", "Rated power"),
    "Vcoil": Spec("Coil", "V", "Rated voltage of the coil"),
    "Rcoil": Spec("Rcoil", "Ω", "Resistance of the coil"),
    "Ipk": Spec("Ipeak", "A", "Largest current into the gate, typical"),
    "Bits": Spec("Bits", "", "Resolution: the number of steps is 2 to this power"),
    "Rate": Spec("Rate", "Hz", "Most samples per second"),
    "Ireg": Spec("I", "A", "Current that it lets through"),
    "Vk": Spec("Vk", "V", "Voltage at which 80 % of the current flow"),
    "Ron": Spec("Ron", "Ω", "Resistance when it is closed"),
    "Pmax": Spec("Power", "W", "Power in full sunlight"),
    "Voc": Spec("Voc", "V", "Voltage without a load"),
    "Isc": Spec("Isc", "A", "Current when it is shorted"),
    "Vspark": Spec("V", "V", "Voltage at which it begins to conduct"),
    "Rel": Spec("R", "Ω", "Electrical resistance"),
    "Z0": Spec("Z0", "Ω", "Impedance"),
    "Vel": Spec("Speed", "%", "Speed of the signal in percent of the speed of light"),
    "Att": Spec("Loss", "dB", "Loss of 100 m at 100 MHz. It grows with the root of the frequency"),
    "GdB": Spec("Gain", "dB", "Gain at 100 MHz, typical"),
    "P1dB": Spec("P1dB", "dBm", "Power at the output at which 1 dB of the gain is lost, typical"),
    "ILoss": Spec("Loss", "dB", "How much weaker the signal is at the output, typical"),
    "LO": Spec("LO", "dBm", "Power that the oscillator has to give"),
    "Flo": Spec("From", "Hz", "Lowest frequency"),
    "Fhi": Spec("To", "Hz", "Highest frequency"),
    "Width": Spec("Width", "Hz", "Width of the band that it lets through"),
    "Zratio": Spec("Ratio", "", "Impedance of the secondary divided by that of the primary"),
    "Tdel": Spec("Delay", "s", "From the input to the output, typical"),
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
_RGB = ("VFr", "VFg", "VFb")
_REG = ("Vout", "Vinmax", "Iout", "Vdrop", "Iq")
_IGO, _IAO = ("IN", "GND", "OUT"), ("IN", "ADJ", "OUT")
_IGOFE, _IGSOE = ("IN", "GND", "OUT", "FB", "EN"), ("IN", "GND", "SET", "OUT", "EN")
_OPAMP = ("IN+", "IN-", "V+", "V-", "OUT")
_MOTOR = ("+", "-", "RPM", "SHAFT", "TEMP")
KINDS = {
    "Diode": Kind("D", ("D", "SUBCKT"), _AK, ("VR", "IF", "VF", "trr")),
    "Schottky diode": Kind("SCHOTTKY", ("D", "SUBCKT"), _AK, ("VR", "IF", "VF")),
    "Diode pair in series": Kind("BAV99", ("SUBCKT",), ("K", "A", "M"), ("VR", "IF", "VF")),
    "Diode pair, common cathode": Kind("BAV70", ("SUBCKT",), ("A1", "A2", "K"), ("VR", "IF", "VF")),
    "Diode pair, common anode": Kind("BAW56", ("SUBCKT",), ("K1", "K2", "A"), ("VR", "IF", "VF")),
    "Varactor": Kind("VARACTOR", ("D", "SUBCKT"), _AK, ("Cv", "Ratio", "VR")),
    "PIN diode": Kind("PINDIODE", ("D", "SUBCKT"), _AK, ("VR", "Rs10", "trr")),
    "Zener diode": Kind("ZENER", ("D", "SUBCKT"), _AK, ("VZ", "P")),
    "LED": Kind("LED", ("D", "SUBCKT"), _AK, ("VF", "IF")),
    "Two-colour LED": Kind("LED2", ("SUBCKT",), ("A1", "K1", "A2", "K2"), ("VF1", "VF2")),
    "Two-colour LED, common anode": Kind("LED2_CA", ("SUBCKT",), ("A", "K1", "K2"), ("VF1", "VF2")),
    "RGB LED": Kind("RGBLED", ("SUBCKT",), ("AR", "KR", "AG", "KG", "AB", "KB"), _RGB),
    "RGB LED, common anode": Kind("RGBLED_CA", ("SUBCKT",), ("A", "KR", "KG", "KB"), _RGB),
    "RGB LED, common cathode": Kind("RGBLED_CC", ("SUBCKT",), ("AR", "AG", "AB", "K"), _RGB),
    "NPN transistor": Kind("NPN", ("NPN", "SUBCKT"), _CBE, _BJT),
    "PNP transistor": Kind("PNP", ("PNP", "SUBCKT"), _CBE, _BJT),
    "NPN with resistors": Kind("DIGNPN", ("SUBCKT",), _CBE, ("VCEO", "IC", "R1", "R2")),
    "PNP with resistors": Kind("DIGPNP", ("SUBCKT",), _CBE, ("VCEO", "IC", "R1", "R2")),
    "NPN Darlington": Kind("NPND", ("NPN", "SUBCKT"), _CBE, ("VCEO", "IC", "hFE")),
    "PNP Darlington": Kind("PNPD", ("PNP", "SUBCKT"), _CBE, ("VCEO", "IC", "hFE")),
    "N-MOSFET": Kind("GNMOS", ("NMOS", "VDMOS", "SUBCKT"), _DGS, _FET),
    "P-MOSFET": Kind("GPMOS", ("PMOS", "VDMOS", "SUBCKT"), _DGS, _FET),
    "IGBT": Kind("IGBT", ("SUBCKT",), ("C", "G", "E"), ("VCES", "IC", "VCEsat", "VGEth", "Qg")),
    "N-JFET": Kind("NJF", ("NJF", "SUBCKT"), _DGS, ("VGSoff", "IDSS")),
    "Dual-gate MOSFET": Kind("DGMOS", ("SUBCKT",), ("D", "G2", "G1", "S"), ("VDS", "ID", "Gm")),
    "P-JFET": Kind("PJF", ("PJF", "SUBCKT"), _DGS, ("VGSoff", "IDSS")),
    "Triode": Kind("TRIODE", ("SUBCKT",), ("A", "G", "K"), ("Mu", "Gm", "Va", "P")),
    "Pentode": Kind("PENTODE", ("SUBCKT",), ("A", "G2", "G1", "K"), ("Gm", "Va", "P")),
    "Rectifier tube": Kind("RECTUBE", ("SUBCKT",), ("A1", "A2", "K"), ("VR", "IF", "VF")),
    "Voltage regulator tube": Kind("GLOWTUBE", ("SUBCKT",), ("A", "K"), ("Vout", "Imin", "Imax")),
    "Op-amp": Kind("OPAMP_RR", ("SUBCKT",), _OPAMP, ("Vmin", "Vmax", "GBW", "SR")),
    "Comparator": Kind("LM393", ("SUBCKT",), _OPAMP, ("Vmin", "Vmax")),
    "Voltage regulator": Kind("VREG", ("SUBCKT",), _IGO, _REG),
    "Adjustable regulator": Kind("VREG_ADJ", ("SUBCKT",), _IAO, _REG[:-1]),
    "Negative regulator": Kind("VREGN", ("SUBCKT",), _IGO, _REG),
    "Adjustable negative regulator": Kind("LM337", ("SUBCKT",), _IAO, _REG[:-1]),
    "Regulator with feedback input": Kind("TPS7A4901", ("SUBCKT",), _IGOFE, _REG[:-1]),
    "Regulator with feedback input, negative": Kind("TPS7A3001", ("SUBCKT",), _IGOFE, _REG[:-1]),
    "Regulator set by one resistor": Kind("LT3082", ("SUBCKT",), ("IN", "SET", "OUT"), _REG[1:-1]),
    "Regulator set by one resistor, with control supply": Kind(
        "LT3080", ("SUBCKT",), ("IN", "VCTRL", "SET", "OUT"), _REG[1:-1]),
    "Regulator set by one resistor, with ground pin": Kind(
        "LT3045", ("SUBCKT",), _IGSOE, _REG[1:-1]),
    "Regulator set by one resistor, negative": Kind("LT3090", ("SUBCKT",), _IGSOE, _REG[1:-1]),
    "Step-down converter": Kind("BUCK", ("SUBCKT",), ("VIN", "OUT", "GND", "FB", "ON/OFF"),
                                ("Vout", "Vinmax", "Iout", "Fsw")),
    "Step-up converter": Kind("BOOST", ("SUBCKT",), ("VIN", "SW", "GND", "FB", "EN"),
                              ("Vout", "Vinmax", "Isw")),
    "Insulated DC/DC module": Kind("DCDCMODULE", ("SUBCKT",), ("+VIN", "-VIN", "+VO", "-VO"),
                                   ("Vout", "Vin", "Iout", "Eff")),
    "Mains module": Kind("MAINSMODULE", ("SUBCKT",), ("L", "N", "+VO", "-VO"), ("Vout", "Iout", "Eff")),
    "PWM controller": Kind(
        "UC3843", ("SUBCKT",), ("COMP", "VFB", "CS", "RT/CT", "GND", "OUT", "VCC", "VREF"),
        ("Vstart", "Vstop", "Dmax")),
    "Motor driver": Kind("HBRIDGE", ("SUBCKT",), ("IN", "EN", "VCC", "VS", "GND", "OUT"),
                         ("Vmax", "Iout")),
    "Shunt reference": Kind("SHUNTREF", ("SUBCKT",), _AK, ("Vout", "Imin", "Imax", "TC")),
    "Adjustable shunt reference": Kind("TL431", ("SUBCKT",), ("K", "A", "REF"),
                                       ("Vout", "Imin", "Imax")),
    "Series reference": Kind("VREFS", ("SUBCKT",), _IGO, ("Vout", "Vinmax", "TC", "Iq")),
    "Current-sense amplifier": Kind("SENSEAMP", ("SUBCKT",), ("IN+", "IN-", "V+", "GND", "OUT"),
                                    ("Gain", "BW")),
    "Current-sense amplifier with reference": Kind(
        "INA240A1", ("SUBCKT",), ("IN+", "IN-", "V+", "GND", "REF1", "REF2", "OUT"), ("Gain", "BW")),
    "Current-sense amplifier with one reference": Kind(
        "INA213", ("SUBCKT",), ("IN+", "IN-", "V+", "GND", "REF", "OUT"), ("Gain", "BW")),
    "ADC with serial output": Kind(
        "ADS7816", ("SUBCKT",), ("IN+", "IN-", "REF", "CLK", "DOUT", "CS", "VCC", "GND"),
        ("Bits", "Rate")),
    "ADC, supply as reference": Kind(
        "ADC121S101", ("SUBCKT",), ("IN", "CLK", "DOUT", "CS", "VCC", "GND"), ("Bits", "Rate")),
    "ADC with 8 inputs": Kind(
        "MCP3208", ("SUBCKT",),
        (*(f"IN{k}" for k in range(8)), "REF", "CLK", "DIN", "DOUT", "CS", "VCC", "GND"),
        ("Bits", "Rate")),
    "ADC with 4 inputs": Kind(
        "MCP3204", ("SUBCKT",),
        (*(f"IN{k}" for k in range(4)), "REF", "CLK", "DIN", "DOUT", "CS", "VCC", "GND"),
        ("Bits", "Rate")),
    **{f"ADC with {count} inputs, supply as reference": Kind(
        generic, ("SUBCKT",),
        (*(f"IN{k}" for k in range(count)), "CLK", "DIN", "DOUT", "CS", "VCC", "GND"),
        ("Bits", "Rate")) for count, generic in (
            (2, "ADC122S021"), (4, "ADC124S021"), (8, "ADC128S022"))},
    **{f"DAC with {count} outputs": Kind(
        f"DAC12{count}S085", ("SUBCKT",),
        ("CS", "CLK", "DIN", "VCC", "GND", *(("REF1", "REF2") if count == 8 else ("REF",)),
         *(f"OUT{letter}" for letter in "ABCDEFGH"[:count])), ("Bits",)) for count in (2, 4, 8)},
    "DAC, supply as reference": Kind(
        "DAC7512", ("SUBCKT",), ("CS", "CLK", "DIN", "VCC", "GND", "OUT"), ("Bits",)),
    "DAC with reference input": Kind(
        "MCP4921", ("SUBCKT",), ("CS", "CLK", "DIN", "VCC", "GND", "REF", "OUT"), ("Bits",)),
    "Multiplying DAC": Kind(
        "DAC7811", ("SUBCKT",), ("CS", "CLK", "DIN", "VCC", "GND", "REF", "RFB", "OUT1"), ("Bits",)),
    "Reset chip": Kind("TLV803S", ("SUBCKT",), ("GND", "RESET", "VDD"), ("Vout",)),
    "Reset chip with watchdog": Kind(
        "TPS3823_33", ("SUBCKT",), ("RESET", "GND", "MR", "WDI", "VDD"), ("Vout",)),
    "Reset chip with delay capacitor": Kind(
        "TL7705A", ("SUBCKT",), ("REF", "RESIN", "CT", "GND", "NRESET", "RESET", "SENSE", "VCC"),
        ("Vout",)),
    "Instrumentation amplifier": Kind(
        "INA128", ("SUBCKT",), ("IN+", "IN-", "RG1", "RG2", "V+", "V-", "OUT", "REF"),
        ("Vmin", "Vmax", "BW")),
    "Gate driver": Kind("GATEDRV", ("SUBCKT",), ("IN", "V+", "GND", "OUT"),
                        ("Ipk", "Tdel", "Vmin", "Vmax")),
    "Half-bridge driver": Kind("HALFDRV", ("SUBCKT",),
                               ("HIN", "LIN", "V+", "GND", "VB", "HO", "VS", "LO"),
                               ("Ipk", "Tdel", "Vmin", "Vmax")),
    "Bridge rectifier": Kind("BRIDGE", ("SUBCKT",), ("AC1", "AC2", "+", "-"), ("VR", "IF", "VF")),
    "TVS diode": Kind("SMBJ12A", ("D", "SUBCKT"), _AK, ("VWM", "VBR", "VC", "IPP")),
    "Bidirectional TVS diode": Kind("SMBJ12CA", ("SUBCKT",), ("A", "B"), ("VWM", "VBR", "VC", "IPP")),
    "Optocoupler": Kind("OPTO", ("SUBCKT",), ("A", "K", "C", "E"), ("CTR", "VCEO")),
    "Optocoupler with base pin": Kind("CNY17-2", ("SUBCKT",), ("A", "K", "C", "E", "B"),
                                      ("CTR", "VCEO")),
    "Optocoupler with Darlington": Kind("OPTODARL", ("SUBCKT",), ("A", "K", "C", "E"), ("CTR",)),
    "Optocoupler for AC": Kind("OPTOAC", ("SUBCKT",), ("A", "K", "C", "E"), ("CTR",)),
    "Optocoupler, two channels": Kind("OPTO2", ("SUBCKT",), ("A1", "K1", "A2", "K2", "C1", "E1",
                                                            "C2", "E2"), ("CTR",)),
    "Thyristor": Kind("SCR", ("SUBCKT",), ("A", "G", "K"), ("VDRM", "ITrms", "IGT")),
    "Triac": Kind("TRIAC", ("SUBCKT",), ("MT2", "G", "MT1"), ("VDRM", "ITrms", "IGT")),
    "NTC thermistor": Kind("NTC", ("SUBCKT",), ("A", "B"), ("R25", "B")),
    "PTC thermistor": Kind("PTC", ("SUBCKT",), ("A", "B"), ("R25", "Tsw")),
    "Resettable fuse": Kind("PTCFUSE", ("SUBCKT",), ("A", "B"), ("Ihold", "Itrip", "R25", "Vtrip")),
    "Thermocouple": Kind("TC_K", ("SUBCKT",), ("+", "-"), ("Seebeck",)),
    "Varistor": Kind("VARISTOR", ("SUBCKT",), ("A", "B"), ("V1mA", "VC")),
    "Crystal": Kind("CRYSTAL", ("SUBCKT",), ("A", "B"), ("F",)),
    "Ceramic resonator": Kind("RESONATOR", ("SUBCKT",), ("A", "GND", "B"), ("F",)),
    "Crystal oscillator": Kind("OSC", ("SUBCKT",), ("EN", "GND", "OUT", "VCC"), ("F", "Vmin", "Vmax")),
    "TCXO": Kind("TCXO", ("SUBCKT",), ("GND", "OUT", "VCC"), ("F", "Vmin", "Vmax")),
    "VCXO": Kind("VCXO", ("SUBCKT",), ("VC", "GND", "OUT", "VCC"), ("F", "Vmin", "Vmax")),
    "Battery": Kind("BAT_ANY", ("SUBCKT",), ("+", "-"), ("Vbat", "Ri", "Cap")),
    "DC motor": Kind("MOTOR", ("SUBCKT",), _MOTOR, ("Vmot", "Nmot", "Inl", "Istall", "Tstall")),
    "Gear motor": Kind("GEARMOTOR", ("SUBCKT",), _MOTOR, ("Vmot", "Nmot", "Inl", "Istall", "Tstall")),
    "Brushless motor": Kind("BLDC", ("SUBCKT",), ("U", "V", "W", "H1", "H2", "H3", "RPM", "SHAFT",
                                                  "TEMP"), ("Vmot", "Nmot", "Rph")),
    "Stepper motor": Kind("STEPPER", ("SUBCKT",), ("A1", "A2", "B1", "B2", "RPM", "POS", "SHAFT",
                                                   "TEMP"), ("Iph", "Rph", "Thold")),
    "Shunt resistor": Kind("SHUNT", ("SUBCKT",), ("A", "B"), ("Rnom", "P")),
    "Electrolytic capacitor": Kind("ELCAP", ("SUBCKT",), ("+", "-"), ("Cnom", "Vrat", "ESR")),
    "Ceramic capacitor": Kind("MLCC", ("SUBCKT",), ("A", "B"), ("Cnom", "Vrat", "ESR")),
    "Film capacitor": Kind("FILMCAP", ("SUBCKT",), ("A", "B"), ("Cnom", "Vrat", "ESR")),
    "Power inductor": Kind("POWERIND", ("SUBCKT",), ("A", "B"), ("Lnom", "Isat", "Rdc")),
    "RF inductor": Kind("RFIND", ("SUBCKT",), ("A", "B"), ("Lnom", "Fres", "Qmax", "Rdc")),
    "Current regulator diode": Kind("CRD", ("SUBCKT",), _AK, ("Ireg", "Vk", "VR")),
    "MOSFET relay": Kind("PHOTOMOS", ("SUBCKT",), ("A", "K", "D1", "D2"), ("Ron", "VDS", "IF")),
    "Solar panel": Kind("SOLARPANEL", ("SUBCKT",), ("+", "-"), ("Pmax", "Voc", "Isc")),
    "Gas discharge tube": Kind("GDT", ("SUBCKT",), ("A", "B"), ("Vspark",)),
    "Peltier module": Kind("PELTIER", ("SUBCKT",), ("+", "-", "QC"), ("Rel", "Imax")),
    "Cable": Kind("tline_hf", ("SUBCKT",), ("A", "A-", "B", "B-"), ("Z0", "Vel", "Att")),
    "RF amplifier": Kind("MMIC", ("SUBCKT",), ("IN", "OUT", "GND"), ("GdB", "BW", "P1dB", "Vout", "Iq")),
    "RF mixer": Kind("DBM", ("SUBCKT",), ("LO", "RF", "IF"), ("ILoss", "LO", "Fhi")),
    "RF transformer": Kind("RFTRAFO", ("SUBCKT",), ("P1", "P2", "S1", "CT", "S2"),
                           ("Zratio", "Flo", "Fhi")),
    "RF filter": Kind("RFFILTER", ("SUBCKT",), ("IN", "OUT", "GND"), ("F", "Width", "ILoss", "Z0")),
    "Ferrite bead": Kind("FERRITE", ("SUBCKT",), ("A", "B"), ("Z100", "Rdc", "Imax")),
    "Mains transformer": Kind("TRAFO", ("SUBCKT",), ("P1", "P2", "S1", "S2"), ("Vsec", "VA")),
    "Common-mode choke": Kind("CMCHOKE", ("SUBCKT",), ("A1", "B1", "A2", "B2"),
                              ("Lnom", "Z100", "Rdc")),
    "Coupled inductor": Kind("COUPLEDIND", ("SUBCKT",), ("A1", "B1", "A2", "B2"),
                             ("Lnom", "Nsec", "Leak", "Rdc")),
    "Relay": Kind("RELAY", ("SUBCKT",), ("A1", "A2", "COM", "NC", "NO"), ("Vcoil", "Rcoil")),
}

# transformers: the coils, with their pins from the beginning over the taps to the end
_COILS = {
    "XFMR_P1A1S1": (
        "Transformer 1 prim., 1 sec., aux",
        "P1 P2 A1 A2 S1 S2"),
    "XFMR_P1S1": (
        "Transformer 1 prim., 1 sec.",
        "P1 P2 S1 S2"),
    "XFMR_P1A1S11": (
        "Transformer 1 prim., 2 sec., aux",
        "P1 P2 A1 A2 S1 S2 S3 S4"),
    "XFMR_P2S2": (
        "Transformer 1 prim. CT, 1 sec. CT",
        "P1 P2 P3 S1 S2 S3"),
    "XFMR_P11S11": (
        "Transformer 2 prim., 2 sec.",
        "P1 P2 P3 P4 S1 S2 S3 S4"),
    "XFMR_P1S11": (
        "Transformer 1 prim., 2 sec.",
        "P1 P2 S1 S2 S3 S4"),
    "XFMR_P2A1S11": (
        "Transformer 1 prim. CT, 2 sec., aux",
        "P1 P2 P3 A1 A2 S1 S2 S3 S4"),
    "XFMR_P11A1S111": (
        "Transformer 2 prim., 3 sec., aux",
        "P1 P2 P3 P4 A1 A2 S1 S2 S3 S4 S5 S6"),
    "XFMR_P2S1": (
        "Transformer 1 prim. CT, 1 sec.",
        "P1 P2 P3 S1 S2"),
    "XFMR_P2A2S11": (
        "Transformer 1 prim. CT, 2 sec., aux CT",
        "P1 P2 P3 A1 A2 A3 S1 S2 S3 S4"),
    "XFMR_P11S1": (
        "Transformer 2 prim., 1 sec.",
        "P1 P2 P3 P4 S1 S2"),
    "XFMR_P2A1S1": (
        "Transformer 1 prim. CT, 1 sec., aux",
        "P1 P2 P3 A1 A2 S1 S2"),
    "XFMR_P2S4": (
        "Transformer 1 prim. CT, 1 sec. with 3 taps",
        "P1 P2 P3 S1 S2 S3 S4 S5"),
    "XFMR_P11A1S11": (
        "Transformer 2 prim., 2 sec., aux",
        "P1 P2 P3 P4 A1 A2 S1 S2 S3 S4"),
    "XFMR_P1A1S111": (
        "Transformer 1 prim., 3 sec., aux",
        "P1 P2 A1 A2 S1 S2 S3 S4 S5 S6"),
    "XFMR_P1S2": (
        "Transformer 1 prim., 1 sec. CT",
        "P1 P2 S1 S2 S3"),
    "XFMR_P2A2S1": (
        "Transformer 1 prim. CT, 1 sec., aux CT",
        "P1 P2 P3 A1 A2 A3 S1 S2"),
    "XFMR_P2A2S111": (
        "Transformer 1 prim. CT, 3 sec., aux CT",
        "P1 P2 P3 A1 A2 A3 S1 S2 S3 S4 S5 S6"),
    "XFMR_P1A1S3": (
        "Transformer 1 prim., 1 sec. with 2 taps, aux",
        "P1 P2 A1 A2 S1 S2 S3 S4"),
    "XFMR_P2S11": (
        "Transformer 1 prim. CT, 2 sec.",
        "P1 P2 P3 S1 S2 S3 S4"),
    "XFMR_P11A1S1": (
        "Transformer 2 prim., 1 sec., aux",
        "P1 P2 P3 P4 A1 A2 S1 S2"),
    "XFMR_P11A1S1111": (
        "Transformer 2 prim., 4 sec., aux",
        "P1 P2 P3 P4 A1 A2 S1 S2 S3 S4 S5 S6 S7 S8"),
    "XFMR_P11S1111": (
        "Transformer 2 prim., 4 sec.",
        "P1 P2 P3 P4 S1 S2 S3 S4 S5 S6 S7 S8"),
    "XFMR_P1A1S21": (
        "Transformer 1 prim., 1 sec. CT, 1 sec., aux",
        "P1 P2 A1 A2 S1 S2 S3 S4 S5"),
    "XFMR_P2A1S2": (
        "Transformer 1 prim. CT, 1 sec. CT, aux",
        "P1 P2 P3 A1 A2 S1 S2 S3"),
}
KINDS.update({name: Kind(part, ("SUBCKT",), tuple(pins.split()), ("Lpri", "Turns", "Leak", "Rpri"))
              for part, (name, pins) in _COILS.items()})
