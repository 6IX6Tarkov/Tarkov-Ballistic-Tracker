import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
import main


class DesktopSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_window_builds_and_populates_extended_dope_table(self):
        feed = [{
            "id": "ammo-smoke",
            "name": "Smoke Test Round",
            "types": ["ammo"],
            "properties": {
                "caliber": "5.56x45mm",
                "initialSpeed": 900,
                "ballisticCoeficient": .35,
                "damage": 50,
                "penetrationPower": 40,
                "armorDamage": 50,
                "fragmentationChance": .1,
                "ricochetChance": .05,
                "projectileCount": 8,
                "bulletMassGrams": 4.0,
            },
        }]
        with patch("main.read_json", return_value={}), patch("main.load_parts", return_value=feed):
            window = main.Window()
        try:
            self.assertEqual(window.table.columnCount(), 18)
            self.assertGreater(window.table.rowCount(), 0)
            self.assertIn("Frag", window.table.horizontalHeaderItem(13).text())
            self.assertIn("Ricochet", window.table.horizontalHeaderItem(15).text())
            self.assertIn("57.0%", window.table.item(0, 13).text())
            self.assertEqual(window.table.item(0, 15).text(), "5.0%")
        finally:
            window.close()


if __name__ == "__main__":
    unittest.main()
