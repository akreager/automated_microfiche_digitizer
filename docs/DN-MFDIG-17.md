# DN-MFDIG-17 — HW1.5 operator panel: forked BTT TFT35 on the Pi's serial port

**Status:** Draft, 2026-12-12. §2 records Allen's decisions of 2026-12-12. Everything else is a proposal. Nothing is built, wired or tested.

**Author:** Claude, drafted at Allen's request from a review of his BTT TouchScreenFirmware fork and the capture-node command socket. Not yet reviewed by the architect.

## 1. Purpose and scope

HW1.5 gets a local operator panel: the BTT TFT35 V3.0 touchscreen that HW1 used as a Marlin display, moved to the capture node's Pi and driven by it over a serial port. The panel shows node, thermal, job and Pi status and offers a short set of operator buttons.

This note covers:

- the decisions and how they change earlier ones;
- wiring and power on the Pi;
- what the panel shows and what each button sends;
- session and link rules;
- the serial protocol between panel and Pi;
- the firmware fork;
- the Pi-side bridge;
- the node changes some buttons need;
- the order of work.

Out of scope: HW2 (§2, P2), a hardware emergency stop, and the processing server's own UI.

## 2. Operator decisions, 2026-12-12

| # | Decision |
|---|---|
| P1 | Hard fork of the BTT TFT firmware, not a reskin and not the stock firmware. |
| P2 | HW1.5 only for now. If it proves useful it can be adapted to HW2. |
| P3 | The TFT has an STM chip. On a TFT35 V3.0 that is the STM32F207VC, not the GD32F205 of the GD builds. |
| P4 | The HW1.5 Marlin rebuild removes the screen from Marlin altogether. |
| P5 | On screen: status messages, temperatures, and the Pi's memory, storage, CPU and temperature. Buttons for turning the relay on, homing, warming the light box, presenting the bed for fiche loading and unloading, and cycle start and pause. |
| P6 | Start on the Pi's GPIO serial port, because it needs no hardware purchase. |

Allen's words are in §14.

**Effect on earlier decisions.**

- DN-MFDIG-14 §5.4 abandoned a node-local display for HW2 on 2026-11-30. This note does not reverse that for HW2 (P2). It makes an HW1.5 exception.
- `README.md`, `AGENTS.md` and `capture-node/README.md` say the node has no user-facing interface and keep the capture path free of a local operator UI. The panel is a local operator UI, so those lines need an HW1.5 exception (§15). The design keeps it out of the capture path: the panel runs in its own process and reaches the node only through the command socket (§3).
- DN-MFDIG-16 D3 keeps the socket for bench and service use. The panel is a bench and service client on that socket. Starting a scan job from it needs a contract change (§10, N3).

**P4 in Marlin terms.** In `MPSM_Microfiche_Scanner` at `9443de2`, the TFT reaches Marlin two ways. The HW1.5 build turns both off:

- `#define SERIAL_PORT_2 2` (`Configuration.h` line 123): the TFT's serial link, Touch mode;
- `#define CR10_STOCKDISPLAY` (line 2842): the 12864 display on EXP1, the TFT's Marlin mode.

Then unplug the TFT's 5-pin cable, and the EXP1 ribbon if fitted. Until then the TFT is a second Marlin host that the node can't see. It can send light, fan and motion commands past the supervisor, though DN-MFDIG-16 D2 gives the node full control of the light and the blower. TL-MFDIG-04 records the light being changed from the TFT.

## 3. Architecture

```mermaid
flowchart LR
    TFT["TFT35 V3.0 panel<br/>forked BTT firmware"] <-->|"3.3 V UART, 115200 baud<br/>GPIO14/15"| BR["mfdig-panel bridge<br/>own container"]
    BR <-->|"TCP 127.0.0.1:5555<br/>command socket"| AG["capture agent, serve"]
    AG <-->|"USB serial"| MC["SKR Mini E3 V2<br/>Marlin 2.1.2.10"]
    AG -->|"GPIO22"| RL["relay"]
```

