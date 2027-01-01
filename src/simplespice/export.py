"""Writes signals to files: tables (CSV), sound (WAV), LTspice's .raw, and lists of points that
a voltage or current source can follow."""

from __future__ import annotations

import csv
import re
import time
import wave
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace

import numpy as np

from .simulate import Signal

MOST_ROWS = 5_000_000
MOST_VALUES = 50_000_000       # of a table
OVERSAMPLING = 8                # of a sound, before its lowpass


class ExportError(ValueError):
    """These signals cannot be written like that."""


@dataclass(frozen=True)
class Style:
    """How a table separates its columns, and how it writes numbers."""
    separator: str = ","
    decimal: str = "."
    encoding: str = "utf-8"


ENGLISH = Style()
GERMAN = Style(";", ",", "utf-8-sig")       # Excel needs the mark at the start for ° and Ω


def write_table(path: str, header: list[str], columns: Sequence, style: Style = ENGLISH) -> None:
    def text(value: float, digits: int = 10) -> str:
        return "U" if np.isnan(value) else f"{value:.{digits}g}".replace(".", style.decimal)

    with open(path, "w", newline="", encoding=style.encoding) as file:
        writer = csv.writer(file, delimiter=style.separator)
        writer.writerow(header)
        # a nanosecond late in a long simulation needs all digits of the time
        writer.writerows([text(first, 15), *map(text, row)] for first, *row in zip(*columns))


def held(signal: Signal, end: float) -> Signal:
    """A logic signal has no points behind its last edge, but it keeps its value to the end."""
    if signal.kind != "logic" or not len(signal.t) or signal.t[-1] >= end:
        return signal
    return replace(signal, t=np.r_[signal.t, end], y=np.r_[signal.y, signal.y[-1]])


def _at(signal: Signal, times: np.ndarray) -> np.ndarray:
    if signal.kind == "logic":          # holds its value until the next one
        return signal.y[np.maximum(np.searchsorted(signal.t, times, side="right") - 1, 0)]
    return np.interp(times, signal.t, signal.y)


def _times(signals: Iterable[Signal], start: float, end: float, step: float = 0.0) -> np.ndarray:
    """Every time of any of the signals, or one after each step."""
    if step > 0:
        count = (end - start) / step
        if count > MOST_ROWS:
            raise ExportError(f"This step gives {count:,.0f} rows, more than {MOST_ROWS:,}.")
        return start + step * np.arange(int(count * (1 + 1e-12) + 1e-9) + 1)
    found = np.unique(np.concatenate([s.t for s in signals]))
    inside = found[(found > start) & (found < end)]
    return np.r_[start, inside, end] if end > start else np.array([start])


def span(signals: Iterable[Signal]) -> tuple[float, float]:
    signals = [s for s in signals if len(s.t)]
    if not signals:
        raise ExportError("There is no signal to export.")
    return min(float(s.t[0]) for s in signals), max(float(s.t[-1]) for s in signals)


def _inside(signals: list[Signal], limits: tuple[float, float] | None) -> tuple[float, float]:
    first, last = span(signals)
    if limits is None:
        return first, last
    start, end = max(first, limits[0]), min(last, limits[1])
    if not end > start:
        raise ExportError("The signals have nothing in this range.")
    return start, end


def _label(signal: Signal) -> str:
    return f"{signal.name} ({signal.unit})" if signal.unit else signal.name


def _before_edges(signals: list[Signal], times: np.ndarray) -> np.ndarray:
    """With one more time shortly before the edges of logic signals. Else who draws lines through
    the rows, such as a spreadsheet, gets a slope from the row before."""
    edges = [s.t[1:][s.y[1:] != s.y[:-1]] for s in signals if s.kind == "logic"]
    if not edges or len(times) < 2:
        return times
    place = np.searchsorted(times, np.unique(np.concatenate(edges)))
    place = place[(place > 0) & (place < len(times))]
    gap = times[place] - times[place - 1]
    far = gap > 1e-6 * (times[-1] - times[0])
    place, gap = place[far], gap[far]
    return np.insert(times, place, times[place] - np.minimum(1e-9, gap / 2))


def write_signals(path: str, signals: list[Signal], axis: str = "time (s)", style: Style = ENGLISH,
                  limits: tuple[float, float] | None = None, step: float = 0.0) -> None:
    """One row for every time of any signal, or for every step."""
    if not signals:
        write_table(path, [axis], [[]], style)
        return
    start, end = _inside(signals, limits)
    times = _times(signals, start, end, step)
    if step <= 0 and axis.startswith("time"):
        times = _before_edges(signals, times)
    if len(times) * (len(signals) + 1) > MOST_VALUES:
        raise ExportError(f"The table would have {len(times):,} rows and {len(signals) + 1:,} columns. "
                          "Choose fewer signals, a shorter range or a time step.")
    write_table(path, [axis, *map(_label, signals)], [times, *(_at(s, times) for s in signals)], style)


