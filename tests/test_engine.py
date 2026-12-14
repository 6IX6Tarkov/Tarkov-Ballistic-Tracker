import unittest
from ballistics.engine import Shot, calculate_dope


class BallisticEngineTests(unittest.TestCase):
    def test_generates_ordered_range_rows(self):
        rows = calculate_dope(Shot(900, .35, 100, 35, 50, 300))
        self.assertGreater(len(rows), 0)
        self.assertEqual([r.distance_m for r in rows], sorted(r.distance_m for r in rows))
        self.assertTrue(all(r.velocity_mps > 0 for r in rows))

    def test_rejects_invalid_velocity(self):
        with self.assertRaises(ValueError):
            calculate_dope(Shot(0, .35, 100, 35, 50, 300))

    def test_zero_distance_is_present_as_target(self):
        rows = calculate_dope(Shot(900, .35, 100, 35, 25, 300))
        self.assertIn(100, [r.distance_m for r in rows])


if __name__ == "__main__":
    unittest.main()
