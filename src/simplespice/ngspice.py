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
            names = [vecs[k].contents.name.decode("utf-8", "replace").lower()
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
                self._check(self._command("run"), "simulation failed")
            finally:
                self._control = self._progress = None
                if pspice:
                    self._command("unset ngbehavior")

    def vector_names(self) -> list[str]:
        return self._names(self._lib.ngSpice_AllVecs(self._lib.ngSpice_CurPlot()))

    def vector(self, name: str) -> np.ndarray:
        """A copy of an analog result."""
        info_ptr = self._lib.ngGet_Vec_Info(name.encode("utf-8"))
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
