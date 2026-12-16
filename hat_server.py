"""TCP capture server for the Powers Your Team app, backed by an MCC 172 hat."""
from __future__ import annotations

import json
import logging
from pathlib import Path
import socket
import sys
import threading
import time
from hat_vibs.protocol import Source, handle

log = logging.getLogger("hat_server")

PORT = 5001
MAX_REQUEST = 4096
REQUEST_TIMEOUT = 5.0  # a silent client must not block others for long
SEND_TIMEOUT = 10.0    # a client that stopped reading (walked out of Wi-Fi range) is dropped
BUSY_WAIT = 12.0       # how long a request waits for the hat before it is told "busy"
MAX_CLIENTS = 8

# The hat does one read at a time. Each client has its own thread, so a stalled
# client holds only this lock, and only until SEND_TIMEOUT.
_hat = threading.Lock()
_clients = threading.BoundedSemaphore(MAX_CLIENTS)


def _read_line(conn: socket.socket) -> str:
    buf = b""
    while b"\n" not in buf and len(buf) < MAX_REQUEST:
        chunk = conn.recv(MAX_REQUEST - len(buf))
        if not chunk:
            break
        buf += chunk
    return buf.split(b"\n", 1)[0].decode("utf-8", errors="replace")


def _send(conn: socket.socket, reply: dict) -> None:
    conn.sendall((json.dumps(reply) + "\n").encode())


def _serve_one(conn: socket.socket, addr, source: Source) -> None:
    start = time.monotonic()
    line = ""
    try:
        conn.settimeout(REQUEST_TIMEOUT)
        line = _read_line(conn)
        if not line.strip():
            log.info("%s sent no request", addr[0])
            return
        conn.settimeout(SEND_TIMEOUT)
        # PING is how the app shows "connected": it is answered at once even
        # while another client holds the hat. Everything else waits its turn.
        is_ping = line.strip() == "PING"
        if not _hat.acquire(timeout=0 if is_ping else BUSY_WAIT):
            if is_ping:
                _send(conn, {"type": "pong", "dual_channel": True, "busy": True,
                             "adc_health": {"error": "busy with another request"}})
            else:
                _send(conn, {"type": "error",
                             "message": "The unit is busy with another request. Try again."})
            log.info("%s %r answered busy", addr[0], line[:80])
            return
        try:
            for reply in handle(line, source):
                _send(conn, reply)
        finally:
            _hat.release()
        log.info("%s %r done in %.2fs", addr[0], line[:80], time.monotonic() - start)
    except Exception as exc:  # one bad connection must not stop the server
        log.warning("%s %r failed after %.2fs: %r", addr[0], line[:80],
                    time.monotonic() - start, exc)
    finally:
        conn.close()
        _clients.release()


def serve(source: Source, host: str = "0.0.0.0", port: int = PORT,
          ready: threading.Event | None = None,
          stop: threading.Event | None = None) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((host, port))
        srv.listen(5)
        srv.settimeout(0.5)
        log.info("listening on port %d", port)
        if ready is not None:
            ready.set()
        while stop is None or not stop.is_set():
            try:
                conn, addr = srv.accept()
            except socket.timeout:
                continue
            except OSError as exc:  # e.g. EMFILE, ECONNABORTED: keep serving
                log.warning("accept failed: %r", exc)
                time.sleep(0.1)
                continue
            if not _clients.acquire(blocking=False):  # too many open clients
                conn.close()
                continue
            threading.Thread(target=_serve_one, args=(conn, addr, source),
                             daemon=True).start()


def main() -> int:
    from hat_vibs.calibration import load_gains
    from hat_vibs.daq import Mcc172Source
    from hat_vibs.protocol import SourceError

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    try:
        gains = load_gains(Path(__file__).resolve().parent / "calibration.json")
        log.info("calibration gains ch0 %.4f, ch1 %.4f", *gains)
        source = Mcc172Source(gains=gains)
    except SourceError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    serve(source)
    return 0


if __name__ == "__main__":
    sys.exit(main())
