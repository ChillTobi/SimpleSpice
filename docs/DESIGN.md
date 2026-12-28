# Circuit Simulator: Design (draft)

Working name: TBD. A SPICE-compatible circuit simulator with mixed analog/digital
simulation and a built-in part library. Status: mixed-signal
simulation decided and in work, see [MIXED_SIGNAL.md](MIXED_SIGNAL.md).

## 1. Goals

- Analog simulation (DC operating point, transient, AC sweep) via ngspice.
- Digital (logic) simulation: event-driven, gate level and simple sequential parts.
- Mixed-signal: analog and digital parts in one schematic, simulated together.
- Compatible with LTspice: import and export `.asc` schematics and `.net` netlists
  (phased, see milestones).
- Part library with the most common parts, usable from the schematic editor.
- Runs on Windows and Linux.

Non-goals (for now): PCB layout, 3D, hierarchical multi-sheet projects, own
analog solver, mobile or web UI.

## 2. Platform and stack

| Area | Choice | Notes |
|---|---|---|
| Language | Python 3.11+ | Single codebase for Windows and Linux |
| Analog engine | ngspice (shared library: `libngspice.so` / `ngspice.dll`) | Called via the sharedspice API using `ctypes`. Vendored binaries per OS, or installed separately (to be decided). |
| Digital engine | XSPICE, inside ngspice | Decided by the spike, see MIXED_SIGNAL.md |
| GUI toolkit | PyQt5 + PyOpenGL (same as SimpleCAD) | Matches the reference app, runs on Windows and Linux. Switch to PySide6 only if licensing needs it (see section 3.6). |
| Waveforms | QPainter, based on SimpleLog's screen | Decided in MIXED_SIGNAL.md |
| Tests | pytest | Reference circuits compared against plain ngspice runs |
| Packaging | pyproject.toml, PyInstaller for Windows builds (later) | |

ngspice is BSD-style licensed, so it can be shipped. Vendor model files
(manufacturer SPICE models) have their own terms; each library part records its
model source and license.

## 3. Architecture

```
            +------------------+
            |   GUI (PySide6)  |  schematic editor, part browser,
            +---------+--------+  properties, waveform viewer
                      |
                      v
            +------------------+        +--------------------+
            |  Schematic model |<-------|  Part library      |
            |  (nets, parts,   |        |  (JSON per part)   |
            |   params, probes)|        +--------------------+
            +---------+--------+
                      |
          +-----------+------------+
          |                        |
          v                        v
+--------------------+   +--------------------+
|  Netlist builder   |   |  Digital netlist   |
|  -> SPICE netlist  |   |  (event graph)     |
+---------+----------+   +---------+----------+
          |                        |
          v                        v
+--------------------+   +--------------------+
|  ngspice (analog)  |<->|  Digital engine    |
|  via sharedspice   |   |  (event queue)     |
+---------+----------+   +---------+----------+
          |                        |
          +-----------+------------+
                      v
            +--------------------+
            | Co-sim controller  |  time sync, A/D and D/A bridges,
            |                    |  result merge
            +---------+----------+
                      v
            Results (time vectors, traces) -> waveform viewer / CSV
```

### 3.1 Schematic model

- Nodes, components, wires, labels, probes, and simulation directives.
- Each component refers to a library part by ID and holds its parameter values.
- Single source of truth. Files are saved in a project format; `.asc` import and
  export map to and from this model.

### 3.2 Part library

Each part is one JSON file (human-readable, diff-friendly), grouped in folders:

```json
{
  "id": "passive/resistor",
  "name": "Resistor",
  "category": "Passives",
  "symbol": "symbols/resistor.svg",
  "pins": [{"name": "1", "x": 0, "y": -2}, {"name": "2", "x": 0, "y": 2}],
  "parameters": [{"name": "R", "default": "1k", "unit": "ohm"}],
  "analog": {"spice": "R{name} {pin1} {pin2} {R}"},
  "digital": null,
  "source": "built-in",
  "license": "project"
}
```

