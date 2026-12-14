import unittest

from ballistics.compatibility import (attachment_slots, slot_items, weapon_items, _items_from_payload, item_conflicts, filter_conflicting_items)


class CompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.parts = [
            {"id": "weapon", "name": "Test Rifle", "types": ["gun"], "properties": {
                "slots": [{
                    "id": "mod_barrel", "name": "Barrel", "nameId": "mod_barrel",
                    "filters": {"allowedItems": ["barrel-good"], "excludedItems": [],
                                "allowedCategories": [], "excludedCategories": []},
                }]
            }},
            {"id": "barrel-good", "name": "Compatible Barrel", "types": ["mods"],
             "properties": {"slots": [{
                 "id": "mod_muzzle", "name": "Muzzle", "nameId": "mod_muzzle",
                 "filters": {"allowedItems": [{"id": "muzzle-good"}], "excludedItems": [],
                             "allowedCategories": [], "excludedCategories": []},
             }]}},
            {"id": "barrel-bad", "name": "Wrong Barrel", "types": ["mods"]},
            {"id": "muzzle-good", "name": "Compatible Brake", "types": ["mods"]},
            {"id": "muzzle-bad", "name": "Incompatible Suppressor", "types": ["mods"]},
        ]

    def test_weapon_list_contains_guns(self):
        self.assertEqual([item["id"] for item in weapon_items(self.parts)], ["weapon"])

    def test_slot_filter_accepts_only_explicit_allowed_item(self):
        slots = attachment_slots(self.parts[0])
        self.assertEqual([item["id"] for item in slot_items(slots[0], self.parts)], ["barrel-good"])

    def test_nested_muzzle_slot_is_available_only_after_barrel_selection(self):
        barrel = next(item for item in self.parts if item["id"] == "barrel-good")
        slots = attachment_slots(barrel)
        self.assertEqual([item["id"] for item in slot_items(slots[0], self.parts)], ["muzzle-good"])

    def test_unknown_slot_filter_fails_closed(self):
        slot = {"id": "mod_unknown", "filters": {}}
        self.assertEqual(slot_items(slot, self.parts), [])

    def test_allowed_category_and_exclusions_are_applied(self):
        slot = {"filters": {
            "allowedItems": [],
            "allowedCategories": [{"id": "muzzle-category"}],
            "excludedItems": [{"id": "muzzle-bad"}],
            "excludedCategories": [],
        }}
        candidates = [
            {"id": "muzzle-good", "categories": [{"id": "muzzle-category"}]},
            {"id": "muzzle-bad", "categories": [{"id": "muzzle-category"}]},
        ]
        self.assertEqual([item["id"] for item in slot_items(slot, candidates)], ["muzzle-good"])

    def test_explicit_item_conflicts_are_symmetric(self):
        brake = {"id": "brake", "conflictingItems": ["suppressor"]}
        suppressor = {"id": "suppressor"}
        optic = {"id": "optic"}
        self.assertTrue(item_conflicts(brake, suppressor))
        self.assertTrue(item_conflicts(suppressor, brake))
        self.assertFalse(item_conflicts(brake, optic))

    def test_conflicting_candidates_are_removed(self):
        installed = {"id": "brake", "conflictingItems": [{"id": "suppressor"}]}
        candidates = [
            {"id": "suppressor", "name": "Suppressor"},
            {"id": "optic", "name": "Optic"},
        ]
        self.assertEqual(
            [item["id"] for item in filter_conflicting_items(candidates, [installed])],
            ["optic"],
        )

    def test_conflicting_slot_ids_remove_blocked_slot_candidates(self):
        installed = {"id": "optic-mount", "conflictingSlotIds": ["mod_scope"]}
        candidates = [
            {"id": "scope", "name": "Scope"},
            {"id": "stock", "name": "Stock"},
        ]
        filtered = filter_conflicting_items(
            candidates, [(installed, "mod_mount")], candidate_slot_id="mod_scope"
        )
        self.assertEqual([item["id"] for item in filtered], ["stock"])

    def test_conflicting_slot_id_objects_are_normalized(self):
        installed={"id":"mount","conflictingSlotIds":[{"id":"mod_scope"}]}
        candidates=[{"id":"scope"},{"id":"grip"}]
        filtered=filter_conflicting_items(
            candidates,[(installed,"mod_mount")],candidate_slot_id="mod_scope"
        )
        self.assertEqual([item["id"] for item in filtered],["grip"])

    def test_items_payload_and_translation_dictionary_are_joined(self):
        payload = {"data": {"item-id": {"id": "item-id", "name": "item-id Name", "types": ["gun"]}}}
        items = _items_from_payload(payload, {"item-id Name": "Translated Rifle"})
        self.assertEqual(items[0]["name"], "Translated Rifle")


if __name__ == "__main__":
    unittest.main()
