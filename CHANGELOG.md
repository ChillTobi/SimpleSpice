# Changes

`tools/release.py` takes the text of a version from here for its page on GitHub.

## 0.1.0

The first version of SimpleSpice, a circuit simulator for Windows and Linux.

- **Drawing:** place and wire parts with the mouse and short keys. Drawings are LTspice's `.asc` files.
- **Library:** 28180 parts, among them real resistors, capacitors, inductors and transformers, transistors, diodes, electron
  tubes, thyristors, triacs, varactors, NTCs, PTCs, op-amps, voltage regulators, ADCs and DACs, 74HC, 74HCT, 74AHC, 74AHCT, 74AC,
  74ACT, 74LV, 74LVC, 74LS and CD4000 logic, power supply
  and motor control chips, sensors, motors, crystals and oscillators, parts and blocks for radio
  frequencies, and blocks for signals and control loops. A search finds them by name and by their most
  important values.
- **Simulation:** analog and logic parts together, over time and over frequency (AC analysis).
  If ngspice gets stuck, a second attempt with other settings follows by itself, and a note says so.
- **Parameter sweeps:** several values of a part, or several temperatures, with all curves in one plot,
  or drawn over the temperature.
- **Worst case and Monte Carlo:** what the tolerances of the parts do to a signal, and which part matters
  most.
- **Plot:** separate views, own axes, FFT, cursors, and math with signals.
- **Export:** signals as tables for English and German programs, as sound, as LTspice's `.raw`, or as
  points that a source in another circuit follows.
- **Smith chart:** impedances of an AC analysis, with VSWR and return loss.
- **Power and heat:** the loss and the temperature of every part, with packages and heat sinks.
- **Parts of your own:** draw a symbol, connect it with a netlist, also with logic parts inside.
- **46 examples** under File → Examples.

Good to know:

- The models are written from typical datasheet values. Some values are estimates, so check a part
  against its datasheet before you rely on exact numbers.
- The parts of Linear Technology and Analog Devices were written from memory, not from the datasheets.
  So were the common chips of Microchip, Maxim and ST, and many of the diodes.
  The Zener diodes of the BZV85C series are from memory, too.
- Diodes with the same chip but another voltage or package share one model. For many of them only the
  largest forward voltage is in the datasheet, so the typical one is an estimate.
- The same goes for bipolar transistors of one family. Their typical gain curves are mostly estimates
  within the limits of the datasheets, and some PNP types are mirrored from their NPN counterpart.
- The delays of the 74LS parts are mostly from memory, because their datasheets are scanned pictures.
  So are those of the parts added last, such as CD4026, CD4029, CD40192, 74HC181 and 74LS47.
  Those of the 74LVC parts, and of some 74AC and 74ACT parts, are estimated from the largest values.
- The operating points and limits of most electron tubes are from memory, for example those of the
  6SL7GT, 211, KT66 and 6AU6, and all voltage regulator tubes. Their capacitances are rough values.
- The losses of the cables added last, such as RG-400, LMR-300, Aircell 7 and the CAN pair, are typical
  values from memory. The test pulses for ESD, surges and cars have the shape of the standards, but they
  are no replacement for a test in a laboratory.
- The values of the radio transistors, amplifiers, mixers, filters, detectors and cables in `radio.lib` are
  typical ones from memory, not from the datasheets. The ring mixers work at any frequency, and the
  filters have a plain shape with three resonators, without the spurious responses of real ones.
- The batteries, chargers, solar panels, LED drivers, audio amplifiers, isolators, bus transceivers and
  sensors in `devices.lib` have typical values from memory, not from the datasheets. Class D amplifiers show
  the average of their outputs, and the chargers leave out the limit of time and temperature.
- Most chips in `ics.lib` (gate drivers, protected switches, regulators, op-amps, comparators and function
  chips) have typical values from memory. The protected switches limit their current, but do not switch off
  when they are hot.
