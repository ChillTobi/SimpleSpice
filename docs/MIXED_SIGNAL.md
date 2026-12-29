# Mixed-signal simulation: overview

## How it works

```
 Netlist (LTspice syntax, .net / .cir)
        |
        v
 logic.py      translates LTspice logic parts ("A" devices) into ngspice's
        |      XSPICE parts, adds the bridges between analog and logic nets
        v
 ngspice       solves analog and logic together, in its own process, so Stop
        |      always works and a crash cannot take the window down
        |  <-> step control: shortens the time steps just before an input
        |      crosses its switching threshold
        v
 Result        analog signals (time, value) and logic signals (time, 0 / 1 / U)
        |
        v
 Window        signal list, scope screen, netlist, messages
```

## Decision: who simulates the logic?

Measured with a sine into a comparator, a gate (1 us delay) and an RC filter:
20 edges in 10 ms, time step 20 us, error against the calculated switching times.

| Option | Largest error | Points | Run time |
|---|---|---|---|
| XSPICE inside ngspice | 14 809 ns | 759 | 6 ms |
| **XSPICE + step control (chosen)** | **26 ns** | 1401 | 11 ms |
| Own logic engine in Python, locked to ngspice | 0.5 ns | 1497 | 19 ms |

XSPICE notices a threshold crossing only after the time step in which it happened,
so on its own it switches up to one step late. The step control extrapolates every
watched input and shortens the next step to land on the crossing.

XSPICE already has gates, flip-flops, latches, dividers, state machines and RAM. An
own engine would be more exact here, but all of that would have to be written and
maintained. It replaces the "own digital engine" of the first design.

## Logic parts in the netlist

The syntax is LTspice's, so that the same netlist can run in both programs:

```
Axxx in1 in2 in3 in4 in5 /Q Q com TYPE [Vhigh=5 Vlow=0 Ref=2.5 Td=10n ...]
```

| TYPE | Inputs (terminals) |
|---|---|
| `BUF` | 1. Take `/Q` (terminal 6) for an inverter |
| `AND`, `OR` | 1-5. Take `/Q` for NAND, NOR |
| `XOR` | two of 1-5 |
| `SCHMITT` | 1 = in+, 2 = in-. Also the comparator. `Vt`, `Vh` |
| `SRFLOP` | 1 = S, 2 = R |
| `DFLOP` | 1 = D, 3 = CLK, 4 = PRE, 5 = CLR |

The terminal order comes from LTspice's own symbol files. Terminals tied to `com` are
unused. Parameters: `Vhigh` (1), `Vlow` (0), `Ref` (middle), `Td` (0), `Trise`,
`Tfall`, `Rout` (1), `Cout` (0), `IC` (flip-flops). Anything else is an error, never
silently ignored.

A net that connects only logic parts stays a pure logic net: faster, and shown as a
logic trace. Every other net is an analog net with bridges.

## Window

SimpleCAD's layout and theme, with SimpleLog's screen:

```
+--------------------------------------------------------------------------+
| File  Edit  Simulation  View  Help                                       |
| [New][Open][Save] | [Run][Stop] | [Fit][Zoom+][Zoom-] | [Cursors]        |
+----------------+----------------------------------------+----------------+
| Signals        |  scope screen                          | Netlist        |
|  [x] V(out)    |    analog traces, axis per unit        |  editor        |
|  [ ] I(V1)     |    ----------------------------------  |                |
|  [x] clk       |    logic lanes, one per logic net      |                |
+----------------+    ----------------------------------  |                |
| Properties     |    time axis, cursors T1 / T2          |                |
|  min max freq  |                                        |                |
+----------------+----------------------------------------+----------------+
| Messages                                                                 |
+--------------------------------------------------------------------------+
| status bar                                                               |
+--------------------------------------------------------------------------+
```

The schematic editor (a later milestone) will share the middle with the screen.

**Drawing: QPainter, not pygame.** SimpleLog's screen is already written with QPainter
and can be reused. Measured on 8 worst-case noise traces at 1600 x 900: 44 ms (QPainter)
against 47 ms (pygame plus copying into the window), and 125 ms against 319 ms with
smooth lines.

## ngspice is shipped with the app

`tools/bundle_ngspice.py` puts the library and its logic models into
`src/simplespice/_ngspice`. SimpleSpice looks there first. See `THIRD_PARTY.md`.

## Known limits

- Not compared with LTspice itself yet. `PRE` and `CLR` of `DFLOP` are taken as
  asynchronous and active high; this still has to be checked there.
- A circuit without a stable operating point, such as an oscillator, starts with all
  capacitors and coils at zero, and a warning says so.
- ngspice differs between the systems: version 47 on Windows, the distribution's
  version on Linux (42 on Ubuntu 24.04).

## Not included yet

- Showing `.dc` and `.op` results (only `.tran` and `.ac`)
- LTspice's `COUNTER`, `PHASEDET`, `MODULATE`, `SAMPLEHOLD` and OTA parts

## AC analysis and spectrum

- In an AC analysis logic parts hold the level of the operating point. Nothing passes through
  them, and a warning says so.
- ngspice has no currents of parts in an AC analysis, so every part gets a source of 0 V in
  series that measures it.
- For the FFT, `spectrum.py` takes the mean of the signal in equal time steps instead of single
  values. Otherwise the uneven steps of the simulation would add frequencies that are not there.

## Formulas in logic parts

Parameters of logic parts can be formulas such as `Vhigh={VCC}`, at the top level with
`.param` and in subcircuits with parameters. The thresholds must be known before the run, so
`formulas.py` works them out, and `logic.py` makes one copy of such a subcircuit for every set
of parameters that is used.

## Logic in own parts and model files

Model files go to ngspice as they are, as they can have formulas that only it knows. Subcircuits in
them that have logic parts, or use others that have some, are taken out and translated like those of
the library. Formulas of other lines stay, and the copy gets its parameters as `.param` lines. This
is also done for files that are loaded with `.include` or `.lib`.

## What ngspice needs help with

- **End of the run:** the last step is ended a few rounding digits early. Otherwise a run that
  ends on a corner of a pulse can fail with "timestep too small".
- **After a crossing:** the step after a crossed threshold is short, so the output reacts at
  once, also if the crossing was a jump.
- **Triangles:** ngspice takes an on-time of 0 in `PULSE` for endless. It gets a tiny one.
- **`chgtol`:** set to 1e-12 C, unless the circuit sets it. With ngspice's own value, a sharp
  edge on a coil without current can stop the run.