Rules:

- **The panel is a terminal.** It draws what the bridge sends and reports touches. It holds no machine state of its own, and no rules about what is allowed when.
- **The bridge holds the panel logic.** It works out the state word, which buttons are enabled, the confirmation prompts and the message texts, in Python, where they can be tested offline.
- **The node keeps everything it owns today:** light, blower, relay, cutoffs, motion safety and the job (DN-MFDIG-16 §4, §9). The bridge asks the node through the socket like any client. It never talks to Marlin or to the relay GPIO.
- **Separate process.** A stuck serial port or a crash in the bridge can't stall the agent's event loop, which runs the thermal supervisor.

Why a serial TFT rather than a display on the Pi: the panel draws everything itself. It costs the Pi no CPU, GPU or camera memory (HW1 runs 384 MiB CMA and two buffers, TL-MFDIG-04 R6), needs no display drivers, and the bridge container needs only one serial device.

## 4. Hardware and wiring

### 4.1 The board

BTT TFT35 V3.0: STM32F207VC at 120 MHz, 96 KiB RAM, 224 KiB of application flash behind a 32 KiB SD-card bootloader, a 480 × 320 LCD on the FSMC bus, an XPT2046 resistive touch controller, W25Qxx SPI flash for fonts and icons, a buzzer and a PWM backlight.

Read the board's silkscreen to pick the build: `TFT35 V3.0` → `BIGTREE_TFT35_V3_0`, `TFT35 E3 V3.0` → `BIGTREE_TFT35_E3_V3_0`. The E3 variant only adds knob-LED pins to the V3.0 pin map. `hw1-tft-flash/firmware-pick-one/` in the fork's working copy holds five builds because this was never confirmed.

### 4.2 Power: not from the Pi's 3.3 V

Allen asked whether the display can run on 3.3 V from the Pi. **No.** Power it from the Pi's 5 V pin, and use 3.3 V only for the signals.

- The TFT35 takes 5 V on its serial header; the SKR's TFT header supplies 5 V there today. The board makes its own 3.3 V. Fed 3.3 V, its regulator can't hold 3.3 V at the output, so the MCU, SPI flash and LCD would run below their supply, and the backlight is likely to be dim or dark.
- The Pi's 3.3 V rail is not meant to supply the panel and its backlight.
- The signals are 3.3 V on both sides: the TFT's UART pins are the STM32's own, and the Pi's GPIO is 3.3 V. TX and RX connect directly, with no level shifter.

**Before connecting:** Pi GPIO is not 5 V tolerant. With the TFT powered as it is today, measure its TX pin to GND. Expect about 3.3 V. Stop if it reads near 5 V.

The Pi's 5 V pins are on the Pi's supply, so the supply now feeds the panel too. The panel's current is unmeasured; expect a few hundred milliamps at full backlight. Measure it on the bench, and check that the Pi reports no under-voltage through a capture with the panel at full brightness (§12, phase 1).

Powering the panel from the Pi also keeps it lit when the relay drops. On the SKR's header it would go dark on a thermal cutoff, which is when the cause most needs reading.

### 4.3 Wiring

| TFT 5-pin serial header | Pi 3B+ header |
|---|---|
| 5V | pin 2 or 4 (5 V) |
| GND | pin 6 (GND) |
| TX | pin 10 (GPIO15, RXD) |
| RX | pin 8 (GPIO14, TXD) |
| RST | not connected. Its function on this board is unconfirmed. |

Read the header's pin order from the TFT's silkscreen. The SKR cable's pin order is not a guide once one end moves to the Pi. GPIO22 (pin 15) stays with the relay.

### 4.4 Pi host setup (operator, needs sudo)

On a Pi 3B+, the full UART (PL011) serves Bluetooth by default, and GPIO14/15 get the mini UART, whose baud rate follows the core clock. Give GPIO14/15 the PL011 and turn the serial console off:

