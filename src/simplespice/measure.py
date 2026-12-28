"""Measurements on simulated signals.

find_edges is copied from SimpleLog (simplelog_measure.py, commit ef208a2),
Copyright (C) the SimpleLog authors, GPL-3.0.
"""

import numpy as np

# (key, label) in the order they are shown
QUANTITIES = (("min", "Min"), ("max", "Max"), ("pkpk", "Pk-pk"), ("mean", "Mean"),
              ("rms", "RMS"), ("freq", "Freq"), ("period", "Period"), ("duty", "Duty +"))
HYSTERESIS = 0.1                # of the peak-peak value, for the frequency


def find_edges(t, x, level, rising=True, hyst=0.0, state=None):
    """Crossings of level in the samples (t, x): (times, indices, state).

    An edge needs the signal below level - hyst first (armed), then at or above level
    (falling: mirrored), so noise around the level does not give extra edges. The time is
    interpolated between the two samples around the crossing; the index is that of the first
    sample at / beyond the level. state carries the armed flag and the last sample on to the
    next call (None: not armed)."""
    t = np.asarray(t, dtype=np.float64)
    x = np.asarray(x, dtype=np.float64)
    if not rising:
        x, level = -x, -level
    armed, pt, px = state if state is not None else (False, None, None)
    n = len(x)
    if n == 0:
        return np.empty(0), np.empty(0, np.int64), (armed, pt, px)
    s = np.zeros(n, np.int8)
    s[x < level - hyst] = -1
    s[x >= level] = 1
    s[~np.isfinite(x)] = 0
    nz = np.flatnonzero(s)
    seq = s[nz]
    prev = np.r_[np.int8(-1 if armed else 1), seq[:-1]]
    fire = nz[(seq == 1) & (prev == -1)]
    if len(seq):
        armed = bool(seq[-1] == -1)
    # interpolated crossing times: the sample before lies below the level
    x1, t1 = x[fire], t[fire]
    x0 = np.where(fire > 0, x[np.maximum(fire - 1, 0)], np.nan if px is None else px)
    t0 = np.where(fire > 0, t[np.maximum(fire - 1, 0)], np.nan if pt is None else pt)
    with np.errstate(invalid="ignore", divide="ignore"):
        frac = np.clip((level - x0) / (x1 - x0), 0.0, 1.0)
    times = np.where(np.isfinite(frac) & np.isfinite(t0), t0 + frac * (t1 - t0), t1)
    last = np.flatnonzero(np.isfinite(x))
    if len(last):
        pt, px = float(t[last[-1]]), float(x[last[-1]])
    return times, fire.astype(np.int64), (armed, pt, px)


def cut(t, y, t0, t1, held=False):
    """The part of a signal from t0 to t1, with a point at each end. held: every value
    is valid until the next time (logic), otherwise straight lines."""
    t0, t1 = max(t0, t[0]), (t1 if held else min(t1, t[-1]))
    if t1 <= t0:
        return np.empty(0), np.empty(0)
    if held:
        first = np.searchsorted(t, t0, side="right") - 1
        last = np.searchsorted(t, t1, side="left")
        return np.r_[t0, t[first + 1:last], t1], np.r_[y[first:last], y[last - 1]]
    inside = (t > t0) & (t < t1)
    ends = np.interp([t0, t1], t, y)
    return np.r_[t0, t[inside], t1], np.r_[ends[0], y[inside], ends[1]]


def compute(t, y, held=False):
    """{key: value} of a signal; nan where there is none. The time steps of a simulation
    differ, so mean and RMS are integrals over the time, not averages of the points."""
    out = dict.fromkeys((key for key, _ in QUANTITIES), float("nan"))
    if len(t) < 2 or not np.isfinite(y).all():
        return out
    dt, a, b = np.diff(t), y[:-1], (y[:-1] if held else y[1:])
    span = t[-1] - t[0]
    low, high = float(y.min()), float(y.max())
    out.update(min=low, max=high, pkpk=high - low, mean=float(dt @ (a + b)) / 2 / span,
               rms=float(np.sqrt(dt @ (a * a + a * b + b * b) / 3 / span)))
    if high <= low:
        return out
    middle, hyst = (low + high) / 2, HYSTERESIS * (high - low)
    if held:                    # the edges lie at the times themselves, not in between
        x = np.repeat(t, 2)[1:]
        y = np.repeat(y, 2)[:-1]
    else:
        x = t
    up = find_edges(x, y, middle, True, hyst)[0]
    down = find_edges(x, y, middle, False, hyst)[0]
    if len(up) > 1:
        out["period"] = float(up[-1] - up[0]) / (len(up) - 1)
        out["freq"] = 1 / out["period"]
        falls = down[(down > up[0]) & (down < up[-1])]
        if len(falls) == len(up) - 1:
            out["duty"] = float((falls - up[:-1]).sum() / (up[-1] - up[0]))
    return out
