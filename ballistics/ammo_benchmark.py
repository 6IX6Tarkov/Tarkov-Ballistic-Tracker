"""Repeatable live-ammunition Monte Carlo benchmark.

Runs 10,000 independent trials per ammunition record for each of five
separate test categories. These are controlled scenarios, not a claim that
every trial must produce the named event. The armor model remains the
community approximation documented by ballistics.penetration.
"""
from __future__ import annotations

import hashlib
from typing import Any

from ballistics.layered_armor import simulate_shot_outcomes_monte_carlo


DEFAULT_SIMULATIONS = 10_000
DEFAULT_SEED = 20261214


def _seed_for(ammo: dict[str, Any], category: str, base_seed: int) -> int:
    identity = str(ammo.get("id") or ammo.get("name") or "unknown")
    digest = hashlib.sha256(f"{base_seed}|{identity}|{category}".encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big")


def _armor_layer(armor_class: int, armor_damage_pct: float) -> dict[str, Any]:
    # A fixed, explicitly synthetic reference plate keeps ammo comparisons
    # repeatable. It is not asserted to represent a particular in-game plate.
    return {
        "armor_class": armor_class,
        "durability_pct": 100.0,
        "max_durability": 50.0,
        "material": "ceramic",
        "armor_damage_pct": armor_damage_pct,
        "penetration_loss_pct": 0.0,
    }


def _run(
    ammo: dict[str, Any],
    category: str,
    simulations: int,
    seed: int,
    *,
    armor_class: int | None = None,
    coverage_pct: float = 100.0,
    blunt_damage_pct: float = 0.0,
    fragmentation: bool = False,
    ricochet: bool = False,
):
    armor_damage = ammo.get("armor_damage_pct")
    armor_damage_assumed = armor_damage is None
    if armor_damage is None:
        # The engine requires a numeric armor-damage input. Keep a neutral
        # 100% fallback visible in the result rather than silently hiding it.
        armor_damage = 100.0
    layers = (
        [_armor_layer(armor_class, float(armor_damage))]
        if armor_class is not None else []
    )
    result = simulate_shot_outcomes_monte_carlo(
        penetration=float(ammo["penetration"]),
        damage=float(ammo["damage"]),
        layers=layers,
        simulations=simulations,
        coverage_pct=coverage_pct,
        blunt_damage_pct=blunt_damage_pct,
        penetration_deviation=float(ammo.get("penetration_deviation") or 0.0),
        projectile_count=int(ammo.get("projectile_count") or 1),
        fragmentation_probability=(
            ammo.get("fragmentation_chance") if fragmentation else None
        ),
        ricochet_probability=ammo.get("ricochet_chance") if ricochet else None,
        seed=_seed_for(ammo, category, seed),
    )
    return {
        "trials": result.shots_simulated,
        "all_layer_pass_count": result.all_layer_pass_count,
        "blocked_count": result.blocked_count,
        "uncovered_count": result.uncovered_count,
        "mean_damage": result.mean_damage_per_shot,
        "damage_p5_p50_p95": list(result.damage_percentiles),
        "mean_durability_loss_pct": list(result.mean_durability_loss_pct),
        "fragmented_shot_count": result.fragmented_shot_count,
        "mean_fragments_per_shot": result.mean_fragments_per_shot,
        "ricochet_shot_count": result.ricochet_shot_count,
        "mean_ricochets_per_shot": result.mean_ricochets_per_shot,
        "armor_damage_pct_used": float(armor_damage),
        "armor_damage_was_assumed": armor_damage_assumed,
        "armor_class": armor_class,
        "coverage_pct": coverage_pct,
    }


def benchmark_ammunition(
    ammunition: list[dict[str, Any]],
    simulations: int = DEFAULT_SIMULATIONS,
    seed: int = DEFAULT_SEED,
) -> dict[str, Any]:
    """Benchmark every record with usable damage and penetration inputs."""
    if isinstance(simulations, bool) or not isinstance(simulations, int) or simulations < 1:
        raise ValueError("simulations must be a positive integer")
    eligible = []
    skipped = []
    for item in ammunition or []:
        if not isinstance(item, dict):
            continue
        damage = item.get("damage")
        penetration = item.get("penetration")
        if damage is None or penetration is None or float(damage) <= 0:
            skipped.append({
                "name": item.get("name", "Unnamed ammunition"),
                "reason": "Missing damage or penetration, or non-positive damage",
            })
            continue
        eligible.append(item)

    reports = []
    for ammo in eligible:
        # Separate 10k-trial scenarios avoid mixing mutually exclusive outcome
        # categories into one misleading "10k per category" total.
        scenarios = {
            "penetration_class_4": _run(
                ammo, "penetration_class_4", simulations, seed,
                armor_class=4, coverage_pct=100.0,
            ),
            "blocked_class_6": _run(
                ammo, "blocked_class_6", simulations, seed,
                armor_class=6, coverage_pct=100.0, blunt_damage_pct=15.0,
            ),
            "uncovered": _run(
                ammo, "uncovered", simulations, seed,
                armor_class=4, coverage_pct=0.0,
            ),
            "fragmentation": _run(
                ammo, "fragmentation", simulations, seed,
                fragmentation=True,
            ) if ammo.get("fragmentation_chance") is not None else None,
            "ricochet": _run(
                ammo, "ricochet", simulations, seed,
                ricochet=True,
            ) if ammo.get("ricochet_chance") is not None else None,
        }
        reports.append({
            "id": ammo.get("id"),
            "name": ammo.get("name"),
            "caliber": ammo.get("caliber"),
            "velocity_mps": ammo.get("velocity_mps"),
            "ballistic_coefficient": ammo.get("bc"),
            "damage": float(ammo["damage"]),
            "penetration": float(ammo["penetration"]),
            "armor_damage_pct_source": ammo.get("armor_damage_pct"),
            "fragmentation_chance_source": ammo.get("fragmentation_chance"),
            "ricochet_chance_source": ammo.get("ricochet_chance"),
            "projectile_count_source": ammo.get("projectile_count"),
            "scenarios": scenarios,
        })

    executed_categories = sum(
        scenario is not None
        for ammo_report in reports
        for scenario in ammo_report["scenarios"].values()
    )
    return {
        "source": "Tarkov.dev live item feed via the repository's existing loader",
        "simulations_per_category_per_ammunition": simulations,
        "seed": seed,
        "armor_reference": {
            "penetration_test": "Class 4, ceramic, 100% durability, 50 max durability",
            "blocked_test": "Class 6, ceramic, 100% durability, 50 max durability",
            "uncovered_test": "0% coverage; armor bypassed",
            "blunt_damage_pct_in_blocked_test": 15.0,
            "penetration_loss_between_layers_pct": 0.0,
            "armor_damage_fallback_pct": 100.0,
        },
        "eligible_ammunition_count": len(reports),
        "skipped_ammunition_count": len(skipped),
        "executed_scenario_count": executed_categories,
        "total_trials": executed_categories * simulations,
        "ammunition": reports,
        "skipped": skipped,
    }
