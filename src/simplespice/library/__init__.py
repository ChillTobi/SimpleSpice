"""The part library: symbols, models and the parts that are offered."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field, replace
from functools import cached_property, lru_cache
from pathlib import Path

from ..symbols import SymbolStore
from . import own
from .kinds import KINDS, SPECS, Kind, Spec
from .modelfile import Model, bundle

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
    package: str = ""               # see heat.PACKAGES
    thermal: str = ""               # K/W from the chip to the air and to the case, and the limit in °C
    kind: str = ""                  # component type, see kinds.py
    specs: dict[str, float] = field(default_factory=dict, hash=False)   # values to search by
    source: str = ""                # who made the model, if it is not SimpleSpice's
    base: str = ""                  # the part of the library that this is another model of


@dataclass(frozen=True)
class Offer:
    """A model that a manufacturer has on its site."""
    maker: str
    url: str
    model: str                      # its name in the file
    order: tuple[int, ...] = ()     # which of its pins each pin of the symbol is, from 0


class Library:
    def __init__(self) -> None:
        data = json.loads((FOLDER / "parts.json").read_text(encoding="utf-8"))
        self.parts = {p["id"]: Part(**p) for p in data["parts"]}
        self._own: dict[str, str] = {}              # {name in lower case: text}
        for fields, text in own.load():
            try:
                self._insert(Part(**fields), text)
            except TypeError:                       # from another version
                continue

    # -- models of the user and of manufacturers ----------------------------------
    def _insert(self, part: Part, text: str) -> None:
        if part.kind in KINDS and (part.id not in self.parts or self.parts[part.id].source):
            self.parts[part.id] = part
            self._own[part.value.lower()] = text

    @cached_property
    def offers(self) -> dict[str, Offer]:
        """{part: model on the manufacturer's site}. All of them were tried in ngspice."""
        data = json.loads((FOLDER / "makers.json").read_text(encoding="utf-8"))
        return {key: Offer(maker, url, model, tuple(order))
                for maker, parts in data["makers"].items()
                for key, (url, model, *order) in parts.items()}

    def by_value(self, model: str) -> Part | None:
        """The part with this model."""
        return next((p for p in self.parts.values() if p.value.lower() == model.lower()), None)

    def own_id(self, title: str, source: str) -> str:
        return own.safe_name(f"{title}_{source or 'own'}")

    def add_model(self, title: str, kind: str, models: list[Model], model: Model,
                  order: list[int] | None = None, source: str = "", origin: str = "") -> Part:
        """Keep a model for all drawings, and offer it like the parts of the library."""
        key = self.own_id(title, source)
        like = self.parts.get(title)
        base = like if like is not None and like.kind == kind else self.parts[KINDS[kind].generic]
        shown = source or "own model"
        part = replace(base, id=key, value=key, title=f"{title} ({shown})", params="", source=shown,
                       base=base.id if base is like else "",
                       info=base.info if base is like else f"{kind}, model {model.name}",
                       specs=base.specs if base is like else {},
                       supply=base.supply if base is like else "")
        text = bundle(models, model, key, order)
        own.save({k: v for k, v in asdict(part).items() if v}, text, model.notes, origin)
        self._insert(part, text)
        return part

    def fetch(self, key: str, data: bytes) -> Part:
        """Add the manufacturer's model of a part, from the file that was downloaded."""
        offer = self.offers[key]
        models, model = own.pick(data, offer.url, offer.model)
        return self.add_model(key, self.parts[key].kind, models, model, list(offer.order) or None,
                              offer.maker, offer.url)

    def remove_model(self, key: str) -> None:
        own.remove(key)
        part = self.parts.pop(key)
        self._own.pop(part.value.lower(), None)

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

    def kinds(self, part: Part) -> list[str]:
        """The component types that a part can be changed to."""
        found = [p.kind for p in self.family(part) if p.kind]
        return [kind for kind in KINDS if kind in found]

    @property
    def models(self) -> dict[str, str]:
        """{name in lower case: text} of every model."""
        return self._supplied | self._own if self._own else self._supplied

    @cached_property
    def _supplied(self) -> dict[str, str]:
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

    def header(self, model: str) -> list[str]:
        """The words of the .subckt line, in lower case; empty for a .model."""
        lines = [line for line in self.models.get(model.lower(), "").split("\n")[:2]
                 if line.lower().startswith(".subckt")]
        return lines[0].lower().split() if lines else []

    def is_subckt(self, model: str) -> bool:
        return bool(self.header(model))

    def parameters(self, model: str) -> dict[str, str]:
        """The parameters of a subcircuit with their defaults."""
        first = self.models.get(model.lower(), "").split("\n", 1)[0]
        if not first.lower().startswith(".subckt"):
            return {}
        found = dict(re.findall(r"(\w+)\s*=\s*(\S+)", first))
        found.pop("dT", None)           # set by the temperature of the part
        return found

    def has_temperature(self, model: str) -> bool:
        """Can the part have a temperature of its own?"""
        text = self.models.get(model.lower(), "").split("\n", 1)[0].lower()
        return bool(re.match(r"\.model\s+\S+\s+(ako:\S+\s+)?(d|npn|pnp|nmos|pmos|vdmos|njf|pjf)\b", text)
                    or re.search(r"\bdt=", text))


@lru_cache(maxsize=1)
def library() -> Library:
    return Library()


@lru_cache(maxsize=1)
def symbols() -> SymbolStore:
    return SymbolStore(FOLDER / "symbols")


__all__ = ["KINDS", "SPECS", "Kind", "Library", "Offer", "Part", "Spec", "library", "symbols"]
