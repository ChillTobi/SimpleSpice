# SimpleSpice
Yet another SPICE simulation tool.

SimpleSpice is a circuit simulator with analog (ngspice), digital and mixed-signal
simulation, a built-in part library and LTspice file compatibility. It targets
Windows and Linux. See [docs/DESIGN.md](docs/DESIGN.md) for the design.

Licensed under the GNU General Public License v3.0 (see `LICENSE`).

## Status
Early development. Current milestone: ngspice bridge (`src/simplespice/ngspice.py`).

## Requirements
- Python 3.11 or newer
- The ngspice shared library:
  - **Linux:** `libngspice.so.0`, e.g. `sudo apt-get install libngspice0`
  - **Windows:** from the [ngspice release files](https://sourceforge.net/projects/ngspice/files/ng-spice-rework/),
    extract `ngspice-47_dll_64.7z`. Then copy `sndfile.dll` and `samplerate.dll` from
    `Spice64/bin` in `ngspice-47_64.7z` into the folder with `ngspice.dll`
    (`Spice64_dll/dll-vs`). The DLL needs both, but its package does not include them.

If the library is not on the system search path, set `SIMPLESPICE_NGSPICE` to the
library file, or to the folder that contains it.

## Development
```
python -m venv .venv
. .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python -m pytest
```

Tests that need ngspice are skipped when the library is missing. Set
`SIMPLESPICE_REQUIRE_NGSPICE=1` to fail instead (CI does this).
