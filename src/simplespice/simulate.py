"""Runs a mixed-signal simulation and collects its signals."""

from __future__ import annotations

import multiprocessing
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from . import heat
from .logic import (
    CURRENTS,
    PREFIX,
    TOTAL,
    NetlistError,
    Translated,
    temperature_list,
    translate,
)
from .ngspice import NgSpice, NgSpiceError
from .supplies import check_supplies


@dataclass
class Signal:
    name: str                       # as shown: V(out), I(V1), or the name of a logic net
    kind: str                       # "voltage", "current", "power", "math" or "logic"
    t: np.ndarray                   # or the frequencies of an AC analysis
    y: np.ndarray                   # logic: 0, 1 or nan (unknown), held until the next time;
                                    # complex in an AC analysis
    base: str = ""                  # the name without the temperature, if there are several
    run: str = ""                   # the temperature, such as 85°C, if there are several
    math_unit: str = ""

    def __post_init__(self) -> None:
        self.base = self.base or self.name

    @property
    def unit(self) -> str:
        return {"voltage": "V", "current": "A", "power": "W"}.get(self.kind, self.math_unit)


@dataclass
class Result:
    signals: list[Signal] = field(default_factory=list)
    tstart: float = 0.0
    tstop: float = 0.0
    points: int = 0
    elapsed: float = 0.0
    warnings: list[str] = field(default_factory=list)
    ac: bool = False                # tstart and tstop are frequencies
    temperature: float = heat.USUAL                         # °C, of the first run
    # {"85°C": temperature around the parts}, if there are several
    runs: dict[str, float] = field(default_factory=dict)
    own: dict[str, dict[str, float]] = field(default_factory=dict)      # {run: {part: its °C}}
    thermal: dict[str, heat.Thermal] = field(default_factory=dict)          # by part
    rises: dict[tuple[str, str], float] = field(default_factory=dict)       # self-heating in K,
    supply_warned: bool = False                                             # by run and part

    def air(self, run: str, part: str = "") -> float:
        """The temperature around the parts, or around one that has its own."""
        return self.own.get(run, {}).get(part.lower(), self.runs.get(run, self.temperature))

    def __getitem__(self, name: str) -> Signal:
        for signal in self.signals:
            if signal.name.lower() == name.lower():
                return signal
        raise KeyError(name)


def simulate(netlist: str, progress: Callable[[float], None] | None = None) -> Result:
    """Simulate a netlist in LTspice's syntax, once for each of its temperatures. ``progress``
    gets values from 0 to 1."""
    work = translate(netlist)
    if work.tstop is None and not work.ac:
        raise NetlistError("The netlist has no .tran or .ac line, so there is nothing to simulate.")
    sim = NgSpice.get()
    if work.watches and not sim.has_logic:
        raise NgSpiceError("ngspice's logic models (digital.cm) were not found. On Debian and "
                           "Ubuntu they are in the package 'ngspice'.")
    chosen = heat.settings(netlist)
    work.own_models = heat.own_models(netlist)
    runs = []
    steps = _steps(work.temperatures, chosen)
    for n, (_, temperature, own) in enumerate(steps):
        def report(share: float, n: int = n) -> None:
            if progress is not None:
                progress(min(1.0, (n + share) / len(steps)))
        if work.ac:
            runs.append(_sweep(sim, work, temperature, own))
            report(1.0)
        else:
            runs.append(_transient(sim, work, temperature, chosen, own, report))
            if not any(r.supply_warned for r in runs):      # once is enough
                found = check_supplies(netlist, runs[-1])
                runs[-1].warnings += found
                runs[-1].supply_warned = bool(found)
        runs[-1].own[""] = own
    result = _joined(runs, [f"{step:g}°C" for step, _, _ in steps])
    result.warnings += heat.check(result)
    names = {p.name.lower() for p in work.powers}
    result.warnings += [] if work.ac else chosen.warnings
    result.warnings += [f"There is a heat sink for {name.upper()}, but no such part."
                        for name in chosen.sinks if name not in names and not work.ac]
    text = netlist.lower()
    for name in chosen.own:
        if not re.search(rf"^x?{re.escape(name)}\s", text, re.M):
            result.warnings.append(f"There is a temperature for {name.upper()}, but no such part.")
        elif not work.follows(name):
            result.warnings.append(f"The model of {name.upper()} does not depend on its own "
                                   "temperature. It stays at that of the circuit.")
    return result


