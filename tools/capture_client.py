"""Check a running hat_server: python tools/capture_client.py [--host H] [--port P] [--samples N] [--ping]"""
import argparse
import json
import socket
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hat_vibs.constants import STREAM_RATE, VOLTS_PER_COUNT  # noqa: E402

G_PER_VOLT = 10.0  # 100 mV/g sensor


def request(host, port, line, timeout):
    """Yield reply dicts for one request line."""
    # Resolve to IPv4 once: macOS otherwise waits ~5 s for an mDNS AAAA answer.
    addr = socket.gethostbyname(host)
    with socket.create_connection((addr, port), timeout=timeout) as s:
        s.sendall((line + "\n").encode())
        with s.makefile("rb") as f:
            for raw in f:
                if raw.strip():
                    yield json.loads(raw)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="powersyourteam.local")
    ap.add_argument("--port", type=int, default=5001)
    ap.add_argument("--samples", type=int, default=256000)
    ap.add_argument("--ping", action="store_true")
    a = ap.parse_args()

    if a.ping:
        got = False
        for r in request(a.host, a.port, "PING", 10):
            got = True
            print(json.dumps(r, indent=2))
            if r["type"] == "error":
                return 1
        if not got:
            print("no reply", file=sys.stderr)
            return 1
        return 0

    t0 = time.monotonic()
    ch = [[], []]
    timeout = a.samples / STREAM_RATE * 1.5 + 30
    for r in request(a.host, a.port, f"CAPTURE:samples={a.samples},rate={STREAM_RATE}", timeout):
        if r["type"] == "error":
            print("error:", r["message"], file=sys.stderr)
            return 1
        if r["type"] == "data":
            ch[0].extend(r["counts"])
            ch[1].extend(r["counts_ch2"])
    elapsed = time.monotonic() - t0
    n = min(len(ch[0]), len(ch[1]))
    print(f"samples: {n}  elapsed: {elapsed:.2f} s")
    if n < a.samples:
        print(f"short data: wanted {a.samples}", file=sys.stderr)
        return 1
    for i, c in enumerate(ch, 1):
        g = np.asarray(c, dtype=float) * VOLTS_PER_COUNT * G_PER_VOLT
        g -= g.mean()
        spec = np.abs(np.fft.rfft(g))
        spec[0] = 0
        peak_hz = np.argmax(spec) * STREAM_RATE / len(g)
        print(f"ch{i}: rms {np.sqrt(np.mean(g**2)):.4f} g  "
              f"peak {np.max(np.abs(g)):.4f} g  top peak {peak_hz:.1f} Hz")
    return 0


if __name__ == "__main__":
    sys.exit(main())
