from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any


def normalize_ammo_query(value: str) -> str:
    """Normalize a search query without changing the canonical in-game label."""
    value = unicodedata.normalize("NFKC", value).casefold()
    return re.sub(r"[^a-z0-9]+", "", value)


def load_ammunition(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    ammunition = payload.get("ammunition", [])
    if not isinstance(ammunition, list):
        raise ValueError("Ammunition catalogue must contain a list.")
    seen: dict[str, str] = {}
    for item in ammunition:
        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Every ammunition entry needs an English in-game display name.")
        if any("\\u0400" <= char <= "\\u04ff" for char in name):
            raise ValueError(f"Displayed ammunition name must be English/transliterated: {name}")
        for term in [name, *item.get("aliases", [])]:
            key = normalize_ammo_query(str(term))
            if key in seen and seen[key] != name:
                raise ValueError(f"Duplicate ammunition search term '{term}' for {seen[key]} and {name}.")
            seen[key] = name
    return ammunition


def build_ammo_search_index(ammunition: list[dict[str, Any]]) -> dict[str, int]:
    """Map canonical names and aliases to catalogue indices; display names stay untouched."""
    index: dict[str, int] = {}
    for position, item in enumerate(ammunition):
        for term in [item["name"], *item.get("aliases", [])]:
            index[normalize_ammo_query(str(term))] = position
    return index