def _frequencies(signals: list[Signal], limits: tuple[float, float] | None) -> np.ndarray:
    """Which ones are in the range. A view of everything can be off by a rounding."""
    start, end = _inside(signals, limits)
    keep = (signals[0].t >= start * (1 - 1e-9)) & (signals[0].t <= end * (1 + 1e-9))
    if not keep.any():
        raise ExportError("The simulation has no frequency in this range. Choose a wider one.")
    return keep


def write_complex(path: str, signals: list[Signal], style: Style = ENGLISH,
                  limits: tuple[float, float] | None = None) -> None:
    """Size and phase over the frequency. All signals of an AC analysis have the same ones. What is
    no complex number, such as dB, stays as it is."""
    if not signals:
        write_table(path, ["frequency (Hz)"], [[]], style)
        return
    keep = _frequencies(signals, limits)
    header, columns = ["frequency (Hz)"], [signals[0].t[keep]]
    for s in signals:
        if s.y.dtype.kind != "c":
            header.append(_label(s))
            columns.append(s.y[keep])
            continue
        header += [_label(s), f"{s.name} phase (deg)"]
        columns += [np.abs(s.y)[keep], np.degrees(np.angle(s.y))[keep]]
    write_table(path, header, columns, style)


# -- points for a source ------------------------------------------------------
def _defined(signal: Signal) -> Signal:
    """Without the points where a formula has no value, such as a division by zero."""
    if signal.kind == "logic" or np.isfinite(signal.y).all():
        return signal
    good = np.isfinite(signal.y)
    if not good.any():
        raise ExportError(f"{signal.name} has no values.")
    return replace(signal, t=signal.t[good], y=signal.y[good])


def _with_edges(signal: Signal, start: float, end: float) -> tuple[np.ndarray, np.ndarray]:
    """Points to connect with lines. A logic signal gets two for each of its edges."""
    times = _times([signal], start, end)
    values = np.nan_to_num(_at(signal, times), nan=0.0)
    if signal.kind != "logic" or len(times) < 2:
        return times, values
    change = np.flatnonzero(np.diff(values)) + 1
    before = times[change] - np.minimum(1e-9, np.diff(times)[change - 1] / 2)
    return np.insert(times, change, before), np.insert(values, change, values[change - 1])


def write_points(path: str, signal: Signal, limits: tuple[float, float] | None = None) -> None:
    """Time and value in each line, from time zero. LTspice's PWL file= reads it, too."""
    start, end = _inside([signal], limits)      # before it has a value, it is as its first one
    times, values = _with_edges(_defined(signal), start, end)
    with open(path, "w", encoding="ascii", newline="\n") as file:
        file.writelines(f"{t - start:.12g}\t{v:.10g}\n" for t, v in zip(times, values))


# -- sound --------------------------------------------------------------------
def sampled(signal: Signal, rate: int, start: float, end: float) -> np.ndarray:
    """The signal at equal distances. What is above half the rate is taken out before, or it
    would come back as another tone."""
    fine = rate * OVERSAMPLING
    count = int((end - start) * rate)
    if count < 1:
        raise ExportError(f"The signals are shorter than one sample at {rate} Hz.")
    if count > 200 * 48000:
        raise ExportError("This is longer than a sound file can be here. Choose a shorter range.")
    half = 64 * OVERSAMPLING            # 64 samples to each side
    at = start + (np.arange(-half, count * OVERSAMPLING + half)) / fine
    edges = np.r_[at - .5 / fine, at[-1] + .5 / fine]
    if signal.kind == "logic":
        t, y = _with_edges(signal, *span([signal]))
    else:
        t, y = signal.t, signal.y
    if len(t) < 2:
        t, y = np.r_[t, t + 1], np.r_[y, y]
    # only what is needed, and around zero: the rounding of a long sum could be heard
    first = min(max(0, np.searchsorted(t, edges[0], side="right") - 1), len(t) - 2)
    last = max(np.searchsorted(t, edges[-1]) + 1, first + 2)
    t, y = t[first:last], y[first:last]
    offset = y[0]
    y = y - offset
    # the mean over each fine step, from the area below the curve
    area = np.r_[0.0, np.cumsum((y[1:] + y[:-1]) / 2 * np.diff(t))]
    inside = np.clip(edges, t[0], t[-1])
    left = np.clip(np.searchsorted(t, inside, side="right") - 1, 0, len(t) - 2)
    past = inside - t[left]
    there = y[left] + (y[left + 1] - y[left]) * past / np.maximum(t[left + 1] - t[left], 1e-300)
    total = area[left] + (y[left] + there) / 2 * past
    total += (edges - inside) * np.where(edges < t[0], y[0], y[-1])
    mean = np.diff(total) * fine
    x = np.arange(-half, half + 1) / OVERSAMPLING
    window = np.sinc(.95 * x) * np.blackman(2 * half + 1)
    around = np.lib.stride_tricks.sliding_window_view(mean, 2 * half + 1)[::OVERSAMPLING]
    return (around @ (window / window.sum()))[:count] + offset


