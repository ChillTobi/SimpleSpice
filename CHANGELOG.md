# Changes

`tools/release.py` takes the text of a version from here for its page on GitHub.

## 0.1.0

The first version of SimpleSpice, a circuit simulator for Windows and Linux.

- **Drawing:** place and wire parts with the mouse and short keys. Drawings are LTspice's `.asc` files.
- **Library:** 1054 parts, among them transistors, diodes, op-amps, voltage regulators, 74HC, 74HCT and
  CD4000 logic, power supply and motor control chips, sensors, motors, and blocks
  for signals and control loops. A search finds them by name and by their most important values.
- **Simulation:** analog and logic parts together, over time and over frequency (AC analysis).
- **Parameter sweeps:** several values of a part, or several temperatures, with all curves in one plot.
- **Plot:** separate views, own axes, FFT, cursors, and math with signals.
- **Power and heat:** the loss and the temperature of every part, with packages and heat sinks.
- **Parts of your own:** draw a symbol, connect it with a netlist, also with logic parts inside.
- **29 examples** under File → Examples.

Good to know:

- The models are written from typical datasheet values. Some values are estimates, so check a part
  against its datasheet before you rely on exact numbers.
- Results have not been compared with LTspice yet.
- Switching power supplies and brushless motors take several seconds for a few milliseconds.
