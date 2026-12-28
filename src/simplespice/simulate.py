"""Runs a mixed-signal simulation and collects its signals."""

from __future__ import annotations

import multiprocessing
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from .logic import CURRENTS, PREFIX, TOTAL, NetlistError, Translated, translate
from .ngspice import NgSpice, NgSpiceError
from .supplies import check_supplies


@dataclass
class Signal:
    name: str                       # as shown: V(out), I(V1), or the name of a logic net
    kind: str                       # "voltage", "current" or "logic"
    t: np.ndarray                   # or the frequencies of an AC analysis
    y: np.ndarray                   # logic: 0, 1 or nan (unknown), held until the next time;
                                    # complex in an AC analysis

    @property
    def unit(self) -> str:
        return {"voltage": "V", "current": "A"}.get(self.kind, "")


@dataclass
class Result:
    signals: list[Signal] = field(default_factory=list)
    tstart: float = 0.0
    tstop: float = 0.0
    points: int = 0
    elapsed: float = 0.0
    warnings: list[str] = field(default_factory=list)
    ac: bool = False                # tstart and tstop are frequencies

    def __getitem__(self, name: str) -> Signal:
        for signal in self.signals:
            if signal.name.lower() == name.lower():
                return signal
        raise KeyError(name)


def simulate(netlist: str, progress: Callable[[float], None] | None = None) -> Result:
    """Simulate a netlist in LTspice's syntax. ``progress`` gets values from 0 to 1."""
    work = translate(netlist)
    if work.tstop is None and not work.ac:
        raise NetlistError("The netlist has no .tran or .ac line, so there is nothing to simulate.")
    sim = NgSpice.get()
    if work.watches and not sim.has_logic:
        raise NgSpiceError("ngspice's logic models (digital.cm) were not found. On Debian and "
                           "Ubuntu they are in the package 'ngspice'.")
    if work.ac:
        return _sweep(sim, work)
    report = None
    if progress is not None:
        def report(t: float) -> None:
            progress(min(1.0, t / work.tstop))
    started = time.perf_counter()
    options = {"stop": work.tstop, "watches": work.watches, "progress": report,
               "tolerance": min(1e-9, max(1e-12, work.tstop * 1e-7))}
    warnings = []
    try:
        sim.simulate(work.netlist, **options)
    except NgSpiceError as exc:
        # An oscillator has no operating point to start from.
        if work.uic or "event-driven solution alternations" not in str(exc):
            raise
        sim.simulate(work.netlist.replace(work.tran, work.tran + " uic"), **options)
        warnings.append("The circuit has no stable operating point (an oscillator?). The "
                        "simulation started with all capacitors and coils at zero, as with "
                        "'uic' in the .tran line.")
    result = Result(elapsed=time.perf_counter() - started)
    result.warnings = warnings + _warnings(sim)
    _collect(sim, work.names, result, work.hidden)
    result.warnings += check_supplies(netlist, result)
    return result


def _warnings(sim: NgSpice) -> list[str]:
    return [m.removeprefix("stderr").strip() for m in sim.messages
            if m.lower().startswith("stderr warning")
            # what the models of manufacturers have for other simulators
            and "Model issue on line" not in m and "junction potential" not in m
            and "gmin stepping" not in m]                   # it found another way


def _sweep(sim: NgSpice, work: Translated) -> Result:
    """An AC analysis."""
    started = time.perf_counter()
    sim.simulate(work.netlist, stop=1e30)
    result = Result(elapsed=time.perf_counter() - started, warnings=_warnings(sim), ac=True)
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