1. `sudo raspi-config` → Interface Options → Serial Port: login shell over serial **No**, serial port hardware **Yes**.
2. Add `dtoverlay=disable-bt` under `[all]` in `/boot/firmware/config.txt`.
3. `sudo systemctl disable hciuart`, if the service exists.
4. Reboot. `ls -l /dev/serial0` should point to `ttyAMA0`. `cat /proc/cmdline` must not contain `console=serial0` or `console=ttyAMA0`.

Step 1 matters. With the serial console on, kernel messages go to the panel and the panel's lines reach a login prompt. Step 2 turns Bluetooth off; HW1 is not known to use it (Q7).

### 4.5 Container

The bridge runs in its own container, `mfdig-panel`, from the capture-node image:

- `--network host`, to reach the socket on 127.0.0.1:5555 (`run-node.sh` runs the agent with host networking);
- `--device /dev/ttyAMA0` and the device's group, as `run-node.sh` does for `/dev/gpiochip0`;
- no camera, GPIO or controller devices.

`run-node.sh`'s cgroup rules cover USB serial (majors 166 and 188) for the controller. `ttyAMA0` is major 204 and is passed by name to the bridge only. The controller stays on its USB by-id path.

## 5. What the panel shows and does

### 5.1 Screens (480 × 320, landscape)

| Screen | Content |
|---|---|
| Status (home) | Title bar: the state word (§9), who holds the session, the Pi's clock. Thermal: TH0 large, setpoint, error, blower level and mode, light level, `saturated`. Job: state, fiche ID, tiles captured of total, progress bar, elapsed time. The latest message line. A STOP button on every screen. |
| Controls | The buttons in §5.2, each enabled or greyed by the bridge. |
| Pi | CPU use, 1-minute load, CPU temperature, under-voltage and throttling flags, memory available, CMA free of total, staging free in GB and in tiles at the configured payload size, root file system free, uptime, IP address, image tag, agent up or down. |
| Messages | The last 50 messages with times and levels. |
| Panel | Backlight brightness, touch calibration, link counters (lines received, bad CRC, timeouts), firmware and protocol version. |

### 5.2 Buttons

| Button | Sends | Needs | Confirm | Exists today |
|---|---|---|---|---|
| STOP | `motion.stop` | nothing; any client may send it | no | Yes |
| Take control / Release | `session.claim` / `session.release` | session free / held by the panel | Release during a job: yes, it pauses the job (§6) | Yes |
| Relay on / Relay off | `relay.on` / `relay.off` | control | On after a cutoff: yes, showing the cause and TH0. Off: yes. | Yes |
| Home | `motion.home` | control, relay on, no job | Yes when a fault is latched: homing is its recovery | Yes |
| Warm light box | `light.warm` | control, relay on, fresh TH0 | no | **No (N1).** `io.backlight on` alone goes off after `job.light_idle_s` (60 s placeholder). |
| Present bed / Return | `motion.present` / `motion.move` to `positions.after_home` | control, homed, no job | no | **No (N2)** |
| Cycle start | `job.start` | control, an armed job (N3) | yes, showing fiche ID and tile count | **No (N3)** |
| Pause / Resume | `job.pause` / `job.resume` | control; job running / paused | no | Yes |
| Abort | `job.abort` | control, job running or paused | yes | Yes. Not in P5; proposed (Q5). |
| Light off | `io.backlight state=off` | control, no job | no | Yes. Not in P5; proposed. |

Phases 2 and 3 (§12) use only the buttons that exist today.

**STOP is not a safety stop.** The press passes through the panel firmware, the serial link, the bridge, the socket and the agent before Marlin gets `M410`. Label it "Stop motion". A hardware emergency stop is outside this note.

### 5.3 Status messages

The bridge turns node events into one-line messages with a level:

- **info:** `homed`, `job` state changes and every 10 % of tiles, `link up`, `session` changes, relay on;
- **warn:** `saturated` in `thermal`, a recovered `lost_reply`, `link` lost, a job pause and its reason, Pi under-voltage;
- **fault:** `alarm`, a `power` event with a cutoff cause, a failed job with its fault code.

