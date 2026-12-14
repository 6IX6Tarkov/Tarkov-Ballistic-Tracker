"""Scope-over-bore geometry helpers."""
import math

def calculate_height_over_bore(rail_to_bore_mm, ring_height_mm, scope_tube_diameter_mm):
    """Return bore-center to optic-center distance in millimetres.

    Ring height is measured from the receiver rail surface to the bottom of the
    scope tube. The tube radius locates its centerline.
    """
    try:
        rail, ring, tube = (float(v) for v in (rail_to_bore_mm, ring_height_mm, scope_tube_diameter_mm))
    except (TypeError, ValueError) as exc:
        raise ValueError("HOB dimensions must be numeric millimetres.") from exc
    if not all(math.isfinite(value) for value in (rail, ring, tube)):
        raise ValueError("HOB dimensions must be finite numbers.")
    if min(rail, ring, tube) < 0:
        raise ValueError("HOB dimensions cannot be negative.")
    return rail + ring + tube / 2.0
