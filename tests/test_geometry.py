import unittest
from ballistics.geometry import calculate_height_over_bore

class HeightOverBoreTests(unittest.TestCase):
    def test_calculates_bore_to_scope_centerline(self):
        self.assertAlmostEqual(calculate_height_over_bore(25, 10, 30), 50)

    def test_one_inch_tube(self):
        self.assertAlmostEqual(calculate_height_over_bore(25, 10, 25.4), 47.7)

    def test_rejects_negative_dimensions(self):
        with self.assertRaises(ValueError):
            calculate_height_over_bore(25, -1, 30)

    def test_rejects_non_finite_dimensions(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    calculate_height_over_bore(25, value, 30)

if __name__ == "__main__":
    unittest.main()
