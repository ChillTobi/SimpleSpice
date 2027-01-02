# SimpleSpice
Yet another SPICE simulation tool.

SimpleSpice is a circuit simulator with analog (ngspice), digital and mixed-signal
simulation, a built-in part library and LTspice file compatibility. It targets
Windows and Linux. See [docs/DESIGN.md](docs/DESIGN.md) for the design.

Licensed under the GNU General Public License v3.0 (see `LICENSE`).

## Status
Early development. Working now:
- a drawing area for circuits, with a library of 28180 parts, and an editor for parts of your own
- transient simulation of analog and logic parts together
- AC analysis: frequency response and impedance, with magnitude and phase
- a screen for the signals and their spectrum (FFT), with linear or logarithmic axes
- the power loss and the temperature of every part, with heat sinks, and simulations at several
  temperatures
- parameter sweeps: several values of a part, all curves in one plot
- worst case and Monte Carlo analysis with the tolerances of the parts
- math with signals

Circuits are saved as LTspice drawings (`.asc`). They can also be written as netlists.
[docs/MIXED_SIGNAL.md](docs/MIXED_SIGNAL.md) describes the logic parts and the limits.

## Drawing
Choose a part in the toolbar or the **Parts** list and click to place it. Then run with **F5**.

| Mouse / key | |
|---|---|
| Click, right-click | select, deselect (or end a tool) |
| Right-click on a part | its values: ESR and leakage of a capacitor, frequency of a PWM source, supply of a 74HC part... |
| Drag | move the selection; from an empty place: select a region |
| R | rotate 90° clockwise |
| X, Y | flip around the x axis, y axis |
| Del | delete |
| Mouse wheel, middle drag | zoom, move the view |
| W, G, N | wire, ground, net name |
| C, L, D | place a capacitor, inductor or diode: the type last chosen in the toolbar |
| Ctrl+C | copy: every click places a copy of what is selected. If nothing is selected, first click a part. Esc or right-click ends it |
| Ctrl+X | cut: takes the selection off its wires, which stay, and a click puts it down. If nothing is selected, first click a part. Esc or right-click puts it back |
| Ctrl+V | paste what was copied or cut, also into another circuit |
| T, S | comment; netlist command (SPICE directive), such as `.param` |
| K | couple the selected inductors, as in a transformer |
| Ctrl+E | part editor: draw a part of your own |
| P | probe: click a wire for its voltage, a part for its current |
| Ctrl+Z, Ctrl+Y | undo, redo |

Wires are straight, with right angles: click where the wire starts and at every corner. It ends at
a pin or a wire. A right-click or Esc ends it earlier and keeps the pieces you have clicked. If you
draw a wire straight through a part, the piece between its two pins is left out, as it would short
the part. To short a part on purpose, draw the wire from just one pin to the other.

An orange square marks a pin that is not connected yet. **Properties** shows the values of
the selected part. Changing its type there also changes the symbol, for example from NPN to
PNP or MOSFET.

New parts are always the generic one of their type. **Choose Component** in **Properties** opens
the list of real ones, with a search for the name and ranges for the most important values, such
as RDS(on) up to `20m`. Click a column to sort by it.

## Signals over time and over frequency
**F6** chooses the simulation: signals over time (`.tran`) or the frequency response (`.ac`).
For an AC analysis, give the source at the input an **AC amplitude** in its properties. With
1 V the signals are the gain. With a current source of 1 A a voltage is the impedance in Ω;
**Show: Real part / Imaginary part** displays it with its sign, which can be negative.

The lists above the screen set the horizontal and the vertical axis to linear or log. An axis
in log has no place for zero and negative values, so they are left out.

Drag the name of a signal to move it: into the middle of a view, or to its edge for a new view.
Signals can also be dragged in from the list. **Split** makes a view for every signal, **Join**
goes back. Voltages and currents in one view have an axis on each side. The panel **Axes** sets
the start, the end and the distance of the ticks of every axis; double-click on the numbers of an
axis to get there. Write values with a prefix: 10k, 2.5M, 500m, 20u, 5n, 3p, 1G. In the plot m is
milli and M is mega; in a circuit, as in LTspice, mega is written Meg.

