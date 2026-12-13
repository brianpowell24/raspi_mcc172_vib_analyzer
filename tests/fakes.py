import numpy as np

from hat_vibs import convert as c
from hat_vibs.protocol import SourceError


class FakeSource:
    """Sine on channel 0, half amplitude on channel 1, at the hat rate."""

    def __init__(self, freq=100.0, amp=0.1, fail=False):
        self.freq = freq
        self.amp = amp
        self.fail = fail
        self.dc_offsets = (0.0, 0.0)
        self.measure_calls = 0

    def read(self, n):
        if self.fail:
            raise SourceError("hardware overrun")
        t = np.arange(n) / c.HAT_RATE
        s = np.sin(2 * np.pi * self.freq * t)
        return np.column_stack([self.amp * s, 0.5 * self.amp * s])

    def measure_dc(self):
        self.measure_calls += 1
        self.dc_offsets = (0.0, 0.0)
        return self.dc_offsets