Parts can be:
- **Analog only** (resistor, capacitor, diode, MOSFET): SPICE line or `.subckt` reference.
- **Digital only** (AND gate, D flip-flop, counter): behavioral model in the digital engine.
- **Mixed** (comparator with digital output, 555 timer, gate driver): both models plus
  a bridge definition (which pins are analog, which are digital, thresholds).

First-release library (target):
- Passives: R, C, L, potentiometer
- Sources: DC, pulse, PWL, sine, battery (with internal resistance)
- Semiconductors: diode, Schottky, Zener, BJT (NPN/PNP), N/P MOSFET
- Analog ICs: op-amp (ideal and a generic real model), comparator, 555 timer,
  linear regulator (7805-style)
- Digital: AND, OR, NOT, NAND, NOR, XOR, buffer, D flip-flop, JK flip-flop,
  counter, clock generator, SR latch, Schmitt trigger
- Bridges: A-to-D (threshold with hysteresis), D-to-A (logic level to voltage)
- Later: 74xx family, common MCU GPIO model

### 3.3 Digital engine

> Replaced: XSPICE inside ngspice does this, see [MIXED_SIGNAL.md](MIXED_SIGNAL.md).

- Discrete-event simulation with a priority queue of (time, signal, value).
- Delta cycles for zero-delay logic, so ordering is deterministic.
- Signals have states `0`, `1`, `X` (unknown), `Z` (high impedance), with
  resolution where several drivers meet.
- Gate delays are parameters per part (default: a few nanoseconds).

### 3.4 Mixed-signal co-simulation

> Decided, see [MIXED_SIGNAL.md](MIXED_SIGNAL.md). The options below are kept as background.

Rules that hold regardless of the final approach:
- Analog time advances in steps chosen by ngspice. Digital events are processed
  in between.
- A/D: an analog voltage crossing a threshold (with hysteresis) produces a digital
  event. The crossing time is refined by interpolation.
- D/A: a digital output drives a voltage or resistance on an analog node with a
  defined rise/fall time and output impedance.
- Results from both engines are merged on one time axis.

Options to evaluate in the spike:
1. **Lockstep chunks:** run ngspice in short time chunks through sharedspice and
   update the bridge sources between chunks.
2. **XSPICE code models:** ngspice's built-in event-driven code models, for the
   bridge parts, so ngspice does the synchronisation itself.
3. **Full digital in ngspice:** digital parts written as XSPICE models only. Simplest
   to get right, but limits pure-logic performance.

Current preference: 2 for the bridges, with 1 as fallback. Pure digital circuits
still run in the Python engine only.

### 3.6 UI reference: SimpleCAD

Reference: `ChillTobi/SimpleCAD` (public, GPL-3.0; cloned read-only for this review).
Facts from the repo:
- PyQt5 + PyOpenGL, one main file (`SimpleCAD.py`, ~58k lines) plus add-on modules
  (`simplecad_cam*.py`, `simplecad_simulation.py`, `simplecad_structural.py`).
- Windows (`run.bat`) and Linux (`run.sh`) launchers; `qt_modern_style` for the theme.
- Add-ons are optional files next to the main app. A toolbar button and menu entries
  appear only when the file is present. Their work is saved into the project as its
  own tree item. This pattern can be reused.

Layout to reuse:
- Menu bar: File, Edit, View, Help.
- Toolbar row 1: Undo / Redo. Row 2: modelling tools, machine-element tools, view
  buttons, and buttons that open add-on windows.
- Toolbars are draggable and dockable, can be hidden from View, and the positions persist.
- Left dock: Objects explorer, a tree with visibility checkboxes. Children sit under
  what they depend on.
- Properties panel: information and colour/material/position of the selected item.
- Right-hand panels depend on the active tool (status, settings, measurements).
- Status bar: tool hints and results.
- Central view: rotate (left drag), pan (middle drag), zoom (wheel), select (click),
  deselect (right click), hover highlight, standard views, Fit All (Ctrl+F).
- Add-on windows (Assembly, Simulation, CAM) open as separate windows with the same
  toolbar behaviour.

