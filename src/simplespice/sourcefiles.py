"""Sources that follow a file: PWL file="points.txt" and wavefile="sound.wav", as in LTspice.

The points of the file take the place of its name before ngspice sees the netlist."""

from __future__ import annotations

import csv
import re
from collections.abc import Sequence
from pathlib import Path

import numpy as np

MOST_POINTS = 200_000           # a second of sound has 44100
MOST_BYTES = 200_000_000
WORD = r'(?:"[^"\n]*"|[^\s()"]+(?:\([^\s()]*\))?)'          # also V(out), or "V(out) R=1k"
NAME = r'(?:"(?P<{0}quoted>[^"\n]*)"|(?P<{0}plain>[^\s()"]+))'
POINTS = re.compile(
    r"\bPWL\b(?P<before>(?:\s+\w+\s*=\s*[^\s=\"]+)*?)\s*(?P<open>\(?)\s*file\s*=\s*" + NAME.format("p")
    + r"(?P<after>(?:\s+(?:col|time_scale_factor|value_scale_factor)\s*=\s*" + WORD
    + r")*)(?:\s*\))?", re.I)
SOUND = re.compile(r"\bwavefile\s*=\s*" + NAME.format("s") + r"(?:\s+chan\s*=\s*(?P<chan>\d+))?", re.I)
CODE = re.compile(r'(?:"[^"\n]*"|(?<!\s)\$|[^;$])*')
SCALE = re.compile(r"\b(?:time|value)_scale_factor\s*=", re.I)
SOURCE = re.compile(r"^[ \t]*[vi+]", re.I)


class FileProblem(ValueError):
    """The file cannot be used."""


def _numbers(words: Sequence[str], comma: bool) -> list[float] | None:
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
    if '"' in line:                             # "min(V(a),V(b))" is one heading
        line = line if separator else line.replace("\t", " ").strip()
        return next(csv.reader([line], delimiter=separator or " ", skipinitialspace=True))
    return line.split(separator) if separator else line.split()


def _code(line: str) -> str:
    """The part before a comment. The name of a file can have a semicolon, too."""
    return CODE.match(line)[0]


def _layout(line: str, notes: bool = False) -> tuple[str, bool] | None:
    """(separator, decimal comma) of a line with numbers: 1;2,5  or  1,2.5  or  1 2.5
    With notes, there can be text behind the first two."""
    def fits(line: str, separator: str, comma: bool, notes: bool = notes) -> bool:
        words = [w for w in _split(line, separator) if w.strip()][:2 if notes else None]
        return len(words) > 1 and _numbers(words, comma) is not None

    if ";" in line:
        if fits(line, ";", True):
            return ";", True
        if fits(line, ";", True, True):
            return None                         # a note in 0,5;1;note, and 0,5 is one number
        line = line.split(";")[0]               # a comment
    choices = [("\t", True)] if "\t" in line else [(",", False)]
    return next((c for c in [*choices, ("", False), ("", True)] if fits(line, *c)), None)


def _first_row(lines: list[str]) -> int | None:
    """The place of the first line with numbers. "12V 5A supply" is a title, and no row with a
    note, if what follows is no later time in the same layout."""
    for k, line in enumerate(lines[:20]):
        if _layout(line):
            return k
        both = [(text, _layout(text, True)) for text in lines[k:k + 2]]
        if len(both) == 2 and both[0][1] and both[1][1] and both[0][1][0] == both[1][1][0]:
            one, two = (_numbers(_split(text, layout[0])[:1], layout[1]) for text, layout in both)
            if one and two and two[0] >= one[0]:
                return k
    return None


def _relative(words: list[tuple[str, str]], times: list[float]) -> bool:
    """LTspice counts +1m from the time before. But some programs write a sign before every number,
    and then the times rise as they are written."""
    signs = [time.strip().strip('"')[:1] for time, _ in words]
    if "+" not in signs or "-" in signs:
        return False
    if any(s != "+" for s in signs):
        return True
    steps = np.diff(times)
    edges = all(value.strip().strip('"')[:1] in ("+", "-") for _, value in words)
    return bool((steps < 0).any() or ((steps == 0).any() and not edges))


