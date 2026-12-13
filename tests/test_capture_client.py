import importlib.util
import sys
from pathlib import Path

CLIENT = Path(__file__).resolve().parent.parent / "tools" / "capture_client.py"


def test_client_imports_without_scipy(monkeypatch):
    for name in ("scipy", "scipy.signal"):
        monkeypatch.setitem(sys.modules, name, None)  # import raises ImportError
    for name in ("hat_vibs", "hat_vibs.convert", "hat_vibs.constants"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    spec = importlib.util.spec_from_file_location("capture_client_noscipy", CLIENT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.STREAM_RATE == 256000
