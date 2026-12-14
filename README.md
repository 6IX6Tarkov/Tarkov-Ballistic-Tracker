# Tarkov Ballistic Tracker

Single-page PySide6 desktop ballistic workspace.

## Windows setup
1. Install Python 3.10+.
2. Run `py -m pip install -r requirements.txt`.
3. Launch with `py main.py` or double-click `run_tracker.bat`.

## Features
- Ammunition selector and add-round dialog.
- Weapon velocity, ballistic coefficient, height over bore and zero.
- Range interval, maximum distance and crosswind controls.
- Approximate trajectory calculation, graph and dope table.
- MIL/MOA holds, CSV export, JSON setup save/load.

## Accuracy
The calculator is an approximate point-mass model using a simplified G1-like drag curve. It is not an exact Escape from Tarkov simulation. Starter ammunition figures are unverified reference inputs; one missing muzzle velocity remains blank until supplied. Verify all game data in the current build.

## Tests
Run `py -m unittest discover -s tests -v`.
