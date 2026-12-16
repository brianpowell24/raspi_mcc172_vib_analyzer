# Technical notes

A Raspberry Pi 4 with an MCC 172 IEPE vibration hat that runs the capture
server used by the Powers Your Team app.

- Hat: both channels, IEPE excitation on, 51,200 Hz per channel.
- The server answers a line-based text protocol on TCP port 5001 and reports
  256,000 Hz. It upsamples the hat data by exactly 5 and sends integer counts
  (config `scale` 0.000488281), never g.
- The Pi publishes the name `powersyourteam.local` over mDNS so the app finds it.
- Sensor assumed: IEPE accelerometer, 100 mV/g.

## Deploy

From this directory on the Mac:

```bash
bash deploy/deploy.sh                    # default host pi@raspberrypi.local
bash deploy/deploy.sh pi@192.168.2.1
```

The script copies the code to `~/hat_vibs` on the Pi, installs
`requirements.txt` into `~/hatenv`, installs `avahi-utils` if
`avahi-publish` is missing, installs and (re)starts the systemd units
`hat-vibs.service` (the server) and `hat-vibs-mdns.service` (the name), and
prints `active` twice. It is safe to run again after every change.

## Check it

```bash
.venv/bin/python tools/capture_client.py --ping
.venv/bin/python tools/capture_client.py --samples 256000
```

`--host` and `--port` override `powersyourteam.local` and 5001. The client
resolves the name to an IPv4 address once (macOS otherwise waits about 5 s for
an IPv6 answer the Pi never sends) and allows `samples / 256000 * 1.5 + 30` s
for a capture.

Measured elapsed times from the Mac (2026-12-06, wired Pi, client using the
`powersyourteam.local` name):

| Request | Signal | Elapsed |
|---|---|---|
| `--samples 256000` | 1 s | 1.30 s |
| `--samples 524288` (app: 8192 lines at 4000 Hz) | 2 s | 2.50 to 2.56 s |
| `--samples 2097152` | 8.2 s | 10.02 s |

The desktop app resolves the name itself, so if it does not ask for IPv4 only
it may still see the extra 5 s per request.

## Requests

- `CAPTURE:samples=N,rate=256000`, N from 1 to 15,360,000 (60 s of signal).
  A missing `rate` means 256000. Any other `rate` gets one error line:
  `Unsupported rate 4000; this unit streams at 256000 only`.
- `PING`, `ZERO`, `GET_RATE`, `SET_RATE:<rate>`, `GET_RPM` answer one line each.

Each client is served on its own thread; the hat does one read at a time.

- A `PING` that arrives while another request holds the hat is answered at
  once: `{"type": "pong", "busy": true, "adc_health": {"error": "busy with another request"}}`.
  The app shows "connected" from any pong.
- Any other request waits up to 12 s for the hat, then gets
  `{"type": "error", "message": "The unit is busy with another request. Try again."}`.
- A client that stops reading (a phone that left Wi-Fi range in the middle of
  a capture) is dropped after 10 s, so it cannot hold the hat for long.

## Logs

```bash
ssh pi@raspberrypi.local 'journalctl -u hat-vibs -f'
ssh pi@raspberrypi.local 'journalctl -u hat-vibs-mdns -f'
```

At start the server logs `MCC 172 found at address 0`, the measured DC offsets
and `listening on port 5001`. Each request logs one line with its duration.

## Warning

Do not run two units on the same network. Both would claim
`powersyourteam.local` and the app could talk to either one.

`hat-vibs-mdns.service` runs `deploy/publish_mdns.sh`, which publishes the
Pi's first IPv4 address and re-checks every 10 s. If that address changes
(for example Ethernet is unplugged and Wi-Fi takes over) the name follows
within about 10 s.

## Version-one limits

- No tachometer: `GET_RPM` returns 0 and captures carry no tach events.
- Usable bandwidth is flat to about 20 kHz (measured -1.2% at 22 kHz, -7% at
  23 kHz), even though the stream reports 256 kHz.
- One rate only: `SET_RATE` is accepted but the rate stays 256,000 Hz, and a
  `CAPTURE` with another `rate` is rejected.
- Captures are capped at 60 s (15,360,000 samples). A 120 s capture peaked at
  1721 MB of server memory on the 3796 MB Pi.
- The MCC 172 input is AC-coupled, so very low frequencies read low. The corner frequency is believed to be about
  0.78 Hz; this has NOT been checked against the datasheet.
- PING drift (`drift_acceptable`) is cosmetic on this AC-coupled hat: the mean
  wanders by a few hundred counts. `ZERO` re-measures the baseline.
- With one sensor connected, the open channel reads noise (about 0.0075 g rms
  with a 75 Hz line was measured), and the dual-channel screen charts it as if
  it were real.

## Calibration

`calibration.json` holds one gain per channel. The hat's volts are multiplied by
it before anything else, so 1.0 means no correction. If the file is missing the
gains are 1.0; if it is present but unusable the service refuses to start.

Current values: 0.740 on both channels, set 2026-12-06 to match a
NIST-calibrated reference analyzer. Basis: same accelerometer and mount on a drill press,
three readings on each device, reference / hat = 0.732 at 120 Hz and 0.748 at 30 Hz.
The cause of the difference has not been identified, and channel 1 was not
measured (it uses the channel 0 value).

To change it: edit `calibration.json`, run `bash deploy/deploy.sh`, and check
`journalctl -u hat-vibs -n 5` for the `calibration gains` line.