def _steps(temperatures: list[float], chosen: heat.Settings) \
        -> list[tuple[float, float, dict[str, float]]]:
    """One (temperature it is named after, that of the circuit, those of single parts) per run."""
    lists = {}
    for name, text in chosen.own.items():
        try:
            lists[name] = temperature_list(text)
        except NetlistError as exc:
            raise NetlistError(f"The temperature of {name.upper()}: {exc}") from None
    several = [name for name, found in lists.items() if len(found) > 1]
    fixed = {name: found[0] for name, found in lists.items() if len(found) == 1}
    if len(several) + (len(temperatures) > 1) > 1:
        raise NetlistError("Only one thing can have several temperatures: the circuit, or one part.")
    if several:
        return [(t, temperatures[0], fixed | {several[0]: t}) for t in lists[several[0]]]
    return [(t, t, fixed) for t in temperatures]


def _joined(runs: list[Result], labels: list[str]) -> Result:
    """One result with the signals of all temperatures."""
    result = runs[0]
    if len(runs) == 1:
        return result
    own = [run.own.pop("") for run in runs]
    for label, run, temperatures in zip(labels, runs, own):
        result.runs[label] = run.temperature
        result.own[label] = temperatures
        run.rises = {(label, name): rise for (_, name), rise in run.rises.items()}
        for signal in run.signals:
            signal.run, signal.name = label, f"{signal.base} {label}"
        run.warnings = [w if w.startswith("At ") else f"At {label[:-2]} °C: {w}"
                        if any(w not in other.warnings for other in runs) else w
                        for w in run.warnings]
    order = {signal.base: i for i, signal in enumerate(result.signals)}
    for run in runs[1:]:
        result.signals += run.signals
        result.elapsed += run.elapsed
        result.points += run.points
        result.rises.update(run.rises)
        result.warnings += [w for w in run.warnings if w not in result.warnings]
    result.signals.sort(key=lambda s: order.get(s.base, len(order)))
    return result


def _transient(sim: NgSpice, work: Translated, temperature: float, chosen: heat.Settings,
               own: dict[str, float], progress: Callable[[float], None]) -> Result:
    thermal = {p.name: data for p in work.powers
               if p.model and p.model.lower() not in work.own_models
               and (data := heat.thermal(p.name, p.model, chosen))}
    warnings: list[str] = []
    rises: dict[str, float] = {}
    before: dict[str, float] = {}
    elapsed, uic = 0.0, False
    # With self-heating, the loss changes the temperature, and this the loss, until both fit.
    for turn in range(HEATING_TURNS if chosen.heating else 1):
        def report(t: float, turn: int = turn) -> None:
            share = min(1.0, t / work.tstop)
            progress(1 - 0.5 ** turn * (1 - share / 2) if chosen.heating else share)
        warmer = {name: t - temperature for name, t in own.items()}
        for name, rise in rises.items():
            warmer[name.lower()] = warmer.get(name.lower(), 0.0) + rise
        text = work.at(temperature, warmer)
        options = {"stop": work.tstop, "watches": work.watches, "progress": report,
                   "tolerance": min(1e-9, max(1e-12, work.tstop * 1e-7))}
        started = time.perf_counter()
        try:
            if uic:
                text = text.replace(work.tran, work.tran + " uic")
            sim.simulate(text, **options)
        except NgSpiceError as exc:
            if rises and "Timestep too small" in str(exc):
                hottest = max(rises, key=rises.get)     # its model does not work that hot
                rises[hottest] = 2 * heat.RUNAWAY
                break
            # An oscillator has no operating point to start from.
            if work.uic or uic or "event-driven solution alternations" not in str(exc):
                raise
            sim.simulate(text.replace(work.tran, work.tran + " uic"), **options)
            uic = True
            warnings.append("The circuit has no stable operating point (an oscillator?). The "
                            "simulation started with all capacitors and coils at zero, as with "
                            "'uic' in the .tran line.")
        elapsed += time.perf_counter() - started
        result = Result(temperature=temperature, thermal=thermal)
        _collect(sim, work.names, result, work.hidden)
        _add_powers(sim, work.powers, result)
        if not chosen.heating:
            break
        before, rises = rises, {}
        for power in work.powers:
            if power.name in thermal and power.name[0] in "qQmMdDjJ":
                watts = heat.mean(result["P(" + power.name + ")"].t, result["P(" + power.name + ")"].y)
                rises[power.name] = thermal[power.name].rise(
                    max(0.0, watts), own.get(power.name.lower(), temperature))
        if max(rises.values(), default=0.0) > heat.RUNAWAY:
            break
        if all(abs(rise - before.get(name, 0.0)) < 0.5 for name, rise in rises.items()):
            break
    else:
        if chosen.heating:
            warnings.append("The temperatures of the parts did not settle. They are only rough.")
    if max(rises.values(), default=0.0) > heat.RUNAWAY:
        warnings.append(f"{max(rises, key=rises.get)} gets hotter and hotter (thermal runaway), or has "
                        "far too much power. The signals are those before the last step of heating.")
        rises = before
    result.rises = {("", name): rise for name, rise in rises.items()}
    result.elapsed = elapsed
    result.warnings = warnings + _warnings(sim) + result.warnings
    return result


