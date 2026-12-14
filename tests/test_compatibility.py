import unittest

from ballistics.compatibility import barrel_items, muzzle_items


class CompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.barrel = {
            "id": "barrel-a",
            "name": "Test Barrel",
            "properties": {
                "slots": [{
                    "id": "mod_muzzle",
                    "name": "Muzzle",
                    "nameId": "mod_muzzle",
                    "filters": {
                        "allowedItems": [{"id": "muzzle-good"}],
                        "excludedItems": [],
                    },
                }]
            },
        }
        self.items = [
            {"id": "barrel-a", "name": "Test Barrel", "types": ["mods"]},
            {"id": "barrel-b", "name": "Wrong Barrel", "types": ["mods"]},
            {"id": "muzzle-good", "name": "Compatible Brake", "types": ["mods"]},
            {"id": "muzzle-bad", "name": "Incompatible Suppressor", "types": ["mods"]},
        ]

    def test_barrel_filter_uses_weapon_slot_allow_list(self):
        weapon = {
            "properties": {
                "slots": [{
                    "id": "mod_barrel",
                    "name": "Barrel",
                    "nameId": "mod_barrel",
                    "filters": {"allowedItems": [{"id": "barrel-a"}]},
                }]
            }
        }
        self.assertEqual([x["id"] for x in barrel_items(weapon, self.items)], ["barrel-a"])

    def test_muzzle_filter_uses_selected_barrel_slot_allow_list(self):
        self.assertEqual([x["id"] for x in muzzle_items(self.barrel, self.items)], ["muzzle-good"])

    def test_unknown_slot_data_does_not_allow_everything(self):
        parent = {"properties": {"slots": [{"id": "mod_muzzle", "name": "Muzzle"}]}}
        self.assertEqual(muzzle_items(parent, self.items), [])


if __name__ == "__main__":
    unittest.main()
