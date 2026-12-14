import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from ballistics.compatibility import load_parts


class GameDataCacheTests(unittest.TestCase):
    def write_cache(self, path, fetched_at, items=None):
        path.write_text(json.dumps({
            "game_mode": "regular",
            "fetched_at": fetched_at,
            "items": items or [{"id": "cached-rifle", "name": "Cached Rifle", "types": ["gun"]}],
        }), encoding="utf-8")

    def test_fresh_cache_is_used_without_network(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "items.json"
            stamp = datetime.now(timezone.utc).isoformat()
            self.write_cache(path, stamp)
            with patch("ballistics.compatibility._request_json", side_effect=AssertionError("network should not run")):
                items = load_parts(path)
            self.assertEqual(items[0]["id"], "cached-rifle")
            self.assertFalse(items[0]["_cache_stale"])
            self.assertEqual(items[0]["_cache_fetched_at"], stamp)

    def test_cache_from_other_game_mode_is_never_reused(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"items.json"
            stamp=datetime.now(timezone.utc).isoformat()
            self.write_cache(path,stamp)
            with patch("ballistics.compatibility._request_json",side_effect=OSError("offline")):
                with self.assertRaisesRegex(RuntimeError,"Game data download failed"):
                    load_parts(path,game_mode="PVE")

    def test_stale_cache_refreshes_from_api(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "items.json"
            old_stamp = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
            self.write_cache(path, old_stamp)
            api_items = [{"id": "new-rifle", "name": "New Rifle", "types": ["gun"]}]
            def request(url):
                return api_items if url.endswith("/items") else {}
            with patch("ballistics.compatibility._request_json", side_effect=request):
                items = load_parts(path)
            self.assertEqual(items[0]["id"], "new-rifle")
            self.assertFalse(items[0]["_cache_stale"])
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["items"][0]["id"], "new-rifle")

    def test_stale_cache_fallback_is_explicitly_flagged(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "items.json"
            old_stamp = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
            self.write_cache(path, old_stamp)
            with patch("ballistics.compatibility._request_json", side_effect=OSError("offline")):
                items = load_parts(path)
            self.assertEqual(items[0]["id"], "cached-rifle")
            self.assertTrue(items[0]["_cache_stale"])
            self.assertEqual(items[0]["_cache_fetched_at"], old_stamp)

    def test_fresh_api_data_is_used_when_cache_write_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"items.json"
            api_items=[{"id":"fresh-rifle","name":"Fresh Rifle","types":["gun"]}]
            def request(url):
                return api_items if url.endswith("/items") else {}
            with patch("ballistics.compatibility._request_json",side_effect=request), \\
                 patch("ballistics.compatibility._write_cache",side_effect=OSError("read-only")):
                items=load_parts(path,refresh=True)
            self.assertEqual(items[0]["id"],"fresh-rifle")
            self.assertFalse(items[0]["_cache_stale"])
            self.assertIn("read-only",items[0]["_cache_warning"])

    def test_malformed_cached_items_are_not_used_as_fresh_data(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "items.json"
            stamp = datetime.now(timezone.utc).isoformat()
            path.write_text(json.dumps({
                "game_mode":"regular","fetched_at":stamp,
                "items":[{"id":"valid"}, "not-an-item"],
            }),encoding="utf-8")
            with patch("ballistics.compatibility._request_json",side_effect=OSError("offline")):
                with self.assertRaisesRegex(RuntimeError,"Game data download failed"):
                    load_parts(path)

    def test_non_object_cache_root_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"items.json"
            path.write_text('[{"id":"wrong-root"}]',encoding="utf-8")
            with patch("ballistics.compatibility._request_json",side_effect=OSError("offline")):
                with self.assertRaisesRegex(RuntimeError,"Game data download failed"):
                    load_parts(path)

    def test_nonstandard_numeric_cache_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "items.json"
            stamp = datetime.now(timezone.utc).isoformat()
            path.write_text(
                '{"fetched_at":"'+stamp+'","items":[{"id":"x","bad":NaN}]}',
                encoding="utf-8",
            )
            with patch("ballistics.compatibility._request_json",side_effect=OSError("offline")):
                with self.assertRaisesRegex(RuntimeError,"Game data download failed"):
                    load_parts(path)

    def test_missing_cache_and_api_failure_raises_clear_error(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing.json"
            with patch("ballistics.compatibility._request_json", side_effect=OSError("offline")):
                with self.assertRaisesRegex(RuntimeError, "Game data download failed"):
                    load_parts(path)


if __name__ == "__main__":
    unittest.main()
