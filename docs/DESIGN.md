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
(manufacturer SPICE models) have their own terms, which seldom allow passing them on.
They are not in this repository: SimpleSpice downloads them from the manufacturer.

## 3. Architecture

```
            +------------------+
            |   GUI (PyQt5)    |  schematic editor, part browser,
            +---------+--------+  properties, waveform viewer
                      |
                      v
            +------------------+        +--------------------+
            |  Schematic model |<-------|  Part library      |
            |  (nets, parts,   |        |  (.asy, .lib)      |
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

`schematic.py`, without any window code.

- The file format is LTspice's `.asc`. There is no format of our own, so nothing has to be
  converted. Lines that are not understood are an error, not dropped.
- Wires are kept split at every connection. Two things are connected if they share a point;
  wires that only cross are not.
- Parts turn as in LTspice: first rotated clockwise, then mirrored.
- `netlist()` gives the SPICE netlist, with only the models that are used, and reports open
  pins, missing values, missing ground and unknown symbols.

### 3.2 Part library

In `src/simplespice/library/`:

| File | Content |
|---|---|
| `symbols/*.asy` | Symbols in LTspice's format. Our own drawings, with the pins where LTspice has them |
| `models.lib` | SPICE models, written from typical datasheet values |
| `control.lib` | Step-up converters, PWM controllers, motor drivers, IGBTs, sensors, transformers, solar cells and further transistors |
| `motors.lib` | Motors, their drivers and loads |
| `discretes.lib` | More transistors, diodes, diode pairs and Zener diodes |
| `parts.json` | The list: title, category, symbol, value, the family of parts that can be exchanged, the component type and the values to search by |
| `kinds.py` | The component types: the generic part, the pins of a model, the values to search by |
| `makers.json` | Where manufacturers offer their model of a part. The models are downloaded, not shipped |
| `modelfile.py` | Reads the manufacturers' files and rewrites what ngspice does not know. Models for PSpice run in ngspice's PSpice mode |
| `own.py` | The models that the user has added, in their own folder |
| `design.py` | Parts from the part editor: from symbol, netlist and connections to a model, and to and from `.asy` and `.lib` |

LTspice-only symbols are looked for next to the drawing. `tests/test_library.py` compares
the models with the datasheets.

Categories: passive, diodes (generic, 1N4148, 1N4001-1N4007, Schottky), transistors
(BC54x/55x, BC84x/85x, 2N7000/2N7002, BSS138, BSS84), parts (op-amps such as LM358, TL074, OPA365, OPA192, comparators LM339, LM393,
LM317, LM2596), switches, sources, logic.

NE555, LM7805-LM7824, Zener diodes (1N4728A-1N4751A, BZX84C, any voltage).

Parasitic values (`Rser`, `Lser`, `Rpar`, `Cpar`) are stored in the part's `SpiceLine`, as
in LTspice. ngspice does not know them, so `logic.py` turns them into parts of their own.
A resistance is never below zero. Results keep their sign: currents, voltages and, once
there is an AC analysis, impedances can be negative.

74HC and 74HCT parts: 46 types from gates to counters, multiplexers and an adder, written by
`tools/make_logic.py` from TI's typical values. The supply is the parameter `VCC`, not a pin.
Gates, buffers and flip-flops are one of those in the chip; everything else is a whole chip.

PWM generator and potentiometer: a control pin takes 0 to 1 V for the duty cycle or the
position. While it is open, the parameters `Duty` and `Pos` count. A new duty cycle takes
effect at the start of the next period, never within one.

Regulators and references: `SSP_LDO`, `SSP_ADJ`, `SSP_LDON`, `SSP_ADJN`, `SSP_BUCK`, `SSP_SHUNT`
and `SSP_TL431` in `models.lib` are the common circuits, the parts only set their values.

Transmission lines: LTspice's `tline` (delay only) and a line for HF, `TLINE`. ngspice's own
lossy line has the same loss at all frequencies. `TLINE` therefore sends the waves through
filters whose loss grows as that of a real line: with the root of the frequency for the skin
effect, in proportion to it for the insulation. It holds within about 10 % (insulation: 15 %)
for up to 20 dB on the line, from 1 MHz to 10 GHz. Above that it shows too little loss. Its
impedance is the same at all frequencies.

Converters and controllers (`SSP_BOOST`, `SSP_PFM`, `SSP_BUCKH`, `SSP_UC384X`, `TL494`, `MC34063A`)
switch in every period, as the real parts do. They are held for the first microsecond, so that
ngspice finds an operating point. An IGBT is a MOSFET that drives a PNP transistor, with a diode.

Transistors and diodes are fitted to typical values and curves of the makers' datasheets. A few
values come from memory or are estimates: the TMP36, ACS712, 2N3819, BF245A to C and J201, the
gain group C of BC550 and BC560, the forward voltages of diodes whose datasheet gives only the
largest value, the coloured LEDs, and the general everyday parts.

Motors: a shaft is a net whose voltage is the speed in rad/s and whose current is the torque in Nm.
Power is then right on the mechanical side too, and loads are ordinary parts. Such parts have no
return pin, so `logic.py` measures all of their pins against ground (`_with_shaft`). All motors stand
still in the operating point. The iron saturates as 1/sqrt(1 + (I/Im)^2). Not included: brush sparks
and voltage drop, iron losses, and the pulses of the drivers BLDCDRV and STEPDRV, which only give
mean values. The brushless motor's inductance does not saturate, only its torque.

Still wanted: LEDs with real type numbers.

Corners of sources: ngspice 42 finds the next corner of a PULSE or PWL source only when a step
ended exactly on the last one. In long simulations rounding prevents this, and it left out pulses
shorter than its steps. `ngspice.py` therefore ends the steps at all corners itself (`_Corners`).
Version 47 does the same less often. The steps aim a few rounding digits past a corner, because
version 47 halves a step that ends exactly there until it is too small.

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

### 3.7 Power, temperature and math

- **Power** (`heat.py`, `logic.py`): the sum of voltage times current over the pins of a part.
  `logic.py` puts 0 V sources into the pins of parts with more than two pins to get the currents.
  Of an inductor or capacitor only its parasitic resistances count.
- **Temperatures:** `.temp`, `.step temp` and `.options temp=` run the simulation once for each
  value, at most 25 times. The signals are called `V(out) 85°C`.
- **Sweeps** (`sweep.py`, `sweepdialog.py`): every other `.step` becomes several netlists, one for
  each value, which run one after the other, at most 50. The value replaces the one of `.param`, and
  keeps its line, so messages have the right line numbers. The signals are called `V(out) R=1k`, and
  `V(out) R=1k 85°C` with several temperatures. The dialog writes `{R1_value}`, `.param` and `.step`.
- **Heating:** `simulate.py` runs the circuit, calculates the temperature of each chip from its mean
  loss, and repeats with `dtemp=` until it no longer changes. This is the state in the long run, not
  the warming up. Subcircuits only get a calculated temperature, without an effect on the circuit.
- **Math** (`formula.py`): a small parser of its own, never `eval`, as formulas come from files.

## 4. Project and file formats

- Drawings: LTspice `.asc`. Netlists: `.net`.
- Netlist export: `.cir` / `.net` for ngspice or LTspice.
- Results: CSV (time, node, value) and HDF5 or NumPy `.npz` for large runs.
- Library: see section 3.2.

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

- Results have not been compared with LTspice itself yet.
- Thermal data of some parts are estimates.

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
