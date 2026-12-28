# SimpleSpice
Yet another SPICE simulation tool.

SimpleSpice is a circuit simulator with analog (ngspice), digital and mixed-signal
simulation, a built-in part library and LTspice file compatibility. It targets
Windows and Linux. See [docs/DESIGN.md](docs/DESIGN.md) for the design.

Licensed under the GNU General Public License v3.0 (see `LICENSE`).

## Status
Early development. Working now:
- a drawing area for circuits, with a library of 191 parts
- transient simulation of analog and logic parts together
- a screen for the signals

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
| P | probe: click a wire for its voltage, a part for its current |
| Ctrl+Z, Ctrl+Y | undo, redo |

An orange square marks a pin that is not connected yet. **Properties** shows the values of
the selected part. Changing the part there also changes its symbol, for example from NPN to
PNP or MOSFET.

## Part library
The models in [`library/models.lib`](src/simplespice/library/models.lib) were written for
SimpleSpice from typical datasheet values. They do not include maximum ratings, heating or
the spread between parts. An op-amp or comparator symbol is one amplifier of the chip.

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
