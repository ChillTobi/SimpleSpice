"""The values of voltage and current sources: PULSE, SINE, PWL, and AC for the AC analysis."""

from __future__ import annotations

import re

from . import sourcefiles

# {name: (title, [(label, default)])}
FORMS = {
    "DC": ("Constant", [("Value", "5")]),
    "PULSE": ("Pulse", [("Low level", "0"), ("High level", "5"), ("Delay", "0"),
                        ("Rise time", "1u"), ("Fall time", "1u"), ("On time", "0.5m"),
                        ("Period", "1m")]),
    "SINE": ("Sine", [("Offset", "0"), ("Amplitude", "1"), ("Frequency", "1k"), ("Delay", "0")]),
    "PWL": ("Points", [("Time, value, ...", "0 0 1m 5")]),
    "FILE": ("From a file", [("File", ""), ("Column or channel", "1")]),
}


def split_ac(value: str, value2: str) -> tuple[str, str, str] | None:
    """(value without AC, amplitude, phase) of a source, or None if only the text can be
    edited. LTspice writes "AC 1 90" into the second value or behind the first."""
    text = f"{value} {value2}".strip()
    match = re.search(r"(?:^|\s)AC(?:\s+([^\s()=\"]+))?(?:\s+([^\s()=\"]+))?\s*$", text, re.I)
    if match and text[:match.start()].count('"') % 2 == 0:       # not in the name of a file
        return text[:match.start()].strip() or "0", match[1] or "1", match[2] or ""
    return None if value2.strip() else (value, "", "")


def parse(value: str) -> tuple[str, list[str]] | None:
    """(form, its values), or None if only the text can be edited."""
    value = value.strip()
    if (from_file := sourcefiles.parse(value)) is not None:
        return "FILE", list(from_file)
    match = re.fullmatch(r"(\w+)\s*\(([^()]*)\)", value)
    if match:
        name = {"SIN": "SINE"}.get(match[1].upper(), match[1].upper())
        words = re.split(r"[\s,]+", match[2].strip())
        if name == "PWL":
            return name, [" ".join(words)]
        if name in FORMS and len(words) <= len(FORMS[name][1]):
            defaults = [d for _, d in FORMS[name][1]]
            return name, words + [d if i < 2 else "0" for i, d in
                                  enumerate(defaults)][len(words):]
        return None
    if re.fullmatch(r"(?:DC\s+)?[^\s()]+", value, re.I):
        return "DC", [value.split()[-1]]
    return None


def build(form: str, values: list[str]) -> str:
    if form == "FILE":
        return sourcefiles.write(*values)
    values = [v.strip() or "0" for v in values]
    return values[0] if form == "DC" else f"{form}({' '.join(values)})"
