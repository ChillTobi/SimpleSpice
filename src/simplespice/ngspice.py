"""ctypes binding to the ngspice shared library (sharedspice API).

The library is located in this order:

1. The path in the environment variable ``SIMPLESPICE_NGSPICE`` (a file, or a
   directory containing the library). If it is set, nothing else is tried.
2. The copy shipped with SimpleSpice (``simplespice/_ngspice``).
3. The system's library search path.

ngspice keeps global state, so all calls go through one process-wide instance
protected by a lock.
"""

from __future__ import annotations

import bisect
import ctypes
import math
import os
import re
import sys
import threading
from collections.abc import Callable, Iterable
from ctypes import (
    CDLL,
    CFUNCTYPE,
    POINTER,
    Structure,
    c_bool,
    c_char_p,
    c_double,
    c_int,
    c_short,
    c_void_p,
)
from dataclasses import dataclass
from pathlib import Path

import numpy as np

# In a netlist: a model that is written for PSpice, see library/modelfile.py.
PSPICE = "*@model file for PSpice"
ENV_VAR = "SIMPLESPICE_NGSPICE"
BUNDLED = Path(__file__).with_name("_ngspice")

# XSPICE code models: the logic parts and the bridges between logic and analog.
CODE_MODELS = ("analog.cm", "digital.cm", "xtradev.cm", "xtraevt.cm", "table.cm",
               "spice2poly.cm")

VF_REAL = 1
VF_COMPLEX = 2


def _plain(name: str) -> str:
    """The name of a net. ngspice writes those that begin with a digit as V(12v)."""
    return name[2:-1] if name[:2] in ("V(", "v(") and name.endswith(")") else name


class NgSpiceError(RuntimeError):
    """Raised when the ngspice library is missing or a simulation fails."""


class _VectorInfo(Structure):
    _fields_ = [
        ("v_name", c_char_p),
        ("v_type", c_int),
        ("v_flags", c_short),
        ("v_realdata", POINTER(c_double)),
        ("v_compdata", c_void_p),
        ("v_length", c_int),
    ]


class _VecValues(Structure):
    _fields_ = [
        ("name", c_char_p),
        ("creal", c_double),
        ("cimag", c_double),
        ("is_scale", c_bool),
        ("is_complex", c_bool),
    ]


class _VecValuesAll(Structure):
    _fields_ = [
        ("veccount", c_int),
        ("vecindex", c_int),
        ("vecsa", POINTER(POINTER(_VecValues))),
    ]


class _EvtData(Structure):
    _fields_ = [("dcop", c_int), ("step", c_double), ("node_value", c_char_p)]


class _EvtSharedData(Structure):
    _fields_ = [("evt_dect", POINTER(POINTER(_EvtData))), ("num_steps", c_int)]


_SendChar = CFUNCTYPE(c_int, c_char_p, c_int, c_void_p)
_ControlledExit = CFUNCTYPE(c_int, c_int, c_bool, c_bool, c_int, c_void_p)
_SendData = CFUNCTYPE(c_int, POINTER(_VecValuesAll), c_int, c_int, c_void_p)
_SendInitData = CFUNCTYPE(c_int, c_void_p, c_int, c_void_p)
_GetSyncData = CFUNCTYPE(
    c_int, c_double, POINTER(c_double), c_double, c_int, c_int, c_int, c_void_p
)

# ngspice reports many problems only as text while its functions return 0. In
# particular it drops malformed parts ("... ignored!") and simulates the rest,
# which would give plausible but wrong results.
_PROBLEM = re.compile(
    r"^stderr\s+(?:(?:fatal\s+)?error\b|.*\bignored!|.*\bsimulation\(s\) aborted)", re.IGNORECASE
)


def _library_names() -> list[str]:
    if sys.platform == "win32":
        return ["ngspice.dll", "spice64.dll"]
    if sys.platform == "darwin":
        return ["libngspice.dylib", "libngspice.0.dylib"]
    return ["libngspice.so.0", "libngspice.so"]


def _candidate_paths() -> list[str]:
    """Candidate library paths or names, most specific first.

    If ``SIMPLESPICE_NGSPICE`` is set, only that location is tried, so a wrong
    path fails loudly instead of silently using another ngspice installation.
    """
    override = os.environ.get(ENV_VAR)
    if override:
        path = Path(override)
        if path.is_dir():
            return [str(path / name) for name in _library_names()]
        return [str(path)]
    bundled = [str(BUNDLED / n) for n in _library_names() if (BUNDLED / n).exists()]
    return bundled + _library_names()


