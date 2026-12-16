# DN-MFDIG-19 — HW1.5 node hat: LED driver, blower, temperature, panel and buttons

**Status:** Sketch, 2026-12-16. A loose first outline at Allen's request. §2 records his inputs. Everything else is a proposal. Nothing is designed in detail, built or tested.

**Author:** Claude (architect), from Allen's answers during the review of [DN-MFDIG-18](DN-MFDIG-18.md).

## 1. Purpose and scope

HW1.5 keeps LED power on the relay-controlled SKR. The Pi drives blower PWM and reads tach. The hat can provide connectors and signal conditioning. Its proposed microcontroller could drive LED data, read the plate sensor and buttons, and enforce limits independently of the Pi. LED data selection is still open.

This note covers what the hat connects, how it talks to the Pi, how it fails safe, and what changes in the node. It doesn't cover PCB layout, part numbers or firmware detail. Those follow once the direction is agreed.

Out of scope: the light-box hardware ([DN-MFDIG-18](DN-MFDIG-18.md)), the choice of light ([DN-MFDIG-15](DN-MFDIG-15.md)), the panel's firmware ([DN-MFDIG-17](DN-MFDIG-17.md)) and HW2.

## 2. Operator inputs, 2026-12-15 and 2026-12-16

| # | Input |
|---|---|
| A1 | A simple Pi hat, with connectors for things like the relay. |
| A2 | Possibly a Pico chip to drive the LED timing. |
| A3 | Connected to the Pi over I²C or SPI. |
| A4 (original, see A7) | Connectors for: the blower's PWM and tach; the LED strip; at least one temperature sensor; a serial pass-through for the display; a few physical push buttons. |
| A5 (superseded by A7) | The SK6812 strip is powered from the 5 V, 5 A buck that feeds the Pi. The blower runs on 12 V. Neither goes through the relay or the motion controller. |
| A6 | At least one digital temperature sensor on the LED plate, and possibly a second in the airflow just after the blower. |
| A7 | Allen, 2026-12-16. Use at least the SKR NeoPixel power pins for the strips. Wire blower PWM and tach to the Pi. Power the blower ahead of the relay. |
| A8 | Allen confirmed the physical machine is still HW1. Its original Pi–SKR cable has VBUS disconnected. See the [hardware record](../hardware/README.md#hw1-controller-power-and-usb). |
| A9 | Allen, 2026-12-16. HW1.5 will reuse the original Select Mini V2 display with forked mpsm-display firmware. Both BTT panels go to HW2. See [DN-MFDIG-17 §2](DN-MFDIG-17.md). |

Power today: the printer's 12 V, 7 A supply, through a master switch, to the buck and the relay. Only the Pi is on the buck.

## 3. Why a microcontroller

The Pi could drive the strip from SPI alone. The microcontroller option has three potential benefits.

- **Timing.** The RP2040's PIO produces SK6812 timing exactly. SPI on a Pi 3B+ depends on the core clock, which needs pinning.
- **Fail-safe.** SK6812 pixels hold their last colour when data stops. A watchdog could darken the strip if the agent dies while the relay stays closed (§6).
- **Independent limits.** It can enforce a power budget and an over-temperature light-off from its own sensor reading, without the Pi.

The node keeps every decision that [DN-MFDIG-16](DN-MFDIG-16.md) D2 gives it: when the light is on and at what level, the blower setpoint control, the cutoffs and the job. The proposed microcontroller handles only its assigned signals and local limits in §6. Blower control stays with the Pi.

## 4. Block diagram

```mermaid
flowchart LR
    VIN["12 V after master switch"] --> BUCK["5 V Pi buck"]
    BUCK --> PI["Pi 3B+"]
    BUCK --> MCU["Proposed hat MCU"]
    PI <-->|"SPI or I²C + IRQ"| MCU
    PI <-->|"Proposed UART via hat"| HMI["Select Mini V2 panel<br/>supply and levels to verify"]
    VIN --> RL["Relay contacts"]
    PI -->|"GPIO22 control"| RL
    RL -->|"12 V"| SKR["SKR Mini E3 V2.0"]
    PI <-->|"USB data and ground, VBUS open"| SKR
    SKR -->|"NeoPixel 5 V"| SW["Optional watchdog switch"]
    SW --> LED["SK6812 strip"]
    MCU -.->|"Optional switch enable"| SW
    MCU -.->|"One possible data source"| LED
    VIN --> FAN["9733 blower"]
    PI -->|"PWM via open drain"| FAN
    FAN -->|"Tach via 3.3 V interface"| PI

    MCU <-->|"1-wire"| TS["plate sensor (TH0),<br/>inlet sensor"]
    BTN["push buttons"] --> MCU
```

## 5. Connectors and circuits

| Connector | Signals | Notes |
|---|---|---|
| LED strip | SKR NeoPixel 5 V, common ground, one data source | Check the selected rail and current budget in [DN-18 §4.3](DN-MFDIG-18.md). Keep Pi 5 V separate. If the hat drives data, isolate its output when strip power is absent. Leave the SKR data pin disconnected in that case. A default-off high-side switch in the strip feed remains an optional independent watchdog action. |
| Blower | 12 V, ground, Pi PWM and tach | Feed directly ahead of the relay. The hat may route and condition both signals. Check the 9733 pinout, PWM frequency, tach voltage and pulses per revolution. Propose an open-drain PWM driver and a 3.3 V compatible tach input. Verify full speed with PWM released. |
| Plate sensor (TH0) | 3.3 V, GND, data | A 1-wire sensor such as a DS18B20, mounted on the carrier between the two middle strips (DN-18 §14 row 7). 1-wire tolerates the cable to the moving plate better than I²C. Its 0.0625 °C resolution is enough for the 0.3 °C settle band. Its ±0.5 °C absolute accuracy matters less, because the setpoint is held, not compared with another sensor. |
| Inlet sensor | 3.3 V, GND, data | Optional, on the same 1-wire bus, in the air just after the blower (A6). |
| Select Mini V2 panel | Reserve GPIO14/15 for UART | Confirm the PCB revision, connector pinout, supply and logic levels before specifying a pass-through or level conversion (DN-17 §4). Keep this UART free of hat MCU traffic. |
| Relay | Signal, 5 V, GND | GPIO22 passed through to today's relay module. GPIO22 reports intent only. Verify the switched supply independently. |
| Buttons | 3 or 4 inputs, GND | To microcontroller inputs, debounced in firmware and reported to the Pi as events. |
| Debug | SWD, UART | For bring-up. The Pi can also flash the RP2040 over SWD from spare GPIO, so no USB is needed. |

**On the Pi's header** (proposed, to check against the HQ camera and the relay):

| Use | Pi pins |
|---|---|
| SPI0 to the microcontroller | GPIO8 (CE0), 9 (MISO), 10 (MOSI), 11 (SCLK) |
| or I²C1 | GPIO2 (SDA), 3 (SCL) |
| Interrupt from the microcontroller | GPIO23 |
| Microcontroller reset (RUN) | GPIO24 |
| SWD for flashing | GPIO25, GPIO27 |
| Panel UART | GPIO14, 15 |
| Relay | GPIO22 |
| Blower PWM and tach | Two Pi GPIOs to select after checking pin conflicts and the blower interface |

## 6. Failing safe

**Decision A7.** Opening the relay must remove SKR and LED power even with the Pi, USB and LED data connected. The 9733 and Pi stay powered with the master switch on. The original proposal to gate the Pi buck with the relay signal is retired. [TP-MFDIG-08](TP-MFDIG-08.md) checks this on the assembled wiring.

**Proposed independent protection.** If fitted, a default-off switch on the SKR-fed LED branch lets the hat cut light while the SKR stays on. Without that switch, establish another independent way to darken latched pixels on loss of control. A relay that remains energized cannot cover a hung Pi by itself.

| Event | Required response for the proposed design |
|---|---|
| Startup, reset or restored power | Keep the strip dark until a new request with valid temperature and confirmed airflow. Hold data inactive without strip power. |
| No valid heartbeat for `watchdog_ms` | Independent light-off within the configured bound. Report the cause when communication returns. |
| Hat firmware hangs | If fitted, the hardware watchdog resets the MCU into the dark state. |
| Plate sensor missing or above `hat_cutoff_c` | Cut light and latch a fault. The Pi requests full cooling under [DN-16 §9](DN-MFDIG-16.md). The MCU has no direct blower control. |
| Frame exceeds the measured power budget | Refuse the frame before writing any pixels. |
| Pi stops or reboots | Prove light-off and full cooling independently of Pi software. Check the actual PWM state and RPM. A floating input test alone cannot establish the response to a stuck output. |

An independent hardware thermal cutoff remains Allen's decision. The times, thresholds and limits in §11 are placeholders.

## 7. Link to the Pi

**SPI is recommended over I²C.**

- The Pi 3B+'s I²C hardware doesn't handle clock stretching correctly, and a microcontroller acting as an I²C target may stretch the clock. That gives corrupted transfers.
- SPI is simpler to get right, and fast. A 28-pixel frame is 112 bytes. A 190-pixel moving-patch array (DN-15 candidate A) is 760 bytes, about 0.6 ms at 10 MHz, which keeps a patch update off the per-tile time.
- I²C stays possible if SPI pins are needed for something else.

A sketch of the protocol, fixed-length frames with a CRC:

| Pi to hat | Hat to Pi |
|---|---|
| `LED_FRAME` pixel data | `STATUS` sensors, LED state, faults, buttons, sequence number |
| `LED_OFF` | `EVENT` on the IRQ line: button press, fault, watchdog fired |
| `HEARTBEAT` (any valid frame counts) | |
| `CLEAR_FAULT` | |
| `CONFIG` budget, `watchdog_ms`, `hat_cutoff_c` | |

The node polls `STATUS` at each supervisor tick. The hat raises the IRQ line for events, so buttons and faults don't wait for a poll. Version the protocol from the start, as DN-17 §7 does.

## 8. Buttons

A few buttons on the hat or on a small panel cable (A4). The hat only reports presses. The node decides what they do, with the session rules of DN-17 §6.

- Proposed first set: light off, pause/resume, and stop motion.
- "Stop motion" passes through the node before Marlin gets `M410`. It is not an emergency stop, as DN-17 §5.2 explains.
- Anything that moves the machine needs a long press.
- The optional buttons and the encoder menu request the same node actions.

## 9. Changes in the node

These follow when the hat is adopted, through DN-MFDIG-16 and a coding handoff:

- **A hat driver** in `capture-node/agent/hw/`, beside `relay.py`, with a fake hat for the offline tests, as the fake Marlin does for the controller.
- **Temperature source** (DN-16 §9.2): TH0 becomes the hat's plate sensor, read from `STATUS`, instead of Marlin's `M155` auto-report. The stale-sensor, runaway and override rules stay. Their timing changes with the hat's report rate.
- **Blower** (DN-16 §9.3). Add Pi PWM and tach support independent of hat firmware. Measure the 9733 minimum, kick and tach response. Check for a stalled blower and continue supervision after relay opening.
- **Light** (DN-16 §9.4–9.6). Select one SK6812 data driver under DN-15 L1. The hat protocol here applies only if the hat drives data. Keep light-off independent of the motion lock. Check the delivered strip for banding.
- **Config:** a `hat` section, and `illumination.driver`, `supervisor.temperature.source` and a separate blower driver selection for the proposed HW1.5 wiring. HW1's paths stay for the existing configs.
- **Container:** pass `/dev/spidev0.0` (or the I²C device) and the IRQ GPIO to the node, as `run-node.sh` does for `/dev/gpiochip0`.
- **Marlin:** the HW1.5 build no longer needs the case light or the fan output for the light box. Only an SKR data choice needs NeoPixel firmware support. Marlin TH0 can provide a second reading while the SKR is powered.

## 10. Order of work

| Phase | Who | Work | Done when |
|---|---|---|---|
| 0 | Allen | Breadboard the proposed Pico, strip and DS18B20. Use Pi PWM and tach for the 9733. Stock example firmware. | The strip lights, the sensor reads, the tach counts |
| 1 | Architect | Settle §11's questions. Write the protocol into this note. Revise DN-16 §9 | Accepted by Allen |
| 2 | Coding | Hat firmware and the node driver with a fake hat, offline tests | Offline suite passes. Watchdog and cutoff tested with the fake |
| 3 | Allen | Hat PCB | Built and powered |
| 4 | Bench | Bring-up on HW1.5 with the light box checks of DN-18 §13.4 | Power and cooling checks recorded in [TL-08](TL-MFDIG-08.md) |

## 11. Open questions

| # | Question | Proposal |
|---|---|---|
| Q1 | SPI or I²C? | SPI (§7) |
| Q2 | How is light cut if the Pi hangs with the relay still closed? | Relay placement settled by A7. Consider the independent switch in §6. |
| Q3 | A hardware thermal cutoff as well (DN-16 §9.5)? | Allen's decision. A bimetal switch on the carrier in series with the LED 5 V would do it. |
| Q4 | Plate sensor part | DS18B20 or a similar 1-wire part |
| Q5 | How many buttons, and what each does | Three: light off, pause/resume, stop motion (§8) |
| Q6 | A Pico module soldered to the hat, or a bare RP2040? | A Pico module first: less to get wrong |
| Q7 | Connector types | Latching JST-XH or similar for everything that goes to the moving plate |
| Q8 | `watchdog_ms`, `hat_cutoff_c`, the power budget | Placeholders 1000 ms, 55 °C, 1.0 A. Set them on the bench |
| Q9 | Does the 9733 bought run full speed with PWM floating? | Check on the breadboard in phase 0 |
| Q10 | Where does the hat sit? The Pi is on top of the column, and the strip and sensor ride the Y plate | Plan one cable bundle, strain-relieved, with a rolling loop like the hose's (DN-18 §7.5) |

## 12. Source and revisions

**Source:** Allen's answers of 2026-12-15 and 2026-12-16 during the architect's review of DN-MFDIG-18.

**Related:** [DN-MFDIG-15](DN-MFDIG-15.md) (illumination, L1), [DN-MFDIG-16](DN-MFDIG-16.md) §9 (supervision), [DN-MFDIG-17](DN-MFDIG-17.md) (panel), [DN-MFDIG-18](DN-MFDIG-18.md) (light box).

**Revisions**

- 2026-12-16: first sketch, by the architect.
- 2026-12-16. A7 supersedes A5. Revised power paths, Pi PWM and tach, optional watchdog switch, protocol and fault response. No hardware or software change yet.
