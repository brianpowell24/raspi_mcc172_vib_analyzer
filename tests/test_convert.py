import numpy as np, pytest
from hat_vibs import convert as c

def sine(freq, amp_volts, stream_samples):
    n = c.hat_samples_needed(stream_samples)
    t = (np.arange(n) - c.PAD) / c.HAT_RATE
    x = amp_volts * np.sin(2 * np.pi * freq * t)
    return np.column_stack([x, 0.5 * x])

def test_constants():
    assert c.STREAM_RATE == c.HAT_RATE * c.UP == 256000
    assert c.VOLTS_PER_COUNT == pytest.approx(1.2475e-6, rel=1e-4)

@pytest.mark.parametrize("n", [1, 4, 5, 7, 8192, 262144])
def test_exact_sample_count(n):
    out = c.to_stream_counts(np.zeros((c.hat_samples_needed(n), 2)), n)
    assert out.shape == (n, 2) and out.dtype == np.int32

@pytest.mark.parametrize("freq", [10, 100, 1000, 5000, 20000])
def test_amplitude_within_one_percent(freq):
    # 1 g peak on a 100 mV/g sensor = 0.1 V peak
    n = 256000
    out = c.to_stream_counts(sine(freq, 0.1, n), n)
    g = out[:, 0] * c.VOLTS_PER_COUNT / 0.1
    assert np.sqrt(2) * g.std() == pytest.approx(1.0, rel=0.01)
    assert np.sqrt(2) * (out[:, 1] * c.VOLTS_PER_COUNT / 0.1).std() == pytest.approx(0.5, rel=0.01)

@pytest.mark.parametrize("freq", [100, 1000, 5000])
def test_frequency_is_exact(freq):
    n = 256000  # 1 s, so FFT bins are 1 Hz
    out = c.to_stream_counts(sine(freq, 0.1, n), n)
    spec = np.abs(np.fft.rfft(out[:, 0] * np.hanning(n)))
    assert np.argmax(spec) == freq

def test_dc_removed():
    n = 25600
    v = sine(100, 0.1, n) + 0.016
    assert abs(c.to_stream_counts(v, n)[:, 0].mean()) < 50

def test_no_edge_transient():
    n = 25600
    out = c.to_stream_counts(sine(100, 0.1, n), n)
    peak = 0.1 / c.VOLTS_PER_COUNT
    assert np.abs(out[:500, 0]).max() <= peak * 1.01

def test_wrong_input_length_raises():
    with pytest.raises(ValueError):
        c.to_stream_counts(np.zeros((10, 2)), 8192)

@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf])
def test_non_finite_samples_are_rejected(bad):
    x = np.zeros((c.hat_samples_needed(100), 2))
    x[5, 1] = bad
    with pytest.raises(ValueError, match="non-finite"):
        c.to_stream_counts(x, 100)
