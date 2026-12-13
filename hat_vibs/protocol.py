"""Capture server text protocol: one request line in, reply dicts out. No I/O here."""
from __future__ import annotations

import time
from typing import Iterator, Protocol

import numpy as np

from . import convert as c

MAX_STREAM_SAMPLES = 15_360_000  # 60 s; 120 s peaked at 1721 MB RSS on a 3796 MB Pi
CHUNK = 8192
PING_SAMPLES = 2048


class SourceError(Exception):
    """Overrun or hardware fault while reading the hat."""


class Source(Protocol):
    dc_offsets: tuple[float, float]

    def read(self, n: int) -> np.ndarray:
        """n hat samples, shape (n, 2), volts. Raises SourceError."""
        ...

    def measure_dc(self) -> tuple[float, float]:
        """Re-measure DC offsets, store them in dc_offsets and return them."""
        ...


def _error(message: str) -> dict:
    return {"type": "error", "message": message}


def _parse_capture(args: str) -> int:
    fields = {}
    for part in args.split(","):
        key, sep, value = part.partition("=")
        if sep:
            fields[key.strip()] = value.strip()
    if "samples" not in fields:
        raise ValueError("CAPTURE needs samples=N")
    try:
        n = int(fields["samples"])
    except ValueError:
        raise ValueError(f"invalid samples: {fields['samples']!r}") from None
    if n < 1 or n > MAX_STREAM_SAMPLES:
        raise ValueError(f"samples must be 1..{MAX_STREAM_SAMPLES}")
    if "rate" in fields:
        try:
            rate = int(fields["rate"])
        except ValueError:
            raise ValueError(f"invalid rate: {fields['rate']!r}") from None
        if rate != c.STREAM_RATE:
            raise ValueError(
                f"Unsupported rate {rate}; this unit streams at {c.STREAM_RATE} only"
            )
    return n


def _capture(n: int, source: Source) -> Iterator[dict]:
    yield {
        "type": "config",
        "sample_rate": c.STREAM_RATE,
        "scale": c.IIO_SCALE,
        "buffer_size": CHUNK,
        "zero_offset": 0,
        "noise_floor": 0,
        "dual_channel": True,
        "scale_ch2": c.IIO_SCALE,
        "zero_offset_ch2": 0,
        "noise_floor_ch2": 0,
    }
    try:
        counts = c.to_stream_counts(source.read(c.hat_samples_needed(n)), n)
    except SourceError as exc:
        yield _error(str(exc))
        return
    for i in range(0, n, CHUNK):
        part = counts[i : i + CHUNK]
        yield {
            "type": "data",
            "timestamp": time.time(),
            "counts": part[:, 0].tolist(),
            "counts_ch2": part[:, 1].tolist(),
        }
    yield {
        "type": "tach_events",
        "hw_sample_indices": [],
        "hw_sample_rate": c.STREAM_RATE,
        "edge_count": 0,
        "capture_samples": n,
    }


def _health(counts: np.ndarray, offset_counts: float) -> dict:
    mean = float(counts.mean())
    drift = mean - offset_counts
    return {
        "current_mean_counts": mean,
        "current_std_counts": float(counts.std()),
        "current_min": int(counts.min()),
        "current_max": int(counts.max()),
        "calibrated_zero_offset": float(offset_counts),
        "drift_from_zero": drift,
        "drift_acceptable": bool(abs(drift) < 100),
    }


def _ping(source: Source) -> dict:
    try:
        volts = source.read(PING_SAMPLES)
    except SourceError as exc:
        return {"type": "pong", "adc_health": {"error": str(exc)}}
    counts = np.rint(volts / c.VOLTS_PER_COUNT)
    off = [v / c.VOLTS_PER_COUNT for v in source.dc_offsets]
    ch1 = _health(counts[:, 0], off[0])
    ch1["sample_rate"] = c.STREAM_RATE
    ch1["samples_in_check"] = PING_SAMPLES
    return {
        "type": "pong",
        "dual_channel": True,
        "adc_health": ch1,
        "adc_health_ch2": _health(counts[:, 1], off[1]),
    }


def handle(line: str, source: Source) -> Iterator[dict]:
    """Yield reply dicts for one request line, in send order. Never raises."""
    try:
        yield from _handle(line.strip(), source)
    except SourceError as exc:
        yield _error(str(exc))
    except Exception as exc:  # protocol must never take the server down
        yield _error(f"internal error: {exc}")


def _handle(line: str, source: Source) -> Iterator[dict]:
    if line.startswith("CAPTURE:"):
        try:
            n = _parse_capture(line[len("CAPTURE:") :])
        except ValueError as exc:
            yield _error(str(exc))
            return
        yield from _capture(n, source)
    elif line == "PING":
        yield _ping(source)
    elif line == "GET_RATE":
        yield {
            "type": "rate_info",
            "current_sample_rate": c.STREAM_RATE,
            "available_rates": [c.STREAM_RATE],
            "dual_channel": True,
            "method": "upsample_x5",
        }
    elif line.startswith("SET_RATE:"):
        try:
            int(line[len("SET_RATE:") :])
        except ValueError:
            yield _error("Invalid rate")
            return
        yield {"type": "rate", "rate": c.STREAM_RATE, "message": "Fixed rate on MCC 172"}
    elif line == "ZERO":
        source.measure_dc()
        yield {
            "type": "zero_complete",
            "dac": 0,
            "offset": 0.0,
            "success": True,
            "zero_offset": 0,
            "dual_channel": True,
            "zero_offset_ch2": 0,
        }
    elif line == "GET_RPM":
        yield {
            "type": "rpm",
            "rpm": 0.0,
            "pulses": 0,
            "intervals": 0,
            "message": "No tachometer on MCC 172",
        }
    else:
        yield _error("Invalid request format")
