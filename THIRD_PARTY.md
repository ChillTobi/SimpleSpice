# Third-party parts

SimpleSpice is licensed under the GPL-3.0 (see `LICENSE`).

## In the source code

| Part | From | License |
|---|---|---|
| Theme, drawn icons, screen, formatting, edge search | [SimpleLog](https://github.com/ChillTobi/SimpleLog), commit ef208a2 | GPL-3.0 |
| `src/simplespice/icons/*.png`, except `app.png` | [SimpleCAD](https://github.com/ChillTobi/SimpleCAD), commit 2d16830 | GPL-3.0 |

Each file names what it took over.

## Shipped with the app (`src/simplespice/_ngspice`, not in this repository)

| Part | License |
|---|---|
| [ngspice](https://ngspice.sourceforge.io) and its XSPICE models | Modified BSD; some parts LGPL-2.0+, GPL-2.0+ and public domain (see `COPYING`, which is shipped along) |
| `sndfile.dll` ([libsndfile](https://libsndfile.github.io/libsndfile/), Windows) | LGPL-2.1+ |
| `samplerate.dll` ([libsamplerate](https://libsndfile.github.io/libsamplerate/), Windows) | BSD-2-Clause |
| `libomp140.x86_64.dll` ([LLVM OpenMP](https://openmp.llvm.org), built by conda-forge, Windows) | Apache-2.0 with LLVM exception (`LICENSE-libomp.txt`) |

ngspice's own package has Microsoft's build of the last one. Microsoft does not allow passing it on,
so `tools/bundle_ngspice.py` takes LLVM's instead. `build.py` puts the license texts of all parts into
the folder `licenses` of a built program.

## Python packages

PyQt5 (GPL-3.0), Qt 5 (LGPL-3.0), NumPy (BSD-3-Clause), qt-modern-style (see the package). Built
programs also contain Python (PSF license) and the start program of PyInstaller (GPL-2.0 with an
exception for built programs).
