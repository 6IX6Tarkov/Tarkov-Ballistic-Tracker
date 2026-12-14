import unittest

from ballistics.engine import calibrate_drag_scale_multi, velocity_at_range


class MultiPointDragCalibrationTests(unittest.TestCase):
    def test_recovers_scale_from_multiple_ranges(self):
        truth = 2.35
        samples = [
            (150, velocity_at_range(900, .35, 150, truth)),
            (350, velocity_at_range(900, .35, 350, truth)),
            (600, velocity_at_range(900, .35, 600, truth)),
        ]
        fitted = calibrate_drag_scale_multi(900, .35, samples)
        self.assertAlmostEqual(fitted, truth, places=4)

    def test_multi_point_fit_is_not_worse_than_single_point_on_same_samples(self):
        truth = 1.8
        samples = [
            (100, velocity_at_range(890, .31, 100, truth) - 1.0),
            (300, velocity_at_range(890, .31, 300, truth) - 1.5),
            (500, velocity_at_range(890, .31, 500, truth) - .5),
        ]
        fitted = calibrate_drag_scale_multi(890, .31, samples)
        fit_error = sum((velocity_at_range(890, .31, d, fitted) - v) ** 2 for d, v in samples)
        baseline_error = sum((velocity_at_range(890, .31, d, 1.0) - v) ** 2 for d, v in samples)
        self.assertLess(fit_error, baseline_error)

    def test_requires_two_distinct_ranges(self):
        with self.assertRaises(ValueError):
            calibrate_drag_scale_multi(900, .35, [(200, 800)])
        with self.assertRaises(ValueError):
            calibrate_drag_scale_multi(900, .35, [(200, 800), (200, 790)])

    def test_rejects_invalid_samples(self):
        with self.assertRaises(ValueError):
            calibrate_drag_scale_multi(900, .35, [(100, 0), (200, 700)])


if __name__ == "__main__":
    unittest.main()
