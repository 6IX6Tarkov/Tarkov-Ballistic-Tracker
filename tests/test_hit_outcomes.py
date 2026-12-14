import unittest

from ballistics.hit_outcomes import estimate_ammo_hit_outcomes


class AmmoHitOutcomeTests(unittest.TestCase):
    def test_single_projectile_reports_source_probabilities(self):
        result = estimate_ammo_hit_outcomes({
            "fragmentation_chance": .15,
            "ricochet_chance": .05,
            "projectile_count": 1,
        })
        self.assertEqual(result.projectile_count, 1)
        self.assertFalse(result.projectile_count_assumed)
        self.assertAlmostEqual(result.fragmentation_chance_per_projectile_pct, 15)
        self.assertAlmostEqual(result.expected_fragments_per_shot, .15)
        self.assertAlmostEqual(result.at_least_one_fragment_pct, 15)
        self.assertAlmostEqual(result.ricochet_chance_per_projectile_pct, 5)

    def test_multi_projectile_probability_of_at_least_one_fragment(self):
        result = estimate_ammo_hit_outcomes({
            "fragmentation_chance": .1,
            "projectile_count": 8,
        })
        self.assertEqual(result.projectile_count, 8)
        self.assertAlmostEqual(result.expected_fragments_per_shot, .8)
        self.assertAlmostEqual(result.at_least_one_fragment_pct, (1 - .9 ** 8) * 100)

    def test_missing_projectile_count_is_explicitly_assumed_single(self):
        result = estimate_ammo_hit_outcomes({"fragmentation_chance": .2})
        self.assertEqual(result.projectile_count, 1)
        self.assertTrue(result.projectile_count_assumed)
        self.assertAlmostEqual(result.at_least_one_fragment_pct, 20)

    def test_missing_or_invalid_probabilities_remain_unknown(self):
        result = estimate_ammo_hit_outcomes({
            "fragmentation_chance": float("nan"),
            "ricochet_chance": 1.2,
            "projectile_count": 0,
        })
        self.assertTrue(result.projectile_count_assumed)
        self.assertIsNone(result.fragmentation_chance_per_projectile_pct)
        self.assertIsNone(result.expected_fragments_per_shot)
        self.assertIsNone(result.at_least_one_fragment_pct)
        self.assertIsNone(result.ricochet_chance_per_projectile_pct)

    def test_boolean_probability_and_projectile_count_are_rejected(self):
        result=estimate_ammo_hit_outcomes({
            "fragmentation_chance":True,
            "ricochet_chance":False,
            "projectile_count":True,
        })
        self.assertTrue(result.projectile_count_assumed)
        self.assertIsNone(result.fragmentation_chance_per_projectile_pct)
        self.assertIsNone(result.ricochet_chance_per_projectile_pct)

    def test_probability_boundaries(self):
        result = estimate_ammo_hit_outcomes({
            "fragmentation_chance": 1,
            "ricochet_chance": 0,
            "projectile_count": 3,
        })
        self.assertEqual(result.expected_fragments_per_shot, 3)
        self.assertEqual(result.at_least_one_fragment_pct, 100)
        self.assertEqual(result.ricochet_chance_per_projectile_pct, 0)


if __name__ == "__main__":
    unittest.main()
