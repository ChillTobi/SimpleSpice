"""The time functions of voltage and current sources: PULSE, SINE and PWL."""

from __future__ import annotations

import re

# {name: (title, [(label, default)])}
FORMS = {
    "DC": ("Constant", [("Value", "5")]),
    "PULSE": ("Pulse", [("Low level", "0"), ("High level", "5"), ("Delay", "0"),
                        ("Rise time", "1u"), ("Fall time", "1u"), ("On time", "0.5m"),
                        ("Period", "1m")]),
    "SINE": ("Sine", [("Offset", "0"), ("Amplitude", "1"), ("Frequency", "1k"), ("Delay", "0")]),
    "PWL": ("Points", [("Time, value, ...", "0 0 1m 5")]),
}


def parse(value: str) -> tuple[str, list[str]] | None:
    """(form, its values), or None if only the text can be edited."""
    value = value.strip()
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
    values = [v.strip() or "0" for v in values]
    return values[0] if form == "DC" else f"{form}({' '.join(values)})"
