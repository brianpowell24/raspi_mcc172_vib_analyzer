"""Convert MCC 172 volts (51.2 kHz) to integer counts (256 kHz)."""
import math

import numpy as np
from scipy.signal import resample_poly

from .constants import HAT_RATE, IIO_SCALE, PAD, STREAM_RATE, UP, VOLTS_PER_COUNT  # noqa: F401


def hat_samples_needed(stream_samples: int) -> int:
    return math.ceil(stream_samples / UP) + 2 * PAD


def to_stream_counts(volts: np.ndarray, stream_samples: int) -> np.ndarray:
    expected = hat_samples_needed(stream_samples)
    if volts.ndim != 2 or volts.shape[0] != expected:
        raise ValueError(
            f"expected {expected} hat samples for {stream_samples} stream samples, "
            f"got shape {volts.shape}"
        )
    if not np.isfinite(volts).all():
        raise ValueError("non-finite samples from the hat")
    x = volts - volts.mean(axis=0)
    up = resample_poly(x, UP, 1, axis=0)
    up = up[PAD * UP : PAD * UP + stream_samples]
    return np.rint(up / VOLTS_PER_COUNT).astype(np.int32)
