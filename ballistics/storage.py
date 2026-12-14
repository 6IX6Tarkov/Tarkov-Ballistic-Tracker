"""Small atomic JSON persistence helpers for user-local application data."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path


def _reject_nonstandard_constant(value):
    raise ValueError(f"Non-standard JSON numeric constant: {value}")


def read_json(path, default=None):
    """Read strict JSON or return a safe default when the file is missing/corrupt."""
    if default is None:
        default = {}
    try:
        with Path(path).open("r", encoding="utf-8") as handle:
            return json.load(handle, parse_constant=_reject_nonstandard_constant)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError):
        return default


def write_json_atomic(path, payload):
    """Write JSON beside its destination, then atomically replace the old file."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=str(destination.parent),
            prefix=destination.name + ".", suffix=".tmp", delete=False
        ) as handle:
            temporary = Path(handle.name)
            json.dump(payload, handle, indent=2, allow_nan=False)
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(destination)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
