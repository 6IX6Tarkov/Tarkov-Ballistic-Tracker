# Tarkov Ballistic Tracker

Single-page PySide6 desktop ballistic workspace.

## Windows setup
1. Install Python 3.10+.
2. Run `py -m pip install -r requirements.txt`.
3. Launch with `py main.py` or double-click `run_tracker.bat`.

## Features
- Ammunition selector and add-round dialog.
- Weapon name, barrel length, muzzle device and manually entered velocity modifiers.
- Calculated muzzle velocity from ammunition base velocity plus barrel, muzzle-device and other weapon modifiers.
- Ballistic coefficient, height over bore, zero, range interval, maximum distance and crosswind controls.
- Approximate trajectory calculation, graph, range-by-range dope table and MIL/MOA holds.
- Add and maintain ammunition reference entries locally.

## Accuracy
The calculator is an approximate point-mass model using a simplified G1-like drag curve. It is not an exact Escape from Tarkov simulation. Starter ammunition figures are unverified reference inputs. Barrel length is captured as configuration information but is not converted into a guessed velocity change: enter the barrel's current in-game muzzle-velocity modifier. Muzzle-device and other weapon velocity modifiers are manual inputs added to the ammunition base velocity. Accuracy, recoil and ergonomics are not trajectory modifiers in this model. Verify all values in the current game build. CSV export and setup save/load controls are intentionally omitted.

## Tests
Run `py -m unittest discover -s tests -v`.
