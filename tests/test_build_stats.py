import unittest

from ballistics.build_stats import calculate_build_stats


class BuildStatsTests(unittest.TestCase):
    def setUp(self):
        self.weapon = {
            "weight": 3.0,
            "properties": {
                "ergonomics": 40,
                "recoilVertical": 100,
                "recoilHorizontal": 200,
            },
        }
        self.parts = [
            {"weight": 0.5, "ergonomicsModifier": 4, "recoilModifier": -0.10,
             "accuracyModifier": 0.02},
            {"weight": 0.25, "properties": {"ergonomics": -2, "recoilModifier": -0.05}},
        ]

    def test_additive_ergo_and_weight_and_percentage_recoil(self):
        stats = calculate_build_stats(self.weapon, self.parts)
        self.assertAlmostEqual(stats["ergonomics"]["final"], 42)
        self.assertAlmostEqual(stats["weight"]["final"], 3.75)
        self.assertAlmostEqual(stats["vertical_recoil"]["final"], 85)
        self.assertAlmostEqual(stats["horizontal_recoil"]["final"], 170)

    def test_accuracy_modifier_is_reported_separately(self):
        stats = calculate_build_stats(self.weapon, self.parts)
        self.assertAlmostEqual(stats["accuracy_modifier"]["final"], 0.02)

    def test_missing_weapon_stats_remain_unknown(self):
        stats = calculate_build_stats({}, self.parts)
        self.assertIsNone(stats["ergonomics"]["final"])
        self.assertIsNone(stats["vertical_recoil"]["final"])
        self.assertIsNone(stats["weight"]["final"])

    def test_empty_build_matches_weapon_baseline(self):
        stats = calculate_build_stats(self.weapon, [])
        self.assertEqual(stats["ergonomics"]["final"], 40)
        self.assertEqual(stats["vertical_recoil"]["final"], 100)
        self.assertEqual(stats["weight"]["final"], 3)


if __name__ == "__main__":
    unittest.main()
