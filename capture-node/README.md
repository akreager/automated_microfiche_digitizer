# Capture Node

Lightweight Python agent software for the Raspberry Pi 3B+ capture nodes. Intended deployment is Docker on a headless Linux host.

## Hardware 1 bring-up

The first image provides a command to send one line of Marlin G-code over USB and a command to take one full-resolution HQ camera still over CSI. Each command runs once and exits.

Both commands worked on the assembled HW1 on December 3, 2026. Marlin answered the identification query, and two 4056 × 3040 PNGs were recovered from the Pi. BL-01 still needs a focused, readable fiche tile. [Bench run and original PNGs](../docs/TL-MFDIG-03.md#hw1-2026-12-03--first-stationary-captures)

### Prepare the Pi

Use Raspberry Pi Imager to write **Raspberry Pi OS Lite (64-bit, Trixie)** to the new card for the 3B+. Set a hostname, user, and SSH access in Imager if you plan to run the test remotely. With the Pi powered down, fit the HQ camera ribbon. Connect the SKR Mini E3 V2.0 over USB. Install Docker Engine on the Pi using the Debian arm64 instructions. [Raspberry Pi OS images](https://www.raspberrypi.com/software/operating-systems/) · [Docker Engine installation](https://docs.docker.com/engine/install/debian/)

Before checking USB serial, run this command on the HW1 Pi host to turn on the motion controller. It drives BCM GPIO22 low to activate the mainboard power relay.

```sh
sudo pinctrl set 22 op dl
```

Check the host devices before running the container. Expect `arm64` and an `imx477` entry. Save a reference still with the stage at rest and the backlight on. If the camera tool is missing, install `rpicam-apps-lite` from Raspberry Pi OS. [Raspberry Pi camera software](https://www.raspberrypi.com/documentation/accessories/camera-software.html)

```sh
dpkg --print-architecture
ls -l /dev/serial/by-id/
rpicam-still --list-cameras
rpicam-still --nopreview --width 4056 --height 3040 --encoding png --output hw1-native.png
```

### Build and transfer the image

To load the image used for the first HW1 captures, download `mfdig-hw1.tar`, `run-hw1.sh` and `SHA256SUMS` into one directory on the Pi. In that directory run `sha256sum -c SHA256SUMS`, then `chmod +x run-hw1.sh` and `sudo docker load -i mfdig-hw1.tar`. [HW1 bring-up prerelease](https://github.com/akreager/automated_microfiche_digitizer/releases/tag/hw1-bringup-2026-12-03)

On the amd64 workstation, create a dedicated Buildx builder once. The official BuildKit container includes QEMU so it can execute the Pi's ARM64 programs during the build. Use `sudo` for both Docker commands if your workstation requires it. [Docker multi-platform builds](https://docs.docker.com/build/building/multi-platform/#qemu)

```sh
docker buildx create --name mfdig-arm64 --driver docker-container --bootstrap
```

From the project root, select that builder explicitly each time you build. When the export finishes, copy the archive and launcher to the Pi, substituting your Pi's SSH destination for `user@hw1.local`.

```sh
docker buildx build --builder mfdig-arm64 --platform linux/arm64 -t mfdig-capture:hw1 \
  --output type=docker,dest=mfdig-hw1.tar capture-node
scp mfdig-hw1.tar capture-node/run-hw1.sh user@hw1.local:
```

On the Pi, load the image with `docker load -i ~/mfdig-hw1.tar`. A native build is also possible if the workstation builder lacks ARM64 support. Copy the current `capture-node` directory to the Pi and run `docker build -t mfdig-capture:hw1 ~/capture-node`. The launcher for a native build is `~/capture-node/run-hw1.sh`.

### Check both interfaces

Run these commands from a Pi account that can use Docker. HW1 identified its controller with the LeafLabs USB name below. Check the name on the current host and choose a fresh capture filename for each run. Keep the axes stationary for this first check.

```sh
export MARLIN_DEVICE=/dev/serial/by-id/usb-LeafLabs_Maple-if00
./run-hw1.sh gcode M115
./run-hw1.sh capture first.png
file captures/first.png
```

The serial reply should contain `FIRMWARE_NAME:Marlin`, the configured `MACHINE_TYPE:Microfiche Digitizer`, and a final `ok` after the capability lines. The default baud rate is **250000**. The launcher recognizes a single USB ID containing “Marlin”. For any other name or ambiguous result, set `MARLIN_DEVICE` to the confirmed controller path on the Pi.

Open `captures/first.png` and compare it with `hw1-native.png`. The container capture should show the illuminated target and measure **4056 × 3040** pixels. To use another staging directory, set `CAPTURE_DIR` on the Pi before running the launcher.

### Set the HW1 backlight

With the motion controller powered on, run this command on the Pi from the directory containing `run-hw1.sh` to reproduce the operator's backlight setting.

```sh
sudo env MARLIN_DEVICE=/dev/serial/by-id/usb-LeafLabs_Maple-if00 ./run-hw1.sh gcode 'M355 S1 P10'
```

The case light defaults to off whenever the controller powers up, including after `relay.on` in the command socket. HW1's build has no EEPROM to keep a setting. The operator wants the light off except while capturing, because it heats the light bed, fiche and glass. Send this line, or `io.backlight on`, just before capturing, and `M355 S0` or `io.backlight off` afterwards. `S1` switches the light on. Marlin takes brightness on a 0–255 scale, so `P10` requests about 3.9% of the command range. For a nominal 10% setting, use `P26`. [Marlin case light control](https://marlinfw.org/docs/gcode/M355.html)

The firmware's own default brightness is 128 (`CASE_LIGHT_DEFAULT_BRIGHTNESS`), which the TFT menu shows as 50 %. The command socket's HW1 config now uses the same value for `io.backlight on`, and `io.backlight level=N` sets any value from 0 to 255. At 50 % the light bed, the fiche and the glass cover become warm to the touch within minutes (operator, 2026-12-04). A blower on the board's FAN0 header cools the LEDs: `io.output name=led_fan state=on` (or `level=N`) runs it, and a thermistor on TH0 reports the light-bed temperature as `C:` in M105. [Pins](../docs/DN-MFDIG-14.md#3-hw1-as-built-motion-firmware-fills-a-repository-gap)

## Command socket

**Status: proposed, not yet run on HW1.** The same image adds a long-running `serve` mode: a TCP command socket for a workstation client such as the autofocus viewer. It switches the GPIO22 relay, homes and jogs, sets the backlight, and returns uncompressed ROI stills taken after a confirmed, settled Z move. `gcode` and `capture` are unchanged. Don't run them while `serve` holds the camera and serial port. [Protocol and commands](agent/server/README.md) · [Bench plan](../docs/TP-MFDIG-04.md)

### Configure

Copy [`config/hw1-marlin.yaml`](config/hw1-marlin.yaml) to the Pi as `node.yaml`. Before the first ROI still, set the locked camera controls. The file explains how to read a starting point from `rpicam-still --metadata`. The soft limits, feeds, backlash and settle time in it are placeholders, not measurements. Switching to grblHAL is a config change: see [`config/hw2-grblhal.example.yaml`](config/hw2-grblhal.example.yaml). `positions.after_home` is where a full `motion.home` ends. In the HW1 file it is the operator's point near the first image of the fiche. Remove it to stay where homing leaves the machine.

With a `supervisor` section, as in the HW1 file, the node owns the light and the blower while the relay is on (DN-MFDIG-16 §9): it holds the light-bed thermistor at a setpoint with the blower, turns the light off on link loss, idle time, faults or a stale reading, and drops the relay on a thermal runaway or a dead sensor. `io.backlight` and `io.output name=led_fan` are then requests to it. [Supervisor](agent/server/README.md#supervisor)

`controller.outputs` maps each output name to command lines per state. An output may also give a `level` template, whose `{level}` is replaced by 1–255, and an `on_level` that defines `on`. Level 0 sends the `off` lines. In the HW1 file the backlight is `M355 S1 P{level}` with `on_level: 128` (50 %), so `io.backlight on` and `io.backlight level=128` send the same line. Quote state names such as `"on"` and `"off"`: unquoted, YAML reads them as booleans and the loader refuses them.

### Build and run

Build as above but tag the image `mfdig-capture:node`. Copy `run-node.sh` to the Pi next to `node.yaml`, then start it in the foreground:

```sh
./run-node.sh
```

The launcher uses host networking (port 5555) and passes the camera nodes and `/dev/gpiochip0`. The SKR only enumerates on USB after `relay.on` powers it, so the launcher shares the host `/dev` and allows USB serial devices by cgroup rule instead of `--device`. On SIGTERM the agent turns the relay off. The relay starts off, and nothing energizes it automatically.

### Drive it from the workstation

`tools/mfdig-cli.py` needs Python 3 with NumPy and Pillow. Each invocation claims the session for its own connection.

```sh
tools/mfdig-cli.py --host hw1.local call relay.on
tools/mfdig-cli.py --host hw1.local call motion.home
tools/mfdig-cli.py --host hw1.local call io.backlight state=on
tools/mfdig-cli.py --host hw1.local step --z 12.30 --settle 200 --roi 1772,1264,512,512 --save out.png
tools/mfdig-cli.py --host hw1.local sweep --z0 11.5 --z1 13.0 --dz 0.05 --save-dir sweep/
tools/mfdig-cli.py --host hw1.local call still.full path=tile.raw
tools/mfdig-cli.py --host hw1.local call relay.off
```

`still.full` leaves `tile.raw` and `tile.json` in the Pi's staging directory. The node does no encoding, so copy both to the workstation and run `tools/raw2png.py tile.raw` for a viewable PNG.

`sweep` prints Z against the variance-of-Laplacian score and a parabola-fit peak. It does not move to the peak. For the bench smoke test, run `tools/hw-smoke.py` inside the container with `docker exec -it mfdig-node python3 /opt/mfdig/tools/hw-smoke.py --z A B C --out /captures/smoke`.

### Develop offline

```sh
python3 tests/fake_marlin.py        # prints a pty path; or tests/fake_grblhal.py
python3 -m agent serve --config config/offline-sim.yaml --serial /dev/pts/N
python3 -m unittest discover -s tests
```

The tests need NumPy, PyYAML, pyserial and Pillow. They run the same command, controller and focus-sweep tests against both simulators, with a fake camera whose sharpness peaks at a configured Z. `tests/test_hw1.py` opens its pty at 250000 baud. Some Linux hosts reject that rate on a pty (`termios.error: Invalid argument`), so those four tests can fail on a workstation for that reason alone.

## Design Philosophy

The capture node is intentionally thin. It does not run a web server or any user-facing interface. All serving, processing, and operator interaction is handled by the processing server.

The agent is responsible for:
- Receiving job instructions from the processing server
- Sending motion commands over USB serial to the dedicated motion controller
- Verifying motion completion and coordinating autofocus, illumination and mechanical settling
- Capturing tiles via `raspistill` / `rpicam-still`
- Staging a complete fiche capture locally before transfer
- Transferring the complete batch to the processing server on success
- Sending periodic heartbeat and status to the server

A fiche dataset is only transferred when the full capture completes without error. Partial captures remain in local staging and are never sent to the server.

## Hardware

- Raspberry Pi 3B+
- Raspberry Pi HQ Camera Module (IMX477) via CSI
- USB serial connection to machine motion controller
- HW1: BTT SKR Mini E3 V2.0 running Marlin 2.1.2.1. Future firmware selection is open.
- HW2: BTT SKR Pico V1.0, grblHAL pending qualification

## Motion Control

The standalone embedded controller is independent of the capture node OS. The capture agent uses a firmware-specific adapter, confirms command acceptance and subsequent idle state and expected reported position, then applies a qualified settling delay before capture. Controller position is open-loop, not independent physical feedback.

See [motion interface](agent/motion/README.md), [firmware decision](../docs/DN-MFDIG-11.md), and [qualification](../docs/CR-MFDIG-02.md).

## Deployment

The HW1 one-shot image runs on the Pi 3B+ for USB identification and CSI still capture. Automated motion, focus, and complete-batch operation still require qualification. [Deployment architecture](../docs/DN-MFDIG-12.md)

HW1 boots with `dtoverlay=vc4-kms-v3d,cma-384` in `/boot/firmware/config.txt`, a 384 MiB CMA pool, and runs the camera with two buffer sets (`camera.buffer_count: 2` in `config/hw1-marlin.yaml`). Check `CmaTotal: 393216 kB` in `/proc/meminfo` after a reboot. R4 screened this setting against 256 MiB with one buffer. CS-15 passed on it in R6: 200 tiles and ten session reopens under a full page cache, with no CMA allocation failure. [TL-04 R4 to R6](../docs/TL-MFDIG-04.md#hw1-2026-12-06-run-r6-200-tile-soak-on-v2-with-lost-reply-recovery)
