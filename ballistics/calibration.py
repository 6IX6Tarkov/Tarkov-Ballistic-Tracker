"""Validation helpers for persisted per-ammunition ballistic calibrations."""
import math


DEFAULT_DRAG_SCALE = 1.0
DEFAULT_DRAG_VELOCITY_EXPONENT = 2.0
DEFAULT_DAMAGE_FALLOFF_EXPONENT = .91
DEFAULT_PENETRATION_FALLOFF_EXPONENT = .75
DRAG_CALIBRATION_MODEL_VERSION = 2
TERMINAL_CALIBRATION_MODEL_VERSION = 1


def resolve_drag_calibration(record, ballistic_coefficient, muzzle_velocity_mps):
    """Return a saved drag fit only when BC and effective muzzle velocity match."""
    if not isinstance(record, dict):
        return DEFAULT_DRAG_SCALE, DEFAULT_DRAG_VELOCITY_EXPONENT, False
    try:
        ballistic_coefficient = float(ballistic_coefficient)
        muzzle_velocity_mps = float(muzzle_velocity_mps)
        scale = float(record["scale"])
        exponent = float(record["drag_velocity_exponent"])
        saved_bc = float(record["ballistic_coefficient"])
        saved_muzzle = float(record["muzzle_velocity_mps"])
        model_version = record.get("model_version")
        valid = (
            isinstance(model_version, int)
            and not isinstance(model_version, bool)
            and model_version == DRAG_CALIBRATION_MODEL_VERSION
            and math.isfinite(scale) and .001 <= scale <= 100.0
            and math.isfinite(exponent) and .5 <= exponent <= 4.0
            and math.isfinite(saved_bc) and saved_bc > 0
            and math.isfinite(ballistic_coefficient) and ballistic_coefficient > 0
            and math.isfinite(saved_muzzle) and saved_muzzle > 0
            and math.isfinite(muzzle_velocity_mps) and muzzle_velocity_mps > 0
            and math.isclose(saved_bc, ballistic_coefficient, rel_tol=1e-6, abs_tol=1e-6)
            and math.isclose(saved_muzzle, muzzle_velocity_mps, rel_tol=1e-5, abs_tol=1e-4)
        )
    except (KeyError, TypeError, ValueError, OverflowError):
        valid = False
        scale, exponent = DEFAULT_DRAG_SCALE, DEFAULT_DRAG_VELOCITY_EXPONENT
    if not valid:
        return DEFAULT_DRAG_SCALE, DEFAULT_DRAG_VELOCITY_EXPONENT, False
    return scale, exponent, True


def terminal_calibration_matches(
    record, base_damage, base_penetration, ballistic_coefficient,
    muzzle_velocity_mps, drag_scale, drag_velocity_exponent
):
    """Check every model input that a saved terminal-stat fit depends on."""
    if not isinstance(record, dict):
        return False
    model_version = record.get("model_version")
    if (not isinstance(model_version, int) or isinstance(model_version, bool)
            or model_version != TERMINAL_CALIBRATION_MODEL_VERSION):
        return False
    try:
        (base_damage, base_penetration, ballistic_coefficient,
         muzzle_velocity_mps, drag_scale, drag_velocity_exponent) = (
            float(value) for value in (
                base_damage, base_penetration, ballistic_coefficient,
                muzzle_velocity_mps, drag_scale, drag_velocity_exponent,
            )
        )
        values = (
            base_damage, base_penetration, ballistic_coefficient,
            muzzle_velocity_mps, drag_scale, drag_velocity_exponent,
        )
        if not all(math.isfinite(value) for value in values):
            return False
        if min(base_damage, base_penetration, ballistic_coefficient,
               muzzle_velocity_mps) <= 0:
            return False
        if not .001 <= drag_scale <= 100.0:
            return False
        if not .5 <= drag_velocity_exponent <= 4.0:
            return False
        comparisons = (
            ("base_damage", base_damage, 1e-6),
            ("base_penetration", base_penetration, 1e-6),
            ("ballistic_coefficient", ballistic_coefficient, 1e-6),
            ("muzzle_velocity_mps", muzzle_velocity_mps, 1e-5),
            ("drag_scale", drag_scale, 1e-5),
            ("drag_velocity_exponent", drag_velocity_exponent, 1e-5),
        )
        for key, current, tolerance in comparisons:
            saved = float(record[key])
            if not math.isfinite(saved) or not math.isclose(
                saved, current, rel_tol=tolerance, abs_tol=1e-6
            ):
                return False
        damage_exponent = float(record["damage_exponent"])
        penetration_exponent = float(record["penetration_exponent"])
        return (
            math.isfinite(damage_exponent) and damage_exponent >= 0
            and math.isfinite(penetration_exponent) and penetration_exponent >= 0
        )
    except (KeyError, TypeError, ValueError, OverflowError):
        return False


def resolve_terminal_falloff(record, base_damage, base_penetration,
                             ballistic_coefficient, muzzle_velocity_mps,
                             drag_scale, drag_velocity_exponent):
    """Return active falloff exponents and whether the saved fit is current."""
    valid = terminal_calibration_matches(
        record, base_damage, base_penetration, ballistic_coefficient,
        muzzle_velocity_mps, drag_scale, drag_velocity_exponent
    )
    if not valid:
        return (
            DEFAULT_DAMAGE_FALLOFF_EXPONENT,
            DEFAULT_PENETRATION_FALLOFF_EXPONENT,
            False,
        )
    return float(record["damage_exponent"]), float(record["penetration_exponent"]), True
