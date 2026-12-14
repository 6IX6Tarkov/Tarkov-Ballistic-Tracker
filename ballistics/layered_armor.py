"""Layered armor reference model built on the project's community armor approximation.

Coverage and blunt-damage fractions are explicit user inputs. Layer probabilities
are combined independently; the game may use more complex hitbox, plate, and
penetration rules. This is a configurable approximation, not BSG source code.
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


def calculate_layered_armor_interaction(
    penetration, damage, layers, coverage_pct=100.0, blunt_damage_pct=0.0,
    penetration_deviation=0.0
):
    """Estimate hit outcome through ordered armor layers and partial coverage.

    Each layer is a mapping with armor_class, durability_pct, material, and
    optional armor_damage_pct. Coverage represents the chance that the chosen
    hit zone is actually protected by this armor assembly.
    """
    coverage = float(coverage_pct)
    blunt = float(blunt_damage_pct)
    deviation = float(penetration_deviation)
    if not 0 <= coverage <= 100:
        raise ValueError("Armor coverage must be between 0 and 100 percent.")
    if not math.isfinite(deviation) or deviation < 0:
        raise ValueError("Penetration deviation must be finite and nonnegative.")
    if not 0 <= blunt <= 100:
        raise ValueError("Blunt damage percentage must be between 0 and 100.")
    if damage <= 0 or penetration < 0:
        raise ValueError("Ammo damage must be positive and penetration nonnegative.")
    if not layers:
        return LayeredArmorResult(100.0, float(damage), 0.0, float(damage), (), (), coverage, (100.0, 100.0), ())

    probabilities = []
    probability_ranges = []
    loss_pen, loss_block = [], []
    damage_factors = []
    for layer in layers:
        result = calculate_armor_interaction(
            penetration, damage, layer["armor_class"], layer["durability_pct"],
            layer.get("armor_damage_pct", 100), layer["material"]
        )
        p = result.penetration_chance_pct / 100.0
        probabilities.append(p)
        probability_ranges.append(penetration_chance_bounds_pct(
            penetration, deviation, layer["armor_class"], layer["durability_pct"]))
        loss_pen.append(result.armor_durability_loss_if_penetrates)
        loss_block.append(result.armor_durability_loss_if_blocked)
        damage_factors.append(
            result.damage_after_penetration / float(damage)
        )

    # Expected damage through ordered layers: a stopped projectile contributes
    # only the explicitly configured blunt fraction at that layer.
    survive = 1.0
    damage_scale = 1.0
    expected_armored_damage = 0.0
    expected_blunt = 0.0
    expected_losses = [0.0] * len(layers)
    for i, p in enumerate(probabilities):
        reach = survive
        expected_losses[i] += reach * (
            p * loss_pen[i] + (1.0 - p) * loss_block[i]
        )
        expected_blunt += reach * (1.0 - p) * damage_scale * blunt / 100.0
        expected_armored_damage += reach * (1.0 - p) * damage_scale * blunt / 100.0
        damage_scale *= damage_factors[i]
        survive *= p
    expected_armored_damage += survive * damage_scale * float(damage)

    coverage_fraction = coverage / 100.0
    uncovered = 1.0 - coverage_fraction
    expected_health = uncovered * float(damage) + coverage_fraction * expected_armored_damage
    expected_blunt *= coverage_fraction
    full_penetration = uncovered + coverage_fraction * survive
    low_survive = math.prod(bounds[0] / 100.0 for bounds in probability_ranges)
    high_survive = math.prod(bounds[1] / 100.0 for bounds in probability_ranges)
    total_range = (uncovered + coverage_fraction * low_survive,
                   uncovered + coverage_fraction * high_survive)
    expected_losses = [v * coverage_fraction for v in expected_losses]
    return LayeredArmorResult(
        total_penetration_chance_pct=full_penetration * 100.0,
        expected_health_damage=expected_health,
        expected_blunt_damage=expected_blunt,
        expected_damage_if_all_layers_penetrated=damage_scale * float(damage),
        layer_penetration_chances_pct=tuple(p * 100 for p in probabilities),
        expected_durability_loss=tuple(expected_losses),
        coverage_pct=coverage,
        total_penetration_chance_range_pct=(total_range[0] * 100, total_range[1] * 100),
        layer_penetration_chance_ranges_pct=tuple(probability_ranges),
    )



def simulate_repeated_hits(
    penetration, damage, layers, shots=5, coverage_pct=100.0,
    blunt_damage_pct=0.0, penetration_deviation=0.0
):
    """Estimate successive hits as armor wears using expected durability loss.

    Each layer must provide max_durability in durability points. This is an
    expected-value simulation: it updates each layer by expected durability
    loss per shot, not a random per-raid hit outcome. Penetration power is held
    constant across armor layers because BSG's exact per-layer loss formula is
    not published.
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
            max_durability = float(layer["max_durability"])
            layer["durability_pct"] = max(
                0.0, layer["durability_pct"] - loss / max_durability * 100.0
            )
    return tuple(history)
