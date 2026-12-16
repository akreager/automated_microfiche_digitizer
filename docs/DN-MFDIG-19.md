# DN-MFDIG-19 — HW1.5 node hat: LED driver, blower, temperature, panel and buttons

**Status:** Sketch, 2026-12-16. A loose first outline at Allen's request. §2 records his inputs. Everything else is a proposal. Nothing is designed in detail, built or tested.

**Author:** Claude (architect), from Allen's answers during the review of [DN-MFDIG-18](DN-MFDIG-18.md).

## 1. Purpose and scope

HW1.5 moves the light, the blower and the light-box temperature off the motion controller and onto the capture node. A small board on the Pi's 40-pin header, the hat, carries them. A microcontroller on the hat drives the SK6812 strip with exact timing, reads the sensors and the buttons, and enforces hard limits that must hold even if the Pi stops.

This note covers what the hat connects, how it talks to the Pi, how it fails safe, and what changes in the node. It doesn't cover PCB layout, part numbers or firmware detail. Those follow once the direction is agreed.

Out of scope: the light-box hardware ([DN-MFDIG-18](DN-MFDIG-18.md)), the choice of light ([DN-MFDIG-15](DN-MFDIG-15.md)), the panel's firmware ([DN-MFDIG-17](DN-MFDIG-17.md)) and HW2.

## 2. Operator inputs, 2026-12-15 and 2026-12-16

| # | Input |
|---|---|
| A1 | A simple Pi hat, with connectors for things like the relay. |
| A2 | Possibly a Pico chip to drive the LED timing. |
| A3 | Connected to the Pi over I²C or SPI. |
| A4 | Connectors for: the blower's PWM and tach; the LED strip; at least one temperature sensor; a serial pass-through for the display; a few physical push buttons. |
| A5 | The SK6812 strip is powered from the 5 V, 5 A buck that feeds the Pi. The blower runs on 12 V. Neither goes through the relay or the motion controller. |
| A6 | At least one digital temperature sensor on the LED plate, and possibly a second in the airflow just after the blower. |

Power today: the printer's 12 V, 7 A supply, through a master switch, to the buck and the relay. Only the Pi is on the buck.

## 3. Why a microcontroller

The Pi could drive the strip from SPI alone. A microcontroller is proposed instead, for three reasons:

- **Timing.** The RP2040's PIO produces SK6812 timing exactly. SPI on a Pi 3B+ depends on the core clock, which needs pinning.
- **Fail-safe.** SK6812 pixels hold their last colour when data stops. If the agent dies with the light on, nothing on the Pi side turns it off. A microcontroller with a watchdog does (§6).
- **Independent limits.** It can enforce a power budget and an over-temperature light-off from its own sensor reading, without the Pi.

The node keeps every decision that [DN-MFDIG-16](DN-MFDIG-16.md) D2 gives it: when the light is on and at what level, the blower setpoint control, the cutoffs and the job. The microcontroller carries out commands and enforces only the hard limits in §6.

## 4. Block diagram

```mermaid
flowchart LR
    PI["Pi 3B+<br/>capture agent"] <-->|"SPI or I²C<br/>+ IRQ line"| MCU["RP2040<br/>on the hat"]
    PI -->|"GPIO22"| RL["relay connector"]
    PI <-->|"UART GPIO14/15, 5 V"| TFT["panel connector<br/>(pass-through)"]
    MCU -->|"PIO data,<br/>level-shifted to 5 V"| LED["SK6812 strip"]
    MCU -->|"enable"| SW["LED 5 V switch,<br/>off by default"]
    SW --> LED
    BUCK["5 V, 5 A buck"] --> PI
    BUCK --> SW
    MCU -->|"PWM, open drain"| FAN["9733 blower, 12 V"]
    FAN -->|"tach"| MCU
    MCU <-->|"1-wire"| TS["plate sensor (TH0),<br/>inlet sensor"]
    BTN["push buttons"] --> MCU
```

