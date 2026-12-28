"""Reads the SPICE model files of the manufacturers (.lib, .mod, .sub, .cir, also in a .zip).

Most of them are written for PSpice. What ngspice does not know is translated here.
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field

SUFFIXES = (".lib", ".mod", ".mdl", ".sub", ".cir", ".ckt", ".spi", ".spice", ".prm", ".txt")
MAX_SIZE = 20_000_000                               # bytes, unpacked


class ModelFileError(ValueError):
    """The file has no model that can be used."""


@dataclass
class Model:
    name: str
    type: str                                       # D, NPN, PNP, NMOS, PMOS, NJF, PJF or SUBCKT
    text: str                                       # the lines for ngspice
    pins: list[str] = field(default_factory=list)   # of a subcircuit, as the file names them
    notes: list[str] = field(default_factory=list)  # the comments, they often explain the pins


def unpack(data: bytes, name: str = "") -> dict[str, str]:
    """{file name: text} of a model file, or of the model files in a zip."""
    if not data.startswith(b"PK\x03\x04"):
        if len(data) > MAX_SIZE:
            raise ModelFileError("The file is too big for a model.")
        return {name: _decode(data)}
    found: dict[str, str] = {}
    left = MAX_SIZE
    todo = [data]
    while todo:
        try:
            archive = zipfile.ZipFile(io.BytesIO(todo.pop()))
            for info in archive.infolist():
                low = info.filename.lower()
                if info.is_dir() or not low.endswith((*SUFFIXES, ".zip")):
                    continue
                left -= info.file_size
                if left < 0:
                    raise ModelFileError("The zip file is too big for a model.")
                content = archive.read(info)
                if low.endswith(".zip"):
                    todo.append(content)
                else:
                    found.setdefault(info.filename.replace("\\", "/").split("/")[-1], _decode(content))
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError) as error:
            raise ModelFileError(f"The zip file cannot be read: {error}") from error
    return found


def _decode(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def read_models(text: str) -> list[Model]:
    """The models of a file, without those that are only used inside of a subcircuit."""
    if re.search(r"^\s*\$?\*?\$?CDNENC|^\s*\$CDNENCSTART|^\*\s*Begin:\s*$|\bencrypted\b.*\bbegin\b",
                 text,
                 re.I | re.M):
        raise ModelFileError("The file is encrypted for one simulator, no other program can use it.")
    lines, notes = _lines(text)
    blocks: list[tuple[list[str], list[str]]] = []      # (lines, comments) of everything on top
    depth = 0
    for line, comments in zip(lines, notes):
        word = line.split(None, 1)[0].lower()
        if word == ".subckt":
            if depth == 0:
                blocks.append(([], []))
            depth += 1
        if depth:
            blocks[-1][0].append(line)
            blocks[-1][1].extend(comments)
            if word == ".ends":
                depth -= 1
        elif word == ".model" or word in (".param", ".func"):
            blocks.append(([line], comments))
    shared = [b[0][0] for b in blocks if b[0][0].lower().startswith((".param", ".func"))]
    found: list[Model] = []
    for block, comments in blocks:
        first = block[0]
        if first.lower().startswith(".model"):
            match = re.match(r"\.model\s+(\S+?)\s+(?:ako:\S+\s+)?([a-z]+)", first, re.I)
            if match:
                found.append(Model(match[1], match[2].upper(), _translate([first])[0], [], comments))
        elif first.lower().startswith(".subckt") and block[-1].lower().startswith(".ends"):
            words = re.split(r"\s+(?:params?:|optional:)|\s+\w+\s*=", first, maxsplit=1,
                             flags=re.I)[0].split()
            if len(words) < 3:
                continue
            body = _translate([_header(first), *shared, *block[1:-1]])
            found.append(Model(words[1], "SUBCKT", "\n".join([*body, ".ends"]), words[2:], comments))
    if not found:
        raise ModelFileError("There is no .model and no .subckt in this file.")
    return found


def _lines(text: str) -> tuple[list[str], list[list[str]]]:
    """The lines without comments, with those that continue joined; and the comments before each."""
    lines: list[str] = []
    notes: list[list[str]] = []
    waiting: list[str] = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = line.strip()
        if line.startswith("*"):
            comment = line.strip("*$ \t")
            if comment:
                waiting.append(comment)
            continue
        line = line.split(";", 1)[0].strip()
        if not line:
            continue
        if line.startswith("+") and lines:
            lines[-1] += " " + line[1:].strip()
            continue
        lines.append(line)
        notes.append(waiting)
        waiting = []
    if notes:
        notes[-1] = notes[-1] + waiting
    return lines, notes


def _header(line: str) -> str:
    return re.sub(r"\s+(?:optional:.*?)(?=\s+params?:|$)", "", line, flags=re.I)


def _translate(lines: list[str]) -> list[str]:
    switches: dict[str, dict[str, float]] = {}
    out: list[str] = []
    for line in lines:
        match = re.match(r"\.model\s+(\S+)\s+vswitch\b\s*\(?([^)]*)", line, re.I)
        if match:
            given = {k.lower(): _number(v) for k, v in re.findall(r"(\w+)\s*=\s*([^\s,]+)", match[2])}
            switches[match[1].lower()] = {"ron": 1.0, "roff": 1e6, "von": 1.0, "voff": 0.0} | given
            continue
        if re.match(r"\.param\s", line, re.I):      # PSpice needs no =
            line = re.sub(r"^(\.param\s+\w+)\s+(?=[^\s=])", r"\1 = ", line, flags=re.I)
        elif match := re.match(r"(e\S*\s+\S+\s+\S+\s+table\s*\{.*?\})\s*=?\s*(\(.*)$", line, re.I):
            points = re.findall(r"\(\s*([^\s,()]+)[\s,]+([^\s,()]+)\s*\)", match[2])
            line = f"{match[1]} = " + " ".join(f"({x},{y})" for x, y in points)
        out.append(_expressions(line))
    result = []
    for line in out:
        words = line.split()
        if line[:1].lower() == "s" and len(words) >= 6 and words[5].lower() in switches:
            line = _switch(words, switches[words[5].lower()])
        result.append(line)
    return result


def _switch(words: list[str], m: dict[str, float]) -> str:
    """PSpice's switch, whose resistance changes smoothly between two voltages."""
    name, a, b, p, n = words[:5]
    low, high = sorted((m["von"], m["voff"]))
    if high == low:
        high = low + 1e-3
    x = f"min(1,max(0,(v({p},{n})-({m['voff']:g}))/({m['von'] - m['voff'] or 1e-3:g})))"
    # ln R goes from ln Roff to ln Ron along 3x²-2x³
    return (f"B{name} {a} {b} I=v({a},{b})*exp(-(ln({m['roff']:g})+(ln({m['ron']:g})-ln({m['roff']:g}))"
            f"*{x}*{x}*(3-2*{x})))")


