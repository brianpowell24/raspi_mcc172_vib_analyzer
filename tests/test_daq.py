"""Mcc172Source against a fake `daqhats` module (the real library exists only on the Pi)."""
import importlib
import sys
import types

import numpy as np
import pytest

from hat_vibs.protocol import SourceError


class FakeHat:
    """Stands in for daqhats.mcc172; behaviour set through class attributes."""

    rate = 51200.0
    synchronized = True
    flags = {}          # hardware_overrun / buffer_overrun / timeout -> True
    short_by = 0        # samples per channel missing from the read
    read_raises = None
    stop_raises = None
    calls = []

    def __init__(self, address):
        self.address = address

    def iepe_config_write(self, ch, mode):
        FakeHat.calls.append(("iepe", ch, mode))

    def a_in_sensitivity_write(self, ch, value):
        FakeHat.calls.append(("sensitivity", ch, value))

    def a_in_clock_config_write(self, source, rate):
        FakeHat.calls.append(("clock", source, rate))

    def a_in_clock_config_read(self):
        return types.SimpleNamespace(synchronized=FakeHat.synchronized,
                                     sample_rate_per_channel=FakeHat.rate)

    def a_in_scan_start(self, mask, n, options):
        FakeHat.calls.append(("start", mask, n))

    def a_in_scan_read_numpy(self, n, timeout):
        FakeHat.calls.append(("read", n, timeout))
        if FakeHat.read_raises:
            raise FakeHat.read_raises
        m = n - FakeHat.short_by
        data = np.column_stack([np.arange(m), -np.arange(m)]).astype(float).ravel()
        return types.SimpleNamespace(
            hardware_overrun=FakeHat.flags.get("hardware_overrun", False),
            buffer_overrun=FakeHat.flags.get("buffer_overrun", False),
            timeout=FakeHat.flags.get("timeout", False),
            data=data,
        )

    def a_in_scan_stop(self):
        FakeHat.calls.append(("stop",))
        if FakeHat.stop_raises:
            raise FakeHat.stop_raises

    def a_in_scan_cleanup(self):
        FakeHat.calls.append(("cleanup",))


@pytest.fixture
def daq(monkeypatch):
    fake = types.ModuleType("daqhats")
    fake.mcc172 = FakeHat
    fake.hats = [types.SimpleNamespace(address=0)]
    fake.hat_list = lambda filter_by_id=None: list(fake.hats)
    fake.HatIDs = types.SimpleNamespace(MCC_172=326)
    fake.OptionFlags = types.SimpleNamespace(DEFAULT=0)
    fake.SourceType = types.SimpleNamespace(LOCAL=0)
    for name, value in dict(rate=51200.0, synchronized=True, flags={}, short_by=0,
                            read_raises=None, stop_raises=None, calls=[]).items():
        monkeypatch.setattr(FakeHat, name, value)
    monkeypatch.setitem(sys.modules, "daqhats", fake)
    sys.modules.pop("hat_vibs.daq", None)
    module = importlib.import_module("hat_vibs.daq")
    module.fake = fake
    yield module
    sys.modules.pop("hat_vibs.daq", None)
    import hat_vibs
    if hasattr(hat_vibs, "daq"):
        delattr(hat_vibs, "daq")


def test_hat_not_found(daq, monkeypatch):
    monkeypatch.setattr(daq, "hat_list", lambda filter_by_id=None: [])
    with pytest.raises(SourceError) as e:
        daq.Mcc172Source(settle_seconds=0)
    assert str(e.value) == "MCC 172 not found"


def test_rate_mismatch(daq):
    FakeHat.rate = 51203.0
    with pytest.raises(SourceError, match="51203"):
        daq.Mcc172Source(settle_seconds=0)


def test_clock_never_synchronises(daq, monkeypatch):
    FakeHat.synchronized = False
    monkeypatch.setattr(daq, "SYNC_TIMEOUT", 0.05)
    with pytest.raises(SourceError, match="synchronize"):
        daq.Mcc172Source(settle_seconds=0)


def test_init_configures_both_channels_and_measures_dc(daq):
    src = daq.Mcc172Source(settle_seconds=0)
    for ch in (0, 1):
        assert ("iepe", ch, 1) in FakeHat.calls
        assert ("sensitivity", ch, 1000.0) in FakeHat.calls
    assert ("clock", 0, 51200) in FakeHat.calls
    assert ("start", 0b11, 51200) in FakeHat.calls
    assert src.dc_offsets == pytest.approx((25599.5, -25599.5))


@pytest.fixture
def src(daq):
    s = daq.Mcc172Source(settle_seconds=0)
    FakeHat.calls.clear()
    return s


def test_read_reshapes_to_n_by_2(src):
    out = src.read(1000)
    assert out.shape == (1000, 2)
    assert out[7].tolist() == [7.0, -7.0]
    assert FakeHat.calls == [("start", 0b11, 1000), ("read", 1000, 1000 / 51200 + 5),
                             ("stop",), ("cleanup",)]


@pytest.mark.parametrize("flag,text", [
    ("hardware_overrun", "hardware overrun"),
    ("buffer_overrun", "buffer overrun"),
    ("timeout", "timed out"),
])
def test_read_status_flags_raise(src, flag, text):
    FakeHat.flags = {flag: True}
    with pytest.raises(SourceError, match=text):
        src.read(100)
    assert FakeHat.calls[-2:] == [("stop",), ("cleanup",)]


def test_short_data_raises(src):
    FakeHat.short_by = 1
    with pytest.raises(SourceError, match="99 of 100"):
        src.read(100)


def test_stop_and_cleanup_run_when_read_raises(src):
    FakeHat.read_raises = RuntimeError("hat gone")
    with pytest.raises(RuntimeError):
        src.read(100)
    assert FakeHat.calls[-2:] == [("stop",), ("cleanup",)]


def test_cleanup_runs_when_stop_raises(src):
    FakeHat.stop_raises = RuntimeError("stop failed")
    with pytest.raises(RuntimeError, match="stop failed"):
        src.read(100)
    assert FakeHat.calls[-2:] == [("stop",), ("cleanup",)]


def test_close_turns_iepe_off(src):
    src.close()
    assert FakeHat.calls == [("iepe", 0, 0), ("iepe", 1, 0)]


def test_read_applies_calibration_gains(daq):
    src = daq.Mcc172Source(settle_seconds=0, gains=(0.5, 2.0))
    out = src.read(4)
    np.testing.assert_allclose(out[:, 0], 0.5 * np.arange(4))
    np.testing.assert_allclose(out[:, 1], 2.0 * -np.arange(4))


def test_default_gains_leave_volts_unchanged(daq):
    out = daq.Mcc172Source(settle_seconds=0).read(4)
    np.testing.assert_allclose(out[:, 0], np.arange(4))
