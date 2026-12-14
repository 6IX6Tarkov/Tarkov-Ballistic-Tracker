"""Tarkov.dev item data and strict recursive attachment compatibility helpers."""
from __future__ import annotations

import json
import os
import tempfile
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API_BASE = "https://json.tarkov.dev"
CACHE_TTL_SECONDS = 12 * 60 * 60
REQUEST_TIMEOUT_SECONDS = 20
REQUEST_ATTEMPTS = 2


def _request_json(url):
    """Fetch a Tarkov.dev JSON feed with bounded retries and timeouts."""
    last_error = None
    for attempt in range(REQUEST_ATTEMPTS):
        try:
            request = urllib.request.Request(url, headers={
                "User-Agent": "TarkovBallisticTracker/1.1",
                "Accept": "application/json",
            })
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if not isinstance(payload, (dict, list)):
                raise ValueError(f"Unexpected JSON payload from {url}")
            return payload
        except Exception as exc:
            last_error = exc
            if attempt + 1 < REQUEST_ATTEMPTS:
                time.sleep(1.0 * (attempt + 1))
    raise RuntimeError(f"Could not download {url} after {REQUEST_ATTEMPTS} attempts: {last_error}") from last_error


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
        items.append(_translate(raw, translations))
    return items


def _reject_cache_constant(value):
    raise ValueError(f"Non-standard JSON numeric constant: {value}")


def _read_cache(cache_path, expected_mode=None):
    try:
        payload = json.loads(
            cache_path.read_text(encoding="utf-8"),
            parse_constant=_reject_cache_constant,
        )
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    if expected_mode is not None and payload.get("game_mode") != expected_mode:
        return None
    items = payload.get("items")
    if (not isinstance(items, list) or not items
            or any(not isinstance(item, dict) or not item.get("id") for item in items)):
        return None
    fetched_at = payload.get("fetched_at")
    try:
        fetched = datetime.fromisoformat(str(fetched_at).replace("Z", "+00:00"))
        if fetched.tzinfo is None:
            fetched = fetched.replace(tzinfo=timezone.utc)
        age = max(0.0, (datetime.now(timezone.utc) - fetched.astimezone(timezone.utc)).total_seconds())
        fresh = age <= CACHE_TTL_SECONDS
    except (TypeError, ValueError, OverflowError):
        fetched_at, fresh = None, False
    return {"items": items, "fetched_at": fetched_at, "fresh": fresh}


def _annotate_cache(items, fetched_at, stale, cache_warning=None):
    annotated = []
    for raw in items:
        item = dict(raw)
        item["_cache_stale"] = bool(stale)
        item["_cache_fetched_at"] = fetched_at
        item["_cache_warning"] = cache_warning
        annotated.append(item)
    return annotated


def _write_cache(cache_path, game_mode, items, fetched_at):
    payload = {
        "game_mode": game_mode,
        "fetched_at": fetched_at,
        "items": items,
    }
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=str(cache_path.parent),
            prefix=cache_path.name + ".", suffix=".tmp", delete=False
        ) as handle:
            temporary_path = Path(handle.name)
            json.dump(payload, handle, allow_nan=False)
            handle.flush()
            os.fsync(handle.fileno())
        temporary_path.replace(cache_path)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


def load_parts(cache_path: Path, game_mode: str = "PVP", refresh: bool = False):
    """Load game items, refresh cache older than 12 hours, and flag stale fallback."""
    cache_path = Path(cache_path)
    mode = "pve" if str(game_mode).upper() == "PVE" else "regular"
    cached = _read_cache(cache_path, mode)
    if not refresh and cached and cached["fresh"]:
        return _annotate_cache(cached["items"], cached["fetched_at"], False)

    try:
        raw_items = _request_json(f"{API_BASE}/{mode}/items")
        raw_translations = _request_json(f"{API_BASE}/{mode}/items_en")
        translations = _data_mapping(raw_translations)
        items = _items_from_payload(raw_items, translations)
        if not items:
            raise ValueError("Tarkov.dev returned no usable item records; response shape may have changed.")
        fetched_at = datetime.now(timezone.utc).isoformat()
        try:
            _write_cache(cache_path, mode, items, fetched_at)
            cache_warning = None
        except (OSError, TypeError, ValueError) as cache_exc:
            # Fresh API data remains usable even when local persistence fails.
            cache_warning = f"{type(cache_exc).__name__}: {cache_exc}"
        return _annotate_cache(items, fetched_at, False, cache_warning)
    except Exception as exc:
        if cached:
            return _annotate_cache(cached["items"], cached["fetched_at"], True)
        raise RuntimeError(f"Game data download failed ({type(exc).__name__}): {exc}") from exc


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
    if not isinstance(slot, dict):
        return []
    filters = slot.get("filters")
    if not isinstance(filters, dict):
        return []
    items = items if isinstance(items, list) else []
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
        if candidate_id in allowed_items or categories & allowed_categories:
            result.append(candidate)
    return sorted(result, key=lambda item: str(item.get("name") or item.get("shortName") or "").casefold())


def item_conflicts(first, second, first_slot_id=None, second_slot_id=None):
    """Return whether two live item records or their occupied slots conflict."""
    first_id, second_id = _id(first), _id(second)
    if not first_id or not second_id:
        return False
    first_conflicts = {_id(value) for value in (first or {}).get("conflictingItems") or []}
    second_conflicts = {_id(value) for value in (second or {}).get("conflictingItems") or []}
    if second_id in first_conflicts or first_id in second_conflicts:
        return True
    first_slots = {_id(value) for value in (first or {}).get("conflictingSlotIds") or []}
    second_slots = {_id(value) for value in (second or {}).get("conflictingSlotIds") or []}
    return (
        (second_slot_id is not None and str(second_slot_id) in first_slots)
        or (first_slot_id is not None and str(first_slot_id) in second_slots)
    )


def filter_conflicting_items(candidates, selected_items, candidate_slot_id=None):
    """Exclude candidates with explicit item or occupied-slot conflicts."""
    selected = []
    for entry in selected_items or []:
        if (isinstance(entry, tuple) and len(entry) == 2
                and isinstance(entry[0], dict)):
            selected.append(entry)
        elif isinstance(entry, dict):
            selected.append((entry, None))
    return [
        candidate for candidate in (candidates or [])
        if isinstance(candidate, dict)
        and not any(
            item_conflicts(candidate, installed, candidate_slot_id, installed_slot)
            for installed, installed_slot in selected
        )
    ]



def weapon_items(items):
    items = items if isinstance(items, list) else []
    return sorted(
        [item for item in items if isinstance(item, dict)
         and "gun" in (item.get("types") or [])],
        key=lambda item: str(item.get("name") or item.get("shortName") or "").casefold(),
    )


def attachment_slots(item):
    properties = (item or {}).get("properties") or {}
    if not isinstance(properties, dict):
        return []
    slots = properties.get("slots") or []
    if not isinstance(slots, list):
        return []
    return [
        slot for slot in slots
        if isinstance(slot, dict) and isinstance(slot.get("filters"), dict)
    ]


def item_id(item):
    return _id(item)
