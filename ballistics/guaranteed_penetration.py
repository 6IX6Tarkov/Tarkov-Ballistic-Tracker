"""Battlestate-published guaranteed armor penetration check.

Patch 0.14.6.0 states that penetration is guaranteed when it is at least
15 points above effective armor durability. Intact effective durability is
approximately armor class * 10; damaged durability falls with remaining
durability points. This is a conservative threshold check, not a probability
curve or a replacement for the game's displayed penetration chance.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class GuaranteedPenetrationResult:
    effective_durability: float
    guaranteed_threshold: float
    penetration_low: float
    penetration_high: float
    status: str


def evaluate_guaranteed_armor_penetration(
    penetration, armor_class, durability_pct, deviation=0.0
):
    values = tuple(float(v) for v in (
        penetration, armor_class, durability_pct, deviation
    ))
    penetration, armor_class, durability_pct, deviation = values
    if not all(math.isfinite(v) for v in values):
        raise ValueError("Armor check inputs must be finite.")
    if penetration < 0 or deviation < 0:
        raise ValueError("Penetration and deviation must be nonnegative.")
    if not 1 <= armor_class <= 6:
        raise ValueError("Armor class must be between 1 and 6.")
    if not 0 <= durability_pct <= 100:
        raise ValueError("Durability must be between 0 and 100 percent.")

    effective = armor_class * 10.0 * durability_pct / 100.0
    guaranteed = effective + 15.0
    low, high = max(0.0, penetration - deviation), penetration + deviation
    if low >= guaranteed:
        status = "Guaranteed across penetration deviation"
    elif high < guaranteed:
        status = "Not guaranteed by the published +15 rule"
    else:
        status = "Deviation range crosses guaranteed threshold"
    return GuaranteedPenetrationResult(
        effective, guaranteed, low, high, status
    )
