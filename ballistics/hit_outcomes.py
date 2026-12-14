"""Transparent presentation helpers for ammunition hit-event stats.

The game-data feed publishes fragmentation and ricochet probabilities, but does
not publish enough of the complete hit-resolution algorithm to combine these
events into authoritative damage. This module reports source probabilities and
a binomial multi-projectile fragmentation estimate without inventing damage.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class AmmoHitOutcomes:
    projectile_count: int
    projectile_count_assumed: bool
    fragmentation_chance_per_projectile_pct: float | None
    expected_fragments_per_shot: float | None
    at_least_one_fragment_pct: float | None
    ricochet_chance_per_projectile_pct: float | None


def _probability(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(number) or not 0.0 <= number <= 1.0:
        return None
    return number


def estimate_ammo_hit_outcomes(ammunition):
    """Summarize live ammo event chances; unknown or malformed values stay unknown.

    Fragmentation is modeled independently for each projectile only to estimate
    the chance of one or more fragments in a multi-projectile shot. This does
    not model fragment damage, hitbox selection, armor interaction, or BSG's
    event ordering. Missing projectile count defaults to one projectile and is
    explicitly marked as an assumption.
    """
    ammunition = ammunition if isinstance(ammunition, dict) else {}
    raw_count = ammunition.get("projectile_count")
    assumed = raw_count is None
    if assumed or isinstance(raw_count, bool):
        count = 1
        assumed = True
    else:
        try:
            numeric_count = float(raw_count)
            if (not math.isfinite(numeric_count) or not numeric_count.is_integer()
                    or not 1 <= numeric_count <= 100):
                count = 1
                assumed = True
            else:
                count = int(numeric_count)
        except (TypeError, ValueError, OverflowError):
            count = 1
            assumed = True

    fragmentation = _probability(ammunition.get("fragmentation_chance"))
    ricochet = _probability(ammunition.get("ricochet_chance"))
    if fragmentation is None:
        expected_fragments = None
        at_least_one = None
    else:
        expected_fragments = count * fragmentation
        at_least_one = (1.0 - (1.0 - fragmentation) ** count) * 100.0

    return AmmoHitOutcomes(
        projectile_count=count,
        projectile_count_assumed=assumed,
        fragmentation_chance_per_projectile_pct=(
            None if fragmentation is None else fragmentation * 100.0
        ),
        expected_fragments_per_shot=expected_fragments,
        at_least_one_fragment_pct=at_least_one,
        ricochet_chance_per_projectile_pct=(
            None if ricochet is None else ricochet * 100.0
        ),
    )