Click a signal in the plot, its name or its line, to select it (with Ctrl: several). **Del** removes
the selected signals from the plot. If none is selected, the mouse turns into a red X that removes
what you click: a signal, or in an empty place the view, and the plot itself when it has only one
view. Esc or a right-click ends it. Nothing is lost: tick the signal in the list again, or run again.

Drag the title "Plot" to put the plot below or beside the drawing, or into its own window. The
buttons in the titles minimize and maximize the drawing and the plot; so does a double-click on a
title.

Views, axes, the signals on the screen and the FFT settings are kept with each circuit, in a small
file next to it (`amp.asc.plot.json`). The `.asc` file stays as LTspice knows it. The settings are
written when you save, and also when you close the circuit. Copy both files to pass them on.

**Ctrl+Shift+F** shows the FFT of the selected signal. A sine of 1 V is a peak of 1 V (0 dB).
LTspice shows the RMS value instead, 3 dB less.

## Export and signals from files
**File → Export Signals...** (Ctrl+Shift+E) writes what the tab on the screen shows, or all signals. It
can be the whole run, the visible part, or what is between the cursors T1 and T2.

| Format | For |
|---|---|
| Table, 1.5 and comma (CSV) | Python, MATLAB, LibreOffice, an English Excel |
| Table, 1,5 and semicolon (CSV) | an Excel in German, which opens it with a double-click |
| Points for a source (TXT) | a source in another circuit, from time zero on |
| Sound (WAV) | one signal, or two as left and right |
| LTspice (RAW) | LTspice's plot. Without power and math, which its files do not have |

Tables have a row for every time of the simulation, or one for each time step that you enter. Where a
logic signal changes, a row just before it keeps the edge steep. An AC
analysis goes into the tables and RAW, an FFT, a temperature sweep and a Smith chart into the tables.

A voltage or current source follows a file with the shape **From a file**: a text or CSV file with the
time and a value in each line, or a WAV file, whose loudest sound is 1 V. In a netlist this is
LTspice's `PWL file="points.txt"` and `wavefile="sound.wav" chan=0`. For a CSV file with several signals,
`col=2` or `col="V(out)"` chooses one; only SimpleSpice knows `col`. The names of files are relative to
the folder of the drawing. A second of sound has 44100 points and takes several seconds to simulate.

## Smith chart
After an AC analysis, the tab **Smith Chart** shows an impedance: a voltage divided by a current. At
first it is the one that the source with the AC value sees. A resistor of the size of Z0 in series
with the source is taken as the inside of the generator and left out. Choose any other voltage and
current above the chart; a voltage source counts the current into its + pin, so it needs the minus:
`-I(V1)`.

- **Z0** is the impedance in the middle of the chart, usually 50 Ω.
- The lines can be those of the impedance, the admittance, or both. A circle shows a VSWR limit.
- The mouse on the curve shows frequency, impedance, the parts it equals, reflection, VSWR and return
  loss. The dot is the lowest frequency.
- **Ctrl+T** marks f1 and f2, the same as in the tab Signals. Drag them along the curve.
- After a parameter sweep there is a curve for every value. A click on one shows its f1 and f2.
- Mouse wheel and drag zoom and move, a double-click shows everything again.
- **S11 over Frequency** makes the math signal `S11`, a curve in dB.

Example: `smith_matching`.

## Math
**Math...** above the plot, or **Ctrl+M**, makes a new signal from a formula:

| Formula | |
|---|---|
| `V(in)-V(out)` or `V(in,out)` | the voltage between two nets |
| `V(out)*I(R1)` | power in W |
| `rms(I(R1))`, `avg(P(M1))` | RMS value and mean over the whole time |
| `mean(V(out), 1m)` | moving mean over the last 1 ms |
| `int(P(M1))` | integral: the energy in J |
| `d(V(out))` | slope in V/s |
| `max(V(a), V(b))`, `V(a)>2.5` | the larger one; 1 where it is true, else 0 |
| `db(V(out)/V(in))`, `ph(V(out))` | gain in dB and phase, in an AC analysis |

