import unittest
from ballistics.penetration import (
    calculate_armor_interaction, penetration_chance_pct,
    penetration_threshold,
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

    def test_material_changes_durability_loss(self):
        ceramic = calculate_armor_interaction(40, 50, 4, 100, 50, "ceramic")
        aramid = calculate_armor_interaction(40, 50, 4, 100, 50, "aramid")
        self.assertGreater(ceramic.armor_durability_loss_if_penetrates,
                           aramid.armor_durability_loss_if_penetrates)

    def test_invalid_armor_rejected(self):
        with self.assertRaises(ValueError):
            calculate_armor_interaction(40, 50, 7, 100)


if __name__ == "__main__":
    unittest.main()
