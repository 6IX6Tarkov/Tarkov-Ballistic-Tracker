import unittest
from ballistics.engine import (Shot, calculate_dope, apply_velocity_modifiers, scale_terminal_stats, calibrate_drag_scale, calibrate_drag_scale_multi, velocity_at_range, drag_fit_diagnostics, calibrate_terminal_falloff_exponents, calibrate_drag_curve_multi, _drag)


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

    def test_headwind_reduces_downrange_velocity(self):
        calm = calculate_dope(Shot(900,.35,max_range_m=500))
        headwind = calculate_dope(Shot(900,.35,max_range_m=500,wind_mps=10,wind_angle_deg=0))
        self.assertLess(headwind[-1].velocity_mps, calm[-1].velocity_mps)

    def test_tailwind_increases_downrange_velocity(self):
        calm = calculate_dope(Shot(900,.35,max_range_m=500))
        tailwind = calculate_dope(Shot(900,.35,max_range_m=500,wind_mps=10,wind_angle_deg=180))
        self.assertGreater(tailwind[-1].velocity_mps, calm[-1].velocity_mps)

    def test_crosswind_changes_lateral_drift_without_headwind_component(self):
        calm = calculate_dope(Shot(900,.35,max_range_m=500))
        crosswind = calculate_dope(Shot(900,.35,max_range_m=500,wind_mps=10,wind_angle_deg=90))
        self.assertAlmostEqual(calm[-1].velocity_mps, crosswind[-1].velocity_mps, delta=.5)
        self.assertGreater(abs(crosswind[-1].wind_drift_cm), .1)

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

    def test_multi_range_drag_curve_fit_recovers_shape_and_scale(self):
        measurements=[
            (distance,velocity_at_range(900,.35,distance,8.0,2.6))
            for distance in (100,250,400,600)
        ]
        fit=calibrate_drag_curve_multi(900,.35,measurements)
        self.assertAlmostEqual(fit["drag_scale"],8.0,delta=.08)
        self.assertAlmostEqual(fit["drag_velocity_exponent"],2.6,delta=.03)
        self.assertLess(fit["rmse_mps"],.05)
        self.assertEqual(fit["sample_count"],4)

    def test_drag_curve_fit_rejects_insufficient_velocity_spread(self):
        samples=[
            (distance,velocity_at_range(900,.35,distance,1.0,2.0))
            for distance in (100,200,300)
        ]
        with self.assertRaisesRegex(ValueError,"2 m/s"):
            calibrate_drag_curve_multi(900,.35,samples)

    def test_drag_curve_fit_requires_three_distinct_ranges(self):
        with self.assertRaisesRegex(ValueError,"three distinct"):
            calibrate_drag_curve_multi(900,.35,[(100,850),(200,800)])

    def test_empirical_drag_curve_is_continuous_at_profile_knots(self):
        for speed in (450,750,1050):
            before=_drag(speed-1e-4,.35)
            after=_drag(speed+1e-4,.35)
            self.assertLess(abs(after-before)/before,1e-6)

    def test_drag_velocity_exponent_changes_curve_shape(self):
        stronger_low_speed_drag=velocity_at_range(900,.35,600,1.0,1.5)
        weaker_low_speed_drag=velocity_at_range(900,.35,600,1.0,3.5)
        self.assertGreater(weaker_low_speed_drag,stronger_low_speed_drag)

    def test_invalid_drag_velocity_exponent_rejected(self):
        with self.assertRaisesRegex(ValueError,"Drag velocity exponent"):
            calculate_dope(Shot(900,.35,max_range_m=300,drag_velocity_exponent=4.5))

    def test_terminal_falloff_calibration_recovers_exponents(self):
        samples = []
        for velocity in (700, 500, 300):
            ratio = velocity / 900
            samples.append((velocity, 50 * ratio**.91, 40 * ratio**.75))
        fit = calibrate_terminal_falloff_exponents(50,40,900,samples)
        self.assertAlmostEqual(fit["damage_exponent"],.91,places=8)
        self.assertAlmostEqual(fit["penetration_exponent"],.75,places=8)
        self.assertEqual(fit["sample_count"],3)

    def test_terminal_falloff_calibration_caps_gravity_boosted_speed_at_muzzle(self):
        samples=[
            (700,50*(700/900)**.91,40*(700/900)**.75),
            (500,50*(500/900)**.91,40*(500/900)**.75),
            (950,50,40),
        ]
        fit=calibrate_terminal_falloff_exponents(50,40,900,samples)
        self.assertAlmostEqual(fit["damage_exponent"],.91,places=8)
        self.assertAlmostEqual(fit["penetration_exponent"],.75,places=8)

    def test_terminal_falloff_calibration_requires_distinct_ranges(self):
        with self.assertRaisesRegex(ValueError,"distinct"):
            calibrate_terminal_falloff_exponents(
                50,40,900,[(700,45,35),(700,44,34)]
            )

    def test_terminal_stats_fall_with_velocity(self):
        damage, penetration = scale_terminal_stats(50, 27, 890, 769.6)
        self.assertAlmostEqual(damage, 43.8, delta=.15)
        self.assertAlmostEqual(penetration, 24.1, delta=.15)

    def test_terminal_stats_do_not_exceed_muzzle_values(self):
        damage, penetration = scale_terminal_stats(50, 27, 890, 950)
        self.assertEqual(damage, 50)
        self.assertEqual(penetration, 27)

    def test_shot_uses_calibrated_terminal_falloff_exponents(self):
        default = calculate_dope(Shot(900,.35,max_range_m=500,
                                      base_damage=50,base_penetration=40))
        calibrated = calculate_dope(Shot(900,.35,max_range_m=500,
                                         base_damage=50,base_penetration=40,
                                         damage_falloff_exponent=2.0,
                                         penetration_falloff_exponent=2.0))
        self.assertLess(calibrated[-1].damage_at_range,default[-1].damage_at_range)
        self.assertLess(calibrated[-1].penetration_at_range,default[-1].penetration_at_range)

    def test_range_rows_include_terminal_stats_when_supplied(self):
        rows = calculate_dope(Shot(890, .304, max_range_m=400,
                                   base_damage=50, base_penetration=27))
        self.assertIsNotNone(rows[-1].damage_at_range)
        self.assertIsNotNone(rows[-1].penetration_at_range)
        self.assertLess(rows[-1].damage_at_range, 50)
        self.assertLess(rows[-1].penetration_at_range, 27)

    def test_drag_calibration_recovers_known_scale(self):
        measured = velocity_at_range(900, .35, 400, 2.4)
        fitted = calibrate_drag_scale(900, .35, 400, measured)
        self.assertAlmostEqual(fitted, 2.4, places=5)

    def test_drag_calibration_allows_gravity_boosted_speed_above_muzzle(self):
        measured=velocity_at_range(900,.35,300,.001)
        self.assertGreater(measured,900)
        fitted=calibrate_drag_scale(900,.35,300,measured)
        self.assertAlmostEqual(fitted,.001,places=4)

    def test_velocity_at_range_interpolates_fractional_distance(self):
        near = velocity_at_range(900, .35, 100.1)
        far = velocity_at_range(900, .35, 100.9)
        self.assertGreater(near, far)
        self.assertLess(far, 900)

    def test_drag_fit_diagnostics_report_residual_quality(self):
        samples = [
            (100, velocity_at_range(900,.35,100,2.4)),
            (300, velocity_at_range(900,.35,300,2.4)),
            (500, velocity_at_range(900,.35,500,2.4)),
        ]
        report = drag_fit_diagnostics(900,.35,samples,2.4)
        self.assertEqual(report["sample_count"],3)
        self.assertLess(report["rmse_mps"],.01)
        self.assertLess(report["max_absolute_error_mps"],.01)
        self.assertEqual(len(report["residuals_mps"]),3)

    def test_drag_fit_diagnostics_reject_unreachable_measurements(self):
        with self.assertRaisesRegex(ValueError,"did not reach"):
            drag_fit_diagnostics(10,.05,[(300,8)],100)

    def test_multi_range_drag_calibration_recovers_known_scale(self):
        samples = [
            (100, velocity_at_range(900, .35, 100, 2.4)),
            (300, velocity_at_range(900, .35, 300, 2.4)),
            (500, velocity_at_range(900, .35, 500, 2.4)),
        ]
        fitted = calibrate_drag_scale_multi(900, .35, samples)
        self.assertAlmostEqual(fitted, 2.4, places=3)

    def test_multi_range_drag_calibration_rejects_impossible_measurement(self):
        samples = [
            (100, velocity_at_range(900, .35, 100, 2.4)),
            (300, 900.01),
        ]
        with self.assertRaisesRegex(ValueError, "outside the model"):
            calibrate_drag_scale_multi(900, .35, samples)

    def test_multi_range_drag_calibration_rejects_duplicate_ranges(self):
        with self.assertRaisesRegex(ValueError, "unique"):
            calibrate_drag_scale_multi(900, .35, [(100, 850), (100, 820)])

    def test_multi_range_drag_calibration_requires_two_points(self):
        with self.assertRaisesRegex(ValueError, "At least two"):
            calibrate_drag_scale_multi(900, .35, [(100, 850)])

    def test_drag_scale_changes_retained_velocity(self):
        default = calculate_dope(Shot(900,.35,max_range_m=400))
        calibrated = calculate_dope(Shot(900,.35,max_range_m=400,drag_scale=2.0))
        self.assertLess(calibrated[-1].velocity_mps, default[-1].velocity_mps)

    def test_invalid_terminal_falloff_exponents_rejected(self):
        with self.assertRaisesRegex(ValueError,"exponents"):
            calculate_dope(Shot(900,.35,max_range_m=300,
                                damage_falloff_exponent=float("nan")))
        with self.assertRaisesRegex(ValueError,"cannot be negative"):
            calculate_dope(Shot(900,.35,max_range_m=300,
                                penetration_falloff_exponent=-.1))

    def test_drag_scale_above_supported_fit_bounds_rejected(self):
        with self.assertRaisesRegex(ValueError,"between 0.001 and 100"):
            calculate_dope(Shot(900,.35,max_range_m=300,drag_scale=101))

    def test_invalid_drag_scale_rejected(self):
        with self.assertRaises(ValueError):
            calculate_dope(Shot(900,.35,max_range_m=300,drag_scale=0))

    def test_energy_unknown_without_mass(self):
        rows=calculate_dope(Shot(900,.35,max_range_m=100))
        self.assertIsNone(rows[-1].energy_j)

    def test_velocity_modifiers_stack_additively(self):
        self.assertAlmostEqual(apply_velocity_modifiers(900,5,-2,1),936)

    def test_velocity_modifier_rejects_overflow_and_malformed_inputs(self):
        for args in ((1e308,100),(900,"not-a-number"),(900,1e308,1e308)):
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    apply_velocity_modifiers(*args)

    def test_boolean_velocity_modifier_is_rejected(self):
        with self.assertRaises(ValueError):
            apply_velocity_modifiers(True,5)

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