def _number(text: str) -> float:
    match = re.match(r"([+-]?[\d.]+(?:e[+-]?\d+)?)(meg|[fpnumkgt])?", text.strip("{}()"), re.I)
    if not match:
        return 0.0
    scale = {"f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "meg": 1e6, "g": 1e9,
             "t": 1e12}
    return float(match[1]) * scale.get((match[2] or "").lower(), 1.0)


def _expressions(line: str) -> str:
    """Braces inside of braces are brackets, and the temperature has another name."""
    out, depth, start = [], 0, 0
    for i, char in enumerate(line):
        if char == "{":
            depth += 1
            if depth == 1:
                out.append(line[start:i])
                start = i
        elif char == "}" and depth:
            depth -= 1
            if depth == 0:
                inner = line[start + 1:i].replace("{", "(").replace("}", ")")
                out.append("{" + re.sub(r"\btemp\b", "temper", inner, flags=re.I) + "}")
                start = i + 1
    out.append(line[start:])
    return "".join(out)


def _uses(model: Model, names: dict[str, str]) -> set[str]:
    """The other models of the file that the lines of a subcircuit name; {lower case: name}."""
    used = set()
    for line in model.text.split("\n")[1:]:
        if line[:1].lower() in "xdqmjsrcl":
            used |= {w.lower() for w in line.split()[2:]}
    return {n for n in used if n in names and n != model.name.lower()}


def main_models(models: list[Model]) -> list[Model]:
    """Those that no other model of the file is made of."""
    names = {m.name.lower(): m.name for m in models}
    used = set().union(*(_uses(m, names) for m in models if m.type == "SUBCKT"), set())
    return [m for m in models if m.name.lower() not in used] or models


def _wrap(text: str) -> str:
    """Marks a model for logic.py, which must not translate it like a netlist."""
    pspice = re.search(r"\bif\s*\(|\btable\b|\bvalue\s*=|\blevel\s*=\s*[78]\b", text, re.I)
    return f"*@model file{' for PSpice' if pspice else ''}\n{text}\n*@end of the file"


def bundle(models: list[Model], main: Model, name: str, order: list[int] | None = None) -> str:
    """A model and all it needs, under a new name.

    ``order`` tells for every pin of the symbol which pin of the subcircuit it is, from 0.
    """
    if main.type != "SUBCKT":
        return _wrap(re.sub(r"^(\.model\s+)\S+", lambda m: m[1] + name, main.text, flags=re.I))
    known = {m.name.lower(): m for m in models}
    names = {key: m.name for key, m in known.items()}
    needed, todo = [], [main.name.lower()]
    while todo:
        key = todo.pop(0)
        if key not in needed:
            needed.append(key)
            if known[key].type == "SUBCKT":
                todo += sorted(_uses(known[key], names))
    new = {key: name if key == main.name.lower() else f"{name}__{names[key]}" for key in needed}
    out = []
    for key in needed:
        lines = known[key].text.split("\n")
        first = lines[0].split()
        first[1] = new[key]
        if key == main.name.lower() and order:
            pins = first[2:2 + len(main.pins)]
            first[2:2 + len(main.pins)] = [pins[i] for i in order]
        out.append(" ".join(first))
        for line in lines[1:]:
            if line[:1].lower() in "xdqmjsrcl":
                words = line.split()
                line = " ".join(words[:2] + [new.get(w.lower(), w) for w in words[2:]])
            out.append(line)
    return _wrap("\n".join(out))
