"""Normalize current Tarkov.dev ammunition records for the ballistic UI."""
from __future__ import annotations
import math


def ammunition_items(items):
    """Extract real ammunition records without inventing missing ballistic values."""
    result = []
    for item in items or []:
        if not isinstance(item, dict) or "ammo" not in (item.get("types") or []):
            continue
        props = item.get("properties") or {}
        if not isinstance(props, dict):
            props = {}
        velocity = props.get("initialSpeed")
        if velocity is None:
            velocity = item.get("initialSpeed")
        bc = props.get("ballisticCoeficient")
        if bc is None:
            bc = props.get("ballisticCoefficient")
        result.append({
            "id": str(item.get("id") or ""),
            "name": str(item.get("name") or item.get("shortName") or "Unnamed ammunition"),
            "caliber": str(props.get("caliber") or item.get("caliber") or "Unknown caliber"),
            "velocity_mps": _bounded_positive_number(velocity, 2000.0),
            "bc": _bounded_number(bc, .05, 2.0),
            "damage": _nonnegative_number(props.get("damage")),
            "penetration": _nonnegative_number(props.get("penetrationPower")),
            "armor_damage_pct": _armor_damage(props.get("armorDamage")),
            "penetration_deviation": _nonnegative_number(props.get("penetrationPowerDeviation")),
            "penetration_chance": _probability(props.get("penetrationChance")),
            "ricochet_chance": _probability(props.get("ricochetChance")),
            "accuracy_modifier": _number(props.get("accuracyModifier")),
            "recoil_modifier": _number(props.get("recoilModifier")),
            "fragmentation_chance": _probability(props.get("fragmentationChance")),
            "projectile_count": _positive_integer(props.get("projectileCount")),
            "bullet_mass_g": _positive_number(props.get("bulletMassGrams")),
            "bullet_diameter_mm": _positive_number(props.get("bulletDiameterMilimeters")),
            "source": "Tarkov.dev live item data",
            "data_status": "live",
        })
    return sorted(result, key=lambda entry: entry["name"].casefold())


def compatible_ammunition(weapon, ammunition):
    """Filter ammo by explicit weapon allowedAmmo IDs when that list exists."""
    props = (weapon or {}).get("properties") or {}
    if not isinstance(props, dict):
        return list(ammunition or [])
    allowed = props.get("allowedAmmo") or []
    if not isinstance(allowed, list):
        allowed = []
    allowed_ids = {
        str(value.get("id") or value.get("_id") or "") if isinstance(value, dict) else str(value)
        for value in allowed
    }
    allowed_ids.discard("")
    if not allowed_ids:
        return list(ammunition or [])
    return [
        ammo for ammo in (ammunition or [])
        if str(ammo.get("id") or "") in allowed_ids or ammo.get("data_status") == "user"
    ]


def merge_ammunition(live, user):
    """Prefer current API values; retain user-entered rounds absent from live data."""
    merged = [item for item in (live or []) if isinstance(item, dict)]
    live_ids = {str(item.get("id")) for item in merged if item.get("id")}
    live_names = {str(item.get("name") or "").casefold() for item in merged}
    for item in user or []:
        if not isinstance(item, dict):
            continue
        if item.get("id") and str(item["id"]) in live_ids:
            continue
        if str(item.get("name") or "").casefold() in live_names:
            continue
        entry = dict(item)
        entry["name"] = str(entry.get("name") or "User ammunition").strip()
        entry["caliber"] = str(entry.get("caliber") or "Unknown caliber").strip()
        # Persisted/manual records are untrusted input just like the live feed.
        # Normalize numeric fields before the UI or ballistic engine sees them.
        entry["velocity_mps"] = _bounded_positive_number(entry.get("velocity_mps"), 2000.0)
        entry["bc"] = _bounded_number(entry.get("bc"), .05, 2.0)
        entry["damage"] = _nonnegative_number(entry.get("damage"))
        entry["penetration"] = _nonnegative_number(entry.get("penetration"))
        entry["armor_damage_pct"] = _armor_damage(entry.get("armor_damage_pct"))
        entry["penetration_deviation"] = _nonnegative_number(entry.get("penetration_deviation"))
        entry["penetration_chance"] = _probability(entry.get("penetration_chance"))
        entry["accuracy_modifier"] = _number(entry.get("accuracy_modifier"))
        entry["recoil_modifier"] = _number(entry.get("recoil_modifier"))
        entry["ricochet_chance"] = _probability(entry.get("ricochet_chance"))
        entry["fragmentation_chance"] = _probability(entry.get("fragmentation_chance"))
        entry["projectile_count"] = _positive_integer(entry.get("projectile_count"))
        entry["bullet_mass_g"] = _positive_number(entry.get("bullet_mass_g"))
        entry["bullet_diameter_mm"] = _positive_number(entry.get("bullet_diameter_mm"))
        entry["data_status"] = "user"
        merged.append(entry)
    return sorted(merged, key=lambda entry: str(entry.get("name") or "").casefold())


def _number(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(value) if value is not None else None
    except (TypeError, ValueError, OverflowError):
        return None
    return number if number is not None and math.isfinite(number) else None


def _positive_number(value):
    number = _number(value)
    return number if number is not None and number > 0 else None


def _nonnegative_number(value):
    number = _number(value)
    return number if number is not None and number >= 0 else None


def _probability(value):
    """Accept only source probabilities in [0, 1]; never guess percent units."""
    number = _number(value)
    return number if number is not None and 0 <= number <= 1 else None


def _positive_integer(value):
    number = _number(value)
    if number is None or not number.is_integer() or not 1 <= number <= 100:
        return None
    return int(number)


def _armor_damage(value):
    number = _number(value)
    return number if number is not None and 0 <= number <= 200 else None


def _bounded_positive_number(value, maximum):
    number = _positive_number(value)
    return number if number is not None and number <= maximum else None


def _bounded_number(value, minimum, maximum):
    number = _number(value)
    return number if number is not None and minimum <= number <= maximum else None
