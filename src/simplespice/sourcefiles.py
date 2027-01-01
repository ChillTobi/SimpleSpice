"""Sources that follow a file: PWL file="points.txt" and wavefile="sound.wav", as in LTspice.

The points of the file take the place of its name before ngspice sees the netlist."""

from __future__ import annotations

import re
import struct
import wave
from pathlib import Path

import numpy as np

MOST_POINTS = 200_000           # a second of sound has 44100
MOST_BYTES = 200_000_000
WORD = r'(?:"[^"\n]*"|[^\s()"]+(?:\([^\s()]*\))?)'          # also V(out), or "V(out) R=1k"
NAME = r'(?:"(?P<{0}quoted>[^"\n]*)"|(?P<{0}plain>[^\s()"]+))'
POINTS = re.compile(
    r"\bPWL\b(?P<before>(?:\s+\w+\s*=\s*[^\s=\"]+)*?)\s*(?P<open>\(?)\s*file\s*=\s*" + NAME.format("p")
    + r"(?P<after>(?:\s+(?:col|time_scale_factor|value_scale_factor)\s*=\s*" + WORD + r")*)\s*\)?", re.I)
SOUND = re.compile(r"\bwavefile\s*=\s*" + NAME.format("s") + r"(?:\s+chan\s*=\s*(?P<chan>\d+))?", re.I)
SOURCE = re.compile(r"^[ \t]*[vi+]", re.I)


class FileProblem(ValueError):
    """The file cannot be used."""


def _numbers(words: list[str], comma: bool) -> list[float] | None:
    """None if there is something else among them. Logic signals can be "U", unknown."""
    from .logic import number
    found = []
    for word in words:
        word = word.strip().strip('"')
        if comma:
            word = word.replace(",", ".")
        try:
            found.append(float(word))
        except ValueError:
            if word.upper() == "U":
                found.append(float("nan"))
                continue
            try:
                found.append(number(word))
            except ValueError:
                return None
    return found


def _split(line: str, separator: str) -> list[str]:
    return line.split(separator) if separator else line.split()


def _layout(line: str) -> tuple[str, bool] | None:
    """(separator, decimal comma) of a line with numbers: 1;2,5  or  1,2.5  or  1 2.5"""
    if ";" in line:
        choices = [(";", True)]
    elif "\t" in line:
        choices = [("\t", True)]
    else:
        choices = [(",", False), ("", False), ("", True)]
    for separator, comma in choices:
        words = [w for w in _split(line, separator) if w.strip()]
        if len(words) > 1 and _numbers(words, comma) is not None:
            return separator, comma
    return None


def read_points(path: str, column: str = "1") -> tuple[np.ndarray, np.ndarray]:
    """Times and values of a text file. A CSV file with several signals needs the column: its
    number, where 1 is the first behind the time, or its heading."""
    data = Path(path).read_bytes()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    lines = [line for line in text.splitlines() if line.strip() and line.lstrip()[0] not in "*#"]
    first = next((k for k, line in enumerate(lines[:20]) if _layout(line)), None)
    if first is None:
        raise FileProblem("has no lines with a time and a value")
    heading = lines[first - 1] if first else ""
    if heading.lower().lstrip('"').startswith("frequency"):
        raise FileProblem("has values over the frequency, and a source needs them over the time")
    separator, comma = _layout(lines[first])
    names = [w.strip().strip('"') for w in _split(heading, separator)][1:]
    if column.isdigit():
        place = int(column)
    else:
        known = [n.lower() for n in names]
        place = next((k for k, n in enumerate(known, 1) if column.lower() in (n, n.split(" (")[0])), 0)
    count = len([w for w in _split(lines[first], separator) if w.strip()]) - 1
    if not 1 <= place <= count:
        raise FileProblem(f"has no column {column}. " + (
            "It has " + ", ".join(f"{k}: {n}" for k, n in enumerate(names[:8], 1)) if names
            else f"It has {count} behind the time"))
    times, values = [], []
    for line in lines[first:]:
        words = _split(line, separator)
        row = _numbers([words[0], words[place]], comma) if len(words) > place else None
        if row is None:
            raise FileProblem(f'has a line that is no row of numbers: "{line[:40]}"')
        if row[1] == row[1]:
            times.append(row[0])
            values.append(row[1])
    return np.array(times), np.array(values)


