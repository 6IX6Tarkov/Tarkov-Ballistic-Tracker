# Engineering coverage and remaining validation

This document separates **implemented software coverage** from **verified Tarkov fidelity**. A subsystem can be implemented and tested while still using a documented approximation where Battlestate's internal formula or required game measurements are unavailable.

## Implemented subsystem inventory

| Subsystem | Engineering status | Verification / boundary |
|---|---|---|
| Live game-data ingestion | Implemented | PVP/PVE feeds, translations, bounded retries, timeout, 12-hour cache, stale-cache indication, malformed-cache rejection and background loading; fresh API results survive cache-write failures. |
| Ammunition normalization | Implemented | Missing, malformed, non-finite and out-of-range values remain unknown; local fallback records are normalized before use. |
| Weapon and attachment configuration | Implemented | Recursive slots, explicit allow/deny filters, item conflicts and conflicting-slot filtering. Unknown compatibility fails closed. |
| Weapon build statistics | Implemented | Live ergonomics, recoil, accuracy, weight and velocity modifiers are aggregated where the feed supplies them. Skills, durability and unprovided effects are excluded. |
| Muzzle velocity | Implemented with limits | Ammo base velocity plus live and manual percentage modifiers. Barrel length is not converted into an invented velocity bonus. |
| Height over bore | Implemented with manual geometry | Rail-to-bore measurement + ring height + half optic tube diameter; per-weapon persistence is validated. Physical rail geometry is not supplied reliably by the data feed. |
| Trajectory / DOPE | Implemented as an approximation | RK4 point-mass integration, gravity, wind direction, zeroing, range interpolation, retained velocity, energy, drop and holds. Drag is empirical until calibrated in-game. |
| Drag calibration | Implemented | Single-point scale, multi-point scale and multi-range scale/shape fit, residuals and stale-fit invalidation. Fit quality depends on trustworthy game measurements. |
| Damage / penetration falloff | Implemented as an approximation | Per-ammunition exponent fitting from measured terminal stats; fit metadata is checked against the current build and ammo inputs. |
| Single-layer armor | Implemented as a community approximation | Penetration chance, threshold, durability loss and damage reduction; material values are community-documented, not BSG source code. |
| Layered armor | Implemented as a configurable approximation | Up to three layers, explicit measured penetration loss, coverage, blunt damage, deviation bounds, expected-value wear, 1,000 sequential-wear Monte Carlo sequences, and 10,000 independent single-shot outcome trials with damage percentiles, pass/block/uncovered counts, per-layer block counts and durability-loss estimates. Independent trials preserve the starting armor condition; sequential wear is modeled separately. Hidden BSG layer rules and plate-zone hit resolution remain unknown. |
| Guaranteed penetration rule | Implemented as a published threshold check | Separate from the probability curve; not presented as a full penetration simulation. |
| Body hitboxes | Partially implemented | Published threshold checks only for zones with known values. Post-hit penetration/damage degradation and unpublished thresholds are not guessed. |
| Fragmentation | Partially implemented | Source probability and multi-projectile probability of at least one fragment are shown; 10,000-shot Monte Carlo independently samples per-projectile fragment events and reports rounds with at least one fragment and mean fragments per round. Fragment damage, fragment trajectories and hitbox/armor resolution are not modeled. |
| Ricochet | Partially implemented | Source ammunition chance and available helmet parameters are surfaced; 10,000-shot Monte Carlo samples per-projectile ricochet events and reports rounds with at least one event. Directional collision and event ordering are not modeled. |
| Local persistence | Implemented | Strict JSON reads, non-finite rejection, atomic writes and safe defaults for missing/corrupt files. |
| Desktop interface | Implemented | DOPE table, trajectory plot, configuration selectors, calibration panels, background data loading and headless success/offline integration smoke tests. |
| Windows packaging | Configured; awaiting runner | PyInstaller onedir build and ZIP artifact are configured. Current Actions failures occur before runner assignment, so the latest build is not verified. |

## What is still required before calling the tracker complete

1. **In-game reference data:** controlled velocity-at-range, drop, wind, damage, penetration and armor-wear measurements for multiple ammunition types and weapon builds.
2. **Fragmentation resolution:** verified fragment count/damage, damage distribution, armor interaction and event ordering.
3. **Ricochet resolution:** verified directional probability rules and material/helmet interaction.
4. **Body-hitbox chains:** verified penetration and damage loss after successive hitboxes, including thresholds not published in patch notes.
5. **Armor fidelity:** verified plate-zone coverage, class/durability transitions, multi-layer penetration loss and blunt-damage behavior.
6. **Build validation:** successful Windows Actions runner allocation, passing unit/UI tests, coverage review and a launch-tested packaged application.

## Definition of 100% engineering coverage

The target is that every user-facing subsystem has:
- an explicit input/data contract;
- validation for missing, malformed and non-finite data;
- a documented output and uncertainty boundary;
- unit tests for normal, boundary and failure cases;
- integration coverage where it interacts with the desktop application;
- a tested Windows package and documented recovery behavior.

This target does **not** mean 100% accuracy against Tarkov. That requires independent in-game validation and may remain impossible for mechanics whose rules are not publicly observable.
