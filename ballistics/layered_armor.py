"""Configurable sequential armor model.

Per-layer penetration loss is an explicit calibration input. It defaults to
zero because BSG's exact per-layer loss formula is not public; no hidden
coefficient is fabricated. Probabilities and damage remain community-derived
approximations rather than BSG source behavior.
"""
from dataclasses import dataclass
import math
from .penetration import calculate_armor_interaction, penetration_chance_bounds_pct


@dataclass(frozen=True)
class RepeatedHitRow:
    shot_number: int
    penetration_chance_pct: float
    penetration_chance_range_pct: tuple[float, float]
    expected_health_damage: float
    layer_durability_pct: tuple[float, ...]


@dataclass(frozen=True)
class LayeredArmorResult:
    total_penetration_chance_pct: float
    expected_health_damage: float
    expected_blunt_damage: float
    expected_damage_if_all_layers_penetrated: float
    layer_penetration_chances_pct: tuple[float, ...]
    expected_durability_loss: tuple[float, ...]
    coverage_pct: float
    total_penetration_chance_range_pct: tuple[float, float]
    layer_penetration_chance_ranges_pct: tuple[tuple[float, float], ...]
    layer_penetration_inputs: tuple[float, ...]
    layer_penetration_outputs: tuple[float, ...]


def calculate_layered_armor_interaction(
    penetration, damage, layers, coverage_pct=100.0, blunt_damage_pct=0.0,
    penetration_deviation=0.0
):
    """Estimate a projectile through ordered armor layers.

    Each layer may define penetration_loss_pct: a measured percentage loss
    applied after that layer is penetrated and before the next layer. The
    default is zero/unknown, not a claim that the game has no loss.
    """
    penetration = float(penetration)
    damage = float(damage)
    coverage = float(coverage_pct)
    blunt = float(blunt_damage_pct)
    deviation = float(penetration_deviation)
    values = (penetration, damage, coverage, blunt, deviation)
    if not all(math.isfinite(v) for v in values):
        raise ValueError("Armor interaction inputs must be finite.")
    if penetration < 0 or damage <= 0:
        raise ValueError("Ammo damage must be positive and penetration nonnegative.")
    if not 0 <= coverage <= 100:
        raise ValueError("Armor coverage must be between 0 and 100 percent.")
    if not 0 <= blunt <= 100:
        raise ValueError("Blunt damage percentage must be between 0 and 100.")
    if deviation < 0:
        raise ValueError("Penetration deviation must be finite and nonnegative.")
    if not layers:
        return LayeredArmorResult(
            100.0, damage, 0.0, damage, (), (), coverage,
            (100.0, 100.0), (), (), ()
        )

    probabilities, probability_ranges = [], []
    loss_pen, loss_block, damage_factors = [], [], []
    penetration_inputs, penetration_outputs = [], []
    current_penetration = penetration
    for layer in layers:
        loss_pct = float(layer.get("penetration_loss_pct", 0.0))
        if not math.isfinite(loss_pct) or not 0 <= loss_pct <= 100:
            raise ValueError("Per-layer penetration loss must be between 0 and 100 percent.")
        penetration_inputs.append(current_penetration)
        result = calculate_armor_interaction(
            current_penetration, damage, layer["armor_class"],
            layer["durability_pct"], layer.get("armor_damage_pct", 100),
            layer["material"]
        )
        probabilities.append(result.penetration_chance_pct / 100.0)
        probability_ranges.append(penetration_chance_bounds_pct(
            current_penetration, deviation, layer["armor_class"],
            layer["durability_pct"]))
        loss_pen.append(result.armor_durability_loss_if_penetrates)
        loss_block.append(result.armor_durability_loss_if_blocked)
        damage_factors.append(result.damage_after_penetration / damage)
        current_penetration *= 1.0 - loss_pct / 100.0
        penetration_outputs.append(current_penetration)

    survive = 1.0
    damage_scale = 1.0
    expected_armored_damage = 0.0
    expected_blunt = 0.0
    expected_losses = [0.0] * len(layers)
    for i, probability in enumerate(probabilities):
        reach = survive
        expected_losses[i] += reach * (
            probability * loss_pen[i] + (1.0 - probability) * loss_block[i]
        )
        blocked_blunt = reach * (1.0 - probability) * damage_scale * blunt / 100.0
        expected_blunt += blocked_blunt
        expected_armored_damage += blocked_blunt
        damage_scale *= damage_factors[i]
        survive *= probability
    expected_armored_damage += survive * damage_scale * damage

    coverage_fraction = coverage / 100.0
    uncovered = 1.0 - coverage_fraction
    expected_health = uncovered * damage + coverage_fraction * expected_armored_damage
    expected_blunt *= coverage_fraction
    full_penetration = uncovered + coverage_fraction * survive
    low_survive = math.prod(bounds[0] / 100.0 for bounds in probability_ranges)
    high_survive = math.prod(bounds[1] / 100.0 for bounds in probability_ranges)
    total_range = (
        uncovered + coverage_fraction * low_survive,
        uncovered + coverage_fraction * high_survive,
    )
    expected_losses = [value * coverage_fraction for value in expected_losses]
    return LayeredArmorResult(
        total_penetration_chance_pct=full_penetration * 100.0,
        expected_health_damage=expected_health,
        expected_blunt_damage=expected_blunt,
        expected_damage_if_all_layers_penetrated=damage_scale * damage,
        layer_penetration_chances_pct=tuple(p * 100 for p in probabilities),
        expected_durability_loss=tuple(expected_losses),
        coverage_pct=coverage,
        total_penetration_chance_range_pct=(total_range[0] * 100, total_range[1] * 100),
        layer_penetration_chance_ranges_pct=tuple(probability_ranges),
        layer_penetration_inputs=tuple(penetration_inputs),
        layer_penetration_outputs=tuple(penetration_outputs),
    )


def simulate_repeated_hits(
    penetration, damage, layers, shots=5, coverage_pct=100.0,
    blunt_damage_pct=0.0, penetration_deviation=0.0
):
    """Expected-value repeated-hit model with explicitly calibrated layer loss.

    Each layer needs max_durability in points. Armor penetration power is
    reduced between layers only when a user supplies penetration_loss_pct.
    Durability is updated by expected loss, not randomized shot outcomes.
    """
    if isinstance(shots, bool) or int(shots) != shots or not 1 <= int(shots) <= 100:
        raise ValueError("Shot count must be an integer from 1 to 100.")
    current = []
    for layer in layers:
        maximum = float(layer.get("max_durability", 0))
        if not math.isfinite(maximum) or maximum <= 0:
            raise ValueError("Every layer needs a verified positive maximum durability.")
        item = dict(layer)
        item["durability_pct"] = float(layer["durability_pct"])
        current.append(item)
    history = []
    for number in range(1, int(shots) + 1):
        result = calculate_layered_armor_interaction(
            penetration, damage, current, coverage_pct, blunt_damage_pct,
            penetration_deviation
        )
        history.append(RepeatedHitRow(
            shot_number=number,
            penetration_chance_pct=result.total_penetration_chance_pct,
            penetration_chance_range_pct=result.total_penetration_chance_range_pct,
            expected_health_damage=result.expected_health_damage,
            layer_durability_pct=tuple(layer["durability_pct"] for layer in current),
        ))
        for index, layer in enumerate(current):
            loss = result.expected_durability_loss[index]
            maximum = float(layer["max_durability"])
            layer["durability_pct"] = max(
                0.0, layer["durability_pct"] - loss / maximum * 100.0
            )
    return tuple(history)
