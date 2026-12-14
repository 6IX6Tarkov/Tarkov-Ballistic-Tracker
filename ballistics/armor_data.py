"""Normalize live Tarkov.dev armor and helmet item properties."""
from __future__ import annotations
import math


ARMOR_TYPES = {"armor", "armorPlate", "helmet", "glasses", "rig"}


def armor_items(items):
    result = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        raw_types = item.get("types") or []
        if isinstance(raw_types, str):
            raw_types = [raw_types]
        if not isinstance(raw_types, list):
            raw_types = []
        types = {
            str(value.get("id") or value.get("name") or "")
            if isinstance(value, dict) else str(value)
            for value in raw_types
        }
        if not types.intersection(ARMOR_TYPES):
            continue
        props = item.get("properties") or {}
        if not isinstance(props, dict):
            continue
        armor_class = _number(props.get("class"))
        durability = _number(props.get("durability"))
        if durability is not None and not 0 < durability <= 1000:
            durability = None
        material = props.get("material")
        if isinstance(material, dict):
            material = material.get("name") or material.get("id")
        zones = props.get("zones") or props.get("headZones") or []
        if isinstance(zones, list):
            zones = [
                str(zone.get("name") or zone.get("id") or zone.get("_id"))
                if isinstance(zone, dict) else str(zone)
                for zone in zones
                if (not isinstance(zone, dict) or zone.get("name") or zone.get("id") or zone.get("_id"))
            ]
        else:
            zones = []
        slots = props.get("armorSlots") or []
        blunt = _number(props.get("bluntThroughput"))
        if blunt is not None and 0 <= blunt <= 1:
            blunt *= 100
        if blunt is not None and not 0 <= blunt <= 100:
            blunt = None
        valid_class = (
            int(armor_class)
            if armor_class is not None and armor_class.is_integer()
            and 1 <= armor_class <= 6 else None
        )
        result.append({
            "id": str(item.get("id") or ""),
            "name": item.get("name") or item.get("shortName") or "Unnamed armor",
            "armor_class": valid_class,
            "durability": durability,
            "material": str(material or ""),
            "zones": zones,
            "armor_slots": slots if isinstance(slots, list) else [],
            "blunt_throughput_pct": blunt,
            "ricochet": {
                key: _number(props.get(key))
                for key in ("ricochetX", "ricochetY", "ricochetZ")
                if props.get(key) is not None
            },
            "source": "Tarkov.dev live armor item data",
        })
    return sorted(result, key=lambda entry: entry["name"].casefold())


def effective_coverage_pct(profile, selected_zone, manual_coverage_pct):
    """Return zero for a known body zone not protected by the selected armor."""
    coverage = _number(manual_coverage_pct)
    if coverage is None or not 0 <= coverage <= 100:
        raise ValueError("Manual armor coverage must be between 0 and 100 percent.")
    zones = (profile or {}).get("zones") or []
    if selected_zone and zones:
        if str(selected_zone).casefold() not in {str(zone).casefold() for zone in zones}:
            return 0.0
    return coverage


def _number(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(value) if value is not None else None
    except (TypeError, ValueError, OverflowError):
        return None
    return number if number is not None and math.isfinite(number) else None
