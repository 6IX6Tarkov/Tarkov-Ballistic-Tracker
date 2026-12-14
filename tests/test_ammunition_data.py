import json
import tempfile
import unittest
from pathlib import Path

from ballistics.catalogue import build_ammo_search_index, load_ammunition, normalize_ammo_query


class AmmunitionCatalogueTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(__file__).resolve().parents[1] / "data" / "ammunition.json"
        self.catalogue = load_ammunition(self.path)

    def test_catalogue_is_valid_and_has_numeric_ballistics(self):
        self.assertTrue(self.catalogue)
        for ammo in self.catalogue:
            with self.subTest(ammo=ammo.get("name")):
                self.assertIsInstance(ammo["name"], str)
                self.assertTrue(ammo["name"].strip())
                self.assertIsInstance(ammo["caliber"], str)
                for field in ("velocity_mps", "damage", "penetration", "bc"):
                    self.assertIsInstance(ammo[field], (int, float))
                    self.assertGreater(ammo[field], 0)

    def test_igolnik_alias_resolves_to_english_in_game_name(self):
        index = build_ammo_search_index(self.catalogue)
        position = index[normalize_ammo_query("Igolnik")]
        self.assertEqual(self.catalogue[position]["name"], "5.45x39mm PPBS gs Igolnik")

    def test_aliases_do_not_replace_display_names(self):
        index = build_ammo_search_index(self.catalogue)
        item = self.catalogue[index[normalize_ammo_query("PPBS")]]
        self.assertEqual(item["name"], "5.45x39mm PPBS gs Igolnik")

    def test_duplicate_aliases_are_rejected(self):
        payload = {"ammunition": [
            {"name": "Round A", "aliases": ["shared"]},
            {"name": "Round B", "aliases": ["SHARED"]},
        ]}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ammo.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_ammunition(path)


if __name__ == "__main__":
    unittest.main()
