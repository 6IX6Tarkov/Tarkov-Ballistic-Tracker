"""Layered armor reference model built on the project's community armor approximation.

Coverage and blunt-damage fractions are explicit user inputs. Layer probabilities
are combined independently; the game may use more complex hitbox, plate, and
penetration rules. This is a configurable approximation, not BSG source code.
"""
from dataclasses import dataclass
from .penetration import calculate_armor_interaction


@dataclass(frozen=True)
class LayeredArmorResult:
    total_penetration_chance_pct: float
    expected_health_damage: float
    expected_blunt_damage: float
    expected_damage_if_all_layers_penetrated: float
    layer_penetration_chances_pct: tuple[float, ...]
    expected_durability_loss: tuple[float, ...]
    coverage_pct: float


def calculate_layered_armor_interaction(
    penetration, damage, layers, coverage_pct=100.0, blunt_damage_pct=0.0
):
    """Estimate hit outcome through ordered armor layers and partial coverage.

    Each layer is a mapping with armor_class, durability_pct, material, and
    optional armor_damage_pct. Coverage represents the chance that the chosen
    hit zone is actually protected by this armor assembly.
    """
    coverage = float(coverage_pct)
    blunt = float(blunt_damage_pct)
    if not 0 <= coverage <= 100:
        raise ValueError("Armor coverage must be between 0 and 100 percent.")
    if not 0 <= blunt <= 100:
        raise ValueError("Blunt damage percentage must be between 0 and 100.")
    if damage <= 0 or penetration < 0:
        raise ValueError("Ammo damage must be positive and penetration nonnegative.")
    if not layers:
        return LayeredArmorResult(100.0, float(damage), 0.0, float(damage), (), (), coverage)

    probabilities = []
    loss_pen, loss_block = [], []
    damage_factors = []
    for layer in layers:
        result = calculate_armor_interaction(
            penetration, damage, layer["armor_class"], layer["durability_pct"],
            layer.get("armor_damage_pct", 100), layer["material"]
        )
        p = result.penetration_chance_pct / 100.0
        probabilities.append(p)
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
    expected_losses = [v * coverage_fraction for v in expected_losses]
    return LayeredArmorResult(
        total_penetration_chance_pct=full_penetration * 100.0,
        expected_health_damage=expected_health,
        expected_blunt_damage=expected_blunt,
        expected_damage_if_all_layers_penetrated=damage_scale * float(damage),
        layer_penetration_chances_pct=tuple(p * 100 for p in probabilities),
        expected_durability_loss=tuple(expected_losses),
        coverage_pct=coverage,
    )
