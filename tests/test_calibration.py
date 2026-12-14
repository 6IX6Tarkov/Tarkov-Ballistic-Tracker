import unittest

from ballistics.calibration import (
    resolve_drag_calibration,
    resolve_terminal_falloff,
    terminal_calibration_matches,
    DRAG_CALIBRATION_MODEL_VERSION,
    TERMINAL_CALIBRATION_MODEL_VERSION,
)


class CalibrationMetadataTests(unittest.TestCase):
    def test_drag_fit_requires_matching_ballistic_coefficient(self):
        record={"model_version":DRAG_CALIBRATION_MODEL_VERSION,"scale":2.4,
                "drag_velocity_exponent":2.6,"ballistic_coefficient":.35,
                "muzzle_velocity_mps":900}
        self.assertEqual(resolve_drag_calibration(record,.35,900),(2.4,2.6,True))
        self.assertEqual(resolve_drag_calibration(record,.4,900),(1.0,2.0,False))
        self.assertEqual(resolve_drag_calibration(record,.35,910),(1.0,2.0,False))

    def test_drag_scale_outside_fit_bounds_is_stale(self):
        record={"model_version":DRAG_CALIBRATION_MODEL_VERSION,"scale":101,
                "drag_velocity_exponent":2.0,"ballistic_coefficient":.35,
                "muzzle_velocity_mps":900}
        self.assertEqual(resolve_drag_calibration(record,.35,900),(1.0,2.0,False))

    def test_drag_fit_from_previous_model_version_is_stale(self):
        record={"model_version":DRAG_CALIBRATION_MODEL_VERSION-1,
                "scale":2.4,"drag_velocity_exponent":2.0,
                "ballistic_coefficient":.35,"muzzle_velocity_mps":900}
        self.assertEqual(resolve_drag_calibration(record,.35,900),(1.0,2.0,False))

    def test_legacy_drag_scale_without_metadata_is_stale(self):
        self.assertEqual(resolve_drag_calibration(2.4,.35,900),(1.0,2.0,False))

    def test_invalid_drag_fit_values_fall_back_to_defaults(self):
        record={"model_version":DRAG_CALIBRATION_MODEL_VERSION,"scale":float("inf"),
                "drag_velocity_exponent":2.0,"ballistic_coefficient":.35,
                "muzzle_velocity_mps":900}
        self.assertEqual(resolve_drag_calibration(record,.35,900),(1.0,2.0,False))

    def test_terminal_fit_requires_all_source_inputs_to_match(self):
        record={
            "model_version":TERMINAL_CALIBRATION_MODEL_VERSION,
            "base_damage":50,"base_penetration":40,"ballistic_coefficient":.35,
            "muzzle_velocity_mps":900,"drag_scale":2.4,
            "drag_velocity_exponent":2.6,"damage_exponent":.91,
            "penetration_exponent":.75,
        }
        self.assertTrue(terminal_calibration_matches(record,50,40,.35,900,2.4,2.6))
        self.assertFalse(terminal_calibration_matches(record,50,40,.35,910,2.4,2.6))
        self.assertFalse(terminal_calibration_matches(record,50,40,.35,900,2.4,2.5))
        self.assertFalse(terminal_calibration_matches(record,50,39,.35,900,2.4,2.6))

    def test_terminal_fit_from_previous_model_version_is_stale(self):
        record={
            "model_version":TERMINAL_CALIBRATION_MODEL_VERSION-1,
            "base_damage":50,"base_penetration":40,"ballistic_coefficient":.35,
            "muzzle_velocity_mps":900,"drag_scale":1.0,
            "drag_velocity_exponent":2.0,"damage_exponent":.91,
            "penetration_exponent":.75,
        }
        self.assertFalse(terminal_calibration_matches(record,50,40,.35,900,1.0,2.0))

    def test_missing_or_invalid_terminal_inputs_fail_closed(self):
        self.assertFalse(terminal_calibration_matches({},None,40,.35,900,1.0,2.0))
        record={
            "model_version":TERMINAL_CALIBRATION_MODEL_VERSION,
            "base_damage":50,"base_penetration":40,"ballistic_coefficient":.35,
            "muzzle_velocity_mps":900,"drag_scale":1.0,
            "drag_velocity_exponent":4.5,"damage_exponent":.91,
            "penetration_exponent":.75,
        }
        self.assertFalse(terminal_calibration_matches(record,50,40,.35,900,1.0,4.5))

    def test_stale_terminal_fit_uses_explicit_defaults(self):
        self.assertEqual(
            resolve_terminal_falloff({},50,40,.35,900,1.0,2.0),
            (.91,.75,False),
        )


if __name__ == "__main__":
    unittest.main()
