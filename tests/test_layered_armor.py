import unittest
from ballistics.layered_armor import (calculate_layered_armor_interaction, simulate_repeated_hits, simulate_repeated_hits_monte_carlo, simulate_shot_outcomes_monte_carlo)
from ballistics.penetration import penetration_chance_bounds_pct


class LayeredArmorTests(unittest.TestCase):
    def setUp(self):
        self.layer = {"armor_class": 4, "durability_pct": 100,
                      "material": "ceramic", "armor_damage_pct": 50}

    def test_single_layer_matches_single_layer_probability(self):
        result = calculate_layered_armor_interaction(40, 50, [self.layer])
        self.assertAlmostEqual(result.total_penetration_chance_pct,
                               result.layer_penetration_chances_pct[0])

    def test_second_layer_cannot_increase_full_penetration_chance(self):
        second = {"armor_class": 5, "durability_pct": 100, "material": "aramid"}
        one = calculate_layered_armor_interaction(35, 50, [self.layer])
        two = calculate_layered_armor_interaction(35, 50, [self.layer, second])
        self.assertLessEqual(two.total_penetration_chance_pct,
                             one.total_penetration_chance_pct)

    def test_uncovered_zone_is_unarmored(self):
        result = calculate_layered_armor_interaction(
            20, 50, [self.layer], coverage_pct=0)
        self.assertEqual(result.total_penetration_chance_pct, 100)
        self.assertEqual(result.expected_health_damage, 50)

    def test_partial_coverage_blends_armored_and_unarmored_outcomes(self):
        armored = calculate_layered_armor_interaction(20, 50, [self.layer], 100)
        partial = calculate_layered_armor_interaction(20, 50, [self.layer], 50)
        self.assertAlmostEqual(partial.expected_health_damage,
                               (armored.expected_health_damage + 50) / 2)

    def test_blunt_damage_is_configurable(self):
        no_blunt = calculate_layered_armor_interaction(0, 50, [self.layer], 100, 0)
        blunt = calculate_layered_armor_interaction(0, 50, [self.layer], 100, 20)
        self.assertGreater(blunt.expected_blunt_damage, no_blunt.expected_blunt_damage)

    def test_penetration_deviation_expands_total_probability_bounds(self):
        result = calculate_layered_armor_interaction(
            40, 50, [self.layer], penetration_deviation=5)
        self.assertLessEqual(result.total_penetration_chance_range_pct[0],
                             result.total_penetration_chance_pct)
        self.assertGreaterEqual(result.total_penetration_chance_range_pct[1],
                                result.total_penetration_chance_pct)
        self.assertEqual(len(result.layer_penetration_chance_ranges_pct), 1)

    def test_repeated_hits_degrade_armor_and_raise_pen_chance(self):
        layer = dict(self.layer, max_durability=50)
        rows = simulate_repeated_hits(35, 50, [layer], shots=5)
        self.assertEqual(len(rows), 5)
        self.assertLess(rows[-1].layer_durability_pct[0], 100)
        self.assertGreaterEqual(rows[-1].penetration_chance_pct,
                                rows[0].penetration_chance_pct)

    def test_measured_penetration_loss_reduces_penetration_at_next_layer(self):
        second = {"armor_class": 4, "durability_pct": 100, "material": "aramid"}
        no_loss = calculate_layered_armor_interaction(
            50, 50, [dict(self.layer, penetration_loss_pct=0), second])
        calibrated_loss = calculate_layered_armor_interaction(
            50, 50, [dict(self.layer, penetration_loss_pct=40), second])
        self.assertEqual(calibrated_loss.layer_penetration_inputs, (50.0, 30.0))
        self.assertLess(calibrated_loss.layer_penetration_chances_pct[1],
                        no_loss.layer_penetration_chances_pct[1])
        self.assertLess(calibrated_loss.total_penetration_chance_pct,
                        no_loss.total_penetration_chance_pct)

    def test_penetration_deviation_scales_after_inter_layer_loss(self):
        first=dict(self.layer,penetration_loss_pct=50)
        second={"armor_class":4,"durability_pct":100,"material":"aramid"}
        result=calculate_layered_armor_interaction(
            50,50,[first,second],penetration_deviation=10
        )
        self.assertEqual(result.layer_penetration_inputs,(50.0,25.0))
        self.assertEqual(
            result.layer_penetration_chance_ranges_pct[1],
            penetration_chance_bounds_pct(25,5,4,100),
        )

    def test_invalid_measured_penetration_loss_rejected(self):
        with self.assertRaises(ValueError):
            calculate_layered_armor_interaction(
                40, 50, [dict(self.layer, penetration_loss_pct=101)])

    def test_repeated_hits_require_verified_max_durability(self):
        with self.assertRaises(ValueError):
            simulate_repeated_hits(35, 50, [self.layer], shots=3)

    def test_repeated_hits_show_penetration_deviation_bounds(self):
        layer = dict(self.layer, max_durability=50)
        rows = simulate_repeated_hits(35, 50, [layer], shots=2,
                                      penetration_deviation=4)
        low, high = rows[0].penetration_chance_range_pct
        self.assertLessEqual(low, rows[0].penetration_chance_pct)
        self.assertGreaterEqual(high, rows[0].penetration_chance_pct)

    def test_monte_carlo_is_reproducible_with_fixed_seed(self):
        layer=dict(self.layer,max_durability=50)
        first=simulate_repeated_hits_monte_carlo(
            35,50,[layer],shots=5,simulations=300,seed=42
        )
        second=simulate_repeated_hits_monte_carlo(
            35,50,[layer],shots=5,simulations=300,seed=42
        )
        self.assertEqual(first,second)
        self.assertEqual(first.simulations,300)
        self.assertEqual(first.shots_per_simulation,5)
        self.assertLessEqual(first.total_damage_percentiles[0],first.total_damage_percentiles[1])
        self.assertLessEqual(first.total_damage_percentiles[1],first.total_damage_percentiles[2])
        self.assertEqual(layer["durability_pct"],100)

    def test_monte_carlo_uncovered_hits_bypass_armor(self):
        layer=dict(self.layer,max_durability=50)
        result=simulate_repeated_hits_monte_carlo(
            35,50,[layer],shots=4,simulations=100,coverage_pct=0,seed=7
        )
        self.assertAlmostEqual(result.mean_damage_per_shot,50)
        self.assertEqual(result.total_damage_percentiles,(200,200,200))
        self.assertEqual(result.full_penetration_rate_pct,100)
        self.assertEqual(result.mean_final_durability_pct,(100,))

    def test_monte_carlo_samples_penetration_and_degrades_armor(self):
        layer=dict(self.layer,max_durability=50)
        result=simulate_repeated_hits_monte_carlo(
            0,50,[layer],shots=5,simulations=300,blunt_damage_pct=20,seed=3
        )
        self.assertEqual(result.full_penetration_rate_pct,0)
        self.assertAlmostEqual(result.mean_damage_per_shot,10)
        self.assertLess(result.mean_final_durability_pct[0],100)

    def test_monte_carlo_applies_penetration_loss_between_layers(self):
        first=dict(self.layer,max_durability=50,penetration_loss_pct=100)
        second={"armor_class":4,"durability_pct":100,"material":"aramid",
                "max_durability":50}
        result=simulate_repeated_hits_monte_carlo(
            50,50,[first,second],shots=1,simulations=500,seed=9
        )
        self.assertEqual(result.full_penetration_rate_pct,0)

    def test_monte_carlo_requires_verified_layer_durability(self):
        with self.assertRaisesRegex(ValueError,"maximum durability"):
            simulate_repeated_hits_monte_carlo(35,50,[self.layer],simulations=10)

    def test_10000_shot_outcomes_are_reproducible_and_counts_reconcile(self):
        layer=dict(self.layer,max_durability=50)
        kwargs=dict(
            penetration=35,damage=50,layers=[layer],simulations=10000,
            coverage_pct=85,blunt_damage_pct=15,penetration_deviation=4,
            projectile_count=8,fragmentation_probability=.1,
            ricochet_probability=.02,seed=2026,
        )
        first=simulate_shot_outcomes_monte_carlo(**kwargs)
        second=simulate_shot_outcomes_monte_carlo(**kwargs)
        self.assertEqual(first,second)
        self.assertEqual(first.shots_simulated,10000)
        self.assertEqual(
            first.all_layer_pass_count+first.blocked_count+first.uncovered_count,
            10000,
        )
        self.assertAlmostEqual(
            first.all_layer_pass_rate_pct,
            first.all_layer_pass_count/10000*100,
        )
        self.assertEqual(sum(first.layer_block_counts),first.blocked_count)
        self.assertLessEqual(first.damage_percentiles[0],first.damage_percentiles[1])
        self.assertLessEqual(first.damage_percentiles[1],first.damage_percentiles[2])
        self.assertIsNotNone(first.fragmented_shot_count)
        self.assertGreater(first.mean_fragments_per_shot,0)
        self.assertGreater(first.ricochet_shot_count,0)
        self.assertEqual(layer["durability_pct"],100)

    def test_10000_shot_outcomes_report_uncovered_hits_separately(self):
        layer=dict(self.layer,max_durability=50)
        result=simulate_shot_outcomes_monte_carlo(
            35,50,[layer],simulations=10000,coverage_pct=0,seed=11
        )
        self.assertEqual(result.uncovered_count,10000)
        self.assertEqual(result.all_layer_pass_count,0)
        self.assertEqual(result.blocked_count,0)
        self.assertEqual(result.all_layer_pass_rate_pct,0)
        self.assertEqual(result.mean_damage_per_shot,50)
        self.assertEqual(result.damage_percentiles,(50,50,50))

    def test_10000_shot_outcomes_report_unknown_event_probabilities_as_unknown(self):
        layer=dict(self.layer,max_durability=50)
        result=simulate_shot_outcomes_monte_carlo(
            0,50,[layer],simulations=100,blunt_damage_pct=20,seed=3
        )
        self.assertEqual(result.blocked_count,100)
        self.assertEqual(result.all_layer_pass_rate_pct,0)
        self.assertIsNone(result.fragmented_shots_rate_pct)
        self.assertIsNone(result.mean_fragments_per_shot)
        self.assertIsNone(result.ricochet_shots_rate_pct)

    def test_single_shot_monte_carlo_rejects_invalid_event_probability(self):
        with self.assertRaisesRegex(ValueError,"Fragmentation probability"):
            simulate_shot_outcomes_monte_carlo(
                35,50,[],simulations=10,fragmentation_probability=1.1
            )

    def test_single_shot_monte_carlo_rejects_invalid_counts_and_boolean_layer_data(self):
        with self.assertRaisesRegex(ValueError,"Simulation count"):
            simulate_shot_outcomes_monte_carlo(35,50,[],simulations=float("nan"))
        with self.assertRaisesRegex(ValueError,"Projectile count"):
            simulate_shot_outcomes_monte_carlo(35,50,[],projectile_count=True)
        invalid_layer=dict(self.layer,max_durability=50,armor_class=True)
        with self.assertRaisesRegex(ValueError,"booleans"):
            simulate_shot_outcomes_monte_carlo(35,50,[invalid_layer],simulations=10)

    def test_invalid_coverage_rejected(self):
        with self.assertRaises(ValueError):
            calculate_layered_armor_interaction(30, 50, [self.layer], 120)


if __name__ == "__main__":
    unittest.main()
