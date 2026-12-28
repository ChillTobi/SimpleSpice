"""Minimal ctypes binding to the ngspice shared library (sharedspice API).

The library is located in this order:

1. The path in the environment variable ``SIMPLESPICE_NGSPICE`` (a file, or a
   directory containing the library).
2. The platform's default library names (``libngspice.so`` on Linux,
   ``ngspice.dll`` / ``spice64.dll`` on Windows) via the system search path.

ngspice keeps global state, so all calls go through one process-wide instance
protected by a lock.
"""

from __future__ import annotations

import ctypes
import os
import re
import sys
import threading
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
from pathlib import Path

ENV_VAR = "SIMPLESPICE_NGSPICE"


class NgSpiceError(RuntimeError):
    """Raised when the ngspice library is missing or a simulation fails."""


class _VectorInfo(Structure):
    # Mirrors struct vector_info in sharedspice.h.
    _fields_ = [
        ("v_name", c_char_p),
        ("v_type", c_int),
        ("v_flags", c_short),
        ("v_realdata", POINTER(c_double)),
        ("v_compdata", c_void_p),
        ("v_length", c_int),
    ]


_SendCharType = CFUNCTYPE(c_int, c_char_p, c_int, c_void_p)
_ControlledExitType = CFUNCTYPE(c_int, c_int, c_bool, c_bool, c_int, c_void_p)

# ngspice reports many problems only as text while its functions return 0. In
# particular it drops malformed parts ("... ignored!") and simulates the rest,
# which would give plausible but wrong results.
_PROBLEM = re.compile(r"^stderr\s+(?:(?:fatal\s+)?error\b|.*\bignored!)", re.IGNORECASE)


def _candidate_paths() -> list[str]:
    """Return candidate library paths or names, most specific first.

    If ``SIMPLESPICE_NGSPICE`` is set, only that location is tried, so a wrong
    path fails loudly instead of silently using another ngspice installation.
    """
    override = os.environ.get(ENV_VAR)
    if override:
        path = Path(override)
        if path.is_dir():
            names = (
                ["ngspice.dll", "spice64.dll"]
                if sys.platform == "win32"
                else ["libngspice.so.0", "libngspice.so"]
            )
            return [str(path / name) for name in names]
        return [str(path)]

    candidates: list[str] = []
    if sys.platform == "win32":
        candidates.extend(["ngspice.dll", "spice64.dll"])
    elif sys.platform == "darwin":
        candidates.extend(["libngspice.dylib", "libngspice.0.dylib"])
    else:
        candidates.extend(["libngspice.so.0", "libngspice.so"])
    return candidates


def _load_library() -> CDLL:
    errors: list[str] = []
    override = os.environ.get(ENV_VAR)
    if sys.platform == "win32" and override:
        # Let Windows find the DLL's own dependencies next to it.
        folder = Path(override)
        folder = folder if folder.is_dir() else folder.parent
        if folder.is_dir():
            os.add_dll_directory(str(folder))
    for candidate in _candidate_paths():
        try:
            return CDLL(candidate)
        except OSError as exc:
            errors.append(f"{candidate}: {exc}")
    raise NgSpiceError(
        "Could not load the ngspice shared library. Install ngspice or set "
        f"{ENV_VAR} to its path.\n" + "\n".join(errors)
    )


class NgSpice:
    """Process-wide handle to the ngspice shared library."""

    _instance: NgSpice | None = None
    _instance_lock = threading.Lock()

    def __init__(self) -> None:
        self._lib = _load_library()
        self._lock = threading.RLock()
        self._messages: list[str] = []

        self._lib.ngSpice_Init.argtypes = [
            _SendCharType, c_void_p, _ControlledExitType,
            c_void_p, c_void_p, c_void_p, c_void_p,
        ]
        self._lib.ngSpice_Init.restype = c_int
        self._lib.ngSpice_Command.argtypes = [c_char_p]
        self._lib.ngSpice_Command.restype = c_int
        self._lib.ngSpice_Circ.argtypes = [POINTER(c_char_p)]
        self._lib.ngSpice_Circ.restype = c_int
        self._lib.ngGet_Vec_Info.argtypes = [c_char_p]
        self._lib.ngGet_Vec_Info.restype = POINTER(_VectorInfo)

        self._exited = False

        # Keep references to the callbacks so they are not garbage collected.
        self._send_char = _SendCharType(self._on_message)
        self._controlled_exit = _ControlledExitType(self._on_exit)
        rc = self._lib.ngSpice_Init(
            self._send_char, None, self._controlled_exit, None, None, None, None
        )
        if rc != 0:
            raise NgSpiceError(f"ngSpice_Init failed with code {rc}")

    @classmethod
    def get(cls) -> NgSpice:
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def _on_message(self, text: bytes | None, _stream: int, _user: int | None) -> int:
        if text:
            self._messages.append(text.decode("utf-8", errors="replace").rstrip())
        return 0

    def _on_exit(self, _status: int, _now: bool, _quit: bool, _id: int, _user: int | None) -> int:
        # ngspice hit a fatal error; the library must not be used afterwards.
        self._exited = True
        return 0

    def _check(self, rc: int, what: str) -> None:
        if rc != 0 or self._exited or any(_PROBLEM.match(m) for m in self._messages):
            raise NgSpiceError(self._error_text(what))

    def run(self, netlist: str, vectors: list[str]) -> dict[str, list[float]]:
        """Simulate ``netlist`` (must contain analysis cards and ``.end``).

        Returns the requested vectors, e.g. ``["time", "v(out)"]``, as lists of
        floats. Raises ``NgSpiceError`` if the circuit or the run fails.
        """
        lines = [line.encode("utf-8") for line in netlist.splitlines()]
        with self._lock:
            if self._exited:
                raise NgSpiceError("ngspice stopped after a fatal error; restart the program")
            self._lib.ngSpice_Command(b"destroy all")
            self._messages.clear()
            circ = (c_char_p * (len(lines) + 1))(*lines, None)
            # Check before running: after a rejected netlist, "run" could act on
            # the previous circuit.
            self._check(self._lib.ngSpice_Circ(circ), "netlist rejected")
            self._check(self._lib.ngSpice_Command(b"run"), "simulation failed")
            result: dict[str, list[float]] = {}
            for name in vectors:
                info_ptr = self._lib.ngGet_Vec_Info(name.encode("utf-8"))
                if not info_ptr:
                    raise NgSpiceError(self._error_text(f"no such vector {name!r}"))
                info = info_ptr.contents
                if not info.v_realdata:
                    raise NgSpiceError(self._error_text(f"no data for vector {name!r}"))
                result[name] = [info.v_realdata[i] for i in range(info.v_length)]
            self._lib.ngSpice_Command(b"destroy all")
            return result

    def _error_text(self, what: str) -> str:
        detail = "\n".join(m for m in self._messages if m)
        return f"{what}" + (f":\n{detail}" if detail else "")


def is_available() -> bool:
    """True if the ngspice shared library can be loaded."""
    try:
        NgSpice.get()
    except NgSpiceError:
        return False
    return True
