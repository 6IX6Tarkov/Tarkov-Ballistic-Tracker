import json
import unittest
from pathlib import Path


class AmmunitionCatalogueTests(unittest.TestCase):
    def test_catalogue_is_valid_and_has_numeric_ballistics(self):
        path = Path(__file__).resolve().parents[1] / "data" / "ammunition.json"
        catalogue = json.loads(path.read_text(encoding="utf-8"))
        self.assertTrue(catalogue["ammunition"])
        for ammo in catalogue["ammunition"]:
            with self.subTest(ammo=ammo.get("name")):
                self.assertIsInstance(ammo["name"], str)
                self.assertTrue(ammo["name"].strip())
                self.assertIsInstance(ammo["caliber"], str)
                for field in ("velocity_mps", "damage", "penetration", "bc"):
                    self.assertIsInstance(ammo[field], (int, float), f"{field} must be numeric")
                    self.assertGreater(ammo[field], 0, f"{field} must be positive")


if __name__ == "__main__":
    unittest.main()
