"""Per-channel calibration gains read from calibration.json."""
import json

import pytest

from hat_vibs.calibration import load_gains
from hat_vibs.protocol import SourceError


def write(tmp_path, content):
    p = tmp_path / "calibration.json"
    p.write_text(content if isinstance(content, str) else json.dumps(content))
    return p


def test_missing_file_means_no_correction(tmp_path):
    assert load_gains(tmp_path / "calibration.json") == (1.0, 1.0)


def test_reads_both_gains(tmp_path):
    assert load_gains(write(tmp_path, {"ch0_gain": 0.74, "ch1_gain": 0.9})) == (0.74, 0.9)


@pytest.mark.parametrize("content", [
    "not json",
    {"ch0_gain": 0.74},
    {"ch0_gain": "x", "ch1_gain": 1.0},
    {"ch0_gain": 0, "ch1_gain": 1.0},
    {"ch0_gain": -1.0, "ch1_gain": 1.0},
    {"ch0_gain": float("nan"), "ch1_gain": 1.0},
    {"ch0_gain": True, "ch1_gain": 1.0},
    [0.74, 0.74],
])
def test_bad_file_is_an_error_not_a_silent_default(tmp_path, content):
    with pytest.raises(SourceError, match="calibration"):
        load_gains(write(tmp_path, content))
