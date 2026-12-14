import unittest

from ballistics.ammo_benchmark import benchmark_ammunition


class AmmunitionBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.ammo = [{
            "id": "round-1",
            "name": "Test FMJ",
            "caliber": "Test caliber",
            "velocity_mps": 800,
            "bc": 0.3,
            "damage": 50,
            "penetration": 35,
            "armor_damage_pct": 40,
            "penetration_deviation": 2,
            "fragmentation_chance": 0.1,
            "ricochet_chance": 0.02,
            "projectile_count": 1,
        }]

    def test_runs_five_independent_categories_per_round(self):
        report = benchmark_ammunition(self.ammo, simulations=100, seed=12)
        self.assertEqual(report["eligible_ammunition_count"], 1)
        self.assertEqual(report["total_trials"], 500)
        scenarios = report["ammunition"][0]["scenarios"]
        self.assertEqual(scenarios["penetration_class_4"]["trials"], 100)
        self.assertEqual(scenarios["blocked_class_6"]["trials"], 100)
        self.assertEqual(scenarios["uncovered"]["uncovered_count"], 100)
        self.assertIsNotNone(scenarios["fragmentation"]["fragmented_shot_count"])
        self.assertIsNotNone(scenarios["ricochet"]["ricochet_shot_count"])

    def test_missing_event_probabilities_remain_unknown(self):
        ammo = [dict(self.ammo[0], fragmentation_chance=None, ricochet_chance=None)]
        report = benchmark_ammunition(ammo, simulations=25)
        scenarios = report["ammunition"][0]["scenarios"]
        self.assertIsNone(scenarios["fragmentation"])
        self.assertIsNone(scenarios["ricochet"])

    def test_missing_damage_or_penetration_is_reported_as_skipped(self):
        ammo = [dict(self.ammo[0], damage=None), dict(self.ammo[0], penetration=None)]
        report = benchmark_ammunition(ammo, simulations=10)
        self.assertEqual(report["eligible_ammunition_count"], 0)
        self.assertEqual(report["skipped_ammunition_count"], 2)
        self.assertEqual(report["total_trials"], 0)

    def test_missing_armor_damage_is_disclosed(self):
        ammo = [dict(self.ammo[0], armor_damage_pct=None)]
        report = benchmark_ammunition(ammo, simulations=10)
        scenario = report["ammunition"][0]["scenarios"]["penetration_class_4"]
        self.assertTrue(scenario["armor_damage_was_assumed"])
        self.assertEqual(scenario["armor_damage_pct_used"], 100.0)

    def test_same_seed_is_reproducible(self):
        first = benchmark_ammunition(self.ammo, simulations=100, seed=99)
        second = benchmark_ammunition(self.ammo, simulations=100, seed=99)
        self.assertEqual(first, second)

    def test_simulation_count_must_be_positive_integer(self):
        with self.assertRaises(ValueError):
            benchmark_ammunition(self.ammo, simulations=0)
        with self.assertRaises(ValueError):
            benchmark_ammunition(self.ammo, simulations=True)


if __name__ == "__main__":
    unittest.main()
