import unittest
from ballistics.geometry import calculate_height_over_bore, normalize_weapon_geometry

class HeightOverBoreTests(unittest.TestCase):
    def test_calculates_bore_to_scope_centerline(self):
        self.assertAlmostEqual(calculate_height_over_bore(25, 10, 30), 50)

    def test_one_inch_tube(self):
        self.assertAlmostEqual(calculate_height_over_bore(25, 10, 25.4), 47.7)

    def test_boolean_dimensions_are_rejected(self):
        with self.assertRaises(ValueError):
            calculate_height_over_bore(True,10,30)
        self.assertEqual(
            normalize_weapon_geometry({"rail_to_bore_mm":True})["rail_to_bore_mm"],
            0.0,
        )

    def test_rejects_negative_dimensions(self):
        with self.assertRaises(ValueError):
            calculate_height_over_bore(25, -1, 30)

    def test_saved_geometry_is_normalized_to_safe_defaults(self):
        result=normalize_weapon_geometry({
            "rail_to_bore_mm":float("nan"),
            "ring_height_mm":"bad",
            "scope_tube_diameter_mm":float("inf"),
        })
        self.assertEqual(result,{
            "rail_to_bore_mm":0.0,
            "ring_height_mm":10.0,
            "scope_tube_diameter_mm":30.0,
        })

    def test_saved_ring_height_respects_control_maximum(self):
        result=normalize_weapon_geometry({"ring_height_mm":120})
        self.assertEqual(result["ring_height_mm"],10.0)

    def test_saved_geometry_preserves_valid_measurements(self):
        result=normalize_weapon_geometry({
            "rail_to_bore_mm":38.5,
            "ring_height_mm":12.0,
            "scope_tube_diameter_mm":34.0,
        })
        self.assertEqual(result,{
            "rail_to_bore_mm":38.5,
            "ring_height_mm":12.0,
            "scope_tube_diameter_mm":34.0,
        })

    def test_rejects_non_finite_dimensions(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    calculate_height_over_bore(25, value, 30)

if __name__ == "__main__":
    unittest.main()
