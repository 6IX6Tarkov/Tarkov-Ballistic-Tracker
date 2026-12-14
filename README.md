# Tarkov Ballistic Tracker

Single-page PySide6 desktop ballistic workspace.

## Windows setup
1. Install Python 3.10+.
2. Run `py -m pip install -r requirements.txt`.
3. Launch with `py main.py` or double-click `run_tracker.bat`.

## Features
- Live ammunition list extracted from current Tarkov.dev PVP/PVE item data, including initial speed, ballistic coefficient, damage, penetration, armor damage, penetration deviation/chance, ricochet and fragmentation chance, projectile count, bullet mass/diameter, and ammo accuracy/recoil modifiers where supplied.
- Ammunition choices are filtered by the selected weapon's explicit allowed-ammo IDs when the game data provides them.
- Current API ammunition values take precedence over same-named local entries; user-added rounds remain available as fallbacks.
- Weapon selector backed by Tarkov.dev item data.
- Recursive attachment-slot selectors: each selected part reveals its own supported slots (barrel, muzzle, handguard, rail, stock, grip, optic mount, and other slots exposed by the game data).
- Every slot is filtered by the selected parent part's explicit allowed-item and allowed-category filters. Changing a parent clears its descendants, and unknown compatibility is not treated as a match.
- Separate PVP/PVE item data modes, English display names, local caching, and manual data refresh.
- Live weapon-build stats for ergonomics, vertical recoil, horizontal recoil, weight, and combined accuracy modifier; values update as compatible attachments are selected.
- Gun, barrel length, muzzle-device and scope identification fields.
- Calculated height over bore from weapon rail-to-bore measurement + ring height + half the scope tube diameter. Tarkov.dev does not provide reliable physical rail geometry, so the weapon-specific rail-to-bore measurement remains user-entered rather than guessed.
- Optional manual velocity modifiers for effects not present in live item data; live weapon and attachment velocity modifiers are applied automatically when supplied.
- Ballistic coefficient, height over bore, zero, range interval, maximum distance and wind-direction controls (headwind, tailwind and crosswind). Wind angle is the direction the wind comes from: 0° headwind, 90° crosswind, 180° tailwind, 270° opposite-side crosswind. Drag responds to the full projectile-to-air relative velocity.
- RK4 numerical point-mass trajectory integration with a continuous, interpolated BC-scaled empirical drag starter profile, gravity, full horizontal wind, and still-air zeroing.
- Base weapon and installed-part velocity modifiers are read from Tarkov.dev item `velocity` values and included in calculated muzzle velocity. Attachment choices also honor explicit Tarkov.dev `conflictingItems` and `conflictingSlotIds` records across selected slots; when a newly selected part conflicts with an installed part, the older conflicting selection and its dependent nested attachments are removed. Additional manual modifier fields remain available for effects not supplied by the item feed; keep them at zero when the live attachment values already represent the effect.
- Per-ammunition terminal falloff calibration: enter measured damage and penetration at known ranges; the app converts those ranges to modeled impact velocities and fits separate damage/penetration falloff exponents. Fits are stored per ammunition item and replace the unverified starter exponents for that round. They are invalidated when muzzle velocity, drag calibration, ballistic coefficient or ammunition base stats change.
- Per-ammunition drag calibration: measured velocity at three or more distinct ranges (spanning at least 100 m and 2 m/s of velocity change) fits both an overall drag scale and a speed-dependent drag-shape exponent; two ranges fit scale only, and one range is a single-point fallback. The app reports per-point residuals, RMSE and maximum absolute error so poor fits remain visible. Calibration evaluates modeled velocity at the exact requested distance using within-step interpolation. Fits are saved locally and invalidated when the ammunition ballistic coefficient changes.
- Range-by-range velocity retention, empirical range-adjusted damage/penetration, and impact kinetic energy when projectile mass is supplied.
- Battlestate's published +15 guaranteed-penetration rule is shown separately from the community-derived chance estimate. It uses the approximate intact effective durability (armor class × 10), scaled by remaining durability, and reports the first armor layer; the rule is not presented as a complete multi-layer guarantee.
- Body-hitbox threshold checks in the DOPE table: the published threshold of 20 is applied to head, forearm, shoulder, calf and thigh hitboxes; unpublished thresholds remain unknown rather than guessed.
- Live armor/helmet selector reads Tarkov.dev armor class, maximum durability, material, protected zones, armor-slot metadata, blunt throughput and helmet ricochet parameters.
- Layered armor reference calculator with up to three ordered layers, armor class/material/durability inputs, manual impact-zone coverage, live blunt throughput when supplied, and expected per-layer durability loss.
- Range table evaluates estimated all-layer penetration probability at every distance using the selected armor configuration.
- Add and maintain ammunition reference entries locally.

## Game data
The app reads the public Tarkov.dev JSON item feeds (`/regular/items` or `/pve/items`) and the matching English translation feed. It caches the joined item records under the user's application data folder so the attachment browser and ammunition selector can work without downloading the full dataset every launch. Use **Refresh compatible parts** after a game-data update.

Tarkov.dev is a community-maintained data source. Slot compatibility is only as complete as the current source records. Parts with missing or inconclusive slot filters are deliberately omitted rather than shown as compatible. Ammunition is extracted from item properties; absent velocity or ballistic-coefficient fields remain unknown rather than being fabricated.