HEATING_TURNS = 12


def _add_powers(sim: NgSpice, powers: list[heat.Power], result: Result) -> None:
    """The power that goes into each part, as signals P(R1). A source gives power: below zero."""
    known = {name.lower() for name in sim.vector_names()}
    count = len(sim.vector("time"))

    def volts(net: str) -> np.ndarray | float | None:
        net = net.lower()
        if net in ("0", "gnd"):
            return 0.0
        return sim.vector(net).real if net in known else None

    for power in powers:
        ref = volts(power.ref)
        total = np.zeros(count)
        for net, currents in power.pins:
            one = volts(net)
            name = next((c for c in currents if c in known), None)
            if one is None or ref is None or name is None:
                break
            amps = sim.vector(name).real
            if len(amps) != count:
                break
            if power.series or power.parallel:
                total += power.series * amps * amps
                if power.parallel:
                    total += (one - ref) ** 2 / power.parallel
            else:
                total += (one - ref) * amps
        else:
            t = next(s.t for s in result.signals if s.kind != "logic")
            result.signals.append(Signal(f"P({power.name})", "power", t, total))
    order = {"voltage": 0, "current": 1, "power": 2, "logic": 3}
    result.signals.sort(key=lambda s: order[s.kind])


def _warnings(sim: NgSpice) -> list[str]:
    return [m.removeprefix("stderr").strip() for m in sim.messages
            if m.lower().startswith("stderr warning")
            # what the models of manufacturers have for other simulators
            and "Model issue on line" not in m and "junction potential" not in m
            and "gmin stepping" not in m]                   # it found another way


def _sweep(sim: NgSpice, work: Translated, temperature: float, own: dict[str, float]) -> Result:
    """An AC analysis."""
    started = time.perf_counter()
    sim.simulate(work.at(temperature, {name: t - temperature for name, t in own.items()}), stop=1e30)
    result = Result(elapsed=time.perf_counter() - started, warnings=_warnings(sim), ac=True,
                    temperature=temperature)
    _collect(sim, work.names, result, work.hidden)
    if not any(np.any(s.y) for s in result.signals):
        result.warnings.append("Everything is zero: no source has an AC value. Give one to the "
                               "source at the input, such as AC 1.")
    if work.watches:
        result.warnings.append("Logic parts hold their level in an AC analysis: no signal passes "
                               "through them.")
    return result


def _shown(name: str, names: dict[str, str]) -> str:
    """A name as written in the netlist, also for nets in subcircuits (x1.net)."""
    return ".".join(names.get(part, part) for part in name.split("."))