For our tool the central view becomes the schematic canvas (grid, wires, parts,
probes). Left dock: part library browser and project tree. Right panel: part properties
and simulation settings. Bottom dock: waveform viewer and log.

Decided: the simulator is a **standalone app** with SimpleCAD's UI and code reuse
where useful. The project is licensed **GPL-3.0**, which is required for reused
SimpleCAD code.

Reuse rules:
- Copied or adapted SimpleCAD code keeps its copyright notice and a line naming the
  source file and commit it came from.
- Changes to copied files are marked, so the origin stays visible.
- Reused candidates: theme setup (`qt_modern_style`), dockable and movable toolbar
  handling, view navigation and hover/selection behaviour, undo/redo history,
  settings persistence, and the Objects explorer tree.
- Not reused: SimpleCAD's CAD, FEM, CAM, and sketch-constraint code.

SimpleCAD's add-on structure (heat, structural, CAM) is not part of this project.

### 3.5 LTspice compatibility

- Import `.asc` schematic and `.net` netlist. Map LTspice symbols to library parts;
  unknown symbols are kept as opaque SPICE lines with a warning.
- Export `.asc` and `.net` so a design can be opened in LTspice.
- Supported directives in the first version: `.op`, `.tran`, `.ac`, `.dc`, `.param`,
  `.model`, `.subckt`, `.include`, `.lib`, `.ic`, `.step`.
- Compatibility is tested with a set of example files that LTspice and this tool
  both simulate, and the results are compared.

## 4. Project and file formats

- Project file: JSON (`*.sim.json`) with schematic, parameters, probes, and
  simulation settings.
- Netlist export: `.cir` / `.net` for ngspice or LTspice.
- Results: CSV (time, node, value) and HDF5 or NumPy `.npz` for large runs.
- Library: folder of part JSON files plus symbol files (SVG).

## 5. Milestones

0. **Repo setup:** pyproject, src layout, pytest, lint, CI on Windows and Linux.
1. **ngspice bridge:** load the shared library, run a netlist, read vectors.
   Test: RC transient matches the analytic result.
2. **Netlist and analog core:** schematic model to SPICE, `.op`, `.tran`, `.ac`,
   results in the viewer. Passives and sources only.
3. **Co-sim spike:** decide between options 1, 2, 3 in section 3.4. Output: a short
   written decision and a test circuit (comparator driving a gate driving an RC).
4. **Digital engine:** gates, flip-flops, counter, clock. Tests with truth tables and
   timing diagrams.
5. **Part library v1:** analog and digital parts from section 3.2.
6. **Schematic editor UI:** place, wire, rotate, label, edit parameters.
7. **LTspice import and export:** `.asc` and `.net` read and write, with the
   compatibility test set.
8. **Mixed-signal examples:** generic reference circuits (e.g. a buck converter with
   a PWM controller, a comparator with a gate driver), as regression tests.
9. **Packaging:** Windows installer, Linux AppImage or package.

## 6. Testing strategy

- Unit tests for the netlist builder, parser, digital gates, and bridges.
- Reference tests: each example circuit has an expected result (analytic value or
  a known-good ngspice run). Results are compared with a tolerance.
- LTspice compatibility suite: `.asc` files plus expected outputs.
- CI runs on Windows and Linux.

## 7. Open points

- Does the first release need LTspice `.asc` import, or is export enough?

## 8. Decisions so far

- Python 3.11+, Windows and Linux.
- ngspice as the analog engine, through its shared library.
- Logic is simulated by XSPICE inside ngspice, with step control at the thresholds.
- Signals are drawn with QPainter, based on SimpleLog.
- ngspice is shipped with the app.
- Standalone app, not an add-on to SimpleCAD.
- License GPL-3.0. SimpleCAD code may be reused, with the attribution rules in section 3.6.
- UI: SimpleCAD's layout and interaction model, reused code where it fits.
- Mixed-signal simulation in scope from the start (the spike comes early).
- LTspice-compatible file formats, phased.
- Not tied to SolarCharger: no solar-specific models or examples.
