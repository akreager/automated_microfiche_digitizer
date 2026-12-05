"""Mains relay for the motion controller's supply (HW1: BCM GPIO22).

HW1's relay is active-low: driving GPIO22 low powers the SKR board
(capture-node/README.md). The polarity comes from config, never from code.
The line is requested as an output at its inactive level, so the agent never
energizes the controller by starting up.
"""

import logging


log = logging.getLogger("mfdig.relay")


class FakeRelay:
    """In-memory relay for offline runs and tests."""

    def __init__(self, config=None):
        self.energized = False

    def set(self, energized):
        self.energized = bool(energized)

    def close(self):
        self.energized = False


class GpiodRelay:
    """Relay on one GPIO line through libgpiod (v2 bindings, v1 fallback)."""

    def __init__(self, config):
        import gpiod

        self._config = config
        self._active_high = config.active_high
        self.energized = False
        chip_path = config.chip if config.chip.startswith("/") else f"/dev/{config.chip}"
        if hasattr(gpiod, "request_lines"):
            from gpiod.line import Direction, Value

            self._values = (Value.INACTIVE, Value.ACTIVE)
            self._request = gpiod.request_lines(
                chip_path,
                consumer="mfdig-relay",
                config={
                    config.line: gpiod.LineSettings(
                        direction=Direction.OUTPUT,
                        active_low=not config.active_high,
                        output_value=Value.INACTIVE,
                    )
                },
            )
            self._write = lambda on: self._request.set_value(config.line, self._values[on])
            self._release = self._request.release
        else:
            chip = gpiod.Chip(chip_path)
            line = chip.get_line(config.line)
            flags = 0 if config.active_high else gpiod.LINE_REQ_FLAG_ACTIVE_LOW
            line.request(consumer="mfdig-relay", type=gpiod.LINE_REQ_DIR_OUT, flags=flags, default_val=0)
            self._write = lambda on: line.set_value(1 if on else 0)

            def release():
                line.release()
                chip.close()

            self._release = release
        log.info("relay on %s line %d, active %s, initially off",
                 chip_path, config.line, "high" if config.active_high else "low")

    def set(self, energized):
        self._write(bool(energized))
        self.energized = bool(energized)

    def close(self):
        try:
            self.set(False)
        finally:
            self._release()


def create(config):
    if config.backend == "fake":
        return FakeRelay(config)
    return GpiodRelay(config)
