import unittest
from ballistics.guaranteed_penetration import evaluate_guaranteed_armor_penetration


class GuaranteedPenetrationTests(unittest.TestCase):
    def test_intact_class_four_requires_about_55_pen(self):
        result = evaluate_guaranteed_armor_penetration(55, 4, 100)
        self.assertEqual(result.effective_durability, 40)
        self.assertEqual(result.guaranteed_threshold, 55)
        self.assertIn("Guaranteed", result.status)

    def test_damaged_armor_lowers_guarantee_threshold(self):
        result = evaluate_guaranteed_armor_penetration(35, 4, 50)
        self.assertEqual(result.guaranteed_threshold, 35)
        self.assertIn("Guaranteed", result.status)

    def test_deviation_must_clear_threshold_at_low_end(self):
        result = evaluate_guaranteed_armor_penetration(57, 4, 100, 3)
        self.assertIn("crosses", result.status)

    def test_below_threshold_is_not_claimed_guaranteed(self):
        result = evaluate_guaranteed_armor_penetration(54, 4, 100)
        self.assertIn("Not guaranteed", result.status)

    def test_invalid_inputs_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_guaranteed_armor_penetration(55, 7, 100)


if __name__ == "__main__":
    unittest.main()