## 5. Connectors and circuits

| Connector | Signals | Notes |
|---|---|---|
| LED strip | 5 V (switched), GND, data | High-side switch: a P-MOSFET or a load switch, held off by a pull-up until the microcontroller turns it on. Don't switch the strip's ground: with ground open, the data line can power the pixels through their input. Level shift the data to 5 V (for example a 74AHCT1G125) with a series resistor of about 330 Ω. A bulk capacitor of about 1000 µF at the strip end ([DN-MFDIG-18](DN-MFDIG-18.md) §4.3). The cable runs to the moving Y plate: size the wire for the worst case, 1.7 A, with little drop. |
| Blower | 12 V, GND, PWM, tach | 12 V from the supply, not through the hat's logic. PWM at 25 kHz, open drain, with a pull-up, so the fan runs at full speed when the microcontroller isn't driving it. Tach is open collector: pull it up to 3.3 V on the hat, usually two pulses per revolution. Check that the 9733 bought follows the 4-wire convention, with full speed when PWM floats. |
| Plate sensor (TH0) | 3.3 V, GND, data | A 1-wire sensor such as a DS18B20, mounted on the carrier between the two middle strips (DN-18 §14 row 7). 1-wire tolerates the cable to the moving plate better than I²C. Its 0.0625 °C resolution is enough for the 0.3 °C settle band. Its ±0.5 °C absolute accuracy matters less, because the setpoint is held, not compared with another sensor. |
| Inlet sensor | 3.3 V, GND, data | Optional, on the same 1-wire bus, in the air just after the blower (A6). |
| Panel | 5 V, GND, TX, RX | GPIO14/15 straight to the connector, as DN-17 §4.3. The hat adds no logic. The Pi 3B+ has only this one usable UART, so the microcontroller can't use it. |
| Relay | Signal, 5 V, GND | GPIO22 passed through to today's relay module. The microcontroller can read the line, so it knows the relay state. |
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

## 6. Failing safe

| Event | What happens |
|---|---|
| Hat powering up or resetting | LED switch off (pull-up), data low, blower PWM floating, so the blower runs at full speed. The LEDs stay dark until the node turns them on. |
| No valid command from the Pi for `watchdog_ms` (placeholder 1000) | The microcontroller blanks the strip and opens the LED switch. It reports the cause when the link returns. The node's own link-loss rules (DN-16 §12) act separately and later. |
| Microcontroller firmware hangs | The RP2040's hardware watchdog resets it. Reset gives the power-up state above. |
| Plate sensor over `hat_cutoff_c` (placeholder 55 °C, the D2 example) or missing | The microcontroller turns the light off and holds the blower at full speed on its own. It latches the fault until the node clears it. This is a firmware cutoff. It doesn't replace a hardware thermal cutoff, which stays Allen's decision (DN-16 §9.5). |
| A frame over the power budget (placeholder 1.0 A at 5 V) | Refused, with an error to the node (DN-15, DN-18 §4.3). |
| Pi stops or reboots | The watchdog turns the light off. The blower keeps its last PWM until the microcontroller's own rule changes it. Proposal: after the watchdog fires, run the blower at full speed until the plate reads below `cool_off_c`, as DN-16 §9.3 does with the light off. |

**The relay no longer cuts the light.** DN-15 puts the LED supply behind the relay with a hardware thermal cutoff in series. A5 takes the light off the relay. Two options for Allen:

- **A.** The LED switch is enabled only while both the microcontroller and the relay line say on: a simple AND on the hat. A node cutoff that drops the relay then also cuts the light, in hardware.
- **B.** The microcontroller alone, as in the table.

Option A costs one gate and keeps D2's "on runaway heat the relay drops" meaning what it says. It is the architect's recommendation.

## 7. Link to the Pi

**SPI is recommended over I²C.**

