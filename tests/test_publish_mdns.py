"""deploy/publish_mdns.sh with fake address and publish commands (no network touched)."""
import os
import signal
import subprocess
import time
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "deploy" / "publish_mdns.sh"

FAKE_PUBLISH = """#!/bin/bash
echo "start $2 $$" >> "$LOG"
trap 'echo "stop $2" >> "$LOG"; exit 0' TERM
while true; do sleep 0.02; done
"""


def wait_for(cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_publish_follows_address_changes(tmp_path):
    log = tmp_path / "log"
    log.touch()
    addr = tmp_path / "addr"
    addr.write_text("")
    pub = tmp_path / "fake_publish"
    pub.write_text(FAKE_PUBLISH)
    pub.chmod(0o755)
    env = dict(os.environ, LOG=str(log), MDNS_INTERVAL="0.1",
               MDNS_ADDR_CMD=f"cat {addr}", MDNS_PUBLISH_CMD=str(pub))
    proc = subprocess.Popen(["bash", str(SCRIPT)], env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    lines = lambda: log.read_text().splitlines()
    try:
        time.sleep(0.3)
        assert lines() == []  # no address yet: nothing published

        # IPv6 and later addresses are ignored; the first IPv4 address is used.
        addr.write_text("192.0.2.10 192.0.2.11 fd7a::1\n")
        assert wait_for(lambda: len(lines()) == 1)
        assert lines()[0].startswith("start 192.0.2.10 ")

        addr.write_text("192.0.2.11 198.51.100.5\n")  # Ethernet unplugged
        assert wait_for(lambda: len(lines()) == 3)
        assert lines()[1] == "stop 192.0.2.10"
        assert lines()[2].startswith("start 192.0.2.11 ")

        pid = int(lines()[2].split()[2])
        os.kill(pid, signal.SIGKILL)  # publisher dies: republished
        assert wait_for(lambda: len(lines()) == 4)
        assert lines()[3].startswith("start 192.0.2.11 ")
    finally:
        proc.terminate()
        out, _ = proc.communicate(timeout=5)
    assert proc.returncode == 0
    assert lines()[-1] == "stop 192.0.2.11"  # child cleaned up on exit
    assert "no IPv4 address yet" in out
