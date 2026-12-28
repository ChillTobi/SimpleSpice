# SimpleSpice
Yet another SPICE simulation tool.

SimpleSpice is a circuit simulator with analog (ngspice), digital and mixed-signal
simulation, a built-in part library and LTspice file compatibility. It targets
Windows and Linux. See [docs/DESIGN.md](docs/DESIGN.md) for the design.

Licensed under the GNU General Public License v3.0 (see `LICENSE`).

## Status
Early development. Working now:
- a drawing area for circuits, with a library of 219 parts
- transient simulation of analog and logic parts together
- AC analysis: frequency response and impedance, with magnitude and phase
- a screen for the signals and their spectrum (FFT), with linear or logarithmic axes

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
| T, S | comment; netlist command (SPICE directive), such as `.param` |
| K | couple the selected inductors, as in a transformer |
| P | probe: click a wire for its voltage, a part for its current |
| Ctrl+Z, Ctrl+Y | undo, redo |

An orange square marks a pin that is not connected yet. **Properties** shows the values of
the selected part. Changing the part there also changes its symbol, for example from NPN to
PNP or MOSFET.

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
milli and M is mega; in a circuit, as in LTspice, mega is written Meg. Drag the title "Plot" to put the plot below or beside the drawing, or into its own window.

Views, axes, the signals on the screen and the FFT settings are kept with each circuit, in a small
file next to it (`amp.asc.plot.json`). The `.asc` file stays as LTspice knows it. The settings are
written when you save, and also when you close the circuit. Copy both files to pass them on.

**Ctrl+Shift+F** shows the FFT of the selected signal. A sine of 1 V is a peak of 1 V (0 dB).
LTspice shows the RMS value instead, 3 dB less.

## Part library
The models in [`library/models.lib`](src/simplespice/library/models.lib) were written for
SimpleSpice from typical datasheet values. They do not include maximum ratings, heating or
the spread between parts. An op-amp or comparator symbol is one amplifier of the chip.
After a run over time, SimpleSpice warns when the supply voltage of an op-amp, regulator, timer or
logic part is outside of what its datasheet allows.

74HC and 74HCT parts have no supply pins: the supply voltage is a value of the part. A gate,
buffer or flip-flop is one of those in the chip.

Inductors can be coupled (**K**), two or more on one core. The line `K1 L1 L2 0.99` in the
drawing holds the coupling factor, as in LTspice; double-click it to change it. The dots mark
the start of the windings.

Transmission lines have impedance, length, velocity factor and loss, which grows with the
frequency. There are common cables, and a microstrip that is calculated from its dimensions.

## Start
Needs Python 3.11 or newer.
```
python -m venv .venv
. .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python tools/bundle_ngspice.py
simplespice
```
`bundle_ngspice.py` puts ngspice into the app. On Windows it downloads the official
release (about 18 MB). On Linux it copies the installed one, so first run
`sudo apt-get install ngspice libngspice0`.

Try **File → Examples** first. **F1** lists the mouse actions and keys.

To use another ngspice, set `SIMPLESPICE_NGSPICE` to its library file or folder.

## Development
```
python -m pytest
```

Tests that need ngspice are skipped when the library is missing. Set
`SIMPLESPICE_REQUIRE_NGSPICE=1` to fail instead (CI does this).

See `THIRD_PARTY.md` for the parts taken from other projects and shipped with the app.