## Weapon build statistics
The live build panel aggregates the selected weapon and installed attachments using the Tarkov.dev item fields. Ergonomics and weight are shown as additive values; vertical and horizontal recoil apply the combined attachment recoil modifier to the weapon baseline. Accuracy is shown as the combined accuracy modifier rather than a fabricated MOA value. Missing source stats remain marked unavailable. The panel does not include player skills, armour penalties, durability effects, or other raid-condition modifiers. Treat calculated build values as a reference and verify them in-game.

## Armor interaction limitations
The armor panel can evaluate up to three sequential layers and blend armored/unarmored outcomes using a user-entered impact-zone coverage percentage. The selected armor profile supplies class, material, maximum durability, protected zones, blunt throughput and helmet ricochet metadata when available. Selecting a known unprotected body zone sets armor coverage to zero; protected zones use the user-entered coverage percentage. Current durability percentage remains a user input. Layer pass probabilities are combined as sequential conditional estimates. Each layer can apply a user-supplied measured penetration-loss percentage after that layer is penetrated; zero means uncalibrated/unknown, not zero loss in the game. Without measured values, the same nominal penetration is used for each layer. The calculator now shows lower/upper penetration-chance bounds from the round's published +/- penetration deviation; because the distribution inside that range is undocumented, it does not invent a mean probability. The repeated-hit model is an expected-value simulation, not a random raid outcome. It requires maximum durability points for each layer and recalculates each layer's protection as expected durability is consumed. It does not automatically infer BSG's hidden penetration-loss formula or resolve armor plate zones. Armor material durability-loss values and damage reduction are community approximations. Treat outputs as comparative estimates, not authoritative in-raid outcomes.

## Ballistic model limitations
The calculator is an approximate point-mass model using fourth-order Runge-Kutta integration and an empirical BC-scaled drag curve. It is not an exact Escape from Tarkov simulation. The Tarkov.dev ballistic coefficient is passed into the model, but the drag curve itself is not a verified reproduction of BSG's internal projectile simulation. The app reports retained velocity and calculates impact kinetic energy from verified projectile mass when available; kinetic energy is not a substitute for Tarkov's damage or penetration rules. With three or more measured ranges, drag calibration also fits a speed-dependent shape exponent; this is a flexible empirical correction, not a verified reproduction of BSG's drag law, and it still needs in-game validation across multiple ammunition types and velocity bands. Live ammo armor-damage percentage is applied automatically when supplied; fragmentation and ricochet chances are surfaced as source stats but are not yet simulated as hit outcomes. Body-hitbox checks implement only the published threshold of 20 for head, forearm, shoulder, calf and thigh from patch 0.14.6.0. Thresholds for other zones remain unknown; the model does not invent them. The known threshold check is not a full body-penetration simulation because BSG also degrades penetration and damage after each body hitbox. Starter and user-entered ammunition values are not treated as authoritative when live data is available. Barrel length is captured as configuration information but is not converted into a guessed velocity change. HOB uses the entered weapon rail-to-bore height, ring height and optic tube diameter; it is not inferred from barrel length or muzzle-device selection. Weapon and attachment velocity modifiers are loaded from the live Tarkov.dev item `velocity` field when present. Additional manual velocity inputs remain available for effects not supplied by the feed; do not duplicate a modifier already included from live item data. Attachments that only change recoil, ergonomics, accuracy, or weight do not receive an invented velocity bonus. Verify all values in the current game build.

CSV export and setup save/load controls are intentionally omitted.

## Local data safety
User ammunition, per-weapon HOB measurements, and per-ammunition drag and terminal-stat calibrations are normally stored under `%APPDATA%\TarkovBallisticTracker`; startup checks write access and falls back to the user home or temporary directory if needed. Writes use a temporary file followed by an atomic replace so an interrupted save is less likely to corrupt the previous settings. Missing or malformed local JSON files fall back to safe defaults rather than preventing the application from opening.

## Tests
Run `py -m unittest discover -s tests -v`. Ammunition normalization and non-finite input handling, weapon build aggregation, attachment compatibility, HOB geometry, trajectory, single-layer penetration, penetration-deviation bounds, multi-layer armor/coverage, expected-value and seeded Monte Carlo repeated-hit simulation, calibration metadata validity, known body-hitbox threshold checks, and atomic local JSON storage have dedicated tests.


### Calibrated sequential armor penetration

The layered armor model accepts an optional `penetration_loss_pct` for each armor layer. It applies that percentage only after a projectile penetrates the layer, before evaluating the next layer. The desktop UI exposes a separate measured-loss input for each of its three layer slots. Values default to 0 because BSG's exact per-layer penetration-loss formula is not public; 0 means uncalibrated, not that the game has no loss. Populate these fields only from controlled in-game measurements. The model remains a probabilistic community approximation. The desktop UI shows both expected-value armor wear and a seeded Monte Carlo sequence estimate with total-damage percentiles. The Monte Carlo routine samples penetration outcomes and armor wear; when penetration deviation is supplied it assumes a uniform distribution across the +/- range, which is not a published BSG distribution.


### Game data cache freshness and offline behavior

PVP and PVE item caches are considered fresh for 12 hours. Older or timestamp-less caches trigger a Tarkov.dev refresh. Network requests use bounded retries and timeouts; if refresh fails but a prior cache exists, the app keeps the cached items available and marks the game-data status as **STALE CACHE** with the last known fetch timestamp. Cache writes are atomic so an interrupted refresh does not replace a usable cache with a partial file. A stale cache is a fallback, not a claim that its item stats match the current patch.