The unit follows from the formula. A math signal can be used in other formulas and in the FFT, is
calculated again after every run, and is kept with the plot. Double-click it in the list to change
it; a right-click there also deletes it.

## Parameter sweep
**Simulation → Parameter Sweep** (F7) simulates the circuit once for each of several values of a
part and shows all curves together, from blue for the first value to red for the last one. Choose the
part, the value and either a range or a list. The button **Sweep a Value** in the properties of a part
does the same. Every value with a number can be swept: resistance, capacitance, the parasitic values,
the numbers of a source, and those of a part such as a motor. **Remove Sweep** gives the part its old
value back.

The drawing keeps it the way LTspice does: `{R1_value}` as the value, `.param R1_value=100` and
`.step param R1_value list 20 50 100`. These commands can also be written by hand (**S**):

| Command | Values |
|---|---|
| `.step param R 1k 10k 3k` | from, to, step |
| `.step param R list 1k 2.2k 4.7k` | a list |
| `.step dec param R 1k 100k 2` | two per decade, `oct`: per octave |
| `.step V1 5 15 5` | the constant voltage or current of a source |

Several `.step` lines, or a sweep with several temperatures, give every combination, up to 50
simulations. If one of them fails, the others are still shown. Example: `parameter_sweep`.

## Worst case and Monte Carlo
**Simulation → Worst Case and Monte Carlo** (F8) shows what the tolerances of the parts do to a signal.

1. **Tolerances:** enter the usual ones of all resistors, capacitors, inductors and sources in the
   dialog. A single part gets its own in its properties, and **Tolerances** there has all other values of
   the part and its model, such as the gain of a transistor. Write `1%`, `-20%/+80%`, or the limits
   themselves, such as `110..800`. `0` means exact. About one part in eight, such as the LM317 or an
   optocoupler, has a model without values that can be changed.
2. **What counts:** a signal, and its highest, lowest, mean or last value, its frequency or duty cycle,
   or in an AC analysis its cut-off frequency.
3. **Worst case:** with up to 5 values, it simulates every combination of the limits. With more, it
   changes one value after the other, and then all of them together in the bad direction. This assumes
   that a value moves the result only one way. SimpleSpice warns if it sees that this is wrong.
4. **Monte Carlo:** random values within the tolerances, up to 1000 simulations. It shows what is likely,
   and how many circuits are within your limits. The same circuit always gives the same random values.
5. **Temperatures:** optional, for example `-50 25 150`.

The plot shows the usual, the lowest and the highest curve. The tab **Worst Case** next to it shows
the limits, how much every part contributes, and with which values the limits come up.

The drawing keeps the settings as comments, which LTspice ignores. They work in a netlist, too:

```
*@tolerance resistors 1%
*@tolerance C1 -20%/+80%
*@tolerance Q1 Bf=200..450
*@worstcase V(out) max temp=-50,25,150
*@montecarlo V(out) max runs=200 low=3.2 high=3.4
```

LTspice's own functions `mc(value, tolerance)`, `flat(x)` and `gauss(x)` work as well, for example with
`.step param run 1 100 1`. Example: `worst_case`.

## Power loss and temperature
After a run over time, every part shows its mean power loss in the drawing, and the temperature of
its chip. **View** and two buttons in the toolbar show and hide each of them. With the cursors on, it is the mean
between T1 and T2. The list of signals has the power over time, as `P(R1)`. With the probe (**P**),
Shift + click on a part shows it. Positive is loss, and a source that supplies power is negative.
There is no power for logic parts, controlled sources, ideal inductors and capacitors, and in an AC
analysis.

**F6** also sets the temperature: `85`, several such as `-50 25 150`, or `-50 to 150 step 25`. Every
signal is then there once for each temperature, and the plot opens the tab **Temperature** with the
temperature on the horizontal axis. It has one curve for each ticked signal, with a dot for every
simulated temperature: its value at the end, or its mean, RMS, minimum, maximum or peak to peak
value, of the whole time or a part of it. The tab **Signals** still has the curves over time. In an
AC analysis, the curves stay over the frequency. In the drawing these are LTspice's `.temp` and
`.step temp`.