A fault also raises a full-screen alert with the buzzer. It stays until acknowledged on the panel. Acknowledging it only clears the alert; recovery stays the operator's explicit `relay.on` or `motion.home`.

## 6. Session and link rules

The node's rules don't change: one controlling client, and the holder is the server link (DN-MFDIG-16 §5; "a bench client holding the session counts as the server").

- **Taking control.** The panel claims the session only when it is free, on "Take control". It never takes it from another client. While another client holds it, the panel shows that client's address, and only STOP is enabled.
- **Keeping the link.** While it holds the session, the bridge sends `system.ping` every 5 s, but only while the panel's heartbeat is fresh (§7). The bridge never keeps the link up on its own.
- **Losing the panel.** If no heartbeat arrives for 3 s, the bridge releases the session. The node's link-loss rules then apply at once: the light goes off, and a running job pauses after the move in flight (DN-MFDIG-16 §12). Nothing resumes until the operator presses Resume.
- **Releasing.** "Release" hands control back, for example to the workstation CLI. During a job it pauses the job, so it asks first.
- **Token.** If `server.auth_token` is set, the bridge reads it from a read-only file mounted into its container.

Anyone at the panel can drive the machine. On the bench, physical presence is the authorization.

## 7. Panel link protocol, version 1 (proposal)

**Physical:** 115200 baud, 8N1, 3.3 V TTL, no flow control.

**Framing:** one ASCII line per message, at most 200 bytes including `\n`. The firmware's receive DMA already completes on `\n` (`Hal/stm32f2_f4xx/Serial.c` line 114).

```
TYPE SEQ key=value key=value ... *CRC\n
```

- `SEQ` counts 0–65535 per direction and wraps.
- Values contain no spaces, `=` or `*`. A text value is double-quoted, ASCII, with no `"` inside.
- `CRC` is CRC-16/CCITT-FALSE over every byte before ` *`, as 4 upper-case hex digits. Lines with a bad CRC or over length are dropped and counted.

**Pi → panel**