def _load_library() -> tuple[CDLL, str]:
    errors: list[str] = []
    for candidate in _candidate_paths():
        folder = Path(candidate).parent
        if sys.platform == "win32" and folder.is_absolute() and folder.is_dir():
            # Let Windows find the DLL's own dependencies next to it.
            os.add_dll_directory(str(folder))
        try:
            return CDLL(candidate), candidate
        except OSError as exc:
            errors.append(f"{candidate}: {exc}")
    raise NgSpiceError(
        "Could not load the ngspice shared library. Install ngspice or set "
        f"{ENV_VAR} to its path.\n" + "\n".join(errors)
    )


def _code_model_folder(library: str) -> Path | None:
    """The folder with ngspice's .cm files that belong to the loaded library."""
    folders = []
    path = Path(library)
    if path.is_absolute():
        # Next to the library, or as in ngspice's Windows package
        # (Spice64_dll/dll-vs/ngspice.dll and Spice64_dll/lib/ngspice/*.cm).
        folders += [path.parent, path.parent / "ngspice", path.parent.parent / "lib" / "ngspice"]
    if sys.platform != "win32":
        folders += sorted(Path("/usr/lib").glob("*/ngspice"))
        folders += [Path("/usr/lib/ngspice"), Path("/usr/lib64/ngspice"),
                    Path("/usr/local/lib/ngspice")]
    return next((f for f in folders if (f / "digital.cm").exists()), None)


@dataclass(frozen=True)
class Watch:
    """A node whose crossing of one of the levels switches a logic input."""

    node: str
    levels: tuple[float, ...]


class _StepControl:
    """Shortens the time steps so that they land on threshold crossings.

    XSPICE notices a crossing only at the end of the time step in which it
    happened. After every accepted time point this extrapolates the watched
    nodes and limits the next step to just before the expected crossing, and
    the step after a crossing.
    """

    # Close in on the crossing by this share of the predicted distance.
    APPROACH = 0.9

    def __init__(self, watches: Iterable[Watch], tolerance: float) -> None:
        self.tolerance = tolerance
        self._watches = list(watches)
        self._nodes: np.ndarray | None = None
        self._levels = np.empty(0)
        self._time_index = -1
        self._last: tuple[float, np.ndarray] | None = None
        self._prev: tuple[float, np.ndarray] | None = None

    def accept(self, values: _VecValuesAll) -> None:
        """A time point was accepted by ngspice."""
        vecs = values.vecsa
        if self._nodes is None:
            names = [_plain(vecs[k].contents.name.decode("utf-8", "replace").lower())
                     for k in range(values.veccount)]
            nodes, levels = [], []
            for watch in self._watches:
                # inside a subcircuit, ngspice prefixes the instance: x1.node
                suffix = "." + watch.node
                for k, name in enumerate(names):
                    if name == watch.node or name.endswith(suffix):
                        nodes += [k] * len(watch.levels)
                        levels += watch.levels
            self._nodes = np.array(nodes, dtype=int)
            self._levels = np.array(levels, dtype=float)
            self._time_index = names.index("time") if "time" in names else -1
        if self._time_index < 0 or not len(self._nodes):
            return
        t = vecs[self._time_index].contents.creal
        v = np.array([vecs[int(k)].contents.creal for k in self._nodes])
        if self._last is not None and t <= self._last[0]:
            self._last = None           # a new analysis started
        self._prev, self._last = self._last, (t, v)

    def limit(self, delta: float) -> float:
        """The next time step: delta, or less if a crossing is expected."""
        if self._prev is None or self._last is None:
            return delta
        (t0, v0), (t1, v1) = self._prev, self._last
        if np.any((v0 < self._levels) != (v1 < self._levels)):
            # Just crossed, perhaps by a jump that nothing announced. The outputs
            # react during the next step, so keep it short.
            return min(delta, self.tolerance)
        slope = (v1 - v0) / (t1 - t0)
        with np.errstate(divide="ignore", invalid="ignore"):
            ahead = (self._levels - v1) / slope
        ahead = ahead[np.isfinite(ahead) & (ahead > 0)]
        if not len(ahead):
            return delta
        distance = float(ahead.min())
        if distance > 2 * delta:        # a curved signal may arrive early
            return delta
        if distance > 10 * self.tolerance:
            distance *= self.APPROACH
        else:
            distance = self.tolerance
        return min(delta, distance)


