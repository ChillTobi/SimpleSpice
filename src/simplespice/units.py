"""Values as text: 1234.5, "V" -> "1.235 kV".

Copied from SimpleLog (simplelog_core.py, commit ef208a2),
Copyright (C) the SimpleLog authors, GPL-3.0. Changes: femto,
and nanosecond labels.
"""

import math

import numpy as np

_PREFIXES = [(1e9, "G"), (1e6, "M"), (1e3, "k"), (1.0, ""), (1e-3, "m"), (1e-6, "µ"),
             (1e-9, "n"), (1e-12, "p"), (1e-15, "f")]


def si(value, unit="", digits=4):
    """1234.5, 'V' -> '1.235 kV'."""
    if value is None or not np.isfinite(value):
        return "—"
    a = abs(value)
    if a == 0:
        return f"0 {unit}".strip()
    for f, p in _PREFIXES:
        if a >= f * 0.9995:
            return f"{value / f:.{digits}g} {p}{unit}".strip()
    return f"{value:.{digits}g} {unit}".strip()


def _decimals(step):
    return max(0, -int(math.floor(math.log10(step) + 1e-9)))


def time_formatter(t_ref, step):
    """Label function for a time axis whose values reach t_ref (s) with grid step step (s)."""
    if step >= 1 and t_ref >= 60:
        def hms(t):
            s = int(round(t))
            sign = "-" if s < 0 else ""
            s = abs(s)
            return f"{sign}{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}"
        return hms
    if t_ref >= 1 or step >= 0.1:
        d = _decimals(step)
        return lambda t: f"{t:.{d}f} s"
    if t_ref >= 1e-3 or step >= 1e-4:
        d = _decimals(step * 1e3)
        return lambda t: f"{t * 1e3:.{d}f} ms"
    if t_ref >= 1e-6 or step >= 1e-7:
        d = _decimals(step * 1e6)
        return lambda t: f"{t * 1e6:.{d}f} µs"
    d = _decimals(step * 1e9)
    return lambda t: f"{t * 1e9:.{d}f} ns"


def fmt_span(sec):
    """10 ms, 2 s, 5 min … for time/div (3 digits: a selection zoom is not a round step)."""
    if sec >= 3600 * 0.9995:
        return f"{sec / 3600:.3g} h"
    if sec >= 60 * 0.9995:
        return f"{sec / 60:.3g} min"
    return si(sec, "s", 3)
