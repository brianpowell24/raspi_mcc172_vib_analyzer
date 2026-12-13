import json, numpy as np, pytest
from hat_vibs import convert as c
from hat_vibs.protocol import handle, MAX_STREAM_SAMPLES, CHUNK
from tests.fakes import FakeSource

def run(line, **kw):
    return list(handle(line, FakeSource(**kw)))

def test_capture_sequence_and_counts():
    out = run("CAPTURE:samples=20000,rate=256000")
    assert out[0]["type"] == "config"
    assert out[0]["scale"] == c.IIO_SCALE and out[0]["sample_rate"] == 256000
    assert out[0]["dual_channel"] is True and out[0]["zero_offset_ch2"] == 0
    data = [p for p in out if p["type"] == "data"]
    assert sum(len(p["counts"]) for p in data) == 20000
    assert sum(len(p["counts_ch2"]) for p in data) == 20000
    assert all(len(p["counts"]) <= CHUNK for p in data)
    assert out[-1]["type"] == "tach_events" and out[-1]["hw_sample_indices"] == []
    json.dumps(out)  # every reply must be JSON-serialisable

def test_capture_amplitude_survives_the_apps_own_scale():
    out = run("CAPTURE:samples=256000,rate=256000", freq=100.0, amp=0.1)
    counts = np.concatenate([p["counts"] for p in out if p["type"] == "data"])
    g_peak = np.sqrt(2) * (counts * (0.000488281 / 1000 / 0.3914) / 0.1).std()
    assert g_peak == pytest.approx(1.0, rel=0.01)

@pytest.mark.parametrize("line", [
    "", "CAPTURE:", "CAPTURE:samples=0,rate=256000", "CAPTURE:samples=-5,rate=256000",
    "CAPTURE:samples=abc,rate=256000", f"CAPTURE:samples={MAX_STREAM_SAMPLES + 1},rate=256000",
    "SET_RATE:fast", "HELLO", "x" * 10000,
    "CAPTURE:samples=1000,rate=4000", "CAPTURE:samples=1000,rate=128000",
    "CAPTURE:samples=1000,rate=abc",
])
def test_bad_requests_yield_one_error(line):
    out = run(line)
    assert len(out) == 1 and out[0]["type"] == "error" and out[0]["message"]

def test_max_capture_is_60_seconds():
    assert MAX_STREAM_SAMPLES == 15_360_000 == 60 * c.STREAM_RATE

def test_wrong_rate_names_the_supported_rate():
    (p,) = run("CAPTURE:samples=1000,rate=4000")
    assert p == {"type": "error",
                 "message": "Unsupported rate 4000; this unit streams at 256000 only"}

def test_capture_without_rate_means_256000():
    out = run("CAPTURE:samples=1000")
    assert out[0]["type"] == "config" and out[0]["sample_rate"] == 256000
    assert sum(len(p["counts"]) for p in out if p["type"] == "data") == 1000

class WrongShapeSource(FakeSource):
    def read(self, n):
        return np.zeros((n + 1, 2))

class NaNSource(FakeSource):
    def read(self, n):
        x = super().read(n)
        x[10, 0] = np.nan
        return x

@pytest.mark.parametrize("source", [WrongShapeSource, NaNSource])
def test_bad_source_data_gives_config_then_one_error(source):
    out = list(handle("CAPTURE:samples=8192,rate=256000", source()))
    assert [p["type"] for p in out] == ["config", "error"]

def test_overrun_becomes_error_not_short_data():
    out = run("CAPTURE:samples=8192,rate=256000", fail=True)
    assert out[0]["type"] == "config" and len(out) == 2
    assert out[-1]["type"] == "error" and "overrun" in out[-1]["message"]
    assert not any(p["type"] == "data" for p in out)

def test_ping():
    (p,) = run("PING")
    assert p["type"] == "pong" and p["adc_health"]["samples_in_check"] == 2048
    assert isinstance(p["adc_health"]["drift_acceptable"], bool)
    assert "adc_health_ch2" in p

def test_ping_with_dead_hat():
    (p,) = run("PING", fail=True)
    assert p["type"] == "pong" and "error" in p["adc_health"]

@pytest.mark.parametrize("line,typ", [
    ("GET_RATE", "rate_info"), ("SET_RATE:4000", "rate"),
    ("ZERO", "zero_complete"), ("GET_RPM", "rpm"),
])
def test_simple_commands(line, typ):
    (p,) = run(line)
    assert p["type"] == typ
    json.dumps(p)

def test_zero_remeasures_dc():
    src = FakeSource()
    (p,) = handle("ZERO", src)
    assert p["type"] == "zero_complete" and src.measure_calls == 1

def test_get_rpm_is_zero():
    assert run("GET_RPM")[0]["rpm"] == 0.0
