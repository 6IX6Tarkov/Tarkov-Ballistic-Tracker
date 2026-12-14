import unittest
from ballistics.penetration import (
    calculate_armor_interaction, penetration_chance_pct,
    penetration_threshold, penetration_chance_bounds_pct,
)


class PenetrationTests(unittest.TestCase):
    def test_threshold_reference(self):
        self.assertAlmostEqual(penetration_threshold(5, 100), 50.2959, places=3)

    def test_known_community_spot_checks(self):
        self.assertAlmostEqual(penetration_chance_pct(53, 5, 100), 93.1, delta=.3)
        self.assertAlmostEqual(penetration_chance_pct(47, 4, 100), 95.6, delta=.3)
        self.assertAlmostEqual(penetration_chance_pct(31, 4, 100), 13.3, delta=.3)

    def test_lower_durability_reduces_threshold(self):
        self.assertLess(penetration_threshold(5, 20), penetration_threshold(5, 100))

    def test_damage_reduction_is_bounded(self):
        result = calculate_armor_interaction(53, 42, 5, 100, 52, "ceramic")
        self.assertGreaterEqual(result.damage_after_penetration, 42 * .6)
        self.assertLessEqual(result.damage_after_penetration, 42)

    def test_material_destructibility_matches_reference_values(self):
        from ballistics.penetration import MATERIAL_DESTRUCTIBILITY
        expected = {
            "aramid": .1875,
            "uhmwpe": .3375,
            "combined": .375,
            "titan": .4125,
            "aluminium": .45,
            "armor steel": .525,
            "ceramic": .60,
            "glass": .60,
        }
        for material, value in expected.items():
            with self.subTest(material=material):
                self.assertEqual(MATERIAL_DESTRUCTIBILITY[material], value)

    def test_material_changes_durability_loss(self):
        ceramic = calculate_armor_interaction(40, 50, 4, 100, 50, "ceramic")
        aramid = calculate_armor_interaction(40, 50, 4, 100, 50, "aramid")
        self.assertGreater(ceramic.armor_durability_loss_if_penetrates,
                           aramid.armor_durability_loss_if_penetrates)

    def test_penetration_deviation_returns_bounds(self):
        low, high = penetration_chance_bounds_pct(40, 5, 4, 100)
        self.assertAlmostEqual(low, penetration_chance_pct(35, 4, 100))
        self.assertAlmostEqual(high, penetration_chance_pct(45, 4, 100))
        self.assertLessEqual(low, high)

    def test_zero_deviation_collapses_to_point(self):
        low, high = penetration_chance_bounds_pct(40, 0, 4, 100)
        self.assertEqual(low, high)

    def test_negative_deviation_rejected(self):
        with self.assertRaises(ValueError):
            penetration_chance_bounds_pct(40, -1, 4, 100)

    def test_invalid_armor_rejected(self):
        with self.assertRaises(ValueError):
            calculate_armor_interaction(40, 50, 7, 100)

    def test_fractional_armor_class_rejected(self):
        with self.assertRaisesRegex(ValueError, "whole number"):
            calculate_armor_interaction(40, 50, 5.5, 100)


if __name__ == "__main__":
    unittest.main()