One part can have a **Temperature** of its own in its properties, such as a thermistor or a
thermocouple: `85`, or `-50 to 150 step 25` while the rest of the circuit stays as it is. Thermistors
have their resistance at 25 °C and their β as values. In the drawing this is `*@temperature R1 85`.

The temperature of a chip is the one of the air plus its loss times the thermal resistance. This
follows from the **Package** in the properties of a part. Its **Heat sink** has a material, the
dimensions of its plate and fins, and a layer to the part, such as thermal paste, glue or a pad, with
thickness and conductivity. Surface, volume, mass, heat capacity and thermal resistance are
calculated; you can also enter the surface, or just K/W. This is an estimate for still air, good to
about 30 %, for one part on each heat sink.
A message warns when a part gets hotter than it may. With **Transistors and diodes warm up by their
own loss** in F6 they are also simulated as warm as they get in the long run. The other parts are
always simulated at the temperature of the air. For LTspice, the lines `*@heating`, `*@package` and
`*@heatsink M1 5` are only comments.

## Parts of your own
**Ctrl+E** opens the part editor.

1. Enter the **netlist**: its inside, such as `R1 in out {R}`, or a whole `.subckt`, or load a file.
2. Draw the shape with lines, rectangles, circles, arcs and text, and place the pins. **Box from
   Netlist** draws a rectangle with a pin for every net, as a start.
3. Choose the net behind each pin in the table. Nets without a pin stay inside of the part.
4. Fill in name, type, library, author and date. Under **Parameters**, `R=1k C=100n` can be changed for
   every component later and are `{R}` and `{C}` in the netlist.
5. **Save to Library** lets ngspice read the part and puts it in the list of parts.

Parts are kept on this computer, outside of the program. **Edit Part** in the properties, or a
right-click in the list of parts, opens one again. **Export** writes it as `.asy` and `.lib`: beside a
drawing, SimpleSpice and LTspice find them there. **Import** reads such files.

**Logic** works inside of a part, too. **Insert Logic** writes a gate, a flip-flop, or a chip such as the
74HC00 into the netlist. Its levels can be parameters of the part:

```
A1 in1 in2 0 0 0 0 out 0 AND Vhigh={vcc} Td=10n
X1 a b y 74HC00 VCC={vcc}
```

The pins of an `A` line are five inputs, the inverted output, the output and ground. What is not used
is at `0`.

**View → Show Net Names** writes the automatic names (`N001`) in grey at the wires. The ones you have
set yourself are always there.

## Part library
The models in [`library/models.lib`](src/simplespice/library/models.lib) were written for
SimpleSpice from typical datasheet values. They do not include breakdown at the
maximum ratings or the spread between parts. An op-amp or comparator symbol is one amplifier of the chip.
After a run over time, SimpleSpice warns when the supply voltage of an op-amp, regulator, timer or
logic part is outside of what its datasheet allows.

Some manufacturers offer SPICE models. For 49 parts, **Model from** in **Properties** downloads
the one of onsemi or TI. **Choose Component → Add Model File** adds any other `.lib`, `.mod` or
`.zip` with a diode, transistor, op-amp or comparator. These models stay on your computer, in
`%APPDATA%\SimpleSpice\models` or `~/.local/share/simplespice/models`. They are not part of
SimpleSpice, as their licenses seldom allow to pass them on. If you send a drawing that uses one,
the other person has to add the model too. Encrypted models only work in the simulator that they
were made for.

Voltage regulators and references: LM78xx, LM79xx, low-dropout regulators such as LM1117 and
LM2940, adjustable ones such as LM317, step-down converters LM2575, LM2576, LM2595 and LM2596, and
references such as TL431, LM4040 and REF50xx. The thermal resistances are typical ones for a common
package. Those of some parts and the values of the AMS1117 are estimates.

Parts of Linear Technology (LT, LTC) and Analog Devices: some 660 common ones, from the LT3080, whose
output is set by a single resistor (example `lt3080_parallel`), over op-amps, comparators and
references to multipliers and small ADCs, with LTC gate drivers, ADG switches and multiplexers, and
the TimerBlox LTC6990 to LTC6995 (example `timerblox_dimmer`). Their values are from memory and not from the datasheets,
so check them before you rely on exact numbers.

