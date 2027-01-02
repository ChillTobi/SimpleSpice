"""The part library: symbols, models and the parts that are offered."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field, replace
from functools import cached_property, lru_cache
from pathlib import Path

from ..symbols import SymbolStore
from . import own
from .design import Design, DesignError, build, test_netlist
from .kinds import KINDS, SPECS, Kind, Spec
from .modelfile import Model, bundle

FOLDER = Path(__file__).parent


CLONE = "__tol_"        # behind the name of a model that one part has alone, see tolerance.py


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
    type: str = ""                  # of a part from the part editor, in the words of the user
    author: str = ""                # also only there
    date: str = ""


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
        self.designs: dict[str, Design] = {}        # {part: what was drawn in the part editor}
        for fields, text, drawn in own.load():
            try:
                design = Design.from_dict(drawn) if drawn else None
                self._insert(Part(**fields), text, design)
            except (TypeError, KeyError, ValueError):       # from another version
                continue

    # -- models of the user and of manufacturers ----------------------------------
    def _insert(self, part: Part, text: str, design: Design | None = None) -> None:
        if (part.kind in KINDS or design) and (
                part.id not in self.parts or self.parts[part.id].source):
            if design:
                self.designs[part.id] = design
                symbols().add(part.symbol, design.symbol)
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
        model = model.lower().split(CLONE)[0]
        return next((p for p in self.parts.values() if p.value.lower() == model), None)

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

    @staticmethod
    def design_id(title: str) -> str:
        """The name of the symbol and of the model of a drawn part."""
        return own.safe_name(title).replace("-", "_")

    def _design_key(self, design: Design) -> str:
        """Its name in the library. DesignError if that is not possible."""
        key = self.design_id(design.title)
        if not key:
            raise DesignError("The part needs a name.")
        taken = {k.lower(): p for k, p in self.parts.items()}.get(key.lower())
        if taken is not None and taken.id not in self.designs or symbols().supplied(key) \
                or taken is None and key.lower() in self.models:
            raise DesignError(f"The library already has a part {key}. Choose another name.")
        if taken is not None and taken.id != key:
            raise DesignError(f"There is a part {taken.id} already. Choose another name.")
        return key

    def design_text(self, design: Design) -> str:
        """The model of a drawn part with the models of the library that it uses."""
        key = self.design_id(design.title)
        text = build(design, key)
        return "\n".join(filter(None, (text, self.models_for(set(self._used(text)) - {key.lower()}))))

    def trial(self, design: Design) -> str:
        """A netlist to see whether ngspice accepts the part."""
        return test_netlist(design, self._design_key(design), self.design_text(design))

    def add_design(self, design: Design) -> Part:
        """Keep a part from the part editor. DesignError says what is still missing."""
        key = self._design_key(design)
        text = build(design, key)
        # Offered like the others of its type, if the pins are the same
        names = [p.name.upper() for p in design.symbol.pins]
        kind = design.type if design.type in KINDS and names == list(KINDS[design.type].pins) else ""
        symbol = replace(design.symbol, name=key, attributes={
            "Value": key, "Prefix": "X", "Description": design.info})
        group = design.group.strip() or "My parts"
        part = Part(id=key, title=design.title, category=group, symbol=key, value=key,
                    family=self.parts[KINDS[kind].generic].family if kind else "",
                    kind=kind, info=design.info, name=design.letter, source="own part",
                    type=design.type, author=design.author, date=design.date)
        design = replace(design, symbol=symbol)
        own.save({k: v for k, v in asdict(part).items() if v}, text, [], "", design.to_dict())
        self._insert(part, text, design)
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
        if self.designs.pop(key, None):
            symbols().remove(part.symbol)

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

    def alternatives(self, part: Part) -> list[Part]:
        """What can take its place: parts of the same type, or else of the family with the same pins."""
        family = [p for p in self.family(part) if p.kind == part.kind]
        if part.kind:
            return family
        pins = _pin_names(part)
        return [p for p in family if p is part or _pin_names(p) == pins]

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
            todo += self._used(text, name in self._own)
        return "\n".join(self.models[n] for n in self.models if n in wanted)

    @staticmethod
    def _used(text: str, transistors: bool = True) -> list[str]:
        """The words of a model that can be names of other models."""
        inside = {w.lower() for w in re.findall(r"^\.(?:model|subckt)\s+(\S+)", text, re.I | re.M)}
        letters = "xdqmj" if transistors else "x"
        return [w for line in text.lower().splitlines() if line and line[0] in letters
                for w in line.split()[1 if line[0] == "x" else 3:] if "=" not in w and w not in inside]

    def header(self, model: str) -> list[str]:
        """The words of the .subckt line, in lower case; empty for a .model."""
        lines = [line for line in self.models.get(model.lower(), "").split("\n")[:2]
                 if line.lower().startswith(".subckt")]
        return lines[0].lower().split() if lines else []

    def is_subckt(self, model: str) -> bool:
        return bool(self.header(model))

    def parameters(self, model: str) -> dict[str, str]:
        """The parameters of a subcircuit with their defaults."""
        lines = self.models.get(model.lower(), "").split("\n")
        drawn = model.lower() in (key.lower() for key in self.designs)
        first = lines[1] if drawn and len(lines) > 1 else lines[0]      # after the mark of the file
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


def _pin_names(part: Part) -> list[str]:
    symbol = symbols().get(part.symbol)
    return sorted(pin.name.lower() for pin in symbol.pins) if symbol else []


@lru_cache(maxsize=1)
def library() -> Library:
    return Library()


@lru_cache(maxsize=1)
def symbols() -> SymbolStore:
    return SymbolStore(FOLDER / "symbols")


__all__ = ["KINDS", "SPECS", "Design", "DesignError", "Kind", "Library", "Offer", "Part", "Spec",
           "library", "symbols"]
