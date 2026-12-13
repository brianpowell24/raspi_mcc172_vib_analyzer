"""Per-channel calibration gains, read from calibration.json.

The hat reports true sensor volts. A gain multiplies those volts so readings
match a reference instrument. 1.0 means no correction.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from .protocol import SourceError

KEYS = ("ch0_gain", "ch1_gain")


def load_gains(path) -> tuple[float, float]:
    """Gains for channels 0 and 1. A missing file means (1.0, 1.0); a file that
    cannot be trusted is an error, so the unit never runs half-calibrated."""
    path = Path(path)
    if not path.exists():
        return (1.0, 1.0)
    try:
        data = json.loads(path.read_text())
        gains = tuple(data[k] for k in KEYS)
    except (ValueError, KeyError, TypeError) as exc:
        raise SourceError(f"calibration file {path} is not usable: {exc!r}") from exc
    for key, gain in zip(KEYS, gains):
        if isinstance(gain, bool) or not isinstance(gain, (int, float)) \
                or not math.isfinite(gain) or gain <= 0:
            raise SourceError(f"calibration file {path}: {key} must be a positive number, got {gain!r}")
    return (float(gains[0]), float(gains[1]))