def write_sound(path: str, signals: list[Signal], rate: int = 44100, full: float = 0.0,
                centred: bool = True, limits: tuple[float, float] | None = None) -> float:
    """One signal, or two for left and right. ``full`` is the value of the loudest sound, 0 takes
    the largest one. Returns it."""
    start, end = _inside(signals, limits)
    tracks = [sampled(_defined(s), rate, start, end) for s in signals]
    if centred:
        for k, track in enumerate(tracks):
            around = track - track.mean()
            # of a constant signal only rounding is left, which must not get loud
            tracks[k] = around * (np.abs(around).max() > 1e-9 * np.abs(track).max())
    full = full or max(float(np.abs(t).max()) for t in tracks) or 1.0
    data = np.clip(np.round(np.stack(tracks, 1) / full * 32767), -32768, 32767).astype("<i2")
    with wave.open(path, "wb") as file:
        file.setnchannels(len(tracks))
        file.setsampwidth(2)
        file.setframerate(rate)
        file.writeframes(data.tobytes())
    return full


# -- LTspice's .raw -----------------------------------------------------------
def write_raw(path: str, signals: list[Signal], title: str = "", ac: bool = False,
              limits: tuple[float, float] | None = None) -> int:
    """Voltages, currents and logic signals. Several runs follow each other, as LTspice has them.
    Returns how many signals there are in it: LTspice has no others."""
    runs = list(dict.fromkeys(s.run for s in signals))
    tables = [{s.base: s for s in signals if s.run == run and s.kind in ("voltage", "current", "logic")}
              for run in runs]
    names = [n for n in tables[0] if all(n in t for t in tables)] if tables else []
    if not names:
        raise ExportError("There is no voltage or current to export.")
    kind = np.dtype([("x", "<f8", (2,) if ac else ()),
                     ("y", "<f8", (len(names), 2)) if ac else ("y", "<f4", (len(names),))])
    blocks = []
    for table in tables:
        chosen = [table[n] for n in names]
        if ac:
            keep = _frequencies(chosen, limits)
            x = chosen[0].t[keep]
            block = np.zeros(len(x), kind)
            block["x"][:, 0] = x
            for k, s in enumerate(chosen):
                block["y"][:, k, 0], block["y"][:, k, 1] = s.y[keep].real, s.y[keep].imag
        else:
            start, end = _inside(chosen, limits)
            parts = [Signal("", "voltage", *_with_edges(s, start, end)) if s.kind == "logic" else s
                     for s in chosen]
            x = _times(parts, start, end)
            block = np.zeros(len(x), kind)
            block["x"] = x
            for k, s in enumerate(parts):
                block["y"][:, k] = np.interp(x, s.t, s.y)
        blocks.append(block)
    data = np.concatenate(blocks)
    lines = [f"Title: * {title}", f"Date: {time.strftime('%a %b %d %H:%M:%S %Y')}",
             f"Plotname: {'AC Analysis' if ac else 'Transient Analysis'}",
             f"Flags: {'complex' if ac else 'real'} forward{' log' if ac else ''}"
             f"{' stepped' if len(runs) > 1 else ''}",
             f"No. Variables: {len(names) + 1}", f"No. Points: {len(data):12d}",
             "Offset:   0.0000000000000000e+000", "Command: SimpleSpice, in the format of LTspice",
             "Variables:", "\t0\tfrequency\tfrequency" if ac else "\t0\ttime\ttime"]
    for k, name in enumerate(names, 1):
        s = tables[0][name]
        plain = f"V({name})" if s.kind == "logic" else name
        # x1.x2.net is x1:x2:net in LTspice, and v.x1.v9 is v:x1:v9, but 3.3V stays
        plain = re.sub(r"(?<![\w.])(?:[a-z]\.)?(?:x[^\s.()]*\.)+",
                       lambda m: m[0].replace(".", ":"), plain, flags=re.I)
        lines.append(f"\t{k}\t{plain}\t"
                     f"{'device_current' if s.kind == 'current' else 'voltage'}")
    with open(path, "wb") as file:
        file.write(("\n".join(lines) + "\nBinary:\n").encode("utf-16-le"))
        file.write(data.tobytes())
    return len(names)
