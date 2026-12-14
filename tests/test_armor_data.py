import unittest
from ballistics.armor_data import armor_items, effective_coverage_pct


class ArmorDataTests(unittest.TestCase):
    def test_extracts_live_armor_properties(self):
        result = armor_items([{
            "id": "vest-1", "name": "Test Vest", "types": ["armor"],
            "properties": {
                "class": 5, "durability": 60, "material": "Ceramic",
                "zones": ["Thorax", "Stomach"], "bluntThroughput": .1,
                "armorSlots": [{"name": "Front plate"}],
            },
        }])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["armor_class"], 5)
        self.assertEqual(result[0]["durability"], 60)
        self.assertEqual(result[0]["material"], "Ceramic")
        self.assertEqual(result[0]["zones"], ["Thorax", "Stomach"])
        self.assertEqual(result[0]["blunt_throughput_pct"], 10)
        self.assertEqual(len(result[0]["armor_slots"]), 1)

    def test_extracts_helmet_ricochet_parameters(self):
        result = armor_items([{
            "id": "helmet-1", "name": "Helmet", "types": ["helmet"],
            "properties": {"class": 4, "durability": 40, "material": "ArmorSteel",
                           "headZones": ["Top"], "ricochetX": .2,
                           "ricochetY": .4, "ricochetZ": .8},
        }])
        self.assertEqual(result[0]["zones"], ["Top"])
        self.assertEqual(result[0]["ricochet"]["ricochetY"], .4)

    def test_zone_objects_are_normalized_to_display_names(self):
        result=armor_items([{
            "id":"plate","name":"Plate","types":["armorPlate"],
            "properties":{
                "class":4,"durability":50,"material":"UHMWPE",
                "zones":[{"id":"thorax","name":"Thorax"},{"_id":"stomach"}],
                "bluntThroughput":120,
            },
        }])[0]
        self.assertEqual(result["zones"],["Thorax","stomach"])
        self.assertIsNone(result["blunt_throughput_pct"])

    def test_non_finite_and_fractional_live_values_are_not_trusted(self):
        result = armor_items([{
            "id": "bad-armor", "name": "Bad Armor", "types": ["armor"],
            "properties": {
                "class": 5.5, "durability": float("inf"),
                "bluntThroughput": float("nan"),
            },
        }])
        self.assertIsNone(result[0]["armor_class"])
        self.assertIsNone(result[0]["durability"])
        self.assertIsNone(result[0]["blunt_throughput_pct"])

    def test_nonpositive_maximum_durability_remains_unknown(self):
        result=armor_items([{
            "id":"broken-profile","name":"Invalid Durability","types":["armor"],
            "properties":{"class":4,"durability":0,"material":"Ceramic"},
        }])[0]
        self.assertIsNone(result["durability"])

    def test_excessive_maximum_durability_is_not_silently_clipped(self):
        result=armor_items([{
            "id":"huge-armor","name":"Huge Armor","types":["armor"],
            "properties":{"class":4,"durability":2000,"material":"Ceramic"},
        }])[0]
        self.assertIsNone(result["durability"])

    def test_ignores_non_armor_items(self):
        self.assertEqual(armor_items([{"id": "gun", "types": ["gun"], "properties": {}}]), [])

    def test_unprotected_selected_zone_has_zero_armor_coverage(self):
        profile = {"zones": ["Thorax", "Stomach"]}
        self.assertEqual(effective_coverage_pct(profile, "Head", 85), 0)
        self.assertEqual(effective_coverage_pct(profile, "thorax", 85), 85)

    def test_unknown_zone_uses_manual_coverage(self):
        self.assertEqual(effective_coverage_pct({"zones": []}, "Head", 65), 65)

    def test_unknown_fields_stay_unknown(self):
        result = armor_items([{"id": "a", "types": ["armor"], "properties": {}}])
        self.assertIsNone(result[0]["armor_class"])
        self.assertIsNone(result[0]["blunt_throughput_pct"])


if __name__ == "__main__":
    unittest.main()
