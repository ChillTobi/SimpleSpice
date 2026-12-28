# Third-party parts

SimpleSpice is licensed under the GPL-3.0 (see `LICENSE`).

## In the source code

| Part | From | License |
|---|---|---|
| Theme, drawn icons, screen, formatting, edge search | [SimpleLog](https://github.com/ChillTobi/SimpleLog), commit ef208a2 | GPL-3.0 |
| `src/simplespice/icons/*.png` | [SimpleCAD](https://github.com/ChillTobi/SimpleCAD), commit 2d16830 | GPL-3.0 |

Each file names what it took over.

## Shipped with the app (`src/simplespice/_ngspice`, not in this repository)

| Part | License |
|---|---|
| [ngspice](https://ngspice.sourceforge.io) and its XSPICE models | Modified BSD; some parts LGPL-2.0+, GPL-2.0+ and public domain (see `COPYING`, which is shipped along) |
| `sndfile.dll` ([libsndfile](https://libsndfile.github.io/libsndfile/), Windows) | LGPL-2.1+ |
| `samplerate.dll` ([libsamplerate](https://libsndfile.github.io/libsamplerate/), Windows) | BSD-2-Clause |
| `libomp140.x86_64.dll` (LLVM OpenMP, built by Microsoft, Windows) | **To check before a release:** LLVM's code is Apache-2.0 with LLVM exception, but Microsoft may not allow passing on this build of it |

A release also has to include the license texts of these parts.

## Python packages

PyQt5 (GPL-3.0), NumPy (BSD-3-Clause), qt-modern-style (see the package).
