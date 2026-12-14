# Tarkov Ballistic Tracker

Single-page PySide6 desktop ballistic workspace.

## Windows setup
1. Install Python 3.10+.
2. Run `py -m pip install -r requirements.txt`.
3. Launch with `py main.py` or double-click `run_tracker.bat`.

## Features
- Ammunition selector and add-round dialog.
- Weapon selector backed by Tarkov.dev item data.
- Recursive attachment-slot selectors: each selected part reveals its own supported slots (barrel, muzzle, handguard, rail, stock, grip, optic mount, and other slots exposed by the game data).
- Every slot is filtered by the selected parent part's explicit allowed-item and allowed-category filters. Changing a parent clears its descendants, and unknown compatibility is not treated as a match.
- Separate PVP/PVE item data modes, English display names, local caching, and manual data refresh.
- Live weapon-build stats for ergonomics, vertical recoil, horizontal recoil, weight, and combined accuracy modifier; values update as compatible attachments are selected.
- Gun, barrel length, muzzle-device and scope identification fields.
- Calculated height over bore from weapon rail-to-bore measurement + ring height + half the scope tube diameter. Tarkov.dev does not provide reliable physical rail geometry, so the weapon-specific rail-to-bore measurement remains user-entered rather than guessed.
- Manual velocity-modifier inputs; attachment fitment does not imply a muzzle-velocity effect.
- Ballistic coefficient, height over bore, zero, range interval, maximum distance and crosswind controls.
- Approximate trajectory calculation, graph, range-by-range dope table and MIL/MOA holds.
- Add and maintain ammunition reference entries locally.

## Game data
The app reads the public Tarkov.dev JSON item feeds (`/regular/items` or `/pve/items`) and the matching English translation feed. It caches the joined item records under the user's application data folder so the attachment browser can work without downloading the full dataset every launch. Use **Refresh compatible parts** after a game-data update.

Tarkov.dev is a community-maintained data source. Slot compatibility is only as complete as the current source records. Parts with missing or inconclusive slot filters are deliberately omitted rather than shown as compatible.

## Weapon build statistics
The live build panel aggregates the selected weapon and installed attachments using the Tarkov.dev item fields. Ergonomics and weight are shown as additive values; vertical and horizontal recoil apply the combined attachment recoil modifier to the weapon baseline. Accuracy is shown as the combined accuracy modifier rather than a fabricated MOA value. Missing source stats remain marked unavailable. The panel does not include player skills, armour penalties, durability effects, or other raid-condition modifiers. Treat calculated build values as a reference and verify them in-game.

## Accuracy\nThe calculator is an approximate point-mass model using a simplified G1-like drag curve. It is not an exact Escape from Tarkov simulation. Starter ammunition figures are unverified reference inputs. Barrel length is captured as configuration information but is not converted into a guessed velocity change. HOB uses the entered weapon rail-to-bore height, ring height and optic tube diameter; it is not inferred from barrel length or muzzle-device selection. Muzzle-device and other weapon velocity modifiers remain manual inputs; the app does not invent velocity effects for attachments that only change recoil, ergonomics, accuracy, or weight. Verify all values in the current game build. CSV export and setup save/load controls are intentionally omitted.

## Tests
Run `py -m unittest discover -s tests -v`. Weapon build aggregation has dedicated tests in `tests/test_build_stats.py`.
