"""Tarkov.dev weapon-part data and strict attachment compatibility helpers."""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

API_URLS = {
    "PVP": "https://json.tarkov.dev/regular/items_en",
    "PVE": "https://json.tarkov.dev/pve/items_en",
}


def _items_from_payload(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("items", "data", "results"):
            value = payload.get(key)
            if isinstance(value, list):
                return value
            if isinstance(value, dict):
                nested = value.get("items")
                if isinstance(nested, list):
                    return nested
    return []


def load_parts(cache_path: Path, game_mode: str = "PVP", refresh: bool = False):
    """Load cached game data, optionally refreshing from Tarkov.dev."""
    cache_path = Path(cache_path)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    mode = "PVE" if str(game_mode).upper() == "PVE" else "PVP"
    if refresh or not cache_path.exists():
        request = urllib.request.Request(
            API_URLS[mode],
            headers={"User-Agent": "TarkovBallisticTracker/1.0"},
        )
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
        items = _items_from_payload(payload)
        if not items:
            raise ValueError("The game-data service returned no item records.")
        cache_path.write_text(json.dumps({"game_mode": mode, "items": items}), encoding="utf-8")
        return items
    payload = json.loads(cache_path.read_text(encoding="utf-8"))
    return _items_from_payload(payload)


def _id(value):
    if isinstance(value, dict):
        return str(value.get("id") or value.get("_id") or "")
    return str(value or "")


def _slot_text(slot):
    return " ".join(str(slot.get(key) or "") for key in ("id", "name", "nameId")).casefold()


def _item_categories(item):
    values = []
    for category in item.get("categories") or []:
        values.append(_id(category))
        if isinstance(category, dict):
            values.extend([str(category.get("name") or "").casefold(),
                           str(category.get("normalizedName") or "").casefold()])
    category = item.get("category")
    if category:
        values.append(_id(category))
        if isinstance(category, dict):
            values.extend([str(category.get("name") or "").casefold(),
                           str(category.get("normalizedName") or "").casefold()])
    return {value for value in values if value}


def _slot_accepts(slot, candidate):
    filters = slot.get("filters") or {}
    candidate_id = _id(candidate)
    allowed = filters.get("allowedItems") or []
    excluded = {_id(value) for value in filters.get("excludedItems") or []}
    if candidate_id and candidate_id in excluded:
        return False
    if allowed:
        allowed_ids = {_id(value) for value in allowed}
        return bool(candidate_id and candidate_id in allowed_ids)
    allowed_categories = filters.get("allowedCategories") or []
    if allowed_categories:
        allowed_ids = {_id(value) for value in allowed_categories}
        return bool(_item_categories(candidate) & allowed_ids)
    # No positive allow-list means we cannot prove compatibility.
    return False


def compatible_parts(parent, items, slot_keywords):
    """Return only items explicitly allowed by a matching parent slot."""
    if not parent:
        return []
    properties = parent.get("properties") or {}
    slots = properties.get("slots") or []
    keywords = tuple(word.casefold() for word in slot_keywords)
    matching_slots = [slot for slot in slots
                      if any(word in _slot_text(slot) for word in keywords)]
    if not matching_slots:
        return []
    result = []
    seen = set()
    for candidate in items:
        candidate_id = _id(candidate)
        if not candidate_id or candidate_id in seen:
            continue
        if any(_slot_accepts(slot, candidate) for slot in matching_slots):
            result.append(candidate)
            seen.add(candidate_id)
    return sorted(result, key=lambda item: str(item.get("name") or "").casefold())


def weapon_items(items):
    return sorted(
        [item for item in items if "gun" in (item.get("types") or [])],
        key=lambda item: str(item.get("name") or "").casefold(),
    )


def barrel_items(weapon, items):
    return compatible_parts(weapon, items, ("barrel",))


def muzzle_items(barrel, items):
    return compatible_parts(barrel, items, ("muzzle", "suppressor", "flashhider", "flash hider"))