For power electronics there are step-up and step-down converters, the controllers UC3842 to
UC3845, TL494 and MC34063A, gate and motor drivers, IGBTs, and transformers. Their simulations follow
every switching period, so keep the time short: a few milliseconds take some seconds. SiC and GaN
transistors, a battery charger, ideal diode controllers, electronic fuses and LED drivers are there, too.
Some pins and protections are left out, the description of a part names the important ones.

Batteries can run empty: *Li-ion cell, real charge* and its LiFePO4, lead and NiMH versions follow their
charge, and `Speed=3600` makes an hour pass in a second. With them come chargers such as the TP4056, the
protection DW01A, and solar panels from 1 W to 550 W. There are also LED drivers such as the PT4115, audio
amplifiers, digital isolators, transceivers for RS-485, CAN, LIN and RS-232, and sensors for current,
pressure, humidity, acceleration and light.

For power electronics there are gate drivers from the TC4420 to the insulated UCC21540, protected switches
such as the BTS432 and VNP10N07, and more regulators and converters. The XR2206, ICL8038 and AD654 make
their frequency from the resistor and capacitor in your circuit, and the XTR115 and RCV420 are the two ends
of a 4 to 20 mA loop.

For power supplies there are controllers and converters for the mains such as the NCP1200, TNY278, LNK304 and
TOP224, the L6562 for power factor correction, and modules such as the R-78E5.0, B0505S and HLK-PM01, which
are shown as their average. GaN transistors, transistors with resistors inside such as the DTC114E, IGBT
modules and power modules for motors are there too, and a rotary encoder. The drivers
ULN2801A to ULN2805A and ULN2002A to ULN2004A come as one output each and as the whole chip.

Electron tubes: triodes such as 12AX7 and 300B, pentodes such as EL34 and EL84, rectifiers, and
voltage regulator tubes such as the 0A2. They are set to a typical operating point, the heater is left out. The example `tube_amplifier`
shows a small amplifier with its output transformer.

Crystals: the frequency of the HC49/S, HC49/U, SMD and watch crystals is that with the stated load
capacitance. They need an inverter without buffer, such as 74HCU04, as in the example
`crystal_oscillator`. Such an oscillator needs thousands of periods to start, and in a simulation over
time its frequency is only as exact as the steps are short: 60 steps in a period make it 0.1 % lower.
If you only need the clock, take a finished oscillator, which starts at once and is exact.

The logic parts of the 74 series (HC, HCT, AHC, AHCT, AC, ACT, LVC and LS) have no supply pins: the
supply voltage is a value of the part. A gate, buffer or flip-flop is one of those in the chip.

Motors: a DC motor with commutation ripple, saturation, friction and heating, a brushless motor and
a stepper, with simple drivers. Loads are joined to the pin SHAFT: a torque that is set by a voltage
from 0 to 1, a fan, a weight, an inertia, and a gearbox. The voltage at SHAFT is the speed in rad/s,
its current the torque in Nm. RPM shows the speed in 1000 rpm, TEMP the temperature of the winding.

There are motors as they are sold, too: types 130 to 895 such as the 775, gear motors, steppers from
NEMA 8 to NEMA 34, the 28BYJ-48 and brushless motors. **Choose Component** finds them by voltage,
speed, current and torque.

Every motor is also a generator. Turn its shaft from outside with the *Drive with a set speed* or the
*Wind turbine*, and it feeds what is joined to its terminals. The example `generator` shows it.

Inductors can be coupled (**K**), two or more on one core. The line `K1 L1 L2 0.99` in the
drawing holds the coupling factor, as in LTspice; double-click it to change it. The dots mark
the start of the windings.

The type *RF inductor* is for radio frequencies: its losses rise with the frequency, and above its
self-resonance it is a capacitor. 826 real ones can be searched by inductance, resonance and quality factor.

Ready coupled inductors, for SEPIC and Cuk converters for example, are the type *Coupled inductor*.
LEDs with two or three colours and optocouplers with a Darlington, for AC or with two channels are
types of their own, too.

