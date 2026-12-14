import unittest

from ballistics.ammo import ammunition_items, compatible_ammunition, merge_ammunition


class AmmunitionTests(unittest.TestCase):
    def test_extracts_live_ammo_fields_without_guessing(self):
        items = [{
            "id": "ammo-1", "name": "Test Round", "types": ["ammo"],
            "properties": {
                "caliber": "5.56x45mm", "initialSpeed": 910,
                "ballisticCoeficient": 0.32, "damage": 50,
                "penetrationPower": 42, "armorDamage": 58, "penetrationPowerDeviation": 3,
                "penetrationChance": 0.7, "ricochetChance": 0.2,
                "accuracyModifier": -0.02,
                "recoilModifier": 0.01, "projectileCount": 1,
                "bulletMassGrams": 4.0, "bulletDiameterMilimeters": 5.7,
            },
        }, {"id": "gun-1", "types": ["gun"], "properties": {}}]
        result = ammunition_items(items)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["velocity_mps"], 910)
        self.assertEqual(result[0]["bc"], 0.32)
        self.assertEqual(result[0]["penetration"], 42)
        self.assertEqual(result[0]["armor_damage_pct"], 58)
        self.assertEqual(result[0]["penetration_deviation"], 3)
        self.assertEqual(result[0]["penetration_chance"], 0.7)
        self.assertEqual(result[0]["ricochet_chance"], 0.2)
        self.assertEqual(result[0]["source"], "Tarkov.dev live item data")

    def test_non_finite_live_values_remain_unknown(self):
        result = ammunition_items([{
            "id": "ammo-invalid", "name": "Invalid Round", "types": ["ammo"],
            "properties": {
                "initialSpeed": float("inf"),
                "ballisticCoefficient": float("nan"),
                "damage": float("-inf"),
                "penetrationPower": "nan",
            },
        }])
        self.assertIsNone(result[0]["velocity_mps"])
        self.assertIsNone(result[0]["bc"])
        self.assertIsNone(result[0]["damage"])
        self.assertIsNone(result[0]["penetration"])

    def test_missing_velocity_and_bc_remain_unknown(self):
        result = ammunition_items([{
            "id": "ammo-2", "name": "Unknown Round", "types": ["ammo"],
            "properties": {"damage": 20},
        }])
        self.assertIsNone(result[0]["velocity_mps"])
        self.assertIsNone(result[0]["bc"])

    def test_weapon_allowed_ammo_filter(self):
        weapon = {"properties": {"allowedAmmo": [{"id": "a1"}, {"id": "a2"}]}}
        ammo = [{"id": "a1"}, {"id": "a3"}, {"name": "custom", "data_status": "user"}]
        self.assertEqual([x.get("id") for x in compatible_ammunition(weapon, ammo)], ["a1", None])

    def test_empty_allowlist_does_not_hide_ammo(self):
        self.assertEqual(len(compatible_ammunition({"properties": {}}, [{"id": "a"}])), 1)

    def test_live_values_take_precedence_over_same_named_user_round(self):
        live = [{"id": "api-1", "name": "Round", "velocity_mps": 900}]
        user = [{"name": "Round", "velocity_mps": 700}, {"name": "Custom"}]
        merged = merge_ammunition(live, user)
        self.assertEqual(len(merged), 2)
        self.assertEqual(next(x for x in merged if x["name"] == "Round")["velocity_mps"], 900)


if __name__ == "__main__":
    unittest.main()