| Type | Rate | Content |
|---|---|---|
| `HELLO` | on connect and every 10 s until answered | `proto=1`, `node=<node_id>`, bridge version |
| `NODE` | 1 Hz and on change | state word, `relay`, `homed`, `fault`, session holder, `link` |
| `TH` | each `thermal` event | `th0`, `sp`, `err`, `lvl`, `mode`, `light`, `sat` |
| `JOB` | 1 Hz while a job exists, and on change | `state`, `fiche`, `done`, `total`, `elapsed`, `pause` |
| `PI` | every 5 s | `cpu`, `load`, `ctemp`, `uv`, `mem`, `cma`, `stg`, `fit` |
| `MSG` | on event | `lvl`, `text` |
| `ALERT` | on fault | `id`, `code`, `text`; modal until `ACK` |
| `BTN` | on change | the enabled button IDs |
| `ASK` | on a press that needs confirming | `ref` (the press's `SEQ`), `text` |
| `RES` | reply to every press | `ref`, `ok` or `err`, `code`, `text` |

**Panel → Pi**

| Type | Rate | Content |
|---|---|---|
| `HELLO` | on boot and in reply | `proto=1`, firmware commit |
| `HB` | every 1 s | screen shown |
| `PRESS` | on touch | button ID |
| `ANSWER` | on a confirmation | `ref`, `yes` or `no` |
| `ACK` | on an alert | alert `id` |

**Timing and failure:**

- The panel shows "No link to node" after 3 s without a valid line.
- The bridge counts the panel as gone after 3 s without `HB` (§6).
- The panel does not resend a `PRESS`. With no `RES` within 2 s it shows "No reply", and the operator checks the state before pressing again. The bridge ignores a `PRESS` whose `SEQ` it has already handled.
- A `HELLO` with an unknown major `proto` stops both sides at "Protocol mismatch".

Example, with the CRC shown as `XXXX`:

```
NODE 812 state=CAPTURING relay=1 homed=1 fault=- holder=panel link=up *XXXX
TH 813 th0=39.8 sp=40.0 err=-0.2 lvl=112 mode=control light=128 sat=0 *XXXX
JOB 814 state=capturing fiche="MF-0042" done=37 total=351 elapsed=1234 pause=- *XXXX
PRESS 77 id=pause *XXXX
RES 815 ref=77 ok *XXXX
```

## 8. Firmware fork

**Repository:** `akreager/BTT_TouchScreenFirmware`, GPL-3.0, on a new branch, `mfdig-panel`. It stays outside this MIT-licensed repository. The serial protocol is the boundary. This repository records the firmware commit and the `.bin` SHA-256 when one is flashed. `hardware/firmware/README.md` prefers upstream firmware without a source fork; that rule is for the motion controller. The panel fork is P1.

**Base.** The fork's `main` stops at upstream's state of 2023-06-05 (v27.x, `8a08dce`). `MPSM_Microfiche_Scanner` (`d16b952`) adds only two `config.ini` commits on top. Upstream (`bigtreetech/BIGTREETECH-TouchScreenFirmware`) has had 53 commits since, the last on 2025-07-17 (`3c46b69`), with a v28 tag (checked 2026-12-12). **Proposal:** branch `mfdig-panel` from upstream's latest, not from the 2023 base. The base is free to choose now and costly to change later. Nothing in the MPSM branch carries over: its `config.ini` settings are for a printer host. After the fork, upstream changes are printer features, so the fork can delete freely and does not try to stay merge-compatible.

**What the code is.** `main.c` calls the current menu function forever. Each menu calls `loopProcess()`, which runs the G-code queue, reply parsing, temperatures, fans, printing and the UI timers (`API/menu.c` line 1203). The upper layers assume a printer speaking Marlin:

- `API/parseACK.c` is 1,380 lines of reply matching;
- it marks the host connected only after a `T:` temperature reply (line 383);
- 27 of 49 menu files use printer state.

The drivers and GUI below that are sound and worth keeping.

| Keep | Replace | Remove |
|---|---|---|
| LCD, touch and calibration, SPI flash, serial DMA, backlight PWM, buzzer (`Hal/`) | `parseACK.c`, `interfaceCmd.c` → `PanelLink.c`: framing, CRC, sequence numbers, heartbeat, timeouts | Printing, print restore, power-fail recovery, G-code file handling |
| Fonts and icons loaded from SD into SPI flash at boot (`boot.c`) | `SerialConnection.c` → the primary port only | RepRapFirmware support (`RRF*`) |
| GUI drawing, lists, popups, toasts (`API/UI/`, `Notification.c`) | Printer state → `NodeState.c`: the last values and their age | Heater, fan, speed, extrude, load/unload, PID and MPC menus |
| Menu stack and key handling (`menu.c`, trimmed) | Main and status menus → the §5.1 screens | Leveling, probe, mesh, babystep and Z-offset menus |
| Settings in flash: brightness, touch calibration | `config.ini` → panel settings only | Marlin-mode emulators (ST7920, HD44780), encoder |
| SD-card firmware update (the bootloader, untouched) | | USB host, filament runout, PS_ON, knob and event LEDs |

**Order:** add first, delete second. The new link and one status screen go in while the old code is still compiled but unreachable. Each step must build and boot. Pruning follows. The prebuilt v27.x TFT35 V3.0 build is 195,240 bytes (E3: 196,100) of the 229,376 available, 85 %. The 33 KB left should be enough for the new code before pruning. Check the size of the v28 baseline in phase 0.

**Build:** PlatformIO with the `ststm32` platform and package versions pinned, in Docker. In the local v27.x copy the platform is unpinned, and `buildroot/scripts/pre_install_dependencies.py` imports `pkg_resources`, which setuptools has deprecated. First, build the unmodified branch, flash it and check that it boots (§12, phase 0).

**Icons:** new 95 × 95 icons for the MFDIG buttons, loaded through the existing SD theme path.

## 9. Bridge (Pi side)

- **Code:** `capture-node/panel/`, a separate entry point in the capture-node image, Python asyncio with pyserial (already in the image). It reuses the socket framing in `tools/mfdig_client.py`.
- **Inputs:** node events, which the socket already sends to every connection (`agent/server/socket_server.py` line 126), with or without the session. It also polls `system.status`, `relay.status` and `job.status` once a second.
- **State word,** in priority order: `NO AGENT`, `FAULT <code>`, `RELAY OFF`, `NOT HOMED`, `PAUSED`, `CAPTURING`, `PREPARING`, `STAGED`, `WARMING`, `WARM`, `PRESENTED`, `IDLE`.
- **Button rules:** the bridge enables a button only when the node would accept its command (§5.2), so that most refusals never happen. The node still checks everything. A refusal comes back as `RES err` with the node's error code.
- **It holds no machine logic:** no light timers, no motion sequences, no retries of motion commands. Sequences such as Present live on the node (N2).
- **Tests offline:** a pseudo-terminal pair stands in for the panel, and the agent's existing offline stack (the fake Marlin, `config/offline-sim.yaml`) stands in for the node. They cover the §6 link rules, the §7 framing, CRC and timeouts, and every row of §5.2.

## 10. Node changes some buttons need

These change the node's command set, and N3 changes the job contract. Each needs a DN-MFDIG-16 revision and a coding handoff before it is built. Phases 2 and 3 (§12) need none of them.

| ID | Change | Why |
|---|---|---|
| N1 | `light.warm`: light on at a given level, or at the armed job's PWM, exempt from `job.light_idle_s`. It holds until TH0 has met the warm-up rule (`settle_band_c` for `settle_s`), then for `warm_hold_s` (placeholder 10 min), then the light goes off. Emits a `warm` event: `warming`, `warm`, `ended`. | A plain `io.backlight on` goes off after `light_idle_s`. Should a job's own warm-up count in-band time from a pre-warm just before it? Otherwise the 300 s hold repeats (Q2). |
| N2 | `motion.present` with `positions.present` [x, y, z] in config: Z first to the present height, then X and Y, checked against limits. Return goes back to `positions.after_home`: X and Y at the present height first, then Z by the node's usual Z approach. | Z-first ordering is a motion-safety rule and belongs on the node, like `after_home`. |
| N3 | Armed jobs: `job.submit` with `hold: true` validates and stores the job in a new state, `armed`, without starting it. `job.start` starts it, `job.disarm` drops it. `job.status` reports the armed job's fiche ID and tile count. | DN-MFDIG-16 §4: the server plans every scan. The workstation (later the server) submits the job; the operator loads the fiche and presses Cycle start. |
| N4 | A `host` block in `system.status`: CPU use, load, CPU temperature, under-voltage, memory available, CMA free and total, staging free, root free. | One source for the panel and the server's dashboard later. The bridge could read `/proc` and `/sys` itself instead (Q6). |

## 11. Failure handling

| Event | Panel | Node |
|---|---|---|
| Panel unplugged, crashed or browned out | Dark or rebooting | The bridge sees no `HB` within 3 s and releases the session if it held it. Link lost: light off, job pauses after the move in flight. |
| Bridge stops | "No link to node" after 3 s | If the bridge held the session, its connection closes. Link lost, as above. |
| Agent stops or restarts | `NO AGENT`, every button off | The node's own restart rules: relay off, job `interrupted` (DN-MFDIG-16 §12) |
| Corrupt or over-long line | Dropped, counted on the Panel screen | Nothing |
| Relay drop or cutoff | Alert with the cause and TH0, buzzer | Unchanged |
| Pi under-voltage | Flag on the Pi screen, warn message | Nothing. Fix the supply. |

No row resumes, unlocks or rehomes by itself (AGENTS.md).

## 12. Order of work

| Phase | Who | Work | Done when |
|---|---|---|---|
| 0 | Allen, coding | Read the board's silkscreen. Measure the TFT's TX idle voltage (§4.2). Reproducible Docker build of unmodified upstream firmware at the chosen base (§8); flash it with HW1's `config.ini`. | The stock build boots, and its `.bin` SHA-256 and size are recorded. TX reads about 3.3 V. |
| 1 | Allen | Marlin HW1.5 build without the TFT (P4). Pi UART setup (§4.4). Wire the stock TFT to the Pi (§4.3). Run `stty -F /dev/ttyAMA0 250000 raw -echo` then `timeout 10 cat /dev/ttyAMA0` (HW1's `config.ini` sets the TFT to 250000 baud). | The TFT's own host queries (expected: `M105`) appear on the Pi. `vcgencmd get_throttled` reads `throttled=0x0` after a capture with the backlight at full. |
| 2 | Coding | Firmware: `PanelLink`, `NodeState`, Status and Pi screens, STOP. Bridge: read-only, plus STOP, with offline tests. | The values on screen match `system.status` within 1 s. "No link" within 3 s of unplugging. STOP stops a long jog. |
| 3 | Coding | Buttons from today's commands: take and release control, relay, home, pause, resume, abort, light off. | Every §5.2 row in place, offline tests pass, then a bench check |
| 4 | Architect, then coding | N1 to N4, through DN-MFDIG-16 and a handoff. Then Warm, Present and Cycle start on the panel. | Per that handoff |
| 5 | Coding | Delete the printer code. Icons. | The build boots, and the size is recorded |

The bench checks for phases 2 to 4 need a test plan and log pair. The next free number is TP/TL-MFDIG-07.

## 13. Open questions

| ID | Question | Proposal |
|---|---|---|
| Q1 | Where does Cycle start get its job? | N3: the workstation submits it held, and the panel starts it. |
| Q2 | Light while the bed is presented: off, as DN-MFDIG-14 §5.3 proposed, or left as it is so the box keeps warming during loading? | Leave it as it is. The operator can press Light off. Let a job's warm-up count in-band time from a pre-warm. |
| Q3 | The present position and height | Allen measures them on HW1.5; `positions.present` stays unset until then, and the button stays off. |
| Q4 | May the panel take control from another client? | No. Only when the session is free. |
| Q5 | Abort and Relay off on the panel (not in P5)? | Yes, both behind a confirmation. |
| Q6 | Pi figures from the node (`system.status`) or read by the bridge? | From the node (N4). |
| Q7 | Does anything on HW1's Pi use Bluetooth? | Assume not, and disable it (§4.4). |
| Q8 | Heartbeat grace: a 3 s gap pauses a running job. | Keep 3 s. Revisit after the phase 2 bench check. |
| Q9 | Fork base: upstream's latest (v28, 2025-07-17) or the fork's 2023 base (v27.x)? | Upstream's latest (§8). |

## 14. Answers from the operator

**2026-12-12, Allen, verbatim:**

> Hard fork.
> for now it will stay on HW1.5. if it proves useful it can be adapted to HW2. it's an STM chip.
> the HW1.5 marlin rebuild will remove the screen altogether. this needs to be added to the trello card.
> the things i want availble on the screen are status messages, temperatures, memory/storage/cpu/temp from the pi, buttons for things like turning the relay on, homing, warming the light box, presenting the bed for fiche loading/unloading, cycle start/pause.
> i think i would like to get it started over the pi's GPIO at first as that requires no hardware purchase. can the display run on 3.3v from the PI?

## 15. Documents to update when this is adopted

- `README.md` (architecture), `AGENTS.md` (capture path and local UI) and `capture-node/README.md`: an HW1.5 panel exception.
- DN-MFDIG-14 §5.4: a pointer to this note. HW2 stays as decided.
- DN-MFDIG-16 §10 and §11: N1 to N3, and the `armed` state. Q1 and Q2 here.
- `capture-node/agent/server/README.md`: the new commands and events.
- `hardware/firmware/README.md`: a row for the panel firmware, its commit and checksum.
- The HW1.5 as-built Marlin record: `SERIAL_PORT_2` and `CR10_STOCKDISPLAY` off.