There are ready transformers, too, with up to 14 pins: place one of the types *Transformer ...* and
set the inductance of its first winding and the turns of the others, or let **Choose Component** find a
real one by inductance, turns ratio, leakage and resistance. The description says which pin is which on
the part. Their cores do not saturate, so check the peak current against the datasheet.

Transmission lines have impedance, length, velocity factor and loss, which grows with the
frequency. There are more than 100 cables, which **Choose Component** finds by impedance, speed and loss.
Microstrip, stripline, coplanar, coaxial and two-wire lines are calculated from their dimensions.

The RF blocks beside them are ideal parts for 50 Ω, or any other Z0: attenuator, amplifier with its
compression, directional coupler, splitter, circulator, mixer, transformer, antenna, and a generator
that is set in dBm. A port with nothing connected reflects everything, as a real one does. The
transistors for GHz are without the inductance of their packages, so they have up to 3 dB more gain
than the real ones. Example: `rf_receiver`. There are also filters, quarter-wave lines and
stubs, hybrids, a switch, a logarithmic detector, and modulators for I and Q.

Real radio parts are there, too: amplifiers such as the MAR-6 and PGA-103, ring mixers such as the SBL-1
and ADE-1, the SA612, transformers, ceramic, crystal and SAW filters, detectors, prescalers, antenna
switches and attenuators. The ferrite rod and the short antenna receive a field in volts per metre, and two
coupled coils stand for NFC and wireless charging.

Blocks for signals and control work with plain voltages: gain, sum, filters, PID controller, limiter, dead
band, delays and one-shot, phase detector, and the dq transforms and PWM of three-phase drives. The sources
have generators for sawtooth, noise, AM, FM, sweep and burst, loads that change or take constant power, and
test pulses for ESD, surges and the supply of a car.

## Install and start
There are two ways. Neither of them opens a console when SimpleSpice runs.

**With Python** (3.11 or newer), in the folder of this project:

| | Set up once | Start |
|---|---|---|
| Windows | double-click `install.bat` | start menu, desktop, `run.bat` or `run.ps1` |
| Linux | `sudo apt-get install ngspice libngspice0`, then `sh install.sh` | menu of the desktop, or `./run.sh` (sh and bash) |

This makes a `.venv` with everything in it, ngspice too. Run it again after an update.

**As a program that needs no Python:** download it from the [Releases](../../releases). Every run of the
workflow [Build](../../actions/workflows/build.yml) makes these files, too, under "Artifacts" of the run:

| File | |
|---|---|
| `...-windows-dynamic-setup.exe` | installer. The program is a folder with its libraries (DLLs) and starts faster |
| `...-windows-static-setup.exe` | installer. The program is one file with everything inside |
| `...-windows-portable.exe` (in a build: `SimpleSpice.exe`) | the one file, without an installer |
| `...-linux-...-dynamic.tar.gz`, `...-static.tar.gz` | the same for Linux: unpack it, run `sh install.sh` in it. `--uninstall` removes it |

"Static" means that all libraries are packed into the one file, which unpacks them into a temporary
folder at every start. The programs are not signed, so Windows may show a warning (SmartScreen) at
the first start. The Linux programs need glibc 2.39, as in Ubuntu 24.04, or newer.

To build them yourself: `python build.py --exe both --installer`. The installers for Windows need
[Inno Setup 6](https://jrsoftware.org/isinfo.php). A program can only be built on the system it is for.

**A new release:** raise the version in `pyproject.toml` and `src/simplespice/__init__.py`, and describe
it in [CHANGELOG.md](CHANGELOG.md). The next build of `main` makes a draft of the release with all files.
It becomes public when you press **Publish release** there.

Try **File → Examples** first. **F1** lists the mouse actions and keys.

To use another ngspice, set `SIMPLESPICE_NGSPICE` to its library file or folder.

## Development
```
python -m venv .venv
. .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python tools/bundle_ngspice.py
python -m pytest
```

Tests that need ngspice are skipped when the library is missing. Set
`SIMPLESPICE_REQUIRE_NGSPICE=1` to fail instead (CI does this).

See `THIRD_PARTY.md` for the parts taken from other projects and shipped with the app.