class _Corners:
    """Ends time steps at the corners of the PULSE and PWL sources.

    ngspice looks for the next corner of a source only when a step ended exactly on
    the one before. In long simulations rounding prevents that, and version 42 then
    leaves out whole pulses that are shorter than its steps.
    """

    def __init__(self, pulses: list[np.ndarray], tables: list[np.ndarray], step: float,
                 stop: float) -> None:
        self._sources = []
        self._times = sorted({float(t) for table in tables for t in table[::2]})
        for values in pulses:
            delay, rise, fall, width, period, count = (
                float(values[k]) if len(values) > k else 0.0 for k in range(2, 8))
            rise, fall = rise if rise > 0 else step, fall if fall > 0 else step
            if len(values) < 6:
                width = stop
            if period <= 0:
                period = stop + rise + width + fall     # once
            corners = [c for c in (rise, rise + width, rise + width + fall) if c < period]
            near = 1e-4 * min(rise, fall)
            self._sources.append((delay, period, [*corners, period],
                                  delay + count * period if count > 0 else math.inf, near))
        self._near = max((near for *_, near in self._sources), default=0.0)
        self._last, self._next, self._known = -1.0, 0.0, 0.0

    def limit(self, time: float, delta: float) -> float:
        if time < self._last or time >= self._known:
            self._next = self._after(time)
            # up to here the next corner stays the same one
            self._known = self._next - max(1e-15, 16 * math.ulp(self._next), self._near)
        self._last = time
        if self._next <= time or self._next == math.inf:
            return delta
        # A few rounding digits too far: ngspice cuts that to the corner. A step that ends
        # exactly there it takes for one that ends shortly before it, and halves it, again
        # and again, until version 47 gives up with "timestep too small".
        return min(delta, self._next + 64 * math.ulp(self._next) - time)

    def _after(self, time: float) -> float:
        """The next corner that is not already reached."""
        found = math.inf
        for delay, period, corners, end, near in self._sources:
            near = max(near, 16 * math.ulp(time))
            if time >= end:
                continue
            if time < delay - near:
                found = min(found, delay)
                continue
            start = delay + period * math.floor((time - delay + near) / period)
            found = min(found, next((start + c for c in corners if start + c > time + near),
                                    start + period + corners[0]))
        k = bisect.bisect_right(self._times, time + max(1e-15, 16 * math.ulp(time)))
        return min(found, self._times[k]) if k < len(self._times) else found


def _corner_sources(netlist: str) -> list[tuple[str, str]]:
    """All PULSE and PWL sources with ngspice's names, also those in subcircuits: v1, v.x1.vs."""
    scopes: dict[str, tuple[list[tuple[str, str]], list[tuple[str, str]]]] = {"": ([], [])}
    stack = [""]
    for line in netlist.lower().replace("\n+", " ").splitlines()[1:]:
        words = line.replace("(", " ( ").split()
        if not words:
            continue
        if words[0] == ".subckt" and len(words) > 1:
            stack.append(words[1])
            scopes[words[1]] = ([], [])
        elif words[0] == ".ends" and len(stack) > 1:
            stack.pop()
        elif words[0][0] in "vi" and (kind := next((w for w in words[3:] if w in ("pulse", "pwl")), "")):
            scopes[stack[-1]][0].append((words[0], kind))
        elif words[0][0] == "x":
            plain = [w for w in line.split("=")[0].split() if w != "params:"]
            scopes[stack[-1]][1].append((words[0], plain[-2] if "=" in line else plain[-1]))
    found: list[tuple[str, str]] = []

    def walk(scope: str, path: str, depth: int) -> None:
        sources, parts = scopes.get(scope, ([], []))
        found.extend((f"{name[0]}.{path}{name}" if path else name, kind) for name, kind in sources)
        if depth < 20:
            for name, model in parts:
                walk(model, f"{path}{name}.", depth + 1)
    walk("", "", 0)
    return found