def read_points(path: str, column: str = "1") -> tuple[np.ndarray, np.ndarray]:
    """Times and values of a text file. A CSV file with several signals needs the column: its
    number, where 1 is the first behind the time, or its heading."""
    data = Path(path).read_bytes()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    lines = [line for line in text.splitlines() if line.strip() and line.lstrip()[0] not in "*#"]
    first = _first_row(lines)
    if first is None:
        raise FileProblem("has no lines with a time and a value")
    heading = lines[first - 1] if first else ""
    if heading.lower().lstrip('"').startswith("frequency"):
        raise FileProblem("has values over the frequency, and a source needs them over the time")
    separator, comma = _layout(lines[first]) or _layout(lines[first], True)
    if separator != ";":
        lines[first:] = [line.split(";")[0] for line in lines[first:]]
    if not separator:                           # the first line is often "0 0"
        comma = any("," in line for line in lines[first:])
    names = [w.strip().strip('"') for w in _split(heading, separator)][1:]
    if column.isdigit():
        place = int(column)
    else:
        known = [n.lower() for n in names]
        place = next((k for k, n in enumerate(known, 1) if column.lower() in (n, n.split(" (")[0])), 0)
    count = len(_split(lines[first], separator)) - 1
    if not separator and not column.isdigit() and len(names) > count:
        raise FileProblem(f"has more headings than columns, so {column} is not clear. Choose the "
                          "column by its number")
    if not 1 <= place <= count:
        raise FileProblem(f"has no column {column}. " + (
            "It has " + ", ".join(f"{k}: {n}" for k, n in enumerate(names[:8], 1)) if names
            else f"It has {count} behind the time"))
    times, values, written = [], [], []
    for line in lines[first:]:
        if not line.strip():
            continue
        words = _split(line, separator)
        # an empty cell has no value, as "U"
        pair = (words[0], words[place] if words[place].strip() else "U") if len(words) > place else ()
        row = _numbers(pair, comma) if pair else None
        if row is None:
            raise FileProblem(f'has a line that is no row of numbers: "{line[:40]}"')
        times.append(row[0])
        values.append(row[1])
        written.append(pair)
    if _relative(written, times):
        for k in range(1, len(times)):
            if written[k][0].strip().strip('"')[:1] == "+":
                times[k] += times[k - 1]
    t, y = np.array(times), np.array(values)
    return t[np.isfinite(y)], y[np.isfinite(y)]


def _samples(path: str) -> tuple[int, int, int, bool, bytes]:
    """Channels, rate, bytes of a sample, whether it is a float, and the data. Python's own module
    refuses many files with 24 bits before its version 3.12."""
    data = Path(path).read_bytes()
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise FileProblem("is no WAV file")
    place, head = 12, None
    while place + 8 <= len(data):
        name, size = data[place:place + 4], int.from_bytes(data[place + 4:place + 8], "little")
        body = data[place + 8:place + 8 + size]
        if name == b"fmt " and len(body) >= 16:
            head = [int.from_bytes(body[a:b], "little") for a, b in ((0, 2), (2, 4), (4, 8), (14, 16))]
            if head[0] == 0xFFFE and len(body) >= 26:
                head[0] = int.from_bytes(body[24:26], "little")
        elif name == b"data" and head:
            kind, channels, rate, bits = head
            width = (bits + 7) // 8
            if not channels or not rate or (kind, width) not in (
                    (1, 1), (1, 2), (1, 3), (1, 4), (3, 4), (3, 8)):
                break
            return channels, rate, width, kind == 3, body
        place += 8 + size + size % 2
    raise FileProblem("is no WAV file with plain samples")


