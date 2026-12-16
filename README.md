# Raspberry Pi vibration analyzer (MCC 172)

Turn a Raspberry Pi 4 and an MCC 172 IEPE hat into a two-channel vibration
data collector. The Pi broadcasts its own Wi-Fi network. The Powers Your Team
app joins that network from a phone or tablet, collects vibration data and
analyzes it.

- Two channels, IEPE sensor power on, 51,200 samples per second per channel.
- Works with any standard IEPE accelerometer rated 100 mV/g.
- Flat response to about 20 kHz.
- Runs from a USB battery pack. No router or internet needed in the field.

A step-by-step build guide with photos is in
[docs/Setup_Guide.docx](docs/Setup_Guide.docx).

## What you need

| Part | Notes |
|---|---|
| Raspberry Pi 4 Model B | 4 GB tested. |
| microSD card, 16 GB or larger | Raspberry Pi OS (64-bit). |
| MCC 172 IEPE measurement hat | Digilent / Measurement Computing. Sold by DigiKey and Mouser. |
| IEPE accelerometer, 100 mV/g | Industrial type with a 2-pin MIL-C-5015 connector. |
| Sensor cable | 2-pin MIL-C-5015 to BNC, plus a BNC to 10-32 adapter for the hat input. |
| USB battery pack and USB-C cable | 5 V, 3 A output. |
| 3D-printed case and screws | Print files are in [hardware/](hardware/). |

## Install

1. Write Raspberry Pi OS (64-bit) to the microSD card with Raspberry Pi
   Imager. In the Imager settings, set a user name and password, enter your
   Wi-Fi details and turn on SSH.
2. With the power off, press the MCC 172 onto the Pi's 40-pin header and
   fasten it with the standoffs supplied with the hat.
3. Power the Pi, wait two minutes, and connect from a computer on the same
   Wi-Fi network:

   ```bash
   ssh <user>@raspberrypi.local
   ```

4. Download and install:

   ```bash
   git clone https://github.com/brianpowell24/raspi_mcc172_vib_analyzer.git ~/hat_vibs
   cd ~/hat_vibs
   bash install.sh
   ```

   The installer takes several minutes. It ends with `active` printed twice.

5. Turn on the hotspot. Choose your own password of 8 to 63 characters:

   ```bash
   bash deploy/setup_hotspot.sh <password>
   ```

   The network is named `PowerPocketAnalyzer`. Do not change the name: the
   app's Join button asks for that network.

   The script scans for other Wi-Fi networks and takes the least crowded of
   channels 1, 6 and 11. To force one, add the name and the channel:
   `bash deploy/setup_hotspot.sh <password> PowerPocketAnalyzer 11`.

   If you connected over Wi-Fi, your SSH session ends here. This is expected:
   the Pi's Wi-Fi now runs the hotspot and has left your home network.

The server and the hotspot start by themselves every time the Pi powers on.

## Connect the app

1. Connect the accelerometer to channel 0 on the hat.
2. Power the Pi from the battery pack and wait about one minute.
3. On the phone or tablet, join the `PowerPocketAnalyzer` Wi-Fi network with your password from step 5.
   The phone may warn that the network has no internet. Stay connected.
4. Open the Powers Your Team app and connect to the device. The app finds it
   as `powersyourteam.local`, or at `192.168.2.1`.
5. Mount the accelerometer on the machine and take a reading.

## Check it without the app

From a computer joined to the hotspot, with Python and `numpy` installed:

```bash
python tools/capture_client.py --host 192.168.2.1 --ping
python tools/capture_client.py --host 192.168.2.1 --samples 256000
```

## Troubleshooting

| Symptom | What to do |
|---|---|
| Installer stops with `MCC 172 not found` in the log | Power off. Reseat the hat on the header. Run `daqhats_list_boards`. |
| Hotspot does not appear | Run `nmcli device` on the Pi. Run `setup_hotspot.sh` again. |
| App connects in one place and not in another | Other Wi-Fi networks are on the same channel. At that place, connect by Ethernet and run `setup_hotspot.sh` again: it picks the least crowded channel. Keep the phone within a few meters of the unit. |
| App cannot find the device | Confirm the phone is on the Pi's network. Enter `192.168.2.1` by hand. |
| Readings are noise only | Check the cable. An open channel reads about 0.0075 g rms of noise. |
| Need the Pi back on home Wi-Fi | Connect by Ethernet and run `bash deploy/setup_hotspot.sh --off`. |

Logs:

```bash
journalctl -u hat-vibs -n 30
journalctl -u hat-vibs-mdns -n 30
```

## Calibration

`calibration.json` holds one gain per channel. The hat's volts are multiplied
by the gain before anything else. The supplied value, 0.740, was set by
comparing one unit with a NIST-calibrated reference analyzer, using the same
accelerometer on the same machine at 30 Hz and 120 Hz.

A unit you build yourself uses that supplied value. It has not been checked
individually. For work that needs a traceable calibration, compare your unit
with a calibrated reference or a handheld shaker and adjust the gain. Restart
the server after any change:

```bash
sudo systemctl restart hat-vibs
```

## Security

- The capture server has no login. Anyone on the same network can request
  data. Keep the Pi on its own hotspot, and give the hotspot a strong password
  that you do not reuse.
- Do not connect the unit to a plant or office network unless that network's
  owner agrees.
- Change the Pi's login password from any default.

## Limits

- No tachometer input in this version.
- Captures are limited to 60 seconds.
- The hat input is AC-coupled, so readings below about 1 Hz are low.
- Do not run two units on the same network. Both claim the same name.

Protocol details and measurements are in [docs/TECHNICAL.md](docs/TECHNICAL.md).
