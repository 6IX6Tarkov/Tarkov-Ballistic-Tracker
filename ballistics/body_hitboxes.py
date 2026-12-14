"""Known Tarkov body-hitbox penetration thresholds.

Battlestate's 0.14.6.0 notes publish a threshold of 20 for head,
forearm, shoulder, calf and thigh hitboxes. Other thresholds are not
published here and remain explicitly unknown.
"""
from dataclasses import dataclass
import math

KNOWN_BODY_HITBOX_THRESHOLDS = {
    "Head": 20.0,
    "Forearm": 20.0,
    "Shoulder": 20.0,
    "Calf": 20.0,
    "Thigh": 20.0,
    "Thorax": None,
    "Stomach": None,
    "Upper arm": None,
}


@dataclass(frozen=True)
class BodyHitboxResult:
    hitbox: str
    threshold: float | None
    penetration: float
    status: str


def evaluate_body_hitbox(penetration, hitbox, deviation=0.0):
    """Classify the published threshold check without guessing post-hit loss."""
    penetration = float(penetration)
    deviation = float(deviation)
    if not math.isfinite(penetration) or penetration < 0:
        raise ValueError("Penetration must be finite and nonnegative.")
    if not math.isfinite(deviation) or deviation < 0:
        raise ValueError("Penetration deviation must be finite and nonnegative.")
    if hitbox not in KNOWN_BODY_HITBOX_THRESHOLDS:
        raise ValueError("Unknown body hitbox.")
    threshold = KNOWN_BODY_HITBOX_THRESHOLDS[hitbox]
    if threshold is None:
        status = "Unknown — threshold not published"
    elif penetration - deviation >= threshold:
        status = "Guaranteed pass across deviation range"
    elif penetration + deviation < threshold:
        status = "Does not meet threshold across deviation range"
    elif penetration >= threshold:
        status = "Nominal pass; deviation may fall below threshold"
    else:
        status = "Nominal fail; deviation may reach threshold"
    return BodyHitboxResult(hitbox, threshold, penetration, status)
