"""The part library: symbols, models and the parts that are offered."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import cached_property, lru_cache
from pathlib import Path

from ..symbols import SymbolStore

FOLDER = Path(__file__).parent


@dataclass(frozen=True)
class Part:
    id: str
    title: str
    category: str
    symbol: str
    value: str = ""
    params: str = ""
    family: str = ""
    info: str = ""
    open: str = ""                  # pins that may stay open
    name: str = ""                  # first letter of the reference, if not the prefix
    supply: str = ""                # two pins, the lowest and the highest voltage between them


class Library:
    def __init__(self) -> None:
        data = json.loads((FOLDER / "parts.json").read_text(encoding="utf-8"))
        self.parts = {p["id"]: Part(**p) for p in data["parts"]}

    @property
    def categories(self) -> dict[str, list[Part]]:
        found: dict[str, list[Part]] = {}
        for part in self.parts.values():
            found.setdefault(part.category, []).append(part)
        return found

    def find(self, symbol: str, value: str) -> Part | None:
        """The part that a component in a drawing is, if it is one of the library."""
        stem = re.split(r"[\\/]+", symbol)[-1].lower()
        same = [p for p in self.parts.values()
                if re.split(r"[\\/]+", p.symbol)[-1].lower() == stem]
        exact = [p for p in same if p.value.lower() == value.strip().lower()]
        if exact:
            return exact[0]
        # a resistor stays a resistor with every value; a transistor does not
        return next((p for p in same if not p.family or p.value.lower() not in self.models), None)

    def family(self, part: Part) -> list[Part]:
        if not part.family:
            return [part]
        return [p for p in self.parts.values() if p.family == part.family]

    @cached_property
    def models(self) -> dict[str, str]:
        """{name in lower case: text} of every .model and .subckt in the .lib files."""
        found: dict[str, str] = {}
        block: list[str] = []
        text = "\n".join(path.read_text(encoding="utf-8") for path in sorted(FOLDER.glob("*.lib")))
        for line in text.splitlines():
            low = line.lower()
            if block:
                block.append(line)
                if low.startswith(".ends"):
                    found[block[0].lower().split()[1]] = "\n".join(block)
                    block = []
            elif low.startswith(".subckt"):
                block = [line]
            elif low.startswith(".model"):
                found[low.split()[1]] = line
        return found

    def models_for(self, names: set[str]) -> str:
        """The text of these models and of those they use."""
        wanted, todo = [], [n.lower() for n in sorted(names)]
        while todo:
            name = todo.pop(0)
            text = self.models.get(name)
            if text is None or name in wanted:
                continue
            wanted.append(name)
            for line in text.splitlines()[1:]:
                if line[:1].lower() == "x":
                    todo += [w.lower() for w in line.split()[1:] if "=" not in w]
        return "\n".join(self.models[n] for n in self.models if n in wanted)

    def parameters(self, model: str) -> dict[str, str]:
        """The parameters of a subcircuit with their defaults."""
        first = self.models.get(model.lower(), "").split("\n", 1)[0]
        if not first.lower().startswith(".subckt"):
            return {}
        return dict(re.findall(r"(\w+)\s*=\s*(\S+)", first))


@lru_cache(maxsize=1)
def library() -> Library:
    return Library()


@lru_cache(maxsize=1)
def symbols() -> SymbolStore:
    return SymbolStore(FOLDER / "symbols")
