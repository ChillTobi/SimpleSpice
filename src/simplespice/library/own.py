"""The models that the user has added: files of their own, and those of the manufacturers.

They are kept outside of the program, one JSON file for each part, so an update does not
touch them. SimpleSpice does not come with models of manufacturers, because their licenses
seldom allow to pass them on: they are downloaded from the manufacturer.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

from .modelfile import (
    MAX_SIZE,
    Model,
    ModelFileError,
    bundle,
    main_models,
    read_models,
    unpack,
)


def folder() -> Path:
    if given := os.environ.get("SIMPLESPICE_MODELS"):
        return Path(given)
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming"
        return Path(base) / "SimpleSpice" / "models"
    base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(base) / "simplespice" / "models"


def load() -> list[tuple[dict, str, dict | None]]:
    """(fields of the part, model, what was drawn in the part editor) of each file.

    A damaged one is left out."""
    found = []
    try:
        paths = sorted(folder().glob("*.json"))
    except OSError:
        return []
    for path in paths:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            part, text = data["part"], data["model"]
            if isinstance(part, dict) and isinstance(text, str) and part.get("id") == path.stem:
                found.append((part, text, data.get("design")))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return found


def save(part: dict, text: str, notes: list[str], source: str, design: dict | None = None) -> None:
    path = folder() / f"{part['id']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"part": part, "source": source, "notes": notes, "model": text}
    if design:
        data["design"] = design
    new = path.with_suffix(".new")
    new.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    new.replace(path)


def remove(key: str) -> None:
    (folder() / f"{key}.json").unlink(missing_ok=True)


def safe_name(text: str) -> str:
    """A name for a model and a file."""
    return re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_")


def download(url: str) -> bytes:
    if not url.startswith("https://"):
        raise ModelFileError("Models are only downloaded over https.")
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible)"})
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            data = answer.read(MAX_SIZE + 1)
    except (OSError, ValueError) as error:
        reason = getattr(error, "reason", None) or error
        raise ModelFileError(f"The model could not be downloaded: {reason}") from error
    if len(data) > MAX_SIZE:
        raise ModelFileError("The file is too big for a model.")
    if re.match(rb"\s*<(?:!doctype|html)", data[:200], re.I):
        raise ModelFileError("The manufacturer's site sent a web page and not the model.")
    return data


def pick(data: bytes, name: str, wanted: str = "") -> tuple[list[Model], Model]:
    """The models of the file that has the wanted one, and this one."""
    problem: Exception | None = None
    for text in unpack(data, name).values():
        try:
            models = read_models(text)
        except ModelFileError as error:
            problem = problem or error
            continue
        for model in models if wanted else main_models(models):
            if not wanted or model.name.lower() == wanted.lower():
                return models, model
    raise problem if isinstance(problem, ModelFileError) and not wanted else ModelFileError(
        f"The model {wanted} is not in the file." if wanted else "There is no model in the file.")


__all__ = ["bundle", "download", "folder", "load", "pick", "remove", "safe_name", "save"]