class NgSpice:
    """Process-wide handle to the ngspice shared library."""

    _instance: NgSpice | None = None
    _instance_lock = threading.Lock()

    def __init__(self) -> None:
        self._lib, self.library = _load_library()
        self._lock = threading.RLock()
        self._messages: list[str] = []
        self._exited = False
        self._control: _StepControl | None = None
        self._corners: _Corners | None = None
        self._progress: Callable[[float], None] | None = None
        self._callback_error: BaseException | None = None
        self._stop = 1e30

        lib = self._lib
        lib.ngSpice_Init.argtypes = [
            _SendChar, c_void_p, _ControlledExit, _SendData, _SendInitData, c_void_p, c_void_p,
        ]
        lib.ngSpice_Init_Sync.argtypes = [c_void_p, c_void_p, _GetSyncData, POINTER(c_int), c_void_p]
        lib.ngSpice_Command.argtypes = [c_char_p]
        lib.ngSpice_Circ.argtypes = [POINTER(c_char_p)]
        lib.ngGet_Vec_Info.argtypes = [c_char_p]
        lib.ngGet_Vec_Info.restype = POINTER(_VectorInfo)
        lib.ngSpice_CurPlot.restype = c_char_p
        lib.ngSpice_AllVecs.argtypes = [c_char_p]
        lib.ngSpice_AllVecs.restype = POINTER(c_char_p)
        lib.ngSpice_AllEvtNodes.restype = POINTER(c_char_p)
        lib.ngGet_Evt_NodeInfo.argtypes = [c_char_p]
        lib.ngGet_Evt_NodeInfo.restype = POINTER(_EvtSharedData)

        # Keep references to the callbacks so they are not garbage collected.
        # ngspice turns live data off if any of the data callbacks is missing in
        # the first ngSpice_Init, so all of them are always given.
        self._callbacks = (
            _SendChar(self._on_message),
            _ControlledExit(self._on_exit),
            _SendData(self._on_data),
            _SendInitData(lambda *_: 0),
            _GetSyncData(self._on_sync),
        )
        on_message, on_exit, on_data, on_init, on_sync = self._callbacks
        rc = lib.ngSpice_Init(on_message, None, on_exit, on_data, on_init, None, None)
        if rc != 0:
            raise NgSpiceError(f"ngSpice_Init failed with code {rc}")
        self._ident = c_int(0)
        lib.ngSpice_Init_Sync(None, None, on_sync, ctypes.byref(self._ident), None)
        self.has_logic = self._load_code_models()

    @classmethod
    def get(cls) -> NgSpice:
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def _load_code_models(self) -> bool:
        folder = _code_model_folder(self.library)
        if folder is None:
            return False
        self._messages.clear()
        # ngspice does not accept paths with spaces here, quoted or not, so load
        # the files relative to their folder. On Windows it takes "./x" relative to
        # the running .exe; with a drive ("D:./x") Windows uses the current folder.
        drive = folder.resolve().drive if sys.platform == "win32" else ""
        before = os.getcwd()
        os.chdir(folder)
        try:
            for name in CODE_MODELS:
                if (folder / name).exists():
                    self._command(f"codemodel {drive}./{name}")
        finally:
            os.chdir(before)
        failed = [m for m in self._messages if _PROBLEM.match(m)]
        if failed:
            raise NgSpiceError(self._error_text(f"could not load the logic models from {folder}"))
        return True

    # -- callbacks ----------------------------------------------------------
    def _on_message(self, text: bytes | None, _id: int, _user: int | None) -> int:
        if text:
            self._messages.append(text.decode("utf-8", errors="replace").rstrip())
        return 0

    def _on_exit(self, _status: int, _now: bool, _quit: bool, _id: int, _user: int | None) -> int:
        # ngspice hit a fatal error; the library must not be used afterwards.
        self._exited = True
        return 0

    def _on_data(self, values, _count: int, _id: int, _user: int | None) -> int:
        # An exception cannot pass through ngspice, so keep it for run().
        try:
            if self._control is not None:
                self._control.accept(values.contents)
        except Exception as exc:
            self._callback_error, self._control = exc, None
        return 0

    def _on_sync(self, time: float, delta, _old: float, redo: int, _id: int, _where: int,
                 _user: int | None) -> int:
        try:
            if self._control is not None and not redo:
                delta[0] = self._control.limit(delta[0])
            if self._corners is not None:
                delta[0] = self._corners.limit(time, delta[0])
            # If the last step ends past ngspice's own stop time, even by one rounding
            # digit, ngspice shortens it by too much and then fails with "timestep
            # too small". It is satisfied anywhere within 100 digits (ulps) of the
            # stop time, so aim a little before it.
            end = self._stop - 16 * math.ulp(self._stop)
            if time < end < time + delta[0]:
                delta[0] = end - time
            if self._progress is not None:
                self._progress(time)
        except Exception as exc:
            self._callback_error, self._control = exc, None
        return 0

    # -- helpers ------------------------------------------------------------
    def _command(self, text: str) -> int:
        return self._lib.ngSpice_Command(text.encode("utf-8"))

    def _check(self, rc: int, what: str) -> None:
        if self._callback_error is not None:
            raise NgSpiceError(f"internal error: {self._callback_error!r}")
        if rc != 0 or self._exited or any(_PROBLEM.match(m) for m in self._messages):
            raise NgSpiceError(self._error_text(what))

    def _error_text(self, what: str) -> str:
        detail = "\n".join(re.sub(r"^std(err|out) ?", "", m) for m in self._messages
                           if m.startswith("stderr") and "Using SPARSE" not in m)
        return what + (f":\n{detail}" if detail.strip() else "")

    @staticmethod
    def _names(array) -> list[str]:
        names, i = [], 0
        while array and array[i]:
            names.append(array[i].decode("utf-8", "replace"))
            i += 1
        return names

    @property
    def messages(self) -> list[str]:
        """What ngspice printed during the last run."""
        return list(self._messages)

    # -- simulation ---------------------------------------------------------
    def simulate(self, netlist: str, stop: float, watches: Iterable[Watch] = (),
                 tolerance: float = 1e-9, progress: Callable[[float], None] | None = None) -> None:
        """Run ``netlist``, which must contain a ``.tran`` until ``stop`` and ``.end``.

        The results are then available from ``vector_names``, ``vector``,
        ``event_names`` and ``event``, until the next run.
        """
        lines = [line.encode("utf-8") for line in netlist.splitlines()]
        with self._lock:
            if self._exited:
                raise NgSpiceError("ngspice stopped after a fatal error; restart the program")
            self._command("destroy all")
            self._command("remcirc")
            pspice = PSPICE in netlist
            if pspice:                          # models of manufacturers need its functions
                self._command("set ngbehavior=psa")
            self._messages.clear()
            self._callback_error = None
            watches = list(watches)
            self._control = _StepControl(watches, tolerance) if watches else None
            self._progress = progress
            self._stop = stop
            try:
                circ = (c_char_p * (len(lines) + 1))(*lines, None)
                # Check before running: after a rejected netlist, "run" could
                # act on the previous circuit.
                self._check(self._lib.ngSpice_Circ(circ), "netlist rejected")
                self._corners = self._find_corners(netlist, stop)
                self._check(self._command("run"), "simulation failed")
            finally:
                self._control = self._progress = self._corners = None
                if pspice:
                    self._command("unset ngbehavior")

    def _find_corners(self, netlist: str, stop: float) -> _Corners | None:
        tran = re.search(r"^\.tran\s+(\S+)", netlist, re.I | re.M)
        found: dict[str, list[np.ndarray]] = {"pulse": [], "pwl": []}
        for name, kind in _corner_sources(netlist) if tran else []:
            try:
                found[kind].append(self.vector(f"@{name}[{kind}]"))
            except NgSpiceError:
                continue
        if not any(found.values()):
            return None
        try:
            step = float(tran[1])
        except ValueError:                      # with a unit: only for edges without a time
            step = stop / 1000
        return _Corners(found["pulse"], found["pwl"], step, stop)

    def vector_names(self) -> list[str]:
        return [_plain(n) for n in self._names(self._lib.ngSpice_AllVecs(self._lib.ngSpice_CurPlot()))]

    def vector(self, name: str) -> np.ndarray:
        """A copy of an analog result."""
        info_ptr = (self._lib.ngGet_Vec_Info(name.encode("utf-8"))
                    or self._lib.ngGet_Vec_Info(f"V({name})".encode()))
        if not info_ptr:
            raise NgSpiceError(f"no such vector {name!r}")
        info = info_ptr.contents
        if info.v_flags & VF_COMPLEX and info.v_compdata:
            data = ctypes.cast(info.v_compdata, POINTER(c_double))
            return np.ctypeslib.as_array(data, (info.v_length, 2)).copy().view(complex)[:, 0]
        if not info.v_realdata:
            raise NgSpiceError(f"no data for vector {name!r}")
        return np.ctypeslib.as_array(info.v_realdata, (info.v_length,)).copy()

    def event_names(self) -> list[str]:
        """The logic nets of the last run."""
        if not self.has_logic:
            return []
        return self._names(self._lib.ngSpice_AllEvtNodes())

    def event(self, name: str) -> tuple[np.ndarray, np.ndarray]:
        """(times, levels) of a logic net; the levels are 0, 1 or nan (unknown)."""
        ptr = self._lib.ngGet_Evt_NodeInfo(name.encode("utf-8"))
        if not ptr:
            raise NgSpiceError(f"no such logic net {name!r}")
        info = ptr.contents
        points = [info.evt_dect[i].contents for i in range(info.num_steps)]
        level = {b"0": 0.0, b"1": 1.0}
        return (np.array([p.step for p in points]),
                np.array([level.get((p.node_value or b"U")[:1], np.nan) for p in points]))

    def run(self, netlist: str, stop: float, vectors: list[str]) -> dict[str, np.ndarray]:
        """Simulate ``netlist`` and return the named vectors."""
        with self._lock:
            self.simulate(netlist, stop)
            return {name: self.vector(name) for name in vectors}


def is_available() -> bool:
    """True if the ngspice shared library can be loaded."""
    try:
        NgSpice.get()
    except NgSpiceError:
        return False
    return True
