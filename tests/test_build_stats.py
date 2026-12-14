import unittest
from ballistics.build_stats import calculate_build_stats

class BuildStatsTests(unittest.TestCase):
    def setUp(self):
        self.weapon = {"weight": 3.0, "properties": {"ergonomics": 40, "recoilVertical": 100, "recoilHorizontal": 200}}
        self.parts = [
            {"name": "Muzzle brake", "weight": 0.5, "ergonomicsModifier": 4, "recoilModifier": -0.10, "accuracyModifier": 0.02},
            {"name": "Suppressor", "weight": 0.25, "properties": {"ergonomics": -2, "recoilModifier": -0.05}},
        ]

    def test_additive_ergo_weight_and_percentage_recoil(self):
        stats = calculate_build_stats(self.weapon, self.parts)
        self.assertAlmostEqual(stats["ergonomics"]["final"], 42)
        self.assertAlmostEqual(stats["weight"]["final"], 3.75)
        self.assertAlmostEqual(stats["vertical_recoil"]["final"], 85)
        self.assertAlmostEqual(stats["horizontal_recoil"]["final"], 170)

    def test_accuracy_modifier(self):
        self.assertAlmostEqual(calculate_build_stats(self.weapon, self.parts)["accuracy_modifier"]["final"], 0.02)

    def test_top_level_tarkov_dev_modifiers_are_used(self):
        part = {"ergonomicsModifier": -3, "recoilModifier": -0.12, "accuracyModifier": 0.015, "weight": 0.4}
        stats = calculate_build_stats(self.weapon, [part])
        self.assertAlmostEqual(stats["ergonomics"]["final"], 37)
        self.assertAlmostEqual(stats["vertical_recoil"]["final"], 88)
        self.assertAlmostEqual(stats["horizontal_recoil"]["final"], 176)
        self.assertAlmostEqual(stats["accuracy_modifier"]["final"], 0.015)

    def test_muzzle_part_breakdown(self):
        stats = calculate_build_stats(self.weapon, self.parts)
        self.assertEqual(stats["part_breakdown"][0]["name"], "Muzzle brake")
        self.assertAlmostEqual(stats["part_breakdown"][0]["recoil"], -0.10)
        self.assertAlmostEqual(stats["part_breakdown"][0]["ergonomics"], 4)
        self.assertAlmostEqual(stats["part_breakdown"][0]["accuracy"], 0.02)

    def test_live_attachment_velocity_modifiers_are_aggregated(self):
        weapon = {"weight": 3.0, "velocity": 1.5, "properties": {
            "ergonomics": 50, "recoilVertical": 100, "recoilHorizontal": 200,
        }}
        parts = [
            {"name": "Barrel", "weight": 1.0, "velocity": 4.5},
            {"name": "Muzzle brake", "weight": .2, "velocity": -2.0},
            {"name": "Optic", "weight": .3},
        ]
        stats = calculate_build_stats(weapon, parts)
        self.assertAlmostEqual(stats["weapon_velocity_modifier_pct"], 1.5)
        self.assertAlmostEqual(stats["attachment_velocity_modifier_pct"], 2.5)
        self.assertAlmostEqual(stats["muzzle_velocity_modifier_pct"], 4.0)
        self.assertEqual([p["velocity_pct"] for p in stats["part_breakdown"]], [4.5, -2.0, 0.0])

    def test_velocity_modifiers_can_be_nested_in_item_properties(self):
        weapon={"properties":{"velocity":1.25}}
        parts=[{"name":"Barrel","properties":{"velocity":2.5}}]
        stats=calculate_build_stats(weapon,parts)
        self.assertAlmostEqual(stats["weapon_velocity_modifier_pct"],1.25)
        self.assertAlmostEqual(stats["attachment_velocity_modifier_pct"],2.5)
        self.assertAlmostEqual(stats["muzzle_velocity_modifier_pct"],3.75)
        self.assertAlmostEqual(stats["part_breakdown"][0]["velocity_pct"],2.5)

    def test_non_finite_external_stats_are_treated_as_unknown(self):
        weapon = {"weight": float("nan"), "velocity": float("nan"), "properties": {
            "ergonomics": float("inf"), "recoilVertical": 100,
            "recoilHorizontal": 200,
        }}
        part = {"name": "Bad data part", "weight": float("inf"),
                "ergonomicsModifier": float("nan"),
                "recoilModifier": float("-inf"), "velocity": float("inf")}
        stats = calculate_build_stats(weapon, [part])
        self.assertIsNone(stats["ergonomics"]["base"])
        self.assertIsNone(stats["weight"]["base"])
        self.assertEqual(stats["vertical_recoil"]["final"], 100)
        self.assertEqual(stats["horizontal_recoil"]["final"], 200)
        self.assertEqual(stats["recoil_modifier"], 0)
        self.assertEqual(stats["muzzle_velocity_modifier_pct"], 0)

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