def read_sound(path: str, channel: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Times and values. The loudest sound is 1 V, as in LTspice."""
    channels, rate, width, floating, data = _samples(path)
    if channel >= channels:
        raise FileProblem(f"has {channels} channel{'s' if channels > 1 else ''}, the first is 0")
    data = data[:len(data) // (width * channels) * width * channels]
    if floating:
        y = np.frombuffer(data, f"<f{width}").astype(float)
    elif width == 1:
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
    if after[0] and t[after[0]] > 0:             # the line from before zero goes on
        t, y = np.r_[0.0, t[after[0]:]], np.r_[np.interp(0, t, y), y[after[0]:]]
    else:
        t, y = t[after[0]:], y[after[0]:]
    if stop is not None and (late := np.flatnonzero(t > stop)).size:
        t, y = t[:late[0] + 1], y[:late[0] + 1]
    # two values at one time are an edge: the first stays a little before the second
    one, place, count = np.unique(t, return_index=True, return_counts=True)
    if len(one) < len(t):
        gap = np.minimum(np.r_[np.diff(one), np.inf] / count, np.maximum(1e-12, 1e-12 * one))
        t = np.repeat(one, count) + (np.arange(len(t)) - np.repeat(place, count)) * np.repeat(gap, count)
    apart = np.r_[True, np.diff(t) > 4e-15 * np.abs(t[1:])]     # what 15 digits can show
    t, y = t[apart], y[apart]
    t, y = thinned(t, y)
    if len(t) > MOST_POINTS:
        raise FileProblem(f"has {len(t):,} points in the time of the simulation, and "
                          f"{MOST_POINTS:,} are the most. Simulate a shorter time")
    if len(t) == 1:
        t, y = np.r_[t, t + 1], np.r_[y, y]
    return " ".join(f"{a:.15g} {b:.9g}" for a, b in zip(t, y))


def _stop(text: str) -> float:
    """The end of the simulation. An AC analysis needs only the value at time zero."""
    from .logic import logical_lines, number
    for line in logical_lines(text)[1]:
        command, *words = line.text.split()
        if command.lower() == ".tran":
            times = [w for w in words if w.lower() not in ("uic", "startup", "steady")][:2]
            try:
                return number(times[-1]) if times else 0.0
            except ValueError:
                break
    return 0.0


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
            if "\\" in name and not Path(name).exists():    # written on Windows
                name = name.replace("\\", "/")
            if Path(name).stat().st_size > MOST_BYTES:
                raise FileProblem("is too large")
            return f"PWL({points(*read(name), stop)})"
        except (OSError, FileProblem) as exc:
            raise problem(name, exc) from None

    def from_points(match: re.Match) -> str:
        from .logic import number
        name = match["pquoted"] or match["pplain"] or ""
        given = {k.lower(): v.strip('"') for k, v in re.findall(
            r"(\w+)\s*=\s*(" + WORD + ")", (match["before"] or "") + (match["after"] or ""))}

        def read(name: str):
            t, y = read_points(name, given.get("col", "1"))
            try:
                return (t * number(given.get("time_scale_factor", "1")),
                        y * number(given.get("value_scale_factor", "1")))
            except ValueError as exc:
                raise FileProblem(f"has a scale that is no number: {exc}") from None
        return load(name, read)

    def from_sound(match: re.Match) -> str:
        name = match["squoted"] or match["splain"] or ""
        return load(name, lambda name: read_sound(name, int(match["chan"] or 0)))

    lines = text.split("\n")
    for row, line in enumerate(lines, 1):
        code = _code(line)
        if row > 1 and code.strip().lower() == ".end":
            break
        if row > 1 and SOURCE.match(line):      # the first line is the title
            lines[row - 1] = SOUND.sub(from_sound, POINTS.sub(from_points, code)) + line[len(code):]
    return "\n".join(lines)


def write(path: str, place: str = "1") -> str:
    """The value of a source that follows the file. place: the column or channel, from 1."""
    path, place = path.strip().strip('"').replace("\\", "/"), place.strip() or "1"
    if path.lower().endswith((".wav", ".wave")):
        channel = max(0, int(place) - 1) if place.isdigit() else 0
        return f'wavefile="{path}"' + (f" chan={channel}" if channel else "")
    if not re.fullmatch(r"\w+", place, re.ASCII):
        place = '"' + place.replace('"', "") + '"'
    return f'PWL file="{path}"' + (f" col={place}" if place != "1" else "")


def parse(value: str) -> tuple[str, str] | None:
    """(file, column or channel from 1) of a source, or None if it does not follow a file."""
    if match := SOUND.fullmatch(value):
        return match["squoted"] or match["splain"] or "", str(int(match["chan"] or 0) + 1)
    match = POINTS.fullmatch(value)
    if not match or SCALE.search((match["before"] or "") + (match["after"] or "")):
        return None
    column = re.search(r"\bcol\s*=\s*(" + WORD + ")", match["after"] or "", re.I)
    return match["pquoted"] or match["pplain"] or "", column[1].strip('"') if column else "1"
