import json
import tempfile
import unittest
from pathlib import Path

from ballistics.storage import read_json, write_json_atomic


class JsonStorageTests(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "nested" / "settings.json"
            payload = {"scale": 1.25, "items": ["a", "b"]}
            write_json_atomic(path, payload)
            self.assertEqual(read_json(path, {}), payload)

    def test_missing_file_returns_default(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "missing.json"
            self.assertEqual(read_json(path, {"fallback": True}), {"fallback": True})

    def test_corrupt_file_returns_default(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "broken.json"
            path.write_text("{not json", encoding="utf-8")
            self.assertEqual(read_json(path, []), [])

    def test_nonstandard_nan_json_uses_safe_default(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"corrupt.json"
            path.write_text('{"value": NaN}',encoding="utf-8")
            self.assertEqual(read_json(path,{"safe":True}),{"safe":True})

    def test_non_finite_payload_is_rejected_without_replacing_previous_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"settings.json"
            write_json_atomic(path,{"safe":True})
            with self.assertRaises(ValueError):
                write_json_atomic(path,{"unsafe":float("nan")})
            self.assertEqual(read_json(path,{}),{"safe":True})
            self.assertEqual([item.name for item in Path(folder).iterdir()],["settings.json"])

    def test_atomic_write_leaves_no_temporary_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            write_json_atomic(path, {"ok": True})
            self.assertEqual([p.name for p in Path(folder).iterdir()], ["settings.json"])


if __name__ == "__main__":
    unittest.main()
