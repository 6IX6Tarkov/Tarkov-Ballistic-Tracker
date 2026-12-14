"""Community-datamined single-layer Tarkov armor interaction approximation.

This is the single-layer probability/durability primitive used by the layered
armor wrapper. It is not the game's internal implementation and does not
resolve armor zones, hidden per-layer penetration loss, blunt damage, helmet
ricochet, or distance-adjusted ammunition stats by itself.
"""
from dataclasses import dataclass
import math

MATERIAL_DESTRUCTIBILITY = {
    # Material destructibility values from the community-documented Tarkov table.
    # Keep full precision: this directly scales modeled armor durability loss.
    "aramid": 0.1875,
    "uhmwpe": 0.3375,
    "combined": 0.375,
    "combined materials": 0.375,
    "titan": 0.4125,
    "aluminium": 0.45,
    "aluminum": 0.45,
    "armor steel": 0.525,
    "armored steel": 0.525,
    "ceramic": 0.60,
    "glass": 0.60,
}


@dataclass(frozen=True)
class ArmorResult:
    penetration_threshold: float
    penetration_chance_pct: float
    expected_penetrated_damage: float
    damage_after_penetration: float
    armor_durability_loss_if_penetrates: float
    armor_durability_loss_if_blocked: float


def penetration_threshold(armor_class, durability_pct):
    armor_class = float(armor_class)
    durability_pct = float(durability_pct)
    if (not math.isfinite(armor_class) or not armor_class.is_integer()
            or not 1 <= armor_class <= 6):
        raise ValueError("Armor class must be a whole number from 1 to 6.")
    if not math.isfinite(durability_pct) or not 0 <= durability_pct <= 100:
        raise ValueError("Durability must be between 0 and 100 percent.")
    return (121 - 5000 / (45 + 2 * durability_pct)) * armor_class / 10


def penetration_chance_pct(penetration, armor_class, durability_pct):
    penetration = float(penetration)
    if not math.isfinite(penetration) or penetration < 0:
        raise ValueError("Penetration power cannot be negative.")
    threshold = penetration_threshold(armor_class, durability_pct)
    if penetration >= threshold:
        denominator = .9 * threshold - penetration
        if abs(denominator) < 1e-12:
            return 100.0
        return min(100.0, max(0.0, 100 + penetration / denominator))
    if penetration > threshold - 15:
        return min(100.0, max(0.0, .4 * (threshold - penetration - 15) ** 2))
    return 0.0


def penetration_chance_bounds_pct(penetration, deviation, armor_class, durability_pct):
    """Bound chance across published +/- penetration deviation.

    The distribution within that interval is not published, so return endpoint
    bounds instead of assuming a uniform or normal probability distribution.
    """
    penetration = float(penetration)
    deviation = float(deviation)
    if not math.isfinite(penetration) or penetration < 0:
        raise ValueError("Penetration power cannot be negative.")
    if not math.isfinite(deviation) or deviation < 0:
        raise ValueError("Penetration deviation cannot be negative.")
    low = max(0.0, penetration - deviation)
    high = penetration + deviation
    return (penetration_chance_pct(low, armor_class, durability_pct),
            penetration_chance_pct(high, armor_class, durability_pct))


def _durability_loss(penetration, armor_class, armor_damage_pct,
                     destructibility, penetrated):
    ratio = penetration / armor_class * 10
    low, high = ((.5, .9) if penetrated else (.6, 1.1))
    multiplier = min(high, max(low, ratio))
    return max(1.0, penetration * armor_damage_pct / 100
               * multiplier * destructibility)


def calculate_armor_interaction(penetration, damage, armor_class,
                                durability_pct, armor_damage_pct=100,
                                material="ceramic"):
    values = (float(penetration), float(damage), float(armor_damage_pct))
    if not all(math.isfinite(v) and v >= 0 for v in values):
        raise ValueError("Ammo penetration, damage and armor damage must be nonnegative.")
    if damage <= 0:
        raise ValueError("Ammo damage must be greater than zero.")
    material_key = str(material).casefold()
    if material_key not in MATERIAL_DESTRUCTIBILITY:
        raise ValueError("Unknown armor material; provide a supported material.")
    threshold = penetration_threshold(armor_class, durability_pct)
    chance = penetration_chance_pct(penetration, armor_class, durability_pct)
    reduction_factor = min(1.0, max(.6, penetration / (threshold + 12)))
    return ArmorResult(
        penetration_threshold=threshold,
        penetration_chance_pct=chance,
        expected_penetrated_damage=damage * reduction_factor,
        damage_after_penetration=damage * reduction_factor,
        armor_durability_loss_if_penetrates=_durability_loss(
            penetration, armor_class, armor_damage_pct,
            MATERIAL_DESTRUCTIBILITY[material_key], True),
        armor_durability_loss_if_blocked=_durability_loss(
            penetration, armor_class, armor_damage_pct,
            MATERIAL_DESTRUCTIBILITY[material_key], False),
    )
