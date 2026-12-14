"""Weapon build stat aggregation from Tarkov.dev item records."""
from __future__ import annotations
import math

def _number(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(value) if value is not None else None
    except (TypeError, ValueError, OverflowError):
        return None
    return number if number is not None and math.isfinite(number) else None

def _properties(item):
    value = (item or {}).get("properties")
    return value if isinstance(value, dict) else {}

def _part_stat(item, top_level_key, property_key):
    value = _number((item or {}).get(top_level_key))
    if value is not None:
        return value
    return _number(_properties(item).get(property_key))

def calculate_build_stats(weapon, selected_parts):
    """Return base/final/delta values and each installed part's contributions."""
    weapon = weapon or {}
    selected_parts = [part for part in (selected_parts or []) if isinstance(part, dict)]
    props = _properties(weapon)
    base_ergo = _number(props.get("ergonomics"))
    if base_ergo is None:
        base_ergo = _number(props.get("defaultErgonomics"))
    base_vertical = _number(props.get("recoilVertical"))
    if base_vertical is None:
        base_vertical = _number(props.get("defaultRecoilVertical"))
    base_horizontal = _number(props.get("recoilHorizontal"))
    if base_horizontal is None:
        base_horizontal = _number(props.get("defaultRecoilHorizontal"))
    base_weight = _number(weapon.get("weight"))
    if base_weight is None:
        base_weight = _number(props.get("defaultWeight"))
    ergo_delta = sum(_part_stat(p, "ergonomicsModifier", "ergonomics") or 0.0 for p in selected_parts)
    recoil_mod = sum(_part_stat(p, "recoilModifier", "recoilModifier") or 0.0 for p in selected_parts)
    accuracy_mod = sum(_part_stat(p, "accuracyModifier", "accuracyModifier") or 0.0 for p in selected_parts)
    # Tarkov weapon/part velocity stats are percentage modifiers, not m/s.
    weapon_velocity_mod = _part_stat(weapon, "velocity", "velocity") or 0.0
    attachment_velocity_mod = sum(
        _part_stat(part, "velocity", "velocity") or 0.0
        for part in selected_parts
    )
    velocity_mod = weapon_velocity_mod + attachment_velocity_mod
    added_weight = sum((_number(p.get("weight")) or 0.0) for p in selected_parts)
    final_ergo = None if base_ergo is None else base_ergo + ergo_delta
    final_vertical = None if base_vertical is None else base_vertical * (1.0 + recoil_mod)
    final_horizontal = None if base_horizontal is None else base_horizontal * (1.0 + recoil_mod)
    final_weight = None if base_weight is None else base_weight + added_weight
    breakdown = [{
        "name": p.get("name") or p.get("shortName") or p.get("id") or "Unknown part",
        "ergonomics": _part_stat(p, "ergonomicsModifier", "ergonomics") or 0.0,
        "recoil": _part_stat(p, "recoilModifier", "recoilModifier") or 0.0,
        "accuracy": _part_stat(p, "accuracyModifier", "accuracyModifier") or 0.0,
        "velocity_pct": _part_stat(p, "velocity", "velocity") or 0.0,
        "weight": _number(p.get("weight")) or 0.0,
    } for p in selected_parts]
    return {
        "ergonomics": {"base": base_ergo, "final": final_ergo, "delta": None if final_ergo is None else final_ergo - base_ergo},
        "vertical_recoil": {"base": base_vertical, "final": final_vertical, "delta": None if final_vertical is None else final_vertical - base_vertical},
        "horizontal_recoil": {"base": base_horizontal, "final": final_horizontal, "delta": None if final_horizontal is None else final_horizontal - base_horizontal},
        "weight": {"base": base_weight, "final": final_weight, "delta": None if final_weight is None else final_weight - base_weight},
        "accuracy_modifier": {"base": 0.0, "final": accuracy_mod, "delta": accuracy_mod},
        "recoil_modifier": recoil_mod,
        "weapon_velocity_modifier_pct": weapon_velocity_mod,
        "attachment_velocity_modifier_pct": attachment_velocity_mod,
        "muzzle_velocity_modifier_pct": velocity_mod,
        "part_breakdown": breakdown,
        "selected_parts": len(selected_parts),
    }
