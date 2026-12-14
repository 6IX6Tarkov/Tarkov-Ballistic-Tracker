import unittest
from ballistics.engine import Shot, calculate_dope, apply_velocity_modifiers


class EngineTests(unittest.TestCase):
    def test_zero(self):
        rows = calculate_dope(Shot(945, .34, zero_m=100, max_range_m=300))
        row = min(rows, key=lambda r: abs(r.distance_m-100))
        self.assertAlmostEqual(row.drop_cm, 0, delta=.25)

    def test_crosswind(self):
        calm = calculate_dope(Shot(900, .35, max_range_m=500))
        wind = calculate_dope(Shot(900, .35, max_range_m=500, wind_mps=8))
        self.assertAlmostEqual(calm[-1].wind_drift_cm, 0, delta=.01)
        self.assertGreater(abs(wind[-1].wind_drift_cm), .1)

    def test_zero_is_not_rezeroed_for_wind(self):
        calm = calculate_dope(Shot(900,.35,zero_m=100,max_range_m=300))
        wind = calculate_dope(Shot(900,.35,zero_m=100,max_range_m=300,wind_mps=8))
        self.assertAlmostEqual(calm[3].drop_cm,wind[3].drop_cm,delta=.02)
        self.assertNotAlmostEqual(wind[-1].wind_drift_cm,0,delta=.01)

    def test_energy_and_velocity_retention(self):
        rows=calculate_dope(Shot(900,.35,max_range_m=300,bullet_mass_g=4.0))
        self.assertIsNotNone(rows[-1].energy_j)
        self.assertLess(rows[-1].velocity_mps,900)
        self.assertLess(rows[-1].velocity_retained_pct,100)
        self.assertAlmostEqual(rows[0].energy_j,.5*.004*rows[0].velocity_mps**2)

    def test_energy_unknown_without_mass(self):
        rows=calculate_dope(Shot(900,.35,max_range_m=100))
        self.assertIsNone(rows[-1].energy_j)

    def test_velocity_modifiers_stack_additively(self):
        self.assertAlmostEqual(apply_velocity_modifiers(900,5,-2,1),936)

    def test_invalid_velocity_modifier(self):
        with self.assertRaises(ValueError):
            apply_velocity_modifiers(900,-100)

    def test_bad_zero(self):
        with self.assertRaises(ValueError):
            calculate_dope(Shot(900,.35,zero_m=700,max_range_m=500))

    def test_non_finite_wind_rejected(self):
        with self.assertRaises(ValueError):
            calculate_dope(Shot(900,.35,max_range_m=300,wind_mps=float("nan")))


if __name__=="__main__":
    unittest.main()
