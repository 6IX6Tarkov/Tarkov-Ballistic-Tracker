import os
import unittest
from unittest.mock import patch
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication
import main


class DesktopSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_offline_game_data_failure_keeps_window_usable(self):
        def failed_load(*_args, **_kwargs):
            time.sleep(.05)
            raise RuntimeError("offline test")

        with patch("main.read_json", return_value={}), patch("main.load_parts", side_effect=failed_load):
            window = main.Window()
            worker = window._parts_loader
            if worker is not None and worker.isRunning():
                loop = QEventLoop()
                worker.finished.connect(loop.quit)
                QTimer.singleShot(5000, loop.quit)
                loop.exec()
            self.app.processEvents()
        try:
            self.assertIn("GAME DATA UNAVAILABLE", window.status.text())
            self.assertEqual(window.weapon_name.count(), 1)
            self.assertIn("unavailable", window.weapon_name.itemText(0).casefold())
        finally:
            window.close()

    def test_manual_velocity_can_drive_round_with_missing_live_velocity(self):
        feed=[{
            "id":"ammo-no-velocity","name":"Velocity Missing Round","types":["ammo"],
            "properties":{"ballisticCoeficient":.35,"damage":45,"penetrationPower":30},
        }]
        def fake_load_parts(*_args, **_kwargs):
            time.sleep(.05)
            return feed

        with patch("main.read_json",return_value={}), patch("main.load_parts",side_effect=fake_load_parts):
            window=main.Window()
            worker=window._parts_loader
            if worker is not None and worker.isRunning():
                loop=QEventLoop()
                worker.finished.connect(loop.quit)
                QTimer.singleShot(5000,loop.quit)
                loop.exec()
            self.app.processEvents()
        try:
            self.assertEqual(window.vel.value(),0)
            window.vel.setValue(850)
            self.assertIn("MANUAL BASE VELOCITY",window.status.text())
            window.calculate()
            self.assertGreater(window.table.rowCount(),0)
            self.assertIn("10,000 independent shot trials",window.armor_wear_result.text())
        finally:
            window.close()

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
        def fake_load_parts(*_args, **_kwargs):
            time.sleep(.05)
            return feed

        with patch("main.read_json", return_value={}), patch("main.load_parts", side_effect=fake_load_parts):
            window = main.Window()
            worker = window._parts_loader
            if worker is not None and worker.isRunning():
                loop = QEventLoop()
                worker.finished.connect(loop.quit)
                QTimer.singleShot(5000, loop.quit)
                loop.exec()
            self.app.processEvents()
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
