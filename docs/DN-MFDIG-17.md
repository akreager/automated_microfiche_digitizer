# DN-MFDIG-17 — Operator panels for HW1.5 and HW2

**Status:** Allen selected the panels and firmware sources on 2026-12-16 (§2). The isolated Select Mini V2 panel runs protocol 2 on `hw15p-ldr-t2`. Hands-free flashing is bench-verified. The matching supervisor and bridge and feature qualification are pending (§16). The physical machine is still HW1 with its BTT attached to the SKR.

**History:** Claude drafted the BTT design on 2026-12-12. The architect revised it on 2026-12-16 to retain both BTT panels for HW2 and recorded the HW1.5 integration baseline on 2026-12-19 (§16).

## 1. Purpose and scope

Keep local status and machine controls on HW1.5 while reserving one touchscreen for each of two HW2 builds. Both panel designs can use the same Pi bridge and node commands. The dashboard, scan planning and image processing stay on the server.

Sections 3–12 retain the earlier implementation proposal. Follow §16 where it supersedes that proposal for HW1.5. The Pi setup, relay and Marlin details describe HW1.5. HW2 has its own motion controller and power design. A hardware emergency stop and the server dashboard are outside this note.

## 2. Operator decisions

**2026-12-16, current allocation**

| ID | Machine | Display | Firmware source |
|---|---|---|---|
| P7 | HW1 and HW1.5 only | Original Monoprice Select Mini V2 display and rotary push encoder | Fork [gadorach/mpsm-display](https://github.com/gadorach/mpsm-display) for the digitizer. Retain the stock hardware and replace its printer UI. |
| P8 | HW2, two builds | Reserve both BTT TFT35 touchscreens, one per machine | Use a digitizer fork of [BIGTREETECH TouchScreenFirmware](https://github.com/bigtreetech/BIGTREETECH-TouchScreenFirmware) for both. Check each board variant before selecting its build target. |

P7 limits where the OEM display and its firmware fork may be used. The planned installation is on HW1.5. The BTT remains installed on physical HW1. HW2 will use only the BTT fork.

P7 and P8 supersede the original allocation in P1–P2. P3 describes the BTT on HW1 only. P4–P6 still apply to HW1.5. Keep all P5 functions accessible with the encoder. Extra hat buttons remain optional. The exact V2 display PCB revision is unknown (§4.1).

**2026-12-12, original decisions**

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

- P8 supersedes the 2026-11-30 decision against a local HW2 display in [DN-MFDIG-14 §5.4](DN-MFDIG-14.md). The MKS Mini12864 remains retired.
- The local panel runs outside the capture path. The proposed bridge reaches the agent only through the command socket (§3).
- DN-MFDIG-16 D3 keeps the socket for bench and service use. The panel is a bench and service client on that socket. Starting a scan job from it needs a contract change (§10, N3).

**P4 in Marlin terms.** In `MPSM_Microfiche_Scanner` at `9443de2`, the TFT reaches Marlin two ways. The HW1.5 build turns both off:

- `#define SERIAL_PORT_2 2` (`Configuration.h` line 123): the TFT's serial link, Touch mode;
- `#define CR10_STOCKDISPLAY` (line 2842): the 12864 display on EXP1, the TFT's Marlin mode.

Then unplug the TFT's 5-pin cable, and the EXP1 ribbon if fitted. Until then the TFT is a second Marlin host that the node can't see. It can send light, fan and motion commands past the supervisor, though DN-MFDIG-16 D2 gives the node full control of the light and the blower. TL-MFDIG-04 records the light being changed from the TFT.

## 3. Architecture

Proposed HW1.5 path. For HW2 substitute a TFT35 and the SKR Pico running grblHAL, pending qualification. Each machine has its own bridge.

```mermaid
flowchart LR
    HMI["Select Mini V2 panel<br/>fork of mpsm-display"] <-->|"UART proposal, 115200 baud<br/>GPIO14/15"| BR["mfdig-panel bridge<br/>own container"]
    BR <-->|"TCP 127.0.0.1:5555<br/>command socket"| AG["capture agent, serve"]
    AG <-->|"USB serial"| MC["SKR Mini E3 V2<br/>Marlin 2.1.2.10"]
    AG -->|"GPIO22"| RL["relay"]
```

Rules:

- **The panel is a terminal.** It draws what the bridge sends and reports encoder selections or touches. It holds no machine state of its own, and no rules about what is allowed when.
- **The bridge holds the panel logic.** It works out the state word, which buttons are enabled, the confirmation prompts and the message texts, in Python, where they can be tested offline.
- **The node keeps everything it owns today:** light, blower, relay, cutoffs, motion safety and the job (DN-MFDIG-16 §4, §9). The bridge asks the node through the socket like any client. It never talks to Marlin or to the relay GPIO.
- **Separate process.** A stuck serial port or a crash in the bridge can't stall the agent's event loop, which runs the thermal supervisor.

Each panel renders its own screens. The Pi needs a serial client and no graphical desktop.

## 4. Hardware and wiring

### 4.1 Identify the boards

**HW1.5.** Allen confirmed a Select Mini V2. The [upstream board profile](https://github.com/gadorach/mpsm-display/blob/9ef8f17b640120fba81f5d97316a5f210adb9308/drivers/include/mpsm/board_profile.hpp) covers one V2 specimen. Its ESP8266 GPIO numbers describe the internal LCD, encoder and UART connections. They do not identify connector positions on Allen's board.

Before wiring or flashing, photograph both PCB faces and the cable, record silkscreen, revision, controller and flash markings, and compare them with the [driver documentation](https://github.com/gadorach/mpsm-display/tree/9ef8f17b640120fba81f5d97316a5f210adb9308/drivers). Verify the connector, supply and serial levels independently. Before writing flash, establish a recovery method and save a verified full factory flash dump with its SHA-256 outside Git. If the board differs, resolve the differences before using that profile.

**HW2.** Inspect both BTT boards individually. The original draft assumed a TFT35 V3.0 with STM32F207VC, 480 × 320 LCD, resistive touch, SPI flash, buzzer, PWM backlight and SD bootloader. Check the MCU and silkscreen before choosing `BIGTREE_TFT35_V3_0` or `BIGTREE_TFT35_E3_V3_0`. Record each result against its machine.

### 4.2 Panel power

Aim to keep the panel alive when motion power drops so the operator can read the fault. On HW1.5, verify the V2 supply requirements and measure startup and operating current before selecting a feed ahead of the relay. Include the panel in the loaded supply checks in [DN-MFDIG-18](DN-MFDIG-18.md) and [TP-MFDIG-08](TP-MFDIG-08.md). Keep the Pi and SKR supplies separate.

For each HW2 build, confirm the TFT35 supply and UART levels on that board. Budget its measured load under [DN-MFDIG-13](DN-MFDIG-13.md). The earlier TFT35 proposal assumed 5 V power and 3.3 V signals. Neither value establishes the V2 display's requirements.

### 4.3 Proposed HW1.5 serial interface

Reserve GPIO14 (Pi TX, pin 8) and GPIO15 (Pi RX, pin 10) for the panel. GPIO22 stays with the relay. [DN-MFDIG-19](DN-MFDIG-19.md) proposes routing the UART through the hat. Leave the display connector, supply and any level conversion open until §4.1 is complete. Record the verified pin map before connection. The BTT five-pin cable is not a V2 wiring guide.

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

### 5.1 Screens

HW1.5 uses the knob to move the highlight and a click to select an action or answer a prompt. Turning alone never issues a command. HW2 uses touch targets. Both report the same action IDs (§7). The bridge controls availability and confirmation. Fit each layout to the verified display geometry.

| Screen | Content |
|---|---|
| Status (home) | Title bar: the state word (§9), who holds the session, the Pi's clock. Thermal: TH0 large, setpoint, error, blower level and mode, light level, `saturated`. Job: state, fiche ID, tiles captured of total, progress bar, elapsed time. The latest message line. Keep Stop motion accessible from every screen (§5.2). |
| Controls | The buttons in §5.2, each enabled or greyed by the bridge. |
| Pi | CPU use, 1-minute load, CPU temperature, under-voltage and throttling flags, memory available, CMA free of total, staging free in GB and in tiles at the configured payload size, root file system free, uptime, IP address, image tag, agent up or down. |
| Messages | The last 50 messages with times and levels. |
| Panel | Link counters (lines received, bad CRC, timeouts), firmware and protocol version. Add touch calibration and brightness on supported BTT boards. |

### 5.2 Actions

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

**Stop motion** is a software request through the agent. On HW1.5 it reaches Marlin as `M410`. Provide a direct gesture independent of menu focus on HW1.5 (Q11) and a persistent touch target on HW2. Neither replaces a hardware emergency stop.

### 5.3 Status messages

The bridge turns node events into one-line messages with a level:

- **info:** `homed`, `job` state changes and every 10 % of tiles, `link up`, `session` changes, relay on;
- **warn:** `saturated` in `thermal`, a recovered `lost_reply`, `link` lost, a job pause and its reason, Pi under-voltage;
- **fault:** `alarm`, a `power` event with a cutoff cause, a failed job with its fault code.

A fault also raises a full-screen alert and sounds a buzzer where fitted. It stays until acknowledged on the panel. Acknowledging it only clears the alert; recovery stays the operator's explicit `relay.on` or `motion.home`.

## 6. Session and link rules

**Earlier proposal.** For HW1.5, use the separate panel channel and server session in §16.

The node's rules don't change: one controlling client, and the holder is the server link (DN-MFDIG-16 §5; "a bench client holding the session counts as the server").

- **Taking control.** The panel claims the session only when it is free, on "Take control". It never takes it from another client. While another client holds it, the panel shows that client's address, and only STOP is enabled.
- **Keeping the link.** While it holds the session, the bridge sends `system.ping` every 5 s, but only while the panel's heartbeat is fresh (§7). The bridge never keeps the link up on its own.
- **Losing the panel.** If no heartbeat arrives for 3 s, the bridge releases the session. The node's link-loss rules then apply at once: the light goes off, and a running job pauses after the move in flight (DN-MFDIG-16 §12). Nothing resumes until the operator presses Resume.
- **Releasing.** "Release" hands control back, for example to the workstation CLI. During a job it pauses the job, so it asks first.
- **Token.** If `server.auth_token` is set, the bridge reads it from a read-only file mounted into its container.

Anyone at the panel can drive the machine. On the bench, physical presence is the authorization.

## 7. Panel link protocol, version 1 (proposal)

**Earlier proposal.** For HW1.5, use the installed protocol 2 in §16.

**Serial proposal.** Use 115200 baud, 8N1, no flow control in both custom firmwares. Verify electrical compatibility separately for each panel (§4).

**Framing:** one ASCII line per message, at most 200 bytes including `\n`.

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
| `PRESS` | on encoder selection or touch | action ID |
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

## 8. Firmware forks

Keep both forks outside this repository. The panel protocol is the boundary. Record each source revision, build target and flashed image checksum in the [firmware record](../hardware/firmware/README.md).

### 8.1 HW1.5 — Select Mini V2

Reviewed [mpsm-display at `9ef8f17`](https://github.com/gadorach/mpsm-display/tree/9ef8f17b640120fba81f5d97316a5f210adb9308) on 2026-12-16. Pin the chosen base and toolchain when starting the fork. Reuse the LCD initialization, drawing primitives, text renderer, encoder, button and UART support. Replace the printer menus and printer protocol with §5 and §7. The digitizer needs no companion printer firmware, Wi-Fi service or direct link to Marlin.

The upstream `driver_tests`, `bitbang_tests` and `hspi_tests` passed on the workstation at that revision. They exercise software with test doubles. The board match, display boot and Pi link remain unverified.

### 8.2 HW2 — BTT TFT35

**Repository proposal.** Use a dedicated `mfdig-panel` branch in [Allen's BTT fork](https://github.com/akreager/BTT_TouchScreenFirmware). The following BTT review dates from 2026-12-12. Recheck both targets and the upstream base before building.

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

**Order:** add first, delete second. The new link and one status screen go in while the old code is still compiled but unreachable. Each step must build and boot. Pruning follows. The prebuilt v27.x TFT35 V3.0 build is 195,240 bytes (E3: 196,100) of the 229,376 available, 85 %. The 33 KB left should be enough for the new code before pruning. Check the baseline size separately for each HW2 build target.

**Build:** PlatformIO with the `ststm32` platform and package versions pinned, in Docker. In the local v27.x copy the platform is unpinned, and `buildroot/scripts/pre_install_dependencies.py` imports `pkg_resources`, which setuptools has deprecated. Establish a reproducible baseline build for each verified BTT variant before changing the UI.

**Icons:** new 95 × 95 icons for the MFDIG buttons, loaded through the existing SD theme path.

## 9. Bridge (Pi side)

- **Code:** `capture-node/panel/`, a separate entry point in the capture-node image, Python asyncio with pyserial (already in the image). It reuses the socket framing in `tools/mfdig_client.py`.
- **Inputs:** node events, which the socket already sends to every connection (`agent/server/socket_server.py` line 126), with or without the session. It also polls `system.status`, `relay.status` and `job.status` once a second.
- **State word,** in priority order: `NO AGENT`, `FAULT <code>`, `RELAY OFF`, `NOT HOMED`, `PAUSED`, `CAPTURING`, `PREPARING`, `STAGED`, `WARMING`, `WARM`, `PRESENTED`, `IDLE`.
- **Button rules:** the bridge enables a button only when the node would accept its command (§5.2), so that most refusals never happen. The node still checks everything. A refusal comes back as `RES err` with the node's error code.
- **It holds no machine logic:** no light timers, no motion sequences, no retries of motion commands. Sequences such as Present live on the node (N2).
- **Tests offline:** a pseudo-terminal pair stands in for the panel, and the agent's existing offline stack (the fake Marlin, `config/offline-sim.yaml`) stands in for the node. They cover the §6 link rules, the §7 framing, CRC and timeouts, and every row of §5.2.

## 10. Node changes some buttons need

**Earlier proposal.** The HW1.5 readiness and dispatch contract in [DN-MFDIG-16 §18](DN-MFDIG-16.md#18-hw15-operator-loaded-jobs-proposed-2026-12-19) supersedes held-job Start (N3).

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
| Relay drop or cutoff | Alert with the cause and TH0, buzzer if fitted | Unchanged |
| Pi under-voltage | Flag on the Pi screen, warn message | Nothing. Fix the supply. |

No row resumes, unlocks or rehomes by itself (AGENTS.md).

## 12. Order of work

| Phase | Who | Work | Done when |
|---|---|---|---|
| 0 | Allen and bench | Identify the original V2 display (§4.1). Confirm supply, connector, UART levels, backup and recovery. | Board record, verified pin map, flash backup and checksum available. Any profile differences resolved. |
| 1 | Coding, then bench | Build the HW1.5 fork reproducibly. Test drawing, encoder direction, click and UART with a simulated bridge. Verify on the isolated panel after phase 0. | Record build commit, size and checksum. Status renders, each detent moves one step and clicks select once. No machine commands. |
| 2 | Coding, then bench | Test bridge status and Stop motion offline. At rebuild, remove BTT links from Marlin (P4), set up the Pi UART and connect the verified V2 panel. | Confirm status within 1 s, link loss within 3 s, Stop motion from every screen, no Pi under-voltage during capture and visible fault status after relay drop. |
| 3 | Coding, then bench | Add existing commands for session, relay, home, pause, resume, abort and light off. | Check §5.2 permissions, confirmations and duplicate suppression offline and on the machine. |
| 4 | Architect, then coding and bench | Resolve N1–N4 through DN-MFDIG-16 and a handoff. Add Warm, Present and Cycle start. | Verify all P5 actions with the encoder alone. |
| 5 | HW2 coding and bench | Adapt the BTT fork (§8.2) to the same actions and bridge. Qualify each unit with its own controller and power configuration. | Record both build targets and results separately, including touch, session, stop and loss of link. |

Reserve TP/TL-MFDIG-07 for HW1.5 panel qualification. Issue the plan and log before bench work. Plan HW2 qualification separately. No HW1.5 result qualifies an HW2 panel.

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
| Q9 | HW2 BTT fork base? | Compare current upstream against the older local fork (§8.2). |
| Q10 | Which V2 display PCB does Allen have? | Verify the board and recovery path in §4.1 before writing firmware. |
| Q11 | How does HW1.5 request Stop motion from any screen? | Evaluate a dedicated encoder gesture, including during prompts. Check response time and accidental activation before adoption. |

## 14. Answers from the operator

**2026-12-12, Allen, verbatim:**

> Hard fork.
> for now it will stay on HW1.5. if it proves useful it can be adapted to HW2. it's an STM chip.
> the HW1.5 marlin rebuild will remove the screen altogether. this needs to be added to the trello card.
> the things i want availble on the screen are status messages, temperatures, memory/storage/cpu/temp from the pi, buttons for things like turning the relay on, homing, warming the light box, presenting the bed for fiche loading/unloading, cycle start/pause.
> i think i would like to get it started over the pi's GPIO at first as that requires no hardware purchase. can the display run on 3.3v from the PI?

**2026-12-16, Allen, verbatim:**

> I would definitely prefer to keep the 2 btt 3.5tfts I have for a pair of hw2 builds. They will get a forked fw built from the btt repo and hw1.5 can remain fully functional using the stock select mini display. I know mine was a V2 but I'm not sure the exact hardware revision of the display. Let's lock this in. Hw1.5 will get a forked version of the repo and HW2 builds will get forked btt firmware.

> The mpsm display will only ever be used with HW1/HW1.5

## 15. Records to update during implementation

- DN-MFDIG-16 §18: reconcile the implementation and document tested behavior when the supervisor and bridge are delivered.
- `capture-node/agent/server/README.md`: the new commands and events.
- `hardware/firmware/README.md`: add the actual board, commit and checksum for each panel as flashed.
- The HW1.5 as-built Marlin record: `SERIAL_PORT_2` and `CR10_STOCKDISPLAY` off.

## 16. HW1.5 integration baseline, 2026-12-19

**Installed and verified on the isolated panel.** Allen chose to keep `hw15p-ldr-t2` for live supervisor data. Use the exact tested image and protocol 2 for this round. A release merge and relabel can wait until feature qualification. The [firmware record](../hardware/firmware/README.md#hw15-isolated-select-mini-v2-installation) pins the source and hashes. The matching [protocol 2 specification](https://github.com/akreager/mfdig-display-mpsmv2/blob/c35f3e945ecce3838aaad2082c22c2caab195c38/docs/MFDIG_PANEL.md) and the workstation supervisor handoff give the wire details. Bind on protocol compatibility and treat the firmware label as diagnostic metadata.

**Authority.** For HW1.5, these rules supersede the earlier bridge-owned policy, Take/Release, v1 wire format, held-job Start and session-dependent panel-loss rules in §§3, 5–7 and 9–13. The supervisor owns permissions, confirmation, pending operations, faults and completion. The separate Pi bridge transports snapshots and operator intents over the command socket. It holds neither the processing session nor the server's watchdog, never sends `LDR`, and has no direct motion, illumination or host-power access. The processing server supplies identity, metadata and the ordered plan after the node publishes readiness. The panel renders supervisor state and reports input. Use [DN-MFDIG-16 §18](DN-MFDIG-16.md#18-hw15-operator-loaded-jobs-proposed-2026-12-19) for the state and dispatch contract.

**Offline policy to implement.** Test 1 s state refresh, 3 s panel loss and a fresh binding before re-enabling inputs. Withdraw unused readiness on panel or bridge loss. With a healthy processing link, simulate a supervised pause with light off for an active job and require explicit Resume after recovery. Preserve the independent server-link watchdog. For Stop, inhibit further work, request immediate motion stop and light-off, preserve cooling, and mark interrupted work incomplete. The reply reports the actual outcome, including idle and unconfirmed cases. If position trust is lost, inhibit new movement until the operator requests recovery. Never rehome or resume automatically. Fault acknowledgement has no machine effect. Use separate Relay on and Home, keep illumination off during fiche handling, and use Bed clear for simulated removal. Keep Z jog and unknown presentation positions disabled when calibration is absent. Power always asks for confirmation, rechecks on confirmation, and uses a fake provider only in the isolated profile. Live power stays disabled pending independent light-off and cooling qualification under [DN-MFDIG-19](DN-MFDIG-19.md).

**Flashing and recovery.** Keep the approved loader tool as a separate operator maintenance command. On the isolated bench the capture supervisor is absent or idle and the bridge has released the UART before approved flashing. For an assembled machine, propose a supervisor maintenance inhibit that checks idle, light off and no pending dispatch, blocks work before stopping the bridge, and persists through a restart. Restart the bridge for a fresh binding while the inhibit is active. The operator clears the inhibit after verifying a fresh HELLO and the firmware version. Unknown state refuses entry. Prove exclusive `/dev/serial0` ownership and restore GPIO14 to input without pulls on release or failure. The fixed `FLASH` key and boot ID prevent accidents on an internal UART. They provide no authentication, and the panel's phase guard cannot stand in for supervisor eligibility. Preserve physical recovery access to EN and the encoder for an interrupted write that leaves the panel unable to boot. Choose and verify that access before closing the machine. Any Pi-driven recovery circuit needs its own verified electrical design. An image mismatch stops the attempt and leaves recovery with Allen.

**Qualification order.** Build the supervisor, bridge and isolated fixture from the coding handoff. Use the real supervisor and bridge, simulated peripherals behind the supervisor, and a fixture server over the normal interface. Then issue TP/TL-MFDIG-07 for the isolated panel checks and log the matched versions and hashes. Bring Allen the remaining live choices before enabling machine actions. They include fiche identity and removal, preheat and jogging limits, Stop and active-job panel loss policy, service access and power handling. Backlight control remains unverified. Defer screensaver work until after the supervisor and bridge checks. Machine installation and integrated qualification follow separately.
