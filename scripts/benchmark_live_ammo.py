"""Fetch current Tarkov.dev ammunition and run the five-category benchmark."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tempfile

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ballistics.ammo import ammunition_items
from ballistics.ammo_benchmark import benchmark_ammunition
from ballistics.compatibility import load_parts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("PVP", "PVE"), default="PVP")
    parser.add_argument("--simulations", type=int, default=10_000)
    parser.add_argument("--seed", type=int, default=20261214)
    parser.add_argument("--output", type=Path, help="Optional JSON report path")
    args = parser.parse_args()

    cache_path = Path(tempfile.gettempdir()) / "TarkovBallisticTracker" / (
        f"benchmark_{args.mode.lower()}_items.json"
    )
    print(f"Fetching live {args.mode} item feed from Tarkov.dev...", flush=True)
    items = load_parts(cache_path, args.mode, refresh=True)
    ammunition = ammunition_items(items)
    report = benchmark_ammunition(ammunition, args.simulations, args.seed)

    print(f"Live ammunition records: {len(ammunition)}")
    print(f"Usable for armor simulation: {report['eligible_ammunition_count']}")
    print(f"Skipped for missing inputs: {report['skipped_ammunition_count']}")
    print(f"Trials executed: {report['total_trials']:,}")
    print()
    print(
        f"{'AMMUNITION':42} {'PEN C4':>9} {'BLOCK C6':>10} "
        f"{'UNCOVERED':>10} {'FRAG':>10} {'RICOCHET':>10}"
    )
    print("-" * 98)
    for ammo in report["ammunition"]:
        scenarios = ammo["scenarios"]
        pen = scenarios["penetration_class_4"]["all_layer_pass_count"]
        blocked = scenarios["blocked_class_6"]["blocked_count"]
        uncovered = scenarios["uncovered"]["uncovered_count"]
        frag = scenarios["fragmentation"]
        ric = scenarios["ricochet"]
        frag_text = "unknown" if frag is None else f"{frag['fragmented_shot_count']:,}"
        ric_text = "unknown" if ric is None else f"{ric['ricochet_shot_count']:,}"
        label = f"{ammo['name']} ({ammo['caliber']})"
        print(
            f"{label[:42]:42} {pen:>9,} {blocked:>10,} "
            f"{uncovered:>10,} {frag_text:>10} {ric_text:>10}"
        )

    if report["skipped"]:
        print("\nSkipped records:")
        for item in report["skipped"]:
            print(f"  - {item['name']}: {item['reason']}")

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(report, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        print(f"\nFull JSON report: {args.output}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Benchmark failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
