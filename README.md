# SimpleSpice
Yet another SPICE simulation tool.

SimpleSpice is a circuit simulator with analog (ngspice), digital and mixed-signal
simulation, a built-in part library and LTspice file compatibility. It targets
Windows and Linux. See [docs/DESIGN.md](docs/DESIGN.md) for the design.

Licensed under the GNU General Public License v3.0 (see `LICENSE`).

## Status
Early development. Working now: transient simulation of netlists with analog and
logic parts, and a screen for the signals. There is no schematic editor yet; circuits
are written as netlists. [docs/MIXED_SIGNAL.md](docs/MIXED_SIGNAL.md) describes the
supported logic parts and the limits.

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
