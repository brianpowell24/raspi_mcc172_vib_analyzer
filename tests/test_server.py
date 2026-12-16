import json, socket, threading, time, pytest
from hat_server import serve
from tests.fakes import FakeSource

@pytest.fixture
def server():
    ready, stop = threading.Event(), threading.Event()
    port = 55001
    t = threading.Thread(target=serve, args=(FakeSource(), "127.0.0.1", port, ready, stop), daemon=True)
    t.start(); assert ready.wait(5)
    yield port
    stop.set(); t.join(5)

def ask(port, line, read_all=True):
    s = socket.create_connection(("127.0.0.1", port), timeout=10)
    s.sendall(line.encode())
    buf = b""
    while read_all:
        chunk = s.recv(65536)
        if not chunk: break
        buf += chunk
    s.close()
    return [json.loads(l) for l in buf.decode().splitlines() if l]

def test_ping_over_tcp(server):
    assert ask(server, "PING\n")[0]["type"] == "pong"

def test_capture_over_tcp(server):
    out = ask(server, "CAPTURE:samples=50000,rate=256000\n")
    assert sum(len(p["counts"]) for p in out if p["type"] == "data") == 50000

def test_survives_client_that_hangs_up_mid_capture(server):
    ask(server, "CAPTURE:samples=2000000,rate=256000\n", read_all=False)
    assert ask(server, "PING\n")[0]["type"] == "pong"

def test_survives_client_that_sends_nothing(server):
    socket.create_connection(("127.0.0.1", server), timeout=5).close()
    assert ask(server, "PING\n")[0]["type"] == "pong"

def test_requests_are_served_in_order(server):
    for _ in range(5):
        assert ask(server, "GET_RPM\n")[0]["type"] == "rpm"

def test_survives_accept_oserror(monkeypatch):
    real_accept = socket.socket.accept
    calls = []

    def flaky_accept(self):
        if not calls:
            calls.append(1)
            raise OSError(24, "Too many open files")
        return real_accept(self)

    monkeypatch.setattr(socket.socket, "accept", flaky_accept)
    ready, stop = threading.Event(), threading.Event()
    port = 55002
    t = threading.Thread(target=serve, args=(FakeSource(), "127.0.0.1", port, ready, stop), daemon=True)
    t.start(); assert ready.wait(5)
    try:
        assert ask(port, "PING\n")[0]["type"] == "pong"
        assert calls == [1]
    finally:
        stop.set(); t.join(5)
    assert not t.is_alive()


def test_ping_answers_while_a_stalled_client_holds_a_capture(server):
    # A phone that walked out of Wi-Fi range mid-capture: socket open, nothing read.
    stalled = socket.create_connection(("127.0.0.1", server), timeout=5)
    stalled.sendall(b"CAPTURE:samples=15000000,rate=256000\n")
    time.sleep(0.5)
    try:
        start = time.monotonic()
        out = ask(server, "PING\n")
        assert out[0]["type"] == "pong"
        assert time.monotonic() - start < 2.0
    finally:
        stalled.close()


def test_capture_is_refused_quickly_while_the_hat_is_busy(server, monkeypatch):
    import hat_server
    monkeypatch.setattr(hat_server, "BUSY_WAIT", 0.5)
    stalled = socket.create_connection(("127.0.0.1", server), timeout=5)
    stalled.sendall(b"CAPTURE:samples=15000000,rate=256000\n")
    time.sleep(0.5)
    try:
        out = ask(server, "CAPTURE:samples=1000,rate=256000\n")
        assert out[0]["type"] == "error" and "busy" in out[0]["message"].lower()
    finally:
        stalled.close()


def test_capture_works_again_after_the_stalled_client_goes_away(server):
    stalled = socket.create_connection(("127.0.0.1", server), timeout=5)
    stalled.sendall(b"CAPTURE:samples=15000000,rate=256000\n")
    time.sleep(0.5)
    stalled.close()
    out = ask(server, "CAPTURE:samples=1000,rate=256000\n")
    assert sum(len(p["counts"]) for p in out if p["type"] == "data") == 1000