- The parts in `modules.lib` (GaN transistors, controllers and converters for the mains, DC/DC modules,
  IGBT modules, references and Hall sensors) have typical values from memory. The modules are shown as their
  average, without ripple, and the power modules for motors leave out their current limit.
- The bandwidth, slew rate and supply current of the op-amps of Texas Instruments are typical values of
  their datasheets. How close the output gets to the supply, and the open loop gain, are partly estimates.
- The delays of the 74LV parts, and of the rarer 74HC and 74HCT functions, are partly estimates.
- Most of the TVS diodes, varistors, bridge rectifiers, thyristors, triacs, optocouplers, JFETs, relays
  and stepper drivers were written from memory, not from their datasheets.
- The step-down and step-up converters of Texas Instruments switch at their real frequency, but their
  control loop, soft start and boot capacitor are simplified, so check stability with the maker's tools.
  Some current limits are estimated.
- Inductors of Würth Elektronik: their current is the one in the part list of LTspice, probably the rated
  one. The model loses 30 % of its inductance there, the real part may lose less.
- Transformers and common-mode chokes of Würth Elektronik: the values are those of the models that come
  with LTspice. They leave out saturation and the largest current. The impedance of a choke over the
  frequency is a simplified curve, so mains chokes can be far off above some MHz.
- 188 coupled inductors, 390 LEDs and 34 optocouplers of Würth Elektronik have the values of the models
  that come with LTspice, too. The inductors do not saturate, and the largest currents and voltages are
  missing, because the models leave them out. The heat values are estimated.
- 826 inductors for radio frequencies and 464 more ceramic capacitors of Würth Elektronik have the values
  of the models that come with LTspice, too. The largest quality factor of the inductors is met within
  30 %, for most of them much closer. They do not saturate, and their largest current is missing.
- 253 bipolar transistors, most of them of Rohm, and 105 diodes and LEDs of several makers have the
  values of the part lists of LTspice, too. The packages of the small ones are simplified, their heat
  values are estimated, and the largest voltages and currents of the LS350 and LS3550 series are from
  memory.
- 1098 MOSFETs of Infineon, IR, Vishay, AOS, Fairchild, NXP, Rohm and others and 790 diodes of Rohm have
  the values of the part lists of LTspice. These lists have no drain current, so a search for a range of
  it leaves these MOSFETs out. Packages and heat values are derived from the part numbers and estimated.
- Inductors of Coilcraft, Bourns, Sumida, Coiltronics, KEMET, Toko, TDK and Pulse, and electrolytic,
  polymer and tantalum capacitors of KEMET, Nichicon, Panasonic, Chemi-Con, AVX, Rubycon and Sanyo have
  the values of the part lists of LTspice. The current of an inductor is the saturation or the rated one,
  and the model loses 30 % of its inductance there. Most resonances are estimated from the size and can be
  off by a factor of two, and so are the series inductances of the capacitors. Some of the parts are
  no longer made.
- Real capacitors and inductors with a maker's name (Vishay, Murata, Taiyo Yuden) have the values of the
  datasheets. How much capacitance a ceramic one loses with the voltage is estimated from its size, and
  so is the resonance of an inductor when its datasheet doesn't give it. The others, and the mains
  transformers, are typical ones of their size. The cables were written from memory.
- The RF transistors leave out their packages, so they have up to 3 dB too much gain above 1 GHz.
- Results have not been compared with LTspice yet.
- Switching power supplies and brushless motors take several seconds for a few milliseconds.
- An ADC or DAC with an SPI bus takes up to half a second for every number.
- MOSFETs of one family share a model, too. Many of the classic types and high-voltage types were
  written from memory, not from their datasheets. So were the IGBTs from Infineon and International
  Rectifier, and the silicon carbide MOSFETs from Wolfspeed, Infineon and Rohm.
- Of the motors, many Mabuchi and Pololu types and some steppers have the values of their makers. The
  others are estimates, and say so in their description.
- The MCP3008, MCP3201, MCP3208 and MCP4921 are written from memory, not from their datasheets.
