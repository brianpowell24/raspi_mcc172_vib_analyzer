"""MCC 172 hat as a Source: both channels, IEPE on, 51.2 kHz, samples in volts."""
from __future__ import annotations

import logging
import time

import numpy as np
from daqhats import HatIDs, OptionFlags, SourceType, hat_list, mcc172

from .convert import HAT_RATE
from .protocol import SourceError

CHANNELS = (0, 1)
CHANNEL_MASK = 0b11
SYNC_TIMEOUT = 10.0

log = logging.getLogger(__name__)


class Mcc172Source:
    def __init__(self, settle_seconds: float = 5.0,
                 gains: tuple[float, float] = (1.0, 1.0)):
        self._gains = np.array(gains, dtype=float)
        hats = hat_list(filter_by_id=HatIDs.MCC_172)
        if not hats:
            raise SourceError("MCC 172 not found")
        self._hat = mcc172(hats[0].address)
        log.info("MCC 172 found at address %d", hats[0].address)
        for ch in CHANNELS:
            self._hat.iepe_config_write(ch, 1)
            self._hat.a_in_sensitivity_write(ch, 1000.0)  # 1000 mV/unit: volts out
        self._hat.a_in_clock_config_write(SourceType.LOCAL, HAT_RATE)
        deadline = time.monotonic() + SYNC_TIMEOUT
        while not self._hat.a_in_clock_config_read().synchronized:
            if time.monotonic() > deadline:
                raise SourceError("MCC 172 clock did not synchronize")
            time.sleep(0.01)
        rate = self._hat.a_in_clock_config_read().sample_rate_per_channel
        if rate != HAT_RATE:
            raise SourceError(f"MCC 172 runs at {rate} Hz, expected {HAT_RATE}")
        self.dc_offsets: tuple[float, float] = (0.0, 0.0)
        time.sleep(settle_seconds)  # IEPE bias settles after power-on
        self.measure_dc()
        log.info("DC offsets %.6f V, %.6f V", *self.dc_offsets)

    def read(self, n: int) -> np.ndarray:
        """n samples per channel, shape (n, 2), calibrated volts. Raises SourceError."""
        self._hat.a_in_scan_start(CHANNEL_MASK, n, OptionFlags.DEFAULT)
        try:
            r = self._hat.a_in_scan_read_numpy(n, n / HAT_RATE + 5)
        finally:
            try:
                self._hat.a_in_scan_stop()
            finally:
                self._hat.a_in_scan_cleanup()
        if r.hardware_overrun:
            raise SourceError("MCC 172 hardware overrun")
        if r.buffer_overrun:
            raise SourceError("MCC 172 buffer overrun")
        if r.timeout:
            raise SourceError("MCC 172 read timed out")
        if r.data.size < n * len(CHANNELS):
            raise SourceError(f"MCC 172 returned {r.data.size // 2} of {n} samples")
        return r.data.reshape(-1, 2) * self._gains

    def measure_dc(self) -> tuple[float, float]:
        mean = self.read(HAT_RATE).mean(axis=0)
        self.dc_offsets = (float(mean[0]), float(mean[1]))
        return self.dc_offsets

    def close(self) -> None:
        for ch in CHANNELS:
            self._hat.iepe_config_write(ch, 0)