- The Pi 3B+'s I²C hardware doesn't handle clock stretching correctly, and a microcontroller acting as an I²C target may stretch the clock. That gives corrupted transfers.
- SPI is simpler to get right, and fast. A 28-pixel frame is 112 bytes. A 190-pixel moving-patch array (DN-15 candidate A) is 760 bytes, about 0.6 ms at 10 MHz, which keeps a patch update off the per-tile time.
- I²C stays possible if SPI pins are needed for something else.

A sketch of the protocol, fixed-length frames with a CRC:

| Pi to hat | Hat to Pi |
|---|---|
| `LED_FRAME` pixel data | `STATUS` sensors, tach RPM, LED state, faults, buttons, sequence number |
| `LED_OFF` | `EVENT` on the IRQ line: button press, fault, watchdog fired |
| `FAN_PWM` level | |
| `HEARTBEAT` (any valid frame counts) | |
| `CLEAR_FAULT` | |
| `CONFIG` budget, `watchdog_ms`, `hat_cutoff_c` | |

The node polls `STATUS` at each supervisor tick. The hat raises the IRQ line for events, so buttons and faults don't wait for a poll. Version the protocol from the start, as DN-17 §7 does.

## 8. Buttons

A few buttons on the hat or on a small panel cable (A4). The hat only reports presses. The node decides what they do, with the session rules of DN-17 §6.

- Proposed first set: light off, pause/resume, and stop motion.
- "Stop motion" passes through the node before Marlin gets `M410`. It is not an emergency stop, as DN-17 §5.2 says of its STOP button.
- Anything that moves the machine needs a long press.
- The buttons and the panel's buttons send the same node commands.

## 9. Changes in the node

These follow when the hat is adopted, through DN-MFDIG-16 and a coding handoff:

- **A hat driver** in `capture-node/agent/hw/`, beside `relay.py`, with a fake hat for the offline tests, as the fake Marlin does for the controller.
- **Temperature source** (DN-16 §9.2): TH0 becomes the hat's plate sensor, read from `STATUS`, instead of Marlin's `M105` auto-report. The stale-sensor, runaway and override rules stay. Their timing changes with the hat's report rate.
- **Blower** (DN-16 §9.3): the hat's PWM instead of `M106`. `min_level` and the kick are measured on the 9733. The tach adds a stalled-fan check.
- **Light** (DN-16 §9.4–9.6): SK6812 frames instead of `M355`. The PWM-period rule in §9.6 doesn't apply to SK6812, as DN-15 explains. Light-off still goes through `Node.light_off` without the motion lock.
- **Config:** a `hat` section, and `illumination.driver` and `supervisor.temperature.source` to choose between HW1's Marlin paths and HW1.5's hat. HW1's paths stay for the existing configs.
- **Container:** pass `/dev/spidev0.0` (or the I²C device) and the IRQ GPIO to the node, as `run-node.sh` does for `/dev/gpiochip0`.
- **Marlin:** the HW1.5 build no longer needs the case light or the fan output for the light box. TH0 on Marlin can stay wired as a second reading during bring-up.

## 10. Order of work

| Phase | Who | Work | Done when |
|---|---|---|---|
| 0 | Allen | Breadboard: a Pico, the strip, a DS18B20, the 9733. Stock example firmware. | The strip lights, the sensor reads, the tach counts |
| 1 | Architect | Settle §11's questions. Write the protocol into this note. Revise DN-16 §9 | Accepted by Allen |
| 2 | Coding | Hat firmware and the node driver with a fake hat, offline tests | Offline suite passes. Watchdog and cutoff tested with the fake |
| 3 | Allen | Hat PCB | Built and powered |
| 4 | Bench | Bring-up on HW1.5 with the light box checks of DN-18 §13.4 | In the light box's TP/TL pair |

## 11. Open questions

| # | Question | Proposal |
|---|---|---|
| Q1 | SPI or I²C? | SPI (§7) |
| Q2 | Does the relay also gate the LED switch? | Yes, option A (§6) |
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
