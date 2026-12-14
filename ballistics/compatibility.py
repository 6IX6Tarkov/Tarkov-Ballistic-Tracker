"""Tarkov.dev item data and strict recursive attachment compatibility helpers."""
from __future__ import annotations

import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API_BASE = "https://json.tarkov.dev"


def _request_json(url):
    request = urllib.request.Request(url, headers={"User-Agent": "TarkovBallisticTracker/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def _data_mapping(payload):
    if not isinstance(payload, dict):
        return {}
    data = payload.get("data", payload)
    return data if isinstance(data, dict) else {}


def _translate(value, translations):
    if isinstance(value, str):
        return translations.get(value, value)
    if isinstance(value, list):
        return [_translate(entry, translations) for entry in value]
    if isinstance(value, dict):
        return {key: _translate(entry, translations) for key, entry in value.items()}
    return value


def _items_from_payload(payload, translations=None):
    translations = translations or {}
    data = payload if isinstance(payload, list) else _data_mapping(payload)
    if isinstance(data, dict):
        values = list(data.values())
    elif isinstance(data, list):
        values = data
    else:
        values = []
    items = []
    for raw in values:
        if not isinstance(raw, dict) or not raw.get("id"):
            continue
        item = _translate(raw, translations)
        # The API sometimes represents relation lists as IDs. Keep the original
        # IDs intact; compatibility is determined from the slot filters.
        items.append(item)
    return items


def load_parts(cache_path: Path, game_mode: str = "PVP", refresh: bool = False):
    """Load item records with English names, using a local cache."""
    cache_path = Path(cache_path)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    mode = "pve" if str(game_mode).upper() == "PVE" else "regular"
    if refresh or not cache_path.exists():
        raw_items = _request_json(f"{API_BASE}/{mode}/items")
        raw_translations = _request_json(f"{API_BASE}/{mode}/items_en")
        translations = _data_mapping(raw_translations)
        items = _items_from_payload(raw_items, translations)
        if not items:
            raise ValueError("Tarkov.dev returned no usable item records.")
        cache_path.write_text(json.dumps({
            "game_mode": mode,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "items": items,
        }), encoding="utf-8")
        return items
    payload = json.loads(cache_path.read_text(encoding="utf-8"))
    items = payload.get("items") if isinstance(payload, dict) else None
    if not isinstance(items, list) or not items:
        raise ValueError("The local item cache is empty or has an unsupported format. Refresh game data.")
    return items


def _id(value):
    if isinstance(value, dict):
        return str(value.get("id") or value.get("_id") or "")
    return str(value or "")


def _category_ids(item):
    values = set()
    categories = item.get("categories") or []
    if isinstance(categories, dict):
        categories = list(categories.values())
    for category in categories:
        category_id = _id(category)
        if category_id:
            values.add(category_id)
    category = item.get("category")
    category_id = _id(category)
    if category_id:
        values.add(category_id)
    return values


def slot_items(slot, items):
    """Return only items explicitly permitted by a Tarkov.dev slot filter."""
    filters = slot.get("filters") or {}
    allowed_items = {_id(value) for value in filters.get("allowedItems") or []}
    excluded_items = {_id(value) for value in filters.get("excludedItems") or []}
    allowed_categories = {_id(value) for value in filters.get("allowedCategories") or []}
    excluded_categories = {_id(value) for value in filters.get("excludedCategories") or []}
    allowed_items.discard("")
    excluded_items.discard("")
    allowed_categories.discard("")
    excluded_categories.discard("")
    if not allowed_items and not allowed_categories:
        return []
    result = []
    for candidate in items:
        candidate_id = _id(candidate)
        categories = _category_ids(candidate)
        if not candidate_id or candidate_id in excluded_items:
            continue
        if categories & excluded_categories:
            continue
        item_match = candidate_id in allowed_items
        category_match = bool(categories & allowed_categories)
        if item_match or category_match:
            result.append(candidate)
    return sorted(result, key=lambda item: str(item.get("name") or item.get("shortName") or "").casefold())


def weapon_items(items):
    return sorted(
        [item for item in items if "gun" in (item.get("types") or [])],
        key=lambda item: str(item.get("name") or item.get("shortName") or "").casefold(),
    )


def attachment_slots(item):
    properties = (item or {}).get("properties") or {}
    slots = properties.get("slots") or []
    return [slot for slot in slots if isinstance(slot, dict) and slot.get("filters") is not None]


def item_id(item):
    return _id(item)
