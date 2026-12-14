"""Scope-over-bore geometry helpers."""
import math

def calculate_height_over_bore(rail_to_bore_mm, ring_height_mm, scope_tube_diameter_mm):
    """Return bore-center to optic-center distance in millimetres.

    Ring height is measured from the receiver rail surface to the bottom of the
    scope tube. The tube radius locates its centerline.
    """
    if any(isinstance(value, bool) for value in (
        rail_to_bore_mm, ring_height_mm, scope_tube_diameter_mm
    )):
        raise ValueError("HOB dimensions must be numeric millimetres, not booleans.")
    try:
        rail, ring, tube = (float(v) for v in (rail_to_bore_mm, ring_height_mm, scope_tube_diameter_mm))
    except (TypeError, ValueError) as exc:
        raise ValueError("HOB dimensions must be numeric millimetres.") from exc
    if not all(math.isfinite(value) for value in (rail, ring, tube)):
        raise ValueError("HOB dimensions must be finite numbers.")
    if min(rail, ring, tube) < 0:
        raise ValueError("HOB dimensions cannot be negative.")
    return rail + ring + tube / 2.0



def normalize_weapon_geometry(record):
    """Return bounded, finite saved HOB dimensions or safe UI defaults."""
    if not isinstance(record, dict):
        record = {}

    def dimension(key, default, maximum):
        if isinstance(record.get(key), bool):
            return default
        try:
            value = float(record.get(key, default))
        except (TypeError, ValueError, OverflowError):
            return default
        if not math.isfinite(value) or not 0 <= value <= maximum:
            return default
        return value

    rail = dimension("rail_to_bore_mm", 0.0, 150.0)
    ring = dimension("ring_height_mm", 10.0, 100.0)
    tube = dimension("scope_tube_diameter_mm", 30.0, 40.0)
    supported_tubes = (25.4, 30.0, 34.0, 35.0)
    tube = min(supported_tubes, key=lambda size: abs(size - tube))
    return {
        "rail_to_bore_mm": rail,
        "ring_height_mm": ring,
        "scope_tube_diameter_mm": tube,
    }
