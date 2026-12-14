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

    def test_probability_and_projectile_fields_are_validated(self):
        result=ammunition_items([{
            "id":"ammo-fields","name":"Buckshot","types":["ammo"],
            "properties":{
                "fragmentationChance":.12,"ricochetChance":1.1,
                "penetrationChance":float("nan"),"penetrationPowerDeviation":-2,
                "projectileCount":8.0,
            },
        }])[0]
        self.assertEqual(result["fragmentation_chance"],.12)
        self.assertIsNone(result["ricochet_chance"])
        self.assertIsNone(result["penetration_chance"])
        self.assertIsNone(result["penetration_deviation"])
        self.assertEqual(result["projectile_count"],8)

    def test_out_of_range_armor_damage_modifier_remains_unknown(self):
        for value in (-1,201,float("inf")):
            with self.subTest(value=value):
                result=ammunition_items([{
                    "id":"ammo","name":"Round","types":["ammo"],
                    "properties":{"armorDamage":value},
                }])[0]
                self.assertIsNone(result["armor_damage_pct"])

    def test_boolean_values_are_not_accepted_as_numeric_ammo_stats(self):
        result=ammunition_items([{
            "id":"bool-ammo","name":"Boolean Ammo","types":["ammo"],
            "properties":{"initialSpeed":True,"ballisticCoeficient":False,
                          "fragmentationChance":True,"projectileCount":True},
        }])[0]
        self.assertIsNone(result["velocity_mps"])
        self.assertIsNone(result["bc"])
        self.assertIsNone(result["fragmentation_chance"])
        self.assertIsNone(result["projectile_count"])

    def test_fractional_or_excessive_projectile_count_is_unknown(self):
        for count in (2.5,0,101,float("inf")):
            with self.subTest(count=count):
                result=ammunition_items([{
                    "id":"ammo","name":"Round","types":["ammo"],
                    "properties":{"projectileCount":count},
                }])[0]
                self.assertIsNone(result["projectile_count"])

    def test_velocity_and_bc_outside_supported_ui_ranges_remain_unknown(self):
        result=ammunition_items([{
            "id":"out-of-range","name":"Out of Range","types":["ammo"],
            "properties":{"initialSpeed":2500,"ballisticCoeficient":2.5},
        }])[0]
        self.assertIsNone(result["velocity_mps"])
        self.assertIsNone(result["bc"])

    def test_ballistic_coefficient_below_supported_minimum_remains_unknown(self):
        result=ammunition_items([{
            "id":"low-bc","name":"Low BC","types":["ammo"],
            "properties":{"ballisticCoeficient":.01},
        }])[0]
        self.assertIsNone(result["bc"])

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

    def test_malformed_weapon_properties_do_not_break_ammo_filter(self):
        ammo=[{"id":"a1"},{"id":"a2"}]
        self.assertEqual(compatible_ammunition({"properties":"bad"},ammo),ammo)
        self.assertEqual(compatible_ammunition({"properties":{"allowedAmmo":"bad"}},ammo),ammo)
        self.assertEqual(merge_ammunition(["bad"],[{"name":"custom"}])[0]["name"],"custom")

    def test_empty_allowlist_does_not_hide_ammo(self):
        self.assertEqual(len(compatible_ammunition({"properties": {}}, [{"id": "a"}])), 1)

    def test_saved_user_ammo_is_sanitized_before_ui_use(self):
        merged=merge_ammunition([], [{
            "name":"Edited Round","velocity_mps":float("nan"),"bc":"inf",
            "damage":-5,"penetration":"not-a-number",
            "fragmentation_chance":1.5,"ricochet_chance":.2,
            "projectile_count":2.5,"bullet_mass_g":float("inf"),
        }])
        ammo=merged[0]
        for key in ("velocity_mps","bc","damage","penetration",
                    "fragmentation_chance","projectile_count","bullet_mass_g"):
            self.assertIsNone(ammo[key],key)
        self.assertEqual(ammo["ricochet_chance"],.2)

    def test_live_values_take_precedence_over_same_named_user_round(self):
        live = [{"id": "api-1", "name": "Round", "velocity_mps": 900}]
        user = [{"name": "Round", "velocity_mps": 700}, {"name": "Custom"}]
        merged = merge_ammunition(live, user)
        self.assertEqual(len(merged), 2)
        self.assertEqual(next(x for x in merged if x["name"] == "Round")["velocity_mps"], 900)


if __name__ == "__main__":
    unittest.main()