def _collect(sim: NgSpice, names: dict[str, str], result: Result, hidden: set[str]) -> None:
    axis = "frequency" if result.ac else "time"
    t = sim.vector(axis).real
    if not len(t):
        raise NgSpiceError("the simulation gave no data")
    result.tstart, result.tstop, result.points = float(t[0]), float(t[-1]), len(t)
    # parts that are simulated as several: their current is the one of all together
    totals = {name.lower()[len(TOTAL):].removesuffix("#branch")
              for name in sim.vector_names() if name.lower().startswith(TOTAL)}
    for name in sim.vector_names():
        low = name.lower()
        shown = "I"
        if hidden and hidden & set(low.split(".")[:-1]):
            continue
        if low.startswith(TOTAL):
            low = low.removeprefix(TOTAL)
            shown = CURRENTS.get(low[0], ("", "I"))[1]
        elif low.removesuffix("#branch").removeprefix("@").split("[")[0] in totals:
            continue
        if low == axis or PREFIX in low or "#" in low.removesuffix("#branch"):     # inside a part
            continue
        y = sim.vector(name)
        if len(y) != len(t):
            continue
        if low.endswith("#branch"):
            part = low.removesuffix("#branch")
            result.signals.append(Signal(f"{shown}({_shown(part, names)})", "current", t, y))
        elif match := re.fullmatch(r"@(\w[^\[]*)\[(\w+)\]", low):
            part, quantity = match.groups()
            if part[0] in CURRENTS and quantity == CURRENTS[part[0]][0]:
                shown = f"{CURRENTS[part[0]][1]}({_shown(part, names)})"
                result.signals.append(Signal(shown, "current", t, y))
        else:
            result.signals.append(Signal(f"V({_shown(low, names)})", "voltage", t, y))
    for name in () if result.ac else sim.event_names():
        if PREFIX in name.lower():
            continue
        te, level = sim.event(name)
        shown = _shown(name.lower(), names)
        result.signals.append(_logic_signal(shown, te, level, result))
    order = {"voltage": 0, "current": 1, "logic": 2}
    result.signals.sort(key=lambda s: (order[s.kind], s.name.lower()))


def _logic_signal(name: str, t: np.ndarray, level: np.ndarray, result: Result) -> Signal:
    # keep the last level of every time, and the level that holds at the start
    if len(t):
        last = np.r_[t[1:] > t[:-1], True]
        t, level = t[last], level[last]
        first = max(0, int(np.searchsorted(t, result.tstart, side="right")) - 1)
        t, level = np.maximum(t[first:], result.tstart), level[first:]
    unknown = np.isnan(level)
    ends = np.r_[t[1:], result.tstop] if len(t) else t
    if np.any(unknown & (ends > t)):
        first = float(t[np.flatnonzero(unknown & (ends > t))[0]])
        result.warnings.append(f"The logic net {name} has an unknown level (U) from "
                               f"{first:.4g} s. A loop of gates needs a flip-flop with a start "
                               "level, or a reset.")
    return Signal(name, "logic", t, level)


# -- in its own process ------------------------------------------------------
def _work(pipe, netlist: str, folder: str | None) -> None:
    last = 0.0

    def progress(value: float) -> None:
        nonlocal last
        now = time.perf_counter()
        if now - last > 0.05:
            last = now
            pipe.send(("progress", value))

    try:
        if folder:
            os.chdir(folder)        # .include and .lib are relative to the netlist
        pipe.send(("done", simulate(netlist, progress)))
    except (NetlistError, NgSpiceError, OSError) as exc:
        pipe.send(("error", str(exc)))
    except Exception as exc:
        pipe.send(("error", f"Internal error: {exc!r}"))
    finally:
        pipe.close()


class SimulationProcess:
    """A simulation in its own process: it can always be stopped, and a crash of
    ngspice cannot take the program down."""

    def __init__(self, netlist: str, folder: str | None = None) -> None:
        context = multiprocessing.get_context("spawn")
        self._pipe, child = context.Pipe(duplex=False)
        self._process = context.Process(target=_work, args=(child, netlist, folder), daemon=True)
        self._process.start()
        child.close()

    def poll(self) -> tuple[str, object] | None:
        """The next message, if any: ("progress", 0..1), ("done", Result) or ("error", text)."""
        try:
            if self._pipe.poll():
                return self._pipe.recv()
        except (EOFError, OSError):
            self._process.join(1)
            return "error", (f"The simulation process ended unexpectedly "
                             f"(exit code {self._process.exitcode}).")
        return None

    def stop(self) -> None:
        if self._process.is_alive():
            self._process.kill()
        self._process.join(5)
        self._pipe.close()