def read_sound(path: str, channel: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Times and values. The loudest sound is 1 V, as in LTspice."""
    try:
        with wave.open(path, "rb") as file:
            channels, width, rate = file.getnchannels(), file.getsampwidth(), file.getframerate()
            data = file.readframes(file.getnframes())
    except (wave.Error, EOFError, struct.error) as exc:
        raise FileProblem(f"is no WAV file with plain samples ({exc})") from None
    if channel >= channels:
        raise FileProblem(f"has {channels} channel{'s' if channels > 1 else ''}, the first is 0")
    data = data[:len(data) // (width * channels) * width * channels]
    if width == 1:
        y = (np.frombuffer(data, np.uint8).astype(float) - 128) / 128
    elif width == 3:
        raw = np.frombuffer(data, np.uint8).reshape(-1, 3)
        y = ((raw[:, 0].astype(np.int32) << 8 | raw[:, 1].astype(np.int32) << 16
              | raw[:, 2].astype(np.int32) << 24) >> 8) / 2 ** 23
    else:
        y = np.frombuffer(data, f"<i{width}") / 2 ** (8 * width - 1)
    y = y.reshape(-1, channels)[:, channel]
    return np.arange(len(y)) / rate, y


def thinned(t: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Without the points that lie on a line between others, within a millionth of the range."""
    if len(t) < 3:
        return t, y
    near = 1e-6 * float(y.max() - y.min())
    keep, at = [0], 0
    low, high = -np.inf, np.inf
    times, values = t.tolist(), y.tolist()
    for k in range(1, len(times)):
        while True:
            dt, dy = times[k] - times[at], values[k] - values[at]
            if low <= dy / dt <= high:
                low, high = max(low, (dy - near) / dt), min(high, (dy + near) / dt)
                break
            at = k - 1                      # the line cannot get to this point: a corner before it
            keep.append(at)
            low, high = -np.inf, np.inf
    keep.append(len(times) - 1)
    return t[keep], y[keep]


def points(t: np.ndarray, y: np.ndarray, stop: float | None = None) -> str:
    """What stands between the brackets of PWL( )."""
    good = np.isfinite(t) & np.isfinite(y)
    t, y = t[good], y[good]
    if len(t) and np.any(np.diff(t) < 0):
        raise FileProblem("has times that go back")
    after = np.flatnonzero(t >= 0)
    if not len(after):
        raise FileProblem("has no points from time zero on")
    t, y = t[after[0]:], y[after[0]:]
    if stop is not None and (late := np.flatnonzero(t > stop)).size:
        t, y = t[:late[0] + 1], y[:late[0] + 1]
    # two values at one time are an edge: the first stays a little before the second
    same = np.flatnonzero(np.diff(t) <= 0)
    if same.size:
        t = t.copy()
        for k in same + 1:
            t[k] = max(t[k], t[k - 1]) + max(1e-12, 1e-12 * abs(t[k]))
    t, y = thinned(t, y)
    if len(t) > MOST_POINTS:
        raise FileProblem(f"has {len(t):,} points in the time of the simulation, and "
                          f"{MOST_POINTS:,} are the most. Simulate a shorter time")
    if len(t) == 1:
        t, y = np.r_[t, t + 1], np.r_[y, y]
    return " ".join(f"{a:.15g} {b:.9g}" for a, b in zip(t, y))


def _stop(text: str) -> float | None:
    from .logic import number
    line = re.search(r"^[ \t]*\.tran[ \t]+([^\n;]*)", text, re.I | re.M)
    words = [w for w in line[1].split() if w.lower() not in ("uic", "startup", "steady")] if line else []
    try:
        return number(words[min(1, len(words) - 1)]) if words else None
    except ValueError:
        return None


def expand(text: str) -> str:
    """The netlist with the points of the files in it."""
    if not re.search(r"\bfile\s*=|\bwavefile\s*=", text, re.I):
        return text
    stop = _stop(text)

    row = 0

    def problem(name: str, exc: Exception) -> Exception:
        from .logic import NetlistError
        if isinstance(exc, OSError):
            return NetlistError(f"Line {row}: the file of this source is missing or cannot be "
                                f"read: {name}")
        return NetlistError(f"Line {row}: the file {name} {exc}.")

    def load(name: str, read) -> str:
        try:
            if Path(name).stat().st_size > MOST_BYTES:
                raise FileProblem("is too large")
            return f"PWL({points(*read(), stop)})"
        except (OSError, FileProblem) as exc:
            raise problem(name, exc) from None

    def from_points(match: re.Match) -> str:
        from .logic import number
        name = match["pquoted"] or match["pplain"] or ""
        given = {k.lower(): v.strip('"') for k, v in re.findall(
            r"(\w+)\s*=\s*(" + WORD + ")", (match["before"] or "") + (match["after"] or ""))}

        def read():
            t, y = read_points(name, given.get("col", "1"))
            try:
                return (t * number(given.get("time_scale_factor", "1")),
                        y * number(given.get("value_scale_factor", "1")))
            except ValueError as exc:
                raise FileProblem(f"has a scale that is no number: {exc}") from None
        return load(name, read)

    def from_sound(match: re.Match) -> str:
        name = match["squoted"] or match["splain"] or ""
        return load(name, lambda: read_sound(name, int(match["chan"] or 0)))

    lines = text.split("\n")
    for row, line in enumerate(lines, 1):
        if SOURCE.match(line):
            lines[row - 1] = SOUND.sub(from_sound, POINTS.sub(from_points, line))
    return "\n".join(lines)


def write(path: str, place: str = "1") -> str:
    """The value of a source that follows the file. place: the column or channel, from 1."""
    path, place = path.strip().strip('"').replace("\\", "/"), place.strip() or "1"
    if path.lower().endswith((".wav", ".wave")):
        channel = max(0, int(place) - 1) if place.isdigit() else 0
        return f'wavefile="{path}"' + (f" chan={channel}" if channel else "")
    if not re.fullmatch(r"\w+", place):
        place = '"' + place.replace('"', "") + '"'
    return f'PWL file="{path}"' + (f" col={place}" if place != "1" else "")


def parse(value: str) -> tuple[str, str] | None:
    """(file, column or channel from 1) of a source, or None if it does not follow a file."""
    if match := SOUND.fullmatch(value):
        return match["squoted"] or match["splain"] or "", str(int(match["chan"] or 0) + 1)
    match = POINTS.fullmatch(value)
    if not match or "scale" in value.lower().replace((match["pquoted"] or "").lower(), ""):
        return None
    column = re.search(r"\bcol\s*=\s*(" + WORD + ")", match["after"] or "", re.I)
    return match["pquoted"] or match["pplain"] or "", column[1].strip('"') if column else "1"
