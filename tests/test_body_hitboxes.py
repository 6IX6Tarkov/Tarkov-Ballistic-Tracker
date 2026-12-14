import unittest
from ballistics.body_hitboxes import evaluate_body_hitbox


class BodyHitboxTests(unittest.TestCase):
    def test_known_threshold_guaranteed_pass(self):
        result = evaluate_body_hitbox(30, "Head")
        self.assertEqual(result.threshold, 20)
        self.assertIn("Guaranteed", result.status)

    def test_threshold_is_inclusive(self):
        result=evaluate_body_hitbox(20,"Head")
        self.assertIn("Guaranteed",result.status)

    def test_deviation_interval_touching_threshold_is_not_reported_as_certain_fail(self):
        result=evaluate_body_hitbox(15,"Head",deviation=5)
        self.assertIn("may reach threshold",result.status)

    def test_deviation_can_make_threshold_uncertain(self):
        result = evaluate_body_hitbox(22, "Thigh", deviation=5)
        self.assertIn("deviation may fall", result.status)

    def test_below_threshold_is_not_a_pass(self):
        result = evaluate_body_hitbox(15, "Shoulder")
        self.assertIn("Does not meet", result.status)

    def test_unknown_hitbox_threshold_is_not_guessed(self):
        result = evaluate_body_hitbox(80, "Thorax")
        self.assertIsNone(result.threshold)
        self.assertIn("Unknown", result.status)

    def test_negative_deviation_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_body_hitbox(30, "Head", deviation=-1)


if __name__ == "__main__":
    unittest.main()
